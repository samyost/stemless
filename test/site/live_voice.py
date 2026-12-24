"""The website and the simulated SP-1: the versions of a sound, and the microphone of the page while a real SP-1 plays. Add `old` with an older firmware in OLD_FIRMWARE.
It needs the recordings of ../mouth.py in /tmp/mouth. The simulated SP-1 must run as fast as the real one, so do not start other work at the same time"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); src = open(HERE + '/live_test.py').read().split('with sync_playwright() as pw:')[0]; exec(compile(src, HERE + '/live_test.py', 'exec')); import numpy as np; from singer import FAKE, rec, alike, in_time
clock = [time.time(), d.t]; slow = [0.]
def sim_read():                              # not faster than a real SP-1
    d.run(.025); ahead = (d.t - clock[1]) - (time.time() - clock[0])
    if ahead > 0: time.sleep(min(ahead, .05))
    elif ahead < -.25: slow[0] -= ahead; clock[0], clock[1] = time.time(), d.t
    return None if sim['lost'] else d.cmd('usbd Take').strip()
with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required']); c = b.new_context(viewport=dict(width=1360, height=940)); c.add_init_script(MOCK); c.add_init_script(FAKE); p = c.new_page(); errs = []
    p.on('pageerror', lambda e: errs.append(str(e))); p.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'ERR_' not in m.text else None)
    for n, f in (('simOpen', sim_open), ('simWrite', sim_write), ('simRead', sim_read)): p.expose_function(n, f)
    p.goto(URL); p.wait_for_timeout(400); T = lambda q: p.evaluate("q=>{const e=document.querySelector(q);return e?e.innerText.replace(/\\u2060/g,'').replace(/\\s+/g,' ').trim():''}", q); wait = pause; say = lambda: T('#say'); small = lambda: T('#small')
    dots = lambda: p.evaluate("()=>[...document.querySelectorAll('.ver')].map(e=>e.hidden?'':[...e.querySelectorAll('i')].map(i=>i.className==='is'?'x':i.className==='to'?'>':'-').join(''))"); names = lambda: [T(f'[data-b="{n}"]') for n in range(4)]; hum = lambda: p.evaluate('()=>stemless.hum.on'); btn = lambda n: p.locator(f'[data-b="{n}"]').click()
    clock[:] = [time.time(), d.t]; p.locator('#uGo').click(); wait(1200); ready('Night walk'); wait(900); d.tap('PLAY'); wait(900); ok('it plays', say() == 'You hear your song.' and dots() == [''] * 4, (say(), dots(), names()))
    if OLD:
        p.locator('#hum').click(); wait(200); ok('old firmware: the page says why there is no microphone', hum() == '' and say() == 'Your SP-1 has an old version.', (say(), hum()))
        o = p.evaluate("""()=>{const v=window.stemless.mine();v.v=[[1,...v.p.slice(12,24).map((x,i)=>i>9?0:x),1,0,0,0]];v.u=[1<<4,0,0];return JSON.stringify({songs:[v]})}"""); p.locator('#fileIn').set_input_files(dict(name='two.json', mimeType='application/json', buffer=o.encode())); wait(400); ok('and why it cannot play a song with versions', say() == 'Your SP-1 has an old version.', say())
    else:
        # versions with the real buttons, and with the lights of the page
        d.press('RUP'); wait(500); ok('the rocker is held: the page shows the versions', names() == ['1 of 1'] * 4 and say() == 'Now push a sound.', (names(), say())); d.press('T2'); wait(1300); d.release('T2'); wait(200); ok('one more version', say().endswith('have 2 versions now.') and dots()[1] == '-x', (say(), dots())); d.release('RUP'); wait(300)
        d.press('T2'); wait(200); d.fader(2, .05); wait(300); d.release('T2'); wait(400); chord = T('#say'); p.locator('.ver').nth(1).click(); wait(150); a = dots()[1]; wait(2700); ok('a push on the lights: the SP-1 changes it at the next bar', a in ('>x', 'x-') and dots()[1] == 'x-' and say().endswith('version 1 of 2.'), (a, dots(), say())); d.press('FUNC'); wait(150); d.release('FUNC'); wait(200); d.tap('FUNC'); wait(300)
        # the microphone: the SP-1 gets silent at the bar, and then it plays the beat
        loud = lambda t=.4: (d.cmd('i2s Record "/tmp/live.raw"'), wait(1000 * t), d.cmd('i2s Record ""'), np.abs(np.frombuffer(open('/tmp/live.raw', 'rb').read(), dtype=np.int32).astype(float)).max())[-1]
        for k in in_time()[:3]:   # somebody who makes a beat in the tempo of the song
            t, x = rec('mouth', k); q = STARTS(p)['Night walk']; bpm = round(t['song']); q['g'][0] = bpm; q['g'][1] = 0; p.locator('#fileIn').set_input_files(dict(name='x.json', mimeType='application/json', buffer=json.dumps(dict(songs=[q])).encode())); wait(900); p.locator('#hum').click(); wait(200); ok('the page asks for the sound', hum() == 'pick' and say() == 'Now choose a sound.', (hum(), say())); a = loud(.2); slow[0] = 0; btn(3); bar = p.evaluate("([b,r,at])=>singNow(b,r,at)", [x, t['rate'], t['at'] or 0]); wait(150); q = loud(.3); ok('the SP-1 is silent', a > 2 ** 21 and q < 2 ** 12, (a, q)); ok('what he does now', say() in ('Now sing your melody.', 'Now make your beat.') and small().endswith('Push Stop at the end, and it repeats.'), (say(), small()))
            wait(1000 * (t['end'] - (t['at'] or 0)) - 500); btn(3); wait(1400); ok('and then it plays the beat', hum() == '' and say() == 'The drums play your beat.' and names()[3] == 'Drums' and loud() > 2 ** 21, (say(), names(), hum())); print('      late', p.evaluate('()=>stemless.hum.late'), 'slower than real', round(slow[0], 2))
            good, info = alike(k, bpm, p.evaluate("()=>stemless.look().patch.m"), 3, bar); ok('nearly the same hits as from the recording alone, at the same place in the bar', good, info)
        ok('the page shows the versions of the SP-1', dots()[3] == '-x', dots()); p.locator('#hum').click(); wait(150); btn(1); p.wait_for_function("()=>stemless.hum.on==='rec'", timeout=9000); wait(500); p.locator('#hum').click(); wait(400); ok('the cross: the sound comes back', hum() == '' and loud() > 2 ** 21, hum())
        d.tap('FUNC'); wait(200); d.press('T1'); wait(1400); d.release('T1'); wait(1500); v = p.evaluate("()=>{const v=stemless.look().live.songs()[0];return v&&{v:v.v,u:v.u}}"); ok('saved on the SP-1, and the page has all versions', v and len(v['v']) == 1 and v['u'][0] >> 12 & 3 == 1, v and (len(v['v']), v['u']))
        d.tap('PLAY'); wait(500); p.locator('#hum').click(); wait(150); btn(0); t, x = rec('mouth', 4); p.evaluate("([b,r,at])=>singNow(b,r,at)", [x, t['rate'], 0]); wait(1000 * t['end'] + 100); btn(0); wait(1600); ok('while the SP-1 is stopped, he makes his own time', say() == 'The drums play your beat.' and names()[0] == 'Drums', (say(), small()))
    ok('no errors on the page', not errs, errs[:3]); b.close()
print('RESULT', len(bad), 'bad:', bad); d.close(); sys.exit(1 if bad else 0)
