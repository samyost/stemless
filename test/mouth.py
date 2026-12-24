"""Made-up people who make a beat with their mouth: recordings with the truth beside them, for ear.cjs. No real person is in them.
python3 mouth.py 0 120 /tmp/mouth"""
import numpy as np, subprocess, sys, os, json
from scipy.signal import lfilter, butter, fftconvolve, resample_poly
SR=44100
def bp(x,lo,hi,n=2): return lfilter(*butter(n,[max(20,lo)/(SR/2),min(.98,hi/(SR/2))],'band'),x)
def res(x,f,q): w=2*np.pi*f/SR; r_=np.exp(-w/(2*q)); return lfilter([1-r_],[1,-2*r_*np.cos(w),r_*r_],x)
def env(n,a,d): t=np.arange(n)/SR; return np.minimum(1,t/max(1e-4,a))*np.exp(-np.maximum(0,t-a)/d)
def vowel(r,n,f0,f1,f2,fall=.15): t=np.arange(n)/SR; f=f0*(1-fall*t/max(t[-1],.01)); ph=np.cumsum(f)/SR; x=np.diff(np.floor(ph),prepend=0)+r.normal(0,.004,n); x=lfilter([1],[1,-.95],x); return res(x,f1,6)+.6*res(x,f2,8)
SAY={}
def say(v,ph):
    if (v,ph) not in SAY:
        b=subprocess.run(['espeak-ng','-v',v,'-s','170','--stdout','[['+ph+']]'],capture_output=True).stdout; x=np.frombuffer(b[44:],np.int16).astype(float)/32768; x=resample_poly(x,2,1); on=np.flatnonzero(np.abs(x)>.02*np.abs(x).max()) if len(x) and np.abs(x).max()>0 else []; SAY[v,ph]=x[on[0]:on[-1]] if len(on) else np.zeros(100)
    return SAY[v,ph]
class Mouth:                                 # one person: he makes each of his three sounds always in nearly the same way
    def __init__(s,r):
        s.r=r; s.f0=r.uniform(85,150) if r.random()<.6 else r.uniform(165,260); s.voice=str(r.choice(['en+m1','en+m3','en+m7','en+f1','en+f2','en+f4','en-us+m5','en+croak'])); s.kind=[str(r.choice(k)) for k in (['pop','pop','boom','boom','say'],['k','ka','ka','psh','pf','say'],['t','ts','ts','tss','say'])]
        s.word=[str(r.choice(k)) for k in (['bu:m','b@','p@','dVm','bV'],['kA:','k@','kaI','tSa','p@S'],['ts','tS','s','tsI','ti'])]; s.a=r.uniform(0,1,(3,8)); s.db=[0,r.uniform(-7,3),r.uniform(-16,-3)]
    def hit(s,d):
        r=s.r; a=np.clip(s.a[d]+r.normal(0,.07,8),0,1); k=s.kind[d]; n=int(SR*.28)
        if k=='say': x=say(s.voice,s.word[d])[:int(SR*(.12+.12*a[0]))].copy(); x=np.pad(x,(0,max(0,n-len(x))))[:n]
        elif d==0:
            f1,f2=120+120*a[0],52+40*a[1]; t=np.arange(n)/SR; f=f2+(f1-f2)*np.exp(-t/(.012+.03*a[2])); x=np.sin(2*np.pi*np.cumsum(f)/SR)*env(n,.002,.03+.06*a[3]); x+=bp(r.normal(0,1,n),150,900+1800*a[4])*env(n,.001,.004+.012*a[5])*(.3+1.2*a[6])
            if k=='boom': v=vowel(r,n,s.f0,320+150*a[0],800+250*a[1])*env(n,.015,.05+.09*a[7]); x=np.concatenate([x[:int(.012*SR)],x[int(.012*SR):]+v[:n-int(.012*SR)]/(np.abs(v).max()+1e-9)*(.5+.6*a[2])])
        elif d==1:
            fc=1300+1900*a[0]; b=r.normal(0,1,n); x=(bp(b,fc*.6,fc*1.8)+.5*res(b,fc,3))*env(n,.002,.012+.05*a[1]); 
            if k=='ka': v=vowel(r,n,s.f0*1.1,650+250*a[2],1200+300*a[3])*env(n,.01,.04+.05*a[4]); g=int((.012+.02*a[5])*SR); v=v/(np.abs(v).max()+1e-9)*np.abs(x).max()*(.3+.7*a[6]); x[g:]+=v[:n-g]
            if k in('psh','pf'): lo=2200 if k=='psh' else 900; x=x*.5+bp(b,lo,lo*3.2)*env(n,.012,.04+.08*a[7])
        else:
            lo=4300+2600*a[0]; b=r.normal(0,1,n); x=bp(b,lo,lo*2.1)*env(n,.0015,{'t':.008,'ts':.022,'tss':.07}[k]*(.7+.8*a[1])); x+=bp(b,2000,4500)*env(n,.0008,.003)*a[2]*.5
        x=x/(np.sqrt((x[:int(.06*SR)]**2).mean())+1e-9); m=int(.004*SR); x[-m:]*=np.linspace(1,0,m); return x*10**((s.db[d]+r.normal(0,1.8))/20)
