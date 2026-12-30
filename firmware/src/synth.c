/*
 * SPDX-License-Identifier: MIT
 *
 * The I2S set-up and the restart after an error follow SP-Mix (Copyright (c)
 * 2026 chillingartist, MIT): the nRF is a clock slave, 24-bit samples.
 */

#include <errno.h>
#include <string.h>

#include <zephyr/drivers/i2s.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <cmsis_core.h>

#include "core.h"
#include "safety.h"
#include "synth.h"

#define FRAMES		64			/* 1.33 ms */
#define IN_FLIGHT	4			/* blocks that wait: the thread may be 4 ms late */
#define BLOCK_BYTES	(FRAMES * 2 * sizeof(int32_t))
#define WAIT_MS		20
#define BUDGET		(64000000u / 48000u * FRAMES)	/* processor cycles for one block */
/* From a push to the sound: the button reader, the blocks that wait, the sound chip */
#define LATE_S		0.013f

BUILD_ASSERT(FRAMES % CORE_BLOCK == 0);
BUILD_ASSERT(SONG_BASE == CORE_BASE && MOVES_WORDS == CORE_MOVES && OBJ_WORDS == CORE_OBJ &&
	     INFO_BYTES == CORE_INFO);
BUILD_ASSERT(IN_FLIGHT <= CONFIG_I2S_NRFX_TX_BLOCK_COUNT);

static const struct device *const i2s = DEVICE_DT_GET(DT_NODELABEL(i2s0));
K_MEM_SLAB_DEFINE_STATIC(tx_slab, BLOCK_BYTES, IN_FLIGHT + 1, 4);
K_THREAD_STACK_DEFINE(audio_stack, 3072);
static struct k_thread audio_thread_data;
static bool running;

struct msg {
	uint8_t type, id;
	int16_t value;
};
K_MSGQ_DEFINE(inbox, sizeof(struct msg), 64, 4);

/* Written by the sound thread, which no other thread can interrupt */
static struct synth_view view;
static volatile uint32_t view_seq;
static struct synth_snap *volatile snap_to;
static K_SEM_DEFINE(snap_done, 0, 1);
static uint16_t obj[OBJ_WORDS];			/* a song on its way from the page or to it */
static atomic_t obj_busy, obj_len = ATOMIC_INIT(-1), obj_result = ATOMIC_INIT(-1);	/* 1 = the last song from the page plays now, 0 = it was not a song */

static struct synth_stats stats;
static uint32_t cycles_avg, cycles_max;
static atomic_t stop_req, hushed, quiet;
static int32_t gain;				/* 0..32768: fade in at the start, fade out at the end */
static uint32_t fails;
static int32_t scrap[2 * FRAMES];		/* for sound that nobody hears */

static void take(const struct msg *m)
{
	float v = (float)m->value * (1.0f / 1023.0f);

	switch (m->type) {
	case M_BUTTON:
		core_button(m->id, m->value);
		break;
	case M_FADER:
		core_fader(m->id, v);
		break;
	case M_ANCHOR:
		core_anchor(m->id, v);
		break;
	case M_VOLUME:
		core_volume(m->value);
		break;
	case M_RULE:
		core_catch(m->value != 0);
		break;
	case M_OBJ:
		atomic_set(&obj_result, core_obj_now(obj, m->value, 1));	/* 0.3 ms */
		atomic_set(&obj_busy, 0);
		break;
	case M_GET:
		atomic_set(&obj_len, core_obj_get(-1, obj));
		break;
	case M_PLACE:
		core_place_new(m->id);
		break;
	case M_CLEAR:
		core_clear(m->id);
		break;
	case M_VERSION:
		core_version(m->id, m->value);
		break;
	case M_STILL:
		core_still(m->value);
		break;
	case M_MIDI:
		core_midi(m->id, m->value & 127, m->value >> 7);
		break;
	case M_EASY:
		core_easy(m->value != 0, -1);
		break;
	case M_KIND:
		core_kind(m->value);
		break;
	case M_OPTION:
		core_option(m->id, m->value);
		break;
	default:
		break;
	}
}

static void publish(void)
{
	const int32_t *st = core_state();
	struct synth_snap *s = snap_to;

	view_seq++;
	for (int i = 0; i < 8; i++) {
		view.led[i] = (uint8_t)st[16 + i];
	}
	view.playing = (uint8_t)st[0];
	view.volume = (uint8_t)core_globals()[CORE_MASTER];
	view.off_after = (uint8_t)core_off_after();
	view.locked = (uint8_t)core_locked();

	if (s) {
		const int32_t *p = core_params(), *g = core_globals();

		snap_to = NULL;
		memcpy(s->state, st, sizeof(s->state));
		memcpy(s->more, core_more(), sizeof(s->more));
		for (int i = 0; i < 48; i++) {
			s->p[i] = (int16_t)p[i];
		}
		for (int i = 0; i < 7; i++) {
			s->g[i] = (int16_t)g[i];
		}
		memcpy(s->notes, core_hist(), sizeof(s->notes));
		memcpy(s->moves, core_moves(), sizeof(s->moves));
		s->down = (uint16_t)core_down();
		k_sem_give(&snap_done);
	}
}

