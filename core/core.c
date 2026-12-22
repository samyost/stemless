/* Four-channel chord synth core.
   The same file runs in the browser emulator (WebAssembly) and on the SP-1 (nRF52840, Cortex-M4F).
   No libc, no heap, no files, float only. The host calls core_init, core_button, core_fader, core_render. */
#include <stdint.h>

#define CH    4            /* channels */
#define NV    4            /* voices per channel */
#define BLK   32           /* control block, samples */
#define TL    512          /* wavetable length */
#define MIPS  6            /* band-limited copies, one per octave */
#define ST12  12           /* every stepped fader has 12 positions */
#define EXPORT __attribute__((visibility("default")))

enum { T1, T2, T3, T4, PLAY, FUNC, VDN, VUP, RDN, RUP, NB };
enum { M_CHORD, M_ARP, M_RANDOM };
enum { P_ROOT, P_OCT, P_CHORD, P_RHYTHM, P_TONE, P_SOUND, P_MODE, P_DIR, P_SHAPE, P_RTYPE, P_MUTE, P_VOL, NP };
enum { G_BPM, G_SWING, G_ECHO, G_SPACE, G_KEY, G_MASTER, G_TURN, NG };   /* G_TURN: 0 = the channels play together, 1 = in turn, one bar each */

/* ---------- small math ---------- */
static float clampf(float x, float a, float b) { return x < a ? a : x > b ? b : x; }
static int   clampi(int x, int a, int b) { return x < a ? a : x > b ? b : x; }
static float absf(float x) { return x < 0 ? -x : x; }
static float exp2x(float x) {
  int i = (int)x; if (x < (float)i) i--;
  float f = x - (float)i;
  union { float f; int32_t i; } u;
  u.f = 1.f + f * (0.69314718f + f * (0.24022651f + f * (0.05550411f + f * (0.00961813f + f * 0.00133336f))));
  u.i += i << 23;
  return u.f;
}
static uint32_t rng = 0x2f6b1d3u;
static uint32_t rnd(void) { rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5; return rng; }
static int rndn(int n) { return (int)((rnd() >> 8) % (uint32_t)n); }

/* ---------- wavetables (made at start-up, held in RAM) ---------- */
enum { W_SAW, W_PULSE, W_ORGAN, NW };
static int16_t S[TL + 1];                     /* sine */
static int16_t W[NW][MIPS][TL + 1];
static float   sr = 48000.f, blkRate = 1500.f;

static void make_tables(void) {
  static float q[TL + 1], a[TL];
  for (int i = 0; i <= TL / 4; i++) {
    float x = 1.57079633f * (float)i / (float)(TL / 4), y = x * x;
    q[i] = x * (1.f - y / 6.f * (1.f - y / 20.f * (1.f - y / 42.f * (1.f - y / 72.f))));
  }
  for (int i = 0; i <= TL / 4; i++) { q[TL / 2 - i] = q[i]; q[TL / 2 + i] = -q[i]; q[TL - i] = -q[i]; }
  for (int i = 0; i <= TL; i++) S[i] = (int16_t)(q[i & (TL - 1)] * 32000.f);
  static const float draw[9] = { 0, 1.f, .8f, .55f, .45f, 0, .22f, 0, .25f };
  for (int w = 0; w < NW; w++) for (int m = 0; m < MIPS; m++) {
    int top = 128 >> m; float pk = 0;
    for (int i = 0; i < TL; i++) a[i] = 0;
    for (int h = 1; h <= top; h++) {
      float g;
      if (w == W_ORGAN) g = h < 9 ? draw[h] : 0.f; else g = 1.f / (float)h;
      if (g == 0.f) continue;
      float soft = 1.f - 0.45f * (float)(h * h) / (float)(top * top);                 /* less ringing at the edge */
      g *= soft;
      if (w == W_PULSE) {                                                            /* 25 percent pulse: saw minus shifted saw */
        for (int i = 0; i < TL; i++) a[i] += g * (q[(h * i) & (TL - 1)] - q[(h * (i + TL / 4)) & (TL - 1)]);
      } else {
        for (int i = 0; i < TL; i++) a[i] += g * q[(h * i) & (TL - 1)];
      }
    }
    for (int i = 0; i < TL; i++) if (absf(a[i]) > pk) pk = absf(a[i]);
    for (int i = 0; i <= TL; i++) W[w][m][i] = (int16_t)(a[i & (TL - 1)] / pk * 30000.f);
  }
}

/* ---------- sounds ---------- */
typedef struct {
  uint8_t fm, wave, sh;                       /* sh: the FM modulator runs at 2^sh times the note */
  float idx, idxSus, idxDec;                  /* FM depth in cycles, sustain part, decay s */
  float atk, dec, sus, rel;                   /* s, s to -26 dB, level, s to -26 dB */
  float cut, cutEnv, cutAtk, cutDec, res;     /* octaves from 1 kHz, octaves, s, s, 0..1 */
  float gate, cho, echo, level;               /* part of the step, chorus send, echo send */
} Sound;
#define NS 8
static const Sound SND[NS] = {
  /* Bass    */ { 0, W_SAW,   0, 0, 0, 0,          .003f, .60f, .55f, .08f,  -1.0f, 1.9f, .002f, .16f, .22f,  .86f, 0.f,  0.f,  1.05f },
  /* Pluck   */ { 0, W_SAW,   0, 0, 0, 0,          .0015f,.62f, 0.f,  .26f,  -1.0f, 3.1f, .001f, .13f, .28f,  .80f, 0.f,  .36f, 1.38f },
  /* Keys    */ { 1, 0,       0, .27f, .30f, .40f, .002f, 1.9f, .10f, .30f,   3.0f, 0.f,  .001f, .20f, 0.f,   .92f, .55f, 0.f,  .58f },
  /* Glass   */ { 1, 0,       2, .30f, .04f, .22f, .0015f,1.9f, 0.f,  1.2f,   3.4f, 0.f,  .001f, .20f, 0.f,   .90f, .25f, .40f, .42f },
  /* Organ   */ { 0, W_ORGAN, 0, 0, 0, 0,          .006f, .20f, .92f, .06f,   2.2f, 0.f,  .001f, .20f, 0.f,   .92f, .60f, 0.f,  .50f },
  /* Strings */ { 0, W_SAW,   0, 0, 0, 0,          .160f, .80f, .86f, .75f,   1.0f, .5f,  .120f, .70f, .05f, 1.02f, .95f, 0.f,  .39f },
  /* Brass   */ { 0, W_SAW,   0, 0, 0, 0,          .018f, .60f, .60f, .14f,  -.70f, 2.5f, .030f, .30f, .12f,  .84f, .30f, 0.f,  .76f },
  /* Chip    */ { 0, W_PULSE, 0, 0, 0, 0,          .001f, .30f, .30f, .05f,   2.6f, 0.f,  .001f, .20f, 0.f,   .70f, 0.f,  .28f, 1.15f },
};

/* ---------- chords, rhythms ---------- */
static const uint8_t CHN[ST12]     = { 1, 3, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 };           /* notes in a block chord */
static const uint8_t CHA[ST12]     = { 1, 2, 3, 3, 3, 3, 4, 4, 4, 4, 4, 4 };           /* different notes for an arpeggio */
static const uint8_t CHT[ST12][4]  = {
  { 0, 0, 0, 0 }, { 0, 7, 12, 0 }, { 0, 2, 7, 12 }, { 0, 5, 7, 12 }, { 0, 4, 7, 12 }, { 0, 3, 7, 12 },
  { 0, 4, 7, 11 }, { 0, 3, 7, 10 }, { 0, 4, 7, 10 }, { 0, 4, 11, 14 }, { 0, 3, 10, 14 }, { 0, 3, 6, 9 } };
static const uint16_t RHY[ST12] = {                                                    /* bit 0 = step 1; few hits to many */
  0x0001, 0x0101, 0x1041, 0x4444, 0x1111, 0x1449, 0x4949, 0x54A9, 0x5555, 0x6D6D, 0xDDDD, 0xFFFF };
#define OWN ST12                             /* after these: the rhythm that the user tapped */

