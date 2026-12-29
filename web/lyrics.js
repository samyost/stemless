/* The lyrics of a recording. This file finds the name of the song in the sound file, asks LRCLIB for the words, and says when each word is sung.
   Only the artist, the title and the album go to LRCLIB, never the recording.
   A line is { t: its time in seconds, text, e: its end if somebody wrote it down, w: [[word, time], ...] if the words have times } */
const Lyrics = (() => {
  /* ---------- the tags in the sound file: MP3, FLAC, M4A, Ogg, Opus and WAV ---------- */
  const chars = (b, i, n) => String.fromCharCode(...b.subarray(i, i + n)), big = (b, i) => (b[i] << 24 | b[i + 1] << 16 | b[i + 2] << 8 | b[i + 3]) >>> 0, little = (b, i) => (b[i + 3] << 24 | b[i + 2] << 16 | b[i + 1] << 8 | b[i]) >>> 0, seven = (b, i) => (b[i] & 127) << 21 | (b[i + 1] & 127) << 14 | (b[i + 2] & 127) << 7 | b[i + 3] & 127;
  const read = (b, code = 'utf-8') => { try { return new TextDecoder(code).decode(b).replace(/^\uFEFF/, '').replace(/\0+$/, '').trim(); } catch (e) { return ''; } };
  const coded = (b, c) => read(b, c === 1 ? b[0] === 0xFE ? 'utf-16be' : 'utf-16le' : ['windows-1252', '', 'utf-16be'][c] || 'utf-8');
  const stop = (b, i, c) => { if (c === 1 || c === 2) { while (i + 1 < b.length && (b[i] || b[i + 1])) i += 2; return [i, i + 2]; } while (i < b.length && b[i]) i++; return [i, i + 1]; };   /* where a text ends, and where the next thing starts */
  const put = (o, k, v) => { if (v && !o[k]) o[k] = v; }, stamp = t => `${String(t / 60 | 0).padStart(2, '0')}:${(t % 60).toFixed(2).padStart(5, '0')}`;
  const FRAME = { TIT2: 'title', TT2: 'title', TPE1: 'artist', TP1: 'artist', TPE2: 'band', TP2: 'band', TALB: 'album', TAL: 'album', USLT: 'lyrics', ULT: 'lyrics', SYLT: 'timed', SLT: 'timed' };
  function id3(b, at, o) {
    const v = b[at + 3], flags = b[at + 5]; let i = at + 10, end = Math.min(b.length, i + seven(b, at + 6)); if (flags & 128 && v < 4) { const q = []; for (let k = i; k < end; k++) { q.push(b[k]); if (b[k] === 255 && !b[k + 1]) k++; } b = Uint8Array.from(q); i = 0; end = b.length; }
    if (flags & 64 && v > 2) i += v === 3 ? 4 + big(b, i) : seven(b, i); const id = v === 2 ? 3 : 4, head = v === 2 ? 6 : 10, name = i => /^[A-Z0-9]+$/.test(chars(b, i, id));
    while (i + head < end && name(i)) {
      let n = v === 2 ? b[i + 3] << 16 | b[i + 4] << 8 | b[i + 5] : v === 3 ? big(b, i + 4) : seven(b, i + 4); if (v === 4 && i + head + n < end && b[i + head + n] && !name(i + head + n)) n = big(b, i + 4);   /* some programs write the older kind of size */
      const k = FRAME[chars(b, i, id)], p = b.subarray(i + head, Math.min(end, i + head + n)), c = p[0]; i += head + n; if (!k || p.length < 2) continue;
      if (k === 'lyrics') put(o, k, coded(p.subarray(stop(p, 4, c)[1]), c)); else if (k === 'timed') { if (p[4] === 2) put(o, k, sylt(p, c)); } else put(o, k, coded(p.subarray(1), c).split('\0')[0].trim());
    }
  }
  function sylt(p, c) {                        /* words with their times: here they become the usual text with times */
    let i = stop(p, 6, c)[1], s = '', fresh = true; while (i < p.length - 4) { const [e, n] = stop(p, i, c), w = c === 1 && p[i] !== 0xFF && p[i] !== 0xFE ? read(p.subarray(i, e), 'utf-16le') : new TextDecoder(['windows-1252', 'utf-16le', 'utf-16be', 'utf-8'][c] || 'utf-8').decode(p.subarray(i, e)).replace(/^\uFEFF/, ''), t = stamp(big(p, n) / 1000); i = n + 4; if (/^[\r\n]/.test(w)) fresh = true; const x = w.replace(/[\r\n]/g, ''); if (x) { s += fresh ? `\n[${t}]<${t}>${x}` : `<${t}>${x}`; fresh = false; } if (/[\r\n]$/.test(w)) fresh = true; } return s;
  }
  const COMMENT = { TITLE: 'title', ARTIST: 'artist', ALBUMARTIST: 'band', 'ALBUM ARTIST': 'band', ALBUM: 'album', LYRICS: 'lyrics', UNSYNCEDLYRICS: 'lyrics', 'UNSYNCED LYRICS': 'lyrics', SYNCEDLYRICS: 'timed', 'SYNCED LYRICS': 'timed' };
  function comments(b, i, o) { i += 4 + little(b, i); let n = little(b, i); i += 4; while (n-- > 0 && i + 4 < b.length) { const l = little(b, i), x = b.subarray(i + 4, i + 4 + l), e = x.indexOf(61); i += 4 + l; if (e > 0 && e < 40) put(o, COMMENT[chars(x, 0, e).toUpperCase()] || 'other', l < 2e5 ? read(x.subarray(e + 1)) : ''); } }
  function flac(b, i, o) { for (i += 4; i + 4 < b.length;) { const k = b[i], n = b[i + 1] << 16 | b[i + 2] << 8 | b[i + 3]; if ((k & 127) === 4) comments(b, i + 4, o); if (k & 128) return; i += 4 + n; } }
  function ogg(b, o) { const q = []; let n = 0; for (let i = 0; i + 27 < b.length && n < 2 && chars(b, i, 4) === 'OggS';) { const s = b[i + 26]; let d = i + 27 + s; for (let k = 0; k < s; k++) { const l = b[i + 27 + k]; if (n === 1) q.push(...b.subarray(d, d + l)); d += l; if (l < 255) n++; } i = d; } const p = Uint8Array.from(q); if (chars(p, 1, 6) === 'vorbis') comments(p, 7, o); else if (chars(p, 0, 8) === 'OpusTags') comments(p, 8, o); }
  function mp4(b, o) {
    const W = { '\xA9nam': 'title', '\xA9ART': 'artist', aART: 'band', '\xA9alb': 'album', '\xA9lyr': 'lyrics' }, box = (i, to, f) => { while (i + 8 <= to) { let n = big(b, i), h = 8; const k = chars(b, i + 4, 4); if (n === 1) { n = big(b, i + 8) * 2 ** 32 + big(b, i + 12); h = 16; } if (!n) n = to - i; if (n < h) return; f(k, i + h, Math.min(to, i + n)); i += n; } }, into = (path, i, to, f) => path.length ? box(i, to, (k, x, y) => { if (k === path[0]) into(path.slice(1), k === 'meta' ? x + 4 : x, y, f); }) : f(i, to);
    into(['moov', 'udta', 'meta', 'ilst'], 0, b.length, (i, to) => box(i, to, (k, x, y) => { if (W[k]) into(['data'], x, y, (x, y) => put(o, W[k], read(b.subarray(x + 8, y)))); }));
  }
  function wav(b, o) { for (let i = 12; i + 8 < b.length;) { const k = chars(b, i, 4), n = little(b, i + 4); if (/^id3 $/i.test(k) && chars(b, i + 8, 3) === 'ID3') id3(b, i + 8, o); if (k === 'LIST' && chars(b, i + 8, 4) === 'INFO') for (let j = i + 12; j + 8 < Math.min(b.length, i + 8 + n);) { const l = little(b, j + 4), w = { INAM: 'title', IART: 'artist', IPRD: 'album' }[chars(b, j, 4)]; if (w) put(o, w, read(b.subarray(j + 8, j + 8 + l)).split('\0')[0]); j += 8 + l + (l & 1); } i += 8 + n + (n & 1); } }
  function fromName(name) {                    /* a file without tags: "Artist - Title.mp3", "01 Artist - Title.mp3" or "01-artist_name-title.mp3" */
    let s = name.replace(/\.[^.]{1,5}$/, ''); const under = !/\s[-\u2013\u2014]\s/.test(s) && /_/.test(s) && /-/.test(s); s = s.replace(/_/g, ' ').replace(/\s+/g, ' ').trim(); const p = s.split(under ? /-/ : /\s[-\u2013\u2014]\s/).map(t => t.trim()).filter(Boolean);
    while (p.length > 1 && /^\d{1,3}\.?$/.test(p[0])) p.shift(); if (under) while (p.length > 2 && /^([0-9a-f]{8}|repack|web|cd|flac|mp3|\d{4})$/i.test(p.at(-1))) p.pop(); p[0] = p[0].replace(/^(\d{1,3}\.|0\d)\s*(?=\D)/, ''); return p.length > 1 ? { artist: p[0], title: p.slice(1).join(' - ') } : { title: p[0] };
  }
  function tags(b, name) {
    const o = {}; try { let i = 0; if (chars(b, 0, 3) === 'ID3') { id3(b, 0, o); i = 10 + seven(b, 6); } const k = chars(b, i, 4); k === 'fLaC' ? flac(b, i, o) : k === 'OggS' ? ogg(b, o) : k === 'RIFF' ? wav(b, o) : chars(b, 4, 4) === 'ftyp' ? mp4(b, o) : 0; const e = b.length - 128; if (e > 0 && chars(b, e, 3) === 'TAG') { const t = (i, n) => read(b.subarray(e + i, e + i + n), 'windows-1252').split('\0')[0].trim(); put(o, 'title', t(3, 30)); put(o, 'artist', t(33, 30)); put(o, 'album', t(63, 30)); } } catch (e) {}
    put(o, 'artist', o.band); const f = fromName(name); if (!o.title) { o.title = f.title; o.artist = o.artist || f.artist; o.guess = true; } return { artist: o.artist || '', title: o.title || '', album: o.album || '', text: o.timed || o.lyrics || '', guess: !!o.guess };
  }

  /* ---------- a text with times, as in a lyrics file: [01:23.45] in front of each line, and sometimes <01:23.45> in front of each word ---------- */
  function parse(text) {
    const T = /^\s*\[(\d+):(\d+(?:[.:]\d+)?)\]/, sec = (m, s) => m * 60 + +s.replace(':', '.'), lines = [], plain = []; let off = 0;
    for (const row of String(text || '').split(/\r\n?|\n/)) {
      const o = row.match(/^\s*\[offset:\s*([+-]?\d+)/i); if (o) { off = -o[1] / 1000; continue; } let s = row; const at = []; for (let m; (m = s.match(T)); s = s.slice(m[0].length)) at.push(sec(m[1], m[2]));
      if (!at.length) { if (row.trim() && !/^\s*\[.*\]\s*$/.test(row)) plain.push({ text: row.trim() }); continue; }   /* a row like [Chorus] is not sung */
      const w = [], parts = s.split(/<(\d+:\d+(?:[.:]\d+)?)>/); if (parts.length > 2) for (let i = 1; i < parts.length; i += 2) { const [m, x] = parts[i].split(/:(.*)/); if (parts[i + 1].trim()) w.push([parts[i + 1], sec(m, x)]); else if (i === parts.length - 2) w.end = sec(m, x); }
      s = parts.filter((_, i) => !(i % 2)).join('').replace(/\s+/g, ' ').trim(); at.forEach((t, k) => lines.push({ t, text: s, ...!k && w.length ? { w, e: w.end } : {} }));
    }
    if (!lines.some(l => l.text)) return { timed: false, lines: plain }; lines.sort((a, b) => a.t - b.t); const out = []; for (const l of lines) { if (l.text) out.push({ ...l, t: l.t + off, ...l.w ? { w: l.w.map(([a, t]) => [a, t + off]), e: l.e === undefined ? undefined : l.e + off } : {} }); else if (out.length && out.at(-1).e === undefined) out.at(-1).e = l.t + off; } return { timed: true, lines: out };   /* a time without words is the end of the line before it */
  }

  /* the newer format of LRCLIB: each line has a start and an end in milliseconds, and sometimes its words have them too */
  function sheet(y) {
    const rows = String(y || '').split(/\r?\n/), a = rows.findIndex(r => /^lines:\s*$/.test(r)), out = []; let l = null, w = null, base = -1; const value = v => { v = v.trim(); if (v[0] === '"') try { return JSON.parse(v); } catch (e) {} return v[0] === "'" ? v.slice(1, -1).replace(/''/g, "'") : v; };
    if (a >= 0) for (const r of rows.slice(a + 1)) { if (/^[^\s-]/.test(r)) break; const m = r.match(/^(\s*)(-\s+)?(\w+):(.*)$/); if (!m) continue; if (m[2]) { if (base < 0) base = m[1].length; if (m[1].length <= base) { l = {}; out.push(l); w = null; } else if (l?.words) l.words.push(w = {}); } if (!l) continue; if (m[3] === 'words') { l.words = []; w = null; continue; } if (w && !m[2] && m[1].length <= base + 2) w = null; (w || l)[m[3] === 'word' ? 'text' : m[3]] = value(m[4]); }
    const lines = out.filter(l => l.text && +l.start_ms >= 0).map(l => { const W = (l.words || []).filter(w => w.text && +w.start_ms >= 0), q = W.length > 1 ? cut(l.text, W.map(w => w.text)) : null; return { t: l.start_ms / 1000, text: l.text, e: +l.end_ms > +l.start_ms ? l.end_ms / 1000 : undefined, ...q ? { w: q.map((x, i) => [x, W[i].start_ms / 1000]) } : {} }; }); return lines.length ? { timed: true, lines } : null;
  }
  function cut(text, list) { const at = []; let i = 0; for (const w of list) { const k = text.indexOf(w.trim(), i); if (k < 0) return null; at.push(k); i = k + w.trim().length; } at[0] = 0; return at.map((k, j) => text.slice(k, at[j + 1])); }   /* the line in pieces, one for each word, with the spaces */

  /* ---------- LRCLIB ---------- */
  const flat = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/['\u2018\u2019`\u00b4]/g, '').replace(/&/g, ' and ').replace(/[^\p{L}\p{N}]+/gu, ' ').trim(), EXTRA = 'remaster|version|edit|mix|live|feat|ft\\b|with |bonus|mono|stereo|deluxe|explicit|clean|official|video|audio|lyric|from ';
  const short = s => (s || '').replace(new RegExp(`\\s*[([][^)\\]]*(${EXTRA})[^)\\]]*[)\\]]`, 'gi'), '').replace(new RegExp(`\\s+-\\s+[^-]*(${EXTRA})[^-]*$`, 'i'), '').replace(/\s+(feat|ft|featuring)\.?\s.*$/i, '').trim(), first = s => short((s || '').split(/\0|;|\s\/\s|,\s/)[0]);
  const alike = (a, b) => { a = flat(short(a)); b = flat(short(b)); return !!a && !!b && (a === b || a.replace(/^the /, '') === b.replace(/^the /, '') || a.length > 3 && b.length > 3 && (a.includes(b) || b.includes(a))); };
  let named = true;                            /* LRCLIB asks each program to say its name. If a browser refuses this, the page asks without it */
  async function ask(path) {
    for (;;) { const c = new AbortController(), t = setTimeout(() => c.abort(), 15000); try { const r = await fetch('https://lrclib.net/api/' + path, { signal: c.signal, ...named ? { headers: { 'Lrclib-Client': 'Stemless (https://github.com/samyost/stemless)' } } : {} }); if (r.status === 404) return []; if (!r.ok) throw new Error('busy'); return await r.json(); } catch (e) { if (named && e instanceof TypeError) { named = false; continue; } throw e.message === 'busy' ? e : new Error('net'); } finally { clearTimeout(t); } }
  }
  const taken = r => ({ id: r.id, artist: r.artistName, title: r.trackName, none: !!r.instrumental && !r.syncedLyrics && !r.plainLyrics, ...r.syncedLyrics && sheet(r.lyricsfile) || parse(r.syncedLyrics || r.plainLyrics) });
  const get = async (id, ask_ = ask) => { const r = await ask_('get/' + id); return r?.id ? taken(r) : null; };   /* the lyrics with this number, for a song from a link */
  /* q: artist, title, seconds. The best answers first: words with times, and a recording that is as long as this one. An empty list: LRCLIB does not know the song */
  async function find(q, get = ask) {
    const seen = new Set(), tries = [[q.title, q.artist], [short(q.title), first(q.artist)], [short(q.title), first(q.artist).split('/').find(x => x.length > 3) || ''], [short(q.title), '']].filter(([t, a], i) => { const k = flat(t) + '|' + flat(a); if (!t || seen.has(k) || i > 1 && !a && !q.artist) return false; seen.add(k); return true; });
    for (const [t, a] of tries) {
      const l = await get('search?' + new URLSearchParams(a ? { track_name: t, artist_name: a } : { q: `${first(q.artist)} ${t}`.trim() })), far = r => q.seconds && r.duration ? Math.abs(r.duration - q.seconds) : 5;
      const good = (Array.isArray(l) ? l : []).filter(r => r && (r.syncedLyrics || r.plainLyrics || r.instrumental) && alike(r.trackName, q.title) && (!q.artist || alike(r.artistName, first(q.artist)))), rank = r => (r.instrumental ? 6 : r.syncedLyrics ? 0 : 4) + (far(r) < 3 ? 0 : far(r) < 8 ? 1 : far(r) < 25 ? 2 : 3);
      if (good.length) return good.sort((a, b) => rank(a) - rank(b) || far(a) - far(b)).slice(0, 6).map(r => ({ ...taken(r), far: far(r) }));
    }
    return [];
  }

  /* ---------- when is each word sung? ear.on: how probable a singer is, ear.fps times a second. ear.go: how probable it is that a sung note starts, two times as often ---------- */
  function syllables(w) {
    const s = flat(w).replace(/ /g, ''); if (!s) return 0; const han = (s.match(/[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]/g) || []).length; if (han) return han; if (/^\d+$/.test(s)) return s.length * 1.3;
    if (/[\u0400-\u04ff]/.test(s)) return Math.max(1, (s.match(/[\u0430\u0435\u0451\u0438\u043e\u0443\u044b\u044d\u044e\u044f\u0456\u0457\u0454]/g) || []).length); if (!/[a-z]/.test(s)) return Math.max(1, s.length / 2.5);
    let n = (s.match(/[aeiouy]+/g) || []).length; if (/[^aeiouy]e$/.test(s) && !/[^aeiouy]le$/.test(s) && n > 1) n--; if (/[^aeiouytd]ed$/.test(s) && n > 1) n--; if (/[^aeiouysxz]es$/.test(s) && !/(ch|sh|g|c)es$/.test(s) && n > 1) n--; return Math.max(1, n);
  }
  const OPEN = /[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff]/, words = t => /[\u3040-\u30ff\u3400-\u9fff]/.test(t) && !/\s/.test(t.trim()) ? [...t] : OPEN.test(t) && Intl.Segmenter ? [...new Intl.Segmenter('th', { granularity: 'word' }).segment(t)].map(w => w.segment) : t.match(/\s*\S+\s*/g) || [],   /* some languages have no spaces between the words */
     size = l => (l.w ? l.w.map(w => w[0]) : words(l.text)).reduce((n, w) => n + syllables(w), 0) || 1;
  const sums = a => { const p = new Float64Array(a.length + 1); for (let i = 0; i < a.length; i++) p[i + 1] = p[i] + a[i]; return p; };
  /* how well the times fit the singer if all of them move by d seconds: somebody must sing in the lines, and the singer must start where a line starts */
  function match(lines, ear, far = 0, wide = 12) {   /* far: how much longer or shorter the other recording is. If both are equally long, a small move is much more probable */
    const P = ear.sum = ear.sum || sums(ear.on), f = ear.fps, n = ear.on.length, mean = (a, b) => { const i = Math.max(0, Math.min(n, Math.round(a * f))), j = Math.max(0, Math.min(n, Math.round(b * f))); return j > i ? (P[j] - P[i]) / (j - i) : 0; }, all = P[n] / n;
    const L = lines.map((l, i) => [l.t, Math.min(lines[i + 1] ? lines[i + 1].t : 1e9, l.e ?? 1e9, l.t + size(l) * .33 + .5)]), len = L.reduce((s, [a, b]) => s + b - a, 0) || 1, cover = d => L.reduce((s, [a, b]) => s + (b - a) * mean(a + d, b + d), 0) / len - all, edge = d => L.reduce((s, [a]) => s + mean(a + d, a + d + .7) - mean(a + d - .7, a + d - .04), 0) / L.length;
    const try_ = (from, to, by, g) => { let b = [-9, 0]; for (let d = from; d <= to + 1e-6; d += by) { const v = g(d); if (v > b[0]) b = [v, d]; } return b; }, score = d => cover(d) + .8 * edge(d) - .004 * Math.abs(d); let [good, d] = try_(-wide, wide, .1, score); const [g0, d0] = try_(-.6, .6, .1, score); if (g0 > (far < 2.5 ? .8 : .95) * good) d = d0;
    const [, e] = try_(d - .5, d + .5, .04, d => edge(d) + .3 * cover(d)); return { good, move: e, still: score(0) };
  }
  /* the answers of LRCLIB against this recording: which one fits, and by how many seconds must it move? */
  function choose(list, ear) {
    let best = null; for (const c of list) { if (!c.lines.length) continue; if (!c.timed) { best = best || { ...c, fits: true, move: 0, lines: guess(c.lines, ear) }; continue; } const m = match(c.lines, ear, c.far), hit = m.good > .22, move = hit && (Math.abs(m.move) < 1.5 || m.good > 1.35 * m.still) ? m.move : 0, v = m.good - .01 * Math.min(10, c.far || 0); if (!best || !best.timed || v > best.v) best = { ...c, v, move, fits: hit || (c.far || 0) < 3 }; } return best;
  }
  /* each line gets its words with their times. A line starts where the singer starts near its time, and the words share the time in which somebody sings */
  function place(lines, ear, move = 0) {
    const f = ear.fps, n = ear.on.length, P = ear.sum = ear.sum || sums(ear.on), mean = (a, b) => { const i = Math.max(0, Math.min(n, Math.round(a * f))), j = Math.max(0, Math.min(n, Math.round(b * f))); return j > i ? (P[j] - P[i]) / (j - i) : 0; }, go = t => { let m = 0; for (let i = Math.max(0, Math.round((t - .05) * 2 * f)); i <= (t + .05) * 2 * f && i < ear.go.length; i++) m = Math.max(m, ear.go[i]); return m; };
    const near = (t, w, cost, g) => { let b = [-9, t]; for (let d = -w; d <= w + 1e-6; d += .03) { const v = g(t + d) - cost * Math.abs(d); if (v > b[0]) b = [v, t + d]; } return b[1]; }, S = lines.map(l => l.w ? l.w[0][1] + move : near(l.t + move, .36, .5, t => mean(t, t + .5) - mean(t - .5, t - .03) + .4 * go(t)));
    for (let i = 1; i < S.length; i++) if (S[i] < S[i - 1] + .2) S[i] = Math.max(lines[i].t + move, S[i - 1] + .2);
    return lines.map((l, i) => {
      const end = Math.min(S[i + 1] ?? 1e9, l.e === undefined ? 1e9 : l.e + move, ear.seconds ?? 1e9); if (l.w) return { s: S[i], e: Math.min(end, l.w.at(-1)[1] + move + .8), w: l.w.map(([a, t]) => [a, t + move]) };
      const W = words(l.text), y = W.map(w => Math.max(.4, syllables(w))), all = y.reduce((a, b) => a + b, 0), most = Math.min(end, S[i] + all * .55 + 1.2), few = Math.min(most, S[i] + all * .2 + .2), A = []; let sum = 0;
      for (let t = S[i]; t < most; t += .02) { const v = ear.on[Math.min(n - 1, Math.max(0, Math.round(t * f)))] || 0; sum += t < few ? .35 + .65 * v : v > .25 ? v : .02; A.push(sum); }   /* A: how much was sung until here */
      let k = 0, done = 0; const w = W.map((x, j) => { while (k < A.length - 1 && A[k] < sum * done / all) k++; done += y[j]; return [x, S[i] + k * .02]; }); let last = A.length - 1; while (last > 1 && A[last - 1] > sum * .985) last--;
      for (let j = 1; j < w.length; j++) { const t = near(w[j][1], .12, 1.2, go); if (t > w[j - 1][1] + .06 && t < end) w[j][1] = t; } return { s: S[i], e: Math.max(w.at(-1)[1] + .15, Math.min(end, S[i] + last * .02 + .1)), w };
    });
  }
  /* a line that starts at s and ends at e, for a song from a link: its words, and where each one starts */
  function spread(l, s, e) { const W = l.w ? l.w.map(w => w[0]) : words(l.text), a = l.w ? l.w.map(w => w[1] - l.w[0][1]) : [], y = W.map(w => Math.max(.4, syllables(w))), all = l.w ? a.at(-1) + .4 : y.reduce((a, b) => a + b, 0); let done = 0; return [W, W.map((_, i) => { const at = l.w ? a[i] : done; done += y[i]; return Math.round((s + (e - s) * at / all) * 10) / 10; })]; }
  /* words without times: all lines share the time in which somebody sings */
  function guess(lines, ear) { const P = sums(ear.on.map(v => v > .3 ? v : 0)), n = ear.on.length, y = lines.map(size), all = y.reduce((a, b) => a + b, 0) || 1; let k = 0, done = 0; return lines.map((l, i) => { while (k < n - 1 && P[k + 1] <= P[n] * done / all) k++; done += y[i]; return { ...l, t: k / ear.fps }; }); }
  return { tags, parse, sheet, find, get, spread, match, choose, place, guess, words, syllables, short };
})();
if (typeof module === 'object') module.exports = Lyrics;
