/*
 * SPDX-License-Identifier: MIT
 *
 * The messages, their order and the pins are from SP-Mix v0.2.0, Copyright (c)
 * 2026 chillingartist, MIT. See bt.h and NOTICE.md.
 */

#include <stdio.h>
#include <string.h>

#include <zephyr/drivers/clock_control/nrf_clock_control.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/onoff.h>
#include <hal/nrf_gpio.h>
#include <nrf.h>

#include "board_io.h"
#include "bt.h"
#include "store.h"

/* The serial line to the module: 115200 baud, and two pins that we move by hand */
#define PIN_TX		NRF_GPIO_PIN_MAP(1, 2)
#define PIN_RX		NRF_GPIO_PIN_MAP(1, 4)
#define PIN_READY	NRF_GPIO_PIN_MAP(1, 1)	/* high while the module starts, so that it runs its own program; then low = it may talk */
#define PIN_ITS_READY	NRF_GPIO_PIN_MAP(1, 3)
#define PPI_CH		19

/* A message: 0x19, its number, the length of the rest, the rest */
#define SIGN		0x19
enum {					/* to the module */
	C_NVRAM = 0x0005, C_SEARCH = 0x0007, C_VISIBLE = 0x0008, C_CONFIRM = 0x000b,
	C_JOIN = 0x0501, C_LEAVE = 0x0502, C_PLAY = 0x0503, C_VERSION = 0xff02,
};
enum {					/* from the module */
	E_NVRAM = 0x0004, E_STARTED = 0x0005, E_FOUND = 0x0006, E_SEARCH_END = 0x0007, E_CONFIRM = 0x000b,
	E_JOINED = 0x0502, E_NO_SOUND = 0x0503, E_JOIN_FAILED = 0x0504, E_LEFT = 0x0505,
	E_PLAYS = 0x0507, E_STOPS = 0x0508, E_VERSION = 0xff02,
};

#define BOOT_MS		6000		/* the module starts. A chip that works needs less than one second */
#define AGAIN_MS	2500		/* the same if it has worked before */
#define ASK_MS		700		/* from now on, ask it now and then: its first message can be lost */
#define CALL_MS		9000		/* one call to the headphones that it knows */
#define JOIN_MS		16000		/* the first connection to new ones, with a new key */
#define CHOOSE_MS	2500		/* after the first ones are found: are others nearer? */
#define SEARCH_MS	12000		/* one search; then the known ones get another call */
#define PERSON_MS	75000		/* as long as this after a person switched it on */
#define START_TRIES	4		/* calls after the start of the SP-1, or after the headphones went away */
#define DEAD_MS		2000
#define PLAY_TRIES	4		/* "play" to headphones that do not say that they play */

enum state { S_OFF, S_RESET, S_STRAP, S_BOOT, S_KEYS, S_CALL, S_REST, S_SEARCH, S_JOIN, S_ON, S_BYE, S_DEAD, S_PROBE };

static enum state st;
static uint32_t at, began, now_;	/* the start of this state; when a person switched it on; the time of this step */
static bool person, told_lost, played, key_out;
static bool seek;			/* a person wants other headphones: do not call the known ones */
static bool bare;			/* the module does not get the old key, because these headphones want a new one */
static bool aim;			/* call the headphones in best[] when the module is ready */
static uint8_t tries, boots, asked;
static uint32_t next_play;

/* The numbers from the module go to this ring without the processor. A counter says how many came */
static uint8_t ring[256];
static uint32_t came, taken;
static uint8_t out[16];

/* the message that comes in */
static uint8_t head[5], body[BT_KEYS];
static uint16_t pos, len;
static uint32_t heard;			/* the time of the last number */

static uint8_t best[6];
static char best_name[BT_NAME];
static int best_db;
static uint32_t best_t;
static uint16_t handle;
static uint8_t sdk[3], groups[10], ngroups;
static uint16_t build;

/* For the fault text: the last messages, each with its first number and its time in tenths of a second */
static struct {
	uint16_t what;
	uint8_t first, t;
} last[10];
static uint8_t nlast;
static uint32_t woke;

