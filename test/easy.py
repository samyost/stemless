"""The easy mode: one person leads a band of four players in four styles, or plays one of them himself. Two states, nothing gets lost, and the song of the normal mode stays as it was."""
import sys, os; TOP=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0]=[TOP+'/test',TOP+'/core']; from h import *; import styles as S
NI=S.NI; BAND,YOU=1,2; DR,BA,HA,ME=range(4)
ok=bad=0
def check(name,good,*info):
    global ok,bad
    if good: ok+=1
    else: bad+=1; print("FAILED",name,*info)
page=lambda c:int(c.more()[22])&15; held=lambda c:int(c.more()[22])>>12&1; last=lambda c:int(c.more()[22])>>4&15; style=lambda c:int(c.more()[22])>>8&15; part=lambda c,i:int(c.more()[23])>>4*i&15; called=lambda c,i:int(c.more()[23])>>(16+i)&1
def state(c): return (c.P.tolist(),[int(v) for i,v in enumerate(c.G) if i!=MASTER],c.own.tolist(),c.M.tolist(),c.more()[[2,3,11,12,13,14]].tolist(),int(c.st()[13]))
def onsets(c,sec):                           # when each drum or note sounds, from its light (buttons as drums or notes)
    o={d:[] for d in range(4)}; was=c.st()[16:20].tolist()
    for i in range(int(sec/.004)):
        c.run(.004); L=c.st()[16:20].tolist()
        for d in range(4):
            if L[d]>was[d]+60: o[d].append(i*.004)
        was=L
    return o
def to(c,step):
    while c.st()[1]==step: c.run(.0007)
    while c.st()[1]!=step: c.run(.0007)
def hands(c,plan,end):                       # plan: [(step, button)]; it ends at step "end"
    t=0.
    for x,v,d in sorted([(a*c.s,1,d) for a,d in plan]+[(a*c.s+.06,0,d) for a,d in plan]):
        n=max(0,round((x-t)*1500)); c.run(n/1500); t+=n/1500; c.btn(d,v)
    c.run(max(0,end*c.s-t))
def easy(parts=0,f=(.7,.7,.7,.7),**k): c=Core(); c.easy(1,parts,f); c.s=15/112; return c
def you(c,i): c.btn(FUNC,1); c.run(.03); c.tap(i,.03); c.btn(FUNC,0); c.run(.7); assert page(c)==YOU and last(c)==i   # Function and a track button: you play this player. Then his light goes out
def band(c):                                 # the four players are back
    if page(c)==YOU: c.tap(FUNC,.03)
    c.run(.002); assert page(c)==BAND
def to_style(c,i):
    while style(c)!=i: c.tap(RUP)
near=lambda a,b,s,e=.35: len(a)==len(b) and all(abs(x-y*s)<e*s for x,y in zip(a,b))

# ---------- in and out ----------
c=Core(); c.btn(T2,1); c.run(.4); c.L.core_fader(0,.9); c.run(.1); c.btn(T2,0); c.run(.1); c.run(8); a=state(c); c.easy(); x=c.run(1); check("it begins silent, with the band",page(c)==BAND and c.st()[0]==0 and abs(x).max()<1e-3,abs(x).max()); v=int(c.G[MASTER]); c.tap(VUP); check("the volume is the same as before, and its buttons work",v==13 and c.G[MASTER]==14)
c.tap(PLAY); check("Play starts",c.st()[0]==1); x=c.run(2); check("the band plays",lufs(x)>-22,lufs(x)); c.tap(PLAY); check("Play stops",c.st()[0]==0); c.easy(0); b=state(c); check("the song is as it was",a==b,[i for i in range(6) if a[i]!=b[i]]); c.btn(FUNC,1); c.run(.03); c.tap(VDN); c.btn(FUNC,0); check("undo still works",c.P[1,ROOT]==9,c.P[1].tolist())
c=Core(); c.tap(PLAY); a=c.G.copy(); u=int(c.st()[13]); c.btn(FUNC,1); c.run(.1); c.btn(PLAY,1); c.run(1.8); s=c.st()[20:24].tolist(); check("Function and Play: the side lights fill",s[0]==255 and s[3]==0,s); c.run(.9); check("not yet 3 s",page(c)==0); c.run(.5); check("3 s: the easy mode",page(c)==BAND and c.st()[0]==0); c.run(4); check("only once",page(c)==BAND); v=[(c.run(.001),page(c))[1] for _ in range(50)]; check("and it does not flicker",set(v)=={BAND},v); c.btn(PLAY,0); c.btn(FUNC,0); c.run(.2); check("the buttons are free, and it is still the band",page(c)==BAND); c.tap(PLAY); c.run(1); c.btn(FUNC,1); c.run(.1); c.btn(PLAY,1); c.run(3.2); c.btn(PLAY,0); c.btn(FUNC,0); check("the same again: out",page(c)==0 and (c.G==a).all() and int(c.st()[13])==u,(c.G.tolist(),u,int(c.st()[13]))); c.tap(PLAY); check("and the song plays",c.st()[0]==1)

