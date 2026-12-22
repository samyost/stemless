/*
 * SPDX-License-Identifier: MIT
 *
 * The USB device: one serial port.
 */

#ifndef SL_USB_H_
#define SL_USB_H_

#include <stdbool.h>

int usb_init(void);
void usb_watch(void);		/* once each second */
bool usb_configured(void);	/* a computer has found the SP-1 */
void usb_shutdown(void);

#endif /* SL_USB_H_ */
