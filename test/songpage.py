import sys,json; sys.path.insert(0,'test'); from page import *
FAKE="""(()=>{const K='fake-db',rd=()=>JSON.parse(localStorage.getItem(K)||'{}'),subs=[];const snap=()=>{const o=rd();return {metadata:{fromCache:false,hasPendingWrites:false},docs:Object.keys(o).sort().map(id=>({id,exists:true,data:()=>Object.freeze(o[id]),metadata:{fromCache:false}}))}};
const db={doc:p=>({set:async v=>{await new Promise(r=>setTimeout(r,60));const o=rd();o[p.split('/')[1]]=JSON.parse(JSON.stringify(v));localStorage.setItem(K,JSON.stringify(o));window.__writes=(window.__writes||0)+1;subs.forEach(f=>f(snap()))}}),collection:()=>({onSnapshot:f=>{subs.push(f);setTimeout(()=>f(snap()),150);return()=>{}}})};
window.claude={use:async n=>n==='db'?(await new Promise(r=>setTimeout(r,120)),db):null}})()"""
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
    def ctx(fake=False,init=""):
        c=b.new_context(viewport=dict(width=390,height=700),device_scale_factor=2,has_touch=True,is_mobile=True)
        if fake: c.add_init_script(FAKE)
        if init: c.add_init_script(init)
        return c
    def go(c):
        p=c.new_page(); p.errs=[]; p.on("pageerror",lambda e:p.errs.append(str(e))); p.goto(URL); p.wait_for_timeout(700); return p
    t=lambda p,s:p.locator(s).inner_text().replace("\n"," "); B=lambda p,n:p.locator(f'[data-b="{n}"]')
    def hold(p,n,ms):
        r=B(p,n).bounding_box(); s=p.context.new_cdp_session(p); q=dict(x=r['x']+r['width']/2,y=r['y']+r['height']/2,id=1)
        s.send("Input.dispatchTouchEvent",dict(type="touchStart",touchPoints=[q])); p.wait_for_timeout(ms); s.send("Input.dispatchTouchEvent",dict(type="touchEnd",touchPoints=[q])); p.wait_for_timeout(80)
    lab=lambda p:[t(p,f".lane:nth-child({i}) .lab") for i in(1,2,3,4)]
    c=ctx(); p=go(c); B(p,4).tap(); p.wait_for_timeout(500); B(p,5).tap(); p.wait_for_timeout(250); print("songs:",t(p,"#root"),"|",t(p,"#sub"),"|",lab(p),"|",t(p,"#lp"),"|",t(p,"#lf")); p.screenshot(path="/tmp/s_a.png")
    B(p,2).tap(); p.wait_for_timeout(200); print("empty:",t(p,"#sub")); hold(p,0,1150); print("saved:",t(p,"#sub"))
    p.locator("#lock").tap(); B(p,1).tap(); p.wait_for_timeout(120); B(p,7).tap(); B(p,1).tap(); p.wait_for_timeout(120); B(p,5).tap(); p.wait_for_timeout(500); print("lock, Function one time:",t(p,"#lf")); B(p,5).tap(); p.wait_for_timeout(200); print("two times:",t(p,"#root"),lab(p)); hold(p,1,1150); print("saved:",t(p,"#sub")); p.locator("#lock").tap()
    B(p,5).tap(); p.wait_for_timeout(150); B(p,0).tap(); p.wait_for_timeout(120); print("go to 1:",t(p,"#sub")); p.wait_for_timeout(2700); B(p,5).tap(); p.wait_for_timeout(200); print("now:",lab(p)); B(p,4).tap(); p.wait_for_timeout(200); print("tapping:",t(p,"#root"),"|",t(p,"#sub"),"|",t(p,"#lp"))
    for _ in range(5): B(p,2).tap(); p.wait_for_timeout(300)
    p.screenshot(path="/tmp/s_b.png"); print(lab(p)); B(p,4).tap(); p.wait_for_timeout(200); print("done:",t(p,"#sub")); p.wait_for_timeout(1200); print("guide:",p.locator("#where").inner_text() if p.locator("#where").count() else "")
    r1=p.evaluate("()=>JSON.parse(localStorage.getItem('four-chord-1')).r"); p.reload(); p.wait_for_timeout(700); r2=p.evaluate("()=>JSON.parse(localStorage.getItem('four-chord-1')).r"); B(p,4).tap(); p.wait_for_timeout(500); B(p,5).tap(); p.wait_for_timeout(200); print("after a reload:",lab(p),"own rhythm kept:",r1==r2 and any(r1),"errors",p.errs); c.close()
    # with the page store: save on one device, then open on another one
    c=ctx(True); p=go(c); B(p,4).tap(); p.wait_for_timeout(400); B(p,5).tap(); p.wait_for_timeout(150); hold(p,3,1150); p.wait_for_timeout(400); d=p.evaluate("()=>localStorage.getItem('fake-db')"); print("stored:",list(json.loads(d)),"writes",p.evaluate("()=>window.__writes"),"errors",p.errs); c.close()
    c=ctx(True,"if(!localStorage.getItem('fake-db'))localStorage.setItem('fake-db',%s)"%json.dumps(d)); p=go(c); B(p,4).tap(); p.wait_for_timeout(500); B(p,5).tap(); p.wait_for_timeout(200); print("other device:",lab(p),"writes",p.evaluate("()=>window.__writes||0"),"errors",p.errs); c.close(); b.close()
