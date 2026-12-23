"""All pieces of live/ in one long file, so that the training can read short parts of it fast: voice.bin (471 numbers for each half frame) and voice.npz (where each piece starts, and what is sung)"""
import numpy as np, glob, sys, os
D = 'live'; O = 'voice'; F = sorted(glob.glob(D + '/*.npz')); at, n, pid, act, on, la, lo, sung, vo = 0, [], [], [], [], [], [], [], []
with open(O + '.tmp', 'wb') as f:
    for q in F:
        try: z = np.load(q); M, S = z['M'], z['S']; a = [z[k].astype(np.uint8) for k in ('act', 'on', 'la', 'lo')]; s = bool(z['sung']); v = str(z['voice'])
        except Exception as e: print('left out', q, repr(e)[:80]); continue
        for k in range(3):
            np.concatenate([M[k][:, 20:299], S[k][:, 56:248]], 1).tofile(f); n.append((at, len(M[k]))); pid.append(int(q[-9:-4])); at += len(M[k]); [l.append(x[k] if x.ndim == 2 else x) for l, x in zip((act, on, la, lo), a)]; sung.append(s); vo.append(v)
os.replace(O + '.tmp', O + '.bin'); np.savez(O + '.npz', at=np.array(n), id=np.array(pid), act=np.concatenate(act), on=np.concatenate(on), la=np.concatenate(la), lo=np.concatenate(lo), sung=np.array(sung), voice=np.array(vo)); print(len(F), 'pieces', at, 'frames', round(at * 512 / 22050 / 3600, 1), 'hours')
