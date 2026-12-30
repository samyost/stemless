/*
 * SPDX-License-Identifier: MIT
 */

#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/sys/reboot.h>
#include <nrf.h>

#include "board_io.h"
#include "bt.h"
#include "buttons.h"
#include "codec.h"
#include "control.h"
#include "fader.h"
#include "inputs.h"
#include "leds.h"
#include "link.h"
#include "real.h"
#include "safety.h"
#include "store.h"
#include "synth.h"
#include "usb.h"

#define TICK_MS		2
#define START_HOLD_MS	1000		/* Function, to turn on */
#define OFF_SHOW_MS	1200		/* Function alone: the side lights start to go out ... */
#define OFF_HOLD_MS	3000		/* ... and the SP-1 turns off */
#define FORCE_OFF_MS	30000		/* Function, whatever else happens: always off */
#define UPDATER_SHOW_MS	500		/* track 1 + track 4: the track lights fill ... */
#define UPDATER_HOLD_MS	3000		/* ... and the updater starts */
#define IDLE_OFF_MS	(10 * 60 * 1000)	/* no music, and nobody touches it: save and turn off */
#define PLAY_OFF_MS(o)	((o) == 2 ? UINT32_MAX : ((o) == 1 ? 30U : 60U) * 60 * 1000)	/* the same while the music plays: the person chooses */
#define SETTLE_TICKS	10		/* after a button: 20 ms until the faders count again */
#define SCAN_LOST_MS	40		/* no readings: the buttons count as released ... */
#define SCAN_FAIL_MS	1000		/* ... and then restart */
#define JACK_MS		50
#define PHONES_VOLUME	9		/* the first volume for headphones, 0..16 */
#define BT_VOLUME	11		/* and for Bluetooth: they have a volume of their own too */
#define BT_SHOW_MS	250		/* minus + plus: the side lights start to fill, or to go out ... */
#define BT_HOLD_MS	1000		/* ... and Bluetooth is on, or off */
#define BT_NEW_MS	3000		/* still held: it searches for other headphones */
#define BT_CUE_MS	1200		/* the side lights blink: the headphones are there */
#define BT_GONE_MS	5000		/* the headphones went away: no sound for this time */
#define BATT_SHOW_MS	1200		/* the battery on the side lights, after the start */
/* The battery: raw * 3600 mV / 4095 * 2.005 (divider measured by Wakes) */
#define BATT_MV(raw)	((uint32_t)(raw) * 7218u / 4095u)
#define BATT_EMPTY_MV	3200u		/* below, for 20 s on battery: save and turn off */
#define BATT_REAL_MV	2400u		/* below: not a real reading */

struct cmd {
	uint8_t type;
	int8_t arg;
};
K_MSGQ_DEFINE(ctrl_q, sizeof(struct cmd), 8, 4);

static struct buttons btn;
static struct fader faders[4];
static struct raw_inputs raw;
static uint16_t pos[4], sent[4], mark[4];
static uint32_t down;			/* the buttons as the synth knows them */
static uint8_t settle = SETTLE_TICKS;
static bool fn_wait;			/* Function is still held from the start: not yet for the synth */
static uint32_t now, last_scan;
static uint32_t last_touch, last_music;	/* a person did something; the music played */
static uint32_t batt_mv;
static bool rule;
static bool locked;			/* for a pocket: only Function alone, and track 1 + track 4, do something */

enum { OUT_SPEAKER, OUT_PHONES, OUT_BT };
static bool phones, phones_known, speaker;
static uint8_t output;					/* where the sound goes now */
static uint8_t volume[3] = { 13, PHONES_VOLUME, BT_VOLUME };	/* each output has its own */
static uint8_t volume_was;				/* before the first of the two volume buttons went down */

void control_post(enum ctrl_cmd type, int arg)
{
	struct cmd c = { .type = (uint8_t)type, .arg = (int8_t)arg };

	(void)k_msgq_put(&ctrl_q, &c, K_NO_WAIT);
}

/* ---------- power ---------- */

/* 0..100 % of a resting lithium cell, coarse: it only drives four lights */
static uint32_t batt_percent(uint32_t mv)
{
	static const uint16_t curve[][2] = {
		{ 3300, 0 }, { 3500, 5 }, { 3620, 10 }, { 3700, 20 }, { 3740, 30 }, { 3780, 40 },
		{ 3820, 50 }, { 3880, 60 }, { 3950, 70 }, { 4000, 80 }, { 4100, 90 }, { 4180, 100 },
	};

	if (mv <= curve[0][0]) {
		return 0;
	}
	for (size_t i = 1; i < ARRAY_SIZE(curve); i++) {
		if (mv < curve[i][0]) {
			return curve[i - 1][1] + (mv - curve[i - 1][0]) * (uint32_t)(curve[i][1] - curve[i - 1][1]) /
							 (uint32_t)(curve[i][0] - curve[i - 1][0]);
		}
	}
	return 100;
}

