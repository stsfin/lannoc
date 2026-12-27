/* Z9 Control Center v3.0.0 RMM / MSP Integrations (Syncro MSP + Datto RMM API v2) */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const core = () => window.LanMapCore;
  const adminHeaders = () => core().authHeaders();
  const fetchJson = (url, opts) => core().fetchJson(url, { headers: adminHeaders(), ...(opts || {}) });
  const says = (r) => core().serverText(r?.error_key, r?.error || "", r?.error_params);

  const MSP_SVG = `<svg class="ln-svg-ico" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="3"/><path d="M7.5 16V8l4.5 5 4.5-5v8"/></svg>`;
  const SYNCRO_SVG = `<svg class="ln-svg-ico" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" style="color:var(--accent,#38bdf8);margin-right:0" aria-hidden="true"><path d="M3 12a9 9 0 0 1 15.5-6.3L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-15.5 6.3L3 16"/><path d="M3 21v-5h5"/></svg>`;
  const DATTO_SVG = `<svg class="ln-svg-ico" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" style="color:var(--accent,#38bdf8);margin-right:0" aria-hidden="true"><rect x="2" y="3" width="20" height="7" rx="2"/><rect x="2" y="14" width="20" height="7" rx="2"/><line x1="6" y1="6.5" x2="6.01" y2="6.5"/><line x1="6" y1="17.5" x2="6.01" y2="17.5"/></svg>`;

  // The card used to open empty, and saving one service then forgot the other one's keys.
  let _cfg = null;
  function fillSettingsCard(cfg) {
    if (cfg) _cfg = cfg;
    const card = document.getElementById("settings-v30-rmm-card");
    if (!card || !_cfg) return;
    const kept = t("savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)");
    const key = (id, has, ph) => { const el = card.querySelector(id); el.value = ""; core().setPlaceholder(el, has ? kept : ph); };
    card.querySelector("#v30-syncro-url").value = _cfg.syncro.url;
    card.querySelector("#v30-datto-url").value = _cfg.datto.url;
    key("#v30-syncro-key", _cfg.syncro.hasKey, t("v30SyncroKeyPh", "Syncro API Key"));
    key("#v30-datto-key", _cfg.datto.hasKey, t("v30DattoKeyPh", "API Key"));
    key("#v30-datto-sec", _cfg.datto.hasSecret, t("v30DattoSecPh", "API Secret Key"));
    const on = _cfg.syncro.hasKey || _cfg.datto.hasKey;
    const b = card.querySelector("#v30-rmm-badge");
    b.className = on ? "badge ok" : "badge";
    b.textContent = on ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured");
  }

  async function loadSettingsCard() {
    try { fillSettingsCard((await fetchJson("/api/v30/rmm/config")).config); } catch (_) {}
  }

  function mountRmmSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v30-rmm-card")) return;
    const card = document.createElement("div");
    card.className = "settings-card";
    card.id = "settings-v30-rmm-card";
    card.dataset.v26Cat = "rmm";
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${MSP_SVG} Syncro MSP &amp; Datto RMM (API v2)</h2>
          <span class="badge" id="v30-rmm-badge">${esc(t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v30-rmm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v30RmmHint", "Connect Syncro MSP (REST API v1) and/or Datto RMM (API v2 OAuth2) to monitor managed endpoints, patch/reboot flags, and active RMM alerts on the Stats dashboard."))}</p>
      <div style="font-size:14px;font-weight:700;color:var(--text);margin:10px 0 6px;display:flex;align-items:center;gap:7px">${SYNCRO_SVG} Syncro MSP</div>
      <div class="v24-row">
        <input id="v30-syncro-url" type="text" placeholder="https://yourcompany.syncromsp.com" style="flex:1;min-width:190px" />
        <input id="v30-syncro-key" type="password" placeholder="${esc(t("v30SyncroKeyPh", "Syncro API Key"))}" style="flex:1;min-width:160px" />
      </div>
      <div style="font-size:14px;font-weight:700;color:var(--text);margin:14px 0 6px;padding-top:12px;border-top:1px solid var(--border);display:flex;align-items:center;gap:7px">${DATTO_SVG} Datto RMM (API v2)</div>
      <div class="v24-row">
        <input id="v30-datto-url" type="text" placeholder="https://pinotage-api.centrastage.net" style="flex:1;min-width:190px" />
        <input id="v30-datto-key" type="text" placeholder="${esc(t("v30DattoKeyPh", "API Key"))}" style="flex:1;min-width:130px" />
        <input id="v30-datto-sec" type="password" placeholder="${esc(t("v30DattoSecPh", "API Secret Key"))}" style="flex:1;min-width:130px" />
      </div>
      <div class="hint" id="v30-rmm-msg"></div>
    `;
    grid.appendChild(card);
    fillSettingsCard();

    card.querySelector("#v30-rmm-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v30-rmm-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v30/rmm/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            syncro: {
              url: card.querySelector("#v30-syncro-url")?.value || "",
              apiKey: card.querySelector("#v30-syncro-key")?.value || "",
            },
            datto: {
              url: card.querySelector("#v30-datto-url")?.value || "",
              apiKey: card.querySelector("#v30-datto-key")?.value || "",
              apiSecret: card.querySelector("#v30-datto-sec")?.value || "",
            },
          }),
        });
        fillSettingsCard(res.config);
        const parts = [["Syncro", res.syncro], ["Datto", res.datto]].filter(([, d]) => d?.configured)
          .map(([name, d]) => (d.ok ? `${name} ✓ (${d.total})` : `${name} ⚠ ${trMsg(d.error)}`));
        if (msg) msg.textContent = parts.length ? parts.join(" · ") : t("v24SavedOk", "✓ Saved.");
        renderRmmStatsCard(res);
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
  }

  function mountRmmStatsCard() {
    const statsGrid = document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v30-rmm-card")) return;
    const card = document.createElement("div");
    card.id = "v30-rmm-card";
    card.className = "v24-card hidden";
    card.innerHTML = `
      <div class="v24-head">
        <h3>${MSP_SVG} Syncro MSP &amp; Datto RMM</h3>
        <div class="v24-row" style="margin:0">
          <button type="button" class="btn xs" id="v30-rmm-cfg">⚙ ${esc(t("v27CmdSettings", "Settings"))}</button>
          <button type="button" class="btn xs" id="v30-rmm-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
        </div>
      </div>
      <div id="v30-rmm-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);
    card.querySelector("#v30-rmm-cfg")?.addEventListener("click", () => window._openSettingsCategory?.("rmm"));
    card.querySelector("#v30-rmm-refresh")?.addEventListener("click", () => loadRmmStats(true));
  }

  function renderRmmBlock(title, data) {
    if (!data || !data.configured) return "";
    if (!data.ok) return `<div class="v24-pill warn" style="margin-bottom:6px">⚠ ${esc(title)}: ${esc(trMsg(data.error || ""))}</div>`;
    const devs = data.devices || [];
    const state = (d) => (d.online === true ? ["ok", t("v56OnlineLbl", "Online")] : d.online === false ? ["err", t("v56OfflineLbl", "Offline")] : ["", t("v69StUnknown", "Unknown")]);
    const rows = devs.map((d) => `
      <tr>
        <td><b>${esc(d.name)}</b>${d.site ? ` <small class="hint">(${esc(d.site)})</small>` : ""}</td>
        <td style="font-family:ui-monospace,monospace">${esc(d.ip || "—")}</td>
        <td><span class="v24-pill ${state(d)[0]}">${esc(state(d)[1])}</span>${d.rebootRequired ? ` <span class="v24-pill warn">${esc(t("v69RebootPending", "Reboot pending"))}</span>` : ""}</td>
        <td style="text-align:right">${core().safeHttpUrl(d.portalUrl) ? `<a class="btn xs" href="${esc(core().safeHttpUrl(d.portalUrl))}" target="_blank" rel="noopener noreferrer">↗</a>` : ""}</td>
      </tr>
    `).join("");
    const alerts = data.alerts || [];
    const alHtml = data.alertsError
      ? `<div style="margin-top:6px"><span class="v24-pill warn">⚠ ${esc(core().serverText("rmmAlertsErr", "The alerts could not be read: {error}", { error: trMsg(data.alertsError) }))}</span></div>`
      : alerts.length
        ? `<details style="margin-top:6px"><summary style="cursor:pointer"><span class="v24-pill err">🚨 ${esc(core().serverText("rmmAlertsN", "Active alerts: {n}", { n: alerts.length }))}</span></summary>${alerts.map((a) => `<div style="font-size:11.5px;padding:3px 0"><b>${esc(a.device)}</b> ${esc(a.message)}</div>`).join("")}</details>`
        : "";
    const iconSvg = title.includes("Syncro") ? SYNCRO_SVG : DATTO_SVG;
    return `
      <div style="margin-bottom:10px">
        <div style="font-weight:700;margin-bottom:4px;display:flex;align-items:center;gap:6px">${iconSvg} ${esc(title)} (${data.online}/${data.total})</div>
        <div style="max-height:320px;overflow:auto"><table class="v24-table"><thead><tr><th>${esc(t("v24ColName", "Name"))}</th><th>IP</th><th>${esc(t("v24ColState", "State"))}</th><th></th></tr></thead><tbody>${rows || "<tr><td colspan='4' class='hint'>—</td></tr>"}</tbody></table></div>
        ${data.total > devs.length ? `<div class="hint">${esc(core().serverText("shownOf", "{n} of {total} shown", { n: devs.length, total: data.total }))}</div>` : ""}
        ${alHtml}
      </div>
    `;
  }

  function renderRmmStatsCard(j) {
    const card = document.getElementById("v30-rmm-card");
    const body = document.getElementById("v30-rmm-body");
    if (!card || !body || !j) return;
    const anyCfg = Boolean(j.syncro?.configured || j.datto?.configured);
    card.classList.toggle("hidden", !anyCfg);
    if (!anyCfg) return;
    body.innerHTML = renderRmmBlock("Syncro MSP", j.syncro) + renderRmmBlock("Datto RMM", j.datto);
  }

  async function loadRmmStats(fresh) {
    try {
      const j = await fetchJson(`/api/v30/rmm${fresh === true ? "?fresh=1" : ""}`);
      renderRmmStatsCard(j);
    } catch (_) {}
  }

  function refreshLanguage() {
    document.getElementById("settings-v30-rmm-card")?.remove();
    document.getElementById("v30-rmm-card")?.remove();
    mountRmmSettingsCard();
    mountRmmStatsCard();
    loadRmmStats();
  }

  window.LanMapRmm = { refreshLanguage };

  function boot() {
    mountRmmSettingsCard();
    mountRmmStatsCard();
    loadRmmStats();
    loadSettingsCard();
    core().onTabOpen("tab-settings", loadSettingsCard);
    core().onTabOpen("tab-stats", loadRmmStats);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 300));
  } else {
    setTimeout(boot, 300);
  }
})();
