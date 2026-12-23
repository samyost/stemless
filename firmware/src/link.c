/*
 * SPDX-License-Identifier: MIT
 */

#include <errno.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/spinlock.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/ring_buffer.h>

#include "codec.h"
#include "control.h"
#include "inputs.h"
#include "link.h"
#include "safety.h"
#include "synth.h"

#define PERIOD_MS	25		/* 40 states each second */
#define FRAME_MAX	200		/* the longest frame before COBS */
#define HOST_QUIET_MS	3000

struct wire_state {
	uint8_t type, seq;
	int8_t state[13];		/* core_state() 0 to 12 */
	uint16_t undo;			/* 13: steps back, and forward * 256 */
	int8_t turn;			/* 14 */
	uint8_t active;			/* 15 */
	uint8_t led[8];			/* 16 to 23 */
	int8_t more[5];			/* core_more() 0 to 4 */
	uint8_t saves;			/* 5 */
	uint16_t events;		/* 6 */
	uint8_t recnew;			/* 15; and 16 * the length of a loop that is recorded now, see take_length() */
	uint16_t down;
	uint16_t pos[4];
	uint8_t load, peak;
	uint16_t batt_mv;
	uint8_t flags;
	uint16_t gaps;
	uint8_t parts, part, next;	/* a long song: how many parts, the one that plays, and 1 + the one for the next bar */
} __packed;
BUILD_ASSERT(sizeof(struct wire_state) == 56);

static const struct device *const cdc = DEVICE_DT_GET(DT_NODELABEL(cdc_acm_uart0));

RING_BUF_DECLARE(rx_rb, 2048);		/* when it is full, the page has to wait: see rx_full */
RING_BUF_DECLARE(tx_rb, 2048);
static struct k_spinlock tx_lock, rx_lock;
static bool tx_idle = true;		/* nothing on the way: the next frame starts it (tx_lock) */
static atomic_t rx_full;		/* reading from USB has stopped until the buffer is empty */
static atomic_t dtr;
static atomic_t fresh;			/* the page has just come: send everything */
static atomic_t want_text;

K_THREAD_STACK_DEFINE(link_stack, 2048);
static struct k_thread link_thread_data;

static struct k_spinlock info_lock;
static struct link_info info;

static struct synth_snap snap;
static struct {				/* what the page already has */
	int16_t p[48], g[7];
	uint16_t own[4], seed[4];
	int8_t notes[256];
	uint8_t saves;
	int32_t moved, easy[2];
	bool all;
} known;
static uint8_t songs_left;		/* songs that still go to the page, one bit for each */
static uint8_t tapes_done;		/* of these, the ones whose long song is on the way already */
static int16_t moves_in[MOVES_WORDS];	/* loops from the page, for the next song */
static uint8_t moves_for = 0xff, moves_got;
#define PART	66			/* numbers in one frame */
#define TAPE_PARTS	DIV_ROUND_UP(TAPE_WORDS, PART)
static uint8_t tape_for = 0xff, tape_got;	/* a long song from the page, for the next song */
#define NOW	4			/* not a song, but the present settings */
static uint8_t seq, peak;
static uint32_t rx_bad;

static uint8_t crc8(const uint8_t *d, size_t n)
{
	uint8_t c = 0;

	while (n--) {
		c ^= *d++;
		for (int i = 0; i < 8; i++) {
			c = (uint8_t)(c & 0x80 ? c << 1 ^ 0x07 : c << 1);
		}
	}
	return c;
}

