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
static float cq[NT * NF], pad[NS + 512], cur[NS + 512], nxt[NS + 512];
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
  float lo = 1e30f, hi = -1e30f; for (int i = 0; i < NT * NF; i++) { float v = 4.342944622f * (float)log((double)cq[i] + 1.000000013351432e-10); cq[i] = v; if (v < lo) lo = v; if (v > hi) hi = v; }
  float k = hi > lo ? 1.f / (hi - lo) : 0.f; for (int i = 0; i < NT * NF; i++) cq[i] = (cq[i] - lo) * k * 2.480741024017334f - .8769183158874512f;
}
/* a: ci pictures of NT x fi numbers; o: co pictures of NT x fo; a kernel of kt x kf; every sf-th place in the second direction */
static float sp[3 * NT * 100];
static void conv(const float *a, int ci, int fi, float *o, int co, int fo, int kt, int kf, int sf, int pf, const float *w, const float *b) {
  const int pt = kt / 2;
  for (int c = 0; c < co; c++) for (int i = 0; i < NT * fo; i++) o[c * NT * fo + i] = b[c];
  for (int i = 0; i < ci; i++) {
    const float *x = a + i * NT * fi; const int g = sf == 3 ? 100 : 0;
    if (sf == 3) for (int p = 0; p < 3; p++) for (int t = 0; t < NT; t++) for (int f = 0; f < 100; f++) { int q = 3 * f + p - 6; sp[(p * NT + t) * 100 + f] = q >= 0 && q < fi ? x[t * fi + q] : 0.f; }
    for (int c = 0; c < co; c++) {
      const float *k = w + (c * ci + i) * kt * kf; float *y = o + c * NT * fo;
      for (int u = 0; u < kt; u++) for (int v = 0; v < kf; v++) {
        const float m = k[u * kf + v]; int d = v - pf, t0 = pt - u > 0 ? pt - u : 0, t1 = NT - (u - pt > 0 ? u - pt : 0);
        for (int t = t0; t < t1; t++) {
          float *q = y + t * fo;
          if (sf == 1) { int f0 = d < 0 ? -d : 0, f1 = fo - (d > 0 ? d : 0); const float *z = x + (t + u - pt) * fi + d; for (int f = f0; f < f1; f++) q[f] += m * z[f]; }
          else { int e = d + 6; const float *z = sp + ((e % 3) * NT + t + u - pt) * g + e / 3; for (int f = 0; f < fo; f++) q[f] += m * z[f]; }
        }
      }
    }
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
  conv(hs, 8, NC, h1, 8, NC, 3, 39, 1, 19, W1, B1); relu(h1, 8 * NT * NC); conv(h1, 8, NC, contour, 1, NC, 5, 5, 1, 2, W2, B2); sigmoid(contour, NT * NC);
  conv(contour, 1, NC, h2, 32, NK, 7, 7, 3, 2, W3, B3); relu(h2, 32 * NT * NK); conv(h2, 32, NK, note, 1, NK, 7, 3, 1, 1, W4, B4); sigmoid(note, NT * NK);
  memcpy(h2, note, sizeof(note)); conv(hs, 8, NC, h2 + NT * NK, 32, NK, 5, 5, 3, 1, W5, B5); relu(h2 + NT * NK, 32 * NT * NK); conv(h2, 33, NK, onset, 1, NK, 3, 3, 1, 1, W6, B6); sigmoid(onset, NT * NK);
}
