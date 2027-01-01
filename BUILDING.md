# How Stemless is made

One C file is the synth. The browser runs it as WebAssembly, and the SP-1 runs the same file in its firmware. For this reason, the page and the SP-1 sound the same.

## What is in this repository

| Path | What it is |
|---|---|
| `core/core.c` | The synth, the sequencer, the controls and the song memory. It uses no other libraries. |
| `core/styles.py` | The music of the band mode, with its chords, beats and parts. It writes `core/styles.h` and the words on the page. |
| `core/samples.py` | The four sample songs. It writes `web/samples.js` for the page and `core/samples.h` for the SP-1. |
| `firmware/` | The program for the SP-1 around the core, with Zephyr 4.3.1. `src/bt.c` is the Bluetooth part, `src/midi.c` makes the SP-1 a USB MIDI device, `src/real.c` keeps the original sounds of songs on the memory chip, and `src/link.h` describes the USB protocol. |
| `listen/` | The part of the page that listens to a recording: the note network of Basic Pitch in C, small networks for the drums, the bass, the chords, the singer and the melody, and the programs that trained them. `rec.js` also makes a song from a MIDI file. |
| `split/` | The part of the page that takes a song apart into the drums, the bass, the singer and the other instruments: the network SCNet in C, and its numbers. The page loads it only for this, because it has 14 MB. |
| `web/` | The page. `ear.js` listens to the microphone for one sound. `sounds.js` has more sounds and drum kits. `lyrics.js` finds the lyrics and the time of each word. `link.js` packs a song into a link: the link has the whole song, so there is no server for it. `usb.js` is only for the website: it loads the firmware and shows the SP-1. |
| `docs/` | The finished website. `site.sh` makes it, and also `stemless-sp1.html`, which is the same page in one file. The parts of the page are in `docs/files/`, and the number in each name comes from its content. The parts of older versions stay there for some weeks, because a page that is open can still ask for them. For the same reason, `docs/` has the `.js` files of version 21. |
| `test/` | The tests of the core, of the page, and of the firmware on a simulated SP-1. They are in [their own README](test/README.md). |

## Build it

```sh
python3 core/styles.py    # only after a change of a style
python3 core/samples.py   # only after a change of a sample song or of web/sounds.js
./build.sh                # core -> WebAssembly (clang) and a library for the tests (gcc)
listen/build.sh           # only after a change in listen/: makes web/listen.js
split/build.sh            # only after a change in split/: makes web/split.js
firmware/build.sh         # needs Zephyr 4.3.1 and its SDK 0.17.4; see the top of the script
./site.sh                 # makes docs/ and stemless-sp1.html
```

## Other ways to load the firmware

- If you have no internet, open the file `stemless-sp1.html` in Chrome or Edge.
- Chrome on an Android phone can load it too, but only a simulated phone has tested this until now. The page first uses WebUSB. Some phones keep the SP-1 for themselves, because it is a serial port. Then the page tries the serial ports, which Chrome has on some phones since version 148.
- [Solderless](https://solderless.engineering) can load the file `docs/stemless-sp1.bin`. A new SP-1 then starts in the simple mode. If you want another mode, push **download** on the page and load that file.

There is one firmware file for all modes. The page writes the mode and the options into it, behind the name `SL-WISH1` (see `firmware/src/synth.c`). Each file also gets a number, and the SP-1 remembers it. So a choice counts one time, and what you change later stays.

## The memory of the SP-1

| Address | Use |
|---|---|
| `0x00000` to `0x1FFFF` | The updater of the SP-1. Stemless never writes here, so you can always load another firmware. |
| `0x20000` to `0xC5FFF` | This firmware, with about 220 KB. |
| `0xC6000` to `0xC6FFF` | Your Bluetooth headphones: their address, their name and their key. |
| `0xC7000` to `0xF6FFF` | The 16 songs and the last settings, one or two pages for each. Nobody has measured yet if they stay there when you load a new version, so the page keeps a copy. |
| `0xF7000` to `0xFEFFF` | The songs of the versions before 0.11, and the band mode. This part stays when you load a new version. |
| `0xFF000` to `0xFFFFF` | It belongs to the updater. Stemless never writes here. |

The SP-1 also has a memory chip with 4 GB. Stemless uses only its last 641 MB, for the original sounds of 20 songs. If another program has data there, the page asks you first. When this space is full, the oldest song that is on none of your buttons makes room for a new one.

The Bluetooth chip has a memory of its own. Stemless uses the original program in it, and never changes it.

## How well the page hears a recording

In tests with made-up music, the page first finds about 8 of 10 drum hits, 9 of 10 chords, and 8 to 9 of 10 notes of the bass and the melody. When it has taken the song apart, it listens to each part again, and then it finds 95 of 100 drum hits. Real recordings are harder. In four real songs with a singer, it found about 5 of 10 sung notes, and about half of the long notes stayed whole. If somebody raps, most notes of the melody are wrong.

In tests with made-up voices at the microphone, about 9 of 10 hits and notes are right.

## USB numbers

The USB numbers 1209:0004 are test numbers of [pid.codes](https://pid.codes). Another test device can have the same numbers.
