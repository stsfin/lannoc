/* Z9 Control Center — Draws a label for a label printer: title, text and QR code, as large as they fit, in black on white.
 *
 * A label is { type, title, sub, qr }, its size { w, h } in inches. Text runs along the longer side. */
(() => {
  "use strict";

  const { t, qrCells } = window.Z9Core;
  const DPI = 300;

  function linesOf(g, text, width) {
    const lines = [];
    let line = "";
    for (const word of String(text).split(/[^\S\u00a0]+/).filter(Boolean)) { // a no-break space keeps two words together
      if (line && g.measureText(`${line} ${word}`).width <= width) { line += ` ${word}`; continue; }
      if (line) lines.push(line);
      line = "";
      for (const ch of word) { // a word that is too long for a line goes on in the next
        if (line && g.measureText(line + ch).width > width) { lines.push(line); line = ""; }
        line += ch;
      }
    }
    return line ? [...lines, line] : lines;
  }

  // The largest letters with which title and text fit; what does not fit with the smallest ones is cut off.
  // A word of the title, such as a code, is broken only when it would need less than half of the largest letters.
  function fitText(g, { title, sub }, w, h) {
    const most = Math.min(h * 0.34, w * 0.2), words = String(title).split(/\s+/);
    for (let px = most; ; px *= 0.93) {
      const small = Math.max(px * 0.62, 20), last = px < 24;
      g.font = `800 ${px}px system-ui, sans-serif`;
      if (!last && px > most / 2 && words.some((word) => g.measureText(word).width > w)) continue;
      let head = linesOf(g, title, w);
      g.font = `500 ${small}px system-ui, sans-serif`;
      let rest = linesOf(g, sub, w);
      const high = () => head.length * px * 1.15 + rest.length * small * 1.25;
      if (last) while (high() > h && rest.length) rest = rest.slice(0, -1);
      if (last) while (high() > h && head.length > 1) head = head.slice(0, -1);
      if (last || (high() <= h && head.length <= 2)) return { px, small, head, rest, high: high() };
    }
  }

  function drawQr(g, text, x, y, size) {
    const code = qrCells(text);
    if (!code) throw new Error(t("qrTooLong", "Too long for a QR code"));
    const dot = Math.floor(size / (code.length + 4)); // whole dots of the printer, with half of the white border
    if (dot < 2) throw new Error(t("qrTooLong", "Too long for a QR code"));
    const at = (size - dot * code.length) / 2;
    code.forEach((row, r) => row.forEach((on, c) => { if (on) g.fillRect(Math.round(x + at) + c * dot, Math.round(y + at) + r * dot, dot, dot); }));
  }

  function picture(label, m) {
    const c = document.createElement("canvas");
    c.width = Math.round(m.w * DPI);
    c.height = Math.round(m.h * DPI);
    const g = c.getContext("2d"), gap = 18, wide = c.width >= c.height;
    g.fillStyle = "#fff";
    g.fillRect(0, 0, c.width, c.height);
    g.fillStyle = "#000";
    const box = { x: gap, y: gap / 2, w: c.width - 2 * gap, h: c.height - gap };
    if (["asset", "wifi"].includes(label.type) || (label.type === "cable" && label.qr)) {
      const size = wide ? Math.min(c.height, c.width * 0.45) : Math.min(c.width, c.height * 0.6);
      drawQr(g, label.qr || label.title, wide ? 0 : (c.width - size) / 2, wide ? (c.height - size) / 2 : 0, size);
      if (wide) { box.x = size + gap / 2; box.w = c.width - box.x - gap / 2; } else { box.y = size; box.h = c.height - size - gap / 2; }
    }
    const f = fitText(g, label, box.w, box.h);
    g.textBaseline = "top";
    g.textAlign = wide && label.type !== "walljack" ? "left" : "center";
    const x = g.textAlign === "left" ? box.x : box.x + box.w / 2;
    let y = box.y + Math.max(0, (box.h - f.high) / 2);
    g.font = `800 ${f.px}px system-ui, sans-serif`;
    for (const line of f.head) { g.fillText(line, x, y); y += f.px * 1.15; }
    g.font = `500 ${f.small}px system-ui, sans-serif`;
    for (const line of f.rest) { g.fillText(line, x, y); y += f.small * 1.25; }
    return c;
  }

  // The picture as it will come out, or why there is none, in box.
  function show(box, label, m) {
    try {
      const c = picture(label, m);
      c.style.cssText = "display:block;max-width:min(100%,340px);max-height:240px;border:1px solid var(--border);border-radius:6px";
      c.setAttribute("role", "img");
      c.setAttribute("aria-label", label.title);
      box.replaceChildren(c);
    } catch (e) { box.textContent = `⚠️ ${e.message}`; }
  }

  window.Z9LabelPicture = { picture, show, linesOf };
})();
