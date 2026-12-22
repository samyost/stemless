/*
 * SPDX-License-Identifier: MIT
 *
 * Buttons. Function has its own pin. All other buttons sit on two resistor
 * ladders, and each ladder is one analog voltage:
 *   ladder 1: track 1 to 4 and Play     ladder 2: rocker and volume
 *
 * A voltage can differ a few percent from one SP-1 to the next. So a button
 * that is added or released is found from the change against the voltage just
 * before, not from fixed limits.
 */

#ifndef SL_BUTTONS_H_
#define SL_BUTTONS_H_

#include <stdbool.h>
#include <stdint.h>

/* The same order as in the synth core */
enum { B_T1, B_T2, B_T3, B_T4, B_PLAY, B_FUNC, B_VDN, B_VUP, B_RDN, B_RUP, B_COUNT };
#define BIT_OF(b)	(1u << (b))
#define B_TRACKS	0x0fu

struct ladder {
	uint8_t mask;		/* the buttons that are down, one bit each */
	uint8_t cand, count;	/* the next state, and how often it was seen */
	uint8_t lost;		/* readings in a row that fit no state */
	uint8_t held;		/* readings in a row that did not change */
	float at;		/* the voltage of the present state */
	float last;		/* the reading before */
};

struct buttons {
	struct ladder one, two;
	uint8_t fn, fn_cand, fn_count;
	float unit;		/* this SP-1 against the measured ones, 1 = the same */
	float sag;		/* what the button current takes from the fader supply */
};

void buttons_init(struct buttons *b);

/* One scan, every 2 ms. Raw 12-bit readings. Returns the buttons that are down. */
uint32_t buttons_scan(struct buttons *b, int raw1, int raw2, bool fn);

/* True while a button goes down or up: do not trust the faders then. */
bool buttons_moving(const struct buttons *b);

#endif /* SL_BUTTONS_H_ */
