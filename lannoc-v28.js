/* LAN NOC v2.8.0 UI Suite:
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
      <p class="hint">${esc(t("v28DnsHint", "Pull live DNS query volume, block percentage, top blocked domains, and per-client stats from AdGuard Home or Pi-hole (v5/v6)."))}</p>
      <div class="v24-row">
        <select id="v28-dns-prov" class="btn xs">
          <option value="none">${esc(t("v28DnsDisabled", "Disabled"))}</option>
          <option value="adguard">AdGuard Home</option>
          <option value="pihole">Pi-hole (v5 / v6)</option>
        </select>
        <input id="v28-dns-url" type="text" placeholder="${esc(t("v28DnsUrlPh", "http://192.168.0.10:3000 or http://192.168.0.11"))}" style="flex:1;min-width:200px" />
      </div>
      <div class="v24-row">
        <input id="v28-dns-user" type="text" placeholder="${esc(t("v28DnsUserPh", "Username (AdGuard Home)"))}" style="flex:1;min-width:140px" />
        <input id="v28-dns-secret" type="password" placeholder="${esc(t("v28DnsSecretPh", "Password / Pi-hole API Token"))}" style="flex:1;min-width:160px" />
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

    fetchJson("/api/settings").then((s) => {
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
          if (msg) msg.textContent = `✓ ${t("v28DnsConnected", "Connected")} (${Number(res.stats.totalQueries || 0).toLocaleString()} queries, ${res.stats.blockedPct ?? 0}% blocked)`;
          renderDnsBlockerStats();
        } else if (res.stats?.configured === false) {
          lastDnsStats = res.stats;
          if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
          renderDnsBlockerStats();
        } else {
          if (msg) msg.textContent = `⚠ ${trMsg(res.stats?.error || "Connection failed")}`;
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
      body.innerHTML = `<div class="v24-pill err">⚠ ${esc(trMsg(d.error || "Unavailable"))}</div>`;
      return;
    }
    const provLbl = d.provider === "adguard" ? "AdGuard Home" : "Pi-hole";
    const blockedList = (d.topBlocked || []).slice(0, 6).map((x) => `<li><span title="${esc(x.domain)}">${esc(x.domain)}</span><b>${Number(x.count).toLocaleString()}</b></li>`).join("") || `<li class="hint">—</li>`;
    const clientList = (d.topClients || []).slice(0, 6).map((x) => `<li><span>${esc(x.name || x.ip)}</span><b>${Number(x.queries).toLocaleString()}</b></li>`).join("") || `<li class="hint">—</li>`;
    body.innerHTML = `
      <div class="v28-kpi-row">
        <div class="v28-kpi"><div class="lbl">${esc(provLbl)}</div><div class="val" style="color:${d.protectionEnabled ? "#34d399" : "#fbbf24"}">${d.protectionEnabled ? esc(t("v28DnsActive", "Active")) : esc(t("v28DnsPaused", "Paused"))}</div></div>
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
    } catch (_) {
      cachedIncidents = [];
    }
    renderIncidents();
  }

  function renderIncidents() {
    const listEl = document.getElementById("v28-inc-list");
    if (!listEl) return;
    if (!cachedIncidents.length) {
      listEl.innerHTML = `<div class="hint">${esc(t("v28IncEmpty", "No incidents logged yet. Outages are automatically grouped here, or click ＋ Log Incident to record one."))}</div>`;
      return;
    }
    listEl.innerHTML = cachedIncidents.slice(0, 12).map((inc) => {
      const sevCls = inc.severity === "critical" ? "err" : inc.severity === "warning" ? "warn" : "ok";
      const stCls = inc.status === "resolved" ? "ok" : "err";
      const stLbl = inc.status === "resolved" ? t("v28IncResolved", "Resolved") : t("v28IncOpen", "Open");
      const nodesHtml = (inc.affectedNodes || []).slice(0, 6).map((n) => `<span class="v24-pill" style="font-size:10px">${esc(n.label || n.id)}</span>`).join(" ");
      const dt = inc.startedAt ? (window.LanMapI18n?.formatTs?.(inc.startedAt) ?? inc.startedAt.replace("T", " ").replace("Z", " UTC")) : "";
      return `
        <div class="v28-inc-item" data-inc-id="${esc(inc.id)}">
          <div class="v28-inc-head">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
              <span class="v24-pill ${sevCls}">${esc(inc.severity)}</span>
              <span class="v24-pill ${stCls}">${esc(stLbl)}</span>
              <strong>${esc(inc.title)}</strong>
              <small class="hint">${esc(dt)}${inc.durationMin ? ` · ${inc.durationMin}m` : ""}</small>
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
    }).join("");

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
        const info = await fetchJson("/api/v25/update-check");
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
    if (!btn || btn.dataset.v28Bound) return;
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

  function getHeatLinkSuffix(link, a, b) {
    if (!heatLinesOn) return "";
    if (a?.online === false || b?.online === false) {
      return `(${t("offlineWord", "Offline")})`;
    }
    const latA = getInferredSwitchLatencyMs(a);
    const latB = getInferredSwitchLatencyMs(b);
    const vals = [latA, latB].filter((v) => v !== null);
    if (!vals.length) return "";
    const maxLat = Math.max(...vals);
    return `(${maxLat < 1 ? "<1" : Math.round(maxLat)}ms)`;
  }

  function styleHeatLink(path, link, a, b, isSel, baseStyle, tp) {
    if (!heatLinesOn || isSel || !path) return;
    const offline = a?.online === false || b?.online === false;
    if (offline) {
      path.setAttribute("stroke", "#ef4444");
      path.setAttribute("stroke-width", "2.6");
      path.setAttribute("stroke-dasharray", "6 4");
      path.setAttribute("stroke-opacity", "0.85");
      return;
    }
    const latA = getInferredSwitchLatencyMs(a) ?? 0;
    const latB = getInferredSwitchLatencyMs(b) ?? 0;
    const maxLat = Math.max(latA, latB);
    const mbps = tp ? (Number(tp.rxMbps || 0) + Number(tp.txMbps || 0)) : 0;

    let color = "#22c55e"; // < 5ms emerald
    if (maxLat >= 80) color = "#ef4444";
    else if (maxLat >= 25) color = "#f59e0b";
    else if (maxLat >= 5) color = "#38bdf8";

    // Scale stroke width smoothly with throughput (2.2px .. 6px)
    const baseW = Number(baseStyle?.width || 2.2);
    const heatW = mbps > 0 ? Math.min(6.2, Math.max(baseW + 0.6, 2.2 + Math.log10(mbps + 1) * 1.6)) : (maxLat >= 25 ? baseW + 1.0 : baseW + 0.4);
    path.setAttribute("stroke", color);
    path.setAttribute("stroke-width", heatW.toFixed(1));
    path.setAttribute("stroke-opacity", "0.95");
    if (maxLat >= 80) path.setAttribute("stroke-dasharray", "7 3");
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
})();
