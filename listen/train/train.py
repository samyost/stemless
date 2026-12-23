"""Trains the four small networks that turn frames into drums, bass, melody and chords. Writes nets.npz."""
import numpy as np, jax, jax.numpy as jnp, time, sys, os; HD = int(os.environ.get("HD", 96))
Z = np.load('/tmp/prep.npz'); ids = Z['id']; val = ids % 11 == 5; rng = np.random.default_rng(0); print('steps', (~val).sum(), 'to learn,', val.sum(), 'to test')
relu = lambda x: jnp.maximum(x, 0)
def adam(loss, P, data, steps, lr=2e-3, bs=256, wd=1e-4, name=''):
    n = len(data[0]); M = jax.tree.map(jnp.zeros_like, P); V = jax.tree.map(jnp.zeros_like, P)
    @jax.jit
    def upd(P, M, V, t, lr, *b):
        l, g = jax.value_and_grad(loss)(P, *b); M = jax.tree.map(lambda m, g: .9 * m + .1 * g, M, g); V = jax.tree.map(lambda v, g: .999 * v + .001 * g * g, V, g); c1, c2 = 1 - .9 ** t, 1 - .999 ** t
        return jax.tree.map(lambda p, m, v: p - lr * (m / c1 / (jnp.sqrt(v / c2) + 1e-8) + wd * p), P, M, V), M, V, l
    t0 = time.time(); a = 0
    for t in range(1, steps + 1):
        i = np.sort(rng.integers(0, n, bs)); b = [jnp.asarray(d[i].astype(np.float32) if d.dtype != np.int32 else d[i]) for d in data]; P, M, V, l = upd(P, M, V, t, lr * min(1, t / 200) * (1 - t / steps) ** .9 + 1e-6, *b); a = .99 * a + .01 * float(l) if t > 1 else float(l)
        if t % (steps // 4) == 0: print(f'  {name} step {t}: loss {a:.4f}, {time.time() - t0:.0f} s', flush=True)
    return P
def init(*sh): return jnp.asarray(rng.normal(0, 1, sh) * np.sqrt(2 / np.prod(sh[:-1])), jnp.float32)
F1 = lambda tp, fp, fn: 2 * tp / max(1, 2 * tp + fp + fn)
out = {}; what = sys.argv[1:] or ['drums', 'bass', 'mel', 'chords']
# ---------- drums
if 'drums' in what:
    X, Y = Z['D'], Z['dr'].astype(np.float32); tr = np.flatnonzero(~val)
    f = lambda P, x: relu(x @ P['a'] + P['b']) @ P['c'] + P['d']
    def loss(P, x, y): z = f(P, x + 0); return jnp.mean(relu(z) - z * y + jnp.log1p(jnp.exp(-jnp.abs(z)))) * 3
    P = adam(loss, dict(a=init(288, HD), b=jnp.zeros(HD), c=init(HD, 3), d=jnp.zeros(3)), (X[tr], Y[tr]), int(os.environ.get("STEPS", 12000)), name='drums'); q = np.asarray(f(P, jnp.asarray(X[val].astype(np.float32)))); y = Y[val] > 0
    for k, n in enumerate(('kick', 'snare', 'hat')): best = max((F1((g := q[:, k] > th)[y[:, k]].sum(), (g & ~y[:, k]).sum(), (~g & y[:, k]).sum()), th) for th in np.arange(-3, 3, .25)); print(f'{n}: F {best[0]:.3f} at {best[1]:.2f}')
    out.update({'dr_' + k: np.asarray(v) for k, v in P.items()})
# ---------- bass and melody: one small network looks at each note and its neighbours
def longer(N, s):                            # what sounds and starts here during the bar around this step
    a = N[:, 1].astype(np.float32); o = N[:, 4].astype(np.float32); st = np.flatnonzero(s == 0); L = np.zeros((len(N), 2, 88), np.uint8)
    for i, p in enumerate(st):
        e = st[i + 1] if i + 1 < len(st) else len(N); n = e - p; w = np.arange(n)
        for j, (v, r) in enumerate(((a, 8), (o, 16))): c = np.concatenate([np.zeros((1, 88)), np.cumsum(v[p:e], 0)]); lo, hi = np.maximum(0, w - r), np.minimum(n, w + r + 1); L[p:e, j] = (c[hi] - c[lo]) / (hi - lo)[:, None]
    return L
if 'bass' in what or 'mel' in what: N8 = np.concatenate([Z['N'], longer(Z['N'], Z['s'])], 1); print('inputs', N8.shape)
def pitch_net(P, x):                         # x: B x 8 x 88 -> logits for 88 notes and "none", twice: what sounds, what starts
    x = x / 255.; h = jax.lax.conv_general_dilated(x, P['w'], (1,), [(24, 24)], dimension_numbers=('NCH', 'IOH', 'NCH')) + P['b'][None, :, None] + P['pos'][None]; h = relu(h); y = jnp.einsum('bkp,ko->bpo', h, P['v']) + P['pp'][None]
    g = jnp.concatenate([x[:, :, a:b].max(2) for a, b in ((0, 19), (19, 31), (31, 43), (43, 88))], 1); n = relu(g @ P['g'] + P['gb']) @ P['gv'] + P['gd']; return jnp.concatenate([y, n[:, None]], 1)
def train_pitch(key, target, H=20, steps=9000):
    tr = np.flatnonzero(~val); lab = lambda a: np.where(a > 0, a - 21, 88).astype(np.int32); y = np.stack([lab(target[:, 0]), lab(target[:, 1])], 1)
    def loss(P, x, y): z = jax.nn.log_softmax(pitch_net(P, x), 1); return -jnp.mean(jnp.take_along_axis(z, y[:, None], 1)[:, 0] @ jnp.array([1., 1.3]))
    P = dict(w=init(8, H, 49) * .5, b=jnp.zeros(H), pos=jnp.zeros((H, 88)), v=init(H, 2), pp=jnp.zeros((88, 2)), g=init(32, 16), gb=jnp.zeros(16), gv=init(16, 2), gd=jnp.zeros(2)); P = adam(loss, P, (N8[tr], y[tr]), steps, lr=3e-3, bs=128, name=key)
    vi = np.flatnonzero(val); f = jax.jit(pitch_net); q = np.concatenate([np.asarray(f(P, jnp.asarray(N8[vi[i:i + 512]].astype(np.float32)))) for i in range(0, len(vi), 512)]); a, b = y[vi, 0], y[vi, 1]; g = q[:, :, 0].argmax(1); on = a < 88; sung = ids[vi] >= 10000
    for n, w in (('instruments', ~sung), ('singing', sung)): z = q[w][:, :, 1].argmax(1); u = b[w]; print(f'   {key}, {n}: starts F {F1(((z == u) & (u < 88)).sum(), ((z < 88) & (z != u)).sum(), ((u < 88) & (z != u)).sum()):.3f}, sounds right {(g[w] == a[w])[on[w]].mean():.3f}')
    print(f'{key}: what sounds: {(g == a)[on].mean():.3f} of the steps with a note are right, {((g % 12 == a % 12) & (g < 88))[on].mean():.3f} without the octave; silence is right in {(g == 88)[~on].mean():.3f}')
    for bias in (-1, 0, 1): z = q[:, :, 1].copy(); z[:, 88] -= bias; g = z.argmax(1); tp = ((g == b) & (b < 88)).sum(); fp = ((g < 88) & (g != b)).sum(); fn = ((b < 88) & (g != b)).sum(); print(f'   starts with the right note: F {F1(tp, fp, fn):.3f} (bias {bias})')
    out.update({key + '_' + k: np.asarray(v) for k, v in P.items()}); return P
if 'bass' in what: train_pitch('bass', Z['bass'], H=int(os.environ.get('HB', 24)), steps=int(os.environ.get('SB', 14000)))
if 'mel' in what: train_pitch('mel', Z['mel'], H=int(os.environ.get('HM', 36)), steps=int(os.environ.get('SM', 20000)))
# ---------- chords: 8 steps at a time; the same network for all 12 root notes
if 'chords' in what:
    n8 = len(ids) // 8; A = Z['N'][:n8 * 8].reshape(n8, 8, 6, 88).astype(np.float32) / 255; a = np.concatenate([A[:, :, 1].mean(1)[:, None], A[:, :, 4].max(1)[:, None]], 1); pc = (np.arange(88) + 21) % 12; m = np.arange(88) + 21; regs = [(m < 41), (m >= 41) & (m < 53), (m >= 53) & (m < 72), (m >= 72)]
    X = np.stack([np.stack([a[:, c][:, r & (pc == k)].sum(1) for k in range(12)], 1) for c in (0, 1) for r in regs], 1); X = X / (X.sum(2, keepdims=True).max(1, keepdims=True) + .5); y = Z['ch'][:n8 * 8].reshape(n8, 8, 2)[:, 0]; v8 = val[:n8 * 8:8]; ok = y[:, 0] >= 0; lab = (y[:, 0] * 12 + y[:, 1]).astype(np.int32)
    def chord_net(P, x): R = jnp.stack([jnp.roll(x, -r, 2) for r in range(12)], 1).reshape(x.shape[0], 12, -1); return (relu(R @ P['a'] + P['b']) @ P['c'] + P['d']).reshape(x.shape[0], 144)
    def loss(P, x, y): return -jnp.mean(jnp.take_along_axis(jax.nn.log_softmax(chord_net(P, x), 1), y[:, None], 1))
    tr = np.flatnonzero(ok & ~v8); P = adam(loss, dict(a=init(96, 32), b=jnp.zeros(32), c=init(32, 12), d=jnp.zeros(12)), (X[tr].astype(np.float32), lab[tr]), 12000, name='chords'); vi = np.flatnonzero(ok & v8); g = np.asarray(chord_net(P, jnp.asarray(X[vi], jnp.float32))).argmax(1); t = lab[vi]
    third = lambda t: np.array([0, 0, 0, 0, 1, 2, 1, 2, 1, 1, 2, 2])[t % 12]; print(f'chords: all right {(g == t).mean():.3f}, root note right {(g // 12 == t // 12).mean():.3f}, root and major or minor right {((g // 12 == t // 12) & (third(g) == third(t))).mean():.3f}'); out.update({'ch_' + k: np.asarray(v) for k, v in P.items()})
import os
if os.path.exists('nets.npz'): out = {**dict(np.load('nets.npz')), **out}
np.savez('nets.npz', **out); print('saved', sum(v.size for v in out.values()), 'numbers')