static void uart_isr(const struct device *dev, void *user_data)
{
	ARG_UNUSED(user_data);

	while (uart_irq_update(dev) && uart_irq_is_pending(dev)) {
		if (uart_irq_rx_ready(dev)) {
			uint8_t buf[64];
			int n;
			k_spinlock_key_t space = k_spin_lock(&rx_lock);
			bool full = ring_buf_space_get(&rx_rb) < sizeof(buf);

			k_spin_unlock(&rx_lock, space);
			if (full) {
				/* What the page sends now waits in the computer */
				uart_irq_rx_disable(dev);
				atomic_set(&rx_full, 1);
				continue;
			}
			n = uart_fifo_read(dev, buf, sizeof(buf));

			if (n > 0) {
				k_spinlock_key_t key = k_spin_lock(&rx_lock);

				(void)ring_buf_put(&rx_rb, buf, (uint32_t)n);
				k_spin_unlock(&rx_lock, key);
			}
		}

		if (uart_irq_tx_ready(dev)) {
			uint8_t *data;
			int sent;
			k_spinlock_key_t key = k_spin_lock(&tx_lock);
			uint32_t n = ring_buf_get_claim(&tx_rb, &data, 64);

			if (n == 0) {
				/* Under the lock: a frame that comes now sees
				 * tx_idle and starts the next round
				 */
				(void)ring_buf_get_finish(&tx_rb, 0);
				uart_irq_tx_disable(dev);
				tx_idle = true;
				k_spin_unlock(&tx_lock, key);
				continue;
			}
			k_spin_unlock(&tx_lock, key);

			sent = uart_fifo_fill(dev, data, (int)n);
			key = k_spin_lock(&tx_lock);
			(void)ring_buf_get_finish(&tx_rb, sent > 0 ? (uint32_t)sent : 0u);
			k_spin_unlock(&tx_lock, key);
		}
	}
}

/* One frame, or nothing: when the page does not read, old frames wait and new
 * ones are dropped. Returns false for a dropped frame.
 */
static bool send(uint8_t *f, size_t n)
{
	static uint8_t c[FRAME_MAX + 8];
	size_t o = 1, at = 0;
	k_spinlock_key_t key;
	bool ok, kick;

	if (!atomic_get(&dtr) || n + 1 > FRAME_MAX) {
		return false;
	}
	f[n] = crc8(f, n);
	n++;
	for (size_t i = 0; i < n; i++) {	/* COBS; a frame has less than 254 bytes */
		if (f[i]) {
			c[o++] = f[i];
		} else {
			c[at] = (uint8_t)(o - at);
			at = o++;
		}
	}
	c[at] = (uint8_t)(o - at);
	c[o++] = 0;

	key = k_spin_lock(&tx_lock);
	ok = ring_buf_space_get(&tx_rb) >= o;
	if (ok) {
		(void)ring_buf_put(&tx_rb, c, (uint32_t)o);
	}
	kick = ok && tx_idle;
	if (kick) {
		tx_idle = false;
	}
	k_spin_unlock(&tx_lock, key);
	if (kick) {
		uart_irq_tx_enable(cdc);
	}
	return ok;
}

static void send_hello(void)
{
	uint8_t f[80] = { 'H', 1 };
	int n = snprintf((char *)f + 2, sizeof(f) - 3, "%s %s, %s", SL_NAME, SL_VERSION, __DATE__);

	(void)send(f, 2 + (size_t)MIN(n, (int)sizeof(f) - 4));
}

/* 0 = no recording; 1 = one beat, 2 = half a bar, 3 to 10 = 1 to 8 bars, if the button goes up now */
static uint8_t take_length(int32_t take)
{
	int steps = (int)(take >> 3);

	return take == 0 ? 0 : steps < 6 ? 1 : steps < 12 ? 2 : (uint8_t)MIN(3 + (steps - 8) / 16, 10);
}

