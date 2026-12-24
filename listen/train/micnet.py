"""The small network that hears where a syllable starts: 21 looks at the sound, 10 ms apart, then 48 and 24 cells. python3 micnet.py feats1,feats2 testfeats out.npz"""
import numpy as np, json, sys, os, time
import jax, jax.numpy as jnp
C=10; NF=18
def load(f):
    F=np.fromfile(f+'.f32',np.float32).reshape(-1,NF); P=np.fromfile(f+'.p32',np.float32); I=json.load(open(f+'.json')); y=np.zeros(len(P),np.float32); w=np.ones(len(P),np.float32); act=np.zeros(len(P),np.float32); ok=np.zeros(len(P),bool); st=[]
    for q in I:
        a,n=q['at'],q['n']; t=np.arange(n)*.01+.032; ok[a+C:a+n-C]=True
        for s,e in zip(q['times'],q['ends']): act[a:a+n][(t>=s)&(t<e)]=1
        for s in q['times']: d=np.abs(t-s-.008); y[a:a+n][d<=.0155]=1; w[a:a+n][(d>.0155)&(d<.042)]=0
        st.append((a,n))
    return F,P,y,w,act,np.flatnonzero(ok),I
def batch(F,P,ix):
    k=ix[:,None]+np.arange(-C,C+1)[None]; f=F[k]; p=P[k]; c=P[ix][:,None]; d=np.where((p>0)&(c>0),np.clip(p-c,-4,4)/4,0).astype(np.float32); return np.concatenate([f.reshape(len(ix),-1),d],1)
def init(key,s): ks=jax.random.split(key,len(s)-1); return [(jax.random.normal(k,(a,b))*np.sqrt(2/a),jnp.zeros(b)) for k,a,b in zip(ks,s,s[1:])]
def net(W,x):
    for i,(w,b) in enumerate(W): x=x@w+b; x=jax.nn.relu(x) if i<len(W)-1 else x
    return x
def loss(W,x,y,w,a):
    o=net(W,x); l=jnp.maximum(o,0)-o*jnp.stack([y,a],1)+jnp.log1p(jnp.exp(-jnp.abs(o))); return (l[:,0]*w*(1+2.5*y)).mean()+.3*l[:,1].mean()+2e-6*sum((q[0]**2).sum() for q in W)
@jax.jit
def step(W,m,v,t,x,y,w,a,lr):
    l,g=jax.value_and_grad(loss)(W,x,y,w,a); m=jax.tree.map(lambda m,g:.9*m+.1*g,m,g); v=jax.tree.map(lambda v,g:.999*v+.001*g*g,v,g); W=jax.tree.map(lambda W,m,v:W-lr*(m/(1-.9**t))/(jnp.sqrt(v/(1-.999**t))+1e-8),W,m,v); return W,m,v,l
def peaks(o,I,P):                            # starts are found if a peak is less than 50 ms away
    hit=tot=ex=0
    for th in (0.,):
        for q in I:
            a,n=q['at'],q['n']; x=o[a:a+n]; k=[i for i in range(C,n-C) if x[i]>th and x[i]==x[max(0,i-4):i+5].max()]; t=np.array(k)*.01+.032-.008; used=set()
            for s in q['times']:
                tot+=1; d=[(abs(v-s),j) for j,v in enumerate(t) if j not in used and abs(v-s)<.05]
                if d: used.add(min(d)[1]); hit+=1
            ex+=len(k)-len(used)
    return hit/tot,ex/tot
if __name__=='__main__':
    D=[load(f) for f in sys.argv[1].split(',')]; T=load(sys.argv[2]); r=np.random.default_rng(1); n=[len(d[5]) for d in D]; print('frames',n,'test',len(T[5]),flush=True); H=[int(v) for v in os.environ.get('H','48,24').split(',')]
    W=init(jax.random.PRNGKey(0),[NF*(2*C+1)+2*C+1,*H,2]); m=jax.tree.map(jnp.zeros_like,W); v=jax.tree.map(jnp.zeros_like,W); N=int(os.environ.get('STEPS','9000')); t0=time.time(); avg=0
    for t in range(1,N+1):
        d=D[int(r.choice(len(D),p=np.array(n)/sum(n)))]; ix=d[5][r.integers(len(d[5]),size=3000)]; x=batch(d[0],d[1],ix)
        # other microphones: each band a little louder or softer
        g=np.repeat(r.normal(0,.05,(len(ix),1,16)),2*C+1,1); x[:,:NF*(2*C+1)].reshape(len(ix),2*C+1,NF)[:,:,:16]+=g.astype(np.float32); lr=2e-3*min(1,t/200)*.5*(1+np.cos(np.pi*t/N))+1e-5; W,m,v,l=step(W,m,v,t,jnp.asarray(x),d[2][ix],d[3][ix],d[4][ix],lr); avg+=float(l) if t%50==0 else 0
        if t%1500==0 or t==N:
            o=np.concatenate([np.asarray(net(W,jnp.asarray(batch(T[0],T[1],np.clip(np.arange(i,min(i+20000,len(T[1]))),C,len(T[1])-C-1))))) for i in range(0,len(T[1]),20000)]); h=[peaks(o[:,0]-th,T[6],T[1]) for th in (-1,0,1)]; print(t,f'{time.time()-t0:.0f} s','loss',round(avg/30,4),'starts found, extra at three limits',' '.join(f'{a:.3f}/{b:.3f}' for a,b in h),'voice right',round(float(((o[:,1]>0)==(T[4]>0))[T[5]].mean()),3),flush=True); avg=0
    np.savez(sys.argv[3],**{f'{k}{i}':np.asarray(q) for i,p in enumerate(W) for k,q in zip('wb',p)})
