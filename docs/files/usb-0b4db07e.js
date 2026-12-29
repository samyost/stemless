/* Only on the website: load the firmware into a real SP-1, show the SP-1 on the display, and keep its songs.
   The version on claude.ai does not have this file, because a page there cannot use USB. */
(() => {
'use strict';
const FW = { file: 'stemless-sp1.bin', version: '0.17.0', size: 216104, sha: 'f9249cef03f31590b226f6364dee735ada80b65e8572b653d46fb94eb7192c68' };   /* site.sh writes these */
const FORM = 'https://github.com/samyost/stemless/issues/new?template=fault.yml';
const UPDATER = { vendorId: 0x2367, productId: 0x1701 }, PLAYER = { vendorId: 0x1209, productId: 0x0004 };
const page = window.stemless, sleep = ms => new Promise(r => setTimeout(r, ms)), le32 = v => [v & 255, v >>> 8 & 255, v >>> 16 & 255, v >>> 24];

/* ---------- the cable: a serial port on a computer, or the same bytes with WebUSB on Android ---------- */
const android = /Android/.test(navigator.userAgent);
/* Most Android phones give the SP-1 to the page as a USB device. Some keep it for themselves, because it is a serial port. Then Chrome since version 148 can have it in its list of serial ports. The page tries one way after the other */
const WAYS = (android ? ['usb', 'serial'] : ['serial']).filter(w => w in navigator); let can = WAYS[0] || '';
try { const w = localStorage.getItem('stemless-way'); if (WAYS.includes(w)) can = w; } catch (e) {}
const second = () => { const w = WAYS[(WAYS.indexOf(can) + 1) % WAYS.length], is = w !== can; can = w; return is; };
class Serial {
  constructor(port) { this.port = port; }
  is(port) { return this.port === port; }
  async open() {
    await this.port.open({ baudRate: 115200, bufferSize: 16384 });
    try { await this.port.setSignals({ dataTerminalReady: true, requestToSend: true }); } catch (e) {}
    this.on = true; this.loop = this.read();
  }
  async read() {
    while (this.on && this.port.readable) {
      const r = this.reader = this.port.readable.getReader();
      try { for (;;) { const { value, done } = await r.read(); if (done) break; if (value) this.data?.(value); } }
      catch (e) { if (!this.port.readable) break; }      /* an error that is not the end, for example a full buffer: go on */
      finally { r.releaseLock(); }
    }
    if (this.on) { this.on = false; this.lost?.(); }
  }
  async send(b) { const w = this.port.writable.getWriter(); try { await w.write(b); } finally { w.releaseLock(); } }
  async close() { this.on = false; try { await this.reader?.cancel(); } catch (e) {} try { await this.loop; } catch (e) {} try { await this.port.close(); } catch (e) {} }
}
class Usb {
  constructor(dev) { this.dev = dev; }
  is(dev) { return this.dev === dev; }
  async open() {
    const d = this.dev; await d.open(); if (!d.configuration) await d.selectConfiguration(1);
    for (const f of d.configuration.interfaces) for (const a of f.alternates) { if (a.interfaceClass === 2) this.ctl = f.interfaceNumber; if (a.interfaceClass === 10) { this.io = f.interfaceNumber; for (const e of a.endpoints) if (e.type === 'bulk') this[e.direction] = e.endpointNumber; } }
    if (this.io === undefined || !this.in || !this.out) throw new Error('no serial port in this device');
    if (this.ctl !== undefined) await d.claimInterface(this.ctl);
    await d.claimInterface(this.io);
    const say = (request, value, data) => d.controlTransferOut({ requestType: 'class', recipient: 'interface', request, value, index: this.ctl ?? this.io }, data);
    await say(0x20, 0, new Uint8Array([0, 0xC2, 1, 0, 0, 0, 8])); await say(0x22, 3);
    this.on = true; this.loop = this.read();
  }
  async read() {
    while (this.on) { try { const r = await this.dev.transferIn(this.in, 512); if (r.status === 'stall') await this.dev.clearHalt('in', this.in); else if (r.data?.byteLength) this.data?.(new Uint8Array(r.data.buffer, r.data.byteOffset, r.data.byteLength)); } catch (e) { break; } }
    if (this.on) { this.on = false; this.lost?.(); }
  }
  async send(b) { const r = await this.dev.transferOut(this.out, b); if (r.status !== 'ok') throw new Error('USB: ' + r.status); }
  async close() { this.on = false; try { await this.dev.close(); } catch (e) {} }
}
const wrap = (x, way = can) => way === 'serial' ? new Serial(x) : new Usb(x), open = async l => { try { await l.open(); } catch (e) { e.opening = true; throw e; } if (WAYS.length > 1) try { localStorage.setItem('stemless-way', l instanceof Usb ? 'usb' : 'serial'); } catch (e) {} };
const choose = async id => wrap(await (can === 'serial' ? navigator.serial.requestPort({ filters: [{ usbVendorId: id.vendorId, usbProductId: id.productId }] }) : navigator.usb.requestDevice({ filters: [id] })).catch(e => { e.choosing = true; throw e; }));

/* ---------- COBS: no zero inside a frame, and a zero at its end ---------- */
function pack(d) { const o = [0]; let at = 0; for (const b of d) if (b) o.push(b); else { o[at] = o.length - at; at = o.length; o.push(0); } o[at] = o.length - at; o.push(0); return o; }
/* the same for a frame with a block of a file: after 254 bytes without a zero, a new group begins */
function packLong(d) { const o = new Uint8Array(d.length + Math.ceil(d.length / 254) + 2); let at = 0, n = 1; for (const b of d) { if (b) { o[n++] = b; if (n - at < 255) continue; } o[at] = n - at; at = n++; } o[at] = n - at; o[n++] = 0; return o.subarray(0, n); }
function unpack(d) { const o = []; for (let i = 0; i < d.length;) { const n = d[i]; for (let k = 1; k < n && i + k < d.length; k++) o.push(d[i + k]); i += n; if (n < 255 && i < d.length) o.push(0); } return o; }

/* ---------- the updater that is built into each SP-1. The same steps as solderless.engineering, rome and flash_firmware.py ----------
   It takes the firmware in packets of 240 bytes, page by page, from address 0x20000. It cannot write over itself. */
const T8 = Uint8Array.from(atob('6tSWqBIsblB/QQM9h7n7xaWb2eddYyEfMA5Mcsj2tIp0Sgg2jLLwzuHfnaMZJ2VbOwVHecP9v4GukNLsVmgqFLONz/FLdTcJJhhaZN7gopz8woC+BDp4RmlXFSuRr+3TLRNRb9XrqZe4hsT6QH48AmJcHiCapObY98mLtQ8xc01YZiQaoJ7c4s3zsY81C0l3FylrVe/Rk62CvP7AekQGOMb4uoQ+AEJ8U20vEauV1+mJt/XLcU8NMxwiYF7k2pimAT99Q/nHhbuUqujWbFIQLk5wMgy2iMr02+WnmSMdX2GfoePdZ1kbJQo0dkjyzI6w0O6skigWVGpFezkHvYPB/w=='), c => c.charCodeAt(0));
const sum = d => d.reduce((c, b) => T8[c ^ b], 0);
class Stop extends Error { constructor(m, end) { super(m); this.end = end; } }    /* end: nothing to add */
async function load(link, fw, tell) {
  let seq = 1, got = [], wake = () => {}, gone = false;
  link.data = b => { got.push(...b); wake(); }; link.lost = () => { gone = true; wake(); };
  const packet = (cmd, pay) => { const d = [0x51, seq++ & 255, cmd, pay.length, ...pay]; d.push(sum(d)); return new Uint8Array(pack(d)); };
  const send = async (cmd, pay = []) => { if (gone) throw new Stop('the connection ended. '); await link.send(packet(cmd, pay)); };
  const ask = async (cmd, pay, ms) => {
    got = []; await send(cmd, pay); const end = performance.now() + ms;
    for (;;) {
      const i = got.indexOf(0); if (i >= 0) { const d = unpack(got.slice(0, i)), n = d[3]; return d.length < 5 || d.length < 5 + n || d[4 + n] !== sum(d.slice(0, 4 + n)) ? {} : { cmd: d[2], pay: d.slice(4, 4 + n) }; }
      const left = end - performance.now(); if (left <= 0 || gone) return null; await Promise.race([new Promise(r => { wake = r; }), sleep(left)]);
    }
  };
  tell(0, 'the page looks for the updater.');
  const r = await ask(0x52, [], 3000);
  if (!r) throw new Stop('the SP-1 does not answer. ');
  if (r.cmd !== 0x53) throw new Stop('the SP-1 gives an answer that this page does not know. ');
  if (r.pay.join('') === '10510') throw new Stop('the SP-1 is on, but it is not in its updater. ');
  tell(.02, 'the SP-1 makes space for the firmware.');
  const f = await ask(0x46, [], 5000); if (f?.cmd !== 0x47) throw new Stop('the SP-1 did not make space for the firmware. ');
  const pages = Math.ceil(fw.length / 4096); let count = 0;
  for (let p = 0; p < pages; p++) for (let at = p * 4096, end = Math.min(fw.length, at + 4096); at < end; at += 240) {
    await send(0x45, [...le32(++count), ...le32(0x20000 + at), ...fw.subarray(at, Math.min(end, at + 240))]);
    tell(.05 + .87 * at / fw.length, `do not take out the cable. ${Math.round(at / fw.length * 100)}% of the firmware is on the SP-1 now.`);
    await sleep(p && at === p * 4096 ? 100 : 5);
  }
  await sleep(150); tell(.94, 'the SP-1 checks the firmware.');
  const h = await ask(0x48, le32(0x20 + pages - 1), 5000); if (h?.cmd !== 0x49) throw new Stop('the SP-1 did not accept the firmware. ');
  const n = h.pay.length >= 4 ? h.pay.slice(0, 4) : le32(count);
  const g = await ask(0x48, n, 5000); if (g?.cmd !== 0x49) throw new Stop('the SP-1 did not accept the firmware. ');
  try { await ask(0x50, [], 3000); } catch (e) {}        /* restart; most of the time there is no answer */
}
/* There is one firmware file for all modes. The page writes the chosen mode and options into it: see "wish" in firmware/src/synth.c. The number is another one each time, and the SP-1 remembers it, so a choice counts only once, and what the person changes later stays */
function wished(fw) {
  const o = fw.slice(), w = page.wish(), name = [...'SL-WISH1'].map(c => c.charCodeAt(0)); let at = 0, n = 0; while (at + 16 <= o.length && !name.every((c, i) => o[at + i] === c)) at += 4;
  if (at + 16 > o.length) throw new Stop('the page cannot write the mode into this firmware file. ');
  try { n = +localStorage.getItem('stemless-wish') || 0; } catch (e) {} n = (n || Math.floor(Math.random() * 511)) % 511 + 1; try { localStorage.setItem('stemless-wish', n); } catch (e) {}
  o.set([n & 255, n >> 8, w.kind, w.loud, w.off], at + 8); return o;
}
function look(fw) {                          /* is this a firmware for the SP-1? */
  if (fw.length < 1024 || fw.length > 0xDF000) throw new Stop('this file does not have the size of an SP-1 firmware. ');
  const v = new DataView(fw.buffer, fw.byteOffset), sp = v.getUint32(0, true), pc = v.getUint32(4, true);
  if (sp < 0x20000000 || sp > 0x20040000 || !(pc & 1) || pc < 0x20000 || pc >= 0x20000 + fw.length) throw new Stop('this file is not an SP-1 firmware. ');
  return fw;
}

/* ---------- the live link: see firmware/src/link.h ---------- */
const crc = d => { let c = 0; for (const b of d) { c ^= b; for (let i = 0; i < 8; i++) c = c & 128 ? (c << 1 ^ 7) & 255 : c << 1; } return c; };
class Player {
  constructor(link) { this.link = link; this.s = new Int32Array(173); this.parts = {}; this.notes = new Int8Array(256); this.songs = []; this.got = 0; this.tapes = {}; this.rest = []; this.text = []; this.want = new Set(); this.waits = {}; this.sets = {}; this.data = 0; }
  async start() {
    await open(this.link);
    const hello = new Promise((ok, no) => { this.hello = ok; setTimeout(() => no(new Stop('this device does not answer like an SP-1 with stemless. ')), 3000); });
    hello.catch(() => {}); this.link.data = b => this.take(b); await this.send('h'); this.name = await hello; this.places = before(this, 11) ? 4 : 16; while (this.songs.length < this.places) this.songs.push(null); return this;
  }
  get ready() { return this.got === (1 << this.places) - 1; }
  /* since version 0.11: a full song is one row of numbers, in parts of 66 */
  async row(place, o) { const n = Math.ceil(o.length / 66); for (let k = 0; k < n; k++) { const b = new Uint8Array(134), v = new DataView(b.buffer); v.setUint16(0, o.length, true); o.slice(66 * k, 66 * k + 66).forEach((x, i) => v.setUint16(2 + 2 * i, x, true)); await this.send('p', [place, k, n, ...b]); } }
  async put(place, o) { const done = new Promise((ok, no) => { this.waits[place] = ok; setTimeout(() => no(new Stop('the SP-1 did not answer. ')), 9000); }); done.catch(() => {}); await this.row(place, o); return done; }   /* 1 = the SP-1 has it */
  next() {                                   /* the page asks for one full song after the other. 255 = the one that plays now */
    if (this.asks && performance.now() - this.asks.t < 2500) return; if (this.asks) this.want.add(this.asks.p); const p = this.want.has(255) ? 255 : [...this.want][0]; if (p === undefined) { this.asks = null; return; } this.want.delete(p); this.asks = { p, t: performance.now(), o: [], data: this.s[170] }; this.send('o', [p]).catch(() => {});
  }
  /* since version 0.16: a file with the recordings of single sounds, for example the voice of a singer. It goes to the large memory chip of the SP-1. Returns a sentence if this did not work */
  until(ok, ms) { return new Promise(r => { const t = setTimeout(() => { this.heard = null; r(null); }, ms); this.heard = v => { if (!ok(v)) return; clearTimeout(t); this.heard = null; r(v); }; }); }
  async file(id, b, tell) {
    const n = b.length / 512; for (let k = 0; k < 3; k++) {
      const first = this.until(r => r.id === id && r.load, 5000); await this.send('F', [0, ...le32(id), ...le32(n)]); let r = await first; if (!r) return 'the SP-1 does not answer. '; if (r.load === 2) return ''; if (r.load === 4) return 'the memory chip of the SP-1 is full. ';
      if (r.load === 1) {
        let stuck = false, over = false; const end = this.until(r => r.id === id && r.load !== 1, 900000).then(v => { over = true; return v; }), go = async o => { let t; try { await Promise.race([this.raw(o), new Promise((_, no) => { t = setTimeout(() => no(new Error('late')), 10000); })]); } catch (e) { stuck = true; } clearTimeout(t); };
        for (let i = 1; i <= n && !stuck && !over;) { const l = []; for (; l.length < 8 && i <= n; i++) { const q = i % n, f = new Uint8Array(519); f.set([70, 1, ...le32(q)]); f.set(b.subarray(512 * q, 512 * q + 512), 6); f[518] = crc(f.subarray(0, 518)); l.push(packLong(f)); } const o = new Uint8Array(l.reduce((s, x) => s + x.length, 0)); let at = 0; for (const x of l) { o.set(x, at); at += x.length; } await go(o); tell(Math.min(1, i / n)); }
        if (stuck) return 'the SP-1 does not take the file. '; r = await Promise.race([end, sleep(9000)]); if (r?.load === 2) return '';
      }
      await sleep(300);
    }
    return 'the SP-1 did not keep the recording. ';
  }
  raw(o) { const go = () => this.link.send(o); return this.last = (this.last || Promise.resolve()).then(go, go); }
  send(type, d = []) { const f = [type.charCodeAt(0), ...d]; f.push(crc(f)); return this.raw(new Uint8Array([0, ...pack(f)])); }   /* one after the other: the port takes only one at a time. The first zero ends a broken frame */
  take(b) {
    for (const x of b) { if (x) { if (this.rest.length < 1024) this.rest.push(x); continue; } const f = unpack(this.rest); this.rest = []; if (f.length > 1 && f.pop() === crc(f)) this.frame(String.fromCharCode(f[0]), new Uint8Array(f)); }
  }
  frame(type, f) {
    const v = new DataView(f.buffer), s = this.s, u = i => v.getUint16(i, true), i16 = i => v.getInt16(i, true), many = (at, n, g) => Array.from({ length: n }, (_, i) => g(at + 2 * i));
    if (type === 'H' && f[1] === 1) { this.asks = null; this.want.clear(); this.data = 0; this.hello(new TextDecoder().decode(f.subarray(2))); }   /* after a hello, everything comes again */
    else if (type === 'P' && f.length === 127) { many(1, 48, i16).forEach((x, i) => { s[24 + i] = x; }); many(97, 7, i16).forEach((x, i) => { s[72 + i] = x; }); many(111, 8, u).forEach((x, i) => { s[150 + i] = x; }); this.set = true; }
    else if (type === 'N') for (let i = 1; i + 4 < f.length; i += 5) this.notes.set(new Int8Array(f.buffer, i + 1, 4), (f[i] & 63) * 4);
    else if (type === 'M' && (f.length === 4 || f.length === 136)) {   /* loops, in 1 to 4 parts; a song without loops has none */
      const w = f[1], m = f[2] ? this.parts[w] : []; if (!m || m.length !== 66 * f[2]) { delete this.parts[w]; return; }
      if (f[3]) m.push(...many(4, 66, u)); this.parts[w] = m;
      if (w === 4 && f[2] + 1 >= f[3]) { this.moves = f[3] ? m.slice(0, 20 + m[16] + m[17] + m[18] + m[19]) : null; delete this.parts[4]; for (let c = 0; c < 4; c++) s[159 + c] = f[3] ? m[4 * c] | m[4 * c + 1] << 8 | m[4 * c + 2] << 16 | m[4 * c + 3] << 24 : 0; s[164]++; this.news = true; }
    }
    else if (type === 'K' && (f.length === 4 || f.length === 136)) {   /* a long song, in up to 31 parts, before its song */
      const w = f[1], t = f[2] ? this.tapes[w] : []; if (!t || t.length !== 66 * f[2]) { delete this.tapes[w]; return; } if (f[3]) t.push(...many(4, 66, u)); this.tapes[w] = t;
    }
    else if (type === 'G' && f.length === 133) {
      const a = many(3, 65, i16), n = f[1] & 3, m = this.parts[n], t = this.tapes[n]; delete this.parts[n]; delete this.tapes[n];
      this.songs[n] = f[2] ? { p: a.slice(0, 48), g: a.slice(48, 55), s: a.slice(57, 61).map(x => x & 65535), r: a.slice(61, 65).map(x => x & 65535), m: m ? m.slice(0, 20 + m[16] + m[17] + m[18] + m[19]) : null, l: t?.length ? page.text(whole(t)) : null } : null; this.got |= 1 << n; this.changed?.();
    }
    else if (type === 'Q' && f.length === 133) this.sets[f[1]] = many(3, 65, u);   /* since version 0.11: the settings of a song, then its name and what else it has, and then the page asks for all of it */
    else if (type === 'L' && f.length === 48) {
      const n = f[1] & 15, a = this.sets[n]; delete this.sets[n]; if (f[2] & 1) { const v = a && page.fromRow([1, 65, ...a]), t = f.subarray(8), z = t.indexOf(0); if (v) { v.name = new TextDecoder().decode(z < 0 ? t : t.subarray(0, z)); v.half = true; this.songs[n] = v; } this.want.add(n); } else { this.songs[n] = null; this.want.delete(n); }
      this.got |= 1 << n; this.next(); this.changed?.(); this.waits['c' + n]?.(1);
    }
    else if (type === 'O' && f.length === 138) {
      const a = this.asks; if (!a || a.p !== f[1] || f[2] !== a.o.length / 66) return; a.t = performance.now(); a.o.push(...many(6, 66, u)); if (f[2] + 1 < f[3]) return;
      const v = page.fromRow(a.o.slice(0, u(4))); this.asks = null; if (a.p === 255) { if (v && a.data === s[170]) page.present(v, a.data); else this.data = 0; } else if (!this.want.has(a.p)) { this.songs[a.p] = v; this.changed?.(); } this.next();
    }
    else if (type === 'A' && f.length === 3) { this.waits[f[1]]?.(f[2]); delete this.waits[f[1]]; }
    else if (type === 'E' && f.length === 9) { s[165] = v.getInt32(1, true); s[166] = v.getInt32(5, true); }   /* the band mode */
    else if (type === 'Z' && f.length === 23) { const n = f.subarray(3), z = n.indexOf(0); this.bt = { is: f[1], known: !!(f[2] & 1), changed: !!(f[2] & 2), dead: f[1] === 4 || !f[1] && !!this.bt?.dead, name: new TextDecoder().decode(z < 0 ? n : n.subarray(0, z)).trim() || 'your headphones' }; this.blue?.(); }   /* Bluetooth, since version 0.13 */
    else if (type === 'R' && f.length >= 12) { this.real = { chip: f[1], load: f[2], id: v.getUint32(4, true), next: v.getUint32(8, true), ids: new Set(Array.from({ length: f[3] }, (_, i) => v.getUint32(12 + 4 * i, true))) }; this.heard?.(this.real); this.chip?.(); }   /* the recordings: see enum real_chip and enum real_load in firmware/src/real.h */
    else if (type === 'T') this.text.push(new TextDecoder().decode(f.subarray(1)));
    else if (type === 'S' && (f.length === 53 || f.length === 56 || f.length === 65 || f.length === 69 || f.length === 71) && this.set) {   /* before version 0.10, there were no long songs, before 0.11 only four songs, and before 0.12 only one version of each sound */
      for (let i = 0; i < 13; i++) s[i] = v.getInt8(2 + i);
      s[13] = u(15); s[14] = v.getInt8(17); s[15] = f[18]; for (let i = 0; i < 8; i++) s[16 + i] = f[19 + i];
      for (let i = 0; i < 5; i++) s[143 + i] = v.getInt8(27 + i);
      if (f.length > 53) s[145] = f[29] | f[53] << 8 | f[54] << 16 | f[55] << 24;
      if (f.length > 56) { s[167] = f[56] | u(57) << 8; s[168] = f[59] | u(60) << 8; s[169] = v.getInt8(62); s[170] = u(63); if (s[170] !== this.data) { this.data = s[170]; if (this.data) this.want.add(255); } this.next(); }
      if (f.length > 65) s[171] = v.getInt32(65, true); if (f.length > 69) s[172] = u(69);
      s[148] = f[32]; s[149] = u(33); s[158] = f[35] & 15; const t = f[35] >> 4; s[163] = t ? (s[3] >= 0 ? s[3] : s[2]) + 1 | (t === 1 ? 4 : t === 2 ? 8 : 16 * (t - 2)) << 3 : 0;
      const o = new Int32Array(s); new Int8Array(o.buffer).set(this.notes, 79 * 4);
      this.now = { load: f[46], peak: f[47], mv: u(48), flags: f[50], gaps: u(51) };
      const m = this.news ? this.moves : undefined; this.news = false; this.state?.(o, u(36), many(38, 4, u).map(x => x / 1023), m);
    }
  }
}
const OLDER = ['Your SP-1 has', 'an old version', 'It cannot do this.', 'Load the new version first.'];   /* for the display */
const words = q => { const a = [...q.p.map((x, i) => i % 12 === 5 ? x & 15 : x), ...q.g, -1, 0, ...(q.s || [1, 2, 3, 4]), ...(q.r || [0, 0, 0, 0])], b = new Uint8Array(130), v = new DataView(b.buffer); a.forEach((x, i) => v.setUint16(2 * i, x & 65535, true)); return b; };
const whole = t => { let i = 2 + t[1], top = Math.max(...t.slice(2, i)); for (; top >= 0; top--) i += t[i] || 1; return t.slice(0, i); };   /* a long song without the zeros at its end */
const before = (me, n) => { const m = /^\S+ 0\.(\d+)\./.exec(me.name || ''); return !!m && +m[1] < n; };
const asRow = (me, q) => page.asRow(before(me, 16) ? { ...q, real: 0, p: q.p.map((x, i) => i % 12 === 10 ? x & 1 : x) } : q);   /* an older version cannot play a recording. For it, "the notes" would be "off" */
const tooOld = (me, q) => {                  /* the loops came with version 0.6, the drums with 0.7, songs from a recording with 0.10, and the versions of a sound with 0.12 */
  const no = q?.v?.length && before(me, 12) ? 'cannot keep more than one version of a sound' : q?.m?.length > 198 && before(me, 12) ? 'does not have enough space for this song' : (q?.l || q?.p.some((x, i) => i % 12 === 3 && x === 13)) && before(me, 10) ? 'cannot play a song from a recording' : q?.p.some((x, i) => i % 12 === 5 && (x & 15) === 8) && before(me, 7) ? 'does not have drums' : q?.m && before(me, 6) ? 'cannot repeat what you do' : '';
  return no && `this SP-1 has an old version that ${no}. load version ${FW.version} first.`;
};
async function sendSong(me, to, q) {         /* for a version before 0.11. to: 0 to 3 = this song, 4 = play it now. First the long song and the loops, if it has some. An older SP-1 does not know them */
  const t = q.l && page.numbers(q.l) || []; for (let k = 0; 66 * k < t.length; k++) { const b = new Uint8Array(132), v = new DataView(b.buffer); t.slice(66 * k, 66 * k + 66).forEach((x, i) => v.setUint16(2 * i, x, true)); await me.send('k', [to, k, Math.ceil(t.length / 66), ...b]); }
  const m = Array.isArray(q.m) && q.m.length >= 20 && q.m.length <= 198 ? q.m : [], n = Math.ceil(m.length / 66);
  for (let k = 0; k < n; k++) { const b = new Uint8Array(132), v = new DataView(b.buffer); m.slice(66 * k, 66 * k + 66).forEach((x, i) => v.setUint16(2 * i, x & 65535, true)); await me.send('m', [to, k, n, ...b]); }
  await me.send(to < 4 ? 'w' : 'l', to < 4 ? [to, ...words(q)] : words(q));
}

async function give(me, n, q) {              /* one song for one place. Returns a sentence if this did not work */
  const no = tooOld(me, q); if (no) return no; const old = me.songs[n], bad = 'the SP-1 did not keep the song. try again.';
  if (me.places > 4) return await me.put(n, asRow(me, q)) ? '' : bad;
  await sendSong(me, n, q); await sleep(120); await me.send('h'); for (let k = 0; k < 50; k++) { await sleep(80); if (me.songs[n] && me.songs[n] !== old && me.songs[n].l === (q.l || null)) return ''; } return bad;
}
const now = (me, q) => me.places > 4 ? me.row(255, asRow(me, q)) : sendSong(me, 4, q);   /* it plays now */

/* ---------- what the person sees ---------- */
const css = document.createElement('style'); css.textContent = `
#sp1{color-scheme:light;background:var(--c2);color:var(--dark);border-radius:14px;padding:14px 16px 4px;margin:4px 0 20px}
#sp1 h2{margin:0 0 6px}#sp1 .sp{--ink:var(--dark);--ground:var(--c2);float:right;width:72px;margin:0 0 4px 14px}#sp1 .sp .n.s{fill:none}#sp1 [role=status]:empty{min-height:0;margin:0}
#sp1 p,#sp1 li{max-width:60ch}#sp1 ol{margin:0 0 12px;padding-inline-start:1.4em}#sp1 li{margin-bottom:4px}
#sp1 :focus-visible{outline-color:var(--dark)}
#sp1 .do{min-height:44px;padding:8px 18px;border-radius:12px;background:var(--dark);color:#fff;font-weight:650;font-size:16px;margin:0 8px 12px 0;text-align:start}
#sp1 .do:disabled{opacity:.38;cursor:default}
#sp1 .less{background:none;box-shadow:inset 0 0 0 2px var(--dark);color:var(--dark)}
#sp1 details{border-top:1px solid color-mix(in srgb,var(--dark) 32%,transparent)}
#sp1 summary{cursor:pointer;min-height:52px;display:grid;grid-template-columns:minmax(0,1fr) 16px;align-items:center;gap:10px;font-size:21px;letter-spacing:-.015em;list-style:none}
#sp1 summary::-webkit-details-marker{display:none}
#sp1 summary::after{content:"";width:16px;height:16px;background:linear-gradient(var(--dark),var(--dark)) 50%/100% 1.6px no-repeat,linear-gradient(var(--dark),var(--dark)) 50%/1.6px 100% no-repeat}#sp1 details[open]>summary::after{background-size:100% 1.6px,0 0}
#sp1 label{display:flex;gap:10px;align-items:flex-start;margin:0 0 12px;max-width:60ch;cursor:pointer}#sp1 input[type=checkbox]{width:22px;height:22px;flex:none;margin:0;accent-color:var(--dark)}
#sp1 .bar{height:14px;border-radius:7px;background:color-mix(in srgb,var(--dark) 18%,transparent);overflow:hidden;margin:0 0 8px;max-width:480px}
#sp1 .bar i{display:block;height:100%;width:calc(var(--done,0)*100%);background:var(--dark)}
#sp1,#uLoad{scroll-margin-top:84px}#sp1 .warn{font-weight:650}#uMode{margin-bottom:6px}#uMode p{margin-bottom:10px;font-weight:650}
#sp1 [role=status]{min-height:1.4em}
#sp1 textarea{width:100%;height:110px;font:13px/1.3 monospace;margin-bottom:12px}
.live .own{display:none}
.live #dev button,.live .slot{cursor:default}`;
document.head.append(css);
const box = document.createElement('section'); box.id = 'sp1'; box.innerHTML = `
<h2>your SP-1</h2>
<p id="uState" role="status"></p>
<p id="uNow" hidden></p>
<div id="uCan"><button type="button" class="do" id="uGo">connect my SP-1</button></div>
<div id="uChip" hidden><p class="warn">the memory chip of your SP-1 has data of another program in the part that stemless uses for recordings. this can be music. if you use this part, that data cannot come back.</p><button type="button" class="do" data-u="chip">use this part of the chip</button></div>
<details id="uLoad"><summary>put stemless on your SP-1</summary>
  <p class="warn">after this, the original firmware of the SP-1 cannot come back.</p>
  <p>this is an early version, and you use it at your own risk. only one person has tested it on a real SP-1 until now.</p>
  <p>is stemless on it already? then connect it here first, and the page keeps a copy of its songs.</p>
  <div id="uMode"><p id="uKind"></p><button type="button" class="do less" id="uPick">change this</button></div>
  <ol id="uSteps">
    <li>take the usb cable out of the SP-1.</li>
    <li data-p="h:14">hold track buttons 1 and 4. keep them down, and connect the SP-1 to this ${android ? 'phone' : 'computer'}.</li>
    <li>set the check mark, push the button, and choose the SP-1 from the list. then let go.</li>
  </ol>
  <label><input type="checkbox" id="uYes"><span>I know that the original firmware cannot come back.</span></label>
  <button type="button" class="do" id="uFlash" disabled>load version 0.17.0</button>
  <div class="bar" id="uBar" hidden><i></i></div>
  <p id="uSaid" role="status"></p>
  <p id="uAlways">these steps always work, also when a firmware is broken. you can also <button type="button" id="uOther" style="text-decoration:underline">load another file</button> or <a id="uSave" href="${FW.file}" download="${FW.file}" style="color:inherit">download this one</a>.</p>
  <input type="file" id="uFile" accept=".bin" hidden>
</details>
<details id="uSongs" hidden><summary>songs on the SP-1</summary>
  <p id="uList"></p>
  <button type="button" class="do" id="uAgain" data-u="again" hidden></button>
  <button type="button" class="do" data-u="play">play the song of this page on the SP-1</button>
  <button type="button" class="do less" data-u="send">copy all songs from this page to the SP-1</button>
  <button type="button" class="do less" data-u="get">copy all songs from the SP-1 to this page</button>
  <button type="button" class="do less" data-u="file">save the songs of the SP-1 in a file</button>
  <button type="button" class="do less" data-u="open">copy songs from a file to the SP-1</button>
  <div id="uSure" hidden><p class="warn"></p><button type="button" class="do" data-u="yes">replace</button><button type="button" class="do less" data-u="no">do not replace</button></div>
  <p id="uDid" role="status"></p>
  <input type="file" id="uBack" accept=".json,application/json" hidden>
</details>
<details id="uBlue" hidden><summary>bluetooth headphones</summary>
  <p id="uEar" role="status"></p>
  <button type="button" class="do" data-u="ear"></button>
  <button type="button" class="do less" data-u="other">search for other headphones</button>
</details>
<details id="uHelp" hidden><summary>help</summary>
  <p>no sound? move the four faders up.</p>
  <p>for all other faults, send <a id="uForm" href="${FORM}" target="_blank" rel="noopener" style="color:inherit">a report on github</a>. the fault text is in it already.</p>
  <button type="button" class="do" data-u="fault">copy the fault text</button>
  <button type="button" class="do less" data-u="boot">restart the SP-1 in its updater</button>
  <p id="uTold" role="status"></p>
</details>`.replace(/SP-1(?!\.)/g, 'SP-\u20601');
document.querySelector('#guide header').after(box); page.docs(box);
const $ = id => document.getElementById(id), put = (id, t) => { t = t.replace(/SP-1/g, 'SP-\u20601'); if ($(id).textContent !== t) $(id).textContent = t; };   /* no new line inside SP-1 */
const NOT = 'no SP-1 is connected now.', nousb = 'this browser cannot use the usb cable. open this page in chrome or edge on a computer, or in chrome on an android phone.';
let sp1 = null, busy = false, mv = 0, sure = null, told = 0;

function battery(m) { const c = [[3300, 0], [3500, 5], [3620, 10], [3700, 20], [3740, 30], [3780, 40], [3820, 50], [3880, 60], [3950, 70], [4000, 80], [4100, 90], [4180, 100]]; if (m <= 3300) return 0; const i = c.findIndex(x => m < x[0]); return i < 0 ? 100 : Math.round(c[i - 1][1] + (m - c[i - 1][0]) * (c[i][1] - c[i - 1][1]) / (c[i][0] - c[i - 1][0])); }
const KEYS = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B'], list = a => a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a.at(-1);
const places = q => q.map((v, n) => v ? n + 1 : 0).filter(Boolean), named = l => l.length > 6 ? `${l.length} songs` : `${l.length > 1 ? 'songs' : 'song'} ${list(l.map(n => page.title(n - 1)))}`, Named = named, are = l => l.length > 1 ? 'are' : 'is';
/* the songs of the last SP-1 stay in this browser: a new firmware can delete them, or another SP-1 can get them too */
const KEPT = 'stemless-sp1-songs', kept = () => { try { const l = JSON.parse(localStorage.getItem(KEPT)); return Array.isArray(l) && l.some(isSong) ? l : null; } catch (e) { return null; } };
function songsShown() {
  if (!sp1) return; const n = places(sp1.songs); if (sp1.ready && sp1.first === undefined) sp1.first = n.length; const old = sp1.ready && !n.length && !sp1.first && kept(); put('uList', !sp1.ready ? 'the page asks your SP-1 for its songs.' : n.length ? `it has ${named(n)}.` : 'it has no songs yet.');
  $('uAgain').hidden = !old; if (old) $('uAgain').textContent = `put back the ${places(old).length > 1 ? places(old).length + ' songs' : 'song'} that it had`;
  if (sp1.ready && n.length && !sp1.songs.some(v => v?.half)) try { localStorage.setItem(KEPT, JSON.stringify(sp1.songs)); } catch (e) {}
}

async function connect(link, quiet) {
  if (busy || sp1) return; busy = true; $('uGo').disabled = true; put('uState', 'the page connects to your SP-1.');
  const me = new Player(link);
  try {
    await me.start(); sp1 = me; const info = { rule: r => me.send('r', [r]), play: q => { now(me, q); return tooOld(me, q) && OLDER; }, modes: !before(me, 15), kind: k => before(me, 15) ? before(me, k ? 8 : 15) ? OLDER : void me.send('e', [k - 1]) : void me.send('a', [k]), option: (n, v) => before(me, 15) ? OLDER : void me.send('x', [n, v]), places: me.places, ties: !before(me, 14), songs: () => me.songs, ready: () => me.ready, save: (n, q) => give(me, n, q),
      old: before(me, 12) ? OLDER : null, add: o => me.row(255, o), ver: (c, what, now) => before(me, 12) ? OLDER : void me.send('v', [c, what > 8 && before(me, 17) ? now : what]),   /* now: the present version of this sound */  hush: v => before(me, 12) ? OLDER : void me.send('q', [before(me, 13) && v ? 1 : v]), near: () => !before(me, 13) && !!(me.now?.flags & 132), far: () => !!(me.now?.flags & 128),   /* near: only this person hears the SP-1, in headphones. far: they are Bluetooth headphones */
      files: before(me, 16) ? null : { takes: b => before(me, 17) && (b[22] & b[22] - 1) ? 'old' : b.length > (before(me, 17) ? 1 : 2) << 24 ? 'long' : '', has: id => !!me.real?.ids.has(id), chip: () => me.real?.chip ?? 0, async send(id, b, tell) { try { return await me.file(id, b, p => { me.sends = p; tell(p); }); } finally { me.sends = null; } }, ask() { me.needs = true; chip(); }, yes: () => me.send('F', [2]) },   /* the recordings of single sounds. takes: version 0.16 plays only one of them at the same time, and a file has 16 MB there, and 32 MB since version 0.17 */
      async clear(n) { const done = new Promise(ok => { me.waits['c' + n] = ok; setTimeout(() => ok(0), 5000); }); await me.send('c', [n]); return await done ? '' : 'the SP-1 did not clear this place. try again.'; } };
    page.begin(info);
    me.changed = () => { songsShown(); page.slots(); }; me.state = (s, mask, pos, m) => {
      page.show(s, mask, pos, m); const n = me.now; mv = mv ? mv + (n.mv - mv) * .05 : n.mv;
      if (performance.now() - told > 1000) { told = performance.now(); page.ruleShown(n.flags >> 5 & 1); put('uState', state(n)); put('uNow', `its battery is ${battery(mv)}% full, and its processor is ${n.load}% busy.`); $('uNow').hidden = false; }
    };
    link.lost = () => over('the connection to the SP-1 ended. the page makes its own sound again.');
    me.blue = blue; blue(); me.chip = () => { chip(); page.files(); }; chip(); songsShown(); for (const i of ['uSongs', 'uHelp']) $(i).hidden = false; $('uLoad').hidden = true; $('uGo').textContent = 'disconnect my SP-1'; await me.send('h');
    if ($('close').offsetParent) $('close').click();   /* on a phone, the guide is over the display */
  } catch (e) { await link.close(); put('uState', quiet ? NOT : why(e, 'live')); }
  busy = false; $('uGo').disabled = false;
}
function state(n) {
  const v = sp1.name.split(' ')[1]?.replace(',', '') || '?';
  return `your SP-1 is connected. it has version ${v}.` + (n.flags & 16 ? '' : ' a sound chip in it does not answer. copy the fault text below.') + (n.flags & 64 ? ' its processor is at its limit, so some chords have fewer notes.' : '') + (sp1.sends != null ? ` the real parts of a song go to it now, ${Math.round(100 * sp1.sends)}% is there.` : sp1.real?.chip === 1 ? ' its memory chip does not answer, so it cannot keep the real parts of a song.' : '') + (v !== FW.version ? ` this page has version ${FW.version}. to load it, restart the SP-1 in its updater.` : '') + (before(sp1, 15) ? '' : ' you can change its mode at the top of the page.') + (n.flags & 128 ? ` the sound goes to ${sp1.bt?.name || 'your headphones'} over bluetooth.` : n.flags & 4 ? ' the sound comes from the headphones.' : '');
}
/* the place for the voices can have data of another program. Only the person can say that it may go */
function chip() { const no = sp1?.needs && sp1.real?.chip === 4; $('uChip').hidden = !no; }
/* the same as minus + plus on the SP-1. is: 0 = off, 1 = it calls the headphones, 2 = it searches, 3 = they play, 4 = the chip does not answer, 5 = it has found new ones. After 4, the sentence stays until the next push */
function blue() {
  const b = sp1?.bt; $('uBlue').hidden = !b; if (!b) return; const [go, other] = $('uBlue').querySelectorAll('button');
  put('uEar', !b.is && b.dead || b.is === 4 ? b.changed ? 'the bluetooth chip of this SP-1 works, but it does not have its original program. another firmware has changed it, so the SP-1 cannot use headphones.' : 'the bluetooth chip does not answer. copy the fault text below.' : [b.known ? `it knows ${b.name}.` : 'put your headphones in pairing mode, and then push the button. on the SP-1, you can also hold \u2212 and + for 1 second.', b.known ? `the SP-1 calls ${b.name}.` : 'the SP-1 starts bluetooth.', 'the SP-1 searches. are your headphones in pairing mode?', `the sound goes to ${b.name}. it is a little late.`, '', `the SP-1 has found ${b.name}. it connects now.`][b.is] || '');
  go.textContent = b.is === 3 ? 'disconnect' : b.is === 1 || b.is === 2 || b.is === 5 ? 'stop' : b.known ? 'connect' : 'search'; other.hidden = !b.known || b.is === 2 || b.is === 5;
}
async function over(text) {
  if (!sp1) return; const l = sp1.link; sp1 = null; mv = 0; ask(null); page.end(); $('uNow').hidden = $('uChip').hidden = true; for (const i of ['uSongs', 'uBlue', 'uHelp']) { $(i).hidden = true; $(i).open = false; } $('uLoad').hidden = false; $('uGo').textContent = 'connect my SP-1'; put('uState', text); await l.close();
}
function why(e, what) {
  if (e.choosing && e.name === 'NotFoundError' && android && can === 'serial') { second(); return 'you did not choose an SP-1. if the list was empty, this phone cannot do it. use chrome or edge on a computer.'; }
  if (e.choosing && e.name === 'NotFoundError') return what === 'live' ? 'you did not choose an SP-1. if the list was empty, turn the SP-1 on and make sure that it has stemless.' : 'you did not choose an SP-1. if the list was empty, do steps 1 and 2 again.';
  if (e.end) return e.message;
  if (e.opening && can === 'usb' && second()) return 'this phone keeps the SP-1 for itself. push the button again, and the page tries another way.';
  if (e.opening) return 'the page cannot open the SP-1. close all other programs and pages that use it, connect it again, and try again.';
  return (e instanceof Stop ? e.message : e.name === 'NetworkError' || e.name === 'NotFoundError' ? 'the connection ended. ' : `the browser says \u201c${e.message.replace(/\.$/, '')}\u201d. `) + (what === 'live' ? 'connect the cable again, and try again.' : 'nothing is broken. do steps 1 and 2 again.');
}
$('uGo').onclick = async () => {
  if (sp1) return over(NOT);
  try { await connect(await choose(PLAYER)); } catch (e) { put('uState', why(e, 'live')); }
};
/* an SP-1 that the person has chosen before connects by itself */
async function known() { for (const w of WAYS) { if (sp1 || busy) return; try { for (const x of await navigator[w][w === 'serial' ? 'getPorts' : 'getDevices']()) { const i = w === 'serial' ? x.getInfo() : { usbVendorId: x.vendorId, usbProductId: x.productId }; if (i.usbVendorId === PLAYER.vendorId && i.usbProductId === PLAYER.productId && x.connected !== false) { await connect(wrap(x, w), true); if (sp1) return; } } } catch (e) {} } }

/* ---------- load the firmware ---------- */
let other = null;
$('uYes').onchange = () => { $('uFlash').disabled = !$('uYes').checked || busy; };
$('uOther').onclick = () => $('uFile').click();
/* what goes into the firmware file. The menu of the modes is the same one as at the top of the page */
function modeShown() { const w = page.wish(), more = [['', 'its loudest volume is medium', 'its loudest volume is low'][w.loud], ['', 'it turns off after 30 minutes without a touch', 'it plays forever without a touch'][w.off]].filter(Boolean); put('uKind', other ? 'this file has its own settings.' : `your SP-1 gets the ${page.modes[w.kind]}.${more.length ? ` ${more.join(', and ')}.` : ''}`); $('uPick').hidden = !!other; }
page.changed = modeShown; page.loader = () => { const e = $('uLoad'); $('open').click(); e.open = true; (can ? e : box).scrollIntoView({ block: 'start' }); (can ? $('uPick') : $('uSave')).focus({ preventScroll: true }); }; $('uPick').onclick = e => page.menu(e.currentTarget); modeShown();
$('uSave').onclick = async e => { e.preventDefault(); const tell = t => put(can ? 'uSaid' : 'uState', t); try { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([wished(await official())])); a.download = FW.file; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 9e3); } catch (x) { tell(why(x, 'load')); } };
$('uFile').onchange = async e => { const f = e.target.files[0]; e.target.value = ''; if (!f) return; try { other = look(new Uint8Array(await f.arrayBuffer())); $('uFlash').textContent = `load ${f.name}`; put('uSaid', `${f.name} is ready. do the three steps to load it.`); modeShown(); } catch (x) { put('uSaid', x.message); } };
async function bytes() {                     /* inside the page, or a file beside it */
  if (window.FIRMWARE) return Uint8Array.from(atob(window.FIRMWARE), c => c.charCodeAt(0));
  const r = await fetch(FW.file, { cache: 'no-cache' }).catch(() => null); if (!r?.ok) throw new Stop('the page cannot read the firmware file. go online, and try again.', 1); return new Uint8Array(await r.arrayBuffer());
}
async function official() {
  const b = await bytes(), h = [...new Uint8Array(await crypto.subtle.digest('SHA-256', b))].map(x => x.toString(16).padStart(2, '0')).join('');
  if (h !== FW.sha) throw new Stop('the firmware file does not fit this page. load this page again.', 1); return look(b);
}
const file = async () => other || wished(await official());
$('uFlash').onclick = async () => {
  if (busy) return; busy = true; $('uFlash').disabled = $('uGo').disabled = true; const stay = e => { e.preventDefault(); e.returnValue = ''; }; let link;
  const tell = (part, t) => { $('uBar').firstElementChild.style.setProperty('--done', part.toFixed(3)); put('uSaid', t); };
  try {
    link = await choose(UPDATER);            /* first: a browser opens its list only directly after a push */
    const fw = await file(); $('uBar').hidden = false; addEventListener('beforeunload', stay); tell(0, 'the page opens the SP-1.');
    await open(link); await load(link, fw, tell); tell(1, other ? 'ready. the SP-1 starts it now. if it stays dark, push function.' : 'ready. the SP-1 turns on by itself. if it stays dark, hold function for 1 second. then push connect my SP-1.');
  } catch (e) { $('uBar').hidden = true; put('uSaid', why(e, 'load')); }
  removeEventListener('beforeunload', stay); await link?.close(); busy = false; $('uGo').disabled = false; $('uFlash').disabled = !$('uYes').checked;
};

