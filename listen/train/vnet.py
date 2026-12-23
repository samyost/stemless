"""A small network that finds the singer (and the instrument that leads) in a full mix. It sees the spectrum with 36 bins in each octave, the same spectrum moved by the first overtones, and how wide each bin is in the stereo picture.
python3 vnet.py STEPS [start.npz]: writes vnet.npz"""
import numpy as np, jax, jax.numpy as jnp, time, sys, os
from functools import partial
LO, K = 40, 45; OFF = [-36, 0, 36, 57, 72, 84, 93, 101, 108]; SO = [0, 36, 57]; F = 3 * K; CH = len(OFF) + len(SO); relu = lambda x: jnp.maximum(x, 0)
def conv(x, w, st=(1, 1), dil=(1, 1), pad='SAME'): return jax.lax.conv_general_dilated(x, w, st, pad, rhs_dilation=dil, dimension_numbers=('NHWC', 'HWIO', 'NHWC'))
SPEC = dict(c1=(4, 5, CH, 24), c2=(3, 5, 24, 32), c4=(3, 3, 32, 32), c5=(1, 25, 32, 16), c6=(3, 3, 48, 32), c7=(3, 1, 32, 32), c8=(3, 1, 32, 32), c9=(3, 1, 32, 32), c10=(3, 1, 32, 32), n1=(3, 1, 64, 24))
def init(seed=0):
    r = np.random.default_rng(seed); P = {}; S = {}
    for k, s in SPEC.items(): P[k] = jnp.asarray(r.normal(0, 1, s) * np.sqrt(2 / np.prod(s[:3])), jnp.float32); P[k + 'g'] = jnp.ones(s[3]); P[k + 'b'] = jnp.zeros(s[3]); S[k] = (jnp.zeros(s[3]), jnp.ones(s[3]))
    P['pos'] = jnp.zeros((K, 32)); P['h'] = jnp.asarray(r.normal(0, .05, (1, 1, 32, 6)), jnp.float32); P['hb'] = jnp.asarray([0, -4, -4, 0, -4, -4], jnp.float32); P['hp'] = jnp.zeros((K, 6)); P['n2'] = jnp.asarray(r.normal(0, .05, (1, 1, 24, 2)), jnp.float32); P['n2b'] = jnp.asarray([3., 3.]); return P, S
def stack(u):                                 # u: B x T x 471, 0..255 -> B x T x 135 x 12
    x = u.astype(jnp.float32) / 2.55 - 80; m, s = x[..., :279], x[..., 279:]; a = [m[..., 36 + o:36 + o + F] for o in OFF]; b = [jnp.clip(s[..., o:o + F] - m[..., 36 + o:36 + o + F], -30, 10) / 15 + 1 for o in SO]; return a, b
def net(P, S, u, train=False, gain=0.):
    a, b = stack(u); x = jnp.stack([(v + gain + 25) / 20 for v in a] + b, -1); N = {}
    def bn(k, y):
        if train: m, v = y.mean((0, 1, 2)), y.var((0, 1, 2)); N[k] = (.98 * S[k][0] + .02 * m, .98 * S[k][1] + .02 * v)
        else: m, v = S[k]
        return (y - m) / jnp.sqrt(v + 1e-3) * P[k + 'g'] + P[k + 'b']
    x = relu(bn('c1', conv(x, P['c1'], (2, 1), pad=((1, 1), (2, 2))))); x = relu(bn('c2', conv(x, P['c2'], (1, 3), pad=((1, 1), (1, 1)))) + P['pos']); x = x + relu(bn('c4', conv(x, P['c4']))); y = relu(bn('c5', conv(x, P['c5']))); x = x + relu(bn('c6', conv(jnp.concatenate([x, y], -1), P['c6'])))
    for k, d in (('c7', 2), ('c8', 4), ('c9', 8), ('c10', 16)): x = x + relu(bn(k, conv(x, P[k], dil=(d, 1))))
    h = conv(x, P['h']) + P['hb'] + P['hp']; g = jnp.concatenate([x.max(2, keepdims=True), x.mean(2, keepdims=True)], -1); g = relu(bn('n1', conv(g, P['n1']))); n = conv(g, P['n2']) + P['n2b']; return h, n[:, :, 0], N       # h: B x T/2 x 45 x 6, n: B x T/2 x 2
