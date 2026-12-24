"""Drums: four sounds on one channel, a beat that a person taps, and recording without a held button."""
import sys; sys.path.insert(0,'test'); from h import *
ok=bad=0
def check(name,good,*info):
    global ok,bad
    if good: ok+=1
    else: bad+=1; print("FAILED",name,*info)
DRUMS=8; K,S,H,C_=1,2,4,8; REC=1; LOOP,FULL=6,7; pos=lambda r:(r+.5)/12
def fn(c,b=None):                            # tap Function, or hold it and tap a button
    if b is None: c.tap(FUNC,.05); c.run(.03); return
    c.btn(FUNC,1); c.run(.03); c.tap(b,.05); c.run(.03); c.btn(FUNC,0); c.run(.03)
def song(bpm=120,**k): c=Core(); c.load(WALK[0],[bpm,0,300,300,0,13,0],**k); c.s=15/bpm; return c
def to(c,step):
    while c.st()[1]==step: c.run(.0007)
    while c.st()[1]!=step: c.run(.0007)
def beat(c,ch):                              # the tapped beat of a channel: length, {step: drums}
    q=c.loops().get((ch,2)); return (q[0],{int(a):int(v)-64 for a,v in q[1]}) if q and q[1][0][1]>64 else None
def play(c,hits,s0=0):                       # hits: [(step from now, drum), ...], the time of now is a step boundary
    t=0
    for st,d in hits:
        w=st*c.s-t; 
        if w>0: c.run(w); t+=w
        c.tap(d,.03); t+=.03
    return t
rec=lambda c:int(c.more()[REC])&15; rolling=lambda c:int(c.more()[REC])>>4; event=lambda c:int(c.more()[6])>>4&15
def onsets(c,sec):                           # when each drum sounds, from its light (only in the drum mode)
    o={d:[] for d in range(4)}; was=[0]*4; n=int(sec/.004)
    for i in range(n):
        c.run(.004); L=[int(v) for v in c.st()[16:20]]
        for d in range(4):
            if L[d]>was[d]+60: o[d].append(i*.004)
            was[d]=L[d]
    return o

# ---------- the sounds ----------
for kit in range(4):
    for d in range(4):
        c=song(); p=[list(q) for q in WALK[0]]; [q.__setitem__(MUTE,1) for q in p]; p[1]=[0,3,kit*3+1,12,500,DRUMS,0,1,0,0,0,900]; c.load(p,[120,0,0,0,0,16,0],[0]*4+[0,0,128,0]+[0]*8+[0,1,0,0]+[2<<7|64|1<<d]); c.run(.1); c.btn(PLAY,1); x=c.run(.3); y=c.run(2.5); check(f"kit {kit}, drum {d}: it sounds, then it is silent",.05<abs(x).max()<1 and np.isfinite(x).all() and abs(y[-4800:]).max()<1e-4,abs(x).max(),abs(y[-4800:]).max()); check("no voice stays on",c.st()[15]==0)
c=song(); seen=[]; [(fn(c,T2),seen.append(int(c.P[1,SOUND]))) for _ in range(9)]; check("the ninth sound is Drums, then Bass again",sorted(seen)==list(range(9)),seen)
c=song(); c.P[1,SOUND]=DRUMS; c.P[1,RHY]=6; c.apply(); [c.P.__setitem__((i,MUTE),1) for i in (0,2,3)]; c.tap(PLAY,.01); c.run(16*c.s-.03); check("a ready beat: Motor",[[d for d in range(4) if q[d]>=0] for q in c.H[1]]==[[0,2],[],[2],[],[0,1,2],[],[2],[]]*2 and set(c.H[1].ravel().tolist())=={-1,1},c.H[1].tolist())
c=song(); c.P[1,SOUND]=DRUMS; c.apply(); c.tap(PLAY); c.btn(T2,1); c.run(.4); v=[]; [(c.L.core_fader(2,pos(r)),c.run(.05),v.append(int(c.P[1,RHY]))) for r in (2,8,11)]; check("fader 3: twelve ready beats",v==[2,8,11],v); before=c.P[1].copy(); c.tap(RUP); c.btn(FUNC,1); c.run(.02); c.btn(FUNC,0); check("a drum channel has no arpeggio",(c.P[1]==before).all()); c.btn(T2,0)

