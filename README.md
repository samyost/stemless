# Stemless

A synth firmware for the Teenage Engineering SP-1. The SP-1 is a stem player, but Stemless needs no stems: the SP-1 makes all sound itself.

Each of the four channels has a root note, a chord type, a rhythm, a sound and an arpeggio. What you do with the faders can become a loop, so a song can have chord changes and melodies. A channel can also be a drum kit: you tap a beat with the four track buttons, and it repeats.

If that is too much, there is an [easy mode](#easy-mode): you lead a band of four players that makes dark synth-pop, industrial, techno or trip-hop, or you play one of the four yourself.

**[Play it in your browser](https://samyost.github.io/stemless/)**, without an SP-1. The same page loads the firmware into an SP-1 and shows live what you do on it.

![The page: a display, four faders, the buttons, and the panel for a real SP-1](docs/picture.png)

> **Status:** an early version. It runs on a real SP-1, but only one person has tested it until now (December 2026). It also passes the tests on a simulated SP-1 chip in `test/device`.
>
> **The original firmware of the SP-1 cannot come back after you load this one.**

## Load it

1. Open [the page](https://samyost.github.io/stemless/) in Chrome or Edge on a computer. Without internet, the file `stemless-sp1.html` does the same. Chrome on an Android phone can do it too, but only a simulated phone has tested that until now.
2. Take the USB cable out of the SP-1. Hold track 1 and track 4, and connect the cable to the computer.
3. Open **Put the firmware on your SP-1**, set the check mark, push the button, and choose the SP-1 from the list. It takes about ten seconds.

The updater is in a part of the memory that neither this firmware nor the page can change. So step 2 always works, also when a firmware is broken. [Solderless](https://solderless.engineering) can load the file `stemless-sp1.bin` too.

## Power

| Do this | Result |
|---|---|
| Hold Function for 1 s | On. A short push does nothing, so it stays off in a pocket. |
| Hold Function alone for 3 s | It saves the settings and turns off. The side lights go out one by one. |
| Hold Function for 30 s | Off, whatever happens. |
| Hold track 1 and track 4 for 3 s | The updater starts. |
| Do nothing for 10 minutes | It turns off, but not while it plays or while a computer is connected. |

After the start, the side lights show the battery for one second. The levels are where the faders are: if you hear nothing, push the faders up. If the side lights blink, a sound chip does not answer.

## Controls

| | Hold nothing | Hold a track button | Hold Function |
|---|---|---|---|
| Faders 1 to 4 | Levels | Root note, chord type, rhythm, tone | Tempo, swing, echo, space |
| Track buttons | Tap: on or off. Two fast pushes, and the second one stays down: record a loop | | Next sound |
| Rocker | Two fast pushes: new arpeggio types | Arpeggio up or down; again: next type | Key up or down |
| Minus, plus | Volume | Octave | Undo, redo |
| Function | Tap: the four songs, a rhythm, drums, and recording | Chord, arpeggio, random | |
| Play | Start or stop | | Channels together, or in turn. Hold both for 3 s: the easy mode |

### Loops

1. Push a track button two times, fast, and keep it down. Its light blinks.
2. Do something with the faders: root note, chord type, rhythm or tone. The volume buttons change the octave.
3. Let go. The channel repeats what you did, in time with the beat.

A loop has one beat, half a bar, or 1 to 8 bars. The nearest length counts. Quick moves go to the beat, and slow slides stay as they were. Each fader has its own loop. To end a loop, hold the button as usual and move that fader, or use undo. Songs keep their loops.

To record without a button to hold: tap the track, tap Function, and push the rocker down. Your first move of a fader starts the recording. Push Play, and it repeats.

### Drums

1. Tap the track that you want to use. The drums replace its sound.
2. Tap Function, then push the rocker up. The four track buttons are now kick, snare, hat and clap.
3. Tap a beat. If the sound is stopped, your first tap starts it.
4. Push Play. The beat repeats, and each new tap adds a hit.
5. Push Play again when you are done.

The hits go to 16th steps. When you tap faster than that, they go to 32nds or triplets. Hold a drum, and it rolls until you let go: 8ths, 16ths, triplets or 32nds. Push the rocker while you hold it to change the speed.

There are four kits (deep, punch, 80s, metal) and twelve ready beats. While you drum, the rocker up takes the next kit, and the rocker down starts a new beat. When you hold the track button, the faders are tuning, kit, beat and tone.

### Easy mode

Hold Function and Play for 3 seconds. The side lights fill, and then you have a band of four players: drums, bass, chords and melody. All notes fit together. Your song waits unchanged. Do the same again to get back to it.

There are only two states. Push Function to change between them.

| State | Track buttons | Lights |
|---|---|---|
| Band | They are the four players. Push one, and this player gets a new part. | One side light runs with the beat. The track lights follow the players. |
| You | You play one of the four yourself: the player that you touched last. The buttons are four drums, notes or chords. What you tap repeats. | First only the light of your player is on. Then all side lights are on, and a gap runs with the beat. |

![The page in the easy mode. On the left the band plays, and the display is dark. On the right you play the bass, and the display is blue](docs/easy.png)

The other controls are the same in both states:

| Control | What it does |
|---|---|
| Faders 1 to 4 | How much each player plays. Down is silent. Up is louder and brighter, with more notes. |
| Rocker | The next style, or the last one. For a moment, only the light of this style is on. |
| Hold Function | The rocker is the speed. A track button chooses who you play. |
| Minus, plus | Volume |
| Play | Start or stop |

| Style | Music |
|---|---|
| 1 Night | Dark synth-pop |
| 2 Rust | Industrial, with distorted drums and bass |
| 3 Club | Techno |
| 4 Smoke | Trip-hop |

Each player has six parts in each style. What you tap yourself stays when you change the style, and it is then one of the parts of this player. When you play the chords, the bass and the melody follow you. The SP-1 keeps it all when the power goes off, and it starts in the easy mode again. The styles are in `core/styles.py`, in a form that is easy to change.

The guide on the page has all details.

## Files

| Path | What it is |
|---|---|
| `core/core.c` | The synth, the sequencer, the controls and the song memory. One C file without other libraries. The browser runs the same file as WebAssembly. |
| `core/styles.py` | The four styles of the easy mode: chords, beats and parts. It writes `core/styles.h` and the names on the page. |
| `firmware/` | The program for the SP-1 around the core, with Zephyr 4.3.1. `src/link.h` describes the USB protocol. |
| `web/` | The page. `usb.js` is only for the website: it loads the firmware and shows the SP-1. |
| `docs/` | The finished website. `site.sh` makes it, and `stemless-sp1.html`, which is the same in one file. |
| `test/` | Tests of the core, of the page, and of the firmware file on a simulated SP-1 (`test/device/sim`, with Renode 1.16.1). |

## Build it

```sh
python3 core/styles.py    # only after a change of a style
./build.sh                # core -> WebAssembly (clang) and a library for the tests (gcc)
firmware/build.sh         # needs Zephyr 4.3.1 and its SDK 0.17.4; see the top of the script
./site.sh                 # makes docs/ and stemless-sp1.html
```

## Memory of the SP-1

| Address | Use |
|---|---|
| `0x00000` to `0x1FFFF` | The updater of the SP-1. Never written. |
| `0x20000` to `0xFCFFF` | This firmware (about 150 KB). |
| `0xFD000` to `0xFEFFF` | The songs, the last settings and the easy mode. They stay there when you load a new version. |
| `0xFF000` to `0xFFFFF` | Belongs to the updater. Never written. |

## Thanks

This is a private project. Teenage Engineering did not make it and does not support it. SP-1 is a name of theirs.

Stemless stands on the work of others who opened up the SP-1: Tim Knapen (SP-1-dev), chillingartist (SP-Mix), chattock (sp1-tape-looper), Adara Barami (Wakes), Benjamin Reece (feldd), the makers of rome, and TKT (Solderless). See `NOTICE.md`.

The USB numbers 1209:0004 are test numbers of [pid.codes](https://pid.codes). Another test device can have the same numbers.
