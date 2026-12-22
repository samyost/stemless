import sys; sys.path.insert(0,'test'); from h import *
E=list(range(12)); r=np.random.default_rng(int(sys.argv[1]) if len(sys.argv)>1 else 5)
def rand(c):
    hi=[11,6,11,12,1000,7,2,1,4,2,1,1000]
    for ch in range(4):
        for i in E: c.P[ch,i]=int(r.integers(0,hi[i]+1))
        c.P[ch,OCT]=int(r.integers(1,7)); c.P[ch,DIR]=int(r.choice([-1,1])); c.own[ch]=int(r.integers(1,65536))
    c.G[:]=[int(r.integers(60,181)),int(r.integers(1001)),int(r.integers(1001)),int(r.integers(1001)),int(r.integers(-12,13)),13,int(r.integers(2))]; c.apply()
state=lambda c:(c.P.copy().tolist(),[int(v) for i,v in enumerate(c.G) if i!=5],c.own.tolist())
io=lambda c:np.ctypeslib.as_array(ct.cast(c.L.core_io(),ct.POINTER(ct.c_int16)),(65,)).copy()
def songs(c): 
    c.L.core_io.restype=ct.c_void_p; out=[]
    for n in range(4): u=c.L.core_slot_get(n); a=io(c); out.append(tuple(np.r_[a[:53],a[54:55],a[61:65]].tolist()) if u else None)     # not the volume, not the loop numbers
    return out
def boot(chip): d=Core(); d.chip[:]=chip; d.L.core_boot(); return d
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
    n=int(r.integers(4)); rand(c); before=want[n]; left=int(r.integers(1,260)) if r.random()<.75 else -1; c.L.core_cut(left)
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
