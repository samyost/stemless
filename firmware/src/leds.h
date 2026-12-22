/*
 * SPDX-License-Identifier: MIT
 *
 * The 8 lights: 0 to 3 = above the track buttons, 4 to 7 = on the side, from
 * the Function button (4) up to Play (7). The same order as in the synth core.
 */

#ifndef SL_LEDS_H_
#define SL_LEDS_H_

#include <stdint.h>

#define LEDS_COUNT	8

int leds_init(void);
void leds_set(const uint8_t level[LEDS_COUNT]);		/* 0..255, as the eye sees it */
void leds_all(uint8_t level);
/* The four side lights as a bar, 0..100 % */
void leds_side_bar(uint8_t out[LEDS_COUNT], uint32_t percent, uint8_t level);

#endif /* SL_LEDS_H_ */
