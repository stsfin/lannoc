/* LAN NOC v5.2 — Phase 11 UI:
 * 1. NetFlow / sFlow / IPFIX Traffic Collector & Conversation Matrix (Stats)
 * 2. Rack Environmental & Leak Sensor Wall (Rack tab)
 * 3. ISP Outage & SLA Dispute Evidence Pack (Audit)
 * 4. Automated Settings & Snapshot Backup to TrueNAS & Google Drive (Settings -> Backups)
 */
(() => {
  "use strict";

  const t = (k, fb) => (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    if (window.LanMapCore?.adminHeaders) return window.LanMapCore.adminHeaders();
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

  // ── 1. NetFlow / sFlow / IPFIX Collector & Conversation Matrix (Stats) ────
  async function mountNetflowCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v52-netflow-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v52-netflow-card";
      card.className = "stats-chart-card full-span";
      card.dataset.statsId = "v52-netflow-card";
      grid.appendChild(card);
    }
    await refreshNetflowCard(card);
  }

  async function refreshNetflowCard(card) {
    if (!card) return;
    let d = {};
    try { d = await fetchJson("/api/v52/netflow/matrix"); } catch (_) {}
    const rows = (d.conversations || []).slice(0, 15).map((c) => `
      <tr>
        <td><b>${esc(c.srcName)}</b> <small class="hint">${esc(c.src)}</small></td>
        <td>→ <b>${esc(c.dstName)}</b> <small class="hint">${esc(c.dst)}</small></td>
        <td><code>${esc(c.proto)}/${esc(c.dstPort)}</code></td>
        <td><b>${esc(c.mb)} MB</b></td>
        <td>${esc(c.packets)}</td>
        <td>${c.crossVlan ? `<span class="badge" style="background:#f59e0b;color:#0f172a">${esc(t("v52NfCross", "Cross-VLAN"))}</span>` : `<span class="hint">${esc(t("v52NfSameLan", "Same-LAN"))}</span>`}</td>
      </tr>`).join("");
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>🌊 ${esc(t("v52NfTitle", "NetFlow / sFlow / IPFIX Traffic Matrix"))} <span class="badge" style="background:${d.running ? "#16a34a" : "#475569"};color:#fff">${d.running ? `LIVE :${d.netflowPort}/:${d.sflowPort}` : esc(t("v52NfStopped", "STOPPED"))}</span></h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs ${d.running ? "danger" : "primary"}" id="v52-nf-toggle">${d.running ? `⏹ ${esc(t("v52NfStop", "Stop Collector"))}` : `▶ ${esc(t("v52NfStart", "Start UDP :2055 / :6343"))}`}</button>
          <button type="button" class="btn xs" id="v52-nf-sample">🧪 ${esc(t("v52NfSample", "Ingest Sample Flows"))}</button>
          <button type="button" class="btn xs" id="v52-nf-refresh">🔄</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v52NfHint", "Zero-dependency UDP collector for router/switch NetFlow v5/v9, IPFIX (:2055) & sFlow (:6343) exports. Highlights top talkers, destination ports, and cross-VLAN conversations."))}</p>
      <div style="display:flex;gap:14px;flex-wrap:wrap;font-size:12px;margin-bottom:8px;align-items:center">
        <span style="display:inline-flex;align-items:center;gap:4px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("box", 14, true) : ""}</span>${esc(t("v52NfFlows", "Flows"))}: <b>${d.flowsIngested || 0}</b></span>
        <span style="display:inline-flex;align-items:center;gap:4px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("barChart", 14, true) : ""}</span>${esc(t("v52NfTotal", "Volume"))}: <b>${d.totalMb || 0} MB</b></span>
        <span style="display:inline-flex;align-items:center;gap:4px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("shuffle", 14, true) : ""}</span>${esc(t("v52NfCross", "Cross-VLAN"))}: <b>${d.crossVlanCount || 0}</b></span>
        ${d.error ? `<span style="color:#f87171;display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("alert", 14, true) : "⚠"}${esc(d.error)}</span>` : ""}
      </div>
      ${rows ? `<div style="overflow-x:auto"><table class="v24-table"><thead><tr><th>${esc(t("v52ColSrc", "Source"))}</th><th>${esc(t("v52ColDst", "Destination"))}</th><th>${esc(t("v52ColPort", "Port"))}</th><th>${esc(t("v52NfTotal", "Volume"))}</th><th>${esc(t("v52ColPkts", "Packets"))}</th><th>${esc(t("v52ColScope", "Scope"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`
        : `<div class="hint">${esc(t("v52NfEmpty", "No flows recorded yet. Start the UDP collector and point your router's NetFlow/sFlow export to this host, or click Ingest Sample Flows."))}</div>`}
    `;
    card.querySelector("#v52-nf-toggle")?.addEventListener("click", async () => {
      try {
        await fetchJson(d.running ? "/api/v52/netflow/stop" : "/api/v52/netflow/start", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ netflowPort: 2055, sflowPort: 6343 }) });
        await refreshNetflowCard(card);
      } catch (_) {}
    });
    card.querySelector("#v52-nf-sample")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/netflow/ingest", { method: "POST", headers: adminHeaders(), body: "{}" });
        await refreshNetflowCard(card);
      } catch (_) {}
    });
    card.querySelector("#v52-nf-refresh")?.addEventListener("click", () => refreshNetflowCard(card));
  }

  // ── 2. Rack Environmental & Leak Sensor Wall (Rack tab) ───────────────────
  async function mountRackEnvCard() {
    const rackView = document.getElementById("rack-view");
    if (!rackView) return;
    let card = document.getElementById("v52-rack-env-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v52-rack-env-card";
      card.className = "v24-card";
      card.style.maxWidth = "1280px";
      card.style.margin = "14px auto 0";
      rackView.appendChild(card);
    }
    await refreshRackEnvCard(card);
  }

  async function refreshRackEnvCard(card) {
    if (!card) return;
    let d = { sensors: [] };
    try { d = await fetchJson("/api/v52/rack-env"); } catch (_) {}
    const icons = { temp: "🌡️", humidity: "💧", leak: "🌊", door: "🚪" };
    const cardsHtml = (d.sensors || []).map((s) => {
      const col = s.status === "critical" ? "#ef4444" : (s.status === "warn" ? "#f59e0b" : "#22c55e");
      return `<div style="padding:10px;border:1px solid ${col};border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:4px">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span style="font-weight:700;font-size:12.5px">${icons[s.type] || "📡"} ${esc(s.name)}</span>
          <button type="button" class="btn xs" data-del-env="${esc(s.id)}">✕</button>
        </div>
        <div style="font-size:20px;font-weight:800;color:${col}">${esc(String(s.value))}${esc(s.unit || "")}</div>
        <div class="hint" style="font-size:11px">${esc(s.rack)} · ${esc(String(s.source || "manual").toUpperCase())}${s.entityId ? ` · ${esc(s.entityId)}` : ""}</div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>🌡️ ${esc(t("v52EnvTitle", "Rack Environmental & Leak Sensor Wall"))} ${d.alertCount ? `<span class="badge" style="background:#ef4444;color:#fff">${d.alertCount} Alert(s)</span>` : ""}</h3>
        <button type="button" class="btn xs" id="v52-env-poll">🔄 ${esc(t("v52EnvPollBtn", "Poll HA / Shelly"))}</button>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v52EnvHint", "Track rack temperature, humidity, water-leak, and cabinet door sensors from Home Assistant, Shelly H&T, SNMP, or MQTT."))}</p>
      <div class="v24-row" style="margin-bottom:10px;flex-wrap:wrap">
        <input id="v52-env-name" type="text" placeholder="${esc(t("v52EnvNamePh", "Sensor name (e.g. Top-of-Rack Temp)"))}" style="flex:1;min-width:150px" />
        <input id="v52-env-rack" type="text" value="Main Rack" placeholder="${esc(t("v52EnvRackPh", "Rack"))}" style="width:110px" />
        <select id="v52-env-type" class="btn xs"><option value="temp">🌡️ ${esc(t("v52EnvTempOpt", "Temp (°C)"))}</option><option value="humidity">💧 ${esc(t("v52EnvHumOpt", "Humidity (%)"))}</option><option value="leak">🌊 ${esc(t("v52EnvLeakOpt", "Water Leak"))}</option><option value="door">🚪 ${esc(t("v52EnvDoorOpt", "Cabinet Door"))}</option></select>
        <select id="v52-env-src" class="btn xs"><option value="ha">Home Assistant</option><option value="shelly">Shelly HTTP</option><option value="snmp">SNMP</option><option value="manual">${esc(t("v47GwManual", "Manual"))}</option></select>
        <input id="v52-env-eid" type="text" placeholder="sensor.rack_temp · http://shelly/status · snmp://public@10.0.0.5/1.3.6.1…?div=10" style="flex:1;min-width:150px" />
        <input id="v52-env-val" type="text" value="" placeholder="${esc(t("v52EnvValPh", "Value"))}" style="width:68px" />
        <button type="button" class="btn xs primary" id="v52-env-add">＋ ${esc(t("v24AddBtn", "Add"))}</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px">${cardsHtml || `<div class="hint">${esc(t("v52EnvEmpty", "No environmental sensors added yet."))}</div>`}</div>
    `;
    card.querySelector("#v52-env-add")?.addEventListener("click", async () => {
      const tp = card.querySelector("#v52-env-type")?.value || "temp";
      await fetchJson("/api/v52/rack-env", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          name: card.querySelector("#v52-env-name")?.value?.trim() || "Rack Sensor",
          rack: card.querySelector("#v52-env-rack")?.value?.trim() || "Main Rack",
          type: tp,
          source: card.querySelector("#v52-env-src")?.value || "manual",
          entityId: card.querySelector("#v52-env-eid")?.value?.trim() || "",
          // no made-up reading: a polled sensor starts empty, a leak / door sensor starts dry / closed
          value: card.querySelector("#v52-env-val")?.value?.trim() || (tp === "leak" || tp === "door" ? "off" : ""),
        }),
      });
      await refreshRackEnvCard(card);
    });
    card.querySelector("#v52-env-poll")?.addEventListener("click", async () => {
      await fetchJson("/api/v52/rack-env/poll", { method: "POST", headers: adminHeaders(), body: "{}" });
      await refreshRackEnvCard(card);
    });
    card.querySelectorAll("[data-del-env]").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v52/rack-env/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.delEnv }) });
        await refreshRackEnvCard(card);
      });
    });
  }

  // ── 3. ISP Outage & SLA Dispute Evidence Pack (Audit) ─────────────────────
  async function mountIspSlaCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v52-isp-sla-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v52-isp-sla-card";
      card.className = "stats-chart-card full-span";
      grid.appendChild(card);
    }
    await refreshIspSlaCard(card);
  }

  async function refreshIspSlaCard(card) {
    if (!card) return;
    let d = { config: {}, summary: {} };
    try { d = await fetchJson("/api/v52/isp-sla"); } catch (_) {}
    const c = d.config || {};
    const s = d.summary || {};
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>📡 ${esc(t("v52IspTitle", "ISP Outage & SLA Dispute Evidence Pack"))} <span class="badge" style="background:${s.slaMet !== false ? "#16a34a" : "#dc2626"};color:#fff">${s.uptimePct ?? 100}% SLA</span></h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs primary" id="v52-isp-probe">⚡ ${esc(t("v52IspProbeBtn", "Capture WAN Probe"))}</button>
          <a href="/api/v52/isp-sla/report.html" target="_blank" class="btn xs" style="text-decoration:none">🖨️ ${esc(t("v52IspPdfBtn", "Evidence PDF"))}</a>
          <a href="/api/v52/isp-sla/report.csv" class="btn xs" style="text-decoration:none">⬇ CSV</a>
          <button type="button" class="btn xs" id="v52-isp-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v52IspHint", "Compile timestamped WAN ping-loss, latency, DOCSIS SNR / Fiber ONT optical dBm, and contracted-vs-actual speed proof ready to attach to ISP support tickets."))}</p>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v52-isp-name" type="text" value="${esc(c.ispName === "Primary Fiber / Cable ISP" ? "" : (c.ispName || ""))}" placeholder="${esc(t("v52IspNamePh", "ISP Name (e.g. Primary Fiber / Cable ISP)"))}" style="flex:1;min-width:140px" />
        <input id="v52-isp-cid" type="text" value="${esc(c.circuitId || "")}" placeholder="${esc(t("v52IspCidPh", "Circuit / Account ID"))}" style="width:155px" />
        <input id="v52-isp-gw" type="text" value="${esc(c.wanGateway || "1.1.1.1")}" placeholder="${esc(t("v52IspGwPh", "WAN Probe Target (1.1.1.1)"))}" style="width:130px" />
        <input id="v52-isp-down" type="number" value="${Number(c.contractDownMbps || 1000)}" title="${esc(t("v52IspDownTip", "Contracted Down Mbps"))}" style="width:82px" />
        <input id="v52-isp-up" type="number" value="${Number(c.contractUpMbps || 500)}" title="${esc(t("v52IspUpTip", "Contracted Up Mbps"))}" style="width:76px" />
        <input id="v52-isp-sla" type="number" step="0.01" value="${Number(c.slaTargetPct || 99.9)}" title="SLA %" style="width:74px" />
        <input id="v52-isp-dbm" type="text" value="${esc(c.opticalDbm || "")}" placeholder="ONT dBm (-18.2)" style="width:110px" />
        <input id="v52-isp-snr" type="text" value="${esc(c.docsisSnrDb || "")}" placeholder="SNR dB (39.5)" style="width:105px" />
      </div>
      <div class="hint" id="v52-isp-msg" style="font-size:11.5px">${esc(t("v52IspSumm", "Samples"))}: <b>${s.sampleCount || 0}</b> · ${esc(t("v52IspLat", "Avg Latency"))}: <b>${s.avgLatencyMs || 0} ms</b> · ${esc(t("v52IspOut", "Outages"))}: <b>${s.outageSamples || 0}</b></div>
    `;
    const collect = () => ({
      ispName: card.querySelector("#v52-isp-name")?.value?.trim(),
      circuitId: card.querySelector("#v52-isp-cid")?.value?.trim(),
      wanGateway: card.querySelector("#v52-isp-gw")?.value?.trim() || "1.1.1.1",
      contractDownMbps: Number(card.querySelector("#v52-isp-down")?.value || 1000),
      contractUpMbps: Number(card.querySelector("#v52-isp-up")?.value || 500),
      slaTargetPct: Number(card.querySelector("#v52-isp-sla")?.value || 99.9),
      opticalDbm: card.querySelector("#v52-isp-dbm")?.value?.trim(),
      docsisSnrDb: card.querySelector("#v52-isp-snr")?.value?.trim(),
    });
    card.querySelector("#v52-isp-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/isp-sla", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        window.LanMapUI?.toast?.(t("saved", "Saved"), "ok");
        await refreshIspSlaCard(card);
      } catch (err) {
        const m = card.querySelector("#v52-isp-msg");
        if (m) m.textContent = `❌ ${err.message || err}`;
      }
    });
    card.querySelector("#v52-isp-probe")?.addEventListener("click", async () => {
      const btn = card.querySelector("#v52-isp-probe");
      const m = card.querySelector("#v52-isp-msg");
      if (btn) btn.disabled = true;
      let pct = 12;
      const setProg = (p, label) => {
        if (!m) return;
        m.innerHTML = `<div style="display:flex;align-items:center;gap:8px;width:100%">
          <span>${esc(label)} (${p}%)</span>
          <div style="flex:1;max-width:220px;height:6px;background:var(--panel2,#1e293b);border-radius:999px;overflow:hidden;border:1px solid var(--border,#334155)">
            <div style="width:${p}%;height:100%;background:var(--accent,#38bdf8);transition:width .25s ease"></div>
          </div>
        </div>`;
      };
      setProg(12, t("v52IspSaving", "Saving WAN probe target…"));
      const progTimer = setInterval(() => {
        pct = Math.min(92, pct + 9);
        setProg(pct, t("v52IspProbing", "Probing WAN gateway & measuring latency…"));
      }, 450);
      try {
        const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
        const kill = ctrl ? setTimeout(() => ctrl.abort(), 15000) : null;
        try {
          await fetchJson("/api/v52/isp-sla", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()), signal: ctrl?.signal });
          setProg(40, t("v52IspProbing", "Probing WAN gateway & measuring latency…"));
          await fetchJson("/api/v52/isp-sla/probe", { method: "POST", headers: adminHeaders(), body: "{}", signal: ctrl?.signal });
        } finally {
          if (kill) clearTimeout(kill);
        }
        clearInterval(progTimer);
        setProg(100, t("v52IspProbeDone", "WAN probe complete"));
        await refreshIspSlaCard(card);
      } catch (err) {
        clearInterval(progTimer);
        const msg = err?.name === "AbortError" ? t("v52IspProbeTimeout", "WAN probe timed out (15s)") : (err?.message || String(err));
        if (m) m.innerHTML = `<span style="color:var(--red,#ef4444)">❌ ${esc(msg)}</span>`;
      } finally {
        if (btn) btn.disabled = false;
      }
    });
  }

  // ── 4. TrueNAS & Google Drive Cloud Backup Card (Settings -> Backups) ─────
  async function mountCloudBackupCard() {
    const view = document.getElementById("settings-view");
    if (!view) return;
    let card = document.getElementById("v52-cloud-backup-card");
    if (!card) {
      const anchor = view.querySelector(".settings-grid") || view.querySelector("#settings-gdrive-card")?.parentNode || view;
      card = document.createElement("div");
      card.id = "v52-cloud-backup-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "backups";
      card.dataset.settingsCat = "backups";
      anchor.appendChild(card);
    }
    await refreshCloudBackupCard(card);
    window._refreshSettingsHub?.();
  }

  async function refreshCloudBackupCard(card) {
    if (!card) return;
    let d = { config: {} };
    try { d = await fetchJson("/api/v52/cloud-backup/config"); } catch (_) {}
    const c = d.config || {};
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>☁️ ${esc(t("v52CbTitle", "TrueNAS & Google Drive Automated Backups"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <a href="/api/v52/cloud-backup/download.zip" class="btn xs" style="text-decoration:none">⬇ ${esc(t("v52CbZipBtn", "Download ZIP"))}</a>
          <button type="button" class="btn xs" id="v52-cb-run-tn">🗄️ ${esc(t("v52CbRunTn", "Backup to TrueNAS"))}</button>
          <button type="button" class="btn xs" id="v52-cb-run-gd">📁 ${esc(t("v52CbRunGd", "Backup to Google Drive"))}</button>
          <button type="button" class="btn xs primary" id="v52-cb-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:10px">${esc(t("v52CbHint", "Automatically archive settings.json, topology.json, rack layouts, branding logos, and state snapshots into a ZIP bundle pushed to TrueNAS (WebDAV / SFTP / API) and/or Google Drive."))}</p>
      <div class="v24-row" style="margin-bottom:10px;gap:10px;align-items:center">
        <label style="cursor:pointer;font-size:12px"><input id="v52-cb-sched" type="checkbox" ${c.scheduleEnabled ? "checked" : ""} /> ${esc(t("v52CbSchedLbl", "Daily Schedule"))}</label>
        <input id="v52-cb-time" type="text" value="${esc(c.scheduleTime || "03:00")}" placeholder="03:00" style="width:76px" />
        <span class="hint" style="font-size:11.5px">${esc(t("v52CbRetLbl", "Retention"))}:</span>
        <input id="v52-cb-ret" type="number" min="1" max="90" value="${Number(c.retentionCount || 14)}" style="width:62px" />
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface,#0b1120)">
          <label style="display:flex;align-items:center;gap:6px;font-weight:700;font-size:12.5px;margin-bottom:6px;cursor:pointer">
            <input id="v52-tn-en" type="checkbox" ${c.truenasEnabled ? "checked" : ""} /> <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="var(--accent,currentColor)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="12" x2="2" y2="12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/><line x1="6" y1="16" x2="6.01" y2="16"/><line x1="10" y1="16" x2="10.01" y2="16"/></svg> ${esc(t("v52CbTnTarget", "TrueNAS Target"))}
          </label>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v52-tn-mode" class="btn xs"><option value="webdav" ${c.truenasMode === "webdav" ? "selected" : ""}>WebDAV</option><option value="sftp" ${c.truenasMode === "sftp" ? "selected" : ""}>SFTP</option><option value="api" ${c.truenasMode === "api" ? "selected" : ""}>HTTP / S3</option></select>
            <input id="v52-tn-url" type="text" value="${esc(c.truenasUrl || "")}" placeholder="https://truenas.lan:8081/backups" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <input id="v52-tn-host" type="text" value="${esc(c.truenasHost || "")}" placeholder="SFTP Host (truenas.lan)" style="flex:1" />
            <input id="v52-tn-path" type="text" value="${esc(c.truenasPath || "/lannoc-backups")}" placeholder="/mnt/pool/backups" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:4px;gap:6px">
            <input id="v52-tn-user" type="text" value="${esc(c.truenasUser || "")}" placeholder="${esc(t("v52GwUserPh", "Username"))}" style="flex:1" />
            <input id="v52-tn-pass" type="password" value="${esc(c.truenasPass || "")}" placeholder="${esc(t("v52CbPassKeyPh", "Password / API Key"))}" style="flex:1" />
          </div>
          <div class="hint" style="font-size:10.5px">${c.lastTruenasStatus ? esc(c.lastTruenasStatus) : esc(t("v52CbNotRun", "Not run yet."))}</div>
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface,#0b1120)">
          <label style="display:flex;align-items:center;gap:6px;font-weight:700;font-size:12.5px;margin-bottom:6px;cursor:pointer">
            <input id="v52-gd-en" type="checkbox" ${c.gdriveEnabled ? "checked" : ""} /> <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="var(--accent,currentColor)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg> ${esc(t("v52CbGdTarget", "Google Drive Target"))}
          </label>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <input id="v52-gd-fid" type="text" value="${esc(c.gdriveFolderId || "")}" placeholder="${esc(t("v52CbGdFidPh", "Google Drive Folder ID (optional)"))}" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <input id="v52-gd-at" type="password" value="${esc(c.gdriveAccessToken || "")}" placeholder="${esc(t("v52CbGdAtPh", "OAuth2 Access Token"))}" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:4px;gap:6px">
            <input id="v52-gd-cid" type="text" value="${esc(c.gdriveClientId || "")}" placeholder="${esc(t("v52CbGdCidPh", "Client ID (for auto-refresh)"))}" style="flex:1" />
            <input id="v52-gd-csec" type="password" value="${esc(c.gdriveClientSecret || "")}" placeholder="${esc(t("v52CbGdCsecPh", "Client Secret"))}" style="flex:1" />
            <input id="v52-gd-rt" type="password" value="${esc(c.gdriveRefreshToken || "")}" placeholder="${esc(t("v52CbGdRtPh", "Refresh Token"))}" style="flex:1" />
          </div>
          <div class="hint" style="font-size:10.5px">${c.lastGdriveStatus ? esc(c.lastGdriveStatus) : esc(t("v52CbNotRun", "Not run yet."))}</div>
        </div>
      </div>
      <div id="v52-cb-msg" class="hint" style="margin-top:8px"></div>
    `;
    const collect = () => ({
      scheduleEnabled: !!card.querySelector("#v52-cb-sched")?.checked,
      scheduleTime: card.querySelector("#v52-cb-time")?.value?.trim() || "03:00",
      retentionCount: Number(card.querySelector("#v52-cb-ret")?.value || 14),
      truenasEnabled: !!card.querySelector("#v52-tn-en")?.checked,
      truenasMode: card.querySelector("#v52-tn-mode")?.value || "webdav",
      truenasUrl: card.querySelector("#v52-tn-url")?.value?.trim() || "",
      truenasHost: card.querySelector("#v52-tn-host")?.value?.trim() || "",
      truenasPath: card.querySelector("#v52-tn-path")?.value?.trim() || "/lannoc-backups",
      truenasUser: card.querySelector("#v52-tn-user")?.value?.trim() || "",
      truenasPass: card.querySelector("#v52-tn-pass")?.value || "",
      gdriveEnabled: !!card.querySelector("#v52-gd-en")?.checked,
      gdriveFolderId: card.querySelector("#v52-gd-fid")?.value?.trim() || "",
      gdriveAccessToken: card.querySelector("#v52-gd-at")?.value?.trim() || "",
      gdriveClientId: card.querySelector("#v52-gd-cid")?.value?.trim() || "",
      gdriveClientSecret: card.querySelector("#v52-gd-csec")?.value || "",
      gdriveRefreshToken: card.querySelector("#v52-gd-rt")?.value || "",
    });
    const m = card.querySelector("#v52-cb-msg");
    card.querySelector("#v52-cb-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/cloud-backup/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        if (m) m.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) { if (m) m.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v52-cb-run-tn")?.addEventListener("click", async () => {
      if (m) m.textContent = "⏳ Uploading to TrueNAS…";
      try {
        await fetchJson("/api/v52/cloud-backup/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        const r = await fetchJson("/api/v52/cloud-backup/run-truenas", { method: "POST", headers: adminHeaders(), body: "{}" });
        if (m) m.textContent = `✅ ${r.message}`;
        await refreshCloudBackupCard(card);
      } catch (e) { if (m) m.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v52-cb-run-gd")?.addEventListener("click", async () => {
      if (m) m.textContent = "⏳ Uploading to Google Drive…";
      try {
        await fetchJson("/api/v52/cloud-backup/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        const r = await fetchJson("/api/v52/cloud-backup/run-gdrive", { method: "POST", headers: adminHeaders(), body: "{}" });
        if (m) m.textContent = `✅ ${r.message}`;
        await refreshCloudBackupCard(card);
      } catch (e) { if (m) m.textContent = "❌ " + trMsg(e.message); }
    });
  }

  function init() {
    document.getElementById("tab-stats")?.addEventListener("click", () => setTimeout(mountNetflowCard, 120));
    document.getElementById("tab-rack")?.addEventListener("click", () => setTimeout(mountRackEnvCard, 120));
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(mountIspSlaCard, 140));
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(mountCloudBackupCard, 120));
    document.getElementById("lang-select")?.addEventListener("change", () => setTimeout(() => { mountNetflowCard(); mountRackEnvCard(); mountIspSlaCard(); mountCloudBackupCard(); }, 220));
    setTimeout(() => {
      mountNetflowCard();
      mountRackEnvCard();
      mountIspSlaCard();
      mountCloudBackupCard();
    }, 800);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  window.LanMapV52 = { mountNetflowCard, mountRackEnvCard, mountIspSlaCard, mountCloudBackupCard };
})();