static void send_state(void)
{
	struct wire_state w = { .type = 'S', .seq = seq++ };
	uint8_t f[sizeof(w) + 1];
	struct synth_stats st;
	k_spinlock_key_t key;

	synth_stats(&st, true);
	/* The peak of the last second or so, falling slowly */
	peak = (uint8_t)MAX(MIN(st.peak, 255u), peak > 0 ? peak - (seq % 8 == 0) : 0);

	for (int i = 0; i < 13; i++) {
		w.state[i] = (int8_t)snap.state[i];
	}
	w.undo = (uint16_t)snap.state[13];
	w.turn = (int8_t)snap.state[14];
	w.active = (uint8_t)snap.state[15];
	for (int i = 0; i < 8; i++) {
		w.led[i] = (uint8_t)snap.state[16 + i];
	}
	for (int i = 0; i < 5; i++) {
		w.more[i] = (int8_t)snap.more[i];
	}
	w.saves = (uint8_t)snap.more[5];
	w.events = (uint16_t)snap.more[6];
	w.recnew = (uint8_t)(snap.more[15] | take_length(snap.more[20]) << 4);
	w.down = snap.down;
	w.load = (uint8_t)MIN(st.load, 255u);
	w.peak = peak;
	w.gaps = (uint16_t)MIN(st.gaps + st.stalls, 65535u);
	w.parts = (uint8_t)(snap.more[2] >> 8);
	w.part = (uint8_t)(snap.more[2] >> 16);
	w.next = (uint8_t)((uint32_t)snap.more[2] >> 24);
	key = k_spin_lock(&info_lock);
	memcpy(w.pos, info.pos, sizeof(w.pos));
	w.batt_mv = info.batt_mv;
	w.flags = info.flags | (st.ease > 1 ? LINK_EASE : 0);
	k_spin_unlock(&info_lock, key);

	memcpy(f, &w, sizeof(w));
	(void)send(f, sizeof(w));
}

static void send_settings(void)
{
	uint8_t f[1 + 126 + 1] = { 'P' };
	uint16_t own[4], seed[4];

	for (int c = 0; c < 4; c++) {
		own[c] = (uint16_t)snap.more[7 + c];
		seed[c] = (uint16_t)snap.more[11 + c];
	}
	if (!known.all && !memcmp(known.p, snap.p, sizeof(known.p)) &&
	    !memcmp(known.g, snap.g, sizeof(known.g)) && !memcmp(known.own, own, sizeof(own)) &&
	    !memcmp(known.seed, seed, sizeof(seed))) {
		return;
	}
	memcpy(f + 1, snap.p, 96);
	memcpy(f + 97, snap.g, 14);
	memcpy(f + 111, own, 8);
	memcpy(f + 119, seed, 8);
	if (send(f, 127)) {
		memcpy(known.p, snap.p, sizeof(known.p));
		memcpy(known.g, snap.g, sizeof(known.g));
		memcpy(known.own, own, sizeof(own));
		memcpy(known.seed, seed, sizeof(seed));
	}
}

static void send_notes(void)
{
	uint8_t f[1 + 5 * 24 + 1] = { 'N' };
	uint8_t id[24];
	int n = 0;

	for (int i = 0; i < 64; i++) {
		if (known.all || memcmp(&known.notes[i * 4], &snap.notes[i * 4], 4)) {
			f[1 + 5 * n] = (uint8_t)i;
			memcpy(f + 2 + 5 * n, &snap.notes[i * 4], 4);
			id[n++] = (uint8_t)i;
		}
		if (n == 24 || (i == 63 && n)) {
			if (send(f, 1 + 5 * (size_t)n)) {
				for (int k = 0; k < n; k++) {
					memcpy(&known.notes[id[k] * 4], &snap.notes[id[k] * 4], 4);
				}
			}
			n = 0;
		}
	}
}

static void send_easy(void)
{
	uint8_t f[1 + 8 + 1] = { 'E' };

	if (known.all || memcmp(known.easy, &snap.more[22], sizeof(known.easy))) {
		memcpy(f + 1, &snap.more[22], 8);
		if (send(f, 9)) {
			memcpy(known.easy, &snap.more[22], sizeof(known.easy));
		}
	}
}

