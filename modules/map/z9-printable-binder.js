/* Z9 Control Center — The printable homelab binder and the Ansible inventory in the Export menu. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, errorFrom, nodeIp, saveFile, toast } = window.LanMapCore;

  function mountExportButtons() {
    const expBtn = document.getElementById("btn-export-md") || document.getElementById("btn-export-csv") || document.getElementById("btn-export-json");
    if (expBtn) {
      let binder = document.getElementById("btn-v29-binder");
      if (!binder) {
        binder = document.createElement("button");
        binder.type = "button";
        binder.id = "btn-v29-binder";
        binder.className = "btn";
        binder.addEventListener("click", openPrintableBinder);
        expBtn.parentElement?.appendChild(binder);
      }
      binder.innerHTML = `${window.LanMapIcons?.svg?.("fileText", 13) || ""} ${esc(t("v29BinderBtn", "Printable Homelab Binder (PDF)"))}`;

      let ans = document.getElementById("btn-v29-ansible");
      if (!ans) {
        ans = document.createElement("button");
        ans.type = "button";
        ans.id = "btn-v29-ansible";
        ans.className = "btn";
        ans.addEventListener("click", async () => {
          try {  // a new tab would send no sign-in along
            const res = await fetch("/api/v29/ansible/inventory?format=ini", { headers: authHeaders() });
            if (!res.ok) throw errorFrom(await res.json().catch(() => ({})), res.status);
            saveFile("lannoc-inventory.ini", await res.blob());
          } catch (e) { toast(e.message, "err"); }
        });
        expBtn.parentElement?.appendChild(ans);
      }
      ans.innerHTML = `${window.LanMapIcons?.svg?.("cpu", 13) || ""} ${esc(t("v29AnsibleExportBtn", "Ansible Inventory (.ini)"))}`;
    }
  }

  async function openPrintableBinder() {
    const w = window.open("", "_blank");  // before anything is loaded: later the browser would block it
    if (!w) return toast(t("popupBlocked", "The browser blocked the new window. Allow pop-ups for this page and try again."), "warn");
    const { nodes = [], links = [] } = window.LanMapApp?.getData?.() || {};
    const title = `Z9 Control Center — ${t("v29BinderBtn", "Printable Homelab Binder (PDF)")}`;
    const table = (cols, rows) => `<table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows.map((x) => `<tr>${x.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("") || `<tr><td colspan="${cols.length}">—</td></tr>`}</tbody></table>`;
    const device = t("v76DevColDevice", "Device");
    const watts = t("v53PowerLbl", "Power");
    const state = (n) => (n.online === true ? t("onlineStatus", "Online") : n.online === false ? t("offlineStatus", "Offline") : t("unknown", "Unknown"));
    const sides = { front: t("v24FrontOpt", "Front"), rear: t("v24RearOpt", "Rear") };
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
    const devices = table([device, t("v75Ip", "IP address"), "MAC", t("v47RoomLbl", "Room"), t("colType", "Type"), t("v24ColStatus", "Status")],
      nodes.map((n) => [n.label || n.id, (n.ips || [n.ip]).filter(Boolean).join(", "), n.mac || "—", n.room || "—", window.LanMapApp?.categoryLabel?.(n.category) || n.category || "—", state(n)]));
    const made = `${t("generatedWord", "Generated")} ${window.LanMapI18n?.formatDateTime?.(new Date()) || new Date().toLocaleString()}`;
    w.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>${esc(title)}</title><style>body{font-family:system-ui,sans-serif;color:#111;margin:24px;line-height:1.45}h1,h2,h3{margin-top:20px}table{width:100%;border-collapse:collapse;font-size:12px;margin:8px 0}th,td{border:1px solid #cbd5e1;padding:5px 8px;text-align:left}th{background:#f1f5f9}pre{background:#f8fafc;border:1px solid #e2e8f0;padding:8px;white-space:pre-wrap;font-size:11.5px}.noprint{margin-bottom:14px}@media print{.noprint{display:none}}</style></head><body><div class="noprint"><button onclick="window.print()" style="padding:8px 16px;font-size:14px;cursor:pointer">🖨 ${esc(t("v61BillPrint", "Print / PDF"))}</button></div><h1>${esc(title)}</h1><p>${esc(made)} · ${esc(t("devicesWord", "Devices"))}: ${nodes.length} · ${esc(t("timeTravelLinks", "Links"))}: ${links.length}</p><h2>1. ${esc(t("devicesWord", "Devices"))}</h2>${devices}<h2>2. ${esc(t("v54WbRack", "Rack"))}</h2>${racks}<h2>3. ${esc(t("v42RunbooksEdit", "Runbooks"))} · ${esc(t("v76ProbeNotes", "Notes"))}</h2>${books}</body></html>`);
    w.document.close();
  }


  window.LanMapBinder = { open: openPrintableBinder };

  function boot() {
    mountExportButtons();
    window.addEventListener("lanmap:langchange", mountExportButtons);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
