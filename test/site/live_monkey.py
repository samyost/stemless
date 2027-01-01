"""A hunt: the website with the simulated SP-1, and random fingers on both: on everything that can be pushed on the page, and on the buttons and faders of the SP-1. Also a cable that goes out and comes in.
No fault of the page, no fault of the SP-1, no gap in its sound, and at the end the two still talk. python3 live_monkey.py [seed] [actions]"""
import os, sys, random; HERE = os.path.dirname(os.path.abspath(__file__)); src = open(HERE + '/live_test.py').read().split('with sync_playwright() as pw:')[0]; exec(compile(src, HERE + '/live_test.py', 'exec'))
nums = [int(a) for a in sys.argv[1:] if a.isdigit()]; seed = nums[0] if nums else 1; N = nums[1] if len(nums) > 1 else 150; r = random.Random(seed)
PUSH = "button, summary, [role=radio], [role=tab], [role=button], .tab, label, [data-b], [data-k], [data-w], input[type=checkbox], input[type=range], select"
KEYS = ['KeyZ', 'KeyX', 'KeyC', 'KeyS', 'KeyQ', 'Digit1', 'Digit2', 'Digit3', 'Digit4', 'Space', 'ArrowUp', 'ArrowDown', 'Escape', 'Enter', 'BracketLeft']; BTN = ['T1', 'T2', 'T3', 'T4', 'PLAY', 'MINUS', 'PLUS', 'RDN', 'RUP', 'FUNC']
with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required']); c = b.new_context(viewport=dict(width=1360, height=940)); c.add_init_script(MOCK); p = c.new_page(); errs = []; log = []; down = set()
    def err(text):
        if not any(x in text for x in ('ERR_', 'favicon', 'NotAllowedError', 'Must be handling a user gesture')): errs.append((text[:300], list(log[-12:])))
    p.on('pageerror', lambda e: err('uncaught ' + str(e) + ' @ ' + ((e.stack or '').split('\n')[1].strip()[:160] if (e.stack or '').count('\n') else ''))); p.on('console', lambda m: err(m.text) if m.type == 'error' else None)
    p.on('filechooser', lambda fc: fc.set_files([])); p.on('dialog', lambda q: q.dismiss()); p.on('download', lambda q: q.cancel())
    for n, f in (('simOpen', sim_open), ('simWrite', sim_write), ('simRead', sim_read)): p.expose_function(n, f)
    def rest(ms):                                 # this time on the page. The SP-1 has it too, also when the page does not read from it
        t0 = d.t; p.wait_for_timeout(ms)
        if d.t - t0 < ms / 2000: d.run(ms / 1000 - (d.t - t0))
    p.goto(URL); p.wait_for_timeout(500); T = lambda q: p.evaluate("q=>{const e=document.querySelector(q);return e?e.innerText.replace(/\\u2060/g,'').replace(/\\s+/g,' ').trim():''}", q); p.locator('#uGo').click(); pause(1200); ok('connected', T('#uGo') == 'disconnect', T('#uGo')); t00 = time.time()
    def spots():                                  # what a finger can push now. Not the button that starts the updater: the simulated SP-1 has none
        return p.evaluate("""q=>[...document.querySelectorAll(q)].filter(e=>!e.disabled&&!e.closest('a[href]')&&e.offsetParent!==null&&e.dataset.u!=='boot').map(e=>{const r=e.getBoundingClientRect();return [Math.round(r.x+r.width/2),Math.round(r.y+r.height/2),r.width,r.height,(e.id||e.dataset.b||e.dataset.k||e.dataset.u||e.className||e.tagName)+'']}).filter(a=>a[2]>3&&a[3]>3&&a[0]>=0&&a[1]>=0&&a[0]<innerWidth&&a[1]<innerHeight&&document.elementFromPoint(a[0],a[1]))""", PUSH)
    for i in range(N):
        k = r.random()
        try:
            if k < .42:
                s = spots()
                if s: x, y, _, _, name = r.choice(s); log.append(('push', name[:30])); p.mouse.move(x, y); p.mouse.down(); p.wait_for_timeout(r.choice([30, 30, 60, 400, 1300])); p.mouse.up()
            elif k < .50:
                s = [q for q in spots() if 'fader' in q[4]]
                if s: x, y, _, h_, name = r.choice(s); log.append(('slide', name[:30])); p.mouse.move(x, y); p.mouse.down(); p.mouse.move(x, y + r.uniform(-.5, .5) * h_, steps=4); p.mouse.up()
            elif k < .58: key = r.choice(KEYS); log.append(('key', key)); p.keyboard.down(key); p.wait_for_timeout(r.choice([20, 60, 300])); p.keyboard.up(key)
            elif k < .80:                         # a finger on the SP-1 itself
                n = r.choice(BTN)
                if n in down: d.release(n); down.discard(n); log.append(('sp1 up', n))
                elif len(down) < 2 and not ({n} | down) >= {'T1', 'T4'}: d.press(n); down.add(n); log.append(('sp1 down', n))
            elif k < .90: f = r.randrange(1, 5); d.fader(f, r.random()); log.append(('sp1 fader', f))
            elif k < .93: [d.release(n) for n in sorted(down)]; down.clear(); log.append(('sp1 all up',))
            elif k < .96:                         # the cable goes out, and comes in again
                log.append(('cable',)); sim['lost'] = True; rest(r.choice([200, 800])); sim['lost'] = False; p.evaluate("serialMock.dispatchEvent(new Event('connect'))"); rest(1500)
            elif k < .98: log.append(('reload',)); p.reload(); sim['open'] = False; p.wait_for_timeout(700); p.evaluate("window.granted=true"); rest(1500)
            else: log.append(('wait',)); rest(1500)
        except Exception as e:
            if 'closed' in str(e): print('the page closed:', str(e)[:200]); break
            log.append(('test trouble', str(e)[:80]))
        if 'FUNC' in down and r.random() < .4: d.release('FUNC'); down.discard('FUNC')      # 3 seconds would turn it off
        rest(r.choice([30, 80, 200, 400]))
        if i % 25 == 24: print(f'      {i + 1} actions, {time.time() - t00:.0f} s, the SP-1 at {d.t:.0f} s, faults of the page: {len(errs)}', flush=True)
        if 'running False' in d.get('i2s Status') or d.get('power History').endswith('sleeps;'):
            [d.release(n) for n in sorted(down)]; down.clear(); d.run(.1); d.press('FUNC'); d.run(1.9); d.release('FUNC'); d.run(.3); log.append(('sp1 on again',)); rest(1500)
    [d.release(n) for n in sorted(down)]; rest(800); kinds = {}
    for text, l in errs: kinds.setdefault(text[:140], [0, l])[0] += 1
    for text, (n, l) in sorted(kinds.items(), key=lambda q: -q[1][0])[:10]: print(f'{n} x  {text}\n      before it: {l}')
    ok(f'{N} random actions on the page and on the SP-1 (seed {seed}): no fault of the page', not errs, len(errs)); ok('no fault of the SP-1', d.faults() == 'none', d.faults()[:300]); ok('no gap in its sound', 'loud 0 ' in d.get('i2s Status'), d.get('i2s Status'))
    if T('#uGo') != 'disconnect': p.evaluate("window.granted=true"); p.locator('#toGuide').click() if not p.locator('#uGo').is_visible() else None; p.wait_for_timeout(300); p.locator('#uGo').click(); rest(2500)
    st = T('#uState'); ok('at the end, the page and the SP-1 still talk', T('#uGo') == 'disconnect' and 'version' in st, (T('#uGo'), st)); b.close()
print('RESULT', len(bad), 'bad:', bad); d.close(); sys.exit(1 if bad else 0)
