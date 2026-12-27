/*
 * SPDX-License-Identifier: MIT
 *
 * The songs in the chip's own flash: 56 pages of 4096 bytes. What is in them
 * is in the synth core (core.c, "permanent memory").
 */

#ifndef SL_STORE_H_
#define SL_STORE_H_

#include <stdbool.h>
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
/* The file with the recordings of this saved song, 0 = it has none: see core_place_real(). False = the memory is busy for too long */
bool store_real(int place, uint32_t *id);
/* One bit for each place that has changed since the last call. */
uint32_t store_changed(void);

/* The Bluetooth headphones: who they are, and their key. They have a page of their own. */
#define BT_KEYS		256
struct bt_saved {
	uint8_t known, on;	/* on: call them when the SP-1 starts */
	uint8_t who[6];		/* their address, the last number first */
	char name[20];		/* with zeros at the end, if it is shorter */
	uint16_t nkeys;
	uint8_t spare[5];
	uint8_t head[5];	/* free: the start of the message that gives the key to the module */
	uint8_t keys[BT_KEYS];
};
void store_bt_read(struct bt_saved *b);
void store_bt_take(const struct bt_saved *b);	/* makes a copy, and ... */
void store_bt_write(void);			/* ... writes it. This needs 0.2 s */
void store_bt_switch(bool on);

#endif /* SL_STORE_H_ */
