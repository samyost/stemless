"""Notes from outside, as a MIDI keyboard or a program on a computer sends them: the right sound, the right note, for as long as the key is down, and the song goes on. python3 midi.py"""
import sys, random, numpy as np
sys.path.insert(0, __file__.rsplit('/', 1)[0]); from h import *
bad = 0
def ok(name, good, more=''):
    global bad; bad += not good; print(('good ' if good else 'BAD  ') + name, '' if good else more)
SIMPLE, FULL, BAND = range(3); STR, ORG, GLASS, PLUCK, DR = 5, 4, 3, 1, 8; row = lambda snd, o=3, ch=0, vol=800: [0, o, ch, 0, 500, snd, 0, 1, 0, 0, 0, vol]; DRY = [120, 0, 0, 0, 0, 13, 0]
on = lambda c, n, ch=0, v=100: c.L.core_midi(0x90 | ch, n, v); off = lambda c, n, ch=0: c.L.core_midi(0x80 | ch, n, 0); cc = lambda c, k, v, ch=0: c.L.core_midi(0xB0 | ch, k, v); outs = lambda c: int(c.more()[22]) >> 18 & 15
def new(kind=FULL, p=None, g=None): c = Core(walk=False); c.L.core_boot(); c.load(p or [row(DR), row(ORG), row(STR), row(ORG, 4)], g or DRY); c.L.core_kind(kind); c.run(.1); return c
def tones(x, sr=48000):                      # the loudest frequencies, as MIDI notes
    x = x.mean(1); X = np.abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 17)); f = np.fft.rfftfreq(1 << 17, 1 / sr); o = []; top = X.max()
    for _ in range(14):
        k = int(X.argmax()); 
        if X[k] < .12 * top: break
        o.append(69 + 12 * np.log2(f[k] / 440)); X[max(0, k - 30):k + 30] = 0
    return o
