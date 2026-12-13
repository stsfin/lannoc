/* LAN NOC v5.3 — Phase 12 UI:
 * 1. LAN NOC Plugin SDK (/data/plugins/) Manager (Settings -> Automation) + Dynamic Plugin Stats Cards (Stats)
 * 2. Live Incident War Room (Audit) + Floating Active War Room Map Overlay (Map)
 */
(() => {
  "use strict";

  const t = (k, fb) => (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ico = (name, size = 13) => (window.LanMapIcons?.svg ? window.LanMapIcons.svg(name, size) : "");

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

  // ── 1. LAN NOC Plugin SDK Manager (Settings -> Automation) ────────────────
  async function mountPluginSdkCard() {
    const view = document.getElementById("settings-view");
    if (!view) return;
    let card = document.getElementById("v53-plugins-card");
    if (!card) {
      const anchor = view.querySelector(".settings-grid") || view;
      card = document.createElement("div");
      card.id = "v53-plugins-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "automation";
      card.dataset.settingsCat = "automation";
      anchor.appendChild(card);
    }
    await refreshPluginSdkCard(card);
    window._refreshSettingsHub?.();
  }

  function trCap(c) {
    if (c === "poller") return t("v53CapPoller", "Poller");
    if (c === "stats_card") return t("v53CapStatsCard", "Stats Card");
    if (c === "flow_block") return t("v53CapFlowBlock", "Flow Block");
    return c;
  }

  function trPlugName(p) {
    return p && p.id === "sample_ping_health" ? t("v53SamplePlugName", p.name) : (p?.name || "");
  }

  function trPlugDesc(p) {
    return p && p.id === "sample_ping_health" ? t("v53SamplePlugDesc", p.description) : (p?.description || "");
  }

  const HIDE_SAMPLE_STATS_KEY = "lanmap_hide_sample_sdk_stats_v1";
  function isHideSampleStats() {
    try { return localStorage.getItem(HIDE_SAMPLE_STATS_KEY) === "1"; } catch (_) { return false; }
  }
  function setHideSampleStats(v) {
    try { localStorage.setItem(HIDE_SAMPLE_STATS_KEY, v ? "1" : "0"); } catch (_) {}
  }

  async function refreshPluginSdkCard(card) {
    if (!card) return;
    let d = { plugins: [], flowBlocks: [], statsCards: [], pluginsDir: "/data/plugins" };
    try { d = await fetchJson("/api/v53/plugins"); } catch (_) {}
    const rows = (d.plugins || []).map((p) => {
      const caps = (p.capabilities || []).map((c) => `<span class="badge" style="font-size:10px">${esc(trCap(c))}</span>`).join(" ");
      const desc = trPlugDesc(p);
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 9px;border:1px solid var(--border);border-radius:8px;flex-wrap:wrap">
        <div>
          <b>${esc(trPlugName(p))}</b> <small class="hint">v${esc(p.version)} · ${esc(p.file)}</small> ${caps}
          ${desc ? `<div class="hint" style="font-size:11px">${esc(desc)}</div>` : ""}
          ${p.error ? `<div style="color:#f87171;font-size:11px">⚠ ${esc(p.error)}</div>` : ""}
        </div>
        <div style="display:flex;gap:5px;align-items:center">
          ${p.loaded && (p.capabilities || []).includes("poller") ? `<button type="button" class="btn xs" data-plug-run="${esc(p.id)}">▶ ${esc(t("v53PlugRunBtn", "Run"))}</button>` : ""}
          <button type="button" class="btn xs ${p.enabled ? "" : "primary"}" data-plug-tog="${esc(p.id)}" data-plug-en="${p.enabled ? "0" : "1"}">${p.enabled ? esc(t("v53PlugDisable", "Disable")) : esc(t("v53PlugEnable", "Enable"))}</button>
        </div>
      </div>`;
    }).join("");
    const fbTxt = (d.flowBlocks || []).map((b) => `<code>${esc(b.pluginId)}:${esc(b.id)}</code>`).join(", ");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🧩 ${esc(t("v53PlugTitle", "LAN NOC Plugin SDK (/data/plugins/)"))} <span class="badge">${(d.plugins || []).length}</span></h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v53-plug-guide">📖 ${esc(t("v53PlugGuideBtn", "SDK Guide & Example"))}</button>
          <button type="button" class="btn xs primary" id="v53-plug-scaffold">✨ ${esc(t("v53PlugScaffoldBtn", "Create Sample Plugin"))}</button>
          <button type="button" class="btn xs" id="v53-plug-reload">🔄 ${esc(t("v53PlugReloadBtn", "Hot-Reload"))}</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v53PlugHint", "Drop Python plugins into /data/plugins/*.py to add custom vendor pollers, Stats cards, and Visual Flow Builder blocks (use the 🧩 Plugin SDK Block node in Flows) without modifying core files."))}</p>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:8px">
        <div class="hint" style="font-size:11px;display:inline-flex;align-items:center;gap:5px;flex-wrap:wrap"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("box", 13, true) : ""}</span><code>${esc(d.pluginsDir || "/data/plugins")}</code>${fbTxt ? ` · <span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("zap", 13, true) : ""}</span>Flow Blocks: ${fbTxt}` : ""}</div>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v53-hide-sample-stats" ${isHideSampleStats() ? "checked" : ""}/> ${esc(t("v53HideSampleStats", "Hide sample SDK card from Stats"))}</label>
      </div>
      <div style="display:flex;flex-direction:column;gap:6px">${rows || `<div class="hint">${esc(t("v53PlugEmpty", "No drop-in plugins found yet. Click Create Sample Plugin to scaffold a working starter plugin."))}</div>`}</div>
      <div id="v53-plug-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
    `;
    const msg = card.querySelector("#v53-plug-msg");
    card.querySelector("#v53-hide-sample-stats")?.addEventListener("change", (ev) => {
      setHideSampleStats(Boolean(ev.target.checked));
      mountPluginStatsCards();
    });
    card.querySelector("#v53-plug-guide")?.addEventListener("click", () => openPluginSdkModal());
    card.querySelector("#v53-plug-reload")?.addEventListener("click", async () => {
      await fetchJson("/api/v53/plugins/reload", { method: "POST", headers: adminHeaders(), body: "{}" });
      await refreshPluginSdkCard(card);
      mountPluginStatsCards();
    });
    card.querySelector("#v53-plug-scaffold")?.addEventListener("click", async () => {
      const r = await fetchJson("/api/v53/plugins/scaffold", { method: "POST", headers: adminHeaders(), body: "{}" });
      await refreshPluginSdkCard(card);
      mountPluginStatsCards();
      const m2 = card.querySelector("#v53-plug-msg");
      if (m2) m2.textContent = `✅ Created ${r.created || "sample_ping_health.py"} & hot-loaded.`;
    });
    card.querySelectorAll("[data-plug-tog]").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v53/plugins/toggle", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.plugTog, enabled: b.dataset.plugEn === "1" }) });
        await refreshPluginSdkCard(card);
        mountPluginStatsCards();
      });
    });
    card.querySelectorAll("[data-plug-run]").forEach((b) => {
      b.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v53/plugins/run", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.plugRun, action: "poll" }) });
          if (msg) msg.textContent = `✅ ${b.dataset.plugRun}: ${JSON.stringify(r.result)}`;
        } catch (e) { if (msg) msg.textContent = `❌ ${e.message}`; }
      });
    });
  }

  // ── 2. Dynamic Plugin Stats Cards (Stats) ─────────────────────────────────
  async function mountPluginStatsCards() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let d = { statsCards: [] };
    try { d = await fetchJson("/api/v53/plugins"); } catch (_) { return; }
    let host = document.getElementById("v53-plugin-stats-card");
    const cards = (d.statsCards || []).filter((c) => !(isHideSampleStats() && c.pluginId === "sample_ping_health"));
    if (!cards.length) {
      if (host) host.remove();
      return;
    }
    if (!host) {
      host = document.createElement("div");
      host.id = "v53-plugin-stats-card";
      host.className = "stats-chart-card full-span";
      grid.appendChild(host);
    }
    host.innerHTML = `
      <div class="v24-head" style="margin-bottom:8px"><h3>🧩 ${esc(t("v53PlugStatsTitle", "Plugin SDK Telemetry Cards"))}</h3></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px">
        ${cards.map((c) => `
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface,rgba(15,23,42,.55))">
            <div style="font-size:12px;font-weight:700;color:var(--accent)">${esc(c.pluginId === "sample_ping_health" ? t("v53SamplePlugCardTitle", c.title) : c.title)}</div>
            <div style="font-size:20px;font-weight:800;margin:4px 0">${esc(c.value)}</div>
            <div class="hint" style="font-size:11px;margin-bottom:6px">${esc(c.subtitle)}</div>
            ${(c.rows || []).map((r) => `<div style="display:flex;justify-content:space-between;font-size:11px;border-top:1px solid rgba(148,163,184,.14);padding-top:3px"><span>${esc(r.label)}</span><b>${esc(r.value)}</b></div>`).join("")}
          </div>`).join("")}
      </div>
    `;
  }

  // ── 3. Live Incident War Room (Audit + Map Overlay) ───────────────────────
  async function mountWarRoomCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v53-warroom-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v53-warroom-card";
      card.className = "stats-chart-card full-span";
      grid.prepend(card);
    }
    await refreshWarRoomCard(card);
  }

  function renderMapWarRoomOverlay(d) {
    const mapView = document.getElementById("map-view");
    if (!mapView) return;
    let bar = document.getElementById("v53-map-warroom-overlay");
    const hasStuff = d.active || (d.locks || []).length > 0 || (d.notes || []).length > 0;
    if (!hasStuff) {
      if (bar) bar.remove();
      return;
    }
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "v53-map-warroom-overlay";
      bar.style.cssText = "position:absolute;top:12px;right:14px;z-index:30;max-width:340px;background:var(--panel2);border:1.5px solid #ef4444;border-radius:12px;padding:10px 12px;box-shadow:0 12px 32px rgba(0,0,0,.45);font-size:12px;color:#f8fafc";
      mapView.appendChild(bar);
    }
    const inc = d.incident;
    const lockHtml = (d.locks || []).map((l) => `<div style="font-size:11px;color:#fbbf24">🔒 <b>${esc(l.nodeLabel)}</b> locked by ${esc(l.owner)} (${l.remainingSec}s)</div>`).join("");
    const noteHtml = (d.notes || []).slice(0, 4).map((n) => `<div style="font-size:11px;margin-top:3px;cursor:pointer" data-wr-jump="${esc(n.nodeId)}">📌 <b>${esc(n.nodeLabel)}</b>: ${esc(n.text)} <span class="hint">(${esc(n.author)})</span></div>`).join("");
    bar.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px">
        <b style="color:#f87171">🚨 ${inc ? esc(inc.title) : esc(t("v53WrTitle", "Live Incident War Room"))}</b>
        ${inc ? `<span class="badge" style="background:#dc2626;color:#fff;font-size:10px">${esc(inc.owner)}</span>` : ""}
      </div>
      ${lockHtml}
      ${noteHtml}
    `;
    bar.querySelectorAll("[data-wr-jump]").forEach((el) => {
      el.addEventListener("click", () => {
        const nid = el.dataset.wrJump;
        if (nid && window.LanMapApp?.setSelected) {
          window.LanMapApp.setSelected({ kind: "node", id: nid });
          window.LanMapApp.render?.();
          window.LanMapApp.renderInspector?.();
        }
      });
    });
  }

  async function refreshWarRoomCard(card) {
    if (!card) return;
    let d = { active: false, incident: null, notes: [], locks: [], engineers: [] };
    try { d = await fetchJson("/api/v53/warroom"); } catch (_) {}
    renderMapWarRoomOverlay(d);

    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    const nodeOpts = nodes.map((n) => `<option value="${esc(n.id)}" data-lbl="${esc(n.label || n.id)}">${esc(n.label || n.id)}</option>`).join("");
    const inc = d.incident;
    const locksHtml = (d.locks || []).map((l) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid #f59e0b;border-radius:7px;font-size:11.5px">
        <span>🔒 <b>${esc(l.nodeLabel)}</b> — ${esc(l.owner)} (${esc(l.action)}, ${l.remainingSec}s)</span>
        <button type="button" class="btn xs" data-wr-unlock="${esc(l.nodeId)}">🔓 ${esc(t("v53WrUnlock", "Unlock"))}</button>
      </div>`).join("");
    const notesHtml = (d.notes || []).slice(0, 8).map((n) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px;gap:8px">
        <span>📌 <b>${esc(n.nodeLabel)}</b>: ${esc(n.text)} <small class="hint">· ${esc(n.author)} ${(n.ts || "").slice(11, 16)}</small></span>
        <button type="button" class="btn xs" data-wr-delnote="${esc(n.id)}">✕</button>
      </div>`).join("");

    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3 style="display:inline-flex;align-items:center;gap:6px">${ico("alert", 15)} ${esc(t("v53WrTitle", "Live Incident War Room (Multi-User)"))} ${d.active ? `<span class="badge" style="background:#dc2626;color:#fff">${esc(t("v53WrActive", "ACTIVE"))} · ${esc(inc?.owner || "Admin")}</span>` : `<span class="badge">${esc(t("v53WrStandby", "STANDBY"))}</span>`}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <label style="display:inline-flex;align-items:center;gap:5px;font-size:11.5px;color:var(--muted)" title="${esc(t("v53WrEngineerTip", "Your name shown on incident ownership, device locks, and pinned War Room notes"))}">
            <span style="display:inline-flex;align-items:center;gap:4px">${ico("user", 13)} ${esc(t("v53WrEngineerLbl", "Engineer"))}:</span>
            <input id="v53-wr-actor" type="text" value="${esc(localStorage.getItem("lannoc_wr_actor") || "Admin")}" placeholder="${esc(t("v53WrEngineerPh", "Your name"))}" style="width:120px" />
          </label>
          ${d.active
            ? `<button type="button" class="btn xs" id="v53-wr-claim" style="display:inline-flex;align-items:center;gap:4px">${ico("user", 12)} ${esc(t("v53WrClaimBtn", "Claim Ownership"))}</button>
               <button type="button" class="btn xs primary" id="v53-wr-resolve" style="display:inline-flex;align-items:center;gap:4px">${ico("check", 12)} ${esc(t("v53WrResolveBtn", "Resolve Incident"))}</button>`
            : `<input id="v53-wr-title" type="text" placeholder="${esc(t("v53WrTitlePh", "Outage title (e.g. Core Switch Down)"))}" style="width:210px" />
               <button type="button" class="btn xs danger" id="v53-wr-open" style="display:inline-flex;align-items:center;gap:4px">${ico("alert", 12)} ${esc(t("v53WrOpenBtn", "Open War Room"))}</button>`}
          <a class="btn xs" href="/api/v63/warroom/postmortem?format=md" download="lannoc-incident-postmortem.md" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px" title="Export Incident Post-Mortem Markdown">${ico("fileText", 12)} MD</a>
          <a class="btn xs" href="/api/v63/warroom/postmortem?format=html" target="_blank" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px" title="Open Printable Incident Post-Mortem PDF">${ico("printer", 12)} Print-PDF</a>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v53WrHint", "Coordinate active outages across multiple engineers: assign incident ownership, lock switches/routers to prevent simultaneous reboots, and pin live War Room notes directly onto affected Map nodes."))}</p>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px;display:inline-flex;align-items:center;gap:6px">${ico("lock", 13)} ${esc(t("v53WrLocksHdr", "Device Action Collision Locks (Anti-Double-Reboot)"))}</div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v53-wr-lock-node" class="btn xs" style="flex:1">${nodeOpts || `<option value="core-sw1">Core Switch</option>`}</select>
            <input id="v53-wr-lock-act" type="text" value="${esc(t("v53WrDefaultAct", "Reboot / Maintenance"))}" style="width:135px" />
            <button type="button" class="btn xs danger" id="v53-wr-lock-btn" style="display:inline-flex;align-items:center;gap:4px">${ico("lock", 12)} ${esc(t("v53WrLockBtn", "Lock (5m)"))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px">${locksHtml || `<div class="hint" style="font-size:11px">${esc(t("v53WrNoLocks", "No devices currently locked."))}</div>`}</div>
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px;display:inline-flex;align-items:center;gap:6px">${ico("pin", 13)} ${esc(t("v53WrNotesHdr", "Pinned Map-Node War Room Notes"))}</div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v53-wr-note-node" class="btn xs" style="width:140px">${nodeOpts || `<option value="general">General</option>`}</select>
            <input id="v53-wr-note-txt" type="text" placeholder="${esc(t("v53WrNotePh", "Pin live status note onto node…"))}" style="flex:1" />
            <button type="button" class="btn xs primary" id="v53-wr-note-btn" style="display:inline-flex;align-items:center;gap:4px">${ico("pin", 12)} ${esc(t("v53WrPinBtn", "Pin"))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px">${notesHtml || `<div class="hint" style="font-size:11px">${esc(t("v53WrNoNotes", "No War Room notes pinned yet."))}</div>`}</div>
        </div>
      </div>
      <div id="v53-wr-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
    `;

    const getActor = () => {
      const a = card.querySelector("#v53-wr-actor")?.value?.trim() || "Admin";
      try { localStorage.setItem("lannoc_wr_actor", a); } catch (_) {}
      return a;
    };
    const msg = card.querySelector("#v53-wr-msg");
    card.querySelector("#v53-wr-open")?.addEventListener("click", async () => {
      await fetchJson("/api/v53/warroom/incident", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "open", owner: getActor(), title: card.querySelector("#v53-wr-title")?.value?.trim() || "Active Network Outage" }) });
      await refreshWarRoomCard(card);
    });
    card.querySelector("#v53-wr-claim")?.addEventListener("click", async () => {
      await fetchJson("/api/v53/warroom/incident", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "claim", owner: getActor() }) });
      await refreshWarRoomCard(card);
    });
    card.querySelector("#v53-wr-resolve")?.addEventListener("click", async () => {
      await fetchJson("/api/v53/warroom/incident", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "resolve", owner: getActor() }) });
      await refreshWarRoomCard(card);
    });
    card.querySelector("#v53-wr-lock-btn")?.addEventListener("click", async () => {
      const sel = card.querySelector("#v53-wr-lock-node");
      const opt = sel?.selectedOptions?.[0];
      try {
        await fetchJson("/api/v53/warroom/lock", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ nodeId: sel?.value, nodeLabel: opt?.dataset?.lbl || sel?.value, owner: getActor(), action: card.querySelector("#v53-wr-lock-act")?.value?.trim() || "Maintenance", ttlSec: 300 }) });
        await refreshWarRoomCard(card);
      } catch (e) { if (msg) msg.textContent = `⚠️ ${e.message}`; }
    });
    card.querySelectorAll("[data-wr-unlock]").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v53/warroom/unlock", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ nodeId: b.dataset.wrUnlock, owner: getActor(), force: true }) });
        await refreshWarRoomCard(card);
      });
    });
    card.querySelector("#v53-wr-note-btn")?.addEventListener("click", async () => {
      const sel = card.querySelector("#v53-wr-note-node");
      const opt = sel?.selectedOptions?.[0];
      const txt = card.querySelector("#v53-wr-note-txt")?.value?.trim();
      if (!txt) return;
      await fetchJson("/api/v53/warroom/note", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ nodeId: sel?.value, nodeLabel: opt?.dataset?.lbl || sel?.value, author: getActor(), text: txt }) });
      await refreshWarRoomCard(card);
    });
    card.querySelectorAll("[data-wr-delnote]").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v53/warroom/note/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.wrDelnote }) });
        await refreshWarRoomCard(card);
      });
    });
  }

  // ── 4. Zero-Trust Remote Edge Ring (Settings Card + Conditional Map Viewer) ──
  let _reExpanded = false;

  async function mountRemoteEdgeSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v53-remote-edge-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v53-remote-edge-card";
      card.dataset.v26Cat = "network";
      grid.appendChild(card);
    }
    let d = { enabled: false, active: false, peers: [], onlineCount: 0, totalCount: 0 };
    try { d = await fetchJson("/api/v53/remote-edge"); } catch (_) {}
    const isAct = Boolean(d.active);
    const provCol = { wireguard: "#38bdf8", tailscale: "#a78bfa", warp: "#fb923c", zerotier: "#facc15" };
    const peerRows = (d.peers || []).map((p) => {
      const col = provCol[p.provider] || "#38bdf8";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 6px;border:1px solid var(--border);border-radius:6px;font-size:11.5px;margin-bottom:4px">
        <span><b style="color:${p.online === false ? "#ef4444" : "#22c55e"}">●</b> <b>${esc(p.name)}</b> <span class="badge" style="font-size:9.5px;border-color:${col};color:${col}">${esc(p.provider)}</span></span>
        <span class="hint">${esc(p.tunnelIp)} · ${p.latencyMs}ms ${!p.auto ? `<button type="button" class="btn xs danger" data-sre-del="${esc(p.id)}" style="padding:1px 5px">✕</button>` : ""}</span>
      </div>`;
    }).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🛡️ ${esc(t("v53ReTitle", "Zero-Trust Remote Edge Ring"))}</h2>
          <span class="badge ${isAct ? "ok" : ""}">${esc(isAct ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
      </div>
      <p class="hint">${esc(t("v53ReSettingsHint", "Display a WireGuard, Tailscale, Cloudflare WARP, or ZeroTier Remote Edge Ring on the Map. Auto-activates when VPN Mesh or Cloudflare is enabled, or manage manual edge peers below."))}</p>
      <label class="chk" style="margin:6px 0 10px"><input type="checkbox" id="v53-sre-en" ${d.enabled ? "checked" : ""} /><span>${esc(t("v53ReEnable", "Show Remote Edge Ring on Map"))}</span></label>
      <div class="v24-row" style="gap:6px;flex-wrap:wrap;margin-bottom:8px">
        <input id="v53-sre-name" type="text" placeholder="${esc(t("v53ReNamePh", "Peer name"))}" style="flex:1;min-width:110px" />
        <select id="v53-sre-prov" style="width:115px"><option value="wireguard">WireGuard</option><option value="tailscale">Tailscale</option><option value="warp">WARP</option><option value="zerotier">ZeroTier</option></select>
        <input id="v53-sre-ip" type="text" placeholder="${esc(t("v53ReIpPh", "10.8.0.2"))}" style="width:105px" />
        <button type="button" class="btn xs primary" id="v53-sre-add">＋</button>
      </div>
      <div style="max-height:150px;overflow:auto">${peerRows || `<div class="hint" style="font-size:11px">${esc(t("v53ReEmpty", "No WireGuard, Tailscale, WARP, or ZeroTier peers yet."))}</div>`}</div>
    `;
    card.querySelector("#v53-sre-en")?.addEventListener("change", async (e) => {
      await fetchJson("/api/v53/remote-edge", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({ enabled: Boolean(e.target.checked) }),
      });
      await mountRemoteEdgeSettingsCard();
      await mountRemoteEdgeRing();
    });
    card.querySelector("#v53-sre-add")?.addEventListener("click", async () => {
      await fetchJson("/api/v53/remote-edge", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          name: card.querySelector("#v53-sre-name")?.value?.trim() || "Remote Laptop",
          provider: card.querySelector("#v53-sre-prov")?.value || "wireguard",
          tunnelIp: card.querySelector("#v53-sre-ip")?.value?.trim() || "10.8.0.2",
        }),
      });
      await mountRemoteEdgeSettingsCard();
      await mountRemoteEdgeRing();
    });
    card.querySelectorAll("[data-sre-del]").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v53/remote-edge/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.sreDel }) });
        await mountRemoteEdgeSettingsCard();
        await mountRemoteEdgeRing();
      });
    });
  }

  async function mountRemoteEdgeRing() {
    const dock = document.getElementById("bottom-left-dock");
    const mapView = document.getElementById("map-view");
    if (!dock && !mapView) return;
    let d = { enabled: false, active: false, peers: [], onlineCount: 0, totalCount: 0 };
    try { d = await fetchJson("/api/v53/remote-edge"); } catch (_) {}
    let host = document.getElementById("v53-remote-edge-widget");
    if (!d.active) {
      if (host) host.remove();
      _reExpanded = false;
      return;
    }
    if (!host) {
      host = document.createElement("div");
      host.id = "v53-remote-edge-widget";
      if (dock) {
        host.style.cssText = "pointer-events:auto;align-self:flex-start;font-size:12px;color:var(--text)";
        dock.insertBefore(host, dock.firstChild);
      } else {
        host.style.cssText = "position:absolute;left:14px;bottom:112px;z-index:28;font-size:12px;color:var(--text)";
        mapView.appendChild(host);
      }
    }
    if (!_reExpanded) {
      host.innerHTML = `<button type="button" id="v53-re-toggle" class="btn xs" style="background:var(--overlay-bg,var(--panel));border:1px solid var(--accent,#38bdf8);color:var(--text);box-shadow:0 4px 14px rgba(0,0,0,.22)">🛡️ ${esc(t("v53RePill", "Remote Edge"))} <span class="badge" style="margin-left:4px;background:${d.onlineCount ? "#16a34a" : "#64748b"};color:#fff">${d.onlineCount}/${d.totalCount}</span></button>`;
      host.querySelector("#v53-re-toggle")?.addEventListener("click", () => { _reExpanded = true; mountRemoteEdgeRing(); });
      return;
    }
    const provCol = { wireguard: "#38bdf8", tailscale: "#a78bfa", warp: "#fb923c", zerotier: "#facc15" };
    const peers = d.peers || [];
    const cx = 110, cy = 82, rad = 58;
    const svgNodes = peers.slice(0, 12).map((p, idx) => {
      const ang = (idx / Math.max(1, Math.min(12, peers.length))) * Math.PI * 2 - Math.PI / 2;
      const x = cx + Math.cos(ang) * rad;
      const y = cy + Math.sin(ang) * rad;
      const col = p.online === false ? "#ef4444" : (provCol[p.provider] || "#38bdf8");
      return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="${col}" stroke-opacity="0.45" stroke-dasharray="3 3"/>
        <circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="6" fill="${col}"/>
        <title>${esc(p.name)} (${esc(p.provider)} · ${esc(p.tunnelIp)} · ${p.latencyMs}ms)</title>`;
    }).join("");
    const rows = peers.map((p) => {
      const col = provCol[p.provider] || "#38bdf8";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:3px 0;border-bottom:1px solid rgba(148,163,184,.15);font-size:11px">
        <span><b style="color:${p.online === false ? "#ef4444" : "#22c55e"}">●</b> <b>${esc(p.name)}</b> <span class="badge" style="font-size:9px;border-color:${col};color:${col}">${esc(p.provider)}</span></span>
        <span class="hint">${esc(p.tunnelIp)} · ${p.handshakeSec}s · ${p.latencyMs}ms</span>
      </div>`;
    }).join("");

    host.innerHTML = `
      <div style="width:310px;max-width:90vw;background:var(--overlay-bg,var(--panel));color:var(--text);border:1.5px solid var(--accent,#38bdf8);border-radius:12px;padding:10px 12px;box-shadow:0 16px 40px rgba(0,0,0,.35)">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
          <h3 style="margin:0;font-size:13px;font-weight:700;display:inline-flex;align-items:center">🛡️ ${esc(t("v53ReTitle", "Zero-Trust Remote Edge Ring"))}</h3>
          <button type="button" class="btn xs" id="v53-re-close" title="${esc(t("close", "Close"))}">✕</button>
        </div>
        <div style="text-align:center;margin-bottom:6px">
          <svg width="220" height="164" viewBox="0 0 220 164">
            <circle cx="${cx}" cy="${cy}" r="${rad}" fill="none" stroke="var(--accent,#38bdf8)" stroke-opacity="0.32" stroke-dasharray="4 4"/>
            ${svgNodes}
            <circle cx="${cx}" cy="${cy}" r="18" fill="var(--panel-2,#0f172a)" stroke="var(--accent,#38bdf8)" stroke-width="2"/>
            <text x="${cx}" y="${cy + 4}" text-anchor="middle" fill="var(--text,#e0f2fe)" font-size="9" font-weight="700">LAN</text>
          </svg>
        </div>
        <div style="max-height:130px;overflow:auto;margin-bottom:6px">${rows || `<div class="hint" style="font-size:11px">${esc(t("v53ReEmpty", "No WireGuard, Tailscale, WARP, or ZeroTier peers yet."))}</div>`}</div>
        <div style="display:flex;justify-content:flex-end">
          <button type="button" class="btn xs" id="v53-re-cfg">⚙️ ${esc(t("v53ReConfigBtn", "Configure in Settings"))}</button>
        </div>
      </div>`;
    host.querySelector("#v53-re-close")?.addEventListener("click", () => { _reExpanded = false; mountRemoteEdgeRing(); });
    host.querySelector("#v53-re-cfg")?.addEventListener("click", () => {
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        document.querySelector('#settings-jump-bar [data-cat="network"], .v26-cat-bubble[data-cat="network"]')?.click();
        setTimeout(() => document.getElementById("settings-v53-remote-edge-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 180);
      }, 150);
    });
  }

  function init() {
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { mountPluginSdkCard(); mountRemoteEdgeSettingsCard(); }, 120));
    document.getElementById("tab-stats")?.addEventListener("click", () => setTimeout(mountPluginStatsCards, 140));
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(mountWarRoomCard, 140));
    document.getElementById("tab-map")?.addEventListener("click", () => {
      fetchJson("/api/v53/warroom").then(renderMapWarRoomOverlay).catch(() => {});
      mountRemoteEdgeRing();
    });
    document.getElementById("lang-select")?.addEventListener("change", () => setTimeout(() => { mountPluginSdkCard(); mountRemoteEdgeSettingsCard(); mountPluginStatsCards(); mountWarRoomCard(); mountRemoteEdgeRing(); }, 220));
    setTimeout(() => {
      mountPluginSdkCard();
      mountRemoteEdgeSettingsCard();
      mountPluginStatsCards();
      mountWarRoomCard();
      mountRemoteEdgeRing();
      fetchJson("/api/v53/warroom").then(renderMapWarRoomOverlay).catch(() => {});
    }, 900);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  const SAMPLE_SDK_CODE = `"""Custom LAN NOC Drop-In Plugin — Save to /data/plugins/my_plugin.py"""

PLUGIN_META = {
    "id": "my_custom_plugin",
    "name": "My Custom Poller & Flow Block",
    "version": "1.0.0",
    "author": "Your Name",
    "description": "Adds a custom poller, Stats telemetry card, and Flow Builder action block.",
}

def poll(ctx):
    """Called via API or Flow poller. ctx = {'data_dir', 'topology', 'ts'}."""
    nodes = (ctx.get("topology") or {}).get("nodes") or []
    online = sum(1 for n in nodes if n.get("online") is not False)
    return {"online": online, "total": len(nodes), "ts": ctx.get("ts")}

def get_stats_card(ctx):
    """Optional: renders a live card inside the Stats tab."""
    res = poll(ctx)
    return {
        "title": "My Custom Plugin",
        "value": f"{res['online']}/{res['total']} Online",
        "subtitle": "Live from /data/plugins/my_custom_plugin.py",
        "status": "ok" if res["online"] == res["total"] else "warn",
        "rows": [{"label": "Total Devices", "value": str(res["total"])}],
    }

def get_flow_blocks():
    """Optional: registers callable blocks for the Visual Flow Builder (act_plugin_block)."""
    return [{"id": "check_health", "label": "Check Custom Health", "category": "action"}]

def run_flow_block(block_id, params, ctx):
    """Executed when a Flow reaches a Plugin SDK Block. Return value becomes {{prev.output}}."""
    return {"block": block_id, "input": params.get("input", ""), **poll(ctx)}
`;

  async function openPluginSdkModal() {
    let modal = document.getElementById("v53-sdk-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v53-sdk-modal";
      modal.className = "modal-backdrop";
      modal.style.cssText = "position:fixed;inset:0;z-index:9990;background:rgba(2,6,23,.72);display:flex;align-items:center;justify-content:center;padding:16px";
      document.body.appendChild(modal);
    }
    let d = { plugins: [], flowBlocks: [], pluginsDir: "/data/plugins" };
    try { d = await fetchJson("/api/v53/plugins"); } catch (_) {}

    const plugRows = (d.plugins || []).map((p) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px;flex-wrap:wrap">
        <span><b>${esc(trPlugName(p))}</b> <small class="hint">v${esc(p.version)} · ${esc(p.file)}</small> ${(p.capabilities || []).map((c) => `<span class="badge" style="font-size:10px">${esc(trCap(c))}</span>`).join(" ")}</span>
        <div style="display:flex;gap:5px">
          ${p.loaded && (p.capabilities || []).includes("poller") ? `<button type="button" class="btn xs" data-msdk-run="${esc(p.id)}">▶ ${esc(t("v53PlugRunBtn", "Run"))}</button>` : ""}
          <button type="button" class="btn xs" data-msdk-tog="${esc(p.id)}" data-msdk-en="${p.enabled ? "0" : "1"}">${p.enabled ? esc(t("v53PlugDisable", "Disable")) : esc(t("v53PlugEnable", "Enable"))}</button>
        </div>
      </div>`).join("");

    modal.style.display = "flex";
    modal.innerHTML = `
      <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:14px;max-width:860px;width:100%;max-height:88vh;overflow:auto;padding:18px 20px;box-shadow:0 24px 60px rgba(0,0,0,.55)">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;border-bottom:1px solid var(--border);padding-bottom:10px;margin-bottom:12px;flex-wrap:wrap">
          <h3 style="margin:0;font-size:16px">🧩 ${esc(t("v53SdkModalTitle", "LAN NOC Plugin SDK — Guide, Examples & Live Manager"))}</h3>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs primary" id="v53-msdk-scaffold">✨ ${esc(t("v53PlugScaffoldBtn", "Create Sample Plugin"))}</button>
            <button type="button" class="btn xs" id="v53-msdk-reload">🔄 ${esc(t("v53PlugReloadBtn", "Hot-Reload"))}</button>
            <button type="button" class="btn xs" id="v53-msdk-close">✕</button>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin-bottom:12px;font-size:12px">
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
            <b>1. ${esc(t("v53SdkStep1Title", "Drop Plugin File"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v53SdkStep1Desc", "Save any .py file into your plugins directory and click Hot-Reload — zero restart needed:"))}</div>
            <code style="display:block;margin-top:5px;font-size:11px;word-break:break-all">${esc(d.pluginsDir || "/data/plugins")}</code>
          </div>
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
            <b>2. ${esc(t("v53SdkStep2Title", "Export SDK Hooks"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v53SdkStep2Desc", "Define PLUGIN_META plus any optional hook: poll(ctx), get_stats_card(ctx), or get_flow_blocks() + run_flow_block()."))}</div>
          </div>
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
            <b>3. ${esc(t("v53SdkStep3Title", "Connect to Visual Flows"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v53SdkStep3Desc", "In ⚡ Flows, drag the 🧩 Plugin SDK Block node onto the canvas, set pluginId & blockId, and pass output to downstream nodes via {{prev.output}}."))}</div>
          </div>
        </div>

        <div style="margin-bottom:12px">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px">🪝 ${esc(t("v53SdkHooksTitle", "Available Plugin SDK Hooks"))}</div>
          <div style="overflow-x:auto">
            <table class="v24-table" style="font-size:11.5px;width:100%">
              <thead><tr><th>${esc(t("v53SdkColHook", "Hook / Export"))}</th><th>${esc(t("v53SdkColWhen", "When Called"))}</th><th>${esc(t("v53SdkColRet", "Returns / Effect"))}</th></tr></thead>
              <tbody>
                <tr><td><code>PLUGIN_META</code></td><td>${esc(t("v53SdkHookMetaWhen", "On plugin load / Hot-Reload"))}</td><td>${esc(t("v53SdkHookMetaRet", "Dict: id, name, version, author, description"))}</td></tr>
                <tr><td><code>poll(ctx)</code></td><td>${esc(t("v53SdkHookPollWhen", "Manual Run, API, or Flow poller"))}</td><td>${esc(t("v53SdkHookPollRet", "JSON dict of custom vendor/device telemetry (ctx: data_dir, topology, ts)"))}</td></tr>
                <tr><td><code>get_stats_card(ctx)</code></td><td>${esc(t("v53SdkHookStatsWhen", "When Stats tab loads"))}</td><td>${esc(t("v53SdkHookStatsRet", "Dict {title, value, subtitle, status, rows[]} rendered in Stats"))}</td></tr>
                <tr><td><code>get_flow_blocks()</code></td><td>${esc(t("v53SdkHookFbWhen", "On plugin load / Hot-Reload"))}</td><td>${esc(t("v53SdkHookFbRet", "List of [{id, label, category, description}] for Visual Flows"))}</td></tr>
                <tr><td><code>run_flow_block(block_id, params, ctx)</code></td><td>${esc(t("v53SdkHookRunFbWhen", "When a Flow runs a Plugin SDK Block"))}</td><td>${esc(t("v53SdkHookRunFbRet", "JSON output passed to downstream nodes via {{prev.output}} & {{plugin.output}}"))}</td></tr>
              </tbody>
            </table>
          </div>
        </div>

        <div style="margin-bottom:12px">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px">📦 ${esc(t("v53SdkInstalledLbl", "Installed Plugins"))} (${(d.plugins || []).length})</div>
          <div style="display:flex;flex-direction:column;gap:5px">${plugRows || `<div class="hint" style="font-size:12px">${esc(t("v53PlugEmpty", "No drop-in plugins found yet. Click Create Sample Plugin to scaffold a working starter plugin."))}</div>`}</div>
          <div id="v53-msdk-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
        </div>

        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;gap:8px;flex-wrap:wrap">
            <span style="font-size:12px;font-weight:700">📄 ${esc(t("v53SdkExampleLbl", "Example Starter Plugin (my_plugin.py)"))}</span>
            <div style="display:flex;gap:6px">
              <button type="button" class="btn xs" id="v53-msdk-copy">📋 ${esc(t("v53SdkCopyBtn", "Copy Code"))}</button>
              <button type="button" class="btn xs" id="v53-msdk-dl">⬇ ${esc(t("v53SdkDlBtn", "Download .py"))}</button>
            </div>
          </div>
          <pre style="margin:0;padding:12px;border-radius:10px;background:#020617;border:1px solid var(--border);font-size:11.5px;line-height:1.45;overflow-x:auto;color:#e2e8f0"><code>${esc(SAMPLE_SDK_CODE)}</code></pre>
        </div>
      </div>
    `;

    const msg = modal.querySelector("#v53-msdk-msg");
    modal.querySelector("#v53-msdk-close")?.addEventListener("click", () => { modal.style.display = "none"; });
    modal.addEventListener("click", (e) => { if (e.target === modal) modal.style.display = "none"; });
    modal.querySelector("#v53-msdk-copy")?.addEventListener("click", () => {
      navigator.clipboard?.writeText(SAMPLE_SDK_CODE).catch(() => {});
      if (msg) msg.textContent = `📋 ${t("v53SdkCopied", "Copied example plugin code to clipboard.")}`;
    });
    modal.querySelector("#v53-msdk-dl")?.addEventListener("click", () => {
      const blob = new Blob([SAMPLE_SDK_CODE], { type: "text/x-python" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "my_custom_plugin.py";
      a.click();
      URL.revokeObjectURL(a.href);
    });
    modal.querySelector("#v53-msdk-scaffold")?.addEventListener("click", async () => {
      const r = await fetchJson("/api/v53/plugins/scaffold", { method: "POST", headers: adminHeaders(), body: "{}" });
      mountPluginSdkCard();
      mountPluginStatsCards();
      await openPluginSdkModal();
      const m2 = modal.querySelector("#v53-msdk-msg");
      if (m2) m2.textContent = `✅ Created ${r.created || "sample_ping_health.py"} & hot-loaded.`;
    });
    modal.querySelector("#v53-msdk-reload")?.addEventListener("click", async () => {
      await fetchJson("/api/v53/plugins/reload", { method: "POST", headers: adminHeaders(), body: "{}" });
      mountPluginSdkCard();
      mountPluginStatsCards();
      await openPluginSdkModal();
    });
    modal.querySelectorAll("[data-msdk-tog]").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v53/plugins/toggle", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.msdkTog, enabled: b.dataset.msdkEn === "1" }) });
        mountPluginSdkCard();
        mountPluginStatsCards();
        await openPluginSdkModal();
      });
    });
    modal.querySelectorAll("[data-msdk-run]").forEach((b) => {
      b.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v53/plugins/run", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.msdkRun, action: "poll" }) });
          if (msg) msg.textContent = `✅ ${b.dataset.msdkRun}: ${JSON.stringify(r.result)}`;
        } catch (e) { if (msg) msg.textContent = `❌ ${e.message}`; }
      });
    });
  }

  window.LanMapV53 = { mountPluginSdkCard, mountPluginStatsCards, mountWarRoomCard, openPluginSdkModal, mountRemoteEdgeRing };
})();
