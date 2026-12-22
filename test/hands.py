"""A person records loops with timing errors: 25 ms late, 35 ms more or less, moves that take 90 to 270 ms, a release that is up to 0.2 s wrong.
Arguments: a number for the random generator, and the delay of the sound in seconds."""
import sys; sys.path.insert(0,'test'); from h import *
def song(bpm=120):
    c=Core(); p=[list(q) for q in WALK[0]]; p[1]=[0,4,5,0,500,5,0,1,0,0,0,700]; c.load(p,[bpm,0,300,300,0,13,0]); return c
def pos(r): return (r+.5)/12
rng=np.random.default_rng(int(sys.argv[1]) if len(sys.argv)>1 else 1); late=float(sys.argv[2]) if len(sys.argv)>2 else 0.
bad=0; T=0; notes=0; wrongLen=0; shown=0
for trial in range(120):
    bpm=int(rng.integers(75,150)); st=15/bpm; c=song(bpm); c.L.core_late(late); bars=int(rng.choice([1,2,3,4])); grid=int(rng.choice([4,8,16])) if bars>1 else int(rng.choice([2,4,8]))
    want=[]; r=0
    for s in range(0,bars*16,grid): r=int(rng.choice([x for x in range(12) if abs(x-r)>=2])); want.append((s,r))
    c.btn(PLAY,1); t=0.; blk=0
    def until(x):                              # count the blocks, so that small errors do not add up
        global t,blk
        k=int(round(x*1500))-blk
        if k>0:
            blk+=k
            while k>0: m=min(k,32); c.L.core_block(m*32); k-=m
        t=max(t,x)
    until(.02); c.btn(PLAY,0)
    b0=16*st*int(rng.integers(1,4))+late           # when the person hears the first beat of a bar
    press=b0+rng.normal(-.03,.05); until(press-.22); c.btn(T2,1); until(press-.12); c.btn(T2,0); until(press); c.btn(T2,1)
    c.F[0]=.9; f=.9                                # the fader is where the level was
    for s,r in want:
        travel=min(rng.uniform(.09,.27),.45*grid*st); mid=b0+s*st+rng.normal(.02,.035)          # the middle of the move is near the beat
        a,b=mid-travel/2,mid+travel/2; until(max(a,t+.004)); to=(r+.5)/12+rng.normal(0,.008); a=t; n=max(2,int((b-a)*400)); f0=f
        for i in range(1,n+1): u=i/n; f=f0+(to-f0)*(10*u**3-15*u**4+6*u**5); c.L.core_fader(0,f); until(a+(b-a)*i/n)
    until(b0+bars*16*st+rng.normal(0,.09)); c.btn(T2,0)
    L=c.loops().get((1,0)); T+=1; notes+=len(want)
    if not L: 
        ok=len(set(r for _,r in want))==1
    else:
        if L[0]!=bars*16: wrongLen+=1
        at=[None]*L[0]; ev=L[1]; v=ev[-1][1]; d=dict((int(a),int(b)) for a,b in ev)
        for s in range(L[0]): v=d.get(s,v); at[s]=v%12
        w=[None]*(bars*16); v=0; dd=dict(want)
        for s in range(bars*16): v=dd.get(s,v); w[s]=v
        ok=at==w
        if not ok and shown<4: shown+=1; print(bpm,"BPM",bars,"bars, every",grid,"\n  want",w,"\n  got ",at)
    bad+=not ok
print(f"{T} performances, {notes} chords: exact {T-bad}, wrong length {wrongLen}"); sys.exit(T-bad<.9*T or wrongLen>0)
