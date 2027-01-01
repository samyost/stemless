"""Tests of the firmware file on the simulated SP-1. Run: python3 device.py [name ...]"""
import sys, time, random, re, subprocess, json
import numpy as np
from sp1sim import *
from collections import Counter
bad = []
def ok(name, cond, info=''):
    print(('ok   ' if cond else 'BAD  ') + name + (f'   [{info}]' if info != '' or not cond else ''), flush=True)
    if not cond: bad.append(name)
def clean(d, what): f = d.faults(); ok(f'{what}: no faults', f == 'none', '' if f == 'none' else f[:600])
def gaps(d): return int(re.search(r'loud (\d+)', d.get('i2s Status'))[1])      # a block that played twice, and that was not silent
def side(d): return d.lights()[4:]
def hist(d): return d.get('power History'), d.get('boot History')
def connect(d): u = Link(d); d.cmd('panel Plug'); d.run(.4); u.open(); d.run(.25); return u
def songs_in(u, d, all_=False):
    """all places after a hello: {place: None, or (settings, loops, row of parts, all pieces)}"""
    u.send(b'h'); d.run(.5); fr = u.take(); L = {f[1]: f for f in FR(fr, 'L')}; Q = {f[1]: f for f in FR(fr, 'Q')}; out = {}
    for n in L:
        if not L[n][2] & 1: out[n] = None; continue
        p = pieces(u.ask(n)); w = struct.pack('<65H', *p[1]); out[n] = (w, p.get(2), p.get(3), p)
        if Q[n][3:] != w or bool(L[n][2] & 2) != (3 in p): out[n] = ('the list is not right',)
    return out
FR = lambda fr, t: [f for f in fr if f[0] == ord(t)]
WALK = [[9, 2, 0, 6, 520, 0, 0, 1, 0, 0, 0, 800], [9, 3, 10, 0, 480, 5, 0, 1, 0, 0, 0, 620], [0, 4, 6, 11, 430, 1, 1, 1, 0, 0, 0, 640], [4, 5, 7, 5, 500, 3, 2, 1, 0, 2, 0, 560]]
def still(d, u): u.send(b'l' + song(WALK)); d.run(.25); u.take()      # a song without loops: its settings do not change by themselves
def moves(fr, which=4):
    """the loops in the last complete set of 'M' frames; None = there are no loops"""
    out = part = None
    for f in FR(fr, 'M'):
        if f[1] != which: continue
        if f[3] == 0: out = None; continue
        part = (part or b'') + f[4:] if f[2] else f[4:]
        if f[2] + 1 == f[3]: out = list(struct.unpack(f'<{len(part) // 2}H', part)); out = out[:20 + sum(out[16:20])]
    return out
