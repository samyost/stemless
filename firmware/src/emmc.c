/*
 * SPDX-License-Identifier: MIT
 *
 * The memory chip of the SP-1, a Toshiba THGBMNG5D1LBAIL with one data line.
 *
 * The nRF52840 has no part for such a chip, so the orders go out pin by pin,
 * and the data goes through SPIM3. How this works on this board, the moments
 * at which a line is read, the start of the chip and the two ways to move data
 * are from Wakes for the SP-1 (Copyright (c) 2026 Adara Barami | Worldwave), which has
 * them from sp1-tape-looper (Copyright (c) 2026 chattock) and SP-1-dev
 * (Copyright (c) 2026 Tim Knapen), all MIT, see NOTICE.md. The numbers in the
 * comments were measured by these projects on real SP-1s.
 *
 * The chip changes its lines after the clock goes down, and we read them while the clock is
 * up. After the first zero of an answer, the next read sees this zero again.
 * So an answer in our memory begins with its start bit, and a block of data does not.
 *
 * Orders that this program gives: 0, 1, 2, 3, 7, 8, 12, 13, 16, 17, 24, 25. None of them
 * changes the settings of the chip, and none of them wipes a part of it.
 */

#include <string.h>

#include <zephyr/kernel.h>
#include <cmsis_core.h>
#include <hal/nrf_gpio.h>

#include "emmc.h"

#define PIN_CLK		NRF_GPIO_PIN_MAP(0, 6)
#define PIN_DAT		NRF_GPIO_PIN_MAP(0, 7)
#define PIN_CMD		NRF_GPIO_PIN_MAP(0, 8)
#define PIN_POWER	NRF_GPIO_PIN_MAP(0, 14)		/* the supply of its lines */
#define PIN_RESET	NRF_GPIO_PIN_MAP(1, 8)		/* low = reset */

/* The three lines are on port 0 */
#define CLK		(1u << 6)
#define DAT		(1u << 7)
#define CMD		(1u << 8)
#define UP(m)		(NRF_P0->OUTSET = (m))
#define DOWN(m)		(NRF_P0->OUTCLR = (m))
#define IS(m)		((NRF_P0->IN & (m)) != 0u)

#define START_MS	1000u		/* until it is ready, at most */
#define DATA_MS		100u		/* until a block comes */
#define BUSY_MS		500u		/* until a block is written */

#define SHORT_R		48u		/* bits of an answer */
#define DATA_R		38u		/* the same if a block follows: it can start before the answer ends */
#define LONG_R		138u

/* In the answer to a write: out of the chip, a wrong place, a wrong length, protected, locked. Then nothing must be sent */
#define NOT_NOW		0xe6000000u

enum how { DMA, PINS, SLOW };		/* SPIM3 at 16 MHz; pin by pin; pin by pin with 1 us */

struct emmc_counts emmc_counts;
static bool ready, fast, row;		/* fast: the start is over. row: a row of blocks is open */
static uint32_t blocks, next;		/* its size; the next block of the row */
static uint8_t room[4 + EMMC_BLOCK + 2] __aligned(4);
#define frame		(room + 2)	/* two bytes before the data, and its check number after it. The data can be read as words */
#define FRAME		(2 + EMMC_BLOCK + 2)

/* CRC-16, polynomial 0x1021 */
static const uint16_t crc_half[16] = {
	0x0000, 0x1021, 0x2042, 0x3063, 0x4084, 0x50a5, 0x60c6, 0x70e7,
	0x8108, 0x9129, 0xa14a, 0xb16b, 0xc18c, 0xd1ad, 0xe1ce, 0xf1ef,
};

static uint16_t crc16(const uint8_t *d, uint32_t n)
{
	uint32_t c = 0;

	while (n--) {
		const uint32_t b = *d++;

		c = (c << 4 ^ crc_half[(c >> 12 ^ b >> 4) & 15u]) & 0xffffu;
		c = (c << 4 ^ crc_half[(c >> 12 ^ b) & 15u]) & 0xffffu;
	}
	return (uint16_t)c;
}

static uint8_t crc7(const uint8_t *d, uint32_t n)	/* with the end bit */
{
	uint8_t c = 0;

	while (n--) {
		c ^= *d++;
		for (int i = 0; i < 8; i++) {
			c = (uint8_t)(c & 0x80 ? c << 1 ^ 0x12 : c << 1);
		}
	}
	return c | 1u;
}