# ---------- faders ----------
c=easy(); c.tap(PLAY); c.run(.5)
for i,name in enumerate(("drums","bass","chords","melody")):
    many=[]
    for v in (.1,.4,.7,1.): c.L.core_fader(i,v); c.run(16*c.s*4); many.append(int((c.H[i]>=0).any(1).sum()))
    check(f"{name}: up is more notes",many==sorted(many) and many[-1]>many[0],many); check("the display knows who",last(c)==i); c.L.core_fader(i,0.); c.run(.6); check(f"{name}: down is silent",c.P[i,MUTE]==1); c.L.core_fader(i,.5)
    if i: v=max((c.run(.01),int(c.st()[16+i]))[1] for _ in range(20)); check(f"{name}: up again, and he plays at once",v>150,v)
c=easy(f=(0,0,0,0)); c.tap(PLAY); check("all down: silent",abs(c.run(3)).max()<1e-3)

# ---------- the band: the buttons call a new part ----------
c=easy(); c.tap(PLAY); c.run(1)
for i in range(4):
    seen=[]
    for _ in range(NI+1): c.tap(i); seen.append(part(c,i)); c.run(.4)
    check(f"player {i+1}: all his parts, then the first again",seen==[*range(1,NI),0,1],seen)
c=easy(f=(0,0,0,0)); c.tap(T3); check("a button starts the music",c.st()[0]==1); x=c.run(1); check("a player with his fader down plays, so that you hear his part",abs(x).max()>.02 and called(c,2)==1,abs(x).max()); c.run(5); check("for two bars",c.P[2,MUTE]==1 and called(c,2)==0 and abs(c.run(1)).max()<.01)

# ---------- Function: only two states ----------
light=lambda c:c.st()[16:20].tolist(); sides=lambda c:c.st()[20:24].tolist()
c=easy(); v=[]; [(c.tap(FUNC),v.append(page(c))) for _ in range(6)]; check("Function: you, the band, you, the band",v==[YOU,BAND]*3,v)
for i in range(4):
    c=easy(); c.tap(PLAY); c.run(.5); c.L.core_fader(i,.6); c.tap(FUNC); c.run(.01); L=light(c); check(f"you get the player that you touched last: {i+1} (fader)",page(c)==YOU and last(c)==i and L[i]==255 and sum(L)==255,(last(c),L)); c.tap(FUNC); c.run(.1); c.tap((i+1)%4); c.tap(FUNC); check(f"{(i+1)%4+1} (button)",last(c)==(i+1)%4); q=[part(c,k) for k in range(4)]; c.btn(FUNC,1); c.run(.05); c.tap(i); check("Function and a track button: you get this one",page(c)==YOU and last(c)==i); c.btn(FUNC,0); check("and you keep him, and no player has a new part",page(c)==YOU and last(c)==i and [part(c,k) for k in range(4)]==q,(page(c),last(c)))
    c.tap(FUNC); c.btn(FUNC,1); c.run(.05); c.tap((i+2)%4); c.btn(FUNC,0); check("the same, from the band",page(c)==YOU and last(c)==(i+2)%4 and [part(c,k) for k in range(4)]==q)