static struct bt_saved saved;
static bool fresh;			/* the keys are from headphones that are not connected yet */
static bool new_pair, new_on;		/* what the slow thread must write */
static struct onoff_client clock_ask;	/* the serial line needs the exact clock of the crystal */
static bool clock_on;
static K_MUTEX_DEFINE(lock);

/* The speeds of the serial line. The first one is the usual one */
static const struct {
	uint32_t reg, baud;
} speeds[] = {
	{ UARTE_BAUDRATE_BAUDRATE_Baud115200, 115200 }, { UARTE_BAUDRATE_BAUDRATE_Baud1M, 1000000 },
	{ UARTE_BAUDRATE_BAUDRATE_Baud921600, 921600 }, { UARTE_BAUDRATE_BAUDRATE_Baud460800, 460800 },
	{ UARTE_BAUDRATE_BAUDRATE_Baud230400, 230400 }, { UARTE_BAUDRATE_BAUDRATE_Baud57600, 57600 },
	{ UARTE_BAUDRATE_BAUDRATE_Baud38400, 38400 },
};
static uint8_t speed;
static bool sending;

/* ---------- the serial line ---------- */

static void line_on(void)
{
	if (!clock_on) {
		sys_notify_init_spinwait(&clock_ask.notify);
		clock_on = onoff_request(z_nrf_clock_control_get_onoff(CLOCK_CONTROL_NRF_SUBSYS_HF), &clock_ask) >= 0;
	}
	nrf_gpio_pin_set(PIN_TX);
	nrf_gpio_cfg_output(PIN_TX);
	nrf_gpio_cfg_input(PIN_RX, NRF_GPIO_PIN_PULLUP);
	nrf_gpio_pin_set(PIN_READY);
	nrf_gpio_cfg_output(PIN_READY);
	nrf_gpio_cfg_input(PIN_ITS_READY, NRF_GPIO_PIN_PULLUP);

	NRF_TIMER4->MODE = TIMER_MODE_MODE_LowPowerCounter;
	NRF_TIMER4->BITMODE = TIMER_BITMODE_BITMODE_32Bit;
	NRF_TIMER4->TASKS_CLEAR = 1;
	NRF_TIMER4->TASKS_START = 1;
	NRF_PPI->CH[PPI_CH].EEP = (uint32_t)&NRF_UARTE0->EVENTS_RXDRDY;
	NRF_PPI->CH[PPI_CH].TEP = (uint32_t)&NRF_TIMER4->TASKS_COUNT;
	NRF_PPI->CHENSET = BIT(PPI_CH);

	NRF_UARTE0->PSEL.TXD = PIN_TX;
	NRF_UARTE0->PSEL.RXD = PIN_RX;
	NRF_UARTE0->PSEL.CTS = UARTE_PSEL_CTS_CONNECT_Disconnected << UARTE_PSEL_CTS_CONNECT_Pos;
	NRF_UARTE0->PSEL.RTS = UARTE_PSEL_RTS_CONNECT_Disconnected << UARTE_PSEL_RTS_CONNECT_Pos;
	NRF_UARTE0->BAUDRATE = speeds[speed].reg;
	NRF_UARTE0->ERRORSRC = NRF_UARTE0->ERRORSRC;
	NRF_UARTE0->CONFIG = 0;
	NRF_UARTE0->INTENCLR = UINT32_MAX;
	NRF_UARTE0->RXD.PTR = (uint32_t)ring;		/* each time the ring is full, it starts again */
	NRF_UARTE0->RXD.MAXCNT = sizeof(ring);
	NRF_UARTE0->SHORTS = UARTE_SHORTS_ENDRX_STARTRX_Msk;
	NRF_UARTE0->ENABLE = UARTE_ENABLE_ENABLE_Enabled;
	sending = false;
	NRF_UARTE0->TASKS_STARTRX = 1;
	came = taken = 0;
	pos = 0;
}

