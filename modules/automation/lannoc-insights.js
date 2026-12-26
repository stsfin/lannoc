/* Z9 Control Center — Health & insights: network health score, change history, DNS blocker stats, incident timeline, health advisor & executive report, UPS simulator, planners, maintenance windows, Wi-Fi/presence/energy dashboards, local AI reports.
 *
 * Merged from the release-numbered modules lannoc-v26.js, lannoc-v28.js, lannoc-v40.js, lannoc-v49.js, lannoc-v51.js.
 * Each section below is one self-contained module (its own scope), kept in its original load order. */

/* ═══ formerly lannoc-v26.js ═══ */
/* Z9 Control Center v2.6.0 UI Suite (100% localized, zero hardcoded UI strings):
 * - Network Health Score (0-100) SVG Ring & Breakdown Card in Stats
 * - Per-Device Change History Timeline in Inspector
 * - One-Click Config Export / Import Migration Bundle in Settings (Backups)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts = {}) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) { throw new Error(`HTTP ${r.status}`); }
    if (!r.ok) throw new Error((j && j.error) ? j.error : `HTTP ${r.status}`);
    return j;
  }

  // -------------------------------------------------------------------------
  // 1. Network Health Score Card (Top of Stats Grid)
  // -------------------------------------------------------------------------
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
            <button type="button" class="v24-pill ${av.criticalOffline ? "err" : "ok"}" data-health-cat="discovery"${av.unknown ? ` title="${esc(t("healthUnknown", "Devices left out because their state is not known: {n}").replace("{n}", av.unknown))}"` : ""} style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthAvail", "Availability"))} ↗</span>
              <b>${av.score == null ? esc(t("noDataShort", "no data")) : `${av.online}/${av.total} (${av.score}/${av.max})`}</b>
            </button>
            <button type="button" class="v24-pill ${ws.slaMet === false ? "warn" : "ok"}" data-health-cat="network" style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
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
      body.innerHTML = `<div class="v24-pill err">⚠ ${esc(trMsg(err.message || err))}</div>`;
    }
  }

  // -------------------------------------------------------------------------
  // 2. Per-Device Change History Timeline (Inspector)
  // -------------------------------------------------------------------------
  function fieldLabel(f) {
    const map = {
      ip: "IP",
      mac: "MAC",
      status: t("v24ColStatus", "Status"),
      ports: t("v24ColPorts", "Ports"),
      firmware: t("v26FieldFirmware", "Firmware"),
      offline: t("evOffline", "OFFLINE"),
      critical_offline: t("evOffline", "OFFLINE"),
      online: t("evOnline", "ONLINE"),
      roam: t("evRoam", "ROAM"),
      new_mac: t("evNewMac", "NEW MAC"),
      service_down: t("evSvcDown", "SVC DOWN"),
      service_up: t("evOnline", "ONLINE"),
      wan_down: t("evWanDown", "WAN DOWN"),
      wan_up: t("evWanUp", "WAN UP"),
    };
    return map[f] || f;
  }

  async function mountInspectorHistory() {
    const insp = document.getElementById("insp-body") || document.getElementById("inspector-body") || document.getElementById("inspector");
    if (!insp) return;
    const node = window.LanMapApp?.getSelectedNode?.();
    if (!node || insp.querySelector("#v26-dev-history-box")) return;

    const box = document.createElement("div");
    box.id = "v26-dev-history-box";
    box.className = "v24-card";
    box.style.marginTop = "10px";
    box.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>🕒 ${esc(t("v26DevHistoryTitle", "Device Change History"))}</h3>
      </div>
      <div id="v26-dev-history-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    insp.appendChild(box);

    const body = box.querySelector("#v26-dev-history-body");
    try {
      const j = await fetchJson(`/api/v26/device-history?nodeId=${encodeURIComponent(node.id)}`);
      const rows = (j.entries || []).slice(0, 15).map((e) => {
        const dt = (window.LanMapI18n?.formatTs?.(e.ts) ?? String(e.ts || "").replace("T", " ").slice(0, 16));
        const word = (v) => (e.field !== "status" ? v : v === "online" ? t("onlineWord", "Online") : v === "offline" ? t("offlineWord", "Offline") : v);
        const detail = e.from ? `${word(e.from)} → ${word(e.to)}` : trMsg(e.to);
        return `<tr><td style="white-space:nowrap;font-size:11px;opacity:0.8">${esc(dt)}</td><td><span class="v24-pill" style="font-size:10px">${esc(fieldLabel(e.field))}</span></td><td style="font-size:11px">${esc(detail)}</td></tr>`;
      }).join("");
      body.innerHTML = rows
        ? `<table class="v24-table"><tbody>${rows}</tbody></table>`
        : `<div class="hint">${esc(t("v26NoDevHistory", "No IP, MAC, port, firmware, or status changes recorded yet for this device."))}</div>`;
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  // -------------------------------------------------------------------------
  // 3. One-Click Config Export / Import Migration Bundle (Settings -> Backups)
  // -------------------------------------------------------------------------
  function mountBundleSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!grid || document.getElementById("settings-v26-bundle-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v26-bundle-card";
    card.className = "settings-card";
    card.dataset.settingsCat = "backups";
    let curCat = "hub";
    try { curCat = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    if (curCat !== "all" && curCat !== "backups") card.classList.add("hidden");
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📦 ${esc(t("v26BundleTitle", "Migration Bundle (Export / Import All)"))}</h2>
      </div>
      <p class="hint">${esc(t("v26BundleHint", "Export topology, settings, rack layouts, and WoL schedules into a single JSON file to migrate between Docker and Windows."))}</p>
      <div class="v24-row">
        <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;cursor:pointer">
          <input type="checkbox" id="v26-bundle-secrets" />
          <span>${esc(t("v26BundleIncSecrets", "Include saved passwords & API keys"))}</span>
        </label>
        <button type="button" class="btn primary" id="v26-bundle-export">⬇ ${esc(t("v26BundleExportBtn", "Export Bundle"))}</button>
        <label class="btn" style="cursor:pointer;margin:0">
          ⬆ ${esc(t("v26BundleImportBtn", "Import Bundle"))}
          <input type="file" id="v26-bundle-file" accept=".json,application/json" style="display:none" />
        </label>
      </div>
      <div class="hint" id="v26-bundle-msg"></div>
    `;
    grid.appendChild(card);

    card.querySelector("#v26-bundle-export")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v26-bundle-msg");
      const incSec = !!card.querySelector("#v26-bundle-secrets")?.checked;
      try {
        const headers = incSec ? await window.LanMapCore.stepUpHeaders(t("v26BundleExportBtn", "Export Bundle")) : adminHeaders();
        if (!headers) return;
        const j = await fetchJson(`/api/v26/bundle/export?secrets=${incSec ? "1" : "0"}`, { headers });
        const blob = new Blob([JSON.stringify(j, null, 2)], { type: "application/json;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `lan-noc-bundle-${new Date().toISOString().slice(0, 10)}.json`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
        if (msg) msg.textContent = t("v26BundleExportOk", "✓ Migration bundle exported.");
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });

    card.querySelector("#v26-bundle-file")?.addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const msg = card.querySelector("#v26-bundle-msg");
      try {
        const core = window.LanMapCore;
        const label = t("v26BundleImportBtn", "Import Bundle");
        let bundle = null;
        try { bundle = JSON.parse(await file.text()); } catch (_) {}
        if (!bundle?.topology && !bundle?.settings) throw new Error(t("bundleErrFile", "This is no bundle from Z9 Control Center."));
        const when = window.LanMapI18n?.formatDateTime?.(bundle.exportedAt) || bundle.exportedAt || "—";
        const ask = core.t("bundleAskAll", "Bundle from {when} with {n} devices. Its map and settings replace the ones of this server. The current map is backed up first, the settings are not. The Admin PIN stays, and so do saved passwords the bundle does not hold, unless it names another address for them.", { when, n: bundle.topology?.nodes?.length || 0 });
        if (!(await window.LanMapUI.confirm(ask, { title: label, confirmText: label, danger: true }))) return;
        const headers = await core.stepUpHeaders(label);
        if (!headers) return;
        await core.postJson("/api/v26/bundle/import", bundle, headers);
        try { localStorage.removeItem("lanmap_topology_v1"); } catch (_) {}
        if (msg) msg.textContent = t("v26BundleImportOk", "✓ Bundle imported! Reloading…");
        setTimeout(() => location.reload(), 1200);
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      } finally {
        e.target.value = "";
      }
    });
  }

  function refreshLanguage() {
    document.getElementById("v26-health-card")?.remove();
    mountHealthScoreCard();
    document.getElementById("settings-v26-bundle-card")?.remove();
    mountBundleSettingsCard();
    document.getElementById("v26-dev-history-box")?.remove();
    mountInspectorHistory();
  }

  function boot() {
    mountHealthScoreCard();
    mountBundleSettingsCard();
    const insp = document.getElementById("insp-body") || document.getElementById("inspector-body") || document.getElementById("inspector");
    if (insp && !insp.dataset.v26Obs) {
      insp.dataset.v26Obs = "1";
      new MutationObserver(() => mountInspectorHistory()).observe(insp, { childList: true, subtree: false });
    }
  }

  window.LanMapV26 = { refreshLanguage, loadHealthScore };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 550));
  } else {
    setTimeout(boot, 550);
  }
})();;

/* ═══ formerly lannoc-v28.js ═══ */
/* Z9 Control Center v2.8.0 UI Suite:
 * 1. AdGuard Home & Pi-hole Live DNS Blocker (Settings card, Stats card, per-device inspector stats)
 * 2. Incident Timeline & Post-Mortem Log (auto-grouped outages + root-cause/fix notes)
 * 3. In-App "What's New" Changelog Modal for GitHub Release Update Checker
 * 4. Configurable Auto-Backup Retention (Max Backups to Keep)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) {
      const msg = (j && (j.error || j.message)) || `HTTP ${r.status}`;
      throw new Error(msg);
    }
    return j || {};
  }

  function ensureStyles() {
    if (document.getElementById("lanmap-v28-css")) return;
    const st = document.createElement("style");
    st.id = "lanmap-v28-css";
    st.textContent = `
      .v28-kpi-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; margin: 10px 0; }
      .v28-kpi { padding: 8px 10px; border-radius: 8px; background:var(--panel2); border: 1px solid rgba(148,163,184,0.16); }
      .v28-kpi .lbl { font-size: 10px; text-transform: uppercase; letter-spacing: 0.4px; color: var(--muted, #94a3b8); font-weight: 600; }
      .v28-kpi .val { font-size: 15px; font-weight: 700; margin-top: 2px; }
      .v28-split { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; margin-top: 8px; }
      .v28-list { list-style: none; margin: 0; padding: 0; font-size: 12px; }
      .v28-list li { display: flex; justify-content: space-between; gap: 8px; padding: 4px 0; border-bottom: 1px solid rgba(148,163,184,0.12); }
      .v28-list li span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .v28-inc-item { padding: 10px 12px; border-radius: 9px; border: 1px solid var(--border, #263248); background:var(--panel2); margin-bottom: 8px; }
      .v28-inc-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
      .v28-inc-notes { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 8px; margin-top: 8px; }
      .v28-inc-notes textarea { width: 100%; min-height: 54px; resize: vertical; font-size: 12px; background: var(--bg, #0b1120); color: var(--text, #e2e8f0); border: 1px solid var(--border, #334155); border-radius: 6px; padding: 6px 8px; }
      .v28-modal-bd { position: fixed; inset: 0; z-index: 2600; background: rgba(2,6,23,0.72); display: none; align-items: center; justify-content: center; padding: 16px; }
      .v28-modal-bd.open { display: flex; }
      .v28-modal { width: min(620px, 95vw); max-height: 82vh; display: flex; flex-direction: column; border-radius: 12px; background: var(--panel, #111827); border: 1px solid var(--border, #334155); box-shadow: 0 20px 50px rgba(0,0,0,0.55); overflow: hidden; }
      .v28-modal-head { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; border-bottom: 1px solid var(--border, #263248); }
      .v28-modal-body { padding: 14px 16px; overflow: auto; font-size: 13px; line-height: 1.55; }
      .v28-modal-foot { display: flex; justify-content: flex-end; gap: 8px; padding: 10px 16px; border-top: 1px solid var(--border, #263248); flex-wrap: wrap; }
      .v28-md-notes { white-space: pre-wrap; font-family: inherit; background:var(--panel2); border: 1px solid rgba(148,163,184,0.18); border-radius: 8px; padding: 12px; font-size: 12.5px; }
      .v28-hover-tip { position: fixed; z-index: 2500; pointer-events: none; min-width: 210px; max-width: 280px; padding: 9px 11px; border-radius: 10px; background: var(--panel, #0f172a); backdrop-filter: blur(10px); border: 1px solid rgba(56,189,248,0.55); box-shadow: 0 14px 34px rgba(0,0,0,0.72); color: var(--text, #f8fafc); font-size: 11.5px; display: none; }
      .v28-hover-tip.show { display: block; }
      .v28-bar-row { display: grid; grid-template-columns: 44px 1fr 38px; align-items: center; gap: 6px; margin-top: 4px; font-size: 10.5px; }
      .v28-bar-track { height: 5px; border-radius: 999px; background: rgba(148,163,184,0.22); overflow: hidden; }
      .v28-bar-fill { height: 100%; border-radius: 999px; }
    `;
    document.head.appendChild(st);
  }

  // -------------------------------------------------------------------------
  // 1. AdGuard Home / Pi-hole Live DNS Integration
  // -------------------------------------------------------------------------
  let lastDnsStats = null;

  function mountDnsBlockerSettings() {
    const settingsGrid = document.querySelector("#settings-view .settings-grid");
    if (!settingsGrid || document.getElementById("settings-dnsblocker-card")) return;

    const card = document.createElement("div");
    card.className = "settings-card";
    card.id = "settings-dnsblocker-card";
    card.dataset.v26Cat = "dns";
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🛡️ ${esc(t("v28DnsTitle", "AdGuard Home / Pi-hole DNS Blocker"))}</h2>
          <span class="badge" id="v28-dns-badge">${esc(t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;align-items:center;gap:10px">
          <label class="chk" style="margin:0"><input type="checkbox" id="v28-dns-enabled" /><span>${esc(window.LanMapI18n?.t?.("textMap.Enable Integration", "Enable Integration") || "Enable Integration")}</span></label>
          <button type="button" class="btn xs primary" id="v28-dns-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v28DnsHint", "Pull live DNS query volume, block percentage, top blocked domains, and per-client stats from AdGuard Home or Pi-hole (6 or newer)."))}</p>
      <div class="v24-row">
        <select id="v28-dns-prov" class="btn xs">
          <option value="none">${esc(t("v28DnsDisabled", "Disabled"))}</option>
          <option value="adguard">AdGuard Home</option>
          <option value="pihole">${esc(t("piholeNewer", "Pi-hole (6 or newer)"))}</option>
        </select>
        <input id="v28-dns-url" type="text" placeholder="${esc(t("v28DnsUrlPh", "http://192.168.0.10:3000 or http://192.168.0.11"))}" style="flex:1;min-width:200px" />
      </div>
      <div class="v24-row">
        <input id="v28-dns-user" type="text" placeholder="${esc(t("v28DnsUserPh", "Username (AdGuard Home)"))}" style="flex:1;min-width:140px" />
        <input id="v28-dns-secret" type="password" placeholder="${esc(t("v28DnsSecretPh", "Password or app password"))}" style="flex:1;min-width:160px" />
      </div>
      <div class="hint" id="v28-dns-msg"></div>
    `;
    settingsGrid.appendChild(card);

    const syncDnsBadge = () => {
      const prov = card.querySelector("#v28-dns-prov")?.value || "none";
      const on = prov !== "none";
      const en = card.querySelector("#v28-dns-enabled");
      if (en) en.checked = on;
      const b = card.querySelector("#v28-dns-badge");
      if (b) {
        b.className = on ? "badge ok" : "badge";
        b.textContent = on ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured");
      }
    };
    card.querySelector("#v28-dns-enabled")?.addEventListener("change", (ev) => {
      const p = card.querySelector("#v28-dns-prov");
      if (p) {
        if (ev.target.checked && p.value === "none") p.value = "adguard";
        else if (!ev.target.checked) p.value = "none";
      }
      syncDnsBadge();
    });
    card.querySelector("#v28-dns-prov")?.addEventListener("change", syncDnsBadge);

    const fill = () => fetchJson("/api/settings").then((s) => {
      // Set up in the older Pi-hole / AdGuard card (now merged into this one): show those values.
      const dg = s.dnsGuard || {};
      if ((!s.dnsBlockerProvider || s.dnsBlockerProvider === "none") && dg.url && dg.enabled !== false) {
        s = { ...s, dnsBlockerProvider: dg.type === "adguard" ? "adguard" : "pihole", dnsBlockerUrl: dg.url, dnsBlockerHasSecret: s.dnsBlockerHasSecret || dg.hasToken };
      }
      if (s.dnsBlockerProvider && card.querySelector("#v28-dns-prov")) card.querySelector("#v28-dns-prov").value = s.dnsBlockerProvider;
      if (s.dnsBlockerUrl && card.querySelector("#v28-dns-url")) card.querySelector("#v28-dns-url").value = s.dnsBlockerUrl;
      syncDnsBadge();
      if (s.dnsBlockerUser && card.querySelector("#v28-dns-user")) card.querySelector("#v28-dns-user").value = s.dnsBlockerUser;
      if (s.dnsBlockerHasSecret && card.querySelector("#v28-dns-secret")) {
        card.querySelector("#v28-dns-secret").placeholder = t("v28DnsSecretSavedPh", "Saved (leave blank to keep)");
      }
    }).catch(() => {});
    fill();
    window.addEventListener("lanmap:signed-in", fill);  // before it the address is left out

    card.querySelector("#v28-dns-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v28-dns-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v28/dns-blocker/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            provider: card.querySelector("#v28-dns-prov")?.value || "none",
            url: card.querySelector("#v28-dns-url")?.value || "",
            user: card.querySelector("#v28-dns-user")?.value || "",
            secret: card.querySelector("#v28-dns-secret")?.value || "",
          }),
        });
        if (res.stats?.ok) {
          lastDnsStats = res.stats;
          if (msg) msg.textContent = `✓ ${t("v28DnsConnected", "Connected")} (${t("v28DnsTotalQ", "DNS Queries")}: ${Number(res.stats.totalQueries || 0).toLocaleString()}, ${t("v28DnsBlocked", "Blocked")}: ${res.stats.blockedPct ?? 0} %)`;
          renderDnsBlockerStats();
        } else if (res.stats?.configured === false) {
          lastDnsStats = res.stats;
          if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
          renderDnsBlockerStats();
        } else {
          if (msg) msg.textContent = `⚠ ${window.LanMapCore.errorText(res.stats)}`;
        }
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
  }

  function mountDnsBlockerStatsCard() {
    const statsGrid = document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v28-dnsblocker-card")) return;
    const card = document.createElement("div");
    card.id = "v28-dnsblocker-card";
    card.className = "v24-card";
    card.innerHTML = `
      <div class="v24-head">
        <h3>🛡️ ${esc(t("v28DnsTitle", "AdGuard Home / Pi-hole DNS Blocker"))}</h3>
        <div class="v24-row" style="margin:0">
          <button type="button" class="btn xs" id="v28-dns-cfg">⚙ ${esc(t("v27CmdSettings", "Settings"))}</button>
          <button type="button" class="btn xs" id="v28-dns-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
        </div>
      </div>
      <div id="v28-dns-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);
    card.querySelector("#v28-dns-cfg")?.addEventListener("click", () => window._openSettingsCategory?.("dns"));
    card.querySelector("#v28-dns-refresh")?.addEventListener("click", () => loadDnsBlockerStats(true));
  }

  async function loadDnsBlockerStats(force = false) {
    try {
      lastDnsStats = await fetchJson(`/api/v28/dns-blocker${force ? "?force=1" : ""}`);
    } catch (err) {
      lastDnsStats = { ok: false, configured: false, error: err.message };
    }
    renderDnsBlockerStats();
  }

  function renderDnsBlockerStats() {
    const body = document.getElementById("v28-dns-body");
    if (!body) return;
    const d = lastDnsStats;
    if (!d || !d.configured) {
      body.innerHTML = `<div class="hint">${esc(t("v28DnsNotConfigured", "Not configured yet. Click Settings → Integrations to connect AdGuard Home or Pi-hole."))}</div>`;
      return;
    }
    if (!d.ok) {
      body.innerHTML = `<div class="v24-pill err">⚠ ${esc(window.LanMapCore.errorText(d))}</div>`;
      return;
    }
    const provLbl = d.provider === "adguard" ? "AdGuard Home" : "Pi-hole";
    const blockedList = (d.topBlocked || []).slice(0, 6).map((x) => `<li><span title="${esc(x.domain)}">${esc(x.domain)}</span><b>${Number(x.count).toLocaleString()}</b></li>`).join("") || `<li class="hint">—</li>`;
    const clientList = (d.topClients || []).slice(0, 6).map((x) => `<li><span>${esc(x.name || x.ip)}</span><b>${Number(x.queries).toLocaleString()}</b></li>`).join("") || `<li class="hint">—</li>`;
    body.innerHTML = `
      <div class="v28-kpi-row">
        <div class="v28-kpi"><div class="lbl">${esc(provLbl)}</div><div class="val" style="color:${d.protectionEnabled === false ? "#fbbf24" : "#34d399"}">${d.protectionEnabled == null ? "—" : d.protectionEnabled ? esc(t("v28DnsActive", "Active")) : esc(t("v28DnsPaused", "Paused"))}</div></div>
        <div class="v28-kpi"><div class="lbl">${esc(t("v28DnsTotalQ", "DNS Queries"))}</div><div class="val">${Number(d.totalQueries || 0).toLocaleString()}</div></div>
        <div class="v28-kpi"><div class="lbl">${esc(t("v28DnsBlocked", "Blocked"))}</div><div class="val" style="color:#f87171">${Number(d.blockedQueries || 0).toLocaleString()} <small>(${d.blockedPct}%)</small></div></div>
        ${d.avgProcessingMs ? `<div class="v28-kpi"><div class="lbl">${esc(t("v28DnsAvgMs", "Avg Lookup"))}</div><div class="val">${d.avgProcessingMs} ms</div></div>` : ""}
      </div>
      <div class="v28-split">
        <div>
          <div style="font-size:11px;font-weight:700;color:var(--muted);text-transform:uppercase;margin-bottom:4px">🚫 ${esc(t("v28DnsTopBlocked", "Top Blocked Domains"))}</div>
          <ul class="v28-list">${blockedList}</ul>
        </div>
        <div>
          <div style="font-size:11px;font-weight:700;color:var(--muted);text-transform:uppercase;margin-bottom:4px">💻 ${esc(t("v28DnsTopClients", "Top Clients"))}</div>
          <ul class="v28-list">${clientList}</ul>
        </div>
      </div>
    `;
  }

  function getClientDnsStats(ip) {
    if (!ip || !lastDnsStats?.ok || !Array.isArray(lastDnsStats.topClients)) return null;
    return lastDnsStats.topClients.find((c) => c.ip === ip || c.name === ip) || null;
  }

  // -------------------------------------------------------------------------
  // 2. Incident Timeline & Post-Mortem Log
  // -------------------------------------------------------------------------
  let cachedIncidents = [];
  let showClosedIncidents = false;

  function mountIncidentsCard() {
    const statsGrid = document.getElementById("audit-grid") || document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v28-incidents-card")) return;

    const card = document.createElement("div");
    card.id = "v28-incidents-card";
    card.className = "v24-card";
    card.innerHTML = `
      <div class="v24-head">
        <h3>🚨 ${esc(t("v28IncTitle", "Incident Timeline & Post-Mortem Log"))}</h3>
        <div class="v24-row" style="margin:0">
          <button type="button" class="btn xs primary" id="v28-inc-new">＋ ${esc(t("v28IncLogBtn", "Log Incident"))}</button>
          <button type="button" class="btn xs hidden" id="v28-inc-close-resolved" title="${esc(t("v28IncCloseResolvedTip", "Close every resolved incident at once. They stay saved with their post-mortem notes."))}">✔ ${esc(t("v28IncCloseResolved", "Close resolved"))} <span id="v28-inc-close-count"></span></button>
          <label class="hint hidden" id="v28-inc-show-closed-wrap" style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;cursor:pointer"><input type="checkbox" id="v28-inc-show-closed" /> ${esc(t("v28IncShowClosed", "Show closed"))} <span id="v28-inc-closed-count"></span></label>
          <button type="button" class="btn xs" id="v28-inc-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
        </div>
      </div>
      <div id="v28-inc-form" class="hidden" style="margin-bottom:10px;padding:10px;border-radius:8px;border:1px solid var(--border,#334155);background:var(--panel2)">
        <div class="v24-row">
          <input id="v28-inc-f-title" type="text" placeholder="${esc(t("v28IncTitlePh", "Incident title (e.g. ISP Fiber Drop / Switch Reboot)"))}" style="flex:1;min-width:200px" />
          <select id="v28-inc-f-sev" class="btn xs">
            <option value="critical">${esc(t("v28SevCrit", "Critical"))}</option>
            <option value="warning" selected>${esc(t("v28SevWarn", "Warning"))}</option>
            <option value="info">${esc(t("v28SevInfo", "Info"))}</option>
          </select>
          <button type="button" class="btn xs primary" id="v28-inc-f-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
        <div class="v28-inc-notes">
          <textarea id="v28-inc-f-root" placeholder="${esc(t("v28IncRootPh", "Root cause notes…"))}"></textarea>
          <textarea id="v28-inc-f-res" placeholder="${esc(t("v28IncResPh", "Resolution / fix notes…"))}"></textarea>
        </div>
      </div>
      <div id="v28-inc-list" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);

    card.querySelector("#v28-inc-new")?.addEventListener("click", () => {
      card.querySelector("#v28-inc-form")?.classList.toggle("hidden");
    });
    card.querySelector("#v28-inc-refresh")?.addEventListener("click", () => loadIncidents());
    card.querySelector("#v28-inc-show-closed")?.addEventListener("change", (e) => {
      showClosedIncidents = !!e.target.checked;
      renderIncidents();
    });
    card.querySelector("#v28-inc-close-resolved")?.addEventListener("click", async () => {
      const ask = t("v28IncCloseConfirm", "Close all resolved incidents? They stay saved with their notes; tick Show closed to see them again.");
      const ok = window.LanMapUI?.confirm ? await window.LanMapUI.confirm(ask) : window.confirm(ask);
      if (!ok) return;
      try {
        await fetchJson("/api/v28/incidents/close-resolved", { method: "POST", headers: adminHeaders(), body: "{}" });
        loadIncidents();
      } catch (err) {
        (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
      }
    });
    card.querySelector("#v28-inc-f-save")?.addEventListener("click", async () => {
      const title = (card.querySelector("#v28-inc-f-title")?.value || "").trim();
      if (!title) return;
      try {
        await fetchJson("/api/v28/incidents", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            title,
            severity: card.querySelector("#v28-inc-f-sev")?.value || "warning",
            rootCause: card.querySelector("#v28-inc-f-root")?.value || "",
            resolution: card.querySelector("#v28-inc-f-res")?.value || "",
          }),
        });
        card.querySelector("#v28-inc-f-title").value = "";
        card.querySelector("#v28-inc-f-root").value = "";
        card.querySelector("#v28-inc-f-res").value = "";
        card.querySelector("#v28-inc-form")?.classList.add("hidden");
        loadIncidents();
      } catch (err) {
        (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
      }
    });
  }

  async function loadIncidents() {
    try {
      const j = await fetchJson("/api/v28/incidents");
      cachedIncidents = Array.isArray(j.incidents) ? j.incidents : [];
    } catch (err) {
      const listEl = document.getElementById("v28-inc-list");
      if (listEl) listEl.textContent = `⚠ ${trMsg(err.message)}`;
      return;
    }
    renderIncidents();
  }

  // 95 -> "1 h 35 min"
  const lasted = (min) => [[Math.floor(min / 1440), "d"], [Math.floor((min % 1440) / 60), "h"], [min % 60, "min"]].filter(([n]) => n).map(([n, unit]) => `${n} ${unit}`).join(" ");

  function renderIncidents() {
    const listEl = document.getElementById("v28-inc-list");
    if (!listEl) return;
    const closedCount = cachedIncidents.filter((x) => x.closed).length;
    const resolvedOpen = cachedIncidents.filter((x) => x.status === "resolved" && !x.closed).length;
    const closeBtn = document.getElementById("v28-inc-close-resolved");
    if (closeBtn) {
      closeBtn.classList.toggle("hidden", !resolvedOpen);
      document.getElementById("v28-inc-close-count").textContent = resolvedOpen ? `(${resolvedOpen})` : "";
    }
    const showWrap = document.getElementById("v28-inc-show-closed-wrap");
    if (showWrap) {
      showWrap.classList.toggle("hidden", !closedCount);
      document.getElementById("v28-inc-closed-count").textContent = closedCount ? `(${closedCount})` : "";
    }
    if (!cachedIncidents.length) {
      listEl.innerHTML = `<div class="hint">${esc(t("v28IncEmpty", "No incidents logged yet. Outages are automatically grouped here, or click ＋ Log Incident to record one."))}</div>`;
      return;
    }
    const visible = cachedIncidents.filter((x) => showClosedIncidents || !x.closed);
    if (!visible.length) {
      listEl.innerHTML = `<div class="hint">${esc(t("v28IncAllClosed", "No open incidents. Tick Show closed to see the closed ones."))}</div>`;
      return;
    }
    listEl.innerHTML = visible.slice(0, 12).map((inc) => {
      const sevCls = inc.severity === "critical" ? "err" : inc.severity === "warning" ? "warn" : "ok";
      const stCls = inc.closed ? "" : inc.status === "resolved" ? "ok" : "err";
      const stLbl = inc.closed ? t("v28IncClosed", "Closed") : inc.status === "resolved" ? t("v28IncResolved", "Resolved") : t("v28IncOpen", "Open");
      const nodesHtml = (inc.affectedNodes || []).slice(0, 6).map((n) => `<span class="v24-pill" style="font-size:10px">${esc(n.label || n.id)}</span>`).join(" ");
      const dt = inc.startedAt ? (window.LanMapI18n?.formatTs?.(inc.startedAt) ?? inc.startedAt.replace("T", " ").replace("Z", " UTC")) : "";
      return `
        <div class="v28-inc-item" data-inc-id="${esc(inc.id)}">
          <div class="v28-inc-head">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
              <span class="v24-pill ${sevCls}">${esc({ critical: t("v28SevCrit", "Critical"), warning: t("v28SevWarn", "Warning"), info: t("v28SevInfo", "Info") }[inc.severity] || inc.severity)}</span>
              <span class="v24-pill ${stCls}">${esc(stLbl)}</span>
              <strong>${esc(window.LanMapCore.serverText(inc.titleKey, inc.title, inc.titleParams))}</strong>
              <small class="hint">${esc(dt)}${inc.durationMin ? ` · ${esc(lasted(inc.durationMin))}${inc.autoGrouped && inc.status === "open" ? ` (${esc(t("incGoing", "still going"))})` : ""}` : ""}</small>
            </div>
            <div style="display:flex;gap:5px">
              <button type="button" class="btn xs" data-inc-toggle="${esc(inc.id)}">${inc.status === "resolved" ? esc(t("v28IncReopen", "Reopen")) : esc(t("v28IncResolve", "Resolve"))}</button>
              <button type="button" class="btn xs primary" data-inc-save="${esc(inc.id)}">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
              <button type="button" class="btn xs danger" data-inc-del="${esc(inc.id)}">🗑</button>
            </div>
          </div>
          ${nodesHtml ? `<div style="margin-top:6px;display:flex;gap:4px;flex-wrap:wrap">${nodesHtml}</div>` : ""}
          <div class="v28-inc-notes">
            <textarea data-inc-root="${esc(inc.id)}" placeholder="${esc(t("v28IncRootPh", "Root cause notes…"))}">${esc(inc.rootCause || "")}</textarea>
            <textarea data-inc-res="${esc(inc.id)}" placeholder="${esc(t("v28IncResPh", "Resolution / fix notes…"))}">${esc(inc.resolution || "")}</textarea>
          </div>
        </div>
      `;
    }).join("") + (visible.length > 12 ? `<div class="hint">${esc(window.LanMapCore.t("listMore", "+{n} more", { n: visible.length - 12 }))}</div>` : "");

    listEl.querySelectorAll("[data-inc-save]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.incSave;
        const inc = cachedIncidents.find((x) => x.id === id);
        if (!inc) return;
        const rootCause = listEl.querySelector(`[data-inc-root="${CSS.escape(id)}"]`)?.value || "";
        const resolution = listEl.querySelector(`[data-inc-res="${CSS.escape(id)}"]`)?.value || "";
        try {
          await fetchJson("/api/v28/incidents", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ id, rootCause, resolution, status: inc.status, severity: inc.severity }),
          });
          btn.textContent = "✓";
          setTimeout(() => { btn.textContent = `💾 ${t("v24SaveBtn", "Save")}`; }, 1200);
        } catch (err) {
          (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
        }
      });
    });

    listEl.querySelectorAll("[data-inc-toggle]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.incToggle;
        const inc = cachedIncidents.find((x) => x.id === id);
        if (!inc) return;
        const nextStatus = inc.status === "resolved" ? "open" : "resolved";
        try {
          await fetchJson("/api/v28/incidents", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ id, status: nextStatus }),
          });
          loadIncidents();
        } catch (err) {
          (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
        }
      });
    });

    listEl.querySelectorAll("[data-inc-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.incDel;
        try {
          await fetchJson("/api/v28/incidents/delete", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ id }),
          });
          loadIncidents();
        } catch (err) {
          (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
        }
      });
    });
  }

  // -------------------------------------------------------------------------
  // 3. In-App "What's New" Changelog Modal (attached to v25 Updates Card)
  // -------------------------------------------------------------------------
  function openChangelogModal(info) {
    ensureStyles();
    let bd = document.getElementById("v28-changelog-bd");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v28-changelog-bd";
      bd.className = "v28-modal-bd";
      bd.addEventListener("click", (e) => { if (e.target === bd) bd.classList.remove("open"); });
      document.body.appendChild(bd);
    }
    const ver = info?.latestVersion ? `v${info.latestVersion}` : "";
    const pub = info?.publishedAt ? info.publishedAt.slice(0, 10) : "";
    const notes = info?.notes || t("v28ChangelogEmpty", "No release notes available.");
    bd.innerHTML = `
      <div class="v28-modal">
        <div class="v28-modal-head">
          <strong>📋 ${esc(t("v28WhatsNewTitle", "What's New"))} ${esc(ver)} ${pub ? `<small class="hint">(${esc(pub)})</small>` : ""}</strong>
          <button type="button" class="btn xs" id="v28-cl-close">✕</button>
        </div>
        <div class="v28-modal-body">
          <div style="font-weight:700;margin-bottom:8px">${esc(info?.releaseName || ver)}</div>
          <div class="v28-md-notes">${esc(notes)}</div>
        </div>
        <div class="v28-modal-foot">
          ${info?.windowsInstallerUrl ? `<a class="btn xs primary" href="${esc(info.windowsInstallerUrl)}" target="_blank" rel="noopener noreferrer">⬇ ${esc(t("v25DownloadWinBtn", "Download Windows Installer"))}</a>` : ""}
          <a class="btn xs" href="${esc(info?.releaseUrl || "https://github.com/stsfin/lannoc/releases")}" target="_blank" rel="noopener noreferrer">↗ GitHub</a>
          <button type="button" class="btn xs" id="v28-cl-ok">${esc(t("closeBtn", "Close"))}</button>
        </div>
      </div>
    `;
    bd.classList.add("open");
    bd.querySelector("#v28-cl-close")?.addEventListener("click", () => bd.classList.remove("open"));
    bd.querySelector("#v28-cl-ok")?.addEventListener("click", () => bd.classList.remove("open"));
  }

  function enhanceUpdateCardWithChangelog() {
    const card = document.getElementById("settings-v25-updates-card") || document.getElementById("settings-updates-card");
    if (!card || document.getElementById("v28-whatsnew-btn")) return;
    const head = card.querySelector(".settings-card-head");
    if (!head) return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "v28-whatsnew-btn";
    btn.className = "btn xs";
    btn.textContent = `📋 ${t("v28WhatsNewBtn", "What's New")}`;
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        const info = await fetchJson("/api/v25/update-check?force=1");
        openChangelogModal(info);
      } catch (err) {
        (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
      } finally {
        btn.disabled = false;
      }
    });
    head.appendChild(btn);
  }

  // -------------------------------------------------------------------------
  // 4. Configurable Auto-Backup Retention (Max Backups to Keep)
  // -------------------------------------------------------------------------
  function mountBackupRetentionControl() {
    const bCard = document.getElementById("settings-backups-card");
    if (!bCard || document.getElementById("v28-backup-retention-row")) return;
    const row = document.createElement("div");
    row.id = "v28-backup-retention-row";
    row.className = "v24-row";
    row.style.marginTop = "10px";
    row.innerHTML = `
      <label for="v28-max-backups" style="font-size:12px;font-weight:600">🗄 ${esc(t("v28MaxBackupsLbl", "Max Auto-Backups to Keep"))}</label>
      <input id="v28-max-backups" type="number" min="3" max="100" value="10" style="width:72px" />
      <button type="button" class="btn xs primary" id="v28-save-max-backups">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      <span class="hint" id="v28-max-backups-msg"></span>
    `;
    bCard.appendChild(row);

    fetchJson("/api/settings").then((s) => {
      const inp = row.querySelector("#v28-max-backups");
      if (inp && s.maxBackups) inp.value = s.maxBackups;
    }).catch(() => {});

    row.querySelector("#v28-save-max-backups")?.addEventListener("click", async () => {
      const msg = row.querySelector("#v28-max-backups-msg");
      const val = Math.max(3, Math.min(100, Number(row.querySelector("#v28-max-backups")?.value) || 10));
      try {
        await fetchJson("/api/settings", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ maxBackups: val }),
        });
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
  }

  // -------------------------------------------------------------------------
  // 5. Live Bandwidth & Latency Heat-Lines + Hover Metric Sparkline Tooltip
  // -------------------------------------------------------------------------
  let heatLinesOn = false;
  try { heatLinesOn = localStorage.getItem("lanmap_v28_heatlines_v1") === "true"; } catch (_) {}

  function initHeatLinesToggle() {
    const btn = document.getElementById("btn-heat-lines");
    if (!btn) return;
    btn.title = t(
      "v78HeatLinesTip",
      "Heat Lines — Wired: Green <5ms, Blue 5–24ms, Amber 25–79ms, Orange ≥80ms. Wireless: Green <30ms, Blue 30–149ms, Amber 150–499ms, Orange ≥500ms. Red dashed = Offline."
    );
    if (btn.dataset.v28Bound) return;
    btn.dataset.v28Bound = "1";
    btn.classList.toggle("active", heatLinesOn);
    btn.addEventListener("click", () => {
      heatLinesOn = !heatLinesOn;
      try { localStorage.setItem("lanmap_v28_heatlines_v1", String(heatLinesOn)); } catch (_) {}
      btn.classList.toggle("active", heatLinesOn);
      window.LanMapApp?.render?.();
    });
  }

  function getNodeLatencyMs(node) {
    if (!node) return null;
    if (node.pingMs != null && Number.isFinite(Number(node.pingMs))) return Number(node.pingMs);
    if (node.latencyMs != null && Number.isFinite(Number(node.latencyMs))) return Number(node.latencyMs);
    if (node.rttMs != null && Number.isFinite(Number(node.rttMs))) return Number(node.rttMs);
    if (Array.isArray(node.services)) {
      const lats = node.services
        .filter((s) => s && s.ok && s.latencyMs != null && Number.isFinite(Number(s.latencyMs)))
        .map((s) => Number(s.latencyMs));
      if (lats.length) return Math.min(...lats);
    }
    return null;
  }

  function getInferredSwitchLatencyMs(node) {
    if (!node) return null;
    const direct = getNodeLatencyMs(node);
    if (direct !== null) return direct;
    // Unmanaged switch / L2 device without an IP: infer from fastest online connected neighbor
    const hasIp = (Array.isArray(node.ips) && node.ips.length > 0) || Boolean(node.ip);
    if (hasIp) return null;
    const data = window.LanMapApp?.getData?.();
    if (!data || !Array.isArray(data.links) || !Array.isArray(data.nodes)) return null;
    const byId = new Map(data.nodes.map((n) => [n.id, n]));
    const neighborLats = [];
    for (const l of data.links) {
      let other = null;
      if (l.from === node.id) other = byId.get(l.to);
      else if (l.to === node.id) other = byId.get(l.from);
      if (!other || other.online === false) continue;
      const ol = getNodeLatencyMs(other);
      if (ol !== null) neighborLats.push(ol);
    }
    return neighborLats.length ? Math.min(...neighborLats) : null;
  }

  // Nobody pings a device behind a smart-home hub, and the ping of the hub says nothing about its radio link.
  const isHubChild = (n) => Boolean(n && (n.dirigeraId || n.hueId || n.homeyId || n.haEntityId));

  /** The slower end of a link, or null when that is not known. */
  function getLinkLatencyMs(a, b) {
    if ([a, b].some((n) => isHubChild(n) && getNodeLatencyMs(n) === null)) return null;
    const vals = [getInferredSwitchLatencyMs(a), getInferredSwitchLatencyMs(b)].filter((v) => v !== null);
    return vals.length ? Math.max(...vals) : null;
  }

  function getHeatLinkSuffix(link, a, b) {
    if (!heatLinesOn) return "";
    if (a?.online === false || b?.online === false) {
      return `(${t("offlineWord", "Offline")})`;
    }
    const maxLat = getLinkLatencyMs(a, b);
    if (maxLat === null) return "";
    return `(${maxLat < 1 ? "<1" : Math.round(maxLat)}ms)`;
  }

  const LINK_TYPE_NAMES = {
    wan: "WAN / ISP",
    "10gbe": "10GbE",
    optical: "10G Optical / SFP+",
    "2.5gbe": "2.5GbE",
    ethernet: "1GbE Ethernet",
    lan: "1GbE Ethernet",
    poe: "PoE Ethernet",
    virtual: "VM / Virtual Bridge",
    vm: "VM / Virtual Bridge",
    backhaul: "Mesh Backhaul",
    wifi: "Wi-Fi",
    zigbee: "Zigbee / Matter",
    matter: "Zigbee / Matter",
    "s2s-vpn": "Site-to-Site VPN",
    vpn: "Site-to-Site VPN",
    inferred: "Inferred (Unverified)",
  };

  function getHeatMeta(link, a, b) {
    const offline = a?.online === false || b?.online === false;
    const isWireless = link?.type === "wifi" || link?.type === "zigbee" || link?.type === "matter";
    const tBlue = isWireless ? 30 : 5;
    const tAmber = isWireless ? 150 : 25;
    const tOrange = isWireless ? 500 : 80;
    if (offline) {
      return { offline: true, isWireless, tBlue, tAmber, tOrange, maxLat: null, color: "#ef4444", label: t("offlineWord", "Offline") };
    }
    const maxLat = getLinkLatencyMs(a, b);
    if (maxLat === null) {
      return { offline: false, isWireless, tBlue, tAmber, tOrange, maxLat, color: "#94a3b8", label: t("noDataShort", "no data") };
    }
    let color = "#22c55e";
    let label = t("v78HeatFast", "Fast");
    if (maxLat >= tOrange) { color = "#f97316"; label = t("v78HeatHigh", "High latency"); }
    else if (maxLat >= tAmber) { color = "#f59e0b"; label = t("v78HeatElevated", "Elevated latency"); }
    else if (maxLat >= tBlue) { color = "#38bdf8"; label = t("v78HeatNormal", "Normal"); }
    return { offline: false, isWireless, tBlue, tAmber, tOrange, maxLat, color, label };
  }

  function styleHeatLink(path, link, a, b, isSel, baseStyle, tp) {
    if (!heatLinesOn || isSel || !path) return;
    const hm = getHeatMeta(link, a, b);
    if (hm.offline) {
      path.setAttribute("stroke", "#ef4444");
      path.setAttribute("stroke-width", "2.6");
      path.setAttribute("stroke-dasharray", "6 4");
      path.setAttribute("stroke-opacity", "0.85");
      return;
    }
    if (hm.maxLat === null && !tp) return;  // nothing measured: the link keeps its own colour
    const mbps = tp ? (Number(tp.rxMbps || 0) + Number(tp.txMbps || 0)) : 0;
    // Scale stroke width smoothly with throughput (2.2px .. 6px)
    const baseW = Number(baseStyle?.width || 2.2);
    const heatW = mbps > 0 ? Math.min(6.2, Math.max(baseW + 0.6, 2.2 + Math.log10(mbps + 1) * 1.6)) : (hm.maxLat >= hm.tAmber ? baseW + 1.0 : baseW + 0.4);
    path.setAttribute("stroke", hm.color);
    path.setAttribute("stroke-width", heatW.toFixed(1));
    path.setAttribute("stroke-opacity", "0.95");
  }

  function bindLinkHoverTooltip(hitEl, link, a, b, baseStyle, tp) {
    if (!hitEl || !link) return;
    hitEl.addEventListener("mouseenter", (e) => {
      const tip = ensureHoverTip();
      const typeName = LINK_TYPE_NAMES[link.type] || link.type || "Link";
      const fromLbl = a?.label || link.from || "?";
      const toLbl = b?.label || link.to || "?";
      const swatch = (col, dashed) =>
        `<span style="display:inline-block;width:14px;height:0;border-top:2.5px ${dashed ? "dashed" : "solid"} ${col};vertical-align:middle;flex-shrink:0"></span>`;
      let rows = "";
      if (link._noTelemetry || ((link.type === "zigbee" || link.type === "matter") && getLinkLatencyMs(a, b) === null)) {
        const col = baseStyle?.color || (link.type === "matter" ? "#2dd4bf" : "#c084fc");
        rows += `<div style="display:flex;align-items:center;gap:6px;margin-top:5px;font-size:11px">${swatch(col, true)}<span style="color:var(--muted,#94a3b8)">${esc(t("v78ZigbeeNoData", "Zigbee / Matter — no live link data available"))}</span></div>`;
      } else if (heatLinesOn) {
        const hm = getHeatMeta(link, a, b);
        const latStr = hm.offline || hm.maxLat === null ? "" : ` (${hm.maxLat < 1 ? "<1" : Math.round(hm.maxLat)} ms)`;
        rows += `<div style="display:flex;align-items:center;gap:6px;margin-top:5px;font-size:11px">${swatch(hm.color, hm.offline || hm.isWireless)}<b style="color:${hm.color}">${esc(hm.label)}${esc(latStr)}</b></div>`;
        rows += `<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:5px;padding-top:4px;border-top:1px solid rgba(148,163,184,0.18);font-size:9.5px;color:var(--muted,#94a3b8)">` +
          `<span style="display:inline-flex;align-items:center;gap:3px"><span style="width:6px;height:6px;border-radius:50%;background:#22c55e"></span>&lt;${hm.tBlue}ms</span>` +
          `<span style="display:inline-flex;align-items:center;gap:3px"><span style="width:6px;height:6px;border-radius:50%;background:#38bdf8"></span>${hm.tBlue}–${hm.tAmber - 1}ms</span>` +
          `<span style="display:inline-flex;align-items:center;gap:3px"><span style="width:6px;height:6px;border-radius:50%;background:#f59e0b"></span>${hm.tAmber}–${hm.tOrange - 1}ms</span>` +
          `<span style="display:inline-flex;align-items:center;gap:3px"><span style="width:6px;height:6px;border-radius:50%;background:#f97316"></span>≥${hm.tOrange}ms</span>` +
          `<span style="display:inline-flex;align-items:center;gap:3px"><span style="width:6px;height:6px;border-radius:50%;background:#ef4444"></span>${esc(t("offlineWord", "Offline"))}</span>` +
          `</div>`;
      } else {
        const col = baseStyle?.color || "#64748b";
        const dashed = !link.confirmed || link.type === "wifi" || link.type === "zigbee";
        rows += `<div style="display:flex;align-items:center;gap:6px;margin-top:5px;font-size:11px">${swatch(col, dashed)}<span>${esc(typeName)}</span>${link.label ? `<span style="color:var(--muted,#94a3b8)">· ${esc(link.label)}</span>` : ""}</div>`;
      }
      if (tp) {
        const fmt = (v) => v >= 100 ? Math.round(v) : Number(v || 0).toFixed(1);
        rows += `<div style="margin-top:4px;font-size:10.5px;color:#38bdf8;font-family:ui-monospace,monospace">↓${fmt(tp.rxMbps)} ↑${fmt(tp.txMbps)} Mbps</div>`;
      }
      tip.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;font-weight:700;font-size:11.5px">
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(fromLbl)} → ${esc(toLbl)}</span>
          <small style="color:var(--muted,#94a3b8);font-weight:500;flex-shrink:0">${esc(typeName)}</small>
        </div>
        ${rows}
      `;
      tip.classList.add("show");
      positionHoverTip(e);
    });
    hitEl.addEventListener("mousemove", positionHoverTip);
    hitEl.addEventListener("mousedown", () => {
      if (hoverTipEl) hoverTipEl.classList.remove("show");
    });
    hitEl.addEventListener("mouseleave", () => {
      if (hoverTipEl) hoverTipEl.classList.remove("show");
    });
  }

  let hoverTipEl = null;
  function ensureHoverTip() {
    if (hoverTipEl) return hoverTipEl;
    ensureStyles();
    hoverTipEl = document.createElement("div");
    hoverTipEl.id = "v28-hover-tip";
    hoverTipEl.className = "v28-hover-tip";
    document.body.appendChild(hoverTipEl);
    return hoverTipEl;
  }

  function barRow(label, pct, unitVal) {
    const p = Math.max(0, Math.min(100, Number(pct) || 0));
    const col = p >= 85 ? "#ef4444" : p >= 65 ? "#f59e0b" : "#38bdf8";
    return `<div class="v28-bar-row"><span style="color:#94a3b8">${esc(label)}</span><div class="v28-bar-track"><div class="v28-bar-fill" style="width:${p.toFixed(0)}%;background:${col}"></div></div><span style="text-align:right;font-family:ui-monospace,monospace">${esc(unitVal)}</span></div>`;
  }

  function bindNodeHoverTooltip(g, node) {
    if (!g || !node) return;
    g.addEventListener("mouseenter", (e) => {
      const m = (node.metrics && typeof node.metrics === "object") ? node.metrics : {};
      const ip = (node.ips && node.ips[0]) || node.ip || "";
      const svcs = Array.isArray(node.services) ? node.services : [];
      const lat = getNodeLatencyMs(node);
      const dnsCli = getClientDnsStats(ip);
      const tip = ensureHoverTip();
      const cpu = m.cpuPct ?? m.cpu;
      const load1 = m.cpuLoad1;
      const ram = m.memPct ?? m.ramPct ?? m.memoryPct;
      const disk = m.diskPct ?? m.disk;
      const temp = m.tempC ?? m.temperatureC;

      const ico = (name) => (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(name, 12, false) : "");
      const metaParts = [node.room, node.vendor || node.category, node.mac].filter(Boolean);
      let rows = metaParts.length ? `<div style="color:var(--muted,#94a3b8);font-size:10.5px;margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(metaParts.slice(0, 2).join(" · "))}</div>` : "";
      if (lat !== undefined && lat !== null) {
        const lCol = Number(lat) >= 80 ? "#f87171" : Number(lat) >= 25 ? "#fbbf24" : "#34d399";
        rows += `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:4px;font-size:11px"><span style="color:var(--muted,#94a3b8);display:inline-flex;align-items:center">${ico("wifi")}${esc(t("v30BtnPing", "Ping"))}</span><b style="color:${lCol}">${Number(lat).toFixed(1)} ms</b></div>`;
      }
      if (svcs.length) {
        const upCnt = svcs.filter((s) => s && (s.ok || s.up)).length;
        rows += `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:3px;font-size:11px"><span style="color:var(--muted,#94a3b8);display:inline-flex;align-items:center">${ico("services")}${esc(t("tabServices", "Services"))}</span><b style="color:${upCnt === svcs.length ? "#34d399" : "#fbbf24"}">${upCnt}/${svcs.length}</b></div>`;
      }
      if (cpu !== undefined && cpu !== null) rows += barRow("CPU", cpu, `${Math.round(cpu)}%`);
      else if (load1 !== undefined && load1 !== null) rows += `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:3px;font-size:11px"><span style="color:var(--muted,#94a3b8);display:inline-flex;align-items:center">${ico("cpu")}${esc(t("v56LoadLbl", "Load"))}</span><b>${Number(load1).toFixed(2)}</b></div>`;
      if (ram !== undefined && ram !== null) rows += barRow(t("v56RamLbl", "RAM"), ram, `${Math.round(ram)}%`);
      if (disk !== undefined && disk !== null) rows += barRow("Disk", disk, `${Math.round(disk)}%`);
      if (temp !== undefined && temp !== null) rows += barRow("Temp", Math.min(100, Number(temp)), `${Math.round(temp)}°C`);
      if (dnsCli) {
        rows += `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:4px;font-size:11px"><span style="color:var(--muted,#94a3b8);display:inline-flex;align-items:center">${ico("shield")}DNS</span><b>${Number(dnsCli.queries).toLocaleString()} q</b></div>`;
      }
      rows += window.LanMapPrusa?.hoverHtml?.(node) || "";
      const dotCol = node.online === false ? "#ef4444" : "#22c55e";
      tip.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;font-weight:700">
          <span style="display:inline-flex;align-items:center;gap:6px"><span style="width:8px;height:8px;border-radius:50%;background:${dotCol};flex-shrink:0"></span>${esc(node.label || node.id)}</span>
          ${ip ? `<small style="color:var(--muted,#94a3b8);font-family:ui-monospace,monospace;font-weight:500">${esc(ip)}</small>` : ""}
        </div>
        ${rows}
      `;
      tip.classList.add("show");
      positionHoverTip(e);
    });
    g.addEventListener("mousemove", positionHoverTip);
    g.addEventListener("mousedown", () => {
      if (hoverTipEl) hoverTipEl.classList.remove("show");
    });
    g.addEventListener("mouseleave", () => {
      if (hoverTipEl) hoverTipEl.classList.remove("show");
    });
  }

  function positionHoverTip(e) {
    if (!hoverTipEl || !hoverTipEl.classList.contains("show")) return;
    const pad = 14;
    let left = e.clientX + pad;
    let top = e.clientY + pad;
    const rect = hoverTipEl.getBoundingClientRect();
    if (left + rect.width > window.innerWidth - 8) left = Math.max(8, e.clientX - rect.width - pad);
    if (top + rect.height > window.innerHeight - 8) top = Math.max(8, e.clientY - rect.height - pad);
    hoverTipEl.style.left = `${left}px`;
    hoverTipEl.style.top = `${top}px`;
  }

  function refreshLanguage() {
    document.getElementById("settings-dnsblocker-card")?.remove();
    document.getElementById("v28-dnsblocker-card")?.remove();
    document.getElementById("v28-incidents-card")?.remove();
    document.getElementById("v28-whatsnew-btn")?.remove();
    document.getElementById("v28-backup-retention-row")?.remove();
    mountDnsBlockerSettings();
    mountDnsBlockerStatsCard();
    renderDnsBlockerStats();
    mountIncidentsCard();
    renderIncidents();
    enhanceUpdateCardWithChangelog();
    mountBackupRetentionControl();
    initHeatLinesToggle();
  }

  function bindInspectorRmm(inspBody, node) {
    if (!inspBody || !node || !node.id) return;
    const slot = document.createElement("div");
    slot.id = "v78-insp-rmm-card";
    inspBody.appendChild(slot);
    const load = () => {
      const now = Date.now();
      const cache = window._lannocTopoLinksCache;
      if (cache && (now - cache.ts) < 15000) return Promise.resolve(cache.data);
      return fetchJson("/api/v56/rmm-agent/topology-links").then((d) => {
        window._lannocTopoLinksCache = { ts: Date.now(), data: d };
        return d;
      });
    };
    load().then((d) => {
      if (!slot.isConnected || !d) return;
      const linked = (d.linked || {})[node.id];
      const sug = !linked ? (d.suggestions || []).find((s) => s.node_id === node.id) : null;
      if (!linked && !sug) return;
      const s = linked || sug.summary || {};
      const eol = s.os_eol || {};
      const eolBadge = eol.status === "eol"
        ? `<span class="badge" style="background:rgba(239,68,68,.18);color:#f87171">EOL (${esc(eol.eol_date)})</span>`
        : (eol.status === "soon" ? `<span class="badge" style="background:rgba(245,158,11,.18);color:#fbbf24">EOL ${esc(eol.eol_date)}</span>` : "");
      slot.innerHTML = `
        <div class="field" style="margin-top:8px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:4px">
            <strong style="font-size:11.5px">${esc(t("v78InspRmmTitle", "RMM Endpoint"))}</strong>
            <span class="badge" style="font-size:10px;color:${s.online ? "#34d399" : "#f87171"}">● ${esc(s.online ? t("v56OnlineLbl", "Online") : t("v56OfflineLbl", "Offline"))}</span>
          </div>
          <div style="font-size:11px;color:var(--muted,#94a3b8);display:flex;flex-wrap:wrap;gap:6px;margin-bottom:6px">
            ${s.cpu_pct != null ? `<span>CPU <b>${Math.round(Number(s.cpu_pct))}%</b></span>` : ""}
            ${s.mem_pct != null ? `<span>RAM <b>${Math.round(Number(s.mem_pct))}%</b></span>` : ""}
            ${s.updates_count ? `<span style="color:#fbbf24">${esc(t("v56RmmPatches", "Pending Updates"))}: <b>${Number(s.updates_count)}</b></span>` : ""}
            ${s.reboot_required ? `<span style="color:#f87171">${esc(t("v69RebootPending", "Reboot pending"))}</span>` : ""}
            ${s.warranty_end_date ? `<span>${esc(t("v77Warranty", "Warranty"))}: ${esc(s.warranty_end_date)}</span>` : ""}
            ${eolBadge}
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${sug ? `<button type="button" class="btn xs primary" id="v78-insp-rmm-link">${esc(t("v78AutoLinkOneBtn", "Link"))} (${esc(sug.match_reason)})</button>` : ""}
            <button type="button" class="btn xs" id="v78-insp-rmm-open">${esc(t("v78InspRmmOpenBtn", "Open in RMM →"))}</button>
          </div>
        </div>`;
      slot.querySelector("#v78-insp-rmm-link")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/topology-links/confirm", {
            method: "POST", headers: adminHeaders(),
            body: JSON.stringify({ links: [{ agent_id: sug.agent_id, node_id: sug.node_id, node_label: sug.node_label }] }),
          });
          window._lannocTopoLinksCache = null;
          slot.remove();
          bindInspectorRmm(inspBody, node);
        } catch (e) { window.LanMapUI?.toast?.(e.message, "err"); }
      });
      slot.querySelector("#v78-insp-rmm-open")?.addEventListener("click", () => {
        try { localStorage.setItem("lanmap_rmm_open_agent_v1", s.agent_id || ""); } catch (_) {}
        document.getElementById("tab-rmm")?.click();
      });
    }).catch(() => {});
  }

  window.LanMapV28 = {
    refreshLanguage,
    getClientDnsStats,
    openChangelogModal,
    loadDnsBlockerStats,
    loadIncidents,
    styleHeatLink,
    getHeatLinkSuffix,
    bindNodeHoverTooltip,
    bindLinkHoverTooltip,
    bindInspectorRmm,
  };

  function boot() {
    ensureStyles();
    initHeatLinesToggle();
    mountDnsBlockerSettings();
    mountDnsBlockerStatsCard();
    mountIncidentsCard();
    mountBackupRetentionControl();
    setTimeout(enhanceUpdateCardWithChangelog, 400);
    loadDnsBlockerStats(false);
    loadIncidents();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  } else {
    setTimeout(boot, 220);
  }
})();;

/* ═══ formerly lannoc-v40.js ═══ */
/* Z9 Control Center v4.0 — Smart Network Health Advisor & Attack Surface Grade,
 * Executive NOC Report, UPS/Power Outage Simulator, Split-DNS Studio,
 * Visual CIDR/VLAN Planner, Planned Maintenance Windows, MSP Asset Register,
 * and Self-Healing Automation Rules.
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function ensureCardVisibility(card) {
    if (!card) return;
    let cur = "hub";
    try { cur = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    if (cur !== "all" && cur !== card.dataset.v26Cat) card.classList.add("hidden");
  }

  let _advData = null;
  let _maintList = [];
  let _assetsData = null;
  let _healRules = [];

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

  // ── 1, 3, 5, 6. Smart Health Advisor + Attack Surface + Exec Report + Power Sim (Audit) ─
  function renderAdvisorCard(d) {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v40-advisor-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v40-advisor-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const score = d?.score ?? 100;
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
    card.querySelector("#v40-power-sim-btn")?.addEventListener("click", openPowerSimModal);
    card.querySelector("#v40-open-rep-center")?.addEventListener("click", () => {
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        window._openSettingsCategory?.("backups");
        setTimeout(() => document.getElementById("v43-report-center")?.scrollIntoView({ behavior: "smooth", block: "center" }), 180);
      }, 80);
    });
    card.querySelectorAll(".v40-jump").forEach((b) => {
      b.addEventListener("click", () => {
        document.getElementById("tab-map")?.click();
        setTimeout(() => { window.selectNodeById?.(b.dataset.nid) || window.LanMapApp?.focusNode?.(b.dataset.nid); }, 80);
      });
    });
  }

  async function openPowerSimModal() {
    let modal = document.getElementById("v40-power-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v40-power-modal";
      modal.className = "modal-backdrop";
      document.body.appendChild(modal);
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("open"); });
    }
    const runSim = async (wh) => {
      const d = await fetchJson(`/api/v40/power-sim?wh=${encodeURIComponent(wh)}`);
      modal.innerHTML = `
        <div class="modal-card" style="max-width:520px;width:94%">
          <div class="modal-head">
            <h3>⚡ ${esc(t("v40PowerSimTitle", "UPS / Power Outage Simulator"))}</h3>
            <button type="button" class="btn xs" id="v40-pm-close">✕</button>
          </div>
          <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
            <div class="v24-row">
              <span class="hint">${esc(t("v40UpsCapLbl", "UPS Battery Capacity (Wh):"))}</span>
              <input id="v40-pm-wh" type="number" min="50" max="20000" value="${esc(d.batteryWh)}" style="width:95px" />
              <button type="button" class="btn xs primary" id="v40-pm-run">⚡ ${esc(t("v40PowerSimRun", "Simulate"))}</button>
            </div>
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;text-align:center">
              <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))"><div class="hint">${esc(t("v40UpsLoadLbl", "UPS Load"))}</div><b>${d.protectedLoadW} W</b></div>
              <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))"><div class="hint">${esc(t("v40UpsRtLbl", "Est. Runtime"))}</div><b style="color:#22c55e">${d.estRuntimeMin} min</b></div>
              <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))"><div class="hint">${esc(t("v40UpsSurvLbl", "Survives / Dark"))}</div><b>${d.protectedCount} / ${d.unprotectedCount}</b></div>
            </div>
            <div class="hint">🟢 <b>${esc(t("v40UpsStaysOn", "Stays Online (UPS)"))}:</b> ${(d.protected || []).slice(0, 12).map((x) => `${esc(x.label)} (${x.estimated ? "~" : ""}${x.watts}W)`).join(", ") || "—"}</div>
            <div class="hint">⚫ <b>${esc(t("v40UpsGoesDark", "Goes Dark"))}:</b> ${(d.unprotected || []).slice(0, 12).map((x) => esc(x.label)).join(", ") || "—"}</div>
            ${[...(d.protected || []), ...(d.unprotected || [])].some((x) => x.estimated) ? `<div class="hint">~ ${esc(t("v40PowerEstimated", "Estimated: set the watts of this device in the Rack Designer."))}</div>` : ""}
          </div>
        </div>
      `;
      modal.querySelector("#v40-pm-close")?.addEventListener("click", () => modal.classList.remove("open"));
      modal.querySelector("#v40-pm-run")?.addEventListener("click", () => runSim(Number(modal.querySelector("#v40-pm-wh")?.value || 450)));
      modal.classList.add("open");
    };
    try { await runSim(450); } catch (_) {}
  }

  // ── 7. Split-DNS & Resolver Diagnostics Studio (Stats Card) ───────────────
  function mountDnsStudioCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v40-dns-studio-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v40-dns-studio-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🔎 ${esc(t("v40DnsTitle", "Split-DNS & Resolver Diagnostics"))}</h3>
      </div>
      <div class="v24-row">
        <input id="v40-dns-dom" type="text" placeholder="example.com or internal.lan" style="flex:1;min-width:160px" />
        <button type="button" class="btn xs primary" id="v40-dns-go">🔎 ${esc(t("v40DnsCheckBtn", "Compare"))}</button>
      </div>
      <div id="v40-dns-out" class="hint" style="margin-top:6px">${esc(t("v40DnsHint", "Compare Local DNS vs. 1.1.1.1 & 8.8.8.8 side-by-side to spot split-DNS or ad-blocker sinkholes."))}</div>
    `;
    const run = async () => {
      const dom = card.querySelector("#v40-dns-dom")?.value?.trim();
      const out = card.querySelector("#v40-dns-out");
      if (!dom || !out) return;
      out.textContent = t("v24Loading", "Loading…");
      try {
        const r = await fetchJson("/api/v40/dns-studio", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ domain: dom }) });
        const tags = [];
        const none = (resolver) => ((r.answered || []).includes(resolver) ? "NXDOMAIN" : t("v88ProbeNoAnswer", "no answer"));
        if (r.sinkholed) tags.push(`<span class="badge warn">🛡️ ${esc(t("v40DnsSinkholed", "Blocked by the local DNS"))}</span>`);
        if (r.splitDns) tags.push(`<span class="badge ok">🔀 ${esc(t("v40DnsSplit", "Split DNS"))}</span>`);
        out.innerHTML = `
          <div style="margin-bottom:4px">${tags.join(" ")}</div>
          <div style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
            <div><b>Local:</b> <code>${esc((r.local || []).join(", ") || "NXDOMAIN")}</code></div>
            <div><b>1.1.1.1:</b> <code>${esc((r.cloudflare || []).join(", ") || none("1.1.1.1"))}</code></div>
            <div><b>8.8.8.8:</b> <code>${esc((r.google || []).join(", ") || none("8.8.8.8"))}</code></div>
          </div>
        `;
      } catch (e) {
        out.textContent = "❌ " + trMsg(e.message);
      }
    };
    card.querySelector("#v40-dns-go")?.addEventListener("click", run);
    card.querySelector("#v40-dns-dom")?.addEventListener("keydown", (e) => { if (e.key === "Enter") run(); });
  }

  // ── 2. Visual CIDR / VLAN Subnet Planner (IPAM Tab) ───────────────────────
  function mountCidrPlannerCard() {
    const view = document.getElementById("ipam-view");
    if (!view) return;
    let card = document.getElementById("v40-cidr-planner-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v40-cidr-planner-card";
      card.className = "settings-card";
      card.style.cssText = "max-width:1240px;margin:14px auto 0;box-sizing:border-box";
      view.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📐 ${esc(t("v40CidrTitle", "Visual CIDR / VLAN Subnet Planner"))}</h2>
      </div>
      <div class="v24-row">
        <input id="v40-cidr-net" type="text" placeholder="10.10.0.0/22" value="10.10.0.0/22" style="width:160px" />
        <select id="v40-cidr-pfx" style="width:110px">
          <option value="24" selected>/24 (254)</option>
          <option value="25">/25 (126)</option>
          <option value="26">/26 (62)</option>
          <option value="27">/27 (30)</option>
          <option value="28">/28 (14)</option>
        </select>
        <button type="button" class="btn xs primary" id="v40-cidr-go">📐 ${esc(t("v40CidrSplitBtn", "Split Subnets"))}</button>
      </div>
      <div id="v40-cidr-out" class="hint" style="margin-top:8px"></div>
    `;
    card.querySelector("#v40-cidr-go")?.addEventListener("click", async () => {
      const out = card.querySelector("#v40-cidr-out");
      if (!out) return;
      out.textContent = t("v24Loading", "Loading…");
      try {
        const r = await fetchJson("/api/v40/cidr/plan", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            supernet: card.querySelector("#v40-cidr-net")?.value?.trim() || "10.10.0.0/22",
            newPrefix: Number(card.querySelector("#v40-cidr-pfx")?.value || 24),
          }),
        });
        const rows = (r.subnets || []).map((s) =>
          `<tr><td>VLAN ${s.vlanSuggest}</td><td><code>${esc(s.cidr)}</code></td><td><code>${esc(s.gateway)}</code></td><td><code>${esc(s.dhcpRange)}</code></td><td>${s.usable}</td></tr>`
        ).join("");
        out.innerHTML = `<table class="v24-table"><thead><tr><th>VLAN</th><th>CIDR</th><th>${esc(t("gatewayWord", "Gateway"))}</th><th>${esc(t("dhcpPoolLabel", "DHCP Pool"))}</th><th>${esc(t("hostsWord", "hosts"))}</th></tr></thead><tbody>${rows}</tbody></table>`;
      } catch (e) {
        out.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 4. Planned Maintenance Windows Card (Backups / Alerts Bubble) ─────────
  function mountMaintenanceCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v40-maint-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v40-maint-card";
      card.dataset.v26Cat = "backups";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const rows = (_maintList || []).map((w) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span><b>${esc(w.target)}</b> · ${esc(w.reason)} <span class="hint">(${esc(w.start ? w.start.replace("T", " ") : t("v40MaintNow", "now"))} → ${esc(w.end ? w.end.replace("T", " ") : t("v40MaintOpen", "open"))})</span>${w.active ? ` <span class="badge ok">${esc(t("v40MaintRunning", "running"))}</span>` : ""}</span>
        <button type="button" class="btn xs danger v40-m-del" data-id="${esc(w.id)}" aria-label="${esc(t("v40MaintDel", "Delete window"))}" title="${esc(t("v40MaintDel", "Delete window"))}">✕</button>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🗓️ ${esc(t("v40MaintTitle", "Planned Maintenance Windows"))}</h2>
          <span class="badge ${_maintList.length ? "ok" : ""}">${_maintList.length} ${esc(t("v40MaintActiveLbl", "scheduled"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v40-m-add">＋ ${esc(t("v40MaintAddBtn", "Schedule"))}</button>
      </div>
      <p class="hint">${esc(t("v40MaintHint", "Schedule maintenance for a device or room (its name, IP or room name). While a window runs, that device's outage alerts are muted. The time still counts toward SLA uptime."))}</p>
      <div class="v24-row">
        <input id="v40-m-tgt" type="text" placeholder="${esc(t("v40MaintTgtPh", "Device or Room name"))}" style="flex:1;min-width:140px" />
        <input id="v40-m-rsn" type="text" placeholder="${esc(t("v40MaintRsnPh", "Reason (e.g. Firmware upgrade)"))}" style="flex:1.2;min-width:160px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v40-m-start" type="datetime-local" style="flex:1" />
        <input id="v40-m-end" type="datetime-local" style="flex:1" />
      </div>
      <div id="v40-m-msg" class="hint" style="font-size:12px;margin-top:4px"></div>
      ${rows ? `<div style="margin-top:8px;display:flex;flex-direction:column;gap:4px">${rows}</div>` : ""}
    `;
    const showErr = (e) => { const m = card.querySelector("#v40-m-msg"); if (m) m.textContent = "❌ " + trMsg(e.message); };
    card.querySelector("#v40-m-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v40/maintenance", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            target: card.querySelector("#v40-m-tgt")?.value?.trim() || "",
            reason: card.querySelector("#v40-m-rsn")?.value?.trim() || "Planned maintenance",
            start: card.querySelector("#v40-m-start")?.value || "",
            end: card.querySelector("#v40-m-end")?.value || "",
          }),
        });
        _maintList = res.windows || [];
        mountMaintenanceCard();
      } catch (e) { showErr(e); }
    });
    card.querySelectorAll(".v40-m-del").forEach((b) => {
      b.addEventListener("click", async () => {
        try {
          const res = await fetchJson("/api/v40/maintenance/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
          _maintList = res.windows || [];
          mountMaintenanceCard();
        } catch (e) { showErr(e); }
      });
    });
  }

  // ── 8. MSP Hardware Asset Register Card (Servers Bubble) ──────────────────
  function mountAssetsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v40-assets-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v40-assets-card";
      card.dataset.v26Cat = "rmm";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const list = _assetsData?.assets || [];
    const totalCost = _assetsData?.totalCost || 0;
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>📋 ${esc(t("v40AssetsTitle", "MSP Hardware Asset Register"))}</h2>
          <span class="badge ${totalCost > 0 ? "ok" : ""}">€${totalCost.toFixed(0)}</span>
        </div>
        <div style="display:flex;gap:6px">
          <a href="/api/v40/assets.csv" class="btn xs" style="text-decoration:none">⬇ CSV</a>
          <button type="button" class="btn xs primary" id="v40-as-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v40AssetsHint", "Track serial numbers, purchase dates, warranty end dates, and replacement cost per device with 1-click CSV export."))}</p>
      <div class="v24-row">
        <select id="v40-as-node" style="flex:1.2;min-width:160px">
          ${list.map((a) => `<option value="${esc(a.id)}">${esc(a.label)}${a.serial ? ` (${esc(a.serial)})` : ""}</option>`).join("")}
        </select>
        <input id="v40-as-ser" type="text" placeholder="${esc(t("v40AssetsSerPh", "Serial Number"))}" style="flex:1;min-width:130px" />
        <input id="v40-as-cost" type="number" min="0" step="1" placeholder="EUR" style="width:88px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v40-as-pdate" type="date" title="${esc(t("v40AssetsBought", "Purchase date"))}" style="flex:1" />
        <input id="v40-as-wdate" type="date" title="${esc(t("v40AssetsWarranty", "Warranty ends"))}" style="flex:1" />
      </div>
      <div class="hint" id="v40-as-msg" style="margin-top:6px"></div>
    `;
    const fillSelected = () => {
      const nid = card.querySelector("#v40-as-node")?.value;
      const a = list.find((x) => x.id === nid);
      if (!a) return;
      card.querySelector("#v40-as-ser").value = a.serial || "";
      card.querySelector("#v40-as-cost").value = a.cost || "";
      card.querySelector("#v40-as-pdate").value = a.purchaseDate || "";
      card.querySelector("#v40-as-wdate").value = a.warrantyEnd || "";
    };
    card.querySelector("#v40-as-node")?.addEventListener("change", fillSelected);
    fillSelected();
    card.querySelector("#v40-as-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v40-as-msg");
      try {
        await fetchJson("/api/v40/assets/save", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            nodeId: card.querySelector("#v40-as-node")?.value,
            serial: card.querySelector("#v40-as-ser")?.value?.trim() || "",
            cost: Number(card.querySelector("#v40-as-cost")?.value || 0),
            purchaseDate: card.querySelector("#v40-as-pdate")?.value || "",
            warrantyEnd: card.querySelector("#v40-as-wdate")?.value || "",
          }),
        });
        _assetsData = await fetchJson("/api/v40/assets");
        mountAssetsCard();
        const m2 = document.querySelector("#settings-v40-assets-card #v40-as-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 9. Self-Healing Automation Rules Card (Automation Bubble) ─────────────
  function mountSelfHealCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v40-selfheal-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v40-selfheal-card";
      card.dataset.v26Cat = "automation";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const activeCnt = (_healRules || []).filter((r) => r.enabled).length;
    const rows = (_healRules || []).map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span>${esc(t("v40HealRule", "{device} offline for more than {n} min")).replace("{device}", () => `<b>${esc(r.target)}</b>`).replace("{n}", () => esc(r.offlineMin))} → <code>${esc(r.action)}</code> ${esc(r.actionTarget || "")}${r.lastRun ? ` <span class="hint">(${esc((window.LanMapI18n?.formatTs?.(r.lastRun) ?? r.lastRun.slice(0, 16).replace("T", " ")))})</span>` : ""}</span>
        <span style="display:flex;gap:4px">
          <button type="button" class="btn xs v40-sh-run" data-id="${esc(r.id)}" title="${esc(t("v56RmmRunNowBtn", "Run Now"))}">▶</button>
          <button type="button" class="btn xs danger v40-sh-del" data-id="${esc(r.id)}">✕</button>
        </span>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🤖 ${esc(t("v40HealTitle", "Self-Healing Automation Rules"))}</h2>
          <span class="badge ${activeCnt > 0 ? "ok" : ""}">${activeCnt} ${esc(t("v37TotpOn", "Enabled"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v40-sh-add">＋ ${esc(t("v40HealAddBtn", "Add Rule"))}</button>
      </div>
      <p class="hint">${esc(t("v40HealHint", "Automatically recover offline devices via Ansible Playbook, Semaphore/AWX template, Smart Plug power-cycle, Docker restart, Proxmox VM reboot, or routed alert."))}</p>
      <div class="v24-row">
        <input id="v40-sh-tgt" type="text" placeholder="${esc(t("v40HealTgtPh", "Monitored device (e.g. Fiber ONT)"))}" style="flex:1.1;min-width:150px" />
        <input id="v40-sh-min" type="number" min="1" max="120" value="2" title="${esc(t("v40HealMinutes", "Minutes offline"))}" style="width:66px" />
        <select id="v40-sh-act" style="width:195px">
          <option value="ansible_playbook">📜 Ansible Playbook</option>
          <option value="ansible_semaphore">🚀 Semaphore / AWX Template</option>
          <option value="power_cycle">🔌 Smart Plug Cycle</option>
          <option value="docker_restart">🐳 Docker Restart</option>
          <option value="proxmox_reboot">🖥️ Proxmox Reboot</option>
          <option value="alert">📣 Routed Alert</option>
        </select>
        <input id="v40-sh-atgt" type="text" placeholder="${esc(t("v40HealActTgtPh", "Playbook.yml / Template ID / Plug / Container"))}" style="flex:1;min-width:150px" />
      </div>
      ${rows ? `<div style="margin-top:8px;display:flex;flex-direction:column;gap:4px">${rows}</div>` : ""}
      <div class="hint" id="v40-sh-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v40-sh-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v40/self-heal", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            target: card.querySelector("#v40-sh-tgt")?.value?.trim() || "",
            offlineMin: Number(card.querySelector("#v40-sh-min")?.value || 2),
            action: card.querySelector("#v40-sh-act")?.value || "ansible_playbook",
            actionTarget: card.querySelector("#v40-sh-atgt")?.value?.trim() || "",
          }),
        });
        _healRules = res.rules || [];
        mountSelfHealCard();
      } catch (e) {
        const m = card.querySelector("#v40-sh-msg");
        if (m) m.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelectorAll(".v40-sh-run").forEach((b) => {
      b.addEventListener("click", async () => {
        const m = card.querySelector("#v40-sh-msg");
        if (m) m.textContent = t("v24Loading", "Loading…");
        try {
          const res = await window.LanMapCore.sendUnlessLocked((extra) => window.LanMapCore.postJson("/api/v40/self-heal/run", { id: b.dataset.id, ...extra }, adminHeaders()));
          if (!res) { if (m) m.textContent = ""; return; }
          _healRules = res.rules || _healRules;
          mountSelfHealCard();
          const m2 = document.querySelector("#settings-v40-selfheal-card #v40-sh-msg");
          if (m2) m2.textContent = (res.ok ? "✅ " : "❌ ") + (res.message || "");
        } catch (e) {
          if (m) m.textContent = "❌ " + trMsg(e.message);
        }
      });
    });
    card.querySelectorAll(".v40-sh-del").forEach((b) => {
      b.addEventListener("click", async () => {
        const res = await fetchJson("/api/v40/self-heal/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
        _healRules = res.rules || [];
        mountSelfHealCard();
      });
    });
  }

  async function refreshAdvisor() {
    try {
      _advData = await fetchJson("/api/v40/advisor");
      renderAdvisorCard(_advData);
    } catch (_) {}
  }

  async function loadSettingsCards() {
    try {
      const [m, a, h] = await Promise.all([
        fetchJson("/api/v40/maintenance"),
        fetchJson("/api/v40/assets"),
        fetchJson("/api/v40/self-heal"),
      ]);
      _maintList = m.windows || [];
      _assetsData = a || {};
      _healRules = h.rules || [];
      mountMaintenanceCard();
      mountAssetsCard();
      mountSelfHealCard();
    } catch (_) {}
  }

  function refreshLanguage() {
    if (_advData) renderAdvisorCard(_advData);
    mountDnsStudioCard();
    mountCidrPlannerCard();
    mountMaintenanceCard();
    mountAssetsCard();
    mountSelfHealCard();
  }

  window.LanMapV40 = { refreshLanguage, refreshAdvisor, openPowerSimModal };

  function boot() {
    refreshAdvisor();
    mountDnsStudioCard();
    loadSettingsCards();
    document.getElementById("tab-stats")?.addEventListener("click", () => { refreshAdvisor(); mountDnsStudioCard(); });
    document.getElementById("tab-ipam")?.addEventListener("click", mountCidrPlannerCard);
    document.getElementById("tab-settings")?.addEventListener("click", loadSettingsCards);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();;

/* ═══ formerly lannoc-v49.js ═══ */
/* Z9 Control Center v4.9 — Phase 8 Spectrum, Presence, Energy, Crypto, CMDB, Post-Mortem & Audio Intelligence:
 * 1. Wi-Fi Channel Congestion & Neighbor AP Radar (Stats / Tools)
 * 2. Family / Presence & Screen-Time Dashboard (Tools / Stats)
 * 3. Real-Time Electricity Spot-Price Rack Cost Tracker (Stats)
 * 4. SSL/TLS & SSH Weak-Cipher / Expired-Key Scanner (Audit)
 * 5. NetBox / Snipe-IT Two-Way CMDB Sync (Settings → MSP & RMM)
 * 6. Automated Incident Post-Mortem Generator (Audit & Tools)
 * 7. NOC Audio / Voice Alerts & Wallboard Kiosk Chimes (Settings → Alerts & Wallboard)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function ensureCard(gridId, cardId) {
    const grid = document.getElementById(gridId);
    if (!grid) return null;
    let card = document.getElementById(cardId);
    if (!card) {
      card = document.createElement("div");
      card.id = cardId;
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    return card;
  }

  // ── 7. Web Audio API Synthesized Chimes + TTS Voice Alerts ────────────────

  let _audioCfg = null;

  function isQuietNow(cfg) {
    if (!cfg || !cfg.quietStart || !cfg.quietEnd) return false;
    const now = new Date();
    const cur = now.getHours() * 60 + now.getMinutes();
    const [sh, sm] = String(cfg.quietStart).split(":").map(Number);
    const [eh, em] = String(cfg.quietEnd).split(":").map(Number);
    const s = (sh || 0) * 60 + (sm || 0);
    const e = (eh || 0) * 60 + (em || 0);
    return s <= e ? (cur >= s && cur < e) : (cur >= s || cur < e);
  }

  const onWallboard = () => document.body.classList.contains("wallboard-mode") || document.body.classList.contains("ln-wallboard-active");
  const isMuted = (cfg) => !cfg.enabled || isQuietNow(cfg) || (cfg.wallboardOnly && !onWallboard());
  const volumeOf = (cfg) => Math.max(0, Math.min(1, Number(cfg.volume ?? 0.6)));

  function playChime(kind = "alert", force = false) {
    const cfg = _audioCfg || {};
    if (!force && (isMuted(cfg) || !cfg.chimesEnabled)) return;
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      const ctx = new AC();
      const gain = ctx.createGain();
      gain.gain.value = volumeOf(cfg) * 0.25;
      gain.connect(ctx.destination);
      const seq = kind === "critical" ? [880, 660, 880] : (kind === "recovery" ? [523, 659, 784] : [660, 880]);
      seq.forEach((freq, i) => {
        const osc = ctx.createOscillator();
        osc.type = kind === "critical" ? "sawtooth" : "sine";
        osc.frequency.value = freq;
        osc.connect(gain);
        const t0 = ctx.currentTime + i * 0.16;
        osc.start(t0);
        osc.stop(t0 + 0.14);
      });
    } catch (_) {}
  }

  function speakAlert(text, force = false) {
    const cfg = _audioCfg || {};
    if (!force && (isMuted(cfg) || !cfg.ttsEnabled)) return;
    try {
      if (!("speechSynthesis" in window)) return;
      const u = new SpeechSynthesisUtterance(String(text || "Z9 Control Center alert"));
      u.volume = volumeOf(cfg);
      u.lang = document.documentElement.lang || "en";
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(u);
    } catch (_) {}
  }

  // Outages and recoveries: the server lists the newest ones, and whatever was not there last time makes a sound.
  let _heard = null;

  async function listenForAlerts() {
    const cfg = _audioCfg;
    if (!cfg?.enabled || (!cfg.chimesEnabled && !cfg.ttsEnabled)) { _heard = null; return; }
    let events;
    try { events = (await fetchJson("/api/v49/audio/events")).events || []; } catch (_) { return; }
    const id = (e) => [e.ts, e.kind, e.nodeId, e.detail].join("|");
    const fresh = _heard ? events.filter((e) => !_heard.has(id(e))) : [];
    _heard = new Set(events.map(id));
    if (!fresh.length) return;
    const flows = fresh.filter((e) => e.kind === "flow");  // an Audio block: detail is its chime, label what it says
    const bad = fresh.filter((e) => e.kind !== "online" && e.kind !== "flow");
    playChime(bad.length ? "critical" : (flows.length ? flows[0].detail || "alert" : "recovery"));
    speakAlert((bad.length || flows.length ? [...bad, ...flows] : fresh).slice(0, 3).map((e) => (
      e.kind === "flow" ? e.label : (e.kind === "service_down" || e.kind === "service_up") ? `${e.label}: ${e.detail}`
        : (e.kind === "online" ? t("v49AudioSayUp", "{device} is back online") : t("v49AudioSayDown", "{device} is offline")).replace("{device}", () => e.label)
    )).join(". "));
  }

  // ── 1. Wi-Fi Channel Congestion & Neighbor AP Radar (Stats) ───────────────

  let _wifiRadarBand = "24";

  async function mountWifiRadarCard() {
    const card = ensureCard("stats-grid", "v49-wifi-radar-card");
    if (!card) return;
    let d = { aps: [], channels24: [], channels5: [], bestChannel24: null, bestChannel5: null, apCount: 0, source: "" };
    try { d = await fetchJson("/api/v49/wifi-radar"); } catch (_) {}

    const bandOf = (a) => ({ "6 GHz": "6", "5 GHz": "5", "2.4 GHz": "24" }[a.band] || (Number(a.channel || 0) > 14 ? "5" : "24"));
    const has6 = (d.aps || []).some((a) => bandOf(a) === "6");  // no bars for it: the server gives no load per channel
    const renderRadar = () => {
      const band = _wifiRadarBand === "6" && !has6 ? "24" : _wifiRadarBand;
      const chList = (band === "5" ? d.channels5 : band === "24" ? d.channels24 : []) || [];
      const bestCh = band === "5" ? d.bestChannel5 : d.bestChannel24;
      const maxScore = Math.max(100, ...chList.map((c) => Number(c.score || 0)));
      const bars = chList.map((c) => {
        const pct = Math.min(100, Math.round((Number(c.score || 0) / maxScore) * 100));
        const col = c.ch === bestCh ? "#22c55e" : (pct > 65 ? "#ef4444" : (pct > 30 ? "#f59e0b" : "#38bdf8"));
        return `<div style="flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;gap:2px" title="Ch ${c.ch}: ${c.score}">
          <div style="width:100%;height:48px;display:flex;align-items:flex-end;background:rgba(148,163,184,.1);border-radius:4px;overflow:hidden">
            <div style="width:100%;height:${Math.max(4, pct)}%;background:${col}"></div>
          </div>
          <span style="font-size:${band === "5" ? "8px" : "9.5px"};color:${c.ch === bestCh ? "#22c55e;font-weight:700" : "var(--muted)"}">${c.ch}</span>
        </div>`;
      }).join("");
      const bandAps = (d.aps || []).filter((a) => bandOf(a) === band);
      const apRows = bandAps.slice(0, 12).map((a) => `
        <div style="display:flex;justify-content:space-between;gap:6px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11px">
          <span><b>${esc(a.ssid)}</b> <span class="hint">(${esc(a.band)} · Ch ${a.channel})</span></span>
          <span class="badge">${a.signalPct == null ? "—" : `${a.signalPct}%`}</span>
        </div>
      `).join("");
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>📡 ${esc(t("v49WifiTitle", "Wi-Fi Channel Congestion Radar"))}</h3>
          <button type="button" class="btn xs" id="v49-wifi-ref">↻</button>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px;align-items:center">
          <span class="badge" style="color:#22c55e;border-color:#22c55e;display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svg?.("wifi", 12) || ""} ${esc(t("v49WifiBest24", "Best 2.4 GHz"))}: ${d.bestChannel24 == null ? "—" : `Ch ${d.bestChannel24}`}</span>
          <span class="badge" style="color:#38bdf8;border-color:#38bdf8;display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svg?.("wifi", 12) || ""} ${esc(t("v49WifiBest5", "Best 5 GHz"))}: ${d.bestChannel5 == null ? "—" : `Ch ${d.bestChannel5}`}</span>
          ${d.source && d.source !== "no_wifi_nic" ? `<span class="badge" style="font-size:10px">${esc(d.source.replace("host_nic", "NIC").replace("unifi", "UniFi").replace("router_ap", "Router/AP"))}</span>` : ""}
          <div style="display:inline-flex;gap:4px;margin-left:auto;align-items:center">
            <button type="button" class="btn xs ${band === "24" ? "primary" : ""}" data-wifi-band="24">2.4 GHz</button>
            <button type="button" class="btn xs ${band === "5" ? "primary" : ""}" data-wifi-band="5">5 GHz</button>
            ${has6 ? `<button type="button" class="btn xs ${band === "6" ? "primary" : ""}" data-wifi-band="6">6 GHz</button>` : ""}
            <span class="hint">${bandAps.length} / ${d.apCount} APs</span>
          </div>
        </div>
        <div style="display:flex;gap:${band === "5" ? "2px" : "3px"};align-items:flex-end;margin-bottom:8px">${bars}</div>
        <div style="max-height:130px;overflow:auto">${apRows || (d.apCount ? "" : `<div class="hint">${esc(t("v49WifiNoNic", "No local Wi-Fi adapter or UniFi / Router radio telemetry detected yet."))}</div>`)}</div>
      `;
      card.querySelector("#v49-wifi-ref")?.addEventListener("click", mountWifiRadarCard);
      card.querySelectorAll("[data-wifi-band]").forEach((btn) => {
        btn.addEventListener("click", () => {
          _wifiRadarBand = btn.getAttribute("data-wifi-band");
          renderRadar();
        });
      });
    };
    renderRadar();
  }

  // ── 2. Family / Presence & Screen-Time Dashboard (Stats) ──────────────────

  async function mountPresenceCard() {
    const card = ensureCard("stats-grid", "v49-presence-card");
    if (!card) return;
    let d = { homeCount: 0, totalCount: 0, members: [], events: [] };
    try { d = await fetchJson("/api/v49/presence"); } catch (_) {}
    const rows = (d.members || []).map((m) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span>
          <b style="color:${m.isHome ? "#22c55e" : "#94a3b8"}">●</b>
          <b>${esc(m.name)}</b> <span class="hint">${esc(m.device)} (${esc(m.ip || m.mac)})</span>
        </span>
        <div style="display:flex;align-items:center;gap:5px">
          <span class="badge">${Math.round(m.minutesToday || 0)}m</span>
          <button type="button" class="btn xs v49-pr-pause" data-id="${esc(m.id)}" data-paused="${m.paused ? "1" : "0"}" title="${esc(t("v49PresPauseTip", "Pause or continue counting the time. This does not block the device."))}">${m.paused ? "▶" : "⏸"}</button>
          <button type="button" class="btn xs v49-pr-del" data-id="${esc(m.id)}">✕</button>
        </div>
      </div>
    `).join("");
    const evs = (d.events || []).slice(0, 4).map((e) => `<div class="hint" style="font-size:10.5px">${esc(e.ts)} · ${esc(e.name)} ${e.event === "arrived" ? `🏠 ${esc(t("v49PresArrived", "arrived"))}` : `🚪 ${esc(t("v49PresLeft", "left"))}`}</div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🏠 ${esc(t("v49PresTitle", "Family / Presence & Screen-Time"))} <span class="badge">${d.homeCount}/${d.totalCount}</span></h3>
        <div style="display:flex;gap:4px">
          <button type="button" class="btn xs primary" id="v49-pr-add">＋</button>
          <button type="button" class="btn xs" id="v49-pr-ref">↻</button>
        </div>
      </div>
      <div style="max-height:140px;overflow:auto;margin-bottom:6px">${rows || `<div class="hint">${esc(t("v49PresEmpty", "Add a phone/laptop IP or MAC to see arrivals, departures and the time spent on the home network each day."))}</div>`}</div>
      ${evs}
    `;
    card.querySelector("#v49-pr-ref")?.addEventListener("click", mountPresenceCard);
    card.querySelector("#v49-pr-add")?.addEventListener("click", async () => {
      const name = window.prompt(t("v49PresPromptName", "Person / Member name:"), "");
      if (!name) return;
      const ip = window.prompt(t("v49PresPromptIp", "Device IP (optional if MAC set):"), "") || "";
      const mac = window.prompt(t("v49PresPromptMac", "Device MAC (optional if IP set):"), "") || "";
      const haWebhookUrl = window.prompt(t("v49PresPromptHa", "Home Assistant Webhook URL (optional):"), "") || "";
      await fetchJson("/api/v49/presence/members", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ name, device: "Phone", ip, mac, haWebhookUrl }) });
      mountPresenceCard();
    });
    card.querySelectorAll(".v49-pr-pause").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v49/presence/pause", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id, paused: b.dataset.paused !== "1" }) });
        mountPresenceCard();
      });
    });
    card.querySelectorAll(".v49-pr-del").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v49/presence/members", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ deleteId: b.dataset.id }) });
        mountPresenceCard();
      });
    });
  }

  // ── 3. Real-Time Electricity Spot-Price Rack Cost Tracker (Stats) ─────────

  async function mountSpotPriceCard() {
    const card = ensureCard("stats-grid", "v49-spot-price-card");
    if (!card) return;
    let d = null;
    try { d = await fetchJson("/api/v49/spot-price"); } catch (_) { return; }
    const hours = d.hours || [];
    const maxC = Math.max(15, ...hours.map((h) => Number(h.totalCents || 0)));
    const bars = hours.map((h) => {
      const pct = Math.min(100, Math.round((Number(h.totalCents || 0) / maxC) * 100));
      const isNow = h.hour === d.currentHour;
      const col = isNow ? "#38bdf8" : (h.totalCents >= (d.config?.spikeThresholdCents || 25) ? "#ef4444" : "#22c55e");
      return `<div style="flex:1;height:44px;display:flex;align-items:flex-end;background:rgba(148,163,184,.08);border-radius:2px" title="${String(h.hour).padStart(2, "0")}:00 — ${h.totalCents} c/kWh">
        <div style="width:100%;height:${Math.max(4, pct)}%;background:${col};opacity:${isNow ? "1" : "0.75"}"></div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>⚡ ${esc(t("v49SpotTitle", "Electricity Spot-Price Rack Cost"))}</h3>
        <div style="display:flex;align-items:center;gap:4px">
          <select id="v49-sp-reg" style="padding:2px 5px;font-size:11px">
            ${["FI", "SE1", "SE2", "SE3", "SE4", "NO1", "NO2", "DK1", "DK2", "EE", "LV", "LT"].map((r) => `<option value="${r}" ${d.config?.region === r ? "selected" : ""}>${r}</option>`).join("")}
          </select>
          <button type="button" class="btn xs" id="v49-sp-ref">↻</button>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;text-align:center;margin-bottom:8px">
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotNow", "Now"))}</div><b style="color:${d.isSpike ? "#ef4444" : "#22c55e"}">${d.currentTotalCents} c</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotToday", "Today"))}</div><b>€${d.eurToday}</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotMonth", "Est/Mo"))}</div><b style="color:#38bdf8">€${d.eurMonthEst}</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v41PwrLoad", "Load"))}</div><b>${d.totalWatts}W</b></div>
      </div>
      <div style="display:flex;gap:2px;align-items:flex-end;margin-bottom:4px">${bars}</div>
      <div class="hint" style="font-size:10.5px">${esc(d.source === "offline_fallback" ? t("v49SpotOffline", "No live price right now: this is your fixed rate from the power cost settings.") : d.source === "disabled" ? t("cliErrOff", "{name} is switched off in Settings.").replace("{name}", t("extLkSpotPrice", "Electricity Spot-Price Feed")) : d.source)} · ${esc(t("v49SpotSpike", "Spike alert"))} ≥ ${d.config?.spikeThresholdCents ?? 25} c/kWh ${d.isSpike ? "🚨" : "✓"}</div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-top:6px">
        ${[["marginCents", t("v49SpotMargin", "Margin (c/kWh)")], ["transferCents", t("v49SpotTransfer", "Transfer and tax (c/kWh)")], ["spikeThresholdCents", `${t("v49SpotSpike", "Spike alert")} (c/kWh)`]]
          .map(([key, label]) => `<label class="hint" style="font-size:10.5px;display:flex;flex-direction:column;gap:2px"><span>${esc(label)}</span><input type="number" min="0" max="1000" step="0.01" class="v49-sp-num" data-key="${key}" value="${esc(d.config?.[key] ?? 0)}" style="width:100%;box-sizing:border-box" /></label>`).join("")}
      </div>
      ${(d.racks?.length || d.servers?.length) ? `
      <div style="margin-top:8px;padding-top:6px;border-top:1px solid var(--border);display:grid;gap:6px;font-size:11.5px">
        ${d.racks?.length ? `<div><span class="hint" style="font-weight:600">${esc(t("v49SpotPerRack", "Per rack"))} (€, ${esc(t("v61BillTotal", "Monthly"))}):</span> ${(d.racks || []).map((r) => `<span class="badge">${esc(r.name)} · ${r.watts}W · €${Number(r.eurMonth || 0).toFixed(2)}</span>`).join(" ")}</div>` : ""}
        ${d.servers?.length ? `<div><span class="hint" style="font-weight:600">${esc(t("v49SpotPerServer", "Per server / device"))} (€, ${esc(t("v61BillTotal", "Monthly"))}):</span> ${(d.servers || []).slice(0, 8).map((s) => `<span class="badge">${esc(s.label)} · ${s.watts}W · €${Number(s.eurMonth || 0).toFixed(2)}</span>`).join(" ")}</div>` : ""}
      </div>` : ""}
      <div class="hint" id="v49-sp-msg" style="font-size:11px"></div>
    `;
    card.querySelector("#v49-sp-ref")?.addEventListener("click", mountSpotPriceCard);
    const save = async (change) => {
      try {
        await fetchJson("/api/v49/spot-price/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify(change) });
        mountSpotPriceCard();
      } catch (e) { card.querySelector("#v49-sp-msg").textContent = `✕ ${e.message}`; }
    };
    card.querySelector("#v49-sp-reg")?.addEventListener("change", (e) => save({ region: e.target.value }));
    card.querySelectorAll(".v49-sp-num").forEach((i) => i.addEventListener("change", () => save({ [i.dataset.key]: Number(i.value || 0) })));
  }

  // ── 4. SSL/TLS & SSH Weak-Cipher / Expired-Key Scanner (Audit) ────────────

  async function mountCryptoAuditCard() {
    const card = ensureCard("audit-grid", "v49-crypto-audit-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🔐 ${esc(t("v49CryptoTitle", "SSL/TLS & SSH Weak-Cipher Scanner"))}</h3>
        <button type="button" class="btn xs primary" id="v49-cr-scan">🔍 ${esc(t("v49CryptoScanBtn", "Scan Now"))}</button>
      </div>
      <div id="v49-cr-body" class="hint" style="font-size:11.5px">${esc(t("v49CryptoHint", "Inspect HTTPS & SSH endpoints for TLS 1.0/1.1, weak ciphers, and deprecated ssh-rsa / KEX algorithms."))}</div>
    `;
    const runScan = async () => {
      const body = card.querySelector("#v49-cr-body");
      body.textContent = t("v79SvcScanning", "Scanning…");
      try {
        const d = await fetchJson("/api/v49/crypto-audit");
        const gCol = !d.checkedCount ? "#94a3b8" : d.weakCount === 0 ? "#22c55e" : "#f59e0b";
        const rows = (d.findings || []).map((f) => `
          <div style="display:flex;justify-content:space-between;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11px">
            <span><b>${esc(f.host)}</b> <span class="badge">${esc(f.proto)}</span> <span class="hint">${esc(f.version)}</span></span>
            <span style="color:${f.ok ? "#22c55e" : "#ef4444"};font-weight:700">${esc(f.grade)} ${f.issues?.length ? `· ${esc(f.issues[0])}` : "✓"}</span>
          </div>
        `).join("");
        body.innerHTML = `
          <div style="margin-bottom:6px"><span class="badge" style="color:${gCol};border-color:${gCol};font-weight:700">${esc(t("v83ScGrade", "Grade"))} ${esc(d.grade || "—")}</span> <span class="hint">${d.checkedCount} ${esc(t("v271Endpoints", "endpoints"))} · ${d.weakCount} ${esc(t("v49CryptoWeak", "weak"))}</span></div>
          <div style="max-height:170px;overflow:auto">${rows || `<div class="hint">${esc(t("v49CryptoNone", "No TLS or SSH service on the map answered."))}</div>`}</div>
        `;
      } catch (e) { body.textContent = e.message; }
    };
    card.querySelector("#v49-cr-scan")?.addEventListener("click", runScan);
  }

  // ── 6. Automated Incident Post-Mortem Generator (Audit) ───────────────────

  async function mountPostMortemCard() {
    const card = ensureCard("audit-grid", "v49-postmortem-card");
    if (!card) return;
    let list = [];
    try { const r = await fetchJson("/api/v49/postmortem/list"); list = r.postmortems || []; } catch (_) {}
    const rows = list.slice(0, 6).map((pm, idx) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b>${esc(pm.title)}</b> <span class="hint">(${esc(pm.device)} · ${pm.durationMin}m · SLA -${pm.slaImpactPct}%)</span></span>
        <div style="display:flex;gap:4px">
          <button type="button" class="btn xs v49-pm-md" data-idx="${idx}">⬇ MD</button>
          <button type="button" class="btn xs v49-pm-html" data-idx="${idx}">🖨️ PDF</button>
        </div>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📝 ${esc(t("v49PmTitle", "Automated Incident Post-Mortem Generator"))}</h3>
        <button type="button" class="btn xs primary" id="v49-pm-gen">✨ ${esc(t("v49PmGenBtn", "Generate"))}</button>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <input id="v49-pm-title" type="text" placeholder="${esc(t("v49PmTitlePh", "Incident title (e.g. WAN Outage)"))}" style="flex:1;min-width:140px;font-size:11.5px" />
        <input id="v49-pm-node" type="text" placeholder="${esc(t("v49PmNodePh", "Device / IP"))}" style="width:110px;font-size:11.5px" />
        <input id="v49-pm-dur" type="number" min="1" value="15" style="width:62px;font-size:11.5px" title="${esc(t("v41CfgDurMin", "Duration (min)"))}" />
        <label style="font-size:11px;display:inline-flex;align-items:center;gap:3px"><input type="checkbox" id="v49-pm-ai" /> Ollama AI</label>
      </div>
      <div style="max-height:150px;overflow:auto">${rows || `<div class="hint">${esc(t("v49PmEmpty", "Generate a Markdown or printable PDF post-mortem with timeline, blast radius, and SLA impact."))}</div>`}</div>
    `;
    card.querySelector("#v49-pm-gen")?.addEventListener("click", async () => {
      await fetchJson("/api/v49/postmortem/generate", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({
          title: card.querySelector("#v49-pm-title").value || "Network Outage Post-Mortem",
          nodeId: card.querySelector("#v49-pm-node").value || "",
          durationMin: Number(card.querySelector("#v49-pm-dur").value || 15),
          useOllama: card.querySelector("#v49-pm-ai").checked,
        }),
      });
      mountPostMortemCard();
    });
    card.querySelectorAll(".v49-pm-md").forEach((b) => {
      b.addEventListener("click", () => {
        const pm = list[Number(b.dataset.idx)];
        if (!pm) return;
        const blob = new Blob([pm.markdown || ""], { type: "text/markdown;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `${pm.id || "postmortem"}.md`;
        a.click();
      });
    });
    card.querySelectorAll(".v49-pm-html").forEach((b) => {
      b.addEventListener("click", () => {
        const pm = list[Number(b.dataset.idx)];
        if (!pm) return;
        const w = window.open("", "_blank");
        if (w) { w.document.write(pm.html || ""); w.document.close(); setTimeout(() => w.print(), 250); }
      });
    });
  }

  // ── 5. NetBox / Snipe-IT comparison (Settings → rmm) ──────────────

  function mountCmdbCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v49-cmdb-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v49-cmdb-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "rmm";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🗄️ ${esc(t("v49CmdbTitle", "NetBox / Snipe-IT comparison"))}</h3>
        <button type="button" class="btn xs" id="v49-cm-test">🔌 ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v49CmdbDesc", "Shows which devices on the map are missing from NetBox or Snipe-IT, and the other way round. Devices are matched by name, address or serial number. Nothing is changed in either place."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>CMDB</span>
          <select id="v49-cm-prov"><option value="netbox">NetBox</option><option value="snipeit">Snipe-IT</option></select>
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>Base URL</span>
          <input id="v49-cm-url" type="text" placeholder="https://netbox.local" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>API Token</span>
          <input id="v49-cm-tok" type="password" placeholder="••••••••" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>Site Slug</span>
          <input id="v49-cm-site" type="text" placeholder="default" />
        </label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-cm-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
      </div>
      <div id="v49-cm-catmap-wrap" style="margin-bottom:8px;display:none;border:1px solid var(--border);border-radius:8px;padding:8px">
        <div style="font-size:11.5px;font-weight:600;margin-bottom:6px">${esc(t("cmdbCatMapTitle", "Device type mapping by category"))}</div>
        <div id="v49-cm-catmap-rows" style="display:flex;flex-direction:column;gap:4px;max-height:170px;overflow:auto"></div>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v49-cm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v49-cm-load-opts">${esc(t("cmdbCatMapBtn", "Load Types"))}</button>
        <button type="button" class="btn xs" id="v49-cm-sync">🔄 ${esc(t("v40DnsCheckBtn", "Compare"))}</button>
        <button type="button" class="btn xs" id="v49-cm-push-open">${esc(t("cmdbSendDevsBtn", "Send Devices…"))}</button>
        <span class="hint" id="v49-cm-status" style="font-size:11px"></span>
      </div>
      <div class="hint" id="v49-cm-result" style="font-size:11.5px;margin-top:6px;max-height:240px;overflow:auto"></div>
    `;
    grid.appendChild(card);

    let _catMappings = {};
    let _cmdbOpts = null;
    let _catLoaded = false;
    const _renderCatMap = () => {
      const wrap = card.querySelector("#v49-cm-catmap-wrap");
      const rows = card.querySelector("#v49-cm-catmap-rows");
      if (!_cmdbOpts || !wrap || !rows) return;
      wrap.style.display = "block";
      const isNb = _cmdbOpts.provider === "netbox";
      const listA = isNb ? (_cmdbOpts.device_types || []) : (_cmdbOpts.models || []);
      const listB = isNb ? (_cmdbOpts.roles || []) : (_cmdbOpts.statuses || []);
      const keyA = isNb ? "device_type" : "model_id";
      const keyB = isNb ? "role" : "status_id";
      const defOpt = `<option value="">${esc(t("cmdbCatMapDefault", "Default"))}</option>`;
      const mapCats = Array.from(new Set([...(window.LanMapApp?.getData?.()?.nodes || []).map((n) => n.category || "unknown"), ...Object.keys(_catMappings)]));
      rows.innerHTML = mapCats.map((cat) => {
        const cur = _catMappings[cat] || {};
        const optsA = defOpt + listA.map((x) => `<option value="${esc(x.id)}"${String(cur[keyA] || "") === String(x.id) ? " selected" : ""}>${esc(x.name)}</option>`).join("");
        const optsB = defOpt + listB.map((x) => `<option value="${esc(x.id)}"${String(cur[keyB] || "") === String(x.id) ? " selected" : ""}>${esc(x.name)}</option>`).join("");
        return `<div style="display:grid;grid-template-columns:minmax(95px,auto) 1fr 1fr;gap:6px;align-items:center;font-size:11px">
          <span style="font-weight:600">${esc(window.LanMapApp?.categoryLabel?.(cat) || cat)}</span>
          <select class="v49-cm-map-a" data-cat="${esc(cat)}">${optsA}</select>
          <select class="v49-cm-map-b" data-cat="${esc(cat)}">${optsB}</select>
        </div>`;
      }).join("");
    };
    const _collectCatMap = () => {
      if (!_cmdbOpts) return _catMappings;
      const isNb = _cmdbOpts.provider === "netbox";
      const keyA = isNb ? "device_type" : "model_id";
      const keyB = isNb ? "role" : "status_id";
      const out = {};
      card.querySelectorAll(".v49-cm-map-a").forEach((selA) => {
        const cat = selA.dataset.cat;
        const selB = card.querySelector(`.v49-cm-map-b[data-cat="${cat}"]`);
        const entry = { ..._catMappings[cat] };  // the choices for the other service stay
        delete entry[keyA];
        delete entry[keyB];
        if (selA.value) entry[keyA] = Number(selA.value);
        if (selB?.value) entry[keyB] = Number(selB.value);
        if (Object.keys(entry).length) out[cat] = entry;
      });
      _catMappings = out;
      return out;
    };

    fetchJson("/api/v49/cmdb/config").then((c) => {
      card.querySelector("#v49-cm-en").checked = !!c.enabled;
      card.querySelector("#v49-cm-prov").value = c.provider || "netbox";
      card.querySelector("#v49-cm-url").value = c.baseUrl || "";
      card.querySelector("#v49-cm-tok").placeholder = c.apiTokenMasked || "API Token";
      card.querySelector("#v49-cm-site").value = c.siteSlug || "default";
      _catMappings = (c.categoryMappings && typeof c.categoryMappings === "object") ? c.categoryMappings : {};
      _catLoaded = true;
      if (c.lastSyncSummary) card.querySelector("#v49-cm-status").textContent = c.lastSyncSummary;
    }).catch((e) => {  // empty fields must not replace what is saved
      card.querySelector("#v49-cm-save").disabled = true;
      card.querySelector("#v49-cm-status").textContent = `✕ ${e.message}`;
    });

    card.querySelector("#v49-cm-load-opts")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      st.textContent = t("v24Loading", "Loading…");
      try {
        _cmdbOpts = await fetchJson("/api/v49/cmdb/options");
        _renderCatMap();
        st.textContent = "✓";
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });

    card.querySelector("#v49-cm-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      await fetchJson("/api/v49/cmdb/config", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          enabled: card.querySelector("#v49-cm-en").checked,
          provider: card.querySelector("#v49-cm-prov").value,
          baseUrl: card.querySelector("#v49-cm-url").value,
          apiToken: card.querySelector("#v49-cm-tok").value,
          siteSlug: card.querySelector("#v49-cm-site").value,
          ...(_catLoaded ? { categoryMappings: _collectCatMap() } : {}),
        }),
      });
      st.textContent = t("v48SavedOk", "Saved ✓");
    });
    card.querySelector("#v49-cm-test")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      try { const r = await fetchJson("/api/v49/cmdb/test", { method: "POST", headers: adminHeaders(), body: "{}" }); st.textContent = `✓ ${r.provider} (${r.version})`; }
      catch (e) { st.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v49-cm-sync")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      const out = card.querySelector("#v49-cm-result");
      st.textContent = t("v24Loading", "Loading…");
      out.textContent = "";
      try {
        const r = await fetchJson("/api/v49/cmdb/sync", { method: "POST", headers: adminHeaders(), body: "{}" });
        const system = r.provider === "snipeit" ? "Snipe-IT" : "NetBox";
        const list = (title, names, count) => (count ? `<div style="margin-top:4px"><b>${esc(title)} (${count}):</b> ${names.map(esc).join(", ")}${count > names.length ? " …" : ""}</div>` : "");
        st.textContent = `✓ ${t("v49CmdbBoth", "In both")}: ${r.matchCount}`;
        out.innerHTML = list(t("v49CmdbOnlyMap", "Only on the map"), r.onlyOnMap || [], r.onlyOnMapCount)
          + list(t("v49CmdbOnlyThere", "Only in {system}").replace("{system}", system), r.onlyThere || [], r.onlyThereCount);
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v49-cm-push-open")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      const out = card.querySelector("#v49-cm-result");
      const nodes = (window.LanMapApp?.getData?.()?.nodes || []).filter((n) => n?.id);
      if (!nodes.length) { st.textContent = t("v74DcMdmNone", "None"); return; }
      out.innerHTML = `
        <div style="border:1px solid var(--border);border-radius:8px;padding:8px;margin-top:4px">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <b>${esc(t("cmdbPickDevsTitle", "Choose devices to send"))}</b>
            <button type="button" class="btn xs primary" id="v49-cm-preview-go">${esc(t("cmdbPreviewBtn", "Preview"))}</button>
          </div>
          <div style="max-height:110px;overflow:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:4px">
            ${nodes.map((n) => `<label style="display:flex;align-items:center;gap:4px;font-size:11px"><input type="checkbox" class="v49-cm-dev-cb" value="${esc(n.id)}" /> ${esc(n.label || n.id)}</label>`).join("")}
          </div>
          <div id="v49-cm-preview-box" style="margin-top:6px"></div>
        </div>`;
      out.querySelector("#v49-cm-preview-go")?.addEventListener("click", async () => {
        const ids = Array.from(out.querySelectorAll(".v49-cm-dev-cb:checked")).map((cb) => cb.value);
        const pbox = out.querySelector("#v49-cm-preview-box");
        if (!ids.length) { pbox.textContent = t("cmdbPickDevsTitle", "Choose devices to send"); return; }
        pbox.textContent = t("v24Loading", "Loading…");
        try {
          const pv = await fetchJson("/api/v49/cmdb/push-preview", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ deviceIds: ids }) });
          const cr = pv.creates || [], up = pv.updates || [], sk = pv.skippedRemoteEdits || [];
          pbox.innerHTML = `
            <div style="margin-bottom:6px">${esc(t("cmdbPrevSummary", "Create: {c} · Update: {u} · Protected remote edits: {p}").replace("{c}", cr.length).replace("{u}", up.length).replace("{p}", sk.length))}</div>
            ${cr.length ? `<div><b>+</b> ${cr.map((x) => esc(x.fields.ip ? `${x.label} (${x.fields.ip})` : x.label)).join(", ")}</div><div>${cr.every((x) => Object.keys(x.mapping || {}).length > 1) ? "" : Object.values(pv.defaults || {}).map((d) => `${esc(d.what)}: <b>${esc(d.name)}</b>`).join(" · ")}</div>` : ""}
            ${up.length ? `<div><b>~</b> ${up.map((x) => `${esc(x.label)} (${Object.keys(x.fields).join(", ")})`).join(", ")}</div>` : ""}
            ${sk.length ? `<div style="color:#fbbf24">${sk.map((x) => `${esc(x.label)}.${esc(x.field)} = "${esc(x.remote_value)}"`).join(" · ")}</div>` : ""}
            ${(cr.length || up.length) ? `<button type="button" class="btn xs primary" id="v49-cm-apply-go" style="margin-top:6px">${esc(t("cmdbConfirmSendBtn", "Confirm & Send"))}</button>` : ""}`;
          pbox.querySelector("#v49-cm-apply-go")?.addEventListener("click", async () => {
            try {
              const hdrs = await window.LanMapCore.stepUpHeaders(t("cmdbConfirmSendBtn", "Confirm & Send"));
              if (!hdrs) return;
              const res = await window.LanMapCore.postJson("/api/v49/cmdb/push-apply", { deviceIds: ids }, hdrs);
              const wrong = [...(res.errors || []).map((x) => [x.label, x.error]), ...(res.created || []).filter((x) => x.ip_warning).map((x) => [x.label, x.ip_warning])];
              st.textContent = `${wrong.length ? "⚠" : "✓"} +${(res.created || []).length} · ~${(res.updated || []).length}`;
              pbox.innerHTML = wrong.map(([label, why]) => `<div style="color:#fbbf24">⚠ ${esc(label)}: ${esc(why)}</div>`).join("");
            } catch (err) { st.textContent = `✕ ${err.message}`; }
          });
        } catch (err) { pbox.textContent = `✕ ${err.message}`; }
      });
    });
  }

  // ── 7. NOC Audio / Voice Alerts & Wallboard Chimes (Settings → backups) ──

  function mountAudioCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v49-audio-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v49-audio-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "backups";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔊 ${esc(t("v49AudioTitle", "NOC Audio / Voice Alerts & Wallboard Chimes"))}</h3>
        <div style="display:flex;gap:4px">
          <button type="button" class="btn xs" id="v49-au-chime">🔔 ${esc(t("v49AudioTestChime", "Test Chime"))}</button>
          <button type="button" class="btn xs" id="v49-au-tts">🗣️ ${esc(t("v49AudioTestTts", "Test Voice"))}</button>
        </div>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v49AudioDesc", "Subtle Web Audio chimes and optional Text-to-Speech announcements for outages, recoveries, and Wallboard TV mode with quiet-hours support."))}</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-ch" checked /> ${esc(t("v49AudioChimes", "Chimes"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-tt" /> ${esc(t("v49AudioTts", "Voice TTS"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-wb" /> ${esc(t("v49AudioWbOnly", "Wallboard TV only"))}</label>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v49AudioVol", "Volume"))}</span><input id="v49-au-vol" type="range" min="0" max="1" step="0.05" value="0.6" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v49AudioQuietFrom", "Quiet From"))}</span><input id="v49-au-qs" type="time" value="22:00" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v49AudioQuietTo", "Quiet Until"))}</span><input id="v49-au-qe" type="time" value="07:00" /></label>
      </div>
      <div style="display:flex;gap:6px;align-items:center">
        <button type="button" class="btn xs primary" id="v49-au-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <span class="hint" id="v49-au-status" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v49/audio/config").then((c) => {
      _audioCfg = c;
      card.querySelector("#v49-au-en").checked = !!c.enabled;
      card.querySelector("#v49-au-ch").checked = c.chimesEnabled !== false;
      card.querySelector("#v49-au-tt").checked = !!c.ttsEnabled;
      card.querySelector("#v49-au-wb").checked = !!c.wallboardOnly;
      card.querySelector("#v49-au-vol").value = String(c.volume ?? 0.6);
      card.querySelector("#v49-au-qs").value = c.quietStart || "22:00";
      card.querySelector("#v49-au-qe").value = c.quietEnd || "07:00";
    }).catch(() => {});

    card.querySelector("#v49-au-chime")?.addEventListener("click", () => playChime("alert", true));
    card.querySelector("#v49-au-tts")?.addEventListener("click", () => speakAlert(t("v49AudioReady", "Voice alerts work."), true));
    card.querySelector("#v49-au-save")?.addEventListener("click", async () => {
      const res = await fetchJson("/api/v49/audio/config", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          enabled: card.querySelector("#v49-au-en").checked,
          chimesEnabled: card.querySelector("#v49-au-ch").checked,
          ttsEnabled: card.querySelector("#v49-au-tt").checked,
          wallboardOnly: card.querySelector("#v49-au-wb").checked,
          volume: Number(card.querySelector("#v49-au-vol").value),
          quietStart: card.querySelector("#v49-au-qs").value || "22:00",
          quietEnd: card.querySelector("#v49-au-qe").value || "07:00",
        }),
      });
      _audioCfg = res;
      _heard = null;
      card.querySelector("#v49-au-status").textContent = t("v48SavedOk", "Saved ✓");
    });
  }

  function boot() {
    mountCmdbCard();
    mountAudioCard();
    mountWifiRadarCard();
    mountPresenceCard();
    mountSpotPriceCard();
    mountCryptoAuditCard();
    mountPostMortemCard();
    setInterval(listenForAlerts, 20000);
    document.getElementById("tab-stats")?.addEventListener("click", () => {
      mountWifiRadarCard();
      mountPresenceCard();
      mountSpotPriceCard();
    });
    document.getElementById("tab-audit")?.addEventListener("click", () => {
      mountCryptoAuditCard();
      mountPostMortemCard();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  } else {
    setTimeout(boot, 220);
  }

  window.LanMapV49 = {
    playChime,
    speakAlert,
    refreshStats: () => { mountWifiRadarCard(); mountPresenceCard(); mountSpotPriceCard(); },
    refreshAudit: () => { mountCryptoAuditCard(); mountPostMortemCard(); },
    refreshLanguage: () => { mountWifiRadarCard(); mountPresenceCard(); mountSpotPriceCard(); mountCryptoAuditCard(); mountPostMortemCard(); },
  };
})();;

