/* LAN NOC — RMM console: endpoint list & endpoint page, remote desktop/terminal/files, scripting, patching, enrollment, roles; Deep Control & App Store, card visibility; packet capture, private CA, app patching; session replay. lannoc-term.js (terminal emulator) loads just before it.
 *
 * Merged from the release-numbered modules lannoc-v55.js, lannoc-v59.js, lannoc-v62.js, lannoc-v63.js.
 * Each section below is one self-contained module (its own scope), kept in its original load order. */

/* ═══ formerly lannoc-v55.js ═══ */
/* LAN NOC v4.7 / Phase 14.1 — Enterprise Usability, Map UX, Multi-WAN & Wallboard Automation Monitor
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
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function uiConfirm(msg) {
    return window.LanMapUI?.confirm
      ? window.LanMapUI.confirm(msg, { danger: true })
      : Promise.resolve(window.confirm(msg));
  }

  function showToast(msg, kind = "ok") {
    let wrap = document.getElementById("v55-toast-wrap");
    if (!wrap) {
      wrap = document.createElement("div");
      wrap.id = "v55-toast-wrap";
      wrap.style.cssText = "position:fixed;right:18px;bottom:68px;z-index:9998;display:flex;flex-direction:column;gap:8px;pointer-events:none";
      document.body.appendChild(wrap);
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

    const ispRows = (cfg.isps || []).map((isp, idx) => `
      <div class="v55-isp-row" data-idx="${idx}" style="display:grid;grid-template-columns:1.2fr 1fr .9fr 1fr .6fr auto;gap:6px;align-items:center;padding:6px;border:1px solid var(--border);border-radius:8px;background:var(--surface)">
        <input type="text" class="v55-isp-name" value="${esc(isp.name || "")}" placeholder="HQ Primary Fiber" />
        <input type="text" class="v55-isp-carrier" value="${esc(isp.carrier || "")}" placeholder="Carrier / ISP" />
        <select class="v55-isp-role">
          <option value="primary" ${isp.role === "primary" ? "selected" : ""}>Primary</option>
          <option value="backup" ${isp.role === "backup" ? "selected" : ""}>Backup</option>
          <option value="active-active" ${isp.role === "active-active" ? "selected" : ""}>Active-Active</option>
          <option value="lte-5g" ${isp.role === "lte-5g" ? "selected" : ""}>LTE / 5G</option>
        </select>
        <input type="text" class="v55-isp-host" value="${esc(isp.probeHost || "1.1.1.1")}" placeholder="1.1.1.1" />
        <input type="text" class="v55-isp-site" value="${esc(isp.site || "")}" placeholder="Site" />
        <button type="button" class="btn xs danger v55-isp-del">✕</button>
      </div>
    `).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px">
          <h3 style="margin:0;display:inline-flex;align-items:center">${ico("globe", 16)}${esc(t("v55MwTitle", "Dual / Multi-ISP Redundant WAN"))}</h3>
          ${cfg.failoverActive ? `<span class="badge" style="background:#ef4444;color:#fff">FAILOVER ACTIVE</span>` : `<span class="badge">${(cfg.isps || []).length} ISP</span>`}
        </div>
        <label class="check-row"><input type="checkbox" id="v55-mw-en" ${cfg.enabled ? "checked" : ""}/> ${esc(t("v53PlugEnable", "Enable"))}</label>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v55MwHint", "Monitor 2+ WAN/ISP uplinks independently (Primary, Backup, Active-Active, or LTE/5G failover) with per-carrier latency, jitter, packet loss, and SLA tracking."))}</p>
      <div id="v55-isp-list" style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px">${ispRows || `<div class="hint">${esc(t("v55MwEmpty", "No ISP uplinks configured yet. Click + Add ISP to add Primary & Backup carriers."))}</div>`}</div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <button type="button" class="btn xs" id="v55-mw-add">+ ${esc(t("v55MwAddBtn", "Add ISP"))}</button>
        <button type="button" class="btn xs primary" id="v55-mw-save">${ico("save", 13)}${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v55-mw-probe">${ico("activity", 13)}${esc(t("v55MwProbeBtn", "Probe ISPs Now"))}</button>
        <span id="v55-mw-msg" class="hint" style="font-size:11.5px"></span>
      </div>
    `;

    const collectIsps = () => Array.from(card.querySelectorAll(".v55-isp-row")).map((row, idx) => ({
      id: `isp-${idx + 1}`,
      name: row.querySelector(".v55-isp-name")?.value?.trim() || `ISP ${idx + 1}`,
      carrier: row.querySelector(".v55-isp-carrier")?.value?.trim() || "",
      role: row.querySelector(".v55-isp-role")?.value || "primary",
      probeHost: row.querySelector(".v55-isp-host")?.value?.trim() || "1.1.1.1",
      probePort: 443,
      site: row.querySelector(".v55-isp-site")?.value?.trim() || "",
    }));

    card.querySelectorAll(".v55-isp-del").forEach((b) => b.addEventListener("click", () => b.closest(".v55-isp-row")?.remove()));
    card.querySelector("#v55-mw-add")?.addEventListener("click", () => {
      const list = card.querySelector("#v55-isp-list");
      const count = list.querySelectorAll(".v55-isp-row").length;
      if (count === 0) list.innerHTML = "";
      const row = document.createElement("div");
      row.className = "v55-isp-row";
      row.style.cssText = "display:grid;grid-template-columns:1.2fr 1fr .9fr 1fr .6fr auto;gap:6px;align-items:center;padding:6px;border:1px solid var(--border);border-radius:8px;background:var(--surface)";
      row.innerHTML = `
        <input type="text" class="v55-isp-name" value="${count === 0 ? "Primary Fiber" : "Backup 5G"}" placeholder="ISP Name" />
        <input type="text" class="v55-isp-carrier" value="" placeholder="Carrier" />
        <select class="v55-isp-role"><option value="primary" ${count === 0 ? "selected" : ""}>Primary</option><option value="backup" ${count > 0 ? "selected" : ""}>Backup</option><option value="active-active">Active-Active</option><option value="lte-5g">LTE / 5G</option></select>
        <input type="text" class="v55-isp-host" value="${count === 0 ? "1.1.1.1" : "8.8.8.8"}" placeholder="Probe Host" />
        <input type="text" class="v55-isp-site" value="" placeholder="Site" />
        <button type="button" class="btn xs danger v55-isp-del">✕</button>
      `;
      row.querySelector(".v55-isp-del")?.addEventListener("click", () => row.remove());
      list.appendChild(row);
    });
    card.querySelector("#v55-mw-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v55-mw-msg");
      try {
        await fetchJson("/api/v55/multi-wan/config", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({ enabled: Boolean(card.querySelector("#v55-mw-en")?.checked), isps: collectIsps() }),
        });
        if (msg) msg.textContent = "✓ Saved";
        renderMultiWanStatsCard();
      } catch (e) { if (msg) msg.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v55-mw-probe")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v55-mw-msg");
      if (msg) msg.textContent = "Probing…";
      try {
        const r = await fetchJson("/api/v55/multi-wan/probe", { method: "POST", headers: adminHeaders(), body: "{}" });
        const up = (r.isps || []).filter((x) => x.online).length;
        if (msg) msg.textContent = `✓ ${up}/${(r.isps || []).length} online${r.failoverActive ? " (FAILOVER ACTIVE)" : ""}`;
        renderMultiWanStatsCard();
      } catch (e) { if (msg) msg.textContent = `✕ ${e.message}`; }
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
        if (msg) msg.textContent = "✓ Saved";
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
        a.download = r.filename || `lannoc-incident-replay-${hrs}h.svg`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(u), 2000);
      } catch (_) {}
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
      const up = isp.online !== false;
      return `
        <div style="padding:10px 12px;border:1px solid ${up ? "rgba(34,197,94,.45)" : "rgba(239,68,68,.65)"};border-radius:10px;background:var(--surface)">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:4px">
            <strong style="font-size:12.5px">${esc(isp.name)}</strong>
            <span class="badge" style="background:${up ? "rgba(34,197,94,.18)" : "rgba(239,68,68,.22)"};color:${up ? "#4ade80" : "#f87171"}">${up ? "ONLINE" : "OFFLINE"}</span>
          </div>
          <div class="hint" style="font-size:11px;margin-bottom:6px">${esc(isp.carrier || isp.probeHost)} · ${esc(isp.role)}${isp.site ? ` · ${esc(isp.site)}` : ""}</div>
          <div style="display:flex;gap:12px;font-size:11.5px;flex-wrap:wrap">
            <span>RTT: <b>${isp.latencyMs != null ? `${isp.latencyMs}ms` : "—"}</b></span>
            <span>Jitter: <b>${isp.jitterMs != null ? `${isp.jitterMs}ms` : "—"}</b></span>
            <span>Loss: <b>${isp.lossPct ?? 0}%</b></span>
            <span>SLA: <b>${isp.slaPct ?? 100}%</b></span>
          </div>
        </div>
      `;
    }).join("");
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center">${ico("globe", 15)}${esc(t("v55MwTitle", "Dual / Multi-ISP Redundant WAN"))}</h3>
        ${cfg.failoverActive ? `<span class="badge" style="background:#ef4444;color:#fff">⚠ FAILOVER ACTIVE</span>` : `<span class="badge ok">Healthy</span>`}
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
            <span style="color:${h.status === "ok" ? "#22c55e" : "#ef4444"};font-weight:700">${h.status === "ok" ? "●" : "✕"}</span>
            <span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><b>${esc(h.flowName || "Flow")}</b> ${h.dryRun ? `<span class="hint">(dry)</span>` : ""}</span>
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
    view.querySelector("#v56-edit-risers")?.addEventListener("click", () => window.LanMapV43?.openRisersModal?.());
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
      card.dataset.v26Cat = "appearance";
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
            <div><strong>${esc(t("v56TlsActiveCert", "Active Certificate"))}:</strong> <code>${esc(cert.cn || (cert.sans || [])[0] || "—")}</code> <span class="v24-pill ${cert.expired ? "err" : ((cert.days_remaining ?? 99) < 30 ? "warn" : "ok")}" style="font-size:10.5px;margin-left:4px">${cert.source === "letsencrypt" ? "Let's Encrypt" : esc(t("v56TlsSourceCustom", "Custom SSL"))}${typeof cert.days_remaining === "number" ? ` · ${cert.days_remaining}d` : ""}</span></div>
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
      <p class="hint" style="margin:0">${esc(t("v56TlsDesc", "Configure a hostname/domain for LAN NOC, enable the built-in HTTPS listener, obtain free auto-renewing Let's Encrypt certificates (ACME HTTP-01), or import your own SSL/TLS certificate & private key."))}</p>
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
        <p class="hint" style="margin:0">${esc(t("v56TlsSelfDesc", "For a server reached by IP address or a LAN-only name (no public DNS, no port 80 from the internet). LAN NOC makes its own certificate for every IP address of this host, its host name, host.local and the names below. Browsers show a one-time warning until you trust the certificate; RMM agents installed with the commands from this page trust it through a pin. It is renewed automatically, with the same key, 30 days before it expires."))}</p>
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
            <span class="hint" style="margin:0">${esc(t("v56TlsAcmeEmail", "ACME Contact Email (expiry notices)"))}</span>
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
              <li><code>TCP 80 (External) → LAN NOC Host:${esc(httpPort)}</code> — ${esc(t("v56TlsGuidePort80", "Required for Let's Encrypt /.well-known/acme-challenge/ validation & automatic 60-day renewal."))}</li>
              <li><code>TCP 443 (External) → LAN NOC Host:${esc(httpsPort)}</code> — ${esc(t("v56TlsGuidePort443", "Required for clean https://your-domain/ browser access without a port number."))}</li>
            </ul>
          </div>
          <div><strong>3. ${esc(t("v56TlsGuideStep3", "Docker / Firewall"))}:</strong>
            <div style="font-family:monospace;font-size:11px;padding:6px 8px;border-radius:6px;background:var(--panel);border:1px solid var(--border);margin-top:4px">
              docker run -p 80:${esc(httpPort)} -p 443:${esc(httpsPort)} -v lannoc_data:/data ghcr.io/stsfin/lannoc:latest<br/>
              # Linux UFW: sudo ufw allow 80/tcp &amp;&amp; sudo ufw allow 443/tcp
            </div>
          </div>
          <div><strong>4. ${esc(t("v56TlsGuideStep4", "Behind a Reverse Proxy (Nginx / Caddy / Traefik)"))}:</strong> ${esc(t("v56TlsGuideStep4Desc", "If a reverse proxy already owns ports 80/443, either let the proxy handle TLS or forward /.well-known/acme-challenge/ to LAN NOC's HTTP port."))}</div>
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

    card.querySelector("#v56-tls-self-btn")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      const msg = card.querySelector("#v56-tls-self-msg");
      btn.disabled = true;
      if (msg) msg.textContent = t("v56TlsSelfWorking", "Creating certificate…");
      try {
        const names = String(card.querySelector("#v56-tls-self-names")?.value || "").split(/[\s,;]+/).filter(Boolean);
        const r = await fetchJson("/api/tls/self-signed", {
          method: "POST",
          headers: { ...adminHeaders(), "Content-Type": "application/json" },
          body: JSON.stringify({ names, enable_https: true, redirect_http: !!card.querySelector("#v56-tls-self-redirect")?.checked }),
        });
        if (r && r.ok === false) throw new Error(r.error || "failed");
        showToast(t("v56TlsSelfDone", "Self-signed certificate created. HTTPS is on: {url}").replace("{url}", r.https_url || ""));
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
        await fetchJson("/api/tls/config", {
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
        showToast(t("v56TlsSavedToast", "Domain & HTTPS settings saved."));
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
            return `<div style="display:flex;gap:8px;align-items:flex-start"><span class="v24-pill ${cls}" style="font-size:10.5px;flex-shrink:0">${!c.ok ? "FAIL" : (c.warn ? "WARN" : "OK")}</span><div><strong>${esc(c.label)}:</strong> ${esc(c.detail)}</div></div>`;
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
        await fetchJson("/api/tls/letsencrypt/issue", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            domain: card.querySelector("#v56-tls-domain")?.value || "",
            san_domains: card.querySelector("#v56-tls-sans")?.value || "",
            email: card.querySelector("#v56-tls-email")?.value || "",
            staging: Boolean(card.querySelector("#v56-tls-staging")?.checked),
          }),
        });
        showToast(t("v56TlsIssuedToast", "Let's Encrypt certificate issued & HTTPS activated!"));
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
        await fetchJson("/api/tls/import", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            cert_pem: card.querySelector("#v56-tls-cert-pem")?.value || "",
            key_pem: card.querySelector("#v56-tls-key-pem")?.value || "",
            chain_pem: card.querySelector("#v56-tls-chain-pem")?.value || "",
            passphrase: card.querySelector("#v56-tls-passphrase")?.value || "",
            enable_https: true,
          }),
        });
        showToast(t("v56TlsImportedToast", "Custom SSL certificate validated, imported & HTTPS activated!"));
        renderTlsSettingsCard();
      } catch (e) {
        if (msg) msg.innerHTML = `<span style="color:var(--danger,#ef4444)">${esc(e.message)}</span>`;
        showToast(e.message, "err");
      }
    });

    // Remove Certificate
    card.querySelector("#v56-tls-clear")?.addEventListener("click", async () => {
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
      listData = await fetchJson("/api/v56/rmm-agent/list", { headers: adminHeaders() });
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
        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding-top:6px;border-top:1px solid var(--border)">
          <span style="font-weight:600;font-size:12px">${esc(t("v56RmmWinPinLbl", "Windows Uninstall PIN (Tamper Protection)"))}</span>
          <span class="v24-pill ${(autoUpd.win_uninstall_pin_set || autoUpd.win_uninstall_pin_hash) ? "ok" : ""}" style="font-size:10.5px">${(autoUpd.win_uninstall_pin_set || autoUpd.win_uninstall_pin_hash) ? esc(t("v56RmmWinPinOn", "PIN Protected")) : esc(t("v56RmmWinPinOff", "Self-Removal Allowed"))}</span>
          <input id="v56-rmm-win-pin" type="password" placeholder="${esc(t("v56RmmWinPinKeepPh", "New PIN (leave empty to keep the current one)"))}" style="width:240px;font-size:11.5px" />
          ${(autoUpd.win_uninstall_pin_set || autoUpd.win_uninstall_pin_hash) ? `<button type="button" class="btn xs" id="v56-rmm-win-pin-clr">${esc(t("v56RmmWinPinClr", "Clear PIN"))}</button>` : ""}
        </div>
        <div class="hint" style="margin:0;font-size:11px">${esc(t("v56RmmWinPinHint", "If set, users attempting to uninstall the Windows agent locally are prompted for this PIN (hashed with SHA-256 in HKLM\\SOFTWARE\\LAN-NOC\\Agent). Server-signed Delete & Uninstall always works without the PIN."))}</div>
        ${autoUpd.last_checked_at ? `<div class="hint" style="margin:0;font-size:11px">${esc(t("v56RmmUpdLast", "Last GitHub check"))}: ${esc(autoUpd.last_checked_at)}</div>` : ""}
      </div>

      <details style="border:1px solid var(--border);border-radius:10px;padding:8px 12px;background:var(--panel2)">
        <summary style="cursor:pointer;font-weight:600;font-size:12.5px;display:flex;align-items:center;justify-content:space-between;gap:6px;list-style:none"><span style="display:inline-flex;align-items:center;gap:6px">${ico("info", 14)} ${esc(t("v56RmmGuideTitle", "RMM Agent Install & Security Manual (Linux systemd, Windows Service / GPO & Auto-Update)"))}</span><span class="hint" style="margin:0;font-size:11px;font-weight:500">${esc(t("v62ClickExpand", "Click to expand"))} ▾</span></summary>
        <div style="margin-top:8px;display:flex;flex-direction:column;gap:6px;font-size:12px;line-height:1.5">
          <div><strong>1. ${esc(t("v56RmmGuideS1", "Zero Inbound Ports"))}:</strong> ${esc(t("v56RmmGuideS1D", "Agents connect outbound-only over HTTPS to LAN NOC. No firewall ports need to be opened on managed endpoints (no WinRM or SSH required after enrollment)."))}</div>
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
          headers: adminHeaders(),
          body: JSON.stringify({ clear_win_uninstall_pin: true }),
        });
        showToast(t("v56RmmWinPinClearedToast", "Windows Uninstall PIN cleared — local self-removal is now allowed."));
        renderRustRmmCard();
      } catch (e) { showToast(e.message, "err"); }
    });

    card.querySelector("#v56-rmm-upd-save")?.addEventListener("click", async () => {
      try {
        const en = Boolean(card.querySelector("#v56-rmm-upd-en")?.checked);
        await fetchJson("/api/v56/rmm-agent/update-policy", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: en,
            win_show_tray_icon: Boolean(card.querySelector("#v56-rmm-win-tray")?.checked),
            win_tray_icon_path: card.querySelector("#v56-rmm-win-ico")?.value || "",
            win_uninstall_pin: card.querySelector("#v56-rmm-win-pin")?.value || "",
          }),
        });
        if (en) {
          await fetchJson("/api/v56/rmm-agent/update-check-github", { method: "POST", headers: adminHeaders(), body: "{}" }).catch(() => {});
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
      card.dataset.v26Cat = "appearance";
      card.dataset.settingsCat = "appearance";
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
            const parsed = JSON.parse(String(reader.result || "{}"));
            const targetLang = String(parsed.lang || selLang).toLowerCase();
            const ovObj = parsed.overrides && typeof parsed.overrides === "object" ? parsed.overrides : parsed;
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
        const h = await fetchJson(`/api/v56/rmm-agent/commands/history?agent_id=${encodeURIComponent(agentId)}&page=1&per_page=25`, { headers: rmmHeaders() });
        c = (h.commands || []).find((x) => x.cmd_id === cmdId) || null;
      } catch (_) { continue; }
      if (!c) continue;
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
    if (!win) { showToast(t("v68StepUpPopupBlocked", "The browser blocked the SSO window. Allow pop-ups for LAN NOC and try again."), "err"); return false; }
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
      showToast(res.error || t("v68StepUpSsoFailed", "SSO verification failed."), "err");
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
  // Remote Desktop on a Mac needs an agent with the Mac helper (reports the "mac-rd" feature).
  const macRdReady = (a) => (a?.features || []).includes("mac-rd");

  // The map device an endpoint belongs to: the one it was linked to, else the device with its IP.
  function mapNodeForAgent(a) {
    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    if (a?.linked_topology_node_id) {
      const n = nodes.find((x) => String(x.id) === String(a.linked_topology_node_id));
      if (n) return n;
    }
    const ip = String(a?.ip || "").trim();
    return ip ? nodes.find((x) => (x.ips || []).map(String).includes(ip)) || null : null;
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

  async function ensureRmmStepUp(actionLabel) {
    if (_rmmStepUpToken && Date.now() < _rmmStepUpExp) return true;
    let methods = { pin: true, sso: false, required: true };
    try { methods = await fetchJson("/api/v56/rmm-agent/step-up/methods", { headers: rmmHeaders() }); } catch (_) {}
    if (methods.required === false) return true; // no Admin PIN and no SSO configured: the server does not ask either
    if (methods.sso && !methods.pin) return stepUpViaSso(actionLabel);
    const pin = await (window.LanMapUI?.prompt
      ? window.LanMapUI.prompt(
          t("v56StepUpPrompt", "Step-Up Verification: Enter Admin PIN to authorize") + ` ${actionLabel}` + (methods.sso ? ` ${t("v68StepUpOrSso", "(leave empty to verify with SSO instead)")}` : ""),
          "",
          { title: t("v56StepUpTitle", "Admin PIN Verification Required"), inputType: "password" }
        )
      : Promise.resolve(window.prompt(`Enter Admin PIN to authorize ${actionLabel}:`) ?? null));
    if (pin === null) return false;
    if (methods.sso && !String(pin).trim()) return stepUpViaSso(actionLabel);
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

  // ── Remote file manager (lannoc_file_relay.py): this computer on the left, the endpoint on the right ──
  async function openRemoteFileManager(ag) {
    const label = `${t("v69FmTitle", "Files")} (${ag.hostname || ag.agent_id})`;
    const start = async () => fetchJson("/api/v56/rmm-agent/fs/start", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: ag.agent_id }) });
    if (!(await ensureRmmStepUp(label))) return;
    let res;
    try { res = await start(); }
    catch (e) {
      if (!String(e.message || "").toLowerCase().includes("step-up")) { showToast(e.message, "err"); return; }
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
      if (!r.ok) throw new Error(r.error || "Failed");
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
    el.innerHTML = `
      <style>
        .v69fm{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);gap:8px;align-items:stretch}
        .v69fm-col{border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;min-height:0;height:min(58vh,560px)}
        .v69fm-head{display:flex;gap:6px;align-items:center;padding:6px;border-bottom:1px solid var(--border);flex-wrap:wrap}
        .v69fm-head input{flex:1;min-width:120px;font-size:12px;padding:3px 6px}
        .v69fm-list{overflow:auto;flex:1;font-size:12.5px}
        .v69fm-row{display:grid;grid-template-columns:20px minmax(0,1fr) 72px 110px;gap:6px;padding:4px 8px;cursor:pointer;align-items:center;user-select:none}
        .v69fm-row:hover{background:var(--panel2)}
        .v69fm-row.sel{background:rgba(56,189,248,.18)}
        .v69fm-row span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .v69fm-row .sz,.v69fm-row .tm{color:var(--muted);font-size:11px;text-align:right}
        .v69fm-mid{display:flex;flex-direction:column;justify-content:center;gap:10px}
        .v69fm-mid .btn{font-size:18px;padding:8px 12px}
        @media (max-width:760px){.v69fm{grid-template-columns:1fr}.v69fm-mid{flex-direction:row;justify-content:center}.v69fm-col{height:40vh}}
      </style>
      <div class="v69fm">
        <div class="v69fm-col">
          <div class="v69fm-head"><strong style="font-size:12px">${ico("monitor", 12)} ${esc(t("v69FmLocal", "This computer"))}</strong>
            ${canPickDir ? `<button type="button" class="btn xs" id="v69fm-lpick">${esc(t("v69FmOpenFolder", "Open folder…"))}</button><button type="button" class="btn xs" id="v69fm-lup" title="${esc(t("v69FmUp", "Up"))}">↑</button>` : ""}
            <label class="btn xs" style="cursor:pointer">${esc(t("v69FmPickFiles", "Choose files…"))}<input type="file" id="v69fm-lfiles" multiple style="display:none"></label>
            <span class="hint" id="v69fm-lpath" style="margin:0;font-size:11px;flex-basis:100%"></span>
          </div>
          <div class="v69fm-list" id="v69fm-llist"></div>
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
          <div class="v69fm-list" id="v69fm-rlist"></div>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:8px">
        <progress id="v69fm-prog" max="1" value="0" style="flex:1;height:10px;display:none"></progress>
        <span class="hint" id="v69fm-st" style="margin:0;font-size:11.5px">${esc(t("v69FmConnecting", "Starting the file helper on the endpoint (can take 20–30 seconds)…"))}</span>
      </div>
      <div class="hint" style="font-size:11px;margin:0">${esc(canPickDir ? t("v69FmHint", "Click to select, Ctrl/Shift-click for several, double-click a folder to open it. Files are copied, never moved or deleted; every copy is written to the RMM audit log.") : (!window.isSecureContext ? t("v69FmHintHttp", "Opening local folders requires HTTPS (or localhost). Over plain HTTP, choose files to send and downloaded files go to your Downloads folder. Every copy is written to the RMM audit log.") : t("v69FmHintNoDir", "This browser cannot open local folders: choose files to send, and files you copy here go to your Downloads folder. Every copy is written to the RMM audit log.")))}</div>`;
    const status = (msg, err) => { const x = el.querySelector("#v69fm-st"); x.textContent = msg; x.style.color = err ? "var(--danger,#ef4444)" : ""; };
    const prog = el.querySelector("#v69fm-prog");

    // Selection that works like a file manager: click, Ctrl-click, Shift-click.
    const selectable = (list, rows, onOpen) => {
      let last = -1;
      list.querySelectorAll(".v69fm-row").forEach((row, i) => {
        row.addEventListener("click", (ev) => {
          if (ev.shiftKey && last >= 0) { const [a, b] = [Math.min(last, i), Math.max(last, i)]; list.querySelectorAll(".v69fm-row").forEach((r, j) => r.classList.toggle("sel", j >= a && j <= b)); }
          else if (ev.ctrlKey || ev.metaKey) row.classList.toggle("sel");
          else list.querySelectorAll(".v69fm-row").forEach((r) => r.classList.toggle("sel", r === row));
          last = i;
        });
        row.addEventListener("dblclick", () => onOpen(rows[i]));
      });
    };
    const rowHtml = (e) => `<div class="v69fm-row"><span>${e.dir ? "📁" : "📄"}</span><span title="${esc(e.name)}">${esc(e.name)}</span><span class="sz">${e.dir ? "" : fmtSize(e.size || 0)}</span><span class="tm">${esc(fmtTime(e.mtime))}</span></div>`;
    const sortEntries = (arr) => arr.slice().sort((a, b) => (b.dir - a.dir) || String(a.name).localeCompare(String(b.name), undefined, { numeric: true, sensitivity: "base" }));

    // Remote column
    let rDir = "", rEntries = [];
    const rList = el.querySelector("#v69fm-rlist");
    let connected = false;
    const loadRemote = async (dir) => {
      status(connected ? t("v69FmLoading", "Loading…") : t("v69FmConnecting", "Starting the file helper on the endpoint (can take 20–30 seconds)…"));
      try {
        const r = dir ? await rq("list", { path: dir }) : await rq("roots");
        connected = true;
        rDir = dir || "";
        rEntries = sortEntries(r.entries || []);
        el.querySelector("#v69fm-rpath").value = rDir;
        rList.innerHTML = rEntries.map(rowHtml).join("") || `<div class="hint" style="padding:10px">${esc(t("v69FmEmpty", "Empty folder"))}</div>`;
        selectable(rList, rEntries, (e) => { if (e.dir) loadRemote(rDir ? joinPath(rDir, e.name) : e.name); });
        status(rDir ? `${rEntries.length} ${t("v69FmItems", "items")}` : t("v69FmReady", "Connected. Double-click a drive or folder to open it."));
      } catch (e) {
        const waiting = !connected && /not connected yet|did not answer/i.test(e.message);
        if (!waiting) status(e.message, true);
        if (waiting && alive) setTimeout(() => alive && loadRemote(dir), 3000);
      }
    };
    el.querySelector("#v69fm-rup").addEventListener("click", () => loadRemote(parentOf(rDir)));
    el.querySelector("#v69fm-rgo").addEventListener("click", () => loadRemote(el.querySelector("#v69fm-rpath").value.trim()));
    el.querySelector("#v69fm-rpath").addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); loadRemote(ev.target.value.trim()); } });
    el.querySelector("#v69fm-rmk").addEventListener("click", async () => {
      if (!rDir) { status(t("v69FmOpenFirst", "Open a remote folder first."), true); return; }
      const name = (prompt(t("v69FmNewFolderQ", "Name of the new folder:")) || "").trim();
      if (!name || /[\\/]/.test(name)) return;
      try { await rq("mkdir", { path: joinPath(rDir, name) }); loadRemote(rDir); } catch (e) { status(e.message, true); }
    });

    // Local column: a folder opened with the File System Access API, or files picked with the file input.
    let lDirStack = [], lEntries = [], pickedFiles = [];
    const lList = el.querySelector("#v69fm-llist");
    const renderLocal = () => {
      el.querySelector("#v69fm-lpath").textContent = lDirStack.length ? lDirStack.map((h) => h.name).join(" / ") : (pickedFiles.length ? t("v69FmPicked", "Chosen files") : t("v69FmNoLocal", "Open a folder or choose files."));
      lList.innerHTML = lEntries.map(rowHtml).join("");
      selectable(lList, lEntries, async (e) => {
        if (e.dir && e.handle) { lDirStack.push(e.handle); await loadLocal(); }
      });
    };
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
    el.querySelector("#v69fm-lup")?.addEventListener("click", async () => { if (lDirStack.length > 1) { lDirStack.pop(); await loadLocal(); } });
    el.querySelector("#v69fm-lfiles").addEventListener("change", (ev) => {
      pickedFiles = [...ev.target.files];
      lDirStack = [];
      lEntries = sortEntries(pickedFiles.map((f) => ({ name: f.name, dir: false, size: f.size, mtime: Math.floor(f.lastModified / 1000), file: f })));
      renderLocal();
      lList.querySelectorAll(".v69fm-row").forEach((r) => r.classList.add("sel"));
    });
    const selected = (list, entries) => [...list.querySelectorAll(".v69fm-row")].map((r, i) => (r.classList.contains("sel") ? entries[i] : null)).filter(Boolean);

    let busy = false;
    const guard = async (fn) => { if (busy) return; busy = true; prog.style.display = ""; try { await fn(); } finally { busy = false; prog.style.display = "none"; } };

    // → this computer to the endpoint
    el.querySelector("#v69fm-up").addEventListener("click", () => guard(async () => {
      const files = selected(lList, lEntries).filter((e) => !e.dir);
      if (!files.length) { status(t("v69FmSelectLocal", "Select one or more files on the left first (folders are not copied)."), true); return; }
      if (!rDir) { status(t("v69FmOpenFirst", "Open a remote folder first."), true); return; }
      const clash = files.filter((f) => rEntries.some((r) => r.name.toLowerCase() === f.name.toLowerCase()));
      if (clash.length && !confirm(t("v69FmOverwriteQ", "These already exist in the remote folder and will be replaced:") + "\n" + clash.map((f) => f.name).join("\n"))) return;
      let done = 0;
      for (const e of files) {
        const f = e.file || (await e.handle.getFile());
        const target = joinPath(rDir, e.name);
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
      const files = selected(rList, rEntries).filter((e) => !e.dir);
      if (!files.length) { status(t("v69FmSelectRemote", "Select one or more files on the right first (folders are not copied)."), true); return; }
      const dir = lDirStack[lDirStack.length - 1];
      let done = 0;
      for (const e of files) {
        const src = joinPath(rDir, e.name);
        let writable = null, parts = [];
        if (dir) {
          let exists = false;
          try { await dir.getFileHandle(e.name); exists = true; } catch (_) {}
          if (exists && !confirm(t("v69FmLocalOverwriteQ", "Replace the file on this computer?") + "\n" + e.name)) continue;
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
            if (r.eof || !bytes.length || !alive) break;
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
    loadRemote("");
  }
  window.LanMapV55 = Object.assign(window.LanMapV55 || {}, { openRemoteFileManager });

  async function openLinuxPtyTerminal(ag) {
    const okStep = await ensureRmmStepUp(`Web Terminal (${ag.hostname || ag.agent_id})`);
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
      if (String(e.message || "").toLowerCase().includes("step-up")) {
        _rmmStepUpToken = "";
        _rmmStepUpExp = 0;
        const okRetry = await ensureRmmStepUp(`Web Terminal (${ag.hostname || ag.agent_id})`);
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
    // Keystrokes: queued and sent in order, one request at a time.
    let pending = "";
    let sending = false;
    const flush = async () => {
      if (sending) return;
      sending = true;
      try {
        while (pending && active) {
          const data = pending.slice(0, 8000);
          pending = pending.slice(data.length);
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
        if (active) fetchJson("/api/v56/rmm-agent/pty/input", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: sid, resize: { cols, rows } }) }).catch(() => {});
      }, 150);
    };
    const cleanup = async () => {
      if (!active) return;
      active = false;
      clearTimeout(resizeTmr);
      term?.dispose();
      _rmmStepUpToken = "";
      _rmmStepUpExp = 0;
      try { await fetchJson("/api/v56/rmm-agent/pty/stop", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ session_id: sid }) }); } catch (_) {}
    };
    const modal = window.LanMapUI?.openModal?.({ title: `${t("v56PtyTitle", "Web Terminal")} — ${ag.hostname || ag.agent_id}`, icon: "terminal", maxWidth: "1140px", content: bodyEl, onClose: cleanup });
    bodyEl.querySelector("#v69-pty-files")?.addEventListener("click", () => openRemoteFileManager(ag));
    const termHost = bodyEl.querySelector("#v56-pty-term");
    const term = window.LanMapTerm?.create(termHost, { onData: sendData, onResize: sendSize });
    if (!term) { showToast("Terminal module missing", "err"); return; }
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
    (async () => {
      while (active) {
        try {
          const p = await fetchJson(`/api/v56/rmm-agent/pty/poll?session_id=${encodeURIComponent(sid)}&since_seq=${lastSeq}&wait=20`, { headers: rmmHeaders() });
          if (!active) break;
          const chunks = Array.isArray(p.chunks) ? p.chunks : [];
          if (chunks.length && !connected) { connected = true; term.write("\x1b[2J\x1b[H"); setSt("ok", t("v56PtyConnected", "Connected")); }
          for (const ch of chunks) term.write(ch.data ?? ch.text ?? "");
          if (typeof p.last_seq === "number" && p.last_seq > lastSeq) lastSeq = p.last_seq;
          if (p.status === "failed") {
            const why = String(p.error || "");
            const msg = why.includes("NO_PYTHON_MAC") ? t("v73PtyNoPyMac", "This Mac has no python3, which the Web Terminal needs (its agent was installed before the LAN NOC installer set it up). Install it from here: Apple's Command Line Tools are installed through the agent, which takes a few minutes. Then open the terminal again.")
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
            break;
          }
          if (p.stop || p.status === "ended" || p.status === "idle_timeout") {
            setSt("warn", p.status === "idle_timeout" ? t("v56PtyIdle", "Closed after inactivity") : t("v56PtyEnded", "Session ended"));
            term.write(`\r\n\x1b[90m[${p.status === "idle_timeout" ? t("v56PtyIdle", "Closed after inactivity") : t("v56PtyEnded", "Session ended")}]\x1b[0m\r\n`);
            active = false;
            break;
          }
        } catch (_) {
          await new Promise((r) => setTimeout(r, 1500));
        }
      }
    })();
  }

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
    if (!term) { setSt("err", "Terminal module missing"); return { cleanup() {}, fit() {}, focus() {} }; }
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
          if (!String(e.message || "").toLowerCase().includes("step-up")) throw e;
          _rmmStepUpToken = ""; _rmmStepUpExp = 0;
          if (!(await ensureRmmStepUp(`${shell === "powershell" ? "PowerShell" : "cmd"} (${ag.hostname || ag.agent_id})`))) throw new Error(t("v56PtyNoSession", "Could not start the terminal session."));
          res = await fetchJson("/api/v56/rmm-agent/pty/start", { method: "POST", headers: rmmHeaders(), body });
        }
        sid = res.session_id || "";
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
              : (p.status === "idle_timeout" ? t("v56PtyIdle", "Closed after inactivity") : t("v56PtyEnded", "Session ended"));
            setSt(failed ? "err" : "warn", failed ? t("v70PtyFailed", "Could not start") : txt);
            term.write(`\r\n\x1b[${failed ? 31 : 90}m[${txt}]\x1b[0m\r\n`);
            if (failed && p.error) term.write(`\x1b[90m${String(p.error).replace(/\n/g, "\r\n")}\x1b[0m\r\n`);
            active = false;
            restartBtn.style.display = "";
            break;
          }
        } catch (_) { await new Promise((r) => setTimeout(r, 1500)); }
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
    panel.hidden = true;
    panel.style.cssText = "flex:0 0 360px;max-width:42vw;display:flex;flex-direction:column;gap:6px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);padding:8px;font-size:11.5px;min-height:0;max-height:min(68vh,640px)";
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
      lines.push(`${t("v73TmTasks", "Tasks")}: ${sm.tasks ?? (data.processes || []).length}   ${t("v73TmCpu", "CPU")}: ${sm.cpu_pct != null ? Number(sm.cpu_pct).toFixed(1) + "%" : "—"}${sm.cores ? ` (${sm.cores} cores)` : ""}`);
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
        await fetchJson("/api/v56/rmm-agent/ops/processes", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: ag.agent_id }) });
        for (let i = 0; i < 20 && open && panel.isConnected; i++) {
          await sleep(i < 3 ? 700 : 1500);
          const r = await fetchJson(`/api/v56/rmm-agent/ops/processes?agent_id=${encodeURIComponent(ag.agent_id)}`, { headers: rmmHeaders() });
          if (r.at && r.at !== lastAt) { lastAt = r.at; data = r; msgEl.textContent = ""; render(); break; }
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
      panel.hidden = !open;
      btn.setAttribute("aria-expanded", String(open));
      btn.classList.toggle("primary", open);
      if (typeof onLayout === "function") requestAnimationFrame(onLayout);
      if (open) tick(); else clearTimeout(timer);
    });
    return { close: () => { open = false; clearTimeout(timer); } };
  }

  async function openWindowsRemoteDesktop(ag) {
    const okStep = await ensureRmmStepUp(`Remote Desktop (${ag.hostname})`);
    if (!okStep) return;
    const needsConsent = !(ag.device_role === "server" && ag.rd_require_consent === false);
    const reason = needsConsent
      ? await (window.LanMapUI?.prompt
        ? window.LanMapUI.prompt(isMacAgent(ag) ? t("v76MacRdReasonPrompt", "Reason for the remote session (shown to the Mac user in the consent dialog):") : t("v56RdReasonPrompt", "Reason for remote session (shown to the Windows user in the consent dialog):"), "Remote support", { title: isMacAgent(ag) ? t("v76MacRdTitle", "Mac Remote Desktop") : t("v56RdTitle", "Windows Remote Desktop") })
        : Promise.resolve("Remote support"))
      : "Unattended server session";
    if (reason === null) return;
    let sess = null;
    try {
      const res = await fetchJson("/api/v56/rmm-agent/rd/start", {
        method: "POST",
        headers: rmmHeaders(),
        body: JSON.stringify({ agent_id: ag.agent_id, operator: _rmmActiveGroupId, reason }),
      });
      sess = res.session;
    } catch (e) {
      if (String(e.message || "").toLowerCase().includes("step-up")) {
        _rmmStepUpToken = "";
        _rmmStepUpExp = 0;
        const okRetry = await ensureRmmStepUp(`Remote Desktop (${ag.hostname})`);
        if (!okRetry) return;
        try {
          const res2 = await fetchJson("/api/v56/rmm-agent/rd/start", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: ag.agent_id, operator: _rmmActiveGroupId, reason }),
          });
          sess = res2.session;
        } catch (e2) { showToast(e2.message, "err"); return; }
      } else {
        showToast(e.message, "err");
        return;
      }
    }
    if (!sess) return;
    const sid = sess.session_id;
    let active = true;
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
          <label class="v69-rd-qlbl v78-rd-mon-wrap" hidden style="font-size:11.5px"><span>${esc(t("v78RdMonitor", "Monitor"))}</span>
            <select class="v56-rd-mon"></select>
          </label>
          <label class="v69-rd-qlbl" style="font-size:11.5px" title="${esc(t("v65RdQualityTip", "Higher quality sends a sharper, larger picture: smoother on a fast network, slower on a weak one."))}"><span>${esc(t("v65RdQuality", "Quality"))}</span>
            <select class="v56-rd-q">${[["low", t("v65RdQLow", "Low · fastest")], ["balanced", t("v65RdQBalanced", "Balanced")], ["high", t("v65RdQHigh", "High")], ["full", t("v65RdQFull", "Full resolution · slowest")]].map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("")}</select>
          </label>
          <button type="button" class="btn xs" id="v78-rd-zoom" title="${esc(t("v78RdZoomTip", "Toggle Fit to Window vs 1:1 native pixel zoom"))}">${esc(t("v78RdZoomFit", "Fit"))}</button>
          <button type="button" class="btn xs primary" id="v78-rd-clipsync" title="${esc(t("v78RdClipSyncTip", "Toggle automatic bidirectional clipboard sync"))}">${esc(t("v78RdClipSyncOn", "Clipboard: ON"))}</button>
          <button type="button" class="btn xs" id="v56-rd-fs">${ico("monitor", 12)} ${esc(t("v56RdFullscreen", "Fullscreen"))}</button>
          <button type="button" class="btn xs" id="v69-rd-files" ${(ag.features || []).includes("fs-helper") ? "" : "disabled"} title="${esc((ag.features || []).includes("fs-helper") ? t("v69FmBtnTip", "Browse this endpoint's files and copy files to and from it (requires Step-Up Admin PIN verification).") : t("v69FmNeedsUpdate", "This agent has no file manager yet. Update the agent first."))}">${ico("folder", 12)} ${esc(t("v69FmTitle", "Files"))}</button>
          <button type="button" class="btn xs" id="v56-rd-cad" title="Secure Attention Sequence" ${isMacAgent(ag) ? 'style="display:none"' : ""}>${esc(t("v56RdCad", "Send Ctrl+Alt+Del"))}</button>
          <button type="button" class="btn xs" id="v56-rd-fix-headless" style="display:none" title="${esc(t("v56RdFixHeadlessTip", "Attach disconnected RDP session to Console (tscon) and install Virtual Display Driver if no monitor is detected"))}">${ico("monitor", 12)} ${esc(t("v56RdFixHeadless", "Fix Headless Display"))}</button>
          <button type="button" class="btn xs" id="v56-rd-stop" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v56RdDisconnect", "Disconnect"))}</button>
        </div>
      </div>
      <div id="v56-rd-stage" tabindex="0" style="position:relative;background:#090d16;border:1px solid var(--border);border-radius:8px;min-height:360px;display:flex;align-items:center;justify-content:center;overflow:hidden;outline:none">
        <div id="v56-rd-ovl" style="display:none;position:absolute;top:0;left:50%;transform:translateX(-50%);z-index:3;padding:6px 10px 8px;border-radius:0 0 10px 10px;background:rgba(15,23,42,.88);color:#e2e8f0;font-size:12px;gap:8px;align-items:center;flex-wrap:nowrap;white-space:nowrap;opacity:0;transition:opacity .2s">
          <style>.v69-rd-qlbl{display:inline-flex!important;flex-direction:row!important;align-items:center;gap:5px;margin:0!important;padding:0;line-height:1;white-space:nowrap}.v78-rd-mon-wrap[hidden]{display:none!important}.v69-rd-qlbl span{margin:0}.v69-rd-qlbl select,#v56-rd-ovl .btn{margin:0!important;height:26px;box-sizing:border-box;font-size:12px;vertical-align:middle}.v69-rd-qlbl select{padding:0 6px;width:auto}</style>
          <label class="v69-rd-qlbl v78-rd-mon-wrap" hidden><span>${esc(t("v78RdMonitor", "Monitor"))}</span>
            <select class="v56-rd-mon"></select>
          </label>
          <label class="v69-rd-qlbl"><span>${esc(t("v65RdQuality", "Quality"))}</span>
            <select class="v56-rd-q">${[["low", t("v65RdQLow", "Low · fastest")], ["balanced", t("v65RdQBalanced", "Balanced")], ["high", t("v65RdQHigh", "High")], ["full", t("v65RdQFull", "Full resolution · slowest")]].map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("")}</select>
          </label>
          <button type="button" class="btn xs" id="v56-rd-ovl-cad" ${isMacAgent(ag) ? 'style="display:none"' : ""}>${esc(t("v56RdCad", "Send Ctrl+Alt+Del"))}</button>
          <button type="button" class="btn xs" id="v56-rd-ovl-exit">${esc(t("v65RdExitFs", "Exit fullscreen"))}</button>
        </div>
        <img id="v56-rd-img" alt="Remote Desktop" draggable="false" style="max-width:100%;max-height:68vh;cursor:default;display:none;user-select:none;-webkit-user-drag:none;object-fit:contain" />
        <div id="v56-rd-ph" class="hint" style="margin:24px">${esc(t("v56RdWaitingHint", "Waiting for endpoint frame stream (outbound HTTPS relay, zero inbound RDP ports) — this may take up to 20–30 seconds…"))}</div>
      </div>
      <div id="v56-rd-capnote" class="hint" style="display:none;margin:0;font-size:11.5px;color:var(--warn,#f59e0b)"></div>
      <div id="v76-rd-macguide" style="display:none;padding:10px 12px;border:1px solid var(--warn,#f59e0b);border-radius:10px;background:var(--panel-2);font-size:12.5px;line-height:1.45"></div>
      <div class="hint" id="v56-rd-keyhint" style="font-size:11px">${esc(t("v56RdKeysHint", "Click the remote screen and type: keys go straight to the remote computer. Ctrl+V pastes your clipboard there; text copied on the remote computer comes back to your clipboard."))}</div>
    `;
    // Input events are sent in order, one request at a time; typed characters are batched, pointer moves merged.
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
          try {
            await fetchJson("/api/v56/rmm-agent/rd/input", { method: "POST", headers: rmmHeaders(), body: JSON.stringify(Object.assign({ session_id: sid }, ev)) });
          } catch (e) { if (/not active/i.test(e.message || "")) inQ.length = 0; }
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
    const onRdKeyDown = (ev) => {
      if (!stageActive()) return;
      if (ev.target?.closest?.("#v56-rd-ovl")) return; // the quality bar in fullscreen
      if (ev.key === "Escape" && document.fullscreenElement) return; // let the browser leave fullscreen
      ev.stopPropagation(); // keys belong to the remote computer: no page shortcuts, Escape does not close the dialog
      if (["Shift", "Control", "Alt", "Meta", "AltGraph", "CapsLock", "NumLock", "Dead", "Unidentified"].includes(ev.key)) return;
      if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && ev.key.toLowerCase() === "v") return; // the paste event carries the text
      ev.preventDefault();
      // AltGr (@, €, {, ] on many European layouts) reaches the browser as Ctrl+Alt: a symbol means typed text,
      // a letter or digit means a shortcut such as Ctrl+Alt+T.
      const altGr = Boolean(ev.getModifierState?.("AltGraph")) || (ev.ctrlKey && ev.altKey && [...ev.key].length === 1 && !/^[a-z0-9]$/i.test(ev.key));
      if ([...ev.key].length === 1 && (altGr || (!ev.ctrlKey && !ev.altKey && !ev.metaKey))) { typeText(ev.key); return; }
      sendInput({ type: "key", key: ev.key, ctrl: ev.ctrlKey, alt: ev.altKey, shift: ev.shiftKey, meta: ev.metaKey });
    };
    const onRdPaste = (ev) => {
      if (!stageActive()) return;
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
    const cleanup = async () => {
      for (const k of Object.keys(termCtl)) { try { termCtl[k].cleanup(); } catch (_) {} delete termCtl[k]; }
      if (!active) return;
      active = false;
      window.removeEventListener("keydown", onRdKeyDown, true);
      document.removeEventListener("paste", onRdPaste);
      window.removeEventListener("mouseup", onRdMouseUp);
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
      const img = bodyEl.querySelector("#v56-rd-img");
      if (!img || !img.clientWidth || !img.clientHeight) return null;
      const rect = img.getBoundingClientRect();
      // object-fit:contain letterboxes the picture inside the element (fullscreen): map within the picture itself.
      const nw = img.naturalWidth || rect.width, nh = img.naturalHeight || rect.height;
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
    let isDragging = false;
    let dragBtn = 0;
    imgEl?.addEventListener("dragstart", (ev) => ev.preventDefault());
    imgEl?.addEventListener("contextmenu", (ev) => ev.preventDefault());
    imgEl?.addEventListener("mousedown", (ev) => {
      ev.preventDefault();
      stageEl()?.focus?.({ preventScroll: true });
      isDragging = true;
      dragBtn = ev.button || 0;
      sendMouse(ev, "mousedown", { btn: dragBtn });
    });
    const onRdMouseUp = (ev) => {
      if (!isDragging) return;
      isDragging = false;
      sendMouse(ev, "mouseup", { btn: dragBtn });
    };
    window.addEventListener("mouseup", onRdMouseUp);
    let lastMoveTs = 0;
    imgEl?.addEventListener("mousemove", (ev) => {
      const now = Date.now();
      if (now - lastMoveTs < 40) return;
      lastMoveTs = now;
      sendMouse(ev, "move");
    });
    imgEl?.addEventListener("wheel", (ev) => {
      ev.preventDefault();
      const pt = toScreen(ev);
      if (pt) sendInput(Object.assign({ type: "wheel", delta: ev.deltaY < 0 ? 120 : -120 }, pt));
    }, { passive: false });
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
    const syncRdMonitors = (mons, activeIdx) => {
      const list = Array.isArray(mons) ? mons : [];
      const show = list.length > 1;
      bodyEl.querySelectorAll(".v78-rd-mon-wrap").forEach((el) => { el.hidden = !show; });
      if (!show) return;
      const sig = list.map((m) => `${m.index}:${m.width}x${m.height}`).join("|");
      const monLbl = t("v78RdMonitor", "Monitor");
      if (sig !== rdMonitorsSig) {
        rdMonitorsSig = sig;
        const opts = list.map((m) => `<option value="${Number(m.index)}">${esc(monLbl)} ${Number(m.index) + 1} (${Number(m.width)}×${Number(m.height)})</option>`).join("");
        bodyEl.querySelectorAll(".v56-rd-mon").forEach((s) => { s.innerHTML = opts; });
      }
      bodyEl.querySelectorAll(".v56-rd-mon").forEach((s) => { s.value = String(Number(activeIdx || 0)); });
    };
    bodyEl.querySelectorAll(".v56-rd-mon").forEach((sel) => sel.addEventListener("change", () => {
      const idx = Number(sel.value || 0);
      bodyEl.querySelectorAll(".v56-rd-mon").forEach((s) => { s.value = String(idx); });
      sendInput({ type: "monitor", index: idx });
      stageEl()?.focus?.({ preventScroll: true });
    }));

    // Picture quality: remembered in this browser and sent to the endpoint when the session starts.
    let rdQuality = "balanced";
    try { rdQuality = localStorage.getItem("lanmap.rdQuality") || "balanced"; } catch (_) {}
    let rdQualitySent = false;
    let rdCodecSent = false;
    const setCodecPill = (label) => {
      const el = bodyEl.querySelector("#v78-rd-codec-pill");
      if (!el) return;
      el.textContent = label;
      el.style.display = label ? "" : "none";
    };
    const negotiateRdCodec = async () => {
      if (typeof VideoDecoder !== "function" || typeof VideoDecoder.isConfigSupported !== "function") return;
      const isLinuxHost = /linux/i.test(String(ag.os_name || ag.os || ""));
      try {
        if (!isLinuxHost) {
          const h264 = await VideoDecoder.isConfigSupported({ codec: "avc1.42E01F", optimizeForLatency: true });
          if (h264 && h264.supported) { sendInput({ type: "codec", codec: "h264" }); return; }
        }
        const vp9 = await VideoDecoder.isConfigSupported({ codec: "vp09.00.10.08", optimizeForLatency: true });
        if (vp9 && vp9.supported) { sendInput({ type: "codec", codec: "vp9" }); }
      } catch (_) {}
    };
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
    const rdStageDrop = bodyEl.querySelector("#v56-rd-stage");
    if (rdStageDrop) {
      rdStageDrop.addEventListener("dragover", (ev) => { ev.preventDefault(); rdStageDrop.style.outline = "2px dashed #38bdf8"; });
      rdStageDrop.addEventListener("dragleave", () => { rdStageDrop.style.outline = "none"; });
      rdStageDrop.addEventListener("drop", async (ev) => {
        ev.preventDefault();
        rdStageDrop.style.outline = "none";
        const files = Array.from(ev.dataTransfer?.files || []);
        if (!files.length) return;
        if (!(ag.features || []).includes("fs-helper")) {
          showToast(t("v69FmNeedsUpdate", "This agent has no file manager yet. Update the agent first."), "err");
          return;
        }
        const f = files[0];
        if (f.size > 25 * 1024 * 1024) { showToast("Max drag-and-drop file size is 25 MB", "err"); return; }
        showToast(t("v78RdDropOpenFm", "Opening File Manager to transfer {name}…").replace("{name}", f.name), "ok");
        openRemoteFileManager(ag);
      });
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
    document.addEventListener("fullscreenchange", () => {
      const img = bodyEl.querySelector("#v56-rd-img");
      const stage = bodyEl.querySelector("#v56-rd-stage");
      if (ovl) {
        ovl.style.display = document.fullscreenElement === stage ? "flex" : "none";
        if (document.fullscreenElement === stage) showOvl();
      }
      if (img && !document.fullscreenElement) Object.assign(img.style, { width: "", height: "", maxWidth: "100%", maxHeight: "68vh" });
      if (stage && !document.fullscreenElement) Object.assign(stage.style, { borderRadius: "8px", border: "1px solid var(--border)" });
    });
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
            <span id="v56-hf-pct" class="badge">15%</span>
          </div>
          <div style="height:8px;border-radius:999px;background:rgba(148,163,184,.2);overflow:hidden">
            <div id="v56-hf-bar" style="width:15%;height:100%;background:var(--accent,#38bdf8);transition:width .35s ease"></div>
          </div>
          <pre id="v56-hf-out" style="margin:0;padding:8px 10px;border-radius:8px;background:#090d16;border:1px solid var(--border);font-size:11px;max-height:190px;overflow:auto;white-space:pre-wrap;color:#cbd5e1">${esc(t("v56RdFixQueued", "Command queued — waiting for next agent check-in…"))}</pre>
          <div id="v56-hf-done" class="hint" style="display:none;margin:0;padding:8px 10px;border-radius:8px;border:1px solid rgba(34,197,94,.45);background:rgba(34,197,94,.10);color:#4ade80;font-size:12px;font-weight:600"></div>
          <div style="display:flex;justify-content:flex-end;gap:8px">
            <button type="button" class="btn xs primary" id="v56-hf-reconn" style="display:none">${ico("monitor", 12)} ${esc(t("v56RdFixReconnect", "Reconnect Remote Desktop"))}</button>
            <button type="button" class="btn xs" id="v56-hf-close">${esc(t("closeBtn", "Close"))}</button>
          </div>
        `;
        let hfTmr = 0;
        const hfModal = window.LanMapUI?.openModal?.({
          title: `${t("v56RdFixTitle", "Fix Headless Display")} — ${ag.hostname}`,
          icon: "monitor",
          maxWidth: "560px",
          content: pb,
          onClose: () => { if (hfTmr) { clearInterval(hfTmr); hfTmr = 0; } },
        });
        pb.querySelector("#v56-hf-close")?.addEventListener("click", () => hfModal?.close?.());
        pb.querySelector("#v56-hf-reconn")?.addEventListener("click", async () => {
          hfModal?.close?.();
          await cleanup();
          window.LanMapUI?.closeModal?.(modal);
          setTimeout(() => openWindowsRemoteDesktop(ag), 250);
        });
        let step = 15;
        const lblEl = pb.querySelector("#v56-hf-lbl");
        const pctEl = pb.querySelector("#v56-hf-pct");
        const barEl = pb.querySelector("#v56-hf-bar");
        const outEl = pb.querySelector("#v56-hf-out");
        const doneEl = pb.querySelector("#v56-hf-done");
        const recBtn = pb.querySelector("#v56-hf-reconn");
        hfTmr = setInterval(async () => {
          try {
            const d = await fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() });
            const c = (d.commands || []).find((x) => x.cmd_id === cmdId);
            step = Math.min(92, step + 9);
            if (barEl) barEl.style.width = step + "%";
            if (pctEl) pctEl.textContent = step + "%";
            if (c && (c.stdout || c.stderr) && outEl) {
              outEl.textContent = (c.stdout || c.stderr || "").trim();
            }
            if (c && (c.status === "completed" || c.status === "failed" || c.status === "timed_out")) {
              clearInterval(hfTmr); hfTmr = 0;
              const ok = c.status === "completed";
              if (barEl) { barEl.style.width = "100%"; barEl.style.background = ok ? "#22c55e" : "#ef4444"; }
              if (pctEl) { pctEl.textContent = ok ? "100% ✓" : c.status; pctEl.className = "badge " + (ok ? "ok" : "err"); }
              if (lblEl) lblEl.textContent = ok ? t("v56RdFixDone", "Headless display fix finished! Click Reconnect Remote Desktop below.") : t("v56RdFixFailed", "Headless display fix reported an error — check output below.");
              if (doneEl && ok) {
                doneEl.textContent = t("v56RdFixDone", "Headless display fix finished! Click Reconnect Remote Desktop below.");
                doneEl.style.display = "block";
              }
              if (recBtn) recBtn.style.display = "";
            }
          } catch (_) {}
        }, 2500);
        setTimeout(() => { if (hfTmr) { clearInterval(hfTmr); hfTmr = 0; if (recBtn) recBtn.style.display = ""; } }, 180000);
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
      const cfgCodec = codecName === "vp9" ? "vp09.00.10.08" : "avc1.42E01F";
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
    (async () => {
      while (active) {
        try {
          const tPoll0 = performance.now();
          const p = await fetchJson(`/api/v56/rmm-agent/rd/poll?session_id=${encodeURIComponent(sid)}&since_frame=${frameSeq}&since_clip=${clipSeq}&wait=15`, { headers: rmmHeaders() });
          if (!active) break;
          const pollMs = performance.now() - tPoll0;
          const stEl = bodyEl.querySelector("#v56-rd-status");
          if (p.width) screenW = p.width;
          if (p.height) screenH = p.height;
          const gotNewFrame = typeof p.frame_seq === "number" && p.frame_seq > frameSeq;
          if (typeof p.frame_seq === "number") frameSeq = p.frame_seq;
          if (p.frame_b64 && imgEl) {
            const im = await drawImgFromB64(p.frame_b64);
            if (im && rdCompCtx) {
              if (rdCompCv.width !== im.naturalWidth || rdCompCv.height !== im.naturalHeight) {
                rdCompCv.width = im.naturalWidth; rdCompCv.height = im.naturalHeight;
              }
              rdCompCtx.drawImage(im, 0, 0);
              rdHasKeyframe = true;
            }
            imgEl.src = `data:image/jpeg;base64,${p.frame_b64}`;
            imgEl.style.display = "block";
            setCodecPill("JPEG");
            const ph = bodyEl.querySelector("#v56-rd-ph");
            if (ph) ph.style.display = "none";
          } else if (Array.isArray(p.tiles) && p.tiles.length && rdHasKeyframe && rdCompCtx && imgEl) {
            const decoded = await Promise.all(p.tiles.map(async (tl) => ({ tl, im: await drawImgFromB64(tl.b64) })));
            for (const { tl, im } of decoded) {
              if (im) rdCompCtx.drawImage(im, Number(tl.x || 0), Number(tl.y || 0), Number(tl.w || im.naturalWidth), Number(tl.h || im.naturalHeight));
            }
            imgEl.src = rdCompCv.toDataURL("image/jpeg", 0.92);
            imgEl.style.display = "block";
            setCodecPill("Tiles");
          } else if (p.video_chunk_b64) {
            const dec = ensureWebCodecsDecoder(p.video_codec || "h264");
            if (dec) {
              try {
                const bin = Uint8Array.from(atob(p.video_chunk_b64), (c) => c.charCodeAt(0));
                dec.decode(new EncodedVideoChunk({ type: p.video_keyframe ? "key" : "delta", timestamp: performance.now() * 1000, data: bin }));
                setCodecPill((p.video_codec || "h264") === "vp9" ? "VP9" : "H.264");
              } catch (_) {}
            }
          } else if (frameSeq <= 0 && fixBtn && !isMacAgent(ag) && (Date.now() - rdStartTs) > 15000) {
            fixBtn.style.display = "";
          }
          // Adaptive quality step-down when WAN frame RTT is consistently slow (>1.8s for 3 frames)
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
                ? t("v76MacPermScreen", "Screen Recording: lets LAN NOC see the screen.")
                : t("v76MacPermAx", "Accessibility: lets LAN NOC move the mouse and type.");
              guideEl.innerHTML = `
                <div style="font-weight:700;margin-bottom:6px">${ico("shield", 13)} ${esc(t("v76MacGuideTitle", "The Mac user has to allow LAN NOC once"))}</div>
                <div style="margin-bottom:6px">${esc(t("v76MacGuideIntro", "macOS only lets a program see the screen and control the mouse after someone at the Mac allows it. Nobody can do this remotely. Talk the user through these steps (on the phone, for example):"))}</div>
                <ol style="margin:0 0 6px 18px;padding:0;line-height:1.55">
                  <li>${esc(t("v76MacGuide1", "Open the Apple menu > System Settings > Privacy & Security (on macOS 12 and older: System Preferences > Security & Privacy > Privacy)."))}</li>
                  ${macPerm.map((perm) => `<li>${esc(t("v76MacGuide2", "Open {0} and switch on lannoc-agent.").replace("{0}", perm === "screen" ? t("v76MacPermScreenName", "Screen Recording") : t("v76MacPermAxName", "Accessibility")))} <span class="hint" style="margin:0">(${esc(step(perm))})</span></li>`).join("")}
                  <li>${esc(t("v76MacGuide3", "If lannoc-agent is not in the list: click +, press Cmd+Shift+G, type /usr/local/bin/lannoc-agent and click Open."))}</li>
                  <li>${esc(t("v76MacGuide4", "If macOS asks to quit and reopen the app, choose Later. LAN NOC notices the change by itself within a few seconds and the picture appears."))}</li>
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
          if (stEl) {
            if (p.status === "active") {
              stEl.className = "v24-pill ok"; stEl.textContent = t("v56RdConnected", "Connected");
              if (!rdQualitySent) { rdQualitySent = true; if (rdQuality !== "balanced") sendInput({ type: "quality", level: rdQuality }); }
              if (!rdCodecSent) { rdCodecSent = true; negotiateRdCodec(); }
            }
            else if (p.status === "denied") { stEl.className = "v24-pill err"; stEl.textContent = t("v56RdDenied", "Denied by user"); active = false; }
            else if (p.status === "locked") {
              stEl.className = "v24-pill err"; stEl.textContent = t("v56RdLockedPill", "Nobody to approve"); active = false;
              showToast(t("v56RdLockedMsg", "The computer is locked or nobody is signed in, so nobody can approve the session. To reach the sign-in screen, set the agent to Server with unattended access and consent off."), "err");
            }
            else if (p.status === "ended" || p.stop) { stEl.className = "v24-pill"; stEl.textContent = t("v56RdEnded", "Session Ended"); active = false; }
          }
        } catch (_) {
          await new Promise((r) => setTimeout(r, 1500));
        }
      }
    })();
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

  async function refreshRmmCache() {
    try {
      const [listRes, scrRes, grpRes, schRes, flRes, custRes, onbRes, ugrpRes, lgRes, catRes, prbRes, rolesRes, rollRes] = await Promise.all([
        fetchJson("/api/v56/rmm-agent/list", { headers: adminHeaders() }),
        fetchJson("/api/v56/rmm-agent/scripts", { headers: adminHeaders() }),
        fetchJson("/api/v56/rmm-agent/groups", { headers: adminHeaders() }).catch(() => ({ groups: [] })),
        fetchJson("/api/v56/rmm-agent/schedules", { headers: adminHeaders() }).catch(() => ({ schedules: [] })),
        fetchJson("/api/v41/flows", { headers: adminHeaders() }).catch(() => ({ flows: [] })),
        fetchJson("/api/v56/rmm-agent/customers", { headers: adminHeaders() }).catch(() => ({ customers: [] })),
        fetchJson("/api/v56/rmm-agent/onboarding", { headers: adminHeaders() }).catch(() => ({ rules: [] })),
        fetchJson("/api/v56/rmm-agent/user-groups", { headers: adminHeaders() }).catch(() => ({ groups: [] })),
        fetchJson("/api/v56/rmm-agent/log-alerts", { headers: adminHeaders() }).catch(() => ({ rules: [] })),
        fetchJson("/api/v59/software-catalog", { headers: adminHeaders() }).catch(() => ({ catalog: [] })),
        fetchJson("/api/v52/probe/list", { headers: adminHeaders() }).catch(() => ({ probes: [] })),
        fetchJson("/api/v56/rmm-agent/my-roles", { headers: rmmHeaders() }).catch(() => ({ restricted: false })),
        fetchJson("/api/v56/rmm-agent/rolling-runs", { headers: adminHeaders() }).catch(() => ({ runs: [] })),
      ]);
      _rmmAgentsCache = listRes.agents || [];
      _rmmCmdsCache = listRes.commands || [];
      _rmmScriptsCache = scrRes.scripts || [];
      _rmmGroupsCache = grpRes.groups || [];
      _rmmSchedsCache = schRes.schedules || [];
      _rmmFlowsCache = flRes.flows || [];
      _rmmCustomersCache = custRes.customers || [];
      _rmmOnboardingCache = onbRes.rules || [];
      _rmmUserGroupsCache = ugrpRes.groups || [];
      // Signed-in (Business Mode / SSO) users only get the roles their sign-in groups are mapped to; the
      // server enforces this, the dropdown just stops offering the others.
      _rmmMyRoles = rolesRes && rolesRes.restricted ? rolesRes : null;
      if (_rmmMyRoles && _rmmMyRoles.active && _rmmMyRoles.active !== _rmmActiveGroupId) {
        _rmmActiveGroupId = _rmmMyRoles.active;
        try { localStorage.setItem("lanmap_rmm_ugrp_v1", _rmmActiveGroupId); } catch (_) {}
      }
      _rmmLogAlertsCache = lgRes.rules || [];
      _rmmCatalogCache = catRes.catalog || [];
      _rmmProbesCache = Array.isArray(prbRes.probes) ? prbRes.probes : [];
      _rmmRollingRunsCache = Array.isArray(rollRes?.runs) ? rollRes.runs : [];
      try { localStorage.setItem(RMM_SEEN_KEY, _rmmAgentsCache.length > 0 ? "1" : "0"); } catch (_) {}
      syncRmmTabVisibility(_rmmAgentsCache.length);
      injectInspectorRmmQuickActions();
    } catch (_) {}
  }

  async function renderRmmTabView(skipFetch = false) {
    const view = document.getElementById("rmm-view");
    if (!view) return;
    if (!skipFetch) await refreshRmmCache();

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
      if (_rmmCustFilter && String(a.customer_id || "") !== _rmmCustFilter) return false;
      const tel = a.telemetry || {};
      const badSvcs = (tel.services || []).filter((s) => String(s.status || "").toLowerCase() !== "running").length;
      if (_rmmFilter === "online" && !a.online) return false;
      if (_rmmFilter === "offline" && a.online) return false;
      if (_rmmFilter === "updates" && Number(tel.pending_updates || 0) <= 0) return false;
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
        case "updates": return Number(tel.pending_updates || 0);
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
        case "updates": { const upd = Number(tel.pending_updates || 0); return `<td>${upd > 0 ? `<span class="v24-pill warn" style="font-size:10px">${upd}</span>` : "—"}</td>`; }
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
    const activeRollRuns = (_rmmRollingRunsCache || []).filter((r) => r.state === "running");
    const rollingBannerHtml = activeRollRuns.map((r) => {
      const steps = r.steps || [];
      const doneCnt = steps.filter((s) => s.status === "done").length;
      const pills = steps.map((s) => {
        const cls = s.status === "done" ? "ok" : (s.status === "failed" || s.status === "aborted" ? "err" : (s.status === "running" || s.status === "waiting_online" ? "warn" : ""));
        return `<span class="v24-pill ${cls}" style="font-size:10px" title="${esc(s.note || s.status)}">${esc(s.hostname)}: ${esc(s.status)}</span>`;
      }).join(" ");
      return `<div style="padding:10px 12px;border:1px solid rgba(56,189,248,0.45);border-radius:10px;background:rgba(14,165,233,0.08);display:flex;flex-direction:column;gap:6px;margin-bottom:8px">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <strong style="font-size:12.5px;display:inline-flex;align-items:center;gap:6px">${ico("refresh", 14)} ${esc(r.label || t("v78RollingActive", "Rolling cluster run"))} (${doneCnt}/${steps.length})</strong>
          <button type="button" class="btn xs v78-roll-abort" data-roll-id="${esc(r.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v78RollingAbort", "Abort"))}</button>
        </div>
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
      <div class="table-card" style="overflow-x:auto;min-width:0;max-width:100%">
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
                ${sel.pending_uninstall ? `<span class="v24-pill warn" style="font-size:10px">${esc(t("v56RmmUninstallingBadge", "Uninstalling…"))}</span>` : ""}
              </h2>
              <div class="hint" style="margin:4px 0 0">${esc(sel.os_version || `${sel.os}/${sel.arch}`)} · <code>${esc(sel.ip || sel.source_ip || "—")}</code> · ${esc(sel.device_role === "server" ? t("v75RoleServer", "Server") : t("v75RoleWorkstation", "Workstation"))}${sel.customer_name ? ` · ${esc(sel.customer_name)}` : ""}${sel.site ? ` · ${esc(sel.site)}` : ""}${sel.last_seen ? ` · ${esc(t("v56RmmLastSeen", "Last seen"))} ${esc(window.LanMapI18n?.formatTs?.(sel.last_seen) || String(sel.last_seen))}` : ""}</div>
              ${Array.isArray(tel.status_notes) && tel.status_notes.length ? `<div class="hint" style="margin:2px 0 0">${tel.status_notes.map((n) => esc(String(n))).join(" · ")}</div>` : ""}
              ${interactiveOld && !sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_remote_desktop") ? `<div class="hint" id="v67-interactive-old" style="margin:6px 0 0;color:var(--amber);display:flex;align-items:center;gap:6px">${ico("alert", 12)} ${esc(interactiveOldMsg)}</div>` : ""}
            </div>
            <div class="ep-actions">
              <button type="button" class="btn xs" id="v75-rmm-refresh" title="${esc(execOn || (sel.features || []).includes("report-now") ? t("v75RefreshTip2", "Reload this endpoint's data now and ask the agent for a fresh software inventory and update list.") : t("v75RefreshTipOld", "Reload this endpoint's latest data from the server. To also get a fresh software inventory and update list, update this agent."))}">${ico("refresh", 12)} ${esc(t("v24RefreshBtn", "Refresh"))}</button>
              ${(sel.os === "windows" || isMacAgent(sel)) && !sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_remote_desktop") ? `<button type="button" class="btn xs primary" id="v56-rmm-rd-btn" ${!execOn || interactiveOld || (isMacAgent(sel) && !macRdReady(sel)) ? "disabled" : ""} title="${esc(interactiveOld ? interactiveOldMsg : (isMacAgent(sel) && !macRdReady(sel)) ? t("v76MacRdNeedsUpdate", "Remote Desktop on a Mac needs the native LAN NOC agent v5.13.1 or newer. Update the agent first.") : isMacAgent(sel) ? t("v76MacRdBtnTip", "Show and control this Mac's screen. The first time, someone at the Mac has to allow Screen Recording and Accessibility; LAN NOC shows you the steps. Asks for the admin PIN.") : t("v56RdBtnTip", "Start a Zero-Trust outbound Windows Remote Desktop session (requires Step-Up Admin PIN verification)."))}">${ico("monitor", 12)} ${esc(t("v56RdBtn", "Remote Desktop"))}</button>` : ""}
              ${sel.os !== "windows" && !sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_remote_desktop") ? `<button type="button" class="btn xs primary" id="v56-rmm-pty-btn" ${!execOn || interactiveOld ? "disabled" : ""} title="${esc(interactiveOld ? interactiveOldMsg : t("v56RmmWebTermTip", "Open a terminal on this Linux or Mac endpoint. The agent connects out to LAN NOC, so no SSH port is needed. Asks for the admin PIN."))}">${ico("terminal", 12)} ${esc(t("v56RmmWebTermBtn", "Web Terminal"))}</button>` : ""}
              ${!sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v69-rmm-fm-btn" ${!execOn || (sel.os === "windows" && !(sel.features || []).includes("fs-helper")) ? "disabled" : ""} title="${esc(sel.os === "windows" && !(sel.features || []).includes("fs-helper") ? t("v69FmNeedsUpdate", "This agent has no file manager yet. Update the agent first.") : t("v69FmBtnTip", "Browse this endpoint's files and copy files to and from it (requires Step-Up Admin PIN verification)."))}">${ico("folder", 12)} ${esc(t("v69FmTitle", "Files"))}</button>` : ""}
              ${!sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v68-rmm-reboot" ${!execOn ? "disabled" : ""} title="${esc(execOn ? t("v68RebootTip", "Restart this computer (60 s delay). Needs a fresh Admin PIN or SSO sign-in.") : t("v68RebootNeedsExec", "Restart needs Remote Exec on this endpoint."))}">${ico("refresh", 12)} ${esc(t("v68RebootBtn", "Restart"))}</button>` : ""}
              ${hasRmmPerm("rmm_agent_admin") ? `<button type="button" class="btn xs" id="v68-rmm-log" title="${esc(t("v68LogEndpointTip", "Web Terminal recordings, script runs and Remote Desktop access for this endpoint"))}">${ico("play", 12)} ${esc(t("v68LogEndpointBtn", "Session log"))}</button>` : ""}
              ${hasRmmPerm("rmm_agent_admin") ? `<details class="ep-more">
                <summary class="btn xs" title="${esc(t("v75MoreTip", "Remote exec mode, revoke and uninstall"))}">${esc(t("v75More", "More"))} ▾</summary>
                <div class="ep-more-menu">
                  ${!sel.revoked && !sel.pending_uninstall ? `<button type="button" class="btn xs" id="v56-rmm-d-exec" title="${esc(execOn ? t("v56RmmLockRoTip", "Switch this endpoint back to Read-Only Telemetry mode — blocks all remote scripts, patch installs, and self-healing commands while keeping live monitoring active.") : t("v56RmmEnableExecTip", "Opt this endpoint in to signed remote script execution, patch installs, and self-healing commands (HMAC-SHA256 verified with 60s anti-replay)."))}">${execOn ? esc(t("v56RmmLockRo", "Lock Read-Only")) : esc(t("v56RmmEnableExec", "Allow Remote Exec"))}</button>` : ""}
                  ${!sel.revoked && !sel.pending_uninstall ? `<button type="button" class="btn xs ep-danger" id="v56-rmm-d-rev" title="${esc(t("v56RmmRevokeTip", "Immediately invalidate this agent's Bearer token and signing key on the server so it can no longer check in or run commands (requires re-enrollment to reconnect)."))}">${esc(t("v56RmmRevoke", "Revoke"))}</button>` : ""}
                  <button type="button" class="btn xs ep-danger" id="v56-rmm-d-del" title="${esc(t("v56RmmDelUninstTip", "Send a signed uninstall command to remove the agent from this computer (bypasses Windows Uninstall PIN) and delete it from LAN NOC."))}">${esc(sel.pending_uninstall ? t("v56RmmForceDel", "Force Delete") : t("v56RmmDelUninst", "Delete & Uninstall"))}</button>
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
              ["scripts", t("v75TabScripts", "Scripts"), ""],
              ["activity", t("v75TabActivity", "Activity"), ""],
              ["settings", t("v75TabSettings", "Settings"), ""]]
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
                  ${disks.length ? disks.map((d) => { const p = Number(d.used_pct) || 0; const tot = Number(d.total_gb) || 0; return `<div class="ep-disk"><code title="${esc(d.mount)}">${esc(d.mount)}</code>${epBar(p)}<span class="ep-disk-p ${pctLvl(p)}">${Math.round(p)}%</span><span class="ep-disk-s">${tot ? `${gb(tot * p / 100)} / ${gb(tot)} GB` : ""}</span></div>`; }).join("")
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
                        <span><span class="v24-pill ${al.severity === "critical" ? "err" : "warn"}" style="font-size:10px;margin-right:4px">${esc(al.severity)}</span><strong>${esc(al.title)}</strong>${al.message ? ` — ${esc(al.message)}` : ""}</span>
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
                      if (detectedV && (sel.serial_number || sel.serial)) {
                        const msg = t("v77WarrantyNeedsApi", "{vendor} detected — please configure API credentials in Settings").replace("{vendor}", detectedV);
                        const portal = w && w.portal_url && /^https?:\/\//i.test(w.portal_url) ? ` · <a href="${esc(w.portal_url)}" target="_blank" rel="noopener noreferrer" style="font-size:10.5px">${esc(t("v77WarrantyPortal", "Portal"))} ↗</a>` : "";
                        return kv(t("v77Warranty", "Warranty"), `<a href="#" id="v77-warranty-settings-link" style="color:var(--warn,#f59e0b);text-decoration:underline;font-size:11.5px">${esc(msg)}</a>${portal}${recheckBtn}`);
                      }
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
                    ${kv(t("v75LanMap", "LAN map device"), sel.linked_topology_node_id ? esc(sel.linked_topology_node_label || sel.linked_topology_node_id) : "")}
                    ${kv(t("v75AgentId", "Agent ID"), `<code style="font-size:10.5px">${esc(sel.agent_id)}</code>`)}
                  </dl>
                </div>
              </div>
            </div>
          </div>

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
                  <option value="Information">Information</option>
                </select>
                <input id="v56-we-id" type="text" placeholder="${esc(t("v56WinEvtIdPh", "Event ID (e.g. 7034)"))}" style="width:130px;font-family:monospace" />
                <input id="v56-we-q" type="search" placeholder="${esc(t("v56WinEvtSearchPh", "Filter source or message..."))}" style="flex:1;min-width:150px" />
                <button type="button" class="btn xs primary" id="v56-we-run">${ico("search", 12)} ${esc(t("v56WinEvtFilterBtn", "Filter Events"))}</button>
              </div>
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
                  <button type="button" class="btn xs" id="v56-ops-inv" ${!execOn || opBusy ? "disabled" : ""}>${ico("search", 12)} ${esc(t("v56OpsInvBtn", "Scan Software / S.M.A.R.T. / Encryption"))}</button>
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
                  ${sel.fim_events.slice(0, 4).map((fe) => `<details style="margin-top:4px"><summary style="cursor:pointer;font-family:monospace;font-size:11px">${esc(fe.path)} <span class="hint">(${esc((fe.detected_at || "").slice(0, 19).replace("T", " "))})</span></summary><pre style="margin:4px 0 0;padding:6px;background:var(--panel);border-radius:6px;max-height:140px;overflow:auto;font-size:10.5px">${esc(fe.diff || "Hash changed")}</pre></details>`).join("")}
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
        <div style="margin-left:auto;display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          ${_rmmMyRoles && !(_rmmMyRoles.allowed || []).length ? `<span class="v24-pill warn" style="font-size:10.5px" title="${esc(t("v68RoleNoneTip", "Your sign-in groups ({g}) are not mapped to an RMM role. An administrator can map them under RMM › User Groups.").replace("{g}", (_rmmMyRoles.signin_groups || []).join(", ") || "-"))}">${esc(t("v68RoleNone", "No RMM role"))}</span>` : ""}
          ${_rmmUserGroupsCache.length && !(_rmmMyRoles && (_rmmMyRoles.allowed || []).length < 2) ? `<select id="v56-rmm-ugrp-sel" title="${esc(t("v56RbacActiveTip", "Active User Group (enforces tool permissions server-side & in UI)"))}" style="font-size:11.5px;min-width:135px">
            ${_rmmUserGroupsCache.filter((ug) => !_rmmMyRoles || (_rmmMyRoles.allowed || []).includes(ug.id)).map((ug) => `<option value="${esc(ug.id)}" ${_rmmActiveGroupId === ug.id ? "selected" : ""}>Role: ${esc(ug.name)}</option>`).join("")}
          </select>` : (_rmmMyRoles && (_rmmMyRoles.allowed || []).length === 1 ? `<span class="v24-pill" style="font-size:10.5px">${esc(t("v68RoleLbl", "Role: {r}").replace("{r}", (_rmmUserGroupsCache.find((g) => g.id === _rmmMyRoles.allowed[0]) || {}).name || _rmmMyRoles.allowed[0]))}</span>` : "")}
          ${_rmmCustomersCache.length ? `<select id="v56-rmm-cust-filter" style="font-size:11.5px;min-width:160px">
            <option value="">${esc(t("v56MspAllCusts", "All Customers"))}</option>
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
            <span class="badge" style="font-size:11px">v${esc(_latestAgentVer)} · Zero-Trust Ed25519</span>
          </div>
          <p class="hint" style="margin:0;font-size:12px">${esc(t("v58RmmDeployDesc", "Generate a single-use enrollment token and 1-line installer for Windows (Workstation / Server), Linux (systemd), or macOS (launchd). Server builds include optional LAN Probe telemetry and unattended remote access override."))}</p>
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
              <span class="v24-pill ${r.severity === "critical" ? "err" : (r.severity === "warn" ? "warn" : "ok")}" style="font-size:10px;margin-right:6px">${esc(r.severity)}</span>
              <strong>${esc(r.name)}</strong> · <span class="badge" style="font-size:10px">${esc(r.source_type)}</span>
              <div class="hint" style="margin:3px 0 0;font-size:11px;font-family:monospace">
                ${r.log_path ? `${esc(r.log_path)} · ` : ""}${r.log_name ? `Log:${esc(r.log_name)} · ` : ""}${r.event_id ? `ID:${esc(r.event_id)} · ` : ""}${r.pattern ? `/${esc(r.pattern)}/` : ""} · ${esc(t("v74LogCooldown", "cooldown {n} min").replace("{n}", Number(r.cooldown_min || 15)))}
              </div>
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
                <option value="warn">Warning</option>
                <option value="critical">Critical</option>
                <option value="info">Info</option>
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
              <span class="v24-pill ${r.enabled ? "ok" : ""}" style="font-size:10px;margin-right:6px">${r.enabled ? "Active" : "Paused"}</span>
              <strong>${esc(r.name)}</strong> · <span class="badge" style="font-size:10px">${esc(r.run_type)}</span>
              <div class="hint" style="margin:3px 0 0;font-size:11px">
                ${r.customer_id ? `${esc(custNameById[r.customer_id] || r.customer_id)}` : esc(t("v56MspAllCusts", "All Customers"))}
                ${r.site_filter ? ` · Site: ${esc(r.site_filter)}` : ""}
                ${r.role_filter ? ` · Role: ${esc(r.role_filter)}` : " · Any Role"}
                ${r.os_filter ? ` · OS: ${esc(r.os_filter)}` : " · Any OS"}
              </div>
              ${appsSummary}
            </div>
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
    } else if (_rmmSub === "groups") {
      const grpCards = _rmmGroupsCache.length
        ? _rmmGroupsCache.map((g) => `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;font-size:12px">
            <div>
              <strong>${esc(g.name)}</strong> <span class="v24-pill ok" style="font-size:10.5px;margin-left:4px">${Number(g.member_count || 0)} ${esc(t("v56RmmAssetsWord", "asset(s)"))}</span>
              ${g.os_filter ? `<span class="badge" style="font-size:10px;margin-left:4px">OS: ${esc(g.os_filter)}</span>` : ""}
              ${g.site_filter ? `<span class="badge" style="font-size:10px;margin-left:4px">Site: ${esc(g.site_filter)}</span>` : ""}
              ${g.description ? `<div class="hint" style="margin:2px 0 0">${esc(g.description)}</div>` : ""}
            </div>
            <div style="display:flex;gap:6px">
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
              if (p.win_exclude_service_packs) winEx.push("SP");
              if (p.win_exclude_feature_updates) winEx.push("Feature");
              if (p.win_exclude_drivers) winEx.push("Drivers");
              if (p.win_exclude_firmware) winEx.push("Firmware");
              if (p.win_exclude_previews) winEx.push("Preview");
              if ((p.win_exclude_kbs || []).length) winEx.push(`${p.win_exclude_kbs.length} KB(s)`);
              const linTxt = p.linux_mode === "security_only" ? "Linux: security-only" : "Linux: all";
              patchSummary = `<div class="hint" style="margin:2px 0 0;font-size:11px">Win excl: ${esc(winEx.length ? winEx.join(", ") : "none")} · ${esc(linTxt)}${p.linux_exclude_kernel ? " (no kernel)" : ""}${(p.linux_exclude_packages || []).length ? ` · -${p.linux_exclude_packages.length} pkg` : ""}${p.rolling ? ` · <span class="badge" style="font-size:10px">${esc(t("v78RollingLbl", "Rolling (one at a time)"))}</span>` : ""}</div>`;
            }
            return `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;font-size:12px">
            <div style="flex:1;min-width:220px">
              <span class="v24-pill ${s.enabled ? "ok" : ""}" style="font-size:10px;margin-right:6px">${esc(s.enabled ? t("v56RmmSchActive", "Active") : t("v56RmmSchPaused", "Paused"))}</span>
              <strong>${esc(s.name)}</strong> · <span class="badge" style="font-size:10px">${esc(s.run_type)}</span> → <code>${esc(s.target_type)}:${esc(s.target_id)}</code> · ${esc(t("v56RmmEveryMin", "every {n} min").replace("{n}", String(Number(s.interval_min))))}
              ${s.enabled && s.next_run_ts ? `<div class="hint" style="margin:2px 0 0">${esc(t("v56RmmNextRun", "Next run"))}: ${esc(window.LanMapI18n?.formatTs?.(Number(s.next_run_ts) * 1000) || new Date(Number(s.next_run_ts) * 1000).toLocaleString())}</div>` : ""}
              ${patchSummary}
              ${s.last_run_at ? `<div class="hint" style="margin:2px 0 0">${esc(t("v56RmmLastRun", "Last run"))}: ${esc(s.last_run_at)} — ${esc(s.last_run_summary || "")}</div>` : ""}
            </div>
            <div style="display:flex;gap:6px">
              <button type="button" class="btn xs primary" data-sch-run="${esc(s.id)}">${ico("play", 11)} ${esc(t("v56RmmRunNowBtn", "Run Now"))}</button>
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
                <option value="linux">All Linux</option>
                <option value="windows">All Windows</option>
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
                  ${_rmmGroupsCache.map((g) => `<option value="group:${esc(g.id)}">[Group] ${esc(g.name)} (${g.member_count})</option>`).join("")}
                </optgroup>
                <optgroup label="${esc(t("v56RmmSubEndpoints", "Endpoints"))}">
                  ${agents.filter((a) => !a.revoked).map((a) => `<option value="agent:${esc(a.agent_id)}">[Asset] ${esc(a.hostname)}</option>`).join("")}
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
                ${_rmmFlowsCache.map((fl) => `<option value="${esc(fl.id)}">${esc(fl.name || fl.id)}</option>`).join("") || `<option value="">No saved flows</option>`}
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
          <h2 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 18)}${esc(t("v56RmmFleetTitle", "LAN NOC RMM — Managed Endpoints"))}</h2>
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

    view.querySelector("#v63-btn-replays")?.addEventListener("click", () => window.LanMapV63?.openSessionReplaysModal?.());
    view.querySelector("#v63-btn-merge")?.addEventListener("click", () => window.LanMapV63?.openRmmMergeModal?.());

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
            window._lannocTopoLinksCache = null;
            renderRmmTabView(true);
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
          window.LanMapUI?.toast?.(`✓ Created tenant '${String(name).trim()}'`, "ok");
          renderRmmTabView(true);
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
          window.LanMapUI?.toast?.(`✓ Created asset group '${String(gname).trim()}'`, "ok");
          renderRmmTabView(true);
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
              <div><strong>${esc(t("v74ManTamperTitle", "4. Tamper Protection & Uninstall PIN:"))}</strong> ${tFill("v74ManTamperBodyT", "Configure a Windows Uninstall PIN in {0} to prevent standard users from removing the agent locally; remote {1} from LAN NOC always remains authorized.", `<em>${esc(t("v74ManTamperAgentSettings", "Agent Settings"))}</em>`, `<em>${esc(t("v74ManTamperDelUninst", "Delete & Uninstall"))}</em>`)}</div>
              <div><strong>${esc(t("v74ManZtTitle", "5. Zero-Trust Security:"))}</strong> ${esc(t("v74ManZtBody", "Outbound-only HTTPS heartbeats (zero open inbound ports), Ed25519/HMAC-SHA256 signed commands & updates, mandatory-by-default Remote Desktop user consent (Server-only opt-in override), and Step-Up PIN / Passkey / SSO confirmation for high-risk actions."))}</div>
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
          if (osSel === "windows" || osSel === "windows_server") {
            const roleParam = isWinServer ? "&role=server" : "&role=workstation";
            const vddParam = view.querySelector("#v66-rmm-vdd")?.checked ? "&vdisplay=1" : "";
            const psUrl = `${base}/api/v56/rmm-agent/install.ps1?token=${tok}${roleParam}${execParam}${vddParam}`;
            cmd = pinnedInstallCmd("windows", psUrl, res.tls_pin);
            const dlA = view.querySelector("#v78-rmm-dl-script");
            if (dlA) { dlA.href = `${psUrl}&download=1`; dlA.style.display = "inline-flex"; }
          } else if (osSel === "macos") {
            const macUrl = `${base}/api/v56/rmm-agent/install-mac.sh?token=${tok}${execParam}`;
            cmd = pinnedInstallCmd("bash", macUrl, res.tls_pin);
            const dlA = view.querySelector("#v78-rmm-dl-script");
            if (dlA) { dlA.href = `${macUrl}&download=1`; dlA.style.display = "inline-flex"; }
          } else if (osSel === "linux_py") {
            const pyUrl = `${base}/api/v56/rmm-agent/install-py.sh?token=${tok}${execParam}`;
            cmd = pinnedInstallCmd("sh", pyUrl, res.tls_pin);
            const dlA = view.querySelector("#v78-rmm-dl-script");
            if (dlA) { dlA.href = `${pyUrl}&download=1`; dlA.style.display = "inline-flex"; }
          } else {
            cmd = pinnedInstallCmd("bash", `${base}/api/v56/rmm-agent/install.sh?token=${tok}${execParam}`, res.tls_pin);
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
          await fetchJson("/api/v56/rmm-agent/log-alerts/delete", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ id: b.getAttribute("data-lg-del") }) });
          renderRmmTabView(false);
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
            headers: adminHeaders(),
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
          await fetchJson("/api/v56/rmm-agent/customers/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.getAttribute("data-cust-del") }) });
          renderRmmTabView(false);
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
          await fetchJson("/api/v56/rmm-agent/onboarding/save", {
            method: "POST",
            headers: adminHeaders(),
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
          await fetchJson("/api/v56/rmm-agent/onboarding/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.getAttribute("data-onb-del") }) });
          renderRmmTabView(false);
        });
      });
    }

    if (_rmmSub === "groups") {
      view.querySelector("#v56-grp-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/groups/save", {
            method: "POST",
            headers: adminHeaders(),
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
      view.querySelectorAll("[data-grp-del]").forEach((b) => {
        b.addEventListener("click", async () => {
          await fetchJson("/api/v56/rmm-agent/groups/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.getAttribute("data-grp-del") }) });
          renderRmmTabView(false);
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
        try {
          await fetchJson("/api/v56/rmm-agent/schedules/save", {
            method: "POST",
            headers: adminHeaders(),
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
          try {
            const res = await fetchJson("/api/v56/rmm-agent/schedules/run-now", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.getAttribute("data-sch-run") }) });
            showToast(res.summary || t("v56RmmExecuted", "Started"));
            renderRmmTabView(false);
          } catch (e) { showToast(e.message, "err"); }
        });
      });
      view.querySelectorAll("[data-sch-del]").forEach((b) => {
        b.addEventListener("click", async () => {
          await fetchJson("/api/v56/rmm-agent/schedules/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.getAttribute("data-sch-del") }) });
          renderRmmTabView(false);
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
        showToast(r.item?.warranty_end ? `${t("v77Warranty", "Warranty")}: ${r.item.warranty_end}` : (r.api_note || t("v78WarrantyRechecked", "Warranty status refreshed")));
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
    view.querySelectorAll(".v78-roll-abort").forEach((b) => {
      b.addEventListener("click", async () => {
        const rid = b.getAttribute("data-roll-id") || "";
        try {
          await fetchJson("/api/v56/rmm-agent/rolling-runs/abort", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ run_id: rid }) });
          showToast(t("v78RollingAborted", "Rolling run aborted."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
    });

    const runBulk = async (action, extra = {}, needStepUp = false) => {
      const ids = Array.from(_rmmBulkSel);
      if (!ids.length) return;
      let hdrs = adminHeaders();
      if (needStepUp) {
        const tok = await ensureRmmStepUp(`${action} (${ids.length})`);
        if (!tok) return;
        hdrs = { ...hdrs, "X-LanMap-StepUp-Token": tok };
      }
      try {
        const r = await fetchJson("/api/v56/rmm-agent/bulk-action", {
          method: "POST",
          headers: hdrs,
          body: JSON.stringify({ action, agent_ids: ids, rolling: _rmmBulkRolling, ...extra }),
        });
        showToast(r.rolling
          ? t("v78RollingStarted", "Rolling run started across {n} endpoint(s).").replace("{n}", String(ids.length))
          : t("v78BulkDone", "Bulk action dispatched to {n} endpoint(s).").replace("{n}", String(r.count || 0)));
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
        <div style="display:flex;justify-content:flex-end;gap:8px"><button type="button" class="btn xs" id="v78-bs-c">${esc(t("v24Cancel", "Cancel"))}</button><button type="button" class="btn xs primary" id="v78-bs-go">${ico("play", 11)} ${esc(t("v78BulkRunBtn", "Run"))}</button></div>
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
        <div style="display:flex;justify-content:flex-end;gap:8px"><button type="button" class="btn xs" id="v78-ba-c">${esc(t("v24Cancel", "Cancel"))}</button><button type="button" class="btn xs primary" id="v78-ba-go">${ico("save", 11)} ${esc(t("v78BulkApplyBtn", "Apply"))}</button></div>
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
            body: JSON.stringify({ prompt: pr, os: sel.os || "linux", mode: "draft" }),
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
            body: JSON.stringify({ existing_script: scr, os: sel.os || "linux", mode: "explain" }),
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
            headers: adminHeaders(),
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
        const okStep = await ensureRmmStepUp(`Script Runner (${sel.hostname})`);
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
              headers: adminHeaders(),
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
            headers: adminHeaders(),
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
            headers: adminHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id }),
          });
          if (window.LanMapUI && window.LanMapUI.toast) window.LanMapUI.toast(res.message || t("v58ForceUpdQueued", "Force update queued!"), "ok");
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
        const stLblOf = (c) => c.status === "completed" ? t("v56CmdStCompleted", "completed") : (c.status === "queued" ? t("v56CmdStQueued", "queued") : (c.status === "running" ? t("v56CmdStRunning", "running") : (c.status === "failed" ? t("v56CmdStFailed", "failed") : (c.status === "cancelled" ? t("v64CmdStCancelled", "cancelled") : c.status))));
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
                <span><span class="v24-pill ${cls}" style="font-size:10px;margin-right:6px">${esc(stLblOf(c))}</span><strong>${esc(c.script_name)}</strong> (${esc(c.shell)})${c.created_at ? ` <span class="hint" style="margin:0;font-size:10.5px">${esc((window.LanMapI18n?.formatTs?.(c.created_at) ?? String(c.created_at).replace("T", " ").slice(0, 16)))}</span>` : ""}</span>
                <span class="hint" style="margin:0;font-size:11px;display:inline-flex;align-items:center;gap:6px">${c.exit_code != null ? `exit ${c.exit_code}` : ""}${c.duration_ms != null ? ` · ${c.duration_ms}ms` : ""}${c.status === "queued" && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" data-cancel-cmd="${esc(c.cmd_id)}" style="padding:0 6px;font-size:10.5px">${esc(t("v64CmdCancel", "Cancel"))}</button>` : ""}</span>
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
            const r = await fetchJson("/api/v56/rmm-agent/commands/cancel", { method: "POST", headers: adminHeaders(), body: JSON.stringify(body) });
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
            await fetchJson("/api/v56/rmm-agent/commands/clear", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
            showToast(t("v62HistoryCleared", "Command history cleared."));
            renderCmdHistory(1);
          } catch (err) {
            if (window.LanMapUI && window.LanMapUI.toast) window.LanMapUI.toast(String(err), "err");
          }
        });
      };
      // Stay on the page the operator was looking at when the view refreshes.
      renderCmdHistory(_rmmHistPage.agentId === sel.agent_id ? _rmmHistPage.page : 1);

      view.querySelector("#v68-rmm-log")?.addEventListener("click", () => window.LanMapV63?.openSessionReplaysModal?.({ agentId: sel.agent_id }));
      view.querySelector("#v68-rmm-reboot")?.addEventListener("click", async () => {
        const ok = await uiConfirm(t("v68RebootConfirm", "Restart {h}? The computer restarts 60 seconds after the agent receives the command; unsaved work of anyone signed in there is lost.").replace("{h}", sel.hostname || sel.agent_id));
        if (!ok) return;
        const label = `${t("v68RebootBtn", "Restart")} (${sel.hostname || sel.agent_id})`;
        const send = () => fetchJson("/api/v56/rmm-agent/reboot", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, delay_sec: 60 }) });
        // A restart always asks for a fresh PIN / SSO sign-in, even if an earlier step-up is still valid.
        _rmmStepUpToken = ""; _rmmStepUpExp = 0;
        if (!(await ensureRmmStepUp(label))) return;
        try {
          await send();
          showToast(t("v68RebootQueued", "Restart queued: the endpoint restarts 60 seconds after its next check-in."));
          _rmmStepUpToken = ""; _rmmStepUpExp = 0;
          renderCmdHistory(1);
        } catch (e) { showToast(e.message, "err"); }
      });

      view.querySelector("#v56-rmm-d-rev")?.addEventListener("click", async () => {
        const ok = await uiConfirm(t("v56RmmRevokeConfirm", "Revoke this agent's credentials? It will immediately lose access and require re-enrollment to reconnect."));
        if (!ok) return;
        try {
          await fetchJson("/api/v56/rmm-agent/revoke", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, delete: false }),
          });
          showToast(t("v56RmmRevokedToast", "Agent credentials revoked immediately."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelector("#v56-rmm-d-del")?.addEventListener("click", async () => {
        const isPend = !!sel.pending_uninstall;
        const ok = await uiConfirm(isPend
          ? t("v56RmmForceDelConfirm", "Force-remove this agent record from LAN NOC immediately (use if the computer is permanently offline)?")
          : t("v56RmmDelUninstConfirm", "Delete & Uninstall this agent? LAN NOC will send a signed uninstall command to remove the agent from the computer on its next check-in and delete the record."));
        if (!ok) return;
        try {
          const res = await fetchJson("/api/v56/rmm-agent/revoke", {
            method: "POST",
            headers: adminHeaders(),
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
            headers: adminHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, customer_id: val("#v76-loc-cust"), site: val("#v76-loc-site"), building: val("#v76-loc-building"), room: val("#v76-loc-room"), floor: val("#v76-loc-floor") }),
          });
          showToast(t("v76LocSaved", "Location saved."));
          renderRmmTabView(false);
        } catch (e) { showToast(e.message, "err"); }
      });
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
            headers: adminHeaders(),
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
            headers: adminHeaders(),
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
          const res = await fetchJson(`/api/v56/rmm-agent/events?${qs.toString()}`, { headers: adminHeaders() });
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
                <span class="hint" style="margin:0;font-size:10.5px">${esc(ev.time || "")}</span>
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
            if (pct) pct.textContent = (c?.status === "dispatched" ? "Running · " : "") + step + "%";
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
            headers: adminHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id }),
          });
          pollUpdCmd(r.cmd_id || r.command?.cmd_id, t("v62ScanningUpd", "Scanning endpoint for available updates..."));
        } catch (e) { showToast(e.message, "err"); }
      });
      const dispatchUpdInstall = async (ids, allUnblocked = false) => {
        try {
          const r = await fetchJson("/api/v56/rmm-agent/updates/install", {
            method: "POST",
            headers: adminHeaders(),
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
              headers: adminHeaders(),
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
          await fetchJson("/api/v56/rmm-agent/ops/identify", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, duration_sec: 30 }) });
          showToast(t("v78IdentifyHostToast", "Blinking chassis / NIC LEDs for 30 seconds"), "ok");
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelector("#v78-ops-fim")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/ops/fim-scan", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
          showToast(t("v78FimQueuedToast", "FIM integrity check queued — refresh after next check-in."), "ok");
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelector("#v78-fim-accept-all")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/ops/fim-accept", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
          showToast(t("v78FimAcceptedToast", "FIM baseline updated."), "ok");
          renderRmmTabView(true);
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
              <td><strong>${esc(i.kind === "app_patch" ? t("v74UpcAppPatchName", "Third-party app updates") : i.name)}</strong>${i.last_run_summary ? `<div class="hint" style="margin:0;font-size:11px">${esc(t("v74UpcLast", "Last run"))}: ${esc(i.last_run_summary)}</div>` : ""}</td>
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
          if (!(await ensureRmmStepUp(`${t("v74AppsUninstall", "Uninstall")} ${b.dataset.name}`))) return;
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
          try { const r = await fetchJson("/api/v56/rmm-agent/updates/scan", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) }); updId = r.cmd_id || r.command?.cmd_id || ""; }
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
            await fetchJson("/api/v56/rmm-agent/ops/action", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, action: "kill_pid", target: b.dataset.pid }) });
            showToast(t("v56OpsQueuedToast", "Signed diagnostics command queued — refresh after next check-in."));
          } catch (e) { showToast(e.message, "err"); }
        });
      });
      view.querySelector("#v56-ops-escrow")?.addEventListener("click", async () => {
        const okStep = await ensureRmmStepUp("Reveal BitLocker Recovery Key");
        if (!okStep) return;
        try {
          const res = await fetchJson("/api/v56/rmm-agent/ops/escrow-key", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
          window.LanMapUI?.alert?.(`BitLocker Recovery Key (${sel.hostname}):\n\n${res.recovery_key}`, { title: "BitLocker Recovery Key Escrow" });
        } catch (e) { showToast(e.message, "err"); }
      });
      view.querySelector("#v56-ops-wol-send")?.addEventListener("click", async () => {
        const mac = view.querySelector("#v56-ops-wol-mac")?.value || "";
        try {
          await fetchJson("/api/v56/rmm-agent/ops/wol", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ relay_agent_id: sel.agent_id, mac }) });
          showToast(t("v56OpsWolQueuedToast", "Wake-on-LAN Magic Packet relay queued on endpoint."));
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
    const ipMatches = new Set((selNode?.ips || []).map((ip) => String(ip).toLowerCase()));
    const ag = _rmmAgentsCache.find((a) => !a.revoked && (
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
      box.style.cssText = "margin-top:10px;padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:6px;font-size:12px";
      body.appendChild(box);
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
        <strong style="display:inline-flex;align-items:center;gap:5px">${ico("shield", 13)} ${esc(t("v56RmmInspTitle", "LAN NOC RMM Agent"))}</strong>
        <span class="v24-pill ${ag.online ? "ok" : "warn"}" style="font-size:10px">${esc(ag.online ? t("v56OnlineLbl", "Online") : t("v56OfflineLbl", "Offline"))}</span>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px 8px;font-size:11.5px">
        <div><span class="hint" style="margin:0">CPU:</span> <strong>${tel.cpu_pct != null ? `${tel.cpu_pct}%` : "—"}</strong>${esc(loadTxt)}</div>
        <div><span class="hint" style="margin:0">${esc(t("v56RamLbl", "RAM"))}:</span> <strong>${tel.mem_pct != null ? `${tel.mem_pct}%` : "—"}</strong><span class="hint" style="margin:0;font-size:10px">${esc(ramDetail)}</span></div>
        <div><span class="hint" style="margin:0">${esc(t("v56UptimeLbl", "Uptime"))}:</span> <strong>${esc(fmtUp(tel.uptime_sec))}</strong></div>
        <div><span class="hint" style="margin:0">${esc(t("v56RmmPatches", "Pending Updates"))}:</span> <strong>${Number(tel.pending_updates || 0)}</strong>${Number(tel.security_updates || 0) > 0 ? ` <span class="v24-pill err" style="font-size:9.5px">${Number(tel.security_updates)} ${esc(t("v56SecShort", "sec"))}</span>` : ""}</div>
      </div>
      ${disks.length ? `<div style="display:flex;flex-wrap:wrap;gap:4px;font-size:10.5px">${disks.map((dk) => `<span class="badge" style="font-family:monospace">${esc(dk.mount)} ${dk.used_pct != null ? `${dk.used_pct}%` : ""}</span>`).join("")}</div>` : ""}
      <button type="button" class="btn xs primary" id="v56-insp-open-rmm">${ico("external", 12)} ${esc(t("v56RmmOpenInTab", "Open in RMM Tab →"))}</button>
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
})();;

/* ═══ formerly lannoc-v59.js ═══ */
/* LAN NOC v5.9 — Phase 19.2-19.8 UI + Dynamic Stats/Audit Header & Card Visibility
 * - Dynamic Stats & Audit Card Visibility (Header button + Settings -> Appearance card)
 * - Matching Audit Header Bar (Columns, Customize Cards, Reset Layout)
 * - 19.2 Server RMM Agent Probe Mode + Probe vs. Agent Guide
 * - 19.3 Remote File Browser & Transfer
 * - 19.4 Remote Registry / Sysctl / Config Editor + Diff & Rollback
 * - 19.5 Zero-Touch Software Deployment Catalog ("App Store")
 * - 19.6 USB & Removable Media Guard + Manual/Auto Server Role + Server-Only Full USB Disable
 * - 19.7 macOS FileVault Escrow & SIP/Gatekeeper/Firewall/MDM Posture
 * - 19.8 BGP / ASN, DNSBL, Custom Domain / Mailhost Audit & MXToolbox API (Audit tab)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ico = (name, sz = 14) => (window.LanMapUI?.icon?.(name, sz) || window.LanMapIcons?.svgIcon?.(name, sz) || "");
  const toast = (msg, kind = "info") => (window.LanMapUI?.toast ? window.LanMapUI.toast(msg, kind) : console.log(msg));

  function authHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      if (window.LanMapAuth?.getHeaders) Object.assign(h, window.LanMapAuth.getHeaders());
      const tok =
        sessionStorage.getItem("lanmap_auth_token_v1") ||
        localStorage.getItem("lanmap_admin_token_v1") ||
        sessionStorage.getItem("lanmap_admin_token") ||
        localStorage.getItem("lanmap_admin_token") ||
        "";
      if (tok) {
        h["X-LanMap-Token"] = tok;
        h["X-Admin-Token"] = tok;
      }
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts = {}) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  // ── 1. Dynamic Stats & Audit Card Visibility + Audit Header Bar ───────────
  const HIDDEN_CARDS_KEY = "lanmap_hidden_cards_v1";
  const AUDIT_COLS_KEY = "lanmap_audit_cols_v1";

  function loadHiddenCards() {
    try {
      const arr = JSON.parse(localStorage.getItem(HIDDEN_CARDS_KEY) || "[]");
      return new Set(Array.isArray(arr) ? arr : []);
    } catch (_) { return new Set(); }
  }

  function saveHiddenCards(setObj) {
    try { localStorage.setItem(HIDDEN_CARDS_KEY, JSON.stringify(Array.from(setObj))); } catch (_) {}
  }

  function cardKey(el) {
    return el.id || el.getAttribute("data-stats-id") || el.getAttribute("data-audit-id") || "";
  }

  function cardTitle(el) {
    const h = el.querySelector("h2, h3, .settings-card-head strong");
    const raw = (h ? h.textContent : "").replace(/\s+/g, " ").trim();
    return raw || cardKey(el) || "Card";
  }

  function discoverGridCards(gridId) {
    const grid = document.getElementById(gridId);
    if (!grid) return [];
    const out = [];
    Array.from(grid.children).forEach((el) => {
      if (!el.classList || !el.classList.contains("stats-chart-card")) return;
      const k = cardKey(el);
      if (!k || k === "header" || k === "v59-audit-header") return;
      out.push({ key: k, title: cardTitle(el), el });
    });
    return out;
  }

  function applyCardVisibility() {
    const hidden = loadHiddenCards();
    ["stats-grid", "audit-grid"].forEach((gid) => {
      discoverGridCards(gid).forEach(({ key, el }) => {
        el.style.display = hidden.has(key) ? "none" : "";
      });
    });
  }

  function applyAuditCols(val) {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    const v = String(val || localStorage.getItem(AUDIT_COLS_KEY) || "auto");
    try { localStorage.setItem(AUDIT_COLS_KEY, v); } catch (_) {}
    if (v === "1") grid.style.gridTemplateColumns = "1fr";
    else if (v === "2") grid.style.gridTemplateColumns = "repeat(2, minmax(0, 1fr))";
    else if (v === "3") grid.style.gridTemplateColumns = "repeat(3, minmax(0, 1fr))";
    else grid.style.gridTemplateColumns = "";
  }

  function openCardVisibilityModal(scope = "both") {
    const hidden = loadHiddenCards();
    const renderSection = (gid, title) => {
      const cards = discoverGridCards(gid);
      if (!cards.length) return `<div class="hint">No cards loaded in ${esc(title)} yet. Open the tab once to populate.</div>`;
      return `
        <div style="margin-bottom:10px">
          <div style="font-weight:700;font-size:12px;margin-bottom:6px;color:var(--accent)">${esc(title)} (${cards.length})</div>
          <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:6px">
            ${cards.map((c) => `
              <label style="display:flex;align-items:center;gap:7px;padding:6px 9px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px;cursor:pointer">
                <input type="checkbox" data-vis-card="${esc(c.key)}" ${hidden.has(c.key) ? "" : "checked"} />
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(c.title)}">${esc(c.title)}</span>
              </label>
            `).join("")}
          </div>
        </div>
      `;
    };
    const bodyHtml = `
      <div style="display:flex;flex-direction:column;gap:10px">
        <div class="hint" style="font-size:12px">${esc(t("v59CardVisDesc", "Toggle which cards are shown in Stats and Audit. This list populates dynamically from all active modules."))}</div>
        ${(scope === "both" || scope === "stats") ? renderSection("stats-grid", t("v59StatsCardsLbl", "Stats Cards")) : ""}
        ${(scope === "both" || scope === "audit") ? renderSection("audit-grid", t("v59AuditCardsLbl", "Audit Cards")) : ""}
        <div style="display:flex;justify-content:flex-end;gap:8px;padding-top:6px;border-top:1px solid var(--border)">
          <button type="button" class="btn xs" id="v59-vis-showall">${esc(t("v59ShowAllCards", "Show All"))}</button>
          <button type="button" class="btn xs primary" id="v59-vis-done">${esc(t("closeBtn", "Done"))}</button>
        </div>
      </div>
    `;
    let bd = document.getElementById("v59-vis-modal");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v59-vis-modal";
      bd.style.cssText = "position:fixed;inset:0;z-index:10020;background:rgba(2,6,23,.72);display:flex;align-items:center;justify-content:center;padding:16px";
      document.body.appendChild(bd);
    }
    bd.innerHTML = `
      <div class="modal-card" style="max-width:740px;width:100%;max-height:84vh;display:flex;flex-direction:column;overflow:hidden">
        <div class="modal-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("layers", 15)} ${esc(t("v59CardVisTitle", "Customize Stats & Audit Cards"))}</h3>
          <button type="button" class="btn xs" id="v59-vis-x">✕</button>
        </div>
        <div style="padding:14px 16px;overflow:auto">${bodyHtml}</div>
      </div>
    `;
    const close = () => bd.remove();
    bd.onclick = (e) => { if (e.target === bd) close(); };
    bd.querySelector("#v59-vis-x")?.addEventListener("click", close);
    bd.querySelector("#v59-vis-done")?.addEventListener("click", close);
    bd.querySelector("#v59-vis-showall")?.addEventListener("click", () => {
      saveHiddenCards(new Set());
      applyCardVisibility();
      openCardVisibilityModal(scope);
      renderSettingsCardVisCard();
    });
    bd.querySelectorAll("[data-vis-card]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const cur = loadHiddenCards();
        const k = cb.getAttribute("data-vis-card");
        if (cb.checked) cur.delete(k);
        else cur.add(k);
        saveHiddenCards(cur);
        applyCardVisibility();
        renderSettingsCardVisCard();
      });
    });
  }

  function mountAuditAndStatsHeaders() {
    // 1. Add Customize Cards button to Stats header bar
    const statsColSel = document.getElementById("v33-grid-cols");
    if (statsColSel && !document.getElementById("v59-stats-vis-btn")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v59-stats-vis-btn";
      btn.className = "btn xs";
      btn.innerHTML = `${ico("layers", 12)} ${esc(t("v59CustomizeCards", "Cards"))}`;
      btn.title = t("v59CardVisTitle", "Customize Stats & Audit Cards");
      btn.addEventListener("click", () => openCardVisibilityModal("stats"));
      statsColSel.insertAdjacentElement("afterend", btn);
    }

    // 2. Add matching top header bar to Audit view (above #audit-grid so grid reordering never hides it)
    const auditGrid = document.getElementById("audit-grid");
    const auditView = document.getElementById("audit-view");
    if (auditGrid && auditView && !document.getElementById("v59-audit-header")) {
      const curCols = localStorage.getItem(AUDIT_COLS_KEY) || "auto";
      const hdr = document.createElement("div");
      hdr.id = "v59-audit-header";
      hdr.className = "stats-chart-card";
      hdr.style.cssText = "padding:12px 18px;max-width:1180px;margin:0 auto 14px auto";
      hdr.innerHTML = `
        <div class="settings-card-head" style="border-bottom:none;padding-bottom:0;margin-bottom:0">
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
            <h2 style="margin:0;display:inline-flex;align-items:center;gap:7px">${ico("shield", 16)} ${esc(t("v59AuditHeaderTitle", "Security, Compliance & Infrastructure Audit"))}</h2>
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <select id="v59-audit-cols" style="background:var(--bg,#0b1120);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);border-radius:6px;padding:3px 7px;font-size:11.5px">
              <option value="auto" ${curCols === "auto" ? "selected" : ""}>Columns: Auto</option>
              <option value="1" ${curCols === "1" ? "selected" : ""}>1 Column</option>
              <option value="2" ${curCols === "2" ? "selected" : ""}>2 Columns</option>
              <option value="3" ${curCols === "3" ? "selected" : ""}>3 Columns</option>
            </select>
            <button type="button" class="btn xs primary" id="v59-audit-vis-btn">${ico("layers", 12)} ${esc(t("v59CustomizeCards", "Cards"))}</button>
            <button type="button" class="btn xs" id="v59-audit-reset">${ico("refresh", 12)} ${esc(t("v59ResetLayout", "Reset"))}</button>
          </div>
        </div>
      `;
      auditView.insertBefore(hdr, auditGrid);
      hdr.querySelector("#v59-audit-cols")?.addEventListener("change", (ev) => applyAuditCols(ev.target.value));
      hdr.querySelector("#v59-audit-vis-btn")?.addEventListener("click", () => openCardVisibilityModal("audit"));
      hdr.querySelector("#v59-audit-reset")?.addEventListener("click", () => {
        applyAuditCols("auto");
        const sel = hdr.querySelector("#v59-audit-cols");
        if (sel) sel.value = "auto";
        const cur = loadHiddenCards();
        discoverGridCards("audit-grid").forEach((c) => cur.delete(c.key));
        saveHiddenCards(cur);
        applyCardVisibility();
        toast(t("v59LayoutReset", "Audit layout reset"), "ok");
      });
      applyAuditCols(curCols);
    }
  }

  function renderSettingsCardVisCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v59-card-vis");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v59-card-vis";
      card.className = "settings-card";
      card.dataset.v26Cat = "appearance";
      card.dataset.settingsCat = "appearance";
      grid.appendChild(card);
    }
    const sCount = discoverGridCards("stats-grid").length;
    const aCount = discoverGridCards("audit-grid").length;
    const hiddenCount = loadHiddenCards().size;
    card.innerHTML = `
      <div class="settings-card-head">
        <h2 style="display:inline-flex;align-items:center;gap:6px">${ico("layers", 15)} ${esc(t("v59CardVisTitle", "Customize Stats & Audit Cards"))}</h2>
        <span class="badge">${esc(t("ui.cardVisCounts", "{stats} Stats · {audit} Audit · {hidden} hidden").replace("{stats}", sCount).replace("{audit}", aCount).replace("{hidden}", hiddenCount))}</span>
      </div>
      <p class="hint" style="margin:0">${esc(t("v59CardVisDesc", "Toggle which cards are shown in Stats and Audit. This list populates dynamically from all active modules."))}</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn primary xs" id="v59-set-open-vis">${ico("layers", 12)} ${esc(t("v59ManageCardsBtn", "Manage Visible Cards"))}</button>
        <button type="button" class="btn xs" id="v59-set-show-all">${esc(t("v59ShowAllCards", "Show All"))}</button>
      </div>
    `;
    card.querySelector("#v59-set-open-vis")?.addEventListener("click", () => openCardVisibilityModal("both"));
    card.querySelector("#v59-set-show-all")?.addEventListener("click", () => {
      saveHiddenCards(new Set());
      applyCardVisibility();
      renderSettingsCardVisCard();
      toast(t("v59AllCardsShown", "All Stats & Audit cards restored"), "ok");
    });
  }

  // ── 2. Phase 19.8 — DNSBL, Custom Domain Audit & MXToolbox API (Audit Tab) ─
  async function renderDnsblAuditCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v59-dnsbl-audit-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v59-dnsbl-audit-card";
      card.className = "stats-chart-card";
      card.style.cssText = "min-width:0;max-width:100%;overflow:hidden;box-sizing:border-box";
      grid.appendChild(card);
    }
    try {
      const d = await fetchJson("/api/v59/dnsbl-audit");
      const cfg = d.config || {};
      const domStr = (cfg.domains || []).join(", ");
      const badgeCol = (d.total_listed || 0) > 0 ? "#ef4444" : "#22c55e";
      const rows = (d.results || []).map((r) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:5px 0;border-bottom:1px solid var(--border);font-size:12px">
          <span><b>${esc(r.target)}</b> ${r.resolved_ip && r.resolved_ip !== r.target ? `<span class="hint">(${esc(r.resolved_ip)})</span>` : ""} <span class="badge" style="font-size:10px">${esc(r.kind)}</span></span>
          <span style="color:${r.listed ? "#ef4444" : "#22c55e"};font-weight:700">${r.listed ? `LISTED (${esc((r.listed_zones || []).join(", "))})` : `Clean (${r.dnsbl_checked || 0} RBLs${r.mxtoolbox?.ok ? " + MXToolbox" : ""})`}</span>
        </div>
      `).join("") || `<div class="hint" style="font-size:12px">${esc(t("v59DnsblEmpty", "Add domains or mailhosts below and click Run Audit to check Spamhaus, SpamCop, Barracuda, SORBS, and MXToolbox."))}</div>`;

      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 15)} ${esc(t("v59DnsblTitle", "BGP / ASN, DNSBL & Mailhost Blacklist Audit"))}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol}">${d.total_listed || 0} listed</span>
            ${d.asn_changed ? `<span class="badge warn">ASN Changed!</span>` : ""}
          </div>
          <button type="button" class="btn xs primary" id="v59-dnsbl-run">${ico("search", 12)} ${esc(t("v59RunAuditBtn", "Run Audit"))}</button>
        </div>
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">
          ${d.wan_ip ? `WAN IP: <b>${esc(d.wan_ip)}</b> · ASN: <b>${esc(d.wan_asn || "—")}</b> · ` : ""}
          MXToolbox API: <b>${cfg.mxtoolbox_configured ? "Configured ✓" : "Optional"}</b>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr auto;gap:6px;margin-bottom:8px">
          <input id="v59-dnsbl-doms" type="text" value="${esc(domStr)}" placeholder="${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}" />
          <input id="v59-dnsbl-mxt" type="password" value="${cfg.mxtoolbox_configured ? "__KEEP__" : ""}" placeholder="${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}" />
          <button type="button" class="btn xs" id="v59-dnsbl-save">${esc(t("saveBtn", "Save"))}</button>
        </div>
        <div>${rows}</div>
      `;
      card.querySelector("#v59-dnsbl-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/dnsbl-audit/config", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({
              domains: card.querySelector("#v59-dnsbl-doms")?.value || "",
              mxtoolbox_api_key: card.querySelector("#v59-dnsbl-mxt")?.value || "",
            }),
          });
          toast(t("saved", "Saved"), "ok");
          renderDnsblAuditCard();
        } catch (err) { toast(err.message || "Save failed", "err"); }
      });
      card.querySelector("#v59-dnsbl-run")?.addEventListener("click", async () => {
        const btn = card.querySelector("#v59-dnsbl-run");
        if (btn) btn.disabled = true;
        try {
          await fetchJson("/api/v59/dnsbl-audit/config", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({
              domains: card.querySelector("#v59-dnsbl-doms")?.value || "",
              mxtoolbox_api_key: card.querySelector("#v59-dnsbl-mxt")?.value || "",
            }),
          });
          await fetchJson("/api/v59/dnsbl-audit/run", { method: "POST", headers: authHeaders(), body: "{}" });
          toast(t("v59DnsblDone", "DNSBL & Mailhost audit complete"), "ok");
          renderDnsblAuditCard();
        } catch (err) { toast(err.message || "Audit failed", "err"); }
        finally { if (btn) btn.disabled = false; }
      });
      applyCardVisibility();
    } catch (_) {}
  }

  // ── 2a. MXToolbox API & DNSBL Settings Card (Settings -> Security & API) ─
  async function renderMxToolboxSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v59-mxtoolbox-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v59-mxtoolbox-card";
      card.className = "settings-card hidden";
      card.dataset.v26Cat = "security";
      card.dataset.settingsCat = "security";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    try {
      const d = await fetchJson("/api/v59/dnsbl-audit");
      const cfg = d.config || {};
      const domStr = (cfg.domains || []).join(", ");
      card.innerHTML = `
        <div class="settings-card-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 16)} ${esc(t("v59DnsblTitle", "DNSBL, Custom Domain & MXToolbox API"))}</h3>
          <span class="badge ${cfg.mxtoolbox_configured ? "ok" : ""}">${cfg.mxtoolbox_configured ? "API Key Configured ✓" : "Optional (Free RBLs Active)"}</span>
        </div>
        <div class="hint" style="font-size:12px;margin-bottom:8px">Configure your paid MXToolbox API key (<code>api.mxtoolbox.com/api/v1/Lookup/blacklist</code> &amp; <code>/mx</code>) and custom mailhosts/domains to monitor alongside built-in Spamhaus/RBL checks.</div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span>MXToolbox API Key</span>
            <input id="v59-set-mxt-key" type="password" value="${cfg.mxtoolbox_configured ? "__KEEP__" : ""}" placeholder="${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}" />
          </label>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span>Monitored Domains / Mailhosts</span>
            <input id="v59-set-mxt-doms" type="text" value="${esc(domStr)}" placeholder="${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}" />
          </label>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn xs primary" id="v59-set-mxt-save">${esc(t("saveBtn", "Save"))}</button>
          <button type="button" class="btn xs" id="v59-set-mxt-run">${ico("search", 12)} ${esc(t("v59RunAuditBtn", "Run Audit"))}</button>
          <button type="button" class="btn xs" id="v59-set-mxt-audit">Open in Audit ↗</button>
        </div>
      `;
      card.querySelector("#v59-set-mxt-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/dnsbl-audit/config", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({
              domains: card.querySelector("#v59-set-mxt-doms")?.value || "",
              mxtoolbox_api_key: card.querySelector("#v59-set-mxt-key")?.value || "",
            }),
          });
          toast(t("saved", "Saved"), "ok");
          renderMxToolboxSettingsCard();
          renderDnsblAuditCard();
        } catch (err) { toast(err.message || "Save failed", "err"); }
      });
      card.querySelector("#v59-set-mxt-run")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/dnsbl-audit/config", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({
              domains: card.querySelector("#v59-set-mxt-doms")?.value || "",
              mxtoolbox_api_key: card.querySelector("#v59-set-mxt-key")?.value || "",
            }),
          });
          await fetchJson("/api/v59/dnsbl-audit/run", { method: "POST", headers: authHeaders(), body: "{}" });
          toast(t("v59DnsblDone", "DNSBL & Mailhost audit complete"), "ok");
          renderMxToolboxSettingsCard();
          renderDnsblAuditCard();
        } catch (err) { toast(err.message || "Audit failed", "err"); }
      });
      card.querySelector("#v59-set-mxt-audit")?.addEventListener("click", () => {
        document.getElementById("tab-audit")?.click();
        setTimeout(() => document.getElementById("v59-dnsbl-audit-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 220);
      });
    } catch (_) {}
  }

  // ── 2b. Phase 19.9–19.12 — Network Intelligence Audit Card (Audit Tab) ────
  async function renderNetIntelAuditCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v59-net-intel-audit-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v59-net-intel-audit-card";
      card.className = "stats-chart-card";
      card.style.cssText = "min-width:0;max-width:100%;overflow:hidden;box-sizing:border-box";
      grid.appendChild(card);
    }
    try {
      const [dhcp, traps, nf, vlan] = await Promise.all([
        fetchJson("/api/v59/dhcp-arp").catch(() => ({ pools: [], alerts: [] })),
        fetchJson("/api/v59/traps").catch(() => ({ running: false, traps: [] })),
        fetchJson("/api/v59/netflow/top-talkers?limit=8").catch(() => ({ running: false, talkers: [] })),
        fetchJson("/api/v59/vlan-audit?stale_days=30").catch(() => ({ unused_ports: [], vlan_mismatches: [] })),
      ]);
      const alertCnt = (dhcp.alert_count || 0) + (vlan.mismatch_count || 0);
      const badgeCol = alertCnt > 0 ? "#f59e0b" : "#22c55e";
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("activity", 15)} ${esc(t("v59NetIntelTitle", "Network Intelligence: DHCP/ARP, SNMP Traps, NetFlow & VLAN Audit"))}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol}">${alertCnt} ${esc(t("v59NiAlerts", "alerts"))} · ${vlan.unused_count || 0} ${esc(t("v59NiUnusedPorts", "unused ports"))}</span>
          </div>
          <div style="display:flex;gap:5px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="v59-trap-toggle">${traps.running ? esc(t("v59StopTraps", "Stop Traps")) : esc(t("v59StartTraps", "Start Traps :1162"))}</button>
            <button type="button" class="btn xs" id="v59-nf-toggle">${nf.running ? esc(t("v59StopNetflow", "Stop NetFlow")) : esc(t("v59StartNetflow", "Start NetFlow :2055"))}</button>
            <button type="button" class="btn xs primary" id="v59-ni-refresh">${ico("refresh", 12)} ${esc(t("v61Refresh", "Refresh"))}</button>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;font-size:11.5px">
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>DHCP Pools & ARP Guard</b>
            <div class="hint" style="margin-top:4px">${(dhcp.pools || []).slice(0, 4).map((p) => `${esc(p.cidr)}: ${p.used}/${p.pool_size} (${p.utilization_pct}%)`).join("<br>") || "No subnets detected"}</div>
            ${(dhcp.alerts || []).slice(0, 3).map((a) => `<div style="color:#f87171;margin-top:3px">⚠ ${esc(a.detail)}</div>`).join("")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>SNMP Traps → Flows</b>
            <div class="hint" style="margin-top:4px">Listener: <b>${traps.running ? `Running (:${traps.port})` : "Stopped"}</b> · ${traps.count || 0} traps</div>
            ${(traps.traps || []).slice(0, 3).map((tr) => `<div style="margin-top:3px"><code>${esc(tr.source_ip)}</code> ${esc(tr.summary)}</div>`).join("")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>NetFlow / sFlow Top-Talkers</b>
            <div class="hint" style="margin-top:4px">Collector: <b>${nf.running ? `Running (:${nf.port})` : "Stopped"}</b> · ${nf.total_flows || 0} flows</div>
            ${(nf.talkers || []).slice(0, 3).map((tk) => `<div style="margin-top:3px"><code>${esc(tk.src_ip)} → ${esc(tk.dst_ip)}:${tk.dst_port}</code> (${(tk.bytes / 1048576).toFixed(2)} MB)</div>`).join("")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>VLAN & Unused Ports >30d</b>
            <div class="hint" style="margin-top:4px">Unused ports: <b>${vlan.unused_count || 0}</b> · VLAN mismatches: <b>${vlan.mismatch_count || 0}</b></div>
            ${(vlan.vlan_mismatches || []).slice(0, 2).map((m) => `<div style="color:#f59e0b;margin-top:3px">⚠ ${esc(m.source)} (VLAN ${esc(m.source_vlan)}) ↔ ${esc(m.target)} (VLAN ${esc(m.target_vlan)})</div>`).join("")}
          </div>
        </div>
      `;
      card.querySelector("#v59-ni-refresh")?.addEventListener("click", renderNetIntelAuditCard);
      card.querySelector("#v59-trap-toggle")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/traps/control", { method: "POST", headers: authHeaders(), body: JSON.stringify({ action: traps.running ? "stop" : "start", port: 1162 }) });
          renderNetIntelAuditCard();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#v59-nf-toggle")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/netflow/control", { method: "POST", headers: authHeaders(), body: JSON.stringify({ action: nf.running ? "stop" : "start", port: 2055 }) });
          renderNetIntelAuditCard();
        } catch (e) { toast(e.message, "err"); }
      });
      applyCardVisibility();
    } catch (_) {}
  }

  // ── 3. Phase 19.2–19.7 Deep Endpoint Control & Fleet App Store Modal ──────
  async function openDeepControlModal(initialTab = "probe") {
    let activeTab = initialTab;
    let agents = [];
    let groups = [];
    try {
      const [ar, gr] = await Promise.all([
        fetchJson("/api/v56/rmm-agent/list", { headers: authHeaders() }).catch(() => ({})),
        fetchJson("/api/v56/rmm-agent/groups", { headers: authHeaders() }).catch(() => ({})),
      ]);
      agents = ar.agents || [];
      groups = gr.groups || [];
    } catch (_) {}

    let bd = document.getElementById("v59-rmm-deep-modal");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v59-rmm-deep-modal";
      bd.style.cssText = "position:fixed;inset:0;z-index:10010;background:rgba(2,6,23,.74);display:flex;align-items:center;justify-content:center;padding:16px";
      document.body.appendChild(bd);
    }

    let agentFilterQ = "";
    const filteredAgents = () => {
      const q = agentFilterQ.trim().toLowerCase();
      if (!q) return agents;
      return agents.filter((a) => `${a.hostname || ""} ${a.agent_id || ""} ${a.os || ""} ${a.device_role || ""} ${a.ip || ""}`.toLowerCase().includes(q));
    };
    const buildAgentOpts = () => filteredAgents().map((a) => `<option value="${esc(a.agent_id || a.id)}">${esc(a.hostname || a.agent_id)} (${esc(a.os || "OS")} · ${esc(a.device_role || "workstation")})</option>`).join("");
    const buildGroupTargetOpts = () => {
      const q = agentFilterQ.trim().toLowerCase();
      const fa = filteredAgents();
      const opts = buildAgentOpts();
      const builtinGrps = [
        ["os:windows", t("v74DcGrpAllWindows", "Group: All Windows")],
        ["os:linux", t("v74DcGrpAllLinux", "Group: All Linux")],
        ["role:server", t("v74DcGrpAllServers", "Group: All Servers")],
        ["role:workstation", t("v74DcGrpAllWorkstations", "Group: All Workstations")],
      ].filter(([, lbl]) => !q || lbl.toLowerCase().includes(q));
      const customGrps = groups.filter((g) => !q || String(g.name || g.group_id || "").toLowerCase().includes(q));
      return [
        (!q ? `<option value="__all__">${esc(t("v74DcAllEnrolled", "All Enrolled Endpoints ({n})").replace("{n}", agents.length))}</option>` : ""),
        (builtinGrps.length || customGrps.length) ? `<optgroup label="${esc(t("v74DcGroupsOsFilters", "Groups & OS Filters"))}">${
          builtinGrps.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("") +
          customGrps.map((g) => `<option value="grp:${esc(g.group_id || g.id)}">${esc(t("v74DcGroupPrefix", "Group:"))} ${esc(g.name || g.group_id)}</option>`).join("")
        }</optgroup>` : "",
        fa.length ? `<optgroup label="${esc(t("v74DcSpecificEndpoint", "Specific Endpoint ({n})").replace("{n}", fa.length))}">${opts}</optgroup>` : "",
      ].filter(Boolean).join("") || `<option value="">${esc(t("v74DcNoMatchEndpoints", "No matching endpoints or groups"))}</option>`;
    };

    const renderBody = async () => {
      const agentOpts = buildAgentOpts();
      const groupTargetOpts = buildGroupTargetOpts();
      const box = bd.querySelector("#v59-dc-body");
      if (!box) return;
      bd.querySelectorAll("[data-v59-tab]").forEach((b) => b.classList.toggle("primary", b.dataset.v59Tab === activeTab));

      if (activeTab === "probe") {
        const [guide, disc] = await Promise.all([
          fetchJson("/api/v59/probe-guide").catch(() => ({})),
          fetchJson("/api/v59/probe-discoveries").catch(() => ({ hosts: [] })),
        ]);
        box.innerHTML = `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("radio", 14)} ${esc(t("v59ProbeToggleTitle", "Server RMM Agent Built-In Network Probe Mode"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <select id="v59-pr-agent" style="min-width:220px">${agentOpts || `<option value="">${esc(t("v74DcNoEnrolledAgents", "No enrolled agents"))}</option>`}</select>
              <input id="v59-pr-cidr" type="text" placeholder="${esc(t("v74DcCidrPh", "Optional subnet CIDR (e.g. 192.168.10.0/24)"))}" style="width:230px" />
              <button type="button" class="btn xs primary" id="v59-pr-on">${esc(t("v74DcEnableProbe", "Enable Probe Mode"))}</button>
              <button type="button" class="btn xs" id="v59-pr-off">${esc(t("v74DcDisable", "Disable"))}</button>
            </div>
            <div class="hint" style="font-size:11.5px">${esc(t("v74DcDiscoveredHosts", "Discovered hosts relayed by Server Agents:"))} <b>${(disc.hosts || []).length}</b></div>
          </div>
          <div class="settings-card" style="margin:0;gap:6px;font-size:12px">
            <h4 style="margin:0">${ico("fileText", 14)} ${esc(guide.title || t("v74DcProbeGuideTitle", "Probe vs. Server Agent Guide"))}</h4>
            <p class="hint" style="margin:0">${esc(guide.summary || "")}</p>
            <div><b>${esc(t("v74DcUseServerProbeWhen", "Use Server RMM Agent Probe Mode when:"))}</b><ul style="margin:4px 0 8px;padding-left:18px;list-style-position:outside">${(guide.when_use_server_agent || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
            <div><b>${esc(t("v74DcUseStandaloneProbeWhen", "Use Standalone Remote Probe when:"))}</b><ul style="margin:4px 0;padding-left:18px;list-style-position:outside">${(guide.when_use_standalone_probe || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
          </div>
        `;
        const doToggle = async (en) => {
          try {
            await fetchJson("/api/v59/agent-probe/toggle", {
              method: "POST", headers: authHeaders(),
              body: JSON.stringify({ agent_id: box.querySelector("#v59-pr-agent")?.value, enabled: en, subnet_cidr: box.querySelector("#v59-pr-cidr")?.value || "" }),
            });
            toast(en ? t("v74DcToastProbeOn", "Server Agent Probe Mode enabled") : t("v74DcToastProbeOff", "Probe Mode disabled"), "ok");
            renderBody();
          } catch (e) { toast(e.message, "err"); }
        };
        box.querySelector("#v59-pr-on")?.addEventListener("click", () => doToggle(true));
        box.querySelector("#v59-pr-off")?.addEventListener("click", () => doToggle(false));
      } else if (activeTab === "files") {
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("folder", 14)} ${esc(t("v59FilesTitle", "Remote File Browser & Transfer"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <select id="v59-fl-agent" style="min-width:220px">${agentOpts || `<option value="">${esc(t("v74DcNoAgents", "No agents"))}</option>`}</select>
              <input id="v59-fl-path" type="text" value="/var/log" placeholder="${esc(t("v74DcRemotePathPh", "Remote path (e.g. C:\\Logs or /var/log)"))}" style="flex:1;min-width:200px" />
              <button type="button" class="btn xs primary" id="v59-fl-ls">${esc(t("v74DcListDir", "List Directory"))}</button>
              <button type="button" class="btn xs" id="v59-fl-dl">${esc(t("v74DcDownloadFile", "Download File"))}</button>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <input id="v59-fl-up-file" type="file" style="font-size:12px" />
              <button type="button" class="btn xs" id="v59-fl-up">${esc(t("v74DcUploadRemote", "Upload to Remote Path"))}</button>
            </div>
            <div id="v59-fl-out" class="hint" style="font-size:12px">${esc(t("v74DcFilesHint", "Queued file commands appear in the endpoint's Command Execution History with full audit logging."))}</div>
          </div>
        `;
        const runFileOp = async (url, body) => {
          try {
            const r = await fetchJson(url, { method: "POST", headers: authHeaders(), body: JSON.stringify(body) });
            box.querySelector("#v59-fl-out").textContent = `✓ ${t("v74DcQueuedOp", "Queued ({op}) — cmd {id}").replace("{op}", r.op || "ok").replace("{id}", r.command_id || t("v74DcDispatched", "dispatched"))}`;
            toast(t("v74DcToastFileQueued", "File operation queued"), "ok");
          } catch (e) { toast(e.message, "err"); }
        };
        box.querySelector("#v59-fl-ls")?.addEventListener("click", () => runFileOp("/api/v59/files/list", { agent_id: box.querySelector("#v59-fl-agent")?.value, path: box.querySelector("#v59-fl-path")?.value }));
        box.querySelector("#v59-fl-dl")?.addEventListener("click", () => runFileOp("/api/v59/files/download", { agent_id: box.querySelector("#v59-fl-agent")?.value, path: box.querySelector("#v59-fl-path")?.value }));
        box.querySelector("#v59-fl-up")?.addEventListener("click", async () => {
          const inp = box.querySelector("#v59-fl-up-file");
          const f = inp?.files?.[0];
          if (!f) { toast(t("v74DcToastSelectFile", "Select a file first"), "warn"); return; }
          const buf = await f.arrayBuffer();
          let bin = "";
          new Uint8Array(buf).forEach((b) => { bin += String.fromCharCode(b); });
          runFileOp("/api/v59/files/upload", { agent_id: box.querySelector("#v59-fl-agent")?.value, dest_path: box.querySelector("#v59-fl-path")?.value, content_b64: btoa(bin) });
        });
      } else if (activeTab === "config") {
        const snaps = await fetchJson("/api/v59/config-snapshots").catch(() => ({ snapshots: [] }));
        box.innerHTML = `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("wrench", 14)} ${esc(t("v59CfgTitle", "Remote Registry / Sysctl / /etc/ Config Editor"))}</h4>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px">
              <select id="v59-cf-agent">${agentOpts || `<option value="">${esc(t("v74DcNoAgents", "No agents"))}</option>`}</select>
              <select id="v59-cf-kind">
                <option value="registry">${esc(t("v74DcKindRegistry", "Windows Registry (HKLM:\\...)"))}</option>
                <option value="sysctl">Linux/macOS sysctl</option>
                <option value="etc_file">${esc(t("v74DcKindEtcFile", "Linux/macOS /etc/ File"))}</option>
              </select>
              <input id="v59-cf-key" type="text" placeholder="${esc(t("v74DcKeyPathPh", "Key or /etc/ path"))}" />
              <input id="v59-cf-valname" type="text" placeholder="${esc(t("v74DcValNamePh", "Registry Value Name (optional)"))}" />
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
              <textarea id="v59-cf-old" rows="2" placeholder="${esc(t("v74DcOldValPh", "Previous value (for diff & rollback)"))}"></textarea>
              <textarea id="v59-cf-new" rows="2" placeholder="${esc(t("v74DcNewValPh", "New value to apply"))}"></textarea>
            </div>
            <div style="display:flex;gap:8px">
              <button type="button" class="btn xs" id="v59-cf-read">${esc(t("v74DcReadCurrent", "Read Current"))}</button>
              <button type="button" class="btn xs primary" id="v59-cf-write">${esc(t("v74DcApplySnapshot", "Apply + Save Snapshot"))}</button>
            </div>
          </div>
          <div class="settings-card" style="margin:0;gap:6px">
            <h4 style="margin:0">${esc(t("v74DcSnapshotsTitle", "Recent Before/After Snapshots & 1-Click Rollback"))}</h4>
            ${(snaps.snapshots || []).slice(0, 8).map((s) => `
              <div style="padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:11.5px;display:flex;justify-content:space-between;align-items:center;gap:8px">
                <div><b>${esc(s.target_kind)}</b> <code>${esc(s.key_or_path)}</code> ${s.value_name ? `[${esc(s.value_name)}]` : ""} · <span class="hint">${esc(s.created_at)}</span></div>
                <button type="button" class="btn xs" data-v59-rb="${esc(s.id)}">${esc(t("v74DcRollback", "Rollback"))}</button>
              </div>
            `).join("") || `<div class="hint">${esc(t("v74DcNoSnapshots", "No config change snapshots yet."))}</div>`}
          </div>
        `;
        box.querySelector("#v59-cf-read")?.addEventListener("click", async () => {
          try {
            await fetchJson("/api/v59/config/read", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: box.querySelector("#v59-cf-agent")?.value, target_kind: box.querySelector("#v59-cf-kind")?.value, key_or_path: box.querySelector("#v59-cf-key")?.value, value_name: box.querySelector("#v59-cf-valname")?.value }) });
            toast(t("v74DcToastCfgRead", "Config read queued"), "ok");
          } catch (e) { toast(e.message, "err"); }
        });
        box.querySelector("#v59-cf-write")?.addEventListener("click", async () => {
          try {
            await fetchJson("/api/v59/config/write", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: box.querySelector("#v59-cf-agent")?.value, target_kind: box.querySelector("#v59-cf-kind")?.value, key_or_path: box.querySelector("#v59-cf-key")?.value, value_name: box.querySelector("#v59-cf-valname")?.value, old_value: box.querySelector("#v59-cf-old")?.value, new_value: box.querySelector("#v59-cf-new")?.value }) });
            toast(t("v74DcToastCfgWrite", "Config write queued + snapshot saved"), "ok");
            renderBody();
          } catch (e) { toast(e.message, "err"); }
        });
        box.querySelectorAll("[data-v59-rb]").forEach((b) => b.addEventListener("click", async () => {
          try {
            await fetchJson("/api/v59/config/rollback", { method: "POST", headers: authHeaders(), body: JSON.stringify({ snapshot_id: b.dataset.v59Rb }) });
            toast(t("v74DcToastRollback", "Rollback queued"), "ok");
            renderBody();
          } catch (e) { toast(e.message, "err"); }
        }));
      } else if (activeTab === "apps") {
        const cat = await fetchJson("/api/v59/software-catalog").catch(() => ({ catalog: [] }));
        const parseTarget = (val) => {
          if (!val || val === "__all__") return {};
          if (val.startsWith("os:")) return { os_filter: val.slice(3) };
          if (val.startsWith("role:")) return { role_filter: val.slice(5) };
          if (val.startsWith("grp:")) return { group_id: val.slice(4) };
          return { agent_ids: [val] };
        };
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <h4 style="margin:0">${ico("box", 14)} ${esc(t("v59AppsTitle", "Zero-Touch Software Deployment Catalog"))}</h4>
              <select id="v59-app-agent" style="min-width:240px">${groupTargetOpts}</select>
            </div>
            <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:6px;align-items:center">
              <select id="v59-cust-mgr" style="width:120px">
                <option value="winget">winget</option>
                <option value="choco">choco</option>
                <option value="apt">apt</option>
                <option value="dnf">dnf</option>
                <option value="pacman">pacman</option>
                <option value="zypper">zypper</option>
                <option value="apk">apk</option>
                <option value="flatpak">flatpak</option>
                <option value="snap">snap</option>
                <option value="brew">brew</option>
              </select>
              <input id="v59-cust-pkg" type="text" placeholder="${esc(t("v74DcPkgIdPh", "Package ID (e.g. sysinternals, VideoLAN.VLC, htop)"))}" style="flex:1.4;min-width:190px" />
              <input id="v59-cust-name" type="text" placeholder="${esc(t("v74DcDisplayNamePh", "Display Name (optional)"))}" style="flex:1;min-width:140px" />
              <button type="button" class="btn xs primary" id="v59-cust-install">${esc(t("v74DcInstallNow", "Install Now"))}</button>
              <button type="button" class="btn xs" id="v59-cust-add">${esc(t("v74DcAddToCatalog", "+ Add to Catalog"))}</button>
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px">
              ${(cat.catalog || []).map((a) => `
                <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:6px">
                  <div style="font-weight:700;font-size:12.5px">${esc(a.name)} <span class="badge" style="font-size:10px">${esc(a.category)}</span></div>
                  <div class="hint" style="font-size:10.5px">${["winget", "choco", "apt", "dnf", "pacman", "zypper", "apk", "flatpak", "snap", "brew"].map((k) => a[k] && `${k}:${a[k]}`).filter(Boolean).join(" · ")}</div>
                  <div style="display:flex;gap:6px;margin-top:auto">
                    <button type="button" class="btn xs primary" data-app-act="install" data-app-id="${esc(a.id)}">${esc(t("v74DcInstall", "Install"))}</button>
                    <button type="button" class="btn xs" data-app-act="uninstall" data-app-id="${esc(a.id)}">${esc(t("v74DcUninstall", "Uninstall"))}</button>
                  </div>
                </div>
              `).join("")}
            </div>
          </div>
        `;
        box.querySelector("#v59-cust-install")?.addEventListener("click", async () => {
          const mgr = box.querySelector("#v59-cust-mgr")?.value || "winget";
          const pkg = (box.querySelector("#v59-cust-pkg")?.value || "").trim();
          if (!pkg) { toast(t("v74DcToastEnterPkg", "Enter a package ID first"), "err"); return; }
          const tgt = parseTarget(box.querySelector("#v59-app-agent")?.value);
          try {
            const r = await fetchJson("/api/v59/software/deploy", {
              method: "POST", headers: authHeaders(),
              body: JSON.stringify(Object.assign({ action: "install", custom_pkg: pkg, pkg_manager: mgr }, tgt)),
            });
            toast(t("v74DcToastQueuedPkgInstall", "Queued {mgr} install {pkg} on {n} endpoint(s)").replace("{mgr}", mgr).replace("{pkg}", pkg).replace("{n}", (r.deployment?.results || []).length), "ok");
          } catch (e) { toast(e.message, "err"); }
        });
        box.querySelector("#v59-cust-add")?.addEventListener("click", async () => {
          const mgr = box.querySelector("#v59-cust-mgr")?.value || "winget";
          const pkg = (box.querySelector("#v59-cust-pkg")?.value || "").trim();
          const name = (box.querySelector("#v59-cust-name")?.value || "").trim() || pkg;
          if (!pkg) { toast(t("v74DcToastEnterPkg", "Enter a package ID first"), "err"); return; }
          const payload = { name, category: "Custom", [mgr]: pkg };
          try {
            await fetchJson("/api/v59/software/save", { method: "POST", headers: authHeaders(), body: JSON.stringify(payload) });
            toast(t("v74DcToastAddedCatalog", "Added {name} ({mgr}:{pkg}) to catalog").replace("{name}", name).replace("{mgr}", mgr).replace("{pkg}", pkg), "ok");
            renderBody();
          } catch (e) { toast(e.message, "err"); }
        });
        box.querySelectorAll("[data-app-act]").forEach((b) => b.addEventListener("click", async () => {
          const tgt = parseTarget(box.querySelector("#v59-app-agent")?.value);
          try {
            const r = await fetchJson("/api/v59/software/deploy", {
              method: "POST", headers: authHeaders(),
              body: JSON.stringify(Object.assign({ app_id: b.dataset.appId, action: b.dataset.appAct }, tgt)),
            });
            toast(t("v74DcToastQueuedAct", "Queued {act} on {n} endpoint(s)").replace("{act}", b.dataset.appAct).replace("{n}", (r.deployment?.results || []).length), "ok");
          } catch (e) { toast(e.message, "err"); }
        }));
      } else if (activeTab === "usb") {
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("shield", 14)} ${esc(t("v59UsbTitle", "USB & Removable Media Guard + Server Role Control"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <select id="v59-usb-agent" style="min-width:220px">${agentOpts || `<option value="">${esc(t("v74DcNoAgents", "No agents"))}</option>`}</select>
              <select id="v59-usb-role">
                <option value="server">${esc(t("v74DcRoleSetServer", "Set Role: Server (Manual Lock)"))}</option>
                <option value="workstation">${esc(t("v74DcRoleSetWorkstation", "Set Role: Workstation (Manual Lock)"))}</option>
                <option value="auto">${esc(t("v74DcRoleAuto", "Role: Auto-Detect"))}</option>
              </select>
              <button type="button" class="btn xs" id="v59-usb-setrole">${esc(t("v74DcApplyRole", "Apply Role"))}</button>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn xs primary" data-usb-act="disable_removable">${esc(t("v74DcUsbDisableRemovable", "Disable USB Removable Storage"))}</button>
              <button type="button" class="btn xs" data-usb-act="grant_temp_30m">${esc(t("v74DcUsbGrantTemp", "Grant Temp USB Access (30 min)"))}</button>
              <button type="button" class="btn xs" data-usb-act="enable_removable">${esc(t("v74DcUsbReEnable", "Re-Enable USB Storage"))}</button>
            </div>
            <div style="padding:10px;border:1px solid rgba(239,68,68,.5);border-radius:8px;background:rgba(239,68,68,.07);display:flex;flex-direction:column;gap:6px">
              <strong style="font-size:12px;color:#f87171">${esc(t("v74DcUsbFullTitle", "Server-Only Full USB Port Disable (Includes HID)"))}</strong>
              <label style="display:flex;align-items:center;gap:6px;font-size:11.5px;cursor:pointer">
                <input type="checkbox" id="v59-usb-hid-chk" />
                <span>${esc(t("v74DcUsbHidConfirm", "I confirm this endpoint is a Server and disabling all USB ports will lock out local USB keyboards/mice."))}</span>
              </label>
              <div><button type="button" class="btn xs" id="v59-usb-full-off" style="color:#f87171;border-color:#ef4444">${esc(t("v74DcUsbDisableAll", "Disable ALL USB Ports (Server Only)"))}</button></div>
            </div>
          </div>
        `;
        box.querySelector("#v59-usb-setrole")?.addEventListener("click", async () => {
          try {
            const r = await fetchJson("/api/v59/agent/role", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: box.querySelector("#v59-usb-agent")?.value, role: box.querySelector("#v59-usb-role")?.value, locked: true }) });
            toast(t("v74DcToastRoleUpdated", "Role updated: {role} (locked={locked})").replace("{role}", r.device_role).replace("{locked}", r.role_locked), "ok");
          } catch (e) { toast(e.message, "err"); }
        });
        box.querySelectorAll("[data-usb-act]").forEach((b) => b.addEventListener("click", async () => {
          try {
            await fetchJson("/api/v59/usb/policy", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: box.querySelector("#v59-usb-agent")?.value, action: b.dataset.usbAct }) });
            toast(t("v74DcToastUsbQueued", "USB policy queued: {act}").replace("{act}", b.dataset.usbAct), "ok");
          } catch (e) { toast(e.message, "err"); }
        }));
        box.querySelector("#v59-usb-full-off")?.addEventListener("click", async () => {
          const ok = Boolean(box.querySelector("#v59-usb-hid-chk")?.checked);
          try {
            await fetchJson("/api/v59/usb/policy", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: box.querySelector("#v59-usb-agent")?.value, action: "disable_all_usb_server", confirm_hid_lockout: ok }) });
            toast(t("v74DcToastUsbFullQueued", "Server-only full USB disable queued"), "ok");
          } catch (e) { toast(e.message, "err"); }
        });
      } else if (activeTab === "macos") {
        const post = await fetchJson("/api/v59/macos/posture").catch(() => ({ items: [] }));
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("key", 14)} ${esc(t("v59MacTitle", "macOS FileVault Escrow & SIP / Gatekeeper / MDM Posture"))}</h4>
            ${(post.items || []).map((m) => `
              <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px">
                <div>
                  <b>${esc(m.agent_id)}</b> ·
                  <span class="badge ${m.filevault_enabled ? "ok" : "err"}">FileVault: ${esc(m.filevault_enabled ? t("v74DcOn", "ON") : t("v74DcOff", "OFF"))}</span>
                  <span class="badge ${m.sip_enabled ? "ok" : "warn"}">SIP: ${esc(m.sip_enabled ? t("v74DcOn", "ON") : t("v74DcOff", "OFF"))}</span>
                  <span class="badge ${m.gatekeeper_enabled ? "ok" : "warn"}">Gatekeeper: ${esc(m.gatekeeper_enabled ? t("v74DcOn", "ON") : t("v74DcOff", "OFF"))}</span>
                  <span class="badge ${m.firewall_enabled ? "ok" : "warn"}">${esc(t("v74DcFirewall", "Firewall:"))} ${esc(m.firewall_enabled ? t("v74DcOn", "ON") : t("v74DcOff", "OFF"))}</span>
                  ${m.mdm_enrolled ? `<span class="badge ok">MDM: ${esc(m.mdm_vendor || t("v74DcMdmEnrolled", "Enrolled"))}</span>` : `<span class="badge">MDM: ${esc(t("v74DcMdmNone", "None"))}</span>`}
                </div>
                ${m.has_escrow_key ? `<button type="button" class="btn xs" data-fv-rev="${esc(m.agent_id)}">${esc(t("v74DcRevealPrk", "Reveal PRK ({hint})").replace("{hint}", m.key_hint ?? ""))}</button>` : ""}
              </div>
            `).join("") || `<div class="hint">${esc(t("v74DcNoMacPosture", "No macOS FileVault posture reports escrowed yet."))}</div>`}
          </div>
        `;
        box.querySelectorAll("[data-fv-rev]").forEach((b) => b.addEventListener("click", async () => {
          try {
            const r = await fetchJson("/api/v59/macos/filevault/reveal", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: b.dataset.fvRev, reason: "RMM Console Reveal" }) });
            (window.LanMapUI?.alert || alert)(`FileVault PRK (${r.agent_id}):\n${r.recovery_key}`);
          } catch (e) { toast(e.message, "err"); }
        }));
      }
    };

    bd.innerHTML = `
      <div class="modal-card" style="max-width:880px;width:100%;max-height:86vh;display:flex;flex-direction:column;overflow:hidden">
        <div class="modal-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 16)} ${esc(t("v59DeepControlTitle", "RMM Deep Endpoint Control & Fleet App Store"))}</h3>
          <button type="button" class="btn xs" id="v59-dc-x">✕</button>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;padding:10px 14px;border-bottom:1px solid var(--border);background:var(--panel2)">
          <button type="button" class="btn xs" data-v59-tab="probe">${esc(t("v74DcTabProbe", "Server Probe Mode"))}</button>
          <button type="button" class="btn xs" data-v59-tab="files">${esc(t("v74DcTabFiles", "File Browser"))}</button>
          <button type="button" class="btn xs" data-v59-tab="config">${esc(t("v74DcTabConfig", "Registry / Config"))}</button>
          <button type="button" class="btn xs" data-v59-tab="apps">${esc(t("v74DcTabApps", "App Store"))}</button>
          <button type="button" class="btn xs" data-v59-tab="usb">${esc(t("v74DcTabUsb", "USB Guard"))}</button>
          <button type="button" class="btn xs" data-v59-tab="macos">macOS FileVault</button>
          <input id="v59-dc-search" type="search" placeholder="${esc(t("searchPlaceholder", "Filter endpoints (host / OS / IP)…"))}" style="margin-left:auto;min-width:190px;max-width:260px;font-size:11.5px;padding:3px 8px" />
        </div>
        <div id="v59-dc-body" style="padding:14px;overflow:auto"></div>
      </div>
    `;
    bd.onclick = (e) => { if (e.target === bd) bd.remove(); };
    bd.querySelector("#v59-dc-x")?.addEventListener("click", () => bd.remove());
    bd.querySelectorAll("[data-v59-tab]").forEach((b) => b.addEventListener("click", () => { activeTab = b.dataset.v59Tab; renderBody(); }));
    bd.querySelector("#v59-dc-search")?.addEventListener("input", (ev) => {
      agentFilterQ = ev.target.value || "";
      renderBody();
    });
    renderBody();
  }

  function injectRmmDeepControlButton() {
    const rmmView = document.getElementById("rmm-view");
    if (!rmmView) return;
    const bar = rmmView.querySelector("[data-rmm-sub]")?.parentElement;
    if (!bar) return;
    const rightGroup = bar.querySelector("div[style*='margin-left:auto']");
    if (!bar.querySelector("#v59-rmm-apps-btn")) {
      const appBtn = document.createElement("button");
      appBtn.type = "button";
      appBtn.id = "v59-rmm-apps-btn";
      appBtn.className = "btn xs primary";
      appBtn.innerHTML = `${ico("box", 13)} ${esc(t("v74DcAppStoreBtn", "App Store (winget / choco / apt)"))}`;
      appBtn.addEventListener("click", () => openDeepControlModal("apps"));
      if (rightGroup) bar.insertBefore(appBtn, rightGroup);
      else bar.appendChild(appBtn);
    }
    if (!bar.querySelector("#v59-rmm-deep-btn")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v59-rmm-deep-btn";
      btn.className = "btn xs";
      btn.innerHTML = `${ico("shield", 13)} ${esc(t("v59DeepControlBtn", "Deep Control & Apps"))}`;
      btn.addEventListener("click", () => openDeepControlModal("probe"));
      if (rightGroup) bar.insertBefore(btn, rightGroup);
      else bar.appendChild(btn);
    }
  }

  window.LanMapV59 = { injectRmmDeepControlButton, openDeepControlModal };

  function observeRmmView() {
    const rmmView = document.getElementById("rmm-view");
    if (!rmmView || rmmView.__v59Observed) return;
    rmmView.__v59Observed = true;
    const obs = new MutationObserver(() => injectRmmDeepControlButton());
    obs.observe(rmmView, { childList: true, subtree: true });
    injectRmmDeepControlButton();
  }

  function boot() {
    mountAuditAndStatsHeaders();
    renderDnsblAuditCard();
    renderMxToolboxSettingsCard();
    renderNetIntelAuditCard();
    renderSettingsCardVisCard();
    applyCardVisibility();
    observeRmmView();
    // Re-apply visibility & inject RMM button when tabs switch or dynamic cards finish loading
    ["tab-stats", "tab-audit", "tab-settings", "tab-rmm"].forEach((tid) => {
      document.getElementById(tid)?.addEventListener("click", () => {
        setTimeout(() => {
          mountAuditAndStatsHeaders();
          if (tid === "tab-audit") { renderDnsblAuditCard(); renderNetIntelAuditCard(); }
          if (tid === "tab-settings") { renderSettingsCardVisCard(); renderMxToolboxSettingsCard(); }
          if (tid === "tab-rmm") injectRmmDeepControlButton();
          applyCardVisibility();
        }, 180);
      });
    });
    setTimeout(() => {
      mountAuditAndStatsHeaders();
      applyCardVisibility();
      injectRmmDeepControlButton();
    }, 900);
  }

  window.LanMapV59 = {
    openCardVisibilityModal,
    openDeepControlModal,
    renderDnsblAuditCard,
    applyCardVisibility,
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* ═══ formerly lannoc-v62.js ═══ */
/* LAN NOC Phase 20 (v62) UI Module (20.10–20.15):
 * - 20.10 Agent-Assisted Live Packet Capture (Tools tab)
 * - 20.11 Internal Private CA & LAN SSL/TLS Auto-Cert Manager (Settings -> Security)
 * - 20.12 Third-Party App Auto-Patching Policy (Settings -> MSP & RMM)
 * - 20.13 Visual WAN Traceroute & ISP Peering Hop Map (Tools tab)
 * - 20.14 Bufferbloat Grade (A+–F) Monitor (Stats tab)
 * - 20.15 IPAM Subnet Calculator, Stale-IP Reclamation & DNS Zone Export (IPAM tab)
 */
