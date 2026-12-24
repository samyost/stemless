"""The sounds that the page can send with a song (web/sounds.js): each one must be as loud as the sound that it replaces, it must not be too loud at its loudest moment, and it must be another sound.
Run it with "set" to print levels that fit better."""
import json,subprocess,sys,os
import numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); 
SET='set' in sys.argv
src=open(os.path.join(HERE,'places.py')).read(); sys.argv=sys.argv[:1]; exec(src[:src.index('# 1. ')],globals())
S=json.loads(subprocess.run(['node','-e',"const fs=require('fs');const S=eval(fs.readFileSync('web/sounds.js','utf8').replace('const Sounds =','globalThis.Sounds =')+';Sounds');const v={p:Array(48).fill(0),x:[null,null,null,null],w:[null,null]};console.log(JSON.stringify([S.LIST.map(q=>[q,S.pieces(1,q,v)]),S.KITS.map(q=>[q,S.pieces(1,q,v)])]))"],cwd=os.path.join(HERE,'..'),capture_output=True,text=True,check=True).stdout)
from scipy.signal import lfilter
def loud(x):                                 # like ITU BS.1770 at 48 kHz, in dB
    y=lfilter([1.53512485958697,-2.69169618940638,1.19839281085285],[1,-1.69065929318241,.73248077421585],x); y=lfilter([1,-2,1],[1,-1.99004745483398,.99007225036621],y)
    n=int(.4*48000); e=np.array([np.mean(y[i:i+n]**2) for i in range(0,len(y)-n,n//4)]); e=e[e>1e-9]; 
    if not len(e): return -99.
    k=e[e>e.mean()/10]; return -.691+10*np.log10(k.mean())
def music(low,snd,o=None,chord=0,rhythm=4,tone=500):
    """four bars: one channel alone, without echo and reverb"""
    q=[[0,2 if low else 4,chord,rhythm,tone,snd,0,1,0,0,0,800] for _ in range(4)]; out=[]
    c=new(); play(c,song(q,[100,0,0,0,0,13,0]))
    if o: assert play(c,o)==1
    for k in range(4): c.P[k,10]=k!=1
    c.run(.35); c.tap(PLAY)
    for r in (0,5,7,3): c.P[1,0]=r; out.append(c.run(2.4)[:,0])
    return np.concatenate(out)
def spec(x):                                 # the picture of the sound: its overtones and how they move
    n=2048; w=np.hanning(n); X=np.array([abs(np.fft.rfft(x[i:i+n]*w))[2:400] for i in range(0,len(x)-n,n//2)]); return X/np.sqrt((X**2).sum())
new_={}
for q,o in S[0]:
    low=q['from']==0; ch=0 if low or q['name'] in ('Lead','Voice','Reed','Flute','Bells','Pulse') else 7; a=music(low,q['from'],None,ch); b=music(low,q['from'],o,ch); d=loud(b)-loud(a); like=float((spec(a)*spec(b)).sum())
    if SET: new_[q['name']]=round(q['n'][16]*10**(-d/20)/10)*10
    check(f"{q['name']}: as loud as the sound that it replaces",abs(d)<1.6,f'{d:.1f} dB'); check(f"{q['name']}: not too loud at its loudest moment",abs(b).max()<max(.75,1.6*abs(a).max()),abs(b).max(),abs(a).max()); check(f"{q['name']}: another sound",like<.97,round(like,3))
    print(f"{q['name']:7} {d:+5.1f} dB, loudest sample {abs(b).max():.2f} ({abs(a).max():.2f}), like the old one {like:.2f}")
def drum(o,step):                            # one drum of a kit, once in each beat
    c=new(); q=[[0,4,1,0,500,8,0,1,0,0,0,800] for _ in range(4)]; m=[0,0,16,0]*0; ev=[(s<<9)|(2<<7)|(64+(1<<step)) for s in range(0,16,4)]; lens=[0,0,0,0, 0,0,16,0, 0,0,0,0, 0,0,0,0]; q[1][3]=12
    play(c,song(q,[100,0,0,0,0,13,0],m=lens+[0,len(ev),0,0]+ev))
    if o: assert play(c,o)==1
    for k in range(4): c.P[k,10]=k!=1
    c.run(.1); c.tap(PLAY); return c.run(4.8)[:,0]
D=['kick','snare','hat','clap']; own=[[loud(drum([8,2,14,3*k+1],i)) for i in range(4)] for k in range(4)]; mean=np.mean(own,0); print('built-in kits:',np.round(own,1).tolist())
for q,o in S[1]:
    l=[loud(drum(o,i)) for i in range(4)]; d=np.array(l)-mean; print(f"{q['name']:7}",' '.join(f'{n} {v:+.1f} dB' for n,v in zip(D,d))); at=[5,None,15,19]
    for i in range(4): check(f"{q['name']}, {D[i]}: as loud as in the other kits",abs(d[i])<4,f'{d[i]:.1f} dB')
if SET: print(new_)
print(f'more sounds: passed {ok} failed {bad}'); sys.exit(bad>0)
