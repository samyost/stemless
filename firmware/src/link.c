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
#include "bt.h"
#include "control.h"
#include "inputs.h"
#include "emmc.h"
#include "link.h"
#include "real.h"
#include "safety.h"
#include "store.h"
#include "synth.h"

#define PERIOD_MS	25		/* 40 states each second */
#define FRAME_MAX	200		/* the longest frame before COBS that goes to the page ... */
#define FRAME_IN	(6 + EMMC_BLOCK + 1)	/* ... and that comes from it */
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
	uint8_t bank;			/* the present bank of songs */
	uint16_t used;			/* one bit for each place with a song */
	uint8_t own;			/* one bit for each channel with an own sound, 16 = this song has more data, 32 = the SP-1 is locked (since version 0.18) */
	uint16_t end;			/* the last step of the song, 0 = it goes round */
	int8_t song;			/* its place, -1 = none */
	uint16_t data;			/* another number for each song with parts, own sounds or versions, and after each change of these. 0 = it has no data */
	uint32_t vers;			/* the versions of each sound: core_more() 28 */
	uint16_t real;			/* the recordings of the song: core_more() 29 */
} __packed;
BUILD_ASSERT(sizeof(struct wire_state) == 71);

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
static K_SEM_DEFINE(wake, 0, 1);	/* while a file comes: there are new bytes, or a block has gone to the chip */

static struct k_spinlock info_lock;
static struct link_info info;

static struct synth_snap snap;
static struct {				/* what the page already has */
	int16_t p[48], g[7];
	uint16_t own[4], seed[4];
	int8_t notes[256];
	int32_t moved, easy[2];
	bool all;
} known;
#define PART	66			/* numbers in one frame */
#define PLACES	16
#define NOW	4			/* the loops of the present settings */
#define PLAY	255			/* not a place: this song plays now */
#define NONE	254
static uint32_t list_left;		/* the places that the page does not know yet, one bit for each */
static uint32_t get_want;		/* the page wants these songs, one bit for each, and bit 16 for the present song */
static uint8_t get_place = NONE;	/* this one goes now */
static bool get_ready;			/* it is in the buffer */
static bool get_soon;			/* the sound thread writes it there */
static uint16_t get_len;
static uint8_t get_at;
static struct {				/* a song that comes from the page */
	uint8_t place, got;
	uint16_t len;
} in = { .place = NONE };
static int64_t quiet_till;		/* the page records with its microphone, and the SP-1 is silent until then at most. 0 = no */
static int16_t failed = -1;			/* this song from the page did not arrive, or the sound is off */
static uint8_t seq, peak;
static uint32_t rx_bad;

static uint8_t crc8(const uint8_t *d, size_t n)
{
	static const uint8_t half[16] = {	/* four bits at a time */
		0x00, 0x07, 0x0e, 0x09, 0x1c, 0x1b, 0x12, 0x15, 0x38, 0x3f, 0x36, 0x31, 0x24, 0x23, 0x2a, 0x2d,
	};
	uint8_t c = 0;

	while (n--) {
		c ^= *d++;
		c = (uint8_t)(c << 4) ^ half[c >> 4];
		c = (uint8_t)(c << 4) ^ half[c >> 4];
	}
	return c;
}

