import sys; from sp1sim import *
mips = float(sys.argv[1]); d = SP1(mips=int(mips)); u = Link(d)
try:
    on(d); d.cmd('panel Plug'); d.run(.4); u.open(); d.run(.2); d.tap('PLAY')
    for name, s in (('first song', None), ('16 FM notes, chords', song([R(2, 7, 11)] * 4)), ('16 table notes, chords', song([R(5, 7, 11)] * 4)), ('4 fast arpeggios, glass', song([R(3, 7, 11, 1)] * 4)), ('16 FM notes at 180', song([R(2, 7, 11)] * 4, g=(180, 160, 420, 450, 0, 13, 0)))):
        if s: u.send(b'l' + s)
        u.take(); r0 = d.get('i2s Status'); m = []
        for i in range(8): d.run(.25); x = last(u.take()); m.append((x['load'], x['peak'], x['state'][6], x['state'][7], x['active']))
        a = np.array(m[2:]) if 0 else m[2:]; print(f"{mips:g} MIPS {name:26s} load {sum(x[0] for x in a) / len(a):.0f} %, peak {max(x[1] for x in a)} %, table notes {[x[2] for x in a]}, FM notes {[x[3] for x in a]}, gaps {x['gaps']}, {d.get('i2s Status')}", flush=True)
    print(d.faults(), d.get('wdt LongestWait'), d.get('boot History'))
finally: d.close()
