/* LAN NOC v5.3 — Phase 12 UI:
 * 1. LAN NOC Plugin SDK (/data/plugins/) Manager (Settings -> Automation) + Dynamic Plugin Stats Cards (Stats)
 * 2. Live Incident War Room (Audit) + Floating Active War Room Map Overlay (Map)
 */
(() => {
  "use strict";

  const t = (k, fb) => (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    if (window.LanMapCore?.adminHeaders) return window.LanMapCore.adminHeaders();
    const h = { "Content-Type": "application/json" };
    try {
      const tok = localStorage.getItem("lanmap_admin_token_v1") || sessionStorage.getItem("lanmap_admin_token");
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

  async function refreshPluginSdkCard(card) {
    if (!card) return;
    let d = { plugins: [], flowBlocks: [], statsCards: [], pluginsDir: "/data/plugins" };
    try { d = await fetchJson("/api/v53/plugins"); } catch (_) {}
    const rows = (d.plugins || []).map((p) => {
      const caps = (p.capabilities || []).map((c) => `<span class="badge" style="font-size:10px">${esc(c)}</span>`).join(" ");
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 9px;border:1px solid var(--border);border-radius:8px;flex-wrap:wrap">
        <div>
          <b>${esc(p.name)}</b> <small class="hint">v${esc(p.version)} · ${esc(p.file)}</small> ${caps}
          ${p.description ? `<div class="hint" style="font-size:11px">${esc(p.description)}</div>` : ""}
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
          <button type="button" class="btn xs primary" id="v53-plug-scaffold">✨ ${esc(t("v53PlugScaffoldBtn", "Create Sample Plugin"))}</button>
          <button type="button" class="btn xs" id="v53-plug-reload">🔄 ${esc(t("v53PlugReloadBtn", "Hot-Reload"))}</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v53PlugHint", "Drop Python plugins into /data/plugins/*.py to add custom vendor pollers, Stats cards, and Visual Flow Builder blocks (use the 🧩 Plugin SDK Block node in Flows) without modifying core files."))}</p>
      <div class="hint" style="font-size:11px;margin-bottom:8px">📂 <code>${esc(d.pluginsDir || "/data/plugins")}</code>${fbTxt ? ` · ⚡ Flow Blocks: ${fbTxt}` : ""}</div>
      <div style="display:flex;flex-direction:column;gap:6px">${rows || `<div class="hint">${esc(t("v53PlugEmpty", "No drop-in plugins found yet. Click Create Sample Plugin to scaffold a working starter plugin."))}</div>`}</div>
      <div id="v53-plug-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
    `;
    const msg = card.querySelector("#v53-plug-msg");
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
    if (!(d.statsCards || []).length) {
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
        ${(d.statsCards || []).map((c) => `
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:rgba(15,23,42,.55)">
            <div style="font-size:12px;font-weight:700;color:var(--accent)">${esc(c.title)}</div>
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
      bar.style.cssText = "position:absolute;top:12px;right:14px;z-index:30;max-width:340px;background:rgba(15,23,42,0.92);border:1.5px solid #ef4444;border-radius:12px;padding:10px 12px;box-shadow:0 12px 32px rgba(0,0,0,.45);font-size:12px;color:#f8fafc";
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
        <h3>🚨 ${esc(t("v53WrTitle", "Live Incident War Room (Multi-User)"))} ${d.active ? `<span class="badge" style="background:#dc2626;color:#fff">${esc(t("v53WrActive", "ACTIVE"))} · ${esc(inc?.owner || "Admin")}</span>` : `<span class="badge">${esc(t("v53WrStandby", "STANDBY"))}</span>`}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <label style="display:inline-flex;align-items:center;gap:5px;font-size:11.5px;color:var(--muted)" title="${esc(t("v53WrEngineerTip", "Your name shown on incident ownership, device locks, and pinned War Room notes"))}">
            <span>👤 ${esc(t("v53WrEngineerLbl", "Engineer"))}:</span>
            <input id="v53-wr-actor" type="text" value="${esc(localStorage.getItem("lannoc_wr_actor") || "Admin")}" placeholder="${esc(t("v53WrEngineerPh", "Your name"))}" style="width:120px" />
          </label>
          ${d.active
            ? `<button type="button" class="btn xs" id="v53-wr-claim">🙋 ${esc(t("v53WrClaimBtn", "Claim Ownership"))}</button>
               <button type="button" class="btn xs primary" id="v53-wr-resolve">✅ ${esc(t("v53WrResolveBtn", "Resolve Incident"))}</button>`
            : `<input id="v53-wr-title" type="text" placeholder="${esc(t("v53WrTitlePh", "Outage title (e.g. Core Switch Down)"))}" style="width:210px" />
               <button type="button" class="btn xs danger" id="v53-wr-open">🚨 ${esc(t("v53WrOpenBtn", "Open War Room"))}</button>`}
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v53WrHint", "Coordinate active outages across multiple engineers: assign incident ownership, lock switches/routers to prevent simultaneous reboots, and pin live War Room notes directly onto affected Map nodes."))}</p>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:rgba(15,23,42,.5)">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px">🔒 ${esc(t("v53WrLocksHdr", "Device Action Collision Locks (Anti-Double-Reboot)"))}</div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v53-wr-lock-node" class="btn xs" style="flex:1">${nodeOpts || `<option value="core-sw1">Core Switch</option>`}</select>
            <input id="v53-wr-lock-act" type="text" value="${esc(t("v53WrDefaultAct", "Reboot / Maintenance"))}" style="width:135px" />
            <button type="button" class="btn xs danger" id="v53-wr-lock-btn">🔒 ${esc(t("v53WrLockBtn", "Lock (5m)"))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px">${locksHtml || `<div class="hint" style="font-size:11px">${esc(t("v53WrNoLocks", "No devices currently locked."))}</div>`}</div>
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:rgba(15,23,42,.5)">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px">📌 ${esc(t("v53WrNotesHdr", "Pinned Map-Node War Room Notes"))}</div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v53-wr-note-node" class="btn xs" style="width:140px">${nodeOpts || `<option value="general">General</option>`}</select>
            <input id="v53-wr-note-txt" type="text" placeholder="${esc(t("v53WrNotePh", "Pin live status note onto node…"))}" style="flex:1" />
            <button type="button" class="btn xs primary" id="v53-wr-note-btn">📌 ${esc(t("v53WrPinBtn", "Pin"))}</button>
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

  function init() {
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(mountPluginSdkCard, 120));
    document.getElementById("tab-stats")?.addEventListener("click", () => setTimeout(mountPluginStatsCards, 140));
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(mountWarRoomCard, 140));
    document.getElementById("tab-map")?.addEventListener("click", () => fetchJson("/api/v53/warroom").then(renderMapWarRoomOverlay).catch(() => {}));
    document.getElementById("lang-select")?.addEventListener("change", () => setTimeout(() => { mountPluginSdkCard(); mountPluginStatsCards(); mountWarRoomCard(); }, 220));
    setTimeout(() => {
      mountPluginSdkCard();
      mountPluginStatsCards();
      mountWarRoomCard();
      fetchJson("/api/v53/warroom").then(renderMapWarRoomOverlay).catch(() => {});
    }, 900);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  window.LanMapV53 = { mountPluginSdkCard, mountPluginStatsCards, mountWarRoomCard };
})();
