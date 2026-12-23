"""For each piece: what the note network and the singer network say at each sixteenth note, and the true melody. python3 melprep.py vnet.npz out.npz [first last]"""
import numpy as np, sys, glob, time
import jax, jax.numpy as jnp, vnet as v, feats
FPS = 22050 / 256; sig = lambda z: 1 / (1 + np.exp(-z))
def soft(z): e = np.exp(z - z.max(1, keepdims=True)); return e / e.sum(1, keepdims=True)
def at(P, t):                                 # P: rows with 21.5 each second; t: in frames (86 each second). A straight line between two rows
    q = np.clip((t / 2 - .5) / 2, 0, len(P) - 1.001); i = q.astype(int); f = (q - i)[:, None]; return P[i] * (1 - f) + P[i + 1] * f
def voice_steps(H, Z, t):
    """8 x 45 numbers for each step: the singer before, now, after; his starts before, now, after; the leading instrument now, and its starts. And 2 numbers: nobody sings, nothing leads"""
    a = soft(np.concatenate([H[..., 0], Z[:, :1]], 1)); l = soft(np.concatenate([H[..., 3], Z[:, 1:]], 1)); T = len(H); K = v.K; vo = sig(H[..., 1:3]).transpose(0, 2, 1).reshape(2 * T, K); lo = sig(H[..., 4:6]).transpose(0, 2, 1).reshape(2 * T, K); S = len(t); d = np.diff(t, append=2 * t[-1] - t[-2]); m = lambda P: sum(at(P, t + d * u) for u in (.15, .38, .62, .85)) / 4
    A, L = m(a), m(l); o, p = np.zeros((S, K)), np.zeros((S, K))
    for i in range(S): b = int(np.clip(np.ceil((t[i] - .45 * d[i]) / 2), 0, 2 * T - 1)); e = int(np.clip(np.floor((t[i] + .5 * d[i]) / 2) + 1, b + 1, 2 * T)); o[i] = vo[b:e].max(0); p[i] = lo[b:e].max(0)
    z = np.zeros((1, K)); f = lambda x: (np.concatenate([z, x[:-1]]), x, np.concatenate([x[1:], z])); return np.stack([*f(A[:, :K]), *f(o), L[:, :K], p], 1).astype(np.float32), np.stack([A[:, K], L[:, K]], 1).astype(np.float32)
def net_of(f): z = np.load(f); P0, S0 = v.init(); P = {k: jnp.asarray(z['P_' + k]) for k in P0}; S = {k: (jnp.asarray(z['m_' + k]), jnp.asarray(z['v_' + k])) for k in S0}; g = jax.jit(lambda P, S, u: v.net(P, S, u)); return lambda u: v.whole(g, P, S, u)
def lead_steps(la, lo, T):                    # the notes of the leading instrument at each step
    f = T * 22050 / 512; i = np.clip(np.round(f + 2).astype(int), 0, len(la) - 1); a = la[i].astype(int); o = np.zeros(len(T), int)
    for t in np.flatnonzero(lo): s = int(np.argmin(np.abs(f - t))); o[s] = lo[t]
    return a, o
if __name__ == '__main__':
    run = net_of(sys.argv[1]); F = sorted(glob.glob('live/*.npz')); lohi = [int(x) for x in sys.argv[3:5]] if len(sys.argv) > 4 else (0, 1 << 30); F = [f for f in F if lohi[0] <= int(f[-9:-4]) < lohi[1]]; out = {k: [] for k in ('N', 'Y', 'Z', 'a', 'o', 'id', 's', 'sung')}; t0 = time.time()
    for n, f in enumerate(F):
        try: z = np.load(f); u = np.concatenate([z['M'][0][:, 20:299], z['S'][0][:, 56:248]], 1)
        except Exception as e: continue
        H, Q = run(u); T = z['T']; t = T * FPS; r = np.random.default_rng(int(f[-9:-4])); t = t + r.normal(0, .5) + r.normal(0, .5, len(t)); d = 60 / float(z['bpm']) / 4 * FPS; N = feats.slices(z['A'].astype(np.float32) / 255, z['O'].astype(np.float32) / 255, t, d); Y, G = voice_steps(H, Q, t); m = z['mel'].astype(int); a, o = m[:, 0].copy(), m[:, 1].copy(); la, lo = z['la'], z['lo']
        if la.ndim == 2: la, lo = la[0], lo[0]
        if bool(z['sung']) and la.any():      # where nobody sings, the instrument has the melody
            b, c = lead_steps(la, lo, T); busy = np.convolve(a > 0, np.ones(5), 'same') > 0; a = np.where(~busy, b, a); o = np.where(~busy, c, o)
        S = len(T); out['N'].append((N * 255).astype(np.uint8)); out['Y'].append((Y * 255).astype(np.uint8)); out['Z'].append((G * 255).astype(np.uint8)); out['a'].append(a); out['o'].append(o); out['id'].append(np.full(S, int(f[-9:-4]))); out['s'].append(np.arange(S)); out['sung'].append(np.full(S, bool(z['sung'])))
        if n % 300 == 299: print(n + 1, 'of', len(F), round(time.time() - t0), 's', flush=True)
    np.savez(sys.argv[2], **{k: np.concatenate(x) for k, x in out.items()}); print(len(out['a']), 'pieces')
