"""The drums of 8 bars, folded into 2 bars, and a small network that knows how beats usually look. Adds pt_* to nets.npz.
Half of the examples are real windows of the made-up songs. In the other half, a new beat takes the place of the old one: each step gets numbers from a step of the same song with the same drums."""
import numpy as np, jax, jax.numpy as jnp, sys, os, time
Z = np.load('/tmp/prep.npz'); P = dict(np.load('nets.npz')); ids = Z['id']; relu = lambda x: jnp.maximum(x, 0); r = np.random.default_rng(1)
L = np.concatenate([np.asarray(relu(jnp.asarray(Z['D'][i:i + 8192].astype(np.float32)) @ P['dr_a'] + P['dr_b']) @ P['dr_c'] + P['dr_d']) for i in range(0, len(ids), 8192)]); Y = Z['dr'] > 0
songs = [(int(i), L[ids == i], Y[ids == i]) for i in np.unique(ids)] if len(np.unique(ids)) < 200 else None
if songs is None: cut = np.flatnonzero(np.diff(ids)) + 1; songs = [(int(ids[a]), L[a:b], Y[a:b]) for a, b in zip(np.r_[0, cut], np.r_[cut, len(ids)])]
val = [s for s in songs if s[0] % 11 == 5]; tr = [s for s in songs if s[0] % 11 != 5]; print(len(tr), 'songs to learn,', len(val), 'to test')
def feats(l):                                # l: repeats x 32 x 3
    c = np.clip(l, -8, 8); return np.concatenate([c.mean(0).reshape(-1) / 4, (1 / (1 + np.exp(-c))).mean(0).reshape(-1)])
def window(s, o): i, l, y = s; a = o * 16; n = (len(l) - a) // 32; n = min(4, n); l = l[a:a + 32 * n].reshape(n, 32, 3); y = y[a:a + 32 * n].reshape(n, 32, 3); return feats(l), (y.mean(0) >= .5).reshape(-1).astype(np.float32)
G = np.array([.3, 1, 1, 1.5, .2, 1, 1, 2, 1, 1.5, 1.3, 1.2, .2, 1, 1.5, 1.5])    # where soft extra strokes of the snare are usual
def beat(r):
    """a new beat of two bars"""
    y = np.zeros((32, 3), bool); k = r.random()
    base = [0] if k < .12 else [0, 8] if k < .45 else [0, 4, 8, 12] if k < .62 else [0, 10] if k < .74 else [0, 6] if k < .8 else [0, 3, 6] if k < .84 else [0, 8, 10] if k < .92 else list(r.integers(0, 16, r.integers(1, 5)))
    for b in (0, 16): y[[b + q for q in base], 0] = True
    w = np.array([1, .5, 1.6, 1, .8, .4, 2, 1.1, 1.5, .6, 2.4, 1.1, .7, .4, 1.8, 1]); 
    if r.random() < .6: q = r.choice(16, r.integers(1, 4), replace=False, p=w / w.sum()); y[q, 0] = y[q + 16, 0] = True
    k = r.random(); sn = [4, 12] if k < .74 else [8] if k < .86 else [12] if k < .89 else [] if k < .94 else list(r.integers(0, 16, r.integers(1, 5)))
    for b in (0, 16): y[[b + q for q in sn], 1] = True
    if r.random() < .3: q = r.choice(16, r.integers(1, 4), replace=False, p=G / G.sum()); y[q, 1] = y[q + 16, 1] = True
    if r.random() < .5: y[y[:, 1], 0] &= r.random() < .5
    k = r.random(); h = list(range(0, 16, 2)) if k < .4 else list(range(16)) if k < .58 else [0, 4, 8, 12] if k < .66 else [2, 6, 10, 14] if k < .78 else [] if k < .84 else [q for q in range(16) if q % 4 != 1] if k < .9 else list(np.flatnonzero(r.random(16) < r.uniform(.3, .9)))
    for b in (0, 16): y[[b + q for q in h], 2] = True
    for _ in range(int(r.choice([0, 0, 0, 1, 2, 3]))): a = int(r.integers(32)); j = int(r.choice(3, p=[.5, .2, .3])); y[a, j] ^= True
    return y
def slow(r):                                 # a slow song can look as if it had two times its tempo: then one bar of it takes two bars
    t = np.zeros((32, 3), bool); t[::2] = beat(r)[:16]; return t
