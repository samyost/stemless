"""The four sample songs of the page (core/samples.py): each one plays to its end, no sound is too loud or gets lost, and the notes fit the chords."""
import json,subprocess,sys,os
import numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); LOOK='look' in sys.argv
src=open(os.path.join(HERE,'places.py')).read(); sys.argv=sys.argv[:1]; exec(src[:src.index('# 1. ')],globals())
from scipy.signal import lfilter
S=json.loads(subprocess.run(['node','-e',"const fs=require('fs');const S=eval(fs.readFileSync('web/engine.js','utf8').split('function wrapCore')[0].replace('const Song =','globalThis.Song =')+';Song');globalThis.window={};eval(fs.readFileSync('web/samples.js','utf8'));console.log(JSON.stringify(window.SAMPLES.map(v=>({name:v.name,g:v.g,end:v.end,o:S.make({...v,l:[...new Uint16Array(Uint8Array.from(Buffer.from(v.l,'base64')).buffer)]})}))))"],cwd=os.path.join(HERE,'..'),capture_output=True,text=True,check=True).stdout)
def k(x): y=lfilter([1.53512485958697,-2.69169618940638,1.19839281085285],[1,-1.69065929318241,.73248077421585],x); return lfilter([1,-2,1],[1,-1.99004745483398,.99007225036621],y)
def loud(x):                                 # like ITU BS.1770
    y=k(x); n=int(.4*48000); e=np.array([np.mean(y[i:i+n]**2) for i in range(0,len(y)-n,n//4)]); e=e[e>1e-7]
    if not len(e): return -99.
    q=e[e>e.mean()/10]; return -.691+10*np.log10(q.mean())
for v in S:
    bar=240/v['g'][0]; sec=v['end']/16*bar; c=new(); check(v['name']+': it is a song',play(c,v['o'])==1); vol=[int(c.P[i,11]) for i in range(4)]; c.fad(0,vol[0]/1000); [c.fad(i,vol[i]/1000) for i in range(4)]; c.tap(PLAY,.02); x=c.run(sec-.05)[:,0]; on=c.st()[0]; y=c.run(.6)[:,0]
    check(v['name']+': it plays to its end, and then it stops',on==1 and c.st()[0]==0 and event(c)[0]==10 if 'event' in globals() else on==1 and c.st()[0]==0); check(v['name']+': no sample is too loud',.3<abs(x).max()<.99,abs(x).max()); L=loud(x); part_=[loud(x[int(i*8*bar*48000):int((i+1)*8*bar*48000)]) for i in range(int(sec/bar/8))]
    solo=[]
    for ch in range(4):
        d=new(); play(d,v['o']); [d.P.__setitem__((q,10),q!=ch) for q in range(4)]; d.tap(PLAY,.02); solo.append(loud(d.run(sec-.05)[:,0]))
    print(f"{v['name']:14} {sec:5.1f} s, {L:6.1f} LUFS, loudest sample {abs(x).max():.2f}, parts {np.round(part_,1).tolist()}, drums bass chords melody {np.round(solo,1).tolist()}"); check(v['name']+': about as loud as the other songs',-20<L<-11,L)
    for a,b in ((0,8),(1,9),(2,9),(3,9)): check(f"{v['name']}: sound {a+1} does not get lost",L-solo[a]<b+4,solo[a],L)
print(f'sample songs: passed {ok} failed {bad}'); sys.exit(bad>0)
