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
#define NSONG 4            /* songs on the track buttons */
#define NBANK 4            /* banks of songs */
#define NPL   (NSONG * NBANK)
#define EXPORT __attribute__((visibility("default")))

enum { T1, T2, T3, T4, PLAY, FUNC, VDN, VUP, RDN, RUP, NB };
enum { M_CHORD, M_ARP, M_RANDOM };
enum { P_ROOT, P_OCT, P_CHORD, P_RHYTHM, P_TONE, P_SOUND, P_MODE, P_DIR, P_SHAPE, P_RTYPE, P_MUTE, P_VOL, NP };
#define OFF(c) (P[c][P_MUTE] & 1)            /* P_MUTE: 1 = this sound is off; 2 = its notes play, although the song has a recording of it */
enum { G_BPM, G_SWING, G_ECHO, G_SPACE, G_KEY, G_MASTER, G_TURN, NG };   /* G_TURN: 0 = the channels play together, 1 = in turn, one bar each */

/* ---------- small math ---------- */
static float clampf(float x, float a, float b) { return x > a ? (x < b ? x : b) : a; }   /* something that is not a number becomes a */
static int   clampi(int x, int a, int b) { return x < a ? a : x > b ? b : x; }
static float absf(float x) { return x < 0 ? -x : x; }
static int   min2(int a, int b) { return a < b ? a : b; }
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
#define NS 9
#define DRUMS 8                              /* the last sound is four sounds */
static const Sound SND[NS + 7] = {           /* the band mode has seven more */
  /* Bass    */ { 0, W_SAW,   0, 0, 0, 0,          .003f, .60f, .55f, .08f,  -1.0f, 1.9f, .002f, .16f, .22f,  .86f, 0.f,  0.f,  1.05f },
  /* Pluck   */ { 0, W_SAW,   0, 0, 0, 0,          .0015f,.62f, 0.f,  .26f,  -1.0f, 3.1f, .001f, .13f, .28f,  .80f, 0.f,  .36f, 1.38f },
  /* Keys    */ { 1, 0,       0, .27f, .30f, .40f, .002f, 1.9f, .10f, .30f,   3.0f, 0.f,  .001f, .20f, 0.f,   .92f, .55f, 0.f,  .58f },
  /* Glass   */ { 1, 0,       2, .30f, .04f, .22f, .0015f,1.9f, 0.f,  1.2f,   3.4f, 0.f,  .001f, .20f, 0.f,   .90f, .25f, .40f, .42f },
  /* Organ   */ { 0, W_ORGAN, 0, 0, 0, 0,          .006f, .20f, .92f, .06f,   2.2f, 0.f,  .001f, .20f, 0.f,   .92f, .60f, 0.f,  .50f },
  /* Strings */ { 0, W_SAW,   0, 0, 0, 0,          .160f, .80f, .86f, .75f,   1.0f, .5f,  .120f, .70f, .05f, 1.02f, .95f, 0.f,  .39f },
  /* Brass   */ { 0, W_SAW,   0, 0, 0, 0,          .018f, .60f, .60f, .14f,  -.70f, 2.5f, .030f, .30f, .12f,  .84f, .30f, 0.f,  .76f },
  /* Chip    */ { 0, W_PULSE, 0, 0, 0, 0,          .001f, .30f, .30f, .05f,   2.6f, 0.f,  .001f, .20f, 0.f,   .70f, 0.f,  .28f, 1.15f },
  /* Drums   */ { 0, W_SAW,   0, 0, 0, 0,          .001f, .30f, 0.f,  .08f,   3.75f,0.f,  .001f, .20f, 0.f,   .90f, 0.f,  .07f, 1.25f },
  /* Acid    */ { 0, W_SAW,   0, 0, 0, 0,          .002f, .30f, .25f, .05f,  -1.6f, 2.6f, .001f, .14f, .98f,  .60f, 0.f,  .14f, 1.00f },
  /* Stab    */ { 0, W_SAW,   0, 0, 0, 0,          .002f, .42f, 0.f,  .22f,   -.9f, 2.4f, .002f, .16f, .30f,  .90f, .50f, .55f, .62f },
  /* Pad     */ { 0, W_SAW,   0, 0, 0, 0,          .450f, 1.2f, .88f, 1.3f,    .1f, .8f,  .600f, 1.6f, .12f, 1.02f, 1.f,  .12f, .40f },
  /* Piano   */ { 1, 0,       0, .34f, .10f, .55f, .0015f,2.6f, 0.f,  .55f,   1.6f, 1.2f, .001f, .35f, 0.f,  1.00f, .18f, .22f, .62f },
  /* Lead    */ { 0, W_SAW,   0, 0, 0, 0,          .012f, .80f, .72f, .18f,   -.2f, 1.6f, .020f, .35f, .35f,  .95f, .35f, .30f, .80f },
  /* Sub     */ { 1, 0,       0, .17f, .12f, .20f, .004f, .90f, .75f, .10f,    .5f, .8f,  .001f, .12f, 0.f,   .95f, 0.f,  0.f,  1.15f },
  /* Pulse   */ { 0, W_PULSE, 0, 0, 0, 0,          .002f, .50f, .45f, .07f,   -.9f, 2.2f, .001f, .15f, .38f,  .80f, .10f, .12f, 1.00f },
};

/* A song can bring its own sounds, one for each channel. P_SOUND is then OWNS + the sound that it replaces, so an SP-1 without the data of the song still plays something near */
#define OWNS 16
#define NOW_ 2                               /* and two own waves, each from 24 overtones. In a Sound they are the waves NW and NW + 1 */
#define NHARM 24

/* ---------- drums: kick, snare, hat and clap, made from sine waves and noise ---------- */
enum { D_KICK, D_SNARE, D_HAT, D_CLAP };
typedef struct {
  float kFall, kFallT, kLen, kKnock, kKnockT, kLoud;     /* kick: it falls so many octaves in so many s; its length, s to -26 dB; overtones, and how fast most of them go away */
  float sHz, sFall, sBody, sBodyT, sNoise, sNoiseT, sCut; /* snare: a tone that falls, and noise */
  float hCut, hLen, hLoud;                               /* hat: high noise */
  float cHz, cRes, cLen, cLoud;                          /* clap: noise with one main tone, four times very fast */
} Kit;
#define NK 4                                 /* a drum channel has no chords, so its fader 2 takes the kit: three positions for each */
static const Kit KIT[NK] = {
  /* Deep     */ { 1.5f, .026f, .60f, .17f, .0050f, .95f,   182.f, .35f, .42f, .085f,.80f, .15f, 1700.f,   7600.f, .055f, .70f,   1050.f, .55f, .20f, 1.0f },
  /* Punch    */ { 2.0f, .034f, .34f, .24f, .0045f, .95f,   205.f, .60f, .42f, .095f,.84f, .20f, 2000.f,   7000.f, .080f, .68f,   1250.f, .55f, .24f, .98f },
  /* 80s      */ { 2.5f, .055f, .38f, .22f, .0060f, .92f,   176.f, 1.2f, .42f, .13f, .80f, .34f, 1500.f,   6200.f, .070f, .68f,    980.f, .50f, .36f, 1.02f },
  /* Metal    */ { 2.2f, .030f, .24f, .60f, .0100f, .80f,   330.f, .90f, .34f, .07f, .86f, .13f, 2800.f,   8600.f, .036f, .82f,   2300.f, .78f, .12f, .74f },
};
static Sound   mySnd[CH];                    /* the own sounds of the present song, and its own drum kits */
static Kit     myKit[CH];
static uint8_t mine, myBase[CH], mineNo;     /* one bit for each channel that has one; the sound that it replaces; counts the changes */
static const uint16_t BEATS[12][4] = {                                                 /* ready beats, few hits to many. Bit 0 = step 1 */
  /* Bar     */ { 0x0001, 0x0000, 0x0000, 0x0000 },
  /* Half    */ { 0x0101, 0x0000, 0x0000, 0x0000 },
  /* Slow    */ { 0x0001, 0x0100, 0x1111, 0x0000 },
  /* Offbeat */ { 0x1111, 0x0000, 0x4444, 0x0000 },
  /* Four    */ { 0x1111, 0x1010, 0x0000, 0x0000 },
  /* Club    */ { 0x1111, 0x1010, 0x4444, 0x0000 },
  /* Motor   */ { 0x1111, 0x1010, 0x5555, 0x0000 },
  /* Rock    */ { 0x0501, 0x1010, 0x5555, 0x0000 },
  /* Broken  */ { 0x0441, 0x1010, 0x5555, 0x0000 },
  /* Electro */ { 0x2449, 0x1010, 0x5D5D, 0x1000 },
  /* Gallop  */ { 0x4949, 0x1010, 0xDDDD, 0x0000 },
  /* 16th    */ { 0x1111, 0x9010, 0xFFFF, 0x1010 }
};

/* ---------- chords, rhythms ---------- */
#define NCH (ST12 + 14)                      /* the band mode has 14 more: wide chords, dark chords, and sets of notes for riffs */
static const uint8_t CHN[NCH]      = { 1, 3, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 };   /* notes in a block chord */
static const uint8_t CHA[NCH]      = { 1, 2, 3, 3, 3, 3, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 3, 2, 4, 4, 4, 4, 4, 4, 4 };   /* different notes for an arpeggio */
static const uint8_t CHT[NCH][4]   = {
  { 0, 0, 0, 0 }, { 0, 7, 12, 0 }, { 0, 2, 7, 12 }, { 0, 5, 7, 12 }, { 0, 4, 7, 12 }, { 0, 3, 7, 12 },
  { 0, 4, 7, 11 }, { 0, 3, 7, 10 }, { 0, 4, 7, 10 }, { 0, 4, 11, 14 }, { 0, 3, 10, 14 }, { 0, 3, 6, 9 },
  { 0, 7, 15, 22 }, { 0, 7, 14, 16 }, { 0, 3, 7, 14 }, { 0, 5, 10, 15 }, { 0, 7, 10, 15 }, { 0, 1, 7, 12 }, { 0, 6, 12, 18 }, { 0, 3, 7, 11 },
  { 0, 3, 5, 7 }, { 0, 1, 3, 7 }, { 0, 3, 5, 6 }, { 0, 3, 5, 10 }, { 0, 1, 7, 8 }, { 0, 7, 10, 14 } };
static const uint16_t RHY[ST12] = {                                                    /* bit 0 = step 1; few hits to many */
  0x0001, 0x0101, 0x1041, 0x4444, 0x1111, 0x1449, 0x4949, 0x54A9, 0x5555, 0x6D6D, 0xDDDD, 0xFFFF };
#define OWN ST12                             /* after these: the rhythm that the user tapped */
#define FREE (OWN + 1)                       /* and after that one: the loop of the notes is the rhythm. Each change in it is a new note, and REST ends a note. For songs that are made from a recording */
#define REST 127

/* ---------- state ---------- */
typedef struct { uint32_t ph, inc; float amp, vel, fenv, idx; uint32_t gate; uint8_t stage, mip; } Voice;
typedef struct {
  Voice v[NV];
  float ic1, ic2, fe, feT, cutS, g, flash, sideFlash;
  float dk, rk, xk, ck, ak, tn4, xs; int32_t key;       /* worked out only when the sound or tone changes */
  uint8_t rr, tn, on, sideLv, pend, man, chordHit;
  uint8_t tone[8], order[16], olen; int8_t ap, last;
  uint32_t idle; uint16_t seed;
  uint8_t drum, calm; float nf, env; float len[8], nz[6];                     /* drums: how fast each part gets silent; the memory of three noise filters. nf: 1 = the notes sound, 0 = the recording plays instead; calm: for so many blocks the notes are silent; env: how loud the recording is now */
} Chan;
static Chan  C[CH];
static int32_t P[CH][NP];                    /* what the user has set */
static int32_t G[NG];
static int8_t  hist[CH][16][4] __attribute__((aligned(4)));              /* notes played at each step, semitones above the root (or above the lowest root of a loop), -1 = none. In a song from a recording, -2 - n = the note n from before still sounds */
static struct { uint8_t down, used; uint32_t t, rep; } B[NB];
static uint32_t now, stepPh, stepInc, swingThr, barTill, sweepT;
static int  playing, step, fired, partly, heldT = -1, func, sel, catchMode, barVal, barMax, nTab, nFm, turn, sweepD;
static float fpos[4] = { .8f, .8f, .8f, .8f }, anchor[4], master, echoS, spaceS;
static uint8_t live[4];
static uint8_t led[8];                       /* 0-3 track, 4-7 side (4 = lowest) */
static uint16_t own[CH];                     /* tapped rhythms, one bit for each step, 0 = none */
static uint32_t stepAbs, hitAt[CH], tapAt[CH];   /* steps since the start; the last step that sounded, and the last that was tapped */
static int   recNew, hs = -1;                /* the channels with no tap yet; the step for a tapped note */
static float tapLate;                        /* how late the player hears the sound, s (the host sets it) */
static int   ease;                           /* the processor is late (the host sets it): 1 = old notes end sooner, 2 and 3 = a chord has one or two notes fewer */
static int   rec;                            /* 0 = off, 1 = tap a rhythm, 2 = drum the first pass, 3 = add drums to a beat */
static int   latch;                          /* the faders of one channel are recorded without a button: 1 = it waits for the first move, 2 = it records */
static int   menu, used, song = -1, nextSong = -1, events, bank;   /* the song buttons are open; the filled places, one bit for each; the place of this song; the button of the song for the next bar; the present bank */
#define SOUND(c) (P[c][P_SOUND] & 15)
static int is_mine(int c) { return mine >> c & 1 && P[c][P_SOUND] == OWNS + myBase[c]; }
static const Sound *snd_of(int c) { return is_mine(c) && SOUND(c) != DRUMS ? &mySnd[c] : &SND[SOUND(c)]; }
static const Kit *kit_of(int c) { return is_mine(c) ? &myKit[c] : &KIT[P[c][P_CHORD] / 3]; }
static int next_sound(int c) {               /* an own sound comes before the sound that it replaces */
  const int b = SOUND(c), n = (b + 1) % NS; return P[c][P_SOUND] >= OWNS ? b : mine >> c & 1 && n == myBase[c] ? OWNS + n : n;
}
static uint16_t rhythm(int c) { int r = P[c][P_RHYTHM]; return r < OWN ? RHY[r] : r == OWN && own[c] ? own[c] : RHY[4]; }
static int note_here(int c, int ahead);      /* FREE: 1 = a note starts in so many steps, 2 = a rest, 0 = nothing changes, -1 = this channel is not FREE */

static uint32_t blocks(float s) { float b = s * blkRate; return b < 1.f ? 1u : (uint32_t)b; }
static float coef(float s) { float x = 1.f / (s * blkRate); return x > 1.f ? 1.f : 1.f - exp2x(-1.44269504f * x); }

static void tempo(void) {                    /* whole numbers, so that each build has the same clock: a step that ends exactly with a block must not come one block later */
  stepInc = (uint32_t)(((uint64_t)BLK << 32) * (uint32_t)G[G_BPM] / (uint32_t)(sr * 15.f)) + 1u;
  swingThr = (uint32_t)(((uint64_t)(uint32_t)G[G_SWING] << 32) / 2000u);
}

/* ---------- arpeggios ---------- */
enum { E_BAND = 1, E_YOU };
static int      plain;                       /* the simple controls: each push does something at once. 0 = all controls */
/* What a person chooses on the page for an SP-1: its mode, which is simple (plain), full, or band (easy, and also plain, so that nobody leaves it by accident); the loudest volume;
   and when it turns off while a song plays, which the firmware does: 0 = after 1 hour, 1 = after 30 minutes, 2 = never. The choice can come in the firmware file, see core_wish() */
