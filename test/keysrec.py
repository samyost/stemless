"""Keys in a take: a person plays a MIDI keyboard while the SP-1 records, and the notes become the loop of that sound. python3 keysrec.py"""
import sys, random, numpy as np
sys.path.insert(0, __file__.rsplit('/', 1)[0]); from h import *
bad = 0
def ok(name, good, more=''):
    global bad; bad += not good; print(('good ' if good else 'BAD  ') + name, '' if good else more)
SIMPLE, FULL, BAND = range(3); STR, ORG, GLASS, PLUCK, DR = 5, 4, 3, 1, 8; FREE, REST = 13, 127; ST = .125   # one step at 120
row = lambda snd, o=3, ch=0, vol=800: [0, o, ch, 0, 500, snd, 0, 1, 0, 0, 0, vol]; DRY = [120, 0, 0, 0, 0, 13, 0]
on = lambda c, n, ch=3, v=100: c.L.core_midi(0x90 | ch, n, v); off = lambda c, n, ch=3: c.L.core_midi(0x80 | ch, n, 0); cc = lambda c, k, v, ch=3: c.L.core_midi(0xB0 | ch, k, v); outs = lambda c: int(c.more()[22]) >> 18 & 15
beat = [row(DR), row(ORG, 2), row(STR), row(ORG, 4)]; beat[0][RHY] = 5; beat[1][RHY] = 8; beat[2][RHY] = 1; beat[3][RHY] = 11
def new(kind=FULL, p=None, g=None): c = Core(walk=False); c.L.core_boot(); c.load(p or beat, g or DRY); c.L.core_kind(kind); c.run(.1); c.at = 0.; return c
def tones(x, sr=48000):
    x = x.mean(1); X = np.abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 17)); f = np.fft.rfftfreq(1 << 17, 1 / sr); o = []; top = X.max()
    for _ in range(14):
        k = int(X.argmax())
        if X[k] < .12 * top or top < 1e-4: break
        o.append(69 + 12 * np.log2(f[k] / 440)); X[max(0, k - 30):k + 30] = 0
    return o
has = lambda t, n: any(abs(q - n) < .2 for q in t); rms = lambda x: float(np.sqrt((x ** 2).mean()))
def to(c, s):                                # run until so many steps after the start of the clock
    d = s - c.at; assert d >= -1e-9, (s, c.at); x = c.run(d * ST); c.at = s; return x
def latch(c, ch=3):                          # record without a held button: the song buttons, and then the rocker down. The clock starts
    c.tap(ch, .02); c.run(.05); c.tap(FUNC, .02); c.run(.02); c.btn(RDN, 1); c.at = 0.; c.run(.02); c.btn(RDN, 0); c.at += .02 / ST
def play(c, notes, ch=3):                    # [(step, note or list of notes, steps until the keys come up)]
    ev = []
    for s, n, d in notes:
        for k, q in enumerate(n if isinstance(n, list) else [n]): ev.append((s + .08 + .03 * k, 1, q)); ev.append((s + d - .1 + .01 * k, 0, q))
    for t, dn, q in sorted(ev): to(c, t); (on if dn else off)(c, q, ch)
def lanes(c, ch=3): l = c.loops(); return { 'pitch': l.get((ch, 0), (0, []))[1], 'type': l.get((ch, 1), (0, []))[1], 'len': int(c.M[ch * 4]), 'tlen': int(c.M[ch * 4 + 1]) }
V = lambda n: n - 24
def valid(c):                                # as lanes_ok() in core.c
    i = 20; top = [71, 11, 13, 125]
    for ch in range(4):
        n = int(c.M[16 + ch]); at = 0; has_ = 0
        for e in c.M[i:i + n].astype(int) & 65535:
            l, s, v = e >> 7 & 3, e >> 9, e & 127; hit = l == 2 and v > 64 and v & 15
            if s < at or s >= int(c.M[ch * 4 + l]) or (v > top[l] and not hit and not (l == 0 and v == REST)): return False
            at = s
        i += n
    return True

