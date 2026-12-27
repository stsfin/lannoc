/* Z9 Control Center — The card on Audit that looks at how the backups follow the 3-2-1 rule. */
(() => {
  "use strict";

  const { t, esc, fetchJson, serverText } = window.LanMapCore;

  async function mountBackupAuditCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    try { renderBackupAuditCard(grid, await fetchJson("/api/v41/backup-audit")); } catch (_) {}
  }

  function renderBackupAuditCard(grid, d) {
    let card = document.getElementById("v41-backup-audit-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v41-backup-audit-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const gCol = d.score >= 80 ? "var(--green)" : d.score >= 60 ? "var(--amber)" : "var(--red)";
    const rows = (d.checks || []).map((c) => {
      const col = c.status === "ok" ? "var(--green)" : c.status === "warn" ? "var(--amber)" : "var(--red)";
      return `<div style="display:flex;justify-content:space-between;gap:8px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b style="color:${col}">●</b> ${esc(serverText(c.nameKey, c.name))} <span class="hint">(${esc(serverText(c.tierKey, c.tier))})</span></span>
        <span class="hint" style="text-align:right">${esc(serverText(c.detailKey, c.detail, c.detailParams))}</span>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px">
          <h3>📦 ${esc(t("v41BackupTitle", "3-2-1 Backup Health Auditor"))}</h3>
          <span class="badge" style="color:${gCol};border-color:${gCol};font-weight:700">${esc(d.grade)} (${d.score}%)</span>
        </div>
        <button type="button" class="btn xs" id="v41-ba-ref">↻</button>
      </div>
      ${rows}
    `;
    card.querySelector("#v41-ba-ref")?.addEventListener("click", mountBackupAuditCard);
  }

  function boot() {
    mountBackupAuditCard();
    document.getElementById("tab-audit")?.addEventListener("click", mountBackupAuditCard);
    window.addEventListener("lanmap:signed-in", mountBackupAuditCard);
    window.addEventListener("lanmap:langchange", mountBackupAuditCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
