/*
 * SPDX-License-Identifier: MIT
 */

#include <errno.h>
#include <math.h>
#include <string.h>

#include <zephyr/drivers/pwm.h>

#include "leds.h"

/* The side lights are wired from Play (led_p1) down to Function (led_p4) */
static const struct pwm_dt_spec leds[LEDS_COUNT] = {
	PWM_DT_SPEC_GET(DT_NODELABEL(led_t1)), PWM_DT_SPEC_GET(DT_NODELABEL(led_t2)),
	PWM_DT_SPEC_GET(DT_NODELABEL(led_t3)), PWM_DT_SPEC_GET(DT_NODELABEL(led_t4)),
	PWM_DT_SPEC_GET(DT_NODELABEL(led_p4)), PWM_DT_SPEC_GET(DT_NODELABEL(led_p3)),
	PWM_DT_SPEC_GET(DT_NODELABEL(led_p2)), PWM_DT_SPEC_GET(DT_NODELABEL(led_p1)),
};

static uint16_t duty[256];		/* parts of 8192 */
static uint8_t current[LEDS_COUNT];
static bool ready;

int leds_init(void)
{
	if (ready) {
		return 0;
	}
	/* The synth uses low values for a faint glow, so this curve is a little
	 * flatter than the usual 2.2
	 */
	for (int i = 0; i < 256; i++) {
		duty[i] = (uint16_t)(powf((float)i / 255.0f, 1.9f) * 8192.0f + (i ? 12.0f : 0.0f));
		duty[i] = MIN(duty[i], 8192);
	}
	for (int i = 0; i < LEDS_COUNT; i++) {
		if (!pwm_is_ready_dt(&leds[i])) {
			return -ENODEV;
		}
		(void)pwm_set_pulse_dt(&leds[i], 0);
		current[i] = 0;
	}
	ready = true;

	return 0;
}

void leds_set(const uint8_t level[LEDS_COUNT])
{
	if (!ready) {
		return;
	}
	for (int i = 0; i < LEDS_COUNT; i++) {
		if (level[i] != current[i]) {
			current[i] = level[i];
			(void)pwm_set_pulse_dt(&leds[i], leds[i].period / 1000u * duty[level[i]] / 8192u * 1000u);
		}
	}
}

void leds_all(uint8_t level)
{
	uint8_t l[LEDS_COUNT];

	memset(l, level, sizeof(l));
	leds_set(l);
}

void leds_side_bar(uint8_t out[LEDS_COUNT], uint32_t percent, uint8_t level)
{
	for (uint32_t i = 0; i < 4; i++) {
		uint32_t at = i * 25u, part = percent <= at ? 0u : MIN((percent - at) * 4u, 100u);

		out[4 + i] = (uint8_t)(level * part / 100u);
	}
}