static void line_off(void)
{
	NRF_UARTE0->SHORTS = 0;
	NRF_UARTE0->TASKS_STOPTX = 1;
	NRF_UARTE0->TASKS_STOPRX = 1;
	k_busy_wait(700);				/* the last numbers: five at 115200 baud */
	NRF_UARTE0->ENABLE = 0;
	NRF_UARTE0->PSEL.TXD = NRF_UARTE0->PSEL.RXD = UINT32_MAX;
	NRF_PPI->CHENCLR = BIT(PPI_CH);
	NRF_TIMER4->TASKS_STOP = 1;
	NRF_TIMER4->TASKS_SHUTDOWN = 1;
	nrf_gpio_cfg_default(PIN_TX);
	nrf_gpio_cfg_default(PIN_RX);
	nrf_gpio_cfg_default(PIN_READY);
	nrf_gpio_cfg_default(PIN_ITS_READY);
	if (clock_on) {
		(void)onoff_cancel_or_release(z_nrf_clock_control_get_onoff(CLOCK_CONTROL_NRF_SUBSYS_HF), &clock_ask);
		clock_on = false;
	}
}

/* The chip sets this event after the last number, and only the chip can set it */
static bool line_free(void)
{
	if (sending && NRF_UARTE0->EVENTS_ENDTX) {
		sending = false;
	}
	return !sending;
}

static void push(const uint8_t *p, uint32_t n)
{
	sending = true;
	NRF_UARTE0->EVENTS_ENDTX = 0;
	NRF_UARTE0->TXD.PTR = (uint32_t)p;
	NRF_UARTE0->TXD.MAXCNT = n;
	NRF_UARTE0->TASKS_STARTTX = 1;
}

/* A short message. The one before it is nearly always out: they are milliseconds long, and seconds apart */
static void say(uint16_t what, const uint8_t *p, uint8_t n)
{
	for (int i = 0; i < 40 && !line_free(); i++) {
		k_busy_wait(100);
	}
	out[0] = SIGN;
	sys_put_le16(what, out + 1);
	sys_put_le16(n, out + 3);
	if (n) {
		memcpy(out + 5, p, n);
	}
	push(out, 5u + n);
}

static void say1(uint16_t what, uint8_t v)
{
	say(what, &v, 1);
}

static void call(const uint8_t *who)
{
	uint8_t p[7];

	memcpy(p, who, 6);
	p[6] = 0;			/* the sound comes over the I2S lines */
	say(C_JOIN, p, 7);
}

/* ---------- the states ---------- */

static void go(enum state s)
{
	st = s;
	at = now_;
}

static void off(void)
{
	if (st != S_OFF && st != S_DEAD) {
		board_bt_reset(true);
		line_off();
	}
	go(S_OFF);
	person = false;
}

static void wake(void)
{
	board_bt_reset(true);
	line_on();
	key_out = false;
	go(S_RESET);
}

static void again(void)			/* the module starts again, and knows no keys */
{
	board_bt_reset(true);
	line_off();
	wake();
}

static void keep_on(bool on)
{
	if (saved.known && saved.on != on) {
		saved.on = on;
		new_on = true;
	}
}

static void join_best(void)
{
	call(best);
	go(S_JOIN);
}

static void search(void)
{
	best_db = -1000;
	say1(C_SEARCH, 1);
	go(S_SEARCH);
}

static void next_try(void)		/* nobody answered */
{
	if (fresh) {			/* the keys of headphones that did not come: back to the ones we know */
		fresh = false;
		store_bt_read(&saved);
	}
	tries++;
	if (person) {
		if (now_ - began > PERSON_MS) {
			off();
		} else {
			search();
		}
	} else if (saved.known && tries < START_TRIES) {
		go(S_REST);
	} else {
		off();			/* it stays "on" for the next start of the SP-1 */
	}
}