BEATS=['K.h.S.h.K.h.S.h.','K.hhS.h.KKh.S.h.','K...S...K.K.S...','K..KS...K.K.S..K','KhhhShhhKhhhShhh','K..hS.hK.hK.S.hh','K.....K.S.......','K.h.K.h.K.h.K.h.','K...S...K...S...','K.h.S.hhK.h.S.h.','K.K.S...K.K.S..h','K..K..K.S..K..K.','K.S.K.S.K.S.K.S.','K.h.S.K..K..S.h.','h.h.S.h.h.h.S.h.','K...h...K...h...','K.hKS.hK.hK.S.hK','K..h..S..K.h..S.']
SHUF=['K..h..S..h..K..h..S..h..','K....hS....hK....hS....h','K..h.hS..h.hK..h.hS..h.h']                                  # 24 places in a bar: triplets
def beat(r):                                 # the bars, as lists of (place in 24ths of a beat, drum)
    three=r.random()<.1; p=str(r.choice(SHUF if three else BEATS)); u=4 if three else 6; n=int(r.choice([1,2,2,4,4,8]))
    one=lambda p:[(i*u if not three else i*4,'KSh'.index(c)) for i,c in enumerate(p) if c!='.']
    q=[one(p)]; alt=one(str(r.choice(SHUF if three else BEATS)))
    if n>1 and r.random()<.5: q=[q[0],[e if r.random()<.75 else (e[0],int(r.integers(3))) for e in q[0] if e[0]==0 or r.random()<.92]] if r.random()<.6 else [q[0],alt]
    b=[q[k%len(q)] for k in range(n)]
    if n>=4 and r.random()<.4: b[-1]=alt
    return [(k*96+a,d) for k,l in enumerate(b) for a,d in l],n
def room(r,x):
    n=int(SR*r.uniform(.08,.5)); h=r.normal(0,1,n)*10**(-3*np.arange(n)/n); h=lfilter(*butter(1,r.uniform(2500,8000)/(SR/2)),h); h/=np.sqrt((h**2).sum()); return x+fftconvolve(x,h)[:len(x)]*10**(r.uniform(-30,-12)/20)
def phone(r,x):                              # the microphone of a phone: few low notes, some hiss
    x=lfilter(*butter(int(r.integers(1,3)),r.uniform(40,170)/(SR/2),'high'),x); f=r.uniform(1500,4000); hi=lfilter(*butter(1,f/(SR/2),'high'),x); x=x+hi*r.uniform(-.55,1.2); lv=np.sqrt((x**2).mean()); hum=lfilter([1],[1,-.97],r.normal(0,1,len(x))); hum/=hum.std(); n=r.normal(0,1,len(x))*.6+hum*.8
    x=x+n*lv*10**(-r.uniform(22,48)/20); return x/np.abs(x).max()*10**(-r.uniform(1,22)/20)
def perform(r,ev,n,bpm,jit,drift,dur,start):  # when each sound comes: a person is not exact, and he gets faster and slower
    P=60/bpm/24; walk=np.cumsum(r.normal(0,drift,n*4+8))*60/bpm; t=lambda u: start+u*P+np.interp(u/24,np.arange(len(walk)),walk); return [(t(u)+r.normal(0,jit),u,d) for u,d in ev]
def make(k,song=False):
    r=np.random.default_rng(1000+k); ev,n=beat(r); bpm=float(r.uniform(72,150)); m=Mouth(r); start=float(r.uniform(.25,1.4)); jit=float(r.uniform(.006,.02)); drift=float(r.uniform(.003,.016)); base=bpm
    if song: bpm=bpm*float(np.exp(r.normal(0,.02))); start=float(r.uniform(.05,.2))
    P=perform(r,ev,n,bpm,jit,drift,None,start); last=max(t for t,u,d in P); end=last+float(r.uniform(.15,1.2)); fin=r.random()<.25
    if fin: t=start+n*96*60/bpm/24; P.append((t+(P[-1][0]-start-P[-1][1]*60/bpm/24),n*96,0)); end=max(end,P[-1][0]+.3)
    x=np.zeros(int(SR*(end+.35)))
    for t,u,d in P: h=m.hit(d); a=int(max(0,t)*SR); x[a:a+len(h)]+=h[:max(0,len(x)-a)]
    if r.random()<.35:                       # he breathes between two sounds
        a=int(SR*float(r.uniform(0,end-.4))); w=int(SR*.3); q=min(w,len(x)-a); x[a:a+q]+=(bp(r.normal(0,1,w),600,3500)*np.hanning(w))[:q]*.12
    x=phone(r,room(r,x)); return x.astype(np.float32),dict(bpm=bpm,song=base if song else 0,at=start+float(r.normal(0,.04)) if song else None,bars=n,end=end,hits=[[u,d] for u,d in ev],times=[[t,u,d] for t,u,d in P],kinds=m.kind,words=m.word)
if __name__=='__main__':
    a,b,out=int(sys.argv[1]),int(sys.argv[2]),sys.argv[3]; os.makedirs(out,exist_ok=True)
    for k in range(a,b): x,t=make(k,k%2==1); x.tofile(f'{out}/{k}.f32'); json.dump(dict(t,rate=SR),open(f'{out}/{k}.json','w'))
