"""Training music that is nearer to real recordings: voices made from real people, a synthesizer beside the sampled instruments, stereo, a room, compression. Nothing here comes from a real song, apart from the sound of single notes of two singers (Vocadito, CC BY 4.0).
python3 live.py FROM TO [DIR]: writes DIR/N.npz: the spectrum of 3 mixes (middle and side), the output of the note network for the first one, and the truth."""
import sys, os
import numpy as np, ctypes, pickle, subprocess, tempfile, functools, json
from scipy.signal import lfilter, butter, fftconvolve, resample_poly
import gen, voice, sinsyvoice, fluid, pyworld as pw
from gen import compose, midi, drum_kit, truth, bands, TYPE, NAMES, FAM
HERE = os.path.dirname(os.path.abspath(__file__)); SR = 22050; MS = 5.0; FS = 200.; HOP = 256
SFS = ['/usr/share/sounds/sf2/FluidR3_GM.sf2', '/usr/share/sounds/sf3/MuseScore_General.sf3', '/usr/share/sounds/sf2/TimGM6mb.sf2']
L = ctypes.CDLL(HERE + '/../notes.so'); [setattr(getattr(L, 'notes_' + n), 'restype', ctypes.POINTER(ctypes.c_float)) for n in ('in', 'note', 'onset', 'raw')]; NS = 43844
P = ctypes.CDLL(HERE + '/part.so'); FP = ctypes.POINTER(ctypes.c_float)
db = lambda x: 10 ** (x / 20)
def spectra(x, net=False):
    """the spectrum (dB, 309 bins) at each second frame; with net: also the notes and starts at each frame"""
    a = np.ctypeslib.as_array(L.notes_in(), (NS,)); q = np.ctypeslib.as_array(L.notes_raw(), (172, 309)); n = np.ctypeslib.as_array(L.notes_note(), (172, 88)); o = np.ctypeslib.as_array(L.notes_onset(), (172, 88)); y = np.concatenate([np.zeros(15 * HOP, np.float32), x.astype(np.float32), np.zeros(NS, np.float32)]); T = len(x) // HOP + 1; C = np.zeros((T, 309), np.float32); A = np.zeros((T, 88), np.float32); O = np.zeros((T, 88), np.float32)
    for t in range(0, T, 142):
        a[:] = y[t * HOP:t * HOP + NS]; (L.notes_run if net else L.notes_spectrum)(); m = min(142, T - t); C[t:t + m] = q[15:15 + m]
        if net: A[t:t + m] = n[15:15 + m]; O[t:t + m] = o[15:15 + m]
    c = np.clip((C[::2] + 80) * 2.55, 0, 255).astype(np.uint8); return (c, A, O) if net else c
@functools.lru_cache(2)
def lib(test):
    a = pickle.load(open(f"{HERE}/voice/{'test' if test else 'train'}16.pkl", 'rb')); a.update(pickle.load(open(f"{HERE}/{'test' if test else 'train'}2.pkl", 'rb'))); return a
