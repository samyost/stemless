/*
 * SPDX-License-Identifier: MIT
 *
 * What the SP-1 and the web page say to each other.
 *
 * Each frame is one type byte, the data, and a CRC-8 (polynomial 0x07), coded
 * with COBS, and then a zero byte. The page also sends a zero byte first: it
 * ends a broken frame. All numbers are little-endian.
 *
 * From the SP-1:
 *   'H' version of this protocol (1), then text: name, version, build
 *   'S' the state, 56 bytes, 40 times each second: see struct wire_state. Before version 0.10, the last 3 bytes were not there
 *   'P' settings: 48 + 7 + 4 + 4 numbers of 16 bits, after each change
 *   'N' notes: 5 bytes for each changed step: channel * 16 + step, 4 notes
 *   'M' loops: 0 to 3 = a song, 4 = the present settings; this part, from 0; how many
 *       parts, 0 = no loops; 66 numbers of 16 bits. For a song, before its 'G'
 *   'K' a long song: 0 to 3 = the song; this part, from 0; how many parts, 0 = it is not a long
 *       song; 66 numbers of 16 bits. Before its 'M' and 'G'
 *   'G' one song: number, 1 = filled, 65 numbers of 16 bits
 *   'E' the easy mode, after each change: two numbers of 32 bits, 22 and 23 of core_more()
 *   'T' text for a fault report
 * From the page:
 *   'h' hello: send everything again      'd' send the text for a fault report
 *   'm' loops, the same as 'M': for the next 'w' or 'l'
 *   'k' a long song, the same as 'K', or 4 for the next 'l'
 *   'w' number, 65 numbers: save a song   'l' 65 numbers: play these settings
 *   'r' 0 or 1: the fader rule            'e' 0 or 1: the easy mode
 *   'B' "oot!": restart in the updater
 */

#ifndef SL_LINK_H_
#define SL_LINK_H_

#include <stdbool.h>
#include <stdint.h>

#define SL_NAME		"Stemless"
#define SL_VERSION	"0.10.0"

struct link_info {		/* from the control loop */
	uint16_t pos[4];	/* faders, 0..1023 */
	uint16_t batt_mv;
	uint8_t flags;		/* LINK_* */
	uint16_t raw1, raw2;	/* the button ladders, for a fault report */
	float unit;
};
#define LINK_POWER	0x01	/* USB power */
#define LINK_CHARGING	0x02
#define LINK_PHONES	0x04
#define LINK_SPEAKER	0x08
#define LINK_SOUND	0x10	/* the sound chips work */
#define LINK_RULE	0x20	/* faders: 0 = jump, 1 = catch */
#define LINK_EASE	0x40	/* the processor is late: chords have fewer notes */

int link_init(void);
void link_update(const struct link_info *i);
void link_line_state(void);	/* the port was opened or closed */
void link_closed(void);
bool link_open(void);

#endif /* SL_LINK_H_ */
