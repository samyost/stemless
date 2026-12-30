"""The page as a person uses it: fingers on the drawn SP-1, and what the display and the controls say."""
import sys, os, json; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from page import *
COLOR = ["rgb(255, 91, 61)", "rgb(88, 166, 255)", "rgb(255, 199, 46)", "rgb(255, 159, 208)"]; TONE = {"rgb(23, 20, 28)": 'dark', "rgb(201, 195, 204)": 'grey', **{c: i for i, c in enumerate(COLOR)}}
PLAY, FN, MINUS, PLUS, DN, UP = 4, 5, 6, 7, 8, 9
ALL = "try{if(!localStorage.getItem('stemless-emptied'))localStorage.setItem('stemless-emptied',JSON.stringify([...Array(12).fill(0),1,1,1,1]))}catch(e){}"   # as if the person had cleared the sample songs
def STARTS(p):                               # the ready songs in the source of the page: {name: song}
    t = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../web/index.html')).read(); a = t.index('const STARTS = [') + 15; b = t.index('\n];', a) + 2; l = p.evaluate("t=>(0,eval)('('+t+')')", t[a:b]); return {n: dict(p=sum(q, []), g=g, **(x[0] if x else {})) for n, q, g, *x in l}
class Check:
    def __init__(s, name): s.name, s.good, s.bad = name, 0, 0
    def __call__(s, name, good, *info):
        if good: s.good += 1
        else: s.bad += 1; print("FAILED", name, *info, flush=True)
    def end(s): print(f"{s.name}: passed {s.good} failed {s.bad}"); sys.exit(s.bad > 0)