has = lambda t, n: any(abs(q - n) < .15 for q in t); rms = lambda x: float(np.sqrt((x ** 2).mean()))
# ---------- the song is still ----------
c = new(); ok('it is silent', rms(c.run(.3)) < 1e-5); p, g = c.P.copy(), c.G.copy()
for ch, n in ((1, 60), (2, 55), (3, 72), (1, 40), (3, 91)): on(c, n, ch); c.run(.25); x = c.run(.6); t = tones(x); off(c, n, ch); c.run(.1); y = c.run(4.); ok(f'channel {ch + 1}, note {n}: this note, and it ends with the key', has(t, n) and outs(c) == 0 and rms(x) > .005 and rms(y[-9600:]) < 1e-4, (n, t, outs(c), rms(x), rms(y[-9600:])))
ok('the settings of the song stay, and it does not play', (c.P == p).all() and (c.G == g).all() and c.st()[0] == 0)
on(c, 60, 1); c.run(.1); a = outs(c); x = c.run(12.); ok('a key can stay down for a long time', a == 2 and rms(x[-9600:]) > .5 * rms(x[9600:19200]), (a, rms(x[-9600:]), rms(x[9600:19200]))); off(c, 60, 1); c.run(4)
[on(c, n, 1) for n in (48, 55, 64, 71)]; c.run(.3); t = tones(c.run(.7)); ok('four keys: four notes', all(has(t, n) for n in (48, 55, 64)), t); on(c, 77, 1); c.run(.5); t = tones(c.run(.7)); ok('the fifth key: the oldest note ends', has(t, 77) and not has(t, 48), t); [off(c, n, 1) for n in (48, 55, 64, 71, 77)]; c.run(3); ok('all keys up: silent', rms(c.run(.3)) < 1e-4)
v = []
for q in (20, 64, 127): on(c, 60, 1, q); c.run(.3); v.append(rms(c.run(.3))); on(c, 60, 1, 0); c.run(2.5)
ok('a softer push is not so loud, and a push with 0 is a key that comes up', v[0] < .6 * v[1] < .8 * v[2] and rms(c.run(.2)) < 1e-4, v)
on(c, 60, 1); c.run(.2); on(c, 60, 1); c.run(.2); off(c, 60, 1); c.run(3); ok('the same key two times: one key up ends it', rms(c.run(.2)) < 1e-4)
cc(c, 64, 127, 1); on(c, 60, 1); c.run(.1); off(c, 60, 1); c.run(1.); a = rms(c.run(.3)); cc(c, 64, 0, 1); c.run(3.); ok('the pedal holds a note', a > .01 and rms(c.run(.2)) < 1e-4, a)
cc(c, 64, 127, 1); [(on(c, n, 1), c.run(.05), off(c, n, 1)) for n in (48, 52, 55, 60, 64, 67)]; c.run(.3); t = tones(c.run(.5)); ok('the pedal and six keys: the last four', has(t, 67) and has(t, 60) and not has(t, 48), t); cc(c, 123, 0, 1); c.run(3.); ok('all notes off: also those of the pedal', rms(c.run(.2)) < 1e-4); cc(c, 64, 0, 1)
[on(c, 50 + 7 * k, k) for k in (1, 2, 3)]; c.run(.3); c.L.core_midi(255, 0, 0); c.run(4.); ok('the cable is gone: all keys are up', rms(c.run(.2)) < 1e-4)
# ---------- which button ----------
c = new(); c.tap(T3); c.run(1.5); on(c, 60, 6); c.run(.1); ok('channel 7: the button that was pushed last', outs(c) == 4, outs(c)); c.tap(T2); c.run(.1); on(c, 64, 6); off(c, 60, 6); off(c, 64, 6); c.run(.1); a = outs(c); c.run(5); ok('another button while the key is down: no note stays', a == 6 and rms(c.run(.3)) < 1e-4, (a, rms(c.run(.3))))
c = new(p=[row(ORG), row(STR), row(DR), row(PLUCK)]); on(c, 36, 9); c.run(.05); ok('channel 10: the button with the drums', outs(c) == 4, outs(c)); c = new(p=[row(ORG)] * 4); c.tap(T4); c.run(.1); on(c, 36, 9); c.run(.05); ok('channel 10 without drums: the last button', outs(c) == 8, outs(c))
c = new(); seen = []
for n in (36, 38, 42, 39, 46, 35, 40, 48, 50, 52, 53): c.H[0][0] = -1; on(c, n, 9); c.run(.01); seen.append([i for i in range(4) if c.H[0][0][i] > 0]); c.run(.2)
ok('the drum list of MIDI: kick, snare, hat, clap', seen == [[0], [1], [2], [3], [2], [0], [1], [0], [1], [1], [3]], seen); c = new(); lv = []
for n in (36, 38, 42, 39): on(c, n, 0); lv.append(rms(c.run(.12))); c.run(.6)
ok('each one sounds', min(lv) > .01, lv)
# ---------- the song plays ----------
beat = [row(DR), row(ORG, 2), row(STR), row(GLASS, 5)]; beat[0][RHY] = 5; beat[1][RHY] = 8; beat[2][RHY] = 1; beat[3][RHY] = 11
for kind in (SIMPLE, FULL):
    c, d = new(kind, beat), new(kind, beat); c.tap(PLAY); d.tap(PLAY); c.run(2.4); d.run(2.4); p = c.P.copy(); on(c, 67, 3); back = None; same = True
    for i in range(int(12 / .01)):
        if i == 90: off(c, 67, 3)
        c.run(.01); d.run(.01); same &= (c.H[:3] == d.H[:3]).all() and c.st()[1] == d.st()[1]
        if back is None and i > 90 and not outs(c): back = (i / 100, int(c.st()[1]))
    ok(f'{["simple", "full"][kind]} mode: the other sounds and the clock go on as before', same and (c.P == p).all()); ok('the own part comes back at the start of a bar, one or two bars later', back is not None and back[1] == 0 and 2.8 < back[0] < 5.2, back); ok('and it is the same as before', (c.H == d.H).all())