/* ---------- songs, settings, faults ---------- */
function ask(q, text) { sure = q; $('uSure').hidden = !q; if (q) { put('uDid', ''); $('uSure').firstElementChild.textContent = text.replace(/SP-1/g, 'SP-\u20601'); $('uSure').querySelector('button').focus(); } }
const equal = (a, b) => !!a && !!b && ['p', 'g', 'l', 'm', 'x', 'w', 'v'].every(k => JSON.stringify(a[k] || null) === JSON.stringify(b[k] || null));   /* the same song in both places, for example a sample song: nothing to replace */
async function write(q) { let bad = ''; for (let n = 0; n < sp1.places; n++) if (q[n] && !equal(q[n], sp1.songs[n])) { put('uDid', `the page sends song ${page.title(n)}.`); bad = await give(sp1, n, q[n]) || bad; } return bad; }
function toSp1(q, from) {
  const few = sp1.places < 5 && q.slice(4).some(Boolean); q = q.slice(0, sp1.places); const all = places(q); if (!all.length) return put('uDid', `${from} has no songs.`);
  const hit = all.filter(n => sp1.songs[n - 1] && !equal(q[n - 1], sp1.songs[n - 1])); const go = async () => { const bad = await write(q); put('uDid', bad || `${Named(all)} ${are(all)} now on the SP-1.${few ? ' it has an older version with only four places.' : ''}`); };
  if (hit.length) ask(go, `this replaces ${named(hit)} on the SP-1.`); else return go();
}
const isSong = v => v && [['p', 48], ['g', 7], ['s', 4], ['r', 4]].every(([k, n]) => Array.isArray(v[k]) && v[k].length === n && v[k].every(Number.isFinite));
let telling = null;
const faults = () => telling = telling || (async () => { sp1.text = []; await sp1.send('d'); await sleep(400); return ['Stemless, fault text', sp1.name, ...sp1.text, `page ${FW.version}, ${navigator.userAgent}`].join('\n'); })().finally(() => { telling = null; });   /* the SP-1 tells how it is */
const DO = {
  play() { now(sp1, page.mine()); put('uDid', tooOld(sp1, page.mine()) || 'the SP-1 plays the song of this page now. to undo this, hold function and push minus.'); },
  send() { return toSp1(page.songs().map(v => isSong(v) ? v : null), 'this page'); },
  again() { return toSp1((kept() || []).map(v => isSong(v) ? v : null), 'this page'); },
  get() {
    const all = places(sp1.songs); if (!all.length) return put('uDid', 'the SP-1 has no songs.'); const songs = sp1.songs.map(v => v && { ...v }), hit = all.filter(n => page.songs()[n - 1] && !equal(page.songs()[n - 1], sp1.songs[n - 1]));
    const go = () => { page.keep(songs); put('uDid', `${Named(all)} ${are(all)} now also on this page.`); };
    if (hit.length) ask(go, `this replaces ${named(hit)} on this page.`); else go();
  },
  file() {
    if (!places(sp1.songs).length) return put('uDid', 'the SP-1 has no songs.');
    const d = new Date(), a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify({ what: 'Stemless SP-1 songs', songs: sp1.songs }, null, 1)], { type: 'application/json' }));
    a.download = `sp1-songs-${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}.json`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 9e3); put('uDid', `the songs are in the file ${a.download}.`);
  },
  open() { $('uBack').click(); },
  yes() { const q = sure; ask(null); q?.(); }, no() { ask(null); put('uDid', ''); },
  ear() { return sp1.send('b', [sp1.bt.is === 0 || sp1.bt.is === 4 ? 1 : 0]); }, other() { return sp1.send('b', [2]); },
  async fault() {
    const t = await faults();
    try { await navigator.clipboard.writeText(t); put('uTold', 'ready. paste it into your report.'); }
    catch (e) { let a = $('uText'); if (!a) { a = document.createElement('textarea'); a.id = 'uText'; a.setAttribute('aria-label', 'Fault text to copy'); $('uTold').after(a); } a.value = t; a.select(); put('uTold', 'copy the text from the field below.'); }
  },
  chip() { return sp1.send('F', [2]); },
  async boot() { await sp1.send('B', [...'oot!'].map(c => c.charCodeAt(0))); await sleep(300); await over('the SP-1 is in its updater now.'); $('uLoad').open = true; put('uSaid', 'the SP-1 is in its updater now. go directly to step 3.'); }
};
box.addEventListener('click', e => { const b = e.target.closest('[data-u]'); if (b && (sp1 || b.dataset.u === 'no')) { if (!['yes', 'no'].includes(b.dataset.u)) { ask(null); put('uDid', ''); } Promise.resolve(DO[b.dataset.u]()).catch(x => put('uState', why(x, 'live'))); } });
$('uHelp').addEventListener('toggle', async () => { if ($('uHelp').open && sp1) try { const t = await faults(); $('uForm').href = `${FORM}&fault=${encodeURIComponent(t.slice(0, 4000))}`; } catch (e) {} });   /* the form on GitHub opens with this text in it */
$('uBack').onchange = async e => { const f = e.target.files[0]; e.target.value = ''; if (!f || !sp1) return; try { const d = JSON.parse(await f.text()); if (!Array.isArray(d.songs) || !d.songs.slice(0, 16).some(isSong)) throw 0; await toSp1(d.songs.slice(0, 16).map(v => isSong(v) ? v : null), 'this file'); } catch (x) { put('uDid', 'this file has no SP-1 songs.'); } };

if (can) { put('uState', 'does your SP-1 have stemless? connect it with a usb cable, and turn it on. the page shows what you do on it.'); for (const w of WAYS) navigator[w].addEventListener?.('connect', () => setTimeout(known, 600)); known(); }
else { put('uState', nousb); const a = $('uSave'); a.textContent = 'download the firmware file'; $('uState').after(a); a.style.display = 'inline-block'; a.style.marginBottom = '12px'; const w = box.querySelector('#uLoad .warn'); w.textContent = 'after you load this file, the original firmware of the SP-1 cannot come back.'; a.before($('uMode'), w); $('uCan').hidden = $('uLoad').hidden = true; }
})();