static void joined(uint16_t n)
{
	handle = n >= 8 ? sys_get_le16(body + 6) : 0;
	if (st == S_SEARCH) {
		say1(C_SEARCH, 0);	/* they answered late */
	}
	if (n >= 6 && (!saved.known || memcmp(saved.who, body, 6) != 0)) {
		memcpy(saved.who, body, 6);
		memset(saved.name, 0, sizeof(saved.name));
		saved.known = saved.on = 1;
		new_pair = true;
	}
	if (st == S_JOIN && best_name[0] && memcmp(saved.who, best, 6) == 0 &&
	    memcmp(saved.name, best_name, sizeof(saved.name)) != 0) {
		memcpy(saved.name, best_name, sizeof(saved.name));
		new_pair = true;
	}
	new_pair |= fresh;
	fresh = seek = bare = aim = false;	/* the module has the right key now */
	keep_on(true);
	tries = asked = 0;
	played = false;
	next_play = now_;
	go(S_ON);
}

/* The name is one of the small packets after the first ten numbers: length, kind, text */
static void take_name(uint16_t n)
{
	memset(best_name, 0, sizeof(best_name));
	for (uint32_t i = 10; i + 1 < n && body[i]; i += 1u + body[i]) {
		if (body[i + 1] == 8 || body[i + 1] == 9) {
			for (uint32_t k = 0; k + 1 < body[i] && k < sizeof(best_name) && i + 2 + k < n; k++) {
				best_name[k] = (char)body[i + 2 + k];
			}
			return;
		}
	}
}

/* Is this a pair of headphones or a speaker? The class says "audio". How well do we hear it? */
static void found(uint16_t n)
{
	uint32_t class_;
	int db;

	if (n < 10 || st != S_SEARCH) {
		return;
	}
	class_ = body[6] | body[7] << 8 | (uint32_t)body[8] << 16;
	switch (class_ >> 8 & 31) {
	case 4:
		break;
	case 1:				/* a computer or a phone can also say "audio" */
	case 2:
		return;
	default:
		if (!(class_ & BIT(21))) {
			return;
		}
	}
	db = (int8_t)body[9];
	if ((class_ >> 8 & 31) == 4 && (class_ >> 2 & 63) > 10) {
		db -= 20;		/* a television or a camera: only if there is nothing else */
	}
	if (best_db == -1000) {
		best_t = now_;
	}
	if (db > best_db) {
		best_db = db;
		memcpy(best, body, 6);
		take_name(n);
	} else if (memcmp(best, body, 6) == 0 && !best_name[0]) {
		take_name(n);		/* the name can come in a later message */
	}
}

static void message(uint16_t what, uint16_t n)
{
	uint8_t first = n ? body[0] : 0;

	/* Not the many devices around us, and not each "I have done it" */
	if (what != E_FOUND && what != E_VERSION && ((what & 0xff) != 1 || first)) {
		last[nlast % ARRAY_SIZE(last)].what = what;
		last[nlast % ARRAY_SIZE(last)].first = first;
		last[nlast % ARRAY_SIZE(last)].t = (uint8_t)MIN((now_ - woke) / 100u, 255u);
		nlast = nlast + 1u < 250u ? nlast + 1u : 240u;	/* 240 is 0 of the next round */
	}

	switch (what) {
	case E_STARTED:
		if (st == S_BOOT || st == S_STRAP) {
			nrf_gpio_pin_clear(PIN_READY);
			go(S_KEYS);
		}
		break;
	case E_NVRAM:			/* the key of the new headphones. The module forgets it without power, so we keep it */
		if (n >= 2 && n <= BT_KEYS && (saved.nkeys != n || memcmp(saved.keys, body, n) != 0)) {
			memcpy(saved.keys, body, n);
			saved.nkeys = n;
			if (st == S_ON || st == S_CALL) {
				new_pair = saved.known;
			} else {
				fresh = true;
			}
		}
		break;
	case E_FOUND:
		found(n);
		break;
	case E_SEARCH_END:
		if (st == S_SEARCH) {
			if (best_db == -1000) {
				say1(C_SEARCH, 1);
			} else {
				best_t = now_ - CHOOSE_MS;
			}
		}
		break;
	case E_CONFIRM:			/* "is this number right?" There is no display, so: yes */
		if (n >= 6 && (st == S_JOIN || st == S_CALL)) {
			uint8_t p[7];

			memcpy(p, body, 6);
			p[6] = 1;
			say(C_CONFIRM, p, 7);
		}
		break;
	case E_JOINED:
		if (st != S_BYE && st != S_OFF) {
			joined(n);
		}
		break;
	case E_NO_SOUND:
	case E_JOIN_FAILED:
		if (st == S_CALL || st == S_JOIN) {
			next_try();
		}
		break;
	case E_LEFT:
		if (st == S_ON) {
			told_lost = true;
			tries = 0;
			person = false;
			go(S_REST);
		} else if (st == S_BYE) {
			off();
		}
		break;
	case E_PLAYS:
		played = true;
		break;
	case E_STOPS:			/* by the headphones: the sound goes on after a moment */
		played = false;
		asked = 0;
		next_play = now_ + 1000;
		break;
	case E_VERSION:
		if (n >= 9) {
			memcpy(sdk, body, 3);
			build = sys_get_le16(body + 3);
			ngroups = (uint8_t)MIN(n - 9, (int)sizeof(groups));
			memcpy(groups, body + 9, ngroups);
		}
		if (st == S_BOOT) {		/* its first message was lost, but it is awake */
			go(S_KEYS);
		}
		break;
	default:
		break;
	}
}