static void uart_isr(const struct device *dev, void *user_data)
{
	ARG_UNUSED(user_data);

	while (uart_irq_update(dev) && uart_irq_is_pending(dev)) {
		if (uart_irq_rx_ready(dev)) {
			uint8_t *to;
			int n;
			k_spinlock_key_t key = k_spin_lock(&rx_lock);
			uint32_t room = ring_buf_put_claim(&rx_rb, &to, 512);

			k_spin_unlock(&rx_lock, key);
			if (room == 0) {
				/* What the page sends now waits in the computer */
				uart_irq_rx_disable(dev);
				atomic_set(&rx_full, 1);
				continue;
			}
			n = uart_fifo_read(dev, to, (int)room);
			key = k_spin_lock(&rx_lock);
			(void)ring_buf_put_finish(&rx_rb, n > 0 ? (uint32_t)n : 0u);
			k_spin_unlock(&rx_lock, key);
			k_sem_give(&wake);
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
	w.bank = (uint8_t)snap.more[24];
	w.used = (uint16_t)(snap.more[24] >> 8);
	w.own = (uint8_t)snap.more[25];
	w.end = (uint16_t)(snap.more[25] >> 8);
	w.song = (int8_t)snap.more[26];
	w.data = (uint16_t)snap.more[27];
	w.vers = (uint32_t)snap.more[28];
	w.real = (uint16_t)snap.more[29];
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

static void send_bt(void)
{
	static uint8_t told[2 + BT_NAME];
	uint8_t f[3 + BT_NAME + 1 + 1] = { 'Z', (uint8_t)bt_view() };

	f[2] = (uint8_t)(bt_known((char *)f + 3) | bt_changed() << 1);
	if ((known.all || memcmp(told, f + 1, sizeof(told))) && send(f, 3 + BT_NAME)) {
		memcpy(told, f + 1, sizeof(told));
	}
}

static void send_real(void)
{
	static uint32_t told;
	uint8_t f[12 + 4 * REAL_PLACES + 1] = { 'R' };
	struct real_view v;

	real_view(&v);
	if (!known.all && told == v.changes) {
		return;
	}
	f[1] = v.chip;
	f[2] = v.load;
	sys_put_le32(v.id, f + 4);
	sys_put_le32(v.next, f + 8);
	for (int k = 0; k < REAL_PLACES; k++) {
		if (v.ids[k]) {
			sys_put_le32(v.ids[k], f + 12 + 4 * f[3]++);
		}
	}
	if (send(f, 12 + 4 * (size_t)f[3])) {
		told = v.changes;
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
		return send(f, 4);
	}
	for (; f[2] < f[3]; f[2]++) {
		memcpy(f + 4, m + PART * f[2], PART * 2);
		if (!send(f, 4 + PART * 2)) {
			return false;
		}
	}
	return true;
}

/* What the page must know about each place: its settings, and then its name and what else it has */
static void send_list(void)
{
	uint8_t l[2 + INFO_BYTES + 1] = { 'L' }, q[3 + SONG_BASE * 2 + 1] = { 'Q' };
	int16_t set[SONG_BASE];

	list_left |= store_changed() & (BIT(PLACES) - 1);
	for (uint8_t k = 0; k < PLACES; k++) {
		int filled;

		if (!(list_left & BIT(k))) {
			continue;
		}
		filled = store_info(k, l + 2, set);
		if (filled < 0) {
			return;
		}
		l[1] = q[1] = k;
		q[2] = 1;
		memcpy(q + 3, set, sizeof(set));
		if ((filled && !send(q, 3 + SONG_BASE * 2)) || !send(l, 2 + INFO_BYTES)) {
			return;
		}
		list_left &= ~BIT(k);
	}
}

/* A full song has up to 62 parts, more than the buffer holds: the rest goes later */
static void send_object(void)
{
	uint8_t f[6 + PART * 2 + 1] = { 'O' };

	if (get_place == NONE) {
		if (!get_want) {
			return;
		}
		get_place = (uint8_t)__builtin_ctz(get_want);
		get_want &= ~BIT(get_place);
		get_place = get_place == PLACES ? PLAY : get_place;
	}
	f[1] = get_place;
	if (!get_ready) {
		int n = -1;

		if (!get_soon && !synth_obj_take()) {
			return;
		}
		if (get_soon) {
			n = synth_obj_length();
			if (n < 0) {
				return;		/* the next time */
			}
			get_soon = false;
		} else if (get_place == PLAY) {
			(void)synth_obj_length();
			get_soon = synth_post(M_GET, 0, 0);
		} else {
			n = store_get(get_place);
		}
		if (get_soon) {
			return;
		}
		if (n < 0) {
			synth_obj_release();
			return;
		}
		get_len = (uint16_t)n;
		get_at = 0;
		get_ready = true;
	}
	f[3] = (uint8_t)DIV_ROUND_UP(get_len, PART);
	sys_put_le16(get_len, f + 4);
	do {
		int at = get_at * PART;

		f[2] = get_at;
		memset(f + 6, 0, PART * 2);
		if (at < get_len) {
			memcpy(f + 6, synth_obj_buffer() + at, (size_t)MIN(PART, get_len - at) * 2);
		}
		if (!send(f, 6 + PART * 2)) {
			return;
		}
	} while (++get_at < f[3]);
	get_place = NONE;
	get_ready = false;
	synth_obj_release();
}

/* The page knows with this that its song has arrived, or that it was not a song */
static void send_answer(void)
{
	int now = synth_obj_result(), saved = store_answer();
	uint8_t f[4] = { 'A' };

	if (failed >= 0) {
		f[1] = (uint8_t)failed;
		failed = -1;
		(void)send(f, 3);
	}
	if (now >= 0) {
		f[1] = PLAY;
		f[2] = (uint8_t)now;
		(void)send(f, 3);
	}
	if (saved >= 0) {
		f[1] = (uint8_t)saved;
		f[2] = saved >> 8 & 1;
		(void)send(f, 3);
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
		     "%s %s, mode %05x, up %u s, reset %08x, fault %u/%u at %08x, culprit %02x",
		     SL_NAME, SL_VERSION, (unsigned int)snap.more[22], (unsigned int)(k_uptime_get() / 1000),
		     (unsigned int)safety_reset_reason(),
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

	f[0] = 'T';
	n = bt_tell((char *)f + 1, sizeof(f) - 3);
	(void)send(f, 1 + (size_t)n);

	f[0] = 'T';
	n = bt_probe_tell((char *)f + 1, sizeof(f) - 3);
	if (n) {
		(void)send(f, 1 + (size_t)n);
	}

	f[0] = 'T';
	n = real_tell((char *)f + 1, sizeof(f) - 3);
	(void)send(f, 1 + (size_t)MIN(n, (int)sizeof(f) - 4));
}

/* The song that was on its way does not come */
static void drop_part(void)
{
	if (in.place != NONE) {
		in.place = NONE;
		synth_obj_release();
	}
}

/* One part of a song from the page: place, this part, how many parts, the length, 66 numbers.
 * False = the song before it is not finished: this frame must wait, and all that comes after it
 */
static bool take_part(const uint8_t *f)
{
	uint16_t len = sys_get_le16(f + 4);

	if (f[2] == 0) {
		drop_part();			/* the one before it did not arrive */
		if (!synth_running()) {
			failed = f[1];
			return true;
		}
		if (!synth_obj_take()) {
			return false;
		}
		in.place = f[1];
		in.got = 0;
		in.len = len;
	}
	if (in.place == NONE) {
		return true;
	}
	if (in.place != f[1] || in.got != f[2] || in.len != len || len < 1 ||
	    len > OBJ_WORDS || f[3] != DIV_ROUND_UP(len, PART)) {	/* a part is missing: not a song */
		failed = in.place;
		drop_part();
		return true;
	}
	memcpy(synth_obj_buffer() + PART * f[2], f + 6, (size_t)MIN(PART, len - PART * f[2]) * 2);
	if (++in.got < f[3]) {
		return true;
	}
	if (f[1] != PLAY) {
		store_put(f[1], len);
	} else if (!synth_post(M_OBJ, 0, len)) {
		failed = PLAY;
		drop_part();
	}
	in.place = NONE;
	return true;
}

static bool keys;	/* the page has sent notes: if it goes away, no key stays down */

/* While the page records with its microphone. 0: all sounds play, 1: no sound, 2 to 5: only this sound is silent, from the next bar on */
static void quiet(uint8_t v)
{
	quiet_till = v ? k_uptime_get() + 45000 : 0;
	synth_quiet(v == 1);
	(void)synth_post(M_STILL, 0, v > 1 ? 1 << (v - 2) : 0);
}

/* False = not now: the same frame comes again later */
static bool take(const uint8_t *f, size_t n)
{
	switch (f[0]) {
	case 'h':
		/* A new page, or the same one again: it does not wait for what came before */
		drop_part();
		if (get_soon) {		/* the sound thread needs 2 ms at most */
			for (int i = 0; i < 40 && synth_obj_length() < 0; i++) {
				k_msleep(1);
			}
		}
		if (get_ready || get_soon) {
			synth_obj_release();
		}
		get_ready = get_soon = false;
		get_place = NONE;
		get_want = 0;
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
	case 'a':
		if (n == 2) {
			(void)synth_post(M_KIND, 0, f[1]);
		}
		break;
	case 'x':
		if (n == 3) {
			(void)synth_post(M_OPTION, f[1], f[2]);
		}
		break;
	case 'b':
		if (n == 2 && f[1] <= BT_GO_NEW) {
			bt_switch(f[1]);
		}
		break;
	case 'v':
		if (n == 3 && f[1] < 4 && f[2] < 10) {
			(void)synth_post(M_VERSION, f[1], f[2]);
		}
		break;
	case 'F':
		if (n == 10 && f[1] == 0) {
			real_begin(sys_get_le32(f + 2), sys_get_le32(f + 6));
		} else if (n == 6 + EMMC_BLOCK && f[1] == 1) {
			return real_block(sys_get_le32(f + 2), f + 6);
		} else if (n == 2 && f[1] == 2) {
			real_yes();
		} else if (n == 2 && f[1] == 3) {
			real_end();
		}
		break;
	case 'q':
		if (n == 2 && f[1] < 6) {
			quiet(f[1]);
		}
		break;
	case 'n':
		for (size_t i = 1; i + 3 <= n; i += 3) {
			keys = true;
			(void)synth_post(M_MIDI, f[i], (f[i + 1] & 127) | (f[i + 2] & 127) << 7);
		}
		break;
	case 'p':
		if (n == 6 + PART * 2 && (f[1] < PLACES || f[1] == PLAY)) {
			return take_part(f);
		}
		break;
	case 'o':
		if (n == 2 && (f[1] < PLACES || f[1] == PLAY)) {
			get_want |= BIT(f[1] == PLAY ? PLACES : f[1]);
		}
		break;
	case 'c':
		if (n == 2 && f[1] < PLACES) {
			(void)synth_post(M_CLEAR, f[1], 0);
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
	return true;
}

/* Bytes without a zero, four at a time. It stops at a zero, and says how many it has copied */
static uint32_t copy_run(uint8_t *to, const uint8_t *from, uint32_t n)
{
	uint32_t i = 0;

	for (; i + 4 <= n; i += 4) {
		const uint32_t w = sys_get_le32(from + i);

		if ((w - 0x01010101u) & ~w & 0x80808080u) {
			break;
		}
		sys_put_le32(w, to + i);
	}
	for (; i < n && from[i]; i++) {
		to[i] = from[i];
	}
	return i;
}

/* A block of a file: the number of the file checks all of them together, so nobody has to count its bits here too */
static bool is_block(const uint8_t *f, size_t n)
{
	return n == FRAME_IN && f[0] == 'F' && f[1] == 1;
}

static void receive(void)
{
	static uint8_t room[2 + FRAME_IN] __aligned(4);
	uint8_t *const f = room + 2;	/* the data of a block starts at f + 6, and there it must be possible to read words */
	static size_t was_n, waits;	/* waits: a full frame that waits for its turn */
	static uint8_t was_code, was_left;	/* COBS: this block, and its bytes that are still to come */
	static bool bad;
	k_spinlock_key_t key;
	size_t n = was_n;		/* in registers this is much faster */
	uint32_t code = was_code, left = was_left;

	if (waits) {
		if (!take(f, waits)) {
			return;
		}
		waits = 0;
	}
	for (;;) {
		uint8_t *d;
		uint32_t got, at = 0;

		key = k_spin_lock(&rx_lock);
		got = ring_buf_get_claim(&rx_rb, &d, 512);
		k_spin_unlock(&rx_lock, key);
		while (at < got && !waits) {
			uint32_t b;

			if (left && !bad) {	/* nearly all bytes come this way */
				const uint32_t run = copy_run(f + n, d + at, MIN(MIN(left, got - at), FRAME_IN - n));

				n += run;
				left -= run;
				at += run;
				if (run && (at == got || !left)) {
					continue;
				}
			}
			b = d[at++];
			if (b == 0) {		/* the end of a frame */
				if (!bad && left == 0 && n >= 2 && (is_block(f, n) || crc8(f, n - 1) == f[n - 1])) {
					waits = take(f, n - 1) ? 0 : n - 1;
				} else if (n) {
					rx_bad++;
				}
				n = 0;
				code = left = 0;
				bad = false;
			} else if (left == 0) {
				if (code && code < 255 && n < FRAME_IN) {
					f[n++] = 0;
				}
				code = b;
				left = b - 1;
			} else {
				bad = true;		/* too long: skip to the next zero */
				left = 1;
			}
		}
		key = k_spin_lock(&rx_lock);
		(void)ring_buf_get_finish(&rx_rb, at);
		k_spin_unlock(&rx_lock, key);
		if (got && !waits) {
			continue;
		}
		was_n = n;
		was_code = (uint8_t)code;
		was_left = (uint8_t)left;
		/* The buffer has space again: now the rest can come */
		if (!got && atomic_cas(&rx_full, 1, 0)) {
			uart_irq_rx_enable(cdc);
		}
		return;
	}
}

static void link_thread(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);

	for (;;) {
		int64_t till = k_uptime_get() + PERIOD_MS;

		if (real_loads()) {		/* a file comes: take it as fast as it can come */
			do {
				(void)k_sem_take(&wake, K_MSEC(5));
				receive();
			} while (real_loads() && k_uptime_get() < till);
		} else {
			k_msleep(PERIOD_MS);
			receive();
		}
		if (quiet_till && (!atomic_get(&dtr) || k_uptime_get() > quiet_till)) {
			quiet(0);		/* the page is gone: the sound must come back */
		}
		if (keys && !atomic_get(&dtr)) {
			keys = false;
			(void)synth_post(M_MIDI, 255, 0);
		}
		if (!atomic_get(&dtr)) {
			if (real_loads()) {
				real_end();
			}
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
		if (known.all) {
			list_left = BIT(PLACES) - 1;
		}
		send_answer();
		send_settings();
		if (known.all) {
			known.moved = ~snap.more[21];
		}
		if (known.moved != snap.more[21] && send_moves(NOW, snap.moves)) {
			known.moved = snap.more[21];
		}
		send_notes();
		send_easy();
		send_bt();
		send_real();
		known.all = false;
		send_state();
		send_list();
		send_object();
	}
}

void link_wake(void)
{
	k_sem_give(&wake);
}

/* One packet has 64 bytes. While a file comes, eight of them can come in one transfer, and this needs much less work for each one. But a transfer only ends when it is full or
 * after a packet that is not full, so this is only for bytes that will certainly come: the 12 blocks are more than what can be on its way inside of this program
 */
uint32_t link_ahead(void)
{
	return real_left() > 12 ? 512 : 64;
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
