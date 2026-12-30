/* Z9 Control Center — The printable homelab binder. */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders, fetchJson, errorFrom, nodeIp, saveFile, toast } = window.Z9Core;

  async function openPrintableBinder() {
    const w = window.open("", "_blank");  // before anything is loaded: later the browser would block it
    if (!w) return toast(t("popupBlocked", "The browser blocked the new window. Allow pop-ups for this page and try again."), "warn");
    const { nodes = [], links = [] } = window.Z9App?.getData?.() || {};
    const title = `Z9 Control Center — ${t("binderBtn", "Printable Homelab Binder (PDF)")}`;
    const table = (cols, rows) => `<table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows.map((x) => `<tr>${x.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("") || `<tr><td colspan="${cols.length}">—</td></tr>`}</tbody></table>`;
    const device = t("devTableColDevice", "Device");
    const watts = t("rackDesPowerLbl", "Power");
    const state = (n) => (n.online === true ? t("onlineStatus", "Online") : n.online === false ? t("offlineStatus", "Offline") : t("unknown", "Unknown"));
    const sides = { front: t("rackDesFrontOpt", "Front"), rear: t("rackDesRearOpt", "Rear") };
    let racks = "";
    try {
      const { cabinets = [] } = await fetchJson("/api/v24/racks", { headers: authHeaders() });
      racks = cabinets.map((c) => {
        const slots = (c.slots || []).slice().sort((a, b) => b.startU - a.startU);
        const sum = slots.reduce((a, s) => a + (Number(s.watts) || 0), 0);
        return `<h3>${esc(`${c.name} (${c.width}, ${c.totalU}U · ${sum.toFixed(1)} W)`)}</h3>${table(["U", device, "", watts], slots.map((s) => [`U${s.startU} (${s.heightU}U)`, s.label, sides[s.side] || s.side, `${s.watts} W`]))}`;
      }).join("") || "<p>—</p>";
    } catch (e) { racks = `<p>⚠ ${esc(e.message)}</p>`; }
    const books = nodes.filter((n) => n.runbook || n.notes).map((n) => `<div><b>${esc(n.label || n.id)}</b> ${esc(nodeIp(n))}<pre>${esc([n.runbook, n.notes].filter(Boolean).join("\n\n"))}</pre></div>`).join("") || "<p>—</p>";
    const devices = table([device, t("commonIp", "IP address"), "MAC", t("cableRoomLbl", "Room"), t("colType", "Type"), t("commonStatus", "Status")],
      nodes.map((n) => [n.label || n.id, (n.ips || [n.ip]).filter(Boolean).join(", "), n.mac || "—", n.room || "—", window.Z9App?.categoryLabel?.(n.category) || n.category || "—", state(n)]));
    const made = `${t("generatedWord", "Generated")} ${window.Z9I18n?.formatDateTime?.(new Date()) || new Date().toLocaleString()}`;
    w.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>${esc(title)}</title><style>body{font-family:system-ui,sans-serif;color:#111;margin:24px;line-height:1.45}h1,h2,h3{margin-top:20px}table{width:100%;border-collapse:collapse;font-size:12px;margin:8px 0}th,td{border:1px solid #cbd5e1;padding:5px 8px;text-align:start}th{background:#f1f5f9}pre{background:#f8fafc;border:1px solid #e2e8f0;padding:8px;white-space:pre-wrap;font-size:11.5px}.noprint{margin-bottom:14px}@media print{.noprint{display:none}}</style></head><body><div class="noprint"><button onclick="window.print()" style="padding:8px 16px;font-size:14px;cursor:pointer">🖨 ${esc(t("commonBillPrint", "Print / PDF"))}</button></div><h1>${esc(title)}</h1><p>${esc(made)} · ${esc(t("devicesWord", "Devices"))}: ${nodes.length} · ${esc(t("timeTravelLinks", "Links"))}: ${links.length}</p><h2>1. ${esc(t("devicesWord", "Devices"))}</h2>${devices}<h2>2. ${esc(t("wallboardRack", "Rack"))}</h2>${racks}<h2>3. ${esc(t("incRunbookEdit", "Runbooks"))} · ${esc(t("commonProbeNotes", "Notes"))}</h2>${books}</body></html>`);
    w.document.close();
  }

  window.Z9Binder = { open: openPrintableBinder };
})();
