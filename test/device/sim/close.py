"""Where does the processor spend its time when 8 full bars close?"""
from profile import *
from device import connect, WALK, FR
import random
d = SP1(mips=48); on(d); u = connect(d); u.take(); f = syms(); a = [x[0] for x in f]
u.send(b'l' + song([c[:10] + [1, c[11]] for c in WALK[:3]] + [WALK[3]], g=(120, 0, 300, 300, 0, 13, 0))); d.run(.3); d.tap('PLAY'); d.run(.2); d.tap('T4'); d.tap('FUNC'); d.tap('RUP'); d.run(.2); N = ('T1', 'T2', 'T3', 'T4'); r = random.Random(9); tt = d.t; n = 0
while d.t - tt < 15.6: d.press(N[n % 4]); d.run(.024); d.release(N[n % 4]); d.run(.034 + r.random() * .008); n += 1
d.press('PLAY'); row = []
for i in range(900):
    d.cmd('emulation RunFor "0.000020"'); pc = int(d.cmd('cpu PC').split()[0], 16); row.append(f[bisect.bisect_right(a, pc) - 1][1])
c = Counter(row); k = [i for i, x in enumerate(row) if x in ('drum_close', 'grid_costs.constprop.0', 'drum_places', 'place_t')]
print(n, 'taps; samples of 20 us:', c.most_common(16)); print('from', k[0] if k else None, 'to', k[-1] if k else None); z = row[k[0] - 5:k[-1] + 10] if k else []; print(Counter(z).most_common(12)); d.release('PLAY'); d.run(.2); s = last(u.take()); print('peak', s['peak'], 'gaps', s['gaps']); d.close()