c=easy(); you(c,BA); c.L.core_fader(3,.2); c.run(.1); c.tap(FUNC); c.tap(FUNC); check("another fader while you play the bass: after Function two times, you still have the bass",page(c)==YOU and last(c)==BA,(page(c),last(c)))
c=easy(); c.tap(PLAY); c.tap(FUNC); c.run(.8); v=np.array([(c.run(.004),c.st()[16:24])[1] for _ in range(500)]); check("you play: the four lights wait, and the side lights are the other way round",(v[:,:4]<40).all() and set(map(tuple,np.sort(v[:,4:],1)))=={(0,150,150,150)},np.unique(np.sort(v[:,4:],1),axis=0).tolist()); c.tap(FUNC); c.run(.1); v=np.array([(c.run(.004),c.st()[16:24])[1] for _ in range(500)]); check("the band: one side light runs, and the lights follow the players",(np.sort(v[:,4:],1)[:,:3]<=10).all() and v[:,:4].max()>200)
for st in (BAND,YOU):
    c=easy(); c.tap(PLAY); (c.tap(FUNC) if st==YOU else None); name="you play" if st==YOU else "the band"; v=[]; q=[part(c,k) for k in range(4)]
    for i in (1,2,3,0,1): c.tap(RUP); v.append((style(c),page(c)))
    for i in (0,3,2): c.tap(RDN); v.append((style(c),page(c)))
    check(f"{name}: the rocker takes the next style or the last one",v==[(i,st) for i in (1,2,3,0,1,0,3,2)],v); c.btn(FUNC,1); c.run(.3); check("Function is not held yet",held(c)==0); c.run(.1); check("now it is",held(c)==1 and page(c)==st)
    v=[]; [(c.tap(RUP),v.append(int(c.G[BPM]))) for _ in range(6)]; [(c.tap(RDN),v.append(int(c.G[BPM]))) for _ in range(12)]; c.btn(FUNC,0); check("Function and the rocker: faster and slower",v==[136,144,152,160,160,160,152,144,136,128,120,112,104,96,88,80,72,72] and style(c)==2,v); check("after that, all is as before",page(c)==st and held(c)==0,page(c)); c.tap(VDN); check("the volume buttons are the volume",c.G[MASTER]==12)
    for t in (.4,.8,1.6): c.btn(FUNC,1); c.run(t); h=held(c); c.btn(FUNC,0); check(f"Function held for {t} s, and nothing else: you only look, and nothing changes",h==1 and page(c)==st and held(c)==0,(h,page(c)))
    c.btn(FUNC,1); c.run(.3); h=held(c); c.btn(FUNC,0); check("a slow push is still a push",h==0 and page(c)!=st,(h,page(c))); c.tap(FUNC); check("and back",page(c)==st)
    c.tap(PLAY); check("Play stops",c.st()[0]==0)

# ---------- the styles ----------
c=easy(); c.tap(PLAY); c.run(1); [c.tap(T2) for _ in range(2)]; v=[]
for i in (1,2,3,0):
    st=S.STYLES[i]; c.tap(RUP); x=c.run(1.); v.append((style(c),int(c.G[BPM]),int(c.G[SWING]),int(c.G[ECHO]),int(c.G[SPACE]))); L=light(c); check(f"{st['name']}: it plays at once, and only its light is on",lufs(x)>-24 and L[i]==255 and sum(L)==255,lufs(x),L)
