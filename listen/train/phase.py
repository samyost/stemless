"""Where does the bar start? One number for each place in the bar and each kind of event, learned from the made-up music. Adds 'phase' to nets.npz"""
import numpy as np, jax, jax.numpy as jnp
Z = np.load('/tmp/prep.npz'); P = dict(np.load('nets.npz')); ids = Z['id']; relu = lambda x: jnp.maximum(x, 0); sig = lambda x: 1 / (1 + np.exp(-x))
D = np.concatenate([np.asarray(relu(jnp.asarray(Z['D'][i:i + 8192].astype(np.float32)) @ P['dr_a'] + P['dr_b']) @ P['dr_c'] + P['dr_d']) for i in range(0, len(ids), 8192)])
import importlib.util, sys; import train_fn as F
a = Z['N'][:, 1].astype(np.float32) / 255; s = Z['s']; st = np.flatnonzero(s == 0); pc = (np.arange(60) + 21) % 12; C = np.zeros((len(ids), 12), np.float32); [C.__setitem__((slice(None), k), a[:, :60][:, pc == k].sum(1)) for k in range(12)]
bs = np.zeros(len(ids), np.float32); PB = {k[5:]: P[k] for k in P if k.startswith('bass_')}
@jax.jit
def none(x):                                 # the bass network: how probable is it that no note starts?
    x = x / 255.; h = relu(jax.lax.conv_general_dilated(x, PB['w'], (1,), [(24, 24)], dimension_numbers=('NCH', 'IOH', 'NCH')) + PB['b'][None, :, None] + PB['pos'][None]); y = jnp.einsum('bkp,ko->bpo', h, PB['v']) + PB['pp'][None]; g = jnp.concatenate([x[:, :, a:b].max(2) for a, b in ((0, 19), (19, 31), (31, 43), (43, 88))], 1); n = relu(g @ PB['g'] + PB['gb']) @ PB['gv'] + PB['gd']; return jax.nn.softmax(jnp.concatenate([y, n[:, None]], 1)[:, :, 1], 1)[:, 88]
NN = Z['N']; N8 = np.concatenate([np.concatenate([NN[p:e], F.longer(NN[p:e], None)], 1) for p, e in zip(st, [*st[1:], len(ids)])])
for i in range(0, len(ids), 1024): bs[i:i + 1024] = 1 - np.asarray(none(jnp.asarray(N8[i:i + 1024], jnp.float32)))
X, V = [], []
for i, p in enumerate(st):
    e = st[i + 1] if i + 1 < len(st) else len(ids); n = e - p; c = np.concatenate([np.zeros((1, 12)), np.cumsum(C[p:e], 0)]); w = np.arange(n); A = c[w] - c[np.maximum(0, w - 8)]; B = c[np.minimum(n, w + 8)] - c[w]; no = np.where((A * A).sum(1) * (B * B).sum(1) > 1e-6, 1 - (A * B).sum(1) / np.sqrt((A * A).sum(1) * (B * B).sum(1) + 1e-12), 0)
    ev = np.stack([sig(D[p:e, 0]), sig(D[p:e, 1]), sig(D[p:e, 2]), no, bs[p:e]]); X.append(np.stack([np.stack([ev[:, (w - ph) % 16 == k].mean(1) for k in range(16)], 1) for ph in range(16)])); V.append(ids[p] % 11 == 5)
X = np.array(X, np.float32); V = np.array(V); print(X.shape)       # songs x 16 starts x 5 x 16; the first start is the true one
X = X - X.mean(3, keepdims=True); tr = jnp.asarray(X[~V]); W = jnp.zeros((5, 16)); loss = lambda W, x: -jnp.mean(jax.nn.log_softmax(jnp.einsum('spkj,kj->sp', x, W), 1)[:, 0]) + 2e-4 * jnp.sum(W ** 2); g = jax.jit(jax.value_and_grad(loss)); M = jnp.zeros_like(W); 
for t in range(4000): l, d = g(W, tr); M = .9 * M + d; W = W - .3 * M
for n, m in (('to learn', ~V), ('to test', V)): q = np.einsum('spkj,kj->sp', X[m], np.asarray(W)); r = q.argmax(1); print(n, f'loss {float(l):.3f}; right {np.mean(r == 0):.3f}, wrong by a half bar {np.mean(r == 8):.3f}, by a beat {np.mean((r == 4) | (r == 12)):.3f}, other {np.mean(~np.isin(r, [0, 4, 8, 12])):.3f}')
print(np.round(np.asarray(W), 1)); P['phase'] = np.asarray(W, np.float32); np.savez('nets.npz', **P)
