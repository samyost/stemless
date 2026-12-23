/*
 * SPDX-License-Identifier: MIT
 *
 * The songs in the chip's own flash: eight pages of 4096 bytes. What is in them
 * is in the synth core (core.c, "permanent memory").
 */

#ifndef SL_STORE_H_
#define SL_STORE_H_

/* Starts the slow thread that writes the songs. */
void store_start(void);

/* Before the power goes off, with the sound stopped: write what is left, then
 * the settings of now.
 */
void store_last(void);

#endif /* SL_STORE_H_ */