want=[(i,s['bpm'],s['swing'],s['echo'],s['space']) for i,s in enumerate(S.STYLES)]; check("a style has its speed and echo",v==want[1:]+want[:1],v); check("each style remembers its parts",[part(c,i) for i in range(4)]==[0,2,0,0],[part(c,i) for i in range(4)]); c.run(.8); check("then the lights follow the players again",sum(light(c))!=255); c.tap(RDN); check("and the others have their own",[part(c,i) for i in range(4)]==[0]*4); c.btn(FUNC,1); c.run(.05); c.tap(RUP); c.btn(FUNC,0); c.easy(0); c.easy(); check("the speed stays when you leave the easy mode and come back",c.G[BPM]==88 and style(c)==3,c.G.tolist())
names=["C","C#","D","Eb","E","F","F#","G","Ab","A","Bb","B"]
SCALE={'Night':{0,2,3,5,7,8,10,11},'Rust':{0,1,2,3,5,6,7,8,9,10},'Club':{0,2,3,5,7,8,9,10},'Smoke':{0,1,2,3,5,7,8,9,10,11}}   # semitones above the main note: minor, with the darker steps of each style
def heard_notes(c,q): r=int(c.P[q,ROOT]); up=(r+8)%12; return [r+int(v)-up for v in c.H[q].ravel() if v>=0]
for i,st in enumerate(S.STYLES):
    c=easy(); pcs=set(); mine=set()
    for h in range(NI):
        for k in range(NI):
            c.easy(1,i<<16|k<<4|h<<8|((k+h)%NI)<<12,(0,1,1,1)); c.tap(PLAY) if not c.st()[0] else None
            for b in range(4):
                c.run(16*15/st['bpm'])
                for q in (1,2,3): pcs|={(v-st['tonic'])%12 for v in heard_notes(c,q)}
        c.s=15/st['bpm']; you(c,HA)          # the same with the four chords that the person plays, on top of each chord sound
        for d in range(4):
            c.tap(d,.03); c.run(8*c.s)
            for q in (1,2,3): mine|={(v-st['tonic'])%12 for v in heard_notes(c,q)}
        band(c)
    check(f"{st['name']}: all notes are in its scale",pcs<=SCALE[st['name']],sorted(pcs),pcs-SCALE[st['name']]); check(f"{st['name']}: and not a major key",3 in pcs and 4 not in pcs); check(f"{st['name']}: the four notes fit",{n%12 for n in st['notes']}<=SCALE[st['name']]); check(f"{st['name']}: the four chords of the person fit",mine<=SCALE[st['name']],sorted(mine),mine-SCALE[st['name']])

# ---------- tap a beat: it repeats ----------
c=easy(f=(.7,0,0,0)); you(c,DR); c.run(.5); c.btn(T1,1); c.run(.002); check("the first tap starts the music",c.st()[0]==1 and part(c,0)==NI); c.run(.05); c.btn(T1,0); c.run(4*c.s-.052); hands(c,[(0,T2),(4,T1),(6,T1),(8,T2)],11.8); o=onsets(c,16*c.s); check("one bar: it repeats in the next one",near(o[0],[0,8,10],c.s) and near(o[1],[4,12],c.s) and not o[2] and not o[3],o); o=onsets(c,32*c.s); check("and in all the next ones",near(o[0],[0,8,10,16,24,26],c.s) and near(o[1],[4,12,20,28],c.s),o)
hands(c,[(2*i,T3) for i in range(8)],15.9); o=onsets(c,16*c.s); check("hats on top: the other drums stay",len(o[0])==3 and len(o[1])==2 and len(o[2])==8,{k:len(v) for k,v in o.items()})
c.run(32*c.s); to(c,0); hands(c,[(0,T1),(3,T1)],15.9); o=onsets(c,16*c.s); check("after a rest: a new kick pattern, the others stay",near(o[0],[0,3],c.s) and len(o[1])==2 and len(o[2])==8,o)
c=easy(f=(.7,0,0,0)); you(c,DR); c.tap(PLAY); c.run(.3); to(c,0); plan=[(0,T1),(4,T2),(8,T1),(12,T2),(16,T1),(19,T1),(20,T2),(24,T1),(26,T1),(28,T2),(30,T2)]; hands(c,plan,31.9); o=onsets(c,32*c.s); check("two bars",near(o[0],[a for a,d in plan if d==T1],c.s) and near(o[1],[a for a,d in plan if d==T2],c.s),o); o=onsets(c,32*c.s); check("two bars, again",near(o[0],[a for a,d in plan if d==T1],c.s) and near(o[1],[a for a,d in plan if d==T2],c.s),o)
r=np.random.default_rng(2); wrong=0
for k in range(12):                          # hands with timing errors: each tap sounds one time, and the next bar has the same steps
    c=easy(f=(.7,0,0,0)); you(c,DR); c.tap(PLAY); c.L.core_late(.03); c.run(.3); to(c,15); c.run(.75*c.s); n=sorted(set(int(v) for v in r.integers(1,7,6)*2)); plan=[(.25+.03/c.s+a+float(r.normal(0,.018))/c.s,T1 if i%2 else T2) for i,a in enumerate([0]+n)]
    hands(c,plan,16); o=onsets(c,32*c.s); want={d:[a for i,a in enumerate([0]+n) if (T1 if i%2 else T2)==d] for d in (T1,T2)}
    good=all(sorted({round(t/c.s-.25)%16 for t in o[d]})==want[d] and len(o[d])==2*len(want[d]) for d in (T1,T2)); wrong+=not good
