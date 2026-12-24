"""Long notes in a song from a recording: they sound until the next note, a rest ends them, and the display knows how long they are."""
import sys; sys.path.insert(0,'test'); from h import *
ok=bad=0
def check(name,good,*info):
    global ok,bad
    if good: ok+=1
    else: bad+=1; print("FAILED",name,*info)
FREE,REST=13,127; ORGAN,BRASS,STRINGS,CHIP=4,6,5,7
def song(notes,sound=ORGAN,length=32,bpm=120,types=(),chord=0,mode=0):   # one sound with these notes: [(step, note), ...]
    q=[0,1,0,0,500,0,0,1,0,0,1,700]; p=[list(q) for _ in range(4)]; p[3]=[0,4,chord,FREE,480,sound,mode,1,0,0,0,700]; m=[0]*20; e=[s<<9|v for s,v in notes]+[s<<9|1<<7|v for s,v in types]; m[12]=length; m[13]=length if types else 0; m[19]=len(e); c=Core(walk=False); c.load(p,[bpm,0,0,0,0,13,0],m+sorted(e)); c.st_=15/bpm; return c
def level(c,steps):                           # dB in each tenth of a step
    n=int(round(steps*10)); x=c.run(steps*c.st_); k=len(x)//n; return np.array([10*np.log10((x[i*k:i*k+k]**2).mean()+1e-10) for i in range(n)])
def shown(c,n):                               # the first number of each step on the display, right after the step has started
    o=[]
    for _ in range(n): c.run(c.st_*.5); s=c.st()[1]; o.append([int(v) for v in c.H[3,s]]); c.run(c.st_*.5)
    return o

# ---------- the sound ----------
c=song([(0,36),(8,38),(16,38),(24,REST)]); c.tap(PLAY,.0); L=level(c,32); top=L.max()
check("a long note does not stop before the next one",L[5:77].min()>top-9,L[5:77].min()-top); check("there is only a short gap before a new note",(L[70:84]<top-14).sum()<=4,L[70:84].round()-top.round()); check("the same note again: a new start",(L[150:164]<top-5).any(),L[150:164].round()); check("a rest ends the note",L[245:].max()<top-30,L[245:].max()-top)
c=song([(0,36),(2,38),(4,REST)],length=16,sound=CHIP); c.tap(PLAY,.0); L=level(c,16); check("short notes stay short",(L[17:20]<L.max()-10).any(),L[14:22].round()); check("and the rest is silent",L[50:].max()<L.max()-30)
c=song([(0,36)],length=128,sound=BRASS); c.tap(PLAY,.0); L=level(c,60); check("a note of nearly four bars",L[10:595].min()>L.max()-14,L[10:595].min()-L.max())
c=song([(0,36),(8,40)],mode=2); c.tap(PLAY,.0); L=level(c,16); check("an arpeggio keeps its short notes",(L[42:78]<L.max()-20).all(),L[42:78].max()-L.max())

# ---------- the display ----------
c=song([(0,36),(3,40),(8,REST),(12,36)],length=16); c.tap(PLAY,.0); s=shown(c,20); check("each step of a note knows its height",[v[0] for v in s]==[0,-2,-2,4]+[-6]*4+[-1]*4+[0]+[-2]*3+[0,-2,-2,4],[v[0] for v in s])
c=song([(0,36)],length=16,sound=STRINGS,types=[(0,5)],chord=5); c.tap(PLAY,.0); s=shown(c,4); check("a chord has all its notes",s[0]==[0,3,7,12] and s[1]==[-2,-5,-9,-14],s[:2])
c=song([(0,36),(8,REST)],length=16); c.P[3,RHY]=5; c.apply(); c.tap(PLAY,.0); s=shown(c,16); check("a normal rhythm has no such notes",all(v[0]>=-1 for v in s),[v[0] for v in s])
c=song([(0,36),(8,REST)],length=16,mode=2); c.tap(PLAY,.0); s=shown(c,8); check("an arpeggio has none, too",all(v[0]>=-1 for v in s),[v[0] for v in s])
c=song([(0,36)],length=16); c.P[3,MUTE]=1; c.tap(PLAY,.0); s=shown(c,6); check("a sound that is off shows nothing",all(v[0]==-1 for v in s),[v[0] for v in s])
print("held notes: passed",ok,"failed",bad); sys.exit(bad>0)