static inline void half(bool slow)
{
	if (slow) {
		k_busy_wait(1);
	} else {
		__asm__ volatile("nop\nnop\nnop");	/* the chip needs 10 ns */
	}
}

static inline void pulse(bool slow)
{
	UP(CLK);
	half(slow);
	DOWN(CLK);
	half(slow);
}

static inline bool bit_in(uint32_t line, bool slow)
{
	bool b;

	UP(CLK);
	half(slow);
	b = IS(line);
	DOWN(CLK);
	half(slow);
	return b;
}

/* ---------- SPIM3: its way to send and to take bits is the one of the chip ---------- */

static bool dma(const uint8_t *out, uint8_t *in, uint32_t n)
{
	uint32_t c0;
	bool done;

	NRF_SPIM3->PSEL.MOSI = out ? PIN_DAT : UINT32_MAX;
	NRF_SPIM3->PSEL.MISO = in ? PIN_DAT : UINT32_MAX;
	NRF_SPIM3->ENABLE = 7;
	NRF_SPIM3->TXD.PTR = (uint32_t)out;
	NRF_SPIM3->TXD.MAXCNT = out ? n : 0u;
	NRF_SPIM3->RXD.PTR = (uint32_t)in;
	NRF_SPIM3->RXD.MAXCNT = in ? n : 0u;
	NRF_SPIM3->EVENTS_END = 0;
	NRF_SPIM3->TASKS_START = 1;
	c0 = DWT->CYCCNT;		/* it runs since synth_init() */
	while (!NRF_SPIM3->EVENTS_END && DWT->CYCCNT - c0 < 5000u * 64u) {
	}
	/* Look again: the sound can stop this thread between the two questions above */
	done = NRF_SPIM3->EVENTS_END != 0u;
	if (!done) {
		emmc_counts.late++;
		NRF_SPIM3->TASKS_STOP = 1;
	}
	NRF_SPIM3->ENABLE = 0;		/* the pins are free again, and as they were before */
	return done;
}

/* ---------- orders ---------- */

/* @n: how many bits of the answer, the first one is its start bit. 0 = there is no answer */
static bool order_once(uint8_t what, uint32_t arg, uint8_t *answer, uint32_t n, bool slow)
{
	uint8_t f[6] = { 0x40u | what, (uint8_t)(arg >> 24), (uint8_t)(arg >> 16), (uint8_t)(arg >> 8), (uint8_t)arg };
	int t;

	f[5] = crc7(f, 5);
	nrf_gpio_cfg_input(PIN_CMD, NRF_GPIO_PIN_PULLUP);	/* the end of the last answer */
	for (int i = 0; i < 24; i++) {
		pulse(slow);
	}
	UP(CMD);
	nrf_gpio_cfg_output(PIN_CMD);
	for (int i = 0; i < 48; i++) {
		if (f[i / 8] >> (7 - i % 8) & 1u) {
			UP(CMD);
		} else {
			DOWN(CMD);
		}
		pulse(slow);
	}
	nrf_gpio_cfg_input(PIN_CMD, NRF_GPIO_PIN_PULLUP);
	if (n == 0) {
		return true;
	}
	for (t = 0; t < 200; t++) {
		pulse(slow);
		if (!IS(CMD)) {
			break;
		}
	}
	if (t == 200) {
		return false;
	}
	memset(answer, 0, DIV_ROUND_UP(n, 8));
	for (uint32_t i = 0; i < n; i++) {
		answer[i / 8] |= (uint8_t)(bit_in(CMD, slow) << (7 - i % 8));
	}
	return true;
}

static bool order(uint8_t what, uint32_t arg, uint8_t *answer, uint32_t n)
{
	for (int t = 0; t < 8; t++) {
		if (order_once(what, arg, answer, n, !fast || t > 3)) {
			return true;
		}
		emmc_counts.tries++;
		if (t == 0) {
			for (int i = 0; i < 16; i++) {
				pulse(!fast);
			}
		} else {
			k_msleep(2);
		}
	}
	return false;
}

static uint32_t number(const uint8_t *answer, int from)	/* 32 bits */
{
	uint32_t v = 0;

	for (int i = from; i < from + 32; i++) {
		v = v << 1 | (answer[i / 8] >> (7 - i % 8) & 1u);
	}
	return v;
}

/* ---------- data ---------- */