check("small timing errors do not matter",wrong==0,wrong)
band(c); seen=[]; [(c.tap(T1),seen.append(part(c,0))) for _ in range(NI+2)]; check("what the person tapped is one of the parts, so it does not get lost",seen==[*range(NI+1),0],seen)

# ---------- tap a tune ----------
c=easy(f=(0,0,0,.7)); you(c,ME); c.run(.3); tune=[T3,T2,T1,T2,T3,T3,T3]; c.tap(tune[0],.05); c.run(2*c.s-.05); hands(c,[(2*i,t) for i,t in enumerate(tune[1:])],14); c.run(.004); o=onsets(c,16*c.s); check("a tune of one bar repeats",[len(o[d]) for d in range(4)]==[1,2,4,0] and near(o[0],[4],c.s) and near(o[1],[2,6],c.s),o); check("its notes are C, Eb and F",{int(v) for v in c.H[3].ravel()}=={-1,0,3,5} and c.P[3,ROOT]==0 and c.P[3,OCT]==5,c.H[3].tolist())
c.run(16*c.s); to(c,0); hands(c,[(0,T4),(4,T3),(8,T4)],15.9); c.run(16*c.s); o=onsets(c,16*c.s); check("a new tune takes the place of the old one",[len(o[d]) for d in range(4)]==[0,0,1,2],o)
c.tap(PLAY); check("stop",c.st()[0]==0); c.tap(PLAY); o=onsets(c,16*c.s); check("start: the tune is still there",[len(o[d]) for d in range(4)][2:]==[1,2] or len(o[2])+len(o[3])>=2,o)
c.tap(PLAY) if not c.st()[0] else None; to_style(c,3); c.run(60/80*4); o=onsets(c,4*60/80); check("the tune goes to the other styles too",part(c,3)==NI and c.P[3,ROOT]==10 and {int(v) for v in c.H[3].ravel()}<={-1,0,3,5,10} and (c.H[3]>=0).any(),c.H[3].tolist())
c=easy(f=(0,0,0,0)); you(c,DR); x=c.tap(T1); check("a tap sounds with the fader down too",abs(x).max()>.05,abs(x).max())

