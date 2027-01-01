/*
 * SPDX-License-Identifier: MIT
 */

#include <stdio.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>

#include "core.h"
#include "emmc.h"
#include "link.h"
#include "real.h"
#include "store.h"
#include "synth.h"

#define PLACE_BLOCKS	65536u			/* 32 MB: 7 minutes with all four parts of a song */
#define GAP		2048u
#define PART		(GAP + REAL_PLACES * PLACE_BLOCKS)
#define SIGN		0x4c52534cu
#define OLD_PART	(GAP + REAL_PLACES * 32768u)	/* the part of version 0.16. It is inside of ours */
#define MAGIC		0x31525353u		/* of a file, see core.c */
#define HEAD		3u			/* the blocks before the pieces of a file */
#define W_AGE		13			/* this number of the first block is ours: a higher one = a newer file */
#define REST_MS		3000			/* nothing to do for so long: the chip needs no power */
#define AGAIN_MS	2000			/* after a fault */
#define LOOKS		3			/* so many times, if the chip gives no clear answer at the start */
#define LOOK_MS		1500			/* between them */

BUILD_ASSERT(REAL_PLACES >= 16 + 2);		/* a place for each song, the present one, and the next file */

K_THREAD_STACK_DEFINE(real_stack, 1280);
static struct k_thread real_thread_data;
static K_SEM_DEFINE(work, 0, 1);
static K_MUTEX_DEFINE(chip);			/* held while the thread uses the chip */
static atomic_t ends;

static uint32_t base;				/* the first block of our part */
static uint32_t ids[REAL_PLACES], ages[REAL_PLACES];
static uint8_t state = REAL_LOOKS;
static volatile uint32_t changes;
static uint32_t missing, faults;	/* missing: the synth knows that this file is not here */

static struct {					/* a file from the page */
	atomic_t load;				/* enum real_load */
	atomic_t asked, begun;			/* so many files began; the thread knows so many of them */
	atomic_t ends, yes;			/* the page stops; the person says yes */
	atomic_t full;				/* block next waits in emmc_frame() */
	uint32_t id, blocks, next, hash;
	uint32_t new_id, new_blocks;
	int place;
} up;

static void changed(void)
{
	changes++;
}

static uint32_t place_at(int k)
{
	return base + GAP + (uint32_t)k * PLACE_BLOCKS;
}

static uint32_t word(int i)
{
	uint32_t v;

	memcpy(&v, emmc_frame() + 4 * i, 4);
	return v;
}

static void put_word(int i, uint32_t v)
{
	memcpy(emmc_frame() + 4 * i, &v, 4);
}

/* ---------- the chip ---------- */

/* What is in our part of the chip? After the start of the SP-1.
 * False: the chip gave no clear answer. A block that cannot be read now says nothing about
 * what is in it: a file must not lose its place, and our part must not look like the data
 * of another program, only because of one bad moment. So the thread looks again later.
 */
static bool look(void)
{
	uint8_t *f = emmc_frame();
	uint32_t end = PART;
	bool empty = true;

	if (!emmc_start()) {
		return false;
	}
	if (emmc_blocks() < 2 * PART) {		/* too small for us: another look does not change that */
		emmc_stop();
		state = REAL_DEAD;
		changed();
		return true;
	}
	base = emmc_blocks() - PART;
	if (!emmc_read(base, f)) {
		return false;
	}
	if (word(0) == SIGN) {
		for (int k = 0; k < REAL_PLACES; k++) {
			if (!emmc_read(place_at(k), f)) {
				memset(ids, 0, sizeof(ids));
				return false;
			}
			if (word(0) == MAGIC) {
				ids[k] = word(1);
				ages[k] = word(W_AGE);
			}
		}
		state = REAL_READY;
		changed();
		return true;
	}
	if (!emmc_read(emmc_blocks() - OLD_PART, f)) {
		return false;
	}
	if (word(0) == SIGN) {
		end = PART - OLD_PART;		/* the rest is ours already. Its files come again from the page */
	}
	/* Zeros, or ones: nobody has written there. One look for each 2.5 MB */
	for (uint32_t b = 0; b < end && empty; b += PART / 256u) {
		if (!emmc_read(base + b, f)) {
			return false;
		}
		for (uint32_t i = 1; i < EMMC_BLOCK && empty; i++) {
			empty = f[i] == f[0] && (f[0] == 0 || f[0] == 0xff);
		}
	}
	state = empty ? REAL_FREE : REAL_OTHER;
	changed();
	return true;
}

