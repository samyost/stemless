"""A voice that sings: syllables from the speech program espeak-ng, taken apart and put together again with other notes and lengths (WORLD). Only for training and test music."""
import numpy as np, subprocess, os, io, sys, wave, pyworld as pw
from scipy.signal import resample_poly, lfilter, butter, fftconvolve
HERE = os.path.dirname(os.path.abspath(__file__)); SR = 22050; MS = 5.0; FS = 1000 / MS
WORDS = 'you me love time night day way go know see be free all fall call long song gone eyes lies high fly sky my your heart hand world girl light right fight mind find down town round now how out shout feel heal real dream stream burn turn learn say stay play oh ooh ah la na da doo hey yeah no more door floor cold hold gold run sun one come some home alone stone fire higher rain pain name same game break take make wake cry try why die ride side hide'.split()
VOICES = ['en+m1', 'en+m3', 'en-us+m7', 'en+f1', 'en+f2', 'en-us+f4', 'en+m5', 'de+m2', 'it+f3', 'en-gb-scotland+m4', 'en-us', 'es+f5', 'en+steph', 'en+Andy']; TEST = ['en-us+m6', 'en+f5', 'en-gb-x-rp+m2', 'en+Annie']
def speak(voice, word):
    b = subprocess.run(['espeak-ng', '-v', voice, '-s', '125', '-p', '45', '--stdout', word], capture_output=True).stdout; x = np.frombuffer(b[44:], np.int16).astype(np.float64) / 32768; on = np.flatnonzero(np.abs(x) > .004); return x[max(0, on[0] - 200):on[-1] + 400] if len(on) else x
def syllable(x):
    """the frames of one word: size of each frequency (log), how much is noise, is it voiced, and where the vowel starts and ends"""
    f, t = pw.dio(x, SR, f0_floor=71, f0_ceil=600, frame_period=MS); f = pw.stonemask(x, f, t, SR); sp = pw.cheaptrick(x, f, t, SR); ap = pw.d4c(x, f, t, SR); v = f > 0; e = sp.sum(1); 
    if v.sum() < 12: return None
    best = (0, 0); a = None                                       # the longest voiced row
    for i in range(len(v) + 1):
        if i < len(v) and v[i]: a = i if a is None else a
        elif a is not None: best = max(best, (i - a, a)); a = None
    n, a = best; b = a + n; core = e[a:b]; hot = np.flatnonzero(core > .35 * core.max()); on, off = a + hot[0], a + hot[-1] + 1
    if off - on < 8: return None
    return dict(sp=np.log(sp + 1e-12).astype(np.float32), ap=ap.astype(np.float32), v=v, on=int(on), off=int(off), top=float(np.sqrt(e[on:off].mean())))
def library(voices, f):
    import pickle
    if os.path.exists(f): return pickle.load(open(f, 'rb'))
    lib = {}
    for vo in voices: s = [syllable(speak(vo, w)) for w in WORDS]; lib[vo] = [q for q in s if q]; print(vo, len(lib[vo]), flush=True)
    pickle.dump(lib, open(f, 'wb')); return lib
