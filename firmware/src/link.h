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
 *   'S' the state, 71 bytes, 40 times each second: see struct wire_state. Before version 0.16 it had 69 bytes, before 0.12 65, before 0.11 56, and before 0.10 53
 *   'P' settings: 48 + 7 + 4 + 4 numbers of 16 bits, after each change
 *   'N' notes: 5 bytes for each changed step: channel * 16 + step, 4 notes
 *   'M' the loops of the present settings: 4, this part, from 0, how many parts, 0 = no
 *       loops, and 66 numbers of 16 bits
 *   'Q' the settings of a song: its place, 0 to 15, then 1, and 65 numbers of 16 bits
 *   'L' a place, after its 'Q' if it is filled: 0 to 15, and 46 bytes as in core_place_info()
 *       in core.c. All places after 'h', and then each one that changes
 *   'O' a full song: its place, this part, from 0, how many parts, the length in numbers, and
 *       66 numbers of 16 bits. See obj_make() in core.c
 *   'A' a song from the page has arrived: its place, or 255 = it plays now; 1 = good, 0 = it
 *       is not a song
 *   'E' the band mode, after each change: two numbers of 32 bits, 22 and 23 of core_more().
 *       Bit 13 of the first one: the simple controls. Bits 14 to 17: the two options. Bits 18 to 21:
 *       the sounds that get MIDI notes now
 *   'Z' the Bluetooth headphones, after each change: enum bt_view in bt.h; 1 = it knows a pair of
 *       headphones, + 2 = the Bluetooth chip works, but it does not have its original program;
 *       and their name (20 letters)
 *   'R' the recordings of single sounds, after each change: the memory chip, enum real_chip in real.h; the file that comes,
 *       enum real_load; how many files are there; the number of the file that comes, or of the last one, and its next block; and the
 *       numbers of all files that are there. Each number has 32 bits
 *   'T' text for a fault report
 * From the page (versions before 0.11 had 'm', 'k', 'w' and 'l' for songs, see usb.js):
 *   'h' hello: send everything again      'd' send the text for a fault report
 *   'p' a full song, the same as 'O'. Its place, or 255 = play it now. With 255, a row of
 *       numbers without piece 1 changes only its pieces in the present song (an own sound, the
 *       end, the name, single settings, or a new version of a sound), and the music goes on
 *   'o' send the full song of this place, or the present song with 255
 *   'c' empty this place
 *   'v' the versions of a sound: its channel, 0 to 3, and what to do, see core_version()
 *   'n' notes from a keyboard at the page: MIDI messages of 3 bytes each, see core_midi() in
 *       core.c. When the page is gone, all keys are up. From version 0.20
 *   'q' the page records with its microphone. 2 to 5: this sound (0 to 3) is silent from the next
 *       bar on. 1: the music goes on without any sound. 0: all sounds play again, which also happens
 *       after 45 s, or when the page is gone
 *   'b' Bluetooth: 0 = off, 1 = on, 2 = search for other headphones (enum bt_want in bt.h)
 *   'r' 0 or 1: the fader rule            'e' 0 or 1: the band mode
 *   'a' the mode of this SP-1: 0 = simple, 1 = full, 2 = band
 *   'x' an option: 1 = the loudest volume, 2 = when it turns off while a song plays; and its
 *       value, see core_option() in core.c
 *   'F' a file with recordings, see "real sounds" in core.c. 0: a new file, its number and how many blocks it has. The SP-1 answers with 'R'.
 *       1: a block, its number and 512 bytes: first 1, 2, 3 and so on, and 0 at the end. 2: the data of another program in the
 *       memory chip can go. 3: the page does not send the rest
 *   'B' "oot!": restart in the updater
 */

#ifndef SL_LINK_H_
#define SL_LINK_H_

#include <stdbool.h>
#include <stdint.h>

#define SL_NAME		"Stemless"
#define SL_VERSION	"0.20.0"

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
#define LINK_BT		0x80	/* the sound goes to Bluetooth headphones */

int link_init(void);
void link_update(const struct link_info *i);
void link_line_state(void);	/* the port was opened or closed */
void link_closed(void);
bool link_open(void);
void link_wake(void);		/* a block of a file has gone to the memory chip */
uint32_t link_ahead(void);	/* for the cable: how long can the next transfer from the computer be? */

#endif /* SL_LINK_H_ */
