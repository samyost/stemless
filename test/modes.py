"""The modes of an SP-1, which a person chooses on the page: simple, full, band; its loudest volume, and when it turns off. The firmware file can bring this choice, and it counts once."""
import sys, itertools, numpy as np
sys.path.insert(0, __file__.rsplit('/', 1)[0]); from h import *
bad = 0
def ok(name, good, more=''):
    global bad; bad += not good; print(('good ' if good else 'BAD  ') + name, '' if good else more)
SIMPLE, FULL, BAND = range(3); NAME = ['simple', 'full', 'band']
word = lambda c: int(c.more()[22]); kind = lambda c: 2 if word(c) & 15 else 0 if word(c) >> 13 & 1 else 1; loud = lambda c: word(c) >> 14 & 3; off = lambda c: word(c) >> 16 & 3
layer = lambda c: (int(c.st()[3]), int(c.st()[4]), int(c.more()[0]), int(c.more()[1]), int(c.more()[20]))
def new(k=None): c = Core(walk=False); c.L.core_boot(); c.load(*WALK); (k is None) or c.L.core_kind(k); c.run(.1); return c
def again(c): c.L.core_off(); d = Core(walk=False); d.chip[:] = c.chip; d.L.core_boot(); d.run(.05); return d      # the power goes off and comes back

# ---------- from each mode to each other one ----------
for a, b in itertools.product(range(3), range(3)):
    for plays in (0, 1):
        c = new(a); p = c.P.copy() if a < 2 else np.array(WALK[0]); g = np.array(WALK[1])
        if plays: c.tap(PLAY); c.run(1.1)
        c.L.core_kind(b); x = c.run(.6); good = kind(c) == b and np.isfinite(x).all() and np.abs(x).max() < 1
        if b == BAND: c.L.core_kind(FULL); c.run(.1)
        ok(f'{NAME[a]} to {NAME[b]}, {"it plays" if plays else "it is still"}: the song stays', good and (c.P == p).all() and (c.G == g).all(), (kind(c), c.P.tolist(), c.G.tolist()))
c = new(FULL); c.tap(PLAY); c.run(.5); c.tap(FUNC); c.run(.1); c.tap(PLAY); c.run(.2); was = layer(c); c.L.core_kind(BAND); c.run(.3); c.L.core_kind(SIMPLE); c.run(.2); ok('what was open is closed', any(was[2:]) and layer(c) == (-1, 0, 0, 0, 0), (was, layer(c)))

# ---------- Function and Play for 3 s: only in the full mode ----------
def lock(c): c.btn(FUNC, 1); c.run(.05); c.btn(PLAY, 1); c.run(3.3); c.btn(PLAY, 0); c.btn(FUNC, 0); c.run(.2); return kind(c)
c = new(FULL); ok('full mode: Function and Play bring the band, and also the full mode back', (lock(c), lock(c)) == (BAND, FULL)); ok('it is the full mode of before', c.G[TURN] == 0 and (c.P == np.array(WALK[0])).all())
c = new(SIMPLE); ok('simple mode: they do nothing', lock(c) == SIMPLE and (c.P == np.array(WALK[0])).all()); c = new(BAND); ok('band mode: nobody leaves it by accident', lock(c) == BAND)
c = new(FULL); lock(c); d = again(c); ok('the band that came from the full mode: after the power was off, it goes back there', kind(d) == BAND and lock(d) == FULL, kind(d))

# ---------- the loudest volume ----------
TOP = [16, 11, 7]
def level(v): c = new(SIMPLE); c.L.core_option(1, v); [c.tap(VUP) for _ in range(20)]; c.tap(PLAY); return int(c.G[MASTER]), lufs(c.run(8))
q = [level(v) for v in range(3)]; ok('plus stops at the loudest volume', [x[0] for x in q] == TOP, q); d = [round(x[1] - q[0][1], 1) for x in q]; ok('medium is about 6.5 dB less, low about 14 dB', abs(d[1] + 6.5) < 1.2 and abs(d[2] + 14.4) < 1.5, d); print('    ', d)
for k in range(3):
    c = new(k); c.L.core_option(1, 2); ok(f'{NAME[k]} mode: a louder one goes down at once', c.G[MASTER] == 7, c.G[MASTER]); c.btn(VUP, 1); c.run(2.5); c.btn(VUP, 0); ok('also while plus stays down', c.G[MASTER] == 7, c.G[MASTER]); c.run(1); c.tap(VUP, .03); s = c.st()[20:24]; ok('the side lights are full at the loudest volume', (s > 200).all(), s)
    c.btn(VDN, 1); c.run(2.5); c.btn(VDN, 0); ok('minus goes to zero', c.G[MASTER] == 0)
