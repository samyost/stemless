"""Music for the network that hears where a syllable starts (../../web/ear.js): made-up melodies, sung by the training voices, through the microphone of a phone.
python3 mic.py 0 1200 out train    (or test: other voices)"""
import numpy as np, sys, os, json, pickle
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); sys.path.insert(0,os.path.join(HERE,'..','..','test')); import voice, sung, mouth
from scipy.signal import resample_poly
VO=os.environ.get('VOICES',HERE).split(':')
def load(kind):
    lib={}
    for f in (f'{kind}16.pkl',f'{kind}2.pkl'):
        for d in VO:
            if os.path.exists(f'{d}/{f}'): lib.update(pickle.load(open(f'{d}/{f}','rb')))
    return lib
def make(k,lib):
    r=np.random.default_rng(900000+k); names=sorted(lib); real=[n for n in names if n.startswith('real')]; v=real[int(r.integers(len(real)))] if real and r.random()<.22 else names[int(r.integers(len(names)))]; syl=lib[v]; low=('+m' in v or v in('flite:rms','flite:awb','flite:kal16','en+Andy','en-us'))
    notes,n,root,sc=sung.tune(r); bpm=float(r.uniform(66,150)); key=(40 if low else 50)+int(r.integers(12)); P=60/bpm/4; start=float(r.uniform(.15,1.)); t={}; clock=start; last=0
    walk=np.cumsum(r.normal(0,.01,n*4+8))*60/bpm; T=lambda s:start+s*P+float(np.interp(s/4,np.arange(len(walk)),walk)); jit=float(r.uniform(.0,.03)); same=r.random()<.25
    if same: p0=notes[0][2]; notes=[(s,d,p0 if r.random()<.6 else p) for s,d,p in notes]
    times={s:T(s)+r.normal(0,jit) for s,d,p in notes}; end=T(n*16)+.5; N=int(voice.SR*end); few=[syl[i] for i in r.choice(len(syl),min(len(syl),int(r.choice([1,1,2,3,8]))))]; few=[{**q,'sp':q['sp'].astype(np.float32),'ap':q['ap'].astype(np.float32)} for q in few]; got=[]
    # the exact time of each vowel: sing() moves it a little, so ask it for one note after the other
    x=voice.sing(r,few,[(s,d,key+p+r.normal(0,.12)) for s,d,p in notes],lambda s:times.get(s,T(s)),N); x=resample_poly(x.astype(float),2,1); x=mouth.phone(r,mouth.room(r,x)); return x.astype(np.float32),dict(rate=44100,times=[times[s] for s,d,p in notes],ends=[times.get(s+d,T(s+d)) for s,d,p in notes],notes=[key+p for s,d,p in notes],voice=v)
if __name__=='__main__':
    a,b,out,kind=int(sys.argv[1]),int(sys.argv[2]),sys.argv[3],sys.argv[4]; os.makedirs(out,exist_ok=True); lib=load(kind); print(len(lib),'voices',flush=True)
    for k in range(a,b): x,t=make(k,lib); (x*32767/max(1,np.abs(x).max())).astype(np.int16).tofile(f'{out}/{k}.i16'); json.dump(t,open(f'{out}/{k}.json','w'))
