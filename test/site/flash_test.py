"""The page loads the firmware into a copy of the updater. Its bytes must be the same as those of flash_firmware.py, which people use with real SP-1s. Only the chosen mode and options are different from the file in docs/."""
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
AT = FW.index(b'SL-WISH1') + 8; ok('one place for the choice in the file', FW.count(b'SL-WISH1') == 1 and AT % 4 == 0 and not any(FW[AT:AT + 8])); numbers = []
def chosen(img, *want):                      # the file of the page: the same as in docs/, with a number and the choice. want: the mode, the loudest volume, when it turns off
    if len(img) != len(FW) or img[:AT] + bytes(5) + img[AT + 5:] != FW: return 'another file'
    numbers.append(img[AT] | img[AT + 1] << 8); return (tuple(img[AT + 2:AT + 5]) == (want or (0, 0, 0)) and 1 <= numbers[-1] <= 511) or tuple(img[AT:AT + 5])
# ---- the page
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(s, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start(); URL = 'file://' + TOP + '/stemless-sp1.html' if 'one' in sys.argv else f'http://127.0.0.1:{srv.server_address[1]}/index.html'; ONE = 'one' in sys.argv
MOCK = r"""(() => { const hex = b => [...b].map(x => x.toString(16).padStart(2, '0')).join(''), un = h => Uint8Array.from(h.match(/../g) || [], x => parseInt(x, 16));
  class Port extends EventTarget { constructor(i) { super(); this.i = i; this.opens = 0; } getInfo() { return this.i; }
    async open(o) { if (window.openFails) throw new DOMException('Failed to open serial port.', 'NetworkError'); this.opens++; this.baud = o.baudRate; const me = this; this.readable = new ReadableStream({ start(c) { me.c = c; }, cancel() {} }); this.writable = new WritableStream({ async write(b) { const r = await window.toDevice(hex(b)); if (r === 'gone') { me.readable = null; try { me.c.error(new DOMException('The device has been lost.', 'NetworkError')); } catch (e) {} throw new DOMException('The device has been lost.', 'NetworkError'); } if (r) me.c.enqueue(un(r)); } }); }
    async setSignals(s) { this.sig = s; } async close() { this.closed = true; this.readable = this.writable = null; } }
  window.asked = []; const s = new EventTarget(); s.getPorts = async () => window.known || []; s.requestPort = async o => { window.asked.push(o.filters[0]); if (window.cancel) throw new DOMException('No port selected by the user.', 'NotFoundError'); return window.port = new Port(o.filters[0]); }; Object.defineProperty(Navigator.prototype, 'serial', { get: () => s, configurable: true }); window.MockPort = Port; })();"""
# an Android phone has no serial ports: the page sends the same bytes with WebUSB
PHONE = 'android' in sys.argv
if PHONE: MOCK += r"""
(() => { const hex = b => [...new Uint8Array(b.buffer || b, b.byteOffset || 0, b.byteLength)].map(x => x.toString(16).padStart(2, '0')).join(''), un = h => Uint8Array.from(h.match(/../g) || [], x => parseInt(x, 16)); window.usbLog = [];
  const make = f => { let q = [], wake = () => {}, gone = false; return { vendorId: f.vendorId, productId: f.productId, opened: false, configuration: null, async open() { if (window.openFails) throw new DOMException('Access denied.', 'SecurityError'); this.opened = true; q = []; },
    async selectConfiguration(n) { usbLog.push('configuration ' + n); this.configuration = { interfaces: [{ interfaceNumber: 0, alternates: [{ interfaceClass: 2, endpoints: [{ type: 'interrupt', direction: 'in', endpointNumber: 1 }] }] }, { interfaceNumber: 1, alternates: [{ interfaceClass: 10, endpoints: [{ type: 'bulk', direction: 'out', endpointNumber: 2 }, { type: 'bulk', direction: 'in', endpointNumber: 2 }] }] }] }; },
    async claimInterface(n) { if (window.keeps) throw new DOMException("Failed to execute 'claimInterface' on 'USBDevice': Unable to claim interface.", 'NetworkError'); if (!this.configuration) throw new DOMException('no configuration', 'InvalidStateError'); usbLog.push('claim ' + n); }, async controlTransferOut(s, d) { usbLog.push(['control', s.requestType, s.recipient, s.request, s.value, s.index, d ? hex(d) : ''].join(' ')); return { status: 'ok' }; },
    async transferOut(e, b) { if (!this.opened || gone) throw new DOMException('The device was disconnected.', 'NotFoundError'); if (e !== 2) throw new Error('endpoint ' + e); const r = await window.toDevice(hex(b)); if (r === 'gone') { gone = true; wake(); throw new DOMException('The device was disconnected.', 'NotFoundError'); } if (r) for (let i = 0; i < r.length; i += 128) q.push(un(r.slice(i, i + 128))); wake(); return { status: 'ok', bytesWritten: b.byteLength }; },
    async transferIn(e, n) { if (e !== 2) throw new Error('endpoint ' + e); while (!q.length) { if (gone) throw new DOMException('The device was disconnected.', 'NotFoundError'); if (!this.opened) throw new DOMException('The transfer was cancelled.', 'AbortError'); await new Promise(r => { wake = r; }); } const u = q.shift(); return { status: 'ok', data: new DataView(u.buffer) }; },
    async clearHalt() {}, async close() { this.opened = false; this.configuration = null; window.closed_ = true; wake(); } }; };
  window.asked = []; const s = new EventTarget(); s.getDevices = async () => []; s.requestDevice = async o => { window.asked.push(o.filters[0]); if (window.cancel) throw new DOMException('No device selected.', 'NotFoundError'); return make(o.filters[0]); };
  Object.defineProperty(Navigator.prototype, 'usb', { get: () => s, configurable: true }); Object.defineProperty(Navigator.prototype, 'userAgent', { get: () => 'Mozilla/5.0 (Linux; Android 16) AppleWebKit/537.36 Chrome/143 Mobile Safari/537.36', configurable: true }); })();"""
dev = {'u': None}
def to_device(h):
    try: return dev['u'].write(bytes.fromhex(h)).hex()
    except IOError: return 'gone'
with sync_playwright() as pw:
    b = pw.chromium.launch(); c = b.new_context(viewport=dict(width=412, height=860), device_scale_factor=2, has_touch=True, is_mobile=True) if PHONE else b.new_context(viewport=dict(width=1360, height=900)); c.add_init_script(MOCK); p = c.new_page(); errs = []; p.on('pageerror', lambda e: errs.append(str(e))); p.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'ERR_' not in m.text else None); p.expose_function('toDevice', to_device); p.goto(URL); p.wait_for_timeout(500)
    said = lambda: p.locator('#uSaid').inner_text().replace('\u2060', '')
    if PHONE: p.locator('#open').tap(); p.wait_for_timeout(500); ok('the steps are for a phone', 'connect the SP-1 to this phone' in p.locator('#uSteps').text_content().replace('\u2060', ''))
    p.locator('#uLoad summary').click(); p.screenshot(path='/tmp/s1.png'); ok('the button waits for the check mark', p.locator('#uFlash').is_disabled()); p.locator('#uYes').check()
    def go(u, wait='turns on by itself|starts it now|nothing is broken|did not|do step', ms=20000): dev['u'] = u; p.evaluate("document.getElementById('uSaid').textContent = ''"); p.locator('#uFlash').click(); p.wait_for_function(f"() => /{wait}/.test(document.getElementById('uSaid').textContent)", timeout=ms); p.wait_for_timeout(150); return said()
    u = Updater(); t0 = time.time(); dev['u'] = u; p.locator('#uFlash').click(); p.wait_for_timeout(2500); p.screenshot(path='/tmp/s2.png'); mid = said(); p.wait_for_function("() => /turns on by itself|nothing/.test(document.getElementById('uSaid').textContent)", timeout=30000); t1 = time.time() - t0
    ok('the page loads the firmware', said().startswith('ready. the SP-1 turns on by itself.') and chosen(u.image()) is True and not u.bad and u.restarted, (said(), u.bad[:4], f'{t1:.1f} s', numbers)); ok('it shows how far it is', 'of the firmware is on the SP-1 now' in mid, mid)
    ref = Updater(); open('/tmp/chosen.bin', 'wb').write(u.image())
    with contextlib.redirect_stdout(io.StringIO()): FF.flash_firmware('x', '/tmp/chosen.bin')
    n = len(ref.log); ok('its bytes are the same as those of the reference program, and then one packet for the restart', u.log[:n] == ref.log and uncobs(u.log[n:-1])[2] == 0x50, (len(u.log), n)); ok('it asks for the updater, not for another device', p.evaluate('window.asked[0]') == ({'vendorId': 0x2367, 'productId': 0x1701} if PHONE else {'usbVendorId': 0x2367, 'usbProductId': 0x1701})); ok('115200 baud, both signals on, closed at the end', p.evaluate('[usbLog.slice(0, 5), window.closed_]') == [['configuration 1', 'claim 0', 'claim 1', 'control class interface 32 0 0 00c20100000008', 'control class interface 34 3 0 '], True] if PHONE else p.evaluate('[port.baud, port.sig, port.closed]') == [115200, {'dataTerminalReady': True, 'requestToSend': True}, True], p.evaluate('window.usbLog?.slice(0, 5)'))
    p.screenshot(path='/tmp/s3.png'); p.evaluate('window.cancel = true'); x = go(Updater()); ok('nothing chosen', 'did not choose' in x, x); p.evaluate('window.cancel = false')
    if not PHONE: p.evaluate('window.openFails = true'); x = go(Updater(), 'cannot open'); ok('port in use', 'close all other programs' in x, x); p.evaluate('window.openFails = false')
    class Mute(Updater):
        def write(s, b): return b''
    x = go(Mute()); ok('no answer', 'does not answer' in x, x); x = go(Updater(status=(10, 5, 10))); ok('the SP-1 is on, not in its updater', 'not in its updater' in x, x)
    v = Updater(die_at=200); x = go(v); ok('cable out in the middle', 'connection ended' in x or 'lost' in x or 'cannot open' in x, x); x = go(Updater(refuse=0x46)); ok('no space made', 'did not make space' in x, x); x = go(Updater(refuse=0x48)); ok('not accepted', 'did not accept' in x, x)
    u = Updater(); x = go(u); ok('after all that, a new try works', x.startswith('ready.') and chosen(u.image()) is True, x); ok('each file has another number', len(set(numbers)) == len(numbers), numbers)
    if not ONE: p.route('**/stemless-sp1.bin', lambda r: r.fulfill(body=FW[:50000])); u = Updater(); x = go(u, 'does not fit|turns on'); ok('a damaged download, or the file of another version, never goes to the SP-1', 'does not fit this page' in x and not u.log, x); p.unroute('**/stemless-sp1.bin')
    # the choice: the menu of the modes, from the steps
    kind = lambda: p.locator('#uKind').text_content().replace('\u2060', ''); pick = lambda *q: (p.locator('#uPick').click(), p.wait_for_timeout(250), [(p.locator(f'#kinds {x}').click(), p.wait_for_timeout(120)) for x in q], p.keyboard.press('Escape'), p.wait_for_timeout(100)); ok('the page says what the SP-1 gets', kind() == 'your SP-1 gets the simple mode.', kind())
    pick('[data-k="2"]', '[data-o="1"][data-v="1"]', '[data-o="2"][data-v="2"]'); ok('another choice', kind() == 'your SP-1 gets the band mode. its loudest volume is medium, and it plays forever without a touch.' and p.locator('#kinds').is_hidden(), kind()); u = Updater(); x = go(u); ok('it is in the firmware', x.startswith('ready.') and chosen(u.image(), 2, 1, 2) is True and not u.bad, (x, chosen(u.image(), 2, 1, 2)))
    pick('[data-k="1"]', '[data-o="1"][data-v="2"]', '[data-o="2"][data-v="1"]'); ok('and one more', kind() == 'your SP-1 gets the full mode. its loudest volume is low, and it turns off after 30 minutes without a touch.', kind())
    with p.expect_download() as dl: p.locator('#uSave').click()
    ok('download the firmware file: with the choice', chosen(open(dl.value.path(), 'rb').read(), 1, 2, 1) is True and dl.value.suggested_filename == 'stemless-sp1.bin', dl.value.suggested_filename); p.reload(); p.wait_for_timeout(600); ok('the page remembers the choice', kind().startswith('your SP-1 gets the full mode.'), kind())
    if PHONE: p.locator('#open').tap(); p.wait_for_timeout(400)
    p.locator('#uLoad summary').click(); p.locator('#uYes').check(); pick('[data-k="0"]', '[data-o="1"][data-v="0"]', '[data-o="2"][data-v="0"]'); ok('and back', kind() == 'your SP-1 gets the simple mode.', kind())
    open('/tmp/other.bin', 'wb').write(FW[:160001]); p.locator('#uFile').set_input_files('/tmp/other.bin'); p.wait_for_timeout(200); ok('a file of your own', 'other.bin is ready.' in said(), said()); u = Updater(); x = go(u); ok('loads too, as it is', u.image() == FW[:160001] and not u.bad and kind() == 'this file has its own settings.' and p.locator('#uPick').is_hidden(), (x, kind())); open('/tmp/bad.bin', 'wb').write(os.urandom(60000)); p.locator('#uFile').set_input_files('/tmp/bad.bin'); p.wait_for_timeout(200); ok('but not a file that is something else', 'not an SP-1 firmware' in said(), said())
    if PHONE:   # a phone that keeps the SP-1 for itself: the second way is the list of serial ports
        p.reload(); p.wait_for_timeout(500); p.locator('#open').tap(); p.wait_for_timeout(400); p.locator('#uLoad summary').click(); p.locator('#uYes').check(); p.evaluate('window.keeps = true'); u = Updater(); x = go(u, 'another way'); ok('the phone keeps the SP-1: the page has a second way', x == 'this phone keeps the SP-1 for itself. push the button again, and the page tries another way.' and not u.log, x)
        x = go(u); ok('and this one loads the firmware', x.startswith('ready.') and chosen(u.image()) is True and not u.bad and p.evaluate('window.asked.at(-1)') == {'usbVendorId': 0x2367, 'usbProductId': 0x1701}, (x, p.evaluate('window.asked')))
        p.reload(); p.wait_for_timeout(500); p.locator('#open').tap(); p.wait_for_timeout(400); p.locator('#uLoad summary').click(); p.locator('#uYes').check(); u = Updater(); x = go(u); ok('the page remembers the way that worked', x.startswith('ready.') and chosen(u.image()) is True and 'usbVendorId' in p.evaluate('window.asked[0]'), p.evaluate('window.asked')); p.evaluate('window.cancel = true'); x = go(Updater(), 'computer'); ok('an empty list there: the phone cannot do it', x == 'you did not choose an SP-1. if the list was empty, this phone cannot do it. use chrome or edge on a computer.', x); p.evaluate('window.cancel = false'); u = Updater(); x = go(u); ok('then the first way is there again', x.startswith('ready.') and chosen(u.image()) is True and 'vendorId' in p.evaluate('window.asked.at(-1)'), p.evaluate('window.asked'))
    ok('no errors in the page', not errs, errs[:4]); b.close()
print('RESULT', 'all good' if not bad else bad)
