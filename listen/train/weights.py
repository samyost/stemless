"""Takes the weights of Basic Pitch (Spotify, Apache-2.0) out of its ONNX file and writes them as 16-bit numbers with one scale for each block: weights.h. python3 weights.py .../basic_pitch/saved_models/icassp_2022/nmp.onnx"""
import onnx, numpy as np, sys
from onnx import numpy_helper as nh
m = onnx.load(sys.argv[1]); init = {i.name: nh.to_array(i) for i in m.graph.initializer}; by = {}
for n in m.graph.node:
    if n.op_type == 'Conv': by.setdefault(tuple(init[n.input[1]].shape), []).append((n.input[1], n.input[2], [init[n.input[2]] if n.input[2] in init else None][0]))
def one(shape): names = {x[0] for x in by[shape]}; return names
cq = [n.input[1] for n in m.graph.node if n.op_type == 'Conv' and init[n.input[1]].shape == (36, 1, 1, 256)][:2]      # the first one goes through Neg: the imaginary part
im, re = cq; low = one((1, 1, 1, 256)).pop(); mul = [v for k, v in init.items() if v.shape == (309, 1, 1)][0]
T = [('CQ_RE', init[re].ravel()), ('CQ_IM', init[im].ravel()), ('LOW', init[low].ravel()), ('LEN', mul.ravel())]
for name, shape in (('C1', (8, 8, 3, 39)), ('C2', (1, 8, 5, 5)), ('C3', (32, 1, 7, 7)), ('C4', (1, 32, 7, 3)), ('C5', (32, 8, 5, 5)), ('C6', (1, 33, 3, 3))): w, _, b = by[shape][0]; T += [(name, init[w].ravel()), (name + 'B', np.ravel(b))]
bias = [x[2] for x in by[(36, 1, 1, 256)]]; print('bias of the spectrum', np.abs(bias).max()); o = ['/* The weights of Basic Pitch 0.4.0 (Copyright 2022 Spotify AB, Apache License 2.0), as 16-bit numbers. Made by weights.py */']; n = 0
for k, v in T: s = float(np.abs(v).max()) / 32767; q = np.round(v / s).astype(int); n += v.size; o.append(f'#define {k}_S {s:.9g}f\nstatic const short {k}[{v.size}] = {{{",".join(map(str, q))}}};'); print(k, v.shape, 'largest', np.abs(v).max())
open('../weights.h', 'w').write('\n'.join(o) + '\n'); print(n, 'numbers')
