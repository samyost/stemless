"""Drives the simulated SP-1 (Renode) from Python: buttons, faders, USB, sound. Time only moves in run()."""
import subprocess, socket, time, os, re, sys, tempfile, signal, atexit
HERE = os.path.dirname(os.path.abspath(__file__)); RENODE = os.environ.get('RENODE', '/opt/renode/renode_1.16.1-dotnet_portable/renode'); NM_TOOL = os.environ.get('NM', '/root/zephyr-sdk-0.17.4/arm-zephyr-eabi/bin/arm-zephyr-eabi-nm'); FW = os.environ.get('FIRMWARE') or os.path.join(HERE, '../../../firmware/build/zephyr/zephyr.bin')
def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p
def all_controls():
    """The memory of an SP-1 that has all controls and no sample songs. Most tests start with it, because a new SP-1 has only the simple controls"""
    import ctypes as C, shutil
    so = tempfile.NamedTemporaryFile(suffix='.so', delete=False).name; shutil.copy(os.path.join(HERE, '../../core.so'), so); L = C.CDLL(so); os.unlink(so); L.core_init.argtypes = [C.c_float]; L.core_chip_all.restype = C.POINTER(C.c_uint8)
    L.core_init(48000.); L.core_boot(); L.core_give(); C.memset(L.core_chip_all(), 255, 0x38000); L.core_off(); f = tempfile.NamedTemporaryFile(suffix='.bin', delete=False).name; open(f, 'wb').write(C.string_at(L.core_chip_all(), 0x38000)); return f
def symbol(name, binary=FW):
    return next((int(l.split()[0], 16) for l in subprocess.run([NM_TOOL, binary.replace('.bin', '.elf')], capture_output=True, text=True).stdout.splitlines() if l.split()[-1] == name), None)
class SP1:
    def __init__(s, binary=FW, songs=None, mips=48, revision=3, show=False, start=True, few=False):   # few: a new SP-1, as it leaves the updater
        s.few = few; s.binary = binary; songs = songs or (None if few or binary != FW else all_controls())
        s.dir = tempfile.mkdtemp(prefix='sp1-'); s.show = show; port = free_port(); s.t = 0.0
        # Renode compiles each file by itself, so the parts go into one file
        src = [open(os.path.join(HERE, f)).read() for f in ('sp1.cs', 'usb.cs', 'boot.cs', 'emmc.cs')]; use = sorted({u.strip() + ';' for x in src for l in x.splitlines() if l.startswith('using ') for u in l.split(';') if u.strip()})
        allcs = os.path.join(s.dir, 'sp1all.cs'); open(allcs, 'w').write('\n'.join(use) + '\n' + '\n'.join('\n'.join(l for l in x.splitlines() if not l.startswith('using ')) for x in src))
        script = open(os.path.join(HERE, 'sp1.resc')).read().replace('ALLCS', allcs).replace('SIM', HERE).replace('BIN', os.path.abspath(binary)).replace('PerformanceInMips 48', f'PerformanceInMips {mips}')
        rs = os.path.join(s.dir, 'run.resc'); open(rs, 'w').write(script)
        s.logf = open(os.path.join(s.dir, 'log.txt'), 'w')
        s.p = subprocess.Popen([RENODE, '--disable-xwt', '--plain', '-P', str(port)], stdout=s.logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, preexec_fn=os.setsid)
        atexit.register(s.kill)
        for _ in range(200):
            try: s.s = socket.create_connection(('127.0.0.1', port), 1); break
            except OSError: time.sleep(.1)
        s.s.settimeout(600); s.buf = b''; s._until(b'(monitor) ')
        out = s.cmd('include @' + rs)
        if 'rror' in out: raise RuntimeError(out)
        if songs: s.cmd(f'nvmc Load @{songs}'.replace('@', '"') + '"')
        s.cmd(f'info Revision {revision}')
        if start: s.cmd('boot PowerOn')
    def _until(s, end):
        while True:
            m = re.search(rb'\((monitor|sp1)\) $', s.buf)
            if m: out, s.buf = s.buf[:m.start()], b''; return out.decode(errors='replace')
            d = s.s.recv(65536)
            if not d: raise RuntimeError('Renode stopped: ' + open(s.logf.name).read()[-3000:])
            s.buf += re.sub(rb'\xff[\xfb-\xfe].|\x1b\[[0-9;]*[A-Za-z]|\r', b'', d)
    def cmd(s, c):
        s.s.sendall((c + '\n').encode()); out = s._until(b'(sp1) '); out = out.replace(c + '\n', '', 1).strip()
        if s.show: print('>', c, '\n ', out[:2000])
        return out
    def run(s, sec): s.cmd(f'emulation RunFor "{sec:.6f}"'); s.t += sec
    def trace(s, elf=None, render=True):
        syms = {}
        for l in subprocess.run([NM_TOOL, elf or FW.replace('.bin', '.elf')], capture_output=True, text=True).stdout.splitlines():
            q = l.split()
            if len(q) == 3 and q[2].startswith('core_') and q[1] in 'Tt': syms[q[2]] = int(q[0], 16)
        for n in ('core_init', 'core_boot', 'core_chance', 'core_late', 'core_anchor', 'core_levels', 'core_fader', 'core_button', 'core_catch', 'core_obj_now', 'core_place_new', 'core_clear', 'core_render', 'core_work', 'core_off'):
            if render or n not in ('core_render', 'core_work'): s.cmd(f'panel Trace "{n}" {syms[n]}')
    def calls(s): p = os.path.join(s.dir, 'calls.txt'); s.cmd(f'panel SaveCalls "{p}"'); return [l.split() for l in open(p)]
    def record(s, path): s.cmd(f'i2s Record "{path}"')
    def press(s, *names): [s.cmd(f'panel Press "{n}"') for n in names]
    def release(s, *names): [s.cmd(f'panel Release "{n}"') for n in names]
    def tap(s, *names, hold=.09, after=.12): s.press(*names); s.run(hold); s.release(*names[::-1]); s.run(after)
    def fader(s, i, v): s.cmd(f'panel Fader {i} {v:.5f}')
    def lights(s): return [float(x) for x in s.cmd('panel Lights').split()]
    def faults(s): return s.cmd('panel Faults')
    def get(s, what): return s.cmd(what)
    def log(s): s.logf.flush(); return open(s.logf.name).read()
    def close(s):
        try: s.s.sendall(b'quit\n'); s.p.wait(10)
        except Exception: pass
        s.kill()
    def kill(s):
        if s.p.poll() is None: os.killpg(s.p.pid, signal.SIGKILL); s.p.wait()