c = new(FULL, beat); c.tap(PLAY); c.run(1.); on(c, 67, 3); c.run(.2); h = []
for i in range(60): c.run(.05); h.append(tuple(c.H[3][int(c.st()[1])]))
ok('while the key is down, its own part waits, and the display has a long note', all(q[0] < -1 and q[1] == -1 for q in h), set(h)); on(c, 71, 3); c.run(.01); q = c.H[3][int(c.st()[1])].tolist(); ok('two keys on the display', sum(x >= 0 for x in q) == 2, q); a = c.st()[1]
c, d = new(FULL, beat), new(FULL, beat); c.tap(PLAY); d.tap(PLAY); c.run(3.); d.run(3.); on(c, 39, 0); same = outs(c) == 1
for _ in range(200): c.run(.01); d.run(.01); same &= (c.H[0][:, :3] == d.H[0][:, :3]).all()
ok('drums: the beat goes on, and the clap is there too', same and (c.H[0][:, 3] > 0).sum() <= 1)
c = new(FULL, beat); c.tap(PLAY); c.run(.5); c.tap(T2); c.run(.3); on(c, 60, 1); c.run(.3); x = tones(c.run(.5)); ok('a sound that is off: notes from outside sound', has(x, 60), x); off(c, 60, 1); c.run(9.); ok('and then it is off again', c.P[1, MUTE] == 1 and outs(c) == 0 and (c.H[1] < 0).all())
c = new(FULL, beat, [120, 0, 0, 0, 0, 13, 0]); c.load(beat, DRY, [0] * 4 + [32, 0, 0, 0] + [0] * 8 + [0, 4, 0, 0] + [0 << 9 | 12, 8 << 9 | 17, 16 << 9 | 20, 24 << 9 | 24]); c.tap(PLAY); c.run(.6); on(c, 76, 1); t = []
for _ in range(4): c.run(.8); t.append(has(tones(c.run(.3)), 76))
ok('a loop moves the root note: the key keeps its note', all(t), t); off(c, 76, 1); c.run(.1); c.tap(PLAY); c.run(.2); ok('stop', c.st()[0] == 0)
c = new(FULL, beat); c.tap(PLAY); c.run(1.); on(c, 60, 2); c.run(.2); c.tap(PLAY); c.run(1.); ok('the song stops, and the key still sounds', rms(c.run(.3)) > .005 and c.st()[0] == 0); off(c, 60, 2)
c = new(SIMPLE, beat); c.tap(PLAY); c.run(.5); c.L.core_lock(1); c.run(.2); on(c, 60, 2); c.run(.2); ok('locked: a keyboard still plays', outs(c) == 4 and c.L.core_locked() == 1); off(c, 60, 2)
c = new(BAND); c.tap(PLAY); c.run(3.); on(c, 64, 3); c.run(.3); a = outs(c); x = c.run(.5); off(c, 64, 3); c.run(12.); ok('band mode: you replace a player, and he comes back', a == 8 and outs(c) == 0 and np.isfinite(x).all() and np.abs(x).max() < 1, (a, outs(c)))
# ---------- anything ----------
r = random.Random(9); fine, peak, silent = True, 0, []
for t in range(9):
    c = new(t % 3, beat if t & 1 else None)
    for i in range(420):
        q = r.random()
        if q < .5: c.L.core_midi(0x90 | r.randrange(16), r.randrange(128), r.randrange(128))
        elif q < .75: c.L.core_midi(0x80 | r.randrange(16), r.randrange(128), 0)
        elif q < .8: c.L.core_midi(0xB0 | r.randrange(16), r.choice([64, 64, 123, 120, 7, 1]), r.randrange(128))
        elif q < .84: c.L.core_midi(r.randrange(256), r.randrange(-300, 300), r.randrange(-300, 300))
        else: c.btn(r.randrange(10), r.randrange(2))
        x = c.run(r.choice([.003, .01, .03, .1])); fine &= bool(np.isfinite(x).all()); peak = max(peak, float(np.abs(x).max()))
    [c.btn(b, 0) for b in range(10)]; c.run(.1); c.L.core_midi(255, 0, 0); c.L.core_lock(0); c.L.core_kind(0)
    if c.st()[0]: c.tap(PLAY)
    c.run(9.); silent.append(rms(c.run(.3)))
ok('3780 random messages and pushes: the sound is always correct', fine and peak <= 1, peak); ok('and nothing stays', max(silent) < 1e-3, silent)
print('notes from outside:', 'all good' if not bad else f'{bad} bad'); sys.exit(bad > 0)
