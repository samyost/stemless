import sys; sys.path.insert(0,'test'); from page import *
INIT="""(()=>{const c=AudioNode.prototype.connect; AudioNode.prototype.connect=function(d,...a){ if(d instanceof AudioDestinationNode&&!window.__an){const an=window.__an=this.context.createAnalyser(); an.fftSize=8192; c.call(this,an);} return c.call(this,d,...a)};})()"""
def main(w=390,h=700,dark=False,tag="b"):
    with sync_playwright() as pw:
        b=pw.chromium.launch(args=["--autoplay-policy=user-gesture-required"]); c=b.new_context(viewport=dict(width=w,height=h),device_scale_factor=2,has_touch=True,is_mobile=True,color_scheme="dark" if dark else "light"); c.add_init_script(INIT); p=c.new_page(); errs=[]
        p.on("console",lambda m:errs.append(m.text) if m.type in("error","warning") and "ERR_" not in m.text else None); p.on("pageerror",lambda e:errs.append("uncaught "+str(e)))
        p.goto(URL,wait_until="domcontentloaded"); p.wait_for_timeout(500); cdp=c.new_cdp_session(p)
        box=lambda s:(lambda r:(r['x']+r['width']/2,r['y']+r['height']/2))(p.locator(s).bounding_box())
        pts={}
        def fire(t): cdp.send("Input.dispatchTouchEvent",dict(type=t,touchPoints=[dict(x=x,y=y,id=i) for i,(x,y) in pts.items()]))
        def dn(i,s): pts[i]=box(s); fire("touchStart"); p.wait_for_timeout(40)
        def mv(i,dy,n=12):
            for _ in range(n): x,y=pts[i]; pts[i]=(x,y+dy/n); fire("touchMove"); p.wait_for_timeout(16)
        def up(i): x,y=pts.pop(i); cdp.send("Input.dispatchTouchEvent",dict(type="touchEnd",touchPoints=[dict(x=x,y=y,id=i)])); p.wait_for_timeout(60)
        T=lambda n:f'[data-b="{n}"]'
        txt=lambda s:p.locator(s).inner_text()
        rms=lambda:p.evaluate("()=>{const a=window.__an;if(!a)return -1;const f=new Float32Array(8192);a.getFloatTimeDomainData(f);let s=0;for(const v of f)s+=v*v;return Math.sqrt(s/8192)}")
        dn(1,T(4)); p.wait_for_timeout(60); up(1); p.wait_for_timeout(1200); print("sound level after Play: %.3f"%rms(), "| tip:",txt("#tip span"))
        dn(1,T(1)); dn(2,"#fader2"); mv(2,60); p.wait_for_timeout(250); print("hold 2, fader 2 down:",txt("#root")+txt("#qual"),"|",txt("#sub"),"|",[txt(f".lane:nth-child({i}) .lab").replace("\n"," ") for i in(1,2,3,4)],"|",txt("#lv").replace("\n"," "),"|",txt("#lr").replace("\n"," "),"|",txt("#lf").replace("\n"," ")); p.screenshot(path=f"/tmp/{tag}1.png")
        up(2); up(1); p.wait_for_timeout(200); print("released: labels",[txt(f".lane:nth-child({i}) .lab").replace("\n"," ") for i in(1,2,3,4)],"word",txt(".lane:nth-child(2) .trk small"),"| tip:",txt("#tip span"))
        dn(1,T(2)); dn(2,T(8)); up(2); p.wait_for_timeout(150); print("rocker down on 3:",txt("#sub"),"| tip:",txt("#tip span")); dn(2,T(8)); up(2); p.wait_for_timeout(150); print("again:",txt("#sub"),"| tip:",txt("#tip span")); dn(2,T(5)); up(2); p.wait_for_timeout(500); print("Function on 3:",txt("#sub"),"| tip:",txt("#tip span")); p.screenshot(path=f"/tmp/{tag}2.png"); up(1)
        dn(1,T(5)); dn(2,T(4)); up(2); p.wait_for_timeout(300); p.screenshot(path=f"/tmp/{tag}3.png"); print("Function + Play:",txt("#sub"),"|",txt("#lp").replace("\n"," "),"| tip:",txt("#tip span")); dn(2,T(0)); up(2); p.wait_for_timeout(200); print("Function + track 1:",txt(".lane:nth-child(1) .trk small")); dn(2,"#fader1"); mv(2,-60); print("Function + fader 1:",txt(".lane:nth-child(1) .lab").replace("\n"," ")); up(2); up(1)
        dn(1,T(3)); p.wait_for_timeout(40); up(1); p.wait_for_timeout(200); print("tap 4:",txt(".lane:nth-child(4) .trk small"),"class",p.locator(".lane:nth-child(4)").get_attribute("class")); p.wait_for_timeout(300)
        p.locator("#blind").tap(); p.wait_for_timeout(300); p.screenshot(path=f"/tmp/{tag}4.png"); p.locator("#blind").tap()
        p.locator("#open").tap(); p.wait_for_timeout(400); p.screenshot(path=f"/tmp/{tag}5.png"); print("guide width",p.evaluate("()=>[document.documentElement.scrollWidth,innerWidth,document.getElementById('guide').scrollWidth]"))
        p.locator('[data-s="1"]').tap(); p.wait_for_timeout(1500); p.screenshot(path=f"/tmp/{tag}6.png"); print("start 2:",txt("#root")+txt("#qual"),"level %.3f"%rms(),"tip hidden",p.locator("#tip").is_hidden())
        print("errors",errs); b.close()
if __name__=="__main__": main()