/* ═══ formerly lannoc-v51.js ═══ */
/* Z9 Control Center v5.1 — Phase 10 Deeper Local AI / Self-Hosted Ollama Integration UI:
 * 1. Opt-In AI Automation & Reporting Preferences (Settings → ai)
 * 2. AI Incident Write-Up & Full Client-Ready Report Author (Audit — MD / Branded PDF / Ticket Push)
 * 3. AI Config-Drift Diff & CVE Remediation Explainer (Audit)
 * 4. AI Executive NOC Narrative (Stats)
 * 5. AI-Assisted CSV/JSON Import & Fuzzy CMDB Device Matcher Modal (Tools)
 * 6. Natural-Language Topology Map Query & Highlighting Modal (Tools)
 */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders: adminHeaders, fetchJson, serverText, saveFile } = window.LanMapCore;
  const curLang = () => (window.LanMapI18n?.getLang?.() || "en");
  const post = (url, body) => fetchJson(url, { method: "POST", headers: adminHeaders(), body: JSON.stringify(body) });
  // Who wrote a text: the model's name, or that no model did.
  const whyNoAi = (r) => (r.aiError ? ` ${window.LanMapCore.errorText(r.aiError)}` : "");
  const writtenBy = (source) => (String(source || "").startsWith("fallback") ? "" : serverText("aiWrittenBy", "Written by {model}. Check it before you pass it on.", { model: source }));

  function ensureCard(gridId, cardId) {
    const grid = document.getElementById(gridId);
    if (!grid) return null;
    let card = document.getElementById(cardId);
    if (!card) {
      card = document.createElement("div");
      card.id = cardId;
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    return card;
  }

  // ── 1. Opt-In AI Preferences (Settings → ai) ─────────────────────────────

  function mountAiOptsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v51-ai-opts-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v51-ai-opts-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "ai";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("brain", 16)} ${esc(t("v51AiOptsTitle", "Deeper Local AI Features (Opt-In)"))}</h3>
        <span class="badge" id="v51-ai-badge"></span>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v51AiOptsDesc", "Optional. Flows, executive reports and incident reports can use the AI server you set up above."))}</p>
      <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px;font-size:12px">
        <label class="chk"><input type="checkbox" id="v51-opt-exec" checked /><span>${esc(t("v51OptExec", "Include AI Narrative in Executive NOC Reports"))}</span></label>
        <label class="chk"><input type="checkbox" id="v51-opt-flow" checked /><span>${esc(t("v51OptFlow", "Enable AI Triage / Decision Node in Visual Flows"))}</span></label>
      </div>
      <div style="display:flex;gap:8px;align-items:center">
        <button type="button" class="btn xs primary" id="v51-opt-save">${ico("save", 12)} ${esc(t("v24SaveBtn", "Save"))}</button>
        <span class="hint" id="v51-opt-st" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v51/ai/options").then((c) => {
      card.querySelector("#v51-opt-exec").checked = c.includeInExecReports !== false;
      card.querySelector("#v51-opt-flow").checked = c.enableFlowTriage !== false;
      const b = card.querySelector("#v51-ai-badge");
      if (b) b.textContent = c.aiConfigured ? `✓ ${c.model}` : t("notConfiguredLabel", "Not Configured");
    }).catch(() => {});

    card.querySelector("#v51-opt-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v51-opt-st");
      try {
        await post("/api/v51/ai/options", {
          includeInExecReports: card.querySelector("#v51-opt-exec").checked,
          enableFlowTriage: card.querySelector("#v51-opt-flow").checked,
          defaultLang: curLang(),
        });
        st.textContent = t("v48SavedOk", "Saved ✓");
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });
  }

  // ── 2. AI Incident Write-Up & Full Client-Ready Report Author (Audit) ────

  function mountAiIncidentCard() {
    const card = ensureCard("audit-grid", "v51-ai-incident-card");
    if (!card) return;
    let lastReport = null;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${ico("fileText", 16)} ${esc(t("v51IncTitle", "AI Incident Write-Up & Report Author"))}</h3>
        <button type="button" class="btn xs primary" id="v51-inc-draft">${esc(t("v51IncDraftBtn", "Draft Incident Report"))}</button>
      </div>
      <div style="display:grid;grid-template-columns:1.3fr 1fr 72px;gap:6px;margin-bottom:6px">
        <input id="v51-inc-t" type="text" placeholder="${esc(t("v51IncTitlePh", "Incident title (e.g. Core Switch Outage)"))}" style="font-size:11.5px" />
        <input id="v51-inc-dev" type="text" placeholder="${esc(t("v49PmNodePh", "Device / IP"))}" style="font-size:11.5px" />
        <input id="v51-inc-dur" type="number" min="1" value="15" style="font-size:11.5px" title="${esc(t("v83MinutesPh", "Minutes"))}" />
      </div>
      <textarea id="v51-inc-notes" rows="2" placeholder="${esc(t("v51IncNotesPh", "Optional operator notes, symptoms, or root-cause clues…"))}" style="width:100%;box-sizing:border-box;font-size:11.5px;margin-bottom:6px"></textarea>
      <div id="v51-inc-actions" style="display:none;gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <button type="button" class="btn xs" id="v51-inc-md">${ico("download", 12)} MD</button>
        <button type="button" class="btn xs" id="v51-inc-pdf">${ico("printer", 12)} PDF</button>
        <button type="button" class="btn xs primary" id="v51-inc-tk">${esc(t("v51IncPushTk", "Push to Ticket"))}</button>
        <span class="hint" id="v51-inc-src" style="font-size:10.5px;margin-left:auto"></span>
      </div>
      <pre id="v51-inc-out" style="display:none;max-height:200px;overflow:auto;white-space:pre-wrap;font-size:11px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2));margin:0"></pre>
    `;
    card.querySelector("#v51-inc-draft")?.addEventListener("click", async () => {
      const out = card.querySelector("#v51-inc-out");
      const acts = card.querySelector("#v51-inc-actions");
      out.style.display = "block";
      out.textContent = t("loadingWord", "Loading...");
      acts.style.display = "none";
      try {
        lastReport = await post("/api/v51/ai/incident-report", {
          title: card.querySelector("#v51-inc-t").value.trim(),
          device: card.querySelector("#v51-inc-dev").value.trim(),
          durationMin: card.querySelector("#v51-inc-dur").value || 15,
          notes: card.querySelector("#v51-inc-notes").value || "",
          lang: curLang(),
        });
        out.textContent = lastReport.markdown || "";
        acts.style.display = "flex";
        card.querySelector("#v51-inc-src").textContent = `${writtenBy(lastReport.source) || t("aiNoModel", "Written without AI, from what Z9 recorded. Fill in the rest.") + whyNoAi(lastReport)}`;
      } catch (e) { lastReport = null; out.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v51-inc-md")?.addEventListener("click", () => {
      if (!lastReport) return;
      saveFile(`${lastReport.id || "incident-report"}.md`, new Blob([lastReport.markdown || ""], { type: "text/markdown;charset=utf-8" }));
    });
    card.querySelector("#v51-inc-pdf")?.addEventListener("click", () => {
      if (!lastReport) return;
      const w = window.open("", "_blank");
      if (w) { w.document.write(lastReport.html || ""); w.document.close(); setTimeout(() => w.print(), 250); }
    });
    card.querySelector("#v51-inc-tk")?.addEventListener("click", async () => {
      if (!lastReport) return;
      const src = card.querySelector("#v51-inc-src");
      try {
        const r = await post("/api/v48/ticketing/create", { subject: lastReport.title, description: lastReport.markdown, nodeIp: lastReport.ip, source: "ai_incident" });
        src.textContent = serverText("aiTicketMade", "Ticket {id} created", { id: r.ticket?.id || "" });
      } catch (e) { src.textContent = `✕ ${e.message}`; }
    });
  }

  // ── 3. AI Config-Drift Diff & CVE Remediation Explainer (Audit) ──────────

  function mountAiExplainerCard() {
    const card = ensureCard("audit-grid", "v51-ai-explainer-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${ico("shield", 16)} ${esc(t("v51ExpTitle", "AI Config-Drift & CVE Explainer"))}</h3>
        <div style="display:flex;gap:4px">
          <select id="v51-exp-kind" style="font-size:11px;padding:2px 5px"><option value="diff">${esc(t("aiKindDiff", "Configuration change"))}</option><option value="cve">CVE</option></select>
          <button type="button" class="btn xs primary" id="v51-exp-go">${esc(t("v51ExpBtn", "Explain & Draft Fix"))}</button>
        </div>
      </div>
      <textarea id="v51-exp-in" rows="2" placeholder="${esc(t("v51ExpPh", "Paste a router/switch config diff or CVE advisory…"))}" style="width:100%;box-sizing:border-box;font-size:11.5px;margin-bottom:6px"></textarea>
      <pre id="v51-exp-out" style="display:none;max-height:180px;overflow:auto;white-space:pre-wrap;font-size:11px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2));margin:0"></pre>
    `;
    card.querySelector("#v51-exp-go")?.addEventListener("click", async () => {
      const out = card.querySelector("#v51-exp-out");
      out.style.display = "block";
      out.textContent = t("loadingWord", "Loading...");
      try {
        const r = await post("/api/v51/ai/explain", { kind: card.querySelector("#v51-exp-kind").value, content: card.querySelector("#v51-exp-in").value, lang: curLang() });
        out.textContent = `${r.explanation || ""}\n\n${writtenBy(r.source)}`;
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  // ── 4. AI Executive NOC Narrative (Stats) ────────────────────────────────

  function mountAiExecCard() {
    const card = ensureCard("stats-grid", "v51-ai-exec-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${ico("barChart", 16)} ${esc(t("v51ExecTitle", "AI Executive NOC Narrative"))}</h3>
        <button type="button" class="btn xs primary" id="v51-exec-go">${esc(t("v51ExecBtn", "Generate Summary"))}</button>
      </div>
      <div id="v51-exec-out" class="hint" style="font-size:11.5px;white-space:pre-wrap">${esc(t("v51ExecHint", "A short summary of the state of the network in your language. The local AI writes it when it is set up; without it you get the plain numbers."))}</div>
    `;
    card.querySelector("#v51-exec-go")?.addEventListener("click", async () => {
      const out = card.querySelector("#v51-exec-out");
      out.textContent = t("loadingWord", "Loading...");
      try {
        const r = await post("/api/v51/ai/exec-summary", { lang: curLang() });
        const c = r.counts || {};
        const plain = [serverText("aiExecCounts", "Devices: {total}. Online: {online}. Offline: {offline}. Not checked: {unknown}.", c)];
        if (c.offlineNames?.length) plain.push(serverText("aiExecDown", "Offline now: {names}", { names: c.offlineNames.join(", ") }));
        if (c.watts > 0) plain.push(serverText("aiExecPower", "Power use of the racks: {watts} W", c));
        out.textContent = writtenBy(r.source) ? `${r.narrative}\n\n${writtenBy(r.source)}` : plain.join("\n") + (r.aiError ? `\n\n${whyNoAi(r).trim()}` : "");
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  // ── 5. AI Fuzzy Data Import & CMDB Matcher Modal ─────────────────────────

  function openFuzzyImportModal() {
    document.getElementById("v51-fuzzy-modal")?.remove();
    const bd = document.createElement("div");
    bd.id = "v51-fuzzy-modal";
    bd.style.cssText = "position:fixed;inset:0;z-index:9980;background:rgba(5,10,20,.82);display:flex;align-items:center;justify-content:center;padding:16px";
    bd.innerHTML = `
      <div class="modal-card" style="width:min(820px,95vw);max-height:88vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>${ico("shuffle", 16)} ${esc(t("v51FuzzyTitle", "Match a List Against the Map"))}</h3>
          <button type="button" class="btn xs" id="v51-fz-x">✕</button>
        </div>
        <div style="padding:14px;overflow:auto;display:flex;flex-direction:column;gap:8px">
          <div class="hint" style="font-size:11.5px">${esc(t("v51FuzzyHint", "Paste rows as CSV or JSON, for example from IT Glue, NetBox, Snipe-IT or a spreadsheet. Z9 finds out what each column holds and which device on the map each row is. Nothing is changed."))}</div>
          <textarea id="v51-fz-in" rows="5" placeholder="Host,IPAddr,SerialNo&#10;Core-SW1,192.0.2.2,SN12345" style="width:100%;box-sizing:border-box;font-family:monospace;font-size:11.5px"></textarea>
          <button type="button" class="btn xs primary" id="v51-fz-run" style="align-self:flex-start">${esc(t("v51FuzzyRun", "Map & Match Devices"))}</button>
          <div id="v51-fz-out" style="font-size:11.5px"></div>
        </div>
      </div>
    `;
    document.body.appendChild(bd);
    bd.querySelector("#v51-fz-x")?.addEventListener("click", () => bd.remove());
    bd.addEventListener("click", (e) => { if (e.target === bd) bd.remove(); });
    bd.querySelector("#v51-fz-run")?.addEventListener("click", async () => {
      const out = bd.querySelector("#v51-fz-out");
      out.textContent = t("loadingWord", "Loading...");
      try {
        const r = await post("/api/v51/ai/fuzzy-match", { rawText: bd.querySelector("#v51-fz-in").value });
        const kinds = { mac: "MAC", ip: "IP", serial: t("v75Serial", "Serial number"), vendor: t("v77Manufacturer", "Manufacturer"), room: t("roomWord", "Room"), name: t("colName", "Name") };
        const by = { mac: "MAC", ip: "IP", name: t("fzByName", "similar name") };
        const cmap = Object.entries(r.columnMap || {}).map(([k, v]) => `<code>${esc(k)}</code> → <b>${esc(kinds[v] || v)}</b>`).join(" · ");
        const rows = (r.matches || []).map((m) => `
          <div style="display:flex;justify-content:space-between;gap:8px;padding:5px 0;border-bottom:1px solid var(--border)">
            <span><b>${esc(m.imported.name || m.imported.ip || m.imported.mac || "—")}</b> <span class="hint">${esc(m.imported.name ? m.imported.ip || "" : "")}</span></span>
            <span>${m.matchedNodeId ? `→ <b>${esc(m.matchedLabel)}</b> <span class="badge" style="color:#22c55e">${m.confidencePct}%</span>` : `<span class="badge">${esc(t("fzNotOnMap", "Not on the map"))}</span>`} <span class="hint">${esc(by[m.matchedBy] || "")}</span></span>
          </div>
        `).join("");
        const more = r.total > r.rowCount ? `<div class="hint">${esc(serverText("shownOf", "{n} of {total} shown", { n: r.rowCount, total: r.total }))}</div>` : "";
        out.innerHTML = `<div style="margin-bottom:6px">${cmap || esc(t("fzErrRows", "Z9 could not read the rows. Paste CSV with a header row, or a JSON list of objects."))}</div>${rows}${more}`;
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  // ── 6. Natural-Language Map Filter & Search Modal ────────────────────────

  // Dims every other device until the user presses the button at the bottom of the map.
  function showOnMap(ids, text) {
    document.getElementById("nlq-clear")?.remove();
    window.LanMapApp?.highlight?.(ids);
    if (!ids) return;
    const b = document.createElement("button");
    b.type = "button";
    b.id = "nlq-clear";
    b.className = "btn primary";
    b.style.cssText = "position:fixed;left:50%;bottom:70px;transform:translateX(-50%);z-index:900";
    b.textContent = `${text} · ${t("v26ShowAllBtn", "Show All")}`;
    b.addEventListener("click", () => showOnMap(null));
    document.body.appendChild(b);
  }

  function openNlMapQueryModal() {
    document.getElementById("v51-nlq-modal")?.remove();
    const bd = document.createElement("div");
    bd.id = "v51-nlq-modal";
    bd.style.cssText = "position:fixed;inset:0;z-index:9980;background:rgba(5,10,20,.82);display:flex;align-items:center;justify-content:center;padding:16px";
    bd.innerHTML = `
      <div class="modal-card" style="width:min(640px,94vw)">
        <div class="modal-head">
          <h3>${ico("search", 16)} ${esc(t("v51NlqTitle", "Natural-Language Map Filter"))}</h3>
          <button type="button" class="btn xs" id="v51-nlq-x">✕</button>
        </div>
        <div style="padding:14px;display:flex;flex-direction:column;gap:8px">
          <input id="v51-nlq-in" type="text" placeholder="${esc(t("v51NlqPh", "e.g. Show offline devices, Highlight VLAN 20, Find all switches…"))}" style="width:100%;box-sizing:border-box" />
          <button type="button" class="btn xs primary" id="v51-nlq-go" style="align-self:flex-start">${esc(t("v51NlqBtn", "Query & Highlight on Map"))}</button>
          <div id="v51-nlq-out" class="hint" style="font-size:12px"></div>
        </div>
      </div>
    `;
    document.body.appendChild(bd);
    bd.querySelector("#v51-nlq-x")?.addEventListener("click", () => bd.remove());
    bd.addEventListener("click", (e) => { if (e.target === bd) bd.remove(); });
    bd.querySelector("#v51-nlq-go")?.addEventListener("click", async () => {
      const out = bd.querySelector("#v51-nlq-out");
      out.textContent = t("loadingWord", "Loading...");
      try {
        const r = await post("/api/v51/ai/map-query", { query: bd.querySelector("#v51-nlq-in").value });
        const head = r.count ? serverText(r.partly ? "nlqPartly" : "nlqFound", r.partly ? "No device has everything you asked for. {n} of {total} have a part of it." : "{n} of {total} devices found", { n: r.count, total: r.total }) : t("v69MobNoDev", "No matching devices.");
        out.innerHTML = `<b>${esc(head)}</b>${r.summary ? `<br/>${esc(r.summary)}` : ""}<br/>${(r.labels || []).map((x) => `<span class="badge" style="margin:2px">${esc(x)}</span>`).join("")}`;
        if (r.count) {
          document.getElementById("tab-map")?.click();
          showOnMap(r.matchedIds, head);
        }
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  function boot() {
    mountAiOptsCard();
    mountAiIncidentCard();
    mountAiExplainerCard();
    mountAiExecCard();
    document.getElementById("tab-audit")?.addEventListener("click", () => {
      mountAiIncidentCard();
      mountAiExplainerCard();
    });
    document.getElementById("tab-stats")?.addEventListener("click", mountAiExecCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 290));
  else setTimeout(boot, 290);

  window.LanMapV51 = {
    openFuzzyImportModal,
    openNlMapQueryModal,
    refreshLanguage: () => { mountAiIncidentCard(); mountAiExplainerCard(); mountAiExecCard(); },
  };
})();;
