/*
 * SPDX-License-Identifier: MIT
 *
 * From SP-Mix (https://github.com/chillingartist/sp-mix), Copyright (c) 2026
 * chillingartist, tested there on an SP-1. Changed: only the fader filter is used. See NOTICE.md.
 */
/*
 * Fader conditioning (median of 3, one-pole low pass, hysteresis) and
 * soft takeover ("pickup") for faders whose stored value no longer matches
 * their physical position.
 */

#ifndef SL_FADER_H_
#define SL_FADER_H_

#include <stdbool.h>
#include <stdint.h>

#define FADER_MAX	1023
/*
 * Raw SAADC range of the fader track (ends are clamped). Measured on an
 * SP-1: 0 at the bottom, 3700-3820 at the top, down to ~3620 while a ladder
 * button loads the shared supply.
 */
#define FADER_RAW_LO	60
#define FADER_RAW_HI	3600

struct fader {
	int16_t hist[3];
	uint8_t idx;
	float lpf;
	uint16_t out;
	bool init;
};

void fader_init(struct fader *f);

/*
 * Feed one raw sample; returns the conditioned position 0..FADER_MAX.
 * @alpha is the low-pass coefficient per sample (0..1].
 */
uint16_t fader_update(struct fader *f, int raw, float alpha);

#endif /* SL_FADER_H_ */
