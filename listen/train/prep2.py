"""All pieces of live/: the numbers for the small networks of the drums, the bass and the chords. python3 prep2.py out.npz"""
import numpy as np, glob, sys, time
import feats
from concurrent.futures import ProcessPoolExecutor
def one(f):
    try: z = np.load(f)
    except Exception: return None
    if 'E' not in z.files: return None
    i = int(f[-9:-4]); r = np.random.default_rng(i); t = z['T'] * feats.FPS; t = t + r.normal(0, .5) + r.normal(0, .5, len(t)); d = 60 / float(z['bpm']) / 4 * feats.FPS
    return dict(N=(feats.slices(z['A'].astype(np.float32) / 255, z['O'].astype(np.float32) / 255, t, d) * 255).astype(np.uint8), D=feats.drum_x(feats.band_z(z['E']), t).astype(np.float16), dr=z['dr'], bass=z['bass'], ch=z['ch'], s=np.arange(len(t)), id=np.full(len(t), i))
if __name__ == '__main__':
    t0 = time.time()
    with ProcessPoolExecutor(2) as p: R = [q for q in p.map(one, sorted(glob.glob('live/*.npz')), chunksize=16) if q]
    np.savez(sys.argv[1], **{k: np.concatenate([q[k] for q in R]) for k in R[0]}); print(len(R), 'pieces', {k: np.concatenate([q[k] for q in R]).shape for k in R[0]}, round(time.time() - t0), 's')
