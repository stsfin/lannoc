(() => {
  "use strict";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k, fb) => window.LanMapI18n?.t?.("ui." + k, fb) || fb;
  const adminHeaders = () => {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1") || "";
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  };
  const fetchJson = async (url, opts) => {
    const r = await fetch(url, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok || d.ok === false) throw new Error(d.error || `HTTP ${r.status}`);
    return d;
  };

  function ensureCardVisibility(card) {
    if (!card) return;
    let cur = "hub";
    try { cur = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    const cat = card.dataset.settingsCat || card.dataset.v26Cat || "";
    if (cur !== "all" && cur !== cat) card.classList.add("hidden");
  }

  let _lastTokenInfo = null;

  async function renderRemoteProbesCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v54-remote-probes-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v54-remote-probes-card";
      card.className = "settings-card";
      card.dataset.settingsCat = "discovery";
      card.dataset.v26Cat = "discovery";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }

    let data = { probes: [], activeEnrollTokens: [] };
    try {
      data = await fetchJson("/api/v52/probe/list");
    } catch (_) {}

    const origin = window.location.origin;
    const probes = data.probes || [];
    const onlineCount = probes.filter((p) => p.online).length;

    const tokenBox = _lastTokenInfo ? (() => {
      const siteArg = _lastTokenInfo.siteName ? ` --site "${_lastTokenInfo.siteName}"` : "";
      const subArg = _lastTokenInfo.subnet ? ` --subnet "${_lastTokenInfo.subnet}"` : "";
      const cmd = `curl -fsSL "${origin}/api/v52/probe/script" -o lannoc-agent.py && python3 lannoc-agent.py --server "${origin}" --enroll "${_lastTokenInfo.enrollToken}"${siteArg}${subArg}`;
      return `
        <div style="margin:10px 0;padding:10px;border:1px solid var(--accent,#38bdf8);border-radius:8px;background:rgba(56,189,248,.07)">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px">
            <strong style="font-size:12px">${esc(t("v52EnrollReady", "One-Time Enrollment Command (valid 15 min)"))}</strong>
            <button type="button" class="btn xs primary" id="v54-copy-cmd">${esc(t("v52CopyCmd", "Copy Command"))}</button>
          </div>
          <code id="v54-cmd-text" style="display:block;font-size:11px;word-break:break-all;padding:6px 8px;border-radius:6px;background:var(--surface,#0b1120);border:1px solid var(--border)">${esc(cmd)}</code>
        </div>
      `;
    })() : "";

    const probeRows = probes.length ? probes.map((p) => {
      const stCol = p.revoked ? "#ef4444" : (p.online ? "#22c55e" : "#94a3b8");
      const stTxt = p.revoked ? t("v52Revoked", "Revoked") : (p.online ? t("onlineWord", "online") : t("offlineWord", "offline"));
      const unm = Number(p.unmatchedCount || 0);
      return `
        <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;margin-top:8px;background:var(--surface,var(--panel-2))">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
              <strong style="font-size:12.5px">${esc(p.name)}</strong>
              <span class="badge">${esc(p.siteName || "Remote Site")}</span>
              ${p.subnet ? `<span class="badge">${esc(p.subnet)}</span>` : ""}
              <span class="badge" style="color:${stCol};border-color:${stCol}">${esc(stTxt)}</span>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              ${unm > 0 ? `<button type="button" class="btn xs primary v54-probe-import" data-pid="${esc(p.id)}">${esc(t("nebulaImportBtn", "Import {n} device(s)").replace("{n}", unm))}</button>` : ""}
              ${!p.revoked ? `<button type="button" class="btn xs danger v54-probe-revoke" data-pid="${esc(p.id)}">${esc(t("v52RevokeBtn", "Revoke"))}</button>` : ""}
              <button type="button" class="btn xs v54-probe-del" data-pid="${esc(p.id)}">${esc(t("deleteBtn", "Delete"))}</button>
            </div>
          </div>
          <div class="hint" style="font-size:11px;margin-top:4px">
            ${esc(t("v52HostsSummary", "{online}/{total} hosts online · {matched} matched · {unmatched} new").replace("{online}", p.onlineCount).replace("{total}", p.hostCount).replace("{matched}", p.matchedCount).replace("{unmatched}", unm))}
            ${p.lastSeen ? ` · ${esc((p.lastSeen || "").replace("T", " ").slice(0, 19))}` : ""}
          </div>
        </div>
      `;
    }).join("") : `<div class="hint" style="margin-top:8px">${esc(t("v52NoProbes", "No remote probes enrolled yet. Generate a one-time enrollment token above and run lannoc-agent.py on any Linux/Pi/Windows host."))}</div>`;

    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>📡 ${esc(t("v52ProbeTitle", "Remote Network Probes (Multi-Site / CGNAT)"))}</h2>
          <span class="badge ${onlineCount ? "ok" : ""}">${onlineCount}/${probes.length} ${esc(t("onlineWord", "online"))}</span>
        </div>
        <button type="button" class="btn xs" id="v54-probe-ref">↻</button>
      </div>
      <p class="hint">${esc(t("v52ProbeSub", "Deploy the single-file, read-only lannoc-agent.py probe on branch offices, Raspberry Pis, or remote subnets behind CGNAT. Outbound-only HTTPS with short-lived enrollment tokens and instant revocation."))}</p>
      <div class="settings-grid-2" style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:8px 0">
        <div class="field">
          <label>${esc(t("v52SiteLabel", "Remote Site Name"))}</label>
          <input type="text" id="v54-site-in" placeholder="${esc(t("v52SitePh", "e.g. Branch Office"))}" />
        </div>
        <div class="field">
          <label>${esc(t("v52SubnetLabel", "Subnet CIDR (optional)"))}</label>
          <input type="text" id="v54-subnet-in" placeholder="${esc(t("v52SubnetPh", "Auto-detect if blank (e.g. 192.168.10.0/24)"))}" />
        </div>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <button type="button" class="btn primary" id="v54-gen-tok">🔑 ${esc(t("v52GenTokBtn", "Generate Enrollment Token"))}</button>
        <a class="btn" href="/api/v52/probe/script" download="lannoc-agent.py" style="text-decoration:none">⬇ ${esc(t("v52DownloadBtn", "Download lannoc-agent.py"))}</a>
      </div>
      ${tokenBox}
      <div id="v54-probe-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
      ${probeRows}
      <details style="margin-top:10px;border:1px solid var(--border);border-radius:10px;padding:8px 12px;background:var(--panel2)">
        <summary style="cursor:pointer;font-weight:600;font-size:12.5px">${esc(t("v56ProbeGuideTitle", "Remote Probe Install & Usage Manual (Linux, Raspberry Pi & Windows)"))}</summary>
        <div style="margin-top:8px;display:flex;flex-direction:column;gap:6px;font-size:12px;line-height:1.5">
          <div><strong>1. ${esc(t("v56ProbeGuideS1", "Quick Enroll & First Run"))}:</strong> ${esc(t("v56ProbeGuideS1D", "Enter a Site name above, click Generate Enrollment Token, and run the copied command on any Python 3.8+ host in the remote subnet. The single-use token automatically saves permanent credentials to ~/.lannoc-probe.json."))}</div>
          <div><strong>2. ${esc(t("v56ProbeGuideS2", "Run Permanently (Linux systemd / cron)"))}:</strong>
            <div style="font-family:monospace;font-size:11px;padding:6px 8px;border-radius:6px;background:var(--panel);border:1px solid var(--border);margin-top:4px">
              python3 /opt/lannoc-agent.py --server https://noc.example.com --interval 60 --state /etc/lannoc-probe.json
            </div>
          </div>
          <div><strong>3. ${esc(t("v56ProbeGuideS3", "Useful CLI Flags"))}:</strong> <code>--subnet 10.20.0.0/24</code> (${esc(t("v56ProbeGuideF1", "override auto-detected CIDR"))}), <code>--no-ports</code> (${esc(t("v56ProbeGuideF2", "ARP/ping only"))}), <code>--tls-pin SHA256</code> (${esc(t("v56ProbeGuideF3", "pin server certificate"))}), <code>--once</code> (${esc(t("v56ProbeGuideF4", "single scan for cron/Task Scheduler"))}).</div>
          <div><strong>4. ${esc(t("v56ProbeGuideS4", "Import Remote Devices"))}:</strong> ${esc(t("v56ProbeGuideS4D", "Once the probe reports in, click Import N device(s) above to add discovered remote hosts under their Site hub node on the Map."))}</div>
        </div>
      </details>
    `;

    card.querySelector("#v54-probe-ref")?.addEventListener("click", renderRemoteProbesCard);
    card.querySelector("#v54-gen-tok")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v54-probe-msg");
      try {
        const siteName = (card.querySelector("#v54-site-in")?.value || "").trim();
        const subnet = (card.querySelector("#v54-subnet-in")?.value || "").trim();
        _lastTokenInfo = await fetchJson("/api/v52/probe/enroll-token", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ siteName, subnet }),
        });
        renderRemoteProbesCard();
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err.message || String(err)}`;
      }
    });
    card.querySelector("#v54-copy-cmd")?.addEventListener("click", (ev) => {
      const txt = card.querySelector("#v54-cmd-text")?.textContent || "";
      if (!txt) return;
      navigator.clipboard?.writeText(txt).catch(() => {});
      const b = ev.currentTarget;
      const orig = b.textContent;
      b.textContent = "✓";
      setTimeout(() => { b.textContent = orig; }, 1400);
    });
    card.querySelectorAll(".v54-probe-import").forEach((b) => b.addEventListener("click", async () => {
      const msg = card.querySelector("#v54-probe-msg");
      try {
        const res = await fetchJson("/api/v52/probe/import", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ probeId: b.dataset.pid }),
        });
        if (res.topology && window.LanMapApp?.applyLiveTopology) window.LanMapApp.applyLiveTopology(res.topology);
        if (msg) msg.textContent = `✓ ${t("v52ImportedOk", "Imported {n} remote device(s) onto the map.").replace("{n}", res.imported || 0)}`;
        renderRemoteProbesCard();
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err.message || String(err)}`;
      }
    }));
    card.querySelectorAll(".v54-probe-revoke").forEach((b) => b.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/probe/revoke", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ probeId: b.dataset.pid, delete: false }) });
        renderRemoteProbesCard();
      } catch (_) {}
    }));
    card.querySelectorAll(".v54-probe-del").forEach((b) => b.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/probe/revoke", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ probeId: b.dataset.pid, delete: true }) });
        renderRemoteProbesCard();
      } catch (_) {}
    }));
  }

  // ── 2. LAN NOC "NetBrain" (Disabled until Phase 14 polish & reactivation) ──
  const NETBRAIN_UI_ENABLED = true;
  async function renderNetBrainCard() {
    if (!NETBRAIN_UI_ENABLED) {
      document.getElementById("v54-netbrain-card")?.remove();
      return;
    }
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
      card.innerHTML = `<div class="settings-card-head"><h3>🧠 ${esc(t("v54NbTitle", "NetBrain — Edge NPU Fingerprinter & Anomaly Radar"))}</h3><button type="button" class="btn xs" id="v54-nb-ref">↻</button></div><div class="hint">⚠ ${esc(err.message)}</div>`;
      card.querySelector("#v54-nb-ref")?.addEventListener("click", renderNetBrainCard);
      return;
    }
    const sugs = d.suggestions || [];
    const anoms = d.anomalies || [];
    const cfg = d.config || {};

    const sugRows = sugs.length ? sugs.slice(0, 8).map((s) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:7px;margin-top:5px;font-size:11.5px;flex-wrap:wrap">
        <div>
          <strong>${esc(s.label)}</strong> ${s.ip ? `<span class="hint">(${esc(s.ip)})</span>` : ""}
          → <span class="badge ok">${esc(s.suggestedCategory)}</span>
          <span class="badge">${s.confidence}%</span>
          <div class="hint" style="font-size:10.5px">${esc((s.reasons || []).join(" · "))}</div>
        </div>
        <button type="button" class="btn xs primary v54-nb-apply" data-nid="${esc(s.nodeId)}" data-cat="${esc(s.suggestedCategory)}">${esc(t("v54NbApply", "Apply"))}</button>
      </div>
    `).join("") : `<div class="hint" style="font-size:11.5px">${esc(t("v54NbNoSug", "All devices are already classified or below confidence threshold."))}</div>`;

    const anomRows = anoms.length ? anoms.slice(0, 8).map((a) => `
      <div style="display:flex;justify-content:space-between;gap:8px;padding:5px 8px;border-left:3px solid ${a.severity === "crit" ? "#ef4444" : "#f59e0b"};background:var(--surface,var(--panel-2));border-radius:6px;margin-top:5px;font-size:11.5px">
        <span><strong>${esc(a.label)}</strong> · ${esc(a.detail)}</span>
        <span class="badge" style="color:${a.severity === "crit" ? "#ef4444" : "#f59e0b"}">${esc(a.metric)}</span>
      </div>
    `).join("") : `<div class="hint" style="font-size:11.5px;color:#22c55e">✓ ${esc(t("v54NbNoAnom", "No abnormal latency, CPU, thermal, or availability anomalies detected."))}</div>`;

    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div class="ln-head-left">
          <h3>🧠 ${esc(t("v54NbTitle", "NetBrain — Edge NPU Fingerprinter & Anomaly Radar"))}</h3>
          <span class="badge">${esc(d.engine || "local")}</span>
          <span class="badge">${sugs.length} ${esc(t("v54NbSuggestions", "suggestions"))} · ${anoms.length} ${esc(t("v54NbAnomalies", "anomalies"))}</span>
        </div>
        <div class="ln-head-right">
          <button type="button" class="btn xs" id="v54-nb-ref">↻</button>
        </div>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:8px">
        <input type="text" id="v54-nb-url" value="${esc(cfg.sidecarUrl || "")}" placeholder="${esc(t("v54NbUrlPh", "Optional Edge NPU Sidecar URL (e.g. http://192.168.0.50:8090)"))}" style="flex:1;min-width:220px;font-size:11.5px" />
        <button type="button" class="btn xs primary" id="v54-nb-save">${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <div style="font-weight:700;font-size:11.5px;margin-top:6px">${esc(t("v54NbSugHead", "Unknown / Randomized-MAC Device Suggestions"))}</div>
      ${sugRows}
      <div style="font-weight:700;font-size:11.5px;margin-top:10px">${esc(t("v54NbAnomHead", "Cluster & Telemetry Anomaly Radar"))}</div>
      ${anomRows}
    `;
    card.querySelector("#v54-nb-ref")?.addEventListener("click", renderNetBrainCard);
    card.querySelector("#v54-nb-save")?.addEventListener("click", async () => {
      const url = (card.querySelector("#v54-nb-url")?.value || "").trim();
      await fetchJson("/api/v52/netbrain/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ sidecarUrl: url }) }).catch(() => {});
      renderNetBrainCard();
    });
    card.querySelectorAll(".v54-nb-apply").forEach((b) => b.addEventListener("click", async () => {
      const res = await fetchJson("/api/v52/netbrain/apply", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({ nodeId: b.dataset.nid, category: b.dataset.cat }),
      }).catch(() => null);
      if (res?.topology && window.LanMapApp?.applyLiveTopology) window.LanMapApp.applyLiveTopology(res.topology);
      renderNetBrainCard();
    }));
  }

  // ── 3. Context-Aware Floating Help Button (?) — Phase 20.9 ELI5 Practical Guides ──
  function detectActiveContext() {
    const vis = (id) => {
      const el = document.getElementById(id);
      return el && !el.classList.contains("hidden") && el.style.display !== "none";
    };
    if (document.getElementById("v61-omni-backdrop")?.classList.contains("open")) return "omni";
    if (document.getElementById("nocp-suite-backdrop")?.classList.contains("open")) return "nocsuite";
    if (document.body.classList.contains("wallboard-mode") || document.body.classList.contains("ln-wallboard-active")) return "wallboard";
    if (vis("v61-msp-view")) return "msp";
    if (vis("settings-view")) return "settings";
    if (vis("rmm-view")) return "rmm";
    if (vis("campus-view")) return "campus";
    if (vis("flows-view")) return "flows";
    if (vis("rack-view")) return "rack";
    if (vis("audit-view")) return "audit";
    if (vis("stats-view")) return "stats";
    if (vis("tools-view")) return "tools";
    if (vis("ipam-view")) return "ipam";
    if (vis("table-view")) return "table";
    if (vis("zigbee-view")) return "zigbee";
    if (vis("services-view")) return "services";
    return "map";
  }

  function getContextHelp(ctx) {
    const map = {
      map: [t("v54HelpMapT", "Topology Map — Quick Practical Guide"), [
        t("v54HelpMap1", "Think of this as your live network whiteboard: drag devices to group them by room or rack, scroll to zoom, and drag empty space to pan."),
        t("v54HelpMap2", "Click any device to see its IP, MAC, live ports, switch uplink, and 1-click actions (Ping, Wake-on-LAN, Remote Desktop, or Edit)."),
        t("v54HelpMap3", "Use the top Filter box to narrow devices currently on this map, or click Omni-Search (Ctrl+Shift+F) to search everything across LAN NOC at once."),
      ]],
      msp: [t("v61HelpMspT", "MSP Command Dashboard — Quick Practical Guide"), [
        t("v61HelpMsp1", "This is your morning health check: see at a glance what % of endpoints need OS patches, how many are offline/stale (>7 days), and whether Antivirus & BitLocker/FileVault are turned on."),
        t("v61HelpMsp2", "Click any Customer Health Card to jump straight into that customer's endpoints in RMM, or scroll down to export monthly billable seat counts as CSV."),
        t("v61HelpMsp3", "Want this as your first page on login? Go to Settings → Appearance & Map → Default Home View and pick MSP Command Dashboard."),
      ]],
      omni: [t("v61HelpOmniT", "Omni-Search — Search Everything Everywhere"), [
        t("v61HelpOmni1", "Type any hostname, IP, serial number, ticket word, runbook topic, or setting name (like 'smtp' or 'tray') — results group automatically across all modules."),
        t("v61HelpOmni2", "Click any result to jump directly to that device, endpoint, ticket, wiki page, or Settings card without hunting through menus."),
      ]],
      table: [t("v61HelpTableT", "Device Table — Quick Practical Guide"), [
        t("v61HelpTable1", "Use this spreadsheet-style list when you want to sort by IP, status, or vendor, bulk-edit device labels, or spot offline hosts fast."),
        t("v61HelpTable2", "Click any row to open the full Device Inspector sidebar, or use Export in the top bar to save a CSV inventory."),
      ]],
      ipam: [t("v61HelpIpamT", "IPAM & Subnet Map — Quick Practical Guide"), [
        t("v61HelpIpam1", "Green squares are active IPs, gray squares are free, and badges show static reservations or DHCP leases — click any square to reserve or inspect it."),
        t("v61HelpIpam2", "Use this before assigning a new static IP to a server or printer so you never create an accidental IP conflict."),
      ]],
      zigbee: [t("v61HelpZigbeeT", "IoT / Zigbee & Matter Mesh — Quick Practical Guide"), [
        t("v61HelpZigbee1", "View smart-home sensors, smart plugs, and Zigbee/Matter signal links pulled from Home Assistant or Zigbee2MQTT."),
        t("v61HelpZigbee2", "Click a smart plug to check live wattage or power-cycle a frozen router/modem remotely."),
      ]],
      services: [t("v61HelpSvcT", "Services & Uptime Monitors — Quick Practical Guide"), [
        t("v61HelpSvc1", "Track HTTP websites, TCP ports, DNS servers, and SSL certificate expiry dates in one place."),
        t("v61HelpSvc2", "Green means reachable; if a service turns red, LAN NOC can alert you or trigger an automatic Recovery Flow."),
      ]],
      rack: [t("v54HelpRackT", "Rack Designer & Dual-PSU — Quick Practical Guide"), [
        t("v54HelpRack1", "Drag servers and switches into U-slots and pick whether each device plugs into PDU-A, PDU-B, or both (Dual-PSU)."),
        t("v54HelpRack2", "Click 'Simulate UPS-A / UPS-B Failure' to instantly highlight any single-corded device that would lose power during an outage."),
      ]],
      flows: [t("v54HelpFlowsT", "Visual Flow Builder — Quick Practical Guide"), [
        t("v54HelpFlows1", "1) Pick a Trigger (like 'Device Offline'), 2) add Checks/Logic (like IF/ELSE or Ping), 3) connect an Action (Reboot, RMM Script, Ticket, or Email)."),
        t("v54HelpFlows2", "The left palette hides unconfigured integrations by default to stay clean — click 'Show All' to see every block and jump to Settings to enable it."),
        t("v54HelpFlows3", "Always click 'Dry-Run' first to test your flow safely without rebooting anything, then click Save."),
      ]],
      stats: [t("v54HelpStatsT", "Stats & Telemetry — Quick Practical Guide"), [
        t("v54HelpStats1", "Use the top category pills (Health, Network, Power, Ops) to focus on one area, or customize which cards appear via Settings."),
        t("v54HelpStats2", "Check estimated Green Energy kWh/cost savings and launch Wallboard TV Mode from Tools for a live NOC monitor screen."),
      ]],
      audit: [t("v54HelpAuditT", "Audit & Security — Quick Practical Guide"), [
        t("v54HelpAudit1", "Start here for security hygiene: check 3-2-1 Backups, DNSBL/Mailhost blacklists, Rogue DHCP/ARP spoofing, and exposed WAN ports."),
        t("v54HelpAudit2", "Use the header bar to filter or hide audit cards you don't need, and click 'Approve Baseline' once your normal devices are verified."),
      ]],
      tools: [t("v54HelpToolsT", "Tools & Utilities — Quick Practical Guide"), [
        t("v54HelpTools1", "Run Visual Path Tracer to see every hop between two devices, print QR Rack/Cable Labels for your server room, or bulk-import CSV devices."),
        t("v54HelpTools2", "Use the Operations Suite button ('NOC' in the top bar) for deep port scans, UPS tests, and Syslog/SNMP traps."),
      ]],
      settings: [t("v54HelpSetT", "Settings Hub — Quick Practical Guide"), [
        t("v54HelpSet1", "Pick a category tile (or type in the Settings search bar) to configure Routers, Cloud APIs, RMM Agents, Email Relay, or Air-Gapped USB Sync."),
        t("v54HelpSet2", "Most integrations only need a URL + API key — click 'Test' to verify the connection, then 'Save'."),
      ]],
      rmm: [t("v58HelpRmmT", "RMM Fleet & Endpoint Management — Quick Practical Guide"), [
        t("v58HelpRmm1", "Click any Windows, Linux, or macOS computer on the left to inspect live CPU/RAM/disk health, Antivirus, BitLocker/FileVault, and pending updates."),
        t("v58HelpRmm2", "Need to enroll a new machine? Click the 'Deploy / Enroll Agent' tab, pick the OS, and copy-paste the 1-line installer as Administrator/root."),
        t("v58HelpRmm3", "High-risk actions (scripts, USB lockdown, BitLocker key reveal, remote shell) are protected by your Admin PIN / Step-Up policy and logged in RMM Audit."),
      ]],
      campus: [t("v58HelpCampusT", "Enterprise Campus & Multi-Floor — Quick Practical Guide"), [
        t("v58HelpCampus1", "Organize multiple offices, buildings, and floors with Dual-ISP WAN status badges; click any floor to open its blueprint on the LAN Map."),
        t("v58HelpCampus2", "Switch to Risers & Trunks to verify which fiber/uplink cables connect switches between floors."),
      ]],
      wallboard: [t("v54HelpWbT", "Wallboard & TV Kiosk — Quick Practical Guide"), [
        t("v54HelpWb1", "Use the bottom bar to pick a Site or switch slides (Map, Stats, Audit, Rack, IPAM, 3D Flyby)."),
        t("v54HelpWb2", "Click Kiosk TV for hands-free auto-rotation on a wall monitor — press Esc anytime to return to normal view."),
      ]],
      nocsuite: [t("v59HelpNocSuiteT", "LAN NOC Operations Suite — Quick Practical Guide"), [
        t("v59HelpNocSuite1", "Pick a single device (or 'All Devices') to run deep TCP port scans, latency sparklines, and SNMP bandwidth polls."),
        t("v59HelpNocSuite2", "Quarantine rogue MACs, set Maintenance mute windows, probe UPS units (APC requires an extra safety checkbox), and inspect live Syslog/SNMP traps."),
      ]],
    };
    return map[ctx] || map.map;
  }

  function mountFloatingHelpButton() {
    if (document.getElementById("v54-ctx-help-btn")) return;
    const st = document.createElement("style");
    st.textContent = `
      body.ln-wallboard-active #v54-ctx-help-btn { display: none !important; }
      #v54-ctx-help-btn {
        position: fixed; right: 18px; bottom: 18px; z-index: 10050;
        width: 38px; height: 38px; border-radius: 50%;
        border: 1px solid var(--border, #334155);
        background: var(--panel, #111827); color: var(--accent, #38bdf8);
        font-weight: 800; font-size: 16px; cursor: pointer;
        box-shadow: 0 8px 24px rgba(0,0,0,.35);
        display: flex; align-items: center; justify-content: center;
        transition: transform .15s, border-color .15s;
      }
      #v54-ctx-help-btn:hover { transform: scale(1.07); border-color: var(--accent, #38bdf8); }
    `;
    document.head.appendChild(st);
    const btn = document.createElement("button");
    btn.id = "v54-ctx-help-btn";
    btn.type = "button";
    btn.textContent = "?";
    btn.title = t("v54HelpTip", "Contextual Help for Current View");
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      document.getElementById("v54-ctx-help-modal")?.remove();
      const ctx = detectActiveContext();
      const [title, bullets] = getContextHelp(ctx);
      const quickLinks = {
        map: [{ label: t("v55FilterBtn", "Filters"), fn: () => document.getElementById("v55-map-filter-btn")?.click() }, { label: t("v54GuiCardTitle", "Map GUI Overlays"), fn: () => openMapGuiModal() }],
        stats: [{ label: t("v54WbTitle", "NOC Wallboard"), fn: () => window.LanMapV42?.toggleWallboardMode?.(true) }],
        audit: [{ label: t("v26CatSecurity", "Security & API"), fn: () => { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.("security"), 90); } }],
        settings: [{ label: t("v55MwTitle", "Dual / Multi-ISP Redundant WAN"), fn: () => window._openSettingsCategory?.("network") }, { label: t("v47ToolsHelpTab", "Help & Setup Guides"), fn: () => document.getElementById("tab-tools")?.click() }],
        rmm: [{ label: t("v33CatRmm", "MSP & RMM Settings"), fn: () => { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.("rmm"), 90); } }],
        flows: [{ label: t("v45CatAi", "Local AI & Copilot"), fn: () => { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.("ai"), 90); } }],
        wallboard: [{ label: t("v54WbSettings", "Wallboard Presets"), fn: () => { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.("telemetry"), 90); } }],
      };
      const links = quickLinks[ctx] || [];
      const allTopics = ["map", "rack", "flows", "stats", "audit", "tools", "settings", "rmm", "campus", "nocsuite", "wallboard"].map((k) => {
        const [tt, bb] = getContextHelp(k);
        return { k, title: tt, bullets: bb };
      });
      const modal = document.createElement("div");
      modal.id = "v54-ctx-help-modal";
      modal.style.cssText = "position:fixed;inset:0;z-index:10060;background:rgba(2,6,23,.65);display:flex;align-items:center;justify-content:center;padding:16px";
      modal.innerHTML = `
        <div class="modal-card" style="width:min(560px,95vw);max-height:85vh;display:flex;flex-direction:column;overflow:hidden">
          <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--border,#334155);background:var(--panel-2,#1e293b)">
            <h3 style="margin:0;font-size:14px;display:inline-flex;align-items:center">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("help", 16) : "?"}${esc(title)}</h3>
            <button type="button" class="btn xs" id="v54-help-x">✕</button>
          </div>
          <div style="padding:12px 16px;font-size:12.5px;line-height:1.55;overflow:auto;display:flex;flex-direction:column;gap:10px">
            <input type="text" id="v54-help-search" placeholder="${esc(t("v55HelpSearchPh", "Search all help topics & guides…"))}" style="width:100%" />
            <div id="v54-help-body">
              <ul style="margin:0;padding-left:18px;display:flex;flex-direction:column;gap:8px">
                ${bullets.map((b) => `<li>${esc(b)}</li>`).join("")}
              </ul>
            </div>
            ${links.length ? `<div style="display:flex;flex-wrap:wrap;gap:6px;padding-top:6px;border-top:1px solid var(--border)">
              ${links.map((l, i) => `<button type="button" class="btn xs" data-hq="${i}">${esc(l.label)} ↗</button>`).join("")}
            </div>` : ""}
            <div class="hint" style="padding-top:8px;border-top:1px solid var(--border);font-size:11px">
              ${esc(t("v54HelpShortcuts", "Shortcuts: Ctrl+K (Command Palette) · Esc (Close Modal / Exit Wallboard)"))}
            </div>
          </div>
        </div>
      `;
      document.body.appendChild(modal);
      const close = () => modal.remove();
      modal.querySelector("#v54-help-x")?.addEventListener("click", close);
      modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
      modal.querySelectorAll("[data-hq]").forEach((b) => {
        b.addEventListener("click", () => {
          const item = links[Number(b.dataset.hq)];
          close();
          if (item && item.fn) item.fn();
        });
      });
      modal.querySelector("#v54-help-search")?.addEventListener("input", (e) => {
        const q = String(e.target.value || "").trim().toLowerCase();
        const bodyEl = modal.querySelector("#v54-help-body");
        if (!bodyEl) return;
        if (!q) {
          bodyEl.innerHTML = `<ul style="margin:0;padding-left:18px;display:flex;flex-direction:column;gap:8px">${bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>`;
          return;
        }
        const matched = allTopics.filter((tp) => tp.title.toLowerCase().includes(q) || tp.bullets.some((b) => b.toLowerCase().includes(q)));
        bodyEl.innerHTML = matched.length
          ? matched.map((tp) => `<div style="margin-bottom:8px"><b style="color:var(--accent)">${esc(tp.title)}</b><ul style="margin:4px 0 0;padding-left:18px">${tp.bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul></div>`).join("")
          : `<div class="hint">${esc(t("v55HelpNoMatch", "No matching help topics found."))}</div>`;
      });
    });
    document.body.appendChild(btn);
  }

  // ── 4. Map GUI Visibility Settings (Hide Overlays Not Needed) ─────────────
  const MAP_GUI_PREFS_KEY = "lanmap_map_gui_prefs_v1";
  const MAP_GUI_ITEMS = [
    { key: "hideRooms", cls: "ln-hide-rooms", labelKey: "v54GuiHideRooms", fb: "Hide Room Selector / Bookmarks bar" },
    { key: "hideLegend", cls: "ln-hide-legend", labelKey: "v54GuiHideLegend", fb: "Hide Map Legend" },
    { key: "hideHud", cls: "ln-hide-hud", labelKey: "v54GuiHideHud", fb: "Hide Live Telemetry HUD" },
    { key: "hideMinimap", cls: "ln-hide-minimap", labelKey: "v54GuiHideMinimap", fb: "Hide Minimap" },
    { key: "hideZoom", cls: "ln-hide-zoom", labelKey: "v54GuiHideZoom", fb: "Hide Zoom Controls (+ / −)" },
    { key: "hideHelpBtn", cls: "ln-hide-help-btn", labelKey: "v54GuiHideHelp", fb: "Hide Floating Help (?) Button" },
  ];

  function loadMapGuiPrefs() {
    try { return JSON.parse(localStorage.getItem(MAP_GUI_PREFS_KEY) || "{}") || {}; } catch (_) { return {}; }
  }
  function saveMapGuiPrefs(p) {
    try { localStorage.setItem(MAP_GUI_PREFS_KEY, JSON.stringify(p || {})); } catch (_) {}
  }
  function applyMapGuiPrefs() {
    if (!document.getElementById("v54-map-gui-styles")) {
      const st = document.createElement("style");
      st.id = "v54-map-gui-styles";
      st.textContent = `
        body.ln-hide-rooms #bookmarks-bar { display: none !important; }
        body.ln-hide-legend #map-legend { display: none !important; }
        body.ln-hide-hud #live-hud { display: none !important; }
        body.ln-hide-minimap #minimap-box { display: none !important; }
        body.ln-hide-zoom .zoom-controls { display: none !important; }
        body.ln-hide-help-btn #v54-ctx-help-btn { display: none !important; }
      `;
      document.head.appendChild(st);
    }
    const p = loadMapGuiPrefs();
    MAP_GUI_ITEMS.forEach((it) => {
      document.body.classList.toggle(it.cls, Boolean(p[it.key]));
    });
  }

  function renderMapGuiCheckboxes(container, onToggle) {
    const p = loadMapGuiPrefs();
    container.innerHTML = MAP_GUI_ITEMS.map((it) => `
      <label class="check-row" style="font-size:12.5px">
        <input type="checkbox" data-gui-k="${it.key}" ${p[it.key] ? "checked" : ""} />
        <span>${esc(t(it.labelKey, it.fb))}</span>
      </label>
    `).join("");
    container.querySelectorAll("input[data-gui-k]").forEach((inp) => {
      inp.addEventListener("change", () => {
        const cur = loadMapGuiPrefs();
        cur[inp.dataset.guiK] = Boolean(inp.checked);
        saveMapGuiPrefs(cur);
        applyMapGuiPrefs();
        if (onToggle) onToggle();
      });
    });
  }

  function renderMapGuiSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v54-map-gui-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v54-map-gui-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "appearance";
      const anchor = document.getElementById("settings-floorplan-card") || document.getElementById("settings-custom-icons-card");
      if (anchor && anchor.parentElement === grid) anchor.insertAdjacentElement("afterend", card);
      else grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h3 style="margin:0;display:inline-flex;align-items:center">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("layers", 16) : ""}${esc(t("v54GuiCardTitle", "Map GUI Overlays"))}</h3>
        <button type="button" class="btn xs" id="v54-gui-reset">${esc(t("v54GuiShowAll", "Show All"))}</button>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v54GuiCardHint", "Hide map overlay widgets you don't need for a cleaner topology canvas."))}</p>
      <div id="v54-gui-list" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:8px 14px"></div>
    `;
    const listEl = card.querySelector("#v54-gui-list");
    renderMapGuiCheckboxes(listEl);
    card.querySelector("#v54-gui-reset")?.addEventListener("click", () => {
      saveMapGuiPrefs({});
      applyMapGuiPrefs();
      renderMapGuiCheckboxes(listEl);
    });
  }

  function openMapGuiModal() {
    document.getElementById("v54-map-gui-modal")?.remove();
    const modal = document.createElement("div");
    modal.id = "v54-map-gui-modal";
    modal.style.cssText = "position:fixed;inset:0;z-index:9990;background:rgba(2,6,23,.65);display:flex;align-items:center;justify-content:center;padding:16px";
    modal.innerHTML = `
      <div class="modal-card" style="width:min(420px,94vw)">
        <div class="modal-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;font-size:14px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("layers", 16) : ""}${esc(t("v54GuiCardTitle", "Map GUI Overlays"))}</h3>
          <button type="button" class="btn xs" id="v54-gui-mx">✕</button>
        </div>
        <div style="padding:14px 16px;display:flex;flex-direction:column;gap:10px">
          <div class="hint" style="font-size:12px">${esc(t("v54GuiCardHint", "Hide map overlay widgets you don't need for a cleaner topology canvas."))}</div>
          <div id="v54-gui-mlist" style="display:flex;flex-direction:column;gap:8px"></div>
          <div style="display:flex;justify-content:space-between;gap:8px;padding-top:8px;border-top:1px solid var(--border)">
            <button type="button" class="btn xs" id="v54-gui-mreset">${esc(t("v54GuiShowAll", "Show All"))}</button>
            <button type="button" class="btn xs primary" id="v54-gui-mdone">${esc(t("v24CloseBtn", "Close"))}</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    const mlist = modal.querySelector("#v54-gui-mlist");
    renderMapGuiCheckboxes(mlist, () => renderMapGuiSettingsCard());
    modal.querySelector("#v54-gui-mreset")?.addEventListener("click", () => {
      saveMapGuiPrefs({});
      applyMapGuiPrefs();
      renderMapGuiCheckboxes(mlist, () => renderMapGuiSettingsCard());
      renderMapGuiSettingsCard();
    });
    const close = () => modal.remove();
    modal.querySelector("#v54-gui-mx")?.addEventListener("click", close);
    modal.querySelector("#v54-gui-mdone")?.addEventListener("click", close);
    modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
  }

  function mountMapViewGuiButton() {
    const minimapBtn = document.getElementById("btn-minimap");
    if (!minimapBtn || !minimapBtn.parentElement) return;
    let btn = document.getElementById("v54-btn-map-gui");
    if (!btn) {
      btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn";
      btn.id = "v54-btn-map-gui";
      btn.addEventListener("click", openMapGuiModal);
      minimapBtn.insertAdjacentElement("afterend", btn);
    }
    btn.innerHTML = `${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("layers", 14) : ""}${esc(t("v54GuiCardTitle", "Map GUI Overlays"))}`;
  }

  function refreshAll() {
    applyMapGuiPrefs();
    renderRemoteProbesCard();
    renderNetBrainCard();
    renderMapGuiSettingsCard();
    mountMapViewGuiButton();
    mountFloatingHelpButton();
  }

  window.LanMapV54 = { renderRemoteProbesCard, renderNetBrainCard, renderMapGuiSettingsCard, openMapGuiModal, refreshLanguage: refreshAll };

  function boot() {
    applyMapGuiPrefs();
    setTimeout(refreshAll, 600);
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { renderRemoteProbesCard(); renderMapGuiSettingsCard(); }, 150));
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(renderNetBrainCard, 150));
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
