# How Stemless is made

One C file is the synth. The browser runs it as WebAssembly, and the SP-1 runs the same file in its firmware. For this reason, the page and the SP-1 sound the same.

## What is in this repository

| Path | What it is |
|---|---|
| `core/core.c` | The synth, the sequencer, the controls and the song memory. It uses no other libraries. |
| `core/styles.py` | The music of the easy mode, with its chords, beats and parts. It writes `core/styles.h` and the words on the page. |
| `core/samples.py` | The four sample songs. It writes `web/samples.js`. |
| `firmware/` | The program for the SP-1 around the core, with Zephyr 4.3.1. `src/bt.c` is the Bluetooth part, and `src/link.h` describes the USB protocol. |
| `listen/` | The part of the page that listens to a recording: the note network of Basic Pitch in C, small networks for the drums, the bass, the chords, the singer and the melody, and the programs that trained them. |
| `web/` | The page. `ear.js` listens to the microphone for one sound. `sounds.js` has more sounds and drum kits. `lyrics.js` finds the lyrics and the time of each word. `usb.js` is only for the website: it loads the firmware and shows the SP-1. |
| `docs/` | The finished website. `site.sh` makes it, and also `stemless-sp1.html`, which is the same page in one file. |
| `test/` | The tests of the core, of the page, and of the firmware on a simulated SP-1. They are in [their own README](test/README.md). |

## Build it

```sh
python3 core/styles.py    # only after a change of a style
python3 core/samples.py   # only after a change of a sample song or of web/sounds.js
./build.sh                # core -> WebAssembly (clang) and a library for the tests (gcc)
listen/build.sh           # only after a change in listen/: makes web/listen.js
firmware/build.sh         # needs Zephyr 4.3.1 and its SDK 0.17.4; see the top of the script
./site.sh                 # makes docs/ and stemless-sp1.html
```

## Other ways to load the firmware

- If you have no internet, open the file `stemless-sp1.html` in Chrome or Edge.
- Chrome on an Android phone can load it too, but only a simulated phone has tested this until now.
- [Solderless](https://solderless.engineering) can load the file `docs/stemless-sp1.bin`.

## The memory of the SP-1

| Address | Use |
|---|---|
| `0x00000` to `0x1FFFF` | The updater of the SP-1. Stemless never writes here, so you can always load another firmware. |
| `0x20000` to `0xC5FFF` | This firmware, with about 190 KB. |
| `0xC6000` to `0xC6FFF` | Your Bluetooth headphones: their address, their name and their key. |
| `0xC7000` to `0xF6FFF` | The 16 songs and the last settings, one or two pages for each. Nobody has measured yet if they stay there when you load a new version, so the page keeps a copy. |
| `0xF7000` to `0xFEFFF` | The songs of the versions before 0.11, and the easy mode. This part stays when you load a new version. |
| `0xFF000` to `0xFFFFF` | It belongs to the updater. Stemless never writes here. |

The Bluetooth chip has a memory of its own. Stemless uses the original program in it, and never changes it.

## How well the page hears a recording

In tests with made-up music, the page finds about 9 of 10 drum hits and chords, and 8 to 9 of 10 notes of the bass and the melody. Real recordings are harder. In four real songs with a singer, it found about 5 of 10 sung notes, and about half of the long notes stayed whole. If somebody raps, most notes of the melody are wrong.

In tests with made-up voices at the microphone, about 9 of 10 hits and notes are right.

## USB numbers

The USB numbers 1209:0004 are test numbers of [pid.codes](https://pid.codes). Another test device can have the same numbers.