# ---------- tap a beat while the song plays ----------
c=song(); c.tap(PLAY); c.run(1); c.tap(T4); check("tap track 4: it is selected, and off",c.st()[2]==3 and c.P[3,MUTE]==1); fn(c); check("the songs are open",c.more()[0]==1); c.tap(RUP); check("rocker up: it waits for a beat",rec(c)==2 and c.more()[0]==0); check("nothing has changed yet",c.P[3,SOUND]==3 and c.st()[13]&255==0)
to(c,0); play(c,[(0,T1),(4,T2),(8,T1),(10,T1),(12,T2),(14,T3)]); check("the channel is drums now, and on",c.P[3,SOUND]==DRUMS and c.P[3,MUTE]==0); check("the first pass is not a loop yet",beat(c,3) is None and rec(c)==2); check("the page knows the length",c.more()[20]&7==4 and 13<=c.more()[20]>>3<=15,c.more()[20]>>3)
c.run(1.8*c.s); c.tap(PLAY,.03); want=(16,{0:K,4:S,8:K,10:K,12:S,14:H}); check("Play: one bar repeats",beat(c,3)==want,beat(c,3)); check("the sound goes on",c.st()[0]==1); check("now taps add",rec(c)==3 and event(c)==LOOP and c.more()[6]&15==3)
to(c,0); o=onsets(c,16*c.s-.01); near=lambda t,st: abs(t-st*c.s)<.02; check("it plays the same beat",[len(o[d]) for d in range(4)]==[3,2,1,0] and near(o[0][1],8) and near(o[1][0],4),o)
to(c,2); play(c,[(0,T3),(4,T3),(8,T4)]); want=(16,{0:K,2:H,4:S,6:H,8:K,10:K|C_,12:S,14:H}); check("more taps, more hits",beat(c,3)==want,beat(c,3)); c.run(.5); u=c.st()[13]&255; fn(c,VDN); check("one undo: the taps that belong together",beat(c,3)==(16,{0:K,4:S,8:K,10:K,12:S,14:H}),beat(c,3)); fn(c,VUP); check("redo",beat(c,3)==want); check("still in the drum mode",rec(c)==3)
c.tap(PLAY,.05); check("Play again: done, and the song plays on",rec(c)==0 and c.st()[0]==1); c.run(.6); c.tap(T4); check("the track buttons are track buttons again",c.P[3,MUTE]==1 and beat(c,3)==want); c.run(.6); c.tap(T4); c.tap(PLAY); check("Play stops now",c.st()[0]==0)
[fn(c,VDN) for _ in range(2)]; check("undo again: the old sound of the channel is back",c.P[3,SOUND]==3 and beat(c,3) is None,c.P[3].tolist())

# ---------- from silence ----------
c=song(); c.tap(T4); fn(c); c.tap(RUP); c.run(1.3); check("stopped: it waits",c.st()[0]==0 and rec(c)==2); c.btn(T1,1); c.run(.002); check("the first tap starts the song",c.st()[0]==1 and c.st()[1]==0); x=c.run(.05); check("and it sounds at once",abs(x).max()>.1,abs(x).max()); c.btn(T1,0); c.run(4*c.s-.052); play(c,[(0,T2),(4,T1),(8,T2)]); c.run(4*c.s-.03); c.tap(PLAY,.03); check("the first tap is step 1",beat(c,3)==(16,{0:K,4:S,8:K,12:S}),beat(c,3))
c.tap(PLAY); c.tap(PLAY); c.run(.5); c.tap(PLAY,.01); c.run(c.s*16-.04); check("Play starts it at its beginning",[int(q[0]) for q in c.H[3]]==[1,-1,-1,-1,-1,-1,-1,-1]*2 and [int(q[1]) for q in c.H[3]]==[-1,-1,-1,-1,1,-1,-1,-1]*2,c.H[3].tolist())
c=song(); fn(c); c.tap(RUP); c.tap(PLAY); check("Play before the first tap: nothing",rec(c)==0 and c.st()[0]==0 and c.st()[13]&255==0 and (c.P[:,SOUND]!=DRUMS).all())

