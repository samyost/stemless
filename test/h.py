import ctypes as ct, numpy as np, shutil, tempfile, os
from scipy.signal import lfilter
T1,T2,T3,T4,PLAY,FUNC,VDN,VUP,RDN,RUP=range(10)
ROOT,OCT,CHORD,RHY,TONE,SOUND,MODE,DIR,SHAPE,RTYPE,MUTE,VOL=range(12)
BPM,SWING,ECHO,SPACE,KEY,MASTER,TURN=range(7)
WALK=([[9,2,0,6,520,0,0,1,0,0,0,800],[9,3,10,0,480,5,0,1,0,0,0,620],[0,4,6,11,430,1,1,1,0,0,0,640],[4,5,7,5,500,3,2,1,0,2,0,560]],[100,160,420,450,0,13,0])
SND=["Bass","Pluck","Keys","Glass","Organ","Strings","Brass","Chip","Drums"]
class Core:
    def __init__(s,sr=48000,walk=True):      # walk: the song that these tests know, not the first song of the firmware
        f=tempfile.NamedTemporaryFile(suffix='.so',delete=False).name; shutil.copy(os.path.join(os.path.dirname(__file__),'core.so'),f)
        L=s.L=ct.CDLL(f); os.unlink(f); s.sr=sr
        for n in('core_params','core_globals','core_state'): getattr(L,n).restype=ct.POINTER(ct.c_int32)
        L.core_hist.restype=ct.POINTER(ct.c_int8)
        L.core_more.restype=ct.POINTER(ct.c_int32); L.core_own.restype=ct.POINTER(ct.c_uint16); L.core_chip.restype=L.core_chip_all.restype=ct.POINTER(ct.c_uint32); L.core_late.argtypes=[ct.c_float]
        for n in('core_left','core_right','core_faders'): getattr(L,n).restype=ct.POINTER(ct.c_float)
        L.core_init.argtypes=[ct.c_float]; L.core_fader.argtypes=[ct.c_int,ct.c_float]
        L.core_init(sr); s.P=np.ctypeslib.as_array(L.core_params(),(4,12)); s.G=np.ctypeslib.as_array(L.core_globals(),(7,))
        L.core_moves.restype=ct.POINTER(ct.c_int16); s.M=np.ctypeslib.as_array(L.core_moves(),(198,))   # 16 lengths, 4 counts, 178 changes
        s.H=np.ctypeslib.as_array(L.core_hist(),(4,16,4)); s.l=np.ctypeslib.as_array(L.core_left(),(1024,)); s.r=np.ctypeslib.as_array(L.core_right(),(1024,)); s.F=np.ctypeslib.as_array(L.core_faders(),(4,)); s.own=np.ctypeslib.as_array(L.core_own(),(4,)); s.chip=np.ctypeslib.as_array(L.core_chip_all(),((L.core_chip_pages()+8)*1024,)); s.log=np.ctypeslib.as_array(L.core_chip(),(2048,))   # chip: all pages; log: the part that versions before 0.11 used for songs without parts
        if walk: s.load(*WALK)
    def st(s): return np.ctypeslib.as_array(s.L.core_state(),(24,)).copy()
    def more(s): return np.ctypeslib.as_array(s.L.core_more(),(24,)).copy()
    def btn(s,b,d): s.L.core_button(b,d)
    def fad(s,f,p,n=8):
        a=float(s.F[f])
        for i in range(1,n+1): s.L.core_fader(f,a+(p-a)*i/n); s.run(.004)
    def tap(s,b,t=.08): s.btn(b,1); x=s.run(t); s.btn(b,0); return x
    def run(s,sec):
        out=[]; n=int(round(sec*s.sr/32)); 
        while n>0:
            m=min(n,32); s.L.core_block(m*32); out.append(np.stack([s.l[:m*32],s.r[:m*32]],1).copy()); n-=m
        return np.concatenate(out) if out else np.zeros((0,2),np.float32)
    def apply(s): s.L.core_apply()
    def easy(s,on=1,parts=-1,faders=None):   # the easy mode
        s.L.core_easy(on,parts)
        if faders is not None: [s.L.core_fader(i,float(v)) for i,v in enumerate(faders)]
        return s
    def load(s,p,g,m=None,own=(0,0,0,0),seed=None):
        s.P[:]=p; s.G[:]=g; s.M[:]=0; s.own[:]=own; s.F[:]=[q[VOL]/1000 for q in p]
        if m is not None: s.M[:len(m)]=np.array(m,np.int64).astype(np.uint16).astype(np.int16)
        s.apply()
        if seed is not None: [s.L.core_seed(c,int(v)) for c,v in enumerate(seed)]
    def loops(s):                            # {(channel, lane): (length, [(step, value), ...])}
        o={}; i=20
        for c in range(4):
            for e in s.M[i:i+s.M[16+c]].astype(int)&65535: o.setdefault((c,e>>7&3),[]).append((e>>9,e&127))
            i+=s.M[16+c]
        return {k:(int(s.M[k[0]*4+k[1]]),v) for k,v in o.items()}
def lufs(x,sr=48000):
    y=x
    for b,a in (([1.53512485958697,-2.69169618940638,1.19839281085285],[1,-1.69065929318241,0.73248077421585]),([1,-2,1],[1,-1.99004745483398,0.99007225036621])): y=lfilter(b,a,y,axis=0)
    p=(y**2).mean(0).sum(); return -0.691+10*np.log10(p+1e-12)
def cent(x,sr=48000):
    X=np.abs(np.fft.rfft(x.mean(1)*np.hanning(len(x))))**2; f=np.fft.rfftfreq(len(x),1/sr); return (f*X).sum()/X.sum()
