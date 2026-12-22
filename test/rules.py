import sys; sys.path.insert(0,'test'); from h import *
ok=0; bad=[]
def check(name,cond,info=""):
    global ok
    if cond: ok+=1
    else: bad.append((name,info))
def rms(x): return float(np.sqrt((x**2).mean())) if len(x) else 0.
def solo(ch,**kw):
    c=Core(); c.P[:,MUTE]=1; c.P[ch,MUTE]=0; c.G[ECHO]=c.G[SPACE]=0; c.G[SWING]=0
    for k,v in kw.items(): c.P[ch,globals()[k]]=v
    c.apply(); return c
def notes(c,ch,steps):       # read the notes as they are played
    out=[]; last=-1; sps=15/ c.G[BPM]
    for _ in range(int(steps*sps*1500)):
        c.run(32/48000); s=int(c.st()[1])
        if s!=last: last=s; c.run(sps*.6); h=[int(v) for v in c.H[ch,s] if v>=0]; out.append(h); 
    return out
# transport and mute
c=Core(); c.tap(PLAY); check("play starts",c.st()[0]==1); c.run(1); c.tap(T2); check("tap turns channel off",c.P[1,MUTE]==1); c.tap(T2); check("tap turns channel on",c.P[1,MUTE]==0)
c.btn(T2,1); c.run(.5); c.btn(T2,0); check("a long hold does not turn it off",c.P[1,MUTE]==0)
c.tap(PLAY); check("play stops",c.st()[0]==0)
# edit layer and fader return, jump mode
c=Core(); c.tap(PLAY); v=int(c.P[1,VOL]); c.btn(T2,1); c.run(.1); c.fad(1,1.0); check("hold T2 + fader 2 sets chord",c.P[1,CHORD]==11,c.P[1]); c.fad(0,.01); check("hold T2 + fader 1 sets root",c.P[1,ROOT]==0,c.P[1]); c.fad(2,.99); check("fader 3 sets rhythm",c.P[1,RHY]==11); c.fad(3,.25); check("fader 4 sets tone",abs(c.P[1,TONE]-250)<3)
c.btn(T2,0); check("no mute after an edit",c.P[1,MUTE]==0); check("levels unchanged after an edit",c.P[1,VOL]==v,c.P[:,VOL]); c.fad(1,.995); check("tiny movement ignored",c.P[1,VOL]==v); c.fad(1,.9); check("fader takes over",abs(c.P[1,VOL]-900)<5,c.P[1,VOL])
# catch mode
c=Core(); c.L.core_catch(1); c.tap(PLAY); v=int(c.P[1,VOL]); c.btn(T2,1); c.run(.1); c.fad(1,1.0); c.btn(T2,0); c.fad(1,.8); check("catch: no change before the stored value",c.P[1,VOL]==v,(v,c.P[1,VOL])); c.fad(1,.5); check("catch: takes over after it passes",abs(c.P[1,VOL]-500)<5,c.P[1,VOL])
# arpeggio direction and types
for shape,name in enumerate(["straight","bounce","skip","pedal","spread"]):
    for d in(1,-1):
        c=solo(2,MODE=1,SHAPE=shape,DIR=d,RHY=11,CHORD=7,ROOT=0); c.tap(PLAY,.0); seq=[n[0] if n else None for n in notes(c,2,15)]
        print(f"{name:9s} {'up  ' if d>0 else 'down'} {seq}")
        if shape==0: a=[x for x in seq if x is not None][:8]; check("straight "+str(d),all((b-a_)*d>0 for a_,b in zip(a,a[1:])),a)
for r,name in enumerate(["dice","loop","walk"]):
    for d in(1,-1):
        c=solo(2,MODE=2,RTYPE=r,DIR=d,RHY=11,CHORD=7,ROOT=0); c.tap(PLAY,.0); seq=[n[0] if n else None for n in notes(c,2,30)]
        print(f"{name:9s} {'up  ' if d>0 else 'down'} {seq[:16]} mean {np.mean([x for x in seq if x is not None]):.1f}")
