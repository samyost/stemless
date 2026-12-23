# Stemless

Stemless is a synth firmware for the Teenage Engineering SP-1. The SP-1 is a stem player, but Stemless needs no stems, because the SP-1 makes all of the sound itself.

You have four sounds that play together. Each sound plays notes or chords in a rhythm, or it plays drums. The SP-1 can repeat what you do with the faders, so a song can have chord changes and melodies.

There is also an [easy mode](#the-easy-mode). In the easy mode, you lead a band of four players. The band plays dark synth-pop, industrial music, techno or trip-hop. You can also play one of the four players yourself.

**[You can play Stemless in your browser](https://samyost.github.io/stemless/)**, and you do not need an SP-1 for that. The page draws the SP-1 with larger buttons, and the notes fall into its faders. The same page loads the firmware into an SP-1, and it shows live what you do on the SP-1.

![The page on a computer. On the left is the drawn SP-1. Above its four faders is a display, and the notes fall into the faders. On the right is the box for a real SP-1](docs/picture.png)

> This is an early version. It runs on a real SP-1, but only one person has tested it until now (December 2026). It also passes the tests on a simulated SP-1 chip in `test/device`.
>
> **After you load this firmware, the original firmware of the SP-1 cannot come back.**

## How to load it

1. Open [the page](https://samyost.github.io/stemless/) in Chrome or Edge on a computer. If you have no internet there, use the file `stemless-sp1.html`, which is the same page in one file. Chrome on an Android phone can also load the firmware, but only a simulated phone has tested this until now.
2. Take the USB cable out of the SP-1. Hold track button 1 and track button 4, and connect the cable to the computer while you hold them.
3. On the page, open **Put the firmware on your SP-1**. Set the check mark, push the button, and choose the SP-1 from the list. It takes about ten seconds.

The updater of the SP-1 is in a part of the memory that neither this firmware nor the page can change. For this reason, these steps always work, also when a firmware is broken. [Solderless](https://solderless.engineering) can load the file `stemless-sp1.bin` too.

## How to turn it on and off

- Hold Function for 1 second to turn the SP-1 on. A short push does nothing, so the SP-1 stays off in a pocket.
- Hold only Function for 3 seconds to turn it off. The side lights go out one by one, and the SP-1 saves your settings.
- If something is wrong, hold Function for 30 seconds. This always turns the SP-1 off.
- Hold track button 1 and track button 4 for 3 seconds to start the updater.
- The SP-1 turns off by itself after 10 minutes without a push. It stays on while it plays and while a computer is connected.

After the start, the side lights show the battery for one second. The level of each sound is where its fader is, so move the faders up if you hear nothing. If the side lights blink, a sound chip does not answer.

## What the controls do

What a control does depends on the button that you hold. If you hold no button, you play. If you hold a track button, you change its sound. If you hold Function, you change the full song.

| Control | You hold no button | You hold a track button | You hold Function |
|---|---|---|---|
| Faders 1 to 4 | They change how loud the four sounds are. | They change the root note, the chord, the rhythm and the tone. | They change the tempo, the swing, the echo and the reverb. |
| Track buttons | A push turns the sound off or on. | | A push gives the button another sound. |
| Rocker | Two fast pushes give every arpeggio a new order of notes. | It starts an arpeggio that goes up or down. The next push gives you another arpeggio. | It moves all sounds one semitone up or down. |
| Minus and plus | They change the volume. | They move the sound one octave down or up. | Minus takes back your last change, and plus brings it back. |
| Function | A push opens the four songs. From there, you can also tap a rhythm, tap drums and record. | It changes between full chords, an arpeggio and random notes. | |
| Play | It starts and stops the song. | | The four sounds play in turn, or together again. |

### What the page shows

The page draws the SP-1. The buttons on its edges are larger than the real ones, so they are easy to push. Above the faders is a display, and a real SP-1 does not have one.

The notes fall into the faders of their own sounds, so you see what comes next. Tap the display to see one full bar with a line that moves over it. Tap it again, and the notes fall.

If your SP-1 is connected, the page cannot know what comes next. The notes then rise from the faders after you hear them.

### A sound can repeat what you do

1. Push a track button two times, fast, and hold it the second time. Its light blinks.
2. Move a fader to change the root note, the chord, the rhythm or the tone. Minus and plus change the octave.
3. Release the button. The sound repeats what you did, in time with the beat.

This is a loop. It can have one beat, half a bar, or 1 to 8 bars, and the nearest length counts. A quick change moves to the beat, and a slow change stays as you played it. Each fader has its own loop. To end a loop, hold the track button and move the same fader. You can also undo the loop. A saved song keeps its loops.

You can also record with both hands free. Push the track button, push Function, and then push the rocker down. The SP-1 starts to record when you move a fader. Push Play, and the sound repeats what you did.

### A sound can be drums

1. Push the track button that you want to use. The drums replace its sound.
2. Push Function, and then push the rocker up. The four track buttons are now a kick, a snare, a hat and a clap.
3. Tap a beat. If the music is stopped, your first tap starts it.
4. Push Play. The beat repeats, and each new tap adds a hit.
5. Push Play again when you are done.

Each hit moves to the nearest sixteenth note. If you tap faster than that, the hits become thirty-second notes or triplets. If you hold one of the four buttons, its drum plays a roll until you release the button. While you hold it, the rocker makes the roll faster or slower.

There are four drum kits and twelve ready beats. While you tap, push the rocker up to get the next kit, or push it down to start a new beat. If you hold the track button of the drums, the faders change the tuning, the kit, the beat and the tone.

### A song from a recording

The page can make a song from a recording, for example an MP3 file or a video file. Use music that you made yourself, or music that you are allowed to use.

1. Push the plus button above the text, and then push **Choose a recording**. The recording stays on your device.
2. The page finds the beat, the drums, the bass, the chords and the melody. If somebody sings, the voice becomes a melody without words. A song of four minutes takes about one minute.
3. Play the recording and the song to compare them. The page shows the chords that it heard. You can change them, or paste the chords that you have, also in another key.
4. If your SP-1 is connected, the song goes to it directly. You can also save the song in a file.

Such a song is longer than others. It is a row of parts with 8 bars each, and a verse or a chorus can come back. Push the rocker two times, fast, to go to the next part or to the part before it. You can change everything as in other songs, and you can save it as one of the four songs.

In tests with made-up music, the page finds about 9 of 10 drum hits and chords, and 8 to 9 of 10 notes of the bass and the melody. Real recordings are harder. In four real songs with a singer, the page found 5 to 7 of 10 sung notes. If somebody raps, there is almost no melody, so most of these notes are wrong. The page tells you when the melody is not clear.

### The tabs and the history

Each song from a recording has a tab above the text. The tab shows the name of the song and the time since you made it, for example "2d ago". Push a tab to open its song. Push it again to change the lyrics, the length or the chords of this song.

To save a song on a track button, push the small arrow on its tab or in the history. You then see four lights, and a light is on if its button has a song. An empty button takes the song at once. For another one, the page shows the name of its song first. The tab then shows the number and the colour of the button. If your SP-1 is connected, these are the buttons of the real SP-1.

The tab keeps what you change in its song, and the button keeps the song as you saved it. A small mark on the number shows that the two are different. You can then save the song again, or go back to the saved version. The page also keeps the original that it made from the recording, so you can always go back to that one too.

The tabs show the last eight songs, and the history shows all of them. The browser keeps the notes and the lyrics of these songs on your device. It does not keep the recordings.

### The lyrics

The page can also show the lyrics of the recording. They take the place of the sentences above the SP-1, and they scroll as in a karaoke app. Each word lights up when it is sung. The Lyrics button at the top of the page changes between the lyrics and the usual sentences.

![The page on a phone. On the left, the lyrics are above the drawn SP-1, and the words that were sung are pink. On the right are the sections of the short version](docs/lyrics.png)

- The page reads the artist and the title in the sound file, and it asks [LRCLIB](https://lrclib.net) for the lyrics. LRCLIB is a free collection of lyrics on the internet. The page sends only these two names, and never the recording. You can turn this search off.
- If the sound file has no names in it, write the artist and the title in the two fields. You can also choose a lyrics file from your device.
- Many lyrics have a time for each line, and the page moves them so that they fit your recording. The time of each word is an estimate. If all words come too early or too late, you can move them.
- If your SP-1 is connected, the lyrics follow the real SP-1.

### The short version for karaoke

Most songs are too long for karaoke. The page can make a short version of a song, usually with a length of about two minutes. Push the tab of the song two times, and then push **The short version**.

The page first finds the sections of the song. It uses the lines of the lyrics that come back, the parts in which nobody sings, and the places where the music changes. Then it keeps a short start, the first verse, the first chorus and the last chorus. If there is time, it adds other sections, for example the lines before the last chorus. The short version has a real end, and then the music stops. A real SP-1 plays some silence there and starts again, so push Play to stop it.

These rules are only a guess about what people like. All sections are in a list with check marks, and you can choose others. You can also make the song shorter or longer with one push.

### The easy mode

Hold Function and Play together for 3 seconds. The side lights fill, and then you have a band of four players. They are the drums, the bass, the chords and the melody. All notes fit together, so you cannot play a wrong note. Your own song waits and does not change. Do the same again to go back to it.

You can do two things with the band, and Function changes between them:

- **You lead the band.** The four track buttons are the four players. Push one of them, and its player gets a new part. One side light runs with the beat.
- **You play one of the four yourself.** You get the player that you touched last. The four track buttons are now your drums, your notes or your chords, and the band repeats what you tap. Three side lights are on, and the dark one runs with the beat.

![The page in the easy mode. On the left, the band plays, and the display is dark. On the right, you play the bass, and the display is blue](docs/easy.png)

The other controls do the same in both cases:

- A fader changes how much its player plays. If the fader is down, the player is silent. If you move it up, the player gets louder and brighter and plays more notes.
- The rocker changes the kind of music. For a moment, one track light shows which kind you have. Light 1 is dark synth-pop, light 2 is industrial music, light 3 is techno, and light 4 is trip-hop.
- While you hold Function, the rocker changes the tempo, and a track button chooses the player that you play yourself.
- Minus and plus change the volume. Play starts and stops the band.

Each player has six parts in each kind of music. What you tap is one more part of this player, and it stays when you change the music. If you play the chords, the bass and the melody follow you. The SP-1 keeps all of this when the power goes off, and it starts in the easy mode again. The music of the band is in `core/styles.py`, in a form that is easy to change.

The guide on the page has all details.

## What is in this repository

| Path | What it is |
|---|---|
| `core/core.c` | The synth, the sequencer, the controls and the song memory. One C file without other libraries. The browser runs the same file as WebAssembly. |
| `core/styles.py` | The music of the easy mode, with its chords, beats and parts. It writes `core/styles.h` and the words on the page. |
| `firmware/` | The program for the SP-1 around the core, with Zephyr 4.3.1. `src/link.h` describes the USB protocol. |
| `listen/` | The part of the page that listens to a recording: the note network of Basic Pitch in C, small networks for the drums, the bass, the chords, the singer and the melody, and the programs that trained them. |
| `web/` | The page. `lyrics.js` finds the lyrics of a recording and the time of each word. `usb.js` is only for the website: it loads the firmware and shows the SP-1. |
| `docs/` | The finished website. `site.sh` makes it, and `stemless-sp1.html`, which is the same in one file. |
| `test/` | Tests of the core, of the page, and of the firmware file on a simulated SP-1 (`test/device/sim`, with Renode 1.16.1). |

## How to build it

```sh
python3 core/styles.py    # only after a change of a style
./build.sh                # core -> WebAssembly (clang) and a library for the tests (gcc)
listen/build.sh           # only after a change in listen/: makes web/listen.js
firmware/build.sh         # needs Zephyr 4.3.1 and its SDK 0.17.4; see the top of the script
./site.sh                 # makes docs/ and stemless-sp1.html
```

## Memory of the SP-1

| Address | Use |
|---|---|
| `0x00000` to `0x1FFFF` | The updater of the SP-1. Never written. |
| `0x20000` to `0xF6FFF` | This firmware (about 156 KB). |
| `0xF7000` to `0xFCFFF` | Songs from recordings, one page for each. They stay there when you load a new version. |
| `0xFD000` to `0xFEFFF` | The other songs, the last settings and the easy mode. They also stay there. |
| `0xFF000` to `0xFFFFF` | Belongs to the updater. Never written. |

## Thanks

This is a private project. Teenage Engineering did not make it and does not support it. SP-1 is a name of theirs.

Stemless stands on the work of others who opened up the SP-1: Tim Knapen (SP-1-dev), chillingartist (SP-Mix), chattock (sp1-tape-looper), Adara Barami (Wakes), Benjamin Reece (feldd), the makers of rome, and TKT (Solderless). See `NOTICE.md`.

The USB numbers 1209:0004 are test numbers of [pid.codes](https://pid.codes). Another test device can have the same numbers.
