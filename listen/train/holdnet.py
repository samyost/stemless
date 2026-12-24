"""The very small network that hears if a new syllable starts while a singer holds a note. All 16 overtones share the same weights: each one looks at its own line and at the places beside it, and then they vote.
It must not learn the made-up singers by heart, so overtones are missing, and noise hides others. python3 holdnet.py hold.npz a.npz b.npz ...: writes hold.npz from the files of hold.py"""
import numpy as np, jax, jax.numpy as jnp, sys, time
import hold as hd
HN, MN = hd.HN, hd.MN; HU = 18; W = 2 * HU + 1; C0 = hd.HALF - HU; MI = np.minimum(MN - 1, np.arange(HN)); relu = lambda x: jnp.maximum(x, 0); H1, H2, H3, STEPS, B, WD = 16, 12, 12, 2000, 512, 3e-3
def prep(x):                                  # x: B x frames x lines, 0..255 -> B x 16 x 75: the line, the places beside it, and how strong it is
    v = x[:, C0:C0 + W].astype(np.float32) / 2.55 - 80; h = v[:, :, :HN]; m = v[:, :, HN:HN + MN]; b = np.maximum(m[:, :, MI], m[:, :, np.maximum(0, MI - 1)]); med = np.median(h, 1, keepdims=True); top = np.sort(med, 2)[:, :, -3:].mean(2, keepdims=True)
    return np.concatenate([np.clip((h - med) / 12, -2.5, 1.5), np.clip((b - med) / 12, -3, 1.5), np.clip((med - top) / 20, -2.5, .5)], 1).transpose(0, 2, 1).astype(np.float32)
def worse(r, x):                              # other sounds hide some of the overtones
    x = x.astype(np.float32); n = len(x); on = r.uniform(0, 1, (n, 1, 1)) < .5; top = x[:, :, :HN].max((1, 2), keepdims=True); f = top - r.uniform(20, 150, (n, 1, x.shape[2])); x = np.where(on, np.maximum(x, f + r.normal(0, 4, x.shape)), x); x = x + r.normal(0, 14, x.shape); m = r.random((n, 1, x.shape[2])) < .4; return prep(np.where(m & (np.arange(x.shape[2]) > 0), 0, x))
def net(P, x):
    q = relu(x @ P['a'] + P['b'] + P['pos'][None]); q = relu(q @ P['c'] + P['d']); w = jax.nn.softmax((q @ P['w'])[..., 0] + P['ws'] * x[..., -1], 1); z = jnp.concatenate([(q * w[..., None]).sum(1), q.max(1)], 1); return (relu(z @ P['e'] + P['f']) @ P['g'])[:, 0] + P['h']
def auc(p, n): a = np.concatenate([p, n]); r = np.empty(len(a)); r[np.argsort(a)] = np.arange(1, len(a) + 1); return (r[:len(p)].sum() - len(p) * (len(p) + 1) / 2) / (len(p) * len(n))
if __name__ == '__main__':
    D = [np.load(f) for f in sys.argv[2:]]; x = np.concatenate([d['x'] for d in D]); y = np.concatenate([d['y'] for d in D]); ids = np.concatenate([d['id'] for d in D]); te = ids % 10 == 7; tr = np.flatnonzero(~te); pos = tr[y[tr] == 1]; neg = tr[y[tr] == 0]; r = np.random.default_rng(0); ini = lambda *s: jnp.asarray(r.normal(0, 1, s) * np.sqrt(2 / s[0]), jnp.float32)
    P = dict(a=ini(2 * W + 1, H1) * .7, b=jnp.zeros(H1), pos=jnp.zeros((HN, H1)), c=ini(H1, H2), d=jnp.zeros(H2), w=ini(H2, 1) * .1, ws=jnp.ones(()), e=ini(2 * H2, H3), f=jnp.zeros(H3), g=ini(H3, 1), h=jnp.zeros(())); M = jax.tree.map(jnp.zeros_like, P); V = jax.tree.map(jnp.zeros_like, P); print('pictures', len(y), 'with a new syllable', y.sum(), 'numbers', sum(v.size for v in jax.tree.leaves(P)))
    def loss(P, x, y): z = net(P, x); return (relu(z) - z * y + jnp.log1p(jnp.exp(-jnp.abs(z)))).mean() + WD * ((P['a'] ** 2).sum() + (P['c'] ** 2).sum() + (P['e'] ** 2).sum())
    @jax.jit
    def upd(P, M, V, t, lr, x, y):
        l, g = jax.value_and_grad(loss)(P, x, y); M = jax.tree.map(lambda m, g: .9 * m + .1 * g, M, g); V = jax.tree.map(lambda v, g: .999 * v + .001 * g * g, V, g); c1, c2 = 1 - .9 ** t, 1 - .999 ** t; return jax.tree.map(lambda p, m, v: p - lr * (m / c1 / (jnp.sqrt(v / c2) + 1e-8)), P, M, V), M, V, l
    t0 = time.time(); a = 0
    for t in range(1, STEPS + 1):
        i = np.concatenate([r.choice(pos, B // 2), r.choice(neg, B // 2)]); P, M, V, l = upd(P, M, V, t, 3e-3 * min(1, t / 200) * (1 - t / STEPS) ** .9 + 1e-6, worse(r, x[i]), y[i].astype(np.float32)); a = float(l) if t == 1 else .99 * a + .01 * float(l)
        if t % 500 == 0: print(f'step {t}: loss {a:.4f}, {time.time() - t0:.0f} s', flush=True)
    f = jax.jit(net); k = np.flatnonzero(te); z = np.concatenate([np.asarray(f(P, prep(x[k[i:i + 4096]]))) for i in range(0, len(k), 4096)]); print(f'voices that it does not know: right in {auc(z[y[k] == 1], z[y[k] == 0]):.3f} of all pairs of a new syllable and a held note'); np.savez(sys.argv[1], **{k: np.asarray(v) for k, v in P.items()})