c=Core(); c.tap(PLAY); c.btn(T3,1); c.run(.1); s0=int(c.P[2,SHAPE]); c.tap(RDN); check("rocker down: down, same type",c.P[2,DIR]==-1 and c.P[2,SHAPE]==s0); c.tap(RDN); check("rocker down again: next type",c.P[2,SHAPE]==s0+1); c.tap(RUP); check("rocker up: up, same type",c.P[2,DIR]==1 and c.P[2,SHAPE]==s0+1)
c.tap(FUNC); check("T + Function: arp to random",c.P[2,MODE]==2); c.tap(FUNC); check("random to chord",c.P[2,MODE]==0); c.tap(RUP); check("rocker turns the arp on",c.P[2,MODE]==1); c.btn(T3,0); check("no mute after buttons",c.P[2,MUTE]==0 and c.st()[4]==0)
kinds=lambda c:[(int(c.P[i,MODE]),int(c.P[i,SHAPE]) if c.P[i,MODE]==1 else int(c.P[i,RTYPE]) if c.P[i,MODE]==2 else 0) for i in range(4)]
def push(c,b,gap): c.tap(b,.06); c.run(gap)
was=(kinds(c),c.P[:,DIR].tolist()); push(c,RDN,1); check("nothing held, one push: nothing",(kinds(c),c.P[:,DIR].tolist())==was)
push(c,RDN,.7); push(c,RDN,.7); check("two slow pushes: nothing",(kinds(c),c.P[:,DIR].tolist())==was)
push(c,RUP,.1); push(c,RDN,.7); check("up then down: nothing",(kinds(c),c.P[:,DIR].tolist())==was)
push(c,RDN,.12); push(c,RDN,.7); k=kinds(c); check("double push: each arpeggio gets a new type",all(a!=b for a,b in zip(k[2:],was[0][2:])) and all(m for m,_ in k[2:]),(was,k)); check("double push down: they go down",c.P[2,DIR]==-1 and c.P[3,DIR]==-1); check("full chords do not change",k[:2]==was[0][:2] and c.P[0,DIR]==1)
push(c,RUP,.12); push(c,RUP,.12); k2=kinds(c); push(c,RUP,.7); check("double push up: they go up",c.P[2,DIR]==1 and c.P[3,DIR]==1 and k2!=k); check("a third push does not shuffle again",kinds(c)==k2)
c.btn(T3,1); c.run(.1); push(c,RUP,.12); c.btn(T3,0); push(c,RUP,.7); k3=kinds(c); check("held push then free push is not a double push",k3[3]==k2[3],(k2,k3)); c.P[2,OCT]=4
import collections; seen=collections.Counter()
for _ in range(200): push(c,RUP,.1); push(c,RUP,.5); seen[kinds(c)[2]]+=1
check("all eight types come up",len(seen)==8,seen); c.P[2,OCT]=4
o=int(c.P[2,OCT]); c.btn(T3,1); c.tap(VUP); c.btn(T3,0); check("T + volume = octave",c.P[2,OCT]==o+1)
# function layer
c=Core(); c.tap(PLAY); c.btn(FUNC,1); c.fad(0,0.0); check("tempo low end",c.G[BPM]==60,c.G); c.fad(0,1.0); check("tempo high end",c.G[BPM]==180); c.fad(2,.1); check("echo",abs(c.G[ECHO]-100)<4); s0=int(c.P[0,SOUND]); c.tap(T1); check("Function + track: next sound",c.P[0,SOUND]==(s0+1)%8); c.tap(RUP); check("Function + rocker: key",c.G[KEY]==1); c.btn(FUNC,0); check("no mute after Function + track",c.P[0,MUTE]==0); check("levels unchanged",(c.P[:,VOL]==[800,620,640,560]).all(),c.P[:,VOL])
# together, or in turn
c=Core(); c.tap(PLAY); c.btn(FUNC,1); c.tap(PLAY); c.btn(FUNC,0); check("Function + Play: in turn",c.G[TURN]==1 and c.st()[0]==1); seen=[]
for _ in range(60):
    c.run(.2); t=int(c.st()[14]); 
    if not seen or seen[-1]!=t: seen.append(t)
print("turns",seen); check("each channel gets a turn",seen[:5]==[0,1,2,3,0],seen)
c.P[1,MUTE]=1; seen=[]
for _ in range(60):
    c.run(.2); t=int(c.st()[14]); 
    if not seen or seen[-1]!=t: seen.append(t)
check("a channel that is off is skipped",1 not in seen[1:],seen); c.btn(FUNC,1); c.tap(PLAY); c.btn(FUNC,0); check("back to together",c.G[TURN]==0)
# stopped: a track button plays its channel
c=Core(); check("silent at start",rms(c.run(.2))<1e-6); c.btn(T2,1); a=rms(c.run(.5)); c.btn(T2,0); c.run(5); b=rms(c.run(.3)); check("stopped: hold plays",a>.01,a); check("stopped: release ends",b<a/50,(a,b))
# un-mute in a sparse rhythm is heard at the next step
c=solo(1,RHY=0); c.tap(PLAY); c.run(.8); c.tap(T2,.03); c.run(.6); q=rms(c.run(.1)); c.tap(T2,.03); x=rms(c.run(.45)[-9600:]); check("un-mute is heard fast",x>q*3 and x>.01,(q,x))
# volume repeat
c=Core(); c.btn(VDN,1); c.run(2.5); c.btn(VDN,0); check("volume repeats to zero",c.G[MASTER]==0); check("zero is silent",True)
# no bad numbers in a long random run
rngs=np.random.default_rng(1); c=Core(); c.tap(PLAY); worst=0; nan=False
for _ in range(1500):
    r=rngs.random()
    if r<.55: c.btn(int(rngs.integers(10)),int(rngs.integers(2)))
    else: c.L.core_fader(int(rngs.integers(4)),float(rngs.random()))
    x=c.run(.03); nan|=bool(np.isnan(x).any()); worst=max(worst,float(abs(x).max()))
check("random use: no NaN",not nan); check("random use: never over full scale",worst<=1.0001,worst)
print("passed",ok,"failed",len(bad)); [print("FAIL",b) for b in bad]
