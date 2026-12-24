/*
 * SPDX-License-Identifier: MIT
 *
 * Bluetooth headphones. The SP-1 has a Bluetooth module (CYBT-353027-02) that
 * listens to the same sound data as the two sound chips. This file wakes the
 * module up and tells its own factory program to send the sound to a pair of
 * headphones or to a speaker. It never changes the memory of the module.
 *
 * The messages, their order and the pins are from SP-Mix v0.2.0
 * (https://github.com/chillingartist/sp-mix), Copyright (c) 2026 chillingartist,
 * MIT, tested there on a real SP-1. See NOTICE.md.
 */

#ifndef SL_BT_H_
#define SL_BT_H_

#include <stdbool.h>
#include <stdint.h>

enum bt_view {
	BT_OFF,
	BT_JOINING,		/* it calls the headphones that it knows, or the new ones */
	BT_SEARCHING,		/* it looks for headphones that are in pairing mode */
	BT_ON,			/* the headphones play */
	BT_DEAD,		/* the module does not answer: this stays for two seconds */
	BT_FOUND,		/* it has found new headphones, and it connects to them */
};

/* Reads the saved headphones. If Bluetooth was on, it calls them. */
void bt_start(void);

/* Every 2 ms from the control loop. */
void bt_step(uint32_t now);

enum bt_want {
	BT_GO_OFF,
	BT_GO_ON,		/* it calls the headphones that it knows, and searches if they do not answer */
	BT_GO_NEW,		/* it searches at once: a person wants to use other headphones */
};
void bt_switch(enum bt_want to);

enum bt_view bt_view(void);
bool bt_asked(void);		/* a person switched it on, in this moment or not long ago */

/* True once, after the headphones went away by themselves. */
bool bt_lost(void);

/* From the slow thread, and once before the power goes off: saves what is new. */
void bt_save(bool last);

/* From the slow thread: if the module does not answer, this finds out what it does, for the fault text. */
void bt_probe(void);

/* Before the power goes off. */
void bt_down(void);

/* The name of the headphones that it knows or has just found, "" = none, or they have no name. */
#define BT_NAME		20
bool bt_known(char name[BT_NAME + 1]);

/* The chip works, but the program in it is not the original one: another firmware has changed it. */
bool bt_changed(void);

/* For the fault text: the version of the module's program, its groups of
 * functions and the last messages from it. Returns the length.
 */
int bt_tell(char *out, int size);
/* What bt_probe() has found, 0 = nothing to tell. */
int bt_probe_tell(char *out, int size);

#endif /* SL_BT_H_ */
