#!/usr/bin/env python3
"""The four sample songs, one for each style of the band mode. Change them here, then run this file. It writes web/samples.js for the page and core/samples.h for the SP-1.

A song is a row of parts with 8 bars each, and a part has the loops of the four sounds. The rows of notes are written like this: bars between |, and in each bar the step (0 to 15), the note, and its length in steps: 4G4:2.
For chords, the name of the chord is before the octave: 0Cm.4:16 is C minor on C4. A drum has one letter for each step: x = a hit."""
import base64, json, os, re, struct, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); REST = 127
N = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11); TYPE = {'5': 1, 'sus2': 2, 'sus4': 3, '': 4, 'm': 5, 'maj7': 6, 'm7': 7, '7': 8, 'maj9': 9, 'm9': 10, 'dim': 11}
def midi(n, o): return 12 * (int(o) + 1) + N[n[0]] + {'b': -1, '#': 1, '': 0}[n[1:]]
def bars(t): return [b.split() for b in t.split('|')]
def shorter(ev, size):
    """a loop that repeats after 1, 2 or 4 bars needs only its first bars"""
    n = 16
    while n < size:
        if all([(s % n, *r) for s, *r in ev if s // n == k] == [(s, *r) for s, *r in ev if s < n] for k in range(size // n)): return [e for e in ev if e[0] < n], n
        n *= 2
    return ev, size
def line(t, up=0):
    """notes: [(step, lane, value)], and the length of the loop"""
    ev, end = [], 0; size = 16 * len(bars(t))
    for b, l in enumerate(bars(t)):
        for q in l:
            s, n, o, d = re.fullmatch(r'(\d+)([A-G][b#]?)(\d):(\d+)', q).groups(); s = 16 * b + int(s); assert s >= end, (t[:60], q)
            if s > end or (not ev and s): ev.append((end, 0, REST))
            v = midi(n, o) + up - 24; assert 0 <= v < 72, q; ev.append((s, 0, v)); end = s + int(d)
    if end < size: ev.append((end, 0, REST))
    return ev, size
def chords(t):
    ev, ty, end, was = [], [], 0, None; size = 16 * len(bars(t))
    for b, l in enumerate(bars(t)):
        for q in l:
            s, n, k, o, d = re.fullmatch(r'(\d+)([A-G][b#]?)(\w*)\.(\d):(\d+)', q).groups(); s = 16 * b + int(s); assert s >= end, (t[:60], q)
            if s > end or (not ev and s): ev.append((end, 0, REST))
            ev.append((s, 0, midi(n, o) - 24)); end = s + int(d)
            if TYPE[k] != was: ty.append((s, 1, TYPE[k])); was = TYPE[k]
    if end < size: ev.append((end, 0, REST))
    if len(ty) == 1: ty = [(0, 1, ty[0][2])]
    return ev, ty, size
def drums(size, **k):
    m = [0] * size
    for d, p in k.items():
        p = p.replace(' ', ''); assert size % len(p) == 0, (d, p); m = [a | (p[i % len(p)] == 'x') << 'KSHC'.index(d) for i, a in enumerate(m)]
    return [(i, 2, 64 + v) for i, v in enumerate(m) if v], size
def part(dr=None, bass=None, ch=None, mel=None, tone=None):
    """tone: {channel: [(step, 0 to 100)]}"""
    lens = [0] * 16; out = []
    def put(c, l, ev, size):
        if not ev: return []
        ev, size = shorter(ev, size); assert 128 % size == 0, size; lens[4 * c + l] = size; return ev
    lanes = [put(0, 2, *dr) if dr else [], put(1, 0, *(line(bass) if bass else ([(0, 0, REST)], 16))), [], put(3, 0, *(line(mel) if mel else ([(0, 0, REST)], 16)))]
    if ch: r, t, size = chords(ch); lanes[2] = put(2, 0, r, size) + put(2, 1, t, size)
    else: lanes[2] = put(2, 0, [(0, 0, REST)], 16)
    for c, l in (tone or {}).items(): lanes[c] = lanes[c] + put(c, 3, [(s, 3, round(v * 1.25)) for s, v in l], 128)
    lanes = [sorted(l) for l in lanes]; ev = [s << 9 | l << 7 | v for q in lanes for s, l, v in q]; assert len(ev) <= 178, len(ev)
    cnt = [len(q) for q in lanes]; return [15 + len(ev), 0, 0, 0, 0, *[lens[2 * i] | lens[2 * i + 1] << 8 for i in range(8)], cnt[0] | cnt[1] << 8, cnt[2] | cnt[3] << 8, *ev]
def song(id, name, music, parts, row, end, g, sounds, vol, tone, kit=2):
    keys = list(parts); top = [keys.index(k) for k in row]; order = sorted(set(top), key=top.index); r = [order.index(k) for k in top]
    t = [0x5354, len(r), *r, *[v for k in order for v in parts[keys[k]]]]; assert len(t) <= 2040, len(t)
    base = [8, *sounds[1:]]; p = []
    for c in range(4): p += [0, 2, 3 * kit + 1, 12, tone[0], 8, 0, 1, 0, 0, 0, vol[0]] if c == 0 else [0, [2, 4, 5][c - 1], [0, 5, 0][c - 1], 13, tone[c], 0, 0, 1, 0, 0, 0, vol[c]]
    return dict(id=id, name=name, music=music, p=p, g=[*g, 0, 13, 0], r=[0] * 4, s=[1, 2, 3, 4], l=t, end=end, sounds=sounds)

E8 = 'x.x.x.x.x.x.x.x.'; OFF = '..x...x...x...x.'; FOUR = 'x...x...x...x...'; BACK = '....x.......x...'; NO = '.' * 16
def drive(*roots):                           # a bass in eighth notes that jumps: one bar for each root
    return ' | '.join(f'0{r}{o}:2 2{r}{o}:2 4{r}{o + 1}:2 6{r}{o}:2 8{r}{o}:2 10{r}{o + 1}:2 12{r}{o}:2 14{r}{o + 1}:2' for r, o in ((q[:-1], int(q[-1])) for q in roots))

# ---------- dark synth-pop ----------
V = '8G4:2 10Bb4:2 12C5:4 | 0C5:6 6Bb4:2 8G4:6 | 8F4:2 10Ab4:2 12C5:4 | 0Bb4:6 6Ab4:2 8F4:6 | 8Eb4:2 10Ab4:2 12C5:4 | 0Eb5:6 6D5:2 8C5:6 | 0D5:6 6C5:2 8Bb4:4 12G4:4 | 0G4:10'
H1 = '0Eb5:3 3Eb5:3 6C5:2 8Eb5:4 12F5:4 | 0D5:6 6Bb4:2 8F5:7 | 0G5:3 3G5:3 6Eb5:2 8G5:4 12F5:4 | 0D5:12 | 0Eb5:3 3Eb5:3 6C5:2 8Eb5:4 12F5:4 | 0F5:6 6D5:2 8Bb5:7 | 0G5:6 6F5:2 8Eb5:7 | 0D5:8 8B4:7'
VC = '0Cm.4:32 | | 0Fm.3:32 | | 0Ab.3:32 | | 0Gm.3:32 |'
HC = '0Ab.3:16 | 0Bb.3:16 | 0Cm.4:16 | 0Gm.3:16 | 0Ab.3:16 | 0Bb.3:16 | 0Eb.4:16 | 0G.3:16'
S1 = song('sample-1', 'Sodium lights', 'Dark synth-pop', {
    'in': part(drums(128, K=NO * 4 + FOUR * 4, H=NO * 6 + OFF * 2), ' | '.join([''] * 4) + ' | ' + drive('Ab1', 'Ab1', 'G1', 'G1'), VC),
    'verse': part(drums(128, K=FOUR * 7 + 'x...x...x.......', S=BACK * 7 + '....x.....x.xxxx', H=OFF * 8), drive('C2', 'C2', 'F2', 'F2', 'Ab1', 'Ab1', 'G1', 'G1'), VC, V),
    'hook': part(drums(128, K=FOUR * 7 + 'x...x...x..x....', S=BACK * 7 + '....x......x.xx.', C=BACK * 8, H=E8 * 8), drive('Ab1', 'Bb1', 'C2', 'G1', 'Ab1', 'Bb1', 'Eb2', 'G1'), HC, H1),
    'break': part(drums(128, H=OFF * 6 + E8 * 2, S=NO * 7 + '........x.x.xxxx'), '0F2:32 | | 0Ab1:32 | | 0C2:32 | | 0G1:32 |', '0Fm.3:32 | | 0Ab.3:32 | | 0Cm.4:32 | | 0G.3:28 |',
                  '0C5:8 8Ab4:8 | 0F4:12 | 0C5:8 8Eb5:8 | 0C5:12 | 0G5:8 8Eb5:8 | 0C5:8 8D5:4 12Eb5:4 | 0D5:16 | 0B4:12'),
    'end': part(drums(128, K='x' + '.' * 127, C='x' + '.' * 127), '0C2:30 | | | | | | |', '0Cm.4:30 | | | | | | |', '0C5:28 | | | | | | |')},
    ['in', 'verse', 'hook', 'break', 'hook', 'end'], 5 * 128 + 40, [118, 0, 330, 430], [None, 0, 'Choir', 'Lead'], [740, 800, 660, 820], [500, 500, 470, 430])

# ---------- industrial music ----------
R1 = '0A1:2 2A1:1 3A1:1 4A1:2 6Bb1:2 8A1:2 10A1:1 11A1:1 12C2:2 14Bb1:2'; R2 = '0A1:2 2A1:1 3A1:1 4A1:2 6C2:2 8A1:2 10A1:1 11A1:1 12Eb2:2 14D2:2'
def chug(r): return f'0{r}:2 2{r}:1 3{r}:1 4{r}:2 6{r}:2 8{r}:2 10{r}:1 11{r}:1 12{r}:2 14{r}:2'
K1 = 'x..x....x.x.....x..x....x.x...x.'
S2 = song('sample-2', 'Night shift', 'Industrial music', {
    'in': part(drums(32, K=K1, S=BACK, C=NO + '......x.......x.'), ' | '.join([''] * 4) + ' | ' + ' | '.join([R1, R2, R1, R2])),
    'verse': part(drums(128, K=K1 * 3 + 'x..x....x.x.....x..x....x.......', S=BACK * 7 + '....x.....xxxxxx', H=E8 * 7 + 'x.x.x...........'), ' | '.join([R1, R2] * 4), None, '0E5:6 6Eb5:2 8C5:7 | 0A4:14 | | 8C5:4 12D5:3 | 0Eb5:6 6D5:2 8C5:7 | 0A4:14 | 8E4:4 12A4:3 | 0Bb4:12'),
    'hook': part(drums(32, K=K1, S=BACK, C=BACK, H=E8), ' | '.join([R1, R2, chug('F1'), chug('G1'), R1, R2, chug('Bb1'), chug('E1')]), '0A5.2:14 | 0A5.2:14 | 0F5.2:14 | 0G5.2:14 | 0A5.2:14 | 0A5.2:14 | 0Bb5.2:14 | 0E5.2:14',
                 '0E5:4 4E5:4 8D5:4 12C5:4 | 0E5:12 | 0C5:4 4C5:4 8A4:4 12C5:4 | 0D5:8 8B4:7 | 0E5:4 4E5:4 8G5:4 12E5:4 | 0C5:12 | 0D5:4 4D5:4 8F5:4 12D5:4 | 0B4:8 8G#4:7'),
    'break': part(drums(128, C=('......x.......x.' + NO) * 3 + 'x...x...x...x...x.x.x.x.xxxxxxxx'), '0A1:30 | | 0F1:30 | | 0D2:30 | | 0E1:30 |', None,
                  '0A4:4 4C5:4 8E5:8 | 0Eb5:12 | 0A4:4 4C5:4 8F5:8 | 0E5:12 | 0A4:4 4D5:4 8F5:8 | 0E5:8 8D5:8 | 0B4:4 4D5:4 8E5:8 | 0G#5:12'),
    'end': part(drums(128, K='x' + '.' * 127, S='x' + '.' * 127, C='x' + '.' * 127), '0A1:28 | | | | | | |', '0A5.2:28 | | | | | | |', '0A4:28 | | | | | | |')},
    ['in', 'verse', 'hook', 'break', 'hook', 'end'], 5 * 128 + 36, [108, 0, 240, 330], ['Metal', 'Fuzz', 'Fuzz', 'Piano'], [840, 840, 640, 880], [500, 420, 380, 460], kit=3)

# ---------- techno ----------
ROLL = '1G1:1 2G1:1 3G1:1 5G1:1 6G1:1 7G1:1 9G1:1 10G1:1 11G1:1 13G1:1 14G1:1 15G1:1'; ROLL2 = '1G1:1 2G1:1 3G1:1 5G1:1 6G1:1 7G1:1 9G1:1 10G1:1 11G1:1 13Bb1:1 14Bb1:1 15F1:1'
RB = ' | '.join([ROLL, ROLL2] * 4); DUB = ' | '.join(['3Gm9.3:1 10Gm9.3:1', '3Gm9.3:1 6Gm9.3:1', '3Gm9.3:1 10Gm9.3:1', '3Fsus2.3:1 10Fsus2.3:1'] * 2)
AC = ' | '.join(['0G2:1 2G3:1 3F3:1 5G2:1 6Bb2:1 8G2:1 10G3:1 11F3:1 13D3:1 14F3:1', '0G2:1 2G3:1 3F3:1 5G2:1 6Bb2:1 8C3:1 10Bb3:1 11G3:1 13F3:1 14D3:1'] * 4)
def sweep(a, b, n=16): return [(128 * i // n, a + (b - a) * i / (n - 1)) for i in range(n)]
S3 = song('sample-3', 'Basement', 'Techno', {
    'in': part(drums(128, K=FOUR * 8, H=NO * 4 + OFF * 4), ' | '.join([''] * 6) + f' | {ROLL} | {ROLL2}', tone={1: sweep(30, 40, 8)}),
    'roll': part(drums(16, K=FOUR, H=OFF, C=BACK), RB, tone={1: sweep(34, 52, 8)}),
    'dub': part(drums(32, K=FOUR, H=OFF + '..x...x...x...xx', C=BACK), RB, DUB, tone={2: sweep(36, 62, 8)}),
    'acid': part(drums(32, K=FOUR, H=OFF + '..x...x...x...xx', C=BACK), RB, DUB, AC, tone={3: sweep(12, 48)}),
    'break': part(drums(128, H=OFF * 6 + E8 * 2, S=NO * 6 + E8 + 'xxxxxxxxxxxx....'), '0G1:120 | | | | | | |', '0Ebmaj9.3:30 | | 0F.3:30 | | 0Gm9.3:30 | | 0Cm9.3:28 |', AC, {3: sweep(48, 84)}),
    'full': part(drums(32, K=FOUR, H=E8, C=BACK), RB, DUB, AC, {3: [(0, 70), (32, 80), (64, 62), (96, 88)]}),
    'end': part(drums(128, K=FOUR + 'x' + '.' * 111, H=OFF + NO * 7, C='.' * 16 + 'x' + '.' * 111), ROLL + ' | 0G1:12 | | | | | |', ' | 0Gm9.3:12 | | | | | |')},
    ['in', 'dub', 'acid', 'break', 'full', 'roll', 'end'], 6 * 128 + 40, [128, 60, 420, 300], ['Punch', 'Sub', 'Stab', 'Acid'], [860, 900, 800, 760], [500, 520, 470, 400], kit=1)

# ---------- trip-hop ----------
K4 = 'x......x..x.....x..x......x.....'
TB = '0Bb1:7 10Bb1:2 12Db2:4 | 0Eb2:7 10Eb2:2 12Db2:4 | 0Gb1:9 10Gb1:2 12Ab1:4 | 0F1:9 10F1:2 12A1:4'
TC = '0Bbm9.3:10 10Bbm9.3:6 | 0Ebm9.3:10 10Ebm9.3:6 | 0Gbmaj9.3:10 10Gbmaj9.3:6 | 0F7.3:10 10F7.3:6'
S4 = song('sample-4', 'Last train', 'Trip-hop', {
    'in': part(drums(128, H=NO * 4 + E8 * 4, K=NO * 6 + 'x' + '.' * 31), ' | '.join([''] * 4) + ' | ' + TB, TC + ' | ' + TC),
    'one': part(drums(128, K=K4 * 3 + 'x......x..x.....x..x......x.....', S=BACK * 7 + '....x..x..x.x...', H=E8 * 8), TB + ' | ' + TB, TC + ' | ' + TC, '4F4:5 10Ab4:2 12F4:4 | 0Eb4:7 8Db4:4 | 2Db4:4 6Eb4:4 10F4:6 | 0C4:9 | 4F4:4 8Ab4:2 10Bb4:6 | 0Ab4:6 6F4:4 10Eb4:6 | 0Db4:4 4Eb4:4 8Db4:4 12Bb3:4 | 0C4:8'),
    'two': part(drums(32, K=K4, S=BACK, H='x.x.x.xxx.x.x.x.', C=NO + '...............x'), '0Gb1:11 12Gb1:4 | 0Gb1:11 12Ab1:4 | 0Bb1:11 12Bb1:4 | 0Bb1:11 12Db2:4 | 0Eb2:11 12Eb2:4 | 0Eb2:11 12Db2:4 | 0F1:11 12F1:4 | 0F1:11 12A1:4',
                '0Gbmaj7.3:32 | | 0Bbm7.3:32 | | 0Ebm7.3:32 | | 0F7.3:32 |', '0Bb4:12 12Ab4:4 | 0F4:12 | 0Db5:12 12C5:4 | 0Bb4:12 | 0Bb4:6 6Ab4:2 8Gb4:8 | 0F4:4 4Gb4:4 8Bb4:8 | 0A4:12 12G4:4 | 0F4:12'),
    'end': part(drums(128, K='x' + '.' * 127, C='x' + '.' * 127), '0Bb1:28 | | | | | | |', '0Bbm9.3:30 | | | | | | |', '0F4:24 | | | | | | |')},
    ['in', 'one', 'two', 'one', 'end'], 4 * 128 + 36, [82, 420, 280, 470], ['Dusty', 'Sub', 2, 'Reed'], [860, 880, 760, 880], [480, 480, 420, 430], kit=1)

if __name__ == '__main__':
    js = r"""const fs=require('fs');const S=eval(fs.readFileSync('web/sounds.js','utf8').replace('const Sounds =','globalThis.Sounds =')+';Sounds');const l=JSON.parse(fs.readFileSync(0,'utf8'));
for(const v of l){v.x=[null,null,null,null];v.w=[null,null];v.sounds.forEach((n,c)=>{if(n===null)return;if(typeof n==='number'){v.p[c*12+5]=n;return}const q=S.LIST.find(q=>q.name===n)||S.KITS.find(q=>q.name===n);if(!q)return;const o=S.pieces(c,q,v);for(let i=0;i<o.length;i+=2+o[i+1]){const d=o.slice(i+2,i+2+o[i+1]),s=d.map(n=>n<<16>>16);if(o[i]===4){v.x[c]=[d[0]>>8,...s.slice(1)];v.p[c*12+5]=16+d[1]}else if(o[i]===7)v.w[d[0]]=d.slice(1).flatMap(n=>[n&255,n>>8])}});delete v.sounds;v.l=Buffer.from(Uint16Array.from(v.l).buffer).toString('base64')}
fs.writeFileSync('web/samples.js','/* The four sample songs of the page. Made by core/samples.py: do not edit them here */\nwindow.SAMPLES = '+JSON.stringify(l,null,0).replace(/\},\{"id"/g,'},\n{"id"')+';\n')"""
    songs = [S1, S2, S3, S4]; subprocess.run(['node', '-e', js], input=json.dumps(songs), text=True, cwd=os.path.join(HERE, '..'), check=True)
    js = "const fs=require('fs');const S=eval(fs.readFileSync('web/engine.js','utf8').replace('const Song =','globalThis.Song =').split('function wrapCore')[0]+';Song');globalThis.window={};eval(fs.readFileSync('web/samples.js','utf8'));" \
         "console.log(JSON.stringify(window.SAMPLES.map(v=>S.make({...v,l:[...new Uint16Array(Uint8Array.from(atob(v.l),c=>c.charCodeAt(0)).buffer)]}))))"
    rows = json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, cwd=os.path.join(HERE, '..'), check=True).stdout); at = [0]
    for r in rows: at.append(at[-1] + len(r))
    with open(os.path.join(HERE, 'samples.h'), 'w') as h:
        h.write('/* The four sample songs of a new SP-1, each one as a row of numbers, see obj_make() in core.c. Made by samples.py: do not edit them here */\n#define NSAMPLES %d\n' % len(rows))
        h.write('static const int SAMPLE_AT[NSAMPLES + 1] = { %s };\nstatic const uint16_t SAMPLES[] = {\n' % ', '.join(map(str, at)))
        for r in rows: h.write(''.join('  ' + ' '.join('%d,' % n for n in r[i:i + 32]) + '\n' for i in range(0, len(r), 32)))
        h.write('};\n')
    for s in songs: print(f"{s['name']:14} {len(s['l']):5} numbers, {len(set(s['l'][2:2 + s['l'][1]]))} parts, {s['end'] / 16 * 240 / s['g'][0]:.0f} s")