# ---------- two bars, timing errors, no double hits ----------
c=song(126); c.L.core_late(.03); c.tap(PLAY); c.run(.5); c.tap(T3); fn(c); c.tap(RUP); r=np.random.default_rng(5); plan=[(0,0),(4,1),(7,0),(10,0),(12,1),(16,0),(18,2),(20,1),(22,2),(23,0),(26,0),(28,1),(30,3)]; to(c,0); t=0.
for st,d in plan:
    w=.03+st*c.s+r.normal(0,.014); w=max(w,t+.035); c.run(w-t); c.tap(d,.025); t=w+.025
c.run(.03+32*c.s+.05-t); c.tap(PLAY,.03); want={}
for st,d in plan: want[st]=want.get(st,0)|1<<d
check("two bars with small timing errors",beat(c,2)==(32,want),beat(c,2)); o=None; to(c,0); o=onsets(c,32*c.s-.01); check("each hit sounds one time",sum(len(v) for v in o.values())==len(plan),{k:len(v) for k,v in o.items()})
c.L.core_late(0); to(c,15); c.run(.6*c.s); c.btn(T4,1); o=onsets(c,.2); c.btn(T4,0); check("a tap just before its step does not sound two times",len(o[3])<=1,o[3])
for hold,want in ((7,8),(15,16),(17,16),(30,32),(66,64),(125,128)):
    c=song(150); c.tap(PLAY); fn(c); c.tap(RUP); to(c,0); play(c,[(0,T1),(3,T2)]); c.run((hold-3)*c.s-.03); c.tap(PLAY,.02); check(f"Play after {hold} steps: {want}",beat(c,3)[0]==want,beat(c,3))
c=song(150); c.tap(PLAY); fn(c); c.tap(RUP); to(c,0); play(c,[(0,T1),(3,T2)]); c.run(128*c.s); check("after 8 bars it closes by itself",beat(c,3)==(128,{0:K,3:S}) and rec(c)==3,beat(c,3))

# ---------- faster than 16ths: 32nds and triplets, and a roll ----------
def fine(c,ch):                              # the beat with the parts of a step: {(step, part): drums}
    q=c.loops().get((ch,2)); return (q[0],{(int(a),int(v)>>4&3):int(v)&15 for a,v in q[1]}) if q else None
def when(sts,s): return [(a*s,d) for a,d in sts]
def hands(c,plan,end):                       # plan: [(time in steps, drum)], end in steps; short pushes, and two may overlap
    ev=sorted([(a*c.s,1,d) for a,d in plan]+[(a*c.s+.024,0,d) for a,d in plan]); t=0.
    for x,v,d in ev:
        if x-t>.0003: n=round((x-t)*1500); c.run(n/1500); t+=n/1500
        c.btn(d,v)
    c.run(end*c.s-t)
