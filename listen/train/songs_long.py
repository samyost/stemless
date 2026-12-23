"""Long test songs: a verse and a chorus (8 bars each) that come back. The notes come from two songs of songs.py, and in half of them a voice sings. python3 songs_long.py: writes data/2NN.mp3 and .json"""
import songs, voice, numpy as np, pickle, json, subprocess, os
HERE = os.path.dirname(os.path.abspath(__file__)); lib = pickle.load(open(HERE + '/voice/test.pkl', 'rb')); V = list(lib); FORM = ['AABABCBB', 'ABABCB', 'AABBABB', 'ABACABB']
for i in range(200, 208):
    a, b, c = songs.make(i), songs.make(i + 8 * 20), songs.make(i + 8 * 40); r = np.random.default_rng(i); form = FORM[i % 4]; s = dict(a); s.update({k: [] for k in ('bass', 'chords', 'mel', 'drums', 'extra')}); s['bars'] = 8 * len(form)
    for n, f in enumerate(form):
        q = dict(A=a, B=b, C=c)[f]; at = lambda t: 64 <= t < 192
        for k in ('bass', 'chords', 'mel'): s[k] += [[e[0] - 64 + 128 * n, *e[1:]] for e in q[k] if at(e[0])]
        s['drums'] += [[t - 64 + 128 * n, d] for t, d in q['drums'] if at(t)]; s['extra'] += [[k, t - 64 + 128 * n, l, p] for k, t, l, p in q['extra'] if at(t)]
    sung = i % 2; o = f'/tmp/sl_{i}'; m = s['mel']; back = dict(s); 
    if sung: back['mel'] = []
    songs.render(back, o, mp3=False); x = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', o + '.wav', '-ar', '44100', '-ac', '2', '-f', 'f32le', '-'], capture_output=True).stdout, np.float32).reshape(-1, 2).copy(); os.remove(o + '.wav')
    if sung:
        vo = V[(i // 2) % len(V)]; high = '+f' in vo or 'Annie' in vo; shift = 12 * round(((67 if high else 55) - np.median([p for *_, p in m])) / 12); m = [[t, l, p + shift] for t, l, p in m]; s['mel'] = m; s['voice'] = vo; st = 60 / s['bpm'] / 4; T = lambda q: s['lead'] + q * st; n = len(x) // 2
        y = voice.finish(r, voice.sing(r, lib[vo], [tuple(q) for q in m], T, n), 4 * st); y = voice.resample_poly(y, 2, 1)[:len(x)]; y = np.pad(y, (0, len(x) - len(y))); on = np.convolve(np.abs(y) > .1 * np.abs(y).max(), np.ones(4001), 'same') > 0; x = x + (y * np.sqrt((x[on] ** 2).mean()) / np.sqrt((y[on] ** 2).mean()) * 10 ** (r.uniform(-2, 2) / 20))[:, None]
    x = x / np.abs(x).max() * .9; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', '44100', '-ac', '2', '-i', '-', '-af', 'acompressor=threshold=-14dB:ratio=2.5:attack=8:release=90:makeup=2,alimiter=limit=.95', '-b:a', '160k', f'{HERE}/data/{i:03d}.mp3'], input=x.astype(np.float32).tobytes(), check=True); json.dump(s, open(f'{HERE}/data/{i:03d}.json', 'w')); print(i, s['style'], round(s['bpm'], 1), form, 'sung' if sung else 'played', f"{len(x) / 44100:.0f} s", flush=True)
