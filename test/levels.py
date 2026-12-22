import sys; sys.path.insert(0,'test'); from h import *
print("sound      block-chord LUFS  arp LUFS  peak  centroid  tone0/tone1 centroid")
for s in range(8):
    r=[]
    for mode,rhy in((0,8),(1,8)):
        c=Core(); c.P[:,MUTE]=1; c.P[1]=[0,3 if s!=0 else 2,7,rhy,500,s,mode,1,0,0,0,800]; c.G[:]=[100,0,0,0,0,16,0]; c.apply(); c.tap(PLAY); x=c.run(4.8); r.append((lufs(x),abs(x).max(),cent(x)))
    ce=[]
    for t in(0,1000):
        c=Core(); c.P[:,MUTE]=1; c.P[1]=[0,3 if s!=0 else 2,7,8,t,s,1,1,0,0,0,800]; c.G[:]=[100,0,0,0,0,16,0]; c.apply(); c.tap(PLAY); x=c.run(2.4); ce.append((cent(x),lufs(x)))
    print(f"{SND[s]:9s} {r[0][0]:12.1f} {r[1][0]:12.1f} {r[0][1]:8.2f} {r[0][2]:8.0f}   {ce[0][0]:.0f} ({ce[0][1]:.1f}) / {ce[1][0]:.0f} ({ce[1][1]:.1f})")
c=Core(); c.tap(PLAY); x=c.run(20); print("default patch: LUFS %.1f peak %.2f DC %.5f nan %s L/R %.2f %.2f centroid %.0f"%(lufs(x),abs(x).max(),x.mean(),np.isnan(x).any(),x[:,0].std(),x[:,1].std(),cent(x)))