/* 16 lengths, 4 counts, and the changes: only the parts with something in them */
static bool send_moves(uint8_t which, const int16_t m[MOVES_WORDS])
{
	uint8_t f[4 + PART * 2 + 1] = { 'M', which };
	int any = 0, n = 20 + m[16] + m[17] + m[18] + m[19];

	for (int i = 0; i < 16; i++) {
		any |= m[i];
	}
	f[3] = any ? (uint8_t)DIV_ROUND_UP(CLAMP(n, 1, MOVES_WORDS), PART) : 0;
	if (!any) {
		return which < NOW || send(f, 4);
	}
	for (; f[2] < f[3]; f[2]++) {
		memcpy(f + 4, m + PART * f[2], PART * 2);
		if (!send(f, 4 + PART * 2)) {
			return false;
		}
	}
	return true;
}

/* A long song has up to 31 parts, more than the buffer holds: true = all of it is on the way */
static bool send_tape(uint8_t which)
{
	static uint8_t at, last = 0xff;
	static uint16_t id;
	uint8_t f[4 + PART * 2 + 1] = { 'K', which };

	for (;;) {
		uint16_t now, d[PART];
		int size = synth_tape_read(which, last == which ? at * PART : 0, PART, d, &now);

		if (size < 0 || last != which || now != id) {	/* the first part, or the song has changed: from its start */
			last = which;
			id = now;
			at = 0;
			if (size < 0 || synth_tape_read(which, 0, PART, d, &now) != size || now != id) {
				return false;
			}
		}
		f[2] = at;
		f[3] = (uint8_t)DIV_ROUND_UP(size, PART);
		memcpy(f + 4, d, sizeof(d));
		if (!send(f, f[3] ? 4 + PART * 2 : 4)) {
			return false;
		}
		if (++at >= f[3]) {
			last = 0xff;
			return true;
		}
	}
}

/* One song each time, so that the buffer does not get full */
static void send_song(void)
{
	static int16_t song[SONG_WORDS];
	uint8_t f[3 + SONG_BASE * 2 + 1] = { 'G' };

	for (uint8_t s = 0; s < 4; s++) {
		if (!(songs_left & BIT(s))) {
			continue;
		}
		if (!(tapes_done & BIT(s))) {
			if (!send_tape(s)) {
				return;
			}
			tapes_done |= BIT(s);
		}
		f[1] = s;
		f[2] = synth_song_read(s, song) ? 1 : 0;
		memcpy(f + 3, song, SONG_BASE * 2);
		if ((!f[2] || send_moves(s, song + SONG_BASE)) && send(f, 3 + SONG_BASE * 2)) {
			songs_left &= (uint8_t)~BIT(s);
			tapes_done &= (uint8_t)~BIT(s);
		}
		return;
	}
}

static void send_text(void)
{
	struct codec_status cs;
	struct synth_stats st;
	struct inputs_stats in;
	struct safety_fault ft;
	struct link_info i;
	uint8_t f[FRAME_MAX];
	k_spinlock_key_t key = k_spin_lock(&info_lock);
	int n;

	i = info;
	k_spin_unlock(&info_lock, key);
	codec_get_status(&cs);
	synth_stats(&st, false);
	inputs_get_stats(&in);
	safety_last_fault(&ft);

	f[0] = 'T';
	n = snprintf((char *)f + 1, sizeof(f) - 3,
		     "%s %s, up %u s, reset %08x, fault %u/%u at %08x, culprit %02x",
		     SL_NAME, SL_VERSION, (unsigned int)(k_uptime_get() / 1000), (unsigned int)safety_reset_reason(),
		     ft.valid, (unsigned int)ft.reason, (unsigned int)ft.pc, ft.culprit);
	(void)send(f, 1 + (size_t)MIN(n, (int)sizeof(f) - 4));

	f[0] = 'T';
	n = snprintf((char *)f + 1, sizeof(f) - 3,
		     "phones chip %s step %u tries %u osc %02x jack %02x, speaker chip %s step %u, i2c errors %u",
		     cs.cs42_ok ? "ok" : "BAD", cs.cs42_step, cs.cs42_tries, cs.osc_stat, cs.jack,
		     cs.tas_ok ? "ok" : "BAD", cs.tas_step, (unsigned int)cs.i2c_errors);
	(void)send(f, 1 + (size_t)MIN(n, (int)sizeof(f) - 4));

	f[0] = 'T';
	n = snprintf((char *)f + 1, sizeof(f) - 3,
		     "blocks %u, gaps %u, stalls %u, start errors %u (%d), load %u%%, ease %d; adc %u ok, %u bad; ladders %u %u, unit %d; frames bad %u",
		     (unsigned int)st.blocks, (unsigned int)st.gaps, (unsigned int)st.stalls,
		     (unsigned int)st.start_errors, st.last_error, (unsigned int)st.load, st.ease,
		     (unsigned int)in.scans,
		     (unsigned int)(in.no_start + in.timeouts + in.short_scans), i.raw1, i.raw2,
		     (int)(i.unit * 1000.0f), (unsigned int)rx_bad);
	(void)send(f, 1 + (size_t)MIN(n, (int)sizeof(f) - 4));
}

