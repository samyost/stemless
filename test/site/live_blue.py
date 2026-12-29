"""The website and the simulated SP-1 with simulated Bluetooth headphones: the page connects them, shows their name, and records a sound while the song plays on. Add `old` with an older firmware in OLD_FIRMWARE.
It needs the recordings of ../mouth.py in /tmp/mouth. The simulated SP-1 must run as fast as the real one, so do not start other work at the same time"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); src = open(HERE + '/live_test.py').read().split('with sync_playwright() as pw:')[0]; exec(compile(src, HERE + '/live_test.py', 'exec')); import numpy as np; from singer import FAKE, SLOW, rec, alike, in_time; F = float(os.environ.get('SPEED', .5))      # the simulated SP-1 and the microphone of the page run at this part of the usual speed, so that also a slow computer can do it
clock = [time.time(), d.t]; slow = [0.]
def sim_read():                              # not faster than this
    d.run(.025); ahead = (d.t - clock[1]) / F - (time.time() - clock[0])
    if ahead > 0: time.sleep(min(ahead, .05))
    elif ahead < -.25: slow[0] -= ahead; clock[0], clock[1] = time.time(), d.t
    return None if sim['lost'] else d.cmd('usbd Take').strip()
with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required']); c = b.new_context(viewport=dict(width=1360, height=940)); c.add_init_script(MOCK); c.add_init_script(SLOW.replace('SPEED', str(F))); c.add_init_script(FAKE); c.add_init_script("addEventListener('DOMContentLoaded',()=>{for(const e of document.querySelectorAll('#vSong .ch'))e.open=true;for(const e of document.querySelectorAll('#guide .ch')){e.removeAttribute('name');e.open=true}})"); p = c.new_page(); errs = []
    p.on('pageerror', lambda e: errs.append(str(e))); p.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'ERR_' not in m.text else None)
    for n, f in (('simOpen', sim_open), ('simWrite', sim_write), ('simRead', sim_read)): p.expose_function(n, f)
    p.goto(URL); p.wait_for_timeout(400); T = lambda q: p.evaluate("q=>{const e=document.querySelector(q);return e?e.innerText.replace(/\\u2060/g,'').replace(/\\s+/g,' ').trim():''}", q); wait = pause; say = lambda: T('#say'); small = lambda: T('#small')
    dots = lambda: p.evaluate("()=>[...document.querySelectorAll('.ver')].map(e=>e.hidden?'':[...e.querySelectorAll('i')].map(i=>i.className==='is'?'x':i.className==='to'?'>':'-').join(''))"); names = lambda: [T(f'[data-b="{n}"]') for n in range(4)]; hum = lambda: p.evaluate('()=>stemless.hum.on'); btn = lambda n: p.locator(f'[data-b="{n}"]').click()
    clock[:] = [time.time(), d.t]; box = lambda: (T('#uEar'), [T(f'#uBlue button:nth-of-type({n})') if p.locator('#uBlue button').nth(n - 1).is_visible() else '' for n in (1, 2)]); radio = lambda: d.get('radio Status')
    d.cmd('radio Device "my buds" "112233445566" 0x240418 -50 true true'); d.cmd('radio Device "a speaker" "e1e2e3e4e5e6" 0x240414 -60 true false'); p.locator('#uGo').click(); wait(1500); ready('Night walk'); wait(700)
    if OLD: ok('an old firmware: the page has no Bluetooth', not p.locator('#uBlue').is_visible()); d.press('MINUS'); d.press('PLUS'); wait(1200); d.release('PLUS'); d.release('MINUS'); wait(300)
    else:
        ok('the page has a part for the headphones', p.locator('#uBlue').is_visible() and T('#uBlue summary').startswith('bluetooth headphones'), T('#uBlue summary')); p.locator('#uBlue summary').click(); wait(200); ok('it knows none', box()[0] == 'pairing mode first' and box()[1] == ['search', ''], box())
        d.tap('PLAY'); wait(500); p.locator('#uBlue button').first.click(); seen = []
        for _ in range(60):
            wait(200); x = box(); seen.append(x) if x not in seen else None
            if x[0] == 'my buds' and x[1][0] == 'disconnect': break
        ok('it searches, and it finds them', seen[-1] == ('my buds', ['disconnect', 'other headphones']) and any(q[0] == 'searching' and q[1] == ['stop', ''] for q in seen) and ('connecting my buds', ['stop', '']) in seen, seen); wait(1300); ok('the state at the top', 'on my buds' in T('#uState'), T('#uState')); ok('the SP-1 says the same', radio() == 'connected plays my buds', radio())
        # a beat, while the song plays on in the headphones
        loud = lambda t=.4: (d.cmd('i2s Record "/tmp/blue.raw"'), wait(1000 * t), d.cmd('i2s Record ""'), np.abs(np.frombuffer(open('/tmp/blue.raw', 'rb').read(), dtype=np.int32).astype(float)).max())[-1]; got = 0; info = []
        for k in in_time()[:3]:
            t, x = rec('mouth', k); q = STARTS(p)['Night walk']; bpm = round(t['song']); q['g'][0] = bpm; q['g'][1] = 0; p.locator('#fileIn').set_input_files(dict(name='x.json', mimeType='application/json', buffer=json.dumps(dict(songs=[q])).encode())); wait(900); p.evaluate("()=>{window.lateBy=.2}"); p.locator('#hum').click(); wait(200); btn(3); bar = p.evaluate("([b,r,at])=>singNow(b,r,at)", [x, t['rate'], t['at'] or 0]); wait(700); a = loud(); on = p.evaluate("()=>stemless.hum.song"); wait(1000 * (t['end'] - (t['at'] or 0)) - 1100 + 200); btn(3); wait(1400)
            good, x_ = alike(k, bpm, p.evaluate("()=>stemless.look().patch.m"), 3, bar); got += good; info.append((good, x_, p.evaluate("()=>stemless.hum.late"), on, a > 2 ** 20))
        ok('the song plays on while he records', all(q[3] and q[4] for q in info), info); ok('the beats are at their places, also 0.2 s late', got >= 2, info); ok('the page asks if it is late', 'earlier' in small(), (say(), small())); m = p.evaluate("()=>stemless.look().patch.m.slice()"); d.tap('RDN'); wait(1500); m2 = p.evaluate("()=>stemless.look().patch.m.slice()"); ok('one push of the real rocker moves it', m2 != m and say().endswith(' 1 step earlier'), (say(), small()))
        # off, on, other headphones, and headphones that go away
        p.locator('#uBlue button').first.click(); wait(900); ok('off', box() == ('my buds', ['connect', 'other headphones']) and radio() == 'off', (box(), radio())); p.locator('#uBlue button').first.click(); wait(400); a = box(); wait(2600); ok('on: it calls them', a == ('calling my buds', ['stop', 'other headphones']) and radio() == 'connected plays my buds', (a, box(), radio()))
        d.cmd('radio Device "a speaker" "e1e2e3e4e5e6" 0x240414 -60 true true'); p.locator('#uBlue button').nth(1).click(); wait(7500); ok('another one', box()[0] == 'a speaker' and radio() == 'connected plays a speaker', (box(), radio()))
        d.cmd('radio Device "a speaker" "e1e2e3e4e5e6" 0x240414 -60 false false'); wait(1200); ok('it goes away: the music stops', box()[0] == 'calling a speaker' and p.evaluate("()=>stemless.look().patch&&document.querySelector('#pi').getAttribute('d').startsWith('M4 2')"), (box(), say())); p.locator('#uBlue button').first.click(); wait(500); ok('stop', box()[0] == 'a speaker', box())
        d.cmd('radio Dead true'); p.locator('#uBlue button').first.click(); wait(9200); a = box(); ok('a chip that does not answer', a == ('fault: bluetooth chip', ['connect', 'other headphones']), a); d.press('MINUS'); wait(60); d.press('PLUS'); wait(500); a = [x for x in d.lights()[4:]]; d.release('PLUS'); d.release('MINUS'); ok('minus + plus on the SP-1: the side lights get full', sum(a) > 20, a)
    ok('no errors on the page', not errs, errs[:3]); ok('no faults', d.faults() == 'none', d.faults()[:300]); b.close()
print('RESULT', len(bad), 'bad:', bad); d.close(); sys.exit(1 if bad else 0)