class Look:
    def __init__(s, pw, w=390, h=744, dark=False, mobile=True, init='', policy='no-user-gesture-required', browser=None, real=False, few=False, voice=False):   # few: as a new visitor sees the page, with the simple controls and the sample songs in the last four places. The older tests need all controls and empty places
        s.b = browser or pw.chromium.launch(args=["--autoplay-policy=" + policy]); s.c = s.b.new_context(viewport=dict(width=w, height=h), device_scale_factor=2 if w < 700 else 1.25, has_touch=mobile, is_mobile=mobile, color_scheme="dark" if dark else "light")
        if not real: s.c.add_init_script("addEventListener('DOMContentLoaded',()=>{for(const e of document.querySelectorAll('#vSong .ch'))e.open=true;for(const e of document.querySelectorAll('#guide .ch')){e.removeAttribute('name');e.open=true}})")   # all chapters are open, so that a test finds each control at once
        s.few = few; s.voice = voice                                                # voice: the page keeps the original sounds of each new recording, as for a real person. This needs a long time
        if not few: s.c.add_init_script(ALL)
        if init: s.c.add_init_script(init)
        font = os.environ.get('FONT', '')                                          # a copy of the font Archivo, if there is one on this computer
        if os.path.exists(font): css = "@font-face{font-family:Archivo;font-weight:100 900;font-stretch:62% 125%;src:url(https://fonts.gstatic.com/a.woff2) format('woff2')}"; s.c.route('https://fonts.googleapis.com/**', lambda r: r.fulfill(status=200, content_type='text/css', body=css)); s.c.route('https://fonts.gstatic.com/**', lambda r: r.fulfill(status=200, content_type='font/woff2', body=open(font, 'rb').read(), headers={'access-control-allow-origin': '*'}))
        else: s.c.route('https://fonts.googleapis.com/**', lambda r: r.abort())
        s.errs = []; s.f = {}; s.mobile = mobile; s.go()
    def go(s):
        s.p = s.c.new_page(); s.p.on("pageerror", lambda e: s.errs.append("uncaught " + str(e))); s.p.on("console", lambda m: s.errs.append(m.text) if m.type == "error" and "ERR_" not in m.text else None)
        s.p.goto(URL, wait_until="domcontentloaded"); s.p.wait_for_timeout(700); s.cdp = s.c.new_cdp_session(s.p); s.voice or s.p.evaluate("()=>document.querySelector('#ways [data-w=\"0\"]')?.click()"); s.all()
    def all(s): s.few or s.p.evaluate("()=>{if(document.body.classList.contains('few'))document.querySelector('#kinds [data-k=\"1\"]').click()}")
    def reload(s): s.p.reload(); s.p.wait_for_timeout(900)
    def mode(s, k):                           # 0 = simple, 1 = full, 2 = band: open the menu at the top, choose, and close it again
        go = lambda q: s.p.locator(q).tap() if s.mobile else s.p.locator(q).click(); go('#kind'); s.wait(200); go(f'#kinds [data-k="{k}"]'); s.wait(150); go('#kind'); s.wait(100)
    def close(s): s.b.close()
    def wait(s, ms): s.p.wait_for_timeout(max(0, ms))
    # ---- fingers
    def send(s, kind): s.cdp.send("Input.dispatchTouchEvent", dict(type=kind, touchPoints=[dict(x=x, y=y, id=i) for i, (x, y) in s.f.items()]))
    def mid(s, q): r = s.p.locator(f'[data-b="{q}"]' if isinstance(q, int) else q).bounding_box(); return r['x'] + r['width'] / 2, r['y'] + r['height'] / 2
    def down(s, n): s.f[n] = s.mid(n); s.send("touchStart")
    def up(s, n): x, y = s.f.pop(n); s.cdp.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[dict(x=x, y=y, id=n)]))   # this finger goes up, and the others stay
    def tap(s, n, ms=50): s.down(n); s.wait(ms); s.up(n)
    def slide(s, n, ms=300):                  # hold a button, slide the finger up, and take it away: the button stays down
        s.down(n); s.wait(ms); x, y = s.f[n]
        for k in range(1, 8): s.f[n] = (x, y - 8 * k); s.send("touchMove"); s.wait(16)
        s.up(n); s.wait(60)
    def fader(s, n, v, ms=16, steps=8):       # fader 1 to 4
        r = s.p.locator(f"#fader{n}").bounding_box(); y = lambda u: r['y'] + r['height'] - 14 - u * (r['height'] - 28); a = y(s.p.evaluate(f"()=>+getComputedStyle(document.querySelector('#fader{n}')).getPropertyValue('--p')")); x = r['x'] + r['width'] / 2; s.f[20 + n] = (x, a); s.send("touchStart")
        for i in range(1, steps + 1): s.f[20 + n] = (x, a + (y(v) - a) * i / steps); s.send("touchMove"); s.wait(ms)
        s.up(20 + n)
    # ---- what the page shows
    def text(s, q): return s.p.evaluate("q=>{const e=document.querySelector(q);return e?e.innerText.replace(/\\u2060/g,'').replace(/\\s+/g,' ').trim():null}", q)
    def say(s): return s.text('#say')
    def small(s): return s.p.evaluate("()=>[...document.querySelectorAll('#small>span')].map(e=>{const c=e.cloneNode(true);c.querySelectorAll('[role=img]').forEach(i=>i.replaceWith('('+i.getAttribute('aria-label')+')'));return c.textContent.replace(/\\s+/g,' ').trim()}).join(' ')")
    def tone(s): c = s.p.evaluate("()=>{const e=document.querySelector('#face');e.style.transition='none';return getComputedStyle(e).backgroundColor}"); return TONE.get(c, c)   # the display above the faders
    def bg(s, q): return TONE.get(c := s.p.evaluate("q=>{const e=document.querySelector(q);e.style.transition='none';return getComputedStyle(e).backgroundColor}", q), c)
    def names(s): return [s.text(f'[data-b="{n}"]') for n in range(4)]
    def looks(s): return s.p.evaluate("()=>[...document.querySelectorAll('.trk')].map(e=>['black','white','held','gone','empty'].find(k=>e.classList.contains(k)))")
    def rock(s): return [s.text(f'[data-b="{n}"]') for n in (UP, DN)]
    def heads(s): return [s.p.evaluate("i=>document.querySelectorAll('.heads .head')[i].textContent", i) for i in range(4)]
    def label(s, k): return s.p.evaluate("k=>k=='mid'?(document.querySelector('#mid').classList.contains('on')?document.querySelector('#mid .head').textContent:''):document.querySelector('#'+k).textContent.replace('\\n',' ')", k)
    def icon(s): return s.p.evaluate("()=>{const d=document.querySelector('#pi').getAttribute('d');return {'M4 2':'play','M3 3':'stop','M2.5 10.3':'ok','M15.8 4.2':'loop','M2.5 8':'tap'}[Object.keys({'M4 2':1,'M3 3':1,'M2.5 10.3':1,'M15.8 4.2':1,'M2.5 8':1}).find(k=>d.startsWith(k))]}")
    def off(s): return s.p.evaluate("()=>[...document.querySelectorAll('.lane')].map(e=>e.classList.contains('off'))")
    def held(s): return s.p.evaluate("()=>[...document.querySelectorAll('#dev .down')].map(e=>+e.dataset.b)")
    def has(s, k): return s.p.evaluate("k=>document.body.classList.contains(k)||document.querySelector('#dev').classList.contains(k)", k)
    def state(s): return s.p.evaluate("()=>JSON.parse(localStorage.getItem('four-chord-1'))")
    def shot(s, name): s.p.screenshot(path=f"/tmp/{name}.png")
    def guide(s, open_=True): s.p.locator('#open' if open_ else '#close').tap() if s.mobile else None; s.wait(350)
    # ---- the songs from recordings: the plus button, the tab of the present song, and the screen for songs
    def new(s): s.p.locator('#more').tap() if s.mobile else s.p.locator('#more').click(); s.wait(350)
    def shut(s): s.p.locator('#shut').tap() if s.mobile else None; s.wait(350)
    def song(s): s.p.locator('#last .tab[aria-current=true]').tap() if s.mobile else s.p.locator('#last .tab[aria-current=true]').click(); s.wait(350)
    def give(s, f, ms=600): s.p.locator('#recFile').set_input_files(f); s.wait(ms); s.p.wait_for_function("()=>document.querySelector('#recBar').hidden", timeout=240000); s.wait(300)
    def tabs(s): return [t.replace('\n', ' ') for t in s.p.locator('#last .pair').all_inner_texts()]
    def start(s, name):                       # one of the ready songs, from a file
        q = STARTS(s.p)[name]; s.p.locator('#fileIn').set_input_files(dict(name=name + '.json', mimeType='application/json', buffer=json.dumps(dict(songs=[q])).encode())); s.wait(400)
    def wide(s):
        """words that do not fit: on a button, above a fader, in the big line; and a small text that is longer than its place"""
        return s.p.evaluate("""()=>{const v=e=>e.offsetParent!==null&&getComputedStyle(e).visibility!='hidden',o=[],r=e=>e.getBoundingClientRect();
          document.querySelectorAll('.trk span').forEach(e=>{if(v(e)&&r(e).width>r(e.parentNode).width+.5)o.push(e.textContent)}); const f=document.querySelector('[data-b="5"]'),g=document.createRange(); g.selectNodeContents(f); if(g.getBoundingClientRect().width>r(f).width+.5)o.push('Function');
          const h=[...document.querySelectorAll('.heads .head,#hr,#hp,#hf')].filter(e=>v(e)&&e.textContent).map(e=>{const q=document.createRange();q.selectNodeContents(e);return [e.textContent,q.getBoundingClientRect()]}); h.forEach(([t,a],i)=>{if(a.left<0||a.right>innerWidth)o.push(t+' (edge)');h.forEach(([u,b],j)=>{if(j>i&&a.left<b.right-.5&&b.left<a.right-.5&&a.top<b.bottom-1&&b.top<a.bottom-1)o.push(t+' / '+u)})});
          const b=document.querySelector('#heavy'); if(b.offsetWidth>b.parentNode.clientWidth+1)o.push(b.textContent); const m=document.querySelector('#small'),end=r(document.querySelector('#show')).bottom; if(m.textContent&&r(m).bottom>end+1)o.push('small text: '+m.textContent.trim()+' '+Math.round(r(m).bottom-end)); if(document.documentElement.scrollWidth>innerWidth)o.push('page too wide'); return o}""")
