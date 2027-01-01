"""A hunt on the page: random fingers and keys on everything that can be pushed, files of all kinds, other screen sizes, reloads. No fault of the page may come.
python3 monkeypage.py [seed] [actions] [wide] [few] [mic]   wide: a computer and not a phone; few: a new visitor; mic: a microphone that hears a tone"""
from look import *; import random, sys, json, struct, wave, numpy as np
seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1; N = int(sys.argv[2]) if len(sys.argv) > 2 else 400; wide = 'wide' in sys.argv; few = 'few' in sys.argv; r = random.Random(seed)
D = '/tmp/stemless_monkey/'; os.makedirs(D, exist_ok=True); SR = 22050; t = np.arange(9 * SR) / SR
def pcm(path, x):
    w = wave.open(path, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes()); w.close(); return path
def midi_file(path, rr):                          # a small MIDI file with a bass, a tune and drums
    ev = [(0, [0xFF, 0x51, 3, 7, 161, 32]), (0, [0xC1, 33]), (0, [0xC3, 73])]
    for i in range(rr.choice([16, 64, 200])):
        a = i * 240
        for ch, n in ((1, 36 + rr.randrange(12)), (3, 60 + rr.randrange(14)), (9, rr.choice([36, 38, 42]))): ev += [(a, [0x90 | ch, n, 90]), (a + 200, [0x80 | ch, n, 0])]
    ev.sort(key=lambda e: e[0]); d = []; at = 0
    for a, m in ev:
        n = a - at; at = a; q = [n & 127]; n >>= 7
        while n: q.insert(0, n & 127 | 128); n >>= 7
        d += q + m
    d += [0, 0xFF, 0x2F, 0]; open(path, 'wb').write(b'MThd' + struct.pack('>IHHH', 6, 0, 1, 480) + b'MTrk' + struct.pack('>I', len(d)) + bytes(d)); return path
