/*
 * SPDX-License-Identifier: MIT
 *
 * The real parts of songs: the drums, the bass, the other instruments and the voice, as recordings. They are on the large
 * memory chip, and a thread brings them to the synth, piece by piece: see "real sounds" in core.c.
 *
 * They use only the last 641 MB of the chip: one block with a sign, 1 MB later 20 places with 32 MB each. A place has one file, as
 * the page makes it. Its first block is written last, so a file is complete, or it is not there.
 */

#ifndef SL_REAL_H_
#define SL_REAL_H_

#include <stdbool.h>
#include <stdint.h>

#define REAL_PLACES	20

enum real_chip {
	REAL_LOOKS,		/* it looks what is on the chip */
	REAL_DEAD,		/* the chip does not answer */
	REAL_READY,		/* its last part belongs to this program */
	REAL_FREE,		/* there is nothing in this part: the first file takes it */
	REAL_OTHER,		/* another program has data there. The person must say yes first, see real_yes() */
};
enum real_load { REAL_NOTHING, REAL_COMES, REAL_GOOD, REAL_FAILED, REAL_FULL };

void real_start(void);
void real_stop(void);		/* before the SP-1 turns off: it ends its work, and the chip has no power */

/* A file from the page: its number, and how many blocks it has. Then the blocks 1, 2, 3 and so on, and block 0 at the end */
void real_begin(uint32_t id, uint32_t blocks);
bool real_block(uint32_t n, const uint8_t *data);	/* false = not now, the same again later */
void real_end(void);		/* the page does not send the rest */
void real_yes(void);		/* the person says that the data of the other program can go */
bool real_loads(void);
uint32_t real_left(void);		/* so many blocks of it will still come */

struct real_view {
	uint8_t chip, load;
	uint32_t id, next;		/* the file that comes, or the last one; the next block */
	uint32_t ids[REAL_PLACES];	/* the files that are there, 0 = none */
	uint32_t changes;
};
void real_view(struct real_view *v);
int real_tell(char *s, int size);	/* for a fault report */

#endif /* SL_REAL_H_ */
