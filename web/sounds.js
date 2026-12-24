/* More sounds and drum kits. They are only numbers, and the page sends them with a song, so a new sound needs no new firmware. An SP-1 that has only the settings plays the built-in sound "from" instead.
   n: 1 if it is an FM sound, + 16 * its wave (0 saw, 1 pulse, 2 organ, 3 its own wave h), + 256 * the speed of the FM; the depth of the FM, its rest and its time; attack (in tenths of a ms), decay, sustain, release; the filter: octaves from 1 kHz, how far it opens,
   its attack (in tenths of a ms) and its decay, its resonance; the length of a note; chorus, echo and level. Most of them are in thousandths. See data_use() in core.c. h: the overtones of an own wave, 0 to 255
   A kit has 20 numbers: 6 for the kick, 7 for the snare, 3 for the hat and 4 for the clap */
const Sounds = (() => {
  const LIST = [
    { name: 'Acid', the: 'acid bass', from: 0, n: [0, 0, 0, 10, 20, 300, 250, 50, -1600, 2600, 10, 140, 980, 600, 0, 140, 1180] },
    { name: 'Sub', the: 'sub bass', from: 0, n: [1, 170, 120, 200, 40, 900, 750, 100, 500, 800, 10, 120, 0, 950, 0, 0, 610] },
    { name: 'Fuzz', the: 'fuzz bass', from: 0, n: [48, 0, 0, 10, 20, 500, 650, 80, -100, 1700, 20, 240, 250, 880, 100, 40, 1500], h: [255, 150, 230, 128, 180, 115, 155, 100, 115, 80, 90, 60, 60, 45, 40, 30, 26, 20, 16, 12, 10, 8, 6, 4] },
    { name: 'Stab', the: 'stab sound', from: 1, n: [0, 0, 0, 10, 20, 420, 0, 220, -900, 2400, 20, 160, 300, 900, 500, 550, 1240] },
    { name: 'Harp', the: 'harp', from: 1, n: [48, 0, 0, 10, 12, 1500, 0, 700, 600, 2200, 10, 300, 40, 950, 120, 260, 750], h: [255, 120, 85, 50, 34, 24, 18, 12, 9, 7, 5, 4, 3, 2, 2, 1, 1, 1, 0, 0, 0, 0, 0, 0] },
    { name: 'Piano', the: 'piano', from: 2, n: [1, 340, 100, 550, 15, 2600, 0, 550, 1600, 1200, 10, 350, 0, 1000, 180, 220, 710] },
    { name: 'Bells', the: 'bells', many: 1, from: 3, n: [769, 230, 20, 300, 10, 2300, 0, 1200, 3400, 0, 10, 200, 0, 900, 200, 340, 380] },
    { name: 'Flute', the: 'flute', from: 4, n: [48, 0, 0, 10, 550, 300, 860, 120, 2200, 0, 10, 200, 0, 960, 160, 200, 530], h: [255, 92, 48, 16, 9, 5, 3, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0] },
    { name: 'Pad', the: 'pad', from: 5, n: [16, 0, 0, 10, 4500, 1200, 880, 1300, -700, 1000, 6000, 1600, 200, 1020, 1000, 200, 440] },
    { name: 'Choir', the: 'choir', from: 5, n: [48, 0, 0, 10, 1300, 900, 900, 600, 1600, 500, 1500, 900, 0, 1020, 1000, 160, 450], h: [178, 217, 255, 204, 115, 64, 41, 41, 56, 71, 56, 31, 16, 10, 8, 6, 5, 5, 4, 3, 2, 2, 1, 1] },
    { name: 'Lead', the: 'lead', from: 6, n: [0, 0, 0, 10, 80, 800, 760, 160, 600, 1500, 120, 350, 550, 950, 400, 320, 500] },
    { name: 'Voice', the: 'voice', from: 6, n: [48, 0, 0, 10, 380, 600, 900, 150, 1400, 700, 400, 500, 0, 980, 380, 260, 510], h: [255, 230, 180, 76, 31, 18, 20, 36, 41, 26, 13, 8, 5, 3, 2, 2, 1, 1, 0, 0, 0, 0, 0, 0] },
    { name: 'Reed', the: 'clarinet', from: 6, n: [48, 0, 0, 10, 300, 400, 860, 120, 700, 900, 300, 300, 0, 960, 120, 200, 590], h: [255, 10, 190, 13, 128, 15, 51, 13, 46, 10, 26, 8, 15, 5, 10, 3, 6, 2, 4, 1, 2, 0, 1, 0] },
    { name: 'Pulse', the: 'pulse sound', from: 7, n: [16, 0, 0, 10, 20, 500, 450, 70, -900, 2200, 10, 150, 380, 800, 100, 120, 910] }
  ];
  const KITS = [
    { name: 'Dusty', n: [1600, 400, 300, 100, 80, 950, 170, 300, 350, 100, 850, 160, 1200, 5200, 45, 600, 900, 450, 220, 850] },
    { name: 'Box', n: [1200, 180, 220, 100, 40, 950, 240, 250, 300, 60, 800, 100, 3200, 9500, 30, 750, 1600, 600, 100, 850] },
    { name: 'Arena', n: [2200, 450, 850, 280, 70, 950, 165, 900, 450, 200, 850, 500, 1300, 6000, 120, 650, 900, 500, 500, 1000] },
    { name: 'Wood', n: [1800, 150, 160, 350, 60, 900, 620, 150, 700, 50, 350, 50, 3500, 10000, 26, 1200, 1900, 850, 60, 850] }
  ];
  const DRUM = 8, SOUND = 5, CHORD = 2, NUM = 12, words = h => Array.from({ length: 12 }, (_, k) => h[2 * k] | h[2 * k + 1] << 8), same = (a, b) => !!a && !!b && a.length === b.length && a.every((v, i) => v === b[i]);
  const slot = n => n[0] & 1 || n[0] >> 4 < 3 ? -1 : (n[0] >> 4) - 3, flat = n => slot(n) < 0 ? n : [n[0] & 15 | 48 | n[0] >> 8 << 8, ...n.slice(1)];   /* which own wave a sound has; the numbers without this */
  return {
    LIST, KITS,
    /* which one of these is the own sound a = [kind, from, numbers] of a song with the waves w? */
    find: (a, w) => !a ? null : a[0] === 1 ? KITS.find(k => same(k.n, a.slice(2))) || null : LIST.find(q => q.from === a[1] && same(q.n, flat(a.slice(2))) && (!q.h || same(q.h, w?.[slot(a.slice(2))]))) || null,
    /* what the synth must know to give channel c another sound. q: one of LIST or KITS, a number below 8 for a built-in sound, or 8 to 11 for a built-in kit. v: the song. null = both own waves are in use */
    pieces(c, q, v) {
      if (typeof q === 'number') return q < DRUM ? [4, 2, c, q] : [4, 2, c, DRUM, 8, 2, c * NUM + CHORD, 3 * (q - DRUM) + 1];
      if (KITS.includes(q)) return [4, 22, c | 256, DRUM, ...q.n].map(n => n & 65535);
      let i = -1; if (q.h) { const busy = [0, 1].filter(i => [0, 1, 2, 3].some(k => k !== c && v.x?.[k]?.[0] === 0 && slot(v.x[k].slice(2)) === i) || (v.v || []).some(r => r[0] >> 12 & 1 && r[r.length - 22] === 1 && slot(r.slice(-20)) === i));   /* also those of the versions that do not play now */
      i = busy.find(i => same(v.w?.[i], q.h)) ?? [0, 1].find(i => !busy.includes(i)) ?? -1; if (i < 0) return null; }
      return [...i < 0 ? [] : [7, 13, i, ...words(q.h)], 4, 19, c, q.from, ...i < 0 ? q.n : [q.n[0] + 16 * i, ...q.n.slice(1)]].map(n => n & 65535);
    }
  };
})();