FILES = [pcm(D + 'end.wav', np.where(t > 8.9, .8 * np.sin(2 * np.pi * 500 * t), 0)), pcm(D + 'short.wav', .5 * np.sin(2 * np.pi * 300 * t[:SR])), pcm(D + 'noise.wav', .6 * np.random.default_rng(1).uniform(-1, 1, len(t))), midi_file(D + 'a.mid', random.Random(1)), midi_file(D + 'b.mid', random.Random(2)), D + 'junk.mid', D + 'text.txt', D + 'song.json', D + 'words.lrc']
open(D + 'junk.mid', 'wb').write(b'MThd' + bytes(random.Random(3).randrange(256) for _ in range(300))); open(D + 'text.txt', 'w').write('this is no music\n' * 5); open(D + 'song.json', 'w').write(json.dumps(dict(songs=[dict(name='x', p=[0] * 48, g=[120, 0, 0, 0, 0, 13, 0])]))); open(D + 'words.lrc', 'w').write('[00:01.00]one two\n[00:03.00]three\n')
KEYS = ['KeyZ', 'KeyX', 'KeyC', 'KeyS', 'KeyQ', 'KeyW', 'KeyP', 'BracketLeft', 'BracketRight', 'Digit1', 'Digit2', 'Digit3', 'Digit4', 'Space', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Escape', 'Enter', 'Tab', 'Minus', 'Equal', 'KeyF', 'Backspace', 'Comma']
PUSH = "button, summary, [role=radio], [role=tab], [role=button], .tab, label, [data-b], [data-k], [data-w], input[type=checkbox], input[type=range], select, textarea, input[type=text]"
with sync_playwright() as pw:
    mic = 'mic' in sys.argv; b = pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream']) if mic else None   # mic: a microphone that hears a tone
    v = Look(pw, 1360 if wide else 390, 900 if wide else 744, mobile=not wide, few=few, real=True, browser=b); p = v.p; errs = []; log = []
    def err(kind, text):
        if any(x in text for x in ('ERR_', 'favicon', 'NotAllowedError', 'No device selected', 'Must be handling a user gesture', 'play() request was interrupted')): return
        errs.append((kind, text[:400], list(log[-12:])))
    p.on('pageerror', lambda e: err('uncaught', str(e) + ' @ ' + (e.stack or '').split('\n')[1].strip()[:160] if (e.stack or '').count('\n') else str(e))); p.on('console', lambda m: err('console', m.text) if m.type == 'error' else None)
    p.on('filechooser', lambda fc: fc.set_files(r.choice(FILES)) if r.random() < .85 else fc.set_files([])); p.on('dialog', lambda d: d.dismiss() if r.random() < .5 else d.accept()); p.on('download', lambda d: d.cancel())
    def spots():                                  # what a finger can push now: the middle of each thing that is on the screen
        return p.evaluate("""q=>[...document.querySelectorAll(q)].filter(e=>!e.disabled&&!e.closest('a[href]')&&e.offsetParent!==null).map(e=>{const r=e.getBoundingClientRect();return [Math.round(r.x+r.width/2),Math.round(r.y+r.height/2),r.width,r.height,(e.id||e.dataset.b||e.dataset.k||e.className||e.tagName)+'']}).filter(a=>a[2]>3&&a[3]>3&&a[0]>=0&&a[1]>=0&&a[0]<innerWidth&&a[1]<innerHeight&&document.elementFromPoint(a[0],a[1]))""", PUSH)
    def push(x, y, ms=40):
        if wide: p.mouse.move(x, y); p.mouse.down(); p.wait_for_timeout(ms); p.mouse.up()
        else: v.cdp.send("Input.dispatchTouchEvent", dict(type="touchStart", touchPoints=[dict(x=x, y=y, id=1)])); p.wait_for_timeout(ms); v.cdp.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[]))
    for i in range(N):
        k = r.random()
        try:
            if k < .62:
                s = spots()
                if s: x, y, _, _, name = r.choice(s); log.append(('push', name[:30])); push(x, y, r.choice([30, 30, 60, 400, 1300]))
            elif k < .72:
                s = [q for q in spots() if q[4].startswith('fader') or 'fader' in q[4]] or spots()
                if s:
                    x, y, w_, h_, name = r.choice(s); log.append(('slide', name[:30])); y2 = y + r.uniform(-.5, .5) * h_
                    if wide: p.mouse.move(x, y); p.mouse.down(); p.mouse.move(x, y2, steps=5); p.mouse.up()
                    else:
                        v.cdp.send("Input.dispatchTouchEvent", dict(type="touchStart", touchPoints=[dict(x=x, y=y, id=1)]))
                        for j in range(1, 6): v.cdp.send("Input.dispatchTouchEvent", dict(type="touchMove", touchPoints=[dict(x=x, y=y + (y2 - y) * j / 5, id=1)])); p.wait_for_timeout(10)
                        v.cdp.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[]))
            elif k < .86: key = r.choice(KEYS); log.append(('key', key)); p.keyboard.down(key); p.wait_for_timeout(r.choice([20, 60, 300])); p.keyboard.up(key)
            elif k < .90: log.append(('scroll',)); p.mouse.wheel(0, r.choice([-600, -200, 200, 600, 2000]))
            elif k < .93: log.append(('two keys',)); a, b = r.sample(KEYS[:13], 2); p.keyboard.down(a); p.keyboard.down(b); p.wait_for_timeout(80); p.keyboard.up(a); p.keyboard.up(b)
            elif k < .95: w_, h_ = r.choice([(390, 744), (744, 390), (1360, 900), (320, 560), (820, 1180)]); log.append(('size', w_, h_)); p.set_viewport_size(dict(width=w_, height=h_))
            elif k < .97: log.append(('reload',)); p.reload(); p.wait_for_timeout(900); v.cdp = v.c.new_cdp_session(p)
            elif k < .985: log.append(('blur',)); p.evaluate("()=>{dispatchEvent(new Event('blur'));document.dispatchEvent(new Event('visibilitychange'))}")
            else: log.append(('wait',)); p.wait_for_timeout(1500)
        except Exception as e:
            if 'Target closed' in str(e) or 'has been closed' in str(e): print('the page closed:', str(e)[:200]); break
            log.append(('test trouble', str(e)[:80]))
        p.wait_for_timeout(r.choice([10, 30, 80, 200]))
    p.wait_for_timeout(1500); kinds = {}; from collections import Counter; did = Counter(l[1] if len(l) > 1 and l[0] in ('push', 'slide') else l[0] for l in log); print('      what the fingers did:', len(did), 'things, for example', did.most_common(45))
    for kind, text, l in errs: kinds.setdefault(text[:140], [0, l])[0] += 1
    for text, (n, l) in sorted(kinds.items(), key=lambda q: -q[1][0])[:12]: print(f'{n} x  {text}\n      before it: {l}')
    print(f'seed {seed}, {"wide" if wide else "phone"}{", new visitor" if few else ""}{", with a microphone" if mic else ""}: {N} actions, {len(errs)} faults of {len(kinds)} kinds'); v.b.close()
sys.exit(1 if errs else 0)
