"""The rocker stays down: the song goes fast forward or back, in time with the beat. Let go, and it plays on from there."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from h import *
good = bad = 0
def check(name, ok, *info):
    global good, bad; good += bool(ok); bad += not ok
    if not ok: print('FAILED', name, *[str(i)[:300] for i in info], flush=True)
FREE, REST, S = 13, 127, .125               # a step is 1/8 s with 120 bpm
piece = lambda kind, d: [kind, len(d)] + [int(x) & 65535 for x in d]
def part(ev):                                # for each channel a list of (step, lane, value)
    ln = [0] * 16; e = []; n = []
    for c in range(4):
        l = sorted(ev[c]) if c < len(ev) else []; n.append(len(l))
        for s, k, v in l: ln[c * 4 + k] = 128; e.append(s << 9 | k << 7 | v)
    return [15 + len(e), 0, 0, 0, 0] + [ln[2 * i] | ln[2 * i + 1] << 8 for i in range(8)] + [n[0] | n[1] << 8, n[2] | n[3] << 8] + e
P = [[0, 2, 1, 5, 500, 8, 0, 1, 0, 0, 0, 780], [0, 2, 0, FREE, 460, 0, 0, 1, 0, 0, 0, 800], [0, 3, 4, FREE, 430, 5, 0, 1, 0, 0, 0, 560], [0, 5, 0, FREE, 480, 7, 0, 1, 0, 0, 0, 700]]; G = [120, 0, 0, 0, 0, 13, 0]
note = lambda p, s: 5 + (7 * p + (s >> 2)) % 60   # the bass: another note in each part, and for each beat
# channel 2 plays each beat. Channel 3 holds one long chord in each part. Channel 4 has a note, and then a long rest
parts = [part([[], [(4 * k, 0, note(p, 4 * k)) for k in range(32)], [(0, 0, 30 + p % 20), (0, 1, 4)], [(0, 0, 40), (16, 0, REST), (112, 0, 45)]]) for p in range(16)]
def long_song(n=10, end=0): row = [0x5354, n, *range(n)] + sum(parts[:n], []); return piece(1, [x for q in P for x in q] + G + [0, 0, 1, 2, 3, 4, 0, 0, 0, 0]) + piece(3, row) + (piece(5, [end]) if end else [])
def new(o=None, plain=1):
    c = Core(); c.L.core_obj_now.argtypes = [ct.c_void_p, ct.c_int, ct.c_int]; c.L.core_place_put.argtypes = [ct.c_int, ct.c_void_p, ct.c_int]; c.L.core_plain(plain)
    if o: assert c.L.core_obj_now((ct.c_uint16 * len(o))(*o), len(o), 1)
    return c
more = lambda c: np.ctypeslib.as_array(c.L.core_more(), (29,)).copy()
def pos(c): m = more(c); return (int(m[2]) >> 16 & 255) * 128 + (int(m[24]) >> 4 & 7) * 16 + int(c.st()[1])
goes = lambda c: int(more(c)[24]) >> 7 & 1; plays = lambda c: int(c.st()[0]); value = lambda c, k: int(c.P[k, ROOT] + 12 * (c.P[k, OCT] - 1)); song = lambda c: int(more(c)[26])
def watch(c, sec):                           # the place in the song in the middle of each step
    o = []
    for _ in range(int(round(sec / S))): c.run(S); o.append(pos(c))
    return o
def start(n=10, end=0, to=0, plain=1):
    c = new(long_song(n, end), plain); c.tap(PLAY, S / 2); watch(c, to * S); return c

# ---------- forward ----------
c = start(10, 1200, 6); a = pos(c); c.btn(RUP, 1); q = watch(c, 3.); check('forward: the song goes on faster', q[-1] > a + 100, a, q); check('the beat goes on: each step follows the one before it', [x & 15 for x in q] == [(a + 1 + i) & 15 for i in range(len(q))], [x & 15 for x in q]); d = np.diff([a] + q); check('the jumps are full bars', all((x - 1) % 16 == 0 and x > 0 for x in d), d)
k = [i for i, x in enumerate(d) if x != 1]; check('it starts after 0.4 s', k and .3 <= k[0] * S <= .55, k); check('then it jumps after each beat', all((a + 1 + i) & 3 == 0 for i in k[1:]) and max(np.diff(k[1:])) == 4, k); check('first one bar, then two', [int(d[i] - 1) // 16 for i in k] == sorted([int(d[i] - 1) // 16 for i in k]) and {int(d[i] - 1) // 16 for i in k} == {1, 2}, d); check('the page knows it', goes(c)); check('the notes are those of this place', value(c, 1) == note(q[-1] >> 7, q[-1] & 127), value(c, 1), q[-1])
c.btn(RUP, 0); b = pos(c); q = watch(c, 1.); check('let go: the song plays on from here', q == [b + 1 + i for i in range(8)] and not goes(c), b, q); check('it is the same song', song(c) == -1 and plays(c))
c = start(16, 0, 2); c.btn(RUP, 1); q = watch(c, 5.); d = np.diff(q); check('after 3.5 s, it goes four bars at a time', max(d) == 65 and max(d[:28]) == 33, d)
# ---------- to the end ----------
c = start(6, 700, 2); c.btn(RUP, 1); t = 0
while plays(c) and t < 500: c.run(S / 4); t += 1; last = pos(c) if plays(c) else last
check('at its end, the song stops', not plays(c) and last >= 696 and (int(more(c)[6]) >> 4 & 15, int(more(c)[6]) & 15) == (10, 0), last, t); c.run(1.5); check('the rocker is still down, and it stays silent', not plays(c)); c.btn(RUP, 0); c.run(.5); check('no other song comes', not plays(c) and song(c) == -1); c.tap(PLAY, S / 2); check('Play starts it from its first part', plays(c) and pos(c) < 4, pos(c))
c = start(3, 0, 2); c.btn(RUP, 1); q = watch(c, 6.); check('a song without an end goes round', plays(c) and any(y < x for x, y in zip(q, q[1:])), q)
# ---------- back ----------
c = start(10, 1200, 0); c.btn(RUP, 1); watch(c, 5.); c.btn(RUP, 0); watch(c, .5); a = pos(c); c.btn(RDN, 1); q = watch(c, 2.5); check('back: the song goes back', q[-1] < a - 60, a, q); check('the beat goes on here too', [x & 15 for x in q] == [(a + 1 + i) & 15 for i in range(len(q))], q); check('the notes are right', value(c, 1) == note(q[-1] >> 7, q[-1] & 127)); q = watch(c, 8.); check('it stays in the first bar', max(q[-20:]) < 20 and plays(c), q); c.btn(RDN, 0); q = watch(c, 3.); check('and then it plays on', q == list(range(q[0], q[0] + 24)) and q[0] < 20, q)
# ---------- a stopped song ----------
c = new(long_song(10, 1200)); c.btn(RUP, 1); c.run(.3); check('nothing plays yet', not plays(c)); q = watch(c, 2.); check('a stopped song starts and goes forward', plays(c) and q[-1] > 40, q); c.btn(RUP, 0); c.run(.2); check('it plays on', plays(c))
# ---------- a short push ----------
c = start(10, 1200, 4); o = long_song(3); assert c.L.core_place_put(2, (ct.c_uint16 * len(o))(*o), len(o)); c.L.core_place_new(2); c.run(.1); c.btn(RUP, 1); c.run(.1); check('while it is down, nothing changes', song(c) == -1); c.btn(RUP, 0); c.run(.3); check('a short push: the next song', song(c) == 2 and plays(c), song(c)); c.btn(RUP, 1); c.run(1.); c.btn(RUP, 0); c.run(.2); check('a long one stays in this song', song(c) == 2)
c.btn(RDN, 1); c.run(.35); c.btn(RDN, 0); c.run(.3); check('a push of 0.35 s is short', song(c) == -1, song(c))
c = start(10, 1200, 4); c.btn(T2, 1); c.run(.1); c.btn(RUP, 1); q = watch(c, 1.5); check('with a track button, the rocker is for the arpeggio', max(np.diff(q)) == 1 and int(c.P[1, MODE]) == 1, q); c.btn(RUP, 0); c.btn(T2, 0); c.run(.2); check('and no song comes', song(c) == -1)
c = start(10, 1200, 4); c.btn(FUNC, 1); c.run(.1); c.btn(RUP, 1); q = watch(c, 1.5); check('with Function, the rocker is for the key', max(np.diff(q)) == 1 and int(c.G[KEY]) == 1, q, c.G[KEY]); c.btn(RUP, 0); c.btn(FUNC, 0); c.run(.2); check('and no song comes here', song(c) == -1)
c = start(10, 1200, 4); c.btn(RUP, 1); c.run(1.); c.tap(T2, .05); check('a track button still turns its sound off', int(c.P[1, MUTE]) == 1); q = watch(c, 1.); check('and the song still goes forward', max(np.diff(q)) > 1, q); c.btn(RUP, 0)
# ---------- all controls ----------
c = start(10, 1200, 4, plain=0); c.btn(RUP, 1); q = watch(c, 1.5); check('all controls: a held rocker is for the versions, and the song plays on', max(np.diff(q)) == 1, q); c.btn(RUP, 0); c.run(.6); c.tap(RUP, .06); c.run(.08); c.btn(RUP, 1); q = watch(c, 1.7); check('push two times and keep it down: forward', q[-1] > 45 and max(np.diff(q)) == 17, q); c.btn(RUP, 0); b = pos(c); q = watch(c, 3.); check('it stays there, and does not go to the next part', q == [b + 1 + i for i in range(24)], b, q)
c.tap(RDN, .06); c.run(.08); c.btn(RDN, 1); a = pos(c); q = watch(c, 1.); check('the same for back', q[-1] < a, a, q); c.btn(RDN, 0)
# ---------- a song that is only a loop, and the band ----------
c = Core(); c.L.core_plain(1); c.tap(PLAY); c.run(1.); c.btn(RUP, 1); x = c.run(3.); check('a loop goes on too', plays(c) and np.abs(x).max() > .02); c.btn(RUP, 0); c.run(.2); check('and plays on', plays(c))
c = Core(); c.easy(1); c.tap(PLAY); c.run(1.); s = int(more(c)[22]) >> 8 & 15; c.btn(RUP, 1); c.run(2.); check('in the band mode, the rocker is for the style', (int(more(c)[22]) >> 8 & 15) != s and not goes(c)); c.btn(RUP, 0)
# ---------- what you hear: a long note sounds from the jump on, and a rest is silent ----------
def alone(k):
    c = new(long_song(10, 1200)); [c.L.core_fader(i, 0.) for i in range(4) if i != k]; c.G[ECHO] = c.G[SPACE] = 0; c.apply(); c.tap(PLAY, S / 2); watch(c, 40 * S); return c
rms = lambda x: float(np.sqrt((x ** 2).mean()))
c = alone(2); c.btn(RUP, 1); c.run(.5); out = [rms(c.run(.5)) for _ in range(4)]; check('a chord that is held sounds after each jump', min(out) > .01, out); c.btn(RUP, 0)
c = alone(3); c.run(.5); quiet = rms(c.run(.5)); c.btn(RDN, 1); c.run(.45); x = rms(c.run(.1)); c.btn(RDN, 0); check('a rest stays silent', x < .002 and quiet < .002, x, quiet)
# ---------- many random pushes ----------
r = np.random.default_rng(4)
for t in range(40):
    c = start(int(r.integers(2, 17)), int(r.choice([0, 200])), 1, plain=int(r.integers(2))); down = set()
    for _ in range(60):
        b = int(r.choice([RUP, RDN, RUP, RDN, PLAY, FUNC, T1, T2, T3, T4, VUP, VDN])); (down.discard if b in down else down.add)(b); c.btn(b, int(b in down)); x = c.run(float(r.choice([.02, .1, .5])))
        if not (np.isfinite(x).all() and np.abs(x).max() <= 1. and 0 <= pos(c) < 17 * 128): check('random pushes', False, t, pos(c)); break
    [c.btn(b, 0) for b in down]; c.run(.6); check('nothing stays open', not goes(c), t)
print('fast forward and back: passed', good, 'failed', bad); sys.exit(bad > 0)
