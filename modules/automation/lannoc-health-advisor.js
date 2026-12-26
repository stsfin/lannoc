/* Z9 Control Center — The card Smart Health Advisor & Attack Surface on Audit. */
(() => {
  "use strict";

  const { t, esc, fetchJson } = window.LanMapCore;

  let _advData = null;

  function trAdvCat(cat) {
    const map = {
      "Security": ["v40CatSec", "Security"],
      "Availability": ["v40CatAvail", "Availability"],
      "Attack Surface": ["v40CatAttack", "Attack Surface"],
      "Resilience (SPOF)": ["v40CatSpof", "Resilience (SPOF)"],
      "IPAM": ["v40CatIpam", "IPAM"],
    };
    const p = map[cat];
    return p ? t(p[0], p[1]) : cat;
  }

  function trAdvTitle(title) {
    let s = String(title || "");
    const rules = [
      [/^Duplicate IP conflict:\s*/i, `${t("v40FindDupIp", "Duplicate IP conflict")}: `],
      [/^Potential SPOF:\s*/i, `${t("v40FindSpof", "Potential SPOF")}: `],
      [/^Unapproved device:\s*/i, `${t("v40FindUnapp", "Unapproved device")}: `],
      [/^Critical device offline:\s*/i, `${t("v40FindCritOff", "Critical device offline")}: `],
      [/^Risky port\s+/i, `${t("v40FindRiskyPort", "Risky port")} `],
    ];
    for (const [rx, rep] of rules) {
      if (rx.test(s)) { s = s.replace(rx, rep); break; }
    }
    s = s.replace(/\((\d+)\s+links\)/i, `($1 ${t("v40FindLinks", "links")})`);
    return s;
  }

  function renderAdvisorCard(d, error) {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v40-advisor-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v40-advisor-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    if (!d) {  // no grade: nothing was checked
      card.innerHTML = `<h3>🧠 ${esc(t("v40AdvisorTitle", "Smart Health Advisor & Attack Surface"))}</h3><div class="hint">⚠ ${esc(error)}</div>`;
      return;
    }
    const score = d.score ?? 100;
    const grade = d?.grade || "A+";
    const gCol = score >= 85 ? "#22c55e" : score >= 65 ? "#f59e0b" : "#ef4444";
    const finds = (d?.findings || []).slice(0, 8).map((f) => {
      const sc = f.severity === "high" ? "#ef4444" : f.severity === "warn" ? "#f59e0b" : "#38bdf8";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
          <span class="badge" style="color:${sc};border-color:${sc};font-size:10px">${esc(trAdvCat(f.category))}</span>
          <b>${esc(trAdvTitle(f.title))}</b>
        </span>
        ${f.nodeId ? `<button type="button" class="btn xs v40-jump" data-nid="${esc(f.nodeId)}">🎯</button>` : ""}
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h3>🧠 ${esc(t("v40AdvisorTitle", "Smart Health Advisor & Attack Surface"))}</h3>
          <span class="badge" style="color:${gCol};border-color:${gCol};font-weight:700">${esc(grade)} (${score}/100)</span>
        </div>
        <div style="display:flex;gap:5px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v40-power-sim-btn">⚡ ${esc(t("v40PowerSimBtn", "Power Sim"))}</button>
          <a href="/api/v40/exec-report" target="_blank" rel="noopener" class="btn xs primary" style="text-decoration:none">📄 ${esc(t("v40ExecRepBtn", "Exec Report"))}</a>
          <button type="button" class="btn xs" id="v40-open-rep-center" title="${esc(t("v43RepCenterTitle", "Unified Report & Export Center"))}">⚙️</button>
        </div>
      </div>
      ${(d?.findingCount || 0) > 8 ? finds + `<div class="hint">+${d.findingCount - 8}</div>` : finds || `<div class="hint">✅ ${esc(t("v40AdvisorClean", "No critical security, SPOF, or availability findings!"))}</div>`}
    `;
    card.querySelector("#v40-power-sim-btn")?.addEventListener("click", () => window.LanMapPowerOutage.open());
    card.querySelector("#v40-open-rep-center")?.addEventListener("click", () => {
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        window._openSettingsCategory?.("backups");
        setTimeout(() => (document.getElementById("p17-reports-center") || document.getElementById("v43-report-center"))?.scrollIntoView({ behavior: "smooth", block: "center" }), 180);
      }, 80);
    });
    card.querySelectorAll(".v40-jump").forEach((b) => {
      b.addEventListener("click", () => {
        document.getElementById("tab-map")?.click();
        setTimeout(() => window.selectNodeById?.(b.dataset.nid), 80);
      });
    });
  }

  async function refreshAdvisor() {
    try {
      _advData = await fetchJson("/api/v40/advisor");
      renderAdvisorCard(_advData);
    } catch (e) { if (!_advData) renderAdvisorCard(null, e.message); }
  }

  window.LanMapHealthAdvisor = { refresh: refreshAdvisor };

  function boot() {
    refreshAdvisor();
    document.getElementById("tab-stats")?.addEventListener("click", refreshAdvisor);
    window.addEventListener("lanmap:signed-in", refreshAdvisor);
    window.addEventListener("lanmap:langchange", () => { if (_advData) renderAdvisorCard(_advData); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
