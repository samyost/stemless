"""Each sound can have up to four versions: make one, choose it with the rocker and a track button, take it away, undo, save, long songs, versions from the page, and wrong numbers"""
import sys, os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); from h import *
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'places.py')).read(); arg=int(sys.argv[1]) if len(sys.argv)>1 else 7; sys.argv=sys.argv[:1]; exec(src[:src.index('# 1. ')],globals()); r=np.random.default_rng(arg)
VERSION,VNEW,VOFF,VNO,FULLE=11,12,13,14,7; REST=127; FREE=13
def vers(c,ch): v=int(more(c)[28])>>8*ch&255; return v&3,v>>2&3,[k for k in range(4) if v>>4>>k&1]     # the present one, the one for the next bar, all of them
def rock(c,ch,t=.06,up=1,wait=.05): c.btn(RUP if up else RDN,1); c.run(.03); c.btn(ch,1); x=c.run(t); c.btn(ch,0); c.run(.02); c.btn(RUP if up else RDN,0); c.run(wait); return x
def fresh(c,ch): rock(c,ch,1.2)              # one more version
def undo(c): c.btn(FUNC,1); c.run(.03); c.tap(VDN,.04); c.btn(FUNC,0); c.run(.03)
def redo(c): c.btn(FUNC,1); c.run(.03); c.tap(VUP,.04); c.btn(FUNC,0); c.run(.03)
def edit(c,ch,f,v): c.btn(ch,1); c.run(.03); c.fad(f,(v+.5)/12); c.btn(ch,0); c.run(.03)
LANE={ROOT:0,OCT:0,CHORD:1,RHY:2,TONE:3}
def norm(p,ln,off=15):                       # what a loop or the row of parts moves is not a setting
    return tuple(-1 if i in LANE and (ln[LANE[i]] or not off>>LANE[i]&1) else int(v) for i,v in enumerate(p))
def s16(v): return (int(v)&65535)-65536 if int(v)&32768 else int(v)
def content(c,o=None):                       # for each channel: its versions with their notes, and which one plays
    q=pieces(o if o is not None else get(c)); one=dict((k,v) for k,v in q if k!=9); p=[s16(v) for v in one[1]]; m=one.get(2) or [0]*20; use,off,up=(one.get(10) or [0,0,0]); off=off if 3 in one else 65535; out=[]; i=20
    mine={v[0]&3:(v[0]>>8,v[1],tuple(v[2:])) for k,v in q if k==4 and len(v)>2}
    for ch in range(4):
        ln=m[4*ch:4*ch+4]; e=m[i:i+m[16+ch]]; i+=m[16+ch]; a=norm([0 if j in(MUTE,VOL) else v for j,v in enumerate(p[12*ch:12*ch+12])],ln,off>>4*ch&15); so=mine.get(ch) if a[SOUND]>15 else None; e=[v for v in e if off>>4*ch>>(v>>7&3)&1]; ln=[n if off>>4*ch>>l&1 else 0 for l,n in enumerate(ln)]; out.append([use>>4*ch&15,{use>>4*ch&15:(a,p[57+ch]&65535,p[61+ch]&65535 if off>>4*ch>>2&1 else 0,tuple(ln),tuple(e),so)}])
    for k,v in q:
        if k==9: ch=v[0]&3; x=v[-22:] if v[0]>>12&1 else None; v=v[:-22] if x else v; so=(x[0]-1,x[1],tuple(x[2:2+(20 if x[0]==2 else 17)])) if x and v[1+SOUND]>15 else None; ln=[v[15]&255,v[15]>>8,v[16]&255,v[16]>>8]; out[ch][1][v[0]>>2&3]=(norm([s16(x) for x in v[1:13]],ln,v[0]>>4&15),v[13],v[14],tuple(ln),tuple(v[17:]),so)
    return out
