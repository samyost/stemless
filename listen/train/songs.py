"""Test music with known notes. It makes up songs in several styles, writes them as MIDI, and plays them with sampled instruments (FluidR3) through reverb, compression and MP3.
Each song comes with its truth: the tempo, the first bar line, the chords, and every note of the bass, the melody and the drums, in sixteenth notes."""
import numpy as np, struct, subprocess, os, json, sys
SF = '/usr/share/sounds/sf2/FluidR3_GM.sf2'; HERE = os.path.dirname(os.path.abspath(__file__)); K, S, H, O, C = 36, 38, 42, 46, 39
MAJ = {'I': (0, 'maj'), 'ii': (2, 'min'), 'iii': (4, 'min'), 'IV': (5, 'maj'), 'V': (7, 'maj'), 'vi': (9, 'min')}; MIN = {'i': (0, 'min'), 'III': (3, 'maj'), 'iv': (5, 'min'), 'v': (7, 'min'), 'V': (7, 'maj'), 'VI': (8, 'maj'), 'VII': (10, 'maj')}
PROG = {'maj': ['I V vi IV', 'I vi IV V', 'vi IV I V', 'I IV vi V', 'I iii IV V', 'ii V I vi', 'I IV I V', 'I ii IV V'], 'min': ['i VI III VII', 'i VII VI V', 'i iv VII III', 'i VI iv V', 'i III VII iv', 'i VII VI VII', 'i iv i v', 'i i VI VII']}
TYPE = {'maj': (0, 4, 7), 'min': (0, 3, 7), 'maj7': (0, 4, 7, 11), 'min7': (0, 3, 7, 10), '7': (0, 4, 7, 10), 'sus4': (0, 5, 7), 'sus2': (0, 2, 7), '5': (0, 7)}
STYLE = {   # tempo, drums (16 steps of kick, snare, hat), bass programs, chord programs, melody programs
 'pop': ((92, 126), 'k...s.k.k...s...|k.k.k.k.k.k.k.k.', (33, 34, 35), (0, 4, 27, 25), (80, 65, 73, 53, 0)), 'synth': ((104, 128), 'k...s...k...s...|h.h.h.h.h.h.h.h.', (38, 39, 81), (90, 50, 89, 51), (80, 81, 87, 54)),
 'house': ((118, 130), 'k...k...k...k...|..o...o...o...o.', (38, 39), (89, 4, 16, 62), (81, 80, 53, 11)), 'rock': ((100, 152), 'k...s..kk.k.s...|h.h.h.h.h.h.h.h.', (33, 34), (29, 30, 27), (30, 65, 53, 81)),
 'ballad': ((62, 84), 'k.......s.......|h...h...h...h...', (32, 35, 33), (0, 48, 52), (73, 40, 53, 68)), 'funk': ((92, 112), 'k..ks..k..k.s..k|hhhhhhhhhhhhhhhh', (36, 37, 33), (4, 27, 7), (65, 61, 81, 53)), 'hiphop': ((78, 96), 'k..ks.....k.s...|h.h.h.hhh.h.h.h.', (38, 39, 33), (4, 48, 0), (11, 73, 80, 53)), 'march': ((112, 148), 'k..ks.k.k..ks.k.|h.hhh.hhh.hhh.hh', (38, 87), (48, 62, 90), (81, 80, 61))}
