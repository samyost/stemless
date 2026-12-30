"""The lock: Function and Play together for a second, and nothing reacts until the same push comes again. python3 lock.py"""
import sys, random, numpy as np
sys.path.insert(0, __file__.rsplit('/', 1)[0]); from h import *
bad = 0
def ok(name, good, more=''):
    global bad; bad += not good; print(('good ' if good else 'BAD  ') + name, '' if good else more)
SIMPLE, FULL, BAND = range(3); NAME = ['simple', 'full', 'band']
shut = lambda c: c.L.core_locked(); kind = lambda c: 2 if int(c.more()[22]) & 15 else 0 if int(c.more()[22]) >> 13 & 1 else 1; layer = lambda c: (int(c.st()[3]), int(c.st()[4]), int(c.more()[0]), int(c.more()[1]), int(c.more()[20]))
def new(k): c = Core(walk=False); c.L.core_boot(); c.load(*WALK); c.L.core_kind(k); c.run(.1); return c
def push(c, sec=1.1, first=FUNC): second = PLAY if first == FUNC else FUNC; c.btn(first, 1); c.run(.05); c.btn(second, 1); x = c.run(sec); c.btn(second, 0); c.run(.03); c.btn(first, 0); c.run(.1); return x
def all_(c): return ((c.P[:, [TONE, SOUND, MODE, MUTE, VOL]] if kind(c) == 2 else c.P).tolist(), c.G.tolist(), kind(c), layer(c), int(c.st()[0]), int(c.more()[3]), int(c.more()[22]) >> 4 & 0xfff)   # the band changes its chords by itself
for k in range(3):
    for plays in (0, 1):
        n = f'{NAME[k]} mode, {"it plays" if plays else "it is still"}: '; c = new(k); plays and c.tap(PLAY); c.run(.6); was = all_(c)
        push(c); ok(n + 'the push locks it, and changes nothing else', shut(c) == 1 and all_(c) == was, (shut(c), all_(c), was))
        for b in [T1, T3, FUNC, VDN, VUP, RUP, RDN, T2, PLAY]: c.tap(b, .08); c.run(.05); c.tap(b, .6); c.run(.05)
        c.btn(FUNC, 1); c.run(.1); c.tap(T2); c.tap(VDN); c.tap(RUP); c.btn(FUNC, 0); c.run(.1); c.tap(T1, .05); c.run(.05); c.btn(T1, 1); c.fad(0, .1); c.btn(T1, 0); [c.fad(f, .2 + .2 * f) for f in range(4)]; c.run(.2)
        ok(n + 'buttons and faders do nothing', shut(c) == 1 and all_(c) == was, (all_(c), was)); ok(n + 'the music goes on' if plays else n + 'and it stays silent', (np.abs(c.run(.7)).max() > .01) == bool(plays))
        push(c, .7); ok(n + 'a short push does not open it', shut(c) == 1); push(c, 1.1, PLAY); ok(n + 'the same push opens it, also with Play first', shut(c) == 0 and all_(c) == was, (shut(c), all_(c), was))
        v = c.P[:, VOL].copy(); c.run(.3); ok(n + 'the levels do not jump when it opens', (c.P[:, VOL] == v).all()); c.fad(1, .9); ok(n + 'and then a fader works', (k == 2 and abs(float(c.F[1]) - .9) < .01) or abs(int(c.P[1, VOL]) - 900) < 12, c.P[:, VOL]); c.tap(PLAY); c.run(.1); ok(n + 'and the buttons', int(c.st()[0]) == 1 - plays)
