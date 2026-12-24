/*
 * SPDX-License-Identifier: MIT
 */

#include <zephyr/drivers/flash.h>
#include <zephyr/kernel.h>
#include <zephyr/storage/flash_map.h>

#include "core.h"
#include "safety.h"
#include "store.h"
#include "synth.h"

#define PAGE	4096u
#define PAGES	56			/* 48 for the songs, and the eight of the versions before 0.11 */
#define BASE	FIXED_PARTITION_OFFSET(songs_partition)

/* Never near the program or the bootloader */
BUILD_ASSERT(BASE == 0xc7000 && FIXED_PARTITION_SIZE(songs_partition) == PAGES * PAGE);
BUILD_ASSERT(FIXED_PARTITION_OFFSET(slot0_partition) == 0x20000 &&
	     FIXED_PARTITION_OFFSET(slot0_partition) + FIXED_PARTITION_SIZE(slot0_partition) <= BASE);

static const struct device *const flash = DEVICE_DT_GET(DT_CHOSEN(zephyr_flash_controller));
static K_MUTEX_DEFINE(lock);
#define NOTHING	(-1)
static atomic_t put_place = ATOMIC_INIT(NOTHING), put_len;	/* a song from the page that waits for the slow thread */
static atomic_t answer = ATOMIC_INIT(NOTHING);			/* its place, and 256 if it is written */
K_THREAD_STACK_DEFINE(store_stack, 1536);
static struct k_thread store_thread_data;

/* The three functions that the synth core needs */
const uint32_t *chip_map(void)
{
	return (const uint32_t *)BASE;
}

void chip_write(int word, uint32_t value)
{
	if (word >= 0 && word < (int)(PAGES * PAGE / 4)) {
		(void)flash_write(flash, BASE + 4 * word, &value, 4);
	}
}

void chip_wipe(int page)
{
	if (page >= 0 && page < PAGES) {
		/* The processor stops for 3 ms again and again, which is longer
		 * than one sound block. So a short silence, not a noise. This is
		 * rare: the core wipes in advance, when nothing plays.
		 */
		synth_hush(true);
		(void)flash_erase(flash, BASE + PAGE * page, PAGE);
		k_msleep(5);		/* the sound driver counts its blocks again */
		synth_hush(false);
	}
}

static void store_thread(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);

	for (;;) {
		k_msleep(40);
		k_mutex_lock(&lock, K_FOREVER);
		core_work();
		if (atomic_get(&put_place) != NOTHING) {
			int k = (int)atomic_get(&put_place);
			bool ok = core_place_put(k, synth_obj_buffer(), (int)atomic_get(&put_len)) != 0;

			atomic_set(&put_place, NOTHING);
			synth_obj_release();	/* now the next one can come */
			if (ok) {
				(void)synth_post(M_PLACE, k, 0);
			}
			atomic_set(&answer, k | (ok ? 256 : 0));
		}
		k_mutex_unlock(&lock);
	}
}

void store_start(void)
{
	k_thread_create(&store_thread_data, store_stack, K_THREAD_STACK_SIZEOF(store_stack),
			store_thread, NULL, NULL, NULL, K_PRIO_PREEMPT(10), 0, K_NO_WAIT);
	k_thread_name_set(&store_thread_data, "store");
}

void store_put(int place, int n)
{
	atomic_set(&put_len, n);
	atomic_set(&put_place, place);
}

int store_answer(void)
{
	return (int)atomic_set(&answer, NOTHING);
}

/* These three do not wait: while the slow thread writes, the page gets its answer a little later */
int store_get(int place)
{
	int n;

	if (k_mutex_lock(&lock, K_NO_WAIT) != 0) {
		return -1;
	}
	n = core_place_get(place, synth_obj_buffer());
	k_mutex_unlock(&lock);
	return n;
}

int store_info(int place, uint8_t *info, int16_t *settings)
{
	int filled;

	if (k_mutex_lock(&lock, K_NO_WAIT) != 0) {
		return -1;
	}
	filled = core_place_info(place, info, settings);
	k_mutex_unlock(&lock);
	return filled;
}

uint32_t store_changed(void)
{
	uint32_t m;

	if (k_mutex_lock(&lock, K_NO_WAIT) != 0) {
		return 0;
	}
	m = core_changed();
	k_mutex_unlock(&lock);
	return m;
}

void store_last(void)
{
	/* The slow thread finishes its write first: 0.1 s at most */
	k_mutex_lock(&lock, K_FOREVER);
	safety_wdt_feed();
	core_work();
	safety_wdt_feed();
	core_off();
	safety_wdt_feed();
	k_mutex_unlock(&lock);
}