/* ---------- state ---------- */
typedef struct { uint32_t ph, inc; float amp, vel, fenv, idx; uint32_t gate; uint8_t stage, mip; } Voice;
typedef struct {
  Voice v[NV];
  float ic1, ic2, fe, feT, cutS, g, flash, sideFlash;
  float dk, rk, xk, ck, ak, tn4, xs; int32_t key;       /* worked out only when the sound or tone changes */
  uint8_t rr, tn, on, sideLv, pend, man, chordHit;
  uint8_t tone[8], order[16], olen; int8_t ap, last;
  uint32_t idle; uint16_t seed;
} Chan;
static Chan  C[CH];
static int32_t P[CH][NP];                    /* what the user has set */
static int32_t G[NG];
static int8_t  hist[CH][16][4] __attribute__((aligned(4)));              /* notes played at each step, semitones above the root, -1 = none */
static struct { uint8_t down, used; uint32_t t, rep; } B[NB];
static uint32_t now, stepPh, stepInc, swingThr, barTill, sweepT;
static int  playing, step, fired, heldT = -1, func, sel, catchMode, barVal, barMax, nTab, nFm, turn, sweepD;
static float fpos[4] = { .8f, .8f, .8f, .8f }, anchor[4], master, echoS, spaceS;
static uint8_t live[4];
static uint8_t led[8];                       /* 0-3 track, 4-7 side (4 = lowest) */
static uint16_t own[CH];                     /* tapped rhythms, one bit for each step, 0 = none */
static uint32_t stepAbs, hitAt[CH], tapAt[CH];   /* steps since the start; the last step that sounded, and the last that was tapped */
static int   rec, recNew, hs = -1;           /* tapping is on; the channels with no tap yet; the step for a tapped note */
static float tapLate;                        /* how late the player hears the sound, s (the host sets it) */
static int   ease;                           /* the processor is late (the host sets it): 1 = old notes end sooner, 2 and 3 = a chord has one or two notes fewer */
static int   menu, used, song = -1, nextSong = -1, events;   /* the song buttons are open; the filled places; this song; the song for the next bar */
static uint16_t rhythm(int c) { int r = P[c][P_RHYTHM]; return r < OWN ? RHY[r] : own[c] ? own[c] : RHY[4]; }

static uint32_t blocks(float s) { float b = s * blkRate; return b < 1.f ? 1u : (uint32_t)b; }
static float coef(float s) { float x = 1.f / (s * blkRate); return x > 1.f ? 1.f : 1.f - exp2x(-1.44269504f * x); }

static void tempo(void) {
  float sps = sr * 15.f / (float)G[G_BPM];
  stepInc = (uint32_t)(4294967296.f * (float)BLK / sps);
  swingThr = (uint32_t)(4294967296.f * (float)G[G_SWING] / 1000.f * .5f);
}

/* ---------- arpeggios ---------- */
static void build(int c) {                   /* list the chord notes over two octaves, low to high, then the order to play them */
  Chan *k = &C[c]; int ch = P[c][P_CHORD], n = CHA[ch], m = 0;
  for (int o = 0; o < 2; o++) for (int i = 0; i < n; i++) k->tone[m++] = (uint8_t)(CHT[ch][i] + 12 * o);
  for (int i = 1; i < m; i++) for (int j = i; j > 0 && k->tone[j] < k->tone[j - 1]; j--) { uint8_t t = k->tone[j]; k->tone[j] = k->tone[j - 1]; k->tone[j - 1] = t; }
  k->tn = (uint8_t)m;
  uint8_t *o = k->order; int l = 0, sh = P[c][P_SHAPE];
  if (P[c][P_MODE] == M_RANDOM) return;
  if (sh == 1 && m > 2) { for (int i = 0; i < m; i++) o[l++] = i; for (int i = m - 2; i > 0; i--) o[l++] = i; }
  else if (sh == 2 && m > 3) { for (int i = 0; i + 2 < m; i++) { o[l++] = i; o[l++] = i + 2; } }
  else if (sh == 3 && m > 2) { for (int i = 1; i < m; i++) { o[l++] = 0; o[l++] = i; } }
  else if (sh == 4 && m > 2) { for (int i = 0, j = m - 1; i <= j; i++, j--) { o[l++] = i; if (i < j) o[l++] = j; } }
  else for (int i = 0; i < m; i++) o[l++] = i;
  k->olen = (uint8_t)l; if (k->ap >= l) k->ap = 0;
}
static void loop_order(int c) {              /* the random loop comes from one small number, so that an undo gives the same loop */
  Chan *k = &C[c]; uint32_t r = (k->seed + 1u) * 2654435761u; k->olen = 8;
  for (int i = 0; i < 8; i++) { int t; do { r ^= r << 13; r ^= r >> 17; r ^= r << 5; t = (int)(r >> 8 & 7); } while (i && t == k->order[i - 1]); k->order[i] = (uint8_t)t; }
}
static void reseed(int c) { C[c].seed = (uint16_t)rnd(); loop_order(c); }
static void arp_reset(int c) {
  Chan *k = &C[c]; int up = P[c][P_DIR] > 0;
  k->last = up ? -1 : (int8_t)k->tn;
  if (up) k->ap = (int8_t)(k->olen - 1); else k->ap = (P[c][P_MODE] == M_ARP && P[c][P_SHAPE] == 1) ? (int8_t)k->tn : 0;
}
static int arp_next(int c) {
  Chan *k = &C[c]; int d = P[c][P_DIR] > 0 ? 1 : -1, n = k->tn, t;
  if (P[c][P_MODE] == M_RANDOM && P[c][P_RTYPE] != 1) {
    if (P[c][P_RTYPE] == 0) {                /* dice: any note, leans high or low */
      do { t = rndn(n); int u = rndn(n); if (rndn(2)) t = d > 0 ? (u > t ? u : t) : (u < t ? u : t); } while (n > 1 && t == k->last);
    } else {                                 /* walk: next-door notes, mostly in the set direction */
      int r = rndn(100); t = k->last + (r < 68 ? d : r < 92 ? -d : 2 * d);
      if (t >= n) t = d > 0 ? rndn(2) : n - 2;
      if (t < 0) t = d > 0 ? 1 : n - 1 - rndn(2);
      t = clampi(t, 0, n - 1);
    }
  } else {
    int l = k->olen ? k->olen : 1; int a = k->ap + d; a = a >= l ? 0 : a < 0 ? l - 1 : a; k->ap = (int8_t)a;
    t = k->order[a]; if (t >= n) t %= n;
  }
  k->last = (int8_t)t; return t;
}

/* ---------- notes ---------- */
static int base_note(int c) { return 12 * (P[c][P_OCT] + 1) + P[c][P_ROOT] + G[G_KEY]; }
static void pitch(Voice *v, int note) {
  float f = 440.f * exp2x((float)(note - 69) * .083333333f);
  while (f > sr * .24f) f *= .5f;
  v->inc = (uint32_t)(f * (4294967296.f / sr));
  int m = 0; float lim = sr / 256.f; while (m < MIPS - 1 && f > lim) { lim *= 2.f; m++; } v->mip = (uint8_t)m;
}
static void note_on(int c, int i, int semi, float vel, uint32_t gate) {
  Voice *v = &C[c].v[i];
  pitch(v, base_note(c) + semi);
  if (!v->stage || v->amp * v->vel < .0008f) { v->ph = 0; v->amp = 0; v->idx = .7f; } else v->amp = v->amp * v->vel / vel;
  v->vel = vel; v->stage = 1; v->gate = gate; v->fenv = 1.f;
}
static void release(int c) { for (int i = 0; i < NV; i++) if (C[c].v[i].stage) C[c].v[i].stage = 3; }
static const float NGAIN[5] = { 0, 1.f, .78f, .64f, .56f };
static void trig(int c, float vel, uint32_t gate) {
  Chan *k = &C[c]; int8_t *h = hist[c][hs >= 0 ? hs : step];
  h[0] = h[1] = h[2] = h[3] = -1;
  if (P[c][P_MODE] == M_CHORD) {
    int ch = P[c][P_CHORD], n = CHN[ch];
    for (int i = 0; i < NV; i++) {
      if (i < n) { note_on(c, i, CHT[ch][i], vel * NGAIN[n], gate); h[i] = (int8_t)CHT[ch][i]; }
      else if (k->v[i].stage) k->v[i].stage = 3;
    }
    k->chordHit = (uint8_t)n;
  } else {
    int t = arp_next(c);
    for (int i = 0; i < NV; i++) if (k->v[i].stage && k->v[i].stage < 3 && i != k->rr) k->v[i].stage = 3;
    note_on(c, k->rr, k->tone[t], vel, gate); h[0] = (int8_t)k->tone[t];
    k->rr = (uint8_t)((k->rr + 1) & (NV - 1)); k->chordHit = 0; k->sideLv = (uint8_t)(t * 4 / k->tn);
  }
  k->feT = 1.f; k->flash = 1.f; k->sideFlash = 1.f; k->pend = 0;
}
static int gated(int c) { for (int i = 0; i < NV; i++) if (C[c].v[i].stage == 1 || C[c].v[i].stage == 2) return 1; return 0; }
static float loud(int c) { float m = 0; for (int i = 0; i < NV; i++) { float a = C[c].v[i].amp * C[c].v[i].vel; if (a > m) m = a; } return m; }
static void edited(int c, int retrig) {      /* a change must be heard now, and in time */
  Chan *k = &C[c];
  if (P[c][P_MODE] == M_CHORD && gated(c) && !retrig) {
    int ch = P[c][P_CHORD], n = CHN[ch]; uint32_t g = 0; float vel = .5f;
    for (int i = 0; i < NV; i++) if (k->v[i].stage && k->v[i].stage < 3) { g = k->v[i].gate; vel = k->v[i].vel; }
    for (int i = 0; i < NV; i++) {
      Voice *v = &k->v[i];
      if (i < n) { if (v->stage && v->stage < 3) pitch(v, base_note(c) + CHT[ch][i]); else note_on(c, i, CHT[ch][i], vel, g); }
      else if (v->stage) v->stage = 3;
    }
    if (loud(c) > .16f) return;
  }
  k->pend = 1;
}
static uint32_t gate_for(int c, int s) {     /* hold until the next hit of this rhythm */
  uint16_t r = rhythm(c); int d = 1; while (d < 16 && !(r >> ((s + d) & 15) & 1)) d++;
  if (P[c][P_MODE] != M_CHORD && d > 4) d = 4;
  if (playing && G[G_TURN] && s + d > 16) d = 16 - s;
  float sec = (float)d * 15.f / (float)G[G_BPM] * SND[P[c][P_SOUND]].gate;
  return blocks(sec < .03f ? .03f : sec);
}
static void next_turn(int first) {
  int c = first ? CH - 1 : turn;
  for (int i = 0; i < CH; i++) { c = (c + 1) & (CH - 1); if (!P[c][P_MUTE]) break; }
  turn = c; arp_reset(c);
}
static float accent(int s) { return !(s & 3) ? 1.f : (s & 1) ? .70f : .84f; }
static void go_song(int n);
static void fire(int s) {
  if (playing && s == 0 && nextSong >= 0) go_song(nextSong);
  if (playing && G[G_TURN] && s == 0) { if (turn < 0) next_turn(1); else next_turn(0); }
  for (int c = 0; c < CH; c++) {
    Chan *k = &C[c];
    int hit = rhythm(c) >> s & 1, solo = !playing;
    if (playing && hitAt[c] == stepAbs) { k->pend = 0; continue; }   /* the user has just tapped this step */
    if (solo ? !k->man : ((P[c][P_MUTE] || (G[G_TURN] && c != turn)) && !(k->pend && heldT == c))) { if (!k->man) k->pend = 0; if (!solo) hist[c][s][0] = hist[c][s][1] = hist[c][s][2] = hist[c][s][3] = -1; continue; }
    if (hit || k->pend) { trig(c, accent(s), gate_for(c, s)); hitAt[c] = stepAbs; }
    else hist[c][s][0] = hist[c][s][1] = hist[c][s][2] = hist[c][s][3] = -1;
  }
}

