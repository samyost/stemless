"""Training data for one question: does the singer still hold this note, or does a new syllable start at the same height? Made-up songs only, like those of live.py, but with long notes, soft consonants, and singers who get louder and softer while they hold a note.
python3 hold.py FROM TO OUT.npz: small pictures of the overtones around moments inside held notes (0) and around new syllables (1)"""
import sys, os, time
import numpy as np, live, genvoice
from live import SR, FS, MS, pw
HOP = 256; FPS = SR / HOP; HALF = 22; W = 2 * HALF + 1; HN = 16; MN = 10; SN = 8
OFFH = np.round(36 * np.log2(np.arange(1, HN + 1))).astype(int); MID = np.round(36 * np.log2(np.arange(1, MN + 1) + .5)).astype(int)
def vocal(r, song, lo, was=genvoice.vocal):
    m = was(r, song, lo); hold = r.random() < .65; rep = r.uniform(0, .45); o = []; n = song['bars'] * 16
    for s, l, p in m:
        if o and s < o[-1][0] + o[-1][1]: continue                       # a held note covers it
        if o and s == o[-1][0] + o[-1][1] and r.random() < rep: p = o[-1][2]
        if hold and r.random() < .22: l = max(l, int(r.choice([4, 5, 6, 8, 8, 10, 12, 16, 20]))); l = min(l, n - s)
        o.append((s, l, p))
    return o
