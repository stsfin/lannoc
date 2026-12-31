/* Z9 Control Center — Turns tags with a QR code into models for a 3D printer (Tools, 3D Tags): STL and 3MF, made in the browser.
 *
 * A tag is a light plate with a hole for a zip tie, and the code and the text raised on it in a dark colour. All lengths are
 * millimetres. The plate and the raised part are two closed bodies, so that a 3MF file can give each its own filament. */
(() => {
  "use strict";

  const { t, qrCells } = window.Z9Core;
  const { linesOf } = window.Z9Dymo;
  const BASE = 2, RAISED = 0.8;   // heights; both can be printed with layers of 0.1, 0.2 and 0.4 mm
  const SLOT = { w: 7, h: 3.5 };  // the hole takes zip ties up to 4.8 mm wide
  const EDGE = 2.5, QUIET = 4;    // QUIET: the empty border of a QR code, in squares of the code
  const DOT = 0.2;                // the letters are made of squares of this size
  const EDGE_OF_BED = 5, GAP = 4;

  // --- one tag ---

  // The letters as squares: cells[row][column] is 1 where the tag is raised.
  function letters(title, sub, width) {
    const px = (mm) => Math.round(mm / DOT);
    const g = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    const set = (mm) => { g.font = `800 ${px(mm)}px system-ui, sans-serif`; };
    let size = 6, head;
    do { size -= 0.5; set(size); head = linesOf(g, title, px(width)); } while (head.length > 2 && size > 4);
    set(4);
    const rows = [...head.map((text) => ({ text, size })), ...linesOf(g, sub, px(width)).map((text) => ({ text, size: 4 }))];
    if (!rows.length) return [];
    g.canvas.width = px(width);
    g.canvas.height = rows.reduce((sum, r) => sum + px(r.size * 1.3), 0);
    g.textBaseline = "middle";
    g.textAlign = "center";
    let y = 0;
    for (const r of rows) {
      set(r.size);
      const high = px(r.size * 1.3);
      g.fillText(r.text, g.canvas.width / 2, y + high / 2);
      y += high;
    }
    const { width: w, height: h } = g.canvas, dots = g.getImageData(0, 0, w, h).data;
    return Array.from({ length: h }, (_, r) => Array.from({ length: w }, (_, c) => (dots[(r * w + c) * 4 + 3] > 127 ? 1 : 0)));
  }

  // { w, h, slot: its centre, parts: [{ cells, size of a cell, x and y of its lower left corner }] }, from the lower left corner.
  function tagOf({ title, sub, qr }, square) {
    const code = String(qr || "").trim() ? qrCells(qr) : [];
    if (!code) throw new Error(`${title || qr}: ${t("qrTooLong", "Too long for a QR code")}`);
    const codeSize = code.length ? (code.length + 2 * QUIET) * square : 0;
    const w = Math.max(codeSize, 40);
    const text = letters(title, sub, w - 2 * EDGE), textH = text.length * DOT;
    const h = EDGE + textH + (code.length ? codeSize : EDGE) + SLOT.h + EDGE;
    const parts = [];
    if (text.length) parts.push({ cells: text, size: DOT, x: (w - text[0].length * DOT) / 2, y: EDGE });
    if (code.length) parts.push({ cells: code, size: square, x: (w - code.length * square) / 2, y: EDGE + textH + QUIET * square });
    return { w, h, slot: { x: w / 2, y: h - EDGE - SLOT.h / 2 }, parts };
  }

  // --- bodies: { points: [[x, y, z]], faces: [[a, b, c]] }, counter-clockwise seen from outside ---

  const body = () => ({ points: [], faces: [] });
  const quad = (m, a, b, c, d) => m.faces.push([a, b, c], [a, c, d]);

  const arc = (x, y, r, from) => Array.from({ length: 9 }, (_, i) => {
    const a = from + (i * Math.PI) / 16;
    return [x + r * Math.cos(a), y + r * Math.sin(a)];
  });
  const rounded = (x0, y0, x1, y1, r) => [...arc(x1 - r, y1 - r, r, 0), ...arc(x0 + r, y1 - r, r, Math.PI / 2), ...arc(x0 + r, y0 + r, r, Math.PI), ...arc(x1 - r, y0 + r, r, 1.5 * Math.PI)];

  // Where the ray from o at an angle leaves a convex outline.
  function hit(o, angle, line) {
    const dx = Math.cos(angle), dy = Math.sin(angle);
    let far = 0;
    line.forEach((a, i) => {
      const b = line[(i + 1) % line.length], ex = b[0] - a[0], ey = b[1] - a[1], det = ex * dy - ey * dx;
      if (Math.abs(det) < 1e-12) return;
      const ax = a[0] - o[0], ay = a[1] - o[1], along = (ex * ay - ey * ax) / det, on = (dx * ay - dy * ax) / det;
      if (on > -1e-9 && on < 1 + 1e-9) far = Math.max(far, along);
    });
    return [o[0] + far * dx, o[1] + far * dy];
  }

  // The plate with its hole: both outlines get their corners at the same angles seen from the hole, and a ring lies between them.
  function addPlate(m, tag, x, y) {
    const o = [tag.slot.x, tag.slot.y];
    const outer = rounded(0, 0, tag.w, tag.h, 2.5), hole = rounded(o[0] - SLOT.w / 2, o[1] - SLOT.h / 2, o[0] + SLOT.w / 2, o[1] + SLOT.h / 2, SLOT.h / 2);
    const angles = [...outer, ...hole].map((p) => Math.atan2(p[1] - o[1], p[0] - o[0])).sort((a, b) => a - b).filter((a, i, all) => !i || a - all[i - 1] > 1e-6);
    const first = m.points.length, n = angles.length;
    for (const a of angles) {
      for (const [px, py] of [hit(o, a, outer), hit(o, a, hole)]) m.points.push([x + px, y + py, 0], [x + px, y + py, BASE]);
    }
    for (let i = 0; i < n; i++) {
      const [ob, ot, hb, ht] = [0, 1, 2, 3].map((k) => first + i * 4 + k), [nob, not, nhb, nht] = [0, 1, 2, 3].map((k) => first + ((i + 1) % n) * 4 + k);
      quad(m, ot, not, nht, ht);
      quad(m, ob, hb, nhb, nob);
      quad(m, ob, nob, not, ot);
      quad(m, hb, ht, nht, nhb);
    }
  }

  // Raised squares. Neighbours grow together; two that touch at a corner only keep a corner each, or the body would not be closed.
  function addRaised(m, { cells, size, x: px, y: py }, x, y) {
    const high = cells.length, wide = cells[0].length, at = (r, c) => Boolean(cells[high - 1 - r]?.[c]); // row 0 is the lowest here
    const known = new Map();
    const point = (r, c, top, cr, cc) => { // the corner (r, c), for the square (cr, cc)
      const a = at(r, c), b = at(r - 1, c - 1), d = at(r, c - 1), e = at(r - 1, c);
      const alone = (a && b && !d && !e) || (d && e && !a && !b);
      const key = `${r},${c},${top}${alone ? `,${cr},${cc}` : ""}`;
      if (!known.has(key)) {
        known.set(key, m.points.length);
        m.points.push([x + px + c * size, y + py + r * size, top ? BASE + RAISED : BASE]);
      }
      return known.get(key);
    };
    for (let r = 0; r < high; r++) {
      for (let c = 0; c < wide; c++) {
        if (!at(r, c)) continue;
        const p = (dr, dc, top) => point(r + dr, c + dc, top, r, c);
        quad(m, p(0, 0, 1), p(0, 1, 1), p(1, 1, 1), p(1, 0, 1));
        quad(m, p(0, 0, 0), p(1, 0, 0), p(1, 1, 0), p(0, 1, 0));
        const wall = (a, b) => quad(m, p(...a, 0), p(...b, 0), p(...b, 1), p(...a, 1));
        if (!at(r - 1, c)) wall([0, 0], [0, 1]);
        if (!at(r, c + 1)) wall([0, 1], [1, 1]);
        if (!at(r + 1, c)) wall([1, 1], [1, 0]);
        if (!at(r, c - 1)) wall([1, 0], [0, 0]);
      }
    }
  }

  // --- the bed of the printer ---

  // Puts the tags in rows, on as many beds as they need: [[{ tag, x, y }]]
  function layOut(tags, bedW, bedD) {
    const beds = [];
    let x = 0, y = 0, row = 0;
    for (const tag of [...tags].sort((a, b) => b.h - a.h)) {
      if (tag.w + 2 * EDGE_OF_BED > bedW || tag.h + 2 * EDGE_OF_BED > bedD) throw new Error(t("tag3dTooBig", "A tag of {size} mm does not fit on this print bed.").replace("{size}", `${tag.w.toFixed(0)} × ${tag.h.toFixed(0)}`));
      if (beds.length && x + tag.w + EDGE_OF_BED > bedW) { x = EDGE_OF_BED; y += row + GAP; row = 0; }
      if (!beds.length || y + tag.h + EDGE_OF_BED > bedD) { beds.push([]); x = EDGE_OF_BED; y = EDGE_OF_BED; row = 0; }
      beds.at(-1).push({ tag, x, y });
      x += tag.w + GAP;
      row = Math.max(row, tag.h);
    }
    return beds;
  }

  function bodiesOf(bed) {
    const plate = body(), raised = body();
    for (const { tag, x, y } of bed) {
      addPlate(plate, tag, x, y);
      for (const part of tag.parts) addRaised(raised, part, x, y);
    }
    return { plate, raised };
  }

  // --- files ---

  function stl(bed) {
    const { plate, raised } = bodiesOf(bed), count = plate.faces.length + raised.faces.length;
    const out = new DataView(new ArrayBuffer(84 + 50 * count));
    new TextEncoder().encodeInto("Z9 Control Center tags, millimetres", new Uint8Array(out.buffer, 0, 80));
    out.setUint32(80, count, true);
    let at = 84;
    for (const m of [plate, raised]) {
      for (const f of m.faces) {
        const [a, b, c] = f.map((i) => m.points[i]), u = b.map((v, i) => v - a[i]), v = c.map((w, i) => w - a[i]);
        const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], len = Math.hypot(...n) || 1;
        for (const value of [...n.map((k) => k / len), ...a, ...b, ...c]) { out.setFloat32(at, value, true); at += 4; }
        at += 2;
      }
    }
    return new Blob([out.buffer], { type: "model/stl" });
  }

  const num = (v) => String(Math.round(v * 1e4) / 1e4);
  const objectXml = (id, name, colour, m) => `<object id="${id}" type="model" name="${name}" pid="1" pindex="${colour}"><mesh><vertices>${
    m.points.map(([x, y, z]) => `<vertex x="${num(x)}" y="${num(y)}" z="${num(z)}"/>`).join("")}</vertices><triangles>${
    m.faces.map(([a, b, c]) => `<triangle v1="${a}" v2="${b}" v3="${c}"/>`).join("")}</triangles></mesh></object>`;

  // One object of two parts, for all tags of the bed: the two filaments are chosen once.
  function threeMf(bed) {
    const { plate, raised } = bodiesOf(bed), has = raised.faces.length;
    const model = `<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><metadata name="Application">Z9 Control Center</metadata><resources><basematerials id="1"><base name="Plate" displaycolor="#FFFFFF"/><base name="Code" displaycolor="#000000"/></basematerials>${
  objectXml(2, "Plate", 0, plate)}${has ? objectXml(3, "Code", 1, raised) : ""}<object id="4" type="model" name="Z9 tags"><components><component objectid="2"/>${has ? `<component objectid="3"/>` : ""}</components></object></resources><build><item objectid="4"/></build></model>`;
    return zip([
      ["[Content_Types].xml", `<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>`],
      ["_rels/.rels", `<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>`],
      ["3D/3dmodel.model", model],
    ]);
  }

  const CRC = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
  const crc32 = (bytes) => { let c = 0xffffffff; for (const b of bytes) c = CRC[(c ^ b) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };

  // A 3MF file is a ZIP file.
  async function zip(files) {
    const out = [], list = [];
    let offset = 0;
    const record = (sign, fields, name) => { // fields: [size in bytes, value]
      const v = new DataView(new ArrayBuffer(4 + fields.reduce((n, [size]) => n + size, 0)));
      v.setUint32(0, sign, true);
      let at = 4;
      for (const [size, value] of fields) { size === 2 ? v.setUint16(at, value, true) : v.setUint32(at, value, true); at += size; }
      return [new Uint8Array(v.buffer), name];
    };
    for (const [name, text] of files) {
      const raw = new TextEncoder().encode(text), label = new TextEncoder().encode(name);
      const small = new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new CompressionStream("deflate-raw"))).arrayBuffer());
      const about = [[2, 20], [2, 0], [2, 8], [2, 0], [2, 0x21], [4, crc32(raw)], [4, small.length], [4, raw.length], [2, label.length], [2, 0]]; // 0x21: 1 January 1980
      out.push(...record(0x04034b50, about, label), small);
      list.push(...record(0x02014b50, [[2, 20], ...about, [2, 0], [2, 0], [2, 0], [4, 0], [4, offset]], label));
      offset += 30 + label.length + small.length;
    }
    const size = list.reduce((n, x) => n + x.length, 0);
    return new Blob([...out, ...list, ...record(0x06054b50, [[2, 0], [2, 0], [2, files.length], [2, files.length], [4, size], [4, offset], [2, 0]], new Uint8Array())], { type: "model/3mf" });
  }

  window.Z9TagModel = { tagOf, layOut, stl, threeMf, SLOT, BASE, RAISED };
})();
