/* Z9 Control Center — The card Network Health Score on Stats. */
(() => {
  "use strict";

  const { t, esc, fetchJson, redrawCard } = window.LanMapCore;

  function mountHealthScoreCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!grid || document.getElementById("v26-health-card")) return;
    const card = document.createElement("div");
    card.id = "v26-health-card";
    card.className = "stats-chart-card full-span";
    card.dataset.statsId = "v26-health-card";
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:8px">
        <h3>💚 ${esc(t("v26HealthTitle", "Network Health Score"))}</h3>
        <button type="button" class="btn xs" id="v26-refresh-health">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      <div id="v26-health-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    const headerCard = grid.querySelector('[data-stats-id="header"]');
    if (headerCard && headerCard.nextSibling) {
      grid.insertBefore(card, headerCard.nextSibling);
    } else {
      grid.prepend(card);
    }
    card.querySelector("#v26-refresh-health")?.addEventListener("click", loadHealthScore);
    loadHealthScore();
  }

  async function loadHealthScore() {
    const body = document.getElementById("v26-health-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v26/health-score");
      const sc = j.score == null ? null : Number(j.score);
      const color = sc === null ? "#94a3b8" : j.status === "ok" ? "#34d399" : (j.status === "warn" ? "#fbbf24" : "#f87171");
      const r = 30;
      const circ = 2 * Math.PI * r;
      const offset = circ * (1 - (sc || 0) / 100);
      const b = j.breakdown || {};
      const av = b.availability || {};
      const ws = b.wanSla || {};
      const se = b.security || {};
      const ex = b.expiries || {};
      body.innerHTML = `
        <div style="display:flex;align-items:center;gap:18px;flex-wrap:wrap">
          <div style="position:relative;width:76px;height:76px;flex-shrink:0">
            <svg width="76" height="76" viewBox="0 0 76 76">
              <circle cx="38" cy="38" r="${r}" fill="none" stroke="rgba(148,163,184,0.18)" stroke-width="7"/>
              <circle cx="38" cy="38" r="${r}" fill="none" stroke="${color}" stroke-width="7" stroke-linecap="round"
                stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}" transform="rotate(-90 38 38)"/>
              <text x="38" y="42" text-anchor="middle" fill="${color}" font-size="18" font-weight="900">${sc ?? "—"}</text>
            </svg>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;flex:1;min-width:240px">
            <button type="button" class="v24-pill ${av.criticalOffline ? "err" : av.score == null ? "" : "ok"}" data-health-cat="discovery"${av.unknown ? ` title="${esc(t("healthUnknown", "Devices left out because their state is not known: {n}").replace("{n}", av.unknown))}"` : ""} style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthAvail", "Availability"))} ↗</span>
              <b>${av.score == null ? esc(t("noDataShort", "no data")) : `${av.online}/${av.total} (${av.score}/${av.max})`}</b>
            </button>
            <button type="button" class="v24-pill ${ws.slaMet === false ? "warn" : ws.uptimePct == null ? "" : "ok"}" data-health-cat="network" style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthWan", "WAN SLA"))} ↗</span>
              <b>${ws.uptimePct == null ? esc(t("noDataShort", "no data")) : `${ws.uptimePct}% (${ws.score}/${ws.max})`}</b>
            </button>
            <button type="button" class="v24-pill ${se.highRisk ? "err" : (se.mediumRisk ? "warn" : "ok")}" data-health-cat="security" style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthSec", "Security Audit"))} ↗</span>
              <b>${se.score ?? 0}/${se.max ?? 20}</b>
            </button>
            <button type="button" class="v24-pill ${ex.expired ? "err" : (ex.critical ? "warn" : "ok")}" data-health-cat="backups" style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthExp", "Expiries"))} ↗</span>
              <b>${ex.score ?? 0}/${ex.max ?? 15}</b>
            </button>
          </div>
        </div>
      `;
      body.querySelectorAll("[data-health-cat]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const cat = btn.dataset.healthCat;
          window.LanMapApp?.switchTab?.("settings");
          window._openSettingsCategory?.(cat);
        });
      });
    } catch (err) {
      body.innerHTML = `<div class="v24-pill err">⚠ ${esc(err.message)}</div>`;
    }
  }

  function boot() {
    mountHealthScoreCard();
    window.addEventListener("lanmap:signed-in", loadHealthScore);
    window.addEventListener("lanmap:langchange", () => redrawCard("v26-health-card", mountHealthScoreCard));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 550));
  else setTimeout(boot, 550);
})();
