/* LAN NOC v3.3.0 — AWS & Cloudflare Hybrid Cloud, Public IP/ASN Monitor,
 * Smart Plug Power-Cycle Automation, and Guest Wi-Fi / Device Asset QR Codes
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const AWS_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px"><rect x="2" y="2" width="20" height="20" rx="5" fill="#232F3E"/><text x="12" y="13.2" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="6.8">AWS</text><path d="M6 16.5c3.5 2 8.5 2 12 0" fill="none" stroke="#FF9900" stroke-width="1.8" stroke-linecap="round"/></svg>`;
  const CF_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px"><path d="M18.6 15.8H6.4a3.2 3.2 0 0 1-.4-6.37A4.8 4.8 0 0 1 15.2 8a3.6 3.6 0 0 1 3.4 7.8z" fill="#F38020"/></svg>`;

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = localStorage.getItem("lanmap_admin_token_v1");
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

  let _cloudCfg = null;
  let _cloudData = null;
  let _pubIpData = null;

  // ── 1. AWS & Cloudflare Settings Card (Cloud & Hybrid Bubble) ─────────────
  function mountCloudSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v33-cloud-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v33-cloud-card";
      card.dataset.v26Cat = "cloud";
      grid.appendChild(card);
    }
    const aws = (_cloudCfg && _cloudCfg.aws) || {};
    const cf = (_cloudCfg && _cloudCfg.cloudflare) || {};
    const cloudActive = Boolean(aws.enabled || cf.enabled);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${AWS_SVG} ${CF_SVG} ${esc(t("v33CloudTitle", "AWS & Cloudflare Tunnels / DNS"))}</h2>
          <span class="badge ${cloudActive ? "ok" : ""}" id="v33-cloud-badge">${esc(cloudActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v33-cloud-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v33CloudHint", "Monitor Amazon AWS (VPC CIDR overlaps, Site-to-Site VPNs, EC2 via SigV4) and Cloudflare Zero Trust Tunnels & DNS Zones."))}</p>
      <div style="font-size:14px;font-weight:700;color:var(--text);margin:10px 0 6px;display:flex;align-items:center;gap:7px">${AWS_SVG} ${esc(t("v37AwsSubHead", "Amazon AWS (Read-Only)"))}</div>
      <label class="chk" style="margin:2px 0 6px"><input type="checkbox" id="v33-aws-en" ${aws.enabled ? "checked" : ""} /><span>${esc(t("v33AwsEnable", "Enable AWS Integration"))}</span></label>
      <div class="v24-row">
        <input id="v33-aws-region" type="text" placeholder="eu-north-1" value="${esc(aws.enabled || aws.accessKey ? (aws.region || "") : "")}" style="width:115px" />
        <input id="v33-aws-ak" type="text" placeholder="${esc(t("v33AwsAkPh", "Access Key ID"))}" value="${esc(aws.accessKey || "")}" style="flex:1;min-width:130px" />
        <input id="v33-aws-sk" type="password" placeholder="${esc(aws.hasSecret ? t("v31AzureSecretSavedPh", "Secret (saved — leave blank)") : t("v33AwsSkPh", "Secret Access Key"))}" style="flex:1;min-width:130px" />
      </div>
      <div style="font-size:14px;font-weight:700;color:var(--text);margin:14px 0 6px;padding-top:12px;border-top:1px solid var(--border);display:flex;align-items:center;gap:7px">${CF_SVG} ${esc(t("v37CfSubHead", "Cloudflare Tunnels & DNS"))}</div>
      <label class="chk" style="margin:2px 0 6px"><input type="checkbox" id="v33-cf-en" ${cf.enabled ? "checked" : ""} /><span>${esc(t("v33CfEnable", "Enable Cloudflare Integration"))}</span></label>
      <div class="v24-row">
        <input id="v33-cf-acct" type="text" placeholder="${esc(t("v33CfAcctPh", "Account ID (for Tunnels)"))}" value="${esc(cf.accountId || "")}" style="flex:1;min-width:140px" />
        <input id="v33-cf-tok" type="password" placeholder="${esc(cf.hasToken ? t("v31AzureSecretSavedPh", "API Token (saved — leave blank)") : t("v33CfTokPh", "API Bearer Token"))}" style="flex:1;min-width:150px" />
      </div>
      <div class="hint" id="v33-cloud-msg" style="margin-top:6px"></div>
    `;

    card.querySelector("#v33-cloud-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v33-cloud-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v33/cloud/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            aws: {
              enabled: Boolean(card.querySelector("#v33-aws-en")?.checked),
              region: card.querySelector("#v33-aws-region")?.value?.trim() || "eu-north-1",
              accessKey: card.querySelector("#v33-aws-ak")?.value?.trim() || "",
              secretKey: card.querySelector("#v33-aws-sk")?.value?.trim() || "",
            },
            cloudflare: {
              enabled: Boolean(card.querySelector("#v33-cf-en")?.checked),
              accountId: card.querySelector("#v33-cf-acct")?.value?.trim() || "",
              apiToken: card.querySelector("#v33-cf-tok")?.value?.trim() || "",
            },
          }),
        });
        _cloudCfg = res.config || _cloudCfg;
        if (card.querySelector("#v33-aws-sk")) card.querySelector("#v33-aws-sk").value = "";
        if (card.querySelector("#v33-cf-tok")) card.querySelector("#v33-cf-tok").value = "";
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
        refreshCloudStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 2. AWS & Cloudflare Stats Card ────────────────────────────────────────
  function renderCloudStatsCard(data) {
    const grid = document.getElementById("stats-grid") || document.querySelector("#stats-view .stats-grid") || document.getElementById("stats-view");
    if (!grid) return;
    let card = document.getElementById("stats-v33-cloud-card");
    const aws = data?.aws || {};
    const cf = data?.cloudflare || {};
    const showAws = aws.enabled && aws.configured;
    const showCf = cf.enabled && cf.configured;
    if (!showAws && !showCf) {
      if (card) card.style.display = "none";
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "stats-v33-cloud-card";
      card.dataset.statsId = "v33-cloud";
      grid.appendChild(card);
    }
    card.style.display = "";

    let html = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h2 style="margin:0;display:flex;align-items:center;gap:6px">${showAws ? AWS_SVG : ""} ${showCf ? CF_SVG : ""} ${esc(t("v33CloudTitle", "AWS & Cloudflare Tunnels / DNS"))}</h2>
        <button type="button" class="btn xs" id="v33-cloud-refresh">🔄</button>
      </div>
    `;

    if (showAws) {
      const s = aws.summary || {};
      html += `<div style="font-size:11.5px;font-weight:700;margin:4px 0">${AWS_SVG} AWS (${esc(aws.region || "")}) — VPCs: ${s.vpcs || 0} · VPNs: ${s.vpnsUp || 0}/${s.vpns || 0} · EC2: ${s.ec2Running || 0}/${s.ec2s || 0}</div>`;
      if (aws.error) html += `<div class="hint" style="color:#f87171">❌ ${esc(trMsg(aws.error))}</div>`;
      for (const v of (aws.vpcs || []).slice(0, 6)) {
        const ov = (v.overlaps || []).length ? `<span style="color:#f87171;font-weight:700;margin-left:6px">⚠ ${esc(v.overlaps.join(", "))}</span>` : "";
        html += `<div style="font-size:11.5px;padding:3px 6px;border-radius:6px;background:rgba(148,163,184,.08);margin-bottom:3px"><a href="${esc(v.consoleUrl)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none;font-weight:600">${esc(v.id)} ↗</a> <span class="hint">${esc(v.cidr)} · ${esc(v.state)}</span>${ov}</div>`;
      }
      for (const e of (aws.ec2s || []).slice(0, 8)) {
        html += `<div style="font-size:11.5px;padding:3px 6px;border-radius:6px;background:rgba(148,163,184,.08);margin-bottom:3px;display:flex;justify-content:space-between"><a href="${esc(e.consoleUrl)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none;font-weight:600">${esc(e.id)} ↗ <span class="hint">${esc(e.type)} ${esc(e.privateIp || "")}</span></a><span style="color:${e.running ? "#34d399" : "#94a3b8"};font-weight:700">● ${esc(e.state)}</span></div>`;
      }
    }

    if (showCf) {
      const s = cf.summary || {};
      html += `<div style="font-size:11.5px;font-weight:700;margin:8px 0 4px">${CF_SVG} Cloudflare — Tunnels: ${s.tunnelsHealthy || 0}/${s.tunnels || 0} · Zones: ${s.zones || 0}</div>`;
      if (cf.error) html += `<div class="hint" style="color:#f87171">❌ ${esc(trMsg(cf.error))}</div>`;
      for (const tun of (cf.tunnels || []).slice(0, 8)) {
        html += `<div style="font-size:11.5px;padding:3px 6px;border-radius:6px;background:rgba(148,163,184,.08);margin-bottom:3px;display:flex;justify-content:space-between"><a href="${esc(tun.dashUrl)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none;font-weight:600">${esc(tun.name)} ↗ <span class="hint">(${tun.connectors} conn)</span></a><span style="color:${tun.healthy ? "#34d399" : "#f87171"};font-weight:700">● ${esc(tun.status)}</span></div>`;
      }
      for (const z of (cf.zones || []).slice(0, 8)) {
        html += `<div style="font-size:11.5px;padding:3px 6px;border-radius:6px;background:rgba(148,163,184,.08);margin-bottom:3px;display:flex;justify-content:space-between"><a href="${esc(z.dashUrl)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none;font-weight:600">${esc(z.name)} ↗</a><span class="hint">${esc(z.status)}</span></div>`;
      }
    }

    card.innerHTML = html;
    card.querySelector("#v33-cloud-refresh")?.addEventListener("click", () => refreshCloudStats());
  }

  // ── 3. Public IPv4 / IPv6, ASN & ISP Rotation Monitor (Stats Card) ────────
  function renderPublicIpCard(data) {
    const grid = document.getElementById("stats-grid") || document.querySelector("#stats-view .stats-grid") || document.getElementById("stats-view");
    if (!grid || !data || !data.ok) return;
    let card = document.getElementById("stats-v33-pubip-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "stats-v33-pubip-card";
      card.dataset.statsId = "v33-pubip";
      grid.appendChild(card);
    }
    const hist = (data.history || []).slice(0, 5);
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h2 style="margin:0">🌍 ${esc(t("v33PubIpTitle", "Public IP, ASN & ISP History"))}</h2>
        <button type="button" class="btn xs" id="v33-pubip-refresh">🔄</button>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px">
        ${data.ipv4 ? `<span class="badge ok">IPv4: <b>${esc(data.ipv4)}</b></span>` : ""}
        ${data.ipv6 ? `<span class="badge">IPv6: <b>${esc(data.ipv6)}</b></span>` : ""}
        ${data.org ? `<span class="badge">${esc(data.org)}</span>` : ""}
        ${data.location ? `<span class="badge">📍 ${esc(data.location)}</span>` : ""}
      </div>
      ${data.rdns ? `<div class="hint" style="margin-bottom:4px">rDNS: <code>${esc(data.rdns)}</code></div>` : ""}
      ${hist.length > 1 ? `<div class="hint" style="font-weight:700;margin-top:4px">${esc(t("v33PubIpHist", "Recent IP Changes"))}:</div>` + hist.map((h) => `<div class="hint" style="font-size:11px">${esc(h.ts)} · <b>${esc(h.ipv4 || "")}</b> ${esc(h.org || "")}</div>`).join("") : ""}
    `;
    card.querySelector("#v33-pubip-refresh")?.addEventListener("click", () => refreshPublicIp());
  }

  // ── 4. Smart Plug Power-Cycle Automation Card (Automation Bubble) ─────────
  function mountPowerCycleCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v33-power-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v33-power-card";
      card.dataset.v26Cat = "automation";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🔌 ${esc(t("v33PowerTitle", "Smart Plug Power-Cycle Automation"))}</h2>
      </div>
      <p class="hint">${esc(t("v33PowerHint", "Safely hard power-cycle a hung modem, ONT, or server via a Shelly Gen1/Gen2 smart plug IP or a Home Assistant switch entity."))}</p>
      <div class="v24-row">
        <select id="v33-pwr-kind" style="width:155px">
          <option value="shelly">Shelly Smart Plug (IP)</option>
          <option value="ha">Home Assistant (switch.*)</option>
        </select>
        <input id="v33-pwr-target" type="text" placeholder="192.168.0.85 / switch.modem_plug" style="flex:1;min-width:160px" />
        <input id="v33-pwr-delay" type="number" min="2" max="30" value="5" style="width:62px" title="Seconds OFF" />
        <button type="button" class="btn xs primary" id="v33-pwr-go">⚡ ${esc(t("v33PowerBtn", "Power-Cycle"))}</button>
      </div>
      <div class="hint" id="v33-pwr-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v33-pwr-go")?.addEventListener("click", async () => {
      const target = card.querySelector("#v33-pwr-target")?.value?.trim() || "";
      const kind = card.querySelector("#v33-pwr-kind")?.value || "shelly";
      const delaySec = Number(card.querySelector("#v33-pwr-delay")?.value || 5);
      if (!target) return;
      if (!confirm(`${t("v33PowerConfirm", "Power-cycle")} ${target} (${delaySec}s OFF)?`)) return;
      const msg = card.querySelector("#v33-pwr-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v33/power-cycle", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ kind, target, delaySec }),
        });
        if (msg) msg.textContent = `✅ ${t("v33PowerOk", "Power-cycle triggered")} (${res.kind}, ${res.delaySec}s)`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 5. Guest Wi-Fi & Device Asset QR Code Card (Automation Bubble) ────────
  function mountQrCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v33-qr-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v33-qr-card";
      card.dataset.v26Cat = "automation";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📱 ${esc(t("v33QrTitle", "Guest Wi-Fi & Device Asset QR Codes"))}</h2>
      </div>
      <p class="hint">${esc(t("v33QrHint", "Generate printable Guest Wi-Fi QR cards for visitors or printable Device Asset QR stickers that jump straight to any node in LAN NOC."))}</p>
      <div class="v24-row">
        <input id="v33-qr-ssid" type="text" placeholder="${esc(t("v33QrSsidPh", "Wi-Fi Network Name (SSID)"))}" style="flex:1;min-width:140px" />
        <input id="v33-qr-pass" type="text" placeholder="${esc(t("v33QrPassPh", "Wi-Fi Password"))}" style="flex:1;min-width:140px" />
        <button type="button" class="btn xs primary" id="v33-qr-wifi-btn">🖨 ${esc(t("v33QrWifiBtn", "Print Wi-Fi Card"))}</button>
      </div>
      <div class="v24-row" style="margin-top:6px">
        <button type="button" class="btn xs" id="v33-qr-assets-btn">🏷 ${esc(t("v33QrAssetsBtn", "Print All Device Asset QR Stickers"))}</button>
      </div>
    `;

    const qrImgUrl = (txt) => `https://api.qrserver.com/v1/create-qr-code/?size=180x180&data=${encodeURIComponent(txt)}`;

    card.querySelector("#v33-qr-wifi-btn")?.addEventListener("click", () => {
      const ssid = card.querySelector("#v33-qr-ssid")?.value?.trim() || "";
      const pass = card.querySelector("#v33-qr-pass")?.value?.trim() || "";
      if (!ssid) return;
      const payload = `WIFI:T:${pass ? "WPA" : "nopass"};S:${ssid};P:${pass};;`;
      const w = window.open("", "_blank", "width=460,height=560");
      if (!w) return;
      w.document.write(`<!doctype html><html><head><title>Wi-Fi Guest Card</title><style>body{font-family:system-ui,sans-serif;text-align:center;padding:32px;background:#fff;color:#0f172a}.card{border:2px solid #0f172a;border-radius:16px;padding:24px;display:inline-block}code{background:#f1f5f9;padding:3px 8px;border-radius:6px;font-size:15px}</style></head><body><div class="card"><h2>📶 Guest Wi-Fi</h2><img src="${qrImgUrl(payload)}" width="180" height="180" alt="QR" /><p><b>SSID:</b> <code>${esc(ssid)}</code></p>${pass ? `<p><b>Password:</b> <code>${esc(pass)}</code></p>` : ""}<button onclick="window.print()" style="margin-top:10px;padding:8px 16px">Print</button></div></body></html>`);
      w.document.close();
    });

    card.querySelector("#v33-qr-assets-btn")?.addEventListener("click", () => {
      const topo = window.LanMapApp?.getData?.() || window.topologyData || {};
      const nodes = (topo.nodes || []).slice(0, 48);
      const origin = window.location.origin;
      const w = window.open("", "_blank", "width=860,height=720");
      if (!w) return;
      const cards = nodes.map((n) => {
        const url = `${origin}/#focus=${encodeURIComponent(n.id || "")}`;
        const ip = n.ip || (n.ips && n.ips[0]) || "";
        return `<div class="lbl"><img src="${qrImgUrl(url)}" width="84" height="84" /><div><b>${esc(n.label || n.name || n.id)}</b><div>${esc(ip)}</div><small>${esc(n.room || n.category || "")}</small></div></div>`;
      }).join("");
      w.document.write(`<!doctype html><html><head><title>LAN NOC Asset QR Labels</title><style>body{font-family:system-ui,sans-serif;padding:16px;background:#fff;color:#0f172a}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.lbl{border:1px dashed #64748b;border-radius:8px;padding:8px;display:flex;gap:8px;align-items:center;font-size:11px;break-inside:avoid}</style></head><body><div style="margin-bottom:12px"><button onclick="window.print()">🖨 Print Asset Labels (${nodes.length})</button></div><div class="grid">${cards}</div></body></html>`);
      w.document.close();
    });
  }

  async function loadCloudConfig() {
    try {
      const j = await fetchJson("/api/v33/cloud/config");
      _cloudCfg = j.config || {};
      mountCloudSettingsCard();
    } catch (_) {}
  }

  async function refreshCloudStats() {
    try {
      const d = await fetchJson("/api/v33/cloud");
      _cloudData = d;
      renderCloudStatsCard(d);
    } catch (_) {}
  }

  async function refreshPublicIp() {
    try {
      const d = await fetchJson("/api/v33/public-ip");
      _pubIpData = d;
      renderPublicIpCard(d);
    } catch (_) {}
  }

  function refreshLanguage() {
    mountCloudSettingsCard();
    mountPowerCycleCard();
    mountQrCard();
    if (_cloudData) renderCloudStatsCard(_cloudData);
    if (_pubIpData) renderPublicIpCard(_pubIpData);
  }

  window.LanMapV33 = { refreshLanguage, refreshCloudStats, refreshPublicIp };

  function boot() {
    loadCloudConfig();
    mountPowerCycleCard();
    mountQrCard();
    refreshCloudStats();
    refreshPublicIp();
    document.getElementById("tab-stats")?.addEventListener("click", () => { refreshCloudStats(); refreshPublicIp(); });
    document.getElementById("tab-settings")?.addEventListener("click", () => { loadCloudConfig(); mountPowerCycleCard(); mountQrCard(); });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
