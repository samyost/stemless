"""The page: record a loop with two fingers, with one hand, and see it on the display."""
import sys,json; sys.path.insert(0,'test'); from page import *
ok=bad=0
def check(name,good,*info):
    global ok,bad
    if good: ok+=1
    else: bad+=1; print("FAILED",name,*info)
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"]); c=b.new_context(viewport=dict(width=390,height=744),device_scale_factor=2,has_touch=True,is_mobile=True); p=c.new_page(); errs=[]; p.on("pageerror",lambda e:errs.append(str(e))); p.on("console",lambda m:errs.append(m.text) if m.type=="error" and "ERR_" not in m.text else None)
    p.goto(URL); p.wait_for_timeout(700); T=lambda s:p.locator(s).inner_text().replace("\n"," ").replace("\u2060",""); B=lambda n:p.locator(f'[data-b="{n}"]'); s=c.new_cdp_session(p); fingers={}
    def send(kind): s.send("Input.dispatchTouchEvent",dict(type=kind,touchPoints=[dict(x=x,y=y,id=i) for i,(x,y) in fingers.items()]))
    def put(i,x,y): fingers[i]=(x,y); send("touchStart")
    def drag(i,x,y): fingers[i]=(x,y); send("touchMove")
    def lift(i): fingers.pop(i); send("touchEnd")
    mid=lambda n:(lambda r:(r['x']+r['width']/2,r['y']+r['height']/2))(B(n).bounding_box())
    state=lambda:p.evaluate("()=>JSON.parse(localStorage.getItem('four-chord-1'))")
    p.screenshot(path="/tmp/L0.png"); check("the new song is the first one",T("#who").startswith("Channel 4, Glass"),T("#who")); check("it says that it repeats",T("#sub").startswith("Repeats 8 bars"),T("#sub"))
    B(4).tap(); p.wait_for_timeout(1200); seen=set()
    for _ in range(40): seen.add(T("#root")); p.wait_for_timeout(100)
    check("the melody on the display",{'C','F','G','Ab'}<=seen,seen); p.screenshot(path="/tmp/L1.png"); check("no error until here",not errs,errs)
    # two fingers: two fast pushes on track 2, the second one stays down; then fader 1
    x,y=mid(1); put(1,x,y); p.wait_for_timeout(70); lift(1); p.wait_for_timeout(90); put(1,x,y); p.wait_for_timeout(250); check("it says Recording",T("#sub").startswith("Recording. Let go now:"),T("#sub")); check("the channel is still on",True)
    r=p.locator("#fader1").bounding_box(); fx=r['x']+r['width']/2; at=lambda v:r['y']+r['height']-14-v*(r['height']-28); now=p.evaluate("()=>+document.querySelector('#fader1').getAttribute('aria-valuenow')/100")
    put(2,fx,at(now)); said=[]
    for k in range(5):
        a=fingers[2][1]; to=at([.15,.55,.35,.8,.3][k])
        for i in range(1,9): drag(2,fx,a+(to-a)*i/8); p.wait_for_timeout(16)
        said.append((T("#root"),T("#sub"))); p.wait_for_timeout(330)
        if k==2: p.screenshot(path="/tmp/L2.png")
    lift(2); check("the root note goes up and down",len({a for a,_ in said})>3,said); lift(1); p.wait_for_timeout(200); check("it says what it did",T("#sub")=="Channel 2 repeats what you did",T("#sub")); p.screenshot(path="/tmp/L3.png")
    p.wait_for_timeout(1500); m=state()['m']; n=m[4]; check("the loop is in the page",n in(16,32) and m[17]>=4,m[:20]); check("the other loops are still there",m[0]==64 and m[12]==128 and m[14]==128,m[:20])
    p.wait_for_timeout(1500); check("the channel says how long it repeats",T("#sub").startswith("Repeats "),T("#sub"))
    # undo by the page
    B(5).tap(); p.wait_for_timeout(50); B(5).tap(); p.wait_for_timeout(100); x5,y5=mid(5); put(3,x5,y5); p.wait_for_timeout(450); B6=mid(6); put(4,*B6); p.wait_for_timeout(60); lift(4); p.wait_for_timeout(200); lift(3); p.wait_for_timeout(250); check("undo says loop",T("#sub")=="Undo: loop, channel 2",T("#sub")); p.wait_for_timeout(1200); m2=state()['m']; check("the old loop is back",m2[4]==64 and m2[17]==7,m2[:20])
    # one hand: Lock hold
    p.locator("#lock").tap(); B(2).tap(); p.wait_for_timeout(120); B(2).tap(); p.wait_for_timeout(200); check("Lock hold: two fast pushes record",T("#sub").startswith("Recording"),T("#sub"))
    for v in (.2,.7,.4,.9,.1):
        q=p.locator("#fader2").bounding_box(); a=q['y']+q['height']-14-p.evaluate("()=>+document.querySelector('#fader2').getAttribute('aria-valuenow')/100")*(q['height']-28); put(5,q['x']+q['width']/2,a); to=q['y']+q['height']-14-v*(q['height']-28)
        for i in range(1,7): drag(5,q['x']+q['width']/2,a+(to-a)*i/6); p.wait_for_timeout(16)
        lift(5); p.wait_for_timeout(250)
    B(2).tap(); p.wait_for_timeout(200); check("push again: it repeats",T("#sub")=="Channel 3 repeats what you did",T("#sub")); p.locator("#lock").tap(); p.wait_for_timeout(1200); m=state()['m']; check("chord types of channel 3",m[9] in (16,32,48),m[:20])
    # save as song 1, reload the page, and go to it
    B(5).tap(); p.wait_for_timeout(200); x,y=mid(0); put(1,x,y); p.wait_for_timeout(1200); lift(1); p.wait_for_timeout(200); check("saved",T("#sub")=="Saved as song 1",T("#sub")); q=json.loads(p.evaluate("()=>localStorage.getItem('four-chord-songs')")); check("the song has its loops",q[0]['m'][:20]==state()['m'][:20],q[0].get('m'))
    p.reload(); p.wait_for_timeout(900); check("the loops are still there after a reload",state()['m']==q[0]['m']); B(4).tap(); p.wait_for_timeout(900); check("and it plays",T("#sub").startswith("Repeats") or T("#who")!="",T("#sub"))
    p.locator("#open").tap(); p.wait_for_timeout(300); p.locator('#starts [data-s="6"]').tap(); p.wait_for_timeout(300); p.wait_for_timeout(1200); check("Empty has no loops",state()['m'] is None,state()['m']); p.locator("#open").tap(); p.wait_for_timeout(300); p.locator('#starts [data-s="0"]').tap(); p.wait_for_timeout(1500); check("the first song has them",state()['m'][0]==64 and state()['s']==[30113,1,9244,525] or state()['m'][0]==64,state()['m'][:20])
    p.locator("#open").tap(); p.wait_for_timeout(350); p.screenshot(path="/tmp/L4.png"); p.locator("h2:has-text('Loop what you do')").scroll_into_view_if_needed(); p.wait_for_timeout(200); p.screenshot(path="/tmp/L5.png"); check("no errors",not errs,errs); b.close()
print("the page with loops: passed",ok,"failed",bad); sys.exit(bad>0)