static bool take(uint8_t *to, enum how how)
{
	const bool slow = how == SLOW;
	uint32_t t0 = k_uptime_get_32();
	uint8_t check[4] __aligned(4);
	int i;

	nrf_gpio_cfg_input(PIN_DAT, NRF_GPIO_PIN_PULLUP);
	for (;;) {			/* the start bit. The chip waits for our clock, so nothing gets lost between two looks */
		for (i = 0; i < 64 && bit_in(DAT, slow); i++) {
		}
		if (i < 64) {
			break;
		}
		if (k_uptime_get_32() - t0 >= DATA_MS) {
			emmc_counts.late++;
			return false;
		}
	}
	if (how == DMA) {
		if (!dma(NULL, to, EMMC_BLOCK) || !dma(NULL, check, 2)) {
			return false;
		}
	} else {
		for (i = 0; i < (int)EMMC_BLOCK + 2; i++) {
			uint8_t b = 0;

			for (int k = 0; k < 8; k++) {
				b = (uint8_t)(b << 1 | bit_in(DAT, slow));
			}
			if (i < (int)EMMC_BLOCK) {
				to[i] = b;
			} else {
				check[i - (int)EMMC_BLOCK] = b;
			}
		}
	}
	pulse(slow);
	if (crc16(to, EMMC_BLOCK) != (check[0] << 8 | check[1])) {
		emmc_counts.wrong++;
		return false;
	}
	return true;
}

static bool wait_written(bool slow)	/* the chip holds its data line down while it writes */
{
	uint32_t t0 = k_uptime_get_32();

	nrf_gpio_cfg_input(PIN_DAT, NRF_GPIO_PIN_PULLUP);
	for (;;) {
		uint32_t t;

		for (int i = 0; i < 64; i++) {
			pulse(slow);
			if (IS(DAT)) {
				return true;
			}
		}
		t = k_uptime_get_32() - t0;
		if (t >= BUSY_MS) {
			emmc_counts.late++;
			return false;
		}
		if (t) {
			k_usleep(50);		/* it can need long: the others get their time */
		}
	}
}