/* The sound thread needs a moment to take the last song */
static void song_wait(void)
{
	for (int i = 0; i < 30 && !synth_song_free(); i++) {
		k_msleep(1);
	}
}

/* A song from the page, with the loops and the long song that came just before it */
static void take_song(const uint8_t *numbers, uint8_t which)
{
	int16_t *song;
	bool loops = moves_for == which && moves_got == 0xff;
	bool tape = tape_for == which && tape_got == 0xff;

	moves_for = tape_for = 0xff;
	song_wait();
	song = synth_song_buffer();
	if (!song) {
		return;
	}
	if (!tape) {
		synth_tape_buffer()[0] = 0;
	}
	memcpy(song, numbers, SONG_BASE * 2);
	if (loops) {
		memcpy(song + SONG_BASE, moves_in, sizeof(moves_in));
	} else {
		memset(song + SONG_BASE, 0, sizeof(moves_in));
	}
	synth_post(which < NOW ? M_SONG : M_LIVE, which, 0);
}

static void take(const uint8_t *f, size_t n)
{
	switch (f[0]) {
	case 'h':
		atomic_set(&fresh, 1);
		break;
	case 'd':
		atomic_set(&want_text, 1);
		break;
	case 'r':
		if (n == 2) {
			control_post(CTRL_RULE, f[1] != 0);
		}
		break;
	case 'e':
		if (n == 2) {
			synth_post(M_EASY, 0, f[1] != 0);
		}
		break;
	case 'm':
		if (n != 4 + PART * 2 || f[1] > NOW || f[3] < 1 || f[3] > MOVES_WORDS / PART || f[2] >= f[3]) {
			break;
		}
		if (f[2] == 0) {
			moves_for = f[1];
			moves_got = 0;
			memset(moves_in, 0, sizeof(moves_in));
		}
		if (moves_for != f[1] || moves_got != f[2]) {	/* a part is missing: no loops */
			moves_for = 0xff;
			break;
		}
		memcpy(moves_in + PART * f[2], f + 4, PART * 2);
		moves_got = f[2] + 1 == f[3] ? 0xff : f[2] + 1;
		break;
	case 'k':
		if (n != 4 + PART * 2 || f[1] > NOW || f[3] < 1 || f[3] > TAPE_PARTS || f[2] >= f[3]) {
			break;
		}
		if (f[2] == 0) {
			song_wait();
			tape_for = synth_song_free() ? f[1] : 0xff;
			tape_got = 0;
		}
		if (tape_for != f[1] || tape_got != f[2]) {	/* a part is missing: not a long song */
			tape_for = 0xff;
			break;
		}
		if (f[2] == 0) {
			memset(synth_tape_buffer(), 0, TAPE_WORDS * 2);
		}
		memcpy(synth_tape_buffer() + PART * f[2], f + 4, MIN(PART, TAPE_WORDS - PART * f[2]) * 2);
		tape_got = f[2] + 1 == f[3] ? 0xff : f[2] + 1;
		break;
	case 'w':
		if (n == 2 + SONG_BASE * 2 && f[1] < NOW) {
			take_song(f + 2, f[1]);
		}
		break;
	case 'l':
		if (n == 1 + SONG_BASE * 2) {
			take_song(f + 1, NOW);
		}
		break;
	case 'B':
		if (n == 5 && !memcmp(f + 1, "oot!", 4)) {
			control_post(CTRL_BOOTLOADER, 0);
		}
		break;
	default:
		break;
	}
}

