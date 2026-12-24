"""16 places for songs in four banks, clear a place, a song with an end, a song with its own sounds, and songs as rows of numbers from outside: also wrong ones"""
import sys, os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); from h import *
import struct
r=np.random.default_rng(int(sys.argv[1]) if len(sys.argv)>1 else 3); ok=bad=0; NP_=16
def check(name,good,*info):
    global ok,bad
    if good: ok+=1
    else: bad+=1; print('FAILED',name,*[str(i)[:300] for i in info],flush=True)
# ---------- a song as a row of numbers
def piece(kind,d): return [kind,len(d)]+[int(x)&65535 for x in d]
def tape(parts,row): return [0x5354,len(row)]+row+[v for q in parts for v in q]
def part(ev,own=(0,0,0,0)):                  # ev: for each channel a list of (step, lane, value); a lane with something in it has 128 steps
    ln=[0]*16; e=[]; cnt=[]
    for c in range(4):
        l=sorted(ev[c]) if c<len(ev) else []; cnt.append(len(l))
        for st,k,v in l: ln[c*4+k]=128; e.append(st<<9|k<<7|v)
    return [15+len(e),*own]+[ln[2*i]|ln[2*i+1]<<8 for i in range(8)]+[cnt[0]|cnt[1]<<8,cnt[2]|cnt[3]<<8]+e
