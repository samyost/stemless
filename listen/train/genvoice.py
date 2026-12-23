"""Training music in which somebody sings. python3 genvoice.py FROM TO: writes train/N.npz for N from 10000. Every 11th piece has voices that the others do not have, for the test."""
from gen import *
import voice, pickle, functools
@functools.lru_cache(2)
def lib(test): return pickle.load(open(f"{HERE}/voice/{'test' if test else 'train'}.pkl", 'rb'))
HIGH = ('+f', 'steph', 'Annie')
def vocal(r, song, lo):
    """phrases of short notes with many repeated notes and small steps, and with time to breathe"""
    n = song['bars'] * 16; key = song['key']; scale = [0, 2, 4, 5, 7, 9, 11] if song['mode'] == 'maj' else [0, 2, 3, 5, 7, 8, 10]; five = [0, 2, 4, 7, 9] if song['mode'] == 'maj' else [0, 3, 5, 7, 10]
    if r.random() < .4: scale = five
    width = int(r.integers(8, 17)); sc = [q for q in range(lo, lo + width + 1) if (q - key) % 12 in scale]; TY = lambda s: next((TYPE[NAMES[t]] if NAMES[t] != 'one' else (0,), root) for a, l, root, t in song['chords'] if a <= s < a + l)
    kinds = [(2, 2, 2, 1, 1, 4), (2, 2, 4, 2, 3), (1, 1, 1, 2, 2), (4, 4, 2, 6, 8), (3, 3, 2, 2, 4), (2, 2, 2, 2, 4, 6), (1, 2, 1, 2, 3)]; dens = kinds[int(r.integers(len(kinds)))]; move = [-2, -1, -1, -1, 0, 0, 0, 0, 1, 1, 1, 2, 3, -3]; plen = int(r.choice([1, 2, 2, 2, 4])) * 16
    def phrase():
        k = int(r.choice([0, 0, 1, 2, 2, 3, 4, 6])); stop = plen - int(r.choice([0, 2, 3, 4, 6, 8])); at = int(r.integers(len(sc))); o = []
        while k < stop:
            l = min(int(r.choice(dens)), stop - k); at = int(np.clip(at + r.choice(move), 0, len(sc) - 1)); o.append((k, l, at)); k += l
            if r.random() < .13: k += int(r.choice([1, 2, 2, 4]))
        if o and r.random() < .5: k, l, a = o[-1]; o[-1] = (k, min(plen - k, l + int(r.choice([2, 4, 6]))), a)
        return o
    A, B = phrase(), phrase(); form = str(r.choice(['AAAAAAAAAAAA', 'AABAABAABAAB', 'ABABABABABAB', 'AAABAAABAAAB'])); song['mel'] = []; m = []; empty = r.random() < .5
    for i in range(n // plen):
        if empty and i == 0 or r.random() < .07: continue
        for k, l, a in A if form[i] == 'A' else B:
            s0 = i * plen + k; q = sc[a]; ct, root = TY(s0); ct = [(root + x) % 12 for x in ct]
            if r.random() < .06: q = sc[int(np.clip(a + r.choice([-1, 1]), 0, len(sc) - 1))]
            if k % 4 == 0 and l > 1 and q % 12 not in ct and r.random() < .6: near = [z for z in sc if z % 12 in ct]; q = min(near, key=lambda z: abs(z - q)) if near else q
            m.append((s0, l, q))
    return m
def make(i):
    r = np.random.default_rng(70000 + i); song = compose(r); q = lib(i % 11 == 5); vo = str(r.choice(list(q))); high = any(h in vo for h in HIGH); played = song['mel']; m = vocal(r, song, int(r.integers(54, 66)) if high else int(r.integers(43, 57)))
    if r.random() < .72: song['mel'] = []                         # in some songs, an instrument plays too, more softly
    else: busy = {s + k for s, l, _ in m for k in range(l)}; song['mel'] = [x for x in played if x[0] not in busy] if r.random() < .6 else played; song['vol']['mel'] = float(r.uniform(40, 66))
    st = 60 / song['bpm'] / 4; T = lambda s: song['lead'] + (s + (song['swing'] if s % 2 else 0)) * st; level = 10 ** (r.normal(-.5, 3) / 20); second = r.random() < .2; third = int(r.choice([3, 4, -5, -4, 12, -12])); twice = r.random() < .25
    def add(x):
        n = len(x) // 2; y = voice.sing(r, q[vo], m, T, n) if m else np.zeros(n, np.float32)
        if twice and m: y = y + .7 * voice.sing(r, q[vo], m, T, n)
        if second and m: y = y + 10 ** (r.uniform(-14, -7) / 20) * voice.sing(r, q[vo], [(s, l, p + third) for s, l, p in m], T, n)
        y = voice.finish(r, y, 4 * st); y = np.repeat(y, 2)[:len(x)]; y = lfilter(*butter(4, 10000 / 22050), y); y = np.pad(y, (0, len(x) - len(y))); on = np.abs(y) > .1 * (np.abs(y).max() + 1e-9); on = np.convolve(on, np.ones(4001), 'same') > 0 if on.any() else on
        if not on.any(): return x
        a = np.sqrt((x[on] ** 2).mean()); b = np.sqrt((y[on] ** 2).mean()); return x + (y * a / (b + 1e-9) * level)[:, None].astype(np.float32)
    x = render(song, r, add); song['mel'] = m; return song, x
if __name__ == '__main__':
    a, b = map(int, sys.argv[1:3]); D = sys.argv[3] if len(sys.argv) > 3 else 'train'; os.makedirs(f'{HERE}/{D}', exist_ok=True)
    for i in range(a, b):
        song, x = make(i); mid = x.mean(1); st = 60 / song['bpm'] / 4; n = song['bars'] * 16; T = song['lead'] + (np.arange(n) + song['swing'] * (np.arange(n) % 2)) * st; side = (x[:, 0] - x[:, 1]) / 2
        E = bands(mid); A, O = notes(mid); q = truth(song); np.savez_compressed(f'{HERE}/{D}/{i:05d}.npz', E=E.astype(np.float16), S=bands(side).astype(np.float16), A=(A * 255).astype(np.uint8), O=(O * 255).astype(np.uint8), T=T.astype(np.float32), bpm=song['bpm'], swing=song['swing'], **q)
        if '--keep' in sys.argv: x.astype(np.float32).tofile(f'{HERE}/{D}/{i:05d}.f32'); json.dump(song, open(f'{HERE}/{D}/{i:05d}.json', 'w'))
    print('made', a, b)
