"""The page: the letter keys of a computer are a small piano, and a recording without a held button keeps what they play. python3 keyspage.py"""
from look import *
check = Check("the letter keys are a piano")
with sync_playwright() as pw:
    v = Look(pw, 1200, 900, mobile=False); K = v.p.keyboard; outs = lambda: v.p.evaluate("()=>stemless.look().s[165]>>18&15"); rec = lambda: v.p.evaluate("()=>stemless.look().s[144]&15")
    def notes(c=3):                          # the notes of the loop of one button, as MIDI notes, and its length in steps
        m = v.p.evaluate("()=>Array.from(stemless.look().patch.m||[])"); i = 20 + sum(m[16:16 + c]); e = [x & 65535 for x in m[i:i + m[16 + c]]]
        return [(x >> 9, (x & 127) + 24 if x & 127 < 127 else None) for x in e if x >> 7 & 3 == 0], m[c * 4]
    def play(k, ms=140): K.down(k); v.wait(ms); K.up(k)
    v.p.locator('[data-b="3"]').click(); v.wait(250); K.down('KeyZ'); v.wait(250); check("a letter key plays the button that was pushed last, and the display says it", outs() == 8 and v.say() == 'MIDI ' + v.names()[3], outs(), v.say()); K.up('KeyZ'); v.wait(1700); check("the key is up: it is over", outs() == 0 and not v.say().startswith('MIDI'), outs(), v.say())
    K.down('KeyZ'); v.wait(120); v.p.evaluate("()=>dispatchEvent(new Event('blur'))"); v.wait(1700); check("the window is not in front any more: no note stays", outs() == 0, outs()); K.up('KeyZ')
    v.p.evaluate("()=>{const i=document.createElement('input');i.id='tmpIn';document.body.append(i);i.focus()}"); K.down('KeyZ'); v.wait(200); a = outs(); K.up('KeyZ'); t = v.p.evaluate("()=>document.querySelector('#tmpIn').value"); v.p.evaluate("()=>document.querySelector('#tmpIn').remove()"); check("letters in a text box are text, and not notes", a == 0 and t == 'z', a, t)
    K.down('KeyZ'); K.down('KeyC'); K.down('KeyB'); v.wait(250); n = v.p.evaluate("()=>[...document.querySelectorAll('#say,#small')].map(e=>e.innerText).join(' ')"); check("three keys at the same time", outs() == 8, outs(), n); [K.up(k) for k in ('KeyZ', 'KeyC', 'KeyB')]; v.wait(1600)
    # record: Function, then the rocker down. The clock starts, and the first key starts the take
    play('KeyF', 60); v.wait(150); play('ArrowDown', 60); v.wait(300); check("Function and the rocker down: it waits for a fader or for keys", rec() == 4 and v.say() == 'Record ' + v.names()[3] and 'play keys' in str(v.small()), rec(), v.say(), v.small())
    st = 60 / 100 / 4 * 1000                 # one step of this song in ms, at 100
    bpm = v.p.evaluate("()=>stemless.look().patch.g[0]"); st = 15000 / bpm
    for k in ('KeyZ', 'KeyC', 'KeyB'): play(k, st * 1.2); v.wait(st * .8)
    play('BracketRight', 30); play('KeyZ', st * 1.2); v.wait(st * .8); play('BracketLeft', 30); play('BracketLeft', 30); play('KeyZ', st * 1.2); v.wait(st * .8); play('BracketRight', 30); play('KeyQ', st * 1.2)
    check("while it records", rec() == 5 and v.say().startswith('Recording') and outs() == 8, rec(), v.say(), outs()); v.wait(st * 3); play('Space', 60); v.wait(300); n, ln = notes(); got = [q for _, q in n if q]; base = got[0] if got else 0
    check("Play ends it: the loop has the six notes", rec() == 0 and got == [base, base + 4, base + 7, base + 12, base - 12, base + 12] and ln in (16, 32) and v.say().endswith('Loop'), rec(), n, ln, v.say())
    check("and each note has a rest after it", [q for _, q in n].count(None) >= 5, n); v.wait(1200); check("the loop plays by itself", outs() == 0 and v.icon() == 'stop', outs(), v.icon())
    play('Space', 60); v.wait(300); check("no error", not v.errs, v.errs); v.close()
    # the simple mode of a new visitor: the keys play, and nothing records
    v = Look(pw, 1200, 900, mobile=False, few=True); K = v.p.keyboard; outs = lambda: v.p.evaluate("()=>stemless.look().s[165]>>18&15"); K.down('KeyU'); v.wait(250); a = outs(); s = v.say(); K.up('KeyU'); v.wait(100); check("the simple mode: a key plays", a != 0 and s.startswith('MIDI'), a, s)
    v.p.locator('#open').click() if v.p.locator('#open').is_visible() else None; v.wait(300); check("the guide has the drawing of the keys", v.p.locator('#kb svg').is_visible() and v.p.locator('#kb .w').count() == 20 and v.p.locator('#kb .b').count() == 12, v.p.locator('#kb .w').count(), v.p.locator('#kb .b').count()); check("no error", not v.errs, v.errs); v.close()
    v = Look(pw, 390, 744, few=True); v.guide(); check("a phone has no such keys: no drawing", not v.p.locator('#kb').is_visible()); v.close()
check.end()
