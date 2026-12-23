"""The drums and the bass again, from both kinds of made-up music. python3 small.py old.npz new.npz nets.npz out.npz [bass drums]"""
import numpy as np, jax, jax.numpy as jnp, time, sys, os
A, B, W = np.load(sys.argv[1]), np.load(sys.argv[2]), dict(np.load(sys.argv[3])); what = sys.argv[5:] or ['bass', 'drums']; rng = np.random.default_rng(int(os.environ.get('SEED', 1))); relu = lambda x: jnp.maximum(x, 0); F1 = lambda tp, fp, fn: 2 * tp / max(1, 2 * tp + fp + fn)
s, ids = (np.concatenate([A[k], B[k]]) for k in ('s', 'id')); D = np.concatenate([A['D'], B['D']]); new = np.arange(len(s)) >= len(A['s']); val = np.where(new, ids % 10 == 7, ids % 11 == 5); out = dict(W); STEPS = int(os.environ.get('STEPS', 14000)); ini = lambda *sh: jnp.asarray(rng.normal(0, 1, sh) * np.sqrt(2 / np.prod(sh[:-1])), jnp.float32)
def longer(N, s):
    a = N[:, 1].astype(np.float32); o = N[:, 4].astype(np.float32); st = np.flatnonzero(s == 0); L = np.zeros((len(N), 2, 88), np.uint8)
    for i, p in enumerate(st):
        e = st[i + 1] if i + 1 < len(st) else len(N); n = e - p; w = np.arange(n)
        for j, (v, r) in enumerate(((a, 8), (o, 16))): c = np.concatenate([np.zeros((1, 88)), np.cumsum(v[p:e], 0)]); lo, hi = np.maximum(0, w - r), np.minimum(n, w + r + 1); L[p:e, j] = (c[hi] - c[lo]) / (hi - lo)[:, None]
    return L
