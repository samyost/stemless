# Stemless

The Teenage Engineering SP-1 is a stem player. Stemless is a firmware that makes it a synth with four sounds, so it needs no stems.

You can also play it in your browser, without an SP-1.

**[Open Stemless](https://samyost.github.io/stemless/)**

![The page on a computer. On the left, notes fall into the four colored faders of a drawn SP-1. On the right is the guide.](docs/picture.png)

## What you can do with it

- Play four sounds together, for example drums, a bass, chords and a melody. Hold a button and move the faders to change its sound.
- Sing, or make a beat with your mouth. One of the four buttons then plays it.
- Give the page a recording of a song. It finds the drums, the bass, the chords and the melody, and you can change them. It does not get every note right.
- Hear the real song too. The page takes your recording apart into the drums, the bass, the singer and the other instruments, and each button plays one of these parts. Push the button again, and the synth plays the same part.
- Sing along. The page looks for the lyrics of your song on the internet, and they scroll with the music.
- Choose a mode. In the simple mode, each push does something at once. In the full mode, you can also record loops, tap your own drums and save songs with the buttons. In the band mode, a band plays, and all your notes fit.

| ![A phone. The buttons of the drawn SP-1 have the names real drums, real bass, real chords and real voice.](docs/real.png) | ![A phone. The display of the drawn SP-1 is red and shows the sound of a voice.](docs/voice.png) | ![A phone. The lyrics are above the drawn SP-1, and the words that were sung are pink.](docs/lyrics.png) |
|:---:|:---:|:---:|
| You hear the real parts of your song. | You sing a bass line. | You follow the lyrics. |

The guide on the page shows every control with a small drawing.

## Put it on your SP-1

> [!IMPORTANT]
> After this, the original firmware of the SP-1 cannot come back. This is an early version, and you use it at your own risk. Only one person has tested it on a real SP-1 until now.

You need a USB cable, and Chrome or Edge on a computer.

1. Open [the page](https://samyost.github.io/stemless/). Push **simple mode** at the top, choose what your SP-1 gets, and push **put it on an SP-1**.
2. Hold track buttons 1 and 4 on the SP-1. Keep them down, and connect the cable.
3. Set the check mark, push the button, and choose the SP-1 from the list. Then release the track buttons. It takes about ten seconds.

These steps always work, also if the firmware on your SP-1 is broken. If your SP-1 has Stemless already, connect it to the page before you load a new version. The page then keeps a copy of your songs.

You can choose another mode later. Connect the SP-1 to the page, and use the same menu. There, you also set the loudest volume.

Hold Function for 1 second to turn the SP-1 on, and for 3 seconds to turn it off. When nobody touches it for 10 minutes, it turns off by itself. While a song plays, it waits for 1 hour, or for the time that you choose in the menu.

If you hear nothing, move the four faders up. If the SP-1 does not react, hold Function for 30 seconds, and it turns off.

## The real song on your SP-1

Connect your SP-1 to the page and save a song with real parts on it. The page then sends the parts too. This needs about two minutes for a whole song, and the synth plays until they are there.

The parts go to the large memory chip of the SP-1, which has space for 20 songs. If another program has data in this place, for example music, the page asks you first.

If you change the notes or the sound of a button, the synth plays it. If you change the tempo or the key, the synth plays all four parts, because a recording has only one tempo.

## Use Bluetooth headphones

1. Put your headphones in pairing mode.
2. Hold minus and plus on the SP-1 until the four side lights are full.
3. Wait until the side lights blink. The music is then in your headphones.

Hold minus and plus for 1 second to turn Bluetooth off or on again.

Bluetooth is always a little late, so use headphones with a cable to tap a beat. If another firmware has changed the Bluetooth chip of your SP-1, Bluetooth headphones do not work, and the page tells you this.

## Your recordings stay with you

The page listens to your recordings on your own device, and it never sends them away. It also takes a song apart on your device. To find lyrics, it sends only the artist and the title to [LRCLIB](https://lrclib.net). You can turn this off.

Use music that you made yourself, or music that you are allowed to use.

## Source code and help

[BUILDING.md](BUILDING.md) shows what is in this repository and how to build it.

If something does not work, [tell me](https://github.com/samyost/stemless/issues/new?template=fault.yml). For a fault on a real SP-1, connect it to the page first and open **help** in the yellow box. The report there has the fault text in it already.

## Thanks

Tim Knapen, chillingartist, chattock, Adara Barami, Benjamin Reece, [TKT](https://solderless.engineering) and the makers of rome opened up the SP-1 before this project. The page takes a voice out of a song with [SCNet](https://github.com/starrytong/SCNet), the work of Weinan Tong and others. [NOTICE.md](NOTICE.md) shows what Stemless uses from others, with all licenses.

Stemless has the [MIT license](LICENSE). It is a private project. Teenage Engineering did not make it. Some goofball did.