def targets(act, on):                         # B x T: which note (0: none) -> the class for each half, and a soft picture of the starts
    a = np.where(act[:, ::2] > 0, act[:, ::2], act[:, 1::2]).astype(np.int32); c = np.where((a >= LO) & (a < LO + K), a - LO, K); B, T = on.shape; o = np.zeros((B, T, K), np.float32); b, t = np.nonzero((on >= LO) & (on < LO + K)); p = on[b, t].astype(int) - LO
    for d, w in ((-2, .15), (2, .15), (-1, .5), (1, .5), (0, 1.)): q = t + d; g = (q >= 0) & (q < T); o[b[g], q[g], p[g]] = np.maximum(o[b[g], q[g], p[g]], w)
    return c, o.reshape(B, T // 2, 2, K).transpose(0, 1, 3, 2)
def bce(z, y): return relu(z) - z * y + jnp.log1p(jnp.exp(-jnp.abs(z)))
def loss(P, S, u, gain, cv, ov, cl, ol, wl):
    h, n, N = net(P, S, u, True, gain); lv = jax.nn.log_softmax(jnp.concatenate([h[..., 0], n[..., :1]], -1)); ll = jax.nn.log_softmax(jnp.concatenate([h[..., 3], n[..., 1:]], -1)); a = -jnp.take_along_axis(lv, cv[..., None], -1).mean(); b = -(jnp.take_along_axis(ll, cl[..., None], -1)[..., 0] * wl).mean(); c = bce(h[..., 1:3], ov).sum((2, 3)).mean(); d = (bce(h[..., 4:6], ol).sum((2, 3)) * wl).mean(); return a + .6 * c + .4 * b + .25 * d, (N, a, c, b, d)
class Data:
    def __init__(s): s.z = np.load('voice.npz'); s.x = np.memmap('voice.bin', np.uint8, 'r').reshape(-1, 471); s.at, s.id = s.z['at'], s.z['id']; s.t = {k: s.z[k] for k in ('act', 'on', 'la', 'lo')}; s.test = s.id % 10 == 7
    def crop(s, r, i, T): a, n = s.at[i]; o = a + int(r.integers(0, max(1, n - T))); u = s.x[o:o + T]; return u, [s.t[k][o:o + T] for k in ('act', 'on', 'la', 'lo')]
def fuse(P, S):                               # the normalization goes into the weights
    Q = {}
    for k in SPEC: g = P[k + 'g'] / jnp.sqrt(S[k][1] + 1e-3); Q[k] = np.asarray(P[k] * g); Q[k + 'b'] = np.asarray(P[k + 'b'] - S[k][0] * g)
    for k in ('pos', 'h', 'hb', 'hp', 'n2', 'n2b'): Q[k] = np.asarray(P[k])
    return Q
def whole(f, P, S, u, step=512, edge=64):     # a long piece in windows that overlap. f: jitted net
    n = len(u) // 2 * 2; H = np.zeros((n // 2, K, 6), np.float32); Z = np.zeros((n // 2, 2), np.float32); a = 0
    while a < n:
        lo = max(0, a - edge); w = u[lo:lo + step + 2 * edge]; pad = step + 2 * edge - len(w); w = np.pad(np.asarray(w), ((0, pad), (0, 0))); h, z, _ = f(P, S, w[None]); m = min(step, n - a); i = (a - lo) // 2; H[a // 2:(a + m) // 2] = h[0, i:i + m // 2]; Z[a // 2:(a + m) // 2] = z[0, i:i + m // 2]; a += step
    return H, Z
def starts(o, th):                            # peaks: o: T x K (43 each second) -> [(frame, note)]
    p = np.pad(o, ((2, 2), (0, 0))); m = np.max([p[k:len(p) - 4 + k] for k in range(5)], 0); return [(t, k) for t, k in zip(*np.nonzero((o >= m) & (o > th)))]
def check(f, P, S, d, ids, seed=0):
    r = np.random.default_rng(seed); A = dict(right=0, sung=0, found=0, quiet=0, false=0); on = {th: [0, 0, 0] for th in (.2, .3, .4, .5)}; al = [0, 0]
    for i in ids:
        a, n = d.at[i]; u = d.x[a:a + n]; H, Z = whole(f, P, S, u); n = n // 2 * 2; act, o, la = (d.t[k][a:a + n] for k in ('act', 'on', 'la')); c, _ = targets(act[None], o[None]); c = c[0]; z = np.concatenate([H[..., 0], Z[:, :1]], 1); g = z.argmax(1); v = c < K; A['sung'] += v.sum(); A['right'] += (g[v] == c[v]).sum(); A['found'] += (g[v] < K).sum(); A['quiet'] += (~v).sum(); A['false'] += (g[~v] < K).sum(); cl, _ = targets(la[None], o[None]); cl = cl[0]; w = cl < K; gl = np.concatenate([H[..., 3], Z[:, 1:]], 1).argmax(1); al[0] += (gl[w] == cl[w]).sum(); al[1] += w.sum()
        q = 1 / (1 + np.exp(-H[..., 1:3].transpose(0, 2, 1).reshape(n, K))); T = [(t, int(o[t]) - LO) for t in np.flatnonzero(o[:n]) if LO <= o[t] < LO + K]
        for th in on: G = starts(q, th); free = list(T); hit = 0; [None for t, k in G if (m := next((x for x in free if x[1] == k and abs(x[0] - t) <= 3), None)) and (free.remove(m) or True) and (hit := hit + 1)]; on[th][0] += hit; on[th][1] += len(G); on[th][2] += len(T)
    b = max((2 * h / (g + t + 1e-9), th, h / (g + 1e-9), h / (t + 1e-9)) for th, (h, g, t) in on.items()); return f"voice: right note {A['right'] / max(1, A['sung']):.3f}, heard {A['found'] / max(1, A['sung']):.3f}, false alarm {A['false'] / max(1, A['quiet']):.3f}; starts F {b[0]:.3f} (right {b[2]:.2f}, found {b[3]:.2f}, at {b[1]}); lead instrument right {al[0] / max(1, al[1]):.3f}"
if __name__ == '__main__':
    steps = int(sys.argv[1]); B, T = int(os.environ.get('B', 16)), int(os.environ.get('T', 192)); LR = float(os.environ.get('LR', 3e-3)); d = Data(); tr = np.flatnonzero(~d.test); te = np.flatnonzero(d.test)[::3]; r = np.random.default_rng(int(os.environ.get('SEED', 0))); P, S = init(); print('learns from', len(tr), 'mixes, test', len(te), 'numbers', sum(v.size for v in jax.tree.leaves(P)))
    if len(sys.argv) > 2: z = np.load(sys.argv[2]); P = {k: jnp.asarray(z['P_' + k]) for k in P}; S = {k: (jnp.asarray(z['m_' + k]), jnp.asarray(z['v_' + k])) for k in S}
    M = jax.tree.map(jnp.zeros_like, P); V = jax.tree.map(jnp.zeros_like, P)
    @jax.jit
    def upd(P, S, M, V, t, lr, *b):
        (l, (N, *q)), g = jax.value_and_grad(loss, has_aux=True)(P, S, *b); n = jnp.sqrt(sum((v ** 2).sum() for v in jax.tree.leaves(g))); g = jax.tree.map(lambda v: v * jnp.minimum(1, 5 / (n + 1e-6)), g); M = jax.tree.map(lambda m, g: .9 * m + .1 * g, M, g); V = jax.tree.map(lambda v, g: .999 * v + .001 * g * g, V, g); c1, c2 = 1 - .9 ** t, 1 - .999 ** t; return jax.tree.map(lambda p, m, v: p - lr * (m / c1 / (jnp.sqrt(v / c2) + 1e-8) + 1e-4 * p), P, M, V), N, M, V, l, q
    f = jax.jit(lambda P, S, u: net(P, S, u)); save = lambda n: np.savez(n, **{'P_' + k: np.asarray(v) for k, v in P.items()}, **{'m_' + k: np.asarray(v[0]) for k, v in S.items()}, **{'v_' + k: np.asarray(v[1]) for k, v in S.items()}); t0 = time.time(); a = None
    for t in range(1, steps + 1):
        U, Y = zip(*(d.crop(r, int(r.choice(tr)), T) for _ in range(B))); u = np.stack(U).copy(); act, on, la, lo = (np.stack(v) for v in zip(*Y)); gain = r.normal(0, 4, (B, 1, 1)).astype(np.float32); 
        for b in range(B):                    # some bins and some moments are missing
            if r.random() < .3: k = int(r.integers(0, 250)); w = int(r.integers(4, 26)); u[b, :, k:k + w] = 0 if r.random() < .5 else u[b, :, k:k + w].mean()
            if r.random() < .15: u[b, :, 279:] = 0
        cv, ov = targets(act, on); cl, ol = targets(la, lo); wl = np.ones(cl.shape, np.float32); lr = LR * min(1, t / 300) * (.5 + .5 * np.cos(np.pi * t / steps)) + 1e-5; P, S, M, V, l, q = upd(P, S, M, V, t, lr, u, gain, cv, ov, cl, ol, wl); q = np.array([float(v) for v in q]); a = q if a is None else .98 * a + .02 * q
        if t % 100 == 0: print(f'step {t}: voice {a[0]:.3f} starts {a[1]:.3f} lead {a[2]:.3f} {a[3]:.3f}, {time.time() - t0:.0f} s', flush=True)
        if t % int(os.environ.get('EVERY', 1000)) == 0 or t == steps: print('  test:', check(f, P, S, d, te[:60 if t < steps else None]), flush=True); save('vnet.npz')
