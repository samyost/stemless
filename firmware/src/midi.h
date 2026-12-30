/*
 * SPDX-License-Identifier: MIT
 */

#ifndef SL_MIDI_H_
#define SL_MIDI_H_

#include <stdint.h>

void midi_name(uint8_t string);	/* the number of the text with the name of the port. Before usbd_init() */
void midi_closed(void);		/* the cable is gone: no key stays down */

#endif /* SL_MIDI_H_ */