# ---------- hands that are not exact, and a sound that comes late ----------
def play(r,tune,who,sig=0,late=.12,bias=-.015,at=0,st=0):   # tune: [(step, button)]. True if exactly this repeats
    c=easy(st<<16,f=[.7*(i==who) for i in range(4)]); c.s=15/S.STYLES[st]['bpm']; c.L.core_late(late); you(c,who); c.tap(PLAY); c.run(.2); to(c,15); to(c,0); s=c.s; ev=[]; t=0.
    for a,b in tune: u=(16+at+a)*s+late+bias*(sig>0)+float(r.normal(0,sig)); ev+=[(u,1,b),(u+.09,0,b)]
    for u,v,b in sorted(ev): n=max(0,round((u-t)*1500)); c.run(n/1500); t+=n/1500; c.btn(b,v)
    end=tune[-1][0]; loop=16 if end<16 else 32 if end<32 else 64; c.run((16+at+loop+(32 if loop<64 else 64)-.3)*s-t); o=onsets(c,loop*s); got=sorted((round(x/s-.3)%loop,d) for d in o for x in o[d]); return got==sorted((a%loop,b) for a,b in tune),got
LINE=[T3,T2,T1,T2,T3,T3,T3]; LAMB=[(i,b) for i,b in enumerate(LINE+[None,T2,T2,T2,None,T3,T4,T4]) if b is not None]; r=np.random.default_rng(5)
g=play(r,[(4*i,b) for i,b in enumerate(LINE)],ME); check("a tune, one tap for each beat: two bars",g[0],g[1])
g=play(r,[(4*i,b) for i,b in LAMB],ME); check("a longer tune: four bars",g[0],g[1]); g=play(r,[(2*i,b) for i,b in LAMB],ME); check("the longer tune, two taps for each beat: two bars",g[0],g[1])
g=play(r,[(4*i,b) for i,b in enumerate(LINE)],ME,at=12); check("it can start anywhere in the bar",g[0],g[1]); g=play(r,[(0,T1),(4,T2),(6,T1),(8,T1),(12,T2)],DR,at=8); check("a beat can start in the middle of the bar",g[0],g[1])
g=play(r,[(0,T3),(16,T2),(32,T1),(48,T2)],ME); check("one note for each bar",g[0],g[1])
v=sum(play(r,[(4*i,b) for i,b in LAMB],ME,.025)[0] for _ in range(20)); check("each tap up to 50 ms wrong: the tune is right",v>=19,v); v=sum(play(r,[(2*i,b) for i,b in enumerate(LINE)],ME,.04)[0] for _ in range(40)); check("up to 80 ms wrong: right most of the time",v>=30,v)
v=sum(play(r,[(a,b) for a,b in ((0,T1),(3,T1),(4,T2),(8,T1),(11,T1),(12,T2))],DR,.012)[0] for _ in range(20)); check("a rhythm that is off the beat on purpose stays",v>=19,v)
c=easy(f=(0,0,0,.7)); you(c,ME); c.tap(PLAY); c.run(.2); to(c,15); to(c,0); hands(c,[(4*i,b) for i,b in LAMB],64); old=0; was=c.st()[16:20].tolist()
for i in range(16):                          # he goes on with other notes
    c.btn(T4,1)
    for k in range(int(4*c.s/.004)):
        c.run(.004); L=c.st()[16:20].tolist(); old+=sum(L[d]>was[d]+60 for d in range(3)); was=L
        if k==20: c.btn(T4,0)
    c.run(4*c.s-.004*int(4*c.s/.004))
check("he plays on after four bars: the old notes do not sound between his new ones",old<=1,old)
v=onsets(c,64*c.s); check("four bars are full, and he plays on: the new notes take the place of the old ones",[len(v[d]) for d in range(4)]==[0,0,0,16],{k:len(x) for k,x in v.items()})
hands(c,[(0,T1),(4,T2)],15.9); v=onsets(c,16*c.s); check("he has heard it, and taps something new: only that repeats",[len(v[d]) for d in range(4)]==[1,1,0,0],{k:len(x) for k,x in v.items()})
c.L.core_fader(3,0.); c.tap(T1); check("a tap sounds with the fader down",c.P[3,MUTE]==0); c.run(20); c.tap(T2); c.tap(PLAY); c.run(.2); c.tap(PLAY); c.run(.5); check("Play again: a player with his fader down is silent",c.P[3,MUTE]==1)

