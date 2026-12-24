/*
 * SPDX-License-Identifier: MIT
 *
 * The songs in the chip's own flash: 56 pages of 4096 bytes. What is in them
 * is in the synth core (core.c, "permanent memory").
 */

#ifndef SL_STORE_H_
#define SL_STORE_H_

#include <stdint.h>

/* Starts the slow thread that writes the songs. */
void store_start(void);

/* Before the power goes off, with the sound stopped: write what is left, then
 * the settings of now.
 */
void store_last(void);

/* The slow thread writes the song in synth_obj_buffer() to this place. */
void store_put(int place, int n);
/* The place of the last such song, + 256 if it is written. Below 0 = nothing new. */
int store_answer(void);
/* The song of a place goes to synth_obj_buffer(). Returns its length, 0 = empty,
 * below 0 = try again later.
 */
int store_get(int place);
/* See core_place_info(). 1 = filled, 0 = empty, below 0 = try again later. */
int store_info(int place, uint8_t *info, int16_t *settings);
/* One bit for each place that has changed since the last call. */
uint32_t store_changed(void);

#endif /* SL_STORE_H_ */