def sing(r, syl, notes, T, n):
    """notes: (start step, steps, note). T: step -> seconds. n: samples"""
    N = int(n / SR * FS) + 2; bins = syl[0]['sp'].shape[1]; LS = np.full((N, bins), -27., np.float32); AP = np.ones((N, bins), np.float32); F = np.zeros(N); late = r.normal(.004, .01); scoop = r.uniform(0, .8); vib = r.uniform(4.6, 6.6), max(0, r.normal(.28, .2)), r.uniform(.12, .4); slur = r.uniform(0, .35); off = r.normal(0, .06); fall = r.uniform(0, .25); size = 2 ** r.uniform(-.12, .16)
    idx = np.clip(np.arange(bins) / size, 0, bins - 1); i0 = idx.astype(int); i1 = np.minimum(bins - 1, i0 + 1); fr = (idx - i0).astype(np.float32); warp = lambda a: a[:, i0] * (1 - fr) + a[:, i1] * fr; last = None; end = -1; s = None
    for k, (st, ln, p) in enumerate(notes):
        t0 = T(st) + late + r.normal(0, .012); nxt = notes[k + 1][0] if k + 1 < len(notes) else 1e9; t1 = T(st + ln) - (0 if nxt == st + ln else r.uniform(.0, .12)); a = int(round(t0 * FS)); b = max(a + 10, int(round(t1 * FS))); glued = last is not None and a - end < 12
        if a >= N - 12: break
        b = min(b, N); tie = glued and s is not None and r.random() < slur
        if not tie: s = syl[int(r.integers(len(syl)))]
        L = b - a; core = s['off'] - s['on']; tail = min(len(s['v']) - s['off'], int(.3 * L), 16); hold = L - tail
        if hold <= core: m = s['on'] + np.arange(hold) * (core - 1) / max(1, hold - 1)
        else: h = min(6, core // 3); m = np.concatenate([s['on'] + np.arange(h), np.linspace(s['on'] + h, s['off'] - 1 - h, hold - 2 * h), s['off'] - h + np.arange(h)])
        if tie: m = np.linspace(s['on'] + core * .4, s['off'] - 1, hold)
        m = np.clip(np.round(np.concatenate([m, s['off'] + np.arange(tail)])).astype(int), 0, len(s['v']) - 1); g = -2 * np.log(s['top']) + r.normal(0, .35)
        if not tie:
            c = min(s['on'], int(r.integers(6, 26))); w0 = max(0, a - c); w = np.arange(s['on'] - (a - w0), s['on'])
            if len(w): LS[w0:a] = warp(s['sp'][w]) + g; AP[w0:a] = warp(s['ap'][w]); F[w0:a] = np.where(s['v'][w], p, 0)
        LS[a:b] = warp(s['sp'][m]) + g; AP[a:b] = warp(s['ap'][m]); t = np.arange(L) / FS; f = np.full(L, float(p) + off + r.normal(0, .08))
        if glued and r.random() < .6: f += (last - p) * np.exp(-t / r.uniform(.015, .05))
        elif r.random() < scoop: f -= r.uniform(.3, 2.6) * np.exp(-t / r.uniform(.02, .07))
        d = vib[1] * np.clip((t - vib[2]) / .25, 0, 1); f += d * np.sin(2 * np.pi * vib[0] * r.uniform(.95, 1.05) * t + r.uniform(0, 6.28)); f += np.interp(np.arange(L), np.arange(0, L + 24, 24), r.normal(0, .07, len(np.arange(0, L + 24, 24))))
        if L > 40 and not (nxt == st + ln) and r.random() < fall: q = min(24, L // 3); f[-q:] -= np.linspace(0, r.uniform(.5, 3), q)
        F[a:b] = np.where(s['v'][m] | (np.arange(L) < hold), f, 0); last, end = float(p), b
    hz = np.where(F > 0, 440 * 2 ** ((F - 69) / 12), 0); y = pw.synthesize(hz, np.exp(LS.astype(np.float64)), np.clip(AP.astype(np.float64), .001, 1), SR, MS); y = np.pad(y, (0, max(0, n - len(y))))[:n]; return y.astype(np.float32)
def finish(r, y, beat):
    """a microphone, compression, an echo and a room"""
    hp = r.uniform(70, 180); y = lfilter(*butter(2, hp / (SR / 2), 'high'), y); f = r.uniform(2000, 5000); hi = lfilter(*butter(1, f / (SR / 2), 'high'), y); y = y + hi * r.uniform(-.3, 1.4); e = np.sqrt(lfilter([.004], [1, -.996], y ** 2) + 1e-9); th = np.quantile(e, .8) * r.uniform(.3, 1); y = y * np.where(e > th, (th / e) ** r.uniform(.2, .75), 1); y = y / (np.sqrt((y[np.abs(y) > 1e-4] ** 2).mean()) + 1e-9) if (np.abs(y) > 1e-4).any() else y
    out = y.copy(); 
    if r.random() < .4: d = int(SR * beat * float(r.choice([.5, .75, 1]))); w = 10 ** (r.uniform(-22, -9) / 20); [out.__iadd__(np.concatenate([np.zeros(d * k), y[:-d * k]]) * w ** k) for k in (1, 2) if d * k < len(y)]
    rt = r.uniform(.4, 2.4); m = int(SR * min(1.6, rt)); h = r.normal(0, 1, m) * 10 ** (-3 * np.arange(m) / SR / rt); h[:int(SR * .008)] = 0; h = lfilter(*butter(1, r.uniform(2500, 7000) / (SR / 2)), h); h /= np.sqrt((h ** 2).sum()); return (out + fftconvolve(y, h)[:len(y)] * 10 ** (r.uniform(-26, -7) / 20)).astype(np.float32)
if __name__ == '__main__':
    library(VOICES, HERE + '/voice/train.pkl'); library(TEST, HERE + '/voice/test.pkl')
