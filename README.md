# Stemless

The Teenage Engineering SP-1 is a stem player. Stemless is a firmware that makes it a synth with four sounds, so it needs no stems.

You can also play it in your browser, without an SP-1.

**[Open Stemless](https://samyost.github.io/stemless/)**

![The page on a computer. On the left, notes fall into the four colored faders of a drawn SP-1. On the right is a song: each of its four sounds has a switch, original or synth.](docs/picture.png)

## What you can do with it

- Play four sounds together, for example drums, a bass, chords and a melody. Hold a button and move the faders to change its sound.
- Sing, or make a beat with your mouth. One of the four buttons then plays it.
- Give the page a recording of a song, for example one that you made yourself. It finds the drums, the bass, the chords and the melody, and you can change them. It does not get every note right.
- Mix the original sounds with the synth. The page takes your recording apart into the drums, the bass, the singer and the other instruments, and each button plays one of them. Push the button again, and the synth plays its notes.
- Sing along. The page asks [LRCLIB](https://lrclib.net) for the lyrics, with the artist and the title of your song, and they scroll with the music.
- Give the page a MIDI file. Its drums, bass, chords and melody go to the four buttons.
- Play the four sounds with a MIDI keyboard, with music software, or with the letter keys of a computer. Record what you play, and a button repeats it.
- Send a song with a link. Your friend opens it, hears the synth version, and can save it on an SP-1.
- Choose a mode. In the simple mode, each push does something at once. In the full mode, you can also record loops, tap your own drums and save songs with the buttons. In the band mode, a band plays, and all your notes fit.

| ![A phone. Each of the four buttons has a small wave, because it plays the original sound of the song.](docs/real.png) | ![A phone. The display of the drawn SP-1 is red and shows the sound of a voice.](docs/voice.png) | ![A phone. The lyrics are above the drawn SP-1, and the words that were sung are pink.](docs/lyrics.png) |
|:---:|:---:|:---:|
| You hear the original sounds. | You sing a bass line. | You follow the lyrics. |

The guide on the page shows every control with a small drawing.

## Put it on your SP-1

> [!IMPORTANT]
> After this, the original firmware of the SP-1 cannot come back. This is an early version, and you use it at your own risk. The last version that was tested on a real SP-1 is 0.13.2.

You need a USB cable, and Chrome or Edge on a computer.

1. Open [the page](https://samyost.github.io/stemless/). Push **simple mode** at the top, choose what your SP-1 gets, and push **load it on an SP-1**.
2. Hold track buttons 1 and 4 on the SP-1. Keep them down, and connect the cable.
3. Set the check mark, push **load**, and choose the SP-1 from the list. Then release the track buttons. It takes about ten seconds.

These steps always work, also if the firmware on your SP-1 is broken. If your SP-1 has Stemless already, connect it to the page before you load a new version. The page then keeps a copy of your songs.

You can choose another mode later. Connect the SP-1 to the page, and use the same menu. There, you also set the maximum volume.

Hold Function for 1 second to turn the SP-1 on, and for 3 seconds to turn it off. When nobody touches it for 10 minutes, it turns off by itself. While a song plays, it waits for 1 hour, or for the time that you choose in the menu.

Hold Function and Play for 1 second to lock the SP-1 before you put it in your pocket. The music goes on, but the buttons and the faders do nothing. Hold both again to unlock it.

If you hear nothing, move the four faders up. If the SP-1 does not react, it is possibly locked. If it still does not react, hold Function for 30 seconds, and it turns off.

## The original sounds on your SP-1

Connect your SP-1 to the page and save a song on it. The page then sends the original sounds too. This needs less than a minute for a whole song, and the synth plays until they are there.

Push Function to change all four buttons from the original sounds to the synth, or back. In the full mode, hold the rocker up while you push it.

The original sounds go to the large memory chip of the SP-1, which has space for 20 songs. If another program has data in this place, for example music, the page asks you first.

If you change the notes or the sound of a button, the synth plays it. If you change the tempo or the key, the synth plays all four parts, because a recording has only one tempo.

## Play it with MIDI

Connect the SP-1 to a computer, a phone or a tablet with a USB cable. Your music software then shows a MIDI device with the name "Stemless SP-1".

| MIDI channel | What it plays |
|---|---|
| 1 to 4 | track buttons 1 to 4 |
| 10 | the drums: note 36 is the kick, 38 the snare, 39 the clap and 42 the hat |
| all others | the track button that you pushed last |

While a button gets notes, its own part of the song waits. It comes back one or two bars after your last note. The beat does not wait, so you can play drums together with it.

You cannot connect a MIDI keyboard to the SP-1 directly. Connect both to the same computer. Then open the page, find **midi** in the guide, and push **connect**. The page sends the notes of your keyboard to the SP-1. If no SP-1 is connected, you play the one on the page.

On a computer, the letter keys play notes too. The guide shows them below **midi**.

### Record what you play

In the full mode, a button can repeat what you play on the keys.

1. Start the song, and push the button that gets your part.
2. Push Function, and then push the rocker down.
3. Play your part. It can be 8 bars long, and keys that you push together become a chord.
4. Push Play at the end.

For a beat, push Function, and then push the rocker up. Each key is then one of the four drums. Push Function again at the end.

### Make a song from a MIDI file

Open **make a song**, push **choose a file**, and choose a MIDI file. The page finds the bass and the melody in it, makes chords from the other instruments, and takes the drums from channel 10. A song can have 64 parts of 8 bars. If the file has too many notes for the SP-1, the page keeps the most important ones.

## Use Bluetooth headphones

1. Put your headphones in pairing mode.
2. Hold minus and plus on the SP-1 until the four side lights are full.
3. Wait until the side lights blink. The music is then in your headphones.

Hold minus and plus for 1 second to turn Bluetooth off or on again.

Bluetooth is always a little late, so use headphones with a cable to tap a beat. If another firmware has changed the Bluetooth chip of your SP-1, Bluetooth headphones do not work, and the page tells you this.

## Source code and help

[BUILDING.md](BUILDING.md) shows what is in this repository and how to build it.

If something does not work, [tell me](https://github.com/samyost/stemless/issues/new?template=fault.yml). For a fault on a real SP-1, connect it to the page first, open **problem** in the yellow box, and push **report it**. This report has the fault text in it already.

## Thanks

Tim Knapen, chillingartist, chattock, Adara Barami, Benjamin Reece, [TKT](https://solderless.engineering) and the makers of rome opened up the SP-1 before this project. The page takes a voice out of a song with [SCNet](https://github.com/starrytong/SCNet), the work of Weinan Tong and others. [NOTICE.md](NOTICE.md) shows what Stemless uses from others, with all licenses.

Stemless has the [MIT license](LICENSE). It is a private project. Teenage Engineering did not make it. Some goofball did.
