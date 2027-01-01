"""One core, and everything that can come from outside, in a random order: buttons, faders, MIDI, songs as numbers (good ones, changed ones, nonsense),
places, saves, power off with a memory that holds anything, and the file with original sounds. The sound must always be numbers, and never too loud.
This test finds the most when the compiler checks the memory and the arithmetic of core.c. Build the library for that, and run the test with it:
  gcc -O1 -g -fsanitize=address,undefined,float-cast-overflow -fno-sanitize=shift-base -shared -fPIC -o test/core.so core/core.c
  LD_PRELOAD=$(gcc -print-file-name=libasan.so) ASAN_OPTIONS=detect_leaks=0 python3 wild.py [seed] [actions]
(core.c shifts negative numbers on purpose, so that check is off.) ../build.sh makes the normal library again."""
import sys, random, json, struct, os, subprocess, ctypes as ct, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from h import *
seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1; N = int(sys.argv[2]) if len(sys.argv) > 2 else 30000; r = random.Random(seed)
def piece(kind, d): return [kind, len(d)] + [int(x) & 65535 for x in d]
def part(ev, own=(0, 0, 0, 0)):
    ln = [0] * 16; e = []; cnt = []
    for c in range(4):
        l = sorted(ev[c]) if c < len(ev) else []; cnt.append(len(l))
        for st, k, v in l: ln[c * 4 + k] = 128; e.append(st << 9 | k << 7 | v)
    return [15 + len(e), *own] + [ln[2 * i] | ln[2 * i + 1] << 8 for i in range(8)] + [cnt[0] | cnt[1] << 8, cnt[2] | cnt[3] << 8] + e
def tape(parts, row): return [0x5354, len(row)] + row + [v for q in parts for v in q]
R16 = lambda: r.randrange(65536)
def rand_set():
    k = r.random(); p = []
    for c in range(4): p += [r.randrange(12), r.randrange(1, 7), r.randrange(12), r.randrange(14), r.randrange(1001), r.randrange(9) if k < .8 else r.randrange(20), r.randrange(3), 1, r.randrange(5), r.randrange(3), r.randrange(4), r.randrange(1001)] if k < .9 else [R16() for _ in range(12)]
    g = [r.randrange(60, 181), r.randrange(1001), r.randrange(1001), r.randrange(1001), r.randrange(-12, 13), r.randrange(17), r.randrange(2)] if k < .9 else [R16() for _ in range(7)]
    return p + g + [R16(), R16()] + [R16() for _ in range(4)] + [R16() if r.random() < .3 else 0 for _ in range(4)]
def rand_loops():
    ln = [r.choice([0, 0, 4, 8, 16, 32, 64, 128, r.randrange(256)]) for _ in range(16)]; cnt = [r.randrange(0, 30) for _ in range(4)]; e = []
    for c in range(4): e += sorted(r.randrange(128) << 9 | r.randrange(4) << 7 | r.randrange(128) for _ in range(cnt[c]))
    return ln + cnt + e
def rand_part(): return part([[(r.randrange(128), r.randrange(4), r.randrange(128)) for _ in range(r.randrange(0, 40))] for _ in range(4)], [R16() if r.random() < .3 else 0 for _ in range(4)])
def rand_row():
    n = r.randrange(1, 6); return tape([rand_part() for _ in range(n)], [r.randrange(n) for _ in range(r.randrange(1, 12))])
def rand_song():
    o = piece(1, rand_set())
    if r.random() < .4: o += piece(2, rand_loops())
    if r.random() < .4: o += piece(3, rand_row())
    for _ in range(r.choice([0, 0, 0, 1, 2])): o += piece(4, [r.randrange(4) | r.randrange(2) << 8, r.randrange(9)] + [R16() for _ in range(r.choice([0, 0, 8, 26, 60]))])
    if r.random() < .2: o += piece(5, [r.randrange(1, 9000)])
    if r.random() < .2: o += piece(6, [R16() for _ in range(r.randrange(0, 30))])
    for _ in range(r.choice([0, 0, 0, 1, 3])): o += piece(7, [r.randrange(8)] + [R16() for _ in range(12)])
    if r.random() < .15: o += piece(11, [R16() for _ in range(r.randrange(0, 8))])
    if r.random() < .15: o += piece(r.randrange(32, 40), [R16() for _ in range(r.randrange(0, 50))])
    return o
