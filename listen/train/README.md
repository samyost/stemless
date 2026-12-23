# How the small networks are made

`../nets.js` has the numbers of seven small networks: the drums, the bass, the melody, the chords, the start of the bar, the usual beats and the start of a chord. They learned from made-up music only. No real song is in it.

You need Python with numpy, scipy, jax and pyworld, and the programs fluidsynth (with the sound fonts FluidR3 and TimGM6mb), ffmpeg and espeak-ng.

```sh
sh ../build.sh test              # makes ../notes.so, the note network as a library
python3 voice.py                 # the syllables that the made-up singers use
python3 gen.py 0 1660            # songs with instruments; each one is in train/N.npz
python3 genvoice.py 10000 10800  # songs in which somebody sings
python3 prep.py                  # all of it in one file, /tmp/prep.npz
STEPS=30000 python3 train.py     # drums, bass, melody and chords
python3 phase.py                 # where the bar starts
python3 pattern.py               # how beats usually look
python3 hits.py                  # when the chords start
python3 exportnets.py            # writes ../nets.js; then run ../build.sh
```

`songs.py 0 40 data`, `songs_voice.py` and `songs_long.py` make the test songs. They come from another program than the training music, and other voices sing. `../test/evalsong.cjs`, `../test/evallong.cjs 200 201 202 203 204 205 206 207` and `../test/tune.cjs` compare the finished songs with the truth.