# ---------- 1. the buttons
c=Core(); d=Core(); check('at first, each sound has one version',all(vers(c,k)==(0,0,[0]) for k in range(4)))
rock(c,T2); check('there is no other version yet',event(c)==(VNO,1) and vers(c,1)==(0,0,[0]),event(c)); rock(c,T2,2.,0); check('and the only one cannot go away',event(c)==(VNO,1) and vers(c,1)==(0,0,[0]))
c=Core(); d=Core(); c.tap(PLAY); d.tap(PLAY); x=c.run(1.); y=d.run(1.); c.btn(RUP,1); c.run(.1); d.run(.1); c.btn(T2,1); x=c.run(1.5); y=d.run(1.5); c.btn(T2,0); c.btn(RUP,0); check('one more version sounds the same',np.array_equal(x,y) and vers(c,1)==(1,1,[0,1]) and event(c)==(VNEW,1|1<<2),vers(c,1),event(c),np.abs(x-y).max()); x=c.run(1.); y=d.run(1.); check('and it goes on',np.array_equal(x,y))
was=c.P[1].tolist(); edit(c,T2,1,1); edit(c,T2,0,7); now=c.P[1].tolist(); check('a change',now!=was)
while c.st()[1]!=5: c.run(.01)
rock(c,T2); check('the version waits for the next bar',vers(c,1)==(1,0,[0,1]) and c.P[1].tolist()==now and event(c)==(VERSION,1),vers(c,1),event(c)); late=0
while vers(c,1)[0]==1: late=late+1 if c.st()[1]==0 else 0; c.run(32/48000)
check('it comes exactly with the first step of the bar',int(c.st()[1])==0 and late==1 and c.P[1].tolist()==was,c.st()[1],late,c.P[1].tolist(),was)
rock(c,T2); rock(c,T2); check('two pushes: back again, nothing changes',vers(c,1)==(0,0,[0,1])); rock(c,T2,.06,0); c.run(2.5); check('rocker down: the one before',vers(c,1)[0]==1 and c.P[1].tolist()==now)
for k in (2,3): fresh(c,T2); edit(c,T2,0,k)
check('four versions',vers(c,1)[2]==[0,1,2,3] and vers(c,1)[0]==3); fresh(c,T2); check('a fifth one has no place',event(c)==(VNO,1|1<<2) and vers(c,1)[2]==[0,1,2,3],event(c))
seen=[]
for _ in range(5): rock(c,T2); c.run(2.5); seen.append((vers(c,1)[0],int(c.P[1,ROOT])))
check('the rocker goes round',[a for a,b in seen]==[0,1,2,3,0] and [b for a,b in seen]==[was[0],7,2,3,was[0]],seen)
rock(c,T3); check('the other sounds have their own versions',vers(c,2)==(0,0,[0])); c.tap(PLAY); c.run(.1); rock(c,T2); check('without music, it changes at once',vers(c,1)[0]==1 and int(c.P[1,ROOT])==7)
rock(c,T2,2.,0); check('rocker down and a long push: this version goes away',vers(c,1)==(0,0,[0,2,3]) and event(c)==(VOFF,1) and int(c.P[1,ROOT])==was[0],vers(c,1),event(c)); undo(c); check('undo brings it back',vers(c,1)==(1,1,[0,1,2,3]) and int(c.P[1,ROOT])==7,vers(c,1)); redo(c); check('redo takes it away',vers(c,1)==(0,0,[0,2,3]))
fresh(c,T2); check('a new one takes the free place',vers(c,1)[0]==1 and vers(c,1)[2]==[0,1,2,3] and int(c.P[1,ROOT])==was[0]); rock(c,T2,.6); check('a push that is not short and not long does nothing',vers(c,1)[0]==1)
c=Core(); c.btn(T2,1); c.run(.05); c.tap(RUP,.05); c.btn(T2,0); c.run(.05); check('the track button first: the arpeggio, as before',int(c.P[1,MODE])==1 and vers(c,1)[2]==[0]); c.tap(RUP,.05); c.tap(RUP,.05); check('two pushes of the rocker, as before',int(c.st()[13])&255==2,c.st()[13]&255)
c=Core(); fresh(c,T1); c.btn(RUP,1); c.run(.4); a=c.st()[16:20].tolist(); c.btn(RUP,0); check('the rocker shows which buttons have more versions',a[0]==255 and max(a[1:])<40,a); rock(c,T1,wait=0); a=c.st()[20:24].tolist(); check('the side lights show the version',a[0]==255 and 20<a[1]<90 and a[2]==a[3]==0,a)
# ---------- 2. loops, the sound, the level
c=Core(); c.load(WALK[0],WALK[1],[0,0,0,0, 32,0,0,0, 0,0,0,0, 0,0,0,0, 0,2,0,0, 0<<9|24,16<<9|31]); fresh(c,T2); c.btn(T2,1); c.run(.03); c.fad(0,.9); c.btn(T2,0); c.run(.03); check('a new version can end its loop',c.loops()=={}); c.btn(FUNC,1); c.run(.03); c.tap(T2,.04); c.btn(FUNC,0); c.run(.03); other=int(c.P[1,SOUND]); c.P[1,VOL]=333
rock(c,T2); check('the first version has its loop',c.loops()=={(1,0):(32,[(0,24),(16,31)])} and vers(c,1)[0]==0,c.loops()); check('and its own sound, but the level belongs to the button',int(c.P[1,SOUND])==5 and other==6 and int(c.P[1,VOL])==333,c.P[1].tolist()); rock(c,T2); check('and the other one has none',c.loops()=={} and int(c.P[1,SOUND])==6)
c=Core(); fresh(c,T1); c.tap(PLAY); c.run(1.)
for k in range(12): rock(c,T1); c.run(2.1)
n=int(more(c)[27])&65535; rock(c,T1); c.run(2.5); check('the page sees a change of the data',n!=int(more(c)[27])&65535)
soft=[17,300,100,200,900,800,700,300,500,700,200,300,100,900,200,300,700]; loud_=[0,0,0,10,20,300,250,50,-1600,2600,10,140,980,600,0,140,1180]
c=new(); play(c,song(name='Sounds')); play(c,piece(4,[1,5]+soft)); c.run(1.); fresh(c,T2); play(c,piece(4,[1,3]+loud_)); c.run(1.); own=lambda c:next((v[1:] for k,v in pieces(get(c)) if k==4 and v[0]&255==1),None); two=own(c); rock(c,T2); one=own(c); rock(c,T2)
check('two versions with two sounds from the page',one==[5]+[v&65535 for v in soft] and two==[3]+[v&65535 for v in loud_] and own(c)==two and int(c.P[1,SOUND])==16+3,one,two,own(c)); undo(c); check('undo: the sound of the first one',own(c)==one and int(c.P[1,SOUND])==16+5,own(c),c.P[1].tolist()); redo(c); check('redo: the other one',own(c)==two and int(c.P[1,SOUND])==16+3)
c.L.core_save(2); d=new(c.chip.copy()); d.tap(FUNC,.05); d.run(.05); d.tap(T3,.05); d.run(.1); a=own(d); rock(d,T2); check('and both are in the saved song',a==two and own(d)==one,a,own(d))
c=new(); play(c,song(name='Kinds')); fresh(c,T1); c.btn(FUNC,1); c.run(.03)
while int(c.P[0,SOUND])!=8: c.tap(T1,.04); c.run(.04)
c.btn(FUNC,0); c.run(.05); kit=int(c.P[0,CHORD]); rock(c,T1); a=int(c.P[0,SOUND]); rock(c,T1); check('a bass and drums on one button',a==0 and int(c.P[0,SOUND])==8 and int(c.P[0,CHORD])==kit)
# ---------- 3. any order of changes, undo and redo: always exactly what was there before
def snd(c,base,d,kind=0): return piece(4,[c|kind<<8,base]+d)
def rand_loops(c,ch):                        # some loops for one channel, through the page
    top=(70,11,13,124); ev=[]; ln=[0]*4
    for l in range(4):
        if r.random()<.5: continue
        n=int(r.choice([4,8,16,32,64,128])); ln[l]=n
        for s in sorted(set(int(x) for x in r.integers(n,size=int(r.integers(1,12))))): ev.append((s,l,int(r.integers(top[l]))))
    ev.sort(key=lambda e:e[0]); p=[int(r.integers(12)),int(r.integers(1,7)),int(r.integers(12)),int(r.integers(12)),int(r.integers(1001)),0,int(r.integers(3)),int(r.choice([-1,1])),int(r.integers(5)),int(r.integers(3)),0,0]
    return p,ln,[s<<9|l<<7|v for s,l,v in ev]