for who,name in ((BA,"bass"),(HA,"chords")):
    g=play(r,[(4*i,b) for i,b in enumerate(LINE)],who); check(f"{name}: two bars",g[0],g[1]); g=play(r,[(4*i,b) for i,b in LAMB],who); check(f"{name}: four bars",g[0],g[1]); v=sum(play(r,[(4*i,b) for i,b in LAMB],who,.025)[0] for _ in range(10)); check(f"{name}: each tap up to 50 ms wrong",v>=9,v)

# ---------- your chords: the bass and the melody follow them ----------
for st in range(4):
    T=S.STYLES[st]; k=next(i for i,q in enumerate(T['bass']) if not q[2].endswith('*')); c=easy(st<<16|k<<4,f=(.7,.7,.7,.7)); c.s=15/T['bpm']; you(c,HA); c.tap(PLAY); c.run(.2); to(c,15); to(c,0); hands(c,[(0,T1),(16,T3),(32,T2),(48,T4)],64); got=[]; roots=[]
    for b in (0,2,1,3):
        c.run(8*c.s); r0=int(c.P[1,ROOT]); roots.append((r0-T['tonic'])%12); got.append((r0-T['tonic']-T['pads'][b][0])%12==0 and (int(c.P[2,ROOT])-r0)%12==0); c.run(8*c.s)
    check(f"{T['name']}: your four chords repeat, and the bass follows",all(got) and part(c,2)==NI,got,roots); lens=(c.H[2]>=0).any(1).tolist(); check("one chord for each bar",sum(lens)==1,lens)
    band(c); c.tap(T3); check("a push on the button: he plays a ready part again",part(c,2)==0); c.run(17*c.s)
    for _ in range(NI): c.tap(T3)
    check("and your chords are still one of his parts",part(c,2)==NI)
c=easy(f=(0,0,.7,0)); you(c,HA); c.tap(PLAY); c.run(.2); to(c,15); to(c,0); x=[]
c.btn(T1,1); c.run(.05); c.btn(T1,0); c.run(15*c.s-.05); c.run(c.s); c.run(48*c.s); a=np.abs(c.run(16*c.s)).max(1); n=len(a)//16; v=[float(a[k*n:(k+1)*n].max()) for k in range(16)]; check("a chord sounds for its full bar",min(v[1:12])>.15*max(v),[round(q/max(v),2) for q in v])

sw=S.STYLES[3]; v=sum(play(r,[(a,b) for a,b in ((0,T1),(3,T1),(4,T2),(7,T1),(8,T1),(12,T2),(15,T3))],DR,.008,st=3)[0] for _ in range(10)); w=sum(play(r,[(a+(a%2)*sw['swing']*.0005,b) for a,b in ((0,T1),(3,T1),(4,T2),(7,T1),(8,T1),(12,T2),(15,T3))],DR,.008,st=3)[1]==sorted([(0,T1),(3,T1),(4,T2),(7,T1),(8,T1),(12,T2),(15,T3)]) for _ in range(10)); check("a style with swing: taps with the swing and without it get to the right steps",v>=8 and w>=9,(v,w))