# ---------- a melody, without a held button ----------
c = new(); latch(c); ok('the rocker starts the recording, and the clock', c.st()[0] == 1 and c.more()[1] & 15 == 4, (c.st()[0], c.more()[1]))
play(c, [(16, 60, 2), (20, 64, 2), (24, 67, 4), (28, 72, 4)]); to(c, 47.9); ok('while it records: only the keys sound for this button', outs(c) == 8 and c.more()[1] & 15 == 5, (outs(c), c.more()[1])); c.tap(PLAY, .01); c.at += .01 / ST
L = lanes(c); ok('Play ends it: a loop of two bars with the four notes and their rests', L['len'] == 32 and L['pitch'] == [(0, V(60)), (2, REST), (4, V(64)), (6, REST), (8, V(67)), (12, V(72)), (16, REST)] and L['tlen'] == 0, L)
ok('the rhythm of this button is the loop, and it plays single notes', c.P[3, RHY] == FREE and c.P[3, CHORD] == 0 and c.P[3, MODE] == 0 and outs(c) == 0 and c.st()[0] == 1 and c.more()[1] & 15 == 0, (c.P[3], outs(c)))
solo = new(); solo.P[:3, MUTE] = 1; solo.apply(); latch(solo); play(solo, [(16, 60, 2), (20, 64, 2), (24, 67, 4), (28, 72, 4)]); to(solo, 47.9); solo.tap(PLAY, .01); solo.at += .01 / ST; y = to(solo, 48 + 64)
seg = lambda a, b: y[int((a - .02 / ST) * ST * 48000):int((b - .02 / ST) * ST * 48000)]; t = [tones(seg(.3, 1.7)), tones(seg(4.3, 5.7)), tones(seg(8.5, 11.5)), tones(seg(12.5, 15.5))]; ok('the loop plays the same notes at the same places', has(t[0], 60) and has(t[1], 64) and has(t[2], 67) and has(t[3], 72) and not has(t[0], 64) and not has(t[3], 67), t)
ok('after its last note, the loop is silent until it starts again', rms(y[int(20 * ST * 48000):int(31 * ST * 48000)]) < 1e-3 and rms(y[int(32.2 * ST * 48000):int(33.8 * ST * 48000)]) > .01, (rms(y[int(20 * ST * 48000):int(31 * ST * 48000)]), rms(y[int(32.2 * ST * 48000):int(33.8 * ST * 48000)])))
# ---------- undo ----------
c.tap(PLAY); c.btn(FUNC, 1); c.run(.02); c.tap(VDN, .02); c.btn(FUNC, 0); c.run(.05); L = lanes(c); ok('undo: the old rhythm is back, and the loop is gone', L['len'] == 0 and c.P[3, RHY] == 11, (L, c.P[3, RHY]))
c.btn(FUNC, 1); c.run(.02); c.tap(VUP, .02); c.btn(FUNC, 0); c.run(.05); L = lanes(c); ok('redo: the loop is there again', L['len'] == 32 and len(L['pitch']) == 7 and c.P[3, RHY] == FREE, L)
# ---------- chords ----------
c = new(); latch(c); play(c, [(16, [60, 64, 67], 6), (24, [57, 60, 64, 67], 6), (32, [64, 67, 72], 6), (40, 62, 4)]); to(c, 47.95); c.tap(PLAY, .01); L = lanes(c)
ok('keys together are a chord: major, minor with a seventh, a chord that is upside down, and one note', L['len'] == 32 and L['pitch'] == [(0, V(60)), (6, REST), (8, V(57)), (14, REST), (16, V(60)), (22, REST), (24, V(62)), (28, REST)] and L['type'] == [(0, 4), (8, 7), (16, 4), (24, 0)] and L['tlen'] == 32, L)
c.at = 48 + .02 / ST; x = to(c, 50.5); x = to(c, 54.); t = tones(x); ok('and the loop plays the chord', has(t, 60) and has(t, 64) and has(t, 67), t)
for keys, want in (([60, 67], (1, 60)), ([60, 65, 67], (3, 60)), ([60, 62, 67], (2, 60)), ([60, 63, 67], (5, 60)), ([60, 64, 67, 71], (6, 60)), ([60, 64, 67, 70], (8, 60)), ([60, 63, 66, 69], (11, 60)), ([60, 72], (0, 60)), ([65, 72], (1, 65)), ([67, 72, 76], (4, 60)), ([60, 64], (4, 60)), ([62, 65, 69, 72], (7, 62))):
    c = new(); latch(c); play(c, [(16, keys, 8)]); to(c, 31.95); c.tap(PLAY, .01); L = lanes(c); got = (int(c.P[3, CHORD]), L['pitch'][0][1] + 24 if L['pitch'] else None); ok(f'the keys {keys}: chord type {want[0]} on note {want[1]}', got == want and L['tlen'] == 0, (got, L))
