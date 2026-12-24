"""The network that hears new syllables in a held note -> one more part of ../nets.js. python3 exporthold.py hold.npz"""
import numpy as np, base64, sys, re
z = np.load(sys.argv[1]); s = open('../nets.js').read(); s = re.sub(r",\n  ho_[a-z]+: \[[^\n]*\]", '', s); o = []
for k in ('a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'pos', 'w', 'ws'):
    v = np.asarray(z[k], np.float32); f = float(np.abs(v).max() or 1) / 32767; q = np.round(v / f).astype('<i2'); o.append(f"  ho_{k}: [{f:.8g}, [{', '.join(map(str, v.shape or (1,)))}], '{base64.b64encode(q.tobytes()).decode()}']")
at = s.rindex('\n};\nif (typeof module'); s = s[:at] + ',\n' + ',\n'.join(o) + s[at:]; s = s.replace('and the singer (vo). They', 'the singer (vo), and new syllables in a held note (ho). They'); open('../nets.js', 'w').write(s); print(len(s), 'bytes')
