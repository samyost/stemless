"""The simple controls: each push does something at once, and nothing stays open. They are on in each new SP-1."""
import random, sys, numpy as np
sys.path.insert(0, __file__.rsplit('/', 1)[0]); from h import *
bad = 0
def ok(name, good, more=''):
    global bad; bad += not good; print(('good ' if good else 'BAD  ') + name, '' if good else more)
EV = lambda c: (lambda e: (e >> 4 & 15, e & 15))(int(c.more()[6]))
SONGS = lambda c: int(np.ctypeslib.as_array(c.L.core_more(), (29,))[24])
place = lambda c: int(c.more()[3]); layer = lambda c: (int(c.st()[3]), int(c.st()[4]), int(c.more()[0]), int(c.more()[1]), int(c.more()[20]))
def new(songs=(), give=False, walk=False):
    c = Core(walk=walk); c.L.core_boot()
    if give: c.L.core_give()
    for k in songs: put(c, k)
    c.L.core_plain(1); c.run(.1); return c
def put(c, k):                               # a small song for a place, and each one has its own tempo and its own root notes
    import ctypes as C
    c.L.core_obj.restype = C.POINTER(C.c_uint16); p = c.P.copy(); g = c.G.copy(); p[:, ROOT] = k % 12; p[:, MUTE] = 0; g[BPM] = 90 + 5 * k
    o = [1, 65, *[int(v) & 65535 for v in p.flatten()], *[int(v) & 65535 for v in g], 0, 0, 1, 2, 3, 4, 0, 0, 0, 0]
    a = (C.c_uint16 * len(o))(*o); assert c.L.core_place_put(k, a, len(o)); c.L.core_place_new(k); c.run(.05)

# ---------- what each push does ----------
c = new(walk=True); ok('nothing plays after the start', c.st()[0] == 0); c.tap(PLAY); ok('Play starts', c.st()[0] == 1); c.run(1)
c.tap(T2); ok('a track button turns its sound off', c.P[1, MUTE] == 1); c.tap(T2); ok('and on, also when both pushes are fast', c.P[1, MUTE] == 0 and layer(c) == (-1, 0, 0, 0, 0), layer(c))
c.btn(T2, 1); c.run(.6); ok('two fast pushes and a hold do not record', layer(c)[4] == 0 and c.st()[3] == 1, layer(c)); c.fad(1, .9); c.btn(T2, 0); c.run(.2); ok('a fader moves the chord while the button is down', c.P[1, CHORD] == 10 and not c.M[4:8].any(), c.P[1]); c.fad(1, .5)
v = c.G[MASTER]; c.tap(VUP); ok('plus: louder', c.G[MASTER] == v + 1); c.tap(VDN); c.tap(VDN); ok('minus: quieter', c.G[MASTER] == v - 1)
p = c.P.copy(); g = c.G.copy(); c.tap(FUNC); c.run(.2); q = c.P.copy(); ok('a push on Function: other sounds, and nothing opens', (q[:, SOUND] != p[:, SOUND]).all() and layer(c) == (-1, 0, 0, 0, 0) and EV(c) == (15, 1), (p[:, SOUND], q[:, SOUND], layer(c), EV(c)))
r = q.copy(); r[:, SOUND] = p[:, SOUND]; ok('all else stays as it was', (r == p).all() and (c.G == g).all(), (p, q))
c.btn(FUNC, 1); c.run(.1); c.tap(VDN); c.btn(FUNC, 0); c.run(.1); ok('Function and minus bring the old sounds back', (c.P == p).all(), c.P[:, SOUND])
c.btn(FUNC, 1); c.run(.6); c.btn(FUNC, 0); c.run(.1); ok('a long hold of Function changes nothing', (c.P == p).all())
c.btn(FUNC, 1); c.run(.1); c.tap(PLAY); c.btn(FUNC, 0); c.run(.1); ok('Function and Play change nothing, and the music goes on', c.G[TURN] == 0 and c.st()[0] == 1 and (c.P == p).all())
c.btn(FUNC, 1); c.btn(PLAY, 1); c.run(3.4); s = int(c.more()[22]); c.btn(PLAY, 0); c.btn(FUNC, 0); c.run(.3); ok('also after 3 s: it is locked, and only the page changes the mode', s & 15 == 0 and s >> 13 & 1 == 1 and (c.P == p).all() and c.G[TURN] == 0 and c.L.core_locked() == 1, s); c.L.core_lock(0); c.run(.1)
c.btn(RUP, 1); c.run(.4); led = c.st()[16:20].copy(); c.tap(T3); c.btn(RUP, 0); c.run(.1); ok('with the rocker held, a track button is only off and on', c.P[2, MUTE] == 1, c.P[2])

# ---------- all controls and the simple ones do the same while a button is held ----------
def held(plain):
    c = Core(walk=True); c.L.core_plain(plain); c.tap(PLAY); c.run(.5); out = []
    for b, rest in ((T3, ((0, .8), (1, .3), (2, .95), (3, .2), RUP, RUP, RDN, VUP, FUNC, FUNC)), (FUNC, ((0, .7), (1, .4), (2, .6), (3, .1), RUP, RDN, T2, T2, T4, VDN, VUP, VDN))):
        c.btn(b, 1); c.run(.1)
        for x in rest: c.fad(*x) if isinstance(x, tuple) else c.tap(x); c.run(.05); out.append((c.P.copy(), c.G.copy()))
        c.btn(b, 0); c.run(.5)
    return out
a, b = held(0), held(1); ok('hold a button: the same as with all controls', all((x[0] == y[0]).all() and (x[1] == y[1]).all() for x, y in zip(a, b)), [i for i, (x, y) in enumerate(zip(a, b)) if not (x[0] == y[0]).all() or not (x[1] == y[1]).all()])

