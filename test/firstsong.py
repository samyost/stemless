"""The first song is in three places: core.c, the page, and starts.json. Are they the same? And is it loud enough, without clicks, at a load that the SP-1 can do?"""
import sys, json, re, subprocess; sys.path.insert(0,'test'); from h import *
name,p,g,x=json.load(open('test/starts.json'))[0]; html=open('web/index.html').read(); a=html.index('const STARTS = ['); b=html.index('\n];',a)+3
page=json.loads(subprocess.run(['node','-e',html[a:b]+';console.log(JSON.stringify(STARTS))'],capture_output=True,text=True,check=True).stdout); c=Core(walk=False); m=[int(v)&65535 for v in c.M]; n=20+sum(m[16:20]); seeds=[int(v) for v in c.more()[11:15]]
ok=[("page",page[0]==[name,p,g,x]),("the other songs of the page",[q[:3]+[(q[3:] or [{}])[0].get('m')] for q in page[1:]]==[q[:3]+[(q[3:] or [{}])[0].get('m')] for q in json.load(open('test/starts.json'))[1:]]),("core",c.P.tolist()==p and c.G.tolist()==g and m[:n]==x['m'] and c.own.tolist()==x['r'] and seeds==x['s'])]
bar=16*15/g[0]; c.tap(PLAY,.01); y=c.run(bar*8); load=[]
for _ in range(600): c.L.core_block(512); s=c.st(); load.append((286+49.6*s[15]+21.4*s[6]+34.6*s[7])/13.333)
z=c.run(bar*8); ok+=[("loudness",-16<lufs(y)<-13),("no clicks",np.abs(np.diff(y,axis=0)).max()<.25),("never too loud",abs(y).max()<.9),("load",max(load)<75)]
print(f"{name}: {lufs(y):.1f} LUFS, peak {abs(y).max():.2f}, SP-1 load {np.mean(load):.0f} % (at most {max(load):.0f} %)"); bad=[k for k,v in ok if not v]; print("first song:","all good" if not bad else bad); sys.exit(bool(bad))
