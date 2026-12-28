/* Finds the notes in a recording. This is the network of Basic Pitch (Copyright 2022 Spotify AB, Apache License 2.0), written again in plain C:
   a constant-Q spectrum with 36 bins in each octave, the same spectrum moved by the first overtones, and six small convolutions.
   In: 43,844 samples at 22,050 Hz. Out: 172 frames (one each 256 samples) with 88 notes from A0, once for "this note sounds" and once for "it starts here". */
#include "weights.h"
#ifdef __wasm__
#define EXPORT __attribute__((visibility("default")))
__attribute__((import_module("m"), import_name("log"))) double log(double); __attribute__((import_module("m"), import_name("exp"))) double exp(double);
static float sqrtf_(float x) { return __builtin_sqrtf(x); }
void *memset(void *d, int c, __SIZE_TYPE__ n) { unsigned char *p = d; while (n--) *p++ = (unsigned char)c; return d; }
void *memcpy(void *d, const void *s, __SIZE_TYPE__ n) { unsigned char *p = d; const unsigned char *q = s; while (n--) *p++ = *q++; return d; }
#else
#include <math.h>
#include <string.h>
#define EXPORT
#define sqrtf_ sqrtf
#endif
enum { NS = 43844, NT = 172, NF = 309, NC = 264, NK = 88 };
static float in[NS], note[NT * NK], onset[NT * NK], contour[NT * NC], wf[36100]; static int ready;
static float *W_RE, *W_IM, *W_LOW, *W_LEN, *W1, *B1, *W2, *B2, *W3, *B3, *W4, *B4, *W5, *B5, *W6, *B6;
static void init(void) {
  if (ready) return; ready = 1; float *p = wf;
#define T(name, dst) do { dst = p; for (unsigned i = 0; i < sizeof(name) / 2; i++) *p++ = name[i] * name##_S; } while (0)
  T(CQ_RE, W_RE); T(CQ_IM, W_IM); T(LOW, W_LOW); T(LEN, W_LEN); T(C1, W1); T(C1B, B1); T(C2, W2); T(C2B, B2); T(C3, W3); T(C3B, B3); T(C4, W4); T(C4B, B4); T(C5, W5); T(C5B, B5); T(C6, W6); T(C6B, B6);
}
static float dot(const float *a, const float *b, int n) { float s[8] = { 0 }; int i = 0; for (; i + 8 <= n; i += 8) for (int k = 0; k < 8; k++) s[k] += a[i + k] * b[i + k]; float r = 0; for (int k = 0; k < 8; k++) r += s[k]; for (; i < n; i++) r += a[i] * b[i]; return r; }
static float raw[NT * NF], cq[NT * NF], pad[NS + 512], cur[NS + 512], nxt[NS + 512];
static void spectrum(void) {
  memcpy(cur, in, sizeof(in)); int n = NS, stride = 256;
  for (int o = 0; o < 9; o++) {
    for (int i = 0; i < 128; i++) { pad[i] = cur[128 - i]; pad[128 + n + i] = cur[n - 2 - i]; } memcpy(pad + 128, cur, (unsigned long)n * 4);
    const int at = 288 - 36 * o - 15;          /* the lowest octave is not complete: the first 15 bins are missing */
    for (int t = 0; t < NT; t++) for (int b = 0; b < 36; b++) { int f = at + b; if (f < 0) continue; const float *x = pad + t * stride; float r = dot(x, W_RE + 256 * b, 256), i = dot(x, W_IM + 256 * b, 256); cq[t * NF + f] = (r * r + i * i) * W_LEN[f] * W_LEN[f]; }
    if (o == 8) break;
    memset(pad, 0, 127 * 4); memcpy(pad + 127, cur, (unsigned long)n * 4); memset(pad + 127 + n, 0, 127 * 4); int m = (n + 254 - 256) / 2 + 1;
    for (int i = 0; i < m; i++) nxt[i] = dot(pad + 2 * i, W_LOW, 256);
    memcpy(cur, nxt, (unsigned long)m * 4); n = m; stride /= 2;
  }
  float lo = 1e30f, hi = -1e30f; for (int i = 0; i < NT * NF; i++) { float v = 4.342944622f * (float)log((double)cq[i] + 1.000000013351432e-10); cq[i] = raw[i] = v; if (v < lo) lo = v; if (v > hi) hi = v; }
  float k = hi > lo ? 1.f / (hi - lo) : 0.f; for (int i = 0; i < NT * NF; i++) cq[i] = (cq[i] - lo) * k * 2.480741024017334f - .8769183158874512f;
}
/* y += the sum of n rows, each with its weight. Eight rows at once, because loading and storing y costs more than the sum */
static void rows(float *restrict y, const float *const *p, const float *w, int n, int F) {
  int j = 0;
  for (; j + 8 <= n; j += 8) {
    const float *a = p[j], *b = p[j + 1], *c = p[j + 2], *d = p[j + 3], *e = p[j + 4], *f = p[j + 5], *g = p[j + 6], *h = p[j + 7]; const float A = w[j], B = w[j + 1], C = w[j + 2], D = w[j + 3], E = w[j + 4], G = w[j + 5], H = w[j + 6], I = w[j + 7];
    for (int i = 0; i < F; i++) y[i] += A * a[i] + B * b[i] + C * c[i] + D * d[i] + E * e[i] + G * f[i] + H * g[i] + I * h[i];
  }
  for (; j < n; j++) { const float *a = p[j], A = w[j]; for (int i = 0; i < F; i++) y[i] += A * a[i]; }
}
/* A convolution. a: ci pictures of T x fi numbers; o: co pictures of To x fo. The kernel has kt x kf numbers; dt: the distance of its rows in time; st and sf: every st-th time and every sf-th place; pt and pf: where it starts.
   w[c][i][u][v]. The input goes into a copy with zeros on both sides, and for sf = 3 into three copies with each third number */