HIGH = ('+f', 'steph', 'Annie', 'slt', 'pico', 'real:10', 'real:14')
def sing(r, syl, notes, T, n):
    """notes: (start step, steps, note). T: step -> seconds. n: samples. Gives the sound and the true times: [start, end, note]"""
    N = int(n / SR * FS) + 2; bins = syl[0]['sp'].shape[1]; LS = np.full((N, bins), -27., np.float32); AP = np.ones((N, bins), np.float32); F = np.zeros(N); wild = r.random() < .3; late = r.normal(.004, .022 if wild else .01); jit = .022 if wild else .012; scoop = r.uniform(0, .8); vib = r.uniform(4.6, 6.8), max(0, r.normal(.28, .25)), r.uniform(.08, .45); slur = r.uniform(0, .4); off = r.normal(0, .07); fall = r.uniform(0, .3); size = 2 ** r.uniform(-.12, .16); short = r.random() < .2; out = []
    idx = np.clip(np.arange(bins) / size, 0, bins - 1); i0 = idx.astype(int); i1 = np.minimum(bins - 1, i0 + 1); fr = (idx - i0).astype(np.float32); warp = lambda a: a[:, i0].astype(np.float32) * (1 - fr) + a[:, i1].astype(np.float32) * fr; last = None; end = -1; s = None
    for k, (st, ln, p) in enumerate(notes):
        t0 = T(st) + late + r.normal(0, jit); nxt = notes[k + 1][0] if k + 1 < len(notes) else 1e9; t1 = T(st + ln) - (0 if nxt == st + ln and not short else r.uniform(.0, .12) if not short else r.uniform(.02, .5) * (T(st + ln) - T(st))); a = max(0, int(round(t0 * FS))); b = max(a + 10, int(round(t1 * FS))); glued = last is not None and a - end < 12
        if a >= N - 12: break
        b = min(b, N); tie = glued and s is not None and r.random() < slur; out.append((a / FS, b / FS, p))
        if not tie: s = syl[int(r.integers(len(syl)))]
        ln_ = b - a; core = s['off'] - s['on']; tail = min(len(s['v']) - s['off'], int(.3 * ln_), 16); hold = ln_ - tail
        if hold <= core: m = s['on'] + np.arange(hold) * (core - 1) / max(1, hold - 1)
        else: h = min(6, core // 3); m = np.concatenate([s['on'] + np.arange(h), np.linspace(s['on'] + h, s['off'] - 1 - h, hold - 2 * h), s['off'] - h + np.arange(h)])
        if tie: m = np.linspace(s['on'] + core * .4, s['off'] - 1, hold)
        m = np.clip(np.round(np.concatenate([m, s['off'] + np.arange(tail)])).astype(int), 0, len(s['v']) - 1); g = -2 * np.log(s['top'] + 1e-9) + r.normal(0, .4)
        if not tie:
            c = min(s['on'], int(r.integers(6, 26))); w0 = max(0, a - c); w = np.arange(s['on'] - (a - w0), s['on'])
            if len(w): LS[w0:a] = warp(s['sp'][w]) + g; AP[w0:a] = warp(s['ap'][w]); F[w0:a] = np.where(s['v'][w], p, 0)
        LS[a:b] = warp(s['sp'][m]) + g; AP[a:b] = warp(s['ap'][m]); t = np.arange(ln_) / FS; f = np.full(ln_, float(p) + off + r.normal(0, .1))
        if glued and r.random() < .6: f += (last - p) * np.exp(-t / r.uniform(.015, .06))
        elif r.random() < scoop: f -= r.uniform(.3, 2.8) * np.exp(-t / r.uniform(.02, .08))
        d = vib[1] * np.clip((t - vib[2]) / .25, 0, 1); f += d * np.sin(2 * np.pi * vib[0] * r.uniform(.95, 1.05) * t + r.uniform(0, 6.28)); q = np.arange(0, ln_ + 24, 24); f += np.interp(np.arange(ln_), q, r.normal(0, .08, len(q)))
        if ln_ > 40 and not (nxt == st + ln) and r.random() < fall: z = min(24, ln_ // 3); f[-z:] -= np.linspace(0, r.uniform(.5, 3.5), z)
        F[a:b] = np.where(s['v'][m] | (np.arange(ln_) < hold), f, 0); last, end = float(p), b
    hz = np.where(F > 0, 440 * 2 ** ((F - 69) / 12), 0); y = pw.synthesize(hz, np.exp(LS.astype(np.float64)), np.clip(AP.astype(np.float64), .001, 1), SR, MS); y = np.pad(y, (0, max(0, n - len(y))))[:n]; return y.astype(np.float32), out
def nitech(r, notes, bpm, steps, T0, n):
    """the voice of Sinsy. It does not sing every note at the right height, so WORLD moves each note to it"""
    y = sinsyvoice.sing(r, notes, bpm, steps).astype(np.float64); f, t = pw.harvest(y, SR, f0_floor=90, f0_ceil=1000, frame_period=MS); f = pw.stonemask(y, f, t, SR); sp = pw.cheaptrick(y, f, t, SR); ap = pw.d4c(y, f, t, SR); m = np.where(f > 0, 69 + 12 * np.log2(np.maximum(f, 1) / 440), np.nan); st = 60 / bpm / 4; at, by, out = [], [], []
    for s, l, p in notes:
        a, b = int(s * st * FS), min(len(m), int((s + l) * st * FS)); w = m[a + (b - a) // 4:b - (b - a) // 8]; w = w[~np.isnan(w)]
        if len(w) < 4: continue
        d = p - np.median(w); at += [a + 6, max(a + 7, b - 6)]; by += [d, d]; out.append((a / FS + T0, b / FS + T0, p))
    if not at: return np.zeros(n, np.float32), []
    f = np.where(f > 0, f * 2 ** (np.interp(np.arange(len(f)), at, by) / 12), 0); z = pw.synthesize(f, sp, ap, SR, MS); k = int(T0 * SR); o = np.zeros(n, np.float32); z = z[:max(0, n - k)]; o[k:k + len(z)] = z; return o, out
def room(r, y, rt, ch=2):
    m = int(SR * min(1.8, rt)); h = r.normal(0, 1, (ch, m)) * 10 ** (-3 * np.arange(m) / SR / rt); h[:, :int(SR * r.uniform(.002, .03))] = 0; h = lfilter(*butter(1, r.uniform(2000, 7000) / (SR / 2)), h); h /= np.sqrt((h ** 2).sum(1, keepdims=True)); return np.stack([fftconvolve(y, q)[:len(y)] for q in h], 1).astype(np.float32)
def squash(y, th, k, t):                     # compression: louder than th gets softer
    e = np.sqrt(lfilter([1 - t], [1, -t], (y if y.ndim == 1 else y.mean(1)) ** 2) + 1e-9); v = np.quantile(e, th); g = np.where(e > v, (v / e) ** k, 1); return y * (g if y.ndim == 1 else g[:, None])
rms = lambda x, on=None: float(np.sqrt((x[on] ** 2 if on is not None else x ** 2).mean()) + 1e-9)
def studio(r, y, beat, double=None, other=None):
    """from a dry voice to one in a mix: stereo"""
    y = lfilter(*butter(2, r.uniform(70, 190) / (SR / 2), 'high'), y); hi = lfilter(*butter(1, r.uniform(2000, 5000) / (SR / 2), 'high'), y); y = y + hi * r.uniform(-.3, 1.6)
    y = squash(y, .8 * r.uniform(.5, 1), r.uniform(.2, .8), .996); y = y / rms(y, np.abs(y) > 1e-4 * (np.abs(y).max() + 1e-9)) if np.abs(y).max() > 0 else y
    if r.random() < .15: y = np.tanh(y * r.uniform(.6, 2)) 
    s = np.repeat(y[:, None], 2, 1) * [1, r.uniform(.93, 1.07)]
    if double is not None: g = db(r.uniform(-12, -3)); w = r.uniform(0, 1); s = s + np.stack([double[0] * (1 + w) / 2 + double[1] * (1 - w) / 2, double[1] * (1 + w) / 2 + double[0] * (1 - w) / 2], 1) * g
    if other is not None: q = r.uniform(-1, 1); s = s + np.stack([other * np.cos((q + 1) * .785), other * np.sin((q + 1) * .785)], 1) * db(r.uniform(-14, -5))
    m = s.mean(1)
    if r.random() < .4: d = int(SR * beat * float(r.choice([.5, .75, 1]))); w = db(r.uniform(-22, -8)); wide = r.random() < .4; [s.__setitem__((slice(d * k, None), c), s[d * k:, c] + m[:-d * k] * w ** k * (1 if not wide or (k + c) % 2 else .2)) for k in (1, 2) for c in (0, 1) if d * k < len(m)]
    if r.random() < .3: d = int(SR * r.uniform(.012, .03)); s[d:, int(r.integers(2))] += m[:-d] * db(r.uniform(-16, -6))
    return (s + room(r, m, r.uniform(.3, 2.8)) * db(r.uniform(-26, -7))).astype(np.float32)
def events(song, r):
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
    ev.sort(key=lambda e: (e[0], e[1])); return [(a / 960, b) for a, _, b in ev]
def instruments(song, r, skip):
    """the sampled instruments (stereo, 22,050 Hz), without the parts in skip"""
    s = dict(song, extra=[x for x in song['extra'] if x[0] not in skip], drums=song['drums'] if song['kit'] >= 0 else []); s['bass'] = [] if 'bass' in skip else song['bass']; s['mel'] = [] if 'mel' in skip else song['mel']; o = []; f = SFS[int(r.choice(3, p=[.45, .4, .15]))]
    for k in ('tones', 'drums'):
        q = dict(s, drums=[]) if k == 'tones' else dict(s, bass=[], mel=[], extra=[])
        if not (q['drums'] or q['bass'] or q['mel'] or q['extra']): o.append(None); continue
        o.append(fluid.play(events(q, np.random.default_rng(int(r.integers(1 << 30)))), f, SR, r.random() < .8))
    return o
def synth(song, r, k, T, n):
    """one part with the simple synthesizer"""
    ev = [(k, *x) for x in song[k]] if k in ('bass', 'mel') else [x for x in song['extra'] if x[0] == k]; rows = [(T(s) + r.normal(0, song['human']), max(.04, T(s + l) - T(s) - .015), p, .2) for _, s, l, ps in ev for p in (ps if isinstance(ps, list) else [ps])]; rows.sort()
    if not rows: return None
    bass = k == 'bass'; long = np.median([q[1] for q in rows]) > .5; soft = long and r.random() < .7
    q = [float(r.random() < .45), r.uniform(.12, .5), r.uniform(0, 8) if bass else r.uniform(3, 28), 0 if bass or k == 'mel' and r.random() < .5 else r.uniform(0, 1), float(np.exp(r.uniform(np.log(150 if bass else 350), np.log(1500 if bass else 5000)))), r.uniform(0, 3.5), float(np.exp(r.uniform(np.log(.03), np.log(.8)))), r.uniform(.25, 1.6), r.uniform(.05, .5) if soft else r.uniform(.002, .02), float(np.exp(r.uniform(np.log(.06), np.log(1.5)))), r.uniform(.4, 1) if long or r.random() < .5 else r.uniform(0, .4), r.uniform(.1, .7) if soft else r.uniform(.015, .15), max(0, r.normal(0, .12)) if k == 'mel' else 0, r.uniform(0, .8) if bass else 0, r.uniform(0, .02), 0 if bass else r.uniform(-.6, .6) if r.random() < .5 else 0, .04 if k in ('mel', 'bass') and r.random() < .3 else 0]
    snd = (ctypes.c_float * 17 + ctypes.c_int) if False else np.array(q, np.float32).tobytes() + np.array([int(r.integers(1, 4 if bass else 8))], np.int32).tobytes(); e = np.array(rows, np.float32); out = np.zeros((n, 2), np.float32); P.part_render(e.ctypes.data_as(FP), len(e), ctypes.c_char_p(snd), ctypes.c_float(SR), out.ctypes.data_as(FP), n, int(r.integers(1, 1 << 30)))
    if r.random() < .5 and not bass: out = out + room(r, out.mean(1), r.uniform(.4, 3)) * db(r.uniform(-16, -4)) * rms(out) / (rms(out.mean(1)) + 1e-9)
    if r.random() < .3 and not bass: d = int(SR * 60 / song['bpm'] * float(r.choice([.5, .75]))); w = db(r.uniform(-14, -5)); out[d:] += out[:-d, ::-1] * w
    return np.nan_to_num(out)
def beatbox(song, r, T, n):
    K = drum_kit(r); y = np.zeros(n + 44100, np.float32); G = dict(k=1., s=.8, c=.75, h=.35, o=.4, r=.3, x=.5, t=.6, p=.35, g=.6); Q = {k: resample_poly(v, 1, 2).astype(np.float32) for k, v in K.items()}
    for s, q in song['drums']: a = int(SR * max(0, T(s) + r.normal(0, song['human'] / 2))); w = Q[q]; e = min(len(y), a + len(w)); y[a:e] += w[:max(0, e - a)] * G[q] * float(np.clip(r.normal(1, .1), .5, 1.3))
    y = y[:n]; s = np.repeat(y[:, None], 2, 1); return s + room(r, y, r.uniform(.2, 1)) * db(r.uniform(-30, -10)) if r.random() < .6 else s
def vocal(r, song, lo):
    import genvoice; return genvoice.vocal(r, song, lo)
def tilt(r, x, a=3): lo = lfilter(*butter(1, 300 / (SR / 2)), x, axis=0); hi = lfilter(*butter(1, 3000 / (SR / 2), 'high'), x, axis=0); return (x + lo * (db(r.normal(0, a)) - 1) + hi * (db(r.normal(0, a)) - 1)).astype(np.float32)
def width(x, w): m = x.mean(1, keepdims=True); return m + (x - m) * w
def codec(r, x):
    with tempfile.TemporaryDirectory() as d:
        x = (x / (np.abs(x).max() + 1e-9) * .9).astype(np.float32); f = d + '/a.mp3'; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-b:a', str(r.choice(['56k', '80k', '112k'])), f], input=x.tobytes(), check=True); y = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-ar', str(SR), '-ac', '2', '-f', 'f32le', '-'], capture_output=True).stdout, np.float32).reshape(-1, 2); return y[:len(x)] if len(y) >= len(x) else np.pad(y, ((0, len(x) - len(y)), (0, 0)))
