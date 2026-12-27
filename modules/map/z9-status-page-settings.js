/* Z9 Control Center — The public status page and Uptime Kuma: the settings card and the card on the Stats page. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, errorText, ensureCardVisibility } = window.LanMapCore;

  let _spCfg = null;
  let _spErr = "";
  let _kumaData = null;

  function mountStatusPageCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v39-status-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v39-status-card";
      card.dataset.v26Cat = "telemetry";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const c = _spCfg || {};
    const active = Boolean(_spCfg && c.enabled !== false);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🟢 ${esc(t("v39StatusTitle", "Built-in Status Page (/status) & Uptime Kuma"))}</h2>
          <span class="badge ${active ? "ok" : ""}">${esc(active ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <a href="/status" target="_blank" rel="noopener" class="btn xs" style="text-decoration:none">↗ ${esc(t("v39StatusOpenBtn", "Open /status"))}</a>
          <button type="button" class="btn xs primary" id="v39-sp-save" ${_spCfg ? "" : "disabled"}>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v39StatusHint", "Serve a clean standalone /status page for family, teammates, or clients showing critical services and incidents — plus optional Uptime Kuma status-page sync."))}</p>
      <div class="v24-row" style="gap:14px;margin:4px 0 8px">
        <label class="chk"><input type="checkbox" id="v39-sp-en" ${active ? "checked" : ""} /><span>${esc(t("v39StatusEnable", "Enable /status Page"))}</span></label>
        <label class="chk"><input type="checkbox" id="v39-sp-pub" ${c.publicAccess !== false ? "checked" : ""} /><span>${esc(t("v39StatusPublic", "Allow Public Access (even in Private Mode)"))}</span></label>
        <label class="chk"><input type="checkbox" id="v39-sp-kuma" ${c.kumaEnabled ? "checked" : ""} /><span>${esc(t("v39KumaEnable", "Sync Uptime Kuma"))}</span></label>
      </div>
      <div class="v24-row">
        <input id="v39-sp-title" type="text" placeholder="Z9 Control Center System Status" value="${esc(c.title || "")}" style="flex:1;min-width:170px" />
        <input id="v39-sp-kurl" type="text" placeholder="https://kuma.example.com" value="${esc(c.kumaUrl || "")}" style="flex:1;min-width:170px" />
        <input id="v39-sp-kslug" type="text" placeholder="default" value="${esc(c.kumaSlug || "")}" style="width:110px" />
      </div>
      <div class="hint" id="v39-sp-msg" style="margin-top:6px">${esc(_spErr)}</div>
    `;
    card.querySelector("#v39-sp-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-sp-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v39/status-page/config", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v39-sp-en")?.checked),
            publicAccess: Boolean(card.querySelector("#v39-sp-pub")?.checked),
            kumaEnabled: Boolean(card.querySelector("#v39-sp-kuma")?.checked),
            title: card.querySelector("#v39-sp-title")?.value?.trim() || "Z9 Control Center System Status",
            kumaUrl: card.querySelector("#v39-sp-kurl")?.value?.trim() || "",
            kumaSlug: card.querySelector("#v39-sp-kslug")?.value?.trim() || "",
          }),
        });
        _spCfg = res.config || _spCfg;
        mountStatusPageCard();
        const m2 = document.querySelector("#settings-v39-status-card #v39-sp-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
        refreshKumaStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
  }

  function renderKumaStatsCard(d) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v39-kuma-stats-card");
    if (!d || !d.enabled) {
      if (card) card.remove();
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.id = "v39-kuma-stats-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const mons = d.monitors || [];
    const rows = mons.map((m) => `
      <div style="display:flex;justify-content:space-between;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
        <span title="${esc({ maintenance: t("v74UpcMaint", "Maintenance window"), pending: t("v44DriftPending", "Pending"), unknown: t("v69StUnknown", "Unknown") }[m.state] || "")}">${{ up: "🟢", down: "🔴", maintenance: "🔧" }[m.state] || "⚪"} <b>${esc(m.name)}</b> <span class="hint">${esc(m.group || "")}</span></span>
        <span class="hint">${m.uptime24Pct != null ? `${m.uptime24Pct}%` : ""}${m.pingMs != null ? ` · ${m.pingMs}ms` : ""}</span>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🟢 Uptime Kuma</h3>
        <a href="/status" target="_blank" rel="noopener" class="btn xs" style="text-decoration:none">↗ /status</a>
      </div>
      ${d.error ? `<p class="hint">❌ ${esc(errorText(d))}</p>` : (rows ? `<div style="max-height:320px;overflow:auto">${rows}</div>` : `<p class="hint">—</p>`)}
    `;
  }

  async function loadStatusPageConfig() {
    _spCfg = null;
    try {
      _spCfg = (await fetchJson("/api/v39/status-page/config")).config || {};
      _spErr = "";
    } catch (e) { _spErr = "❌ " + e.message; }
    mountStatusPageCard();
  }

  async function refreshKumaStats() {
    try {
      _kumaData = await fetchJson("/api/v39/uptime-kuma");
      renderKumaStatsCard(_kumaData);
    } catch (_) {}
  }

  function boot() {
    loadStatusPageConfig();
    refreshKumaStats();
    document.getElementById("tab-settings")?.addEventListener("click", loadStatusPageConfig);
    document.getElementById("tab-stats")?.addEventListener("click", refreshKumaStats);
    window.addEventListener("lanmap:signed-in", () => {
      loadStatusPageConfig();
      refreshKumaStats();
    });
    window.addEventListener("lanmap:langchange", () => {
      mountStatusPageCard();
      if (_kumaData) renderKumaStatsCard(_kumaData);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
