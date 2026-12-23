/* a simple synthesizer for the training music: pads, leads, basses and short sounds like those of electronic music. Each note: up to 7 detuned waves, a filter with an envelope, a loudness envelope */
#include <math.h>
#include <string.h>
#include <stdlib.h>
typedef struct { float wave, width, det, spread, cut, env, dec, res, a, d, s, r, vib, sub, noise, pan, glide; int n; } Snd;
static unsigned rs = 1; static float rnd(void) { rs = rs * 1664525u + 1013904223u; return (int)rs / 2147483648.f; }
static float blep(float t, float d) { if (t < d) { t /= d; return t + t - t * t - 1.f; } if (t > 1.f - d) { t = (t - 1.f) / d; return t * t + t + t + 1.f; } return 0.f; }
/* ev: start (s), length (s), note, loudness. out: L R L R ... */
void part_render(const float *ev, int ne, const Snd *q, float sr, float *out, int n, unsigned seed) {
  rs = seed | 1; float last = -1;
  for (int e = 0; e < ne; e++, ev += 4) {
    int i0 = (int)(ev[0] * sr), len = (int)(ev[1] * sr), rel = (int)(q->r * sr * 5); float ph[8], det[8], pl[8], pr[8], f0 = 440.f * powf(2.f, (ev[2] - 69.f) / 12.f); int m = q->n < 1 ? 1 : q->n > 7 ? 7 : q->n;
    for (int k = 0; k < m; k++) { ph[k] = rnd() * .5f + .5f; float u = m > 1 ? 2.f * k / (m - 1) - 1.f : 0.f; det[k] = powf(2.f, u * q->det / 1200.f); float p = q->pan + u * q->spread; p = p < -1 ? -1 : p > 1 ? 1 : p; pl[k] = cosf((p + 1) * .7853982f); pr[k] = sinf((p + 1) * .7853982f); }
    float l1 = 0, l2 = 0, r1 = 0, r2 = 0, amp = 0, sp = 0, g = ev[3] / sqrtf((float)m), from = last > 0 && q->glide > 0 ? last - ev[2] : 0; last = ev[2]; int hold = 1; float ra = 0;
    for (int i = 0; i < len + rel; i++) {
      if (i0 + i >= n) break; if (i0 + i < 0) continue; float t = i / sr;
      if (i < len) { amp = t < q->a ? t / q->a : q->s + (1.f - q->s) * expf(-(t - q->a) / q->d); ra = amp; } else { if (hold) hold = 0; amp = ra * expf(-(t - len / sr) / q->r); if (amp < 1e-4f) break; }
      float bend = from * expf(-t / (q->glide + 1e-4f)) + (t > .25f ? q->vib * sinf(33.f * t) : 0), f = f0 * powf(2.f, bend / 12.f) / sr, L = 0, R = 0;
      for (int k = 0; k < m; k++) { float d = f * det[k]; ph[k] += d; if (ph[k] >= 1) ph[k] -= 1; float w; if (q->wave < .5f) { w = 2 * ph[k] - 1 - blep(ph[k], d); } else { float o = ph[k] + q->width; if (o >= 1) o -= 1; w = (ph[k] < 1 - q->width ? -1.f : 1.f); w += blep(o, d) - blep(ph[k], d) ; w = -w; } L += w * pl[k]; R += w * pr[k]; }
      if (q->sub > 0) { sp += f * .5f; if (sp >= 1) sp -= 1; float s = sinf(6.2831853f * sp) * q->sub * m * .5f; L += s; R += s; } if (q->noise > 0) { L += rnd() * q->noise; R += rnd() * q->noise; }
      float fc = q->cut * powf(2.f, q->env * expf(-t / q->dec)) / sr; fc = fc > .4f ? .4f : fc; float h = 2.f * sinf(3.1415927f * fc), z = q->res;
      for (int two = 0; two < 2; two++) { l1 += h * .5f * (L - l2 - z * l1); l2 += h * .5f * l1; r1 += h * .5f * (R - r2 - z * r1); r2 += h * .5f * r1; }
      out[2 * (i0 + i)] += l2 * amp * g; out[2 * (i0 + i) + 1] += r2 * amp * g;
    }
  }
}
