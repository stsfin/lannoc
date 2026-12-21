/**
 * Z9 Control Center — small VT100/xterm terminal emulator for the RMM web terminal.
 *
 * No dependencies. Handles what shells and the usual full-screen tools (top, htop, less, nano, vim,
 * tmux, systemctl) need: cursor movement, erase, scroll regions, insert/delete, 16/256/true colour,
 * alternate screen, application cursor keys, bracketed paste, line-drawing characters, wide
 * characters, scrollback, copy & paste, resize.
 *
 *   const term = LanMapTerm.create(hostEl, { onData: (s) => send(s), onResize: (cols, rows) => ... });
 *   term.write(outputFromShell);  term.focus();  term.dispose();
 */
(function () {
  "use strict";

  const BASE16 = [
    "#1e2430", "#ef4444", "#22c55e", "#eab308", "#3b82f6", "#d946ef", "#06b6d4", "#cbd5e1",
    "#64748b", "#f87171", "#4ade80", "#facc15", "#60a5fa", "#e879f9", "#22d3ee", "#f8fafc",
  ];
  const FG = "#e2e8f0";
  const BG = "#090d16";
  const PALETTE = (() => {
    const p = BASE16.slice();
    const lv = [0, 95, 135, 175, 215, 255];
    const hx = (n) => n.toString(16).padStart(2, "0");
    for (let r = 0; r < 6; r++) for (let g = 0; g < 6; g++) for (let b = 0; b < 6; b++) p.push(`#${hx(lv[r])}${hx(lv[g])}${hx(lv[b])}`);
    for (let i = 0; i < 24; i++) { const v = 8 + i * 10; p.push(`#${hx(v)}${hx(v)}${hx(v)}`); }
    return p;
  })();
  const DEC_GRAPHICS = {
    "`": "◆", a: "▒", f: "°", g: "±", j: "┘", k: "┐", l: "┌", m: "└", n: "┼", o: "⎺", p: "⎻", q: "─",
    r: "⎼", s: "⎽", t: "├", u: "┤", v: "┴", w: "┬", x: "│", y: "≤", z: "≥", "{": "π", "|": "≠", "}": "£", "~": "·",
  };
  const SCROLLBACK = 3000;

  function charWidth(cp) {
    if (cp < 0x300) return 1;
    if ((cp >= 0x300 && cp <= 0x36f) || (cp >= 0x200b && cp <= 0x200f) || (cp >= 0xfe00 && cp <= 0xfe0f) || (cp >= 0x1ab0 && cp <= 0x1aff) || (cp >= 0x20d0 && cp <= 0x20ff)) return 0;
    if ((cp >= 0x1100 && cp <= 0x115f) || (cp >= 0x2e80 && cp <= 0xa4cf && cp !== 0x303f) || (cp >= 0xac00 && cp <= 0xd7a3) ||
        (cp >= 0xf900 && cp <= 0xfaff) || (cp >= 0xfe30 && cp <= 0xfe4f) || (cp >= 0xff00 && cp <= 0xff60) || (cp >= 0xffe0 && cp <= 0xffe6) ||
        (cp >= 0x1f300 && cp <= 0x1f64f) || (cp >= 0x1f900 && cp <= 0x1f9ff) || (cp >= 0x20000 && cp <= 0x3fffd)) return 2;
    return 1;
  }

  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

  // ---- styles: immutable objects, shared between cells, CSS cached per style ----
  const styleCache = new Map();
  function mkStyle(o) {
    const key = `${o.fg}|${o.bg}|${o.b ? 1 : 0}${o.d ? 1 : 0}${o.i ? 1 : 0}${o.u ? 1 : 0}${o.v ? 1 : 0}${o.h ? 1 : 0}${o.s ? 1 : 0}`;
    let st = styleCache.get(key);
    if (!st) {
      st = Object.freeze({ fg: o.fg, bg: o.bg, b: !!o.b, d: !!o.d, i: !!o.i, u: !!o.u, v: !!o.v, h: !!o.h, s: !!o.s, key, css: "" });
      const color = (c, dflt) => (c === -1 ? dflt : typeof c === "number" ? PALETTE[c] : c);
      let fg = st.fg;
      if (st.b && typeof fg === "number" && fg < 8) fg += 8;
      let f = color(fg, FG);
      let bk = color(st.bg, "");
      if (st.v) { const t = f; f = bk || BG; bk = t; }
      const css = [];
      if (f !== FG) css.push(`color:${f}`);
      if (bk) css.push(`background:${bk}`);
      if (st.b) css.push("font-weight:700");
      if (st.d) css.push("opacity:.65");
      if (st.i) css.push("font-style:italic");
      if (st.u || st.s) css.push(`text-decoration:${st.u ? "underline" : ""}${st.s ? " line-through" : ""}`);
      if (st.h) css.push("color:transparent");
      st = Object.freeze(Object.assign({}, st, { css: css.join(";") }));
      styleCache.set(key, st);
    }
    return st;
  }
  const DEFAULT = mkStyle({ fg: -1, bg: -1 });

  function create(host, opts = {}) {
    const onData = typeof opts.onData === "function" ? opts.onData : () => {};
    const onResize = typeof opts.onResize === "function" ? opts.onResize : () => {};
    const fontSize = opts.fontSize || 13;

    host.innerHTML = "";
    host.classList.add("lanmap-term");
    host.style.cssText += `;position:relative;overflow:hidden;background:${BG};color:${FG};font-family:ui-monospace,"Cascadia Mono",Consolas,"DejaVu Sans Mono",monospace;font-size:${fontSize}px;line-height:1.25;cursor:text`;
    const view = document.createElement("div");
    view.style.cssText = "position:absolute;inset:0;overflow-y:auto;overflow-x:hidden;padding:6px 8px;white-space:pre;box-sizing:border-box";
    const sbEl = document.createElement("div");
    const scrEl = document.createElement("div");
    view.append(sbEl, scrEl);
    const ta = document.createElement("textarea");
    ta.setAttribute("autocomplete", "off");
    ta.setAttribute("autocorrect", "off");
    ta.setAttribute("autocapitalize", "off");
    ta.setAttribute("spellcheck", "false");
    ta.setAttribute("aria-label", "Terminal input");
    ta.style.cssText = "position:absolute;left:0;top:0;width:1px;height:1px;opacity:0;padding:0;border:0;resize:none;overflow:hidden;z-index:-1";
    const measure = document.createElement("span");
    // inline-block, so its height is the full line height (an inline span only reports the font height)
    measure.style.cssText = "position:absolute;left:0;top:0;display:inline-block;visibility:hidden;white-space:pre;line-height:1.25";
    measure.textContent = "W".repeat(40);
    host.append(view, ta, measure);
    if (!document.getElementById("lanmap-term-css")) {
      const css = document.createElement("style");
      css.id = "lanmap-term-css";
      css.textContent = ".lanmap-term .lt-cur{outline:1px solid #e2e8f0;outline-offset:-1px}.lanmap-term.lt-focus .lt-cur{background:#e2e8f0;color:#090d16;outline:0}.lanmap-term .lt-row{height:1.25em;overflow:hidden}";
      document.head.appendChild(css);
    }

    let cols = 80;
    let rows = 24;
    let cw = 8;
    let chh = 16;

    const blankCell = (st) => ({ c: " ", s: st || DEFAULT });
    const blankRow = (st) => { const r = new Array(cols); for (let i = 0; i < cols; i++) r[i] = blankCell(st); return r; };

    let main = [];
    let alt = null;
    let screen = main;
    let rowEls = [];
    let dirty = new Set();

    // cursor & modes
    let x = 0;
    let y = 0;
    let wrapPending = false;
    let cur = DEFAULT;
    let saved = null;
    let top = 0;
    let bottom = rows - 1;
    let appCursor = false;
    let autowrap = true;
    let originMode = false;
    let insertMode = false;
    let cursorVisible = true;
    let bracketed = false;
    let g0Graphics = false;
    let g1Graphics = false;
    let useG1 = false;

    // parser
    let state = 0; // 0 ground, 1 esc, 2 csi, 3 osc, 4 charset, 5 string (DCS/APC/PM/SOS), 6 osc-esc, 7 string-esc
    let params = "";
    let inter = "";
    let charsetTarget = "";

    function resetAll() {
      main = []; for (let i = 0; i < rows; i++) main.push(blankRow());
      alt = null; screen = main; x = 0; y = 0; wrapPending = false; cur = DEFAULT; saved = null;
      top = 0; bottom = rows - 1; appCursor = false; autowrap = true; originMode = false; insertMode = false;
      cursorVisible = true; bracketed = false; g0Graphics = g1Graphics = useG1 = false;
      sbEl.style.display = "";
      allDirty();
    }
    function allDirty() { for (let i = 0; i < rows; i++) dirty.add(i); schedule(); }

    function buildRows() {
      scrEl.innerHTML = "";
      rowEls = [];
      for (let i = 0; i < rows; i++) {
        const d = document.createElement("div");
        d.className = "lt-row";
        scrEl.appendChild(d);
        rowEls.push(d);
      }
    }

    function rowHtml(row, curX) {
      let out = "";
      let runStyle = null;
      let run = "";
      const flush = () => {
        if (!run) return;
        out += runStyle && runStyle.css ? `<span style="${runStyle.css}">${esc(run)}</span>` : esc(run);
        run = "";
      };
      for (let i = 0; i < row.length; i++) {
        const cell = row[i];
        if (cell.c === "") continue; // right half of a wide character
        if (i === curX) {
          flush();
          const st = cell.s.css ? ` style="${cell.s.css}"` : "";
          out += `<span class="lt-cur"${st}>${esc(cell.c)}</span>`;
          runStyle = null;
          continue;
        }
        if (cell.s !== runStyle) { flush(); runStyle = cell.s; }
        run += cell.c;
      }
      flush();
      return out;
    }

    let rafId = 0;
    let stick = true;
    function schedule() { if (!rafId) rafId = requestAnimationFrame(render); }
    function render() {
      rafId = 0;
      const cy = cursorVisible ? y : -1;
      const cx = Math.min(x, cols - 1);
      for (const r of dirty) if (rowEls[r] && screen[r]) rowEls[r].innerHTML = rowHtml(screen[r], r === cy ? cx : -1);
      dirty.clear();
      if (stick) view.scrollTop = view.scrollHeight;
    }
    view.addEventListener("scroll", () => { stick = view.scrollTop + view.clientHeight >= view.scrollHeight - chh; });

    let lastCurRow = 0;
    function touchCursor() { dirty.add(lastCurRow); dirty.add(y); lastCurRow = y; schedule(); }

    function pushScrollback(row) {
      const d = document.createElement("div");
      d.className = "lt-row";
      d.innerHTML = rowHtml(row, -1);
      sbEl.appendChild(d);
      while (sbEl.childElementCount > SCROLLBACK) sbEl.firstElementChild.remove();
    }

    function scrollUp(n, from = top, to = bottom) {
      n = Math.min(n, to - from + 1);
      for (let k = 0; k < n; k++) {
        const gone = screen.splice(from, 1)[0];
        if (screen === main && from === 0) pushScrollback(gone);
        screen.splice(to, 0, blankRow(eraseStyle()));
      }
      for (let i = from; i <= to; i++) dirty.add(i);
      schedule();
    }
    function scrollDown(n, from = top, to = bottom) {
      n = Math.min(n, to - from + 1);
      for (let k = 0; k < n; k++) {
        screen.splice(to, 1);
        screen.splice(from, 0, blankRow(eraseStyle()));
      }
      for (let i = from; i <= to; i++) dirty.add(i);
      schedule();
    }
    const eraseStyle = () => (cur.bg === -1 ? DEFAULT : mkStyle({ fg: -1, bg: cur.bg }));

    function lineFeed() {
      if (y === bottom) scrollUp(1);
      else if (y < rows - 1) y++;
      touchCursor();
    }
    function reverseIndex() {
      if (y === top) scrollDown(1);
      else if (y > 0) y--;
      touchCursor();
    }

    function print(ch, cp) {
      if ((useG1 ? g1Graphics : g0Graphics) && DEC_GRAPHICS[ch]) ch = DEC_GRAPHICS[ch];
      const w = charWidth(cp);
      if (w === 0) {
        const px = wrapPending ? x : x - 1;
        if (px >= 0 && screen[y][px]) { screen[y][px] = { c: screen[y][px].c + ch, s: screen[y][px].s }; dirty.add(y); }
        return;
      }
      if (wrapPending) {
        wrapPending = false;
        if (autowrap) { x = 0; lineFeed(); }
      }
      if (w === 2 && x === cols - 1) {
        if (autowrap) { screen[y][x] = blankCell(cur); x = 0; lineFeed(); } else return;
      }
      const row = screen[y];
      if (insertMode) { row.splice(x, 0, ...new Array(w).fill(0).map(() => blankCell())); row.length = cols; }
      if (row[x] && row[x].c === "" && x > 0) row[x - 1] = blankCell(row[x - 1].s); // overwrote right half
      if (row[x + w] && row[x + w].c === "") row[x + w] = blankCell(row[x + w].s); // overwrote left half
      row[x] = { c: ch, s: cur };
      if (w === 2 && x + 1 < cols) row[x + 1] = { c: "", s: cur };
      dirty.add(y);
      if (x + w >= cols) { x = cols - 1; wrapPending = true; } else x += w;
      touchCursor();
    }

    function setCursor(nx, ny) {
      wrapPending = false;
      x = Math.max(0, Math.min(cols - 1, nx));
      const lo = originMode ? top : 0;
      const hi = originMode ? bottom : rows - 1;
      y = Math.max(lo, Math.min(hi, ny));
      touchCursor();
    }

    function eraseRange(r, from, to) {
      const st = eraseStyle();
      for (let i = Math.max(0, from); i <= Math.min(cols - 1, to); i++) screen[r][i] = blankCell(st);
      dirty.add(r);
      schedule();
    }

    function switchAlt(on, saveCursor) {
      if (on && screen !== alt) {
        if (saveCursor) saved = saveState();
        alt = []; for (let i = 0; i < rows; i++) alt.push(blankRow());
        screen = alt;
        sbEl.style.display = "none";
      } else if (!on && screen === alt) {
        screen = main;
        alt = null;
        sbEl.style.display = "";
        if (saveCursor && saved) restoreState(saved);
      }
      allDirty();
    }
    const saveState = () => ({ x, y, cur, originMode, g0Graphics, g1Graphics, useG1, autowrap });
    function restoreState(s) {
      ({ x, y, cur, originMode, g0Graphics, g1Graphics, useG1, autowrap } = s);
      x = Math.min(x, cols - 1); y = Math.min(y, rows - 1); wrapPending = false; touchCursor();
    }

    function sgr(ps) {
      if (!ps.length) ps = [0];
      const st = { fg: cur.fg, bg: cur.bg, b: cur.b, d: cur.d, i: cur.i, u: cur.u, v: cur.v, h: cur.h, s: cur.s };
      for (let k = 0; k < ps.length; k++) {
        const p = ps[k];
        if (p === 0 || isNaN(p)) Object.assign(st, { fg: -1, bg: -1, b: 0, d: 0, i: 0, u: 0, v: 0, h: 0, s: 0 });
        else if (p === 1) st.b = 1;
        else if (p === 2) st.d = 1;
        else if (p === 3) st.i = 1;
        else if (p === 4) st.u = 1;
        else if (p === 7) st.v = 1;
        else if (p === 8) st.h = 1;
        else if (p === 9) st.s = 1;
        else if (p === 21 || p === 22) { st.b = 0; st.d = 0; }
        else if (p === 23) st.i = 0;
        else if (p === 24) st.u = 0;
        else if (p === 27) st.v = 0;
        else if (p === 28) st.h = 0;
        else if (p === 29) st.s = 0;
        else if (p >= 30 && p <= 37) st.fg = p - 30;
        else if (p === 39) st.fg = -1;
        else if (p >= 40 && p <= 47) st.bg = p - 40;
        else if (p === 49) st.bg = -1;
        else if (p >= 90 && p <= 97) st.fg = p - 90 + 8;
        else if (p >= 100 && p <= 107) st.bg = p - 100 + 8;
        else if (p === 38 || p === 48 || p === 58) {
          let c = null;
          if (ps[k + 1] === 5 && ps[k + 2] >= 0) { c = Math.min(255, ps[k + 2]); k += 2; }
          else if (ps[k + 1] === 2) {
            const hx = (n) => Math.max(0, Math.min(255, n || 0)).toString(16).padStart(2, "0");
            c = `#${hx(ps[k + 2])}${hx(ps[k + 3])}${hx(ps[k + 4])}`; k += 4;
          }
          if (c !== null && p === 38) st.fg = c;
          if (c !== null && p === 48) st.bg = c;
        }
      }
      cur = mkStyle(st);
    }

    function setMode(priv, ps, on) {
      for (const p of ps) {
        if (!priv) { if (p === 4) insertMode = on; continue; }
        if (p === 1) appCursor = on;
        else if (p === 6) { originMode = on; setCursor(0, on ? top : 0); }
        else if (p === 7) autowrap = on;
        else if (p === 25) { cursorVisible = on; dirty.add(y); schedule(); }
        else if (p === 47 || p === 1047) switchAlt(on, false);
        else if (p === 1049) switchAlt(on, true);
        else if (p === 2004) bracketed = on;
      }
    }

    function csi(final) {
      const priv = params.startsWith("?");
      const gt = params.startsWith(">");
      const raw = params.replace(/^[?>=<]/, "");
      const ps = raw === "" ? [] : raw.split(/[;:]/).map((v) => (v === "" ? NaN : parseInt(v, 10)));
      const n = (i, d = 1) => (isNaN(ps[i]) || ps[i] === undefined || ps[i] === 0 ? d : ps[i]);
      const n0 = (i) => (isNaN(ps[i]) || ps[i] === undefined ? 0 : ps[i]);
      if (inter === " " && final === "q") return; // cursor shape
      if (inter === "!" && final === "p") { resetAll(); return; } // soft reset
      switch (final) {
        case "@": { const row = screen[y]; for (let k = 0; k < n(0); k++) row.splice(x, 0, blankCell(eraseStyle())); row.length = cols; dirty.add(y); schedule(); break; }
        case "A": setCursor(x, Math.max(y - n(0), y >= top ? top : 0)); break;
        case "B": setCursor(x, Math.min(y + n(0), y <= bottom ? bottom : rows - 1)); break;
        case "C": case "a": setCursor(x + n(0), y); break;
        case "D": setCursor(x - n(0), y); break;
        case "E": setCursor(0, y + n(0)); break;
        case "F": setCursor(0, y - n(0)); break;
        case "G": case "`": setCursor(n(0) - 1, y); break;
        case "H": case "f": setCursor(n(1) - 1, (originMode ? top : 0) + n(0) - 1); break;
        case "I": setCursor((Math.floor(x / 8) + n(0)) * 8, y); break;
        case "Z": setCursor((Math.ceil(x / 8) - n(0)) * 8, y); break;
        case "J": {
          const m = n0(0);
          if (m === 0) { eraseRange(y, x, cols - 1); for (let r = y + 1; r < rows; r++) eraseRange(r, 0, cols - 1); }
          else if (m === 1) { eraseRange(y, 0, x); for (let r = 0; r < y; r++) eraseRange(r, 0, cols - 1); }
          else if (m === 2) { for (let r = 0; r < rows; r++) eraseRange(r, 0, cols - 1); }
          else if (m === 3) sbEl.innerHTML = "";
          break;
        }
        case "K": { const m = n0(0); if (m === 0) eraseRange(y, x, cols - 1); else if (m === 1) eraseRange(y, 0, x); else eraseRange(y, 0, cols - 1); break; }
        case "L": if (y >= top && y <= bottom) { scrollDown(n(0), y, bottom); setCursor(0, y); } break;
        case "M": if (y >= top && y <= bottom) { scrollUp(n(0), y, bottom); setCursor(0, y); } break;
        case "P": { const row = screen[y]; row.splice(x, Math.min(n(0), cols - x)); while (row.length < cols) row.push(blankCell(eraseStyle())); dirty.add(y); schedule(); break; }
        case "S": scrollUp(n(0)); break;
        case "T": if (!gt) scrollDown(n(0)); break;
        case "X": eraseRange(y, x, x + n(0) - 1); break;
        case "b": { const prev = screen[y][Math.max(0, x - 1)]; if (prev) for (let k = 0; k < n(0); k++) print(prev.c || " ", (prev.c || " ").codePointAt(0)); break; }
        case "c": if (gt) onData("\x1b[>0;10;1c"); else if (!priv) onData("\x1b[?62;22c"); break;
        case "d": setCursor(x, (originMode ? top : 0) + n(0) - 1); break;
        case "e": setCursor(x, y + n(0)); break;
        case "h": setMode(priv, ps, true); break;
        case "l": setMode(priv, ps, false); break;
        case "m": if (!gt) sgr(ps); break;
        case "n":
          if (n0(0) === 5) onData("\x1b[0n");
          else if (n0(0) === 6) onData(`\x1b[${y + 1 - (originMode ? top : 0)};${Math.min(x, cols - 1) + 1}R`);
          break;
        case "r":
          if (!priv) {
            const t = n(0) - 1;
            const b = (ps[1] ? ps[1] : rows) - 1;
            if (t < b && b < rows) { top = t; bottom = b; setCursor(0, originMode ? top : 0); }
          }
          break;
        case "s": if (!priv) saved = saveState(); break;
        case "u": if (!priv && saved) restoreState(saved); break;
        default: break; // t (window ops), g (tab clear), p, q, ...: ignored
      }
    }

    function escFinal(ch) {
      switch (ch) {
        case "7": saved = saveState(); break;
        case "8": if (saved) restoreState(saved); break;
        case "D": lineFeed(); break;
        case "E": x = 0; wrapPending = false; lineFeed(); break;
        case "M": wrapPending = false; reverseIndex(); break;
        case "c": resetAll(); break;
        default: break; // =, >, H (tab set), ...
      }
    }

    function write(data) {
      if (!data) return;
      for (const ch of String(data)) {
        const cp = ch.codePointAt(0);
        switch (state) {
          case 0:
            if (cp >= 0x20 && cp !== 0x7f) { print(ch, cp); break; }
            if (cp === 0x1b) { state = 1; inter = ""; break; }
            control(cp);
            break;
          case 1:
            if (ch === "[") { state = 2; params = ""; inter = ""; }
            else if (ch === "]") { state = 3; }
            else if (ch === "P" || ch === "_" || ch === "^" || ch === "X") { state = 5; }
            else if (ch === "(" || ch === ")" || ch === "*" || ch === "+") { state = 4; charsetTarget = ch; }
            else if (ch === "#" || ch === "%" || ch === " ") { state = 4; charsetTarget = ""; }
            else { state = 0; escFinal(ch); }
            break;
          case 2:
            if (cp >= 0x30 && cp <= 0x3f) params += ch;
            else if (cp >= 0x20 && cp <= 0x2f) inter += ch;
            else if (cp >= 0x40 && cp <= 0x7e) { state = 0; csi(ch); }
            else if (cp === 0x1b) { state = 1; }
            else if (cp < 0x20) control(cp);
            else state = 0;
            break;
          case 3: // OSC: title etc. — ignored
            if (cp === 0x07) state = 0;
            else if (cp === 0x1b) state = 6;
            break;
          case 6: state = ch === "\\" ? 0 : 3; break;
          case 4:
            if (charsetTarget === "(") g0Graphics = ch === "0";
            else if (charsetTarget === ")") g1Graphics = ch === "0";
            state = 0;
            break;
          case 5:
            if (cp === 0x1b) state = 7;
            else if (cp === 0x07) state = 0;
            break;
          case 7: state = ch === "\\" ? 0 : 5; break;
          default: state = 0;
        }
      }
      schedule();
    }

    function control(cp) {
      switch (cp) {
        case 0x08: if (x > 0) { x = Math.min(x, cols - 1) - (wrapPending ? 0 : 1); wrapPending = false; touchCursor(); } break;
        case 0x09: { const nx = Math.min(cols - 1, (Math.floor(x / 8) + 1) * 8); wrapPending = false; x = nx; touchCursor(); break; }
        case 0x0a: case 0x0b: case 0x0c: lineFeed(); break;
        case 0x0d: x = 0; wrapPending = false; touchCursor(); break;
        case 0x0e: useG1 = true; break;
        case 0x0f: useG1 = false; break;
        default: break; // BEL and the rest
      }
    }

    // ---- size ----
    function measureCell() {
      // getBoundingClientRect includes CSS transforms (e.g. a modal's scale-in animation); offsetWidth
      // does not, but is rounded. Use the ratio of the two to get the untransformed, unrounded size.
      const r = measure.getBoundingClientRect();
      if (!r.width || !measure.offsetWidth) return;
      const scale = measure.offsetWidth / r.width;
      cw = (r.width * scale) / 40;
      chh = r.height * scale;
    }
    function resize(nc, nr) {
      nc = Math.max(20, Math.min(400, nc | 0));
      nr = Math.max(5, Math.min(200, nr | 0));
      if (nc === cols && nr === rows) return false;
      const fix = (buf) => {
        if (!buf) return;
        for (const row of buf) {
          if (row.length > nc) row.length = nc;
          while (row.length < nc) row.push(blankCell());
        }
      };
      fix(main); fix(alt);
      cols = nc;
      // Fewer rows: lines above the cursor go to scrollback so the cursor stays on screen; the rest
      // come off the bottom. More rows: blank lines at the bottom.
      const adjust = (buf, isMain) => {
        if (!buf) return 0;
        const shift = buf === screen ? Math.max(0, Math.min(buf.length - nr, y - nr + 1)) : 0;
        for (let k = 0; k < shift; k++) { const gone = buf.shift(); if (isMain) pushScrollback(gone); }
        while (buf.length > nr) buf.pop();
        while (buf.length < nr) buf.push(blankRow());
        return shift;
      };
      y -= adjust(main, true) + adjust(alt, false);
      rows = nr;
      top = 0; bottom = rows - 1;
      x = Math.min(x, cols - 1); y = Math.max(0, Math.min(y, rows - 1));
      if (saved) { saved.x = Math.min(saved.x, cols - 1); saved.y = Math.min(saved.y, rows - 1); }
      wrapPending = false;
      buildRows();
      allDirty();
      return true;
    }
    function fit() {
      measureCell();
      const pad = 16;
      const sbw = view.offsetWidth - view.clientWidth;
      const nc = Math.floor((host.clientWidth - pad - sbw) / cw);
      const nr = Math.floor((host.clientHeight - 12) / chh);
      if (nc > 0 && nr > 0 && resize(nc, nr)) onResize(cols, rows);
      return { cols, rows };
    }

    // ---- input ----
    function keySeq(ev) {
      const mod = (ev.shiftKey ? 1 : 0) + (ev.altKey ? 2 : 0) + (ev.ctrlKey ? 4 : 0);
      const csiMod = (code, final) => (mod ? `\x1b[1;${mod + 1}${final}` : (appCursor ? `\x1bO${final}` : `\x1b[${final}`));
      const tilde = (n) => (mod ? `\x1b[${n};${mod + 1}~` : `\x1b[${n}~`);
      switch (ev.key) {
        case "Enter": return ev.altKey ? "\x1b\r" : "\r";
        case "Backspace": return ev.ctrlKey ? "\x08" : (ev.altKey ? "\x1b\x7f" : "\x7f");
        case "Tab": return ev.shiftKey ? "\x1b[Z" : "\t";
        case "Escape": return "\x1b";
        case "ArrowUp": return csiMod(0, "A");
        case "ArrowDown": return csiMod(0, "B");
        case "ArrowRight": return csiMod(0, "C");
        case "ArrowLeft": return csiMod(0, "D");
        case "Home": return csiMod(0, "H");
        case "End": return csiMod(0, "F");
        case "Insert": return tilde(2);
        case "Delete": return tilde(3);
        case "PageUp": return tilde(5);
        case "PageDown": return tilde(6);
        case "F1": return mod ? "\x1b[1;" + (mod + 1) + "P" : "\x1bOP";
        case "F2": return mod ? "\x1b[1;" + (mod + 1) + "Q" : "\x1bOQ";
        case "F3": return mod ? "\x1b[1;" + (mod + 1) + "R" : "\x1bOR";
        case "F4": return mod ? "\x1b[1;" + (mod + 1) + "S" : "\x1bOS";
        case "F5": return tilde(15);
        case "F6": return tilde(17);
        case "F7": return tilde(18);
        case "F8": return tilde(19);
        case "F9": return tilde(20);
        case "F10": return tilde(21);
        case "F11": return tilde(23);
        case "F12": return tilde(24);
        default: break;
      }
      if (ev.ctrlKey && !ev.altKey && ev.key.length === 1) {
        const k = ev.key;
        const c = k.toUpperCase().charCodeAt(0);
        if (c >= 65 && c <= 90) return String.fromCharCode(c - 64);
        const map = { " ": "\x00", "@": "\x00", "2": "\x00", "[": "\x1b", "3": "\x1b", "\\": "\x1c", "4": "\x1c", "]": "\x1d", "5": "\x1d", "^": "\x1e", "6": "\x1e", "_": "\x1f", "-": "\x1f", "7": "\x1f", "?": "\x7f", "8": "\x7f", "/": "\x1f" };
        if (map[k]) return map[k];
      }
      if (ev.altKey && !ev.ctrlKey && ev.key.length === 1) return "\x1b" + ev.key;
      return null;
    }

    function selectionText() {
      const sel = window.getSelection();
      if (!sel || sel.isCollapsed || !host.contains(sel.anchorNode)) return "";
      return sel.toString().split("\n").map((l) => l.replace(/\s+$/, "")).join("\n").replace(/\n+$/, "");
    }
    async function copySelection() {
      const txt = selectionText();
      if (!txt) return false;
      try { await navigator.clipboard.writeText(txt); return true; } catch (_) {
        try { return document.execCommand("copy"); } catch (_e) { return false; }
      }
    }
    function paste(text) {
      if (!text) return;
      let t = String(text).replace(/\r\n/g, "\r").replace(/\n/g, "\r");
      if (bracketed) t = `\x1b[200~${t.replace(/\x1b\[20[01]~/g, "")}\x1b[201~`;
      stick = true;
      onData(t);
    }

    let composing = false;
    ta.addEventListener("compositionstart", () => { composing = true; });
    ta.addEventListener("compositionend", (ev) => { composing = false; if (ev.data) onData(ev.data); ta.value = ""; });
    ta.addEventListener("input", (ev) => {
      if (composing || ev.isComposing) return;
      const v = ta.value;
      ta.value = "";
      if (v) { stick = true; onData(v.replace(/\n/g, "\r")); }
    });
    ta.addEventListener("paste", (ev) => {
      ev.preventDefault();
      paste(ev.clipboardData?.getData("text/plain") || "");
    });
    ta.addEventListener("keydown", (ev) => {
      // The terminal owns the keyboard: no page shortcuts, and Escape must not close the dialog around it.
      ev.stopPropagation();
      if (composing || ev.isComposing || ev.keyCode === 229) return;
      if (ev.metaKey) return; // Cmd+C / Cmd+V on macOS: browser copy & paste
      const k = ev.key.toLowerCase();
      if (ev.ctrlKey && ev.shiftKey && k === "c") { ev.preventDefault(); copySelection(); return; }
      if (ev.ctrlKey && ev.shiftKey && k === "v") return; // browser fires the paste event
      if (ev.ctrlKey && !ev.shiftKey && !ev.altKey && k === "c" && selectionText()) { ev.preventDefault(); copySelection(); window.getSelection()?.removeAllRanges(); return; }
      if (ev.ctrlKey && !ev.shiftKey && !ev.altKey && k === "v") return; // paste
      if (ev.shiftKey && (ev.key === "PageUp" || ev.key === "PageDown")) {
        ev.preventDefault();
        view.scrollTop += (ev.key === "PageUp" ? -1 : 1) * (view.clientHeight - chh);
        return;
      }
      const seq = keySeq(ev);
      if (seq !== null) { ev.preventDefault(); stick = true; onData(seq); }
    });
    ta.addEventListener("focus", () => { host.classList.add("lt-focus"); dirty.add(y); schedule(); });
    ta.addEventListener("blur", () => { host.classList.remove("lt-focus"); dirty.add(y); schedule(); });
    const focus = () => ta.focus({ preventScroll: true });
    host.addEventListener("mouseup", () => { if (!selectionText()) focus(); });
    view.addEventListener("wheel", (ev) => {
      // Full-screen programs (less, man, vim) have no scrollback: turn the wheel into arrow keys.
      if (screen !== alt) return;
      ev.preventDefault();
      const n = Math.max(1, Math.min(5, Math.round(Math.abs(ev.deltaY) / 40)));
      onData((ev.deltaY < 0 ? (appCursor ? "\x1bOA" : "\x1b[A") : (appCursor ? "\x1bOB" : "\x1b[B")).repeat(n));
    }, { passive: false });

    const ro = typeof ResizeObserver === "function" ? new ResizeObserver(() => fit()) : null;
    if (ro) ro.observe(host);

    buildRows();
    resetAll();

    return {
      write,
      focus,
      fit,
      paste,
      copySelection,
      hasSelection: () => !!selectionText(),
      get cols() { return cols; },
      get rows() { return rows; },
      // For tests: the visible screen as plain text.
      screenText: () => screen.map((r) => r.map((c) => c.c).join("").replace(/\s+$/, "")).join("\n"),
      cursor: () => ({ x, y }),
      dispose() {
        if (ro) ro.disconnect();
        if (rafId) cancelAnimationFrame(rafId);
        host.innerHTML = "";
        host.classList.remove("lanmap-term", "lt-focus");
      },
    };
  }

  window.LanMapTerm = { create };
})();
