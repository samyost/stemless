/* the learning of the small network for new syllables, fast. One example: 45 moments x 26 lines (16 overtones, 10 gaps), 1 byte each */
#include <stdint.h>
#include <stddef.h>
#define E __attribute__((visibility("default")))
enum { W = 37, OV = 16, IN = 75, H1 = 16, H2 = 12, H3 = 12, NS = 5, CELL = 45 * 26 };
typedef struct { float a[IN][H1], b[H1], c[H1][H2], d[H2], e[2 * H2][H3], f[H3], g[H3], h, pos[OV][H1], w[H2], ws; } Net;
#define NP (sizeof(Net) / 4)
static Net P, P0, G, M, S; static float X[NS][OV][IN], tmp[CELL], T[65536]; static uint32_t rs; extern uint8_t __heap_base; static uint8_t *Q, *Y, *USE; static int N, np, nn; static int32_t *pos, *neg;
E float *net(void) { return (float *)&P; } E float *start(void) { return (float *)&P0; } E int size(void) { return NP; } E float *table(void) { return T; }
E uint8_t *data(int n) { N = n; uint8_t *p = (uint8_t *)(((uintptr_t)&__heap_base + 63) & ~(uintptr_t)63); Q = p; Y = Q + (size_t)n * CELL; USE = Y + n; pos = (int32_t *)(((uintptr_t)(USE + n) + 63) & ~(uintptr_t)63); neg = pos + n; size_t need = (size_t)(neg + n) + 65536 - (size_t)0, have = __builtin_wasm_memory_size(0) * 65536; if (need > have) __builtin_wasm_memory_grow(0, (need - have + 65535) / 65536); return Q; }
E uint8_t *labels(void) { return Y; } E uint8_t *use(void) { return USE; }
static float rnd(void) { rs += 0x6D2B79F5u; uint32_t t = (rs ^ rs >> 15) * (1 | rs); t = (t + (t ^ t >> 7) * (61 | t)) ^ t; return (float)((t ^ t >> 14) >> 8) * (1.f / 16777216.f); }
static float gauss(void) { return T[(int)(rnd() * 65535.f)]; }
static float ex(float x) { if (x < -80) return 0; if (x > 80) x = 80; float y = x * 1.44269504f; int i = (int)y; if (y < 0) i--; float f = (y - (float)i) * .69314718f; float r = 1 + f * (1 + f * (.5f + f * (.166666667f + f * (.0416666667f + f * (.00833333f + f * (.00138889f + f * .000198413f)))))); union { int32_t i; float f; } u; u.i = (i + 127) << 23; return r * u.f; }
static float clip(float v, float a, float b) { return v < a ? a : v > b ? b : v; }
static void prep(const float *q, float (*x)[IN], int sh) {
  const float *z = q + (4 + sh) * 26; float mid[OV], s[W], top[OV];
  for (int j = 0; j < OV; j++) { for (int i = 0; i < W; i++) { float v = z[i * 26 + j]; int k = i; while (k && s[k - 1] > v) { s[k] = s[k - 1]; k--; } s[k] = v; } mid[j] = s[W / 2]; }
  for (int i = 0; i < OV; i++) { float v = mid[i]; int k = i; while (k && top[k - 1] > v) { top[k] = top[k - 1]; k--; } top[k] = v; } float ref = (top[OV - 1] + top[OV - 2] + top[OV - 3]) / 3;
  for (int j = 0; j < OV; j++) { int g = j < 9 ? j : 9, h = g ? g - 1 : 0; float m = mid[j]; for (int i = 0; i < W; i++) { const float *r = z + i * 26; x[j][i] = clip((r[j] - m) * (1 / 30.6f), -2.5f, 1.5f); float b = r[16 + g] > r[16 + h] ? r[16 + g] : r[16 + h]; x[j][W + i] = clip((b - m) * (1 / 30.6f), -3, 1.5f); } x[j][2 * W] = clip((m - ref) * (1 / 51.f), -2.5f, .5f); }
}
static float u[OV][H1], v[OV][H2], l[OV], s[2 * H2], t[H3]; static int arg[H2];
static float run(float (*x)[IN]) {
  float most = -1e9f, sum = 0; for (int j = 0; j < OV; j++) { for (int k = 0; k < H1; k++) u[j][k] = P.b[k] + P.pos[j][k]; for (int i = 0; i < IN; i++) { float y = x[j][i]; for (int k = 0; k < H1; k++) u[j][k] += y * P.a[i][k]; } float z[H2]; for (int k = 0; k < H2; k++) z[k] = P.d[k]; for (int i = 0; i < H1; i++) { float y = u[j][i] > 0 ? u[j][i] : 0; for (int k = 0; k < H2; k++) z[k] += y * P.c[i][k]; } float w = P.ws * x[j][2 * W]; for (int k = 0; k < H2; k++) { float y = z[k] > 0 ? z[k] : 0; v[j][k] = y; w += y * P.w[k]; } l[j] = w; if (w > most) most = w; }
  for (int j = 0; j < OV; j++) sum += l[j] = ex(l[j] - most); for (int j = 0; j < OV; j++) l[j] /= sum; for (int k = 0; k < H2; k++) { float a = 0, m = 0; arg[k] = -1; for (int j = 0; j < OV; j++) { a += l[j] * v[j][k]; if (v[j][k] > m) { m = v[j][k]; arg[k] = j; } } s[k] = a; s[H2 + k] = m; }
  float out = P.h; for (int k = 0; k < H3; k++) t[k] = P.f[k]; for (int i = 0; i < 2 * H2; i++) for (int k = 0; k < H3; k++) t[k] += s[i] * P.e[i][k]; for (int k = 0; k < H3; k++) if (t[k] > 0) out += t[k] * P.g[k]; return out;
}
static void back(float (*x)[IN], float dz) {  /* after run() of the same x */
  float ds[2 * H2] = { 0 }; G.h += dz; for (int k = 0; k < H3; k++) if (t[k] > 0) { G.g[k] += dz * t[k]; float d = dz * P.g[k]; G.f[k] += d; for (int i = 0; i < 2 * H2; i++) { G.e[i][k] += d * s[i]; ds[i] += d * P.e[i][k]; } }
  float mean = 0, dl[OV]; for (int j = 0; j < OV; j++) { float y = 0; for (int k = 0; k < H2; k++) y += ds[k] * v[j][k]; dl[j] = y; mean += l[j] * y; } for (int j = 0; j < OV; j++) dl[j] = l[j] * (dl[j] - mean);
  for (int j = 0; j < OV; j++) { float du[H1] = { 0 }; G.ws += dl[j] * x[j][2 * W]; for (int k = 0; k < H2; k++) { if (v[j][k] <= 0) continue; G.w[k] += dl[j] * v[j][k]; float d = dl[j] * P.w[k] + ds[k] * l[j] + (arg[k] == j ? ds[H2 + k] : 0); G.d[k] += d; for (int i = 0; i < H1; i++) if (u[j][i] > 0) { G.c[i][k] += d * u[j][i]; du[i] += d * P.c[i][k]; } } for (int k = 0; k < H1; k++) { G.b[k] += du[k]; G.pos[j][k] += du[k]; } for (int i = 0; i < IN; i++) { float y = x[j][i]; for (int k = 0; k < H1; k++) G.a[i][k] += y * du[k]; } }
}
E float score(int i) { const uint8_t *q = Q + (size_t)i * CELL; for (int k = 0; k < CELL; k++) tmp[k] = q[k]; float m = -1e9f; for (int n = 0; n < NS; n++) { prep(tmp, X[n], 2 * n - 4); float z = run(X[n]); if (z > m) m = z; } return m; }
E float one(int i, int sh) { const uint8_t *q = Q + (size_t)i * CELL; for (int k = 0; k < CELL; k++) tmp[k] = q[k]; prep(tmp, X[0], sh); return run(X[0]); }
static void disturb(const uint8_t *q, float hide, float noise) {
  if (rnd() >= hide) { for (int k = 0; k < CELL; k++) tmp[k] = (float)q[k] + noise * .5f * gauss(); return; }
  float top = 0; for (int i = 0; i < 45; i++) for (int j = 0; j < 16; j++) if (q[i * 26 + j] > top) top = q[i * 26 + j]; int on = rnd() < .5f; for (int j = 0; j < 26; j++) { float f = top - 20 - 130 * rnd(); int off = j && rnd() < .4f; for (int i = 0; i < 45; i++) { float y = q[i * 26 + j]; if (on) { float z = f + 4 * gauss(); if (z > y) y = z; } tmp[i * 26 + j] = off ? 0 : y + noise * gauss(); } }
}
static float rt(float x) { return __builtin_sqrtf(x); }
E void begin(uint32_t seed) { rs = seed; P = P0; float *m = (float *)&M, *q = (float *)&S; for (size_t i = 0; i < NP; i++) m[i] = q[i] = 0; np = nn = 0; for (int i = 0; i < N; i++) if (USE[i]) { if (Y[i]) pos[np++] = i; else neg[nn++] = i; } }
/* one step. n: how fast; c1, c2: as in Adam; keep: how strongly the numbers stay near the old ones; share: how many of the examples are new syllables */
E float step(int bs, float n, float c1, float c2, float keep, float wd, float hide, float noise, float share) {
  float *g = (float *)&G, *p = (float *)&P, *q0 = (float *)&P0, *m = (float *)&M, *q = (float *)&S; for (size_t i = 0; i < NP; i++) g[i] = 0; float L = 0;
  for (int b = 0; b < bs; b++) { int y = rnd() < share, i = y ? pos[(int)(rnd() * np)] : neg[(int)(rnd() * nn)]; disturb(Q + (size_t)i * CELL, hide, noise); float best = -1e9f; int at = 0; for (int k = 0; k < NS; k++) { prep(tmp, X[k], 2 * k - 4); float z = run(X[k]); if (z > best) { best = z; at = k; } } if (at != NS - 1) run(X[at]); float e = 1 / (1 + ex(-best)); back(X[at], (e - (float)y) / (float)bs); L += (best > 0 ? best : 0) - best * (float)y; float a = best < 0 ? -best : best; float r = ex(-a); L += r - r * r * .5f + r * r * r * .3333f - r * r * r * r * .19f; }
  size_t off = 0; for (size_t i = 0; i < NP; i++) { int big = i < IN * H1 || (i >= offsetof(Net, c) / 4 && i < offsetof(Net, d) / 4) || (i >= offsetof(Net, e) / 4 && i < offsetof(Net, f) / 4); float x = g[i] + keep * (p[i] - q0[i]) + (big ? wd * p[i] : 0); m[i] = .9f * m[i] + .1f * x; q[i] = .999f * q[i] + .001f * x * x; p[i] -= n * (m[i] * c1) / (rt(q[i] * c2) + 1e-8f); } (void)off; return L / (float)bs;
}
E void grad(int i, float y) { float *g = (float *)&G; for (size_t k = 0; k < NP; k++) g[k] = 0; float z = one(i, 0); back(X[0], 1 / (1 + ex(-z)) - y); } E float *slopes(void) { return (float *)&G; }
void *memset(void *d, int c, size_t n) { uint8_t *p = d; while (n--) *p++ = (uint8_t)c; return d; } void *memcpy(void *d, const void *a, size_t n) { uint8_t *p = d; const uint8_t *q = a; while (n--) *p++ = *q++; return d; }
