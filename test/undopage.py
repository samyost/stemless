import sys; sys.path.insert(0,'test'); from page import *
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"]); c=b.new_context(viewport=dict(width=390,height=700),device_scale_factor=2,has_touch=True,is_mobile=True); p=c.new_page(); errs=[]; p.on("pageerror",lambda e:errs.append(str(e))); p.goto(URL); p.wait_for_timeout(600)
    t=lambda s:p.locator(s).inner_text().replace("\n"," "); T=lambda n:p.locator(f'[data-b="{n}"]'); w=p.wait_for_timeout
    T(4).tap(); w(600); p.locator("#lock").tap(); T(5).tap(); w(200); print("Function held:",t("#lv")); T(6).tap(); w(200); print("nothing yet:",t("#sub")); T(5).tap(); w(100)
    r=T(9); r.tap(); w(110); r.tap(); w(300); print("shuffle:",t("#sub")); T(2).tap(); w(100); T(7).tap(); w(200); T(2).tap(); w(100)
    T(5).tap(); w(150); T(6).tap(); w(250); print("undo 1:",t("#sub"),"|",t("#lv")); T(6).tap(); w(250); print("undo 2:",t("#sub"),"|",t("#lv")); p.screenshot(path="/tmp/undo.png"); T(7).tap(); w(250); print("redo:",t("#sub"),"|",t("#lv")); T(5).tap(); w(100)
    p.locator("#open").tap(); w(300); p.locator('[data-s="3"]').tap(); w(400); print("new start:",t("#lanes")[:60]); T(5).tap(); w(150); T(6).tap(); w(300); print("undo of it:",t("#sub")); T(5).tap(); w(150); print("back:",t("#lanes")[:60]); print("errors",errs); b.close()
