import numpy as np, glob, sys; from feats import load
from concurrent.futures import ProcessPoolExecutor
def one(i): r = np.random.default_rng(i); return load(f'train/{i:05d}.npz', r)
if __name__ == '__main__':
    F = sorted(int(f[6:11]) for f in glob.glob('train/*.npz')); 
    with ProcessPoolExecutor(2) as p: R = list(p.map(one, F, chunksize=8))
    n = len(F); k = {x: np.concatenate([q[x] for q in R]) for x in ('D', 'N', 'dr', 'bass', 'mel', 'ch')}; k['id'] = np.concatenate([np.full(len(q['D']), i) for i, q in zip(F, R)]); k['d'] = np.concatenate([np.full(len(q['D']), q['d'], np.float32) for q in R]); k['s'] = np.concatenate([np.arange(len(q['D'])) for q in R])
    k['N'] = (k['N'] * 255).astype(np.uint8); k['D'] = k['D'].astype(np.float16); np.savez('/tmp/prep.npz', **k); print(n, 'songs', {x: v.shape for x, v in k.items()})
