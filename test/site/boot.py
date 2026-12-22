"""A copy of the SP-1's updater for tests: the same packets, and it checks what the page sends."""
import os, re, struct, time
REF = os.environ.get('SP1_REFERENCE', os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../..'))      # here are copies of github.com/jackiscool123123121/rome and github.com/humperdink13/te-stemplayer
rs = open(REF + '/jackiscool123123121/rome/rome-core/src/flash.rs').read(); i = rs.index('CRC8_TABLE'); T = bytes(int(x, 16) for x in re.findall(r'0x([0-9a-f]{2})', rs[i:rs.index('];', i)]))
def crc(d):
    c = 0
    for b in d: c = T[c ^ b]
    return c
def cobs(d):
    o = bytearray(); blk = bytearray()
    for b in d + b'\0':
        if b: blk.append(b)
        else: o.append(len(blk) + 1); o += blk; blk = bytearray()
    return bytes(o) + b'\0'
def uncobs(d):
    o = bytearray(); i = 0
    while i < len(d): n = d[i]; o += d[i + 1:i + n]; i += n; o += b'\0' if n < 255 and i < len(d) else b''
    return bytes(o)
class Updater:
    def __init__(s, status=(223, 0, 0, 0), refuse=None, die_at=None): s.rx = b''; s.log = b''; s.mem = {}; s.count = 0; s.bad = []; s.pages = set(); s.last = None; s.status = bytes(status); s.refuse = refuse; s.die_at = die_at; s.dead = False; s.restarted = False; s.t = None; s.wiped = False; s.fw_pages = None
    def write(s, b):
        """returns the answer"""
        if s.die_at is not None and s.count >= s.die_at: s.dead = True
        if s.dead: raise IOError('gone')
        s.log += b; s.rx += b; out = b''
        while b'\0' in s.rx: f, s.rx = s.rx.split(b'\0', 1); out += s.packet(uncobs(f)) if f else b''
        return out
    def answer(s, cmd, seq, pay=b''): d = bytes([0x51, seq, cmd, len(pay)]) + pay; return cobs(d + bytes([crc(d)]))
    def packet(s, d):
        now = time.monotonic()
        if len(d) < 5 or d[0] != 0x51 or len(d) != 5 + d[3] or crc(d[:-1]) != d[-1]: s.bad.append(('packet', d[:8].hex())); return b''
        seq, cmd, p = d[1], d[2], d[4:-1]
        if cmd == s.refuse: return s.answer(0xEE, seq)
        if cmd == 0x52: return s.answer(0x53, seq, s.status)
        if cmd == 0x46: s.wiped = True; return s.answer(0x47, seq)
        if cmd == 0x45:
            n, a = struct.unpack('<II', p[:8]); data = p[8:]; s.count += 1
            if not s.wiped: s.bad.append('write before the wipe')
            if n != s.count: s.bad.append(('counter', n, s.count))
            if a != 0x20000 + sum(map(len, s.mem.values())): s.bad.append(('address', hex(a)))
            if a < 0x20000 or a + len(data) > 0xFF000: s.bad.append(('outside', hex(a)))
            if a >> 12 != (a + len(data) - 1) >> 12: s.bad.append(('two pages', hex(a)))
            if s.last is not None and a & 0xFFF == 240 and a > 0x21000 and now - s.last < .095: s.bad.append(('too fast after a new page', round(now - s.last, 4)))
            s.mem[a] = data; s.last = now; return b''
        if cmd == 0x48:
            v = struct.unpack('<I', p)[0]
            if s.fw_pages is None:
                s.fw_pages = v; top = max(s.mem) + len(s.mem[max(s.mem)]) - 1
                if v != top >> 12: s.bad.append(('last page', hex(v), hex(top >> 12)))
                return s.answer(0x49, seq, struct.pack('<I', s.count))
            if v != s.count: s.bad.append(('end counter', v, s.count))
            return s.answer(0x49, seq, struct.pack('<I', s.count))
        if cmd == 0x50: s.restarted = True; return b''
        s.bad.append(('command', hex(cmd))); return b''
    def image(s): return b''.join(s.mem[a] for a in sorted(s.mem))
