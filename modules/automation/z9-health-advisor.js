/* Z9 Control Center — The card Smart Health Advisor & Attack Surface on Audit. */
(() => {
  "use strict";

  const { t, esc, fetchJson } = window.Z9Core;

  let _advData = null;

  function trAdvCat(cat) {
    const map = {
      "Security": ["advisorCatSec", "Security"],
      "Availability": ["advisorCatAvail", "Availability"],
      "Attack Surface": ["advisorCatAttack", "Attack Surface"],
      "Resilience (SPOF)": ["advisorCatSpof", "Resilience (SPOF)"],
      "IPAM": ["advisorCatIpam", "IPAM"],
    };
    const p = map[cat];
    return p ? t(p[0], p[1]) : cat;
  }

  function trAdvTitle(title) {
    let s = String(title || "");
    const rules = [
      [/^Duplicate IP conflict:\s*/i, `${t("advisorFindDupIp", "Duplicate IP conflict")}: `],
      [/^Potential SPOF:\s*/i, `${t("advisorFindSpof", "Potential SPOF")}: `],
      [/^Unapproved device:\s*/i, `${t("advisorFindUnapp", "Unapproved device")}: `],
      [/^Critical device offline:\s*/i, `${t("advisorFindCritOff", "Critical device offline")}: `],
      [/^Risky port\s+/i, `${t("advisorFindRiskyPort", "Risky port")} `],
    ];
    for (const [rx, rep] of rules) {
      if (rx.test(s)) { s = s.replace(rx, rep); break; }
    }
    s = s.replace(/\((\d+)\s+links\)/i, `($1 ${t("advisorFindLinks", "links")})`);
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
      card.innerHTML = `<h3>🧠 ${esc(t("advisorTitle", "Smart Health Advisor & Attack Surface"))}</h3><div class="hint">⚠ ${esc(error)}</div>`;
      return;
    }
    const score = d.score ?? 100;
    const grade = d?.grade || "A+";
    const gCol = score >= 85 ? "var(--green)" : score >= 65 ? "var(--amber)" : "var(--red)";
    const finds = (d?.findings || []).slice(0, 8).map((f) => {
      const sc = f.severity === "high" ? "var(--red)" : f.severity === "warn" ? "var(--amber)" : "var(--accent)";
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
          <h3>🧠 ${esc(t("advisorTitle", "Smart Health Advisor & Attack Surface"))}</h3>
          <span class="badge" style="color:${gCol};border-color:${gCol};font-weight:700">${esc(grade)} (${score}/100)</span>
        </div>
        <div style="display:flex;gap:5px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v40-power-sim-btn">⚡ ${esc(t("advisorPowerSimBtn", "Power Sim"))}</button>
          <a href="/api/v40/exec-report" target="_blank" rel="noopener" class="btn xs primary" style="text-decoration:none">📄 ${esc(t("advisorExecRepBtn", "Exec Report"))}</a>
          <button type="button" class="btn xs" id="v40-open-rep-center" title="${esc(t("advisorRepCenterTitle", "Unified Report & Export Center"))}">⚙️</button>
        </div>
      </div>
      ${(d?.findingCount || 0) > 8 ? finds + `<div class="hint">+${d.findingCount - 8}</div>` : finds || `<div class="hint">✅ ${esc(t("advisorClean", "No critical security, SPOF, or availability findings!"))}</div>`}
    `;
    card.querySelector("#v40-power-sim-btn")?.addEventListener("click", () => window.Z9PowerOutage.open());
    card.querySelector("#v40-open-rep-center")?.addEventListener("click", () => {
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        window._openSettingsCategory?.("backups");
        setTimeout(() => document.getElementById("p17-reports-center")?.scrollIntoView({ behavior: "smooth", block: "center" }), 180);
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

  window.Z9HealthAdvisor = { refresh: refreshAdvisor };

  function boot() {
    refreshAdvisor();
    document.getElementById("tab-stats")?.addEventListener("click", refreshAdvisor);
    window.addEventListener("z9:signed-in", refreshAdvisor);
    window.addEventListener("z9:langchange", () => { if (_advData) renderAdvisorCard(_advData); });
  }

  boot();
})();