#define EDGE 24
static float cp[24 * 320 * 3 * (45 + 2 * EDGE) + 64];   /* the largest: the second step of voice_run() */
static void conv(const float *a, int ci, int T, int fi, float *o, int co, int To, int fo, int kt, int kf, int dt, int st, int sf, int pt, int pf, const float *w, const float *b) {
  const int R = fi / sf + 2 * EDGE; static const float *ptr[1300]; static float wt[1300];
  for (int i = 0; i < ci; i++) for (int t = 0; t < T; t++) for (int q = 0; q < sf; q++) { float *d = cp + ((i * T + t) * sf + q) * R; const float *x = a + (i * T + t) * fi; for (int f = 0; f < R; f++) { int k = (f - EDGE) * sf + q; d[f] = k >= 0 && k < fi ? x[k] : 0.f; } }
  for (int t = 0; t < To; t++) {
    int n = 0; static int at[1300];
    for (int i = 0; i < ci; i++) for (int u = 0; u < kt; u++) { int ti = t * st + u * dt - pt; if (ti < 0 || ti >= T) continue; for (int v = 0; v < kf; v++) { int k = v - pf, q = ((k % sf) + sf) % sf; ptr[n] = cp + ((i * T + ti) * sf + q) * R + EDGE + (k - q) / sf; at[n++] = (i * kt + u) * kf + v; } }
    for (int c = 0; c < co; c++) { float *y = o + (c * To + t) * fo; const float *k = w + c * ci * kt * kf; for (int j = 0; j < n; j++) wt[j] = k[at[j]]; for (int f = 0; f < fo; f++) y[f] = b[c]; rows(y, ptr, wt, n, fo); }
  }
}
static void relu(float *a, int n) { for (int i = 0; i < n; i++) if (a[i] < 0.f) a[i] = 0.f; }
static void sigmoid(float *a, int n) { for (int i = 0; i < n; i++) a[i] = (float)(1. / (1. + exp(-(double)a[i]))); }
static float hs[8 * NT * NC], h1[8 * NT * NC], h2[33 * NT * NK];
EXPORT float *notes_in(void) { return in; }
EXPORT float *notes_note(void) { return note; }
EXPORT float *notes_onset(void) { return onset; }
EXPORT float *notes_contour(void) { return contour; }
EXPORT void notes_run(void) {
  static const int SH[8] = { -36, 0, 36, 57, 72, 84, 93, 101 }; init(); spectrum();
  for (int c = 0; c < 8; c++) for (int t = 0; t < NT; t++) for (int f = 0; f < NC; f++) { int q = f + SH[c]; hs[(c * NT + t) * NC + f] = q >= 0 && q < NF ? cq[t * NF + q] : 0.f; }
  conv(hs, 8, NT, NC, h1, 8, NT, NC, 3, 39, 1, 1, 1, 1, 19, W1, B1); relu(h1, 8 * NT * NC); conv(h1, 8, NT, NC, contour, 1, NT, NC, 5, 5, 1, 1, 1, 2, 2, W2, B2); sigmoid(contour, NT * NC);
  conv(contour, 1, NT, NC, h2, 32, NT, NK, 7, 7, 1, 1, 3, 3, 2, W3, B3); relu(h2, 32 * NT * NK); conv(h2, 32, NT, NK, note, 1, NT, NK, 7, 3, 1, 1, 1, 3, 1, W4, B4); sigmoid(note, NT * NK);
  memcpy(h2, note, sizeof(note)); conv(hs, 8, NT, NC, h2 + NT * NK, 32, NT, NK, 5, 5, 1, 1, 3, 2, 1, W5, B5); relu(h2 + NT * NK, 32 * NT * NK); conv(h2, 33, NT, NK, onset, 1, NT, NK, 3, 3, 1, 1, 1, 1, 1, W6, B6); sigmoid(onset, NT * NK);
}
EXPORT float *notes_raw(void) { return raw; }
EXPORT void notes_spectrum(void) { init(); spectrum(); }

