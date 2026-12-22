"""The page: tap a beat, add to it, change the drums, record the faders without a held button."""
import sys,json; sys.path.insert(0,'test'); from page import *
ok=bad=0; SND,CH,RHY,MUTE=5,2,3,10
def check(name,good,*info):
    global ok,bad
    if good: ok+=1
    else: bad+=1; print("FAILED",name,*info)
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"]); c=b.new_context(viewport=dict(width=390,height=744),device_scale_factor=2,has_touch=True,is_mobile=True); p=c.new_page(); errs=[]; p.on("pageerror",lambda e:errs.append(str(e))); p.on("console",lambda m:errs.append(m.text) if m.type=="error" and "ERR_" not in m.text else None)
    p.goto(URL); p.wait_for_timeout(700); T=lambda s:p.locator(s).inner_text().replace("\n"," ").replace("\u2060",""); B=lambda n:p.locator(f'[data-b="{n}"]'); s=c.new_cdp_session(p); fingers={}
    def send(kind): s.send("Input.dispatchTouchEvent",dict(type=kind,touchPoints=[dict(x=x,y=y,id=i) for i,(x,y) in fingers.items()]))
    mid=lambda n:(lambda r:(r['x']+r['width']/2,r['y']+r['height']/2))(B(n).bounding_box()); at={n:mid(n) for n in range(10)}
    def up(n): fingers.pop(n); send("touchMove" if fingers else "touchEnd")    # the page gets a pointerup for the point that is missing
    def tap(n,ms=40): fingers[n]=at[n]; send("touchStart"); p.wait_for_timeout(ms); up(n)
    def drag(i,x,y): fingers[i]=(x,y); send("touchMove")
    state=lambda:p.evaluate("()=>JSON.parse(localStorage.getItem('four-chord-1'))"); words=lambda:[p.locator(f'[data-b="{n}"]').inner_text().replace("\n"," ") for n in range(10)]+[T("#lp"),T("#lf"),T("#lr"),T("#lv"),"| "+T("#tip span")]; lanes=lambda:[p.locator(f'#fader{n}').get_attribute('aria-valuetext') for n in range(1,5)]
    def fader(n,v,ms=16,steps=6):
        q=p.locator(f"#fader{n}").bounding_box(); y=lambda u:q['y']+q['height']-14-u*(q['height']-28); a=y(p.evaluate(f"()=>+document.querySelector('#fader{n}').getAttribute('aria-valuenow')/100")); x=q['x']+q['width']/2; fingers[20+n]=(x,a); send("touchStart")
        for i in range(1,steps+1): drag(20+n,x,a+(y(v)-a)*i/steps); p.wait_for_timeout(ms)
        up(20+n)
    # while the song plays: track 4, Function, rocker up, a beat of one bar at 116 BPM, Play
    tap(4); p.wait_for_timeout(900); tap(3); p.wait_for_timeout(200); tap(5); p.wait_for_timeout(200); check("the songs show the way",T("#sub")=="Hold one to save there" and words()[8:10]==["Record","Drums"],words()); print("songs",words(),lanes()); p.screenshot(path="/tmp/D0.png")
    tap(9); p.wait_for_timeout(250); check("it says what to do",T("#root")=="Drums" and T("#sub")=="Tap a beat on the track buttons",T("#root"),T("#sub")); print("wait",words(),lanes()); p.screenshot(path="/tmp/D1.png")
    step=60000/116/4; t0=p.evaluate("()=>performance.now()"); plan=[(0,0),(4,1),(6,2),(8,0),(10,0),(12,1),(14,2)]; said=[]
    for st,d in plan:
        w=st*step-(p.evaluate("()=>performance.now()")-t0); p.wait_for_timeout(max(0,w)); tap(d,30); said.append(T("#sub"))
    p.screenshot(path="/tmp/D2.png"); check("it says how long the loop is",said[-1].startswith("Recording. Play now:"),said); print("record",words(),lanes())
    w=16*step-(p.evaluate("()=>performance.now()")-t0); p.wait_for_timeout(max(0,w)); tap(4); p.wait_for_timeout(200); check("it loops",T("#sub")=="It loops. Tap to add more",T("#sub")); print("loop",words(),lanes()); p.screenshot(path="/tmp/D3.png")
    p.wait_for_timeout(2900); check("then it says how to go on",T("#sub")=="Tap to add more. Play: done",T("#sub")); m=state(); q=m['p'][36:48]; check("channel 4 has drums and a beat of one bar",q[SND]==8 and q[RHY]==12 and q[MUTE]==0 and m['m'][14]==16 and m['m'][19]==len(plan),q,m['m'][:20])
    tap(3); p.wait_for_timeout(150); tap(3); p.wait_for_timeout(1300); m2=state(); count=lambda q:sum(bin(v&15).count('1') for v in q['m'][20+sum(q['m'][16:19]):]); check("two fast taps are two hits, not a take",count(m2)>count(m) and m2['m'][12:16]==[0,0,16,0] and T("#sub").startswith("Tap to add"),count(m),count(m2),m2['m'][:20]); tap(9); p.wait_for_timeout(1300); check("rocker up: the next kit",state()['p'][36+CH]//3==(q[CH]//3+1)%4); p.screenshot(path="/tmp/D4.png")
    parts=lambda q:sum(1 for v in q['m'][20+sum(q['m'][16:19]):] if v>>4&3); a=state(); fingers[2]=at[2]; send("touchStart"); p.wait_for_timeout(800); w=words(); print("roll",w); check("hold a drum: it rolls",w[8:10]==["Slower","Faster"] and T("#lr")=="Roll 32nds" and w[-1]=="| It rolls until you let go. Push the rocker: faster or slower.",w); tap(8,40); p.wait_for_timeout(250); check("rocker down: slower",T("#lr")=="Roll Triplets",T("#lr")); p.screenshot(path="/tmp/D4b.png"); up(2); p.wait_for_timeout(1300); z=state(); check("the loop has it, between the steps",parts(z)>parts(a)+4 and count(z)>count(a)+6,parts(a),parts(z),count(a),count(z)); check("the rocker is for the kit again",words()[8:10]==["New beat","Next kit"] and T("#lr").strip()=="",words()); p.wait_for_timeout(1500); p.screenshot(path="/tmp/D4c.png")
    tap(4); p.wait_for_timeout(200); check("Play: done, and it plays on",T("#root")=="Metal" and T("#lp").strip()=="Stop",T("#root"),words()); p.wait_for_timeout(300); check("the display says how long the beat is",T("#sub")=="Your beat repeats 1 bar",T("#sub")); p.screenshot(path="/tmp/D5.png")
    # hold the channel: its faders
    fingers[3]=at[3]; send("touchStart"); p.wait_for_timeout(500); print("edit",words(),lanes()); check("the faders of a drum channel",[x.split()[0] for x in lanes()]==['Tune','Kit','Beat','Tone'] and lanes()[2]=="Beat Own",lanes()); p.screenshot(path="/tmp/D6.png"); fader(3,.45); p.wait_for_timeout(200); x=lanes()[2]; check("fader 3: a ready beat",x!="Beat Own" and x.startswith("Beat"),x); up(3); p.wait_for_timeout(300); check("the display names the ready beat",T("#sub").startswith("Ready beat: "),T("#sub")); p.screenshot(path="/tmp/D7.png")
    # undo until the glass melody is back
    said=[]
    for _ in range(10):
        fingers[5]=at[5]; send("touchStart"); p.wait_for_timeout(420); fingers[6]=at[6]; send("touchStart"); p.wait_for_timeout(50); up(6); p.wait_for_timeout(120); up(5); p.wait_for_timeout(160); u=T("#sub")
        said.append(u)
        if T("#who")=="Channel 4, Glass": break
    check("undo says that the drums are gone",T("#who")=="Channel 4, Glass" and u=="Undo: drums, channel 4",T("#who"),u); check("undo names the parts of the drums",said[:4]==["Undo: beat, channel 4","Undo: beat, channel 4","Undo: kit, channel 4","Undo: beat, channel 4"],said)
    # record the faders without a held button
    tap(1); p.wait_for_timeout(400); tap(1); p.wait_for_timeout(500); tap(5); p.wait_for_timeout(150); tap(8); p.wait_for_timeout(250); check("rocker down: it waits for a fader",T("#sub")=="Move a fader. It records from there" and T("#who").startswith("Channel 2"),T("#sub")); print("latch",words(),lanes()); p.screenshot(path="/tmp/D8.png")
    for v in (.2,.7,.4,.9,.1): fader(1,v); p.wait_for_timeout(330)
    check("it records",T("#sub").startswith("Recording. Play now:"),T("#sub")); p.screenshot(path="/tmp/D9.png"); tap(4); p.wait_for_timeout(250); check("Play: it repeats",T("#sub")=="Channel 2 repeats what you did",T("#sub")); p.wait_for_timeout(1300); m=state()['m']; check("the loop is in the page",m[4]>=16 and m[17]>2,m[:20]); check("the sound plays on",T("#lp").strip()=="Stop",words())
    # Lock hold: Function two times; the taps are hits
    p.locator("#lock").tap(); tap(3); p.wait_for_timeout(600); tap(3); p.wait_for_timeout(300); tap(5); p.wait_for_timeout(200); tap(5); p.wait_for_timeout(200); check("Lock hold: the songs are open",T("#root")=="Songs",T("#root")); tap(9); p.wait_for_timeout(200); check("Lock hold: drums",T("#root")=="Drums",T("#root"))
    for d in (0,0,1,0): tap(d); p.wait_for_timeout(int(4*step)-40)
    tap(4); p.wait_for_timeout(1500); m=state(); check("Lock hold: a beat",m['p'][36+SND]==8 and m['m'][19]==4,m['m'][:20]); tap(4); p.wait_for_timeout(200); check("done",T("#root")!="Drums")
    check("no error",not errs,errs); b.close()
    # with the keyboard, and the songs menu from silence
    b,p,errs=open_page(pw,1200,900,mobile=False); p.keyboard.press("4"); p.wait_for_timeout(300); p.keyboard.press("f"); p.wait_for_timeout(150); p.keyboard.press("ArrowUp"); p.wait_for_timeout(800); T=lambda s:p.locator(s).inner_text().replace("\n"," ").replace("\u2060",""); check("keys: it waits, no sound",T("#root")=="Drums",T("#root")); p.screenshot(path="/tmp/D10.png")
    for k in "1213": p.keyboard.press(k); p.wait_for_timeout(int(4*step))
    p.keyboard.press(" "); p.wait_for_timeout(200); check("keys: it loops",T("#sub")=="It loops. Tap to add more",T("#sub")); p.keyboard.press("f"); p.wait_for_timeout(200); check("keys: Function is done too",T("#root") in('Deep','Punch','80s','Metal'),T("#root")); p.screenshot(path="/tmp/D11.png"); check("no error with keys",not errs,errs); b.close()
with sync_playwright() as pw:
    # the display has the same height for notes, for drums, and for each word
    for w,h in ((390,744),(390,560),(360,640),(1200,900),(1200,630),(800,400)):
        b,p,errs=open_page(pw,w,h,mobile=w<600); H=lambda:round(p.evaluate("()=>document.querySelector('#show').getBoundingClientRect().height")); q=p.locator('#tip button'); q.click() if q.is_visible() else None; p.wait_for_timeout(100); a={"notes":H()}
        p.evaluate("()=>[...document.querySelectorAll('#starts button')].find(e=>e.textContent=='With drums').click()"); p.wait_for_timeout(300); a["chords"]=H(); p.locator('[data-b="3"]').click(); p.wait_for_timeout(300); a["drums"]=H(); p.locator('[data-b="5"]').click(); p.wait_for_timeout(200); a["songs"]=H(); p.locator('[data-b="9"]').click(); p.wait_for_timeout(200); a["tap"]=H(); p.screenshot(path=f"/tmp/H{w}x{h}.png"); check(f"{w} x {h}: the display does not jump",max(a.values())-min(a.values())<=1,a); b.close()
print("the page with drums: passed",ok,"failed",bad); sys.exit(bad>0)