/* ---------- what the lights show for a moment after a change ---------- */
static void bar(int v, int max) { barVal = v; barMax = max; barTill = now + blocks(.8f); }
static void sweep(int d) { sweepD = d; sweepT = now + blocks(.32f); barTill = now; }

/* ---------- controls ---------- */
static void layer_change(void) { for (int i = 0; i < 4; i++) { live[i] = 0; anchor[i] = fpos[i]; } }
static void rewind_steps(void) { step = 0; stepPh = 0; fired = 0; stepAbs = 1600; for (int c = 0; c < CH; c++) hitAt[c] = 0; }
static void start(void) { playing = 1; turn = -1; rewind_steps(); for (int c = 0; c < CH; c++) { C[c].man = 0; C[c].pend = 0; arp_reset(c); } }
static void stop(void) { playing = 0; rec = 0; for (int c = 0; c < CH; c++) { release(c); C[c].man = 0; C[c].pend = 0; } if (nextSong >= 0) go_song(nextSong); }
static void set_mode(int c, int m) { P[c][P_MODE] = m; if (m == M_RANDOM) reseed(c); build(c); arp_reset(c); edited(c, 1); }
static void arp_dir(int c, int d) {
  sweep(d);
  if (P[c][P_MODE] == M_CHORD) { P[c][P_DIR] = d; set_mode(c, M_ARP); return; }
  if (P[c][P_DIR] != d) { P[c][P_DIR] = d; return; }
  if (P[c][P_MODE] == M_ARP) { P[c][P_SHAPE] = (P[c][P_SHAPE] + 1) % 5; build(c); }
  else { P[c][P_RTYPE] = (P[c][P_RTYPE] + 1) % 3; reseed(c); }
  arp_reset(c); edited(c, 1);
}
/* ---------- undo ----------
   Before each change, keep a copy of the settings. One push of a button is one change. One movement of one fader is one change.
   Undo is for edits: it leaves the levels, on and off, and the volume as they are, except after the host has loaded new settings. */
#define NU 33                                /* 32 changes back, in 4.2 KB */
typedef struct { int16_t p[CH][NP], g[NG], song, all; uint16_t seed[CH], own[CH]; } Snap;
static void copy(Snap *d, const Snap *s) { int16_t *a = &d->p[0][0]; const int16_t *b = &s->p[0][0]; for (unsigned i = 0; i < sizeof(Snap) / 2; i++) a[i] = b[i]; }
static Snap     past[NU];                    /* a ring: uBack steps behind uPos, uFwd steps ahead of it */
static int      uPos, uBack, uFwd, uKey = -1, uNew;
static uint32_t uT;
static void keep(Snap *s) {
  for (int c = 0; c < CH; c++) { for (int i = 0; i < NP; i++) s->p[c][i] = (int16_t)P[c][i]; s->seed[c] = C[c].seed; s->own[c] = own[c]; }
  for (int i = 0; i < NG; i++) s->g[i] = (int16_t)G[i];
  s->song = (int16_t)song;
}
static void change(int all) {                /* call this before a change */
  if (uKey >= 0 && !uNew) return;            /* the same fader movement goes on */
  uNew = 0; keep(&past[uPos]); past[uPos].all = (int16_t)all; uPos = (uPos + 1) % NU; if (uBack < NU - 1) uBack++;
  uFwd = 0;
}
static void moving(int key) {                /* a rest of 0.8 s ends a fader movement */
  if (key != uKey || now - uT > blocks(.8f)) { uKey = key; uNew = 1; }
  uT = now;
}
static void restore(const Snap *s, int all) {
  int beat = G[G_BPM] != s->g[G_BPM] || G[G_SWING] != s->g[G_SWING], order = G[G_TURN] != s->g[G_TURN], key = G[G_KEY] != s->g[G_KEY];
  for (int i = 0; i < NG; i++) if (i != G_MASTER) G[i] = s->g[i];
  if (beat) tempo();
  if (all) song = s->song;
  if (order) { turn = -1; if (playing && G[G_TURN]) next_turn(1); }
  for (int c = CH - 1; c >= 0; c--) {
    int32_t *p = P[c]; int note = key, type = 0, any = 0;
    for (int i = 0; i < NP; i++) {
      if (p[i] == s->p[c][i] || (!all && (i == P_VOL || i == P_MUTE))) continue;
      p[i] = s->p[c][i]; any = 1;
      if (i == P_ROOT || i == P_OCT || i == P_CHORD) note = 1;
      if (i == P_SOUND || i == P_MODE || i == P_SHAPE || i == P_RTYPE) type = 1;
      if (i == P_MUTE && p[i]) release(c);
    }
    if (own[c] != s->own[c]) { own[c] = s->own[c]; if (p[P_RHYTHM] == OWN) any = 1; }
    if (C[c].seed != s->seed[c]) { C[c].seed = s->seed[c]; if (p[P_MODE] == M_RANDOM) type = 1; }
    if (note || type) { build(c); if (p[P_MODE] == M_RANDOM) loop_order(c); }
    if (type) arp_reset(c);
    if (note || type) edited(c, type || p[P_MODE] != M_CHORD);
    if (any) sel = c;
  }
  layer_change(); uKey = -1; recNew = 15;
}
static void undo(void) {
  if (!uBack) return;
  if (!uFwd) keep(&past[uPos]);              /* so that redo can come back to here */
  uPos = (uPos + NU - 1) % NU; uBack--; uFwd++; restore(&past[uPos], past[uPos].all); sweep(-1);
}
static void redo(void) {
  if (!uFwd) return;
  int all = past[uPos].all; uPos = (uPos + 1) % NU; uBack++; uFwd--; restore(&past[uPos], all); sweep(1);
}

/* ---------- permanent memory: the songs stay when the power is off ----------
   Two pages of the chip's flash are a log. A save adds one record, which takes about 1.5 ms, so the sound goes on.
   A record counts only when its check number is correct, so a power cut during a save cannot break an older song.
   Records 0 to 3 are the songs. Record 4 has the settings from the last power-off. */