/* ---------- who sings? A second network, made for this page: it sees the same spectrum, moved by the first overtones, and how wide each bin is in the stereo picture. It finds the note of the singer and of the instrument that leads.
   In: 640 frames (one each 512 samples), each with 279 numbers of the middle (from bin 20) and 192 of the side (from bin 56), in dB. Out: 320 frames with 45 notes from E2 and 6 numbers each, and 2 numbers for "nobody" */
enum { VT = 640, VH = 320, VF = 135, VK = 45, VN = 72550 };
static float vin[VT * 471], vw[VN], v0[12 * VT * VF], v1[24 * VH * VF], v2[48 * VH * VK], v3[32 * VH * VK], vout[VH * VK * 6 + VH * 2], g0[64 * VH], g1[24 * VH], g2[2 * VH], hh[6 * VH * VK];
EXPORT float *voice_in(void) { return vin; }
EXPORT float *voice_w(void) { return vw; }
EXPORT float *voice_out(void) { return vout; }
EXPORT void voice_run(void) {
  static const int OFF[9] = { -36, 0, 36, 57, 72, 84, 93, 101, 108 }, SO[3] = { 0, 36, 57 }; const float *w = vw;
#define TAKE(n) (w += (n), w - (n))
  for (int t = 0; t < VT; t++) { const float *m = vin + t * 471, *s = m + 279;
    for (int c = 0; c < 9; c++) for (int f = 0; f < VF; f++) v0[(c * VT + t) * VF + f] = (m[36 + OFF[c] + f] + 25.f) / 20.f;
    for (int c = 0; c < 3; c++) for (int f = 0; f < VF; f++) { float d = s[SO[c] + f] - m[36 + SO[c] + f]; v0[((9 + c) * VT + t) * VF + f] = (d < -30.f ? -30.f : d > 10.f ? 10.f : d) / 15.f + 1.f; } }
  { const float *k = TAKE(4 * 5 * 12 * 24), *b = TAKE(24); conv(v0, 12, VT, VF, v1, 24, VH, VF, 4, 5, 1, 2, 1, 1, 2, k, b); relu(v1, 24 * VH * VF); }
  { const float *k = TAKE(3 * 5 * 24 * 32), *b = TAKE(32), *p = TAKE(VK * 32); conv(v1, 24, VH, VF, v2, 32, VH, VK, 3, 5, 1, 1, 3, 1, 1, k, b); for (int c = 0; c < 32; c++) for (int t = 0; t < VH; t++) for (int f = 0; f < VK; f++) v2[(c * VH + t) * VK + f] += p[f * 32 + c]; relu(v2, 32 * VH * VK); }
#define ADD() do { relu(v3, 32 * VH * VK); for (int i = 0; i < 32 * VH * VK; i++) v2[i] += v3[i]; } while (0)
  { const float *k = TAKE(3 * 3 * 32 * 32), *b = TAKE(32); conv(v2, 32, VH, VK, v3, 32, VH, VK, 3, 3, 1, 1, 1, 1, 1, k, b); ADD(); }
  { const float *k = TAKE(25 * 32 * 16), *b = TAKE(16); conv(v2, 32, VH, VK, v2 + 32 * VH * VK, 16, VH, VK, 1, 25, 1, 1, 1, 0, 12, k, b); relu(v2 + 32 * VH * VK, 16 * VH * VK); }
  { const float *k = TAKE(3 * 3 * 48 * 32), *b = TAKE(32); conv(v2, 48, VH, VK, v3, 32, VH, VK, 3, 3, 1, 1, 1, 1, 1, k, b); ADD(); }
  for (int d = 2; d <= 16; d *= 2) { const float *k = TAKE(3 * 32 * 32), *b = TAKE(32); conv(v2, 32, VH, VK, v3, 32, VH, VK, 3, 1, d, 1, 1, d, 0, k, b); ADD(); }
  { const float *k = TAKE(32 * 6), *b = TAKE(6), *p = TAKE(VK * 6); conv(v2, 32, VH, VK, hh, 6, VH, VK, 1, 1, 1, 1, 1, 0, 0, k, b); for (int t = 0; t < VH; t++) for (int f = 0; f < VK; f++) for (int c = 0; c < 6; c++) vout[(t * VK + f) * 6 + c] = hh[(c * VH + t) * VK + f] + p[f * 6 + c]; }
  for (int c = 0; c < 32; c++) for (int t = 0; t < VH; t++) { const float *x = v2 + (c * VH + t) * VK; float m = x[0], s = 0; for (int f = 0; f < VK; f++) { s += x[f]; if (x[f] > m) m = x[f]; } g0[c * VH + t] = m; g0[(32 + c) * VH + t] = s / VK; }
  { const float *k = TAKE(3 * 64 * 24), *b = TAKE(24); conv(g0, 64, VH, 1, g1, 24, VH, 1, 3, 1, 1, 1, 1, 1, 0, k, b); relu(g1, 24 * VH); }
  { const float *k = TAKE(24 * 2), *b = TAKE(2); conv(g1, 24, VH, 1, g2, 2, VH, 1, 1, 1, 1, 1, 1, 0, 0, k, b); for (int t = 0; t < VH; t++) { vout[VH * VK * 6 + 2 * t] = g2[t]; vout[VH * VK * 6 + 2 * t + 1] = g2[VH + t]; } }
}

