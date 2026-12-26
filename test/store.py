import sys; sys.path.insert(0,'test'); from h import *
E=list(range(12)); r=np.random.default_rng(int(sys.argv[1]) if len(sys.argv)>1 else 5)
def put_loops(c,full):
    top=(72,12,13,126); e=[]
    for ch in range(4):
        n=full-len(e) if ch==3 else int(r.integers(0,min(full-len(e),100)+1)); L=128; c.M[ch*4:ch*4+4]=0; mine=sorted((int(r.integers(L)),int(r.integers(4))) for _ in range(n)); c.M[16+ch]=n
        for st,l in mine: c.M[ch*4+l]=L; e.append(st<<9|l<<7|int(r.integers(top[l])))
    c.M[20:20+len(e)]=np.array(e,np.uint16).astype(np.int16)
def rand(c):
    hi=[11,6,11,12,1000,7,2,1,4,2,1,1000]
    for ch in range(4):
        for i in E: c.P[ch,i]=int(r.integers(0,hi[i]+1))
        c.P[ch,OCT]=int(r.integers(1,7)); c.P[ch,DIR]=int(r.choice([-1,1])); c.own[ch]=int(r.integers(1,65536))
    c.M[:]=0; full=int(r.choice([0,0,3,46,47,112,113,178]))          # loops: none, or a list that just fits, or does not fit, in one, two or three records
    if full: put_loops(c,full)
    c.G[:]=[int(r.integers(60,181)),int(r.integers(1001)),int(r.integers(1001)),int(r.integers(1001)),int(r.integers(-12,13)),13,int(r.integers(2))]; c.apply()
state=lambda c:(c.P.copy().tolist(),[int(v) for i,v in enumerate(c.G) if i!=5],c.own.tolist(),c.M.tolist())
io=lambda c:np.ctypeslib.as_array(ct.cast(c.L.core_io(),ct.POINTER(ct.c_int16)),(263,)).copy()
def songs(c): 
    c.L.core_io.restype=ct.c_void_p; out=[]
    for n in range(4): u=c.L.core_slot_get(n); a=io(c); out.append(tuple(np.r_[a[:53],a[54:55],a[61:]].tolist()) if u else None)     # not the volume, not the loop numbers
    return out
def boot(chip): d=Core(); (d.log if len(chip)==2048 else d.chip)[:]=chip; d.L.core_boot(); return d
# plain: many saves, power off and on after each one
c=Core(); want=[None]*4; ok=True
for k in range(200):
    rand(c); n=int(r.integers(4)); good=c.L.core_save(n); want[n]=songs(c)[n]; ok&=bool(good); d=boot(c.chip.copy()); ok&=songs(d)==want
    if k%7==0: c.run(3.2)             # silence: the old page is wiped
print("200 saves, power off after each: all songs correct:",ok)
# the settings at power-off
rand(c); s=state(c); c.L.core_off(); d=boot(c.chip.copy()); print("last settings come back:",state(d)==s)
# power cut in the middle of a save, or of a wipe
lost=0; torn=0; dead=0; N=2500
c=Core(); want=[None]*4
for k in range(N):
    n=int(r.integers(4)); rand(c); before=want[n]; left=int(r.integers(1,160)) if r.random()<.75 else -1; c.L.core_cut(left)
    good=c.L.core_save(n); new=songs(c)[n]
    if r.random()<.3: c.run(3.1)
    chip=c.chip.copy(); c=boot(chip); got=songs(c)
    for m in range(4):
        if m!=n and got[m]!=want[m]: lost+=1
    if good and got[n]!=new: lost+=1
    if not good and got[n] not in (before,new): lost+=1
    if not good: torn+=1
    want=got; rand(c); x=c.L.core_save(3); want[3]=songs(c)[3]
    if not x: dead+=1
    c=boot(c.chip.copy())
    if songs(c)!=want: lost+=1
print(f"{N} saves with random power cuts: {torn} were cut, songs lost or broken: {lost}, saves refused after a restart: {dead}")
# the memory of an SP-1 with version 0.5: the songs are still there, and they have no loops
import json,base64,zlib; good=0; Q=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'memory-0.5.json')))
for q in Q:
    d=boot(np.frombuffer(zlib.decompress(base64.b64decode(q['chip'])),np.uint32)); d.L.core_io.restype=ct.c_void_p; now=[io(d).tolist() if d.L.core_slot_get(n) else None for n in range(4)]
    good+=all((a is None)==(b is None) and (a is None or b[:65]==a and not any(b[65:])) for a,b in zip(q['songs'],now)) and d.P.tolist()==q['p'] and not d.M.any()
print("songs from version 0.5:",good,"of",len(Q))
# long songs
def core2(chip=None):
    c=Core(walk=chip is None); L=c.L; c.all=c.chip; L.core_io.restype=ct.c_void_p
    for n in ('core_tape','core_tape_data'): getattr(L,n).restype=ct.POINTER(ct.c_uint16)
    if chip is not None: (c.all[-8192:] if len(chip)==8192 else c.all)[:]=chip; L.core_boot(); L.core_plain(0)
    return c
