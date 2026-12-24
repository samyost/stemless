"""Made-up people who sing or hum a short melody: recordings with the truth beside them, for tune.cjs. The voices are syllables of espeak-ng with other notes (../listen/train/voice.py).
python3 sung.py 0 120 /tmp/sung"""
import numpy as np, sys, os, json, pickle
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); sys.path.insert(0,os.path.join(HERE,'..','listen','train')); import voice, mouth
from scipy.signal import resample_poly
SR=voice.SR; WORDS='da la na doo ba dee dum mm hm oh ah ya no wo loo'.split(); VOICES=voice.TEST+['en-gb+m1','en-us+f3']
def syllables():
    f='/tmp/sung_syl.pkl'
    if os.path.exists(f): return pickle.load(open(f,'rb'))
    lib={}
    for v in VOICES: lib[v]=[q for q in (voice.syllable(voice.speak(v,w)) for w in WORDS) if q]; print(v,len(lib[v]),flush=True)
    pickle.dump(lib,open(f,'wb')); return lib
MAJ=[0,2,4,5,7,9,11]; MIN=[0,2,3,5,7,8,10]; PEN=[0,3,5,7,10]
RH=[[4,4,4,4],[8,8],[4,2,2,4,4],[2,2,2,2,4,4],[6,2,4,4],[3,3,2,4,4],[4,4,8],[2,2,4,2,2,4],[12,4],[2]*8,[6,6,4],[3,3,2,3,3,2],[16],[1,1,2,4,4,4]]
def tune(r):                                 # notes: (step, steps, note); some are rests
    root=int(r.integers(12)); sc=[MAJ,MIN,MIN,PEN][int(r.integers(4))]; n=int(r.choice([1,2,2,4,4])); deg=int(r.integers(0,5)); bars=[]
    for k in range(n):
        if k and k%2==0 and r.random()<.6: bars.append(bars[k-2]); continue
        b=[]; s=0
        for d in RH[int(r.integers(len(RH)))]:
            if b and r.random()<.12: s+=d; continue
            j=int(r.choice([-2,-1,-1,0,0,1,1,2,3,-3])); deg=min(9,max(-2,deg+j)); b.append((s,max(1,d if r.random()<.7 else d-1),12*(deg//len(sc))+sc[deg%len(sc)])); s+=d
        bars.append(b)
    return [(16*k+s,d,p) for k,b in enumerate(bars) for s,d,p in b],n,root,sc
def chords(r,n,root,sc):                     # what the song plays under it: for each step, how well each note fits
    seven=MIN if sc is not MAJ else MAJ; out=[]
    for k in range(n):
        d=int(r.choice([0,3,4,5])); c=[(root+seven[(d+q)%7])%12 for q in (0,2,4)]; f=[.05]*12
        for q in seven: f[(root+q)%12]=.6
        for q in c: f[q]=1.
        out+=[f]*16
    return out
def make(k,song=False,lib=None):
    r=np.random.default_rng(5000+k); notes,n,root,sc=tune(r); v=VOICES[int(r.integers(len(VOICES)))]; male='+m' in v or v=='en+Andy'; bpm=float(r.uniform(72,140)); base=bpm; low=(43 if male else 52)+int(r.integers(6)); key=low+(root-low)%12
    if song: bpm*=float(np.exp(r.normal(0,.02)))
    P=60/bpm/4; start=float(r.uniform(.3,1.2)) if not song else float(r.uniform(.05,.2)); walk=np.cumsum(r.normal(0,r.uniform(.003,.014),n*4+8))*60/bpm; T=lambda s:start+s*P+float(np.interp(s/4,np.arange(len(walk)),walk)); jit=float(r.uniform(.006,.028))
    shift=0 if not song or r.random()<.6 else int(r.choice([-5,-4,-3,-2,-1,1,2,3,4,5])); off=float(r.uniform(-.45,.45)); drift=float(r.normal(0,.25)); sing=[]
    for s,d,p in notes: sing.append((max(.06,T(s)+r.normal(0,jit)),s,d,p))
    end=T(n*16)+float(r.uniform(-.1,.8)); N=int(SR*(end+.4)); syl=lib[v]; few=[syl[i] for i in r.choice(len(syl),int(r.integers(1,4)))]
    at={s:t for t,s,d,p in sing}; TT=lambda s: at.get(s,T(s)); x=voice.sing(r,few,[(s,d,key+p+shift+off+drift*s/(16*n)+r.normal(0,.12)) for t,s,d,p in sing],TT,N); x=resample_poly(x.astype(float),2,1); x=mouth.phone(r,mouth.room(r,x)); 
    return x.astype(np.float32),dict(rate=44100,bpm=bpm,song=base if song else 0,at=start+float(r.normal(0,.04)) if song else None,bars=n,end=end,shift=shift,off=off,notes=[[s,d,key+p] for t,s,d,p in sing],times=[t for t,s,d,p in sing],fits=chords(r,n,root+key-key%12*0 if False else (key)%12,sc) if song else None,voice=v)
if __name__=='__main__':
    a,b,out=int(sys.argv[1]),int(sys.argv[2]),sys.argv[3]; os.makedirs(out,exist_ok=True); lib=syllables()
    for k in range(a,b): x,t=make(k,k%2==1,lib); x.tofile(f'{out}/{k}.f32'); json.dump(t,open(f'{out}/{k}.json','w'))