# ---------- how a person plays ----------
c = new(); latch(c); [(to(c, s + .08), on(c, 60), to(c, s + .9), off(c, 60)) for s in (16, 18, 20, 22)]; to(c, 31.95); c.tap(PLAY, .01); L = lanes(c); ok('the same note four times: four notes', L['pitch'] == [(0, 36), (1, REST), (2, 36), (3, REST), (4, 36), (5, REST), (6, 36), (7, REST)] and L['len'] == 16, L)
c = new(); latch(c); to(c, 16.08); on(c, 60); to(c, 18.05); on(c, 62); to(c, 18.4); off(c, 60); to(c, 20.1); on(c, 64); to(c, 20.3); off(c, 62); to(c, 21.9); off(c, 64); to(c, 31.95); c.tap(PLAY, .01); L = lanes(c)
ok('the next key goes down before the last one is up: single notes, and no chord', L['pitch'] == [(0, 36), (2, 38), (4, 40), (6, REST)] and L['tlen'] == 0 and c.P[3, CHORD] == 0, L)
c = new(); latch(c); to(c, 15.1); on(c, 55); to(c, 15.8); off(c, 55); play(c, [(16, 60, 4), (24, 64, 4)]); to(c, 47.9); c.tap(PLAY, .01); L = lanes(c); ok('a note just before the first beat leads to it: it is at the end of the loop', L['len'] == 32 and L['pitch'] == [(0, 36), (4, REST), (8, 40), (12, REST), (31, V(55))], L)
c = new(); latch(c); to(c, 16.1); on(c, 60); to(c, 16.25); off(c, 60); to(c, 16.4); on(c, 62); to(c, 16.6); off(c, 62); to(c, 31.95); c.tap(PLAY, .01); L = lanes(c); ok('two notes in one step: the second one gets the next step', L['pitch'] == [(0, 36), (1, 38), (2, REST)], L)
c = new(); latch(c); to(c, 16.45); on(c, 60); to(c, 17.6); off(c, 60); to(c, 19.6); on(c, 64); to(c, 20.4); off(c, 64); to(c, 31.95); c.tap(PLAY, .01); L = lanes(c); ok('a note is a little late or early: the nearest step', L['pitch'] == [(0, 36), (2, REST), (4, 40), (5, REST)], L)
c = new(); latch(c); to(c, 16.08); cc(c, 64, 127); on(c, 60); to(c, 16.5); off(c, 60); to(c, 19.9); cc(c, 64, 0); to(c, 31.95); c.tap(PLAY, .01); L = lanes(c); ok('the pedal holds a note: it ends where the pedal comes up', L['pitch'] == [(0, 36), (4, REST)], L)
c = new(g=[120, 0, 0, 0, 3, 13, 0]); latch(c); play(c, [(16, 60, 4), (20, 12, 2), (24, 120, 2)]); to(c, 31.95); c.tap(PLAY, .01); L = lanes(c); ok('the song is in another key, and notes that are too low or too high: an octave that it has', L['pitch'] == [(0, 33), (4, 9), (6, REST), (8, 69), (10, REST)], L)
c.at = 32 + .02 / ST; c.P[:3, MUTE] = 1; c.apply(); x = to(c, 32.4); x = to(c, 35.5); ok('and the loop has the note of the key', has(tones(x), 60), tones(x))
c = new(); latch(c); play(c, [(16, 60, 2)], ch=2); play(c, [(20, 64, 2)]); to(c, 31.95); c.tap(PLAY, .01); L = lanes(c); ok('keys for another button are not in the loop', L['pitch'] == [(4, 40), (6, REST)] and lanes(c, 2)['len'] == 0, L)
c = new(); latch(c); play(c, [(16, 60, 2), (20, 64, 2)], ch=7); to(c, 31.95); c.tap(PLAY, .01); L = lanes(c); ok('a keyboard on channel 8 plays the button of the take', L['pitch'] == [(0, 36), (2, REST), (4, 40), (6, REST)], L)
# ---------- the end of the take ----------
c = new(); latch(c); play(c, [(16, 60, 2), (24, 64, 2)]); to(c, 32.3); c.tap(PLAY, .01); c.at += .01 / ST; x = to(c, 33.8); ok('Play comes a moment after the first note of the loop: that note still plays', has(tones(x), 60) and rms(x) > .01, (tones(x), rms(x)))
c = new(); c.P[:3, MUTE] = 1; c.apply(); latch(c); play(c, [(16, 60, 2), (24, 64, 2)]); to(c, 30.08); on(c, 67); to(c, 31.9); c.tap(PLAY, .01); c.at += .01 / ST; a = outs(c); L = lanes(c); to(c, 33.5); b = outs(c); off(c, 67); c.run(.02); c.at += .02 / ST; d = outs(c); x = to(c, 40.2); x = to(c, 41.8)
ok('a key is still down at the end: the loop waits for it, and then it plays', a == 8 and b == 8 and d == 0 and L['pitch'] == [(0, 36), (2, REST), (8, 40), (10, REST), (14, V(67))] and has(tones(x), 64), (a, b, d, L, tones(x)))
c = new(); latch(c); to(c, 16.08); on(c, 60); to(c, 18); off(c, 60); to(c, 16 + 128.5); L = lanes(c); ok('8 bars are the limit: the take ends, and the loop has 8 bars', c.more()[1] & 15 == 0 and L['len'] == 128 and L['pitch'] == [(0, 36), (2, REST)], (c.more()[1], L))
c = new(); latch(c); [(to(c, 16.08 + s), on(c, 48 + s % 24), to(c, 16.8 + s), off(c, 48 + s % 24)) for s in range(128)]; to(c, 16 + 128.5); L = lanes(c); ok('a note in each step of 8 bars: 128 notes', L['len'] == 128 and len(L['pitch']) == 128 and all(v < REST for _, v in L['pitch']) and valid(c), (L['len'], len(L['pitch'])))
c = new(); latch(c); to(c, 40); c.tap(PLAY, .01); ok('no key and no fader: nothing changes', lanes(c)['len'] == 0 and c.P[3, RHY] == 11 and c.more()[1] & 15 == 0)
c = new(); latch(c); to(c, 16.08); on(c, 60); to(c, 17); off(c, 60); to(c, 24); c.tap(T2, .01); L = lanes(c); ok('a track button ends it too', L['pitch'] == [(0, 36), (1, REST)] and L['len'] == 8 and c.more()[1] & 15 == 0, L)
# ---------- with a held button: two fast pushes, and the second one stays down ----------
c = new(); c.tap(PLAY, .02); c.at = .02 / ST; to(c, 14); c.tap(T4, .05); c.run(.1); c.btn(T4, 1); c.at += .15 / ST; play(c, [(16, 60, 2), (20, 64, 2), (24, 67, 2)]); to(c, 31.9); c.btn(T4, 0); c.run(.01); c.at += .01 / ST; L = lanes(c)
ok('the button stays down while the keys play, and then the loop is there', L['len'] == 16 and L['pitch'] == [(0, 36), (2, REST), (4, 40), (6, REST), (8, 43), (10, REST)] and c.P[3, RHY] == FREE and c.P[3, MUTE] == 0, (L, c.P[3]))
c = new(); c.tap(T4, .05); c.run(.1); c.btn(T4, 1); c.run(.2); on(c, 60); c.run(.3); off(c, 60); c.run(.2); c.btn(T4, 0); c.run(.1); ok('the song is still: the keys only play', lanes(c)['len'] == 0 and c.P[3, RHY] == 11 and c.st()[0] == 0)
# ---------- the keys and a fader in one take ----------
c = new(); latch(c); to(c, 16.08); on(c, 60); to(c, 17.9); off(c, 60); to(c, 20); c.fad(3, .9, 16); c.at += 16 * .004 / ST; to(c, 24.08); on(c, 64); to(c, 25.9); off(c, 64); to(c, 31.95); c.tap(PLAY, .01); l = c.loops(); L = lanes(c)
ok('the tone fader moves while the keys play: the loop has both', L['pitch'] == [(0, 36), (2, REST), (8, 40), (10, REST)] and (3, 3) in l and l[(3, 3)][0] == 16, (L, l.get((3, 3))))
# ---------- the drums: in the drum mode, a key is one more finger ----------
c = new(); c.tap(FUNC, .02); c.run(.02); c.tap(RUP, .02); c.at = 0.; ok('the rocker up: the drum mode, and the clock runs', c.more()[1] & 15 == 3 and c.st()[0] == 1, c.more()[1])
for s, n in ((16, 36), (20, 38), (22, 36), (24, 36), (28, 38), (30, 42)): to(c, s + .05); on(c, n, 9); to(c, s + .3); off(c, n, 9)
l = c.loops().get((0, 2), (0, []))[1]; h = {s: v & 15 for s, v in l}; ok('the keys of the drum list are in the beat', h.get(0, 0) & 1 and h.get(4, 0) & 2 and h.get(6, 0) & 1 and h.get(12, 0) & 2 and h.get(14, 0) & 4 and c.P[0, RHY] == 12, (l, c.P[0, RHY]))
c.tap(FUNC, .02); ok('Function ends the drum mode', c.more()[1] & 15 == 0)
c = new(p=[row(ORG)] * 4); c.tap(T2, .02); c.run(.1); c.tap(FUNC, .02); c.run(.02); c.tap(RUP, .02); ok('no drums in the song: the first pass', c.more()[1] & 15 == 2 and c.st()[0] == 0, c.more()[1]); on(c, 36, 9); c.at = 0.; off(c, 36, 9)
for s, n in ((4, 38), (8, 36), (12, 38), (16, 36), (20, 38), (24, 36), (28, 38)): to(c, s + .05); on(c, n, 5); to(c, s + .3); off(c, n, 5)
to(c, 31.9); c.tap(PLAY, .01); l = c.loops().get((1, 2), (0, [])); h = {s: v & 15 for s, v in l[1]}; ok('the first key makes this button the drums, and Play closes the loop', c.P[1, SOUND] == DR and l[0] == 32 and [h.get(s, 0) for s in range(0, 32, 4)] == [1, 2] * 4, (c.P[1, SOUND], l))
# ---------- anything ----------
r = random.Random(5); fine, peak, good, took = True, 0, True, 0
for t in range(8):
    c = new(FULL, beat if t & 1 else None)
    for i in range(500):
        q = r.random()
        if q < .45: c.L.core_midi(0x90 | r.choice([0, 1, 2, 3, 3, 3, 9, 12]), r.randrange(24, 100), r.randrange(128))
        elif q < .7: c.L.core_midi(0x80 | r.choice([0, 1, 2, 3, 3, 3, 9, 12]), r.randrange(24, 100), 0)
        elif q < .74: c.L.core_midi(0xB0 | r.randrange(16), r.choice([64, 64, 123, 120]), r.randrange(128))
        elif q < .78: c.L.core_fader(r.randrange(4), r.random())
        elif q < .8: c.tap(FUNC, .02); c.run(.02); c.tap(r.choice([RDN, RUP]), .02)
        else: c.btn(r.choice([0, 1, 2, 3, 3, 4, 5, 8, 9]), r.randrange(2))
        x = c.run(r.choice([.003, .01, .03, .1, .2])); fine &= bool(np.isfinite(x).all()); peak = max(peak, float(np.abs(x).max())); good &= valid(c); took += any((ch, 0) in c.loops() and c.P[ch, RHY] == FREE for ch in range(4))
ok('4000 random keys, pushes and faders: the sound is always correct, and the loops are always possible', fine and peak <= 1 and good and took > 50, (fine, peak, good, took))
print('keys in a take:', 'all good' if not bad else f'{bad} bad'); sys.exit(bad > 0)
