"""From the frames of one piece to numbers for each sixteenth note. rec.js computes the same numbers."""
import numpy as np
FPS = 22050 / 256; OFF = [-3, -1, 0, 1, 2, 3, 5, 8]
def band_z(E):
    E = E.astype(np.float32); L = np.log1p(1000 * E / (E.max() + 1e-9)) / 7; return (L - L.mean(0)) / (L.std(0) + .1)
def drum_x(Z, t):                            # t: the time of each step in frames
    c = np.round(t).astype(int); T = len(Z); return np.concatenate([Z[np.clip(c + o, 0, T - 1)] for o in OFF], 1)
def slices(A, O, t, d):
    """6 x 88 numbers for each step: what sounds before, now and after, and what starts before, now and after. A and O from 0 to 1; d: the frames of one step"""
    T = len(A); CA = np.concatenate([np.zeros((1, 88)), np.cumsum(A, 0)]); a = np.zeros((len(t), 88), np.float32); o = np.zeros((len(t), 88), np.float32)
    for i, x in enumerate(t):
        p = int(np.clip(round(x) + 1, 0, T - 1)); q = int(np.clip(round(x + d * .92), p + 1, T)); a[i] = (CA[q] - CA[p]) / (q - p); u = int(np.clip(round(x) - 2, 0, T - 1)); o[i] = O[u:min(T, u + 6)].max(0)
    z = np.zeros((1, 88), np.float32); return np.stack([np.concatenate([z, a[:-1]]), a, np.concatenate([a[1:], z]), np.concatenate([z, o[:-1]]), o, np.concatenate([o[1:], z])], 1)
def load(f, r=None):
    z = np.load(f); E, A, O, T = z['E'], z['A'].astype(np.float32) / 255, z['O'].astype(np.float32) / 255, z['T'] * FPS; d = 60 / float(z['bpm']) / 4 * FPS
    if r is not None: T = T + r.normal(0, .5) + r.normal(0, .7, len(T))
    Z = band_z(E); return dict(D=drum_x(Z, T).astype(np.float32), N=slices(A, O, T, d), dr=z['dr'], bass=z['bass'], mel=z['mel'], ch=z['ch'], d=d)