def rand_tape(r,big=False):
    n=int(r.integers(1,20)); parts=[]; k=int(r.integers(1,n+1)); room=2040-2-n
    for i in range(k):
        cnt=[int(v) for v in r.integers(0,45,4)]; room-=15+sum(cnt)
        if room<0: k=i; break
        ev=[]; ln=[0]*16
        for c in range(4):
            e=sorted((int(r.integers(128)),int(r.choice([0,2,3]))) for _ in range(cnt[c])); 
            for st,l in e: ln[c*4+l]=128; ev.append(st<<9|l<<7|int(r.integers(70) if l!=2 else 64+r.integers(16)))
        parts.append([15+len(ev),0,0,0,0]+[ln[2*i]|ln[2*i+1]<<8 for i in range(8)]+[cnt[0]|cnt[1]<<8,cnt[2]|cnt[3]<<8]+ev)
    k=max(1,len(parts)); parts=parts or [[15]+[0]*14]; row=[int(v) for v in r.integers(0,k,n)]; row[0]=k-1; return [0x5354,n]+row+[v for q in parts for v in q]
def play(c,t):
    if t is None: return
    a=np.ctypeslib.as_array(c.L.core_tape(-1),(2040,)); a[:]=0; a[:len(t)]=t; assert c.L.core_tape_in(),'the test made a wrong song'
def tapes(c): return [np.ctypeslib.as_array(c.L.core_tape(n),(2040,))[:k].tolist() if (k:=c.L.core_tape_size(n)) else None for n in range(4)]
def now(c): k=c.L.core_tape_size(-1); return np.ctypeslib.as_array(c.L.core_tape_data(),(2040,))[:k].tolist() if k else None
c=core2(); want=[None]*4; tw=[None]*4; ok=True
for k in range(160):
    rand(c); t=rand_tape(r) if r.random()<.7 else None; play(c,t); n=int(r.integers(4)); ok&=bool(c.L.core_save(n)); want[n]=songs(c)[n]; tw[n]=t; ok&=tapes(c)==tw
    if k%5==0: c.run(3.2)
    d=core2(c.all.copy()); ok&=songs(d)==want and tapes(d)==tw
print('160 saves of long and short songs, power off after each: all songs correct:',ok)
ok=True
for k in range(40):
    rand(c); t=rand_tape(r) if r.random()<.7 else None; play(c,t); c.L.core_off(); d=core2(c.all.copy()); ok&=now(d)==t and songs(d)==want and tapes(d)==tw; c=d
print('the long song that played at power-off comes back:',ok)
lost=torn=0; c=core2(); want=[None]*4; tw=[None]*4; N=1500
for k in range(N):
    n=int(r.integers(4)); rand(c); t=rand_tape(r) if r.random()<.6 else None; play(c,t); b=(want[n],tw[n]); left=int(r.integers(1,1400)) if r.random()<.75 else -1; c.L.core_cut(left)
    good=c.L.core_save(n); new=(songs(c)[n],t)
    if r.random()<.3: c.run(3.3)
    c=core2(c.all.copy()); got=list(zip(songs(c),tapes(c))); old=list(zip(want,tw))
    for m in range(4):
        if m!=n and got[m]!=old[m]: lost+=1
    if got[n]!=new if good else got[n] not in (b,new): lost+=1
    torn+=not good; want=[g[0] for g in got]; tw=[g[1] for g in got]; rand(c); play(c,rand_tape(r)); x=c.L.core_save(3); want[3]=songs(c)[3]; tw[3]=now(c); c=core2(c.all.copy())
    if not x or songs(c)!=want or tapes(c)!=tw: lost+=1
print(f'{N} saves of long songs with random power cuts: {torn} were cut, songs lost or broken: {lost}')
# the memory of an SP-1 with version 0.10: four songs, also long ones, and the last settings. After a save with this version, the older version still finds its songs
good=0; Q=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'memory-0.10.json')))
for q in Q:
    old=np.frombuffer(zlib.decompress(base64.b64decode(q['chip'])),np.uint32); d=core2(old); ok=[list(x) if x else None for x in songs(d)]==q['songs'] and tapes(d)==q['tapes'] and now(d)==q['now'] and all(d.P[c][i]==q['p'][c][i] or i<5 and d.M[4*c+(0,0,1,2,3)[i]]>0 for c in range(4) for i in range(12))   # a loop moves its settings
    rand(d); play(d,None); d.L.core_save(2); w=songs(d); d.run(3.3); e=core2(d.all.copy()); ok&=songs(e)==w; f=core2(d.all[-8192:].copy()); ok&=[list(x) if x else None for x in songs(f)]==q['songs'] and tapes(f)==q['tapes']; good+=ok
print('songs from version 0.10:',good,'of',len(Q))
