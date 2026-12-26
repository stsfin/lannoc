/* Z9 Control Center — RMM console: endpoint list & endpoint page, remote desktop/terminal/files, scripting, patching, enrollment, roles; Deep Control & App Store, card visibility; packet capture, private CA, app patching; session replay. lannoc-term.js (terminal emulator) loads just before it.
 *
 * Merged from the release-numbered modules lannoc-v55.js, lannoc-v59.js, lannoc-v62.js, lannoc-v63.js.
 * Each section below is one self-contained module (its own scope), kept in its original load order. */

/* ═══ formerly lannoc-v55.js ═══ */
/* Z9 Control Center v4.7 / Phase 14.1 — Enterprise Usability, Map UX, Multi-WAN & Wallboard Automation Monitor
 * 1. Enterprise Map Device-Type Filters, Quick Presets & Collapsible Switch/Router Endpoints
 * 2. Animated Circular Graphical Floor Elevator Rail (Multi-Floor Sites)
 * 3. Smart Device Inspector Sidebar (Active Integrations Only + Activation Toast)
 * 4. Dual / Multi-ISP Redundant WAN Manager (Settings + Live Stats Card)
 * 5. Automatic Replay Animation Clip Toggle & Preview in Reports Settings
 * 6. Wallboard Automation & Self-Heal Monitor Slide
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  // Server text sent as a key plus params ({name} placeholders); `fb` is the server's English text.
  const tp = (key, fb, params) => String(t(key, fb)).replace(/\{(\w+)\}/g, (m, k) => (params && Object.prototype.hasOwnProperty.call(params, k) ? String(params[k]) : m));
  const alertText = (al, field) => (al[`${field}_key`] ? tp(al[`${field}_key`], al[field], al[`${field}_params`]) : al[field]);
  const sevLabel = (s) => ({ critical: t("v83SevCritical", "critical"), warn: t("v83SevWarn", "warning"), warning: t("v83SevWarn", "warning"), info: t("v83SevInfo", "info") }[String(s || "").toLowerCase()] || s);
  // A translated whole sentence with {0}, {1}… where HTML pieces (code, emphasis) go, so each language can
  // put them where its word order needs them. The sentence is escaped; the pieces are trusted HTML.
  const tFill = (key, fb, ...html) => esc(t(key, fb)).replace(/\{(\d)\}/g, (m, i) => (html[i] != null ? html[i] : m));
  const ico = (name, size = 14, solo = false) => (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(name, size, solo) : "");

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1") || sessionStorage.getItem("lanmap_admin_token") || "";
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
      // Server errors with an error_key are shown in the user's language.
      let msg = (j && (j.error || j.message)) || `HTTP ${r.status}`;
      if (j && j.error_key && window.LanMapI18n?.t) {
        msg = String(window.LanMapI18n.t(`ui.${j.error_key}`, msg)).replace(/\{(\w+)\}/g, (m, k) => (j.error_params && k in j.error_params ? String(j.error_params[k]) : m));
      }
      const err = new Error(msg);
      err.stepUpRequired = Boolean(j && j.step_up_required);
      err.status = r.status;
      err.key = (j && j.error_key) || "";
      throw err;
    }
    return j || {};
  }

  // What a refusal inside a 200 answer or a WebSocket message says, in the user's language.
  const refusalText = (j) => (j?.error_key
    ? String(t(j.error_key, j.error || "")).replace(/\{(\w+)\}/g, (m, k) => (j.error_params && k in j.error_params ? String(j.error_params[k]) : m))
    : String(j?.error || ""));
  // A live session that is gone or no longer ours: asking again does not help.
  const sessionLost = (e) => [401, 403, 404].includes(e?.status);

  function uiConfirm(msg) {
    return window.LanMapUI?.confirm
      ? window.LanMapUI.confirm(msg, { danger: true })
      : Promise.resolve(window.confirm(msg));
  }

  // Names for what the server stores as plain words: operating systems and roles in filters, states, what a run does.
  const osLabel = (os) => ({ linux: "Linux", windows: "Windows", macos: "macOS", darwin: "macOS" }[os] || os);
  const roleLabel = (r) => ({ server: t("v56RoleServer", "Server"), workstation: t("v56RoleWorkstation", "Workstation") }[r] || r);
  const cmdStateLabel = (s, neverSent) => (neverSent ? t("epCmdNeverSent", "not sent: the endpoint was off for too long") : {
    completed: t("v56CmdStCompleted", "completed"), done: t("v56CmdStCompleted", "completed"), queued: t("v56CmdStQueued", "queued"), pending: t("v56CmdStQueued", "queued"),
    running: t("v56CmdStRunning", "running"), dispatched: t("v56CmdStRunning", "running"), waiting_online: t("v90RollRestart", "waiting for it to come back"),
    failed: t("v56CmdStFailed", "failed"), timed_out: t("v90RollNoResult", "No result in time"), cancelled: t("v64CmdStCancelled", "cancelled"), aborted: t("v64CmdStCancelled", "cancelled"),
  }[s] || s);
  const runTypeLabel = (r) => ({ script: t("v74UpcScript", "Script"), flow: t("v74UpcFlow", "Automation flow"), patch: t("v74UpcPatch", "OS updates"), updates: t("v74UpcPatch", "OS updates"),
    apps: t("v74UpcAppPatch", "App updates"), reboot: t("v68RebootBtn", "Restart") }[r] || r);
  const lastRunText = (s) => window.LanMapCore.serverText(s.last_run_key, s.last_run_summary || "", s.last_run_params);

  function showToast(msg, kind = "ok") {
    const host = document.fullscreenElement || document.body;
    let wrap = document.getElementById("v55-toast-wrap");
    if (!wrap) {
      wrap = document.createElement("div");
      wrap.id = "v55-toast-wrap";
      wrap.style.cssText = "position:fixed;right:18px;bottom:68px;z-index:10060;display:flex;flex-direction:column;gap:8px;pointer-events:none";
      host.appendChild(wrap);
    } else if (wrap.parentElement !== host) {
      host.appendChild(wrap);
    }
    const el = document.createElement("div");
    const col = kind === "err" ? "#ef4444" : "var(--accent,#38bdf8)";
    el.style.cssText = `pointer-events:auto;background:var(--panel,#111827);color:var(--text,#e2e8f0);border:1px solid ${col};border-left:4px solid ${col};padding:9px 14px;border-radius:10px;font-size:12.5px;font-weight:600;box-shadow:0 12px 32px rgba(0,0,0,.5);display:flex;align-items:center;gap:8px;max-width:340px;opacity:0;transform:translateY(8px);transition:all .22s ease`;
    el.innerHTML = `<span style="color:${col};display:inline-flex">${ico(kind === "err" ? "alert" : "check", 15, true)}</span><span>${esc(msg)}</span>`;
    wrap.appendChild(el);
    requestAnimationFrame(() => { el.style.opacity = "1"; el.style.transform = "translateY(0)"; });
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transform = "translateY(8px)";
      setTimeout(() => el.remove(), 240);
    }, 3600);
  }

  function injectStyles() {
    if (document.getElementById("v55-styles")) return;
    const st = document.createElement("style");
    st.id = "v55-styles";
    st.textContent = `
      .v55-filtered-out{display:none!important}
      .v55-collapse-pill{cursor:pointer;user-select:none}
      /* Animated Circular Vertical Floor Elevator Rail */
      #v55-floor-elevator{
        position:absolute;left:14px;top:50%;transform:translateY(-50%);z-index:30;
        display:flex;flex-direction:column;align-items:center;
        background:var(--panel,#111827);border:1px solid var(--border,#334155);
        border-radius:999px;padding:6px;box-shadow:0 10px 30px rgba(0,0,0,.45);
        transition:all .28s cubic-bezier(.22,1,.36,1);
      }
      #v55-floor-elevator.hidden{display:none!important}
      .v55-fl-trigger{
        width:44px;height:44px;border-radius:50%;border:1.5px solid var(--accent,#38bdf8);
        background:var(--surface,#0f172a);color:var(--text,#e2e8f0);
        display:flex;flex-direction:column;align-items:center;justify-content:center;
        font-size:10px;font-weight:700;cursor:pointer;position:relative;line-height:1.05;
        transition:transform .2s ease,background .2s ease;
      }
      .v55-fl-trigger .fl-sub{font-size:8.5px;color:var(--accent,#38bdf8);text-transform:uppercase;letter-spacing:.04em}
      .v55-fl-alert-dot{position:absolute;top:2px;right:2px;width:8px;height:8px;border-radius:50%;background:#ef4444;box-shadow:0 0 0 2px var(--panel,#111827)}
      .v55-fl-rail{
        display:flex;flex-direction:column;align-items:center;gap:0;
        max-height:0;opacity:0;overflow:hidden;margin-top:0;
        transition:max-height .32s cubic-bezier(.22,1,.36,1),opacity .22s ease,margin-top .22s ease;
      }
      #v55-floor-elevator:hover .v55-fl-rail,
      #v55-floor-elevator.open .v55-fl-rail{
        max-height:420px;opacity:1;margin-top:8px;
      }
      .v55-fl-shaft{width:2px;height:10px;background:var(--border,#334155)}
      .v55-fl-stop{
        width:36px;height:36px;border-radius:50%;border:1.5px solid var(--border,#334155);
        background:var(--surface,#0f172a);color:var(--text,#e2e8f0);
        font-size:11px;font-weight:700;cursor:pointer;position:relative;
        display:flex;align-items:center;justify-content:center;
        transition:all .16s ease;
      }
      .v55-fl-stop:hover{border-color:var(--accent,#38bdf8);transform:scale(1.08)}
      .v55-fl-stop.active{background:var(--accent,#38bdf8);color:#0b101b;border-color:var(--accent,#38bdf8)}
      body.ln-wallboard-active #v55-floor-elevator{left:14px}
      /* Filter Popover */
      #v55-filter-pop{
        position:fixed;top:102px;left:50%;transform:translateX(-50%);z-index:9960;
        background:var(--panel,#111827);border:1px solid var(--border,#334155);
        border-radius:12px;padding:14px 16px;width:min(460px,94vw);
        box-shadow:0 20px 52px rgba(0,0,0,.6);font-size:12.5px;color:var(--text,#e2e8f0);
      }
      .v55-preset-btn{padding:4px 10px;border-radius:999px;border:1px solid var(--border);background:var(--surface);color:var(--text);font-size:11.5px;font-weight:600;cursor:pointer}
      .v55-preset-btn.active,.v55-preset-btn:hover{border-color:var(--accent,#38bdf8);color:var(--accent,#38bdf8)}
    `;
    document.head.appendChild(st);
  }

  // ── 1. Enterprise Map Device-Type Filters & Collapsible Switch/Router Endpoints ──
  const FILTER_KEY = "lanmap_ent_map_filter_v1";
  const INFRA_CATS = new Set(["router", "gateway", "firewall", "switch", "ap", "mesh", "aimesh", "server", "cluster", "nas", "ups"]);
  const CAT_GROUPS = [
    { id: "router", labelKey: "v55CatRouter", fb: "Routers / Firewalls", match: ["router", "gateway", "firewall", "modem", "wan"] },
    { id: "switch", labelKey: "v55CatSwitch", fb: "Switches", match: ["switch"] },
    { id: "ap", labelKey: "v55CatAp", fb: "Wi-Fi APs / Mesh", match: ["ap", "mesh", "aimesh", "wifi"] },
    { id: "server", labelKey: "v55CatServer", fb: "Servers / NAS / Cluster", match: ["server", "cluster", "nas", "vm", "docker", "ups"] },
    { id: "pc", labelKey: "v55CatClient", fb: "Workstations / Laptops / Phones", match: ["pc", "laptop", "workstation", "phone", "mobile", "tablet", "client", "printer"] },
    { id: "iot", labelKey: "v55CatIot", fb: "Smart Home / IoT / Media", match: ["iot", "smarthome", "smart", "media", "tv", "console", "camera", "zigbee", "matter"] },
    { id: "unknown", labelKey: "v55CatUnknown", fb: "Unknown / Other", match: ["unknown", "other", ""] },
  ];

  let _filter = (() => {
    try {
      const s = JSON.parse(localStorage.getItem(FILTER_KEY) || "null");
      if (s && typeof s === "object") return { preset: "all", hiddenCats: [], vlan: "", floor: "all", collapseClients: false, collapsedHubs: [], ...s };
    } catch (_) {}
    return { preset: "all", hiddenCats: [], vlan: "", floor: "all", collapseClients: false, collapsedHubs: [] };
  })();

  function saveFilter() {
    try { localStorage.setItem(FILTER_KEY, JSON.stringify(_filter)); } catch (_) {}
  }

  function catGroupOf(node) {
    const raw = String(node?.category || "").trim().toLowerCase();
    for (const g of CAT_GROUPS) {
      if (g.match.includes(raw)) return g.id;
    }
    return "unknown";
  }

  function isInfraNode(node) {
    const raw = String(node?.category || "").trim().toLowerCase();
    return INFRA_CATS.has(raw) || raw.includes("router") || raw.includes("switch") || raw.includes("firewall") || raw.includes("ap") || raw.includes("server");
  }

  function computeCollapsedEndpoints(nodes, links) {
    const byId = new Map(nodes.map((n) => [String(n.id), n]));
    const hubChildren = new Map();
    const collapsedSet = new Set(_filter.collapsedHubs || []);
    const hiddenByCollapse = new Set();

    // Map non-infra leaf nodes attached to switches/routers
    (links || []).forEach((lk) => {
      const a = String(lk.source || lk.from || "");
      const b = String(lk.target || lk.to || "");
      const na = byId.get(a), nb = byId.get(b);
      if (!na || !nb) return;
      const aHub = ["switch", "router", "gateway", "firewall", "ap"].includes(String(na.category || "").toLowerCase());
      const bHub = ["switch", "router", "gateway", "firewall", "ap"].includes(String(nb.category || "").toLowerCase());
      if (aHub && !isInfraNode(nb)) {
        if (!hubChildren.has(a)) hubChildren.set(a, new Set());
        hubChildren.get(a).add(b);
      } else if (bHub && !isInfraNode(na)) {
        if (!hubChildren.has(b)) hubChildren.set(b, new Set());
        hubChildren.get(b).add(a);
      }
    });

    hubChildren.forEach((children, hubId) => {
      if (_filter.collapseClients || collapsedSet.has(hubId)) {
        children.forEach((cid) => hiddenByCollapse.add(cid));
      }
    });
    return { hubChildren, hiddenByCollapse };
  }

  function applyMapFilters() {
    const data = window.LanMapApp?.getData?.();
    if (!data || !Array.isArray(data.nodes)) return;
    const nodes = data.nodes;
    const links = data.links || [];
    const { hubChildren, hiddenByCollapse } = computeCollapsedEndpoints(nodes, links);
    const hiddenCats = new Set(_filter.hiddenCats || []);
    const vlanQ = String(_filter.vlan || "").trim().toLowerCase();
    const visibleIds = new Set();

    nodes.forEach((n) => {
      const nid = String(n.id);
      let show = true;
      if (hiddenByCollapse.has(nid)) show = false;
      if (show && hiddenCats.has(catGroupOf(n))) show = false;
      if (show && _filter.preset === "critical" && !n.critical) show = false;
      if (show && _filter.preset === "infra" && !isInfraNode(n)) show = false;
      if (show && _filter.preset === "offline" && n.online !== false) show = false;
      if (show && _filter.preset === "unconfirmed" && n.confirmed) show = false;
      if (show && vlanQ && !String(n.vlan || "").toLowerCase().includes(vlanQ)) show = false;
      // Floor filtering is owned by the core map (LanMapApp.setFloorFilter), so render() honours it.
      if (show) visibleIds.add(nid);
    });

    const nodesLayer = document.getElementById("nodes-layer");
    if (nodesLayer) {
      nodesLayer.querySelectorAll(".node-group[data-id], g[data-nid], g[data-id]").forEach((g) => {
        const nid = g.getAttribute("data-id") || g.getAttribute("data-nid") || "";
        if (!nid || nid.startsWith("__")) return;
        const hide = !visibleIds.has(nid);
        g.classList.toggle("v55-filtered-out", hide);

        // Attach collapsible chevron badge on switches/routers with client endpoints
        g.querySelectorAll(".v55-collapse-pill").forEach((p) => p.remove());
        const kids = hubChildren.get(nid);
        if (!hide && kids && kids.size > 0) {
          const isCollapsed = _filter.collapseClients || (_filter.collapsedHubs || []).includes(nid);
          const pill = document.createElementNS("http://www.w3.org/2000/svg", "g");
          pill.setAttribute("class", "v55-collapse-pill");
          pill.setAttribute("transform", "translate(148, -10)");
          pill.innerHTML = `
            <rect x="0" y="0" width="46" height="18" rx="9" fill="${isCollapsed ? "#38bdf8" : "#1e293b"}" stroke="#38bdf8" stroke-width="1"/>
            <text x="23" y="12.5" text-anchor="middle" font-size="10" font-weight="700" fill="${isCollapsed ? "#0b101b" : "#e2e8f0"}">${isCollapsed ? `▸ +${kids.size}` : `▾ ${kids.size}`}</text>
          `;
          pill.addEventListener("click", (ev) => {
            ev.stopPropagation();
            if (_filter.collapseClients) _filter.collapseClients = false;
            const list = new Set(_filter.collapsedHubs || []);
            if (list.has(nid)) list.delete(nid);
            else list.add(nid);
            _filter.collapsedHubs = Array.from(list);
            saveFilter();
            applyMapFilters();
          });
          g.appendChild(pill);
        }
      });
    }

    const linksLayer = document.getElementById("links-layer");
    if (linksLayer) {
      linksLayer.querySelectorAll("[data-source][data-target], [data-from][data-to]").forEach((el) => {
        const s = el.getAttribute("data-source") || el.getAttribute("data-from") || "";
        const tg = el.getAttribute("data-target") || el.getAttribute("data-to") || "";
        if (!s || !tg) return;
        const hide = (s && !s.startsWith("__") && !visibleIds.has(s)) || (tg && !tg.startsWith("__") && !visibleIds.has(tg));
        el.classList.toggle("v55-filtered-out", hide);
      });
    }

    updateFilterButtonBadge();
    renderFloorElevator();
  }

  function updateFilterButtonBadge() {
    const btn = document.getElementById("v55-map-filter-btn");
    if (!btn) return;
    const activeCount = (_filter.preset !== "all" ? 1 : 0) + (_filter.hiddenCats || []).length + (_filter.vlan ? 1 : 0) + (_filter.collapseClients ? 1 : 0);
    btn.classList.toggle("active", activeCount > 0);
    btn.innerHTML = `${ico("layers", 14)}${esc(t("v55FilterBtn", "Filters"))}${activeCount ? ` <span class="badge" style="margin-left:3px;padding:0 5px;font-size:10px">${activeCount}</span>` : ""}`;
  }

  function openFilterPopover() {
    const old = document.getElementById("v55-filter-pop");
    if (old) { old.remove(); return; }
    const pop = document.createElement("div");
    pop.id = "v55-filter-pop";
    const presets = [
      ["all", t("v55PreAll", "All Devices")],
      ["infra", t("v55PreInfra", "Infrastructure Only")],
      ["critical", t("v55PreCrit", "Critical Only")],
      ["offline", t("v55PreOffline", "Offline / Alerting")],
      ["unconfirmed", t("v55PreUnconf", "Unconfirmed MACs")],
    ];
    pop.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
        <strong style="display:inline-flex;align-items:center;gap:6px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${ico("layers", 15, true)}</span>${esc(t("v55FilterTitle", "Enterprise Map Filters"))}</strong>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v55-flt-reset">${esc(t("v54GuiShowAll", "Show All"))}</button>
          <button type="button" class="btn xs" id="v55-flt-x">✕</button>
        </div>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px">
        ${presets.map(([k, lbl]) => `<button type="button" class="v55-preset-btn ${_filter.preset === k ? "active" : ""}" data-pre="${k}">${esc(lbl)}</button>`).join("")}
      </div>
      <div style="font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;margin-bottom:6px">${esc(t("v55DeviceTypes", "Show Device Types"))}</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:12px">
        ${CAT_GROUPS.map((g) => `<label class="check-row" style="font-size:12px"><input type="checkbox" class="v55-cat-chk" value="${g.id}" ${!(_filter.hiddenCats || []).includes(g.id) ? "checked" : ""}/><span>${esc(t(g.labelKey, g.fb))}</span></label>`).join("")}
      </div>
      <div class="row-2" style="margin-bottom:10px;align-items:end">
        <div class="field">
          <label>${esc(t("v55VlanFilter", "VLAN / Tag Filter"))}</label>
          <input type="text" id="v55-flt-vlan" value="${esc(_filter.vlan || "")}" placeholder="e.g. 10, 20, IoT" />
        </div>
        <label class="check-row" style="font-size:12px;padding-bottom:6px">
          <input type="checkbox" id="v55-flt-col" ${_filter.collapseClients ? "checked" : ""}/>
          <span>${esc(t("v55CollapseAll", "Fold clients on switches"))}</span>
        </label>
      </div>
    `;
    document.body.appendChild(pop);
    pop.querySelector("#v55-flt-x")?.addEventListener("click", () => pop.remove());
    pop.querySelector("#v55-flt-reset")?.addEventListener("click", () => {
      _filter = { preset: "all", hiddenCats: [], vlan: "", floor: "all", collapseClients: false, collapsedHubs: [] };
      saveFilter();
      applyMapFilters();
      pop.remove();
    });
    pop.querySelectorAll(".v55-preset-btn").forEach((b) => {
      b.addEventListener("click", () => {
        _filter.preset = b.dataset.pre || "all";
        pop.querySelectorAll(".v55-preset-btn").forEach((x) => x.classList.toggle("active", x === b));
        saveFilter();
        applyMapFilters();
      });
    });
    pop.querySelectorAll(".v55-cat-chk").forEach((chk) => {
      chk.addEventListener("change", () => {
        const hidden = new Set(_filter.hiddenCats || []);
        if (chk.checked) hidden.delete(chk.value);
        else hidden.add(chk.value);
        _filter.hiddenCats = Array.from(hidden);
        saveFilter();
        applyMapFilters();
      });
    });
    pop.querySelector("#v55-flt-vlan")?.addEventListener("input", (e) => {
      _filter.vlan = e.target.value;
      saveFilter();
      applyMapFilters();
    });
    pop.querySelector("#v55-flt-col")?.addEventListener("change", (e) => {
      _filter.collapseClients = Boolean(e.target.checked);
      saveFilter();
      applyMapFilters();
    });
  }

  function mountMapFilterButton() {
    const roomSel = document.getElementById("filter-room");
    if (!roomSel || !roomSel.parentElement) return;
    if (document.getElementById("v55-map-filter-btn")) {
      updateFilterButtonBadge();
      return;
    }
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn";
    btn.id = "v55-map-filter-btn";
    btn.addEventListener("click", openFilterPopover);
    roomSel.insertAdjacentElement("afterend", btn);
    updateFilterButtonBadge();
  }

  // ── 2. Graphical Vertical Floor Elevator Selector (Hover-Expand Circular Badge) ──
  // Drive the core map's floor filter (render() honours it); keep the old local state neutral.
  function setMapFloor(key) {
    const fl = key && key !== "all" ? String(key) : "all";
    _filter.floor = "all";
    saveFilter();
    const app = window.LanMapApp;
    if (app?.setFloorFilter) app.setFloorFilter(fl);
    applyMapFilters(); // re-applies type/VLAN filters to the fresh render and redraws the elevator
  }

  function renderFloorElevator() {
    const data = window.LanMapApp?.getData?.();
    const nodes = data?.nodes || [];
    const mapVisible = !document.getElementById("map-wrap")?.classList.contains("hidden") &&
      document.getElementById("settings-view")?.classList.contains("hidden") &&
      document.getElementById("stats-view")?.classList.contains("hidden") &&
      document.getElementById("audit-view")?.classList.contains("hidden") &&
      document.getElementById("rack-view")?.classList.contains("hidden") &&
      document.getElementById("flows-view")?.classList.contains("hidden") &&
      document.getElementById("tools-view")?.classList.contains("hidden");

    // Use the same floor key as the core map ("Building · Floor" or just "Floor"),
    // so the elevator and the core floor filter always agree.
    const app = window.LanMapApp;
    const floorKeyOf = (n) => (app?.getNodeFloorKey
      ? app.getNodeFloorKey(n)
      : [String(n.building || "").trim(), String(n.floor || "").trim()].filter(Boolean).join(" · "));
    const floorMap = new Map();
    nodes.forEach((n) => {
      const key = floorKeyOf(n);
      if (!key) return;
      if (!floorMap.has(key)) floorMap.set(key, { total: 0, offline: 0, floor: String(n.floor || key).trim() });
      const st = floorMap.get(key);
      st.total += 1;
      if (n.online === false) st.offline += 1;
    });

    let el = document.getElementById("v55-floor-elevator");
    if (floorMap.size < 2 || !mapVisible) {
      if (el) el.classList.add("hidden");
      return;
    }
    // Mount inside the map canvas (left edge), not on <body>, so it never covers the side panels.
    const host = document.getElementById("canvas-wrap") || document.body;
    if (!el) {
      el = document.createElement("div");
      el.id = "v55-floor-elevator";
    }
    if (el.parentElement !== host) host.appendChild(el);
    el.classList.remove("hidden");

    // Sort floors top-to-bottom (4F -> 3F -> 2F -> 1F -> B1); basements count as negative.
    const levelOf = (key) => {
      const fl = floorMap.get(key).floor;
      const num = parseInt(fl.replace(/[^0-9]/g, ""), 10);
      if (!Number.isFinite(num)) return null;
      return /^\s*(b|basement|k)/i.test(fl) ? -num : num;
    };
    const floors = Array.from(floorMap.keys()).sort((a, b) => {
      const la = levelOf(a);
      const lb = levelOf(b);
      if (la !== null && lb !== null && la !== lb) return lb - la;
      return b.localeCompare(a);
    });
    const anyOffline = Array.from(floorMap.values()).some((v) => v.offline > 0);
    const curFilter = app?.getFloorFilter ? app.getFloorFilter() : "all";
    const activeFl = floorMap.has(curFilter) ? curFilter : "all";
    const shortOf = (key) => floorMap.get(key).floor.slice(0, 3);

    const stopsHtml = [
      `<button type="button" class="v55-fl-stop ${activeFl === "all" ? "active" : ""}" data-fl="all" title="${esc(t("v55FlAll", "All Floors"))}">${esc(t("v55FlAllShort", "All"))}</button>`,
      ...floors.map((key) => {
        const info = floorMap.get(key);
        return `<div class="v55-fl-shaft"></div><button type="button" class="v55-fl-stop ${activeFl === key ? "active" : ""}" data-fl="${esc(key)}" title="${esc(key)} (${info.total - info.offline}/${info.total})">${esc(shortOf(key))}${info.offline > 0 ? `<span class="v55-fl-alert-dot"></span>` : ""}</button>`;
      }),
    ].join("");

    el.innerHTML = `
      <button type="button" class="v55-fl-trigger" title="${esc(t("v55FloorsTitle", "Floors"))}">
        <span class="fl-sub">${esc(t("v55FloorsLbl", "Floors"))}</span>
        <span>${activeFl === "all" ? floors.length : esc(shortOf(activeFl))}</span>
        ${anyOffline ? `<span class="v55-fl-alert-dot"></span>` : ""}
      </button>
      <div class="v55-fl-rail">${stopsHtml}</div>
    `;
    el.querySelector(".v55-fl-trigger")?.addEventListener("click", () => el.classList.toggle("open"));
    el.querySelectorAll(".v55-fl-stop").forEach((b) => {
      b.addEventListener("click", () => {
        setMapFloor(b.dataset.fl || "all");
        el.classList.remove("open");
      });
    });
  }

  // ── 3. Smart Device Inspector Sidebar (Active Integrations Only + Activation Toast) ──
  let _activeIntegrations = null;
  async function refreshActiveIntegrations() {
    try {
      const s = await fetchJson("/api/settings");
      const active = [];
      const on = (o) => Boolean(o && (o.enabled || o.configured));
      const ints = s.integrations || {};
      // keys as /api/settings really returns them (ha / mikrotik / truenas / prusa / pihole were never there,
      // so a configured setup still showed "No integrations active yet")
      const checks = [
        ["asus", on(s.asus)], ["nebula", on(s.nebula)], ["aruba", on(s.aruba)], ["arubaCentral", on(s.arubaCentral)],
        ["routeros", on(s.routeros)], ["swos", on(s.swos)], ["ilo", on(s.ilo)], ["snmp", on(s.snmp)],
        ["dirigera", on(s.dirigera)], ["hue", on(s.hue)], ["homey", on(s.homey)], ["ha", on(s.homeAssistant)],
        ["sagemcom", on(s.sagemcom)], ["dnsGuard", on(s.dnsGuard) || Boolean(s.dnsBlockerUrl)],
        ["speedtest", on(s.speedtestTracker)],
        ["truenas", Boolean(ints.truenasEnabled)], ["prusa", Boolean(ints.prusaEnabled)], ["windows", Boolean(ints.windowsEnabled)],
      ];
      // integrations kept outside /api/settings
      const extra = await Promise.all([
        fetchJson("/api/v24/nokia").then((j) => ["nokia", Boolean(j?.config?.enabled && j?.config?.host)]).catch(() => ["nokia", false]),
        fetchJson("/api/v56/rmm-agent/list").then((j) => ["rmm", Array.isArray(j?.agents) && j.agents.length > 0]).catch(() => ["rmm", false]),
      ]);
      checks.push(...extra);
      checks.forEach(([k, v]) => { if (v) active.push(k); });
      _activeIntegrations = new Set(active);
      applySmartInspector();
    } catch (_) {}
  }

  function applySmartInspector() {
    const insp = document.getElementById("inspector");
    if (!insp || !_activeIntegrations) return;
    // Show clean empty state card when zero integrations are configured yet
    let emptyBox = document.getElementById("v55-insp-no-integ");
    if (_activeIntegrations.size === 0) {
      if (!emptyBox) {
        const body = insp.querySelector(".insp-body") || insp;
        emptyBox = document.createElement("div");
        emptyBox.id = "v55-insp-no-integ";
        emptyBox.className = "kv-box";
        emptyBox.style.cssText = "margin-top:8px;text-align:center;padding:12px";
        emptyBox.innerHTML = `
          <div class="hint" style="font-size:12px;margin-bottom:6px">${esc(t("v55NoIntegYet", "No integrations active yet — add router, switch, NAS, or smart-home integrations to unlock live device modules."))}</div>
          <button type="button" class="btn xs primary" id="v55-go-settings">${ico("settings", 13)}${esc(t("v55AddIntegBtn", "Add Integrations"))} →</button>
        `;
        body.appendChild(emptyBox);
        emptyBox.querySelector("#v55-go-settings")?.addEventListener("click", () => {
          document.getElementById("tab-settings")?.click();
        });
      }
    } else if (emptyBox) {
      emptyBox.remove();
    }
  }

  function wireIntegrationActivationToasts() {
    if (window._v55ToastWired) return;
    window._v55ToastWired = true;
    document.addEventListener("click", (e) => {
      const btn = e.target?.closest?.("#settings-view button.primary, #settings-view [id*='save'], #settings-view [id*='Save']");
      if (!btn) return;
      const card = btn.closest(".settings-card");
      if (!card) return;
      const cat = card.dataset.v26Cat || "";
      if (["network", "switches", "servers", "smarthome", "dns", "cloud", "rmm", "telemetry"].includes(cat)) {
        const prevCount = _activeIntegrations ? _activeIntegrations.size : 0;
        setTimeout(async () => {
          await refreshActiveIntegrations();
          if (_activeIntegrations && _activeIntegrations.size >= prevCount) {
            showToast(t("v55ModActivated", "Module activated in Device View"));
          }
        }, 700);
      }
    });
  }

  // ── 4. Dual / Multi-ISP Redundant WAN UI (Settings + Stats) & Replay Report Attachment ──
  const mwRole = (role) => ({ primary: t("mwPrimary", "Primary"), backup: t("mwBackup", "Backup line"), "active-active": t("mwActive", "Active-active"), "lte-5g": "LTE / 5G" }[role] || role);

  // One uplink in the settings card. The server gives a new one its id.
  function mwRow(isp) {
    const row = document.createElement("div");
    row.className = "v55-isp-row";
    row.dataset.id = isp.id || "";
    row.dataset.port = isp.probePort || 443;
    row.style.cssText = "display:grid;grid-template-columns:1.1fr .9fr .8fr .9fr .9fr .6fr auto;gap:6px;align-items:center;padding:6px;border:1px solid var(--border);border-radius:8px;background:var(--surface)";
    row.innerHTML = `
      <input type="text" class="v55-isp-name" value="${esc(isp.name || "")}" placeholder="${esc(t("colName", "Name"))}" />
      <input type="text" class="v55-isp-carrier" value="${esc(isp.carrier || "")}" placeholder="${esc(t("mwCarrier", "Provider"))}" />
      <select class="v55-isp-role">${["primary", "backup", "active-active", "lte-5g"].map((r) => `<option value="${r}" ${isp.role === r ? "selected" : ""}>${esc(mwRole(r))}</option>`).join("")}</select>
      <input type="text" class="v55-isp-host" value="${esc(isp.probeHost || "")}" placeholder="${esc(t("mwHost", "Address to check"))}" />
      <input type="text" class="v55-isp-bind" value="${esc(isp.sourceBind || "")}" placeholder="${esc(t("mwBindPh", "Source IP / iface"))}" />
      <input type="text" class="v55-isp-site" value="${esc(isp.site || "")}" placeholder="${esc(t("siteLabel", "Site"))}" />
      <button type="button" class="btn xs danger v55-isp-del">✕</button>
    `;
    row.querySelector(".v55-isp-del").addEventListener("click", () => row.remove());
    return row;
  }

  async function renderMultiWanSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v55-multiwan-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v55-multiwan-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "network";
      grid.appendChild(card);
    }
    let cfg = { enabled: false, failoverAlert: true, attachReplayClip: false, replayClipHours: 6, isps: [] };
    try {
      const r = await fetchJson("/api/v55/multi-wan");
      if (r.config) cfg = r.config;
    } catch (_) {}

    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px">
          <h3 style="margin:0;display:inline-flex;align-items:center">${ico("globe", 16)}${esc(t("v55MwTitle", "Dual / Multi-ISP Redundant WAN"))}</h3>
          ${cfg.failoverActive ? `<span class="badge" style="background:#ef4444;color:#fff">${esc(t("mwFailover", "Failover active"))}</span>` : `<span class="badge">${(cfg.isps || []).length} ISP</span>`}
        </div>
        <label class="check-row"><input type="checkbox" id="v55-mw-en" ${cfg.enabled ? "checked" : ""}/> ${esc(t("v53PlugEnable", "Enable"))}</label>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v55MwHint", "Monitor 2+ WAN/ISP uplinks independently (Primary, Backup, Active-Active, or LTE/5G failover) with per-carrier latency, jitter, packet loss, and SLA tracking."))}</p>
      <p class="hint" style="margin-bottom:8px">${esc(t("mwRouteHint", "Checked once a minute while this is on. The checks leave by this server's current route, so give each line an address that only answers through it, such as the provider's gateway."))}</p>
      <div id="v55-isp-list" style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px">${(cfg.isps || []).length ? "" : `<div class="hint">${esc(t("v55MwEmpty", "No ISP uplinks configured yet. Click + Add ISP to add Primary & Backup carriers."))}</div>`}</div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <label class="check-row" style="flex-basis:100%"><input type="checkbox" id="v55-mw-alert" ${cfg.failoverAlert ? "checked" : ""}/> ${esc(t("mwAlert", "Alert when a line goes down or comes back"))}</label>
        <button type="button" class="btn xs" id="v55-mw-add">+ ${esc(t("v55MwAddBtn", "Add ISP"))}</button>
        <button type="button" class="btn xs primary" id="v55-mw-save">${ico("save", 13)}${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v55-mw-probe">${ico("activity", 13)}${esc(t("v55MwProbeBtn", "Probe ISPs Now"))}</button>
        <span id="v55-mw-msg" class="hint" style="font-size:11.5px"></span>
      </div>
    `;

    const list = card.querySelector("#v55-isp-list");
    (cfg.isps || []).forEach((isp) => list.appendChild(mwRow(isp)));
    const msg = (text) => { const el = card.querySelector("#v55-mw-msg"); if (el) el.textContent = text; };
    const save = () => fetchJson("/api/v55/multi-wan/config", {
      method: "POST", headers: adminHeaders(),
      body: JSON.stringify({
        enabled: Boolean(card.querySelector("#v55-mw-en")?.checked),
        failoverAlert: Boolean(card.querySelector("#v55-mw-alert")?.checked),
        isps: Array.from(list.querySelectorAll(".v55-isp-row")).map((row) => ({
          id: row.dataset.id, name: row.querySelector(".v55-isp-name").value.trim(), carrier: row.querySelector(".v55-isp-carrier").value.trim(),
          role: row.querySelector(".v55-isp-role").value, probeHost: row.querySelector(".v55-isp-host").value.trim(), probePort: Number(row.dataset.port),
          sourceBind: row.querySelector(".v55-isp-bind")?.value.trim() || "",
          site: row.querySelector(".v55-isp-site").value.trim(),
        })),
      }),
    });
    card.querySelector("#v55-mw-add")?.addEventListener("click", () => {
      const count = list.querySelectorAll(".v55-isp-row").length;
      if (!count) list.innerHTML = "";
      list.appendChild(mwRow({ role: count ? "backup" : "primary", probeHost: count ? "8.8.8.8" : "1.1.1.1" }));
    });
    card.querySelector("#v55-mw-save")?.addEventListener("click", async () => {
      try {
        await save();
        await renderMultiWanSettingsCard();  // the new lines have their ids now
        renderMultiWanStatsCard();
        msg(t("v24SavedOk", "✓ Saved."));
      } catch (e) { msg(`✕ ${e.message}`); }
    });
    card.querySelector("#v55-mw-probe")?.addEventListener("click", async () => {
      msg(t("v24Loading", "Loading…"));
      try {
        await save();
        const r = await fetchJson("/api/v55/multi-wan/probe", { method: "POST", headers: adminHeaders(), body: "{}" });
        await renderMultiWanSettingsCard();
        renderMultiWanStatsCard();
        msg(`✓ ${(r.isps || []).filter((x) => x.online).length}/${(r.isps || []).length} ${t("onlineWord", "online")}${r.failoverActive ? ` · ${t("mwFailover", "Failover active")}` : ""}`);
      } catch (e) { msg(`✕ ${e.message}`); }
    });

    // Also render Replay Clip Report Attachment card in Settings -> Backups & Reports
    renderReplayReportCard(cfg);
  }

  function renderReplayReportCard(cfg) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v55-replay-report-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v55-replay-report-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "backups";
      card.style.display = "none";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h3 style="margin:0;display:inline-flex;align-items:center">${ico("camera", 16)}${esc(t("v55RepClipTitle", "Incident Replay Clip Attachments"))}</h3>
        <label class="check-row"><input type="checkbox" id="v55-rep-clip-en" ${cfg.attachReplayClip ? "checked" : ""}/> ${esc(t("v53PlugEnable", "Enable"))}</label>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v55RepClipHint", "Automatically generate and attach a lightweight animated SVG topology replay clip to scheduled alert reports and incident synopsis digests (zero ffmpeg required)."))}</p>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <select id="v55-rep-clip-hrs" style="width:110px">
          ${[1, 6, 12, 24].map((h) => `<option value="${h}" ${(cfg.replayClipHours || 6) === h ? "selected" : ""}>${h}h</option>`).join("")}
        </select>
        <button type="button" class="btn xs primary" id="v55-rep-clip-save">${ico("save", 13)}${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v55-rep-clip-dl">${ico("download", 13)}${esc(t("v55RepClipDl", "Download Animated Clip (.svg)"))}</button>
        <span id="v55-rep-clip-msg" class="hint" style="font-size:11.5px"></span>
      </div>
    `;
    card.querySelector("#v55-rep-clip-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v55-rep-clip-msg");
      try {
        await fetchJson("/api/v55/multi-wan/config", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            attachReplayClip: Boolean(card.querySelector("#v55-rep-clip-en")?.checked),
            replayClipHours: Number(card.querySelector("#v55-rep-clip-hrs")?.value || 6),
          }),
        });
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) { if (msg) msg.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v55-rep-clip-dl")?.addEventListener("click", async () => {
      const hrs = Number(card.querySelector("#v55-rep-clip-hrs")?.value || 6);
      try {
        const r = await fetchJson(`/api/v55/replay-clip?hours=${hrs}`);
        const blob = new Blob([r.svg || ""], { type: "image/svg+xml;charset=utf-8" });
        const u = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = u;
        a.download = r.filename || `z9-incident-replay-${hrs}h.svg`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(u), 2000);
      } catch (e) {
        const msg = card.querySelector("#v55-rep-clip-msg");
        if (msg) msg.textContent = `✕ ${e.message}`;
      }
    });
  }

  async function renderMultiWanStatsCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let cfg = null;
    try {
      const r = await fetchJson("/api/v55/multi-wan");
      cfg = r.config;
    } catch (_) { return; }
    let card = document.getElementById("v55-multiwan-stats-card");
    if (!cfg || !cfg.enabled || !(cfg.isps || []).length) {
      if (card) card.remove();
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.id = "v55-multiwan-stats-card";
      card.className = "stats-chart-card full-span";
      grid.prepend(card);
    }
    const items = (cfg.isps || []).map((isp) => {
      const col = isp.online == null ? "148,163,184" : isp.online ? "34,197,94" : "239,68,68";  // null: not checked yet
      const state = isp.online == null ? t("notCheckedYet", "Not checked yet") : isp.online ? t("v56OnlineLbl", "Online") : t("v56OfflineLbl", "Offline");
      const num = (v, unit) => (v == null ? "—" : `${v}${unit}`);
      return `
        <div style="padding:10px 12px;border:1px solid rgba(${col},.55);border-radius:10px;background:var(--surface)">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:4px">
            <strong style="font-size:12.5px">${esc(isp.name)}</strong>
            <span class="badge" style="background:rgba(${col},.2);color:rgb(${col})">${esc(state)}</span>
          </div>
          <div class="hint" style="font-size:11px;margin-bottom:6px">${esc(isp.carrier || isp.probeHost)} · ${esc(mwRole(isp.role))}${isp.site ? ` · ${esc(isp.site)}` : ""}</div>
          <div style="display:flex;gap:12px;font-size:11.5px;flex-wrap:wrap">
            <span>RTT: <b>${num(isp.latencyMs, " ms")}</b></span>
            <span>${esc(t("v24ColJitter", "Jitter"))}: <b>${num(isp.jitterMs, " ms")}</b></span>
            <span>${esc(t("v24ColLoss", "Loss"))}: <b>${num(isp.lossPct, "%")}</b></span>
            <span>SLA: <b>${num(isp.slaPct, "%")}</b></span>
          </div>
        </div>
      `;
    }).join("");
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center">${ico("globe", 15)}${esc(t("v55MwTitle", "Dual / Multi-ISP Redundant WAN"))}</h3>
        ${cfg.failoverActive ? `<span class="badge" style="background:#ef4444;color:#fff">⚠ ${esc(t("mwFailover", "Failover active"))}</span>` : ""}
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px">${items}</div>
    `;
  }

  // ── 5. Wallboard Automation & Self-Heal Monitor Slide ─────────────────────
  async function openAutoMonitorSlide() {
    document.getElementById("v55-wb-auto-slide")?.remove();
    const root = document.createElement("div");
    root.id = "v55-wb-auto-slide";
    root.style.cssText = "position:fixed;inset:0;z-index:9900;background:var(--bg,#060b16);color:var(--text,#e2e8f0);display:flex;flex-direction:column;padding:18px 22px 76px;box-sizing:border-box;overflow:auto";
    root.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:14px;border-bottom:1px solid var(--border);padding-bottom:10px">
        <h2 style="margin:0;font-size:17px;display:inline-flex;align-items:center;gap:8px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${ico("zap", 18, true)}</span>${esc(t("v55WbAutoTitle", "Automation & Self-Heal Monitor"))}</h2>
        <button type="button" class="btn xs" id="v55-wb-auto-x">✕</button>
      </div>
      <div id="v55-wb-auto-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px;flex:1">
        <div class="hint">Loading live automation feed…</div>
      </div>
    `;
    document.body.appendChild(root);
    root.querySelector("#v55-wb-auto-x")?.addEventListener("click", () => closeAutoMonitorSlide());

    let flows = [], history = [];
    try {
      const [fl, hi] = await Promise.all([
        fetchJson("/api/v41/flows").catch(() => ({ flows: [] })),
        fetchJson("/api/v41/flows/history").catch(() => ({ history: [] })),
      ]);
      flows = fl.flows || [];
      history = hi.history || [];
    } catch (_) {}

    const scheduled = flows.filter((f) => (f.nodes || []).some((n) => n.type === "trigger_cron" || n.type === "trigger_offline" || n.type === "trigger_ups_battery"));
    const recentRuns = history.slice(0, 14);
    const selfHeals = history.filter((h) => !h.dryRun).slice(0, 12);

    const grid = root.querySelector("#v55-wb-auto-grid");
    if (!grid) return;
    grid.innerHTML = `
      <div class="stats-chart-card" style="display:flex;flex-direction:column;gap:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px"><span style="color:var(--accent);display:inline-flex">${ico("clock", 15, true)}</span>${esc(t("v55WbUpcoming", "Scheduled & Armed Flows"))} <span class="badge">${scheduled.length}</span></h3>
        ${scheduled.length ? scheduled.map((f) => {
          const trig = (f.nodes || []).find((n) => String(n.type || "").startsWith("trigger_"));
          return `<div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface)"><b>${esc(f.name || f.id)}</b><div class="hint" style="font-size:11px">${esc(trig?.label || trig?.type || "Trigger")} ${trig?.cfg?.cron ? `· <code>${esc(trig.cfg.cron)}</code>` : ""}</div></div>`;
        }).join("") : `<div class="hint">${esc(t("v55WbNoneSched", "No scheduled or armed automation flows yet."))}</div>`}
      </div>
      <div class="stats-chart-card" style="display:flex;flex-direction:column;gap:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px"><span style="color:var(--accent);display:inline-flex">${ico("activity", 15, true)}</span>${esc(t("v55WbRecentRuns", "Recent Flow Executions"))} <span class="badge">${recentRuns.length}</span></h3>
        ${recentRuns.length ? recentRuns.map((h) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);font-size:12px">
            <span style="color:${{ ok: "#22c55e", paused: "#f59e0b" }[h.status] || "#ef4444"};font-weight:700">${{ ok: "●", paused: "⏸" }[h.status] || "✕"}</span>
            <span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><b>${esc(h.flowName || "Flow")}</b> ${h.dryRun ? `<span class="hint">(${esc(t("v41FlowDry", "Dry-Run"))})</span>` : ""}</span>
            <span class="hint">${h.durationMs || 0}ms</span>
          </div>`).join("") : `<div class="hint">${esc(t("v55WbNoneRuns", "No flow executions recorded yet."))}</div>`}
      </div>
      <div class="stats-chart-card" style="display:flex;flex-direction:column;gap:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px"><span style="color:#22c55e;display:inline-flex">${ico("shield", 15, true)}</span>${esc(t("v55WbSelfHeals", "Live Self-Heal Actions"))} <span class="badge">${selfHeals.length}</span></h3>
        ${selfHeals.length ? selfHeals.map((h) => `
          <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);font-size:12px">
            <div style="display:flex;justify-content:space-between"><b>${esc(h.flowName || "Self-Heal")}</b><span class="badge ${h.status === "ok" ? "ok" : ""}">${esc(h.status || "ok")}</span></div>
            <div class="hint" style="font-size:11px">${esc(h.ts || "")} · ${h.durationMs || 0}ms</div>
          </div>`).join("") : `<div class="hint">${esc(t("v55WbNoneHeals", "No live self-healing actions triggered yet."))}</div>`}
      </div>
    `;
  }

  function closeAutoMonitorSlide() {
    document.getElementById("v55-wb-auto-slide")?.remove();
  }

  // ── 6. Phase 14.4: Unified Enterprise / Campus Physical View ──────────────
  const CAMPUS_MODE_KEY = "lanmap_campus_mode_v1";
  let _campusSub = "sites"; // "sites" | "risers"

  function isCampusModeEnabled() {
    try { return localStorage.getItem(CAMPUS_MODE_KEY) === "1"; } catch (_) { return false; }
  }
  function setCampusModeEnabled(v) {
    try { localStorage.setItem(CAMPUS_MODE_KEY, v ? "1" : "0"); } catch (_) {}
    syncCampusTabVisibility();
  }

  function syncCampusTabVisibility() {
    const enabled = isCampusModeEnabled();
    const tabsWrap = document.getElementById("tab-map")?.parentElement;
    if (!tabsWrap) return;
    let tabBtn = document.getElementById("tab-campus");
    let viewEl = document.getElementById("campus-view");
    if (!enabled) {
      if (tabBtn) tabBtn.classList.add("hidden");
      if (viewEl) viewEl.classList.add("hidden");
      return;
    }
    if (!tabBtn) {
      tabBtn = document.createElement("button");
      tabBtn.type = "button";
      tabBtn.className = "tab-btn";
      tabBtn.id = "tab-campus";
      const anchor = document.getElementById("tab-rack") || document.getElementById("tab-table");
      if (anchor) anchor.insertAdjacentElement("afterend", tabBtn);
      else tabsWrap.appendChild(tabBtn);
      tabBtn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === tabBtn));
        ["map-view", "map-wrap", "table-view", "rack-view", "ipam-view", "zigbee-view", "services-view", "stats-view", "audit-view", "flows-view", "tools-view", "rmm-view", "settings-view", "map-subbar"].forEach((id) => {
          document.getElementById(id)?.classList.add("hidden");
        });
        document.getElementById("campus-view")?.classList.remove("hidden");
        renderCampusView();
      });
      document.querySelectorAll(".tab-btn").forEach((b) => {
        if (b.id !== "tab-campus") {
          b.addEventListener("click", () => {
            tabBtn?.classList.remove("active");
            document.getElementById("campus-view")?.classList.add("hidden");
          });
        }
      });
    }
    tabBtn.classList.remove("hidden");
    tabBtn.innerHTML = `${ico("building", 15)}${esc(t("v56CampusTab", "Campus"))}`;

    if (!viewEl) {
      viewEl = document.createElement("div");
      viewEl.id = "campus-view";
      viewEl.className = "hidden";
      viewEl.style.cssText = "padding:16px 20px 42px;overflow:auto;height:calc(100vh - 54px);box-sizing:border-box;background:var(--bg)";
      const toolsV = document.getElementById("tools-view") || document.body;
      toolsV.insertAdjacentElement("afterend", viewEl);
    }
  }

  async function renderCampusView() {
    const view = document.getElementById("campus-view");
    if (!view) return;
    const data = window.LanMapApp?.getData?.() || { nodes: [], links: [] };
    const nodes = data.nodes || [];
    const links = data.links || [];
    let mwCfg = { isps: [], failoverActive: false };
    let risers = [];
    try {
      const [mw, rs] = await Promise.all([
        fetchJson("/api/v55/multi-wan").catch(() => ({ config: mwCfg })),
        fetchJson("/api/v43/risers").catch(() => ({ risers: [] })),
      ]);
      mwCfg = mw.config || mwCfg;
      risers = rs.risers || [];
    } catch (_) {}

    // Group Sites -> Buildings -> Floors
    const sitesMap = new Map();
    nodes.forEach((n) => {
      const site = String(n.site || "Default Site").trim() || "Default Site";
      const bldg = String(n.building || site).trim() || site;
      const fl = String(n.floor || "1F").trim() || "1F";
      if (!sitesMap.has(site)) sitesMap.set(site, { buildings: new Map(), total: 0, offline: 0 });
      const sObj = sitesMap.get(site);
      sObj.total += 1;
      if (n.online === false) sObj.offline += 1;
      if (!sObj.buildings.has(bldg)) sObj.buildings.set(bldg, new Map());
      const flMap = sObj.buildings.get(bldg);
      if (!flMap.has(fl)) flMap.set(fl, []);
      flMap.get(fl).push(n);
    });

    // Inter-floor / inter-building links
    const byId = new Map(nodes.map((n) => [String(n.id), n]));
    const physicalTrunks = links.filter((lk) => {
      const a = byId.get(String(lk.source || lk.from || ""));
      const b = byId.get(String(lk.target || lk.to || ""));
      if (!a || !b) return false;
      return (a.site && b.site && a.site !== b.site) || (a.floor && b.floor && a.floor !== b.floor) || lk.type === "vpn" || lk.type === "optical" || lk.type === "s2s-vpn";
    });

    let bodyHtml = "";
    if (_campusSub === "sites") {
      bodyHtml = `<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:14px">
        ${Array.from(sitesMap.entries()).map(([siteName, sObj]) => {
          const siteIsps = (mwCfg.isps || []).filter((i) => !i.site || i.site === siteName);
          const ispBadges = siteIsps.map((i) => `<span class="badge" style="font-size:10.5px;border-color:${i.online !== false ? "#22c55e" : "#ef4444"}">${esc(i.name)} · ${i.latencyMs != null ? `${i.latencyMs}ms` : (i.online !== false ? "UP" : "DOWN")}</span>`).join(" ");
          const bldgsHtml = Array.from(sObj.buildings.entries()).map(([bldg, flMap]) => {
            const floorsHtml = Array.from(flMap.entries()).map(([fl, arr]) => {
              const down = arr.filter((x) => x.online === false).length;
              const fk = window.LanMapApp?.getNodeFloorKey?.(arr[0]) || "";
              return `<button type="button" class="btn xs v56-drill-fl" data-site="${esc(siteName)}" data-fl="${esc(fl)}" data-fk="${esc(fk)}" style="display:inline-flex;align-items:center;gap:5px">${esc(fl)} <span class="badge" style="font-size:10px;background:${down ? "rgba(239,68,68,.2)" : "rgba(34,197,94,.16)"};color:${down ? "#fca5a5" : "#86efac"}">${arr.length - down}/${arr.length}</span></button>`;
            }).join(" ");
            return `<div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);margin-top:6px">
              <div style="font-weight:700;font-size:12px;margin-bottom:6px;display:flex;align-items:center;gap:5px">${ico("building", 13)}${esc(bldg)}</div>
              <div style="display:flex;flex-wrap:wrap;gap:6px">${floorsHtml}</div>
            </div>`;
          }).join("");
          return `<div class="settings-card" style="margin:0">
            <div class="settings-card-head">
              <h3 style="margin:0;display:inline-flex;align-items:center">${ico("globe", 15)}${esc(siteName)}</h3>
              <span class="badge ${sObj.offline ? "" : "ok"}">${sObj.total - sObj.offline}/${sObj.total} online</span>
            </div>
            ${ispBadges ? `<div style="display:flex;flex-wrap:wrap;gap:5px;margin-bottom:6px">${ispBadges}</div>` : ""}
            ${bldgsHtml}
            <div style="display:flex;gap:6px;margin-top:10px">
              <button type="button" class="btn xs primary v56-drill-site" data-site="${esc(siteName)}">${ico("map", 13)}${esc(t("v56OpenSiteMap", "Open Site on Map"))}</button>
            </div>
          </div>`;
        }).join("")}
      </div>`;
    } else {
      const trunkRows = physicalTrunks.map((lk) => {
        const a = byId.get(String(lk.source || lk.from || ""));
        const b = byId.get(String(lk.target || lk.to || ""));
        return `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);font-size:12px">
          <span><b>${esc(a?.label || a?.id)}</b> <span class="hint">(${esc(a?.site || "")} ${esc(a?.floor || "")})</span></span>
          <span class="badge">${esc(lk.type || "trunk")} ${esc(lk.speed || "")}</span>
          <span><b>${esc(b?.label || b?.id)}</b> <span class="hint">(${esc(b?.site || "")} ${esc(b?.floor || "")})</span></span>
        </div>`;
      }).join("");
      const riserRows = risers.map((r) => `<div style="padding:7px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);font-size:12px"><b>${esc(r.name || "Riser")}</b>: ${esc(r.fromFloor || "?")} → ${esc(r.toFloor || "?")} <span class="hint">${esc(r.medium || "Fiber")}</span></div>`).join("");
      bodyHtml = `
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:14px">
          <div class="settings-card" style="margin:0">
            <div class="settings-card-head">
              <h3 style="margin:0;display:inline-flex;align-items:center">${ico("link", 15)}${esc(t("v56TrunksTitle", "Inter-Floor & Inter-Site Trunks"))} <span class="badge">${physicalTrunks.length}</span></h3>
              <button type="button" class="btn xs" id="v56-open-rack">${ico("server", 13)}${esc(t("v56BtnOpenRack", "Open Rack"))}</button>
            </div>
            <div style="display:flex;flex-direction:column;gap:6px">${trunkRows || `<div class="hint">${esc(t("v56NoTrunks", "No inter-floor or inter-site trunks detected yet."))}</div>`}</div>
          </div>
          <div class="settings-card" style="margin:0">
            <div class="settings-card-head">
              <h3 style="margin:0;display:inline-flex;align-items:center">${ico("layers", 15)}${esc(t("v43RisersTitle", "Multi-Floor & Building Risers"))} <span class="badge">${risers.length}</span></h3>
              <button type="button" class="btn xs primary" id="v56-edit-risers">${ico("edit", 13)}${esc(t("v56ManageRisers", "Manage Risers"))}</button>
            </div>
            <div style="display:flex;flex-direction:column;gap:6px">${riserRows || `<div class="hint">${esc(t("v56NoRisers", "No manual vertical risers defined yet. Click Manage Risers to link floors or buildings."))}</div>`}</div>
          </div>
        </div>
      `;
    }

    view.innerHTML = `
      <div style="max-width:1380px;margin:0 auto">
        <div class="v41-bar" style="margin-bottom:14px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <button type="button" class="v41-pill ${_campusSub === "sites" ? "active" : ""}" data-csub="sites">${ico("building", 14)}${esc(t("v56CampusSites", "Sites & Buildings"))}</button>
          <button type="button" class="v41-pill ${_campusSub === "risers" ? "active" : ""}" data-csub="risers">${ico("layers", 14)}${esc(t("v56CampusRisers", "Risers, Cableways & Trunks"))}</button>
        </div>
        ${bodyHtml}
      </div>
    `;
    view.querySelectorAll("[data-csub]").forEach((b) => b.addEventListener("click", () => { _campusSub = b.dataset.csub; renderCampusView(); }));
    view.querySelector("#v56-edit-risers")?.addEventListener("click", () => window.LanMapRisers.open());
    view.querySelector("#v56-open-rack")?.addEventListener("click", () => document.getElementById("tab-rack")?.click());
    view.querySelectorAll(".v56-drill-site").forEach((b) => b.addEventListener("click", () => {
      const fs = document.getElementById("filter-site");
      if (fs && [...fs.options].some((o) => o.value === b.dataset.site)) { fs.value = b.dataset.site; fs.dispatchEvent(new Event("change")); }
      document.getElementById("tab-map")?.click();
      setTimeout(() => setMapFloor("all"), 120);
    }));
    view.querySelectorAll(".v56-drill-fl").forEach((b) => b.addEventListener("click", () => {
      const fs = document.getElementById("filter-site");
      if (fs && [...fs.options].some((o) => o.value === b.dataset.site)) { fs.value = b.dataset.site; fs.dispatchEvent(new Event("change")); }
      document.getElementById("tab-map")?.click();
      setTimeout(() => setMapFloor(b.dataset.fk || "all"), 120);
    }));
  }

  function renderCampusSettingsToggle() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v56-campus-mode-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v56-campus-mode-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "customization";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head" style="align-items:center;gap:12px">
        <h3 style="margin:0;display:inline-flex;align-items:center;flex:1;min-width:0">${ico("building", 16)}${esc(t("v56CampusModeTitle", "Enterprise / Campus Physical View"))}</h3>
        <label class="check-row" style="flex:0 0 auto;white-space:nowrap"><input type="checkbox" id="v56-campus-en" ${isCampusModeEnabled() ? "checked" : ""}/> ${esc(t("v53PlugEnable", "Enable"))}</label>
      </div>
      <p class="hint" style="margin:0">${esc(t("v56CampusModeHint", "Unlocks a dedicated Campus tab unifying Multi-Site & Building hierarchy, Dual-ISP status per site, vertical floor risers, and inter-building fiber/VPN trunks."))}</p>
      <div style="margin-top:8px;padding-top:8px;border-top:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;gap:12px">
        <div style="flex:1;min-width:0">
          <strong style="font-size:12.5px">${esc(t("v57SidebarNavTitle", "Collapsible Left Sidebar Navigation"))}</strong>
          <div class="hint" style="margin:2px 0 0">${esc(t("v57SidebarNavHint", "Docks the top-level tabs into a sleek collapsible vertical rail on the left (and mobile drawer on narrow screens) to give the Topology Map maximum vertical space."))}</div>
        </div>
        <label class="check-row" style="flex:0 0 auto;white-space:nowrap"><input type="checkbox" id="v57-sidebar-en" ${window.LanMapUI?.isSidebarNavEnabled?.() ? "checked" : ""}/> ${esc(t("v53PlugEnable", "Enable"))}</label>
      </div>
    `;
    card.querySelector("#v56-campus-en")?.addEventListener("change", (ev) => {
      setCampusModeEnabled(Boolean(ev.target.checked));
    });
    card.querySelector("#v57-sidebar-en")?.addEventListener("change", (ev) => {
      window.LanMapUI?.setSidebarNavEnabled?.(Boolean(ev.target.checked));
    });
  }

  // Install one-liners for a server with a self-signed certificate: curl trusts exactly the pinned public key
  // (-k only skips the CA check, --pinnedpubkey is still enforced); Windows PowerShell 5.1 gets a callback that
  // accepts a certificate with an error only when its SHA-256 is the server's (sent encoded, so the same command
  // works pasted into cmd.exe or PowerShell).
  function pinnedInstallCmd(kind, url, pin) {
    const tls = pin && String(url).startsWith("https://") ? pin : null;
    if (kind === "windows") {
      const dl = `[Net.ServicePointManager]::SecurityProtocol=3072; irm -UseBasicParsing '${url}' | iex`;
      if (!tls || !tls.cert_sha256) return `powershell -NoProfile -ExecutionPolicy Bypass -Command "${dl}"`;
      const ps = `[Net.ServicePointManager]::ServerCertificateValidationCallback={param($s,$c,$h,$e) ($e -eq 'None') -or (([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($c.GetRawCertData())) -replace '-','') -eq '${String(tls.cert_sha256).toUpperCase()}')}; ${dl}`;
      let bin = "";
      for (let i = 0; i < ps.length; i++) { const c = ps.charCodeAt(i); bin += String.fromCharCode(c & 255, c >> 8); }
      return `powershell -NoProfile -ExecutionPolicy Bypass -EncodedCommand ${btoa(bin)}`;
    }
    const sh = kind === "sh" ? "sudo sh" : "sudo bash";
    const pinArg = tls && tls.spki_sha256_b64 ? `-k --pinnedpubkey 'sha256//${tls.spki_sha256_b64}' ` : "";
    return `curl -fsSL ${pinArg}'${url}' | ${sh}`;
  }
  window.LanMapPinnedInstallCmd = pinnedInstallCmd;

  // ── 8. Domain, Automatic Let's Encrypt & Custom SSL/TLS Card (Settings > Security) ──
  async function renderTlsSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!grid) return;
    let card = document.getElementById("settings-v56-tls-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v56-tls-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "security";
      card.dataset.settingsCat = "security";
      const pinCard = document.getElementById("settings-access-pin-card");
      if (pinCard && pinCard.parentElement === grid) pinCard.insertAdjacentElement("afterend", card);
      else grid.appendChild(card);
    }

    let st = null;
    try {
      st = await fetchJson("/api/tls/status", { headers: adminHeaders() });
    } catch (e) {
      card.innerHTML = `<div class="settings-card-head"><h3 style="margin:0;display:inline-flex;align-items:center">${ico("lock", 16)}${esc(t("v56TlsTitle", "Domain, HTTPS & SSL/TLS (Let's Encrypt / Custom Keys)"))}</h3></div><p class="hint" style="margin:0;color:var(--danger,#ef4444)">${esc(e.message)}</p>`;
      return;
    }

    const cfg = st.config || {};
    const cert = st.certificate || {};
    const httpPort = Number(st.http_port || 8765);
    const httpsPort = Number(cfg.https_port || 8443);
    const curMode = cfg.mode === "custom" ? "custom" : (cfg.mode === "selfsigned" || (!cert.present && !cfg.domain) ? "selfsigned" : "letsencrypt");
    const pins = st.pins || {};
    const statusBadge = st.running
      ? `<span class="v24-pill ok" style="font-size:11px">${ico("check", 12)} ${esc(t("v56TlsRunning", "HTTPS Active"))} :${esc(st.running_port)}</span>`
      : `<span class="v24-pill" style="font-size:11px;opacity:.8">${esc(t("v56TlsStopped", "HTTPS Inactive"))}</span>`;

    const certSummary = cert.present
      ? `<div style="padding:10px 12px;border-radius:10px;border:1px solid var(--border);background:var(--panel2);display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;font-size:12px">
          <div style="display:flex;flex-direction:column;gap:3px;min-width:220px;flex:1">
            <div><strong>${esc(t("v56TlsActiveCert", "Active Certificate"))}:</strong> <code>${esc(cert.cn || (cert.sans || [])[0] || "—")}</code> <span class="v24-pill ${cert.expired ? "err" : ((cert.days_remaining ?? 99) < 30 ? "warn" : "ok")}" style="font-size:10.5px;margin-left:4px">${cert.source === "letsencrypt" ? "Let's Encrypt" : cert.source === "selfsigned" ? esc(t("v83SelfSigned", "Self-signed")) : esc(t("v56TlsSourceCustom", "Custom SSL"))}${typeof cert.days_remaining === "number" ? ` · ${cert.days_remaining}d` : ""}</span></div>
            ${(cert.sans && cert.sans.length) ? `<div class="hint" style="margin:0">SANs: ${esc(cert.sans.join(", "))}</div>` : ""}
            <div class="hint" style="margin:0">${esc(t("v56TlsIssuer", "Issuer"))}: ${esc(cert.issuer || "—")} · ${esc(t("v56TlsExpires", "Expires"))}: ${esc(cert.not_after || "—")}</div>
            ${cert.fingerprint_sha256 ? `<div class="hint" style="margin:0;font-family:monospace;font-size:10.5px;word-break:break-all">SHA-256: ${esc(cert.fingerprint_sha256)}</div>` : ""}
          </div>
          <button type="button" class="btn xs" id="v56-tls-clear" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${ico("trash", 12)} ${esc(t("v56TlsRemoveCert", "Remove Cert"))}</button>
        </div>`
      : `<div class="hint" style="padding:8px 10px;border-radius:8px;border:1px dashed var(--border);margin:0">${esc(t("v56TlsNoCert", "No SSL certificate installed yet. Issue one automatically via Let's Encrypt or import your own PEM certificate and private key below."))}</div>`;

    card.innerHTML = `
      <div class="settings-card-head" style="flex-wrap:wrap;gap:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center">${ico("lock", 16)}${esc(t("v56TlsTitle", "Domain, HTTPS & SSL/TLS (Let's Encrypt / Custom Keys)"))}</h3>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          ${statusBadge}
          ${st.https_url ? `<a href="${esc(st.https_url)}" target="_blank" rel="noopener" class="btn xs" style="text-decoration:none">${ico("external", 12)} ${esc(st.https_url)}</a>` : ""}
        </div>
      </div>
      <p class="hint" style="margin:0">${esc(t("v56TlsDesc", "Configure a hostname/domain for Z9 Control Center, enable the built-in HTTPS listener, obtain free auto-renewing Let's Encrypt certificates (ACME HTTP-01), or import your own SSL/TLS certificate & private key."))}</p>
      ${st.listener_error ? `<div style="padding:8px 10px;border-radius:8px;border:1px solid var(--danger,#ef4444);color:var(--danger,#ef4444);font-size:12px">${esc(st.listener_error)}</div>` : ""}
      ${certSummary}

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin-top:4px">
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
          <span class="hint" style="margin:0">${esc(t("v56TlsDomainLbl", "Primary Hostname / Domain"))}</span>
          <input id="v56-tls-domain" type="text" value="${esc(cfg.domain || "")}" placeholder="noc.example.com" />
        </label>
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
          <span class="hint" style="margin:0">${esc(t("v56TlsSanLbl", "Additional SAN Domains (optional, comma-separated)"))}</span>
          <input id="v56-tls-sans" type="text" value="${esc((cfg.san_domains || []).join(", "))}" placeholder="lan.example.com" />
        </label>
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;max-width:160px">
          <span class="hint" style="margin:0">${esc(t("v56TlsPortLbl", "HTTPS Port"))}</span>
          <input id="v56-tls-port" type="number" min="1" max="65535" value="${esc(httpsPort)}" />
        </label>
      </div>

      <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin-top:2px">
        <label class="check-row"><input type="checkbox" id="v56-tls-enabled" ${cfg.https_enabled ? "checked" : ""}/> ${esc(t("v56TlsEnableHttps", "Enable HTTPS Listener"))}</label>
        <label class="check-row"><input type="checkbox" id="v56-tls-redirect" ${cfg.redirect_http ? "checked" : ""}/> ${esc(t("v56TlsRedirectHttp", "Redirect HTTP → HTTPS (exempts ACME & /api/ping)"))}</label>
        <button type="button" class="btn xs primary" id="v56-tls-save-cfg">${ico("save", 12)} ${esc(t("v56TlsSaveCfg", "Save Domain & HTTPS Settings"))}</button>
      </div>

      <div style="display:flex;gap:6px;border-bottom:1px solid var(--border);padding-bottom:6px;margin-top:4px">
        <button type="button" class="btn xs ${curMode === "letsencrypt" ? "primary" : ""}" data-tls-tab="letsencrypt">${ico("shield", 12)} ${esc(t("v56TlsTabLe", "Let's Encrypt (Automatic)"))}</button>
        <button type="button" class="btn xs ${curMode === "custom" ? "primary" : ""}" data-tls-tab="custom">${ico("key", 12)} ${esc(t("v56TlsTabCustom", "Import Own SSL Keys"))}</button>
        <button type="button" class="btn xs ${curMode === "selfsigned" ? "primary" : ""}" data-tls-tab="selfsigned">${ico("lock", 12)} ${esc(t("v56TlsTabSelf", "Self-signed (LAN / IP only)"))}</button>
      </div>

      <div id="v56-tls-pane-self" style="display:${curMode === "selfsigned" ? "flex" : "none"};flex-direction:column;gap:10px">
        <p class="hint" style="margin:0">${esc(t("v56TlsSelfDesc", "For a server reached by IP address or a LAN-only name (no public DNS, no port 80 from the internet). Z9 Control Center makes its own certificate for every IP address of this host, its host name, host.local and the names below. Browsers show a one-time warning until you trust the certificate; RMM agents installed with the commands from this page trust it through a pin. It is renewed automatically, with the same key, 30 days before it expires."))}</p>
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
          <span class="hint" style="margin:0">${esc(t("v56TlsSelfNamesLbl", "Extra LAN names or IP addresses (optional, comma-separated)"))}</span>
          <input id="v56-tls-self-names" type="text" value="${esc((cfg.selfsigned_names || []).join(", "))}" placeholder="noc.lan, 10.0.0.5" />
        </label>
        <label class="check-row"><input type="checkbox" id="v56-tls-self-redirect" ${cfg.mode === "selfsigned" ? (cfg.redirect_http ? "checked" : "") : "checked"}/> ${esc(t("v56TlsSelfForce", "Force HTTPS for browsers (agents and installers keep working over HTTP)"))}</label>
        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
          <button type="button" class="btn xs primary" id="v56-tls-self-btn">${ico("lock", 12)} ${esc(cfg.mode === "selfsigned" ? t("v56TlsSelfRegen", "Update certificate") : t("v56TlsSelfBtn", "Create self-signed certificate & enable HTTPS"))}</button>
          <span id="v56-tls-self-msg" class="hint" style="margin:0"></span>
        </div>
        ${pins.spki_sha256 ? `<div class="hint" style="margin:0;font-size:11.5px;line-height:1.5">
          ${esc(t("v56TlsSelfPinHint", "Agents installed from the HTTPS address get this public-key pin automatically. Compare the certificate fingerprint when your browser asks:"))}
          <div style="font-family:monospace;font-size:10.5px;word-break:break-all">SHA-256: ${esc(cert.fingerprint_sha256 || "")}</div>
          <div style="font-family:monospace;font-size:10.5px;word-break:break-all">${esc(t("v56TlsSelfPinLbl", "Agent pin"))}: ${esc(pins.spki_sha256)}</div>
        </div>` : ""}
      </div>

      <div id="v56-tls-pane-le" style="display:${curMode === "letsencrypt" ? "flex" : "none"};flex-direction:column;gap:10px">
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px">
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span class="hint" style="margin:0">${esc(t("v56TlsAcmeEmail", "Contact e-mail for Let's Encrypt (optional)"))}</span>
            <input id="v56-tls-email" type="email" value="${esc(cfg.acme_email || "")}" placeholder="admin@example.com" />
          </label>
          <div style="display:flex;flex-direction:column;gap:6px;justify-content:center">
            <label class="check-row"><input type="checkbox" id="v56-tls-autorenew" ${cfg.auto_renew !== false ? "checked" : ""}/> ${esc(t("v56TlsAutoRenew", "Auto-renew when < 30 days left"))}</label>
            <label class="check-row"><input type="checkbox" id="v56-tls-staging" ${cfg.acme_staging ? "checked" : ""}/> ${esc(t("v56TlsStaging", "Use Let's Encrypt Staging (test without rate limits)"))}</label>
          </div>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
          <button type="button" class="btn xs" id="v56-tls-preflight">${ico("activity", 12)} ${esc(t("v56TlsPreflightBtn", "Run DNS & Port Check"))}</button>
          <button type="button" class="btn xs primary" id="v56-tls-issue">${ico("lock", 12)} ${esc(t("v56TlsIssueBtn", "Issue / Renew Let's Encrypt Certificate"))}</button>
          <span id="v56-tls-le-msg" class="hint" style="margin:0">${cfg.last_acme_error ? `<span style="color:var(--danger,#ef4444)">${esc(cfg.last_acme_error)}</span>` : ""}</span>
        </div>
        <div id="v56-tls-preflight-out" style="display:none;flex-direction:column;gap:6px;padding:10px;border-radius:8px;border:1px solid var(--border);background:var(--panel2);font-size:12px"></div>
      </div>

      <div id="v56-tls-pane-custom" style="display:${curMode === "custom" ? "flex" : "none"};flex-direction:column;gap:10px">
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px">
          <div style="display:flex;flex-direction:column;gap:4px">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <span class="hint" style="margin:0">${esc(t("v56TlsCertPemLbl", "Certificate / Fullchain PEM"))}</span>
              <input type="file" id="v56-tls-cert-file" accept=".pem,.crt,.cer" style="font-size:11px;max-width:170px" />
            </div>
            <textarea id="v56-tls-cert-pem" rows="5" placeholder="-----BEGIN CERTIFICATE-----&#10;...&#10;-----END CERTIFICATE-----" style="font-family:monospace;font-size:11px"></textarea>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <span class="hint" style="margin:0">${esc(t("v56TlsKeyPemLbl", "Private Key PEM"))}</span>
              <input type="file" id="v56-tls-key-file" accept=".key,.pem" style="font-size:11px;max-width:170px" />
            </div>
            <textarea id="v56-tls-key-pem" rows="5" placeholder="-----BEGIN PRIVATE KEY-----&#10;...&#10;-----END PRIVATE KEY-----" style="font-family:monospace;font-size:11px"></textarea>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px">
          <div style="display:flex;flex-direction:column;gap:4px">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <span class="hint" style="margin:0">${esc(t("v56TlsChainPemLbl", "Intermediate CA Chain PEM (optional)"))}</span>
              <input type="file" id="v56-tls-chain-file" accept=".pem,.crt,.cer" style="font-size:11px;max-width:170px" />
            </div>
            <textarea id="v56-tls-chain-pem" rows="3" placeholder="-----BEGIN CERTIFICATE----- (optional intermediate)" style="font-family:monospace;font-size:11px"></textarea>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;justify-content:flex-end">
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span class="hint" style="margin:0">${esc(t("v56TlsPassphraseLbl", "Private Key Passphrase (optional)"))}</span>
              <input id="v56-tls-passphrase" type="password" placeholder="${esc(t("v56TlsPassphrasePh", "Leave blank if unencrypted"))}" />
            </label>
            <div style="display:flex;gap:8px;align-items:center">
              <button type="button" class="btn xs primary" id="v56-tls-import-btn">${ico("upload", 12)} ${esc(t("v56TlsImportBtn", "Validate & Import Certificate"))}</button>
              <span id="v56-tls-import-msg" class="hint" style="margin:0"></span>
            </div>
          </div>
        </div>
      </div>

      <details style="margin-top:4px;border:1px solid var(--border);border-radius:10px;padding:8px 12px;background:var(--panel2)">
        <summary style="cursor:pointer;font-weight:600;font-size:12.5px;display:flex;align-items:center;gap:6px">${ico("info", 14)} ${esc(t("v56TlsGuideTitle", "Setup & Port-Opening Guide (Let's Encrypt, Router NAT, Docker & Firewall)"))}</summary>
        <div style="margin-top:10px;display:flex;flex-direction:column;gap:8px;font-size:12px;line-height:1.5">
          <div><strong>1. ${esc(t("v56TlsGuideStep1", "DNS Record"))}:</strong> ${esc(t("v56TlsGuideStep1Desc", "Create a DNS A (IPv4) or AAAA (IPv6) record for your domain (e.g. noc.example.com) pointing to your public IP address. Private .local/.lan names cannot use Let's Encrypt."))}</div>
          <div><strong>2. ${esc(t("v56TlsGuideStep2", "Router / NAT Port Forwarding"))}:</strong> ${esc(t("v56TlsGuideStep2Desc", "Let's Encrypt HTTP-01 validation always connects to external TCP port 80 on your public IP:"))}
            <ul style="margin:4px 0 0 18px;padding:0">
              <li><code>TCP 80 (External) → Z9 Control Center Host:${esc(httpPort)}</code> — ${esc(t("v56TlsGuidePort80", "Required for Let's Encrypt /.well-known/acme-challenge/ validation & automatic 60-day renewal."))}</li>
              <li><code>TCP 443 (External) → Z9 Control Center Host:${esc(httpsPort)}</code> — ${esc(t("v56TlsGuidePort443", "Required for clean https://your-domain/ browser access without a port number."))}</li>
            </ul>
          </div>
          <div><strong>3. ${esc(t("v56TlsGuideStep3", "Docker / Firewall"))}:</strong>
            <div style="font-family:monospace;font-size:11px;padding:6px 8px;border-radius:6px;background:var(--panel);border:1px solid var(--border);margin-top:4px">
              docker run -p 80:${esc(httpPort)} -p 443:${esc(httpsPort)} -v lannoc_data:/data ghcr.io/stsfin/lannoc:latest<br/>
              # Linux UFW: sudo ufw allow 80/tcp &amp;&amp; sudo ufw allow 443/tcp
            </div>
          </div>
          <div><strong>4. ${esc(t("v56TlsGuideStep4", "Behind a Reverse Proxy (Nginx / Caddy / Traefik)"))}:</strong> ${esc(t("v56TlsGuideStep4Desc", "If a reverse proxy already owns ports 80/443, either let the proxy handle TLS or forward /.well-known/acme-challenge/ to Z9 Control Center's HTTP port."))}</div>
          <div><strong>5. ${esc(t("v56TlsGuideStep5", "Rate-Limit Tip"))}:</strong> ${esc(t("v56TlsGuideStep5Desc", "Enable 'Let's Encrypt Staging' first and click 'Run DNS & Port Check' to verify port 80 forwarding before issuing a Production certificate."))}</div>
        </div>
      </details>
    `;

    // Tab switcher
    card.querySelectorAll("[data-tls-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-tls-tab");
        card.querySelectorAll("[data-tls-tab]").forEach((b) => b.classList.toggle("primary", b === btn));
        const lePane = card.querySelector("#v56-tls-pane-le");
        const cuPane = card.querySelector("#v56-tls-pane-custom");
        if (lePane) lePane.style.display = mode === "letsencrypt" ? "flex" : "none";
        if (cuPane) cuPane.style.display = mode === "custom" ? "flex" : "none";
        const ssPane = card.querySelector("#v56-tls-pane-self");
        if (ssPane) ssPane.style.display = mode === "selfsigned" ? "flex" : "none";
      });
    });

    // A saved certificate is no HTTPS yet: another program may hold the port.
    const httpsToast = (r, done) => (r.listener_error
      ? showToast(t("v89TlsListen", "Saved, but HTTPS did not start: {detail}").replace("{detail}", r.listener_error), "err")
      : showToast(done));

    // The server refuses first when agents would be cut off, and says why. null: the user left it.
    const postUnlessCutOff = async (url, body) => {
      const send = (extra) => fetchJson(url, { method: "POST", headers: adminHeaders(), body: JSON.stringify({ ...body, ...extra }) });
      try {
        return await send({});
      } catch (e) {
        if (!["tlsAgentsImport", "tlsAgentsSelf", "tlsKeyLost"].includes(e.key)) throw e;
        return (await uiConfirm(e.message)) ? send({ sure: true }) : null;
      }
    };

    card.querySelector("#v56-tls-self-btn")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      const msg = card.querySelector("#v56-tls-self-msg");
      btn.disabled = true;
      if (msg) msg.textContent = t("v56TlsSelfWorking", "Creating certificate…");
      try {
        const names = String(card.querySelector("#v56-tls-self-names")?.value || "").split(/[\s,;]+/).filter(Boolean);
        const r = await postUnlessCutOff("/api/tls/self-signed", { names, enable_https: true, redirect_http: !!card.querySelector("#v56-tls-self-redirect")?.checked });
        if (!r) {
          if (msg) msg.textContent = "";
          btn.disabled = false;
          return;
        }
        httpsToast(r, t("v56TlsSelfDone", "Self-signed certificate created. HTTPS is on: {url}").replace("{url}", r.https_url || ""));
        renderTlsSettingsCard();
      } catch (e) {
        if (msg) msg.textContent = "";
        btn.disabled = false;
        showToast(e.message, "err");
      }
    });

    // File readers for custom PEM upload
    const wireFile = (fileId, textId) => {
      card.querySelector(fileId)?.addEventListener("change", (ev) => {
        const f = ev.target.files?.[0];
        if (!f) return;
        const reader = new FileReader();
        reader.onload = () => {
          const ta = card.querySelector(textId);
          if (ta) ta.value = String(reader.result || "");
        };
        reader.readAsText(f);
      });
    };
    wireFile("#v56-tls-cert-file", "#v56-tls-cert-pem");
    wireFile("#v56-tls-key-file", "#v56-tls-key-pem");
    wireFile("#v56-tls-chain-file", "#v56-tls-chain-pem");

    // Save Domain & HTTPS Config
    card.querySelector("#v56-tls-save-cfg")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/tls/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            domain: card.querySelector("#v56-tls-domain")?.value || "",
            san_domains: card.querySelector("#v56-tls-sans")?.value || "",
            https_port: Number(card.querySelector("#v56-tls-port")?.value || 8443),
            https_enabled: Boolean(card.querySelector("#v56-tls-enabled")?.checked),
            redirect_http: Boolean(card.querySelector("#v56-tls-redirect")?.checked),
            acme_email: card.querySelector("#v56-tls-email")?.value || "",
            auto_renew: Boolean(card.querySelector("#v56-tls-autorenew")?.checked),
            acme_staging: Boolean(card.querySelector("#v56-tls-staging")?.checked),
          }),
        });
        httpsToast(r, t("v56TlsSavedToast", "Domain & HTTPS settings saved."));
        renderTlsSettingsCard();
      } catch (e) {
        showToast(e.message, "err");
      }
    });

    // Run DNS & Port Check
    card.querySelector("#v56-tls-preflight")?.addEventListener("click", async () => {
      const out = card.querySelector("#v56-tls-preflight-out");
      if (out) { out.style.display = "flex"; out.innerHTML = `<span class="hint">${esc(t("v24Loading", "Loading…"))}</span>`; }
      try {
        const res = await fetchJson("/api/tls/preflight", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            domain: card.querySelector("#v56-tls-domain")?.value || "",
            https_port: Number(card.querySelector("#v56-tls-port")?.value || 8443),
          }),
        });
        if (out) {
          out.innerHTML = (res.checks || []).map((c) => {
            const cls = !c.ok ? "err" : (c.warn ? "warn" : "ok");
            const label = { domain: t("v56TlsDomainLbl", "Primary Hostname / Domain"), dns: t("v56TlsGuideStep1", "DNS Record"), port80: "TCP 80", https_port: t("v56TlsPortLbl", "HTTPS Port") }[c.id] || c.id;
            const detail = c.detail_key ? String(t(c.detail_key, c.detail)).replace(/\{(\w+)\}/g, (m, k) => (k in (c.detail_params || {}) ? String(c.detail_params[k]) : m)) : c.detail;
            return `<div style="display:flex;gap:8px;align-items:flex-start"><span class="v24-pill ${cls}" style="font-size:10.5px;flex-shrink:0">${!c.ok ? ico("x", 11) : (c.warn ? "!" : ico("check", 11))}</span><div><strong>${esc(label)}:</strong> ${esc(detail)}</div></div>`;
          }).join("");
        }
      } catch (e) {
        if (out) out.innerHTML = `<span style="color:var(--danger,#ef4444)">${esc(e.message)}</span>`;
      }
    });

    // Issue / Renew Let's Encrypt Certificate
    card.querySelector("#v56-tls-issue")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v56-tls-le-msg");
      const btn = card.querySelector("#v56-tls-issue");
      if (btn) btn.disabled = true;
      if (msg) msg.textContent = t("v56TlsIssuing", "Contacting Let's Encrypt ACME v2 & validating HTTP-01…");
      try {
        const r = await fetchJson("/api/tls/letsencrypt/issue", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            domain: card.querySelector("#v56-tls-domain")?.value || "",
            san_domains: card.querySelector("#v56-tls-sans")?.value || "",
            email: card.querySelector("#v56-tls-email")?.value || "",
            staging: Boolean(card.querySelector("#v56-tls-staging")?.checked),
          }),
        });
        httpsToast(r, t("v56TlsIssuedToast", "Let's Encrypt certificate issued & HTTPS activated!"));
        renderTlsSettingsCard();
      } catch (e) {
        if (msg) msg.innerHTML = `<span style="color:var(--danger,#ef4444)">${esc(e.message)}</span>`;
        showToast(e.message, "err");
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    // Import Custom SSL Cert & Key
    card.querySelector("#v56-tls-import-btn")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v56-tls-import-msg");
      try {
        const r = await postUnlessCutOff("/api/tls/import", {
          cert_pem: card.querySelector("#v56-tls-cert-pem")?.value || "",
          key_pem: card.querySelector("#v56-tls-key-pem")?.value || "",
          chain_pem: card.querySelector("#v56-tls-chain-pem")?.value || "",
          passphrase: card.querySelector("#v56-tls-passphrase")?.value || "",
          enable_https: true,
        });
        if (!r) return;
        httpsToast(r, t("v56TlsImportedToast", "Custom SSL certificate validated, imported & HTTPS activated!"));
        renderTlsSettingsCard();
      } catch (e) {
        if (msg) msg.innerHTML = `<span style="color:var(--danger,#ef4444)">${esc(e.message)}</span>`;
        showToast(e.message, "err");
      }
    });

    // Remove Certificate
    card.querySelector("#v56-tls-clear")?.addEventListener("click", async () => {
      if (!(await uiConfirm(t("v89TlsRemoveAsk", "Remove the certificate and turn HTTPS off? Browsers and agents that use the HTTPS address lose their connection.")))) return;
      try {
        await fetchJson("/api/tls/clear", { method: "POST", headers: adminHeaders(), body: "{}" });
        showToast(t("v56TlsClearedToast", "SSL certificate removed and HTTPS listener stopped."));
        renderTlsSettingsCard();
      } catch (e) {
        showToast(e.message, "err");
      }
    });
  }

  // ── 9. Phase 14.2: Native Rust RMM Agents, Zero-Trust Enrollment & Signed Scripting ──
  async function renderRustRmmCard() {
    const grid = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!grid) return;
    let card = document.getElementById("settings-v56-rmm-agent-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v56-rmm-agent-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "rmm";
      card.dataset.settingsCat = "rmm";
      grid.appendChild(card);
    }

    let listData = { agents: [] };
    try {
      listData = await fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() });
    } catch (e) {
      card.innerHTML = `<div class="settings-card-head"><h3 style="margin:0;display:inline-flex;align-items:center">${ico("shield", 16)}${esc(t("v56RmmTitle", "Native Rust RMM Agents & Signed Scripting"))}</h3></div><p class="hint" style="margin:0;color:var(--danger,#ef4444)">${esc(e.message)}</p>`;
      return;
    }

    const agents = listData.agents || [];
    const autoUpd = listData.auto_update || {};
    window._rmmAutoUpdatePolicy = autoUpd;
    const onlineCount = agents.filter((a) => a.online).length;

    card.innerHTML = `
      <div class="settings-card-head" style="flex-wrap:wrap;gap:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center">${ico("shield", 16)}${esc(t("v56RmmSettingsTitle", "RMM Agent Settings & Auto-Update Policy"))}</h3>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <label class="check-row" style="font-size:12px"><input type="checkbox" id="v56-rmm-tab-en" ${isRmmTabEnabled(agents.length) ? "checked" : ""} /> ${esc(t("v56RmmEnableTab", "Enable RMM Tab"))}</label>
          <span class="v24-pill ${onlineCount > 0 ? "ok" : ""}" style="font-size:11px">${esc(t("v56RmmNOnline", "{n}/{total} online").replace("{n}", onlineCount).replace("{total}", agents.length))}</span>
          <button type="button" class="btn xs primary" id="v56-rmm-goto-deploy">${ico("key", 12)} ${esc(t("v58RmmGotoDeploy", "Deploy / Enroll Agent →"))}</button>
        </div>
      </div>
      <p class="hint" style="margin:0">${esc(t("v58RmmSetDesc", "Configure RMM tab visibility, signed SHA-256 agent auto-updates, Windows System Tray branding, and Windows Uninstall PIN tamper protection. Manage enrolled endpoints, scripts, and agent installer generation inside the RMM tab."))}</p>

      <div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:8px">
        <div style="font-weight:600;font-size:12.5px">${esc(t("v56RmmUpdHead", "Signed Agent Auto-Update Policy (SHA-256 Verified)"))}</div>
        <p class="hint" style="margin:0">${esc(t("v56RmmUpdDesc", "When enabled, outdated agents receive an HMAC-SHA256 signed update directive on check-in, verify the binary SHA-256 checksum before swapping, and restart cleanly via systemd / Windows Service."))}</p>
        <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center">
          <label class="check-row"><input type="checkbox" id="v56-rmm-upd-en" ${autoUpd.enabled !== false ? "checked" : ""} /> ${esc(t("v56RmmUpdEnable", "Enable Auto-Update"))}</label>
          <span class="v24-pill ok" style="font-size:11px">Latest: v${esc(autoUpd.target_version || (document.getElementById("app-version-badge")?.textContent || "").replace(/^v/i, "") || "5.7.1")}</span>
          <button type="button" class="btn xs primary" id="v56-rmm-upd-save">${ico("save", 12)} ${esc(t("v56RmmUpdSave", "Save Update Policy"))}</button>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;padding-top:6px;border-top:1px solid var(--border)">
          <label class="check-row"><input type="checkbox" id="v56-rmm-win-tray" ${autoUpd.win_show_tray_icon !== false ? "checked" : ""} /> ${esc(t("v56RmmWinTray", "Show Windows System Tray Icon (next to clock, synced to HKLM\\SOFTWARE\\LAN-NOC\\Agent)"))}</label>
          <input id="v56-rmm-win-ico" type="text" value="${esc(autoUpd.win_tray_icon_path || "C:\\Program Files\\LAN-NOC-Agent\\lannoc-agent.ico")}" placeholder="C:\\Program Files\\LAN-NOC-Agent\\lannoc-agent.ico" style="flex:1;min-width:240px;font-family:monospace;font-size:11.5px" />
        </div>
        <details id="v257-tray-designer" style="border:1px solid var(--border);border-radius:10px;padding:10px 12px;background:var(--panel)">
          <summary style="cursor:pointer;font-weight:600;font-size:12.5px;display:flex;align-items:center;justify-content:space-between;gap:6px;list-style:none">
            <span style="display:inline-flex;align-items:center;gap:6px">${ico("sliders", 14)} ${esc(t("v257TrayDesignerTitle", "White-Label Windows Tray Popup & Live Designer"))}</span>
            <span class="hint" style="margin:0;font-size:11px;font-weight:500">${esc(t("v62ClickExpand", "Click to expand"))} ▾</span>
          </summary>
          <div style="margin-top:10px;display:grid;grid-template-columns:minmax(260px,1.25fr) minmax(240px,0.95fr);gap:14px;align-items:start">
            <div style="display:flex;flex-direction:column;gap:8px;font-size:12px">
              <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
                <span style="font-weight:600">${esc(t("v257Palette", "Palette"))}:</span>
                <button type="button" class="btn xs v257-pal" data-pal="midnight">Midnight NOC</button>
                <button type="button" class="btn xs v257-pal" data-pal="arctic">Arctic Light</button>
                <button type="button" class="btn xs v257-pal" data-pal="emerald">Emerald MSP</button>
                <button type="button" class="btn xs v257-pal" data-pal="amber">Amber Ops</button>
              </div>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
                <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v257BrandName", "Brand / Company Title"))}</span><input id="v257-brand" type="text" maxlength="64" /></label>
                <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v257Subtitle", "Subtitle / Tagline"))}</span><input id="v257-sub" type="text" maxlength="96" /></label>
              </div>
              <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v257LogoUrl", "Logo URL (optional HTTPS or data:image)"))}</span><input id="v257-logo" type="text" placeholder="https://example.com/logo.png" /></label>
              <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center">
                <label style="display:inline-flex;align-items:center;gap:4px"><span>BG</span><input id="v257-bg" type="color" style="width:28px;height:24px;padding:0;border:none" /></label>
                <label style="display:inline-flex;align-items:center;gap:4px"><span>Card</span><input id="v257-card" type="color" style="width:28px;height:24px;padding:0;border:none" /></label>
                <label style="display:inline-flex;align-items:center;gap:4px"><span>Accent</span><input id="v257-acc" type="color" style="width:28px;height:24px;padding:0;border:none" /></label>
                <label style="display:inline-flex;align-items:center;gap:4px"><span>Text</span><input id="v257-txt" type="color" style="width:28px;height:24px;padding:0;border:none" /></label>
              </div>
              <div style="display:flex;flex-wrap:wrap;gap:10px">
                <label class="check-row"><input type="checkbox" id="v257-show-ip" /> ${esc(t("v257ShowCopyIp", "Copy Hostname & IP"))}</label>
                <label class="check-row"><input type="checkbox" id="v257-show-sup" /> ${esc(t("v257ShowSupport", "Request Remote Support"))}</label>
                <label class="check-row"><input type="checkbox" id="v257-show-net" /> ${esc(t("v257ShowNet", "Quick Network Check"))}</label>
                <label class="check-row"><input type="checkbox" id="v257-show-rb" /> ${esc(t("v257ShowReboot", "Reboot Snooze Banner"))}</label>
              </div>
              <div style="border-top:1px solid var(--border);padding-top:6px">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px">
                  <span style="font-weight:600">${esc(t("v257CustomLinks", "Custom Links (Support Portal, Intranet, Status Page)"))}</span>
                  <button type="button" class="btn xs" id="v257-add-link">+ ${esc(t("v257AddLink", "Add Link"))}</button>
                </div>
                <div id="v257-links-list" style="display:flex;flex-direction:column;gap:4px"></div>
              </div>
              <div style="display:flex;gap:8px;align-items:center">
                <button type="button" class="btn xs primary" id="v257-save-theme">${ico("save", 12)} ${esc(t("v257SaveTrayTheme", "Save Tray Theme"))}</button>
                <span class="hint" style="margin:0;font-size:11px">${esc(t("v257SyncHint", "Synced automatically to Windows endpoints on next check-in."))}</span>
              </div>
            </div>
            <div style="display:flex;flex-direction:column;gap:6px">
              <div class="hint" style="margin:0;font-size:11px;font-weight:600">${esc(t("v257LivePreview", "Live Windows Tray Popup Preview"))}</div>
              <div id="v257-preview" style="border-radius:12px;padding:14px;box-shadow:0 10px 28px rgba(0,0,0,.35);border:1px solid rgba(148,163,184,.25);min-height:220px"></div>
            </div>
          </div>
        </details>
        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding-top:6px;border-top:1px solid var(--border)">
          <span style="font-weight:600;font-size:12px">${esc(t("v56RmmWinPinLbl", "Windows Uninstall PIN (Tamper Protection)"))}</span>
          <span class="v24-pill ${autoUpd.win_uninstall_pin_set ? "ok" : ""}" style="font-size:10.5px">${autoUpd.win_uninstall_pin_set ? esc(t("v56RmmWinPinOn", "PIN Protected")) : esc(t("v56RmmWinPinOff", "Self-Removal Allowed"))}</span>
          <input id="v56-rmm-win-pin" type="password" placeholder="${esc(t("v56RmmWinPinKeepPh", "New PIN (leave empty to keep the current one)"))}" style="width:240px;font-size:11.5px" />
          ${autoUpd.win_uninstall_pin_set ? `<button type="button" class="btn xs" id="v56-rmm-win-pin-clr">${esc(t("v56RmmWinPinClr", "Clear PIN"))}</button>` : ""}
        </div>
        <div class="hint" style="margin:0;font-size:11px">${esc(t("v56RmmWinPinHint", "If set, users attempting to uninstall the Windows agent locally are prompted for this PIN (hashed with SHA-256 in HKLM\\SOFTWARE\\LAN-NOC\\Agent). Server-signed Delete & Uninstall always works without the PIN."))}</div>
        ${autoUpd.last_checked_at ? `<div class="hint" style="margin:0;font-size:11px">${esc(t("v56RmmUpdLast", "Last GitHub check"))}: ${esc(autoUpd.last_checked_at)}</div>` : ""}
      </div>

      <details style="border:1px solid var(--border);border-radius:10px;padding:8px 12px;background:var(--panel2)">
        <summary style="cursor:pointer;font-weight:600;font-size:12.5px;display:flex;align-items:center;justify-content:space-between;gap:6px;list-style:none"><span style="display:inline-flex;align-items:center;gap:6px">${ico("info", 14)} ${esc(t("v56RmmGuideTitle", "RMM Agent Install & Security Manual (Linux systemd, Windows Service / GPO & Auto-Update)"))}</span><span class="hint" style="margin:0;font-size:11px;font-weight:500">${esc(t("v62ClickExpand", "Click to expand"))} ▾</span></summary>
        <div style="margin-top:8px;display:flex;flex-direction:column;gap:6px;font-size:12px;line-height:1.5">
          <div><strong>1. ${esc(t("v56RmmGuideS1", "Zero Inbound Ports"))}:</strong> ${esc(t("v56RmmGuideS1D", "Agents connect outbound-only over HTTPS to Z9 Control Center. No firewall ports need to be opened on managed endpoints (no WinRM or SSH required after enrollment)."))}</div>
          <div><strong>2. ${esc(t("v56RmmGuideS2", "Linux (Debian/Ubuntu/Raspberry Pi)"))}:</strong> ${esc(t("v56RmmGuideS2D", "Run the generated 1-line curl | sudo bash command. It installs /usr/local/bin/lannoc-agent, stores credentials in /etc/lannoc-agent/config.json (0600 root:root), and enables lannoc-agent.service."))}</div>
          <div><strong>3. ${esc(t("v56RmmGuideS3", "Windows Server / Desktop / GPO"))}:</strong> ${esc(t("v56RmmGuideS3D", "Run the generated PowerShell installer as Administrator (or deploy LAN-NOC-Agent-Setup.exe /VERYSILENT /SERVER=... /TOKEN=... via GPO/Intune). Config ACLs are locked to SYSTEM & Administrators."))}</div>
          <div><strong>4. ${esc(t("v56RmmGuideS4", "Signed Remote Scripting & Auto-Updates"))}:</strong> ${esc(t("v56RmmGuideS4D", "Agents default to Read-Only Telemetry. Opt-in Remote Exec verifies per-agent HMAC-SHA256 signatures with a 60s anti-replay window; Auto-Updates verify SHA-256 binary checksums before atomic replacement."))}</div>
        </div>
      </details>
    `;

    card.querySelector("#v56-rmm-tab-en")?.addEventListener("change", (ev) => {
      setRmmTabEnabled(Boolean(ev.target.checked));
    });
    card.querySelector("#v56-rmm-goto-deploy")?.addEventListener("click", () => {
      setRmmTabEnabled(true);
      _rmmSub = "deploy";
      document.getElementById("tab-rmm")?.click();
    });

    card.querySelector("#v56-rmm-win-pin-clr")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v56/rmm-agent/update-policy", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ clear_win_uninstall_pin: true }),
        });
        showToast(t("v56RmmWinPinClearedToast", "Windows Uninstall PIN cleared — local self-removal is now allowed."));
        renderRustRmmCard();
      } catch (e) { showToast(e.message, "err"); }
    });

    // Phase 25.7: Interactive White-Label Windows Tray Designer
    const _v257Palettes = {
      midnight: { bg_color: "#0f172a", card_color: "#1e293b", accent_color: "#38bdf8", text_color: "#f8fafc" },
      arctic:   { bg_color: "#f8fafc", card_color: "#ffffff", accent_color: "#2563eb", text_color: "#0f172a" },
      emerald:  { bg_color: "#06201a", card_color: "#0b3329", accent_color: "#10b981", text_color: "#ecfdf5" },
      amber:    { bg_color: "#1c1409", card_color: "#2e2110", accent_color: "#f59e0b", text_color: "#fffbeb" },
    };
    const _v257Theme = Object.assign({
      brand_name: "Z9 Control Center IT Support",
      subtitle: "Managed Endpoint & Helpdesk",
      palette: "midnight",
      bg_color: "#0f172a", card_color: "#1e293b", accent_color: "#38bdf8", text_color: "#f8fafc",
      logo_url: "", show_copy_ip: true, show_support: true, show_netcheck: true, show_reboot_banner: true,
      custom_links: [],
    }, (autoUpd.win_tray_theme && typeof autoUpd.win_tray_theme === "object") ? autoUpd.win_tray_theme : {});
    _v257Theme.custom_links = Array.isArray(_v257Theme.custom_links) ? _v257Theme.custom_links.map((x) => ({ label: x.label || "", url: x.url || "" })) : [];

    const _v257SyncInputs = () => {
      const setV = (id, v) => { const el = card.querySelector(id); if (el) el.value = v || ""; };
      const setC = (id, v) => { const el = card.querySelector(id); if (el) el.checked = v !== false; };
      setV("#v257-brand", _v257Theme.brand_name);
      setV("#v257-sub", _v257Theme.subtitle);
      setV("#v257-logo", _v257Theme.logo_url);
      setV("#v257-bg", _v257Theme.bg_color);
      setV("#v257-card", _v257Theme.card_color);
      setV("#v257-acc", _v257Theme.accent_color);
      setV("#v257-txt", _v257Theme.text_color);
      setC("#v257-show-ip", _v257Theme.show_copy_ip);
      setC("#v257-show-sup", _v257Theme.show_support);
      setC("#v257-show-net", _v257Theme.show_netcheck);
      setC("#v257-show-rb", _v257Theme.show_reboot_banner);
    };
    const _v257RenderLinks = () => {
      const box = card.querySelector("#v257-links-list");
      if (!box) return;
      box.innerHTML = _v257Theme.custom_links.map((lk, i) => `
        <div style="display:flex;gap:4px;align-items:center">
          <input class="v257-lk-lbl" data-i="${i}" type="text" value="${esc(lk.label)}" placeholder="Support Portal" style="width:38%;font-size:11.5px" />
          <input class="v257-lk-url" data-i="${i}" type="text" value="${esc(lk.url)}" placeholder="https://support.example.com" style="flex:1;font-size:11.5px;font-family:monospace" />
          <button type="button" class="btn xs v257-lk-del" data-i="${i}">✕</button>
        </div>`).join("") || `<div class="hint" style="margin:0;font-size:11px">${esc(t("v257NoLinks", "No custom links added yet."))}</div>`;
      box.querySelectorAll(".v257-lk-lbl").forEach((el) => el.addEventListener("input", () => { _v257Theme.custom_links[Number(el.dataset.i)].label = el.value; _v257RenderPreview(); }));
      box.querySelectorAll(".v257-lk-url").forEach((el) => el.addEventListener("input", () => { _v257Theme.custom_links[Number(el.dataset.i)].url = el.value; _v257RenderPreview(); }));
      box.querySelectorAll(".v257-lk-del").forEach((el) => el.addEventListener("click", () => { _v257Theme.custom_links.splice(Number(el.dataset.i), 1); _v257RenderLinks(); _v257RenderPreview(); }));
    };
    const _v257RenderPreview = () => {
      const prev = card.querySelector("#v257-preview");
      if (!prev) return;
      prev.style.background = _v257Theme.bg_color;
      prev.style.color = _v257Theme.text_color;
      const btnStyle = `display:flex;align-items:center;justify-content:space-between;width:100%;padding:7px 10px;border-radius:7px;background:${esc(_v257Theme.card_color)};color:${esc(_v257Theme.text_color)};border:1px solid ${esc(_v257Theme.accent_color)}55;font-size:12px;margin-top:6px;text-align:left`;
      const logoHtml = _v257Theme.logo_url && /^(https?:\/\/|data:image\/)/i.test(_v257Theme.logo_url)
        ? `<img src="${esc(_v257Theme.logo_url)}" alt="" style="width:26px;height:26px;border-radius:6px;object-fit:contain;background:rgba(255,255,255,.08)" />`
        : `<span style="display:inline-flex;align-items:center;justify-content:center;width:26px;height:26px;border-radius:6px;background:${esc(_v257Theme.accent_color)}22;color:${esc(_v257Theme.accent_color)};font-weight:700;font-size:12px">●</span>`;
      const items = [];
      if (_v257Theme.show_copy_ip) items.push(`<div style="${btnStyle}"><span>Copy Hostname &amp; IP</span><span style="opacity:.65;font-size:10.5px">PC-01 · 192.168.50.10</span></div>`);
      if (_v257Theme.show_support) items.push(`<div style="${btnStyle}"><span>Request Remote Support...</span><span style="color:${esc(_v257Theme.accent_color)}">→</span></div>`);
      if (_v257Theme.show_netcheck) items.push(`<div style="${btnStyle}"><span>Quick Network Check</span><span style="color:#22c55e;font-size:10.5px">Online</span></div>`);
      for (const lk of _v257Theme.custom_links) {
        if ((lk.label || "").trim()) items.push(`<div style="${btnStyle}"><span>${esc(lk.label)}</span><span style="color:${esc(_v257Theme.accent_color)};font-size:11px">↗</span></div>`);
      }
      const rbHtml = _v257Theme.show_reboot_banner
        ? `<div style="margin-top:8px;padding:7px 9px;border-radius:7px;background:${esc(_v257Theme.accent_color)}1c;border:1px solid ${esc(_v257Theme.accent_color)}66;font-size:11px"><strong>Restart required</strong> · Updates installed <span style="float:right;opacity:.85">Snooze 1h / 4h</span></div>`
        : "";
      prev.innerHTML = `
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px">
          ${logoHtml}
          <div style="min-width:0">
            <div style="font-weight:700;font-size:13px;color:${esc(_v257Theme.accent_color)};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(_v257Theme.brand_name || "Z9 Control Center IT Support")}</div>
            <div style="font-size:11px;opacity:.78;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(_v257Theme.subtitle || "")}</div>
          </div>
        </div>
        ${items.join("")}
        ${rbHtml}`;
    };
    _v257SyncInputs();
    _v257RenderLinks();
    _v257RenderPreview();
    card.querySelectorAll(".v257-pal").forEach((b) => b.addEventListener("click", () => {
      const p = _v257Palettes[b.dataset.pal];
      if (!p) return;
      _v257Theme.palette = b.dataset.pal;
      Object.assign(_v257Theme, p);
      _v257SyncInputs();
      _v257RenderPreview();
    }));
    [["#v257-brand", "brand_name"], ["#v257-sub", "subtitle"], ["#v257-logo", "logo_url"], ["#v257-bg", "bg_color"], ["#v257-card", "card_color"], ["#v257-acc", "accent_color"], ["#v257-txt", "text_color"]].forEach(([sel, key]) => {
      card.querySelector(sel)?.addEventListener("input", (ev) => {
        _v257Theme[key] = ev.target.value;
        if (key.endsWith("_color")) _v257Theme.palette = "custom";
        _v257RenderPreview();
      });
    });
    [["#v257-show-ip", "show_copy_ip"], ["#v257-show-sup", "show_support"], ["#v257-show-net", "show_netcheck"], ["#v257-show-rb", "show_reboot_banner"]].forEach(([sel, key]) => {
      card.querySelector(sel)?.addEventListener("change", (ev) => {
        _v257Theme[key] = Boolean(ev.target.checked);
        _v257RenderPreview();
      });
    });
    card.querySelector("#v257-add-link")?.addEventListener("click", () => {
      if (_v257Theme.custom_links.length >= 8) return;
      _v257Theme.custom_links.push({ label: "", url: "https://" });
      _v257RenderLinks();
      _v257RenderPreview();
    });
    card.querySelector("#v257-save-theme")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v56/rmm-agent/update-policy", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ win_tray_theme: _v257Theme }),
        });
        showToast(t("v257TraySavedToast", "White-label Windows tray theme saved and queued for endpoint sync."));
      } catch (e) { showToast(e.message, "err"); }
    });

    card.querySelector("#v56-rmm-upd-save")?.addEventListener("click", async () => {
      try {
        const en = Boolean(card.querySelector("#v56-rmm-upd-en")?.checked);
        await fetchJson("/api/v56/rmm-agent/update-policy", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({
            enabled: en,
            win_show_tray_icon: Boolean(card.querySelector("#v56-rmm-win-tray")?.checked),
            win_tray_icon_path: card.querySelector("#v56-rmm-win-ico")?.value || "",
            win_uninstall_pin: card.querySelector("#v56-rmm-win-pin")?.value || "",
            win_tray_theme: _v257Theme,
          }),
        });
        if (en) {
          await fetchJson("/api/v56/rmm-agent/update-check-github", { method: "POST", headers: rmmHeaders(), body: "{}" }).catch(() => {});
        }
        showToast(t("v56RmmUpdSavedToast", "RMM Agent Auto-Update policy saved."));
        renderRustRmmCard();
      } catch (e) { showToast(e.message, "err"); }
    });
  }

  // ── 10. Phase 15.2: Dynamic Language String Editor & Custom .lanmap Export/Import ──
  async function renderLangEditorCard() {
    const grid = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!grid || !window.LanMapI18n?.TRANSLATIONS) return;
    let card = document.getElementById("settings-v56-lang-editor-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v56-lang-editor-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "customization";
      card.dataset.settingsCat = "customization";
      grid.appendChild(card);
    }

    let allOv = window.LanMapI18n.getOverrides?.() || {};
    try {
      const res = await fetchJson("/api/v56/i18n-overrides", { headers: adminHeaders() });
      if (res.ok && res.overrides) {
        allOv = res.overrides;
        window.LanMapI18n.setOverrides?.(allOv);
      }
    } catch (_) {}

    const langs = (window.LanMapI18n.AVAILABLE_LANGS || Object.keys(window.LanMapI18n.TRANSLATIONS || {})).slice().sort();
    let selLang = card.dataset.selLang || window.LanMapI18n.getLang?.() || "en";
    if (!langs.includes(selLang)) selLang = langs[0] || "en";
    if (window.LanMapI18n.loadLangPack && !window.LanMapI18n.TRANSLATIONS[selLang]) {
      await window.LanMapI18n.loadLangPack(selLang);
    }
    let query = card.dataset.query || "";
    let onlyOv = card.dataset.onlyOv === "1";

    const renderBody = () => {
      const enUi = (window.LanMapI18n.TRANSLATIONS.en && window.LanMapI18n.TRANSLATIONS.en.ui) || {};
      const langUi = (window.LanMapI18n.TRANSLATIONS[selLang] && window.LanMapI18n.TRANSLATIONS[selLang].ui) || enUi;
      const curOv = allOv[selLang] || {};
      const ovCount = Object.keys(curOv).length;
      const q = query.trim().toLowerCase();

      const allKeys = Object.keys(enUi);
      const matched = allKeys.filter((k) => {
        const hasOv = Boolean(curOv[`ui.${k}`] || curOv[k]);
        if (onlyOv && !hasOv) return false;
        if (!q) return true;
        const baseVal = String(langUi[k] || enUi[k] || "").toLowerCase();
        const ovVal = String(curOv[`ui.${k}`] || curOv[k] || "").toLowerCase();
        return k.toLowerCase().includes(q) || baseVal.includes(q) || ovVal.includes(q);
      });

      const shown = matched.slice(0, 40);
      const rowsHtml = shown.length
        ? shown.map((k) => {
            const defVal = String(langUi[k] || enUi[k] || "");
            const ovVal = curOv[`ui.${k}`] || curOv[k] || "";
            const isOv = Boolean(ovVal);
            return `<div style="display:grid;grid-template-columns:minmax(130px,180px) minmax(0,1fr) auto;gap:8px;align-items:center;padding:6px 8px;border:1px solid ${isOv ? "var(--accent,#38bdf8)" : "var(--border)"};border-radius:8px;background:var(--panel2);font-size:12px">
              <div style="overflow:hidden;text-overflow:ellipsis">
                <code style="font-size:11px">${esc(k)}</code>
                <div class="hint" style="margin:2px 0 0;font-size:10.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(defVal)}">${esc(defVal)}</div>
              </div>
              <input type="text" class="v56-le-inp" data-key="${esc(k)}" value="${esc(isOv ? ovVal : defVal)}" style="min-width:0;width:100%" />
              <button type="button" class="btn xs v56-le-rst" data-key="${esc(k)}" title="${esc(t("v56LeResetBtn", "Reset to default"))}" ${isOv ? "" : "disabled"}>↺</button>
            </div>`;
          }).join("")
        : `<div class="hint" style="padding:10px;border:1px dashed var(--border);border-radius:8px">${esc(t("v56LeNoMatch", "No matching UI strings found."))}</div>`;

      card.innerHTML = `
        <div class="settings-card-head" style="flex-wrap:wrap;gap:8px">
          <h3 style="margin:0;display:inline-flex;align-items:center">${ico("globe", 16)}${esc(t("v56LeTitle", "Dynamic Language String Editor (Custom Translations)"))}</h3>
          <span class="v24-pill ${ovCount > 0 ? "ok" : ""}" style="font-size:11px">${ovCount} ${esc(t("v56LeOverridesWord", "override(s)"))}</span>
        </div>
        <p class="hint" style="margin:0">${esc(t("v56LeDesc", "Search any UI key or phrase in the selected language, customize wording inline without modifying core files, persist overrides in settings.json, and export/import custom .lanmap language files."))}</p>

        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
          <select id="v56-le-lang" style="width:95px">
            ${langs.map((lc) => `<option value="${esc(lc)}" ${lc === selLang ? "selected" : ""}>${esc(lc.toUpperCase())}</option>`).join("")}
          </select>
          <input id="v56-le-search" type="search" value="${esc(query)}" placeholder="${esc(t("v56LeSearchPh", "Search key or phrase (e.g. Offline, Wallboard, v56)..."))}" style="flex:1;min-width:190px" />
          <label class="check-row"><input type="checkbox" id="v56-le-only" ${onlyOv ? "checked" : ""} /> ${esc(t("v56LeOnlyOv", "Overrides only"))}</label>
        </div>

        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
          <button type="button" class="btn xs primary" id="v56-le-save">${ico("save", 12)} ${esc(t("v56LeSaveBtn", "Save Overrides"))}</button>
          <button type="button" class="btn xs" id="v56-le-export">${ico("download", 12)} ${esc(t("v56LeExportBtn", "Export .lanmap File"))}</button>
          <label class="btn xs" style="cursor:pointer;display:inline-flex;align-items:center;gap:4px">
            ${ico("upload", 12)} ${esc(t("v56LeImportBtn", "Import .lanmap File"))}
            <input type="file" id="v56-le-import" accept=".lanmap,.json" style="display:none" />
          </label>
          <span class="hint" style="margin:0;margin-left:auto">${esc(t("v56LeShowing", "Showing"))} ${shown.length} / ${matched.length}</span>
        </div>

        <div style="display:flex;flex-direction:column;gap:6px;max-height:360px;overflow-y:auto;padding-right:2px">
          ${rowsHtml}
        </div>
      `;

      card.querySelector("#v56-le-lang")?.addEventListener("change", async (ev) => {
        selLang = ev.target.value;
        card.dataset.selLang = selLang;
        if (window.LanMapI18n.loadLangPack && !window.LanMapI18n.TRANSLATIONS[selLang]) {
          await window.LanMapI18n.loadLangPack(selLang);
        }
        renderBody();
      });
      card.querySelector("#v56-le-search")?.addEventListener("input", (ev) => {
        query = ev.target.value;
        card.dataset.query = query;
        renderBody();
        const inp = card.querySelector("#v56-le-search");
        if (inp) { inp.focus(); inp.setSelectionRange(query.length, query.length); }
      });
      card.querySelector("#v56-le-only")?.addEventListener("change", (ev) => {
        onlyOv = Boolean(ev.target.checked);
        card.dataset.onlyOv = onlyOv ? "1" : "0";
        renderBody();
      });

      card.querySelectorAll(".v56-le-rst").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const k = btn.getAttribute("data-key");
          try {
            const res = await fetchJson("/api/v56/i18n-overrides", {
              method: "POST",
              headers: adminHeaders(),
              body: JSON.stringify({ lang: selLang, merge: true, overrides: { [`ui.${k}`]: "", [k]: "" } }),
            });
            allOv = res.overrides || {};
            window.LanMapI18n.setOverrides?.(allOv);
            window.LanMapI18n.apply?.();
            showToast(t("v56LeResetToast", "String reset to built-in default."));
            renderBody();
          } catch (e) { showToast(e.message, "err"); }
        });
      });

      card.querySelector("#v56-le-save")?.addEventListener("click", async () => {
        const delta = {};
        card.querySelectorAll(".v56-le-inp").forEach((inp) => {
          const k = inp.getAttribute("data-key");
          const defVal = String(langUi[k] || enUi[k] || "");
          const val = String(inp.value || "").trim();
          if (val && val !== defVal) delta[`ui.${k}`] = val;
          else if (curOv[`ui.${k}`] || curOv[k]) { delta[`ui.${k}`] = ""; delta[k] = ""; }
        });
        try {
          const res = await fetchJson("/api/v56/i18n-overrides", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ lang: selLang, merge: true, overrides: delta }),
          });
          allOv = res.overrides || {};
          window.LanMapI18n.setOverrides?.(allOv);
          window.LanMapI18n.apply?.();
          showToast(t("v56LeSavedToast", "Custom language overrides saved & applied!"));
          renderBody();
        } catch (e) { showToast(e.message, "err"); }
      });

      card.querySelector("#v56-le-export")?.addEventListener("click", () => {
        const pack = {
          format: "lannoc-lang-v1",
          lang: selLang,
          exportedAt: new Date().toISOString(),
          overrides: allOv[selLang] || {},
        };
        const blob = new Blob([JSON.stringify(pack, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `lannoc-lang-${selLang}.lanmap`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1500);
      });

      card.querySelector("#v56-le-import")?.addEventListener("change", (ev) => {
        const f = ev.target.files?.[0];
        if (!f) return;
        const reader = new FileReader();
        reader.onload = async () => {
          try {
            let parsed = {};
            try { parsed = JSON.parse(String(reader.result || "{}")) || {}; } catch (_) {}
            const targetLang = String(parsed.lang || selLang).toLowerCase();
            const ovObj = parsed.overrides;
            const readable = ovObj && typeof ovObj === "object" && Object.keys(ovObj).length && Object.values(ovObj).every((v) => typeof v === "string");
            if (!readable || !langs.includes(targetLang)) throw new Error(t("v89LangFile", "This is not a language file of Z9 Control Center."));
            const res = await fetchJson("/api/v56/i18n-overrides", {
              method: "POST",
              headers: adminHeaders(),
              body: JSON.stringify({ lang: targetLang, merge: true, overrides: ovObj }),
            });
            allOv = res.overrides || {};
            selLang = targetLang;
            card.dataset.selLang = selLang;
            window.LanMapI18n.setOverrides?.(allOv);
            window.LanMapI18n.apply?.();
            showToast(t("v56LeImportedToast", "Custom .lanmap language file imported & applied!"));
            renderBody();
          } catch (e) { showToast(e.message, "err"); }
        };
        reader.readAsText(f);
      });
    };

    renderBody();
  }

  // ── 11. Dedicated Top-Level RMM Tab (Next to Tools) + Device Inspector Quick-Actions ──
  const RMM_TAB_KEY = "lanmap_rmm_tab_v1";
  const RMM_SEEN_KEY = "lanmap_rmm_seen_agents_v1";
  let _rmmAgentsCache = [];
  let _rmmCmdsCache = [];
  let _rmmBulkSel = new Set();
  let _rmmBulkRolling = false;
  let _rmmRollingRunsCache = [];
  let _rmmHistPage = { agentId: "", page: 1 };
  // A diagnostics scan in progress: { agentId, cmdId, kind, stage }. Kept outside the DOM so re-renders keep it.
  let _rmmOpTrack = null;

  const opStageText = (stage) => stage === "running"
    ? t("v68OpRunning", "Running on the endpoint…")
    : t("v68OpWaiting", "Queued: waiting for the endpoint to pick it up…");

  async function trackRmmOp(agentId, cmdId, kind) {
    _rmmOpTrack = { agentId, cmdId, kind, stage: "queued" };
    renderRmmTabView(false);
    const until = Date.now() + 20 * 60 * 1000;
    while (_rmmOpTrack && _rmmOpTrack.cmdId === cmdId && Date.now() < until) {
      await new Promise((r) => setTimeout(r, 2500));
      let c = null;
      try {
        // A process list leaves the history once it has worked, so nothing found means done.
        c = (await fetchJson(`/api/v56/rmm-agent/commands/history?agent_id=${encodeURIComponent(agentId)}&cmd_id=${encodeURIComponent(cmdId)}`, { headers: rmmHeaders() })).command
          || { status: "completed", exit_code: 0 };
      } catch (_) { continue; }
      if (c.status === "queued" || c.status === "dispatched" || c.status === "running") {
        const stage = c.status === "queued" ? "queued" : "running";
        if (stage !== _rmmOpTrack.stage) {
          _rmmOpTrack.stage = stage;
          const el = document.getElementById("v68-op-stage");
          if (el) el.textContent = opStageText(stage);
        }
        continue;
      }
      _rmmOpTrack = null;
      if (c.status === "completed" && !c.exit_code) showToast(t("v68OpDone", "Scan finished: the results are shown below."));
      else showToast(t("v68OpFailed", "The scan did not finish ({s}). See the command history for details.").replace("{s}", c.status), "err");
      renderRmmTabView(false);
      return;
    }
    if (_rmmOpTrack && _rmmOpTrack.cmdId === cmdId) {
      _rmmOpTrack = null;
      showToast(t("v68OpNoAnswer", "No result from the endpoint yet. It may be offline; the command stays queued."), "err");
      renderRmmTabView(false);
    }
  }

  // Follows a command by toast: true when the endpoint did it. The page then shows the new data, unless refresh is false.
  async function followRmmToast(agentId, cmdId, done = "", refresh = true) {
    const { follow, failText } = window.LanNocEpTools;
    const res = await follow(agentId, cmdId);
    if (!res?.ok) { showToast(failText(res), "err"); return false; }
    showToast(done || t("v87Done", "Done."));
    if (refresh && _rmmSelId === agentId) await reloadRmmPage();
    return true;
  }

  // The same service under its long and short name ("nginx.service", "nginx").
  const svcKey = (name) => String(name || "").trim().toLowerCase().replace(/\.service$/, "");
  const svcStatusText = (s) => {
    const st = String(s || "").toLowerCase();
    return ({
      running: t("v2514Running", "Running"), active: t("v2514Running", "Running"), stopped: t("stoppedWord", "Stopped"), dead: t("stoppedWord", "Stopped"),
      inactive: t("stoppedWord", "Stopped"), failed: t("v87StFailed", "Failed"), exited: t("v90SvcExited", "Finished"), idle: t("v90SvcIdle", "Waits for its trigger"),
      missing: t("v90SvcMissing", "Not on this endpoint"), ready: t("v87BinReady", "Ready"), disabled: t("disabledLabel", "Disabled"),
      unknown: t("unknown", "Unknown"), "": "—",
    })[st] || st;
  };
  const svcStartupText = (s) => {
    const v = String(s || "").toLowerCase();
    return ({
      auto: t("v90SvcAuto", "Automatic"), automatic: t("v90SvcAuto", "Automatic"), enabled: t("v90SvcAuto", "Automatic"), manual: t("v47GwManual", "Manual"),
      disabled: t("disabledLabel", "Disabled"), static: t("v90SvcStatic", "Started by others"), "": "—",
    })[v] || v;
  };
  const taskTime = (ts) => (/^\d{4}-\d\d-\d\d/.test(ts || "") ? window.LanMapI18n?.formatTs?.(ts) || ts : ts || "—");
  const warnRejected = (res) => {
    const bad = res?.rejected || [];
    if (bad.length) showToast(t("v90SvcRejected", "Not service names, so they were left out: {names}").replace("{names}", bad.join(", ")), "err");
    return bad.length > 0;
  };
  const fimKindText = (ev) => ({ missing: t("v90FimMissing", "Deleted"), created: t("v90FimCreated", "New file") })[ev.kind] || t("v78FimStDrift", "Warning · Drift");
  const fimDiffText = (ev) => ev.diff || (ev.kind === "missing" ? t("v90SvcMissing", "Not on this endpoint") : t("v90FimNoDiff", "The content changed. What changed is not shown for this file."));
  let _rmmScriptsCache = [];
  let _rmmGroupsCache = [];
  let _rmmSchedsCache = [];
  let _rmmFlowsCache = [];
  let _rmmCustomersCache = [];
  let _rmmOnboardingCache = [];
  let _rmmCatalogCache = [];
  let _rmmProbesCache = [];
  let _rmmUserGroupsCache = [];
  let _rmmLogAlertsCache = [];
  let _rmmMyRoles = null;
  let _rmmActiveGroupId = (() => { try { return localStorage.getItem("lanmap_rmm_ugrp_v1") || "ugrp_admins"; } catch (_) { return "ugrp_admins"; } })();
  let _rmmStepUpToken = "";
  let _rmmStepUpExp = 0;
  // Somebody else signed in without a reload: the confirmation belongs to the one before.
  window.addEventListener("lanmap:signed-in", () => { _rmmStepUpToken = ""; _rmmStepUpExp = 0; });
  let _rmmCustFilter = "";
  let _rmmSub = "endpoints"; // "endpoints" | "groups" | "customers" | "rbac"

  function rmmHeaders(extra = {}) {
    const h = { ...adminHeaders(), "X-LanMap-Rmm-Group": _rmmActiveGroupId || "ugrp_admins", ...extra };
    if (_rmmStepUpToken && Date.now() < _rmmStepUpExp) h["X-LanMap-StepUp-Token"] = _rmmStepUpToken;
    return h;
  }

  function hasRmmPerm(perm) {
    if (_rmmActiveGroupId === "ugrp_none") return false;
    if (!_rmmActiveGroupId || _rmmActiveGroupId === "ugrp_admins") return true;
    const g = _rmmUserGroupsCache.find((x) => x.id === _rmmActiveGroupId);
    if (!g) return true;
    return Boolean((g.permissions || {})[perm]);
  }

  // Fresh SSO sign-in in a popup; the server hands the result to this window through a one-time ticket
  // (identity providers often cut the popup's link back to this window, so no postMessage).
  async function stepUpViaSso(actionLabel) {
    let start;
    const win = window.open("", "lannoc-stepup", "width=520,height=700");
    try {
      start = await fetchJson("/api/v56/rmm-agent/step-up/sso-start", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ group_id: _rmmActiveGroupId }) });
    } catch (e) { try { win?.close(); } catch (_) {} showToast(e.message, "err"); return false; }
    if (!win) { showToast(t("v68StepUpPopupBlocked", "The browser blocked the SSO window. Allow pop-ups for Z9 Control Center and try again."), "err"); return false; }
    win.location.href = start.url;
    showToast(t("v68StepUpSsoWaiting", "Sign in again in the SSO window to authorize {a}.").replace("{a}", actionLabel));
    const until = Date.now() + 5 * 60 * 1000;
    while (Date.now() < until) {
      await new Promise((r) => setTimeout(r, 1500));
      let r;
      try { r = await fetchJson(`/api/v56/rmm-agent/step-up/sso-result?ticket=${encodeURIComponent(start.ticket)}`, { headers: rmmHeaders() }); } catch (_) { continue; }
      if (r.pending) continue;
      const res = r.result || {};
      if (res.ok && res.step_up_token) {
        _rmmStepUpToken = res.step_up_token;
        _rmmStepUpExp = Date.now() + Math.max(30, Number(res.expires_in_sec || 300) - 5) * 1000;
        return true;
      }
      showToast(window.LanMapCore.serverText(res.error_key || "v68StepUpSsoFailed", res.error || "SSO verification failed.", res.error_params), "err");
      return false;
    }
    showToast(t("v68StepUpSsoTimeout", "No SSO sign-in within 5 minutes: the action was not authorized."), "err");
    return false;
  }

  // <option>s for a customer <select>: none, every customer, and the current one if it was deleted.
  const custOptions = (cur, curName = "") => `<option value="">${esc(t("v76CustNone", "— No customer —"))}</option>`
    + _rmmCustomersCache.map((c) => `<option value="${esc(c.id)}" ${c.id === cur ? "selected" : ""}>${esc(c.name)}</option>`).join("")
    + (cur && !_rmmCustomersCache.some((c) => c.id === cur) ? `<option value="${esc(cur)}" selected>${esc(curName || cur)}</option>` : "");
  const probeCustomer = (p) => (_rmmCustomersCache.find((c) => c.id === p.customerId)?.name || "");

  // A network probe's own page: what it reports, plus a site and notes that can be set here.
  function probePageHtml(p) {
    const ts = (v) => (v ? esc(window.LanMapI18n?.formatTs?.(v) || String(v)) : "—");
    const row = (lbl, val) => `<div style="display:flex;justify-content:space-between;gap:12px;padding:5px 0;border-bottom:1px solid var(--border)"><span class="hint" style="margin:0">${esc(lbl)}</span><span style="text-align:right">${val}</span></div>`;
    return `
      <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v76-probe-back">← ${esc(t("v74RmmBack", "All endpoints"))}</button>
      </div>
      <div class="settings-card ep-page" style="margin:0;gap:14px">
        <div class="ep-head">
          <div class="ep-osicon">${ico("cpu", 26)}</div>
          <div class="ep-id">
            <h2>
              ${esc(p.name || p.hostname || p.id)}
              <span class="v24-pill ${p.online ? "ok" : "warn"}" style="font-size:11px">${esc(p.online ? t("v56OnlineLbl", "Online") : t("v56OfflineLbl", "Offline"))}</span>
              <span class="badge" style="font-size:10px">${esc(t("v63ProbeOnlyBadge", "Probe Only"))}</span>
              ${p.agentVersion ? `<span class="badge" style="font-size:10px">${esc(/^v/i.test(p.agentVersion) ? p.agentVersion : `v${p.agentVersion}`)}</span>` : ""}
            </h2>
            <div class="hint" style="margin:4px 0 0">${esc(p.os || "—")} · <code>${esc(p.sourceIp || "—")}</code> · ${esc(t("v76ProbeRole", "network probe"))}</div>
            <div class="hint" style="margin:2px 0 0">${esc(t("v63ProbeOnlyDesc", "network discovery only (no RMM endpoint control)"))}</div>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px">
          <div class="ep-sec">
            <div class="ep-sec-h">${ico("info", 14)} ${esc(t("v76ProbeDetails", "Details"))}</div>
            ${row(t("v76ProbeSubnet", "Subnet"), `<code>${esc(p.subnet || "—")}</code>`)}
            ${row(t("v76ProbeHostsLbl", "Hosts found"), esc(String(p.hostCount || 0)))}
            ${row(t("v76ProbeOnlineHosts", "Hosts online"), esc(String(p.onlineCount || 0)))}
            ${row(t("v76ProbeOnMap", "Matched to map devices"), esc(String(p.matchedCount || 0)))}
            ${row(t("v76ProbeNotOnMap", "Not on the map yet"), esc(String(p.unmatchedCount || 0)))}
            ${row(t("v76ProbeScanTime", "Last scan took"), p.scanDurationMs ? esc(`${(p.scanDurationMs / 1000).toFixed(1)} s`) : "—")}
            ${row(t("v76ProbeEnrolled", "Enrolled"), ts(p.enrolledAt))}
            ${row(t("v56RmmColSeen", "Last seen"), ts(p.lastSeen))}
            ${row("ID", `<code>${esc(p.id)}</code>`)}
          </div>
          <div class="ep-sec">
            <div class="ep-sec-h">${ico("map", 14)} ${esc(t("v76ProbeCustSiteNotes", "Customer, site and notes"))}</div>
            <p class="hint" style="margin:0 0 8px;font-size:11.5px">${esc(t("v76ProbeSiteHint", "The site set here replaces the one the probe was installed with."))}</p>
            ${hasRmmPerm("rmm_agent_admin") ? `
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin-bottom:8px"><span>${esc(t("v75Customer", "Customer"))}</span><select id="v76-probe-cust">${custOptions(p.customerId || "")}</select></label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin-bottom:8px"><span>${esc(t("v75Site", "Site"))}</span><select id="v76-probe-site"></select></label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin-bottom:8px"><span>${esc(t("v76ProbeNotes", "Notes"))}</span><textarea id="v76-probe-notes" rows="5" maxlength="4000" placeholder="${esc(t("v76ProbeNotesPh", "e.g. where it is plugged in, who to call, what it watches"))}" style="resize:vertical">${esc(p.notes || "")}</textarea></label>
            <button type="button" class="btn primary" id="v76-probe-save" style="justify-self:start;align-self:flex-start;white-space:nowrap">${ico("save", 12)} ${esc(t("v76ProbeSave", "Save"))}</button>` : `
            ${row(t("v75Customer", "Customer"), esc(probeCustomer(p) || "—"))}
            ${row(t("v75Site", "Site"), esc(p.siteName || "—"))}
            <div style="white-space:pre-wrap;margin-top:8px">${esc(p.notes || "")}</div>`}
          </div>
        </div>
      </div>`;
  }

  // Mac endpoints: the native agent reports "macos", the Python agent "darwin".
  const isMacAgent = (a) => /mac|darwin/i.test(String(a?.os || ""));
  const openUpdateCount = (a) => {
    const t0 = a?.telemetry || {};
    const av = Array.isArray(t0.available_updates) ? t0.available_updates : [];
    if (av.length) {
      const blk = new Set(a?.blocked_updates || []);
      return av.filter((u) => !blk.has(u.id)).length;
    }
    return Number(t0.pending_updates || 0);
  };
  // Remote Desktop on a Mac needs an agent with the Mac helper (reports the "mac-rd" feature).
  const macRdReady = (a) => (a?.features || []).includes("mac-rd");

  // The map device an endpoint belongs to: linked node ID, else matching IP/source_ip, MAC, or hostname.
  function mapNodeForAgent(a) {
    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    if (!a || !nodes.length) return null;
    if (a.linked_topology_node_id) {
      const n = nodes.find((x) => String(x.id) === String(a.linked_topology_node_id));
      if (n) return n;
    }
    const candIps = [a.ip, a.source_ip].map((s) => String(s || "").trim().toLowerCase()).filter(Boolean);
    if (candIps.length) {
      const byIp = nodes.find((x) => (x.ips || []).some((ip) => candIps.includes(String(ip || "").trim().toLowerCase())));
      if (byIp) return byIp;
    }
    const mac = String(a.mac || "").trim().toLowerCase();
    if (mac) {
      const byMac = nodes.find((x) => String(x.mac || "").trim().toLowerCase() === mac);
      if (byMac) return byMac;
    }
    const host = String(a.hostname || "").trim().toLowerCase();
    if (host) {
      const byHost = nodes.find((x) => {
        const lbl = String(x.label || "").trim().toLowerCase();
        const dhcp = String(x.dhcpName || "").trim().toLowerCase();
        return (lbl && lbl === host) || (dhcp && dhcp === host);
      });
      if (byHost) return byHost;
    }
    return null;
  }
  // Site, building, room and floor: the endpoint's own value (set in RMM) wins, else the map device's.
  function agentLocation(a) {
    const own = (a && typeof a.location === "object" && a.location) || {};
    const node = mapNodeForAgent(a);
    const pick = (ownVal, nodeKey) => {
      const v = String(ownVal || "").trim();
      if (v) return { v, src: "rmm" };
      const m = node ? String(node[nodeKey] || "").trim() : "";
      return m ? { v: m, src: "map" } : { v: "", src: "" };
    };
    return { site: pick(a?.site, "site"), building: pick(own.building, "building"), room: pick(own.room, "room"), floor: pick(own.floor, "floor"), node };
  }
  const locText = (loc) => [loc.building.v, loc.room.v, loc.floor.v].filter(Boolean).join(" · ");

  // Passkey / YubiKey step-up: the server checks the signature against the key registered in Settings -> Security.
  async function stepUpViaPasskey(actionLabel) {
    if (!(window.PublicKeyCredential && navigator.credentials && window.isSecureContext)) {
      showToast(t("v87PkErrInsecure", "Passkeys need HTTPS (or localhost). Open Z9 Control Center over HTTPS to register or use a YubiKey."), "err");
      return false;
    }
    const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    const unb64u = (s) => Uint8Array.from(atob(String(s).replace(/-/g, "+").replace(/_/g, "/") + "===".slice((String(s).length + 3) % 4)), (c) => c.charCodeAt(0));
    try {
      const ch = await fetchJson("/api/v56/rmm-agent/step-up/passkey-start", { method: "POST", headers: rmmHeaders(), body: "{}" });
      showToast(t("v87StepUpPkTouch", "Touch your passkey / YubiKey to authorize {a}.").replace("{a}", actionLabel));
      const cred = await navigator.credentials.get({
        publicKey: {
          challenge: unb64u(ch.challenge),
          rpId: ch.rp_id || window.location.hostname,
          allowCredentials: (ch.allow_credentials || []).map((c) => ({ type: "public-key", id: unb64u(c.id) })),
          userVerification: "preferred",
          timeout: 120000,
        },
      });
      if (!cred) return false;
      const res = await fetchJson("/api/v56/rmm-agent/step-up/passkey-verify", {
        method: "POST",
        headers: rmmHeaders(),
        body: JSON.stringify({
          credential_id: b64u(cred.rawId),
          client_data_json: b64u(cred.response.clientDataJSON),
          authenticator_data: b64u(cred.response.authenticatorData),
          signature: b64u(cred.response.signature),
          group_id: _rmmActiveGroupId,
        }),
      });
      _rmmStepUpToken = res.step_up_token || "";
      _rmmStepUpExp = Date.now() + Math.max(30, Number(res.expires_in_sec || 300) - 5) * 1000;
      return Boolean(_rmmStepUpToken);
    } catch (e) {
      if (e && e.name === "NotAllowedError") return false; // cancelled or timed out in the browser
      showToast(e.message, "err");
      return false;
    }
  }

  async function stepUpViaPush(actionLabel) {
    let start;
    try {
      start = await fetchJson("/api/v56/rmm-agent/step-up/push-start", {
        method: "POST",
        headers: rmmHeaders(),
        body: JSON.stringify({ group_id: _rmmActiveGroupId, action_label: actionLabel }),
      });
    } catch (e) {
      showToast(e.message, "err");
      return false;
    }
    if (!start || !start.request_id || !start.sent) {
      showToast(t("stepUpPushNoDevice", "No subscribed phone/browser could be reached."), "err");
      return false;
    }
    showToast(t("stepUpPushSent", "Approval notification sent — tap Approve on your phone…"), "info");
    const deadline = Date.now() + 120000;
    while (Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, 1200));
      try {
        const st = await fetchJson(`/api/v56/rmm-agent/step-up/push-result?id=${encodeURIComponent(start.request_id)}`, { headers: rmmHeaders() });
        if (st && st.status === "approved" && st.result && st.result.step_up_token) {
          _rmmStepUpToken = st.result.step_up_token;
          _rmmStepUpExp = Date.now() + Math.max(30, Number(st.result.expires_in_sec || 300) - 5) * 1000;
          showToast(t("stepUpPushApproved", "Approved from phone notification"), "ok");
          return true;
        }
        if (st && (st.status === "denied" || st.status === "expired")) {
          showToast(st.status === "denied" ? t("stepUpPushDenied", "Step-up denied from phone notification.") : t("stepUpPushExpired", "Phone approval timed out."), "err");
          return false;
        }
      } catch (_) {}
    }
    return false;
  }

  // url: the route this is for. An administrator can switch the question off for some of them (Settings -> Security).
  async function ensureRmmStepUp(actionLabel, url = "") {
    if (_rmmStepUpToken && Date.now() < _rmmStepUpExp) return true;
    let methods = { pin: true, sso: false, push: false, required: true };
    try { methods = await fetchJson("/api/v56/rmm-agent/step-up/methods", { headers: rmmHeaders() }); } catch (_) {}
    if (methods.required === false) return true; // no Admin PIN and no SSO configured: the server does not ask either
    if (url && (methods.not_asked || []).includes(url)) return true;
    if (methods.passkey && !methods.pin) {
      if (await stepUpViaPasskey(actionLabel)) return true;
      if (methods.sso) return stepUpViaSso(actionLabel);
      if (methods.push) return stepUpViaPush(actionLabel);
      return false;
    }
    if (methods.sso && !methods.pin) return stepUpViaSso(actionLabel);
    if (methods.push && !methods.pin) return stepUpViaPush(actionLabel);
    const orOther = methods.passkey
      ? ` ${t("v87StepUpOrPasskey", "(leave empty to use your passkey / YubiKey instead)")}`
      : (methods.sso ? ` ${t("v68StepUpOrSso", "(leave empty to verify with SSO instead)")}`
        : (methods.push ? ` ${t("stepUpOrPush", "(leave empty to approve on your phone)")}` : ""));
    const pin = await (window.LanMapUI?.prompt
      ? window.LanMapUI.prompt(
          t("v56StepUpPrompt", "Step-Up Verification: Enter Admin PIN to authorize") + ` ${actionLabel}` + orOther,
          "",
          { title: t("v56StepUpTitle", "Admin PIN Verification Required"), inputType: "password" }
        )
      : Promise.resolve(window.prompt(t("v56StepUpPrompt", "Step-Up Verification: Enter Admin PIN to authorize") + ` ${actionLabel}` + orOther) ?? null));
    if (pin === null) return false;
    if (methods.passkey && !String(pin).trim()) {
      if (await stepUpViaPasskey(actionLabel)) return true;
      if (methods.sso) return stepUpViaSso(actionLabel);
      if (methods.push) return stepUpViaPush(actionLabel);
      return false;
    }
    if (methods.sso && !String(pin).trim()) return stepUpViaSso(actionLabel);
    if (methods.push && !String(pin).trim()) return stepUpViaPush(actionLabel);
    try {
      const res = await fetchJson("/api/v56/rmm-agent/step-up", {
        method: "POST",
        headers: rmmHeaders(),
        body: JSON.stringify({ pin, group_id: _rmmActiveGroupId, operator: _rmmActiveGroupId }),
      });
      _rmmStepUpToken = res.step_up_token || "";
      _rmmStepUpExp = Date.now() + Math.max(30, Number(res.expires_in_sec || 300) - 5) * 1000;
      return true;
    } catch (e) {
      showToast(e.message, "err");
      return false;
    }
  }
  window.ensureRmmStepUp = ensureRmmStepUp;
  window.getRmmStepUpToken = () => (_rmmStepUpToken && Date.now() < _rmmStepUpExp ? _rmmStepUpToken : "");

  // ── Remote file manager (lannoc_file_relay.py): this computer on the left, the endpoint on the right ──
  async function openRemoteFileManager(ag, initialFiles = [], initialRemoteDir = "") {
    const label = `${t("v69FmTitle", "Files")} (${ag.hostname || ag.agent_id})`;
    const start = async () => fetchJson("/api/v56/rmm-agent/fs/start", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: ag.agent_id }) });
    if (!(await ensureRmmStepUp(label))) return;
    let res;
    try { res = await start(); }
    catch (e) {
      if (!e.stepUpRequired) { showToast(e.message, "err"); return; }
      _rmmStepUpToken = ""; _rmmStepUpExp = 0;
      if (!(await ensureRmmStepUp(label))) return;
      try { res = await start(); } catch (e2) { showToast(e2.message, "err"); return; }
    }
    const sid = res.session_id;
    const CH = res.chunk || 524288;
    const isWin = res.os === "windows";
    const sep = isWin ? "\\" : "/";
    let alive = true;
    const fmtSize = (n) => (n >= 1073741824 ? (n / 1073741824).toFixed(1) + " GB" : n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : n >= 1024 ? Math.round(n / 1024) + " KB" : n + " B");
    const fmtTime = (s) => (s ? (window.LanMapI18n?.formatTs?.(s) ?? new Date(s * 1000).toLocaleString()) : "");
    const rq = async (op, args = {}) => {
      const r = await fetchJson("/api/v56/rmm-agent/fs/request", { method: "POST", headers: rmmHeaders(), body: JSON.stringify(Object.assign({ session_id: sid, op }, args)) });
      if (!r.ok) throw Object.assign(new Error(refusalText(r)), { pending: Boolean(r.pending), ended: Boolean(r.ended) });
      return r;
    };
    const b64 = (buf) => { let s2 = ""; const u = new Uint8Array(buf); for (let i = 0; i < u.length; i += 32768) s2 += String.fromCharCode.apply(null, u.subarray(i, i + 32768)); return btoa(s2); };
    const unb64 = (str) => { const bin = atob(str); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u; };
    const joinPath = (dir, name) => (!dir ? name : (dir.endsWith(sep) ? dir + name : dir + sep + name));
    const parentOf = (pth) => {
      if (!pth) return "";
      const trimmed = pth.length > 1 && pth.endsWith(sep) && !/^[A-Za-z]:\\$/.test(pth) ? pth.slice(0, -1) : pth;
      if (/^[A-Za-z]:\\$/.test(trimmed) || trimmed === "/") return "";
      const i = trimmed.lastIndexOf(sep);
      if (i < 0) return "";
      const up = trimmed.slice(0, i) || "/";
      return /^[A-Za-z]:$/.test(up) ? up + "\\" : up;
    };
    const canPickDir = typeof window.showDirectoryPicker === "function";

    const el = document.createElement("div");
    el.style.cssText = "display:flex;flex-direction:column;gap:8px;width:100%;min-width:0;box-sizing:border-box";
    const _fmTel = ag.telemetry || {};
    const _fmRawU = (Array.isArray(_fmTel.logged_in_users) && _fmTel.logged_in_users[0])
      || (Array.isArray(_fmTel.user_accounts) && (_fmTel.user_accounts.find((u) => u && u.active)?.name || _fmTel.user_accounts.find((u) => { const n = String(typeof u === "string" ? u : (u?.name || "")).toLowerCase(); return n && !/^(administrator|guest|defaultaccount|wdagutilityaccount|wsiaccount|system|local service|network service)$/.test(n); })?.name))
      || "";
    const _fmUser = String(_fmRawU || "").replace(/^.*\\/, "").trim();
    const _fmOs = String(ag.os || "").toLowerCase();
    const _fmHome = isWin
      ? (_fmUser ? `C:\\Users\\${_fmUser}` : "C:\\Users\\Public")
      : (_fmOs === "darwin" || _fmOs === "macos" ? (_fmUser ? `/Users/${_fmUser}` : "/Users") : (_fmUser === "root" ? "/root" : (_fmUser ? `/home/${_fmUser}` : "/home")));
    const _fmQuickPlaces = [
      { ico: "🖥️", lbl: t("v79FmDesktop", "Desktop"), path: joinPath(_fmHome, "Desktop") },
      { ico: "📄", lbl: t("v79FmDocuments", "Documents"), path: joinPath(_fmHome, "Documents") },
      { ico: "⬇️", lbl: t("v79FmDownloads", "Downloads"), path: joinPath(_fmHome, "Downloads") },
      { ico: "💻", lbl: isWin ? t("v79FmThisPc", "This PC") : "/", path: "" },
    ];
    el.innerHTML = `
      <style>
        .v69fm{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);gap:8px;align-items:stretch}
        .v69fm-col{border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;min-height:0;height:min(64vh,620px);overflow:hidden}
        .v69fm-head{display:flex;gap:6px;align-items:center;padding:6px;border-bottom:1px solid var(--border);flex-wrap:wrap}
        .v69fm-head input{flex:1;min-width:120px;font-size:12px;padding:3px 6px}
        .v69fm-tree{border-bottom:1px solid var(--border);background:var(--panel2);padding:4px 6px;display:flex;flex-wrap:wrap;gap:4px;max-height:74px;overflow-y:auto;font-size:11.5px}
        .v69fm-tbtn{border:1px solid var(--border);background:var(--panel);color:var(--text);border-radius:5px;padding:2px 7px;cursor:pointer;font-size:11px;display:inline-flex;align-items:center;gap:4px;white-space:nowrap}
        .v69fm-tbtn:hover,.v69fm-tbtn.act{border-color:var(--accent,#38bdf8);background:rgba(56,189,248,.14)}
        .v69fm-cols{display:grid;grid-template-columns:20px minmax(0,1fr) 74px 86px 112px;gap:6px;padding:4px 8px;border-bottom:1px solid var(--border);background:var(--panel2);font-size:11px;font-weight:600;color:var(--muted);user-select:none}
        .v69fm-cols span[data-sort]{cursor:pointer}
        .v69fm-cols span[data-sort]:hover{color:var(--text)}
        .v69fm-list{overflow:auto;flex:1;font-size:12px}
        .v69fm-row{display:grid;grid-template-columns:20px minmax(0,1fr) 74px 86px 112px;gap:6px;padding:3px 8px;cursor:pointer;align-items:center;user-select:none}
        .v69fm-row:hover{background:var(--panel2)}
        .v69fm-row.sel{background:rgba(56,189,248,.18)}
        .v69fm-row span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .v69fm-row .sz,.v69fm-row .tm{color:var(--muted);font-size:11px;text-align:right}
        .v69fm-row .ft{color:var(--muted);font-size:11px}
        .v69fm-foot{border-top:1px solid var(--border);padding:4px 8px;font-size:11px;color:var(--muted);background:var(--panel2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
        .v69fm-mid{display:flex;flex-direction:column;justify-content:center;gap:10px}
        .v69fm-mid .btn{font-size:18px;padding:8px 12px}
        @media (max-width:760px){.v69fm{grid-template-columns:1fr}.v69fm-mid{flex-direction:row;justify-content:center}.v69fm-col{height:44vh}}
      </style>
      <div class="v69fm">
        <div class="v69fm-col">
          <div class="v69fm-head"><strong style="font-size:12px">${ico("monitor", 12)} ${esc(t("v69FmLocal", "This computer"))}</strong>
            <span id="v79-comp-badge" style="display:none"></span>
            ${canPickDir ? `<button type="button" class="btn xs" id="v69fm-lpick">${esc(t("v69FmOpenFolder", "Open folder…"))}</button><button type="button" class="btn xs" id="v69fm-lup" title="${esc(t("v69FmUp", "Up"))}">↑</button>` : `<button type="button" class="btn xs" id="v69fm-lup" style="display:none" title="${esc(t("v69FmUp", "Up"))}">↑</button>`}
            <label class="btn xs" style="cursor:pointer">${esc(t("v69FmPickFiles", "Choose files…"))}<input type="file" id="v69fm-lfiles" multiple style="display:none"></label>
            <button type="button" class="btn xs" id="v79-comp-btn" style="display:none" title="${esc(t("v79CompBtnTip", "Install the non-enrolled Tech Companion helper to browse full local drives over HTTP (not needed if Z9 Control Center Agent is already installed)"))}">${ico("download", 11)} ${esc(t("v79CompBtn", "Tech Companion"))}</button>
            <span class="hint" id="v69fm-lpath" style="margin:0;font-size:11px;flex-basis:100%"></span>
          </div>
          <div class="v69fm-tree" id="v79fm-ltree" style="display:none"></div>
          <div class="v69fm-cols" id="v69fm-lcols">
            <span></span>
            <span data-sort="name">${esc(t("v79FmColFilename", "Filename"))}</span>
            <span data-sort="size" style="text-align:right">${esc(t("v79FmColSize", "Filesize"))}</span>
            <span data-sort="type">${esc(t("v79FmColType", "Filetype"))}</span>
            <span data-sort="mtime" style="text-align:right">${esc(t("v79FmColMod", "Last modified"))}</span>
          </div>
          <div class="v69fm-list" id="v69fm-llist"></div>
          <div class="v69fm-foot" id="v69fm-lfoot"></div>
        </div>
        <div class="v69fm-mid">
          <button type="button" class="btn" id="v69fm-up" title="${esc(t("v69FmSendTip", "Copy the selected files from this computer to the open remote folder"))}">→</button>
          <button type="button" class="btn" id="v69fm-down" title="${esc(t("v69FmGetTip", "Copy the selected remote files to this computer"))}">←</button>
        </div>
        <div class="v69fm-col">
          <div class="v69fm-head"><strong style="font-size:12px">${ico("server", 12)} ${esc(ag.hostname || ag.agent_id)}</strong>
            <button type="button" class="btn xs" id="v69fm-rup" title="${esc(t("v69FmUp", "Up"))}">↑</button>
            <input type="text" id="v69fm-rpath" spellcheck="false" placeholder="${esc(isWin ? "C:\\Users" : "/home")}">
            <button type="button" class="btn xs" id="v69fm-rgo">${esc(t("v69FmGo", "Open"))}</button>
            <button type="button" class="btn xs" id="v69fm-rmk">${esc(t("v69FmNewFolder", "New folder"))}</button>
          </div>
          <div class="v69fm-tree" id="v69fm-rtree">
            ${_fmQuickPlaces.map((qp) => `<button type="button" class="v69fm-tbtn" data-rtree-path="${esc(qp.path)}">${qp.ico} ${esc(qp.lbl)}</button>`).join("")}
            <span id="v69fm-rdrives" style="display:inline-flex;gap:4px;flex-wrap:wrap"></span>
          </div>
          <div class="v69fm-cols" id="v69fm-rcols">
            <span></span>
            <span data-sort="name">${esc(t("v79FmColFilename", "Filename"))}</span>
            <span data-sort="size" style="text-align:right">${esc(t("v79FmColSize", "Filesize"))}</span>
            <span data-sort="type">${esc(t("v79FmColType", "Filetype"))}</span>
            <span data-sort="mtime" style="text-align:right">${esc(t("v79FmColMod", "Last modified"))}</span>
          </div>
          <div class="v69fm-list" id="v69fm-rlist"></div>
          <div class="v69fm-foot" id="v69fm-rfoot"></div>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:8px">
        <progress id="v69fm-prog" max="1" value="0" style="flex:1;height:10px;display:none"></progress>
        <span class="hint" id="v69fm-st" style="margin:0;font-size:11.5px">${esc(t("v69FmConnecting", "Starting the file helper on the endpoint (can take 20–30 seconds)…"))}</span>
      </div>
      <div class="hint" style="font-size:11px;margin:0">${esc(canPickDir ? t("v69FmHint", "Click to select, Ctrl/Shift-click for several, double-click a folder to open it. Files are copied, never moved or deleted; every copy is written to the RMM audit log.") : (!window.isSecureContext ? t("v69FmHintHttp", "Opening local folders requires HTTPS (or localhost). Over plain HTTP, choose files to send and downloaded files go to your Downloads folder. Every copy is written to the RMM audit log.") : t("v69FmHintNoDir", "This browser cannot open local folders: choose files to send, and files you copy here go to your Downloads folder. Every copy is written to the RMM audit log.")))}</div>`;
    const status = (msg, err) => { const x = el.querySelector("#v69fm-st"); x.textContent = msg; x.style.color = err ? "var(--danger,#ef4444)" : ""; };
    const prog = el.querySelector("#v69fm-prog");

    const fileTypeLabel = (e) => {
      if (e.parent) return "";
      if (e.dir) return t("v79FmFolderType", "File folder");
      const m = String(e.name || "").match(/\.([A-Za-z0-9]{1,8})$/);
      return m ? `${m[1].toUpperCase()} ${t("v79FmFileType", "File")}` : t("v79FmFileType", "File");
    };
    const footSummary = (arr) => {
      const dirs = arr.filter((x) => x.dir && !x.parent).length;
      const files = arr.filter((x) => !x.dir && !x.parent);
      const tot = files.reduce((acc, x) => acc + (Number(x.size) || 0), 0);
      return `${files.length} ${t("v79FmFilesWord", "files")} · ${dirs} ${t("v79FmDirsWord", "directories")} · ${fmtSize(tot)}`;
    };

    // Selection that works like a file manager: click, Ctrl-click, Shift-click.
    const selectable = (list, rows, onOpen) => {
      let last = -1;
      list.querySelectorAll(".v69fm-row").forEach((row, i) => {
        row.addEventListener("click", (ev) => {
          if (rows[i]?.parent) return;
          if (ev.shiftKey && last >= 0) { const [a, b] = [Math.min(last, i), Math.max(last, i)]; list.querySelectorAll(".v69fm-row").forEach((r, j) => { if (!rows[j]?.parent) r.classList.toggle("sel", j >= a && j <= b); }); }
          else if (ev.ctrlKey || ev.metaKey) row.classList.toggle("sel");
          else list.querySelectorAll(".v69fm-row").forEach((r) => r.classList.toggle("sel", r === row));
          last = i;
        });
        row.addEventListener("dblclick", () => onOpen(rows[i]));
      });
    };
    const rowHtml = (e) => `<div class="v69fm-row"><span>${e.parent ? "📁" : (e.dir ? "📁" : "📄")}</span><span title="${esc(e.name)}">${esc(e.name)}</span><span class="sz">${e.dir ? "" : fmtSize(e.size || 0)}</span><span class="ft">${esc(fileTypeLabel(e))}</span><span class="tm">${e.parent ? "" : esc(fmtTime(e.mtime))}</span></div>`;
    let rSort = { k: "name", d: 1 }, lSort = { k: "name", d: 1 };
    const sortEntries = (arr, s = { k: "name", d: 1 }) => arr.slice().sort((a, b) => {
      if (a.parent) return -1;
      if (b.parent) return 1;
      if (a.dir !== b.dir) return b.dir - a.dir;
      if (s.k === "size") return ((a.size || 0) - (b.size || 0)) * s.d;
      if (s.k === "mtime") return ((a.mtime || 0) - (b.mtime || 0)) * s.d;
      if (s.k === "type") return fileTypeLabel(a).localeCompare(fileTypeLabel(b)) * s.d;
      return String(a.name).localeCompare(String(b.name), undefined, { numeric: true, sensitivity: "base" }) * s.d;
    });

    // Remote column
    let rDir = "", rEntries = [], rDisplay = [], rRootsLoaded = false;
    const rList = el.querySelector("#v69fm-rlist");
    let connected = false;
    const renderRemoteList = () => {
      rDisplay = rDir ? [{ name: "..", dir: true, parent: true }, ...sortEntries(rEntries, rSort)] : sortEntries(rEntries, rSort);
      rList.innerHTML = rDisplay.map(rowHtml).join("") || `<div class="hint" style="padding:10px">${esc(t("v69FmEmpty", "Empty folder"))}</div>`;
      selectable(rList, rDisplay, (e) => {
        if (e.parent) loadRemote(parentOf(rDir));
        else if (e.dir) loadRemote(rDir ? joinPath(rDir, e.name) : e.name);
      });
      el.querySelector("#v69fm-rfoot").textContent = footSummary(rEntries);
      el.querySelectorAll("#v69fm-rtree .v69fm-tbtn").forEach((b) => b.classList.toggle("act", (b.dataset.rtreePath || "").toLowerCase() === rDir.toLowerCase()));
    };
    el.querySelectorAll("#v69fm-rcols span[data-sort]").forEach((sp) => sp.addEventListener("click", () => {
      const k = sp.dataset.sort;
      rSort = { k, d: rSort.k === k ? -rSort.d : 1 };
      renderRemoteList();
    }));
    el.querySelector("#v69fm-rtree").addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-rtree-path]");
      if (b) loadRemote(b.dataset.rtreePath || "");
    });
    const loadRemote = async (dir, fallbackOnErr = false) => {
      status(connected ? t("v69FmLoading", "Loading…") : t("v69FmConnecting", "Starting the file helper on the endpoint (can take 20–30 seconds)…"));
      try {
        const r = dir ? await rq("list", { path: dir }) : await rq("roots");
        connected = true;
        rDir = dir || "";
        rEntries = sortEntries(r.entries || [], rSort);
        if (!dir && !rRootsLoaded && rEntries.length) {
          rRootsLoaded = true;
          const drHost = el.querySelector("#v69fm-rdrives");
          if (drHost) {
            drHost.innerHTML = rEntries.filter((x) => x.dir).map((x) => `<button type="button" class="v69fm-tbtn" data-rtree-path="${esc(x.name)}">💾 ${esc(x.name)}</button>`).join("");
          }
        }
        el.querySelector("#v69fm-rpath").value = rDir;
        renderRemoteList();
        const cut = Number(r.total || 0) > rEntries.length;
        status(cut ? t("fmListCut", "Only the first {n} of {total} items are shown.").replace("{n}", String(rEntries.length)).replace("{total}", String(r.total))
          : rDir ? `${rEntries.length} ${t("v69FmItems", "items")}` : t("v69FmReady", "Connected. Double-click a drive or folder to open it."));
      } catch (e) {
        const waiting = !connected && e.pending;
        if (!waiting && fallbackOnErr && dir) {
          connected = true;
          loadRemote("", false);
          return;
        }
        if (!waiting) status(e.message, true);
        if (waiting && alive) setTimeout(() => alive && loadRemote(dir, fallbackOnErr), 3000);
      }
    };
    el.querySelector("#v69fm-rup").addEventListener("click", () => loadRemote(parentOf(rDir)));
    el.querySelector("#v69fm-rgo").addEventListener("click", () => loadRemote(el.querySelector("#v69fm-rpath").value.trim()));
    el.querySelector("#v69fm-rpath").addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); loadRemote(ev.target.value.trim()); } });
    el.querySelector("#v69fm-rmk").addEventListener("click", async () => {
      if (!rDir) { status(t("v69FmOpenFirst", "Open a remote folder first."), true); return; }
      const name = String((await window.LanMapUI.prompt(t("v69FmNewFolderQ", "Name of the new folder:"), "", { title: t("v69FmNewFolder", "New folder") })) || "").trim();
      if (!name || /[\\/]/.test(name)) return;
      try { await rq("mkdir", { path: joinPath(rDir, name) }); loadRemote(rDir); } catch (e) { status(e.message, true); }
    });

    // Local column: Tech Companion loopback bridge (127.0.0.1:17945), File System Access API, or picked files.
    let lDirStack = [], lEntries = [], lDisplay = [], pickedFiles = [];
    let compInfo = null, compDir = "", compSep = "\\";
    const COMP_BASE = "http://127.0.0.1:17945";
    const localErr = (r) => t("fmErrLocal", "This computer's file helper reported: {why}").replace("{why}", r?.error || "?");
    const compJoin = (d, n) => (!d ? n : (d.endsWith(compSep) ? d + n : d + compSep + n));
    const compParent = (pth) => {
      if (!pth) return "";
      const tr = pth.length > 1 && pth.endsWith(compSep) && !/^[A-Za-z]:\\$/.test(pth) ? pth.slice(0, -1) : pth;
      if (/^[A-Za-z]:\\$/.test(tr) || tr === "/") return "";
      const i = tr.lastIndexOf(compSep);
      if (i < 0) return "";
      const up = tr.slice(0, i) || "/";
      return /^[A-Za-z]:$/.test(up) ? up + "\\" : up;
    };
    const lList = el.querySelector("#v69fm-llist");
    const renderLocal = () => {
      el.querySelector("#v69fm-lpath").textContent = compInfo
        ? (compDir || (compInfo.os === "windows" ? t("v79FmThisPc", "This PC") : "/"))
        : (lDirStack.length ? lDirStack.map((h) => h.name).join(" / ") : (pickedFiles.length ? t("v69FmPicked", "Chosen files") : t("v69FmNoLocal", "Open a folder or choose files.")));
      const hasUp = compInfo ? Boolean(compDir) : (lDirStack.length > 1);
      lDisplay = hasUp ? [{ name: "..", dir: true, parent: true }, ...sortEntries(lEntries, lSort)] : sortEntries(lEntries, lSort);
      lList.innerHTML = lDisplay.map(rowHtml).join("");
      selectable(lList, lDisplay, async (e) => {
        if (compInfo) {
          if (e.parent) await loadCompDir(compParent(compDir));
          else if (e.dir) await loadCompDir(compDir ? compJoin(compDir, e.name) : e.name);
        } else {
          if (e.parent && lDirStack.length > 1) { lDirStack.pop(); await loadLocal(); }
          else if (e.dir && e.handle) { lDirStack.push(e.handle); await loadLocal(); }
        }
      });
      el.querySelector("#v69fm-lfoot").textContent = footSummary(lEntries);
    };
    const loadCompDir = async (dir) => {
      try {
        const u = dir ? `${COMP_BASE}/list?path=${encodeURIComponent(dir)}` : `${COMP_BASE}/roots`;
        const r = await fetch(u).then((x) => x.json());
        if (!r.ok) { status(localErr(r), true); return; }
        compDir = dir || "";
        pickedFiles = [];
        lEntries = sortEntries(r.entries || [], lSort);
        renderLocal();
        el.querySelectorAll("#v79fm-ltree .v69fm-tbtn").forEach((b) => b.classList.toggle("act", (b.dataset.ltreePath || "").toLowerCase() === compDir.toLowerCase()));
      } catch (e) { status(e.message, true); }
    };
    // Probe local Tech Companion / Agent loopback bridge (127.0.0.1:17945)
    (async () => {
      try {
        const ctl = new AbortController();
        const tmr = setTimeout(() => ctl.abort(), 600);
        const ping = await fetch(`${COMP_BASE}/ping`, { signal: ctl.signal }).then((x) => x.json());
        clearTimeout(tmr);
        if (ping && ping.ok) {
          compInfo = ping;
          compSep = ping.os === "windows" ? "\\" : "/";
          const bdg = el.querySelector("#v79-comp-badge");
          if (bdg) {
            bdg.style.display = "";
            bdg.className = "v24-pill ok";
            bdg.style.fontSize = "10px";
            bdg.textContent = ping.mode === "agent" ? t("v79CompAgentDetected", "Agent Detected") : t("v79CompActive", "Companion");
          }
          const lup = el.querySelector("#v69fm-lup");
          if (lup) lup.style.display = "";
          const ltree = el.querySelector("#v79fm-ltree");
          if (ltree) {
            const hm = String(ping.home || "");
            const qps = [
              ...(hm ? [
                { ico: "🖥️", lbl: t("v79FmDesktop", "Desktop"), path: compJoin(hm, "Desktop") },
                { ico: "📄", lbl: t("v79FmDocuments", "Documents"), path: compJoin(hm, "Documents") },
                { ico: "⬇️", lbl: t("v79FmDownloads", "Downloads"), path: compJoin(hm, "Downloads") },
              ] : []),
              { ico: "💻", lbl: ping.os === "windows" ? t("v79FmThisPc", "This PC") : "/", path: "" },
            ];
            const roots = await fetch(`${COMP_BASE}/roots`).then((x) => x.json()).catch(() => ({ entries: [] }));
            const drBtns = (roots.entries || []).filter((x) => x.dir).map((x) => `<button type="button" class="v69fm-tbtn" data-ltree-path="${esc(x.name)}">💾 ${esc(x.name)}</button>`).join("");
            ltree.innerHTML = qps.map((q) => `<button type="button" class="v69fm-tbtn" data-ltree-path="${esc(q.path)}">${q.ico} ${esc(q.lbl)}</button>`).join("") + drBtns;
            ltree.style.display = "flex";
            ltree.addEventListener("click", (ev) => {
              const b = ev.target.closest("[data-ltree-path]");
              if (b) loadCompDir(b.dataset.ltreePath || "");
            });
          }
          if (!initialFiles.length) await loadCompDir("");
          return;
        }
      } catch (_) {}
      const cbtn = el.querySelector("#v79-comp-btn");
      if (cbtn) {
        cbtn.style.display = "";
        cbtn.addEventListener("click", () => {
          const base = location.origin;
          const winCmd = `irm "${base}/api/v56/rmm-agent/companion-install.ps1" | iex`;
          const unixCmd = `curl -fsSL "${base}/api/v56/rmm-agent/companion-install.sh" | bash`;
          const box = document.createElement("div");
          box.style.cssText = "display:flex;flex-direction:column;gap:10px;font-size:12.5px";
          box.innerHTML = `
            <p style="margin:0">${esc(t("v80CompDesc", "Install the lightweight Tech Companion helper on your technician PC to browse its local drives over HTTP without enrolling it in RMM. Run it as your own user, not as root or SYSTEM: it can open the files your account can open, and it only answers this Control Center."))}</p>
            <div><strong>Windows (PowerShell):</strong><pre style="margin:4px 0 0;padding:8px;background:var(--panel2);border:1px solid var(--border);border-radius:6px;overflow:auto;user-select:all">${esc(winCmd)}</pre></div>
            <div><strong>macOS / Linux:</strong><pre style="margin:4px 0 0;padding:8px;background:var(--panel2);border:1px solid var(--border);border-radius:6px;overflow:auto;user-select:all">${esc(unixCmd)}</pre></div>`;
          window.LanMapUI?.openModal?.({ title: t("v79CompTitle", "Z9 Control Center Tech Companion Helper"), icon: "download", maxWidth: "620px", content: box });
        });
      }
    })();
    el.querySelectorAll("#v69fm-lcols span[data-sort]").forEach((sp) => sp.addEventListener("click", () => {
      const k = sp.dataset.sort;
      lSort = { k, d: lSort.k === k ? -lSort.d : 1 };
      renderLocal();
    }));
    const loadLocal = async () => {
      const dir = lDirStack[lDirStack.length - 1];
      if (!dir) { renderLocal(); return; }
      const out = [];
      for await (const [name, h] of dir.entries()) {
        if (h.kind === "directory") out.push({ name, dir: true, handle: h });
        else { try { const f = await h.getFile(); out.push({ name, dir: false, size: f.size, mtime: Math.floor(f.lastModified / 1000), handle: h }); } catch (_) {} }
      }
      pickedFiles = [];
      lEntries = sortEntries(out);
      renderLocal();
    };
    el.querySelector("#v69fm-lpick")?.addEventListener("click", async () => {
      try { const h = await window.showDirectoryPicker({ mode: "readwrite" }); lDirStack = [h]; await loadLocal(); } catch (_) {}
    });
    el.querySelector("#v69fm-lup")?.addEventListener("click", async () => { if (compInfo) { await loadCompDir(compParent(compDir)); } else if (lDirStack.length > 1) { lDirStack.pop(); await loadLocal(); } });
    const applyPickedFiles = (fileList) => {
      pickedFiles = [...fileList];
      lDirStack = [];
      lEntries = sortEntries(pickedFiles.map((f) => ({ name: f.name, dir: false, size: f.size, mtime: Math.floor(f.lastModified / 1000), file: f })));
      renderLocal();
      lList.querySelectorAll(".v69fm-row").forEach((r) => r.classList.add("sel"));
    };
    el.querySelector("#v69fm-lfiles").addEventListener("change", (ev) => applyPickedFiles(ev.target.files || []));
    lList.addEventListener("dragover", (ev) => { ev.preventDefault(); lList.style.outline = "2px dashed #38bdf8"; });
    lList.addEventListener("dragleave", () => { lList.style.outline = "none"; });
    lList.addEventListener("drop", (ev) => {
      ev.preventDefault();
      lList.style.outline = "none";
      const dropped = Array.from(ev.dataTransfer?.files || []);
      if (dropped.length) applyPickedFiles(dropped);
    });
    if (Array.isArray(initialFiles) && initialFiles.length) {
      applyPickedFiles(initialFiles);
    }
    const selected = (list, entries) => [...list.querySelectorAll(".v69fm-row")].map((r, i) => (r.classList.contains("sel") ? entries[i] : null)).filter(Boolean);

    let busy = false;
    const guard = async (fn) => { if (busy) return; busy = true; prog.style.display = ""; try { await fn(); } finally { busy = false; prog.style.display = "none"; } };

    // → this computer to the endpoint
    el.querySelector("#v69fm-up").addEventListener("click", () => guard(async () => {
      const files = selected(lList, lDisplay).filter((e) => !e.dir);
      if (!files.length) { status(t("v69FmSelectLocal", "Select one or more files on the left first (folders are not copied)."), true); return; }
      if (!rDir) { status(t("v69FmOpenFirst", "Open a remote folder first."), true); return; }
      const clash = files.filter((f) => rEntries.some((r) => r.name.toLowerCase() === f.name.toLowerCase()));
      if (clash.length && !(await uiConfirm(t("v69FmOverwriteQ", "These already exist in the remote folder and will be replaced:") + "\n" + clash.map((f) => f.name).join("\n")))) return;
      let done = 0;
      for (const e of files) {
        const target = joinPath(rDir, e.name);
        if (compInfo && !e.file && !e.handle) {
          const srcLocal = compJoin(compDir, e.name);
          let off = 0, sz = e.size || 0;
          for (;;) {
            const cr = await fetch(`${COMP_BASE}/read`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: srcLocal, offset: off, length: CH }) }).then((x) => x.json());
            if (!cr.ok) throw new Error(localErr(cr));
            sz = cr.size || sz;
            const rawLen = cr.data_b64 ? Math.floor(cr.data_b64.length * 3 / 4) : 0;
            await rq("write", { path: target, offset: off, data_b64: cr.data_b64 || "", final: Boolean(cr.eof) });
            off += rawLen;
            prog.value = sz ? Math.min(1, off / sz) : 1;
            status(`→ ${e.name} · ${fmtSize(Math.min(sz, off))} / ${fmtSize(sz)}`);
            if (!alive) return;
            if (cr.eof) break;
          }
          done++;
          continue;
        }
        const f = e.file || (await e.handle.getFile());
        for (let off = 0; off < f.size || off === 0; off += CH) {
          const part = await f.slice(off, off + CH).arrayBuffer();
          await rq("write", { path: target, offset: off, data_b64: b64(part), final: off + CH >= f.size });
          prog.value = f.size ? Math.min(1, (off + part.byteLength) / f.size) : 1;
          status(`→ ${e.name} · ${fmtSize(Math.min(f.size, off + part.byteLength))} / ${fmtSize(f.size)}`);
          if (!alive) return;
          if (f.size === 0) break;
        }
        done++;
      }
      status(`✓ ${done} ${t("v69FmSent", "file(s) copied to")} ${rDir}`);
      loadRemote(rDir);
    }).catch((e) => status(e.message, true)));

    // ← the endpoint to this computer
    el.querySelector("#v69fm-down").addEventListener("click", () => guard(async () => {
      const files = selected(rList, rDisplay).filter((e) => !e.dir);
      if (!files.length) { status(t("v69FmSelectRemote", "Select one or more files on the right first (folders are not copied)."), true); return; }
      const dir = lDirStack[lDirStack.length - 1];
      let done = 0;
      for (const e of files) {
        const src = joinPath(rDir, e.name);
        if (compInfo && compDir) {
          const dstLocal = compJoin(compDir, e.name);
          let off = 0, size = e.size || 0;
          for (;;) {
            const r = await rq("read", { path: src, offset: off, length: CH });
            size = r.size || size;
            const wr = await fetch(`${COMP_BASE}/write`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: dstLocal, offset: off, data_b64: r.data_b64 || "", final: Boolean(r.eof) }) }).then((x) => x.json());
            if (!wr.ok) throw new Error(localErr(wr));
            off += (wr.written || 0);
            prog.value = size ? Math.min(1, off / size) : 1;
            status(`← ${e.name} · ${fmtSize(off)} / ${fmtSize(size)}`);
            if (!alive) return;
            if (r.eof) break;
          }
          done++;
          continue;
        }
        let writable = null, parts = [];
        if (dir) {
          let exists = false;
          try { await dir.getFileHandle(e.name); exists = true; } catch (_) {}
          if (exists && !(await uiConfirm(t("v69FmLocalOverwriteQ", "Replace the file on this computer?") + "\n" + e.name))) continue;
          writable = await (await dir.getFileHandle(e.name, { create: true })).createWritable();
        }
        try {
          let off = 0, size = e.size || 0;
          for (;;) {
            const r = await rq("read", { path: src, offset: off, length: CH });
            const bytes = unb64(r.data_b64 || "");
            if (writable) await writable.write(bytes); else parts.push(bytes);
            off += bytes.length; size = r.size || size;
            prog.value = size ? Math.min(1, off / size) : 1;
            status(`← ${e.name} · ${fmtSize(off)} / ${fmtSize(size)}`);
            if (!alive) { if (writable) await writable.abort(); return; } // the window was closed: no half a file
            if (r.eof || !bytes.length) break;
          }
          if (writable) await writable.close();
          else {
            const a = document.createElement("a");
            a.href = URL.createObjectURL(new Blob(parts));
            a.download = e.name;
            document.body.appendChild(a); a.click(); a.remove();
            setTimeout(() => URL.revokeObjectURL(a.href), 30000);
          }
          done++;
        } catch (err) {
          if (writable) try { await writable.abort(); } catch (_) {}
          throw err;
        }
      }
      status(`✓ ${done} ${t("v69FmGot", "file(s) copied to this computer")}`);
      if (dir) loadLocal();
    }).catch((e) => status(e.message, true)));

    window.LanMapUI?.openModal?.({
      title: `${t("v69FmTitle", "Files")} — ${ag.hostname || ag.agent_id}`, icon: "folder", maxWidth: "1220px", content: el,
      onClose: () => { alive = false; fetchJson("/api/v56/rmm-agent/fs/stop", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: sid }) }).catch(() => {}); },
    });
    renderLocal();
    loadRemote(initialRemoteDir || "", Boolean(initialRemoteDir));
  }
  window.LanMapV55 = Object.assign(window.LanMapV55 || {}, { openRemoteFileManager });

  async function openLinuxPtyTerminal(ag) {
    const okStep = await ensureRmmStepUp(`${t("v56PtyTitle", "Web Terminal")} (${ag.hostname || ag.agent_id})`);
    if (!okStep) return;
    let sid = "";
    try {
      const res = await fetchJson("/api/v56/rmm-agent/pty/start", {
        method: "POST",
        headers: rmmHeaders(),
        body: JSON.stringify({ agent_id: ag.agent_id, operator: _rmmActiveGroupId }),
      });
      sid = res.session_id || res.session?.session_id || "";
    } catch (e) {
      if (e.stepUpRequired) {
        _rmmStepUpToken = "";
        _rmmStepUpExp = 0;
        const okRetry = await ensureRmmStepUp(`${t("v56PtyTitle", "Web Terminal")} (${ag.hostname || ag.agent_id})`);
        if (!okRetry) return;
        try {
          const res2 = await fetchJson("/api/v56/rmm-agent/pty/start", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: ag.agent_id, operator: _rmmActiveGroupId }),
          });
          sid = res2.session_id || res2.session?.session_id || "";
        } catch (e2) { showToast(e2.message, "err"); return; }
      } else {
        showToast(e.message, "err");
        return;
      }
    }
    if (!sid) { showToast(t("v56PtyNoSession", "Could not start the terminal session."), "err"); return; }
    let active = true;
    let lastSeq = 0;
    const bodyEl = document.createElement("div");
    bodyEl.style.cssText = "display:flex;flex-direction:column;gap:8px;width:min(1100px,92vw)";
    bodyEl.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
        <div style="display:flex;align-items:center;gap:8px"><strong>${esc(ag.hostname || ag.agent_id)}</strong><span class="v24-pill warn" id="v56-pty-st">${esc(t("v56PtyConnecting", "Connecting…"))}</span></div>
        <div style="display:flex;align-items:center;gap:6px">
          <button type="button" class="btn xs" id="v56-pty-copy" title="Ctrl+Shift+C">${esc(t("v56PtyCopy", "Copy"))}</button>
          <button type="button" class="btn xs" id="v56-pty-paste" title="Ctrl+V / Ctrl+Shift+V">${esc(t("v56PtyPaste", "Paste"))}</button>
          <button type="button" class="btn xs" id="v69-pty-files">${ico("folder", 12)} ${esc(t("v69FmTitle", "Files"))}</button>
          <button type="button" class="btn xs" id="v56-pty-stop" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v56RdDisconnect", "Disconnect"))}</button>
        </div>
      </div>
      <div id="v56-pty-term" style="height:min(62vh,640px);border:1px solid var(--border);border-radius:8px"></div>
      <div class="hint" style="font-size:11px">${esc(t("v56PtyKeysHint", "Type directly in the terminal. Copy: select text, then Ctrl+C or Ctrl+Shift+C. Paste: Ctrl+V or Ctrl+Shift+V. Scroll back: mouse wheel or Shift+PageUp."))}</div>
    `;
    // Keystrokes: sent immediately over WebSocket when open, else queued over HTTP.
    let ptyWs = null;
    let ptyWsActive = false;
    let pending = "";
    let sending = false;
    const flush = async () => {
      if (sending) return;
      sending = true;
      try {
        while (pending && active) {
          const data = pending.slice(0, 8000);
          pending = pending.slice(data.length);
          if (ptyWs && ptyWs.readyState === WebSocket.OPEN) {
            try { ptyWs.send(JSON.stringify({ data })); continue; } catch (_) {}
          }
          try {
            await fetchJson("/api/v56/rmm-agent/pty/input", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: sid, data }) });
          } catch (e) { pending = ""; showToast(window.LanMapI18n?.translateMsg?.(e.message) || e.message, "err"); }
        }
      } finally { sending = false; }
    };
    const sendData = (s) => { if (!active || !s) return; pending += s; flush(); };
    let resizeTmr = 0;
    const sendSize = (cols, rows) => {
      clearTimeout(resizeTmr);
      resizeTmr = setTimeout(() => {
        if (!active) return;
        if (ptyWs && ptyWs.readyState === WebSocket.OPEN) {
          try { ptyWs.send(JSON.stringify({ resize: { cols, rows } })); return; } catch (_) {}
        }
        fetchJson("/api/v56/rmm-agent/pty/input", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: sid, resize: { cols, rows } }) }).catch(() => {});
      }, 150);
    };
    let cleaned = false;
    const cleanup = async () => {
      if (cleaned) return;
      cleaned = true;
      active = false;
      clearTimeout(resizeTmr);
      try { ptyWs?.close(); } catch (_) {}
      ptyWs = null;
      ptyWsActive = false;
      term?.dispose();
      _rmmStepUpToken = "";
      _rmmStepUpExp = 0;
      try { await fetchJson("/api/v56/rmm-agent/pty/stop", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: sid }) }); } catch (_) {}
    };
    const modal = window.LanMapUI?.openModal?.({ title: `${t("v56PtyTitle", "Web Terminal")} — ${ag.hostname || ag.agent_id}`, icon: "terminal", maxWidth: "1140px", content: bodyEl, onClose: cleanup });
    bodyEl.querySelector("#v69-pty-files")?.addEventListener("click", () => openRemoteFileManager(ag));
    const termHost = bodyEl.querySelector("#v56-pty-term");
    const term = window.LanMapTerm?.create(termHost, { onData: sendData, onResize: sendSize });
    if (!term) { showToast(t("termErrMissing", "The terminal could not be loaded. Reload the page and try again."), "err"); return; }
    term.write(`\x1b[90m${t("v56PtyWaitDisclaimer", "Connecting may take 20–30 seconds, please be patient.")}\x1b[0m\r\n`);
    requestAnimationFrame(() => { const sz = term.fit(); sendSize(sz.cols, sz.rows); term.focus(); });
    const tmPanel = attachProcessPanel(termHost, bodyEl.querySelector("#v56-pty-stop")?.parentElement, ag, () => { const sz = term.fit(); sendSize(sz.cols, sz.rows); });
    bodyEl.querySelector("#v56-pty-copy")?.addEventListener("click", async () => { if (!(await term.copySelection())) showToast(t("v56PtyNothingSelected", "Select text in the terminal first."), "err"); term.focus(); });
    bodyEl.querySelector("#v56-pty-paste")?.addEventListener("click", async () => {
      try { term.paste(await navigator.clipboard.readText()); }
      catch (_) { showToast(t("v56PtyPasteBlocked", "The browser blocked clipboard access here. Press Ctrl+V in the terminal instead."), "err"); }
      term.focus();
    });
    bodyEl.querySelector("#v56-pty-stop")?.addEventListener("click", async () => { await cleanup(); window.LanMapUI?.closeModal?.(modal); });
    const stEl = bodyEl.querySelector("#v56-pty-st");
    const setSt = (cls, txt) => { if (stEl) { stEl.className = `v24-pill ${cls}`; stEl.textContent = txt; } };
    let connected = false;
    const endPty = (why) => {
      active = false;
      setSt("warn", why);
      term.write(`\r\n\x1b[90m[${why}]\x1b[0m\r\n`);
    };
    const applyPtyPayload = (p) => {
      if (!active || !p) return false;
      const chunks = Array.isArray(p.chunks) ? p.chunks : [];
      if (chunks.length && !connected) { connected = true; term.write("\x1b[2J\x1b[H"); setSt("ok", `${t("v56PtyConnected", "Connected")}${ptyWsActive ? " · WS" : ""}`); }
      for (const ch of chunks) term.write(ch.data ?? ch.text ?? "");
      if (typeof p.last_seq === "number" && p.last_seq > lastSeq) lastSeq = p.last_seq;
      if (p.status === "failed") {
        const why = String(p.error || "");
        const msg = why.includes("NO_PYTHON_MAC") ? t("v73PtyNoPyMac", "This Mac has no python3, which the Web Terminal needs (its agent was installed before the Z9 Control Center installer set it up). Install it from here: Apple's Command Line Tools are installed through the agent, which takes a few minutes. Then open the terminal again.")
          : why.includes("NO_PYTHON") ? t("v70PtyNoPy", "This endpoint has no python3, which the Web Terminal needs. Install python3 (for example: apt install python3), then try again.")
          : t("v70PtyRelayFailed", "The terminal could not start on the endpoint.");
        setSt("err", t("v70PtyFailed", "Could not start"));
        term.write(`\r\n\x1b[31m${msg}\x1b[0m\r\n`);
        if (!why.includes("NO_PYTHON")) term.write(`\x1b[90m${why.replace(/\n/g, "\r\n")}\x1b[0m\r\n`);
        if (why.includes("NO_PYTHON_MAC") && !bodyEl.querySelector("#v73-pty-instpy")) {
          const b = document.createElement("button");
          b.type = "button"; b.id = "v73-pty-instpy"; b.className = "btn primary";
          b.textContent = t("v73PtyInstPy", "Install python3 on this Mac");
          b.addEventListener("click", async () => {
            b.disabled = true;
            try {
              await fetchJson("/api/v56/rmm-agent/pty/install-python", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: ag.agent_id }) });
              b.textContent = t("v73PtyInstPyQueued", "Installing… follow it in the endpoint's command history, then open the terminal again.");
            } catch (e) { b.disabled = false; showToast(e.message, "err"); }
          });
          bodyEl.appendChild(b);
        }
        active = false;
        return false;
      }
      if (p.refused) { endPty(refusalText(p)); return false; }
      if (p.stop || p.status === "ended" || p.status === "idle_timeout") {
        endPty(ptyEndText(p.status));
        active = false;
        return false;
      }
      return true;
    };
    const startPtyHttpFallback = async () => {
      while (active && !ptyWsActive) {
        try {
          const p = await fetchJson(`/api/v56/rmm-agent/pty/poll?session_id=${encodeURIComponent(sid)}&since_seq=${lastSeq}&wait=20`, { headers: rmmHeaders() });
          if (!applyPtyPayload(p)) break;
        } catch (e) {
          if (active && sessionLost(e)) { endPty(e.message); break; }
          await new Promise((r) => setTimeout(r, 1500));
        }
      }
    };
    try {
      const wsProto = location.protocol === "https:" ? "wss:" : "ws:";
      ptyWs = new WebSocket(`${wsProto}//${location.host}/api/v56/rmm-agent/pty/ws?session_id=${encodeURIComponent(sid)}&role=${encodeURIComponent(_rmmActiveGroupId || "ugrp_admins")}`);
      ptyWs.onopen = () => {
        ptyWsActive = true;
        if (connected) setSt("ok", `${t("v56PtyConnected", "Connected")} · WS`);
      };
      ptyWs.onmessage = (ev) => {
        try { applyPtyPayload(JSON.parse(ev.data)); } catch (_) {}
      };
      ptyWs.onerror = () => { try { ptyWs?.close(); } catch (_) {} };
      ptyWs.onclose = () => {
        ptyWsActive = false;
        ptyWs = null;
        if (active) startPtyHttpFallback();
      };
    } catch (_) {
      startPtyHttpFallback();
    }
  }

  // Why a terminal ended, from the status of its session.
  const ptyEndText = (status) => ({
    idle_timeout: t("v56PtyIdle", "Closed after inactivity"),
    not_connected: t("liveErrNoConnect", "The endpoint did not connect in time. It may be offline."),
  }[status] || t("v56PtyEnded", "Session ended"));

  // A terminal (cmd / PowerShell on Windows) drawn into `host`, e.g. a Remote Desktop tab. Started on demand;
  // returns { cleanup, fit, focus }. Same server protocol as the Web Terminal window.
  function mountPtyTerminal(host, ag, shell) {
    let active = true, sid = "", lastSeq = 0, term = null;
    host.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px">
          <span class="v24-pill warn v74-pt-st">${esc(t("v56PtyConnecting", "Connecting…"))}</span>
          <span class="hint" style="margin:0;font-size:11px">${esc(String(ag.os || "").toLowerCase().startsWith("win") ? t("v74TermAsSystem", "Runs as SYSTEM (administrator) on the endpoint.") : t("v76TermAsRoot", "Runs as root on the endpoint."))}</span>
        </div>
        <div style="display:flex;align-items:center;gap:6px">
          <button type="button" class="btn xs v74-pt-copy" title="Ctrl+Shift+C">${esc(t("v56PtyCopy", "Copy"))}</button>
          <button type="button" class="btn xs v74-pt-paste" title="Ctrl+V / Ctrl+Shift+V">${esc(t("v56PtyPaste", "Paste"))}</button>
          <button type="button" class="btn xs v74-pt-restart" style="display:none">${ico("refresh", 12)} ${esc(t("v74TermRestart", "New session"))}</button>
        </div>
      </div>
      <div class="v74-pt-term" style="height:min(62vh,640px);border:1px solid var(--border);border-radius:8px"></div>`;
    const stEl = host.querySelector(".v74-pt-st");
    const setSt = (cls, txt) => { stEl.className = `v24-pill ${cls} v74-pt-st`; stEl.textContent = txt; };
    let pending = "", sending = false, resizeTmr = 0;
    const flush = async () => {
      if (sending) return;
      sending = true;
      try {
        while (pending && active && sid) {
          const data = pending.slice(0, 8000);
          pending = pending.slice(data.length);
          try { await fetchJson("/api/v56/rmm-agent/pty/input", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: sid, data }) }); }
          catch (e) { pending = ""; showToast(window.LanMapI18n?.translateMsg?.(e.message) || e.message, "err"); }
        }
      } finally { sending = false; }
    };
    const sendSize = (cols, rows) => {
      clearTimeout(resizeTmr);
      resizeTmr = setTimeout(() => {
        if (active && sid) fetchJson("/api/v56/rmm-agent/pty/input", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: sid, resize: { cols, rows } }) }).catch(() => {});
      }, 150);
    };
    const stopSession = async () => {
      const old = sid;
      active = false;
      clearTimeout(resizeTmr);
      if (old) { try { await fetchJson("/api/v56/rmm-agent/pty/stop", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: old }) }); } catch (_) {} }
    };
    const termHost = host.querySelector(".v74-pt-term");
    term = window.LanMapTerm?.create(termHost, { onData: (d) => { if (active && d) { pending += d; flush(); } }, onResize: sendSize });
    if (!term) { setSt("err", t("termErrMissing", "The terminal could not be loaded. Reload the page and try again.")); return { cleanup() {}, fit() {}, focus() {} }; }
    host.querySelector(".v74-pt-copy").addEventListener("click", async () => { if (!(await term.copySelection())) showToast(t("v56PtyNothingSelected", "Select text in the terminal first."), "err"); term.focus(); });
    host.querySelector(".v74-pt-paste").addEventListener("click", async () => {
      try { term.paste(await navigator.clipboard.readText()); }
      catch (_) { showToast(t("v56PtyPasteBlocked", "The browser blocked clipboard access here. Press Ctrl+V in the terminal instead."), "err"); }
      term.focus();
    });
    const restartBtn = host.querySelector(".v74-pt-restart");
    const start = async () => {
      active = true; sid = ""; lastSeq = 0; pending = "";
      restartBtn.style.display = "none";
      setSt("warn", t("v56PtyConnecting", "Connecting…"));
      term.write(`\x1b[90m${t("v56PtyWaitDisclaimer", "Connecting may take 20–30 seconds, please be patient.")}\x1b[0m\r\n`);
      const body = JSON.stringify({ agent_id: ag.agent_id, operator: _rmmActiveGroupId, shell });
      try {
        let res;
        try { res = await fetchJson("/api/v56/rmm-agent/pty/start", { method: "POST", headers: rmmHeaders(), body }); }
        catch (e) {
          if (!e.stepUpRequired) throw e;
          _rmmStepUpToken = ""; _rmmStepUpExp = 0;
          if (!(await ensureRmmStepUp(`${shell === "powershell" ? "PowerShell" : "cmd"} (${ag.hostname || ag.agent_id})`))) throw new Error(t("v56PtyNoSession", "Could not start the terminal session."));
          res = await fetchJson("/api/v56/rmm-agent/pty/start", { method: "POST", headers: rmmHeaders(), body });
        }
        sid = res.session_id || "";
        if (sid && !active) { stopSession(); return; } // the tab was closed while the session was being started
        if (!sid) throw new Error(t("v56PtyNoSession", "Could not start the terminal session."));
      } catch (e) {
        active = false;
        setSt("err", t("v70PtyFailed", "Could not start"));
        term.write(`\r\n\x1b[31m${String(e.message || e)}\x1b[0m\r\n`);
        restartBtn.style.display = "";
        return;
      }
      const sz = term.fit(); sendSize(sz.cols, sz.rows); term.focus();
      let connected = false;
      const mySid = sid;
      while (active && sid === mySid) {
        try {
          const p = await fetchJson(`/api/v56/rmm-agent/pty/poll?session_id=${encodeURIComponent(mySid)}&since_seq=${lastSeq}&wait=20`, { headers: rmmHeaders() });
          if (!active || sid !== mySid) break;
          const chunks = Array.isArray(p.chunks) ? p.chunks : [];
          if (chunks.length && !connected) { connected = true; term.write("\x1b[2J\x1b[H"); setSt("ok", t("v56PtyConnected", "Connected")); }
          for (const ch of chunks) term.write(ch.data ?? ch.text ?? "");
          if (typeof p.last_seq === "number" && p.last_seq > lastSeq) lastSeq = p.last_seq;
          if (p.status === "failed" || p.stop || p.status === "ended" || p.status === "idle_timeout") {
            const failed = p.status === "failed";
            const txt = failed ? t("v70PtyRelayFailed", "The terminal could not start on the endpoint.")
              : ptyEndText(p.status);
            setSt(failed ? "err" : "warn", failed ? t("v70PtyFailed", "Could not start") : txt);
            term.write(`\r\n\x1b[${failed ? 31 : 90}m[${txt}]\x1b[0m\r\n`);
            if (failed && p.error) term.write(`\x1b[90m${String(p.error).replace(/\n/g, "\r\n")}\x1b[0m\r\n`);
            active = false;
            restartBtn.style.display = "";
            break;
          }
        } catch (e) {
          if (active && sid === mySid && sessionLost(e)) {
            active = false;
            setSt("warn", e.message);
            restartBtn.style.display = "";
            break;
          }
          await new Promise((r) => setTimeout(r, 1500));
        }
      }
    };
    restartBtn.addEventListener("click", async () => { await stopSession(); term.write("\x1b[2J\x1b[H"); start(); });
    start();
    return {
      cleanup: async () => { await stopSession(); try { term.dispose(); } catch (_) {} },
      fit: () => { const sz = term.fit(); sendSize(sz.cols, sz.rows); },
      focus: () => term.focus(),
    };
  }

  function fmtUptimeShort(sec) {
    sec = Math.max(0, Number(sec) || 0);
    const d = Math.floor(sec / 86400), h = Math.floor((sec % 86400) / 3600), m = Math.floor((sec % 3600) / 60);
    return d ? `${d}d ${h}h` : (h ? `${h}h ${m}m` : `${m}m`);
  }

  // Task manager (Windows) / top (Linux, macOS) side panel for Remote Desktop and the Web Terminal.
  // Collapsed by default; while open it asks the agent for a fresh process list every few seconds.
  function attachProcessPanel(stageEl, toolbarEl, ag, onLayout) {
    const isWin = String(ag.os || "").toLowerCase() === "windows";
    const title = isWin ? t("v73TmTitle", "Task Manager") : t("v73TmTop", "Processes (top)");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn xs";
    btn.setAttribute("aria-expanded", "false");
    btn.innerHTML = `${ico("activity", 12)} ${esc(title)}`;
    toolbarEl?.insertBefore(btn, toolbarEl.lastElementChild);
    const row = document.createElement("div");
    row.style.cssText = "display:flex;gap:8px;align-items:stretch;min-width:0";
    stageEl.parentNode.insertBefore(row, stageEl);
    row.appendChild(stageEl);
    stageEl.style.flex = "1 1 auto";
    stageEl.style.minWidth = "0";
    const panel = document.createElement("aside");
    panel.className = "v73-tm";
    panel.style.cssText = "flex:0 0 360px;max-width:42vw;display:none;flex-direction:column;gap:6px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);padding:8px;font-size:11.5px;min-height:0;max-height:min(68vh,640px)";
    panel.innerHTML = `
      <div style="display:flex;align-items:center;gap:6px;justify-content:space-between">
        <strong style="font-size:12px">${esc(title)}</strong>
        <span class="hint v73-tm-at" style="margin:0;font-size:10.5px"></span>
      </div>
      <pre class="v73-tm-sum" style="margin:0;padding:6px;border-radius:6px;background:var(--panel);font:11px/1.45 ui-monospace,Consolas,monospace;white-space:pre-wrap"></pre>
      <div style="display:flex;gap:6px">
        <input type="search" class="v73-tm-q" placeholder="${esc(t("v73TmFilter", "Filter by name, user or PID"))}" style="flex:1;min-width:0;font-size:11.5px" />
        <label class="chk" style="margin:0;white-space:nowrap;font-size:11px" title="${esc(t("v73TmAutoTip", "Refresh the process list every few seconds"))}"><input type="checkbox" class="v73-tm-auto" /> ${esc(t("v73TmAuto", "Auto-refresh"))}</label>
        <button type="button" class="btn xs v73-tm-refresh" title="${esc(t("v73TmRefreshTip", "Refresh once now"))}">${ico("refresh", 11)}</button>
      </div>
      <div class="v73-tm-list" style="overflow:auto;flex:1;min-height:120px"></div>
      <div class="hint v73-tm-msg" style="margin:0;font-size:11px"></div>`;
    row.appendChild(panel);
    const q = panel.querySelector(".v73-tm-q");
    const listEl = panel.querySelector(".v73-tm-list");
    const msgEl = panel.querySelector(".v73-tm-msg");
    const autoChk = panel.querySelector(".v73-tm-auto");
    const refreshBtn = panel.querySelector(".v73-tm-refresh");
    // Auto-refresh on by default; the choice is remembered for every endpoint and OS.
    const AUTO_KEY = "lannoc_tm_autorefresh_v1";
    let paused = localStorage.getItem(AUTO_KEY) === "0";
    autoChk.checked = !paused;
    let open = false, timer = 0, busy = false, lastAt = "", data = null, once = false;
    let sortKey = "cpu", sortDir = -1;
    const canKill = !!(ag.capabilities?.remote_exec) && hasRmmPerm("rmm_scripting");
    const fmtUp = (sec) => {
      sec = Number(sec) || 0;
      const d = Math.floor(sec / 86400), h = Math.floor((sec % 86400) / 3600), m = Math.floor((sec % 3600) / 60);
      return `${d ? d + "d " : ""}${h}:${String(m).padStart(2, "0")}`;
    };
    const gb = (mb) => (Number(mb) / 1024).toFixed(1);
    const render = () => {
      if (!data) return;
      const sm = data.summary || {};
      const lines = [];
      const up = sm.uptime_sec != null ? `${t("v73TmUp", "up")} ${fmtUp(sm.uptime_sec)}` : "";
      const load = Array.isArray(sm.load) ? `${t("v73TmLoad", "load average")}: ${sm.load.map((x) => Number(x).toFixed(2)).join(", ")}` : "";
      lines.push([up, load].filter(Boolean).join(",  "));
      lines.push(`${t("v73TmTasks", "Tasks")}: ${sm.tasks ?? (data.processes || []).length}   ${t("v73TmCpu", "CPU")}: ${sm.cpu_pct != null ? Number(sm.cpu_pct).toFixed(1) + "%" : "—"}${sm.cores ? ` (${t("v90TmCores", "{n} cores").replace("{n}", sm.cores)})` : ""}`);
      if (sm.mem_total_mb) lines.push(`${t("v73TmMem", "Mem")}: ${gb(sm.mem_used_mb)} / ${gb(sm.mem_total_mb)} GB (${Math.round((100 * sm.mem_used_mb) / sm.mem_total_mb)}%)`);
      if (sm.swap_total_mb) lines.push(`${t("v73TmSwap", "Swap")}: ${gb(sm.swap_used_mb)} / ${gb(sm.swap_total_mb)} GB`);
      panel.querySelector(".v73-tm-sum").textContent = lines.filter(Boolean).join("\n");
      panel.querySelector(".v73-tm-at").textContent = data.at ? new Date(data.at).toLocaleTimeString() : "";
      const needle = (q.value || "").trim().toLowerCase();
      const rows = (data.processes || []).filter((r) => !needle || `${r.name} ${r.user || ""} ${r.pid}`.toLowerCase().includes(needle));
      rows.sort((a, b) => {
        const va = a[sortKey], vb = b[sortKey];
        return (typeof va === "string" || typeof vb === "string" ? String(va || "").localeCompare(String(vb || "")) : (Number(va) || 0) - (Number(vb) || 0)) * sortDir;
      });
      const cols = [["pid", "PID"], ["name", t("v73TmName", "Name")]].concat(isWin ? [] : [["user", t("v73TmUser", "User")]]).concat([["cpu", "CPU %"], ["mem_mb", t("v73TmMemCol", "Memory (MB)")]]);
      const th = cols.map(([k, l]) => `<th data-k="${k}" style="cursor:pointer;text-align:${k === "name" || k === "user" ? "left" : "right"};padding:3px 4px;position:sticky;top:0;background:var(--panel2);white-space:nowrap">${esc(l)}${sortKey === k ? (sortDir < 0 ? " ▾" : " ▴") : ""}</th>`).join("");
      listEl.innerHTML = `<table style="width:100%;border-collapse:collapse;font:11px/1.35 ui-monospace,Consolas,monospace"><thead><tr>${th}${canKill ? "<th></th>" : ""}</tr></thead><tbody>${rows.map((r) => `<tr style="border-top:1px solid var(--border)">
        <td style="text-align:right;padding:2px 4px">${Number(r.pid)}</td>
        <td style="padding:2px 4px;max-width:150px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(r.name)}">${esc(r.name)}</td>
        ${isWin ? "" : `<td style="padding:2px 4px;max-width:70px;overflow:hidden;text-overflow:ellipsis">${esc(r.user || "")}</td>`}
        <td style="text-align:right;padding:2px 4px;${Number(r.cpu) >= 50 ? "color:var(--danger,#ef4444);font-weight:600" : ""}">${r.cpu != null ? Number(r.cpu).toFixed(1) : "—"}</td>
        <td style="text-align:right;padding:2px 4px">${r.mem_mb != null ? Number(r.mem_mb).toFixed(0) : "—"}</td>
        ${canKill ? `<td style="padding:2px 2px"><button type="button" class="btn xs v73-tm-kill" data-pid="${Number(r.pid)}" data-name="${esc(r.name)}" title="${esc(t("v73TmKill", "End task"))}" style="padding:0 5px;color:var(--danger,#ef4444)">✕</button></td>` : ""}
      </tr>`).join("")}</tbody></table>`;
    };
    listEl.addEventListener("click", async (ev) => {
      const h = ev.target.closest("th[data-k]");
      if (h) { const k = h.dataset.k; if (sortKey === k) sortDir = -sortDir; else { sortKey = k; sortDir = k === "name" || k === "user" ? 1 : -1; } render(); return; }
      const kb = ev.target.closest(".v73-tm-kill");
      if (!kb) return;
      const ok = await uiConfirm(t("v73TmKillQ", "End process {name} (PID {pid})? Unsaved work in it is lost.").replace("{name}", kb.dataset.name).replace("{pid}", kb.dataset.pid));
      if (!ok) return;
      try {
        await fetchJson("/api/v56/rmm-agent/ops/action", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: ag.agent_id, action: "kill_pid", target: kb.dataset.pid }) });
        msgEl.textContent = t("v73TmKilled", "End-task sent to PID {pid}.").replace("{pid}", kb.dataset.pid);
        setTimeout(tick, 1500);
      } catch (e) { msgEl.textContent = "❌ " + e.message; }
    });
    q.addEventListener("input", render);
    autoChk.addEventListener("change", () => {
      paused = !autoChk.checked;
      try { localStorage.setItem(AUTO_KEY, paused ? "0" : "1"); } catch (_) {}
      if (!paused) tick(); else clearTimeout(timer);
    });
    refreshBtn.addEventListener("click", () => { once = true; tick(); });
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    const tick = async () => {
      clearTimeout(timer);
      // Paused: only a Refresh click (or the first fill when the panel opens) asks the endpoint.
      if (!open || busy || !panel.isConnected || (paused && !once && data)) return;
      once = false;
      busy = true;
      refreshBtn.disabled = true;
      try {
        if (!ag.capabilities?.remote_exec) { msgEl.textContent = t("v73TmNoExec", "Remote execution is turned off on this agent, so its processes cannot be listed."); return; }
        if (!data) msgEl.textContent = t("v73TmWaiting", "Asking the endpoint for its process list…");
        const cmdId = (await fetchJson("/api/v56/rmm-agent/ops/processes", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: ag.agent_id }) })).command?.cmd_id || "";
        for (let i = 0; i < 20 && open && panel.isConnected; i++) {
          await sleep(i < 3 ? 700 : 1500);
          const r = await fetchJson(`/api/v56/rmm-agent/ops/processes?agent_id=${encodeURIComponent(ag.agent_id)}`, { headers: rmmHeaders() });
          if (r.at && r.at !== lastAt) { lastAt = r.at; data = r; msgEl.textContent = ""; render(); break; }
          if (cmdId && i > 2 && i % 3 === 0) {
            const c = (await fetchJson(`/api/v56/rmm-agent/commands/history?agent_id=${encodeURIComponent(ag.agent_id)}&cmd_id=${encodeURIComponent(cmdId)}`, { headers: rmmHeaders() })).command;
            if (c && (c.status === "failed" || c.status === "timed_out")) {
              msgEl.textContent = "❌ " + window.LanNocEpTools.failText({ output: c.stderr || c.stdout || "", code: c.exit_code });
              break;
            }
          }
          if (i === 19) msgEl.textContent = t("v73TmSlow", "The endpoint has not answered yet; retrying.");
        }
      } catch (e) {
        msgEl.textContent = "❌ " + e.message;
      } finally {
        busy = false;
        refreshBtn.disabled = false;
        if (open && !paused && panel.isConnected) timer = setTimeout(tick, 4000);
      }
    };
    btn.addEventListener("click", () => {
      open = !open;
      panel.style.display = open ? "flex" : "none"; // an inline display wins over the hidden attribute
      btn.setAttribute("aria-expanded", String(open));
      btn.classList.toggle("primary", open);
      if (typeof onLayout === "function") requestAnimationFrame(onLayout);
      if (open) tick(); else clearTimeout(timer);
    });
    return { close: () => { open = false; clearTimeout(timer); } };
  }

  async function openWindowsRemoteDesktop(ag) {
    const okStep = await ensureRmmStepUp(`${t("v68LogRd", "Remote Desktop")} (${ag.hostname})`);
    if (!okStep) return;
    const needsConsent = !(ag.device_role === "server" && ag.rd_require_consent === false);
    const reason = needsConsent
      ? await (window.LanMapUI?.prompt
        ? window.LanMapUI.prompt(isMacAgent(ag) ? t("v76MacRdReasonPrompt", "Reason for the remote session (shown to the Mac user in the consent dialog):") : t("v56RdReasonPrompt", "Reason for remote session (shown to the Windows user in the consent dialog):"), t("rdReasonDefault", "Remote support"), { title: isMacAgent(ag) ? t("v76MacRdTitle", "Mac Remote Desktop") : t("v56RdTitle", "Windows Remote Desktop") })
        : Promise.resolve(t("rdReasonDefault", "Remote support")))
      : t("rdReasonUnattended", "Unattended server session");
    if (reason === null) return;
    let sess = null;
    try {
      const res = await fetchJson("/api/v56/rmm-agent/rd/start", {
        method: "POST",
        headers: rmmHeaders(),
        body: JSON.stringify({ agent_id: ag.agent_id, operator: _rmmActiveGroupId, reason, lang: window.LanMapI18n?.getLang?.() }),
      });
      sess = res.session;
    } catch (e) {
      if (e.stepUpRequired) {
        _rmmStepUpToken = "";
        _rmmStepUpExp = 0;
        const okRetry = await ensureRmmStepUp(`${t("v68LogRd", "Remote Desktop")} (${ag.hostname})`);
        if (!okRetry) return;
        try {
          const res2 = await fetchJson("/api/v56/rmm-agent/rd/start", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: ag.agent_id, operator: _rmmActiveGroupId, reason, lang: window.LanMapI18n?.getLang?.() }),
          });
          sess = res2.session;
        } catch (e2) { showToast(e2.message, "err"); return; }
      } else {
        showToast(e.message, "err");
        return;
      }
    }
    if (!sess) return;
    let sid = sess.session_id;
    let active = true;
    let rdReconnecting = false;
    let rdStaleSinceTs = 0;
    let rdLastAutoReconnTs = 0;
    let screenW = 1920;
    let screenH = 1080;
    const bodyEl = document.createElement("div");
    bodyEl.style.cssText = "display:flex;flex-direction:column;gap:8px;min-width:min(860px,90vw)";
    bodyEl.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
        <div style="display:flex;align-items:center;gap:8px">
          <strong>${esc(ag.hostname)}</strong>
          <span class="v24-pill warn" id="v56-rd-status">${esc(sess.require_consent ? t("v56RdWaiting", "Waiting for user consent on endpoint…") : t("v56RdConnecting", "Connecting (Unattended Server)…"))}</span>
          <span class="v24-pill" id="v78-rd-codec-pill" style="display:none;font-size:10.5px"></span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs primary" id="v56-rd-clip" style="display:none">${esc(t("v56RdClipBtn", "Copy remote clipboard"))}</button>
          <label class="v69-rd-qlbl v258-rd-wts-wrap" hidden style="font-size:11.5px"><span>${esc(t("v258RdSession", "Session"))}</span>
            <select class="v258-rd-wts"></select>
          </label>
          <label class="v69-rd-qlbl v78-rd-mon-wrap" hidden style="font-size:11.5px"><span>${esc(t("v78RdMonitor", "Monitor"))}</span>
            <select class="v56-rd-mon"></select>
          </label>
          <button type="button" class="btn xs" id="v258-rd-privacy" ${isMacAgent(ag) ? 'style="display:none"' : ""} title="${esc(t("v258RdPrivacyTip", "Blank remote screen and lock user keyboard & mouse during sensitive admin work"))}">${ico("lock", 12)} ${esc(t("v258RdPrivacyOff", "Privacy: OFF"))}</button>
          <label class="v69-rd-qlbl" style="font-size:11.5px" title="${esc(t("v65RdQualityTip", "Higher quality sends a sharper, larger picture: smoother on a fast network, slower on a weak one."))}"><span>${esc(t("v65RdQuality", "Quality"))}</span>
            <select class="v56-rd-q">${[["low", t("v65RdQLow", "Low · fastest")], ["balanced", t("v65RdQBalanced", "Balanced")], ["high", t("v65RdQHigh", "High")], ["full", t("v65RdQFull", "Full resolution · slowest")]].map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("")}</select>
          </label>
          <label class="v69-rd-qlbl" style="font-size:11.5px" title="${esc(t("v88RdFpsTip", "Target frame rate for hardware-accelerated H.264/VP8 Remote Desktop streaming (30 FPS default)"))}"><span>${esc(t("v88RdFpsLbl", "FPS"))}</span>
            <select id="v88-rd-fps"><option value="10">${esc(t("v88RdFps10", "10 FPS · Low-BW"))}</option><option value="30" selected>${esc(t("v88RdFps30", "30 FPS · Default"))}</option><option value="60">${esc(t("v88RdFps60", "60 FPS · Smooth"))}</option></select>
          </label>
          <button type="button" class="btn xs" id="v78-rd-zoom" title="${esc(t("v78RdZoomTip", "Toggle Fit to Window vs 1:1 native pixel zoom"))}">${esc(t("v78RdZoomFit", "Fit"))}</button>
          <button type="button" class="btn xs primary" id="v78-rd-clipsync" title="${esc(t("v78RdClipSyncTip", "Toggle automatic bidirectional clipboard sync"))}">${esc(t("v78RdClipSyncOn", "Clipboard: ON"))}</button>
          <button type="button" class="btn xs" id="v56-rd-fs">${ico("monitor", 12)} ${esc(t("v56RdFullscreen", "Fullscreen"))}</button>
          <button type="button" class="btn xs" id="v69-rd-files" ${(ag.features || []).includes("fs-helper") ? "" : "disabled"} title="${esc((ag.features || []).includes("fs-helper") ? t("v69FmBtnTip", "Browse this endpoint's files and copy files to and from it (requires Step-Up Admin PIN verification).") : t("v69FmNeedsUpdate", "This agent has no file manager yet. Update the agent first."))}">${ico("folder", 12)} ${esc(t("v69FmTitle", "Files"))}</button>
          <button type="button" class="btn xs" id="v2516-rd-chat-btn" title="${esc(t("v2516ChatBtnTip", "Open live support chat with the end user on this endpoint"))}">${ico("messageSquare", 12)} ${esc(t("v2516ChatBtn", "Chat"))} <span id="v2516-rd-chat-badge" class="v24-pill ok" style="display:none;font-size:9.5px;padding:0 5px;margin-left:3px">0</span></button>
          <button type="button" class="btn xs" id="v56-rd-cad" title="Secure Attention Sequence" ${isMacAgent(ag) ? 'style="display:none"' : ""}>${esc(t("v56RdCad", "Send Ctrl+Alt+Del"))}</button>
          <button type="button" class="btn xs" id="v56-rd-fix-headless" style="display:none" title="${esc(t("v56RdFixHeadlessTip", "Attach disconnected RDP session to Console (tscon) and install Virtual Display Driver if no monitor is detected"))}">${ico("monitor", 12)} ${esc(t("v56RdFixHeadless", "Fix Headless Display"))}</button>
          <button type="button" class="btn xs" id="v56-rd-stop" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v56RdDisconnect", "Disconnect"))}</button>
        </div>
      </div>
      <div style="display:flex;gap:8px;align-items:stretch;min-height:360px">
      <div id="v56-rd-stage" tabindex="0" style="flex:1;min-width:0;position:relative;background:#090d16;border:1px solid var(--border);border-radius:8px;min-height:360px;display:flex;align-items:center;justify-content:center;overflow:hidden;outline:none">
        <div id="v56-rd-ovl" style="display:none;position:absolute;top:0;left:50%;transform:translateX(-50%);z-index:3;padding:6px 10px 8px;border-radius:0 0 10px 10px;background:rgba(15,23,42,.88);color:#e2e8f0;font-size:12px;gap:8px;align-items:center;flex-wrap:nowrap;white-space:nowrap;opacity:0;transition:opacity .2s">
          <style>.v69-rd-qlbl{display:inline-flex!important;flex-direction:row!important;align-items:center;gap:5px;margin:0!important;padding:0;line-height:1;white-space:nowrap}.v69-rd-qlbl[hidden]{display:none!important}.v69-rd-qlbl span{margin:0}.v69-rd-qlbl select,#v56-rd-ovl .btn{margin:0!important;height:26px;box-sizing:border-box;font-size:12px;vertical-align:middle}.v69-rd-qlbl select{padding:0 6px;width:auto}</style>
          <label class="v69-rd-qlbl v78-rd-mon-wrap" hidden><span>${esc(t("v78RdMonitor", "Monitor"))}</span>
            <select class="v56-rd-mon"></select>
          </label>
          <label class="v69-rd-qlbl"><span>${esc(t("v65RdQuality", "Quality"))}</span>
            <select class="v56-rd-q">${[["low", t("v65RdQLow", "Low · fastest")], ["balanced", t("v65RdQBalanced", "Balanced")], ["high", t("v65RdQHigh", "High")], ["full", t("v65RdQFull", "Full resolution · slowest")]].map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("")}</select>
          </label>
          <button type="button" class="btn xs" id="v56-rd-ovl-cad" ${isMacAgent(ag) ? 'style="display:none"' : ""}>${esc(t("v56RdCad", "Send Ctrl+Alt+Del"))}</button>
          <button type="button" class="btn xs" id="v2516-rd-ovl-chat" title="${esc(t("v2516ChatBtnTip", "Open live support chat with the end user on this endpoint"))}">${ico("messageSquare", 12)} ${esc(t("v2516ChatBtn", "Chat"))} <span id="v2516-rd-ovl-chat-badge" class="v24-pill ok" style="display:none;font-size:9.5px;padding:0 5px;margin-left:3px">0</span></button>
          <button type="button" class="btn xs" id="v56-rd-ovl-exit">${esc(t("v65RdExitFs", "Exit fullscreen"))}</button>
        </div>
        <img id="v56-rd-img" alt="Remote Desktop" draggable="false" style="max-width:100%;max-height:68vh;cursor:default;display:none;user-select:none;-webkit-user-drag:none;object-fit:contain;transition:opacity .2s" />
        <video id="v88-rd-video" autoplay playsinline muted style="max-width:100%;max-height:68vh;display:none;object-fit:contain"></video>
        <div id="v78-rd-stale-ovl" style="display:none;position:absolute;inset:0;z-index:2;background:rgba(9,13,22,0.52);align-items:center;justify-content:center;padding:16px">
          <div style="background:rgba(15,23,42,0.94);border:1px solid var(--warn,#f59e0b);border-radius:10px;padding:12px 18px;color:#fbbf24;font-size:13px;font-weight:600;text-align:center;box-shadow:0 12px 32px rgba(0,0,0,0.45);display:flex;flex-direction:column;align-items:center;gap:8px">
            <div>${esc(t("v78RdStaleBanner", "Connection lost — the remote computer may be rebooting or offline…"))}</div>
            <div style="font-size:11.5px;font-weight:400;color:#cbd5e1">${esc(t("v78RdAutoReconnHint", "Will reconnect automatically when the computer comes back online."))}</div>
            <button type="button" class="btn xs primary" id="v78-rd-reconnect">${ico("refresh", 12)} ${esc(t("v78RdReconnectBtn", "Reconnect Now"))}</button>
          </div>
        </div>
        <div id="v86-rd-drop-ovl" style="display:none;position:absolute;inset:8px;z-index:4;border:2px dashed var(--accent,#38bdf8);border-radius:10px;background:rgba(15,23,42,0.84);align-items:center;justify-content:center;flex-direction:column;gap:6px;pointer-events:none;color:#e0f2fe">
          <div style="font-size:15px;font-weight:700">${esc(t("v86RdDropTitle", "Drop file to upload to remote endpoint"))}</div>
          <div style="font-size:11.5px;opacity:.8">${esc(t("v87RdDropSub", "Files up to 12 KB go straight to the remote Desktop; larger files open the file manager."))}</div>
        </div>
        <div id="v86-rd-mon-strip" style="display:none;position:absolute;left:10px;right:10px;bottom:8px;z-index:3;gap:6px;align-items:center;justify-content:center;flex-wrap:wrap;pointer-events:auto"></div>
        <div id="v56-rd-ph" class="hint" style="margin:24px">${esc(t("v56RdWaitingHint", "Waiting for endpoint frame stream (outbound HTTPS relay, zero inbound RDP ports) — this may take up to 20–30 seconds…"))}</div>
      </div>
      <div id="v2516-rd-chat-drawer" style="display:none;width:290px;flex-shrink:0;min-height:0;max-height:100%;border:1px solid var(--border);border-radius:8px;background:var(--panel2);flex-direction:column;overflow:hidden">
        <div style="padding:8px 10px;border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;font-size:12px;font-weight:600;flex-shrink:0">
          <span>${esc(t("v2516ChatTitle", "Live Support Chat"))}</span>
          <button type="button" class="btn xs" id="v2516-rd-chat-close" style="padding:1px 6px">✕</button>
        </div>
        <div id="v2516-rd-chat-list" style="flex:1;min-height:0;overflow:auto;padding:8px;display:flex;flex-direction:column;gap:6px;font-size:12px">
          <div class="hint" style="margin:0;font-size:11.5px">${esc(t("v2516ChatEmpty", "Send a message to open a native support chat popup on the user's screen."))}</div>
        </div>
        <div style="padding:8px;border-top:1px solid var(--border);display:flex;gap:6px;flex-shrink:0">
          <input id="v2516-rd-chat-inp" type="text" maxlength="1000" placeholder="${esc(t("v2516ChatPh", "Message user…"))}" style="flex:1;font-size:12px" />
          <button type="button" class="btn xs primary" id="v2516-rd-chat-send">${esc(t("v2516ChatSend", "Send"))}</button>
        </div>
      </div>
      </div>
      <div id="v56-rd-capnote" class="hint" style="display:none;margin:0;font-size:11.5px;color:var(--warn,#f59e0b)"></div>
      <div id="v76-rd-macguide" style="display:none;padding:10px 12px;border:1px solid var(--warn,#f59e0b);border-radius:10px;background:var(--panel-2);font-size:12.5px;line-height:1.45"></div>
      <div class="hint" id="v56-rd-keyhint" style="font-size:11px">${esc(t("v56RdKeysHint", "Click the remote screen and type: keys go straight to the remote computer. Ctrl+V pastes your clipboard there; text copied on the remote computer comes back to your clipboard."))}</div>
    `;
    // Input events are sent immediately over WebSocket when open, else queued over HTTP.
    let rdWs = null;
    let rdWsActive = false;
    const inQ = [];
    let inBusy = false;
    let txtBuf = "";
    let txtTmr = 0;
    const pumpInput = async () => {
      if (inBusy) return;
      inBusy = true;
      try {
        while (inQ.length && active) {
          const ev = inQ.shift();
          if (rdWs && rdWs.readyState === WebSocket.OPEN) {
            try { rdWs.send(JSON.stringify(ev)); continue; } catch (_) {}
          }
          try {
            await fetchJson("/api/v56/rmm-agent/rd/input", { method: "POST", headers: rmmHeaders(), body: JSON.stringify(Object.assign({ session_id: sid }, ev)) });
          } catch (e) { if (e.key === "liveErrNotActive" || sessionLost(e)) inQ.length = 0; }
        }
      } finally { inBusy = false; }
    };
    const flushText = () => {
      if (txtTmr) { clearTimeout(txtTmr); txtTmr = 0; }
      if (txtBuf) { inQ.push({ type: "text", text: txtBuf }); txtBuf = ""; }
    };
    const sendInput = (ev) => {
      flushText();
      if (ev.type === "move" && inQ.length && inQ[inQ.length - 1].type === "move") inQ[inQ.length - 1] = ev;
      else inQ.push(ev);
      pumpInput();
    };
    const typeText = (s) => {
      txtBuf += s;
      if (!txtTmr) txtTmr = setTimeout(() => { txtTmr = 0; flushText(); pumpInput(); }, 30);
    };
    const stageEl = () => bodyEl.querySelector("#v56-rd-stage");
    const stageActive = () => {
      const st = stageEl();
      return Boolean(st && (document.fullscreenElement === st || document.activeElement === st));
    };
    let rdHotkey = () => false; // Ctrl+Alt+1..9, set below once the monitors are known
    const onRdKeyDown = (ev) => {
      if (!stageActive()) return;
      if (ev.target?.closest?.("#v56-rd-ovl, #v2516-rd-chat-drawer")) return; // the quality bar and the chat in fullscreen
      if (ev.key === "Escape" && document.fullscreenElement) return; // let the browser leave fullscreen
      ev.stopPropagation(); // keys belong to the remote computer: no page shortcuts, Escape does not close the dialog
      if (["Shift", "Control", "Alt", "Meta", "AltGraph", "CapsLock", "NumLock", "Dead", "Unidentified"].includes(ev.key)) return;
      if (rdHotkey(ev)) { ev.preventDefault(); return; }
      if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && ev.key.toLowerCase() === "v") return; // the paste event carries the text
      ev.preventDefault();
      // AltGr (@, €, {, ] on many European layouts) reaches the browser as Ctrl+Alt: a symbol means typed text,
      // a letter or digit means a shortcut such as Ctrl+Alt+T.
      const altGr = Boolean(ev.getModifierState?.("AltGraph")) || (ev.ctrlKey && ev.altKey && [...ev.key].length === 1 && !/^[a-z0-9]$/i.test(ev.key));
      if ([...ev.key].length === 1 && (altGr || (!ev.ctrlKey && !ev.altKey && !ev.metaKey))) { typeText(ev.key); return; }
      sendInput({ type: "key", key: ev.key, ctrl: ev.ctrlKey, alt: ev.altKey, shift: ev.shiftKey, meta: ev.metaKey });
    };
    const onRdPaste = (ev) => {
      if (!stageActive() || ev.target?.closest?.("#v2516-rd-chat-drawer")) return; // pasting into the chat box stays local
      ev.preventDefault();
      const txt = ev.clipboardData?.getData("text/plain") || "";
      if (txt) sendInput({ type: "paste", text: txt.slice(0, 100000) });
    };
    window.addEventListener("keydown", onRdKeyDown, true);
    document.addEventListener("paste", onRdPaste);
    // Tabs: the remote desktop itself, then a cmd and a PowerShell terminal (SYSTEM), started when first opened.
    const deskPane = document.createElement("div");
    deskPane.style.cssText = "display:flex;flex-direction:column;gap:8px";
    while (bodyEl.firstChild) deskPane.appendChild(bodyEl.firstChild);
    const tabBar = document.createElement("div");
    tabBar.className = "v74-rd-tabs";
    tabBar.style.cssText = "display:flex;gap:4px;border-bottom:1px solid var(--border);padding-bottom:6px";
    const tabDefs = isMacAgent(ag)
      ? [["desktop", "monitor", t("v74RdTabDesktop", "Desktop")], ["bash", "terminal", t("v76RdTabTerminal", "Terminal")]]
      : [["desktop", "monitor", t("v74RdTabDesktop", "Desktop")], ["cmd", "terminal", t("v74RdTabCmd", "Command Prompt")], ["powershell", "terminal", t("v74RdTabPs", "PowerShell")]];
    const canTerm = Boolean(ag.capabilities?.remote_exec);
    tabBar.innerHTML = tabDefs.map(([k, ic, lbl], i) => `<button type="button" class="btn xs ${i === 0 ? "primary" : ""}" data-rd-tab="${k}" ${k !== "desktop" && !canTerm ? `disabled title="${esc(t("v74TermNoExec", "Remote execution is turned off on this agent."))}"` : ""}>${ico(ic, 12)} ${esc(lbl)}</button>`).join("");
    const termPanes = {};
    const termCtl = {};
    for (const [k] of tabDefs.slice(1)) {
      termPanes[k] = document.createElement("div");
      termPanes[k].style.display = "none";
    }
    bodyEl.append(tabBar, deskPane, ...Object.values(termPanes));
    tabBar.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-rd-tab]");
      if (!b || b.disabled) return;
      const k = b.dataset.rdTab;
      tabBar.querySelectorAll("[data-rd-tab]").forEach((x) => x.classList.toggle("primary", x === b));
      deskPane.style.display = k === "desktop" ? "flex" : "none";
      for (const tk of Object.keys(termPanes)) termPanes[tk].style.display = tk === k ? "block" : "none";
      if (k === "desktop") { setTimeout(() => stageEl()?.focus?.({ preventScroll: true }), 30); return; }
      if (!termCtl[k]) termCtl[k] = mountPtyTerminal(termPanes[k], ag, k);
      requestAnimationFrame(() => { termCtl[k].fit(); termCtl[k].focus(); });
    });
    let cleaned = false;
    const cleanup = async () => {
      for (const k of Object.keys(termCtl)) { try { termCtl[k].cleanup(); } catch (_) {} delete termCtl[k]; }
      if (cleaned) return;
      cleaned = true;
      active = false;
      window.removeEventListener("keydown", onRdKeyDown, true);
      document.removeEventListener("paste", onRdPaste);
      document.removeEventListener("fullscreenchange", placeRdChat);
      document.removeEventListener("fullscreenchange", onRdFullscreen);
      window.removeEventListener("mouseup", onRdMouseUp);
      try { rdWs?.close(); } catch (_) {}
      rdWs = null;
      rdWsActive = false;
      try { rdRtcPc?.close(); } catch (_) {}
      rdRtcPc = null; rdRtcActive = false;
      _rmmStepUpToken = "";
      _rmmStepUpExp = 0;
      try { await fetchJson("/api/v56/rmm-agent/rd/stop", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: sid }) }); } catch (_) {}
    };
    const modal = window.LanMapUI?.openModal?.({
      title: `${isMacAgent(ag) ? t("v76MacRdTitle", "Mac Remote Desktop") : t("v56RdTitle", "Windows Remote Desktop")} — ${ag.hostname}`,
      icon: "monitor",
      maxWidth: "1080px",
      content: bodyEl,
      onClose: cleanup,
    });
    const stage0 = stageEl();
    stage0?.addEventListener("focus", () => { stage0.style.borderColor = "var(--accent,#3b82f6)"; });
    stage0?.addEventListener("blur", () => { stage0.style.borderColor = "var(--border)"; });
    setTimeout(() => stage0?.focus?.({ preventScroll: true }), 50);
    const toScreen = (ev) => {
      const vid = bodyEl.querySelector("#v88-rd-video");
      const img = bodyEl.querySelector("#v56-rd-img");
      const target = (vid && vid.style.display !== "none" && vid.clientWidth && vid.clientHeight) ? vid : img;
      if (!target || !target.clientWidth || !target.clientHeight) return null;
      const rect = target.getBoundingClientRect();
      // object-fit:contain letterboxes the picture inside the element (fullscreen): map within the picture itself.
      const nw = (target.videoWidth || target.naturalWidth) || rect.width;
      const nh = (target.videoHeight || target.naturalHeight) || rect.height;
      const scale = Math.min(rect.width / nw, rect.height / nh);
      const w = nw * scale, h = nh * scale;
      const left = rect.left + (rect.width - w) / 2, top = rect.top + (rect.height - h) / 2;
      return {
        x: Math.max(0, Math.min(screenW - 1, Math.round(((ev.clientX - left) / w) * screenW))),
        y: Math.max(0, Math.min(screenH - 1, Math.round(((ev.clientY - top) / h) * screenH))),
      };
    };
    const sendMouse = (ev, type, extra = {}) => {
      const pt = toScreen(ev);
      if (pt) sendInput(Object.assign({ type }, pt, extra));
    };
    const imgEl = bodyEl.querySelector("#v56-rd-img");
    const vidElSurf = bodyEl.querySelector("#v88-rd-video");
    let isDragging = false;
    let dragBtn = 0;
    const onRdMouseUp = (ev) => {
      if (!isDragging) return;
      isDragging = false;
      sendMouse(ev, "mouseup", { btn: dragBtn });
    };
    window.addEventListener("mouseup", onRdMouseUp);
    let lastMoveTs = 0;
    for (const surf of [imgEl, vidElSurf]) {
      if (!surf) continue;
      surf.addEventListener("dragstart", (ev) => ev.preventDefault());
      surf.addEventListener("contextmenu", (ev) => ev.preventDefault());
      surf.addEventListener("mousedown", (ev) => {
        ev.preventDefault();
        stageEl()?.focus?.({ preventScroll: true });
        isDragging = true;
        dragBtn = ev.button || 0;
        sendMouse(ev, "mousedown", { btn: dragBtn });
      });
      surf.addEventListener("mousemove", (ev) => {
        const now = Date.now();
        if (now - lastMoveTs < 40) return;
        lastMoveTs = now;
        sendMouse(ev, "move");
      });
      surf.addEventListener("wheel", (ev) => {
        ev.preventDefault();
        const pt = toScreen(ev);
        if (pt) sendInput(Object.assign({ type: "wheel", delta: ev.deltaY < 0 ? 120 : -120 }, pt));
      }, { passive: false });
    }
    bodyEl.querySelector("#v69-rd-files")?.addEventListener("click", () => openRemoteFileManager(ag));
    attachProcessPanel(bodyEl.querySelector("#v56-rd-stage"), bodyEl.querySelector("#v56-rd-stop")?.parentElement, ag);
    bodyEl.querySelector("#v56-rd-fs")?.addEventListener("click", () => {
      const stage = bodyEl.querySelector("#v56-rd-stage");
      const img = bodyEl.querySelector("#v56-rd-img");
      if (!stage) return;
      if (!document.fullscreenElement) {
        stage.requestFullscreen?.().then(() => {
          // Fill the screen: the frame may be smaller than the monitor (large screens are sent at half size).
          if (img) Object.assign(img.style, { width: "100%", height: "100%", maxWidth: "none", maxHeight: "none" });
          Object.assign(stage.style, { borderRadius: "0", border: "0" });
          stage.focus?.({ preventScroll: true });
        }).catch(() => {});
      } else {
        document.exitFullscreen?.().catch(() => {});
      }
    });
    let rdMonitorsSig = "";
    let rdMonitorsList = [];
    let rdActiveMonIdx = 0;
    const rdMonThumbs = new Map();
    const monStripEl = bodyEl.querySelector("#v86-rd-mon-strip");
    const captureCurrentMonThumb = () => {
      try {
        if (!imgEl || !imgEl.naturalWidth || !imgEl.naturalHeight) return;
        const c = document.createElement("canvas");
        c.width = 96; c.height = 54;
        const g = c.getContext("2d");
        if (g) { g.drawImage(imgEl, 0, 0, 96, 54); rdMonThumbs.set(rdActiveMonIdx, c.toDataURL("image/jpeg", 0.55)); }
      } catch (_) {}
    };
    const switchRdMonitor = (idx) => {
      captureCurrentMonThumb();
      rdActiveMonIdx = Number(idx || 0);
      bodyEl.querySelectorAll(".v56-rd-mon").forEach((s) => { s.value = String(rdActiveMonIdx); });
      sendInput({ type: "monitor", index: rdActiveMonIdx });
      renderMonStrip();
      stageEl()?.focus?.({ preventScroll: true });
    };
    const renderMonStrip = () => {
      if (!monStripEl) return;
      if (!Array.isArray(rdMonitorsList) || rdMonitorsList.length < 2) {
        monStripEl.style.display = "none";
        return;
      }
      monStripEl.style.display = "flex";
      const monLbl = t("v78RdMonitor", "Monitor");
      monStripEl.innerHTML = rdMonitorsList.map((m) => {
        const idx = Number(m.index || 0);
        const active = idx === rdActiveMonIdx;
        const thumb = rdMonThumbs.get(idx);
        return `<button type="button" class="v86-mon-card" data-mon="${idx}" style="display:inline-flex;align-items:center;gap:6px;padding:4px 8px;border-radius:7px;cursor:pointer;background:${active ? "rgba(56,189,248,0.22)" : "rgba(15,23,42,0.84)"};border:1px solid ${active ? "var(--accent,#38bdf8)" : "rgba(148,163,184,0.35)"};color:#f8fafc;font-size:11px">
          ${thumb ? `<img src="${thumb}" alt="" style="width:44px;height:25px;object-fit:cover;border-radius:3px;border:1px solid rgba(255,255,255,0.2)" />` : `<span style="width:44px;height:25px;display:inline-flex;align-items:center;justify-content:center;border-radius:3px;background:rgba(30,41,59,0.9);font-weight:700">#${idx + 1}</span>`}
          <span style="text-align:left;line-height:1.2"><strong>${esc(monLbl)} ${idx + 1}</strong><br/><span style="font-size:9.5px;opacity:.75">${Number(m.width)}×${Number(m.height)} · Ctrl+Alt+${idx + 1}</span></span>
        </button>`;
      }).join("");
      monStripEl.querySelectorAll(".v86-mon-card").forEach((btn) => btn.addEventListener("click", () => switchRdMonitor(Number(btn.dataset.mon || 0))));
    };
    const syncRdMonitors = (mons, activeIdx) => {
      const list = Array.isArray(mons) ? mons : [];
      rdMonitorsList = list;
      const show = list.length > 1;
      bodyEl.querySelectorAll(".v78-rd-mon-wrap").forEach((el) => { el.hidden = !show; });
      if (!show) { if (monStripEl) monStripEl.style.display = "none"; return; }
      const sig = list.map((m) => `${m.index}:${m.width}x${m.height}`).join("|");
      const monLbl = t("v78RdMonitor", "Monitor");
      if (sig !== rdMonitorsSig) {
        rdMonitorsSig = sig;
        const opts = list.map((m) => `<option value="${Number(m.index)}">${esc(monLbl)} ${Number(m.index) + 1} (${Number(m.width)}×${Number(m.height)})</option>`).join("");
        bodyEl.querySelectorAll(".v56-rd-mon").forEach((s) => { s.innerHTML = opts; });
      }
      rdActiveMonIdx = Number(activeIdx || 0);
      bodyEl.querySelectorAll(".v56-rd-mon").forEach((s) => { s.value = String(rdActiveMonIdx); });
      captureCurrentMonThumb();
      renderMonStrip();
    };
    bodyEl.querySelectorAll(".v56-rd-mon").forEach((sel) => sel.addEventListener("change", () => switchRdMonitor(Number(sel.value || 0))));
    // Phase 30.4: Ctrl+Alt+1..9 multi-monitor switcher hotkeys
    rdHotkey = (ev) => {
      const n = /^Digit([1-9])$/.exec(ev.code || "")?.[1];
      if (!n || !ev.ctrlKey || !ev.altKey || ev.shiftKey || ev.metaKey || ev.getModifierState?.("AltGraph")) return false;
      if (!rdMonitorsList.some((m) => Number(m.index) === Number(n) - 1)) return false;
      switchRdMonitor(Number(n) - 1);
      showToast(t("v86RdMonSwitched", "Switched to Monitor #{n}").replace("{n}", n), "ok");
      return true;
    };
    // Phase 30.4: Drag-and-drop file upload directly onto Remote Desktop canvas
    const dropOvl = bodyEl.querySelector("#v86-rd-drop-ovl");
    let dropDepth = 0;
    const rdStageNode = stageEl();
    if (rdStageNode) {
      rdStageNode.addEventListener("dragenter", (ev) => {
        if (!ev.dataTransfer?.types?.includes("Files")) return;
        ev.preventDefault();
        dropDepth++;
        if (dropOvl) dropOvl.style.display = "flex";
      });
      rdStageNode.addEventListener("dragover", (ev) => {
        if (!ev.dataTransfer?.types?.includes("Files")) return;
        ev.preventDefault();
        ev.dataTransfer.dropEffect = "copy";
      });
      rdStageNode.addEventListener("dragleave", () => {
        dropDepth = Math.max(0, dropDepth - 1);
        if (dropDepth === 0 && dropOvl) dropOvl.style.display = "none";
      });
      rdStageNode.addEventListener("drop", async (ev) => {
        ev.preventDefault();
        dropDepth = 0;
        if (dropOvl) dropOvl.style.display = "none";
        const files = Array.from(ev.dataTransfer?.files || []);
        if (!files.length) return;
        // A small file travels base64-encoded inside one signed script (the server caps scripts at 24,000
        // characters); anything larger, or several files with one over 12 KB, goes through the file manager.
        if (files.length > 5 || files.some((x) => x.size > 12 * 1024)) {
          openDropInFileManager(files);
          return;
        }
        if (!(await ensureRmmStepUp(t("v86RdDropTitle", "Drop file to upload to remote endpoint")))) return;
        const { follow, failText } = window.LanNocEpTools;
        const isWinHost = /^win/i.test(String(ag.os || ag.os_name || ""));
        const remoteDesktopDir = resolveRemoteDesktopDir();
        for (const f of files) {
          try {
            const buf = await f.arrayBuffer();
            const bytes = new Uint8Array(buf);
            let bin = "";
            for (let i = 0; i < bytes.length; i += 8192) bin += String.fromCharCode(...bytes.subarray(i, i + 8192));
            const b64 = btoa(bin);
            const safeName = f.name.replace(/[^A-Za-z0-9._ -]/g, "_").slice(0, 120) || "upload.bin";
            const shell = isWinHost ? "powershell" : "bash";
            const dirSafe = remoteDesktopDir.replace(/['"`$]/g, "");
            const script = isWinHost
              ? `$ErrorActionPreference = 'Stop'; $dst = Join-Path ([Environment]::GetFolderPath('CommonDesktopDirectory')) '${safeName}'; [IO.File]::WriteAllBytes($dst, [Convert]::FromBase64String('${b64}')); Write-Output "UPLOADED=$dst"`
              : `DST='${dirSafe}/${safeName}'; mkdir -p '${dirSafe}' 2>/dev/null || exit 1; printf '%s' '${b64}' | base64 -d > "$DST" || exit 1; chown "$(stat -f %u:%g '${dirSafe}' 2>/dev/null || stat -c %u:%g '${dirSafe}')" "$DST"; echo "UPLOADED=$DST"`;
            const sent = await fetchJson("/api/v56/rmm-agent/dispatch", {
              method: "POST",
              headers: rmmHeaders(),
              body: JSON.stringify({ agent_id: ag.agent_id, shell, script, script_name: `[RD Drop] ${safeName}`, timeout_sec: 60 }),
            });
            const done = await follow(ag.agent_id, sent.command?.cmd_id || "", null, 3);
            if (done?.ok) showToast(t("v86RdDropOk", "Uploaded {name} to remote endpoint.").replace("{name}", safeName), "ok");
            else showToast(`${safeName}: ${failText(done)}`, "err");
          } catch (e) {
            showToast(e.message, "err");
          }
        }
      });
    }
    // Phase 25.8: Privacy Curtain & Input Lock + WTS Multi-Session Picker
    let rdPrivacyOn = false;
    const privBtn = bodyEl.querySelector("#v258-rd-privacy");
    let rdPrivacyAsked = null;
    if (privBtn && isMacAgent(ag)) privBtn.style.display = "none"; // the Mac helper cannot do it
    const syncPrivacyBtn = (on) => {
      rdPrivacyOn = Boolean(on);
      if (!privBtn) return;
      if (rdPrivacyAsked === rdPrivacyOn) {
        rdPrivacyAsked = null;
        showToast(rdPrivacyOn ? t("v258RdPrivacyEnabledToast", "Privacy curtain enabled — remote screen blanked and local input locked.") : t("v258RdPrivacyDisabledToast", "Privacy curtain disabled — local input restored."), "ok");
      }
      privBtn.classList.toggle("primary", rdPrivacyOn);
      privBtn.innerHTML = `${ico("lock", 12)} ${esc(rdPrivacyOn ? t("v258RdPrivacyOn", "Privacy: ON") : t("v258RdPrivacyOff", "Privacy: OFF"))}`;
    };
    privBtn?.addEventListener("click", () => {
      rdPrivacyAsked = !rdPrivacyOn; // said when the endpoint reports that it is so
      sendInput({ type: "privacy", enabled: rdPrivacyAsked });
      stageEl()?.focus?.({ preventScroll: true });
    });
    let rdWtsSig = "";
    const syncRdWtsSessions = (list, activeId) => {
      const arr = Array.isArray(list) ? list.filter((s) => s && (s.user || s.username)) : [];
      const show = arr.length > 1;
      bodyEl.querySelectorAll(".v258-rd-wts-wrap").forEach((el) => { el.hidden = !show; });
      if (!show) return;
      const sig = arr.map((s) => `${s.id ?? s.session_id}:${s.user || s.username}:${s.state || ""}`).join("|");
      if (sig !== rdWtsSig) {
        rdWtsSig = sig;
        const opts = arr.map((s) => {
          const id = Number(s.id ?? s.session_id ?? 0);
          const u = s.user || s.username || `Session ${id}`;
          const st = s.state ? ` (${s.state})` : "";
          return `<option value="${id}">#${id} ${esc(u)}${esc(st)}</option>`;
        }).join("");
        bodyEl.querySelectorAll(".v258-rd-wts").forEach((sel) => { sel.innerHTML = opts; });
      }
      if (activeId !== undefined && activeId !== null) {
        bodyEl.querySelectorAll(".v258-rd-wts").forEach((sel) => { sel.value = String(Number(activeId)); });
      }
    };
    if (Array.isArray(ag.last_telemetry?.sessions) && ag.last_telemetry.sessions.length > 1) {
      syncRdWtsSessions(ag.last_telemetry.sessions, null);
    }
    bodyEl.querySelectorAll(".v258-rd-wts").forEach((sel) => sel.addEventListener("change", () => {
      const wtsId = Number(sel.value || 0);
      sendInput({ type: "session", wts_session_id: wtsId });
      showToast(t("v258RdSessionSwitchToast", "Switching to Windows session #{id}…").replace("{id}", String(wtsId)), "ok");
      stageEl()?.focus?.({ preventScroll: true });
    }));
    // Phase 25.16: Technician <-> End-User Live Support Chat Drawer
    const chatBtn = bodyEl.querySelector("#v2516-rd-chat-btn");
    const chatBadge = bodyEl.querySelector("#v2516-rd-chat-badge");
    const chatDrawer = bodyEl.querySelector("#v2516-rd-chat-drawer");
    const chatList = bodyEl.querySelector("#v2516-rd-chat-list");
    const chatInp = bodyEl.querySelector("#v2516-rd-chat-inp");
    const chatSendBtn = bodyEl.querySelector("#v2516-rd-chat-send");
    let rdChatOpen = false;
    let rdChatSeenSeq = 0;
    let rdChatLastSeq = 0;
    const setOvlChatBadge = (n) => {
      const b = bodyEl.querySelector("#v2516-rd-ovl-chat-badge");
      if (b) { b.textContent = String(n); b.style.display = n > 0 ? "" : "none"; }
    };
    // Fullscreen shows only the stage, so the chat drawer moves into it as a panel on the right, and back on exit.
    const chatDrawerHome = chatDrawer ? { parent: chatDrawer.parentElement, next: chatDrawer.nextSibling } : null;
    function placeRdChat() {
      const st = stageEl();
      if (!chatDrawer || !st || !chatDrawerHome) return;
      if (document.fullscreenElement === st) {
        if (chatDrawer.parentElement !== st) st.appendChild(chatDrawer);
        Object.assign(chatDrawer.style, { position: "absolute", top: "46px", right: "12px", bottom: "12px", zIndex: "5",
          maxHeight: "none", boxShadow: "0 12px 32px rgba(0,0,0,.5)" });
      } else {
        if (chatDrawer.parentElement !== chatDrawerHome.parent) chatDrawerHome.parent.insertBefore(chatDrawer, chatDrawerHome.next);
        Object.assign(chatDrawer.style, { position: "", top: "", right: "", bottom: "", zIndex: "", maxHeight: "", boxShadow: "" });
      }
    }
    document.addEventListener("fullscreenchange", placeRdChat);
    const renderRdChat = (msgs) => {
      if (!chatList || !Array.isArray(msgs)) return;
      if (!msgs.length) return;
      const latestSeq = Number(msgs[msgs.length - 1]?.seq || 0);
      if (latestSeq === rdChatLastSeq) return;
      rdChatLastSeq = latestSeq;
      chatList.innerHTML = msgs.map((m) => {
        const isTech = m.sender === "tech";
        const ts = String(m.ts || "").replace("T", " ").slice(11, 16);
        return `<div style="align-self:${isTech ? "flex-end" : "flex-start"};max-width:88%;padding:6px 9px;border-radius:8px;background:${isTech ? "rgba(56,189,248,0.18)" : "var(--panel)"};border:1px solid ${isTech ? "rgba(56,189,248,0.45)" : "var(--border)"}">
          <div style="font-size:10px;opacity:.72;margin-bottom:2px"><strong>${esc(m.author || (isTech ? "IT" : "User"))}</strong> · ${esc(ts)}</div>
          <div style="word-break:break-word;white-space:pre-wrap">${esc(m.text)}</div>
        </div>`;
      }).join("");
      chatList.scrollTop = chatList.scrollHeight;
      if (rdChatOpen) {
        rdChatSeenSeq = latestSeq;
        if (chatBadge) chatBadge.style.display = "none";
        setOvlChatBadge(0);
      } else {
        const unread = msgs.filter((m) => Number(m.seq || 0) > rdChatSeenSeq && m.sender === "user").length;
        setOvlChatBadge(unread);
        if (unread > 0 && document.fullscreenElement === stageEl()) {
          const bar = bodyEl.querySelector("#v56-rd-ovl");
          if (bar) bar.style.opacity = "1"; // a new reply in fullscreen: show the bar with the chat badge
        }
        if (chatBadge) {
          chatBadge.textContent = String(unread);
          chatBadge.style.display = unread > 0 ? "" : "none";
        }
      }
    };
    const toggleRdChat = (open) => {
      rdChatOpen = open !== undefined ? Boolean(open) : !rdChatOpen;
      if (chatDrawer) chatDrawer.style.display = rdChatOpen ? "flex" : "none";
      chatBtn?.classList.toggle("primary", rdChatOpen);
      bodyEl.querySelector("#v2516-rd-ovl-chat")?.classList.toggle("primary", rdChatOpen);
      if (rdChatOpen) {
        rdChatSeenSeq = rdChatLastSeq;
        if (chatBadge) chatBadge.style.display = "none";
        setOvlChatBadge(0);
        chatInp?.focus();
      }
    };
    chatBtn?.addEventListener("click", () => toggleRdChat());
    bodyEl.querySelector("#v2516-rd-ovl-chat")?.addEventListener("click", () => toggleRdChat());
    bodyEl.querySelector("#v2516-rd-chat-close")?.addEventListener("click", () => toggleRdChat(false));
    const sendRdChat = async () => {
      const txt = (chatInp?.value || "").trim();
      if (!txt) return;
      chatInp.value = "";
      try {
        await fetchJson("/api/v56/rmm-agent/rd/chat", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ session_id: sid, text: txt }),
        });
        const r = await fetchJson(`/api/v56/rmm-agent/rd/chat?session_id=${encodeURIComponent(sid)}&since=0`, { headers: rmmHeaders() });
        if (Array.isArray(r.messages)) renderRdChat(r.messages);
      } catch (e) { showToast(e.message, "err"); }
    };
    chatSendBtn?.addEventListener("click", sendRdChat);
    chatInp?.addEventListener("keydown", (ev) => {
      ev.stopPropagation();
      if (ev.key === "Enter") { ev.preventDefault(); sendRdChat(); }
    });

    // Picture quality & target FPS (default 30 FPS): remembered in this browser and sent when the session starts.
    let rdQuality = "balanced";
    try { rdQuality = localStorage.getItem("lanmap.rdQuality") || "balanced"; } catch (_) {}
    let rdTargetFps = 30;
    try { rdTargetFps = Math.max(8, Math.min(60, Number(localStorage.getItem("lanmap.rdFps") || 30))); } catch (_) {}
    let rdQualitySent = false;
    let rdCodecSent = false;
    let rdRtcPc = null;
    let rdRtcActive = false;
    let rdRtcTried = false;
    const setCodecPill = (label) => {
      const el = bodyEl.querySelector("#v78-rd-codec-pill");
      if (!el || (rdRtcActive && label && !label.startsWith("WebRTC"))) return; // the pictures from the server go on behind the video
      el.textContent = label;
      el.style.display = label ? "" : "none";
    };
    const negotiateRdCodec = async () => {
      sendInput({ type: "fps", fps: rdTargetFps });
      if (typeof VideoDecoder !== "function" || typeof VideoDecoder.isConfigSupported !== "function") return;
      try {
        for (const [name, cfgStr] of [["h264", "avc1.42E01F"], ["vp8", "vp8"], ["vp9", "vp09.00.10.08"]]) {
          const sup = await VideoDecoder.isConfigSupported({ codec: cfgStr, hardwareAcceleration: "prefer-hardware", optimizeForLatency: true });
          if (sup && sup.supported) { sendInput({ type: "codec", codec: name }); break; }
        }
      } catch (_) {}
      // WebRTC only when an admin turned it on (Settings → MSP & RMM) AND the agent advertises "rd-webrtc":
      // avoids a 4s wait on older agents and never contacts a STUN server while disabled.
      if (!rdRtcTried && (ag.features || []).includes("rd-webrtc") && typeof RTCPeerConnection === "function") {
        rdRtcTried = true;
        startRdWebRtc();
      }
    };
    // Back to the picture that comes through the server.
    const endRdWebRtc = (pc, mySid, state) => {
      if (rdRtcPc !== pc) return;
      rdRtcPc = null;
      rdRtcActive = false;
      try { pc.close(); } catch (_) {}
      const vidEl = bodyEl.querySelector("#v88-rd-video");
      if (vidEl) { vidEl.srcObject = null; vidEl.style.display = "none"; }
      if (imgEl?.src) imgEl.style.display = "block";
      setCodecPill("");
      if (active && mySid === sid) fetchJson("/api/v56/rmm-agent/rd/rtc/signal", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: mySid, kind: "state", state }) }).catch(() => {});
    };
    const startRdWebRtc = async () => {
      const mySid = sid;
      const here = () => active && sid === mySid;
      const sigUrl = "/api/v56/rmm-agent/rd/rtc/signal";
      const signal = (body) => fetchJson(sigUrl, { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: mySid, ...body }) });
      let init;
      try { init = await fetchJson(`${sigUrl}?session_id=${encodeURIComponent(mySid)}&since_ice=0`, { headers: rmmHeaders() }); } catch (_) { return; } // turned off
      if (!here()) return;
      const pc = new RTCPeerConnection({ iceServers: init.ice_servers || [] });
      rdRtcPc = pc;
      let stream = null;
      const showVideo = () => {
        const vidEl = bodyEl.querySelector("#v88-rd-video");
        if (!vidEl || !stream || pc.connectionState !== "connected") return; // a track without a connection is a black picture
        vidEl.srcObject = stream;
        vidEl.style.display = "block";
        if (imgEl) imgEl.style.display = "none";
        const ph = bodyEl.querySelector("#v56-rd-ph");
        if (ph) ph.style.display = "none";
        rdRtcActive = true;
        setCodecPill(`WebRTC H.264 · ${t("v88RdFpsN", "{n} FPS").replace("{n}", rdTargetFps)}`);
      };
      pc.ontrack = (ev) => { stream = ev.streams?.[0] || new MediaStream([ev.track]); showVideo(); };
      pc.onconnectionstatechange = () => {
        if (pc.connectionState === "connected") { showVideo(); if (here()) signal({ kind: "state", state: "connected" }).catch(() => {}); }
        else if (pc.connectionState === "failed" || pc.connectionState === "disconnected") endRdWebRtc(pc, mySid, "failed");
      };
      pc.onicecandidate = (ev) => {
        if (ev.candidate && here()) signal({ kind: "ice", candidate: ev.candidate.toJSON ? ev.candidate.toJSON() : ev.candidate }).catch(() => {});
      };
      try {
        pc.addTransceiver("video", { direction: "recvonly" });
        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);
        await signal({ kind: "offer", sdp: offer.sdp });
        let iceSeq = 0;
        const early = [];
        const deadline = Date.now() + 4000; // the picture through the server goes on meanwhile
        while (here() && rdRtcPc === pc && Date.now() < deadline && pc.connectionState !== "connected") {
          await new Promise((r) => setTimeout(r, 500));
          if (!here()) break;
          const st = await fetchJson(`${sigUrl}?session_id=${encodeURIComponent(mySid)}&since_ice=${iceSeq}`, { headers: rmmHeaders() }).catch(() => null);
          if (!st || st.stop) break;
          if (st.answer?.sdp && !pc.currentRemoteDescription) await pc.setRemoteDescription({ type: "answer", sdp: st.answer.sdp });
          for (const ic of (st.ice_candidates || [])) {
            iceSeq = Math.max(iceSeq, Number(ic.seq || 0));
            if (ic.candidate) early.push(ic.candidate);
          }
          // Candidates can only be used once the answer is there.
          while (pc.currentRemoteDescription && early.length) { try { await pc.addIceCandidate(early.shift()); } catch (_) {} }
        }
      } catch (e) { console.warn("Remote Desktop WebRTC:", e); }
      if (pc.connectionState !== "connected") endRdWebRtc(pc, mySid, "fallback_ws");
    };
    const fpsSel = bodyEl.querySelector("#v88-rd-fps");
    if (fpsSel) {
      fpsSel.value = String(rdTargetFps);
      fpsSel.addEventListener("change", () => {
        rdTargetFps = Math.max(8, Math.min(60, Number(fpsSel.value || 30)));
        try { localStorage.setItem("lanmap.rdFps", String(rdTargetFps)); } catch (_) {}
        sendInput({ type: "fps", fps: rdTargetFps });
        stageEl()?.focus?.({ preventScroll: true });
      });
    }
    let rdAsSystem = null;
    const setRdQuality = (lvl, send) => {
      rdQuality = lvl;
      try { localStorage.setItem("lanmap.rdQuality", lvl); } catch (_) {}
      bodyEl.querySelectorAll(".v56-rd-q").forEach((sel) => { sel.value = lvl; });
      if (send) sendInput({ type: "quality", level: lvl });
    };
    setRdQuality(rdQuality, false);
    bodyEl.querySelectorAll(".v56-rd-q").forEach((sel) => sel.addEventListener("change", () => {
      setRdQuality(sel.value, true);
      stageEl()?.focus?.({ preventScroll: true });
    }));
    // Phase 23.9: Fit / 1:1 zoom toggle
    let rdZoom11 = false;
    bodyEl.querySelector("#v78-rd-zoom")?.addEventListener("click", () => {
      rdZoom11 = !rdZoom11;
      const zBtn = bodyEl.querySelector("#v78-rd-zoom");
      const stg = bodyEl.querySelector("#v56-rd-stage");
      const im = bodyEl.querySelector("#v56-rd-img");
      if (zBtn) zBtn.textContent = rdZoom11 ? "1:1" : t("v78RdZoomFit", "Fit");
      if (stg) stg.style.overflow = rdZoom11 ? "auto" : "hidden";
      if (im) Object.assign(im.style, rdZoom11 ? { width: "auto", height: "auto", maxWidth: "none", maxHeight: "none" } : { width: "", height: "", maxWidth: "100%", maxHeight: "65vh" });
    });
    // Phase 23.5: Bidirectional clipboard sync toggle + Drag-and-Drop file transfer onto RD canvas
    let rdClipSyncOn = true;
    bodyEl.querySelector("#v78-rd-clipsync")?.addEventListener("click", () => {
      rdClipSyncOn = !rdClipSyncOn;
      const cb = bodyEl.querySelector("#v78-rd-clipsync");
      if (cb) {
        cb.classList.toggle("primary", rdClipSyncOn);
        cb.textContent = rdClipSyncOn ? t("v78RdClipSyncOn", "Clipboard: ON") : t("v78RdClipSyncOff", "Clipboard: OFF");
      }
    });
    function resolveRemoteDesktopDir() {
      const _tel = ag.telemetry || {};
      const _logged = Array.isArray(_tel.logged_in_users) ? _tel.logged_in_users : [];
      const _accts = Array.isArray(_tel.user_accounts) ? _tel.user_accounts : [];
      const _rawUser = _logged[0]
        || (_accts.find((u) => u && typeof u === "object" && u.active)?.name)
        || (_accts.find((u) => {
          const n = String(typeof u === "string" ? u : (u?.name || "")).toLowerCase();
          return n && !/^(administrator|guest|defaultaccount|wdagutilityaccount|wsiaccount|system|local service|network service)$/.test(n);
        })?.name)
        || (typeof _accts[0] === "string" ? _accts[0] : (_accts[0]?.name || ""));
      const _user = String(_rawUser || "").replace(/^.*\\/, "").trim();
      const _os = String(ag.os || "").toLowerCase();
      return _os === "windows"
        ? (_user ? `C:\\Users\\${_user}\\Desktop` : "C:\\Users\\Public\\Desktop")
        : (_os === "darwin" || _os === "macos"
          ? (_user ? `/Users/${_user}/Desktop` : "/Users")
          : (_user === "root" ? "/root/Desktop" : (_user ? `/home/${_user}/Desktop` : "/home")));
    }
    // Files over 12 KB (or several at once) open the file manager with the files picked on this
    // computer's side and the remote user's Desktop as the destination.
    function openDropInFileManager(files) {
      if (!(ag.features || []).includes("fs-helper")) {
        showToast(t("v69FmNeedsUpdate", "This agent has no file manager yet. Update the agent first."), "err");
        return;
      }
      if (files.some((x) => x.size > 25 * 1024 * 1024)) { showToast(t("v87RdDropMax", "Max drag-and-drop file size is 25 MB"), "err"); return; }
      showToast(t("v78RdDropOpenFm", "Opening File Manager to transfer {name}…").replace("{name}", files.map((x) => x.name).join(", ")), "ok");
      openRemoteFileManager(ag, files, resolveRemoteDesktopDir());
    }
    const ovl = bodyEl.querySelector("#v56-rd-ovl");
    let ovlTmr = 0;
    const showOvl = () => {
      if (!ovl || !document.fullscreenElement) return;
      ovl.style.opacity = "1";
      clearTimeout(ovlTmr);
      ovlTmr = setTimeout(() => { if (!ovl.matches(":hover") && !ovl.contains(document.activeElement)) ovl.style.opacity = "0"; }, 2500);
    };
    stageEl()?.addEventListener("mousemove", (ev) => {
      const st = stageEl();
      if (st && ev.clientY - st.getBoundingClientRect().top < 48) showOvl();
    });
    ovl?.addEventListener("mouseleave", showOvl);
    bodyEl.querySelector("#v56-rd-ovl-exit")?.addEventListener("click", () => document.exitFullscreen?.().catch(() => {}));
    bodyEl.querySelector("#v56-rd-ovl-cad")?.addEventListener("click", () => bodyEl.querySelector("#v56-rd-cad")?.click());
    function onRdFullscreen() {
      const img = bodyEl.querySelector("#v56-rd-img");
      const stage = bodyEl.querySelector("#v56-rd-stage");
      if (ovl) {
        ovl.style.display = document.fullscreenElement === stage ? "flex" : "none";
        if (document.fullscreenElement === stage) showOvl();
      }
      if (img && !document.fullscreenElement) Object.assign(img.style, { width: "", height: "", maxWidth: "100%", maxHeight: "68vh" });
      if (stage && !document.fullscreenElement) Object.assign(stage.style, { borderRadius: "8px", border: "1px solid var(--border)" });
    }
    document.addEventListener("fullscreenchange", onRdFullscreen);
    bodyEl.querySelector("#v56-rd-cad")?.addEventListener("click", async () => {
      if (rdAsSystem === false) {
        window.LanMapUI?.toast?.(t("v65RdCadNeedsSystem", "Ctrl+Alt+Del needs the remote helper to run as SYSTEM. On this computer it runs as the signed-in user, so Windows ignores it."), "err");
        return;
      }
      try {
        await fetchJson("/api/v56/rmm-agent/rd/input", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: sid, type: "cad" }) });
        showToast(t("v56RdCadSent", "Ctrl+Alt+Del sent to the remote computer."), "ok");
      } catch (e) { showToast(e.message, "err"); }
    });
    bodyEl.querySelector("#v56-rd-fix-headless")?.addEventListener("click", async () => {
      const btn = bodyEl.querySelector("#v56-rd-fix-headless");
      if (btn) btn.disabled = true;
      let vddBlock = "Write-Output 'Virtual Display Driver script unavailable from the server.'";
      try {
        const vb = await fetchJson("/api/v56/rmm-agent/virtual-display-block", { headers: rmmHeaders() });
        if (vb && vb.script) vddBlock = vb.script;
      } catch (_) {}
      const psScript = [
        "$ErrorActionPreference = 'Continue'",
        "$agentVer = (& 'C:\\Program Files\\LAN-NOC-Agent\\lannoc-agent.exe' --version 2>$null) -join ' '",
        "if (-not $agentVer) { $agentVer = 'unknown' }",
        "Write-Output ('Agent binary: ' + $agentVer)",
        "$monitors = @(Get-CimInstance -Namespace root\\wmi -ClassName WmiMonitorBasicDisplayParams -ErrorAction SilentlyContinue)",
        "$gpus = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)",
        "$hasVdd = ($gpus -match 'Virtual Display|Parsec|IddSample|Indirect|VMware|Hyper-V|QXL|VirtIO|Red Hat|VBox').Count -gt 0",
        "Write-Output ('Monitors detected: ' + $monitors.Count + ' | Video adapters: ' + ($gpus -join ', '))",
        "if ($monitors.Count -eq 0 -and -not $hasVdd) {",
        "  Write-Output 'No monitor or virtual display detected: installing the Virtual Display Driver...'",
        ...String(vddBlock).split("\n").filter(Boolean).map((l) => "  " + l),
        "} else {",
        "  Write-Output 'Display surface / virtual adapter already present.'",
        "}",
        "$qsRaw = (query session 2>&1) | Out-String",
        "Write-Output ('Sessions:`n' + $qsRaw.Trim())",
        "$qs = $qsRaw -split \"`r?`n\"",
        "$attached = $false",
        "foreach ($ln in $qs) {",
        "  if ($ln -match '\\s+(\\d+)\\s+(Disc|Active)\\s') {",
        "    $id = [int]$Matches[1]",
        "    if ($id -gt 0 -and ($ln -notmatch 'console')) {",
        "      Write-Output ('Attaching session ' + $id + ' to console via tscon...')",
        "      & tscon $id /dest:console 2>&1 | Out-String | Write-Output",
        "      $attached = $true; break",
        "    }",
        "  }",
        "}",
        "if (-not $attached) { Write-Output 'No disconnected/RDP user session needed tscon transfer (Console already active).' }",
      ].join("\n");
      try {
        const res = await fetchJson("/api/v56/rmm-agent/dispatch", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({
            agent_id: ag.agent_id,
            shell: "powershell",
            script_name: "Fix Headless Display (tscon + Virtual Display)",
            script: psScript,
          }),
        });
        const cmdId = res.cmd_id || res.command?.cmd_id || "";
        const pb = document.createElement("div");
        pb.style.cssText = "display:flex;flex-direction:column;gap:10px";
        pb.innerHTML = `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
            <span id="v56-hf-lbl" style="font-size:12.5px;font-weight:600">${esc(t("v56RdFixRunning", "Running headless display fix on endpoint (Virtual Display check + tscon)…"))}</span>
            <span id="v56-hf-pct" class="badge">${esc(window.LanNocEpTools.stageText("queued"))}</span>
          </div>
          <pre id="v56-hf-out" style="margin:0;padding:8px 10px;border-radius:8px;background:#090d16;border:1px solid var(--border);font-size:11px;max-height:190px;overflow:auto;white-space:pre-wrap;color:#cbd5e1">${esc(t("v56RdFixQueued", "Command queued — waiting for next agent check-in…"))}</pre>
          <div style="display:flex;justify-content:flex-end;gap:8px">
            <button type="button" class="btn xs primary" id="v56-hf-reconn" style="display:none">${ico("monitor", 12)} ${esc(t("v56RdFixReconnect", "Reconnect Remote Desktop"))}</button>
            <button type="button" class="btn xs" id="v56-hf-close">${esc(t("closeBtn", "Close"))}</button>
          </div>
        `;
        const hfModal = window.LanMapUI?.openModal?.({
          title: `${t("v56RdFixTitle", "Fix Headless Display")} — ${ag.hostname}`,
          icon: "monitor",
          maxWidth: "560px",
          content: pb,
        });
        pb.querySelector("#v56-hf-close")?.addEventListener("click", () => hfModal?.close?.());
        pb.querySelector("#v56-hf-reconn")?.addEventListener("click", async () => {
          hfModal?.close?.();
          await cleanup();
          window.LanMapUI?.closeModal?.(modal);
          setTimeout(() => openWindowsRemoteDesktop(ag), 250);
        });
        const { follow, failText, stageText } = window.LanNocEpTools;
        const at = (id) => pb.querySelector(`#v56-hf-${id}`);
        const fix = await follow(ag.agent_id, cmdId, (stage) => { at("pct").textContent = stageText(stage); }, 10);
        if (fix?.output) at("out").textContent = fix.output;
        at("pct").textContent = fix?.ok ? "✓" : t("v87StFailed", "Failed");
        at("pct").className = `badge ${fix?.ok ? "ok" : "err"}`;
        at("lbl").textContent = fix?.ok ? t("v56RdFixDone", "Headless display fix finished! Click Reconnect Remote Desktop below.")
          : fix ? t("v56RdFixFailed", "Headless display fix reported an error — check output below.") : failText(null);
        at("reconn").style.display = "";
      } catch (e) {
        showToast(e.message, "err");
      } finally {
        if (btn) setTimeout(() => { btn.disabled = false; }, 3000);
      }
    });
    bodyEl.querySelector("#v56-rd-stop")?.addEventListener("click", async () => {
      await cleanup();
      window.LanMapUI?.closeModal?.(modal);
    });
    const rdStartTs = Date.now();
    const fixBtn = bodyEl.querySelector("#v56-rd-fix-headless");
    const checkFrameBlank = () => {
      if (!imgEl || !fixBtn || !imgEl.naturalWidth) return;
      try {
        const cv = document.createElement("canvas");
        cv.width = 8; cv.height = 8;
        const cx = cv.getContext("2d");
        if (!cx) return;
        cx.drawImage(imgEl, 0, 0, 8, 8);
        const d = cx.getImageData(0, 0, 8, 8).data;
        let uniformFallback = true;
        for (let i = 0; i < d.length; i += 4) {
          const isSlate = Math.abs(d[i] - 15) <= 8 && Math.abs(d[i + 1] - 23) <= 8 && Math.abs(d[i + 2] - 42) <= 8;
          const isBlack = d[i] <= 8 && d[i + 1] <= 8 && d[i + 2] <= 8;
          if (!isSlate && !isBlack) { uniformFallback = false; break; }
        }
        fixBtn.style.display = uniformFallback ? "" : "none";
      } catch (_) {}
    };
    imgEl?.addEventListener("load", checkFrameBlank);
    let frameSeq = -1;
    let clipSeq = 0;
    let remoteClip = "";
    const clipBtn = bodyEl.querySelector("#v56-rd-clip");
    const copyRemoteClip = async (quiet) => {
      try {
        await navigator.clipboard.writeText(remoteClip);
        if (clipBtn) clipBtn.style.display = "none";
        showToast(t("v56RdClipCopied", "Text copied on the remote computer is now on your clipboard."), "ok");
      } catch (_) {
        if (clipBtn) clipBtn.style.display = "";
        if (!quiet) showToast(t("v56RdClipBlocked", "The browser blocked clipboard access."), "err");
      }
    };
    clipBtn?.addEventListener("click", () => copyRemoteClip(false));
    // Phase 23.11: Offscreen canvas compositor for 64x64 dirty-tile diffs + WebCodecs H.264/VP9 decoder
    const rdCompCv = document.createElement("canvas");
    const rdCompCtx = rdCompCv.getContext("2d");
    let rdHasKeyframe = false;
    let rdVdec = null;
    let rdVdecCodec = "";
    const drawImgFromB64 = (b64) => new Promise((resolve) => {
      const im = new Image();
      im.onload = () => resolve(im);
      im.onerror = () => resolve(null);
      im.src = `data:image/jpeg;base64,${b64}`;
    });
    const ensureWebCodecsDecoder = (codecName) => {
      if (typeof VideoDecoder !== "function" || !rdCompCtx) return null;
      const cfgCodec = codecName === "vp9" ? "vp09.00.10.08" : (codecName === "vp8" ? "vp8" : "avc1.42E01F");
      if (rdVdec && rdVdecCodec === cfgCodec && rdVdec.state === "configured") return rdVdec;
      try { rdVdec?.close(); } catch (_) {}
      try {
        rdVdec = new VideoDecoder({
          output: (vf) => {
            try {
              if (rdCompCv.width !== vf.displayWidth || rdCompCv.height !== vf.displayHeight) {
                rdCompCv.width = vf.displayWidth; rdCompCv.height = vf.displayHeight;
              }
              rdCompCtx.drawImage(vf, 0, 0);
              rdHasKeyframe = true;
              if (imgEl) { imgEl.src = rdCompCv.toDataURL("image/jpeg", 0.9); imgEl.style.display = "block"; }
              const ph = bodyEl.querySelector("#v56-rd-ph"); if (ph) ph.style.display = "none";
            } finally { vf.close(); }
          },
          error: () => { rdVdec = null; },
        });
        rdVdec.configure({ codec: cfgCodec, optimizeForLatency: true });
        rdVdecCodec = cfgCodec;
        return rdVdec;
      } catch (_) { rdVdec = null; return null; }
    };
    let rdSlowStreak = 0;
    const reconnectRd = async (manual = false) => {
      if (rdReconnecting || !active) return;
      rdReconnecting = true;
      rdLastAutoReconnTs = Date.now();
      const oldSid = sid;
      try {
        let res = null;
        try {
          res = await fetchJson("/api/v56/rmm-agent/rd/start", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: ag.agent_id, operator: _rmmActiveGroupId, reason, lang: window.LanMapI18n?.getLang?.() }),
          });
        } catch (e) {
          if (manual && e.stepUpRequired) {
            _rmmStepUpToken = ""; _rmmStepUpExp = 0;
            if (await ensureRmmStepUp(`${t("v68LogRd", "Remote Desktop")} (${ag.hostname})`)) {
              res = await fetchJson("/api/v56/rmm-agent/rd/start", {
                method: "POST",
                headers: rmmHeaders(),
                body: JSON.stringify({ agent_id: ag.agent_id, operator: _rmmActiveGroupId, reason, lang: window.LanMapI18n?.getLang?.() }),
              });
            }
          } else if (manual) {
            showToast(e.message, "err");
          }
        }
        if (res && res.session && res.session.session_id) {
          // Swap sid BEFORE stopping oldSid so any waking poll on oldSid is ignored instead of ending the loop!
          sid = res.session.session_id;
          frameSeq = -1;
          clipSeq = -1;
          rdQualitySent = false;
          rdCodecSent = false;
          rdHasKeyframe = false;
          rdStaleSinceTs = 0;
          try { rdWs?.close(); } catch (_) {}
          rdWs = null;
          rdWsActive = false;
          try { rdRtcPc?.close(); } catch (_) {}
          rdRtcPc = null; rdRtcActive = false; rdRtcTried = false;
          fetchJson("/api/v56/rmm-agent/rd/stop", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: oldSid }) }).catch(() => {});
          const staleOvl = bodyEl.querySelector("#v78-rd-stale-ovl");
          if (staleOvl) staleOvl.style.display = "none";
          if (imgEl) { imgEl.style.display = "none"; imgEl.style.opacity = "1"; }
          const ph = bodyEl.querySelector("#v56-rd-ph");
          if (ph) { ph.style.display = "block"; ph.textContent = t("v78RdReconnecting", "Rebooting / Reconnecting…"); }
          const stEl = bodyEl.querySelector("#v56-rd-status");
          if (stEl) { stEl.className = "v24-pill warn"; stEl.textContent = t("v78RdReconnecting", "Rebooting / Reconnecting…"); }
          openRdWs(sid);
        }
      } finally {
        rdReconnecting = false;
      }
    };
    bodyEl.querySelector("#v78-rd-reconnect")?.addEventListener("click", () => reconnectRd(true));
    // The server ended it without us (signed out, role taken away, session forgotten).
    const endRd = (why) => {
      active = false;
      const stEl = bodyEl.querySelector("#v56-rd-status");
      if (stEl) { stEl.className = "v24-pill err"; stEl.textContent = t("v56RdEnded", "Session Ended"); }
      showToast(why, "err");
    };
    const applyRdPayload = async (p, pollMs = 0) => {
      if (!active || !p) return;
      const stEl = bodyEl.querySelector("#v56-rd-status");
      if (p.refused) { endRd(refusalText(p)); return; }
      if (p.width) screenW = p.width;
      if (p.height) screenH = p.height;
      const gotNewFrame = typeof p.frame_seq === "number" && p.frame_seq > frameSeq;
      if (typeof p.frame_seq === "number") frameSeq = p.frame_seq;
      const wsTag = rdWsActive ? " · WS" : "";
      const hasTiles = Array.isArray(p.tiles) && p.tiles.length > 0;
      if (p.frame_b64 && imgEl) {
        const im = await drawImgFromB64(p.frame_b64);
        if (im && rdCompCtx) {
          if (rdCompCv.width !== im.naturalWidth || rdCompCv.height !== im.naturalHeight) {
            rdCompCv.width = im.naturalWidth; rdCompCv.height = im.naturalHeight;
          }
          rdCompCtx.drawImage(im, 0, 0);
          rdHasKeyframe = true;
        }
        if (!hasTiles) imgEl.src = `data:image/jpeg;base64,${p.frame_b64}`;
        if (!rdRtcActive) imgEl.style.display = "block";
        setCodecPill("JPEG" + wsTag);
        const ph = bodyEl.querySelector("#v56-rd-ph");
        if (ph) ph.style.display = "none";
      }
      if (p.video_chunk_b64) {
        const dec = ensureWebCodecsDecoder(p.video_codec || "h264");
        if (dec) {
          try {
            const bin = Uint8Array.from(atob(p.video_chunk_b64), (c) => c.charCodeAt(0));
            dec.decode(new EncodedVideoChunk({ type: p.video_keyframe ? "key" : "delta", timestamp: performance.now() * 1000, data: bin }));
            const cname = (p.video_codec || "h264").toUpperCase();
            const encTag = p.hw_encoder ? ` (${p.hw_encoder})` : "";
            const fpsTag = p.actual_fps > 0 ? ` · ${t("v88RdFpsN", "{n} FPS").replace("{n}", Math.round(p.actual_fps))}` : "";
            setCodecPill(`${cname}${encTag}${fpsTag}${wsTag}`);
            if (hasTiles) await dec.flush();
          } catch (_) {}
        }
      }
      if (hasTiles && rdHasKeyframe && rdCompCtx && imgEl) {
        const decoded = await Promise.all(p.tiles.map(async (tl) => ({ tl, im: await drawImgFromB64(tl.b64) })));
        for (const { tl, im } of decoded) {
          if (im) rdCompCtx.drawImage(im, Number(tl.x || 0), Number(tl.y || 0), Number(tl.w || im.naturalWidth), Number(tl.h || im.naturalHeight));
        }
        imgEl.src = rdCompCv.toDataURL("image/jpeg", 0.92);
        if (!rdRtcActive) imgEl.style.display = "block";
        setCodecPill("Tiles" + wsTag);
      }
      if (frameSeq <= 0 && fixBtn && !isMacAgent(ag) && (Date.now() - rdStartTs) > 15000) {
        fixBtn.style.display = "";
      }
      if (gotNewFrame && pollMs > 1800 && rdQuality !== "low") {
        rdSlowStreak += 1;
        if (rdSlowStreak >= 3) {
          rdSlowStreak = 0;
          const nextQ = rdQuality === "full" ? "high" : (rdQuality === "high" ? "balanced" : "low");
          setRdQuality(nextQ, true);
        }
      } else if (gotNewFrame) {
        rdSlowStreak = 0;
      }
      if (typeof p.clip_seq === "number" && p.clip_seq > clipSeq) {
        clipSeq = p.clip_seq;
        if (rdClipSyncOn && typeof p.clipboard === "string" && p.clipboard) { remoteClip = p.clipboard; copyRemoteClip(true); }
      }
      if (typeof p.as_system === "boolean") rdAsSystem = p.as_system;
      const capNote = bodyEl.querySelector("#v56-rd-capnote");
      const macPerm = p.capture_ok === false && /^macos_permission:/.test(p.capture_error || "") ? String(p.capture_error).slice(17).split(",").filter(Boolean) : null;
      const guideEl = bodyEl.querySelector("#v76-rd-macguide");
      if (guideEl) {
        guideEl.style.display = macPerm ? "block" : "none";
        const key = macPerm ? macPerm.join(",") : "";
        if (macPerm && guideEl.dataset.k !== key) {
          guideEl.dataset.k = key;
          const step = (perm) => perm === "screen"
            ? t("v76MacPermScreen", "Screen Recording: lets Z9 Control Center see the screen.")
            : t("v76MacPermAx", "Accessibility: lets Z9 Control Center move the mouse and type.");
          guideEl.innerHTML = `
            <div style="font-weight:700;margin-bottom:6px">${ico("shield", 13)} ${esc(t("v76MacGuideTitle", "The Mac user has to allow Z9 Control Center once"))}</div>
            <div style="margin-bottom:6px">${esc(t("v76MacGuideIntro", "macOS only lets a program see the screen and control the mouse after someone at the Mac allows it. Nobody can do this remotely. Talk the user through these steps (on the phone, for example):"))}</div>
            <ol style="margin:0 0 6px 18px;padding:0;line-height:1.55">
              <li>${esc(t("v76MacGuide1", "Open the Apple menu > System Settings > Privacy & Security (on macOS 12 and older: System Preferences > Security & Privacy > Privacy)."))}</li>
              ${macPerm.map((perm) => `<li>${esc(t("v76MacGuide2", "Open {0} and switch on LAN NOC Agent.").replace("{0}", perm === "screen" ? t("v76MacPermScreenName", "Screen Recording") : t("v76MacPermAxName", "Accessibility")))} <span class="hint" style="margin:0">(${esc(step(perm))})</span></li>`).join("")}
              <li>${esc(t("v76MacGuide3", "If LAN NOC Agent is not in the list: click +, press Cmd+Shift+G, type /Library/Application Support/LAN-NOC/LAN NOC Agent.app and click Open."))}</li>
              <li>${esc(t("v76MacGuideOld", "An entry called lannoc-agent is from an older version and no longer counts: remove it with −."))}</li>
              <li>${esc(t("v76MacGuide4", "If macOS asks to quit and reopen the app, choose Later. Z9 Control Center notices the change by itself within a few seconds and the picture appears."))}</li>
            </ol>
            <div style="margin:0 0 6px">${esc(t("v76MacGuideStuck", "Everything is switched on but no picture after 30 seconds? Click Disconnect and start Remote Desktop again."))}</div>
            <div class="hint" style="margin:0;font-size:11px">${esc(t("v76MacGuideNote", "Still missing: {0}. The agent is not signed by Apple, so macOS may ask again after an agent update. Organisations can pre-approve Accessibility with their own MDM privacy profile, or sign their own build of the agent.").replace("{0}", macPerm.map((x) => x === "screen" ? t("v76MacPermScreenName", "Screen Recording") : t("v76MacPermAxName", "Accessibility")).join(", ")))}</div>`;
        }
        const ph = bodyEl.querySelector("#v56-rd-ph");
        if (ph && macPerm && frameSeq <= 0) ph.textContent = t("v76MacWaitPerm", "Waiting for the Mac user to allow screen access…");
      }
      if (capNote) {
        const bad = p.capture_ok === false && !macPerm;
        capNote.style.display = bad ? "block" : "none";
        if (bad) capNote.textContent = p.as_system === false
          ? t("v65RdCapUser", "The remote helper runs as the signed-in user, so the lock / sign-in screen cannot be shown. Starting it as SYSTEM failed on this computer: see this session's launch command in the endpoint's command history for the reason.")
          : /BitBlt \(error 5\)/.test(p.capture_error || "")
            ? t("v66RdCapRdp", "Windows does not draw this session right now: it is a Remote Desktop (RDP) session whose window is closed, minimized or covered by the lock screen. Close the RDP connection to this computer, or use Fix Headless Display, then reconnect.")
            : t("v65RdCapFail", "The remote screen cannot be captured right now (desktop: {d}). It usually returns when the computer is unlocked.").replace("{d}", p.desktop || "?") + (p.capture_error ? ` (${p.capture_error})` : "");
      }
      if (Array.isArray(p.monitors)) syncRdMonitors(p.monitors, p.active_monitor);
      if (typeof p.privacy_curtain === "boolean") syncPrivacyBtn(p.privacy_curtain);
      if (Array.isArray(p.wts_sessions) && p.wts_sessions.length) syncRdWtsSessions(p.wts_sessions, p.active_wts_session);
      if (Array.isArray(p.chat_messages) && p.chat_messages.length) renderRdChat(p.chat_messages);
      const isStale = (p.status === "active" && typeof p.agent_sync_age_sec === "number" && p.agent_sync_age_sec > 12)
        || (p.status === "connecting" && typeof p.agent_sync_age_sec === "number" && p.agent_sync_age_sec > 35);
      if (isStale) {
        if (!rdStaleSinceTs) rdStaleSinceTs = Date.now() - Math.round((p.agent_sync_age_sec || 12) * 1000);
      } else {
        rdStaleSinceTs = 0;
      }
      const staleOvl = bodyEl.querySelector("#v78-rd-stale-ovl");
      if (staleOvl) staleOvl.style.display = isStale ? "flex" : "none";
      if (imgEl) imgEl.style.opacity = isStale ? "0.45" : "1";
      if (isStale && !rdReconnecting && (Date.now() - rdLastAutoReconnTs) > 15000) {
        rdLastAutoReconnTs = Date.now();
        fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() }).then((lst) => {
          const curAg = (lst?.agents || []).find((a) => a.agent_id === ag.agent_id);
          const seenMs = Number(curAg?.last_seen_ts || 0) * 1000;
          if (curAg && curAg.online && seenMs > rdStaleSinceTs + 3000) {
            reconnectRd(false);
          }
        }).catch(() => {});
      }
      if (stEl) {
        if (p.status === "active") {
          if (isStale) {
            stEl.className = "v24-pill warn"; stEl.textContent = t("v78RdReconnecting", "Rebooting / Reconnecting…");
          } else {
            stEl.className = "v24-pill ok"; stEl.textContent = t("v56RdConnected", "Connected");
          }
          if (!rdQualitySent) { rdQualitySent = true; if (rdQuality !== "balanced") sendInput({ type: "quality", level: rdQuality }); }
          if (!rdCodecSent) { rdCodecSent = true; negotiateRdCodec(); }
        }
        else if (p.status === "denied") { stEl.className = "v24-pill err"; stEl.textContent = t("v56RdDenied", "Denied by user"); active = false; }
        else if (p.status === "locked") {
          stEl.className = "v24-pill err"; stEl.textContent = t("v56RdLockedPill", "Nobody to approve"); active = false;
          showToast(t("v56RdLockedMsg", "The computer is locked or nobody is signed in, so nobody can approve the session. To reach the sign-in screen, set the agent to Server with unattended access and consent off."), "err");
        }
        else if (p.status === "failed" || p.status === "not_connected") {
          active = false;
          stEl.className = "v24-pill err"; stEl.textContent = t("v70PtyFailed", "Could not start");
          const ph = bodyEl.querySelector("#v56-rd-ph");
          if (ph) { ph.style.display = "block"; ph.textContent = p.status === "failed" && p.error ? p.error : t("liveErrNoConnect", "The endpoint did not connect in time. It may be offline."); }
        }
        else if (p.status === "ended" || p.stop) { stEl.className = "v24-pill"; stEl.textContent = t("v56RdEnded", "Session Ended"); active = false; }
      }
    };
    let rdHttpLoopRunning = false;
    const startRdHttpFallback = async () => {
      if (rdHttpLoopRunning) return;
      rdHttpLoopRunning = true;
      try {
        while (active && !rdWsActive) {
          try {
            const pollSid = sid;
            const tPoll0 = performance.now();
            const p = await fetchJson(`/api/v56/rmm-agent/rd/poll?session_id=${encodeURIComponent(pollSid)}&since_frame=${frameSeq}&since_clip=${clipSeq}&wait=15`, { headers: rmmHeaders() });
            if (!active) break;
            if (pollSid !== sid) continue;
            await applyRdPayload(p, performance.now() - tPoll0);
          } catch (e) {
            if (active && sessionLost(e)) { endRd(e.message); break; }
            await new Promise((r) => setTimeout(r, 1500));
          }
        }
      } finally {
        rdHttpLoopRunning = false;
      }
    };
    const openRdWs = (targetSid) => {
      try {
        const wsProto = location.protocol === "https:" ? "wss:" : "ws:";
        const ws = new WebSocket(`${wsProto}//${location.host}/api/v56/rmm-agent/rd/ws?session_id=${encodeURIComponent(targetSid)}&role=${encodeURIComponent(_rmmActiveGroupId || "ugrp_admins")}`);
        rdWs = ws;
        let msgChain = Promise.resolve();
        ws.onopen = () => {
          if (rdWs !== ws || targetSid !== sid) { try { ws.close(); } catch (_) {} return; }
          rdWsActive = true;
        };
        ws.onmessage = (ev) => {
          if (rdWs !== ws || targetSid !== sid || !active) return;
          msgChain = msgChain.then(async () => {
            try { await applyRdPayload(JSON.parse(ev.data), 0); } catch (_) {}
          });
        };
        ws.onerror = () => { try { ws.close(); } catch (_) {} };
        ws.onclose = () => {
          if (rdWs === ws) {
            rdWs = null;
            rdWsActive = false;
            if (active && targetSid === sid) startRdHttpFallback();
          }
        };
      } catch (_) {
        startRdHttpFallback();
      }
    };
    openRdWs(sid);
  }
  let _rmmSelId = "";
  // A network probe's page (site and notes); only when no endpoint is open.
  let _rmmProbeId = "";
  let _rmmSearch = "";
  let _rmmFilter = "all"; // all | online | offline | updates | alerts
  // Start page: endpoint table sorted by this column (click a header); _rmmSelId set = one endpoint's page.
  let _rmmSort = { key: "hostname", dir: 1 };
  // Endpoint list columns the user can show or hide (remembered in this browser).
  const RMM_COLS_KEY = "lanmap_rmm_cols_v1";
  const RMM_COLS_DEFAULT = ["os", "ip", "cust", "site", "loc", "cpu", "mem", "av", "enc", "updates", "alerts", "seen", "ver"];
  // Columns added in a later version show up once for people who saved their own choice before;
  // after that their choice stands (RMM_COLS_SEEN_KEY remembers which columns they were offered).
  const RMM_COLS_SEEN_KEY = "lanmap_rmm_cols_seen_v1";
  let _rmmCols = (() => {
    let cols = null;
    try { const v = JSON.parse(localStorage.getItem(RMM_COLS_KEY) || "null"); if (Array.isArray(v)) cols = v; } catch (_) {}
    if (!cols) return RMM_COLS_DEFAULT.slice();
    let seen = null;
    try { const v = JSON.parse(localStorage.getItem(RMM_COLS_SEEN_KEY) || "null"); if (Array.isArray(v)) seen = v; } catch (_) {}
    if (!seen) seen = RMM_COLS_DEFAULT.filter((k) => k !== "loc" && k !== "cust"); // the default columns before "loc" and "cust" existed
    const added = RMM_COLS_DEFAULT.filter((k) => !seen.includes(k) && !cols.includes(k));
    if (added.length) {
      cols = RMM_COLS_DEFAULT.filter((k) => cols.includes(k) || added.includes(k)).concat(cols.filter((k) => !RMM_COLS_DEFAULT.includes(k)));
      try { localStorage.setItem(RMM_COLS_KEY, JSON.stringify(cols)); } catch (_) {}
    }
    try { localStorage.setItem(RMM_COLS_SEEN_KEY, JSON.stringify(RMM_COLS_DEFAULT)); } catch (_) {}
    return cols;
  })();
  let _rmmColsOpen = false;
  let _rmmRoleEditId = ""; // role (user group) loaded into the editor
  let _rmmEpTab = "overview"; // endpoint page: open tab, kept across refreshes and endpoints
  let _rmmAppsQ = "";

  function isRmmTabEnabled(enrolledCount = -1) {
    try {
      const v = localStorage.getItem(RMM_TAB_KEY);
      if (v === "1") return true;
      if (v === "0") return false;
      if (enrolledCount >= 0) return enrolledCount > 0;
      if (_rmmAgentsCache.length > 0) return true;
      return localStorage.getItem(RMM_SEEN_KEY) === "1";
    } catch (_) {}
    return enrolledCount > 0 || _rmmAgentsCache.length > 0;
  }

  function setRmmTabEnabled(v) {
    try { localStorage.setItem(RMM_TAB_KEY, v ? "1" : "0"); } catch (_) {}
    syncRmmTabVisibility();
  }

  function openRmmTabForAgent(agentId = "") {
    if (agentId) _rmmSelId = agentId;
    if (!isRmmTabEnabled()) setRmmTabEnabled(true);
    syncRmmTabVisibility();
    document.getElementById("tab-rmm")?.click();
  }

  // Opens RMM with only this customer's endpoints ("" for all).
  function openRmmTabForCustomer(customerId = "") {
    _rmmCustFilter = customerId;
    _rmmSearch = "";
    _rmmSelId = "";
    openRmmTabForAgent();
  }

  // For search results and links in other tabs.
  window.LanMapRmmConsole = {
    openAgent: (id) => { _rmmCustFilter = ""; _rmmSearch = ""; openRmmTabForAgent(id); },
    openCustomer: openRmmTabForCustomer,
    headers: () => rmmHeaders(),
    can: (perm) => hasRmmPerm(perm),
  };

  function syncRmmTabVisibility(enrolledCount = -1) {
    const enabled = isRmmTabEnabled(enrolledCount);
    const tabsWrap = document.getElementById("tab-map")?.parentElement;
    if (!tabsWrap) return;
    let tabBtn = document.getElementById("tab-rmm");
    let viewEl = document.getElementById("rmm-view");
    if (!enabled) {
      if (tabBtn) tabBtn.classList.add("hidden");
      if (viewEl) viewEl.classList.add("hidden");
      return;
    }
    if (!tabBtn) {
      tabBtn = document.createElement("button");
      tabBtn.type = "button";
      tabBtn.className = "tab-btn";
      tabBtn.id = "tab-rmm";
      const anchor = document.getElementById("tab-tools");
      if (anchor) anchor.insertAdjacentElement("beforebegin", tabBtn);
      else tabsWrap.appendChild(tabBtn);
    }
    if (tabBtn.dataset.rmmWired !== "1") {
      tabBtn.dataset.rmmWired = "1";
      tabBtn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === tabBtn));
        ["map-view", "map-wrap", "table-view", "rack-view", "campus-view", "ipam-view", "zigbee-view", "services-view", "stats-view", "audit-view", "flows-view", "tools-view", "settings-view", "map-subbar"].forEach((id) => {
          document.getElementById(id)?.classList.add("hidden");
        });
        document.getElementById("rmm-view")?.classList.remove("hidden");
        renderRmmTabView();
      });
      document.querySelectorAll(".tab-btn").forEach((b) => {
        if (b.id !== "tab-rmm") {
          b.addEventListener("click", () => {
            tabBtn?.classList.remove("active");
            document.getElementById("rmm-view")?.classList.add("hidden");
          });
        }
      });
    }
    tabBtn.classList.remove("hidden");
    tabBtn.innerHTML = `${ico("shield", 15)}${esc(t("v56RmmTab", "RMM"))}`;

    if (!viewEl) {
      viewEl = document.createElement("div");
      viewEl.id = "rmm-view";
      viewEl.className = "hidden";
      viewEl.style.cssText = "padding:16px 20px 42px;overflow:auto;height:calc(100vh - 54px);box-sizing:border-box;background:var(--bg)";
      const toolsV = document.getElementById("tools-view") || document.body;
      toolsV.insertAdjacentElement("afterend", viewEl);
    }
  }

  let _rmmSecondaryPromise = null;
  let _rmmSecondaryLoaded = false;

  async function refreshRmmCoreCache() {
    try {
      const [listRes, custRes, prbRes, rolesRes] = await Promise.all([
        fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() }),
        fetchJson("/api/v56/rmm-agent/customers", { headers: rmmHeaders() }).catch(() => ({ customers: [] })),
        fetchJson("/api/v52/probe/list", { headers: adminHeaders() }).catch(() => ({ probes: [] })),
        fetchJson("/api/v56/rmm-agent/my-roles", { headers: rmmHeaders() }).catch(() => ({ restricted: false })),
      ]);
      _rmmAgentsCache = listRes.agents || [];
      _rmmCmdsCache = listRes.commands || [];
      _rmmCustomersCache = custRes.customers || [];
      // Signed-in (Business Mode / SSO) users only get the roles their sign-in groups are mapped to; the
      // server enforces this, the dropdown just stops offering the others.
      _rmmMyRoles = rolesRes && rolesRes.restricted ? rolesRes : null;
      if (_rmmMyRoles && _rmmMyRoles.active && _rmmMyRoles.active !== _rmmActiveGroupId) {
        _rmmActiveGroupId = _rmmMyRoles.active;
        try { localStorage.setItem("lanmap_rmm_ugrp_v1", _rmmActiveGroupId); } catch (_) {}
      }
      _rmmProbesCache = Array.isArray(prbRes.probes) ? prbRes.probes : [];
      try { localStorage.setItem(RMM_SEEN_KEY, _rmmAgentsCache.length > 0 ? "1" : "0"); } catch (_) {}
      syncRmmTabVisibility(_rmmAgentsCache.length);
      injectInspectorRmmQuickActions();
    } catch (_) {}
  }

  function refreshRmmSecondaryCache(rerenderAfter = false) {
    if (_rmmSecondaryPromise) return _rmmSecondaryPromise;
    _rmmSecondaryPromise = Promise.all([
      fetchJson("/api/v56/rmm-agent/scripts", { headers: rmmHeaders() }).catch(() => ({ scripts: [] })),
      fetchJson("/api/v56/rmm-agent/groups", { headers: rmmHeaders() }).catch(() => ({ groups: [] })),
      fetchJson("/api/v56/rmm-agent/schedules", { headers: rmmHeaders() }).catch(() => ({ schedules: [] })),
      fetchJson("/api/v41/flows", { headers: adminHeaders() }).catch(() => ({ flows: [] })),
      fetchJson("/api/v56/rmm-agent/onboarding", { headers: rmmHeaders() }).catch(() => ({ rules: [] })),
      fetchJson("/api/v56/rmm-agent/user-groups", { headers: rmmHeaders() }).catch(() => ({ groups: [] })),
      fetchJson("/api/v56/rmm-agent/log-alerts", { headers: rmmHeaders() }).catch(() => ({ rules: [] })),
      fetchJson("/api/v59/software-catalog", { headers: adminHeaders() }).catch(() => ({ catalog: [] })),
      fetchJson("/api/v56/rmm-agent/rolling-runs", { headers: rmmHeaders() }).catch(() => ({ runs: [] })),
    ]).then(([scrRes, grpRes, schRes, flRes, onbRes, ugrpRes, lgRes, catRes, rollRes]) => {
      _rmmScriptsCache = scrRes.scripts || [];
      _rmmGroupsCache = grpRes.groups || [];
      _rmmSchedsCache = schRes.schedules || [];
      _rmmFlowsCache = flRes.flows || [];
      _rmmOnboardingCache = onbRes.rules || [];
      _rmmUserGroupsCache = ugrpRes.groups || [];
      _rmmLogAlertsCache = lgRes.rules || [];
      _rmmCatalogCache = catRes.catalog || [];
      _rmmRollingRunsCache = Array.isArray(rollRes?.runs) ? rollRes.runs : [];
      _rmmSecondaryLoaded = true;
      if (rerenderAfter) {
        const view = document.getElementById("rmm-view");
        if (view && !view.classList.contains("hidden")) renderRmmTabView(true);
      }
    }).catch(() => {}).finally(() => {
      _rmmSecondaryPromise = null;
    });
    return _rmmSecondaryPromise;
  }

  async function refreshRmmCache() {
    await refreshRmmCoreCache();
    refreshRmmSecondaryCache(true);
  }

  let _rmmRefreshInFlight = null;

  // After a change: fetches first, then draws. renderRmmTabView(true) alone draws what the page already had.
  async function reloadRmmPage() {
    await Promise.all([refreshRmmCoreCache(), refreshRmmSecondaryCache(false)]);
    await renderRmmTabView(true);
  }

  async function renderRmmTabView(skipFetch = false) {
    const view = document.getElementById("rmm-view");
    if (!view) return;
    if (!skipFetch) {
      const hasCached = (_rmmAgentsCache && _rmmAgentsCache.length > 0) || (_rmmProbesCache && _rmmProbesCache.length > 0);
      if (hasCached && _rmmSub === "endpoints") {
        // Stale-while-revalidate: paint immediately from cache, then refresh core + secondary in background
        if (!_rmmRefreshInFlight) {
          _rmmRefreshInFlight = refreshRmmCoreCache().then(() => {
            if (!view.classList.contains("hidden")) renderRmmTabView(true);
            refreshRmmSecondaryCache(true);
          }).finally(() => { _rmmRefreshInFlight = null; });
        }
      } else if (_rmmSub !== "endpoints" && !_rmmSecondaryLoaded) {
        await Promise.all([refreshRmmCoreCache(), refreshRmmSecondaryCache(false)]);
      } else {
        await refreshRmmCoreCache();
        refreshRmmSecondaryCache(true);
      }
    }

    const agents = _rmmAgentsCache || [];
    window._rmmAgentsCache = agents;
    if (window._rmmSelectAgentId) {
      _rmmSelId = window._rmmSelectAgentId;
      _rmmSub = "endpoints";
      window._rmmSelectAgentId = "";
    }
    const cmds = _rmmCmdsCache || [];
    const scripts = _rmmScriptsCache || [];
    const onlineCount = agents.filter((a) => a.online).length;
    const q = _rmmSearch.trim().toLowerCase();

    const filtered = agents.filter((a) => {
      // "-": without a customer, or with one that was deleted
      if (_rmmCustFilter === "-" ? _rmmCustomersCache.some((c) => c.id === a.customer_id) : _rmmCustFilter && String(a.customer_id || "") !== _rmmCustFilter) return false;
      const tel = a.telemetry || {};
      const badSvcs = (tel.services || []).filter((s) => String(s.status || "").toLowerCase() !== "running").length;
      if (_rmmFilter === "online" && !a.online) return false;
      if (_rmmFilter === "offline" && a.online) return false;
      if (_rmmFilter === "updates" && openUpdateCount(a) <= 0) return false;
      if (_rmmFilter === "alerts" && badSvcs <= 0 && !(tel.critical_events || []).length) return false;
      if (!q) return true;
      const loc = agentLocation(a);
      return `${a.hostname || ""} ${a.ip || ""} ${a.os || ""} ${a.customer_name || ""} ${loc.site.v} ${locText(loc)} ${a.device_role || ""} ${a.manufacturer || ""} ${a.model || ""} ${a.form_factor || ""} ${(a.package_managers || []).join(" ")} ${a.agent_id || ""}`.toLowerCase().includes(q);
    });

    // Network probes (discovery only, no endpoint control) are listed in the same table. They report a
    // version, an address, a subnet and a host count; updates, alerts and customers do not apply to them.
    const probesShown = _rmmProbesCache.filter((p) => {
      if (p.revoked || _rmmCustFilter) return false;
      if (_rmmFilter === "online" && !p.online) return false;
      if (_rmmFilter === "offline" && p.online) return false;
      if (_rmmFilter === "updates" || _rmmFilter === "alerts") return false;
      if (!q) return true;
      return `${p.name || ""} ${p.hostname || ""} ${p.sourceIp || ""} ${p.os || ""} ${p.siteName || ""} ${probeCustomer(p)} ${p.subnet || ""} probe`.toLowerCase().includes(q);
    }).sort((x, y) => String(x.name || x.hostname || "").localeCompare(String(y.name || y.hostname || "")));
    const probeCell = (k, p) => {
      switch (k) {
        case "os": return `<td>${esc(p.os || "—")}</td>`;
        case "ip": return `<td><code>${esc(p.sourceIp || "—")}</code></td>`;
        case "cust": return `<td>${esc(probeCustomer(p) || "—")}</td>`;
        case "site": return `<td>${esc(p.siteName || "—")}</td>`;
        case "seen": return `<td style="white-space:nowrap">${p.lastSeen ? esc(window.LanMapI18n?.formatTs?.(p.lastSeen) || String(p.lastSeen)) : "—"}</td>`;
        case "ver": return `<td>${p.agentVersion ? `<span class="badge" style="font-size:10px">${esc(/^v/i.test(p.agentVersion) ? p.agentVersion : `v${p.agentVersion}`)}</span>` : "—"}</td>`;
        default: return "<td>—</td>";
      }
    };

    // No endpoint open (or it no longer exists): the start page lists them all.
    if (_rmmSelId && !agents.some((a) => a.agent_id === _rmmSelId)) _rmmSelId = "";
    const sel = agents.find((a) => a.agent_id === _rmmSelId) || null;
    const selProbe = !sel && _rmmProbeId ? (_rmmProbesCache.find((p) => p.id === _rmmProbeId && !p.revoked) || null) : null;
    if (!selProbe) _rmmProbeId = "";

    const _latestAgentVer = (() => {
      const polV = String((window._rmmAutoUpdatePolicy && window._rmmAutoUpdatePolicy.target_version) || "").replace(/^v/i, "").trim();
      if (polV) return polV;
      const bdg = (document.getElementById("app-version-badge")?.textContent || "").replace(/^v/i, "").trim();
      return bdg || "5.4.0";
    })();
    const _cmpVer = (a, b) => {
      const pa = String(a || "0").replace(/^v/i, "").split("-")[0].split(".").map((n) => parseInt(n, 10) || 0);
      const pb = String(b || "0").replace(/^v/i, "").split("-")[0].split(".").map((n) => parseInt(n, 10) || 0);
      for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
        if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) - (pb[i] || 0);
      }
      return 0;
    };
    // Oldest agent allowed to run remote desktop / web terminal; keep in step with
    // MIN_INTERACTIVE_AGENT_VERSION in lannoc_rmm_agent.py (the server refuses older agents too).
    const MIN_INTERACTIVE_AGENT = "5.10.7";
    const agentTooOldForInteractive = (ag) => _cmpVer(String(ag?.agent_version || "0").replace(/^v/i, ""), MIN_INTERACTIVE_AGENT) < 0;
    const renderAgentVerBadge = (ag, showBtn) => {
      const cur = String(ag?.agent_version || "1.0.0").replace(/^v/i, "");
      const upToDate = _cmpVer(cur, _latestAgentVer) >= 0;
      const col = upToDate ? "#22c55e" : "#ef4444";
      const bg = upToDate ? "rgba(34,197,94,.14)" : "rgba(239,68,68,.14)";
      const lbl = upToDate ? `v${cur}` : `v${cur} (${t("v58AgentOutdated", "Outdated")})`;
      const tip = upToDate
        ? t("v58AgentUpToDateTip", "Agent is running the latest version.")
        : `${t("v58AgentOutdatedTip", "Older agent version. Latest available:")} v${_latestAgentVer}`;
      const badge = `<span title="${esc(tip)}" style="display:inline-flex;align-items:center;gap:4px;padding:1px 7px;border-radius:999px;font-size:10px;font-weight:600;border:1px solid ${col}66;background:${bg};color:${col}"><span style="width:7px;height:7px;border-radius:50%;background:${col};display:inline-block"></span>${esc(lbl)}</span>`;
      if (showBtn && !upToDate && !ag.revoked && hasRmmPerm("rmm_agent_admin")) {
        return `${badge} <button type="button" class="btn xs" id="v56-rmm-force-upd" style="border-color:#ef4444;color:#ef4444" title="${esc(t("v58ForceUpdTip", "Queue an immediate signed agent update on the next heartbeat."))}">${esc(t("v58ForceUpdBtn", "Force Update Now"))}</button>`;
      }
      return badge;
    };

    const renderWinSecBubbles = (ag) => {
      if (String(ag?.os || "").toLowerCase() !== "windows") return "";
      const tl = ag.telemetry || {};
      const encSt = String(ag.inventory?.encryption?.status || "").toLowerCase();
      const avOn = tl.antivirus_active === true;
      const blOn = tl.bitlocker_active === true || ["protected", "encrypted", "on", "active"].includes(encSt);
      const pill = (on, lbl, tip) => {
        const col = on ? "#22c55e" : "#ef4444";
        const bg = on ? "rgba(34,197,94,.14)" : "rgba(239,68,68,.14)";
        return `<span title="${esc(tip)}" style="display:inline-flex;align-items:center;gap:4px;padding:1px 7px;border-radius:999px;font-size:10px;font-weight:600;border:1px solid ${col}66;background:${bg};color:${col}"><span style="width:7px;height:7px;border-radius:50%;background:${col};display:inline-block"></span>${esc(lbl)}</span>`;
      };
      return pill(
        avOn,
        avOn ? t("v58AvActive", "AV Active") : t("v58AvInactive", "AV Inactive"),
        avOn ? t("v58AvActiveTip", "Windows Antivirus real-time protection is active.") : t("v58AvInactiveTip", "Windows Antivirus real-time protection is inactive or not reported.")
      ) + " " + pill(
        blOn,
        blOn ? t("v58BlActive", "BitLocker Active") : t("v58BlInactive", "BitLocker Off"),
        blOn ? t("v58BlActiveTip", "BitLocker drive encryption is active on system drive.") : t("v58BlInactiveTip", "BitLocker drive encryption is inactive or not reported.")
      );
    };

    // Restart waiting (Windows Update, component servicing, a rename, or Linux packages): reported by the agent.
    const renderRebootPill = (ag) => {
      const tl = ag?.telemetry || {};
      if (tl.reboot_pending !== true) return "";
      const why = (tl.reboot_reasons || []).join(", ");
      return `<span class="v24-pill warn" style="font-size:10px" title="${esc(t("v69RebootTip", "The operating system is waiting for a restart to finish installing.") + (why ? " " + why : ""))}">↻ ${esc(t("v69RebootPending", "Reboot pending"))}</span>`;
    };

    // Identity icon on the endpoint page: Lucide-style stroke OS logo, or monitor / server icon when unknown.
    const osLogo = (ag, size = 24) => {
      const os = String(ag?.os || "").toLowerCase();
      const svg = (body) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
      if (os.startsWith("win")) {
        return svg('<rect x="3" y="4" width="8" height="7" rx="1"/><rect x="13" y="4" width="8" height="7" rx="1"/><rect x="3" y="13" width="8" height="7" rx="1"/><rect x="13" y="13" width="8" height="7" rx="1"/>');
      }
      if (os === "darwin" || os.startsWith("mac")) {
        return svg('<path d="M16.5 12.6c0-2.1 1.6-3.2 1.8-3.4-1-1.4-2.5-1.6-3.1-1.6-1.3-.1-2.5.8-3.2.8s-1.7-.8-2.8-.7c-1.4 0-2.7.9-3.4 2.1-1.5 2.6-.4 6.5 1 8.6.7 1 1.5 2.1 2.6 2.1 1 0 1.5-.7 2.7-.7s1.6.7 2.7.7c1.1 0 1.8-1 2.5-2 .8-1.2 1.1-2.3 1.1-2.4-.1 0-1.9-.8-1.9-3.5z"/><path d="M12.2 6.8c.1-1.5 1.1-2.9 2.6-3.3.1 1.5-.9 3-2.6 3.3z"/>');
      }
      if (os === "linux") {
        return svg('<path d="M8.5 7.5a3.5 3.5 0 0 1 7 0c0 1.4.4 2.4 1.3 3.7 1.1 1.6 2 3.4 2 5.3 0 1.8-1 3-2.8 3H8c-1.8 0-2.8-1.2-2.8-3 0-1.9.9-3.7 2-5.3.9-1.3 1.3-2.3 1.3-3.7z"/><path d="M9.2 16.5c0-2.1 1.2-3.7 2.8-3.7s2.8 1.6 2.8 3.7"/><path d="M10.7 8.8 12 10l1.3-1.2"/><circle cx="10.4" cy="6.6" r=".45" fill="currentColor"/><circle cx="13.6" cy="6.6" r=".45" fill="currentColor"/><path d="M6.5 21h3.5M14 21h3.5"/>');
      }
      return ico(ag?.device_role === "server" ? "server" : "monitor", size);
    };

    // AV / disk encryption: true, false, or null when the endpoint does not report it.
    const secState = (a) => {
      const tl = a.telemetry || {};
      const encSt = String(a.inventory?.encryption?.status || "").toLowerCase();
      const isWin = String(a.os || "").toLowerCase().startsWith("win");
      const av = typeof tl.antivirus_active === "boolean" ? tl.antivirus_active : (isWin ? false : null);
      let enc = null;
      if (tl.bitlocker_active === true || ["protected", "encrypted", "on", "active"].includes(encSt)) enc = true;
      else if (["unencrypted", "off", "unprotected", "not encrypted", "decrypted"].includes(encSt) || (isWin && tl.bitlocker_active === false)) enc = false;
      return { av, enc, encMethod: a.inventory?.encryption?.method || (isWin ? "BitLocker" : "") };
    };
    const secPill = (v, onTxt, offTxt) => (v === true ? `<span class="v24-pill ok" style="font-size:10px">${esc(onTxt)}</span>`
      : (v === false ? `<span class="v24-pill err" style="font-size:10px">${esc(offTxt)}</span>` : "—"));
    const agentAlerts = (a) => {
      const tel = a.telemetry || {};
      return (tel.services || []).filter((x) => String(x.status || "").toLowerCase() !== "running").length + (tel.critical_events || []).length;
    };
    const sortVal = (a, k) => {
      const tel = a.telemetry || {};
      switch (k) {
        case "status": return a.revoked ? 2 : (a.online ? 0 : 1);
        case "os": return `${a.os || ""} ${a.os_version || ""}`.toLowerCase();
        case "ip": return String(a.ip || a.source_ip || "").split(".").map((p) => p.padStart(3, "0")).join(".");
        case "cust": return String(a.customer_name || "").toLowerCase();
        case "cpu": return Number(tel.cpu_pct ?? -1);
        case "mem": return Number(tel.mem_pct ?? -1);
        case "updates": return openUpdateCount(a);
        case "alerts": return agentAlerts(a);
        case "seen": return Date.parse(a.last_seen || "") || 0;
        case "ver": return String(a.agent_version || "").replace(/^v/i, "").split(".").map((p) => String(p).padStart(4, "0")).join(".");
        case "av": return secState(a).av === true ? 2 : (secState(a).av === false ? 0 : 1);
        case "enc": return secState(a).enc === true ? 2 : (secState(a).enc === false ? 0 : 1);
        case "build": return String(a.inventory?.os_build || a.os_version || "").toLowerCase();
        case "site": return String(agentLocation(a).site.v || "").toLowerCase();
        case "loc": return locText(agentLocation(a)).toLowerCase();
        case "mfg": return String(a.manufacturer || "").toLowerCase();
        case "type": return String(a.form_factor || "").toLowerCase();
        case "pm": return Array.isArray(a.package_managers) ? a.package_managers.join(",").toLowerCase() : "";
        case "warranty": return String(a.warranty?.warranty_end || "9999-99-99");
        default: return String(a.hostname || a.agent_id || "").toLowerCase();
      }
    };
    const sortedAgents = filtered.slice().sort((x, y) => {
      const a = sortVal(x, _rmmSort.key), b = sortVal(y, _rmmSort.key);
      return (a < b ? -1 : a > b ? 1 : 0) * _rmmSort.dir || String(x.hostname || "").localeCompare(String(y.hostname || ""));
    });
    const allCols = [["os", t("v74RmmColOs", "OS")], ["build", t("v74RmmColBuild", "OS build")], ["ip", "IP"], ["cust", t("v75Customer", "Customer")], ["site", t("v75Site", "Site")], ["loc", t("v76RmmColLoc", "Location")],
      ["mfg", t("v77Manufacturer", "Manufacturer")], ["type", t("v77DeviceType", "Device type")], ["pm", t("v78ColPkgMgrs", "Package managers")], ["warranty", t("v77Warranty", "Warranty")],
      ["cpu", "CPU"], ["mem", "RAM"], ["av", t("v74RmmColAv", "Antivirus")], ["enc", t("v74RmmColEnc", "Disk encryption")], ["updates", t("v56RmmFltUpdates", "Updates")],
      ["alerts", t("v56RmmFltAlerts", "Alerts")], ["seen", t("v56RmmLastSeen", "Last seen")], ["ver", t("v74RmmColAgent", "Agent")]];
    const shown = new Set(_rmmCols);
    const thCols = [["status", ""], ["hostname", t("v74RmmColEndpoint", "Endpoint")], ...allCols.filter(([k]) => shown.has(k))];
    const _ffLabel = (ff) => {
      const f = String(ff || "").trim();
      if (!f) return "";
      const m = { Laptop: t("v77TypeLaptop", "Laptop"), Desktop: t("v77TypeDesktop", "Desktop"), Server: t("v77TypeServer", "Server"), VM: t("v77TypeVm", "Virtual Machine"), "Single-Board": t("v77TypeSbc", "Single-Board") };
      return m[f] || f;
    };
    const colCell = (k, a) => {
      const tel = a.telemetry || {};
      const pct = (v) => (v != null && v !== "" && !Number.isNaN(Number(v)) ? `${Number(v).toFixed(0)}%` : "—");
      const sec = secState(a);
      switch (k) {
        case "os": {
          const eol = a.os_eol || {};
          const eolPill = eol.status === "eol"
            ? ` <span class="v24-pill err" style="font-size:9.5px;padding:1px 5px" title="${esc((eol.label || "OS") + " EOL: " + (eol.eol_date || ""))}">EOL</span>`
            : (eol.status === "soon"
              ? ` <span class="v24-pill warn" style="font-size:9.5px;padding:1px 5px" title="${esc((eol.label || "OS") + " EOL: " + (eol.eol_date || ""))}">EOL &lt;6m</span>`
              : "");
          return `<td>${esc(a.os_version || a.os || "—")}${eolPill}</td>`;
        }
        case "build": return `<td style="font-size:11.5px">${esc(a.inventory?.os_build || "—")}</td>`;
        case "ip": return `<td><code>${esc(a.ip || a.source_ip || "—")}</code></td>`;
        case "cust": return `<td>${esc(a.customer_name || "—")}</td>`;
        case "site": { const st = agentLocation(a).site; return `<td${st.src === "map" ? ` title="${esc(t("v76LocFromMap", "from the map"))}"` : ""}>${esc(st.v || "—")}</td>`; }
        case "loc": { const lt = locText(agentLocation(a)); return `<td>${lt ? esc(lt) : "—"}</td>`; }
        case "mfg": return `<td>${esc(a.manufacturer || "—")}</td>`;
        case "type": return `<td>${esc(_ffLabel(a.form_factor) || "—")}</td>`;
        case "pm": {
          const pms = Array.isArray(a.package_managers) ? a.package_managers : null;
          if (!pms) return "<td>—</td>";
          if (!pms.length) return `<td><span class="v24-pill warn" style="font-size:10px">${esc(t("v78PmNoneShort", "None"))}</span></td>`;
          return `<td>${pms.map((p) => `<span class="badge" style="font-size:10px;margin-right:3px">${esc(p)}</span>`).join("")}</td>`;
        }
        case "warranty": {
          const w = a.warranty && typeof a.warranty === "object" ? a.warranty : null;
          if (w && w.warranty_end) {
            const cls = w.status === "expired" ? "err" : (w.status === "expiring_soon" ? "warn" : "ok");
            return `<td><span class="v24-pill ${cls}" style="font-size:10px" title="${esc(w.support_tier || "")}">${esc(w.warranty_end)}</span></td>`;
          }
          if (w && w.needs_api_key) return `<td><span class="v24-pill warn" style="font-size:10px">${esc(t("v77ApiKeyNeededBadge", "API key needed"))}</span></td>`;
          return "<td>—</td>";
        }
        case "cpu": return `<td>${pct(tel.cpu_pct)}</td>`;
        case "mem": return `<td>${pct(tel.mem_pct)}</td>`;
        case "av": return `<td>${secPill(sec.av, t("v74RmmOn", "On"), t("v74RmmOff", "Off"))}</td>`;
        case "enc": return `<td title="${esc(sec.encMethod)}">${secPill(sec.enc, sec.encMethod || t("v74RmmOn", "On"), t("v74RmmOff", "Off"))}</td>`;
        case "updates": { const upd = openUpdateCount(a); return `<td>${upd > 0 ? `<span class="v24-pill warn" style="font-size:10px">${upd}</span>` : "—"}</td>`; }
        case "alerts": { const al = agentAlerts(a); return `<td>${al > 0 ? `<span class="v24-pill err" style="font-size:10px">${al}</span>` : "—"}</td>`; }
        case "seen": return `<td style="white-space:nowrap">${a.last_seen ? esc(window.LanMapI18n?.formatTs?.(a.last_seen) || String(a.last_seen)) : "—"}</td>`;
        case "ver": return `<td>${renderAgentVerBadge(a, false)}</td>`;
        default: return "<td></td>";
      }
    };
    const colPicker = `<div style="position:relative">
      <button type="button" class="btn xs" id="v74-rmm-cols-btn" aria-expanded="${_rmmColsOpen}">${ico("layers", 12)} ${esc(t("v74RmmCols", "Columns"))}</button>
      ${_rmmColsOpen ? `<div id="v74-rmm-cols-pop" style="position:absolute;right:0;top:calc(100% + 4px);z-index:20;background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:8px 10px;display:flex;flex-direction:column;gap:4px;min-width:190px;box-shadow:0 8px 24px rgba(0,0,0,.35);font-size:12px">
        ${allCols.map(([k, l]) => `<label class="check-row" style="margin:0"><input type="checkbox" data-rmm-col="${k}" ${shown.has(k) ? "checked" : ""} /> ${esc(l)}</label>`).join("")}
        <button type="button" class="btn xs" id="v74-rmm-cols-reset" style="margin-top:4px">${esc(t("v74RmmColsReset", "Default columns"))}</button>
      </div>` : ""}
    </div>`;
    const validVisibleIds = sortedAgents.filter((a) => !a.revoked).map((a) => a.agent_id);
    for (const id of Array.from(_rmmBulkSel)) {
      if (!agents.some((a) => a.agent_id === id && !a.revoked)) _rmmBulkSel.delete(id);
    }
    const allVisChecked = validVisibleIds.length > 0 && validVisibleIds.every((id) => _rmmBulkSel.has(id));
    const rollHidden = (() => { try { return JSON.parse(localStorage.getItem("lannoc_roll_hidden_v1") || "[]"); } catch (_) { return []; } })();
    const activeRollRuns = (_rmmRollingRunsCache || []).filter((r) => r.state === "running"
      || (r.state === "aborted" && !rollHidden.includes(r.id) && Date.now() / 1000 - Number(r.finished_ts || 0) < 86400));
    const rollingBannerHtml = activeRollRuns.map((r) => {
      const steps = r.steps || [];
      const doneCnt = steps.filter((s) => s.status === "done").length;
      const pills = steps.map((s) => {
        const cls = s.status === "done" ? "ok" : (s.status === "failed" || s.status === "aborted" ? "err" : (s.status === "running" || s.status === "waiting_online" ? "warn" : ""));
        return `<span class="v24-pill ${cls}" style="font-size:10px">${esc(s.hostname)}: ${esc(cmdStateLabel(s.status))}</span>`;
      }).join(" ");
      const bad = steps.find((s) => s.status === "failed");
      const st = window.LanMapCore.serverText;
      const why = bad ? `${bad.hostname}: ${st(bad.note_key, bad.note, bad.note_params)}` : st(r.abort_key, r.abort_reason || "", r.abort_params);
      const running = r.state === "running";
      const name = /^Rolling /.test(r.label || "") ? `${t("v78RollingActive", "Rolling cluster run")}: ${runTypeLabel(r.action)}` : r.label;
      return `<div style="padding:10px 12px;border:1px solid rgba(56,189,248,0.45);border-radius:10px;background:rgba(14,165,233,0.08);display:flex;flex-direction:column;gap:6px;margin-bottom:8px">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <strong style="font-size:12.5px;display:inline-flex;align-items:center;gap:6px">${ico("refresh", 14)} ${esc(name)} (${doneCnt}/${steps.length})</strong>
          ${running ? `<button type="button" class="btn xs v78-roll-abort" data-roll-id="${esc(r.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v78RollingAbort", "Abort"))}</button>`
    : `<button type="button" class="btn xs" data-roll-hide="${esc(r.id)}" aria-label="${esc(t("closeBtn", "Close"))}">✕</button>`}
        </div>
        ${running ? "" : `<div style="font-size:12px;color:var(--danger,#ef4444)">${esc(why)}</div>`}
        <div style="display:flex;gap:5px;flex-wrap:wrap">${pills}</div>
      </div>`;
    }).join("");
    const bulkBarHtml = _rmmBulkSel.size > 0 ? `<div id="v78-bulk-bar" style="padding:8px 12px;border:1px solid var(--accent,#0ea5e9);border-radius:10px;background:rgba(14,165,233,0.08);display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px;font-size:12px">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
        <strong>${esc(t("v78BulkSelected", "{n} selected").replace("{n}", String(_rmmBulkSel.size)))}</strong>
        <button type="button" class="btn xs" id="v78-bulk-clear">${esc(t("v78BulkClear", "Clear"))}</button>
        <label class="check-row" style="margin:0;font-size:11.5px" title="${esc(t("v78RollingTip", "Run on one endpoint at a time and wait for it to check back in healthy before moving to the next."))}"><input type="checkbox" id="v78-bulk-rolling" ${_rmmBulkRolling ? "checked" : ""} /> ${esc(t("v78RollingLbl", "Rolling (one at a time)"))}</label>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v78-bulk-updates">${ico("download", 12)} ${esc(t("v78BulkUpdates", "Install Updates"))}</button>
        <button type="button" class="btn xs" id="v78-bulk-script">${ico("tools", 12)} ${esc(t("v78BulkScript", "Run Script"))}</button>
        <button type="button" class="btn xs" id="v78-bulk-forceupd">${ico("refresh", 12)} ${esc(t("v78BulkForceUpd", "Force Agent Update"))}</button>
        <button type="button" class="btn xs" id="v78-bulk-assign">${ico("map", 12)} ${esc(t("v78BulkAssign", "Assign Customer / Site"))}</button>
        <button type="button" class="btn xs" id="v78-bulk-reboot" style="color:var(--warn,#f59e0b);border-color:var(--warn,#f59e0b)">${ico("refresh", 12)} ${esc(t("v68RebootBtn", "Restart"))}</button>
      </div>
    </div>` : "";
    const tableHtml = sortedAgents.length || probesShown.length ? `
      ${rollingBannerHtml}${bulkBarHtml}
      <div class="table-card" style="overflow-x:auto;min-width:0;width:100%;max-width:100%;margin:0">
        <table class="inv-table v74-rmm-table">
          <thead><tr><th style="width:28px;text-align:center"><input type="checkbox" id="v78-bulk-all" ${allVisChecked ? "checked" : ""} ${validVisibleIds.length ? "" : "disabled"} aria-label="${esc(t("v78BulkSelectAll", "Select all endpoints"))}" /></th>${thCols.map(([k, l]) => `<th data-rmm-sort="${k}" style="cursor:pointer;white-space:nowrap;user-select:none">${esc(l)}${_rmmSort.key === k ? (_rmmSort.dir > 0 ? " ▲" : " ▼") : ""}</th>`).join("")}</tr></thead>
          <tbody>${sortedAgents.map((a) => {
            const dotCol = a.revoked ? "#ef4444" : (a.online ? "#22c55e" : "#f59e0b");
            const chk = _rmmBulkSel.has(a.agent_id) ? "checked" : "";
            return `<tr data-aid="${esc(a.agent_id)}" class="${a.online ? "" : "row-offline"}">
              <td style="text-align:center" class="v78-bulk-cell"><input type="checkbox" class="v78-bulk-cb" value="${esc(a.agent_id)}" ${chk} ${a.revoked ? "disabled" : ""} /></td>
              <td title="${esc(a.revoked ? t("v56RmmRevoked", "Revoked") : (a.online ? t("v56OnlineLbl", "Online") : t("v56OfflineLbl", "Offline")))}"><span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${dotCol}"></span></td>
              <td><strong>${esc(a.hostname || a.agent_id)}</strong>${renderRebootPill(a) ? ` <span style="white-space:nowrap">${renderRebootPill(a)}</span>` : ""}<div class="hint" style="margin:0;font-size:11px">${esc(a.device_role || "workstation")}${a.model ? ` · ${esc(a.model)}` : ""}</div></td>
              ${thCols.slice(2).map(([k]) => colCell(k, a)).join("")}
            </tr>`;
          }).join("")}${probesShown.map((p) => `<tr class="v76-probe-row ${p.online ? "" : "row-offline"}" data-pid="${esc(p.id)}" title="${esc(t("v63ProbeOnlyDesc", "network discovery only (no RMM endpoint control)"))}" style="cursor:pointer">
              <td></td>
              <td title="${esc(p.online ? t("v56OnlineLbl", "Online") : t("v56OfflineLbl", "Offline"))}"><span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${p.online ? "#22c55e" : "#94a3b8"}"></span></td>
              <td><strong>${esc(p.name || p.hostname || p.id)}</strong> <span class="badge" style="font-size:10px">${esc(t("v63ProbeOnlyBadge", "Probe Only"))}</span><div class="hint" style="margin:0;font-size:11px">${esc(t("v76ProbeRole", "network probe"))}${p.subnet ? ` · ${esc(p.subnet)}` : ""}${p.hostCount ? ` · ${esc(t("v76ProbeHosts", "{0} hosts found").replace("{0}", String(p.hostCount)))}` : ""}</div></td>
              ${thCols.slice(2).map(([k]) => probeCell(k, p)).join("")}
            </tr>`).join("")}</tbody>
        </table>
      </div>` : `${rollingBannerHtml}<div class="hint" style="padding:14px;border:1px dashed var(--border);border-radius:10px;text-align:center">${esc(t("v56RmmNoMatch", "No endpoints match your filter. Enroll a Linux or Windows agent in Settings → MSP & RMM."))}</div>`;

    let detailHtml = `<div class="settings-card" style="margin:0;align-items:center;justify-content:center;min-height:260px;text-align:center"><div class="hint">${esc(t("v56RmmPickEndpoint", "Select an endpoint from the left list to inspect live telemetry, services, patches, and run signed remediation scripts."))}</div></div>`;

    if (sel) {
      const tel = sel.telemetry || {};
      const execOn = Boolean(sel.capabilities?.remote_exec);
      const disks = tel.disks || [];
      const svcs = tel.services || [];
      const evts = tel.critical_events || [];
      const defaultShell = sel.os === "windows" ? "powershell" : "bash";
      const interactiveOld = agentTooOldForInteractive(sel);
      const interactiveOldMsg = (sel.os === "windows"
        ? t("v67RdNeedsUpdate", "Remote Desktop is disabled: this agent is v{cur}, and remote desktop needs agent v{min} or newer. Update the agent first.")
        : t("v67PtyNeedsUpdate", "Web Terminal is disabled: this agent is v{cur}, and the web terminal needs agent v{min} or newer. Update the agent first."))
        .replace("{cur}", String(sel.agent_version || "?").replace(/^v/i, "")).replace("{min}", MIN_INTERACTIVE_AGENT);

      const inv0 = sel.inventory || {};
      const apps0 = Array.isArray(inv0.software) ? inv0.software : [];
      const availUpd0 = tel.available_updates || [];
      const blocked0 = new Set(sel.blocked_updates || []);
      const updOpen = availUpd0.length ? availUpd0.filter((u) => !blocked0.has(u.id)).length : Number(tel.pending_updates || 0);
      const updSec = availUpd0.length ? availUpd0.filter((u) => !blocked0.has(u.id) && (u.severity === "security" || u.severity === "critical")).length : Number(tel.security_updates || 0);
      const badSvcs = svcs.filter((x) => String(x.status || "").toLowerCase() !== "running");
      const sysDisk = disks.find((d) => /^(c:\\?|\/)$/i.test(String(d.mount || ""))) || disks[0] || null;
      const pctLvl = (p) => (p >= 90 ? "err" : p >= 80 ? "warn" : "ok");
      const epBar = (p) => `<div class="ep-bar"><span class="${pctLvl(p)}" style="width:${Math.max(0, Math.min(100, p))}%"></span></div>`;
      const gb = (n) => (n >= 100 ? Math.round(n) : Math.round(n * 10) / 10);
      const sec = secState(sel);
      const agentOutdated = _cmpVer(String(sel.agent_version || "0").replace(/^v/i, ""), _latestAgentVer) < 0;
      const paneHid = (p) => (_rmmEpTab === p ? "" : "hidden");
      const attention = [];
      if (tel.reboot_pending === true) attention.push({ lvl: "warn", txt: t("v75AttReboot", "Restart pending to finish installing updates"), sub: (tel.reboot_reasons || []).join(", "), act: execOn && hasRmmPerm("rmm_scripting") ? "reboot" : "", lbl: t("v68RebootBtn", "Restart") });
      if (updSec > 0) attention.push({ lvl: "err", txt: updSec === 1 ? t("v75AttSecUpd1", "1 security update waiting") : t("v75AttSecUpd", "{n} security updates waiting").replace("{n}", updSec), act: "tab:patching", lbl: t("v75AttView", "View") });
      else if (updOpen > 0) attention.push({ lvl: "warn", txt: updOpen === 1 ? t("v75AttUpd1", "1 update waiting") : t("v75AttUpd", "{n} updates waiting").replace("{n}", updOpen), act: "tab:patching", lbl: t("v75AttView", "View") });
      disks.filter((d) => Number(d.used_pct) >= 85).forEach((d) => attention.push({ lvl: Number(d.used_pct) >= 95 ? "err" : "warn", txt: t("v75AttDisk", "{m} is {p}% full").replace("{m}", d.mount).replace("{p}", Math.round(Number(d.used_pct))), sub: d.total_gb ? t("v75DiskFree", "{f} GB free of {t} GB").replace("{f}", gb(Number(d.total_gb) * (100 - Number(d.used_pct)) / 100)).replace("{t}", gb(Number(d.total_gb))) : "" }));
      if (badSvcs.length) attention.push({ lvl: "err", txt: badSvcs.length === 1 ? t("v75AttSvc1", "1 service is not running") : t("v75AttSvc", "{n} services not running").replace("{n}", badSvcs.length), sub: badSvcs.slice(0, 4).map((s) => s.name).join(", ") });
      if (sec.av === false) attention.push({ lvl: "err", txt: t("v75AttAv", "Antivirus protection is off") });
      if (sec.enc === false) attention.push({ lvl: "warn", txt: t("v75AttEnc", "Disk encryption is off") });
      if (agentOutdated && !sel.revoked) attention.push({ lvl: "warn", txt: t("v75AttAgent", "Agent v{cur} is out of date (latest v{new})").replace("{cur}", String(sel.agent_version || "?").replace(/^v/i, "")).replace("{new}", _latestAgentVer), act: hasRmmPerm("rmm_agent_admin") ? "agent-upd" : "", lbl: t("v75AttUpdate", "Update") });
      const tile = (lbl, val, sub, lvl, pct) => `<div class="ep-tile ${lvl || ""}"><div class="ep-tile-l">${esc(lbl)}</div><div class="ep-tile-v">${val}</div>${pct != null ? epBar(pct) : ""}${sub ? `<div class="ep-tile-s" title="${esc(sub)}">${esc(sub)}</div>` : ""}</div>`;
      const memSub = tel.mem_total_mb ? `${gb((Number(tel.mem_used_mb) || 0) / 1024)} / ${gb(Number(tel.mem_total_mb) / 1024)} GB` : "";
      const kv = (k, v) => (v === "" || v == null ? "" : `<dt>${esc(k)}</dt><dd>${v}</dd>`);

      detailHtml = `
        <div class="settings-card ep-page" style="margin:0;gap:14px">
          <div class="ep-head">
            <div class="ep-osicon" title="${esc(sel.os_version || sel.os || "")}">${osLogo(sel, 26)}</div>
            <div class="ep-id">
              <h2>
                ${esc(sel.hostname || sel.agent_id)}
                <span class="v24-pill ${sel.revoked ? "err" : (sel.online ? "ok" : "warn")}" style="font-size:11px">${sel.revoked ? esc(t("v56RmmRevoked", "Revoked")) : esc(sel.online ? t("v56OnlineLbl", "Online") : t("v56OfflineLbl", "Offline"))}</span>
                ${renderAgentVerBadge(sel, true)}
                ${renderRebootPill(sel)}
                ${tel.safe_mode ? `<span class="v24-pill warn" style="font-size:10px" title="${esc(t("v78SafeModePillTip", "This Windows endpoint is currently booted in Safe Mode."))}">${esc(t("v78SafeModePill", "Safe Mode"))}</span>` : ""}
                ${sel.pending_uninstall ? `<span class="v24-pill warn" style="font-size:10px">${esc(t("v56RmmUninstallingBadge", "Uninstalling…"))}</span>` : ""}
              </h2>
              <div class="hint" style="margin:4px 0 0">${esc(sel.os_version || [sel.os, sel.arch].filter(Boolean).join("/"))} · <code>${esc(sel.ip || sel.source_ip || "—")}</code> · ${esc(sel.device_role === "server" ? t("v75RoleServer", "Server") : t("v75RoleWorkstation", "Workstation"))}${sel.customer_name ? ` · ${esc(sel.customer_name)}` : ""}${sel.site ? ` · ${esc(sel.site)}` : ""}${sel.last_seen ? ` · ${esc(t("v56RmmLastSeen", "Last seen"))} ${esc(window.LanMapI18n?.formatTs?.(sel.last_seen) || String(sel.last_seen))}` : ""}</div>
              ${Array.isArray(tel.status_notes) && tel.status_notes.length ? `<div class="hint" style="margin:2px 0 0">${tel.status_notes.map((n) => esc(String(n))).join(" · ")}</div>` : ""}
              ${interactiveOld && !sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_remote_desktop") ? `<div class="hint" id="v67-interactive-old" style="margin:6px 0 0;color:var(--amber);display:flex;align-items:center;gap:6px">${ico("alert", 12)} ${esc(interactiveOldMsg)}</div>` : ""}
            </div>
            <div class="ep-actions">
              <button type="button" class="btn xs" id="v75-rmm-refresh" title="${esc(execOn || (sel.features || []).includes("report-now") ? t("v75RefreshTip2", "Reload this endpoint's data now and ask the agent for a fresh software inventory and update list.") : t("v75RefreshTipOld", "Reload this endpoint's latest data from the server. To also get a fresh software inventory and update list, update this agent."))}">${ico("refresh", 12)} ${esc(t("v24RefreshBtn", "Refresh"))}</button>
              ${(() => { const _mn = mapNodeForAgent(sel); return _mn ? `<button type="button" class="btn xs" id="v79-rmm-show-map" data-map-nid="${esc(_mn.id)}" title="${esc(t("v79ShowOnMapTip", "Switch to the Network Map tab, center on this linked device, and open its inspector."))}">${ico("map", 12)} ${esc(t("v79ShowOnMap", "Show on Map"))}</button>` : ""; })()}
              ${(sel.os === "windows" || isMacAgent(sel)) && !sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_remote_desktop") && (window.Z9_ENABLED_MODULES || {}).remote_desktop !== false ? `<button type="button" class="btn xs primary" id="v56-rmm-rd-btn" ${!execOn || interactiveOld || (isMacAgent(sel) && !macRdReady(sel)) ? "disabled" : ""} title="${esc(interactiveOld ? interactiveOldMsg : (isMacAgent(sel) && !macRdReady(sel)) ? t("v76MacRdNeedsUpdate", "Remote Desktop on a Mac needs the native Z9 Control Center agent v5.13.1 or newer. Update the agent first.") : isMacAgent(sel) ? t("v76MacRdBtnTip", "Show and control this Mac's screen. The first time, someone at the Mac has to allow Screen Recording and Accessibility; Z9 Control Center shows you the steps. Asks for the admin PIN.") : t("v56RdBtnTip", "Start a Zero-Trust outbound Windows Remote Desktop session (requires Step-Up Admin PIN verification)."))}">${ico("monitor", 12)} ${esc(t("v56RdBtn", "Remote Desktop"))}</button>` : ""}
              ${sel.os !== "windows" && !sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_remote_desktop") ? `<button type="button" class="btn xs primary" id="v56-rmm-pty-btn" ${!execOn || interactiveOld ? "disabled" : ""} title="${esc(interactiveOld ? interactiveOldMsg : t("v56RmmWebTermTip", "Open a terminal on this Linux or Mac endpoint. The agent connects out to Z9 Control Center, so no SSH port is needed. Asks for the admin PIN."))}">${ico("terminal", 12)} ${esc(t("v56RmmWebTermBtn", "Web Terminal"))}</button>` : ""}
              ${!sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v69-rmm-fm-btn" ${!execOn || (sel.os === "windows" && !(sel.features || []).includes("fs-helper")) ? "disabled" : ""} title="${esc(sel.os === "windows" && !(sel.features || []).includes("fs-helper") ? t("v69FmNeedsUpdate", "This agent has no file manager yet. Update the agent first.") : t("v69FmBtnTip", "Browse this endpoint's files and copy files to and from it (requires Step-Up Admin PIN verification)."))}">${ico("folder", 12)} ${esc(t("v69FmTitle", "Files"))}</button>` : ""}
              ${!sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v68-rmm-reboot" ${!execOn ? "disabled" : ""} title="${esc(execOn ? t("v68RebootTip", "Restart this computer (60 s delay). Needs a fresh Admin PIN or SSO sign-in.") : t("v68RebootNeedsExec", "Restart needs Remote Exec on this endpoint."))}">${ico("refresh", 12)} ${esc(t("v68RebootBtn", "Restart"))}</button>` : ""}
              ${sel.os === "windows" && !sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs ${tel.safe_mode ? "primary" : ""}" id="v78-rmm-safemode" ${!execOn ? "disabled" : ""} title="${esc(execOn ? t("v78SafeModeBtnTip", "Register LANNOCAgent for Safe Mode with Networking or reboot into / out of Safe Mode for server maintenance.") : t("v68RebootNeedsExec", "Restart needs Remote Exec on this endpoint."))}">${ico("shield", 12)} ${esc(tel.safe_mode ? t("v78SafeModeExitBtn", "Exit Safe Mode") : t("v78SafeModeBtn", "Safe Mode"))}</button>` : ""}
              ${hasRmmPerm("rmm_agent_admin") ? `<button type="button" class="btn xs" id="v68-rmm-log" title="${esc(t("v68LogEndpointTip", "Web Terminal recordings, script runs and Remote Desktop access for this endpoint"))}">${ico("play", 12)} ${esc(t("v68LogEndpointBtn", "Session log"))}</button>` : ""}
              ${hasRmmPerm("rmm_agent_admin") ? `<details class="ep-more">
                <summary class="btn xs" title="${esc(t("v75MoreTip", "Remote exec mode, revoke and uninstall"))}">${esc(t("v75More", "More"))} ▾</summary>
                <div class="ep-more-menu">
                  ${!sel.revoked && !sel.pending_uninstall ? `<button type="button" class="btn xs" id="v56-rmm-d-exec" title="${esc(execOn ? t("v56RmmLockRoTip", "Switch this endpoint back to Read-Only Telemetry mode — blocks all remote scripts, patch installs, and self-healing commands while keeping live monitoring active.") : t("v56RmmEnableExecTip", "Opt this endpoint in to signed remote script execution, patch installs, and self-healing commands (HMAC-SHA256 verified with 60s anti-replay)."))}">${execOn ? esc(t("v56RmmLockRo", "Lock Read-Only")) : esc(t("v56RmmEnableExec", "Allow Remote Exec"))}</button>` : ""}
                  ${!sel.revoked && !sel.pending_uninstall ? `<button type="button" class="btn xs ep-danger" id="v56-rmm-d-rev" title="${esc(t("v56RmmRevokeTip", "Immediately invalidate this agent's Bearer token and signing key on the server so it can no longer check in or run commands (requires re-enrollment to reconnect)."))}">${esc(t("v56RmmRevoke", "Revoke"))}</button>` : ""}
                  <button type="button" class="btn xs ep-danger" id="v56-rmm-d-del" title="${esc(t("v56RmmDelUninstTip", "Send a signed uninstall command to remove the agent from this computer (bypasses Windows Uninstall PIN) and delete it from Z9 Control Center."))}">${esc(sel.pending_uninstall ? t("v56RmmForceDel", "Force Delete") : t("v56RmmDelUninst", "Delete & Uninstall"))}</button>
                </div>
              </details>` : ""}
            </div>
          </div>

          <div class="ep-health">
            ${tile(t("v75Cpu", "CPU"), tel.cpu_pct != null ? `${Math.round(tel.cpu_pct)}%` : "—", tel.load_1m != null ? `${t("v75Load", "Load")} ${tel.load_1m}` : "", tel.cpu_pct != null ? pctLvl(Number(tel.cpu_pct)) : "", tel.cpu_pct != null ? Number(tel.cpu_pct) : null)}
            ${tile(t("v75Mem", "Memory"), tel.mem_pct != null ? `${Math.round(tel.mem_pct)}%` : "—", memSub, tel.mem_pct != null ? pctLvl(Number(tel.mem_pct)) : "", tel.mem_pct != null ? Number(tel.mem_pct) : null)}
            ${tile(sysDisk ? `${t("v75Disk", "Disk")} ${sysDisk.mount}` : t("v75Disk", "Disk"), sysDisk ? `${Math.round(Number(sysDisk.used_pct))}%` : "—", sysDisk && sysDisk.total_gb ? t("v75DiskFree", "{f} GB free of {t} GB").replace("{f}", gb(Number(sysDisk.total_gb) * (100 - Number(sysDisk.used_pct)) / 100)).replace("{t}", gb(Number(sysDisk.total_gb))) : "", sysDisk ? pctLvl(Number(sysDisk.used_pct)) : "", sysDisk ? Number(sysDisk.used_pct) : null)}
            ${tile(t("v56RmmPatches", "Pending Updates"), String(updOpen), updSec ? t("v75SecCount", "{n} security").replace("{n}", updSec) : (tel.updates_scanned_at ? t("v75UpToDateScan", "Checked {d}").replace("{d}", window.LanMapI18n?.formatTs?.(tel.updates_scanned_at) || tel.updates_scanned_at) : ""), updSec ? "err" : (updOpen ? "warn" : ""), null)}
            ${tile(t("v75Services", "Services"), badSvcs.length ? String(badSvcs.length) : "✓", badSvcs.length ? t("v75SvcStopped", "not running") : t("v75SvcAllOk", "All monitored running"), badSvcs.length ? "err" : "", null)}
            ${tile(t("v56RmmUptime", "Uptime"), tel.uptime_sec != null ? esc(fmtUptimeShort(Number(tel.uptime_sec))) : "—", "", "", null)}
          </div>

          <div class="ep-tabs" role="tablist">
            ${[["overview", t("v75TabOverview", "Overview"), ""],
              ["software", t("v75TabSoftware", "Software"), apps0.length ? `<span class="ep-n">${apps0.length}</span>` : ""],
              ["patching", t("v75TabPatching", "Patching"), updOpen ? `<span class="ep-n ${updSec ? "err" : "warn"}">${updOpen}</span>` : ""],
              ["smart", "S.M.A.R.T.", (() => { const sd = Array.isArray(inv0.hardware_health?.disks) ? inv0.hardware_health.disks : []; if (!sd.length) return ""; const anyBad = sd.some((d) => /fail|unhealthy|warn|degrad|bad|crit|error/i.test(String(d.health || d.status || ""))); return `<span class="ep-n ${anyBad ? "err" : ""}">${sd.length}</span>`; })()],
              ["services", t("v79TabServices", "Services"), (() => { const wd = Array.isArray(sel.watched_services_down) ? sel.watched_services_down.length : 0; if (wd) return `<span class="ep-n err">${wd}</span>`; const sc = Array.isArray(sel.service_inventory?.services) ? sel.service_inventory.services.length : 0; return sc ? `<span class="ep-n">${sc}</span>` : ""; })()],
              ["scripts", t("v75TabScripts", "Scripts"), ""],
              ["security", t("v75Security", "Security"), Array.isArray(sel.fim_events) && sel.fim_events.length ? `<span class="ep-n err">${sel.fim_events.length}</span>` : ""],
              ["activity", t("v75TabActivity", "Activity"), ""],
              ["settings", t("v75TabSettings", "Settings"), ""]]
              .filter(([k]) => k !== "patching" || (window.Z9_ENABLED_MODULES || {}).patching !== false)
              .map(([k, l, n]) => `<button type="button" class="ep-tab" role="tab" data-ep-tab="${k}" aria-selected="${_rmmEpTab === k ? "true" : "false"}">${esc(l)}${n}</button>`).join("")}
          </div>

          <div class="ep-pane" data-ep-pane="overview" ${paneHid("overview")}>
            <div class="ep-grid">
              <div class="ep-col">
                <div class="ep-sec">
                  <div class="ep-sec-h">${ico("alert", 14)} ${esc(t("v75Attention", "Needs attention"))}${attention.length ? ` <span class="badge" style="font-size:10px">${attention.length}</span>` : ""}</div>
                  ${attention.length ? attention.map((a) => `<div class="ep-att ${a.lvl}"><i></i><div class="ep-att-t"><strong>${esc(a.txt)}</strong>${a.sub ? `<div>${esc(a.sub)}</div>` : ""}</div>${a.act ? `<button type="button" class="btn xs" data-ep-act="${esc(a.act)}">${esc(a.lbl)}</button>` : ""}</div>`).join("")
                    : `<div class="ep-ok">${ico("check", 14)} ${esc(t("v75AllGood", "Nothing needs attention right now."))}</div>`}
                </div>

                <div class="ep-sec">
                  <div class="ep-sec-h">${ico("hardDrive", 14)} ${esc(t("v75Storage", "Storage"))} <span class="badge" style="font-size:10px">${disks.length}</span><button type="button" class="btn xs ep-sp" data-ep-act="tab:settings">${esc(t("v75StorageCfg", "Choose drives"))}</button></div>
                  ${disks.length ? disks.map((d) => { const p = Number(d.used_pct) || 0; const tot = Number(d.total_gb) || 0; const fc = (sel.disk_forecast || []).find((x) => x.mount === d.mount); const showFc = fc && fc.days_until_full != null && (fc.days_until_full <= 30 || (p >= 50 && fc.days_until_full <= 90)); const fcHtml = showFc ? `<span class="v24-pill ${fc.days_until_full <= 14 ? "err" : "warn"}" style="font-size:9.5px" title="${esc(`Estimated full in ~${Math.round(fc.days_until_full)}d (+${fc.pct_per_day}%/day)`)}">~${Math.round(fc.days_until_full)}d</span>` : ""; return `<div class="ep-disk"><code title="${esc(d.mount)}">${esc(d.mount)}</code>${epBar(p)}<span class="ep-disk-fc">${fcHtml}</span><span class="ep-disk-p ${pctLvl(p)}">${Math.round(p)}%</span><span class="ep-disk-s">${tot ? `${gb(tot * p / 100)} / ${gb(tot)} GB` : ""}</span></div>`; }).join("")
                    : `<div class="hint" style="margin:0">${esc(t("v75NoDisks", "No drives reported yet."))}</div>`}
                </div>

                <div class="ep-sec" id="v74-upc-det">
                  <div class="ep-sec-h">${ico("clock", 14)} ${esc(t("v74UpcTitle", "Upcoming scheduled runs (next 14 days)"))} <span class="badge" id="v74-upc-n" style="font-size:10px">…</span></div>
                  <div id="v74-upc-body"><span class="hint" style="margin:0">${esc(t("v74UpcLoading", "Loading…"))}</span></div>
                </div>

                ${(svcs.length || evts.length) ? `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px">
                  ${svcs.length ? `<div class="ep-sec"><div class="ep-sec-h">${ico("services", 14)} ${esc(t("v75SvcHead", "Monitored services"))}</div>${svcs.slice(0, 12).map((s) => { const ok = String(s.status || "").toLowerCase() === "running"; return `<div style="display:flex;justify-content:space-between;gap:8px;align-items:center"><code>${esc(s.name)}</code><span class="v24-pill ${ok ? "ok" : "err"}" style="font-size:10px">${esc(s.status)}</span></div>`; }).join("")}</div>` : ""}
                  ${evts.length ? `<div class="ep-sec"><div class="ep-sec-h">${ico("alert", 14)} ${esc(t("v56RmmEventsHead", "Recent Critical Events"))}</div>${evts.slice(0, 6).map((e) => `<div style="font-family:monospace;margin-bottom:3px;word-break:break-word">${esc(e)}</div>`).join("")}</div>` : ""}
                </div>` : ""}

                ${(() => {
                  const cfields = sel.custom_fields || {};
                  const cfKeys = Object.keys(cfields);
                  const alerts = sel.alerts || [];
                  const arts = sel.artifacts || [];
                  if (!cfKeys.length && !alerts.length && !arts.length) return "";
                  return `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px">
                    ${alerts.length ? `<div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);font-size:12px">
                      <div style="font-weight:700;margin-bottom:6px">${esc(t("v56RmmAlertsHead", "Script Alerts"))} (${alerts.length})</div>
                      ${alerts.slice(0, 6).map((al) => `<div style="display:flex;justify-content:space-between;gap:6px;align-items:center;margin-bottom:4px">
                        <span><span class="v24-pill ${al.severity === "critical" ? "err" : "warn"}" style="font-size:10px;margin-right:4px">${esc(sevLabel(al.severity))}</span><strong>${esc(alertText(al, "title"))}</strong>${al.message ? ` — ${esc(alertText(al, "message"))}` : ""}</span>
                        <button type="button" class="btn xs v56-rmm-clr-al" data-alid="${esc(al.id)}">✕</button>
                      </div>`).join("")}
                    </div>` : ""}
                    ${cfKeys.length ? `<div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);font-size:12px">
                      <div style="font-weight:700;margin-bottom:6px">${esc(t("v56RmmFieldsHead", "Custom Asset Fields"))}</div>
                      ${cfKeys.map((k) => `<div><code>${esc(k)}</code>: <strong>${esc(cfields[k])}</strong></div>`).join("")}
                    </div>` : ""}
                    ${arts.length ? `<div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);font-size:12px">
                      <div style="font-weight:700;margin-bottom:6px">${esc(t("v56RmmArtsHead", "Diagnostic Artifacts"))}</div>
                      ${arts.slice(0, 5).map((ar) => `<details style="margin-bottom:4px"><summary style="cursor:pointer"><code>${esc(ar.name)}</code></summary><pre style="margin:4px 0 0;padding:6px;border-radius:6px;background:var(--panel);border:1px solid var(--border);overflow:auto;max-height:120px;font-size:10.5px">${esc(ar.content)}</pre></details>`).join("")}
                    </div>` : ""}
                  </div>`;
                })()}
              </div>

              <div class="ep-col">
                <div class="ep-sec">
                  <div class="ep-sec-h">${ico("shield", 14)} ${esc(t("v75Security", "Security"))}</div>
                  <dl class="ep-kv">
                    ${kv(t("v75Antivirus", "Antivirus"), secPill(sec.av, t("v75On", "On"), t("v75Off", "Off")))}
                    ${kv(sec.encMethod || t("v75Encryption", "Disk encryption"), secPill(sec.enc, t("v75On", "On"), t("v75Off", "Off")))}
                    ${kv(t("v75RemoteMode", "Remote control"), `<span class="v24-pill ${execOn ? "warn" : ""}" style="font-size:10px">${execOn ? esc(t("v56RmmModeExec", "Remote Exec Opt-In")) : esc(t("v56RmmModeRo", "Read-Only Telemetry"))}</span>`)}
                    ${sel.os === "windows" && !sel.revoked ? kv(t("v75Consent", "User consent"), sel.device_role === "server" && sel.capabilities?.allow_unattended_rd && hasRmmPerm("rmm_remote_unattended")
                      ? `<label class="check-row" style="font-size:11px;justify-content:flex-end" title="${esc(t("v56RdConsentToggleTip", "Default ON. Uncheck only for unattended headless Server administration."))}"><input type="checkbox" id="v56-rmm-rd-consent" ${sel.rd_require_consent !== false ? "checked" : ""} /> ${esc(t("v56RdConsentLbl", "Require Consent"))}</label>`
                      : `<span title="${esc(t("v56RdConsentLockedTip", "User consent is strictly enforced ON for Workstations and standard installs."))}">${esc(t("v56RdConsentLocked", "Consent: Always ON"))}</span>`) : ""}
                    ${tel.reboot_pending === true ? kv(t("v69RebootPending", "Reboot pending"), `<span class="v24-pill warn" style="font-size:10px">${esc(t("v75Yes", "Yes"))}</span>`) : ""}
                  </dl>
                </div>

                <div class="ep-sec">
                  <div class="ep-sec-h">${ico("info", 14)} ${esc(t("v75Details", "Details"))}</div>
                  <dl class="ep-kv">
                    ${kv(t("v75Os", "Operating system"), esc(sel.os_version || sel.os || ""))}
                    ${kv(t("v75Build", "Build"), esc(inv0.os_build || ""))}
                    ${kv(t("v75Ip", "IP address"), `<code>${esc(sel.ip || sel.source_ip || "—")}</code>`)}
                    ${kv(t("v75Customer", "Customer"), esc(sel.customer_name || ""))}
                    ${(() => { const L = agentLocation(sel); const fm = (x) => (x.src === "map" ? ` <span class="hint" style="font-size:10.5px">(${esc(t("v76LocFromMap", "from the map"))})</span>` : ""); return kv(t("v75Site", "Site"), L.site.v ? esc(L.site.v) + fm(L.site) : "") + kv(t("v76Location", "Location"), locText(L) ? esc(locText(L)) + ([L.building, L.room, L.floor].some((x) => x.src === "map") ? fm({ src: "map" }) : "") : ""); })()}
                    ${kv(t("v77Manufacturer", "Manufacturer"), esc(sel.manufacturer || ""))}
                    ${kv(t("v77DeviceType", "Device type"), (() => {
                      const ff = String(sel.form_factor || "").trim();
                      if (!ff) return "";
                      const ffMap = { Laptop: t("v77TypeLaptop", "Laptop"), Desktop: t("v77TypeDesktop", "Desktop"), Server: t("v77TypeServer", "Server"), VM: t("v77TypeVm", "Virtual Machine"), "Single-Board": t("v77TypeSbc", "Single-Board") };
                      return esc(ffMap[ff] || ff);
                    })())}
                    ${kv(t("v75Model", "Model"), esc(sel.model || ""))}
                    ${kv(t("v75Serial", "Serial number"), esc(sel.serial_number || sel.serial || ""))}
                    ${(() => {
                      const w = sel.warranty && typeof sel.warranty === "object" ? sel.warranty : null;
                      const mfgLow = String(sel.manufacturer || "").toLowerCase();
                      const detectedV = mfgLow.includes("dell") || mfgLow.includes("alienware") ? "Dell"
                        : (mfgLow === "hp" || mfgLow.startsWith("hp ") || mfgLow.includes("hewlett") || mfgLow.includes("hpe")) ? "HP"
                        : mfgLow.includes("lenovo") ? "Lenovo"
                        : (w && w.needs_api_key ? String(w.vendor || "") : "");
                      const recheckBtn = (sel.serial_number || sel.serial)
                        ? ` <button type="button" class="btn xs" id="v78-warranty-recheck" title="${esc(t("v78WarrantyRecheck", "Re-check warranty"))}" style="padding:1px 5px;font-size:10px;margin-left:4px">${ico("refresh", 10)}</button>`
                        : "";
                      if (w && w.warranty_end) {
                        const cls = w.status === "expired" ? "err" : (w.status === "expiring_soon" ? "warn" : "ok");
                        const tier = w.support_tier ? ` · ${esc(w.support_tier)}` : "";
                        const portal = w.portal_url && /^https?:\/\//i.test(w.portal_url) ? ` <a href="${esc(w.portal_url)}" target="_blank" rel="noopener noreferrer" style="font-size:10.5px">${esc(t("v77WarrantyPortal", "Portal"))} ↗</a>` : "";
                        return kv(t("v77Warranty", "Warranty"), `<span class="v24-pill ${cls}" style="font-size:10.5px">${esc(w.warranty_end)}</span>${tier}${portal}${recheckBtn}`);
                      }
                      if (detectedV && w && w.needs_api_key && (sel.serial_number || sel.serial)) {
                        const msg = t("v77WarrantyNeedsApi", "{vendor} detected — please configure API credentials in Settings").replace("{vendor}", detectedV);
                        const portal = w && w.portal_url && /^https?:\/\//i.test(w.portal_url) ? ` · <a href="${esc(w.portal_url)}" target="_blank" rel="noopener noreferrer" style="font-size:10.5px">${esc(t("v77WarrantyPortal", "Portal"))} ↗</a>` : "";
                        return kv(t("v77Warranty", "Warranty"), `<a href="#" id="v77-warranty-settings-link" style="color:var(--warn,#f59e0b);text-decoration:underline;font-size:11.5px">${esc(msg)}</a>${portal}${recheckBtn}`);
                      }
                      if (!w && detectedV && recheckBtn) return kv(t("v77Warranty", "Warranty"), `—${recheckBtn}`);
                      if (w && w.portal_url && /^https?:\/\//i.test(w.portal_url)) {
                        return kv(t("v77Warranty", "Warranty"), `<a href="${esc(w.portal_url)}" target="_blank" rel="noopener noreferrer" style="font-size:11.5px">${esc(w.vendor || "")} ${esc(t("v77WarrantyPortal", "Portal"))} ↗</a>${recheckBtn}`);
                      }
                      return "";
                    })()}
                    ${(() => {
                      const eol = sel.os_eol && typeof sel.os_eol === "object" ? sel.os_eol : null;
                      if (!eol || !eol.eol_date || eol.status === "unknown") return "";
                      if (eol.status === "eol") {
                        return kv(t("v78OsSupportLbl", "OS Support"), `<span class="v24-pill err" style="font-size:10.5px">EOL · ${esc(eol.eol_date)}</span> <span class="hint" style="font-size:10.5px">${esc(t("v78EolExpiredDesc", "End of Life — no longer receives OS security updates"))}</span>`);
                      }
                      if (eol.status === "soon") {
                        return kv(t("v78OsSupportLbl", "OS Support"), `<span class="v24-pill warn" style="font-size:10.5px">EOL &lt;6m · ${esc(eol.eol_date)}</span> <span class="hint" style="font-size:10.5px">${esc(t("v78EolSoonDesc", "Approaching End of Life — plan an OS upgrade"))}</span>`);
                      }
                      return kv(t("v78OsSupportLbl", "OS Support"), `<span class="v24-pill ok" style="font-size:10.5px">${esc(t("v78EolSupportedUntil", "Supported until {d}").replace("{d}", eol.eol_date))}</span>`);
                    })()}
                    ${(() => {
                      const svcExact = new Set(["defaultaccount", "wdagutilityaccount", "wsiaccount", "system", "local service", "network service", "anonymous logon", "iusr", "iwam", "aspnet", "sqldebugger", "sshd", "inteltelemetryagent", "defaultapppool", "iis_iusrs", "nobody", "daemon"]);
                      const svcPfx = ["dwm-", "umfd-", "iusr_", "iwam_", "nt authority\\", "nt service\\", "font driver host\\", "window manager\\", "healthmailbox", "sm_", "mssql", "sql", "sshd_", "__vmware", "inteltelemetry"];
                      const isSvc = (n) => {
                        const s = String(n || "").trim();
                        if (!s || s.endsWith("$")) return true;
                        const l = s.toLowerCase();
                        return svcExact.has(l) || svcPfx.some((p) => l.startsWith(p));
                      };
                      const raw = Array.isArray(tel.user_accounts) && tel.user_accounts.length ? tel.user_accounts : (tel.logged_in_users || []);
                      const seen = new Set();
                      const clean = [];
                      for (const u of raw) {
                        const name = typeof u === "string" ? u.trim() : String(u?.name || u?.user || "").trim();
                        if (!name || isSvc(name) || seen.has(name.toLowerCase())) continue;
                        seen.add(name.toLowerCase());
                        clean.push({ name, disabled: Boolean(typeof u === "object" && u && u.disabled) });
                      }
                      if (!clean.length) return "";
                      const disTip = t("v77DisabledAccount", "Disabled account");
                      const html = clean.map((u) => u.disabled
                        ? `<span style="color:#ef4444" title="${esc(disTip)}">${esc(u.name)}</span>`
                        : `<span>${esc(u.name)}</span>`
                      ).join(", ");
                      return kv(t("v77UserAccounts", "User accounts"), html);
                    })()}
                    ${kv(t("v56RmmBattery", "Battery"), inv0.hardware_health?.battery_pct != null ? `${Number(inv0.hardware_health.battery_pct)}%` : "")}
                    ${(() => { const _mn = mapNodeForAgent(sel); const _lbl = sel.linked_topology_node_label || _mn?.label || sel.linked_topology_node_id || ""; return kv(t("v75LanMap", "LAN map device"), _mn ? `<a href="#" id="v79-rmm-map-link" data-map-nid="${esc(_mn.id)}" style="color:var(--accent,#38bdf8);text-decoration:none;font-weight:600" title="${esc(t("v79ShowOnMapTip", "Switch to the Network Map tab, center on this linked device, and open its inspector."))}">${esc(_lbl)} →</a>` : (_lbl ? esc(_lbl) : "")); })()}
                    ${kv(t("v75AgentId", "Agent ID"), `<code style="font-size:10.5px">${esc(sel.agent_id)}</code>`)}
                  </dl>
                </div>
              </div>
            </div>
          </div>

          <div class="ep-pane" data-ep-pane="smart" ${paneHid("smart")}>${(() => {
            const sd = Array.isArray(inv0.hardware_health?.disks) ? inv0.hardware_health.disks : [];
            const smartColDefs = [
              ["type", t("v78SmartColType", "Type")],
              ["size", t("v78SmartColSize", "Size")],
              ["status", t("v78FimColStatus", "Status")],
              ["life", t("v78SmartColLife", "Life Left")],
              ["temp", t("v78SmartColTemp", "Temp")],
              ["poh", t("v78SmartColPoh", "Power-On")],
              ["errors", t("v78SmartColErr", "Errors")],
            ];
            let smartCols = smartColDefs.map((x) => x[0]);
            try {
              const saved = JSON.parse(localStorage.getItem("lanmap_smart_cols_v1") || "null");
              if (Array.isArray(saved) && saved.length) smartCols = saved;
            } catch (_) {}
            const shownS = new Set(smartCols);
            const actCols = smartColDefs.filter(([k]) => shownS.has(k));
            const rows = sd.map((dk) => {
              const name = dk.model || dk.friendly_name || dk.name || dk.device || "Disk";
              const serial = dk.serial ? `<div class="hint" style="margin:0;font-size:10.5px;font-family:monospace">${esc(dk.serial)}</div>` : "";
              const typeStr = [dk.bus, dk.media || dk.media_type || dk.type].filter(Boolean).join(" · ") || "—";
              const szStr = dk.size_gb ? `${Number(dk.size_gb) >= 1000 ? `${(Number(dk.size_gb) / 1000).toFixed(2)} TB` : `${dk.size_gb} GB`}` : "—";
              const st = String(dk.health || dk.status || dk.smart_status || "Unknown");
              const ok = /^(ok|healthy|passed|good)$/i.test(st);
              const bad = /fail|unhealthy|bad|crit|error/i.test(st);
              const life = dk.wear_pct != null ? Math.max(0, Math.min(100, 100 - Number(dk.wear_pct))) : null;
              const lifeCls = life == null ? "" : (life <= 15 ? "err" : (life <= 35 ? "warn" : "ok"));
              const lifeHtml = life != null
                ? `<div style="display:flex;align-items:center;gap:6px;min-width:110px"><div style="flex:1;height:6px;border-radius:99px;background:var(--border);overflow:hidden"><div style="height:100%;width:${life}%;background:${life <= 15 ? "var(--red,#ef4444)" : (life <= 35 ? "var(--amber,#f59e0b)" : "var(--green,#22c55e)")}"></div></div><span class="v24-pill ${lifeCls}" style="font-size:10px">${life}%</span></div>`
                : "—";
              const tempHtml = dk.temp_c != null
                ? `<span class="v24-pill ${Number(dk.temp_c) >= 70 ? "err" : (Number(dk.temp_c) >= 55 ? "warn" : "ok")}" style="font-size:10px">${Number(dk.temp_c)}°C</span>`
                : "—";
              const poh = dk.power_on_hours != null ? `${Number(dk.power_on_hours).toLocaleString()} h (${Math.floor(Number(dk.power_on_hours) / 24)}d)` : "—";
              const errs = (dk.read_errors != null || dk.write_errors != null)
                ? `${Number(dk.read_errors || 0) + Number(dk.write_errors || 0)}`
                : "—";
              const errCls = errs !== "—" && Number(errs) > 0 ? "color:var(--amber,#f59e0b);font-weight:700" : "color:var(--muted)";
              const cellMap = {
                type: `<td style="white-space:nowrap">${esc(typeStr)}</td>`,
                size: `<td style="white-space:nowrap">${esc(szStr)}</td>`,
                status: `<td><span class="v24-pill ${ok ? "ok" : (bad ? "err" : "warn")}" style="font-size:10px">${esc(st)}</span></td>`,
                life: `<td>${lifeHtml}</td>`,
                temp: `<td>${tempHtml}</td>`,
                poh: `<td style="white-space:nowrap;font-size:11.5px;color:var(--muted)">${esc(poh)}</td>`,
                errors: `<td style="text-align:right;font-family:monospace;${errCls}">${esc(errs)}</td>`,
              };
              return `<tr><td><strong>${esc(name)}</strong>${serial}</td>${actCols.map(([k]) => cellMap[k]).join("")}</tr>`;
            }).join("");
            return `<div class="ep-sec" style="display:flex;flex-direction:column;gap:10px">
              <div class="ep-sec-h" style="flex-wrap:wrap;gap:6px">
                ${ico("hardDrive", 14)} ${esc(t("v78SmartHead", "S.M.A.R.T. Physical Drives"))} <span class="badge" style="font-size:10px">${sd.length}</span>
                <div style="margin-left:auto;display:flex;gap:6px;align-items:center">
                  <div style="position:relative">
                    <button type="button" class="btn xs" id="v78-smart-cols-btn">${ico("layers", 11)} ${esc(t("v74RmmCols", "Columns"))}</button>
                    <div id="v78-smart-cols-pop" style="display:none;position:absolute;right:0;top:calc(100% + 4px);z-index:20;background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:8px 10px;flex-direction:column;gap:4px;min-width:170px;box-shadow:0 8px 24px rgba(0,0,0,.35);font-size:12px">
                      ${smartColDefs.map(([k, l]) => `<label class="check-row" style="margin:0"><input type="checkbox" class="v78-smart-col-cb" value="${k}" ${shownS.has(k) ? "checked" : ""} /> ${esc(l)}</label>`).join("")}
                    </div>
                  </div>
                  ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs primary" id="v78-smart-scan" ${!execOn ? "disabled" : ""}>${ico("refresh", 11)} ${esc(t("v74AppsScan", "Scan now"))}</button>` : ""}
                </div>
              </div>
              <div style="overflow-x:auto;border:1px solid var(--border);border-radius:8px">
                <table class="inv-table" style="font-size:12px">
                  <thead><tr>
                    <th>${esc(t("v78SmartColDrive", "Drive"))}</th>
                    ${actCols.map(([k, l]) => `<th${k === "errors" ? ' style="text-align:right"' : ""}>${esc(l)}</th>`).join("")}
                  </tr></thead>
                  <tbody>${rows || `<tr><td colspan="${actCols.length + 1}" class="hint">${esc(t("v78SmartEmpty", "No S.M.A.R.T. drive data collected yet. Click Scan now (Linux hosts require smartmontools)."))}</td></tr>`}</tbody>
                </table>
              </div>
            </div>`;
          })()}</div>

          <div class="ep-pane" data-ep-pane="services" ${paneHid("services")}>${(() => {
            const svInv = (sel.service_inventory && typeof sel.service_inventory === "object") ? sel.service_inventory : {};
            const svList = Array.isArray(svInv.services) ? svInv.services : [];
            const tkList = Array.isArray(svInv.tasks) ? svInv.tasks : [];
            const wl = (sel.service_watchlist && typeof sel.service_watchlist === "object") ? sel.service_watchlist : {};
            const effW = new Set((wl.effective_watched || []).map(svcKey));
            const ownW = new Set((wl.watched || []).map(svcKey));
            // Watched services the endpoint does not have at all stand first, so they are not overlooked.
            const known = new Set(svList.map((s) => svcKey(s.name)));
            const shownSvcs = [...(svList.length ? (sel.watched_services_down || []) : []).filter((d) => d.status === "missing" && !known.has(svcKey(d.service)))
              .map((d) => ({ name: d.service, status: "missing", startup: "" })), ...svList];
            const rows = shownSvcs.map((s) => {
              const nm = String(s.name || "");
              const st = String(s.status || "unknown").toLowerCase();
              const isRun = /^(running|active|started|ok)$/.test(st);
              const isQuiet = /^(idle|exited)$/.test(st); // waits for its trigger, or did its one job
              const isWatched = effW.has(svcKey(nm));
              const isOwnW = ownW.has(svcKey(nm));
              return `<tr data-svc-row="${esc(nm.toLowerCase())} ${esc(String(s.display || "").toLowerCase())}" data-svc-w="${isWatched ? "1" : "0"}">
                <td><div style="font-weight:600;font-family:monospace;font-size:11.5px">${esc(nm)}</div>${s.display && s.display !== nm ? `<div class="hint" style="margin:0;font-size:10.5px">${esc(s.display)}</div>` : ""}</td>
                <td><span class="${isQuiet ? "badge" : `v24-pill ${isRun ? "ok" : (isWatched ? "err" : "warn")}`}" style="font-size:10px">${esc(svcStatusText(st))}</span></td>
                <td style="font-size:11.5px;color:var(--muted)">${esc(svcStartupText(s.startup))}</td>
                <td><button type="button" class="btn xs ${isWatched ? "primary" : ""}" data-svc-watch="${esc(nm)}" title="${esc(t("v79SvcWatchTip", "Toggle whether this service is watched (alerts & Flow triggers if stopped)"))}">${isWatched ? "★" : "☆"}${isWatched && !isOwnW ? ` (${esc(t("v90SvcFromGroup", "from its group"))})` : ""}</button></td>
                <td style="white-space:nowrap">
                  ${hasRmmPerm("rmm_scripting") ? `
                    <button type="button" class="btn xs" data-svc-act="start" data-svc-name="${esc(nm)}" ${!execOn || isRun || st === "missing" ? "disabled" : ""}>${esc(t("v79SvcStart", "Start"))}</button>
                    <button type="button" class="btn xs" data-svc-act="restart" data-svc-name="${esc(nm)}" ${!execOn || st === "missing" ? "disabled" : ""}>${esc(t("v79SvcRestart", "Restart"))}</button>
                    <button type="button" class="btn xs" data-svc-act="stop" data-svc-name="${esc(nm)}" ${!execOn || !isRun ? "disabled" : ""}>${esc(t("v79SvcStop", "Stop"))}</button>
                  ` : "—"}
                </td>
              </tr>`;
            }).join("");
            const tkRows = tkList.map((tk) => `<tr>
              <td style="font-family:monospace;font-size:11.5px">${esc(tk.name)}</td>
              <td><span class="badge" style="font-size:10px">${esc(svcStatusText(tk.status))}</span></td>
              <td style="font-size:11px;color:var(--muted)">${esc(taskTime(tk.next_run))}</td>
              <td style="font-size:11px;color:var(--muted)">${esc(taskTime(tk.last_run))}</td>
            </tr>`).join("");
            return `<div class="ep-sec" style="display:flex;flex-direction:column;gap:10px">
              <div class="ep-sec-h" style="flex-wrap:wrap;gap:6px">
                ${ico("cpu", 14)} ${esc(t("v79SvcTitle", "Services, Daemons & Scheduled Tasks"))}
                ${svList.length ? `<span class="badge" style="font-size:10px">${svList.length}</span>` : ""}
                ${(wl.effective_watched || []).length ? `<span class="v24-pill ok" style="font-size:10px">★ ${(wl.effective_watched || []).length} ${esc(t("v79SvcWatchedLbl", "watched"))}</span>` : ""}
                <div style="margin-left:auto;display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                  <input type="search" id="v79-svc-filter" placeholder="${esc(t("v79SvcFilterPh", "Filter services…"))}" style="width:180px;font-size:11.5px;padding:3px 8px" />
                  <label class="chk" style="margin:0;font-size:11.5px"><input type="checkbox" id="v79-svc-only-watched" /><span>${esc(t("v79SvcOnlyWatched", "Watched only"))}</span></label>
                  ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v79-svc-wl-edit">${ico("edit", 11)} ${esc(t("v79SvcEditWl", "Edit Watchlist"))}</button>` : ""}
                  ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs primary" id="v79-svc-scan" ${!execOn ? "disabled" : ""}>${ico("refresh", 11)} ${esc(t("v79SvcScan", "Scan Services"))}</button>` : ""}
                </div>
              </div>
              <div style="overflow-x:auto;border:1px solid var(--border);border-radius:8px;max-height:460px;overflow-y:auto">
                <table class="inv-table" style="font-size:12px">
                  <thead><tr>
                    <th>${esc(t("v79SvcColName", "Service"))}</th>
                    <th>${esc(t("v78FimColStatus", "Status"))}</th>
                    <th>${esc(t("v79SvcColStartup", "Startup"))}</th>
                    <th>${esc(t("v79SvcColWatch", "Watch"))}</th>
                    <th>${esc(t("v79SvcColActions", "Actions"))}</th>
                  </tr></thead>
                  <tbody id="v79-svc-tbody">${rows || `<tr><td colspan="5" class="hint">${esc(t("v79SvcEmpty", "No service list collected yet. Click Scan Services to load live services & scheduled tasks."))}</td></tr>`}</tbody>
                </table>
              </div>
              ${tkList.length ? `<details style="border:1px solid var(--border);border-radius:8px;padding:8px 10px">
                <summary style="cursor:pointer;font-weight:600;font-size:12px">${ico("clock", 12)} ${esc(t("v79SvcTasksTitle", "Scheduled Tasks / Timers"))} (${tkList.length})</summary>
                <div style="overflow-x:auto;margin-top:8px">
                  <table class="inv-table" style="font-size:11.5px">
                    <thead><tr><th>${esc(t("v79SvcColName", "Name"))}</th><th>${esc(t("v78FimColStatus", "Status"))}</th><th>${esc(t("v79SvcNextRun", "Next run"))}</th><th>${esc(t("v79SvcLastRun", "Last run"))}</th></tr></thead>
                    <tbody>${tkRows}</tbody>
                  </table>
                </div>
              </details>` : ""}
            </div>`;
          })()}</div>

          <div class="ep-pane" data-ep-pane="security" ${paneHid("security")}>${(() => {
            const effPaths = Array.isArray(sel.fim_effective_paths) && sel.fim_effective_paths.length
              ? sel.fim_effective_paths
              : (Array.isArray(sel.fim_default_paths) ? sel.fim_default_paths : []);
            const baseObj = (sel.fim_baseline && typeof sel.fim_baseline === "object") ? sel.fim_baseline : {};
            const driftList = Array.isArray(sel.fim_events) ? sel.fim_events : [];
            const driftMap = new Map(driftList.map((e) => [String(e.path || ""), e]));
            const allFiles = Array.from(new Set([...effPaths, ...Object.keys(baseObj), ...driftList.map((e) => String(e.path || "")).filter(Boolean)]));
            const srcBadge = sel.fim_paths_source === "group"
              ? `<span class="badge" style="font-size:10px">${esc(t("v78FimSrcGroup", "Inherited from Asset Group"))}</span>`
              : sel.fim_paths_source === "endpoint"
                ? `<span class="v24-pill ok" style="font-size:10px">${esc(t("v78FimSrcCustom", "Custom on this endpoint"))}</span>`
                : `<span class="badge" style="font-size:10px">${esc(t("v78FimSrcDefault", "OS defaults"))}</span>`;
            const rows = allFiles.map((fp) => {
              const dr = driftMap.get(fp);
              const bm = baseObj[fp];
              const stHtml = dr
                ? `<span class="v24-pill err" style="font-size:10px">${esc(fimKindText(dr))}</span>`
                : (sel.fim_unreadable || []).includes(fp)
                  ? `<span class="v24-pill warn" style="font-size:10px">${esc(t("v90FimUnreadable", "Cannot be read"))}</span>`
                : bm?.missing
                  ? `<span class="badge" style="font-size:10px">${esc(t("v90SvcMissing", "Not on this endpoint"))}</span>`
                : bm
                  ? `<span class="v24-pill ok" style="font-size:10px">OK</span>`
                  : `<span class="badge" style="font-size:10px">${esc(t("v78FimStUnscanned", "Unscanned"))}</span>`;
              const hash = dr?.new_sha256 || bm?.sha256 || "";
              const ts = dr?.detected_at || bm?.updated_at || "";
              return `<tr>
                <td style="font-family:monospace;font-size:11.5px">${esc(fp)}</td>
                <td>${stHtml}</td>
                <td style="font-family:monospace;font-size:11px;color:var(--muted)">${hash ? `${esc(String(hash).slice(0, 16))}…` : "—"}</td>
                <td style="font-size:11px;color:var(--muted);white-space:nowrap">${ts ? esc(window.LanMapI18n?.formatTs?.(ts) || String(ts).slice(0, 19).replace("T", " ")) : "—"}</td>
              </tr>`;
            }).join("");
            return `<div class="ep-sec" style="display:flex;flex-direction:column;gap:10px">
              <div class="ep-sec-h" style="flex-wrap:wrap;gap:6px">
                ${ico("shield", 14)} ${esc(t("v78FimModalTitle", "File Integrity Monitor (FIM)"))} ${srcBadge}
                <div style="margin-left:auto;display:flex;gap:6px;flex-wrap:wrap">
                  ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v78-sec-fim-edit" ${!execOn ? "disabled" : ""}>${ico("edit", 11)} ${esc(t("v78FimEditBtn", "Edit Watchlist"))}</button>` : ""}
                  ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs primary" id="v78-sec-fim-scan" ${!execOn ? "disabled" : ""}>${ico("refresh", 11)} ${esc(t("v78FimBtn", "FIM Check"))}</button>` : ""}
                  ${driftList.length && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v78-sec-fim-accept">${esc(t("v78FimAcceptBtn", "Accept Baseline"))}</button>` : ""}
                </div>
              </div>
              <div style="overflow-x:auto;border:1px solid var(--border);border-radius:8px">
                <table class="inv-table" style="font-size:12px">
                  <thead><tr>
                    <th>${esc(t("v78FimColFile", "Monitored File"))}</th>
                    <th>${esc(t("v78FimColStatus", "Status"))}</th>
                    <th>SHA-256</th>
                    <th>${esc(t("v74AppsScanned", "Last scan"))}</th>
                  </tr></thead>
                  <tbody>${rows || `<tr><td colspan="4" class="hint">${esc(t("v78FimBaseEmpty", "No baseline recorded yet. Run a FIM scan to capture the initial file hashes."))}</td></tr>`}</tbody>
                </table>
              </div>
              ${driftList.length ? `<div style="padding:8px 10px;border:1px solid rgba(245,158,11,0.45);border-radius:8px;background:rgba(245,158,11,0.08)">
                <strong style="color:#fbbf24;font-size:12px">${esc(t("v78FimDriftTitle", "File Integrity Drift Detected"))} (${driftList.length})</strong>
                ${driftList.map((fe) => `<details style="margin-top:6px"><summary style="cursor:pointer;font-family:monospace;font-size:11.5px">${esc(fe.path)} <span class="hint">(${esc(fimKindText(fe))} · ${esc(taskTime(fe.detected_at))})</span></summary><pre style="margin:4px 0 0;padding:6px;background:var(--panel);border-radius:6px;max-height:160px;overflow:auto;font-size:10.5px">${esc(fimDiffText(fe))}</pre></details>`).join("")}
              </div>` : ""}
            </div>
            <div id="v2512-admin-radar"></div>
            <div id="v274-reg-editor"></div>
            <div id="v282-sec-ops"></div>`;
          })()}</div>

          <div class="ep-pane" data-ep-pane="settings" ${paneHid("settings")}>${(() => {
            const L = agentLocation(sel);
            const own = sel.location || {};
            const fld = (id, lbl, key, ph) => `<label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(lbl)}</span><input id="${id}" type="text" maxlength="64" value="${esc(own[key] || "")}" placeholder="${esc(L[key].src === "map" ? `${L[key].v} (${t("v76LocFromMap", "from the map")})` : ph)}" /></label>`;
            return `<div class="ep-sec" style="margin-bottom:12px">
              <div class="ep-sec-h">${ico("map", 14)} ${esc(t("v76Location", "Location"))}</div>
              <p class="hint" style="margin:0 0 8px;font-size:11.5px">${esc(L.node ? t("v76LocHintMap", "Empty fields use the linked map device ({0}). Values set here apply to this endpoint.").replace("{0}", L.node.label || L.node.id) : t("v76LocHintNoMap", "This endpoint is not on the map. Set its location here."))}</p>
              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;align-items:end">
                <label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(t("v75Customer", "Customer"))}</span><select id="v76-loc-cust">${custOptions(sel.customer_id || "", sel.customer_name || "")}</select></label>
                <label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(t("v75Site", "Site"))}${L.site.src === "map" ? ` <span class="hint" style="font-size:10.5px">(${esc(t("v76LocFromMap", "from the map"))}: ${esc(L.site.v)})</span>` : ""}</span><select id="v76-loc-site"></select></label>
                ${fld("v76-loc-building", t("v76LocBuilding", "Building"), "building", t("v76LocBuildingPh", "e.g. Main House"))}
                ${fld("v76-loc-room", t("v76LocRoom", "Room / Zone"), "room", t("v76LocRoomPh", "e.g. Office"))}
                ${fld("v76-loc-floor", t("v76LocFloor", "Floor / Level"), "floor", t("v76LocFloorPh", "e.g. 1F, 2F, B1"))}
                <button type="button" class="btn primary" id="v76-loc-save" style="justify-self:start;white-space:nowrap">${ico("save", 12)} ${esc(t("v76LocSave", "Save location"))}</button>
              </div>
            </div>
            <div class="ep-sec" style="margin-bottom:12px">
              <div class="ep-sec-h">${ico("shield", 14)} ${esc(t("v271TabPol", "Policy Tree"))}</div>
              <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                <select id="v76-pol-folder" style="min-width:220px"><option value="">—</option></select>
                <button type="button" class="btn xs primary" id="v76-pol-save">${ico("save", 12)} ${esc(t("save", "Save"))}</button>
              </div>
            </div>`;
          })()}<div class="ep-sec">
            <div class="ep-sec-h">${ico("hardDrive", 14)} ${esc(t("v56RmmDiskCfgTitle", "Drive / Mount Monitoring Config (Fixed Drives & Manual Paths)"))}</div>
            ${sel.os === "windows" ? (() => {
              const dc = sel.disk_config || {};
              const savedDrv = new Set((dc.win_drives || []).map((x) => String(x).toUpperCase()));
              const detectedDrv = new Set((tel.disks_found || disks.map((dk) => dk.mount)).map((m) => String(m || "").toUpperCase().replace(/[\\/]+$/, "")));
              const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("");
              return `<div style="margin-top:8px;display:flex;flex-direction:column;gap:8px;font-size:12px">
                <div class="hint" style="margin:0">${esc(t("v56RmmWinDrvHint", "Check specific drive letters to monitor (including A: or B: if used for fixed drives), or leave all unchecked for automatic fixed-drive detection (excludes removable USB & CD/DVD)."))}</div>
                <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(54px,1fr));gap:5px">
                  ${letters.map((L) => {
                    const dl = `${L}:`;
                    const chk = savedDrv.has(dl) ? "checked" : "";
                    const detStyle = detectedDrv.has(dl) ? "border-color:var(--accent,#38bdf8)" : "";
                    return `<label class="check-row" style="padding:4px 6px;border:1px solid var(--border);${detStyle};border-radius:6px;background:var(--panel);justify-content:center;font-family:monospace;font-size:11.5px"><input type="checkbox" class="v56-rmm-drv-cb" value="${dl}" ${chk} /> ${dl}</label>`;
                  }).join("")}
                </div>
                <div style="display:flex;gap:8px;flex-wrap:wrap">
                  <button type="button" class="btn xs primary" id="v56-rmm-save-disk">${ico("save", 12)} ${esc(t("v56RmmSaveDiskBtn", "Save Drive Config"))}</button>
                  <button type="button" class="btn xs" id="v56-rmm-auto-disk">${esc(t("v56RmmAutoDiskBtn", "Reset to Auto (All Fixed Drives)"))}</button>
                </div>
              </div>`;
            })() : (() => {
              const dc = sel.disk_config || {};
              return `<div style="margin-top:8px;display:flex;flex-direction:column;gap:8px;font-size:12px">
                <div class="hint" style="margin:0">${esc(t("v56RmmLinMntHint", "All local non-removable fixed filesystems are auto-detected (excluding USB, CD/DVD & tmpfs). Add extra manual mount paths (e.g. /mnt/data, /srv/nfs) or exclude paths below."))}</div>
                <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px">
                  <label style="display:flex;flex-direction:column;gap:4px">
                    <span class="hint" style="margin:0">${esc(t("v56RmmExtraMntLbl", "Manual Extra Mount Paths (comma-separated)"))}</span>
                    <input id="v56-rmm-extra-mnt" type="text" value="${esc((dc.extra_mounts || []).join(", "))}" placeholder="/mnt/data, /srv/backups" style="font-family:monospace;font-size:11.5px" />
                  </label>
                  <label style="display:flex;flex-direction:column;gap:4px">
                    <span class="hint" style="margin:0">${esc(t("v56RmmExclMntLbl", "Exclude Mount Paths (optional)"))}</span>
                    <input id="v56-rmm-excl-mnt" type="text" value="${esc((dc.exclude_mounts || []).join(", "))}" placeholder="/boot/firmware" style="font-family:monospace;font-size:11.5px" />
                  </label>
                </div>
                <div>
                  <button type="button" class="btn xs primary" id="v56-rmm-save-disk">${ico("save", 12)} ${esc(t("v56RmmSaveDiskBtn", "Save Drive Config"))}</button>
                </div>
              </div>`;
            })()}
          </div></div>


          ${sel.os === "windows" ? `<div class="ep-pane" data-ep-pane="activity" ${paneHid("activity")}><details style="border:1px solid var(--border);border-radius:10px;padding:8px 12px;background:var(--panel2)" id="v56-rmm-winevt-det">
            <summary style="cursor:pointer;font-weight:600;font-size:12.5px;display:flex;align-items:center;gap:6px">${ico("fileText", 14)} ${esc(t("v56WinEvtTitle", "Windows Event Viewer Explorer (Filter by Log, Level, Event ID & Text)"))}</summary>
            <div style="margin-top:10px;display:flex;flex-direction:column;gap:8px">
              <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
                <select id="v56-we-log" style="width:125px">
                  <option value="all">${esc(t("v56WinEvtAllLogs", "All Logs"))}</option>
                  <option value="System">System</option>
                  <option value="Application">Application</option>
                  <option value="Security">Security</option>
                </select>
                <select id="v56-we-lvl" style="width:120px">
                  <option value="all">${esc(t("v56WinEvtAllLvls", "All Levels"))}</option>
                  <option value="Critical">Critical</option>
                  <option value="Error">Error</option>
                  <option value="Warning">Warning</option>
                  <option value="AuditFailure">AuditFailure</option>
                </select>
                <input id="v56-we-id" type="text" placeholder="${esc(t("v56WinEvtIdPh", "Event ID (e.g. 7034)"))}" style="width:130px;font-family:monospace" />
                <input id="v56-we-q" type="search" placeholder="${esc(t("v56WinEvtSearchPh", "Filter source or message..."))}" style="flex:1;min-width:150px" />
                <button type="button" class="btn xs primary" id="v56-we-run">${ico("search", 12)} ${esc(t("v56WinEvtFilterBtn", "Filter Events"))}</button>
              </div>
              <div class="hint" style="margin:0">${esc(t("v91WinEvtWhat", "Shows the 50 newest warnings and errors of System and of Application, and the 20 newest failed audits of Security, such as failed sign-ins. The agent reads them every couple of minutes. Older agents send only the newest errors of System, without a time."))}</div>
              <div id="v56-we-list" style="display:flex;flex-direction:column;gap:5px;max-height:260px;overflow-y:auto;font-size:11.5px">
                <div class="hint" style="margin:0">${esc(t("v56WinEvtHint", "Click Filter Events to inspect Windows Event Viewer entries. Use the Windows Event Viewer ID trigger block in Automation Flows to react automatically to any Event ID."))}</div>
              </div>
            </div>
          </details></div>` : ""}

          <div class="ep-pane" data-ep-pane="patching" ${paneHid("patching")}>
          ${(() => {
            const availUpd = tel.available_updates || [];
            const blockedSet = new Set(sel.blocked_updates || []);
            const secCnt = availUpd.filter((u) => !blockedSet.has(u.id) && (u.severity === "security" || u.severity === "critical")).length;
            const unblockedCnt = availUpd.filter((u) => !blockedSet.has(u.id)).length;
            const extraBlocked = (sel.blocked_updates || []).filter((bid) => !availUpd.some((u) => u.id === bid));
            const pmKnown = Array.isArray(sel.package_managers);
            const pmList = pmKnown ? sel.package_managers : [];
            const noPm = pmKnown && pmList.length === 0;
            return `<div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:8px" id="v56-rmm-upd-card">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
                <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                  <strong style="font-size:13px">${ico("download", 14)} ${esc(t("v56RmmUpdTitle", "Available Updates & Patch Management"))}</strong>
                  ${!noPm ? `<span class="v24-pill ${unblockedCnt > 0 ? "warn" : "ok"}" style="font-size:10.5px">${unblockedCnt} ${esc(t("v56RmmUpdAvailLbl", "available"))}</span>` : ""}
                  ${secCnt > 0 ? `<span class="v24-pill err" style="font-size:10.5px">${secCnt} ${esc(t("v56RmmUpdSecLbl", "security"))}</span>` : ""}
                  ${blockedSet.size > 0 ? `<span class="badge" style="font-size:10.5px">${blockedSet.size} ${esc(t("v56RmmUpdBlockedLbl", "blocked"))}</span>` : ""}
                  ${pmList.map((pm) => `<span class="badge" style="font-size:10px;opacity:0.85">${esc(pm)}</span>`).join("")}
                </div>
                <div style="display:flex;gap:6px;flex-wrap:wrap">
                  <button type="button" class="btn xs" id="v56-rmm-upd-scan" ${!execOn || noPm ? "disabled" : ""}>${ico("refresh", 12)} ${esc(t("v56RmmUpdScanBtn", "Scan Updates"))}</button>
                  <button type="button" class="btn xs primary" id="v56-rmm-upd-inst-sel" ${!execOn || !unblockedCnt || noPm ? "disabled" : ""}>${ico("download", 12)} ${esc(t("v56RmmUpdInstSelBtn", "Install Selected"))}</button>
                  <button type="button" class="btn xs" id="v56-rmm-upd-inst-all" ${!execOn || noPm ? "disabled" : ""}>${ico("download", 12)} ${esc(t("v56RmmUpdInstAllBtn", "Install All Unblocked"))}</button>
                </div>
              </div>
              ${noPm ? `<div style="padding:10px 12px;border:1px solid rgba(245,158,11,0.45);border-radius:8px;background:rgba(245,158,11,0.1);color:var(--warn,#f59e0b);font-size:12px;display:flex;align-items:center;gap:8px">${ico("alert", 15)} <span>${esc(t("v77NoPmBanner", "No usable package managers found — patch management is not available on this endpoint."))}</span></div>` : ""}
              <div id="v56-rmm-upd-prog" style="display:none;flex-direction:column;gap:4px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;background:var(--panel)">
                <div style="display:flex;justify-content:space-between;font-size:11.5px"><span id="v56-rmm-upd-prog-lbl">Scanning...</span><span id="v56-rmm-upd-prog-pct" class="hint" style="margin:0">0%</span></div>
                <div style="height:6px;border-radius:999px;background:rgba(148,163,184,0.2);overflow:hidden"><div id="v56-rmm-upd-prog-bar" style="height:100%;width:10%;background:var(--accent,#0ea5e9);transition:width 0.4s ease"></div></div>
                <pre id="v56-rmm-upd-prog-out" style="display:none;margin:4px 0 0;max-height:110px;overflow:auto;font-size:11px;background:#0b1220;color:#cbd5e1;padding:6px;border-radius:6px;white-space:pre-wrap"></pre>
              </div>
              ${availUpd.length || extraBlocked.length ? `
                <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:11.5px">
                  <label class="check-row" style="gap:5px"><input type="checkbox" id="v56-rmm-upd-selall" ${!unblockedCnt ? "disabled" : ""} /> ${esc(t("v56RmmUpdSelAll", "Select all unblocked"))}</label>
                  <input id="v56-rmm-upd-filter" type="search" placeholder="${esc(t("v56RmmUpdFilterPh", "Filter packages or KBs..."))}" style="flex:1;min-width:150px;font-size:11.5px;padding:3px 8px" />
                  ${tel.updates_scanned_at ? `<span class="hint" style="margin:0;font-size:10.5px">${esc(t("v56RmmUpdScanned", "Last scanned"))}: ${esc((window.LanMapI18n?.formatTs?.(tel.updates_scanned_at) ?? tel.updates_scanned_at.replace("T", " ").slice(0, 19)))}</span>` : ""}
                </div>
                <div id="v56-rmm-upd-list" style="display:flex;flex-direction:column;gap:4px;max-height:260px;overflow-y:auto">
                  ${availUpd.map((u) => {
                    const isBlk = blockedSet.has(u.id);
                    const sevCls = (u.severity === "security" || u.severity === "critical") ? "err" : (u.severity === "important" ? "warn" : "");
                    const verTxt = (u.current_version && u.available_version) ? `${u.current_version} → ${u.available_version}` : (u.available_version || "");
                    return `<div class="v56-rmm-upd-row" data-upd-search="${esc((u.id + " " + u.name + " " + u.source + " " + u.severity).toLowerCase())}" style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:7px;background:var(--panel);font-size:11.5px;${isBlk ? "opacity:0.65" : ""}">
                      <label style="display:flex;align-items:center;gap:7px;min-width:0;flex:1;cursor:${isBlk ? "default" : "pointer"}">
                        <input type="checkbox" class="v56-rmm-upd-cb" value="${esc(u.id)}" ${isBlk ? "disabled" : ""} />
                        <div style="min-width:0;flex:1">
                          <div style="display:flex;align-items:center;gap:5px;flex-wrap:wrap">
                            <strong style="word-break:break-word">${esc(u.name)}</strong>
                            ${u.name !== u.id ? `<code style="font-size:10.5px">${esc(u.id)}</code>` : ""}
                            ${sevCls ? `<span class="v24-pill ${sevCls}" style="font-size:9.5px">${esc(u.severity)}</span>` : ""}
                            <span class="badge" style="font-size:9.5px">${esc(u.source || "os")}</span>
                            ${isBlk ? `<span class="v24-pill warn" style="font-size:9.5px">${esc(t("v56RmmUpdBlockedBadge", "Blocked"))}</span>` : ""}
                          </div>
                          ${verTxt ? `<div class="hint" style="margin:0;font-family:monospace;font-size:10.5px">${esc(verTxt)}</div>` : ""}
                        </div>
                      </label>
                      <div style="display:flex;gap:4px;flex-shrink:0">
                        ${!isBlk && execOn ? `<button type="button" class="btn xs primary v56-rmm-upd-one" data-uid="${esc(u.id)}">${esc(t("v56RmmUpdInstallBtn", "Install"))}</button>` : ""}
                        <button type="button" class="btn xs v56-rmm-upd-blk" data-uid="${esc(u.id)}" data-blk="${isBlk ? "0" : "1"}">${esc(isBlk ? t("v56RmmUpdUnblockBtn", "Unblock") : t("v56RmmUpdBlockBtn", "Block"))}</button>
                      </div>
                    </div>`;
                  }).join("")}
                  ${extraBlocked.map((bid) => `<div class="v56-rmm-upd-row" data-upd-search="${esc(bid.toLowerCase())}" style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:7px;background:var(--panel);font-size:11.5px;opacity:0.7">
                    <span><code>${esc(bid)}</code> <span class="v24-pill warn" style="font-size:9.5px">${esc(t("v56RmmUpdBlockedBadge", "Blocked"))}</span></span>
                    <button type="button" class="btn xs v56-rmm-upd-blk" data-uid="${esc(bid)}" data-blk="0">${esc(t("v56RmmUpdUnblockBtn", "Unblock"))}</button>
                  </div>`).join("")}
                </div>
              ` : `<div class="hint" style="margin:0">${esc(t("v56RmmUpdEmpty", "No update list collected yet (or endpoint is up to date). Click Scan Updates to query available OS/package updates."))}</div>`}
              <div style="border-top:1px solid var(--border);padding-top:8px;margin-top:2px;display:flex;align-items:center;justify-content:flex-start;gap:8px;flex-wrap:wrap">
                <button type="button" class="btn xs" id="v77-pm-info-btn" title="${esc(t("v77PmSupportBtn", "Supported package managers"))}">${ico("info", 12)} ${esc(t("v77PmSupportBtn", "Supported package managers"))}</button>
                ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v78-patch-appstore" ${!execOn ? "disabled" : ""}>${ico("box", 12)} ${esc(t("v78PatchAppStoreBtn", "Install 3rd-Party Apps"))}</button>` : ""}
              </div>
            </div>`;
          })()}
          </div>

          <div class="ep-pane" data-ep-pane="scripts" ${paneHid("scripts")}>
          <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:8px">
            <div style="font-weight:700;font-size:13px;display:flex;align-items:center;justify-content:space-between;gap:8px">
              <span>${ico("tools", 14)} ${esc(t("v56RmmRunOnHost", "Signed Remote Scripting & Remediation"))}</span>
              ${!execOn ? `<span class="v24-pill warn" style="font-size:10.5px">${esc(t("v56RmmModeRo", "Read-Only Telemetry"))}</span>` : ""}
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:8px">
              <select id="v56-rmm-d-lib" style="flex:1;min-width:200px">
                <option value="">${esc(t("v56RmmSelectLib", "— Load Remediation Template —"))}</option>
                ${scripts.filter((s) => {
                  const sos = String(s.os || "any").toLowerCase();
                  const aos = String(sel.os || "").toLowerCase();
                  if (!sos || sos === "any" || sos === "all" || !aos) return true;
                  if (aos.startsWith("win")) return sos.startsWith("win");
                  if (aos.startsWith("mac") || aos === "darwin") return sos.startsWith("mac") || sos === "darwin" || sos === "linux";
                  return sos === "linux" || sos === "unix";
                }).map((s) => `<option value="${esc(s.id)}">[${esc(s.os)}] ${esc(s.name)}</option>`).join("")}
              </select>
              <select id="v56-rmm-d-shell" style="width:150px">
                <option value="bash" ${defaultShell === "bash" ? "selected" : ""}>Bash (Linux)</option>
                <option value="powershell" ${defaultShell === "powershell" ? "selected" : ""}>PowerShell (Windows)</option>
              </select>
            </div>
            <details id="v64-ai-details" style="${_aiAssistantEnabled ? "" : "display:none;"}padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel)">
              <summary style="cursor:pointer;font-size:11.5px;font-weight:700;display:flex;align-items:center;justify-content:space-between;gap:8px;list-style:none">
                <span style="display:inline-flex;align-items:center;gap:5px">${ico("bot", 13)} ${esc(t("v64AiScriptTitle", "AI Script Assistant (Local Ollama)"))}</span>
                <span class="hint" style="margin:0;font-size:11px;font-weight:500">${esc(t("v62ClickExpand", "Click to expand"))} ▾</span>
              </summary>
              <div style="display:flex;flex-direction:column;gap:6px;margin-top:8px">
                <div style="display:flex;align-items:center;justify-content:flex-end;gap:8px;flex-wrap:wrap">
                  <span style="font-size:10.5px;color:var(--muted);display:inline-flex;align-items:center;gap:5px">${ico("link", 11)} ${esc(t("v42DepsLbl", "Links"))}: <button type="button" id="v64-ai-relies-link" style="cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:rgba(56,189,248,.10);border:1px solid rgba(56,189,248,.38);color:var(--accent,#38bdf8);font-weight:600">● ${esc(t("v26CatAi", "Local AI & Copilot"))} ↗</button></span>
                </div>
                <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                  <input id="v64-ai-prompt" type="text" placeholder="${esc(t("v64AiScriptPh", "Describe a script to draft (e.g. restart Print Spooler if stopped, find logs >500MB)..."))}" style="flex:1;min-width:200px;font-size:11.5px" />
                  <button type="button" class="btn xs primary" id="v64-ai-draft-btn">${ico("bot", 12)} ${esc(t("v64AiDraftBtn", "Draft Script"))}</button>
                  <button type="button" class="btn xs" id="v64-ai-explain-btn">${esc(t("v64AiExplainBtn", "Explain Script"))}</button>
                </div>
                <div id="v64-ai-out" class="hint" style="margin:0;font-size:11px;white-space:pre-wrap"></div>
              </div>
            </details>
            <textarea id="v56-rmm-d-script" rows="3" placeholder="${defaultShell === "powershell" ? "Get-Service | Where-Object Status -ne Running" : "uptime && df -h /"}" style="font-family:monospace;font-size:12px" ${!execOn ? "disabled" : ""}></textarea>
            <input id="v56-rmm-d-vars" type="text" placeholder="${esc(t("v56RmmVarsPh", "Runtime variables (optional, e.g. SERVICE=nginx, MAX_DAYS=7)"))}" style="font-family:monospace;font-size:11.5px" ${!execOn ? "disabled" : ""} />
            <details style="border:1px solid var(--border);border-radius:8px;padding:6px 10px;background:var(--panel);font-size:11.5px">
              <summary style="cursor:pointer;font-weight:600">${esc(t("v56RmmSdkRefTitle", "Built-In RMM Scripting SDK Helpers (Auto-Injected)"))}</summary>
              <div style="margin-top:6px;font-family:monospace;line-height:1.6">
                <div><strong>PowerShell:</strong> <code>Rmm-Alert</code>, <code>Rmm-Log</code>, <code>Rmm-SetCustomField</code>, <code>Rmm-CreateTicket</code>, <code>Rmm-UploadArtifact</code>, <code>$env:LANNOC_VAR_*</code></div>
                <div><strong>Bash:</strong> <code>rmm_alert</code>, <code>rmm_log</code>, <code>rmm_set_field</code>, <code>rmm_create_ticket</code>, <code>rmm_upload_artifact</code>, <code>$LANNOC_VAR_*</code></div>
              </div>
            </details>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              <button type="button" class="btn xs primary" id="v56-rmm-d-run" ${!execOn ? "disabled" : ""}>${ico("send", 12)} ${esc(t("v56RmmDispatchBtn", "Sign & Dispatch Command"))}</button>
              <input id="v56-rmm-d-sname" type="text" placeholder="${esc(t("v62SaveScriptPh", "Custom script name..."))}" style="width:180px;font-size:11.5px" />
              <button type="button" class="btn xs" id="v56-rmm-d-save-scr">${ico("save", 12)} ${esc(t("v62SaveScriptBtn", "Save Script"))}</button>
              <span class="hint" style="margin:0">${esc(t("v56RmmSignNote", "Signed with per-agent HMAC-SHA256 + 60s anti-replay nonce & recorded in Audit Log."))}</span>
            </div>
          </div>
          </div>



          <div class="ep-pane" data-ep-pane="software" ${paneHid("software")}>
          ${(() => {
            const inv = sel.inventory || {};
            const apps = Array.isArray(inv.software) ? inv.software : [];
            const pend = Object.values(inv.uninstalling || {});
            const errs = inv.uninstall_errors || {};
            const canRemove = execOn && hasRmmPerm("rmm_scripting");
            const srcLbl = { registry: "Windows", dpkg: "apt", rpm: "rpm", apk: "apk", brew: "Homebrew", cask: "Homebrew cask", app: t("v74AppsSrcApp", "App") };
            const rows = apps.map((a) => {
              const busy = pend.some((p) => p.uid === a.uid);
              const err = errs[a.uid];
              const q = `${a.name || ""} ${a.publisher || ""} ${a.version || ""}`.toLowerCase();
              return `<tr data-app-q="${esc(q)}">
                <td><strong>${esc(a.name)}</strong>${err ? `<div style="color:var(--danger,#ef4444);font-size:11px">${esc(/NO_SILENT_UNINSTALL/.test(err) ? t("v74AppsNoSilent", "No silent uninstaller: remove it over Remote Desktop.") : err)}</div>` : ""}</td>
                <td>${esc(a.version || "—")}</td>
                <td>${esc(a.publisher || "—")}</td>
                <td>${esc(srcLbl[a.source] || a.source || "—")}</td>
                <td style="white-space:nowrap">${esc(/^\d{8}$/.test(a.installed || "") ? `${a.installed.slice(0, 4)}-${a.installed.slice(4, 6)}-${a.installed.slice(6)}` : (a.installed || ""))}</td>
                <td style="text-align:right">${busy ? `<span class="v24-pill warn" style="font-size:10px">${esc(t("v74AppsRemoving", "Uninstalling…"))}</span>`
                  : (canRemove && a.uninstallable ? `<button type="button" class="btn xs v74-app-rm" data-uid="${esc(a.uid)}" data-name="${esc(a.name)}" style="color:var(--danger,#ef4444)">${ico("trash", 11)} ${esc(t("v74AppsUninstall", "Uninstall"))}</button>` : "")}</td>
              </tr>`;
            }).join("");
            return `<div class="ep-sec" id="v74-apps-det">
              <div class="ep-sec-h">${ico("box", 14)} ${esc(t("v74AppsTitle", "Installed apps"))} <span class="badge" style="font-size:10px">${apps.length}</span>${pend.length ? `<span class="v24-pill warn" style="font-size:10px">${esc(t("v74AppsRemoving", "Uninstalling…"))} ${pend.length}</span>` : ""}</div>
              <div style="display:flex;flex-direction:column;gap:8px;font-size:12px">
                <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
                  <input type="search" id="v74-apps-q" value="${esc(_rmmAppsQ)}" placeholder="${esc(t("v74AppsSearchPh", "Search apps, publishers, versions…"))}" style="flex:1;min-width:200px;max-width:360px" />
                  <button type="button" class="btn xs" id="v74-apps-scan" ${!execOn ? "disabled" : ""}>${ico("refresh", 12)} ${esc(t("v74AppsScan", "Scan now"))}</button>
                  <label class="check-row" style="margin:0;font-size:11.5px" title="${esc(t("v74AppsSkipTip", "Third-party app patching (Settings → RMM) leaves this endpoint alone."))}"><input type="checkbox" id="v74-apps-skip" ${sel.app_patch_skip ? "checked" : ""} ${hasRmmPerm("rmm_update_scheduler") ? "" : "disabled"} /> ${esc(t("v74AppsSkip", "No app auto-updates on this endpoint"))}</label>
                  <span class="hint" style="margin:0">${inv.software_scanned_at ? `${esc(t("v74AppsScanned", "Last scan"))}: ${esc(window.LanMapI18n?.formatTs?.(inv.software_scanned_at) || inv.software_scanned_at)}` : ""}</span>
                </div>
                ${apps.length ? `<div style="max-height:420px;overflow:auto;border:1px solid var(--border);border-radius:8px">
                  <table class="inv-table" style="font-size:12px"><thead style="position:sticky;top:0;z-index:1"><tr>
                    <th>${esc(t("v74AppsColName", "Name"))}</th><th>${esc(t("v74AppsColVer", "Version"))}</th><th>${esc(t("v74AppsColPub", "Publisher"))}</th><th>${esc(t("v74AppsColSrc", "Source"))}</th><th>${esc(t("v74AppsColInst", "Installed"))}</th><th></th>
                  </tr></thead><tbody>${rows}</tbody></table>
                </div>` : `<div class="hint" style="margin:0">${esc(execOn ? t("v74AppsEmpty", "No app list yet. Click Scan now.") : t("v74AppsNoExec", "Turn on remote execution for this agent to list and remove apps."))}</div>`}
              </div>
            </div>`;
          })()}
          ${(() => {
            const inv = sel.inventory || {};
            const sw = inv.software || [];
            const enc = inv.encryption || {};
            const hw = inv.hardware_health || {};
            const procs = sel.live_processes || [];
            const opBusy = !!(_rmmOpTrack && _rmmOpTrack.agentId === sel.agent_id);
            return `<div class="ep-sec">
              <div class="ep-sec-h">${ico("cpu", 14)} ${esc(t("v56OpsTitle", "Task Manager, Software Inventory, S.M.A.R.T., Encryption & WoL Relay"))}</div>
              <div style="display:flex;flex-direction:column;gap:10px;font-size:12px">
                <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                  <button type="button" class="btn xs" id="v56-ops-procs" ${!execOn || opBusy ? "disabled" : ""}>${ico("refresh", 12)} ${esc(t("v56OpsProcsBtn", "Refresh Processes"))}</button>
                  <button type="button" class="btn xs" id="v56-ops-inv" ${!execOn || opBusy ? "disabled" : ""} ${/^win/i.test(sel.os || "") ? `title="${esc(t("epScanKeyTip", "Also saves the BitLocker recovery key here. The automatic scans keep it up to date after that, but never collect it by themselves first."))}"` : ""}>${ico("search", 12)} ${esc(t("v56OpsInvBtn", "Scan Software / S.M.A.R.T. / Encryption"))}</button>
                  ${!/win|mac|darwin/i.test(sel.os || "") && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v78-ops-identify" ${!execOn ? "disabled" : ""} title="${esc(t("v78IdentifyHostTip", "Blink Raspberry Pi / chassis LEDs and flash primary NIC port LED for 30 seconds"))}">${ico("zap", 12)} ${esc(t("v78IdentifyHostBtn", "Identify Host"))}</button>` : ""}
                  ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v78-ops-fim" ${!execOn ? "disabled" : ""} title="${esc(t("v78FimTip", "Hash critical config files (/etc/ssh/sshd_config, authorized_keys, hosts) and alert on changes"))}">${ico("shield", 12)} ${esc(t("v78FimBtn", "FIM Check"))}</button>` : ""}
                  ${sel.has_escrow_key ? `<button type="button" class="btn xs primary" id="v56-ops-escrow">${ico("key", 12)} ${esc(t("v56OpsRevealKey", "Reveal BitLocker Key (PIN)"))}</button>` : ""}
                  ${enc.status ? `<span class="v24-pill ${/on|encrypt/i.test(enc.status) ? "ok" : "warn"}" style="font-size:10px">${esc(enc.method || "Disk")}: ${esc(enc.status)}</span>` : ""}
                  ${hw.battery_pct != null ? `<span class="badge" style="font-size:10px">${esc(t("v56RmmBattery", "Battery"))}: ${Number(hw.battery_pct)}%</span>` : ""}
                </div>
                ${opBusy ? `<div role="status" aria-live="polite" style="display:flex;flex-direction:column;gap:5px">
                  <span style="font-size:11.5px"><strong>${esc(_rmmOpTrack.kind === "procs" ? t("v56OpsProcsBtn", "Refresh Processes") : t("v56OpsInvBtn", "Scan Software / S.M.A.R.T. / Encryption"))}</strong> · <span id="v68-op-stage">${esc(opStageText(_rmmOpTrack.stage))}</span></span>
                  <div class="v68-indet"><span></span></div>
                </div>` : ""}
                ${procs.length ? `<div style="max-height:170px;overflow-y:auto;display:flex;flex-direction:column;gap:3px">
                  ${procs.slice(0, 15).map((pr) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:3px 7px;border:1px solid var(--border);border-radius:6px;background:var(--panel);font-family:monospace;font-size:11px">
                    <span><strong>${esc(pr.name)}</strong> (PID ${Number(pr.pid)}) · CPU ${pr.cpu != null ? Number(pr.cpu) : "—"} · ${pr.mem_mb != null ? Number(pr.mem_mb) : "—"} MB</span>
                    ${execOn && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs v56-ops-kill" data-pid="${Number(pr.pid)}" style="color:var(--danger,#ef4444)">${esc(t("v73TmKill", "End task"))}</button>` : ""}
                  </div>`).join("")}
                </div>` : ""}
                ${sw.length ? `<div class="hint" style="margin:0">${esc(t("v56OpsSwCount", "Installed Software"))}: <strong>${sw.length}</strong> (${sw.slice(0, 6).map((s) => esc(s.name)).join(", ")}${sw.length > 6 ? "…" : ""})</div>` : ""}
                ${Array.isArray(sel.fim_events) && sel.fim_events.length ? `<div style="padding:7px 9px;border:1px solid rgba(245,158,11,0.45);border-radius:8px;background:rgba(245,158,11,0.08)">
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:4px">
                    <strong style="color:#fbbf24">${esc(t("v78FimDriftTitle", "File Integrity Drift Detected"))} (${sel.fim_events.length})</strong>
                    <button type="button" class="btn xs" id="v78-fim-accept-all">${esc(t("v78FimAcceptBtn", "Accept Baseline"))}</button>
                  </div>
                  ${sel.fim_events.slice(0, 4).map((fe) => `<details style="margin-top:4px"><summary style="cursor:pointer;font-family:monospace;font-size:11px">${esc(fe.path)} <span class="hint">(${esc(fimKindText(fe))} · ${esc(taskTime(fe.detected_at))})</span></summary><pre style="margin:4px 0 0;padding:6px;background:var(--panel);border-radius:6px;max-height:140px;overflow:auto;font-size:10.5px">${esc(fimDiffText(fe))}</pre></details>`).join("")}
                </div>` : ""}
                <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;padding-top:6px;border-top:1px solid var(--border)">
                  <span class="hint" style="margin:0;font-weight:600">${esc(t("v56OpsWolLbl", "Subnet WoL Relay"))}:</span>
                  <input id="v56-ops-wol-mac" type="text" placeholder="AA:BB:CC:DD:EE:FF" style="width:165px;font-family:monospace;font-size:11.5px" ${!execOn ? "disabled" : ""} />
                  <button type="button" class="btn xs" id="v56-ops-wol-send" ${!execOn ? "disabled" : ""}>${ico("zap", 12)} ${esc(t("v56OpsWolBtn", "Wake MAC via Agent"))}</button>
                </div>
              </div>
            </div>`;
          })()}
          </div>

          <div class="ep-pane" data-ep-pane="activity" ${paneHid("activity")}>
            <div id="v2511-log-tailer"></div>
            <div id="v68-cmd-hist" style="display:flex;flex-direction:column;gap:6px"></div>
          </div>
        </div>
      `;
    }

    const subTabsHtml = `
      <div style="display:flex;gap:6px;margin-bottom:12px;border-bottom:1px solid var(--border);padding-bottom:8px;flex-wrap:wrap;align-items:center">
        ${sel && _rmmSub === "endpoints" ? "" : `<button type="button" class="btn xs ${_rmmSub === "endpoints" ? "primary" : ""}" data-rmm-sub="endpoints">${ico("monitor", 13)} ${esc(t("v56RmmSubEndpoints", "Endpoints"))} (${filtered.length})</button>`}
        <button type="button" class="btn xs ${_rmmSub === "deploy" ? "primary" : ""}" data-rmm-sub="deploy">${ico("key", 13)} ${esc(t("v58RmmSubDeploy", "Deploy / Enroll Agent"))}</button>
        <button type="button" class="btn xs ${_rmmSub === "groups" ? "primary" : ""}" data-rmm-sub="groups">${ico("layers", 13)} ${esc(t("v56RmmSubGroups", "Asset Groups & Scheduled Runs"))} (${_rmmGroupsCache.length} / ${_rmmSchedsCache.length})</button>
        <button type="button" class="btn xs ${_rmmSub === "customers" ? "primary" : ""}" data-rmm-sub="customers">${ico("building", 13)} ${esc(t("v56MspSubTab", "Customers & Onboarding"))} (${_rmmCustomersCache.length} / ${_rmmOnboardingCache.length})</button>
        <button type="button" class="btn xs ${_rmmSub === "logalerts" ? "primary" : ""}" data-rmm-sub="logalerts">${ico("fileText", 13)} ${esc(t("v56LogAlrtSubTab", "Log & Event Alerts"))} (${_rmmLogAlertsCache.length})</button>
        <button type="button" class="btn xs ${_rmmSub === "rbac" ? "primary" : ""}" data-rmm-sub="rbac">${ico("key", 13)} ${esc(t("v56RbacSubTab", "User Groups (RBAC)"))} (${_rmmUserGroupsCache.length})</button>
        <button type="button" class="btn xs ${_rmmSub === "ops25" ? "primary" : ""}" data-rmm-sub="ops25">${ico("sliders", 13)} ${esc(t("v25OpsHubSubTab", "Ops & Radars"))}</button>
        <button type="button" class="btn xs ${_rmmSub === "msp27" ? "primary" : ""}" data-rmm-sub="msp27">${ico("building", 13)} ${esc(t("v27MspHubSubTab", "Policies & PSA"))}</button>
        <button type="button" class="btn xs primary" id="v59-rmm-apps-btn">${ico("box", 13)} ${esc(t("v74DcAppStoreBtn", "App Store (winget / choco / apt)"))}</button>
        <button type="button" class="btn xs" id="v59-rmm-deep-btn">${ico("shield", 13)} ${esc(t("v59DeepControlBtn", "Deep Control & Apps"))}</button>
        <div style="margin-left:auto;display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          ${_rmmMyRoles && !(_rmmMyRoles.allowed || []).length ? `<span class="v24-pill warn" style="font-size:10.5px" title="${esc(t("v68RoleNoneTip", "Your sign-in groups ({g}) are not mapped to an RMM role. An administrator can map them under RMM › User Groups.").replace("{g}", (_rmmMyRoles.signin_groups || []).join(", ") || "-"))}">${esc(t("v68RoleNone", "No RMM role"))}</span>` : ""}
          ${_rmmUserGroupsCache.length && !(_rmmMyRoles && (_rmmMyRoles.allowed || []).length < 2) ? `<select id="v56-rmm-ugrp-sel" title="${esc(t("v56RbacActiveTip", "Active User Group (enforces tool permissions server-side & in UI)"))}" style="font-size:11.5px;min-width:135px">
            ${_rmmUserGroupsCache.filter((ug) => !_rmmMyRoles || (_rmmMyRoles.allowed || []).includes(ug.id)).map((ug) => `<option value="${esc(ug.id)}" ${_rmmActiveGroupId === ug.id ? "selected" : ""}>${esc(t("v68RoleLbl", "Role: {r}").replace("{r}", ug.name))}</option>`).join("")}
          </select>` : (_rmmMyRoles && (_rmmMyRoles.allowed || []).length === 1 ? `<span class="v24-pill" style="font-size:10.5px">${esc(t("v68RoleLbl", "Role: {r}").replace("{r}", (_rmmUserGroupsCache.find((g) => g.id === _rmmMyRoles.allowed[0]) || {}).name || _rmmMyRoles.allowed[0]))}</span>` : "")}
          ${_rmmCustomersCache.length ? `<select id="v56-rmm-cust-filter" style="font-size:11.5px;min-width:160px">
            <option value="">${esc(t("v56MspAllCusts", "All Customers"))}</option>
            <option value="-" ${_rmmCustFilter === "-" ? "selected" : ""}>${esc(t("v61NoCustomer", "No customer"))}</option>
            ${_rmmCustomersCache.map((c) => `<option value="${esc(c.id)}" ${_rmmCustFilter === c.id ? "selected" : ""}>${esc(c.name)} (${c.online_count}/${c.agent_count})</option>`).join("")}
          </select>` : ""}
        </div>
      </div>
    `;

    let mainSectionHtml = "";
    if (_rmmSub === "deploy") {
      const originUrl = (window.location && window.location.origin) ? window.location.origin : "http://127.0.0.1:8080";
      const deployCustOpts = _rmmCustomersCache.map((c) => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join("");
      const deployGrpOpts = _rmmGroupsCache.map((g) => `<option value="${esc(g.id)}">${esc(g.name)}</option>`).join("");
      mainSectionHtml = `
        <div class="settings-card" style="margin:0;gap:12px">
          <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px">
            <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("key", 15)} ${esc(t("v58RmmDeployTitle", "Deploy / Enroll Native Rust RMM Agent"))}</h3>
            <span class="badge" style="font-size:11px">v${esc(_latestAgentVer)} · ${esc(t("v83AgentSignedBadge", "Signed commands (HMAC-SHA256)"))}</span>
          </div>
          <p class="hint" style="margin:0;font-size:12px">${esc(t("v58RmmDeployDesc", "Generate a single-use enrollment token and 1-line installer for Windows (Workstation / Server), Linux (systemd), or macOS (launchd)."))}</p>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;align-items:end">
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span>${esc(t("v55RmmTargetOs", "Target OS & Role"))}</span>
              <select id="v55-rmm-os">
                <option value="linux">Linux (systemd · x86_64 / aarch64 / 32-bit ARM)</option>
                <option value="linux_py">${esc(t("v55RmmOsLinuxPy", "Other Linux (Python agent · any CPU, Python 3.6+)"))}</option>
                <option value="windows">Windows Workstation (PowerShell Service)</option>
                <option value="windows_server">Windows Server (Unattended-Capable + LAN Probe)</option>
                <option value="macos">macOS 12+ (launchd · Apple Silicon / Intel)</option>
              </select>
            </label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <span>${esc(t("v56MspCustLabel", "Customer / Tenant"))}</span>
                <button type="button" class="btn xs" id="v55-rmm-new-cust" style="padding:1px 6px;font-size:10.5px">+ ${esc(t("v58RmmNewCustBtn", "Create Site / Tenant"))}</button>
              </span>
              <select id="v55-rmm-cust">
                <option value="">${esc(t("v56MspDefaultCust", "— Default / Internal —"))}</option>
                ${deployCustOpts}
              </select>
            </label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <span>${esc(t("v56RmmGroupLabel", "Asset Group"))}</span>
                <button type="button" class="btn xs" id="v55-rmm-new-grp" style="padding:1px 6px;font-size:10.5px">+ ${esc(t("v58RmmNewGrpBtn", "Create Asset Group"))}</button>
              </span>
              <select id="v55-rmm-grp">
                <option value="">${esc(t("v56RmmNoGroup", "— None —"))}</option>
                ${deployGrpOpts}
              </select>
            </label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span>${esc(t("v76RmmSiteLabel", "Site (optional)"))}</span>
              <select id="v55-rmm-site"></select>
            </label>
          </div>
          <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);display:flex;flex-direction:column;gap:4px">
            <label class="check-row" style="font-size:12px;font-weight:600">
              <input type="checkbox" id="v55-rmm-allow-exec" />
              <span>${esc(t("v62DeployExecLbl", "Enable Remote Execution & Remote Desktop during install (&exec=1)"))}</span>
            </label>
            <div class="hint" style="margin:0;font-size:11px">${esc(t("v62DeployExecHint", "OFF (default) = Read-Only Telemetry only (safest for passive monitoring). ON = writes allow_remote_exec=true into local config.json so this endpoint accepts HMAC-SHA256 signed scripts, patch installs, file transfer, and Remote Desktop."))}</div>
          </div>
          <div id="v66-vdd-wrap" style="display:none;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);flex-direction:column;gap:4px">
            <label class="check-row" style="font-size:12px;font-weight:600">
              <input type="checkbox" id="v66-rmm-vdd" />
              <span>${esc(t("v66VddLbl", "Install a virtual display (for computers without a monitor)"))}</span>
            </label>
            <div class="hint" style="margin:0;font-size:11px">${esc(t("v66VddHint", "A server, VM or mini PC without a monitor often has no screen to show, so remote desktop stays black or tiny. This installs the free Virtual Display Driver (MIT licence): Windows then sees a monitor and draws the desktop and the sign-in screen. The driver is checked before it is installed (fixed version, SHA-256 and signature). Leave it off for computers with a monitor: they would get an extra, invisible screen. Remove it in Device Manager under Display adapters."))}</div>
          </div>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;max-width:420px">
            <span>${esc(t("v63TokModeLbl", "Installer token"))}</span>
            <select id="v55-rmm-tok-mode">
              <option value="single">${esc(t("v63TokModeSingle", "Single device · expires in 15 min (most secure)"))}</option>
              <option value="3600">${esc(t("v63TokMode1h", "Mass deployment · any number of devices for 1 hour"))}</option>
              <option value="28800">${esc(t("v63TokMode8h", "Mass deployment · any number of devices for 8 hours"))}</option>
              <option value="86400">${esc(t("v63TokMode24h", "Mass deployment · any number of devices for 24 hours"))}</option>
              <option value="604800">${esc(t("v63TokMode1w", "Mass deployment · any number of devices for 1 week"))}</option>
              <option value="unlimited">${esc(t("v68TokModeUnlimited", "Autopilot / MDM image · any number of devices, no expiry"))}</option>
            </select>
            <span class="hint" style="margin:0;font-size:11px">${esc(t("v63TokModeHint", "A mass deployment token works on every device that runs it until it expires: use it for GPO, Intune or migrating from another RMM, keep it private, and revoke it when the rollout is done."))}</span>
            <span class="hint" id="v68-tok-unlimited-warn" style="display:none;margin:0;font-size:11px;color:var(--warn,#f59e0b)">${esc(t("v68TokUnlimitedWarn", "Only for Windows Autopilot, Intune, Jamf or another MDM that installs the agent while preparing new devices, often months after the profile was made. The token never expires: anyone who gets it can enroll a device into this tenant until you revoke it. Keep it only inside the MDM profile or image, never in scripts, tickets or e-mail, and revoke it when the profile is retired. For a one-off rollout use a token that expires."))}</span>
          </label>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <button type="button" class="btn primary" id="v55-rmm-gen-token">${ico("key", 13)} ${esc(t("v55RmmGenToken", "Generate 1-Line Installer"))}</button>
            <button type="button" class="btn" id="v55-rmm-open-manual">${ico("fileText", 13)} ${esc(t("v55RmmOpenManual", "Agent Manual"))}</button>
            <button type="button" class="btn" id="v55-rmm-open-probes">${ico("radio", 13)} ${esc(t("v58RmmOpenProbes", "Standalone Remote Probes ↗"))}</button>
            <span id="v55-rmm-enroll-status" class="hint" style="margin:0;font-size:11.5px"></span>
          </div>
          <div id="v55-rmm-install-box" style="display:none;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <strong style="font-size:12px">${esc(t("v55RmmInstallCmdTitle", "One-Line Installer Command"))} <span id="v55-rmm-tok-exp" class="hint" style="font-weight:400"></span></strong>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                <a class="btn xs" id="v78-rmm-dl-script" href="#" style="display:none;text-decoration:none">${ico("download", 12)} ${esc(t("v78DownloadGpoBtn", "Download GPO / Intune Script"))}</a>
                <button type="button" class="btn xs primary" id="v55-rmm-copy-cmd">${ico("copy", 12)} ${esc(t("copyBtn", "Copy"))}</button>
              </div>
            </div>
            <pre id="v55-rmm-cmd-out" style="margin:0;padding:10px;border-radius:8px;background:#0b1220;color:#e2e8f0;font-size:11.5px;overflow-x:auto;white-space:pre-wrap;word-break:break-all"></pre>
            <div id="v55-rmm-mass-note" class="hint" style="display:none;margin:0;font-size:11.5px;color:var(--warn,#f59e0b)"></div>
            <div class="hint" style="margin:0;font-size:11px">Server URL: <code>${esc(originUrl)}</code> · ${esc(t("v58RmmDeployHint", "Run as Administrator (Windows) or root/sudo (Linux/macOS). Enrolled endpoints automatically appear in the Endpoints tab."))}</div>
          </div>
          <div id="v55-rmm-mass-list" style="display:none;flex-direction:column;gap:6px"></div>
        </div>
      `;
    } else if (_rmmSub === "logalerts") {
      const lgCards = _rmmLogAlertsCache.length
        ? _rmmLogAlertsCache.map((r) => `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;font-size:12px">
            <div style="flex:1;min-width:220px">
              <span class="v24-pill ${r.severity === "critical" ? "err" : (r.severity === "warn" ? "warn" : "ok")}" style="font-size:10px;margin-right:6px">${esc(r.severity === "critical" ? t("v28SevCrit", "Critical") : r.severity === "warn" ? t("v28SevWarn", "Warning") : t("v28SevInfo", "Info"))}</span>
              <strong>${esc(r.name)}</strong> · <span class="badge" style="font-size:10px">${esc({ windows_event: "Windows Event Viewer", syslog: "Linux Syslog / Journald" }[r.source_type] || t("v56LogAlrtCustomFile", "Custom Log File Path"))}</span>
              <div class="hint" style="margin:3px 0 0;font-size:11px;font-family:monospace">
                ${r.log_path ? `${esc(r.log_path)} · ` : ""}${r.log_name ? `Log:${esc(r.log_name)} · ` : ""}${r.event_id ? `ID:${esc(r.event_id)} · ` : ""}${r.pattern ? `/${esc(r.pattern)}/` : ""} · ${esc(t("v74LogCooldown", "cooldown {n} min").replace("{n}", Number(r.cooldown_min || 15)))}
              </div>
              ${r.too_slow ? `<div class="hint" style="margin:3px 0 0;font-size:11px;color:var(--warn,#f59e0b)">${esc(t("epErrRegexSlow", "This search text could take for ever on some lines, so it is not used. Leave out repeats inside repeats, such as (a+)+."))}</div>` : ""}
              ${r.source_type === "custom_file" ? `<div class="hint" style="margin:3px 0 0;font-size:11px">${esc(t("v74LogFileAuto", "Scanned automatically every {n} min on matching endpoints.").replace("{n}", Math.max(5, Number(r.cooldown_min || 15))))}${r.last_scan_at ? ` ${esc(t("v74LogLastScan", "Last scan: {when}, {n} endpoint(s).").replace("{when}", window.LanMapI18n?.formatTs?.(r.last_scan_at) || r.last_scan_at).replace("{n}", Number(r.last_scan_sent || 0)))}` : ""}</div>` : ""}
            </div>
            <div style="display:flex;gap:6px;align-items:center">
              ${r.source_type === "custom_file" && agents.length ? `<button type="button" class="btn xs primary" data-lg-scan="${esc(r.id)}" title="${esc(t("v74LogScanAllTip", "Scan this file now on every endpoint the rule applies to"))}">${ico("search", 11)} ${esc(t("v56LogAlrtScanBtn", "Run Scan"))}</button>` : ""}
              <button type="button" class="btn xs" data-lg-del="${esc(r.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v56RmmDelete", "Delete"))}</button>
            </div>
          </div>`).join("")
        : `<div class="hint" style="padding:10px;border:1px dashed var(--border);border-radius:8px">${esc(t("v56LogAlrtEmpty", "No custom log alert rules yet. Match Windows Event Viewer IDs, Linux Syslog/Journald patterns, or custom log files below."))}</div>`;
      mainSectionHtml = `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:14px;align-items:start">
          <div class="settings-card" style="margin:0;gap:10px">
            <h3 style="margin:0;display:inline-flex;align-items:center">${ico("fileText", 15)} ${esc(t("v56LogAlrtCreateTitle", "Create Custom Log / Event Alert Rule"))}</h3>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px">
              <input id="v56-lg-name" type="text" placeholder="${esc(t("v56LogAlrtNamePh", "Rule name (e.g. Disk Fail / Nginx 502)"))}" />
              <select id="v56-lg-src">
                <option value="windows_event">Windows Event Viewer</option>
                <option value="syslog">Linux Syslog / Journald</option>
                <option value="custom_file">${esc(t("v56LogAlrtCustomFile", "Custom Log File Path"))}</option>
              </select>
              <select id="v56-lg-sev">
                <option value="warn">${esc(t("v28SevWarn", "Warning"))}</option>
                <option value="critical">${esc(t("v28SevCrit", "Critical"))}</option>
                <option value="info">${esc(t("v28SevInfo", "Info"))}</option>
              </select>
              <input id="v56-lg-cd" type="number" value="15" min="1" max="1440" placeholder="Cooldown (min)" />
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px">
              <input id="v56-lg-log" type="text" placeholder="${esc(t("v56LogAlrtLogPh", "Event Log (System / Application)"))}" />
              <input id="v56-lg-eid" type="text" placeholder="${esc(t("v56LogAlrtEidPh", "Event ID (optional, e.g. 7034)"))}" style="font-family:monospace" />
              <input id="v56-lg-path" type="text" placeholder="${esc(t("v56LogAlrtPathPh", "Custom file (e.g. /var/log/nginx/error.log)"))}" style="font-family:monospace;display:none" />
            </div>
            <input id="v56-lg-pat" type="text" placeholder="${esc(t("v56LogAlrtPatPh", "Regex or text pattern to match (e.g. OutOfMemory|502 Bad Gateway)"))}" style="font-family:monospace;font-size:11.5px" />
            <button type="button" class="btn xs primary" id="v56-lg-save">${ico("save", 12)} ${esc(t("v56LogAlrtSaveBtn", "Save Log Alert Rule"))}</button>
          </div>
          <div class="settings-card" style="margin:0;gap:8px">
            <h3 style="margin:0;display:inline-flex;align-items:center">${ico("shield", 15)} ${esc(t("v56LogAlrtListTitle", "Active Log Alert Rules"))}</h3>
            <div style="display:flex;flex-direction:column;gap:6px">${lgCards}</div>
          </div>
        </div>
      `;
    } else if (_rmmSub === "rbac") {
      const permLabels = [
        ["rmm_view", t("v56PermView", "RMM Read-Only")],
        ["rmm_remote_desktop", t("v56PermRd", "Remote Desktop (Consent)")],
        ["rmm_remote_unattended", t("v56PermRdUnatt", "Unattended Server RD")],
        ["rmm_scripting", t("v56PermScript", "Script Runner")],
        ["scheduled_scripts", t("v74PermSchedScripts", "Scheduled scripts")],
        ["ansible_adhoc", t("v74PermAnsible", "Ansible ad-hoc")],
        ["rmm_updates", t("v56PermUpd", "Endpoint Updates")],
        ["rmm_update_scheduler", t("v56PermSched", "Update Scheduler")],
        ["rmm_agent_admin", t("v56PermAdmin", "Agent Admin")],
        ["settings_access", t("v74PermSettings", "Settings & roles")],
      ];
      const tabLabels = [["map", t("v74TabMap", "Map")], ["table", t("v74TabDevices", "Devices")], ["rack", t("v74TabRack", "Rack")], ["ipam", "IPAM"], ["zigbee", "IoT"],
        ["services", t("v74TabServices", "Services")], ["campus", t("v74TabCampus", "Campus")], ["stats", t("v74TabStats", "Stats")], ["audit", t("v74TabAudit", "Audit")], ["rmm", "RMM"], ["tools", t("v74TabTools", "Tools")]];
      const panelLabels = [["diagnostics", t("v74PanelDiag", "Diagnostics")], ["ansible", "Ansible"], ["docker", "Docker"], ["ups", "UPS"], ["rmm_quick", t("v74PanelRmm", "RMM quick actions")], ["device_edit", t("v74PanelEdit", "Device editing")]];
      const editing = _rmmUserGroupsCache.find((g) => g.id === _rmmRoleEditId) || null;
      const ePerms = editing ? (editing.permissions || {}) : { rmm_view: true };
      const eCust = new Set(editing?.customer_ids || []);
      const eTabs = new Set(editing ? (editing.visible_tabs || tabLabels.map((x) => x[0])) : tabLabels.map((x) => x[0]));
      const ePanels = new Set(editing ? (editing.sidebar_panels || panelLabels.map((x) => x[0])) : panelLabels.map((x) => x[0]));
      const canEditRoles = hasRmmPerm("settings_access");
      const ugrpCards = _rmmUserGroupsCache.map((ug) => `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:6px;font-size:12px">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <div><strong>${esc(ug.name)}</strong> ${ug.builtin ? `<span class="badge" style="font-size:10px;margin-left:4px">${esc(t("v74RoleBuiltin", "Built-in"))}</span>` : ""}</div>
          <div style="display:flex;gap:6px">
            ${canEditRoles ? `<button type="button" class="btn xs ${_rmmRoleEditId === ug.id ? "primary" : ""}" data-ugrp-edit="${esc(ug.id)}">${ico("edit", 11)} ${esc(t("v74RoleEdit", "Edit"))}</button>` : ""}
            ${!ug.builtin && canEditRoles ? `<button type="button" class="btn xs" data-ugrp-del="${esc(ug.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v56RmmDelete", "Delete"))}</button>` : ""}
          </div>
        </div>
        <div class="hint" style="margin:0;font-size:11px">${esc(t("v74RoleCustomers", "Customers"))}: ${(ug.customer_ids || []).length ? esc((ug.customer_ids || []).map((cid) => _rmmCustomersCache.find((c) => c.id === cid)?.name || cid).join(", ")) : esc(t("v74RoleAllCustomers", "all"))}</div>
        ${ug.description ? `<div class="hint" style="margin:0;font-size:11px">${esc(ug.description)}</div>` : ""}
        <div style="display:flex;flex-wrap:wrap;gap:5px">
          ${permLabels.map(([pk, pl]) => `<span class="v24-pill ${ug.permissions?.[pk] ? "ok" : ""}" style="font-size:10px;opacity:${ug.permissions?.[pk] ? "1" : "0.45"}">${esc(pl)}</span>`).join("")}
        </div>
        <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
          <label class="hint" style="margin:0;font-size:11px" for="v68-sg-${esc(ug.id)}">${esc(t("v68SigninGroups", "Sign-in groups"))}</label>
          <input id="v68-sg-${esc(ug.id)}" data-sg-input="${esc(ug.id)}" type="text" value="${esc((ug.signin_groups || []).join(", "))}" placeholder="${esc(t("v68SigninGroupsPh", "e.g. Administrators, Helpdesk"))}" style="flex:1;min-width:160px;font-size:11.5px" ${hasRmmPerm("settings_access") ? "" : "disabled"} />
          ${hasRmmPerm("settings_access") ? `<button type="button" class="btn xs" data-sg-save="${esc(ug.id)}">${esc(t("v68Save", "Save"))}</button>` : ""}
        </div>
      </div>`).join("");
      mainSectionHtml = `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:14px;align-items:start">
          <div class="settings-card" style="margin:0;gap:10px">
            <h3 style="margin:0;display:inline-flex;align-items:center">${ico("key", 15)} ${esc(editing ? t("v74RoleEditTitle", "Edit role: {name}").replace("{name}", editing.name) : t("v74RoleNewTitle", "New role"))}</h3>
            <input id="v56-ug-name" type="text" value="${esc(editing?.name || "")}" placeholder="${esc(t("v56RbacNamePh", "Group name (e.g. Level-1 Support, Patch Operators)"))}" ${canEditRoles ? "" : "disabled"} />
            <input id="v56-ug-desc" type="text" value="${esc(editing?.description || "")}" placeholder="${esc(t("v56RbacDescPh", "Description (optional)"))}" ${canEditRoles ? "" : "disabled"} />
            <div class="hint" style="margin:0;font-weight:600">${esc(t("v74RolePerms", "Permissions"))}</div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:6px;font-size:12px">
              ${permLabels.map(([pk, pl]) => `<label class="check-row"><input type="checkbox" class="v56-ug-perm" value="${pk}" ${pk === "rmm_view" || ePerms[pk] ? "checked" : ""} ${pk === "rmm_view" || (pk === "settings_access" && editing?.id === "ugrp_admins") || !canEditRoles ? "disabled" : ""} /> ${esc(pl)}</label>`).join("")}
            </div>
            <div class="hint" style="margin:0;font-weight:600">${esc(t("v74RoleCustomersLbl", "Customers this role can see (none ticked: all)"))}</div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:6px;font-size:12px">
              ${_rmmCustomersCache.length ? _rmmCustomersCache.map((c) => `<label class="check-row"><input type="checkbox" class="v74-ug-cust" value="${esc(c.id)}" ${eCust.has(c.id) ? "checked" : ""} ${canEditRoles ? "" : "disabled"} /> ${esc(c.name || c.id)}</label>`).join("") : `<span class="hint" style="margin:0">${esc(t("v74RoleNoCustomers", "No customers yet."))}</span>`}
            </div>
            <details style="font-size:12px">
              <summary style="cursor:pointer" class="hint">${esc(t("v74RoleUiLbl", "Visible tabs and side panels"))}</summary>
              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:6px;margin-top:6px">
                ${tabLabels.map(([k, l]) => `<label class="check-row"><input type="checkbox" class="v74-ug-tab" value="${k}" ${eTabs.has(k) || k === "map" ? "checked" : ""} ${k === "map" || !canEditRoles ? "disabled" : ""} /> ${esc(l)}</label>`).join("")}
              </div>
              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:6px;margin-top:8px">
                ${panelLabels.map(([k, l]) => `<label class="check-row"><input type="checkbox" class="v74-ug-panel" value="${k}" ${ePanels.has(k) ? "checked" : ""} ${canEditRoles ? "" : "disabled"} /> ${esc(l)}</label>`).join("")}
              </div>
            </details>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              ${canEditRoles ? `<button type="button" class="btn xs primary" id="v56-ug-save">${ico("save", 12)} ${esc(editing ? t("v74RoleSaveChanges", "Save changes") : t("v56RbacSaveBtn", "Save User Group"))}</button>` : `<span class="hint" style="margin:0">${esc(t("v74RoleNoRight", "Your role cannot change roles."))}</span>`}
              ${editing ? `<button type="button" class="btn xs" id="v74-ug-new">${ico("plus", 12)} ${esc(t("v74RoleNew", "New role instead"))}</button>` : ""}
            </div>
          </div>
          <div class="settings-card" style="margin:0;gap:8px">
            <h3 style="margin:0;display:inline-flex;align-items:center">${ico("shield", 15)} ${esc(t("v56RbacListTitle", "Configured User Groups"))}</h3>
            <p class="hint" style="margin:0;font-size:11.5px">${esc(t("v68SigninGroupsHint", "With Business Mode or SSO, each signed-in user can only use the roles their sign-in groups are listed under (Business Mode security groups, or the groups SSO maps users to: Administrators, Network Engineers, Operators, Viewers). Users in none of them get no RMM access. With only an Admin PIN, the role is chosen in the menu above."))}</p>
            <div style="display:flex;flex-direction:column;gap:8px">${ugrpCards}</div>
          </div>
        </div>
      `;
    } else if (_rmmSub === "customers") {
      const custCards = _rmmCustomersCache.length
        ? _rmmCustomersCache.map((c) => `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;font-size:12px">
            <div>
              <strong>${esc(c.name)}</strong>
              <span class="v24-pill ${c.online_count > 0 ? "ok" : ""}" style="font-size:10px;margin-left:6px">${esc(t("v56RmmNOnline", "{n}/{total} online").replace("{n}", Number(c.online_count || 0)).replace("{total}", Number(c.agent_count || 0)))}</span>
              <div class="hint" style="margin:3px 0 0;font-size:11px">${esc(t("v56MspSitesLbl", "Sites"))}: ${(c.sites || []).map((s) => `<code>${esc(s)}</code>`).join(", ")}${c.contact ? ` · ${esc(c.contact)}` : ""}</div>
            </div>
            <button type="button" class="btn xs" data-cust-del="${esc(c.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v56RmmDelete", "Delete"))}</button>
          </div>`).join("")
        : `<div class="hint" style="padding:10px;border:1px dashed var(--border);border-radius:8px">${esc(t("v56MspNoCusts", "No MSP customers created yet. Add customers & sites below to segment endpoints, installers, and onboarding automations."))}</div>`;

      const custNameById = Object.fromEntries(_rmmCustomersCache.map((c) => [c.id, c.name]));
      const catNameById = Object.fromEntries(_rmmCatalogCache.map((a) => [a.id, a.name]));
      const onbCards = _rmmOnboardingCache.length
        ? _rmmOnboardingCache.map((r) => {
            let appsSummary = "";
            if (r.run_type === "apps") {
              const catNames = (r.catalog_app_ids || []).map((id) => catNameById[id] || id);
              const rawPkgs = (r.packages || []);
              const allLabels = [...catNames, ...rawPkgs];
              appsSummary = `<div class="hint" style="margin:3px 0 0;font-size:11px"><span class="badge" style="font-size:10px;margin-right:4px">${esc(r.pkg_manager || "winget")}</span>${allLabels.map((p) => `<code style="margin-right:4px">${esc(p)}</code>`).join("")}</div>`;
            }
            return `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;font-size:12px">
            <div style="flex:1;min-width:220px">
              <span class="v24-pill ${r.enabled ? "ok" : ""}" style="font-size:10px;margin-right:6px">${esc(r.enabled ? t("v56RmmSchActive", "Active") : t("v56RmmSchPaused", "Paused"))}</span>
              <strong>${esc(r.name)}</strong> · <span class="badge" style="font-size:10px">${esc(runTypeLabel(r.run_type))}</span>
              <div class="hint" style="margin:3px 0 0;font-size:11px">
                ${r.customer_id ? `${esc(custNameById[r.customer_id] || r.customer_id)}` : esc(t("v56MspAllCusts", "All Customers"))}
                ${r.site_filter ? ` · ${esc(t("v75Site", "Site"))}: ${esc(r.site_filter)}` : ""}
                · ${esc(r.role_filter ? roleLabel(r.role_filter) : t("v56OnbAnyRole", "Any Role"))}
                · ${esc(r.os_filter ? osLabel(r.os_filter) : t("v56OnbAnyOs", "Any OS"))}
              </div>
              ${appsSummary}
            </div>
            <button type="button" class="btn xs" data-onb-pause="${esc(r.id)}">${esc(r.enabled ? t("v68PlPause", "Pause") : t("v90Resume", "Resume"))}</button>
            <button type="button" class="btn xs" data-onb-del="${esc(r.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v56RmmDelete", "Delete"))}</button>
          </div>`;
          }).join("")
        : `<div class="hint" style="padding:10px;border:1px dashed var(--border);border-radius:8px">${esc(t("v56OnbEmpty", "No onboarding automations yet. Rules created here execute automatically once when a matching agent enrolls."))}</div>`;

      mainSectionHtml = `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:14px;align-items:start">
          <div class="settings-card" style="margin:0;gap:10px">
            <h3 style="margin:0;display:inline-flex;align-items:center">${ico("building", 15)} ${esc(t("v56MspCustTitle", "MSP Customers & Sites"))}</h3>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px">
              <input id="v56-cust-name" type="text" placeholder="${esc(t("v56MspCustNamePh", "Customer name (e.g. Acme Corp)"))}" />
              <input id="v56-cust-sites" type="text" value="" placeholder="${esc(t("v56MspSitesPh", "Sites (comma-separated, e.g. HQ, Branch 1)"))}" />
              <input id="v56-cust-contact" type="text" placeholder="${esc(t("v56MspContactPh", "Contact / SLA note (optional)"))}" />
            </div>
            <button type="button" class="btn xs primary" id="v56-cust-save">${ico("save", 12)} ${esc(t("v56MspSaveCustBtn", "Save Customer"))}</button>
            <div style="display:flex;flex-direction:column;gap:6px">${custCards}</div>
          </div>

          <div class="settings-card" style="margin:0;gap:10px">
            <h3 style="margin:0;display:inline-flex;align-items:center">${ico("zap", 15)} ${esc(t("v56OnbTitle", "Agent Onboarding Automations (Run on First Install)"))}</h3>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px">
              <input id="v56-onb-name" type="text" placeholder="${esc(t("v56OnbNamePh", "Rule name (e.g. Server Baseline)"))}" />
              <select id="v56-onb-cust">
                <option value="">${esc(t("v56MspAllCusts", "All Customers"))}</option>
                ${_rmmCustomersCache.map((c) => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join("")}
              </select>
              <input id="v56-onb-site" type="text" placeholder="${esc(t("v56RmmSiteOptPh", "Site filter (optional)"))}" />
              <select id="v56-onb-role">
                <option value="">${esc(t("v56OnbAnyRole", "Any Role"))}</option>
                <option value="server">${esc(t("v56RoleServer", "Server"))}</option>
                <option value="workstation">${esc(t("v56RoleWorkstation", "Workstation"))}</option>
              </select>
              <select id="v56-onb-os">
                <option value="">${esc(t("v56OnbAnyOs", "Any OS"))}</option>
                <option value="windows">Windows</option>
                <option value="linux">Linux</option>
                <option value="macos">macOS</option>
              </select>
              <select id="v56-onb-type">
                <option value="script">${esc(t("v56RmmRunScriptOpt", "Signed Script"))}</option>
                <option value="apps">${esc(t("v56RmmRunAppsOpt", "Install Apps (winget / choco / apt / brew)"))}</option>
                <option value="patch">${esc(t("v56RmmRunPatchOpt", "OS Update / Patch Policy"))}</option>
              </select>
            </div>
            <div id="v56-onb-script-box" style="display:flex;flex-direction:column;gap:6px">
              <div style="display:flex;gap:6px">
                <select id="v56-onb-lib" style="flex:1">
                  <option value="">${esc(t("v56RmmSelectLib", "— Load Remediation Template —"))}</option>
                  ${scripts.map((s) => `<option value="${esc(s.id)}">[${esc(s.os)}] ${esc(s.name)}</option>`).join("")}
                </select>
                <select id="v56-onb-shell" style="width:130px">
                  <option value="powershell">PowerShell</option>
                  <option value="bash">Bash</option>
                </select>
              </div>
              <textarea id="v56-onb-script" rows="2" placeholder="Rmm-Log 'Endpoint onboarded'" style="font-family:monospace;font-size:11.5px"></textarea>
            </div>
            <div id="v56-onb-apps-box" style="display:none;flex-direction:column;gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
              <div style="display:grid;grid-template-columns:minmax(160px,220px) minmax(0,1fr);gap:8px;align-items:center">
                <select id="v56-onb-pkg-mgr">
                  <option value="winget">winget (Windows)</option>
                  <option value="choco">choco (Windows — Chocolatey)</option>
                  <option value="apt">apt (Linux)</option>
                  <option value="brew">brew (macOS)</option>
                </select>
                <input id="v56-onb-pkgs" type="text" placeholder="${esc(t("v56OnbPkgsPh", "Package IDs (comma-separated, e.g. 7zip.7zip, Git.Git or sysinternals)"))}" />
              </div>
              ${_rmmCatalogCache.length ? `
                <div style="font-size:11px;color:var(--muted)">${esc(t("v56OnbCatHint", "Or select apps from Software Catalog (auto-uses winget / choco / apt / brew per OS):"))}</div>
                <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:5px;max-height:140px;overflow-y:auto;padding:2px">
                  ${_rmmCatalogCache.map((a) => `<label class="check-row" style="font-size:11.5px;padding:4px 6px;border:1px solid var(--border);border-radius:6px;background:var(--panel)"><input type="checkbox" class="v56-onb-cat-cb" value="${esc(a.id)}" /> <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(a.winget || a.choco || a.apt || a.brew || a.name)}">${esc(a.name)}</span></label>`).join("")}
                </div>` : ""}
            </div>
            <button type="button" class="btn xs primary" id="v56-onb-save">${ico("save", 12)} ${esc(t("v56OnbSaveBtn", "Save Onboarding Rule"))}</button>
            <div style="display:flex;flex-direction:column;gap:6px">${onbCards}</div>
          </div>
        </div>
      `;
    } else if (_rmmSub === "ops25") {
      mainSectionHtml = `<div id="v25-ops-hub"></div>`;
    } else if (_rmmSub === "msp27") {
      mainSectionHtml = `<div id="v27-msp-hub"></div>`;
    } else if (_rmmSub === "groups") {
      const grpCards = _rmmGroupsCache.length
        ? _rmmGroupsCache.map((g) => `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;font-size:12px">
            <div>
              <strong>${esc(g.name)}</strong> <span class="v24-pill ok" style="font-size:10.5px;margin-left:4px">${Number(g.member_count || 0)} ${esc(t("v56RmmAssetsWord", "asset(s)"))}</span>
              ${g.os_filter ? `<span class="badge" style="font-size:10px;margin-left:4px">${esc(osLabel(g.os_filter))}</span>` : ""}
              ${g.site_filter ? `<span class="badge" style="font-size:10px;margin-left:4px">${esc(t("v75Site", "Site"))}: ${esc(g.site_filter)}</span>` : ""}
              ${Array.isArray(g.fim_paths) && g.fim_paths.length ? `<span class="badge" style="font-size:10px;margin-left:4px">FIM: ${g.fim_paths.length}</span>` : ""}
              ${g.description ? `<div class="hint" style="margin:2px 0 0">${esc(g.description)}</div>` : ""}
            </div>
            <div style="display:flex;gap:6px">
              <button type="button" class="btn xs" data-grp-fim="${esc(g.id)}" title="${esc(t("v78FimTip", "Hash critical config files (/etc/ssh/sshd_config, authorized_keys, hosts) and alert on changes"))}">${ico("shield", 11)} FIM</button>
              <button type="button" class="btn xs" data-grp-del="${esc(g.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v56RmmDelete", "Delete"))}</button>
            </div>
          </div>`).join("")
        : `<div class="hint" style="padding:10px;border:1px dashed var(--border);border-radius:8px">${esc(t("v56RmmNoGroups", "No asset groups created yet. Bundle Windows servers, Pi clusters, or sites below to run scripts & flows across multiple machines at once."))}</div>`;

      const schCards = _rmmSchedsCache.length
        ? _rmmSchedsCache.map((s) => {
            let patchSummary = "";
            if (s.run_type === "patch" && s.patch_policy) {
              const p = s.patch_policy;
              const winEx = [];
              if (p.win_exclude_service_packs) winEx.push(t("v56PatchExSP", "Exclude Service Packs"));
              if (p.win_exclude_feature_updates) winEx.push(t("v56PatchExFeat", "Exclude Feature Updates"));
              if (p.win_exclude_drivers) winEx.push(t("v56PatchExDrv", "Exclude Driver Updates"));
              if (p.win_exclude_firmware) winEx.push(t("v56PatchExFW", "Exclude Firmware / BIOS"));
              if (p.win_exclude_previews) winEx.push(t("v56PatchExPrev", "Exclude Preview / Optional"));
              if ((p.win_exclude_kbs || []).length) winEx.push(`− ${p.win_exclude_kbs.join(", ")}`);
              const linEx = [p.linux_mode === "security_only" ? t("v56PatchLinSec", "Security updates only") : t("v56PatchLinAll", "All non-blocked upgrades")];
              if (p.linux_exclude_kernel) linEx.push(t("v56PatchExKernel", "Exclude kernel packages"));
              if ((p.linux_exclude_packages || []).length) linEx.push(`− ${p.linux_exclude_packages.join(", ")}`);
              patchSummary = `<div class="hint" style="margin:2px 0 0;font-size:11px">${winEx.length ? `Windows: ${esc(winEx.join(" · "))}<br>` : ""}Linux: ${esc(linEx.join(" · "))}${p.rolling ? ` · <span class="badge" style="font-size:10px">${esc(t("v78RollingLbl", "Rolling (one at a time)"))}</span>` : ""}</div>`;
            }
            const tgt = s.target_type === "group" ? _rmmGroupsCache.find((g) => g.id === s.target_id)?.name : agents.find((a) => a.agent_id === s.target_id)?.hostname;
            return `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;font-size:12px">
            <div style="flex:1;min-width:220px">
              <span class="v24-pill ${s.enabled ? "ok" : ""}" style="font-size:10px;margin-right:6px">${esc(s.enabled ? t("v56RmmSchActive", "Active") : t("v56RmmSchPaused", "Paused"))}</span>
              <strong>${esc(s.name)}</strong> · <span class="badge" style="font-size:10px">${esc(runTypeLabel(s.run_type))}</span> → <strong>${esc(tgt || t("v90SchedGone", "The group or endpoint no longer exists."))}</strong> · ${esc(t("v56RmmEveryMin", "every {n} min").replace("{n}", String(Number(s.interval_min))))}
              ${s.enabled && s.next_run_ts ? `<div class="hint" style="margin:2px 0 0">${esc(t("v56RmmNextRun", "Next run"))}: ${esc(window.LanMapI18n?.formatTs?.(Number(s.next_run_ts) * 1000) || new Date(Number(s.next_run_ts) * 1000).toLocaleString())}</div>` : ""}
              ${patchSummary}
              ${s.last_run_at ? `<div class="hint" style="margin:2px 0 0">${esc(t("v56RmmLastRun", "Last run"))}: ${esc(window.LanMapI18n?.formatTs?.(s.last_run_at) || s.last_run_at)} — ${esc(lastRunText(s))}</div>` : ""}
            </div>
            <div style="display:flex;gap:6px">
              <button type="button" class="btn xs primary" data-sch-run="${esc(s.id)}">${ico("play", 11)} ${esc(t("v56RmmRunNowBtn", "Run Now"))}</button>
              <button type="button" class="btn xs" data-sch-pause="${esc(s.id)}">${esc(s.enabled ? t("v68PlPause", "Pause") : t("v90Resume", "Resume"))}</button>
              <button type="button" class="btn xs" data-sch-del="${esc(s.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v56RmmDelete", "Delete"))}</button>
            </div>
          </div>`;
          }).join("")
        : `<div class="hint" style="padding:10px;border:1px dashed var(--border);border-radius:8px">${esc(t("v56RmmNoScheds", "No scheduled script or flow runs yet."))}</div>`;

      mainSectionHtml = `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:14px;align-items:start">
          <div class="settings-card" style="margin:0;gap:10px">
            <h3 style="margin:0;display:inline-flex;align-items:center">${ico("layers", 15)} ${esc(t("v56RmmGrpTitle", "Asset Groups (Bundle Endpoints)"))}</h3>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px">
              <input id="v56-grp-name" type="text" placeholder="${esc(t("v56RmmGrpNamePh", "Group name (e.g. Pi Cluster)"))}" />
              <select id="v56-grp-cust">
                <option value="">${esc(t("v56MspAllCusts", "All Customers"))}</option>
                ${_rmmCustomersCache.map((c) => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join("")}
              </select>
              <select id="v56-grp-role">
                <option value="">${esc(t("v56OnbAnyRole", "Any Role"))}</option>
                <option value="server">${esc(t("v56RoleServer", "Server"))}</option>
                <option value="workstation">${esc(t("v56RoleWorkstation", "Workstation"))}</option>
              </select>
              <select id="v56-grp-os">
                <option value="">${esc(t("v56RmmAnyOs", "Any OS (manual pick)"))}</option>
                <option value="linux">Linux</option>
                <option value="windows">Windows</option>
                <option value="macos">macOS</option>
              </select>
              <input id="v56-grp-site" type="text" placeholder="${esc(t("v56RmmSiteOptPh", "Site filter (optional)"))}" />
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:6px;max-height:110px;overflow-y:auto">
              ${agents.filter((a) => !a.revoked).map((a) => `<label class="check-row" style="padding:4px 8px;border:1px solid var(--border);border-radius:6px;background:var(--panel2);font-size:11.5px"><input type="checkbox" class="v56-grp-ag-cb" value="${esc(a.agent_id)}" /> ${esc(a.hostname)}</label>`).join("")}
            </div>
            <button type="button" class="btn xs primary" id="v56-grp-save">${ico("save", 12)} ${esc(t("v56RmmSaveGrpBtn", "Create Asset Group"))}</button>
            <div style="display:flex;flex-direction:column;gap:6px">${grpCards}</div>
          </div>

          <div class="settings-card" style="margin:0;gap:10px">
            <h3 style="margin:0;display:inline-flex;align-items:center">${ico("clock", 15)} ${esc(t("v56RmmSchedTitle", "Scheduled Script & Flow Runs (Assets & Groups)"))}</h3>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px">
              <input id="v56-sch-name" type="text" placeholder="${esc(t("v56RmmSchedNamePh", "Schedule name"))}" />
              <select id="v56-sch-target">
                <optgroup label="${esc(t("v56RmmGrpTitle", "Asset Groups"))}">
                  ${_rmmGroupsCache.map((g) => `<option value="group:${esc(g.id)}">${esc(g.name)} (${g.member_count})</option>`).join("")}
                </optgroup>
                <optgroup label="${esc(t("v56RmmSubEndpoints", "Endpoints"))}">
                  ${agents.filter((a) => !a.revoked).map((a) => `<option value="agent:${esc(a.agent_id)}">${esc(a.hostname)}</option>`).join("")}
                </optgroup>
              </select>
              <select id="v56-sch-type">
                <option value="script">${esc(t("v56RmmRunScriptOpt", "Signed Script"))}</option>
                <option value="flow">${esc(t("v56RmmRunFlowOpt", "Automation Flow"))}</option>
                <option value="patch">${esc(t("v56RmmRunPatchOpt", "OS Update / Patch Policy"))}</option>
              </select>
              <select id="v56-sch-int">
                <option value="15">${esc(t("v56RmmInt15", "Every 15 min"))}</option>
                <option value="60">${esc(t("v56RmmInt60", "Hourly"))}</option>
                <option value="360">${esc(t("v56RmmInt360", "Every 6 hours"))}</option>
                <option value="1440" selected>${esc(t("v56RmmInt1440", "Daily"))}</option>
                <option value="10080">${esc(t("v56RmmInt10080", "Weekly"))}</option>
              </select>
              <label class="hint" style="display:inline-flex;align-items:center;gap:4px;margin:0" title="${esc(t("v56RmmFirstRunTitle", "Time of the first run, in your own time zone. Empty: one interval after saving."))}">${esc(t("v56RmmFirstRunLbl", "First run at"))} <input type="time" id="v56-sch-at" style="width:110px" /></label>
            </div>
            <div id="v56-sch-script-box" style="display:flex;flex-direction:column;gap:6px">
              <div style="display:flex;gap:6px">
                <select id="v56-sch-lib" style="flex:1">
                  <option value="">${esc(t("v56RmmSelectLib", "— Load Remediation Template —"))}</option>
                  ${scripts.map((s) => `<option value="${esc(s.id)}">[${esc(s.os)}] ${esc(s.name)}</option>`).join("")}
                </select>
                <select id="v56-sch-shell" style="width:130px">
                  <option value="bash">Bash</option>
                  <option value="powershell">PowerShell</option>
                </select>
              </div>
              <textarea id="v56-sch-script" rows="2" placeholder="uptime && df -h /" style="font-family:monospace;font-size:11.5px"></textarea>
            </div>
            <div id="v56-sch-flow-box" style="display:none">
              <select id="v56-sch-flow" style="width:100%">
                ${_rmmFlowsCache.map((fl) => `<option value="${esc(fl.id)}">${esc(fl.name || fl.id)}</option>`).join("") || `<option value="">${esc(t("v90NoFlows", "No saved flows"))}</option>`}
              </select>
            </div>
            <div id="v56-sch-patch-box" style="display:none;flex-direction:column;gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel);font-size:11.5px">
              <div style="font-weight:700">${esc(t("v56PatchWinHead", "Windows Update Exclusions"))}</div>
              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:5px">
                <label class="check-row"><input type="checkbox" id="v56-pp-sp" checked /> ${esc(t("v56PatchExSP", "Exclude Service Packs"))}</label>
                <label class="check-row"><input type="checkbox" id="v56-pp-feat" checked /> ${esc(t("v56PatchExFeat", "Exclude Feature Updates"))}</label>
                <label class="check-row"><input type="checkbox" id="v56-pp-drv" checked /> ${esc(t("v56PatchExDrv", "Exclude Driver Updates"))}</label>
                <label class="check-row"><input type="checkbox" id="v56-pp-fw" checked /> ${esc(t("v56PatchExFW", "Exclude Firmware / BIOS"))}</label>
                <label class="check-row"><input type="checkbox" id="v56-pp-prev" checked /> ${esc(t("v56PatchExPrev", "Exclude Preview / Optional"))}</label>
                <label class="check-row"><input type="checkbox" id="v56-pp-wrb" /> ${esc(t("v56PatchAutoReboot", "Auto-reboot if required"))}</label>
              </div>
              <input id="v56-pp-kbs" type="text" placeholder="${esc(t("v56PatchExKbsPh", "Exclude specific KBs (comma-separated, e.g. KB5044284, KB5039212)"))}" style="font-family:monospace;font-size:11px" />
              <div style="font-weight:700;margin-top:2px">${esc(t("v56PatchLinHead", "Linux Patch Settings (APT / RPM / APK / Zypper)"))}</div>
              <div class="hint" style="margin:0;font-size:11px">${esc(t("v56PatchLinSupport", "Supported: APT (Debian 11/12/13, Ubuntu 20.04/22.04/24.04 LTS, Raspberry Pi OS) · RPM/DNF/YUM (RHEL 8/9, Rocky, Alma, Fedora, CentOS Stream) · APK (Alpine 3.x) · Zypper (openSUSE/SLES)."))}</div>
              <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
                <select id="v56-pp-lmode" style="min-width:190px">
                  <option value="all">${esc(t("v56PatchLinAll", "All non-blocked upgrades"))}</option>
                  <option value="security_only">${esc(t("v56PatchLinSec", "Security updates only"))}</option>
                </select>
                <label class="check-row"><input type="checkbox" id="v56-pp-lkern" /> ${esc(t("v56PatchExKernel", "Exclude kernel packages"))}</label>
                <label class="check-row"><input type="checkbox" id="v56-pp-lrb" /> ${esc(t("v56PatchAutoReboot", "Auto-reboot if required"))}</label>
              </div>
              <input id="v56-pp-lpkgs" type="text" placeholder="${esc(t("v56PatchExPkgsPh", "Exclude specific Linux packages (comma-separated, e.g. docker-ce, nginx)"))}" style="font-family:monospace;font-size:11px" />
              <label class="check-row" style="margin-top:2px" title="${esc(t("v78RollingTip", "Run on one endpoint at a time and wait for it to check back in healthy before moving to the next."))}"><input type="checkbox" id="v56-pp-rolling" /> ${esc(t("v78RollingPolicyLbl", "Rolling execution (one endpoint at a time, wait for healthy check-in)"))}</label>
              <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:2px">
                <label class="check-row" style="margin:0"><input type="checkbox" id="v56-pp-wake" /> ${esc(t("v78WakeBeforePatchLbl", "Wake offline hosts (WoL) before patching"))}</label>
                <label style="display:inline-flex;align-items:center;gap:5px;font-size:11.5px;margin:0">
                  <span>${esc(t("v78AfterPatchLbl", "After patching:"))}</span>
                  <select id="v56-pp-after" style="font-size:11.5px;padding:2px 6px">
                    <option value="">${esc(t("v78AfterPatchKeep", "Keep awake"))}</option>
                    <option value="sleep">${esc(t("v78AfterPatchSleep", "Sleep"))}</option>
                    <option value="shutdown">${esc(t("v78AfterPatchShutdown", "Shut down"))}</option>
                  </select>
                </label>
              </div>
            </div>
            <button type="button" class="btn xs primary" id="v56-sch-save">${ico("save", 12)} ${esc(t("v56RmmSaveSchedBtn", "Save Schedule"))}</button>
            <div style="display:flex;flex-direction:column;gap:6px">${schCards}</div>
          </div>
        </div>
      `;
    } else {
      const curIdx = sel ? sortedAgents.findIndex((a) => a.agent_id === sel.agent_id) : -1;
      mainSectionHtml = selProbe ? probePageHtml(selProbe) : sel ? `
      <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v74-rmm-back">← ${esc(t("v74RmmBack", "All endpoints"))}</button>
        <button type="button" class="btn xs" data-rmm-step="-1" ${curIdx > 0 ? "" : "disabled"} title="${esc(t("v74RmmPrev", "Previous endpoint"))}">‹</button>
        <button type="button" class="btn xs" data-rmm-step="1" ${curIdx >= 0 && curIdx < sortedAgents.length - 1 ? "" : "disabled"} title="${esc(t("v74RmmNext", "Next endpoint"))}">›</button>
        ${curIdx >= 0 ? `<span class="hint" style="margin:0">${curIdx + 1} / ${sortedAgents.length}</span>` : ""}
        <div class="ep-jump">
          <input id="v75-rmm-jump" type="search" autocomplete="off" value="${esc(_rmmSearch)}" placeholder="${esc(t("v56RmmSearchPh", "Search hostname, IP, OS, site..."))}" aria-label="${esc(t("v75JumpLbl", "Find an endpoint"))}" />
          <div class="ep-jump-list" id="v75-rmm-jump-list" role="listbox" hidden></div>
        </div>
      </div>
      <div style="min-width:0">${detailHtml}</div>` : `
      <div style="display:flex;flex-direction:column;gap:10px">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <input id="v56-rmm-tab-search" type="search" value="${esc(_rmmSearch)}" placeholder="${esc(t("v56RmmSearchPh", "Search hostname, IP, OS, site..."))}" style="flex:1;min-width:220px;max-width:420px" />
          <div style="display:flex;gap:5px;flex-wrap:wrap">
            ${["all", "online", "offline", "updates", "alerts"].map((f) => `<button type="button" class="btn xs ${_rmmFilter === f ? "primary" : ""}" data-rmm-flt="${f}">${esc({ all: t("v56RmmFltAll", "All"), online: t("v56OnlineLbl", "Online"), offline: t("v56OfflineLbl", "Offline"), updates: t("v56RmmFltUpdates", "Updates"), alerts: t("v56RmmFltAlerts", "Alerts") }[f])}</button>`).join("")}
          </div>
          <div style="margin-left:auto">${colPicker}</div>
        </div>
        ${tableHtml}
      </div>`;
    }

    view.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:10px">
        <div style="display:flex;align-items:center;gap:10px">
          <h2 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 18)}${esc(t("v56RmmFleetTitle", "Z9 Control Center RMM — Managed Endpoints"))}</h2>
          <span class="v24-pill ${onlineCount > 0 ? "ok" : ""}" style="font-size:11px">${esc(t("v56RmmNOnline", "{n}/{total} online").replace("{n}", onlineCount).replace("{total}", agents.length))}</span>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v63-btn-replays">${ico("play", 12)} ${esc(t("v68LogBtn", "Session log & recordings"))}</button>
          <button type="button" class="btn xs" id="v63-btn-merge">${ico("link", 12)} ${esc(t("v63MergeEndpointsBtn", "Merge / Link Endpoints"))}</button>
          <a class="btn xs" href="/api/v56/rmm-agent/compliance.csv" download="lannoc-fleet-compliance.csv" style="text-decoration:none">${ico("download", 12)} ${esc(t("v56OpsCsvBtn", "Compliance CSV"))}</a>
          <button type="button" class="btn xs" id="v56-rmm-tab-ref">${ico("refresh", 12)} ${esc(t("v24RefreshBtn", "Refresh"))}</button>
          <button type="button" class="btn xs primary" id="v56-rmm-tab-enroll">${ico("settings", 12)} ${esc(t("v56RmmEnrollNew", "Agent Settings"))}</button>
        </div>
      </div>
      ${subTabsHtml}
      ${!sel && _rmmSub === "endpoints" ? `<div id="v78-rmm-autolink-slot"></div>` : ""}
      ${mainSectionHtml}
    `;

    view.querySelector("#v63-btn-replays")?.addEventListener("click", () => window.LanMapSessionLog?.open());
    view.querySelector("#v63-btn-merge")?.addEventListener("click", () => window.LanMapEndpointMerge?.open());

    // Phase 22.5: Suggested RMM <-> LAN Map auto-links banner
    const autoSlot = view.querySelector("#v78-rmm-autolink-slot");
    if (autoSlot && !window._lannocAutoLinkDismissed) {
      fetchJson("/api/v56/rmm-agent/topology-links", { headers: rmmHeaders() }).then((tl) => {
        const sugs = Array.isArray(tl?.suggestions) ? tl.suggestions : [];
        if (!sugs.length || !autoSlot.isConnected) return;
        autoSlot.innerHTML = `
          <div style="margin:0 0 10px;padding:8px 12px;border:1px solid rgba(56,189,248,0.35);border-radius:10px;background:rgba(56,189,248,0.07);font-size:12px">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
              <strong>${ico("link", 13)} ${esc(t("v78AutoLinkTitle", "Suggested LAN Map Links"))} (${sugs.length})</strong>
              <div style="display:flex;gap:6px">
                <button type="button" class="btn xs primary" id="v78-autolink-all">${esc(t("v78AutoLinkAllBtn", "Link All"))} (${sugs.length})</button>
                <button type="button" class="btn xs" id="v78-autolink-hide">✕</button>
              </div>
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:6px">
              ${sugs.slice(0, 8).map((s, i) => `<span style="display:inline-flex;align-items:center;gap:5px;padding:3px 7px;border:1px solid var(--border);border-radius:7px;background:var(--panel);font-size:11px">
                <strong>${esc(s.hostname)}</strong> → ${esc(s.node_label)} <span class="badge" style="font-size:9.5px">${esc(s.match_reason)}</span>
                <button type="button" class="btn xs v78-autolink-one" data-idx="${i}" style="padding:1px 6px;font-size:10px">${esc(t("v78AutoLinkOneBtn", "Link"))}</button>
              </span>`).join("")}
            </div>
          </div>`;
        autoSlot.querySelector("#v78-autolink-hide")?.addEventListener("click", () => { window._lannocAutoLinkDismissed = true; autoSlot.innerHTML = ""; });
        const doConfirm = async (items) => {
          try {
            const r = await fetchJson("/api/v56/rmm-agent/topology-links/confirm", {
              method: "POST", headers: rmmHeaders(),
              body: JSON.stringify({ links: items.map((s) => ({ agent_id: s.agent_id, node_id: s.node_id, node_label: s.node_label })) }),
            });
            showToast(t("v78AutoLinkDone", "Linked {n} RMM endpoint(s) to LAN Map").replace("{n}", String(r.confirmed || 0)), "ok");
            window.LanMapInspectorRmm?.forget();
            await reloadRmmPage();
          } catch (e) { showToast(e.message, "err"); }
        };
        autoSlot.querySelector("#v78-autolink-all")?.addEventListener("click", () => doConfirm(sugs));
        autoSlot.querySelectorAll(".v78-autolink-one").forEach((b) => b.addEventListener("click", () => doConfirm([sugs[Number(b.dataset.idx)]])));
      }).catch(() => {});
    }

    view.querySelectorAll("[data-rmm-sub]").forEach((b) => {
      b.addEventListener("click", () => {
        _rmmSub = b.getAttribute("data-rmm-sub") || "endpoints";
        if (_rmmSub === "endpoints") { _rmmSelId = ""; _rmmProbeId = ""; }
        renderRmmTabView(true);
      });
    });
    view.querySelector("#v56-rmm-cust-filter")?.addEventListener("change", (ev) => {
      _rmmCustFilter = ev.target.value || "";
      renderRmmTabView(true);
    });
    view.querySelector("#v56-rmm-ugrp-sel")?.addEventListener("change", (ev) => {
      _rmmActiveGroupId = ev.target.value || "ugrp_admins";
      try { localStorage.setItem("lanmap_rmm_ugrp_v1", _rmmActiveGroupId); } catch (_) {}
      renderRmmTabView(true);
    });

    const deleteWithQuestion = async (what, rows, id, key, english) => {
      const row = rows.find((x) => x.id === id);
      if (!(await uiConfirm(t(key, english).replace("{name}", row?.name || "")))) return;
      try {
        await fetchJson(`/api/v56/rmm-agent/${what}/delete`, { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ id }) });
      } catch (e) { showToast(e.message, "err"); }
      renderRmmTabView(false);
    };
    // Saves the stored row again with the switch turned; a schedule keeps its usual time.
    const pauseOrResume = async (what, rows, id) => {
      const row = rows.find((x) => x.id === id);
      if (!row) return;
      const startsScript = row.run_type === "script" && !row.enabled;
      if (startsScript && !(await ensureRmmStepUp(`${t("v56PermScript", "Script Runner")} (${row.name || ""})`, `/api/v56/rmm-agent/${what}/save`))) return;
      try {
        await fetchJson(`/api/v56/rmm-agent/${what}/save`, { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ ...row, enabled: !row.enabled }) });
      } catch (e) { showToast(e.message, "err"); }
      renderRmmTabView(false);
    };
    view.querySelectorAll("[data-sch-pause]").forEach((b) => b.addEventListener("click", () => pauseOrResume("schedules", _rmmSchedsCache, b.dataset.schPause)));
    view.querySelectorAll("[data-onb-pause]").forEach((b) => b.addEventListener("click", () => pauseOrResume("onboarding", _rmmOnboardingCache, b.dataset.onbPause)));

    if (_rmmSub === "deploy") {
      // Site: the shared site list (map, networks, RMM, probes) with "Create new…".
      window.LanMapSites?.mountPicker(view.querySelector("#v55-rmm-site"), "", null, [
        ..._rmmCustomersCache.flatMap((c) => c.sites || []),
        ..._rmmAgentsCache.map((a) => a.site),
      ]);
      view.querySelector("#v55-rmm-new-cust")?.addEventListener("click", async () => {
        const name = window.LanMapUI?.prompt
          ? await window.LanMapUI.prompt(t("v58RmmNewCustPrompt", "Enter Customer / Tenant name (e.g. Acme Corp):"), "", { title: t("v58RmmNewCustBtn", "Create Site / Tenant") })
          : prompt(t("v58RmmNewCustPrompt", "Enter Customer / Tenant name (e.g. Acme Corp):"));
        if (!name || !String(name).trim()) return;
        const siteStr = (view.querySelector("#v55-rmm-site")?.value || "").trim();
        try {
          await fetchJson("/api/v56/rmm-agent/customers/save", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ name: String(name).trim(), sites: siteStr, contact: "" }),
          });
          showToast(t("v56MspCustSavedToast", "Customer saved."));
          await reloadRmmPage();
        } catch (err) {
          window.LanMapUI?.toast?.(err.message || "Failed to create tenant", "err");
        }
      });
      view.querySelector("#v55-rmm-new-grp")?.addEventListener("click", async () => {
        const gname = window.LanMapUI?.prompt
          ? await window.LanMapUI.prompt(t("v58RmmNewGrpPrompt", "Enter Asset Group name (e.g. Windows Servers):"), "", { title: t("v58RmmNewGrpBtn", "Create Asset Group") })
          : prompt(t("v58RmmNewGrpPrompt", "Enter Asset Group name (e.g. Windows Servers):"));
        if (!gname || !String(gname).trim()) return;
        const custId = view.querySelector("#v55-rmm-cust")?.value || "";
        const osSel = view.querySelector("#v55-rmm-os")?.value || "";
        const roleFilter = osSel === "windows_server" ? "server" : "";
        try {
          await fetchJson("/api/v56/rmm-agent/groups/save", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ name: String(gname).trim(), customer_id: custId, role_filter: roleFilter, os_filter: "", site_filter: "" }),
          });
          showToast(t("v56RmmGrpSavedToast", "Asset group saved."));
          await reloadRmmPage();
        } catch (err) {
          window.LanMapUI?.toast?.(err.message || "Failed to create asset group", "err");
        }
      });
      view.querySelector("#v55-rmm-open-probes")?.addEventListener("click", () => {
        document.getElementById("tab-settings")?.click();
        setTimeout(() => {
          window._openSettingsCategory?.("discovery");
          setTimeout(() => document.getElementById("v54-remote-probes-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 120);
        }, 80);
      });
      view.querySelector("#v55-rmm-open-manual")?.addEventListener("click", () => {
        document.getElementById("v55-rmm-manual-modal")?.remove();
        const m = document.createElement("div");
        m.id = "v55-rmm-manual-modal";
        m.style.cssText = "position:fixed;inset:0;z-index:10040;background:rgba(2,6,23,.74);display:flex;align-items:center;justify-content:center;padding:16px";
        m.innerHTML = `
          <div class="modal-card" style="max-width:720px;width:100%;max-height:85vh;display:flex;flex-direction:column;overflow:hidden">
            <div class="modal-head">
              <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("fileText", 15)} ${esc(t("v56RmmGuideTitle", "RMM Agent Install & Security Manual"))}</h3>
              <button type="button" class="btn xs" id="v55-rmm-man-x">✕</button>
            </div>
            <div style="padding:14px 16px;overflow:auto;display:flex;flex-direction:column;gap:10px;font-size:12.5px;line-height:1.55">
              <div><strong>${esc(t("v74ManWinTitle", "1. Windows (Workstation & Server):"))}</strong> ${tFill("v74ManWinBodyT", "Run the generated 1-line PowerShell command in an elevated (Administrator) PowerShell window. The installer uses TLS 1.2 + {0} (works cleanly on Windows Server with IE Enhanced Security ON), registers the {1} Windows Service, and locks {2} ACLs to {3} & {4}.", "<code>-UseBasicParsing</code>", "<code>LANNOCAgent</code>", "<code>config.json</code>", "<code>SYSTEM</code>", "<code>Administrators</code>")}</div>
              <div><strong>${esc(t("v74ManLinuxTitle", "2. Linux (systemd) & macOS (launchd):"))}</strong> ${tFill("v74ManLinuxBodyT", "Run the generated {0} command on Debian/Ubuntu/RHEL/Rocky/Alma/Alpine (x86_64 & aarch64) or macOS 12+ (Apple Silicon & Intel).", "<code>curl | sudo bash</code>")}</div>
              <div><strong>${esc(t("v74ManOverTitle", "3. Overinstall & Intune / GPO Repair:"))}</strong> ${esc(t("v74ManOverBody", "Re-running a fresh 1-line installer safely stops and replaces an existing agent service (useful for self-healing pushes via Intune, GPO, or PDQ)."))}</div>
              <div><strong>${esc(t("v74ManTamperTitle", "4. Tamper Protection & Uninstall PIN:"))}</strong> ${tFill("v74ManTamperBodyT", "Configure a Windows Uninstall PIN in {0} to prevent standard users from removing the agent locally; remote {1} from Z9 Control Center always remains authorized.", `<em>${esc(t("v74ManTamperAgentSettings", "Agent Settings"))}</em>`, `<em>${esc(t("v74ManTamperDelUninst", "Delete & Uninstall"))}</em>`)}</div>
              <div><strong>${esc(t("v74ManZtTitle", "5. Zero-Trust Security:"))}</strong> ${esc(t("v74ManZtBody", "Outbound-only HTTPS heartbeats (zero open inbound ports), HMAC-SHA256 signed commands & updates, mandatory-by-default Remote Desktop user consent (Server-only opt-in override), and Step-Up PIN / Passkey / SSO confirmation for high-risk actions."))}</div>
            </div>
          </div>
        `;
        document.body.appendChild(m);
        m.onclick = (e) => { if (e.target === m) m.remove(); };
        m.querySelector("#v55-rmm-man-x")?.addEventListener("click", () => m.remove());
      });
      view.querySelector("#v55-rmm-copy-cmd")?.addEventListener("click", async () => {
        const txt = view.querySelector("#v55-rmm-cmd-out")?.textContent || "";
        if (!txt) return;
        if (window.LanMapCore?.copyText) {
          await window.LanMapCore.copyText(txt, t("copied", "Copied to clipboard"));
        } else {
          let ok = false;
          try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(txt); ok = true; } } catch (_) {}
          if (!ok) {
            try {
              const ta = document.createElement("textarea");
              ta.value = txt;
              ta.setAttribute("readonly", "");
              ta.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0";
              document.body.appendChild(ta);
              ta.select();
              ok = document.execCommand("copy");
              ta.remove();
            } catch (_) {}
          }
          window.LanMapUI?.toast?.(ok ? t("copied", "Copied to clipboard") : "Copy failed — press Ctrl+C", ok ? "ok" : "warn");
        }
      });
      const loadMassTokens = async () => {
        const box = view.querySelector("#v55-rmm-mass-list");
        if (!box) return;
        try {
          const r = await fetchJson("/api/v56/rmm-agent/enroll-tokens/list", { method: "POST", headers: rmmHeaders(), body: "{}" });
          const toks = r.tokens || [];
          box.style.display = toks.length ? "flex" : "none";
          box.innerHTML = toks.length ? `<strong style="font-size:12px">${esc(t("v74TokActiveTitle", "Active enrollment tokens"))}</strong>` + toks.map((k) => `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:6px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:11.5px">
              <span>…${esc(k.token_hint || "")} · ${k.multi_use ? "" : `<span class="badge" style="font-size:10px">${esc(t("v74TokSingle", "single-use"))}</span> `}${esc(k.label ? `${k.label} · ` : "")}${esc(k.customer_name || k.site || "")} · ${k.multi_use ? `${esc(t("v63TokUses", "{n} devices enrolled").replace("{n}", String(k.uses || 0)))} · ` : ""}${k.unlimited ? `<strong style="color:var(--warn,#f59e0b)">${esc(t("v68TokNoExpiry", "never expires (Autopilot / MDM)"))}</strong>` : esc((k.expires_in_sec || 0) < 3600 ? t("v74TokExpiresMin", "expires in {m} min").replace("{m}", String(Math.max(1, Math.round((k.expires_in_sec || 0) / 60)))) : t("v63TokExpiresIn", "expires in {h} h").replace("{h}", String(Math.round((k.expires_in_sec || 0) / 3600))))}</span>
              <button type="button" class="btn xs danger" data-revoke-tok="${esc(k.token_id)}">${esc(t("v63TokRevoke", "Revoke"))}</button>
            </div>`).join("") : "";
          box.querySelectorAll("[data-revoke-tok]").forEach((b) => b.addEventListener("click", async () => {
            try {
              await fetchJson("/api/v56/rmm-agent/enroll-tokens/revoke", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ token_id: b.dataset.revokeTok }) });
              window.LanMapUI?.toast?.(t("v63TokRevoked", "Token revoked: devices can no longer enroll with it."), "ok");
              loadMassTokens();
            } catch (err) { window.LanMapUI?.toast?.(err.message || String(err), "err"); }
          }));
        } catch (_) { box.style.display = "none"; }
      };
      loadMassTokens();
      const syncVddOption = () => {
        const os = view.querySelector("#v55-rmm-os")?.value || "";
        const w = view.querySelector("#v66-vdd-wrap");
        if (w) w.style.display = os === "windows" || os === "windows_server" ? "flex" : "none";
      };
      view.querySelector("#v55-rmm-os")?.addEventListener("change", syncVddOption);
      syncVddOption();
      view.querySelector("#v55-rmm-tok-mode")?.addEventListener("change", (ev) => {
        const w = view.querySelector("#v68-tok-unlimited-warn");
        if (w) w.style.display = ev.target.value === "unlimited" ? "block" : "none";
      });
      view.querySelector("#v55-rmm-gen-token")?.addEventListener("click", async () => {
        const osSel = view.querySelector("#v55-rmm-os")?.value || "linux";
        const custId = view.querySelector("#v55-rmm-cust")?.value || "";
        const grpId = view.querySelector("#v55-rmm-grp")?.value || "";
        const siteNote = (view.querySelector("#v55-rmm-site")?.value || "").trim();
        const stEl = view.querySelector("#v55-rmm-enroll-status");
        const box = view.querySelector("#v55-rmm-install-box");
        const out = view.querySelector("#v55-rmm-cmd-out");
        const expEl = view.querySelector("#v55-rmm-tok-exp");
        const tokMode = view.querySelector("#v55-rmm-tok-mode")?.value || "single";
        const unlimitedTok = tokMode === "unlimited";
        const massTtl = tokMode === "single" ? 0 : (unlimitedTok ? 604800 : Number(tokMode));
        if (unlimitedTok && !(await uiConfirm(t("v68TokUnlimitedConfirm", "Create an enrollment token that never expires? Use it only in an Autopilot / MDM profile and revoke it when the profile is retired.")))) return;
        if (stEl) stEl.textContent = t("v55RmmGenerating", "Generating single-use enrollment token...");
        try {
          const isWinServer = osSel === "windows_server";
          const deviceRole = isWinServer ? "server" : (osSel === "windows" ? "workstation" : "");
          const allowExec = Boolean(view.querySelector("#v55-rmm-allow-exec")?.checked);
          const res = await fetchJson("/api/v56/rmm-agent/enroll-token", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({
              site: siteNote || "",
              customer_id: custId,
              group_id: grpId,
              device_role: deviceRole,
              allow_remote_exec: allowExec,
              allow_unattended_rd: isWinServer,
              os_hint: osSel,
              ...(massTtl ? { multi_use: true, ttl_sec: massTtl } : {}),
              ...(unlimitedTok ? { unlimited: true } : {}),
            }),
          });
          const tok = res.enroll_token || res.token || "";
          const base = (window.location && window.location.origin) ? window.location.origin : "http://127.0.0.1:8080";
          const execParam = allowExec ? "&exec=1" : "";
          let cmd = "";
          let scriptUrl = "";
          if (osSel === "windows" || osSel === "windows_server") {
            const roleParam = isWinServer ? "&role=server" : "&role=workstation";
            const vddParam = view.querySelector("#v66-rmm-vdd")?.checked ? "&vdisplay=1" : "";
            scriptUrl = `${base}/api/v56/rmm-agent/install.ps1?token=${tok}${roleParam}${execParam}${vddParam}`;
            cmd = pinnedInstallCmd("windows", scriptUrl, res.tls_pin);
          } else if (osSel === "macos") {
            scriptUrl = `${base}/api/v56/rmm-agent/install-mac.sh?token=${tok}${execParam}`;
            cmd = pinnedInstallCmd("bash", scriptUrl, res.tls_pin);
          } else if (osSel === "linux_py") {
            scriptUrl = `${base}/api/v56/rmm-agent/install-py.sh?token=${tok}${execParam}`;
            cmd = pinnedInstallCmd("sh", scriptUrl, res.tls_pin);
          } else {
            scriptUrl = `${base}/api/v56/rmm-agent/install.sh?token=${tok}${execParam}`;
            cmd = pinnedInstallCmd("bash", scriptUrl, res.tls_pin);
          }
          const dlA = view.querySelector("#v78-rmm-dl-script");
          if (dlA) {
            if (res.multi_use && scriptUrl) {
              dlA.href = `${scriptUrl}&download=1`;
              dlA.style.display = "inline-flex";
            } else {
              dlA.style.display = "none";
            }
          }
          if (out) out.textContent = cmd;
          if (expEl) expEl.textContent = res.unlimited ? `(${t("v68TokNoExpiry", "never expires (Autopilot / MDM)")})` : (res.expires_in_sec ? `(${t("v74TokExpiresMin", "expires in {m} min").replace("{m}", String(Math.round(res.expires_in_sec / 60)))})` : "");
          const massNote = view.querySelector("#v55-rmm-mass-note");
          if (massNote) {
            massNote.style.display = res.multi_use ? "block" : "none";
            massNote.textContent = res.multi_use ? t("v63TokMassNote", "Reusable: every device that runs this command enrolls until the token expires. Revoke it below when you are done.") : "";
          }
          loadMassTokens();
          if (box) box.style.display = "flex";
          if (stEl) stEl.textContent = t("v55RmmTokenReady", "Installer ready — copy and run on the target endpoint.");
        } catch (err) {
          if (stEl) stEl.textContent = `Error: ${err.message || err}`;
          window.LanMapUI?.toast?.(err.message || "Failed to generate token", "err");
        }
      });
    } else if (_rmmSub === "logalerts") {
      view.querySelector("#v56-lg-src")?.addEventListener("change", (ev) => {
        const isFile = ev.target.value === "custom_file";
        const pEl = view.querySelector("#v56-lg-path");
        const lEl = view.querySelector("#v56-lg-log");
        const eEl = view.querySelector("#v56-lg-eid");
        if (pEl) pEl.style.display = isFile ? "block" : "none";
        if (lEl) lEl.style.display = isFile ? "none" : "block";
        if (eEl) eEl.style.display = isFile ? "none" : "block";
      });
      view.querySelector("#v56-lg-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/log-alerts/save", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({
              name: view.querySelector("#v56-lg-name")?.value || "",
              source_type: view.querySelector("#v56-lg-src")?.value || "windows_event",
              severity: view.querySelector("#v56-lg-sev")?.value || "warn",
              cooldown_min: Number(view.querySelector("#v56-lg-cd")?.value || 15),
              log_name: view.querySelector("#v56-lg-log")?.value || "",
              event_id: view.querySelector("#v56-lg-eid")?.value || "",
              log_path: view.querySelector("#v56-lg-path")?.value || "",
              pattern: view.querySelector("#v56-lg-pat")?.value || "",
              enabled: true,
            }),
          });
          showToast(t("v56LogAlrtSavedToast", "Log alert rule saved."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelectorAll("[data-lg-del]").forEach((b) => {
        b.addEventListener("click", async () => {
          deleteWithQuestion("log-alerts", _rmmLogAlertsCache, b.getAttribute("data-lg-del"), "v90DelQ", "Delete {name}?");
        });
      });
      view.querySelectorAll("[data-lg-scan]").forEach((b) => {
        b.addEventListener("click", async () => {
          try {
            const r = await fetchJson("/api/v56/rmm-agent/log-alerts/scan", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ rule_id: b.getAttribute("data-lg-scan") }) });
            showToast(t("v74LogScanSent", "Log scan sent to {n} endpoint(s).").replace("{n}", r.sent ?? 0));
            renderRmmTabView(false);
          } catch (e) { showToast(e.message, "err"); }
        });
      });
    }

    if (_rmmSub === "rbac") {
      view.querySelectorAll("[data-sg-save]").forEach((b) => b.addEventListener("click", async () => {
        const id = b.dataset.sgSave;
        const val = view.querySelector(`[data-sg-input="${CSS.escape(id)}"]`)?.value || "";
        try {
          await fetchJson("/api/v56/rmm-agent/user-groups/signin-map", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ id, signin_groups: val.split(",").map((x) => x.trim()).filter(Boolean) }) });
          showToast(t("v68SigninSaved", "Sign-in groups saved."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      }));
      view.querySelector("#v56-ug-save")?.addEventListener("click", async () => {
        const permissions = {};
        view.querySelectorAll(".v56-ug-perm").forEach((cb) => { permissions[cb.value] = !!cb.checked; });
        const picked = (cls) => [...view.querySelectorAll(cls)].filter((cb) => cb.checked).map((cb) => cb.value);
        try {
          await fetchJson("/api/v56/rmm-agent/user-groups/save", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({
              ...(_rmmRoleEditId ? { id: _rmmRoleEditId } : {}),
              name: view.querySelector("#v56-ug-name")?.value || "",
              description: view.querySelector("#v56-ug-desc")?.value || "",
              permissions,
              // Always sent: a missing list would mean "all customers" and silently widen an edited role.
              customer_ids: picked(".v74-ug-cust"),
              visible_tabs: picked(".v74-ug-tab"),
              sidebar_panels: picked(".v74-ug-panel"),
            }),
          });
          showToast(t("v56RbacSavedToast", "User group saved."));
          _rmmRoleEditId = "";
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelectorAll("[data-ugrp-edit]").forEach((b) => {
        b.addEventListener("click", () => { _rmmRoleEditId = _rmmRoleEditId === b.dataset.ugrpEdit ? "" : b.dataset.ugrpEdit; renderRmmTabView(true); view.scrollTop = 0; });
      });
      view.querySelector("#v74-ug-new")?.addEventListener("click", () => { _rmmRoleEditId = ""; renderRmmTabView(true); });
      view.querySelectorAll("[data-ugrp-del]").forEach((b) => {
        b.addEventListener("click", async () => {
          const ug = _rmmUserGroupsCache.find((g) => g.id === b.getAttribute("data-ugrp-del"));
          if (!(await uiConfirm(t("v74RoleDeleteQ", "Delete the role {name}? Users who only had this role lose RMM access.").replace("{name}", ug?.name || "")))) return;
          try {
            await fetchJson("/api/v56/rmm-agent/user-groups/delete", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ id: b.getAttribute("data-ugrp-del") }) });
            if (_rmmRoleEditId === b.getAttribute("data-ugrp-del")) _rmmRoleEditId = "";
          } catch (e) { showToast(e.message, "err"); }
          renderRmmTabView(false);
        });
      });
    }

    if (_rmmSub === "customers") {
      view.querySelector("#v56-cust-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/customers/save", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({
              name: view.querySelector("#v56-cust-name")?.value || "",
              sites: view.querySelector("#v56-cust-sites")?.value || "",
              contact: view.querySelector("#v56-cust-contact")?.value || "",
            }),
          });
          showToast(t("v56MspCustSavedToast", "Customer saved."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelectorAll("[data-cust-del]").forEach((b) => {
        b.addEventListener("click", async () => {
          deleteWithQuestion("customers", _rmmCustomersCache, b.getAttribute("data-cust-del"), "v90DelCustQ", "Delete the customer {name}? Its endpoints stay without a customer and its onboarding rules are paused.");
        });
      });
      view.querySelector("#v56-onb-type")?.addEventListener("change", (ev) => {
        const val = ev.target.value;
        const sb = view.querySelector("#v56-onb-script-box");
        const ab = view.querySelector("#v56-onb-apps-box");
        if (sb) sb.style.display = val === "script" ? "flex" : "none";
        if (ab) ab.style.display = val === "apps" ? "flex" : "none";
      });
      view.querySelector("#v56-onb-lib")?.addEventListener("change", (ev) => {
        const found = scripts.find((s) => s.id === ev.target.value);
        if (found) {
          const ta = view.querySelector("#v56-onb-script");
          const sh = view.querySelector("#v56-onb-shell");
          if (ta) ta.value = found.script || "";
          if (sh && found.shell) sh.value = found.shell;
        }
      });
      view.querySelector("#v56-onb-save")?.addEventListener("click", async () => {
        try {
          const runType = view.querySelector("#v56-onb-type")?.value || "script";
          const catIds = Array.from(view.querySelectorAll(".v56-onb-cat-cb:checked")).map((cb) => cb.value);
          if (runType === "script" && !(await ensureRmmStepUp(`${t("v56PermScript", "Script Runner")} (${view.querySelector("#v56-onb-name")?.value || ""})`, "/api/v56/rmm-agent/onboarding/save"))) return;
          await fetchJson("/api/v56/rmm-agent/onboarding/save", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({
              name: view.querySelector("#v56-onb-name")?.value || "",
              customer_id: view.querySelector("#v56-onb-cust")?.value || "",
              site_filter: view.querySelector("#v56-onb-site")?.value || "",
              role_filter: view.querySelector("#v56-onb-role")?.value || "",
              os_filter: view.querySelector("#v56-onb-os")?.value || "",
              run_type: runType,
              shell: view.querySelector("#v56-onb-shell")?.value || "powershell",
              script: view.querySelector("#v56-onb-script")?.value || "",
              pkg_manager: view.querySelector("#v56-onb-pkg-mgr")?.value || "winget",
              packages: view.querySelector("#v56-onb-pkgs")?.value || "",
              catalog_app_ids: catIds,
              enabled: true,
            }),
          });
          showToast(t("v56OnbSavedToast", "Onboarding automation saved."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelectorAll("[data-onb-del]").forEach((b) => {
        b.addEventListener("click", async () => {
          deleteWithQuestion("onboarding", _rmmOnboardingCache, b.getAttribute("data-onb-del"), "v90DelQ", "Delete {name}?");
        });
      });
    }

    if (_rmmSub === "ops25") {
      window.LanNocRmmHubs.ops.mount(view.querySelector("#v25-ops-hub"));
    }
    if (_rmmSub === "msp27") {
      window.LanNocRmmHubs.msp.mount(view.querySelector("#v27-msp-hub"));
    }
    if (sel) {
      const logHost = view.querySelector("#v2511-log-tailer");
      if (logHost) window.LanNocLogTailer.mount(logHost, sel);
      const admHost = view.querySelector("#v2512-admin-radar");
      if (admHost) window.LanNocAdminAccounts?.mount(admHost, sel);
      const regHost = view.querySelector("#v274-reg-editor");
      if (regHost) window.LanNocRegistry?.mount(regHost, sel);
      const secOpsHost = view.querySelector("#v282-sec-ops");
      if (secOpsHost) window.LanNocHostIsolation?.mount(secOpsHost, sel);
    }

    if (_rmmSub === "groups") {
      view.querySelector("#v56-grp-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/groups/save", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({
              name: view.querySelector("#v56-grp-name")?.value || "",
              customer_id: view.querySelector("#v56-grp-cust")?.value || "",
              role_filter: view.querySelector("#v56-grp-role")?.value || "",
              os_filter: view.querySelector("#v56-grp-os")?.value || "",
              site_filter: view.querySelector("#v56-grp-site")?.value || "",
              agent_ids: Array.from(view.querySelectorAll(".v56-grp-ag-cb:checked")).map((c) => c.value),
            }),
          });
          showToast(t("v56RmmGrpSavedToast", "Asset group saved."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelectorAll("[data-grp-fim]").forEach((b) => {
        b.addEventListener("click", () => {
          const gid = b.getAttribute("data-grp-fim") || "";
          const grp = _rmmGroupsCache.find((x) => x.id === gid);
          if (!grp) return;
          const curPaths = Array.isArray(grp.fim_paths) ? grp.fim_paths : [];
          const bg = document.createElement("div");
          bg.className = "modal-backdrop";
          bg.style.cssText = "position:fixed;inset:0;background:rgba(2,6,23,0.68);z-index:9999;display:flex;align-items:center;justify-content:center;padding:16px";
          bg.innerHTML = `<div style="background:var(--panel);border:1px solid var(--border);border-radius:12px;max-width:540px;width:100%;padding:16px;display:flex;flex-direction:column;gap:12px;box-shadow:0 20px 50px rgba(0,0,0,0.45)">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
              <strong>${ico("shield", 14)} ${esc(t("v78FimModalTitle", "File Integrity Monitor (FIM)"))} — ${esc(grp.name)}</strong>
              <button type="button" class="btn xs" id="v78-gfim-x">✕</button>
            </div>
            <p class="hint" style="margin:0;font-size:11.5px">${esc(t("v78FimGrpHint", "Endpoints in this Asset Group inherit these watched file paths unless they have their own per-device override."))}</p>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span><strong>${esc(t("v78FimPathsLbl", "Monitored files (one absolute path per line, max 20)"))}</strong></span>
              <textarea id="v78-gfim-paths" rows="6" placeholder="/etc/ssh/sshd_config&#10;/etc/hosts" style="font-family:monospace;font-size:11.5px;width:100%;box-sizing:border-box">${esc(curPaths.join("\n"))}</textarea>
            </label>
            <div style="display:flex;justify-content:flex-end;gap:8px">
              <button type="button" class="btn xs" id="v78-gfim-c">${esc(t("cancelBtn", "Cancel"))}</button>
              <button type="button" class="btn xs primary" id="v78-gfim-save">${ico("save", 12)} ${esc(t("v78FimSaveBtn", "Save Watchlist"))}</button>
            </div>
          </div>`;
          const closeM = () => bg.remove();
          bg.addEventListener("click", (e) => { if (e.target === bg) closeM(); });
          bg.querySelector("#v78-gfim-x")?.addEventListener("click", closeM);
          bg.querySelector("#v78-gfim-c")?.addEventListener("click", closeM);
          bg.querySelector("#v78-gfim-save")?.addEventListener("click", async () => {
            try {
              const paths = String(bg.querySelector("#v78-gfim-paths")?.value || "").split(/\r?\n/).map((s) => s.trim()).filter(Boolean).slice(0, 20);
              await fetchJson("/api/v56/rmm-agent/ops/fim-paths", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ group_id: gid, paths }) });
              closeM();
              showToast(t("v78FimSavedToast", "FIM watchlist saved."), "ok");
              renderRmmTabView(false);
            } catch (e) { showToast(e.message, "err"); }
          });
          document.body.appendChild(bg);
        });
      });
      view.querySelectorAll("[data-grp-del]").forEach((b) => {
        b.addEventListener("click", async () => {
          deleteWithQuestion("groups", _rmmGroupsCache, b.getAttribute("data-grp-del"), "v90DelGrpQ", "Delete the group {name}? Schedules aimed at it are paused.");
        });
      });
      view.querySelector("#v56-sch-type")?.addEventListener("change", (ev) => {
        const val = ev.target.value;
        const sb = view.querySelector("#v56-sch-script-box");
        const fb = view.querySelector("#v56-sch-flow-box");
        const pb = view.querySelector("#v56-sch-patch-box");
        if (sb) sb.style.display = val === "script" ? "flex" : "none";
        if (fb) fb.style.display = val === "flow" ? "block" : "none";
        if (pb) pb.style.display = val === "patch" ? "flex" : "none";
      });
      view.querySelector("#v56-sch-lib")?.addEventListener("change", (ev) => {
        const found = scripts.find((s) => s.id === ev.target.value);
        if (found) {
          const ta = view.querySelector("#v56-sch-script");
          const sh = view.querySelector("#v56-sch-shell");
          if (ta) ta.value = found.script || "";
          if (sh && found.shell) sh.value = found.shell;
        }
      });
      view.querySelector("#v56-sch-save")?.addEventListener("click", async () => {
        const rawTgt = String(view.querySelector("#v56-sch-target")?.value || "");
        const [ttype, tid] = rawTgt.split(":", 2);
        const runType = view.querySelector("#v56-sch-type")?.value || "script";
        const patchPolicy = runType === "patch" ? {
          win_exclude_service_packs: !!view.querySelector("#v56-pp-sp")?.checked,
          win_exclude_feature_updates: !!view.querySelector("#v56-pp-feat")?.checked,
          win_exclude_drivers: !!view.querySelector("#v56-pp-drv")?.checked,
          win_exclude_firmware: !!view.querySelector("#v56-pp-fw")?.checked,
          win_exclude_previews: !!view.querySelector("#v56-pp-prev")?.checked,
          win_exclude_kbs: String(view.querySelector("#v56-pp-kbs")?.value || ""),
          win_auto_reboot: !!view.querySelector("#v56-pp-wrb")?.checked,
          linux_mode: view.querySelector("#v56-pp-lmode")?.value || "all",
          linux_exclude_kernel: !!view.querySelector("#v56-pp-lkern")?.checked,
          linux_exclude_packages: String(view.querySelector("#v56-pp-lpkgs")?.value || ""),
          linux_auto_reboot: !!view.querySelector("#v56-pp-lrb")?.checked,
          rolling: !!view.querySelector("#v56-pp-rolling")?.checked,
          wake_before_patch: !!view.querySelector("#v56-pp-wake")?.checked,
          shutdown_after_patch: String(view.querySelector("#v56-pp-after")?.value || ""),
        } : null;
        const schLabel = `${t("v56PermScript", "Script Runner")} (${view.querySelector("#v56-sch-name")?.value || ""})`;
        if (runType === "script" && !(await ensureRmmStepUp(schLabel, "/api/v56/rmm-agent/schedules/save"))) return;
        try {
          await fetchJson("/api/v56/rmm-agent/schedules/save", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({
              name: view.querySelector("#v56-sch-name")?.value || "",
              target_type: ttype || "group",
              target_id: tid || "",
              run_type: runType,
              interval_min: Number(view.querySelector("#v56-sch-int")?.value || 1440),
              first_run_ts: (() => {
                const v = view.querySelector("#v56-sch-at")?.value || "";
                if (!/^\d{2}:\d{2}$/.test(v)) return 0;
                const d = new Date(); d.setHours(Number(v.slice(0, 2)), Number(v.slice(3)), 0, 0);
                if (d.getTime() <= Date.now()) d.setDate(d.getDate() + 1);
                return Math.floor(d.getTime() / 1000);
              })(),
              shell: view.querySelector("#v56-sch-shell")?.value || "bash",
              script: view.querySelector("#v56-sch-script")?.value || "",
              flow_id: view.querySelector("#v56-sch-flow")?.value || "",
              patch_policy: patchPolicy,
              enabled: true,
            }),
          });
          showToast(t("v56RmmSchedSavedToast", "Scheduled RMM run saved."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelectorAll("[data-sch-run]").forEach((b) => {
        b.addEventListener("click", async () => {
          const sch = (_rmmSchedsCache || []).find((s) => s.id === b.getAttribute("data-sch-run"));
          if (sch?.run_type === "script" && !(await ensureRmmStepUp(`${t("v56PermScript", "Script Runner")} (${sch.name || ""})`, "/api/v56/rmm-agent/schedules/run-now"))) return;
          try {
            const res = await fetchJson("/api/v56/rmm-agent/schedules/run-now", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ id: b.getAttribute("data-sch-run") }) });
            showToast(window.LanMapCore.serverText(res.summary_key, res.summary || t("v56RmmExecuted", "Started"), res.summary_params));
          } catch (e) { showToast(e.message, "err"); }
          renderRmmTabView(false);
        });
      });
      view.querySelectorAll("[data-sch-del]").forEach((b) => {
        b.addEventListener("click", async () => {
          deleteWithQuestion("schedules", _rmmSchedsCache, b.getAttribute("data-sch-del"), "v90DelQ", "Delete {name}?");
        });
      });
    }

    view.querySelector("#v77-pm-info-btn")?.addEventListener("click", () => {
      const pmKnown = Array.isArray(sel?.package_managers);
      const pmList = pmKnown ? sel.package_managers : [];
      const bg = document.createElement("div");
      bg.className = "modal-backdrop";
      bg.style.cssText = "position:fixed;inset:0;background:rgba(2,6,23,0.68);z-index:9999;display:flex;align-items:center;justify-content:center;padding:16px";
      bg.innerHTML = `<div style="background:var(--panel);border:1px solid var(--border);border-radius:12px;max-width:520px;width:100%;padding:16px;display:flex;flex-direction:column;gap:10px;box-shadow:0 20px 50px rgba(0,0,0,0.45)">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
          <strong style="font-size:14px;display:inline-flex;align-items:center;gap:6px">${ico("info", 15)} ${esc(t("v77PmSupportTitle", "Supported Package Managers"))}</strong>
          <button type="button" class="btn xs" id="v77-pm-close">✕</button>
        </div>
        ${pmKnown ? `<div style="font-size:12px;padding:8px 10px;border-radius:8px;border:1px solid var(--border);background:var(--panel2)">
          <strong>${esc(t("v77PmDetectedLbl", "Detected on this endpoint"))}:</strong>
          ${pmList.length ? pmList.map((p) => `<span class="badge" style="margin-left:4px">${esc(p)}</span>`).join("") : `<span style="color:var(--warn,#f59e0b);margin-left:4px">${esc(t("v77PmNoneDetected", "None — patch management is not available"))}</span>`}
        </div>` : ""}
        <div style="display:flex;flex-direction:column;gap:8px;font-size:12px;line-height:1.45">
          <div><strong>Linux</strong>: <code>apt</code> / <code>dpkg</code> (Debian, Ubuntu, Raspberry Pi OS), <code>dnf</code> / <code>yum</code> / <code>rpm</code> (Fedora, RHEL, Rocky, Alma, CentOS), <code>zypper</code> (openSUSE / SLES), <code>apk</code> (Alpine), <code>pacman</code> (Arch, Manjaro, SteamOS), <code>flatpak</code>, <code>snap</code></div>
          <div><strong>Windows</strong>: Windows Update (WUA), <code>winget</code> &amp; Chocolatey (<code>choco</code>)</div>
          <div><strong>macOS</strong>: <code>softwareupdate</code> &amp; Homebrew (<code>brew</code>)</div>
        </div>
        <p class="hint" style="margin:0;font-size:11px">${esc(t("v77PmSupportHint", "If a Linux device uses an unsupported or read-only embedded distribution without any of the package managers above, patch management is automatically disabled for that endpoint."))}</p>
      </div>`;
      const close = () => bg.remove();
      bg.addEventListener("click", (e) => { if (e.target === bg) close(); });
      bg.querySelector("#v77-pm-close")?.addEventListener("click", close);
      document.body.appendChild(bg);
    });

    view.querySelector("#v78-warranty-recheck")?.addEventListener("click", async () => {
      if (!sel) return;
      const btn = view.querySelector("#v78-warranty-recheck");
      if (btn) btn.disabled = true;
      try {
        const r = await fetchJson("/api/v60/warranties/lookup", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            device_id: sel.agent_id,
            hostname: sel.hostname || sel.agent_id,
            vendor: "auto",
            manufacturer: sel.manufacturer || "",
            serial: sel.serial_number || sel.serial || "",
          }),
        });
        showToast(r.item?.warranty_end ? `${t("v77Warranty", "Warranty")}: ${r.item.warranty_end}` : (r.note_key
          ? t(r.note_key, r.api_note).replace(/\{(\w+)\}/g, (m, k) => (r.note_params && k in r.note_params ? String(r.note_params[k]) : m))
          : t("v78WarrantyRechecked", "Warranty status refreshed")));
        renderRmmTabView(false);
      } catch (e) {
        showToast(e.message, "err");
        if (btn) btn.disabled = false;
      }
    });

    view.querySelector("#v77-warranty-settings-link")?.addEventListener("click", (e) => {
      e.preventDefault();
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        window._openSettingsCategory?.("rmm");
        const jump = (tries) => {
          const card = document.getElementById("settings-v60-warranty-card");
          if (card && card.offsetParent !== null) {
            card.scrollIntoView({ behavior: "smooth", block: "center" });
            card.style.transition = "box-shadow 0.25s ease, outline 0.25s ease";
            card.style.outline = "2px solid var(--accent, #0ea5e9)";
            card.style.boxShadow = "0 0 0 6px rgba(14,165,233,0.22)";
            setTimeout(() => { card.style.outline = ""; card.style.boxShadow = ""; }, 1800);
          } else if (tries > 0) {
            setTimeout(() => jump(tries - 1), 150);
          }
        };
        jump(12);
      }, 120);
    });

    view.querySelector("#v56-rmm-tab-ref")?.addEventListener("click", () => renderRmmTabView(false));
    view.querySelector("#v56-rmm-tab-enroll")?.addEventListener("click", () => {
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        window._openSettingsCategory?.("rmm");
        const jump = (tries) => {
          const card = document.getElementById("settings-v56-rmm-agent-card");
          if (card && card.offsetParent !== null) {
            card.scrollIntoView({ behavior: "smooth", block: "center" });
            card.style.transition = "box-shadow 0.25s ease, outline 0.25s ease";
            card.style.outline = "2px solid var(--accent, #0ea5e9)";
            card.style.boxShadow = "0 0 0 6px rgba(14,165,233,0.22)";
            setTimeout(() => { card.style.outline = ""; card.style.boxShadow = ""; }, 1800);
          } else if (tries > 0) {
            setTimeout(() => jump(tries - 1), 120);
          }
        };
        setTimeout(() => jump(10), 140);
      }, 120);
    });
    view.querySelector("#v56-rmm-tab-search")?.addEventListener("input", (ev) => {
      _rmmSearch = ev.target.value;
      renderRmmTabView(true);
      const inp = view.querySelector("#v56-rmm-tab-search");
      if (inp) { inp.focus(); inp.setSelectionRange(_rmmSearch.length, _rmmSearch.length); }
    });
    view.querySelectorAll("[data-rmm-flt]").forEach((b) => {
      b.addEventListener("click", () => { _rmmFilter = b.getAttribute("data-rmm-flt") || "all"; renderRmmTabView(true); });
    });
    view.querySelectorAll(".v78-bulk-cell").forEach((td) => {
      td.addEventListener("click", (e) => e.stopPropagation());
    });
    view.querySelectorAll(".v78-bulk-cb").forEach((cb) => {
      cb.addEventListener("change", () => {
        const id = cb.value;
        if (cb.checked) _rmmBulkSel.add(id);
        else _rmmBulkSel.delete(id);
        renderRmmTabView(true);
      });
    });
    view.querySelector("#v78-bulk-all")?.addEventListener("change", (ev) => {
      if (ev.target.checked) validVisibleIds.forEach((id) => _rmmBulkSel.add(id));
      else validVisibleIds.forEach((id) => _rmmBulkSel.delete(id));
      renderRmmTabView(true);
    });
    view.querySelector("#v78-bulk-clear")?.addEventListener("click", () => {
      _rmmBulkSel.clear();
      renderRmmTabView(true);
    });
    view.querySelector("#v78-bulk-rolling")?.addEventListener("change", (ev) => {
      _rmmBulkRolling = Boolean(ev.target.checked);
    });
    view.querySelectorAll("[data-roll-hide]").forEach((b) => b.addEventListener("click", () => {
      try {
        const ids = JSON.parse(localStorage.getItem("lannoc_roll_hidden_v1") || "[]");
        localStorage.setItem("lannoc_roll_hidden_v1", JSON.stringify([...ids, b.dataset.rollHide].slice(-40)));
      } catch (_) {}
      renderRmmTabView(true);
    }));
    view.querySelectorAll(".v78-roll-abort").forEach((b) => {
      b.addEventListener("click", async () => {
        const rid = b.getAttribute("data-roll-id") || "";
        try {
          await fetchJson("/api/v56/rmm-agent/rolling-runs/abort", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ run_id: rid }) });
          showToast(t("v78RollingAborted", "Rolling run aborted."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
    });

    const runBulk = async (action, extra = {}, needStepUp = false) => {
      const ids = Array.from(_rmmBulkSel);
      if (!ids.length) return;
      if (needStepUp) {
        const ok = await ensureRmmStepUp(`${action === "reboot" ? t("v68RebootBtn", "Restart") : t("v78BulkScript", "Run Script")} (${ids.length})`, action === "reboot" ? "" : "/api/v56/rmm-agent/bulk-action");
        if (!ok) return;
      }
      try {
        const r = await window.LanMapCore.sendUnlessLocked((more) => window.LanMapCore.postJson("/api/v56/rmm-agent/bulk-action", { action, agent_ids: ids, rolling: _rmmBulkRolling, ...extra, ...more }, rmmHeaders()));
        if (!r) return;
        showToast(r.rolling
          ? t("v78RollingStarted", "Rolling run started across {n} endpoint(s).").replace("{n}", String(r.count || 0))
          : t("v78BulkDone", "Bulk action dispatched to {n} endpoint(s).").replace("{n}", String(r.count || 0)));
        const why = (r.skipped || [])[0];
        if (why) showToast(`${t("v90SchedSent", "Sent to {n} endpoint(s), skipped {s}").replace("{n}", String(r.count || 0)).replace("{s}", String(r.skipped.length))}: ${why.error_key ? t(why.error_key, why.reason) : why.reason}`, "err");
        _rmmBulkSel.clear();
        renderRmmTabView(false);
      } catch (e) { showToast(e.message, "err"); }
    };

    view.querySelector("#v78-bulk-updates")?.addEventListener("click", () => runBulk("updates"));
    view.querySelector("#v78-bulk-forceupd")?.addEventListener("click", () => runBulk("force_update"));
    view.querySelector("#v78-bulk-reboot")?.addEventListener("click", async () => {
      const ok = await uiConfirm(t("v78BulkRebootQ", "Restart {n} selected endpoint(s)?").replace("{n}", String(_rmmBulkSel.size)));
      if (ok) runBulk("reboot", {}, true);
    });
    view.querySelector("#v78-bulk-script")?.addEventListener("click", () => {
      const bg = document.createElement("div");
      bg.className = "modal-backdrop";
      bg.style.cssText = "position:fixed;inset:0;background:rgba(2,6,23,0.68);z-index:9999;display:flex;align-items:center;justify-content:center;padding:16px";
      bg.innerHTML = `<div style="background:var(--panel);border:1px solid var(--border);border-radius:12px;max-width:520px;width:100%;padding:16px;display:flex;flex-direction:column;gap:10px;box-shadow:0 20px 50px rgba(0,0,0,0.45)">
        <div style="display:flex;align-items:center;justify-content:space-between"><strong>${esc(t("v78BulkScript", "Run Script"))} (${_rmmBulkSel.size})</strong><button type="button" class="btn xs" id="v78-bs-x">✕</button></div>
        <select id="v78-bs-sh"><option value="bash">Bash (Linux / macOS)</option><option value="powershell">PowerShell (Windows)</option></select>
        <textarea id="v78-bs-code" rows="6" placeholder="${esc(t("v78BulkScriptPh", "Enter script commands to run on selected endpoints..."))}" style="font-family:monospace;font-size:12px"></textarea>
        <div style="display:flex;justify-content:flex-end;gap:8px"><button type="button" class="btn xs" id="v78-bs-c">${esc(t("cancelBtn", "Cancel"))}</button><button type="button" class="btn xs primary" id="v78-bs-go">${ico("play", 11)} ${esc(t("v78BulkRunBtn", "Run"))}</button></div>
      </div>`;
      const close = () => bg.remove();
      bg.addEventListener("click", (e) => { if (e.target === bg) close(); });
      bg.querySelector("#v78-bs-x")?.addEventListener("click", close);
      bg.querySelector("#v78-bs-c")?.addEventListener("click", close);
      bg.querySelector("#v78-bs-go")?.addEventListener("click", () => {
        const scr = String(bg.querySelector("#v78-bs-code")?.value || "").trim();
        const sh = String(bg.querySelector("#v78-bs-sh")?.value || "bash");
        if (!scr) return;
        close();
        runBulk("script", { script: scr, shell: sh, script_name: "[Bulk Script]" }, true);
      });
      document.body.appendChild(bg);
    });
    view.querySelector("#v78-bulk-assign")?.addEventListener("click", () => {
      const bg = document.createElement("div");
      bg.className = "modal-backdrop";
      bg.style.cssText = "position:fixed;inset:0;background:rgba(2,6,23,0.68);z-index:9999;display:flex;align-items:center;justify-content:center;padding:16px";
      bg.innerHTML = `<div style="background:var(--panel);border:1px solid var(--border);border-radius:12px;max-width:440px;width:100%;padding:16px;display:flex;flex-direction:column;gap:10px;box-shadow:0 20px 50px rgba(0,0,0,0.45)">
        <div style="display:flex;align-items:center;justify-content:space-between"><strong>${esc(t("v78BulkAssign", "Assign Customer / Site"))} (${_rmmBulkSel.size})</strong><button type="button" class="btn xs" id="v78-ba-x">✕</button></div>
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(t("v75Customer", "Customer"))}</span><select id="v78-ba-cust">${custOptions("", "")}</select></label>
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(t("v75Site", "Site"))}</span><input id="v78-ba-site" type="text" placeholder="${esc(t("v78BulkSitePh", "Site name (e.g. HQ, Office)"))}" /></label>
        <div style="display:flex;justify-content:flex-end;gap:8px"><button type="button" class="btn xs" id="v78-ba-c">${esc(t("cancelBtn", "Cancel"))}</button><button type="button" class="btn xs primary" id="v78-ba-go">${ico("save", 11)} ${esc(t("v78BulkApplyBtn", "Apply"))}</button></div>
      </div>`;
      const close = () => bg.remove();
      bg.addEventListener("click", (e) => { if (e.target === bg) close(); });
      bg.querySelector("#v78-ba-x")?.addEventListener("click", close);
      bg.querySelector("#v78-ba-c")?.addEventListener("click", close);
      bg.querySelector("#v78-ba-go")?.addEventListener("click", () => {
        const selEl = bg.querySelector("#v78-ba-cust");
        const cid = selEl?.value || "";
        const cname = cid ? (selEl?.options[selEl.selectedIndex]?.textContent || "") : "";
        const site = String(bg.querySelector("#v78-ba-site")?.value || "").trim();
        close();
        runBulk("assign_location", { customer_id: cid, customer_name: cname, site });
      });
      document.body.appendChild(bg);
    });

    view.querySelectorAll(".v74-rmm-table tbody tr[data-aid]").forEach((r) => {
      r.addEventListener("click", () => { _rmmProbeId = ""; _rmmSelId = r.getAttribute("data-aid") || ""; renderRmmTabView(true); view.scrollTop = 0; });
    });
    view.querySelectorAll("[data-rmm-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const k = th.getAttribute("data-rmm-sort");
        _rmmSort = _rmmSort.key === k ? { key: k, dir: -_rmmSort.dir } : { key: k, dir: k === "hostname" || k === "os" || k === "site" || k === "cust" || k === "ip" ? 1 : -1 };
        renderRmmTabView(true);
      });
    });
    view.querySelector("#v74-rmm-back")?.addEventListener("click", () => { _rmmSelId = ""; renderRmmTabView(true); });
    view.querySelectorAll(".v74-rmm-table tbody tr[data-pid]").forEach((r) => {
      r.addEventListener("click", () => { _rmmSelId = ""; _rmmProbeId = r.getAttribute("data-pid") || ""; renderRmmTabView(true); view.scrollTop = 0; });
    });
    if (selProbe) {
      view.querySelector("#v76-probe-back")?.addEventListener("click", () => { _rmmProbeId = ""; renderRmmTabView(true); });
      window.LanMapSites?.mountPicker(view.querySelector("#v76-probe-site"), selProbe.siteName || "", null, [
        ..._rmmCustomersCache.flatMap((c) => c.sites || []),
        ..._rmmAgentsCache.map((a) => a.site),
      ]);
      view.querySelector("#v76-probe-save")?.addEventListener("click", async () => {
        try {
          const res = await fetchJson("/api/v52/probe/update", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ probeId: selProbe.id, customerId: String(view.querySelector("#v76-probe-cust")?.value || ""), siteName: String(view.querySelector("#v76-probe-site")?.value || "").trim(), notes: String(view.querySelector("#v76-probe-notes")?.value || "") }),
          });
          const cached = _rmmProbesCache.find((x) => x.id === selProbe.id);
          if (cached && res) { cached.siteName = res.siteName || ""; cached.notes = res.notes || ""; cached.customerId = res.customerId || ""; }
          showToast(t("v76ProbeSaved", "Probe saved."));
          renderRmmTabView(true);
        } catch (e) { showToast(e.message, "err"); }
      });
    }
    view.querySelector("#v74-rmm-cols-btn")?.addEventListener("click", (ev) => { ev.stopPropagation(); _rmmColsOpen = !_rmmColsOpen; renderRmmTabView(true); });
    view.querySelector("#v74-rmm-cols-pop")?.addEventListener("click", (ev) => ev.stopPropagation());
    const saveCols = () => { try { localStorage.setItem(RMM_COLS_KEY, JSON.stringify(_rmmCols)); } catch (_) {} renderRmmTabView(true); };
    view.querySelectorAll("[data-rmm-col]").forEach((cb) => cb.addEventListener("change", () => {
      const k = cb.getAttribute("data-rmm-col");
      _rmmCols = cb.checked ? [..._rmmCols.filter((x) => x !== k), k] : _rmmCols.filter((x) => x !== k);
      saveCols();
    }));
    view.querySelector("#v74-rmm-cols-reset")?.addEventListener("click", () => { _rmmCols = RMM_COLS_DEFAULT.slice(); saveCols(); });
    if (_rmmColsOpen) {
      const closeCols = (ev) => {
        if (ev.target.closest?.("#v74-rmm-cols-pop, #v74-rmm-cols-btn")) return;
        document.removeEventListener("click", closeCols, true);
        if (_rmmColsOpen) { _rmmColsOpen = false; renderRmmTabView(true); }
      };
      document.addEventListener("click", closeCols, true);
    }
    // Endpoint page: search box next to ‹ ›. Shares the list page's search; picking a match opens it.
    const jumpInp = view.querySelector("#v75-rmm-jump");
    const jumpList = view.querySelector("#v75-rmm-jump-list");
    if (jumpInp && jumpList) {
      let hits = [];
      let act = 0;
      const openAgent = (id) => { _rmmSelId = id; renderRmmTabView(true); view.scrollTop = 0; };
      const draw = () => {
        const q = jumpInp.value.trim().toLowerCase();
        hits = q ? agents.filter((a) => `${a.hostname || ""} ${a.ip || ""} ${a.os || ""} ${a.os_version || ""} ${a.customer_name || ""} ${a.site || ""} ${a.device_role || ""} ${a.model || ""} ${a.agent_id || ""}`.toLowerCase().includes(q)).slice(0, 8) : [];
        act = Math.min(act, Math.max(0, hits.length - 1));
        jumpList.innerHTML = q ? (hits.length ? hits.map((a, i) => `<button type="button" role="option" class="ep-jump-item${i === act ? " act" : ""}" data-jump="${esc(a.agent_id)}" aria-selected="${i === act}">
            <span class="ep-jump-dot ${a.online ? "on" : ""}"></span><strong>${esc(a.hostname || a.agent_id)}</strong>
            <span class="ep-jump-sub">${esc([a.os_version || a.os, a.ip || a.source_ip, a.customer_name || a.site].filter(Boolean).join(" · "))}</span>
          </button>`).join("") : `<div class="ep-jump-none">${esc(t("v75JumpNone", "No endpoints match."))}</div>`) : "";
        jumpList.hidden = !q;
        jumpList.querySelectorAll("[data-jump]").forEach((b) => b.addEventListener("mousedown", (ev) => { ev.preventDefault(); openAgent(b.dataset.jump); }));
      };
      jumpInp.addEventListener("input", () => { _rmmSearch = jumpInp.value; act = 0; draw(); });
      jumpInp.addEventListener("focus", () => { if (jumpInp.value.trim()) draw(); });
      jumpInp.addEventListener("blur", () => { jumpList.hidden = true; });
      jumpInp.addEventListener("keydown", (ev) => {
        if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
          if (!hits.length) return;
          ev.preventDefault();
          act = (act + (ev.key === "ArrowDown" ? 1 : hits.length - 1)) % hits.length;
          draw();
        } else if (ev.key === "Enter") {
          ev.preventDefault();
          if (hits[act]) openAgent(hits[act].agent_id);
        } else if (ev.key === "Escape") {
          ev.preventDefault();
          ev.stopPropagation();
          jumpInp.value = "";
          _rmmSearch = "";
          renderRmmTabView(true);
        }
      });
    }

    view.querySelectorAll("[data-rmm-step]").forEach((b) => {
      b.addEventListener("click", () => {
        const i = sortedAgents.findIndex((a) => a.agent_id === _rmmSelId) + Number(b.getAttribute("data-rmm-step"));
        if (sortedAgents[i]) { _rmmSelId = sortedAgents[i].agent_id; renderRmmTabView(true); view.scrollTop = 0; }
      });
    });

    if (sel) {
      view.querySelector("#v56-rmm-d-lib")?.addEventListener("change", (ev) => {
        const found = scripts.find((s) => s.id === ev.target.value);
        if (found) {
          const ta = view.querySelector("#v56-rmm-d-script");
          const sh = view.querySelector("#v56-rmm-d-shell");
          if (ta) ta.value = found.script || "";
          if (sh && found.shell) sh.value = found.shell;
        }
      });
      view.querySelector("#v56-rmm-rd-btn")?.addEventListener("click", () => openWindowsRemoteDesktop(sel));
    view.querySelector("#v56-rmm-pty-btn")?.addEventListener("click", () => openLinuxPtyTerminal(sel));
    view.querySelector("#v69-rmm-fm-btn")?.addEventListener("click", () => openRemoteFileManager(sel));
    const jumpToMapNode = (ev) => {
      ev?.preventDefault?.();
      const nid = ev?.currentTarget?.dataset?.mapNid || mapNodeForAgent(sel)?.id;
      if (nid) window.LanMapApp?.inspectNode?.(nid);
    };
    view.querySelector("#v79-rmm-show-map")?.addEventListener("click", jumpToMapNode);
    view.querySelector("#v79-rmm-map-link")?.addEventListener("click", jumpToMapNode);
      view.querySelector("#v56-rmm-rd-consent")?.addEventListener("change", async (ev) => {
        try {
          await fetchJson("/api/v56/rmm-agent/rd/consent", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, require_consent: !!ev.target.checked }),
          });
          showToast(ev.target.checked ? t("v56RdConsentOnToast", "User consent required for Remote Desktop.") : t("v56RdConsentOffToast", "Unattended Server Remote Desktop enabled (Step-Up PIN still required)."));
          renderRmmTabView(false);
        } catch (e) {
          ev.target.checked = true;
          showToast(e.message, "err");
        }
      });
      view.querySelector("#v64-ai-relies-link")?.addEventListener("click", () => {
        document.getElementById("tab-settings")?.click();
        setTimeout(() => window._openSettingsCategory?.("ai"), 80);
      });
      view.querySelector("#v64-ai-draft-btn")?.addEventListener("click", async () => {
        const pr = view.querySelector("#v64-ai-prompt")?.value?.trim() || "";
        const outEl = view.querySelector("#v64-ai-out");
        if (!pr) { showToast(t("v64AiScriptPh", "Describe a script to draft"), "warn"); return; }
        if (outEl) outEl.textContent = t("v64AiDrafting", "Drafting a script with the AI…");
        try {
          const r = await fetchJson("/api/v63/rmm/ai-script", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ prompt: pr, os: sel.os || "linux", mode: "draft", lang: window.LanMapI18n?.getLang?.() || "en" }),
          });
          const scrEl = view.querySelector("#v56-rmm-d-script");
          if (scrEl && r.script) scrEl.value = r.script;
          // The draft is written for this endpoint's shell (PowerShell on Windows, bash elsewhere).
          const shSel = view.querySelector("#v56-rmm-d-shell");
          if (shSel && r.shell && [...shSel.options].some((o) => o.value === r.shell)) shSel.value = r.shell;
          if (outEl) outEl.textContent = t("v64AiReviewWarn", "Draft inserted — review carefully before clicking Sign & Dispatch Command.");
        } catch (e) {
          if (outEl) outEl.textContent = e.message;
        }
      });
      view.querySelector("#v64-ai-explain-btn")?.addEventListener("click", async () => {
        const scr = view.querySelector("#v56-rmm-d-script")?.value?.trim() || "";
        const outEl = view.querySelector("#v64-ai-out");
        if (!scr) { showToast(t("v64AiNeedScript", "Enter or load a script first"), "warn"); return; }
        if (outEl) outEl.textContent = t("v64AiAnalyzing", "Explaining the script with the AI…");
        try {
          const r = await fetchJson("/api/v63/rmm/ai-script", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ existing_script: scr, os: sel.os || "linux", mode: "explain", lang: window.LanMapI18n?.getLang?.() || "en" }),
          });
          if (outEl) outEl.textContent = r.explanation || "";
        } catch (e) {
          if (outEl) outEl.textContent = e.message;
        }
      });
      view.querySelector("#v56-rmm-d-save-scr")?.addEventListener("click", async () => {
        const name = String(view.querySelector("#v56-rmm-d-sname")?.value || "").trim();
        const script = String(view.querySelector("#v56-rmm-d-script")?.value || "").trim();
        const shell = view.querySelector("#v56-rmm-d-shell")?.value || "bash";
        if (!name || !script) { showToast(t("v62SaveScriptReq", "Enter both a script name and script body."), "err"); return; }
        try {
          await fetchJson("/api/v56/rmm-agent/scripts/save", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ name, os: sel.os || "linux", shell, script }),
          });
          showToast(t("v62SaveScriptOk", "Custom script saved to library."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelector("#v56-rmm-d-run")?.addEventListener("click", async () => {
        const script = view.querySelector("#v56-rmm-d-script")?.value || "";
        const shell = view.querySelector("#v56-rmm-d-shell")?.value || "bash";
        const libSel = view.querySelector("#v56-rmm-d-lib");
        const sname = libSel?.selectedOptions?.[0]?.textContent || "Ad-Hoc Script";
        const rawVars = String(view.querySelector("#v56-rmm-d-vars")?.value || "").trim();
        const variables = {};
        if (rawVars) {
          // A comma starts a new variable only before NAME=, so a value may contain commas ("MSG=hi, all,PORT=80").
          rawVars.split(/\n|,(?=\s*[A-Za-z_][A-Za-z0-9_]*\s*=)/).forEach((pair) => {
            const idx = pair.indexOf("=");
            if (idx > 0) {
              const k = pair.slice(0, idx).trim();
              const v = pair.slice(idx + 1).trim();
              if (k) variables[k] = v;
            }
          });
        }
        const okStep = await ensureRmmStepUp(`${t("v56PermScript", "Script Runner")} (${sel.hostname})`, "/api/v56/rmm-agent/dispatch");
        if (!okStep) return;
        try {
          await fetchJson("/api/v56/rmm-agent/dispatch", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, script, shell, script_name: sname, variables }),
          });
          showToast(t("v56RmmDispatchedToast", "Signed command queued for next agent check-in."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelectorAll(".v56-rmm-clr-al").forEach((b) => {
        b.addEventListener("click", async () => {
          try {
            await fetchJson("/api/v56/rmm-agent/alerts/clear", {
              method: "POST",
              headers: rmmHeaders(),
              body: JSON.stringify({ agent_id: sel.agent_id, alert_id: b.getAttribute("data-alid") || "" }),
            });
            renderRmmTabView(false);
          } catch (e) { showToast(e.message, "err"); }
        });
      });
      view.querySelector("#v56-rmm-d-exec")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/capabilities", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, remote_exec: !sel.capabilities?.remote_exec }),
          });
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelector("#v56-rmm-force-upd")?.addEventListener("click", async () => {
        const ok = await uiConfirm(t("v58ForceUpdConfirm", "Force an immediate signed agent update on this endpoint at its next heartbeat?"));
        if (!ok) return;
        try {
          const res = await fetchJson("/api/v56/rmm-agent/force-update", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id }),
          });
          if (window.LanMapUI && window.LanMapUI.toast) window.LanMapUI.toast(t(res.message_key || "v58ForceUpdQueued", res.message || "Force update queued!"), "ok");
          renderRmmTabView(false);
        } catch (err) {
          if (window.LanMapUI && window.LanMapUI.toast) window.LanMapUI.toast(String(err), "err");
        }
      });

      // Command history: 10 per page, newest first, loaded per endpoint from the server.
      const renderCmdHistory = async (page) => {
        const box = view.querySelector("#v68-cmd-hist");
        if (!box) return;
        _rmmHistPage = { agentId: sel.agent_id, page };
        let h;
        try {
          h = await fetchJson(`/api/v56/rmm-agent/commands/history?agent_id=${encodeURIComponent(sel.agent_id)}&page=${page}&per_page=10`, { headers: rmmHeaders() });
        } catch (_) { box.innerHTML = ""; return; }
        if (!h.total) { box.innerHTML = ""; return; }
        box.innerHTML = `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
            <div style="font-weight:700;font-size:12.5px">${esc(t("v56RmmCmdHistory", "Command Execution History"))} <span class="hint" style="font-weight:400">(${h.total})</span></div>
            <span style="display:inline-flex;gap:6px">
              ${h.queued > 1 && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v64-rmm-cancel-all">${esc(t("v64CmdCancelAll", "Cancel all queued ({n})").replace("{n}", String(h.queued)))}</button>` : ""}
              ${hasRmmPerm("rmm_agent_admin") ? `<button type="button" class="btn xs" id="v56-rmm-clear-cmds">${esc(t("v58ClearHistory", "Clear History"))}</button>` : ""}
            </span>
          </div>
          ${h.commands.map((c) => {
            const cls = c.status === "completed" ? "ok" : ((c.status === "failed" || c.status === "timed_out") ? "err" : (c.status === "cancelled" ? "" : "warn"));
            return `<details style="border:1px solid var(--border);border-radius:8px;padding:6px 10px;background:var(--panel2);font-size:12px">
              <summary style="cursor:pointer;display:flex;justify-content:space-between;gap:8px;align-items:center">
                <span><span class="v24-pill ${cls}" style="font-size:10px;margin-right:6px">${esc(cmdStateLabel(c.status, c.never_sent))}</span><strong>${esc(c.script_name)}</strong> (${esc(c.shell)})${c.created_at ? ` <span class="hint" style="margin:0;font-size:10.5px">${esc((window.LanMapI18n?.formatTs?.(c.created_at) ?? String(c.created_at).replace("T", " ").slice(0, 16)))}</span>` : ""}</span>
                <span class="hint" style="margin:0;font-size:11px;display:inline-flex;align-items:center;gap:6px">${c.exit_code != null ? `exit ${c.exit_code}` : ""}${c.duration_ms != null ? ` · ${c.duration_ms}ms` : ""}${c.waits_until ? esc(t("epCmdWaitsUntil", "waits until {time}").replace("{time}", window.LanMapI18n?.formatTs?.(c.waits_until) ?? String(c.waits_until).replace("T", " ").slice(0, 16))) : ""}${c.status === "queued" && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" data-cancel-cmd="${esc(c.cmd_id)}" style="padding:0 6px;font-size:10.5px">${esc(t("v64CmdCancel", "Cancel"))}</button>` : ""}</span>
              </summary>
              ${(c.stdout || c.stderr) ? `<pre style="margin:6px 0 0;padding:8px;border-radius:6px;background:var(--panel);border:1px solid var(--border);overflow:auto;max-height:180px;font-size:11px">${esc((c.stdout || "") + (c.stderr ? "\n[stderr]\n" + c.stderr : ""))}</pre>` : ""}
            </details>`;
          }).join("")}
          ${h.pages > 1 ? `<div style="display:flex;align-items:center;justify-content:center;gap:8px;font-size:12px">
            <button type="button" class="btn xs" data-hist-page="${h.page - 1}" ${h.page <= 1 ? "disabled" : ""}>‹ ${esc(t("v68HistNewer", "Newer"))}</button>
            <span class="hint" style="margin:0">${esc(t("v68HistPage", "Page {p} of {n}").replace("{p}", String(h.page)).replace("{n}", String(h.pages)))}</span>
            <button type="button" class="btn xs" data-hist-page="${h.page + 1}" ${h.page >= h.pages ? "disabled" : ""}>${esc(t("v68HistOlder", "Older"))} ›</button>
          </div>` : ""}`;
        box.querySelectorAll("[data-hist-page]").forEach((b) => b.addEventListener("click", () => renderCmdHistory(Number(b.dataset.histPage))));
        const cancelCmds = async (body) => {
          try {
            const r = await fetchJson("/api/v56/rmm-agent/commands/cancel", { method: "POST", headers: rmmHeaders(), body: JSON.stringify(body) });
            showToast(t("v64CmdCancelledToast", "Cancelled: {n} command(s) will not be sent to the endpoint.").replace("{n}", String(r.cancelled || 0)));
          } catch (err) {
            window.LanMapUI?.toast?.(t("v64CmdCancelTooLate", "Too late to cancel: the endpoint has already received this command."), "err");
          }
          renderCmdHistory(h.page);
        };
        box.querySelectorAll("[data-cancel-cmd]").forEach((b) => b.addEventListener("click", (e) => {
          e.preventDefault(); e.stopPropagation();
          b.disabled = true;
          cancelCmds({ cmd_id: b.dataset.cancelCmd });
        }));
        box.querySelector("#v64-rmm-cancel-all")?.addEventListener("click", () => cancelCmds({ agent_id: sel.agent_id }));
        box.querySelector("#v56-rmm-clear-cmds")?.addEventListener("click", async () => {
          const ok = await uiConfirm(t("v58ClearHistoryConfirm", "Clear command execution history for this endpoint?"));
          if (!ok) return;
          try {
            await fetchJson("/api/v56/rmm-agent/commands/clear", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
            showToast(t("v62HistoryCleared", "Command history cleared."));
            renderCmdHistory(1);
          } catch (err) {
            if (window.LanMapUI && window.LanMapUI.toast) window.LanMapUI.toast(String(err), "err");
          }
        });
      };
      // Stay on the page the operator was looking at when the view refreshes.
      renderCmdHistory(_rmmHistPage.agentId === sel.agent_id ? _rmmHistPage.page : 1);

      view.querySelector("#v68-rmm-log")?.addEventListener("click", () => window.LanMapSessionLog?.open({ agentId: sel.agent_id }));
      view.querySelector("#v68-rmm-reboot")?.addEventListener("click", async () => {
        const ok = await uiConfirm(t("v68RebootConfirm", "Restart {h}? The computer restarts 60 seconds after the agent receives the command; unsaved work of anyone signed in there is lost.").replace("{h}", sel.hostname || sel.agent_id));
        if (!ok) return;
        const label = `${t("v68RebootBtn", "Restart")} (${sel.hostname || sel.agent_id})`;
        const send = () => window.LanMapCore.sendUnlessLocked((extra) => window.LanMapCore.postJson("/api/v56/rmm-agent/reboot", { agent_id: sel.agent_id, delay_sec: 60, ...extra }, rmmHeaders()));
        // A restart always asks for a fresh PIN / SSO sign-in, even if an earlier step-up is still valid.
        _rmmStepUpToken = ""; _rmmStepUpExp = 0;
        if (!(await ensureRmmStepUp(label))) return;
        try {
          if (!(await send())) return;
          showToast(t("v68RebootQueued", "Restart queued: the endpoint restarts 60 seconds after its next check-in."));
          _rmmStepUpToken = ""; _rmmStepUpExp = 0;
          renderCmdHistory(1);
        } catch (e) { showToast(e.message, "err"); }
      });

      view.querySelector("#v78-rmm-safemode")?.addEventListener("click", async () => {
        const host = sel.hostname || sel.agent_id;
        const runSafeModeAction = async (act, closeFn) => {
          const msg = act === "enter"
            ? t("v78SafeModeEnterConfirm", "Reboot {h} into Safe Mode with Networking? LANNOCAgent will be registered under SafeBoot\\Network and the host will restart in 15 seconds.").replace("{h}", host)
            : t("v78SafeModeExitConfirm", "Exit Safe Mode on {h} and reboot back into Normal Windows mode in 15 seconds?").replace("{h}", host);
          if (!(await uiConfirm(msg))) return;
          _rmmStepUpToken = ""; _rmmStepUpExp = 0;
          if (!(await ensureRmmStepUp(`${t("v78SafeModeTitle", "Windows Safe Mode Maintenance")} (${host})`))) return;
          try {
            const sent = await fetchJson("/api/v56/rmm-agent/ops/safe-mode", {
              method: "POST",
              headers: rmmHeaders(),
              body: JSON.stringify({ agent_id: sel.agent_id, action: act, delay_sec: 15 }),
            });
            if (closeFn) closeFn();
            showToast(act === "enter"
              ? t("v78SafeModeEnterQueued", "Safe Mode with Networking queued — endpoint will reboot in ~15 seconds.")
              : t("v78SafeModeExitQueued", "Normal Boot restored — endpoint will reboot in ~15 seconds."));
            _rmmStepUpToken = ""; _rmmStepUpExp = 0;
            renderCmdHistory(1);
            if (sent.command?.cmd_id) await followRmmToast(sel.agent_id, sent.command.cmd_id);
          } catch (e) { showToast(e.message, "err"); }
        };
        // If the endpoint is already booted in Safe Mode, skip the modal and exit Safe Mode directly.
        if (sel?.telemetry?.safe_mode) {
          await runSafeModeAction("exit", null);
          return;
        }
        const bg = document.createElement("div");
        bg.className = "modal-backdrop";
        bg.style.cssText = "position:fixed;inset:0;background:rgba(2,6,23,0.68);z-index:9999;display:flex;align-items:center;justify-content:center;padding:16px";
        bg.innerHTML = `<div style="background:var(--panel);border:1px solid var(--border);border-radius:12px;max-width:480px;width:100%;padding:16px;display:flex;flex-direction:column;gap:12px;box-shadow:0 20px 50px rgba(0,0,0,0.45)">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
            <strong>${ico("shield", 14)} ${esc(t("v78SafeModeTitle", "Windows Safe Mode Maintenance"))} — ${esc(host)}</strong>
            <button type="button" class="btn xs" id="v78-sm-x">✕</button>
          </div>
          <p class="hint" style="margin:0;line-height:1.5">${esc(t("v78SafeModeDesc", "Register LANNOCAgent under SafeBoot\\Network so this Windows host stays reachable in Safe Mode with Networking for maintenance (Remote Desktop, PowerShell, Files)."))}</p>
          <div style="display:flex;flex-direction:column;gap:8px">
            <button type="button" class="btn sm primary" data-sm-act="enter">${ico("refresh", 13)} ${esc(t("v78SafeModeEnterBtn", "Reboot into Safe Mode (Networking)"))}</button>
            <button type="button" class="btn sm" data-sm-act="exit">${ico("check", 13)} ${esc(t("v78SafeModeExitBtn", "Exit Safe Mode (Normal Boot)"))}</button>
          </div>
        </div>`;
        const closeM = () => bg.remove();
        bg.addEventListener("click", (e) => { if (e.target === bg) closeM(); });
        bg.querySelector("#v78-sm-x")?.addEventListener("click", closeM);
        bg.querySelectorAll("[data-sm-act]").forEach((btn) => {
          btn.addEventListener("click", () => runSafeModeAction(btn.getAttribute("data-sm-act"), closeM));
        });
        document.body.appendChild(bg);
      });

      view.querySelector("#v56-rmm-d-rev")?.addEventListener("click", async () => {
        const ok = await uiConfirm(t("v56RmmRevokeConfirm", "Revoke this agent's credentials? It will immediately lose access and require re-enrollment to reconnect."));
        if (!ok) return;
        try {
          await fetchJson("/api/v56/rmm-agent/revoke", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, delete: false }),
          });
          showToast(t("v56RmmRevokedToast", "Agent credentials revoked immediately."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelector("#v56-rmm-d-del")?.addEventListener("click", async () => {
        const isPend = !!sel.pending_uninstall;
        const ok = await uiConfirm((isPend
          ? t("v56RmmForceDelConfirm", "Force-remove this agent record from Z9 Control Center immediately (use if the computer is permanently offline)?")
          : t("v56RmmDelUninstConfirm", "Delete & Uninstall this agent? Z9 Control Center will send a signed uninstall command to remove the agent from the computer on its next check-in and delete the record."))
          + (sel.has_escrow_key ? `\n\n${t("epDelKeyWarn", "The saved BitLocker recovery key of this computer is deleted too. If its disk stays encrypted, show the key first and save it somewhere else.")}` : ""));
        if (!ok) return;
        try {
          const res = await fetchJson("/api/v56/rmm-agent/revoke", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, delete: true, uninstall: !isPend, force_delete: isPend }),
          });
          showToast(res.pending_uninstall
            ? t("v56RmmUninstQueuedToast", "Signed uninstall command queued — agent will self-remove on next check-in.")
            : t("v56RmmDeletedToast", "Agent record deleted."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      window.LanMapSites?.mountPicker(view.querySelector("#v76-loc-site"), sel.site || "", null, [
        ..._rmmCustomersCache.flatMap((c) => c.sites || []),
        ..._rmmAgentsCache.map((a) => a.site),
      ]);
      view.querySelector("#v76-loc-save")?.addEventListener("click", async () => {
        const val = (id) => String(view.querySelector(id)?.value || "").trim();
        try {
          await fetchJson("/api/v56/rmm-agent/location", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, customer_id: val("#v76-loc-cust"), site: val("#v76-loc-site"), building: val("#v76-loc-building"), room: val("#v76-loc-room"), floor: val("#v76-loc-floor") }),
          });
          showToast(t("v76LocSaved", "Location saved."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      const polSel = view.querySelector("#v76-pol-folder");
      if (polSel) {
        fetchJson("/api/v56/policies", { headers: rmmHeaders() }).then((pd) => {
          const assigned = (pd.agent_assignments || {})[sel.agent_id] || "";
          polSel.innerHTML = `<option value="">—</option>` + (pd.folders || []).map((f) => `<option value="${esc(f.id)}" ${f.id === assigned ? "selected" : ""}>${esc(f.name || f.id)}</option>`).join("");
        }).catch(() => {});
        view.querySelector("#v76-pol-save")?.addEventListener("click", async () => {
          try {
            await fetchJson("/api/v56/policies/assign", {
              method: "POST",
              headers: rmmHeaders(),
              body: JSON.stringify({ agent_id: sel.agent_id, folder_id: polSel.value }),
            });
            showToast(t("v61Saved", "Saved"));
          } catch (e) { showToast(e.message, "err"); }
        });
      }
      view.querySelector("#v56-rmm-save-disk")?.addEventListener("click", async () => {
        try {
          const payload = { agent_id: sel.agent_id };
          if (sel.os === "windows") {
            payload.win_drives = Array.from(view.querySelectorAll(".v56-rmm-drv-cb:checked")).map((cb) => cb.value);
          } else {
            payload.extra_mounts = String(view.querySelector("#v56-rmm-extra-mnt")?.value || "").split(",").map((s) => s.trim()).filter(Boolean);
            payload.exclude_mounts = String(view.querySelector("#v56-rmm-excl-mnt")?.value || "").split(",").map((s) => s.trim()).filter(Boolean);
          }
          await fetchJson("/api/v56/rmm-agent/disk-config", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify(payload),
          });
          showToast(t("v56RmmDiskSavedToast", "Drive / mount monitoring config saved (applies on next check-in)."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelector("#v56-rmm-auto-disk")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/disk-config", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, win_drives: [] }),
          });
          showToast(t("v56RmmDiskSavedToast", "Drive / mount monitoring config saved (applies on next check-in)."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });

      const loadWinEvents = async () => {
        const listEl = view.querySelector("#v56-we-list");
        if (!listEl) return;
        listEl.innerHTML = `<div class="hint" style="margin:0">${esc(t("v24Loading", "Loading…"))}</div>`;
        try {
          const qs = new URLSearchParams({
            agent_id: sel.agent_id,
            log: view.querySelector("#v56-we-log")?.value || "all",
            level: view.querySelector("#v56-we-lvl")?.value || "all",
            event_id: view.querySelector("#v56-we-id")?.value || "",
            q: view.querySelector("#v56-we-q")?.value || "",
          });
          const res = await fetchJson(`/api/v56/rmm-agent/events?${qs.toString()}`, { headers: rmmHeaders() });
          const rows = res.events || [];
          if (!rows.length) {
            listEl.innerHTML = `<div class="hint" style="margin:0">${esc(t("v56WinEvtEmpty", "No matching Windows Event Viewer entries found."))}</div>`;
            return;
          }
          listEl.innerHTML = rows.map((ev) => {
            const lvl = String(ev.level || "Error");
            const cls = /crit|err/i.test(lvl) ? "err" : (/warn/i.test(lvl) ? "warn" : "ok");
            return `<div style="padding:7px 9px;border:1px solid var(--border);border-radius:8px;background:var(--panel);display:flex;flex-direction:column;gap:3px">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap">
                <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                  <span class="v24-pill ${cls}" style="font-size:10px">${esc(lvl)}</span>
                  <span class="badge" style="font-size:10px">${esc(ev.log)}</span>
                  <strong>ID ${esc(ev.event_id || "—")}</strong>
                  <span class="hint" style="margin:0">${esc(ev.source)}</span>
                </div>
                <span class="hint" style="margin:0;font-size:10.5px">${esc(ev.time ? (window.LanMapI18n?.formatTs?.(ev.time) || ev.time) : "")}</span>
              </div>
              <div style="font-family:monospace;font-size:11px;word-break:break-word;opacity:.9">${esc(ev.message)}</div>
            </div>`;
          }).join("");
        } catch (e) {
          listEl.innerHTML = `<div style="color:var(--danger,#ef4444)">${esc(e.message)}</div>`;
        }
      };
      view.querySelector("#v56-we-run")?.addEventListener("click", loadWinEvents);
      view.querySelector("#v56-rmm-winevt-det")?.addEventListener("toggle", (ev) => {
        if (ev.target.open) loadWinEvents();
      });

      // Endpoint Updates & Patch Management handlers
      view.querySelector("#v56-rmm-upd-selall")?.addEventListener("change", (ev) => {
        const chk = !!ev.target.checked;
        view.querySelectorAll(".v56-rmm-upd-cb:not(:disabled)").forEach((cb) => {
          const row = cb.closest(".v56-rmm-upd-row");
          if (!row || row.style.display !== "none") cb.checked = chk;
        });
      });
      view.querySelector("#v56-rmm-upd-filter")?.addEventListener("input", (ev) => {
        const q = String(ev.target.value || "").trim().toLowerCase();
        view.querySelectorAll(".v56-rmm-upd-row").forEach((row) => {
          const hay = row.dataset.updSearch || "";
          row.style.display = (!q || hay.includes(q)) ? "flex" : "none";
        });
      });
      const pollUpdCmd = (cmdId, labelTxt) => {
        const box = view.querySelector("#v56-rmm-upd-prog");
        const lbl = view.querySelector("#v56-rmm-upd-prog-lbl");
        const pct = view.querySelector("#v56-rmm-upd-prog-pct");
        const bar = view.querySelector("#v56-rmm-upd-prog-bar");
        const out = view.querySelector("#v56-rmm-upd-prog-out");
        if (box) box.style.display = "flex";
        if (lbl) lbl.textContent = labelTxt;
        let step = 12;
        if (bar) bar.style.width = step + "%";
        if (pct) pct.textContent = step + "%";
        const tmr = setInterval(async () => {
          try {
            const d = await fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() });
            const c = (d.commands || []).find((x) => x.cmd_id === cmdId);
            step = Math.min(92, step + 10);
            if (bar) bar.style.width = step + "%";
            if (pct) pct.textContent = (c?.status === "dispatched" ? `${cmdStateLabel("running")} · ` : "") + step + "%";
            if (c && (c.stdout || c.stderr) && out) {
              out.style.display = "block";
              out.textContent = (c.stdout || c.stderr || "").slice(-1200);
            }
            if (c && (c.status === "completed" || c.status === "failed" || c.status === "timed_out")) {
              clearInterval(tmr);
              if (bar) bar.style.width = "100%";
              if (pct) pct.textContent = c.status === "completed" ? "100% ✓" : c.status;
              setTimeout(() => renderRmmTabView(false), 900);
            }
          } catch (_) {}
        }, 3000);
        setTimeout(() => clearInterval(tmr), 240000);
      };
      view.querySelector("#v56-rmm-upd-scan")?.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v56/rmm-agent/updates/scan", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id }),
          });
          pollUpdCmd(r.cmd_id || r.command?.cmd_id, t("v62ScanningUpd", "Scanning endpoint for available updates..."));
        } catch (e) { showToast(e.message, "err"); }
      });
      const dispatchUpdInstall = async (ids, allUnblocked = false) => {
        try {
          const r = await fetchJson("/api/v56/rmm-agent/updates/install", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, update_ids: ids, install_all_unblocked: allUnblocked }),
          });
          pollUpdCmd(r.cmd_id || r.command?.cmd_id, t("v62InstallingUpd", "Installing selected updates (re-scans automatically when finished)..."));
        } catch (e) { showToast(e.message, "err"); }
      };
      view.querySelector("#v56-rmm-upd-inst-sel")?.addEventListener("click", () => {
        const ids = Array.from(view.querySelectorAll(".v56-rmm-upd-cb:checked")).map((cb) => cb.value);
        if (!ids.length) { showToast(t("v56RmmUpdPickOne", "Select at least one update first."), "err"); return; }
        dispatchUpdInstall(ids, false);
      });
      view.querySelector("#v56-rmm-upd-inst-all")?.addEventListener("click", async () => {
        const ok = await uiConfirm(t("v56RmmUpdInstAllConfirm", "Install all unblocked updates on this endpoint?"));
        if (ok) dispatchUpdInstall([], true);
      });
      view.querySelectorAll(".v56-rmm-upd-one").forEach((btn) => {
        btn.addEventListener("click", () => dispatchUpdInstall([btn.dataset.uid], false));
      });
      view.querySelectorAll(".v56-rmm-upd-blk").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            const blk = btn.dataset.blk === "1";
            await fetchJson("/api/v56/rmm-agent/updates/block", {
              method: "POST",
              headers: rmmHeaders(),
              body: JSON.stringify({ agent_id: sel.agent_id, update_id: btn.dataset.uid, blocked: blk }),
            });
            showToast(blk ? t("v56RmmUpdBlockedToast", "Update blocked for this endpoint.") : t("v56RmmUpdUnblockedToast", "Update unblocked."));
            renderRmmTabView(false);
          } catch (e) { showToast(e.message, "err"); }
        });
      });

      // Phase 16.5 Task Manager, Inventory, Escrow Key & WoL Relay handlers
      view.querySelector("#v78-ops-identify")?.addEventListener("click", async () => {
        try {
          const sent = await fetchJson("/api/v56/rmm-agent/ops/identify", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, duration_sec: 30 }) });
          showToast(opStageText("queued"));
          if (sent.command?.cmd_id) await followRmmToast(sel.agent_id, sent.command.cmd_id, t("v78IdentifyHostToast", "Blinking chassis / NIC LEDs for 30 seconds"), false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelector("#v78-ops-fim")?.addEventListener("click", () => {
        const host = sel.hostname || sel.agent_id;
        const defaults = Array.isArray(sel.fim_default_paths) && sel.fim_default_paths.length
          ? sel.fim_default_paths
          : (/^win/i.test(sel.os || "") ? ["C:\\Windows\\System32\\drivers\\etc\\hosts"] : ["/etc/ssh/sshd_config", "/root/.ssh/authorized_keys", "/etc/hosts", "/etc/sudoers"]);
        const curPaths = Array.isArray(sel.fim_effective_paths) && sel.fim_effective_paths.length ? sel.fim_effective_paths : defaults;
        const srcBadge = sel.fim_paths_source === "group"
          ? `<span class="badge" style="font-size:10px">${esc(t("v78FimSrcGroup", "Inherited from Asset Group"))}</span>`
          : sel.fim_paths_source === "endpoint"
            ? `<span class="v24-pill ok" style="font-size:10px">${esc(t("v78FimSrcCustom", "Custom on this endpoint"))}</span>`
            : `<span class="badge" style="font-size:10px">${esc(t("v78FimSrcDefault", "OS defaults"))}</span>`;
        const baseObj = (sel.fim_baseline && typeof sel.fim_baseline === "object") ? sel.fim_baseline : {};
        const baseRows = Object.entries(baseObj);
        const bg = document.createElement("div");
        bg.className = "modal-backdrop";
        bg.style.cssText = "position:fixed;inset:0;background:rgba(2,6,23,0.68);z-index:9999;display:flex;align-items:center;justify-content:center;padding:16px";
        bg.innerHTML = `<div style="background:var(--panel);border:1px solid var(--border);border-radius:12px;max-width:560px;width:100%;padding:16px;display:flex;flex-direction:column;gap:12px;box-shadow:0 20px 50px rgba(0,0,0,0.45)">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap"><strong>${ico("shield", 14)} ${esc(t("v78FimModalTitle", "File Integrity Monitor (FIM)"))} — ${esc(host)}</strong> ${srcBadge}</div>
            <button type="button" class="btn xs" id="v78-fim-x">✕</button>
          </div>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span><strong>${esc(t("v78FimPathsLbl", "Monitored files (one absolute path per line, max 20)"))}</strong></span>
            <textarea id="v78-fim-paths" rows="6" style="font-family:monospace;font-size:11.5px;width:100%;box-sizing:border-box">${esc(curPaths.join("\n"))}</textarea>
          </label>
          <div style="display:flex;flex-direction:column;gap:4px;font-size:11.5px">
            <strong>${esc(t("v78FimBaseLbl", "Recorded baseline"))} (${baseRows.length})</strong>
            ${baseRows.length ? `<div style="max-height:140px;overflow:auto;border:1px solid var(--border);border-radius:8px;padding:6px 8px;background:var(--panel2);font-family:monospace;font-size:11px;display:flex;flex-direction:column;gap:3px">
              ${baseRows.map(([fp, m]) => `<div style="display:flex;justify-content:space-between;gap:8px"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(fp)}</span><span class="hint" style="margin:0;white-space:nowrap">${m?.missing ? esc(t("v90SvcMissing", "Not on this endpoint")) : `${esc(String(m?.sha256 || "").slice(0, 12))}…`}</span></div>`).join("")}
            </div>` : `<div class="hint" style="margin:0">${esc(t("v78FimBaseEmpty", "No baseline recorded yet. Run a FIM scan to capture the initial file hashes."))}</div>`}
          </div>
          <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="v78-fim-reset">${esc(t("v78FimResetBtn", "Reset / Inherit"))}</button>
            <div style="display:flex;gap:8px">
              <button type="button" class="btn xs" id="v78-fim-save">${ico("save", 12)} ${esc(t("v78FimSaveBtn", "Save Watchlist"))}</button>
              <button type="button" class="btn xs primary" id="v78-fim-run">${ico("shield", 12)} ${esc(t("v78FimSaveRunBtn", "Save & Run FIM Scan"))}</button>
            </div>
          </div>
        </div>`;
        const closeM = () => bg.remove();
        bg.addEventListener("click", (e) => { if (e.target === bg) closeM(); });
        bg.querySelector("#v78-fim-x")?.addEventListener("click", closeM);
        bg.querySelector("#v78-fim-reset")?.addEventListener("click", async () => {
          try {
            await fetchJson("/api/v56/rmm-agent/ops/fim-paths", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, paths: [] }) });
            closeM();
            showToast(t("v78FimSavedToast", "FIM watchlist saved."), "ok");
            renderRmmTabView(false);
          } catch (e) { showToast(e.message, "err"); }
        });
        const readLines = () => String(bg.querySelector("#v78-fim-paths")?.value || "").split(/\r?\n/).map((s) => s.trim()).filter(Boolean).slice(0, 20);
        const doSave = async () => {
          const paths = readLines();
          await fetchJson("/api/v56/rmm-agent/ops/fim-paths", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, paths }) });
          return paths;
        };
        bg.querySelector("#v78-fim-save")?.addEventListener("click", async () => {
          try {
            await doSave();
            closeM();
            showToast(t("v78FimSavedToast", "FIM watchlist saved."), "ok");
            renderRmmTabView(false);
          } catch (e) { showToast(e.message, "err"); }
        });
        bg.querySelector("#v78-fim-run")?.addEventListener("click", async () => {
          try {
            const paths = await doSave();
            const sent = await fetchJson("/api/v56/rmm-agent/ops/fim-scan", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, paths }) });
            closeM();
            showToast(opStageText("queued"));
            if (sent.command?.cmd_id) await followRmmToast(sel.agent_id, sent.command.cmd_id);
          } catch (e) { showToast(e.message, "err"); }
        });
        document.body.appendChild(bg);
      });
      view.querySelector("#v78-patch-appstore")?.addEventListener("click", () => window.LanMapDeepControl.open("apps", sel.agent_id));
      view.querySelector("#v79-svc-scan")?.addEventListener("click", async (ev) => {
        const b = ev.currentTarget;
        const orig = b.innerHTML;
        b.disabled = true;
        b.textContent = t("v79SvcScanning", "Scanning…");
        try {
          const sent = await fetchJson("/api/v56/rmm-agent/ops/services", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, action: "list" }) });
          showToast(t("v79SvcScanQueued", "Service scan queued — refreshing shortly…"), "ok");
          if (sent.command?.cmd_id && !(await followRmmToast(sel.agent_id, sent.command.cmd_id))) { b.disabled = false; b.innerHTML = orig; }
        } catch (e) { showToast(e.message, "err"); b.disabled = false; b.innerHTML = orig; }
      });
      const filterSvcRows = () => {
        const q = String(view.querySelector("#v79-svc-filter")?.value || "").trim().toLowerCase();
        const onlyW = Boolean(view.querySelector("#v79-svc-only-watched")?.checked);
        view.querySelectorAll("#v79-svc-tbody tr[data-svc-row]").forEach((tr) => {
          const matchQ = !q || tr.dataset.svcRow.includes(q);
          const matchW = !onlyW || tr.dataset.svcW === "1";
          tr.style.display = (matchQ && matchW) ? "" : "none";
        });
      };
      view.querySelector("#v79-svc-filter")?.addEventListener("input", filterSvcRows);
      view.querySelector("#v79-svc-only-watched")?.addEventListener("change", filterSvcRows);
      view.querySelectorAll("[data-svc-act]").forEach((btn) => btn.addEventListener("click", async () => {
        const act = btn.dataset.svcAct;
        const nm = btn.dataset.svcName;
        btn.disabled = true;
        try {
          const label = `${btn.textContent.trim()}: ${nm}`;
          const sent = await fetchJson("/api/v56/rmm-agent/ops/services", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, action: act, service_name: nm }) });
          showToast(`${label} · ${opStageText("queued")}`);
          if (sent.command?.cmd_id && !(await followRmmToast(sel.agent_id, sent.command.cmd_id, `${label} · ${t("v87Done", "Done.")}`))) btn.disabled = false;
        } catch (e) { showToast(e.message, "err"); btn.disabled = false; }
      }));
      view.querySelectorAll("[data-svc-watch]").forEach((btn) => btn.addEventListener("click", async () => {
        const nm = btn.dataset.svcWatch;
        const wl = sel.service_watchlist || {};
        const cur = Array.isArray(wl.watched) ? wl.watched.slice() : [];
        const idx = cur.findIndex((x) => svcKey(x) === svcKey(nm));
        if (idx >= 0) cur.splice(idx, 1); else cur.push(nm);
        try {
          warnRejected(await fetchJson("/api/v56/rmm-agent/services/watchlist", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ target_type: "agent", target_id: sel.agent_id, watched: cur, ignored: wl.ignored || [] }) }));
          await reloadRmmPage();
        } catch (e) { showToast(e.message, "err"); }
      }));
      view.querySelector("#v79-svc-wl-edit")?.addEventListener("click", () => {
        const wl = sel.service_watchlist || {};
        const grpOpts = (_rmmGroupsCache || []).map((g) => `<option value="group:${esc(g.id)}">${esc(g.name || g.id)}</option>`).join("");
        const mEl = document.createElement("div");
        mEl.style.cssText = "display:flex;flex-direction:column;gap:10px";
        mEl.innerHTML = `
          <label style="font-size:12px"><span>${esc(t("v78FimTargetLbl", "Apply to"))}</span>
            <select id="v79-swl-tgt" style="width:100%;margin-top:4px">
              <option value="agent:${esc(sel.agent_id)}">${esc(sel.hostname || sel.agent_id)}</option>
              ${grpOpts}
            </select>
          </label>
          <label style="font-size:12px"><span>${esc(t("v79SvcWatchedHint", "Watched services (one per line — alerts & Flow triggers if stopped):"))}</span>
            <textarea id="v79-swl-w" rows="5" style="width:100%;margin-top:4px;font-family:monospace;font-size:12px">${esc((wl.watched || []).join("\n"))}</textarea>
          </label>
          <label style="font-size:12px"><span>${esc(t("v79SvcIgnoredHint", "Ignored services (one per line — suppress alerts):"))}</span>
            <textarea id="v79-swl-i" rows="3" style="width:100%;margin-top:4px;font-family:monospace;font-size:12px">${esc((wl.ignored || []).join("\n"))}</textarea>
          </label>
          <div style="display:flex;justify-content:flex-end;gap:8px">
            <button type="button" class="btn xs primary" id="v79-swl-save">${esc(t("save", "Save"))}</button>
          </div>`;
        const modal = window.LanMapUI?.openModal?.({ title: t("v79SvcEditWl", "Edit Service Watchlist"), icon: "cpu", maxWidth: "540px", content: mEl });
        mEl.querySelector("#v79-swl-save")?.addEventListener("click", async () => {
          const [tt, tid] = String(mEl.querySelector("#v79-swl-tgt")?.value || "").split(":");
          const watched = String(mEl.querySelector("#v79-swl-w")?.value || "");
          const ignored = String(mEl.querySelector("#v79-swl-i")?.value || "");
          try {
            const saved = await fetchJson("/api/v56/rmm-agent/services/watchlist", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ target_type: tt || "agent", target_id: tid || sel.agent_id, watched, ignored }) });
            if (!warnRejected(saved)) showToast(t("v79SvcWlSaved", "Service watchlist saved"), "ok");
            window.LanMapUI?.closeModal?.(modal);
            await reloadRmmPage();
          } catch (e) { showToast(e.message, "err"); }
        });
      });
      view.querySelector("#v78-smart-scan")?.addEventListener("click", () => view.querySelector("#v56-ops-inv")?.click());
      view.querySelector("#v78-smart-cols-btn")?.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const pop = view.querySelector("#v78-smart-cols-pop");
        if (pop) pop.style.display = pop.style.display === "flex" ? "none" : "flex";
      });
      view.querySelectorAll(".v78-smart-col-cb").forEach((cb) => cb.addEventListener("change", () => {
        const picked = [...view.querySelectorAll(".v78-smart-col-cb")].filter((x) => x.checked).map((x) => x.value);
        try { localStorage.setItem("lanmap_smart_cols_v1", JSON.stringify(picked)); } catch (_) {}
        renderRmmTabView(false);
      }));
      view.querySelector("#v78-sec-fim-edit")?.addEventListener("click", () => view.querySelector("#v78-ops-fim")?.click());
      view.querySelector("#v78-sec-fim-scan")?.addEventListener("click", async () => {
        try {
          const sent = await fetchJson("/api/v56/rmm-agent/ops/fim-scan", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
          showToast(opStageText("queued"));
          if (sent.command?.cmd_id) await followRmmToast(sel.agent_id, sent.command.cmd_id);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelector("#v78-sec-fim-accept")?.addEventListener("click", () => view.querySelector("#v78-fim-accept-all")?.click());
      view.querySelector("#v78-fim-accept-all")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/ops/fim-accept", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
          showToast(t("v78FimAcceptedToast", "FIM baseline updated."), "ok");
          await reloadRmmPage();
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelector("#v56-ops-procs")?.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v56/rmm-agent/ops/processes", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
          if (r.command?.cmd_id) trackRmmOp(sel.agent_id, r.command.cmd_id, "procs");
          else showToast(t("v56OpsQueuedToast", "Signed diagnostics command queued — refresh after next check-in."));
        } catch (e) { showToast(e.message, "err"); }
      });
      const setEpTab = (p) => {
        _rmmEpTab = p;
        view.querySelectorAll("[data-ep-pane]").forEach((el) => { el.hidden = el.dataset.epPane !== p; });
        view.querySelectorAll("[data-ep-tab]").forEach((b) => b.setAttribute("aria-selected", b.dataset.epTab === p ? "true" : "false"));
      };
      view.querySelectorAll("[data-ep-tab]").forEach((b) => b.addEventListener("click", () => setEpTab(b.dataset.epTab)));
      view.querySelectorAll("[data-ep-act]").forEach((b) => b.addEventListener("click", () => {
        const act = b.dataset.epAct;
        if (act.startsWith("tab:")) setEpTab(act.slice(4));
        else if (act === "reboot") view.querySelector("#v68-rmm-reboot")?.click();
        else if (act === "agent-upd") view.querySelector("#v56-rmm-force-upd")?.click();
      }));
      if (!window.__epMoreBound) {
        window.__epMoreBound = true;
        document.addEventListener("click", (ev) => {
          document.querySelectorAll("details.ep-more[open]").forEach((d) => { if (!d.contains(ev.target)) d.open = false; });
        });
      }
      (async () => {
        const box = view.querySelector("#v74-upc-body");
        const nEl = view.querySelector("#v74-upc-n");
        if (!box) return;
        try {
          const r = await fetchJson(`/api/v56/rmm-agent/upcoming?agent_id=${encodeURIComponent(sel.agent_id)}`, { headers: rmmHeaders() });
          const items = r.items || [];
          if (nEl) nEl.textContent = String(items.length);
          const kindLbl = { script: t("v74UpcScript", "Script"), flow: t("v74UpcFlow", "Automation flow"), patch: t("v74UpcPatch", "OS updates"),
            app_patch: t("v74UpcAppPatch", "App updates"), log_scan: t("v74UpcLogScan", "Log-file scan"), maintenance: t("v74UpcMaint", "Maintenance window") };
          const every = (m) => (!m ? "" : m % 10080 === 0 ? t("v74UpcEveryW", "every {n} wk").replace("{n}", m / 10080)
            : m % 1440 === 0 ? t("v74UpcEveryD", "every {n} d").replace("{n}", m / 1440)
            : m % 60 === 0 ? t("v74UpcEveryH", "every {n} h").replace("{n}", m / 60) : t("v74UpcEveryM", "every {n} min").replace("{n}", m));
          const when = (ts) => window.LanMapI18n?.formatTs?.(new Date(ts * 1000).toISOString()) || new Date(ts * 1000).toLocaleString();
          box.innerHTML = items.length ? `<table class="inv-table" style="font-size:12px"><thead><tr>
              <th>${esc(t("v74UpcColWhen", "Next run"))}</th><th>${esc(t("v74UpcColWhat", "What"))}</th><th>${esc(t("v74UpcColType", "Type"))}</th><th>${esc(t("v74UpcColRepeat", "Repeats"))}</th><th>${esc(t("v74UpcColVia", "Via"))}</th>
            </tr></thead><tbody>${items.map((i) => `<tr>
              <td style="white-space:nowrap">${esc(when(i.next_ts))}${i.kind === "maintenance" ? ` – ${String(i.until_hour).padStart(2, "0")}:00` : ""}</td>
              <td><strong>${esc(i.kind === "app_patch" ? t("v74UpcAppPatchName", "Third-party app updates") : i.name)}</strong>${i.last_run_summary ? `<div class="hint" style="margin:0;font-size:11px">${esc(t("v74UpcLast", "Last run"))}: ${esc(lastRunText(i))}</div>` : ""}</td>
              <td><span class="badge" style="font-size:10px">${esc(kindLbl[i.kind] || i.kind)}</span></td>
              <td>${esc(every(i.interval_min))}</td>
              <td>${esc(i.via ? t("v74UpcGroup", "group {name}").replace("{name}", i.via) : t("v74UpcDirect", "this endpoint"))}</td>
            </tr>`).join("")}</tbody></table>`
            : `<span class="hint" style="margin:0">${esc(t("v74UpcNone", "Nothing scheduled for this endpoint in the next 14 days. Schedules are set up under Asset Groups & Scheduled Runs."))}</span>`;
        } catch (e) {
          if (nEl) nEl.textContent = "!";
          box.innerHTML = `<span class="hint" style="margin:0;color:var(--danger,#ef4444)">${esc(e.message)}</span>`;
        }
      })();
      const applyAppsFilter = () => {
        const q = _rmmAppsQ.trim().toLowerCase();
        view.querySelectorAll("#v74-apps-det tr[data-app-q]").forEach((tr) => { tr.style.display = !q || tr.dataset.appQ.includes(q) ? "" : "none"; });
      };
      applyAppsFilter();
      view.querySelector("#v74-apps-q")?.addEventListener("input", (ev) => { _rmmAppsQ = ev.target.value; applyAppsFilter(); });
      view.querySelector("#v74-apps-scan")?.addEventListener("click", () => view.querySelector("#v56-ops-inv")?.click());
      view.querySelector("#v74-apps-skip")?.addEventListener("change", async (ev) => {
        try {
          await fetchJson("/api/v56/rmm-agent/apps/auto-update", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, skip: ev.target.checked }) });
          sel.app_patch_skip = ev.target.checked;
        } catch (e) { ev.target.checked = !ev.target.checked; showToast(e.message, "err"); }
      });
      view.querySelectorAll(".v74-app-rm").forEach((b) => {
        b.addEventListener("click", async () => {
          const ok = await uiConfirm(t("v74AppsUninstallQ", "Uninstall {app} from {host}? It is removed silently, without asking the signed-in user.").replace("{app}", b.dataset.name).replace("{host}", sel.hostname || sel.agent_id));
          if (!ok) return;
          if (!(await ensureRmmStepUp(`${t("v74AppsUninstall", "Uninstall")} ${b.dataset.name}`, "/api/v56/rmm-agent/apps/uninstall"))) return;
          b.disabled = true;
          try {
            await fetchJson("/api/v56/rmm-agent/apps/uninstall", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, uid: b.dataset.uid }) });
            showToast(t("v74AppsQueued", "Uninstall sent to the endpoint. The list updates when it finishes."));
            renderRmmTabView();
          } catch (e) { b.disabled = false; showToast(e.message, "err"); }
        });
      });
      view.querySelector("#v75-rmm-refresh")?.addEventListener("click", async (ev) => {
        const b = ev.currentTarget;
        b.disabled = true;
        const busy = !!(_rmmOpTrack && _rmmOpTrack.agentId === sel.agent_id);
        if (!sel.capabilities?.remote_exec || sel.revoked) {
          // Read-only: the agent runs its own built-in scans when asked (agents with "report-now").
          if (!sel.revoked && (sel.features || []).includes("report-now") && hasRmmPerm("rmm_updates")) {
            try {
              await fetchJson("/api/v56/rmm-agent/ops/report-now", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
              showToast(t("v75RefreshQueued", "Asked the agent for fresh data. It arrives at its next check-in."));
              [8, 25, 60, 120].forEach((s) => setTimeout(() => { if (_rmmSelId === sel.agent_id) renderRmmTabView(false); }, s * 1000));
            } catch (e) { showToast(e.message, "err"); }
          } else if (!sel.revoked) {
            showToast(t("v75RefreshOldToast", "Reloaded. This agent is too old to report on request: update it to refresh its software inventory and update list."));
          }
          await renderRmmTabView(false);
          return;
        }
        // Both scans are queued as signed commands; each re-renders with fresh data when it finishes.
        let invId = "";
        if (hasRmmPerm("rmm_scripting") && !busy) {
          try { invId = (await fetchJson("/api/v56/rmm-agent/ops/inventory", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) })).command?.cmd_id || ""; }
          catch (e) { showToast(e.message, "err"); }
        }
        let updId = "";
        if (hasRmmPerm("rmm_updates")) {
          try { const r = await fetchJson("/api/v56/rmm-agent/updates/scan", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) }); updId = r.cmd_id || r.command?.cmd_id || ""; }
          catch (e) { showToast(e.message, "err"); }
        }
        if (invId || updId) showToast(t("v75RefreshQueued", "Asked the agent for fresh data. It arrives at its next check-in."));
        if (invId) trackRmmOp(sel.agent_id, invId, "inv");
        if (updId) pollUpdCmd(updId, t("v62ScanningUpd", "Scanning endpoint for available updates..."));
        if (!invId && !updId) await renderRmmTabView(false);
      });
      view.querySelector("#v56-ops-inv")?.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v56/rmm-agent/ops/inventory", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
          if (r.command?.cmd_id) trackRmmOp(sel.agent_id, r.command.cmd_id, "inv");
          else showToast(t("v56OpsQueuedToast", "Signed diagnostics command queued — refresh after next check-in."));
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelectorAll(".v56-ops-kill").forEach((b) => {
        b.addEventListener("click", async () => {
          const ok = await uiConfirm(t("v56RmmTerminateQ", "End process PID {pid}? Unsaved work in it is lost.").replace("{pid}", b.dataset.pid));
          if (!ok) return;
          try {
            const sent = await fetchJson("/api/v56/rmm-agent/ops/action", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, action: "kill_pid", target: b.dataset.pid }) });
            showToast(opStageText("queued"));
            if (sent.command?.cmd_id && await followRmmToast(sel.agent_id, sent.command.cmd_id, "", false)) view.querySelector("#v56-ops-procs")?.click();
          } catch (e) { showToast(e.message, "err"); }
        });
      });
      view.querySelector("#v56-ops-escrow")?.addEventListener("click", async () => {
        const okStep = await ensureRmmStepUp(t("v56OpsRevealKey", "Reveal BitLocker Key (PIN)"));
        if (!okStep) return;
        try {
          const res = await fetchJson("/api/v56/rmm-agent/ops/escrow-key", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
          window.LanMapUI?.alert?.(res.recovery_key, { title: t("v90EscrowOf", "BitLocker recovery key of {host}").replace("{host}", sel.hostname || sel.agent_id) });
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelector("#v56-ops-wol-send")?.addEventListener("click", async () => {
        const mac = view.querySelector("#v56-ops-wol-mac")?.value || "";
        try {
          const sent = await fetchJson("/api/v56/rmm-agent/ops/wol", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ relay_agent_id: sel.agent_id, mac }) });
          showToast(t("v56OpsWolQueuedToast", "Wake-on-LAN Magic Packet relay queued on endpoint."));
          if (sent.command?.cmd_id) await followRmmToast(sel.agent_id, sent.command.cmd_id, t("v90WolSent", "The wake-up packet was sent to {mac}.").replace("{mac}", mac), false);
        } catch (e) { showToast(e.message, "err"); }
      });
    }
  }

  function injectInspectorRmmQuickActions() {
    const body = document.getElementById("insp-body") || document.getElementById("inspector");
    if (!body || !_rmmAgentsCache.length) return;
    const lblEl = body.querySelector("#f-label");
    if (!lblEl) {
      body.querySelector("#v56-insp-rmm-box")?.remove();
      return;
    }
    const lblVal = String(lblEl.value || "").trim().toLowerCase();
    // the selected device's own addresses (scraping the panel text also matched traceroute hops and merged devices)
    const selNode = window.LanMapApp?.getSelectedNode?.();
    const selNodeId = selNode?.id ? String(selNode.id) : "";
    const ipMatches = new Set((selNode?.ips || []).map((ip) => String(ip).toLowerCase()));
    const ag = (selNodeId && _rmmAgentsCache.find((a) => !a.revoked && String(a.linked_topology_node_id || "") === selNodeId))
      || _rmmAgentsCache.find((a) => !a.revoked && (
        (a.ip && ipMatches.has(String(a.ip).toLowerCase())) ||
        (a.source_ip && ipMatches.has(String(a.source_ip).toLowerCase())) ||
        (lblVal && String(a.hostname || "").toLowerCase() === lblVal)
      ));
    let box = body.querySelector("#v56-insp-rmm-box");
    if (!ag) {
      if (box) box.remove();
      return;
    }
    if (!box) {
      box = document.createElement("div");
      box.id = "v56-insp-rmm-box";
      box.style.cssText = "margin-bottom:10px;padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:6px;font-size:12px";
      body.insertBefore(box, body.firstChild);
    }
    const tel = ag.telemetry || {};
    const fmtUp = (sec) => {
      const s = Number(sec || 0);
      if (!s) return "—";
      const d = Math.floor(s / 86400);
      const h = Math.floor((s % 86400) / 3600);
      const m = Math.floor((s % 3600) / 60);
      const uD = t("v56UnitDayShort", "d");
      const uH = t("v56UnitHourShort", "h");
      const uM = t("v56UnitMinShort", "m");
      return d > 0 ? `${d}${uD} ${h}${uH}` : (h > 0 ? `${h}${uH} ${m}${uM}` : `${m}${uM}`);
    };
    const disks = (tel.disks || []).slice(0, 3);
    const loadTxt = tel.load_1m != null ? ` · ${t("v56LoadLbl", "Load")} ${tel.load_1m}` : "";
    const ramDetail = tel.mem_total_mb ? ` (${Number(tel.mem_used_mb) || 0}/${Number(tel.mem_total_mb) || 0} MB)` : "";
    box.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:6px">
        <strong style="display:inline-flex;align-items:center;gap:5px">${ico("shield", 13)} ${esc(t("v56RmmInspTitle", "Z9 Control Center RMM Agent"))}</strong>
        <span class="v24-pill ${ag.online ? "ok" : "warn"}" style="font-size:10px">${esc(ag.online ? t("v56OnlineLbl", "Online") : t("v56OfflineLbl", "Offline"))}</span>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px 8px;font-size:11.5px">
        <div><span class="hint" style="margin:0">CPU:</span> <strong>${tel.cpu_pct != null ? `${tel.cpu_pct}%` : "—"}</strong>${esc(loadTxt)}</div>
        <div><span class="hint" style="margin:0">${esc(t("v56RamLbl", "RAM"))}:</span> <strong>${tel.mem_pct != null ? `${tel.mem_pct}%` : "—"}</strong><span class="hint" style="margin:0;font-size:10px">${esc(ramDetail)}</span></div>
        <div><span class="hint" style="margin:0">${esc(t("v56UptimeLbl", "Uptime"))}:</span> <strong>${esc(fmtUp(tel.uptime_sec))}</strong></div>
        <div><span class="hint" style="margin:0">${esc(t("v56RmmPatches", "Pending Updates"))}:</span> <strong>${openUpdateCount(ag)}</strong>${Number(tel.security_updates || 0) > 0 && openUpdateCount(ag) > 0 ? ` <span class="v24-pill err" style="font-size:9.5px">${Number(tel.security_updates)} ${esc(t("v56SecShort", "sec"))}</span>` : ""}</div>
      </div>
      ${disks.length ? `<div style="display:flex;flex-wrap:wrap;gap:4px;font-size:10.5px">${disks.map((dk) => `<span class="badge" style="font-family:monospace">${esc(dk.mount)} ${dk.used_pct != null ? `${dk.used_pct}%` : ""}</span>`).join("")}</div>` : ""}
      <button type="button" class="btn xs primary" id="v56-insp-open-rmm">${ico("external", 12)} ${esc(t("v79ShowInRmm", "Show in RMM"))}</button>
    `;
    box.querySelector("#v56-insp-open-rmm")?.addEventListener("click", () => openRmmTabForAgent(ag.agent_id));
  }

  let _aiAssistantEnabled = false;
  async function checkAiAssistantEnabled() {
    try {
      const r = await fetchJson("/api/v45/ai/config");
      const cfg = (r && r.config) || r || {};
      _aiAssistantEnabled = Boolean(cfg.enabled);
      const det = document.getElementById("v64-ai-details");
      if (det) det.style.display = _aiAssistantEnabled ? "" : "none";
    } catch (_) {}
  }
  checkAiAssistantEnabled();

  // ── Boot & Observers ──────────────────────────────────────────────────────
  function refreshAll() {
    checkAiAssistantEnabled();
    injectStyles();
    mountMapFilterButton();
    applyMapFilters();
    renderFloorElevator();
    renderMultiWanSettingsCard();
    renderMultiWanStatsCard();
    renderCampusSettingsToggle();
    renderTlsSettingsCard();
    renderRustRmmCard();
    renderLangEditorCard();
    syncCampusTabVisibility();
    refreshRmmCache();
    refreshActiveIntegrations();
  }

  function boot() {
    injectStyles();
    wireIntegrationActivationToasts();
    syncCampusTabVisibility();
    syncRmmTabVisibility();
    refreshRmmCache();
    setTimeout(refreshAll, 750);
    const inspEl = document.getElementById("insp-body") || document.getElementById("inspector");
    if (inspEl) {
      let itmr = 0;
      new MutationObserver((muts) => {
        if (muts.every((m) => Array.from(m.addedNodes).concat(Array.from(m.removedNodes)).every((n) => n?.id === "v56-insp-rmm-box"))) return;
        clearTimeout(itmr);
        itmr = setTimeout(injectInspectorRmmQuickActions, 100);
      }).observe(inspEl, { childList: true, subtree: false });
    }
    const nl = document.getElementById("nodes-layer");
    if (nl) {
      let tmr = 0;
      new MutationObserver(() => {
        clearTimeout(tmr);
        tmr = setTimeout(applyMapFilters, 60);
      }).observe(nl, { childList: true });
    }
    document.getElementById("tab-map")?.addEventListener("click", () => setTimeout(() => { applyMapFilters(); renderFloorElevator(); }, 100));
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { renderMultiWanSettingsCard(); renderCampusSettingsToggle(); renderTlsSettingsCard(); renderRustRmmCard(); renderLangEditorCard(); }, 200));
    document.getElementById("tab-stats")?.addEventListener("click", () => setTimeout(renderMultiWanStatsCard, 200));
    ["tab-table", "tab-rack", "tab-ipam", "tab-zigbee", "tab-services", "tab-stats", "tab-audit", "tab-flows", "tab-tools", "tab-settings"].forEach((tid) => {
      document.getElementById(tid)?.addEventListener("click", () => setTimeout(renderFloorElevator, 60));
    });
  }

  window.LanMapV55 = {
    applyMapFilters,
    renderFloorElevator,
    openAutoMonitorSlide,
    closeAutoMonitorSlide,
    setCampusModeEnabled,
    renderCampusView,
    showToast,
    refreshLanguage: refreshAll,
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  window.LanMapHelp.registerTopic("campus", "v90HelpTCampus", "Campus", [["v58HelpCampus1", "Browse Sites, Buildings, and Floors with Dual-ISP WAN status badges and click any floor to jump straight to its architectural blueprint on the LAN Map."], ["v58HelpCampus2", "Switch to Risers, Cableways & Trunks to inspect inter-floor fiber links and vertical risers."]]);
})();;
