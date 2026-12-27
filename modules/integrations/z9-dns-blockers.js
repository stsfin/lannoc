/* Z9 Control Center — Pi-hole and AdGuard Home: the settings card, and the statistics card on Stats. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, redrawCard, errorText, setPlaceholder } = window.LanMapCore;

  function ensureStyles() {
    if (document.getElementById("lannoc-dns-blockers-css")) return;
    const st = document.createElement("style");
    st.id = "lannoc-dns-blockers-css";
    st.textContent = `
      .v28-kpi-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; margin: 10px 0; }
      .v28-kpi { padding: 8px 10px; border-radius: 8px; background:var(--panel2); border: 1px solid rgba(148,163,184,0.16); }
      .v28-kpi .lbl { font-size: 10px; text-transform: uppercase; letter-spacing: 0.4px; color: var(--muted, #94a3b8); font-weight: 600; }
      .v28-kpi .val { font-size: 15px; font-weight: 700; margin-top: 2px; }
      .v28-split { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; margin-top: 8px; }
      .v28-list { list-style: none; margin: 0; padding: 0; font-size: 12px; }
      .v28-list li { display: flex; justify-content: space-between; gap: 8px; padding: 4px 0; border-bottom: 1px solid rgba(148,163,184,0.12); }
      .v28-list li span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    `;
    document.head.appendChild(st);
  }

  let lastDnsStats = null;
  let fillDnsSettings = () => {};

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
          <button type="button" class="btn xs primary" id="v28-dns-save" disabled>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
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

    // What somebody has typed stays when the saved values arrive, which they do again after a sign-in.
    const save = card.querySelector("#v28-dns-save");
    const msg = card.querySelector("#v28-dns-msg");
    const touched = new Set();
    card.addEventListener("input", (e) => touched.add(e.target.id === "v28-dns-enabled" ? "v28-dns-prov" : e.target.id));
    const put = (id, value) => { if (value && !touched.has(id)) card.querySelector(`#${id}`).value = value; };
    fillDnsSettings = async () => {
      try {
        let s = await fetchJson("/api/settings");
        // Set up in the older Pi-hole / AdGuard card (now merged into this one): show those values.
        const dg = s.dnsGuard || {};
        if ((!s.dnsBlockerProvider || s.dnsBlockerProvider === "none") && dg.url && dg.enabled !== false) {
          s = { ...s, dnsBlockerProvider: dg.type === "adguard" ? "adguard" : "pihole", dnsBlockerUrl: dg.url, dnsBlockerHasSecret: s.dnsBlockerHasSecret || dg.hasToken };
        }
        put("v28-dns-prov", s.dnsBlockerProvider);
        put("v28-dns-url", s.dnsBlockerUrl);
        put("v28-dns-user", s.dnsBlockerUser);
        syncDnsBadge();
        if (s.dnsBlockerHasSecret) setPlaceholder(card.querySelector("#v28-dns-secret"), t("v28DnsSecretSavedPh", "Saved (leave blank to keep)"));
        if (save.disabled) msg.textContent = "";
        save.disabled = false;
      } catch (e) {  // empty fields must not replace what is saved
        if (save.disabled) msg.textContent = `⚠ ${e.message}`;
      }
    };
    fillDnsSettings();

    save.addEventListener("click", async () => {
      msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v28/dns-blocker/config", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            provider: card.querySelector("#v28-dns-prov")?.value || "none",
            url: card.querySelector("#v28-dns-url")?.value || "",
            user: card.querySelector("#v28-dns-user")?.value || "",
            secret: card.querySelector("#v28-dns-secret")?.value || "",
          }),
        });
        const secret = card.querySelector("#v28-dns-secret");
        if (secret.value) setPlaceholder(secret, t("v28DnsSecretSavedPh", "Saved (leave blank to keep)"));
        secret.value = "";
        touched.clear();
        if (res.stats?.ok) {
          lastDnsStats = res.stats;
          if (msg) msg.textContent = `✓ ${t("v28DnsConnected", "Connected")} (${t("v28DnsTotalQ", "DNS Queries")}: ${Number(res.stats.totalQueries || 0).toLocaleString()}, ${t("v28DnsBlocked", "Blocked")}: ${res.stats.blockedPct ?? 0} %)`;
          renderDnsBlockerStats();
        } else if (res.stats?.configured === false) {
          lastDnsStats = res.stats;
          if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
          renderDnsBlockerStats();
        } else {
          if (msg) msg.textContent = `⚠ ${errorText(res.stats)}`;
        }
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err.message}`;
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
      lastDnsStats = { ok: false, configured: true, error: err.message };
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
      body.innerHTML = `<div class="v24-pill err">⚠ ${esc(errorText(d))}</div>`;
      return;
    }
    const provLbl = d.provider === "adguard" ? "AdGuard Home" : "Pi-hole";
    const blockedList = (d.topBlocked || []).slice(0, 6).map((x) => `<li><span title="${esc(x.domain)}">${esc(x.domain)}</span><b>${Number(x.count).toLocaleString()}</b></li>`).join("") || `<li class="hint">—</li>`;
    const clientList = (d.topClients || []).slice(0, 6).map((x) => `<li><span>${esc(x.name || x.ip)}</span><b>${Number(x.queries).toLocaleString()}</b></li>`).join("") || `<li class="hint">—</li>`;
    body.innerHTML = `
      <div class="v28-kpi-row">
        <div class="v28-kpi"><div class="lbl">${esc(provLbl)}</div><div class="val" style="color:${d.protectionEnabled === false ? "var(--amber)" : "var(--green)"}">${d.protectionEnabled == null ? "—" : d.protectionEnabled ? esc(t("v28DnsActive", "Active")) : esc(t("v28DnsPaused", "Paused"))}</div></div>
        <div class="v28-kpi"><div class="lbl">${esc(t("v28DnsTotalQ", "DNS Queries"))}</div><div class="val">${Number(d.totalQueries || 0).toLocaleString()}</div></div>
        <div class="v28-kpi"><div class="lbl">${esc(t("v28DnsBlocked", "Blocked"))}</div><div class="val" style="color:var(--red)">${Number(d.blockedQueries || 0).toLocaleString()} <small>(${d.blockedPct}%)</small></div></div>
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

  window.LanMapDnsBlockers = { clientStats: getClientDnsStats };

  function boot() {
    ensureStyles();
    mountDnsBlockerSettings();
    mountDnsBlockerStatsCard();
    loadDnsBlockerStats(false);
    window.addEventListener("lanmap:signed-in", () => {  // before it some values are left out
      fillDnsSettings();
      loadDnsBlockerStats(false);
    });
    window.addEventListener("lanmap:langchange", () => {
      redrawCard("settings-dnsblocker-card", mountDnsBlockerSettings);
      redrawCard("v28-dnsblocker-card", mountDnsBlockerStatsCard);
      if (lastDnsStats) renderDnsBlockerStats();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  else setTimeout(boot, 220);

  // The figures of the Pi-hole or AdGuard Home that is set up in Settings
  async function refreshDnsGuardCard() {
    const bodyEl = document.getElementById("stats-dns-body");
    try {
      const res = await window.LanMapCore.askServer("/api/dns-guard", {});
      const cell = (label, value, color = "") => `<div><div class="hint" style="font-size:10.5px">${esc(label)}</div><div style="font-size:16px;font-weight:700${color}">${esc(value)}</div></div>`;
      bodyEl.innerHTML = `<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:4px">` +
        cell(t("ui.dnsQueriesWord", "Queries"), Number(res.totalQueries || 0).toLocaleString()) +
        cell(t("ui.dnsBlockedWord", "Blocked"), Number(res.blockedQueries || 0).toLocaleString(), ";color:var(--amber)") +
        cell(t("ui.dnsBlockRateWord", "Block Rate"), `${res.blockedPct ?? 0}%`, ";color:var(--green)") + `</div>`;
    } catch (err) {
      bodyEl.innerHTML = `<div class="hint">${esc(window.LanMapCore.trMsg(err.message))}</div>`;
    }
  }
  window.LanMapCore.press(document.getElementById("btn-refresh-dns"), refreshDnsGuardCard);
})();
