"""Set the level of each part in each style (core/levels.json), so that all parts of one player are equally loud. Then run core/styles.py and build again.
Loudness here: the mean of the loudest third of all 0.4 s windows, so a part with few notes does not get too loud."""
import sys, json, os; TOP=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0]=[TOP+'/test',TOP+'/core']; from h import *; import styles as S
GOAL={'Night':(-18.0,-20.5,-22.0,-22.5),'Rust':(-17.0,-19.5,-22.0,-22.0),'Club':(-17.0,-21.0,-22.5,-23.0),'Smoke':(-18.5,-20.5,-21.5,-22.5)}
def loud(x,sr=48000):
    y=x
    for b,a in (([1.53512485958697,-2.69169618940638,1.19839281085285],[1,-1.69065929318241,0.73248077421585]),([1,-2,1],[1,-1.99004745483398,0.99007225036621])): y=lfilter(b,a,y,axis=0)
    e=np.concatenate([[0],np.cumsum((y**2).sum(1))]); w=int(.4*sr); h=int(.05*sr); m=np.array([e[i+w]-e[i] for i in range(0,len(y)-w,h)])/w; m=np.sort(m)[::-1]; return -0.691+10*np.log10(m[:max(1,len(m)//3)].mean()+1e-12)
def code(style,parts): return style<<16|sum(p<<4*i for i,p in enumerate(parts))
def play(style,parts,f,bars=4,vol=13,stop=0.):
    c=Core(); c.easy(1,code(style,parts),f); c.G[MASTER]=vol; c.tap(PLAY,.01); return c,c.run(bars*240/S.STYLES[style]['bpm']+stop)
if __name__=='__main__':
    f=TOP+'/core/levels.json'; L=json.load(open(f)) if os.path.exists(f) else {}; worst=0
    for i,st in enumerate(S.STYLES):
        for c,k in enumerate(('drums',)+S.PLAYERS):
            for p in range(S.NI):
                name=f"{st['name']}/{k}/{st[k][p][0]}"; q=[0]*4; q[c]=p; e=[0.]*4; e[c]=.7; core,x=play(i,q,e); v=L.get(name,84 if c==0 else 70); d=GOAL[st['name']][c]-loud(x); worst=max(worst,abs(d)); L[name]=int(np.clip(round(v*10**(d/40)),8,100))
                if '-v' in sys.argv: print(f"{name:24s} {loud(x):6.1f} peak {abs(x).max():.2f} vol {v} -> {L[name]} centroid {cent(x):5.0f} Hz")
    json.dump(L,open(f,'w'),indent=0); print('largest difference before this run: %.1f dB'%worst)
