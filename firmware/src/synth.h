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
	M_SONG,		/* id: the song from synth_song_buffer() goes to this place */
	M_LIVE,		/* the settings from synth_song_buffer() play now */
	M_EASY,		/* value: the easy mode, 0 = off, 1 = on */
};

struct synth_view {		/* for the lights and the control loop */
	uint8_t led[8];
	uint8_t playing;
	uint8_t volume;
};

#define SONG_BASE	65	/* one song without its loops, in numbers of 16 bits: see core_io() in core.c */
#define MOVES_WORDS	198	/* its loops */
#define SONG_WORDS	(SONG_BASE + MOVES_WORDS)
#define TAPE_WORDS	2040	/* a long song: a row of parts */

struct synth_snap {		/* everything, for the live view */
	int32_t state[24];
	int32_t more[24];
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
bool synth_running(void);

void synth_post(enum synth_msg type, int id, int value);
void synth_view(struct synth_view *out);
/* Waits for the sound thread, @ms at most. False = no answer. */
bool synth_snap(struct synth_snap *out, int ms);

int16_t *synth_song_buffer(void);	/* fill it, then post M_SONG or M_LIVE, then wait for synth_song_free() */
uint16_t *synth_tape_buffer(void);	/* before that, for a long song: fill this, zeros at the end. It is empty again after the post */
bool synth_song_free(void);
bool synth_song_read(int n, int16_t out[SONG_WORDS]);
/* Copies n numbers of a saved long song, from number @at. Returns its length, 0 = none; @id: another number after each change */
int synth_tape_read(int song, int at, int n, uint16_t *out, uint16_t *id);

void synth_stats(struct synth_stats *out, bool reset);

/* On: a fast fade to silence, and it returns when it is silent. Off: the sound comes back. */
void synth_hush(bool on);
/* Fade out and stop the thread. */
void synth_stop(void);

#endif /* SL_SYNTH_H_ */
