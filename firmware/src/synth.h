/*
 * SPDX-License-Identifier: MIT
 *
 * The synth core and the thread that plays it. Only this thread touches the
 * settings of the core: all others send it messages.
 */

#ifndef SL_SYNTH_H_
#define SL_SYNTH_H_

#include <stdbool.h>
#include <stdint.h>

enum synth_msg {
	M_BUTTON,	/* id, value 0 or 1 */
	M_FADER,	/* id, value 0..1023 */
	M_ANCHOR,	/* id, value 0..1023: the reading changed, the fader did not */
	M_VOLUME,	/* value 0..16 */
	M_RULE,		/* value: 0 = jump, 1 = catch */
	M_OBJ,		/* value: the length of the song in synth_obj_buffer(). It plays now */
	M_GET,		/* writes the present song there: see synth_obj_length() */
	M_PLACE,	/* id: this place has a new song in the memory */
	M_CLEAR,	/* id: this place gets empty */
	M_EASY,		/* value: the band mode, 0 = off, 1 = on */
	M_KIND,		/* value: 0 = simple, 1 = full, 2 = band */
	M_OPTION,	/* id: which one, value: see core_option() in core.c */
	M_VERSION,	/* id: the channel, value: see core_version() */
	M_STILL,	/* value: one bit for each channel that is silent from the next bar on, while the page records */
	M_MIDI,		/* id: the first byte of the message, value: the second one and 128 * the third one, see core_midi() */
};

struct synth_view {		/* for the lights and the control loop */
	uint8_t led[8];
	uint8_t playing;
	uint8_t volume;
	uint8_t off_after;	/* 0 = 1 hour, 1 = 30 minutes, 2 = never */
	uint8_t locked;		/* the buttons and the faders do nothing, see lock_hold() in core.c */
};

#define SONG_BASE	65	/* one song without its loops, in numbers of 16 bits: see obj_make() in core.c */
#define MOVES_WORDS	264	/* its loops */
#define OBJ_WORDS	4080	/* a full song as a row of numbers */
#define INFO_BYTES	46	/* see core_place_info() in core.c */

struct synth_snap {		/* everything, for the live view */
	int32_t state[24];
	int32_t more[30];
	int16_t p[48], g[7];
	int8_t notes[256];
	int16_t moves[MOVES_WORDS];
	uint16_t down;		/* the buttons that are down */
};

struct synth_stats {
	uint32_t blocks;
	uint32_t gaps;		/* the sound stopped for a moment: a block came too late */
	uint32_t stalls;	/* no clock from the sound chip */
	uint32_t start_errors;
	int last_error;
	uint32_t load, peak;	/* % of the time for one block; peak since the last reset */
	int ease;		/* above 0: fewer notes, because the processor is late */
};

/* Makes the tables, reads the songs. @pos: where the faders are, 0..1023 */
void synth_init(const uint16_t pos[4], uint32_t chance);
/* @volume: 0..16, or below 0 = the saved one. Then the sound thread starts. */
int synth_start(int volume);
int synth_volume(void);		/* the saved one, before synth_start() */
bool synth_rule(void);		/* the saved fader rule, before synth_start(). true = the level waits for the fader */
bool synth_running(void);

/* False = the sound thread has no time to take it. Buttons and songs wait up to 20 ms. */
bool synth_post(enum synth_msg type, int id, int value);
void synth_view(struct synth_view *out);
/* Waits for the sound thread, @ms at most. False = no answer. */
bool synth_snap(struct synth_snap *out, int ms);

/* One song on its way: take the buffer, fill it, and post M_OBJ or call store_put(). They release it. */
bool synth_obj_take(void);		/* false = it is in use */
uint16_t *synth_obj_buffer(void);
void synth_obj_release(void);
int synth_obj_result(void);		/* after M_OBJ: 1 = it plays, 0 = it is not a song, below 0 = nothing new */
int synth_obj_length(void);		/* after M_GET: the length of the present song, below 0 = not yet */

void synth_stats(struct synth_stats *out, bool reset);

/* On: a fast fade to silence, and it returns when it is silent. Off: the sound comes back. */
void synth_hush(bool on);
/* On: the music goes on, but without sound, while the page records with its microphone. For one sound only: M_STILL */
void synth_quiet(bool on);
/* Fade out and stop the thread. */
void synth_stop(void);

#endif /* SL_SYNTH_H_ */