# ---------- the rocker: songs ----------
c = new(songs=(1, 2, 9, 15), walk=True); seen = []
for _ in range(6): c.tap(RUP); c.run(.3); seen.append((place(c), int(c.G[BPM]), int(c.st()[0])))
ok('the rocker goes up through all songs and the first one', seen == [(1, 95, 1), (2, 100, 1), (9, 135, 1), (15, 165, 1), (-1, 116, 1), (1, 95, 1)], seen); seen = []
for _ in range(6): c.tap(RDN); c.run(.3); seen.append(place(c))
ok('and down', seen == [-1, 15, 9, 2, 1, -1], seen)
for _ in range(3): c.tap(RUP, .03); c.run(.005)
c.run(.3); ok('three very fast pushes are three songs', place(c) == 9, place(c))
c.tap(PLAY); ok('Play stops this song', c.st()[0] == 0); c.tap(RUP); c.run(.2); ok('from a stop, the rocker starts the next song', place(c) == 15 and c.st()[0] == 1)
c.fad(1, 0); c.fad(2, .25); c.fad(3, 1); c.fad(0, .5); v = c.P[:, VOL].copy(); c.tap(RDN); c.run(.2); w = c.P[:, VOL]; ok('a fader that is down stays down', w[1] == 0 and w[2] == 320 and w[3] == 560 and w[0] == 800, w)
c = new(walk=True); c.fad(0, 1); c.tap(PLAY); c.run(3); c.P[0, ROOT] = 9; c.tap(RUP); c.run(.05); ok('without songs, the first song starts again as it was', place(c) == -1 and c.P[0, ROOT] == 5 and c.st()[1] <= 1 and EV(c) == (15, 0), (place(c), c.P[0, ROOT], c.st()[1], EV(c)))
c.btn(FUNC, 1); c.run(.05); c.tap(VDN); c.btn(FUNC, 0); c.run(.05); ok('undo brings the changed one back', c.P[0, ROOT] == 9, c.P[0, ROOT])

# ---------- the sample songs of a new SP-1 ----------
c = new(give=True); used = SONGS(c) >> 8; ok('a new SP-1 has four songs in the last places', used == 0xF000, hex(used)); names = []
for _ in range(5): c.tap(RUP); x = c.run(8); names.append((place(c), int(c.G[BPM]), int(c.more()[2]) >> 8 & 255, round(lufs(x), 1)))
ok('the rocker plays them', [n[:3] for n in names] == [(12, 118, 6), (13, 108, 6), (14, 128, 7), (15, 82, 5), (-1, 116, 0)] and all(n[3] > -40 for n in names), names); print('    ', names)
c.L.core_off(); c.L.core_clear(13); c.run(.1); c.L.core_off(); c.L.core_boot(); c.L.core_give(); c.run(.1); ok('a sample that he has cleared does not come back', SONGS(c) >> 8 == 0xD000, hex(SONGS(c) >> 8)); ok('and the SP-1 keeps the simple controls', int(c.more()[22]) >> 13 & 1 == 1)
c.L.core_plain(0); c.L.core_off(); c.L.core_boot(); c.L.core_give(); ok('or all controls', int(c.more()[22]) >> 13 & 1 == 0)
c = new(songs=(12,)); c.L.core_give(); c.run(.1); ok('a song of the person in such a place stays', SONGS(c) >> 8 == 0xF000 and (c.tap(RUP), c.run(.3), int(c.G[BPM]))[2] == 150, (hex(SONGS(c) >> 8), c.G[BPM]))

# ---------- the switch closes what is open ----------
def opened(what):
    c = Core(walk=True); c.tap(PLAY); c.run(.3)
    if what != 'record': c.tap(FUNC); c.run(.1)
    if what == 'rhythm': c.tap(PLAY)
    if what == 'drums': c.tap(RUP); c.tap(T1)
    if what == 'hands': c.tap(RDN); c.fad(1, .9)
    if what == 'record': c.tap(T2); c.run(.1); c.btn(T2, 1); c.run(.5); c.fad(1, .9)
    c.run(.2); was = layer(c); c.L.core_plain(1); 
    if what == 'record': c.btn(T2, 0)
    c.run(.3); return was, layer(c), int(c.st()[0])
for w in ('songs', 'rhythm', 'drums', 'hands', 'record'): was, is_, plays = opened(w); ok(f'the switch closes: {w}', any(was[2:]) and is_ == (-1, 0, 0, 0, 0) and plays, (was, is_))

# ---------- a child pushes everything ----------
wrong = []; r = random.Random(5)
for go in range(12):
    c = new(songs=(0, 5) if go % 2 else (), give=go % 3 == 0, walk=go % 4 == 1); down = set()
    for n in range(260):
        if down and r.random() < .55: b = r.choice(sorted(down)); down.discard(b); c.btn(b, 0)
        elif r.random() < .25: c.fad(r.randrange(4), r.random(), 2)
        else: b = r.randrange(10); down.add(b); c.btn(b, 1)
        x = c.run(r.choice((.01, .03, .1, .3)))
        if not np.isfinite(x).all() or np.abs(x).max() > 1: wrong.append((go, n, 'sound'))
        m = layer(c)
        if m[2] or m[3] or m[4]: wrong.append((go, n, m))
    for b in down: c.btn(b, 0)
    c.run(.1)
    if layer(c) != (-1, 0, 0, 0, 0): wrong.append((go, 'end', layer(c)))
ok('3000 random pushes: nothing stays open, and the sound is always correct', not wrong, wrong[:5])
print('ALL GOOD' if not bad else f'{bad} BAD'); sys.exit(bad > 0)