new=lambda bpm=90,**k:(lambda c:(c.tap(PLAY),fn(c),c.tap(RUP),to(c,0),c)[-1])(song(bpm,**k))
c=new(); hands(c,[(0,T1),(4,T2),(8,T1),(12,T2)]+[(12+i/2,T3) for i in range(1,8)],16); c.tap(PLAY,.02); want=(16,{(0,0):K,(4,0):S,(8,0):K,(12,0):S,**{(12+i//2,2*(i%2)):H for i in range(1,8)}}); check("32nds",fine(c,3)==want,fine(c,3))
to(c,0); o=onsets(c,16*c.s-.01); check("they sound in time",[len(v) for v in o.values()] in([2,2,7,0],[2,2,8,0]) and all(abs(t-(12+i/2)*c.s)<.012 for i,t in enumerate(o[2][-7:],1)),o); check("the display has them",[int(v) for v in c.H[3][12:,2]]==[4,5,5,5],c.H[3][12:].tolist())
c=new(100); hands(c,[(0,T1),(8,T1)]+[(4*i/3,T3) for i in range(12)],16); c.tap(PLAY,.02); f=fine(c,3)[1]; check("triplets",[k for k,v in f.items() if v&H]==[(4*b+i,p) for b in range(4) for i,p in ((0,0),(1,1),(2,3))],f); to(c,0); o=onsets(c,16*c.s-.01); check("triplets sound in time",len(o[2])==12-(o[2][0]>.02) and all(min(abs(t-4*i/3*c.s) for i in range(12))<.012 for t in o[2]),o[2])
c=song(90); c.G[SWING]=500; c.apply(); c.tap(PLAY); fn(c); c.tap(RUP); to(c,0); at=lambda k:k+.25*(k%2) if k==int(k) else k+.125; hands(c,[(0,T1)]+[(at(i/2),T3) for i in range(1,16)],16); c.tap(PLAY,.02); f=fine(c,3)[1]; check("swing: the same places",set(f)=={(i//2,2*(i%2)) for i in range(16)},f); to(c,15); c.run(.9*c.s); o=onsets(c,16*c.s-.01); check("swing: the same times",len(o[2])>=14 and all(min(abs(t-(at(i/2)+.1)*c.s) for i in range(16))<.016 for t in o[2]),o[2])
c=new(120); hands(c,[(0,T1),(4.45,T2),(7.6,T1),(12.3,T2)],16); c.tap(PLAY,.02); check("slow taps stay on 16ths",{p for _,p in fine(c,3)[1]}=={0},fine(c,3))
# in the second round
c=new(); hands(c,[(0,T1),(4,T2),(8,T1),(12,T2)],16); c.tap(PLAY,.02); to(c,0); hands(c,[(8+i/2,T3) for i in range(8)]+[(12,T4)],15); want=(16,{(0,0):K,(4,0):S,(8,0):K|H,(12,0):S|C_,**{(8+i//2,2*(i%2)):H for i in range(1,8)}}); check("32nds on top",fine(c,3)==want,fine(c,3)); to(c,0); o=onsets(c,16*c.s-.01); check("each one sounds one time",[len(v) for v in o.values()]==[2-(o[0][0]>.1),2,8,1],o); c.run(1); fn(c,VDN); check("one undo for all of them",fine(c,3)==(16,{(0,0):K,(4,0):S,(8,0):K,(12,0):S}),fine(c,3)); fn(c,VUP); check("redo brings them back",fine(c,3)==want)
# a roll: hold a drum
c=new(120); c.tap(T1,.03); c.run(8*c.s-.03); c.btn(T3,1); c.run(.2); check("a push of 0.2 s is not a roll yet",rolling(c)==0); c.run(.15); check("then it rolls, in 32nds",rolling(c)==4); c.run(5.8*c.s-.35); c.btn(T3,0); c.run(.01); check("until you let go",rolling(c)==0); c.run(2.2*c.s-.01); c.tap(PLAY,.02); f=fine(c,3); check("the loop has the full roll, also its start",f[0]==16 and [k for k,v in f[1].items() if v&H]==[(8+i//2,2*(i%2)) for i in range(12)],f); to(c,0); o=onsets(c,16*c.s-.01); check("and plays it",len(o[2])-(o[2][0]<.1)==12,o[2])
c=new(120); c.tap(T1,.03); c.run(4*c.s-.03); c.btn(T2,1); c.run(.3); c.tap(RDN,.03); check("rocker down while it rolls: slower",rolling(c)==3); c.run(8*c.s-.33); c.btn(T2,0); c.run(4*c.s); c.tap(PLAY,.02); f=fine(c,3)[1]; check("triplets from there",{(8,0),(8,3),(9,1),(10,0),(10,3),(11,1)}<=set(f) and (9,2) not in f,f); k0=c.P[3,CHORD]; c.btn(T3,1); c.run(.3); [c.tap(RDN,.03) for _ in range(3)]; check("8ths are the slowest",rolling(c)==1 and c.P[3,CHORD]==k0 and rec(c)==3); [c.tap(RUP,.03) for _ in range(5)]; check("32nds are the fastest",rolling(c)==4 and c.P[3,CHORD]==k0); c.btn(T3,0); c.tap(RUP); check("nothing held: the next kit",c.P[3,CHORD]!=k0)
c=new(120); hands(c,[(0,T1),(8,T1)],16); c.tap(PLAY,.02); to(c,0); u=c.st()[13]&255; c.btn(T3,1); c.run(8*c.s); c.btn(T3,0); f=fine(c,3)[1]; check("a roll on top",sum(v&H>0 for v in f.values()) in(16,17),f); check("it is one change",(c.st()[13]&255)==u+1,(u,c.st()[13]&255)); c.run(16*c.s); fn(c,VDN); check("undo",fine(c,3)==(16,{(0,0):K,(8,0):K}),fine(c,3)); c.run(2); u=c.st()[13]&255; c.btn(T2,1); c.run(.6); c.tap(RDN,.03); c.run(.5); c.btn(T2,0); c.run(.01); check("a change of speed is a part of the roll",(c.st()[13]&255)==u+1 and rolling(c)==0,(u,c.st()[13]&255))
c=new(116); hands(c,[(0,T1),(8,T1)],16); c.tap(PLAY,.02); to(c,2); c.run(.46*c.s); c.tap(T3); check("one tap alone is on a 16th, however late it is",[k for k,v in fine(c,3)[1].items() if v&H] in([(2,0)],[(3,0)]),fine(c,3))
c=new(120); c.tap(T1,.03); c.run(4*c.s-.03); c.btn(T3,1); c.run(12.2*c.s); c.tap(PLAY,.05); c.run(3*c.s); f=fine(c,3); check("the roll stops when the loop closes",f[0]==16 and {k for k,v in f[1].items() if v&H}=={(4+i//2,2*(i%2)) for i in range(24)},f); c.btn(T3,0)
c=new(120); c.btn(T1,1); c.run(130*c.s); f=fine(c,3); check("8 bars of roll: as many hits as fit",f[0]==128 and event(c)==FULL and int(c.M[16:20].sum())==244,(f[0],event(c),c.M[16:20])); c.btn(T1,0)

# ---------- the rocker, a ready beat as a start, the same drums again ----------
c=song(); c.P[1,SOUND]=DRUMS; c.P[1,RHY]=4; c.apply(); c.tap(PLAY); c.tap(T3); c.run(.6); c.tap(T3); fn(c); c.tap(RUP); check("it goes on with the drums that are there",rec(c)==3 and c.st()[2]==1); to(c,2); play(c,[(0,T3)]); check("a ready beat becomes your beat",beat(c,1)==(16,{0:K,2:H,4:K|S,8:K,12:K|S}) and c.P[1,RHY]==12,beat(c,1))
k0=c.P[1,CHORD]//3; c.tap(RUP); check("rocker up: the next kit",c.P[1,CHORD]//3==(k0+1)%4); old=beat(c,1); c.tap(RDN); check("rocker down: a new beat",rec(c)==2); x=[]; to(c,0); o=onsets(c,16*c.s); check("the old one is silent",sum(len(v) for v in o.values())==0,o); fn(c); check("but if you tap nothing, it stays",rec(c)==0 and beat(c,1)==old)
fn(c); c.tap(RUP); c.tap(RDN); to(c,0); play(c,[(0,T1),(8,T2)]); c.run(8*c.s-.03); c.tap(PLAY); check("the new beat",beat(c,1)==(16,{0:K,8:S}),beat(c,1)); fn(c,VDN); check("undo: the old one",beat(c,1)==old,beat(c,1)); fn(c,VUP); c.tap(PLAY)
c.btn(T2,1); c.run(.4); c.L.core_fader(2,pos(3)); c.run(.05); check("fader 3: a ready beat, and your beat is kept",c.P[1,RHY]==3 and beat(c,1)==(16,{0:K,8:S})); c.L.core_fader(2,.99); c.run(.05); check("at the top: your beat",c.P[1,RHY]==12); c.btn(T2,0)

# ---------- a loop of the faders on a drum channel; saved songs ----------
c.run(.6); c.tap(T2,.08); c.run(.1); c.btn(T2,1); c.run(.1); [(c.L.core_fader(3,v),c.run(4*c.s)) for v in (.2,.9,.3,.8)]; c.btn(T2,0); check("the tone repeats, the beat stays",(1,3) in c.loops() and beat(c,1)==(16,{0:K,8:S}),c.loops())
a=c.M.copy(); check("saved",c.L.core_save(2)==1); c.load(*WALK); fn(c); c.tap(T3); to(c,0); c.run(.01); check("the song has its beat",(c.M==a).all() and c.P[1,SOUND]==DRUMS); d=Core(); d.chip[:]=c.chip; d.L.core_boot(); fn(d); d.tap(T3); check("after power off and on",(d.M==a).all() and d.P[1,SOUND]==DRUMS)
c=song(); c.tap(PLAY); fn(c); c.tap(PLAY); check("the rhythm mode is still there",rec(c)==1); to(c,0); play(c,[(0,T3),(4,T3),(8,T3)]); check("and it still works",c.own[2]&0x111==0x111 and c.P[2,SOUND]==1); c.tap(PLAY)

# ---------- record the faders without a button ----------
c=song(); c.P[1]=[0,4,5,0,500,5,0,1,0,0,0,700]; c.apply(); c.tap(PLAY); c.run(.3); c.tap(T2); c.run(.6); c.tap(T2); fn(c); c.tap(RDN); check("rocker down: channel 2 is held, and it waits",c.st()[3]==1 and rec(c)==4 and c.more()[20]==0); c.run(2); check("it waits as long as you want",c.loops()=={} and rec(c)==4)
to(c,0); [(c.L.core_fader(0,pos(r)),c.run(8*c.s)) for r in (5,7,3,9)]; check("the first move starts it",rec(c)==5 and c.more()[20]&7==2); c.tap(PLAY,.03); L=c.loops(); check("Play: it repeats",L=={(1,0):(32,[(0,41),(8,43),(16,39),(24,45)])},L); check("nothing is held, and it plays on",c.st()[3]==-1 and rec(c)==0 and c.st()[0]==1 and event(c)==LOOP)
fn(c,VDN); check("one undo",c.loops()=={} and c.P[1,ROOT]==0); fn(c); c.tap(RDN); to(c,0); c.L.core_fader(3,.9); c.run(8*c.s); c.L.core_fader(3,.1); c.run(8*c.s); m=c.P[2,MUTE]; c.tap(T3); check("a track button ends it too",rec(c)==0 and (1,3) in c.loops() and c.P[2,MUTE]==m and c.st()[3]==-1,c.loops())
fn(c); c.tap(RDN); c.tap(PLAY); check("no move: nothing",rec(c)==0 and c.st()[0]==1); fn(c); c.tap(RDN); to(c,0); c.L.core_fader(0,.2); c.run(4*c.s); c.L.core_fader(0,.7); c.run(126*c.s); check("8 bars are the limit",rec(c)==0 and c.loops()[(1,0)][0]==128 and c.st()[3]==-1,rec(c))
c=song(); fn(c); c.tap(RDN); check("from silence: the song starts",c.st()[0]==1 and rec(c)==4); c.tap(FUNC); check("Function still changes the mode",c.P[3,MODE]==0); c.tap(PLAY)

# ---------- wrong data, a full song, wild use ----------
for name,e in (("a beat without a drum",[2<<7|64]),("a beat and a rhythm",[2<<7|65,1<<9|2<<7|3]),("only a part, no drum",[2<<7|80]),("the wrong lane",[3<<7|126])): c=song(); c.load(WALK[0],WALK[1],[0]*4+[0,0,16,0]+[0]*8+[0,len(e),0,0]+e); check(name+": no loops",c.loops()=={})
c=song(170); c.tap(PLAY); fn(c); c.tap(RUP); c.run(.1); r=np.random.default_rng(3)
for i in range(520): c.tap(int(r.integers(4)),.02); c.run(.022)
c.tap(PLAY,.02); n=int(c.M[16:20].sum()); check("8 bars full of drums",beat(c,3)[0]==128 and n<=244,n)
r=np.random.default_rng(int(sys.argv[1]) if len(sys.argv)>1 else 3); c=song(130); worst=0; modes=set()
for k in range(9000):
    u=r.random()
    if u<.03: fn(c); c.tap(int(r.choice([RUP,RUP,RDN,PLAY])))
    elif u<.45: c.btn(int(r.integers(4)),int(r.integers(2)))
    elif u<.75: c.L.core_fader(int(r.integers(4)),float(r.random()))
    elif u<.95: c.btn(int(r.integers(10)),int(r.integers(2)))
    elif u<.955: c.L.core_mark(); c.apply()
    elif u<.96: c.L.core_save(int(r.integers(4)))
    x=c.run(float(r.random())*.1); modes.add(rec(c)); assert np.isfinite(x).all(); worst=max(worst,float(abs(x).max()) if len(x) else 0)
    if k%40==0: m=c.M.copy(); d=Core(); d.load(c.P.tolist(),c.G.tolist(),m.tolist()); check("the list of changes is always correct",(d.M==m).all(),k); P=c.P; assert int(c.more()[22])&15 or (P[:,SOUND]<=8).all() and (P[:,RHY]<=12).all() and (P[:,CHORD]<=11).all() and (P[:,OCT]>0).all()
check("wild use saw all modes",modes=={0,1,2,3,4,5},modes)
print(f"wild use: peak {worst:.2f}"); print("drums: passed",ok,"failed",bad); sys.exit(bad>0)