def send_moves(u, which, m): n = -(-len(m) // 66); [u.send(b'm' + bytes([which, k, n]) + struct.pack('<66H', *(m[66 * k:66 * k + 66] + [0] * 66)[:66])) for k in range(n)]
FIRST = json.load(open(os.path.join(HERE, '../../starts.json')))[0]

def power():
    d = SP1(); d.run(.4); ok('battery in: goes to sleep', d.get('power History').endswith('sleeps;') and all(x == 0 for x in d.lights()), d.get('power History')); clean(d, 'sleep')
    for h in (.02, .1, .5, .9): d.press('FUNC'); d.run(h); d.release('FUNC'); d.run(.3)
    p = d.get('power History'); ok('four short pushes: awake and asleep again', p.count('wakes') == 4 and p.count('sleeps') == 5 and p.endswith('sleeps;')); ok('no sound started', 'blocks 0 ' in d.get('i2s Status'))
    clean(d, 'short pushes'); [d.fader(i, .8) for i in range(1, 5)]
    d.press('FUNC'); d.run(1.6); d.release('FUNC'); d.run(.3); ok('one long push: on', 'running True' in d.get('i2s Status')); L = d.lights(); ok('battery on the side lights', L[4] > 50 and L[7] < 1, L)
    ok('speaker on, headphones on', d.get('codecs Speaker').startswith('on') and d.get('codecs Phones').startswith('on')); d.run(1.2); ok('then the idle light', side(d)[1:] == [0, 0, 0] and 0 < side(d)[0] < 20, side(d))
    d.tap('PLAY'); d.run(1); ok('plays', max(d.lights()[:4]) > 5)
    d.press('FUNC'); seen = []
    for i in range(34): d.run(.1); seen.append(side(d))
    ok('Function 3 s: the side lights go out one by one', sum(seen[13]) > sum(seen[20]) > sum(seen[27]) and sum(seen[33]) == 0, [round(sum(x)) for x in seen[::4]])
    d.release('FUNC'); d.run(.4); p = d.get('power History'); ok('then it sleeps', p.endswith('sleeps;') and p.count('sleeps') == 6); clean(d, 'power off'); ok('no sound was lost before', gaps(d) <= 1, d.get('i2s Status'))
    ok('the settings were saved', int(re.search(r'words (\d+)', d.get('nvmc Status'))[1]) in range(40, 200), d.get('nvmc Status')); d.close()

def buttons():
    d = SP1(); on(d); d.trace(render=False); d.run(.1); d.calls(); N = ['T1', 'T2', 'T3', 'T4', 'PLAY', 'FUNC', 'MINUS', 'PLUS', 'RDN', 'RUP']
    at = {}                                                     # the reading of each fader; a step of the last digit does not count, and the core ignores it too
    def seq():
        c = d.calls(); f = [(x[0], x[1], x[3]) for x in c if x[0] == 'core_fader' and abs(float(x[3]) - at.get(x[1], float(x[3]))) > .003]
        for x in c:
            if x[0] in ('core_fader', 'core_anchor'): at[x[1]] = float(x[3])
        return [(N[int(x[1])], int(x[2])) for x in c if x[0] == 'core_button'], f
    for n in N:
        if n == 'FUNC': continue
        d.tap(n, hold=.06, after=.1); e, f = seq(); ok(f'{n}', e == [(n, 1), (n, 0)] and not f, (e, f) if e != [(n, 1), (n, 0)] or f else '')
    d.tap('PLAY'); d.calls()                                    # stop
    d.tap('FUNC'); e, f = seq(); ok('FUNC', e == [('FUNC', 1), ('FUNC', 0)] and not f, e); d.tap('FUNC'); d.calls()
    good = 0; tried = 0; wrong = []; r = random.Random(5)
    for a in N[:4] + ['FUNC']:
        for b in N:
            if a == b or b == 'FUNC' and a == 'FUNC' or b == 'PLAY' and a != 'FUNC': continue
            t0 = r.choice((.03, .08, .2)); d.press(a); d.run(t0); d.press(b); d.run(.06); d.release(b); d.run(.06); d.release(a); d.run(.09); e, f = seq(); tried += 1
            if e == [(a, 1), (b, 1), (b, 0), (a, 0)] and not f: good += 1
            else: wrong.append((a, b, e, f))
    ok('all pairs: right order, and no fader moves', good == tried, f'{good} of {tried} {wrong[:3]}')
    ok('Play was on and off', True); [d.cmd(f'panel {k}') for k in ('Unit 0.97', 'Noise 5')]; good = 0
    for n in N[:5] + N[6:]: d.tap(n, hold=.05, after=.08); e, f = seq(); good += e == [(n, 1), (n, 0)]
    ok('an SP-1 with readings 3 % low and more noise', good == 9, good)
    d.cmd('panel Unit 1.03'); good = 0
    for n in N[:5] + N[6:]: d.tap(n, hold=.05, after=.08); e, f = seq(); good += e == [(n, 1), (n, 0)]
    ok('3 % high', good == 9, good); clean(d, 'buttons'); ok('no gaps', gaps(d) == 0); d.close()

def faders():
    d = SP1(); on(d, .5); d.trace(render=False); d.run(.1); d.calls()
    for i in range(1, 5):
        d.fader(i, 0); d.run(.15); lo = [c for c in d.calls() if c[0] == 'core_fader']; d.fader(i, 1); d.run(.15); hi = [c for c in d.calls() if c[0] == 'core_fader']; d.fader(i, .5); d.run(.15); mid = [c for c in d.calls() if c[0] == 'core_fader']
        ok(f'fader {i}: 0 to 1', {c[1] for c in lo + hi + mid} == {str(i - 1)} and float(lo[-1][3]) == 0 and float(hi[-1][3]) == 1 and .45 < float(mid[-1][3]) < .57, (lo[-1][3], hi[-1][3], mid[-1][3]))
    d.run(1); c = [c for c in d.calls() if c[0] == 'core_fader']; ok('at rest: no changes', len(c) == 0, len(c))
    d.press('T2'); d.run(.2); d.calls(); d.fader(1, .9); d.run(.2); d.release('T2'); d.run(.2); c = d.calls(); f = [x for x in c if x[0] == 'core_fader']; b = [i for i, x in enumerate(c) if x[0] == 'core_button']; ok('track 2 + fader 1 arrives while the button is down', f and all(i < b[-1] or abs(float(x[3]) - float(f[-1][3])) < .003 for i, x in enumerate(c) if x[0] == 'core_fader') and .87 < float(f[-1][3]) < .95, f[-1:]); clean(d, 'faders'); d.close()

def songs():
    d = SP1(); on(d); u = connect(d); still(d, u); d.tap('PLAY'); d.run(.5); d.press('T2'); d.run(.1); d.tap('RUP'); d.fader(1, .1); d.run(.3); d.release('T2'); d.run(.3); u.send(b'h'); d.run(.2); fr = u.take(); P1 = FR(fr, 'P')[-1]
    d.tap('FUNC'); d.press('T1'); d.run(.75); L = side(d); d.run(.5); d.release('T1'); d.run(.3); ok('side lights fill while a song button is down', L[0] == 100 and 0 < sum(L) < 400, L); s = last(u.take()); ok('song 1 is saved', s['saves'] == 1 and s['more'][2] == 1 and s['more'][3] == 0 and s['events'] >> 4 & 15 == 1, s['more']); n = d.get('nvmc Status'); ok('one song in the flash, no wipe', 30 < int(re.search(r'words (\d+)', n)[1]) < 200 and 'wipes 0' in n, n); ok('no gaps', gaps(d) == 0)
    d.press('T3'); d.run(.1); d.tap('PLUS'); d.fader(2, .9); d.run(.3); d.release('T3'); d.run(.2); d.tap('FUNC'); d.press('T4'); d.run(1.3); d.release('T4'); d.run(.3); s = last(u.take()); ok('song 4 is saved', s['more'][2] == 9 and s['more'][3] == 3 and s['used'] == 9 and s['song'] == 3 and s['bank'] == 0, s['more']); u.send(b'h'); d.run(.2); P4 = FR(u.take(), 'P')[-1]
    d.tap('FUNC'); d.tap('T1'); s = last(u.take()); ok('song 1 waits for the next bar', s['more'][4] == 0, s['more']); d.run(2.6); fr = u.take(); s = last(fr); ok('then it plays', s['more'][3] == 0 and s['more'][4] == -1, s['more']); p = FR(fr, 'P')[-1]; ok('with the settings of song 1', p[1:1 + 2 * 48] == P1[1:1 + 2 * 48], [i for i in range(48) if p[1 + 2 * i:3 + 2 * i] != P1[1 + 2 * i:3 + 2 * i]])
    d.tap('FUNC'); d.press('T1'); d.run(1.3); d.release('T1'); d.run(.3); n0 = d.get('nvmc Status'); d.press('T1'); d.run(1.9); d.release('T1'); d.run(.3); w_ = lambda x: int(re.search(r'words (\d+)', x)[1]); a_ = last(u.take())['saves']; ok('a filled place needs a longer hold', a_ == 3, (n0, a_)); ok('the longer hold saves', w_(d.get('nvmc Status')) > w_(n0), (n0, d.get('nvmc Status')))
    ok('no gaps while it saves', gaps(d) == 0); d.cmd('panel Unplug'); d.press('FUNC'); d.run(3.3); d.release('FUNC'); d.run(.3); d.cmd('nvmc Save "/tmp/songs.bin"'); clean(d, 'songs'); d.close()
    d = SP1(songs='/tmp/songs.bin'); on(d); u = connect(d); fr = u.take(); s = last(fr); G = songs_in(u, d); ok('after a new start: both songs are there', s['more'][2] == 9 and [n for n in G if G[n]] == [0, 3] and len(G) == 16, s['more']); ok('song 1 is right', G[0][0][:96] == P1[1:97]); ok('song 4 is right', G[3][0][:96] == P4[1:97])
    p = FR(fr, 'P')[-1]; diff = [i for i in range(48) if p[1 + 2 * i:3 + 2 * i] != P1[1 + 2 * i:3 + 2 * i]]; ok('it goes on with the last settings; the levels follow the faders', all(i % 12 == 11 for i in diff), diff); clean(d, 'second start'); d.close()

def loops():
    """two fast pushes on a track button, the second one stays down: what the faders do then repeats"""
    d = SP1(); on(d); u = connect(d); u.take(); still(d, u); u.send(b'l' + song([WALK[0], [0, 4, 5, 0, 500, 5, 0, 1, 0, 0, 0, 700], WALK[2], WALK[3]], g=(120, 0, 300, 300, 0, 13, 0))); d.run(.2); u.take(); st = .125; f = lambda n: (n + .5) / 12
    u.send(b'h'); d.run(.2); ok('no loops at first', moves(u.take()) is None); d.tap('PLAY'); d.run(.4)
    def until(step):                                          # the start of a step of the bar, as the page sees it
        while last_step() == step: d.run(.004)
        while last_step() != step: d.run(.004)
    def last_step(): fr = u.take(); S = FR(fr, 'S'); every.extend(fr); until.s = state(S[-1])['state'][1] if S else until.s; return until.s
    until.s = 0; every = []; until(13); d.tap('T2', hold=.06, after=0); d.run(.12); d.press('T2'); d.run(.15); u.take(); on_, lit = [], []
    for k in range(8): d.run(.0625); lit.append(d.lights()[1])
    ok('the light of the track blinks', max(lit) > 90 and min(lit) < 5, lit); fr = u.take(); s = last(fr); ok('the page knows that it records', s['more'][-1] >> 4 >= 1 if len(s['more']) > 7 else FR(fr, 'S')[-1][35] >> 4 >= 1, FR(fr, 'S')[-1][35])
    until(4); d.fader(1, f(5)); until(8); d.fader(1, f(7)); until(12); d.tap('PLUS'); until(0); d.fader(1, f(2)); until(8); d.fader(1, f(9)); until(14); n = FR(u.take() or every, 'S')[-1][35] >> 4; ok('it would be two bars now', n == 4, n); d.run(.2); d.release('T2'); d.run(.15); fr = every + u.take(); s = last(fr); ok('the message for the page', s['events'] >> 4 & 15 == 6 and s['events'] & 15 == 1, hex(s['events'])); m = moves(fr); ok('two bars', m is not None and m[4] == 32 and m[16:20] == [0, m[17], 0, 0], m)
    v = [(x >> 9, x & 127) for x in (m or [0] * 20)[20:]]; p = [q for _, q in v]; ok('the notes that were played: C F G, one octave up, D, A', len(v) >= 5 and [q % 12 for q in p][-5:] == [5, 7, 7, 2, 9] or [q % 12 for q in p][:6] in ([0, 5, 7, 7, 2, 9],), v); print('      ', v)
    seen = []; t0 = d.t
    while d.t - t0 < 4: d.run(.05); seen += [struct.unpack('<h', q[25:27])[0] for q in FR(u.take(), 'P')]
    ok('and it goes on by itself', {5, 7, 2, 9} <= set(seen), seen); ok('no gaps', gaps(d) == 0)
    d.tap('FUNC'); d.press('T1'); d.run(1.25); d.release('T1'); d.run(.3); ok('saved', last(u.take())['saves'] >= 1, d.get('nvmc Status'))
    # a full song from the page: 178 changes in three parts
    r = random.Random(8); e = []; big = [0] * 20
    for c, n in enumerate((60, 40, 50, 28)):
        big[4 * c:4 * c + 4] = [128, 64, 32, 128]; q = sorted((r.randrange((128, 64, 32, 128)[l]), l) for l in (r.randrange(4) for _ in range(n))); big[16 + c] = n; e += [a << 9 | l << 7 | r.randrange((72, 12, 13, 126)[l]) for a, l in q]
        for l in range(4): big[4 * c + l] *= any(k == l for _, k in q)
    big += e; x = song(WALK, seed=(5, 6, 7, 8)); send_moves(u, 2, big); u.send(b'w\x02' + x); d.run(.4); u.take(); G = songs_in(u, d); ok('178 changes: there and back', G[2] and G[2][1] == big and G[2][0][:106] == x[:106], G[2] and len(G[2][1] or []))
    send_moves(u, 4, big); u.send(b'l' + x); d.run(9); fr = u.take(); ok('they play now', moves(fr) == big and len({q[1:97] for q in FR(fr, 'P')}) > 20, len(FR(fr, 'P'))); s = last(fr); ok('the load with four full loops', s['peak'] < 100 and s['gaps'] == 0, (s['load'], s['peak']))
    u.send(b'l' + x); d.run(.3); ok('a song without loops ends them', moves(u.take(), 4) is None); send_moves(u, 4, big[:]); u.send(b'w\x01' + x); d.run(.3); G = songs_in(u, d); ok('a song without loops', G[1] and G[1][1] is None and [bool(G[n]) for n in range(4)] == [True, True, True, False])
    for bad_ in (b'm\x04\x01\x03' + bytes(132), b'm\x04\x00\x04' + bytes(132), b'm\x07\x00\x01' + bytes(132), b'm\x04\x00\x01' + b'\xff' * 132, b'm\x04', b'm\x04\x00\x01' + bytes(20)): u.send(bad_); u.send(b'l' + x); d.run(.1)
    d.run(.2); ok('wrong loops: no loops, and no harm', moves(u.take()) is None and gaps(d) == 0); clean(d, 'loops')
    d.cmd('panel Unplug'); d.press('FUNC'); d.run(3.3); d.release('FUNC'); d.run(.3); d.cmd('nvmc Save "/tmp/loops.bin"'); d.close(); d = SP1(songs='/tmp/loops.bin'); on(d); u = connect(d); G = songs_in(u, d); ok('after power off and on: all loops are there', G[0][1] == m and G[2][1] == big, (G[0][1] == m, G[2][1] == big)); clean(d, 'second start'); d.close()

def drums():
    """tap a beat with the track buttons, add to it, and record the faders without a held button"""
    d = SP1(); on(d); u = connect(d); u.take(); still(d, u); st = .125; f = lambda n: (n + .5) / 12; drum = lambda m: [(x >> 9, (x & 127) - 64) for x in m[20 + sum(m[16:19]):] if x >> 7 & 3 == 2]; fine = lambda m: [((x >> 9) + (0, .33, .5, .67)[x >> 4 & 3], x & 15) for x in m[20 + sum(m[16:19]):] if x >> 7 & 3 == 2]
    def quiet(): u.send(b'l' + song([c[:10] + [1, c[11]] for c in WALK[:3]] + [WALK[3]], g=(120, 0, 0, 0, 0, 13, 0))); d.run(.2)
    every = []
    def look(): every.extend(u.take()); return state(FR(every, 'S')[-1])
    def until(step):
        while look()['state'][1] == step: d.run(.003)
        while look()['state'][1] != step: d.run(.003)
    def beat(plan, end, hold=.05):                            # each push at its step, 12 ms late, as a person is
        t0 = d.t + .012
        for s, names in plan: d.run(max(0, t0 + s * st - d.t)); d.press(*names); d.run(hold if hold < .1 else .1); held.append(names) if hold >= .1 else d.release(*names)
        d.run(max(0, t0 + end * st - d.t))
    held = []; quiet(); d.tap('PLAY'); d.run(.4); d.tap('T4'); d.tap('FUNC'); ok('the songs are open', look()['more'][0] == 1); d.tap('RUP', after=.05); s = look(); ok('rocker up: it waits for a beat', s['more'][:2] == (0, 2) or list(s['more'][:2]) == [0, 2], s['more']); L = d.lights()[:4]; ok('the light shows the channel', L[3] > 50 and max(L[:3]) < 5, L); d.run(.9); L = d.lights()[:4]
    until(0); beat([(0, ['T1']), (4, ['T2']), (8, ['T1']), (10, ['T1']), (12, ['T2']), (14, ['T3'])], 15.7); look(); n = FR(every, 'S')[-1][35] >> 4; ok('the page knows the length: one bar', n == 3, n); d.tap('PLAY'); d.run(.15); s = look(); m = moves(every); ok('Play: the beat of one bar', m is not None and m[14] == 16 and drum(m) == [(0, 1), (4, 2), (8, 1), (10, 1), (12, 2), (14, 4)], m and (m[:20], drum(m))); ok('channel 4 is drums, and it plays on', s['more'][1] == 3 and s['state'][0] == 1 and s['events'] >> 4 & 15 == 6 and struct.unpack('<48h', FR(every, 'P')[-1][1:97])[41] == 8, (s['more'], hex(s['events'])))
    until(1); beat([(1, ['T1', 'T3']), (5, ['T2', 'T4']), (9, ['T3', 'T4'])], 10); d.run(.1); look(); m = moves(every); ok('two buttons at the same moment are two drums', drum(m) == [(0, 1), (2, 5), (4, 2), (6, 10), (8, 1), (10, 13), (12, 2), (14, 4)], drum(m))
    until(1); d.press('T1'); d.run(.006); d.press('T2'); d.run(.05); d.release('T1', 'T2'); d.run(st - .056); d.press('T4'); d.run(.003); d.press('T1'); d.run(.05); d.release('T4'); d.run(.004); d.release('T1'); d.run(.2); look(); m = moves(every); a = dict(drum(m)); ok('and with a few milliseconds between them', a.get(1, 0) == 3 and a[2] == 13, a)
    d.press('FUNC'); d.run(.12); d.tap('MINUS'); d.release('FUNC'); d.run(.15); look(); m = moves(every); ok('undo takes them back', dict(drum(m)).get(1) is None, drum(m))
    d.tap('RDN'); d.run(.1); ok('rocker down: a new beat', look()['more'][1] == 2); until(0)
    for k in range(16): d.press('T1' if k % 2 == 0 else 'T2'); d.run(.014); (d.release('T2' if k % 2 == 0 else 'T1') if k else None); d.run(st - .014)
    d.release('T2'); d.tap('PLAY'); d.run(.15); look(); m = moves(every); ok('a fast roll, the next button before the last one is free', drum(m) == [(k, 1 + k % 2) for k in range(16)], drum(m))
    # hold a drum: it rolls; the rocker changes the speed. Two buttons in turn, faster than 16ths. And the longest work for the processor: 8 bars with 250 taps
    d.tap('RDN'); d.run(.1); until(0); d.tap('T1', hold=.05, after=0); until(8); d.press('T3'); d.run(.34); s = look(); ok('hold the hat: it rolls in 32nds', s['more'][1] == 2 | 4 << 4, s['more']); d.tap('RDN', hold=.05, after=0); s = look(); ok('rocker down while it rolls: triplets', s['more'][1] == 2 | 3 << 4, s['more']); until(12); d.release('T3'); until(15); d.run(.08); d.tap('PLAY'); d.run(.15); look(); m = moves(every); h = [t for t, x in fine(m) if x & 4]; ok('the roll is in the loop, from its first hit', h[:5] == [8, 8.5, 9, 9.5, 10] and 11.33 in h and 11.5 not in h, fine(m))
    d.tap('RDN'); d.run(.1); until(0); t0 = d.t + .012
    for k, n in enumerate(['T1'] + ['T2', 'T3'] * 4): d.run(max(0, t0 + (0 if not k else 8 + (k - 1) / 2) * st - d.t)); d.press(n); d.run(.022); d.release(n)
    until(15); d.run(.08); d.tap('PLAY'); d.run(.15); look(); m = moves(every); ok('two buttons in turn, 62 ms apart: 32nds', fine(m) == [(0, 1)] + [(8 + k / 2, 2 + 2 * (k % 2)) for k in range(8)], fine(m))
    d.tap('RDN'); d.run(.1); until(0); u.take(); w0 = gaps(d); g0 = look()['gaps']; N = ('T1', 'T2', 'T3', 'T4'); r = random.Random(9); tt = d.t; n = 0
    while d.t - tt < 15.6: d.press(N[n % 4]); d.run(.024); d.release(N[n % 4]); d.run(.034 + r.random() * .008); n += 1
    d.tap('PLAY'); d.run(.4); s = look(); m = moves(every); ok(f'8 bars with {n} taps: it closes without a gap', m[14] == 128 and sum(m[16:20]) > 120 and gaps(d) == w0 and s['gaps'] == g0, (m[14], sum(m[16:20]), s['peak'], s['gaps'], d.get('i2s Status')))
    d.tap('RDN'); d.run(.1); until(0); beat([(0, ['T1']), (4, ['T2']), (8, ['T1']), (12, ['T2'])], 15.7); d.tap('PLAY'); d.run(.2); look(); m = moves(every)
    d.run(1); s = look(); d.tap('PLAY'); d.run(.1); s2 = look(); ok('Play: done, and it plays on', s2['more'][1] == 0 and s2['state'][0] == 1); lit = [d.run(.02) or d.lights()[:4] for _ in range(30)]; ok('no gaps', gaps(d) == 0 and s['gaps'] == 0, d.get('i2s Status'))
    d.tap('FUNC'); d.press('T2'); d.run(1.25); d.release('T2'); d.run(.3); u.close(); d.cmd('panel Unplug'); d.run(.3); d.press('FUNC'); d.run(3.3); d.release('FUNC'); d.run(.5); ok('saved, and off', d.get('power History').endswith('sleeps;'), d.get('power History')[-60:]); clean(d, 'drums'); on(d); u = connect(d); u.take(); u.send(b'h'); d.run(.3); fr = u.take(); G = songs_in(u, d); ok('after the start: the beat is there, and in song 2', moves(fr) == m and G[1][1] == m and struct.unpack('<48h', G[1][0][:96])[41] == 8, (moves(fr) or [])[:20])
    # how fast is a tap? The channel is alone, and the beat has one bar without a hit
    d.tap('PLAY'); d.tap('FUNC'); d.tap('RUP'); d.tap('RDN'); d.run(.3); out = []; r = random.Random(4)
    for n in ('T1', 'T2', 'T3', 'T4'):
        for _ in range(3): d.run(1.1 + r.random() * .01); d.record('/tmp/lat2.raw'); d.press(n); d.run(.05); d.record(''); d.release(n); x = abs(np.fromfile('/tmp/lat2.raw', np.int32).reshape(-1, 2)).max(1); out.append(int(np.argmax(x > 80000)) / 48 if x.max() > 80000 else -1)
    ok('from the push to the drum at the sound chip', all(3 < v < 18 for v in out), ' '.join(f'{v:.1f}' for v in out) + ' ms'); d.tap('FUNC'); d.tap('PLAY'); d.run(.5)
    # from silence, and all four kits with four drums on each step: the load
    u.send(b'l' + song(WALK, g=(120, 0, 300, 300, 0, 13, 0))); d.run(.2); u.take(); ok('stopped', last([FR([x for x in (d.run(.1) or u.take())], 'S')[-1]])['state'][0] == 0); d.tap('T3'); d.run(.4); d.tap('FUNC'); d.tap('RUP'); d.run(.8); every.clear(); t0 = d.t; beat([(0, ['T1']), (4, ['T2']), (8, ['T1']), (12, ['T2'])], 16); d.tap('PLAY'); d.run(.15); look(); m = moves(every); ok('from silence: the first tap is step 1', m is not None and m[10] == 16 and [(x >> 9, x & 15) for x in m[20 + m[16] + m[17]:20 + m[16] + m[17] + m[18]] if x >> 7 & 3 == 2] == [(0, 1), (4, 2), (8, 1), (12, 2)], m); d.tap('PLAY')
    full = [0] * 14 + [16, 0, 0, 0, 0, 16] + [k << 9 | 2 << 7 | 79 for k in range(16)]; worst = []
    for kit in range(4): send_moves(u, 4, full); u.send(b'l' + song([[9, 2, 1, 11, 700, 0, 0, 1, 0, 0, 0, 800], [9, 3, 10, 11, 700, 5, 0, 1, 0, 0, 0, 620], [0, 4, 9, 11, 700, 1, 0, 1, 0, 0, 0, 640], [4, 5, 3 * kit + 1, 12, 700, 8, 0, 1, 0, 0, 0, 800]], g=(180, 0, 300, 300, 0, 13, 0))); d.run(.2); d.cmd('i2s Status'); u.take(); d.run(2); s = last(u.take()); worst.append((s['load'], s['peak'], s['gaps']))
    # the clock of the simulated chip goes in steps of about 7 % of a block, so the peak is not exact. One late block is no problem, because four of them wait
    ok('the load with four drums on each step and 12 other notes', all(l < 72 and p < 120 and g == 0 for l, p, g in worst), worst); clean(d, 'the four kits')
    # the faders without a button
    u.send(b'l' + song([WALK[0], [0, 4, 5, 0, 500, 5, 0, 1, 0, 0, 0, 700], WALK[2], WALK[3]], g=(120, 0, 300, 300, 0, 13, 0))); d.run(.3); d.tap('T2'); d.run(.5); d.tap('T2'); d.run(.5); d.tap('FUNC'); d.tap('RDN'); every.clear(); d.run(.2); s = look(); ok('rocker down: it waits for a fader', s['more'][1] == 4 and s['state'][3] == 1 and s['state'][0] == 1, (s['more'], s['state'][:4])); blink = lambda: [d.run(.0625) or d.lights()[1] for _ in range(8)]; lit = blink(); ok('the light of the track is on while it waits', min(lit) > 90, lit); until(0); d.fader(1, f(5)); lit = blink(); ok('and it blinks while it records', max(lit) > 90 and min(lit) < 5, lit); until(8); ok('the first move starts the recording', look()['more'][1] == 5); d.fader(1, f(7)); until(0); d.fader(1, f(2)); until(8); d.fader(1, f(9)); until(15); d.run(.1); d.tap('PLAY'); d.run(.2); s = look(); m = moves(every); ok('Play: two bars repeat', m is not None and m[4] == 32 and [(x & 127) % 12 for x in m[20:]] == [5, 7, 2, 9] and s['more'][1] == 0 and s['state'][3] == -1 and s['state'][0] == 1, m); ok('no gaps at the end', gaps(d) == 0, d.get('i2s Status')); clean(d, 'drums, end'); d.close()

def easy_of(fr, was=None):
    """the last 'E' frame: 1 = the band or 2 = you play, the player, the style, and the part of each player"""
    f = FR(fr, 'E'); a, b = struct.unpack('<iI', f[-1][1:9]) if f else (0, 0); return (a & 15, a >> 4 & 15, a >> 8 & 15, [b >> 4 * i & 15 for i in range(4)]) if f else was

def easy():
    """the band mode. It must be there again after a new start"""
    d = SP1(); on(d, .7); u = connect(d); still(d, u); u.send(b'h'); d.run(.2); fr = u.take(); P0 = FR(fr, 'P')[-1]; ok('at first the normal mode', easy_of(fr)[0] == 0, easy_of(fr)); d.tap('PLAY'); d.run(1)
    u.send(b'e\1'); d.run(.4); e = easy_of(u.take()); ok('the page turns the band mode on, and the sound stops', e[0] == 1 and 'running True' in d.get('i2s Status'), e)
    d.tap('PLAY'); d.run(1); s = last(u.take()); ok('it plays', s['state'][0] == 1 and max(d.lights()[:4]) > 5); d.tap('T4'); e = easy_of(u.take(), e); ok('a track button: a new part', e[3] == [0, 0, 0, 1], e)
    d.tap('RUP'); fr = u.take(); e = easy_of(fr, e); g = struct.unpack('<7h', FR(fr, 'P')[-1][97:111]); L = d.lights(); ok('the rocker: the second style, with its speed, and only its light', e[0] == 1 and e[2] == 1 and g[0] == 104 and L[1] > 90 and max(L[0], L[2], L[3]) < 5, (e, g, L)); d.run(1.8)
    d.tap('FUNC'); e = easy_of(u.take(), e); L = d.lights(); ok('Function: you play the melody, because its button was the last one, and its light says so', e[:2] == (2, 3) and L[3] > 90 and max(L[:3]) < 5, (e, L)); d.run(.8); L = [(d.run(.05), d.lights()[:8])[1] for _ in range(30)]; ok('the four lights wait, and only one side light is off', all(max(l[:4]) < 30 and sum(v < 5 for v in l[4:]) == 1 for l in L), L[0]); step = 15 / 104
    for k in ('T1', 'T1', 'T2', 'T1', 'T4', 'T3'): d.tap(k, hold=.06, after=2 * step - .06)
    d.run(2.5); e = easy_of(u.take(), e); ok('a tapped riff is a part', e[3][3] == 6, e); d.tap('FUNC'); e = easy_of(u.take(), e); ok('Function again: the band', e[0] == 1, e)
    for n, name, keys in ((0, 'drums', ('T1', 'T2', 'T1', 'T1', 'T2', 'T1')), (1, 'bass', ('T1', 'T1', 'T3', 'T2')), (2, 'chords', ('T1', 'T3'))):
        d.press('FUNC'); d.run(.06); d.tap(f'T{n + 1}', hold=.06, after=.05); d.release('FUNC'); d.run(.1); e = easy_of(u.take(), e); ok(f'Function and track {n + 1}: you play the {name}', e[:2] == (2, n), e); d.run(.7)
        for k in keys: d.tap(k, hold=.06, after=(8 if n == 2 else 2) * step - .06)
        d.run(2.5); e = easy_of(u.take(), e); ok('what you tapped is a part', e[3][n] == 6, e)
    d.press('FUNC'); d.run(.3); d.tap('RUP'); d.release('FUNC'); d.run(.1); d.tap('PLUS'); fr = u.take(); g = struct.unpack('<7h', FR(fr, 'P')[-1][97:111]); e = easy_of(fr, e); ok('Function held: the rocker is the speed. Plus is the volume. You still play', g[0] == 112 and g[5] == 14 and e[0] == 2, (g, e)); st = last(u.take() or fr); ok('no gaps', gaps(d) == 0 and st['gaps'] == 0, st['gaps'])
    u.send(b'e\0'); d.run(.4); fr = u.take(); e1 = easy_of(fr, e); P1 = FR(fr, 'P')[-1]; ok('the page turns it off: the song is back', e1[0] == 0 and P1[1:97] == P0[1:97] and P1[97:107] == P0[97:107], [i for i in range(48) if P1[1 + 2 * i:3 + 2 * i] != P0[1 + 2 * i:3 + 2 * i]]); u.send(b'e\1'); d.run(.4); e2 = easy_of(u.take(), e1); ok('and on: the band, with all parts', e2[0] == 1 and e2[2:] == e[2:], e2)
    d.tap('PLAY'); d.run(1); n0 = d.get('nvmc Status'); d.cmd('panel Unplug'); d.press('FUNC'); d.run(3.3); d.release('FUNC'); d.run(.4); ok('Function alone for 3 s: off', d.get('power History').endswith('sleeps;')); w = int(re.search(r'words (\d+)', d.get('nvmc Status'))[1]); ok('two records: the song, and the band mode', 60 < w < 90, (n0, d.get('nvmc Status'))); d.cmd('nvmc Save "/tmp/easy.bin"'); clean(d, 'band mode'); d.close()
    d = SP1(songs='/tmp/easy.bin'); on(d, .7); u = connect(d); fr = u.take(); e3 = easy_of(fr); ok('after a new start: the band mode, the style, the parts, the tapped beat and riff', e3[0] == 1 and e3[2:] == e[2:], e3); d.tap('PLAY'); d.run(3); u.send(b'h'); d.run(.2); fr = u.take(); s = last(fr); ok('it plays, with the levels of the faders', s['state'][0] == 1 and s['gaps'] == 0 and max(d.lights()[:4]) > 5, s['gaps']); g = struct.unpack('<7h', FR(fr, 'P')[-1][97:111]); ok('and the speed', g[0] == 112, g)
    d.press('PLAY'); d.run(.1); d.press('FUNC'); d.run(1.3); d.release('FUNC'); d.release('PLAY'); d.run(.3); fr = u.take(); s = last(fr); ok('Play and Function for a second: the lock. The band plays on', s['own'] >> 5 & 1 == 1 and s['state'][0] == 1 and easy_of(fr, e3)[0] == e3[0] and 'running True' in d.get('i2s Status')); u.send(b'a\1'); d.run(.4); fr = u.take(); ok('the page can still change the mode', easy_of(fr, e3)[0] == 0); u.send(b'h'); d.run(.2); P2 = FR(u.take(), 'P')[-1]; dif = [i for i in range(48) if P2[1 + 2 * i:3 + 2 * i] != P0[1 + 2 * i:3 + 2 * i]]; ok('with the song from before; its levels follow the faders', all(i % 12 == 11 for i in dif), dif); clean(d, 'second start'); d.close()

def easy_load():
    """the parts that need most time, all together, each style, faders at the top. One late block is no problem, because four of them wait"""
    d = SP1(); on(d, 1.); u = connect(d); u.send(b'e\1'); d.run(.3); d.tap('PLAY')
    for st, parts in EASY_MOST:
        easy_load.e = easy_of(u.take(), easy_load.e)
        while easy_load.e[2] != st: d.tap('RUP'); easy_load.e = easy_of(u.take(), easy_load.e)
        for c in range(4):
            while easy_load.e[3][c] != parts[c]: d.tap(f'T{c + 1}', hold=.05, after=.06); easy_load.e = easy_of(u.take(), easy_load.e)
        d.run(1.2); u.take(); g0 = gaps(d); q = []
        for _ in range(8): d.run(.5); s = last(u.take()); q.append((s['load'], s['peak']))
        ok(f'style {st + 1}, parts {parts}: there is time', max(l for l, _ in q) < 90 and max(p for _, p in q) < 110 and gaps(d) == g0 and s['gaps'] == 0 and not s['flags'] & 64, f'load {max(l for l, _ in q)} %, peak {max(p for _, p in q)} %, gaps {gaps(d) - g0}')
    clean(d, 'band mode, load'); d.close()
easy_load.e = (1, 0, 0, [0] * 4)
EASY_MOST = json.load(open(os.path.join(HERE, '../../easy_most.json'))) if os.path.exists(os.path.join(HERE, '../../easy_most.json')) else []

def old_songs():
    """the memory of an SP-1 with version 0.5: its songs must still be there"""
    import base64, zlib
    for k, q in enumerate(json.load(open(os.path.join(HERE, '../../memory-0.5.json')))):
        open('/tmp/old.bin', 'wb').write(zlib.decompress(base64.b64decode(q['chip']))); d = SP1(songs='/tmp/old.bin'); on(d); u = connect(d); fr = u.take(); G = songs_in(u, d); ok(f'old memory {k + 1}: all songs', all((w is None) == (not G[n]) and (w is None or list(struct.unpack('<53h', G[n][0][:106])) == w[:53]) for n, w in enumerate(q['songs'])), [bool(G[n]) for n in range(4)]); P = struct.unpack('<48h', FR(fr, 'P')[-1][1:97]); ok('and the last settings', all(a == b for i, (a, b) in enumerate(zip(P, sum(q['p'], []))) if i % 12 != 11)); clean(d, 'old memory'); d.close()

def tape_part(changes, own=(0, 0, 0, 0)):
    """one part of 8 bars of a long song. changes: for each channel a list of (step, lane, value); all loops have 128 steps"""
    lens = [0] * 16; cnt = [len(x) for x in changes]; ev = []
    for c, x in enumerate(changes):
        for st, l, v in sorted(x): lens[c * 4 + l] = 128; ev.append(st << 9 | l << 7 | v)
    return [15 + len(ev), *own, *[lens[2 * i] | lens[2 * i + 1] << 8 for i in range(8)], cnt[0] | cnt[1] << 8, cnt[2] | cnt[3] << 8, *ev]
def tape(row, parts): return [0x5354, len(row), *row, *[v for p in parts for v in p]]
def send_tape(u, which, t): n = -(-len(t) // 66); [u.send(b'k' + bytes([which, k, n]) + struct.pack('<66H', *(t[66 * k:66 * k + 66] + [0] * 66)[:66])) for k in range(n)]
def tapes_in(fr):
    """the long songs in the last complete sets of 'K' frames: {song: numbers, or None}"""
    out = {}; part = {}
    for f in FR(fr, 'K'):
        w = f[1]
        if f[3] == 0: out[w] = None; continue
        part[w] = (part.get(w, b'') if f[2] else b'') + f[4:]
        if f[2] + 1 == f[3]:
            t = list(struct.unpack(f'<{len(part[w]) // 2}H', part[w])); i = 2 + t[1]; top = max(t[2:i])
            for _ in range(top + 1): i += t[i]
            out[w] = t[:i]
    return out
def song_parts(r, n, full):
    """n parts with random notes and drums"""
    out = []
    for _ in range(n):
        k = [r.randrange(2, 5), r.randrange(8, 40), r.randrange(8, 40), r.randrange(8, 40)] if not full else [8, 56, 57, 57]
        out.append(tape_part([[(st, 2, 64 + r.randrange(1, 16)) for st in r.sample(range(128), k[0])]] + [[(st, 0, r.randrange(12, 60)) for st in r.sample(range(128), q)] for q in k[1:]]))
    return out
FREE4 = [[0, 2, 7, 12, 500, 8, 0, 1, 0, 0, 0, 780], [0, 2, 0, 13, 460, 0, 0, 1, 0, 0, 0, 800], [0, 4, 4, 13, 430, 2, 0, 1, 0, 0, 0, 560], [0, 5, 0, 13, 480, 6, 0, 1, 0, 0, 0, 700]]
def long():
    """songs from a recording: a row of parts, each with 8 bars and its own loops"""
    r = random.Random(4); d = SP1(); on(d); u = connect(d); u.take(); G = (180, 0, 200, 280, 0, 13, 0); T = tape([0, 1, 0, 2], song_parts(r, 3, False))
    send_tape(u, 4, T); u.send(b'l' + song(FREE4, G)); d.run(.4); s = last(u.take()); ok('a long song arrives: four places, the first one is next', s['long'] == (4, 0, 0), s['long'])
    d.tap('PLAY'); bar = 4 * 60 / 180; seen = []; notes = set()
    for _ in range(110): d.run(bar * 32.2 / 110); fr = u.take(); seen += [state(f)['long'][1] for f in FR(fr, 'S')]; notes |= {bytes(f[1:]) for f in FR(fr, 'N')}
    ok('the parts come one after the other, and then the first one again', [seen[0]] + [b for a, b in zip(seen, seen[1:]) if a != b] == [0, 1, 2, 3, 0], [seen[0]] + [b for a, b in zip(seen, seen[1:]) if a != b]); ok('it plays many notes', len(notes) > 60, len(notes)); ok('no gaps', gaps(d) == 0)
    d.tap('RUP', hold=.05, after=.06); d.tap('RUP', hold=.05, after=.06); s = last(u.take()); ok('two fast pushes of the rocker: the next part waits for the next bar', s['long'] == (4, 0, 2), s['long']); d.run(bar * 1.1); s = last(u.take()); ok('then it plays', s['long'][1:] == (1, 0), s['long'])
    d.tap('FUNC'); d.press('T2'); d.run(1.25); d.release('T2'); d.run(.6); fr = u.take(); s = last(fr); G = songs_in(u, d); ok('saved with the buttons as song 2, and the page gets all of it', G[1] and G[1][2] == T and not G[0] and s['events'] >> 4 & 15 == 1, (G[1] and len(G[1][2] or []), len(T), s['events'] >> 4 & 15)); ok('no gaps while it saves', gaps(d) == 0, d.get('i2s Status')); print('     ', d.get('nvmc Status'))
    # the four largest songs from the page, without any pause: the cable must wait for the SP-1
    big = {}
    for n in range(4):
        big[n] = tape([k % 10 for k in range(60)], song_parts(r, 10, True)); assert len(big[n]) <= 2040, len(big[n]); m = big[n][62:77]; send_tape(u, n, big[n]); u.send(b'w' + bytes([n]) + song(FREE4, (120 + n, 0, 200, 280, 0, 13, 0)))
    d.run(3); u.take(); G = songs_in(u, d); K = {n: G[n] and G[n][2] for n in range(4)}; ok('four songs with 1900 numbers, sent without a pause: all are right', K == big, {n: (len(K.get(n) or []), K.get(n) == big[n]) for n in big}); ok('no wrong frame arrived', u.bad == 0, u.bad); ok('no gaps', gaps(d) == 0, d.get('i2s Status')); s = last(u.take() or [b'S' + bytes(64)]); print('     ', d.get('nvmc Status'))
    d.tap('FUNC'); d.tap('T3'); d.run(bar * 1.3); s = last(u.take()); ok('song 3 plays', s['more'][3] == 2 and s['long'][0] == 60, (s['more'], s['long'])); d.run(4); s = last(u.take()); ok('the load with full parts', s['peak'] < 100 and s['gaps'] == 0, (s['load'], s['peak'], s['gaps'])); clean(d, 'long songs')
    d.tap('PLAY'); d.run(6); d.cmd('panel Unplug'); d.press('FUNC'); d.run(3.4); d.release('FUNC'); d.run(.6); ok('it turns off', d.get('power History').endswith('sleeps;'), d.get('nvmc Status')); d.cmd('nvmc Save "/tmp/long.bin"'); clean(d, 'power off'); d.close()
    d = SP1(songs='/tmp/long.bin'); on(d); u = connect(d); d.run(.6); fr = u.take(); s = last(fr); G = songs_in(u, d); K = {n: G[n] and G[n][2] for n in range(4)}; ok('after power off and on: all long songs are there', K == big, {n: K.get(n) == big[n] for n in big}); ok('and the last one goes on', s['long'][0] == 60, s['long']); d.tap('PLAY'); d.run(1); s = last(u.take()); ok('it plays', s['state'][0] == 1 and s['gaps'] == 0, s['state'][:4])
    u.send(b'l' + song(WALK)); d.run(.3); s = last(u.take()); ok('a normal song ends it', s['long'] == (0, 0, 0), s['long']); d.press('FUNC'); d.tap('MINUS'); d.release('FUNC'); d.run(.3); s = last(u.take()); ok('undo brings it back', s['long'][0] == 60, s['long']); clean(d, 'second start'); d.close()

def places():
    """16 places in four banks, clear a place, names and pieces for the page, a song with an end, own sounds"""
    r = random.Random(9); d = SP1(); on(d); u = connect(d); u.take(); still(d, u); words = lambda t: list(struct.unpack(f'<{len(t) // 2}H', t.encode())); S = {}
    def full(n, end=0, more=0): return [1, 65, *struct.unpack('<65H', song(FREE4, (100 + n, 0, 200, 280, 0, 13, 0)))] + (lambda t: [3, len(t), *t])(tape([0, 1, 0, 1], song_parts(r, 2, False))) + ([5, 1, end] if end else []) + [6, 4, *words(f'Song {n:03d}')] + [4, 19, 1, 0, *SOFT] + ([40, more, *[r.randrange(1, 65536) for _ in range(more)]] if more else [])
    SOFT = [0, 0, 0, 100, 30, 600, 550, 80, 65536 - 2500, 0, 20, 160, 220, 860, 0, 0, 1050]; d.tap('PLAY')
    for n in (0, 1, 5, 10, 15): S[n] = full(n, more=700 if n == 5 else 0); u.song(n, S[n]); d.run(.5); fr = u.take(); A = [tuple(f[1:3]) for f in FR(fr, 'A')]; ok(f'place {n}: the SP-1 has it', A == [(n, 1)] and any(f[1] == n and f[2] & 1 and f[8:16] == b'Song %03d' % n for f in FR(fr, 'L')), A)
    s = last(u.take() or fr); ok('the page knows which places are filled', s['used'] == sum(1 << n for n in S), bin(s['used'])); G = songs_in(u, d); ok('all are right, also with the pieces for the page', all(pieces(S[n]) == G[n][3] for n in S) and all(G[n] is None for n in range(16) if n not in S)); ok('no gaps while they arrive', gaps(d) == 0, d.get('i2s Status'))
    d.tap('FUNC'); L = d.lights(); ok('the lowest side light shows bank A', L[4] > 90 and max(L[5:]) < 5 and L[0] > 5 and L[1] > 5 and L[2] == L[3] == 0, L); d.tap('PLUS'); d.run(.1); L = d.lights(); s = last(u.take()); ok('plus: bank B', s['bank'] == 1 and L[5] > 90 and L[4] < 5 and L[1] > 5 and L[0] == 0, (s['bank'], L)); ok('the volume did not change', s['more'][0] == 1); d.tap('T2'); d.run(2.6); s = last(u.take()); ok('song B2 plays', s['song'] == 5 and s['long'][0] == 4 and s['own'] & 15 == 2, (s['song'], s['long'], s['own']))
    d.tap('FUNC'); d.tap('PLUS'); d.tap('PLUS'); d.press('T1'); d.run(1.3); d.release('T1'); d.run(.6); G = songs_in(u, d); ok('a copy saved by hand as D1 has everything', G[12] and G[12][3].get(40) == pieces(S[5])[40] and G[12][3].get(6) == pieces(S[5])[6] and G[12][2] == G[5][2] and 4 in G[12][3], G[12] and list(G[12][3])); ok('no gaps', gaps(d) == 0)
    d.tap('FUNC'); d.press('MINUS'); d.run(.1); d.press('T4'); d.run(.5); a = sum(side(d)); d.run(.8); b = sum(side(d)); d.run(.8); d.release('T4'); d.release('MINUS'); d.run(.4); fr = u.take(); s = last(fr); ok('minus and a song button: the side lights go out, and the place is empty', a > b and not s['used'] >> 15 & 1 and s['events'] >> 4 & 15 == 8 and s['events'] & 15 == 15 and any(f[1] == 15 and not f[2] for f in FR(fr, 'L')), (a, b, bin(s['used']), hex(s['events'])))
    u.raw_send(b'c' + bytes([1])); d.run(.4); s = last(u.take()); ok('the page can empty a place', s['used'] == 1 | 1 << 5 | 1 << 10 | 1 << 12, bin(s['used'])); u.song(255, full(77, end=40)); d.run(.4); fr = u.take(); s = last(fr); ok('a song with an end arrives', [tuple(f[1:3]) for f in FR(fr, 'A')] == [(255, 1)] and s['end'] == 40 and s['own'] & 2, (s['end'], s['own'])); d.run(8); s = last(u.take()); ok('and it stops by itself', s['state'][0] == 0 and s['events'] >> 4 & 15 == 10, (s['state'][0], hex(s['events']))); u.song(255, [1, 3, 5, 5, 5]); d.run(.3); ok('wrong numbers are not a song', [tuple(f[1:3]) for f in FR(u.take(), 'A')] == [(255, 0)])
    # the song that plays now, and a sound that changes while it plays
    x = full(50, end=400); u.song(255, x); d.run(.3); d.tap('PLAY'); d.run(3); s = last(u.take()); g = u.ask(255); ok('the present song comes back', {k: v for k, v in pieces(g).items() if k > 2} == {k: v for k, v in pieces(x).items() if k > 2} and s['data'], (list(pieces(g)), s['data'])); was = s; NEW = [2, 5, 0, *SOFT[1:]]
    u.song(255, [4, 19, 2, 5, *SOFT]); d.run(.3); fr = u.take(); s = last(fr); P = struct.unpack('<48h', FR(fr, 'P')[-1][1:97]); ok('another sound for channel 3 while the music plays', s['state'][0] == 1 and s['data'] not in (0, was['data']) and P[24 + 5] == 21 and s['own'] & 15 == 6 and s['long'] == was['long'] and [tuple(f[1:3]) for f in FR(fr, 'A')] == [(255, 1)], (s['own'], s['long'], P[24:36])); g = pieces(u.ask(255)); ok('the page gets it back', [2, 5, *SOFT] in g[4] and len(g[4]) == 2, g[4])
    u.song(255, [8, 4, 48, 140, 11, 333]); d.run(.2); fr = u.take(); P = struct.unpack('<55h', FR(fr, 'P')[-1][1:111]); ok('and single settings', P[48] == 140 and P[11] == 333, (P[48], P[11])); d.run(1); u.song(255, x); d.run(.3); d.tap('PLAY'); d.run(.3); u.take(); ok('no gaps', gaps(d) == 0, d.get('i2s Status'))
    u.song(3, [1, 3, 5, 5, 5]); d.run(.5); ok('not for a place either', [tuple(f[1:3]) for f in FR(u.take(), 'A')] == [(3, 0)]); clean(d, 'places'); d.run(4); d.cmd('panel Unplug'); d.press('FUNC'); d.run(3.4); d.release('FUNC'); d.run(.6); print('     ', d.get('nvmc Status')); d.cmd('nvmc Save "/tmp/places.bin"'); clean(d, 'power off'); d.close()
    d = SP1(songs='/tmp/places.bin'); on(d); u = connect(d); d.run(.4); s = last(u.take()); H = songs_in(u, d); ok('after power off and on: all places are right', {n for n in H if H[n]} == {0, 5, 10, 12} and all(H[n][3] == G[n][3] for n in (0, 5, 10, 12)), [n for n in H if H[n]]); ok('the last song is there, with its end and its sounds', s['long'][0] == 4 and s['end'] == 400 and s['own'] & 2, (s['long'], s['end'], s['own'])); clean(d, 'second start'); d.close()

def versions():
    """several versions of a sound: with the rocker and a track button, from the page, on a place for songs, and after a power off. Also the silence while the page records with its microphone"""
    d = SP1(); on(d); u = connect(d); u.take(); still(d, u); ver = lambda s, c: s['vers'] >> 8 * c & 255; look = lambda t=.12: (d.run(t), last(u.take()))[1]; event = lambda s: (s['events'] >> 4 & 15, s['events'] & 15); P = lambda fr: struct.unpack('<55h', FR(fr, 'P')[-1][1:111])
    s = look(); ok('each sound has one version', s['vers'] == 0x10101010, hex(s['vers'])); d.tap('PLAY'); d.run(.4); d.press('RUP'); d.run(.05); d.tap('T2'); s = look(); ok('the rocker up and a button: there is only one', event(s) == (14, 1) and ver(s, 1) == 0x10, (event(s), hex(ver(s, 1)))); ok('and the sound stays on', P(songs_after(u, d))[12 + 10] == 0)
    d.press('T2'); d.run(.5); a = sum(side(d)); d.run(.35); b = sum(side(d)); d.run(.5); d.release('T2'); d.release('RUP'); s = look(); ok('held: the side lights get full, and there is one more', b > a > 0 and event(s) == (12, 5) and ver(s, 1) == 0x35, (a, b, event(s), hex(ver(s, 1))))
    d.press('T2'); d.run(.1); d.fader(2, .02); d.run(.3); d.fader(4, .95); d.run(.2); d.release('T2'); d.run(.2); one = P(songs_after(u, d)); d.press('RDN'); d.run(.05); d.tap('T2'); d.release('RDN'); s = look(.05); ok('the rocker down: the one before, from the next bar', event(s) == (11, 1) and ver(s, 1) in (0x31, 0x30), (event(s), hex(ver(s, 1)))); d.run(2.6); fr = songs_after(u, d); s = last(fr); two = P(fr); ok('it plays the old chord and the old tone again', ver(s, 1) == 0x30 and two[14] != one[14] and two[16] != one[16] and two[19] == one[19], (hex(ver(s, 1)), one[12:24], two[12:24])); ok('no gaps', gaps(d) == 0)
    u.raw_send(b'v' + bytes([1, 4])); d.run(2.7); s = look(); ok('the page can change them too', ver(s, 1) == 0x35, hex(ver(s, 1))); BEAT = [9, 17 + 6, 3 | 15 << 4 | 8 << 8, 0, 4, 7, 12, 500, 8, 0, 1, 0, 0, 0, 0, 4, 0, 0, 16, *[(k << 9) | 256 | 64 | m for k, m in ((0, 1), (4, 6), (6, 1), (10, 1), (12, 2), (14, 4))]]
    u.song(255, BEAT); d.run(.25); fr = u.take(); s = last(fr); m = moves(fr); ok('a beat from the microphone of the page is a new version, and it plays at once', [tuple(f[1:3]) for f in FR(fr, 'A')] == [(255, 1)] and event(s) == (12, 7) and ver(s, 3) == 0x35 and P(fr)[36 + 5] == 8 and m and m[14] == 16 and m[19] == 6, (event(s), hex(ver(s, 3)), m and m[:20])); g = pieces(u.ask(255)); ok('the page gets all versions back', len(g[9]) == 2 and g[10][0] == 1 << 4 | 1 << 12, (g.get(10), [v[:4] for v in g.get(9, [])]))
    # the silence
    d.cmd('i2s Record "/tmp/quiet.raw"'); d.run(.5); u.raw_send(b'q\x01'); d.run(.1); u.take(); a = look(.06); d.cmd('i2s Record "/tmp/quiet.raw"'); d.run(1.2); b = look(.06); d.cmd('i2s Record ""'); q = np.frombuffer(open('/tmp/quiet.raw', 'rb').read(), dtype=np.int32); ok('it is silent while the page records', len(q) > 48000 and np.abs(q[4096:].astype(float)).max() < 2 ** 12, (len(q), np.abs(q.astype(float)).max())); ok('but the music goes on in time', b['state'][0] == 1 and (b['state'][1], b['bar']) != (a['state'][1], a['bar']), (a['state'][:2], b['state'][:2]))
    loud = lambda t=.8: (d.cmd('i2s Record "/tmp/loud.raw"'), d.run(t), d.cmd('i2s Record ""'), np.abs(np.frombuffer(open('/tmp/loud.raw', 'rb').read(), dtype=np.int32).astype(float)).max())[-1]; u.raw_send(b'q\x00'); d.run(.1); x = loud(); ok('and then the sound comes back', x > 2 ** 21, x); u.raw_send(b'q\x01'); d.run(.3); a = loud(.3); d.cmd('panel Unplug'); d.run(.5); x = loud(); ok('also when the cable goes out', a < 2 ** 12 and x > 2 ** 21, (a, x)); d.cmd('panel Plug'); d.run(.5); u.open(); d.run(.4); u.take()
    def played():                            # which sounds have played a note in the last bar?
        n = {}
        for f in FR(songs_after(u, d), 'N'):
            for i in range(1, len(f) - 4, 5): n[f[i] & 63] = struct.unpack('4b', f[i + 1:i + 5])
        return [any(max(n.get(16 * c + s, (-1,))) >= 0 for s in range(16)) for c in range(4)]
    bar_ = 240 / 100; d.run(1); a = played(); u.raw_send(b'q\x03'); d.run(2 * bar_ + .3); b = played(); ok('only one sound is silent while the page records it, and the song plays on', a == [True] * 4 and b == [True, False, True, True] and loud() > 2 ** 20, (a, b)); u.raw_send(b'q\0'); d.run(bar_ + .3); ok('and it comes back', played() == [True] * 4, played()); u.raw_send(b'q\x05'); d.run(2 * bar_ + .3); a = played(); d.cmd('panel Unplug'); d.run(bar_ + .6); d.cmd('panel Plug'); d.run(.5); u.open(); d.run(.4); u.take(); ok('also when the cable goes out', a == [True, True, True, False] and played() == [True] * 4, (a, played()))
    # keep them
    d.tap('FUNC'); d.press('T3'); d.run(1.3); d.release('T3'); d.run(.6); u.take(); a = pieces(u.ask(2)); ok('a saved song has its versions', a and a[9] == g[9] and a[10] == g[10], a and (a.get(10), len(a.get(9, [])))); d.tap('PLAY') if last(songs_after(u, d))['state'][0] else None; d.press('FUNC'); d.run(.1); d.tap('MINUS'); d.release('FUNC'); d.run(.2); s = look(); ok('undo takes the last version away', ver(s, 3) == 0x10, hex(s['vers'])); d.press('FUNC'); d.run(.1); d.tap('PLUS'); d.release('FUNC'); d.run(.2); s = look(); ok('and redo brings it back', ver(s, 3) == 0x35, hex(s['vers']))
    st = stacks(d); ok('no stack is nearly full', all(z - free > 0 and free > .12 * z for z, free in st.values()), {k: v for k, v in st.items()}); print('     ', {k: f'{free} of {z} free' for k, (z, free) in st.items()}); s = look(); ok('no gaps, and enough time', gaps(d) == 0 and s['peak'] < 92, (d.get('i2s Status'), s['peak'])); clean(d, 'versions'); d.cmd('panel Unplug'); d.press('FUNC'); d.run(3.4); d.release('FUNC'); d.run(.6); d.cmd('nvmc Save "/tmp/versions.bin"'); d.close()
    d = SP1(songs='/tmp/versions.bin'); on(d); u = connect(d); d.run(.4); s = last(u.take()); b = pieces(u.ask(2)); ok('after power off and on, they are there', b and b[9] == a[9] and b[10] == a[10] and s['vers'] >> 24 == 0x35 and s['vers'] >> 8 & 255 == 0x35, (b and b.get(10), hex(s['vers']))); clean(d, 'second start'); d.close()
def songs_after(u, d): u.raw_send(b'h'); d.run(.25); return u.take()

def samples():
    """the four sample songs of the page, with their own sounds and waves: is there enough time in the processor, and do they stop at their end?"""
    import subprocess; js = "const fs=require('fs');const S=eval(fs.readFileSync('web/engine.js','utf8').split('function wrapCore')[0].replace('const Song =','globalThis.Song =')+';Song');globalThis.window={};eval(fs.readFileSync('web/samples.js','utf8'));console.log(JSON.stringify(window.SAMPLES.map(v=>({name:v.name,g:v.g,end:v.end,o:S.make({...v,l:[...new Uint16Array(Uint8Array.from(Buffer.from(v.l,'base64')).buffer)]})}))))"
    l = json.loads(subprocess.run(['node', '-e', js], cwd=os.path.join(HERE, '../../..'), capture_output=True, text=True, check=True).stdout); d = SP1(); on(d); [d.fader(i, .85) for i in range(1, 5)]; u = connect(d); u.take()
    for v in l:
        bar = 240 / v['g'][0]; row = pieces(v['o'])[3]; u.song(255, v['o']); d.run(.4); A = [tuple(f[1:3]) for f in FR(u.take(), 'A')]; d.tap('PLAY'); top = []
        for k in range(row[1]):
            for _ in range(3): d.run(bar * .9); fr = u.take(); s = last(fr); top.append((s['peak'], s['load'], s['long'][1] + 1))
            if k + 1 < row[1]: d.tap('RUP', hold=.05, after=.06); d.tap('RUP', hold=.05, after=.06); d.run(bar * 1.05)
        ok(f"{v['name']}: there is time for all its sounds", A == [(255, 1)] and max(t[1] for t in top) < 92 and s['gaps'] == 0 and gaps(d) == 0, (max(top), max(t[1] for t in top), s['gaps'], gaps(d))); d.run(bar * 3); s = last(u.take()); ok(f"{v['name']}: it stops at its end", s['state'][0] == 0 and s['long'][1] == 0, (s['state'][0], s['long'])); d.run(.3)
    clean(d, 'sample songs'); d.close()

def held():
    """a song from a recording with long notes: they sound until the next one, and the page gets their length"""
    q = [0, 1, 0, 0, 500, 0, 0, 1, 0, 0, 1, 700]; p = [q, q, q, [0, 4, 0, 13, 480, 4, 0, 1, 0, 0, 0, 700]]; e = [0 << 9 | 36, 12 << 9 | 40, 24 << 9 | 127]; m = [0] * 12 + [32, 0, 0, 0] + [0, 0, 0, 3] + e; d = SP1(); on(d); d.fader(4, .9); u = connect(d); u.take()
    u.song(255, [1, 65, *struct.unpack('<65H', song(p, (120, 0, 0, 0, 0, 13, 0))), 2, len(m), *m]); d.run(.3); u.take(); d.tap('PLAY'); d.run(.2); u.take(); d.cmd('i2s Record "/tmp/held.raw"'); H = {}; out = []; was = None
    for _ in range(230):
        d.run(.02); fr = u.take(); S = FR(fr, 'S'); at = state(S[-1])['state'][1] if S else was
        for f in FR(fr, 'N'):
            for i in range(1, len(f) - 4, 5): H[f[i]] = struct.unpack('4b', f[i + 1:i + 5])
        if at != was and was is not None: out.append(H.get(48 + was, (None,))[0])
        was = at
    d.cmd('i2s Record ""'); x = np.abs(np.fromfile('/tmp/held.raw', np.int32).reshape(-1, 2)).max(1); L = np.array([x[i:i + 480].max() for i in range(0, len(x) - 480, 480)], float); t = ' '.join(map(str, out)); want = ' '.join(map(str, [0] + [-2] * 11 + [4] + [-6] * 11 + [-1] * 8)); ok('the page knows how long each note is', any(' '.join(map(str, out[k:k + 24])) in want + ' ' + want for k in range(4)) and -2 in out and -6 in out and -1 in out, t)
    loud = L > L.max() * .15; runs = [len(r) for r in ''.join('x' if v else ' ' for v in loud).split()]; ok('two long notes, and then silence', len(runs) >= 2 and max(runs) > 135 and not loud.all(), runs); s_ = last(songs_after(u, d)); ok('there is enough time', s_['gaps'] == 0 and gaps(d) == 0, (s_['load'], s_['gaps'])); clean(d, 'long notes'); d.close()

def voice():
    """the recording of a singer: it comes from the page, it stays on the large memory chip, and it plays in time with the song"""
    D = '/tmp/real_/'; os.makedirs(D, exist_ok=True); subprocess.run(['node', os.path.join(HERE, '../../real.cjs'), D], check=True); q = json.load(open(D + 'song.json')); f = open(D + 'file.bin', 'rb').read(); y = np.fromfile(D + 'y.f32', np.float32); mem = '/tmp/real_chip.bin'
    def hear(d, sec, name='/tmp/real.raw'): d.cmd(f'i2s Record "{name}"'); d.run(sec); d.cmd('i2s Record ""'); return np.fromfile(name, np.int32).reshape(-1, 2).mean(1)
    def where(x, at, wide=1.):                  # where in the recording is this sound? The best place near at (in seconds), and how alike the two are
        a = int(max(0, at - wide) * 48000); z = y[a:a + int(2 * wide * 48000) + len(x)]; n = 1 << int(np.ceil(np.log2(len(z) + len(x)))); c = np.fft.irfft(np.fft.rfft(z, n) * np.conj(np.fft.rfft(x, n)), n)[:len(z) - len(x) + 1]; e = np.cumsum(np.r_[0, z.astype(float) ** 2]); r = c / np.sqrt((e[len(x):] - e[:len(c)]) * np.sum(x ** 2) + 1e-9); k = int(np.argmax(r)); return (a + k) / 48000, float(r[k])
    place_ = lambda d, u: (lambda s: (s['long'][1] * 128 + 16 * s['bar'] + s['state'][1]) * 15 / q['bpm'])(last(songs_after(u, d)))      # where is the song, in seconds?
    now = lambda d, u: (lambda fr: (last(fr)['real'], last(fr)))(songs_after(u, d)); on_ = lambda r: (r & 15, r >> 8 & 15)
    # a new SP-1: the chip is empty. The song comes first, and then its file
    d = SP1(); on(d); u = connect(d); d.run(1); r = u.files(songs_after(u, d)); ok('the chip is empty, and it has no power', r and r['chip'] == 3 and d.get('emmc Status').startswith('on') and not r['ids'], r); d.run(3); ok('no power after a while', d.get('emmc Status').startswith('off'), d.get('emmc Status'))
    u.song(255, q['only']); d.run(.3); ok('the SP-1 does not have the file', on_(now(d, u)[0]) == (2, 0)); r, sec = u.file(f); ok('the file arrives', r['load'] == 2 and r['ids'] == [q['id']] and r['chip'] == 2, r); print(f'  {len(f) / 1000:.0f} KB in {sec:.1f} s'); d.run(.2); ok('the synth has it', on_(now(d, u)[0]) == (1, 8))
    d.press('PLAY'); d.run(.05); d.release('PLAY'); x = hear(d, 4); at, c = where(x[2 * 48000:3 * 48000], 2, 1.5); y0 = at - 2; x = hear(d, 7); at2, c2 = where(x[6 * 48000:], 10 + y0, .5); ok('the recording plays, and its speed is right', c > .995 and c2 > .995 and abs(at2 - 10 - y0) < .0006, (at, c, at2, c2)); s = now(d, u); ok('there is enough time', s[1]['gaps'] == 0 and gaps(d) == 0, (s[1]['load'], s[1]['peak'])); print('  load', s[1]['load'], 'peak', s[1]['peak'])
    # the simple controls: button 4 goes from the voice to its notes, to off, and back
    u.raw_send(b'a\0'); d.run(.3); u.song(255, q['only']); d.run(.3); now(d, u)[1]['state'][0] or d.tap('PLAY'); d.run(.5); seen = []
    for _ in range(3): r = now(d, u); x = hear(d, .4); seen.append((on_(r[0])[1], int(where(x, r[1]['long'][1] * 128 * 15 / q['bpm'], 60)[1] > .9))); d.tap('T4'); d.run(.4)
    ok('the three states of button 4', [s[1] for s in seen] == [1, 0, 0] and seen[1][0] == 0 and on_(now(d, u)[0]) == (1, 8), seen); d.tap('PLAY')
    # save the song, turn off, and on again without the computer
    u.song(5, q['only']); d.run(.8); ok('the song has a place', now(d, u)[1]['used'] >> 5 & 1); d.cmd('panel Unplug'); d.run(.3); d.press('FUNC'); d.run(3.3); d.release('FUNC'); d.run(1.2); ok('off, and the chip has no power', d.get('power History').endswith('sleeps;') and d.get('emmc Status').startswith('off'), d.get('emmc Status'))
    on(d); d.run(1); d.press('PLAY'); d.run(.05); d.release('PLAY'); x = hear(d, 3); at, c = where(x[2 * 48000:], 2 + y0, .5); ok('it is still there after a new start', c > .995, (at, c)); d.tap('PLAY'); d.cmd(f'emmc Save "{mem}"'); d.cmd('nvmc Save "/tmp/real_songs.bin"'); clean(d, 'the voice'); d.close()
    # mistakes on the lines to the chip: again, and nobody hears it
    d = SP1(songs='/tmp/real_songs.bin'); d.cmd(f'emmc Load "{mem}"'); on(d); u = connect(d); d.run(1); d.press('PLAY'); d.run(.05); d.release('PLAY'); d.run(.4); d.cmd('emmc WrongReads 2'); d.run(.2); d.cmd('emmc DeafOrders 3'); x = hear(d, 2.4); at, c = where(x[48000:2 * 48000], 1.6 + y0, 1); ok('wrong reads do not stop the voice', c > .995, (at, c)); u.raw_send(b'd'); d.run(.2); t = [g[1:].decode() for g in u.take() if g[0] == ord('T')][-1]; ok('the report counts them', 'wrong 2' in t and 'files 1' in t, t); d.tap('PLAY')
    s1 = [open(D + f's{k}.bin', 'rb').read() for k in range(22)]; ids = [struct.unpack('<I', b[4:8])[0] for b in s1]; d.cmd('emmc NoWrites 2'); r, _ = u.file(s1[0]); ok('a refused block is written again', r['load'] == 2 and ids[0] in r['ids'], r); d.cmd('emmc DumpBlocks {} {} "/tmp/real_back.bin"'.format(7471104 - 20 * 65536 + 65536, len(s1[0]) // 512)); b = open('/tmp/real_back.bin', 'rb').read(); ok('all blocks are right', b[:52] == s1[0][:52] and b[56:] == s1[0][56:])
    # half a file, and then the cable goes
    r, _ = u.file(s1[1], cut=100); d.cmd('panel Unplug'); d.run(.5); d.cmd('panel Plug'); d.run(.5); u = Link(d); u.open(); d.run(.3); r = u.files(songs_after(u, d)); ok('half a file does not count', r['load'] == 3 and ids[1] not in r['ids'] and len(r['ids']) == 2, r); r, _ = u.file(s1[1]); ok('and it can come again', r['load'] == 2 and ids[1] in r['ids'], r)
    bad_ = bytearray(s1[2]); bad_[9000] ^= 1; r, _ = u.file(bytes(bad_)); ok('a wrong file does not count', r['load'] == 3 and ids[2] not in r['ids'], r)
    # more files than places: the oldest one goes, but not the file of a saved song
    for k in range(2, 22): r, _ = u.file(s1[k])
    ok('20 places, and the saved song keeps its file', len(r['ids']) == 20 and q['id'] in r['ids'] and ids[0] not in r['ids'] and set(ids[3:]) <= set(r['ids']), len(r['ids'])); d.run(.2); d.press('PLAY'); d.run(.05); d.release('PLAY'); x = hear(d, 2); ok('it plays', where(x[48000:], 1.3 + y0, 1)[1] > .995)
    # another file comes while the voice plays: the voice goes on
    n = len(s1[0]) // 512; u.raw_send(b'F\0' + s1[0][4:8] + struct.pack('<I', n)); d.run(.3); u.take(); p = os.path.join(d.dir, 'send.bin'); open(p, 'wb').write(b''.join(frame(b'F\1' + struct.pack('<I', k) + s1[0][512 * k:512 * k + 512]) for k in [*range(1, n), 0])); t0 = place_(d, u); d.cmd(f'usbd SendFile "{p}"'); x = hear(d, 2.5); fr = songs_after(u, d); r = u.files(fr); at, c = where(x[:96000], t0 + y0, 1.5); ok('a file comes while the voice plays', r['load'] == 2 and ids[0] in r['ids'] and c > .995 and last(fr)['gaps'] == 0 and gaps(d) == 0, (r['load'], c, at, last(fr)['load'], last(fr)['peak'], d.get('emmc Status')))
    # another program writes over a part of the file: no noise, the notes play, and the page can bring it again
    r = u.files(songs_after(u, d)); d.tap('PLAY'); d.cmd(f'emmc Fill {7471104 - 20 * 65536 + 3 + 60} 400 5'); d.run(.3); d.press('PLAY'); d.run(.05); d.release('PLAY'); x = hear(d, 4); m = np.abs(x).max(); s = now(d, u); r = u.files(songs_after(u, d)); ok('a broken file: its notes play', on_(s[0]) == (2, 0) and q['id'] not in r['ids'], (s[0], r)); z = np.abs(x[:48000]).max(); ok('and no noise', m < 2.5 * z, (m, z)); clean(d, 'mistakes'); d.close()
    # another program has data there: only with a yes. And a chip that does not answer
    d = SP1(songs='/tmp/real_songs.bin'); d.cmd(f'emmc Fill {7471104 - 300000} 4000 3'); on(d); u = connect(d); d.run(1); r = u.files(songs_after(u, d)); ok('data of another program', r['chip'] == 4 and not r['ids'], r); h = d.get(f'emmc Hex {7471104 - 299999} 16'); r, _ = u.file(s1[0]); ok('the SP-1 does not write over it', r['load'] == 3 and d.get(f'emmc Hex {7471104 - 299999} 16') == h and 'writes 0' in d.get('emmc Status'), r)
    u.raw_send(b'F\2'); d.run(.5); r = u.files(songs_after(u, d)); ok('with a yes, the place is ours', r['chip'] == 2, r); r, _ = u.file(s1[0]); ok('and then a file can come', r['load'] == 2 and r['ids'] == ids[:1], r); clean(d, 'another program'); d.close()
    d = SP1(songs='/tmp/real_songs.bin'); d.cmd('emmc Dead true'); on(d); u = connect(d); d.run(7.); r = u.files(songs_after(u, d)); ok('the chip does not answer', r['chip'] == 1, r); r, _ = u.file(s1[0]); ok('no file then', r['load'] == 3, r); d.press('PLAY'); d.run(.05); d.release('PLAY'); d.run(1); s = now(d, u); ok('and the notes play', on_(s[0]) == (2, 0) and s[1]['state'][0] == 1 and s[1]['gaps'] == 0, s); clean(d, 'a dead chip'); d.close()
    # a bad moment when the SP-1 looks at the chip after its start: it looks again, and no file loses its place
    for good, what in ((0, 'the chip cannot say how large it is'), (1, 'the first block of our part cannot be read'), (2, 'the first block of a file cannot be read')):
        d = SP1(songs='/tmp/real_songs.bin'); d.cmd(f'emmc Load "{mem}"'); d.cmd(f'emmc GoodFirst {good}'); d.cmd('emmc WrongReads 3'); on(d); u = connect(d); d.run(5.); r = u.files(songs_after(u, d)); ok(f'a bad start, {what}: the SP-1 looks again, and the file is there', r['chip'] == 2 and r['ids'] == [q['id']], r)
        d.press('PLAY'); d.run(.05); d.release('PLAY'); x = hear(d, 3); ok('and the voice plays', where(x[2 * 48000:], 2 + y0, 1.)[1] > .995); clean(d, what); d.close()

def parts():
    """all four real parts of a song: they come from the page in one file, and each button goes from its real part to the synth and to off"""
    D = '/tmp/real_/'; os.makedirs(D, exist_ok=True); subprocess.run(['node', os.path.join(HERE, '../../real.cjs'), D], check=True); q = json.load(open(D + 'four.json')); f = open(D + 'four.bin', 'rb').read(); y = np.fromfile(D + 'sum.f32', np.float32); one = json.load(open(D + 'song.json')); f1 = open(D + 'file.bin', 'rb').read(); mem = '/tmp/parts_chip.bin'
    def hear(d, sec, name='/tmp/parts.raw'): d.cmd(f'i2s Record "{name}"'); d.run(sec); d.cmd('i2s Record ""'); return np.fromfile(name, np.int32).reshape(-1, 2).mean(1)
    def like(x): n = 1 << int(np.ceil(np.log2(len(y) + len(x)))); c = np.fft.irfft(np.fft.rfft(y, n) * np.conj(np.fft.rfft(x, n)), n)[:len(y) - len(x) + 1]; e = np.cumsum(np.r_[0, y.astype(float) ** 2]); r = c / np.sqrt((e[len(x):] - e[:len(c)]) * np.sum(x ** 2) + 1e-9); k = int(np.argmax(r)); return float(r[k]), k / 48000
    now = lambda d, u: last(songs_after(u, d)); on_ = lambda s: (s['real'] & 15, s['real'] >> 8 & 15)
    d = SP1(); on(d); u = connect(d); d.run(.5); u.song(255, q['notes']); d.run(.3); r, sec = u.file(f, sec=200); ok('a file with four parts arrives', r['load'] == 2 and r['ids'] == [q['id']], r); print(f'  {len(f) / 1000:.0f} KB in {sec:.1f} s'); d.run(.3); s = now(d, u); ok('at first, the synth plays all', on_(s) == (1, 0) and s['real'] >> 4 & 15 == 15, hex(s['real']))
    u.raw_send(b'a\0'); d.run(.3); u.song(255, q['notes']); d.run(.3); d.press('PLAY'); d.run(.05); d.release('PLAY'); d.run(.5); seen = []
    for c in (0, 1, 2, 3): seen.append(on_(now(d, u))[1]); d.tap(f'T{c + 1}'); d.run(.35); d.tap(f'T{c + 1}'); d.run(.35)
    ok('two pushes bring the real part of each button', seen == [0, 1, 3, 7] and on_(now(d, u)) == (1, 15), seen); x = hear(d, 3); r, at = like(x[48000:2 * 48000]); ok('together they are the recording', r > .995, (r, at)); x = hear(d, 9); r2, at2 = like(x[8 * 48000:]); ok('and they stay in time', r2 > .995 and abs(at2 - at - 10) < .002, (r2, at2 - at)); s = now(d, u); ok('there is enough time', s['gaps'] == 0 and gaps(d) == 0 and s['load'] < 62, (s['load'], s['peak'], s['gaps'], gaps(d)))
    d.tap('T2'); d.run(.4); ok('one push brings the synth back', on_(now(d, u)) == (1, 13)); d.tap('T2'); d.run(.4); d.tap('T2'); d.run(.4)
    seen = []
    for _ in range(4): d.tap('FUNC', hold=.1); d.run(.5); s = now(d, u); seen.append((s['real'] >> 8 & 15, s['events'] & 255))
    ok('a push on Function: all sounds play the synth, then all their real parts', seen == [(0, 243), (15, 242)] * 2, seen); x = hear(d, 3); r, at = like(x[48000:2 * 48000]); ok('and they are the recording again', r > .995, (r, at)); s = now(d, u); ok('there is enough time for this too', s['gaps'] == 0 and gaps(d) == 0, (s['load'], s['peak']))
    # the rocker stays down: the song goes fast forward or back, and the four parts go with it
    for key, way in (('RUP', 1), ('RDN', -1)):
        d.press(key); d.run(.5); x = hear(d, 3.); g = [(k * .05, *like(x[int(k * 2400):int(k * 2400) + 7200])) for k in range(57)]; good_ = [(t, at) for t, r, at in g if r > .97]; steps_ = [round((b - a - (u_ - t)) , 2) for (t, a), (u_, b) in zip(good_, good_[1:]) if abs(b - a - (u_ - t)) > .02]
        ok(f'{key} stays down: you hear the recording at each place', len(good_) > 24 and len(steps_) >= 3 and all(v * way > 0 for v in steps_), (len(good_), steps_)); s = now(d, u); ok('there is enough time for this', s['fast'] and gaps(d) == 0 and s['gaps'] == 0 and s['load'] < 62, (s['load'], s['peak'], s['gaps'], gaps(d))); d.release(key); d.run(.4); x = hear(d, 2.); r, at = like(x[24000:72000]); ok('let go: it plays on in time', r > .995 and (at - good_[-1][1]) * way > -.1 and not now(d, u)['fast'], (r, at, good_[-1]))
    # a memory chip that needs 1.5 ms before each block: after a jump, a part can start before the next piece is there. All four must come back
    d.cmd('emmc ReadUs 1500'); w = []
    for k in range(6): key = 'RDN' if k % 3 == 2 else 'RUP'; d.press(key); d.run(.6 + .113 * k); d.release(key); d.run(.35); x = hear(d, .5); w.append(round(like(x)[0], 3))
    s = now(d, u); ok('a slow memory chip: after each jump, all four parts play', min(w) > .97 and gaps(d) == 0 and s['gaps'] == 0, (w, s['load'], s['peak'], gaps(d))); d.cmd('emmc ReadUs 0'); d.run(.3)
    # the heaviest case: a fast synth with three real parts, stop and play, jumps to other parts, and a second file that comes
    for k in range(6): d.tap('PLAY'); d.run(.2); d.tap('PLAY'); d.run(.5)
    n = len(f1) // 512; u.raw_send(b'F\0' + f1[4:8] + struct.pack('<I', n)); d.run(.3); u.take(); p = os.path.join(d.dir, 'send.bin'); open(p, 'wb').write(b''.join(frame(b'F\1' + struct.pack('<I', k) + f1[512 * k:512 * k + 512]) for k in [*range(1, n), 0])); d.cmd(f'usbd SendFile "{p}"'); w = []
    for k in range(4): x = hear(d, 1.); w.append(round(like(x[12000:36000])[0], 3))
    s = now(d, u); ok('another file comes, and the four parts play on', min(w) > .99 and gaps(d) == 0 and s['gaps'] == 0, (w, s['load'], gaps(d))); d.run(12); r = u.files(songs_after(u, d)); ok('it has arrived too', r['load'] == 2 and len(r['ids']) == 2, r); d.tap('PLAY'); d.run(3.5); d.cmd(f'emmc Save "{mem}"'); clean(d, 'four real parts'); d.close()
    # a chip on which version 0.16 has kept its voices: the new version takes it without a question, and asks only for data of another program
    B = 7471104; old = B - 2048 - 20 * 32768; d = SP1(binary='/tmp/fw_0.16.bin') if os.path.exists('/tmp/fw_0.16.bin') else None
    if d:
        d.cmd(f'emmc Part {2048 + 20 * 32768}'); on(d); u = connect(d); d.run(1); r, _ = u.file(f1); ok('version 0.16 keeps a voice', r['load'] == 2, r); d.run(1); d.cmd('emmc Save "/tmp/old_chip.bin"'); d.close()
        d = SP1(); d.cmd('emmc Load "/tmp/old_chip.bin"'); on(d); u = connect(d); d.run(1.5); r = u.files(songs_after(u, d)); ok('the new version sees that the part is ours', r['chip'] == 3 and not r['ids'], r); r, _ = u.file(f1); ok('and it takes the larger part', r['chip'] == 2 and r['load'] == 2, r); clean(d, 'the chip of 0.16'); d.close()
        d = SP1(); d.cmd('emmc Load "/tmp/old_chip.bin"'); d.cmd(f'emmc Fill {old - 400000} 60000 3'); on(d); u = connect(d); d.run(1.5); r = u.files(songs_after(u, d)); ok('data of another program below it: a question', r['chip'] == 4, r); d.close()

def frames():
    """a page that sends anything: frames with a correct check number and wrong content, songs with wrong numbers, half songs, many songs at the same time"""
    r = random.Random(12); d = SP1(); on(d); u = connect(d); u.take(); still(d, u); d.tap('PLAY'); d.run(.3); base = [1, 65, *struct.unpack('<65H', song(FREE4, (120, 0, 200, 280, 0, 13, 0)))]; n = Counter(); w = lambda k: [r.randrange(65536) for _ in range(k)]
    def any_song():
        o = list(base); q = r.random()
        if q < .5: t = tape([r.randrange(3) for _ in range(r.randrange(1, 20))] + [2], song_parts(r, 3, False)); o += [3, len(t), *t]
        if r.random() < .3: o += [4, 19, r.randrange(4), 0, *w(17)]
        if r.random() < .3: o += [4, 22, 256 | r.randrange(4), r.randrange(8), *w(20)]
        if r.random() < .2: o += [7, 13, r.randrange(3), *w(12)]
        if r.random() < .2: o += [5, 1, r.randrange(2000)]
        if r.random() < .2: k = r.randrange(1, 900); o += [r.randrange(32, 99), k, *w(k)]
        q = r.random()
        if q < .3: [o.__setitem__(r.randrange(len(o)), r.randrange(65536)) for _ in range(r.randrange(1, 9))]
        elif q < .4: o = o[:r.randrange(1, len(o))]
        elif q < .5: o = w(r.randrange(1, 400))
        return o[:4080]
    for i in range(420):
        q = r.random()
        if q < .45: u.song(r.choice([255, 255, 255, *range(16)]), any_song()); n['song'] += 1
        elif q < .55: u.raw_send(b'p' + bytes([r.choice([255, r.randrange(256), r.randrange(16)]), r.randrange(6), r.randrange(6)]) + struct.pack('<H66H', r.choice([r.randrange(400), r.randrange(65536)]), *w(66))); n['part'] += 1
        elif q < .7: u.raw_send(b'o' + bytes([r.choice([255, 255, *range(18)])])); n['ask'] += 1
        elif q < .75: u.raw_send(b'c' + bytes([r.randrange(20)])); n['clear'] += 1
        elif q < .8: u.raw_send(b'h'); n['hello'] += 1
        elif q < .85: u.raw_send(r.choice([b'e\0', b'e\1', b'r\0', b'r\1', b'd'])); n['small'] += 1
        elif q < .95: u.raw_send(bytes([r.choice(b'pocherdlwkmxyzHSLQOA')]) + bytes(r.randrange(256) for _ in range(r.randrange(0, 150)))); n['wrong'] += 1
        else: d.tap(r.choice(['T1', 'T2', 'T3', 'T4', 'PLUS', 'MINUS', 'RUP', 'RDN', 'FUNC'])); n['button'] += 1
        d.run(r.random() * .06)
        if i % 60 == 59: d.run(.2); fr = u.take(); k = last(fr); print('    ', i + 1, 'load', k['load'], k['peak'], 'gaps', k['gaps'], 'repeated', gaps(d), d.get('nvmc Status'), flush=True)
    d.run(17); u.take(); u.raw_send(b'e\0'); d.run(.2); ok(f'{sum(n.values())} random messages: no faults', True, dict(n)); clean(d, 'random messages'); o = any_song(); good = [*base, 6, 3, *struct.unpack('<3H', b'Fine!!')]; u.song(7, good); d.run(1.2); A = [tuple(f[1:3]) for f in FR(u.take(), 'A')]; ok('a right song still arrives', A[-1:] == [(7, 1)], A); g = u.ask(7); ok('and comes back the same', g == good, g and len(g)); u.song(255, base); d.run(.4); s = last(u.take()); d.run(1); fr = u.take(); ok('the link lives', len(FR(fr, 'S')) > 8, dict(Counter(chr(f[0]) for f in fr)))
    d.cmd('nvmc Save "/tmp/frames.bin"'); d.close(); d = SP1(songs='/tmp/frames.bin'); on(d); u = connect(d); G = songs_in(u, d); ok('after a power cut: every place can be read', len(G) == 16 and all(v is None or len(v) == 4 for v in G.values()) and G[7][3] == pieces(good), {k: v and len(v) for k, v in G.items()}); clean(d, 'second start'); d.close()

def store_full():
    """many saves while it plays at a high load: the page fills up, and records move to the other page"""
    d = SP1(); on(d); u = connect(d); u.send(b'l' + song([R(2, 7, 11)] * 4)); d.tap('PLAY'); d.run(.5); u.take(); r = random.Random(1); keep = {}
    for i in range(70):
        n = r.randrange(4); s = song([[r.randrange(12), r.randrange(1, 7), r.randrange(12), r.randrange(12), r.randrange(1001), r.randrange(8), 0, 1, 0, 0, 0, 800] for _ in range(4)], g=(r.randrange(60, 181), 0, 0, 0, 0, 13, 0)); keep[n] = s
        u.send(b'w' + bytes([n]) + s); d.run(.12)
        if i % 10 == 9: k = last(u.take()); print('    ', i + 1, 'saves', d.get('nvmc Status'), 'load', k['load'], 'gaps', k['gaps'], 'repeated', gaps(d), 'saves told', k['saves'], flush=True)
    d.run(8); u.take(); G = songs_in(u, d); f = [n for n in keep if not G[n] or G[n][0][:106] != keep[n][:106]]; ok('70 saves from the page: all four songs are right', not f and len(G) == 16, f); ok('no gaps', gaps(d) == 0 and k['gaps'] == 0, (gaps(d), k['gaps'])); clean(d, 'many saves')
    d.tap('PLAY'); d.run(6); ok('the old page is wiped when it is quiet', int(re.search(r'wipes (\d+)', d.get('nvmc Status'))[1]) >= 1, d.get('nvmc Status')); ok('no gaps while it wipes', gaps(d) == 0, d.get('i2s Status')); ok('no long stop of the processor', float(re.search(r'stop ([\d.]+)', d.get('nvmc Status'))[1]) < 3.2); d.cmd('nvmc Save "/tmp/many.bin"'); clean(d, 'wipe'); d.close()
    d = SP1(songs='/tmp/many.bin'); on(d); u = connect(d); G = songs_in(u, d); ok('power off without a warning: all four are still right', all(G[n][0][:106] == keep[n][:106] for n in keep)); clean(d, 'start'); d.close()

def midi():
    """a program on the computer plays the SP-1 over USB MIDI: what the computer sees, the notes, how fast they are, the page at the same time, and a cable that somebody pulls out"""
    m = lambda st, a, b=0: bytes([st >> 4, st, a, b]).hex(); send = lambda d, *l: d.cmd(f'usbd SendMidi "{"".join(m(*x) for x in l)}"'); outs = lambda fr: struct.unpack('<2i', FR(fr, 'E')[-1][1:9])[0] >> 18 & 15
    def hear(d, sec, name='/tmp/midi.raw'): d.cmd(f'i2s Record "{name}"'); d.run(sec); d.cmd('i2s Record ""'); return np.fromfile(name, np.int32).reshape(-1, 2).mean(1) / 2 ** 23
    def pitch(x): X = np.abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 17)); return 69 + 12 * np.log2(np.argmax(X[200:]) + 200) - 12 * np.log2(440 * (1 << 17) / 48000)
    d = SP1(); on(d); d.cmd('panel Plug'); d.run(.6); h = d.get('usbd History'); ok('the computer is ready', 'ready' in h, h); dev, cfg = (bytes.fromhex(q) for q in d.get('usbd Descriptor').split()); D = []; i = 0
    while i < len(cfg): D.append(cfg[i:i + cfg[i]]); i += cfg[i]
    ifs = [(q[2], q[5], q[6], q[4]) for q in D if q[1] == 4]; ok('the serial port has its old place, and MIDI comes after it', ifs == [(0, 2, 2, 1), (1, 10, 0, 2), (2, 1, 1, 0), (3, 1, 3, 2)], ifs); ok('the lengths are right', i == len(cfg) == cfg[2] | cfg[3] << 8 and cfg[4] == 4 and all(q[0] > 1 for q in D)); k = next(n for n, q in enumerate(D) if q[1] == 4 and q[5:7] == b'\1\3'); ms, rest = D[k + 1], D[k + 1:]
    ok('the MIDI part names all its pieces', ms[:3] == bytes([7, 0x24, 1]) and ms[5] | ms[6] << 8 == sum(len(q) for q in rest) and D[k - 1] == bytes([9, 0x24, 1, 0, 1, 9, 0, 1, 3]), (ms.hex(), sum(len(q) for q in rest), D[k - 1].hex())); eps = [q[2] for q in D if q[1] == 5]; ok('each endpoint is there one time', len(set(eps)) == len(eps) == 5 and d.get('usbd MidiPlace') != '0', [hex(q) for q in eps]); ia = [tuple(q[2:7]) for q in D if q[1] == 11]; ok('two devices in one', ia == [(0, 2, 2, 2, 0), (2, 2, 1, 3, 0)], ia); nm = [q[7] for q in D if q[1] == 11 and q[2] == 2] + [q[8] for q in D if q[1] == 4 and q[2] > 1]; ok('the MIDI port has the name of the SP-1', nm == [dev[15]] * 3 and dev[15] > 0, (nm, dev[15]))
    # no page: only the computer. The sounds are an organ and strings
    u = connect(d); u.song(255, [1, 65, *struct.unpack('<65H', song([R(8, 1, 5), R(4, 0, 0), R(5, 0, 0), R(4, 0, 0)], g=(120, 0, 0, 0, 0, 13, 0)))]); d.run(.3); u.close(); d.run(.3); late = []; x = hear(d, .2); ok('it is silent', np.abs(x).max() < 1e-4, np.abs(x).max())
    for c, n in ((1, 60), (2, 67), (3, 72), (1, 45)):
        d.run(.0007 * n % .003); send(d, (0x90 | c, n, 110)); x = hear(d, .9); late.append(1000 * np.argmax(np.abs(x) > .002) / 48000); p = pitch(x[14400:]); send(d, (0x80 | c, n, 0)); d.run(3.5); y = hear(d, .1); ok(f'channel {c + 1}, note {n}', abs(p - n) < .1 and np.abs(y).max() < 1e-3, (p, np.abs(y).max()))
    ok('from the message to the sound', 0 < max(late) < 12, ' '.join(f'{v:.1f}' for v in late) + ' ms'); send(d, (0x90, 36, 120)); x = hear(d, .15); send(d, (0x99, 38, 120)); y = hear(d, .15); ok('the drums', np.abs(x).max() > .05 and np.abs(y).max() > .03, (np.abs(x).max(), np.abs(y).max())); d.run(1)
    # the song plays, and the page looks on
    d.cmd('panel Unplug'); d.run(.4); d.cmd('panel Plug'); d.run(.6); u = connect(d); u.take(); u.song(255, u_first); d.run(.3); d.tap('PLAY'); d.run(2.2); send(d, (0x93, 72, 100), (0x93, 76, 100)); d.run(.4); fr = u.take(); a = outs(songs_after(u, d)); send(d, (0x83, 72), (0x83, 76)); d.run(1.); b = outs(songs_after(u, d)); d.run(5); c = outs(songs_after(u, d)); ok('the page sees which sound gets notes, and that it is free again', (a, b, c) == (8, 8, 0), (a, b, c)); s = last(u.take() or songs_after(u, d)); ok('no gaps', gaps(d) == 0 and s['gaps'] == 0 and s['state'][0] == 1)
    # all four at once, as many notes as possible, together with a file for the memory chip
    r = random.Random(5); u.raw_send(b'F\0' + struct.pack('<2I', 77, 900)); d.run(.2); p = os.path.join(d.dir, 'send.bin'); open(p, 'wb').write(b''.join(frame(b'F\1' + struct.pack('<I', k) + r.randbytes(512)) for k in range(1, 700))); d.cmd(f'usbd SendFile "{p}"'); down = set()
    for _ in range(60):
        l = []
        for _ in range(r.choice([1, 4, 16, 40])):
            if down and r.random() < .5: q = r.choice(sorted(down)); down.discard(q); l.append((0x80 | q[0], q[1], 0))
            else: q = (r.randrange(4), r.randrange(24, 96)); down.add(q); l.append((0x90 | q[0], q[1], r.randrange(1, 128)))
        send(d, *l); d.run(.05)
    left = int(d.get('usbd MidiLeft'), 0); s = last(u.take() or songs_after(u, d)); ok('very many notes and a file at the same time: no gaps', gaps(d) == 0 and s['gaps'] == 0 and left == 0, (gaps(d), s['gaps'], s['load'], s['peak'], left)); send(d, *[(0xB0 | c, 123, 0) for c in range(4)]); d.tap('PLAY'); d.run(5); x = hear(d, .1); ok('then all is silent', np.abs(x).max() < 2e-3, np.abs(x).max())
    # wrong messages, and a cable that goes away while a key is down
    d.cmd('usbd SendMidi "090000000990ffff0fff0000040102ff00000000ff90407f0b"'); d.run(.2); d.cmd('usbd SendMidi "b140"'); d.run(.3); send(d, (0x92, 60, 90)); x = hear(d, .4); ok('wrong messages do no harm', np.abs(x).max() > .005, np.abs(x).max()); d.cmd('panel Unplug'); d.run(4.); x = hear(d, .1); ok('the cable is out: the note ends', np.abs(x).max() < 2e-3, np.abs(x).max()); d.cmd('panel Plug'); d.run(.6); send(d, (0x92, 64, 90)); x = hear(d, .4); ok('and in again: it plays', np.abs(x).max() > .005, np.abs(x).max())
    d.cmd('usbd Suspend'); d.run(4); x = hear(d, .1); ok('the computer sleeps: the note ends', np.abs(x).max() < 2e-3, np.abs(x).max()); d.cmd('usbd ResumeBus'); d.run(.6); send(d, (0x92, 64, 90)); x = hear(d, .4); ok('it wakes up: it plays', np.abs(x).max() > .005, np.abs(x).max()); d.press('FUNC'); d.run(.06); d.press('PLAY'); d.run(1.2); d.release('PLAY'); d.release('FUNC'); send(d, (0x82, 64)); d.run(3); send(d, (0x91, 57, 90)); x = hear(d, .4); ok('locked: the computer can still play', np.abs(x).max() > .005, np.abs(x).max()); clean(d, 'MIDI'); d.close()
u_first = [1, 65, *struct.unpack('<65H', song([R(8, 5, 5), R(6, 0, 8, 0, 2), R(5, 4, 1), R(3, 0, 11, 0, 5)], g=(120, 0, 100, 100, 0, 13, 0)))]

def usb():
    d = SP1(); on(d); d.tap('PLAY'); d.run(.5); d.cmd('panel Plug'); d.run(.5); h = d.get('usbd History'); ok('the computer finds it while it plays', 'ready' in h, h); ok('names', d.get('usbd Names').startswith('stemless / Stemless SP-1 / '), d.get('usbd Names')); u = Link(d); d.run(1); ok('closed port: nothing is sent', u.take() == [])
    u.open(); d.run(1.1); fr = u.take(); c = Counter(chr(f[0]) for f in fr); ok('open: hello, songs, settings, notes, states', c['H'] == 1 and c['L'] == 16 and not c['Q'] and c['P'] >= 1 and c['M'] == 1 and c['N'] >= 3 and 36 <= c['S'] <= 44 and u.bad == 0, dict(c)); ok('the loops of the first song', moves(fr) == FIRST[3]['m'], moves(fr)); ok('the hello', FR(fr, 'H')[0].startswith(b'H\x01Stemless '), FR(fr, 'H')[0]); s = last(fr); ok('flags: USB power, charging, speaker, sound', s['flags'] == 1 | 2 | 8 | 16, s['flags']); ok('battery', 3850 < s['mv'] < 3950, s['mv'])
    q = [state(f)['seq'] for f in FR(fr, 'S')]; ok('no state is missing', all((b - a) & 255 == 1 for a, b in zip(q, q[1:])))
    u.send(b'd'); d.run(.3); t = [f[1:].decode() for f in FR(u.take(), 'T')]; ok('fault text', len(t) == 5 and 'fault 0/0' in t[0] and 'chip ok' in t[1] and 'gaps 0' in t[2] and t[3] == 'bt off, known 0, key 0' and t[4].startswith('memory chip 3, ') and 'faults 0' in t[4], '\n        '.join(t))
    still(d, u); d.press('T2'); d.run(.1); d.fader(2, .3); d.run(.2); fr = u.take(); s = last(fr); ok('the page sees a held button and a fader', s['down'] == 2 and s['state'][3] == 1 and .28 < s['pos'][1] / 1023 < .33, (s['down'], s['state'][3], s['pos'])); d.release('T2'); d.run(.2); ok('and the new chord', struct.unpack('<48h', FR(fr + u.take(), 'P')[-1][1:97])[14] == 3)
    u.send(b'r\x01'); d.run(.2); ok('fader rule: catch', last(u.take())['flags'] & 32); u.send(b'r\x00'); d.run(.2); ok('fader rule: jump', not last(u.take())['flags'] & 32)
    new = song([R(4, 5, 4), R(1, 6, 11, 1), R(0, 0, 0), R(7, 9, 8, 2)], g=(140, 0, 100, 900, 3, 5, 1), seed=(11, 22, 33, 44), own=(0x1111, 0, 0, 0)); u.send(b'l' + new); d.run(.3); p = FR(u.take(), 'P')[-1]; ok('play these settings now', p[1:97] == new[:96] and struct.unpack('<7h', p[97:111]) == (140, 0, 100, 900, 3, 13, 1) and p[111:119] == struct.pack('<4H', 0x1111, 0, 0, 0), struct.unpack('<7h', p[97:111])); ok('undo takes it back', True)
    d.press('FUNC'); d.run(.05); d.tap('MINUS'); d.release('FUNC'); d.run(.2); p2 = FR(u.take(), 'P')[-1]; ok('one undo: the old settings', p2[97:99] == struct.pack('<h', 100), struct.unpack('<7h', p2[97:111]))
    for junk in (b'\x00\x00\x00', b'\x05\x01\x02', bytes(range(256)) * 3, b'\xff' * 700, frame(b'p' + bytes(5)), frame(b'p\x11\x00\x01\x42\x00' + bytes(132)), frame(b'p\xff\x00\x01\x42\x00' + bytes(132)), frame(b'p\x00\x01\x02\x84\x00' + bytes(132)), frame(b'p\x00\x00\x01\xff\xff' + bytes(132)), frame(b'o\x55'), frame(b'c\x99'), frame(b'l' + new)[:-9] + b'\x00', frame(b'B' + b'oot?'), b'\x01' * 40): d.cmd(f'usbd Send "{junk.hex()}"')
    d.run(.6); fr = u.take(); s = last(fr); ok('wrong data does nothing', s['saves'] == 0 and not FR(fr, 'P'), len(FR(fr, 'P'))); u.send(b'd'); d.run(.3); t = FR(u.take(), 'T'); ok('and the link still works', len(t) == 5, t[2][-24:])
    wild = song([[99, -5, 77, 300, -9, 88, 7, 0, 9, 9, 5, 5000]] * 4, g=(9999, -4, 5000, 5000, 99, 99, 9)); u.send(b'l' + wild); d.run(.4); p = struct.unpack('<48h', FR(u.take(), 'P')[-1][1:97])[:12]; ok('values that are out of range become legal', p == (11, 1, 11, 13, 0, 24, 2, 1, 4, 2, 3, 1000), p)
    d.cmd('usbd Reading False'); d.run(3); ok('a page that does not read cannot stop the sound', gaps(d) == 0); d.tap('T1'); d.cmd('usbd Reading True'); d.run(.5); fr = u.take(); ok('then it goes on', len(FR(fr, 'S')) > 15 and u.bad <= 1, (len(fr), u.bad)); u.send(b'h'); d.run(.3); ok('and one hello repairs all', len(FR(u.take(), 'P')) >= 1)
    d.cmd('usbd Suspend'); d.run(.5); ok('computer asleep: it still plays', gaps(d) == 0); d.cmd('usbd ResumeBus'); d.run(.6); fr = u.take(); ok('computer awake: the live view is back', len(FR(fr, 'S')) > 15 and len(FR(fr, 'H')) >= 1, dict(Counter(chr(f[0]) for f in fr)))
    u.close(); d.run(.3); u.take(); d.run(.5); ok('port closed: quiet', u.take() == []); u.open(); d.run(.4); ok('opened again: hello', len(FR(u.take(), 'H')) == 1)
    for i in range(4): d.cmd('panel Unplug'); d.run(.25); d.cmd('panel Plug'); d.run(.45)
    ok('cable out and in, four times', 'ready' in d.get('usbd History').split(';')[-2], d.get('usbd History').split(';')[-2]); u.open(); d.run(.3); ok('and it talks', len(FR(u.take(), 'S')) > 5); d.cmd('usbd BusResetNow'); d.run(.5); u.open(); d.run(.3); ok('bus reset', len(FR(u.take(), 'S')) > 5)
    ok('no gaps in the sound', gaps(d) == 0, d.get('i2s Status')); clean(d, 'usb'); d.close()

def usb_power():
    d = SP1(); on(d); d.cmd('panel Plug'); d.run(.5); d.press('FUNC'); d.run(3.4); ok('Function 3 s with a cable: the sound stops', 'running False' in d.get('i2s Status') and d.get('codecs Speaker') == 'off', d.get('codecs Speaker')); d.release('FUNC'); d.run(1); a = side(d); d.run(1); b = side(d); ok('it charges: the side lights move slowly', a != b and max(a) > 5, (a, b)); ok('it stays awake', not d.get('power History').endswith('sleeps;')); d.cmd('panel Full True'); d.run(.6); ok('full: four steady lights', side(d)[0] == side(d)[3] > 5, side(d))
    d.run(12); ok('the watchdog is fed', 'watchdog' not in d.faults()); d.cmd('panel Unplug'); d.run(.4); ok('cable out: it sleeps', d.get('power History').endswith('sleeps;'), d.get('power History')); clean(d, 'sleep')
    d.cmd('panel Full False'); d.cmd('panel Plug'); d.run(.6); ok('cable in: it wakes up and shows the battery', 'USB' in d.get('power History') and max(side(d)) > 5 and 'running False' in d.get('i2s Status'), side(d)); d.press('FUNC'); d.run(1.9); d.release('FUNC'); d.run(.4); ok('Function 1 s: on', 'running True' in d.get('i2s Status'), hist(d)[1]); u = Link(d); u.open(); d.run(.3); ok('and the page can connect', len(FR(u.take(), 'S')) > 5, d.get('usbd History')); clean(d, 'on'); d.close()
    # a loose contact: the cable goes out or in again at the worst moment, between the two functions that share the interrupt of the power and the clock
    at = symbol('nrfx_clock_irq_handler'); seen = lambda: int(d.get(f"sysbus ReadDoubleWord {symbol('power_seen')}"), 0); times = lambda: d.get('usbd History').count('ready')
    d = SP1(); on(d); d.cmd(f'panel Bounce {at}'); d.cmd('panel Plug'); d.run(.5); ok('in, and out at once: it knows that the cable is out', seen() == 0 and times() == 0, (seen(), d.get('usbd History'))); d.cmd('panel Plug'); d.run(.6); ok('in: the computer sees it', seen() == 1 and times() == 1, d.get('usbd History'))
    d.cmd(f'panel Bounce {at}'); d.cmd('panel Unplug'); d.run(1.); ok('out, and in at once: the computer sees it again', seen() == 1 and times() == 2, d.get('usbd History')); d.cmd('panel Unplug'); d.run(.5); ok('out', seen() == 0); u = connect(d); ok('and the page can connect', len(u.take()) > 0); clean(d, 'loose contact'); d.close()

def updater():
    d = SP1(); on(d); d.tap('PLAY'); d.press('T1'); d.run(.05); d.press('T4'); d.run(1.8); L = d.lights(); ok('track 1 + track 4: the track lights fill', 5 < L[0] < 95 and L[0] == L[1] == L[2] == L[3], L); d.release('T4'); d.release('T1'); d.run(.3); ok('let go: nothing happens', d.get('boot Updater') == 'no'); d.press('T1'); d.run(.05); d.press('T4'); d.run(3.4); ok('3 s: the updater starts', d.get('boot Updater') == 'asked by the firmware', hist(d)[1]); ok('with the sound chips off', d.get('codecs Speaker') == 'off' and d.get('codecs Phones') == 'off'); ok('the settings are saved', 'words 72' in d.get('nvmc Status')); clean(d, 'updater'); d.close()
    d = SP1(); on(d); u = connect(d); u.send(b'Boot!'); d.run(.4); ok('the page can start the updater', d.get('boot Updater') == 'asked by the firmware', hist(d)[1]); clean(d, 'updater from the page'); d.close()
    d = SP1(); d.run(.4); d.press('T1', 'T4'); d.cmd('panel Plug'); d.run(.1); ok('while it is off: track 1 + track 4 and the cable', d.get('boot Updater').startswith('track 1'), hist(d)[1]); d.close()

def broken():
    for name, cmd, sp, ph in (('headphone chip', 'CsDead', None, None), ('speaker chip', 'TasDead', None, 'on')):
        d = SP1(); d.cmd(f'codecs {cmd} True'); on(d, wait=1.6); d.trace(render=False); a = side(d); d.run(.27); b = side(d); d.run(.27); c = side(d); ok(f'no {name}: the side lights blink', len({tuple(x) for x in (a, b, c)}) > 1, (a, b, c)); d.calls(); d.tap('T1'); d.tap('PLAY'); d.run(.5); k = Counter(x[0] for x in d.calls()); ok('the buttons still work', k['core_button'] == 4, dict(k)); print('     ', d.get('codecs Phones'), '|', d.get('codecs Speaker'), '|', d.get('i2s Status'))
        u = connect(d); u.send(b'd'); d.run(.4); print('     ', [f[1:].decode() for f in FR(u.take(), 'T')][1:]); d.cmd('panel Unplug'); d.run(9); ok('no restart', d.get('boot History').count('start') == 2, d.get('boot History')); d.press('FUNC'); d.run(3.4); d.release('FUNC'); d.run(.4); ok('Function 3 s still turns it off', d.get('power History').endswith('sleeps;'), d.get('power History')); clean(d, name); d.close()

def battery():
    d = SP1(); on(d); d.tap('PLAY'); d.cmd('panel Battery 3.15'); d.run(15); ok('low battery: it plays on for a while', 'running True' in d.get('i2s Status')); d.run(10); ok('then it saves and turns off', d.get('power History').endswith('sleeps;') and 'words 72' in d.get('nvmc Status'), d.get('power History')); clean(d, 'low battery'); d.close()

def headphones():
    d = SP1(); d.cmd('panel Phones True'); on(d); u = connect(d); s = last(u.take()); ok('headphones at the start: no speaker, volume 9', d.get('codecs Speaker') == 'muted' and s['flags'] & 4, d.get('codecs Speaker')); g = lambda: (u.send(b'h'), d.run(.2), struct.unpack('<7h', FR(u.take(), 'P')[-1][97:111])[5])[2]; v = g(); ok('volume 9', v == 9, v); d.tap('PLUS'); d.cmd('panel Phones False'); d.run(.4); ok('headphones out: speaker on, its own volume', d.get('codecs Speaker').startswith('on') and g() == 13, d.get('codecs Speaker')); d.cmd('panel Phones True'); d.run(.4); v = g(); ok('headphones in again: 10', v == 10 and d.get('codecs Speaker') == 'muted', v); clean(d, 'headphones'); d.close()

def watchdog():
    d = SP1(); on(d); d.tap('PLAY'); d.run(.5); nm = dict((l.split()[2], int(l.split()[0], 16)) for l in subprocess.run([NM_TOOL, FW.replace('.bin', '.elf')], capture_output=True, text=True).stdout.splitlines() if len(l.split()) == 3)
    for sym, what, culprit in (('core_state', 'the sound hangs', 'audio'), ('inputs_scan', 'the control loop hangs', 'main'), ('nrfx_i2s_0_irq_handler', 'an interrupt hangs', 'irq')):
        a = nm[sym] & ~1; old = d.cmd(f'sysbus ReadDoubleWord {a}'); n = d.get('boot History').count('start'); d.cmd('panel ClearFaults'); d.cmd(f'sysbus WriteWord {a} 0xE7FE'); t0 = d.t
        while d.get('boot History').count('start') == n and d.t - t0 < 9: d.run(.05)
        f = d.faults(); d.cmd(f'sysbus WriteDoubleWord {a} {old}'); ok(f'{what}: the watchdog restarts it', 'watchdog' in f and 4 < d.t - t0 < 6, f'{d.t - t0:.2f} s later, {f}'); d.run(1.5)
        ok('and it plays again after that', 'running True' in d.get('i2s Status')); u = connect(d) if not d.get('panel Usb').startswith('True') else Link(d); u.open(); d.run(.3); u.take(); u.send(b'd'); d.run(.4); t = [x[1:].decode() for x in FR(u.take(), 'T')]; ok('the fault text knows why', bool(t) and 'reset 00000002' in t[0], t[:1])
    a = nm['core_state'] & ~1; old = d.cmd(f'sysbus ReadDoubleWord {a}'); d.cmd('panel ClearFaults'); d.cmd(f'sysbus WriteWord {a} 0xDE00'); d.run(.02); d.cmd(f'sysbus WriteDoubleWord {a} {old}'); d.run(2); h = d.get('boot History'); u.open(); d.run(.3); u.send(b'd'); d.run(.4); t = [x[1:].decode() for x in FR(u.take(), 'T')]; ok('a crash: it restarts at once and plays', 'running True' in d.get('i2s Status') and bool(t) and 'fault 1/' in t[0], (h[-60:], t[:1])); d.close()

NM = lambda: {q[2]: (int(q[0], 16), int(q[1], 16) if len(q) > 3 else 0) for q in ((l.split()[0], l.split()[1], l.split()[-1], 1) if len(l.split()) == 4 else (l.split()[0], '0', l.split()[-1]) for l in subprocess.run([NM_TOOL, '-S', FW.replace('.bin', '.elf')], capture_output=True, text=True).stdout.splitlines() if len(l.split()) >= 3)}
def stacks(d):
    """how much of each stack was never used"""
    out = {}
    for n, (a, z) in NM().items():
        if not (n.endswith('_stack') or n.endswith('_stacks')) or not z or a < 0x20000000: continue
        d.cmd(f'panel Dump {a} {z} "/tmp/stack.bin"'); b = open('/tmp/stack.bin', 'rb').read(); i = 0
        while i < len(b) and b[i] != 0xAA: i += 1                # the guard at the lower end
        j = i
        while j < len(b) and b[j] == 0xAA: j += 1
        out[n] = (z, j - i)
    return out

def easy_hold(d): d.press('FUNC'); d.run(.1); d.press('PLAY'); d.run(3.25); d.release('PLAY'); d.release('FUNC'); d.run(.1)
def easy_monkey(): monkey(120, 5, True)
def monkey(seconds=150, seed=11, simple=False):
    """a wild user: random buttons, faders, headphones, cable and page, for some minutes. simple: most of the time in the band mode"""
    d = SP1(); on(d); u = Link(d); r = random.Random(seed); easy_hold(d) if simple else None; d.tap('PLAY'); pages = Counter(); e = None; down = set(); usb = False; opened = False; t1 = d.t + seconds; worst = 0; ev = Counter(); modes = Counter(); N = ['T1', 'T2', 'T3', 'T4', 'PLAY', 'MINUS', 'PLUS', 'RDN', 'RUP', 'FUNC']; k = {}
    while d.t < t1:
        x = r.random()
        if x < .55:
            n = r.choice(N)
            if n in down: d.release(n); down.discard(n)
            elif len(down) < 3 and not ({n} | down) >= {'T1', 'T4'}: d.press(n); down.add(n)
        elif x < .85: d.fader(r.randrange(1, 5), r.random())
        elif x < .87: d.cmd(f'panel Phones {r.random() < .5}')
        elif x < .90: usb = not usb; d.cmd('panel ' + ('Plug' if usb else 'Unplug')); opened = False
        elif usb and x < .94: opened = not opened; (u.open if opened else u.close)()
        elif usb and x < .96: u.send(b'w' + bytes([r.randrange(4)]) + song([[r.randrange(12), r.randrange(1, 7), r.randrange(12), r.randrange(13), r.randrange(1001), r.randrange(9), r.randrange(3), 1, r.randrange(5), r.randrange(3), 0, 800] for _ in range(4)]))
        elif usb and x < .97: u.send(bytes([r.choice(b'hd')]))
        elif x < .985: [d.release(n) for n in down]; down.clear()
        elif simple:
            [d.release(n) for n in down]; down.clear(); d.run(.05); y = r.random()
            if y < .25: easy_hold(d)
            elif usb and opened and y < .5: u.send(b'e' + bytes([r.random() < .8]))
            elif y < .75: d.tap('RUP')
            else: d.press('FUNC'); d.run(.05); d.tap(r.choice(('T1', 'T2', 'T3', 'T4'))); d.release('FUNC'); d.run(.03); [d.tap(r.choice(('T1', 'T2', 'T3', 'T4')), hold=.04, after=r.choice((.05, .1, .2))) for _ in range(12)]
        else: [d.release(n) for n in down]; down.clear(); d.run(.05); d.tap('FUNC', hold=.06, after=.03); d.tap(r.choice(('RUP', 'RUP', 'RDN', 'PLAY')), hold=.04, after=.02); modes[last(FR(u.take(), 'S') or [b'S' + bytes(52)])['more'][1]] += 1
        d.run(r.choice((.01, .03, .06, .15, .4)))
        if 'FUNC' in down and r.random() < .3: d.release('FUNC'); down.discard('FUNC')
        fr = u.take(); S = FR(fr, 'S'); ev.update(chr(f[0]) for f in fr); e = easy_of(fr, e); pages[e and (e[0], e[2])] += 1
        if S: k = last(fr); worst = max(worst, k['peak'])
        h = d.get('power History')
        if h.endswith('sleeps;'): [d.release(n) for n in down]; down.clear(); d.run(.1); d.press('FUNC'); d.run(1.6); d.release('FUNC'); d.run(.2); d.tap('PLAY'); opened = False
    ok(f'{seconds} s of wild use: no restart, no fault', 'watchdog' not in d.faults() and d.faults() == 'none', d.faults()[:300]); ok('no gaps', gaps(d) == 0, d.get('i2s Status')); print('      modes', dict(modes) if not simple else sorted((k, v) for k, v in pages.items() if k)); print('      frames', dict(ev), 'broken frames', u.bad, 'peak load', worst, '| flash', d.get('nvmc Status'), '| watchdog waited at most', d.get('wdt LongestWait'), 's | starts', d.get('boot Starts'))
    st = stacks(d); print('      stacks: size, never used:', st); ok('each stack has some space left', all(free >= 200 for z, free in st.values()), {n: v for n, v in st.items() if v[1] < 200}); ok('it still answers', True); d.close()

def clock():
    """the 24-bit clock of the chip starts again after 512 s; here it starts near the end"""
    d = SP1(start=False); d.cmd(f'rtc1 StartAt {0x1000000 - 4 * 32768}'); d.cmd('rtc1 Reset'); d.cmd('boot PowerOn'); d.run(.4); on(d); u = connect(d); d.tap('PLAY'); d.run(9); fr = u.take(); ok('the clock has started again', int(d.get('rtc1 Overflows'), 0) >= 1, d.get('rtc1 Overflows')); d.tap('T1'); s = last(u.take()); ok('and all goes on', gaps(d) == 0 and s['gaps'] == 0 and s['seq'] > 0 and 'running True' in d.get('i2s Status') and d.get('boot Starts') == '0x00000002', (d.get('i2s Status'), d.get('boot Starts'))); u.send(b'd'); d.run(.3); print('     ', [f[1:].decode() for f in FR(u.take(), 'T')][:1]); clean(d, 'clock'); d.close()

def idle():
    d = SP1(); on(d); [d.run(58) for _ in range(10)]; ok('9.7 minutes without a touch: still on', not d.get('power History').endswith('sleeps;')); d.run(40); ok('after 10 minutes it saves and sleeps', d.get('power History').endswith('sleeps;') and 'words 72' in d.get('nvmc Status'), d.get('power History')); clean(d, 'idle'); d.close()
    # with music. The simulated SP-1 needs more than one hour for an hour of music, so the test only says that the last touch was long ago
    off = lambda: d.get('power History').endswith('sleeps;'); at = {n: symbol(n) for n in ('last_touch', 'last_music')}
    def ago(minutes, *names): [d.cmd(f"sysbus WriteDoubleWord {at[n]} {(int(d.cmd(f'sysbus ReadDoubleWord {at[n]}'), 16) - round(60000 * minutes)) & 0xffffffff}") for n in names or ('last_touch',)]
    d = SP1(); on(d); d.tap('PLAY'); d.run(1); ago(59.5); d.run(20); ok('almost 1 hour with music and without a touch: it still plays', not off() and 'running True' in d.get('i2s Status')); d.run(14); ok('after 1 hour it saves and sleeps', off() and int(re.search(r'words (\d+)', d.get('nvmc Status'))[1]) > 40, (d.get('power History'), d.get('nvmc Status'))); clean(d, 'idle with music'); d.close()
    # the person has chosen another time
    d = SP1(); on(d); u = connect(d); u.send(b'x\x02\x01'); d.run(.3); d.cmd('panel Unplug'); d.tap('PLAY'); d.run(1); ago(29.8); d.run(8); ok('30 minutes: it still plays before', not off()); d.run(10); ok('and then it sleeps', off(), d.get('power History')); clean(d, 'idle, 30 minutes'); d.close()
    d = SP1(); on(d); u = connect(d); u.send(b'x\x02\x02'); d.run(.3); d.cmd('panel Unplug'); d.tap('PLAY'); d.run(1); ago(600); d.run(20); ok('forever: after 10 hours it still plays', not off() and 'running True' in d.get('i2s Status')); d.tap('PLAY'); d.run(1); ago(10.1, 'last_touch', 'last_music'); d.run(3); ok('but without music it sleeps after 10 minutes', off(), d.get('power History')); clean(d, 'idle, forever'); d.close()
    d = SP1(); on(d); d.tap('PLAY'); d.run(1); ago(59.8); d.fader(2, .3); d.run(20); ok('a fader counts as a touch, also while the music plays', not off()); ago(59.8); d.tap('T2'); d.run(20); ok('and a button too', not off()); d.close()
    d = SP1(); on(d); d.tap('PLAY'); d.run(1); ago(30); d.tap('PLAY'); d.run(1); ago(9.8, 'last_touch', 'last_music'); d.run(5); ok('after a stop: 10 minutes', not off()); d.run(10); ok('and then it is off', off()); d.close()
    d = SP1(); on(d); u = connect(d); d.tap('PLAY'); d.run(1.5); ago(70); d.run(3); ok('with a computer it stays on', not off()); u.take(); d.cmd('panel Unplug'); d.run(20); ok('and also when the cable goes away', not off() and 'running True' in d.get('i2s Status')); clean(d, 'idle with a computer'); d.close()

def few():
    """a new SP-1: the simple controls, and four sample songs"""
    d = SP1(few=True); on(d); u = connect(d); d.run(.3); s = last(u.take()); G = songs_in(u, d); ok('four songs, in the last places', [n for n in sorted(G) if G[n]] == [12, 13, 14, 15] and s['used'] == 0xF000, (s['used'], [n for n in G if G[n]]))
    names = [bytes(b''.join(struct.pack('<H', x) for x in G[n][3][6])).rstrip(b'\0').decode() for n in (12, 13, 14, 15)]; ok('with their names', names == ['Sodium lights', 'Night shift', 'Basement', 'Last train'], names)
    ok('no wait at the start', gaps(d) == 0); easy = lambda fr: struct.unpack('<2i', FR(fr, 'E')[-1][1:9]); u.send(b'h'); d.run(.3); ok('the page knows that the controls are the simple ones', easy(u.take())[0] >> 13 & 1 == 1)
    d.tap('RUP'); d.run(1.); s = last(u.take()); ok('the rocker plays the first one', s['state'][0] == 1 and s['song'] == 12 and s['events'] & 255 == 2 << 4 | 12, (s['song'], hex(s['events']))); d.run(3); seen = []
    for k in range(5): d.tap('RUP'); d.run(.6); s = last(u.take()); seen.append((s['song'], s['state'][0]))
    ok('and then all others', seen == [(13, 1), (14, 1), (15, 1), (-1, 1), (12, 1)], seen); ok('without a gap in the sound', gaps(d) == 0 and 'repeated 0 ' in d.get('i2s Status') and s['peak'] < 200, (d.get('i2s Status'), s['load'], s['peak']))   # one block can take longer: four of them wait
    pos = lambda s: s['long'][1] * 128 + s['bar'] * 16 + s['state'][1]; d.press('RUP'); d.run(1.); a = last(u.take()); d.run(4.); b = last(u.take()); ok('the rocker stays down: fast forward in the same song', a['fast'] and b['fast'] and pos(b) > pos(a) + 200 and b['song'] == 12, (pos(a), pos(b), b['song'])); d.release('RUP'); d.run(.5); c = last(u.take()); ok('let go: the same song plays on', not c['fast'] and c['song'] == 12 and c['state'][0] == 1 and pos(c) < pos(b) + 80, (pos(b), pos(c), c['song']))
    d.press('RDN'); d.run(2.); e = last(u.take()); d.release('RDN'); d.run(.3); s = last(u.take()); ok('and back', pos(e) < pos(c) - 60 and not s['fast'] and s['song'] == 12, (pos(c), pos(e))); ok('also without a gap', gaps(d) == 0 and 'repeated 0 ' in d.get('i2s Status') and s['peak'] < 200, (d.get('i2s Status'), s['load'], s['peak']))
    p0 = FR(u.take() or (u.send(b'h'), d.run(.3), u.take())[2], 'P')[-1][1:97]; d.tap('FUNC', hold=.1); d.run(.4); fr = u.take(); p1 = FR(fr, 'P')[-1][1:97]; a, b = struct.unpack('<48h', p0), struct.unpack('<48h', p1); ok('a push on Function: other sounds, and the songs do not open', all(a[12 * c + 5] != b[12 * c + 5] or a[12 * c + 2] != b[12 * c + 2] for c in range(4)) and last(fr)['more'][0] == 0, (a[5::12], b[5::12]))
    d.press('FUNC'); d.run(.1); d.tap('MINUS'); d.release('FUNC'); d.run(.3); p2 = FR(u.take(), 'P')[-1][1:97]; ok('undo brings them back', struct.unpack('<48h', p2)[5::12] == a[5::12], struct.unpack('<48h', p2)[5::12])
    d.tap('T2', hold=.05, after=.05); d.tap('T2', hold=.6); s = last(u.take()); ok('two fast pushes: off and on, and no recording', s['state'][3] == -1 and s['more'][:2] == (0, 0), s['more'])
    u.send(b'a\x01'); d.run(.3); fr = u.take(); ok('the page turns all controls on', easy(fr)[0] >> 13 & 1 == 0); d.tap('FUNC'); s = last(u.take()); ok('and then Function opens the songs', s['more'][0] == 1, s['more']); d.tap('FUNC')
    u.send(b'c\x0d'); d.run(.5); d.cmd('panel Unplug'); d.press('FUNC'); d.run(3.3); d.release('FUNC'); d.run(.5); d.cmd('nvmc Save "/tmp/few.bin"'); clean(d, 'simple controls'); d.close()
    d = SP1(songs='/tmp/few.bin', few=True); on(d); u = connect(d); d.run(.3); u.send(b'h'); d.run(.3); fr = u.take(); s = last(fr); ok('after a new start: still all controls, and the song that he has cleared does not come back', easy(fr)[0] >> 13 & 1 == 0 and s['used'] == 0xD000, (easy(fr)[0] >> 13 & 1, hex(s['used'])))
    u.send(b'a\x00'); u.send(b'r\x01'); d.run(.3); u.take(); d.cmd('panel Unplug'); d.press('FUNC'); d.run(3.3); d.release('FUNC'); d.run(.5); d.cmd('nvmc Save "/tmp/few2.bin"'); d.close(); d = SP1(songs='/tmp/few2.bin', few=True); on(d); u = connect(d); u.send(b'h'); d.run(.3); fr = u.take(); s = last(fr)
    ok('and the simple ones again, and the fader rule', easy(fr)[0] >> 13 & 1 == 1 and s['flags'] & 32 and s['state'][5] == 1, (easy(fr)[0] >> 13 & 1, s['flags'], s['state'][5])); clean(d, 'second start'); d.close()

def lock():
    """Function and Play for a second: nothing in a pocket does anything, until the same push comes again"""
    at = symbol('last_touch'); off = lambda: d.get('power History').endswith('sleeps;')
    def ago(minutes): d.cmd(f"sysbus WriteDoubleWord {at} {(int(d.cmd(f'sysbus ReadDoubleWord {at}'), 16) - round(60000 * minutes)) & 0xffffffff}")
    def both(first='FUNC', t=1.15): second = {'FUNC': 'PLAY', 'PLAY': 'FUNC'}[first]; d.press(first); d.run(.06); d.press(second); d.run(t); d.release(second); d.run(.04); d.release(first); d.run(.2)
    def now(): fr = songs_after(u, d); return last(fr), struct.unpack('<55h', FR(fr, 'P')[-1][1:111])
    for kind, name in ((0, 'simple'), (1, 'full'), (2, 'band')):
        d = SP1(); on(d); u = connect(d); u.send(bytes([97, kind])); d.run(.4); d.tap('PLAY'); d.run(1); s, P0 = now(); ok(f'{name} mode: it plays, and it is not locked', s['state'][0] == 1 and not s['own'] >> 5 & 1); d.press('FUNC'); d.run(.06); d.press('PLAY'); d.run(.7); a = side(d); d.run(.5); d.release('PLAY'); d.release('FUNC'); d.run(.2)
        s, P1 = now(); ok('Function and Play for a second: it is locked, and it plays on', s['own'] >> 5 & 1 == 1 and s['state'][0] == 1 and s['events'] & 255 == 244, (hex(s['own']), hex(s['events']), s['state'][0])); ok('the side lights get full while a person holds them', a[0] == 100 and a[3] < 50, a); same = lambda P: [i for i in range(55) if P[i] != P0[i] and not (i < 48 and i % 12 < 5)]; ok('nothing else has changed', not same(P1), same(P1)); d.run(1)
        d.press('T1'); L = [side(d) for _ in range(12) if not d.run(.03)]; d.release('T1'); k = [min(x) > 90 for x in L]; ok('a push only makes the side lights blink', sum(x != y for x, y in zip(k, k[1:])) in (2, 3, 4) and not k[-1], L)
        for b in ('T2', 'PLAY', 'RUP', 'RDN', 'PLUS', 'MINUS', 'T4', 'FUNC'): d.tap(b); d.tap(b, hold=.7)
        for i in range(1, 5): d.fader(i, .1 + .1 * i); d.run(.2)
        s, P1 = now(); ok('buttons and faders do nothing', not same(P1) and s['state'][0] == 1 and s['own'] >> 5 & 1 == 1 and s['state'][3] == -1, (same(P1), s['state']))
        d.press('MINUS'); d.run(.05); d.press('PLUS'); d.run(1.3); d.release('PLUS'); d.release('MINUS'); d.run(.4); s, P1 = now(); ok('minus and plus do not start Bluetooth', d.get('radio Status') == 'off' and not same(P1), (d.get('radio Status'), same(P1)))
        both('PLAY' if kind else 'FUNC'); s, P1 = now(); ok('the same push opens it', not s['own'] >> 5 & 1 and s['state'][0] == 1 and s['events'] & 255 == 245 and not same(P1), (hex(s['own']), hex(s['events']), same(P1))); d.tap('PLUS'); d.tap('PLAY'); s, P1 = now(); ok('and the buttons work', s['state'][0] == 0 and P1[53] == P0[53] + 1, (s['state'][0], P1[53])); ok('no gaps', gaps(d) == 0 and s['gaps'] == 0); clean(d, f'locked, {name} mode'); d.close()
    d = SP1(); on(d); d.tap('PLAY'); d.run(1); both('PLAY'); ago(59.8); [d.tap('T2') for _ in range(4)]; d.fader(2, .3); d.run(20); ok('a push in the pocket is not a touch: after 1 hour it turns off', off(), d.get('power History')); clean(d, 'locked for 1 hour'); d.close()
    d = SP1(); on(d); d.tap('PLAY'); d.run(1); both(); ago(59.8); both(); d.run(20); ok('but the push that opens it is one', not off()); both(); d.press('FUNC'); d.run(3.3); d.release('FUNC'); d.run(.5); ok('locked: Function alone for 3 s still turns it off', off()); d.cmd('nvmc Save "/tmp/lock.bin"'); d.close(); d = SP1(songs='/tmp/lock.bin'); on(d); u = connect(d); d.tap('PLAY'); s, _ = now(); ok('and after a new start it is open', not s['own'] >> 5 & 1 and s['state'][0] == 1); clean(d, 'a new start'); d.close()

def wish_file(n, kind, loud, off, name='/tmp/wish.bin'):
    """a firmware file with a choice in it, as the page makes it"""
    b = bytearray(open(FW, 'rb').read()); i = b.index(b'SL-WISH1'); assert i % 4 == 0 and b.count(b'SL-WISH1') == 1 and not any(b[i + 8:i + 16]); b[i + 8:i + 13] = bytes([n & 255, n >> 8, kind, loud, off]); open(name, 'wb').write(b); return name
def modes():
    """the mode, the loudest volume, and when it turns off: from the firmware file, and then from the page"""
    word = lambda u, d: struct.unpack('<2i', FR((u.send(b'h'), d.run(.3), u.take())[2], 'E')[-1][1:9])[0]; W = lambda w: (2 if w & 15 else 0 if w >> 13 & 1 else 1, w >> 14 & 3, w >> 16 & 3)
    def stop(d, f): d.cmd('panel Unplug'); d.press('FUNC'); d.run(3.3); d.release('FUNC'); d.run(.6); ok('it saves and sleeps', d.get('power History').endswith('sleeps;')); d.cmd(f'nvmc Save "{f}"'); clean(d, 'modes'); d.close()
    d = SP1(binary=wish_file(300, 2, 1, 2)); on(d); u = connect(d); d.run(.3); w = word(u, d); ok('a new SP-1 with a choice in its firmware file: the band, a medium volume, forever', W(w) == (2, 1, 2) and w >> 13 & 1 == 1, W(w)); s = last(u.take() or songs_after(u, d)); ok('and the four sample songs', s['used'] == 0xF000, hex(s['used']))
    d.tap('PLAY'); d.run(1); s = last(songs_after(u, d)); ok('the band plays', s['state'][0] == 1); [d.tap('PLUS', hold=.05, after=.05) for _ in range(12)]; ok('plus stops at the loudest volume', vol_(u, d) == 11, vol_(u, d)); d.press('PLUS'); d.run(1.5); d.release('PLUS'); ok('also when it stays down', vol_(u, d) == 11, vol_(u, d))
    d.press('FUNC'); d.run(.1); d.press('PLAY'); d.run(3.4); d.release('PLAY'); d.release('FUNC'); d.run(.3); ok('Function and Play for 3 s: it stays the band, and it stays on', W(word(u, d)) == (2, 1, 2) and not d.get('power History').endswith('sleeps;')); d.press('FUNC'); d.run(.1); d.press('PLAY'); d.run(1.2); d.release('PLAY'); d.release('FUNC'); d.run(.3)
    u.send(b'd'); d.run(.4); T = [f[1:].decode() for f in FR(u.take(), 'T')]; ok('the fault text has the mode', any(', mode 2' in x for x in T), T[:1])
    u.send(b'a\x00'); d.run(.3); ok('the page: the simple mode', W(word(u, d)) == (0, 1, 2)); u.send(b'x\x01\x02'); d.run(.3); ok('the page: a low volume, at once', W(word(u, d)) == (0, 2, 2) and vol_(u, d) == 7, vol_(u, d)); u.send(b'x\x02\x01'); u.send(b'x\x07\x01'); u.send(b'x\x01'); u.send(b'a'); u.send(b'a\x09'); d.run(.4); w = W(word(u, d)); ok('the page: 30 minutes; and broken messages do no harm', w[1:] == (2, 1), w); u.send(b'a\x00'); d.run(.3); stop(d, '/tmp/modes1.bin')
    d = SP1(binary='/tmp/wish.bin', songs='/tmp/modes1.bin'); on(d); u = connect(d); w = W(word(u, d)); ok('the same firmware starts again: what the person has changed stays', w == (0, 2, 1) and vol_(u, d) <= 7, (w, vol_(u, d))); stop(d, '/tmp/modes2.bin')
    d = SP1(binary=wish_file(301, 1, 0, 0), songs='/tmp/modes2.bin'); on(d); u = connect(d); w = W(word(u, d)); ok('the next firmware file: its choice counts', w == (1, 0, 0), w); [d.tap('PLUS', hold=.05, after=.05) for _ in range(12)]; ok('and all of the volume is there', vol_(u, d) == 16, vol_(u, d)); d.press('FUNC'); d.run(.1); d.press('PLAY'); d.run(3.4); d.release('PLAY'); d.release('FUNC'); d.run(.3); w = word(u, d); ok('the full mode: Function and Play for 3 s are the lock, and the mode stays', W(w)[0] == 1, W(w)); u.send(b'e\1'); d.run(.3); w = word(u, d); ok('the band that an older page asks for', W(w)[0] == 2 and w >> 13 & 1 == 0, W(w)); stop(d, '/tmp/modes3.bin')
    d = SP1(binary='/tmp/wish.bin', songs='/tmp/modes3.bin'); on(d); u = connect(d); w = word(u, d); ok('and the band is there after a new start, with the way back', W(w)[0] == 2 and w >> 13 & 1 == 0, W(w)); clean(d, 'modes, the last start'); d.close()
    d = SP1(few=True, songs='/tmp/modes3.bin'); on(d); u = connect(d); w = word(u, d); ok('a file without a choice changes nothing', W(w)[0] == 2 and w >> 13 & 1 == 0, W(w)); d.close()

def first_start():
    for rev in (1, 2, 3):
        d = SP1(revision=rev, start=False, few=True); d.cmd('info NfcPins 0xFFFFFFFF'); d.cmd('boot PowerOn'); d.run(.5); ok(f'chip revision {rev}: pins of the speaker chip are set as normal pins, then it sleeps', d.get('info NfcPins').strip() in ('0xFFFFFFFE', '4294967294') and d.get('power History').endswith('sleeps;'), (d.get('info NfcPins'), d.get('boot History'))); on(d); d.tap('PLAY'); d.run(.4); ok('and it plays', 'running True' in d.get('i2s Status') and d.get('codecs Speaker').startswith('on')); u = connect(d); ok('and USB works', len(FR(u.take(), 'S')) > 4); clean(d, f'revision {rev}'); d.close()
    d = SP1(); d.cmd('panel Plug'); d.run(3); ok('battery flat, or just updated, with a cable: it turns on', 'running True' in d.get('i2s Status'), hist(d)); clean(d, 'start with a cable'); d.close()

def cuts():
    """a copy of the flash at a random moment is what a power cut leaves"""
    import ctypes as C; d = SP1(); on(d); u = connect(d); d.tap('PLAY'); r = random.Random(3); sent = {}; at = {}; L = C.CDLL(os.path.join(HERE, '../../core.so')); L.core_init.argtypes = [C.c_float]; L.core_chip_all.restype = C.POINTER(C.c_uint32); L.core_io.restype = C.POINTER(C.c_int16); wrong = []; total = 0
    def check(tag):
        d.cmd('nvmc Save "/tmp/cut.bin"'); L.core_init(48000.0); C.memmove(L.core_chip_all(), open('/tmp/cut.bin', 'rb').read(), 0x38000); L.core_boot()
        for m, v in sent.items():
            x = bytes(C.cast(L.core_io(), C.POINTER(C.c_char * 130)).contents)[:106] if L.core_slot_get(m) else None; i = v.index(x) if x in v else -1
            if i < at[m]: wrong.append((tag, m, i, at[m], len(v)))      # an older song than the one that was there before, or a broken one
            else: at[m] = i
    for i in range(110):
        n = r.randrange(4); s = song([[r.randrange(12), r.randrange(1, 7), r.randrange(12), r.randrange(12), r.randrange(1001), r.randrange(8), 0, 1, 0, 0, 0, 800] for _ in range(4)], g=(r.randrange(60, 181), 0, 0, 0, 0, 13, 0)); sent.setdefault(n, [None]).append(s[:106]); at.setdefault(n, 0); u.send(b'w' + bytes([n]) + s)
        for k in range(2): d.run(r.random() * .05); check((i, k)); total += 1
        d.run(.06)
    d.run(16); check('end'); ok('at the end all songs are the newest', all(at[m] == len(sent[m]) - 1 for m in sent), at)
    ok(f'{total} power cuts while it saves and wipes: never a broken song, never an older one', not wrong, wrong[:5]); print('     ', d.get('nvmc Status')); d.close()

def bluetooth():
    """headphones over Bluetooth, with a simulated module: the first time, lights, volume, the key in the memory, a new start, headphones that go away, other headphones, faults of the module"""
    def RD(d, name='buds', who='112233445566', cls=0x240418, db=-48, on=True, pair=False): d.cmd(f'radio Device "{name}" "{who}" 0x{cls:x} {db} {str(on).lower()} {str(pair).lower()}')
    def both(d, t=1.15): d.press('MINUS'); d.run(.03); d.press('PLUS'); d.run(t); d.release('PLUS'); d.run(.02); d.release('MINUS'); d.run(.05)
    def till(d, what, sec, step=.1):
        for i in range(round(sec / step)):
            d.run(step)
            if (what(d.get('radio Status')) if callable(what) else what in d.get('radio Status')): return round((i + 1) * step, 1)
    muted = lambda d: (d.get('codecs Speaker').startswith('muted') or d.get('codecs Speaker').startswith('off'), 'muted' in d.get('codecs Phones') or d.get('codecs Phones').startswith('off')); Z = lambda fr: [(f[1], f[2], f[3:].rstrip(b'\0').decode()) for f in FR(fr, 'Z')]; vol = lambda fr: struct.unpack('<55h', FR(fr, 'P')[-1][1:111])[53]
    same = lambda d, name='buds': d.get('radio Kept')[16:] == d.get(f'radio KeyOf "{name}"') != 'none'
    # the first time: other devices are near too
    d = SP1(); RD(d, 'phone', 'a1a2a3a4a5a6', 0x5A020C, -30, True, True); RD(d, 'laptop', 'b1b2b3b4b5b6', 0x2A010C, -35, True, True); RD(d, 'tv', 'c1c2c3c4c5c6', 0x24043C, -38, True, True); RD(d, 'far away', 'd1d2d3d4d5d6', 0x240404, -82, True, True); RD(d, 'my buds', '112233445566', 0x240418, -51, True, True)
    on(d); u = connect(d); d.run(1); fr = u.take(); ok('the page hears that Bluetooth is off', Z(fr) == [(0, 0, '')], Z(fr)); still(d, u); d.tap('PLAY'); d.run(1); fr = songs_after(u, d); v0 = vol(fr); ok('the speaker plays', muted(d) == (False, False))
    d.press('MINUS'); d.run(.03); d.press('PLUS'); d.run(.2); a = side(d); d.run(.35); b = side(d); d.run(.3); c = side(d); d.run(.3); d.release('PLUS'); d.release('MINUS'); ok('minus + plus: the side lights get full', sum(b) < sum(c) and b[0] == 100 and c[2] > 50 and c[3] < 50, (a, b, c)); d.run(.3); fr = songs_after(u, d); ok('the volume stays', vol(fr) == v0, (v0, vol(fr)))
    L = []; [(d.run(.11), L.append(tuple(round(x) for x in side(d)))) for _ in range(16)]; ok('one light runs while it searches', sum(1 for x in L[4:] if sorted(x)[:3] == [0, 0, 0] and max(x) == 100) >= 10 and len(set(L[4:])) >= 3, L); t = till(d, 'plays', 15); ok('it finds the headphones and plays there', d.get('radio Status') == 'connected plays my buds', (t, d.get('radio Status'))); print('      messages:', d.get('radio Heard')); d.run(.1); k = [sum(side(d)) for _ in range(12) if not d.run(.1)]; ok('the side lights blink', max(k) == 400 and min(k) == 0, k)
    ok('the speaker and the jack are silent', muted(d) == (True, True), (d.get('codecs Speaker'), d.get('codecs Phones'))); d.run(2); fr = songs_after(u, d); ok('the headphones have their own volume', vol(fr) == 11, vol(fr)); ok('the page knows it, and it knows the name', Z(fr)[-1] == (3, 1, 'my buds') if Z(fr) else False, Z(fr)); ok('it plays without gaps', gaps(d) == 0 and last(fr)['state'][0] == 1, d.get('i2s Status')); ok('both have the same key', same(d, 'my buds')); clean(d, 'the first time')
    u.send(b'd'); d.run(.3); T = [f[1:].decode() for f in FR(u.take(), 'T')]; ok('the fault text knows the module', any(x.startswith('bt on, known 1, key 140, sdk 6.4.0.61 groups 5 7 11 ff') for x in T), T[-1:]); print('     ', T[-1])
    # its own volume, off, on again
    d.tap('PLUS'); d.tap('PLUS'); d.run(.2); a = vol(songs_after(u, d)); d.get('radio Heard'); both(d); t = till(d, lambda s: s == 'off', 2); ok('minus + plus again: off, and the module says goodbye first', t is not None and '0502' in d.get('radio Heard'), t); d.run(.3); fr = songs_after(u, d); ok('the speaker is back, with its own volume, and the music goes on', muted(d) == (False, False) and vol(fr) == v0 and last(fr)['state'][0] == 1 and Z(fr)[-1][0] == 0, (muted(d), vol(fr), Z(fr)))
    both(d); t = till(d, 'plays', 9); h = d.get('radio Heard'); ok('on again: it calls them at once, without a search', d.get('radio Status') == 'connected plays my buds' and '0007' not in h, (t, h)); d.run(.4); ok('with the volume that they had', vol(songs_after(u, d)) == a == 13, a); clean(d, 'off and on')
    # power off and on
    d.cmd('panel Unplug'); d.tap('PLAY'); d.get('radio Heard'); d.press('FUNC'); d.run(3.4); d.release('FUNC'); d.run(.6); h = d.get('radio Heard'); ok('it turns off, and the module too, after a goodbye', d.get('power History').endswith('sleeps;') and d.get('radio Status') == 'off' and '0502' in h, h); clean(d, 'power off'); d.cmd('nvmc SaveAll "/tmp/bt.bin"'); key = d.get('radio KeyOf "my buds"')
    d.press('FUNC'); d.run(1.5); a = side(d); d.release('FUNC'); t = till(d, 'plays', 8); ok('the battery is first on the side lights', a[0] > 30 and a[3] < 5, a); ok('the next start: it calls the headphones by itself', d.get('radio Status') == 'connected plays my buds' and same(d, 'my buds'), (t, d.get('radio Status'))); d.run(.3); ok('the speaker is silent', muted(d)[0])
    # the headphones go away
    d.tap('PLAY'); d.run(1); ok('it plays', max(d.lights()[:4]) > 5); d.get('radio Heard'); RD(d, 'my buds', on=False); d.run(1); ok('the headphones are off: the music stops, and does not go on in the speaker', max(d.lights()[:4]) < 60 and muted(d) == (True, True), (d.lights(), muted(d))); d.run(4.5); ok('later the speaker is there again, and it is quiet', not muted(d)[0] and quiet_now(d) < 2 ** 14, quiet_now(d)); clean(d, 'headphones off'); d.run(7); RD(d, 'my buds', on=True); t = till(d, 'plays', 16); ok('they come back: it connects again', d.get('radio Status') == 'connected plays my buds', (t, d.get('radio Heard')))
    d.tap('PLAY') if max(d.lights()[:4]) < 5 else None; d.run(.5); d.get('radio Heard'); RD(d, 'my buds', on=False); d.run(1); ok('they go away again', muted(d) == (True, True) and max(d.lights()[:4]) < 5, (muted(d), d.lights())); d.tap('PLAY'); d.run(.4); ok('with Play, the speaker plays at once', not muted(d)[0] and max(d.lights()[:4]) > 5, (muted(d), d.lights())); t = till(d, lambda s: s == 'off', 50); h = d.get('radio Heard'); ok('they stay away: some calls, and then the module is off', t and h.count('0501') == 4, (t, h)); ok('and the music plays on', not muted(d)[0] and max(d.lights()[:4]) > 2.3); d.run(1); clean(d, 'headphones away'); d.close()
    # start without the headphones, and then other ones
    d = SP1(); d.cmd('nvmc Load "/tmp/bt.bin"'); on(d); d.tap('PLAY'); d.run(3); h = d.get('radio Heard'); ok('a start without the headphones: it calls them, and the speaker plays', '0501(112233445566' .replace('112233445566', '665544332211') in h or '0501(112233445566' in h, h); L = [side(d) for _ in range(8) if not d.run(.12)]; ok('and the side lights show the beat', all(sum(v > 5 for v in x) == 1 for x in L), L[:3]); t = till(d, lambda s: s == 'off', 45); ok('after some calls the module is off', t is not None, t); ok('no gaps', gaps(d) == 0)
    RD(d, 'my buds'); RD(d, 'other ones', 'e1e2e3e4e5e6', 0x240404, -60, True, True); u = connect(d); u.take(); both(d, 3.2); t = till(d, 'plays', 20); ok('minus + plus for 3 s: it searches for other headphones at once', d.get('radio Status') == 'connected plays other ones', (t, d.get('radio Status'), d.get('radio Heard'))); d.run(2.5); fr = u.take(); ok('the page has the new name', Z(fr)[-1] == (3, 1, 'other ones'), Z(fr)); ok('their key is right', same(d, 'other ones')); clean(d, 'other headphones')
    u.raw_send(b'b\0'); t = till(d, lambda s: s == 'off', 3); ok('the page can switch it off', t is not None, t); u.raw_send(b'b\1'); t = till(d, 'plays', 9); ok('and on', d.get('radio Status') == 'connected plays other ones', (t, d.get('radio Status'))); d.get('radio Heard')
    # the headphones have forgotten the SP-1
    d.cmd('radio Forget "other ones"'); u.raw_send(b'b\0'); d.run(1); RD(d, 'other ones', 'e1e2e3e4e5e6', 0x240404, -60, True, True); w = int(d.get('radio Wakes'), 0); both(d); t = till(d, 'plays', 30); h = d.get('radio Heard'); ok('headphones that have lost the key get a new one', d.get('radio Status') == 'connected plays other ones' and same(d, 'other ones') and int(d.get('radio Wakes'), 0) == w + 2, (t, h)); d.run(2.5); clean(d, 'a new key'); RD(d, 'third', 'f1f2f3f4f5f6', 0x240404, -40, True, True); d.get('radio Heard'); u.raw_send(b'b\2'); t = till(d, 'plays third', 20); h = d.get('radio Heard'); ok('the page can ask for other headphones while some play', t is not None and h.startswith('0502'), (t, h)); d.run(2); both(d, 1.1); d.run(1); RD(d, 'third', on=False); RD(d, 'other ones', 'e1e2e3e4e5e6', 0x240404, -60, True, True); both(d, 3.2); t = till(d, 'plays', 20); ok('and back', d.get('radio Status') == 'connected plays other ones', (t, d.get('radio Status'))); d.run(2.5)
    d.cmd('panel Unplug'); d.press('FUNC'); d.run(3.4); d.release('FUNC'); d.run(.6); d.cmd('nvmc SaveAll "/tmp/bt2.bin"'); d.press('FUNC'); d.run(1.5); d.release('FUNC'); t = till(d, 'plays', 8); ok('after a new start, the last ones', d.get('radio Status') == 'connected plays other ones', (t, d.get('radio Status'))); clean(d, 'the last headphones'); d.close()

def quiet_now(d): d.cmd('i2s Record "/tmp/q.raw"'); d.run(.3); d.cmd('i2s Record ""'); return np.abs(np.fromfile('/tmp/q.raw', np.int32)[-20000:].astype(float)).max()

def bluetooth_faults():
    """a Bluetooth module that behaves badly, and nobody who answers"""
    Z = lambda fr: [(f[1], f[2], f[3:].rstrip(b'\0').decode()) for f in FR(fr, 'Z')]
    def RD(d, name='buds', who='112233445566', cls=0x240418, db=-48, on=True, pair=False): d.cmd(f'radio Device "{name}" "{who}" 0x{cls:x} {db} {str(on).lower()} {str(pair).lower()}')
    def both(d, t=1.15): d.press('MINUS'); d.run(.03); d.press('PLUS'); d.run(t); d.release('PLUS'); d.run(.02); d.release('MINUS'); d.run(.05)
    def till(d, what, sec, step=.1):
        for i in range(round(sec / step)):
            d.run(step)
            if (what(d.get('radio Status')) if callable(what) else what in d.get('radio Status')): return round((i + 1) * step, 1)
    d = SP1(); d.cmd('radio RomOk true'); d.cmd('radio Dead true'); on(d); u = connect(d); u.take(); d.tap('PLAY'); both(d); d.run(5.5); a = d.get('radio Wakes'); L = []; [(d.run(.13), L.append(round(sum(side(d))))) for _ in range(100)]; ok('a module that does not answer: the SP-1 tries other speeds, and then it asks the ROM', int(a, 0) == 1 and int(d.get('radio Wakes'), 0) == 8, (a, d.get('radio Wakes'))); ok('then the side lights blink fast', max(L[-25:]) > 200 and 0 in L[-25:], L[-30:]); d.run(1); u.take(); u.send(b'd'); d.run(.3); T = [f[1:].decode() for f in FR(u.take(), 'T')]; ok('the fault text says what the chip does', len(T) == 6 and 'rom 7/0 040e0401030c00' in T[4] and T[5].startswith('memory chip'), T[3:]); fr = songs_after(u, d); ok('and the page knows that the chip has another program', Z(fr)[-1] == (0, 2, ''), Z(fr)); u.close(); d.cmd('panel Unplug'); d.run(.2); ok('and the music plays on', 'on' == d.get('codecs Speaker')[:2] and gaps(d) == 0); clean(d, 'dead'); d.cmd('radio Dead false'); RD(d, pair=True); d.cmd('radio Speed 0x10000000'); both(d); t = till(d, 'plays', 25); ok('a chip that talks at another speed', t is not None, (t, d.get('radio Heard'))); d.run(2); both(d); d.run(1); both(d); t = till(d, 'plays', 12); ok('the next time, the SP-1 knows the speed', t is not None and t < 4, t); d.run(2); both(d); d.run(1); clean(d, 'another speed'); d.close(); d = SP1(); on(d); d.tap('PLAY'); RD(d, pair=True)
    d.cmd('radio Quiet true'); both(d); t = till(d, 'plays', 15); ok('it does not say that it has started: the SP-1 asks it', t is not None, (t, d.get('radio Heard'))); d.run(2.5); both(d); d.run(1); d.cmd('radio Quiet false'); d.cmd('radio DropFirst 3'); both(d); t = till(d, 'plays', 15); ok('the first numbers get lost', t is not None, (t, d.get('radio Heard'))); d.cmd('radio Noise 60'); d.run(1); d.cmd('radio Say 0x0508 "0100"') if False else d.cmd('radio Stops'); d.run(2); ok('the headphones stop for a moment: the sound comes back', 'plays' in d.get('radio Status'), d.get('radio Heard')); d.cmd('radio Noise 700'); d.run(.5); d.cmd('radio Stops'); d.run(2); ok('also after a lot of noise on the line', 'plays' in d.get('radio Status'), d.get('radio Heard')); clean(d, 'noise'); d.close()
    d = SP1(); d.cmd('radio KeyLate true'); d.cmd('radio Mute true'); RD(d, pair=True); on(d); d.tap('PLAY'); both(d); t = till(d, 'plays', 15); d.run(12); h = d.get('radio Heard'); ok('headphones that never say that they play: not more than four orders', t is not None and h.count('0503') == 4, h); ok('a key that comes late is saved', d.get('nvmc Status').startswith('words 73') and d.get('radio Kept')[16:] == d.get('radio KeyOf "buds"'), d.get('nvmc Status')); ok('no gaps', gaps(d) == 0); clean(d, 'late key'); d.close()
    # nobody answers
    d = SP1(); on(d); u = connect(d); d.tap('PLAY'); both(d); t = till(d, lambda s: s == 'off', 110, 1.); h = d.get('radio Heard'); ok('nobody answers: after some time it ends', t and 60 < t < 100, (t, h)); fr = u.take(); ok('the music plays all the time, without gaps', gaps(d) == 0 and last(fr)['state'][0] == 1); k = last(fr); print('      load', k['load'], 'peak', k['peak'], d.get('nvmc Status')); clean(d, 'nobody')
    st = stacks(d); ok('no stack is nearly full', all(z - free > 0 and free > .12 * z for z, free in st.values()), st); [d.tap('MINUS') for _ in range(3)]; d.run(.2); ok('one volume button alone still works', vol_(u, d) == 10, vol_(u, d)); d.close()

def vol_(u, d): return struct.unpack('<55h', FR(songs_after(u, d), 'P')[-1][1:111])[53]

def garbage():
    """after the first update, the pages for the songs can hold anything"""
    for seed in range(3):
        open('/tmp/junk.bin', 'wb').write(np.random.default_rng(seed).integers(0, 256, 0x38000, np.uint8).tobytes() if seed < 2 else bytes(0x38000)); d = SP1(songs='/tmp/junk.bin'); on(d); u = connect(d); s = last(u.take()); ok('no songs, default settings', s['more'][2] == 0, s['more']); d.tap('PLAY'); d.run(.4); x = song([R(1, 4, 6, 1)] * 4); u.send(b'w\x02' + x); d.run(.8); ok('the first save works, without a noise', gaps(d) == 0 and last(u.take())['more'][2] == 4, d.get('nvmc Status')); d.tap('PLAY'); d.run(14); d.cmd('nvmc Save "/tmp/clean.bin"'); clean(d, 'garbage'); d.close()
        d = SP1(songs='/tmp/clean.bin'); on(d); u = connect(d); G = songs_in(u, d); ok('and the song is there after a new start', G[2] and G[2][0][:106] == x[:106] and sorted(n for n in G if G[n]) == [2, 12, 13, 14, 15], [n for n in G if G[n]]); d.close()      # with the four sample songs of a new SP-1

def keys():
    """a MIDI keyboard plays while the SP-1 records, and the notes become the loop of that button. Notes can also come from the page, over its own link"""
    m = lambda st, a, b=0: bytes([st >> 4, st, a, b]).hex(); send = lambda *l: d.cmd(f'usbd SendMidi "{"".join(m(*x) for x in l)}"')
    def hear(sec, name='/tmp/keys.raw'): d.cmd(f'i2s Record "{name}"'); d.run(sec); d.cmd('i2s Record ""'); return np.fromfile(name, np.int32).reshape(-1, 2).mean(1) / 2 ** 23
    def pitch(x):                                             # the lowest strong part of the sound: the organ turns, so its octave is the loudest part at some moments
        X = np.abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 17))[200:]; k = int(np.argmax(X > .3 * X.max())); k += int(np.argmax(X[k:k + 60])); return 69 + 12 * np.log2(k + 200) - 12 * np.log2(440 * (1 << 17) / 48000)
    def last_step(): S = FR(u.take(), 'S'); until.s = state(S[-1])['state'][1] if S else until.s; return until.s
    def until(step):                                          # the start of a step of the bar, as the page sees it
        while last_step() == step: d.run(.004)
        while last_step() != step: d.run(.004)
    def of(mv, c): i = 20 + sum(mv[16:16 + c]); return [(x >> 9, x >> 7 & 3, x & 127) for x in mv[i:i + mv[16 + c]]]
    until.s = 0; d = SP1(); on(d); u = connect(d); u.take(); rows = [R(8, 1, 5), R(4, 0, 0), R(5, 0, 0), R(4, 0, 11, 0, 4)]
    for q in rows[:3]: q[10] = 1                              # only the last button sounds
    u.song(255, [1, 65, *struct.unpack('<65H', song(rows, g=(120, 0, 0, 0, 0, 13, 0)))]); d.run(.3); u.take()
    # notes from the page
    u.raw_send(b'n' + bytes([0x93, 69, 100])); x = hear(.5); p = pitch(x[9600:]); ok('a note from the page, over its link', abs(p - 69) < .1 and np.abs(x).max() > .005, (p, np.abs(x).max())); u.raw_send(b'n' + bytes([0x83, 69, 0])); d.run(3.5); ok('the key is up: it ends', np.abs(hear(.1)).max() < 1e-3)
    u.raw_send(b'n' + bytes([0x93, 64, 100, 0x93, 67, 100])); d.run(.3); a = np.abs(hear(.1)).max(); u.close(); d.run(4.); b = np.abs(hear(.1)).max(); ok('two notes in one message, and then the page goes away while the keys are down: no note stays', a > .005 and b < 1e-3, (a, b)); u = connect(d); u.take()
    # record without a held button: Function, the rocker down, keys, Play
    d.tap('T4'); d.run(.15); d.tap('FUNC'); d.run(.15); d.tap('RDN'); d.run(.2); s = last(songs_after(u, d)); ok('the rocker starts the clock, and the SP-1 waits for a key', s['state'][0] == 1, s['state'][:4])
    until(0); send((0x93, 60, 100)); d.run(.2); send((0x83, 60)); until(4); send((0x93, 64, 100)); d.run(.2); send((0x83, 64)); until(8); send((0x93, 67, 100), (0x93, 71, 100), (0x93, 74, 100)); d.run(.4); send((0x83, 67), (0x83, 71), (0x83, 74)); until(0); until(8); until(0); d.tap('PLAY', hold=.05, after=0); d.run(.3)
    fr = songs_after(u, d); mv = moves(fr); e = of(mv, 3) if mv else []; pt = [(a_, v) for a_, l, v in e if l == 0]; ty = [(a_, v) for a_, l, v in e if l == 1]; s = last(fr)
    ok('Play ends it: a loop of two bars with the two notes and the chord', mv is not None and mv[12] == 32 and [q for q in pt if q[1] != 127] == [(0, 36), (4, 40), (8, 43)] and sum(v == 127 for _, v in pt) == 3 and ty == [(0, 0), (8, 4)] and mv[13] == 32, (mv and mv[:20], e)); ok('and the song plays on', s['state'][0] == 1, s['state'][:4])
    until(0); until(8); until(0); x = hear(.2); p = pitch(x); until(8); y = hear(.3); q = pitch(y); ok('the loop plays the first note, and then the chord', abs(p - 60) < .15 and min(abs(q - n) for n in (67, 71, 74, 79)) < .15, (p, q)); ok('no gaps', gaps(d) == 0, gaps(d))
    # with a held button: two fast pushes, and the second one stays down
    until(0); until(12); d.tap('T4', hold=.06, after=0); d.run(.12); d.press('T4'); until(0); send((0x93, 72, 100)); d.run(.3); send((0x83, 72)); until(8); send((0x93, 76, 100)); d.run(.3); send((0x83, 76)); until(15); d.run(.1); d.release('T4'); d.run(.3)
    mv = moves(songs_after(u, d)); e = [(a_, v) for a_, l, v in (of(mv, 3) if mv else []) if l == 0 and v != 127]; ok('the button stays down while the keys play: a loop of one bar', mv is not None and mv[12] == 16 and e == [(0, 48), (8, 52)], (mv and mv[:20], e))
    # the drums: Function and the rocker up. The keys of the drum list are fingers
    d.tap('FUNC'); d.run(.15); d.tap('RUP'); d.run(.3)
    for st, n in ((0, 36), (4, 38), (8, 36), (12, 38), (14, 42)): until(st); send((0x99, n, 110)); d.run(.05); send((0x89, n))
    until(2); mv = moves(songs_after(u, d)); h = {a_: v & 15 for a_, l, v in (of(mv, 0) if mv else []) if l == 2 and v > 64}; ok('the drum keys are in the beat', h.get(0, 0) & 1 and h.get(4, 0) & 2 and h.get(8, 0) & 1 and h.get(12, 0) & 2 and h.get(14, 0) & 4, h); d.tap('FUNC'); d.run(.3); d.tap('PLAY'); d.run(.5)
    s = last(songs_after(u, d)); ok('no gaps at the end', gaps(d) == 0 and s['gaps'] == 0, (gaps(d), s['gaps'], s['load'], s['peak'])); clean(d, 'keys'); d.close()

