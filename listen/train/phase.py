"""Where does the bar start? A small network. It learns from the made-up songs, and from many usual patterns of drums and bass, because real songs have more kinds of beats than the made-up ones. Adds ph_l, ph_a, ph_b and ph_c to nets.npz"""
import numpy as np, jax, jax.numpy as jnp, train_fn as F
R=np.random.default_rng(5); sig=lambda x:1/(1+np.exp(-x)); relu=lambda x: jnp.maximum(x,0)
def made_up():                               # for each song: how much of each kind of event is at each of the 16 places of the bar?
    Z=np.load('/tmp/prep.npz'); P=dict(np.load('nets.npz')); ids=Z['id']
    D=np.concatenate([np.asarray(relu(jnp.asarray(Z['D'][i:i+8192].astype(np.float32))@P['dr_a']+P['dr_b'])@P['dr_c']+P['dr_d']) for i in range(0,len(ids),8192)])
    a=Z['N'][:,1].astype(np.float32)/255; s=Z['s']; st=np.flatnonzero(s==0); pc=(np.arange(60)+21)%12; C=np.zeros((len(ids),12),np.float32); [C.__setitem__((slice(None),k),a[:,:60][:,pc==k].sum(1)) for k in range(12)]; bs=np.zeros(len(ids),np.float32); PB={k[5:]:P[k] for k in P if k.startswith('bass_')}
    @jax.jit
    def none(x):
        x=x/255.; h=relu(jax.lax.conv_general_dilated(x,PB['w'],(1,),[(24,24)],dimension_numbers=('NCH','IOH','NCH'))+PB['b'][None,:,None]+PB['pos'][None]); y=jnp.einsum('bkp,ko->bpo',h,PB['v'])+PB['pp'][None]; g=jnp.concatenate([x[:,:,a:b].max(2) for a,b in ((0,19),(19,31),(31,43),(43,88))],1); n=relu(g@PB['g']+PB['gb'])@PB['gv']+PB['gd']; return jax.nn.softmax(jnp.concatenate([y,n[:,None]],1)[:,:,1],1)[:,88]
    NN=Z['N']; N8=np.concatenate([np.concatenate([NN[p:e],F.longer(NN[p:e],None)],1) for p,e in zip(st,[*st[1:],len(ids)])])
    for i in range(0,len(ids),1024): bs[i:i+1024]=1-np.asarray(none(jnp.asarray(N8[i:i+1024],jnp.float32)))
    X,V=[],[]
    for i,p in enumerate(st):
        e=st[i+1] if i+1<len(st) else len(ids); n=e-p; c=np.concatenate([np.zeros((1,12)),np.cumsum(C[p:e],0)]); w=np.arange(n); A=c[w]-c[np.maximum(0,w-8)]; B=c[np.minimum(n,w+8)]-c[w]; no=np.where((A*A).sum(1)*(B*B).sum(1)>1e-6,1-(A*B).sum(1)/np.sqrt((A*A).sum(1)*(B*B).sum(1)+1e-12),0)
        ev=np.stack([sig(D[p:e,0]),sig(D[p:e,1]),sig(D[p:e,2]),no,bs[p:e]]); X.append(np.stack([ev[:,w%16==k].mean(1) for k in range(16)],1)); V.append(ids[p]%11==5)
    return np.array(X,np.float32),np.array(V)