/* 2^31 = full scale becomes 24 bits, right-aligned, with the fade */
static void finish(int32_t *out)
{
	int32_t want = atomic_get(&stop_req) || atomic_get(&hushed) || atomic_get(&quiet) ? 0 : 32768;

	if (gain == want && gain) {
		for (int i = 0; i < 2 * FRAMES; i++) {
			out[i] >>= 8;
		}
		return;
	}

	int32_t step = want > gain ? 8 : want < gain ? -32 : 0;	/* 85 ms up, 21 ms down */

	for (int i = 0; i < FRAMES; i++) {
		out[2 * i] = (int32_t)(((int64_t)out[2 * i] * gain) >> 23);
		out[2 * i + 1] = (int32_t)(((int64_t)out[2 * i + 1] * gain) >> 23);
		gain = CLAMP(gain + step, 0, 32768);
	}
}

/* When the processor cannot keep up, the sound must not stop: old notes end
 * sooner, and then chords have fewer notes, until there is time again.
 */
static void ease(uint32_t cycles)
{
	static uint32_t sum, n, calm;
	uint32_t load;

	sum += cycles;
	if (++n < 48) {				/* 64 ms */
		return;
	}
	load = sum / n / (BUDGET / 100u);
	sum = n = 0;
	if (load > 92) {
		calm = 0;
		if (stats.ease < 3) {
			core_ease(++stats.ease);
		}
	} else if (stats.ease && load < 70) {
		if (++calm > 60) {		/* 4 s */
			calm = 0;
			core_ease(--stats.ease);
		}
	} else {
		calm = 0;
	}
}

static int i2s_begin(void)
{
	const struct i2s_config cfg = {
		.word_size = 24,
		.channels = 2,
		.format = I2S_FMT_DATA_FORMAT_I2S,
		.options = I2S_OPT_FRAME_CLK_SLAVE | I2S_OPT_BIT_CLK_SLAVE,
		.frame_clk_freq = 48000,
		.mem_slab = &tx_slab,
		.block_size = BLOCK_BYTES,
		.timeout = WAIT_MS,
	};
	int primed = 0;
	int err = i2s_configure(i2s, I2S_DIR_TX, &cfg);

	if (err) {
		return err;
	}
	for (int i = 0; i < IN_FLIGHT; i++) {
		void *blk;

		if (k_mem_slab_alloc(&tx_slab, &blk, K_MSEC(5)) != 0) {
			break;
		}
		memset(blk, 0, BLOCK_BYTES);
		if (i2s_write(i2s, blk, BLOCK_BYTES) != 0) {
			k_mem_slab_free(&tx_slab, blk);
			break;
		}
		primed++;
	}
	return primed ? i2s_trigger(i2s, I2S_DIR_TX, I2S_TRIGGER_START) : -ENOMEM;
}

static void i2s_again(void)
{
	int err;

	(void)i2s_trigger(i2s, I2S_DIR_TX, I2S_TRIGGER_DROP);
	err = i2s_begin();
	if (err) {
		stats.start_errors++;
		stats.last_error = err;
		/* A sound chip that does not work must not take the time of the
		 * other threads: wait longer each time
		 */
		fails = MIN(fails + 1u, 5u);
		k_msleep(2u << fails);
	} else {
		fails = 0;
		/* The other threads must get some time too, even when the
		 * processor is late all the time
		 */
		k_msleep(1);
	}
}

static void audio_thread(void *a, void *b, void *c)
{
	int err = i2s_begin();

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);

	if (err) {
		stats.start_errors++;
		stats.last_error = err;
	}

	for (;;) {
		void *blk;
		struct msg m;
		uint32_t t0, d;
		bool late;

		safety_heartbeat(SAFETY_HB_AUDIO);

		late = k_mem_slab_alloc(&tx_slab, &blk, K_MSEC(WAIT_MS)) != 0;
		if (late) {
			/* No clock: without sound, the buttons and lights must
			 * still work
			 */
			stats.stalls++;
			blk = scrap;
		}

		t0 = DWT->CYCCNT;
		for (int i = 0; i < 32 && k_msgq_get(&inbox, &m, K_NO_WAIT) == 0; i++) {
			take(&m);
		}
		if (gain == 0 && (atomic_get(&stop_req) || atomic_get(&hushed) || atomic_get(&quiet))) {
			/* Silent: also when a block plays at the wrong time */
			core_render(scrap, FRAMES);
			memset(blk, 0, BLOCK_BYTES);
		} else {
			core_render(blk, FRAMES);
			finish(blk);
		}
		publish();
		d = DWT->CYCCNT - t0;

		stats.blocks++;
		cycles_avg += ((int32_t)(d - cycles_avg)) / 64;
		cycles_max = MAX(cycles_max, d);
		ease(d);

		if (late) {
			i2s_again();
			continue;
		}
		err = i2s_write(i2s, blk, BLOCK_BYTES);
		if (err) {
			k_mem_slab_free(&tx_slab, blk);
			stats.gaps++;
			stats.last_error = err;
			i2s_again();
		}
	}
}