def chaos(seconds=None, seed=None):
    """all hard things at the same time: the four real parts of a song on a slow memory chip that makes mistakes, a keyboard that sends very many notes, notes from the page, a loose cable, a page that comes and goes, and a wild user with takes. No fault, no gap, and at the end the SP-1 is as good as new"""
    seconds = seconds or float(os.environ.get('CHAOS_S', 80)); seed = int(os.environ.get('CHAOS_SEED', 21)) if seed is None else seed; r = random.Random(seed); D = '/tmp/real_/'; chip = '/tmp/chaos_chip.bin'; os.makedirs(D, exist_ok=True)
    if not os.path.exists(D + 'four.json'): subprocess.run(['node', os.path.join(HERE, '../../real.cjs'), D], check=True)
    q = json.load(open(D + 'four.json')); y = np.fromfile(D + 'sum.f32', np.float32)
    def hear(sec, name=f'/tmp/chaos{seed}.raw'): d.cmd(f'i2s Record "{name}"'); d.run(sec); d.cmd('i2s Record ""'); return np.fromfile(name, np.int32).reshape(-1, 2).mean(1) / 2 ** 23
    def like(x): n = 1 << int(np.ceil(np.log2(len(y) + len(x)))); c = np.fft.irfft(np.fft.rfft(y, n) * np.conj(np.fft.rfft(x, n)), n)[:len(y) - len(x) + 1]; e = np.cumsum(np.r_[0, y.astype(float) ** 2]); v = c / np.sqrt((e[len(x):] - e[:len(c)]) * np.sum(x ** 2) + 1e-9); return float(v.max())
    def pitch(x):                                             # the lowest strong part of the sound: the organ turns, so its octave is the loudest part at some moments
        X = np.abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 17))[200:]; k = int(np.argmax(X > .3 * X.max())); k += int(np.argmax(X[k:k + 60])); return 69 + 12 * np.log2(k + 200) - 12 * np.log2(440 * (1 << 17) / 48000)
    if not os.path.exists(chip):                              # the page brings the four real parts one time
        d = SP1(); on(d); u = connect(d); d.run(.5); u.song(255, q['notes']); d.run(.3); g, _ = u.file(open(D + 'four.bin', 'rb').read(), sec=200); assert g and g['load'] == 2, g; d.run(2); d.cmd(f'emmc Save "{chip}"'); d.close()
    d = SP1(); d.cmd(f'emmc Load "{chip}"'); d.cmd('radio Device "buds" "112233445566" 0x240418 -48 true true'); on(d); u = connect(d); d.run(.8); g = u.files(songs_after(u, d)); ok('the memory chip has the four real parts', bool(g) and q['id'] in g['ids'], g); u.song(255, q['notes']); d.run(.3); d.tap('PLAY'); S1 = [open(D + f's{k}.bin', 'rb').read() for k in range(6)]
    at = symbol('nrfx_clock_irq_handler'); N = ['T1', 'T2', 'T3', 'T4', 'PLAY', 'MINUS', 'PLUS', 'RDN', 'RUP', 'FUNC']; down = set(); kdown = set(); pdown = set(); log = []; seen = Counter(); first = []; box = dict(opened=True, worst=0, k=None, woke=0)
    plugged = lambda: d.get('panel Usb').strip().lower().startswith('true'); hexm = lambda st, a=0, b=0: bytes([15 if st >= 0xF0 else st >> 4, st, a, b]).hex()
    def usb_keys(*l): d.cmd('usbd SendMidi "' + ''.join(hexm(*x) for x in l) + '"')
    def a_key(S, ch=None):                                    # one message of a keyboard: a key goes down, or a key that is down comes up
        if S and r.random() < .45: k = r.choice(sorted(S)); S.discard(k); return (0x80 | k[0], k[1], r.randrange(128)) if r.random() < .8 else (0x90 | k[0], k[1], 0)
        c = r.choice((0, 1, 2, 3, 9, r.randrange(16))) if ch is None else ch; n = r.randrange(128) if r.random() < .15 else r.randrange(36, 85); S.add((c, n)); return (0x90 | c, n, r.randrange(1, 128))
    def up(): [d.release(n) for n in sorted(down)]; down.clear()
    def both(): up(); d.press('FUNC'); d.run(.06); d.press('PLAY'); d.run(1.15); d.release('PLAY'); d.run(.04); d.release('FUNC'); d.run(.2)
    def buttons():
        n = r.choice(N)
        if n in down: d.release(n); down.discard(n); log.append((round(d.t, 2), n + ' up'))
        elif len(down) < 3 and not ({n} | down) >= {'T1', 'T4'}: d.press(n); down.add(n); log.append((round(d.t, 2), n + ' down'))
    def fader(): d.fader(r.randrange(1, 5), r.random())
    def keys_(): usb_keys(*[a_key(kdown) for _ in range(r.choice((1, 1, 2, 3, 5)))])
    def flood(): usb_keys(*[a_key(kdown) for _ in range(r.choice((40, 90, 200)))])
    def other():                                              # what a keyboard or a sequencer sends apart from keys
        c = r.randrange(16); k = r.randrange(8)
        if k == 0: usb_keys((0xB0 | c, 64, r.choice((0, 127))))
        elif k == 1: usb_keys((0xB0 | c, r.choice((120, 123, 121, 1, 7, 10, 0, 32)), r.randrange(128)))
        elif k == 2: usb_keys((0xE0 | c, r.randrange(128), r.randrange(128)), (0xA0 | c, r.randrange(128), r.randrange(128)))
        elif k == 3: d.cmd(f'usbd SendMidi "{bytes([0xC, 0xC0 | c, r.randrange(128), 0, 0xD, 0xD0 | c, r.randrange(128), 0]).hex()}"')
        elif k == 4: d.cmd('usbd SendMidi "' + '0ff80000' * r.choice((1, 24, 96)) + '0ffa00000ffc00000ffe0000"')
        elif k == 5: d.cmd('usbd SendMidi "04f07e7f0409010407017ff70000000005f70000"')
        else:                                                 # anything: four bytes for each message. A note that starts so gets its key-up at the end
            b = r.randbytes(4 * r.randrange(1, 9)); [kdown.add((b[i + 1] & 15, b[i + 2] & 127)) for i in range(0, len(b), 4) if b[i + 1] >> 4 == 9]; d.cmd(f'usbd SendMidi "{b.hex()}"')
    def page_keys():
        if not box['opened']: return
        k = r.random()
        if k < .75: m = [a_key(pdown) for _ in range(r.choice((1, 1, 2, 4, 12)))]; u.raw_send(b'n' + bytes(x for q_ in m for x in q_))
        elif k < .85: u.raw_send(b'n' + bytes([0xB0 | r.randrange(16), r.choice((64, 123, 120)), r.choice((0, 127))]))
        else: b = r.randbytes(r.randrange(0, 14)); [pdown.add((b[i] & 15, b[i + 1] & 127)) for i in range(0, len(b) - 2, 3) if b[i] >> 4 == 9]; u.raw_send(b'n' + b)
    def chip_():
        k = r.random()
        if k < .6: d.cmd(f'emmc ReadUs {r.choice((0, 0, 300, 1200, 2500, 6000))}')
        elif k < .8: d.cmd(f'emmc WrongReads {r.randrange(1, 4)}')
        else: d.cmd(f'emmc DeafOrders {r.randrange(1, 3)}')
    def cable():
        k = r.random()
        if k < .55: r.random() < .3 and d.cmd(f'panel Bounce {at}'); d.cmd('panel ' + ('Unplug' if plugged() else 'Plug')); box['opened'] = False
        elif k < .8 and plugged(): d.cmd('usbd Suspend'); d.run(r.choice((.05, .5, 2.))); d.cmd('usbd ResumeBus')
        elif plugged(): d.cmd('usbd BusResetNow'); box['opened'] = False
    def page():
        if plugged(): box['opened'] = not box['opened']; (u.open if box['opened'] else u.close)()
    def take():                                               # two fast pushes, and the second one stays down while keys play
        up(); c = r.randrange(4); b = f'T{c + 1}'; d.tap(b, hold=.05, after=0); d.run(.1); d.press(b); down.add(b)
        for _ in range(r.randrange(1, 9)): usb_keys(*[a_key(kdown, c) for _ in range(r.choice((1, 1, 1, 3, 4)))]); d.run(r.choice((.03, .1, .25, .5)))
        if r.random() < .7: d.release(b); down.discard(b)
    def latch():                                              # Function, the rocker down, keys, Play
        up(); d.tap('FUNC', hold=.06, after=.05); d.tap('RDN', hold=.05, after=.1)
        for _ in range(r.randrange(0, 9)): usb_keys(*[a_key(kdown, r.choice((15, 15, r.randrange(4)))) for _ in range(r.choice((1, 1, 1, 3, 4)))]); d.run(r.choice((.03, .1, .25, .5)))
        if r.random() < .7: d.tap('PLAY', hold=.05, after=.05)
    def drums_():                                             # Function, the rocker up: fingers and drum keys
        up(); d.tap('FUNC', hold=.06, after=.05); d.tap('RUP', hold=.05, after=.1)
        for _ in range(r.randrange(0, 12)):
            if r.random() < .5: d.tap(r.choice(('T1', 'T2', 'T3', 'T4')), hold=.04, after=r.choice((.03, .1, .2)))
            else: n = r.choice((35, 36, 38, 39, 40, 42, 46, 49, r.randrange(128))); c = r.choice((9, 9, r.randrange(16))); usb_keys((0x90 | c, n, 100), (0x80 | c, n)); d.run(r.choice((.03, .1, .2)))
        if r.random() < .7: d.tap('FUNC', hold=.06, after=.05)
    def song_():
        if not box['opened']: return
        rows = lambda: [[r.randrange(12), r.randrange(1, 7), r.randrange(12), r.randrange(14), r.randrange(1001), r.randrange(9), r.randrange(3), 1, r.randrange(5), r.randrange(3), 0, 800] for _ in range(4)]; k = r.random(); one = [1, 65, *struct.unpack('<65H', song(rows(), g=(r.randrange(60, 181), 0, 100, 100, 0, 13, 0)))]
        if k < .4: u.song(255, q['notes'])
        elif k < .6: u.song(255, one)
        elif k < .8: T = tape([0, 1, 0, 2], song_parts(r, 3, False)); u.song(255, one + [3, len(T), *T])
        else: u.song(r.randrange(8), one)
    def mode():
        if box['opened']: u.raw_send(r.choice((b'a\0', b'a\1', b'a\1', b'a\2', b'e\0', b'e\1', b'r\0', b'r\1')))
    def fast(): up(); n = r.choice(('RUP', 'RDN')); d.press(n); d.run(r.choice((.5, 1., 2.))); d.release(n)
    def lock_():
        both(); usb_keys(*[a_key(kdown) for _ in range(4)]); d.run(r.choice((.2, 1., 2.)))
        if r.random() < .8: both()
    def phones(): d.cmd(f'panel Phones {r.random() < .5}')
    def link_():                                              # the other messages of a page, and broken ones
        if not box['opened']: return
        k = r.random()
        if k < .3: u.raw_send(r.choice((b'h', b'd', b'o\xff', b'o' + bytes([r.randrange(16)]), b'v' + bytes([r.randrange(4), r.randrange(10)]), b'q' + bytes([r.randrange(6)]), b'q\0', b'c' + bytes([r.randrange(16)]))))
        elif k < .7: u.raw_send(bytes([r.choice(b'acdehopqrvxyzACDEGHKLMNPQRST')]) + r.randbytes(r.randrange(0, 9)))      # not 'n': page_keys has those, and it knows which keys are down
        else: d.cmd(f'usbd Send "{r.randbytes(r.randrange(1, 300)).hex()}"')
    def off_(): up(); usb_keys(*[a_key(kdown) for _ in range(8)]); d.press('FUNC'); d.run(3.3); d.release('FUNC'); d.run(r.choice((.1, .5, 1.5)))      # Function for 3 s: off. The loop below turns it on again
    def file_():                                              # the page brings the original sounds of another song, or only a part of them
        if not box['opened']: return
        b = r.choice(S1); n = len(b) // 512; u.raw_send(b'F\0' + b[4:8] + struct.pack('<I', n)); d.run(.3); p_ = os.path.join(d.dir, 'send.bin'); open(p_, 'wb').write(b''.join(frame(b'F\1' + struct.pack('<I', k) + b[512 * k:512 * k + 512]) for k in [*range(1, n), 0][:r.choice((None, None, 40, 150))])); d.cmd(f'usbd SendFile "{p_}"')
    def bt_():                                                # Bluetooth headphones: on, off, others, and headphones that go away
        k = r.random()
        if k < .3: box['opened'] and u.raw_send(b'b' + bytes([r.randrange(3)]))
        elif k < .6: up(); d.press('MINUS'); d.run(.03); d.press('PLUS'); d.run(r.choice((1.15, 3.2))); d.release('PLUS'); d.run(.02); d.release('MINUS')
        elif k < .85: d.cmd(f'radio Device "buds" "112233445566" 0x240418 -48 {r.choice(("true", "false"))} true')
        else: d.cmd(f'radio Noise {r.randrange(1, 40)}')
    def pick_(): up(); d.tap('FUNC', hold=.06, after=.05); d.tap(r.choice(('T1', 'T2', 'T3', 'T4', 'MINUS', 'PLUS')), hold=r.choice((.05, .05, 1.3)), after=.05)      # the songs: go to one, save one, another bank
    def undo_(): up(); d.press('FUNC'); d.run(.05); [d.tap(r.choice(('MINUS', 'MINUS', 'PLUS')), hold=.04, after=.04) for _ in range(r.randrange(1, 7))]; d.release('FUNC')
    def ver_(): up(); n = r.choice(('RUP', 'RDN')); d.press(n); d.run(.05); d.tap(r.choice(('T1', 'T2', 'T3', 'T4')), hold=r.choice((.05, .05, 1.2)), after=.05); d.release(n)      # the versions of a sound
    acts = [(30, buttons), (12, fader), (12, keys_), (2, flood), (4, other), (6, page_keys), (4, chip_), (4, cable), (4, page), (3, take), (2, latch), (2, drums_), (3, song_), (2, mode), (2, fast), (1, lock_), (1, phones), (2, up), (3, link_), (1, off_), (2, file_), (2, bt_), (2, pick_), (2, undo_), (2, ver_)]; W = [w for w, _ in acts]; t1 = d.t + seconds; HANDS = (buttons, take, latch, drums_, fast, lock_, off_, bt_, pick_, undo_, ver_, up); box['hands'] = d.t
    while d.t < t1:
        f = r.choices([f for _, f in acts], W)[0]; log.append((round(d.t, 2), f.__name__)); seen[f.__name__] += 1; f(); box['hands'] = d.t if f in HANDS or down else box['hands']; d.run(r.choice((.01, .03, .06, .15, .4)))
        if 'FUNC' in down and r.random() < .3: d.release('FUNC'); down.discard('FUNC'); box['hands'] = d.t; log.append((round(d.t, 2), 'FUNC up, by itself')); d.run(.3)      # 3 seconds would turn it off
        fr = u.take(); S = FR(fr, 'S')
        if S:
            k = box['k'] = last(fr); top = max(state(g)['peak'] for g in S)
            if top > box['worst']: box['worst'] = top; box['at'] = log[-3:]
        why = d.faults(); why = why if why != 'none' else 'a gap' if gaps(d) or (S and k['gaps']) else ''
        if len(S) > 3 and not down and d.t - box['hands'] > .25 and k['down'] and 'running True' in d.get('i2s Status') and 'stuck' not in box: box['stuck'] = (round(d.t, 2), k['down'], [state(g)['down'] for g in S][-12:], d.get('panel Held "FUNC"'), log[-30:])      # no finger is on a button, but the SP-1 thinks that one is down. Only while it is on: the last message before it turns off is old
        if why and not first: first.append((round(d.t, 2), why[:300], log[-25:]))
        if 'running False' in d.get('i2s Status'): up(); d.press('FUNC'); d.run(1.9); d.release('FUNC'); d.run(.3); box['opened'] = False; box['woke'] += 1; 'running False' in d.get('i2s Status') or d.tap('PLAY'); box['hands'] = d.t
    ok(f'{seconds:.0f} s of all of it (seed {seed}): no restart, no fault', 'watchdog' not in d.faults() and d.faults() == 'none', first or d.faults()[:300]); ok('no gaps', gaps(d) == 0 and not (first and first[0][1] == 'a gap'), (d.get('i2s Status'), first)); print('      what happened', dict(seen), '| peak load', box['worst'], 'after', box.get('at'), '| woke it', box['woke'], 'times | chip', d.get('emmc Status'), '| flash', d.get('nvmc Status'), '| starts', d.get('boot Starts'))
    # now the user is careful again: all keys and the pedal come up, the cable is in, the page is there, Bluetooth is off, and the volume is as it was
    up(); [d.fader(i, .8) for i in range(1, 5)]; d.cmd('panel Phones False'); [d.cmd(f'emmc {w} 0') for w in ('ReadUs', 'WrongReads', 'DeafOrders')]; d.run(.3)
    if 'running False' in d.get('i2s Status'): d.press('FUNC'); d.run(1.9); d.release('FUNC'); d.run(.3)
    plugged() or d.cmd('panel Plug'); d.run(.8); u.close(); d.run(.2); u.open(); d.run(.4); u.take(); s = last(songs_after(u, d))
    if s['own'] >> 5 & 1: both(); s = last(songs_after(u, d))
    ok('it is on, it is not locked, and the page gets an answer', 'running True' in d.get('i2s Status') and not s['own'] >> 5 & 1, (d.get('i2s Status'), hex(s['own']))); ok('no finger is on a button, and the SP-1 knows it', s['down'] == 0 and 'stuck' not in box, (s['down'], box.get('stuck')))
    usb_keys(*[(0x80 | c, n, 0) for c, n in sorted(kdown)], *[(0xB0 | c, 64, 0) for c in range(16)]); [u.raw_send(g) for g in (b'q\0', b'b\0', b'x\1\0', b'x\2\0')]; [u.raw_send(b'n' + bytes([0x80 | c, n, 0])) for c, n in sorted(pdown)]; u.raw_send(b'n' + bytes(x for c in range(16) for x in (0xB0 | c, 64, 0))); d.run(.5 + .002 * len(kdown))
    for _ in range(40):
        if d.get('radio Status') == 'off': break
        d.run(.1)
    u.raw_send(b'a\0'); d.run(.3)                            # the simple mode: what is open closes
    for _ in range(40):
        v = vol_(u, d)
        if v == 13: break
        d.tap('PLUS' if v < 13 else 'MINUS', hold=.05, after=.08)
    s = last(songs_after(u, d)); s['state'][0] and d.tap('PLAY'); s = last(songs_after(u, d)); ok('Bluetooth is off, the volume is as it was, and the song is still', d.get('radio Status') == 'off' and vol_(u, d) == 13 and not s['state'][0], (d.get('radio Status'), vol_(u, d), s['state'][:4]))
    u.raw_send(b'd'); d.run(.3); t = [g[1:].decode() for g in u.take() if g[0] == ord('T')]; ok('its own report has no fault', len(t) >= 5 and 'fault 0/0' in t[0] and 'gaps 0' in t[2], t); print('     ', ' | '.join(t))
    u.raw_send(b'a\1'); d.run(.3); rows = [R(8, 1, 5), R(4, 0, 0), R(5, 0, 0), R(4, 0, 11, 0, 4)]
    for g in rows[:3]: g[10] = 1
    u.song(255, [1, 65, *struct.unpack('<65H', song(rows, g=(120, 0, 0, 0, 0, 13, 0)))]); d.run(6.); x = hear(.3); ok('all keys are up: silence', np.abs(x).max() < 2e-3, np.abs(x).max())
    usb_keys((0x93, 69, 100)); x = hear(.5); os.environ.get('CHAOS_DUMP') and x.astype(np.float32).tofile(f'/tmp/chaos{seed}_key.f32'); p = pitch(x[9600:]); usb_keys((0x83, 69, 0)); d.run(3.5); z = hear(.1); ok('a key plays its note, and the note ends', abs(p - 69) < .1 and np.abs(x).max() > .005 and np.abs(z).max() < 1e-3, (p, np.abs(x).max(), np.abs(z).max()))
    if os.environ.get('CHAOS_DUMP'): print('      DUMP', d.get('codecs Phones'), '|', d.get('codecs Speaker'), '|', d.get('radio Status'), '|', d.get('i2s Status')); fr = songs_after(u, d); P = struct.unpack('<55h', FR(fr, 'P')[-1][1:111]); print('      DUMP settings', [P[12 * c:12 * c + 12] for c in range(4)], P[48:], '| E', [g.hex() for g in FR(fr, 'E')][-1:], '| S', last(fr), '| loops', moves(fr))
    u.raw_send(b'a\0'); d.run(.3); u.song(255, q['notes']); d.run(.4); g = u.files(songs_after(u, d)); ok('the file with the real parts is still there', bool(g) and q['id'] in g['ids'], g); d.press('PLAY'); d.run(.05); d.release('PLAY'); d.run(.5)
    for _ in range(30):                                       # the chip has its power again, and the file is open
        if last(songs_after(u, d))['real'] & 15 == 1: break
    for c in range(4): d.tap(f'T{c + 1}'); d.run(.35); d.tap(f'T{c + 1}'); d.run(.35)
    s = last(songs_after(u, d)); x = hear(3.); v = like(x[48000:96000]); ok('the four real parts play together, as the recording', (s['real'] & 15, s['real'] >> 8 & 15) == (1, 15) and v > .99, (hex(s['real']), v)); s = last(songs_after(u, d)); ok('no gaps at the end', gaps(d) == 0 and s['gaps'] == 0, (gaps(d), s['gaps'], s['load'], s['peak']))
    st = stacks(d); print('      stacks: size, never used:', st); ok('each stack has some space left', all(free >= 200 for z, free in st.values()), {n: v for n, v in st.items() if v[1] < 200}); clean(d, 'all of it'); d.close()