def mix(r, song, stems, vox, T, sung):
    """one mix of the parts. stems: name -> stereo sound"""
    n = len(next(iter(stems.values()))) if stems else len(vox); pump = None
    if r.random() < .2 and song['drums']: pump = np.ones(n, np.float32); [pump.__setitem__(slice(a, a + 5500), np.minimum(pump[a:a + 5500], np.linspace(.25, 1, 5500)[:len(pump[a:a + 5500])])) for a in (int(SR * T(s)) for s, q in song['drums'] if q == 'k') if a < n]
    x = np.zeros((n, 2), np.float32)
    for k, s in stems.items():
        s = tilt(r, s) * db(r.normal(0, 2.5)); s = width(s, 0 if k == 'bass' else float(np.clip(r.normal(1, .5), 0, 2.2)))
        if pump is not None and k != 'drums': s = s * pump[:, None]
        x += s
    if vox is not None and len(sung):
        on = np.zeros(n, bool); [on.__setitem__(slice(int(a * SR), int(b * SR)), True) for a, b, _ in sung]; a = rms(x, on) if on.any() else rms(x); v = rms(vox, on) if on.any() else 1.; x = x + tilt(r, vox, 2) * (a / v if a > 1e-6 else 1 / v) * db(r.normal(-5., 4.2))
    if r.random() < .75: x = squash(x, r.uniform(.3, .8), r.uniform(.2, .8), r.choice([.99, .997, .999]))
    x = x / (np.abs(x).max() + 1e-9)
    if r.random() < .5: d = r.uniform(1, 4); x = np.tanh(x * d) / np.tanh(d)
    if r.random() < .15: x = width(x, 0)
    if r.random() < .12: x = lfilter(*butter(4, r.uniform(3500, 8000) / (SR / 2)), x, axis=0)
    if r.random() < .15: x = x + r.normal(0, db(r.uniform(-60, -40)), x.shape)
    x = tilt(r, x, 2); return x.astype(np.float32)