static void listen(void)
{
	uint32_t until = came;		/* what was there one step ago is surely in the memory now */

	NRF_TIMER4->TASKS_CAPTURE[0] = 1;
	came = NRF_TIMER4->CC[0];
	if (came - taken > sizeof(ring)) {
		taken = until = came;	/* too late, some are lost. The next message starts new */
		pos = 0;
	}
	if (taken != until) {
		heard = now_;
	} else if (pos && now_ - heard > 60) {
		pos = 0;		/* half a message, and then nothing */
	}
	while (taken != until && st != S_OFF) {
		uint8_t b = ring[taken++ % sizeof(ring)];

		if (pos < 5) {
			if (pos || b == SIGN) {
				head[pos++] = b;
			}
			if (pos < 5) {
				continue;
			}
			len = sys_get_le16(head + 3);
			if (len > 1100) {
				pos = 0;
				continue;
			}
		} else {
			if (pos - 5 < (int)sizeof(body)) {
				body[pos - 5] = b;
			}
			pos++;
		}
		if (pos == 5 + len) {
			pos = 0;
			if (len <= sizeof(body) || sys_get_le16(head + 1) != E_NVRAM) {
				message(sys_get_le16(head + 1), MIN(len, sizeof(body)));
			}
		}
	}
}

/* ---------- the module does not answer: what does it do? ----------
 * Only for the fault text, after a person has switched Bluetooth on for the
 * first time. It listens at other speeds, and then it asks the part of the chip
 * that is always there, its ROM, for a sign of life. This only asks: it never
 * changes the memory of the chip.
 */
#define PROBES	(ARRAY_SIZE(speeds) + 2)	/* each speed, then the ROM, then the line itself */
static struct {
	uint16_t n;				/* so many numbers came */
	uint8_t bad, d[8];			/* the kinds of errors on the line; the first numbers */
} probe[PROBES];
static uint8_t levels;				/* the two lines from the module, each with a pull up and with a pull down */
static bool probed, changed;

static void note(int k)
{
	NRF_TIMER4->TASKS_CAPTURE[0] = 1;
	probe[k].n = (uint16_t)MIN(NRF_TIMER4->CC[0], 65535u);
	probe[k].bad = (uint8_t)NRF_UARTE0->ERRORSRC;
	memcpy(probe[k].d, ring, sizeof(probe[k].d));
}

/* Does the module hold this line, or does it follow our weak pull? */
static uint8_t pulls(uint32_t pin)
{
	uint8_t l;

	nrf_gpio_cfg_input(pin, NRF_GPIO_PIN_PULLDOWN);
	k_busy_wait(30);
	l = (uint8_t)nrf_gpio_pin_read(pin);
	nrf_gpio_cfg_input(pin, NRF_GPIO_PIN_PULLUP);
	k_busy_wait(30);
	return (uint8_t)(l | nrf_gpio_pin_read(pin) << 1);
}

