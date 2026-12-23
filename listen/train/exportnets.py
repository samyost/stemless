"""nets.npz -> ../nets.js: each block as 16-bit numbers with one scale"""
import numpy as np, base64
z = dict(np.load('nets.npz')); o = []; n = 0
for k, v in z.items(): v = np.asarray(v, np.float32); s = float(np.abs(v).max() or 1) / 32767; q = np.round(v / s).astype('<i2'); n += q.size; o.append(f"  {k}: [{s:.8g}, [{', '.join(map(str, v.shape))}], '{base64.b64encode(q.tobytes()).decode()}']")
open('../nets.js', 'w').write('/* Seven small networks for the page: the drums (dr), the bass, the melody (mel), the chords (ch), the start of the bar (phase), usual beats (pt) and the start of a chord (hi). They learned from music that a program made up, see train/README.md */\nconst REC_NETS = {\n' + ',\n'.join(o) + '\n};\nif (typeof module !== \'undefined\') module.exports = REC_NETS;\n'); print(n, 'numbers', len(open('../nets.js').read()), 'bytes')