(() => {
  "use strict";
  const C = window.LanMapCore || {};
  const t = (k, fb) => (C.t ? C.t(k, fb) : (window.LanMapI18n?.t ? window.LanMapI18n.t(k) || fb : fb));
  const esc = (s) => (C.esc ? C.esc(s) : String(s == null ? "" : s).replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m])));
  const ico = (n, sz = 14) => (C.ico ? C.ico(n, sz) : (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(n, sz, true) : ""));
  const toast = (msg) => (C.toast ? C.toast(msg) : window.LanMapUI?.toast?.(msg, "ok"));
  const authHeaders = () => (C.authHeaders ? C.authHeaders() : { "Content-Type": "application/json" });
  const fetchJson = async (url, opts = {}) => {
    if (C.fetchJson) return C.fetchJson(url, opts);
    const r = await fetch(url, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || ("HTTP " + r.status));
    return d;
  };

  // 20.11 Internal Private CA (Settings -> Security)
  async function renderPrivateCaCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v62-ca-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v62-ca-card";
      card.className = "settings-card hidden";
      card.dataset.v26Cat = "security";
      card.dataset.settingsCat = "security";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    let st = { initialized: false, certs: [] };
    try { st = await fetchJson("/api/v62/ca/status"); } catch (_) {}
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("lock", 16)} ${esc(t("v71CaTitle", "Internal Private CA & LAN SSL/TLS Auto-Cert Manager"))}</h3>
        <span class="badge ${st.initialized ? "ok" : ""}">${st.initialized ? "Active CA" : "Not Initialized"}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v71CaDesc", "Mint and track internal HTTPS certificates for switches, iLO, Proxmox, NAS, and printers alongside Let's Encrypt ACME."))}</div>
      ${!st.initialized ? `
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <input id="v62-ca-cn" type="text" value="LAN NOC Internal Root CA" style="flex:1;min-width:200px" />
          <button type="button" class="btn xs primary" id="v62-ca-init">${esc(t("v71CaInit", "Initialize Root CA"))}</button>
        </div>
      ` : `
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">Root CA: <strong>${esc(st.root_cn)}</strong> · Serial <code>${esc(st.serial)}</code> · Expires ${esc((st.expires_at || "").slice(0, 10))}</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
          <input id="v62-crt-cn" type="text" placeholder="CN (e.g. proxmox.lan.local)" style="flex:1;min-width:170px" />
          <input id="v62-crt-sans" type="text" placeholder="SANs (comma-sep IPs/DNS)" style="flex:1;min-width:170px" />
          <button type="button" class="btn xs primary" id="v62-crt-issue">${esc(t("v71CaIssue", "Issue Cert"))}</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px">
          ${(st.certs || []).slice(0, 8).map((c) => `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px">
              <div><strong>${esc(c.common_name)}</strong> <span class="badge ${c.status === "active" ? "ok" : "err"}">${esc(c.status)}</span> <span class="hint">exp ${esc((c.expires_at || "").slice(0, 10))}</span></div>
              ${c.status === "active" ? `<button type="button" class="btn xs v62-crt-rev" data-cid="${esc(c.cert_id)}">Revoke</button>` : ""}
            </div>`).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v71CaNone", "No internal certificates issued yet."))}</div>`}
        </div>
      `}
    `;
    card.querySelector("#v62-ca-init")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v62/ca/init", { method: "POST", headers: authHeaders(), body: JSON.stringify({ root_cn: card.querySelector("#v62-ca-cn")?.value }) });
        toast("Internal Root CA initialized");
        renderPrivateCaCard();
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v62-crt-issue")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v62/ca/issue", { method: "POST", headers: authHeaders(), body: JSON.stringify({ common_name: card.querySelector("#v62-crt-cn")?.value, sans: card.querySelector("#v62-crt-sans")?.value }) });
        toast("Internal certificate issued");
        renderPrivateCaCard();
      } catch (e) { toast(e.message); }
    });
    card.querySelectorAll(".v62-crt-rev").forEach((b) => b.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v62/ca/revoke", { method: "POST", headers: authHeaders(), body: JSON.stringify({ cert_id: b.dataset.cid }) });
        renderPrivateCaCard();
      } catch (e) { toast(e.message); }
    }));
  }

  // 20.12 Third-Party App Auto-Patching (Settings -> MSP & RMM)
  async function renderAppPatchingCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v62-apppatch-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v62-apppatch-card";
      card.className = "settings-card hidden";
      card.dataset.v26Cat = "rmm";
      card.dataset.settingsCat = "rmm";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    let pol = { enabled: true, apps: [] };
    try { pol = await fetchJson("/api/v62/app-patching/policy"); } catch (_) {}
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("download", 16)} ${esc(t("v71ApTitle", "Third-Party App Auto-Patching (winget / apt / brew)"))}</h3>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v62-ap-en" ${pol.enabled ? "checked" : ""} /> ${esc(t("v74ApEnabled", "Run on schedule"))}</label>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v71ApDesc", "Automatically keep common third-party apps updated across endpoints with per-app Allow/Block rules and CVE urgency badges."))}</div>
      <div class="hint" style="font-size:11.5px;margin:0 0 6px">${esc(t("v74ApPerAppHint", "Per app: ticked = updated automatically, unticked = never updated by LAN NOC. A single endpoint can also be left out from its endpoint page (Installed apps)."))}</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:6px;margin-bottom:8px">
        ${(pol.apps || []).map((a) => `
          <label class="check-row" style="padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px;justify-content:space-between;${a.rule === "block" ? "opacity:.7" : ""}">
            <span><input type="checkbox" class="v62-ap-cb" data-aid="${esc(a.id)}" ${a.rule !== "block" ? "checked" : ""} /> ${esc(a.name)}</span>
            <span style="display:flex;gap:4px;align-items:center">
              <span class="badge" style="font-size:9.5px">${esc(a.rule === "block" ? t("v74ApNever", "never update") : t("v74ApAuto", "auto-update"))}</span>
              <span class="badge ${a.cve_urgency === "high" ? "err" : ""}" style="font-size:9.5px">${esc(a.cve_urgency || "med")}</span>
            </span>
          </label>`).join("")}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:12px">
        <label style="display:flex;align-items:center;gap:6px">${esc(t("v74ApCadence", "Schedule"))}
          <select id="v62-ap-cad"><option value="weekly" ${pol.cadence !== "daily" ? "selected" : ""}>${esc(t("v56RmmInt10080", "Weekly"))}</option><option value="daily" ${pol.cadence === "daily" ? "selected" : ""}>${esc(t("v56RmmInt1440", "Daily"))}</option></select>
        </label>
        <label style="display:flex;align-items:center;gap:6px">${esc(t("v74ApWindow", "Maintenance window (server time)"))}
          <input id="v62-ap-win" type="text" value="${esc(pol.maintenance_window || "Sun 03:00")}" placeholder="Sun 03:00" style="width:110px" />
        </label>
      </div>
      <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("v74ApHow", "Ticked apps are updated where they are installed (winget on Windows, Homebrew on macOS, apt on Linux), on every online endpoint that allows remote execution. Apps that are not installed are never added."))}
        ${pol.last_run_at ? `<br>${esc(t("v74ApLast", "Last run"))}: ${esc(window.LanMapI18n?.formatTs?.(pol.last_run_at) || pol.last_run_at)}${pol.last_run_result && pol.last_run_result.sent != null ? ` · ${esc(t("v74ApSentTo", "sent to {n} endpoint(s)").replace("{n}", pol.last_run_result.sent))}` : ""}` : ""}</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v62-ap-save">${esc(t("v71ApSave", "Save App Policy"))}</button>
        <button type="button" class="btn xs" id="v62-ap-dry">${esc(t("v74ApPreview", "Preview scripts"))}</button>
        <button type="button" class="btn xs" id="v62-ap-run">${ico("play", 12)} ${esc(t("v74ApRunNow", "Update now"))}</button>
      </div>
      <pre id="v62-ap-out" style="display:none;margin:8px 0 0;max-height:260px;overflow:auto;padding:8px;border-radius:8px;background:var(--panel2);border:1px solid var(--border);font-size:11px;white-space:pre-wrap"></pre>
    `;
    card.querySelector("#v62-ap-save")?.addEventListener("click", async () => {
      const rules = {};
      card.querySelectorAll(".v62-ap-cb").forEach((cb) => { rules[cb.dataset.aid] = cb.checked ? "allow" : "block"; });
      try {
        await fetchJson("/api/v62/app-patching/policy", { method: "POST", headers: authHeaders(), body: JSON.stringify({ enabled: Boolean(card.querySelector("#v62-ap-en")?.checked), rules, cadence: card.querySelector("#v62-ap-cad")?.value || "weekly", maintenance_window: card.querySelector("#v62-ap-win")?.value || "Sun 03:00" }) });
        toast(t("v74ApSaved", "App patching policy saved."));
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v62-ap-dry")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v62/app-patching/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ dry_run: true }) });
        const out = card.querySelector("#v62-ap-out");
        const sc = r.scripts || {};
        out.textContent = ["windows", "macos", "linux"].map((k) => `# ${k}\n${sc[k] || "(nothing to do)"}`).join("\n\n");
        out.style.display = "block";
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v62-ap-run")?.addEventListener("click", async () => {
      const ask = t("v74ApRunQ", "Update the ticked apps now on every online endpoint that allows remote execution?");
      const ok = window.LanMapUI?.confirm ? await window.LanMapUI.confirm(ask) : window.confirm(ask);
      if (!ok) return;
      try {
        const r = await fetchJson("/api/v62/app-patching/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ dry_run: false }) });
        toast(t("v74ApSentTo", "sent to {n} endpoint(s)").replace("{n}", r.sent ?? 0));
        renderAppPatchingCard?.();
      } catch (e) { toast(e.message); }
    });
  }

  // 20.15 IPAM Subnet Calculator, Stale-IP Reclamation & DNS Zone Export (IPAM tab)
  function renderIpamToolsPanel() {
    const t = (k, fb) => (window.LanMapCore ? window.LanMapCore.t(k, fb) : (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb));
    const view = document.getElementById("ipam-view");
    if (!view || document.getElementById("v62-ipam-tools")) return;
    const box = document.createElement("div");
    box.id = "v62-ipam-tools";
    box.className = "ipam-card";
    box.style.cssText = "margin-bottom:14px";
    box.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("network", 15)} ${esc(t("v62IpamTitle", "CIDR Subnet Calculator, Stale-IP Reclamation & DNS Zone Export"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <input id="v62-dns-dom" type="text" value="lan.local" aria-label="DNS domain" title="DNS domain" style="width:110px;font-family:monospace;font-size:11.5px" />
          <input id="v62-dns-ns" type="text" value="" placeholder="ns1 IP" aria-label="ns1 IP" title="ns1 IP" style="width:96px;font-family:monospace;font-size:11.5px" />
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=bind" download="lan.zone">BIND Zone</a>
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=pihole" download="pihole-dnsmasq.conf">Pi-hole / dnsmasq</a>
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=adguard" download="adguard-rewrites.txt">AdGuard</a>
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=csv" download="dhcp-dns-export.csv">CSV</a>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <input id="v62-cidr-in" type="text" value="192.168.0.0/24" style="width:170px;font-family:monospace" />
        <input id="v62-cidr-split" type="number" min="8" max="30" placeholder="${esc(t("v62IpamSplitPh", "Split /prefix (e.g. 26)"))}" style="width:160px" />
        <button type="button" class="btn xs primary" id="v62-cidr-go">${esc(t("v62IpamCalcBtn", "Calculate"))}</button>
        <button type="button" class="btn xs" id="v62-stale-go">${esc(t("v62IpamStaleBtn", "Find Stale IPs (>60d)"))}</button>
      </div>
      <div id="v62-ipam-out" class="hint" style="margin-top:8px;font-size:12px"></div>
    `;
    view.prepend(box);
    // the zone was always lan.local with a name server that had no address
    const nsIn = box.querySelector("#v62-dns-ns");
    if (nsIn && !nsIn.value) nsIn.value = String(window.LanMapApp?.getData?.()?.meta?.gateway || "");
    const syncDnsLinks = () => {
      const dom = encodeURIComponent((box.querySelector("#v62-dns-dom")?.value || "lan.local").trim());
      const ns = encodeURIComponent((nsIn?.value || "").trim());
      box.querySelectorAll('a[href^="/api/v62/ipam/export-dns"]').forEach((a) => {
        const fmt = new URL(a.href, location.origin).searchParams.get("format") || "bind";
        a.href = `/api/v62/ipam/export-dns?format=${fmt}&domain=${dom}&ns=${ns}`;
      });
    };
    box.querySelector("#v62-dns-dom")?.addEventListener("input", syncDnsLinks);
    nsIn?.addEventListener("input", syncDnsLinks);
    syncDnsLinks();
    box.querySelector("#v62-cidr-go")?.addEventListener("click", async () => {
      const cidr = box.querySelector("#v62-cidr-in")?.value || "192.168.0.0/24";
      const sp = box.querySelector("#v62-cidr-split")?.value || "";
      try {
        const r = await fetchJson(`/api/v62/ipam/calc?cidr=${encodeURIComponent(cidr)}&split=${encodeURIComponent(sp)}`);
        box.querySelector("#v62-ipam-out").innerHTML = `<strong>${esc(r.cidr)}</strong> · Mask <code>${esc(r.netmask)}</code> · Usable: <code>${esc(r.first_usable)} – ${esc(r.last_usable)}</code> (${r.usable_hosts} hosts)${r.split_error ? `<div style="margin-top:4px;color:var(--warn,#f59e0b)">${esc(r.split_error)}</div>` : ""}${r.subnets?.length ? `<div style="margin-top:4px">Subnets (${r.subnet_total > r.subnets.length ? `${r.subnets.length} / ${r.subnet_total}` : r.subnets.length}): <code>${esc(r.subnets.slice(0, 16).join(", "))}</code></div>` : ""}`;
      } catch (e) { box.querySelector("#v62-ipam-out").textContent = e.message; }
    });
    box.querySelector("#v62-stale-go")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v62/ipam/stale?days=60");
        box.querySelector("#v62-ipam-out").innerHTML = r.count
          ? `Found <strong>${r.count}</strong> stale offline IP(s) (&gt;60d): ${r.items.slice(0, 10).map((x) => `<code>${esc(x.ip)}</code> (${esc(x.label)}, ${x.days_offline}d)`).join(", ")}`
          : "No stale offline reserved IPs (&gt;60d) found.";
      } catch (e) { box.querySelector("#v62-ipam-out").textContent = e.message; }
    });
  }

  // 20.10 Live PCAP + 20.13 WAN Traceroute (Uniform Launcher Card inside Tools -> NOC Utilities grid)
  function openWanTracePcapModal() {
    const t = (k, fb) => (window.LanMapCore ? window.LanMapCore.t(k, fb) : (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb));
    const wrap = document.createElement("div");
    wrap.style.cssText = "width:100%;max-width:100%;box-sizing:border-box;display:flex;flex-direction:column;gap:14px";
    wrap.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:8px">
        <div style="font-size:12.5px;font-weight:700">${esc(t("v62WanTracePcapTitle", "Visual WAN Traceroute & Live PCAP"))}</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <input id="v62-tr-tgt" type="text" value="1.1.1.1" style="flex:1;min-width:160px;font-family:monospace" />
          <button type="button" class="btn xs primary" id="v62-tr-run" style="white-space:nowrap">${esc(t("v56RunBtn", "Run"))} WAN Traceroute</button>
        </div>
        <div id="v62-tr-out" class="hint" style="font-size:11.5px;margin:0">${esc(t("v62WanTracePcapDesc", "Pinpoint ISP hop latency spikes with visual WAN traceroute and trigger time-boxed BPF packet captures on any RMM agent."))}</div>
      </div>
      <div style="border-top:1px solid var(--border);padding-top:12px;display:flex;flex-direction:column;gap:8px">
        <div style="font-size:12.5px;font-weight:700">${esc(t("v71PcapTitle", "Live Packet Capture (PCAP)"))}</div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px">
          <input id="v62-pcap-aid" type="text" placeholder="Agent ID" />
          <input id="v62-pcap-bpf" type="text" placeholder="BPF (e.g. port 443)" style="font-family:monospace" />
          <input id="v62-pcap-dur" type="number" value="20" min="10" max="60" title="Seconds (10-60)" />
        </div>
        <div>
          <button type="button" class="btn xs primary" id="v62-pcap-go">${esc(t("v71PcapGo", "Queue PCAP Capture"))}</button>
        </div>
        <div id="v62-pcap-out" class="hint" style="font-size:11.5px;margin:0"></div>
      </div>
    `;
    window.LanMapUI?.openModal?.({ title: t("v62WanTracePcapTitle", "Visual WAN Traceroute & Live PCAP"), icon: "activity", maxWidth: "620px", content: wrap });
    wrap.querySelector("#v62-tr-run")?.addEventListener("click", async () => {
      const out = wrap.querySelector("#v62-tr-out");
      out.textContent = "Running traceroute...";
      try {
        const r = await fetchJson("/api/v62/wan-trace/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ target: wrap.querySelector("#v62-tr-tgt")?.value || "1.1.1.1" }) });
        out.innerHTML = (r.hops || []).length
          ? (r.hops || []).map((h) => `<div>#${h.hop} <code>${esc(h.ip)}</code> · <span class="badge">${esc(h.segment)}</span> · ${h.rtt_ms}ms ${h.spike ? '<span class="badge err">SPIKE</span>' : ""}</div>`).join("")
          : "No hops returned.";
      } catch (e) { out.textContent = e.message; }
    });
    wrap.querySelector("#v62-pcap-go")?.addEventListener("click", async () => {
      const out = wrap.querySelector("#v62-pcap-out");
      try {
        const r = await fetchJson("/api/v62/pcap/start", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: wrap.querySelector("#v62-pcap-aid")?.value || "", bpf_filter: wrap.querySelector("#v62-pcap-bpf")?.value || "", duration_sec: Number(wrap.querySelector("#v62-pcap-dur")?.value || 20) }) });
        out.innerHTML = `Queued <code>${esc(r.capture?.capture_id)}</code>: <code>${esc(r.capture?.command)}</code>`;
      } catch (e) { out.textContent = e.message; }
    });
  }

  window.LanMapV62 = { openWanTracePcapModal };

  function init() {
    renderPrivateCaCard();
    renderAppPatchingCard();
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { renderPrivateCaCard(); renderAppPatchingCard(); }, 160));
    document.getElementById("tab-ipam")?.addEventListener("click", () => setTimeout(renderIpamToolsPanel, 150));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 260));
  else setTimeout(init, 260);
})();;

