/*
 * SPDX-License-Identifier: MIT
 *
 * From SP-Mix (https://github.com/chillingartist/sp-mix), Copyright (c) 2026
 * chillingartist, tested there on an SP-1. Changed: only the fader filter is used. See NOTICE.md.
 */

#include <math.h>

#include "fader.h"

#ifndef CLAMP
#define CLAMP(v, lo, hi) ((v) < (lo) ? (lo) : (v) > (hi) ? (hi) : (v))
#endif

/* Output moves only when the filtered value is this far away. */
#define HYSTERESIS 3.0f

void fader_init(struct fader *f)
{
	f->idx = 0;
	f->lpf = 0.0f;
	f->out = 0;
	f->init = false;
}

static int median3(int a, int b, int c)
{
	if (a > b) {
		int t = a;

		a = b;
		b = t;
	}
	if (b > c) {
		b = c;
	}

	return a > b ? a : b;
}

uint16_t fader_update(struct fader *f, int raw, float alpha)
{
	float pos, target;
	int m;

	if (!f->init) {
		f->hist[0] = f->hist[1] = f->hist[2] = (int16_t)raw;
	} else {
		f->hist[f->idx] = (int16_t)raw;
		f->idx = (uint8_t)((f->idx + 1) % 3);
	}
	m = median3(f->hist[0], f->hist[1], f->hist[2]);

	pos = (float)(CLAMP(m, FADER_RAW_LO, FADER_RAW_HI) - FADER_RAW_LO) *
	      (float)FADER_MAX / (float)(FADER_RAW_HI - FADER_RAW_LO);

	if (!f->init) {
		f->lpf = pos;
		f->out = (uint16_t)(pos + 0.5f);
		f->init = true;
		return f->out;
	}

	f->lpf += (pos - f->lpf) * alpha;
	target = f->lpf;

	/* Always reach the end stops exactly. */
	if (target < 1.0f) {
		f->out = 0;
	} else if (target > (float)FADER_MAX - 1.0f) {
		f->out = FADER_MAX;
	} else if (fabsf(target - (float)f->out) >= HYSTERESIS) {
		f->out = (uint16_t)(target + 0.5f);
	}

	return f->out;
}
