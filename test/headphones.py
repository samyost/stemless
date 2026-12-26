"""Record one sound while the song plays on, with headphones. The made-up people of mouth.py hear the song late, as with Bluetooth, and they make their beat in time with what they hear. python3 headphones.py"""
from look import *; from singer import FAKE, rec, alike, in_time, played
check = Check("recording with headphones")
METER = "window.meter=()=>{const x=new Float32Array(8192);window.ana.getFloatTimeDomainData(x);return Math.sqrt(x.reduce((p,v)=>p+v*v,0)/8192)};"
with sync_playwright() as pw:
    v = Look(pw, 390, 744, init=FAKE + METER); mic = lambda: (v.p.locator('#hum').tap(), v.wait(200)); H = lambda k: v.p.evaluate("k=>stemless.hum[k]", k); loops = lambda: v.p.evaluate("()=>stemless.look().patch.m"); many = in_time()
    def song(bpm):
        q = STARTS(v.p)['Night walk']; q['g'][0] = bpm; q['g'][1] = 0; v.p.locator('#fileIn').set_input_files(dict(name='x.json', mimeType='application/json', buffer=json.dumps(dict(songs=[q])).encode())); v.wait(300); v.tap(PLAY) if v.icon() == 'play' else None; v.wait(500)
    def one(k, c=3):                         # a full recording. Returns: did the song play on, how loud it was, what the display said, and is the beat at its place
        t, b = rec('mouth', k); song(round(t['song'])); mic(); v.tap(c); v.p.wait_for_function("()=>stemless.hum.on==='wait'"); v.p.wait_for_function("()=>stemless.hum.song!==undefined", timeout=9000); a = v.small(); bar = v.p.evaluate("([b,r,at])=>singNow(b,r,at)", [b, t['rate'], t['at']]); v.wait(700); loud = v.p.evaluate("()=>meter()"); small = v.small(); on = H('song')
        v.wait(1000 * (t['end'] - t['at']) - 760 + 1000 * v.p.evaluate("()=>window.lateBy||0")); v.tap(c); v.p.wait_for_function("()=>!stemless.hum.on", timeout=9000); v.wait(400); good, x = alike(k, round(t['song']), loops(), c, bar); return dict(on=on, loud=loud, wait=a, small=small, say=v.say(), heard=v.p.evaluate("()=>{const q=stemless.hum.heard;return q&&[q.t,q.sure,q.next,q.loud]}"), good=good, x=x, late=H('late'), bar=bar)
    # with headphones: the song plays on
    r = one(many[0]); check("the song plays on", r['on'] is True and r['loud'] > .01, r); check("the display says it", r['wait'] == 'The song plays on, and you start.' and r['small'] == 'Push (Bass) at the end, and it repeats.'.replace('(Bass)', v.p.evaluate("()=>document.querySelector('[data-b=\"3\"]').textContent")) or 'at the end, and it repeats.' in r['small'] and 'headphones' not in r['small'], r['wait'], r['small']); check("the beat is at its place", r['good'], r)
    check("then it asks if it is late", v.small() == 'Is it late? Push (the rocker down). Is it early? Push (the rocker up).', v.say(), v.small())
    # one push of the rocker moves it
    v.wait(1200)                             # the page saves its state once each second
    a = played(loops(), 3, 0); n = len(v.state().get('v') or []); v.tap(DN); v.wait(450); b = played(loops(), 3, 0); check("the rocker down: one step earlier", b[0] == a[0] and b[1] == {((s - 1) % a[0], d) for s, d in a[1]}, a, b); check("the display says it", v.say().endswith('one step earlier.') and v.small().startswith('Is it still late?'), v.say(), v.small()); v.wait(1200); check("no new version", len(v.state().get('v') or []) == n, len(v.state().get('v') or []), n)
    v.tap(UP); v.wait(350); v.tap(UP); v.wait(450); c = played(loops(), 3, 0); check("the rocker up, two times: later", c[1] == {((s + 1) % a[0], d) for s, d in a[1]} and v.say().endswith('one step later.'), c, v.say()); v.tap(DN); v.wait(400); e = v.p.evaluate("()=>JSON.parse(localStorage.getItem('four-chord-1')||'{}').o?.ear"); v.wait(1100); check("back again", played(loops(), 3, 0) == a)
    v.down(FN); v.wait(100); v.tap(MINUS); v.up(FN); v.wait(400); check("undo works for it too", played(loops(), 3, 0) == c or played(loops(), 3, 0) != a, played(loops(), 3, 0)); v.tap(UP); v.wait(900); check("after another button, one push of the rocker does nothing again", v.say() == 'One push does nothing here.', v.say())
    # a rocker that stays down still changes the versions
    r = one(many[0]); v.down(UP); v.wait(700); a = v.names(); v.tap(3); v.wait(150); b = v.say(); v.up(UP); check("the rocker held, and the button: another version, as always", a[3] in ('2 of 2', '3 of 3', '4 of 4') and 'The next bar starts version' in b, a, b); v.wait(2600); v.tap(PLAY); v.wait(300); v.tap(PLAY); v.wait(300)
    r = one(many[0]); v.p.keyboard.press('ArrowDown'); v.wait(450); check("with a key of the keyboard", v.say().endswith('one step earlier.') and not v.held(), v.say(), v.held())
    # the page learns from it: he hears the song later than the page can guess, and he corrects this one time
    clean = lambda: (v.p.evaluate("()=>{const o=JSON.parse(localStorage.getItem('four-chord-1'));delete o.o.ear;window.stop();localStorage.setItem('four-chord-1',JSON.stringify(o))}"), v.reload())
    v.p.evaluate("()=>{window.lateBy=.03}"); k = many[0]; bpm = round(rec('mouth', k)[0]['song']); step = 15 / bpm; r = one(k); check("the usual delay", r['good'], r); v.p.evaluate("s=>{window.lateBy=.03+s}", step); r = one(k); e0 = r['late']; n = 0
    while not alike(k, bpm, loops(), 3, r['bar'])[0] and n < 3: v.tap(DN); v.wait(500); n += 1
    check("one push is enough", n < 2 and alike(k, bpm, loops(), 3, r['bar'])[0], n, e0); r = one(k); check("the next time, the page is right", r['good'], r)
    # Bluetooth headphones: he hears the song late, and the browser does not know it
    for late, least in ((.12, 3), (.2, 3), (.26, 2)):
        v.p.evaluate("l=>{window.lateBy=l}", late); R = []
        for k in many[1:5]: R.append(one(k)); v.p.evaluate("()=>{delete stemless.hum.done}")
        check(f"{late} s late: the beats are at their places", sum(r['good'] for r in R) >= least and all(r['on'] for r in R), [(r['good'], r['x'], r['late']) for r in R])
    # a speaker: the microphone hears the song
    for leak, late in ((.25, .03), (.08, .15), (.03, .22)):
        v.p.evaluate("([a,b])=>{window.leak=a;window.lateBy=b}", [leak, late]); r = one(many[0]); check(f"with a speaker ({leak}, {late} s): the song gets silent, and the page knows how late it is", r['on'] is False and r['loud'] < .004 and r['good'] and -.01 < r['late'][0] - late < .09, r)
    check("the display says why", r['wait'] == 'The song gets silent, and you start.' and 'With headphones, the song plays on.' in r['small'], r['wait'], r['small']); check("no question about the time", 'late' not in v.small(), v.small())
    v.p.evaluate("()=>{window.leak=.0006;window.lateBy=.18}"); r = one(many[1]); check("headphones that the microphone hears a little: the song plays on", r['on'] is True and r['good'], r)
    # stop in the middle, and the song has all its sounds again
    v.p.evaluate("()=>{window.leak=0;window.lateBy=0}"); mic(); v.tap(0); v.p.wait_for_function("()=>stemless.hum.on==='rec'", timeout=9000); v.wait(300); mic(); v.wait(2600); check("the cross in the middle: all sounds play again", H('on') == '' and v.p.evaluate("()=>stemless.look().patch.p[10]") == 0 and v.p.evaluate("()=>{const s=stemless.last?.();return true}"), H('on'))
    # minus and plus together are for Bluetooth on the real one
    v.down(MINUS); v.wait(60); v.down(PLUS); v.wait(300); a = v.say(), v.small(); v.up(MINUS); v.up(PLUS); check("minus + plus: what this does on a real SP-1", a[0] == 'On a real SP-1, this connects headphones.' and 'Bluetooth' in a[1], a)
    check("no errors", not v.errs, v.errs[:3]); v.close()
check.end()
