/* Z9 Control Center — The card on Audit that shows which devices changed since their state was approved. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchOk, drawCard } = window.LanMapCore;

  async function renderConfigDriftCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v44-config-drift-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v44-config-drift-card";
      card.className = "stats-chart-card";
      card.style.cssText = "min-width:0;max-width:100%;overflow:hidden;box-sizing:border-box";
      grid.appendChild(card);
    }
    try {
      const d = await fetchOk("/api/v44/config-drift");
      const badgeCol = d.driftedCount > 0 ? "var(--red)" : "var(--green)";
      const parts = { config: t("driftPartConfig", "configuration"), firmware: t("v26FieldFirmware", "Firmware"), address: t("v75Ip", "IP address"), vlan: "VLAN", forwards: t("driftPartForwards", "port forwards") };
      const items = d.items || [];
      const rows = items.slice(0, 8).map((it) => {
        const stCol = it.status === "drifted" ? (it.suppressed ? "var(--amber)" : "var(--red)") : "var(--green)";
        const stTxt = it.status === "drifted"
          ? (it.suppressed ? t("v44DriftMuted", "Muted (Maint)") : t("v44DriftAlert", "Drifted"))
          : (it.status === "clean" ? t("v44DriftClean", "Clean") : t("v44DriftPending", "Pending"));
        const what = it.changed.map((k) => parts[k] || k).join(", ") || (it.hasConfig ? "" : t("driftNoConfig", "no saved configuration"));
        return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px;min-width:0">
          <span style="min-width:0;word-break:break-word"><b>${esc(it.label)}</b> <span class="hint">${esc(what)}</span></span>
          <span style="color:${stCol};font-weight:700;white-space:nowrap;flex-shrink:0">${esc(stTxt)}</span>
        </div>`;
      }).join("") || `<div class="hint">${esc(t("v44DriftEmpty", "No router, switch, or firewall nodes tracked yet."))}</div>`;
      const more = items.length > 8 ? `<div class="hint">${esc(t("listMore", "+{n} more", { n: items.length - 8 }))}</div>` : "";
      const about = d.initialized
        ? t("driftHint", "Every 15 minutes Z9 compares the newest saved configuration, the firmware, the addresses, the VLAN and the port forwards with the state you approved. Configurations are saved with Config backup.")
        : t("driftNoBase", "Nothing is approved yet, so nothing is compared. Approve today's state to begin.");

      drawCard(card, `
        <div class="settings-card-head" style="margin-bottom:6px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;max-width:100%">
          <div style="display:flex;align-items:center;gap:8px;min-width:0;flex:1 1 180px">
            <h3 style="margin:0;white-space:normal;word-break:break-word;line-height:1.25">🧬 ${esc(t("v44DriftTitle", "Config drift alerts"))}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol};white-space:nowrap;flex-shrink:0">${d.driftedCount || 0} / ${d.trackedCount || 0}</span>
          </div>
          <div style="display:flex;gap:5px;flex-wrap:wrap;max-width:100%">
            <button type="button" class="btn xs" id="v44-drift-check">🔍 ${esc(t("v44DriftCheckBtn", "Check"))}</button>
            <button type="button" class="btn xs" id="v44-drift-approve">✓ ${esc(t("v44DriftApproveBtn", "Approve Baseline"))}</button>
          </div>
        </div>
        <p class="hint" style="margin:0 0 6px">${esc(about)}</p>
        ${rows}${more}
      `);
      card.querySelector("#v44-drift-check")?.addEventListener("click", async () => {
        try {
          await fetchOk("/api/v44/config-drift/check", { method: "POST", headers: authHeaders() });
          window.LanMapUI?.toast?.(t("v44DriftCheckedMsg", "Config drift check complete"), "ok");
          renderConfigDriftCard();
        } catch (err) {
          window.LanMapUI?.toast?.(trMsg(err.message || "Drift check failed"), "err");
        }
      });
      card.querySelector("#v44-drift-approve")?.addEventListener("click", async () => {
        try {
          await fetchOk("/api/v44/config-drift/approve", { method: "POST", headers: authHeaders() });
          window.LanMapUI?.toast?.(t("v44DriftApprovedMsg", "Baseline approved — all tracked devices marked Clean"), "ok");
          renderConfigDriftCard();
        } catch (err) {
          window.LanMapUI?.toast?.(trMsg(err.message || "Approve baseline failed"), "err");
        }
      });
    } catch (err) {
      if (err.key === "moduleDisabled") { card.remove(); return; }
      card.innerHTML = `<h3>🧬 ${esc(t("v44DriftTitle", "Config drift alerts"))}</h3><div class="hint">⚠ ${esc(trMsg(err.message))}</div>`;
    }
  }

  function boot() {
    renderConfigDriftCard();
    document.getElementById("tab-audit")?.addEventListener("click", renderConfigDriftCard);
    window.addEventListener("lanmap:signed-in", renderConfigDriftCard);
    window.addEventListener("lanmap:langchange", renderConfigDriftCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 700));
  else setTimeout(boot, 700);
})();