def words(t): b=t.encode()+b'\0'*(len(t.encode())%2); return list(struct.unpack('<%dH'%(len(b)//2),b))
def song(p=None,g=None,seed=(1,2,3,4),own=(0,0,0,0),m=None,row=None,snd=(),end=0,name='',waves=(),more=()):
    p=WALK[0] if p is None else p; g=WALK[1] if g is None else g; o=piece(1,[x for q in p for x in q]+list(g)+[0,0]+list(seed)+list(own))
    if m: o+=piece(2,m)
    if row: o+=piece(3,row)
    for c,kind,base,d in snd: o+=piece(4,[c|kind<<8,base]+list(d))
    if end: o+=piece(5,[end])
    if name: o+=piece(6,words(name))
    for i,h in waves: h=list(h)+[0]*(24-len(h)); o+=piece(7,[i]+[h[2*k]|h[2*k+1]<<8 for k in range(12)])
    for k,d in more: o+=piece(k,d)
    return o
def pieces(o):
    i=0; q=[]
    while i+2<=len(o) and o[i]: q.append((o[i],o[i+2:i+2+o[i+1]])); i+=2+o[i+1]
    return q
buf=lambda o:(ct.c_uint16*max(1,len(o)))(*[int(x)&65535 for x in o])
def new(chip=None):
    c=Core(); c.L.core_obj_now.argtypes=[ct.c_void_p,ct.c_int,ct.c_int]; c.L.core_place_put.argtypes=[ct.c_int,ct.c_void_p,ct.c_int]
    if chip is not None: c.chip[:]=chip; c.L.core_boot()
    return c
def play(c,o): b=buf(o); return c.L.core_obj_now(b,len(o),1)
def get(c,n=-1): b=(ct.c_uint16*4080)(); k=c.L.core_obj_get(n,b); return list(b[:k])
def place(c,k): b=(ct.c_uint16*4080)(); n=c.L.core_place_get(k,b); return list(b[:n])
def put(c,k,o): return c.L.core_place_put(k,buf(o),len(o))
def more(c): return np.ctypeslib.as_array(c.L.core_more(),(29,)).copy()
bank=lambda c:int(more(c)[24])&15; used=lambda c:int(more(c)[24])>>8&0xFFFF; at=lambda c:int(more(c)[26]); event=lambda c:(int(more(c)[6])>>4&15,int(more(c)[6])&15)
def menu(c): c.tap(FUNC,.05); c.run(.05)
def hold(c,b,t): c.btn(b,1); c.run(t); c.btn(b,0); c.run(.05)
def to_bank(c,b):
    menu(c)
    for _ in range(4): c.tap(VDN,.05); c.run(.05)
    for _ in range(b): c.tap(VUP,.05); c.run(.05)
SOUND17=[0|0<<4,0,0,100,30,600,550,80,-1000,1900,20,160,220,860,0,0,1050]
KIT20=[1500,260,600,170,50,950,182,350,420,85,800,150,1700,7600,55,700,1050,550,200,1000]
def rand_part(n=30):
    top=(70,12,13,126); return part([sorted({(int(r.integers(128)),int(l)):int(r.integers(top[l]) if l!=2 else 64+r.integers(16)) for l in r.choice([0,2,3],int(r.integers(n)))}.items()) and [(s,l,v) for (s,l),v in {(int(r.integers(128)),int(l)):int(r.integers(top[l]) if l!=2 else 64+r.integers(16)) for l in r.choice([0,2,3],int(r.integers(n)))}.items()] for _ in range(4)])
def rand_song(k=None):
    hi=[11,6,11,12,1000,8,2,1,4,2,1,1000]; p=[[int(r.integers(h+1)) for h in hi] for _ in range(4)]
    for q in p: q[1]=int(r.integers(1,7)); q[7]=int(r.choice([-1,1]))
    g=[int(r.integers(60,181)),int(r.integers(1001)),int(r.integers(1001)),int(r.integers(1001)),int(r.integers(-12,13)),13,int(r.integers(2))]; row=None
    if r.random()<.6: ps=[rand_part() for _ in range(int(r.integers(1,5)))]; row=tape(ps,[int(x) for x in r.integers(len(ps),size=int(r.integers(1,30)))]); row=None if len(row)>2040 or max(row[2:2+row[1]])!=len(ps)-1 else row
    snd=[(c,0,int(r.integers(8)),[max(0,int(x*r.uniform(.6,1.4))) if i else x for i,x in enumerate(SOUND17)]) for c in range(4) if r.random()<.4]
    return song(p,g,[int(x) for x in r.integers(1,65536,4)],[int(x) for x in r.integers(65536,size=4)],None,row,snd,int(r.integers(1,4000)) if row and r.random()<.5 else 0,'Song %s'%(k if k is not None else r.integers(1000)))
# 1. a song goes in and comes back
c=new(); good=0
for k in range(120):
    o=rand_song(k); w=play(c,o); q=dict_=get(c); a={k2:v for k2,v in pieces(o)}; b={k2:v for k2,v in pieces(q)}; same=w==1 and all(b.get(x)==a.get(x) for x in (3,5,6)) and sorted(map(str,[v for x,v in pieces(o) if x==4]))==sorted(map(str,[v for x,v in pieces(q) if x==4]))
    p0=[v for i,v in enumerate(a[1]) if i not in (53,55,56)]; p1=[v for i,v in enumerate(b[1]) if i not in (53,55,56)]; loops=bool(a.get(3)); same&=p0==p1 or (loops and p0[48:-4]==p1[48:-4]); good+=same   # the parts of a long song have their own rhythms
check('songs go in and come back',good==120,good)
# 2. four banks
c=new(); S={}
for k in range(16):
    o=rand_song(k); play(c,o); to_bank(c,k//4); check('the bank',bank(c)==k//4,bank(c),k); hold(c,T1+k%4,1.2); S[k]=get(c); check('saved',used(c)>>k&1 and at(c)==k and event(c)==(1,k),k,bin(used(c)),at(c),event(c))
def same_song(a,b): f=lambda o:[(k,[v for i,v in enumerate(d) if k!=1 or i not in (53,55,56)]) for k,d in pieces(o) if k!=2]; return f(a)==f(b)
d=new(c.chip.copy()); check('all 16 places after power off and on',used(d)==0xFFFF,bin(used(d)))
for k in (13,2,7,8,0,15,4):
    to_bank(d,k//4); d.tap(T1+k%4,.05); d.run(.05); check('open a song of any bank',at(d)==k and same_song(get(d),S[k]),k,at(d))
menu(d); v=int(d.G[5]); d.tap(VUP,.05); check('the volume stays',d.G[5]==v); d.run(.1); L=d.st()[16:24]; b=bank(d); check('one side light shows the bank',list(np.argsort(L[4:])[::-1])[0]==b and L[4+b]==255 and max(np.delete(L[4:],b))<30,L,b); hold(d,VDN,.8); check('a long push on minus does nothing',bank(d)==b and d.G[5]==v,bank(d),b); d.run(6.5); check('the menu closes by itself',d.more()[0]==0); d.tap(VUP,.05); check('then plus is the volume again',d.G[5]==min(16,v+1))
# a long song from bank A goes on while the banks change
def long_song(n=4,**k): ps=[part([[(0,0,24+i),(64,0,31+i)],[(0,0,40+i)],[(32,0,45)],[(16*j,0,50+i+j) for j in range(8)]]) for i in range(n)]; p=[list(q) for q in WALK[0]]; [q.__setitem__(3,13) for q in p]; return song(p,row=tape(ps,list(range(n))),**k)
c=new(); play(c,long_song(name='Long')); to_bank(c,0); hold(c,T1,1.2); x=new(c.chip.copy()); y=new(c.chip.copy())
for z in (x,y): to_bank(z,0); z.tap(T1,.05); z.run(.3); z.tap(PLAY,.05); z.run(3)
X=[];Y=[]
menu(x); x.tap(VUP,.05); x.run(.1); x.tap(VUP,.05); y.run(.05+.05+.05+.1+.05); X=x.run(6); Y=y.run(6); check('the song plays on while the bank changes',np.allclose(X,Y,atol=1e-6) and bank(x)==2 and bank(y)==0,np.abs(X-Y).max(),bank(x))
x.btn(FUNC,1); x.run(.1); x.btn(FUNC,0)
# 3. clear a place
c=new()
for k in (0,1,2,5): put(c,k,song(name='S%d'%k)); 
c=new(c.chip.copy()); check('filled',used(c)==0b100111,bin(used(c))); menu(c); c.btn(VDN,1); c.run(.1); c.btn(T2,1); c.run(.6); a=c.st()[20:24].copy(); c.run(.8); b=c.st()[20:24].copy(); check('the side lights go out',a.sum()>b.sum()>0,a,b); c.btn(T2,0); c.btn(VDN,0); c.run(.1); check('a short hold does not clear',used(c)==0b100111 and bank(c)==0,bin(used(c)),bank(c))
c.btn(VDN,1); c.run(.05); c.btn(T2,1); c.run(1.9); check('cleared',used(c)==0b100101 and event(c)==(8,1),bin(used(c)),event(c)); c.btn(T2,0); c.btn(VDN,0); c.run(.1); check('the bank stays, and the menu is open',bank(c)==0 and c.more()[0]==1); c.btn(VDN,1); c.run(.05); c.btn(T2,1); c.run(.1); check('an empty place',event(c)==(4,1),event(c)); c.btn(T2,0); c.btn(VDN,0)
d=new(c.chip.copy()); check('it stays empty',used(d)==0b100101,bin(used(d))); d.run(4); d=new(d.chip.copy()); check('also after the old pages are wiped',used(d)==0b100101 and int((d.chip[:48*1024].reshape(48,1024)!=0xFFFFFFFF).any(1).sum())==3,bin(used(d)),int((d.chip[:48*1024].reshape(48,1024)!=0xFFFFFFFF).any(1).sum()))
d.L.core_clear(5); d.run(.1); check('the page can clear a place of another bank',used(d)==0b101 and event(d)==(8,5),bin(used(d)))
c=new(); play(c,long_song()); to_bank(c,0); hold(c,T1,1.2); c.tap(PLAY); c.run(1); a=c.L.core_data(); c.L.core_clear(0); x=c.run(2); check('the song that plays goes on after its place is empty',c.st()[0]==1 and c.more()[2]>>8&255==4 and np.abs(x).max()>.01 and at(c)==-1,c.more()[2],at(c))
# 4. a song with an end
for end in (20,128,200,330):
    c=new(); play(c,long_song(end=end)); c.tap(PLAY,.02); t=.02; s=15/WALK[1][0]
    while c.st()[0] and t<60: c.run(.01); t+=.01
    check('the music stops at its end',abs(t-end*s)<.05 and event(c)==(10,0) and not (more(c)[2]>>16&255),end,t,end*s,event(c)); c.run(.5); c.tap(PLAY,.02); c.run(.2); check('Play starts it from its first part',c.st()[0]==1 and c.st()[1]<3 and not (more(c)[2]>>16&255),c.st()[:3])
c=new(); play(c,long_song()); c.tap(PLAY); c.run(4*128*15/WALK[1][0]+1); check('a song without an end goes round',c.st()[0]==1)
# 5. own sounds
def sound_of(o,sec=1.5,ch=1): c=new(); play(c,o); [c.P.__setitem__((q,10),q!=ch) for q in range(4)]; c.tap(PLAY); x=c.run(sec); return x,c
base=[list(q) for q in WALK[0]]; base[1][5]=0; mine=[list(q) for q in base]; mine[1][5]=16; soft=list(SOUND17); soft[8]=-2500; soft[9]=0
A,_=sound_of(song(base)); B,_=sound_of(song(mine)); check('without its data, the built-in sound plays',np.array_equal(A,B)); C,_=sound_of(song(mine,snd=[(1,0,0,SOUND17)])); check('the numbers of the built-in sound give the same sound',np.abs(A-C).max()<.02,np.abs(A-C).max()); D_,c=sound_of(song(mine,snd=[(1,0,0,soft)])); check('another sound is another sound',np.abs(A-D_).max()>.05 and cent(D_)<cent(A),np.abs(A-D_).max(),cent(D_),cent(A)); check('the host sees it',more(c)[25]&15==2)
seq=[]
for _ in range(10): c.btn(FUNC,1); c.run(.05); c.tap(T2,.05); c.btn(FUNC,0); c.run(.05); seq.append(int(c.P[1,5]))
check('Function and the track button: the own sound is one more',seq==[0,1,2,3,4,5,6,7,8,16],seq)
dr=[list(q) for q in WALK[0]]; dr[0][5]=24; dr[0][2]=1; dr[0][3]=4; short=list(KIT20); short[2]=60; short[14]=12
A,_=sound_of(song(dr),ch=0); B,_=sound_of(song(dr,snd=[(0,1,8,KIT20)]),ch=0); C,c=sound_of(song(dr,snd=[(0,1,8,short)]),ch=0); check('an own drum kit',np.abs(A-B).max()<.05 and np.abs(A-C).max()>.05,np.abs(A-B).max(),np.abs(A-C).max()); c.btn(T1,1); c.run(.05); c.fad(1,.9); c.btn(T1,0); check('the second fader takes a built-in kit',c.P[0,5]==8,c.P[0,5])
# own waves: only the overtones that it has
w=[0]*24; w[0]=255; w[4]=200; ow=list(SOUND17); ow[0]=3<<4; ow[8]=3700; ow[9]=0; ow[12]=0; one=[list(q) for q in mine]; one[1][2]=0; one[1][6]=0; one[1][1]=3; one[1][0]=9; one[1][3]=0
c=new(); play(c,song(one,snd=[(1,0,0,ow)],waves=[(0,w)])); [c.P.__setitem__((q,10),q!=1) for q in range(4)]; c.G[2]=c.G[3]=0; c.run(.4); c.tap(PLAY); c.run(.3); x=c.run(.4)[:,0]; X=np.abs(np.fft.rfft(x*np.hanning(len(x)))); f=np.fft.rfftfreq(len(x),1/48000); lv=lambda h:20*np.log10(X[(f>h*220-12)&(f<h*220+12)].max()/X.max()+1e-9); check('an own wave has its own overtones',lv(1)>-1 and lv(5)>-8 and max(lv(2),lv(3),lv(4),lv(6))<-35,[round(lv(h)) for h in range(1,8)])
# undo brings the own sounds back
c=new(); play(c,song(mine,snd=[(1,0,0,soft)],name='One')); a=int(more(c)[27])>>16; play(c,song(base,name='Two')); check('another song',int(more(c)[27])>>16!=a and not more(c)[25]&15); c.btn(FUNC,1); c.run(.05); c.tap(VDN,.05); c.btn(FUNC,0); c.run(.05); check('undo: the song before it, with its sounds',int(more(c)[27])>>16==a and more(c)[25]&15==2 and c.P[1,5]==16,c.L.core_data(),a,more(c)[25])
# pieces that only the page knows stay with the song
X1=[int(v) for v in r.integers(1,65536,900)]; c=new(); check('a song with a piece for the page',put(c,3,long_song(name='Words',more=[(33,X1)]))==1); c=new(c.chip.copy()); to_bank(c,0); c.tap(T4,.05); c.run(.1); to_bank(c,2); hold(c,T2,1.2); d=new(c.chip.copy()); q=dict((k,v) for k,v in pieces(place(d,9))); check('it is also in a copy that was saved by hand',q.get(33)==X1 and q.get(6)==words('Words'),[k for k in q])
# ... also when the older copy is wiped between two saves by hand, for the same place and for a copy in another place
c=new(); put(c,3,long_song(name='Words',more=[(33,X1)])); c=new(c.chip.copy()); to_bank(c,0); c.tap(T4,.05); c.run(.1); tell=lambda c,k:dict(pieces(place(c,k))).get(33)
for k in range(3): c.fad(1,.1+.3*k); c.btn(FUNC,1); c.run(.05); c.btn(FUNC,0); c.run(.05); hold(c,T4,1.8); c.run(3.6); ok3=tell(c,3)==X1; check(f'save {k+1} by hand: the piece is still there',ok3)
to_bank(c,3); hold(c,T1,1.2); c.run(3.6); to_bank(c,0); c.L.core_clear(3); c.run(3.8); menu(c); to_bank(c,3); hold(c,T1,1.8); c.run(3.6); check('and in the copy, after the first place is cleared',tell(c,12)==X1 and not place(c,3))
# 5b. one sound changes while the music plays
def snd(c,base,d,kind=0): return piece(4,[c|kind<<8,base]+d)
rowpos=lambda c:(int(more(c)[2])>>16&255,int(c.st()[1])); here=lambda c:dict((tuple(v[:1]) if k==4 else k,v) for k,v in pieces(get(c)) if k in (3,4,5,6,7))
L_=long_song(name='Song',end=0); c=new(); play(c,L_); c.tap(PLAY); c.run(3.1); d=new(); play(d,L_); d.tap(PLAY); d.run(3.1); now=c.L.core_tape_now(); data=c.L.core_data(); g=play(c,snd(1,5,soft)); x=c.run(1.2); y=d.run(1.2)
check('another sound for one channel: the song goes on at its place',g==1 and rowpos(c)==rowpos(d) and int(c.P[1,5])==16+5 and c.L.core_tape_now()==now and c.L.core_data()!=data and np.abs(x-y).max()>.01,g,rowpos(c),rowpos(d),c.P[1].tolist()); was=here(c); check('and it is in the song',was.get((1,))==[1,5]+[v&65535 for v in soft] and was[3]==here(d)[3])
c.run(1); play(c,snd(1,5,SOUND17)); c.run(1); play(c,snd(2,3,soft)); c.run(1); play(c,snd(1,5,soft)); play(c,piece(7,[1]+[7]*12)); c.run(.3); older=here(c); undo_=lambda c:(c.btn(FUNC,1),c.run(.05),c.tap(VDN,.05),c.btn(FUNC,0),c.run(.05)); c.run(1); play(c,snd(3,24-16,KIT20,1)); c.run(.2); check('a drum kit',int(c.P[3,5])==24); undo_(c); check('one undo: exactly the sounds from before',here(c)==older,here(c).keys(),older.keys())
for k in range(4): undo_(c); q=here(c); check(f'undo {k+2}: the notes are there',q.get(3)==was[3] and c.L.core_tape_now()==now)
check('at the end, the built-in sound is back',int(c.P[1,5])<9 and rowpos(c)[0]<4); g=play(c,L_); check('a new song after undo',g==1 and here(c)==here(d)); undo_(c); play(c,song(base,name='B')); undo_(c); g=play(c,song(base,name='C')); check('and again',g==1 and dict(pieces(get(c))).get(6)==words('C'))
c.run(1); play(c,snd(0,1,soft)); a=int(c.P[0,5]); c.run(1); play(c,piece(4,[0,3])); check('back to a built-in sound',a==17 and int(c.P[0,5])==3 and (0,) not in here(c)); check('wrong pieces change nothing',not play(c,[4,300,1]) and not play(c,[2,20]+[0]*20) and not play(c,[9,1,1]) and not play(c,[]))
c=new(); play(c,song(base)); g=play(c,snd(1,0,soft)); c.L.core_save(0); check('a normal song takes it too, and the saved song has it',g==1 and [v for k,v in pieces(place(c,0)) if k==4]==[[1,0]+[v&65535 for v in soft]]); c.btn(FUNC,1); c.run(.05); c.btn(PLAY,1); c.run(3.2); c.btn(PLAY,0); c.btn(FUNC,0); c.run(.1); check('not in the easy mode',more(c)[22]&15 and not play(c,snd(1,0,soft)))
c=new(); play(c,L_); c.tap(PLAY); c.run(2.1); was=here(c); ids=[int(more(c)[27])]   # the page looks at this number to know that something is new
for k,o in enumerate((snd(1,0,soft),snd(1,5,SOUND17),snd(3,24-16,KIT20,1),snd(1,0,soft),piece(4,[1,0]),piece(7,[1]+[9]*12))): play(c,o); c.run(.1); ids.append(int(more(c)[27]))
check('fast choices: each one has another number',len(set(v&65535 for v in ids))==7 and len(set(v>>16 for v in ids))==1,ids); undo_(c); check('and one undo takes them all back',here(c)==was,list(here(c)),list(was))
# 5c. single settings
c=new(); play(c,L_); c.tap(PLAY); c.run(2.1); b=int(more(c)[21]); vals=lambda *v:piece(8,[x for q in v for x in q]); v0=c.P[1].tolist(); d0=c.st()[13]&255; g=play(c,vals((48,150),(11+24,300),(4+12,777),(10+36,1),(53,7),(200,5),(12+7,65535))); c.run(.2)
check('some settings from the page',g==1 and int(c.G[0])==150 and int(c.P[2,11])==300 and int(c.P[1,4])==777 and int(c.P[3,10])==1 and int(c.G[5])==7 and int(c.P[1,7])==-1 and c.st()[0]==1 and rowpos(c)[0]==0,g,c.G.tolist(),c.P.tolist()); check('it is one change',(c.st()[13]&255)==d0+1,c.st()[13]&255,d0)
undo_(c); check('undo brings the tempo and the tone back',int(c.G[0])==WALK[1][0] and int(c.P[1,4])==v0[4],c.G.tolist()); play(c,vals((48,100))); c.run(.1); play(c,vals((48,104))); c.run(.1); play(c,vals((48,108))); undo_(c); check('a slider is one change',int(c.G[0])==WALK[1][0],int(c.G[0])); c.run(1); play(c,vals((48,5000),(49,60000),(5,99),(5+12,65535))); check('they stay in their range',60<=int(c.G[0])<=180 and 0<=int(c.G[1])<=1000 and int(c.P[0,5])<=24 and int(c.P[1,5])==0,c.G.tolist(),c.P[:,5].tolist())
# 5d. the easy mode, and back: the song has its notes, its sounds and its end as before
toggle=lambda c:(c.btn(FUNC,1),c.run(.05),c.btn(PLAY,1),c.run(3.2),c.btn(PLAY,0),c.btn(FUNC,0),c.run(.1))
for o in (long_song(name='Song',end=300,snd=[(1,0,5,soft)]),song(mine,snd=[(1,0,0,soft)],name='Short')):
    c=new(); play(c,o); a=here(c); i=int(more(c)[27])>>16; toggle(c); on=more(c)[22]&15; b=here(c); toggle(c); d=here(c); check('the easy mode does not change the data of a song',on and not more(c)[22]&15 and a==b==d and int(more(c)[27])>>16==i,on,list(a),list(b),list(d),i,int(more(c)[27])>>16); c.L.core_save(2); check('and a save has all of it',dict((tuple(v[:1]) if k==4 else k,v) for k,v in pieces(place(c,2)) if k in (3,4,5,6,7))==a)
# 6. wrong numbers from outside
c=new(); tried=0; c.tap(PLAY)
for k in range(4000):
    o=rand_song(); u=r.random()
    if u<.25: o=[int(x) for x in r.integers(65536,size=int(r.integers(1,400)))]
    elif u<.6:
        for _ in range(int(r.integers(1,6))): o[int(r.integers(len(o)))]=int(r.integers(65536))
    elif u<.8: o=o[:int(r.integers(1,len(o)))]
    elif u<.9: o=o[:int(r.integers(len(o)))]+[int(r.integers(40)),int(r.integers(3000))]+[int(x) for x in r.integers(65536,size=int(r.integers(100)))]
    if len(o)>4080: continue
    if r.random()<.3: o=[v for _ in range(int(r.integers(1,4))) for k in [int(r.choice([4,4,4,7,5,6,8,8]))] for n_ in [int(r.integers(1,24))] for v in [k,n_,int(r.integers(4))|int(r.integers(3))<<8]+[int(x) for x in r.integers(65536,size=n_-1)]]
    g=play(c,o); tried+=g; z=put(c,int(r.integers(16)),o) if r.random()<.1 else 0
    if r.random()<.2: b=int(r.integers(10)); c.btn(b,int(r.integers(2)))
    x=c.run(.02) if r.random()<.5 else c.run(.005)
    P=c.P; good=np.isfinite(x).all() and np.abs(x).max()<=1 and (P[:,0]>=0).all() and (P[:,0]<=11).all() and (P[:,2]<=11).all() and ((P[:,5]<9)|((P[:,5]>=16)&(P[:,5]<25))).all() and (P[:,3]<=13).all()
    if not good: check('wrong numbers',False,k,o[:20],P.tolist()); break
else: check('wrong numbers never break the synth',True)
print('of 4000 rows of numbers, the synth took',tried,'as songs')
# 7. everything mixed, with power cuts
c=new(); W=[None]*16; lost=0; key=lambda o:[(k,v) for k,v in pieces(o) if k in (3,4,5,6)] if o else None; cuts=0
for k in range(700):
    n=int(r.integers(16)); o=rand_song(k); u=r.random(); cut=r.random()<.35; before=W[n]
    if cut: c.L.core_cut(int(r.integers(1,900)))
    if u<.55:
        play(c,o); b=n//4; want=key(get(c)); 
        if bank(c)!=b: to_bank(c,b); 
        c.run(.01); c.L.core_save(n%4); after=want
    elif u<.8: put(c,n,o); after=key(o); c.L.core_place_new(n); c.run(.01)
    else: c.L.core_clear(n); c.run(.01); after=None
    if r.random()<.15: c.L.core_off()
    if r.random()<.25: [c.btn(b,0) for b in range(10)]; c.L.core_button(PLAY,0); c.run(3.4)
    c.L.core_cut(-1); chip=c.chip.copy(); c=new(chip); got=[key(place(c,m)) for m in range(16)]
    for m in range(16):
        if m!=n and got[m]!=W[m]: lost+=1; print('lost',k,m,n,u,cut)
    if got[n]!=after and not (cut and got[n]==before): lost+=1; print('wrong',k,n,round(u,2),cut,got[n]==before)
    cuts+=cut; W=got
    if lost>5: break
check('16 places with power cuts: nothing gets lost',lost==0,lost); print('power cuts:',cuts)
print(f'places: passed {ok} failed {bad}'); sys.exit(bad>0)
