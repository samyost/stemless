/* The button reader against made-up SP-1s: other voltages, noise, sag, slow contacts, overlaps. */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
#include "buttons.h"
#ifndef DEV
#define DEV .03
#define NOISE 5
#endif
static double u01(void) { return rand() / (RAND_MAX + 1.0); }
static double gauss(void) { return sqrt(-2 * log(u01() + 1e-12)) * cos(6.2831853 * u01()); }
static const double L1[5] = { 213, 403, 733, 1220, 1812 }, L2[4] = { 404, 729, 1220, 1820 };
static double X(const double *l, int n, int m) { double x = 0; for (int i = 0; i < n; i++) if (m >> i & 1) x += l[i] / (3604 - l[i]); return x; }
static double vary1[5], vary2[4], unitv, noise;
static int adc(int which, int m1, int m2, double part) {   /* part: 0..1 of the way from nothing to the full contact */
  double x1 = X(vary1, 5, m1), x2 = X(vary2, 4, m2), x = which ? x2 : x1, rail = 1 / (1 + .0178 * (x1 + x2) * 1.1);
  double r = 3604 * x / (1 + x) * rail * unitv * part * (1 + .0178 * x); r += gauss() * noise; int v = (int)lrint(r); return v < 0 ? 0 : v;
}
static struct buttons B; static uint32_t seen; static int t;
static uint32_t scan(int m1, int m2, int f, double p1, double p2) { t++; return seen = buttons_scan(&B, adc(0, m1, m2, p1), adc(1, m1, m2, p2), f); }
static uint32_t word(int m1, int m2, int f) { static const int id[4] = { B_RDN, B_VDN, B_RUP, B_VUP }; uint32_t m = m1 | (f ? 32 : 0); for (int i = 0; i < 4; i++) if (m2 >> i & 1) m |= 1u << id[i]; return m; }
static void unit(double dev) { unitv = 1 + dev; for (int i = 0; i < 5; i++) vary1[i] = L1[i] * (1 + (u01() - .5) * .008); for (int i = 0; i < 4; i++) vary2[i] = L2[i] * (1 + (u01() - .5) * .008); buttons_init(&B); for (int i = 0; i < 10; i++) scan(0, 0, 0, 1, 1); }
int main(void) {
  long steps = 0, bad = 0, extra = 0, slow = 0, dfu = 0; srand(5);
  for (int d = 0; d < 4000; d++) {
    double dev = (u01() - .5) * 2 * DEV; noise = 1 + (NOISE - 1) * u01(); unit(dev); int m1 = 0, m2 = 0, f = 0;   /* up to DEV away */
    for (int k = 0; k < 40; k++) {
      /* one step of a hand: a button goes down or up. As in the layout: tracks can overlap, Play alone, one of ladder 2 */
      int n1 = m1, n2 = m2, nf = f, r = rand() % 10;
      if (r < 6) { int b = rand() % 5; if (m1 >> b & 1) n1 = m1 & ~(1 << b); else if (b == 4 ? m1 == 0 : (__builtin_popcount(m1) < 2 && !(m1 & 16))) n1 = m1 | 1 << b; else n1 = 0; }
      else if (r < 9) n2 = m2 ? 0 : 1 << rand() % 4; else nf = !f;
      if (n1 && m1 && (n1 & (n1 - 1)) == 0 && (m1 & (m1 - 1)) == 0 && n1 != m1) n1 = 0;
      uint32_t before = seen, want = word(n1, n2, nf); int edge = rand() % 3;
      for (int i = 0; i < edge; i++) { double p = u01(); uint32_t s = scan(n1 | m1, n2 | m2, nf, n1 == m1 ? 1 : .3 + .7 * p, n2 == m2 ? 1 : .3 + .7 * p); if (s != before && s != want) extra++; }
      int got = -1; for (int i = 0; i < 40; i++) { uint32_t s = scan(n1, n2, nf, 1, 1); if (s == want && got < 0) got = i; if (s != want && got >= 0) { extra++; got = 99; } if (s != before && s != want && extra < 9) printf("moment: %d/%d -> %d/%d scan %d shows %x (edge %d)\n", m1, m2, n1, n2, i, s, edge); if (s != before && s != want) extra++; if (s == 9u && want != 9u && before != 9u) dfu++; }
      steps++; if (seen != want) { bad++; if (bad < 6) printf("dev %+.3f noise %.1f: %d/%d -> %d/%d want %x got %x unit %.3f at %.0f\n", dev, noise, m1, m2, n1, n2, want, seen, B.unit, B.one.at); } if (got > 9) slow++;
      m1 = n1; m2 = n2; f = nf;
    }
  }
  printf("hand steps %ld, wrong at the end %ld, wrong for a moment %ld, later than 20 ms %ld, false track 1 + 4: %ld\n", steps, bad, extra, slow, dfu);
  /* track 1 and track 4 at the same moment, on every device: the way to the updater */
  long both = 0, N = 20000; for (long i = 0; i < N; i++) { noise = 1 + (NOISE - 1) * u01(); unit((u01() - .5) * 2 * DEV); int lag = rand() % 12, who = rand() & 1; for (int k = 0; k < lag; k++) scan(who ? 1 : 8, 0, 0, 1, 1); for (int k = 0; k < 40; k++) scan(9, 0, 0, 1, 1); both += seen == 9u; }
  printf("track 1 + 4 seen: %ld of %ld\n", both, N);
  /* the first push after power-on is a long hold of track 4 */
  long four = 0; for (long i = 0; i < N; i++) { noise = 1 + (NOISE - 1) * u01(); unit((u01() - .5) * 2 * DEV); int ok = 1; for (int k = 0; k < 300; k++) { uint32_t s = scan(8, 0, 0, 1, 1); if (k > 5 && s != 8u) ok = 0; } four += ok; }
  printf("track 4 held as the first push: correct %ld of %ld\n", four, N);
  return bad || dfu > 0;
}
