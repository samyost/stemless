"""A recording for the tests: 24 bars of the song "With drums", played by the synth itself. python3 test/recording.py FILE"""
import sys, os, json, wave; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from h import *
def make(f='/tmp/stemless_recording.wav', bars=24, n=1):
    name, p, g, x = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'starts.json')))[n]; c = Core(); c.load(p, g, x.get('m'), x.get('r', [0] * 4)); quiet = c.run(.35); c.btn(PLAY, 1); a = c.run(bars * 240 / g[0]); y = np.concatenate([quiet, a]); y = y / np.abs(y).max() * .9
    w = wave.open(f, 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); w.writeframes((y * 32767).astype('<i2').tobytes()); w.close(); return f, g[0], c.loops()
if __name__ == '__main__': f, bpm, l = make(*sys.argv[1:2]); print(f, bpm, l)