c = new(FULL); c.L.core_option(1, 1); c.L.core_volume(16); ok('another output with a louder volume of its own', c.G[MASTER] == 11, c.G[MASTER]); c.L.core_volume(3); ok('and with a quieter one', c.G[MASTER] == 3)
import ctypes as C
def give(c, o): a = (C.c_uint16 * len(o))(*[int(v) & 65535 for v in o]); return c.L.core_obj_now(a, len(o), 1)
r = give(c, [8, 2, 48 + MASTER, 16]); c.run(.1); ok('single settings from the page', r == 1 and c.G[MASTER] == 11, (r, c.G[MASTER])); o = [1, 65, *np.array(WALK[0]).flatten(), *[100, 160, 420, 450, 0, 16, 0], 0, 0, 1, 2, 3, 4, 0, 0, 0, 0]; r = give(c, o); c.run(.1); ok('a full song from the page', r == 1 and c.G[MASTER] <= 11, (r, c.G[MASTER]))
c.L.core_option(1, 9); ok('a wrong number is not louder', loud(c) == 2 and c.G[MASTER] <= 7); c.L.core_option(3, 1); c.L.core_option(0, 1); ok('an option that it does not know changes nothing', loud(c) == 2 and off(c) == 0)

# ---------- the memory ----------
for k, l, o, rule in itertools.product(range(3), range(3), range(3), (0, 1)):
    c = new(k); c.L.core_catch(rule); c.L.core_option(1, l); c.L.core_option(2, o); c.L.core_give(); c.run(.1); d = again(c); e = again(d)
    for x in (d, e):
        if (kind(x), loud(x), off(x), int(x.st()[5]), x.L.core_off_after()) != (k, l, o, rule, o) or x.G[MASTER] > TOP[l]: ok(f'after the power was off: {NAME[k]}, {l}, {o}', False, (kind(x), loud(x), off(x), int(x.st()[5]), x.G[MASTER]))
ok('the mode, the options and the fader rule are the same after the power was off (54 kinds, two times)', True)
c = new(BAND); c.tap(PLAY); c.run(1); c.tap(T4); c.tap(RUP); c.run(1); w = [int(v) for v in c.more()[22:24]]; d = again(c); ok('the band has its music and its parts', kind(d) == BAND and word(d) >> 8 & 15 == w[0] >> 8 & 15 and int(d.more()[23]) & 65535 == w[1] & 65535, (w, word(d))); d.L.core_kind(FULL); d.run(.1); ok('and the song is behind it', (d.P[:, [ROOT, SOUND, CHORD]] == np.array(WALK[0])[:, [ROOT, SOUND, CHORD]]).all(), d.P)

# ---------- the choice in the firmware file ----------
c = new(FULL); c.L.core_give(); c = again(c); c.L.core_wish(0, BAND, 2, 2); ok('no choice in the file: the SP-1 stays as it was', (kind(c), loud(c), off(c)) == (FULL, 0, 0))
c.L.core_wish(77, BAND, 1, 2); ok('a choice in the file', (kind(c), loud(c), off(c)) == (BAND, 1, 2), (kind(c), loud(c), off(c))); c.L.core_kind(SIMPLE); c.L.core_option(1, 0); d = again(c); d.L.core_wish(77, BAND, 1, 2); ok('it counts once: what he changes later stays', (kind(d), loud(d), off(d)) == (SIMPLE, 0, 2), (kind(d), loud(d), off(d)))
for n in (78, 511, 1, 256): d.L.core_wish(n, FULL if n & 1 else BAND, 2, 1); d.run(.1); e = again(d); ok(f'file {n}: another choice', (kind(e), loud(e), off(e)) == (FULL if n & 1 else BAND, 2, 1), (kind(e), loud(e), off(e))); e.L.core_wish(n, SIMPLE, 0, 0); ok('and also only once', loud(e) == 2 and kind(e) > 0); d = e
c = new(SIMPLE); [c.L.core_kind(k) for k in (BAND, FULL, SIMPLE, FULL, BAND, BAND, SIMPLE)]; c.run(.2); ok('many changes at once', kind(c) == SIMPLE and (c.P == np.array(WALK[0])).all())
c = Core(walk=False); c.L.core_boot(); c.L.core_give(); c.L.core_wish(5, SIMPLE, 0, 0); c.run(.1); d = again(c); ok('a new SP-1: the sample songs stay', int(np.ctypeslib.as_array(d.L.core_more(), (29,))[24]) >> 8 == 0xF000)
print('modes:', 'all good' if not bad else f'{bad} bad'); sys.exit(bad > 0)