static void batt_take(void)
{
	uint32_t mv = BATT_MV(raw.battery);

	batt_mv = batt_mv ? (batt_mv * 31u + mv) / 32u : mv;
}

bool control_hold_to_start(void)
{
	(void)leds_init();
	for (uint32_t t = 0; t < START_HOLD_MS; t += 10) {
		uint8_t l[LEDS_COUNT] = { 0 };

		safety_wdt_feed();
		if (!board_fn_pressed()) {
			leds_all(0);
			return false;
		}
		/* A short push shows nothing; then the track lights fill */
		for (uint32_t i = 0; i < 4 && t >= 200; i++) {
			uint32_t at = 200 + i * 200;

			l[i] = (uint8_t)(t <= at ? 0 : MIN((t - at) * 255u / 200u, 255u));
		}
		leds_set(l);
		k_msleep(10);
	}
	return true;
}

static void wait_fn_release(void)
{
	while (board_fn_pressed()) {
		safety_wdt_feed();
		k_msleep(20);
	}
	k_msleep(60);
}

FUNC_NORETURN void control_rest(void)
{
	(void)leds_init();
	leds_all(0);
	wait_fn_release();
	(void)inputs_init();
	batt_mv = 0;

	/* With USB power, sleep would have no way to wake up. So stay awake */
	for (uint32_t t = 0; board_usb_power(); t += 20) {
		uint8_t l[LEDS_COUNT] = { 0 };
		bool charging = board_charging();
		uint32_t wave = (t / 20) % 100;		/* two seconds */

		safety_wdt_feed();
		if (inputs_scan(&raw) == 0) {
			batt_take();
		}
		wave = wave < 50 ? wave : 100 - wave;
		leds_side_bar(l, charging ? MAX(batt_percent(batt_mv), 12u) : 100u,
			      (uint8_t)(charging ? 40u + wave : 60u));
		leds_set(l);

		if (board_fn_pressed() && control_hold_to_start()) {
			leds_all(0);
			sys_reboot(SYS_REBOOT_WARM);	/* a clean start */
		}
		k_msleep(20);
	}

	leds_all(0);
	inputs_shutdown();
	wait_fn_release();
	board_prepare_system_off();
	safety_system_off();
}

/* The sound fades out, then the sound chips go off, then the settings are saved */
static void quiet(void)
{
	safety_wdt_feed();
	synth_stop();
	safety_wdt_feed();
	codec_power_down();
	bt_save(true);
	bt_down();
	safety_wdt_feed();
	real_stop();
	safety_wdt_feed();
	store_last();
}

static FUNC_NORETURN void power_off(void)
{
	leds_all(0);
	quiet();
	usb_shutdown();
	inputs_shutdown();
	control_rest();
}

static FUNC_NORETURN void updater(void)
{
	static const uint8_t four[LEDS_COUNT] = { 255, 255, 255, 255, 0, 0, 0, 0 };

	leds_set(four);
	quiet();
	usb_shutdown();
	safety_enter_bootloader();
}

/* ---------- buttons and faders ---------- */

static void buttons_out(uint32_t mask)
{
	uint32_t diff = mask ^ down;

	/* Releases first: the synth must not see two of one group at once */
	for (int up = 1; up >= 0; up--) {
		for (int b = 0; b < B_COUNT; b++) {
			if ((diff & BIT_OF(b)) && up == ((mask & BIT_OF(b)) == 0)) {
				synth_post(M_BUTTON, b, !up);
			}
		}
	}
	if (diff && !locked) {
		last_touch = now;
	}
	down = mask;
}

/* ---------- Bluetooth: minus and plus together, for one second; or for three, to use other headphones ---------- */

static uint32_t bt_since, bt_cue;
static bool bt_both;
static uint8_t bt_done;