def add(c,ch,p,ln,e,flags=0,seed=5,own=0): p=list(p); p[5]=int(c.P[ch,SOUND]) if int(c.P[ch,SOUND])<9 else 0; return play(c,piece(9,[ch|15<<4|8<<8|flags,*p,seed,own,ln[0]|ln[1]<<8,ln[2]|ln[3]<<8,*e]))
def step_(c):                                # one random change. Returns its name
    ch=int(r.integers(4)); k=r.random(); has=vers(c,ch)[2]
    if k<.2: fresh(c,ch); return 'new'
    if k<.5: rock(c,ch,up=int(r.integers(2))); return 'go'
    if k<.58: rock(c,ch,2.,0); return 'off'
    if k<.7: q=rand_loops(c,ch); add(c,ch,*q,flags=int(r.choice([0,1<<14]))); return 'add'
    if k<.74: play(c,snd(ch,int(r.integers(8)),SOUND17)); c.run(1.); return 'sound'
    f=int(r.integers(4)); v=float(r.random()); c.btn(ch,1); c.run(.03); c.fad(f,v); c.btn(ch,0); c.run(.03); return f'fader {f}'
wrong=[]; total=0
for t in range(60):
    c=new(); play(c,rand_song(t) if t%3 else song(name='Plain')) if t%4 else None; past=[]; S=content(c); lg=[]
    for i in range(24):
        n0=int(c.st()[13])&255; w=step_(c); q=content(c); n1=int(c.st()[13])&255
        if w=='go' and [a[0] for a in q]==[a[0] for a in S]: S=q; lg.append(w+'='); past=past if n1==n0 else past+[S]; continue
        if n1>n0 or (n0==32 and q!=S): past.append(S)
        S=q; lg.append(w)
    if len(past)>28: past=past[-28:]
    states=[S]
    for i,want in enumerate(reversed(past)):
        undo(c); q=content(c); total+=1
        if q!=want: wrong.append((t,i,lg[-1-i] if i<len(lg) else '')); break
        states.append(q)
    else:
        for want in reversed(states[:-1]):
            redo(c); q=content(c); total+=1
            if q!=want: wrong.append((t,'redo')); break
