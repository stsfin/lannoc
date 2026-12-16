/* LAN NOC v3.8.0 — OpenWrt / OPNsense / pfSense / VyOS API,
 * Remote Site Agent, Alert Routing + Quiet Hours (Slack/Teams/Ntfy/Gotify),
 * IPAM Pro (Utilization, Next Free IP, NetBox CSV), Ping & Jitter Matrix,
 * and Visual Network Change Feed ("What Changed?").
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

  let _fwCfg = null;
  let _fwData = null;
  let _alertCfg = null;
  let _agents = [];
  let _pingData = null;
  let _changesData = null;
  let _changesPage = 1;
  let _changesShowAll = false;
  let _changesQuery = "";

  // ── 1. OpenWrt / OPNsense / pfSense / VyOS Settings Card (Routers Bubble) ─
  function mountFwSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v38-fw-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v38-fw-card";
      card.dataset.v26Cat = "network";
      grid.appendChild(card);
    }
    const c = _fwCfg || {};
    const active = Boolean(c.enabled);
    const plat = c.platform || "openwrt";
    const portPh = c.https !== false ? "443" : "80";
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🛡️ ${esc(t("v38FwTitle", "OpenWrt, OPNsense, pfSense & VyOS API"))}</h2>
          <span class="badge ${active ? "ok" : ""}" id="v38-fw-badge">${esc(active ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v38-fw-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v38-fw-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v38FwHint", "Connect directly to OpenWrt (/ubus JSON-RPC), OPNsense (REST API Key/Secret), pfSense (REST API v1/v2), or VyOS (HTTPS /show API) for live version, interface, and gateway telemetry."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v38-fw-en" ${active ? "checked" : ""} /><span>${esc(t("v38FwEnable", "Enable Router / Firewall API Telemetry"))}</span></label>
      <div class="v24-row">
        <select id="v38-fw-plat" style="width:170px">
          <option value="openwrt" ${plat === "openwrt" ? "selected" : ""}>OpenWrt (ubus)</option>
          <option value="opnsense" ${plat === "opnsense" ? "selected" : ""}>OPNsense (REST)</option>
          <option value="pfsense" ${plat === "pfsense" ? "selected" : ""}>pfSense (REST)</option>
          <option value="vyos" ${plat === "vyos" ? "selected" : ""}>VyOS (HTTPS API)</option>
        </select>
        <input id="v38-fw-host" type="text" placeholder="192.168.1.1" value="${esc(c.host || "")}" style="flex:1;min-width:140px" />
        <input id="v38-fw-port" type="number" min="1" max="65535" placeholder="${portPh}" value="${esc(c.host && c.port ? c.port : "")}" style="width:78px" />
        <label class="chk" style="margin:0"><input type="checkbox" id="v38-fw-https" ${c.https !== false ? "checked" : ""} /><span>HTTPS</span></label>
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v38-fw-user" type="text" placeholder="${esc(t("v38FwUserPh", "Username / API Key"))}" value="${esc(c.username || "")}" style="flex:1;min-width:150px" />
        <input id="v38-fw-sec" type="password" placeholder="${esc(c.hasSecret ? t("v31AzureSecretSavedPh", "Secret / Password (saved)") : t("v38FwSecPh", "Password / API Secret / VyOS Key"))}" style="flex:1.2;min-width:170px" />
      </div>
      <div class="hint" id="v38-fw-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v38-fw-https")?.addEventListener("change", (ev) => {
      const pEl = card.querySelector("#v38-fw-port");
      if (!pEl) return;
      const on = Boolean(ev.target.checked);
      pEl.placeholder = on ? "443" : "80";
      if (pEl.value === "80" && on) pEl.value = "443";
      else if (pEl.value === "443" && !on) pEl.value = "80";
    });
    const collect = () => {
      const useHttps = Boolean(card.querySelector("#v38-fw-https")?.checked);
      return {
        enabled: Boolean(card.querySelector("#v38-fw-en")?.checked),
        platform: card.querySelector("#v38-fw-plat")?.value || "openwrt",
        host: card.querySelector("#v38-fw-host")?.value?.trim() || "",
        port: Number(card.querySelector("#v38-fw-port")?.value || (useHttps ? 443 : 80)),
        https: useHttps,
        username: card.querySelector("#v38-fw-user")?.value?.trim() || "",
        secret: card.querySelector("#v38-fw-sec")?.value?.trim() || "",
      };
    };
    card.querySelector("#v38-fw-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v38-fw-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v38/fw/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        _fwCfg = res.config || _fwCfg;
        mountFwSettingsCard();
        const m2 = document.querySelector("#settings-v38-fw-card #v38-fw-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
        refreshFwStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelector("#v38-fw-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v38-fw-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v38/fw/test", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        if (msg) msg.textContent = `✅ ${res.hostname || res.platform} (${res.version || "OK"}) · ${(res.interfaces || []).length} interfaces`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  function renderFwStatsCard(data) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v38-fw-stats-card");
    if (!data || !data.enabled) {
      if (card) card.remove();
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.id = "v38-fw-stats-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    if (data.error) {
      card.innerHTML = `<div class="settings-card-head"><h3>🛡️ ${esc(t("v38FwTitle", "OpenWrt / OPNsense / pfSense / VyOS"))}</h3></div><p class="hint">❌ ${esc(data.error)}</p>`;
      return;
    }
    const ifRows = (data.interfaces || []).slice(0, 8).map((i) =>
      `<div style="display:flex;justify-content:space-between;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
        <span>${i.up ? "🟢" : "⚪"} <b>${esc(i.name)}</b> <span class="hint">${esc(i.proto || "")}</span></span>
        <code>${esc(i.ip || "—")}</code>
      </div>`
    ).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🛡️ ${esc(data.hostname || data.platform)} <span class="badge ok">${esc(String(data.platform || "").toUpperCase())}</span></h3>
        <span class="hint">${esc(data.version || "")}</span>
      </div>
      ${data.memPct != null ? `<div class="hint" style="margin-bottom:6px">RAM: <b>${data.memPct}%</b>${data.load?.length ? ` · Load: <b>${data.load.join(" / ")}</b>` : ""}</div>` : ""}
      ${ifRows || `<div class="hint">—</div>`}
    `;
  }

  // ── 2. Remote Site Agent Card (Discovery Bubble) ──────────────────────────
  function mountAgentSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v38-agent-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v38-agent-card";
      card.dataset.v26Cat = "discovery";
      grid.appendChild(card);
    }
    const onlineCnt = (_agents || []).filter((a) => a.online).length;
    const rows = (_agents || []).map((a) =>
      `<div style="display:flex;justify-content:space-between;padding:4px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span>${a.online ? "🟢" : "⚪"} <b>${esc(a.site)}</b> · ${esc(a.hostname)} (${a.hostCount} hosts)</span>
        <span class="hint">${esc(a.lastSeen || "")}</span>
      </div>`
    ).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🛰️ ${esc(t("v38AgentTitle", "Remote Site Push Agent (lannoc-agent.py)"))}</h2>
          <span class="badge ${onlineCnt > 0 ? "ok" : ""}">${onlineCnt > 0 ? `${onlineCnt} ${esc(t("v35OnlineLbl", "online"))}` : esc(t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v38-agent-dl">⬇ ${esc(t("v38AgentDlBtn", "Download Agent"))}</button>
      </div>
      <p class="hint">${esc(t("v38AgentHint", "Drop this zero-dependency Python script onto any remote Raspberry Pi, branch Linux server, or cloud VM behind NAT to push local subnet discoveries to LAN NOC over HTTPS + API Key."))}</p>
      <div class="v24-row">
        <input id="v38-agent-site" type="text" placeholder="${esc(t("v38AgentSitePh", "Site name (e.g. Branch-Office)"))}" style="flex:1;min-width:180px" />
        <button type="button" class="btn xs" id="v38-agent-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      ${rows ? `<div style="margin-top:8px;display:flex;flex-direction:column;gap:4px">${rows}</div>` : ""}
    `;
    card.querySelector("#v38-agent-dl")?.addEventListener("click", () => {
      const site = card.querySelector("#v38-agent-site")?.value?.trim() || "Branch-Office";
      window.open(`/api/v38/agent/download?site=${encodeURIComponent(site)}`, "_blank");
    });
    card.querySelector("#v38-agent-refresh")?.addEventListener("click", loadAgents);
  }

  // ── 3. Alert Routing & Quiet Hours Card (Alerts & Backups Bubble) ─────────
  function mountAlertRoutingCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v38-alerts-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v38-alerts-card";
      card.dataset.v26Cat = "backups";
      grid.appendChild(card);
    }
    const c = _alertCfg || {};
    const active = Boolean(c.enabled);
    const preset = c.preset || "slack";
    const ev = c.events || {};
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>📣 ${esc(t("v38AlertTitle", "Alert Routing, Quiet Hours & Native Presets"))}</h2>
          <span class="badge ${active ? "ok" : ""}">${esc(active ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v38-al-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v38-al-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v38AlertHint", "Route alerts with native payloads for Slack, Microsoft Teams, Ntfy, Gotify, or Discord — with Quiet Hours suppression and critical-outage bypass."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v38-al-en" ${active ? "checked" : ""} /><span>${esc(t("v38AlertEnable", "Enable Routed Alert Channel"))}</span></label>
      <div class="v24-row">
        <select id="v38-al-preset" style="width:170px">
          <option value="slack" ${preset === "slack" ? "selected" : ""}>Slack</option>
          <option value="teams" ${preset === "teams" ? "selected" : ""}>Microsoft Teams</option>
          <option value="ntfy" ${preset === "ntfy" ? "selected" : ""}>Ntfy</option>
          <option value="gotify" ${preset === "gotify" ? "selected" : ""}>Gotify</option>
          <option value="discord" ${preset === "discord" ? "selected" : ""}>Discord</option>
          <option value="generic" ${preset === "generic" ? "selected" : ""}>Generic JSON</option>
        </select>
        <input id="v38-al-url" type="text" placeholder="https://ntfy.sh/my-topic or Webhook URL" value="${esc(c.url || "")}" style="flex:1.4;min-width:190px" />
        <input id="v38-al-tok" type="password" placeholder="${esc(c.hasToken ? t("v36GitTokenSavedPh", "Token (saved)") : t("v38AlertTokPh", "Token (optional, Ntfy/Gotify)"))}" style="flex:1;min-width:140px" />
      </div>
      <div class="v24-row" style="margin-top:8px;gap:12px">
        <label class="chk"><input type="checkbox" id="v38-al-qen" ${c.quietEnabled ? "checked" : ""} /><span>${esc(t("v38AlertQuiet", "Quiet Hours"))}</span></label>
        <input id="v38-al-qs" type="time" value="${esc(c.quietStart || "22:00")}" style="width:110px" />
        <span class="hint">→</span>
        <input id="v38-al-qe" type="time" value="${esc(c.quietEnd || "07:00")}" style="width:110px" />
        <label class="chk"><input type="checkbox" id="v38-al-byp" ${c.bypassCritical !== false ? "checked" : ""} /><span>${esc(t("v38AlertBypass", "Bypass for Critical Outages"))}</span></label>
      </div>
      <div class="v24-row" style="margin-top:6px;gap:12px">
        <label class="chk"><input type="checkbox" id="v38-ev-out" ${ev.outage !== false ? "checked" : ""} /><span>${esc(t("v38EvOutage", "Outages"))}</span></label>
        <label class="chk"><input type="checkbox" id="v38-ev-mac" ${ev.unknownMac !== false ? "checked" : ""} /><span>${esc(t("v38EvMac", "Unknown MACs"))}</span></label>
        <label class="chk"><input type="checkbox" id="v38-ev-ssl" ${ev.sslExpiry !== false ? "checked" : ""} /><span>${esc(t("v38EvSsl", "SSL Expiry"))}</span></label>
        <label class="chk"><input type="checkbox" id="v38-ev-drf" ${ev.drift !== false ? "checked" : ""} /><span>${esc(t("v38EvDrift", "Baseline Drift"))}</span></label>
      </div>
      <div class="hint" id="v38-al-msg" style="margin-top:6px"></div>
    `;
    const collect = () => ({
      enabled: Boolean(card.querySelector("#v38-al-en")?.checked),
      preset: card.querySelector("#v38-al-preset")?.value || "slack",
      url: card.querySelector("#v38-al-url")?.value?.trim() || "",
      token: card.querySelector("#v38-al-tok")?.value?.trim() || "",
      quietEnabled: Boolean(card.querySelector("#v38-al-qen")?.checked),
      quietStart: card.querySelector("#v38-al-qs")?.value || "22:00",
      quietEnd: card.querySelector("#v38-al-qe")?.value || "07:00",
      bypassCritical: Boolean(card.querySelector("#v38-al-byp")?.checked),
      events: {
        outage: Boolean(card.querySelector("#v38-ev-out")?.checked),
        unknownMac: Boolean(card.querySelector("#v38-ev-mac")?.checked),
        sslExpiry: Boolean(card.querySelector("#v38-ev-ssl")?.checked),
        drift: Boolean(card.querySelector("#v38-ev-drf")?.checked),
      },
    });
    card.querySelector("#v38-al-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v38-al-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v38/alerts/routing", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        _alertCfg = res.config || _alertCfg;
        mountAlertRoutingCard();
        const m2 = document.querySelector("#settings-v38-alerts-card #v38-al-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelector("#v38-al-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v38-al-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v38/alerts/test-channel", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        if (msg) msg.textContent = `✅ Sent via ${res.preset} (HTTP ${res.status})`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 4. IPAM Pro Bar (Utilization, Next Free IP, NetBox CSV) ───────────────
  async function refreshIpamProBar() {
    const view = document.getElementById("ipam-view");
    if (!view) return;
    let bar = document.getElementById("v38-ipam-pro-bar");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "v38-ipam-pro-bar";
      bar.className = "settings-card";
      bar.style.cssText = "max-width:1240px;margin:0 auto 14px;box-sizing:border-box";
      view.prepend(bar);
    }
    try {
      const d = await fetchJson("/api/v38/ipam/summary");
      const subs = d.subnets || [];
      const conflicts = d.conflicts || [];
      const flaps = d.macFlaps || [];
      const subHtml = subs.map((s) => `
        <div style="flex:1;min-width:220px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface)">
          <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px">
            <b>${esc(s.cidr)}</b>
            <span>${s.used}/${s.size ?? 254} (${s.pct}%)</span>
          </div>
          <div style="height:6px;border-radius:99px;background:rgba(148,163,184,.2);overflow:hidden;margin-bottom:6px">
            <div style="height:100%;width:${Math.min(100, s.pct)}%;background:${s.pct > 85 ? "#ef4444" : s.pct > 65 ? "#f59e0b" : "#22c55e"}"></div>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;font-size:11px">
            <span class="hint">${esc(t("v38IpamNextFree", "Next free"))}: <code>${esc(s.nextFreeIp || "—")}</code></span>
            ${s.nextFreeIp ? `<button type="button" class="btn xs v38-ipam-alloc" data-ip="${esc(s.nextFreeIp)}">⚡ ＋</button>` : ""}
          </div>
        </div>
      `).join("");
      const warnHtml = (conflicts.length || flaps.length)
        ? `<div style="margin-top:8px;font-size:11.5px;color:#fbbf24">⚠️ ${conflicts.length ? `${esc(t("v38IpamConflicts", "IP Conflicts"))}: ${conflicts.map((c) => `${esc(c.ip)} (${esc(c.devices.join(", "))})`).join(" · ")}` : ""} ${flaps.length ? `${esc(t("v38IpamMacFlaps", "Duplicate MACs"))}: ${flaps.map((f) => `${esc(f.mac)} → ${esc(f.ips.join("/"))}`).join(" · ")}` : ""}</div>`
        : "";
      bar.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:8px">
          <h2>🔢 ${esc(t("v38IpamProTitle", "IPAM Pro — Utilization, Next Free IP & NetBox CSV"))}</h2>
          <div style="display:flex;gap:6px">
            <a href="/api/v38/ipam/netbox.csv" class="btn xs" style="text-decoration:none">⬇ NetBox CSV</a>
            <button type="button" class="btn xs" id="v38-ipam-imp">⬆ ${esc(t("v38IpamImpBtn", "Import CSV"))}</button>
            <input type="file" id="v38-ipam-file" accept=".csv,text/csv" style="display:none" />
          </div>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap">${subHtml || `<span class="hint">—</span>`}</div>
        ${warnHtml}
        <div class="hint" id="v38-ipam-msg" style="margin-top:4px"></div>
      `;
      bar.querySelectorAll(".v38-ipam-alloc").forEach((b) => {
        b.addEventListener("click", () => {
          const ip = b.dataset.ip;
          if (navigator.clipboard) navigator.clipboard.writeText(ip).catch(() => {});
          const m = bar.querySelector("#v38-ipam-msg");
          if (m) m.textContent = `⚡ ${t("v38IpamCopied", "Next free IP copied")}: ${ip}`;
        });
      });
      const fileIn = bar.querySelector("#v38-ipam-file");
      bar.querySelector("#v38-ipam-imp")?.addEventListener("click", () => fileIn?.click());
      fileIn?.addEventListener("change", async () => {
        const f = fileIn.files?.[0];
        if (!f) return;
        const txt = await f.text();
        const m = bar.querySelector("#v38-ipam-msg");
        if (m) m.textContent = t("v24Loading", "Loading…");
        try {
          const res = await fetchJson("/api/v38/ipam/import-csv", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ csv: txt }) });
          if (m) m.textContent = `✅ Imported: +${res.added} added, ${res.updated} updated.`;
          refreshIpamProBar();
        } catch (e) {
          if (m) m.textContent = "❌ " + trMsg(e.message);
        }
      });
    } catch (_) {}
  }

  // ── 5. Continuous Ping & Jitter Matrix (Stats Card) ───────────────────────
  function renderPingMatrixCard(d) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v38-ping-matrix-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v38-ping-matrix-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const rows = (d?.targets || []).map((r) => {
      const col = r.ms == null ? "#ef4444" : r.ms < 15 ? "#22c55e" : r.ms < 60 ? "#f59e0b" : "#ef4444";
      const vals = (r.history || []).map((v) => (v == null ? 0 : Number(v)));
      const maxV = Math.max(1, ...vals);
      const pts = vals.map((v, idx) => `${(vals.length <= 1 ? 24 : (idx / (vals.length - 1)) * 48).toFixed(1)},${(14 - (v / maxV) * 12).toFixed(1)}`).join(" ");
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><b>${esc(r.label)}</b> <span class="hint">(${esc(r.ip)})</span></span>
        <span style="display:flex;align-items:center;gap:6px;flex-shrink:0">
          <svg width="48" height="16" viewBox="0 0 48 16"><polyline fill="none" stroke="${col}" stroke-width="1.5" points="${pts}"/></svg>
          <span class="badge" style="color:${col};border-color:${col};min-width:52px;text-align:center">${r.ms == null ? "LOSS" : `${r.ms}ms`}</span>
          <span class="hint" style="min-width:44px;text-align:right">±${r.jitterMs}ms</span>
        </span>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🎯 ${esc(t("v38PingTitle", "Live Ping & Jitter Matrix"))}</h3>
        <button type="button" class="btn xs" id="v38-ping-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      ${rows || `<div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`}
    `;
    card.querySelector("#v38-ping-refresh")?.addEventListener("click", refreshPingMatrix);
  }

  // ── 6. Visual Network Change Feed ("What Changed?") ───────────────────────
  function renderChangesCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v38-changes-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v38-changes-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const all = (_changesData?.events || []);
    const pageSize = 10;
    const totalPages = Math.max(1, Math.ceil(all.length / pageSize));
    if (_changesPage > totalPages) _changesPage = totalPages;
    if (_changesPage < 1) _changesPage = 1;
    const slice = _changesShowAll ? all : all.slice((_changesPage - 1) * pageSize, _changesPage * pageSize);
    const rows = slice.map((e) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
          <span class="badge" style="font-size:10px">${esc(e.kind)}</span>
          ${e.label ? `<b>${esc(e.label)}</b> · ` : ""}${esc(e.message)}
        </span>
        <span class="hint" style="flex-shrink:0">${esc(e.ts)}</span>
      </div>
    `).join("");
    const pager = all.length > pageSize
      ? `<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-top:8px;padding-top:6px;border-top:1px solid var(--border);font-size:11.5px">
          <div style="display:flex;align-items:center;gap:6px">
            ${_changesShowAll ? "" : `<button type="button" class="btn xs" id="v38-ch-prev" ${_changesPage <= 1 ? "disabled" : ""}>◀</button>
            <span class="hint">${esc(t("v27SvcPage", "Page"))} ${_changesPage} / ${totalPages} (${all.length})</span>
            <button type="button" class="btn xs" id="v38-ch-next" ${_changesPage >= totalPages ? "disabled" : ""}>▶</button>`}
          </div>
          <button type="button" class="btn xs" id="v38-ch-all">${esc(_changesShowAll ? t("v27SvcPaginate", "10 / page") : `${t("v27SvcShowAll", "Show All")} (${all.length})`)}</button>
        </div>`
      : "";
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📜 ${esc(t("v38ChangesTitle", "Network Change Feed (30d)"))}</h3>
        <div style="display:flex;gap:6px;align-items:center">
          <input id="v38-ch-q" type="text" placeholder="${esc(t("v38ChangesFilterPh", "Filter…"))}" value="${esc(_changesQuery)}" style="width:120px" />
          <button type="button" class="btn xs" id="v38-ch-ref">🔄</button>
        </div>
      </div>
      ${rows || `<div class="hint">${esc(t("v38NoChanges", "No network changes recorded in the last 30 days."))}</div>`}
      ${pager}
    `;
    card.querySelector("#v38-ch-ref")?.addEventListener("click", () => {
      _changesQuery = card.querySelector("#v38-ch-q")?.value?.trim() || "";
      refreshChanges();
    });
    card.querySelector("#v38-ch-q")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        _changesQuery = ev.target.value.trim();
        refreshChanges();
      }
    });
    card.querySelector("#v38-ch-prev")?.addEventListener("click", () => { _changesPage = Math.max(1, _changesPage - 1); renderChangesCard(); });
    card.querySelector("#v38-ch-next")?.addEventListener("click", () => { _changesPage = Math.min(totalPages, _changesPage + 1); renderChangesCard(); });
    card.querySelector("#v38-ch-all")?.addEventListener("click", () => { _changesShowAll = !_changesShowAll; renderChangesCard(); });
  }

  async function loadAgents() {
    try {
      const r = await fetchJson("/api/v38/agents");
      _agents = r.agents || [];
      mountAgentSettingsCard();
    } catch (_) {}
  }

  async function loadConfigs() {
    try {
      const [fw, al, ag] = await Promise.all([
        fetchJson("/api/v38/fw/config"),
        fetchJson("/api/v38/alerts/routing"),
        fetchJson("/api/v38/agents"),
      ]);
      _fwCfg = fw.config || {};
      _alertCfg = al.config || {};
      _agents = ag.agents || [];
      mountFwSettingsCard();
      mountAlertRoutingCard();
      mountAgentSettingsCard();
    } catch (_) {}
  }

  async function refreshFwStats() {
    try {
      _fwData = await fetchJson("/api/v38/fw/status");
      renderFwStatsCard(_fwData);
    } catch (_) {}
  }

  async function refreshPingMatrix() {
    try {
      _pingData = await fetchJson("/api/v38/ping-matrix");
      renderPingMatrixCard(_pingData);
    } catch (_) {}
  }

  async function refreshChanges() {
    try {
      _changesData = await fetchJson(`/api/v38/changes?days=30&q=${encodeURIComponent(_changesQuery)}`);
      renderChangesCard();
    } catch (_) {}
  }

  function refreshLanguage() {
    mountFwSettingsCard();
    mountAlertRoutingCard();
    mountAgentSettingsCard();
    if (_fwData) renderFwStatsCard(_fwData);
    if (_pingData) renderPingMatrixCard(_pingData);
    if (_changesData) renderChangesCard();
    refreshIpamProBar();
  }

  window.LanMapV38 = { refreshLanguage, refreshPingMatrix, refreshChanges, refreshIpamProBar, refreshFwStats };

  function boot() {
    loadConfigs();
    refreshFwStats();
    refreshPingMatrix();
    refreshChanges();
    document.getElementById("tab-settings")?.addEventListener("click", loadConfigs);
    document.getElementById("tab-stats")?.addEventListener("click", () => { refreshFwStats(); refreshPingMatrix(); refreshChanges(); });
    document.getElementById("tab-ipam")?.addEventListener("click", refreshIpamProBar);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
