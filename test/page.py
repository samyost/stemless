import sys, json, time, threading, http.server, functools, os
from playwright.sync_api import sync_playwright
os.environ.setdefault("NO_PROXY","127.0.0.1,localhost")
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(s,*a): pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(H,directory=os.path.join(os.path.dirname(os.path.abspath(__file__)),os.environ.get('PAGES','../web')))); threading.Thread(target=srv.serve_forever,daemon=True).start()
URL=f"http://127.0.0.1:{srv.server_address[1]}/index.html"
PROBE="""() => { const R=self.AudioWorkletNode; }"""
def open_page(pw,w=390,h=700,dark=False,mobile=True):
    b=pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required","--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream"])
    c=b.new_context(viewport=dict(width=w,height=h),device_scale_factor=2,has_touch=mobile,is_mobile=mobile,color_scheme="dark" if dark else "light"); p=c.new_page(); errs=[]
    p.on("console",lambda m:errs.append(m.text) if m.type in("error","warning") and "ERR_" not in m.text else None); p.on("pageerror",lambda e:errs.append("uncaught "+str(e)))
    p.goto(URL,wait_until="domcontentloaded"); p.wait_for_timeout(700); p.evaluate("()=>{if(document.body.classList.contains('few'))document.querySelector('#kinds [data-k=\"1\"]').click()}"); return b,p,errs
if __name__=="__main__":
    with sync_playwright() as pw:
        b,p,errs=open_page(pw); p.screenshot(path="/tmp/a1.png")
        p.locator('[data-b="4"]').tap(); p.wait_for_timeout(1700); p.screenshot(path="/tmp/a2.png")
        print("errors",errs); b.close()