# ---- the other end of the cable: the frames of link.h ----
def crc8(d):
    c = 0
    for b in d:
        c ^= b
        for _ in range(8): c = (c << 1 ^ 7) & 255 if c & 128 else c << 1 & 255
    return c
def cobs(d):
    out = bytearray(); block = bytearray()
    for b in d + b'\0':
        if b:
            block.append(b)
            if len(block) == 254: out.append(255); out += block; block = bytearray()
        else: out.append(len(block) + 1); out += block; block = bytearray()
    return bytes(out)
def uncobs(d):
    out = bytearray(); i = 0
    while i < len(d): n = d[i]; out += d[i + 1:i + n]; i += n; out += b'\0' if i < len(d) and n < 255 else b''
    return bytes(out)
def frame(d): return cobs(d + bytes([crc8(d)])) + b'\0'
import struct
STATE = struct.Struct('<BB13bHbB8B5bBHBH4HBBHBH3BBHBHbHIH'); assert STATE.size == 71
class Link:
    def __init__(s, d, new=True): s.d = d; s.rest = b''; s.bad = 0; s.raw = b''; s.new = new; s.pieces = {}; s.extra = []
    def open(s): s.d.cmd('usbd OpenPort')
    def close(s): s.d.cmd('usbd ClosePort')
    def send(s, data):                       # the first zero ends a broken frame. The tests know the messages of the versions before 0.11 for songs: they become full songs here
        k = data[:1]
        if k in (b'm', b'k') and s.new and len(data) >= 4:
            w, i, n = data[1:4]; part = s.pieces.get((k, w)) if i else (n, []); part and part[1].extend(struct.unpack(f'<{len(data) // 2 - 2}H', data[4:len(data) // 2 * 2])); s.pieces[k, w] = part if part and part[0] == n and len(part[1]) == 66 * (i + 1) and len(data) == 136 else None; return
        if k in (b'w', b'l') and s.new and len(data) == 130 + (2 if k == b'w' else 1):
            w = data[1] if k == b'w' else 4; m, t = (p[1] if (p := s.pieces.pop((q, w), None)) and len(p[1]) == 66 * p[0] else None for q in (b'm', b'k')); s.pieces.clear(); o = [1, 65, *struct.unpack('<65H', data[-130:])]
            if m and any(m[:16]): m = m[:20 + sum(m[16:20])]; o += [2, len(m), *m]
            if t: t = row_of(t); o += [3, len(t), *t]
            return s.song(255 if w == 4 else w, o)
        s.raw_send(data)
    def raw_send(s, data): s.d.cmd(f'usbd Send "00{frame(data).hex()}"')
    def song(s, place, o):                   # a full song: place 0 to 15, or 255 = play it now
        n = -(-len(o) // 66)
        for k in range(n): s.raw_send(b'p' + bytes([place, k, n]) + struct.pack('<H66H', len(o), *(list(o[66 * k:66 * k + 66]) + [0] * 66)[:66]))
    def files(s, fr):                        # the last message about the recordings: the chip, the file that comes, its number, its next block, and all files that are there
        l = [f for f in fr if f[0] == ord('R')]; f = l[-1] if l else None
        return f and dict(chip=f[1], load=f[2], id=struct.unpack('<I', f[4:8])[0], next=struct.unpack('<I', f[8:12])[0], ids=list(struct.unpack(f'<{f[3]}I', f[12:12 + 4 * f[3]])))
    def file(s, b, sec=60, cut=None):        # a file with recordings goes to the SP-1, as the page does it. cut: stop after so many blocks. Returns the last message, and the time
        n = len(b) // 512; t0 = s.d.t; s.raw_send(b'F\0' + b[4:8] + struct.pack('<I', n)); r = None
        while s.d.t - t0 < 8 and not (r and r['load'] and r['id'] == struct.unpack('<I', b[4:8])[0]): s.d.run(.03); fr = s.take(); s.extra += fr; r = s.files(fr) or r
        if not r or r['load'] != 1: return r, s.d.t - t0
        p = os.path.join(s.d.dir, 'send.bin'); open(p, 'wb').write(b''.join(frame(b'F\1' + struct.pack('<I', k) + b[512 * k:512 * k + 512]) for k in [*range(1, n), 0][:cut])); t0 = s.d.t; s.d.cmd(f'usbd SendFile "{p}"')
        while s.d.t - t0 < sec:
            s.d.run(.05); fr = s.take(); s.extra += fr; r = s.files(fr) or r
            if r['load'] != 1 or cut and s.d.cmd('usbd Left').strip() in ('0', '0x0', '0x00000000'): break
        return r, s.d.t - t0
    def ask(s, place, sec=3):                # the full song of a place, as numbers. The frames that come meanwhile are in s.extra
        s.raw_send(b'o' + bytes([place])); got = {}; t0 = s.d.t
        while s.d.t - t0 < sec:
            s.d.run(.03)
            for f in s.take():
                if f[0] == ord('O') and f[1] == place: got[f[2]] = f[6:]; n, size = f[3], struct.unpack('<H', f[4:6])[0]
                else: s.extra.append(f)
            if got and len(got) >= max(1, n): return list(struct.unpack(f'<{66 * len(got)}H', b''.join(got[k] for k in sorted(got))))[:size]
    def take(s):
        b = bytes.fromhex(s.d.cmd('usbd Take').strip()); s.raw += b; s.rest += b; *full, s.rest = s.rest.split(b'\0'); out = []
        for f in full:
            x = uncobs(f)
            if len(x) >= 2 and crc8(x[:-1]) == x[-1]: out.append(x[:-1])
            elif f: s.bad += 1
        return out
def row_of(t):                               # a row of parts without the zeros after it
    i = 2 + t[1]
    for _ in range(max(t[2:i]) + 1): i += t[i]
    return t[:i]
def pieces(o):                               # {kind: numbers} of a full song; own sounds, waves and versions are lists of lists
    i = 0; q = {}
    while i + 2 <= len(o) and o[i]: d = list(o[i + 2:i + 2 + o[i + 1]]); q.setdefault(o[i], []).append(d) if o[i] in (4, 7, 9) else q.__setitem__(o[i], d); i += 2 + o[i + 1]
    return q
def state(f):
    v = STATE.unpack(f.ljust(71, b'\0')); k = dict(seq=v[1], state=v[2:15], undo=v[15], turn=v[16], active=v[17], led=v[18:26], more=v[26:31], saves=v[31], events=v[32], recnew=v[33], down=v[34], pos=v[35:39], load=v[39], peak=v[40], mv=v[41], flags=v[42], gaps=v[43], long=v[44:47], bank=v[47] & 15, bar=v[47] >> 4 & 7, fast=v[47] >> 7, used=v[48], own=v[49], end=v[50], song=v[51], data=v[52], vers=v[53], real=v[54]); return k
def song(ch, g=(100, 160, 420, 450, 0, 13, 0), seed=(1, 2, 3, 4), own=(0, 0, 0, 0)):
    return struct.pack('<65h', *[x for c in ch for x in c], *g, -1, 0, *seed, *own)
R = lambda snd, chord, rhy, mode=0, octv=3: [0, octv, chord, rhy, 500, snd, mode, 1, 0, 0, 0, 800]
def on(d, faders=.8, wait=.3):
    [d.fader(i, faders) for i in range(1, 5)]; d.run(.3); d.press('FUNC'); d.run(1.5); d.release('FUNC'); d.run(wait)
    if not d.few and d.binary == FW and (a := symbol('plain')): d.cmd(f'sysbus WriteDoubleWord {a} 0')   # all controls, also after a memory from an older version
def last(fr): return state([f for f in fr if f[0] == ord('S')][-1])
