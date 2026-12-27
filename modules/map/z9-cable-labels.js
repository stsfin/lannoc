/* Z9 Control Center — Printable labels for the confirmed cables. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  byId("btn-print-labels")?.addEventListener("click", () => {
    const grid = byId("labels-grid");
    const d = window.LanMapApp?.getData?.() || { nodes: [], links: [] };
    const byIdMap = new Map((d.nodes || []).map(n => [n.id, n]));
    const confirmedLinks = (d.links || []).filter(l => l.confirmed);
    if (grid) {
      grid.innerHTML = confirmedLinks.length ? confirmedLinks.map(l => {
        const a = byIdMap.get(l.from);
        const b = byIdMap.get(l.to);
        const aP = l.srcPort ? ` [P${l.srcPort}]` : "";
        const bP = l.dstPort ? ` [P${l.dstPort}]` : "";
        return `<div style="border:1px dashed var(--border);border-radius:6px;padding:8px 10px;background:var(--surface);font-family:ui-monospace,Consolas,monospace;font-size:11px">
          <div style="font-weight:700;color:var(--text)">${esc(a?.label || l.from)}${esc(aP)}</div>
          <div style="color:var(--accent);font-size:10px;margin:2px 0">↕ ${esc(l.label || l.type || t("ui.linkWord", "Link"))}</div>
          <div style="font-weight:700;color:var(--text)">${esc(b?.label || l.to)}${esc(bP)}</div>
        </div>`;
      }).join("") : `<div class="hint">${esc(t("ui.noConfirmedLinksPrint", "No confirmed links to print."))}</div>`;
    }
    byId("labels-modal")?.classList.add("open");
  });
  byId("btn-close-labels")?.addEventListener("click", () => byId("labels-modal")?.classList.remove("open"));
  byId("btn-do-print-labels")?.addEventListener("click", () => window.print());

  window.addEventListener("keydown", (e) => { if (e.key === "Escape") byId("labels-modal")?.classList.remove("open"); });
})();
