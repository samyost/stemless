"""Loops: two fast pushes on a track button, the second one stays down, and what the person then does repeats."""
import sys; sys.path.insert(0,'test'); from h import *
ok=bad=0
def check(name,good,*info):
    global ok,bad
    if good: ok+=1
    else: bad+=1; print("FAILED",name,*info)
PITCH,TYPE,RHYTHM,LTONE=range(4); LOOP,FULL=6,7
pos=lambda r:(r+.5)/12
def song(bpm=120,**k):                       # four quiet channels; channel 2 has long chords
    p=[list(q) for q in WALK[0]]; p[1]=[0,4,5,0,500,5,0,1,0,0,0,700]; c=Core(); c.load(p,[bpm,0,300,300,0,13,0],**k); c.st_=15/bpm; return c
def to(c,step):                              # run to the start of a step of the bar
    while c.st()[1]==step: c.run(.0007)
    while c.st()[1]!=step: c.run(.0007)
def grab(c,ch=1,at=0):                       # two fast pushes; the second one is down at step `at`
    if at is not None: to(c,(at-3)%16); c.run(3*c.st_-.25)
    c.tap(ch,.08); c.run(.17); c.btn(ch,1)
def go(c,f,x): c.L.core_fader(f,x)
event=lambda c:int(c.more()[6])>>4&15
pitches=lambda c,n,ch=1:[(c.run(c.st_/2),(int(c.P[ch,OCT])-1)*12+int(c.P[ch,ROOT]),c.run(c.st_/2))[1] for _ in range(n)]

# ---------- the basic use ----------
c=song(); c.tap(PLAY); grab(c); check("the take is on",c.more()[20]&7==2); s=c.st_
c.run(4*s); go(c,0,pos(5)); c.run(4*s); go(c,0,pos(7)); c.run(8*s); go(c,0,pos(3)); check("the change is heard at once",c.P[1,ROOT]==3); c.run(16*s); c.btn(T2,0)
L=c.loops(); check("two bars, four chords",L=={(1,PITCH):(32,[(0,36),(4,41),(8,43),(16,39)])},L); check("the page gets a message",event(c)==LOOP and c.more()[6]&15==1,hex(c.more()[6])); check("one step to undo",c.st()[13]&255==1)
to(c,0); x=pitches(c,64); check("it repeats in time",x[:32]==x[32:] and x[16:32]+x[:16]==[36]*4+[41]*4+[43]*8+[39]*16 or x[:32]==[36]*4+[41]*4+[43]*8+[39]*16,x[:32])
check("the lengths for the page",[int(v) for v in c.more()[16:20]]==[0,32,0,0],c.more()[16:20])

# ---------- how long ----------
for hold,want in ((3,4),(5,4),(7,8),(11,8),(13,16),(23,16),(25,32),(39,32),(41,48),(63,64),(100,96),(120,112),(125,128),(150,128)):
    c=song(150); c.tap(PLAY); grab(c); n=int(hold*c.st_/.02)
    for i in range(n): go(c,0,.5+.45*np.sin(i*.02*2.2)); c.run(.02)
    c.btn(T2,0); L=c.loops(); check(f"{hold} steps become {want}",L.get((1,PITCH),(0,))[0]==want,L.get((1,PITCH),(0,))[0])
c=song(150); c.tap(PLAY); grab(c); c.run(4*c.st_); go(c,0,.6); c.run(130*c.st_); check("after 8 bars it ends by itself",c.more()[20]==0 and c.loops()[(1,PITCH)][0]==128,c.loops())