static void receive(void)
{
	static uint8_t f[FRAME_MAX];
	static size_t n;
	static uint8_t code, left;	/* COBS: this block, and its bytes that are still to come */
	static bool bad;
	uint8_t b;

	for (;;) {
		k_spinlock_key_t key = k_spin_lock(&rx_lock);
		uint32_t got = ring_buf_get(&rx_rb, &b, 1);

		k_spin_unlock(&rx_lock, key);
		if (!got) {
			if (atomic_cas(&rx_full, 1, 0)) {
				uart_irq_rx_enable(cdc);	/* now the rest can come */
			}
			return;
		}
		if (b == 0) {			/* the end of a frame */
			if (!bad && left == 0 && n >= 2 && crc8(f, n - 1) == f[n - 1]) {
				take(f, n - 1);
			} else if (n) {
				rx_bad++;
			}
			n = 0;
			code = left = 0;
			bad = false;
			continue;
		}
		if (left == 0) {
			if (code && code < 255 && n < sizeof(f)) {
				f[n++] = 0;
			}
			code = b;
			left = (uint8_t)(b - 1);
		} else if (n < sizeof(f)) {
			f[n++] = b;
			left--;
		} else {
			bad = true;		/* too long: skip to the next zero */
			left = 1;
		}
	}
}

static void link_thread(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);

	for (;;) {
		k_msleep(PERIOD_MS);
		receive();
		if (!atomic_get(&dtr)) {
			continue;
		}
		if (atomic_cas(&fresh, 1, 0)) {
			send_hello();
			known.all = true;
		}
		if (atomic_cas(&want_text, 1, 0)) {
			send_text();
		}
		if (!synth_snap(&snap, 20)) {
			continue;
		}
		if (known.all || known.saves != (uint8_t)snap.more[5]) {
			known.saves = (uint8_t)snap.more[5];
			songs_left = 0x0f;
			tapes_done = 0;
		}
		send_song();
		send_settings();
		if (known.all) {
			known.moved = ~snap.more[21];
		}
		if (known.moved != snap.more[21] && send_moves(NOW, snap.moves)) {
			known.moved = snap.more[21];
		}
		send_notes();
		send_easy();
		known.all = false;
		send_state();
	}
}

int link_init(void)
{
	if (!device_is_ready(cdc)) {
		return -ENODEV;
	}
	(void)uart_irq_callback_user_data_set(cdc, uart_isr, NULL);
	uart_irq_rx_enable(cdc);

	k_thread_create(&link_thread_data, link_stack, K_THREAD_STACK_SIZEOF(link_stack),
			link_thread, NULL, NULL, NULL, K_PRIO_PREEMPT(12), 0, K_NO_WAIT);
	k_thread_name_set(&link_thread_data, "link");
	return 0;
}

void link_update(const struct link_info *i)
{
	k_spinlock_key_t key = k_spin_lock(&info_lock);

	info = *i;
	k_spin_unlock(&info_lock, key);
}

void link_line_state(void)
{
	uint32_t v = 0;

	if (uart_line_ctrl_get(cdc, UART_LINE_CTRL_DTR, &v) != 0) {
		return;
	}
	if (v && !atomic_get(&dtr)) {
		k_spinlock_key_t key = k_spin_lock(&tx_lock);

		/* Opened: forget what was left for the last page */
		ring_buf_reset(&tx_rb);
		tx_idle = true;
		k_spin_unlock(&tx_lock, key);
		atomic_set(&fresh, 1);
	}
	atomic_set(&dtr, v ? 1 : 0);
}

void link_closed(void)
{
	atomic_set(&dtr, 0);
}

bool link_open(void)
{
	return atomic_get(&dtr) != 0;
}
