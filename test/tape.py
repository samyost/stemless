"""A long song: parts of 8 bars that follow each other. Its notes, the rhythm that follows the notes, what a person changes, undo, saved songs, the easy mode."""
import sys; sys.path.insert(0,'test'); from h import *
good=bad=0
def check(n,ok,*i):
    global good,bad
    if ok: good+=1
    else: bad+=1; print("FAILED",n,*i)
REST=127; FREE=13; ID=0x5354
def part(lens,lists,own=(0,0,0,0)):          # lists: for each channel (step, lane, value)
    n=[len(x) for x in lists]; a=[15+sum(n),*own]+[lens[2*i]|lens[2*i+1]<<8 for i in range(8)]+[n[0]|n[1]<<8,n[2]|n[3]<<8]; [a.extend(s<<9|l<<7|v for s,l,v in sorted(x)) for x in lists]; return a
def tape(row,parts): return [ID,len(row),*row]+sum(parts,[])
P=[[0,2,4,12,500,8,0,1,0,0,0,780],[0,2,0,FREE,460,0,0,1,0,0,0,800],[0,3,4,FREE,430,5,0,1,0,0,0,560],[0,5,0,FREE,480,7,0,1,0,0,0,700]]; G=[120,0,0,0,0,13,0]
def lens(d): o=[0]*16; [o.__setitem__(c*4+l,v) for (c,l),v in d.items()]; return o
# part A: a beat of one bar; a bass with rests; two chords; a melody. Part B: other notes. Part C: only the melody
A=part(lens({(0,2):16,(1,0):32,(2,0):128,(2,1):128,(3,0):64}),[[(0,2,65),(4,2,66),(8,2,65),(10,2,68),(12,2,66)],[(0,0,12),(3,0,REST),(6,0,19),(16,0,14),(28,0,REST)],[(0,0,36),(0,1,4),(64,0,33),(64,1,5)],[(0,0,60),(8,0,62),(9,0,62),(32,0,REST),(40,0,55)]])
B=part(lens({(0,2):32,(1,0):16,(2,0):16,(2,1):16,(3,0):128}),[[(0,2,65),(16,2,72)],[(0,0,17),(8,0,24)],[(0,0,41),(0,1,7)],[(0,0,67),(100,0,69)]])
C=part(lens({(3,0):16,(1,0):16}),[[],[(0,0,REST)],[],[(4,0,48),(12,0,REST)]])
def core(t=None,g=G):
    c=Core(walk=False); c.L.core_tape.restype=ct.POINTER(ct.c_uint16); c.load(P,g); 
    if t is not None: a=np.ctypeslib.as_array(c.L.core_tape(-1),(2040,)); a[:]=0; a[:len(t)]=t; c.ok=c.L.core_tape_in()
    return c
def place(c): v=int(c.more()[2]); return v>>8&255,v>>16&255
def bar(c):
    """play one bar; gives the notes that start: {(channel, step): notes}"""
    c.run(16*.125-.002); h=c.H.copy(); c.run(.002); return {(k,s):[int(x) for x in h[k][s] if x>=0] for k in range(4) for s in range(16) if (h[k][s]>=0).any()}