def adam(loss, P, data, steps, lr, bs, name, share=.6):
    """share: how much of each batch is the realistic music"""
    M = jax.tree.map(jnp.zeros_like, P); V = jax.tree.map(jnp.zeros_like, P); a0, a1 = np.flatnonzero(~val & ~new), np.flatnonzero(~val & new); k = int(bs * share)
    @jax.jit
    def upd(P, M, V, t, lr, *b):
        l, g = jax.value_and_grad(loss)(P, *b); M = jax.tree.map(lambda m, g: .9 * m + .1 * g, M, g); V = jax.tree.map(lambda v, g: .999 * v + .001 * g * g, V, g); c1, c2 = 1 - .9 ** t, 1 - .999 ** t
        return jax.tree.map(lambda p, m, v: p - lr * (m / c1 / (jnp.sqrt(v / c2) + 1e-8) + 1e-4 * p), P, M, V), M, V, l
    t0 = time.time(); a = 0
    for t in range(1, steps + 1):
        i = np.concatenate([a0[rng.integers(0, len(a0), bs - k)], a1[rng.integers(0, len(a1), k)]]); P, M, V, l = upd(P, M, V, t, lr * min(1, t / 200) * (1 - t / steps) ** .9 + 1e-6, *[jnp.asarray(d[i].astype(np.float32) if d.dtype != np.int32 else d[i]) for d in data]); a = .99 * a + .01 * float(l) if t > 1 else float(l)
        if t % (steps // 4) == 0: print(f'  {name} step {t}: loss {a:.4f}, {time.time() - t0:.0f} s', flush=True)
    return P
def pitch_net(P, x, e):                       # e: the loudness of 36 bands around the step
    x = x / 255.; h = jax.lax.conv_general_dilated(x, P['w'], (1,), [(24, 24)], dimension_numbers=('NCH', 'IOH', 'NCH')) + P['b'][None, :, None] + P['pos'][None]; h = relu(h); y = jnp.einsum('bkp,ko->bpo', h, P['v']) + P['pp'][None]
    g = jnp.concatenate([x[:, :, a:b].max(2) for a, b in ((0, 19), (19, 31), (31, 43), (43, 88))], 1); n = relu(g @ P['g'] + P['gb']) @ P['gv'] + P['gd'] + relu(e @ P['e'] + g @ P['eg'] + P['eb']) @ P['ev']; return jnp.concatenate([y, n[:, None]], 1)
if 'bass' in what:
    N = np.concatenate([A['N'], B['N']]); X = np.concatenate([N, longer(N, s)], 1); b = np.concatenate([A['bass'], B['bass']]); lab = lambda a: np.where(a > 0, a - 21, 88).astype(np.int32); y = np.stack([lab(b[:, 0]), lab(b[:, 1])], 1); HE = int(os.environ.get('HE', 32)); P0 = {k: jnp.asarray(W['bass_' + k]) for k in ('w', 'b', 'pos', 'v', 'pp', 'g', 'gb', 'gv', 'gd')}
    P0.update({k: jnp.asarray(W['bass_' + k]) for k in ('e', 'eg', 'eb', 'ev')} if 'bass_e' in W else dict(e=ini(288, HE), eg=ini(32, HE) * .3, eb=jnp.zeros(HE), ev=ini(HE, 2) * .1)); f = jax.jit(pitch_net)
    keep = np.ones(len(D), np.float32) if not os.environ.get('DROP') else (rng.random(len(D)) > float(os.environ['DROP'])).astype(np.float32)       # DROP: this share of the steps does not see the bands, so that the network also learns without them
    def loss(P, x, e, y, k): e = e * k[:, None]; z = jax.nn.log_softmax(pitch_net(P, x, e), 1); return -jnp.mean(jnp.take_along_axis(z, y[:, None], 1)[:, 0] @ jnp.array([1., 1.3]))
    def test(P, name):
        for n, w in (('old music', ~new), ('realistic', new)): vi = np.flatnonzero(val & w); q = np.concatenate([np.asarray(f(P, jnp.asarray(X[vi[i:i + 512]].astype(np.float32)), jnp.asarray(D[vi[i:i + 512]].astype(np.float32)))) for i in range(0, len(vi), 512)]); a, u = y[vi, 0], y[vi, 1]; g = q[:, :, 0].argmax(1); on = a < 88; z = q[:, :, 1].argmax(1); print(f'   {name}, {n}: starts F {F1(((z == u) & (u < 88)).sum(), ((z < 88) & (z != u)).sum(), ((u < 88) & (z != u)).sum()):.3f} right {((z == u) & (u < 88)).sum() / (z < 88).sum():.2f} found {((z == u) & (u < 88)).sum() / (u < 88).sum():.2f}; any start F {F1(((z < 88) & (u < 88)).sum(), ((z < 88) & (u == 88)).sum(), ((z == 88) & (u < 88)).sum()):.3f}; sounds right {(g == a)[on].mean():.3f}', flush=True)
    test(P0, 'before'); P = adam(loss, P0, (X, D, y, keep), STEPS, 3e-3, 160, 'bass'); test(P, 'after'); out.update({'bass_' + k: np.asarray(v) for k, v in P.items()})
if 'drums' in what:
    Y = np.concatenate([A['dr'], B['dr']]).astype(np.float32); f = jax.jit(lambda P, x: relu(x @ P['a'] + P['b']) @ P['c'] + P['d']); P0 = {k: jnp.asarray(W['dr_' + k]) for k in 'abcd'}
    def loss(P, x, y): z = f(P, x); return jnp.mean(relu(z) - z * y + jnp.log1p(jnp.exp(-jnp.abs(z)))) * 3
    def test(P, name):
        for n, w in (('old music', ~new), ('realistic', new)): vi = np.flatnonzero(val & w); q = np.asarray(f(P, jnp.asarray(D[vi].astype(np.float32)))); y = Y[vi] > 0; print(f'   {name}, {n}:', '  '.join(f"{k} F {F1(((q[:, j] > 0) & y[:, j]).sum(), ((q[:, j] > 0) & ~y[:, j]).sum(), ((q[:, j] <= 0) & y[:, j]).sum()):.3f}" for j, k in enumerate(('kick', 'snare', 'hat'))), flush=True)
    test(P0, 'before'); P = adam(loss, P0, (D, Y), STEPS, 1.5e-3, 256, 'drums'); test(P, 'after'); out.update({'dr_' + k: np.asarray(v) for k, v in P.items()})
np.savez(sys.argv[4], **out)
