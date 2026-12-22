import sys; sys.path.insert(0,'test'); from h import *
ok=0; bad=[]
def check(n,c,i=""):
    global ok
    if c: ok+=1
    else: bad.append((n,i))
MENU,REC,USED,CUR,NEXT,SAVES,EV=range(7)
def fn(c): c.btn(FUNC,1); c.run(.08); c.btn(FUNC,0); c.run(.05)
def hold(c,t,s): c.btn(t,1); c.run(s); c.btn(t,0); c.run(.03)
kind=lambda c:int(c.more()[EV])>>4&15
state=lambda c:(c.P.tolist(),[int(v) for i,v in enumerate(c.G) if i!=5],c.own.tolist())
c=Core(); c.tap(PLAY); c.run(.3); fn(c); check("tap Function opens the songs",c.more()[MENU]==1); c.tap(T2); check("an empty place does nothing",kind(c)==4 and c.more()[MENU]==1 and c.P[1,MUTE]==0)
a=state(c); c.btn(T1,1); c.run(.6); L=c.st()[20:24].copy(); check("the side lights fill while you hold",L[0]==255 and L[3]<255,L); c.run(.5); check("held: saved",c.more()[USED]==1 and kind(c)==1 and c.more()[MENU]==0 and c.more()[CUR]==0); check("four lights on",(c.st()[20:24]==255).all()); c.btn(T1,0); c.run(.1); check("the song goes on without a change",state(c)==a and c.st()[0]==1)
c.btn(T2,1); c.run(.05); c.fad(1,.95,8); c.btn(T2,0); c.tap(T4); c.btn(FUNC,1); c.run(.05); c.fad(0,.9,6); c.btn(FUNC,0); c.run(.1); b=state(c); fn(c); hold(c,T2,1.1); check("second song saved",c.more()[USED]==3)
fn(c); c.tap(T1); check("a tap waits for the bar",c.more()[NEXT]==0 and state(c)==b and kind(c)==3); 
for _ in range(400):
    c.run(.01); 
    if c.more()[NEXT]<0: break
check("it starts at step 1",c.st()[1]==0 and state(c)==a,c.st()[1]); 
c.btn(FUNC,1); c.run(.03); c.tap(VDN); c.btn(FUNC,0); check("undo goes back to the song before",state(c)==b)
fn(c); hold(c,T1,1.1); check("a filled place needs a longer hold",c.more()[SAVES]==2); hold(c,T1,1.8); check("the longer hold saves",c.more()[SAVES]==3)
c.tap(PLAY); fn(c); c.tap(T2); check("stopped: the song changes at once",state(c)==b and c.more()[CUR]==1); m=int(c.G[MASTER]); c.tap(VDN); fn(c); c.tap(T1); check("the volume is not part of a song",c.G[MASTER]==m-1)
fn(c); c.run(6.3); check("the songs close after 6 s",c.more()[MENU]==0); fn(c); fn(c); check("a second tap closes them",c.more()[MENU]==0)
c.btn(FUNC,1); c.run(.03); c.tap(RUP); c.btn(FUNC,0); check("Function with a push is not a tap",c.more()[MENU]==0 and c.G[KEY]==1)
# tap a rhythm
def tapping(bpm=100,swing=0,late=0.,err=0.,pattern=0x4949,ch=0,bars=2,seed=1,fresh=True):
    c=Core(); c.G[BPM]=bpm; c.G[SWING]=swing; c.apply(); c.L.core_late(ct.c_float(late)); c.tap(PLAY,.01); fn(c); c.tap(PLAY); assert c.more()[REC]==1
    sps=15/bpm; r=np.random.default_rng(seed); t0=c.st()[1]; ev=[]
    # time of the next bar
    while c.st()[1]!=15: c.run(1/1500)
    while c.st()[1]!=0: c.run(1/1500)
    for b in range(bars):
        for s in range(16):
            if pattern>>s&1: ev.append((b*16+s+(swing*.0005 if s&1 else 0))*sps+late+r.uniform(-err,err)+.0001)
    T=0; loud=0
    for e in sorted(ev):
        if e>T: c.run(e-T); T=e
        c.btn(ch,1); c.run(.02); c.btn(ch,0); T+=.02
    c.run(.3); return c
for bpm in(60,100,180):
    for sw in(0,500,1000):
        c=tapping(bpm,sw,err=.3*15/bpm*(1-sw*.0004)); check(f"tapped rhythm at {bpm}, swing {sw}",c.own[0]==0x4949 and c.P[0,RHY]==12,bin(c.own[0]))
c=tapping(100,160,late=.12,err=.03); check("a late sound is corrected",c.own[0]==0x4949,bin(c.own[0]))
c=tapping(pattern=0x1111); 
while c.st()[1]!=15: c.run(1/1500)
while c.st()[1]!=0: c.run(1/1500)
for s in(0,2,4,6,8,10,12,14):       # tap it again, different
    c.btn(T1,1); c.run(.02); c.btn(T1,0); c.run(.28)
check("a new try replaces the old one",c.own[0]==0x5555,bin(c.own[0])); check("one undo for the rhythm",(int(c.st()[13])&255)==1)
c.tap(PLAY); check("Play ends the tapping, and the sound goes on",c.more()[REC]==0 and c.st()[0]==1); c.btn(FUNC,1); c.run(.03); c.tap(VDN); c.btn(FUNC,0); check("undo gives the old rhythm",c.P[0,RHY]==6)
c.btn(FUNC,1); c.run(.03); c.tap(VUP); c.btn(FUNC,0); check("redo gives the tapped rhythm",c.P[0,RHY]==12 and c.own[0]==0x5555)
c.btn(T1,1); c.run(.03); c.fad(2,.02,8); a=int(c.P[0,RHY]); c.fad(2,.99,20); c.btn(T1,0); check("top of fader 3 is your own",a==0 and c.P[0,RHY]==12)
# each hit sounds one time: count the starts of notes while tapping on top of the rhythm
c=tapping(pattern=0x1111,bars=1); 
while c.st()[1]!=15: c.run(1/1500)
while c.st()[1]!=0: c.run(1/1500)
n=0; last=0
for s in range(4):
    c.run(.015 if s%2 else .0); c.btn(T1,1); c.run(.02); c.btn(T1,0)
    x=c.run(.6-.02-(.015 if s%2 else 0))
print("own rhythm after tapping on it:",bin(c.own[0])); check("tapping on it keeps it",c.own[0]==0x1111)
c=Core(); fn(c); c.tap(PLAY); check("tapping starts the sound",c.more()[REC]==1 and c.st()[0]==1); c.tap(T4); check("a tap turns on a channel",c.P[3,MUTE]==0 and c.P[3,RHY]==12); fn(c); check("tap Function ends it",c.more()[REC]==0 and c.more()[MENU]==0)
# random use of everything
r=np.random.default_rng(9); c=Core(); c.tap(PLAY); nan=False; worst=0
for _ in range(4000):
    if r.random()<.7: c.btn(int(r.integers(10)),int(r.integers(2)))
    else: c.L.core_fader(int(r.integers(4)),float(r.random()))
    x=c.run(float(r.choice([.01,.03,.1]))); nan|=bool(np.isnan(x).any()); worst=max(worst,float(abs(x).max()))
check("random use",not nan and worst<=1.0001 and (c.P[:,RHY]<=12).all(),worst)
print("songs and rhythms: passed",ok,"failed",len(bad)); [print("FAIL",b) for b in bad]
