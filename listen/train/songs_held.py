"""Test songs in which the singer holds many notes, and also sings many syllables at the same height. The voices were not used for the training. python3 songs_held.py FROM TO: writes data/4NN.mp3 and .json, for ../test/held.cjs"""
import sys, hold, songs_live as live_
live_.vocal = hold.vocal; live_.sing = lambda r, syl, notes, T, n: hold.sing(r, syl, notes, T, n, merge=False)
for i in range(*map(int, sys.argv[1:3])): live_.write(i, 400)