def transplant(s, r):
    i, l, y = s; has = y.any(0); t = slow(r) if r.random() < .14 else beat(r); t[:, ~has] = False; o = np.zeros((4, 32, 3), np.float32); lost = np.array([bool((~y[:, j]).any()) for j in range(3)])
    for j in range(3):
        for v in (False, True):
            at = np.flatnonzero(t[:, j] == v); 
            if not len(at): continue
            for a in at:
                same = np.flatnonzero((y == t[a]).all(1)); 
                if len(same) < 3: same = np.flatnonzero(y[:, j] == v)
                if not len(same): return None
                o[:, a, j] = l[r.choice(same, 4), j]
    return feats(o), t.reshape(-1).astype(np.float32)
t0 = time.time(); X, T = [], []
for s in tr: [(X.append(q[0]), T.append(q[1])) for q in (window(s, o) for o in range(5))]; [(X.append(q[0]), T.append(q[1])) for q in (transplant(s, r) for _ in range(8 if s[2].any() else 0)) if q]
VX, VT = map(np.array, zip(*[window(s, o) for s in val for o in range(5)])); UX, UT = map(np.array, zip(*[q for q in (transplant(s, r) for s in val for _ in range(8 if s[2].any() else 0)) if q])); X, T = np.array(X, np.float32), np.array(T, np.float32); print(X.shape, VX.shape, UX.shape, f'{time.time() - t0:.0f} s')
H = int(os.environ.get('HP', 64)); init = lambda *sh: jnp.asarray(r.normal(0, 1, sh) * np.sqrt(2 / sh[0]), jnp.float32); f = lambda p, x: relu(x @ p['a'] + p['b']) @ p['c'] + x[:, :96] * p['s'][None] + x[:, 96:] * p['u'][None] + p['d']
def loss(p, x, y, k): x = x + .06 * jax.random.normal(k, x.shape); z = f(p, x); return jnp.mean(relu(z) - z * y + jnp.log1p(jnp.exp(-jnp.abs(z)))) * 20
p = dict(a=init(192, H), b=jnp.zeros(H), c=init(H, 96) * .1, s=jnp.ones(96) * 2, u=jnp.ones(96) * 2, d=-jnp.ones(96)); M = jax.tree.map(jnp.zeros_like, p); V = jax.tree.map(jnp.zeros_like, p); N = int(os.environ.get('STEPS', 12000))
@jax.jit
def upd(p, M, V, t, lr, x, y, k):
    l, g = jax.value_and_grad(loss)(p, x, y, k); M = jax.tree.map(lambda m, g: .9 * m + .1 * g, M, g); V = jax.tree.map(lambda v, g: .999 * v + .001 * g * g, V, g); return jax.tree.map(lambda q, m, v: q - lr * (m / (1 - .9 ** t) / (jnp.sqrt(v / (1 - .999 ** t)) + 1e-8) + 3e-4 * q), p, M, V), M, V, l
F1 = lambda g, y: 2 * (g & y).sum() / max(1, g.sum() + y.sum())
def report(n, z, y):
    z = z.reshape(-1, 32, 3); y = y.reshape(-1, 32, 3) > 0; print(n, ' '.join(f"{k} {F1(z[:, :, j] > 0, y[:, :, j]):.3f}" for j, k in enumerate(('kick', 'snare', 'hat'))))
def simple(X):                               # the rule that the page used before
    o = np.zeros((len(X), 32, 3)); m = X[:, :96].reshape(-1, 32, 3) * 4; q = np.sort(m, 1); low = q[:, :16].mean(1); top = q[:, -3:].mean(1); th = np.minimum(0, np.maximum(-3.2, top * .55 + low * .45)); return np.where((m > th[:, None]) & (top[:, None] > -2.6), 1., -1.)
key = jax.random.PRNGKey(0)
for t in range(1, N + 1):
    i = r.integers(0, len(X), 256); key, k = jax.random.split(key); p, M, V, l = upd(p, M, V, t, 2e-3 * min(1, t / 200) * (1 - t / N) + 1e-6, X[i], T[i], k)
    if t % (N // 4) == 0: print(f'step {t}: loss {float(l):.3f}, {time.time() - t0:.0f} s', flush=True)
for n, x, y in (('made-up songs', VX, VT), ('new beats', UX, UT)): report(n + ', simple rule:', simple(x), y); report(n + ', network:    ', np.asarray(f(p, jnp.asarray(x, jnp.float32))), y)
P.update({'pt_' + k: np.asarray(v, np.float32) for k, v in p.items()}); np.savez('nets.npz', **P)
