/*
 * SPDX-License-Identifier: MIT
 *
 * Stemless: a synth for the Teenage Engineering SP-1.
 */

#include <zephyr/kernel.h>
#include <nrf.h>

#include "board_io.h"
#include "control.h"
#include "inputs.h"
#include "leds.h"
#include "link.h"
#include "safety.h"
#include "usb.h"

/*
 * The bootloader starts this program after each power event. Why?
 * - Function woke the chip up: it must stay down for one second. A short push
 *   in a pocket does nothing.
 * - An update, a restart or the watchdog: go on.
 * - The USB cable was plugged in while the SP-1 was off: show the battery.
 * - Unknown: on with USB power, for example after an update; else off.
 */
static bool turn_on(void)
{
	uint32_t why = safety_reset_reason();

	if (why & POWER_RESETREAS_OFF_Msk) {
		return control_hold_to_start();
	}
	if (why & (POWER_RESETREAS_DOG_Msk | POWER_RESETREAS_SREQ_Msk | POWER_RESETREAS_LOCKUP_Msk)) {
		return true;
	}
	if (board_fn_pressed()) {
		return control_hold_to_start();
	}
	if (why & POWER_RESETREAS_VBUS_Msk) {
		return false;
	}
	return board_usb_power();
}

int main(void)
{
	safety_boot();
	(void)board_io_init();

	if (!turn_on()) {
		control_rest();
	}

	(void)leds_init();
	(void)inputs_init();
	(void)usb_init();
	(void)link_init();
	safety_wdt_feed();

	control_run();
}
