"""Drives the simulated SP-1 (Renode) from Python: buttons, faders, USB, sound. Time only moves in run()."""
import subprocess, socket, time, os, re, sys, tempfile, signal, atexit
HERE = os.path.dirname(os.path.abspath(__file__)); RENODE = os.environ.get('RENODE', '/opt/renode/renode_1.16.1-dotnet_portable/renode'); NM_TOOL = os.environ.get('NM', '/root/zephyr-sdk-0.17.4/arm-zephyr-eabi/bin/arm-zephyr-eabi-nm'); FW = os.environ.get('FIRMWARE') or os.path.join(HERE, '../../../firmware/build/zephyr/zephyr.bin')
def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p
class SP1:
    def __init__(s, binary=FW, songs=None, mips=48, revision=3, show=False, start=True):
        s.dir = tempfile.mkdtemp(prefix='sp1-'); s.show = show; port = free_port(); s.t = 0.0
        # Renode compiles each file by itself, so the parts go into one file
        src = [open(os.path.join(HERE, f)).read() for f in ('sp1.cs', 'usb.cs', 'boot.cs')]; use = sorted({u.strip() + ';' for x in src for l in x.splitlines() if l.startswith('using ') for u in l.split(';') if u.strip()})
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
        for n in ('core_init', 'core_boot', 'core_chance', 'core_late', 'core_anchor', 'core_levels', 'core_fader', 'core_button', 'core_catch', 'core_song_in', 'core_live', 'core_render', 'core_work', 'core_off'):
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
        if b: block.append(b)
        else: out.append(len(block) + 1); out += block; block = bytearray()
    return bytes(out)
def uncobs(d):
    out = bytearray(); i = 0
    while i < len(d): n = d[i]; out += d[i + 1:i + n]; i += n; out += b'\0' if i < len(d) else b''
    return bytes(out)
def frame(d): return cobs(d + bytes([crc8(d)])) + b'\0'
import struct
STATE = struct.Struct('<BB13bHbB8B5bBHBH4HBBHBH3B'); assert STATE.size == 56
class Link:
    def __init__(s, d): s.d = d; s.rest = b''; s.bad = 0; s.raw = b''
    def open(s): s.d.cmd('usbd OpenPort')
    def close(s): s.d.cmd('usbd ClosePort')
    def send(s, data): s.d.cmd(f'usbd Send "00{frame(data).hex()}"')       # the first zero ends a broken frame
    def take(s):
        b = bytes.fromhex(s.d.cmd('usbd Take').strip()); s.raw += b; s.rest += b; *full, s.rest = s.rest.split(b'\0'); out = []
        for f in full:
            x = uncobs(f)
            if len(x) >= 2 and crc8(x[:-1]) == x[-1]: out.append(x[:-1])
            elif f: s.bad += 1
        return out
def state(f):
    v = STATE.unpack(f.ljust(56, b'\0')); k = dict(seq=v[1], state=v[2:15], undo=v[15], turn=v[16], active=v[17], led=v[18:26], more=v[26:31], saves=v[31], events=v[32], recnew=v[33], down=v[34], pos=v[35:39], load=v[39], peak=v[40], mv=v[41], flags=v[42], gaps=v[43], long=v[44:47]); return k
def song(ch, g=(100, 160, 420, 450, 0, 13, 0), seed=(1, 2, 3, 4), own=(0, 0, 0, 0)):
    return struct.pack('<65h', *[x for c in ch for x in c], *g, -1, 0, *seed, *own)
R = lambda snd, chord, rhy, mode=0, octv=3: [0, octv, chord, rhy, 500, snd, mode, 1, 0, 0, 0, 800]
def on(d, faders=.8, wait=.3):
    [d.fader(i, faders) for i in range(1, 5)]; d.run(.3); d.press('FUNC'); d.run(1.5); d.release('FUNC'); d.run(wait)
def last(fr): return state([f for f in fr if f[0] == ord('S')][-1])
