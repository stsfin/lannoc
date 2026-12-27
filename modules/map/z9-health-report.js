/* Z9 Control Center — A printable summary of the network's state. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  byId("btn-health-report")?.addEventListener("click", () => {
    const bodyEl = byId("health-report-body");
    const d = window.LanMapApp?.getData?.() || { nodes: [], links: [] };
    const nodes = d.nodes || [];
    const online = nodes.filter(n => n.online === true).length;
    const offline = nodes.filter(n => n.online === false);
    const pools = nodes.flatMap(n => (n.metrics?.pools || []).map(p => ({ host: n.label, ...p })));
    if (bodyEl) {
      const devSummary = t("ui.healthReportSummary", "{on} online / {off} offline / {tot} total")
        .replace("{on}", String(online))
        .replace("{off}", String(offline.length))
        .replace("{tot}", String(nodes.length));
      bodyEl.innerHTML =
        `<div class="kv-row"><span>${esc(t("ui.generatedWord", "Generated"))}</span><span>${esc(window.LanMapI18n?.formatDateTime?.(new Date()) || new Date().toLocaleString())}</span></div>` +
        `<div class="kv-row"><span>${esc(t("ui.devicesWord", "Devices"))}</span><span>${esc(devSummary)}</span></div>` +
        (offline.length ? `<div style="margin-top:6px"><b style="color:var(--red)">${esc(t("ui.offlineDevicesWord", "Offline Devices"))}</b><div class="hint">${offline.map(n => esc(n.label)).join(", ")}</div></div>` : "") +
        (pools.length ? `<div style="margin-top:6px"><b>${esc(t("ui.storagePoolsWord", "Storage Pools"))}</b>${pools.map(p => `<div class="kv-row"><span>${esc(p.host)} · ${esc(p.name)}</span><span>${esc(p.status)}</span></div>`).join("")}</div>` : "");
    }
    byId("health-report-modal")?.classList.add("open");
  });
  byId("btn-close-health-report")?.addEventListener("click", () => byId("health-report-modal")?.classList.remove("open"));
  byId("btn-print-health-report")?.addEventListener("click", () => window.print());

  window.addEventListener("keydown", (e) => { if (e.key === "Escape") byId("health-report-modal")?.classList.remove("open"); });
})();
