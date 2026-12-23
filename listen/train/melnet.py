"""The small network that chooses the melody from what the note network and the singer network say. python3 melnet.py prep.npz out.npz"""
import numpy as np, jax, jax.numpy as jnp, sys, os, time
LOHI = (22, 80)
def longer(N, s):                             # what sounds and starts during the bar around each step
    a = N[:, 1].astype(np.float32); o = N[:, 4].astype(np.float32); st = np.flatnonzero(s == 0); L = np.zeros((len(N), 2, 88), np.uint8)
    for i, p in enumerate(st):
        e = st[i + 1] if i + 1 < len(st) else len(N); n = e - p; w = np.arange(n)
        for j, (v, r) in enumerate(((a, 8), (o, 16))): c = np.concatenate([np.zeros((1, 88)), np.cumsum(v[p:e], 0)]); lo, hi = np.maximum(0, w - r), np.minimum(n, w + r + 1); L[p:e, j] = (c[hi] - c[lo]) / (hi - lo)[:, None]
    return L
relu = lambda x: jnp.maximum(x, 0)
def net(P, x, y, z):                          # x: B x 8 x 88, y: B x 8 x 45 (from E2), z: B x 2 -> logits for 88 notes and none, twice: what sounds, what starts
    x = x / 255.; y = y / 255.; z = z / 255.; Y = jnp.zeros((x.shape[0], 8, 88)).at[:, :, 19:64].set(y); c = lambda q, w, p: jax.lax.conv_general_dilated(q, w, (1,), [(p, p)], dimension_numbers=('NCH', 'IOH', 'NCH')); h = relu(c(x, P['w'], 24) + c(Y, P['u'], 12) + P['b'][None, :, None] + P['pos'][None]); r = jnp.einsum('bkp,ko->bpo', h, P['v']) + P['pp'][None]
    g = jnp.concatenate([x[:, :, a:b].max(2) for a, b in ((0, 19), (19, 31), (31, 43), (43, 88))] + [y.max(2), z], 1); n = relu(g @ P['g'] + P['gb']) @ P['gv'] + P['gd']; return jnp.concatenate([r, n[:, None]], 1)
if __name__ == '__main__':
    H = int(os.environ.get('H', 32)); steps = int(os.environ.get('STEPS', 16000)); D = np.load(sys.argv[1]); s, ids = D['s'], D['id']; X = np.concatenate([D['N'], longer(D['N'], s)], 1); Y, Z = D['Y'], D['Z']; lab = lambda a: np.where(a > 0, a - 21, 88).astype(np.int32); L = np.stack([lab(D['a']), lab(D['o'])], 1); L[L < 0] = 88; val = ids % 10 == 7; tr = np.flatnonzero(~val); r = np.random.default_rng(0); print('steps to learn', len(tr), 'to test', val.sum(), 'notes start in', (L[:, 1] < 88).mean().round(3))
    ini = lambda *sh: jnp.asarray(r.normal(0, 1, sh) * np.sqrt(2 / np.prod(sh[:-1])), jnp.float32); P = dict(w=ini(8, H, 49) * .4, u=ini(8, H, 25) * .5, b=jnp.zeros(H), pos=jnp.zeros((H, 88)), v=ini(H, 2), pp=jnp.zeros((88, 2)), g=ini(42, 20), gb=jnp.zeros(20), gv=ini(20, 2), gd=jnp.zeros(2)); M = jax.tree.map(jnp.zeros_like, P); V = jax.tree.map(jnp.zeros_like, P)
    def loss(P, x, y, z, l): q = jax.nn.log_softmax(net(P, x, y, z), 1); return -jnp.mean(jnp.take_along_axis(q, l[:, None], 1)[:, 0] @ jnp.array([1., 1.3]))
    @jax.jit
    def upd(P, M, V, t, lr, *b):
        l, g = jax.value_and_grad(loss)(P, *b); M = jax.tree.map(lambda m, g: .9 * m + .1 * g, M, g); V = jax.tree.map(lambda v, g: .999 * v + .001 * g * g, V, g); c1, c2 = 1 - .9 ** t, 1 - .999 ** t; return jax.tree.map(lambda p, m, v: p - lr * (m / c1 / (jnp.sqrt(v / c2) + 1e-8) + 1e-4 * p), P, M, V), M, V, l
    t0 = time.time(); a = 0; f32 = lambda q: q.astype(np.float32)
    for t in range(1, steps + 1):
        i = np.sort(r.integers(0, len(tr), 160)); i = tr[i]; y = f32(Y[i]); z = f32(Z[i]); q = r.random(len(i)); weak = q < .15; y[weak] *= r.uniform(0, .7, (weak.sum(), 1, 1)).astype(np.float32); P, M, V, l = upd(P, M, V, t, 3e-3 * min(1, t / 200) * (1 - t / steps) ** .9 + 1e-6, f32(X[i]), y, z, L[i]); a = float(l) if t == 1 else .99 * a + .01 * float(l)
        if t % (steps // 4) == 0: print(f'  step {t}: loss {a:.4f}, {time.time() - t0:.0f} s', flush=True)
    vi = np.flatnonzero(val); f = jax.jit(net); q = np.concatenate([np.asarray(f(P, f32(X[vi[i:i + 512]]), f32(Y[vi[i:i + 512]]), f32(Z[vi[i:i + 512]]))) for i in range(0, len(vi), 512)]); sung = D['sung'][vi]
    for n, w in (('somebody sings', sung), ('only instruments', ~sung)):
        if not w.any(): continue
        for bias in (0, 1): z = q[w][:, :, 1].copy(); z[:, 88] -= bias; g = z.argmax(1); u = L[vi][w][:, 1]; tp = ((g == u) & (u < 88)).sum(); fp = ((g < 88) & (g != u)).sum(); fn = ((u < 88) & (g != u)).sum(); s_ = q[w][:, :, 0].argmax(1); k = L[vi][w][:, 0]; print(f'{n}, bias {bias}: starts F {2 * tp / max(1, 2 * tp + fp + fn):.3f} right {tp / max(1, tp + fp):.2f} found {tp / max(1, tp + fn):.2f}; what sounds is right in {(s_ == k)[k < 88].mean():.3f}')
    np.savez(sys.argv[2], **{'mel_' + k: np.asarray(v) for k, v in P.items()})
