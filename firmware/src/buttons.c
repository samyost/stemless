/*
 * SPDX-License-Identifier: MIT
 */

#include "buttons.h"

/*
 * Voltages of the single buttons (gain 1/6, 0.6 V reference, 12 bit), measured
 * by two projects on two SP-1s, equal to within 1 %: sp1-tape-looper
 * (Copyright (c) 2026 chattock, MIT) and Wakes (Copyright (c) 2026 Adara
 * Barami | Worldwave, MIT). Wakes also found the rule for two or more buttons:
 * each button adds its own x = r / (FULL - r), and together they read
 * FULL * X / (1 + X). FULL and SAG are from its measurements.
 */
#define FULL	3604.0f
#define SAG	0.0178f			/* the supply falls by this part for each unit of X */
#define IDLE	110.0f			/* below: nothing is down */
static const float one_level[5] = { 212, 401, 731, 1218, 1811 };	/* track 1 to 4, Play */
static const float two_level[4] = { 404, 729, 1218, 1819 };		/* rocker down, minus, rocker up, plus */

static float x_of(float r)
{
	return r > 0.0f && r < FULL - 1.0f ? r / (FULL - r) : 0.0f;
}

static float level(const float *lev, int n, int mask)
{
	float x = 0.0f;

	for (int i = 0; i < n; i++) {
		if (mask >> i & 1) {
			x += x_of(lev[i]);
		}
	}
	return FULL * x / (1.0f + x);
}

static float off(float r, float want)	/* how far away, as a part of the level */
{
	float d = (r - want) / want;

	return d < 0.0f ? -d : d;
}

static bool same(float a, float b)	/* the same voltage, apart from noise */
{
	float d = a > b ? a - b : b - a, tol = 0.021f * b;

	return d < (tol > 14.0f ? tol : 14.0f);
}

/* Nothing was down before: one button, or two that came at the same moment. */
static int first(const float *lev, int n, float r)
{
	int best = 0, pair = 0;
	float e1 = 9.0f, e2 = 9.0f;

	for (int i = 0; i < n; i++) {
		float e = off(r, lev[i]);

		if (e < e1) {
			e1 = e;
			best = 1 << i;
		}
		for (int j = i + 1; j < n; j++) {
			int m = 1 << i | 1 << j;

			e = off(r, level(lev, n, m));
			if (e < e2) {
				e2 = e;
				pair = m;
			}
		}
	}
	return e1 > 0.038f && e2 < 0.042f && e2 < e1 ? pair : best;
}

/* Some are down: one more, or one less. -1 = no state fits. */
static int change(const float *lev, int n, int mask, float r)
{
	int best = -1;
	float e0 = 0.022f;

	for (int i = 0; i < n; i++) {
		int m = mask ^ 1 << i;
		float e = m ? off(r, level(lev, n, m)) : 9.0f;

		if (e < e0) {
			e0 = e;
			best = m;
		}
	}
	return best;
}

static void ladder(struct buttons *b, struct ladder *l, const float *lev, int n, float r, bool alone)
{
	int c;

	if (r < IDLE) {
		c = 0;
	} else if (!l->mask) {
		c = first(lev, n, r / b->unit);
	} else if (same(r, l->at)) {
		c = l->mask;
	} else {
		c = change(lev, n, l->mask, r * level(lev, n, l->mask) / l->at);
	}

	if (c == l->mask && c) {
		/* No change. Learn how this SP-1 differs, from one button alone */
		l->at += (r - l->at) * 0.1f;
		if (l->held < 255) {
			l->held++;
		}
		if (alone && l->held > 4 && !(c & (c - 1))) {
			float u = l->at / level(lev, n, c);
			bool near = c > 4 && n == 5;	/* track 4 and Play have a close neighbour */

			if (off(u, 1.0f) < (near ? 0.035f : 0.08f)) {
				b->unit += (u - b->unit) * 0.05f;
			}
		}
	}

	if (c < 0) {
		if (++l->lost < 8) {
			return;			/* between two states: wait */
		}
		c = first(lev, n, r / b->unit);	/* more than one changed: start again */
	}
	l->lost = 0;

	/* Two readings that agree, in the state and in the voltage: a reading in
	 * the middle of a push is not a state
	 */
	if (c != l->cand || (c && !same(r, l->last))) {
		l->cand = (uint8_t)c;
		l->count = 0;
	}
	l->last = r;
	if (l->count < 255) {
		l->count++;
	}
	/* A push needs three readings (6 ms), a release two */
	if (l->count >= (c & ~l->mask ? 3 : 2) && c != l->mask) {
		l->mask = (uint8_t)c;
		l->at = r;
		l->held = 0;
	}
}

void buttons_init(struct buttons *b)
{
	*b = (struct buttons){ .unit = 1.0f, .sag = 1.0f };
}

uint32_t buttons_scan(struct buttons *b, int raw1, int raw2, bool fn)
{
	static const uint8_t two_id[4] = { B_RDN, B_VDN, B_RUP, B_VUP };
	float r1 = (float)raw1, r2 = (float)raw2;
	float x1 = r1 > IDLE ? x_of(r1) : 0.0f, x2 = r2 > IDLE ? x_of(r2) : 0.0f;
	uint32_t m;

	/* The current of one ladder also lowers the other */
	ladder(b, &b->one, one_level, 5, r1 * (1.0f + SAG * x2), x2 == 0.0f);
	ladder(b, &b->two, two_level, 4, r2 * (1.0f + SAG * x1), x1 == 0.0f);
	b->sag = 1.0f + SAG * (x1 + x2);

	if (fn != b->fn_cand) {
		b->fn_cand = fn;
		b->fn_count = 0;
	}
	if (++b->fn_count >= 2) {
		b->fn_count = 2;
		b->fn = b->fn_cand;
	}

	m = b->one.mask | (b->fn ? BIT_OF(B_FUNC) : 0u);
	for (int i = 0; i < 4; i++) {
		if (b->two.mask >> i & 1) {
			m |= BIT_OF(two_id[i]);
		}
	}
	return m;
}

bool buttons_moving(const struct buttons *b)
{
	return b->one.cand != b->one.mask || b->two.cand != b->two.mask || b->one.lost || b->two.lost ||
	       b->one.count < 2 || b->two.count < 2;
}
