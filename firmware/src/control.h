/*
 * SPDX-License-Identifier: MIT
 *
 * The control loop (main thread, 500 times each second): buttons and faders
 * to the synth, lights, headphones, power, the watchdog, and the way back to
 * the updater.
 */

#ifndef SL_CONTROL_H_
#define SL_CONTROL_H_

#include <stdbool.h>
#include <stdint.h>

#include <zephyr/toolchain.h>

enum ctrl_cmd {
	CTRL_BOOTLOADER,
	CTRL_RULE,		/* arg: 0 = jump, 1 = catch */
};

/* From another thread */
void control_post(enum ctrl_cmd cmd, int arg);

/* Starts the sound and runs the loop. Never returns. */
FUNC_NORETURN void control_run(void);

/* Off. With USB power, the SP-1 shows the battery and waits for Function;
 * without, the chip goes to sleep. Never returns.
 */
FUNC_NORETURN void control_rest(void);

/* Function must be held for one second. True = turn on. */
bool control_hold_to_start(void);

#endif /* SL_CONTROL_H_ */
