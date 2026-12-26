/* Z9 Control Center — Draws a QR code as SVG, without any library and without sending the text anywhere: LanMapCore.qrSvg(text, size). */
(() => {
  "use strict";

  function generateQrSvg(text, size = 148) {
    // Compact GF(256) Reed-Solomon QR encoder (ECC Level L, byte mode, version 2..9, up to 230 bytes). "" when too long.
    const bytes = Array.from(new TextEncoder().encode(String(text || "")));
    const versions = [
      { v: 2, sz: 25, dataCw: 34,  ecCw: 10, blocks: 1, align: [6, 18] },
      { v: 3, sz: 29, dataCw: 55,  ecCw: 15, blocks: 1, align: [6, 22] },
      { v: 4, sz: 33, dataCw: 80,  ecCw: 20, blocks: 1, align: [6, 26] },
      { v: 5, sz: 37, dataCw: 108, ecCw: 26, blocks: 1, align: [6, 30] },
      { v: 6, sz: 41, dataCw: 136, ecCw: 18, blocks: 2, align: [6, 34] },
      { v: 7, sz: 45, dataCw: 156, ecCw: 20, blocks: 2, align: [6, 22, 38], verBits: 0x07c94 },
      { v: 8, sz: 49, dataCw: 194, ecCw: 24, blocks: 2, align: [6, 24, 42], verBits: 0x085bc },
      { v: 9, sz: 53, dataCw: 232, ecCw: 30, blocks: 2, align: [6, 26, 46], verBits: 0x09a99 },
    ];
    const spec = versions.find((x) => bytes.length + 2 <= x.dataCw);
    if (!spec) return "";
    const payload = bytes;

    // Build bit stream: mode 0100 (4b), count (8b), payload, terminator, pad
    const bits = [];
    const pushBits = (val, len) => { for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1); };
    pushBits(0b0100, 4);
    pushBits(payload.length, 8);
    for (const b of payload) pushBits(b, 8);
    pushBits(0, Math.min(4, spec.dataCw * 8 - bits.length));
    while (bits.length % 8 !== 0) bits.push(0);
    const codewords = [];
    for (let i = 0; i < bits.length; i += 8) {
      let byte = 0;
      for (let j = 0; j < 8; j++) byte = (byte << 1) | bits[i + j];
      codewords.push(byte);
    }
    let padToggle = 0;
    while (codewords.length < spec.dataCw) {
      codewords.push(padToggle++ % 2 === 0 ? 0xec : 0x11);
    }

    // GF(256) with poly 0x11d
    const exp = new Uint8Array(512);
    const log = new Uint8Array(256);
    let x = 1;
    for (let i = 0; i < 255; i++) {
      exp[i] = x;
      log[x] = i;
      x = (x << 1) ^ (x & 0x80 ? 0x11d : 0);
    }
    for (let i = 255; i < 512; i++) exp[i] = exp[i - 255];
    const gfMul = (a, b) => (a && b ? exp[log[a] + log[b]] : 0);

    // Generator polynomial
    let gen = [1];
    for (let i = 0; i < spec.ecCw; i++) {
      const next = new Array(gen.length + 1).fill(0);
      for (let j = 0; j < gen.length; j++) {
        next[j] ^= gen[j];
        next[j + 1] ^= gfMul(gen[j], exp[i]);
      }
      gen = next;
    }
    const checkOf = (block) => {
      const ec = new Array(spec.ecCw).fill(0);
      for (const cw of block) {
        const factor = cw ^ ec[0];
        ec.shift();
        ec.push(0);
        if (factor) {
          for (let i = 0; i < spec.ecCw; i++) ec[i] ^= gfMul(gen[i + 1], factor);
        }
      }
      return ec;
    };
    const len = spec.dataCw / (spec.blocks || 1);
    const blocks = Array.from({ length: spec.blocks || 1 }, (_, i) => codewords.slice(i * len, (i + 1) * len));
    const interleave = (rows) => rows[0].flatMap((_, i) => rows.map((r) => r[i]));
    const allCw = [...interleave(blocks), ...interleave(blocks.map(checkOf))];
    const allBits = [];
    for (const cw of allCw) {
      for (let i = 7; i >= 0; i--) allBits.push((cw >> i) & 1);
    }

    const sz = spec.sz;
    const mat = Array.from({ length: sz }, () => new Int8Array(sz).fill(-1));
    const isFunc = Array.from({ length: sz }, () => new Uint8Array(sz));
    const setMod = (r, c, v, fn = 1) => {
      if (r >= 0 && r < sz && c >= 0 && c < sz) {
        mat[r][c] = v ? 1 : 0;
        if (fn) isFunc[r][c] = 1;
      }
    };
    const drawFinder = (r0, c0) => {
      for (let r = -1; r <= 7; r++) {
        for (let c = -1; c <= 7; c++) {
          const inB = r >= 0 && r <= 6 && c >= 0 && c <= 6;
          const dark = inB && (r === 0 || r === 6 || c === 0 || c === 6 || (r >= 2 && r <= 4 && c >= 2 && c <= 4));
          setMod(r0 + r, c0 + c, dark ? 1 : 0, 1);
        }
      }
    };
    drawFinder(0, 0);
    drawFinder(0, sz - 7);
    drawFinder(sz - 7, 0);
    for (let i = 8; i < sz - 8; i++) {
      setMod(6, i, i % 2 === 0 ? 1 : 0, 1);
      setMod(i, 6, i % 2 === 0 ? 1 : 0, 1);
    }
    for (const ar of spec.align) {
      for (const ac of spec.align) {
        if ((ar <= 8 && ac <= 8) || (ar <= 8 && ac >= sz - 9) || (ar >= sz - 9 && ac <= 8)) continue;
        for (let r = -2; r <= 2; r++) {
          for (let c = -2; c <= 2; c++) {
            setMod(ar + r, ac + c, (Math.max(Math.abs(r), Math.abs(c)) !== 1) ? 1 : 0, 1);
          }
        }
      }
    }
    // Version information blocks (ISO/IEC 18004, Versions >= 7)
    if (spec.verBits) {
      for (let i = 0; i < 18; i++) {
        const bit = (spec.verBits >> i) & 1;
        const r = Math.floor(i / 3);
        const c = sz - 11 + (i % 3);
        setMod(r, c, bit, 1);
        setMod(c, r, bit, 1);
      }
    }
    // Reserve format info
    for (let i = 0; i < 9; i++) { setMod(8, i, 0, 1); setMod(i, 8, 0, 1); }
    for (let i = 0; i < 8; i++) { setMod(8, sz - 1 - i, 0, 1); setMod(sz - 1 - i, 8, 0, 1); }
    setMod(6, 8, 1, 1);  // the timing lines cross it here
    setMod(8, 6, 1, 1);
    setMod(sz - 8, 8, 1, 1);

    // Place data bits with mask 0 ((r + c) % 2 === 0)
    let bi = 0;
    for (let right = sz - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      const up = ((right + 1) & 2) === 0;
      for (let k = 0; k < sz; k++) {
        const r = up ? sz - 1 - k : k;
        for (let j = 0; j < 2; j++) {
          const c = right - j;
          if (!isFunc[r][c]) {
            const bit = bi < allBits.length ? allBits[bi++] : 0;
            const masked = ((r + c) % 2 === 0) ? (bit ^ 1) : bit;
            mat[r][c] = masked;
          }
        }
      }
    }
    // Format info for ECC L (01) + Mask 0 (000) = 0x77c4 (15 bits)
    const fmt = 0x77c4;
    const fmtBits = Array.from({ length: 15 }, (_, i) => (fmt >> i) & 1);
    const coords1 = [[8, 0], [8, 1], [8, 2], [8, 3], [8, 4], [8, 5], [8, 7], [8, 8], [7, 8], [5, 8], [4, 8], [3, 8], [2, 8], [1, 8], [0, 8]];
    const coords2 = [[sz - 1, 8], [sz - 2, 8], [sz - 3, 8], [sz - 4, 8], [sz - 5, 8], [sz - 6, 8], [sz - 7, 8], [8, sz - 8], [8, sz - 7], [8, sz - 6], [8, sz - 5], [8, sz - 4], [8, sz - 3], [8, sz - 2], [8, sz - 1]];
    for (let i = 0; i < 15; i++) {
      mat[coords1[i][0]][coords1[i][1]] = fmtBits[14 - i];
      mat[coords2[i][0]][coords2[i][1]] = fmtBits[14 - i];
    }

    const q = 4;
    const vb = sz + q * 2;
    let rects = "";
    for (let r = 0; r < sz; r++) {
      for (let c = 0; c < sz; c++) {
        if (mat[r][c] === 1) rects += `<rect x="${c + q}" y="${r + q}" width="1" height="1"/>`;
      }
    }
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${vb} ${vb}" width="${size}" height="${size}" shape-rendering="crispEdges"><rect width="${vb}" height="${vb}" fill="#fff"/><g fill="#0f172a">${rects}</g></svg>`;
  }

  Object.assign(window.LanMapCore, { qrSvg: generateQrSvg });
})();
