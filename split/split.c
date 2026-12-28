/* Takes a song apart: drums, bass, the other instruments, and the voice.
   This is the network SCNet (Tong and others, "SCNet: Sparse Compression Network for Music Source Separation", 2024, MIT license), written again in plain C for the browser, with 7 bits for most numbers.
   In: 11 seconds of stereo sound, 44100 samples in one second. Out: the same time of one or more parts.
   All pictures are [frequency][time][channel]. Almost all work is one thing: rows of numbers times a matrix, see mul(). */
#include <wasm_simd128.h>
#define E __attribute__((visibility("default")))
typedef signed char i8; typedef unsigned char u8;
enum { T = 476, TF = 239, NF = 4096, HOP = 1024, BINS = 2049, NS = 486400, CHUNK = 64 };
static const int F1 = 616, F2 = 186, F3 = 57;
void *memcpy(void *d, const void *s, __SIZE_TYPE__ n) { u8 *p = d; const u8 *q = s; while (n--) *p++ = *q++; return d; }
void *memset(void *d, int c, __SIZE_TYPE__ n) { u8 *p = d; while (n--) *p++ = (u8)c; return d; }
#ifdef RELAX                                 /* 7 bits and the "dot" instruction of new processors */
typedef u8 Q;
#define QMAX 63.f
#define QZERO 64
#define FMA(a, b, c) wasm_f32x4_relaxed_madd(a, b, c)
#else                                        /* 13 bits, for browsers without it */
typedef short Q;
#define QMAX 4095.f
#define QZERO 0
#define FMA(a, b, c) wasm_f32x4_add(c, wasm_f32x4_mul(a, b))
#endif
#define V(x) wasm_f32x4_splat(x)
#define LD(p) wasm_v128_load(p)
#define ST(p, v) wasm_v128_store(p, v)
static inline v128_t vexp(v128_t x) {
  x = wasm_f32x4_pmin(wasm_f32x4_pmax(x, V(-87.f)), V(87.f)); const v128_t n = wasm_f32x4_nearest(wasm_f32x4_mul(x, V(1.44269504f))), r = FMA(n, V(-.693147181f), x);
  v128_t p = FMA(V(.00830f), r, V(.0416598f)); p = FMA(p, r, V(.16666f)); p = FMA(p, r, V(.5f)); p = FMA(p, r, V(1.f)); p = FMA(p, r, V(1.f));
  return wasm_f32x4_mul(p, wasm_i32x4_shl(wasm_i32x4_add(wasm_i32x4_trunc_sat_f32x4(n), wasm_i32x4_splat(127)), 23));
}
static inline v128_t vsig(v128_t x) { return wasm_f32x4_div(V(1.f), wasm_f32x4_add(V(1.f), vexp(wasm_f32x4_neg(x)))); }
static inline v128_t vtanh(v128_t x) { return wasm_f32x4_sub(V(1.f), wasm_f32x4_div(V(2.f), wasm_f32x4_add(V(1.f), vexp(wasm_f32x4_add(x, x))))); }
/* the same two curves for the memories, faster. The largest error is .0015 */
static inline v128_t ftanh(v128_t x) { x = wasm_f32x4_pmin(wasm_f32x4_pmax(x, V(-3.69f)), V(3.69f)); const v128_t y = wasm_f32x4_mul(x, x); return wasm_f32x4_div(wasm_f32x4_mul(x, FMA(wasm_f32x4_add(y, V(105.f)), y, V(945.f))), FMA(FMA(y, V(15.f), V(420.f)), y, V(945.f))); }
static inline v128_t fsig(v128_t x) { return FMA(ftanh(wasm_f32x4_mul(x, V(.5f))), V(.5f), V(.5f)); }
static inline v128_t vgelu(v128_t x) {       /* x times the share of a normal curve below x */
  const v128_t a = wasm_f32x4_abs(x), t = wasm_f32x4_div(V(1.f), FMA(a, V(.2316419f), V(1.f))); v128_t p = FMA(V(1.330274429f), t, V(-1.821255978f)); p = FMA(p, t, V(1.781477937f)); p = FMA(p, t, V(-.356563782f)); p = FMA(p, t, V(.31938153f)); p = wasm_f32x4_mul(p, t);
  p = wasm_f32x4_mul(p, wasm_f32x4_mul(V(.39894228f), vexp(wasm_f32x4_mul(V(-.5f), wasm_f32x4_mul(x, x)))));   /* above |x| */
  const v128_t up = wasm_f32x4_mul(x, wasm_f32x4_sub(V(1.f), p)), lo = wasm_f32x4_mul(x, p); return wasm_v128_bitselect(up, lo, wasm_f32x4_ge(x, V(0.f)));
}
/* ----- the numbers of the network ----- */
#define FILE_SIZE 10601920
static __attribute__((aligned(16))) u8 file[FILE_SIZE]; static const u8 *at; static int sums[120000], nsum;
typedef struct { const float *s; const i8 *w; const int *sum; int K, M, taps; } Mat;
static const float *take(int n) { const float *p = (const float *)(const void *)at; at += 4 * n; return p; }
static Mat mat(int M, int K, int taps) {      /* sum: what the zero of the whole numbers adds to each output, for each tap */
  Mat m; m.s = take(M); m.w = (const i8 *)at; at += M * K; m.K = K; m.M = M; m.taps = taps; m.sum = sums + nsum;
  for (int t = 0; t < taps; t++) for (int i = 0; i < M; i++) { int z = 0; const i8 *p = m.w + ((long)(i >> 2) * K + (long)t * (K / taps)) * 4 + 4 * (i & 3); for (int k = 0; k < K / taps; k += 4, p += 16) z += p[0] + p[1] + p[2] + p[3]; sums[nsum++] = z * QZERO; }
  return m;
}
static inline float hmax(v128_t v) { v = wasm_f32x4_pmax(v, wasm_i32x4_shuffle(v, v, 2, 3, 0, 1)); v = wasm_f32x4_pmax(v, wasm_i32x4_shuffle(v, v, 1, 0, 3, 2)); return wasm_f32x4_extract_lane(v, 0); }
static inline float hsum(v128_t v) { v = wasm_f32x4_add(v, wasm_i32x4_shuffle(v, v, 2, 3, 0, 1)); v = wasm_f32x4_add(v, wasm_i32x4_shuffle(v, v, 1, 0, 3, 2)); return wasm_f32x4_extract_lane(v, 0); }
static float top(const float *x, long n) { v128_t m = V(0.f); for (long i = 0; i < n; i += 4) m = wasm_f32x4_pmax(m, wasm_f32x4_abs(LD(x + i))); return hmax(m); }
static void whole(const float *x, long n, float scale, Q *q) {   /* n is a multiple of 8 */
  const v128_t k = V(1.f / scale);
#ifdef RELAX
  const v128_t z = wasm_i16x8_splat(QZERO);
  for (long i = 0; i < n; i += 8) { const v128_t a = wasm_i32x4_trunc_sat_f32x4(wasm_f32x4_nearest(wasm_f32x4_mul(LD(x + i), k))), b = wasm_i32x4_trunc_sat_f32x4(wasm_f32x4_nearest(wasm_f32x4_mul(LD(x + i + 4), k))); const v128_t c = wasm_i16x8_add(wasm_i16x8_narrow_i32x4(a, b), z); wasm_v128_store64_lane(q + i, wasm_u8x16_narrow_i16x8(c, c), 0); }
#else
  for (long i = 0; i < n; i += 8) ST(q + i, wasm_i16x8_narrow_i32x4(wasm_i32x4_trunc_sat_f32x4(wasm_f32x4_nearest(wasm_f32x4_mul(LD(x + i), k))), wasm_i32x4_trunc_sat_f32x4(wasm_f32x4_nearest(wasm_f32x4_mul(LD(x + i + 4), k)))));
#endif
}
static float small(const float *x, long n, Q *q) { float s = top(x, n) * (1.f / QMAX); if (s < 1e-20f) s = 1e-20f; whole(x, n, s, q); return s; }   /* numbers as whole numbers; returns the size of one step */
#ifdef RELAX
#define FAR (616L * 478 * 32 + 64)           /* the second plane is so far behind the first one */
static float finer(const float *x, long n, Q *q) {   /* 13 bits: 64 times the first plane and the second one */
  float s = top(x, n) * (1.f / 4031.f); if (s < 1e-20f) s = 1e-20f; const v128_t k = V(1.f / s), z = wasm_i16x8_splat(QZERO), h = wasm_i16x8_splat(32);
  for (long i = 0; i < n; i += 8) { const v128_t a = wasm_i16x8_narrow_i32x4(wasm_i32x4_trunc_sat_f32x4(wasm_f32x4_nearest(wasm_f32x4_mul(LD(x + i), k))), wasm_i32x4_trunc_sat_f32x4(wasm_f32x4_nearest(wasm_f32x4_mul(LD(x + i + 4), k)))), hi = wasm_i16x8_shr(wasm_i16x8_add(a, h), 6), lo = wasm_i16x8_sub(a, wasm_i16x8_shl(hi, 6)), p = wasm_i16x8_add(hi, z), q_ = wasm_i16x8_add(lo, z); wasm_v128_store64_lane(q + i, wasm_u8x16_narrow_i16x8(p, p), 0); wasm_v128_store64_lane(q + FAR + i, wasm_u8x16_narrow_i16x8(q_, q_), 0); }
  return s;
}
#else
#define FAR 0L
#define finer small
#endif
static void none(Q *q, int n) { for (int i = 0; i < n; i++) q[i] = QZERO; }
/* The inner loop: four rows of whole numbers (from one to the next: as) times the weights of eight outputs, w and v, or of four outputs, if v is 0. A function of its own, so that the browser can keep all its numbers in registers */
#define LOUD __attribute__((noinline))
#ifdef RELAX
#define DOT(c, w, s) c = wasm_i32x4_relaxed_dot_i8x16_i7x16_add(w, s, c)
LOUD static void dots(const i8 *w, const i8 *v, const Q *a0, long as, int K, v128_t *o) {
  const v128_t O = wasm_i32x4_splat(0); const Q *a1 = a0 + as, *a2 = a1 + as, *a3 = a2 + as; v128_t c0 = O, c1 = O, c2 = O, c3 = O, d0 = O, d1 = O, d2 = O, d3 = O;
  for (int k = 0; k < K; k += 4, w += 16, v += 16) {
    const v128_t x = LD(w), y = LD(v); { const v128_t s = wasm_v128_load32_splat(a0 + k); DOT(c0, x, s); DOT(d0, y, s); } { const v128_t s = wasm_v128_load32_splat(a1 + k); DOT(c1, x, s); DOT(d1, y, s); }
    { const v128_t s = wasm_v128_load32_splat(a2 + k); DOT(c2, x, s); DOT(d2, y, s); } { const v128_t s = wasm_v128_load32_splat(a3 + k); DOT(c3, x, s); DOT(d3, y, s); }
  }
  ST(o, c0); ST(o + 1, d0); ST(o + 2, c1); ST(o + 3, d1); ST(o + 4, c2); ST(o + 5, d2); ST(o + 6, c3); ST(o + 7, d3);
}
LOUD static void dots1(const i8 *w, const i8 *v, const Q *a, int K, v128_t *o) {   /* the same for one row */
  const v128_t O = wasm_i32x4_splat(0); v128_t c = O, d = O; for (int k = 0; k < K; k += 4) { const v128_t s = wasm_v128_load32_splat(a + k); DOT(c, LD(w + 4 * k), s); DOT(d, LD(v + 4 * k), s); } o[0] = c; o[1] = d;
}
#else
#define DOT(l, h, s) l = wasm_i32x4_add(l, wasm_i32x4_dot_i16x8(x, s)); h = wasm_i32x4_add(h, wasm_i32x4_dot_i16x8(y, s))
#define SUM(l, h) wasm_i32x4_add(wasm_i32x4_shuffle(l, h, 0, 2, 4, 6), wasm_i32x4_shuffle(l, h, 1, 3, 5, 7))
LOUD static void half_(const i8 *w, const Q *a0, long as, int K, v128_t *o) {
  const v128_t O = wasm_i32x4_splat(0); const Q *a1 = a0 + as, *a2 = a1 + as, *a3 = a2 + as; v128_t c0 = O, c1 = O, c2 = O, c3 = O, d0 = O, d1 = O, d2 = O, d3 = O;
  for (int k = 0; k < K; k += 4, w += 16) {
    const v128_t x = wasm_i16x8_load8x8(w), y = wasm_i16x8_load8x8(w + 8); { const v128_t s = wasm_v128_load64_splat(a0 + k); DOT(c0, d0, s); } { const v128_t s = wasm_v128_load64_splat(a1 + k); DOT(c1, d1, s); } { const v128_t s = wasm_v128_load64_splat(a2 + k); DOT(c2, d2, s); } { const v128_t s = wasm_v128_load64_splat(a3 + k); DOT(c3, d3, s); }
  }
  ST(o, SUM(c0, d0)); ST(o + 2, SUM(c1, d1)); ST(o + 4, SUM(c2, d2)); ST(o + 6, SUM(c3, d3));
}
static void dots(const i8 *w, const i8 *v, const Q *a, long as, int K, v128_t *o) { half_(w, a, as, K, o); half_(v, a, as, K, o + 1); }
LOUD static void dots1(const i8 *w, const i8 *v, const Q *a, int K, v128_t *o) {
  for (int z = 0; z < 2; z++) { const i8 *u = z ? v : w; v128_t c = wasm_i32x4_splat(0), d = c; for (int k = 0; k < K; k += 4) { const v128_t x = wasm_i16x8_load8x8(u + 4 * k), y = wasm_i16x8_load8x8(u + 4 * k + 8), s = wasm_v128_load64_splat(a + k); DOT(c, d, s); } o[z] = SUM(c, d); }
}
#endif
#define FLOAT(c, z) wasm_f32x4_convert_i32x4(wasm_i32x4_sub(c, z))
/* One more input for the same outputs: f = f + size * (the whole numbers, without their zero). g: the size of each output */
static inline void more(const Mat *m, int j, int t, const v128_t *c, int R, const float *s, long ss, float u, v128_t *f) {
  const v128_t z0 = LD(m->sum + (long)t * m->M + 4 * j), z1 = LD(m->sum + (long)t * m->M + 4 * j + 4), g0 = LD(m->s + 4 * j), g1 = LD(m->s + 4 * j + 4);
  for (int i = 0; i < R; i++) { const v128_t k = V(s[i * ss] * u); f[2 * i] = FMA(FLOAT(c[2 * i], z0), wasm_f32x4_mul(k, g0), f[2 * i]); f[2 * i + 1] = FMA(FLOAT(c[2 * i + 1], z1), wasm_f32x4_mul(k, g1), f[2 * i + 1]); }
}
/* o[r][i] = b[i] (or what was there, if b is 0) + the sum of a[r][k] * w[i][k]. A row of a can have three pieces (taps), for three neighbours in time, and each piece has its own size: rs[r * ss + the piece].
   as, ss, os: from one row to the next. from, to: which groups of four outputs. far: if it is not 0, there is a second plane with 7 more bits, so far behind the first one */