#define FPAGE  4096
#define RWORDS 36
#define RECS   28
typedef struct { uint8_t n, v; uint16_t z; uint32_t seq; Snap s; uint16_t zz; uint32_t crc; } Rec;
typedef union { Rec r; uint32_t w[RWORDS]; } Cell;
_Static_assert(sizeof(Rec) == 4 * RWORDS && RECS * RWORDS * 4 <= FPAGE, "record size");
#ifdef SP1                                   /* the device layer gives these three: two pages of 4096 bytes, empty = 0xFFFFFFFF */
#include "core.h"
#else                                        /* the browser and the tests: a copy with the rules of the chip. A write can only clear bits, and only a wipe sets them */
static uint32_t chip[2 * FPAGE / 4];
static int      cut = -1;                    /* for tests: the power fails after this many writes, in the middle of the last one */
static const uint32_t *chip_map(void) { return chip; }
static void chip_write(int w, uint32_t v) { if (!cut) return; if (cut > 0 && !--cut) v |= rnd(); chip[w] &= v; }
static void chip_wipe(int p) { if (!cut) return; int bad = cut > 0 && !--cut; for (int i = 0; i < FPAGE / 4; i++) chip[p * (FPAGE / 4) + i] |= bad ? rnd() : 0xFFFFFFFFu; }
#endif
static int      where[5] = { -1, -1, -1, -1, -1 }, page, toWipe;   /* the newest record of each song; the page in use */
static uint32_t seqNo, quietAt;
static const Rec *rec_at(int i) { return (const Rec *)(const void *)(chip_map() + i / RECS * (FPAGE / 4) + i % RECS * RWORDS); }
static int blank(int i) { const uint32_t *w = (const uint32_t *)(const void *)rec_at(i); for (int k = 0; k < RWORDS; k++) if (w[k] != 0xFFFFFFFFu) return 0; return 1; }
static uint32_t check(const Rec *r) {        /* CRC-32 */
  const uint8_t *b = (const uint8_t *)r; uint32_t c = 0xFFFFFFFFu;
  for (unsigned i = 0; i < sizeof(Rec) - 4; i++) { c ^= b[i]; for (int k = 0; k < 8; k++) c = c >> 1 ^ (c & 1 ? 0xEDB88320u : 0u); }
  return ~c;
}
static int valid(int i) { const Rec *r = rec_at(i); return r->v == 1 && r->n < 5 && r->crc == check(r); }
static int free_rec(int p) {                 /* the first empty record after the last used one, -1 = the page is full */
  for (int i = RECS - 1; i >= 0; i--) if (!blank(p * RECS + i)) return i + 1 < RECS ? p * RECS + i + 1 : -1;
  return p * RECS;
}
static int put(int i, int n, uint32_t seq, const Snap *s) {
  Cell x; x.r.n = (uint8_t)n; x.r.v = 1; x.r.z = x.r.zz = 0; x.r.seq = seq; copy(&x.r.s, s); x.r.crc = check(&x.r);
  int at = i / RECS * (FPAGE / 4) + i % RECS * RWORDS;
  for (int w = 0; w < RWORDS; w++) chip_write(at + w, x.w[w]);
  if (!valid(i)) return 0;                   /* read it back: a save counts only when it is really there */
  where[n] = i; return 1;
}
static void wipe(int p) { if (free_rec(p) != p * RECS) chip_wipe(p); }
static void scan(void) {                     /* find the newest record of each song, and the page that has them all */
  uint32_t best[5] = { 0, 0, 0, 0, 0 }; int count[2] = { 0, 0 };
  seqNo = 0; for (int n = 0; n < 5; n++) where[n] = -1;
  for (int i = 0; i < 2 * RECS; i++) if (valid(i)) { const Rec *r = rec_at(i); if (r->seq > best[r->n]) best[r->n] = r->seq; if (r->seq > seqNo) seqNo = r->seq; }
  for (int i = 0; i < 2 * RECS; i++) if (valid(i) && rec_at(i)->seq == best[rec_at(i)->n]) count[i / RECS]++;
  int f0 = free_rec(0), f1 = free_rec(1); f1 = f1 < 0 ? -1 : f1 - RECS;   /* if both pages have them all: the one with more space */
  page = count[1] > count[0] || (count[1] == count[0] && f1 >= 0 && (f0 < 0 || f1 < f0));
  for (int i = page * RECS; i < (page + 1) * RECS; i++) if (valid(i) && rec_at(i)->seq == best[rec_at(i)->n]) where[rec_at(i)->n] = i;
}
static int store(int n, const Snap *s) {     /* one page always has the newest record of every song, also when the power fails here */
  int i = free_rec(page);
  if (i < 0) {                               /* the page is full: take the newest records to the other page */
    int old = page; page = !page; wipe(page);
    for (int k = 0; k < 5; k++) if (k != n && where[k] >= 0 && where[k] / RECS == old) {
      const Rec *r = rec_at(where[k]); int j = free_rec(page);
      if (j < 0 || !put(j, k, r->seq, &r->s)) { scan(); return 0; }
    }
    i = free_rec(page);
  }
  if (i < 0 || !put(i, n, seqNo + 1, s)) return 0;
  seqNo++; toWipe = 1; return 1;
}
static void store_tick(void) {               /* a wipe takes 85 ms of the chip's time, so do it after 3 s of silence */
  if (!toWipe) return;
  if (playing || C[0].on || C[1].on || C[2].on || C[3].on) quietAt = now;
  else if (now - quietAt > blocks(3.f)) { toWipe = 0; int here = 1; for (int k = 0; k < 5; k++) here &= where[k] < 0 || where[k] / RECS == page; if (here) wipe(!page); }
}

/* ---------- songs: four places to save ---------- */
#define NSONG 4
enum { E_SAVED = 1, E_SONG, E_NEXT, E_EMPTY, E_FAILED };
static Snap     slot[NSONG], io;
static uint32_t menuT;
static int      pickT = -1, saves;
static void event(int kind, int n) { events = ((events >> 8) + 1) << 8 | kind << 4 | n; }
static void go_song(int n) {
  int was = sel; nextSong = -1; uKey = -1; change(1);
  for (int c = 0; c < CH; c++) release(c);
  restore(&slot[n], 1); song = n; sel = was; turn = -1;
  for (int c = 0; c < CH; c++) { C[c].pend = 0; arp_reset(c); }
  event(E_SONG, n);
}
/* The write itself can wait. On the SP-1 a slow thread does it, so that the sound goes on; in the browser it happens at once.
   Each number has one writer: the sound side counts up want, the slow side answers with did and good. */
static volatile uint8_t want[NSONG], did[NSONG], good[NSONG];
static uint8_t  told[NSONG];
static void save_song(int n) { song = n; keep(&slot[n]); used |= 1 << n; saves++; want[n]++; }
EXPORT void core_work(void) {                /* the slow side */
  static Snap s;
  for (int n = 0; n < NSONG; n++) if (did[n] != want[n]) {
    uint8_t w; do { w = want[n]; copy(&s, &slot[n]); } while (w != want[n]);   /* again, if the sound side changed it during the copy */
    good[n] = (uint8_t)store(n, &s); did[n] = w;
  }
  store_tick();
}
static void answers(void) {                  /* the sound side: say when a song is really in the memory */
  for (int n = 0; n < NSONG; n++) if (told[n] != did[n]) { told[n] = did[n]; if (good[n]) bar(3, 4); event(good[n] ? E_SAVED : E_FAILED, n); }
}
static void menu_tick(void) {                /* hold a song button: the side lights fill, then the song is saved. A filled place needs a longer hold */
  if (!menu) return;
  if (pickT >= 0) {
    float h = (float)(now - B[pickT].t) / blkRate, need = used >> pickT & 1 ? 1.6f : .9f;
    menuT = now;
    if (h >= need) { save_song(pickT); pickT = -1; menu = 0; }
    else if (h > .35f) { barVal = (int)(h / need * 100.f); barMax = 101; barTill = now + 3; }
  } else if (now - menuT > blocks(6.f)) menu = 0;
}

/* ---------- tap a rhythm: the nearest step gets a hit, and the steps since the last tap become empty. So a new try replaces the old one ---------- */
static void pad(int c) {
  float at = (float)stepPh * (1.f / 4294967296.f) - tapLate * (float)G[G_BPM] * (1.f / 15.f), sw = (float)G[G_SWING] * .0005f, best = 99.f; int j = 0;
  for (int i = -8; i < 2; i++) { float d = absf(at - (float)i - (((step + i) & 1) ? sw : 0.f)); if (d < best) { best = d; j = i; } }
  uint32_t n = stepAbs + (uint32_t)j, gap = n - tapAt[c]; int s = (int)(n & 15);
  sel = c;
  if (recNew >> c & 1) {                     /* the first tap starts a new rhythm, and turns the channel on */
    recNew &= ~(1 << c); uKey = -1; change(0); own[c] = 0; P[c][P_RHYTHM] = OWN; P[c][P_MUTE] = 0; gap = 99;
  }
  if (!gap) return;                          /* two taps on one step */
  if (gap < 16) for (uint32_t i = tapAt[c] + 1; i != n; i++) own[c] &= (uint16_t)~(1u << (i & 15));
  own[c] |= (uint16_t)(1u << s); tapAt[c] = n;
  if (hitAt[c] == n) return;                 /* the rhythm has just played this step */
  hs = s; trig(c, accent(s), gate_for(c, s)); hs = -1; hitAt[c] = n;
}

