/* Z9 Control Center — Turns tags with a QR code, and sleeves for cables, into models for a 3D printer (Tools, 3D Tags): STL and 3MF, made in the browser.
 *
 * A tag is a light plate with a hole for a zip tie, and the code and the text raised on it in a dark colour. All lengths are
 * millimetres. The plate and the raised part are two closed bodies, so that a 3MF file can give each its own filament.
 *
 * A strap label is a flag with a strap in one piece (z9-tag-strap.js). A sleeve is a ring with an opening that clips onto a cable. It is printed standing, with raised text along it. Wall and
 * opening are those of "Cable label" by Ulrich Bär (printables.com/model/1429696, CC0). */
(() => {
  "use strict";

  const { t, qrCells } = window.Z9Core;
  const { linesOf } = window.Z9LabelPicture;
  const Strap = window.Z9TagStrap;
  const BASE = 2, RAISED = 0.8;   // heights; both can be printed with layers of 0.1, 0.2 and 0.4 mm
  const SLOT = { w: 7, h: 3.5 };  // the hole takes zip ties up to 4.8 mm wide
  const EDGE = 2.5, QUIET = 4;    // QUIET: the empty border of a QR code, in squares of the code
  const DOT = 0.2;                // the letters are made of squares of this size
  const EDGE_OF_BED = 5, GAP = 4;
  const WALL = 1.5, OPENING = 0.74, SUNK = 0.2; // of a sleeve. OPENING: in diameters of the cable. SUNK: how deep the letters begin in the wall
  const LONGEST = 80;
  const LETTERS = { 0.2: 3, 0.4: 4, 0.6: 6 }; // the smallest letters for a nozzle: their lines are at least one and a half times as wide as it

  // --- one tag ---

  // The letters as squares: cells[row][column] is 1 where the tag is raised.
  // small: the size of the letters below the title, which has larger ones where they fit. again: the title is also at the end.
  function letters(title, sub, width, small, largest, again = false) {
    const wrap = (text, w) => linesOf(g, String(text).replace(/\s*↔\s*/g, " <> "), w) // the arrow is thinner than what a nozzle prints
      .map((line) => line.replace(/^·\s*|\s*·$/g, "")).filter(Boolean); // no dot alone at the end of a line
    const px = (mm) => Math.round(mm / DOT);
    const g = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    const set = (mm) => { g.font = `800 ${px(mm)}px system-ui, sans-serif`; };
    let size = largest + 0.5, head;
    do { size -= 0.5; set(size); head = wrap(title, px(width)); } while (head.length > 2 && size > small);
    set(small);
    const name = head.map((text) => ({ text, size }));
    const rows = [...name, ...wrap(sub, px(width)).map((text) => ({ text, size: small })), ...(again ? name : [])];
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

  function codeOf(title, qr) {
    const code = String(qr || "").trim() ? qrCells(qr) : [];
    if (!code) throw new Error(`${title || qr}: ${t("qrTooLong", "Too long for a QR code")}`);
    return code;
  }

  // { w, h, slot: its centre, parts: [{ cells, size of a cell, x and y of its lower left corner }] }, from the lower left corner.
  function tagOf({ title, sub, qr }, { square, nozzle }) {
    const code = codeOf(title, qr), codeSize = code.length ? (code.length + 2 * QUIET) * square : 0;
    const w = Math.max(codeSize, 40);
    const text = letters(title, sub, w - 2 * EDGE, LETTERS[nozzle], LETTERS[nozzle] + 1.5), textH = text.length * DOT;
    const h = EDGE + textH + (code.length ? codeSize : EDGE) + SLOT.h + EDGE;
    const parts = [];
    if (text.length) parts.push({ cells: text, size: DOT, x: (w - text[0].length * DOT) / 2, y: EDGE });
    if (code.length) parts.push({ cells: code, size: square, x: (w - code.length * square) / 2, y: EDGE + textH + QUIET * square });
    return { w, h, slot: { x: w / 2, y: h - EDGE - SLOT.h / 2 }, parts };
  }

  // A label with a strap for a cable of this diameter: { w, h, strap, parts, top: how high the flag is }. The flag is as short as its text allows.
  function strapOf({ title, sub, qr }, { square, nozzle, cable, strapCode, strapWide }) {
    const code = strapCode ? codeOf(title, qr) : [], codeSize = code.length ? (code.length + 2 * QUIET) * square : 0;
    let text, width = 20;
    do { width += 5; text = letters(title, sub, width, LETTERS[nozzle], LETTERS[nozzle] + 1.5); } while (width < 70 && text.length * DOT + 3 > Math.max(20, codeSize));
    if (!text.length) width = codeSize ? 0 : 25;
    const h = Math.max(Strap.leastFor(strapWide), text.length * DOT + 3, codeSize), left = codeSize || EDGE, strap = Strap.sizeOf(left + width, h, cable, strapWide), parts = [];
    if (code.length) parts.push({ cells: code, size: square, x: QUIET * square, y: (h - code.length * square) / 2 });
    if (text.length) parts.push({ cells: text, size: DOT, x: left, y: (h - text.length * DOT) / 2 });
    return { w: strap.total, h, strap, parts, top: Strap.FLAG };
  }

  // A sleeve for a cable of this diameter. depth: how far the text stands out, or with engraved how deep it goes in. It is as long as its text needs: { w, h, sleeve, parts }.
  // The text goes around the sleeve, so the height of parts[0] is a length on the outside.
  function sleeveOf({ title, sub }, { cable, depth, engraved, nozzle }) {
    const inner = cable / 2 + 0.1, r = inner + WALL, middle = inner + WALL / 2;
    const gap = Math.asin(Math.min(0.95, (OPENING * cable + WALL) / (2 * middle))); // half of the opening, to the middle of a lip
    const room = r * 2 * (Math.PI - gap) - 1;
    for (let length = 15; length <= LONGEST; length += 5) {
      const fits = (again) => {
        const cells = letters(title, sub, length - 3, LETTERS[nozzle], LETTERS[nozzle] + 1, again);
        return cells.length * DOT <= room && cells;
      };
      const cells = (String(title).trim() && fits(true)) || fits(false);
      if (cells) return { w: 2 * r, h: 2 * r, sleeve: { r, inner, gap, length, depth, engraved }, parts: cells.length ? [{ cells, size: DOT, x: 1.5, y: 0 }] : [] };
    }
    throw new Error(t("tag3dSleeveLong", "{title}: too much text for a sleeve. Shorten it.").replace("{title}", title || sub));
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
  function addRaised(m, { cells, size, x: px, y: py }, x, y, from = BASE) {
    const high = cells.length, wide = cells[0].length, at = (r, c) => Boolean(cells[high - 1 - r]?.[c]); // row 0 is the lowest here
    const known = new Map();
    const point = (r, c, top, cr, cc) => { // the corner (r, c), for the square (cr, cc)
      const a = at(r, c), b = at(r - 1, c - 1), d = at(r, c - 1), e = at(r - 1, c);
      const alone = (a && b && !d && !e) || (d && e && !a && !b);
      const key = `${r},${c},${top}${alone ? `,${cr},${cc}` : ""}`;
      if (!known.has(key)) {
        known.set(key, m.points.length);
        m.points.push([x + px + c * size, y + py + r * size, top ? from + RAISED : from]);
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

  // The ring of a sleeve, seen from above, as pairs of points outside and inside, and the round lip at each end. The opening is at the right.
  function ringOf({ r, inner, gap, depth, engraved }, core = false) {
    if (core && engraved) r -= depth; // the skin around it follows in addSkin
    const at = (radius, a) => [radius * Math.cos(a), radius * Math.sin(a)], n = 64, middle = (r + inner) / 2;
    const pairs = Array.from({ length: n + 1 }, (_, i) => gap + (i * 2 * (Math.PI - gap)) / n).map((a) => [at(r, a), at(inner, a)]);
    const lip = (a, side) => Array.from({ length: 7 }, (_, i) => { // from the outside to the inside
      const [x, y] = at(middle, a), turn = a + (side * (i + 1) * Math.PI) / 8;
      return [x + ((r - inner) / 2) * Math.cos(turn), y + ((r - inner) / 2) * Math.sin(turn)];
    });
    return { pairs, first: lip(gap, -1), last: lip(2 * Math.PI - gap, 1) };
  }

  function addSleeve(m, tag, x, y) {
    const { pairs, first, last } = ringOf(tag.sleeve, true), cx = x + tag.w / 2, cy = y + tag.h / 2;
    const add = ([px, py]) => { m.points.push([cx + px, cy + py, 0], [cx + px, cy + py, tag.sleeve.length]); return m.points.length - 2; }; // the upper one is the next
    const ring = pairs.map((p) => p.map(add)), a = first.map(add), b = last.map(add);
    ring.slice(1).forEach(([o2, i2], k) => {
      const [o1, i1] = ring[k];
      quad(m, o1 + 1, o2 + 1, i2 + 1, i1 + 1);
      quad(m, o1, i1, i2, o2);
    });
    const [o0, i0] = ring[0], [o9, i9] = ring.at(-1);
    const fan = (line) => { for (let i = 1; i < line.length - 1; i++) m.faces.push([line[0] + 1, line[i] + 1, line[i + 1] + 1], [line[0], line[i + 1], line[i]]); };
    fan([o9, ...b, i9]);
    fan([i0, ...[...a].reverse(), o0]);
    const around = [...ring.map(([o]) => o), ...b, ...ring.map(([, i]) => i).reverse(), ...[...a].reverse()];
    around.forEach((p, i) => { const q = around[(i + 1) % around.length]; quad(m, p, q, q + 1, p + 1); });
  }

  // The letters are made flat and then bent around the sleeve: they are read from the bottom to the top.
  function addBent(m, tag, x, y) {
    const flat = body(), [part] = tag.parts, { r, depth, engraved } = tag.sleeve, half = (part.cells.length * DOT) / 2, from = m.points.length;
    addRaised(flat, part, 0, 0);
    for (const [along, up, z] of flat.points) {
      const a = Math.PI - (up - half) / r, out = r + (engraved ? (z > BASE ? 0 : -depth - SUNK) : z > BASE ? depth : -SUNK);
      m.points.push([x + tag.w / 2 + out * Math.cos(a), y + tag.h / 2 + out * Math.sin(a), along]);
    }
    for (const f of flat.faces) m.faces.push(f.map((i) => i + from));
  }

  // Engraved text: around the thinner ring lies a skin with the letters left out. It is made of bars along the sleeve, which
  // reach a little into the ring and into each other, so that a slicer makes one piece of them.
  function addSkin(m, tag, x, y) {
    const { r, gap, length, depth } = tag.sleeve, { cells = [], x: left = 0 } = tag.parts[0] || {};
    const rows = Math.floor((r * 2 * (Math.PI - gap)) / DOT), step = (2 * (Math.PI - gap)) / rows, first = Math.round((rows - cells.length) / 2);
    const cx = x + tag.w / 2, cy = y + tag.h / 2;
    const bar = (a, from, to) => {
      const at = m.points.length;
      for (const z of [from, to]) {
        for (const [radius, angle] of [[r - depth - SUNK, a - step * 0.05], [r, a - step * 0.05], [r, a + step * 1.05], [r - depth - SUNK, a + step * 1.05]]) m.points.push([cx + radius * Math.cos(angle), cy + radius * Math.sin(angle), z]);
      }
      const [a0, b0, c0, d0, a1, b1, c1, d1] = Array.from({ length: 8 }, (_, i) => at + i);
      quad(m, a1, b1, c1, d1);
      quad(m, a0, d0, c0, b0);
      for (const [p, q, p1, q1] of [[a0, b0, a1, b1], [b0, c0, b1, c1], [c0, d0, c1, d1], [d0, a0, d1, a1]]) quad(m, p, q, q1, p1);
    };
    for (let i = 0; i < rows; i++) { // from the lower lip, as the text begins there
      const row = cells[cells.length - 1 - (i - first)] || [], a = 2 * Math.PI - gap - (i + 1) * step;
      let from = 0;
      row.forEach((on, k) => {
        if (on && !row[k - 1] && left + k * DOT > from) bar(a, from, left + k * DOT);
        if (on) from = left + (k + 1) * DOT;
      });
      if (from < length) bar(a, from, length);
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

  // colours: engraved text is filled with the second colour. Otherwise there is nothing in it.
  function bodiesOf(bed, colours = false) {
    const plate = body(), raised = body();
    for (const { tag, x, y } of bed) {
      if (tag.sleeve) {
        addSleeve(plate, tag, x, y);
        if (tag.sleeve.engraved) addSkin(plate, tag, x, y);
        if (tag.parts.length && (colours || !tag.sleeve.engraved)) addBent(raised, tag, x, y);
        continue;
      }
      if (tag.strap) Strap.addTo(plate, tag.strap, x, y);
      else addPlate(plate, tag, x, y);
      for (const part of tag.parts) addRaised(raised, part, x, y, tag.top);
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
  const verticesXml = (m) => m.points.map(([x, y, z]) => `<vertex x="${num(x)}" y="${num(y)}" z="${num(z)}"/>`).join("");
  const trianglesXml = (m, from, more) => m.faces.map(([a, b, c]) => `<triangle v1="${a + from}" v2="${b + from}" v3="${c + from}"${more}/>`).join("");

  // One object for all tags of the bed. PrusaSlicer reads in a file of its own which triangles are which part, and the tool of
  // each; given as two objects, it would let the text fall onto the bed. For OrcaSlicer and Bambu Studio the text is painted
  // with the second filament ("8"), as they do it themselves. Other programs see the colours of the two materials.
  function threeMf(bed, colours = false) {
    const { plate, raised } = bodiesOf(bed, colours), parts = [["Plate", plate], ["Code", raised]].filter(([, m]) => m.faces.length);
    let first = 0;
    const config = parts.map(([name, m], i) => {
      const xml = `<volume firstid="${first}" lastid="${first + m.faces.length - 1}"><metadata type="volume" key="name" value="${name}"/><metadata type="volume" key="volume_type" value="ModelPart"/>${
        colours ? `<metadata type="volume" key="extruder" value="${i + 1}"/>` : ""}</volume>`;
      first += m.faces.length;
      return xml;
    }).join("");
    const model = `<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><metadata name="Application">Z9 Control Center</metadata><resources><basematerials id="1"><base name="Plate" displaycolor="#FFFFFF"/><base name="Code" displaycolor="#000000"/></basematerials><object id="2" type="model" name="Z9 tags" pid="1" pindex="0"><mesh><vertices>${
  verticesXml(plate)}${verticesXml(raised)}</vertices><triangles>${trianglesXml(plate, 0, "")}${
  trianglesXml(raised, plate.points.length, ` pid="1" p1="1"${colours ? ` paint_color="8"` : ""}`)}</triangles></mesh></object></resources><build><item objectid="2"/></build></model>`;
    return zip([
      ["[Content_Types].xml", `<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/><Default Extension="config" ContentType="text/xml"/></Types>`],
      ["_rels/.rels", `<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>`],
      ["3D/3dmodel.model", model],
      ["Metadata/Slic3r_PE_model.config", `<?xml version="1.0" encoding="UTF-8"?>
<config><object id="2" instances_count="1"><metadata type="object" key="name" value="Z9 tags"/>${config}</object></config>`],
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

  window.Z9TagModel = { tagOf, strapOf, sleeveOf, ringOf, layOut, bodiesOf, stl, threeMf, SLOT, BASE, RAISED };
})();