/* The synth does not see the two buttons then: the volume stays as it was */
static uint32_t bt_buttons(uint32_t mask)
{
	const uint32_t two = BIT_OF(B_VDN) | BIT_OF(B_VUP);
	struct synth_view v;

	if (locked && !bt_both) {
		return mask;
	}
	if ((mask & two) && !(down & two) && !bt_both) {
		synth_view(&v);
		volume_was = v.volume;
	}
	if ((mask & two) == two && !(mask & ~two) && !bt_both) {
		bt_both = true;
		bt_done = 0;
		bt_since = now;
		synth_post(M_VOLUME, 0, volume_was);
	}
	if (bt_both) {
		last_touch = now;
		if ((mask & two) != two) {
			bt_done = 2;				/* one of them is up: no more for this push */
		} else if (bt_done == 0 && now - bt_since >= BT_HOLD_MS) {
			bt_done = 1;
			bt_switch(bt_view() == BT_OFF || bt_view() == BT_DEAD ? BT_GO_ON : BT_GO_OFF);
		} else if (bt_done == 1 && now - bt_since >= BT_NEW_MS) {
			bt_done = 2;
			bt_switch(BT_GO_NEW);
		}
		bt_both = (mask & two) != 0;		/* until both are up again */
		mask &= ~two;
	}
	return mask;
}

/* On the side lights, l[4] (next to Function) to l[7] */
static void bt_lights(uint8_t l[LEDS_COUNT], bool playing)
{
	enum bt_view b = bt_view();
	uint32_t t = now - bt_since;

	if (bt_both && !bt_done && t >= BT_SHOW_MS) {
		uint32_t part = MIN((t - BT_SHOW_MS) * 100u / (BT_HOLD_MS - BT_SHOW_MS), 100u);

		leds_side_bar(l, b == BT_OFF || b == BT_DEAD ? part : 100u - part, 255);
	} else if (b == BT_DEAD) {
		leds_side_bar(l, 100, now & 128 ? 200 : 0);
	} else if (b == BT_ON && now - bt_cue < BT_CUE_MS) {
		leds_side_bar(l, 100, (now - bt_cue) % 400 < 200 ? 255 : 0);
	} else if ((b == BT_SEARCHING || b == BT_JOINING || b == BT_FOUND) && (bt_asked() || !playing)) {
		if (b == BT_SEARCHING) {		/* one light runs */
			memset(l + 4, 0, 4);
			l[4 + now / 110 % 4] = 255;
		} else {				/* the headphones do not answer yet: all four, slowly */
			uint32_t w = now % 1000;

			leds_side_bar(l, 100, (uint8_t)((w < 500 ? w : 1000 - w) * 180u / 500u));
		}
	}
}

static void read_inputs(void)
{
	int err = inputs_scan(&raw);
	uint32_t mask;

	if (err) {
		/* Still busy, or a failed scan that the driver starts again */
		if (now - last_scan > SCAN_LOST_MS) {
			settle = SETTLE_TICKS;
			buttons_out(raw.fn && !fn_wait ? BIT_OF(B_FUNC) : 0u);
		}
		if (now - last_scan > SCAN_FAIL_MS) {
			struct safety_fault f;

			safety_last_fault(&f);
			if (f.culprit != SAFETY_CULPRIT_INPUTS) {
				quiet();
				safety_reset(SAFETY_CULPRIT_INPUTS);
			}
		}
		return;
	}
	last_scan = now;
	batt_take();

	mask = buttons_scan(&btn, raw.ladder1, raw.ladder2, raw.fn);
	if (fn_wait) {
		/* The pin too: the reader needs some readings to see the push */
		fn_wait = raw.fn || (mask & BIT_OF(B_FUNC)) != 0;
		mask &= ~BIT_OF(B_FUNC);
	}

	mask = bt_buttons(mask);

	/* A button lowers the supply of the faders. The reader knows by how much */
	for (int i = 0; i < 4; i++) {
		pos[i] = fader_update(&faders[i], (int)((float)raw.fader[i] * btn.sag), 0.25f);
	}
	if (mask != down || buttons_moving(&btn)) {
		settle = SETTLE_TICKS;
	}
	if (mask != down) {
		buttons_out(mask);
	}
	if (settle) {
		if (--settle == 0) {
			/* What changed in the last 20 ms was the button, not a hand */
			for (int i = 0; i < 4; i++) {
				synth_post(M_ANCHOR, i, pos[i]);
				sent[i] = pos[i];
			}
		}
		return;
	}
	for (int i = 0; i < 4; i++) {
		if (pos[i] != sent[i]) {
			synth_post(M_FADER, i, pos[i]);
			sent[i] = pos[i];
		}
	}
}

/* ---------- held buttons with a meaning of their own ---------- */

static bool faders_moved(void)
{
	for (int i = 0; i < 4; i++) {
		if ((pos[i] > mark[i] ? pos[i] - mark[i] : mark[i] - pos[i]) > 24) {
			return true;
		}
	}
	return false;
}