static int looks;
static int64_t look_at;

static void look_now(void)
{
	if (look()) {
		return;
	}
	emmc_stop();
	if (++looks >= LOOKS) {
		state = REAL_DEAD;		/* the chip does not answer, or not well enough */
		changed();
	} else {
		look_at = k_uptime_get() + LOOK_MS;
	}
}

static bool power(void)
{
	return emmc_ready() || emmc_start();
}

static bool wipe_head(int k)			/* the file of this place is gone */
{
	memset(emmc_frame(), 0, EMMC_BLOCK);
	return emmc_write(place_at(k)) && emmc_flush();
}

static bool take_part(void)			/* from now on, this part of the chip is ours */
{
	for (int k = 0; k < REAL_PLACES; k++) {
		ids[k] = 0;
		if (!wipe_head(k)) {
			return false;
		}
	}
	memset(emmc_frame(), 0, EMMC_BLOCK);
	put_word(0, SIGN);
	if (!emmc_write(base) || !emmc_flush()) {
		return false;
	}
	state = REAL_READY;
	changed();
	return true;
}

/* ---------- a file from the page ---------- */

/* An empty place, or the oldest file that no song needs. -1 = there is none */
static int free_place(void)
{
	uint32_t need[17];
	int best = -1;

	for (int k = 0; k < 16; k++) {
		if (!store_real(k, &need[k])) {
			return -1;
		}
	}
	need[16] = core_real_id();
	for (int k = 0; k < REAL_PLACES; k++) {
		bool used = false;

		if (!ids[k]) {
			return k;
		}
		for (int i = 0; i < 17; i++) {
			used |= need[i] == ids[k];
		}
		if (!used && (best < 0 || ages[k] < ages[best])) {
			best = k;
		}
	}
	return best;
}

static void load_over(enum real_load how)
{
	if (how != REAL_GOOD) {
		faults++;
	}
	atomic_set(&up.load, how);
	atomic_set(&up.full, 0);
	changed();
	link_wake();
}

static void load_new(void)
{
	atomic_set(&up.load, REAL_NOTHING);	/* first: the page must not see the new number with the end of the last file */
	up.id = up.new_id;
	up.blocks = up.new_blocks;
	up.next = 1;
	up.hash = 0x811c9dc5u;
	atomic_set(&up.full, 0);
	for (int k = 0; k < REAL_PLACES; k++) {
		if (ids[k] == up.id) {		/* it is here already */
			load_over(REAL_GOOD);
			return;
		}
	}
	if (state == REAL_LOOKS || state == REAL_OTHER || state == REAL_DEAD || !up.id || up.blocks <= HEAD || up.blocks > PLACE_BLOCKS || !power() ||
	    (state == REAL_FREE && !take_part())) {
		load_over(REAL_FAILED);
		return;
	}
	up.place = free_place();
	if (up.place < 0) {
		load_over(REAL_FULL);
		return;
	}
	if (ids[up.place]) {
		if (core_real_here() == ids[up.place]) {
			core_real_none(ids[up.place]);
		}
		ids[up.place] = 0;
		if (!wipe_head(up.place)) {
			load_over(REAL_FAILED);
			return;
		}
	}
	atomic_set(&up.load, REAL_COMES);
	changed();
}

/* The number of a file is made from all that is in it, in the order in which the page sends it */
static void count_in(const uint8_t *d, uint32_t n)
{
	uint32_t h = up.hash;

	while (n--) {
		h = (h ^ *d++) * 0x01000193u;
	}
	up.hash = h;
}

