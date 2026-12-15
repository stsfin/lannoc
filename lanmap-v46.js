/* LAN NOC v4.6 — Phase 5 Detection, Fleet & Multi-Site Intelligence UI
 * 1. Canary / Honeypot Port Trap (Audit)
 * 2. Firmware & CVE Vulnerability Radar (Audit)
 * 3. Change-Request / Maintenance Ticket Log (Audit)
 * 4. Multi-Site Hub-and-Spoke Federation (Stats)
 * 5. RTSP / ONVIF Camera & NVR Live Wall (Stats)
 * 6. SMART Disk, NVMe Wear & RAID Health (Stats)
 * 7. Bandwidth Blame-O-Meter (Stats)
 * 8. Interactive IPv6 Prefix & SLAAC Visualizer (Stats)
 * 9. Latency & Game-Server / Cloud-Region Ping Matrix (Stats)
 * 10. Interactive PoE Budget & Switch Thermal Planner (Stats)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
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
      card.className = "stats-chart-card";
      card.id = cardId;
      grid.appendChild(card);
    }
    return card;
  }

  // ── 1. Canary / Honeypot Port Trap (Audit) ────────────────────────────────
  async function mountCanaryCard() {
    const card = ensureCard("audit-grid", "v46-canary-card");
    if (!card) return;
    let d = { enabled: false, running: false, ports: [2323, 4450, 6379], boundPorts: [], hits: [] };
    try { d = await fetchJson("/api/v46/canary"); } catch (_) {}
    const hitsHtml = (d.hits || []).slice(0, 15).map((h) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid rgba(239,68,68,.45);border-radius:7px;background:rgba(239,68,68,.10);font-size:11.5px">
        <span>🚨 <b>${esc(h.nodeLabel || h.sourceIp)}</b> (${esc(h.sourceIp)}) → :<b>${esc(h.port)}</b></span>
        <span class="hint">${esc((window.LanMapI18n?.formatTs?.(h.ts, { seconds: true }) ?? (h.ts || "").replace("T", " ").slice(0, 19)))}</span>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🍯 ${esc(t("v46CanaryTitle", "Canary / Honeypot Port Trap"))}</h3>
        <div style="display:flex;gap:5px;align-items:center">
          <span class="badge ${d.running ? "ok" : ""}">${d.running ? `ACTIVE (${(d.boundPorts || []).join(",")})` : "OFF"}</span>
          <button type="button" class="btn xs" id="v46-can-clear">🧹</button>
        </div>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-can-ports" type="text" value="${esc((d.ports || []).join(", "))}" placeholder="2323, 4450, 6379" style="flex:1;min-width:140px" />
        <button type="button" class="btn xs ${d.running ? "danger" : "primary"}" id="v46-can-toggle">${d.running ? `⏹ ${esc(t("v46StopBtn", "Stop"))}` : `▶ ${esc(t("v46ArmBtn", "Arm Trap"))}`}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:170px;overflow:auto">${hitsHtml || `<div class="hint">${esc(t("v46CanaryEmpty", "No intrusion tripwire hits recorded. Arm decoy ports above to detect LAN port scanners."))}</div>`}</div>
      <div id="v46-can-msg" class="hint" style="margin-top:4px"></div>
    `;
    const msg = card.querySelector("#v46-can-msg");
    card.querySelector("#v46-can-toggle")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/canary/config", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({ enabled: !d.running, ports: card.querySelector("#v46-can-ports")?.value || "2323,4450" }),
        });
        mountCanaryCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v46-can-clear")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/canary/clear", { method: "POST", headers: adminHeaders(), body: "{}" }); mountCanaryCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
  }

  // ── 2. Firmware & CVE Vulnerability Radar (Audit) ─────────────────────────
  async function mountCveCard() {
    const card = ensureCard("audit-grid", "v46-cve-card");
    if (!card) return;
    let d = { findings: [], total: 0, critical: 0, high: 0 };
    try { d = await fetchJson("/api/v46/cve-radar"); } catch (_) {}
    const rows = (d.findings || []).slice(0, 20).map((f) => {
      const col = f.severity === "CRITICAL" ? "rgba(239,68,68,.22);color:#f87171" : (f.severity === "HIGH" ? "rgba(245,158,11,.22);color:#fbbf24" : "rgba(56,189,248,.16);color:#38bdf8");
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:11.5px">
        <div style="min-width:0;flex:1">
          <span class="badge" style="background:${col}">${esc(f.severity)}</span> <b>${esc(f.cve)}</b> · ${esc(f.nodeLabel)} <span class="hint">(${esc(f.ip)})</span>
          <div class="hint" style="font-size:11px">${esc(f.title)} — ${esc(f.advice)}</div>
        </div>
        <a href="${esc(f.url)}" target="_blank" rel="noopener" class="btn xs" style="text-decoration:none">🔗</a>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🛡️ ${esc(t("v46CveTitle", "Firmware & CVE Vulnerability Radar"))}</h3>
        <div style="display:flex;gap:5px;align-items:center">
          <span class="badge">${d.critical || 0} CRIT · ${d.high || 0} HIGH</span>
          <button type="button" class="btn xs" id="v46-cve-ref">🔄</button>
        </div>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:240px;overflow:auto">${rows || `<div class="hint">${esc(t("v46CveEmpty", "No known vendor/port advisories matched current topology devices."))}</div>`}</div>
    `;
    card.querySelector("#v46-cve-ref")?.addEventListener("click", mountCveCard);
  }

  // ── 3. Change-Request / Maintenance Ticket Log (Audit) ────────────────────
  async function mountChangesCard() {
    const card = ensureCard("audit-grid", "v46-changes-card");
    if (!card) return;
    let d = { changes: [] };
    try { d = await fetchJson("/api/v46/changes"); } catch (_) {}
    const rows = (d.changes || []).slice(0, 20).map((c) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px">
        <div style="min-width:0;flex:1">
          <b>${esc(c.id)}</b> · ${esc(c.title)} <span class="badge">${esc(c.status)}</span> <span class="hint">${esc(c.device)}</span>
          <div class="hint" style="font-size:10.5px">${esc(c.category)} · snap #${esc(c.snapshotHash)} (${esc(c.snapshotNodes)} nodes) · ${esc((window.LanMapI18n?.formatTs?.(c.ts) ?? (c.ts || "").slice(0, 16).replace("T", " ")))}</div>
        </div>
        <button type="button" class="btn xs danger v46-chg-del" data-id="${esc(c.id)}">✕</button>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head"><h3>📋 ${esc(t("v46ChangesTitle", "Change-Request / ITIL Log"))}</h3></div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-chg-title" type="text" placeholder="Upgraded Core-SW1 FW / Swapped SFP+ DAC" style="flex:1.5;min-width:160px" />
        <input id="v46-chg-dev" type="text" placeholder="${esc(t("v47DeviceLbl", "Device"))}" style="width:105px" />
        <select id="v46-chg-st" class="btn xs"><option value="Completed">${esc(t("v47StCompleted", "Completed"))}</option><option value="Planned">${esc(t("v47StPlanned", "Planned"))}</option><option value="In Progress">${esc(t("v47StInProgress", "In Progress"))}</option><option value="Rolled Back">${esc(t("v47StRolledBack", "Rolled Back"))}</option></select>
        <button type="button" class="btn xs primary" id="v46-chg-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:200px;overflow:auto">${rows || `<div class="hint">${esc(t("v46ChangesEmpty", "No change tickets logged yet."))}</div>`}</div>
    `;
    card.querySelector("#v46-chg-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/changes", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            title: card.querySelector("#v46-chg-title")?.value?.trim(),
            device: card.querySelector("#v46-chg-dev")?.value?.trim(),
            status: card.querySelector("#v46-chg-st")?.value || "Completed",
          }),
        });
        mountChangesCard();
      } catch (_) {}
    });
    card.querySelectorAll(".v46-chg-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/changes/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountChangesCard(); } catch (_) {}
    }));
  }

  // ── 4. Multi-Site Hub-and-Spoke Federation (Stats) ────────────────────────
  async function mountFederationCard() {
    const card = ensureCard("stats-grid", "v46-fed-card");
    if (!card) return;
    let d = { sites: [] };
    try { d = await fetchJson("/api/v46/federation/sites"); } catch (_) {}
    const rows = (d.sites || []).map((s) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div style="min-width:0;flex:1">
          <b>🌍 ${esc(s.name)}</b> <a href="${esc(s.url)}" target="_blank" rel="noopener" class="hint">${esc(s.url)}</a>
          <div class="hint" style="font-size:11px">${s.online ? `✓ v${esc(s.version)} · ${s.devicesTotal || 0} devices (${s.devicesOffline || 0} offline) · ${s.latencyMs}ms` : (s.lastError ? `✕ ${esc(s.lastError)}` : "Not polled yet")}</div>
        </div>
        <button type="button" class="btn xs danger v46-fed-del" data-id="${esc(s.id)}">✕</button>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🌍 ${esc(t("v46FedTitle", "Multi-Site Federation (NOC of NOCs)"))}</h3>
        <button type="button" class="btn xs" id="v46-fed-poll">🔄 ${esc(t("v46PollAllBtn", "Poll Sites"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-fed-name" type="text" placeholder="Office / Parents' House" style="flex:1;min-width:120px" />
        <input id="v46-fed-url" type="text" placeholder="http://10.8.0.2:8765" style="flex:1.2;min-width:140px" />
        <input id="v46-fed-key" type="password" placeholder="API Key (opt)" style="width:110px" />
        <button type="button" class="btn xs primary" id="v46-fed-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:200px;overflow:auto">${rows || `<div class="hint">${esc(t("v46FedEmpty", "No remote LAN NOC sites linked yet."))}</div>`}</div>
    `;
    card.querySelector("#v46-fed-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/federation/sites", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v46-fed-name")?.value?.trim(),
            url: card.querySelector("#v46-fed-url")?.value?.trim(),
            apiKey: card.querySelector("#v46-fed-key")?.value?.trim(),
          }),
        });
        mountFederationCard();
      } catch (_) {}
    });
    card.querySelector("#v46-fed-poll")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/federation/poll", { method: "POST", headers: adminHeaders(), body: "{}" }); mountFederationCard(); } catch (_) {}
    });
    card.querySelectorAll(".v46-fed-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/federation/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountFederationCard(); } catch (_) {}
    }));
  }

  // ── 5. RTSP / ONVIF Camera & NVR Live Thumbnail Wall (Stats) ──────────────
  async function mountCamerasCard() {
    const card = ensureCard("stats-grid", "v46-cameras-card");
    if (!card) return;
    let d = { cameras: [] };
    try { d = await fetchJson("/api/v46/cameras"); } catch (_) {}
    const ts = Date.now();
    const tiles = (d.cameras || []).map((c) => `
      <div style="border:1px solid var(--border);border-radius:8px;overflow:hidden;background:var(--surface,#0b1120)">
        ${c.snapshotUrl ? `<img src="/api/v46/cameras/snapshot?id=${encodeURIComponent(c.id)}&t=${ts}" alt="${esc(c.name)}" style="width:100%;height:96px;object-fit:cover;display:block;background:#090d16" onerror="this.style.display='none'" />` : `<div style="height:64px;display:flex;align-items:center;justify-content:center;font-size:22px;color:var(--muted)">📹</div>`}
        <div style="padding:6px 8px;display:flex;justify-content:space-between;align-items:center;font-size:11.5px">
          <div style="min-width:0"><b>${esc(c.name)}</b> <span class="hint">${esc(c.ip)}</span></div>
          <button type="button" class="btn xs danger v46-cam-del" data-id="${esc(c.id)}">✕</button>
        </div>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>📹 ${esc(t("v46CamerasTitle", "RTSP / ONVIF Camera & NVR Wall"))}</h3>
        <button type="button" class="btn xs" id="v46-cam-disc">🔍 ${esc(t("v46AutoDiscoverBtn", "Auto-Discover"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-cam-name" type="text" placeholder="Front Door / Frigate" style="flex:1;min-width:110px" />
        <input id="v46-cam-ip" type="text" placeholder="192.168.0.80" style="width:110px" />
        <input id="v46-cam-snap" type="text" placeholder="http://nvr/api/cam/latest.jpg (opt)" style="flex:1.4;min-width:150px" />
        <button type="button" class="btn xs primary" id="v46-cam-add">＋</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:8px;max-height:240px;overflow:auto">${tiles || `<div class="hint">${esc(t("v46CamerasEmpty", "No cameras/NVRs added yet. Click Auto-Discover to scan topology for :554 cameras."))}</div>`}</div>
    `;
    card.querySelector("#v46-cam-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/cameras", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v46-cam-name")?.value?.trim(),
            ip: card.querySelector("#v46-cam-ip")?.value?.trim(),
            snapshotUrl: card.querySelector("#v46-cam-snap")?.value?.trim(),
          }),
        });
        mountCamerasCard();
      } catch (_) {}
    });
    card.querySelector("#v46-cam-disc")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/cameras/discover", { method: "POST", headers: adminHeaders(), body: "{}" }); mountCamerasCard(); } catch (_) {}
    });
    card.querySelectorAll(".v46-cam-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/cameras/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountCamerasCard(); } catch (_) {}
    }));
  }

  // ── 6. SMART Disk, NVMe Wear & RAID Health Tracker (Stats) ────────────────
  async function mountSmartCard() {
    const card = ensureCard("stats-grid", "v46-smart-card");
    if (!card) return;
    let d = { disks: [], warnings: 0 };
    try { d = await fetchJson("/api/v46/smart"); } catch (_) {}
    const rows = (d.disks || []).map((x) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid ${x.warning ? "rgba(239,68,68,.5)" : "var(--border)"};border-radius:8px;font-size:11.5px">
        <div style="min-width:0;flex:1">
          <b>${esc(x.host)}</b> · <code>${esc(x.device)}</code> <span class="badge ${x.warning ? "" : "ok"}">${esc(x.raidStatus)}</span>
          <div class="hint" style="font-size:11px">🌡 ${x.tempC}°C · Wear ${x.wearPct}% · Realloc ${x.reallocated} · ${x.powerOnHours}h</div>
        </div>
        <button type="button" class="btn xs danger v46-sm-del" data-id="${esc(x.id)}">✕</button>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>💾 ${esc(t("v46SmartTitle", "SMART Disk, NVMe Wear & RAID Health"))}</h3>
        <span class="badge">${d.warnings || 0} warn</span>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-sm-host" type="text" placeholder="TrueNAS / PVE1" style="flex:1;min-width:100px" />
        <input id="v46-sm-dev" type="text" placeholder="/dev/nvme0n1" style="width:105px" />
        <input id="v46-sm-temp" type="number" value="38" style="width:55px" title="Temp °C" />
        <input id="v46-sm-wear" type="number" value="5" style="width:55px" title="NVMe Wear %" />
        <select id="v46-sm-raid" class="btn xs"><option>ONLINE</option><option>DEGRADED</option><option>FAILED</option></select>
        <button type="button" class="btn xs primary" id="v46-sm-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:200px;overflow:auto">${rows || `<div class="hint">${esc(t("v46SmartEmpty", "No SMART disks tracked yet."))}</div>`}</div>
    `;
    card.querySelector("#v46-sm-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/smart", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            host: card.querySelector("#v46-sm-host")?.value?.trim(),
            device: card.querySelector("#v46-sm-dev")?.value?.trim(),
            tempC: Number(card.querySelector("#v46-sm-temp")?.value || 36),
            wearPct: Number(card.querySelector("#v46-sm-wear")?.value || 0),
            raidStatus: card.querySelector("#v46-sm-raid")?.value || "ONLINE",
          }),
        });
        mountSmartCard();
      } catch (_) {}
    });
    card.querySelectorAll(".v46-sm-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/smart/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountSmartCard(); } catch (_) {}
    }));
  }

  // ── 7. Live Bandwidth Blame-O-Meter (Stats) ───────────────────────────────
  async function mountBlameCard() {
    const card = ensureCard("stats-grid", "v46-blame-card");
    if (!card) return;
    let d = { consumers: [], totalMbps: 0 };
    try { d = await fetchJson("/api/v46/blame-meter"); } catch (_) {}
    const rows = (d.consumers || []).map((c) => `
      <div style="font-size:11.5px">
        <div style="display:flex;justify-content:space-between"><span><b>${esc(c.label)}</b> <span class="hint">(${esc(c.ip)})</span></span><span><b>${c.mbps} Mbps</b> <span class="hint">[${esc(c.source)}]</span></span></div>
        <div style="height:6px;background:var(--surface,#0b1120);border-radius:99px;overflow:hidden;margin-top:3px"><div style="height:100%;width:${c.sharePct}%;background:linear-gradient(90deg,#38bdf8,#f97316)"></div></div>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔥 ${esc(t("v46BlameTitle", "Bandwidth Blame-O-Meter (Top Consumers)"))}</h3>
        <button type="button" class="btn xs" id="v46-blame-ref">🔄</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:7px">${rows || `<div class="hint">${esc(t("v46BlameEmpty", "Waiting for active NetFlow or router client traffic telemetry."))}</div>`}</div>
    `;
    card.querySelector("#v46-blame-ref")?.addEventListener("click", mountBlameCard);
  }

  // ── 8. Interactive IPv6 Prefix & SLAAC Visualizer (Stats) ─────────────────
  async function mountIpv6Card() {
    const card = ensureCard("stats-grid", "v46-ipv6-card");
    if (!card) return;
    let d = { ispPrefix: "", prefixRotated: false, allocations: [], hosts: [] };
    try { d = await fetchJson("/api/v46/ipv6"); } catch (_) {}
    const allocs = (d.allocations || []).map((a) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 7px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span><b>${esc(a.vlan)}</b> · <code>${esc(a.subnet)}</code> <span class="badge">${esc(a.mode)}</span></span>
        <button type="button" class="btn xs danger v46-v6-del" data-id="${esc(a.id)}">✕</button>
      </div>`).join("");
    const hosts = (d.hosts || []).slice(0, 10).map((h) => `<span class="badge" title="${esc(h.ipv6)}">${esc(h.label)}: ${esc(h.mode)}</span>`).join(" ");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🌐 ${esc(t("v46Ipv6Title", "IPv6 Prefix & SLAAC Visualizer"))}</h3>
        <span class="badge">${d.hostCount || 0} IPv6</span>
      </div>
      ${d.prefixRotated ? `<div style="margin-bottom:6px;padding:6px 8px;border:1px solid #f59e0b;border-radius:6px;background:rgba(245,158,11,.12);color:#fbbf24;font-size:11px">⚠️ ISP Prefix Rotated: ${esc(d.prevPrefix)} → ${esc(d.ispPrefix)}</div>` : ""}
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-v6-isp" type="text" value="${esc(d.ispPrefix || "")}" placeholder="ISP Prefix (e.g. 2001:db8:abcd::/56)" style="flex:1.4;min-width:170px" />
        <input id="v46-v6-vlan" type="text" placeholder="VLAN" style="width:75px" />
        <input id="v46-v6-sub" type="text" placeholder="::10::/64" style="width:110px" />
        <button type="button" class="btn xs primary" id="v46-v6-save">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:6px">${allocs || `<div class="hint">${esc(t("v46Ipv6Empty", "No /64 VLAN allocations recorded yet."))}</div>`}</div>
      <div style="display:flex;gap:4px;flex-wrap:wrap">${hosts}</div>
    `;
    card.querySelector("#v46-v6-save")?.addEventListener("click", async () => {
      try {
        const sub = card.querySelector("#v46-v6-sub")?.value?.trim();
        await fetchJson("/api/v46/ipv6", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            ispPrefix: card.querySelector("#v46-v6-isp")?.value?.trim(),
            addAllocation: sub ? { vlan: card.querySelector("#v46-v6-vlan")?.value?.trim() || "LAN", subnet: sub, mode: "SLAAC + RDNSS" } : null,
          }),
        });
        mountIpv6Card();
      } catch (_) {}
    });
    card.querySelectorAll(".v46-v6-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/ipv6", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ deleteAllocationId: b.dataset.id }) }); mountIpv6Card(); } catch (_) {}
    }));
  }

  // ── 9. Latency & Game-Server / Cloud-Region Live Ping Matrix (Stats) ──────
  async function mountPingMatrixCard() {
    const card = ensureCard("stats-grid", "v46-ping-matrix-card");
    if (!card) return;
    let d = { targets: [] };
    try { d = await fetchJson("/api/v46/ping-matrix"); } catch (_) {}
    const tiles = (d.targets || []).map((tg) => {
      const ms = tg.avgMs;
      const bg = ms == null ? "var(--surface,#0b1120)" : (ms < 25 ? "rgba(34,197,94,.18)" : (ms < 75 ? "rgba(245,158,11,.18)" : "rgba(239,68,68,.20)"));
      return `<div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:${bg};font-size:11.5px;position:relative">
        <div style="display:flex;justify-content:space-between;align-items:center"><b>${esc(tg.name)}</b><button type="button" class="btn xs danger v46-pm-del" data-id="${esc(tg.id)}" style="padding:1px 5px">✕</button></div>
        <div class="hint" style="font-size:10.5px">${esc(tg.host)} · ${esc(tg.region)}</div>
        <div style="margin-top:4px;font-weight:700;font-size:13px">${ms != null ? `${ms} ms <span class="hint" style="font-weight:400;font-size:10.5px">±${tg.jitterMs}ms · ${tg.lossPct}% loss</span>` : "—"}</div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🎮 ${esc(t("v46PingMatrixTitle", "Latency & Cloud / Game-Server Matrix"))}</h3>
        <button type="button" class="btn xs" id="v46-pm-run">▶ ${esc(t("v46PingRunBtn", "Ping All"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-pm-name" type="text" placeholder="Work VPN / Steam EU" style="flex:1;min-width:110px" />
        <input id="v46-pm-host" type="text" placeholder="1.1.1.1" style="flex:1;min-width:110px" />
        <input id="v46-pm-reg" type="text" placeholder="${esc(t("v47RegionLbl", "Region"))}" style="width:85px" />
        <button type="button" class="btn xs primary" id="v46-pm-add">＋</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:7px">${tiles}</div>
    `;
    card.querySelector("#v46-pm-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/ping-matrix", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v46-pm-name")?.value?.trim(),
            host: card.querySelector("#v46-pm-host")?.value?.trim(),
            region: card.querySelector("#v46-pm-reg")?.value?.trim() || "Custom",
          }),
        });
        mountPingMatrixCard();
      } catch (_) {}
    });
    card.querySelector("#v46-pm-run")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/ping-matrix/run", { method: "POST", headers: adminHeaders(), body: "{}" }); mountPingMatrixCard(); } catch (_) {}
    });
    card.querySelectorAll(".v46-pm-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/ping-matrix/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountPingMatrixCard(); } catch (_) {}
    }));
  }

  // ── 10. Interactive PoE Budget & Switch Thermal Planner (Stats) ───────────
  async function mountPoeCard() {
    const card = ensureCard("stats-grid", "v46-poe-card");
    if (!card) return;
    let d = { switches: [] };
    try { d = await fetchJson("/api/v46/poe-planner"); } catch (_) {}
    const swHtml = (d.switches || []).map((sw) => {
      const devs = (sw.devices || []).map((pd) => `<span class="badge">${esc(pd.name)} (${pd.watts}W) <a href="#" class="v46-poe-ddel" data-sw="${esc(sw.id)}" data-dev="${esc(pd.id)}" style="color:inherit;text-decoration:none;margin-left:3px">×</a></span>`).join(" ");
      return `<div style="padding:8px;border:1px solid ${sw.warning ? "rgba(239,68,68,.55)" : "var(--border)"};border-radius:8px;font-size:12px">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <b>⚡ ${esc(sw.name)}</b>
          <span><b>${sw.usedWatts}W / ${sw.budgetWatts}W</b> (${sw.utilizationPct}%) · 🌡 ${sw.projectedTempC}°C ${sw.warning ? "⚠️" : ""}
            <button type="button" class="btn xs danger v46-poe-sdel" data-sw="${esc(sw.id)}" style="margin-left:4px">✕</button>
          </span>
        </div>
        <div style="height:6px;background:var(--surface,#0b1120);border-radius:99px;overflow:hidden;margin:5px 0"><div style="height:100%;width:${Math.min(100, sw.utilizationPct)}%;background:${sw.warning ? "#ef4444" : "#22c55e"}"></div></div>
        <div style="display:flex;gap:4px;flex-wrap:wrap;margin-bottom:5px">${devs || `<span class="hint">${esc(t("v47NoPoeLoads", "No PoE loads added"))}</span>`}</div>
        <div class="v24-row" style="gap:4px">
          <input class="v46-poe-dname" data-sw="${esc(sw.id)}" type="text" placeholder="AP / Camera" style="flex:1" />
          <select class="btn xs v46-poe-dcls" data-sw="${esc(sw.id)}"><option value="802.3af">802.3af (15.4W)</option><option value="802.3at">802.3at (30W)</option><option value="802.3bt-60">802.3bt (60W)</option><option value="802.3bt-90">802.3bt (90W)</option></select>
          <button type="button" class="btn xs primary v46-poe-dadd" data-sw="${esc(sw.id)}">＋</button>
        </div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head"><h3>⚡ ${esc(t("v46PoeTitle", "PoE Budget & Switch Thermal Planner"))}</h3></div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-poe-name" type="text" placeholder="Core-PoE-SW1" style="flex:1.2;min-width:130px" />
        <input id="v46-poe-watts" type="number" value="180" style="width:75px" title="PoE Budget (W)" />
        <button type="button" class="btn xs primary" id="v46-poe-add">＋ ${esc(t("v46AddSwitchBtn", "Add Switch"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:7px">${swHtml || `<div class="hint">${esc(t("v46PoeEmpty", "Add a PoE switch above to plan 802.3af/at/bt power draw and thermal headroom."))}</div>`}</div>
    `;
    card.querySelector("#v46-poe-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/poe-planner", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({ name: card.querySelector("#v46-poe-name")?.value?.trim(), budgetWatts: Number(card.querySelector("#v46-poe-watts")?.value || 120) }),
        });
        mountPoeCard();
      } catch (_) {}
    });
    card.querySelectorAll(".v46-poe-dadd").forEach((b) => b.addEventListener("click", async () => {
      const sw = b.dataset.sw;
      const nm = card.querySelector(`.v46-poe-dname[data-sw="${sw}"]`)?.value?.trim() || "PoE Device";
      const cls = card.querySelector(`.v46-poe-dcls[data-sw="${sw}"]`)?.value || "802.3at";
      try { await fetchJson("/api/v46/poe-planner", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "add_device", switchId: sw, name: nm, poeClass: cls }) }); mountPoeCard(); } catch (_) {}
    }));
    card.querySelectorAll(".v46-poe-ddel").forEach((a) => a.addEventListener("click", async (e) => {
      e.preventDefault();
      try { await fetchJson("/api/v46/poe-planner", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "del_device", switchId: a.dataset.sw, deviceId: a.dataset.dev }) }); mountPoeCard(); } catch (_) {}
    }));
    card.querySelectorAll(".v46-poe-sdel").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/poe-planner", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "del_switch", switchId: b.dataset.sw }) }); mountPoeCard(); } catch (_) {}
    }));
  }

  function refreshStats() {
    mountFederationCard();
    mountCamerasCard();
    mountSmartCard();
    mountBlameCard();
    mountIpv6Card();
    mountPingMatrixCard();
    mountPoeCard();
  }

  function refreshAudit() {
    mountCanaryCard();
    mountCveCard();
    mountChangesCard();
  }

  function refreshAll() { refreshStats(); refreshAudit(); }

  window.LanMapV46 = { refreshAll, refreshStats, refreshAudit, refreshLanguage: refreshAll };

  function mountCanarySettingsShortcut() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v46-canary-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v46-canary-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "security";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🍯 ${esc(t("v46CanaryTitle", "Canary / Honeypot Port Trap"))}</h3>
        <button type="button" class="btn xs primary" id="v46-canary-jump">🛡️ ${esc(t("v46OpenAuditBtn", "Open in Audit ↗"))}</button>
      </div>
      <p class="hint" style="margin:0">${esc(t("v46CanaryEmpty", "No intrusion tripwire hits recorded. Arm decoy ports above to detect LAN port scanners."))}</p>
    `;
    grid.appendChild(card);
    card.querySelector("#v46-canary-jump")?.addEventListener("click", () => {
      document.getElementById("tab-audit")?.click();
      setTimeout(() => document.getElementById("v46-canary-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 120);
    });
  }

  function boot() {
    mountCanarySettingsShortcut();
    setTimeout(refreshAll, 650);
    document.getElementById("tab-stats")?.addEventListener("click", refreshStats);
    document.getElementById("tab-audit")?.addEventListener("click", refreshAudit);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