def rand_add():                                   # pieces without settings: they change the present song
    k = r.random()
    if k < .3: return piece(8, [x for _ in range(r.randrange(1, 8)) for x in (r.randrange(60), R16() if r.random() < .3 else r.randrange(1001))])
    if k < .5: return piece(4, [r.randrange(4) | r.randrange(2) << 8, r.randrange(9)] + [R16() for _ in range(r.choice([0, 8, 26, 60]))])
    if k < .7:
        e = sorted(r.randrange(128) << 9 | r.randrange(4) << 7 | r.randrange(128) for _ in range(r.randrange(0, 40))); return piece(9, [r.randrange(4) | R16() & 0xFFF0, *[r.randrange(12), r.randrange(1, 7), r.randrange(12), r.randrange(14), r.randrange(1001), r.randrange(9), r.randrange(3), 1, r.randrange(5), r.randrange(3), 0, r.randrange(1001)], R16(), R16(), R16(), R16(), *e])
    if k < .8: return piece(3, rand_row())
    if k < .9: return piece(7, [r.randrange(8)] + [R16() for _ in range(12)]) + piece(10, [R16() for _ in range(r.randrange(0, 6))])
    return piece(r.randrange(0, 14), [R16() for _ in range(r.randrange(0, 40))])
def wrong(o):                                     # the same numbers with mistakes
    o = list(o)
    for _ in range(r.randrange(1, 6)):
        k = r.random()
        if not o: break
        if k < .5: o[r.randrange(len(o))] = r.choice([0, 1, 2, 127, 128, 255, 256, 32767, 32768, 65535, R16()])
        elif k < .7: del o[r.randrange(len(o)):]
        elif k < .85: i = r.randrange(len(o)); o[i:i] = [R16() for _ in range(r.randrange(1, 9))]
        else: o += o[:r.randrange(len(o) + 1)]
    return o[:4079]
buf = lambda o: (ct.c_uint16 * max(1, len(o)))(*[int(x) & 65535 for x in o])
c = Core(); L = c.L; L.core_obj_now.argtypes = [ct.c_void_p, ct.c_int, ct.c_int]; L.core_place_put.argtypes = [ct.c_int, ct.c_void_p, ct.c_int]; L.core_real_room.restype = L.core_real_slot.restype = ct.c_void_p; L.core_real_id.restype = L.core_real_here.restype = L.core_real_bad.restype = ct.c_uint32; L.core_real_none.argtypes = [ct.c_uint32]; L.core_anchor.argtypes = [ct.c_int, ct.c_float]; L.core_chance.argtypes = [ct.c_uint32]
L.core_boot(); out = (ct.c_uint16 * 4080)(); seen = {}; peak = 0.; fine = True; odd = []
D = '/tmp/real_/'; os.makedirs(D, exist_ok=True)                 # a song with four original sounds, and its file: real.cjs makes them
if not os.path.exists(D + 'four.json'): subprocess.run(['node', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'real.cjs'), D], check=True)
file_ = open(D + 'four.bin', 'rb').read(); four = json.load(open(D + 'four.json'))['notes']
def feed(bad=0.):                                 # what the chip thread of the SP-1 does: the head of the file, and then the pieces that the synth needs
    idn = L.core_real_id()
    if not idn or not file_: return
    if L.core_real_here() != idn:
        room = L.core_real_room()
        if not room: return
        head = bytearray(file_[:3 * 512])
        if r.random() < bad: head[r.randrange(len(head))] ^= 1 << r.randrange(8)
        ct.memmove(room, bytes(head), len(head))
        if not L.core_real_open(): L.core_real_none(idn); seen['file refused'] = seen.get('file refused', 0) + 1; return
        seen['file open'] = seen.get('file open', 0) + 1
    for _ in range(6):
        b = L.core_real_need()
        if b < 0: break
        n = L.core_real_blocks(); d = bytearray(file_[512 * b:512 * (b + n)].ljust(512 * n, b'\0'))
        if r.random() < bad:
            for _ in range(r.randrange(1, 40)): d[r.randrange(len(d))] = r.randrange(256)
        ct.memmove(L.core_real_slot(b), bytes(d), len(d)); L.core_real_done(b); seen['pieces'] = seen.get('pieces', 0) + 1
    if L.core_real_bad(): seen['file broken'] = seen.get('file broken', 0) + 1
    st = L.core_real_state()
    if st & 15 == 1 and st >> 8 & 15: seen['blocks with real sound'] = seen.get('blocks with real sound', 0) + 1
