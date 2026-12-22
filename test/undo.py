import sys; sys.path.insert(0,'test'); from h import *
ok=0; bad=[]
def check(n,c,i=""):
    global ok
    if c: ok+=1
    else: bad.append((n,i))
E=[i for i in range(12) if i not in(MUTE,VOL)]; GE=[0,1,2,3,4,6]
state=lambda c:(c.P[:,E].tolist(),c.G[GE].tolist()); back=lambda c:int(c.st()[13])&255; fwd=lambda c:int(c.st()[13])>>8
def func(c,b): c.btn(FUNC,1); c.run(.03); c.tap(b,.05); c.btn(FUNC,0); c.run(.03)
undo=lambda c:func(c,VDN); redo=lambda c:func(c,VUP)
c=Core(); c.tap(PLAY); a=state(c); m=int(c.G[MASTER]); undo(c); check("nothing to undo: no change",state(c)==a and c.G[MASTER]==m)
c.btn(T2,1); c.run(.1); c.fad(1,.02,20); c.btn(T2,0); c.run(.2); b=state(c); check("one slide is one change",back(c)==1,back(c)); undo(c); check("undo gives the old chord",state(c)==a); redo(c); check("redo gives the new chord",state(c)==b)
c.btn(T2,1); c.run(.1); c.fad(1,.5,10); c.run(1.2); x=state(c); c.fad(1,.95,10); c.btn(T2,0); n=back(c); undo(c); check("a rest makes two changes",n==3 and state(c)==x,(n,)); undo(c); check("then the next one",state(c)==b); undo(c); check("back to the start",state(c)==a and back(c)==0 and fwd(c)==3)
c.btn(FUNC,1); c.run(.05); c.fad(0,.9,10); c.btn(FUNC,0); check("a new change clears redo",fwd(c)==0 and back(c)==1); undo(c); check("tempo comes back",c.G[BPM]==100)
# levels, on and off and volume are not touched
c.fad(0,.3,6); c.tap(T3); c.tap(VUP); v=(c.P[:,VOL].tolist(),c.P[:,MUTE].tolist(),int(c.G[MASTER])); check("playing is not an edit",back(c)==0 and fwd(c)==1,(back(c),fwd(c))); redo(c); undo(c); check("undo leaves levels, on and off, volume",(c.P[:,VOL].tolist(),c.P[:,MUTE].tolist(),int(c.G[MASTER]))==v)
# a random loop comes back with the same notes
def bar_notes(c,ch):
    c.tap(PLAY,0.0); out=[]; last=-1
    for _ in range(int(16*.15*1500)):
        c.run(32/48000); s=int(c.st()[1])
        if s!=last: last=s; c.run(.09); out.append(int(c.H[ch,s][0]))
        if len(out)==16: break
    c.tap(PLAY); c.run(.1); return out
c=Core(); c.P[2,MODE]=2; c.P[2,RTYPE]=1; c.apply(); n1=bar_notes(c,2); a=state(c); c.tap(RUP,.05); c.run(.1); c.tap(RUP,.05); c.run(.1); check("shuffle is one change",back(c)==1 and state(c)!=a); undo(c); n2=bar_notes(c,2); check("the same loop after undo",state(c)==a and n1==n2,(n1,n2))
# more than 32 changes
c=Core(); 
for _ in range(40): c.btn(FUNC,1); c.run(.01); c.tap(T1,.01); c.btn(FUNC,0); c.run(.01)
s0=int(c.P[0,SOUND]); check("keeps 32",back(c)==32,back(c)); [undo(c) for _ in range(40)]; check("goes back 32 and stops",c.P[0,SOUND]==(s0-32)%len(SND) and back(c)==0 and fwd(c)==32)
# a new start
c=Core(); a=(c.P.copy(),c.G.copy()); c.L.core_mark(); c.P[:]=[[0,4,0,4,500,2,0,1,0,0,1,750]]*4; c.G[:]=[140,0,0,0,0,13,1]; c.apply(); undo(c); check("undo takes back a new start, with levels",(c.P==a[0]).all() and (c.G==a[1]).all())
# random use: undo all, then redo all
r=np.random.default_rng(3)
for trial in range(25):
    c=Core(); c.tap(PLAY); a=state(c); nan=False
    while back(c)<30:
        k=r.integers(6)
        if k<3:
            h=int(r.integers(4)) if k<2 else FUNC; c.btn(h,1); c.run(.02)
            for _ in range(int(r.integers(1,4))):
                if r.random()<.5: c.fad(int(r.integers(4)),float(r.random()),5)
                else: c.tap(int(r.choice([FUNC,VDN,VUP,RDN,RUP] if h!=FUNC else [T1,T2,T3,T4,PLAY,RDN,RUP])),.02)
            c.btn(h,0)
        elif k==3: d=int(r.choice([RDN,RUP])); c.tap(d,.03); c.run(.05); c.tap(d,.03)
        elif k==4: c.fad(int(r.integers(4)),float(r.random()),4)
        else: c.tap(int(r.integers(4)),.05)
        nan|=bool(np.isnan(c.run(.02)).any())
    z=state(c); n=back(c); [undo(c) for _ in range(n)]; good=state(c)==a or n==32; [redo(c) for _ in range(n)]; check(f"random song {trial}: all the way back and forward",good and state(c)==z and not nan,(n,))
print("undo: passed",ok,"failed",len(bad)); [print("FAIL",b) for b in bad]