static int      rockId = -1;                 /* the last rocker push with nothing held, for the double push */
static uint32_t rockT;
static void shuffle(int d) {                 /* each channel that plays an arpeggio gets a different type and goes the way of the push */
  int any = 0; for (int c = 0; c < CH; c++) any |= P[c][P_MODE] != M_CHORD;
  if (!any) return;
  change(0); rng ^= now * 2654435761u; if (!rng) rng = 1;
  for (int c = 0; c < CH; c++) {
    int32_t *p = P[c]; if (p[P_MODE] == M_CHORD) continue;
    int old = p[P_MODE] == M_ARP ? p[P_SHAPE] : 5 + p[P_RTYPE], t; do t = rndn(8); while (t == old);
    if (t < 5) { p[P_MODE] = M_ARP; p[P_SHAPE] = t; } else { p[P_MODE] = M_RANDOM; p[P_RTYPE] = t - 5; reseed(c); }
    p[P_DIR] = d; build(c); arp_reset(c);
  }
  sweep(d);
}
EXPORT void core_button(int id, int dn) {
  dn = dn != 0;
  if (id < 0 || id >= NB || B[id].down == dn) return;
  B[id].down = (uint8_t)dn; uKey = -1;
  if (dn) { B[id].t = now; B[id].used = 0; B[id].rep = now + blocks(.38f); if (id != rockId) rockId = -1; }
  if (id <= T4) {
    if (dn) {
      if (func) { B[FUNC].used = B[id].used = 1; sel = id; change(0); P[id][P_SOUND] = (P[id][P_SOUND] + 1) % NS; bar(P[id][P_SOUND], NS); if (playing) edited(id, 1); else { step = 0; trig(id, .9f, blocks(.5f)); } menu = 0; return; }
      if (rec) { pad(id); return; }
      if (menu) { pickT = id; menuT = now; return; }
      if (heldT >= 0 && !playing) { C[heldT].man = 0; release(heldT); }
      heldT = sel = id; layer_change();
      if (!playing) { int one = 1; for (int c = 0; c < CH; c++) if (C[c].man) one = 0; C[id].man = 1; C[id].pend = 1; arp_reset(id); if (one) rewind_steps(); }
    } else if (pickT == id) {                /* a short push on a song button: go to that song, at the next bar if the sound plays */
      uint32_t h = now - B[id].t; pickT = -1; menuT = now;
      if (h < blocks(.35f)) {
        if (!(used >> id & 1)) event(E_EMPTY, id);
        else { menu = 0; if (playing) { nextSong = id; event(E_NEXT, id); } else go_song(id); }
      }
    } else if (heldT == id) {
      if (!playing) { C[id].man = 0; release(id); }
      else if (!B[id].used && now - B[id].t < blocks(.35f)) { P[id][P_MUTE] ^= 1; if (P[id][P_MUTE]) release(id); else C[id].pend = 1; }
      heldT = -1; layer_change();
    }
    return;
  }
  if (id == FUNC) {
    if (dn) { if (heldT >= 0) { B[heldT].used = 1; change(0); set_mode(heldT, (P[heldT][P_MODE] + 1) % 3); } else { func = 1; layer_change(); } }
    else if (func) {
      func = 0; layer_change();
      if (B[FUNC].used || now - B[FUNC].t >= blocks(.35f)) return;
      if (rec) rec = 0; else { menu = !menu; menuT = now; pickT = -1; }   /* a tap: open or close the song buttons, or end the tapping */
    }
    return;
  }
  if (!dn) return;
  if (func) B[FUNC].used = 1;
  if (func || id != PLAY) { menu = 0; pickT = -1; }
  if (heldT >= 0) B[heldT].used = 1;
  int d = (id == VUP || id == RUP) ? 1 : -1;
  if (id == PLAY) {                          /* Play and the track buttons share one input on the hardware, so no Track + Play */
    if (heldT >= 0) return;
    if (func) { B[FUNC].used = 1; change(0); G[G_TURN] ^= 1; turn = -1; if (G[G_TURN]) { sweep(1); if (playing) next_turn(1); } else bar(3, 4); return; }
    if (menu) { menu = 0; pickT = -1; rec = 1; recNew = 15; if (!playing) start(); return; }
    if (rec) { rec = 0; return; }
    if (playing) stop(); else start();
  } else if (id == VDN || id == VUP) {
    if (heldT >= 0) { int o = clampi(P[heldT][P_OCT] + d, 1, 6); if (o != P[heldT][P_OCT]) { change(0); P[heldT][P_OCT] = o; edited(heldT, P[heldT][P_MODE] != M_CHORD); } bar(o - 1, 6); }
    else if (func) { if (d < 0) undo(); else redo(); }   /* Function has its own input, so this is safe; minus and plus share one, so both at once is not */
    else { G[G_MASTER] = clampi(G[G_MASTER] + d, 0, 16); bar(G[G_MASTER], 17); }
  } else {
    if (heldT >= 0) { rockId = -1; change(0); arp_dir(heldT, d); }
    else if (func) { int k = clampi(G[G_KEY] + d, -12, 12); if (k != G[G_KEY]) { change(0); G[G_KEY] = k; for (int c = 0; c < CH; c++) edited(c, 0); } bar(k + 12, 25); }
    else {                                   /* nothing held: one push does nothing, so a push in a pocket is safe; two fast pushes the same way shuffle */
      int twice = rockId == id && now - rockT < blocks(.40f);
      rockId = twice ? -1 : id; rockT = now;
      if (twice) shuffle(d);
    }
  }
}
static int positions(int c, int f) { return f == 2 && own[c] ? 13 : 12; }   /* the top of the rhythm fader is the tapped rhythm */
static int stepped(float p, int cur, int n) {   /* n positions, with a small dead band so that a value does not flicker */
  int s = clampi((int)(p * (float)n), 0, n - 1);
  if (s == cur) return cur;
  float edge = (float)(s > cur ? s : s + 1) / (float)n;
  return absf(p - edge) < .008f && (s - cur == 1 || cur - s == 1) ? cur : s;
}
static float stored(int f) {
  if (heldT >= 0) return f == 3 ? (float)P[heldT][P_TONE] / 1000.f : ((float)P[heldT][f == 0 ? P_ROOT : f == 1 ? P_CHORD : P_RHYTHM] + .5f) / (float)positions(heldT, f);
  if (func) return f == 0 ? (float)(G[G_BPM] - 60) / 120.f : (float)G[f] / 1000.f;
  return (float)P[f][P_VOL] / 1000.f;
}
EXPORT void core_fader(int f, float p) {
  if (f < 0 || f > 3) return;
  p = clampf(p, 0, 1); float was = fpos[f]; fpos[f] = p;
  if (!live[f]) {
    float s = stored(f);
    if (catchMode) { if (absf(p - s) > .025f && (was - s) * (p - s) > 0) { if (heldT >= 0) B[heldT].used = 1; return; } }
    else if (absf(p - anchor[f]) < .012f) return;
    live[f] = 1;
  }
  int32_t v = (int32_t)(p * 1000.f + .5f);
  if (heldT >= 0) {
    int c = heldT; B[c].used = 1; moving(c * 4 + f);
    if (f == 3) { if (v != P[c][P_TONE]) { change(0); P[c][P_TONE] = v; } bar(v, 1001); return; }
    int id = f == 0 ? P_ROOT : f == 1 ? P_CHORD : P_RHYTHM, n = stepped(p, P[c][id], positions(c, f));
    if (n != P[c][id]) { change(0); P[c][id] = n; if (f == 1) build(c); if (f == 2) { C[c].pend |= !playing; } else edited(c, 0); }
    bar(n, positions(c, f));
  } else if (func) {
    B[FUNC].used = 1; moving(16 + f);
    int32_t g = f == 0 ? 60 + (int)(p * 120.f + .5f) : v;
    if (g != G[f]) { change(0); G[f] = g; if (f < 2) tempo(); }
    bar(v, 1001);
  } else P[f][P_VOL] = v;
}

/* ---------- audio ---------- */
#define HB (BLK / 2)
#define ALWAYS static inline __attribute__((always_inline))
static int32_t vb[BLK];                      /* the voices of one channel, 2^27 = full scale */
static float bm[BLK], bd[BLK];               /* mix: middle, and left minus right */
static float ec[HB], ee[HB], sp[HB], wl[HB], wr[HB];   /* effects run at half rate */