/* Returns true when it has drawn on the lights */
static bool gestures(uint8_t l[LEDS_COUNT])
{
	static uint32_t fn_t, both_t, touch_seen;
	static bool fn_on, alone, both_on;
	bool drawn = false;

	/* Track 1 + track 4: the updater. The first check, and nothing can stop it */
	if ((down & (B_TRACKS | BIT_OF(B_PLAY))) == (BIT_OF(B_T1) | BIT_OF(B_T4))) {
		if (!both_on) {
			both_on = true;
			both_t = now;
		}
		if (now - both_t >= UPDATER_HOLD_MS) {
			updater();
		}
		if (now - both_t >= UPDATER_SHOW_MS) {
			uint32_t part = (now - both_t - UPDATER_SHOW_MS) * 255u / (UPDATER_HOLD_MS - UPDATER_SHOW_MS);

			memset(l, 0, LEDS_COUNT);
			memset(l, (int)part, 4);
			drawn = true;
		}
	} else {
		both_on = false;
	}

	/* Function alone: off. With any other control it is a shift key, and
	 * Function and Play for a second are the lock, see lock_hold() in core.c
	 */
	if (down & BIT_OF(B_FUNC)) {
		if (!fn_on) {
			fn_on = true;
			alone = true;
			fn_t = now;
			memcpy(mark, pos, sizeof(mark));
		}
		if (down & ~BIT_OF(B_FUNC) || (!settle && faders_moved())) {
			alone = false;
		}
		if ((alone && now - fn_t >= OFF_HOLD_MS) || now - fn_t >= FORCE_OFF_MS) {
			power_off();
		}
		if (alone && now - fn_t >= OFF_SHOW_MS) {
			memset(l, 0, LEDS_COUNT);
			leds_side_bar(l, 100u - (now - fn_t - OFF_SHOW_MS) * 100u / (OFF_HOLD_MS - OFF_SHOW_MS), 255);
			drawn = true;
		}
	} else {
		fn_on = false;
	}

	/* Is a person here? See IDLE_OFF_MS */
	if (faders_moved()) {
		if (locked) {
			memcpy(mark, pos, sizeof(mark));
		} else {
			last_touch = now;
		}
	}
	if (last_touch != touch_seen) {
		touch_seen = last_touch;
		memcpy(mark, pos, sizeof(mark));
	}
	return drawn;
}

/* ---------- headphones and speaker ---------- */

/* Bluetooth headphones first, then the jack, then the speaker */
static void outputs(void)
{
	static uint32_t next, retry, lost;
	static bool seen, quiet_jack, gone;
	static uint8_t same;
	struct synth_view v;
	bool p, want, bt = bt_view() == BT_ON;
	uint8_t to;

	if ((int32_t)(now - next) >= 0) {
		next = now + JACK_MS;
		if (codec_headphones_read(&p) == 0) {
			same = p == seen ? MIN(same + 1, 3) : 1;
			seen = p;
			if (same >= 3) {
				phones = p;
				phones_known = true;
			}
		} else {
			next = now + 1000;
		}
	}

	to = bt ? OUT_BT : phones ? OUT_PHONES : OUT_SPEAKER;
	if (to != output && (bt || output == OUT_BT || phones_known)) {
		/* Each output has its own volume */
		synth_view(&v);
		volume[output] = v.volume;
		synth_post(M_VOLUME, 0, volume[to]);
		if (to == OUT_BT) {
			bt_cue = now;
		}
		output = to;
	}
	if (bt_lost()) {
		/* The headphones went away. Do not play on through the speaker: stop, as a phone does.
		 * The speaker waits until the echo is over, or until Play
		 */
		lost = now;
		gone = true;
		synth_view(&v);
		if (v.playing) {
			synth_post(M_BUTTON, B_PLAY, 1);
			synth_post(M_BUTTON, B_PLAY, 0);
		}
	}
	if (gone) {
		synth_view(&v);
		gone = now - lost < 100 || (!v.playing && now - lost < BT_GONE_MS);
	}
	bt = bt || gone;
	if (bt != quiet_jack) {
		quiet_jack = bt;
		codec_headphones_mute(bt);
	}

	/* Off until the jack is known. Without the headphone chip: speaker only */
	want = !bt && (phones_known ? !phones : !codec_jack_usable());
	if (want != speaker && (int32_t)(now - retry) >= 0) {
		if (codec_speaker_enable(want)) {
			speaker = want;
		} else {
			retry = now + 100;
		}
	}
}

static void jack_at_start(void)
{
	int reads = 0, yes = 0;

	for (int i = 0; i < 5; i++) {
		bool p;

		if (codec_headphones_read(&p) == 0) {
			reads++;
			yes += p;
		}
		k_msleep(2);
	}
	if (reads) {
		phones = 2 * yes >= reads;	/* in doubt: headphones, so the speaker stays off */
		phones_known = true;
		output = phones ? OUT_PHONES : OUT_SPEAKER;
	}
}

