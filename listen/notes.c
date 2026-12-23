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