ALWAYS int32_t mulh(int32_t a, int32_t b) { return (int32_t)(((int64_t)a * b) >> 32); }
#ifdef __ARM_FEATURE_DSP                     /* read a table with linear interpolation; the SP-1 does both neighbours in one step, and it multiplies and adds in one step */
#include <arm_acle.h>
ALWAYS int32_t look(const int16_t *t, uint32_t p) { uint32_t y, f = (p >> 8) & 0x7fff; __builtin_memcpy(&y, t + (p >> 23), 4); return (int32_t)__smuad((int32_t)y, (int32_t)((0x7fff - f) | f << 16)) >> 15; }
ALWAYS int32_t play_add(int32_t x, int32_t a, const int16_t *t, uint32_t p) { uint32_t y, f = (p >> 8) & 0x7fff; __builtin_memcpy(&y, t + (p >> 23), 4); return __smlawt(a, (int32_t)__smuad((int32_t)y, (int32_t)((0x7fff - f) | f << 16)), x); }
#else
ALWAYS int32_t look(const int16_t *t, uint32_t p) { const int16_t *q = t + (p >> 23); int32_t s = q[0]; return s + (((q[1] - s) * (int32_t)((p >> 8) & 0x7fff)) >> 15); }
ALWAYS int32_t play_add(int32_t x, int32_t a, const int16_t *t, uint32_t p) { return x + (int32_t)(((int64_t)a * (int16_t)look(t, p)) >> 17); }
#endif
#if defined(__clang__) && defined(__arm__)
#define ROLL3 _Pragma("clang loop unroll(disable)")
#define ROLL2 _Pragma("clang loop unroll_count(2)")
#elif defined(__arm__)
#define ROLL3 _Pragma("GCC unroll 2")
#define ROLL2 _Pragma("GCC unroll 2")
#else
#define ROLL3
#define ROLL2
#endif
static void v_table(Voice *v, const int16_t *t, int32_t a, int32_t da) {
  uint32_t p = v->ph; const uint32_t inc = v->inc;
  ROLL2
  for (int i = 0; i < BLK; i++) { vb[i] = play_add(vb[i], a, t, p); a += da; p += inc; }
  v->ph = p;
}
static void v_fm(Voice *v, int sh, int32_t a, int32_t da, int32_t x, int32_t dx) {   /* the modulator runs at 2^sh times the note */
  uint32_t p = v->ph; const uint32_t inc = v->inc;
  ROLL3
  for (int i = 0; i < BLK; i++) { uint32_t c = p + (uint32_t)look(S, p << sh) * (uint32_t)x; x += dx; vb[i] = play_add(vb[i], a, S, c); a += da; p += inc; }
  v->ph = p;
}
/* one resonant low-pass per channel, then the mix; the flags remove the parts that a channel does not use */
ALWAYS void filt(Chan *k, float a1, float a2, float a3, float gm, float gd, float gc, float ge, int side, int cho, int ech) {
  float i1 = k->ic1, i2 = k->ic2; const float in = 1.f / 134217728.f;
  for (int i = 0, j = 0; i < BLK; i += 2, j++) {
    float v3 = (float)vb[i] * in - i2, v1 = a1 * i1 + a2 * v3, x = i2 + a2 * i1 + a3 * v3;
    i1 = v1 + v1 - i1; i2 = x + x - i2;
    v3 = (float)vb[i + 1] * in - i2; v1 = a1 * i1 + a2 * v3; float y = i2 + a2 * i1 + a3 * v3;
    i1 = v1 + v1 - i1; i2 = y + y - i2;
    bm[i] += x * gm; bm[i + 1] += y * gm;
    if (side) { bd[i] += x * gd; bd[i + 1] += y * gd; }
    if (cho || ech) { float h = x + y; if (cho) ec[j] += h * gc; if (ech) ee[j] += h * ge; }
  }
  k->ic1 = absf(i1) < 1e-15f ? 0 : i1; k->ic2 = absf(i2) < 1e-15f ? 0 : i2;
}
static const float PAN[CH] = { 0.f, 0.f, .25f, -.25f };
static void channel(int c) {
  Chan *k = &C[c]; const Sound *s = &SND[P[c][P_SOUND]];
  int any = 0;
  for (int i = 0; i < NV; i++) any |= k->v[i].stage;
  float vol = (float)P[c][P_VOL] * .001f; vol *= vol;
  float gd = vol - k->g; k->g += gd * (absf(gd) > .12f ? .012f : .05f);
  k->on = any != 0;
  if (!any) { if (k->idle > 40) return; k->idle++; } else k->idle = 0;
  int32_t key = P[c][P_TONE] | P[c][P_SOUND] << 12 | P[c][P_MUTE] << 16 | 1 << 20;
  if (key != k->key) {
    float tone = (float)P[c][P_TONE] * .001f - .5f, len = exp2x(tone * 2.6f);
    k->key = key; k->tn4 = tone * 4.f; k->xs = s->idx * exp2x(tone * 2.4f) * 131072.f;
    k->dk = coef(s->dec * len * .333f); k->rk = coef(P[c][P_MUTE] ? .03f : s->rel * .333f * (len > 1.f ? len : .6f + .4f * len));
    k->xk = s->fm ? coef(s->idxDec * len) : 0.f; k->ck = coef(s->cutDec * len); k->ak = coef(s->cutAtk + .0007f);
  }
  for (int i = 0; i < BLK; i++) vb[i] = 0;
  const float lv = s->level * 536870912.f;                                         /* twice the size: play_add halves it */
  for (int i = 0; i < NV; i++) {
    Voice *v = &k->v[i]; if (!v->stage) continue;
    float a0 = v->amp;
    if (v->gate && v->stage < 3 && --v->gate == 0) v->stage = 3;
    if (ease) { if (v->stage == 3) v->amp *= .85f; else if (i > NV - ease && P[c][P_MODE] == M_CHORD) v->stage = 3; }
    if (v->stage == 1) { float at = s->atk, gs = (float)v->gate / blkRate * .6f; if (at > gs && gs > .004f) at = gs; v->amp += 1.f / (at * blkRate + 1.f); if (v->amp >= 1.f) { v->amp = 1.f; v->stage = 2; } }
    else if (v->stage == 2) v->amp += (s->sus - v->amp) * k->dk;
    else v->amp -= v->amp * k->rk;
    if (v->stage != 1 && v->amp < .0004f) { if (v->stage == 3 || s->sus == 0.f) { v->amp = 0; v->stage = 0; } }
    int32_t a = (int32_t)(a0 * v->vel * lv), da = (int32_t)((v->amp - a0) * v->vel * lv * (1.f / BLK));
    if (s->fm) {
      v->fenv += (s->idxSus - v->fenv) * k->xk; float x0 = v->idx; v->idx += (v->fenv - x0) * .45f;
      float g = k->xs * (.55f + .45f * v->vel); if (v->mip > 2) g *= v->mip == 3 ? .75f : v->mip == 4 ? .5f : .3f;
      v_fm(v, s->sh, a, da, (int32_t)(x0 * g), (int32_t)((v->idx - x0) * g * (1.f / BLK))); nFm++;
    } else { v_table(v, W[s->wave][v->mip], a, da); nTab++; }
  }
  if (k->feT > 0) { k->fe += (1.02f - k->fe) * k->ak; if (k->fe >= 1.f) { k->fe = 1.f; k->feT = 0; } } else k->fe -= k->fe * k->ck;
  float o = clampf(s->cut + (float)(base_note(c) - 60) * (.35f / 12.f) + k->tn4 + s->cutEnv * k->fe, -3.5f, 3.75f);
  k->cutS += (o - k->cutS) * .5f;
  float w = 3.14159265f * 1000.f / sr * exp2x(k->cutS), w2 = w * w, g = w * (1.f + w2 * (.33333f + w2 * .13333f));
  float r = 2.f - 1.75f * s->res, a1 = 1.f / (1.f + g * (g + r)), a2 = g * a1, a3 = g * a2;
  float gm = k->g * .70f, gs = k->g * PAN[c], gc = k->g * s->cho * .5f, ge = k->g * s->echo * .5f;
  if (PAN[c] == 0.f) {
    if (s->cho > 0.f) { if (s->echo > 0.f) filt(k, a1, a2, a3, gm, gs, gc, ge, 0, 1, 1); else filt(k, a1, a2, a3, gm, gs, gc, ge, 0, 1, 0); }
    else if (s->echo > 0.f) filt(k, a1, a2, a3, gm, gs, gc, ge, 0, 0, 1); else filt(k, a1, a2, a3, gm, gs, gc, ge, 0, 0, 0);
  } else {
    if (s->cho > 0.f) { if (s->echo > 0.f) filt(k, a1, a2, a3, gm, gs, gc, ge, 1, 1, 1); else filt(k, a1, a2, a3, gm, gs, gc, ge, 1, 1, 0); }
    else if (s->echo > 0.f) filt(k, a1, a2, a3, gm, gs, gc, ge, 1, 0, 1); else filt(k, a1, a2, a3, gm, gs, gc, ge, 1, 0, 0);
  }
}

#define CB 512
#define EB 24000
#define R0 1031
#define R1 1327
#define R2 1523
#define R3 1871
static int16_t cb[CB], eb[EB];
static float rb0[R0], rb1[R1 + 1], rb2[R2], rb3[R3 + 1], ab0[142], ab1[379];
static uint32_t cw, lfo;
static int ew;
static float eLen = 9000.f, eLp, wl0, wr0;
ALWAYS int16_t sat16(float x) { int32_t v = (int32_t)x; return (int16_t)(v > 32767 ? 32767 : v < -32768 ? -32768 : v); }
static float wave(uint32_t p) { return (float)S[p >> 23] * (1.f / 32000.f); }
static int min2(int a, int b) { return a < b ? a : b; }