static void load_block(void)
{
	const uint8_t *f = emmc_frame();
	bool last = up.next == 0;

	if (last) {
		uint32_t pieces = word(2), age = 0;
		int tracks = POPCOUNT(word(5) >> 16 & 15u);

		count_in(f + 8, 36);
		count_in(f + 48, EMMC_BLOCK - 48);
		if (word(0) != MAGIC || word(1) != up.id || (up.hash ? up.hash : 1) != up.id || HEAD + pieces * tracks != up.blocks) {
			load_over(REAL_FAILED);
			return;
		}
		for (int k = 0; k < REAL_PLACES; k++) {
			age = MAX(age, ids[k] ? ages[k] : 0);
		}
		ages[up.place] = age + 1;
		put_word(W_AGE, age + 1);
		if (!emmc_flush() || !emmc_write(place_at(up.place)) || !emmc_flush()) {
			load_over(REAL_FAILED);
			return;
		}
		ids[up.place] = up.id;
		missing = 0;
		load_over(REAL_GOOD);
		return;
	}
	count_in(f, EMMC_BLOCK);
	if (!emmc_write(place_at(up.place) + up.next)) {
		load_over(REAL_FAILED);
		return;
	}
	up.next = up.next + 1 < up.blocks ? up.next + 1 : 0;
	atomic_set(&up.full, 0);
	link_wake();			/* the next block can come */
}

/* ---------- the synth plays ---------- */

static int find(uint32_t id)
{
	for (int k = 0; k < REAL_PLACES; k++) {
		if (id && ids[k] == id) {
			return k;
		}
	}
	return -1;
}

/* False = there is nothing to read now */
static bool play(void)
{
	static uint32_t wait_id;
	static int64_t wait_till;
	uint32_t id = core_real_id(), bad = core_real_bad();
	int k, b;

	if (bad && find(bad) >= 0) {		/* another program has written over it */
		ids[find(bad)] = 0;
		faults++;
		changed();
	}
	if (!id || (id == wait_id && k_uptime_get() < wait_till)) {
		return false;
	}
	k = find(id);
	if (k < 0) {
		if (missing != id) {
			missing = id;
			core_real_none(id);
		}
		return false;
	}
	missing = 0;
	if (core_real_here() != id) {
		uint8_t *room = core_real_room();
		bool ok = power();

		if (!room) {
			return false;		/* the last recording still gets silent */
		}
		for (uint32_t i = 0; i < HEAD && ok; i++) {
			ok = emmc_read(place_at(k) + i, room + i * EMMC_BLOCK);
		}
		if (!ok || !core_real_open()) {
			if (ok) {		/* it can be read, but it is not the file */
				ids[k] = 0;
				changed();
			}
			faults++;
			emmc_stop();
			core_real_none(id);
			wait_id = id;
			wait_till = k_uptime_get() + AGAIN_MS;
			return false;
		}
	}
	b = core_real_need();
	if (b < 0) {
		return false;
	}
	for (int i = 0; i < core_real_blocks(); i++) {
		uint8_t *to = core_real_slot(b);

		if (!power() || !emmc_read(place_at(k) + (uint32_t)(b + i), to + i * EMMC_BLOCK)) {
			faults++;
			emmc_stop();
			core_real_none(id);	/* its notes play, and we try again later */
			wait_id = id;
			wait_till = k_uptime_get() + AGAIN_MS;
			return false;
		}
	}
	core_real_done(b);
	return true;
}