def sing(r, syl, notes, T, n, merge=True):
    N = int(n / SR * FS) + 2; bins = syl[0]['sp'].shape[1]; LS = np.full((N, bins), -27., np.float32); AP = np.ones((N, bins), np.float32); F = np.zeros(N); wild = r.random() < .3; late = r.normal(.004, .022 if wild else .01); jit = .022 if wild else .012; scoop = r.uniform(0, .8); vib = r.uniform(4.6, 6.8), max(0, r.normal(.28, .25)), r.uniform(.08, .45); slur = r.uniform(0, .4); off = r.normal(0, .07); fall = r.uniform(0, .3); size = 2 ** r.uniform(-.12, .16); short = r.random() < .2; out = []
    soft = r.uniform(0, .75) if r.random() < .6 else 0.; move = r.uniform(0, .55); trem = r.uniform(0, .45) if r.random() < .5 else 0.; fade = r.uniform(0, .6)
    q = []
    for s, l, p in notes:                                                  # the same note goes on without a new syllable: this is one long note
        if merge and q and q[-1][0] + q[-1][1] == s and q[-1][2] == p and r.random() < slur: q[-1] = (q[-1][0], q[-1][1] + l, p)
        else: q.append((s, l, p))
    notes = q
    idx = np.clip(np.arange(bins) / size, 0, bins - 1); i0 = idx.astype(int); i1 = np.minimum(bins - 1, i0 + 1); fr = (idx - i0).astype(np.float32); warp = lambda a: a[:, i0].astype(np.float32) * (1 - fr) + a[:, i1].astype(np.float32) * fr; last = None; end = -1; s = None
    for k, (st, ln, p) in enumerate(notes):
        t0 = T(st) + late + r.normal(0, jit); nxt = notes[k + 1][0] if k + 1 < len(notes) else 1e9; t1 = T(st + ln) - (0 if nxt == st + ln and not short else r.uniform(.0, .12) if not short else r.uniform(.02, .5) * (T(st + ln) - T(st))); a = max(0, int(round(t0 * FS))); b = max(a + 10, int(round(t1 * FS))); glued = last is not None and a - end < 12
        if a >= N - 12: break
        b = min(b, N); tie = glued and s is not None and p != last and r.random() < slur; out.append((a / FS, b / FS, p))
        if not tie: s = syl[int(r.integers(len(syl)))]
        ln_ = b - a; core = s['off'] - s['on']; tail = min(len(s['v']) - s['off'], int(.3 * ln_), 16); hold = ln_ - tail
        if hold <= core: m = s['on'] + np.arange(hold) * (core - 1) / max(1, hold - 1)
        else: h = min(6, core // 3); m = np.concatenate([s['on'] + np.arange(h), np.linspace(s['on'] + h, s['off'] - 1 - h, hold - 2 * h), s['off'] - h + np.arange(h)])
        if tie: m = np.linspace(s['on'] + core * .4, s['off'] - 1, hold)
        m = np.clip(np.round(np.concatenate([m, s['off'] + np.arange(tail)])).astype(int), 0, len(s['v']) - 1); g = -2 * np.log(s['top'] + 1e-9) + r.normal(0, .4)
        if not tie:
            c = min(s['on'], int(r.integers(6, 26))); w0 = max(0, a - c); w = np.arange(s['on'] - (a - w0), s['on'])
            if len(w):
                L_, A_, V_ = warp(s['sp'][w]) + g, warp(s['ap'][w]), s['v'][w]; be = min(.9, soft * r.uniform(.5, 1.4)) if glued and w0 > 2 else 0.
                if be: L_ = (1 - be) * L_ + be * LS[w0 - 1][None]; A_ = (1 - be) * A_ + be * AP[w0 - 1][None]; V_ = V_ | (be > .45)
                LS[w0:a] = L_; AP[w0:a] = A_; F[w0:a] = np.where(V_, p, 0)
        t = np.arange(ln_) / FS; amp = np.zeros(ln_, np.float32)
        if ln_ > 50:                                                       # nobody holds a note with the same loudness
            kn = np.arange(0, ln_ + 90, int(r.integers(22, 80))); amp += np.interp(np.arange(ln_), kn, r.normal(0, move, len(kn)))
            if r.random() < fade: z = int(ln_ * r.uniform(.3, .8)); amp[-z:] -= np.linspace(0, r.uniform(.8, 4), z)
            if r.random() < .3: z = int(ln_ * r.uniform(.3, .7)); amp[:z] -= np.linspace(r.uniform(.3, 2), 0, z)
        f = np.full(ln_, float(p) + off + r.normal(0, .1))
        if glued and r.random() < .6: f += (last - p) * np.exp(-t / r.uniform(.015, .06))
        elif r.random() < scoop: f -= r.uniform(.3, 2.8) * np.exp(-t / r.uniform(.02, .08))
        d = vib[1] * np.clip((t - vib[2]) / .25, 0, 1); ph = 2 * np.pi * vib[0] * r.uniform(.95, 1.05) * t + r.uniform(0, 6.28); f += d * np.sin(ph); amp += trem * np.clip((t - vib[2]) / .25, 0, 1) * np.sin(ph + r.uniform(0, 6.28)); q = np.arange(0, ln_ + 24, 24); f += np.interp(np.arange(ln_), q, r.normal(0, .08, len(q)))
        LS[a:b] = warp(s['sp'][m]) + g + amp[:, None]; AP[a:b] = warp(s['ap'][m])
        if ln_ > 40 and not (nxt == st + ln) and r.random() < fall: z = min(24, ln_ // 3); f[-z:] -= np.linspace(0, r.uniform(.5, 3.5), z)
        F[a:b] = np.where(s['v'][m] | (np.arange(ln_) < hold), f, 0); last, end = float(p), b
    hz = np.where(F > 0, 440 * 2 ** ((F - 69) / 12), 0); y = pw.synthesize(hz, np.exp(LS.astype(np.float64)), np.clip(AP.astype(np.float64), .001, 1), SR, MS); y = np.pad(y, (0, max(0, n - len(y))))[:n]; return y.astype(np.float32), out
def fine(x):                                                               # the spectrum (dB) at each frame, 86 times a second
    L = live.L; NS = live.NS; a = np.ctypeslib.as_array(L.notes_in(), (NS,)); q = np.ctypeslib.as_array(L.notes_raw(), (172, 309)); y = np.concatenate([np.zeros(15 * HOP, np.float32), x.astype(np.float32), np.zeros(NS, np.float32)]); T = len(x) // HOP + 1; C = np.zeros((T, 309), np.float32)
    for t in range(0, T, 142): a[:] = y[t * HOP:t * HOP + NS]; L.notes_spectrum(); m = min(142, T - t); C[t:t + m] = q[15:15 + m]
    return np.clip((C + 80) * 2.55, 0, 255).astype(np.uint8)
def picture(M, S, t, p):
    """M, S: T x 309 (0..255), middle and side. W frames around t: the overtones of the note p, the places between them, and the overtones at the side"""
    b = 3 * (p - 21); o = np.zeros((W, HN + MN + SN), np.uint8); w = M[t - HALF:t + HALF + 1]; v = S[t - HALF:t + HALF + 1]
    for j, k in enumerate(b + OFFH):
        if 1 <= k < 308: o[:, j] = w[:, k - 1:k + 2].max(1)
    for j, k in enumerate(b + MID):
        if 1 <= k < 308: o[:, HN + j] = w[:, k - 1:k + 2].min(1)
    for j, k in enumerate(b + OFFH[:SN]):
        if 1 <= k < 308: o[:, HN + MN + j] = v[:, k - 1:k + 2].max(1)
    return o
if __name__ == '__main__':
    live.sing = sing; live.vocal = vocal; os.environ['SUNG'] = '1.1'; a, b = int(sys.argv[1]), int(sys.argv[2]); X, Y, I, G = [], [], [], []; t0 = time.time()
    for i in range(a, b):
        try: song, mixes, times, m, lead, T, vo, test, slow = live.make(i)
        except Exception as e: print(i, 'left out', repr(e)[:100], flush=True); continue
        r = np.random.default_rng(i)
        for k, x in enumerate(mixes):
            x = x / (np.abs(x.mean(1)).max() + 1e-9); M, S = fine(x.mean(1)), fine((x[:, 0] - x[:, 1]) / 2); n = len(M); up = np.maximum(0, np.diff(M.astype(np.int16), axis=0)).sum(1)
            for j, (s, e, p) in enumerate(times):
                p = int(p)
                if not 36 <= p <= 84: continue
                if j and times[j - 1][2] == p and s - times[j - 1][1] < .3:
                    c = int(round(s * slow[k] * FPS))
                    if HALF + 6 <= c < n - HALF - 7: X.append(picture(M, S, c + int(r.integers(-1, 2)), p)); Y.append(1); I.append(i); G.append(len(G))
                lo, hi = int((s + .09) * slow[k] * FPS), int((e - .07) * slow[k] * FPS)
                if hi - lo > 2:
                    c = r.integers(lo, hi, 24); c = c[(c >= HALF) & (c < n - HALF - 1)]; c = c[np.argsort(-up[np.minimum(len(up) - 1, c)])]; q = 2 if e - s < .5 else 4 if e - s < 1 else 7; pick = np.unique(np.concatenate([c[:max(1, q // 2)], r.choice(c, min(len(c), q - q // 2), replace=False)])) if len(c) else []
                    for t in pick: X.append(picture(M, S, int(t), p)); Y.append(0); I.append(i); G.append(len(G))
        if i % 20 == 0: print(i, len(Y), sum(Y), round(time.time() - t0), 's', flush=True)
    np.savez(sys.argv[3], x=np.stack(X), y=np.array(Y, np.int8), id=np.array(I))
