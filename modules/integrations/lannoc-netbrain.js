/* Z9 Control Center — The card NetBrain: Device Types & Anomalies on the Audit page. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, serverText, toast } = window.LanMapCore;

  async function renderNetBrainCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v54-netbrain-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v54-netbrain-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    let d = null;
    try {
      d = await fetchJson("/api/v52/netbrain/analyze");
    } catch (err) {
      card.innerHTML = `<div class="settings-card-head"><h3>🧠 ${esc(t("v54NbTitle", "NetBrain: Device Types & Anomalies"))}</h3><button type="button" class="btn xs" id="v54-nb-ref">↻</button></div><div class="hint">⚠ ${esc(err.message)}</div>`;
      card.querySelector("#v54-nb-ref")?.addEventListener("click", renderNetBrainCard);
      return;
    }
    if (d && d.disabled) { card.remove(); return; }
    const sugs = d.suggestions || [];
    const anoms = d.anomalies || [];
    const note = (n) => serverText(n?.key, n?.text || "", n?.params);
    const catName = (k) => {
      const label = window.LanMapApp?.categoryLabel?.(k) || k;
      return window.LanMapI18n?.t?.(`selectOptionMap.${label}`, label) || label;
    };

    const sugRows = sugs.length ? sugs.slice(0, 8).map((s) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:7px;margin-top:5px;font-size:11.5px;flex-wrap:wrap">
        <div>
          <strong>${esc(s.label)}</strong> ${s.ip ? `<span class="hint">(${esc(s.ip)})</span>` : ""}
          → <span class="badge ok">${esc(catName(s.suggestedCategory))}</span>
          <span class="badge">${s.confidence}%</span>
          <div class="hint" style="font-size:10.5px">${esc((s.reasons || []).map(note).join(" · "))}</div>
        </div>
        <button type="button" class="btn xs primary v54-nb-apply" data-nid="${esc(s.nodeId)}" data-cat="${esc(s.suggestedCategory)}">${esc(t("v54NbApply", "Apply"))}</button>
      </div>
    `).join("") : `<div class="hint" style="font-size:11.5px">${esc(t("v54NbNoSug", "All devices are already classified or below confidence threshold."))}</div>`;

    const anomRows = anoms.length ? anoms.slice(0, 8).map((a) => `
      <div style="display:flex;justify-content:space-between;gap:8px;padding:5px 8px;border-left:3px solid ${a.severity === "crit" ? "#ef4444" : "#f59e0b"};background:var(--surface,var(--panel-2));border-radius:6px;margin-top:5px;font-size:11.5px">
        <span><strong>${esc(a.label)}</strong> · ${esc(note(a.note))}</span>
        <span class="badge" style="color:${a.severity === "crit" ? "var(--red)" : "var(--amber)"}">${esc(a.metric || t("offlineWord", "Offline"))}</span>
      </div>
    `).join("") : `<div class="hint" style="font-size:11.5px;color:var(--green)">✓ ${esc(t("v54NbNoAnom", "No abnormal latency, CPU, thermal, or availability anomalies detected."))}</div>`;

    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div class="ln-head-left">
          <h3>🧠 ${esc(t("v54NbTitle", "NetBrain: Device Types & Anomalies"))}</h3>
          <span class="badge">${esc(note(d.engineNote))}</span>
          <span class="badge">${sugs.length} ${esc(t("v54NbSuggestions", "suggestions"))} · ${anoms.length} ${esc(t("v54NbAnomalies", "anomalies"))}</span>
        </div>
        <div class="ln-head-right">
          <button type="button" class="btn xs" id="v54-nb-cfg" title="${esc(t("v68NbSettingsTip", "Edge NPU and AI settings"))}">⚙ ${esc(t("v68NbSettingsBtn", "Settings"))}</button>
          <button type="button" class="btn xs" id="v54-nb-ref">↻</button>
        </div>
      </div>
      <div style="font-weight:700;font-size:11.5px;margin-top:6px">${esc(t("v54NbSugHead", "Unknown / Randomized-MAC Device Suggestions"))}</div>
      ${sugRows}
      <div style="font-weight:700;font-size:11.5px;margin-top:10px">${esc(t("v54NbAnomHead", "Cluster & Telemetry Anomaly Radar"))}</div>
      ${anomRows}
    `;
    card.querySelector("#v54-nb-ref")?.addEventListener("click", renderNetBrainCard);
    card.querySelector("#v54-nb-cfg")?.addEventListener("click", () => {
      window._openSettingsCategory?.("ai");
      setTimeout(() => document.getElementById("v68-nb-settings")?.scrollIntoView({ behavior: "smooth", block: "center" }), 150);
    });
    card.querySelectorAll(".v54-nb-apply").forEach((b) => b.addEventListener("click", async () => {
      const res = await fetchJson("/api/v52/netbrain/apply", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ nodeId: b.dataset.nid, category: b.dataset.cat }),
      }).catch((e) => { toast(e.message, "err"); return null; });
      if (res?.topology && window.LanMapApp?.applyLiveTopology) window.LanMapApp.applyLiveTopology(res.topology);
      renderNetBrainCard();
    }));
  }

  function boot() {
    renderNetBrainCard();
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(renderNetBrainCard, 150));
    window.addEventListener("lanmap:signed-in", renderNetBrainCard);
    window.addEventListener("lanmap:langchange", renderNetBrainCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 600));
  else setTimeout(boot, 600);
})();
