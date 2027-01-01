"""The page: a MIDI file becomes a song. The file is a made-up song from numbers: drums, a bass, a piano and a flute, four chords."""
from look import *; import re, struct
check = Check("a MIDI file on the page")
def vlq(n):
    o = [n & 127]; n >>= 7
    while n: o.insert(0, n & 127 | 128); n >>= 7
    return o
def midi_file(path, bars=16, bpm=120, T=120, name='A made-up song'):
    ROOT, MIN = [0, 9, 5, 7], [0, 1, 0, 0]; meta = lambda k, t: [0xFF, k, *vlq(len(t)), *t.encode()]; us = round(6e7 / bpm)
    tr = [[(0, meta(3, name)), (0, [0xFF, 0x51, 3, us >> 16, us >> 8 & 255, us & 255]), (0, [0xFF, 0x58, 4, 4, 2, 24, 8])], [(0, meta(3, 'Drums'))], [(0, meta(3, 'Bass')), (0, [0xC1, 33])], [(0, meta(3, 'Piano')), (0, [0xC0, 0])], [(0, meta(3, 'Flute')), (0, [0xC3, 73])]]
    def note(c, ch, n, s, ln): tr[c] += [(s * T, [0x90 | ch, n, 90]), ((s + ln) * T - 10, [0x80 | ch, n, 0])]
    for b in range(bars):
        r, a, third = ROOT[b % 4], b * 16, 3 if MIN[b % 4] else 4
        for s in (0, 8): note(1, 9, 36, a + s, 1)
        for s in (4, 12): note(1, 9, 38, a + s, 1)
        for s in range(0, 16, 2): note(1, 9, 42, a + s, 1)
        for s, ln, iv in ((0, 3, 0), (6, 2, 0), (8, 4, 7), (12, 4, 0)): note(2, 1, 36 + r - (12 if r > 6 else 0) + iv, a + s, ln)
        for s in (0, 8):
            for iv in (0, third, 7): note(3, 0, 48 + r + iv, a + s, 6)
        for s, ln, iv in (((0, 4, 12), (4, 2, 14), (6, 2, 12), (8, 6, 7)) if b % 2 else ((0, 2, 7), (2, 2, third), (4, 4, 7), (8, 2, 12), (10, 2, 9), (12, 3, 7))): note(4, 3, 60 + r + iv, a + s, ln)
    out = b'MThd' + struct.pack('>IHHH', 6, 1, len(tr), T * 4)
    for ev in tr:
        d, t = [], 0
        for at, m in sorted(ev, key=lambda e: (e[0], 0 if e[1][0] & 0xF0 == 0x80 else 1)): d += vlq(at - t) + list(m); t = at
        d += [0, 0xFF, 0x2F, 0]; out += b'MTrk' + struct.pack('>I', len(d)) + bytes(d)
    open(path, 'wb').write(out); return path
with sync_playwright() as pw:
    v = Look(pw, 390, 744); said = lambda: v.text('#songSaid'); told = lambda: v.text('#recSaid'); F = midi_file('/tmp/made_up.mid')
    v.new(); check("the button for files takes MIDI files", '.mid' in v.p.locator('#recFile').get_attribute('accept')); v.give(F, 300); s = v.state(); m = s['m']; cnt = m[16:20]; ev = m[20:]; beat = {e >> 9: e & 15 for e in ev[:cnt[0]]}; bass = {e >> 9: e & 127 for e in ev[cnt[0]:cnt[0] + cnt[1]]}
    check("the song is there, with its name", v.p.locator('#vSong').is_visible() and 'A made-up song' in v.text('#name') and told() == '', v.text('#name'), told(), said()); check("its tempo, and the notes are the rhythm", s['g'][0] == 120 and [s['p'][12 * c + 3] for c in range(4)] == [12, 13, 13, 13] and bool(s.get('l')), s['g'], s['p'])
    check("the beat of the file", [beat.get(k, 0) for k in range(0, 16, 2)] == [5, 4, 6, 4, 5, 4, 6, 4] and m[2] == 16, beat, m[:16]); check("the bass of the file", [bass.get(k) for k in (0, 3, 6, 8, 12, 16)] == [12, 127, 12, 19, 12, 9], bass)
    check("the sounds", [s['p'][12 * c + 5] & 15 for c in range(3)] == [8, 0, 2], [s['p'][12 * c + 5] for c in range(4)]); n0 = len(v.tabs()); v.shot('midifile'); print('said:', said(), '| tabs:', v.tabs())
    v.p.locator('#recNew').tap(); v.wait(1500); check("it plays", v.p.evaluate("()=>stemless.look().s[0]") == 1, said()); v.p.locator('#recNew').tap(); v.wait(300)
    again = lambda: (v.p.locator('#shut').tap(), v.wait(300), v.new())
    again(); v.give(F, 300); check("the same file again: the same song, and not one more", len(v.tabs()) == n0 and v.p.locator('#vSong').is_visible(), v.tabs())
    open('/tmp/broken.mid', 'wb').write(b'MThd' + bytes([0, 0, 0, 6, 0, 1, 0, 1, 0xE7, 0x28]) + b'MTrk' + bytes(30)); again(); v.give('/tmp/broken.mid', 300); check("a MIDI file that is not music with a beat", told() == 'cannot open broken.mid, try an mp3' or told().startswith('cannot open broken.mid'), told())
    F2 = midi_file('/tmp/other.mid', bars=40, bpm=96, name=''); again() if not v.p.locator('#recGo').is_visible() else None; v.give(F2, 300); s = v.state(); check("a file without a name inside: the name of the file", 'other' in v.text('#name') and s['g'][0] == 96, v.text('#name'), s['g']); check("no error", not v.errs, v.errs); v.close()
check.end()
