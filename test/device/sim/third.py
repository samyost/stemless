from listen import *
d = SP1()
try:
    d.trace(); [d.fader(i, .8) for i in range(1, 5)]; d.run(.3); d.record('/tmp/a.raw')
    d.press('FUNC'); d.run(1.5); d.release('FUNC'); d.run(.4); d.tap('PLAY'); d.run(4)
    d.tap('T1'); d.press('T2'); d.run(.1); d.tap('PLUS'); d.tap('RUP'); d.release('T2'); d.run(3)
    d.press('FUNC'); d.run(.1); d.fader(2, .3); d.run(.3); d.release('FUNC'); d.run(1); d.fader(3, .4); d.run(2)
    print(d.get('i2s Status'), d.faults()); d.record(''); c = d.calls()
finally: d.close()
ref, where = replay(c); sim = raw('/tmp/a.raw'); print(len(sim), len(ref)); print(compare(sim, ref, 'first song and changes')[0])
