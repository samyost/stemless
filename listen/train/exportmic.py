"""writes the small network of the microphone into ../../web/ear.js: python3 exportmic.py net.npz"""
import numpy as np, base64, sys, os, re
d=np.load(sys.argv[1]); o=[]
for i in range(3):
    w,b=d[f'w{i}'],d[f'b{i}']; k=float(np.abs(w).max()/127); o.append('['+f'{k:.6g}, [{w.shape[0]}, {w.shape[1]}], \''+base64.b64encode(np.clip(np.round(w/k),-127,127).astype(np.int8).tobytes()).decode()+"', ["+', '.join(f'{v:.4g}' for v in b)+']]')
p=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','web','ear.js'); s=open(p).read(); a=s.index('  const NET = ['); z=s.index('];\n',a)+3; s=s[:a]+'  const NET = ['+',\n    '.join(o)+'];\n'+s[z:]; open(p,'w').write(s); print(len(s))
