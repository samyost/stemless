import numpy as np
relu = lambda x: np.maximum(x, 0)
def longer(N, s):
    a = N[:, 1].astype(np.float32); o = N[:, 4].astype(np.float32); n = len(N); w = np.arange(n); L = np.zeros((n, 2, 88), np.uint8)
    for j, (v, r) in enumerate(((a, 8), (o, 16))): c = np.concatenate([np.zeros((1, 88)), np.cumsum(v, 0)]); lo, hi = np.maximum(0, w - r), np.minimum(n, w + r + 1); L[:, j] = (c[hi] - c[lo]) / (hi - lo)[:, None]
    return L
def pitch_net(P, x):
    x = x / 255.; B = len(x); p = np.pad(x, ((0, 0), (0, 0), (24, 24))); v = np.lib.stride_tricks.sliding_window_view(p, 49, axis=2); h = relu(np.einsum('bcpk,chk->bhp', v, P['w'], optimize=True) + P['b'][None, :, None] + P['pos'][None]); y = np.einsum('bkp,ko->bpo', h, P['v']) + P['pp'][None]
    g = np.concatenate([x[:, :, a:b].max(2) for a, b in ((0, 19), (19, 31), (31, 43), (43, 88))], 1); n = relu(g @ P['g'] + P['gb']) @ P['gv'] + P['gd']; return np.concatenate([y, n[:, None]], 1)