c=song(150); c.tap(PLAY); grab(c); s=c.st_
for bar in range(9): go(c,0,pos((bar*5+1)%12)); c.run(16*s)
check("8 bars, one chord in each: all of them, also the first step",c.loops()[(1,PITCH)]==(128,[(16*b,36+(b*5+1)%12) for b in range(8)]),c.loops()); c.btn(T2,0)
c=song(); c.tap(PLAY); grab(c,1,13); go(c,0,pos(4)); c.run(1.2*c.st_); go(c,0,pos(9)); c.run(1.2*c.st_); c.btn(T2,0); L=c.loops(); x=[v for v in pitches(c,24)]; check("a very short loop before the bar",(1,PITCH) in L and L[(1,PITCH)][0]==4 and x[4:8]==x[8:12]==x[12:16] and set(x[4:8])=={40,45},(L,x))
c=song(); c.tap(PLAY); grab(c,1,8); [(go(c,0,pos(r)),c.run(2*c.st_)) for r in (2,5,7,9)]; c.btn(T2,0); L=c.loops(); check("half a bar in the middle of a bar",L=={(1,PITCH):(8,[(0,38),(2,41),(4,43),(6,45)])},L)

# ---------- the first push of the two, and what stays the same ----------
c=song(); c.tap(PLAY); to(c,4); c.tap(T2,.08); check("one tap: off",c.P[1,MUTE]==1); c.run(.1); c.tap(T2,.08); check("two taps: on again",c.P[1,MUTE]==0); c.run(.6); c.tap(T2); c.run(.6); c.tap(T2,.08); c.run(.1); c.tap(T2,.08); check("off, then two taps: off",c.P[1,MUTE]==1)
check("no loop, nothing to undo",c.loops()=={} and c.st()[13]&255==0)
c=song(); c.tap(PLAY); grab(c); check("the channel is on for the take",c.P[1,MUTE]==0); c.run(3); c.btn(T2,0); check("a take without a movement is nothing",c.loops()=={} and c.st()[13]&255==0 and c.P[1,MUTE]==0 and event(c)==0)
c=song(); c.tap(PLAY); to(c,0); c.btn(T2,1); c.run(.5); go(c,0,pos(5)); c.run(.5); go(c,0,pos(9)); c.run(3); go(c,0,pos(2)); c.run(.5); c.btn(T2,0); check("a normal hold makes no loop",c.loops()=={} and c.P[1,ROOT]==2)
c=song(); c.tap(PLAY); c.tap(T2,.08); c.run(.5); c.btn(T2,1); c.run(.3); go(c,0,pos(5)); check("the second push is too late",c.more()[20]==0); c.btn(T2,0)
c=song(); c.tap(PLAY); c.tap(T2,.08); c.run(.05); c.tap(T3,.05); c.run(.05); c.btn(T2,1); check("another button between them",c.more()[20]==0); c.btn(T2,0)
c=song(); c.tap(PLAY); grab(c); go(c,0,pos(6)); c.run(16*c.st_); c.btn(T2,0); check("one value only: a normal change",c.loops()=={} and c.P[1,ROOT]==6 and c.st()[13]&255==1,c.loops())

# ---------- the other lanes, all in one take ----------
c=song(); c.tap(PLAY); grab(c); s=c.st_
c.run(4*s); go(c,1,pos(9)); c.tap(VUP,.03); c.run(4*s-.03); go(c,2,pos(8)); c.run(4*s); c.tap(VDN,.03); go(c,2,pos(0)); c.run(4*s-.03); go(c,1,pos(5)); go(c,3,.9); c.run(8*s); go(c,3,.1); c.run(8*s); c.btn(T2,0); L=c.loops()
check("chord type",L[(1,TYPE)]==(32,[(4,9),(16,5)]) or L[(1,TYPE)]==(32,[(0,5),(4,9),(16,5)]),L[(1,TYPE)]); check("octave",L[(1,PITCH)][1]==[(4,48),(12,36)],L[(1,PITCH)]); check("rhythm",L[(1,RHYTHM)][1]==[(8,8),(12,0)],L[(1,RHYTHM)]); check("tone",L[(1,LTONE)][0]==32,L[(1,LTONE)])
check("still one step to undo",c.st()[13]&255==1); check("the sum of all events",sum(len(v[1]) for v in L.values())==c.M[17])
a=c.M.copy(); fn=lambda c,b:(c.btn(FUNC,1),c.run(.03),c.tap(b,.05),c.run(.03),c.btn(FUNC,0),c.run(.03)); fn(c,VDN); check("undo takes all of it back",c.loops()=={} and c.P[1].tolist()==[0,4,5,0,500,5,0,1,0,0,0,700],c.P[1].tolist()); fn(c,VUP); check("redo",(c.M==a).all())

