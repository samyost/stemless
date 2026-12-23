"""vnet.npz -> the numbers of the network in the order in which notes.c reads them"""
import numpy as np, sys
import vnet as v
def flat(f):
    z = np.load(f); P0, S0 = v.init(); P = {k: z['P_' + k] for k in P0}; S = {k: (z['m_' + k], z['v_' + k]) for k in S0}; Q = v.fuse(P, S); o = []
    w = lambda k: np.asarray(Q[k]).transpose(3, 2, 0, 1)
    for k in ('c1', 'c2', 'c4', 'c5', 'c6', 'c7', 'c8', 'c9', 'c10'):
        o += [w(k), Q[k + 'b']]
        if k == 'c2': o.append(Q['pos'])
    o += [w('h'), Q['hb'], Q['hp'], w('n1'), Q['n1b'], w('n2'), Q['n2b']]; return [np.asarray(x, np.float32) for x in o]
if __name__ == '__main__':
    o = flat(sys.argv[1]); a = np.concatenate([x.ravel() for x in o]); print('numbers', a.size); a.tofile(sys.argv[2])