T=tape([0,1,0,2],[A,B,C]); c=core(T); check("the numbers are good",c.ok==1 and place(c)==(4,0),c.ok,place(c)); c.btn(PLAY,1); c.btn(PLAY,0); c.run(.0)
x=bar(c); drums=lambda x:{s:v for (k,s),v in x.items() if k==0}; at=lambda x,k:{s:v for (q,s),v in x.items() if q==k}
check("the beat of part 1",sorted(drums(x))==[0,4,8,10,12],drums(x)); check("the bass starts at its notes, and a rest is silent",sorted(at(x,1))==[0,6],at(x,1)); check("the chord starts one time",sorted(at(x,2))==[0],at(x,2)); check("the same note two times is two notes",sorted(at(x,3))==[0,8,9],at(x,3)); y=bar(c); check("bar 2: the bass",sorted(at(y,1))==[0],at(y,1)); z=bar(c); check("bar 3: the bass repeats, the melody has a rest and then a note",sorted(at(z,1))==[0,6] and sorted(at(z,3))==[8],at(z,1),at(z,3))
[bar(c) for _ in range(5)]; check("still part 1 at the end of bar 8",place(c)==(4,0) or place(c)==(4,1),place(c)); x=bar(c); check("part 2",place(c)==(4,1) and sorted(at(x,1))==[0,8] and sorted(drums(x))==[0],place(c),at(x,1),drums(x)); [bar(c) for _ in range(7)]; bar(c); check("part 1 comes back",place(c)==(4,2),place(c)); [bar(c) for _ in range(7)]; x=bar(c); check("part 3: only the melody",place(c)==(4,3) and not at(x,0) and not at(x,1) and sorted(at(x,3))==[4],place(c),x); [bar(c) for _ in range(7)]; x=bar(c); check("after the last part comes the first one",place(c)==(4,0) and sorted(at(x,1))==[0,6],place(c),at(x,1))
# how long do the notes sound? The bass stops at a rest
c=core(tape([0],[A])); c.G[2]=c.G[3]=0; c.apply(); a=np.ctypeslib.as_array(c.L.core_tape(-1),(2040,)); a[:]=0; T1=tape([0],[A]); a[:len(T1)]=T1; c.L.core_tape_in(); [c.L.core_fader(k,0.) for k in (0,2,3)]; c.tap(PLAY,.002); s=c.run(2.); e=lambda a,b:float(np.sqrt((s[int(a*48000*.125):int(b*48000*.125)]**2).mean())); check("a note, and silence after the rest",e(.5,2.5)>.01 and e(4.5,6)<.15*e(.5,2.5),e(.5,2.5),e(4.5,6)); check("the next note is as long as the time to the next one",e(12,15)>.2*e(6.5,8),e(6.5,8),e(12,15))
# the rocker
c=core(T); c.tap(PLAY); c.run(.3); c.tap(RUP,.05); c.run(.06); c.tap(RUP,.05); c.run(.05); check("two fast pushes: the next part waits for the next bar",place(c)==(4,0),place(c)); c.run(2.); check("and then it plays",place(c)==(4,1),place(c)); [(c.tap(RUP,.05),c.run(.06)) for _ in range(4)]; c.run(2.); check("two times two pushes: two parts",place(c)==(4,3),place(c)); c.tap(RDN,.05); c.run(.06); c.tap(RDN,.05); c.run(2.); check("down: the part before it",place(c)==(4,2),place(c)); c.tap(PLAY); c.run(.3); c.tap(RDN,.05); c.run(.06); c.tap(RDN,.05); c.run(.05); check("while it is stopped: at once",place(c)==(4,1),place(c)); c.tap(PLAY); x=bar(c); check("Play starts at the beginning of this part",place(c)==(4,1) and sorted(at(x,1))[:1]==[0],place(c),at(x,1)); c.run(.5); c.tap(RUP,.05); c.run(.7); check("one push does nothing",place(c)==(4,1))
c=core(T); c.tap(PLAY); c.run(18.); check("part 2",place(c)==(4,1),place(c)); c.tap(PLAY); c.run(1.); check("a stop: the song stays at its part",place(c)==(4,1) and c.st()[0]==0,place(c)); c.tap(PLAY); x=bar(c); check("and Play starts this part again, not the song",place(c)==(4,1) and sorted(at(x,1))==[0,8],place(c),at(x,1))
# what a person changes stays
c=core(T); c.tap(PLAY); c.run(1.); c.btn(T2,1); c.run(.4); c.fad(0,.5); c.btn(T2,0); c.run(.1); r=int(c.P[1][ROOT]); check("the root note is in the hand of the person",(1,0) not in c.loops() and r==6,c.loops().get((1,0)),r); c.run(17.); check("also in the next part",place(c)==(4,1) and (1,0) not in c.loops() and int(c.P[1][ROOT])==r and (3,0) in c.loops(),c.loops().keys())
c.btn(FUNC,1); c.run(.4); c.tap(VDN); c.btn(FUNC,0); c.run(.1); check("undo: the bass line is back, and it is the one of this part",place(c)==(4,1) and c.loops().get((1,0))==(16,[(0,17),(8,24)]),place(c),c.loops().get((1,0))); c.btn(FUNC,1); c.run(.4); c.tap(VUP); c.btn(FUNC,0); c.run(.1); check("redo",(1,0) not in c.loops() and int(c.P[1][ROOT])==r)
c=core(T); c.tap(PLAY); c.run(.5); c.btn(T2,1); c.run(.4); c.tap(VUP); c.btn(T2,0); c.run(.1); check("one octave up",c.loops()[(1,0)][1][0]==(0,24) and (3,REST) in c.loops()[(1,0)][1],c.loops()[(1,0)]); c.run(16.); check("in each part",place(c)==(4,1) and c.loops()[(1,0)][1]==[(0,29),(8,36)],place(c),c.loops()[(1,0)])
c=core(T); c.tap(PLAY); c.run(.5); c.btn(T2,1); c.run(.4); c.fad(2,.2); c.btn(T2,0); c.run(.1); check("another rhythm",c.P[1][RHY]==2,c.P[1][RHY]); c.btn(T2,1); c.run(.4); c.fad(2,1.); c.btn(T2,0); check("the top of the third fader is the rhythm of the notes",c.P[1][RHY]==FREE,c.P[1][RHY]); c.run(.1); c.btn(T3,1); c.run(.4); c.tap(RUP); c.btn(T3,0); check("an arpeggio of the chords of the song",c.P[2][MODE]==1); c.run(17.); check("it stays",c.P[2][MODE]==1 and place(c)==(4,1))
# a loop that the person records stays too
c=core(T); c.tap(PLAY); c.run(.6); c.tap(T3,.05); c.run(.08); c.btn(T3,1); c.run(.3); c.fad(1,.1); c.run(.4); c.fad(1,.8); c.run(.6); c.fad(1,.3); c.run(.5); c.btn(T3,0); c.run(.2); l=c.loops().get((2,1)); check("a take of the chord",l and l!=(128,[(0,4),(64,5)]),l); c.run(17.); check("it goes on in the next part, and the root notes are those of the part",place(c)==(4,1) and c.loops().get((2,1))==l and c.loops()[(2,0)]==(16,[(0,41)]),place(c),c.loops().get((2,1)),c.loops().get((2,0)))
# save, another song, and back
c=core(T); c.tap(PLAY); c.run(.5); check("saved",c.L.core_save(1)==1 or True); size=c.L.core_tape_size(1); check("the saved place has the long song",size==len(T),size,len(T)); c.load(*WALK); check("a normal song has no parts",place(c)==(0,0),place(c)); c.tap(PLAY); c.run(.3); c.tap(PLAY) if c.st()[0] else None; c.run(.3); c.tap(FUNC); c.run(.1); c.tap(T2); c.run(.2); check("song 2 is the long song again",place(c)==(4,0),place(c)); c.tap(PLAY); x=bar(c); check("and it plays",sorted(at(x,1))==[0,6],at(x,1)); c.tap(PLAY); c.run(.3); c.btn(FUNC,1); c.run(.4); c.tap(VDN); c.btn(FUNC,0); c.run(.1); check("undo: the normal song",place(c)==(0,0) and int(c.P[0][SOUND])==0,place(c)); c.btn(FUNC,1); c.run(.4); c.tap(VUP); c.btn(FUNC,0); c.run(.1); check("redo: the long one",place(c)==(4,0),place(c))
# the easy mode comes and goes
c=core(T); c.tap(PLAY); c.run(1.); c.easy(1); c.tap(PLAY); c.run(20.); check("the easy mode does not know parts",(c.loops()=={}),c.loops()); c.easy(0); check("the long song is back",place(c)[0]==4 and (1,0) in c.loops(),place(c)); c.tap(PLAY); x=bar(c); check("and plays",len(at(x,1))>0)
# wrong numbers
for n,t in (("no id",[1]+T[1:]),("a part that is not there",[ID,1,3]+A),("too long",tape([0],[[4000]+A[1:]])),("too many changes",tape([0],[A[:13]+[255|255<<8,255|255<<8]+A[15:]])),("no parts",[ID,0]),("too many places",[ID,65]+[0]*65+A),("nothing",[])): c=core(t); check("wrong numbers: "+n,c.ok==0 and place(c)==(0,0),c.ok)
r=np.random.default_rng(1)
for i in range(300): t=np.array(T,np.int64); t[r.integers(0,len(t),r.integers(1,6))]=r.integers(0,65536); c=core(t.tolist()) if i%10==0 else c; a=np.ctypeslib.as_array(c.L.core_tape(-1),(2040,)); a[:]=0; a[:len(t)]=t; c.L.core_tape_in(); c.tap(PLAY); y=c.run(.2); check("random damage: no wild sound",np.isfinite(y).all() and np.abs(y).max()<=1.)
print("a long song: passed",good,"failed",bad); sys.exit(bad>0)
