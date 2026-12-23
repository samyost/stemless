"""When do the chords start? A small network looks at each sixteenth note, with the root note of the chord turned to C. Adds hi_* to nets.npz"""
import numpy as np, jax, jax.numpy as jnp, gen, time, os
Z = np.load('/tmp/prep.npz'); P = dict(np.load('nets.npz')); ids = Z['id']; relu = lambda x: jnp.maximum(x, 0); r = np.random.default_rng(2); t0 = time.time()
cut = np.flatnonzero(np.diff(ids)) + 1; row = list(zip(np.r_[0, cut], np.r_[cut, len(ids)])); y = np.full(len(ids), -1, np.int8)
for a, b in row:                             # the truth again: compose() makes the same song from the same number
    s = gen.compose(np.random.default_rng(70000 + int(ids[a]))); on = {x[1] for x in s['extra'] if x[0] == 'ch'} or {x[1] for x in s['extra'] if x[0] == 'ch2'}
    if on: q = np.zeros(b - a, np.int8); q[[k for k in on if k < b - a]] = 1; y[a:b] = q
print('songs', len(row), 'steps with chords', (y >= 0).sum(), 'hits', (y == 1).sum(), f'{time.time() - t0:.0f} s', flush=True)
L = np.concatenate([np.asarray(relu(jnp.asarray(Z['D'][i:i + 8192].astype(np.float32)) @ P['dr_a'] + P['dr_b']) @ P['dr_c'] + P['dr_d']) for i in range(0, len(ids), 8192)])
ZONE = ((19, 31), (31, 43), (43, 55)); N = Z['N']; root = Z['ch'][:, 0]
def feats(N, root, L):
    o = N[:, 4].astype(np.float32) / 255; a = N[:, 1].astype(np.float32) / 255; b = N[:, 0].astype(np.float32) / 255; up = np.maximum(0, a - b); n = len(o); out = []
    for v in (o, up):
        for lo, hi in ZONE:
            c = np.zeros((n, 12), np.float32)
            for k in range(lo, hi): c[np.arange(n), (k + 21 - root) % 12] += v[:, k]
            out.append(c)
    out.append(np.clip(L, -8, 8) / 8); out.append(np.stack([o[:, :19].max(1), o[:, 55:].max(1), o[:, 19:55].sum(1) / 4, up[:, 19:55].sum(1) / 4], 1)); return np.concatenate(out, 1)
ok = (y >= 0) & (root >= 0); X1 = np.zeros((len(ids), 79), np.float32); X1[ok] = feats(N[ok], root[ok].astype(int), L[ok]); X = np.concatenate([X1, np.roll(X1, 1, 0)[:, 72:], np.roll(X1, -1, 0)[:, 72:], np.roll(X1[:, :72].reshape(-1, 6, 12).sum(2), 1, 0), np.roll(X1[:, :72].reshape(-1, 6, 12).sum(2), -1, 0)], 1); K = X.shape[1]; print('features', K); val = ids % 11 == 5; tr = np.flatnonzero(ok & ~val); H = int(os.environ.get('HH', 32)); init = lambda *sh: jnp.asarray(r.normal(0, 1, sh) * np.sqrt(2 / sh[0]), jnp.float32)
f = lambda p, x: relu(x @ p['a'] + p['b']) @ p['c'] + p['d']; loss = lambda p, x, y: jnp.mean(relu(f(p, x)) - f(p, x) * y + jnp.log1p(jnp.exp(-jnp.abs(f(p, x))))) * 5
p = dict(a=init(K, H), b=jnp.zeros(H), c=init(H), d=jnp.zeros(())); M = jax.tree.map(jnp.zeros_like, p); V = jax.tree.map(jnp.zeros_like, p); T = int(os.environ.get('STEPS', 16000))
@jax.jit
def upd(p, M, V, t, lr, x, y):
    l, g = jax.value_and_grad(loss)(p, x, y); M = jax.tree.map(lambda m, g: .9 * m + .1 * g, M, g); V = jax.tree.map(lambda v, g: .999 * v + .001 * g * g, V, g); return jax.tree.map(lambda q, m, v: q - lr * (m / (1 - .9 ** t) / (jnp.sqrt(v / (1 - .999 ** t)) + 1e-8) + 1e-4 * q), p, M, V), M, V, l
for t in range(1, T + 1): i = r.choice(tr, 256); p, M, V, l = upd(p, M, V, t, 2e-3 * min(1, t / 200) * (1 - t / T) + 1e-6, X[i], y[i].astype(np.float32))
z = np.asarray(f(p, jnp.asarray(X))); F1 = lambda g, y: 2 * (g & y).sum() / max(1, g.sum() + y.sum()); v = ok & val; print('each step: F', *[f'{F1(z[v] > th, y[v] == 1):.3f} at {th}' for th in (-1, -.5, 0, .5)])
A, B, G = [], [], []                         # folded: 8 bars, 16 places
TONES = [0, 3, 4, 7, 10, 11]; own = np.zeros(len(ids), np.float32); o = N[:, 4].astype(np.float32) / 255
for k in range(28, 60): m = np.isin((k + 21 - root) % 12, TONES) & ok; own[m] += np.maximum(0, o[m, k] - .25)
for a, b in row:
    if ids[a] % 11 != 5 or y[a] < 0: continue
    for q in (0, 64): w = slice(a + q, a + q + 128); A.append(z[w].reshape(8, 16).mean(0)); B.append(y[w].reshape(8, 16).mean(0) >= .5); G.append(own[w].reshape(8, 16).sum(0))
A, B, G = map(np.array, (A, B, G)); top = G.max(1, keepdims=True); old = (top > 1.2) & (G > .45 * top); old[:, 0] |= True; print('folded: the rule before', f'{F1(old, B):.3f}', '| network', *[f'{F1(A > th, B):.3f} at {th}' for th in (-1.5, -1, -.5, 0, .5)])
P.update({'hi_' + k: np.asarray(v, np.float32).reshape(-1) if k == 'd' else np.asarray(v, np.float32) for k, v in p.items()}); np.savez('nets.npz', **P); print(f'{time.time() - t0:.0f} s')
