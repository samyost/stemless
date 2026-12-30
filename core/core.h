/* The synth core for a host in C. The sound thread calls these. Only core_work, core_off, core_changed and the core_place functions with a buffer come from the slow side, always from one thread at a time. */
#ifndef STEMLESS_CORE_H
#define STEMLESS_CORE_H
#include <stdint.h>
#define CORE_BLOCK 32                        /* core_render takes a multiple of this */
#define CORE_BASE  65                        /* one song without loops: 48 channel settings, 7 for the full song, 2 spare, 4 loop numbers, 4 tapped rhythms */
#define CORE_MOVES 264                       /* its loops: 16 lengths, 4 counts, 244 changes */
#define CORE_OBJ   4080                      /* a song as a row of numbers has up to so many, see obj_make() in core.c */
#define CORE_PLACES 16                       /* the places for songs */
#define CORE_INFO  46                        /* what the page must know about a place, see core_place_info() */
#define CORE_MASTER 5                        /* the volume in core_globals */
void     core_init(float rate);
int      core_boot(void);                    /* read the permanent memory, once, after core_init */
void     core_give(void);                    /* the sample songs of a new SP-1, once, after core_boot */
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
int32_t *core_more(void);                    /* 30 numbers */
int32_t *core_params(void);                  /* 48 */
int32_t *core_globals(void);                 /* 7 */
int8_t  *core_hist(void);                    /* 256 */
int16_t *core_moves(void);                   /* CORE_MOVES numbers: the loops that play now */
void     core_version(int c, int what);      /* the versions of a sound. what: 0 to 3 = this one, 4 and 5 = the next one and the one before, 6 = one more, 7 = the present one goes away, 8 = the recording, 9 = the synth again */
void     core_easy(int on, int parts);       /* the band mode; parts: -1 = as before */
void     core_kind(int k);                   /* the mode: 0 = simple, 1 = full, 2 = band */
void     core_option(int which, int v);      /* 1 = the loudest volume, 2 = when it turns off, see core.c */
void     core_volume(int v);                 /* 0 to 16, but not above the loudest volume */
int      core_off_after(void);               /* with music and without a touch: 0 = 1 hour, 1 = 30 minutes, 2 = never */
void     core_midi(int status, int a, int b);   /* one MIDI message, 255 = no key is down any more */
int      core_locked(void);                  /* 1 = the buttons and the faders do nothing: Function and Play together for a second */
void     core_wish(int n, int kind, int loud, int off);   /* the choice from the firmware file, after core_boot */
void     core_still(int mask);               /* one bit for each channel that is silent from the next bar on; 0 = all play again */
int      core_obj_now(const uint16_t *o, int n, int mark); /* this song plays now; mark: undo takes it back. 0 = it is not a song */
int      core_obj_get(int n, uint16_t *o);    /* n = -1: the present song as a row of numbers. Returns its length */
void     core_place_new(int k);              /* the slow side has put a new song at this place */
void     core_clear(int k);                  /* empty a place */
/* The slow side */
int      core_place_put(int k, const uint16_t *o, int n); /* write a song to a place. 0 = it is not a song, or the memory does not work */
int      core_place_get(int k, uint16_t *o); /* returns its length, 0 = empty */
int      core_place_info(int k, uint8_t *b, int16_t *set); /* CORE_INFO bytes and CORE_BASE numbers; 0 = empty */
uint32_t core_place_real(int k);             /* the file with its recordings, 0 = none */
/* the recordings of single sounds, for the thread that reads them from the large memory chip: see "real sounds" in core.c */
uint32_t core_real_id(void);                 /* the file that the present song needs, 0 = none */
uint32_t core_real_here(void);               /* the file that is open */
void    *core_real_room(void);               /* the first three blocks go here. 0 = wait */
int      core_real_open(void);               /* and then this. 0 = it is not the right file */
void     core_real_none(uint32_t id);        /* this file is not there, or it cannot be read */
uint32_t core_real_bad(void);                /* this file is broken, 0 = all is good */
int      core_real_blocks(void);             /* the blocks of one piece */
int      core_real_need(void);               /* the first block of the piece that is needed next, below 0 = none */
void    *core_real_slot(int block);          /* it goes here, and then: */
void     core_real_done(int block);
uint32_t core_changed(void);                 /* one bit for each place with a change since the last call; bit 16: the present song, at power-off */
/* The host gives these three. 56 pages of 4096 bytes, one after the other, empty = 0xFFFFFFFF */
const uint32_t *chip_map(void);
void     chip_write(int word, uint32_t value);
void     chip_wipe(int page);
#endif