static uint8_t  loudest, offAfter;
static uint16_t wish;                        /* the number of the last choice that came in a file. It counts once: what the person changes later wins */
static const uint8_t LOUD[3] = { 16, 11, 7 };   /* full, medium: 6.5 dB less, low: 14 dB less */
static int      easy, me;                    /* the band mode, which had the name easy mode before version 0.15: 0 = off, or what the track buttons are: the four players, or the drums, notes or chords that you play yourself, as player "me" */
static uint8_t  topN[CH];                    /* there, a player can have fewer notes, so that he does not get too high. 0 = all */
static void build(int c) {                   /* list the chord notes over two octaves, low to high, then the order to play them */
  Chan *k = &C[c]; int ch = P[c][P_CHORD], n = CHA[ch], m = 0;
  for (int o = 0; o < 2; o++) for (int i = 0; i < n; i++) k->tone[m++] = (uint8_t)(CHT[ch][i] + 12 * o);
  for (int i = 1; i < m; i++) for (int j = i; j > 0 && k->tone[j] < k->tone[j - 1]; j--) { uint8_t t = k->tone[j]; k->tone[j] = k->tone[j - 1]; k->tone[j - 1] = t; }
  if (easy && topN[c] && m > topN[c]) m = topN[c];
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
/* Notes from outside, from a MIDI keyboard or a program on a computer: see core_midi(). A sound that gets them plays only them, and its own part waits. The drums are different: a person plays along with their beat.
   outs: one bit for each sound that gets such notes now. keyDn: one bit for each voice whose key is down. keyUp: its key is up, but the pedal holds the note */
static uint8_t  outs, keyDn[CH], keyUp[CH], keyNote[CH][NV], keyFrom[CH][NV], keyNo[CH][NV], keyCount, keyMid[CH];   /* the note of each voice, its MIDI channel, and which one is older; the last note, for the filter */
static uint16_t pedal;                       /* one bit for each MIDI channel */
static uint32_t keyT[CH];                    /* when a key moved */
#define OUT(c) (outs >> (c) & 1 && SOUND(c) != DRUMS)
static void release(int c) { if (OUT(c)) return; for (int i = 0; i < NV; i++) if (C[c].v[i].stage) C[c].v[i].stage = 3; }
static const float NGAIN[5] = { 0, 1.f, .78f, .64f, .56f };
static int above(int c);
static float padFlash[NV];                   /* the lights of the four drums */
static uint8_t duckHit, crush[CH];           /* only for the band mode: there was a kick; how few bits a channel has (0 to 3) */
static float   dirtG[CH], duck = 1.f, duckBy;   /* only for the band mode: how much too loud a channel is, 0 = clean; a kick turns the other channels down */
static void drum_hit(int c, int mask, float vel, int part) {   /* mask: one bit for each drum. part: 0 = on the step, 1 and 3 = one third and two thirds later, 2 = in the middle */
  Chan *k = &C[c]; int8_t *h = hist[c][hs >= 0 ? hs : step];
  if (hs < 0) h[0] = h[1] = h[2] = h[3] = -1;
  for (int d = 0; d < NV; d++) if (mask >> d & 1) {
    Voice *v = &k->v[d]; v->stage = 1; v->vel = d == D_HAT ? vel : .7f + .3f * vel; v->fenv = v->idx = 1.f; v->gate = 0; v->ph = 0;
    h[d] = (int8_t)((h[d] < 0 ? 0 : h[d] & 15) | 1 << part); if (!easy || (easy == E_YOU && !me)) padFlash[d] = 1.f; k->sideLv = (uint8_t)d;   /* for the display: one bit for each part of the step */
  }
  if (mask) { k->flash = 1.f; k->sideFlash = 1.f; }
  if (mask & 1 << D_KICK) duckHit = 1;
  k->pend = 0; k->chordHit = 0;
}
static void hist_off(int c) { for (int s = 0; s < 16; s++) for (int v = 0; v < NV; v++) hist[c][s][v] = -1; }
static void trig(int c, float vel, uint32_t gate) {
  if (SOUND(c) == DRUMS) { drum_hit(c, 1 << D_KICK, vel, 0); return; }
  Chan *k = &C[c]; int8_t *h = hist[c][hs >= 0 ? hs : step]; const int up = above(c);
  h[0] = h[1] = h[2] = h[3] = -1;
  if (P[c][P_MODE] == M_CHORD) {
    int ch = P[c][P_CHORD], n = CHN[ch];
    for (int i = 0; i < NV; i++) {
      if (i < n) { note_on(c, i, CHT[ch][i], vel * NGAIN[n], gate); h[i] = (int8_t)(CHT[ch][i] + up); }
      else if (k->v[i].stage) k->v[i].stage = 3;
    }
    k->chordHit = (uint8_t)n;
  } else {
    int t = arp_next(c);
    for (int i = 0; i < NV; i++) if (k->v[i].stage && k->v[i].stage < 3 && i != k->rr) k->v[i].stage = 3;
    note_on(c, k->rr, k->tone[t], vel, gate); h[0] = (int8_t)(k->tone[t] + up);
    k->rr = (uint8_t)((k->rr + 1) & (NV - 1)); k->chordHit = 0; k->sideLv = (uint8_t)(t * 4 / k->tn);
  }
  k->feT = 1.f; k->flash = 1.f; k->sideFlash = 1.f; k->pend = 0;
}
static int gated(int c) { for (int i = 0; i < NV; i++) if (C[c].v[i].stage == 1 || C[c].v[i].stage == 2) return 1; return 0; }
static float loud(int c) { float m = 0; for (int i = 0; i < NV; i++) { float a = C[c].v[i].amp * C[c].v[i].vel; if (a > m) m = a; } return m; }
static void edited(int c, int retrig) {      /* a change must be heard now, and in time */
  Chan *k = &C[c];
  if (SOUND(c) == DRUMS || OUT(c)) return;   /* the next hit has the change */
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
static uint8_t  easyLen[CH];                 /* the longest note of each player, in steps */
static uint32_t gate_for(int c, int s) {     /* hold until the next hit of this rhythm */
  uint16_t r = rhythm(c); int d = 1; if (note_here(c, 0) >= 0) while (d < 64 && !note_here(c, d)) d++; else while (d < 16 && !(r >> ((s + d) & 15) & 1)) d++;
  if (easy) { if (d > easyLen[c]) d = easyLen[c]; } else if (P[c][P_MODE] != M_CHORD && d > 4) d = 4;
  if (playing && G[G_TURN] && s + d > 16) d = 16 - s;
  float len = (float)d * snd_of(c)->gate; if (d > 2 && len < (float)d - .35f && note_here(c, 0) >= 0) len = (float)d - .35f;   /* a long note of a song from a recording goes on until the next one */
  float sec = len * 15.f / (float)G[G_BPM];
  return blocks(sec < .03f ? .03f : sec);
}
static uint8_t goesOn[CH];                   /* a song from a recording: the last note still sounds, because no rest came after it */
static void next_turn(int first) {
  int c = first ? CH - 1 : turn;
  for (int i = 0; i < CH; i++) { c = (c + 1) & (CH - 1); if (!OFF(c)) break; }
  turn = c; arp_reset(c);
}
static float accent(int s) { return !(s & 3) ? 1.f : (s & 1) ? .70f : .84f; }
static void go_song(int n), ver_tick(void), event(int kind, int n);
static uint8_t rnow;                         /* the sounds whose recording plays now, and not their notes, one bit for each. See "real sounds" */
static int real_has(int c);
static void on_off(int c), real_back(void); static int silent(int c);
static uint8_t realOff; static int realAt; static uint32_t realId;   /* a change of the notes or of the sound has turned these recordings off; where undo must be to bring them back; of which file */
static void synth_now(int c); static uint32_t real_id(void);
static int beat(int c, int s, int part);
static int      drumC;                       /* the channel that a person drums on */
static int      drumGo, rollD;               /* the first pass has begun; the drums that roll now */
static void     drum_clear(void);
static struct { int at; uint8_t d; } just[8]; /* the last taps: the place (step * 4 + part) and the drum. The beat does not play them a second time */
static uint32_t loopBase;                    /* the step where all loops begin: at Play, and at a new song */
static int tapped(int c, int part) {         /* the drums that the person has just played himself */
  int m = 0; if (rec > 1 && c == drumC) for (int i = 0; i < 8; i++) if (just[i].at == (int)(stepAbs - loopBase) * 4 + part) m |= 1 << just[i].d;
  return m;
}
static int roll(int c, int part);
static int easy_plays(int c);
static void easy_fire(int c, int s), easy_step(void), easy_rest(void);
static int easy_part(int s, int part);
/* The page records one sound with the microphone: from the next bar on, this sound is silent, and the others go on. One bit for each channel */
static uint8_t still, stillAsk;
static void still_now(void) { still = stillAsk; for (int c = 0; c < CH; c++) if (still >> c & 1) release(c); }
static void keys_show(int c, int new_);
static void outs_end(void);
static void fire(int s) {
  if (playing && s == 0 && nextSong >= 0) go_song(nextSong);
  if (outs && playing && s == 0) outs_end();
  if (playing && G[G_TURN] && s == 0) { if (turn < 0) next_turn(1); else next_turn(0); }
  for (int c = 0; c < CH; c++) {
    Chan *k = &C[c];
    const int dr = SOUND(c) == DRUMS; const int nh = dr ? -1 : note_here(c, 0); int hit = dr ? beat(c, s, 0) | roll(c, 0) : nh < 0 ? rhythm(c) >> s & 1 : nh == 1, solo = !playing;
    if (nh) goesOn[c] = nh == 1 && P[c][P_MODE] == M_CHORD;
    if (OUT(c)) { k->pend = 0; keys_show(c, 0); continue; }
    if (nh == 2 && !k->pend) release(c);
    const int mine = dr ? tapped(c, 0) : 0; hit &= ~mine; if (dr && outs >> c & 1 && rnow >> c & 1) hit = 0;   /* the recording plays the beat, and only the person plays the synth */
    if (playing && hitAt[c] == stepAbs) { k->pend = 0; continue; }   /* the user has just tapped this step */
    if (solo ? !k->man : ((OFF(c) || still >> c & 1 || (G[G_TURN] && c != turn)) && !(k->pend && heldT == c))) { if (!k->man) k->pend = 0; if (!solo) hist[c][s][0] = hist[c][s][1] = hist[c][s][2] = hist[c][s][3] = -1; continue; }
    if (easy && easy_plays(c)) { easy_fire(c, s); hitAt[c] = stepAbs; }
    else if (dr) { if (mine) hs = s; drum_hit(c, hit, accent(s), 0); hs = -1; hitAt[c] = stepAbs; }
    else if (hit || k->pend) { trig(c, accent(s), gate_for(c, s)); hitAt[c] = stepAbs; }
    else { hist[c][s][0] = hist[c][s][1] = hist[c][s][2] = hist[c][s][3] = -1; if (!nh && goesOn[c]) for (int i = 0; i < CHN[P[c][P_CHORD]]; i++) hist[c][s][i] = (int8_t)(-2 - CHT[P[c][P_CHORD]][i] - above(c)); }
  }
}
static uint32_t part_ph(int part) { return part == 1 ? 0x55555555u : part == 2 ? 0x80000000u + swingThr / 2 : 0xAAAAAAAAu; }   /* swing also moves the 32nds; triplets stay */
static void fire_part(int part) {            /* the hits of a tapped beat that are between two steps */
  for (int c = 0; c < CH; c++) {
    if (SOUND(c) != DRUMS || (!playing ? !C[c].man : OFF(c) || still >> c & 1 || (G[G_TURN] && c != turn))) continue;
    int hit = easy ? easy_part(step, part) : (beat(c, step, part) | roll(c, part)) & ~tapped(c, part); if (outs >> c & 1 && rnow >> c & 1) hit = 0; if (hit) { hs = step; drum_hit(c, hit, part == 2 ? .62f : .76f, part); hs = -1; }
  }
}

/* ---------- loops: what a person did with a channel, again and again ----------
   Each channel has four lanes, one for each fader: pitch (octave and root note), chord type, rhythm, tone.
   A loop has 4 to 128 steps. All changes of a song are in one list: channel 1 first, and each channel in the order of time.
   A value stays until the next change. Only the tone goes in a straight line from one change to the next.
   The rhythm lane can hold a beat instead: then its values are BEAT + 16 * the part of the step + one bit for each drum, and they count for that moment only. */
enum { L_PITCH, L_TYPE, L_RHY, L_TONE, NL };
#define NEV 244                              /* changes that can play at the same time: a song has more if its sounds have other versions, or if it is a row of parts */
typedef struct { int16_t len[CH][NL], n[CH]; uint16_t e[NEV]; } Moves;   /* len: steps, 0 = no loop. e: step * 512 + lane * 128 + value; for the tone, 1 is 8 of 1000 */
static Moves    mv;
static int      loopNew, moved;              /* the loops go to a new place now; counts the changes of mv */
static int      take = -1, touched;          /* the channel that a person performs now, and the lanes that moved */
static float    toneF[CH], toneD[CH]; static int toneN[CH];
static float steps(float s) { return s * (float)G[G_BPM] * (1.f / 15.f); }                   /* seconds to steps */
#define BEAT 64
static uint16_t *loop_of(int c) { uint16_t *e = mv.e; for (int k = 0; k < c; k++) e += mv.n[k]; return e; }
static int beat_own(int c) {                 /* does this channel have a beat that a person tapped? */
  const uint16_t *e = loop_of(c); if (!mv.len[c][L_RHY]) return 0;
  for (int i = 0; i < mv.n[c]; i++) if ((e[i] >> 7 & 3) == L_RHY) return (e[i] & 127) > BEAT;
  return 0;
}
static int hits_at(int c, int p, int part) { /* the drums of a tapped beat at step p of its loop */
  const uint16_t *e = loop_of(c); for (int i = 0; i < mv.n[c]; i++) if ((e[i] >> 7 & 3) == L_RHY && e[i] >> 9 == p && (e[i] >> 4 & 3) == part) return e[i] & 15;
  return 0;
}
static int beat(int c, int s, int part) {    /* the drums of this moment */
  int r = P[c][P_RHYTHM], m = 0;
  if (rec == 2 && c == drumC) return 0;      /* the first pass: only what the person plays */
  if (r < OWN) { if (!part) for (int d = 0; d < NV; d++) m |= (BEATS[r][d] >> s & 1) << d; return m; }
  if (!beat_own(c)) return part ? 0 : own[c] >> s & 1;   /* a tapped rhythm is for the kick */
  int len = mv.len[c][L_RHY]; return hits_at(c, ((int)(stepAbs - loopBase) % len + len) % len, part);
}
static uint8_t freeC[CH];                    /* this song has FREE for the channel, so it is at the top of fader 3 */
static int note_here(int c, int ahead) {
  if (P[c][P_RHYTHM] != FREE || !(mv.len[c][L_PITCH] | mv.len[c][L_TYPE]) || easy) return -1;
  const uint16_t *e = loop_of(c); int r = 0;
  for (int l = L_PITCH; l <= L_TYPE; l++) { int len = mv.len[c][l]; if (!len) continue; int p = ((int)(stepAbs - loopBase) + ahead) % len; if (p < 0) p += len; for (int i = 0; i < mv.n[c]; i++) if ((e[i] >> 7 & 3) == l && e[i] >> 9 == p) r = l == L_PITCH && (e[i] & 127) == REST ? 2 : 1; }
  return r;
}
static int loop_has(int c, int l) { return mv.len[c][l] && !(c == take && touched >> l & 1) && !(l == L_RHY && beat_own(c)); }   /* a loop moves this lane, and not a person */
static int lane_get(int c, int l) {
  const int32_t *p = P[c];
  return l == L_PITCH ? (int)(p[P_OCT] - 1) * 12 + (int)p[P_ROOT] : l == L_TYPE ? (int)p[P_CHORD] : l == L_RHY ? (int)p[P_RHYTHM] : (int)(p[P_TONE] + 4) / 8;
}
static void lane_put(int c, int l, int v) {
  int32_t *p = P[c];
  if (l == L_PITCH) { if (v == REST) return; int r = v % 12, o = v / 12 + 1; if (r == p[P_ROOT] && o == p[P_OCT]) return; p[P_ROOT] = r; p[P_OCT] = o; }
  else if (l == L_TYPE) { if (v == p[P_CHORD]) return; p[P_CHORD] = v; build(c); }
  else { if (l == L_RHY) p[P_RHYTHM] = v; else p[P_TONE] = v * 8; return; }
  edited(c, 0);
}
static int loop_at(int c, int l, int step) { /* the value of a lane at a step; the tone as 0 to 1000 */
  const uint16_t *e = loop_of(c); int len = mv.len[c][l], p = (step % len + len) % len, v = -1, at = 0, next = -1, nextAt = 0, first = -1, firstAt = 0, z = 0, zAt = 0;
  for (int i = 0; i < mv.n[c]; i++) if ((e[i] >> 7 & 3) == l) {
    z = e[i] & 127; zAt = e[i] >> 9; if (first < 0) { first = z; firstAt = zAt; }
    if (zAt <= p) { v = z; at = zAt; } else if (next < 0) { next = z; nextAt = zAt; }
  }
  if (v < 0) { v = z; at = zAt - len; }      /* before its first change, a loop still has its last value */
  if (l != L_TONE) return v;
  if (next < 0) { next = first; nextAt = firstAt + len; }
  return 8 * v + 8 * (next - v) * (p - at) / (nextAt - at);
}
static int above(int c) {                    /* for the display: how far is the root above the lowest root of its loop? */
  if (easy) return c && P[c][P_OCT] ? (lane_get(c, L_PITCH) + 8) % 12 : 0;
  if (!loop_has(c, L_PITCH)) return 0;
  const uint16_t *e = loop_of(c); int low = 127; for (int i = 0; i < mv.n[c]; i++) if ((e[i] >> 7 & 3) == L_PITCH && (e[i] & 127) < low) low = e[i] & 127;
  return lane_get(c, L_PITCH) - low;
}
static void loops_now(void) {                /* each loop gives its value for the present step */
  int s = (int)(stepAbs - loopBase);
  for (int c = 0; c < CH; c++) for (int l = 0; l < L_TONE; l++) if (loop_has(c, l)) lane_put(c, l, loop_at(c, l, s));
  if (loopNew) for (int c = 0; c < CH; c++) { toneN[c] = 0; if (loop_has(c, L_TONE)) P[c][P_TONE] = loop_at(c, L_TONE, s); toneF[c] = (float)P[c][P_TONE]; }
  loopNew = 0;
}
static void tones_next(void) {               /* in the middle of a step: go to the tone of the next one */
  int s = (int)(stepAbs - loopBase) + 1;
  for (int c = 0; c < CH; c++) if (loop_has(c, L_TONE)) { toneN[c] = (int)blocks(15.f / (float)G[G_BPM]); toneD[c] = ((float)loop_at(c, L_TONE, s) - toneF[c]) / (float)toneN[c]; }
}
static void tone_tick(void) { for (int c = 0; c < CH; c++) if (toneN[c]) { toneN[c]--; toneF[c] += toneD[c]; P[c][P_TONE] = clampi((int)(toneF[c] + .5f), 0, 1000); } }
static uint16_t tapeOff;                     /* a long song: one bit for each loop that the person has ended */
static void lane_cut(int c, int l) {
  int o = 0, i = 0;
  for (int k = 0; k < CH; k++) for (int end = i + mv.n[k]; i < end; i++) { if (k == c && (mv.e[i] >> 7 & 3) == l) mv.n[k]--; else mv.e[o++] = mv.e[i]; }
  while (o < NEV) mv.e[o++] = 0;
  mv.len[c][l] = 0; moved++; if (l == L_TONE) toneN[c] = 0;
}
static void lane_off(int c, int l) { tapeOff |= (uint16_t)(1 << (c * NL + l)); lane_cut(c, l); }   /* the loop ends, and the lane stays where it is */
static int loop_octave(int c, int d, int go) {   /* the full loop goes one octave up or down. go = 0: only ask if all its notes stay in the range */
  uint16_t *e = loop_of(c);
  for (int i = 0; i < mv.n[c]; i++) if ((e[i] >> 7 & 3) == L_PITCH && (e[i] & 127) != REST) { int v = (e[i] & 127) + 12 * d; if (go) e[i] = (uint16_t)((e[i] & ~127) | v); else if (v < 0 || v > 71) return 0; }
  moved += go; return 1;
}
static int lanes_ok(const uint16_t *e, int n, int16_t *len) {   /* the changes of one channel, from outside: are they possible? A lane without changes has no loop */
  static const uint8_t top[NL] = { 71, 11, FREE, 125 }; int has = 0, at = 0;
  for (int l = 0; l < NL; l++) if (len[l] < 0 || len[l] > 128 || len[l] & 3) return 0;
  for (int i = 0; i < n; i++) {
    int l = e[i] >> 7 & 3, s = e[i] >> 9, v = e[i] & 127, hit = l == L_RHY && v > BEAT && v & 15;
    has |= 1 << l | (l == L_RHY ? hit ? 16 : 32 : 0); if (s < at || s >= len[l] || (v > top[l] && !hit && !(l == L_PITCH && v == REST))) return 0; at = s;
  }
  if (has >> 4 == 3) return 0;               /* a beat and a rhythm do not mix */
  for (int l = 0; l < NL; l++) if (!(has >> l & 1)) len[l] = 0;
  return 1;
}
static void moves_fix(Moves *m) {            /* numbers from outside: if something is wrong, there are no loops */
  int bad = 0, t = 0, i = 0;
  for (int c = 0; c < CH; c++) { if (m->n[c] < 0 || m->n[c] > NEV) bad = 1; else t += m->n[c]; }
  if (t > NEV) bad = 1;
  for (int c = 0; c < CH && !bad; c++) { bad = !lanes_ok(m->e + i, m->n[c], m->len[c]); i += m->n[c]; }
  if (bad) { int16_t *a = &m->len[0][0]; for (unsigned k = 0; k < sizeof(Moves) / 2; k++) a[k] = 0; } else for (; i < NEV; i++) m->e[i] = 0;
}
static void moves_set(int c, const int16_t *len, const uint16_t *e, int n) {   /* one channel gets other loops. The caller has asked if there is space */
  const int at = (int)(loop_of(c) - mv.e), was = mv.n[c], d = n - was; int t = 0; for (int k = 0; k < CH; k++) t += mv.n[k];
  if (d > 0) for (int i = t - 1; i >= at + was; i--) mv.e[i + d] = mv.e[i]; else for (int i = at + was; i < t; i++) mv.e[i + d] = mv.e[i];
  for (int i = 0; i < n; i++) mv.e[at + i] = e[i];
  for (int i = t + d; i < t; i++) mv.e[i] = 0;
  for (int l = 0; l < NL; l++) mv.len[c][l] = len[l];
  mv.n[c] = (int16_t)n; moved++;
}

/* ---------- a long song: the page makes it from a recording ----------
   It is a row of parts with 8 bars each, and each part has its own loops. A part can come back, so a song with a chorus is shorter.
   In numbers of 16 bits: TAPE_ID, the number of places in the row, the part for each place, and then the parts one after the other.
   A part: its length in numbers, the tapped rhythm of each channel, the 16 lengths of the loops and the 4 counts (two in one number), and the changes. */
#define TAPE_ID 0x5354
#define NTAPE   2040                         /* with 8 more numbers, one page of the chip's memory */
#define PHEAD   15
#define NROW    64
#define NTP     6
#define NMINE   22
#define NNAME   40
#define NVER    800                          /* the versions of the sounds that do not play now, see below */
#define VHEAD   18
/* all that a song has besides its settings: the row of parts, and then its last step (0 = it goes round and round), its own sounds (kind + 1, the sound that it replaces, 17 or 20 numbers), its own waves, its name, and the other versions of its sounds. use: the version of each channel that plays, 4 bits for each; has: one bit for each version; off and up: what the person has changed in the row of parts, see tapeOff and tapeUp */
typedef struct { uint16_t d[NTAPE], id, row, end; int16_t snd[CH][NMINE]; uint8_t wave[NOW_][NHARM], name[NNAME]; uint16_t ver[NVER], use, has, off, up; uint32_t from, real; } Tape;   /* id: another number for each song that comes in and after a change of its data, 0 = no data. row: the same, but it stays when only the sounds change. from: the copy in the memory that has more data for the page. real: the number of the file with its recordings, 0 = none */
static Tape     tapes[NTP];                  /* the four saved songs, and two for songs that come in: the new one and the one before it */
static int      dataNow = -1, dataWas = -1, tapeNow = -1, tapeAt, tapeGo = -1, tapeIn = NTP - 1; static uint16_t tapeId, dataNo; static int8_t tapeUp[CH], verGo[CH] = { -1, -1, -1, -1 };   /* the data of the present song, and of the one before it; the same if it is a long song, and then its place in the row; the place for the next bar; one bit for each loop that the person has ended; octaves up; the version of each channel for the next bar */
static void tape_clear(Tape *t) { uint16_t *a = t->d; for (unsigned i = 0; i < sizeof(Tape) / 2; i++) a[i] = 0; }
static void tape_same(Tape *d, const Tape *s) { uint16_t *a = d->d; const uint16_t *b = s->d; for (unsigned i = 0; i < sizeof(Tape) / 2; i++) a[i] = b[i]; }
static void tape_id(Tape *t, int new_) { if (!(tapeId += 2)) tapeId = 2; t->id = tapeId; if (new_) t->row = tapeId; }   /* even numbers here, and odd ones on the slow side */
static int spare(void) { return dataNow == NSONG ? NSONG + 1 : dataNow == NSONG + 1 ? NSONG : tapeIn == NSONG ? NSONG + 1 : NSONG; }   /* the place for a song that comes in: never the present one */
static int tape_any(const Tape *t) { int any = t->d[0] == TAPE_ID || t->end || t->name[0] || t->ver[0] || t->use || t->real; for (int c = 0; c < CH; c++) any |= t->snd[c][0]; return any; }
static void wave_new(int w, const uint8_t *h);
static void kit_filters(int k, const Kit *q);
static float num(int v, int a, int b, float k) { return (float)clampi(v, a, b) * k; }
static void data_new(void) { if (!++dataNo) dataNo = 1; }   /* the page looks at this number: after each change, it asks for the song again */
static uint16_t ups(void) { int u = 0; for (int c = 0; c < CH; c++) u |= (tapeUp[c] + 8) << 4 * c; return (uint16_t)u; }
static void data_sounds(void) {              /* the own sounds of this song */
  mine = 0; mineNo = (uint8_t)((mineNo + 1) & 31); const Tape *t = dataNow < 0 ? 0 : &tapes[dataNow];
  for (int c = 0; t && c < CH; c++) {
    const int16_t *a = t->snd[c] + 2; if (!t->snd[c][0]) continue;
    myBase[c] = (uint8_t)clampi(t->snd[c][1], 0, NS - 1); mine |= (uint8_t)(1 << c);
    if (t->snd[c][0] == 2) {
      myBase[c] = DRUMS; Kit *q = &myKit[c];
      q->kFall = num(a[0], 0, 4000, .001f); q->kFallT = num(a[1], 10, 2000, .0001f); q->kLen = num(a[2], 20, 2000, .001f); q->kKnock = num(a[3], 0, 1000, .001f); q->kKnockT = num(a[4], 5, 1000, .0001f); q->kLoud = num(a[5], 0, 1200, .001f);
      q->sHz = num(a[6], 60, 1000, 1.f); q->sFall = num(a[7], 0, 3000, .001f); q->sBody = num(a[8], 0, 1000, .001f); q->sBodyT = num(a[9], 5, 1000, .001f); q->sNoise = num(a[10], 0, 1200, .001f); q->sNoiseT = num(a[11], 10, 1000, .001f); q->sCut = num(a[12], 200, 12000, 1.f);
      q->hCut = num(a[13], 1000, 16000, 1.f); q->hLen = num(a[14], 5, 1000, .001f); q->hLoud = num(a[15], 0, 1200, .001f);
      q->cHz = num(a[16], 200, 6000, 1.f); q->cRes = num(a[17], 0, 950, .001f); q->cLen = num(a[18], 10, 1000, .001f); q->cLoud = num(a[19], 0, 1200, .001f); kit_filters(NK + c, q);
    } else {
      if (myBase[c] == DRUMS) { mine &= (uint8_t)~(1 << c); continue; } Sound *q = &mySnd[c];
      q->fm = a[0] & 1; q->wave = (uint8_t)clampi(a[0] >> 4 & 15, 0, NW + NOW_ - 1); q->sh = (uint8_t)clampi(a[0] >> 8 & 15, 0, 3);
      q->idx = num(a[1], 0, 1000, .001f); q->idxSus = num(a[2], 0, 1000, .001f); q->idxDec = num(a[3], 10, 5000, .001f);
      q->atk = num(a[4], 5, 20000, .0001f); q->dec = num(a[5], 10, 10000, .001f); q->sus = num(a[6], 0, 1000, .001f); q->rel = num(a[7], 10, 5000, .001f);
      q->cut = num(a[8], -3500, 3750, .001f); q->cutEnv = num(a[9], -3000, 4000, .001f); q->cutAtk = num(a[10], 10, 20000, .0001f); q->cutDec = num(a[11], 10, 10000, .001f); q->res = num(a[12], 0, 980, .001f);
      q->gate = num(a[13], 50, 1500, .001f); q->cho = num(a[14], 0, 1000, .001f); q->echo = num(a[15], 0, 1000, .001f); q->level = num(a[16], 0, 1500, .001f);
    }
  }
  if (t) for (int w = 0; w < NOW_; w++) wave_new(w, t->wave[w]);
}
static void data_use(int n) {                /* the data of another song */
  data_new(); for (int c = 0; c < CH; c++) verGo[c] = -1; if (dataNow >= 0) dataWas = dataNow;
  dataNow = n >= 0 && tapes[n].id ? n : -1; data_sounds();
}
static int tape_ok(const uint16_t *t) {
  int n = t[1], i = 2 + n, parts = 0, top = -1; if (t[0] != TAPE_ID || n < 1 || n > NROW) return 0;
  for (int k = 0; k < n; k++) if ((int)t[2 + k] > top) top = t[2 + k];
  for (; parts <= top; parts++) { if (i + PHEAD > NTAPE) return 0; int len = t[i], sum = 0; for (int c = 0; c < CH; c++) sum += t[i + 13 + c / 2] >> 8 * (c & 1) & 255; if (len != PHEAD + sum || sum > NEV || i + len > NTAPE) return 0; i += len; }
  return i;                                  /* how many numbers it has */
}
static int own_notes(int c) {                /* the changes of a channel that are not from the row of parts */
  if (tapeNow < 0) return mv.n[c];
  const uint16_t *e = loop_of(c); int n = 0; for (int i = 0; i < mv.n[c]; i++) n += tapeOff >> (c * NL + (e[i] >> 7 & 3)) & 1; return n;
}
static void tape_load(void) {                /* the loops of this part. What the person has changed stays as it is. If there are too many changes, only those of the row get lost */
  static Moves m; const uint16_t *t = tapes[tapeNow].d, *p = t + 2 + t[1]; for (int k = t[2 + tapeAt]; k > 0; k--) p += p[0];
  const uint16_t *e = p + PHEAD, *own_ = p + 1; int o = 0, rest = 0; for (int c = 0; c < CH; c++) rest += own_notes(c);
  for (int c = 0; c < CH; c++) {
    const int n = p[13 + c / 2] >> 8 * (c & 1) & 255, was = o; const uint16_t *mine = loop_of(c), *end = mine + mv.n[c], *q = e + n;
    for (int l = 0; l < NL; l++) m.len[c][l] = tapeOff >> (c * NL + l) & 1 ? mv.len[c][l] : (int16_t)(p[5 + (c * NL + l) / 2] >> 8 * (l & 1) & 255);
    while (e < q || mine < end) {
      if (mine < end && !(tapeOff >> (c * NL + (*mine >> 7 & 3)) & 1)) { mine++; continue; }
      if (e < q && tapeOff >> (c * NL + (*e >> 7 & 3)) & 1) { e++; continue; }
      uint16_t v; int row = 0; if (mine < end && (e >= q || *mine >> 9 < *e >> 9)) { v = *mine++; rest--; } else { row = 1; v = *e++; if ((v >> 7 & 3) == L_PITCH && (v & 127) != REST) v = (uint16_t)((v & ~127) | clampi((v & 127) + 12 * tapeUp[c], 0, 71)); }
      if (o + (row ? rest : 0) < NEV) m.e[o++] = v;
    }
    if (!lanes_ok(m.e + was, o - was, m.len[c])) {   /* wrong numbers in the row: only what the person has made */
      o = was; mine = loop_of(c); for (int l = 0; l < NL; l++) if (!(tapeOff >> (c * NL + l) & 1)) m.len[c][l] = 0;
      for (; mine < end; mine++) if (tapeOff >> (c * NL + (*mine >> 7 & 3)) & 1) m.e[o++] = *mine;
      e = q;
    }
    m.n[c] = (int16_t)(o - was); if (!(tapeOff >> (c * NL + L_RHY) & 1)) own[c] = own_[c];
  }
  while (o < NEV) m.e[o++] = 0;
  moves_fix(&m); { int16_t *a = &mv.len[0][0]; const int16_t *b = &m.len[0][0]; for (unsigned i = 0; i < sizeof(Moves) / 2; i++) a[i] = b[i]; } moved++; loopNew = 1;
}
static void tape_tick(void) {                /* at the start of each step */
  const int s = (int)(stepAbs - loopBase); if (tapeNow < 0 || !playing || easy || take >= 0 || rec > 1 || !s) return;
  if (tapeGo >= 0 && !(step & 15)) tapeAt = tapeGo;
  else if (s & 127) return;
  else tapeAt = tapeAt + 1 < tapes[tapeNow].d[1] ? tapeAt + 1 : 0;
  tapeGo = -1; loopBase = stepAbs; tape_load();
}
static void tape_use(int n) { data_use(n); tapeNow = n >= 0 && tape_ok(tapes[n].d) ? n : -1; tapeAt = 0; tapeGo = -1; tapeOff = tapeNow < 0 ? 0 : tapes[n].off; for (int c = 0; c < CH; c++) tapeUp[c] = (int8_t)(tapeNow >= 0 && tapes[n].up ? (tapes[n].up >> 4 * c & 15) - 8 : 0); if (tapeNow >= 0) tape_load(); }
static int tape_over(void) {                 /* is this the step where the song ends? Then the music stops, and Play starts it from its first part */
  if (tapeNow < 0 || !playing || easy || take >= 0 || rec > 1 || !tapes[tapeNow].end || tapeGo >= 0) return 0;
  return tapeAt * 128 + (int)(stepAbs - loopBase) >= tapes[tapeNow].end;
}
static void tape_go(int d) {                 /* the rocker: the next part or the one before it, at the next bar */
  const int n = tapes[tapeNow].d[1], at = ((tapeGo >= 0 ? tapeGo : tapeAt) + d + n) % n; if (playing) tapeGo = at; else { tapeAt = at; tape_load(); loops_now(); }
}
static void tape_copy(int to) {              /* the present song goes to a saved place */
  if (to != dataNow) { if (dataNow < 0) tape_clear(&tapes[to]); else tape_same(&tapes[to], &tapes[dataNow]); }
  if (tapeNow >= 0) { tapes[to].off = tapeOff; tapes[to].up = ups(); }
}
static int data_mine(void) {                 /* a place for the data of the present song that is not a saved song: call it before a change of the data, and after change() */
  if (dataNow >= NSONG) return dataNow;
  const int k = spare(); if (dataNow < 0) { tape_clear(&tapes[k]); tape_id(&tapes[k], 1); } else tape_same(&tapes[k], &tapes[dataNow]);
  tapeIn = dataNow = k; if (tapeNow >= 0) tapeNow = k; return k;
}

/* ---------- what the lights show for a moment after a change ---------- */
static void bar(int v, int max) { barVal = v; barMax = max; barTill = now + blocks(.8f); }
static void sweep(int d) { sweepD = d; sweepT = now + blocks(.32f); barTill = now; }
EXPORT void core_volume(int v) { G[G_MASTER] = clampi(v, 0, LOUD[loudest]); }   /* from here, never louder than the person wants it */
static void louder(int d) { core_volume(G[G_MASTER] + d); bar(G[G_MASTER], LOUD[loudest] + 1); }

/* ---------- fast forward, and back ----------
   The rocker stays down: after each beat, the song jumps by 1, 2 or 4 bars, and back by one more, because each beat also goes forward. Its place in the bar does not change, so the beat goes on, and the person hears where he is. */
static int8_t   wind; static int windId = -1, windN; static uint32_t windT;   /* 1 = forward, -1 = back; the rocker that waits for this, the jumps until now, and when it began */
static void wind_tick(void) {                /* at the start of a step, before all else */
  if (!wind || !playing || easy || take >= 0 || rec > 1 || (windN && step & 3)) return;
  const float h = (float)(now - windT) / blkRate; const int d = (int)(stepAbs - loopBase), end = tapeNow < 0 ? 0 : tapes[tapeNow].end, all = tapeNow < 0 ? 128 : end ? end : tapes[tapeNow].d[1] * 128, at = tapeNow < 0 ? d & 127 : tapeAt * 128 + d;
  const int bars = h < 1.5f ? 1 : h < 3.5f ? 2 : 4; int to = at + (wind > 0 ? 16 * bars : -16 * (bars + 1)); windN++; sweep(wind);
  if (tapeNow < 0) to = (to + 128) & 127; else if (to < 0) to = at & 15; else if (end) while (to >= end && to > at) to -= 16; else to %= all;   /* it stays in the first bar, and at its end a song ends as always */
  if (to == at) return;
  tapeGo = -1; loopBase = stepAbs - (uint32_t)(to & 127); if (tapeNow >= 0) { tapeAt = to >> 7; tape_load(); } else loopNew = 1;
  for (int c = 0; c < CH; c++) { release(c); if (P[c][P_RHYTHM] == FREE && mv.len[c][L_PITCH] && loop_at(c, L_PITCH, to & 127) != REST) C[c].pend = 1; }   /* in the middle of a held note: it starts here */
}

/* ---------- controls ---------- */
static void layer_change(void) { for (int i = 0; i < 4; i++) { live[i] = 0; anchor[i] = fpos[i]; } }
static void rewind_steps(void) { step = 0; stepPh = 0; fired = partly = 0; stepAbs = loopBase = 1600; loopNew = 1; for (int c = 0; c < CH; c++) hitAt[c] = 0; }
static void start(void) { playing = 1; turn = -1; rewind_steps(); if (tapeNow >= 0 && !easy) tape_load(); if (easy) easy_rest(); for (int c = 0; c < CH; c++) { C[c].man = 0; C[c].pend = 0; arp_reset(c); } }
static void stop(void) { playing = 0; rec = 0; for (int c = 0; c < CH; c++) { release(c); C[c].man = 0; C[c].pend = 0; } if (nextSong >= 0) go_song(nextSong); else ver_tick(); }
static int played;                           /* what the last push on Play did: 1 = start, -1 = stop, 0 = something else */
static void play(void) { if (!playing) { start(); played = 1; } else { played = nextSong < 0 ? -1 : 0; stop(); } }
static void play_back(void) {                /* Function came at nearly the same time as Play. This is the lock, so the push on Play does not count: the music goes on where it was */
  if (played > 0) stop(); else if (played) { playing = 1; for (int c = 0; c < CH; c++) C[c].pend = !OFF(c); }
  played = 0;
}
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
#ifdef SP1
#define NU 15                                /* 14 changes back, in 10 KB. The recordings need the memory more */
#else
#define NU 33
#endif
typedef struct { int16_t p[CH][NP], g[NG], song, all; uint16_t seed[CH], own[CH]; Moves m; } Snap;
static void copy_moves(Moves *d, const Moves *s) { int16_t *a = &d->len[0][0]; const int16_t *b = &s->len[0][0]; for (unsigned i = 0; i < sizeof(Moves) / 2; i++) a[i] = b[i]; }
static void copy(Snap *d, const Snap *s) { int16_t *a = &d->p[0][0]; const int16_t *b = &s->p[0][0]; for (unsigned i = 0; i < sizeof(Snap) / 2; i++) a[i] = b[i]; }
static Snap     past[NU];                    /* a ring: uBack steps behind uPos, uFwd steps ahead of it */
static int      uPos, uBack, uFwd, uKey = -1, uNew;
static uint32_t uT;
static void keep(Snap *s) {
  for (int c = 0; c < CH; c++) { for (int i = 0; i < NP; i++) s->p[c][i] = (int16_t)P[c][i]; s->seed[c] = C[c].seed; s->own[c] = own[c]; }
  for (int i = 0; i < NG; i++) s->g[i] = (int16_t)G[i];
  s->song = (int16_t)song; copy_moves(&s->m, &mv);
}
static struct { int8_t up[CH]; uint16_t off, id, row, use, has; uint8_t snd[CH]; } pastTape[NU];    /* the same for the data: which one, what the person has changed in a long song, and the versions */
static void ver_leave(int i), ver_back(int i);
#define NSND 14
static int16_t sndKeep[NSND][NMINE]; static uint8_t sndNo[NSND], sndLast;          /* the last own sounds, each with a number, so that undo can bring them back */
static int snd_no(int c) {                   /* the number of the own sound of this channel, 0 = it has none */
  const int16_t *a = dataNow < 0 ? 0 : tapes[dataNow].snd[c]; if (!a || !a[0]) return 0;
  for (int k = 0; k < NSND; k++) if (sndNo[k]) { int i = 0; while (i < NMINE && sndKeep[k][i] == a[i]) i++; if (i == NMINE) return sndNo[k]; }
  if (!++sndLast) sndLast = NSND;
  const int k = sndLast % NSND; sndNo[k] = sndLast; for (int i = 0; i < NMINE; i++) sndKeep[k][i] = a[i];
  return sndLast;
}
static void snd_back(int i) {
  int any = 0; if (dataNow < 0) return;
  for (int c = 0; c < CH; c++) {
    const int no = pastTape[i].snd[c], k = no % NSND; if (snd_no(c) == no || (no && sndNo[k] != no)) continue;
    int16_t *a = tapes[data_mine()].snd[c]; for (int j = 0; j < NMINE; j++) a[j] = no ? sndKeep[k][j] : 0; any = 1;
  }
  if (any) { data_sounds(); data_new(); }
}
static void tape_keep(int i) { pastTape[i].id = dataNow < 0 ? 0 : tapes[dataNow].id; pastTape[i].row = dataNow < 0 ? 0 : tapes[dataNow].row; pastTape[i].off = tapeOff; pastTape[i].use = dataNow < 0 ? 0 : tapes[dataNow].use; pastTape[i].has = dataNow < 0 ? 0 : tapes[dataNow].has; for (int c = 0; c < CH; c++) { pastTape[i].up[c] = tapeUp[c]; pastTape[i].snd[c] = (uint8_t)snd_no(c); } }
static void tape_back(int i) {
  int n = -1, was = dataNow < 0 ? 0 : tapes[dataNow].row; for (int k = 0; k < NTP; k++) if (pastTape[i].id && tapes[k].id == pastTape[i].id) n = k;
  if (n < 0 && was && was == pastTape[i].row) n = dataNow;                       /* it has other sounds now, but the same notes */
  if (n < 0 && pastTape[i].row) for (int k = 0; k < NTP; k++) if (tapes[k].id && tapes[k].row == pastTape[i].row && (n < 0 || n != dataWas)) n = k;
  if (n >= NSONG && n != dataNow && was == tapes[n].row) for (int k = 0; k < NVER; k++) tapes[n].ver[k] = tapes[dataNow].ver[k];   /* the same song with other sounds: its versions go along */
  if (n != dataNow) data_use(n);
  if (n >= 0) { ver_back(i); snd_back(i); n = dataNow; }
  if (n >= 0 && !tape_ok(tapes[n].d)) n = -1;
  tapeNow = n; tapeGo = -1; if (n < 0) { tapeOff = 0; return; } if (was != pastTape[i].row) tapeAt = 0;
  tapeOff = pastTape[i].off; for (int c = 0; c < CH; c++) tapeUp[c] = pastTape[i].up[c]; tape_load(); loops_now();
}
static void change(int all) {                /* call this before a change */
  if (uKey >= 0 && !uNew) return;            /* the same fader movement goes on */
  uNew = 0; keep(&past[uPos]); tape_keep(uPos); past[uPos].all = (int16_t)all; uPos = (uPos + 1) % NU; if (uBack < NU - 1) uBack++;
  uFwd = 0;
}
static void moving(int key) {                /* a rest of 0.8 s ends a fader movement */
  if (take >= 0) return;                     /* a full performance is one change */
  if (key != uKey || now - uT > blocks(.8f)) { uKey = key; uNew = 1; }
  uT = now;
}
static int same_loops(int c, const Moves *a, const Moves *b) {
  int i = 0, j = 0; for (int k = 0; k < c; k++) { i += a->n[k]; j += b->n[k]; }
  for (int l = 0; l < NL; l++) if (a->len[c][l] != b->len[c][l]) return 0;
  if (a->n[c] != b->n[c]) return 0;
  for (int k = 0; k < a->n[c]; k++) if (a->e[i + k] != b->e[j + k]) return 0;
  return 1;
}
static int looped(int c, int i) { int l = i == P_ROOT || i == P_OCT ? L_PITCH : i == P_CHORD ? L_TYPE : i == P_RHYTHM ? L_RHY : i == P_TONE ? L_TONE : -1; return l >= 0 && mv.len[c][l] && !(l == L_RHY && beat_own(c)); }
static void restore(const Snap *s, int all) {
  int other = 0; for (int c = 0; c < CH; c++) if (!same_loops(c, &mv, &s->m)) other |= 1 << c;
  if (other) { copy_moves(&mv, &s->m); moved++; }
  if (all) loopBase = stepAbs & ~15u;
  take = -1; loopNew = 1;
  int beat = G[G_BPM] != s->g[G_BPM] || G[G_SWING] != s->g[G_SWING], order = G[G_TURN] != s->g[G_TURN], key = G[G_KEY] != s->g[G_KEY];
  for (int i = 0; i < NG; i++) if (i != G_MASTER) G[i] = s->g[i];
  if (beat) tempo();
  if (all) song = s->song;
  if (order) { turn = -1; if (playing && G[G_TURN]) next_turn(1); }
  for (int c = CH - 1; c >= 0; c--) {
    int32_t *p = P[c]; int note = key, type = 0, any = other >> c & 1;
    for (int i = 0; i < NP; i++) {
      if (p[i] == s->p[c][i] || (!all && (i == P_VOL || i == P_MUTE)) || looped(c, i)) continue;   /* a loop gives its own value */
      p[i] = s->p[c][i]; any = 1;
      if (i == P_ROOT || i == P_OCT || i == P_CHORD) note = 1;
      if (i == P_SOUND || i == P_MODE || i == P_SHAPE || i == P_RTYPE) type = 1;
      if (i == P_MUTE && p[i] & 1) release(c);
    }
    if (own[c] != s->own[c]) { own[c] = s->own[c]; if (p[P_RHYTHM] == OWN) any = 1; }
    freeC[c] = p[P_RHYTHM] == FREE || (!all && freeC[c]);
    if (C[c].seed != s->seed[c]) { C[c].seed = s->seed[c]; if (p[P_MODE] == M_RANDOM) type = 1; }
    if (note || type) { build(c); if (p[P_MODE] == M_RANDOM) loop_order(c); }
    if (type) arp_reset(c);
    if (note || type) edited(c, type || p[P_MODE] != M_CHORD);
    if (any) sel = c;
  }
  loops_now(); layer_change(); uKey = -1; recNew = 15;
  if (rec > 1) { drum_clear(); rec = SOUND(drumC) == DRUMS ? 3 : 2; }
}
static void undo(void) {
  if (!uBack) return;
  if (!uFwd) { keep(&past[uPos]); tape_keep(uPos); }   /* so that redo can come back to here */
  uPos = (uPos + NU - 1) % NU; uBack--; uFwd++; ver_leave(uPos); restore(&past[uPos], past[uPos].all); tape_back(uPos); sweep(-1);
  if (realOff && realAt == uPos) { if (realId == real_id()) for (int c = 0; c < CH; c++) if (realOff >> c & 1) P[c][P_MUTE] &= ~2; realOff = 0; }
}
static void redo(void) {
  if (!uFwd) return;
  int all = past[uPos].all; uPos = (uPos + 1) % NU; uBack++; uFwd--; ver_leave(uPos); restore(&past[uPos], all); tape_back(uPos); sweep(1);
}

/* ---------- permanent memory: the songs stay when the power is off ----------
   First come the new pages, see below. After them are the eight pages of the versions before 0.11: six for long songs, and then two that are a log.
   This version reads the four songs and the last settings from them, but it writes only the band mode there, so an older version still finds its songs.
   In the log, a save adds one record, which takes about 1.5 ms, so the sound goes on.
   A record counts only when its check number is correct, so a power cut during a save cannot break an older song.
   Records 0 to 3 are the songs. Record 4 has the settings from the last power-off, and record 5 the band mode.
   Loops need one to three more records, just before the record of their song. A song without loops is the same as in version 0.5.
   A long song has a page of its own with a number, the tag, and the record of its song holds the same tag. The page is written first, so a power cut
   leaves the old song with its old page. Equal long songs share one page. Five places can need a page, so one page is always free. */
#define FPAGE  4096
#define RWORDS 36
#define RECS   28
#define BASE   65                            /* a song without its loops, in numbers of 16 bits */
#define PART   66                            /* the same for one record with loops */
#define PARTS  3                             /* versions before 0.12 had up to 178 changes */
#define MOVES  ((NL + 1) * CH + NEV)         /* the numbers of all loops */
#define NPLACE 6                             /* four songs, the last settings, the band mode */
#define TPAGES 6
#define POOL   48                            /* the new pages */
#define PW     (FPAGE / 4)
#define LOGW   ((POOL + TPAGES) * PW)        /* where the log starts, in words */
typedef struct { uint8_t n, v; uint16_t tag; uint32_t seq; int16_t s[BASE]; uint16_t parts; uint32_t crc; } Rec;   /* v = 1 */
typedef struct { uint8_t n, v; uint16_t k; uint32_t seq; int16_t d[PART]; uint32_t crc; } Part;                 /* v = 2 */
typedef union { Rec r; Part p; uint32_t w[RWORDS]; } Cell;
_Static_assert(sizeof(Rec) == 4 * RWORDS && sizeof(Part) == 4 * RWORDS && RECS * RWORDS * 4 <= FPAGE, "record size");
_Static_assert(sizeof(Snap) == 2 * (BASE + MOVES) && sizeof(Moves) == 2 * MOVES && MOVES >= PARTS * PART, "song size");
#ifdef SP1                                   /* the device layer gives these three: eight pages of 4096 bytes, empty = 0xFFFFFFFF */
#include "core.h"
#else                                        /* the browser and the tests: a copy with the rules of the chip. A write can only clear bits, and only a wipe sets them */
#ifdef __wasm__                              /* in the browser, the page keeps the songs */
#define NOCHIP
#endif
static uint32_t chip[(POOL + TPAGES + 2) * PW];
static int      cut = -1;                    /* for tests: the power fails after this many writes, in the middle of the last one */
static const uint32_t *chip_map(void) { return chip; }
static void chip_write(int w, uint32_t v) { if (!cut) return; if (cut > 0 && !--cut) v |= rnd(); chip[w] &= v; }
static void chip_wipe(int p) { if (!cut) return; int bad = cut > 0 && !--cut; for (int i = 0; i < FPAGE / 4; i++) chip[p * (FPAGE / 4) + i] |= bad ? rnd() : 0xFFFFFFFFu; }
#endif
static int      where[NPLACE] = { -1, -1, -1, -1, -1, -1 }, page, toWipe;   /* the newest record of each song; the page in use */
static uint32_t seqNo, quietAt;
static const Rec *rec_at(int i) { return (const Rec *)(const void *)(chip_map() + LOGW + i / RECS * PW + i % RECS * RWORDS); }
static int blank(int i) { const uint32_t *w = (const uint32_t *)(const void *)rec_at(i); for (int k = 0; k < RWORDS; k++) if (w[k] != 0xFFFFFFFFu) return 0; return 1; }
static uint32_t crc32(const void *r, unsigned n) {
  static const uint32_t t[16] = { 0, 0x1DB71064u, 0x3B6E20C8u, 0x26D930ACu, 0x76DC4190u, 0x6B6B51F4u, 0x4DB26158u, 0x5005713Cu, 0xEDB88320u, 0xF00F9344u, 0xD6D6A3E8u, 0xCB61B38Cu, 0x9B64C2B0u, 0x86D3D2D4u, 0xA00AE278u, 0xBDBDF21Cu };
  const uint8_t *b = (const uint8_t *)r; uint32_t c = 0xFFFFFFFFu;
  for (unsigned i = 0; i < n; i++) { c ^= b[i]; c = c >> 4 ^ t[c & 15]; c = c >> 4 ^ t[c & 15]; }
  return ~c;
}
static uint32_t check(const void *r) { return crc32(r, sizeof(Rec) - 4); }
static const Part *part_at(int i) { return (const Part *)(const void *)rec_at(i); }
static int valid(int i) {                    /* a song, with all its loops */
  const Rec *r = rec_at(i); if (r->v != 1 || r->n >= NPLACE || r->crc != check(r) || r->parts > PARTS || i % RECS < r->parts) return 0;
  for (int k = 0; k < r->parts; k++) { const Part *p = part_at(i - r->parts + k); if (p->v != 2 || p->n != r->n || p->k != k || p->seq != r->seq || p->crc != check(p)) return 0; }
  return 1;
}
static void get(int i, Snap *d) {
  const Rec *r = rec_at(i); int16_t *a = &d->p[0][0]; int np = r->parts;
  for (int k = 0; k < BASE; k++) a[k] = r->s[k];
  for (int k = 0; k < MOVES; k++) a[BASE + k] = k / PART < np ? part_at(i - np + k / PART)->d[k % PART] : 0;
}
static int parts(const Snap *s) { int any = 0, t = 0; for (int c = 0; c < CH; c++) { t += s->m.n[c]; for (int l = 0; l < NL; l++) any |= s->m.len[c][l]; } return any ? (t + (NL + 1) * CH + PART - 1) / PART : 0; }
static int free_rec(int p) {                 /* the first empty record after the last used one, -1 = the page is full */
  for (int i = RECS - 1; i >= 0; i--) if (!blank(p * RECS + i)) return i + 1 < RECS ? p * RECS + i + 1 : -1;
  return p * RECS;
}
static int fits(int i, const Snap *s) { return i >= 0 && i % RECS + parts(s) < RECS; }
static int put(int i, int n, uint32_t seq, const Snap *s, int tag) {   /* the record of the song is the last one, so that a power cut before it changes nothing */
  const int16_t *a = &s->p[0][0]; int np = parts(s);
  for (int k = 0; k <= np; k++, i++) {
    Cell x; x.r.n = (uint8_t)n; x.r.seq = seq;
    if (k < np) { x.p.v = 2; x.p.k = (uint16_t)k; for (int j = 0; j < PART; j++) x.p.d[j] = a[BASE + k * PART + j]; }
    else { x.r.v = 1; x.r.tag = (uint16_t)tag; x.r.parts = (uint16_t)np; for (int j = 0; j < BASE; j++) x.r.s[j] = a[j]; }
    x.r.crc = check(&x);
    for (int w = 0, at = i / RECS * (FPAGE / 4) + i % RECS * RWORDS; w < RWORDS; w++) chip_write(LOGW + at + w, x.w[w]);
  }
  if (!valid(--i)) return 0;                 /* read it back: a save counts only when it is really there */
  where[n] = i; return 1;
}
static void wipe(int p) { if (free_rec(p) != p * RECS) chip_wipe(POOL + TPAGES + p); }
static void scan(void) {                     /* find the newest record of each song, and the page that has them all */
  uint32_t best[NPLACE] = { 0, 0, 0, 0, 0, 0 }; int count[2] = { 0, 0 };
  seqNo = 0; for (int n = 0; n < NPLACE; n++) where[n] = -1;
  for (int i = 0; i < 2 * RECS; i++) if (valid(i)) { const Rec *r = rec_at(i); if (r->seq > best[r->n]) best[r->n] = r->seq; if (r->seq > seqNo) seqNo = r->seq; }
  for (int i = 0; i < 2 * RECS; i++) if (valid(i) && rec_at(i)->seq == best[rec_at(i)->n]) count[i / RECS]++;
  int f0 = free_rec(0), f1 = free_rec(1); f1 = f1 < 0 ? -1 : f1 - RECS;   /* if both pages have them all: the one with more space */
  page = count[1] > count[0] || (count[1] == count[0] && f1 >= 0 && (f0 < 0 || f1 < f0));
  for (int i = page * RECS; i < (page + 1) * RECS; i++) if (valid(i) && rec_at(i)->seq == best[rec_at(i)->n]) where[rec_at(i)->n] = i;
}
static int store(int n, const Snap *s, int tag) {   /* one page always has the newest record of every song, also when the power fails here */
  static Snap t; int i = free_rec(page);
  if (!fits(i, s)) {                         /* the page is full: take the newest records to the other page */
    int old = page; page = !page; wipe(page);
    for (int k = 0; k < NPLACE; k++) if (k != n && where[k] >= 0 && where[k] / RECS == old) {
      const uint32_t seq = rec_at(where[k])->seq; const int z = rec_at(where[k])->tag; get(where[k], &t); int j = free_rec(page);
      if (!fits(j, &t) || !put(j, k, seq, &t, z)) { scan(); return 0; }
    }
    i = free_rec(page);
  }
  if (!fits(i, s) || !put(i, n, seqNo + 1, s, tag)) return 0;
  seqNo++; toWipe = 1; return 1;
}
/* the pages of the long songs: the length and TAPE_ID, the tag, a check number, one word that stays empty, and then the song, two numbers in each word */
static uint16_t tagOf[TPAGES];               /* the tag of each page, 0 = the page has no complete song */
static const uint32_t *tpage(int p) { return chip_map() + (POOL + p) * PW; }
static uint32_t tcheck(const uint32_t *w) { return crc32(w, 8) ^ crc32(w + 4, 2 * (w[0] >> 16)); }
static int tpage_ok(int p) { const uint32_t *w = tpage(p); const int n = (int)(w[0] >> 16); return (w[0] & 0xFFFF) == TAPE_ID && n > 0 && n <= NTAPE && w[1] > 0 && w[1] < 0x10000 && w[2] == tcheck(w) && tape_ok((const uint16_t *)(const void *)(w + 4)) == n; }
static int tpage_of(int tag) { for (int p = 0; p < TPAGES; p++) if (tag && tagOf[p] == tag) return p; return -1; }
static void tpage_scan(void) { for (int p = 0; p < TPAGES; p++) tagOf[p] = tpage_ok(p) ? (uint16_t)tpage(p)[1] : 0; }
static int tpage_get(int tag, uint16_t *d) {  /* from the memory to a place in the RAM. Returns its length */
  const int p = tpage_of(tag); if (p < 0) return 0; const uint32_t *w = tpage(p); const uint16_t *a = (const uint16_t *)(const void *)(w + 4); const int n = (int)(w[0] >> 16); for (int i = 0; i < n; i++) d[i] = a[i]; return n;
}
/* ---------- versions: each sound can have up to four, for example other melodies or other beats ----------
   One version of each channel plays: it is in P, in own and in the loops. The others are in a list in the data of the song, one record after the other, and a 0 ends the list.
   A record: its length; the channel + 4 * the version + 16 * (one bit for each lane that does not follow the row of parts) + 256 * (octaves up + 8) + 4096 if it has an own sound; the 12 settings;
   the number of the random loop; the tapped rhythm; the lengths of the four loops, two in one number; the changes; the 22 numbers of its own sound, as in Tape.
   So a version has its own sound, its own notes and its own beat. Only the level, and on or off, belong to the button. */
#define V_CH(r)   ((r)[1] & 3)
#define V_NO(r)   ((r)[1] >> 2 & 3)
#define V_OFF(r)  ((r)[1] >> 4 & 15)
#define V_USE(t, c) ((t)->use >> 4 * (c) & 3)
#define V_OWN(r)  ((r)[1] >> 12 & 1)
#define V_NOTES(r) ((r)[0] - VHEAD - (V_OWN(r) ? NMINE : 0))
#define VMAX      (VHEAD + NEV + NMINE)
static int limit(int i, int v), glimit(int i, int v);
static int ver_has(const Tape *t, int c) { return (t->has >> 4 * c & 15) | 1 << V_USE(t, c); }   /* one bit for each version of a channel */
static int ver_end(const Tape *t) { int i = 0; while (i < NVER && t->ver[i]) i += t->ver[i]; return i; }
static uint16_t *ver_find(Tape *t, int c, int k) { for (int i = 0; i < NVER && t->ver[i]; i += t->ver[i]) if (V_CH(t->ver + i) == c && V_NO(t->ver + i) == k) return t->ver + i; return 0; }
static void ver_drop(Tape *t, uint16_t *r) { const int at = (int)(r - t->ver), n = r[0]; for (int i = at; i < NVER; i++) t->ver[i] = i + n < NVER ? t->ver[i + n] : 0; }
static void ver_sweep(Tape *t) { for (int i = 0; i < NVER && t->ver[i];) { uint16_t *r = t->ver + i; const int c = V_CH(r), k = V_NO(r); if (k == V_USE(t, c) || !(t->has >> (4 * c + k) & 1)) ver_drop(t, r); else i += r[0]; } }   /* versions that an undo has taken away, and old copies of what plays now */
static int ver_ok(uint16_t *r) {             /* a record from outside: make its numbers possible. 0 = it is wrong */
  const int n = V_NOTES(r); int16_t len[NL]; if (n < 0 || n > NEV) return 0;
  for (int l = 0; l < NL; l++) len[l] = (int16_t)(r[16 + l / 2] >> 8 * (l & 1) & 255);
  if (!lanes_ok(r + VHEAD, n, len)) return 0;
  for (int i = 0; i < NP; i++) r[2 + i] = i == P_MUTE || i == P_VOL ? 0 : (uint16_t)limit(i, (int16_t)r[2 + i]);
  r[16] = (uint16_t)(len[0] | len[1] << 8); r[17] = (uint16_t)(len[2] | len[3] << 8); r[1] = (uint16_t)((r[1] & 0x10FF) | clampi(r[1] >> 8 & 15, 3, 13) << 8); if (V_OWN(r) && r[r[0] - NMINE] > 2) r[r[0] - NMINE] = 0; return 1;
}
static void ver_in(Tape *t, const uint16_t *d, int len) {   /* a version from a saved song */
  const int at = ver_end(t); if (len + 1 < VHEAD || len + 1 > VMAX || at + len + 1 >= NVER) return;
  uint16_t *r = t->ver + at; r[0] = (uint16_t)(len + 1); for (int i = 0; i < len; i++) r[1 + i] = d[i];
  if (!ver_ok(r) || ver_find(t, V_CH(r), V_NO(r)) != r) { for (int i = 0; i <= len; i++) r[i] = 0; return; }
  t->has |= (uint16_t)(1 << (4 * V_CH(r) + V_NO(r)));
}
static void ver_fix(Tape *t) { t->use &= 0x3333; for (int c = 0; c < CH; c++) { uint16_t *r = ver_find(t, c, V_USE(t, c)); if (r) ver_drop(t, r); t->has = (uint16_t)(t->has | 1 << (4 * c + V_USE(t, c))); } }

/* ---------- a song as one row of numbers ----------
   The same for the permanent memory, the USB cable and the page: pieces, and each one has its kind, its length and so many numbers of 16 bits.
   This version does not have to know all kinds. Those from 32 on are for the page, for example the lyrics. The SP-1 keeps them and gives them back. */
enum { O_SET = 1, O_LOOPS, O_ROW, O_SOUND, O_END, O_NAME, O_WAVE, O_VALUES, O_VERSION, O_USE, O_REAL, O_PAGE = 32 };
#define PHW    4                             /* each new page begins with 4 words */
#define PDATA  (2 * (PW - PHW))
#define OBJ    (2 * PDATA)                   /* the longest song: two pages */
static int o_put(uint16_t *o, int n, int kind, const uint16_t *d, int len) { o[n++] = (uint16_t)kind; o[n++] = (uint16_t)len; for (int i = 0; i < len; i++) o[n++] = d[i]; return n; }
static int obj_make(uint16_t *o, const Snap *s, const Tape *t, int off, int up) {   /* off and up: what the person has changed in a long song */
  int n = o_put(o, 0, O_SET, (const uint16_t *)&s->p[0][0], BASE), sum = 0, any = 0; uint16_t a[NMINE + 2];
  for (int c = 0; c < CH; c++) { sum += s->m.n[c]; for (int l = 0; l < NL; l++) any |= s->m.len[c][l]; }
  if (any || sum) n = o_put(o, n, O_LOOPS, (const uint16_t *)&s->m.len[0][0], (NL + 1) * CH + sum);
  const int row = tape_ok(t->d); if (row) n = o_put(o, n, O_ROW, t->d, row);
  for (int c = 0; c < CH; c++) if (t->snd[c][0]) { const int len = t->snd[c][0] == 2 ? 20 : 17; a[0] = (uint16_t)(c | (t->snd[c][0] - 1) << 8); for (int i = 0; i <= len; i++) a[1 + i] = (uint16_t)t->snd[c][1 + i]; n = o_put(o, n, O_SOUND, a, len + 2); }
  if (t->end) n = o_put(o, n, O_END, &t->end, 1);
  int len = 0; while (len < NNAME && t->name[len]) len++;
  if (len) { for (int i = 0; i < (len + 1) / 2; i++) a[i] = (uint16_t)(t->name[2 * i] | (2 * i + 1 < len ? t->name[2 * i + 1] : 0) << 8); n = o_put(o, n, O_NAME, a, (len + 1) / 2); }
  for (int w = 0; w < NOW_; w++) { any = 0; a[0] = (uint16_t)w; for (int i = 0; i < NHARM / 2; i++) any |= a[1 + i] = (uint16_t)(t->wave[w][2 * i] | t->wave[w][2 * i + 1] << 8); if (any) n = o_put(o, n, O_WAVE, a, 1 + NHARM / 2); }
  for (int i = 0; i < NVER && t->ver[i]; i += t->ver[i]) { const uint16_t *r = t->ver + i; const int c = V_CH(r), k = V_NO(r); if (k != V_USE(t, c) && t->has >> (4 * c + k) & 1) n = o_put(o, n, O_VERSION, r + 1, r[0] - 1); }
  a[0] = t->use; a[1] = (uint16_t)(row ? off : 0); a[2] = (uint16_t)(row ? up : 0); if (a[0] || a[1] || (a[2] && a[2] != 0x8888)) n = o_put(o, n, O_USE, a, 3);
  if (t->real) { a[0] = (uint16_t)t->real; a[1] = (uint16_t)(t->real >> 16); n = o_put(o, n, O_REAL, a, 2); }
  return n;
}
_Static_assert(NNAME / 2 <= NMINE + 2 && 4 + BASE + 2 + (NL + 1) * CH + NEV + 2 + NTAPE + CH * (NMINE + 2) + 3 + 2 + NNAME / 2 + NOW_ * (3 + NHARM / 2) + NVER + 12 + 5 + 4 < OBJ, "the longest song has a place");
static void piece_in(Tape *t, int kind, int len, const uint16_t *d) {   /* what a song has besides its settings and its notes */
  if (kind == O_SOUND && len >= 2 && (d[0] & 255) < CH && d[0] >> 8 < 2) { int16_t *a = t->snd[d[0] & 255]; a[0] = (int16_t)(len > 2 ? 1 + (d[0] >> 8) : 0); for (int k = 1; k < NMINE; k++) a[k] = (int16_t)(k < len ? d[k] : 0); }
  else if (kind == O_END && len) t->end = d[0];
  else if (kind == O_NAME) { for (int k = 0; k < NNAME; k++) t->name[k] = (uint8_t)(k / 2 < len ? d[k / 2] >> 8 * (k & 1) : 0); }
  else if (kind == O_WAVE && len >= 1 + NHARM / 2 && d[0] < NOW_) for (int k = 0; k < NHARM; k++) t->wave[d[0]][k] = (uint8_t)(d[1 + k / 2] >> 8 * (k & 1));
  else if (kind == O_VERSION) ver_in(t, d, len);
  else if (kind == O_USE && len) { t->use = d[0]; if (len > 2) { t->off = d[1]; t->up = d[2]; } }
  else if (kind == O_REAL && len > 1) t->real = d[0] | (uint32_t)d[1] << 16;
}
static int obj_read(const uint16_t *o, int n, Snap *s, Tape *t) {   /* numbers from outside. 0 = this is not a song */
  int set = 0; { int16_t *a = &s->p[0][0]; for (unsigned i = 0; i < sizeof(Snap) / 2; i++) a[i] = 0; } tape_clear(t);
  for (int i = 0; i + 2 <= n && o[i];) {
    const int kind = o[i], len = o[i + 1]; const uint16_t *d = o + i + 2; if (len > n - i - 2) return 0;
    if (kind == O_SET) { if (len < CH * NP + NG) return 0; int16_t *a = &s->p[0][0]; for (int k = 0; k < len && k < BASE; k++) a[k] = (int16_t)d[k]; set = 1; }
    else if (kind == O_LOOPS) { int16_t *a = &s->m.len[0][0]; for (int k = 0; k < len && k < (NL + 1) * CH + NEV; k++) a[k] = (int16_t)d[k]; }
    else if (kind == O_ROW) { if (len > NTAPE) return 0; for (int k = 0; k < NTAPE; k++) t->d[k] = k < len ? d[k] : 0; if (tape_ok(t->d) != len) return 0; }
    else piece_in(t, kind, len, d);
    i += 2 + len;
  }
  if (!set) return 0;
  ver_fix(t);
  for (int c = 0; c < CH; c++) for (int i = 0; i < NP; i++) s->p[c][i] = (int16_t)limit(i, s->p[c][i]);
  for (int i = 0; i < NG; i++) s->g[i] = (int16_t)glimit(i, s->g[i]);
  moves_fix(&s->m); s->all = 0; return 1;
}
/* ---------- the new pages ----------
   A song has one or two pages. Each page has 4 words first: 0x6F53, the place (0 to 15 = the songs, 16 = the present song when the power went off), the part and the number of parts; a number that goes up with each save; the length of the song in numbers; a check number.
   A save goes to empty pages. The song counts when all its pages are complete, and then the pages of the older one can go. So a power cut leaves the old song.
   A song with the length 0 says that the place was cleared. Pages are wiped later, when there is no sound. */
#define NOBJ   (NPL + 1)
#define PMAGIC 0x6F53u
enum { PG_EMPTY, PG_USED, PG_OLD, PG_NEW };
static int16_t  objPage[NOBJ][2]; static int32_t objLen[NOBJ];   /* the pages of each song and its length, -1 = none */
static uint32_t objSeq[NOBJ], poolSeq, poolNew; static uint8_t pageIs[POOL]; static int pageNext;   /* poolNew: the places that changed since the host asked last */
static uint16_t obj[OBJ];                    /* the slow side makes and reads its songs here */
static const Tape NONE;                     /* a song without data */
static const uint32_t *ppage(int p) { return chip_map() + p * PW; }
static uint32_t pcheck(const uint32_t *w, int part) { int n = (int)(w[2] & 0xFFFF) - part * PDATA; n = clampi(n, 0, PDATA); return crc32(w, 12) ^ crc32(w + PHW, 2 * (unsigned)n); }
static int page_ok(int p) { const uint32_t *w = ppage(p); const int n = (int)(w[2] & 0xFFFF), part = w[0] >> 24 & 15, parts_ = (int)(w[0] >> 28); return (w[0] & 0xFFFF) == PMAGIC && (w[0] >> 16 & 255) < NOBJ && n <= OBJ && !(w[2] >> 16) && parts_ == (n > PDATA ? 2 : 1) && part < parts_ && w[3] == pcheck(w, part); }
static int page_blank(int p) { const uint32_t *w = ppage(p); for (int k = 0; k < PW; k++) if (w[k] != 0xFFFFFFFFu) return 0; return 1; }
static int page_with(uint32_t seq, int part) { for (int p = 0; p < POOL; p++) if (ppage(p)[1] == seq && (ppage(p)[0] & 0xFFFF) == PMAGIC && (int)(ppage(p)[0] >> 24 & 15) == part && page_ok(p)) return p; return -1; }
static void pool_scan(void) {
  poolSeq = 0; for (int k = 0; k < NOBJ; k++) { objLen[k] = -1; objSeq[k] = 0; objPage[k][0] = objPage[k][1] = -1; }
  for (int p = 0; p < POOL; p++) {
    pageIs[p] = page_blank(p) ? PG_EMPTY : PG_OLD; if (pageIs[p] == PG_EMPTY || !page_ok(p)) continue;
    const uint32_t *w = ppage(p), seq = w[1]; const int k = w[0] >> 16 & 255; if (seq > poolSeq) { poolSeq = seq; pageNext = (p + 1) % POOL; }
    if (w[0] >> 24 & 15 || seq < objSeq[k]) continue;
    const int q = w[0] >> 28 == 2 ? page_with(seq, 1) : -1; if (w[0] >> 28 == 2 && q < 0) continue;   /* the second page is not there */
    objSeq[k] = seq; objLen[k] = (int32_t)(w[2] & 0xFFFF); objPage[k][0] = (int16_t)p; objPage[k][1] = (int16_t)q;
  }
  for (int k = 0; k < NOBJ; k++) for (int i = 0; i < 2; i++) if (objPage[k][i] >= 0) pageIs[objPage[k][i]] = PG_USED;
}
static int page_take(void) {                 /* the next empty page. If there is none, an old one must go now */
  for (int kind = PG_EMPTY; kind <= PG_OLD; kind += 2) for (int i = 0; i < POOL; i++) { const int p = (pageNext + i) % POOL; if (pageIs[p] != kind) continue; if (kind) chip_wipe(p); if (!page_blank(p)) { pageIs[p] = PG_OLD; continue; } pageNext = (p + 1) % POOL; pageIs[p] = PG_NEW; return p; }
  return -1;
}
static int pool_put(int k, const uint16_t *o, int n) {   /* 0 = it did not work, and the old song is still there */
  const int parts_ = n > PDATA ? 2 : 1; int at[2] = { -1, -1 }, ok = 1; const uint32_t seq = poolSeq + 1; poolSeq = seq;
  for (int i = 0; i < parts_ && ok; i++) {
    const int p = at[i] = page_take(), len = clampi(n - i * PDATA, 0, PDATA); if (p < 0) { ok = 0; break; }
    const uint16_t *a = o + i * PDATA; uint32_t w[PHW] = { PMAGIC | (uint32_t)k << 16 | (uint32_t)i << 24 | (uint32_t)parts_ << 28, seq, (uint32_t)n, 0 };
    for (int j = 0; j < len; j += 2) chip_write(p * PW + PHW + j / 2, a[j] | (uint32_t)(j + 1 < len ? a[j + 1] : 0) << 16);
    for (int j = 0; j < 3; j++) chip_write(p * PW + j, w[j]);
    chip_write(p * PW + 3, crc32(w, 12) ^ crc32(ppage(p) + PHW, 2 * (unsigned)len));
    if (!page_ok(p) || ppage(p)[1] != seq) ok = 0;   /* read it back: a save counts only when it is really there */
  }
  toWipe = 1; for (int i = 0; i < 2; i++) { if (at[i] >= 0) pageIs[at[i]] = ok ? PG_USED : PG_OLD; if (ok && objPage[k][i] >= 0) pageIs[objPage[k][i]] = PG_OLD; }
  if (!ok) return 0;
  objPage[k][0] = (int16_t)at[0]; objPage[k][1] = (int16_t)at[1]; objLen[k] = n; objSeq[k] = seq; poolNew |= 1u << k; return 1;
}
static int pool_get(int p0, int p1, uint16_t *o) {   /* returns the length */
  const int n = (int)(ppage(p0)[2] & 0xFFFF); for (int i = 0; i < n; i++) o[i] = ((const uint16_t *)(const void *)(ppage(i < PDATA ? p0 : p1) + PHW))[i % PDATA]; return n;
}
static int pool_same(int k, const uint16_t *o, int n) { if (objLen[k] != n) return 0; for (int i = 0; i < n; i++) if (((const uint16_t *)(const void *)(ppage(objPage[k][i / PDATA]) + PHW))[i % PDATA] != o[i]) return 0; return 1; }
/* ---------- the sample songs of a new SP-1: in the last four places, so that the rocker has songs from the start. The person can clear them, and then they do not come back ---------- */
static int given;                            /* they were there already. This is saved with the last settings */
static int in_log(int k) { return k < 4 && where[k] >= 0; }   /* a song of an older version. It counts only until there is a newer one in the new pages */
static int obj_has(int k) { return objLen[k] > 0 || (objLen[k] < 0 && in_log(k)); }
static void pool_clear(int k) { if (obj_has(k)) pool_put(k, obj, 0); }
static uint16_t page_num(int p, int q, int i) { return ((const uint16_t *)(const void *)(ppage(i < PDATA ? p : q) + PHW))[i % PDATA]; }
static int obj_more(uint16_t *o, int n, uint32_t from) {   /* the pieces for the page come from the copy that the song was loaded from, if it is still there */
  const int p = from ? page_with(from, 0) : -1; if (p < 0) return n;
  const int two = ppage(p)[0] >> 28 == 2, q = two ? page_with(from, 1) : p, all = (int)(ppage(p)[2] & 0xFFFF); if (q < 0) return n;
  for (int i = 0; i + 2 <= all;) {
    const int kind = page_num(p, q, i), len = page_num(p, q, i + 1); if (!kind || i + 2 + len > all) break;
    if (kind >= O_PAGE && n + 2 + len <= OBJ) for (int k = 0; k < 2 + len; k++) o[n++] = page_num(p, q, i + k);
    i += 2 + len;
  }
  return n;
}
EXPORT uint32_t core_place_real(int k) {     /* the file with the recordings of a saved song, 0 = it has none */
  if (k < 0 || k >= NPL || objLen[k] <= 0) return 0;
  const int p = objPage[k][0], q = objPage[k][1], n = objLen[k]; for (int i = 0; i + 2 <= n;) { const int kind = page_num(p, q, i), len = page_num(p, q, i + 1); if (!kind || i + 2 + len > n) break; if (kind == O_REAL && len > 1) return page_num(p, q, i + 2) | (uint32_t)page_num(p, q, i + 3) << 16; i += 2 + len; }
  return 0;
}
static int obj_load(int k, Snap *s, Tape *t) {   /* the song of a place, from the new pages or from the old ones. 0 = there is none */
  if (objLen[k] > 0) { if (!obj_read(obj, pool_get(objPage[k][0], objPage[k][1], obj), s, t)) return 0; t->from = objSeq[k]; return 1; }
  if (objLen[k] == 0 || !in_log(k)) return 0;
  get(where[k], s); for (int c = 0; c < CH; c++) for (int i = 0; i < NP; i++) s->p[c][i] = (int16_t)limit(i, s->p[c][i]);
  for (int i = 0; i < NG; i++) s->g[i] = (int16_t)glimit(i, s->g[i]);
  moves_fix(&s->m); s->all = 0; tape_clear(t); tpage_get(rec_at(where[k])->tag, t->d); return 1;
}
static void store_tick(void) {               /* a wipe takes 85 ms of the chip's time, so do it after 3 s of silence, and only one at a time */
  if (!toWipe) return;
  if (playing || C[0].on || C[1].on || C[2].on || C[3].on) quietAt = now;
  else if (now - quietAt > blocks(3.f)) {
    int here = 1; for (int k = 0; k < NPLACE; k++) here &= where[k] < 0 || where[k] / RECS == page; if (here && free_rec(!page) != !page * RECS) { wipe(!page); return; }
    for (int p = 0; p < POOL; p++) if (pageIs[p] == PG_OLD) { chip_wipe(p); pageIs[p] = page_blank(p) ? PG_EMPTY : PG_OLD; return; }
    for (int k = 0; k < NOBJ; k++) if (objLen[k] == 0 && !in_log(k)) { chip_wipe(objPage[k][0]); pageIs[objPage[k][0]] = PG_EMPTY; objLen[k] = -1; objPage[k][0] = -1; return; }   /* the place is empty, and no older song is left that could come back */
    toWipe = 0;
  }
}
/* ---------- songs: 16 places to save, four on the track buttons and four banks of them ----------
   The four songs of the present bank are in the RAM. After a change of the bank, the slow side gets the other four (on the SP-1 from the permanent memory, in the browser from the page) */
enum { E_SAVED = 1, E_SONG, E_NEXT, E_EMPTY, E_FAILED, E_LOOP, E_FULL, E_CLEARED, E_BANK, E_END, E_VERSION, E_VNEW, E_VOFF, E_VNO, E_PLAIN };   /* the simple controls: 0 = the first song, 1 = other sounds; for all: 2 = all recordings, 3 = all synth, 4 = locked, 5 = not locked. The four before it: the channel + 4 * the version. E_VNO: 0 = this is the only version, 1 = all four places are full, 2 = no space */
static Snap     slot[NSONG], io;
static uint32_t menuT;
static int      pickT = -1, clearT = -1, saves;
static void event(int kind, int n) { events = ((events >> 8) + 1) << 8 | kind << 4 | n; }
#define PLACE(n) (bank * NSONG + (n))
#define HAS(n)   (used >> PLACE(n) & 1)
static void go_song(int n) {
  int was = sel; nextSong = -1; uKey = -1; change(1); if (rec > 1) rec = 0;
  if (latch) { latch = 0; heldT = -1; }
  for (int c = 0; c < CH; c++) release(c);
  restore(&slot[n], 1); song = PLACE(n); sel = was; turn = -1; tape_use(tapes[n].id ? n : -1); loops_now();
  for (int c = 0; c < CH; c++) { C[c].pend = 0; arp_reset(c); }
  event(E_SONG, PLACE(n));
}
/* The write itself can wait. On the SP-1 a slow thread does it, so that the sound goes on; in the browser it happens at once.
   Each number has one writer: the sound side counts up want, the slow side answers with did and good. */
static volatile uint8_t want[NSONG], did[NSONG], good[NSONG], savePl[NSONG];
static volatile uint8_t loadWant[NSONG], loadDid[NSONG];   /* the same for songs that the slow side brings into the RAM. Until then, the button does nothing */
static volatile uint32_t offWant; static volatile uint32_t offDid;   /* the places to clear: the sound side changes a bit, and the slow side makes its own the same */
#define BUSY(n)  (loadWant[n] != loadDid[n])
static uint8_t  told[NSONG];
static Snap     away;                        /* the song of the normal mode, while the band mode is on */
static void save_song(int n) { if (BUSY(n)) return; song = PLACE(n); tape_copy(n); if (easy) { copy(&slot[n], &away); slot[n].song = away.song = (int16_t)song; } else keep(&slot[n]); used |= 1 << song; saves++; savePl[n] = (uint8_t)song; want[n]++; }
static void data_away(int n) {               /* another song comes to this place in the RAM. If it plays now, it goes on from another place */
  if (dataNow != n) return;
  const int k = spare(); tape_same(&tapes[k], &tapes[n]); if (tapeNow == n) tapeNow = k; tapeIn = dataNow = k;
}
static void clear_place(int k) {             /* a song that plays now goes on */
  if (!(used >> k & 1)) return;
  const int n = k % NSONG; if (k / NSONG == bank) { if (BUSY(n)) return; data_away(n); tape_clear(&tapes[n]); if (nextSong == n) nextSong = -1; }
  used &= ~(1 << k); if (song == k) song = -1; saves++; offWant ^= 1u << k; event(E_CLEARED, k);
}
static void bank_go(int b) {
  b = clampi(b, 0, NBANK - 1); if (b == bank) return;
  if (nextSong >= 0) go_song(nextSong);
  for (int n = 0; n < NSONG; n++) { data_away(n); tapes[n].id = 0; } bank = b; for (int n = 0; n < NSONG; n++) loadWant[n]++; event(E_BANK, b);
}
static void menu_open(int on) { menu = on; menuT = now; pickT = clearT = -1; }
static volatile uint8_t loadGood[NSONG];
#ifdef NOCHIP                                /* the page keeps the songs: it asks for the places that wait, and gives them with core_place() */
EXPORT void core_work(void) { for (int n = 0; n < NSONG; n++) if (did[n] != want[n]) { good[n] = 1; did[n] = want[n]; } offDid = offWant; }
#else
static Snap workS; static Tape workT; static uint16_t slowId = 1;
static volatile uint32_t savFrom[NSONG], savSeq[NSONG];   /* a save: the copy that the song came from, and the new one, which has the pieces for the page too */
EXPORT void core_work(void) {                /* the slow side. First the places to clear, then the saves: only what is still true counts */
  for (int k = 0; k < NPL; k++) if ((offDid ^ offWant) >> k & 1) { offDid ^= 1u << k; if (!(used >> k & 1)) pool_clear(k); }
  for (int n = 0; n < NSONG; n++) if (did[n] != want[n]) {
    uint8_t w; int k; do { w = want[n]; k = savePl[n]; copy(&workS, &slot[n]); tape_same(&workT, &tapes[n]); } while (w != want[n]);   /* again, if the sound side changed it during the copy */
    int ok = 1; if (used >> k & 1) { const int len = obj_more(obj, obj_make(obj, &workS, &workT, workT.off, workT.up), workT.from); ok = pool_put(k, obj, len); savFrom[n] = workT.from; savSeq[n] = ok ? objSeq[k] : workT.from; }
    good[n] = (uint8_t)ok; did[n] = w;
  }
  for (int n = 0; n < NSONG; n++) if (loadDid[n] != loadWant[n]) {
    const uint8_t w = loadWant[n]; const int k = PLACE(n), ok = obj_load(k, &workS, &workT); if (!ok) tape_clear(&workT);
    workS.song = (int16_t)k; copy(&slot[n], &workS); workT.id = 0; tape_same(&tapes[n], &workT); if (tape_any(&workT)) { slowId += 2; tapes[n].row = slowId; tapes[n].id = slowId; }
    loadGood[n] = (uint8_t)ok; loadDid[n] = w;
  }
  store_tick();
}
#endif
static void answers(void) {                  /* the sound side: say when a song is really in the memory */
  static uint8_t seen[NSONG];
  for (int n = 0; n < NSONG; n++) if (told[n] != did[n]) {
    told[n] = did[n]; if (!(used >> savePl[n] & 1)) continue;
#ifndef NOCHIP
    if (tapes[n].from == savFrom[n]) tapes[n].from = savSeq[n];   /* the older copy goes away soon: the next save takes the pieces for the page from the new one */
    if (dataNow >= 0 && tapes[dataNow].from == savFrom[n]) tapes[dataNow].from = savSeq[n];
#endif
    if (good[n]) bar(3, 4);
    event(good[n] ? E_SAVED : E_FAILED, savePl[n]);
  }
  for (int n = 0; n < NSONG; n++) if (seen[n] != loadDid[n]) { seen[n] = loadDid[n]; if (!loadGood[n] && !BUSY(n)) used &= ~(1 << PLACE(n)); }
}
static void menu_tick(void) {                /* hold a song button: the side lights fill, then the song is saved. A filled place needs a longer hold */
  if (!menu) return;
  if (pickT >= 0) {
    float h = (float)(now - B[pickT].t) / blkRate, need = HAS(pickT) ? 1.6f : .9f;
    menuT = now;
    if (h >= need) { save_song(pickT); pickT = -1; menu = 0; }
    else if (h > .35f) { barVal = (int)(h / need * 100.f); barMax = 101; barTill = now + 3; }
  } else if (clearT >= 0) {                  /* minus and a song button: the side lights go out, then the place is empty */
    float h = (float)(now - B[clearT].t) / blkRate; menuT = now;
    if (h >= 1.8f) { clear_place(PLACE(clearT)); clearT = -1; } else if (h > .2f) { barVal = (int)(100.f - (h - .2f) / 1.6f * 100.f); barMax = 101; barTill = now + 3; }
  } else if (now - menuT > blocks(6.f)) menu = 0;
}

/* ---------- the versions of the present song ----------
   Hold the rocker up or down, and push a track button: its next version, or the one before it, from the next bar. Hold the track button too, until the side lights are full (rocker up):
   the sound gets one more version, a copy of the present one. Rocker down: the present version goes away. */
static uint16_t verRec[VMAX];                /* one record, for the sound side */
static uint32_t verTill;                     /* until then, the side lights show the versions of channel verC */
static int      verT = -1, verUp, verC;      /* the track button that is down with the rocker; up or down */
static void ver_show(int c) { verC = c; verTill = now + blocks(1.6f); }
static void ver_make(int c, int k) {         /* what this channel plays now, as a record */
  const uint16_t *e = loop_of(c); const int off = tapeNow < 0 ? 15 : tapeOff >> c * NL & 15; int16_t len[NL]; int n = VHEAD;
  const int own_ = dataNow >= 0 && P[c][P_SOUND] >= OWNS && tapes[dataNow].snd[c][0]; verRec[1] = (uint16_t)(c | k << 2 | off << 4 | (tapeNow < 0 ? 8 : tapeUp[c] + 8) << 8 | own_ << 12);
  for (int i = 0; i < NP; i++) verRec[2 + i] = i == P_MUTE || i == P_VOL ? 0 : (uint16_t)P[c][i];
  verRec[14] = C[c].seed; verRec[15] = off >> L_RHY & 1 ? own[c] : 0;
  for (int l = 0; l < NL; l++) len[l] = (int16_t)(off >> l & 1 ? mv.len[c][l] : 0);
  for (int i = 0; i < mv.n[c]; i++) if (off >> (e[i] >> 7 & 3) & 1) verRec[n++] = e[i];
  if (own_) for (int i = 0; i < NMINE; i++) verRec[n++] = (uint16_t)tapes[dataNow].snd[c][i];
  verRec[16] = (uint16_t)(len[0] | len[1] << 8); verRec[17] = (uint16_t)(len[2] | len[3] << 8); verRec[0] = (uint16_t)n;
}
static int ver_stow(int c, int must) {       /* the present version goes to the list, if the channel has others or if it must. 0 = there is no space */
  if (dataNow < 0) return 1;
  Tape *t = &tapes[dataNow]; const int k = V_USE(t, c); if (!must && ver_has(t, c) == 1 << k) return 1;
  ver_make(c, k); uint16_t *r = ver_find(t, c, k);
  if (r) {                                   /* a loop moves its settings all the time: that is not a change */
    const uint8_t of[NL][2] = { { P_ROOT, P_OCT }, { P_CHORD, P_CHORD }, { P_RHYTHM, P_RHYTHM }, { P_TONE, P_TONE } };
    for (int l = 0; l < NL; l++) if (mv.len[c][l]) for (int j = 0; j < 2; j++) verRec[2 + of[l][j]] = r[2 + of[l][j]];
    int same = r[0] == verRec[0]; for (int i = 1; same && i < r[0]; i++) same = r[i] == verRec[i];
    if (same) return 1;
  }
  t = &tapes[data_mine()]; r = ver_find(t, c, k);
  if (ver_end(t) - (r ? r[0] : 0) + verRec[0] >= NVER) { ver_sweep(t); r = ver_find(t, c, k); if (ver_end(t) - (r ? r[0] : 0) + verRec[0] >= NVER) return 0; }
  if (r) ver_drop(t, r);
  r = t->ver + ver_end(t); for (int i = 0; i < verRec[0]; i++) r[i] = verRec[i];
  data_new(); return 1;
}
static int ver_sound(int c, const uint16_t *r) {   /* the own sound of a record. It is now the one of this channel. 1 = it is another one */
  if (!V_OWN(r) || dataNow < 0) return 0;
  const uint16_t *x = r + r[0] - NMINE; int same = 1; for (int i = 0; i < NMINE; i++) same &= (uint16_t)tapes[dataNow].snd[c][i] == x[i];
  if (same) return 0;
  int16_t *a = tapes[data_mine()].snd[c]; for (int i = 0; i < NMINE; i++) a[i] = (int16_t)x[i];
  return 1;
}
static int ver_play(int c, const uint16_t *r) {   /* this channel goes on with a record. 0 = there is no space for its loops. A record in the list must be in the place of data_mine() */
  const int n = V_NOTES(r), off = V_OFF(r); int16_t len[NL]; int t = n; for (int k = 0; k < CH; k++) if (k != c) t += own_notes(k);
  if (t > NEV) return 0;
  for (int l = 0; l < NL; l++) len[l] = (int16_t)(r[16 + l / 2] >> 8 * (l & 1) & 255);
  const int drums = SOUND(c) == DRUMS; release(c); C[c].pend = 0; if (ver_sound(c, r)) data_sounds();
  for (int i = 0; i < NP; i++) if (i != P_MUTE && i != P_VOL) P[c][i] = (int16_t)r[2 + i];
  if ((SOUND(c) == DRUMS) != drums) hist_off(c);
  own[c] = r[15]; freeC[c] = P[c][P_RHYTHM] == FREE; if (tapeNow >= 0) for (int k = 0; k < CH; k++) if (k != c) for (int l = 0; l < NL; l++) if (!(tapeOff >> (k * NL + l) & 1)) lane_cut(k, l);   /* the notes of the row come back below */
  moves_set(c, len, r + VHEAD, n);
  if (tapeNow >= 0) { tapeOff = (uint16_t)((tapeOff & ~(15 << c * NL)) | off << c * NL); tapeUp[c] = (int8_t)((r[1] >> 8 & 15) - 8); tape_load(); }
  build(c); C[c].seed = r[14]; if (P[c][P_MODE] == M_RANDOM) loop_order(c);
  arp_reset(c); toneN[c] = 0; loopNew = 1; return 1;
}
static int ver_use(int c, int k) {           /* another version plays. Call change() before it. 0 = there is no space */
  if (dataNow < 0 || k == V_USE(&tapes[dataNow], c)) return 1;
  if (!ver_stow(c, 0)) return 0;
  Tape *t = &tapes[data_mine()]; const uint16_t *r = ver_find(t, c, k); if (!r || !ver_play(c, r)) return 0;
  t->use = (uint16_t)((t->use & ~(15 << 4 * c)) | k << 4 * c); data_new(); sel = c; return 1;
}
static void ver_tick(void) {                 /* at the start of a bar, or when the music stops */
  int any = 0; for (int c = 0; c < CH; c++) any |= verGo[c] >= 0; if (!any || easy || take >= 0 || rec > 1) return;
  uKey = -1; change(0);
  for (int c = 0; c < CH; c++) if (verGo[c] >= 0) { const int k = verGo[c]; verGo[c] = -1; if (!ver_use(c, k)) event(E_FULL, c); }
  loops_now();
}
static void ver_choose(int c, int k) {       /* a version that is there */
  if (dataNow < 0 || !(ver_has(&tapes[dataNow], c) >> k & 1)) return;
  ver_show(c); event(E_VERSION, c | k << 2); verGo[c] = (int8_t)(k == V_USE(&tapes[dataNow], c) ? -1 : k); if (!playing) ver_tick();
}
static void ver_step(int c, int d) {         /* the next version, or the one before */
  const int has = dataNow < 0 ? 1 : ver_has(&tapes[dataNow], c); int k = dataNow < 0 ? 0 : verGo[c] >= 0 ? verGo[c] : V_USE(&tapes[dataNow], c);
  if (real_has(c)) {                         /* the recording comes before the first version, and after the last one */
    int j = k; ver_show(c);
    if (rnow >> c & 1) { P[c][P_MUTE] |= 2; j = d > 0 ? 0 : 3; while (!(has >> j & 1)) j += d; } else { j += d; while (j >= 0 && j < 4 && !(has >> j & 1)) j += d; if (j < 0 || j > 3) { P[c][P_MUTE] &= ~2; real_back(); return; } }
    if (j != k) ver_choose(c, j); else if (verGo[c] >= 0) verGo[c] = -1;
    return;
  }
  if (!(has & (has - 1))) { ver_show(c); event(E_VNO, c); return; }
  do k = (k + d) & 3; while (!(has >> k & 1)); ver_choose(c, k);
}
static void ver_new(int c) {                 /* one more version: at first, a copy of the present one */
  const int has = dataNow < 0 ? 1 : ver_has(&tapes[dataNow], c); int k = 0; while (has >> k & 1) k++;
  ver_show(c); if (k > 3) { event(E_VNO, c | 1 << 2); return; }
  if (real_has(c)) P[c][P_MUTE] |= 2;
  uKey = -1; change(0); Tape *t = &tapes[data_mine()]; const uint16_t old = t->has; t->has |= (uint16_t)((1 << V_USE(t, c) | 1 << k) << 4 * c);
  if (!ver_stow(c, 0)) { t->has = old; event(E_VNO, c | 2 << 2); return; }
  t->use = (uint16_t)((t->use & ~(15 << 4 * c)) | k << 4 * c); verGo[c] = -1; sel = c; data_new(); event(E_VNEW, c | k << 2);
}
static void ver_off(int c) {                 /* the present version goes away, and the one before it plays */
  const int has = dataNow < 0 ? 1 : ver_has(&tapes[dataNow], c); ver_show(c); if (!(has & (has - 1)) || rnow >> c & 1) { event(E_VNO, c); return; }
  uKey = -1; change(0); Tape *t = &tapes[data_mine()]; const int k = V_USE(t, c); int j = k; do j = (j - 1) & 3; while (!(has >> j & 1));
  const uint16_t *r = ver_find(t, c, j); if (!r || !ver_play(c, r)) { event(E_FULL, c); return; }
  t->use = (uint16_t)((t->use & ~(15 << 4 * c)) | j << 4 * c); t->has &= (uint16_t)~(1 << (4 * c + k)); if (!(ver_has(t, c) & (ver_has(t, c) - 1))) t->has &= (uint16_t)~(15 << 4 * c);
  verGo[c] = -1; sel = c; data_new(); loops_now(); event(E_VOFF, c | j << 2);
}
static int ver_add(const uint16_t *d, int len) {   /* from the page. The bits of the first number: 15 = it is a new version, 14 = it takes the place of the present one. 0 = no space, or the numbers are wrong. Call change() before it */
  if (len + 1 < VHEAD || len + 1 > VMAX) return 0;
  static uint16_t in[VMAX]; in[0] = (uint16_t)(len + 1); for (int i = 0; i < len; i++) in[1 + i] = d[i];
  const int c = d[0] & 3, has = dataNow < 0 ? 1 : ver_has(&tapes[dataNow], c); int k = 0; while (has >> k & 1) k++; if (!ver_ok(in)) return 0;
  int t_ = V_NOTES(in); for (int i = 0; i < CH; i++) if (i != c) t_ += own_notes(i);
  if (t_ > NEV) return 0;
  if (!(d[0] >> 14 & 1) && k < 4) {          /* what plays now stays as a version of its own */
    Tape *t = &tapes[data_mine()]; const uint16_t old = t->has; t->has |= (uint16_t)((1 << V_USE(t, c) | 1 << k) << 4 * c); if (!ver_stow(c, 0)) { t->has = old; return 0; }
    t->use = (uint16_t)((t->use & ~(15 << 4 * c)) | k << 4 * c);
  } else { if (V_OWN(in)) data_mine(); k = dataNow < 0 ? 0 : V_USE(&tapes[dataNow], c); }
  ver_play(c, in); verGo[c] = -1; sel = c; P[c][P_MUTE] = real_has(c) ? 2 : 0; data_new(); ver_show(c); loops_now(); event(E_VNEW, c | k << 2); return 1;
}
static void ver_leave(int i) {               /* before an undo or a redo: a channel that gets another version now leaves its present one as it is */
  for (int c = 0; c < CH; c++) verGo[c] = -1;
  if (dataNow < 0 || pastTape[i].row != tapes[dataNow].row) return;
  for (int c = 0; c < CH; c++) if (V_USE(&pastTape[i], c) != V_USE(&tapes[dataNow], c)) (void)ver_stow(c, pastTape[i].has >> (4 * c + V_USE(&tapes[dataNow], c)) & 1);
}
static void ver_back(int i) {                /* the versions after an undo or a redo */
  const Tape *t = &tapes[dataNow]; int has = pastTape[i].has; for (int c = 0; c < CH; c++) for (int k = 0; k < 4; k++) if (has >> (4 * c + k) & 1 && k != V_USE(&pastTape[i], c) && !ver_find(&tapes[dataNow], c, k)) has &= ~(1 << (4 * c + k));
  if (t->use == pastTape[i].use && t->has == has) return;
  Tape *q = &tapes[data_mine()]; q->use = pastTape[i].use; q->has = (uint16_t)has; data_new();
}
static void ver_hold(void) {                 /* in each block: the rocker and a track button are down */
  if (verT < 0) return;
  const float h = (float)(now - B[verT].t) / blkRate, need = verUp ? 1.f : 1.7f;
  if (h >= need) { const int c = verT; verT = -1; if (verUp) ver_new(c); else ver_off(c); }
  else if (h > .35f) { barVal = (int)((verUp ? (h - .35f) / (need - .35f) : 1.f - (h - .35f) / (need - .35f)) * 100.f); barMax = 101; barTill = now + 3; }
}

/* ---------- a take: two fast pushes on a track button, and the second one stays down. What the person then does becomes a loop ----------
   The grid has the value of each lane for each step. A fader passes other values on its way, and a hand is never fully in time.
   So a quick move from one value to another becomes one change at the most probable step, without the values between. A slow slide stays as it was. */
static uint8_t  grid[NL][128];
static float    takeT, takeU;                /* when it began, in steps; the same, also below 0 */
static int      takeS, takeHalf, takeOver, tapId = -1, tapBack; static uint32_t tapT;   /* the present step; the last short push of a track button */
typedef struct { uint8_t from, now, busy, old; int at; float a, b, end; } Hand;
static Hand     hand[L_TONE];
#define NOKEY 255                             /* keys in a take: nothing starts or ends at this step */
static uint8_t  keyRec, grpN, grpShut, grpNote[NV], keySoon; static uint32_t grpT; static int grpAt;   /* the notes of this take come from keys; the keys of the present chord (grpShut: one of them is up again, so the next key is a new note), when its first key went down, and its step; keySoon: one bit for each sound whose new loop plays as soon as its keys are up */                /* from: the last value that stayed, and old: the one before it; at: the step of that change, and end: its time; a and b: the time of the first and last movement since then */
static float heard_t(void) { return (float)(int32_t)(stepAbs - loopBase) + (float)stepPh * (1.f / 4294967296.f) - steps(tapLate); }   /* a person plays to the sound that he hears */
static void take_start(int c) {
  take = c; touched = takeOver = 0; uKey = 50; uNew = 1; keyRec = grpN = 0; grpAt = -1;
  float t = takeU = heard_t(); takeT = t < 0 ? 0 : t; takeS = (int)takeT; takeHalf = 0;
  for (int l = 0; l < NL; l++) { uint8_t v = (uint8_t)lane_get(c, l); grid[l][takeS & 127] = grid[l][(takeS + 1) & 127] = v; if (l < L_TONE) { Hand *h = &hand[l]; h->from = h->now = h->old = v; h->busy = 0; h->at = -1; h->end = -99.f; } }
}
static void lane_mine(int c, int l) {        /* the person moves this lane now: call it before the change */
  if (c != take) { if (loop_has(c, l)) lane_off(c, l); return; }
  if (touched >> l & 1 || (l == L_RHY && beat_own(c))) return;   /* a tapped beat stays at the top of fader 3 */
  if (mv.len[c][l]) for (int k = (int)(takeT + .5f); k <= takeS; k++) grid[l][k & 127] = (uint8_t)(l == L_PITCH && loop_at(c, l, k) == REST ? lane_get(c, l) : l < L_TONE ? loop_at(c, l, k) : (loop_at(c, l, k) + 4) / 8);   /* the old loop, until now */
  touched |= 1 << l; tapeOff |= (uint16_t)(1 << (c * NL + l)); toneN[c] = 0; if (l < L_TONE) hand[l].from = hand[l].now = (uint8_t)lane_get(c, l);
}
static int strong(int k) { return !(k & 15) ? 4 : !(k & 7) ? 3 : !(k & 3) ? 2 : !(k & 1); }   /* a bar, a half bar, a beat, an eighth */
static void settle(int l) {                  /* the value stays: find its step */
  static const float odds[5] = { .7f, -.4f, -1.4f, -1.6f, -2.1f };             /* most changes are on a beat */
  Hand *h = &hand[l]; float a = h->a, b = h->b, soon = steps(.2f), w = steps(.045f), best = 1e9f; int at = h->at, jump = h->now - h->from, was = h->from - h->old, k;
  h->busy = 0; if (soon > 1.5f) soon = 1.5f; if (w < .3f) w = .3f;
  if (a - h->end < soon && jump * jump == 1 && was * was > 1) h->from = h->old;   /* a hand corrects its last jump by one position: that is the same change */
  else if (b - a > steps(.30f)) at = -1;                                          /* a slide */
  else {
    float m = (a + b) * .5f - steps(.025f); at++;                              /* a hand is about 25 ms late, and 45 ms more or less */
    for (k = (int)m - 1; k <= (int)m + 2; k++) if (k > h->at && k >= 0) { float x = (m - (float)k) / w; x = .5f * x * x + odds[strong(k)]; if (x < best) { best = x; at = k; } }
  }
  if (at >= 0) for (k = at < (int)a ? at : (int)a; k <= takeS; k++) grid[l][k & 127] = k < at ? h->from : h->now;
  h->at = at < 0 ? (int)(b + .5f) : at; h->old = h->from; h->from = h->now; h->end = b;
}
static int near_len(float d) {               /* a beat, a half bar, or 1 to 8 bars */
  int len = 4; for (int k = 8; k <= 128; k += k < 16 ? 8 : 16) if (absf(d - (float)k) < absf(d - (float)len)) len = k;
  return len;
}
static int first_bar(int s0) {               /* the first loop of a song: Play starts at its beginning */
  for (int k = 0; k < CH; k++) for (int l = 0; l < NL; l++) if (mv.len[k][l]) return 0;
  int b = (s0 + 4) & ~15; loopBase += (uint32_t)b; return b;
}
static uint16_t  takeE[NEV]; static int takeN, takeMax, takeFull;
static void take_add(int p, int l, int v) { if (takeN < takeMax) takeE[takeN++] = (uint16_t)(p << 9 | l << 7 | v); else takeFull = 1; }
static int bend(const uint8_t *w, int len, int i, float tol) {   /* the tone: how far does a straight line from step i stay near the performance? */
  float lo = -1e9f, hi = 1e9f; int j = i + 1;
  for (int k = j; k <= len; k++) {
    float x = 1.f / (float)(k - i), y = (float)w[k % len] - (float)w[i]; if (y * x < lo || y * x > hi) break;
    j = k; if ((y - tol) * x > lo) lo = (y - tol) * x; if ((y + tol) * x < hi) hi = (y + tol) * x;
  }
  return j;
}
static void take_end(void) {
  static uint8_t w[NL][128]; static uint16_t rest[NEV];
  const int c = take; float d = heard_t() - takeU; int s0 = 0, len = 4, m = 0, diff[NL], any = 0, bar0 = 0;
  if (c < 0) return;
  for (int l = 0; l < L_TONE; l++) if (hand[l].busy && !keyRec) settle(l);
  const int keys = keyRec; int ty = -1; take = -1; uKey = -1; keyRec = 0; if (!touched) return;
  len = near_len(d);
  for (int k = (int)(takeT + .2f), best = -1, end = (int)(takeT + (len < 16 ? .14f * (float)len : 2.2f)); k <= end || best < 0; k++) if (strong(k) > best) { best = strong(k); s0 = k; }   /* the first step: near the push, and mostly a beat */
  bar0 = first_bar(s0);
  for (int l = 0; l < NL; l++) {
    for (int i = 0; i < len; i++) { int s = s0 + i; w[l][(s - bar0 + len) % len] = s <= takeS ? grid[l][s & 127] : (uint8_t)lane_get(c, l); }
    diff[l] = 0; if (touched >> l & 1) for (int i = 1; i < len; i++) diff[l] |= w[l][i] != w[l][0];
  }
  if (keys) {                                /* the notes come from keys: each push is a note, also if it is the same note again, and the rhythm is FREE */
    const int first = (int)takeT; int notes = 0, one = 1;
    for (int i = 0; i < len; i++) { const int s = s0 + i, p = (s - bar0 + len) % len, in = s >= first && s - first < 128; w[L_PITCH][p] = in ? grid[L_PITCH][s & 127] : NOKEY; w[L_TYPE][p] = in ? grid[L_TYPE][s & 127] : NOKEY; w[L_RHY][p] = FREE; }
    for (int s = first; s < s0; s++) { const int p = ((s - bar0) % len + len) % len; if (grid[L_PITCH][s & 127] < REST && w[L_PITCH][p] == NOKEY) { w[L_PITCH][p] = grid[L_PITCH][s & 127]; w[L_TYPE][p] = grid[L_TYPE][s & 127]; } }   /* notes before the first beat lead to it, so they are at the end of the loop */
    for (int p = 0; p < len; p++) if (w[L_PITCH][p] < REST) { notes++; if (ty >= 0 && w[L_TYPE][p] != ty) one = 0; ty = w[L_TYPE][p]; }
    if (!notes) touched &= ~7;               /* no key was in time for this loop: the old notes stay */
    else { diff[L_PITCH] = 1; diff[L_TYPE] = !one; diff[L_RHY] = 0; w[L_TYPE][0] = one ? (uint8_t)ty : w[L_TYPE][0]; }
    if (!touched) { if (!(keyDn[c] | keyUp[c])) outs &= (uint8_t)~(1 << c); else keySoon |= (uint8_t)(1 << c); return; }
  }
  uint16_t *mine = loop_of(c); const int was = mv.n[c], from = (int)(mine - mv.e);
  takeMax = NEV; for (int k = 0; k < CH; k++) if (k != c) takeMax -= mv.n[k];
  takeFull = 1;
  for (float tol = 2.f; takeFull && tol < 20.f; tol *= 2.f) {                  /* too many changes: follow the tone less exactly */
    int o = 0, turnAt = 0, t = ty; takeN = takeFull = 0;
    for (int p = 0; p < 128; p++) {
      for (; o < was && mine[o] >> 9 <= p; o++) if (!(touched >> (mine[o] >> 7 & 3) & 1)) take_add(p, mine[o] >> 7 & 3, mine[o] & 127);
      if (p >= len) continue;
      if (keys && touched & 1) { if (w[L_PITCH][p] != NOKEY) take_add(p, L_PITCH, w[L_PITCH][p]); if (w[L_PITCH][p] < REST) { if (diff[L_TYPE] && w[L_TYPE][p] != t) take_add(p, L_TYPE, w[L_TYPE][p]); t = w[L_TYPE][p]; } }   /* t: the chord type of the note before, and at the start that of the last note */
      else for (int l = 0; l < L_TONE; l++) if (diff[l] && w[l][p] != w[l][(p + len - 1) % len]) take_add(p, l, w[l][p]);
      if (diff[L_TONE] && p == turnAt) { take_add(p, L_TONE, w[L_TONE][p]); turnAt = bend(w[L_TONE], len, p, tol); }
    }
  }
  for (int i = from + was; i < NEV; i++) rest[m++] = mv.e[i];
  mv.n[c] = (int16_t)takeN;
  for (int i = 0; i < NEV - from; i++) mine[i] = i < takeN ? takeE[i] : i - takeN < m ? rest[i - takeN] : 0;
  for (int l = 0; l < NL; l++) if (touched >> l & 1) { mv.len[c][l] = (int16_t)(diff[l] ? len : 0); any |= diff[l]; if (!diff[l]) lane_put(c, l, w[l][0]); }   /* only one value: a normal change */
  if (keys && touched & 1) { freeC[c] = 1; if (P[c][P_MODE] != M_CHORD) { P[c][P_MODE] = M_CHORD; build(c); } if (!(keyDn[c] | keyUp[c])) outs &= (uint8_t)~(1 << c); else keySoon |= (uint8_t)(1 << c); }   /* the loop plays from here. If a key is still down, it waits until that key is up */
  touched = 0; moved++; moves_fix(&mv); loopNew = 1; loops_now();
  if (keys && playing && !silent(c) && hitAt[c] != stepAbs && note_here(c, 0) == 1) { trig(c, accent(step), gate_for(c, step)); hitAt[c] = stepAbs; }   /* the take ended a moment after a note of the loop: that note still plays */
  if (any) { event(takeFull ? E_FULL : E_LOOP, c); sweep(1); }
}
static void latch_off(void);
static void take_tick(void) {                /* in each block, while the clock runs */
  if (take < 0) return;
  float t = heard_t(); if (t < takeT) t = takeT;
  if (t - takeT >= 128.f) { latch_off(); takeOver = 1; return; }   /* 8 bars are the limit: from here the loop plays, also while the button is still down */
  int s = (int)t;
  while (takeS < s) { takeS++; takeHalf = 0; for (int l = keyRec ? L_RHY : 0; l < NL; l++) grid[l][takeS & 127] = (uint8_t)lane_get(take, l); }
  for (int l = 0; l < L_TONE && !keyRec; l++) {
    uint8_t v = (uint8_t)lane_get(take, l);
    if (!(touched >> l & 1)) hand[l].from = hand[l].now = v;
    else if (v != hand[l].now) { if (!hand[l].busy) { hand[l].busy = 1; hand[l].a = t; } hand[l].now = v; hand[l].b = t; }
    else if (hand[l].busy && t - hand[l].b >= steps(.11f)) settle(l);
  }
  if (!takeHalf && t - (float)s >= .5f) { takeHalf = 1; for (int l = keyRec ? L_RHY : 0; l < NL; l++) grid[l][s & 127] = (uint8_t)lane_get(take, l); }
}

/* ---------- keys in a take: a person plays a MIDI keyboard, and the notes become the loop ----------
   Keys that go down at nearly the same time are one chord: the loop gets the nearest chord type, and its root. A key alone is one note.
   Each push is a new note at the nearest step, and the note ends at the step where all keys are up. So the rhythm of this loop is FREE, as in a song from a recording */
static int chord_of(const uint8_t *n, int k, int *root) {   /* the chord type that is nearest to these keys; root: the MIDI note of its lowest note */
  int low = 127, pcs = 0, best = -999, type = 0, at = 0;
  for (int i = 0; i < k; i++) { if (n[i] < low) low = n[i]; pcs |= 1 << n[i] % 12; }
  for (int r = 0; r < 12; r++) if (pcs >> r & 1) {
    const int rel = (pcs >> r | pcs << (12 - r)) & 0xFFF;                      /* the keys, counted from this one */
    for (int t = 0; t < ST12; t++) {
      int m = 0, s = r == low % 12; for (int j = 0; j < CHN[t]; j++) m |= 1 << CHT[t][j] % 12;
      for (int b = 0; b < 12; b++) s += rel >> b & 1 ? (m >> b & 1 ? 6 : -6) : (m >> b & 1 ? -2 : 0);   /* a note of the chord that is not there costs less than a key that is not in the chord */
      if (s > best) { best = s; type = t; at = r; }
    }
  }
  *root = low - (low % 12 - at + 12) % 12; return type;
}
static void take_key(int c, int n) {         /* a key goes down for the channel of the take */
  if (latch == 1) { latch = 2; take_start(c); }
  if (!keyRec) {                             /* the first key: from here, the notes of the loop come from the keys */
    change(0); for (int l = 0; l < L_TONE; l++) lane_mine(c, l);
    for (int i = 0; i < 128; i++) grid[L_PITCH][i] = grid[L_TYPE][i] = NOKEY;
    keyRec = 1; synth_now(c);
  }
  const float t = heard_t(); const int first = (int)takeT; int q = (int)(t + 1.5f) - 1; if (q < first) q = first;
  if (grpN && !grpShut && now - grpT < blocks(.06f)) { if (grpN < NV) grpNote[grpN++] = (uint8_t)n; }   /* one more key of the same chord */
  else {
    if (grid[L_PITCH][q & 127] < REST && (float)q <= t && grid[L_PITCH][(q + 1) & 127] >= REST) q++;   /* two notes in one step: the second one gets the next step, if that is free */
    grpN = 1; grpShut = 0; grpNote[0] = (uint8_t)n; grpT = now; grpAt = q;
  }
  if (grpAt - first > 127) return;           /* after 8 bars */
  int root, type = chord_of(grpNote, grpN, &root), v = root - 24 - G[G_KEY]; while (v < 0) v += 12; while (v > 71) v -= 12;
  grid[L_PITCH][grpAt & 127] = (uint8_t)v; grid[L_TYPE][grpAt & 127] = (uint8_t)type;
}
static void take_keys_up(int c) {            /* a key came up. If all keys are up now, the note ends at the nearest step, but not before the step after its start */
  if (c == take) grpShut = 1;
  if (keyDn[c] | keyUp[c]) return;
  if (keySoon >> c & 1) { keySoon &= (uint8_t)~(1 << c); outs &= (uint8_t)~(1 << c); }   /* the new loop of this sound plays now */
  if (c != take || !keyRec || grpAt < 0) return;
  int q = (int)(heard_t() + 1.5f) - 1; if (q <= grpAt) q = grpAt + 1;
  if (q - (int)takeT < 128 && grid[L_PITCH][q & 127] == NOKEY) grid[L_PITCH][q & 127] = REST;
}

/* ---------- tap a rhythm: the nearest step gets a hit, and the steps since the last tap become empty. So a new try replaces the old one ---------- */
static uint32_t tap_step(void) {             /* the step that is nearest to the sound that the person hears now */
  float at = (float)stepPh * (1.f / 4294967296.f) - steps(tapLate), sw = (float)G[G_SWING] * .0005f, best = 99.f; int j = 0;
  for (int i = -8; i < 2; i++) { float d = absf(at - (float)i - (((step + i) & 1) ? sw : 0.f)); if (d < best) { best = d; j = i; } }
  return stepAbs + (uint32_t)j;
}
static void pad(int c) {
  uint32_t n = tap_step(), gap = n - tapAt[c]; int s = (int)(n & 15);
  sel = c;
  if (recNew >> c & 1) {                     /* the first tap starts a new rhythm, and turns the channel on */
    recNew &= ~(1 << c); uKey = -1; change(0); if (loop_has(c, L_RHY)) lane_off(c, L_RHY); own[c] = 0; freeC[c] = 0; P[c][P_RHYTHM] = OWN; P[c][P_MUTE] = real_has(c) ? 2 : 0; gap = 99;
  }
  if (!gap) return;                          /* two taps on one step */
  if (gap < 16) for (uint32_t i = tapAt[c] + 1; i != n; i++) own[c] &= (uint16_t)~(1u << (i & 15));
  own[c] |= (uint16_t)(1u << s); tapAt[c] = n;
  if (hitAt[c] == n) return;                 /* the rhythm has just played this step */
  hs = s; trig(c, accent(s), gate_for(c, s)); hs = -1; hitAt[c] = n;
}

/* ---------- drum with four fingers: the track buttons are kick, snare, hat and clap of one channel ----------
   First pass: Play closes the loop, and it gets the nearest length, one beat to 8 bars. Then the beat repeats, and each tap adds a hit to it.
   Each quarter note has a grid: 16ths, or 32nds or triplets if the taps are faster than 16ths. A person does not choose it: the taps show it. */
#define NTAP 256
typedef struct { float t; int at; uint8_t d, add; } Tap;   /* when the person heard himself, in steps after loopBase; its place, step * 4 + part; the drum; 1 = the beat did not have this hit before */
static Tap      tap[NTAP];                   /* the first pass; later: the present quarter note */
static int      nTap, tapBeat, gridNow, gridWas;
static uint32_t drumShow, drumT[NV];         /* until then the lights show which channel it is; the last tap of each drum */
static float    drumU, lag, lagN;            /* the time of the first tap; this person is so many seconds late, mean of the taps */
static float place_t(int p) {                /* when is a place? */
  const float sw = (float)G[G_SWING] * .0005f; const int s = p >> 2, k = p & 3;
  return (float)s + (k == 0 ? (s & 1 ? sw : 0.f) : k == 2 ? .5f + .5f * sw : k == 1 ? .3333333f : .6666667f);
}
enum { G16, G32, G8T, G16T, NGRID };
static const int8_t PLACES[NGRID][10] = { { 0, 4, 8, 12, 16, -1 }, { 0, 2, 4, 6, 8, 10, 12, 14, 16, -1 }, { 0, 5, 11, 16, -1 }, { 0, 3, 5, 8, 11, 13, 16, -1 } };   /* 16 = the next quarter note */
static const float  TOGRID[NGRID] = { 0.f, 4.6f, 2.8f, 4.7f }, INGRID[NGRID] = { 0.f, .8f, 0.f, .5f };   /* the costs of a finer grid: at its start, and for each quarter note. From a search with many simulated beats; test/beats.py has some of them */
static float late(void) { float x = steps(lag); return clampf(x, -.35f, .35f); }
static int beat_of(float t) { float x = (t - late() + .35f) * .25f; int b = (int)x; return x < (float)b ? b - 1 : b; }
static void grid_costs(int a, int z, int b, float *cost, int8_t (*at)[NTAP]) {   /* the taps a to z - 1 are in the quarter note b: how well does each grid fit? */
  static const float per[NGRID] = { 1.f, 2.f, .75f, 1.5f }; static const int8_t top[NGRID] = { 4, 8, 3, 6 };
  const float off = late() + (float)(4 * b); float when[17], w = steps(.024f), uw; int fast = 0, three = 0, near = G[G_SWING] > 0; if (w < .07f) w = .07f;
  for (int p = 0; p < 17; p++) when[p] = place_t(p);
  for (int i = a + 1; i < z; i++) { float d = tap[i].t - tap[i - 1].t; fast |= d > .27f && d < .66f; three |= d > 1.08f && d < 1.6f; }   /* one tap alone stays on a 16th */
  uw = 1.f / w;
  for (int g = 0; g < NGRID; g++) {
    uint32_t seen[NV] = { 0, 0, 0, 0 }; float sum = 0; const int wide = near && g < G8T;
    for (int i = a; i < z; i++) {
      float u = tap[i].t - off, best = 99.f; int k = (int)(u * per[g] + 1.5f) - 1, at_ = 0;
      for (int q = clampi(k - wide, 0, top[g]), e = clampi(k + wide, 0, top[g]); q <= e; q++) { int p = PLACES[g][q]; float d = absf(u - when[p]); if (d < best) { best = d; at_ = p; } }
      best *= uw; best = .5f * best * best; sum += best < 8.f ? best : 8.f;
      if (seen[tap[i].d] >> at_ & 1) sum += 14.f;                            /* two taps would become one */
      seen[tap[i].d] |= 1u << at_; at[g][i] = (int8_t)at_;
    }
    cost[g] = sum + INGRID[g] + ((g == G32 || g == G16T) && !fast ? 6.f : 0.f) + (g == G8T && !three ? 6.f : 0.f);
  }
}
static float to_grid(int a, int b) { return a == b ? 0.f : b == G16 ? 1.6f : a == G16 ? TOGRID[b] : 8.f; }
static int8_t gridAt[NGRID][NTAP];
/* The best way through all quarter notes of the first pass. Each one is worked out some time after its last tap, so that Play has little work at the end */
#define NQ 40
static float    gridC[NGRID]; static int gridI, gridN; static uint8_t gridFrom[NQ][NGRID]; static int16_t gridFirst[NQ + 1], gridBeat[NQ];
static void grid_next(void) {
  float x[NGRID], y[NGRID]; const int i = gridI, b = beat_of(tap[i].t); int z = i; while (z < nTap && beat_of(tap[z].t) == b) z++;
  grid_costs(i, z, b, x, gridAt);
  for (int g = 0; g < NGRID; g++) {
    int from = g; float best = gridN ? 1e9f : TOGRID[g]; if (gridN) for (int h = 0; h < NGRID; h++) { float v = gridC[h] + to_grid(h, g); if (v < best) { best = v; from = h; } }
    gridFrom[gridN][g] = (uint8_t)from; y[g] = best + x[g];
  }
  for (int g = 0; g < NGRID; g++) gridC[g] = y[g];
  gridFirst[gridN] = (int16_t)i; gridBeat[gridN++] = (int16_t)b; gridFirst[gridN] = (int16_t)z; gridI = z;
}
static void drum_places(void) {
  while (gridI < nTap && gridN < NQ) grid_next();
  int g = 0; for (int h = 1; h < NGRID; h++) if (gridC[h] < gridC[g]) g = h;
  for (int k = gridN - 1; k >= 0; k--) { for (int i = gridFirst[k]; i < gridFirst[k + 1]; i++) tap[i].at = gridBeat[k] * 16 + gridAt[g][i]; g = gridFrom[k][g]; }
}
static int hits_put(int c, int p, int part, int m) {   /* the drums at one moment of the loop; 0 = none. It gives 0 if the song is full */
  tapeOff |= (uint16_t)(1 << (c * NL + L_RHY)); int i = (int)(loop_of(c) - mv.e), end = i + mv.n[c], t = 0; const uint16_t x = (uint16_t)(p << 9 | L_RHY << 7 | BEAT | part << 4 | m);
  for (int k = 0; k < CH; k++) t += mv.n[k];
  while (i < end && mv.e[i] >> 9 < p) i++;
  for (; i < end && mv.e[i] >> 9 == p; i++) if ((mv.e[i] >> 7 & 3) == L_RHY) {
    int k = mv.e[i] >> 4 & 3; if (k > part) break;
    if (k == part) { if (m) mv.e[i] = x; else { for (; i < t - 1; i++) mv.e[i] = mv.e[i + 1]; mv.e[t - 1] = 0; mv.n[c]--; } moved++; return 1; }
  }
  if (!m) return 1;
  if (t >= NEV) return 0;
  for (int j = t; j > i; j--) mv.e[j] = mv.e[j - 1];
  mv.e[i] = x; mv.n[c]++; moved++; return 1;
}
static void drum_clear(void) { drumGo = 0; nTap = gridI = gridN = 0; gridNow = gridWas = G16; for (int i = 0; i < 8; i++) just[i].at = -9999; }
/* a roll: hold a drum, and it repeats. The rocker makes it slower or faster */
static const uint16_t ROLL[4] = { 0x0101, 0x1111, 0x2929, 0x5555 };          /* the places in a quarter note: 8ths, 16ths, triplets, 32nds */
static uint8_t  rolls[128][4]; static int rolled;   /* in the first pass: the hits of all rolls; is there one? */
static int      rollR = 3, rollAt[NV];       /* the speed; the place of the tap that began it */
static void adds(void) { if (uKey != 60 || now - uT > blocks(1.5f)) { uKey = 60; uNew = 1; } uT = now; change(0); }   /* add to a beat: all without a rest of 1.5 s is one change */
static void roll_put(int c, int p, int d) {  /* the loop gets a hit of a roll */
  if (rec == 2) { rolls[p >> 2 & 127][p & 3] |= (uint8_t)(1 << d); rolled = 1; return; }
  if (!beat_own(c)) return;
  adds(); int len = mv.len[c][L_RHY], q = ((p >> 2) % len + len) % len, was = hits_at(c, q, p & 3);
  if (!(was >> d & 1) && !hits_put(c, q, p & 3, was | 1 << d)) event(E_FULL, c);
}
static int roll(int c, int part) {           /* which drums does a roll play at this moment? */
  int at = (int)(stepAbs - loopBase) * 4 + part, m = 0; if (!rollD || rec < 2 || c != drumC || !(ROLL[rollR] >> (at & 15) & 1)) return 0;
  for (int d = 0; d < NV; d++) if (rollD >> d & 1) { roll_put(c, at, d); m |= 1 << d; }
  return m;
}
static void roll_tick(void) {
  for (int d = 0; d < NV; d++) {
    if (rec < 2 || !B[d].down || B[d].used) { rollD &= ~(1 << d); continue; }
    if (rollD >> d & 1 || now - B[d].t < blocks(.28f)) continue;
    rollD |= 1 << d; float t = heard_t() + steps(tapLate);                   /* it begins: the loop also gets the hits since the tap */
    for (int p = rollAt[d] + 1; p < rollAt[d] + 64 && place_t(p) <= t; p++) if (ROLL[rollR] >> (p & 15) & 1) roll_put(drumC, p, d);
  }
}
static void drum_mode(void) {
  int c = sel; if (SOUND(c) != DRUMS) for (int i = CH - 1; i >= 0; i--) if (SOUND(i) == DRUMS) c = i;   /* go on with the drums that are there */
  drumC = sel = c; drum_clear(); drumShow = now + blocks(.7f); for (int d = 0; d < NV; d++) { drumT[d] = now - 9999; padFlash[d] = 0; }
  rec = SOUND(c) == DRUMS ? 3 : 2; for (int d = 0; d < NV; d++) B[d].used = 1; if (rec == 3 && !playing) start();
}
static void just_now(void) { for (int i = 0; i < 8; i++) { int k = nTap - 1 - i; just[i].at = k < 0 ? -9999 : tap[k].at; just[i].d = k < 0 ? 0 : tap[k].d; } }
static void drum_close(void) {               /* the first pass becomes a loop */
  static uint8_t m[128][4]; int c = drumC, len = near_len(heard_t() - drumU), full = 0; drum_places();
  const int b = first_bar(tap[0].at >> 2);
  for (int i = 0; i < 128; i++) m[i][0] = m[i][1] = m[i][2] = m[i][3] = 0;
  for (int i = 0; i < nTap; i++) { tap[i].at -= b * 4; m[((tap[i].at >> 2) % len + len) % len][tap[i].at & 3] |= (uint8_t)(1 << tap[i].d); }
  const int s0 = tap[0].at >> 2; if (rolled) for (int i = 0, q = (s0 % len + len) % len; i < len; i++, q = q + 1 < len ? q + 1 : 0) for (int k = 0; k < 4; k++) m[q][k] |= rolls[(s0 + b + i) & 127][k];   /* a roll ends with the loop */
  tapeOff |= (uint16_t)(1 << (c * NL + L_RHY)); mv.len[c][L_RHY] = (int16_t)len; for (int d = 0; d < NV; d++) B[d].used = 1;
  static uint16_t rest[NEV]; uint16_t *mine = loop_of(c); const int was = mv.n[c], from = (int)(mine - mv.e); int o = 0, n = 0;
  takeN = takeFull = 0; takeMax = NEV; for (int k = 0; k < CH; k++) if (k != c) takeMax -= mv.n[k];
  for (int p = 0; p < 128; p++) {
    for (; o < was && mine[o] >> 9 <= p; o++) take_add(p, mine[o] >> 7 & 3, mine[o] & 127);                             /* the other lanes of this channel */
    if (p < len) for (int k = 0; k < 4; k++) if (m[p][k]) take_add(p, L_RHY, BEAT | k << 4 | m[p][k]);
  }
  for (int i = from + was; i < NEV; i++) rest[n++] = mv.e[i];
  for (int i = 0; i < NEV - from; i++) mine[i] = i < takeN ? takeE[i] : i - takeN < n ? rest[i - takeN] : 0;
  mv.n[c] = (int16_t)takeN; full = takeFull; moved++;
  just_now(); drumGo = nTap = 0; gridWas = G16; rec = 3; uKey = -1; event(full ? E_FULL : E_LOOP, c); sweep(1);
}
static void drum_again(void) { rec = 2; drum_clear(); sweep(-1); }   /* a new first pass; the old beat stays until its first tap */
static void learn_by(float d) {              /* one more tap was d steps late */
  if (lagN < 24.f) lagN += 1.f;
  lag = clampf(lag + d * 15.f / (float)G[G_BPM] / (lagN + 3.f), -.1f, .1f);
}
static void learn_late(float t) {            /* are the taps of this person always a little late or early? Then that is not the rhythm */
  float x = t - steps(lag), best = 9.f; int s = (int)(x + 1.f) - 1; for (int k = s - 1; k < s + 3; k++) { float d = x - place_t(4 * k); if (absf(d) < absf(best)) best = d; }
  if (absf(best) <= .3f) learn_by(best);
}
static void drum_tap(int d) {
  int c = drumC, fresh = 0, silent; int32_t *p = P[c]; drumShow = now;
  if (now - drumT[d] < blocks(.028f)) return;                                /* a button that bounces */
  drumT[d] = now;
  if (rec == 2 && !drumGo) {                 /* the first tap: this channel becomes the drums, and the sound starts if it has to */
    uKey = -1; change(0);
    if ((p[P_SOUND] & 15) != DRUMS) { for (int l = 0; l < NL; l++) if (mv.len[c][l]) lane_off(c, l); p[P_SOUND] = DRUMS; p[P_MODE] = M_CHORD; p[P_CHORD] = 7; p[P_TONE] = 500; own[c] = 0; hist_off(c); }
    if (mv.len[c][L_RHY]) lane_off(c, L_RHY);
    p[P_RHYTHM] = OWN; if (!playing) { start(); fresh = 1; }
  }
  silent = p[P_MUTE]; p[P_MUTE] = 0;
  const float t = fresh ? 0.f : heard_t(); if (!fresh) learn_late(t);
  if (rec == 2) {
    if (!drumGo) { drum_clear(); drumGo = 1; drumU = t; rolled = 0; for (int i = 0; i < 128; i++) rolls[i][0] = rolls[i][1] = rolls[i][2] = rolls[i][3] = 0; }
    if (nTap < NTAP) { tap[nTap].t = t; tap[nTap].d = (uint8_t)d; nTap++; }
    const uint32_t n = fresh ? stepAbs : tap_step(); rollAt[d] = (int)(n - loopBase) * 4; hs = (int)(n & 15); drum_hit(c, 1 << d, accent(hs), 0); hs = -1; return;
  }
  adds();
  if (p[P_RHYTHM] != OWN || !beat_own(c)) {  /* a ready beat becomes the beat of the person */
    int m[16]; for (int i = 0; i < 16; i++) m[i] = beat(c, i, 0);
    if (mv.len[c][L_RHY]) lane_off(c, L_RHY);
    mv.len[c][L_RHY] = 16; p[P_RHYTHM] = OWN; for (int i = 0; i < 16; i++) if (m[i]) hits_put(c, i, 0, m[i]);
  }
  const int len = mv.len[c][L_RHY], b = beat_of(t); int g = 0, full = 0; float cost[NGRID];
  #define SPOT(i) ((tap[i].at >> 2) % len + len) % len, tap[i].at & 3
  if (b != tapBeat || nTap > 15) { gridWas = b == tapBeat + 1 ? gridNow : G16; nTap = 0; tapBeat = b; gridNow = G16; }
  tap[nTap].t = t; tap[nTap].d = (uint8_t)d; tap[nTap].add = 0; nTap++; grid_costs(0, nTap, b, cost, gridAt);
  for (int h = 1; h < NGRID; h++) if (cost[h] + to_grid(gridWas, h) < cost[g] + to_grid(gridWas, g)) g = h;
  int i0 = g == gridNow ? nTap - 1 : 0; gridNow = g;
  if (!i0) for (int i = 0; i < nTap; i++) if (tap[i].add) hits_put(c, SPOT(i), hits_at(c, SPOT(i)) & ~(1 << tap[i].d));      /* another grid: this quarter note again */
  for (int i = i0; i < nTap; i++) {
    tap[i].at = b * 16 + gridAt[g][i]; int was = hits_at(c, SPOT(i)); tap[i].add = !(was >> tap[i].d & 1);
    if (tap[i].add && !hits_put(c, SPOT(i), was | 1 << tap[i].d)) full = 1;
  }
  #undef SPOT
  just_now(); const Tap *q = &tap[nTap - 1]; rollAt[d] = q->at; if (full) event(E_FULL, c);
  if (q->add || silent || place_t(q->at) > heard_t() + steps(tapLate)) { hs = q->at >> 2 & 15; drum_hit(c, 1 << d, accent(hs), q->at & 3); hs = -1; }   /* not if the beat has just played this hit */
}
static void drum_tick(void) {
  if (rec < 2) { rollD = 0; return; }
  roll_tick(); if (rec > 2 || !drumGo) return;
  const float t = heard_t(); if (t - drumU >= 128.f) drum_close();           /* 8 bars are the limit */
  else if (gridI < nTap && gridN < NQ - 6 && t > (float)(4 * beat_of(tap[gridI].t) + 20)) grid_next();
}

/* ---------- record the faders without a button: the selected channel stays held until Play or a track button ---------- */
static void latch_on(void) { if (!playing) start(); heldT = sel; latch = 1; takeOver = 0; layer_change(); }
static void latch_off(void) { take_end(); if (latch) { heldT = -1; latch = 0; layer_change(); } }
static void lane_edit(int c, int l) {        /* the person changes this lane: keep a copy for undo, and record it if that is on */
  if (latch == 1) { latch = 2; take_start(c); }
  change(0); lane_mine(c, l);
}

static int      rockId = -1;                 /* the last rocker push with nothing held, for the double push */
static uint32_t rockT;
static void shuffle(int d) {                 /* each channel that plays an arpeggio gets a different type and goes the way of the push */
  int any = 0; for (int c = 0; c < CH; c++) any |= P[c][P_MODE] != M_CHORD && SOUND(c) != DRUMS;
  if (!any) return;
  change(0); rng ^= now * 2654435761u; if (!rng) rng = 1;
  for (int c = 0; c < CH; c++) {
    int32_t *p = P[c]; if (p[P_MODE] == M_CHORD || (p[P_SOUND] & 15) == DRUMS) continue;
    int old = p[P_MODE] == M_ARP ? p[P_SHAPE] : 5 + p[P_RTYPE], t; do t = rndn(8); while (t == old);
    if (t < 5) { p[P_MODE] = M_ARP; p[P_SHAPE] = t; } else { p[P_MODE] = M_RANDOM; p[P_RTYPE] = t - 5; reseed(c); }
    p[P_DIR] = d; build(c); arp_reset(c);
  }
  sweep(d);
}
/* ---------- band mode: one person leads four players ----------
   A fader says how much its player plays: 0 is silent, and up is louder, brighter and with more notes. A track button gives its player a new part. The rocker takes the next style.
   Function: you play. The four buttons are then the instrument of the player that you touched last: four drums, notes or chords. What you tap repeats: a beat after one bar or two, all others after one bar, two or four. Function again: the band is back.
   So there are only two states, the band and you. Function held: the rocker is the speed, and a track button takes the instrument of this player.
   Each style has its own chords, beats and sounds (styles.py), and its notes fit its chords. The song of the normal mode waits in "away", and the list for undo does not change. */
enum { E_DR, E_BA, E_HA, E_ME };             /* drums, bass, chords (harmony), melody */
#include "styles.h"
static uint8_t  style, pick[NST][CH];        /* the style; the last part of each player in each style */
static int      speed;                       /* the speed that the person has set, 0 = the speed of the style */
static uint8_t  part[CH], pre[CH], zone[CH]; /* the part of each player, NI = tapped by the person; the last ready part; how much he plays */
static uint64_t tapOn[CH][NV], tapFar[CH][NV], tapUp[CH][NV];                 /* what the person has tapped, for each player and button, one bit for each step: a hit; it was not exactly on this 16th; the next step is nearer than the one before */
static uint8_t  straight[CH][NV];            /* nearly all hits of this drum, or of this tune, are eighths. Then the others are mistakes, and they go to the next eighth */
static int      tuneLen[CH] = { 32, 16, 16, 16 }, tuneGap[CH];                /* a tune repeats after this number of steps, from its first note; the time between its last two notes. The drums repeat after 32 steps */
static int      laneAt[CH][NV], laneNew[CH][NV], laneSkip[CH][NV];            /* for each drum, or for the tune in place 0: the step of the last tap, and of the first tap of this performance. For each button: do not play this step, the person has just done it */
static float    easyT[CH], wobble = .08f;    /* the last tap, not yet moved to a step; how exact this person taps: the mean square of the error, in steps */
static uint32_t awake[CH], styleTill, meTill;   /* a player with his fader down plays until this step, because somebody has pushed his button; the lights show the style, or whose instrument you have, until then */
static int      easyLast, chordNow;          /* the player that the person touched last while the band played; which of the four chords of the person plays now */
static float    easyAt[CH];                  /* where the faders were */
static int easy_plays(int c) { return c == E_DR || part[c] == NI; }
static int easy_zone(int c, float e, int n) {   /* 0 to n - 1, with a small dead band */
  static const float four[3] = { .30f, .55f, .80f }, five[4] = { .22f, .42f, .62f, .84f }; const float *t = n == 5 ? five : four; int z = zone[c];
  while (z < n - 1 && e > t[z] + .012f) z++;
  while (z > 0 && e < t[z - 1] - .012f) z--;
  return z;
}
static void easy_chord(int c) {              /* this player goes to the chord of this bar, or to the chord that the person plays. The rhythm says when he plays it */
  const uint8_t wait = C[c].pend; const Style *t = &STYLE[style]; const Player *q = &EPL[style][c - 1][pre[c]];
  const int b = ((int)(stepAbs - loopBase) >> 4) & 3, h = pre[E_HA], lead = part[E_HA] == NI, root = lead ? t->proot[chordNow] : t->root[h][b];
  if (part[c] == NI && c != E_HA) lane_put(c, L_PITCH, c == E_BA ? t->tonic + 12 * q->up : t->tonic + t->up);
  else {
    lane_put(c, L_PITCH, t->tonic + 12 * (c - 1 + q->up) + (q->stay ? 0 : root));
    lane_put(c, L_TYPE, q->type < 99 ? q->type : c == E_HA ? lead ? t->pchord[h][chordNow] : t->chord[h][b] : lead ? t->pline[h][chordNow] : t->line[h][b]);
  }
  C[c].pend = wait;
}
static void easy_set(int c) {                /* the settings of a player: from his part and his fader */
  int32_t *p = P[c]; float e = fpos[c]; int off = e < .04f; if (off && awake[c]) { e = .5f; off = 0; }
  if (off != (p[P_MUTE] != 0)) { p[P_MUTE] = off; if (off) release(c); else if (c) C[c].pend = 1; }
  if (off) return;
  p[P_RHYTHM] = OWN;
  if (c == E_DR) {
    const Beat *d = &EDR[style][pre[c]]; zone[c] = (uint8_t)easy_zone(c, e, 5); p[P_SOUND] = DRUMS; p[P_MODE] = M_CHORD; p[P_CHORD] = 3 * d->kit + 1; p[P_ROOT] = STYLE[style].tonic % 12;
    p[P_TONE] = 10 * d->tone + (int)(100.f * e); p[P_VOL] = (int)((float)d->vol * (7.f + 3.f * e)); own[c] = 1; dirtG[c] = .25f * (float)d->dirt; crush[c] = d->crush; return;
  }
  const Player *q = &EPL[style][c - 1][pre[c]]; zone[c] = (uint8_t)easy_zone(c, e, 4);
  p[P_TONE] = 10 * q->lo + (int)((float)(10 * (q->hi - q->lo)) * e); p[P_VOL] = (int)((float)q->vol * (5.6f + 4.4f * e)); own[c] = q->r[zone[c]]; easyLen[c] = q->len; dirtG[c] = .25f * (float)q->dirt; crush[c] = q->crush;
  const int shape = q->mode == M_RANDOM ? 0 : q->shape, kind = q->mode == M_RANDOM ? q->shape : 0, id = style << 4 | pre[c]; static int was[CH];
  if (p[P_SOUND] != q->snd || p[P_MODE] != q->mode || was[c] != id) {
    was[c] = id; p[P_SOUND] = q->snd; p[P_MODE] = q->mode; p[P_SHAPE] = shape; p[P_RTYPE] = kind; p[P_DIR] = 1; topN[c] = q->mode == M_RANDOM && kind != 1 ? q->rlen : 0; build(c);
    if (q->mode == M_RANDOM && kind == 1) { C[c].olen = q->rlen; for (int i = 0; i < q->rlen; i++) C[c].order[i] = (uint8_t)(q->riff >> 3 * i & 7); }
    arp_reset(c);
  }
}
static int tap_place(int c, int n) { if (c == E_DR) return n & 31; const int a = laneNew[c][0] & ~1; return (a + ((n - a) & (tuneLen[c] - 1))) & 63; }   /* where step n is in the memory */
static int easy_kept(int c, int n) {         /* what the person has tapped for this player, at step n */
  int m = 0; const int p = tap_place(c, n), q = tap_place(c, n - 1), r = tap_place(c, n + 1);
  for (int d = 0; d < NV; d++) {
    const uint64_t on = tapOn[c][d], far = straight[c][d] ? on & tapFar[c][d] : 0, up = tapUp[c][d];
    m |= (int)(((on & ~far) >> p | (n & 1 ? 0 : (far & up) >> q | (far & ~up) >> r)) & 1) << d;
  }
  return m;
}
static int easy_own(int c, int n) { return c != E_DR && laneAt[c][0] - laneNew[c][0] > 63 && n - laneAt[c][0] <= tuneGap[c] + 1 ? 0 : easy_kept(c, n); }   /* the same, but when four bars are full and he still plays, the old notes wait: the new ones take their place */
static int top_bit(int m) { int i = 0; while (m >>= 1) i++; return i; }
static void easy_step(void) {                /* before each step. A riff begins again after two bars */
  const int n = (int)(stepAbs - loopBase), again = !(n & 31), m = part[E_HA] == NI ? easy_own(E_HA, n) : 0;
  if (m) chordNow = top_bit(m);              /* first the chord, because the bass and the melody follow it */
  for (int c = 0; c < CH; c++) { if (awake[c] && (int32_t)(stepAbs - awake[c]) >= 0) { awake[c] = 0; easy_set(c); } if (c) { easy_chord(c); if (again && P[c][P_MODE] != M_CHORD) arp_reset(c); } }
}
static int easy_beat(int s, int *soft) {     /* the drums of a ready part at this step, and the soft ones between them */
  const Beat *d = &EDR[style][pre[E_DR]]; const int z = zone[E_DR]; int m = 0; *soft = 0;
  for (int i = 0; i < 8; i++) { const uint32_t h = d->hit[i]; if (h >> 24 && (int)(h >> 20 & 7) <= z && h >> s & 1) *(h >> 18 & 1 ? soft : &m) |= 1 << (h >> 16 & 3); }
  if (d->fill && z > 2 && ((stepAbs - loopBase) >> 4 & 3) == 3 && s > 11) { m = (m & ~3) | (d->fill >> (s - 11) & 1) | (d->fill >> (s - 7) & 1) << D_SNARE; *soft &= ~3; }   /* each fourth bar ends in another way */
  *soft &= ~m; return m;
}
static int easy_part(int s, int k) { return k == 2 && part[E_DR] < NI && zone[E_DR] > 2 ? (EDR[style][pre[E_DR]].roll >> s & 1) << D_HAT : 0; }
static void easy_notes(int c, int m, float vel) {   /* the notes of the four buttons, or a chord */
  Chan *k = &C[c]; int8_t *h = hist[c][hs >= 0 ? hs : step]; const int n = (int)(stepAbs - loopBase), most = c == E_HA ? 4 : 2, len = easyLen[c] > most ? easyLen[c] : most;
  if (hs < 0) h[0] = h[1] = h[2] = h[3] = -1;
  if (!m) return;
  int d = 1; while (d < len && !easy_kept(c, n + d)) d++;   /* it sounds until the next one, but not longer than in the ready part */
  const uint32_t gate = blocks(15.f / (float)G[G_BPM] * snd_of(c)->gate * (float)d);
  for (int i = 0; i < NV; i++) if (m >> i & 1 && easy == E_YOU && me == c) padFlash[i] = 1.f;
  if (c == E_HA) { chordNow = top_bit(m); easy_chord(c); trig(c, vel, gate); return; }
  const uint8_t *note = STYLE[style].note;
  for (int i = 0; i < NV; i++) if (m >> i & 1) { note_on(c, i, note[i], vel, gate); h[i] = (int8_t)note[i]; k->sideLv = (uint8_t)i; } else if (k->v[i].stage && k->v[i].stage < 3) k->v[i].stage = 3;
  k->feT = 1.f; k->flash = k->sideFlash = 1.f; k->pend = k->chordHit = 0;
}
static void easy_fire(int c, int s) {
  int m, soft = 0, kept = 0; const int n = (int)(stepAbs - loopBase);
  if (part[c] < NI) m = easy_beat(s, &soft);
  else { m = easy_own(c, n); for (int d = 0; d < NV; d++) if (laneSkip[c][d] == n) { kept = 1; m &= ~(1 << d); } }
  if (kept) hs = s;                          /* the person was early: his tap is already on the display */
  if (c != E_DR) easy_notes(c, m, accent(s)); else drum_hit(c, m, accent(s), 0);
  if (soft) { static const float v[NV] = { .55f, .30f, .40f, .42f }; hs = s; drum_hit(c, soft, .5f, 0); for (int d = 0; d < NV; d++) if (soft >> d & 1) C[c].v[d].vel = v[d]; }
  hs = -1; C[c].pend = 0;
}
static void easy_new(int c) {                /* this player gets his next part. What the person has tapped is one of the parts, so it does not get lost */
  int full = 0; for (int d = 0; d < NV; d++) full |= tapOn[c][d] != 0;
  if (part[c] == NI) part[c] = pre[c] = 0; else if (part[c] == NI - 1 && full) part[c] = NI; else part[c] = pre[c] = (uint8_t)((part[c] + 1) % NI);
  pick[style][c] = pre[c]; styleTill = now;
  awake[c] = stepAbs + 32; if (!playing) { start(); awake[c] = stepAbs + 32; }
  easy_set(c); if (c) easy_chord(c); C[c].pend = 1; easyLast = c; bar(part[c], NI + (full != 0));
}
static void easy_rest(void) {                /* the music starts again */
  for (int c = 0; c < CH; c++) { easyT[c] = -9.f; for (int d = 0; d < NV; d++) laneAt[c][d] = laneSkip[c][d] = -999; }
  for (int c = 0; c < CH; c++) if (awake[c]) { awake[c] = 0; easy_set(c); }
}
static void easy_style(int n) {              /* other chords, sounds and speed. What the person has tapped stays */
  const Style *t = &STYLE[n]; style = (uint8_t)n; G[G_BPM] = speed ? speed : t->bpm; G[G_SWING] = t->swing; G[G_ECHO] = t->echo; G[G_SPACE] = t->space; tempo();
  for (int c = 0; c < CH; c++) { pre[c] = pick[n][c]; if (part[c] < NI) part[c] = pre[c]; if (c) release(c); easy_set(c); if (c) { easy_chord(c); C[c].pend = playing && !P[c][P_MUTE]; } }
}
static float even(float t) {                 /* without the swing: the steps are the same length again */
  const float sw = (float)G[G_SWING] * .0005f; const int s = (int)(t + 2048.f) - 2048, a = s & ~1; const float x = t - (float)a; return (float)a + (x < 1.f + sw ? x / (1.f + sw) : 1.f + (x - 1.f - sw) / (1.f - sw));
}
static void easy_pad(int d) {                /* a tap on a drum, a note or a chord: it sounds now, and it repeats */
  const int c = me, w = c != E_DR, k = w ? 0 : d, ring = w ? 63 : 31; int fresh = 0;   /* each drum has its own memory, so a person can add one after the other. A new tune takes the place of the old one */
  if (now - drumT[d] < blocks(.028f)) return;
  drumT[d] = now; easyLast = c; styleTill = meTill = now;
  if (part[c] != NI) { part[c] = NI; for (int i = 0; i < NV; i++) { tapOn[c][i] = 0; laneAt[c][i] = -999; } }
  if (!playing) { start(); fresh = 1; }
  awake[c] = stepAbs + 64; easy_set(c); if (w && c != E_HA) easy_chord(c);
  /* the step. Hands are not exact, and eighths are more usual than 16ths, so a 16th must be close. After a fast tap, all steps are the same */
  const float raw = fresh ? 0.f : heard_t(), t = fresh ? 0.f : even(raw - late()), since = t - easyT[c]; easyT[c] = t;
  int n = (int)(t + .5f); if (n < 0) n = 0;
  if (n & 1 && since > 1.3f && absf(t - (float)n) > clampf(.5f - 2.4f * wobble, .2f, .5f)) n += t > (float)n ? 1 : -1;
  const float off = clampf(t - (float)n, -.8f, .8f); const int up = off > 0, far = n & 1 && since > 1.f && wobble > .045f && absf(off) > .13f, last = laneAt[c][k], gap = n - last, at = (int)(stepAbs - loopBase);
  if (!fresh) { learn_by(clampf(raw - steps(lag) - (float)n - (n & 1 ? (float)G[G_SWING] * .0005f : 0.f), -.8f, .8f)); wobble += .1f * (off * off - wobble); }
  int was[3]; for (int i = 0; i < 3; i++) was[i] = easy_own(c, n - 1 + i);
  if (gap > 18 || (w && gap > 8 && n - laneNew[c][0] - tuneLen[c] > 8)) {    /* after a rest, or after he has heard his tune again: a new performance, for the tune or for this drum */
    laneNew[c][k] = n; for (int i = 0; i < NV; i++) if (w || i == d) tapOn[c][i] = 0;
    if (w) { tuneLen[c] = 16; tuneGap[c] = 4; }
  } else {
    if (w) { while (tuneLen[c] < 64 && n - (laneNew[c][0] & ~1) >= tuneLen[c]) tuneLen[c] *= 2; if (gap > 0) tuneGap[c] = gap < 8 ? gap : 8; }   /* he goes on: the tune gets longer */
    if (w || n - laneNew[c][d] > 15) for (int q = last + 1; q <= n; q++) for (int i = 0; i < NV; i++) if (w || i == d) tapOn[c][i] &= ~(1ull << (q & ring));   /* what he plays takes the place of what was there. For the drums, this begins with the second bar */
  }
  for (int j = 0; j < (w || n - laneNew[c][d] > 15 ? 1 : 2); j++) {          /* one bar of drums is enough: then it repeats each bar */
    const uint64_t b = 1ull << ((n + 16 * j) & ring); tapOn[c][d] |= b; tapFar[c][d] = far ? tapFar[c][d] | b : tapFar[c][d] & ~b; tapUp[c][d] = up ? tapUp[c][d] | b : tapUp[c][d] & ~b;
  }
  int all = 0, odd = 0; for (int i = 0; i < NV; i++) if (w || i == d) { all += __builtin_popcountll(tapOn[c][i]); odd += __builtin_popcountll(tapOn[c][i] & 0xAAAAAAAAAAAAAAAAull); }
  for (int i = 0; i < NV; i++) if (w || i == d) straight[c][i] = 5 * odd <= all;
  laneAt[c][k] = n > last ? n : last;
  const int q = straight[c][d] && far ? up ? n + 1 : n - 1 : n;              /* he meant this step */
  if (was[q - n + 1] >> d & 1 && (q < at || (q == at && fired)) && at - q < 2 && laneSkip[c][d] != q) return;   /* the loop has just played the same */
  if (q > at || (q == at && !fired)) laneSkip[c][d] = q;
  hs = q & 15; if (w) easy_notes(c, 1 << d, accent(hs)); else drum_hit(c, 1 << d, accent(hs), 0); hs = -1;
}
static void easy_you(int c) { me = easyLast = c; easy = E_YOU; styleTill = now; meTill = now + blocks(.6f); for (int i = 0; i < NV; i++) padFlash[i] = 0; }   /* you play this one */
static void easy_button(int id, int dn) {
  const int fn = B[FUNC].down;
  if (id == FUNC) { if (!dn && !B[FUNC].used && now - B[FUNC].t < blocks(.35f)) { if (easy == E_BAND) easy_you(easyLast); else { easy = E_BAND; easyLast = me; styleTill = now; } } return; }   /* a push: you play, or the band is back */
  if (!dn) return;
  if (fn) B[FUNC].used = 1;
  if (id <= T4) { if (fn) easy_you(id); else if (easy == E_BAND) easy_new(id); else easy_pad(id); }
  else if (id == PLAY) { if (!fn) play(); }
  else if (id == VDN || id == VUP) louder(id == VUP ? 1 : -1);
  else if (fn) { G[G_BPM] = speed = clampi(G[G_BPM] + (id == RUP ? 8 : -8), 72, 160); tempo(); bar((speed - 72) / 8, 12); }
  else { speed = 0; easy_style((style + (id == RUP ? 1 : NST - 1)) % NST); styleTill = now + blocks(1.6f); bar(style, NST); }
}
static void quiet(void) {                    /* before another mode: nothing is held, recorded or open */
  stop(); take = verT = -1; if (latch) latch = 0; heldT = -1; func = menu = 0; pickT = -1; nextSong = -1; uKey = -1; tapId = rockId = windId = -1; wind = 0; drum_clear(); layer_change();
  for (int i = 0; i < NB; i++) B[i].used = 1;
}
EXPORT void core_apply(void); EXPORT void core_seed(int c, int v);
EXPORT void core_easy(int on, int parts) {   /* parts: 4 bits for each player, then the style; -1 = as before */
  if (parts >= 0) { speed = 0; style = (uint8_t)((parts >> 16 & 15) % NST); for (int c = 0; c < CH; c++) part[c] = pre[c] = pick[style][c] = (uint8_t)((parts >> 4 * c & 15) % NI); }
  if (!on == !easy) { if (easy && parts >= 0) easy_style(style); return; }
  quiet();
  if (on) {
    keep(&away); int16_t *m = &mv.len[0][0]; for (unsigned k = 0; k < sizeof(Moves) / 2; k++) m[k] = 0;
    G[G_KEY] = G[G_TURN] = 0;
    easy = E_BAND; easyLast = me = E_DR; styleTill = meTill = now; rewind_steps(); duck = 1.f; duckBy = 0;
    for (int c = 0; c < CH; c++) { awake[c] = 0; easyAt[c] = fpos[c]; P[c][P_MUTE] = 0; P[c][P_SOUND] = c ? 0 : DRUMS; P[c][P_MODE] = M_CHORD; P[c][P_CHORD] = -1; hist_off(c); }
    for (int c = 1; c < CH; c++) P[c][P_CHORD] = 0;
    easy_style(style); for (int c = 0; c < CH; c++) C[c].pend = 0;
  } else {
    easy = 0;
    for (int c = 0; c < CH; c++) { for (int i = 0; i < NP; i++) P[c][i] = away.p[c][i]; own[c] = away.own[c]; }
    for (int i = 0; i < NG; i++) if (i != G_MASTER) G[i] = away.g[i];
    const int t = tapeNow, d = dataNow; const uint16_t off = tapeOff; copy_moves(&mv, &away.m); core_apply(); for (int c = 0; c < CH; c++) core_seed(c, away.seed[c]);
    song = away.song; if (d >= 0) data_use(d);
    tapeNow = t; tapeOff = off; if (t >= 0) { tape_load(); loops_now(); }
  }
  moved++; sweep(on ? 1 : -1);
}
#define NKEEP 64                             /* the band mode as numbers of 16 bits: 0 on, style, speed; 1 the parts; 2 the parts in each style; 6 the length and start of each tune; 8 the tapped drums; 16 the tapped tunes, 4 bits for each step */
EXPORT int16_t *core_easy_keep(void) {       /* to save it */
  static int16_t a[NKEEP]; for (int i = 0; i < NKEEP; i++) a[i] = 0;
  a[0] = (int16_t)((easy != 0) | style << 4 | speed << 8);
  for (int c = 0; c < CH; c++) { a[1] |= (int16_t)(part[c] << 4 * c); for (int k = 0; k < NST; k++) a[2 + k] |= (int16_t)(pick[k][c] << 4 * c); }
  for (int s = 0; s < 32; s++) { const int m = easy_kept(E_DR, s); for (int d = 0; d < NV; d++) if (m >> d & 1) a[8 + 2 * d + s / 16] |= (int16_t)(1 << (s & 15)); }
  for (int c = 1; c < CH; c++) {             /* a tune begins at its first note */
    const int from = laneNew[c][0] & 62, len = tuneLen[c]; a[6 + (c - 1) / 2] |= (int16_t)((from | (len == 64) << 7 | (len == 32) << 6) << (c == E_HA ? 8 : 0));
    for (int s = 0; s < len; s++) a[16 * c + s / 4] |= (int16_t)(easy_kept(c, (laneNew[c][0] & ~1) + s) << 4 * (s & 3));
  }
  return a;
}
EXPORT void core_easy_back(const int16_t *a) {   /* and to bring it back */
  int full[CH] = { 0, 0, 0, 0 };
  for (int c = 0; c < CH; c++) for (int d = 0; d < NV; d++) { tapOn[c][d] = 0; straight[c][d] = 0; laneNew[c][d] = 0; laneAt[c][d] = laneSkip[c][d] = -999; }
  for (int s = 0; s < 32; s++) for (int d = 0; d < NV; d++) if ((uint16_t)a[8 + 2 * d + s / 16] >> (s & 15) & 1) { tapOn[E_DR][d] |= 1ull << s; full[E_DR] = 1; }
  for (int c = 1; c < CH; c++) {
    const int v = (uint16_t)a[6 + (c - 1) / 2] >> (c == E_HA ? 8 : 0) & 255, from = v & 62; laneNew[c][0] = from; tuneLen[c] = v >> 7 ? 64 : v >> 6 ? 32 : 16;
    for (int s = 0; s < tuneLen[c]; s++) { const int m = (uint16_t)a[16 * c + s / 4] >> 4 * (s & 3) & 15; for (int d = 0; d < NV; d++) if (m >> d & 1) { tapOn[c][d] |= 1ull << ((from + s) & 63); full[c] = 1; } }
  }
  style = (uint8_t)((a[0] >> 4 & 15) % NST); speed = (uint16_t)a[0] >> 8; if (speed) speed = clampi(speed, 72, 160);
  for (int c = 0; c < CH; c++) {
    for (int k = 0; k < NST; k++) pick[k][c] = (uint8_t)(((uint16_t)a[2 + k] >> 4 * c & 15) % NI);
    pre[c] = pick[style][c]; part[c] = ((uint16_t)a[1] >> 4 * c & 15) == NI && full[c] ? NI : pre[c];
  }
  if (a[0] & 1) { if (easy) easy_style(style); else core_easy(1, -1); } else if (easy) core_easy(0, -1);
}
/* ---------- the simple controls ----------
   Each SP-1 starts with them. Nothing waits for a second push here, so there are no songs on the buttons, no tapped rhythms and drums, no loops, no versions, and no "in turn".
   The rocker plays the next song, and a push on Function gives the song other sounds. When a button is held, all is the same as with all controls. */
static int      goPl = -2;                   /* the song that the rocker wants: its place, -1 = the first song of each SP-1, -2 = none */
static void first_song(void);
static void song_next(int d) {               /* the places with a song, and before them the first song */
  int k = (goPl > -2 ? goPl : song) + 1; do k = (k + d + NPL + 1) % (NPL + 1); while (k && !(used >> (k - 1) & 1));
  goPl = k - 1; if (goPl >= 0 && goPl / NSONG != bank) bank_go(goPl / NSONG);
  sweep(d);
}
static void song_here(void) {                /* it starts from its beginning, as soon as it is in the RAM */
  const int n = goPl % NSONG; if (easy) { goPl = -2; return; }
  if (goPl >= 0 && (goPl / NSONG != bank || BUSY(n))) return;
  if (goPl < 0) first_song(); else if (HAS(n)) go_song(n);
  goPl = -2; for (int c = 0; c < CH; c++) P[c][P_VOL] = (int32_t)((float)P[c][P_VOL] * clampf(2.f * fpos[c], 0, 1));   /* a fader that is down stays down */
  start();
}
static void other_sounds(void) {             /* the same notes, but each channel gets another sound that fits its job. The drums get another kit */
  static const uint8_t FIT[3][6] = { { 0, 1, 4, 6, 7, 0 }, { 2, 4, 5, 6, 2, 5 }, { 1, 2, 3, 4, 6, 7 } };   /* low notes, chords, a melody. A long chord needs a sound that does not fade fast */
  int had = 0, still_ = 0; change(0); rng ^= now * 2654435761u; if (!rng) rng = 1;
  for (int c = 0; c < CH; c++) still_ |= !OFF(c) && !(rnow >> c & 1);
  if (!still_) for (int c = 0; c < CH; c++) synth_now(c);   /* only recordings play: then the synth takes over, because they have no other sounds */
  for (int c = 0; c < CH; c++) {
    int32_t *p = P[c]; const int was = SOUND(c); int s, n = 50;
    if (was == DRUMS) { do s = rndn(NK); while (s == p[P_CHORD] / 3); p[P_SOUND] = DRUMS; p[P_CHORD] = 3 * s + 1; }
    else { const uint8_t *f = FIT[p[P_OCT] < 3 ? 0 : p[P_MODE] == M_CHORD && p[P_CHORD] > 1 ? 1 : 2]; do s = f[rndn(6)]; while ((s == was || had >> s & 1) && --n); p[P_SOUND] = s; had |= 1 << s; }
    edited(c, 1); if (!playing && !OUT(c)) trig(c, .8f, blocks(.5f));
  }
  sweep(1); event(E_PLAIN, 1);
}
static int all_swap(void) {                  /* a song with recordings: all sounds that are on play them, or, when they already do, all play the synth. What is off stays off, but when all are off, they come back. 0 = this song has no recordings */
  int has = 0, on = 0, synth = 1; for (int c = 0; c < CH; c++) if (real_has(c)) { has = 1; if (!OFF(c)) { on = 1; synth &= rnow >> c; } }
  if (!has) return 0;
  synth &= on;
  for (int c = 0; c < CH; c++) if (real_has(c) && !(on && OFF(c))) { P[c][P_MUTE] = synth ? 2 : 0; realOff &= (uint8_t)~(1 << c); }
  if (!synth) real_back();
  sweep(synth ? -1 : 1); event(E_PLAIN, synth ? 3 : 2); return 1;
}
EXPORT void core_plain(int on) {             /* 1 = the simple controls. What is open now closes */
  on = on != 0; if (plain == on) return; plain = on; goPl = -2; if (easy) return;
  if (rec == 2 && drumGo) drum_close();
  rec = 0; latch_off(); take_end(); menu_open(0); nextSong = -1; verT = -1; tapId = rockId = windId = -1; wind = 0; layer_change();
}
EXPORT void core_kind(int k) {               /* the mode of this SP-1: 0 = simple, 1 = full, 2 = band */
  if (k != 2) core_easy(0, -1);
  core_plain(k != 1); if (k == 2) core_easy(1, -1);
}
EXPORT void core_option(int which, int v) {  /* 1 = the loudest volume, 2 = when it turns off */
  v = clampi(v, 0, 2); if (which == 2) offAfter = (uint8_t)v; else if (which == 1) { loudest = (uint8_t)v; core_volume(G[G_MASTER]); }
}
EXPORT int core_off_after(void) { return offAfter; }
EXPORT void core_wish(int n, int kind, int loud, int off) {   /* after core_boot(): the choice from the firmware file. n: 1 to 511, another number for each file; 0 = nobody has chosen anything */
  n &= 511; if (!n || n == wish) return;
  wish = (uint16_t)n; core_kind(kind); core_option(1, loud); core_option(2, off);
}
/* ---------- notes from outside ----------
   MIDI channels 1 to 4 are the four track buttons. Channel 10 is the button with the drums. All others are the button that a person has pushed last. So a program on a computer can play all four, and a keyboard plays the one that the person chooses */
static void keys_show(int c, int new_) {     /* for the display: the notes of this step. The first key is the left one */
  int8_t *h = hist[c][step]; const int low = base_note(c) - above(c); int j = 0; h[0] = h[1] = h[2] = h[3] = -1;
  for (int i = 0; i < NV; i++) if ((keyDn[c] | keyUp[c]) >> i & 1) { int n = keyNote[c][i] - low; while (n < 0) n += 12; while (n > 23) n -= 12; h[j++] = (int8_t)(new_ ? n : -2 - n); }
}
static void key_on(int c, int n, int vel, int from) {
  static const uint8_t DRUM_KEY[12] = { D_KICK, D_SNARE, D_SNARE, D_CLAP, D_SNARE, D_CLAP, D_HAT, D_HAT, D_HAT, D_HAT, D_HAT, D_KICK };   /* C, C#, D and so on in each octave: as in the drum list of MIDI, and F, G and A have a drum too */
  Chan *k = &C[c]; const float v = .25f + .75f * (float)vel * (1.f / 127.f);
  if (rec > 1 && c == drumC) { drum_tap(DRUM_KEY[n % 12]); return; }   /* a person drums with four fingers: a key is one more finger */
  if (!(outs >> c & 1)) { release(c); k->pend = 0; keyDn[c] = keyUp[c] = 0; outs |= (uint8_t)(1 << c); }
  keyT[c] = now;
  if (SOUND(c) == DRUMS) { hs = step; drum_hit(c, 1 << DRUM_KEY[n % 12], v, 0); hs = -1; return; }
  int i = -1; const int busy = keyDn[c] | keyUp[c]; for (int q = 0; q < NV; q++) if (busy >> q & 1 && keyNote[c][q] == n) i = q;   /* the same key again */
  if (i < 0) { float low = 9.f; for (int q = 0; q < NV; q++) if (!(busy >> q & 1)) { const float a = k->v[q].stage ? k->v[q].amp * k->v[q].vel : 0.f; if (a < low) { low = a; i = q; } } }   /* the voice that is the most silent */
  if (i < 0) for (int q = 0, old = -1; q < NV; q++) { const int a = (uint8_t)(keyCount - keyNo[c][q]) + (keyUp[c] >> q & 1) * 256; if (a > old) { old = a; i = q; } }   /* more than four keys: the oldest one ends */
  note_on(c, i, n - base_note(c), v * .8f, 0); keyDn[c] |= (uint8_t)(1 << i); keyUp[c] &= (uint8_t)~(1 << i); keyNote[c][i] = keyMid[c] = (uint8_t)n; keyFrom[c][i] = (uint8_t)from; keyNo[c][i] = ++keyCount;
  k->feT = k->flash = k->sideFlash = 1.f; k->chordHit = 0; k->sideLv = (uint8_t)(n % 12 / 3); keys_show(c, 1);
  keySoon &= (uint8_t)~(1 << c); if (playing && !easy && (c == take || (latch == 1 && c == heldT))) take_key(c, n);   /* a take gets the note */
}
static void keys_off(int from, int n) {      /* these keys come up. n = -1: all keys of this MIDI channel, -2: also those that the pedal holds; from = -1: all channels */
  for (int c = 0; c < CH; c++) for (int i = 0; i < NV; i++) {
    const uint8_t b = (uint8_t)(1 << i); if (!((keyDn[c] | keyUp[c]) & b) || (from >= 0 && keyFrom[c][i] != from) || (n >= 0 && (keyNote[c][i] != n || !(keyDn[c] & b)))) continue;
    keyT[c] = now; keyDn[c] &= (uint8_t)~b; if (n != -2 && pedal >> keyFrom[c][i] & 1) { keyUp[c] |= b; continue; }
    keyUp[c] &= (uint8_t)~b; if (outs >> c & 1 && C[c].v[i].stage && SOUND(c) != DRUMS) C[c].v[i].stage = 3;
    take_keys_up(c);
  }
}
static void outs_end(void) {                 /* at the start of a bar: nobody has played this sound for a full bar, so its own part comes back */
  for (int c = 0; c < CH; c++) if (outs >> c & 1 && !(keyDn[c] | keyUp[c]) && !(c == take && keyRec) && steps((float)(now - keyT[c]) / blkRate) > 15.f) { outs &= (uint8_t)~(1 << c); if (SOUND(c) != DRUMS && !OFF(c)) C[c].pend = 1; }
}
static void outs_rest(void) {                /* the song is still: a second after the last key, this sound is free again */
  for (int c = 0; c < CH; c++) if (outs >> c & 1 && !(keyDn[c] | keyUp[c]) && !(c == take && keyRec) && now - keyT[c] > blocks(1.2f)) { if (SOUND(c) != DRUMS) keys_show(c, 0); outs &= (uint8_t)~(1 << c); }
}
EXPORT void core_midi(int status, int a, int b) {   /* one MIDI message. 255 = no key is down any more, for example because the cable is gone */
  const int from = status & 15, k = status >> 4; a &= 127; b &= 127;
  if (k == 9 && b) { int c = from < CH ? from : easy ? easyLast : sel; if (from == 9) for (int i = CH - 1; i >= 0; i--) if (SOUND(i) == DRUMS) c = i; if (rec > 1 && from >= CH) c = drumC; key_on(c, a, b, from); }
  else if (k == 8 || k == 9) keys_off(from, a);
  else if (k == 11 && a == 64) { if (b > 63) pedal |= (uint16_t)(1 << from); else { pedal &= (uint16_t)~(1 << from); for (int c = 0; c < CH; c++) for (int i = 0; i < NV; i++) if (keyUp[c] >> i & 1 && keyFrom[c][i] == from) { keyUp[c] &= (uint8_t)~(1 << i); keyT[c] = now; if (OUT(c) && C[c].v[i].stage) C[c].v[i].stage = 3; take_keys_up(c); } } }
  else if (k == 11 && (a == 120 || a == 123)) keys_off(from, -2);
  else if (status == 255) { pedal = 0; keys_off(-1, -2); }
}
/* The lock, for a pocket: Function and Play together for a second. From then on, the buttons and the faders do nothing until the same push comes again. The music goes on. After the SP-1 was off, it is never locked */
static int locked, turnAsk; static uint32_t shutT;    /* shutT: until then, the side lights say that it is locked */
#define SHUT blocks(.36f)
static void lock_set(int on) {
  locked = on; barTill = now;
  if (!on) { for (int f = 0; f < 4; f++) anchor[f] = easyAt[f] = fpos[f]; sweep(1); event(E_PLAIN, 5); return; }
  if (!easy) { if (rec == 2 && drumGo) drum_close(); rec = 0; latch_off(); take_end(); menu_open(0); }
  func = turnAsk = 0; heldT = verT = -1; tapId = rockId = windId = -1; wind = 0; layer_change(); shutT = now + SHUT; event(E_PLAIN, 4);
}
static void lock_hold(void) {
  static int done; int other = 0; for (int i = 0; i < NB; i++) other |= i != FUNC && i != PLAY && B[i].down;
  if (other || !B[FUNC].down || !B[PLAY].down) { done = 0; return; }
  const uint32_t a = now - B[FUNC].t, b = now - B[PLAY].t, t = a < b ? a : b;
  if (!done && t > blocks(.3f)) { barVal = (int)((t - blocks(.3f)) * 100u / blocks(.7f)); if (locked) barVal = 100 - barVal; barMax = 101; barTill = now + 3; }
  if (done || t < blocks(1.f)) return;
  done = 1; B[FUNC].used = B[PLAY].used = 1; lock_set(!locked);   /* one time for each push */
}
EXPORT void core_lock(int on) { if (locked != (on != 0)) lock_set(on != 0); }   /* the page opens it when the person uses the page */
EXPORT int core_locked(void) { return locked; }
EXPORT void core_button(int id, int dn) {
  dn = dn != 0;
  if (id < 0 || id >= NB || B[id].down == dn) return;
  B[id].down = (uint8_t)dn; if (take < 0 && !(rec > 1 && (id <= T4 || (rollD && id >= RDN)))) uKey = -1;
  if (dn) { B[id].t = now; B[id].used = 0; B[id].rep = now + blocks(.38f); if (id != rockId) rockId = -1; if (id != tapId) tapId = -1; }
  if (locked) { if (dn && id != FUNC) shutT = now + SHUT; return; }
  if (dn) { if (id == FUNC && played && B[PLAY].down && now - B[PLAY].t < blocks(.3f)) { play_back(); B[FUNC].used = B[PLAY].used = 1; } played = 0; }
  if (easy) { easy_button(id, dn); return; }
  if (id <= T4) {
    if (dn) {
      if (func) { B[FUNC].used = B[id].used = 1; sel = id; change(0); const int was = SOUND(id); P[id][P_SOUND] = next_sound(id); synth_now(id); if ((SOUND(id) == DRUMS) != (was == DRUMS)) hist_off(id); bar(SOUND(id), NS); if (playing) edited(id, 1); else { step = 0; trig(id, .9f, blocks(.5f)); } menu = 0; return; }
      if (rec > 1) { drum_tap(id); return; }
      if (rec) { pad(id); return; }
      if (menu) { menuT = now; if (BUSY(id)) return; if (!B[VDN].down) pickT = id; else { B[VDN].used = 1; if (HAS(id)) clearT = id; else event(E_EMPTY, PLACE(id)); } return; }
      if (latch) { latch_off(); return; }
      if (!plain && (B[RUP].down || B[RDN].down) && heldT < 0) { verT = id; verUp = B[RUP].down; B[verUp ? RUP : RDN].used = 1; rockId = tapId = -1; return; }   /* the rocker is held: the versions of this sound */
      take_end();                            /* two track buttons at once are only possible in the emulator */
      if (heldT >= 0 && !playing) { C[heldT].man = 0; release(heldT); }
      heldT = sel = id; layer_change(); tapBack = takeOver = 0;
      if (!playing) { int one = 1; for (int c = 0; c < CH; c++) if (C[c].man) one = 0; C[id].man = 1; C[id].pend = 1; arp_reset(id); if (one) rewind_steps(); }
      if (!plain && id == tapId && now - tapT < blocks(.45f)) {   /* the second fast push: record. The first one has turned the channel off, so turn it on again */
        if (playing && OFF(id)) { P[id][P_MUTE] &= ~1; C[id].pend = 1; tapBack = 1; }
        take_start(id);
      }
      tapId = -1;
    } else if (verT == id) { verT = -1; if (now - B[id].t < blocks(.35f)) ver_step(id, verUp ? 1 : -1); }
    else if (clearT == id) { clearT = -1; menuT = now; }
    else if (pickT == id) {                /* a short push on a song button: go to that song, at the next bar if the sound plays */
      uint32_t h = now - B[id].t; pickT = -1; menuT = now;
      if (h < blocks(.35f)) {
        if (!HAS(id)) event(E_EMPTY, PLACE(id));
        else { menu = 0; if (playing) { nextSong = id; event(E_NEXT, PLACE(id)); } else go_song(id); }
      }
    } else if (heldT == id) {
      int brief = !B[id].used && now - B[id].t < blocks(.35f);
      take_end();
      if (!playing) { C[id].man = 0; release(id); }
      else if (brief && !tapBack) { on_off(id); if (OFF(id)) release(id); else C[id].pend = 1; }
      if (brief) { tapId = id; tapT = B[id].t; }
      heldT = -1; layer_change();
    }
    return;
  }
  if (id == FUNC) {
    if (dn && !plain && heldT < 0 && (B[RUP].down || B[RDN].down) && !menu && !rec && all_swap()) { B[RUP].used = B[RDN].used = B[FUNC].used = 1; rockId = tapId = windId = -1; return; }   /* the rocker is held: all buttons change between the recording and the synth */
    if (dn) { if (heldT >= 0) { B[heldT].used = 1; if (SOUND(heldT) != DRUMS) { change(0); set_mode(heldT, (P[heldT][P_MODE] + 1) % 3); } } else { func = 1; layer_change(); } }
    else if (func) {
      func = 0; layer_change();
      if (B[FUNC].used || now - B[FUNC].t >= blocks(.35f)) return;
      if (plain) { if (!all_swap()) other_sounds(); } else if (rec) { if (rec == 2 && drumGo) drum_close(); rec = 0; } else menu_open(!menu);   /* a tap: open or close the song buttons, or end the tapping */
    }
    return;
  }
  if ((id == VDN || id == VUP) && menu && !func) {   /* the songs are open: a short push goes to the bank before or after */
    menuT = now; if (!dn && !B[id].used && now - B[id].t < blocks(.5f)) bank_go(bank + (id == VUP ? 1 : -1)); return;
  }
  if (!dn) {
    if (id == PLAY && turnAsk) { turnAsk = 0; if (now - B[PLAY].t < blocks(.7f)) { change(0); G[G_TURN] ^= 1; turn = -1; if (G[G_TURN]) { sweep(1); if (playing) next_turn(1); } else bar(3, 4); } }   /* Function and Play: all channels together, or one after the other. A long push is the lock */
    if (windId != id) return;
    windId = -1; if (B[id].used) return;     /* a short push of the rocker: the next song, or the next part of this one */
    if (plain) song_next(id == RUP ? 1 : -1); else if (tapeNow >= 0) { tape_go(id == RUP ? 1 : -1); bar(tapeGo >= 0 ? tapeGo : tapeAt, tapes[tapeNow].d[1]); }
    return;
  }
  if (func) B[FUNC].used = 1;
  if (menu && !func && id >= RDN) { menu_open(0); if (id == RUP) drum_mode(); else latch_on(); return; }   /* from the songs: the rocker starts to record */
  if (func || id != PLAY) menu_open(0);
  if (heldT >= 0) B[heldT].used = 1;
  int d = (id == VUP || id == RUP) ? 1 : -1;
  if (id == PLAY) {                          /* Play and the track buttons share one input on the hardware, so no Track + Play */
    if (latch) { latch_off(); return; }
    if (heldT >= 0) return;
    if (func && plain) return;
    if (func) { turnAsk = 1; return; }
    if (menu) { menu_open(0); rec = 1; recNew = 15; if (!playing) start(); return; }
    if (rec == 2 && drumGo) { drum_close(); return; }
    if (rec) { rec = 0; return; }
    play();
  } else if (id == VDN || id == VUP) {
    if (heldT >= 0) {
      int c = heldT, o = clampi(P[c][P_OCT] + d, 1, 6);
      if (take != c && mv.len[c][L_PITCH]) { if (loop_octave(c, d, 0)) { change(0); loop_octave(c, d, 1); if (tapeNow >= 0) tapeUp[c] = (int8_t)(tapeUp[c] + d); loops_now(); } o = P[c][P_OCT]; }
      else if (o != P[c][P_OCT]) { lane_edit(c, L_PITCH); P[c][P_OCT] = o; synth_now(c); edited(c, P[c][P_MODE] != M_CHORD); }
      bar(o - 1, 6);
    }
    else if (func) { if (d < 0) undo(); else redo(); }   /* Function has its own input, so this is safe; minus and plus share one, so both at once is not */
    else louder(d);
  } else {
    if (rec > 1 && !func && (B[0].down | B[1].down | B[2].down | B[3].down)) {   /* a drum is held: slower or faster */
      rollR = clampi(rollR + (rollD ? d : 0), 0, 3); bar(rollR, 4); for (int i = 0; i < NV; i++) if (B[i].down && now - B[i].t < blocks(.28f)) B[i].t = now - blocks(.28f);
    } else if (rec > 1 && !func) {           /* up: the next kit. Down: a new beat */
      if (d < 0) { if (SOUND(drumC) == DRUMS) drum_again(); } else if (SOUND(drumC) == DRUMS) { change(0); const int c = drumC, had = is_mine(c), k = had ? 0 : (P[c][P_CHORD] / 3 + 1) % NK; if (had) P[c][P_SOUND] = DRUMS; else if (!k && mine >> c & 1 && myBase[c] == DRUMS) P[c][P_SOUND] = OWNS + DRUMS; P[c][P_CHORD] = 3 * k + 1; bar(k, NK); }
    }
    else if (heldT >= 0) { rockId = -1; if (SOUND(heldT) == DRUMS) return; change(0); synth_now(heldT); arp_dir(heldT, d); }
    else if (func) { int k = clampi(G[G_KEY] + d, -12, 12); if (k != G[G_KEY]) { change(0); G[G_KEY] = k; for (int c = 0; c < CH; c++) edited(c, 0); } bar(k + 12, 25); }
    else if (plain) windId = id;             /* it does its work when you let go, because a long push goes fast through this song */
    else {                                   /* nothing held: one push does nothing, so a push in a pocket is safe; two fast pushes the same way shuffle */
      int twice = rockId == id && now - rockT < blocks(.40f);
      rockId = twice ? -1 : id; rockT = now;
      if (twice) { if (tapeNow >= 0) windId = id; else shuffle(d); }
    }
  }
}
static int positions(int c, int f) { return f == 2 && (own[c] || freeC[c] || (SOUND(c) == DRUMS && beat_own(c))) ? 13 : 12; }   /* the top of the rhythm fader is the tapped rhythm, or the tapped beat */
static int stepped(float p, int cur, int n) {   /* n positions, with a small dead band so that a value does not flicker */
  int s = clampi((int)(p * (float)n), 0, n - 1);
  if (s == cur) return cur;
  float edge = (float)(s > cur ? s : s + 1) / (float)n;
  return absf(p - edge) < .008f && (s - cur == 1 || cur - s == 1) ? cur : s;
}
static float stored(int f) {
  if (heldT >= 0) return f == 3 ? (float)P[heldT][P_TONE] / 1000.f : ((float)clampi((int)P[heldT][f == 0 ? P_ROOT : f == 1 ? P_CHORD : P_RHYTHM], 0, OWN) + .5f) / (float)positions(heldT, f);
  if (func) return f == 0 ? (float)(G[G_BPM] - 60) / 120.f : (float)G[f] / 1000.f;
  return (float)P[f][P_VOL] / 1000.f;
}
EXPORT void core_fader(int f, float p) {
  if (f < 0 || f > 3) return;
  p = clampf(p, 0, 1); float was = fpos[f]; fpos[f] = p; if (locked) return;
  if (easy) { if (absf(p - easyAt[f]) > .02f) { easyAt[f] = p; awake[f] = 0; if (easy == E_BAND) easyLast = f; } easy_set(f); return; }
  if (!live[f]) {
    float s = stored(f);
    if (catchMode) { if (absf(p - s) > .025f && (was - s) * (p - s) > 0) { if (heldT >= 0) B[heldT].used = 1; return; } }
    else if (absf(p - anchor[f]) < .012f) return;
    live[f] = 1;
  }
  int32_t v = (int32_t)(p * 1000.f + .5f);
  if (heldT >= 0) {
    int c = heldT; B[c].used = 1; if (takeOver) return; moving(c * 4 + f);
    if (f == 3) { if (v != P[c][P_TONE] || loop_has(c, f)) { lane_edit(c, f); P[c][P_TONE] = v; } bar(v, 1001); return; }
    int id = f == 0 ? P_ROOT : f == 1 ? P_CHORD : P_RHYTHM, n = stepped(p, clampi((int)P[c][id], 0, OWN), positions(c, f)); if (n == OWN && freeC[c]) n = FREE;
    if (n != P[c][id] || loop_has(c, f)) { lane_edit(c, f); synth_now(c); P[c][id] = n; if (f == 1) { build(c); if (is_mine(c) && SOUND(c) == DRUMS) P[c][P_SOUND] = DRUMS; } if (f == 2) { C[c].pend |= !playing; } else edited(c, 0); }
    bar(clampi(n, 0, OWN), positions(c, f));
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
static int16_t  OW[NOW_][MIPS][TL + 1];      /* the own waves of the present song */
static uint8_t  owHarm[NOW_][NHARM], owReady, owTodo; static int owMip, owH, owAt; static int32_t owSum[TL];
static const int16_t *wave_of(int w, int mip) { return w < NW ? W[w][mip] : owReady >> (w - NW) & 1 ? OW[w - NW][mip] : W[W_SAW][mip]; }
static void wave_new(int w, const uint8_t *h) {   /* 24 overtones, each from 0 to 255. If the wave is the same as before, nothing changes */
  int same = owReady >> w & 1, any = 0; for (int i = 0; i < NHARM; i++) { same &= owHarm[w][i] == h[i]; owHarm[w][i] = h[i]; any |= h[i]; }
  if (same && !(owTodo >> w & 1)) return;
  owReady &= (uint8_t)~(1 << w); owTodo &= (uint8_t)~(1 << w); if (any) owTodo |= (uint8_t)(1 << w); owMip = 0; owH = 1; owAt = 0;
}
static void wave_tick(void) {                /* one half of one overtone in each block */
  if (!owTodo) return;
  const int w = owTodo & 1 ? 0 : 1, top = 128 >> owMip, half = TL / 2;
  if (owH == 1 && !owAt) for (int i = 0; i < TL; i++) owSum[i] = 0;
  if (owH <= NHARM && owH <= top) {
    const int g = (int)((float)owHarm[w][owH - 1] * (1.f - .45f * (float)(owH * owH) / (float)(top * top)) + .5f);
    if (g) for (int i = owAt; i < owAt + half; i++) owSum[i] += g * S[(owH * i) & (TL - 1)];
    if (!g || owAt) { owAt = 0; owH++; } else owAt = half;
    return;
  }
  int32_t pk = 1; for (int i = 0; i < TL; i++) { const int32_t x = owSum[i] < 0 ? -owSum[i] : owSum[i]; if (x > pk) pk = x; }
  const float k = 30000.f / (float)pk; for (int i = 0; i <= TL; i++) OW[w][owMip][i] = (int16_t)((float)owSum[i & (TL - 1)] * k);
  owH = 1; owAt = 0; if (++owMip < MIPS) return;
  owMip = 0; owTodo &= (uint8_t)~(1 << w); owReady |= (uint8_t)(1 << w);
}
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
/* ---------- drums ---------- */
static float noise[BLK], NF[NK + CH][3][4];  /* noise for all drums; the three filters of each kit: snare, hat, clap */
static void kit_filters(int k, const Kit *q) {
  for (int i = 0; i < 3; i++) {
    float hz = i == 0 ? q->sCut : i == 1 ? q->hCut : q->cHz, r = i == 2 ? 2.f - 1.75f * q->cRes : 1.4f, w = 3.14159265f * hz / sr, w2 = w * w, g = w * (1.f + w2 * (.33333f + w2 * .13333f)), a = 1.f / (1.f + g * (g + r));
    NF[k][i][0] = a; NF[k][i][1] = g * a; NF[k][i][2] = g * g * a; NF[k][i][3] = r;
  }
}
static void make_filters(void) { for (int k = 0; k < NK; k++) kit_filters(k, &KIT[k]); }
static void v_noise(float *m, const float *q, float band, float high, float a, float da) {   /* filtered noise: band = the tones near the filter, high = the tones above it */
  float i1 = m[0], i2 = m[1]; const float a1 = q[0], a2 = q[1], a3 = q[2], r = q[3];
  for (int i = 0; i < BLK; i++) {
    float x = noise[i], v3 = x - i2, v1 = a1 * i1 + a2 * v3, v2 = i2 + a2 * i1 + a3 * v3; i1 = v1 + v1 - i1; i2 = v2 + v2 - i2;
    vb[i] += (int32_t)((v1 * band + (x - r * v1 - v2) * high) * a); a += da;
  }
  m[0] = i1; m[1] = i2; nTab++;
}
static float fall(float *e, float k) { float x = *e; *e = x - x * k; if (*e < .0004f) *e = 0; return x; }
static void drums(int c, float level) {      /* one voice for each drum; amp and idx get silent, fenv is the pitch that falls */
  static uint32_t r = 1; Chan *k = &C[c]; const Kit *q = kit_of(c); const float (*nf)[4] = is_mine(c) ? NF[NK + c] : NF[P[c][P_CHORD] / 3], *t = k->len;
  const float lv = level * 134217728.f, tune = exp2x((float)((P[c][P_ROOT] + G[G_KEY] + 29) % 12) * .083333333f), ph = 4294967296.f / sr; Voice *v = k->v;
  if (v[D_SNARE].stage || v[D_HAT].stage || v[D_CLAP].stage || (v->stage && v->gate < 5)) for (int i = 0; i < BLK; i++) { r = r * 1664525u + 1013904223u; noise[i] = (float)(int32_t)r * (1.f / 2147483648.f); }
  if (v->stage) {                            /* kick: it falls to the root note, G to F sharp, 49 to 92 Hz. A small speaker plays only its overtones, so some of them stay */
    float a0 = v->amp, x0 = v->idx, g = q->kKnock * 131072.f; if (v->stage == 1) { v->amp = 1.f; v->stage = 2; } else fall(&v->amp, t[0]);
    fall(&v->fenv, t[1]); v->idx += (.22f - v->idx) * t[2]; v->inc = (uint32_t)(48.9994f * tune * exp2x(q->kFall * v->fenv + 2.8f * (v->idx - .22f)) * ph);
    float a = lv * 4.f * q->kLoud * v->vel; v_fm(v, 0, (int32_t)(a0 * a), (int32_t)((v->amp - a0) * a * (1.f / BLK)), (int32_t)(x0 * g), (int32_t)((v->idx - x0) * g * (1.f / BLK))); nFm++;
    if (v->gate < 5) { a = lv * .26f * v->vel / (float)(1u << v->gate); v->gate++; for (int i = 0; i < BLK; i++) vb[i] += (int32_t)(noise[i] * a); }   /* the click of the beater */
    if (v->amp == 0) v->stage = 0;
  }
  v++;
  if (v->stage) {                            /* snare: a body, and noise above it */
    float a0 = v->amp, n0 = v->idx, a = lv * v->vel; if (v->stage == 1) { v->amp = 1.f; v->idx = 1.f; n0 = 0; v->stage = 2; } else { fall(&v->amp, t[3]); fall(&v->idx, t[4]); }
    fall(&v->fenv, t[7]); v->inc = (uint32_t)(q->sHz * (.75f + .25f * tune) * exp2x(q->sFall * v->fenv) * ph);
    if (a0 > 0 || v->amp > 0) { float b = a * 4.f * q->sBody; v_table(v, S, (int32_t)(a0 * b), (int32_t)((v->amp - a0) * b * (1.f / BLK))); nTab++; }
    a *= q->sNoise; v_noise(k->nz, nf[0], .35f, .9f, n0 * a, (v->idx - n0) * a * (1.f / BLK)); if (v->idx == 0 && v->amp == 0) v->stage = 0;
  }
  v++;
  if (v->stage) {                            /* hat */
    float a0 = v->amp, a = lv * q->hLoud * v->vel; if (v->stage == 1) { v->amp = 1.f; v->stage = 2; } else fall(&v->amp, t[5]);
    v_noise(k->nz + 2, nf[1], 0, 1.f, a0 * a, (v->amp - a0) * a * (1.f / BLK)); if (v->amp == 0) v->stage = 0;
  }
  v++;
  if (v->stage) {                            /* clap: hits after 0, 11 and 21 ms, and then a tail */
    float a0 = v->amp, a = lv * q->cLoud * v->vel; uint32_t n = v->gate++; if (n == 0 || n == 16 || n == 31) { v->amp = 1.f; v->stage = 2; } else fall(&v->amp, n < 31 ? .14f : t[6]);
    v_noise(k->nz + 4, nf[2], 1.5f, .12f, a0 * a, (v->amp - a0) * a * (1.f / BLK)); if (v->amp == 0 && n > 31) v->stage = 0;
  }
}
static const float PAN[CH] = { 0.f, 0.f, .25f, -.25f };
static void dirt(float gain, int bits) {     /* fewer samples and bits, then much too loud for a soft limit. The filter of the channel comes after it */
  if (bits) {                                /* 2, 4 or 8 samples get the same value */
    const int n = 1 << bits, half = 1 << (18 + bits), mask = -(1 << (19 + bits));
    for (int i = 0; i < BLK; i += n) { const int32_t x = (vb[i] + half) & mask; for (int k = 0; k < n; k += 2) { vb[i + k] = x; vb[i + k + 1] = x; } }
  }
  if (gain > 0.f) {                          /* 1.5u - 0.5u^3; u is 2^21, then 2^31, at full scale */
    const int32_t g = (int32_t)(gain * 67108864.f);
    ROLL2
    for (int i = 0; i < BLK; i++) {
      int32_t u = mulh(vb[i], g);
#ifdef __ARM_FEATURE_DSP
      u = __ssat(u, 22) << 10;
#else
      u = (u > 2097151 ? 2097151 : u < -2097152 ? -2097152 : u) * 1024;
#endif
      const int32_t c = mulh(mulh(u, u), u), t = u >> 4; vb[i] = t + (t >> 1) - (c >> 3);
    }
  }
}
/* ---------- real sounds ----------
   A song can have recordings of its own sounds: the drums, the bass, the other instruments, and the voice of the singer. The page makes one file for them. It has one track for each of these sounds, in time with the song from its first bar to its last one.
   The file is too long for the RAM. The synth says which piece it needs next, and the host brings it: the page from its memory, and the SP-1 from its large memory chip.
   In blocks of 512 bytes: first RHEAD blocks with the numbers of the file and the place of each bar, and then the pieces, with one block for each track.
   One bit for each bar says that nobody sings there for some time, for example in a solo. The recording of the voice is silent in these bars, and its channel plays its notes, which are those of another instrument. When the recording of channel 3 plays, that instrument is in it, so the notes of channel 4 are silent there. A song without a singer has no recording for channel 4, and all its bars are like this.
   A block has 1240 samples, 48000 in one second, in the way of the QOA format: the last four samples before it and four weights, 16 bits each, and then 62 groups of 8 bytes with 20 samples. A group has two words, and a word has 2 bits of the size and then 10 samples with 3 bits each.
   A recording keeps its speed and its key, and the clock of the synth follows it, bar by bar. When a person changes the speed or the key, the notes play instead. */
#define RBLOCK 512
#define RHEAD  3
#define RLEN   1240
#define RBARS  512
#define RMAGIC 0x31525353u
#ifndef RROOM
#define RROOM  24                            /* blocks in the RAM: for four tracks, 155 ms */
#endif
static struct { uint32_t pieces, first, len; int32_t bars, n, bpm, key, tone[CH]; uint8_t mask, track[CH]; float gain[CH]; } rl;   /* len: how long a bar is on average, in 1/256 of a sample. n: tracks. tone: with the tone fader there, the recording sounds as it is */
static int16_t  rbar[RBARS];                 /* for each bar, how much later it starts than the average, in 8 samples */
#define VOICE_CH 3
static uint32_t rfree[RBARS / 32]; static int rfill, rlead;   /* the bars without a voice; rfill: 1 = the present bar is one of them; rlead: 1 = and the instrument that leads there is in the recording of channel 3, which plays */
static uint32_t rroom[RROOM * RBLOCK / 4];
static volatile int32_t  rhas[RROOM];        /* the piece in each place of the room, -1 = none */
static volatile uint32_t rhere, rnone, rpos; /* the file that is open; the last one that the host does not have; the sample that comes next */
#define KEEP_ORDER() __asm__ volatile("" ::: "memory")   /* on the SP-1, the sound can come between two lines of the host */
static uint64_t rq, rstep; static float rspan; static int rgo;   /* the same place with 32 more bits; samples of the recording for one sample of the synth, and for one block; 1 = it runs */
typedef struct { const uint32_t *p; const int16_t *size; uint64_t q; uint32_t at, bits, h[2], w[2]; int32_t piece; int left, word, in, a, b, up; float z1, z2; } Track;   /* q: where its sound is; at: the next sample that comes from the block, and a and b, the two before it; h: the last four samples, and w: their weights, two in each word; up: 0 = silent, 256 = full */
static Track    rt[CH];
#ifdef SP1
#define QUICK                                /* in the RAM, because the flash of the SP-1 is slow */
#else
#define QUICK const
#endif
static QUICK int16_t RQ[16][8] = { { 1, -1, 3, -3, 5, -5, 7, -7 }, { 5, -5, 18, -18, 32, -32, 49, -49 }, { 16, -16, 53, -53, 95, -95, 147, -147 }, { 34, -34, 113, -113, 203, -203, 315, -315 }, { 63, -63, 210, -210, 378, -378, 588, -588 }, { 104, -104, 345, -345, 621, -621, 966, -966 }, { 158, -158, 528, -528, 950, -950, 1477, -1477 }, { 228, -228, 760, -760, 1368, -1368, 2128, -2128 }, { 316, -316, 1053, -1053, 1895, -1895, 2947, -2947 }, { 422, -422, 1405, -1405, 2529, -2529, 3934, -3934 }, { 548, -548, 1828, -1828, 3290, -3290, 5117, -5117 }, { 696, -696, 2320, -2320, 4176, -4176, 6496, -6496 }, { 868, -868, 2893, -2893, 5207, -5207, 8099, -8099 }, { 1064, -1064, 3548, -3548, 6386, -6386, 9933, -9933 }, { 1286, -1286, 4288, -4288, 7718, -7718, 12005, -12005 }, { 1536, -1536, 5120, -5120, 9216, -9216, 14336, -14336 } };
static uint32_t real_id(void) { return dataNow < 0 ? 0 : tapes[dataNow].real; }
static int real_has(int c) { return rhere && rhere == real_id() && rl.mask >> c & 1; }
static int real_ok(void) { return rhere && rhere == real_id() && !easy && G[G_BPM] == rl.bpm && G[G_KEY] == rl.key; }
static void on_off(int c) {                  /* a short push on a track button. In the simple mode, a sound with a recording has three states: the recording, its notes, off */
  int32_t *m = &P[c][P_MUTE]; realOff &= (uint8_t)~(1 << c); if (!plain || !real_has(c)) { *m ^= 1; return; }
  if (!(*m & 1)) { *m = !*m && real_ok() ? 2 : 1; return; }
  *m = 0; real_back();
}
static void synth_now(int c) {               /* a person changes the notes or the sound of the synth, so he wants to hear them. After change() */
  if (!real_has(c) || P[c][P_MUTE] & 2) return;
  const int at = (uPos + NU - 1) % NU; if (at != realAt || realId != real_id()) realOff = 0;
  P[c][P_MUTE] |= 2; realOff |= (uint8_t)(1 << c); realAt = at; realId = real_id();
}
static void real_back(void) {                /* a recording can only play with its own speed and in its own key */
  if (easy || !rhere || rhere != real_id() || (G[G_BPM] == rl.bpm && G[G_KEY] == rl.key)) return;
  change(0); G[G_BPM] = rl.bpm; G[G_KEY] = rl.key; for (int k = 0; k < CH; k++) edited(k, 0); tempo();
}
static uint32_t real_bar(int b) {
  const int k = clampi(b, 0, rl.bars); return rl.first + (uint32_t)((uint64_t)rl.len * (uint32_t)k >> 8) + (uint32_t)(8 * rbar[k]) + (uint32_t)(b - k) * (rl.len >> 8);
}
static int rwork;                            /* so many samples can be unpacked in this block of time to go to another place. More would be too much for the SP-1 when four tracks jump at once */
static void real_tick(void) {                /* before the clock: where is the song now, and how fast must the clock go? */
  static int was; rwork = 416; const int ok = real_ok(); int m = 0;
  if (ok) for (int c = 0; c < CH; c++) if (rl.mask >> c & 1 && !(P[c][P_MUTE] & 2)) m |= 1 << c;
  rnow = (uint8_t)m;
  if (!ok) { rgo = rlead = 0; if (was) tempo(); was = 0; return; }
  was = 1; int s = tapeNow >= 0 ? tapeAt * 128 : 0; rfill = rlead = 0;
  if (!playing) { rgo = 0; rpos = real_bar(s >> 4); rq = (uint64_t)rpos << 32; return; }   /* ready for Play */
  { const int d = (int)(stepAbs - loopBase); s += tapeNow < 0 ? d % (16 * rl.bars) : take >= 0 || rec > 1 ? d & 127 : d; }
  if (s >= 0 && s >> 4 < RBARS) rfill = rfree[s >> 9] >> (s >> 4 & 31) & 1;
  rlead = rfill && m >> 2 & 1 && !silent(2);
  const uint32_t a = real_bar(s >> 4), here = real_bar((s >> 4) + 1) - a; const float len = here < 1000 ? 1000.f : (float)here;
  const uint32_t at = a + (uint32_t)(len * ((float)(s & 15) + (float)stepPh * (1.f / 4294967296.f)) * .0625f);
  int32_t d = (int32_t)(at - (uint32_t)(rq >> 32)); if (!rgo || d > 960 || d < -960) { rq = (uint64_t)at << 32; rpos = at; rgo = 1; d = 0; }   /* the start, or a jump to another part */
  stepInc = (uint32_t)(clampf(rspan / len, 0.f, .01f) * 16.f * 4294967296.f * (1.f - (float)d * (1.f / 4096.f)));
}
static void real_on(void) { if (rgo) { rq += rstep * BLK; rpos = (uint32_t)(rq >> 32); } }   /* after each block */
static volatile uint32_t rbad;               /* this file is broken */
static int track_open(Track *t, int c, int32_t piece) {
  const int n = rl.n, k = piece % (RROOM / n); if (piece < 0 || (uint32_t)piece >= rl.pieces || rhas[k] != piece) return 0;
  const uint32_t *p = rroom + (k * n + rl.track[c]) * (RBLOCK / 4);
  if (!t->left && t->piece >= 0 && piece == t->piece + 1 && (t->h[0] != p[0] || t->h[1] != p[1])) { rbad = rhere; rhere = 0; return 0; }   /* a block starts with the last four samples of the one before it. If not, another program has written over the file, and it would be noise */
  for (int i = 0; i < 2; i++) { t->h[i] = p[i]; t->w[i] = p[2 + i]; }
  t->p = p + 4; t->piece = piece; t->at = (uint32_t)piece * RLEN; t->left = RLEN; t->word = t->in = 0; return 1;
}
static void ten(Track *t, int k, int16_t *o) {   /* the next k samples of a word, 1 to 10 */
#if defined(__ARM_FEATURE_DSP) && !defined(PORTABLE)
  /* the same as below, with the orders of the processor that work on two numbers of 16 bits at the same time: 27 cycles for a sample and not 60. The weights always fit into 16 bits, because the page makes the files so */
  const int16_t *size = t->size; uint32_t bits = t->bits, v, e, d, u, zero = 0, h01 = t->h[0], h23 = t->h[1], w01 = t->w[0], w23 = t->w[1];
  __asm__ volatile(".p2align 2\n1:\n"
    "and %[e], %[bits], #7\n lsrs %[bits], %[bits], #3\n ldrsh %[e], [%[size], %[e], lsl #1]\n"
    "smuad %[v], %[w23], %[h23]\n smlad %[v], %[w01], %[h01], %[v]\n add %[v], %[e], %[v], asr #13\n ssat %[v], #16, %[v]\n strh %[v], [%[o]], #2\n"
    "asrs %[e], %[e], #4\n pkhbt %[e], %[e], %[e], lsl #16\n ssub16 %[d], %[zero], %[e]\n"
    "ssub16 %[u], %[h01], %[zero]\n sel %[u], %[e], %[d]\n sadd16 %[w01], %[w01], %[u]\n"
    "ssub16 %[u], %[h23], %[zero]\n sel %[u], %[e], %[d]\n sadd16 %[w23], %[w23], %[u]\n"
    "lsrs %[h01], %[h01], #16\n pkhbt %[h01], %[h01], %[h23], lsl #16\n lsrs %[h23], %[h23], #16\n pkhbt %[h23], %[h23], %[v], lsl #16\n"
    "subs %[k], %[k], #1\n bne 1b\n"
    : [bits] "+l"(bits), [h01] "+l"(h01), [h23] "+l"(h23), [k] "+r"(k), [w01] "+r"(w01), [w23] "+r"(w23), [o] "+r"(o), [e] "=&l"(e), [v] "=&r"(v), [d] "=&r"(d), [u] "=&r"(u) : [size] "r"(size), [zero] "r"(zero) : "cc", "memory");
  t->h[0] = h01; t->h[1] = h23; t->w[0] = w01; t->w[1] = w23; t->bits = bits;
#else
  int32_t h0 = (int16_t)t->h[0], h1 = (int32_t)t->h[0] >> 16, h2 = (int16_t)t->h[1], h3 = (int32_t)t->h[1] >> 16, w0 = (int16_t)t->w[0], w1 = (int32_t)t->w[0] >> 16, w2 = (int16_t)t->w[1], w3 = (int32_t)t->w[1] >> 16; uint32_t bits = t->bits;
  for (; k > 0; k--) {
    const int32_t r = t->size[bits & 7], e = r >> 4, v = clampi(((w0 * h0 + w1 * h1 + w2 * h2 + w3 * h3) >> 13) + r, -32768, 32767); bits >>= 3;
    w0 += h0 < 0 ? -e : e; w1 += h1 < 0 ? -e : e; w2 += h2 < 0 ? -e : e; w3 += h3 < 0 ? -e : e; h0 = h1; h1 = h2; h2 = h3; h3 = v; *o++ = (int16_t)v;
  }
  t->h[0] = (uint16_t)h0 | (uint32_t)h1 << 16; t->h[1] = (uint16_t)h2 | (uint32_t)h3 << 16; t->w[0] = (uint16_t)w0 | (uint32_t)w1 << 16; t->w[1] = (uint16_t)w2 | (uint32_t)w3 << 16; t->bits = bits;
#endif
}
static int track_run(Track *t, int c, int n, int16_t *o) {   /* the next n samples. Returns how many there are */
  int got = 0;
  while (got < n) {
    if (!t->left && !track_open(t, c, t->piece + 1)) break;
    if (!t->in) { const uint32_t *p = t->p + t->word; if (!(t->word & 1)) t->size = RQ[(p[0] & 3) | (p[1] & 3) << 2]; t->bits = *p >> 2; t->word++; t->in = 10; }
    const int k = min2(t->in, n - got); ten(t, k, o + got); t->left -= k; t->in -= k; t->at += (uint32_t)k; got += k;
  }
  return got;
}
static int track_to(Track *t, int c, uint32_t at) {   /* go to a sample. This can need some blocks of time, because a block of the file can only be read from its start */
  int16_t x[208]; const int32_t piece = (int32_t)(at / RLEN);
  if ((t->piece != piece || t->at > at || rhas[piece % (RROOM / rl.n)] != piece) && !track_open(t, c, piece)) { t->piece = -1; return 0; }
  const int n = min2(min2((int)(at - t->at), 208), rwork); rwork -= n; return track_run(t, c, n, x) == n && t->at == at;
}
static int silent(int c) { return OFF(c) || OUT(c) || still >> c & 1 || (G[G_TURN] && c != turn); }
static void real_sound(int c, float g) {     /* one block of the recording of this sound goes to the mix */
  Track *t = &rt[c]; const int want = rnow >> c & 1 && !silent(c), go = want && rgo && t->q == rq && t->piece >= 0; int up = go ? 1 : -1;   /* piece -1: the next one was not there in time. It starts again as after a jump */
  if (!go && !t->up) {                       /* it is silent: it can go to the right place, and wait there */
    C[c].env = 0; if (!want || !track_to(t, c, (uint32_t)(rq >> 32))) return;
    t->q = rq; t->z1 = t->z2 = 0; if (!rgo) return; up = 1;
  }
  int16_t x[104]; const int one = rstep == 1ull << 32, n = one ? BLK : (int)((t->q + rstep * (BLK - 1)) >> 32) - (int)(t->q >> 32) + 2; int k = (int)(t->at - (uint32_t)(t->q >> 32));
  if (k < 0 || k > 2) k = 0;
  if (k == 2) { x[0] = (int16_t)t->a; x[1] = (int16_t)t->b; } else if (k) x[0] = (int16_t)t->b;
  k += track_run(t, c, n - k, x + k);
  if (k < n) { int v = k ? x[k - 1] : t->b; for (; k < n; k++) { v -= v / 16; x[k] = (int16_t)v; } t->piece = -1; }   /* the next piece is not there: a soft end */
  t->a = x[n - 2]; t->b = x[n - 1];
  const int tone = (int)P[c][P_TONE] - rl.tone[c]; const float lp = tone > -20 ? 0.f : coef(BLK / (sr * 6.f) * exp2x(-(float)tone * .011f)), d = (float)up * (1.f / 256.f); uint32_t f = (uint32_t)t->q; float u = (float)t->up * (1.f / 256.f), z1 = t->z1, z2 = t->z2, top = 0; g *= 1.f / 32768.f;
  if (one && lp <= 0.f && up > 0 && t->up == 256) for (int i = 0; i < BLK; i += 4) {   /* nearly always */
    const float a = (float)x[i], b = (float)x[i + 1], e = (float)x[i + 2], h = (float)x[i + 3]; if (a > top) top = a; bm[i] += a * g; bm[i + 1] += b * g; bm[i + 2] += e * g; bm[i + 3] += h * g;
  }
  else for (int i = 0, j = 0; i < BLK; i++) {
    float v; if (one) v = (float)x[i]; else { v = (float)x[j] + (float)(x[j + 1] - x[j]) * ((float)f * (1.f / 4294967296.f)); const uint32_t old = f; f += (uint32_t)rstep; j += (int)(rstep >> 32) + (f < old); }
    if (lp > 0.f) { z1 += (v - z1) * lp; z2 += (z1 - z2) * lp; v = z2; }
    u = clampf(u + d, 0.f, 1.f); v *= u; if (v > top) top = v; bm[i] += v * g;
  }
  t->z1 = z1; t->z2 = z2; t->q += rstep * BLK; t->up = t->piece < 0 ? 0 : clampi(t->up + up * BLK, 0, 256);
  top = clampf(top * rl.gain[c] * (1.f / 11000.f), 0.f, 1.f); Chan *q = &C[c]; q->env += (top - q->env) * (top > q->env ? .3f : .012f);
}
static void real_init(void) {
  rstep = 1ull << 32; rspan = BLK;
#ifndef SP1
  { const double k = 48000. / (double)sr; if (absf((float)k - 1.f) > 1e-6f) { rstep = (uint64_t)(k * 4294967296.); rspan = (float)(k * BLK); } }
#endif
  for (int i = 0; i < RROOM; i++) rhas[i] = -1;
  for (int c = 0; c < CH; c++) rt[c].piece = -1;
}
/* ----- for the host ----- */
EXPORT uint32_t core_real_id(void) { return real_id(); }           /* the file that the present song needs, 0 = none */
EXPORT uint32_t core_real_here(void) { return rhere; }             /* the file that is open */
EXPORT void *core_real_room(void) {          /* the first RHEAD blocks of the file go here, and then core_real_open(). 0 = wait: the last file still gets silent */
  rhere = 0; for (int c = 0; c < CH; c++) if (rt[c].up) return 0;
  for (int i = 0; i < RROOM; i++) rhas[i] = -1;
  return rroom;
}
EXPORT int core_real_open(void) {            /* 1 = the file is good, and it can play. 0 = it is wrong */
  rhere = 0; for (int i = 0; i < RROOM; i++) rhas[i] = -1;
  for (int c = 0; c < CH; c++) { rt[c].piece = -1; rt[c].q = ~0ull; }
  const uint32_t *w = rroom; if (w[0] != RMAGIC || w[1] != real_id() || w[11] != (crc32(w, 44) ^ crc32(w + RBLOCK / 4, 2 * RBARS))) return 0;
  rl.pieces = w[2]; rl.first = w[3]; rl.len = w[4]; rl.bars = (int32_t)(w[5] & 0xFFFF); rl.mask = (uint8_t)(w[5] >> 16 & 15); rl.bpm = (int32_t)(w[6] & 0xFFFF); rl.key = (int8_t)(w[6] >> 16 & 255); rl.n = 0;
  for (int c = 0; c < CH; c++) { rl.track[c] = (uint8_t)rl.n; rl.n += rl.mask >> c & 1; rl.gain[c] = (float)(w[7 + (c >> 1)] >> 16 * (c & 1) & 0xFFFF) * (1.f / 4096.f); rl.tone[c] = (int32_t)(w[9 + (c >> 1)] >> 16 * (c & 1) & 0xFFFF); }
  if (!rl.n || rl.n > RROOM / 2 || rl.bars < 1 || rl.bars >= RBARS || rl.len < 256000 || !rl.pieces) return 0;
  const int16_t *b = (const int16_t *)(const void *)(w + RBLOCK / 4); for (int i = 0; i < RBARS; i++) rbar[i] = b[i]; const int free = w[12] == crc32(w + 16, RBARS / 8); for (int i = 0; i < RBARS / 32; i++) rfree[i] = free ? w[16 + i] : 0;
  KEEP_ORDER(); rhere = w[1]; return 1;
}
EXPORT uint32_t core_real_bad(void) { const uint32_t id = rbad; rbad = 0; return id; }   /* the host must forget this file: it is broken. 0 = all is good */
EXPORT void core_real_none(uint32_t id) { rnone = id; if (id && rhere == id) rhere = 0; }   /* the host does not have this file */
EXPORT int core_real_blocks(void) { return rl.n; }                 /* the blocks of one piece */
EXPORT int core_real_need(void) {            /* the number of the block in the file where the next piece starts, -1 = the synth needs nothing now */
  if (!rhere || rhere != real_id()) return -1;
  for (int c = 0; c < CH; c++) if (rt[c].up && (uint32_t)(rt[c].q >> 32) != rpos) return -1;   /* the sound from the place before still gets silent */
  const int k = RROOM / rl.n; const uint32_t a = rpos / RLEN;
  for (uint32_t p = a; p < a + (uint32_t)k && p < rl.pieces; p++) if (rhas[p % (uint32_t)k] != (int32_t)p) { rhas[p % (uint32_t)k] = -1; return RHEAD + (int)p * rl.n; }
  return -1;
}
EXPORT void *core_real_slot(int b) { return rroom + (b - RHEAD) / rl.n % (RROOM / rl.n) * rl.n * (RBLOCK / 4); }   /* it goes here, and then: */
EXPORT void core_real_done(int b) { const int p = (b - RHEAD) / rl.n; KEEP_ORDER(); rhas[p % (RROOM / rl.n)] = p; }
EXPORT int core_real_state(void) { const uint32_t id = real_id(); return !id ? 0 : id == rhere ? 1 | rl.mask << 4 | rnow << 8 | rgo << 12 : id == rnone ? 2 : 3; }   /* 0 = no recording, 1 = it is there, 2 = the host does not have it, 3 = it comes; the sounds that have one, and those that play it now */

static void channel(int c) {
  Chan *k = &C[c]; const Sound *s = snd_of(c); const int dr = SOUND(c) == DRUMS;
  int any = 0; if (k->drum != dr) { k->drum = (uint8_t)dr; for (int i = 0; i < NV; i++) if (k->v[i].stage != 1 || !dr) { k->v[i].stage = 0; k->v[i].amp = 0; } }   /* notes and drums use the voices in different ways */
  for (int i = 0; i < NV; i++) any |= k->v[i].stage;
  float vol = (float)P[c][P_VOL] * .001f; vol *= vol;
  float gd = vol - k->g; k->g += gd * (absf(gd) > .12f ? .012f : .05f);
  const int out = outs >> c & 1, off = OFF(c) && !out; k->on = any != 0; const int real = rnow >> c & 1; if (real || rt[c].up) { real_sound(c, k->g * .70f * rl.gain[c]); k->idle = 0; }
  if (!any) { if (k->idle > 40) return; k->idle++; } else k->idle = 0;
  const float nf0 = k->nf, nf1 = clampf(nf0 + (!out && (c == VOICE_CH && rfill ? rlead : real) ? -.125f : .125f), 0.f, 1.f); k->nf = nf1; const int quiet = nf0 + nf1 <= 0.f, calm = quiet && k->calm > 40; k->calm = (uint8_t)(!quiet ? 0 : calm ? k->calm : k->calm + 1);   /* while the recording plays, the notes go on without sound, for the display, and so that they are there when a person wants them back */
  int32_t key = P[c][P_TONE] | P[c][P_SOUND] << 10 | off << 15 | 1 << 18 | mineNo << 19 | (dr ? P[c][P_CHORD] / 3 << 16 : 0);
  if (key != k->key) {
    float tone = (float)P[c][P_TONE] * .001f - .5f, len = exp2x(tone * 2.6f);
    k->key = key; k->tn4 = tone * 4.f; k->xs = s->idx * exp2x(tone * 2.4f) * 131072.f;
    k->dk = coef(s->dec * len * .333f); k->rk = coef(off ? .03f : s->rel * .333f * (len > 1.f ? len : .6f + .4f * len));
    if (dr) {
      const Kit *q = kit_of(c); const float z = .333f * exp2x(tone * 1.8f), t[8] = { q->kLen * z, q->kFallT, q->kKnockT, q->sBodyT * z, q->sNoiseT * z, q->hLen * z, q->cLen * z, .012f };
      for (int i = 0; i < 8; i++) k->len[i] = coef(off && t[i] > .01f ? .01f : t[i]);
    }
    k->xk = s->fm ? coef(s->idxDec * len) : 0.f; k->ck = coef(s->cutDec * len); k->ak = coef(s->cutAtk + .0007f);
  }
  if (!calm) for (int i = 0; i < BLK; i++) vb[i] = 0;
  const float lv = s->level * 536870912.f;                                         /* twice the size: play_add halves it */
  if (dr) { if (quiet) for (int i = 0; i < NV; i++) k->v[i].stage = 0; else drums(c, s->level); }
  else for (int i = 0; i < NV; i++) {
    Voice *v = &k->v[i]; if (!v->stage) continue;
    float a0 = v->amp;
    if (v->gate && v->stage < 3 && --v->gate == 0) v->stage = 3;
    if (ease) { if (v->stage == 3) v->amp *= .85f; else if (i > NV - ease && P[c][P_MODE] == M_CHORD) v->stage = 3; }
    if (v->stage == 1) { float at = s->atk, gs = (float)v->gate / blkRate * .6f; if (at > gs && gs > .004f) at = gs; v->amp += 1.f / (at * blkRate + 1.f); if (v->amp >= 1.f) { v->amp = 1.f; v->stage = 2; } }
    else if (v->stage == 2) v->amp += (s->sus - v->amp) * k->dk;
    else v->amp -= v->amp * k->rk;
    if (v->stage != 1 && v->amp < .0004f) { if (v->stage == 3 || s->sus == 0.f) { v->amp = 0; v->stage = 0; } }
    if (quiet) continue;
    int32_t a = (int32_t)(a0 * v->vel * lv), da = (int32_t)((v->amp - a0) * v->vel * lv * (1.f / BLK));
    if (s->fm) {
      v->fenv += (s->idxSus - v->fenv) * k->xk; float x0 = v->idx; v->idx += (v->fenv - x0) * .45f;
      float g = k->xs * (.55f + .45f * v->vel); if (v->mip > 2) g *= v->mip == 3 ? .75f : v->mip == 4 ? .5f : .3f;
      v_fm(v, s->sh, a, da, (int32_t)(x0 * g), (int32_t)((v->idx - x0) * g * (1.f / BLK))); nFm++;
    } else { v_table(v, wave_of(s->wave, v->mip), a, da); nTab++; }
  }
  if (!quiet && nf0 + nf1 < 2.f) { float f = nf0; const float df = (nf1 - nf0) * (1.f / BLK); for (int i = 0; i < BLK; i++) { vb[i] = (int32_t)((float)vb[i] * f); f += df; } }
  if (easy && (dirtG[c] > 0.f || crush[c])) dirt(dirtG[c], crush[c]);
  if (k->feT > 0) { k->fe += (1.02f - k->fe) * k->ak; if (k->fe >= 1.f) { k->fe = 1.f; k->feT = 0; } } else k->fe -= k->fe * k->ck;
  float o = clampf(s->cut + (dr ? 0.f : (float)((out ? keyMid[c] : base_note(c)) - 60) * (.35f / 12.f)) + k->tn4 + s->cutEnv * k->fe, -3.5f, 3.75f);
  k->cutS += (o - k->cutS) * .5f;
  if (calm) { k->ic1 = k->ic2 = 0; return; }   /* after 40 blocks, the filter has no sound any more */
  float w = 3.14159265f * 1000.f / sr * exp2x(k->cutS), w2 = w * w, g = w * (1.f + w2 * (.33333f + w2 * .13333f));
  float r = 2.f - 1.75f * s->res, a1 = 1.f / (1.f + g * (g + r)), a2 = g * a1, a3 = g * a2;
  const float pan = dr ? 0.f : PAN[c];
  const float kg = easy && c ? k->g * duck : k->g; float gm = kg * .70f, gs = kg * pan, gc = kg * s->cho * .5f, ge = kg * s->echo * .5f;
  if (pan == 0.f) {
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
  if (!fired && stepPh >= thr) wind_tick();
  if (!fired && stepPh >= thr && tape_over()) { stop(); if (tapeNow >= 0) { tapeAt = 0; tapeGo = -1; tape_load(); } event(E_END, 0); return; }
  if (!fired && stepPh >= thr) { fired = 1; if (playing && !step) { ver_tick(); if (still != stillAsk) still_now(); } tape_tick(); loops_now(); if (easy) easy_step(); fire(step); }
  for (int k = 1; k < 4; k++) if (!(partly >> k & 1) && stepPh >= part_ph(k)) { partly |= 1 << k; fire_part(k); }
  uint32_t old = stepPh; stepPh += stepInc; if (old >> 31 < stepPh >> 31) tones_next();
  if (stepPh < old) { step = (step + 1) & 15; stepAbs++; fired = partly = 0; }
  take_tick(); drum_tick();
}
static void wind_hold(void) {                /* in each block: does the rocker stay down? */
  if (wind) { if (!B[wind > 0 ? RUP : RDN].down || !playing || easy) wind = 0; return; }
  if (windId < 0 || easy || menu || func || heldT >= 0 || now - B[windId].t < blocks(.4f)) return;
  B[windId].used = 1; wind = windId == RUP ? 1 : -1; windT = now; windN = 0; windId = -1; if (!playing) start();
}
static void lights(void) {
  const int vers = !wind && !easy && !plain && !func && !menu && !rec && heldT < 0 && ((B[RUP].down && now - B[RUP].t > blocks(.25f)) || (B[RDN].down && now - B[RDN].t > blocks(.25f)));   /* the rocker is held: the buttons with more than one version are bright */
  for (int c = 0; c < CH; c++) {
    Chan *k = &C[c]; k->flash -= k->flash * .010f; k->sideFlash -= k->sideFlash * .008f;
    float v = OFF(c) && !(outs >> c & 1) ? 0.f : 34.f + 221.f * (rnow >> c & 1 && !OUT(c) ? k->env : k->flash);
    if (playing && G[G_TURN] && c != turn && v > 0) v = 14.f;
    padFlash[c] -= padFlash[c] * .012f;
    if (easy) v = (int32_t)(styleTill - now) > 0 ? (c == style ? 255.f : 0.f) : easy == E_YOU ? (int32_t)(meTill - now) > 0 ? (c == me ? 255.f : 0.f) : 20.f + 235.f * padFlash[c] : P[c][P_MUTE] ? 0.f : 24.f + 60.f * fpos[c] + 171.f * k->flash;
    else if (rec > 1 && !func) v = (int32_t)(drumShow - now) > 0 ? (c == drumC ? 255.f : 0.f) : 26.f + 229.f * padFlash[c];   /* first the channel, then the four drums */
    else if (c == take) v = step & 1 ? 0.f : 255.f;   /* it blinks: the channel is recorded */
    else if (func) v = 120.f; else if (menu) v = BUSY(c) ? 0.f : c == pickT || (PLACE(c) == song && HAS(c)) ? 255.f : HAS(c) ? 70.f : 0.f; else if (heldT == c) v = 255.f; else if (heldT >= 0) v *= .35f;
    if (vers) v = verT == c || (dataNow >= 0 && ver_has(&tapes[dataNow], c) & (ver_has(&tapes[dataNow], c) - 1)) ? 255.f : 20.f;
    if (nextSong == c && !func) v = now >> 8 & 1 ? 255.f : 0.f;
    led[c] = (uint8_t)v;
  }
  for (int i = 0; i < 4; i++) {
    float v = 0;
    int32_t sw = (int32_t)(sweepT - now);
    if ((int32_t)(shutT - now) > 0) v = (uint32_t)(shutT - now) * 4u / SHUT & 1 ? 255.f : 0.f;   /* locked: all four blink */
    else if (sw > 0) { int at = 3 - sw * 4 / (int32_t)(blocks(.32f) + 1); v = (sweepD > 0 ? i == at : 3 - i == at) ? 255.f : 0.f; }
    else if ((int32_t)(barTill - now) > 0 && barMax > 1) v = 255.f * clampf((float)(barVal + 1) * 4.f / (float)barMax - (float)i, 0.f, 1.f);
    else if (menu) v = i == bank ? 255.f : 12.f;   /* the bank */
    else if ((int32_t)(verTill - now) > 0 && !easy) { const int has = dataNow < 0 ? 1 : ver_has(&tapes[dataNow], verC), k = verGo[verC] >= 0 ? verGo[verC] : dataNow < 0 ? 0 : V_USE(&tapes[dataNow], verC); v = i == k ? 255.f : has >> i & 1 ? 40.f : 0.f; }   /* the versions of a sound, and the lowest light is the first one */
    else if (take >= 0 || (rec > 1 && playing && (drumGo || rec == 3))) v = i == step >> 2 ? 255.f : 10.f;      /* where the bar is: let go near its start */
    else if (rec > 1 && !playing) v = 60.f;
    else if (rec) v = step & 3 ? 0.f : step ? 110.f : 255.f;   /* the beat, to tap in time */
    else if (heldT >= 0) { Chan *k = &C[heldT]; if (k->chordHit ? i < k->chordHit : i == k->sideLv) v = 255.f * k->sideFlash; }
    else if (easy == E_YOU) v = playing && i == step >> 2 ? 0.f : 150.f;   /* you play: the lights are the other way round */
    else if (playing) v = i == step >> 2 ? 255.f - 48.f * (float)(step & 3) : 10.f;
    else v = i == 0 ? 60.f : 0.f;
    led[4 + i] = (uint8_t)v;
  }
}
EXPORT void core_render(int32_t *out, int n) {   /* interleaved left and right, 2^31 = full scale; n is a multiple of 32 */
  for (; n >= BLK; n -= BLK, out += 2 * BLK) {
    now++;
    for (int b = VDN; b <= VUP; b++) if (B[b].down && !locked && heldT < 0 && !func && !menu && now >= B[b].rep) { louder(b == VUP ? 1 : -1); B[b].rep = now + blocks(.09f); }
    menu_tick(); ver_hold(); wind_hold(); lock_hold();
#ifndef SP1
    core_work();
#endif
    if (outs && !playing) outs_rest();
    answers(); if (goPl > -2) song_here(); real_tick(); clock_tick(); tone_tick();
    for (int i = 0; i < BLK; i++) bm[i] = bd[i] = 0;
    for (int i = 0; i < HB; i++) ec[i] = ee[i] = 0;
    nTab = nFm = 0;
    if (easy) { if (duckHit) duckBy = 1.f; duck += (1.f - .01f * (float)STYLE[style].pump * duckBy - duck) * .28f; duckBy -= duckBy * coef(.12f); } duckHit = 0;
    for (int c = 0; c < CH; c++) channel(c);
    chorus(); echo(); space(); mixdown(out); lights(); wave_tick(); real_on();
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
EXPORT int32_t *core_more(void) {            /* songs (and the parts of a long song: how many << 8, which one << 16, and the one for the next bar + 1 << 24), tapping, tapped rhythms, loop numbers; the lengths of the loops, 8 bits for each lane; the recording: channel + 1, and its steps * 8. The second number: 0 = none, 1 = a rhythm, 2 and 3 = drums, 4 and 5 = the faders without a button; + 16 * (1 to 4) while a drum rolls: 8ths, 16ths, triplets, 32nds */
  static int32_t m[30]; int32_t v[24] = { menu, (latch ? 3 + latch : rec) | (rollD && rec > 1 ? (rollR + 1) << 4 : 0), (used >> bank * NSONG & 15) | (tapeNow < 0 ? 0 : (int32_t)tapes[tapeNow].d[1] << 8 | tapeAt << 16 | (tapeGo + 1) << 24), song, nextSong, saves, events, own[0], own[1], own[2], own[3], C[0].seed, C[1].seed, C[2].seed, C[3].seed, recNew };
  for (int c = 0; c < CH; c++) for (int l = 0; l < NL; l++) v[16 + c] |= (int32_t)((uint32_t)mv.len[c][l] << 8 * l);
  v[20] = rec == 2 && drumGo ? (drumC + 1) | (int)(heard_t() - drumU) << 3 : take < 0 ? 0 : (take + 1) | (int)(heard_t() - takeU) << 3; v[21] = moved;
  v[22] = easy | (easy == E_YOU ? me : easyLast) << 4 | style << 8 | (easy && B[FUNC].down && (B[FUNC].used || now - B[FUNC].t >= blocks(.35f))) << 12 | plain << 13 | loudest << 14 | offAfter << 16 | outs << 18; for (int c = 0; c < CH; c++) v[23] |= (int32_t)(part[c] << 4 * c | (awake[c] && fpos[c] < .04f) << (16 + c) | (uint32_t)pre[c] << (20 + 3 * c));   /* the band mode: which buttons, the player on the display, the style, Function is held; the simple controls; the loudest volume, and when it turns off; the sounds that get notes from outside; the part of each player, who plays with his fader down, and the last ready part */
  for (int i = 0; i < 24; i++) m[i] = v[i];
  m[24] = bank | (int)((stepAbs - loopBase) >> 4 & 7) << 4 | (wind != 0) << 7 | used << 8; m[25] = mine | (dataNow >= 0 ? 16 : 0) | locked << 5 | (tapeNow >= 0 ? tapes[tapeNow].end << 8 : 0); m[26] = song;   /* the bank, the bar in the loops (0 to 7), 1 = the song goes fast forward or back, and all filled places; the own sounds, 32 = locked, and the last step of the song; the place of the song */
  m[27] = dataNow < 0 ? 0 : (int32_t)(dataNo | (uint32_t)tapes[dataNow].row << 16);   /* another number after each change of the data of this song; another number for each row of parts */
  m[28] = 0; for (int c = 0; c < CH; c++) { const int k = dataNow < 0 ? 0 : V_USE(&tapes[dataNow], c); m[28] = (int32_t)((uint32_t)m[28] | (uint32_t)(k | (verGo[c] < 0 ? k : verGo[c]) << 2 | (dataNow < 0 ? 1 : ver_has(&tapes[dataNow], c)) << 4) << 8 * c); }   /* for each channel: its version, the one for the next bar, and one bit for each version */
  m[29] = core_real_state();
  return m;
}
EXPORT int16_t *core_moves(void) { return &mv.len[0][0]; }              /* the loops, 264 numbers; write before core_apply */
EXPORT void core_version(int c, int what) {  /* what: 0 to 3 = this version, 4 = the next one, 5 = the one before, 6 = one more, 7 = the present one goes away, 8 = the recording, 9 = the synth again */
  c &= 3; if (easy || take >= 0 || rec > 1) return;
  if (what > 7) { if (real_has(c)) { P[c][P_MUTE] = what == 8 ? 0 : 2; if (what == 8) real_back(); } return; }
  if (what < 4) { if (real_has(c)) P[c][P_MUTE] |= 2; ver_choose(c, what & 3); } else if (what < 6) ver_step(c, what == 4 ? 1 : -1); else if (what == 6) ver_new(c); else ver_off(c);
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
EXPORT void     core_levels(void) {         /* at power-on: the levels are where the faders are */
  for (int c = 0; c < CH; c++) { const int32_t v = (int32_t)(fpos[c] * 1000.f + .5f); if (easy) { away.p[c][P_VOL] = (int16_t)v; easyAt[c] = fpos[c]; easy_set(c); } else P[c][P_VOL] = v; }
  layer_change();
}
EXPORT void     core_chance(uint32_t v) { rng ^= v; if (!rng) rng = 1; }
EXPORT int      core_down(void) { int m = 0; for (int i = 0; i < NB; i++) m |= B[i].down << i; return m; }
EXPORT void core_still(int mask) { stillAsk = mask & 15; if (!playing || !stillAsk) still_now(); }   /* see "still". 0 = all sounds play again, at once */
EXPORT void core_mark(void) { if (easy) core_easy(0, -1); uKey = -1; change(1); }   /* call before the host writes new settings, so that undo can take them back. They are for the normal mode */
static int limit(int i, int v) {
  static const int16_t hi[NP] = { 11, 6, 11, FREE, 1000, NS - 1, 2, 1, 4, 2, 3, 1000 };
  if (i == P_SOUND && v >= OWNS) return OWNS + clampi(v - OWNS, 0, NS - 1);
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
EXPORT void core_menu(void) { if (locked) return; if (plain) { if (!all_swap()) other_sounds(); } else if (rec) rec = 0; else menu_open(1); }
EXPORT int16_t *core_io(void) { return &io.p[0][0]; }                   /* one song: 48 channel settings, 7 global settings, song, all, 4 loop numbers, 4 tapped rhythms, 264 numbers for the loops */
EXPORT int core_slot_get(int n) { copy(&io, &slot[n & 3]); return HAS(n & 3); }
EXPORT void core_slot_put(int n) {
  n &= 3; for (int c = 0; c < CH; c++) for (int i = 0; i < NP; i++) io.p[c][i] = (int16_t)limit(i, io.p[c][i]);
  for (int i = 0; i < NG; i++) io.g[i] = (int16_t)glimit(i, io.g[i]);
  moves_fix(&io.m); io.song = (int16_t)PLACE(n); io.all = 0; copy(&slot[n], &io); used |= 1 << PLACE(n);
}
EXPORT void core_song_in(int n) { core_slot_put(n); saves++; savePl[n & 3] = (uint8_t)PLACE(n & 3); want[n & 3]++; }   /* the same, and save it */
EXPORT void core_apply(void) {               /* after the host has written params, globals or fader positions */
  easy = 0;
  for (int c = 0; c < CH; c++) { int32_t *p = P[c];
    for (int i = 0; i < NP; i++) p[i] = limit(i, p[i]);
    if (p[P_MODE] == M_RANDOM) reseed(c);
    build(c); arp_reset(c);
    for (int s = 0; s < 16; s++) hist[c][s][0] = hist[c][s][1] = hist[c][s][2] = hist[c][s][3] = -1;
  }
  for (int i = 0; i < NG; i++) G[i] = glimit(i, G[i]);
  take = -1; if (rec > 1) rec = 0;
  if (latch) { latch = 0; heldT = -1; }
  data_use(-1); tapeNow = tapeGo = -1; tapeOff = 0; moves_fix(&mv); moved++; loopBase = stepAbs & ~15u; loopNew = 1; for (int c = 0; c < CH; c++) freeC[c] = P[c][P_RHYTHM] == FREE;
  tempo(); loops_now(); layer_change();
}
/* a long song from the host: first core_apply() with its settings, then its numbers to core_tape(-1), then core_tape_in(). For a saved place: core_tape(0 to 3) and core_tape_slot() */
EXPORT uint16_t *core_tape(int n) { return tapes[n >= 0 ? n & 3 : spare()].d; }
EXPORT uint16_t *core_tape_new(int n) {      /* the same as core_tape(0 to 3), to write there. If this song plays now, it goes on from another place */
  n &= 3; data_away(n); tape_clear(&tapes[n]); return tapes[n].d;
}
EXPORT int core_tape_in(void) { int n = spare(); if (!tape_ok(tapes[n].d)) return 0; tapeIn = n; tape_id(&tapes[n], 1); tape_use(n); loops_now(); return 1; }
EXPORT int core_tape_slot(int n) { n &= 3; int k = tape_ok(tapes[n].d); if (!k) { tapes[n].id = 0; tapes[n].d[0] = 0; } else tape_id(&tapes[n], 1); return k; }
EXPORT int core_tape_id(int n) { return tapes[n & 3].id; }
EXPORT int core_tape_now(void) { return tapeNow < 0 ? 0 : tapes[tapeNow].row; }   /* another number for each long song, 0 = this is not one */
EXPORT int core_tape_size(int n) { n = n < 0 ? tapeNow : n & 3; return n < 0 || !tapes[n].id ? 0 : tape_ok(tapes[n].d); }
EXPORT const uint16_t *core_tape_data(void) { return tapes[tapeNow < 0 ? 0 : tapeNow].d; }
EXPORT int core_slot_read(int n, int16_t *out) { copy((Snap *)(void *)out, &slot[n & 3]); return HAS(n & 3); }   /* for another thread */
static void live_in(int mark) {              /* the settings in core_io play now, like a change of song */
  static Snap s; copy(&s, &io); if (mark) core_mark(); else if (easy) core_easy(0, -1);
  for (int c = 0; c < CH; c++) { for (int i = 0; i < NP; i++) P[c][i] = s.p[c][i]; own[c] = s.own[c]; release(c); }
  for (int i = 0; i < NG; i++) if (i != G_MASTER) G[i] = s.g[i];
  copy_moves(&mv, &s.m); core_apply(); for (int c = 0; c < CH; c++) core_seed(c, s.seed[c]);
  song = -1;
}
EXPORT void core_live(void) { live_in(1); }
/* ---------- songs as rows of numbers, see obj_make() ---------- */
static void values_in(const uint16_t *d, int len) {   /* some settings, each one as its place and its value: 0 to 47 = the four channels, 48 to 54 = the full song */
  static Snap v; keep(&v); for (int i = 0; i + 1 < len; i += 2) { const int k = d[i], x = (int16_t)d[i + 1]; if (k < CH * NP) v.p[k / NP][k % NP] = (int16_t)limit(k % NP, x); else if (k < CH * NP + NG) v.g[k - CH * NP] = (int16_t)glimit(k - CH * NP, x); }
  const int key = uKey; restore(&v, 0); uKey = key; core_volume(v.g[G_MASTER]);
  for (int c = 0; c < CH; c++) { P[c][P_VOL] = v.p[c][P_VOL]; if (P[c][P_MUTE] != v.p[c][P_MUTE]) { P[c][P_MUTE] = v.p[c][P_MUTE]; if (OFF(c)) release(c); } }
}
static int row_new(const uint16_t *d, int len) {   /* the page has found better notes for the present song. It has the same parts, and the music goes on. The person has changed nothing, so undo keeps them */
  if (tapeNow < 0 || easy || take >= 0 || rec > 1 || len < 3 || len > NTAPE || d[1] != tapes[tapeNow].d[1] || tape_ok(d) != len) return 0;   /* d is in a buffer with OBJ numbers */
  uint16_t *q = tapes[data_mine()].d; for (int i = 0; i < NTAPE; i++) q[i] = i < len ? d[i] : 0;
  data_new(); tape_load(); loops_now(); return 1;
}
static int obj_add(const uint16_t *o, int n) {   /* pieces without all settings change only these things of the present song, and the music goes on. So the page can try another sound */
  if (n > 2 && o[0] == O_ROW) return o[1] == n - 2 && row_new(o + 2, n - 2);
  int i = 0, any = 0, ver = 0; while (i + 2 <= n && o[i]) { const int kind = o[i], len = o[i + 1]; if (len > n - i - 2 || !((kind >= O_SOUND && kind <= O_VERSION) || kind == O_REAL)) return 0; ver |= kind == O_VERSION; i += 2 + len; }
  if (!i || easy) return 0;
  if (ver) { int ok = 1; if (take >= 0 || rec > 1) return 0; uKey = -1; change(0); for (i = 0; i + 2 <= n && o[i]; i += 2 + o[i + 1]) if (o[i] == O_VERSION) ok &= ver_add(o + i + 2, o[i + 1]); else if (o[i] == O_VALUES) values_in(o + i + 2, o[i + 1]); return ok; }   /* new versions, and with them single settings, for example the tempo */
  const int at = uPos, was = dataNow; int k = was, data = 0; moving(51); change(0);
  for (i = 0; i + 2 <= n && o[i]; i += 2 + o[i + 1]) if (o[i] == O_VALUES) values_in(o + i + 2, o[i + 1]); else data = 1;
  if (!data) return 1;
  if (was < NSONG || at != uPos) {           /* a new change: the data before it stays where it is, so that undo can bring it back */
    k = spare(); if (was < 0) tape_clear(&tapes[k]); else tape_same(&tapes[k], &tapes[was]);
    tape_id(&tapes[k], was < 0); tapeIn = k; if (tapeNow >= 0) tapeNow = k;
  } else data_new();                         /* fast choices are one change for undo, but the page must see each of them */
  for (i = 0; i + 2 <= n && o[i]; i += 2 + o[i + 1]) {
    const int len = o[i + 1]; const uint16_t *d = o + i + 2; piece_in(&tapes[k], o[i], len, d);
    if (o[i] != O_SOUND || len < 2 || (d[0] & 255) >= CH || d[0] >> 8 > 1) continue;
    const int c = d[0] & 255, drums = SOUND(c) == DRUMS, b = d[0] >> 8 ? DRUMS : clampi((int16_t)d[1], 0, NS - 1); P[c][P_SOUND] = len > 2 ? OWNS + b : b; if ((b == DRUMS) != drums) hist_off(c); any |= 1 << c; synth_now(c);   /* without numbers: a built-in sound. The person wants to hear it, so the notes play and not the recording */
  }
  data_use(k); for (int c = 0; c < CH; c++) if (any >> c & 1) { sel = c; if (playing) edited(c, 1); }
  return 1;
}
EXPORT int core_obj_now(const uint16_t *o, int n, int mark) {   /* play this song now; mark: undo takes it back. 0 = it is not a song */
  int set = 0; for (int i = 0; i + 2 <= n && o[i]; i += 2 + o[i + 1]) set |= o[i] == O_SET;
  if (!set) return obj_add(o, n);
  const int k = spare(); Tape *t = &tapes[k]; if (!obj_read(o, n, &io, t)) { t->id = 0; return 0; }
  live_in(mark); if (tape_any(t)) { tape_id(t, 1); tapeIn = k; tape_use(k); loops_now(); }
  return 1;
}
EXPORT int core_obj_get(int n, uint16_t *o) {   /* a song in the RAM, 0 to 3, or the present one, -1. Returns its length, 0 = there is none */
  if (n >= 0) return HAS(n) && !BUSY(n) ? obj_make(o, &slot[n], &tapes[n], tapes[n].off, tapes[n].up) : 0;
  if (easy) copy(&io, &away); else keep(&io);
  io.all = 0; return obj_make(o, &io, dataNow >= 0 ? &tapes[dataNow] : &NONE, tapeOff, ups());
}
#ifndef SP1
EXPORT uint16_t *core_obj(void) { return obj; }   /* the page writes its songs here, and gets them here */
#endif
EXPORT int core_waits(void) { int m = 0; for (int n = 0; n < NSONG; n++) m |= BUSY(n) << n; return m; }   /* the places in the RAM that wait for a song, after a change of the bank */
EXPORT int core_obj_slot(int n, const uint16_t *o, int len) {   /* the page gives a song of the present bank, or nothing (len = 0) */
  n &= 3; data_away(n); tapes[n].id = 0; const int ok = len > 0 && obj_read(o, len, &slot[n], &tapes[n]); loadGood[n] = (uint8_t)ok; loadDid[n] = loadWant[n]; if (!ok) { tape_clear(&tapes[n]); used &= ~(1 << PLACE(n)); return 0; }
  slot[n].song = (int16_t)PLACE(n); if (tape_any(&tapes[n])) tape_id(&tapes[n], 1); used |= 1 << PLACE(n); return 1;
}
EXPORT void core_used(int m) { const int here = 15 << bank * NSONG; used = (used & here) | (m & 0xFFFF & ~here); }   /* the page says which places of the other banks have a song */
EXPORT void core_clear(int k) { clear_place(k & (NPL - 1)); }
EXPORT void core_place_new(int k) {          /* the slow side has a new song for this place, see core_place_put() */
  k &= NPL - 1; used |= 1 << k; saves++; if (k / NSONG != bank) return;
  const int n = k % NSONG; data_away(n); tapes[n].id = 0; loadWant[n]++;
}
#ifndef NOCHIP                               /* the slow side of the SP-1: only for the thread that also calls core_work() */
EXPORT int core_place_put(int k, const uint16_t *o, int n) { if (k < 0 || k >= NPL || n < 1 || n > OBJ || !obj_read(o, n, &workS, &workT)) return 0; return pool_put(k, o, n); }
EXPORT int core_place_get(int k, uint16_t *o) {   /* the full song, with the pieces for the page. Returns its length, 0 = there is none */
  if (k < 0 || k >= NPL || !obj_has(k)) return 0;
  if (objLen[k] > 0) return pool_get(objPage[k][0], objPage[k][1], o);
  return obj_load(k, &workS, &workT) ? obj_make(o, &workS, &workT, workT.off, workT.up) : 0;
}
EXPORT uint32_t core_changed(void) { const uint32_t m = poolNew; poolNew = 0; return m; }   /* one bit for each place that has another song now, or none */
EXPORT int core_place_info(int k, uint8_t *b, int16_t *set) {   /* what the page must know about a place: b = 1 filled + 2 long + 4 has an end + 8 own sounds + 16 has pieces for the page, the parts, the check number of the row of parts, the name. set = its settings */
  for (int i = 0; i < 6 + NNAME; i++) b[i] = 0;
  const int n = core_place_get(k, obj); if (!n) return 0;
  b[0] = 1;
  for (int i = 0; i + 2 <= n && obj[i]; i += 2 + obj[i + 1]) { const uint16_t *d = obj + i + 2; const int len = obj[i + 1];
    if (obj[i] == O_SET) for (int j = 0; j < BASE; j++) set[j] = (int16_t)(j < len ? d[j] : 0);
    if (obj[i] == O_ROW) { const uint32_t c = crc32(d, 2 * (unsigned)len); b[0] |= 2; b[1] = (uint8_t)d[1]; for (int j = 0; j < 4; j++) b[2 + j] = (uint8_t)(c >> 8 * j); }
    if (obj[i] == O_END) b[0] |= 4;
    if (obj[i] == O_SOUND || obj[i] == O_WAVE) b[0] |= 8;
    if (obj[i] >= O_PAGE) b[0] |= 16;
    if (obj[i] == O_NAME) for (int j = 0; j < NNAME && j / 2 < len; j++) b[6 + j] = (uint8_t)(d[j / 2] >> 8 * (j & 1)); }
  return 1;
}
#include "samples.h"                         /* made by samples.py */
EXPORT void core_give(void) {                /* after core_boot(), and before the first sound */
  if (given) return;
  given = 1; for (int i = 0; i < NSAMPLES; i++) { const int k = NPL - NSAMPLES + i; if (!obj_has(k) && pool_put(k, SAMPLES + SAMPLE_AT[i], SAMPLE_AT[i + 1] - SAMPLE_AT[i])) used |= 1 << k; }
}
EXPORT void core_off(void) {                 /* call before the power goes off. In the band mode, the song of the normal mode is the one to keep */
  static Snap s; int16_t *const a = &s.p[0][0]; if (easy) copy(&s, &away); else keep(&s);
  s.all = (int16_t)(catchMode | !plain << 1 | given << 2 | loudest << 3 | offAfter << 5 | wish << 7); { const Tape *t = dataNow >= 0 ? &tapes[dataNow] : &NONE; const int n = obj_more(obj, obj_make(obj, &s, t, tapeOff, ups()), t->from); if (!pool_same(NPL, obj, n)) pool_put(NPL, obj, n); }
  const int16_t *e = core_easy_keep(); int any = 0, was = 0; if (where[5] >= 0) get(where[5], &s);
  for (int i = 0; i < NKEEP; i++) { any |= e[i]; was |= where[5] < 0 || a[i] != e[i]; }
  if (!(where[5] < 0 ? any : was)) return;   /* nothing new */
  for (unsigned i = 0; i < sizeof(Snap) / 2; i++) a[i] = i < NKEEP ? e[i] : 0;
  store(5, &s, 0);
}
EXPORT int core_boot(void) {                 /* call one time at power-on, after core_init: read the songs and the last settings */
#ifdef SP1
  plain = 1;                                 /* a new SP-1, or one with an older version before */
#endif
  Snap *const s = &workS; used = bank = 0; scan(); tpage_scan(); pool_scan(); for (int k = 0; k < NPL; k++) if (obj_has(k)) used |= 1 << k;
  for (int n = 0; n < NSONG; n++) loadWant[n]++;
  core_work(); answers(); toWipe = 1; int all = 0;
  if (objLen[NPL] > 0) { const int n = pool_get(objPage[NPL][0], objPage[NPL][1], obj); if (!obj_read(obj, n, s, &workT)) return used; workT.from = objSeq[NPL]; if (obj[0] == O_SET && obj[1] > CH * NP + NG + 1) all = obj[2 + CH * NP + NG + 1]; }
  else { if (where[4] < 0) return used; get(where[4], s); all = s->all; tape_clear(&workT); tpage_get(rec_at(where[4])->tag, workT.d); }
  for (int c = 0; c < CH; c++) { for (int i = 0; i < NP; i++) P[c][i] = s->p[c][i]; own[c] = s->own[c]; }
  for (int i = 0; i < NG; i++) G[i] = s->g[i];
  catchMode = all & 1; plain = !(all >> 1 & 1); given = all >> 2 & 1; core_option(1, all >> 3 & 3); core_option(2, all >> 5 & 3); wish = (uint16_t)(all >> 7 & 511); copy_moves(&mv, &s->m);
  core_apply(); for (int c = 0; c < CH; c++) core_seed(c, s->seed[c]);
  if (tape_any(&workT)) { const int k = spare(); tape_same(&tapes[k], &workT); tape_id(&tapes[k], 1); tapeIn = k; tape_use(k); loops_now(); }
  if (where[5] >= 0) { get(where[5], s); core_easy_back(&s->p[0][0]); }
  return used;
}
#endif
#ifndef SP1
/* For the display: the next n steps, without sound. The notes are in core_hist() then. The host must copy all memory before this and put it back after it, so the page can do this, and the SP-1 cannot */
EXPORT int core_ahead(int n) {
  if (!playing) return 0;
  for (;; n--) {
    if (!fired) { if (tape_over()) return 1; fired = 1; if (!step) ver_tick(); tape_tick(); loops_now(); if (easy) easy_step(); fire(step); }
    for (int k = 1; k < 4; k++) if (!(partly >> k & 1)) { partly |= 1 << k; fire_part(k); }
    if (n <= 0) return 1;
    step = (step + 1) & 15; stepAbs++; stepPh = 0; fired = partly = 0;
  }
}
#ifndef NOCHIP
/* for tests: the copy of the chip, a power cut, and a save without the buttons */
EXPORT uint32_t *core_chip(void) { return chip + LOGW; }      /* the log */
EXPORT uint32_t *core_chip_old(void) { return chip + POOL * PW; }   /* all pages of the older versions: the long songs, and then the log */
EXPORT uint32_t *core_chip_all(void) { return chip; }
EXPORT int core_chip_pages(void) { return POOL; }
EXPORT int core_data(void) { return dataNow < 0 ? 0 : dataNo; }
EXPORT void core_cut(int n) { cut = n; }
EXPORT int core_save(int n) { n &= 3; save_song(n); core_work(); answers(); return good[n]; }
#endif
#endif
/* the first song: "Cold front". Its chords, its melody and one tone are loops of 4 and 8 bars. The page has the same numbers */
static const int16_t start_p[CH][NP] = {
  /* root oct chord rhythm tone sound mode dir shape rnd mute vol */
  {    5,    2,    1,    8,  500,    0,    2,    1,    0,    1,    0,  780 },
  {    5,    3,   10,    0,  430,    5,    0,    1,    0,    0,    0,  580 },
  {    5,    3,    5,   11,  336,    1,    2,    1,    0,    1,    0,  520 },
  {    0,    5,    0,   12,  540,    3,    2,    1,    0,    1,    0,  740 } };
static const int16_t start_g[NG] = { 116, 0, 380, 430, 0, 13, 0 };
static const uint16_t start_own[CH] = { 0, 0, 0, 1097 }, start_seed[CH] = { 30113, 1, 9244, 525 };
static const Moves start_m = { { { 64, 0, 0, 0 }, { 64, 64, 0, 0 }, { 0, 64, 0, 128 }, { 128, 0, 128, 0 } }, { 4, 7, 5, 30 }, {
    17, 8205, 16394, 24588,
    29, 138, 8229, 8326, 16418, 16519, 24612,
    133, 426, 16515, 24706, 33228,
    48, 268, 1589, 3127, 5176, 9783, 11317, 13360, 16433, 17973, 19511, 21560, 24631, 24833, 28723, 32816, 33036, 34357, 35895, 37944, 42554, 44088, 46133, 49210, 50744, 52277, 54321, 57395, 57601, 61486, } };
static void first_song(void) {
  int16_t *a = &io.p[0][0]; for (unsigned i = 0; i < sizeof(Snap) / 2; i++) a[i] = 0;
  for (int c = 0; c < CH; c++) { for (int i = 0; i < NP; i++) io.p[c][i] = start_p[c][i]; io.own[c] = start_own[c]; io.seed[c] = start_seed[c]; }
  for (int i = 0; i < NG; i++) io.g[i] = start_g[i];
  copy_moves(&io.m, &start_m); live_in(1); event(E_PLAIN, 0);
}
EXPORT void core_init(float rate) {
  sr = rate; blkRate = rate / (float)BLK;
#if !defined(SP1) && !defined(NOCHIP)
  for (unsigned i = 0; i < sizeof(chip) / 4; i++) chip[i] = 0xFFFFFFFFu;
  pool_scan();
#endif
  make_tables(); make_filters();
  for (int c = 0; c < CH; c++) { own[c] = start_own[c]; for (int i = 0; i < NP; i++) P[c][i] = start_p[c][i]; }
  for (int i = 0; i < NG; i++) G[i] = start_g[i];
  for (int c = 0; c < CH; c++) { fpos[c] = (float)P[c][P_VOL] / 1000.f; C[c].cutS = 0; C[c].nf = 1.f; }
  real_init();
  heldT = -1; sel = 3; copy_moves(&mv, &start_m); core_apply(); for (int c = 0; c < CH; c++) core_seed(c, start_seed[c]);
}