static void chorus(void) {                   /* two moving taps, one for each side */
  static int32_t d0, d1;
  const float half = sr * .5f; lfo += (uint32_t)(4294967296.f * .62f / blkRate);
  int32_t t0 = (int32_t)(half * (.0078f + .0021f * wave(lfo)) * 65536.f), t1 = (int32_t)(half * (.0078f + .0021f * wave(lfo + 0x55000000u)) * 65536.f);
  if (!d0) { d0 = t0; d1 = t1; }
  const int32_t s0 = (t0 - d0) / HB, s1 = (t1 - d1) / HB; uint32_t w = cw; int32_t a = d0, b = d1;
  for (int i = 0; i < HB; i++, w++) {
    cb[w & (CB - 1)] = sat16(ec[i] * 9000.f);
    uint32_t p = (w << 16) - (uint32_t)a, q = (w << 16) - (uint32_t)b; a += s0; b += s1;
    int32_t x = cb[(p >> 16) & (CB - 1)], y = cb[(q >> 16) & (CB - 1)];
    x += ((cb[((p >> 16) + 1) & (CB - 1)] - x) * (int32_t)((p >> 1) & 0x7fff)) >> 15; y += ((cb[((q >> 16) + 1) & (CB - 1)] - y) * (int32_t)((q >> 1) & 0x7fff)) >> 15;
    wl[i] = (float)x * (1.f / 9000.f); wr[i] = (float)y * (1.f / 9000.f);
  }
  d0 = a; d1 = b; cw = w;
}
static void echo(void) {                     /* left, then right: three steps, or two at a slow tempo (memory limit) */
  float stp = sr * .5f * 15.f / (float)G[G_BPM], want = stp * 3.f; if (want * 2.f > EB - 4) want = stp * 2.f;
  eLen += clampf(want - eLen, -40.f, 40.f);
  echoS += ((float)G[G_ECHO] * .001f - echoS) * .01f; spaceS += ((float)G[G_SPACE] * .001f - spaceS) * .01f;
  int r1 = ew - (int)eLen, r2 = ew - 2 * (int)eLen; if (r1 < 0) r1 += EB; if (r2 < 0) r2 += EB;
  const float fb = .20f + .46f * echoS, eg = echoS * 1.5f; float lp = eLp;
  for (int i = 0; i < HB;) {
    int n = min2(min2(HB - i, EB - ew), min2(EB - r1, EB - r2)); int16_t *w = eb + ew; const int16_t *a = eb + r1, *b = eb + r2;
    for (int e = i + n; i < e; i++) {
      float x = (float)*a++ * (1.f / 9000.f), y = (float)*b++ * (1.f / 9000.f); lp += (y - lp) * .52f;
      *w++ = sat16((ee[i] + lp * fb) * 9000.f);
      x *= eg; y *= eg; wl[i] += x; wr[i] += y; sp[i] = ec[i] * .50f + ee[i] * .75f + (x + y) * .14f + 1e-18f;
    }
    if ((ew += n) >= EB) ew = 0;
    if ((r1 += n) >= EB) r1 = 0;
    if ((r2 += n) >= EB) r2 = 0;
  }
  eLp = lp;
}
static int spread(float *b, int len, int p, float g) {   /* all-pass: smears a click before the reverb */
  for (int i = 0; i < HB;) {
    int n = min2(HB - i, len - p); float *q = b + p;
    for (int e = i + n; i < e; i++) { float t = *q, u = sp[i] - g * t; *q++ = u; sp[i] = t + g * u; }
    if ((p += n) >= len) p = 0;
  }
  return p;
}
static void space(void) {                    /* four crossed delay lines; two of them move slowly */
  static int p0, p1, p2, p3, q0, q1; static float z0, z1, z2, z3, m1 = 8.f, m3 = 8.f;
  q0 = spread(ab0, 142, q0, .62f); q1 = spread(ab1, 379, q1, .58f);
  const float h1 = (8.f + 7.f * wave(lfo * 2) - m1) * (1.f / HB), h3 = (8.f + 7.f * wave(lfo + 0x96000000u) - m3) * (1.f / HB);
  const float sg = spaceS * .62f, k = (.80f + .10f * spaceS) * .5f; float a0 = z0, a1 = z1, a2 = z2, a3 = z3;
  for (int i = 0; i < HB;) {
    int j1 = (int)m1, j3 = (int)m3, x1 = p1 + j1, x3 = p3 + j3; if (x1 >= R1) x1 -= R1; if (x3 >= R3) x3 -= R3;
    int n = min2(min2(min2(HB - i, R0 - p0), min2(R1 - p1, R2 - p2)), min2(R3 - p3, min2(R1 - x1, R3 - x3)));
    float f1 = m1 - (float)j1, f3 = m3 - (float)j3, *a = rb0 + p0, *b = rb1 + p1, *c = rb2 + p2, *d = rb3 + p3; const float *bx = rb1 + x1, *dx = rb3 + x3;
    for (int e = i + n; i < e; i++) {
      float va = *a, v1 = bx[0], vc = *c, v3 = dx[0]; v1 += (bx[1] - v1) * f1; v3 += (dx[1] - v3) * f3; bx++; dx++; f1 += h1; f3 += h3;
      a0 += (va - a0) * .56f; a1 += (v1 - a1) * .56f; a2 += (vc - a2) * .56f; a3 += (v3 - a3) * .56f;
      float s = a0 + a1, t = a2 + a3, u = a0 - a1, v = a2 - a3, x = sp[i];
      *a++ = x + (s + t) * k; *b++ = x + (u + v) * k; x *= .7f; *c++ = x + (s - t) * k; *d++ = x + (u - v) * k;
      wl[i] += (va + vc) * sg; wr[i] += (v1 + v3) * sg;
    }
    if (p1 == 0) rb1[R1] = rb1[0];
    if (p3 == 0) rb3[R3] = rb3[0];
    if ((p0 += n) >= R0) p0 = 0;
    if ((p1 += n) >= R1) p1 = 0;
    if ((p2 += n) >= R2) p2 = 0;
    if ((p3 += n) >= R3) p3 = 0;
    m1 = (float)j1 + f1; m3 = (float)j3 + f3;
  }
  z0 = a0; z1 = a1; z2 = a2; z3 = a3;
}
ALWAYS int32_t clip(float x) {               /* soft limit: 1.5u - 0.5u^3, whole numbers only; 2^31 = full scale */
  int32_t u = (int32_t)x; u = u > 134217727 ? 134217727 : u < -134217728 ? -134217728 : u; u <<= 3;
  int32_t c = mulh(mulh(u, u) << 2, u) << 2; return (u + ((u - c) >> 1)) << 1;
}
static void mixdown(int32_t *out) {          /* effects back to full rate, volume, soft limit */
  float mt = (float)G[G_MASTER] / 16.f; mt = mt * mt * 1.15f * 89478485.f; const float dm = (mt - master) * .02f / BLK; float g = master, l0 = wl0, r0 = wr0;
  for (int i = 0, j = 0; i < BLK; i += 2, j++) {
    float l1 = wl[j], r1 = wr[j], l = (l0 + l1) * .5f, r = (r0 + r1) * .5f, m = bm[i], d = bd[i];
    *out++ = clip((m + d + l) * g); *out++ = clip((m - d + r) * g); g += dm; m = bm[i + 1]; d = bd[i + 1];
    *out++ = clip((m + d + l1) * g); *out++ = clip((m - d + r1) * g); g += dm; l0 = l1; r0 = r1;
  }
  master = g; wl0 = l0; wr0 = r0;
}
static void clock_tick(void) {
  int run = playing; if (!run) for (int c = 0; c < CH; c++) run |= C[c].man;
  if (!run) return;
  uint32_t thr = (step & 1) ? swingThr : 0;
  if (!fired && stepPh >= thr) { fired = 1; fire(step); }
  uint32_t old = stepPh; stepPh += stepInc;
  if (stepPh < old) { step = (step + 1) & 15; stepAbs++; fired = 0; }
}
static void lights(void) {
  for (int c = 0; c < CH; c++) {
    Chan *k = &C[c]; k->flash -= k->flash * .010f; k->sideFlash -= k->sideFlash * .008f;
    float v = P[c][P_MUTE] ? 0.f : 34.f + 221.f * k->flash;
    if (playing && G[G_TURN] && c != turn && v > 0) v = 14.f;
    if (func) v = 120.f; else if (menu) v = c == pickT || (c == song && used >> c & 1) ? 255.f : used >> c & 1 ? 70.f : 0.f; else if (heldT == c) v = 255.f; else if (heldT >= 0) v *= .35f;
    if (nextSong == c && !func) v = now >> 8 & 1 ? 255.f : 0.f;
    led[c] = (uint8_t)v;
  }
  for (int i = 0; i < 4; i++) {
    float v = 0;
    int32_t sw = (int32_t)(sweepT - now);
    if (sw > 0) { int at = 3 - sw * 4 / (int32_t)(blocks(.32f) + 1); v = (sweepD > 0 ? i == at : 3 - i == at) ? 255.f : 0.f; }
    else if ((int32_t)(barTill - now) > 0 && barMax > 1) v = 255.f * clampf((float)(barVal + 1) * 4.f / (float)barMax - (float)i, 0.f, 1.f);
    else if (menu) v = 26.f;
    else if (rec) v = step & 3 ? 0.f : step ? 110.f : 255.f;   /* the beat, to tap in time */
    else if (heldT >= 0) { Chan *k = &C[heldT]; if (k->chordHit ? i < k->chordHit : i == k->sideLv) v = 255.f * k->sideFlash; }
    else if (playing) v = i == step >> 2 ? 255.f - 48.f * (float)(step & 3) : 10.f;
    else v = i == 0 ? 60.f : 0.f;
    led[4 + i] = (uint8_t)v;
  }
}
EXPORT void core_render(int32_t *out, int n) {   /* interleaved left and right, 2^31 = full scale; n is a multiple of 32 */
  for (; n >= BLK; n -= BLK, out += 2 * BLK) {
    now++;
    for (int b = VDN; b <= VUP; b++) if (B[b].down && heldT < 0 && !func && now >= B[b].rep) { G[G_MASTER] = clampi(G[G_MASTER] + (b == VUP ? 1 : -1), 0, 16); bar(G[G_MASTER], 17); B[b].rep = now + blocks(.09f); }
    menu_tick();
#ifndef SP1
    core_work();
#endif
    answers(); clock_tick();
    for (int i = 0; i < BLK; i++) bm[i] = bd[i] = 0;
    for (int i = 0; i < HB; i++) ec[i] = ee[i] = 0;
    nTab = nFm = 0;
    for (int c = 0; c < CH; c++) channel(c);
    chorus(); echo(); space(); mixdown(out); lights();
  }
}

