"""Very low and very narrow windows: every control is still on the screen, and it is large enough for a finger."""
from look import *
check = Check("small windows")
with sync_playwright() as pw:
    for w, h in ((320, 568), (360, 500), (390, 480), (700, 609), (1200, 560), (640, 340), (932, 430)):
        v = Look(pw, w, h, mobile=w < 600); v.p.locator('[data-b="4"]').click(); v.wait(400)
        r = v.p.evaluate("""()=>{const o={},g=(n,e)=>{const r=e.getBoundingClientRect();o[n]=[Math.round(r.left),Math.round(r.top),Math.round(r.right),Math.round(r.bottom)]};document.querySelectorAll('[data-b]').forEach(e=>g('key '+e.dataset.b,e));document.querySelectorAll('.slot').forEach((e,i)=>g('fader '+(i+1),e));g('heavy',document.querySelector('#heavy'));o.doc=[document.documentElement.scrollWidth,document.documentElement.scrollHeight];return o}"""); doc = r.pop('doc')
        out = [n for n, (a, b, c, d) in r.items() if a < 0 or c > w + 1 or b < 0 or d > max(h, 480 if h < 480 and w < 600 else h) + 1]; small = [(n, c - a, d - b) for n, (a, b, c, d) in r.items() if n != 'heavy' and (c - a < 40 or d - b < (100 if 'fader' in n else 34))]; check(f"{w} x {h}: every control is on the screen", not out and doc[0] <= w, out, doc); check(f"{w} x {h}: and large enough", not small, small); w_ = v.wide(); check(f"{w} x {h}: the words fit", not w_, w_); v.shot(f"T{w}x{h}"); v.close()
check.end()