static void note_line(void)
{
	memset(probe, 0, sizeof(probe));
	note(0);
	levels = (uint8_t)(pulls(PIN_ITS_READY) | pulls(PIN_RX) << 2);
}

/* False: a person has switched it off meanwhile */
static bool nap(int ms)
{
	k_msleep(ms);
	return st == S_PROBE;
}

static bool try_speed(int k, bool rom)
{
	static const uint8_t version[5] = { SIGN, 0x02, 0xff, 0, 0 }, hello[4] = { 0x01, 0x03, 0x0c, 0x00 };

	board_bt_reset(true);
	line_off();
	speed = rom ? 0 : (uint8_t)k;
	memset(ring, 0, 8);
	line_on();
	if (rom) {
		nrf_gpio_pin_clear(PIN_READY);	/* with this, the ROM waits for a question and does not start the program */
	}
	if (!nap(20)) {
		return false;
	}
	board_bt_reset(false);
	if (!nap(50)) {
		return false;
	}
	nrf_gpio_pin_clear(PIN_READY);
	if (!nap(rom ? 400 : 1100)) {
		return false;
	}
	if (!rom) {
		push(version, sizeof(version));
		if (!nap(200)) {
			return false;
		}
	}
	push(hello, sizeof(hello));		/* "start again", which each Bluetooth chip answers */
	if (!nap(200)) {
		return false;
	}
	note(k);
	return true;
}

/* Does our own side hear something? The module is off, and our weak pull moves the line like a sender: two numbers */
static void try_line(int k)
{
	const uint32_t bits = 0x19u << 1 | 1u << 9 | 0x02u << 11 | 1u << 19;
	uint32_t t0;
	unsigned int key;

	board_bt_reset(true);
	line_off();
	speed = 0;
	memset(ring, 0, 8);
	line_on();
	k_msleep(3);
	key = irq_lock();
	t0 = DWT->CYCCNT;
	for (uint32_t i = 0; i < 20; i++) {
		nrf_gpio_cfg_input(PIN_RX, bits >> i & 1 ? NRF_GPIO_PIN_PULLUP : NRF_GPIO_PIN_PULLDOWN);
		while (DWT->CYCCNT - t0 < (i + 1) * 5556u / 10u) {
		}
	}
	irq_unlock(key);
	k_msleep(2);
	note(k);
}

static bool talks(int k)			/* a message of the program that we need */
{
	for (int i = 0; i < 6; i++) {
		if (probe[k].d[i] == SIGN && (probe[k].d[i + 1] == 0x05 || probe[k].d[i + 1] == 0x02)) {
			return true;
		}
	}
	return false;
}

void bt_probe(void)
{
	int found = -1;
	bool on = true;

	if (st != S_PROBE) {
		return;
	}
	for (int k = 1; k < (int)ARRAY_SIZE(speeds) && on && found < 0; k++) {
		on = try_speed(k, false);
		if (on && talks(k)) {
			found = k;
		}
	}
	if (on && found < 0) {
		on = try_speed(ARRAY_SIZE(speeds), true);
		if (on) {
			try_line(PROBES - 1);
		}
	}
	k_mutex_lock(&lock, K_FOREVER);
	probed = true;
	changed = on && found < 0 && probe[PROBES - 2].n >= 7 && probe[PROBES - 2].d[0] == 0x04;	/* the ROM has answered */
	speed = found < 0 ? 0 : (uint8_t)found;
	if (st == S_PROBE) {
		now_ = k_uptime_get_32();
		if (found >= 0) {			/* the right program at another speed */
			began = now_;
			again();
		} else {
			board_bt_reset(true);
			line_off();
			person = false;
			go(S_DEAD);
		}
	}
	k_mutex_unlock(&lock);
}

int bt_probe_tell(char *o, int size)
{
	int n;

	if (!probed) {
		return 0;
	}
	n = snprintf(o, (size_t)size, "bt probe %x", levels);
	for (int k = 0; k < (int)PROBES && n < size; k++) {
		n += snprintf(o + n, (size_t)(size - n), ", %s%u", k < (int)ARRAY_SIZE(speeds) ? "" : k == PROBES - 2 ? "rom " : "line ",
			      probe[k].n);
		if (probe[k].n && n < size) {
			n += snprintf(o + n, (size_t)(size - n), "/%x ", probe[k].bad);
			for (int i = 0; i < MIN(probe[k].n, 8) && n < size; i++) {
				n += snprintf(o + n, (size_t)(size - n), "%02x", probe[k].d[i]);
			}
		}
	}
	return MIN(n, size - 1);
}

