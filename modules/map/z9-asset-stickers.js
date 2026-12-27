/* Z9 Control Center — The page with the QR stickers of all devices (Tools, QR & Cable Print Studio). */
(() => {
  "use strict";

  const { t, esc, nodeIp, qrSvg, toast } = window.LanMapCore;

  function printAllAssetStickers() {
    const topo = window.LanMapApp?.getData?.() || window.topologyData || {};
    const nodes = topo.nodes || [];
    const w = window.open("", "_blank", "width=860,height=720");
    if (!w) return toast(t("popupBlocked", "The browser blocked the new window. Allow pop-ups for this page and try again."), "warn");
    const cards = nodes.map((n) => {
      const url = `${location.origin}${location.pathname}?node=${encodeURIComponent(n.id || "")}`;
      return `<div class="lbl">${qrSvg(url, 84)}<div><b>${esc(n.label || n.name || n.id)}</b><div>${esc(nodeIp(n))}</div><small>${esc(n.room || window.LanMapApp?.categoryLabel?.(n.category) || "")}</small></div></div>`;
    }).join("");
    w.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>Z9 Control Center — ${esc(t("v33QrTitle", "Guest Wi-Fi & Device Asset QR Codes"))}</title><style>body{font-family:system-ui,sans-serif;padding:16px;background:#fff;color:#0f172a}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.lbl{border:1px dashed #64748b;border-radius:8px;padding:8px;display:flex;gap:8px;align-items:center;font-size:11px;break-inside:avoid}@media print{.noprint{display:none}}</style></head><body><div class="noprint" style="margin-bottom:12px"><button onclick="window.print()">🖨 ${esc(t("v61BillPrint", "Print / PDF"))} (${nodes.length})</button></div><div class="grid">${cards}</div></body></html>`);
    w.document.close();
  }

  window.LanMapStickers = { print: printAllAssetStickers };
})();