/* ═══ formerly lannoc-v63.js ═══ */
/* LAN NOC Phase 20.16–20.28 UI Module (lannoc-rmm-console.js)
 * Covers:
 *   20.16 RMM Session Replay & Audit Playback
 *   20.17 Golden Device Templates & Config Drift Auto-Remediation
 *   20.18 Cloud & Proxmox Idle VM / Container FinOps Radar
 *   20.19 Interactive Rack Thermal & PDU Power-Budget Heatmap
 *   20.20 Zero-Trust WireGuard & Tailscale Mesh Overlay Map
 *   20.21 Custom Drag-and-Drop Dashboard Builder
 *   20.22 Root-Cause Alert Grouping, Flapping Suppression & On-Call Escalation
 *   20.23 Interactive Admin Spotlight Tour & Instant Demo Sandbox Switcher
 *   20.25 Manual RMM Endpoint & Topology Device Merge / Deduplication
 *   20.27 Local-vs-Server Remote Exec Config Mismatch Banner
 *   20.28 MSP Command Dashboard Expansion (SLA, Contracts, Sparkline, Triage, PDF)
 */
(function () {
  if (window.__lanmapV63Loaded) return;
  window.__lanmapV63Loaded = true;

  const esc = (s) => (window.LanMapCore ? window.LanMapCore.esc(s) : String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])));
  const t = (k, fb) => (window.LanMapCore ? window.LanMapCore.t(k, fb) : (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb));
  const ico = (name, size = 14) => (window.LanMapIcons?.svg ? window.LanMapIcons.svg(name, size) : "");
  const toast = (msg) => window.LanMapUI?.toast?.(msg, { type: "info" }) || console.log("[v63]", msg);

  function authHeaders() {
    const h = { "Content-Type": "application/json" };
    const tok = window.LanMapAuth?.getToken?.() || localStorage.getItem("lanmap_admin_token") || "";
    if (tok) h["X-LanMap-Admin-Token"] = tok;
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const j = await r.json().catch(() => ({}));
    if (!r.ok && !j.ok) throw new Error(j.error || `HTTP ${r.status}`);
    return j;
  }

  // ── 20.17, 20.18, 20.22 Audit Cards (with Relies-On Links) ────────────────
  function renderAuditV63Cards() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;

    // 20.17 Golden Device Templates & Config Drift
    if (!document.getElementById("v63-golden-card")) {
      const c = document.createElement("div");
      c.id = "v63-golden-card";
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("shield", 15)} ${esc(t("v63GoldenTitle", "Golden Device Templates & Config Drift"))}</h3>
          <div style="display:flex;gap:6px">
            <button type="button" class="btn xs primary" id="v63-gtpl-add">${esc(t("v63GoldenSaveBtn", "+ Save Template"))}</button>
            <button type="button" class="btn xs" id="v63-gtpl-eval">${esc(t("v63GoldenCheckBtn", "Check Drift"))}</button>
          </div>
        </div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
          Links: <a href="#settings-rmm" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">MSP &amp; RMM ↗</a>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
          <input id="v63-gtpl-name" type="text" placeholder="Template Name (e.g. Corp Windows Standard)" style="flex:1;min-width:160px" />
          <label class="check-row" style="font-size:11.5px"><input type="checkbox" id="v63-gtpl-bl" checked /> BitLocker</label>
          <label class="check-row" style="font-size:11.5px"><input type="checkbox" id="v63-gtpl-usb" /> Block USB</label>
        </div>
        <div id="v63-gtpl-out" class="hint" style="font-size:11.5px">Save a desired endpoint baseline and check or auto-remediate fleet drift.</div>
      `;
      grid.appendChild(c);
      let lastTplId = "";
      c.querySelector("#v63-gtpl-add")?.addEventListener("click", async () => {
        try {
          const name = c.querySelector("#v63-gtpl-name")?.value?.trim() || "Standard Fleet Baseline";
          const r = await fetchJson("/api/v63/golden-templates/save", {
            method: "POST", headers: authHeaders(),
            body: JSON.stringify({ name, bitlocker_required: !!c.querySelector("#v63-gtpl-bl")?.checked, usb_storage_blocked: !!c.querySelector("#v63-gtpl-usb")?.checked }),
          });
          lastTplId = r.template?.id || "";
          c.querySelector("#v63-gtpl-out").innerHTML = `Saved template <strong>${esc(r.template?.name)}</strong> (<code>${esc(lastTplId)}</code>).`;
          toast("Golden template saved");
        } catch (e) { toast(e.message); }
      });
      c.querySelector("#v63-gtpl-eval")?.addEventListener("click", async () => {
        try {
          if (!lastTplId) {
            const ls = await fetchJson("/api/v63/golden-templates");
            lastTplId = ls.templates?.[0]?.id || "";
          }
          if (!lastTplId) { c.querySelector("#v63-gtpl-out").textContent = "Create a Golden Template first."; return; }
          const r = await fetchJson(`/api/v63/golden-templates/drift?id=${encodeURIComponent(lastTplId)}`);
          c.querySelector("#v63-gtpl-out").innerHTML = `<strong>${esc(r.template_name)}</strong>: ${r.compliant_count}/${r.total_checked} compliant (${r.compliance_pct}%). ${r.total_checked > r.compliant_count ? `<button type="button" class="btn xs primary" id="v63-gtpl-rem" style="margin-left:6px">Auto-Remediate Drift</button>` : ""}`;
          c.querySelector("#v63-gtpl-rem")?.addEventListener("click", async () => {
            const rem = await fetchJson("/api/v63/golden-templates/remediate", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: lastTplId }) });
            toast(`Queued drift remediation on ${rem.queued_count} endpoint(s)`);
          });
        } catch (e) { c.querySelector("#v63-gtpl-out").textContent = e.message; }
      });
    }

    // 20.18 Cloud & Proxmox Idle VM / Container FinOps Radar
    if (!document.getElementById("v63-finops-card")) {
      const c = document.createElement("div");
      c.id = "v63-finops-card";
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("zap", 15)} ${esc(t("v63FinopsTitle", "Cloud & Proxmox Idle VM FinOps Radar"))}</h3>
          <button type="button" class="btn xs primary" id="v63-finops-scan">${esc(t("v63FinopsScanBtn", "Scan Idle Resources"))}</button>
        </div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
          Links: <a href="#settings-servers" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">Servers &amp; Cloud ↗</a>
        </div>
        <div id="v63-finops-out" class="hint" style="font-size:11.5px">Detect idle VMs (&lt;2% CPU), stopped containers, and orphaned disks with estimated monthly savings.</div>
      `;
      grid.appendChild(c);
      c.querySelector("#v63-finops-scan")?.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v63/finops/radar?cpu_pct=2&days=14");
          c.querySelector("#v63-finops-out").innerHTML = r.finding_count
            ? `<strong>${r.finding_count}</strong> idle resource(s) · Est. savings: <strong>&euro;${r.est_monthly_savings_eur}/mo</strong> (&euro;${r.est_annual_savings_eur}/yr)` +
              `<div style="margin-top:6px;display:flex;flex-direction:column;gap:4px">${r.findings.slice(0, 6).map((f) => `<div style="font-size:11px"><span class="badge">${esc(f.provider)}</span> <strong>${esc(f.name)}</strong> — ${esc(f.reason)} (&euro;${f.est_monthly_eur}/mo)</div>`).join("")}</div>`
            : "No idle VMs, stopped containers, or orphaned disks detected.";
        } catch (e) { c.querySelector("#v63-finops-out").textContent = e.message; }
      });
    }

    // 20.22 Root-Cause Alert Grouping, Flapping Suppression & On-Call Escalation
    if (!document.getElementById("v63-corr-card")) {
      const c = document.createElement("div");
      c.id = "v63-corr-card";
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("activity", 15)} ${esc(t("v63CorrTitle", "Root-Cause Alert Grouping & Flapping Suppression"))}</h3>
          <button type="button" class="btn xs primary" id="v63-corr-run">${esc(t("v63CorrEvalBtn", "Evaluate Correlation"))}</button>
        </div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
          Links: <a href="#settings-backups" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">Alerts &amp; Webhooks ↗</a>
        </div>
        <div id="v63-corr-out" class="hint" style="font-size:11.5px">Automatically mutes downstream offline alerts when an upstream switch/router fails and dampens flapping hosts.</div>
      `;
      grid.appendChild(c);
      c.querySelector("#v63-corr-run")?.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v63/alert-correlation/evaluate");
          c.querySelector("#v63-corr-out").innerHTML = `Root alerts: <strong>${r.root_alert_count}</strong> · Muted downstream: <strong>${r.muted_downstream_count}</strong> · Flapping damped: <strong>${r.flapping_suppressed_count}</strong>` +
            (r.escalation_chain?.length ? `<div style="margin-top:4px;font-size:11px">Escalation: ${r.escalation_chain.map((e) => `T${e.tier} (${e.delay_min}m → ${esc(e.channel)})`).join(" · ")}</div>` : "");
        } catch (e) { c.querySelector("#v63-corr-out").textContent = e.message; }
      });
    }

    // 20.30 Probes & Server RMM Agents as Lightweight LAN Honeypot / Canary Sensors (Admin Opt-In)
    if (!document.getElementById("v63-honeypot-card")) {
      const c = document.createElement("div");
      c.id = "v63-honeypot-card";
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("shield", 15)} ${esc(t("v63HoneypotTitle", "LAN Honeypot / Canary Sensors"))} <span class="badge">${esc(t("v63AdminOptIn", "Admin Opt-In"))}</span></h3>
          <div style="display:flex;gap:6px;align-items:center">
            <label class="check-row" style="font-size:11.5px"><input type="checkbox" id="v63-hp-en" /> ${esc(t("v63HpEnableLbl", "Enable Decoys (Off by default)"))}</label>
            <button type="button" class="btn xs primary" id="v63-hp-save">${esc(t("save", "Save"))}</button>
          </div>
        </div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
          Links: <a href="#settings-rmm" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">MSP &amp; RMM ↗</a>
          <a href="#settings-security" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">Security &amp; API ↗</a>
        </div>
        <div style="padding:8px 10px;margin-bottom:8px;border-radius:8px;border:1px solid rgba(245,158,11,0.45);background:rgba(245,158,11,0.08);font-size:11.5px;line-height:1.45">
          <strong style="color:#f59e0b">Warnings &amp; Caveats (Admin Opt-In Only):</strong>
          <ul style="margin:4px 0 6px 16px;padding:0">
            <li><strong>False Positives:</strong> Authorized vulnerability scanners (Nmap, Nessus, OpenVAS, LAN NOC port scans) will trigger critical alerts unless allowlisted.</li>
            <li><strong>Port Conflicts:</strong> Decoy listeners (:2222 SSH, :2323 Telnet, :8088 Admin Trap) must not overlap real services on the selected Probe/Server Agent.</li>
            <li><strong>Isolation Risk:</strong> Keep switch port isolation <em>Approval-Gated</em> so a scanner or admin workstation is never automatically cut off.</li>
            <li><strong>Servers &amp; Dedicated Probes ONLY:</strong> Strictly blocked on Workstations (enforced server-side); deploy only on explicitly chosen Server RMM Agents or dedicated Probes.</li>
            <li><strong>Low-Interaction Only:</strong> Decoys only log connection probes and never emulate a full OS.</li>
          </ul>
          <label class="check-row" style="font-size:11.5px"><input type="checkbox" id="v63-hp-ack" /> <span>I am a LAN NOC Admin and understand the false-positive, port-conflict, and isolation caveats above.</span></label>
        </div>
        <div id="v63-hp-out" class="hint" style="font-size:11.5px">Loading honeypot sensor telemetry...</div>
      `;
      grid.appendChild(c);
      const loadHp = async () => {
        try {
          const [cfgR, evR] = await Promise.all([fetchJson("/api/v63/honeypot/config"), fetchJson("/api/v63/honeypot/events")]);
          const en = c.querySelector("#v63-hp-en");
          const ack = c.querySelector("#v63-hp-ack");
          if (en) en.checked = Boolean(cfgR.config?.enabled);
          if (ack) ack.checked = Boolean(cfgR.config?.acknowledged_risks);
          const evs = evR.events || [];
          c.querySelector("#v63-hp-out").innerHTML = evs.length
            ? evs.slice(0, 5).map((e) => `<div style="font-size:11px;padding:3px 0;border-bottom:1px solid var(--border)"><span class="badge err">CANARY HIT</span> <code>${esc(e.src_ip)}</code> → <strong>${esc(e.service)}</strong> (:${e.dst_port}) ${e.matched_node ? `· Node: ${esc(e.matched_node.label)}` : ""}</div>`).join("")
            : "No unauthorized canary probes detected.";
        } catch (e) { c.querySelector("#v63-hp-out").textContent = e.message; }
      };
      c.querySelector("#v63-hp-save")?.addEventListener("click", async () => {
        const enabled = Boolean(c.querySelector("#v63-hp-en")?.checked);
        const ack = Boolean(c.querySelector("#v63-hp-ack")?.checked);
        if (enabled && !ack) {
          toast("Please check the Admin warnings & caveats acknowledgment before enabling Honeypot sensors.");
          return;
        }
        try {
          await fetchJson("/api/v63/honeypot/config", { method: "POST", headers: authHeaders(), body: JSON.stringify({ enabled, acknowledged_risks: ack }) });
          toast("Honeypot sensor policy saved");
          loadHp();
        } catch (e) { toast(e.message); }
      });
      loadHp();
    }
  }

  // ── 20.19 Rack Thermal & PDU Power-Budget Heatmap Bar (Rack tab) ──────────
  function renderRackThermalBar() {
    const view = document.getElementById("rack-view");
    if (!view || document.getElementById("v63-rack-thermal")) return;
    const bar = document.createElement("div");
    bar.id = "v63-rack-thermal";
    bar.className = "rack-card";
    bar.style.cssText = "margin-bottom:12px;padding:12px 16px";
    bar.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("zap", 15)} ${esc(t("v70RackPowerTitle", "Rack Power, PDU Load & Heat"))}</h3>
        <button type="button" class="btn xs primary" id="v63-rack-refresh">${esc(t("v70RackRefresh", "Recalculate"))}</button>
      </div>
      <div id="v63-rack-out" class="hint" style="font-size:11.5px">${esc(t("v70RackPowerHint", "Load per rack and per PDU feed, from the devices mounted in the Rack Elevation Designer. Temperatures appear only for devices with a measured value."))}</div>
    `;
    const subtabs = view.querySelector(".v24-rack-subtabs, #v24-rack-subtabs");
    if (subtabs && subtabs.parentNode === view) subtabs.insertAdjacentElement("afterend", bar);
    else view.prepend(bar);
    const load = async () => {
      try {
        const r = await fetchJson("/api/v63/rack/thermal-power");
        const rks = r.racks || [];
        bar.querySelector("#v63-rack-out").innerHTML = rks.map((rk) => {
          const cls = rk.overload_status === "critical" ? "err" : rk.overload_status === "warn" ? "warn" : "ok";
          return `<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:4px">
            <strong>${esc(rk.name)}</strong>
            <span class="badge ${cls}">${rk.total_watts}W / ${rk.budget_watts}W (${rk.load_pct}%)</span>
            <span class="badge">${rk.total_amps}A / ${rk.circuit_amps}A @ ${rk.voltage}V</span>
            ${["pdu-a", "pdu-b"].map((f) => { const fd = (rk.feeds || {})[f]; if (!fd || (!fd.watts && f === "pdu-b")) return ""; const fc = fd.load_pct >= 95 ? "err" : fd.load_pct >= 80 ? "warn" : ""; return `<span class="badge ${fc}" title="${esc(t("v70RackFeedTip", "Each PDU is assumed to be on its own circuit of the size above. Dual-PSU devices count half on each feed."))}">${f === "pdu-a" ? "PDU-A" : "PDU-B"}: ${fd.amps}A (${fd.load_pct}%)</span>`; }).join("")}
            <span class="badge" title="${esc(t("v70RackHeatTip", "Heat the rack gives off: every watt of power becomes 3.412 BTU/h of heat."))}">${esc(t("v70RackHeat", "Heat"))}: ${Number(rk.heat_btu_h || 0).toLocaleString()} BTU/h</span>
            ${rk.max_temp_c != null ? `<span class="badge ${rk.max_temp_c >= 48 ? "err" : rk.max_temp_c >= 38 ? "warn" : ""}">${esc(t("v70RackMaxTemp", "Highest measured"))}: ${rk.max_temp_c}°C</span>` : `<span class="hint" style="font-size:11px" title="${esc(t("v70RackNoTempTip", "Add inlet_temp_c / exhaust_temp_c to a device's metadata on the map (for example from SNMP or Home Assistant) to show temperatures here."))}">${esc(t("v70RackNoTemp", "No temperature sensors"))}</span>`}
            <span class="hint" style="font-size:11px">${rk.slots?.length || 0} ${esc(t("v63RackDevCount", "rack device(s)"))}</span>
          </div>`;
        }).join("") || esc(t("v63RackNone", "No rack devices found."));
      } catch (e) { bar.querySelector("#v63-rack-out").textContent = e.message; }
    };
    bar.querySelector("#v63-rack-refresh")?.addEventListener("click", load);
    window.addEventListener("lanmap:racks-saved", load);
    load();
  }

  // ── 20.20 WireGuard & Tailscale Mesh Overlay + 20.23 Spotlight Tour ───────
  function mountMapV63Controls() {
    const toolbar = document.querySelector(".toolbar-right") || document.querySelector(".top-actions");
    if (!toolbar) return;

    if (!document.getElementById("v63-btn-mesh")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v63-btn-mesh";
      btn.className = "btn xs";
      btn.title = "WireGuard & Tailscale Mesh Overlay";
      btn.innerHTML = `${ico("shield", 13)} Mesh`;
      toolbar.prepend(btn);
      btn.addEventListener("click", openMeshOverlayModal);
    }

  }

  async function openMeshOverlayModal() {
    const wrap = document.createElement("div");
    wrap.style.cssText = "min-width:340px;max-width:560px";
    wrap.innerHTML = `
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
        <input id="v63-m-lbl" placeholder="Peer Label (e.g. Branch-WG)" style="flex:1;min-width:120px" />
        <input id="v63-m-ip" placeholder="100.64.0.10 or 10.8.0.2" style="width:140px;font-family:monospace" />
        <select id="v63-m-type" class="btn xs"><option value="wireguard">WireGuard</option><option value="tailscale">Tailscale</option></select>
        <button type="button" class="btn xs primary" id="v63-m-add">Add Peer</button>
      </div>
      <div id="v63-m-list" class="hint" style="font-size:12px">Loading encrypted mesh peers...</div>
    `;
    window.LanMapUI?.openModal?.({ title: "WireGuard & Tailscale Mesh Overlay", content: wrap });
    const refresh = async () => {
      try {
        const r = await fetchJson("/api/v63/mesh/overlay");
        wrap.querySelector("#v63-m-list").innerHTML = (r.peers || []).length
          ? r.peers.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 0;border-bottom:1px solid var(--border)">
              <span><span class="badge">${esc(p.mesh_type)}</span> <strong>${esc(p.label)}</strong> <code>${esc(p.mesh_ip)}</code></span>
              ${p.auto ? `<span class="hint">Auto</span>` : `<button type="button" class="btn xs" data-del="${esc(p.id)}">Remove</button>`}
            </div>`).join("") + `<div class="hint" style="margin-top:6px">Active encrypted mesh tunnels: <strong>${(r.tunnels || []).length}</strong></div>`
          : "No WireGuard or Tailscale peers discovered yet. Add a peer above or enroll a 100.64.0.0/10 node.";
        wrap.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v63/mesh/peer/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.del }) });
          refresh();
        }));
      } catch (e) { wrap.querySelector("#v63-m-list").textContent = e.message; }
    };
    wrap.querySelector("#v63-m-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v63/mesh/peer/save", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({ label: wrap.querySelector("#v63-m-lbl")?.value, mesh_ip: wrap.querySelector("#v63-m-ip")?.value, mesh_type: wrap.querySelector("#v63-m-type")?.value }),
        });
        refresh();
      } catch (e) { toast(e.message); }
    });
    refresh();
  }

  // ── 20.21 Custom Drag-and-Drop Dashboard Builder (Stats tab) ──────────────
  function renderCustomDashboardBuilder() {
    const grid = document.getElementById("stats-grid");
    if (!grid || document.getElementById("v63-dash-builder")) return;
    const card = document.createElement("div");
    card.id = "v63-dash-builder";
    card.className = "stats-chart-card";
    card.style.gridColumn = "1 / -1";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("grid", 15)} ${esc(t("v63DashTitle", "Custom Drag-and-Drop Dashboard Builder"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <input id="v63-db-name" type="text" value="Executive NOC Board" style="width:170px" />
          <button type="button" class="btn xs primary" id="v63-db-save">${esc(t("v63DashSaveBtn", "Save Dashboard"))}</button>
        </div>
      </div>
      <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
        Links: <a href="#settings-appearance" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">Appearance &amp; Wallboard ↗</a>
      </div>
      <div id="v63-db-widgets" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px"></div>
      <div id="v63-db-msg" class="hint" style="font-size:11px;margin-top:6px">${esc(t("v63DashHint", "Drag widgets to reorder your custom NOC dashboard."))}</div>
    `;
    grid.appendChild(card);

    let widgets = [
      { type: "kpi_uptime", title: "Fleet Uptime & Online KPI" },
      { type: "rmm_patch_ring", title: "RMM Patch Compliance Ring" },
      { type: "open_tickets", title: "Open Tickets & SLA Queue" },
      { type: "finops_savings", title: "FinOps Idle VM Savings Radar" },
    ];
    let dragIdx = -1;
    const draw = () => {
      const box = card.querySelector("#v63-db-widgets");
      box.innerHTML = widgets.map((w, i) => `
        <div draggable="true" data-widx="${i}" style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);cursor:grab;display:flex;justify-content:space-between;align-items:center">
          <span style="font-size:12px;font-weight:600">${ico("menu", 12)} ${esc(w.title)}</span>
          <button type="button" class="btn xs" data-rm="${i}" title="Remove">×</button>
        </div>
      `).join("");
      box.querySelectorAll("[data-widx]").forEach((el) => {
        el.addEventListener("dragstart", () => { dragIdx = Number(el.dataset.widx); });
        el.addEventListener("dragover", (ev) => ev.preventDefault());
        el.addEventListener("drop", (ev) => {
          ev.preventDefault();
          const to = Number(el.dataset.widx);
          if (dragIdx >= 0 && dragIdx !== to) {
            const [moved] = widgets.splice(dragIdx, 1);
            widgets.splice(to, 0, moved);
            draw();
          }
          dragIdx = -1;
        });
      });
      box.querySelectorAll("[data-rm]").forEach((b) => b.addEventListener("click", () => {
        widgets.splice(Number(b.dataset.rm), 1);
        draw();
      }));
    };
    draw();
    card.querySelector("#v63-db-save")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v63/dashboards/save", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({ name: card.querySelector("#v63-db-name")?.value || "Custom NOC", widgets }),
        });
        card.querySelector("#v63-db-msg").innerHTML = `Saved <strong>${esc(r.dashboard?.name)}</strong> · Share URL: <code>/?dashboard=${esc(r.dashboard?.id)}</code>`;
        toast("Custom dashboard saved");
      } catch (e) { toast(e.message); }
    });
  }

  // ── 20.16 Session Replay & 20.25 Manual Merge buttons (RMM tab) ───────────
  function mountRmmV63Buttons() {
    const rmm = document.getElementById("rmm-view");
    if (!rmm || document.getElementById("v63-rmm-bar")) return;
    const bar = document.createElement("div");
    bar.id = "v63-rmm-bar";
    bar.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 10px;padding:8px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)";
    bar.innerHTML = `
      <span style="font-size:12px;font-weight:700;margin-right:auto">${ico("shield", 14)} Enterprise RMM Operations</span>
      <button type="button" class="btn xs" id="v63-btn-replays">${ico("play", 12)} ${esc(t("v68LogBtn", "Session log & recordings"))}</button>
      <button type="button" class="btn xs" id="v63-btn-merge">${ico("link", 12)} Merge / Link Endpoints</button>
    `;
    rmm.prepend(bar);
    bar.querySelector("#v63-btn-replays")?.addEventListener("click", () => openSessionReplaysModal());
    bar.querySelector("#v63-btn-merge")?.addEventListener("click", openRmmMergeModal);

    // Render "Probe Only" box in RMM view for standalone Remote Probes (non-RMM)
    fetchJson("/api/v52/probe/list").then((r) => {
      const probes = Array.isArray(r.probes) ? r.probes : [];
      if (!probes.length || document.getElementById("v63-probe-only-box")) return;
      const pbox = document.createElement("div");
      pbox.id = "v63-probe-only-box";
      pbox.className = "settings-card";
      pbox.style.cssText = "margin:0 0 10px;padding:10px 14px";
      pbox.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px">
          <strong style="font-size:12.5px;display:inline-flex;align-items:center;gap:6px">${ico("radio", 14)} ${esc(t("v63ProbeOnlyTitle", "Standalone Network Probes"))} <span class="badge">${esc(t("v63ProbeOnlyBadge", "Probe Only"))}</span></strong>
          <span class="hint" style="font-size:11px;margin:0">${probes.length} probe(s) — network discovery only (no RMM endpoint control)</span>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:8px">
          ${probes.map((p) => `<div style="padding:6px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px;display:inline-flex;align-items:center;gap:6px">
            <strong>${esc(p.name || p.hostname || p.id)}</strong>
            <span class="badge">Probe Only</span>
            ${p.site ? `<span class="hint" style="font-size:11px;margin:0">${esc(p.site)}</span>` : ""}
          </div>`).join("")}
        </div>
      `;
      bar.insertAdjacentElement("afterend", pbox);
    }).catch(() => {});
  }

  // Session log: Web Terminal recordings (playback), manual script runs and Remote Desktop access.
  async function openSessionReplaysModal(opts = {}) {
    const hdrs = () => {
      const h = authHeaders();
      try { h["X-LanMap-Rmm-Group"] = localStorage.getItem("lanmap_rmm_ugrp_v1") || "ugrp_admins"; } catch (_) {}
      return h;
    };
    const kindLbl = { pty: t("v56PtyTitle", "Web Terminal"), script: t("v68LogScripts", "Scripts"), rd: t("v68LogRd", "Remote Desktop"), files: t("v69FmTitle", "Files") };
    const statusCls = (st) => (/completed|ended|active/.test(st) ? "ok" : (/failed|denied|timed_out|locked/.test(st) ? "err" : "warn"));
    const fmtDur = (sec) => {
      if (sec == null) return "";
      const n = Math.round(Number(sec));
      return n >= 3600 ? `${Math.floor(n / 3600)} h ${Math.round((n % 3600) / 60)} min` : (n >= 60 ? `${Math.floor(n / 60)} min ${n % 60} s` : `${n} s`);
    };
    const fmtTs = (iso) => (window.LanMapI18n?.formatTs?.(iso, { seconds: true }) ?? String(iso || "").replace("T", " ").replace("Z", "").slice(0, 19));
    const state = { kind: opts.kind || "", q: "", page: 1, agentId: opts.agentId || "" };
    let player = null;

    const wrap = document.createElement("div");
    wrap.style.cssText = "width:100%;max-width:860px;min-width:0;box-sizing:border-box;white-space:normal";
    wrap.innerHTML = `
      <p class="hint" style="font-size:12px;margin:0 0 8px">${esc(t("v68LogIntro", "Who did what on which endpoint: Web Terminal sessions are recorded and can be played back, manual script runs are kept with their output, and Remote Desktop access is logged with user, time and duration."))}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
        ${[["", t("v68LogAll", "All")], ["pty", kindLbl.pty], ["script", kindLbl.script], ["rd", kindLbl.rd], ["files", kindLbl.files]].map(([k, l]) => `<button type="button" class="btn xs" data-kind="${k}">${esc(l)}</button>`).join("")}
        <input type="search" id="v68-log-q" placeholder="${esc(t("v68LogSearch", "Search host, user, script…"))}" style="flex:1;min-width:160px" />
      </div>
      <div id="v68-log-list" class="hint" style="white-space:normal;margin:0">${esc(t("v68LogLoading", "Loading…"))}</div>
      <div id="v68-log-detail" style="display:none;white-space:normal"></div>`;
    window.LanMapUI?.openModal?.({ title: t("v68LogTitle", "Session log & recordings"), content: wrap });
    const listEl = wrap.querySelector("#v68-log-list");
    const detEl = wrap.querySelector("#v68-log-detail");

    const stopPlayer = () => { if (player) { player.stop(); player = null; } };

    async function loadList() {
      stopPlayer();
      detEl.style.display = "none";
      listEl.style.display = "";
      wrap.querySelectorAll("[data-kind]").forEach((b) => b.classList.toggle("primary", b.dataset.kind === state.kind));
      let r;
      try {
        const qs = new URLSearchParams({ kind: state.kind, q: state.q, page: String(state.page), per_page: "15", agent_id: state.agentId });
        r = await fetchJson(`/api/v56/rmm-agent/session-log?${qs}`, { headers: hdrs() });
      } catch (e) { listEl.textContent = e.message; return; }
      if (!r.total) { listEl.innerHTML = `<div class="hint" style="padding:10px 0">${esc(t("v68LogEmpty", "Nothing logged yet. Web Terminal sessions, manual script runs and Remote Desktop sessions appear here."))}</div>`; return; }
      listEl.innerHTML = r.entries.map((e) => `
        <button type="button" data-entry="${esc(e.id)}" style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 10px;align-items:center;width:100%;height:auto;min-height:0;line-height:1.35;margin:0;text-align:left;padding:7px 8px;border:0;border-bottom:1px solid var(--border);border-radius:0;background:transparent;color:inherit;cursor:pointer;font-size:12px;box-shadow:none">
          <span style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
            <span class="badge" style="font-size:10px">${esc(kindLbl[e.kind] || e.kind)}</span>
            <strong>${esc(e.hostname || e.agent_id)}</strong>
            <span>${esc(e.operator || "")}</span>
            ${e.kind === "script" ? `<span class="hint" style="margin:0">${esc(e.script_name || "")}</span>` : ""}
            ${e.kind === "rd" && e.reason ? `<span class="hint" style="margin:0">${esc(e.reason)}</span>` : ""}
            <span class="v24-pill ${statusCls(e.status || "")}" style="font-size:10px">${esc(e.status || "")}</span>
            ${e.has_recording ? `<span class="badge" style="font-size:10px">${ico("play", 10)} ${esc(t("v68LogRecording", "recording"))}</span>` : ""}
            ${e.has_summary ? `<span class="badge" style="font-size:10px">${esc(t("v68AiSumBadge", "AI summary"))}</span>` : ""}
          </span>
          <span class="hint" style="margin:0;font-size:11px;white-space:nowrap">${esc(fmtTs(e.started_at))}${e.duration_sec != null ? ` · ${esc(fmtDur(e.duration_sec))}` : ""}</span>
        </button>`).join("") + (r.pages > 1 ? `
        <div style="display:flex;justify-content:center;align-items:center;gap:8px;margin-top:8px;font-size:12px">
          <button type="button" class="btn xs" data-pg="${r.page - 1}" ${r.page <= 1 ? "disabled" : ""}>‹ ${esc(t("v68HistNewer", "Newer"))}</button>
          <span class="hint" style="margin:0">${esc(t("v68HistPage", "Page {p} of {n}").replace("{p}", String(r.page)).replace("{n}", String(r.pages)))}</span>
          <button type="button" class="btn xs" data-pg="${r.page + 1}" ${r.page >= r.pages ? "disabled" : ""}>${esc(t("v68HistOlder", "Older"))} ›</button>
        </div>` : "");
      listEl.querySelectorAll("[data-pg]").forEach((b) => b.addEventListener("click", () => { state.page = Number(b.dataset.pg); loadList(); }));
      listEl.querySelectorAll("[data-entry]").forEach((b) => b.addEventListener("click", () => openEntry(b.dataset.entry)));
    }

    async function openEntry(id) {
      let r;
      try { r = await fetchJson(`/api/v56/rmm-agent/session-log/entry?id=${encodeURIComponent(id)}`, { headers: hdrs() }); }
      catch (e) { window.LanMapUI?.toast?.(e.message, "err"); return; }
      const e = r.entry;
      listEl.style.display = "none";
      detEl.style.display = "";
      const row = (k, v) => (v || v === 0) ? `<div><span class="hint" style="margin:0;display:inline-block;min-width:120px">${esc(k)}</span> ${esc(String(v))}</div>` : "";
      const meta = `
        <div style="display:grid;gap:3px;font-size:12px;margin-bottom:8px">
          ${row(t("v68LogEndpoint", "Endpoint"), e.hostname || e.agent_id)}
          ${row(t("v68LogUser", "User"), e.operator)}
          ${row(t("v68LogStarted", "Started"), fmtTs(e.started_at))}
          ${e.kind === "rd" ? row(t("v68LogConnected", "Connected"), fmtTs(e.connected_at)) : ""}
          ${row(t("v68LogEnded", "Ended"), fmtTs(e.ended_at))}
          ${row(t("v68LogDuration", "Duration"), fmtDur(e.duration_sec))}
          ${row(t("v68LogStatus", "Status"), e.status)}
          ${e.kind === "rd" ? row(t("v68LogReason", "Reason"), e.reason) : ""}
          ${e.kind === "rd" ? row(t("v68LogConsent", "User consent asked"), e.require_consent ? t("v68Yes", "yes") : t("v68No", "no (unattended)")) : ""}
          ${e.kind === "script" ? row(t("v68LogScript", "Script"), `${e.script_name || ""} (${e.shell || ""})`) : ""}
          ${e.kind === "script" && e.exit_code != null ? row(t("v68LogExit", "Exit code"), e.exit_code) : ""}
          ${e.kind === "pty" && e.commands != null ? row(t("v68LogCommands", "Commands typed"), e.commands) : ""}
          ${e.kind === "files" ? row(t("v69FmCopies", "Copied"), `⬆ ${e.uploads || 0} · ⬇ ${e.downloads || 0} · ${Math.round((e.bytes || 0) / 1024)} KB`) : ""}
        </div>`;
      const pre = (txt) => `<pre style="margin:4px 0 8px;padding:8px;border-radius:6px;background:var(--panel2);border:1px solid var(--border);overflow:auto;max-height:240px;font-size:11px;white-space:pre-wrap">${esc(txt)}</pre>`;
      let body = "";
      if (e.kind === "files") {
        body = (e.files || []).length ? `<strong style="font-size:12px">${esc(t("v69FmFileList", "Files copied"))}</strong>${pre(e.files.join("\n"))}` : "";
      } else if (e.kind === "script") {
        body = `<strong style="font-size:12px">${esc(t("v68LogScript", "Script"))}</strong>${pre(e.script || "")}`
          + ((e.stdout || e.stderr) ? `<strong style="font-size:12px">${esc(t("v68LogOutput", "Output"))}</strong>${pre((e.stdout || "") + (e.stderr ? `\n[stderr]\n${e.stderr}` : ""))}` : "");
      } else if (e.kind === "pty") {
        const rec = r.recording || [];
        body = rec.length ? `
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
            <button type="button" class="btn xs primary" id="v68-pl-play">${ico("play", 11)} ${esc(t("v68PlPlay", "Play"))}</button>
            <select id="v68-pl-speed" class="btn xs"><option value="1">1×</option><option value="4" selected>4×</option><option value="16">16×</option></select>
            <input type="range" id="v68-pl-seek" min="0" max="1000" value="0" style="flex:1;min-width:120px" />
            <span class="hint" id="v68-pl-time" style="margin:0;font-size:11px"></span>
          </div>
          <div id="v68-pl-term" style="height:340px;background:#090d16;border-radius:8px;overflow:hidden"></div>
          ${rec.some((f) => f.i != null) ? `<details style="margin-top:8px;font-size:12px"><summary>${esc(t("v68LogCommands", "Commands typed"))}</summary>${pre(rec.filter((f) => f.i != null).map((f) => `[${fmtDur(f.t)}] ${f.i}`).join("\n"))}</details>` : ""}`
          : `<div class="hint">${esc(t("v68LogNoRecording", "No recording was kept for this session."))}</div>`;
      } else {
        body = `<div class="hint" style="font-size:11.5px">${esc(t("v68LogRdNote", "Remote Desktop screens are not recorded; this entry shows who connected, when and for how long."))}</div>`;
      }
      const canSum = e.kind === "script" || (e.kind === "pty" && (r.recording || []).length);
      const sumHtml = !canSum ? "" : `
        <div style="margin:0 0 10px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <strong>${esc(t("v68AiSumTitle", "AI summary"))}</strong>
            <button type="button" class="btn xs ${e.ai_summary ? "" : "primary"}" id="v68-sum-btn">${esc(e.ai_summary ? t("v68AiSumRedo", "Write again") : t("v68AiSumBtn", "Summarise with AI"))}</button>
          </div>
          ${e.ai_summary ? `<div style="white-space:pre-wrap;margin-top:6px;line-height:1.45">${esc(e.ai_summary)}</div>
            <div class="hint" style="margin:4px 0 0;font-size:10.5px">${esc(t("v68AiSumMeta", "Written by {m} on {d} ({by}). AI summaries can be wrong: the recording is the record.").replace("{m}", e.ai_summary_model || "AI").replace("{d}", fmtTs(e.ai_summary_at)).replace("{by}", e.ai_summary_by || ""))}</div>`
            : `<div class="hint" style="margin:4px 0 0;font-size:11px">${esc(t("v68AiSumNone", "No summary yet. The transcript is sent to the AI server set in Settings › Local AI & Copilot."))}</div>`}
          <div class="hint" id="v68-sum-msg" style="margin:4px 0 0;font-size:11px"></div>
        </div>`;
      detEl.innerHTML = `<button type="button" class="btn xs" id="v68-log-back" style="margin-bottom:8px">‹ ${esc(t("v68LogBack", "Back to the list"))}</button>${meta}${sumHtml}${body}`;
      detEl.querySelector("#v68-log-back").addEventListener("click", loadList);
      detEl.querySelector("#v68-sum-btn")?.addEventListener("click", async (ev) => {
        const btn = ev.currentTarget;
        const msg = detEl.querySelector("#v68-sum-msg");
        btn.disabled = true;
        if (msg) msg.innerHTML = `<span class="v68-indet" style="display:inline-block;width:120px;vertical-align:middle"></span> ${esc(t("v68AiSumWorking", "Writing the summary… this can take a minute."))}`;
        try {
          await fetchJson("/api/v56/rmm-agent/session-log/summarize", { method: "POST", headers: { ...hdrs(), "Content-Type": "application/json" }, body: JSON.stringify({ id: e.id }) });
          stopPlayer();
          openEntry(e.id);
        } catch (err) {
          btn.disabled = false;
          if (msg) msg.textContent = "❌ " + err.message;
        }
      });
      if (e.kind === "pty" && (r.recording || []).length) player = makePlayer(r.recording);
    }

    function makePlayer(rec) {
      const host = detEl.querySelector("#v68-pl-term");
      const out = rec.filter((f) => f.o != null);
      const total = Math.max(0.1, ...rec.map((f) => Number(f.t) || 0));
      let term = null, idx = 0, pos = 0, timer = null, playing = false;
      const playBtn = detEl.querySelector("#v68-pl-play");
      const seek = detEl.querySelector("#v68-pl-seek");
      const timeEl = detEl.querySelector("#v68-pl-time");
      const reset = () => {
        try { term?.dispose(); } catch (_) {}
        host.innerHTML = "";
        term = window.LanMapTerm?.create(host, { onData: () => {} }) || null;
        try { term?.fit?.(); } catch (_) {}
        idx = 0;
      };
      const renderTo = (tPos) => {
        if (tPos < pos) reset();
        while (idx < out.length && Number(out[idx].t) <= tPos) { term?.write(out[idx].o); idx += 1; }
        pos = tPos;
        seek.value = String(Math.round((pos / total) * 1000));
        timeEl.textContent = `${fmtDur(pos)} / ${fmtDur(total)}`;
      };
      const pause = () => { playing = false; clearInterval(timer); timer = null; playBtn.innerHTML = `${ico("play", 11)} ${esc(t("v68PlPlay", "Play"))}`; };
      const play = () => {
        if (pos >= total) renderTo(0);
        playing = true;
        playBtn.textContent = t("v68PlPause", "Pause");
        let last = performance.now();
        timer = setInterval(() => {
          const now = performance.now();
          const sp = Number(detEl.querySelector("#v68-pl-speed")?.value || 4);
          renderTo(Math.min(total, pos + ((now - last) / 1000) * sp));
          last = now;
          if (pos >= total) pause();
        }, 50);
      };
      playBtn.addEventListener("click", () => (playing ? pause() : play()));
      seek.addEventListener("input", () => { pause(); renderTo((Number(seek.value) / 1000) * total); });
      reset();
      // Let the terminal take its size first, then show the start of the session.
      requestAnimationFrame(() => { try { term?.fit?.(); } catch (_) {} idx = 0; pos = 0; renderTo(0); });
      return { stop: () => { pause(); try { term?.dispose(); } catch (_) {} } };
    }

    wrap.querySelectorAll("[data-kind]").forEach((b) => b.addEventListener("click", () => { state.kind = b.dataset.kind; state.page = 1; loadList(); }));
    let qTimer = null;
    wrap.querySelector("#v68-log-q").addEventListener("input", (ev) => {
      clearTimeout(qTimer);
      qTimer = setTimeout(() => { state.q = ev.target.value; state.page = 1; loadList(); }, 250);
    });
    loadList();
  }

  async function openRmmMergeModal() {
    const wrap = document.createElement("div");
    wrap.style.cssText = "min-width:340px;max-width:620px";
    const pickerHtml = (key, label, ph) => `
      <div data-pick="${key}" style="display:flex;flex-direction:column;gap:4px">
        <label style="font-size:12px;font-weight:600">${esc(label)}</label>
        <div class="v68-pick-sel" style="display:none;align-items:center;justify-content:space-between;gap:8px;padding:6px 10px;border:1px solid var(--accent,#3b82f6);border-radius:8px;font-size:12px"></div>
        <input type="search" class="v68-pick-q" placeholder="${esc(ph)}" autocomplete="off" />
        <div class="v68-pick-list" style="max-height:170px;overflow:auto;border:1px solid var(--border);border-radius:8px;display:none"></div>
      </div>`;
    wrap.innerHTML = `
      <p class="hint" style="font-size:12px;margin:0 0 10px">${esc(t("v68MgIntro", "Combine a re-enrolled endpoint with its old record, or link an endpoint to a device on the LAN map. Search by hostname, IP address, MAC address, customer or ID."))}</p>
      <div style="display:grid;gap:12px;margin-bottom:10px">
        ${pickerHtml("prim", t("v68MgPrimary", "Endpoint to keep"), t("v68MgSearchAgents", "Search endpoints…"))}
        ${pickerHtml("dup", t("v68MgDuplicate", "Duplicate endpoint to retire (optional)"), t("v68MgSearchAgents", "Search endpoints…"))}
        ${pickerHtml("node", t("v68MgNode", "LAN map device to link (optional)"), t("v68MgSearchDevices", "Search devices…"))}
      </div>
      <button type="button" class="btn xs primary" id="v63-mg-go" disabled>${esc(t("v68MgGo", "Merge / Link"))}</button>
      <div id="v63-mg-out" class="hint" style="font-size:11.5px;margin-top:8px"></div>
    `;
    window.LanMapUI?.openModal?.({ title: t("v68MgTitle", "Merge or link endpoints"), content: wrap });

    let agents = [];
    let nodes = [];
    try { agents = (await fetchJson("/api/v56/rmm-agent/list")).agents || []; } catch (_) {}
    try { nodes = ((await fetchJson("/api/topology")).nodes || []).filter((n) => n && n.id); } catch (_) {}
    const sel = { prim: null, dup: null, node: null };
    const norm = (v) => String(v ?? "").toLowerCase();
    const macN = (v) => norm(v).replace(/[^0-9a-f]/g, "");
    const agentText = (a) => [a.hostname, a.ip, a.agent_id, a.customer_name, a.customer_id, a.site, a.os, a.serial, a.manufacturer, a.model, a.form_factor].map(norm).join(" ");
    const nodeText = (n) => [n.label, n.name, n.hostname, n.ip, n.mac, n.id, n.type, n.vendor].map(norm).join(" ");
    const nodeIps = (n) => [n.ip, ...(Array.isArray(n.ips) ? n.ips : [])].map(norm).filter(Boolean);
    // Likely matches for the chosen primary endpoint come first.
    const dupHint = (a) => sel.prim && a.agent_id !== sel.prim.agent_id && norm(a.hostname) && norm(a.hostname) === norm(sel.prim.hostname);
    const nodeHint = (n) => {
      const p = sel.prim;
      if (!p) return false;
      const host = norm(p.hostname);
      return (p.ip && nodeIps(n).includes(norm(p.ip)))
        || (host && (norm(n.hostname) === host || norm(n.label) === host || norm(n.name) === host))
        || (p.mac && macN(n.mac) && macN(n.mac) === macN(p.mac));
    };
    const agentRow = (a) => `<strong>${esc(a.hostname || a.agent_id)}</strong> <span class="hint" style="margin:0">${esc([a.ip, a.customer_name || a.site, a.os].filter(Boolean).join(" · "))}</span>
      <span class="badge" style="font-size:10px">${a.online ? esc(t("v68MgOnline", "online")) : esc(t("v68MgOffline", "offline"))}</span>
      <code style="font-size:10px;opacity:.7">${esc(a.agent_id)}</code>`;
    const nodeRow = (n) => `<strong>${esc(n.label || n.name || n.id)}</strong> <span class="hint" style="margin:0">${esc([n.ip, n.mac, n.type].filter(Boolean).join(" · "))}</span>
      <code style="font-size:10px;opacity:.7">${esc(n.id)}</code>`;
    const cfg = {
      prim: { items: () => agents, text: agentText, row: agentRow, key: (a) => a.agent_id, hint: () => false },
      dup: { items: () => agents.filter((a) => !sel.prim || a.agent_id !== sel.prim.agent_id), text: agentText, row: agentRow, key: (a) => a.agent_id, hint: dupHint },
      node: { items: () => nodes, text: nodeText, row: nodeRow, key: (n) => n.id, hint: nodeHint },
    };
    const syncGo = () => {
      const go = wrap.querySelector("#v63-mg-go");
      if (go) go.disabled = !(sel.prim && (sel.dup || sel.node));
    };
    const renderList = (k) => {
      const box = wrap.querySelector(`[data-pick="${k}"]`);
      const c = cfg[k];
      const q = norm(box.querySelector(".v68-pick-q").value).trim();
      const terms = q.split(/\s+/).filter(Boolean);
      let items = c.items().filter((it) => { const tx = c.text(it); return terms.every((w) => tx.includes(w)); });
      items.sort((x, y) => Number(c.hint(y)) - Number(c.hint(x)));
      const list = box.querySelector(".v68-pick-list");
      const show = !sel[k] && (q || items.some(c.hint) || document.activeElement === box.querySelector(".v68-pick-q"));
      list.style.display = show ? "block" : "none";
      if (!show) return;
      list.innerHTML = items.length
        ? items.slice(0, 50).map((it, i) => `<button type="button" data-i="${i}" style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;width:100%;text-align:left;padding:6px 10px;border:0;border-bottom:1px solid var(--border);background:${c.hint(it) ? "var(--panel2)" : "transparent"};color:inherit;cursor:pointer;font-size:12px">${c.hint(it) ? `<span class="badge" style="font-size:10px">${esc(t("v68MgSuggested", "likely match"))}</span>` : ""}${c.row(it)}</button>`).join("")
          + (items.length > 50 ? `<div class="hint" style="padding:6px 10px;margin:0">${esc(t("v68MgMore", "{n} more: refine the search").replace("{n}", String(items.length - 50)))}</div>` : "")
        : `<div class="hint" style="padding:8px 10px;margin:0">${esc(t("v68MgNone", "Nothing matches."))}</div>`;
      list.querySelectorAll("[data-i]").forEach((btn) => btn.addEventListener("click", () => choose(k, items[Number(btn.dataset.i)])));
    };
    const choose = (k, it) => {
      sel[k] = it;
      const box = wrap.querySelector(`[data-pick="${k}"]`);
      const chip = box.querySelector(".v68-pick-sel");
      const q = box.querySelector(".v68-pick-q");
      if (it) {
        chip.innerHTML = `<span style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">${cfg[k].row(it)}</span><button type="button" class="btn xs">${esc(t("v68MgChange", "Change"))}</button>`;
        chip.style.display = "flex";
        q.style.display = "none";
        chip.querySelector("button").addEventListener("click", () => { choose(k, null); q.focus(); });
      } else {
        chip.style.display = "none";
        q.style.display = "";
      }
      if (k === "prim") {
        if (sel.dup && it && sel.dup.agent_id === it.agent_id) choose("dup", null);
        renderList("dup");
        renderList("node");
      }
      renderList(k);
      syncGo();
    };
    ["prim", "dup", "node"].forEach((k) => {
      const q = wrap.querySelector(`[data-pick="${k}"] .v68-pick-q`);
      q.addEventListener("input", () => renderList(k));
      q.addEventListener("focus", () => renderList(k));
    });
    if (!agents.length) wrap.querySelector("#v63-mg-out").textContent = t("v68MgNoAgents", "No RMM endpoints found.");

    wrap.querySelector("#v63-mg-go")?.addEventListener("click", async () => {
      const go = wrap.querySelector("#v63-mg-go");
      const what = [sel.dup ? `${t("v68MgRetire", "retire")} ${sel.dup.hostname || sel.dup.agent_id}` : "", sel.node ? `${t("v68MgLinkTo", "link to")} ${sel.node.label || sel.node.id}` : ""].filter(Boolean).join(", ");
      const ok = window.LanMapUI?.confirm ? await window.LanMapUI.confirm(`${sel.prim.hostname || sel.prim.agent_id}: ${what}?`) : window.confirm(`${sel.prim.hostname || sel.prim.agent_id}: ${what}?`);
      if (!ok) return;
      go.disabled = true;
      try {
        const r = await fetchJson("/api/v63/rmm/merge", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            primary_agent_id: sel.prim.agent_id,
            duplicate_agent_id: sel.dup?.agent_id || "",
            topology_node_id: sel.node?.id || "",
            topology_node_label: sel.node ? (sel.node.label || sel.node.name || "") : "",
          }),
        });
        wrap.querySelector("#v63-mg-out").innerHTML = `${esc(t("v68MgDone", "Done."))} <code>${esc(r.merge?.merge_id || "")}</code>`;
        toast(t("v68MgDone", "Done."));
      } catch (e) {
        wrap.querySelector("#v63-mg-out").textContent = e.message;
        go.disabled = false;
      }
    });
  }

  // ── 20.28 MSP Command Dashboard Expansion ─────────────────────────────────
  function enhanceMspDashboard() {
    const view = document.getElementById("msp-dashboard-view");
    if (!view || document.getElementById("v63-msp-exp")) return;
    const sec = document.createElement("div");
    sec.id = "v63-msp-exp";
    sec.className = "stats-chart-card";
    sec.style.marginTop = "14px";
    sec.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("activity", 15)} SLA Targets, Compliance Trend &amp; Inline Ticket Triage</h3>
        <button type="button" class="btn xs primary" id="v63-msp-pdf">${ico("printer", 12)} Executive Print-PDF</button>
      </div>
      <div id="v63-msp-exp-body" class="hint" style="font-size:12px">Loading expanded MSP telemetry...</div>
    `;
    view.appendChild(sec);
    sec.querySelector("#v63-msp-pdf")?.addEventListener("click", () => window.print());
    fetchJson("/api/v63/msp/expanded").then((r) => {
      const spark = (r.compliance_sparkline || []).map((v) => `<span class="badge">${v}%</span>`).join(" ");
      sec.querySelector("#v63-msp-exp-body").innerHTML = `
        <div style="margin-bottom:8px"><strong>7-Period Patch Compliance Trend:</strong> ${spark}</div>
        <div style="margin-bottom:8px"><strong>Contract Renewals (&lt;60d):</strong> ${(r.renewals_soon || []).length || "None upcoming"}</div>
        <div><strong>Open Ticket Triage Queue:</strong> ${(r.open_tickets_queue || []).length} open ticket(s)</div>
      `;
    }).catch(() => {});
  }

  window.LanMapV63 = Object.assign(window.LanMapV63 || {}, {
    openSessionReplaysModal,
    openRmmMergeModal,
  });

  function init() {
    mountMapV63Controls();
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(renderAuditV63Cards, 180));
    document.getElementById("tab-rack")?.addEventListener("click", () => setTimeout(renderRackThermalBar, 180));
    document.getElementById("tab-stats")?.addEventListener("click", () => setTimeout(renderCustomDashboardBuilder, 180));
    document.getElementById("tab-msp")?.addEventListener("click", () => setTimeout(enhanceMspDashboard, 250));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 300));
  else setTimeout(init, 300);
})();;
