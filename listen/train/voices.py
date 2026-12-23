"""More voices for the training music: words from the speech programs flite (voices made from recordings of real people) and pico, and pieces of two real singers (Vocadito, CC BY 4.0, in the test files of Basic Pitch).
WORLD takes them apart, and voice.sing puts them together again with other notes and lengths."""
import numpy as np, subprocess, os, sys, pickle, tempfile, pyworld as pw
import voice
from scipy.signal import resample_poly
HERE = os.path.dirname(os.path.abspath(__file__)); SR = 22050
MORE = 'hello again never ever after water summer winter little moment memory silence heaven under over only open window shadow follow tomorrow yesterday believe forever remember together lonely baby honey money body happy crazy lady maybe angel river mirror danger stranger'.split()
def wav(f): return np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True).stdout, np.float32).astype(np.float64)
def speak(v, word):
    kind, name = v.split(':'); f = tempfile.mktemp('.wav')
    try:
        if kind == 'flite': subprocess.run(['flite', '-voice', name, '--setf', 'duration_stretch=1.35', '-t', word, '-o', f], capture_output=True)
        else: subprocess.run(['pico2wave', '-l', name, '-w', f, f'<speed level="70">{word}</speed>'], capture_output=True)
        x = wav(f); on = np.flatnonzero(np.abs(x) > .004 * max(1e-9, np.abs(x).max()) + .002); return x[max(0, on[0] - 200):on[-1] + 400] if len(on) else x
    finally: os.path.exists(f) and os.remove(f)
def band(s):                                 # speech at 16 kHz has nothing above 8 kHz: the highest part goes on, but softer and as noise
    n = s['sp'].shape[1]; k = int(n * 7300 / (SR / 2)); m = s['sp'][:, k - 12:k].mean(1, keepdims=True); d = np.arange(n - k) / (n - k); s['sp'][:, k:] = m - 1.2 - 3.5 * d; s['ap'][:, k:] = np.maximum(s['ap'][:, k:], .75); return s
def singer(f, lo=3):
    """the notes of a real singer as syllables: parts with a voice, cut where it gets soft or the note changes"""
    x = wav(f); f0, t = pw.harvest(x, SR, f0_floor=75, f0_ceil=1000, frame_period=voice.MS); f0 = pw.stonemask(x, f0, t, SR); sp = pw.cheaptrick(x, f0, t, SR); ap = pw.d4c(x, f0, t, SR); e = sp.sum(1); v = f0 > 0; m = np.where(v, 69 + 12 * np.log2(np.maximum(f0, 1) / 440), 0); o = []; s = np.convolve(np.pad(m, 8, 'edge'), np.ones(17) / 17, 'valid')
    cut = [0] + [i for i in range(1, len(v)) if v[i] != v[i - 1] or v[i] and abs(s[i] - s[max(0, i - 12)]) > .75 and abs(s[i] - s[max(0, i - 11)]) <= .75] + [len(v)]
    for a, b in zip(cut, cut[1:]):
        if b - a < 24 or not v[a:b].all(): continue
        w0 = max(0, a - 20); core = e[a:b]; hot = np.flatnonzero(core > .3 * core.max()); on, off = a + hot[0] - w0, a + hot[-1] + 1 - w0
        if off - on >= 16: o.append(dict(sp=np.log(sp[w0:b + 10] + 1e-12).astype(np.float32), ap=ap[w0:b + 10].astype(np.float32), v=v[w0:b + 10], on=int(on), off=int(off), top=float(np.sqrt(e[w0 + on:w0 + off].mean()))))
    return o
def pack(l): return [dict(s, sp=s['sp'].astype(np.float16), ap=s['ap'].astype(np.float16)) for s in l]
VD = os.environ.get('VOCADITO', '.') + '/vocadito_%d.wav'       # from tests/resources of the source package of Basic Pitch
def make(names, f):
    lib = {}
    for v in names:
        if v.startswith('real:'): lib[v] = pack(singer(VD % int(v[5:])))
        else: s = [voice.syllable(speak(v, w)) for w in voice.WORDS + MORE]; lib[v] = pack([band(q) for q in s if q])
        print(v, len(lib[v]), flush=True)
    pickle.dump(lib, open(f, 'wb')); return lib
TRAIN = ['flite:rms', 'flite:awb', 'flite:kal16', 'pico:en-US', 'pico:en-GB', 'pico:de-DE', 'pico:es-ES', 'real:10']; TEST = ['flite:slt', 'pico:fr-FR', 'pico:it-IT', 'real:14']
if __name__ == '__main__':
    make(TRAIN, HERE + '/train2.pkl'); make(TEST, HERE + '/test2.pkl')
    for k in ('train', 'test'): a = pickle.load(open(f'{HERE}/voice/{k}.pkl', 'rb')); pickle.dump({v: pack(l) for v, l in a.items()}, open(f'{HERE}/voice/{k}16.pkl', 'wb'))       # the voices of voice.py, half as large