def make(seed):
    r = np.random.default_rng(seed); st = list(STYLE)[seed % len(STYLE)]; (lo, hi), dr, bp, cp, mp = STYLE[st]; bpm = round(float(r.uniform(lo, hi)), 2); mode = r.choice(['maj', 'min'], p=[.45, .55]); key = int(r.integers(12)); D = MAJ if mode == 'maj' else MIN; scale = [0, 2, 4, 5, 7, 9, 11] if mode == 'maj' else [0, 2, 3, 5, 7, 8, 10]
    prog = str(r.choice(PROG[mode])).split(); fast = r.random() < .2; bars = 16; song = dict(seed=seed, style=st, bpm=bpm, key=key, mode=str(mode), bars=bars, bass=[], chords=[], mel=[], drums=[], extra=[]); half = 8 if fast else 16
    seq = []                                  # one chord for each bar, or two
    for i in range(bars * 16 // half): d = prog[i % len(prog)]; root, t = D[d]; t2 = {'maj': ('maj', 'maj', 'maj7', 'sus2'), 'min': ('min', 'min', 'min7')}[t]; seq.append(((key + root) % 12, str(t2[(hash((seed, d)) if False else (seed * 7 + sum(map(ord, d)))) % len(t2)])))
    b = {'pop': ['x..x..x.x..x..x.', 'x...x.x.x...x.x.', 'x.......x.x.....'], 'synth': ['x.x.x.x.x.x.x.x.', 'xxxxxxxxxxxxxxxx', 'x..x..x.x..x..x.'], 'house': ['..x...x...x...x.', 'x..x..x...x..x..', '..x..x..x..x..x.'], 'rock': ['x.x.x.x.x.x.x.x.', 'x...x.x.x.x.x...'], 'ballad': ['x.......x.......', 'x.....x.x.......'], 'funk': ['x..x....x.x..x..', 'x.xx..x...x..x.x'], 'hiphop': ['x..x......x.....', 'x.....x...x..x..'], 'march': ['x.x.x.x.x.x.x.x.', 'x..xx..xx..xx.x.']}[st]; bpat = [str(r.choice(b)) for _ in range(2)]; octv = r.random() < .3; walk = r.random() < .4; blow = 28 + int(r.integers(0, 6))
    low = lambda pc, base: base + (pc - base) % 12
    for i, (root, t) in enumerate(seq):
        s0 = i * half; tones = TYPE[t]; base = low(root, 52 + seed % 5); notes = sorted(low((root + x) % 12, base) for x in tones); song['chords'].append((s0, half, root, t))
        cr = {'pop': 'x..x..x.x..x..x.', 'synth': 'x...............', 'house': '..x...x...x...x.', 'rock': 'x...x...x...x...', 'ballad': 'x...x...x...x...', 'funk': '...x..x....x..x.', 'hiphop': 'x.......x.......', 'march': 'x...............'}[st]; on = [k for k in range(half) if cr[(s0 + k) % 16] == 'x'] or [0]
        for a, k in enumerate(on): e = on[a + 1] if a + 1 < len(on) else half; song['extra'].append(('ch', s0 + k, e - k, notes))
        pat = bpat[(s0 // 16) % 2]; on = [k for k in range(half) if pat[(s0 + k) % 16] == 'x'] or [0]; p0 = low(root, blow)
        for a, k in enumerate(on):
            e = on[a + 1] if a + 1 < len(on) else half; p = p0
            if octv and a % 2: p = p0 + 12
            if walk and a == len(on) - 1 and a > 0: p = p0 + int(r.choice([7, 7, 5, tones[1]]))
            song['bass'].append((s0 + k, max(1, min(e - k, 6)), p))
    # the melody: a phrase of 2 or 4 bars that comes back, in the scale, with chord notes on the beats
    plen = int(r.choice([2, 4])) * 16; mlow = int(r.integers(62, 70)); on = []; k = int(r.choice([0, 0, 2, 4])); dens = {'ballad': (4, 4, 8, 2), 'funk': (2, 1, 3, 4), 'house': (2, 3, 4, 6), 'rock': (2, 4, 2, 4)}.get(st, (2, 2, 3, 4))
    while k < plen - 1: l = int(r.choice(dens)); on.append((k, l)); k += l + (int(r.choice([0, 0, 0, 2, 4])))
    sc = [p for p in range(mlow, mlow + 17) if (p - key) % 12 in scale]; at = len(sc) // 2; phrase = []
    for a, (k, l) in enumerate(on): at = int(np.clip(at + r.choice([-2, -1, -1, 0, 1, 1, 2, 3, -3]), 0, len(sc) - 1)); phrase.append((k, l, at))
    for rep in range(bars * 16 // plen):
        if rep == 0 and r.random() < .3: continue     # the melody starts later
        for k, l, a in phrase:
            s0 = rep * plen + k; ch = seq[s0 // half]; ct = [(ch[0] + x) % 12 for x in TYPE[ch[1]]]; p = sc[a]
            if k % 4 == 0 and p % 12 not in ct: near = [q for q in sc if q % 12 in ct]; p = min(near, key=lambda q: abs(q - p)) if near else p
            if s0 < bars * 16: song['mel'].append((s0, min(l, 6), p))
    a, hh = dr.split('|'); swap = r.random() < .5
    for bar in range(bars):
        fill = bar % 8 == 7 and r.random() < .7
        for k in range(16):
            s0 = bar * 16 + k
            if a[k] in 'ks' and not (fill and k >= 12): song['drums'].append((s0, a[k]))
            if st == 'house' and k % 8 == 4: song['drums'].append((s0, 'c'))
            if hh[k] in 'hko' and not (fill and k >= 12): song['drums'].append((s0, 'h'))
            if fill and k >= 12: song['drums'].append((s0, 's'))
    if r.random() < .5:                       # something else that plays: a soft arpeggio
        for i, (root, t) in enumerate(seq): ns = [low((root + x) % 12, 72) for x in TYPE[t]]; [song['extra'].append(('ar', i * half + k, 1, [ns[(k // 2) % len(ns)]])) for k in range(0, half, 2)]
    song['prog'] = dict(bass=int(r.choice(bp)), ch=int(r.choice(cp)), mel=int(r.choice(mp)), ar=int(r.choice([46, 11, 98, 24]))); song['lead'] = round(float(r.uniform(.05, 1.2)), 3); song['human'] = float(r.choice([0, 0, .006, .012])); song['vol'] = dict(bass=int(r.integers(88, 110)), ch=int(r.integers(58, 82)), mel=int(r.integers(78, 104)), ar=int(r.integers(35, 55)), dr=int(r.integers(82, 108))); return song
def midi(song, f, only=None):
    r = np.random.default_rng(song['seed'] + 999); tick = 480; st = 60 / song['bpm'] / 4; t = lambda s: max(0, song['lead'] + s * st + r.normal(0, song['human'])); ev = []; P, V = song['prog'], song['vol']; us = 500000; tk = lambda x: round(x * 1e6 / us * tick)
    def note(ch, s, l, p, v): a = t(s); ev.append((tk(a), 1, bytes([0x90 | ch, p, int(np.clip(v + r.normal(0, 5), 20, 125))]))); ev.append((tk(max(a + .03, song['lead'] + (s + l) * st - .02)), 0, bytes([0x80 | ch, p, 0])))
    for ch, p in ((0, P['bass']), (1, P['ch']), (2, P['mel']), (3, P['ar'])): ev.append((0, 0, bytes([0xC0 | ch, p])))
    for ch, pan in ((0, 64), (1, 40), (2, 64), (3, 96), (9, 64)): ev.append((0, 0, bytes([0xB0 | ch, 10, pan]))); ev.append((0, 0, bytes([0xB0 | ch, 91, 50 if ch else 5])))
    if only in (None, 'bass'): [note(0, *x, V['bass']) for x in song['bass']]
    if only in (None, 'mel'): [note(2, *x, V['mel']) for x in song['mel']]
    for k, s, l, ps in song['extra']:
        if only in (None, k): [note(1 if k == 'ch' else 3, s, l, p, V[k]) for p in ps]
    if only in (None, 'dr'): [note(9, s, 1, {'k': K, 's': S, 'h': H, 'c': C}[d], V['dr'] - (18 if d == 'h' else 0)) for s, d in song['drums']]
    ev.sort(key=lambda e: (e[0], e[1])); o = b''; last = 0
    for a, _, b in ev:
        d = a - last; last = a; v = bytes([d & 127]); d >>= 7
        while d: v = bytes([d & 127 | 128]) + v; d >>= 7
        o += v + b
    o += b'\x00\xff\x2f\x00'; open(f, 'wb').write(b'MThd' + struct.pack('>IHHH', 6, 0, 1, tick) + b'MTrk' + struct.pack('>I', len(o)) + o)
def render(song, out, only=None, mp3=True):
    m = out + '.mid'; midi(song, m, only); w = out + '.raw.wav'; subprocess.run(['fluidsynth', '-ni', '-g', '.6', '-r', '44100', '-R', '1', '-C', '1', '-F', w, SF, m], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    f = 'acompressor=threshold=-18dB:ratio=3:attack=5:release=80:makeup=4,alimiter=limit=.95'; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', w, '-af', f, *(['-b:a', '160k', out + '.mp3'] if mp3 else [out + '.wav'])], check=True); os.remove(w); os.remove(m)
if __name__ == '__main__':
    a, b = map(int, sys.argv[1:3]); D = sys.argv[3] if len(sys.argv) > 3 else 'data'
    for i in range(a, b): s = make(i); render(s, f'{HERE}/{D}/{i:03d}'); json.dump(s, open(f'{HERE}/{D}/{i:03d}.json', 'w'))
    print('made', b - a, 'songs')