for i in range(N):
    q = r.random(); name = ''
    if q < .22: name = 'button'; L.core_button(r.randrange(10) if r.random() < .97 else r.randrange(-3, 14), r.randrange(2))
    elif q < .32: name = 'fader'; L.core_fader(r.randrange(4) if r.random() < .97 else r.randrange(-2, 7), r.random() if r.random() < .95 else r.choice([-5., 7., float('nan'), float('inf'), -float('inf'), 1e30]))
    elif q < .47: name = 'midi'; k = r.random(); L.core_midi(*((r.choice([0x90, 0x90, 0x80, 0xB0]) | r.randrange(16), r.randrange(128), r.randrange(128)) if k < .8 else (r.randrange(256), r.randrange(256), r.randrange(256)) if k < .97 else (r.randrange(-5, 70000), r.randrange(-5, 70000), r.randrange(-5, 70000))))
    elif q < .57:
        name = 'song'; k = r.random(); o = rand_song() if k < .45 else wrong(rand_song()) if k < .7 else rand_add() if k < .85 else wrong(rand_add()) if k < .93 else [R16() for _ in range(r.randrange(0, 400))]
        if four and r.random() < .15: o = list(four) if r.random() < .7 else wrong(four)
        L.core_obj_now(buf(o), len(o), r.randrange(2))
    elif q < .61: name = 'place'; k = r.random(); o = rand_song() if k < .6 else wrong(rand_song()); L.core_place_put(r.randrange(16) if r.random() < .9 else r.randrange(-3, 20), buf(o), len(o) if r.random() < .95 else r.randrange(-2, len(o) + 1))      # never more numbers than the row has: the host knows how many it got
    elif q < .64: name = 'get'; L.core_obj_get(r.randrange(-1, 4), out); L.core_place_get(r.randrange(-2, 18), out); L.core_work()
    elif q < .67: name = 'mode'; k = r.random(); (L.core_kind(r.randrange(3) if k < .7 else r.randrange(256))) if k < .8 else L.core_easy(r.randrange(2), -1 if r.random() < .5 else r.randrange(1 << 20))
    elif q < .70: name = 'small'; k = r.randrange(12); [lambda: L.core_option(r.randrange(256), r.randrange(256)), lambda: L.core_version(r.randrange(4), r.randrange(10)), lambda: L.core_still(r.randrange(16)), lambda: L.core_lock(r.randrange(2)), lambda: L.core_menu(), lambda: L.core_clear(r.randrange(16)), lambda: L.core_place_new(r.randrange(16)), lambda: L.core_volume(r.randrange(-5, 40)), lambda: L.core_ease(r.randrange(4)), lambda: L.core_catch(r.randrange(2)), lambda: L.core_anchor(r.randrange(4), r.random()), lambda: L.core_chance(r.randrange(1 << 32))][k]()
    elif q < .72: name = 'save'; L.core_save(r.randrange(4)); L.core_work()
    elif q < .725:
        name = 'power'; L.core_off()
        if r.random() < .4:                       # a memory with mistakes, or with anything
            k = r.random()
            if k < .6:
                for _ in range(r.randrange(1, 30)): c.chip[r.randrange(len(c.chip))] = r.choice([0, 0xFFFFFFFF, r.randrange(1 << 32)])
            elif k < .8: a = r.randrange(len(c.chip)); c.chip[a:a + r.randrange(1, 3000)] = r.randrange(1 << 32)
            else: c.chip[:] = np.random.default_rng(r.randrange(1 << 30)).integers(0, 1 << 32, len(c.chip), np.uint32)
        L.core_init(48000.); L.core_boot()
        if r.random() < .3: L.core_give()
    else: name = 'time'
    seen[name] = seen.get(name, 0) + 1
    feed(.02 if r.random() < .9 else .5)
    x = c.run(r.choice([.0007, .003, .01, .03, .1]))
    if len(x):
        if not np.isfinite(x).all(): fine = False; odd.append((i, name, 'not a number')) if len(odd) < 5 else None
        m = float(np.abs(x).max()) if np.isfinite(x).all() else 99.; peak = max(peak, m)
        if m > 1.5 and len(odd) < 5: odd.append((i, name, round(m, 2)))
good = fine and peak <= 1.05 and seen.get('file open', 0) > 20 and seen.get('pieces', 0) > 200
print(f'seed {seed}: {N} actions {seen} | peak {peak:.2f} | always a number: {fine} | odd: {odd}')
print('everything from outside, in a random order: ' + ('all good' if good else 'BAD')); sys.exit(0 if good else 1)