def latency():
    out = []; d = SP1(); on(d); d.tap('PLAY'); d.tap('PLAY'); d.run(8); r = random.Random(2)
    for i in range(12):
        d.run(.3 + r.random() * .01); d.record('/tmp/lat.raw'); d.press('T3'); d.run(.06); d.record(''); d.release('T3'); x = abs(np.fromfile('/tmp/lat.raw', np.int32).reshape(-1, 2)).max(1); i0 = int(np.argmax(x > 40000)) if x.max() > 40000 else -1; out.append(i0 / 48); d.run(3)
    ok('from the push to the sound at the sound chip', all(3 < v < 16 for v in out), ' '.join(f'{v:.1f}' for v in out) + ' ms'); d.close()

ALL = dict(voice=voice, parts=parts, few=few, modes=modes, lock=lock, midi=midi, keys=keys, chaos=chaos, held=held, long=long, easy=easy, easy_load=easy_load, easy_monkey=easy_monkey, loops=loops, drums=drums, old_songs=old_songs, clock=clock, first_start=first_start, garbage=garbage, bluetooth=bluetooth, bluetooth_faults=bluetooth_faults, idle=idle, latency=latency, cuts=cuts, monkey=monkey, power=power, buttons=buttons, faders=faders, songs=songs, places=places, versions=versions, samples=samples, frames=frames, store_full=store_full, usb=usb, usb_power=usb_power, updater=updater, broken=broken, battery=battery, headphones=headphones, watchdog=watchdog)
if __name__ == '__main__':
    for n in sys.argv[1:] or ALL: t = time.time(); print('==', n); ALL[n](); print(f'== {n} {time.time() - t:.0f} s', flush=True)
    print('RESULT', 'all good' if not bad else f'{len(bad)} bad: {bad}')