def pattern():                               # one usual song: how often is there a kick, a snare, a hat, new notes, a bass note at each place of the bar?
    K,S,H,N,B=np.zeros((5,16)); kind=R.choice(['four','rock','half','double','break','latin','ballad'],p=[.27,.3,.06,.1,.17,.04,.06]); ok=[0]
    def some(v,l,p,lo=.15,hi=1.): 
        for k in l:
            if R.random()<p: v[k]=max(v[k],R.uniform(lo,hi))
    if kind=='four': K[[0,4,8,12]]=R.uniform(.85,1,4); some(K,[2,3,6,7,10,11,14,15],.12); (R.random()<.93) and S.__setitem__([4,12],R.uniform(.7,1,2)); some(H,[2,6,10,14],.8,.6)
    elif kind=='rock': K[0]=R.uniform(.85,1); some(K,[8],.75,.5); some(K,[2,3,6,7,9,10,11,14,15],.22); S[[4,12]]=R.uniform(.85,1,2); some(S,[7,9,14,15],.08,.1,.4)
    elif kind=='half': K[0]=R.uniform(.85,1); some(K,[2,3,6,7,10,11,14],.3); S[8]=R.uniform(.85,1); some(S,[15,7],.1,.1,.5)
    elif kind=='double': K[[0,8]]=R.uniform(.8,1,2); some(K,[3,5,11,13,1,9,7,15],.3); S[[2,6,10,14]]=R.uniform(.7,1,4); ok=[0,8]
    elif kind=='break': K[0]=R.uniform(.85,1); some(K,[10],.7,.5); some(K,[2,3,6,7,8,11,14],.33); S[[4,12]]=R.uniform(.8,1,2); some(S,[7,9,15],.4,.2,.8)
    elif kind=='latin': K[[0,4,8,12]]=R.uniform(.7,1,4); S[[3,6,11,14]]=R.uniform(.6,1,4); ok=[0,8]
    else: K[0]=R.uniform(.6,1); some(K,[8,6,10],.5); S[[4,12]]=R.uniform(.3,1,2); some(S,[4,12],.5)
    g=R.choice(4,p=[.45,.3,.2,.05]); H=np.maximum(H,[np.where(np.arange(16)%2==0,1,0),np.ones(16),np.where(np.arange(16)%4==0,1,0),np.zeros(16)][g]*R.uniform(.4,1)*np.where(np.arange(16)%2==1,R.uniform(.2,1),1)*R.uniform(.7,1,16)); 
    # new notes, with changes that come an eighth note or a sixteenth note early
    N[0]=1; some(N,[8],.6,.2,.9); some(N,[4,12],.2,.05,.3); early=R.choice([0,0,0,0,1,2]); N=np.roll(N,-early)*(.8 if early else 1)+(N*.5 if early else 0); blur=np.array([R.uniform(.1,.5),R.uniform(.3,.8),1,R.uniform(.3,.8),R.uniform(.1,.5)]); N=sum(np.roll(N,k-2)*blur[k] for k in range(5)); N=N*R.uniform(.02,.1)+R.uniform(.002,.015)+R.uniform(0,.006,16); (R.random()<.2) and N.__setitem__(slice(None),R.uniform(.005,.015,16))
    b=R.choice(6); B=[np.where(np.arange(16)%2==0,.8,.1),K*R.uniform(.7,1),np.where(np.arange(16)%4==2,.8,.15),np.eye(16)[0]*.9+np.eye(16)[8]*.6*R.random(),np.where(np.arange(16)%4==0,.9,.2),R.uniform(.1,.7,16)][b].copy(); B[0]=max(B[0],R.uniform(.5,1)) if R.random()<.8 else B[0]; B=B*R.uniform(.6,1)+R.uniform(0,.15,16)
    # what the page hears wrong: a snare as a kick, a kick as a snare, and more
    k0,s0=K.copy(),S.copy(); K=np.maximum(K,s0*R.choice([0,R.uniform(0,.95)])); S=np.maximum(S,k0*R.choice([0,R.uniform(0,.45)])); H=np.maximum(H,.5*R.random()*np.maximum(k0,s0)); p=R.uniform(.35,1); K,S,H=[np.clip(v*p*R.uniform(.7,1.05)+R.uniform(0,.12)*R.random(16),0,1) for v in (K,S,H)]
    return np.stack([K,S,H,N,B]).astype(np.float32),ok
def rows(X): X=np.asarray(X,np.float32).reshape(-1,5,16); m=X.mean(2,keepdims=True); d=X.std(2,keepdims=True); return (X-m)/(d+np.array([.06,.06,.06,.004,.06],np.float32)[None,:,None])
def turns(X): return np.stack([np.roll(X,-p,2) for p in range(16)],1)      # songs x 16 starts x 5 x 16
X,V=made_up(); print('made-up songs',X.shape); T=np.zeros((len(X),16)); T[:,0]=1; P=[pattern() for _ in range(6000)]; PX=np.stack([p[0] for p in P]); PT=np.array([[k in p[1] for k in range(16)] for p in P],float)
A=np.concatenate([np.repeat(X[~V],5,0),PX[:5000]]); AT=np.concatenate([np.repeat(T[~V],5,0),PT[:5000]]); A=jnp.asarray(turns(rows(A)).reshape(-1,16,80)); AT=jnp.asarray(AT/AT.sum(1,keepdims=True))
H=16; key=jax.random.PRNGKey(1); k1,k2=jax.random.split(key); w={'a':jax.random.normal(k1,(80,H))*.1,'b':jnp.zeros(H),'c':jax.random.normal(k2,(H,))*.3,'l':jnp.zeros(80)}
score=lambda w,x: x@w['l']+relu(x@w['a']+w['b'])@w['c']; loss=lambda w,x,t: -jnp.mean(jnp.sum(t*jax.nn.log_softmax(score(w,x),1),1))+3e-4*sum(jnp.sum(v**2) for v in w.values())
@jax.jit
def step(w,m,v,i,x,t): l,g=jax.value_and_grad(loss)(w,x,t); m=jax.tree.map(lambda a,b:.9*a+.1*b,m,g); v=jax.tree.map(lambda a,b:.999*a+.001*b*b,v,g); return jax.tree.map(lambda p,a,b:p-.003*(a/(1-.9**i))/(jnp.sqrt(b/(1-.999**i))+1e-8),w,m,v),m,v,l
m=jax.tree.map(jnp.zeros_like,w); v=jax.tree.map(jnp.zeros_like,w)
for i in range(1,6001): j=R.integers(0,len(A),512); w,m,v,l=step(w,m,v,i,A[j],AT[j])
def test(name,X,T): s=np.asarray(score(w,jnp.asarray(turns(rows(X)).reshape(-1,16,80)))); r=s.argmax(1); good=T[np.arange(len(r)),r]>0; half=T[np.arange(len(r)),(r+8)%16]>0; print(f'{name:22s} right {good.mean():.3f}, half a bar away {np.mean(half&~good):.3f}, other {np.mean(~half&~good):.3f}'); return s
print('loss %.3f'%float(l)); test('made-up songs, new',X[V],T[V]); test('patterns, new',PX[5000:],PT[5000:])
P=dict(np.load('nets.npz')); P.pop('phase',None); P.update({'ph_'+k:np.asarray(v,np.float32) for k,v in w.items()}); np.savez('nets.npz',**P)
