/* Z9 Control Center — 3D Tags (Tools): tags with a QR code for a 3D printer, as many as fit on its bed in one file. */
(() => {
  "use strict";

  const { t, esc, toast, saveFile } = window.Z9Core;
  const { tagOf, layOut, stl, threeMf, SLOT, BASE } = window.Z9TagModel;
  const KEPT = "z9_3d_tags_v1"; // of this browser: { square, w, d }
  const SCALE = 5; // pixels of the preview for a millimetre: one for each square of a letter

  const read = () => { try { return { square: 1, w: 220, d: 220, ...JSON.parse(localStorage.getItem(KEPT)) }; } catch (_) { return { square: 1, w: 220, d: 220 }; } };
  let tags = []; // { title, sub, qr }

  // Without the name of the page the link is shorter, and so is the code.
  const short = (asset) => ({ title: asset.title, sub: asset.sub, qr: asset.qr.replace("/network-map.html?", "/?") });

  const rowHtml = (tag, i) => `<div data-tag="${i}" style="display:grid;grid-template-columns:1fr 1fr auto;gap:4px;padding:8px 0;border-bottom:1px solid var(--border)">
      <input type="text" data-k="title" value="${esc(tag.title)}" placeholder="${esc(t("printTitlePh", "Primary Title / SSID"))}" aria-label="${esc(t("printTitlePh", "Primary Title / SSID"))}" />
      <input type="text" data-k="sub" value="${esc(tag.sub)}" placeholder="${esc(t("printSubPh", "Subtitle / Password / Port Trace"))}" aria-label="${esc(t("printSubPh", "Subtitle / Password / Port Trace"))}" />
      <button type="button" class="btn xs" data-drop="${i}" title="${esc(t("rackDesRemoveSlot", "Remove"))}" aria-label="${esc(t("rackDesRemoveSlot", "Remove"))}">✕</button>
      <input type="text" data-k="qr" dir="ltr" style="grid-column:1/3" value="${esc(tag.qr)}" placeholder="${esc(t("printQrPh", "QR Payload (URL / WIFI:... / Asset ID)"))}" aria-label="${esc(t("printQrPh", "QR Payload (URL / WIFI:... / Asset ID)"))}" />
    </div>`;

  const formHtml = ({ square, w, d }) => `
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:14px;align-items:start">
      <div class="settings-card" style="margin:0">
        <div class="settings-card-head"><h3>🏷️ ${esc(t("tag3dTitle", "3D Tags"))}</h3></div>
        <p class="hint" style="margin-top:0">${esc(t("tag3dHint", "Tags for a 3D printer, with a hole for a zip tie. Print the tag light and the raised code dark, or a phone cannot read it."))}</p>
        <div data-find>${window.Z9AssetPicker.html("v47-3d")}</div>
        <div data-tags style="max-height:420px;overflow:auto;margin:6px 0"></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
          <button type="button" class="btn xs" id="v47-3d-empty">➕ ${esc(t("tag3dAddEmpty", "Add empty tag"))}</button>
          <button type="button" class="btn xs" id="v47-3d-clear">${esc(t("clearBtn", "Clear"))}</button>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <label class="hint">${esc(t("tag3dBed", "Print bed (mm)"))}
            <span dir="ltr" style="display:flex;gap:4px;align-items:center;margin-top:3px"><input id="v47-3d-w" type="number" min="50" max="1000" value="${w}" style="width:80px" /> × <input id="v47-3d-d" type="number" min="50" max="1000" value="${d}" style="width:80px" /></span>
          </label>
          <label class="hint">${esc(t("tag3dSquare", "Square of the code"))}
            <select id="v47-3d-square" class="btn xs" style="display:block;margin-top:3px">${[0.8, 1, 1.2, 1.6].map((v) => `<option value="${v}" ${v === square ? "selected" : ""}>${v} mm</option>`).join("")}</select>
          </label>
        </div>
      </div>
      <div class="settings-card" style="margin:0" data-beds></div>
    </div>`;

  function preview(bed, { w, d }) {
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
    for (const { tag, x, y } of bed) {
      box("#ffffff", x, y, tag.w, tag.h, 2.5);
      box("#64748b", x + tag.slot.x - SLOT.w / 2, y + tag.slot.y - SLOT.h / 2, SLOT.w, SLOT.h, SLOT.h / 2);
      g.fillStyle = "#000000";
      for (const p of tag.parts) {
        const size = p.size * SCALE, left = (x + p.x) * SCALE, top = (d - y - p.y) * SCALE - p.cells.length * size;
        p.cells.forEach((row, r) => row.forEach((on, k) => { if (on) g.fillRect(Math.round(left + k * size), Math.round(top + r * size), Math.ceil(size), Math.ceil(size)); }));
      }
    }
    return c;
  }

  function draw(box) {
    box.innerHTML = formHtml(read());
    const list = box.querySelector("[data-tags]"), beds = box.querySelector("[data-beds]"), el = (id) => box.querySelector(`#v47-3d-${id}`);

    function show() {
      const set = read();
      beds.innerHTML = "";
      if (!tags.length) { beds.innerHTML = `<p class="hint">${esc(t("tag3dNone", "Search for a device, or add an empty tag, for example for a cable."))}</p>`; return; }
      let laid;
      try { laid = layOut(tags.map((x) => tagOf(x, set.square)), set.w, set.d); } catch (e) { beds.innerHTML = `<p class="hint">⚠️ ${esc(e.message)}</p>`; return; }
      beds.innerHTML = `<p class="hint" style="margin-top:0">${esc(t("tag3dColour", "With one nozzle, change to the dark filament at a height of {mm} mm. With several filaments, use 3MF: the tags and the raised codes are two parts in it.").replace("{mm}", String(BASE)))}</p>`;
      laid.forEach((bed, i) => {
        const part = document.createElement("div");
        part.style.marginBottom = "14px";
        part.innerHTML = `<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:6px">
            <strong style="margin-inline-end:auto">${esc(t("tag3dBedNo", "Print bed {n} of {all} · tags: {count}").replace("{n}", String(i + 1)).replace("{all}", String(laid.length)).replace("{count}", String(bed.length)))}</strong>
            <button type="button" class="btn xs primary" data-file="3mf">⬇️ 3MF</button><button type="button" class="btn xs" data-file="stl">⬇️ STL</button></div>`;
        part.append(preview(bed, set));
        part.querySelectorAll("[data-file]").forEach((b) => b.addEventListener("click", async () => {
          b.disabled = true;
          try { saveFile(`z9-tags${laid.length > 1 ? `-${i + 1}` : ""}.${b.dataset.file}`, await (b.dataset.file === "stl" ? stl(bed) : threeMf(bed))); } catch (e) { toast(e.message, "err"); }
          b.disabled = false;
        }));
        beds.append(part);
      });
    }

    function drawList() {
      list.innerHTML = tags.map(rowHtml).join("");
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
    window.Z9AssetPicker.wire(box.querySelector("[data-find]"), (asset) => add([short(asset)]),
      (assets) => add(assets.map(short).filter((x) => !tags.some((y) => y.qr === x.qr))));
    el("empty").addEventListener("click", () => { add([{ title: "", sub: "", qr: "" }]); list.lastElementChild.querySelector("input").focus(); });
    el("clear").addEventListener("click", () => { tags = []; drawList(); });
    for (const id of ["w", "d", "square"]) el(id).addEventListener("change", () => {
      if (!el(id).reportValidity()) return;
      localStorage.setItem(KEPT, JSON.stringify({ square: Number(el("square").value), w: Number(el("w").value) || 220, d: Number(el("d").value) || 220 }));
      show();
    });
    drawList();
  }

  window.Z9ToolsTab.addPage({ id: "tags3d", order: 25, label: () => `🧊 ${t("tag3dTitle", "3D Tags")}`, draw });
})();