# ---------- edits on top of a loop ----------
c.btn(T2,1); c.run(.4); go(c,0,.5); go(c,0,pos(8)); c.run(.1); c.btn(T2,0); L=c.loops(); check("a normal hold and fader 1: this lane stays",(1,PITCH) not in L and len(L)==3 and c.P[1,ROOT]==8,L.keys()); c.run(4); check("and it does not move",c.P[1,ROOT]==8)
fn(c,VDN); check("undo: the loop is back",(c.M==a).all())
c.btn(T2,1); c.run(.4); c.tap(VUP,.05); c.btn(T2,0); L=c.loops(); check("octave up: the full loop",L[(1,PITCH)][1]==[(4,60),(12,48)],L[(1,PITCH)])
c.btn(T2,1); c.run(.4); [c.tap(VUP,.05) for _ in range(5)]; c.btn(T2,0); check("it stops at the highest octave",c.loops()[(1,PITCH)][1]==[(4,60),(12,48)],c.loops()[(1,PITCH)])
c.btn(FUNC,1); c.run(.03); c.tap(T2,.05); c.btn(FUNC,0); check("the next sound: loops stay",len(c.loops())==4 and c.P[1,SOUND]==6)

# ---------- a second take over the first one, and on another channel ----------
c=song(); c.tap(PLAY); s=c.st_; grab(c); c.run(8*s); go(c,0,pos(5)); c.run(8*s); go(c,0,pos(7)); c.run(16*s); c.btn(T2,0); one=c.loops()[(1,PITCH)]
grab(c); c.run(8*s); go(c,1,pos(7)); c.run(8*s); c.btn(T2,0); L=c.loops(); check("the first loop stays, the second one has its own length",L[(1,PITCH)]==one and L[(1,TYPE)]==(16,[(0,5),(8,7)]),L)
grab(c,3); c.run(4*s); go(c,3,.2); c.run(4*s); go(c,3,.8); c.run(8*s); c.btn(T4,0); L=c.loops(); check("another channel",L[(1,PITCH)]==one and (3,LTONE) in L and len(L)==3,L)
x=[]; to(c,0); [x.append(tuple(pitches(c,1))) for _ in range(32)]; check("and it still plays as before",{v for v, in x}=={36,41,43})
grab(c,0); c.run(8*s); go(c,0,pos(2)); c.run(8*s); c.btn(T1,0); L=c.loops(); check("a channel before the others",L[(1,PITCH)]==one and (0,PITCH) in L and (3,LTONE) in L,L)

# ---------- when the sound is stopped ----------
c=song(); c.tap(T2,.08); c.run(.1); c.btn(T2,1); s=c.st_; c.run(4*s); go(c,0,pos(4)); c.run(4*s); go(c,0,pos(9)); c.run(8*s); c.btn(T2,0); L=c.loops(); check("stopped: a take is possible",L[(1,PITCH)]==(16,[(0,36),(4,40),(8,45)]),L); check("and the channel is still on",c.P[1,MUTE]==0)
c.run(1); c.tap(PLAY,.01); x=pitches(c,16); check("Play starts it at its beginning",x==[36]*4+[40]*4+[45]*8,x); c.tap(PLAY); c.run(.5); c.btn(T2,1); x=pitches(c,8); check("hold when stopped: you hear the loop",x==[36]*4+[40]*4,x); c.btn(T2,0)