static void block(const Mat *m, const Q *a, long as, int rows, const float *rs, long ss, float *o, long os, const float *b, int from, int to, long far) {
  const int n = m->taps, K = m->K / n, N = far ? 2 : 1; v128_t c[8], f[8];
  for (int j = from; j < to; j += 2) {
    const int one = j + 1 == to, J = one ? j - 1 : j; const i8 *w = m->w + (long)J * m->K * 4;   /* an odd last group: together with the one before it, which nobody needs */
    for (int r = 0; r < rows; r += 4) {
      const int R = rows - r < 4 ? 1 : 4; if (R == 1 && r < rows - 1) { for (int q = r; q < rows; q++) block(m, a + q * as, as, 1, rs + q * ss, ss, o + q * os, os, b, j, one ? j + 1 : j + 2, far); break; }
      for (int i = 0; i < 8; i++) f[i] = V(0.f);
      for (int p = 0; p < N; p++) for (int t = 0; t < n; t++) { const Q *x = a + r * as + p * far + t * K; const i8 *u = w + (long)t * K * 4; if (R == 4) dots(u, u + (long)m->K * 4, x, as, K, c); else dots1(u, u + (long)m->K * 4, x, K, c); more(m, J, t, c, R, rs + r * ss + t, ss, p < N - 1 ? 64.f : 1.f, f); }
      for (int i = 0; i < R; i++) { float *y = o + (r + i) * os + 4 * J; if (!one) ST(y, wasm_f32x4_add(f[2 * i], b ? LD(b + 4 * J) : LD(y))); ST(y + 4, wasm_f32x4_add(f[2 * i + 1], b ? LD(b + 4 * J + 4) : LD(y + 4))); }
    }
  }
}
/* the gates of a memory: o = b + the sum of x * p + the sum of h * q. The same as two times block(), but the results are written only once */
static void gates(const Mat *p, const Q *x, long xs, const float *sx, long sxs, const Mat *q, const Q *h, long hs, const float *sh, int rows, float *o, long os, const float *b) {
  const int K = p->K; v128_t c[8], f[8];
  for (int j = 0; j < p->M / 4; j += 2) { const v128_t b0 = LD(b + 4 * j), b1 = LD(b + 4 * j + 4); const long w = (long)j * K * 4, v = w + (long)K * 4;
    for (int r = 0, R; r < rows; r += R) { R = rows - r < 4 ? 1 : 4; for (int i = 0; i < R; i++) { f[2 * i] = b0; f[2 * i + 1] = b1; }
      if (R == 4) dots(p->w + w, p->w + v, x + r * xs, xs, K, c); else dots1(p->w + w, p->w + v, x + r * xs, K, c); more(p, j, 0, c, R, sx + r * sxs, sxs, 1.f, f);
      if (q) { if (R == 4) dots(q->w + w, q->w + v, h + r * hs, hs, K, c); else dots1(q->w + w, q->w + v, h + r * hs, K, c); more(q, j, 0, c, R, sh + r, 1, 1.f, f); }
      for (int i = 0; i < R; i++) { float *y = o + (r + i) * os + 4 * j; ST(y, f[2 * i]); ST(y + 4, f[2 * i + 1]); }
    }
  }
}
static void mul(const Mat *m, const Q *a, long as, int rows, const float *rs, long ss, float *o, long os, const float *b, int from, int to, long far) {   /* in pieces that fit into the fast memory of the processor */
  for (int r = 0; r < rows; r += CHUNK) block(m, a + r * as, as, rows - r < CHUNK ? rows - r : CHUNK, rs + r * ss, ss, o + r * os, os, b, from, to, far);
}
/* ----- layers ----- */
typedef struct { const float *g1, *b1, *cb, *d, *db, *g2, *b2, *eb; Mat c, e, e2; } Module;   /* a small step with a memory of its neighbours in time, added to its input */
typedef struct { Mat m[16], fine[16]; const float *b; int n, two; } Strips;       /* n rows of the input for one row of the output, or the other way */
typedef struct { Mat m[6]; const float *b; int n; } Conv;
typedef struct { const float *g, *b, *gb[2], *lb; Mat in[2], back[2], line[2]; } Path;
static const float *W1[3], *B1[3]; static Strips D2[3], D3[3], U3[3], U2[3], U1[3]; static Conv G1, G2, G3, H3, H2, H1; static Module M1[6], M2[6], M3[6]; static Path P[6][2]; static int ready;
static const int KN[3] = { 3, 4, 16 }, REP[3] = { 3, 2, 1 };
static Module module(int C, int h) { Module m; m.g1 = take(C); m.b1 = take(C); m.c = mat(2 * h, 3 * C, 3); m.cb = take(2 * h); m.d = take(3 * h); m.db = take(h); m.g2 = take(h); m.b2 = take(h); m.e = mat(C, h, 1); m.e2 = mat(C, h, 1); m.eb = take(C); return m; }
static Conv conv(int M, int C, int n) { Conv c; c.n = n; for (int i = 0; i < 3 * n; i++) c.m[i] = mat(M, 3 * C, 3); c.b = take(M); return c; }
static Strips strips(int M, int C, int n, int two) { Strips s; s.n = n; s.two = two; for (int i = 0; i < n; i++) { s.m[i] = mat(M, C, 1); if (two) s.fine[i] = mat(M, C, 1); } s.b = take(M); return s; }
E u8 *split_file(void) { return file; }
E int split_size(void) { return FILE_SIZE; }
E int split_ready(void) {                    /* after the numbers are in split_file(). 1 = good */
  at = file; nsum = 0; for (int i = 0; i < 3; i++) { W1[i] = take(KN[i] * 4 * 32); B1[i] = take(32); }
  for (int i = 0; i < 6; i++) M1[i] = module(32, 8);
  G1 = conv(32, 32, 1); for (int i = 0; i < 3; i++) D2[i] = strips(64, 32, KN[i], 0);
  for (int i = 0; i < 6; i++) M2[i] = module(64, 16);
  G2 = conv(64, 64, 1); for (int i = 0; i < 3; i++) D3[i] = strips(128, 64, KN[i], 0);
  for (int i = 0; i < 6; i++) M3[i] = module(128, 32);
  G3 = conv(128, 128, 1);
  for (int l = 0; l < 6; l++) for (int p = 0; p < 2; p++) { const int C = l & 1 ? 256 : 128; Path *q = &P[l][p]; q->g = take(C); q->b = take(C); for (int d = 0; d < 2; d++) { q->in[d] = mat(4 * C, C, 1); q->back[d] = mat(4 * C, C, 1); q->gb[d] = take(4 * C); } for (int d = 0; d < 2; d++) q->line[d] = mat(C, C, 1); q->lb = take(C); }
  H3 = conv(256, 128, 1); for (int i = 0; i < 3; i++) U3[i] = strips(64, 128, KN[i], 0);
  H2 = conv(128, 64, 1); for (int i = 0; i < 3; i++) U2[i] = strips(32, 64, KN[i], 1);
  H1 = conv(64, 32, 2); for (int i = 0; i < 3; i++) U1[i] = strips(16, 32, KN[i], i == 0);
  return ready = at == file + FILE_SIZE;
}
/* the large memories: the sound, its picture, three pictures that the way back needs again, and whole numbers */
static float in[2 * NS], out[2 * NS], spec[2049 * 476 * 4], s1[616 * 476 * 32], s2[186 * 476 * 64], s3[57 * 476 * 128], x3[57 * 476 * 128], freq[57 * 239 * 256];
static __attribute__((aligned(16))) Q qa[616 * 478 * 32 + 64], qb[616 * 478 * 32 + 64 + FAR]; static float sa[616 * 478], sb[616 * 478], ones[T + 2], line[T * 512 + 64], half[(T + 2) * 64], temp[T * 512 + 64];
static void norm(const float *x, int rows, int C, const float *g, const float *b, float *o) {   /* the same middle and the same size for one picture */
  v128_t s = V(0.f), q = V(0.f); double S = 0, Z = 0; for (int r = 0; r < rows; r++) { s = q = V(0.f); for (int c = 0; c < C; c += 4) { const v128_t v = LD(x + r * C + c); s = wasm_f32x4_add(s, v); q = FMA(v, v, q); } S += hsum(s); Z += hsum(q); }
  const double n = (double)rows * C, m = S / n, var = Z / n - m * m; const float k = 1.f / __builtin_sqrtf((float)(var > 0 ? var : 0) + 1e-5f); const v128_t mm = V((float)-m * k), kk = V(k);
  for (int r = 0; r < rows; r++) for (int c = 0; c < C; c += 4) ST(o + r * C + c, FMA(FMA(LD(x + r * C + c), kk, mm), LD(g + c), LD(b + c)));
}
static void run_module(const Module *m, float *x, int C, int h) {   /* one row of the picture: T times, C channels */
  static __attribute__((aligned(16))) Q q[(T + 2) * 128 + 64]; norm(x, T, C, m->g1, m->b1, temp); none(q, C); none(q + (T + 1) * C, C); for (int t = 0; t < T; t++) ones[t + 1] = small(temp + t * C, C, q + (t + 1) * C); mul(&m->c, q, C, T, ones, 1, line, 2 * h, m->cb, 0, h / 2, 0);
  for (int c = 0; c < h; c++) half[c] = half[(T + 1) * h + c] = 0;
  for (int t = 0; t < T; t++) for (int c = 0; c < h; c += 4) ST(half + (t + 1) * h + c, wasm_f32x4_mul(LD(line + t * 2 * h + c), vsig(LD(line + t * 2 * h + h + c))));
  for (int t = 0; t < T; t++) for (int c = 0; c < h; c += 4) { const float *p = half + t * h + c; ST(temp + t * h + c, FMA(LD(p), LD(m->d + c), FMA(LD(p + h), LD(m->d + h + c), FMA(LD(p + 2 * h), LD(m->d + 2 * h + c), LD(m->db + c))))); }
  norm(temp, T, h, m->g2, m->b2, line); for (int i = 0; i < T * h; i += 4) { const v128_t v = LD(line + i); ST(line + i, wasm_f32x4_mul(v, vsig(v))); }
  for (int t = 0; t < T; t++) { ones[t] = small(line + t * h, h, q + t * h); for (int c = 0; c < C; c += 4) ST(x + t * C + c, wasm_f32x4_add(LD(x + t * C + c), LD(m->eb + c))); } mul(&m->e, q, h, T, ones, 1, x, C, 0, 0, C / 4, 0); mul(&m->e2, q, h, T, ones, 1, x, C, 0, 0, C / 4, 0);
}
static void gelu(float *x, int n) { for (int i = 0; i < n; i += 4) ST(x + i, vgelu(LD(x + i))); }
/* the picture has three bands: low tones in full, middle tones four times smaller, high tones sixteen times */
static const int LOW[3][2] = { { 359, 1162 }, { 108, 350 }, { 33, 106 } }, OF[3][3] = { { 359, 201, 56 }, { 108, 61, 17 }, { 33, 19, 5 } };
static void row_in(const float *x, int C, Q *q, float *s) { none(q, C); none(q + (T + 1) * C, C); s[0] = s[T + 1] = 0; for (int t = 0; t < T; t++) s[t + 1] = small(x + t * C, C, q + (t + 1) * C); }   /* whole numbers, one size for each time, and nothing before and after them */
static void rows_in(const float *x, int F, int C, Q *q, float *s) { for (int f = 0; f < F; f++) row_in(x + (long)f * T * C, C, q + (long)f * (T + 2) * C, s + (long)f * (T + 2)); }
static void conv_row(const Conv *c, const Q *q, const float *s, int F, int C, int f, float *o, int M) {
  const float *b = c->b; for (int k = 0; k < 3 * c->n; k++) { const int i = f + k % 3 - 1; if (i < 0 || i >= F) continue; mul(&c->m[k], q + (long)i * (T + 2) * C, C, T, s + (long)i * (T + 2), 1, o, M, b, 0, M / 4, 0); b = 0; }
}
static void down(const Strips *d, const Q *q, const float *s, int F, int C, int l, int M, float *o) {   /* one level smaller */
  int row = 0; for (int b = 0; b < 3; b++) {
    const int from = b ? LOW[l][b - 1] : 0, to = b < 2 ? LOW[l][b] : F, n = KN[b], st = b ? n : 1, len = to - from, pad = (b ? (st - len % st) % st : n - st) / 2;
    for (int f = 0; f < OF[l][b]; f++, row++) { const float *bias = d[b].b; float *y = o + (long)row * T * M; for (int k = 0; k < n; k++) { const int i = f * st + k - pad; if (i < 0 || i >= len) continue; mul(&d[b].m[k], q + (long)(from + i) * (T + 2) * C + C, C, T, s + (long)(from + i) * (T + 2) + 1, 1, y, M, bias, 0, M / 4, 0); bias = 0; } }
  }
}
static void bands(Module *m, float *x, int l, int C, int h) { int row = 0, k = 0; for (int b = 0; b < 3; b++) { for (int f = 0; f < OF[l][b]; f++, row++) { float *y = x + (long)row * T * C; for (int i = 0; i < REP[b]; i++) run_module(m + k + i, y, C, h); gelu(y, T * C); } k += REP[b]; } }
/* two memories (LSTM) go over the picture, one in each direction. S steps, B rows at the same time. x: whole numbers with their sizes sx; ds, db: from one step to the next and from one row to the next, in rows of the picture */
static void path(const Path *p, const Q *x, const float *sx, int S, int B, int C, long ds, long db, float *y, long yds, long ydb) {
  static float cell[T * 256], gate[CHUNK * 1024], h[CHUNK * 256], sh[T]; static __attribute__((aligned(16))) Q qh[T * 256 + 64]; const int G = 4 * C; for (int d = 0; d < 2; d++) {
    for (int i = 0; i < B * C; i++) cell[i] = 0;
    for (int n = 0; n < S; n++) { const int s = d ? S - 1 - n : n;
      for (int r = 0; r < B; r += CHUNK) { const int R = B - r < CHUNK ? B - r : CHUNK; const long a = s * ds + r * db, ya = s * yds + r * ydb;
        gates(&p->in[d], x + a * C, db * C, sx + a, db, n ? &p->back[d] : 0, qh + r * C, C, sh + r, R, gate, G, p->gb[d]);
        for (int i = 0; i < R; i++) { const float *g = gate + i * G; float *c = cell + (r + i) * C, *o = h + i * C; for (int k = 0; k < C; k += 4) { const v128_t v = FMA(fsig(LD(g + 2 * C + k)), LD(c + k), wasm_f32x4_mul(fsig(LD(g + k)), ftanh(LD(g + 3 * C + k)))); ST(c + k, v); ST(o + k, wasm_f32x4_mul(fsig(LD(g + C + k)), ftanh(v))); } sh[r + i] = small(o, C, qh + (r + i) * C); }
        block(&p->line[d], qh + r * C, C, R, sh + r, 1, y + ya * C, ydb * C, 0, 0, C / 4, 0);
      }
    }
  }
}
static void two_paths(const Path *p, float *x, int F, int N, int C) {   /* over the frequencies, and then over the time */
  for (int k = 0; k < 2; k++) { double S = 0, Z = 0; for (int i = 0; i < F * N; i++) { v128_t s = V(0.f), q = s; const float *a = x + (long)i * C; for (int c = 0; c < C; c += 4) { const v128_t v = LD(a + c); s = wasm_f32x4_add(s, v); q = FMA(v, v, q); } S += hsum(s); Z += hsum(q); }
    const double all = (double)F * N * C, m = S / all, var = Z / all - m * m; const float g = 1.f / __builtin_sqrtf((float)var + 1e-5f); const v128_t gg = V(g), mm = V((float)-m * g);
    for (int i = 0; i < F * N; i++) { float o[256]; float *a = x + (long)i * C; for (int c = 0; c < C; c += 4) { const v128_t v = LD(a + c); ST(o + c, FMA(FMA(v, gg, mm), LD(p[k].g + c), LD(p[k].b + c))); ST(a + c, wasm_f32x4_add(v, LD(p[k].lb + c))); } const long to = k ? (long)(i % N) * F + i / N : i; sa[to] = small(o, C, qa + to * C); }
    if (!k) path(&p[k], qa, sa, F, N, C, N, 1, x, N, 1); else path(&p[k], qa, sa, N, F, C, F, 1, x, 1, N);
  }
}
/* ----- from the time to its frequencies and back: 476 = 4 * 7 * 17 points. Each point is a row of 128 numbers; the first 64 are real, and the others are imaginary ----- */
static float cs[T], sn[T], ca[NF], sa_[NF]; static double sine(double x) { const double p = 6.283185307179586; x -= p * __builtin_floor(x / p + .5); double y = x * x, t = x, s = x; for (int i = 1; i < 13; i++) { t *= -y / ((2 * i) * (2 * i + 1)); s += t; } return s; }
static void circle(void) { if (cs[0] != 0) return; for (int i = 0; i < T; i++) { sn[i] = (float)sine(6.283185307179586 * i / T); cs[i] = (float)sine(6.283185307179586 * i / T + 1.5707963267948966); } for (int i = 0; i < NF; i++) { sa_[i] = (float)sine(6.283185307179586 * i / NF); ca[i] = (float)sine(6.283185307179586 * i / NF + 1.5707963267948966); } }
static void dft(const float *x, float *y, int inv) {   /* x and y: T rows of 128. Three steps, and each one is short sums over 4, 7 or 17 rows */
  static float w[2][T * 128]; const float *a = x; int n = T, st = 1; static const int R[3] = { 4, 7, 17 };
  for (int q = 0; q < 3; q++) {              /* Stockham: st blocks are ready. a[(j * m + i) * st + k] -> b[(i * r + u) * st + k] */
    const int r = R[q], m = n / r; float *b = q == 2 ? y : w[q];
    for (int i = 0; i < m; i++) for (int u = 0; u < r; u++) for (int k = 0; k < st; k++) {
      float *o = b + ((i * r + u) * st + k) * 128; v128_t z[32]; for (int c = 0; c < 32; c++) z[c] = LD(a + (i * st + k) * 128 + 4 * c);
      for (int j = 1; j < r; j++) { int e = (int)((long)j * u % r * (T / r) % T); const float *p = a + ((j * m + i) * st + k) * 128; const v128_t cc = V(cs[e]), ss = V(inv ? sn[e] : -sn[e]); for (int c = 0; c < 16; c++) { const v128_t re = LD(p + 4 * c), im = LD(p + 64 + 4 * c); z[c] = FMA(re, cc, z[c]); z[c] = wasm_f32x4_sub(z[c], wasm_f32x4_mul(im, ss)); z[16 + c] = FMA(im, cc, z[16 + c]); z[16 + c] = FMA(re, ss, z[16 + c]); } }
      const int e = (int)((long)i * u * st % T); const v128_t cc = V(cs[e]), ss = V(inv ? sn[e] : -sn[e]); for (int c = 0; c < 16; c++) { ST(o + 4 * c, wasm_f32x4_sub(wasm_f32x4_mul(z[c], cc), wasm_f32x4_mul(z[16 + c], ss))); ST(o + 64 + 4 * c, FMA(z[c], ss, wasm_f32x4_mul(z[16 + c], cc))); }
    }
    a = b; n = m; st *= r;
  }
}
static void to_freq(const float *x, float *o) {   /* 476 times with 128 channels -> 239 frequencies with 256: real and imaginary */
  static float z[T * 128]; dft(x, z, 0); const v128_t k = V(.5f / 21.817424229271428f);
  for (int f = 0; f < TF; f++) { const float *a = z + f * 128, *b = z + (T - f) % T * 128; float *p = o + f * 256; for (int c = 0; c < 64; c += 4) { const v128_t ar = LD(a + c), ai = LD(a + 64 + c), br = LD(b + c), bi = LD(b + 64 + c); ST(p + c, wasm_f32x4_mul(wasm_f32x4_add(ar, br), k)); ST(p + 128 + c, wasm_f32x4_mul(wasm_f32x4_sub(ai, bi), k)); ST(p + 64 + c, wasm_f32x4_mul(wasm_f32x4_add(ai, bi), k)); ST(p + 192 + c, wasm_f32x4_mul(wasm_f32x4_sub(br, ar), k)); } }
}
static void to_time(const float *x, float *o) {
  static float z[T * 128]; const v128_t k = V(1.f / 21.817424229271428f);
  for (int f = 0; f < TF; f++) { const float *p = x + f * 256; float *a = z + f * 128, *b = z + (T - f) % T * 128; const int e = f == 0 || f == T / 2; for (int c = 0; c < 64; c += 4) { const v128_t xr = LD(p + c), yr = LD(p + 64 + c), xi = e ? V(0.f) : LD(p + 128 + c), yi = e ? V(0.f) : LD(p + 192 + c); if (!e) { ST(b + c, wasm_f32x4_mul(wasm_f32x4_add(xr, yi), k)); ST(b + 64 + c, wasm_f32x4_mul(wasm_f32x4_sub(yr, xi), k)); } ST(a + c, wasm_f32x4_mul(wasm_f32x4_sub(xr, yi), k)); ST(a + 64 + c, wasm_f32x4_mul(wasm_f32x4_add(xi, yr), k)); } }
  dft(z, o, 1);
}
/* ----- the way back: x has the picture of the smaller level already added ----- */
static void up(const Conv *h, const Strips *u, const float *x, int F, int C, int l, int M, float *o, int Fo, int from4, int to4, int add, int again) {   /* again: only the last part of the work, for other channels of the same picture */
  if (!again) rows_in(x, F, C, qa, sa);
  if (!again) for (int f = 0; f < F; f++) { conv_row(h, qa, sa, F, C, f, line, 2 * C); for (int t = 0; t < T; t++) for (int c = 0; c < C; c += 4) ST(temp + t * C + c, wasm_f32x4_mul(LD(line + t * 2 * C + c), vsig(LD(line + t * 2 * C + C + c)))); for (int t = 0; t < T; t++) sb[f * T + t] = finer(temp + t * C, C, qb + ((long)f * T + t) * C); }
  int row = 0; const int n4 = to4 - from4, W = 4 * n4; for (int b = 0; b < 3; b++) {
    const int a = b ? LOW[l][b - 1] : 0, z = b < 2 ? LOW[l][b] : Fo, n = KN[b], len = OF[l][b], cut = ((b ? len * n : len + 2) - (z - a)) / 2;
    for (int f = a; f < z; f++) { float *y = o + (long)f * T * W; const float *bias = u[b].b + 4 * from4;
      if (add) { for (int t = 0; t < T; t++) for (int c = 0; c < W; c += 4) ST(y + t * W + c, wasm_f32x4_add(LD(y + t * W + c), LD(bias + c))); } else for (int t = 0; t < T; t++) for (int c = 0; c < W; c += 4) ST(y + t * W + c, LD(bias + c));
      for (int k = 0; k < n; k++) { const int i = f - a + cut - k; if (b ? i < 0 || i % n : i < 0 || i >= len) continue; const int g = b ? i / n : i; if (g >= len) continue; const long q = row + g; mul(&u[b].m[k], qb + q * T * C, C, T, sb + q * T, 1, y - 4 * from4, W, 0, from4, to4, FAR); if (u[b].two) mul(&u[b].fine[k], qb + q * T * C, C, T, sb + q * T, 1, y - 4 * from4, W, 0, from4, to4, FAR); }
    }
    row += len;
  }
}
/* ----- the sound and its picture ----- */
static void fft(float *re, float *im, int inv) {   /* 4096 points, in place */
  for (int i = 1, j = 0; i < NF; i++) { int b = NF >> 1; for (; j & b; b >>= 1) j ^= b; j ^= b; if (i < j) { float t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; } }
  for (int i = 0; i < NF; i += 4) { const float a = re[i] + re[i + 1], b = re[i] - re[i + 1], c = re[i + 2] + re[i + 3], d = re[i + 2] - re[i + 3], e = im[i] + im[i + 1], f = im[i] - im[i + 1], g = im[i + 2] + im[i + 3], h = im[i + 2] - im[i + 3]; re[i] = a + c; re[i + 2] = a - c; im[i] = e + g; im[i + 2] = e - g; if (inv) { re[i + 1] = b - h; re[i + 3] = b + h; im[i + 1] = f + d; im[i + 3] = f - d; } else { re[i + 1] = b + h; re[i + 3] = b - h; im[i + 1] = f - d; im[i + 3] = f + d; } }
  for (int n = 8; n <= NF; n <<= 1) { const int h = n >> 1, s = NF / n; static float c[NF / 2], d[NF / 2]; for (int k = 0; k < h; k++) { c[k] = ca[k * s]; d[k] = inv ? sa_[k * s] : -sa_[k * s]; }
    for (int i = 0; i < NF; i += n) for (int k = 0; k < h; k += 4) { float *a = re + i + k, *b = im + i + k; const v128_t cc = LD(c + k), ss = LD(d + k), xr = LD(a + h), xi = LD(b + h), tr = wasm_f32x4_sub(wasm_f32x4_mul(xr, cc), wasm_f32x4_mul(xi, ss)), ti = FMA(xr, ss, wasm_f32x4_mul(xi, cc)), ar = LD(a), ai = LD(b); ST(a, wasm_f32x4_add(ar, tr)); ST(b, wasm_f32x4_add(ai, ti)); ST(a + h, wasm_f32x4_sub(ar, tr)); ST(b + h, wasm_f32x4_sub(ai, ti)); } }
}
static void picture(void) {
  static float re[NF], im[NF];
  for (int t = 0; t < T; t++) {
    for (int i = 0; i < NF; i++) { int k = t * HOP + i - NF / 2; if (k < 0) k = -k; if (k >= NS) k = 2 * (NS - 1) - k; re[i] = in[k]; im[i] = in[NS + k]; }
    fft(re, im, 0); for (int f = 0; f < BINS; f++) { const int g = (NF - f) & (NF - 1); float *o = spec + ((long)f * T + t) * 4; const float k = .5f / 64.f; o[0] = (re[f] + re[g]) * k; o[1] = (im[f] - im[g]) * k; o[2] = (im[f] + im[g]) * k; o[3] = (re[g] - re[f]) * k; }
  }
}
static void sound(void) {                    /* no window: each sample is the average of the (mostly four) pieces that have it */
  static float re[NF], im[NF]; for (int i = 0; i < 2 * NS; i++) out[i] = 0;
  for (int t = 0; t < T; t++) {
    for (int f = 0; f < BINS; f++) { const int g = (NF - f) & (NF - 1), e = f == 0 || f == NF / 2; const float *o = spec + ((long)f * T + t) * 4, a = o[0], b = e ? 0 : o[1], c = o[2], d = e ? 0 : o[3]; re[f] = a - d; im[f] = b + c; if (!e) { re[g] = a + d; im[g] = c - b; } }
    fft(re, im, 1); for (int i = 0; i < NF; i++) { const int k = t * HOP + i - NF / 2; if (k < 0 || k >= NS) continue; out[k] += re[i]; out[NS + k] += im[i]; }
  }
  for (int k = 0; k < NS; k++) { int a = (k + NF / 2) / HOP, n = 0; for (int j = a - 3; j <= a; j++) n += j >= 0 && j < T; const float g = 64.f / NF / (float)n; out[k] *= g; out[NS + k] *= g; }
}
E float *split_in(void) { return in; }       /* 486400 samples of the left side, and then the right side */
E float *split_out(void) { return out; }
static int step;
E void split_begin(void) { circle(); picture(); step = 0; }
/* the work in 15 steps, so that the page can show how far it is. Returns how many steps are left. After the last four, one part after the other is in split_out(): the drums, the bass, the other instruments, the voice */
E int split_step(void) {
  if (!ready) return -1;
  if (step == 0) {
    int row = 0; for (int b = 0; b < 3; b++) { const int from = b ? LOW[0][b - 1] : 0, to = b < 2 ? LOW[0][b] : BINS, n = KN[b], st = b ? n : 1, len = to - from, pad = (b ? (st - len % st) % st : 2) / 2;
      for (int f = 0; f < OF[0][b]; f++, row++) { float *y = s1 + (long)row * T * 32; for (int t = 0; t < T; t++) { v128_t z[8]; for (int c = 0; c < 8; c++) z[c] = LD(B1[b] + 4 * c); for (int k = 0; k < n; k++) { const int i = f * st + k - pad; if (i < 0 || i >= len) continue; const float *p = spec + ((long)(from + i) * T + t) * 4; for (int q = 0; q < 4; q++) { const v128_t v = V(p[q]); const float *w = W1[b] + (k * 4 + q) * 32; for (int c = 0; c < 8; c++) z[c] = FMA(v, LD(w + 4 * c), z[c]); } } for (int c = 0; c < 8; c++) ST(y + t * 32 + 4 * c, z[c]); } } }
    bands(M1, s1, 0, 32, 8);
  } else if (step == 1) {
    rows_in(s1, F1, 32, qa, sa); for (int f = 0; f < F1; f++) { conv_row(&G1, qa, sa, F1, 32, f, line, 32); row_in(line, 32, qb + (long)f * (T + 2) * 32, sb + (long)f * (T + 2)); }
    down(D2, qb, sb, F1, 32, 1, 64, s2); bands(M2, s2, 1, 64, 16);
  } else if (step == 2) {
    rows_in(s2, F2, 64, qa, sa); for (int f = 0; f < F2; f++) { conv_row(&G2, qa, sa, F2, 64, f, line, 64); row_in(line, 64, qb + (long)f * (T + 2) * 64, sb + (long)f * (T + 2)); }
    down(D3, qb, sb, F2, 64, 2, 128, s3); bands(M3, s3, 2, 128, 32);
    rows_in(s3, F3, 128, qa, sa); for (int f = 0; f < F3; f++) conv_row(&G3, qa, sa, F3, 128, f, x3 + (long)f * T * 128, 128);
  } else if (step < 9) {
    const int l = step - 3; if (l & 1) { two_paths(P[l], freq, F3, TF, 256); for (int f = 0; f < F3; f++) to_time(freq + (long)f * TF * 256, x3 + (long)f * T * 128); } else { two_paths(P[l], x3, F3, T, 128); for (int f = 0; f < F3; f++) to_freq(x3 + (long)f * T * 128, freq + (long)f * TF * 256); }
  } else if (step == 9) {
    for (long i = 0; i < (long)F3 * T * 128; i += 4) ST(s3 + i, wasm_f32x4_add(LD(s3 + i), LD(x3 + i)));
    up(&H3, U3, s3, F3, 128, 2, 64, s2, F2, 0, 16, 1, 0);
  } else if (step == 10) up(&H2, U2, s2, F2, 64, 1, 32, s1, F1, 0, 8, 1, 0);
  else { up(&H1, U1, s1, F1, 32, 0, 16, spec, BINS, step - 11, step - 10, 0, step > 11); sound(); }
  return 14 - step++;
}
