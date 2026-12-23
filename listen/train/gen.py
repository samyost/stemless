"""Training music: made-up songs with known notes, with many different instruments, drum sounds, mixes and tempos. Nothing here comes from a real song.
python3 gen.py FROM TO: writes train/N.npz with what the page also computes (the energy in 36 bands, and the note network's output), and the truth for each sixteenth note."""
import numpy as np, subprocess, os, sys, struct, json, ctypes, tempfile
from scipy.signal import lfilter, butter
HERE = os.path.dirname(os.path.abspath(__file__)); SF = '/usr/share/sounds/sf2/FluidR3_GM.sf2'; SF2 = '/usr/share/sounds/sf2/TimGM6mb.sf2'; SR = 22050
TYPE = {'maj': (0, 4, 7), 'min': (0, 3, 7), 'maj7': (0, 4, 7, 11), 'min7': (0, 3, 7, 10), '7': (0, 4, 7, 10), 'sus4': (0, 5, 7), 'sus2': (0, 2, 7), '5': (0, 7), 'maj9': (0, 4, 7, 11, 14), 'min9': (0, 3, 7, 10, 14), 'dim7': (0, 3, 6, 9)}
NAMES = ['one', '5', 'sus2', 'sus4', 'maj', 'min', 'maj7', 'min7', '7', 'maj9', 'min9', 'dim7']      # the order of the chords in Stemless
PROG = {'maj': ['I V vi IV', 'I vi IV V', 'vi IV I V', 'I IV vi V', 'I iii IV V', 'ii V I vi', 'I IV I V', 'I ii IV V', 'I I IV IV', 'IV I V vi', 'I bVII IV I'], 'min': ['i VI III VII', 'i VII VI V', 'i iv VII III', 'i VI iv V', 'i III VII iv', 'i VII VI VII', 'i iv i v', 'i i VI VII', 'i i i i', 'VI VII i i', 'i v VI iv', 'i VI VII i']}
DEG = {'I': (0, 'maj'), 'ii': (2, 'min'), 'iii': (4, 'min'), 'IV': (5, 'maj'), 'V': (7, 'maj'), 'vi': (9, 'min'), 'bVII': (10, 'maj'), 'i': (0, 'min'), 'III': (3, 'maj'), 'iv': (5, 'min'), 'v': (7, 'min'), 'VI': (8, 'maj'), 'VII': (10, 'maj')}
BEATS = ['k...s...k...s...', 'k...s...k.k.s...', 'k.k.s...k.k.s...', 'k...s..k..k.s...', 'k..ks.....k.s...', 'k..ks..k..k.s..k', 'k...k...k...k...', 'k...b...k...b...', 'k.......s.......', 'k.....k.s.......', 'k.k.....s.k.....', 'k..k..k.s...k...', 'k...s..sk.k.s..s', 'k.kks..k..kks...', 'k...s.k...k.s...', 'k..k..b...k.b...', 'k.s.k.s.k.s.k.s.', 'k...s...k..ks...', '....s.......s...', 'k.......k.......', 'k..k....s..k..k.', 'kkk.s.k.kkk.s.k.']
HATS = ['h.h.h.h.h.h.h.h.', 'hhhhhhhhhhhhhhhh', '..o...o...o...o.', 'h...h...h...h...', 'h.hhh.hhh.hhh.hh', 'h.h.h.hhh.h.h.h.', '..h...h...h...h.', '................', 'h.h.h.o.h.h.h.o.', 'h..hh..hh..hh..h', 'hh.hhh.hhh.hhh.h', 'r...r...r...r...', 'r.r.r.r.r.r.r.r.']
BASSR = ['x...............', 'x.......x.......', 'x...x...x...x...', 'x.x.x.x.x.x.x.x.', 'xxxxxxxxxxxxxxxx', 'x..x..x.x..x..x.', 'x...x.x.x...x.x.', 'x.....x.x.......', '..x...x...x...x.', 'x..x..x...x..x..', 'x..x....x.x..x..', 'x.xx..x...x..x.x', 'x..xx..xx..xx.x.', '..xx..xx..xx..xx', 'x.......x.x.....', 'x..x......x.....', 'x.....x...x..x..']
CHR = ['x...............', 'x...............', 'x.......x.......', 'x...x...x...x...', 'x..x..x.x..x..x.', '..x...x...x...x.', 'x.x.x.x.x.x.x.x.', '...x..x....x..x.', 'x..x..x.........', 'x...x..x..x.x...']
FAM = dict(bass=[32, 33, 34, 35, 36, 37, 38, 39, 38, 39, 87, 81, 58, 43, 42], pad=[48, 49, 50, 51, 52, 88, 89, 90, 91, 92, 93, 94, 95, 16, 17, 18, 19, 20, 21, 61, 62, 63], hit=[0, 1, 2, 3, 4, 5, 6, 7, 8, 24, 25, 26, 27, 28, 29, 30, 10, 12, 46, 45, 11, 15], lead=[80, 81, 82, 83, 84, 85, 86, 87, 53, 54, 52, 85, 40, 41, 42, 56, 57, 59, 60, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 78, 79, 0, 4, 11, 26, 27, 29, 30, 22, 21, 53, 54, 53])
low = lambda pc, base: base + (pc - base) % 12
def compose(r):
    bpm = float(np.clip(np.exp(r.normal(np.log(112), .22)), 62, 178)); mode = str(r.choice(['maj', 'min'], p=[.42, .58])); key = int(r.integers(12)); scale = [0, 2, 4, 5, 7, 9, 11] if mode == 'maj' else [0, 2, 3, 5, 7, 8, 10]; bars = 12; n = bars * 16
    song = dict(bpm=bpm, key=key, mode=mode, bars=bars, bass=[], chords=[], mel=[], drums=[], extra=[], swing=float(r.choice([0, 0, 0, .12, .22])))
    half = int(r.choice([16, 16, 16, 8, 32])); prog = str(r.choice(PROG[mode])).split(); kind = float(r.random()); seq = []
    rich = {'maj': ['maj', 'maj', 'maj', 'maj7', 'sus2', 'sus4', '5', 'maj9'], 'min': ['min', 'min', 'min', 'min7', 'sus4', '5', 'min9'], }
    pick = {d: str(r.choice(rich[DEG[d][1]])) if kind > .45 else DEG[d][1] for d in set(prog)}
    if r.random() < .25: pick = {d: ('7' if d == 'V' else t) for d, t in pick.items()}
    for i in range(n // half): d = prog[i % len(prog)]; seq.append(((key + DEG[d][0]) % 12, pick[d]))
    has = dict(bass=r.random() < .93, ch=r.random() < .9, mel=r.random() < .85, ar=r.random() < .4, dr=r.random() < .92, ch2=r.random() < .35)
    # chords
    cbase = int(r.integers(48, 60)); cr = [str(r.choice(CHR)) for _ in range(2)]; c2 = int(r.integers(55, 70))
    for i, (root, t) in enumerate(seq):
        s0 = i * half; song['chords'].append((s0, half, root, NAMES.index(t))); tones = TYPE[t]; inv = sorted(low((root + x) % 12, cbase) for x in tones) if r.random() < .8 else [low(root, cbase) + x for x in tones]
        for name, base, rr in (('ch', None, cr[0]), ('ch2', c2, cr[1])):
            if not has[name]: continue
            ns = inv if base is None else sorted(low((root + x) % 12, base) for x in tones); on = [k for k in range(half) if rr[(s0 + k) % 16] == 'x'] or [0]
            for a, k in enumerate(on): e = on[a + 1] if a + 1 < len(on) else half; song['extra'].append((name, s0 + k, e - k, ns))
        if has['ar']: ab = 60 + 12 * int(r.integers(0, 2)); ns = [low((root + x) % 12, ab) for x in tones]; st = 1 if bpm < 105 and i % 2 else 2; [song['extra'].append(('ar', s0 + k, st, [ns[(k // st) % len(ns)]])) for k in range(0, half, st)]
    # bass
    if has['bass']:
        pat = [str(r.choice(BASSR)) for _ in range(2)]; b0 = int(r.integers(26, 36)); octv = r.random() < .3; walk = r.random() < .5; stac = r.random() < .3; rootonly = r.random() < .3
        for i, (root, t) in enumerate(seq):
            s0 = i * half; on = [k for k in range(half) if pat[(s0 + k) // 16 % 2][(s0 + k) % 16] == 'x'] or [0]; p0 = low(root, b0); p = p0
            for a, k in enumerate(on):
                e = on[a + 1] if a + 1 < len(on) else half; p = p0
                if not rootonly:
                    if octv and a % 2: p = p0 + 12
                    elif walk and k and r.random() < .3: p = p0 + int(r.choice([7, 7, 5, TYPE[t][1], 12, -2 if mode == 'min' else 2, 10]))
                song['bass'].append((s0 + k, 1 if stac else min(e - k, 16), p))
    # melody: a phrase that comes back
    if has['mel']:
        plen = int(r.choice([1, 2, 2, 4])) * 16; m0 = int(r.integers(57, 74)); on = []; k = int(r.choice([0, 0, 2, 4, 6])); dens = [(4, 4, 8, 2), (2, 1, 3, 4), (2, 3, 4, 6), (2, 2, 3, 4), (1, 2, 2, 4), (8, 6, 4, 16)][int(r.integers(6))]
        while k < plen: l = int(r.choice(dens)); on.append((k, min(l, plen - k))); k += l + int(r.choice([0, 0, 0, 0, 2, 4]))
        sc = [q for q in range(m0, m0 + 17) if (q - key) % 12 in scale]; at = len(sc) // 2; ph = []
        for k, l in on: at = int(np.clip(at + r.choice([-2, -1, -1, 0, 0, 1, 1, 2, 3, -3]), 0, len(sc) - 1)); ph.append((k, l, at))
        first = int(r.choice([0, 0, 1])) if n // plen > 2 else 0; stac = r.random() < .25
        for rep in range(first, n // plen):
            if r.random() < .1: continue
            for k, l, a in ph:
                s0 = rep * plen + k; root, t = seq[s0 // half]; ct = [(root + x) % 12 for x in TYPE[t]]; q = sc[a]
                if k % 4 == 0 and q % 12 not in ct and r.random() < .8: near = [z for z in sc if z % 12 in ct]; q = min(near, key=lambda z: abs(z - q)) if near else q
                song['mel'].append((s0, 1 if stac else l, q))
    # drums
    if has['dr']:
        a = [str(r.choice(BEATS))] * 2; h = str(r.choice(HATS)); clap = r.random() < .3
        if r.random() < .4: a[1] = str(r.choice(BEATS))
        for b in range(bars):
            fill = b % 4 == 3 and r.random() < .3; crash = b % 4 == 0 and r.random() < .3
            for k in range(16):
                s0 = b * 16 + k; c = a[b % 2][k]
                if fill and k >= 12: song['drums'].append((s0, str(r.choice(['s', 's', 't', 'k'])))); continue
                if c in 'kb': song['drums'].append((s0, 'k'))
                if c in 'sb': song['drums'].append((s0, 'c' if clap else 's'))
                if h[k] != '.' and r.random() < .97: song['drums'].append((s0, h[k]))
                if crash and k == 0: song['drums'].append((s0, 'x'))
                if c == '.' and r.random() < .02: song['drums'].append((s0, str(r.choice(['p', 'g', 't']))))
        if r.random() < .25: q = str(r.choice(['x.xx.x.xx.xx.x.x', '..x..x....x..x..', 'x..x..x...x.x...'])); [song['drums'].append((b * 16 + k, 'p')) for b in range(bars) for k in range(16) if q[k] == 'x']
    fam = lambda f: int(r.choice(FAM[f])); song['prog'] = dict(bass=fam('bass'), ch=fam('pad' if cr[0].count('x') < 3 else 'hit') if r.random() < .8 else fam('hit'), ch2=fam('pad' if r.random() < .5 else 'hit'), mel=fam('lead'), ar=fam('hit') if r.random() < .6 else fam('lead'))
    song['vol'] = {k: float(np.clip(r.normal(m, 9), 25, 125)) for k, m in dict(bass=float(r.choice([98, 98, 84])), ch=float(r.choice([66, 66, 84])), ch2=54, mel=float(r.choice([94, 94, 78])), ar=52, dr=float(r.choice([96, 88, 76]))).items()}; song['lead'] = float(r.uniform(.05, 1.0)); song['human'] = float(r.choice([0, 0, .005, .01])); song['kit'] = int(r.choice([0, 8, 16, 24, 25, 32, 40, -1, -1, -1, -1, -1])); return song
def drum_kit(r):
    """six drum sounds made here, like those of a drum machine"""
    sr = 44100; t = lambda s: np.arange(int(sr * s)) / sr; env = lambda x, d: np.exp(-x / d); nz = lambda x: r.normal(0, 1, len(x)); bp = lambda x, a, b: lfilter(*butter(2, [a / (sr / 2), min(.98, b / (sr / 2))], 'band'), x)
    x = t(r.uniform(.15, .7)); f0 = r.uniform(42, 62); ph = 2 * np.pi * np.cumsum(f0 + r.uniform(80, 400) * env(x, r.uniform(.008, .04))) / sr; k = np.sin(ph) * env(x, r.uniform(.07, .28)) + r.uniform(0, .3) * nz(x) * env(x, .004); k = np.tanh(k * r.uniform(.8, 3)) 
    x = t(.4); f = r.uniform(150, 260); s = r.uniform(.2, .9) * np.sin(2 * np.pi * f * x) * env(x, r.uniform(.03, .1)) + r.uniform(.4, 1.) * bp(nz(x), r.uniform(700, 2500), r.uniform(6000, 12000)) * env(x, r.uniform(.05, .2)); s = np.tanh(s * r.uniform(.8, 2))
    x = t(.12); h = lfilter(*butter(3, r.uniform(5000, 9000) / (sr / 2), 'high'), nz(x)) * env(x, r.uniform(.012, .05)); x = t(.5); o = lfilter(*butter(3, r.uniform(5000, 8500) / (sr / 2), 'high'), nz(x)) * env(x, r.uniform(.1, .25))
    x = t(.4); c = bp(nz(x), r.uniform(700, 1300), r.uniform(2500, 5000)) * (sum(env(np.maximum(0, x - d), .008) * (x >= d) for d in (0, .011, .022)) + r.uniform(.3, .8) * env(x, r.uniform(.06, .16))); x = t(.5); f = r.uniform(80, 200); tm = np.sin(2 * np.pi * np.cumsum(f * (1 + .6 * env(x, .05))) / sr) * env(x, r.uniform(.08, .25)); x = t(.1); p = np.sin(2 * np.pi * r.uniform(400, 1800) * x) * env(x, .03); x = t(1.4); cr = lfilter(*butter(2, 3500 / (sr / 2), 'high'), nz(x)) * env(x, .4)
    return {k_: v / (np.abs(v).max() + 1e-9) for k_, v in dict(k=k, s=s, h=h, o=o, r=o * .7, c=c, t=tm, p=p, x=cr, g=s * .3).items()}
def midi(song, r, f):
    tick = 480; st = 60 / song['bpm'] / 4; us = 500000; tk = lambda x: round(x * 1e6 / us * tick); ev = []; P, V = song['prog'], song['vol']; T = lambda s: song['lead'] + (s + (song['swing'] if s % 2 else 0)) * st
    def note(ch, s, l, p, v, jit=None): a = max(0, T(s) + (r.normal(0, song['human']) if jit is None else jit)); ev.append((tk(a), 1, bytes([0x90 | ch, int(p), int(np.clip(v + r.normal(0, 6), 12, 126))]))); ev.append((tk(max(a + .04, T(s + l) - .02)), 0, bytes([0x80 | ch, int(p), 0])))
    pan = lambda k, w: int(np.clip(64 + r.normal(0, w), 0, 127)); CH = dict(bass=0, ch=1, mel=2, ar=3, ch2=4)
    for k, c in CH.items(): ev.append((0, 0, bytes([0xC0 | c, P[k]]))); ev.append((0, 0, bytes([0xB0 | c, 10, 64 if k in ('bass', 'mel') and r.random() < .85 else pan(k, 25)]))); ev.append((0, 0, bytes([0xB0 | c, 91, 0 if k == 'bass' else int(r.integers(10, 90))]))); ev.append((0, 0, bytes([0xB0 | c, 93, int(r.integers(0, 60))])))
    ev.append((0, 0, bytes([0xC9, max(0, song['kit'])]))); vib = r.random() < .5
    for x in song['bass']: note(0, *x, V['bass'])
    for x in song['mel']: note(2, *x, V['mel']); ev.extend([(tk(T(x[0]) + .15), 1, bytes([0xB2, 1, int(r.integers(20, 90))])), (tk(T(x[0] + x[1])), 0, bytes([0xB2, 1, 0]))] if vib and x[1] >= 3 else [])
    for k, s, l, ps in song['extra']: j = r.normal(0, song['human']); [note(CH[k], s, l, p, V[k], j + (i * .012 if P[k] in (24, 25, 26, 27, 28, 29, 30, 46) else 0)) for i, p in enumerate(ps)]
    if song['kit'] >= 0:
        G = dict(k=36, s=38, c=39, h=42, o=46, r=51, x=49, t=45, p=56, g=37); [note(9, s, 1, G[d], V['dr'] - (22 if d in 'hr' else 34 if d == 'g' else 8 if d in 'ox' else 0)) for s, d in song['drums']]
    ev.sort(key=lambda e: (e[0], e[1])); o = b''; last = 0
    for a, _, b in ev:
        d = a - last; last = a; v = bytes([d & 127]); d >>= 7
        while d: v = bytes([d & 127 | 128]) + v; d >>= 7
        o += v + b
    o += b'\x00\xff\x2f\x00'; open(f, 'wb').write(b'MThd' + struct.pack('>IHHH', 6, 0, 1, tick) + b'MTrk' + struct.pack('>I', len(o)) + o)
def render(song, r, add=None):
    """stereo sound at 22,050 Hz"""
    with tempfile.TemporaryDirectory() as d:
        midi(song, r, d + '/a.mid'); subprocess.run(['fluidsynth', '-ni', '-g', '.5', '-r', '44100', '-R', str(int(r.random() < .8)), '-C', '1', '-F', d + '/a.wav', SF if r.random() < .75 else SF2, d + '/a.mid'], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); x = np.frombuffer(open(d + '/a.wav', 'rb').read()[44:], np.int16).reshape(-1, 2).astype(np.float32) / 32768
        if song['kit'] < 0:
            K = drum_kit(r); st = 60 / song['bpm'] / 4; y = np.zeros(len(x) + 88200, np.float32); L = dict(k=1., s=.8, c=.75, h=.35, o=.4, r=.3, x=.5, t=.6, p=.35, g=.6)
            for s, q in song['drums']: a = int(44100 * max(0, song['lead'] + (s + (song['swing'] if s % 2 else 0)) * st + r.normal(0, song['human'] / 2))); w = K[q]; e = max(a, min(len(y), a + len(w))); y[a:e] += w[:len(y[a:e])] * L[q] * float(np.clip(r.normal(1, .1), .5, 1.3))
            y = y[:len(x)]; g = np.sqrt((x ** 2).mean()) / (np.sqrt((y ** 2).mean()) + 1e-9) * 10 ** (r.normal(-1, 3.5) / 20) if song['drums'] else 0; x = x + (y * g)[:, None]
        if add: x = add(x)
        x = x / (np.abs(x).max() + 1e-9) * .8; x.tofile(d + '/b.f32'); tilt = r.normal(0, 3); f = f'bass=g={r.normal(0, 3):.1f}:f=110,treble=g={tilt:.1f}:f=4000' + (f',acompressor=threshold={r.uniform(-24, -10):.0f}dB:ratio={r.uniform(2, 6):.1f}:attack={r.uniform(2, 20):.0f}:release={r.uniform(50, 250):.0f}:makeup=3' if r.random() < .7 else '') + ',alimiter=limit=.95'
        mp3 = r.random() < .5; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', '44100', '-ac', '2', '-i', d + '/b.f32', '-af', f, *(['-b:a', '128k', d + '/c.mp3'] if mp3 else ['-ar', '22050', '-f', 'f32le', d + '/c.f32'])], check=True)
        return np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', d + '/c.mp3', '-ar', '22050', '-ac', '2', '-f', 'f32le', '-'], capture_output=True).stdout, np.float32).reshape(-1, 2).copy() if mp3 else np.fromfile(d + '/c.f32', np.float32).reshape(-1, 2)
# ---------- the same numbers as on the page
NB = 36; EDGE = 30 * (10500 / 30) ** (np.arange(NB + 2) / (NB + 1))
def bands(x):
    N = 1024; T = len(x) // 256 + 1; w = .5 - .5 * np.cos(2 * np.pi * (np.arange(N) + .5) / N); p = np.pad(x, (N // 2, N)); f = np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(p, N)[::256][:T] * w, axis=1)) * 4 / N; W = np.zeros((NB, N // 2 + 1))
    for b in range(NB):
        a, c, e = EDGE[b:b + 3] * N / SR
        for k in range(max(1, int(a)), min(N // 2, int(np.ceil(e))) + 1): v = (k - a) / (c - a) if k <= c else (e - k) / (e - c); W[b, k] = max(0, v)
        if not W[b].any(): W[b, max(1, round(c))] = 1
    return np.sqrt((f ** 2) @ W.T).astype(np.float32)
L = ctypes.CDLL(HERE + '/../notes.so'); [setattr(getattr(L, 'notes_' + n), 'restype', ctypes.POINTER(ctypes.c_float)) for n in ('in', 'note', 'onset')]; NS, HOP = 43844, 256
def notes(x):
    """note and onset activity for each frame of 256 samples and each of the 88 notes from A0"""
    a = np.ctypeslib.as_array(L.notes_in(), (NS,)); n = np.ctypeslib.as_array(L.notes_note(), (172, 88)); o = np.ctypeslib.as_array(L.notes_onset(), (172, 88)); y = np.concatenate([np.zeros(15 * HOP, np.float32), x, np.zeros(NS, np.float32)]); T = len(x) // HOP + 1; A = np.zeros((T, 88), np.float32); B = np.zeros((T, 88), np.float32)
    for t in range(0, T, 142): a[:] = y[t * HOP:t * HOP + NS]; L.notes_run(); m = min(142, T - t); A[t:t + m] = n[15:15 + m]; B[t:t + m] = o[15:15 + m]
    return A, B
def truth(song):
    n = song['bars'] * 16; d = np.zeros((n, 3), np.uint8); b = np.zeros((n, 2), np.int16); m = np.zeros((n, 2), np.int16); c = np.zeros((n, 2), np.int16) - 1
    for s, q in song['drums']: k = dict(k=0, s=1, c=1, h=2, o=2, r=2).get(q); d[s, k] = 1 if k is not None else d[s, 0]; 
    for a, l in ((b, song['bass']), (m, song['mel'])):
        for s, ln, p in l: a[s:s + ln, 0] = p; a[s, 1] = p              # what sounds; what starts here
    for s, ln, root, t in song['chords']: c[s:s + ln] = (root, t)
    return dict(dr=d, bass=b, mel=m, ch=c)
if __name__ == '__main__':
    a, b = map(int, sys.argv[1:3]); D = sys.argv[3] if len(sys.argv) > 3 else 'train'; os.makedirs(f'{HERE}/{D}', exist_ok=True)
    for i in range(a, b):
        r = np.random.default_rng(70000 + i); song = compose(r); x = render(song, r); mid = x.mean(1); st = 60 / song['bpm'] / 4; n = song['bars'] * 16; T = song['lead'] + (np.arange(n) + song['swing'] * (np.arange(n) % 2)) * st; side = (x[:, 0] - x[:, 1]) / 2
        E = bands(mid); A, O = notes(mid); q = truth(song); np.savez_compressed(f'{HERE}/{D}/{i:05d}.npz', E=E.astype(np.float16), S=bands(side).astype(np.float16), A=(A * 255).astype(np.uint8), O=(O * 255).astype(np.uint8), T=T.astype(np.float32), bpm=song['bpm'], swing=song['swing'], **q)
        if '--keep' in sys.argv: x.astype(np.float32).tofile(f'{HERE}/{D}/{i:05d}.f32'); json.dump(song, open(f'{HERE}/{D}/{i:05d}.json', 'w'))
    print('made', a, b)