# what is open closes, and the light says that it is locked
c = new(FULL); c.tap(PLAY); c.run(.4); c.tap(FUNC); c.run(.1); c.tap(PLAY); c.run(.3); was = layer(c); push(c); ok('what was open is closed', any(was[2:]) and layer(c) == (-1, 0, 0, 0, 0) and shut(c), (was, layer(c)))
c = new(SIMPLE); push(c); c.run(1); s = []; c.btn(T1, 1)
for i in range(40): s.append(tuple(int(x) for x in c.st()[20:24])); c.run(.01)
c.btn(T1, 0); on = [min(x) == 255 for x in s]; ok('a push blinks two times with all four side lights', sum(a != b for a, b in zip(on, on[1:])) in (3, 4) and any(on) and not on[-1], on)
c = new(SIMPLE); c.btn(T1, 1); c.run(.05); push(c, 1.5); ok('another button is down too: this is not the lock', shut(c) == 0); c.btn(T1, 0)
c = new(SIMPLE); c.btn(FUNC, 1); c.run(.05); c.btn(PLAY, 1); c.run(4); ok('it does not go on and off while the buttons stay down', shut(c) == 1); c.btn(PLAY, 0); c.btn(FUNC, 0)
c.L.core_off(); d = Core(walk=False); d.chip[:] = c.chip; d.L.core_boot(); d.run(.05); ok('after the power was off, it is open', shut(d) == 0)
c = new(FULL); c.fad(0, .5); c.btn(FUNC, 1); c.run(.05); c.tap(VDN); c.btn(FUNC, 0); c.run(.1); p, g = c.P.copy(), c.G.copy(); push(c); push(c); ok('full mode: no new step for undo', (c.P == p).all() and (c.G == g).all(), (c.G, g))
# both buttons at nearly the same time, and Play is the first: the push on Play does not count
at = lambda c: int(c.st()[1])
for k in range(3):
    for gap in (.01, .06, .2):
        c = new(k); c.tap(PLAY); c.run(2.34); d = new(k); d.tap(PLAY); d.run(2.34); c.btn(PLAY, 1); c.run(gap); c.btn(FUNC, 1); c.run(.05); on = int(c.st()[0]); d.run(.05); x = c.run(1.2); y = d.run(1.2); c.btn(PLAY, 0); c.run(.02); c.btn(FUNC, 0); c.run(.1)
        d.run(.12); ok(f'{NAME[k]} mode, Play comes {gap * 1000:.0f} ms before Function: the music goes on where it was', on == 1 and shut(c) == 1 and int(c.st()[0]) == 1 and at(c) == at(d), (on, shut(c), at(c), at(d))); ok('and it sounds', (np.abs(x[-20000:]).max() > .5 * np.abs(y[-20000:]).max()), (np.abs(x[-20000:]).max(), np.abs(y[-20000:]).max()))
        c = new(k); c.btn(PLAY, 1); c.run(gap); c.btn(FUNC, 1); c.run(1.2); c.btn(FUNC, 0); c.btn(PLAY, 0); c.run(.1); ok('it was still: it stays still', shut(c) == 1 and int(c.st()[0]) == 0, (shut(c), int(c.st()[0])))
c = new(FULL); c.btn(FUNC, 1); c.run(.05); c.tap(PLAY, .2); c.btn(FUNC, 0); c.run(.1); ok('full mode: a short push of both still changes the order of the channels', c.G[TURN] == 1 and shut(c) == 0, c.G); c.btn(FUNC, 1); c.run(.05); c.tap(PLAY, .85); c.btn(FUNC, 0); c.run(.1); ok('a push that is too short for the lock and too long for the order does nothing', c.G[TURN] == 1 and shut(c) == 0, c.G)
# the volume repeats while plus stays down, but not when it is locked
c = new(SIMPLE); push(c); g = int(c.G[MASTER]); c.btn(VDN, 1); c.run(1.2); c.btn(VDN, 0); ok('minus stays down: the volume stays', int(c.G[MASTER]) == g, c.G)
# any pushes, also half ones: the lock only comes from the two buttons alone
r = random.Random(4); fine = True
for t in range(12):
    c = new(t % 3); down = set(); hold = 0
    for i in range(260):
        b = r.randrange(10)
        if b in down: down.discard(b); c.btn(b, 0)
        elif len(down) < 3: down.add(b); c.btn(b, 1)
        dt = r.choice([.01, .03, .08, .2, .5]); w = shut(c); c.run(dt); hold = hold + dt if down == {FUNC, PLAY} else 0; fine &= shut(c) == w or down == {FUNC, PLAY}; x = c.run(.01); fine &= bool(np.isfinite(x).all())
ok('any pushes: it locks and opens only with Function and Play alone', fine); print('the lock:', 'all good' if not bad else f'{bad} bad'); sys.exit(bad > 0)
