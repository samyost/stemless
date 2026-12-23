/* The synth core for a host in C. The sound thread calls these; only core_work, core_off and core_slot_read may come from another thread. */
#ifndef STEMLESS_CORE_H
#define STEMLESS_CORE_H
#include <stdint.h>
#define CORE_BLOCK 32                        /* core_render takes a multiple of this */
#define CORE_BASE  65                        /* one song without loops: 48 channel settings, 7 for the full song, 2 spare, 4 loop numbers, 4 tapped rhythms */
#define CORE_MOVES 198                       /* its loops: 16 lengths, 4 counts, 178 changes */
#define CORE_SONG  (CORE_BASE + CORE_MOVES)
#define CORE_TAPE  2040                      /* a long song has up to so many numbers: a row of parts, see core.c */
#define CORE_MASTER 5                        /* the volume in core_globals */
void     core_init(float rate);
int      core_boot(void);                    /* read the permanent memory, once, after core_init */
void     core_off(void);                     /* write the present settings, before the power goes off */
void     core_work(void);                    /* the slow side: write songs, wipe a page */
void     core_render(int32_t *out, int n);   /* left and right in turn, 2^31 = full scale */
void     core_button(int id, int down);
void     core_fader(int f, float p);
void     core_anchor(int f, float p);
void     core_levels(void);
void     core_catch(int on);
void     core_chance(uint32_t v);
void     core_late(float s);
void     core_ease(int n);                    /* 0..3: play fewer notes, because the processor is late */
int      core_down(void);
int32_t *core_state(void);                   /* 24 numbers */
int32_t *core_more(void);                    /* 24 numbers */
int32_t *core_params(void);                  /* 48 */
int32_t *core_globals(void);                 /* 7 */
int8_t  *core_hist(void);                    /* 256 */
int16_t *core_io(void);                      /* CORE_SONG numbers, for core_song_in and core_live */
int16_t *core_moves(void);                   /* CORE_MOVES numbers: the loops that play now */
void     core_song_in(int n);                /* core_io becomes song n, and it is saved */
void     core_live(void);                    /* core_io plays now; undo takes it back */
void     core_easy(int on, int parts);       /* the easy mode; parts: -1 = as before */
int      core_slot_read(int n, int16_t *out);/* song n, CORE_SONG numbers; 0 = empty */
uint16_t *core_tape_new(int n);              /* the long song of place n, to write there. Then core_tape_slot, and then core_song_in */
int      core_tape_slot(int n);              /* returns its length; 0 = this place has no long song */
uint16_t *core_tape(int n);                  /* 0 to 3 to read; -1: a free place for the present song. Write there after core_live, and then core_tape_in */
int      core_tape_in(void);                 /* the present song is a long one now */
int      core_tape_size(int n);              /* its length, 0 = none */
int      core_tape_id(int n);                /* another number after each change */
/* The host gives these three. Eight pages of 4096 bytes, one after the other, empty = 0xFFFFFFFF */
const uint32_t *chip_map(void);
void     chip_write(int word, uint32_t value);
void     chip_wipe(int page);
#endif