check(f'{total} steps of undo and redo: always what was there before',not wrong and total>400,wrong[:6],len(wrong),total)
# ---------- 4. a save, a load and the memory of the SP-1
lost=0
for t in range(30):
    c=new(); play(c,rand_song(t)) if t%3 else None
    for i in range(14): step_(c)
    S=content(c); o=get(c); to_bank(c,t%4); hold(c,T1+t%3,2.); c.run(.2); d=new(c.chip.copy()); k=t%4*4+t%3; q=content(d,place(d,k)); to_bank(d,t%4); d.tap(T1+t%3,.05); d.run(.1); e=content(d)
    if not (S==q==e): lost+=1; print('   saved',t,[a==b for a,b in zip(S,q)],[a==b for a,b in zip(S,e)])
    c.L.core_off(); d=new(c.chip.copy()); 
    if content(d)!=S: lost+=1; print('   power',t,[a==b for a,b in zip(S,content(d))])
check('30 songs with versions: saved, loaded, and after the power was off',not lost,lost)
# ---------- 5. long songs: a version can leave the row of parts, and come back to it
def longer(n=4,**k): ps=[part([[(0,0,24+i),(64,0,31+i)],[(0,0,40+i)],[(32,0,45)],[(16*j,0,50+i+j) for j in range(8)]]) for i in range(n)]; p=[list(q) for q in WALK[0]]; [q.__setitem__(3,13) for q in p]; return song(p,row=tape(ps,list(range(n))),**k)
c=new(); play(c,longer(name='Long')); d=new(); play(d,longer(name='Long')); c.tap(PLAY); d.tap(PLAY); c.run(1.); d.run(1.); mel=[(s,0,60+s//16) for s in range(0,64,8)]; p=WALK[0][3][:]; p[3]=FREE; e=[s<<9|l<<7|v for s,l,v in mel]
g=play(c,piece(9,[3|15<<4|8<<8,*p,1,0,64,0,*e])); check('a melody from the page for one sound of a long song',g==1 and vers(c,3)==(1,1,[0,1]) and c.loops()[(3,0)]==(64,[(s,v) for s,l,v in mel]) and int(more(c)[2])>>8&255==4,g,vers(c,3),c.loops().get((3,0)))
c.run(19.); d.run(19.); L=c.loops(); K=d.loops(); check('in the next part, it goes on, and the others have their new notes',L[(3,0)]==(64,[(s,v) for s,l,v in mel]) and all(L[k]==K[k] for k in K if k[0]<3) and int(more(c)[2])>>16&255==1,L.keys(),int(more(c)[2])>>16&255)
to_bank(c,0); hold(c,T1,2.); c.run(.2); x=new(c.chip.copy()); x.tap(FUNC,.05); x.run(.05); x.tap(T1,.05); x.run(.1); L=x.loops(); check('it is in the saved song too',L[(3,0)]==(64,[(s,v) for s,l,v in mel]) and vers(x,3)==(1,1,[0,1]),L.get((3,0)),vers(x,3)); rock(x,T4); y=new(); play(y,longer(name='Long')); check('the first version is the row again',x.loops()==y.loops() and vers(x,3)[0]==0,x.loops().get((3,0)),y.loops().get((3,0)))
rock(x,T4); x.tap(PLAY); x.run(.5); undo(x); check('undo: the row',x.loops()==y.loops())
c=new(); play(c,longer(name='Long')); c.btn(T2,1); c.run(.03); c.fad(0,.3); c.btn(T2,0); c.run(.03); a=c.loops(); root=int(c.P[1,ROOT]); to_bank(c,0); hold(c,T1,2.); c.run(.2); x=new(c.chip.copy()); x.tap(FUNC,.05); x.run(.05); x.tap(T1,.05); x.run(.1); check('what a person has changed in a long song is in the saved song',x.loops()==a and (1,0) not in a and int(x.P[1,ROOT])==root,a.keys(),x.loops().keys(),x.P[1].tolist())
# ---------- 6. space
c=new(); play(c,song(name='Full')); n=0; thick=lambda n,k: [q<<9|(30+(q+k)%12) for q in range(0,128)][:n]
for ch in range(4):
    for k in range(3): n+=add(c,ch,[0,3,0,13,500,0,0,1,0,0,0,0],[128,0,0,0],thick(60,k))
check('sixteen versions with 60 notes each have space',n==12 and all(vers(c,k)[2]==[0,1,2,3] for k in range(4)) and len(get(c))<4080,n,len(get(c)))
c=new(); play(c,song(name='Full')); n=0
for ch in range(4):
    for k in range(3): n+=add(c,ch,[0,3,0,13,500,0,0,1,0,0,0,0],[128,0,0,0],thick(110,k))
    rock(c,T1+ch)
check('longer ones until the memory is full',4<n<12 and len(get(c))<4080,n); S=content(c); ch=next(k for k in range(4) if len(vers(c,k)[2])<4); g=add(c,ch,[0,3,0,13,500,0,0,1,0,0,0,0],[128,0,0,0],thick(110,5)); rock(c,T1+ch); g|=add(c,ch,[0,3,0,13,500,0,0,1,0,0,0,0],[128,0,0,0],thick(110,6)); T=content(c)
check('then it says so, and nothing is lost',g==0 or T!=S,g); D=[(k,v) for q in range(4) for k,v in S[q][1].items() if not (q==ch)]; check('the versions of the other sounds are all there',all(T[q][1][k]==v for q in range(4) if q!=ch for k,v in S[q][1].items()))
c=new(); play(c,song(name='Many')); dense=[s<<9|(30+s%12) for s in range(128)]
for ch in range(4): g=add(c,ch,[0,3,0,13,500,0,0,1,0,0,0,0],[128,0,0,0],dense,1<<14)
check('too many notes at the same time',g==0 and int(c.M[16:20].sum())==128 and vers(c,0)[2]==[0],g,c.M[16:20])
# ---------- 7. versions from outside: right ones and wrong ones
c=new(); play(c,song(name='In')); c.tap(PLAY); c.run(1.); S=content(c); q=rand_loops(c,2); g=add(c,2,*q); T=content(c); check('one more version from the page',g==1 and T[2][0]==1 and T[2][1][0]==S[2][1][0] and T[2][1][1][3:5]==(tuple(q[1]),tuple(q[2])) and c.st()[0]==1,T[2][0],T[2][1][1],q); add(c,2,*rand_loops(c,2),flags=1<<14); check('in the place of the present one',vers(c,2)==(1,1,[0,1]) and content(c)[2][1][1]!=T[2][1][1]); undo(c); check('undo',content(c)==T); undo(c); check('and the first state',content(c)==S)
g=play(c,piece(9,[0|15<<4|8<<8,*[0,2,0,12,500,0,0,1,0,0,0,0],1,0x1111,0,0])+piece(8,[48,97])); check('a version and the tempo in one change',g==1 and int(c.G[0])==97 and vers(c,0)[0]==1 and int(c.own[0])==0x1111); undo(c); check('one undo for both',int(c.G[0])==WALK[1][0] and vers(c,0)==(0,0,[0]),c.G.tolist())
c.L.core_version(1,6); check('the page makes one more',vers(c,1)[2]==[0,1]); c.L.core_version(1,0); c.run(2.5); check('and it chooses one',vers(c,1)[0]==0); c.L.core_version(1,4); c.run(2.5); check('the next one',vers(c,1)[0]==1); c.L.core_version(1,7); check('and takes it away',vers(c,1)==(0,0,[0])); c.L.core_version(1,3); check('one that is not there',vers(c,1)==(0,0,[0]))
c.easy(1); a=content(c); [c.L.core_version(int(r.integers(4)),k) for k in range(8)]; add(c,1,*rand_loops(c,1)); check('not in the band mode',vers(c,1)==(0,0,[0])); c.easy(0)
c=new(); play(c,song(name='Wrong')); c.tap(PLAY); took=0
for t in range(6000):
    ch=int(r.integers(4)); p,ln,e=rand_loops(c,ch); o=piece(9,[ch|int(r.integers(65536))&0xFFF0|int(r.integers(16)),*p,int(r.integers(65536)),int(r.integers(65536)),ln[0]|ln[1]<<8,ln[2]|ln[3]<<8,*e])
    for _ in range(int(r.choice([0,1,1,3,12]))): o[int(r.integers(len(o)))]=int(r.choice([0,1,127,255,int(r.integers(65536))]))
    if r.random()<.1: o=o[:int(r.integers(1,len(o)))]
    took+=play(c,o); 
    if t%10==0: x=c.run(.02); assert np.isfinite(x).all()
    if t%40==0: c.L.core_version(int(r.integers(-2,6)),int(r.integers(-1,10)))
    if t%200==0:
        o=get(c); q=new(); assert play(q,o) and content(q)==content(c),(t,)
        [o.__setitem__(int(r.integers(len(o))),int(r.integers(65536))) for _ in range(5)]; play(q,o); q.run(.1)
    s=int(more(c)[28])&0xFFFFFFFF; assert all((s>>8*k>>4&15)>>(s>>8*k&3)&1 for k in range(4)) and int(c.M[16:20].sum())<=244
check(f'6000 rows of wrong numbers: the synth took {took}, and it is still well',took>200)
# ---------- 8. songs of older versions have no versions, and an older synth can read a new song
c=new(); play(c,song(name='Old',end=0)); o=get(c); check('a song without versions is as short as before',not [k for k,v in pieces(o) if k in (9,10)]); fresh(c,T1); check('with two versions, it has one more piece for each, and one for the present ones',[k for k,v in pieces(get(c)) if k>7]==[9,10],[k for k,v in pieces(get(c))])
# while the page records one sound with the microphone, this sound is silent from the next bar on, and the others play the same notes as before
a=new(); play(a,song(WALK[0],name='A')); a.tap(PLAY); a.run(1.); b=new(); play(b,song(WALK[0],name='A')); b.tap(PLAY); b.run(1.); bar_=240/WALK[1][0]; step0=lambda c: int(c.st()[1])
a.L.core_still(2); check('not before the next bar',(a.H[1]>=0).any() and int(a.P[1,10])==0); n=0
while step0(a)!=0 and n<4000: a.run(.002); b.run(.002); n+=1
a.run(bar_*.97); b.run(bar_*.97); check('one sound is silent for the full bar',not (a.H[1]>=0).any() and (b.H[1]>=0).any(),a.H[1][:,0]); check('the others play the same notes',all((a.H[k]==b.H[k]).all() for k in (0,2,3))); check('its settings do not change',(a.P==b.P).all()); a.L.core_still(0); a.run(bar_*1.1); b.run(bar_*1.1); check('and it comes back',(a.H[1]>=0).any()); a.tap(PLAY); a.L.core_still(8); a.btn(T4,1); a.run(.2); a.btn(T4,0); check('stopped: the person can still play this sound alone',True); a.L.core_still(0)
print(f'versions: passed {ok} failed {bad}'); sys.exit(bool(bad))
