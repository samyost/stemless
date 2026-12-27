# scnet.onnx -> split.bin: the same numbers, in the order in which split.c needs them, and the int8 matrices in groups of 4 x 4
import onnx, numpy as np, sys, struct
from onnx import numpy_helper
EXACT='exact' in sys.argv; m=onnx.load(sys.argv[1]); g=m.graph; ini={t.name:numpy_helper.to_array(t) for t in g.initializer}; out=[]; log=[]
cast={}; q={}
for n in g.node:
    if n.op_type=='Cast' and n.input[0] in ini: cast[n.output[0]]=ini[n.input[0]]
    elif n.op_type=='Mul' and n.input[0] in cast and n.input[1] in ini: q[n.output[0]]=(cast[n.input[0]],ini[n.input[1]].astype(np.float32))
def weight(name):                      # float, and if it is int8 with one scale for each output: (int8, scale)
    if name in ini: return ini[name].astype(np.float32),None
    if name in cast: return cast[name].astype(np.float32),None
    a,s=q[name]; return a.astype(np.float32)*s,(a,s)
def fl(a): out.append(np.ascontiguousarray(a,np.float32).tobytes())
def pad4(k): return (k+3)//4*4
def mat(W,what,s=None):                # W: outputs x inputs, float. int8 with one scale for each output; s: the scale that these numbers had already in the file
    M,K=W.shape; assert M%4==0 and K%4==0,(what,W.shape); s=np.abs(W).max(1)/127. if s is None else np.broadcast_to(np.asarray(s,np.float32).ravel(),(M,)).copy(); s[s==0]=1e-9; a=np.rint(W/s[:,None]); assert np.abs(a).max()<=127,(what,np.abs(a).max())
    e=np.sqrt(((a*s[:,None]-W)**2).sum()/((W**2).sum()+1e-30)); a=a.astype(np.int8)
    b=a.reshape(M//4,4,K//4,4).transpose(0,2,1,3); fl(s); out.append(np.ascontiguousarray(b).tobytes()); log.append((what,M,K,'error %.0f dB'%(20*np.log10(e+1e-9))))
def fine(W,what):                      # 15 bits: two matrices
    s=np.abs(W).max(1)/126.; s[s==0]=1e-9; A=np.rint(W/s[:,None]); mat(A*s[:,None],what,s); mat(W-A*s[:,None],what+' fine',s/250.)
def bias(name,M): b=ini[name].astype(np.float32).ravel() if name in ini else cast[name].astype(np.float32).ravel(); assert b.size==M; fl(b)
nodes=list(g.node); prod={o:n for n in nodes for o in n.output}
def f32(i): return i in ini and ini[i].dtype in(np.float32,np.float16)
count={}
for n in nodes:
    if n.op_type in('Mul','Add') and any(i in ini and ini[i].ndim>=3 and ini[i].size>1 for i in n.input) and n.output[0] not in q:     # the two rows of numbers of a group norm
        a=[ini[i] for i in n.input if i in ini][0]; fl(a.ravel()); log.append((n.op_type,a.size))
    elif n.op_type=='Conv':
        W,I=weight(n.input[1]); z=I[1] if I else None; at={a.name:onnx.helper.get_attribute_value(a) for a in n.attribute}
        if W.ndim==3:
            if at['group']>1: C=W.shape[0]; fl(W[:,0,:].T); bias(n.input[2],C); log.append(('depth',C))   # 3 x C
            elif W.shape[2]==1: M,K,k=W.shape; fine(W[:,:,0],'conv1d 1'); bias(n.input[2],M)
            else: M,K,k=W.shape; mat(W.transpose(0,2,1).reshape(M,k*K),'conv1d %d'%k,z); bias(n.input[2],M)
        else:
            M,K,kf,kt=W.shape
            if K==4: fl(W[:,:,:,0].transpose(2,1,0)); bias(n.input[2],M); log.append(('first',M,kf))   # kf x 4 x M, float
            elif kt==3:
                src=n.input[0]
                two=prod[src].op_type=='Tile'; z=None if two and not EXACT else z; H=[W[:,:K//2],W[:,K//2:]] if two and EXACT else [W[:,:K//2]+W[:,K//2:]] if two else [W]; K=K//2 if two else K   # the input is there two times
                if I is None:                                         # the last one needs 15 bits: two matrices
                    W=W[:,:K]+W[:,K:] if two else W; w=W.reshape(M,-1); c=np.abs(w).max(1)/126.; A=np.rint(W/c[:,None,None,None])*c[:,None,None,None]
                    for f in range(kf): mat(A[:,:,f,:].transpose(0,2,1).reshape(M,3*K),'conv 3x3 row %d, 15 bits'%f,c)
                    for f in range(kf): mat((W-A)[:,:,f,:].transpose(0,2,1).reshape(M,3*K),'conv 3x3 row %d, fine'%f,c/250.)
                else:
                  for W in H:
                    for f in range(kf): mat(W[:,:,f,:].transpose(0,2,1).reshape(M,3*K),'conv 3x3 row %d'%f,z)
                bias(n.input[2],M)
            else:
                for f in range(kf): mat(W[:,:,f,0],'down %d of %d'%(f,kf),z)
                bias(n.input[2],M)
    elif n.op_type=='ConvTranspose':
        W,I=weight(n.input[1]); z=I[1] if I else None; K,M,kf,_=W.shape
        for f in range(kf): (mat(W[:,:,f,0].T,'up %d of %d'%(f,kf),z) if z is not None else fine(W[:,:,f,0].T,'up %d of %d'%(f,kf)))
        bias(n.input[2],M)
    elif n.op_type=='LSTM':
        W,I=weight(n.input[1]); R,J=weight(n.input[2]); B=ini[n.input[3]].astype(np.float32) if n.input[3] in ini else cast[n.input[3]].astype(np.float32); H=W.shape[1]//4
        for d in range(2): mat(W[d],'lstm in',I[1][d]); mat(R[d],'lstm back',J[1][d]); fl(B[d,:4*H]+B[d,4*H:])
    elif n.op_type=='MatMul' and n.input[1] in q:
        W,I=weight(n.input[1]); K,M=W.shape; mat(W.T[:,:K//2],'line, forward',I[1]); mat(W.T[:,K//2:],'line, back',I[1])
        add=[x for x in nodes if x.op_type=='Add' and n.output[0] in x.input][0]; b=[i for i in add.input if i!=n.output[0]][0]; bias(b,M)
d=b''.join(out); open(sys.argv[2],'wb').write(d); print(len(d),'bytes')
for l in log: count[l[:3]]=count.get(l[:3],0)+1
if len(sys.argv)>3:
    for l in log: print(l)
