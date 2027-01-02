/* Z9 Control Center — QR & cable print studio (Tools): labels, asset stickers and Wi-Fi cards with a live preview. */
(() => {
  "use strict";

  const { t, esc, toast, drawCard, printHtml, qrSvg, languageOptions } = window.Z9Core;

  // The words printed on a label, in the language picked for it.
  async function labelWords(code) {
    await window.Z9I18n.loadLangPack(code);
    const pack = window.Z9I18n.TRANSLATIONS[code]?.ui || {};
    return {
      wifi: pack.printGuestWifi || "Guest Wi-Fi", asset: pack.printAsset || "Z9 Control Center asset",
      jack: pack.printWallJack || "Wall jack / rack port", wrap: pack.printWrap || "Wrap-around",
    };
  }

  function labelHtml({ type, size, title, sub, qr }, words) {
    const w = { sm: 230, lg: 390 }[size] || 310;
    if (type === "cable") {
      return `<div style="width:${w}px;border:2px dashed #334155;border-radius:8px;padding:10px 14px;background:#fff;display:flow-root;font-family:ui-monospace,Consolas,monospace">
        ${qr ? `<div style="float:inline-end;line-height:0;margin-inline-start:8px">${qrSvg(qr, 72)}</div>` : ""}
        <div style="font-weight:800;font-size:13px;border-bottom:1px solid #cbd5e1;padding-bottom:4px;margin-bottom:4px">🔌 ${esc(title)}</div>
        <div style="font-size:11px;color:#334155">${esc(sub)}</div>
        <div style="font-size:10px;color:#64748b;margin-top:4px;border-top:1px dotted #cbd5e1;padding-top:3px"><span style="text-transform:uppercase">${esc(words.wrap)}</span> · ${esc(title)}</div>
      </div>`;
    }
    if (type === "walljack") {
      return `<div style="width:${w}px;border:2px solid #0f172a;border-radius:6px;padding:12px 16px;background:#fff;text-align:center">
        <div style="font-size:10px;letter-spacing:.1em;text-transform:uppercase;color:#475569">${esc(words.jack)}</div>
        <div style="font-size:20px;font-weight:800;margin:4px 0">${esc(title)}</div>
        <div style="font-family:ui-monospace,Consolas,monospace;font-size:11.5px;color:#334155">${esc(sub)}</div>
      </div>`;
    }
    const px = { sm: 72, lg: 160 }[size] || 105;
    const code = qrSvg(qr || title, px) || `<span style="display:block;width:${px}px;line-height:1.3;font-size:10px;color:#b91c1c">${esc(t("qrTooLong", "Too long for a QR code"))}</span>`;
    return `<div style="width:${w}px;border:2px solid #0ea5e9;border-radius:14px;padding:16px;background:#fff;display:flex;gap:14px;align-items:center;box-shadow:0 8px 24px rgba(15,23,42,.12)">
      <div style="flex-shrink:0;line-height:0;border-radius:6px;border:1px solid #cbd5e1;background:#fff;padding:4px">${code}</div>
      <div style="min-width:0;flex:1">
        <div style="font-size:10px;font-weight:700;text-transform:uppercase;color:#0284c7">${type === "wifi" ? `📶 ${esc(words.wifi)}` : `🏷️ ${esc(words.asset)}`}</div>
        <div style="font-size:15px;font-weight:800;margin:2px 0;word-break:break-word">${esc(title)}</div>
        <div style="font-size:11.5px;color:#475569;word-break:break-word">${esc(sub)}</div>
      </div>
    </div>`;
  }

  const formHtml = () => `
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:14px">
      <div class="settings-card" style="margin:0">
        <div class="settings-card-head"><h3>🖨️ ${esc(t("printCfgTitle", "QR & Label Designer"))}</h3></div>
        <div style="display:flex;flex-direction:column;gap:8px">
          <label class="hint">${esc(t("printTypeLbl", "Template Type"))}
            <select id="v47-ps-type" class="btn xs" style="width:100%;margin-top:3px">
              <option value="wifi">📶 ${esc(t("guestWifiPsOptWifi", "Guest Wi-Fi QR Card"))}</option>
              <option value="asset">🏷️ ${esc(t("printOptAsset", "Device Asset QR Sticker"))}</option>
              <option value="cable">🔌 ${esc(t("printOptCable", "Patch-Cord Wrap Cable Tag"))}</option>
              <option value="walljack">🧱 ${esc(t("printOptJack", "Wall-Jack / Rack Port Label"))}</option>
            </select>
          </label>
          <label class="hint">${esc(t("printSizeLbl", "Label Size"))}
            <select id="v47-ps-size" class="btn xs" style="width:100%;margin-top:3px">
              <option value="sm">${esc(t("printSizeSm", "Compact (50 × 25 mm)"))}</option>
              <option value="md" selected>${esc(t("printSizeMd", "Standard (90 × 55 mm)"))}</option>
              <option value="lg">${esc(t("printSizeLg", "Poster / Lobby Card (A5)"))}</option>
            </select>
          </label>
          <label class="hint">🌐 ${esc(t("languageLabel", "Language"))}
            <select id="v47-ps-lang" class="btn xs" style="width:100%;margin-top:3px">${languageOptions()}</select>
          </label>
          <div id="v47-ps-asset">${window.Z9AssetPicker.html()}</div>
          <div id="v47-ps-cable">${window.Z9AssetPicker.html("v47-ps-cb", "cable")}</div>
          <input id="v47-ps-title" type="text" value="Core-SW1 · Gi1/0/4" placeholder="${esc(t("printTitlePh", "Primary Title / SSID"))}" />
          <input id="v47-ps-sub" type="text" value="PP-01/P04 → Office LR-01 (Cat6A · VLAN 10)" placeholder="${esc(t("printSubPh", "Subtitle / Password / Port Trace"))}" />
          <input id="v47-ps-qr" type="text" value="${esc(window.location.origin)}/" placeholder="${esc(t("printQrPh", "QR Payload (URL / WIFI:... / Asset ID)"))}" />
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs primary" id="v47-ps-print">🖨️ ${esc(t("printLabelsBtn", "Print Labels"))}</button>
            <a id="v47-ps-cable-link" href="/api/v45/cable-book/labels" target="_blank" class="btn xs" style="text-decoration:none">🔌 ${esc(t("printCableSheetBtn", "Cable Book Sheet"))}</a>
            <button type="button" class="btn xs" id="v47-ps-legacy">🏷️ ${esc(t("printAllPatchBtn", "All Patch Labels"))}</button>
            <button type="button" class="btn xs" id="v47-ps-assets">📱 ${esc(t("printQrAssetsBtn", "Print All Device Asset QR Stickers"))}</button>
          </div>
          <div id="v47-ps-label-printers"></div>
          <div id="v47-ps-dymo"></div>
        </div>
      </div>
      <div class="settings-card" style="margin:0;display:flex;flex-direction:column">
        <div class="settings-card-head"><h3>👁️ ${esc(t("printPrevTitle", "Live Print-Sheet Visual Preview"))}</h3></div>
        <div id="v47-ps-preview" style="background:#f8fafc;color:#0f172a;border-radius:10px;padding:24px;min-height:280px;flex:1;display:flex;align-items:center;justify-content:center"></div>
      </div>
    </div>`;

  let asked = 0;

  function draw(box) {
    if (!box.firstElementChild) box.innerHTML = `<div></div><div id="v47-studio-cable-book-host" style="margin-top:14px"></div>`;
    const form = box.firstElementChild;
    drawCard(form, formHtml());
    const val = (id) => form.querySelector(`#v47-ps-${id}`).value;
    // A cable has a code only when it leads somewhere: not with the address that the field begins with.
    const label = () => ({ type: val("type"), size: val("size"), title: val("title"), sub: val("sub"), qr: val("type") === "cable" && val("qr") === `${location.origin}/` ? "" : val("qr") });
    const redrawDymo = window.Z9Dymo.mount(form.querySelector("#v47-ps-dymo"), label);
    const redrawPrinters = window.Z9LabelPrinters.mount(form.querySelector("#v47-ps-label-printers"), label);
    const preview = async () => {
      const mine = ++asked;
      for (const kind of ["asset", "cable"]) form.querySelector(`#v47-ps-${kind}`).style.display = val("type") === kind ? "" : "none";
      redrawDymo();
      redrawPrinters();
      const code = val("lang");
      form.querySelector("#v47-ps-cable-link").href = `/api/v45/cable-book/labels?lang=${encodeURIComponent(code)}`;
      const words = await labelWords(code);
      if (mine !== asked) return; // something was typed meanwhile
      form.querySelector("#v47-ps-preview").innerHTML = labelHtml(label(), words);
    };
    form.querySelectorAll("input[type=text], label > select").forEach((el) => el.addEventListener("input", preview));
    for (const kind of ["asset", "cable"]) window.Z9AssetPicker.wire(form.querySelector(`#v47-ps-${kind}`), (asset) => {
      for (const id of ["title", "sub", "qr"]) form.querySelector(`#v47-ps-${id}`).value = asset[id];
      preview();
    });
    form.querySelector("#v47-ps-legacy").addEventListener("click", () => document.getElementById("btn-print-labels")?.click());
    form.querySelector("#v47-ps-assets").addEventListener("click", () => window.Z9Stickers.print());
    form.querySelector("#v47-ps-print").addEventListener("click", () => printHtml(`<!doctype html><html lang="${esc(val("lang"))}"><head><meta charset="utf-8"><title>${esc(val("title"))}</title><style>body{font-family:system-ui,sans-serif;padding:24px;display:flex;flex-wrap:wrap;gap:16px}</style></head><body>${form.querySelector("#v47-ps-preview").innerHTML}</body></html>`));
    preview().catch((e) => toast(e.message, "err"));
    window.Z9CableBook?.mount?.();
  }

  window.Z9ToolsTab.addPage({ id: "studio", order: 20, label: () => `🖨️ ${t("printToolsStudioTab", "QR & Cable Print Studio")}`, draw });
})();
