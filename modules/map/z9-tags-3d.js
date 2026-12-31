/* Z9 Control Center — 3D Tags (Tools): tags with a QR code and sleeves for cables, for a 3D printer, as many as fit on its bed in one file. */
(() => {
  "use strict";

  const { t, esc, toast, saveFile } = window.Z9Core;
  const { tagOf, strapOf, sleeveOf, ringOf, layOut, stl, threeMf, SLOT, BASE } = window.Z9TagModel;
  const Strap = window.Z9TagStrap;
  const KEPT = "z9_3d_tags_v1"; // of this browser: { shape, strapCode, strapWide, square, nozzle, cable, text, depth, colours, w, d }
  const SCALE = 5; // pixels of the preview for a millimetre: one for each square of a letter

  const FIRST = { shape: "tag", strapCode: false, strapWide: 8, square: 1, nozzle: 0.4, cable: 6, text: "up", depth: 0.5, colours: false, w: 220, d: 220 };
  const read = () => { try { return { ...FIRST, ...JSON.parse(localStorage.getItem(KEPT)) }; } catch (_) { return FIRST; } };
  let tags = []; // { title, sub, qr }
  let chosen = 0; // the tag of the large picture

  // Without the name of the page the link is shorter, and so is the code.
  const short = (asset) => ({ title: asset.title, sub: asset.sub, qr: asset.qr.replace("/network-map.html?", "/?") });

  const rowHtml = (tag, i, noCode) => `<div data-tag="${i}" style="display:grid;grid-template-columns:1fr 1fr auto;gap:4px;padding:8px 0;border-bottom:1px solid var(--border)">
      <input type="text" data-k="title" value="${esc(tag.title)}" placeholder="${esc(t("printTitlePh", "Primary Title / SSID"))}" aria-label="${esc(t("printTitlePh", "Primary Title / SSID"))}" />
      <input type="text" data-k="sub" value="${esc(tag.sub)}" placeholder="${esc(t("printSubPh", "Subtitle / Password / Port Trace"))}" aria-label="${esc(t("printSubPh", "Subtitle / Password / Port Trace"))}" />
      <button type="button" class="btn xs" data-drop="${i}" title="${esc(t("rackDesRemoveSlot", "Remove"))}" aria-label="${esc(t("rackDesRemoveSlot", "Remove"))}">✕</button>
      <input type="text" data-k="qr" dir="ltr" ${noCode ? "hidden" : ""} style="grid-column:1/3" value="${esc(tag.qr)}" placeholder="${esc(t("printQrPh", "QR Payload (URL / WIFI:... / Asset ID)"))}" aria-label="${esc(t("printQrPh", "QR Payload (URL / WIFI:... / Asset ID)"))}" />
    </div>`;

  const formHtml = ({ shape, strapCode, strapWide, square, nozzle, cable, text, depth, colours, w, d }) => `
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:14px;align-items:start">
      <div class="settings-card" style="margin:0">
        <div class="settings-card-head"><h3>🏷️ ${esc(t("tag3dTitle", "3D Tags"))}</h3>
          <span style="display:flex;gap:6px;align-items:center;margin-inline-start:auto"><span class="hint" dir="ltr" data-printer></span><button type="button" class="btn xs" id="v47-3d-cog" aria-expanded="false" aria-controls="v47-3d-printer" title="${esc(t("tag3dPrinter", "Printer settings"))}" aria-label="${esc(t("tag3dPrinter", "Printer settings"))}">⚙️</button></span></div>
        <div id="v47-3d-printer" hidden style="margin-bottom:10px;padding:10px;border:1px solid var(--border);border-radius:8px">
          <div style="display:flex;gap:10px;flex-wrap:wrap">
            <label class="hint">${esc(t("tag3dBed", "Print bed (mm)"))}
              <span dir="ltr" style="display:flex;gap:4px;align-items:center;margin-top:3px"><input id="v47-3d-w" type="number" min="50" max="1000" value="${w}" style="width:80px" /> × <input id="v47-3d-d" type="number" min="50" max="1000" value="${d}" style="width:80px" /></span>
            </label>
            <label class="hint">${esc(t("tag3dNozzle", "Nozzle"))}
              <select id="v47-3d-nozzle" style="display:block;width:auto;height:32px;padding-block:0;margin-top:3px">${[0.2, 0.4, 0.6].map((v) => `<option value="${v}" ${v === nozzle ? "selected" : ""}>${v} mm</option>`).join("")}</select>
            </label>
            <label class="hint" data-for="tag strap">${esc(t("tag3dSquare", "Square of the code"))}
              <select id="v47-3d-square" style="display:block;width:auto;height:32px;padding-block:0;margin-top:3px">${[0.8, 1, 1.2, 1.6].map((v) => `<option value="${v}" ${v === square ? "selected" : ""}>${v} mm</option>`).join("")}</select>
            </label>
          </div>
          <label class="hint" style="display:flex;gap:6px;align-items:center;margin-top:8px"><input id="v47-3d-colours" type="checkbox" ${colours ? "checked" : ""} /> ${esc(t("tag3dMulti", "Several filaments (MMU, INDX, AMS): text and code in the second one, 3MF only"))}</label>
          <p class="hint" style="margin:8px 0 0">${esc(t("tag3dSaved", "Saved in this browser when you change something."))}</p>
        </div>
        <p class="hint" data-for="tag" style="margin-top:0">${esc(t("tag3dHint", "Tags for a 3D printer, with a hole for a zip tie. Print the tag light and the raised code dark, or a phone cannot read it."))}</p>
        <label class="hint" style="display:block;margin-bottom:6px">${esc(t("tag3dShape", "Shape"))}
          <select id="v47-3d-shape" class="btn xs" style="display:block;width:100%;margin-top:3px">
            <option value="tag" ${shape === "tag" ? "selected" : ""}>🏷️ ${esc(t("tag3dShapeTag", "Tag with a QR code and a hole for a zip tie"))}</option>
            <option value="strap" ${shape === "strap" ? "selected" : ""}>🔗 ${esc(t("tag3dShapeStrap", "Label with a strap, for PETG or TPU"))}</option>
            <option value="sleeve" ${shape === "sleeve" ? "selected" : ""}>🔌 ${esc(t("tag3dShapeSleeve", "Sleeve that clips onto the cable"))}</option>
          </select>
        </label>
        <div data-find>${window.Z9AssetPicker.html("v47-3d")}</div>
        <div data-find style="margin-top:6px">${window.Z9AssetPicker.html("v47-3d-cable", "cable")}</div>
        <div data-tags style="max-height:420px;overflow:auto;margin:6px 0"></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
          <button type="button" class="btn xs" id="v47-3d-empty">➕ ${esc(t("tag3dAddEmpty", "Add empty tag"))}</button>
          <button type="button" class="btn xs" id="v47-3d-clear">${esc(t("clearBtn", "Clear"))}</button>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <label class="hint" data-for="sleeve strap">${esc(t("tag3dCable", "Cable diameter (mm)"))}
            <input id="v47-3d-cable-mm" type="number" min="2" max="25" step="0.1" value="${cable}" style="display:block;width:80px;margin-top:3px" />
          </label>
          <label class="hint" data-for="strap">${esc(t("tag3dStrapWide", "Width of the strap (mm)"))}
            <select id="v47-3d-strap-wide" style="display:block;margin-top:3px;height:32px;padding-block:0">
              ${[[8, t("tag3dStrapSmall", "Small")], [12, t("tag3dStrapMedium", "Medium")], [16, t("tag3dStrapLarge", "Wide")]].map(([mm, name]) => `<option value="${mm}" ${mm === strapWide ? "selected" : ""}>${esc(name)} · ${mm}</option>`).join("")}
            </select>
          </label>
          <div data-for="strap" style="align-self:end;padding-bottom:7px"><label class="hint" style="display:flex;gap:6px;align-items:center"><input id="v47-3d-strap-code" type="checkbox" ${strapCode ? "checked" : ""} /> ${esc(t("tag3dStrapCode", "With QR code"))}</label></div>
          <label class="hint" data-for="sleeve">${esc(t("tag3dText", "Text"))}
            <select id="v47-3d-text" style="display:block;width:auto;height:32px;padding-block:0;margin-top:3px"><option value="up">${esc(t("tag3dTextUp", "Raised"))}</option><option value="in" ${text === "in" ? "selected" : ""}>${esc(t("tag3dTextIn", "Engraved"))}</option></select>
          </label>
          <label class="hint" data-for="sleeve">${esc(t("tag3dDepth", "Depth of the text (mm)"))}
            <input id="v47-3d-depth" type="number" min="0.2" max="0.8" step="0.1" value="${depth}" style="display:block;width:80px;margin-top:3px" />
          </label>
        </div>
      </div>
      <div class="settings-card" style="margin:0" data-beds></div>
    </div>`;

  function preview(bed, { w, d }, marked) {
    const c = document.createElement("canvas");
    c.width = w * SCALE;
    c.height = d * SCALE;
    c.style.cssText = "display:block;width:100%;border:1px solid var(--border);border-radius:6px";
    const g = c.getContext("2d");
    const box = (colour, x, y, bw, bh, r) => { // y counts from the front of the bed, which is below
      g.fillStyle = colour;
      g.beginPath();
      g.roundRect(x * SCALE, (d - y - bh) * SCALE, bw * SCALE, bh * SCALE, r * SCALE);
      g.fill();
    };
    box("#64748b", 0, 0, w, d, 0);
    const mark = (x, y, tag) => {
      g.strokeStyle = "#38bdf8";
      g.lineWidth = SCALE;
      g.strokeRect((x - 1) * SCALE, (d - y - tag.h - 1) * SCALE, (tag.w + 2) * SCALE, (tag.h + 2) * SCALE);
    };
    for (const { tag, x, y } of bed) {
      if (tag.strap) {
        Strap.outlinesOf(tag.strap).forEach((line, i) => {
          g.fillStyle = i ? "#64748b" : "#ffffff";
          g.beginPath();
          for (const [px, py] of line) g.lineTo((x + px) * SCALE, (d - y - py) * SCALE);
          g.fill();
        });
      } else if (tag.sleeve) {
        const { pairs, first, last } = ringOf(tag.sleeve);
        g.fillStyle = "#ffffff";
        g.beginPath();
        for (const [px, py] of [...pairs.map((p) => p[0]), ...last, ...pairs.map((p) => p[1]).reverse(), ...[...first].reverse()]) g.lineTo((x + tag.w / 2 + px) * SCALE, (d - y - tag.h / 2 - py) * SCALE);
        g.fill();
        if (tag === marked) mark(x, y, tag);
        continue;
      }
      if (tag.slot) {
        box("#ffffff", x, y, tag.w, tag.h, 2.5);
        box("#64748b", x + tag.slot.x - SLOT.w / 2, y + tag.slot.y - SLOT.h / 2, SLOT.w, SLOT.h, SLOT.h / 2);
      }
      g.fillStyle = "#000000";
      for (const p of tag.parts) {
        const size = p.size * SCALE, left = (x + p.x) * SCALE, top = (d - y - p.y) * SCALE - p.cells.length * size;
        p.cells.forEach((row, r) => row.forEach((on, k) => { if (on) g.fillRect(Math.round(left + k * size), Math.round(top + r * size), Math.ceil(size), Math.ceil(size)); }));
      }
      if (tag === marked) mark(x, y, tag);
    }
    return c;
  }

  // The text of the sleeves, as it lies around them.
  function flatText(bed) {
    const out = document.createElement("div");
    out.style.cssText = "display:flex;flex-wrap:wrap;gap:8px;margin-top:8px";
    for (const { tag } of bed) {
      const c = document.createElement("canvas"), cells = tag.parts[0]?.cells || [];
      c.width = tag.sleeve.length * SCALE;
      c.height = cells.length + 10; // a square of a letter is one pixel
      c.style.cssText = "background:#fff;border-radius:4px;max-width:100%;height:auto";
      const g = c.getContext("2d");
      cells.forEach((row, r) => row.forEach((on, k) => { if (on) g.fillRect(Math.round((c.width - row.length) / 2) + k, r + 5, 1, 1); }));
      out.append(c);
    }
    return out;
  }

  function draw(box) {
    box.innerHTML = formHtml(read());
    const list = box.querySelector("[data-tags]"), beds = box.querySelector("[data-beds]"), el = (id) => box.querySelector(`#v47-3d-${id}`);

    function show() {
      const set = read(), sleeve = set.shape === "sleeve";
      box.querySelectorAll("[data-for]").forEach((part) => { part.hidden = !part.dataset.for.split(" ").includes(set.shape); });
      box.querySelector("[data-printer]").textContent = `${set.w} × ${set.d} · ${set.nozzle} mm`;
      beds.innerHTML = "";
      if (!tags.length) { beds.innerHTML = `<p class="hint">${esc(t("tag3dNone", "Search for a device, or add an empty tag, for example for a cable."))}</p>`; return; }
      let laid, made;
      try { made = tags.map((x) => (sleeve ? sleeveOf(x, { cable: set.cable, depth: set.depth, engraved: set.text === "in", nozzle: set.nozzle }) : (set.shape === "strap" ? strapOf : tagOf)(x, set))); laid = layOut(made, set.w, set.d); } catch (e) { beds.innerHTML = `<p class="hint">⚠️ ${esc(e.message)}</p>`; return; }
      const strap = set.shape === "strap" ? `${t("tag3dStrapHint", "Print it flat in PETG or TPU. Put the strap around the cable to the back, its tip up through the first slot and down through the second, and pull.")} ` : "";
      beds.innerHTML = `<p class="hint" style="margin-top:0">${esc(strap)}${esc(sleeve ? t("tag3dSleeveHint", "Print the sleeves standing, as they are in the file. One colour is enough. There is no room for a QR code.") : t("tag3dColour", "With one nozzle, change to the dark filament at a height of {mm} mm. With several filaments, use 3MF: the tags and the raised codes are two parts in it.").replace("{mm}", String(made[0].top || BASE)))}</p>`;
      chosen = Math.min(chosen, tags.length - 1);
      const turnIt = t("tag3dTurn", "Drag the model to turn it. Click another one on the print bed to see it here.");
      beds.append(window.Z9TagView.viewOf(made[chosen], set.colours, `${tags[chosen].title}. ${turnIt}`));
      beds.insertAdjacentHTML("beforeend", `<p class="hint" style="margin:4px 0 12px">${esc(turnIt)}</p>`);
      laid.forEach((bed, i) => {
        const part = document.createElement("div");
        part.style.marginBottom = "14px";
        part.innerHTML = `<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:6px">
            <strong style="margin-inline-end:auto">${esc(t("tag3dBedNo", "Print bed {n} of {all} · tags: {count}").replace("{n}", String(i + 1)).replace("{all}", String(laid.length)).replace("{count}", String(bed.length)))}</strong>
            <button type="button" class="btn xs primary" data-file="3mf">⬇️ 3MF</button><button type="button" class="btn xs" data-file="stl">⬇️ STL</button></div>`;
        const map = preview(bed, set, made[chosen]);
        map.addEventListener("click", (e) => {
          const at = map.getBoundingClientRect(), x = ((e.clientX - at.left) / at.width) * set.w, y = (1 - (e.clientY - at.top) / at.height) * set.d;
          const there = bed.find((b) => x >= b.x && x <= b.x + b.tag.w && y >= b.y && y <= b.y + b.tag.h);
          if (there) { chosen = made.indexOf(there.tag); show(); }
        });
        part.append(map);
        if (sleeve) part.append(flatText(bed));
        part.querySelectorAll("[data-file]").forEach((b) => b.addEventListener("click", async () => {
          b.disabled = true;
          try { saveFile(`z9-tags${laid.length > 1 ? `-${i + 1}` : ""}.${b.dataset.file}`, await (b.dataset.file === "stl" ? stl(bed) : threeMf(bed, set.colours))); } catch (e) { toast(e.message, "err"); }
          b.disabled = false;
        }));
        beds.append(part);
      });
    }

    function drawList() {
      list.innerHTML = tags.map((x, i) => rowHtml(x, i, read().shape === "sleeve" || (read().shape === "strap" && !read().strapCode))).join("");
      show();
    }
    const add = (more) => { tags.push(...more); drawList(); list.scrollTop = list.scrollHeight; };

    let wait = 0;
    list.addEventListener("input", (e) => {
      tags[Number(e.target.closest("[data-tag]").dataset.tag)][e.target.dataset.k] = e.target.value;
      clearTimeout(wait);
      wait = setTimeout(show, 250);
    });
    list.addEventListener("click", (e) => {
      const b = e.target.closest("[data-drop]");
      if (b) { tags.splice(Number(b.dataset.drop), 1); drawList(); }
    });
    box.querySelectorAll("[data-find]").forEach((find) => window.Z9AssetPicker.wire(find, (asset) => add([short(asset)]),
      (assets) => add(assets.map(short).filter((x) => !tags.some((y) => y.qr === x.qr)))));
    el("empty").addEventListener("click", () => { add([{ title: "", sub: "", qr: "" }]); list.lastElementChild.querySelector("input").focus(); });
    el("cog").addEventListener("click", () => {
      const open = el("printer").hidden;
      el("printer").hidden = !open;
      el("cog").setAttribute("aria-expanded", String(open));
    });
    el("clear").addEventListener("click", () => { tags = []; drawList(); });
    for (const id of ["shape", "w", "d", "square", "cable-mm", "text", "depth", "nozzle", "colours", "strap-code", "strap-wide"]) el(id).addEventListener("change", () => {
      if (!el(id).reportValidity()) return;
      const num = (field, key) => Number(el(field).value) || FIRST[key];
      localStorage.setItem(KEPT, JSON.stringify({ shape: el("shape").value, strapCode: el("strap-code").checked, strapWide: num("strap-wide", "strapWide"), square: num("square", "square"), nozzle: num("nozzle", "nozzle"), colours: el("colours").checked, cable: num("cable-mm", "cable"), text: el("text").value, depth: num("depth", "depth"), w: num("w", "w"), d: num("d", "d") }));
      drawList();
    });
    drawList();
  }

  window.Z9ToolsTab.addPage({ id: "tags3d", order: 25, label: () => `🧊 ${t("tag3dTitle", "3D Tags")}`, draw });
})();