def more(song, r):                            # a fuller band: a broken chord or a second chord instrument, where there is none yet
    have = {x[0] for x in song['extra']}; low = gen.low
    for k in ('ar', 'ch2'):
        if k in have or r.random() < .45: continue
        base = int(r.integers(55, 74)); pat = str(r.choice(gen.CHR)); step = int(r.choice([1, 2, 2, 3])); shape = [int(v) for v in r.integers(0, 5, 8)]
        for s0, l, root, t in song['chords']:
            ns = sorted(low((root + x) % 12, base) for x in TYPE[NAMES[t]])
            if k == 'ar': song['extra'] += [('ar', s0 + a, step, [ns[shape[(a // step) % 8] % len(ns)] + (12 if shape[(a // step) % 8] > 3 else 0)]) for a in range(0, l, step)]
            else: on = [a for a in range(l) if pat[(s0 + a) % 16] == 'x'] or [0]; song['extra'] += [('ch2', s0 + a, (on[j + 1] if j + 1 < len(on) else l) - a, ns) for j, a in enumerate(on)]
    return song
def detune(x, o):                             # a recording is often a little higher or lower than the usual tuning
    r = 2 ** (o / 12); at = np.arange(len(x)) * r; i = np.minimum(at.astype(int), len(x) - 2); f = np.minimum(1, at - i)[:, None]; return (x[i] * (1 - f) + x[i + 1] * f).astype(np.float32)
def make(i):
    r = np.random.default_rng(500000 + i); test = i % 10 == 7; song = more(compose(r), r); kind = r.random(); q = lib(test); names = list(q); sung = kind < float(os.environ.get('SUNG', .88)); played = song['mel']; st = 60 / song['bpm'] / 4; T = lambda s: song['lead'] + (s + (song['swing'] if s % 2 else 0)) * st; steps = song['bars'] * 16; n = int((T(steps) + 1.2) * SR); vo = None; m = []
    if sung:
        sy = not test and r.random() < .09 and song['swing'] == 0; w = np.array([1.6 if ':' in v else 1. for v in names]); vo = 'sinsy' if sy else str(r.choice(names, p=w / w.sum())); high = sy or any(h in vo for h in HIGH); lo = int(r.integers(57, 63)) if sy else int(r.integers(52, 66)) if high else int(r.integers(42, 58)); m = vocal(r, song, lo); m = [(s, l, p) for s, l, p in m if p <= (76 if sy else 84)]
        u = r.random(); 
        if u < .6: song['mel'] = []
        elif u < .85: busy = {s + k for s, l, _ in m for k in range(l)}; song['mel'] = [x for x in played if x[0] not in busy]
        elif u < .93: song['vol']['mel'] = float(r.uniform(40, 80))
        else: song['mel'] = m; song['vol']['mel'] = float(r.uniform(40, 66))
    lead = song['mel']; skip = [k for k in ('bass', 'ch', 'ch2', 'ar', 'mel') if r.random() < .35]; a, b = instruments(song, r, skip); fit = lambda x: x[:n] if len(x) >= n else np.pad(x, ((0, n - len(x)), (0, 0))); stems = {}; V = song['vol']
    if a is not None: stems['tones'] = fit(a)
    base = rms(stems['tones']) if 'tones' in stems else .05
    for k in skip:
        y = synth(song, r, k, T, n)
        if y is not None: on = np.abs(y).max(1) > .02 * np.abs(y).max(); stems[k] = y * base * .8 / rms(y, on) * db((V[k] - 75) * .28)
    dr = b if b is not None else beatbox(song, r, T, n) if song['drums'] else None
    if dr is not None: x = sum(stems.values()) if stems else np.full((n, 2), .05, np.float32); dr = fit(dr); stems['drums'] = dr * rms(x) / rms(dr) * db(r.normal(-2, 3.5))
    if not stems: stems['tones'] = np.zeros((n, 2), np.float32)
    vox, times = None, []
    if m:
        if vo == 'sinsy': y, times = nitech(r, m, song['bpm'], steps, song['lead'], n); dbl = None; oth = None
        else:
            y, times = sing(r, q[vo], m, T, n); dbl = [sing(r, q[vo], m, T, n)[0] for _ in range(2)] if r.random() < .22 else None; third = int(r.choice([3, 4, -5, -4, 12, -12])); oth = sing(r, q[vo], [(s, l, p + third) for s, l, p in m if s % 64 >= 32 or third != 12], T, n)[0] if r.random() < .2 else None; g = lambda z: z / rms(z, np.abs(z) > 1e-3 * (np.abs(z).max() + 1e-9)) if z is not None and np.abs(z).max() > 0 else None; dbl = [g(z) for z in dbl] if dbl and all(np.abs(z).max() > 0 for z in dbl) else None; oth = g(oth)
        vox = studio(r, y, 4 * st, dbl, oth)
    if vox is not None: at = np.arange(0, n + 40000, 20000); vox = vox * db(np.interp(np.arange(n), at, r.normal(0, r.uniform(0, 4), len(at))))[:, None]       # a singer is louder in some places than in others
    X = [mix(r, song, stems, vox, T, times) for _ in range(3)]
    if r.random() < .9: X[int(r.integers(3))] = codec(r, X[int(r.integers(3))])
    o = [0. if r.random() < .3 else float(np.clip(r.normal(0, .12), -.25, .25)) for _ in X]; X = [detune(x, v) if v else x for x, v in zip(X, o)]; X = [np.pad(x, ((0, n - len(x)), (0, 0))) if len(x) < n else x[:n] for x in X]; slow = [2 ** (-v / 12) for v in o]
    return song, X, times, m, lead, T, vo, test, slow
def frames(times, N):
    """for each second frame (512 samples): which note is sung (0: none), and which one starts here"""
    a = np.zeros(N, np.int16); o = np.zeros(N, np.int16)
    for s, e, p in times: i, j = int(round(s * SR / 512)), int(round(e * SR / 512)); a[i:max(i + 1, j)] = p; 
    for s, e, p in times: i = int(round(s * SR / 512)); o[i:i + 1] = p
    return a, o
if __name__ == '__main__':
    import time; a, b = map(int, sys.argv[1:3]); D = sys.argv[3] if len(sys.argv) > 3 else HERE + '/live'; os.makedirs(D, exist_ok=True)
    for i in range(a, b):
        f = f'{D}/{i:05d}.npz'
        if os.path.exists(f): continue
        try: song, X, times, m, lead, T, vo, test, slow = make(i)
        except Exception as e: print(i, 'left out', repr(e)[:200], flush=True); continue
        C = []; Sd = []
        for k, x in enumerate(X):
            mid = x.mean(1); side = (x[:, 0] - x[:, 1]) / 2
            if k == 0: c, A, O = spectra(mid, True); E = bands(mid)
            else: c = spectra(mid)
            C.append(c); Sd.append(spectra(side)[:, :249])
        N = len(C[0]); act, on = (np.stack(q) for q in zip(*(frames([(a * z, b * z, p) for a, b, p in times], N) for z in slow))); la, lo = (np.stack(q) for q in zip(*(frames([(T(s) * z, T(s + l) * z, p) for s, l, p in lead], N) for z in slow))); steps = np.arange(song['bars'] * 16); song['mel'] = m if m else lead; q = truth(song)
        np.savez(f, E=E.astype(np.float16), M=np.stack(C), S=np.stack(Sd), A=(A * 255).astype(np.uint8), O=(O * 255).astype(np.uint8), act=act, on=on, la=la, lo=lo, T=np.array([T(int(s)) * slow[0] for s in steps], np.float32), bpm=song['bpm'] / slow[0], swing=song['swing'], voice=str(vo), sung=bool(m), **q)
        if '--keep' in sys.argv: X[0].astype(np.float32).tofile(f'{D}/{i:05d}.f32')
    print('made', a, b)
