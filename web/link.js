/* A song as letters, for a link: Link.make(numbers) and Link.read(letters). The numbers are a song as Song.make() writes it, see engine.js.
   A chat shows all letters of a link, so there must be few. The normal way to make data small needs 1,800 to 3,500 letters for a whole song, and this one 550 to 1,100. It goes through the song number by number
   and guesses each one before it comes: from the same place in the part before and in the bar before, from the bass, from the last notes. A good guess costs nearly nothing, and a wrong one costs some letters.
   The page that reads the link makes the same guesses. So both must calculate exactly the same: only + - * / and whole numbers, because Math.exp and Math.log are not the same in all browsers.
   A link must work for years. After a change here, old links have another first letter, and the old way to read them must stay. */
const Link = (() => {
  const ABC = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz', KIND = '1', N4 = 62 ** 4, N5 = 62 ** 5, SLOTS = 1 << 20;
  /* two tables: ln(p / (1 - p)) for p in 4096 steps, and the way back, 1 / (1 + e^-x), for x from -9 to 9 in steps of 1/128 */
  let ODDS, BACK;
  function tables() {
    if (ODDS) return; const ln = new Float64Array(4097); for (let i = 1; i < 4096; i++) { const u = 1 / (2 * i + 1), v = u * u; ln[i + 1] = ln[i] + 2 * u * (1 + v * (1 / 3 + v * (1 / 5 + v * (1 / 7 + v * (1 / 9 + v * (1 / 11 + v / 13)))))); }
    ODDS = new Float64Array(4097); for (let i = 1; i < 4096; i++) ODDS[i] = ln[i] - ln[4096 - i];
    let q = 1; for (let k = 12; k > 0; k--) q = 1 + q / 128 / k; let e = 1; BACK = new Float64Array(2305); for (let i = 0; i <= 1152; i++) { BACK[1152 + i] = e / (1 + e); BACK[1152 - i] = 1 / (1 + e); e *= q; }
  }
  /* the guesses are kept in one table. Each kind of guess (a "context") has its own place there for each thing that it has seen: how probable a 1 is, and how often it was asked */
  class Book {
    constructor(p) { tables(); this.p = p ? p.p.slice() : new Float64Array(SLOTS).fill(.5); this.n = p ? p.n.slice() : new Uint8Array(SLOTS); this.w = new Map(p && [...p.w].map(([k, v]) => [k, { w: v.w.slice(), n: v.n }])); }
    trust(k, n) { let t = this.w.get(k); if (!t) this.w.set(k, t = { w: new Float64Array(n).fill(.15), n: 0 }); return t; }   /* how much this place in a number trusts each guess */
  }
  /* writes or reads one number after the other. The letters are one very long number with the base 62: each bit takes a part of the range that is left, and a probable bit takes a large part */
  class Pen {
    constructor(book, text) { this.b = book; this.in = text; this.out = []; this.lo = 0; this.hi = N5 - 1; this.at = 0; this.x = 0; if (text !== undefined) for (let i = 0; i < 5; i++) this.x = this.x * 62 + this.next(); }
    next() { const v = ABC.indexOf(this.in[this.at++] ?? '0'); if (this.at > this.in.length + 40) throw new Error('cut'); return v; }
    /* a number with so many bits. what: which kind of number this is; seen: what each guess goes by. While reading, v is not used */
    put(what, bits, v, seen) { let node = 1; for (let b = bits - 1; b >= 0; b--) node = node * 2 + this.bit(what, v >> b & 1, seen, node, bits - 1 - b); return node - (1 << bits); }
    bit(what, v, seen, node, place) {
      const { p, n } = this.b, N = seen.length, at = [], st = [];
      for (let i = 0; i < N; i++) { let h = Math.imul(seen[i] + 0x9E3779B9 | 0, 0x2545F491) ^ Math.imul(node + what * 4096 + i * 65537 + 1, 0x1F35AC6B); h ^= h >>> 15; h = Math.imul(h, 0x85EBCA6B); h ^= h >>> 13; h &= SLOTS - 1; at.push(h); st.push(n[h] ? ODDS[p[h] * 4096 + .5 | 0] : 0); }
      const two = [this.b.trust(what * 64 + place, N), this.b.trust(1e5 + what * 4 + (n[at[N - 1]] > 2 ? 1 : 0) + (n[at[0]] > 2 ? 2 : 0), N)], x = two.map(t => { let s = 0; for (let i = 0; i < N; i++) s += t.w[i] * st[i]; return s < -9 ? -9 : s > 9 ? 9 : s; });
      const g = Math.max(12, Math.min(65524, Math.floor(BACK[((x[0] + x[1]) / 2 + 9) * 128 + .5 | 0] * 65536))), mid = this.lo + Math.floor((this.hi - this.lo) * g / 65536);
      if (this.in !== undefined) v = this.x <= mid ? 1 : 0; if (v) this.hi = mid; else this.lo = mid + 1;
      while (Math.floor(this.lo / N4) === Math.floor(this.hi / N4)) { if (this.in === undefined) this.out.push(Math.floor(this.lo / N4)); else this.x = this.x % N4 * 62 + this.next(); this.lo = this.lo % N4 * 62; this.hi = this.hi % N4 * 62 + 61; }
      two.forEach((t, j) => { const e = v - BACK[(x[j] + 9) * 128 + .5 | 0], r = .0065 * (1 + 6 / (1 + ++t.n / 8)); for (let i = 0; i < N; i++) t.w[i] += r * e * st[i]; });
      for (const k of at) { const m = n[k]; p[k] = Math.min(.999, Math.max(.001, p[k] + (v - p[k]) * Math.max(1 / (m + 1.02), .175))); if (m < 255) n[k] = m + 1; } return v;
    }
    end() { for (let k = 0, s = N5; ; k++, s /= 62) { const v = Math.ceil(this.lo / s) * s; if (v <= this.hi) { for (let i = 0, y = v; i < k; i++) { this.out.push(Math.floor(y / N4)); y = y % N4 * 62; } break; } } while (this.out.length && !this.out.at(-1)) this.out.pop(); return this.out.map(d => ABC[d]).join(''); }
  }
  const mix = (...a) => { let h = 0; for (const v of a) h = Math.imul(h, 0x01000193) + v + 1 | 0; return h; };
  /* a change in a loop: t = its step, l = what it changes (0 = the root note), v = the new value. The root note 127 is a rest */
  const change = x => ({ t: x >> 9, l: x >> 7 & 3, v: x & 127 }), number = e => e.t << 9 | e.l << 7 | e.v, REST = 127, NONE = 130, sum = a => a.reduce((x, y) => x + y, 0), split = (d, n) => n.map((k, i) => { const a = sum(n.slice(0, i)); return d.slice(a, a + k); });
  /* one sound: all its changes. c: the button; old: the same sound in the parts before; low: the bass of this part, other: the drums (for the bass) or the chords (for the melody). list: nothing while reading */
  function sound(pen, c, list, old, low, other) {
    const out = [], ahead = (l, t) => l ? (l.find(x => x.t > t)?.t ?? t + 200) - t : 0, find = (l, t, k) => { let r; if (l) for (const x of l) { if (x.t > t) break; if (x.t === t && (k < 0 || x.l === k)) r = x; } return r; };
    const was = [0, 0, 0, 0], was2 = [0, 0, 0, 0]; let p = null, note = 0, d1 = 0, len = [0, 0];   /* p: the change before; note: the last note; len: how long the last note and the last rest were */
    for (;;) {
      const T = p ? p.t : 0, l0 = p ? p.l : 3, off = p ? p.v === REST ? 2 : 1 : 0, after = l => { if (!l?.length) return 210; const x = l.find(x => x.t > T || x.t === T && !(p && x.l <= p.l)); return x ? x.t - T : 200; }, back = n => { if (T < n) return 211; const x = out.find(x => x.t > T - n || x.t === T - n && !(p && x.l <= p.l)); return x ? Math.min(x.t - T + n, 150) : 212; };
      const a = after(old[0]), b = after(old[1]), x = list?.[out.length], same = len[off === 2 ? 1 : 0];
      const dt = pen.put(16 + c, 8, x ? x.t - T : 128, [mix(l0, off), mix(T & 15, l0), mix(T & 31, l0, off), mix(a, l0), mix(b, a), mix(back(32), back(16)), mix(T & 15, same, off), mix(c > 1 ? ahead(low, T) : ahead(other, T), l0), mix(c > 2 ? ahead(other, T) : 0, l0), mix(T >> 4, l0)]); if (dt > 127) return out;
      const t = T + dt, z = dt || !p ? 0 : 1, A = find(old[0], t, -1)?.l ?? 7, B = find(out, t - 16, -1)?.l ?? 7, l = pen.put(20 + c, 2, x?.l, [mix(z, l0), mix(A, B, 9), mix(A, B, l0), mix(z, 77)]);
      const at = (list, t) => find(list, t, l)?.v ?? NONE; let deep = NONE; if (c > 1 && low) for (const y of low) { if (y.t > t) break; if (!y.l && y.v !== REST) deep = y.v; }
      const v = pen.put(24 + c, 7, x?.v, [mix(l), mix(l, was[l], was2[l]), mix(l, at(out, t - 32), at(old[0], t)), mix(l, at(out, t - 64), at(out, t - 16)), mix(l, deep), mix(l, deep, was[l]), mix(l, at(old[1], t), at(old[0], t)), mix(l, t & 15), mix(l, at(out, t - 16), was[l]), mix(l, deep, note), mix(l, t & 15, note)]);
      if (!l) { if (v !== REST) note = v; if (p) len[off === 2 ? 1 : 0] = dt; } was2[l] = was[l]; was[l] = v; d1 = dt; p = { t, l, v }; if (t > 127 || out.push(p) > 255) throw new Error('cut');
    }
  }
  /* the pieces of a song */
  const bytes = d => d.flatMap(n => [n & 255, n >> 8]), words = b => b.reduce((o, n, i) => (i % 2 ? o[i >> 1] |= n << 8 : o.push(n), o), []);
  const four = (pen, E, before, add) => { const o = []; for (let c = 0; c < 4; c++) o.push(sound(pen, c, E?.[c], before[c], o[1], o[c === 1 ? 0 : 2])); add(o); return o; };
  const lengths = (pen, L, was, n) => { const o = []; for (let j = 0; j < n; j++) o.push(pen.put(6, 8, L?.[j], [j, mix(j, was?.[j] ?? 299), mix(j ? o[j - 1] : 0, j % 4, 7)])); return o; };
  const plain = (pen, k, d) => { const n = pen.put(2, 12, d?.length, [k]), o = []; for (let i = 0; i < n; i++) { const set = k === 1 && i < 48, j = set ? i % 12 : i, up = set && i > 11 ? o[i - 12] : 0, w = o[i - 1] || 0, h = pen.put(3, 8, d ? d[i] >> 8 : 0, [mix(k, i), mix(k, j, 1), mix(k, w >> 8, 2)]); o.push(h << 8 | pen.put(4, 8, d ? d[i] & 255 : 0, [mix(k, i), mix(k, j, 1), mix(k, h, 2), mix(up & 255, j, 3), mix(k, w & 255, 4)])); } return o; };
  const text = {                             /* words: the name of the song, or its artist */
    open: d => { const b = bytes(d); return b.at(-1) ? b : b.slice(0, -1); }, shut: words,
    pass(pen, v) { const n = pen.put(12, 7, v?.length, [0]), o = []; for (let i = 0; i < n; i++) { const [a, b, c] = [o[i - 1] || 0, o[i - 2] || 0, o[i - 3] || 0]; o.push(pen.put(13, 8, v?.[i], [0, mix(a), mix(a, b), mix(a, b, c)])); } return o; }
  };
  const WAYS = {
    2: {                                     /* the loops of a short song: 16 lengths, how many changes each sound has, and the changes */
      open: d => ({ L: d.slice(0, 16), E: split(d.slice(20), d.slice(16, 20)).map(l => l.map(change)) }), shut: v => [...v.L, ...v.E.map(l => l.length), ...v.E.flatMap(l => l.map(number))],
      pass(pen, v, S) { const L = lengths(pen, v?.L, null, 16), E = four(pen, v?.E, S.old, S.add); return { L, E }; }
    },
    3: {                                     /* a long song: a mark, how many places, the part of each place, and the parts. A part: its length, 4 tapped rhythms, 16 lengths, 4 counts, and the changes */
      open(d) { const row = d.slice(2, 2 + d[1]), parts = []; for (let i = 2 + d[1]; d[i];) { const q = d.slice(i, i + d[i]), b = bytes(q.slice(5, 15)); parts.push({ R: q.slice(1, 5), L: b.slice(0, 16), E: split(q.slice(15), b.slice(16)).map(l => l.map(change)) }); i += d[i]; } return { mark: d[0], row, parts }; },
      shut: v => [v.mark, v.row.length, ...v.row, ...v.parts.flatMap(q => { const e = q.E.flatMap(l => l.map(number)); return [15 + e.length, ...q.R, ...words([...q.L, ...q.E.map(l => l.length)]), ...e]; })],
      pass(pen, v, S) {
        const n = pen.put(7, 7, v?.row.length, [0]), row = [], parts = []; let top = -1; for (let i = 0; i < n; i++) { const x = v?.row[i], w = row[i - 1] ?? 99, fresh = pen.put(8, 1, +(x === top + 1), [0, i ? 1 : 0, w === top ? 1 : 2]); row.push(fresh ? top + 1 : pen.put(9, 6, x, [0, w, row[i - 2] ?? 99])); top = Math.max(top, row[i]); }
        for (let k = 0; k <= top; k++) { const q = v?.parts[k], R = []; for (let c = 0; c < 4; c++) R.push(pen.put(10, 1, +(q?.R[c] > 0), [c]) ? pen.put(11, 16, q?.R[c], [c]) : 0); const L = lengths(pen, q?.L, parts[k - 1]?.L, 16); parts.push({ R, L, E: four(pen, q?.E, S.old, S.add) }); } return { mark: 0x5354, row, parts };
      }
    },
    9: {                                     /* another version of one sound: which one, its 12 settings, its random number, its tapped rhythm, 4 lengths, its changes, and 22 numbers if it has a sound of its own */
      open(d) { const n = d[0] >> 12 & 1 ? 22 : 0; return { H: d.slice(0, 15), L: bytes(d.slice(15, 17)), e: d.slice(17, d.length - n).map(change), own: d.slice(d.length - n, d.length) }; }, shut: v => [...v.H, ...words(v.L), ...v.e.map(number), ...v.own],
      pass(pen, v, S) { const H = plain(pen, 40, v?.H), c = H[0] & 3, L = lengths(pen, v?.L, null, 4), e = sound(pen, c, v?.e, S.old[c], S.old[1][0], S.old[c === 1 ? 0 : 2][0]); S.old[c].unshift(e); return { H, L, e, own: H[0] >> 12 & 1 ? plain(pen, 41, v?.own) : [] }; }
    },
    6: text, 33: text,
    34: {                                    /* where the lyrics are. The words are not in the link: the page gets them from LRCLIB. Two numbers: which lyrics; how many lines; the steps in a second, times 2048;
                                                for each line, how far it starts from where its time says, in half steps, from the line before it, or 0x8000 if it is not in this song; and the length of each line in steps */
      open: d => ({ id: d.slice(0, 2), n: d[2], rate: d[3], D: d.slice(4, 4 + d[2]), L: d.slice(4 + d[2]) }), shut: v => [...v.id, v.n, v.rate, ...v.D, ...v.L],
      pass(pen, v) {
        const id = [0, 1].map(i => pen.put(30, 16, v?.id[i], [i])), n = pen.put(31, 8, v?.n, [0]), rate = pen.put(31, 16, v?.rate, [1]), D = [], L = [], kinds = []; const near = x => x < 8 || x > 0xFFF7;
        for (let i = 0; i < n; i++) { const x = v?.D[i], k = pen.put(14, 2, v ? x === 0x8000 ? 2 : !x ? 0 : near(x) ? 1 : 3 : 0, [0, mix(kinds[i - 1] ?? 4), mix(kinds[i - 1] ?? 4, kinds[i - 2] ?? 4), mix(i ? 1 : 0)]); kinds.push(k); D.push(k === 2 ? 0x8000 : !k ? 0 : k === 1 ? pen.put(15, 4, x & 15, [0, mix(D[i - 1] & 15)]) << 28 >> 28 & 0xFFFF : pen.put(28, 16, x, [0])); }
        for (let i = 0; i < n; i++) L.push(kinds[i] === 2 ? 0 : pen.put(29, 8, v?.L[i], [0, mix(L[i - 1] ?? 0), mix(L[i - 1] ?? 0, L[i - 2] ?? 0), mix(L[i - 4] ?? 0, 9)])); return { id, n, rate, D, L };
      }
    }
  };
  const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
  function song(pen, P, simply) {            /* P: the pieces, or nothing while reading; simply: number by number, for a song with a strange shape */
    const out = [], S = { old: [[], [], [], []], add: o => o.forEach((l, c) => S.old[c].unshift(l)) }; let size = 0;
    for (let i = 0; ; i++) {
      const q = P?.[i], k = pen.put(1, 7, q ? q[0] : 0, [out.at(-1)?.[0] || 0]); if (!k) return out; const W = WAYS[k]; let v = null; if (q && W && !simply) try { v = W.open(q[1]); if (!same(W.shut(v), q[1])) v = null; } catch (e) { v = null; }
      const d = W && pen.put(5, 1, v ? 1 : 0, [k]) ? W.shut(W.pass(pen, v, S)) : plain(pen, k, q?.[1]); if ((size += 2 + d.length) > 4080) throw new Error('cut'); out.push([k, d]);
    }
  }
  const pieces = a => { const P = []; for (let i = 0; i + 2 <= a.length && a[i]; i += 2 + a[i + 1]) P.push([a[i], [...a.slice(i + 2, i + 2 + a[i + 1])]]); return P; }, flat = P => P.flatMap(([k, d]) => [k, d.length, ...d]);
  /* before the first letter, both pages read three made-up songs. So they know already how a song looks */
  const BEFORE = 'zVUVwV7zh4lcbRp8LWSvSt4cnx7KEuLv8AozAfuhUAKWu4gUSoi68WPaHAoxe4xPspQb48OeSGsauQvkvRazaQOLVsNGdqAhKehcPfNCNq0whzlTgwswFKupypCEXhGyy1ZdCQKQwLLpSPe4AYVjnvlyMS0VaX344HjR70QgKC9583fup2uN3N7nNxW5hXTg6WwiE3c4gPOChZ5wKKtgjQx2t6sxVEW5niLsQONxJDVw0XDwQX3dgv60j1lk7sbfByNNqfoLOuWZoS5BDGS3xtJBBPkTE6rZtW2gfgxi56IVHhClGQ0hEqGN2a0pHgAWHU31drmaRBCWPiypdDbfYKstqQ6ti4wo9ACX8m3fYqgU3Q9JNfVrhpJpZijYNlvYAe6Ncwh9Jkc5MEvxPuMq86xfQAx9FzZR0FDC9WODiDx0a0rlI4mvymFk9H5bk8awyAXEJ6KeDnADZ7iBoOLbLKkJrhsol9jZZDNlv1qK4ze3K8gBStkrawJkDBG0U2LPhV3BEVbUxQsN4Mr2N6P0XGuVg04ZgDfhPwMh4aQ9lHk8KDEFG3tAVZ93jVuf4U1DzSExy81bYrrhp4Aw5DCrDrL69WBtipTP8mQrMW8tOj8br6stLmaonuSSUarBx8JTQMJEFLBZvWT5tgkxs6ZQLTLGKFlo3On6nZwR4kzs';
  let ready = null; const book = () => { if (!ready) { const b = new Book(), pen = new Pen(b, BEFORE); if (BEFORE) for (let i = 0; i < 3; i++) song(pen); ready = b; } return new Book(ready); };
  const check = a => { let h = 7; for (const n of a) h = Math.imul(h ^ n, 0x01000193) >>> 0; h ^= h >>> 15; return ABC[(h >>> 0) % 62] + ABC[Math.floor((h >>> 0) / 62) % 62]; };
  return {
    make(numbers) { const P = pieces(numbers), write = simply => { const pen = new Pen(book()); song(pen, P, simply); return KIND + check(flat(P)) + pen.end(); }, t = (() => { try { return write(false); } catch (e) { return ''; } })(); return t && Link.read(t) ? t : write(true); },   /* it reads its own link, to be sure */
    /* gives the numbers, or null: a letter is wrong, or the end of the link is not there */
    read(text) { if (!/^1[0-9A-Za-z]{3,12000}$/.test(text)) return null; try { const a = flat(song(new Pen(book(), text.slice(3)))); return check(a) === text.slice(1, 3) ? a : null; } catch (e) { return null; } },
    before(list) { const pen = new Pen(new Book()); for (const a of list) song(pen, pieces(a)); return pen.end(); }   /* makes the text BEFORE. Only for test/link.cjs */
  };
})();
