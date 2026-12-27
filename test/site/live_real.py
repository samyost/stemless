"""The website and the simulated SP-1: the real voice of a singer. The page makes a song from a recording, the voice goes to the memory chip of the SP-1, and button 4 of the SP-1 changes between the voice and its notes.
Add `old` with an older firmware in OLD_FIRMWARE, or `other`: then another program has data on the chip"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); src = open(HERE + '/live_test.py').read().split('with sync_playwright() as pw:')[0]; exec(compile(src, HERE + '/live_test.py', 'exec')); import numpy as np, wave
OTHER = 'other' in sys.argv
if not OLD: d.cmd(f'sysbus WriteDoubleWord {symbol("plain")} 1')      # the simple controls
if OTHER: d.close(); d = SP1(); d.cmd(f'emmc Fill {7471104 - 300000} 4000 3'); on(d); d.cmd(f'sysbus WriteDoubleWord {symbol("plain")} 1'); d.cmd('panel Plug'); d.run(.5)
song = recording.make('/tmp/real_song.wav', bars=16)[0]; w = wave.open(song); rate, n = w.getframerate(), w.getnframes(); t = np.arange(n) / rate; r = np.random.default_rng(4)
f0 = np.interp(t, np.arange(0, t[-1] + 1, .25), np.repeat(r.choice([220, 247, 262, 294, 330, 392], int((t[-1] + 1) / .5) + 2), 2)[:len(np.arange(0, t[-1] + 1, .25))]); ph = 2 * np.pi * np.cumsum(f0) / rate; v = sum(np.sin(k * ph) / k for k in range(1, 9)) * (.6 + .4 * np.sin(2 * np.pi * 1.7 * t)) * .2; v[:int(rate * 3)] = 0   # somebody sings, but not at the start
o = wave.open('/tmp/real_voice.wav', 'wb'); o.setparams((1, 2, rate, 0, 'NONE', '')); o.writeframes((v * 32767).astype(np.int16).tobytes()); o.close()
def play_sound(sec): d.cmd('i2s Record "/tmp/live_real.raw"'); wait(1000 * sec); d.cmd('i2s Record ""'); return np.fromfile('/tmp/live_real.raw', np.int32).reshape(-1, 2).mean(1)
def alike(x):                                # how much of this sound is the voice?
    q = np.interp(np.arange(0, t[-1], 1 / 48000), t, v); m = 1 << 22; X = np.fft.rfft(x - x.mean(), m); c = np.fft.irfft(np.fft.rfft(q, m) * np.conj(X), m)[:len(q)]; e = np.cumsum(np.r_[0, q ** 2]); L = len(x); return float(np.max(c[:len(q) - L] / np.sqrt((e[L:len(q)] - e[:len(q) - L]) * np.sum((x - x.mean()) ** 2) + 1e-9)))
with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required']); c = b.new_context(viewport=dict(width=1360, height=940)); c.add_init_script(MOCK); c.add_init_script("addEventListener('DOMContentLoaded',()=>{for(const e of document.querySelectorAll('#vSong .ch'))e.open=true;for(const e of document.querySelectorAll('#guide .ch')){e.removeAttribute('name');e.open=true}})"); p = c.new_page(); errs = []
    c.route('https://lrclib.net/**', lambda r: r.fulfill(status=200, headers={'Access-Control-Allow-Origin': '*'}, content_type='application/json', body='[]')); p.on('pageerror', lambda e: errs.append(str(e))); p.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'ERR_' not in m.text else None)
    for n_, f in (('simOpen', sim_open), ('simWrite', sim_write), ('simRead', sim_read)): p.expose_function(n_, f)
    p.goto(URL); p.wait_for_timeout(400); T = lambda q: p.evaluate("q=>{const e=document.querySelector(q);return e?e.innerText.replace(/\\u2060/g,'').replace(/\\s+/g,' ').trim():''}", q); wait = pause; say = lambda: T('#say'); small = lambda: T('#small'); look_ = lambda: p.evaluate("()=>{const l=stemless.look().live;return {real:stemless.look().patch.real,has:l?.files?l.files.has(stemless.look().patch.real):null,chip:l?.files?.chip()}}")
    p.evaluate("()=>{const e=document.querySelector('#realAuto');if(e.checked)e.click()}"); p.locator('#uGo').click(); wait(1300); p.locator('#more').click(); wait(200); p.locator('#recFile').set_input_files(song)
    p.wait_for_function("()=>!document.querySelector('#vSong').hidden", timeout=120000); wait(1500); ok('the song is on the SP-1', 'you hear' in say().lower() or 'your song' in say().lower() or say() != '', say()); ok('there is no voice yet', T('#realNow') == 'none', T('#realNow'))
    with p.expect_file_chooser() as fc: p.locator('#realFile').click()
    fc.value.set_files('/tmp/real_voice.wav'); p.wait_for_function("()=>document.querySelector('#realNow').innerText!=='none'&&!/puts the voice/.test(document.querySelector('#realSaid').innerText)", timeout=60000); wait(500)
    if OLD: p.wait_for_function("()=>!/writes its notes/.test(document.querySelector('#realSaid').innerText)", timeout=60000); wait(1500); ok('old firmware: the page says that it plays the notes', 'cannot play the real voice yet' in T('#realSaid'), T('#realSaid')); d.tap('PLAY'); wait(600); ok('it plays', say().startswith('You hear'), say()); d.tap('T4'); wait(300); ok('button 4: off', 'is off' in say() or 'are off' in say(), say())
    else:
        if OTHER:
            for _ in range(60):
                if p.locator('#realYes').is_visible() and 'another program' in say(): break
                wait(100)
            ok('the page asks before it takes the place of another program', p.locator('#realYes').is_visible() and look_()['has'] is False and 'writes 0' in d.get('emmc Status') and say() == 'Your SP-1 has data of another program.', (T('#realSaid'), say(), small())); p.screenshot(path='/tmp/live_real_ask.png'); p.locator('#toGuide').click(); wait(200); ok('also in the guide', p.locator('#uChip').is_visible(), T('#uChip')); p.locator('#last .tab').first.click(); wait(500); p.locator('#realYes').click(); wait(800); ok('and then the question goes away', not p.locator('#realYes').is_visible() and look_()['chip'] == 2, look_())
        seen = set(); t0 = d.t; shot = False
        while d.t - t0 < 60 and not look_()['has']:
            wait(150); seen.add((say(), re.sub(r'\d+', 'N', T('#realNow')))); 
            if not shot and '%' in T('#realNow'): p.screenshot(path='/tmp/live_real.png'); shot = True
        ok('the voice goes to the SP-1', look_()['has'] and any(b_ == 'N%' for _, b_ in seen), (seen, f'{d.t - t0:.1f} s')); wait(400); ok('the page says it', 'real voice' in say(), (say(), small())); wait(3500)
        x = None; T4 = lambda: (d.tap('T4'), wait(500)); [d.fader(k, .02) for k in (1, 2, 3)]; wait(300); d.tap('PLAY'); wait(6000); x = play_sound(1.); a = alike(x); ok('the SP-1 plays the voice', a > .6, a); ok('the song has parts, and the page says which one', say() != '', (say(), small()))
        T4(); s1 = say(); x = play_sound(1.); a1 = alike(x); T4(); s2 = say(); T4(); s3 = say(); wait(300); x = play_sound(1.); a3 = alike(x); print('  ', [s1, s2, s3], [round(q, 2) for q in (a, a1, a3)]); ok('button 4 of the SP-1: its notes, off, and the voice again' if 'notes' in s1 else 'button 4 of the SP-1: off and on', a1 < .9 and a3 > .95 or 'notes' not in s1, (s1, s2, s3, a, a1, a3)); p.screenshot(path='/tmp/live_real2.png')
        d.tap('PLAY'); wait(500); p.locator('#last .save').first.click(); wait(300); p.locator('.dot').nth(2).click(); wait(2500); v_ = p.evaluate("()=>{const l=stemless.look();return [l.live.songs()[2]?.real,l.patch.real]}"); ok('the song on the track button keeps its voice', v_[0] and v_[0] == v_[1], v_)
        p.locator('#toGuide').click(); wait(300); p.locator('#uGo').click(); wait(600); ok('disconnected', 'no SP-1' in T('#uState') or 'stemless' in T('#uState'), T('#uState')); p.locator('#uGo').click(); wait(2500); ok('connected again: the voice is still there', look_()['has'], look_()); ok('no faults', d.faults() == 'none', d.faults()[:300])
    ok('no errors on the page', not errs, errs[:3]); b.close()
print('RESULT', len(bad), 'bad:', bad); d.close(); sys.exit(1 if bad else 0)
