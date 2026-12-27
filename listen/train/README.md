# How the small networks are made

`../nets.js` has the numbers of nine small networks: the drums, the bass, the melody, the chords, the start of the bar, the usual beats, the start of a chord, the singer, and new syllables in a held note. They learned from made-up music only. No real song is in it. The last one learned a second time, from 40 recordings of people who sing alone.

You need Python with numpy, scipy, jax and pyworld, and the programs fluidsynth (with the sound fonts FluidR3 and TimGM6mb), ffmpeg and espeak-ng.

```sh
sh ../build.sh test              # makes ../notes.so, the networks of notes.c as a library
python3 voice.py                 # the syllables that the made-up singers use
python3 gen.py 0 1660            # songs with instruments; each one is in train/N.npz
python3 genvoice.py 10000 10800  # songs in which somebody sings
python3 prep.py                  # all of it in one file, /tmp/prep.npz
STEPS=30000 python3 train.py drums bass chords
python3 phase.py                 # where the bar starts
python3 pattern.py               # how beats usually look
python3 hits.py                  # when the chords start
```

## The singer, the melody and the bass

A singer in a full mix is harder to hear than an instrument, so there is a network only for this. It sees the spectrum of the middle of the stereo sound, and how wide each part of it is. Its training music is nearer to real recordings: voices that come from real people, a synthesizer, stereo, a room, compression, and recordings that are a little out of tune.

For this, you also need the programs flite and pico2wave, the sound font MuseScore General, the Python package pysinsy, and the test files of the source package of Basic Pitch.

```sh
gcc -O3 -march=native -ffast-math -shared -fPIC -o part.so part.c -lm
VOCADITO=.../basic_pitch-0.4.0/tests/resources python3 voices.py
python3 live.py 0 4400           # each piece is in live/N.npz. You can run several at the same time
SUNG=.3 python3 live.py 5000 5800
python3 pack.py                  # all of it in one long file
python3 vnet.py 4000             # the singer: vnet.npz
python3 melprep.py vnet.npz mel.npz
python3 melnet.py mel.npz melnet.npz       # it chooses the melody from what the other networks hear
python3 prep2.py prep2.npz       # the same music for the bass
DROP=.15 HE=48 STEPS=26000 python3 small.py /tmp/prep.npz prep2.npz nets.npz nets.npz bass      # the bass learns again, and now it also sees how loud the low bands are
python3 exportnets.py nets.npz melnet.npz vnet.npz      # writes ../nets.js; then run ../build.sh
```

## Held notes

If a singer holds a note, the other networks often start it again, because most notes are short. So one more network looks only at this question: does he still hold the note, or does a new syllable start at the same height? Right before a new syllable, nearly all overtones get softer for a moment. The network has only 2,002 numbers, and it needs the files of the last section.

```sh
python3 hold.py 20000 20320 a.npz; python3 hold.py 20320 20640 b.npz      # singers who hold notes for a long time, with soft consonants
python3 holdnet.py hold.npz a.npz b.npz
python3 exporthold.py hold.npz           # adds it to ../nets.js. Do this again after each exportnets.py
```

Made-up singers have soft consonants, and real ones do not. So the network learns once more from real singers. [Vocadito](https://zenodo.org/record/5578807) has 40 short songs without music, and for each one the notes that two trained people wrote down. `singers.cjs` puts made-up music around them, with a room, an echo, a second voice and a limiter. `holdreal.cjs` takes only the moments where both people agree. First it shows how well the network does with songs that it does not know, and then it learns from all of them.

```sh
clang --target=wasm32 -Os -msimd128 -ffast-math -nostdlib -fno-builtin-memset -fno-builtin-memcpy -fvisibility=hidden -Wl,--no-entry -Wl,--export-dynamic -Wl,--strip-all -Wl,-z,stack-size=65536 -Wl,--export=__heap_base -o learn.wasm learn.c
node holdreal.cjs vocadito.zip           # about half an hour. It writes the numbers into ../nets.js
```

For songs that the network does not know, it is right in this many of all pairs of a new syllable and a held note:

| | only made-up singers | and real singers |
|---|---|---|
| the voice alone | 94.0 % | 96.7 % |
| with music | 88.5 % | 92.9 % |
| with music and effects | 86.0 % | 91.7 % |
| the same, and the voice is 5 dB softer | 80.7 % | 87.7 % |

## The microphone of one sound

`../../web/ear.js` listens to one voice alone, so it needs only one very small network. This one hears where each syllable starts. The other parts of it, for example the pitch and the rhythm, are normal programs without training.

```sh
python3 mic.py 0 2600 mic/train train    # made-up melodies through the microphone of a phone. VOICES is the folder with the voices
python3 mic.py 0 220 mic/test test       # the same with other voices
node micfeats.cjs mic/train 0 2600 trainfeats
node micfeats.cjs mic/test 0 220 testfeats
python3 micnet.py trainfeats testfeats net.npz
python3 exportmic.py net.npz             # writes the network into ../../web/ear.js
```

## Tests

`songs.py 0 40 data`, `songs_voice.py`, `songs_long.py`, `songs_live.py 0 12` and `songs_held.py 0 8` make the test songs. Other voices sing in them. In the songs of `songs_live.py`, the singer changes some notes each time, as a real one does.

`../test/evalsong.cjs`, `../test/evallong.cjs 200 201 202 203 204 205 206 207` and `../test/tune.cjs` compare the finished songs with the truth, and `../test/melody.cjs 300 301 302 303 304 305 306 307 308 309 310 311` does this for the melody alone. `../test/held.cjs 400 401 402 403 404 405 406 407` counts how many held notes stay whole.