void bt_step(uint32_t now)
{
	uint32_t t;

	now_ = now;
	if (st == S_OFF || st == S_PROBE || k_mutex_lock(&lock, K_NO_WAIT) != 0) {
		return;
	}
	if (st != S_DEAD) {
		listen();
	}
	t = now_ - at;

	switch (st) {
	case S_RESET:
		if (t >= 10) {
			board_bt_reset(false);
			go(S_STRAP);
		}
		break;
	case S_STRAP:
		if (t >= 50) {
			nrf_gpio_pin_clear(PIN_READY);
			go(S_BOOT);
		}
		break;
	case S_BOOT:
		if (t >= ASK_MS && t < BOOT_MS && now_ - next_play > 500) {
			next_play = now_;
			say(C_VERSION, NULL, 0);
		}
		if (t >= (saved.known ? AGAIN_MS : BOOT_MS)) {
			if (saved.known && ++boots < 3) {
				again();
			} else if (person && !saved.known) {
				note_line();
				go(S_PROBE);		/* bt_probe() goes on */
			} else {
				board_bt_reset(true);
				line_off();
				person = false;
				go(S_DEAD);
			}
		}
		break;
	case S_KEYS:			/* give it the key first, and then some time */
		if (t < 2) {
			break;
		}
		boots = 0;
		if (!key_out && saved.nkeys && !bare) {
			key_out = true;
			saved.head[0] = SIGN;
			sys_put_le16(C_NVRAM, saved.head + 1);
			sys_put_le16(saved.nkeys, saved.head + 3);
			push(saved.head, 5u + saved.nkeys);
		}
		if (t >= 200 && line_free()) {
			say(C_VERSION, NULL, 0);
			if (aim) {
				aim = false;
				join_best();
			} else if (saved.known && !seek) {
				call(saved.who);
				go(S_CALL);
			} else {
				search();
			}
		}
		break;
	case S_REST:
		if (t >= 2500) {
			call(saved.who);
			go(S_CALL);
		}
		break;
	case S_CALL:
	case S_JOIN:
		if (t >= (st == S_CALL ? CALL_MS : JOIN_MS)) {
			next_try();
		}
		break;
	case S_SEARCH:
		if (best_db != -1000 && now_ - best_t >= CHOOSE_MS) {
			if (saved.nkeys && !bare && memcmp(best, saved.who, 6) == 0) {
				/* The known headphones want a new key: the module must forget the old one */
				bare = aim = true;
				again();
			} else {
				say1(C_SEARCH, 0);
				join_best();
			}
		} else if (t >= SEARCH_MS) {
			if (now_ - began > PERSON_MS) {
				off();
			} else if (saved.known && !seek && bare) {
				bare = false;		/* the old key again */
				again();
			} else {
				say1(C_SEARCH, 0);
				if (saved.known && !seek) {
					call(saved.who);
					go(S_CALL);
				} else {
					search();
				}
			}
		}
		break;
	case S_ON:
		if (!played && asked < PLAY_TRIES && (int32_t)(now_ - next_play) >= 0) {
			uint8_t p[4];

			asked++;
			next_play = now_ + 1500;
			sys_put_le16(handle, p);
			p[2] = 3;	/* 48 kHz */
			p[3] = 1;	/* stereo */
			say(C_PLAY, p, 4);
		}
		if (t > 3000) {
			person = false;
		}
		break;
	case S_BYE:
		if (t >= 300) {
			off();
		}
		break;
	case S_DEAD:
		if (t >= DEAD_MS) {
			st = S_OFF;
			boots = 0;
		}
		break;
	default:
		break;
	}
	k_mutex_unlock(&lock);
}

