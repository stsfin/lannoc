/* Z9 Control Center — AWS and Cloudflare: the settings card and the card on the Stats page. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, errorText, toast } = window.LanMapCore;

  const AWS_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px;color:var(--accent,currentColor)"><rect x="2" y="2" width="20" height="20" rx="5" fill="none" stroke="currentColor" stroke-width="1.6" opacity=".85"/><text x="12" y="13.2" text-anchor="middle" fill="currentColor" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="6.4">AWS</text><path d="M6 16.8c3.5 1.8 8.5 1.8 12 0" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>`;
  const CF_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px;color:var(--accent,currentColor)"><path d="M18.6 15.8H6.4a3.2 3.2 0 0 1-.4-6.37A4.8 4.8 0 0 1 15.2 8a3.6 3.6 0 0 1 3.4 7.8z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>`;
  let _cloudCfg = null;
  let _cloudErr = "";
  let _cloudData = null;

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
        <button type="button" class="btn xs primary" id="v33-cloud-save" ${_cloudCfg ? "" : "disabled"}>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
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
      <div class="hint" id="v33-cloud-msg" style="margin-top:6px">${esc(_cloudErr)}</div>
    `;

    card.querySelector("#v33-cloud-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v33-cloud-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v33/cloud/config", {
          method: "POST",
          headers: authHeaders(),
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
        if (msg) msg.textContent = `${t("v24SavedOk", "✓ Saved.")} ${t("v24Testing", "Testing…")}`;
        // The answer of the services shows at once whether the keys work.
        const d = await refreshCloudStats(true);
        const wrong = [d.aws, d.cloudflare].flatMap((x) => (x?.enabled ? [...(x.errors || []), ...(x.error ? [x] : [])] : []));
        const lines = [...new Set(wrong.map(errorText))];
        if (msg) msg.textContent = [t("v24SavedOk", "✓ Saved."), ...(lines.length ? lines.map((x) => `❌ ${x}`) : d.aws?.configured || d.cloudflare?.configured ? [`✅ ${t("v31AzureConnected", "Connected")}`] : [])].join(" ");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
  }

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

    const row = (url, name, small, right, ok) => `<div style="font-size:11.5px;padding:3px 6px;border-radius:6px;background:rgba(148,163,184,.08);margin-bottom:3px;display:flex;justify-content:space-between;gap:8px"><span style="min-width:0;overflow-wrap:anywhere"><a href="${esc(url)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none;font-weight:600">${esc(name)} ↗</a> <span class="hint">${small}</span></span><span style="white-space:nowrap;${ok == null ? "" : `font-weight:700;color:${ok ? "#34d399" : "#f87171"}`}">${esc(right)}</span></div>`;
    const list = (rows, shown, one) => (rows || []).slice(0, shown).map(one).join("") + ((rows || []).length > shown ? `<div class="hint">${esc(t("listMore", "+{n} more", { n: rows.length - shown }))}</div>` : "");
    const names = { vpcs: "VPC", vpns: "VPN", ec2s: "EC2", tunnels: "Tunnel", zones: "DNS" };
    const failed = (d) => (d.errors || []).map((e) => `<div class="hint" style="color:#f87171">❌ ${esc(names[e.part] || e.part)}: ${esc(errorText(e))}</div>`).join("") + (d.error ? `<div class="hint" style="color:#f87171">❌ ${esc(errorText(d))}</div>` : "");
    const named = (x) => (x.name ? `${x.name} (${x.id})` : x.id);

    if (showAws) {
      const s = aws.summary || {};
      html += `<div style="font-size:11.5px;font-weight:700;margin:4px 0">${AWS_SVG} AWS (${esc(aws.region || "")}) · VPC: ${s.vpcs || 0} · VPN: ${s.vpnsUp || 0}/${s.vpns || 0} · EC2: ${s.ec2Running || 0}/${s.ec2s || 0}</div>${failed(aws)}`;
      html += list(aws.vpcs, 6, (v) => row(v.consoleUrl, named(v), `${esc(v.cidr)}${v.overlaps.length ? ` <span style="color:#f87171;font-weight:700">⚠ ${esc(v.overlaps.join(", "))}</span>` : ""}`, v.state));
      html += list(aws.vpns, 6, (v) => row(v.consoleUrl, named(v), "VPN", t("cloudTunnelsUp", "{up} of {n} tunnels up", { up: v.tunnelsUp, n: v.tunnels }), v.tunnelsUp > 0));
      html += list(aws.ec2s, 8, (e) => row(e.consoleUrl, named(e), esc([e.type, e.privateIp, e.publicIp].filter(Boolean).join(" · ")), e.state, e.running));
    }

    if (showCf) {
      const s = cf.summary || {};
      html += `<div style="font-size:11.5px;font-weight:700;margin:8px 0 4px">${CF_SVG} Cloudflare · ${esc(names.tunnels)}: ${s.tunnelsHealthy || 0}/${s.tunnels || 0} · ${esc(names.zones)}: ${s.zones || 0}</div>${failed(cf)}`;
      if (cf.needsAccount) html += `<div class="hint">${esc(t("cfNeedsAccount", "Add the account ID in Settings to see the tunnels too."))}</div>`;
      html += list(cf.tunnels, 8, (x) => row(x.dashUrl, x.name, `cloudflared: ${Number(x.connectors)}`, x.status, x.healthy));
      html += list(cf.zones, 8, (z) => row(z.dashUrl, z.name, esc(z.plan), z.status));
    }

    card.innerHTML = html;
    card.querySelector("#v33-cloud-refresh")?.addEventListener("click", (ev) => { ev.currentTarget.disabled = true; refreshCloudStats(true); });
  }

  async function loadCloudConfig() {
    try {
      const j = await fetchJson("/api/v33/cloud/config", { headers: authHeaders() });
      _cloudCfg = j.config || {};
      _cloudErr = "";
    } catch (e) {
      _cloudCfg = null;
      _cloudErr = "❌ " + e.message;
    }
    mountCloudSettingsCard();
  }

  async function refreshCloudStats(fresh) {
    try {
      const d = await fetchJson(`/api/v33/cloud${fresh === true ? "?fresh=1" : ""}`, { headers: authHeaders() });
      _cloudData = d;
      renderCloudStatsCard(d);
      return d;
    } catch (e) {
      const btn = document.getElementById("v33-cloud-refresh");
      if (btn) { btn.disabled = false; toast(e.message, "err"); }
      return { aws: { enabled: true, configured: true, errors: [{ error: e.message }] } };
    }
  }

  function boot() {
    loadCloudConfig();
    refreshCloudStats();
    document.getElementById("tab-stats")?.addEventListener("click", () => refreshCloudStats());
    document.getElementById("tab-settings")?.addEventListener("click", loadCloudConfig);
    window.addEventListener("lanmap:signed-in", () => {
      loadCloudConfig();
      refreshCloudStats();
    });
    window.addEventListener("lanmap:langchange", () => {
      mountCloudSettingsCard();
      if (_cloudData) renderCloudStatsCard(_cloudData);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