/* ---------- the loop ---------- */

FUNC_NORETURN void control_run(void)
{
	struct k_timer tick;
	uint32_t n = 0, started, empty = 0;
	int err;

	/* Where are the faders? The filters need some readings */
	for (int i = 0; i < 4; i++) {
		fader_init(&faders[i]);
	}
	buttons_init(&btn);
	for (int i = 0; i < 24; i++) {
		if (inputs_scan(&raw) == 0) {
			for (int f = 0; f < 4; f++) {
				pos[f] = fader_update(&faders[f], raw.fader[f], 0.25f);
			}
			batt_take();
		}
		k_msleep(TICK_MS);
	}
	memcpy(sent, pos, sizeof(sent));
	memcpy(mark, pos, sizeof(mark));
	fn_wait = board_fn_pressed();

	synth_init(pos, k_cycle_get_32() ^ (uint32_t)raw.battery << 16);
	rule = synth_rule();
	safety_wdt_feed();

	err = codec_init();		/* the clock for the sound comes from here */
	safety_wdt_feed();
	if (codec_jack_usable()) {
		jack_at_start();
	}
	volume[0] = (uint8_t)synth_volume();
	if (synth_start(phones ? MIN(volume[0], PHONES_VOLUME) : -1) == 0) {
		safety_expect(SAFETY_HB_AUDIO, true);
	}
	k_msleep(10);
	codec_headphones_mute(false);
	store_start();
	real_start();
	bt_start();
	safety_wdt_feed();

	k_timer_init(&tick, NULL, NULL);
	k_timer_start(&tick, K_MSEC(TICK_MS), K_MSEC(TICK_MS));
	started = last_scan = last_touch = last_music = k_uptime_get_32();

	for (;;) {
		struct cmd c;

		k_timer_status_sync(&tick);
		now = k_uptime_get_32();

		read_inputs();
		bt_step(now);
		outputs();

		if (++n % 4 == 0) {			/* 125 times each second */
			struct synth_view v;
			uint8_t l[LEDS_COUNT];

			synth_view(&v);
			if (locked != (v.locked != 0)) {
				locked = v.locked != 0;
				last_touch = now;
			}
			memcpy(l, v.led, sizeof(l));
			if (err) {
				/* A sound chip does not answer: the side lights blink */
				leds_side_bar(l, 100, now & 256 ? 160 : 0);
			} else if (now - started < BATT_SHOW_MS && !v.playing && !bt_both) {
				leds_side_bar(l, MAX(batt_percent(batt_mv), 12u), 200);
			} else {
				bt_lights(l, v.playing != 0);
			}
			(void)gestures(l);
			leds_set(l);
			if (v.playing) {
				last_music = now;
			}
		}

		if (n % 8 == 0) {
			struct link_info i = { .batt_mv = (uint16_t)batt_mv, .raw1 = (uint16_t)raw.ladder1,
					       .raw2 = (uint16_t)raw.ladder2, .unit = btn.unit };

			memcpy(i.pos, pos, sizeof(i.pos));
			i.flags = (board_usb_power() ? LINK_POWER : 0) | (board_charging() ? LINK_CHARGING : 0) |
				  (phones ? LINK_PHONES : 0) | (speaker ? LINK_SPEAKER : 0) |
				  (err ? 0 : LINK_SOUND) | (rule ? LINK_RULE : 0) | (output == OUT_BT ? LINK_BT : 0);
			link_update(&i);
		}

		while (k_msgq_get(&ctrl_q, &c, K_NO_WAIT) == 0) {
			if (c.type == CTRL_BOOTLOADER) {
				updater();
			} else if (c.type == CTRL_RULE) {
				rule = c.arg != 0;
				synth_post(M_RULE, 0, rule);
			}
		}

		if (n % 500 == 0) {			/* once each second */
			bool usb = board_usb_power();
			struct synth_view v;

			synth_view(&v);
			usb_watch();
			empty = !usb && batt_mv < BATT_EMPTY_MV && batt_mv > BATT_REAL_MV ? empty + 1 : 0;
			if (usb_configured()) {
				last_touch = now;	/* never while a computer is there */
			}
			if (empty > 20 || now - last_touch > PLAY_OFF_MS(v.off_after) ||
			    MIN(now - last_touch, now - last_music) > IDLE_OFF_MS) {
				power_off();
			}
		}
		safety_supervise(now);
	}
}
