"""All sentences of the page at seven screen sizes: every line fits, the big line stays big, the small text does not run into the SP-1, and the display never jumps.
First it plays through both modes and collects each sentence that the display says. Then it adds all words of the lists in the page, and measures them all at each size."""
from look import *; import re, time
check = Check("words and sizes"); SIZES = ((390, 744), (390, 560), (360, 640), (412, 820), (1200, 900), (1200, 630), (800, 400)); quick = 'quick' in sys.argv
WATCH = """()=>{const o=window.said=new Map(),q=s=>document.querySelector(s),f=()=>{const a=q('#light').textContent,b=q('#heavy').textContent,c=q('#small').innerHTML,k=[...document.querySelectorAll('.trk')].map(e=>e.className).join();o.set(a+'|'+b+'|'+c,[a,b,c])};new MutationObserver(f).observe(q('#show'),{childList:true,subtree:true,characterData:true});f();
  const n=window.named=new Set(),g=()=>{document.querySelectorAll('.trk span').forEach(e=>n.add(e.textContent+(q('#dev').classList.contains('board')&&!q('#dev').classList.contains('words')?'|big':q('#dev').classList.contains('words')?'|words':'|')))};new MutationObserver(g).observe(q('#lanes'),{childList:true,subtree:true,characterData:true,attributes:true});g()}"""