# ---------- songs ----------
c=song(); s=c.st_; c.tap(PLAY); grab(c); c.run(8*s); go(c,0,pos(5)); c.run(8*s); go(c,0,pos(7)); c.run(16*s); c.btn(T2,0); a=c.M.copy(); c.L.core_save(0)
c.load(*WALK); check("a new start has no loops",c.loops()=={}); c.L.core_save(1); c.tap(FUNC); c.run(.05); c.tap(T1); to(c,0); c.run(.01); check("song 1 has its loops",(c.M==a).all()); x=pitches(c,32); check("they start with the song",x==[36]*8+[41]*8+[43]*16,x)
d=Core(); d.chip[:]=c.chip; d.L.core_boot(); d.tap(FUNC); d.run(.05); d.tap(T1); check("after power off and on",(d.M==a).all() and d.more()[2]==3)
c.L.core_off(); d=Core(); d.chip[:]=c.chip; d.L.core_boot(); check("the last settings with loops",(d.M==a).all())
c.tap(FUNC); c.run(.05); c.btn(T2,1); c.run(.02); c.btn(T2,0); c.btn(T3,1); c.run(.03); c.btn(T3,0); grab(c,1,None); to(c,0); c.run(.1); check("a new song ends a take",c.more()[20]==0 and c.more()[3]==1,c.more()[:7]); c.btn(T2,0); check("and nothing breaks",c.loops()=={})

# ---------- a full song ----------
c=song(160); c.tap(PLAY); s=c.st_; r=np.random.default_rng(2)
for ch in range(4):
    grab(c,ch); 
    for i in range(int(127*s/.02)): go(c,0,.5+.48*np.sin(i*.02*7+ch)); go(c,3,.5+.48*np.sin(i*.02*5)); c.run(.02)
    before=dict(c.loops()); c.btn(ch,0); L=c.loops(); n=int(c.M[16:20].sum()); check("never more than 244",n<=244,n); check("loops of other channels stay",all(L[k]==v for k,v in before.items() if k[0]!=ch))
check("it says that the song is full",event(c)==FULL,event(c))

# ---------- wrong data from outside ----------
c=song(); good=[0]*4+[32,0,0,0]+[0]*8+[0,2,0,0]+[41,16<<9|43]; c.load(c.P.tolist(),c.G.tolist(),good); check("good loops from outside",c.loops()=={(1,PITCH):(32,[(0,41),(16,43)])},c.loops())
for name,i,v in (("a wrong length",4,30),("a length that is too long",4,132),("too many changes",16,170),("a negative count",18,-1),("a step after the end",21,(33<<9|43)-65536 if 33<<9>32767 else 33<<9|43),("a value that is too high",20,75),("not in order",20,20<<9|41)):
    w=list(good); w[i]=v; c.load(c.P.tolist(),c.G.tolist(),w); check(name+": no loops",c.loops()=={} and not c.M.any(),c.loops())
r=np.random.default_rng(9)
for k in range(3000): c.M[:]=r.integers(-32768,32768,len(c.M)) if k%3 else r.integers(0,40,len(c.M)); c.apply(); c.run(.002) if k%20==0 else None
check("3000 times noise: still correct settings",(c.P[:,ROOT]<=11).all() and (c.P[:,OCT]>=1).all() and (c.P[:,OCT]<=6).all())

# ---------- wild use ----------
r=np.random.default_rng(int(sys.argv[1]) if len(sys.argv)>1 else 7); c=song(130); takes=0; worst=0
for k in range(6000):
    u=r.random()
    if u<.10: grab(c,int(r.integers(4)),None); takes+=1
    elif u<.55: go(c,int(r.integers(4)),float(r.random()))
    elif u<.93: c.btn(int(r.integers(10)),int(r.integers(2)))
    elif u<.95: c.L.core_mark(); c.apply()
    x=c.run(float(r.random())*.12); worst=max(worst,float(np.abs(x).max()) if len(x) else 0); assert np.isfinite(x).all()
    m=c.M.copy()
    if k%50==0:
        P=c.P.copy(); d=Core(); d.load(P.tolist(),c.G.tolist(),m.tolist()); check("the list of changes is always correct",(d.M==m).all(),k)
        assert int(c.more()[22])&15 or (P[:,ROOT]<12).all() and (P[:,OCT]>0).all() and (P[:,OCT]<7).all() and (P[:,CHORD]<12).all() and (P[:,RHY]<13).all() and (P[:,TONE]>=0).all() and (P[:,TONE]<=1000).all()
print(f"wild use: {takes} takes, peak {worst:.2f}"); print("loops: passed",ok,"failed",bad); sys.exit(bad>0)