# ---------- power off and on ----------
def off_on(c): c.L.core_off(); d=Core(walk=False); d.chip[:]=c.chip; d.L.core_boot(); d.s=c.s if hasattr(c,'s') else 0; return d
c=Core(); c.G[KEY]=3; c.apply(); a=(c.P.tolist(),c.G.tolist()); c.easy(1,2<<16|0x5321,(.5,.5,.5,.5)); d=off_on(c); check("it stays on after power off",page(d)==BAND and style(d)==2 and [part(d,i) for i in range(4)]==[1,2,3,5],(page(d),style(d),[part(d,i) for i in range(4)])); d.easy(0); check("with the song of the normal mode",(d.P.tolist(),d.G.tolist())==a,d.G.tolist())
c=Core(); d=off_on(c); check("and it stays off",page(d)==0); check("a person who never used it has no record of it",int(sum(np.frombuffer(c.chip[i*36:(i+1)*36].tobytes(),np.uint8)[0]==5 for i in range(56)))==0)
c=easy(f=(.7,.7,.7,.7)); c.tap(PLAY); TUNE={DR:[(0,T1),(4,T2),(6,T1),(10,T1),(12,T2)],ME:[(4*i,b) for i,b in LAMB],BA:[(2*i,b) for i,b in enumerate(LINE)],HA:[(0,T1),(16,T3)]}
for who in TUNE: you(c,who); to(c,15); to(c,0); hands(c,TUNE[who],TUNE[who][-1][0]//16*16+15.9)
c.btn(FUNC,1); c.run(.05); [c.tap(RUP) for _ in range(2)]; c.btn(FUNC,0); c.s=15/128
def each(c):                                 # what each player repeats
    o={}
    for who in TUNE: you(c,who); to(c,15); to(c,0); v=onsets(c,64*c.s); o[who]=[len(v[i]) for i in range(4)]
    return o
o=each(c); check("four players, four things that the person has tapped",o=={DR:[12,8,0,0],ME:[1,5,5,2],BA:[4,8,16,0],HA:[2,0,2,0]},o); c.tap(PLAY); you(c,HA); q=c.G.tolist(); d=off_on(c)
check("all of it comes back, and the speed",page(d)==BAND and [part(d,i) for i in range(4)]==[NI]*4 and d.G[BPM]==128,(d.G.tolist(),[part(d,i) for i in range(4)])); [d.L.core_fader(i,.7) for i in range(4)]; d.tap(PLAY,.01); v=each(d); check("with the same notes",v==o,v)
k=np.count_nonzero(d.chip!=0xFFFFFFFF); d.L.core_off(); d.L.core_off(); e=Core(walk=False); e.chip[:]=d.chip; e.L.core_boot(); check("a second power off, and the beat is still there",all(part(e,i)==NI for i in range(4)))
c=Core(); [c.L.core_save(i) for i in range(4)]; u=[int(x) for x in c.more()[2:3]]; c.easy(1,1<<16|0x1234,(.5,.5,.5,.5)); c.L.core_off()
for k in range(70): c.tap(T1); c.L.core_off()              # the pages of the chip get full many times
d=Core(walk=False); d.chip[:]=c.chip; d.L.core_boot(); check("after 70 power-offs: all songs and the easy mode are there",int(d.more()[2])==15 and page(d)==BAND and style(d)==1,(d.more()[2],page(d),style(d)))

# ---------- hands that push anything ----------
r=np.random.default_rng(int(sys.argv[1]) if len(sys.argv)>1 else 7); c=Core(); c.L.core_save(1); a=state(c); c.easy(); worst=0; pages=set(); outs=0
for k in range(12000):
    u=r.random()
    if u<.55: c.btn(int(r.integers(10)),int(r.integers(2)))
    elif u<.9: c.L.core_fader(int(r.integers(4)),float(r.choice([0,1,r.random()])))
    elif u<.93: [c.btn(b,0) for b in range(10)]
    x=c.run(float(r.random())*.12); assert np.isfinite(x).all(); worst=max(worst,float(abs(x).max()) if len(x) else 0); pages.add(page(c))
    if page(c)==0: outs=outs+1; [c.btn(b,0) for b in range(10)]; c.easy()    # Function and Play for 3 s
    assert (c.P[:,SOUND]>=0).all() and (c.P[:,SOUND]<=15).all() and (c.P[:,OCT]>0).all() and (c.P[:,OCT]<=7).all() and 0<=c.G[MASTER]<=16
[c.btn(b,0) for b in range(10)]; c.easy(0); check("12,000 random pushes later: the song is as it was",state(c)==a); check("both states",pages>={1,2},pages); print(f"random pushes: peak {worst:.2f}")
print("easy mode: passed",ok,"failed",bad); sys.exit(bad>0)
