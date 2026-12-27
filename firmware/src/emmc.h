/*
 * SPDX-License-Identifier: MIT
 *
 * The large memory chip of the SP-1: 4 GB, for the recordings of single sounds.
 * One thread uses it, see real.c. All waits have an end.
 */

#ifndef SL_EMMC_H_
#define SL_EMMC_H_

#include <stdbool.h>
#include <stdint.h>

#define EMMC_BLOCK	512u

/* Power, and then the chip says who it is: 20 ms, or one second if it does not answer. False = it does not work */
bool emmc_start(void);
bool emmc_ready(void);
uint32_t emmc_blocks(void);			/* its size */

bool emmc_read(uint32_t block, void *to);	/* one block, to the RAM. False = it cannot be read, after three tries */

/* A block to write: first into emmc_frame(), 512 bytes, and then emmc_write(). Blocks that follow each other are fast.
 * emmc_flush() ends such a row, and only then all of them are safe
 */
uint8_t *emmc_frame(void);
bool emmc_write(uint32_t block);
bool emmc_flush(void);

void emmc_stop(void);				/* no power, and its pins are free. Always possible */

struct emmc_counts {
	uint32_t tries;		/* orders that needed more than one try */
	uint32_t wrong;		/* blocks that came with an error, and then again */
	uint32_t refused;	/* blocks that the chip did not take, and then again */
	uint32_t late;		/* the chip did not come to an end in time */
};
extern struct emmc_counts emmc_counts;

#endif /* SL_EMMC_H_ */