/* ---------- real sounds: the recording of one sound, packed for the SP-1 ----------
   See "real sounds" in core.c. The packing is that of QOA, the "Quite OK Audio Format" of Dominic Szablewski: each sample is guessed from the four samples before it with four weights that learn, and only the error stays, with 3 bits.
   For each group of 20 samples, the program tries all 16 sizes and takes the best one. */
enum { RL = 1240, RT = 32, RP = 512 };
static float rin[3 * RL + 2 * RT], rx[RL], rtab[(RP + 2) * RT];   /* one more row, because a place can be just below the next sample */
 static unsigned rout[128]; static int rq[16][8]; static struct { int h[4], w[4], last; } rs[4], *rn = rs;   /* for each part: the last four samples, the weights, the last size */
#define rh rn->h
#define rw rn->w
#define rlast rn->last
EXPORT float *real_in(void) { return rin; }
EXPORT float *real_x(void) { return rx; }
EXPORT float *real_table(void) { return rtab; }   /* 513 rows of 32 numbers: the filter between two samples */
EXPORT unsigned *real_out(void) { return rout; }
EXPORT void real_again(void) { rw[0] = rw[1] = 0; rw[2] = -8192; rw[3] = 16384; rlast = 0; }   /* the weights learn again from their start */
EXPORT void real_start(void) {
  static const int size[16] = { 1, 7, 21, 45, 84, 138, 211, 304, 421, 562, 731, 928, 1157, 1419, 1715, 2048 }, step[4] = { 3, 10, 18, 28 };   /* .75, 2.5, 4.5 and 7 times the size */
  for (int s = 0; s < 16; s++) for (int k = 0; k < 4; k++) { const int v = (size[s] * step[k] + 2) / 4; rq[s][2 * k] = v; rq[s][2 * k + 1] = -v; }
  for (int i = 0; i < 4; i++) rh[i] = 0;
  real_again();
}
EXPORT void real_track(int k) { rn = rs + (k & 3); }   /* from now on, this part */
EXPORT void real_take(double at, double step) {   /* rx: 1240 samples at other places of rin. Place 0 is rin[15] */
  for (int i = 0; i < RL; i++) { const int k = (int)at; const float f = (float)(at - k) * RP; const int r = (int)f; const float g = f - (float)r, *a = rtab + r * RT, *b = a + RT, *x = rin + k; float s = 0, t = 0; for (int j = 0; j < RT; j++) { s += x[j] * a[j]; t += x[j] * b[j]; } rx[i] = s + (t - s) * g; at += step; }
}
static int near16(int v) { return v < -32768 ? -32768 : v > 32767 ? 32767 : v; }
EXPORT float real_pack(float gain) {         /* rx goes into one block. Returns the sum of the squares of the errors, or -1: then real_again(), and this block once more */
  float all = 0; for (int i = 0; i < 2; i++) { rout[i] = (unsigned)(rh[2 * i] & 0xFFFF) | (unsigned)rh[2 * i + 1] << 16; rout[2 + i] = (unsigned)(rw[2 * i] & 0xFFFF) | (unsigned)rw[2 * i + 1] << 16; }
  for (int g = 0; g < RL / 20; g++) {
    int x[20], bh[4], bw[4], bs = 0; unsigned long long best = ~0ull; unsigned b0 = 0, b1 = 0; for (int i = 0; i < 20; i++) { const float v = rx[20 * g + i] * gain; x[i] = near16((int)(v < 0 ? v - .5f : v + .5f)); }
    for (int z = 0; z < 16; z++) {
      const int s = (z + rlast) & 15, *q = rq[s]; int h0 = rh[0], h1 = rh[1], h2 = rh[2], h3 = rh[3], w0 = rw[0], w1 = rw[1], w2 = rw[2], w3 = rw[3]; unsigned long long e = 0; unsigned c0 = 0, c1 = 0; int i = 0;
      for (; i < 20; i++) {
        const int p = (w0 * h0 + w1 * h1 + w2 * h2 + w3 * h3) >> 13, d = x[i] - p, m = d < 0 ? -d : d; int k = 2 * m < q[0] + q[2] ? 0 : 2 * m < q[2] + q[4] ? 2 : 2 * m < q[4] + q[6] ? 4 : 6; k |= d < 0;
        const int r = q[k], v = near16(p + r), n = r >> 4; const long long y = x[i] - v; e += (unsigned long long)(y * y); if (e >= best) break;
        w0 += h0 < 0 ? -n : n; w1 += h1 < 0 ? -n : n; w2 += h2 < 0 ? -n : n; w3 += h3 < 0 ? -n : n; h0 = h1; h1 = h2; h2 = h3; h3 = v; if (i < 10) c0 |= (unsigned)k << (2 + 3 * i); else c1 |= (unsigned)k << (3 * i - 28);
        const int a0 = w0 < 0 ? -w0 : w0, a1 = w1 < 0 ? -w1 : w1, a2 = w2 < 0 ? -w2 : w2, a3 = w3 < 0 ? -w3 : w3; if (a0 > 32767 || a1 > 32767 || a2 > 32767 || a3 > 32767 || a0 + a1 + a2 + a3 > 65535) break;   /* so they always fit into 16 bits, and the guess into 32 */
      }
      if (i < 20) continue;
      const double w = (double)w0 * w0 + (double)w1 * w1 + (double)w2 * w2 + (double)w3 * w3, over = w * (1. / 262144.) - 2303.; if (over > 0) { e += (unsigned long long)(over * over); if (e >= best) continue; }   /* large weights can get out of control */
      best = e; bs = s; b0 = c0 | (unsigned)(s & 3); b1 = c1 | (unsigned)(s >> 2); bh[0] = h0; bh[1] = h1; bh[2] = h2; bh[3] = h3; bw[0] = w0; bw[1] = w1; bw[2] = w2; bw[3] = w3;
    }
    if (best == ~0ull) return -1.f;          /* it cannot go on from here */
    rlast = bs; rout[4 + 2 * g] = b0; rout[5 + 2 * g] = b1; for (int i = 0; i < 4; i++) { rh[i] = bh[i]; rw[i] = bw[i]; } all += (float)best;
  }
  return all;
}
EXPORT void real_unpack(void) {              /* one block, from rout, goes to rx, as whole numbers of 16 bits */
  int h[4], w[4], n = 0; for (int i = 0; i < 4; i++) { h[i] = (short)(rout[i >> 1] >> 16 * (i & 1)); w[i] = (short)(rout[2 + (i >> 1)] >> 16 * (i & 1)); }
  for (int g = 0; g < RL / 20; g++) {
    const unsigned a = rout[4 + 2 * g], b = rout[5 + 2 * g]; const int *q = rq[(a & 3) | (b & 3) << 2];
    for (int i = 0; i < 20; i++) { const int r = q[(i < 10 ? a >> (2 + 3 * i) : b >> (3 * i - 28)) & 7], v = near16(((w[0] * h[0] + w[1] * h[1] + w[2] * h[2] + w[3] * h[3]) >> 13) + r), d = r >> 4; for (int k = 0; k < 4; k++) w[k] += h[k] < 0 ? -d : d; h[0] = h[1]; h[1] = h[2]; h[2] = h[3]; h[3] = v; rx[n++] = (float)v; }
  }
}
