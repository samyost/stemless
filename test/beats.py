"""People tap beats with timing errors: does the loop have the beat that they meant? 16ths must stay 16ths, and rolls and triplets must become 32nds and triplets."""
import sys; sys.path.insert(0,'test'); from h import *
K,S,H,C_=0,1,2,3
PT=(0,1/3,.5,2/3)
def place(p,sw=0): s,k=p>>2,p&3; return s+((s&1)*sw if k==0 else .5+.5*sw if k==2 else PT[k])
def notes(txt):                              # "K0 S4 H2.5": drum and step; .3 and .6 are thirds, .5 is a half
    o=[]
    for w in txt.split(): s,_,k=w[1:].partition('.'); o.append((int(s)*4+{'':0,'3':1,'5':2,'6':3}[k],'KSHC'.index(w[0])))
    return sorted(o)
def every(d,a,b,q):                          # drum d on each place of the grid q (places in one quarter note), from step a to step b
    return [(p+16*n,d) for n in range(40) for p in q if a*4<=p+16*n<b*4]
G16,G32,G8T,G16T,G8=(0,4,8,12),(0,2,4,6,8,10,12,14),(0,5,11),(0,3,5,8,11,13),(0,8)
base=notes("K0 S4 K8 K10 S12")
rock=lambda n:[(p+64*b,d) for b in range(n) for p,d in base]
SETS={
 "16ths":[rock(2)+every(H,0,32,G8),rock(1)+every(H,0,16,G16),notes("K0 K3 S4 K7 K10 S12 K13 H2 H6 H14"),notes("K0 K6 S4 S12 S15 K9 H8")+[(p+64,d) for p,d in notes("K0 K6 S4 S12 S13 S14 S15")],notes("K0 S4 K8 S12"),notes("K0 S3 K6 S10 K12 S14 S15 K1")],
 "32nds":[rock(1)+every(H,12,16,G32),notes("K0 S4 K8 S12")+every(S,14,16,G32)+every(H,0,12,G8),notes("K0 S4 K8 S12 H2 H6 H10 H14 H14.5 H15 H15.5"),[(p,d) for i,(p,_) in enumerate(every(K,0,4,G32)) for d in [(K,S)[i%2]]]+notes("K4 S8 K12")],
 "triplets":[every(H,0,16,G8T)+notes("K0 S4 K8 S12"),every(H,0,32,G8T)+notes("K0 S8 K16 S24"),notes("K0 S4 K8 S12")+every(H,8,12,G16T)+every(H,0,8,G8),notes("K0 S4 K8")+every(S,12,16,G16T)]}
def perform(plan,bpm,sd,off,r,swing=0,lead=.35):
    plan=sorted(set(plan)); c=Core(); c.load([[9,2,0,0,500,0,0,1,0,0,1,800]]*4,[bpm,int(swing*2000),0,0,0,13,0]); st=15/bpm; c.tap(PLAY,.01); c.btn(FUNC,1); c.run(.03); c.btn(FUNC,0); c.run(.02); c.tap(RUP,.02)
    while c.st()[1]!=15: c.run(.002)
    while c.st()[1]!=0: c.run(.0007)
    c.run(16*st-.12); t=-.12; hum={}; ev=[]                              # a bar to listen; the taps begin at the next one. Two drums at the same place come from two fingers, a little apart
    for p,d in plan: hum.setdefault(p,r.normal(0,sd)); ev.append((place(p,swing)*st+off+hum[p]+r.normal(0,.004),d))
    ev.sort(); q=[]; last={}
    for x,d in ev:
        if d in last and x-last[d]<.034: x=last[d]+.034
        last[d]=x; q.append((x,1,d)); q.append((x+.022,0,d))
    for x,v,d in sorted(q):
        w=x-t
        if w>0: n=round(w*48000/32); c.L.core_block; c.run(n*32/48000); t+=n*32/48000
        c.btn(d,v)
    end=16*np.ceil((plan[-1][0]+1)/64)*st; c.run(max(0,end+off+r.normal(0,.03)-t)); c.tap(PLAY,.02)
    o={}; ch=int(np.argmax(c.P[:,SOUND]==8)); L=c.loops().get((ch,2)) or (0,[])
    for a,v in L[1]:
        for d in range(4):
            if v>>d&1: o[(int(a)*4+(int(v)>>4&3),d)]=1
    return L[0]==int(end/st+.5),set(o),set((p,d) for p,d in plan)
if __name__=="__main__":
    N=int(sys.argv[1]) if len(sys.argv)>1 else 6; r=np.random.default_rng(4); bad=[]
    for bpm in (84,100,116,130,150):
        for name,plans in SETS.items():
            row=[]
            for sd in (.008,.014,.020):
                hit=tot=exact=n=0
                for plan in plans:
                    for _ in range(N):
                        ln,got,want=perform(plan,bpm,sd,r.uniform(-.02,.03),r); n+=1; exact+=ln and got==want; hit+=len(got&want); tot+=len(want|got)
                row.append(f"{100*exact/n:4.0f} % beats, {100*hit/tot:5.1f} % hits")
                if (name=="16ths" and sd<.02 and exact<n*.97) or (name!="16ths" and sd<.01 and bpm<120 and hit<tot*.88): bad.append((bpm,name,sd))
            print(f"{bpm:4d} BPM  {name:9s} timing error 8, 14, 20 ms: "+"  |  ".join(row),flush=True)
    print("beats from simulated people:","all good" if not bad else bad); sys.exit(bool(bad))