/* What is in the frame goes to the chip. True = the chip has taken it and written it */
static bool give(enum how how)
{
	const bool slow = how == SLOW;
	int said = -1;
	bool done;

	UP(DAT);
	nrf_gpio_cfg(PIN_DAT, NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL,
		     NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
	frame[0] = 0xff;
	frame[1] = 0xfe;		/* seven bits rest, and the start bit */
	if (how == DMA) {
		if (!dma(frame, NULL, FRAME)) {
			nrf_gpio_cfg_input(PIN_DAT, NRF_GPIO_PIN_PULLUP);
			return false;
		}
	} else {
		for (uint32_t i = 0; i < 8 * FRAME; i++) {
			if (frame[i / 8] >> (7 - i % 8) & 1u) {
				UP(DAT);
			} else {
				DOWN(DAT);
			}
			half(slow);
			pulse(slow);
		}
	}
	/* The end bit by hand: the answer of the chip comes two clocks later, and SPIM3 would run past it */
	UP(DAT);
	half(slow);
	pulse(slow);
	nrf_gpio_cfg_input(PIN_DAT, NRF_GPIO_PIN_PULLUP);
	for (int i = 0; i < 16 && said < 0; i++) {
		if (!bit_in(DAT, slow)) {
			said = 0;
			for (int k = 0; k < 3; k++) {
				said = said << 1 | bit_in(DAT, slow);
			}
		}
	}
	done = wait_written(slow);	/* also after a no */
	if (said != 2) {
		emmc_counts.refused++;
		return false;
	}
	return done;
}

bool emmc_flush(void)
{
	uint8_t r[SHORT_R / 8];
	bool ok;

	if (!row) {
		return ready;
	}
	row = false;
	ok = order(12, 0, r, SHORT_R);
	return wait_written(false) && ok;
}

/* ---------- for the others ---------- */

static bool block_in(uint8_t what, uint32_t arg, uint8_t *to)
{
	uint8_t r[DIV_ROUND_UP(DATA_R, 8)];

	for (enum how h = DMA; h <= SLOW; h++) {
		if (!order(what, arg, r, DATA_R)) {
			return false;
		}
		if (take(to, h)) {
			return true;
		}
	}
	return false;
}

bool emmc_start(void)
{
	uint8_t r[DIV_ROUND_UP(LONG_R, 8)];
	uint32_t t0;
	bool up = false;

	emmc_stop();
	k_msleep(5);
	memset(&emmc_counts, 0, sizeof(emmc_counts));
	nrf_gpio_cfg(PIN_CLK, NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL,
		     NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
	DOWN(CLK);
	UP(CMD);
	nrf_gpio_cfg_output(PIN_CMD);
	nrf_gpio_cfg_input(PIN_DAT, NRF_GPIO_PIN_PULLUP);
	nrf_gpio_cfg_output(PIN_RESET);

	NRF_SPIM3->ENABLE = 0;
	NRF_SPIM3->PSEL.SCK = PIN_CLK;
	NRF_SPIM3->PSEL.CSN = UINT32_MAX;
	NRF_SPIM3->FREQUENCY = 0x0a000000u;	/* 16 MHz. The chip can do 26 */
	NRF_SPIM3->CONFIG = 0;
	NRF_SPIM3->ORC = 0xff;

	t0 = k_uptime_get_32();
	nrf_gpio_pin_set(PIN_POWER);
	k_msleep(10);
	nrf_gpio_pin_set(PIN_RESET);		/* it was low since the start of this program */
	k_msleep(2);
	for (int i = 0; i < 80; i++) {
		pulse(true);
	}
	(void)order_once(0, 0, NULL, 0, true);
	k_msleep(1);
	while (!up && k_uptime_get_32() - t0 < START_MS) {
		up = order_once(1, 0x40ff8000u, r, SHORT_R, true) && (number(r, 8) & 0x80000000u);
		if (!up) {
			k_msleep(1);
		}
	}
	/* 2: its name, which nobody needs. 3: it gets the number 1. 7: it is the one that we talk to. 16: blocks of 512 bytes */
	if (!up || !order(2, 0, r, LONG_R) || !order(3, 1u << 16, r, SHORT_R) || !order(7, 1u << 16, r, SHORT_R) ||
	    !order(16, EMMC_BLOCK, r, SHORT_R)) {
		emmc_stop();
		return false;
	}
	fast = true;
	if (!block_in(8, 0, emmc_frame())) {	/* what it says about itself */
		emmc_stop();
		return false;
	}
	memcpy(&blocks, emmc_frame() + 212, 4);
	ready = blocks != 0;
	return ready;
}

bool emmc_ready(void)
{
	return ready;
}

uint32_t emmc_blocks(void)
{
	return ready ? blocks : 0;
}

bool emmc_read(uint32_t block, void *to)
{
	return ready && block < blocks && (!row || emmc_flush()) && block_in(17, block, to);
}

uint8_t *emmc_frame(void)
{
	return frame + 2;
}

bool emmc_write(uint32_t block)
{
	uint16_t c = crc16(frame + 2, EMMC_BLOCK);
	uint8_t r[SHORT_R / 8];

	frame[2 + EMMC_BLOCK] = (uint8_t)(c >> 8);
	frame[3 + EMMC_BLOCK] = (uint8_t)c;
	if (!ready || block >= blocks) {
		return false;
	}
	if (row && block != next && !emmc_flush()) {
		return false;
	}
	if (!row && order(25, block, r, SHORT_R) && !(number(r, 8) & NOT_NOW)) {
		row = true;
	}
	next = block + 1;
	if (row) {
		if (give(DMA)) {
			return true;
		}
		(void)emmc_flush();		/* this block did not arrive: again, alone */
	}
	for (enum how h = DMA; h <= SLOW; h++) {
		if (!order(24, block, r, SHORT_R) || (number(r, 8) & NOT_NOW)) {
			return false;
		}
		if (give(h)) {
			return true;
		}
	}
	return false;
}

void emmc_stop(void)
{
	if (row) {
		(void)emmc_flush();
	}
	ready = fast = row = false;
	NRF_SPIM3->ENABLE = 0;
	NRF_SPIM3->PSEL.SCK = UINT32_MAX;
	NRF_SPIM3->PSEL.MOSI = UINT32_MAX;
	NRF_SPIM3->PSEL.MISO = UINT32_MAX;
	*(volatile uint32_t *)0x4002f004 = 1;	/* anomaly 195 of the nRF52840: else SPIM3 still needs power */
	nrf_gpio_pin_clear(PIN_RESET);
	nrf_gpio_cfg_output(PIN_RESET);
	nrf_gpio_cfg_default(PIN_CLK);
	nrf_gpio_cfg_default(PIN_CMD);
	nrf_gpio_cfg_default(PIN_DAT);
	nrf_gpio_pin_clear(PIN_POWER);
	nrf_gpio_cfg_output(PIN_POWER);
}