static void real_thread(void *a, void *b, void *c)
{
	int64_t last;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);

	k_mutex_lock(&chip, K_FOREVER);
	look_now();
	k_mutex_unlock(&chip);
	last = k_uptime_get();
	for (;;) {
		bool busy = false;
		atomic_val_t asked;

		k_mutex_lock(&chip, K_FOREVER);
		if (atomic_get(&ends)) {
			k_mutex_unlock(&chip);
			return;
		}
		if (state == REAL_LOOKS && k_uptime_get() >= look_at) {
			look_now();
		}
		if (atomic_set(&up.yes, 0) && state == REAL_OTHER && (!power() || !take_part())) {
			faults++;
			changed();
		}
		if (atomic_set(&up.ends, 0) && atomic_get(&up.load) == REAL_COMES) {
			(void)emmc_flush();
			load_over(REAL_FAILED);
		}
		asked = atomic_get(&up.asked);
		if (asked != atomic_get(&up.begun)) {
			load_new();
			atomic_set(&up.begun, asked);
		}
		while (play()) {
			busy = true;
		}
		if (atomic_get(&up.load) == REAL_COMES) {
			busy = true;
			if (atomic_get(&up.full)) {
				load_block();
			}
		}
		if (busy || core_real_id()) {
			last = k_uptime_get();
		} else if (emmc_ready() && k_uptime_get() - last > REST_MS) {
			emmc_stop();
		}
		k_mutex_unlock(&chip);
		(void)k_sem_take(&work, K_MSEC(core_real_id() ? 5 : 20));
	}
}

/* ---------- for the others ---------- */

void real_start(void)
{
	k_thread_create(&real_thread_data, real_stack, K_THREAD_STACK_SIZEOF(real_stack),
			real_thread, NULL, NULL, NULL, K_PRIO_PREEMPT(9), 0, K_NO_WAIT);
	k_thread_name_set(&real_thread_data, "real");
}

void real_stop(void)
{
	atomic_set(&ends, 1);
	/* One block needs a millisecond, and half a second at the very most */
	if (k_mutex_lock(&chip, K_MSEC(1200)) == 0) {
		emmc_stop();
		k_mutex_unlock(&chip);
	} else {
		k_thread_abort(&real_thread_data);
		emmc_stop();
	}
}

void real_begin(uint32_t id, uint32_t blocks)
{
	up.new_id = id;
	up.new_blocks = blocks;
	atomic_inc(&up.asked);
	k_sem_give(&work);
}

BUILD_ASSERT(EMMC_BLOCK % 4 == 0);

bool real_block(uint32_t n, const uint8_t *data)
{
	if (atomic_get(&up.asked) != atomic_get(&up.begun) || atomic_get(&up.full)) {
		return false;
	}
	if (atomic_get(&up.load) != REAL_COMES) {
		return true;			/* nobody needs it */
	}
	if (n != up.next) {			/* one got lost */
		real_end();
		return true;
	}
	/* The C library copies byte by byte. Both places can be read as words */
	for (uint32_t i = 0, *to = (uint32_t *)emmc_frame(); i < EMMC_BLOCK / 4; i++) {
		to[i] = ((const uint32_t *)data)[i];
	}
	atomic_set(&up.full, 1);
	k_sem_give(&work);
	return true;
}

void real_end(void)
{
	atomic_set(&up.ends, 1);
	k_sem_give(&work);
}

void real_yes(void)
{
	atomic_set(&up.yes, 1);
	k_sem_give(&work);
}

/* So many blocks of the file will still come, if the page does not stop */
uint32_t real_left(void)
{
	const uint32_t next = up.next, all = up.blocks;

	return atomic_get(&up.load) == REAL_COMES && next && next < all ? all - next : 0;
}

bool real_loads(void)
{
	return atomic_get(&up.asked) != atomic_get(&up.begun) || atomic_get(&up.load) == REAL_COMES;
}

void real_view(struct real_view *v)
{
	v->changes = changes;		/* first: what changes from now on is for the next time */
	compiler_barrier();
	v->chip = state;
	v->load = (uint8_t)atomic_get(&up.load);
	v->id = up.id;
	v->next = up.next;
	memcpy(v->ids, ids, sizeof(ids));
}

int real_tell(char *s, int size)
{
	int n = 0;

	for (int k = 0; k < REAL_PLACES; k++) {
		n += ids[k] != 0;
	}
	return snprintf(s, (size_t)size, "memory chip %d, %u blocks, files %d, faults %u: tries %u, wrong %u, refused %u, late %u",
			state, (unsigned int)emmc_blocks(), n, (unsigned int)faults, (unsigned int)emmc_counts.tries,
			(unsigned int)emmc_counts.wrong, (unsigned int)emmc_counts.refused, (unsigned int)emmc_counts.late);
}