said = {}; named = set()
with sync_playwright() as pw:
    for mode in ('normal', 'easy'):
        v = Look(pw, 390, 744); key = lambda n, ms=60: v.tap(n, 40) or v.wait(ms); v.p.evaluate(WATCH); jump = []; wide = []; H = lambda: jump.append(round(v.p.evaluate("()=>document.querySelector('#show').getBoundingClientRect().height"))); see = lambda: (H(), None if quick else wide.extend(v.wide()))
        if mode == 'normal':
            for name in (("With drums",) if quick else ("Cold front", "With drums", "Old video games", "Slow choir", "Empty")):
                v.start(name); see(); key(PLAY, 300); see(); [(key(n, 450), see(), key(n, 450), see()) for n in range(4)]; [(v.fader(n + 1, x, 4, 3), v.wait(50), see()) for n in range(4) for x in (.02, .15, .4, .6, .95)]
                for c in range(4):
                    v.down(c); v.wait(420); see()
                    for f in range(4): [(v.fader(f + 1, x, 3, 2), v.wait(40)) for x in ((0, .3, .6, 1) if quick else [i / 11 for i in range(12)])]; see()
                    for b in (UP, UP, UP, DN, DN, MINUS, PLUS, FN, FN, UP, FN): v.tap(b, 30); v.wait(60); see()
                    v.up(c); v.wait(100); see()
                v.down(FN); v.wait(420); see(); [(v.tap(b, 30), v.wait(80), see()) for b in (UP, DN, DN, MINUS, MINUS, PLUS, MINUS, PLUS, PLAY, PLAY, 0, 2)]; [(v.fader(f, x, 3, 2), v.wait(50), see()) for f in (1, 2, 3, 4) for x in (0, .2, .5, 1)]; [(v.tap(MINUS, 30), v.wait(60), see()) for _ in range(12)]; [(v.tap(PLUS, 30), v.wait(60), see()) for _ in range(12)]; v.up(FN); v.wait(100)
                key(FN); see(); key(PLAY); see(); key(1, 200); see(); key(PLAY); see(); key(FN); key(UP, 100); see(); [(key(n, 200), see()) for n in (0, 2, 1, 2)]; key(PLAY, 100); see(); v.down(2); v.wait(600); see(); [(v.tap(b, 30), v.wait(60), see()) for b in (UP, DN, DN, DN, DN)]; v.up(2); key(UP); see(); key(DN, 200); see(); key(0); key(PLAY, 100); key(PLAY, 100); see()
                key(1); key(1, 300); key(FN); key(DN, 200); see(); [(v.fader(2, x, 16, 4), v.wait(60), see()) for x in (.1, .9, .3, .7, .1, .9)]; v.wait(900); see(); key(PLAY, 100); see(); key(FN); key(3, 300); see(); key(FN); v.down(0); v.wait(500); see(); v.wait(800); v.up(0); v.wait(100); see(); key(FN); v.down(0); v.wait(500); see(); v.up(0); v.wait(100); key(FN); key(0, 100); see(); v.wait(2200); see(); [key(b, 80) for b in (PLUS, PLUS, MINUS, UP)]; v.wait(700); see(); key(UP, 60); key(UP, 100); see(); key(PLAY, 100); see()
            v.shot("fits1"); v.guide(); v.shot("fits2"); v.p.locator("#lock").tap(); v.guide(False); key(1, 500); see(); key(FN, 100); see(); key(1, 500); key(FN, 500); see(); key(FN, 300)
            v.p.evaluate("()=>document.querySelector('#blind').click()"); v.wait(200); see()
        else:
            v.p.locator("#easy").tap(); v.wait(300); see(); key(PLAY, 400); see()
            for st in range(4):
                for c in range(4): [(key(c, 60), see()) for _ in range(7)]
                for c in range(4):
                    v.down(FN); v.wait(420); see(); v.tap(c, 40); v.up(FN); v.wait(80); see(); [(key(n, 150), see()) for n in range(4)]; v.fader(c + 1, 0, 3, 2); v.wait(60); see(); key(0); see(); v.fader(c + 1, .8, 3, 2); key(FN); see(); key(c); see(); key(c); see()
                [(v.fader(c + 1, x, 3, 2), v.wait(50), see()) for c in range(4) for x in (.95, .6, .3, .1, .01)]; v.wait(200); see(); key(2); see(); [v.fader(c + 1, .8, 3, 2) for c in range(4)]; key(UP, 80); see()
            v.down(FN); v.wait(100); [(v.tap(UP, 30), v.wait(50), see()) for _ in range(8)]; [(v.tap(DN, 30), v.wait(50), see()) for _ in range(13)]; v.up(FN); [(key(MINUS, 40), see()) for _ in range(17)]; [key(PLUS, 40) for _ in range(12)]; key(PLAY); see()
        said.update(v.p.evaluate("()=>Object.fromEntries(window.said)")); named |= set(v.p.evaluate("()=>[...window.named]")); check(f"{mode} mode: the display does not jump", max(jump) - min(jump) <= 1, min(jump), max(jump)); check(f"{mode} mode: everything fits while you play", not wide, sorted(set(wide))[:12]); check("no error", not v.errs, v.errs[:3]); v.close()
    # the microphone and the versions of a sound
    from singer import FAKE, rec; v = Look(pw, 390, 744, init=FAKE); v.p.evaluate(WATCH); jump = []; wide = []; H = lambda: jump.append(round(v.p.evaluate("()=>document.querySelector('#show').getBoundingClientRect().height"))); see = lambda: (H(), None if quick else wide.extend(v.wide())); mic = lambda: (v.p.locator('#hum').tap(), v.wait(120), see())
    for name in ("With drums",) if quick else ("With drums", "Slow choir"):
        v.start(name); v.tap(PLAY) if v.icon() == 'play' else None; v.wait(200)
        for c, (kind, k) in enumerate((('mouth', 3), ('sung', 2), ('sung', 4), ('mouth', 5))):
            t, b = rec(kind, k); mic(); v.tap(c); v.wait(60); see(); v.wait(500); see(); v.p.evaluate("([b,r,at])=>singNow(b,r,at)", [b, t['rate'], t['at'] or 0]); v.wait(400); see(); v.wait(1000 * (t['end'] - (t['at'] or 0)) - 400); v.tap(c); v.wait(120); see(); v.wait(1100); see(); v.down(UP); v.wait(450); see(); v.tap(c); v.wait(100); see(); v.wait(3600); see(); [(v.tap(c), v.wait(3600 if n else 100), see()) for n in (0, 1)]
            [(v.down(c), v.wait(1500), v.up(c), v.wait(100), see()) for _ in range(3)]; v.up(UP); v.wait(100); v.down(DN); v.wait(450); see(); v.tap(c); v.wait(100); see(); [(v.down(c), v.wait(2200), v.up(c), v.wait(100), see()) for _ in range(4)]; v.up(DN); v.wait(100)
        for x in ('NotAllowedError', 'NotFoundError'): v.p.evaluate("x=>{window.refuse=x}", x); mic(); v.tap(1); v.wait(250); see()
        v.p.evaluate("()=>{window.refuse='';window.slow=900}"); mic(); v.tap(2); v.wait(700); see(); v.wait(500); v.tap(PLAY); v.p.locator('#hum').tap(); v.wait(200); v.p.evaluate("()=>{window.slow=0}"); [(mic(), v.tap(c), v.p.wait_for_function("()=>stemless.hum.on==='rec'", timeout=9000), v.wait(800), v.tap(c), v.wait(700), see()) for c in (0, 1)]
    said.update(v.p.evaluate("()=>Object.fromEntries(window.said)")); named |= set(x for x in v.p.evaluate("()=>[...window.named]") if x[0] != '|'); check("the microphone: the display does not jump", max(jump) - min(jump) <= 1, min(jump), max(jump)); check("the microphone: everything fits", not wide, sorted(set(wide))[:12]); check("no error", not v.errs, v.errs[:3]); v.close()
    # all words of the lists in the page
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.environ.get('PAGES', '../web'), 'index.html')).read(); need = lambda n: re.search(r"^const " + n + r" = .*?;$", src, re.M | re.S)[0]
    code = "".join(re.search(r"(?m)^const " + n + r" = [\s\S]*?;(?=\s*(?:/\*|$|\n))", src)[0] + "\n" for n in ("STYLES", "THE", "CHORDW", "CHORDS", "RHYTHMW", "BEATW", "RUN", "ROLLW", "LEVEL")); js = "()=>{" + code + """; const o=[],N=['C#','Eb','G#','Bb','F#'],add=(a,b)=>o.push([a,b+'.','']); STYLES.forEach(s=>{add('The band plays',s.music);o.push(['The band plays',s.music+'.','<span>'+s.about[0]+'</span> <span>'+s.about[1]+'</span>']);s.parts.forEach((p,c)=>p.forEach(x=>add('The '+['drums','bass','chords','melody'][c]+' play',x)))});
      CHORDW.slice(1).forEach(x=>N.forEach(n=>add('The glass sound plays',n+x))); CHORDS.forEach(x=>add('The chord is now',x)); RHYTHMW.forEach(x=>add('The pluck sound plays',x)); BEATW.forEach(x=>add('The drums play',x)); [...RUN.up,...RUN.down].forEach(x=>add('The notes go',x)); ROLLW.forEach(x=>add('This drum rolls',x)); [LEVEL,MUCH,TONEW].forEach(l=>l.forEach(([,x])=>add('The glass sound is',x))); AMOUNT.forEach(([,x])=>['swing','echo','reverb'].forEach(w=>add('You hear',x+' '+w))); THE.forEach(x=>add('Now you change','the '+x)); return o}"""
    v = Look(pw, 390, 744); lists = v.p.evaluate(js); v.close(); ALL = list(said.values()) + lists; print(len(said), "sentences from both modes,", len(lists), "from the lists,", len(named), "names on buttons")
    if 'show' in sys.argv: [print(a, b, '|', re.sub('<[^>]+>', '', c)) for a, b, c in sorted(said.values())]
    for w, h in SIZES:
        v = Look(pw, w, h, mobile=w < 600); v.wait(300)
        r = v.p.evaluate("""(all)=>{const q=s=>document.querySelector(s),A=q('#light'),B=q('#heavy'),C=q('#small'),S=q('#show'),was=[A.textContent,B.textContent,B.style.cssText,C.innerHTML],bad=[],small=[]; let low=1;
          for(const [a,b,c] of all){A.textContent=a;B.textContent=b;C.innerHTML=c;B.style.cssText='font-stretch:75%';const m=B.parentNode.clientWidth,k=Math.min(1,m/B.offsetWidth);if(k<.86)small.push(b+' '+Math.round(k*100)+'%');low=Math.min(low,k);if(A.scrollWidth>A.parentNode.clientWidth+1)bad.push('light: '+a);
            const end=S.getBoundingClientRect().bottom,over=C.getBoundingClientRect().bottom-end;if(c&&over>1)bad.push('small: '+C.textContent+' +'+Math.round(over))}
          [A.textContent,B.textContent]=was;B.style.cssText=was[2];C.innerHTML=was[3];return {bad:[...new Set(bad)],small:[...new Set(small)],low}}""", ALL)
        check(f"{w} x {h}: every sentence has its place", not r['bad'], r['bad'][:10], len(r['bad'])); check(f"{w} x {h}: the big line is never much smaller", not r['small'], r['small'][:10], len(r['small'])); print(f"{w} x {h}: the longest big line is at {r['low'] * 100:.0f} % of its size")
        n = v.p.evaluate("""(all)=>{const dev=document.querySelector('#dev'),e=document.querySelector('.trk span'),t=e.textContent,c=dev.className,bad=[];for(const x of all){const [w,k]=x.split('|');dev.className=k==='big'?'board':k==='words'?'board words':'';e.textContent=w;const a=e.getBoundingClientRect().width,b=e.parentNode.getBoundingClientRect().width;if(a>b+.5)bad.push(x+' '+Math.round(a-b))}e.textContent=t;dev.className=c;return bad}""", sorted(named)); check(f"{w} x {h}: the names fit on the buttons", not n, n[:10]); v.close()
check.end()