static void leave(void)
{
	uint8_t p[2];

	sys_put_le16(handle, p);
	say(C_LEAVE, p, 2);
	go(S_BYE);
}

/* The headphones hear that this is the end, so another device can have them at once */
static void goodbye(void)
{
	if (st == S_ON) {
		leave();
		for (int i = 0; i < 30 && st == S_BYE; i++) {
			k_msleep(10);
			now_ = k_uptime_get_32();
			listen();
		}
	}
	off();
}

static void start(bool by_person)
{
	person = by_person;
	began = woke = now_;
	tries = boots = nlast = ngroups = 0;
	bare = seek;
	aim = false;
	wake();
}

void bt_switch(enum bt_want to)
{
	k_mutex_lock(&lock, K_FOREVER);
	now_ = k_uptime_get_32();
	if (to == BT_GO_NEW) {
		goodbye();
		seek = true;
		start(true);
	} else if (to == BT_GO_ON && (st == S_OFF || st == S_DEAD)) {
		seek = false;
		start(true);
	} else if (to == BT_GO_OFF && st != S_OFF && st != S_DEAD) {
		keep_on(false);
		if (st == S_ON) {
			leave();
		} else {
			off();
		}
	}
	k_mutex_unlock(&lock);
}

void bt_start(void)
{
	store_bt_read(&saved);
	if (saved.known && saved.on) {
		now_ = k_uptime_get_32();
		start(false);
	}
}

void bt_down(void)
{
	k_mutex_lock(&lock, K_FOREVER);
	now_ = k_uptime_get_32();
	goodbye();
	k_mutex_unlock(&lock);
}

void bt_save(bool last)
{
	bool pair, on;

	if (!new_pair && !new_on) {
		return;
	}
	k_mutex_lock(&lock, K_FOREVER);
	if (!last && st == S_ON && k_uptime_get_32() - at < 1500) {
		k_mutex_unlock(&lock);		/* maybe the key is still on its way */
		return;
	}
	pair = new_pair;
	on = saved.on;
	if (pair) {
		store_bt_take(&saved);
	}
	new_pair = new_on = false;
	k_mutex_unlock(&lock);			/* the control loop goes on while this writes */
	if (pair) {
		store_bt_write();
	} else {
		store_bt_switch(on);
	}
}

enum bt_view bt_view(void)
{
	switch (st) {
	case S_OFF:
	case S_BYE:
		return BT_OFF;
	case S_SEARCH:
		return BT_SEARCHING;
	case S_ON:
		return BT_ON;
	case S_DEAD:
		return BT_DEAD;
	case S_JOIN:
		return BT_FOUND;
	default:
		return BT_JOINING;
	}
}

bool bt_asked(void)
{
	return person;
}

bool bt_lost(void)
{
	bool l = told_lost;

	told_lost = false;
	return l;
}

bool bt_known(char name[BT_NAME + 1])
{
	memcpy(name, st == S_JOIN ? best_name : saved.name, BT_NAME);
	name[BT_NAME] = 0;
	return saved.known;
}

bool bt_changed(void)
{
	return changed;
}

int bt_tell(char *o, int size)
{
	static const char *const word[] = { "off", "reset", "strap", "boot", "keys", "call", "rest", "search", "join", "on", "bye", "dead", "probe" };
	int n = snprintf(o, (size_t)size, "bt %s, known %u, key %u", word[st], saved.known, saved.nkeys);

	if (ngroups && n < size) {
		n += snprintf(o + n, (size_t)(size - n), ", sdk %u.%u.%u.%u groups", sdk[0], sdk[1], sdk[2], build);
		for (int i = 0; i < ngroups && n < size; i++) {
			n += snprintf(o + n, (size_t)(size - n), " %x", groups[i]);
		}
	}
	for (int i = MAX(0, nlast - (int)ARRAY_SIZE(last)); i < nlast && n < size; i++) {
		int k = i % (int)ARRAY_SIZE(last);

		n += snprintf(o + n, (size_t)(size - n), ", %x(%x) %u", last[k].what, last[k].first, last[k].t);
	}
	return MIN(n, size - 1);
}