/*
 * What the person has chosen for this SP-1. The page finds these bytes in the file by their name,
 * and writes the choice into them before it loads the SP-1: see wished() in web/usb.js.
 * Its number is another one for each file, and the memory keeps it, so the choice counts only
 * once. 0 = nobody has chosen anything.
 */
static const volatile uint8_t wish[16] __aligned(4) = {
	'S', 'L', '-', 'W', 'I', 'S', 'H', '1',
	0, 0,		/* the number, 1 to 511 */
	0, 0, 0,	/* core_wish(): the mode, the loudest volume, when it turns off */
};

void synth_init(const uint16_t pos[4], uint32_t chance)
{
	/* The cycle counter measures the load. Other code uses it too: never reset it */
	CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
	DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;

	core_init(48000.0f);
	safety_wdt_feed();
	(void)core_boot();
	safety_wdt_feed();
	core_give();			/* 0.3 s, but only the first time */
	safety_wdt_feed();
	core_wish(wish[8] | wish[9] << 8, wish[10], wish[11], wish[12]);
	core_chance(chance);
	core_late(LATE_S);
	for (int i = 0; i < 4; i++) {
		core_anchor(i, (float)pos[i] * (1.0f / 1023.0f));
	}
	core_levels();
}

bool synth_rule(void)
{
	return core_state()[5] != 0;
}

int synth_volume(void)
{
	return core_globals()[CORE_MASTER];
}

int synth_start(int volume)
{
	if (!device_is_ready(i2s)) {
		return -ENODEV;
	}
	if (volume >= 0) {
		core_volume(volume);
	}
	k_thread_create(&audio_thread_data, audio_stack, K_THREAD_STACK_SIZEOF(audio_stack),
			audio_thread, NULL, NULL, NULL, K_PRIO_COOP(7), 0, K_NO_WAIT);
	k_thread_name_set(&audio_thread_data, "audio");
	running = true;
	return 0;
}

bool synth_running(void)
{
	return running;
}

bool synth_post(enum synth_msg type, int id, int value)
{
	struct msg m = { .type = (uint8_t)type, .id = (uint8_t)id, .value = (int16_t)value };
	bool must = type == M_BUTTON || type == M_OBJ || type == M_GET || type == M_PLACE || type == M_CLEAR || type == M_VERSION ||
		    type == M_STILL || type == M_MIDI;

	/* A button or a song must never get lost; 64 places are 40 ms of moving all faders */
	return k_msgq_put(&inbox, &m, must ? K_MSEC(20) : K_NO_WAIT) == 0;
}

void synth_view(struct synth_view *out)
{
	uint32_t s;

	do {
		s = view_seq;
		*out = view;
	} while (s != view_seq);
}

bool synth_snap(struct synth_snap *out, int ms)
{
	if (!running) {
		return false;
	}
	k_sem_reset(&snap_done);
	snap_to = out;
	if (k_sem_take(&snap_done, K_MSEC(ms)) == 0) {
		return true;
	}
	snap_to = NULL;
	return false;
}

bool synth_obj_take(void)
{
	return atomic_cas(&obj_busy, 0, 1);
}

uint16_t *synth_obj_buffer(void)
{
	return obj;
}

void synth_obj_release(void)
{
	atomic_set(&obj_busy, 0);
}

int synth_obj_result(void)
{
	return (int)atomic_set(&obj_result, -1);
}

int synth_obj_length(void)
{
	return (int)atomic_set(&obj_len, -1);
}

void synth_stats(struct synth_stats *out, bool reset)
{
	*out = stats;
	out->load = cycles_avg / (BUDGET / 100u);
	out->peak = cycles_max / (BUDGET / 100u);
	if (reset) {
		cycles_max = 0;
	}
}

void synth_quiet(bool on)
{
	atomic_set(&quiet, on);
}

void synth_hush(bool on)
{
	atomic_set(&hushed, on);
	if (on && running) {
		k_msleep(35);		/* the fade, and the blocks that wait */
	}
}

void synth_stop(void)
{
	if (!running) {
		return;
	}
	safety_expect(SAFETY_HB_AUDIO, false);
	atomic_set(&stop_req, 1);
	k_msleep(40);
	k_thread_abort(&audio_thread_data);
	running = false;
	(void)i2s_trigger(i2s, I2S_DIR_TX, I2S_TRIGGER_DROP);
}
