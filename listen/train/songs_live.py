"""Long test songs like real ones: a start without a voice, verses in which the singer changes some notes each time, a chorus, and voices that were not used for the training. python3 songs_live.py FROM TO: writes data/3NN.mp3 and .json"""
import sys, json, subprocess
from live import *
FORM = ['iAABAABcB', 'iABABcBB', 'AABcAABB', 'iAaBAaBcBB', 'iABAcBAB', 'AaBAaBcB']      # i, c: an instrument plays; A, a: verses; B: the chorus. Each letter: 8 bars, i: 4 bars
def vary(r, m, key, mode, much):
    sc = [0, 2, 4, 5, 7, 9, 11] if mode == 'maj' else [0, 2, 3, 5, 7, 8, 10]; o = []; busy = lambda s: any(a <= s < a + l for a, l, _ in m)
    for s, l, p in m:
        if r.random() >= much: o.append((s, l, p)); continue
        k = r.random()
        if k < .22: continue
        if k < .5 and l >= 2: h = l // 2; q = p + int(r.choice([0, 0, 2, -2, 1, -1, 3])); q = q if (q - key) % 12 in sc else p; o += [(s, h, p), (s + h, l - h, q)]; continue
        if k < .75: d = int(r.choice([-1, 1])); s2, l2 = (s - 1, l + 1) if d < 0 and s > 0 and not busy(s - 1) else (s + 1, l - 1) if l > 1 else (s, l); o.append((s2, l2, p)); continue
        q = p + int(r.choice([-4, -3, -2, -1, 1, 2, 3, 4])); o.append((s, l, q if (q - key) % 12 in sc else p))
    return sorted(o)
def song_of(i):
    r = np.random.default_rng(900000 + i); base = compose(r); form = FORM[i % len(FORM)]; kinds = {}; q = lib(True); names = list(q); vo = names[i % len(names)]; high = any(h in vo for h in HIGH); lo = int(r.integers(55, 63)) if high else int(r.integers(45, 55)); base['swing'] = 0.; base['bpm'] = float(np.clip(base['bpm'], 78, 150)); out = dict(base, bass=[], chords=[], mel=[], drums=[], extra=[]); at = 0; sung = []; inst = []; seen = {}
    for c in form:
        k = 'A' if c in 'Aai' else c
        if k not in kinds:
            while True:
                s = compose(r)
                if s['mode'] == base['mode'] and s['bass'] and s['drums'] and any(e[0] in ('ch', 'ch2') for e in s['extra']): break
            d = (base['key'] - s['key'] + 6) % 12 - 6; s['bass'] = [(a, l, p + d) for a, l, p in s['bass']]; s['mel'] = [(a, l, p + d) for a, l, p in s['mel']]; s['chords'] = [(a, l, (p + d) % 12, t) for a, l, p, t in s['chords']]; s['extra'] = [(n_, a, l, [p + d for p in ps]) for n_, a, l, ps in s['extra']]; s['key'] = base['key']; kinds[k] = [s, None]
        s = kinds[k][0]; bars = 4 if c == 'i' else 8; n = bars * 16; put = lambda ev, j: [(*e[:j], e[j] + at, *e[j + 1:]) for e in ev if e[j] < n]
        out['bass'] += put(s['bass'], 0); out['chords'] += put(s['chords'], 0); out['drums'] += put(s['drums'], 0); out['extra'] += put(s['extra'], 1)
        if c in 'ic': inst += put(s['mel'], 0)
        else:
            if kinds[k][1] is None: z = dict(s, bars=8); kinds[k][1] = vocal(r, z, lo + (2 if c == 'B' else 0))
            m = vary(r, kinds[k][1], base['key'], base['mode'], (.3 if c in 'Aa' else .12) if seen.get(k) else 0); seen[k] = 1; sung += [(a + at, l, p) for a, l, p in m if a < n]
        at += n
    out['bars'] = at // 16; out['mel'] = inst; return r, out, sorted(sung), vo, q, form
def write(i, first=300):
    r, song, m, vo, q, form = song_of(i); st = 60 / song['bpm'] / 4; T = lambda s: song['lead'] + s * st; n = int((T(song['bars'] * 16) + 1.2) * SR); lead = song['mel']; skip = [k for k in ('bass', 'ch', 'ch2', 'ar', 'mel') if r.random() < .35]; A, B = instruments(song, r, skip); fit = lambda x: x[:n] if len(x) >= n else np.pad(x, ((0, n - len(x)), (0, 0))); stems = {'tones': fit(A)} if A is not None else {}; base = rms(stems['tones']) if stems else .05
    for k in skip:
        y = synth(song, r, k, T, n)
        if y is not None: on = np.abs(y).max(1) > .02 * np.abs(y).max(); stems[k] = y * base * .8 / rms(y, on) * db((song['vol'][k] - 75) * .28)
    dr = B if B is not None else beatbox(song, r, T, n); dr = fit(dr); stems['drums'] = dr * rms(sum(stems.values())) / rms(dr) * db(r.normal(-2, 3)); y, times = sing(r, q[vo], m, T, n); vox = studio(r, y, 4 * st, [sing(r, q[vo], m, T, n)[0] / rms(y, np.abs(y) > 1e-3) for _ in range(2)] if r.random() < .3 else None); x = mix(r, song, stems, vox, T, times); x = x / np.abs(x).max() * .9
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-ar', '44100', '-b:a', '192k', f'{HERE}/data/{first + i}.mp3'], input=x.astype(np.float32).tobytes(), check=True); s = dict(style='live', bpm=song['bpm'], bars=song['bars'], lead=song['lead'], key=int(song['key']), mode=song['mode'], voice=vo, form=form, bass=[[int(v) for v in e] for e in song['bass']], mel=sorted([[int(v) for v in e] for e in list(m) + list(lead)]), sung=[[int(v) for v in e] for e in m], chords=[[int(a_), int(l), int(p), {0: 'sus2', 1: 'sus2', 2: 'sus2', 3: 'sus2', 4: 'maj', 5: 'min', 6: 'maj7', 7: 'min7', 8: 'maj', 9: 'maj', 10: 'min', 11: 'min'}[t]] for a_, l, p, t in song['chords']], drums=[[int(a_), {'o': 'h', 'r': 'h'}.get(d, d)] for a_, d in song['drums'] if d in 'kschor'], extra=[[k, int(a_), int(l), [int(p) for p in ps]] for k, a_, l, ps in song['extra']]); json.dump(s, open(f'{HERE}/data/{first + i}.json', 'w')); print(first + i, form, vo, round(s['bpm'], 1), 'bars', s['bars'], 'notes in each bar', round(len(s['mel']) / s['bars'], 2), flush=True)
if __name__ == '__main__':
    for i in range(*map(int, sys.argv[1:3])): write(i)
