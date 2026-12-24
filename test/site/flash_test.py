"""The page loads the firmware into a copy of the updater. Its bytes must be the same as those of flash_firmware.py, which people use with real SP-1s."""
import sys, types, os, time, io, contextlib, threading, http.server, functools
from playwright.sync_api import sync_playwright
from boot import *
os.environ.setdefault('NO_PROXY', '127.0.0.1,localhost'); TOP = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../..')); ROOT = TOP + '/docs'; FW = open(ROOT + '/stemless-sp1.bin', 'rb').read(); bad = []
def ok(n, c, i=''): print(('ok   ' if c else 'BAD  ') + n + (f'   [{i}]' if i != '' or not c else ''), flush=True); c or bad.append(n)
# ---- the reference program with a false serial port
ref = Updater()
class Ser:
    def __init__(s, *a, **k): s.q = b''
    def write(s, b): s.q += ref.write(bytes(b))
    in_waiting = property(lambda s: len(s.q))
    def read(s, n): r, s.q = s.q[:n], s.q[n:]; return r
    def reset_input_buffer(s): s.q = b''
    def close(s): pass
m = types.ModuleType('serial'); m.Serial = Ser; t = types.ModuleType('serial.tools'); lp = types.ModuleType('serial.tools.list_ports'); lp.comports = lambda: []; m.tools = t; t.list_ports = lp; sys.modules.update({'serial': m, 'serial.tools': t, 'serial.tools.list_ports': lp})
sys.path.insert(0, REF + '/humperdink13/te-stemplayer/firmware'); import flash_firmware as FF
with contextlib.redirect_stdout(io.StringIO()): r = FF.flash_firmware('x', ROOT + '/stemless-sp1.bin')
ok('the reference program loads the file into the copy of the updater', r and ref.image() == FW and not ref.bad, ref.bad)
# ---- the page
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(s, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start(); URL = 'file://' + TOP + '/stemless-sp1.html' if 'one' in sys.argv else f'http://127.0.0.1:{srv.server_address[1]}/index.html'; ONE = 'one' in sys.argv
MOCK = r"""(() => { const hex = b => [...b].map(x => x.toString(16).padStart(2, '0')).join(''), un = h => Uint8Array.from(h.match(/../g) || [], x => parseInt(x, 16));
  class Port extends EventTarget { constructor(i) { super(); this.i = i; this.opens = 0; } getInfo() { return this.i; }
    async open(o) { if (window.openFails) throw new DOMException('Failed to open serial port.', 'NetworkError'); this.opens++; this.baud = o.baudRate; const me = this; this.readable = new ReadableStream({ start(c) { me.c = c; }, cancel() {} }); this.writable = new WritableStream({ async write(b) { const r = await window.toDevice(hex(b)); if (r === 'gone') { me.readable = null; try { me.c.error(new DOMException('The device has been lost.', 'NetworkError')); } catch (e) {} throw new DOMException('The device has been lost.', 'NetworkError'); } if (r) me.c.enqueue(un(r)); } }); }
    async setSignals(s) { this.sig = s; } async close() { this.closed = true; this.readable = this.writable = null; } }
  window.asked = []; const s = new EventTarget(); s.getPorts = async () => window.known || []; s.requestPort = async o => { window.asked.push(o.filters[0]); if (window.cancel) throw new DOMException('No port selected by the user.', 'NotFoundError'); return window.port = new Port(o.filters[0]); }; Object.defineProperty(Navigator.prototype, 'serial', { get: () => s, configurable: true }); window.MockPort = Port; })();"""
dev = {'u': None}
def to_device(h):
    try: return dev['u'].write(bytes.fromhex(h)).hex()
    except IOError: return 'gone'
with sync_playwright() as pw:
    b = pw.chromium.launch(); c = b.new_context(viewport=dict(width=1360, height=900)); c.add_init_script(MOCK); p = c.new_page(); errs = []; p.on('pageerror', lambda e: errs.append(str(e))); p.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'ERR_' not in m.text else None); p.expose_function('toDevice', to_device); p.goto(URL); p.wait_for_timeout(500)
    said = lambda: p.locator('#uSaid').inner_text().replace('\u2060', '')
    p.locator('#uLoad summary').click(); p.screenshot(path='/tmp/s1.png'); ok('the button waits for the check mark', p.locator('#uFlash').is_disabled()); p.locator('#uYes').check()
    def go(u, wait='now, and the|Nothing is broken|did not|do step', ms=20000): dev['u'] = u; p.evaluate("document.getElementById('uSaid').textContent = ''"); p.locator('#uFlash').click(); p.wait_for_function(f"() => /{wait}/.test(document.getElementById('uSaid').textContent)", timeout=ms); p.wait_for_timeout(150); return said()
    u = Updater(); t0 = time.time(); dev['u'] = u; p.locator('#uFlash').click(); p.wait_for_timeout(2500); p.screenshot(path='/tmp/s2.png'); mid = said(); p.wait_for_function("() => /now, and the|Nothing/.test(document.getElementById('uSaid').textContent)", timeout=30000); t1 = time.time() - t0
    ok('the page loads the firmware', said().startswith('The firmware is on the SP-1 now, and the SP-1 turns on by itself.') and u.image() == FW and not u.bad and u.restarted, (said(), u.bad[:4], f'{t1:.1f} s')); ok('it shows how far it is', 'writes the firmware' in mid, mid)
    n = len(ref.log); ok('its bytes are the same as those of the reference program, and then one packet for the restart', u.log[:n] == ref.log and uncobs(u.log[n:-1])[2] == 0x50, (len(u.log), n)); ok('it asks for the updater, not for another device', p.evaluate('window.asked[0]') == {'usbVendorId': 0x2367, 'usbProductId': 0x1701}); ok('115200 baud, both signals on, closed at the end', p.evaluate('[port.baud, port.sig, port.closed]') == [115200, {'dataTerminalReady': True, 'requestToSend': True}, True])
    p.screenshot(path='/tmp/s3.png'); p.evaluate('window.cancel = true'); x = go(Updater()); ok('nothing chosen', 'did not choose' in x, x); p.evaluate('window.cancel = false; window.openFails = true'); x = go(Updater(), 'cannot open'); ok('port in use', 'Close all other programs' in x, x); p.evaluate('window.openFails = false')
    class Mute(Updater):
        def write(s, b): return b''
    x = go(Mute()); ok('no answer', 'does not answer' in x, x); x = go(Updater(status=(10, 5, 10))); ok('the SP-1 is on, not in its updater', 'not in its updater' in x, x)
    v = Updater(die_at=200); x = go(v); ok('cable out in the middle', 'connection ended' in x or 'lost' in x or 'cannot open' in x, x); x = go(Updater(refuse=0x46)); ok('no space made', 'did not make space' in x, x); x = go(Updater(refuse=0x48)); ok('not accepted', 'did not accept' in x, x)
    u = Updater(); x = go(u); ok('after all that, a new try works', x.startswith('The firmware is on the SP-1 now') and u.image() == FW, x)
    if not ONE: p.route('**/stemless-sp1.bin', lambda r: r.fulfill(body=FW[:50000])); u = Updater(); x = go(u, 'did not arrive|now, and the'); ok('a damaged download never goes to the SP-1', 'did not arrive correctly' in x and not u.log, x); p.unroute('**/stemless-sp1.bin')
    else:
        with p.expect_download() as dl: p.locator('#uSave').click()
        ok('download the firmware file', open(dl.value.path(), 'rb').read() == FW and dl.value.suggested_filename == 'stemless-sp1.bin', dl.value.suggested_filename)
    open('/tmp/other.bin', 'wb').write(FW[:160001]); p.locator('#uFile').set_input_files('/tmp/other.bin'); p.wait_for_timeout(200); ok('a file of your own', 'The file other.bin is ready.' in said(), said()); u = Updater(); x = go(u); ok('loads too', u.image() == FW[:160001] and not u.bad, x); open('/tmp/bad.bin', 'wb').write(os.urandom(60000)); p.locator('#uFile').set_input_files('/tmp/bad.bin'); p.wait_for_timeout(200); ok('but not a file that is something else', 'not an SP-1 firmware' in said(), said())
    ok('no errors in the page', not errs, errs[:4]); b.close()
print('RESULT', 'all good' if not bad else bad)
