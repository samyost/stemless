"""The easy mode on the simulated SP-1: is its sound the same as the sound of the core on this computer? All four styles, with new parts, and four things that a person taps."""
from listen import *
d = SP1()
try:
    d.trace(); [d.fader(i, .7) for i in range(1, 5)]; d.run(.3); d.record('/tmp/a.raw')
    d.press('FUNC'); d.run(1.5); d.release('FUNC'); d.run(.4); d.press('FUNC'); d.run(.1); d.press('PLAY'); d.run(3.2); d.release('PLAY'); d.release('FUNC'); d.run(.3); d.tap('PLAY'); d.run(3)
    you = lambda n: (d.press('FUNC'), d.run(.06), d.tap(f'T{n}'), d.release('FUNC'), d.run(.1))
    for n in range(4):
        d.tap('RUP'); d.run(2.5); d.tap('T1'); d.run(.6); d.tap('T4'); d.run(1.5); d.fader(2, .95); d.run(1); d.fader(2, .5); d.run(.5)
    for n, keys in ((1, ('T1', 'T3', 'T2', 'T3')), (2, ('T1', 'T1', 'T3', 'T2')), (3, ('T1', 'T3')), (4, ('T4', 'T3', 'T1', 'T2'))): you(n); [d.tap(t, hold=.06, after=.21) for t in keys]; d.run(3)
    d.tap('FUNC'); d.run(1); print(d.get('i2s Status'), d.faults()); d.record(''); c = d.calls()
finally: d.close()
ref, where = replay(c); sim = raw('/tmp/a.raw'); print(len(sim), len(ref)); v = compare(sim, ref, 'easy mode, four styles')[0]   # single samples can differ more: the crush rounds them to a few levels
print('the same sound' if v < -60 else 'NOT the same sound', f'{v:.0f} dB')
