# Tests

| What | How to run it | What it needs |
|---|---|---|
| The core: controls, undo, songs, loops, drums, long songs, the band mode, permanent memory, sound levels | `python3 rules.py`, `undo.py`, `songs.py`, `loops.py`, `held.py`, `drums.py`, `tape.py`, `easy.py`, `store.py`, `levels.py` | `../build.sh` first, numpy, scipy |
| The simple mode of a new SP-1: each push does something at once, nothing stays open, also after 3000 random pushes, and the sample songs | `python3 plain.py` | the same |
| Fast forward and back: does the beat go on, are the notes right after each jump, and what happens at the start and at the end of a song? | `python3 fast.py` | the same |
| Notes from a MIDI keyboard or from music software: the right sound and note, the pedal, the song that goes on, and 3780 random messages | `python3 midi.py` | the same |
| Keys in a take: the notes of a keyboard become the loop of a button, with chords, notes that come again, the pedal, the 8 bars, the drums, and 4000 random actions | `python3 keysrec.py` | the same |
| The lock: Function and Play for a second, in each mode, also with 3000 random pushes | `python3 lock.py` | the same |
| Everything that can come from outside, in a random order: buttons, faders, MIDI, songs as numbers with mistakes, saves, power off with a broken memory, and the file with original sounds | `python3 wild.py` (its first lines show how the compiler can check the memory of `core.c` at the same time) | the same, and node |
| The three modes, the loudest volume and the time until it turns off: each change, the memory, and the choice in the firmware file | `python3 modes.py` | the same |
| Songs as rows of numbers: the sixteen places, sounds that come from the page, the end of a song, clearing a place, and rows with wrong numbers | `python3 places.py` | the same |
| The versions of a sound: the rocker and the buttons, own loops and sounds, undo with random steps, songs from outside | `python3 versions.py` (add a number for more random songs) | the same |
| The listener for one sound (`web/ear.js`), with made-up beats from mouth sounds and made-up singers | `python3 mouth.py 0 160 /tmp/mouth`, then `node ear.cjs /tmp/mouth 0 160`; `python3 sung.py 0 120 /tmp/sung`, then `node tune.cjs /tmp/sung 0 120` | node, and recordings of voices; see `../listen/train/mic.py` |
| From a recording to a new version: does the synth play the same thing, at the right place of its loops? And the delay of a microphone that hears the music | `node part.cjs /tmp/mouth /tmp/sung 60`, `node lag.cjs` | the same, and `../build.sh` |
| The sounds and the drum kits of `web/sounds.js`: their level, their pitch, and if each one is different from the others | `python3 moresounds.py` | the same, and node |
| The four sample songs: their notes, their loudness, and their ends | `python3 samples.py` | the same, and node |
| The levels of all parts of the band mode: it measures them and writes `core/levels.json` | `python3 fitlevels.py`, then `../core/styles.py` and `../build.sh`; do this two times | the same |
| Loops and beats from simulated hands with timing errors: is the loop what the person meant? | `python3 hands.py`, `beats.py` | the same |
| The notes that come, on the display: are they what the synth plays later? | `node ahead.cjs` | `../build.sh` first, node |
| The first song: the same in the core and on the page, its loudness and its load | `python3 firstsong.py` | the same, and node |
| The page, with simulated fingers: what the display says and what the controls show | `python3 touch.py`, `undopage.py`, `songpage.py`, `longpage.py`, `looppage.py`, `drumpage.py`, `easypage.py`, `recpage.py`, `lyricspage.py`, `linkpage.py`, `historypage.py`, `savepage.py`, `placespage.py`, `versionspage.py`, `headphones.py`, `lockpage.py`, `midipage.py`, `keyspage.py`, `midifilepage.py`, `oddpage.py`, `realpage.py`, `guidepage.py`, `tall.py` | Playwright with Chromium. `FONT` can be a copy of the font Archivo |
| The page for a new visitor, with the simple mode and the sample songs | `python3 fewpage.py` | the same |
| Random fingers and keys on everything that can be pushed, files of all kinds, other screen sizes and reloads: no fault of the page | `python3 monkeypage.py` (add a seed and a number of actions, `wide` for a computer, `few` for a new visitor, `mic` for a microphone) | the same |
| The menu of the modes: fingers, keyboard, each screen, and what the page remembers | `python3 modepage.py` | the same |
| All words of the display: do they fit on all screens? | `python3 fits.py` (add `quick` for a shorter one, and `show` to print them) | the same |
| The sections of a song and its short version for karaoke: does each bar go to the right place, and is there a real end? | `node short.cjs` | node |
| The lyrics: the names in sound files, texts with times, the choice between the answers of LRCLIB, the time of each word | `node lyrics.cjs` | node, ffmpeg |
| A MIDI file becomes a song: the tempo, the four roles, the chords, the drums, songs that are too long, and files that are not MIDI | `node midifile.cjs` | `../listen/build.sh` first, node |
| A song in a link: it comes out as it went in, links from older versions still work, and wrong links do no harm | `node link.cjs` | node |
| The original sounds of a song: their file, the time of the song and of the recording, the three states of each button, changes of the synth, undo, wrong files, and a slow memory chip | `node real.cjs` | `../build.sh` and `../listen/build.sh` first, node |
| How well does a recording become a song? | See `../listen/train/README.md` | node, ffmpeg, fluidsynth, espeak-ng |
| The button reader with 160,000 random movements | `gcc -O2 -DDEV=.03 -DNOISE=5 -I../firmware/src device/buttons_test.c ../firmware/src/buttons.c -lm` | gcc |
| The firmware file on a simulated SP-1 | `device/sim/run2.sh` (all, two at a time), or `python3 device/sim/device.py usb` | Renode 1.16.1, a built firmware |
| All hard things at the same time on the simulated SP-1: a slow memory chip that makes mistakes, very many notes, a loose cable, a page that comes and goes, and a wild user | `python3 device/sim/device.py chaos` (`CHAOS_SEED` and `CHAOS_S` give another run and its seconds) | the same |
| Its sound against the core in the browser, sample by sample | `python3 device/sim/third.py`, `easysound.py` | the same |
| The firmware loader of the website, byte by byte against `flash_firmware.py` | `python3 site/flash_test.py` (add `one` for the one-file page, or `android` for a phone) | Playwright, copies of two other projects (see `site/boot.py`) |
| The website with the simulated SP-1 | `python3 site/live_test.py` (add `one`, or `android` for WebUSB, or `old` with an older firmware file in `OLD_FIRMWARE`, and `OLD_VERSION=0.6` for version 0.6) | Playwright, Renode |
| The site gets a new version while the page is open; and a new song while another one plays | `python3 site/update_test.py` | Playwright |
| The website with a new SP-1: the simple mode, and the menu of the modes | `python3 site/live_few.py` | the same |
| A song from a link on the simulated SP-1: it plays there, and it gets a place | `python3 site/live_link.py` | the same |
| The original sounds of a song on the simulated SP-1: the way from the page to the memory chip, and the four buttons | `python3 site/live_real.py` (add `other` if another program has data on the chip, or `old` with an older firmware file) | the same |
| A MIDI keyboard at the computer, and the letter keys of the computer, play the simulated SP-1 | `python3 site/live_midi.py` (or `old`) | the same |
| Random fingers on the website and on the simulated SP-1 at the same time, with a cable that goes out and comes in | `python3 site/live_monkey.py` (add a seed and a number of actions) | the same |
| The same with the microphone of the page, and with simulated Bluetooth headphones | `python3 site/live_voice.py`, `python3 site/live_blue.py` | the same, and the recordings of `mouth.py` |

`device/sim/sp1.cs`, `usb.cs`, `boot.cs` and `emmc.cs` are the simulated SP-1: the parts of the nRF52840 that the firmware uses, the memory chip, the two sound chips, the Bluetooth chip and some headphones near it, the buttons and faders with their real voltages, the battery, a computer at the other end of the cable, and what the bootloader leaves behind. They complain when the firmware does something that a real chip does not allow, for example a write outside its own memory, or sleep while a part of the board still has power.

A simulation is not the real thing. It cannot show how the SP-1 sounds, if a part of the board works in a different way than its documents say, or how long the battery lasts.
