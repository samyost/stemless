"""Very low and very narrow windows: every control is still on the screen, and it is large enough for a finger. On all windows, the drawn SP-1 has the right proportions."""
from look import *
check = Check("small windows")
with sync_playwright() as pw:
    for w, h in ((320, 568), (360, 500), (390, 480), (700, 609), (1200, 560), (640, 340), (932, 430)):
        v = Look(pw, w, h, mobile=w < 600); v.p.locator('[data-b="4"]').click(); v.wait(400)
        r = v.p.evaluate("""()=>{const o={},g=(n,e)=>{const r=e.getBoundingClientRect();o[n]=[Math.round(r.left),Math.round(r.top),Math.round(r.right),Math.round(r.bottom)]};document.querySelectorAll('[data-b]').forEach(e=>g('key '+e.dataset.b,e));document.querySelectorAll('.slot').forEach((e,i)=>g('fader '+(i+1),e));g('heavy',document.querySelector('#heavy'));o.doc=[document.documentElement.scrollWidth,document.documentElement.scrollHeight];return o}"""); doc = r.pop('doc')
        out = [n for n, (a, b, c, d) in r.items() if a < 0 or c > w + 1 or b < 0 or d > max(h, 480 if h < 480 and w < 600 else h) + 1]; small = [(n, c - a, d - b) for n, (a, b, c, d) in r.items() if n != 'heavy' and (c - a < 40 or d - b < (100 if 'fader' in n else 34))]; check(f"{w} x {h}: every control is on the screen", not out and doc[0] <= w, out, doc); check(f"{w} x {h}: and large enough", not small, small); w_ = v.wide(); check(f"{w} x {h}: the words fit", not w_, w_); v.shot(f"T{w}x{h}"); v.close()
# the drawn SP-1 has about the proportions of the real one, which is like a matchbox, on a tall phone and on a large computer too
with sync_playwright() as pw:
    for w, h in ((320, 568), (360, 500), (360, 640), (390, 744), (390, 844), (412, 915), (360, 1000), (844, 390), (640, 340), (1200, 560), (1280, 800), (1920, 1080), (2560, 1400)):
        v = Look(pw, w, h, mobile=w < 900); a, b, c, d, e = v.p.evaluate("()=>{const r=q=>document.querySelector(q).getBoundingClientRect(),b=r('#body'),f=r('.slot'),s=r('#show');return [b.width,b.height,f.height,innerHeight-b.bottom,s.height]}"); check(f"{w} x {h}: the proportions", 1.43 < b / a < 1.57, a, b, b / a); check(f"{w} x {h}: the faders are long enough", c > (150 if h > 540 else 100), c); check(f"{w} x {h}: it is at the bottom", d <= 12, d); v.close()
check.end()