/* ---------- host interface ---------- */
#define NSTATE (16 + 8)
static int32_t stv[NSTATE];
#ifndef SP1
static int32_t out[2 * 1024];
static float outL[1024], outR[1024];
#endif
EXPORT int32_t *core_state(void) {           /* numbers for a display */
  int32_t v[NSTATE] = { playing, step, sel, heldT, func, catchMode, nTab, nFm, live[0], live[1], live[2], live[3],
    (int32_t)(barTill - now) > 0, uBack | uFwd << 8, turn, C[0].on + C[1].on + C[2].on + C[3].on, led[0], led[1], led[2], led[3], led[4], led[5], led[6], led[7] };
  for (int i = 0; i < NSTATE; i++) stv[i] = v[i];
  return stv;
}
EXPORT int32_t *core_more(void) {            /* songs, tapping, tapped rhythms, loop numbers */
  static int32_t m[16]; int32_t v[16] = { menu, rec, used, song, nextSong, saves, events, own[0], own[1], own[2], own[3], C[0].seed, C[1].seed, C[2].seed, C[3].seed, recNew };
  for (int i = 0; i < 16; i++) m[i] = v[i];
  return m;
}
EXPORT int32_t *core_params(void) { return &P[0][0]; }
EXPORT int32_t *core_globals(void) { return G; }
EXPORT int8_t  *core_hist(void) { return &hist[0][0][0]; }
EXPORT float   *core_faders(void) { return fpos; }
#ifndef SP1                                   /* the browser and the tests take separate float channels */
EXPORT float   *core_left(void) { return outL; }
EXPORT float   *core_right(void) { return outR; }
EXPORT void     core_block(int n) { n = clampi(n, 0, 1024); core_render(out, n); for (int i = 0; i < n; i++) { outL[i] = (float)out[2 * i] * (1.f / 2147483648.f); outR[i] = (float)out[2 * i + 1] * (1.f / 2147483648.f); } }
#endif
EXPORT void     core_catch(int on) { catchMode = on; layer_change(); }
EXPORT void     core_anchor(int f, float p) { fpos[f & 3] = clampf(p, 0, 1); if (!live[f & 3]) anchor[f & 3] = fpos[f & 3]; }   /* the fader did not move, only its reading did */
EXPORT void     core_levels(void) { for (int c = 0; c < CH; c++) P[c][P_VOL] = (int32_t)(fpos[c] * 1000.f + .5f); layer_change(); }   /* at power-on: the levels are where the faders are */
EXPORT void     core_chance(uint32_t v) { rng ^= v; if (!rng) rng = 1; }
EXPORT int      core_down(void) { int m = 0; for (int i = 0; i < NB; i++) m |= B[i].down << i; return m; }
EXPORT void core_mark(void) { uKey = -1; change(1); }   /* call before the host writes new settings, so that undo can take them back */
static int limit(int i, int v) {
  static const int16_t hi[NP] = { 11, 6, 11, OWN, 1000, NS - 1, 2, 1, 4, 2, 1, 1000 };
  return i == P_DIR ? (v < 0 ? -1 : 1) : clampi(v, i == P_OCT, hi[i]);
}
static int glimit(int i, int v) {
  static const int16_t lo[NG] = { 60, 0, 0, 0, -12, 0, 0 }, hi[NG] = { 180, 1000, 1000, 1000, 12, 16, 1 };
  return clampi(v, lo[i], hi[i]);
}
EXPORT uint16_t *core_own(void) { return own; }                         /* write before core_apply */
EXPORT void core_seed(int c, int v) { C[c & 3].seed = (uint16_t)v; if (P[c & 3][P_MODE] == M_RANDOM) loop_order(c & 3); }   /* after core_apply */
EXPORT void core_late(float s) { tapLate = clampf(s, 0, .5f); }
EXPORT void core_ease(int n) { ease = clampi(n, 0, 3); }
EXPORT void core_menu(void) { if (rec) rec = 0; else { menu = 1; menuT = now; pickT = -1; } }
EXPORT int16_t *core_io(void) { return &io.p[0][0]; }                   /* one song: 48 channel settings, 7 global settings, song, all, 4 loop numbers, 4 tapped rhythms */
EXPORT int core_slot_get(int n) { copy(&io, &slot[n & 3]); return used >> (n & 3) & 1; }
EXPORT void core_slot_put(int n) {
  n &= 3; for (int c = 0; c < CH; c++) for (int i = 0; i < NP; i++) io.p[c][i] = (int16_t)limit(i, io.p[c][i]);
  for (int i = 0; i < NG; i++) io.g[i] = (int16_t)glimit(i, io.g[i]);
  io.song = (int16_t)n; io.all = 0; copy(&slot[n], &io); used |= 1 << n;
}
EXPORT void core_song_in(int n) { core_slot_put(n); saves++; want[n & 3]++; }   /* the same, and save it */
EXPORT void core_apply(void) {               /* after the host has written params, globals or fader positions */
  for (int c = 0; c < CH; c++) { int32_t *p = P[c];
    for (int i = 0; i < NP; i++) p[i] = limit(i, p[i]);
    if (p[P_MODE] == M_RANDOM) reseed(c);
    build(c); arp_reset(c);
    for (int s = 0; s < 16; s++) hist[c][s][0] = hist[c][s][1] = hist[c][s][2] = hist[c][s][3] = -1;
  }
  for (int i = 0; i < NG; i++) G[i] = glimit(i, G[i]);
  tempo(); layer_change();
}
EXPORT int core_slot_read(int n, int16_t *out) { copy((Snap *)(void *)out, &slot[n & 3]); return used >> (n & 3) & 1; }   /* for another thread */
EXPORT void core_live(void) {                /* the settings in core_io play now, like a change of song */
  static Snap s; copy(&s, &io); core_mark();
  for (int c = 0; c < CH; c++) { for (int i = 0; i < NP; i++) P[c][i] = s.p[c][i]; own[c] = s.own[c]; release(c); }
  for (int i = 0; i < NG; i++) if (i != G_MASTER) G[i] = s.g[i];
  core_apply(); for (int c = 0; c < CH; c++) core_seed(c, s.seed[c]);
  song = -1;
}
EXPORT void core_off(void) { static Snap s; keep(&s); s.all = (int16_t)catchMode; store(4, &s); }   /* call before the power goes off */
EXPORT int core_boot(void) {                 /* call one time at power-on, after core_init: read the songs and the last settings */
  used = 0; scan();
  for (int n = 0; n < NSONG; n++) if (where[n] >= 0) { copy(&io, &rec_at(where[n])->s); core_slot_put(n); }
  toWipe = 1;
  if (where[4] < 0) return used;
  const Snap *s = &rec_at(where[4])->s;
  for (int c = 0; c < CH; c++) { for (int i = 0; i < NP; i++) P[c][i] = s->p[c][i]; own[c] = s->own[c]; }
  for (int i = 0; i < NG; i++) G[i] = s->g[i];
  catchMode = s->all & 1;
  core_apply(); for (int c = 0; c < CH; c++) core_seed(c, s->seed[c]);
  return used;
}
#ifndef SP1                                   /* for tests: the copy of the chip, a power cut, and a save without the buttons */
EXPORT uint32_t *core_chip(void) { return chip; }
EXPORT void core_cut(int n) { cut = n; }
EXPORT int core_save(int n) { n &= 3; save_song(n); core_work(); answers(); return good[n]; }
#endif
EXPORT void core_init(float rate) {
  static const int32_t start_p[CH][NP] = {
    /*  root oct chord rhythm tone sound mode      dir shape rnd mute vol */
    {   9,   2,  0,    6,     520, 0,    M_CHORD,   1,  0,    0,  0,   800 },
    {   9,   3,  10,   0,     480, 5,    M_CHORD,   1,  0,    0,  0,   620 },
    {   0,   4,  6,    11,    430, 1,    M_ARP,     1,  0,    0,  0,   640 },
    {   4,   5,  7,    5,     500, 3,    M_RANDOM,  1,  0,    2,  0,   560 } };
  static const int32_t start_g[NG] = { 100, 160, 420, 450, 0, 13, 0 };
  sr = rate; blkRate = rate / (float)BLK;
#ifndef SP1
  for (int i = 0; i < 2 * FPAGE / 4; i++) chip[i] = 0xFFFFFFFFu;
#endif
  make_tables();
  for (int c = 0; c < CH; c++) for (int i = 0; i < NP; i++) P[c][i] = start_p[c][i];
  for (int i = 0; i < NG; i++) G[i] = start_g[i];
  for (int c = 0; c < CH; c++) { fpos[c] = (float)P[c][P_VOL] / 1000.f; C[c].cutS = 0; }
  heldT = -1; sel = 2; core_apply();
}
