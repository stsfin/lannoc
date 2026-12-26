/* lannoc-noc-plus.js — Extended NOC Operations Suite, Command Palette (Ctrl+K),
 * Deep/Slow Port Scanner (1-65535), Latency Sparklines, Rogue MAC Watchdog,
 * SNMP Bandwidth, Maintenance Windows, Uptime/Incident Timeline, UPS/APC (kirbah/apc-ups),
 * Proxmox/Docker, Config Backups & Diffs, Saved Views/Kiosk, Read-Only Guest Links,
 * and Custom Theme Color Editor. All UI strings use t("ui.*", ...).
 */
(() => {
  "use strict";

  const t = (key, fallback, vars) => {
    let s = (window.LanMapI18n && typeof window.LanMapI18n.t === "function")
      ? window.LanMapI18n.t(key, fallback)
      : (fallback || key);
    if (vars && typeof vars === "object") {
      for (const [k, v] of Object.entries(vars)) {
        s = s.replaceAll(`{${k}}`, String(v));
      }
    }
    return s;
  };

  const esc = (s) => String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");

  const trText = (s) => window.LanMapCore.trMsg(s);

  const ico = (name, size = 14) => {
    if (window.LanMapUI && typeof window.LanMapUI.icon === "function") return window.LanMapUI.icon(name, size);
    if (window.LanMapIcons && typeof window.LanMapIcons.svgIcon === "function") return window.LanMapIcons.svgIcon(name, size);
    return "";
  };

  const errText = (d) => (d?.error_key ? window.LanMapCore.serverText(d.error_key, d.error, d.error_params) : trText(d?.error || t("ui.errorWord", "Error")));

  const apiBase = () => (typeof window.apiBase === "function" ? window.apiBase() : "");
  const authFetch = (url, opts = {}) => {
    if (typeof window.authFetch === "function") return window.authFetch(url, opts);
    const headers = Object.assign({}, opts.headers || {});
    try {
      if (window.LanMapAuth && typeof window.LanMapAuth.getHeaders === "function") {
        Object.assign(headers, window.LanMapAuth.getHeaders());
      }
    } catch (_) {}
    const tok =
      sessionStorage.getItem("lanmap_auth_token_v1") ||
      localStorage.getItem("lanmap_admin_token_v1") ||
      sessionStorage.getItem("lanmap_admin_token") ||
      localStorage.getItem("lanmap_admin_token") ||
      "";
    if (tok && !headers["X-LanMap-Token"]) headers["X-LanMap-Token"] = tok;
    if (tok && !headers["X-Admin-Token"]) headers["X-Admin-Token"] = tok;
    const guest = new URLSearchParams(window.location.search).get("guest");
    if (guest && !headers["X-Guest-Token"]) headers["X-Guest-Token"] = guest;
    return fetch(url, Object.assign({}, opts, { headers }));
  };

  function nodeIp(n) {
    if (!n || typeof n !== "object") return "";
    if (n.ip && String(n.ip).trim()) return String(n.ip).trim();
    if (Array.isArray(n.ips) && n.ips.length) return String(n.ips[0] || "").trim();
    return "";
  }

  function getNodes() {
    let topo = null;
    try {
      if (window.LanMapApp && typeof window.LanMapApp.getData === "function") topo = window.LanMapApp.getData();
    } catch (_) {}
    if (!topo || !Array.isArray(topo.nodes) || !topo.nodes.length) {
      topo = window.__lanmapLastTopology || window.TOPOLOGY_DATA || window.__lanmapTopology || {};
    }
    return Array.isArray(topo.nodes) ? topo.nodes : [];
  }

  // ---------------------------------------------------------------------------
  // Custom Theme Color Editor (CSS Variable Overrides)
  // ---------------------------------------------------------------------------
  const THEME_STORAGE_KEY = "lanmap_custom_theme_v1";
  const THEME_VARS = [
    { key: "--bg", labelKey: "ui.themeVarBg", fallback: "Background" },
    { key: "--panel", labelKey: "ui.themeVarPanel", fallback: "Panel" },
    { key: "--panel-2", labelKey: "ui.themeVarPanel2", fallback: "Secondary Panel" },
    { key: "--surface", labelKey: "ui.themeVarSurface", fallback: "Surface" },
    { key: "--border", labelKey: "ui.themeVarBorder", fallback: "Border" },
    { key: "--text", labelKey: "ui.themeVarText", fallback: "Primary Text" },
    { key: "--muted", labelKey: "ui.themeVarMuted", fallback: "Muted Text" },
    { key: "--accent", labelKey: "ui.themeVarAccent", fallback: "Accent" },
    { key: "--green", labelKey: "ui.themeVarGreen", fallback: "Online / Green" },
    { key: "--amber", labelKey: "ui.themeVarAmber", fallback: "Warning / Amber" },
    { key: "--red", labelKey: "ui.themeVarRed", fallback: "Offline / Red" },
    { key: "--card-fill", labelKey: "ui.themeVarCardFill", fallback: "Node Card Fill" },
    { key: "--card-title", labelKey: "ui.themeVarCardTitle", fallback: "Node Title" },
    { key: "--card-sub", labelKey: "ui.themeVarCardSub", fallback: "Node Subtitle" },
  ];

  const THEME_PRESETS = {
    midnightCyber: {
      "--bg": "#090d16", "--panel": "#101726", "--panel-2": "#182238", "--surface": "#0c1220",
      "--border": "#263554", "--text": "#e6f0ff", "--muted": "#8ca3c7", "--accent": "#00e5ff",
      "--green": "#22c55e", "--amber": "#f59e0b", "--red": "#ef4444",
      "--card-fill": "#131d31", "--card-title": "#f8fafc", "--card-sub": "#94a3b8",
    },
    matrixEmerald: {
      "--bg": "#07100c", "--panel": "#0d1b14", "--panel-2": "#13261d", "--surface": "#09140f",
      "--border": "#1e3f2f", "--text": "#e2f7ec", "--muted": "#7fb096", "--accent": "#10b981",
      "--green": "#34d399", "--amber": "#fbbf24", "--red": "#f87171",
      "--card-fill": "#102118", "--card-title": "#ecfdf5", "--card-sub": "#86efac",
    },
    amberNoc: {
      "--bg": "#14100c", "--panel": "#1e1712", "--panel-2": "#2a2018", "--surface": "#18130e",
      "--border": "#423225", "--text": "#fdf6ee", "--muted": "#b8a390", "--accent": "#f59e0b",
      "--green": "#4ade80", "--amber": "#fbbf24", "--red": "#fb7185",
      "--card-fill": "#221a14", "--card-title": "#fffbeb", "--card-sub": "#d6c3b0",
    },
    highContrast: {
      "--bg": "#000000", "--panel": "#0d0d0d", "--panel-2": "#1a1a1a", "--surface": "#050505",
      "--border": "#52525b", "--text": "#ffffff", "--muted": "#d4d4d8", "--accent": "#38bdf8",
      "--green": "#4ade80", "--amber": "#facc15", "--red": "#ff5555",
      "--card-fill": "#111111", "--card-title": "#ffffff", "--card-sub": "#e4e4e7",
    },
  };

  function applyCustomThemeVars(varsObj) {
    const root = document.documentElement;
    if (!varsObj || typeof varsObj !== "object") {
      for (const v of THEME_VARS) root.style.removeProperty(v.key);
      return;
    }
    for (const v of THEME_VARS) {
      if (varsObj[v.key]) root.style.setProperty(v.key, varsObj[v.key]);
      else root.style.removeProperty(v.key);
    }
  }

  function loadSavedCustomTheme() {
    try {
      const raw = localStorage.getItem(THEME_STORAGE_KEY);
      if (raw) applyCustomThemeVars(JSON.parse(raw));
    } catch (_) {}
  }

  // ---------------------------------------------------------------------------
  // Styles injected once
  // ---------------------------------------------------------------------------
  function ensureStyles() {
    if (document.getElementById("noc-plus-styles")) return;
    const st = document.createElement("style");
    st.id = "noc-plus-styles";
    st.textContent = `
      .nocp-backdrop{position:fixed;inset:0;background:rgba(0,0,0,.62);z-index:9990;display:none;align-items:center;justify-content:center;padding:16px}
      .nocp-backdrop.open{display:flex}
      .nocp-modal{background:var(--panel);color:var(--text);border:1px solid var(--border);border-radius:12px;width:min(960px,96vw);max-height:90vh;display:flex;flex-direction:column;box-shadow:0 20px 60px rgba(0,0,0,.55);overflow:hidden}
      .nocp-modal input:not([type="checkbox"]):not([type="radio"]):not([type="color"]):not([type="range"]),.nocp-modal select,.nocp-modal textarea{box-sizing:border-box;background:var(--panel-2,var(--surface));color:var(--text);border:1px solid var(--border);border-radius:7px;padding:6px 9px;font-size:12.5px;font-family:inherit;outline:none;transition:border-color .15s,box-shadow .15s}
      .nocp-modal input:not([type="checkbox"]):not([type="radio"]):not([type="color"]):not([type="range"]):focus,.nocp-modal select:focus,.nocp-modal textarea:focus{border-color:var(--accent);box-shadow:0 0 0 2px rgba(56,189,248,.22)}
      .nocp-modal input::placeholder,.nocp-modal textarea::placeholder{color:var(--muted);opacity:.85}
      .nocp-modal select option{background:var(--panel);color:var(--text)}
      .nocp-head{display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid var(--border);background:var(--panel-2)}
      .nocp-tabs{display:flex;gap:6px;flex-wrap:wrap;padding:10px 16px;border-bottom:1px solid var(--border);background:var(--surface)}
      .nocp-tab{padding:6px 12px;border-radius:8px;border:1px solid var(--border);background:var(--panel);color:var(--muted);cursor:pointer;font-size:12px;font-weight:600}
      .nocp-tab.active{background:var(--accent);color:#0b101b;border-color:var(--accent)}
      .nocp-body{padding:16px;overflow:auto;flex:1;font-size:13px}
      .nocp-card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:12px;margin-bottom:12px}
      .nocp-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px}
      .nocp-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px}
      .nocp-table{width:100%;border-collapse:collapse;font-size:12px}
      .nocp-table th,.nocp-table td{padding:6px 8px;border-bottom:1px solid var(--border);text-align:left}
      .nocp-prog{height:8px;background:var(--panel-2);border-radius:999px;overflow:hidden;margin:6px 0}
      .nocp-prog > div{height:100%;background:var(--accent);transition:width .25s}
      .nocp-disclaimer{background:rgba(251,191,36,.12);border:1px solid var(--amber);color:var(--text);padding:10px 12px;border-radius:8px;font-size:12px;margin-bottom:10px}
      .nocp-diff{background:#090d16;color:#e5e7eb;padding:10px;border-radius:8px;font-family:monospace;font-size:11px;white-space:pre-wrap;max-height:280px;overflow:auto;border:1px solid var(--border)}
      .nocp-cmd-modal{width:min(620px,94vw);max-height:74vh}
      .nocp-cmd-item{display:flex;justify-content:space-between;align-items:center;padding:8px 10px;border-radius:8px;cursor:pointer;border:1px solid transparent}
      .nocp-cmd-item:hover,.nocp-cmd-item.sel{background:var(--hover-bg);border-color:var(--accent)}
      .nocp-ro-banner{position:fixed;bottom:14px;left:50%;transform:translateX(-50%);z-index:9950;background:var(--panel-2);border:1px solid var(--amber);color:var(--text);padding:6px 14px;border-radius:999px;font-size:12px;box-shadow:0 6px 20px rgba(0,0,0,.4)}
      .nocp-kiosk-bar{position:fixed;top:10px;right:14px;z-index:9960;background:var(--overlay-bg);border:1px solid var(--accent);padding:6px 12px;border-radius:999px;display:flex;gap:10px;align-items:center;font-size:12px}
    `;
    document.head.appendChild(st);
  }

  // ---------------------------------------------------------------------------
  // Read-Only Guest Mode Enforcement on UI
  // ---------------------------------------------------------------------------
  let isReadOnlyGuest = false;
  async function initGuestMode() {
    const guest = new URLSearchParams(window.location.search).get("guest");
    if (!guest) return;
    ensureStyles();
    try {
      const r = await fetch(`${apiBase()}/api/noc/guest/check?guest=${encodeURIComponent(guest)}`);
      const d = await r.json();
      if (d && d.readOnly === false) {
        const over = document.createElement("div");
        over.className = "nocp-ro-banner";
        over.textContent = t("guestLinkOver", "This guest link has ended or was revoked. Ask for a new one.");
        document.body.appendChild(over);
      }
      if (d && d.readOnly) {
        isReadOnlyGuest = true;
        document.body.classList.add("nocp-readonly");
        const banner = document.createElement("div");
        banner.className = "nocp-ro-banner";
        banner.textContent = t("ui.readOnlyGuestBanner", "Read-Only Guest Mode — editing, credentials, and control actions are disabled");
        document.body.appendChild(banner);
        // Hide sensitive/mutating UI elements
        const hideSel = ["#btn-settings", "#btn-add-device", "#btn-save-topo", "#btn-discover", "#btn-wol", "#btn-ssh"];
        hideSel.forEach((sel) => {
          const el = document.querySelector(sel);
          if (el) el.style.display = "none";
        });
      }
    } catch (_) {}
  }

  // ---------------------------------------------------------------------------
  // SVG Sparkline helper
  // ---------------------------------------------------------------------------
  function buildSparklineSvg(points) {
    const valid = (points || []).map((v) => (v == null ? null : Number(v)));
    const nums = valid.filter((v) => v !== null && !Number.isNaN(v));
    if (!nums.length) return `<span class="hint">${esc(t("ui.noSamplesYet", "No samples yet"))}</span>`;
    const w = 180, h = 36, pad = 3;
    const min = Math.min(...nums), max = Math.max(...nums);
    const span = Math.max(0.5, max - min);
    const coords = [];
    valid.forEach((v, i) => {
      const x = pad + (i / Math.max(1, valid.length - 1)) * (w - pad * 2);
      const y = v === null ? (h - pad) : (h - pad - ((v - min) / span) * (h - pad * 2));
      coords.push(`${x.toFixed(1)},${y.toFixed(1)}`);
    });
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" style="vertical-align:middle"><polyline fill="none" stroke="var(--accent)" stroke-width="1.8" points="${coords.join(" ")}" /></svg>`;
  }

  // ---------------------------------------------------------------------------
  // Kiosk / Wall-Display Auto-Rotate
  // ---------------------------------------------------------------------------
  let kioskTimer = null;
  let kioskViews = [];
  let kioskIdx = 0;

  function applySavedView(v) {
    if (!v) return;
    const searchEl = document.getElementById("search-input") || document.querySelector("input[type='search']");
    if (searchEl && v.search !== undefined) {
      searchEl.value = v.search || "";
      searchEl.dispatchEvent(new Event("input", { bubbles: true }));
    }
    const catEl = document.getElementById("filter-category");
    if (catEl && v.category !== undefined) {
      catEl.value = v.category || "";
      catEl.dispatchEvent(new Event("change", { bubbles: true }));
    }
  }

  function stopKioskMode() {
    if (kioskTimer) {
      clearInterval(kioskTimer);
      kioskTimer = null;
    }
    const bar = document.getElementById("nocp-kiosk-bar");
    if (bar) bar.remove();
    const hdr = document.querySelector("header");
    if (hdr) hdr.style.display = "";
  }

  async function startKioskMode(views) {
    stopKioskMode();
    kioskViews = Array.isArray(views) && views.length ? views : [{ name: t("ui.defaultViewName", "Overview"), kioskSeconds: 15 }];
    kioskIdx = 0;
    const hdr = document.querySelector("header");
    if (hdr) hdr.style.display = "none";

    const bar = document.createElement("div");
    bar.id = "nocp-kiosk-bar";
    bar.className = "nocp-kiosk-bar";
    bar.innerHTML = `<span id="nocp-kiosk-label"></span><button type="button" class="btn xs" id="nocp-kiosk-exit">${esc(t("ui.exitKiosk", "Exit Kiosk (Esc)"))}</button>`;
    document.body.appendChild(bar);
    document.getElementById("nocp-kiosk-exit").onclick = stopKioskMode;

    const tick = () => {
      const v = kioskViews[kioskIdx % kioskViews.length];
      applySavedView(v);
      const lbl = document.getElementById("nocp-kiosk-label");
      if (lbl) lbl.textContent = `📺 ${t("ui.kioskActive", "Kiosk")}: ${v.name} (${(kioskIdx % kioskViews.length) + 1}/${kioskViews.length})`;
      kioskIdx += 1;
    };
    tick();
    const sec = Math.max(5, Number(kioskViews[0]?.kioskSeconds || 15));
    kioskTimer = setInterval(tick, sec * 1000);
  }

  // ---------------------------------------------------------------------------
  // Command Palette (Ctrl+K)
  // ---------------------------------------------------------------------------
  let cmdSelIdx = 0;
  function openCommandPalette() {
    ensureStyles();
    let bd = document.getElementById("nocp-cmd-backdrop");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "nocp-cmd-backdrop";
      bd.className = "nocp-backdrop";
      bd.innerHTML = `
        <div class="nocp-modal nocp-cmd-modal">
          <div class="nocp-head">
            <strong>⌘ ${esc(t("ui.cmdPaletteTitle", "Command Palette"))}</strong>
            <button type="button" class="btn xs" id="nocp-cmd-close">✕</button>
          </div>
          <div style="padding:10px 14px;border-bottom:1px solid var(--border)">
            <input type="text" id="nocp-cmd-input" style="width:100%" placeholder="${esc(t("ui.cmdPalettePh", "Search devices (IP, MAC, name), tabs, or NOC actions..."))}" />
          </div>
          <div class="nocp-body" id="nocp-cmd-list" style="padding:8px 14px"></div>
          <div style="padding:7px 14px;border-top:1px solid var(--border);display:flex;gap:12px;flex-wrap:wrap;align-items:center;font-size:11px;color:var(--muted)">
            <span><kbd style="padding:1px 5px;border:1px solid var(--border);border-radius:4px;background:var(--panel-2)">Ctrl+K</kbd> / <kbd style="padding:1px 5px;border:1px solid var(--border);border-radius:4px;background:var(--panel-2)">⌘K</kbd> / <kbd style="padding:1px 5px;border:1px solid var(--border);border-radius:4px;background:var(--panel-2)">/</kbd></span>
            <span><kbd style="padding:1px 5px;border:1px solid var(--border);border-radius:4px;background:var(--panel-2)">↑↓</kbd></span>
            <span><kbd style="padding:1px 5px;border:1px solid var(--border);border-radius:4px;background:var(--panel-2)">Enter</kbd></span>
            <span><kbd style="padding:1px 5px;border:1px solid var(--border);border-radius:4px;background:var(--panel-2)">Esc</kbd></span>
          </div>
        </div>
      `;
      document.body.appendChild(bd);
      bd.addEventListener("click", (e) => { if (e.target === bd) bd.classList.remove("open"); });
      document.getElementById("nocp-cmd-close").onclick = () => bd.classList.remove("open");
    }
    bd.classList.add("open");
    const titleEl = bd.querySelector(".nocp-head strong");
    if (titleEl) titleEl.textContent = `⌘ ${t("ui.cmdPaletteTitle", "Command Palette")}`;
    const inp = document.getElementById("nocp-cmd-input");
    inp.placeholder = t("ui.cmdPalettePh", "Search devices (IP, MAC, name), tabs, settings, or NOC actions...");
    inp.value = "";
    cmdSelIdx = 0;
    renderCmdList("");
    setTimeout(() => inp.focus(), 20);
    inp.oninput = () => { cmdSelIdx = 0; renderCmdList(inp.value); };
    inp.onkeydown = (e) => {
      const items = bd.querySelectorAll(".nocp-cmd-item");
      if (e.key === "ArrowDown") { e.preventDefault(); cmdSelIdx = Math.min(items.length - 1, cmdSelIdx + 1); highlightCmd(items); }
      else if (e.key === "ArrowUp") { e.preventDefault(); cmdSelIdx = Math.max(0, cmdSelIdx - 1); highlightCmd(items); }
      else if (e.key === "Enter" && items[cmdSelIdx]) { e.preventDefault(); items[cmdSelIdx].click(); }
      else if (e.key === "Escape") { bd.classList.remove("open"); }
    };
  }

  function highlightCmd(items) {
    items.forEach((el, i) => el.classList.toggle("sel", i === cmdSelIdx));
  }

  function renderCmdList(qRaw) {
    const q = String(qRaw || "").trim().toLowerCase();
    const listEl = document.getElementById("nocp-cmd-list");
    if (!listEl) return;

    const actions = [
      { label: `🔍 ${t("ui.nocTabPortsLatency", "Deep Port Scan (1-65535) & Latency")}`, sub: t("ui.actionLabel", "Action"), run: () => openNocSuite("ports") },
      { label: `🛡 ${t("ui.nocTabRogue", "Rogue MAC Watchdog")}`, sub: t("ui.actionLabel", "Action"), run: () => openNocSuite("rogue") },
      { label: `🔕 ${t("ui.nocTabMaint", "Maintenance Windows & Uptime")}`, sub: t("ui.actionLabel", "Action"), run: () => openNocSuite("maint") },
      { label: `🔋 ${t("ui.nocTabInfra", "UPS / Proxmox / Config Backups")}`, sub: t("ui.actionLabel", "Action"), run: () => openNocSuite("infra") },
      { label: `🔌 ${t("ui.nocTabVendors", "Vendor & IoT APIs (TP-Link, ZTE, Netgear, Linksys, FortiGate, Huawei, HomeKit)")}`, sub: t("ui.actionLabel", "Action"), run: () => openNocSuite("vendors") },
      { label: `📜 ${t("ui.nocTabSyslog", "Syslog & SNMP Traps")}`, sub: t("ui.actionLabel", "Action"), run: () => openNocSuite("syslog") },
      { label: `🧭 ${t("ui.nocTabDiagPlus", "Path Tracer, DHCP/DNS & Firmware EOL")}`, sub: t("ui.actionLabel", "Action"), run: () => openNocSuite("diagplus") },
      { label: `📺 ${t("ui.nocTabViews", "Saved Views, Kiosk & Guest Links")}`, sub: t("ui.actionLabel", "Action"), run: () => openNocSuite("views") },
      { label: `🎨 ${t("ui.themeEditorTitle", "Custom Theme Color Editor")}`, sub: t("ui.actionLabel", "Action"), run: () => openThemeEditor() },
    ];

    const nodes = getNodes().slice(0, 200).map((n) => ({
      label: `${n.label || n.id} (${window.LanMapCore.nodeIp(n) || n.mac || n.category || ""})`,
      sub: `${n.online ? "🟢" : "🔴"} ${n.room || n.category || ""}`,
      search: `${n.label || ""} ${window.LanMapCore.nodeIp(n)} ${n.mac || ""} ${n.room || ""} ${n.vlan || ""}`.toLowerCase(),
      run: () => {
        if (typeof window.selectNodeById === "function") window.selectNodeById(n.id);
        else {
          const s = document.getElementById("search-input");
          if (s) { s.value = window.LanMapCore.nodeIp(n) || n.label || ""; s.dispatchEvent(new Event("input", { bubbles: true })); }
        }
      },
    }));

    const tabsAndSettings = [
      { label: `🗺 ${t("ids.tab-map", "Map")}`, sub: t("ui.v27CmdTab", "Tab"), run: () => document.getElementById("tab-map")?.click() },
      { label: `📋 ${t("ids.tab-table", "Table")}`, sub: t("ui.v27CmdTab", "Tab"), run: () => document.getElementById("tab-table")?.click() },
      { label: `🗄 ${t("ids.tab-rack", "Rack")} — ${t("ui.v27RackSubDesigner", "Rack Designer & Power")}`, sub: t("ui.v27CmdTab", "Tab"), run: () => document.getElementById("tab-rack")?.click() },
      { label: `🐳 ${t("ids.tab-services", "Services")}`, sub: t("ui.v27CmdTab", "Tab"), run: () => document.getElementById("tab-services")?.click() },
      { label: `🔢 ${t("ids.tab-ipam", "IPAM")}`, sub: t("ui.v27CmdTab", "Tab"), run: () => document.getElementById("tab-ipam")?.click() },
      { label: `📡 ${t("ids.tab-zigbee", "IoT")}`, sub: t("ui.v27CmdTab", "Tab"), run: () => document.getElementById("tab-zigbee")?.click() },
      { label: `📊 ${t("ids.tab-stats", "Stats")}`, sub: t("ui.v27CmdTab", "Tab"), run: () => document.getElementById("tab-stats")?.click() },
      { label: `🛡️ ${t("ids.tab-audit", "Audit")}`, sub: t("ui.v27CmdTab", "Tab"), run: () => document.getElementById("tab-audit")?.click() },
      { label: `⚡ ${t("ui.v41FlowsTab", "Flows & Automation")}`, sub: t("ui.v27CmdTab", "Tab"), run: () => document.getElementById("tab-flows")?.click() },
      { label: `🕰️ ${t("ui.v42TimeTravel", "Topology Time-Travel")}`, sub: "NOC Tool", run: () => window.LanMapV42?.openTimeTravelModal?.() },
      { label: `📡 ${t("ui.v42PathTracer", "Visual Path & Hop Tracer")}`, sub: "NOC Tool", run: () => window.LanMapV42?.openPathTracerModal?.() },
      { label: `📶 ${t("ui.v42WifiHeat", "Toggle Wi-Fi Heatmap")}`, sub: "Map Lens", run: () => window.LanMapV42?.toggleWifiHeatmap?.() },
      { label: `🆕 ${t("ui.v42InboxTitle", "Discovered Devices Inbox")}`, sub: "NOC Tool", run: () => window.LanMapV42?.openDiscoveryInboxModal?.() },
      { label: `📺 ${t("ui.v42Wallboard", "NOC Wallboard TV Mode")}`, sub: "Kiosk", run: () => window.LanMapV42?.toggleWallboardMode?.() },
      { label: `⚙ ${t("ids.tab-settings", "Settings")}`, sub: t("ui.v27CmdTab", "Tab"), run: () => document.getElementById("tab-settings")?.click() },
      { label: `🎨 ${t("ui.v26CatAppearance", "Appearance & Map")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("appearance") },
      { label: `📡 ${t("ui.v26CatDiscovery", "Discovery & Networks")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("discovery") },
      { label: `🌐 ${t("ui.v26CatNetwork", "Hardware")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("network") },
      { label: `🛡️ ${t("ui.v34CatDns", "DNS & Ad-Blocking")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("dns") },
      { label: `📊 ${t("ui.v34CatTelemetry", "Telemetry & Metrics")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("telemetry") },
      { label: `🖥️ ${t("ui.v26CatServers", "Servers, NAS & Homelab")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("servers") },
      { label: `☁️ ${t("ui.v33CatCloud", "Cloud & Hybrid")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("cloud") },
      { label: `🏢 ${t("ui.v33CatRmm", "MSP & RMM")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("rmm") },
      { label: `🤖 ${t("ui.v33CatAutomation", "Automation & Power")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("automation") },
      { label: `🏠 ${t("ui.v26CatSmarthome", "Smart Home & IoT")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("smarthome") },
      { label: `🔔 ${t("ui.v26CatBackups", "Alerts, Backups & Reports")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("backups") },
      { label: `🔐 ${t("ui.v26CatSecurity", "Security & API")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("security") },
      { label: `🏢 ${t("ui.v34CatBusiness", "Business Mode (PostgreSQL)")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("business") },
      { label: `ℹ️ ${t("ui.v33CatAbout", "About & Updates")}`, sub: t("ui.v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.("about") },
    ];

    const matched = [
      ...tabsAndSettings.filter((a) => !q || a.label.toLowerCase().includes(q) || a.sub.toLowerCase().includes(q)),
      ...actions.filter((a) => !q || a.label.toLowerCase().includes(q)),
      ...nodes.filter((n) => !q || n.search.includes(q)).slice(0, 20),
    ];

    listEl.innerHTML = matched.length
      ? matched.map((m, idx) => `<div class="nocp-cmd-item ${idx === 0 ? "sel" : ""}" data-idx="${idx}"><span>${esc(m.label)}</span><span class="hint">${esc(m.sub)}</span></div>`).join("")
      : `<div class="hint" style="padding:12px">${esc(t("ui.noMatchesFound", "No matching devices or actions"))}</div>`;

    listEl.querySelectorAll(".nocp-cmd-item").forEach((el) => {
      el.onclick = () => {
        const i = Number(el.dataset.idx);
        document.getElementById("nocp-cmd-backdrop")?.classList.remove("open");
        matched[i]?.run();
      };
    });
  }

  // ---------------------------------------------------------------------------
  // Custom Theme Color Editor Modal
  // ---------------------------------------------------------------------------
  function openThemeEditor() {
    if (isReadOnlyGuest) return;
    ensureStyles();
    let bd = document.getElementById("nocp-theme-backdrop");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "nocp-theme-backdrop";
      bd.className = "nocp-backdrop";
      bd.innerHTML = `
        <div class="nocp-modal" style="width:min(700px,95vw)">
          <div class="nocp-head">
            <strong>🎨 ${esc(t("ui.themeEditorTitle", "Custom Theme Color Editor"))}</strong>
            <button type="button" class="btn xs" id="nocp-theme-close">✕</button>
          </div>
          <div class="nocp-body">
            <div class="nocp-row">
              <span class="hint">${esc(t("ui.themePresetsLabel", "Presets:"))}</span>
              <button type="button" class="btn xs" data-preset="midnightCyber">${esc(t("ui.presetMidnight", "Midnight Cyber"))}</button>
              <button type="button" class="btn xs" data-preset="matrixEmerald">${esc(t("ui.presetMatrix", "Matrix Emerald"))}</button>
              <button type="button" class="btn xs" data-preset="amberNoc">${esc(t("ui.presetAmber", "Amber NOC"))}</button>
              <button type="button" class="btn xs" data-preset="highContrast">${esc(t("ui.presetContrast", "High Contrast"))}</button>
            </div>
            <div class="nocp-grid" id="nocp-theme-grid"></div>
            <div class="nocp-row" style="margin-top:14px;justify-content:flex-end">
              <button type="button" class="btn xs" id="nocp-theme-reset">${esc(t("ui.resetDefault", "Reset to Default"))}</button>
              <button type="button" class="btn xs" id="nocp-theme-export">${esc(t("ui.exportJsonBtn", "Export JSON"))}</button>
              <button type="button" class="btn primary xs" id="nocp-theme-save">${esc(t("ui.saveThemeBtn", "Save Custom Theme"))}</button>
            </div>
          </div>
        </div>
      `;
      document.body.appendChild(bd);
      bd.addEventListener("click", (e) => { if (e.target === bd) bd.classList.remove("open"); });
      document.getElementById("nocp-theme-close").onclick = () => bd.classList.remove("open");
    }

    const cs = getComputedStyle(document.documentElement);
    const current = {};
    THEME_VARS.forEach((v) => {
      const val = cs.getPropertyValue(v.key).trim();
      current[v.key] = /^#[0-9a-f]{6}$/i.test(val) ? val : "#1a1a1e";
    });

    const grid = document.getElementById("nocp-theme-grid");
    const renderInputs = (vals) => {
      grid.innerHTML = THEME_VARS.map((v) => `
        <div class="nocp-card" style="margin:0;display:flex;align-items:center;justify-content:space-between;gap:8px">
          <span style="font-size:12px">${esc(t(v.labelKey, v.fallback))}</span>
          <input type="color" data-var="${esc(v.key)}" value="${esc(vals[v.key] || "#1a1a1e")}" style="width:42px;height:26px;border:none;background:none;cursor:pointer" />
        </div>
      `).join("");
      grid.querySelectorAll("input[type='color']").forEach((inp) => {
        inp.oninput = () => {
          current[inp.dataset.var] = inp.value;
          applyCustomThemeVars(current);
        };
      });
    };
    renderInputs(current);

    bd.querySelectorAll("[data-preset]").forEach((btn) => {
      btn.onclick = () => {
        const p = THEME_PRESETS[btn.dataset.preset];
        if (!p) return;
        Object.assign(current, p);
        applyCustomThemeVars(current);
        renderInputs(current);
      };
    });

    document.getElementById("nocp-theme-reset").onclick = () => {
      localStorage.removeItem(THEME_STORAGE_KEY);
      applyCustomThemeVars(null);
      bd.classList.remove("open");
    };
    document.getElementById("nocp-theme-save").onclick = () => {
      localStorage.setItem(THEME_STORAGE_KEY, JSON.stringify(current));
      applyCustomThemeVars(current);
      bd.classList.remove("open");
    };
    document.getElementById("nocp-theme-export").onclick = () => {
      const blob = new Blob([JSON.stringify(current, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "lannoc-theme.json";
      a.click();
    };
    bd.classList.add("open");
  }

  // ---------------------------------------------------------------------------
  // NOC Operations Suite Modal (All 4 Pillars)
  // ---------------------------------------------------------------------------
  let activeNocTab = "ports";
  let deepScanPollTimer = null;

  function nodeOptionsHtml(selectedIp = "") {
    return getNodes()
      .map((n) => ({ n, ip: nodeIp(n) }))
      .filter((x) => x.ip)
      .map(({ n, ip }) => `<option value="${esc(ip)}" data-nid="${esc(n.id)}" ${ip === selectedIp ? "selected" : ""}>${esc(n.label || n.id)} (${esc(ip)})</option>`)
      .join("");
  }

  function openNocSuite(tab = "ports") {
    ensureStyles();
    activeNocTab = tab;
    let bd = document.getElementById("nocp-suite-backdrop");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "nocp-suite-backdrop";
      bd.className = "nocp-backdrop";
      bd.innerHTML = `
        <div class="nocp-modal">
          <div class="nocp-head">
            <strong style="display:inline-flex;align-items:center;gap:6px">${ico("wrench", 16)} ${esc(t("ui.nocSuiteTitle", "Z9 Control Center Operations Suite"))}</strong>
            <button type="button" class="btn xs" id="nocp-suite-close">✕</button>
          </div>
          <div class="nocp-tabs" id="nocp-suite-tabs">
            <button type="button" class="nocp-tab" data-tab="ports">${ico("search", 13)} ${esc(t("ui.nocTabPortsLatency", "Deep Scan & Latency"))}</button>
            <button type="button" class="nocp-tab" data-tab="rogue">${ico("shield", 13)} ${esc(t("ui.nocTabRogue", "Rogue MAC Watchdog"))}</button>
            <button type="button" class="nocp-tab" data-tab="maint">${ico("bell", 13)} ${esc(t("ui.nocTabMaint", "Maintenance & Uptime"))}</button>
            <button type="button" class="nocp-tab" data-tab="infra">${ico("plug", 13)} ${esc(t("ui.nocTabInfra", "UPS / Proxmox / Configs"))}</button>
            <button type="button" class="nocp-tab" data-tab="vendors">${ico("cpu", 13)} ${esc(t("ui.nocTabVendorsShort", "Vendor & IoT APIs"))}</button>
            <button type="button" class="nocp-tab" data-tab="syslog">${ico("fileText", 13)} ${esc(t("ui.nocTabSyslog", "Syslog & Traps"))}</button>
            <button type="button" class="nocp-tab" data-tab="diagplus">${ico("activity", 13)} ${esc(t("ui.nocTabDiagPlusShort", "Tracer / DHCP / FW"))}</button>
            <button type="button" class="nocp-tab" data-tab="views">${ico("monitor", 13)} ${esc(t("ui.nocTabViews", "Views / Kiosk / Guest"))}</button>
          </div>
          <div class="nocp-body" id="nocp-suite-body"></div>
        </div>
      `;
      document.body.appendChild(bd);
      bd.addEventListener("click", (e) => { if (e.target === bd) bd.classList.remove("open"); });
      document.getElementById("nocp-suite-close").onclick = () => bd.classList.remove("open");
      bd.querySelectorAll(".nocp-tab").forEach((b) => {
        b.onclick = () => { activeNocTab = b.dataset.tab; renderNocTab(); };
      });
    } else {
      const h = bd.querySelector(".nocp-head strong");
      if (h) h.innerHTML = `${ico("wrench", 16)} ${esc(t("ui.nocSuiteTitle", "Z9 Control Center Operations Suite"))}`;
      const tabMap = {
        ports: `${ico("search", 13)} ${esc(t("ui.nocTabPortsLatency", "Deep Scan & Latency"))}`,
        rogue: `${ico("shield", 13)} ${esc(t("ui.nocTabRogue", "Rogue MAC Watchdog"))}`,
        maint: `${ico("bell", 13)} ${esc(t("ui.nocTabMaint", "Maintenance & Uptime"))}`,
        infra: `${ico("plug", 13)} ${esc(t("ui.nocTabInfra", "UPS / Proxmox / Configs"))}`,
        vendors: `${ico("cpu", 13)} ${esc(t("ui.nocTabVendorsShort", "Vendor & IoT APIs"))}`,
        syslog: `${ico("fileText", 13)} ${esc(t("ui.nocTabSyslog", "Syslog & Traps"))}`,
        diagplus: `${ico("activity", 13)} ${esc(t("ui.nocTabDiagPlusShort", "Tracer / DHCP / FW"))}`,
        views: `${ico("monitor", 13)} ${esc(t("ui.nocTabViews", "Views / Kiosk / Guest"))}`,
      };
      bd.querySelectorAll(".nocp-tab[data-tab]").forEach((b) => {
        if (tabMap[b.dataset.tab]) b.innerHTML = tabMap[b.dataset.tab];
      });
    }
    bd.classList.add("open");
    renderNocTab();
  }

  function renderNocTab() {
    const bd = document.getElementById("nocp-suite-backdrop");
    if (!bd) return;
    bd.querySelectorAll(".nocp-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === activeNocTab));
    const body = document.getElementById("nocp-suite-body");
    if (!body) return;

    if (activeNocTab === "ports") renderPortsLatencyTab(body);
    else if (activeNocTab === "rogue") renderRogueTab(body);
    else if (activeNocTab === "maint") renderMaintUptimeTab(body);
    else if (activeNocTab === "infra") renderInfraTab(body);
    else if (activeNocTab === "vendors") renderVendorsTab(body);
    else if (activeNocTab === "syslog") renderSyslogTab(body);
    else if (activeNocTab === "diagplus") renderDiagPlusTab(body);
    else if (activeNocTab === "views") renderViewsGuestTab(body);
  }

  // --- Tab 1: Deep/Slow Port Scanner (1-65535), Latency Sparklines & SNMP Bandwidth ---
  async function renderPortsLatencyTab(body) {
    body.innerHTML = `
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("search", 14)} ${esc(t("ui.deepPortScannerTitle", "Deep / Slow TCP Port Scanner (All 1–65,535 Ports)"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.deepPortScannerDesc", "Scan all 65,535 TCP ports on a single host or sequentially across all online devices to uncover hidden services and non-standard ports."))}</div>
        <div class="nocp-row">
          <select id="nocp-ps-node"><option value="">${esc(t("ui.selectDeviceOpt", "-- Select device --"))}</option><option value="__all__">${esc(t("ui.allDevicesOpt", "All Devices (Online)"))}</option>${nodeOptionsHtml()}</select>
          <input type="text" id="nocp-ps-ip" placeholder="192.168.0.1" style="width:140px" />
          <select id="nocp-ps-profile">
            <option value="deep">${esc(t("ui.deepScanFast", "Deep Scan (All 65,535 ports — Fast)"))}</option>
            <option value="slow">${esc(t("ui.slowScanStealth", "Slow / Throttled Scan (All 65,535 ports — Gentle)"))}</option>
          </select>
          <button type="button" class="btn primary xs" id="nocp-ps-start">${esc(t("ui.startDeepScan", "Start Full Scan"))}</button>
          <button type="button" class="btn xs" id="nocp-ps-cancel" style="display:none">${esc(t("ui.cancelBtn", "Cancel"))}</button>
        </div>
        <div id="nocp-ps-status"></div>
      </div>
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("activity", 14)} ${esc(t("ui.latencySparklinesTitle", "Latency, Jitter & Packet-Loss Sparklines"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.latencySparklinesDesc", "Rolling ping RTT, jitter, and packet-loss trends recorded automatically from background LAN scans."))}</div>
        <div id="nocp-lat-list" class="hint">${esc(t("ui.loadingWord", "Loading..."))}</div>
      </div>
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("network", 14)} ${esc(t("ui.snmpBwTitle", "SNMP Interface Bandwidth & Error Counters"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.snmpBwDesc", "Poll IF-MIB counters on SNMP-enabled switches or routers. Poll twice to calculate live RX/TX Mbps throughput and interface errors."))}</div>
        <div class="nocp-row">
          <input type="text" id="nocp-bw-ip" placeholder="${esc(t("ui.switchIpPh", "Switch / Router IP"))}" style="width:150px" />
          <input type="text" id="nocp-bw-comm" value="public" placeholder="public" style="width:110px" />
          <button type="button" class="btn xs" id="nocp-bw-run">${esc(t("ui.pollSnmpBw", "Poll Interfaces"))}</button>
        </div>
        <div id="nocp-bw-out"></div>
      </div>
    `;

    const sel = document.getElementById("nocp-ps-node");
    const ipInp = document.getElementById("nocp-ps-ip");
    sel.onchange = () => {
      if (sel.value === "__all__") {
        ipInp.value = "";
        ipInp.placeholder = t("ui.allDevicesOpt", "All Devices (Online)");
        ipInp.disabled = true;
      } else {
        ipInp.disabled = false;
        ipInp.placeholder = "192.168.0.1";
        if (sel.value) ipInp.value = sel.value;
      }
    };

    let currentJobId = null;
    let batchCancelled = false;
    const startBtn = document.getElementById("nocp-ps-start");
    const cancelBtn = document.getElementById("nocp-ps-cancel");
    const renderScanProgress = (labelPrefix, statusTxt, scanned, pct, durMs, openPorts, batchIdx = -1, batchTotal = 0) => {
      const stEl = document.getElementById("nocp-ps-status");
      if (!stEl) return;
      const safePct = Math.max(0, Math.min(100, Number(pct || 0)));
      const overallHtml = batchTotal > 1 ? (() => {
        const overallPct = Math.min(100, Math.round(((batchIdx + safePct / 100) / batchTotal) * 100));
        return `
          <div class="nocp-row" style="margin-bottom:4px;font-size:11.5px">
            <span><strong>${esc(t("ui.allDevicesOpt", "All Devices (Online)"))}</strong> — ${batchIdx + 1} / ${batchTotal} (${overallPct}%)</span>
          </div>
          <div class="nocp-prog" style="margin-bottom:8px;height:7px"><div style="width:${overallPct}%;transition:width .35s ease"></div></div>`;
      })() : "";
      const portsHtml = (openPorts || []).map((p) => `<span class="badge ok" style="margin:2px">${p.port}${p.service ? ` (${esc(p.service)})` : ""}</span>`).join("");
      stEl.innerHTML = `
        ${overallHtml}
        <div class="nocp-row"><span>${labelPrefix ? `<strong>${esc(labelPrefix)}</strong> · ` : ""}${esc(statusTxt)} — ${scanned || 0} / 65,535 (${safePct}%)</span><span class="hint">${((durMs || 0) / 1000).toFixed(1)}s</span></div>
        <div class="nocp-prog" style="height:8px"><div style="width:${safePct > 0 ? safePct : 2}%;transition:width .35s ease"></div></div>
        <div style="margin-top:4px">${portsHtml || `<span class="hint">${esc(t("ui.noOpenPortsYet", "No open ports found yet..."))}</span>`}</div>
      `;
    };
    const runSingleScan = (targetIp, profile, labelPrefix = "", batchIdx = -1, batchTotal = 0) => new Promise(async (resolve) => {
      renderScanProgress(labelPrefix || targetIp, t("ui.loadingWord", "Loading..."), 0, 0, 0, [], batchIdx, batchTotal);
      let d = null;
      try {
        const r = await authFetch(`${apiBase()}/api/noc/deep-ports`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ip: targetIp, profile }),
        });
        d = await r.json().catch(() => ({ ok: false, error: `HTTP ${r.status}` }));
      } catch (err) {
        d = { ok: false, error: err?.message || "Network error" };
      }
      if (!d || !d.ok) {
        const stEl = document.getElementById("nocp-ps-status");
        if (stEl) stEl.innerHTML = `<span style="color:var(--red)">${esc(trText((d && d.error) || t("ui.errorWord", "Error")))}</span>`;
        resolve({ ip: targetIp, openPorts: [], error: d && d.error });
        return;
      }
      currentJobId = d.jobId;
      cancelBtn.style.display = "";
      if (deepScanPollTimer) clearInterval(deepScanPollTimer);
      const poll = async () => {
        if (!currentJobId) { resolve({ ip: targetIp, openPorts: [] }); return; }
        let sd = null;
        try {
          const sr = await authFetch(`${apiBase()}/api/noc/deep-ports?jobId=${encodeURIComponent(currentJobId)}`);
          sd = await sr.json();
        } catch (err) {
          clearInterval(deepScanPollTimer);
          resolve({ ip: targetIp, openPorts: [], error: err?.message || "Poll failed" });
          return;
        }
        if (!document.getElementById("nocp-ps-status")) { clearInterval(deepScanPollTimer); resolve(sd); return; }
        renderScanProgress(labelPrefix || targetIp, sd.status || "running", sd.scanned || 0, sd.percent || 0, sd.durationMs || 0, sd.openPorts || [], batchIdx, batchTotal);
        if (sd.status !== "running") {
          clearInterval(deepScanPollTimer);
          resolve(sd);
        }
      };
      poll();
      deepScanPollTimer = setInterval(poll, 1000);
    });

    startBtn.onclick = async () => {
      const profile = document.getElementById("nocp-ps-profile").value;
      batchCancelled = false;
      startBtn.disabled = true;
      cancelBtn.style.display = "";
      try {
        if (sel.value === "__all__") {
          const targets = getNodes()
            .map((n) => ({ label: n.label || n.id, ip: nodeIp(n), online: n.online !== false && String(n.status || "").toLowerCase() !== "offline" }))
            .filter((x) => x.ip && x.online);
          if (!targets.length) {
            document.getElementById("nocp-ps-status").innerHTML = `<span class="hint">${esc(t("ui.noOnlineDevices", "No online devices with IP addresses found."))}</span>`;
            return;
          }
          const results = [];
          for (let i = 0; i < targets.length; i++) {
            if (batchCancelled) break;
            const tg = targets[i];
            const res = await runSingleScan(tg.ip, profile, `[${i + 1}/${targets.length}] ${tg.label} (${tg.ip})`, i, targets.length);
            results.push({ label: tg.label, ip: tg.ip, openPorts: res.openPorts || [] });
          }
          const stEl = document.getElementById("nocp-ps-status");
          if (stEl && results.length) {
            stEl.innerHTML = `<table class="nocp-table" style="margin-top:6px"><thead><tr><th>${esc(t("ui.colDevice", "Device"))}</th><th>IP</th><th>${esc(t("ui.openPortsCol", "Open Ports"))}</th></tr></thead><tbody>${
              results.map((r) => `<tr><td>${esc(r.label)}</td><td>${esc(r.ip)}</td><td>${(r.openPorts || []).map((p) => `<span class="badge ok" style="margin:2px">${p.port}${p.service ? ` (${esc(p.service)})` : ""}</span>`).join("") || "—"}</td></tr>`).join("")
            }</tbody></table>`;
          }
          return;
        }
        const ip = ipInp.value.trim();
        if (!ip) {
          document.getElementById("nocp-ps-status").innerHTML = `<span class="hint">${esc(t("ui.selectDeviceOpt", "-- Select device --"))}</span>`;
          return;
        }
        await runSingleScan(ip, profile);
      } finally {
        startBtn.disabled = false;
        cancelBtn.style.display = "none";
      }
    };
    cancelBtn.onclick = async () => {
      batchCancelled = true;
      if (!currentJobId) return;
      await authFetch(`${apiBase()}/api/noc/deep-ports`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "cancel", jobId: currentJobId }),
      });
      if (deepScanPollTimer) clearInterval(deepScanPollTimer);
      startBtn.disabled = false;
      cancelBtn.style.display = "none";
    };

    // Latency summaries
    try {
      const lr = await authFetch(`${apiBase()}/api/noc/latency`);
      const ld = await lr.json();
      const sums = ld.summaries || {};
      const byIp = {};
      getNodes().forEach((n) => { const ip = nodeIp(n); if (ip) byIp[ip] = n.label || n.id; });
      const rows = Object.keys(sums).map((ip) => ({ ip, label: byIp[ip] || ip, s: sums[ip] }));
      const latEl = document.getElementById("nocp-lat-list");
      latEl.innerHTML = rows.length
        ? `<table class="nocp-table"><thead><tr><th>${esc(t("ui.colDevice", "Device"))}</th><th>IP</th><th>${esc(t("ui.colSparkline", "Sparkline"))}</th><th>${esc(t("ui.colAvgJitterLoss", "Avg / Jitter / Loss"))}</th></tr></thead><tbody>${
            rows.slice(0, 30).map(({ ip, label, s }) => `<tr><td>${esc(label)}</td><td>${esc(ip)}</td><td>${buildSparklineSvg(s.points)}</td><td>${s.avgMs ?? "—"} ms / ${s.jitterMs ?? "—"} ms / ${s.lossPct}%</td></tr>`).join("")
          }</tbody></table>`
        : `<span class="hint">${esc(t("ui.noLatencyHistory", "Latency history will appear after live scans run."))}</span>`;
    } catch (_) {}

    // SNMP Bandwidth
    document.getElementById("nocp-bw-run").onclick = async () => {
      const ip = document.getElementById("nocp-bw-ip").value.trim();
      const community = document.getElementById("nocp-bw-comm").value.trim() || "public";
      const out = document.getElementById("nocp-bw-out");
      out.innerHTML = `<span class="hint">${esc(t("ui.loadingWord", "Loading..."))}</span>`;
      const r = await authFetch(`${apiBase()}/api/noc/snmp-bandwidth`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ip, community }),
      });
      const d = await r.json();
      if (!d.ok) { out.innerHTML = `<span style="color:var(--red)">${esc(errText(d))}</span>`; return; }
      out.innerHTML = `<table class="nocp-table"><thead><tr><th>IF</th><th>${esc(t("ui.colSpeed", "Speed"))}</th><th>RX / TX Mbps</th><th>${esc(t("ui.colUtil", "Util %"))}</th><th>${esc(t("ui.colErrors", "Errors"))}</th></tr></thead><tbody>${
        (d.interfaces || []).map((f) => `<tr><td>${esc(f.name)}</td><td>${f.speedMbps ?? "—"}</td><td>${f.rxMbps ?? "—"} / ${f.txMbps ?? "—"}</td><td>${f.utilPct != null ? `${f.utilPct}%` : "—"}</td><td>${f.inErrors}/${f.outErrors}</td></tr>`).join("")
      }</tbody></table>`;
    };
  }

  // --- Tab 2: Rogue MAC Watchdog ---
  async function renderRogueTab(body) {
    body.innerHTML = `<div class="hint">${esc(t("ui.loadingWord", "Loading..."))}</div>`;
    const r = await authFetch(`${apiBase()}/api/noc/rogue`);
    const d = await r.json();
    const alerts = d.alerts || [];
    body.innerHTML = `
      <div class="nocp-row" style="justify-content:space-between">
        <div><strong>${esc(t("ui.rogueSummary", "Known MACs: {known} · Unacknowledged: {unacked} · Quarantined: {quar}", { known: d.knownCount || 0, unacked: d.unackedCount || 0, quar: d.quarantinedCount || 0 }))}</strong></div>
        <button type="button" class="btn xs" id="nocp-rogue-ackall">${esc(t("ui.ackAllBtn", "Acknowledge All"))}</button>
      </div>
      <div class="nocp-card">
        ${alerts.length ? `<table class="nocp-table"><thead><tr><th>${esc(t("ui.colType", "Type"))}</th><th>MAC</th><th>IP</th><th>${esc(t("ui.colDevice", "Device"))}</th><th>${esc(t("ui.colActions", "Actions"))}</th></tr></thead><tbody>${
          alerts.map((a) => `<tr>
            <td><span class="badge ${a.acked ? "" : "warn"}">${esc(a.type === "mac_conflict" ? t("ui.macConflictType", "IP/MAC Conflict") : t("ui.newMacType", "New MAC"))}</span></td>
            <td><code>${esc(a.mac)}</code></td><td>${esc(a.ip)}</td><td>${esc(a.name)}</td>
            <td>
              <button type="button" class="btn xs nocp-r-act" data-mac="${esc(a.mac)}" data-act="ack">${esc(t("ui.ackBtn", "Ack"))}</button>
              <button type="button" class="btn xs nocp-r-act" data-mac="${esc(a.mac)}" data-act="quarantine">${esc(t("ui.quarantineBtn", "Quarantine"))}</button>
            </td>
          </tr>`).join("")
        }</tbody></table>` : `<div class="hint">${esc(t("ui.noRogueAlerts", "No rogue MAC or IP-MAC conflict alerts."))}</div>`}
      </div>
    `;
    document.getElementById("nocp-rogue-ackall").onclick = async () => {
      await authFetch(`${apiBase()}/api/noc/rogue`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "ack_all" }) });
      renderRogueTab(body);
    };
    body.querySelectorAll(".nocp-r-act").forEach((b) => {
      b.onclick = async () => {
        await authFetch(`${apiBase()}/api/noc/rogue`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mac: b.dataset.mac, action: b.dataset.act }) });
        renderRogueTab(body);
      };
    });
  }

  // --- Tab 3: Maintenance Windows & Uptime / Incident Timeline ---
  async function renderMaintUptimeTab(body) {
    const [mr, ir] = await Promise.all([
      // One store with the RMM maintenance calendar: both cards list and edit the same windows.
      authFetch(`${apiBase()}/api/v56/maintenance-windows`).then((r) => r.json()),
      authFetch(`${apiBase()}/api/noc/incidents?days=30`).then((r) => r.json()),
    ]);
    let windows = mr.windows || [];
    const uptime = ir.uptime || [];
    const events = ir.events || [];

    body.innerHTML = `
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("bell", 14)} ${esc(t("ui.maintWindowsTitle", "Maintenance Windows / Mute Schedules"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.maintWindowsDesc", "Suppress offline and alert notifications for specific hosts, CIDRs, or all devices during planned reboots or maintenance."))}</div>
        <div class="nocp-row">
          <input type="text" id="nocp-mw-name" placeholder="${esc(t("ui.maintNamePh", "Window name (e.g. Nightly Reboot)"))}" />
          <input type="text" id="nocp-mw-target" placeholder="${esc(t("ui.maintTargetPh", "All / IP / CIDR"))}" style="width:130px" />
          <select id="nocp-mw-mode">
            <option value="daily">${esc(t("ui.maintDaily", "Daily (HH:MM)"))}</option>
            <option value="once">${esc(t("ui.maintOnce", "One-Time (ISO)"))}</option>
          </select>
          <input type="text" id="nocp-mw-start" value="02:00" style="width:120px" />
          <input type="text" id="nocp-mw-end" value="02:30" style="width:120px" />
          <button type="button" class="btn primary xs" id="nocp-mw-add">${esc(t("ui.addBtn", "Add"))}</button>
        </div>
        <div id="nocp-mw-list"></div>
      </div>
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("activity", 14)} ${esc(t("ui.uptimeStatsTitle", "Device Uptime % (7d / 30d)"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.uptimeStatsDesc", "How much of the last 7 and 30 days each device was reachable. Only time that Z9 has a record of counts, and \"—\" means that there is none yet."))}</div>
        ${uptime.length ? `<table class="nocp-table"><thead><tr><th>${esc(t("ui.colDevice", "Device"))}</th><th>IP</th><th>7d %</th><th>30d %</th></tr></thead><tbody>${
          uptime.slice(0, 30).map((u) => `<tr><td>${esc(u.name)}</td><td>${esc(u.ip)}</td><td>${u.uptime7d == null ? "—" : `${u.uptime7d}%`}</td><td>${u.uptime30d == null ? "—" : `${u.uptime30d}%`}</td></tr>`).join("")
        }</tbody></table>` : `<div class="hint">${esc(t("ui.noUptimeData", "Uptime stats build automatically from live scans."))}</div>`}
      </div>
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("clock", 14)} ${esc(t("ui.incidentTimelineTitle", "Incident Timeline"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.incidentTimelineDesc", "Chronological log of recent device online/offline state changes detected during scans."))}</div>
        ${events.length ? `<table class="nocp-table"><thead><tr><th>${esc(t("ui.colTime", "Time"))}</th><th>${esc(t("ui.colDevice", "Device"))}</th><th>${esc(t("ui.colStatus", "Status"))}</th></tr></thead><tbody>${
          events.slice(0, 40).map((ev) => `<tr><td>${esc(ev.iso)}</td><td>${esc(ev.name)} (${esc(ev.ip)})</td><td><span class="badge ${ev.status === "up" ? "ok" : "warn"}">${esc(ev.status)}</span></td></tr>`).join("")
        }</tbody></table>` : `<div class="hint">${esc(t("ui.noIncidentsYet", "No up/down transitions recorded yet."))}</div>`}
      </div>
    `;

    const scopeText = (w) => {
      if (w.scope_type === "device") return w.scope_id;
      if (w.scope_type === "all") return t("v259ScopeAll", "All Endpoints");
      const lbl = { customer: t("v259ScopeCust", "Customer"), site: t("v259ScopeSite", "Site"), group: t("v259ScopeGroup", "Asset Group"), agent: t("v259ScopeAgent", "Endpoint ID") }[w.scope_type] || w.scope_type;
      return w.scope_id ? `${lbl}: ${w.scope_id}` : lbl;
    };
    const schedText = (w) => {
      if (w.recurrence === "once") return `${w.start_iso} → ${w.end_iso}`;
      const rec = { daily: t("v259RecDaily", "Daily"), weekly: t("v259RecWeekly", "Weekly"), monthly: t("v259RecMonthly", "Monthly") }[w.recurrence] || w.recurrence;
      const zone = w.time_zone === "local" ? t("v259LocalTime", "local time") : "UTC";
      return `${rec} @ ${w.start_time} ${zone} (${t("v83MinutesShort", "{n} min", { n: Number(w.duration_min) })})`;
    };
    const hm = (v) => { const m = /^(\d{1,2}):(\d{2})$/.exec(String(v || "").trim()); return m && +m[1] < 24 && +m[2] < 60 ? +m[1] * 60 + +m[2] : null; };
    const reloadMw = async () => {
      const j = await authFetch(`${apiBase()}/api/v56/maintenance-windows`).then((r) => r.json()).catch(() => ({}));
      windows = j.windows || [];
      drawMw();
    };
    const drawMw = () => {
      const el = document.getElementById("nocp-mw-list");
      el.innerHTML = windows.length ? `<table class="nocp-table"><tbody>${
        windows.map((w) => `<tr><td>${esc(w.name)}</td><td><code>${esc(scopeText(w))}</code></td><td>${esc(schedText(w))}</td><td><button type="button" class="btn xs nocp-mw-del" data-id="${esc(w.id)}">✕</button></td></tr>`).join("")
      }</tbody></table>` : `<span class="hint">${esc(t("ui.noMaintWindows", "No maintenance windows configured."))}</span>`;
      el.querySelectorAll(".nocp-mw-del").forEach((b) => {
        b.onclick = async () => {
          await authFetch(`${apiBase()}/api/v56/maintenance-windows/delete`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: b.dataset.id }) });
          reloadMw();
        };
      });
    };
    drawMw();
    document.getElementById("nocp-mw-add").onclick = async () => {
      const target = document.getElementById("nocp-mw-target").value.trim() || "all";
      const mode = document.getElementById("nocp-mw-mode").value;
      const start = document.getElementById("nocp-mw-start").value.trim();
      const end = document.getElementById("nocp-mw-end").value.trim();
      // Same meaning as before: daily windows in the server's local time, one-time windows as ISO (no zone = UTC).
      const payload = {
        name: document.getElementById("nocp-mw-name").value.trim() || "Maintenance",
        scope_type: target.toLowerCase() === "all" ? "all" : "device",
        scope_id: target.toLowerCase() === "all" ? "" : target,
        recurrence: mode === "daily" ? "daily" : "once",
        time_zone: mode === "daily" ? "local" : "utc",
        mute_alerts: true,
        show_status_banner: false,
      };
      if (mode === "daily") {
        const s0 = hm(start), e0 = hm(end);
        if (s0 === null || e0 === null) { (window.LanMapUI ? window.LanMapUI.alert : alert)(t("ui.maintDaily", "Daily (HH:MM)")); return; }
        payload.start_time = start;
        payload.duration_min = Math.max(5, ((e0 - s0) % 1440 + 1440) % 1440 || 5);
      } else {
        payload.start_iso = start;
        payload.end_iso = end;
      }
      const r = await authFetch(`${apiBase()}/api/v56/maintenance-windows/save`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || j.ok === false) { (window.LanMapUI ? window.LanMapUI.alert : alert)(trText(j.error || `HTTP ${r.status}`)); return; }
      reloadMw();
    };
  }

  // --- Tab 4: UPS / APC (kirbah/apc-ups), Proxmox VE & Config Backups/Diffs ---
  async function renderInfraTab(body) {
    body.innerHTML = `
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("plug", 14)} ${esc(t("ui.upsMonitorTitle", "UPS / Power Monitor (NUT, SNMP, apcupsd, APC Smart Protocol)"))}</div>
        <div class="hint" style="margin-bottom:6px;font-size:11.5px">${esc(t("ui.upsMonitorDesc", "Query battery charge, runtime, load %, and input voltage from network-attached UPS units over NUT, SNMP, apcupsd, or APC Smart Protocol."))}</div>
        <div class="nocp-disclaimer">⚠️ ${esc(t("ui.apcUpsDisclaimer", "APC Smart Protocol (kirbah/apc-ups) Disclaimer: Be very careful with APC UPS commands as write/EEPROM commands may erase all configuration and render the UPS unusable. Z9 Control Center issues strictly read-only query commands."))}</div>
        <div class="nocp-row">
          <select id="nocp-ups-proto">
            <option value="nut">NUT (TCP 3493)</option>
            <option value="snmp">SNMP (UPS-MIB / APC PowerNet-MIB)</option>
            <option value="apcupsd">apcupsd NIS (TCP 3551)</option>
            <option value="apc_smart">${esc(t("ui.optApcSmart", "APC Smart Protocol (kirbah/apc-ups, Read-Only)"))}</option>
          </select>
          <input type="text" id="nocp-ups-host" placeholder="192.168.0.x" style="width:140px" />
          <input type="number" id="nocp-ups-port" value="3493" style="width:80px" />
          <input type="text" id="nocp-ups-extra" value="ups" placeholder="ups / public" style="width:110px" />
          <button type="button" class="btn primary xs" id="nocp-ups-probe">${esc(t("ui.probeUpsBtn", "Probe UPS"))}</button>
        </div>
        <label id="nocp-apc-confirm-wrap" style="display:none;align-items:center;gap:8px;margin-top:6px;padding:7px 10px;border:1px solid rgba(245,158,11,.55);border-radius:8px;background:rgba(245,158,11,.08);font-size:12px;cursor:pointer">
          <input type="checkbox" id="nocp-apc-confirm" />
          <span>${esc(t("ui.apcConfirmCheck", "I understand the APC UPS protocol risks (wrong commands/EEPROM writes can brick or power-cycle a UPS) and I swear I know what I am doing."))}</span>
        </label>
        <div id="nocp-ups-out"></div>
      </div>
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("server", 14)} ${esc(t("ui.proxmoxTitle", "Proxmox VE Cluster & VM/LXC Discovery"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.proxmoxDesc", "Connect to a Proxmox VE host with a read-only API token to enumerate cluster nodes, QEMU VMs, and LXC containers."))}</div>
        <div class="nocp-row">
          <input type="text" id="nocp-pve-host" placeholder="192.168.0.10" style="width:140px" />
          <input type="text" id="nocp-pve-tid" placeholder="root@pam!lanmap" style="width:150px" />
          <input type="password" id="nocp-pve-sec" placeholder="${esc(t("ui.tokenSecretPh", "API Token Secret"))}" style="width:150px" />
          <label class="hint" style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="nocp-pve-verify" checked /> ${esc(t("hwVerify", "Check the TLS certificate"))}</label>
          <button type="button" class="btn primary xs" id="nocp-pve-run">${esc(t("ui.queryProxmoxBtn", "Fetch Cluster"))}</button>
        </div>
        <div id="nocp-pve-out"></div>
      </div>
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("save", 14)} ${esc(t("ui.configBackupTitle", "Switch / Router Config Backups & Diffs"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.configBackupDesc", "Pull running-config snapshots from MikroTik RouterOS or SSH-enabled switches, compare diffs, and alert on unexpected configuration drift."))}</div>
        <div class="nocp-row">
          <select id="nocp-cfg-node"><option value="">${esc(t("ui.selectDeviceOpt", "-- Select device --"))}</option>${nodeOptionsHtml()}</select>
          <select id="nocp-cfg-kind">
            <option value="routeros_rest">MikroTik RouterOS (REST)</option>
            <option value="routeros">MikroTik RouterOS (SSH)</option>
            <option value="ssh">${esc(t("ui.optGenericSsh", "Generic SSH (running-config)"))}</option>
          </select>
          <input type="text" id="nocp-cfg-user" placeholder="admin" style="width:100px" />
          <input type="password" id="nocp-cfg-pass" autocomplete="new-password" placeholder="${esc(t("ui.passwordPh", "Password"))}" style="width:110px" />
          <input type="number" id="nocp-cfg-port" value="22" min="1" max="65535" title="${esc(t("ui.portPh", "Port"))} (SSH)" aria-label="${esc(t("ui.portPh", "Port"))} (SSH)" style="width:70px" />
          <button type="button" class="btn primary xs" id="nocp-cfg-snap">${esc(t("ui.snapshotNowBtn", "Snapshot Now"))}</button>
        </div>
        <div class="nocp-row">
          <select id="nocp-cfg-every">${[6, 12, 24, 72, 168].map((h) => `<option value="${h}" ${h === 24 ? "selected" : ""}>${esc(t("ui.everyHoursOpt", "Every {h}h", { h }))}</option>`).join("")}</select>
          <label class="hint" style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="nocp-cfg-alert" checked /> ${esc(t("cfgSchedAlert", "Alert me when the configuration changes"))}</label>
          <label class="hint" style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="nocp-cfg-key" /> ${esc(t("cfgSchedUseKey", "Sign in with the SSH key of the Z9 server instead of a password"))}</label>
          <button type="button" class="btn xs" id="nocp-cfg-sched">${esc(t("cfgSchedSave", "Save schedule"))}</button>
        </div>
        <div id="nocp-cfg-out"></div>
        <div style="font-weight:600;margin:10px 0 2px">${esc(t("cfgSchedTitle", "Scheduled backups"))}</div>
        <div class="hint" style="font-size:11.5px;margin-bottom:6px">${esc(t("cfgSchedHint", "A failed backup is alerted too, when alerts are turned on."))}</div>
        <div id="nocp-cfg-list"></div>
      </div>
    `;

    const protoEl = document.getElementById("nocp-ups-proto");
    const portEl = document.getElementById("nocp-ups-port");
    const apcWrap = document.getElementById("nocp-apc-confirm-wrap");
    const apcChk = document.getElementById("nocp-apc-confirm");
    const syncApcGuard = () => {
      const isApc = protoEl.value === "apc_smart" || protoEl.value === "apcupsd" || protoEl.value === "snmp";
      if (apcWrap) apcWrap.style.display = isApc ? "flex" : "none";
      if (!isApc && apcChk) apcChk.checked = false;
    };
    protoEl.onchange = () => {
      const defaults = { nut: 3493, snmp: 161, apcupsd: 3551, apc_smart: 3000 };
      portEl.value = defaults[protoEl.value] || 3493;
      const extra = document.getElementById("nocp-ups-extra"); // the name of the UPS, or the SNMP community
      if (["", "ups", "public"].includes(extra.value.trim())) extra.value = { nut: "ups", snmp: "public" }[protoEl.value] || "";
      syncApcGuard();
    };
    syncApcGuard();
    document.getElementById("nocp-ups-probe").onclick = async () => {
      const out = document.getElementById("nocp-ups-out");
      const isApc = protoEl.value === "apc_smart" || protoEl.value === "apcupsd" || protoEl.value === "snmp";
      if (isApc && apcChk && !apcChk.checked) {
        out.innerHTML = `<span style="color:var(--amber,#f59e0b)">⚠️ ${esc(t("ui.apcConfirmRequired", "Please tick the APC confirmation checkbox above before probing an APC UPS."))}</span>`;
        return;
      }
      out.innerHTML = `<span class="hint">${esc(t("ui.loadingWord", "Loading..."))}</span>`;
      const d = await authFetch(`${apiBase()}/api/noc/ups-probe`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          protocol: protoEl.value,
          ip: document.getElementById("nocp-ups-host").value.trim(),
          port: Number(portEl.value || 3493),
          upsName: document.getElementById("nocp-ups-extra").value.trim(),
          community: document.getElementById("nocp-ups-extra").value.trim() || "public",
        }),
      }).then((r) => r.json()).catch((err) => ({ ok: false, error: err.message }));
      out.innerHTML = d.ok
        ? `${[
          ["UPS", d.model],
          [t("ui.statusLabel", "Status"), d.status],
          [t("ui.batteryLabel", "Battery"), [d.chargePct != null ? `${d.chargePct}%` : "", d.estMinutes != null ? `${d.estMinutes} min` : d.runtimeSec != null ? `${Math.round(d.runtimeSec / 60)} min` : ""].filter(Boolean).join(" · ")],
          [t("ui.loadPowerLabel", "Load / Power"), [(d.outputLoadPct ?? d.loadPct) != null ? `${d.outputLoadPct ?? d.loadPct}%` : "", d.realPowerW != null ? `${d.realPowerW} W` : ""].filter(Boolean).join(" · ")],
        ].filter(([, v]) => v).map(([k, v]) => `<div class="kv-row"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}<details><summary class="hint">JSON</summary><pre class="nocp-diff">${esc(JSON.stringify(d, null, 2))}</pre></details>`
        : `<span style="color:var(--red)">${esc(errText(d))}</span>`;
    };

    document.getElementById("nocp-pve-run").onclick = async () => {
      const out = document.getElementById("nocp-pve-out");
      out.innerHTML = `<span class="hint">${esc(t("ui.loadingWord", "Loading..."))}</span>`;
      const r = await authFetch(`${apiBase()}/api/noc/proxmox`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          host: document.getElementById("nocp-pve-host").value.trim(),
          tokenId: document.getElementById("nocp-pve-tid").value.trim(),
          tokenSecret: document.getElementById("nocp-pve-sec").value.trim(),
          verifySsl: document.getElementById("nocp-pve-verify").checked,
        }),
      });
      const d = await r.json();
      if (!d.ok) { out.innerHTML = `<span style="color:var(--red)">${esc(errText(d))}</span>`; return; }
      out.innerHTML = `<table class="nocp-table"><thead><tr><th>VMID</th><th>${esc(t("ui.colName", "Name"))}</th><th>${esc(t("ui.colType", "Type"))}</th><th>${esc(t("ui.v24ColNode", "Node"))}</th><th>${esc(t("ui.colStatus", "Status"))}</th><th>CPU / RAM</th></tr></thead><tbody>${
        (d.guests || []).map((g) => `<tr><td>${g.vmid}</td><td>${esc(g.name)}</td><td>${esc(g.type)}</td><td>${esc(g.node)}</td><td><span class="badge ${g.status === "running" ? "ok" : ""}">${esc(g.status)}</span></td><td>${g.cpuPct}% / ${g.memPct}%</td></tr>`).join("")
      }</tbody></table>`;
    };

    const cfgSel = document.getElementById("nocp-cfg-node");
    const refreshCfgList = async () => {
      const opt = cfgSel.selectedOptions[0];
      const nid = opt?.dataset?.nid || "";
      if (!nid) return;
      const r = await authFetch(`${apiBase()}/api/noc/config-backups?nodeId=${encodeURIComponent(nid)}`);
      const d = await r.json();
      const files = d.files || [];
      const out = document.getElementById("nocp-cfg-out");
      out.innerHTML = files.length
        ? `<div class="nocp-row"><select id="nocp-diff-a">${files.map((f) => `<option>${esc(f)}</option>`).join("")}</select><select id="nocp-diff-b">${files.map((f, i) => `<option ${i === 1 ? "selected" : ""}>${esc(f)}</option>`).join("")}</select><button type="button" class="btn xs" id="nocp-diff-btn">${esc(t("ui.compareDiffBtn", "Compare Diff"))}</button></div><div id="nocp-diff-view"></div>`
        : `<span class="hint">${esc(t("ui.noConfigBackups", "No config snapshots saved for this device yet."))}</span>`;
      const diffBtn = document.getElementById("nocp-diff-btn");
      if (diffBtn) {
        diffBtn.onclick = async () => {
          const dr = await authFetch(`${apiBase()}/api/noc/config-backups`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: "diff", nodeId: nid, fileA: document.getElementById("nocp-diff-a").value, fileB: document.getElementById("nocp-diff-b").value }),
          });
          const dd = await dr.json();
          document.getElementById("nocp-diff-view").innerHTML = `<pre class="nocp-diff">${esc(!dd.ok ? errText(dd) : dd.same ? t("cfgDiffSame", "No differences") : dd.diff)}</pre>`;
        };
      }
    };
    cfgSel.onchange = () => {
      document.getElementById("nocp-cfg-pass").placeholder = t("ui.passwordPh", "Password");
      document.getElementById("nocp-cfg-out").innerHTML = "";
      refreshCfgList();
    };
    const byId = (id) => document.getElementById(id);
    const cfgSay = (text, good) => { byId("nocp-cfg-out").innerHTML = `<span style="color:var(--${good ? "green" : "red"})">${good ? "✓ " : ""}${esc(text)}</span>`; };
    const cfgForm = () => ({
      nodeId: cfgSel.selectedOptions[0]?.dataset?.nid || cfgSel.value, ip: cfgSel.value,
      kind: byId("nocp-cfg-kind").value,
      username: byId("nocp-cfg-user").value.trim() || "admin",
      password: byId("nocp-cfg-key").checked ? "" : byId("nocp-cfg-pass").value,
      port: Number(byId("nocp-cfg-port").value) || 22,
    });
    const cfgPost = (path, body) => authFetch(`${apiBase()}${path}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    }).then((r) => r.json()).catch((err) => ({ ok: false, error: err.message }));

    byId("nocp-cfg-key").onchange = () => { byId("nocp-cfg-pass").disabled = byId("nocp-cfg-key").checked; };
    byId("nocp-cfg-snap").onclick = async () => {
      if (!cfgSel.value) return;
      byId("nocp-cfg-out").innerHTML = `<span class="hint">${esc(t("ui.loadingWord", "Loading..."))}</span>`;
      const d = await cfgPost("/api/noc/config-backups", { action: "backup", ...cfgForm() });
      if (!d.ok) cfgSay(errText(d));
      else refreshCfgList();
    };

    const when = (sec) => window.LanMapI18n.formatTs(sec);
    const schedState = (s) => {
      if (s.lastError) return `<span style="color:var(--red)">${esc(t("cfgSchedFailed", "Failed (×{n}): {why}", { n: s.failCount || 1, why: errText(s.lastError) }))}</span>`;
      if (!s.lastOkTs) return `<span class="hint">${esc(t("cfgSchedNotYet", "Not run yet"))}</span>`;
      return `<span style="color:var(--green)">✓ ${esc(when(s.lastOkTs))}</span>`;
    };
    const schedRow = (s) => `<tr data-id="${esc(s.id)}" ${s.enabled ? "" : 'style="opacity:.6"'}>
      <td>${esc(s.label || s.nodeId)}<div class="hint">${esc(s.ip)}</div></td>
      <td>${esc(t("ui.everyHoursOpt", "Every {h}h", { h: s.intervalHours }))}${s.enabled ? "" : ` · ${esc(t("ui.paused", "Paused"))}`}</td>
      <td>${schedState(s)}${s.lastChangeTs ? `<div class="hint">${esc(t("cfgSchedChanged", "Last change: {when}", { when: when(s.lastChangeTs) }))}</div>` : ""}</td>
      <td>${s.nextRunTs ? esc(when(Math.max(s.nextRunTs, Date.now() / 1000))) : "–"}</td>
      <td style="white-space:nowrap">
        <button type="button" class="btn xs" data-act="run">${esc(t("ui.v56RmmRunNowBtn", "Run Now"))}</button>
        <button type="button" class="btn xs" data-act="toggle">${esc(s.enabled ? t("ui.v73TmPause", "Pause") : t("ui.v73TmResume", "Resume"))}</button>
        <button type="button" class="btn xs" data-act="edit">${esc(t("v87EditProv", "Edit"))}</button>
        <button type="button" class="btn xs danger" data-act="delete">${esc(t("ui.deleteBtn", "Delete"))}</button>
      </td></tr>`;
    const showSchedules = (d) => {
      const box = byId("nocp-cfg-list");
      if (!box) return;
      const list = d.schedules || [];
      if (!d.ok) { box.innerHTML = `<span style="color:var(--red)">${esc(errText(d))}</span>`; return; }
      box.innerHTML = list.length
        ? `<table class="nocp-table"><thead><tr><th>${esc(t("ui.colDevice", "Device"))}</th><th></th><th>${esc(t("ui.colStatus", "Status"))}</th><th>${esc(t("v56RmmNextRun", "Next run"))}</th><th></th></tr></thead><tbody>${list.map(schedRow).join("")}</tbody></table>`
        : `<span class="hint">${esc(t("cfgSchedNone", "No scheduled backups yet."))}</span>`;
      box.querySelectorAll("[data-act]").forEach((btn) => {
        const s = list.find((x) => x.id === btn.closest("tr").dataset.id);
        btn.onclick = () => schedAct(btn, s);
      });
    };
    const schedAct = async (btn, s) => {
      const act = btn.dataset.act;
      if (act === "edit") {
        const opt = [...cfgSel.options].find((o) => o.dataset.nid === s.nodeId) || [...cfgSel.options].find((o) => o.value === s.ip);
        if (opt) cfgSel.value = opt.value;
        byId("nocp-cfg-kind").value = s.kind;
        byId("nocp-cfg-user").value = s.username;
        byId("nocp-cfg-port").value = s.port;
        byId("nocp-cfg-pass").value = "";
        byId("nocp-cfg-pass").placeholder = s.hasPassword ? t("v43SecTokSavedPh", "saved, leave empty to keep it") : t("ui.passwordPh", "Password");
        byId("nocp-cfg-key").checked = !s.hasPassword;
        byId("nocp-cfg-key").onchange();
        const every = byId("nocp-cfg-every");
        if (![...every.options].some((o) => Number(o.value) === s.intervalHours)) every.add(new Option(t("ui.everyHoursOpt", "Every {h}h", { h: s.intervalHours }), s.intervalHours));
        every.value = s.intervalHours;
        byId("nocp-cfg-alert").checked = s.alertOnDrift;
        refreshCfgList();
        return;
      }
      if (act === "delete" && !(await window.LanMapUI.confirm(t("askDelete", "Delete “{name}”?", { name: s.label || s.ip })))) return;
      btn.disabled = true;
      const url = "/api/noc/config-schedules";
      const d = await (act === "toggle" ? cfgPost(url, { action: "save", schedule: { id: s.id, enabled: !s.enabled } }) : cfgPost(url, { action: act, id: s.id }));
      btn.disabled = false;
      if (!d.ok) { cfgSay(errText(d)); return; }
      showSchedules(d);
      if (act === "run") refreshCfgList();
    };
    byId("nocp-cfg-sched").onclick = async () => {
      if (!cfgSel.value) return;
      const useKey = byId("nocp-cfg-key").checked;
      const label = (getNodes().find((n) => n.id === cfgSel.selectedOptions[0]?.dataset?.nid) || {}).label || "";
      const d = await cfgPost("/api/noc/config-schedules", { action: "save", schedule: {
        ...cfgForm(), label, clearPassword: useKey, intervalHours: Number(byId("nocp-cfg-every").value),
        alertOnDrift: byId("nocp-cfg-alert").checked, enabled: true,
      } });
      if (!d.ok) { cfgSay(errText(d)); return; }
      byId("nocp-cfg-pass").value = "";
      byId("nocp-cfg-out").innerHTML = "";
      showSchedules(d);
    };
    authFetch(`${apiBase()}/api/noc/config-schedules`).then((r) => r.json()).then(showSchedules).catch((err) => showSchedules({ ok: false, error: err.message }));
  }

  // --- Tab 4b: Vendor & IoT APIs (TP-Link, ZTE Goform, Huawei, Netgear SOAP, Linksys JNAP, FortiGate, HomeKit HAP) ---
  function renderVendorsTab(body) {
    body.innerHTML = `
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:6px;display:inline-flex;align-items:center;gap:6px">${ico("plug", 14)} ${esc(t("ui.vendorsTitle", "Router, Cellular Modem & IoT Vendor APIs"))}</div>
        <div class="hint" style="margin-bottom:8px">${esc(t("ui.homekitNote", "Note: Apple HMHomeManager is iOS/macOS-only; Z9 Control Center probes HomeKit Accessory Protocol (HAP) directly over IP/TCP."))}</div>
        <div class="nocp-row">
          <select id="nocp-vnd-type">
            <option value="zte_goform">${esc(t("ui.optVndZte", "ZTE LTE/5G Modem (Goform / MF286 / CPE)"))}</option>
            <option value="huawei">${esc(t("ui.optVndHuawei", "Huawei Router / HiLink XML API"))}</option>
            <option value="tplink_smarthome">${esc(t("ui.optVndTplinkLocal", "TP-Link SmartHome (Local TCP :9999)"))}</option>
            <option value="tplink_cloud">TP-Link Cloud (Kasa)</option>
            <option value="tplink_c6u">TP-Link Archer C6U</option>
            <option value="netgear_soap">${esc(t("ui.optVndNetgear", "Netgear Router (SOAP :5000)"))}</option>
            <option value="linksys_jnap">Linksys Smart Wi-Fi (JNAP)</option>
            <option value="fortinet">Fortinet FortiGate (FortiOS REST API)</option>
            <option value="homekit_hap">${esc(t("ui.optVndHomekit", "Apple HomeKit Accessory (HAP / IP)"))}</option>
          </select>
          <input type="text" id="nocp-vnd-host" placeholder="192.168.0.1" style="width:140px" />
          <input type="number" id="nocp-vnd-port" placeholder="${esc(t("ui.portPh", "Port"))}" style="width:80px" />
        </div>
        <div class="nocp-row">
          <input type="text" id="nocp-vnd-user" placeholder="${esc(t("ui.usernameOptionalPh", "Username / Email (optional)"))}" style="width:180px" />
          <input type="password" id="nocp-vnd-pass" placeholder="${esc(t("ui.passwordOrTokenPh", "Password / API Token"))}" style="width:180px" />
          <button type="button" class="btn primary xs" id="nocp-vnd-run">${esc(t("ui.probeVendorBtn", "Query Device"))}</button>
          <button type="button" class="btn xs" id="nocp-vnd-save">${esc(t("ui.saveIntegrationBtn", "Save for Auto-Poll"))}</button>
          <button type="button" class="btn xs" id="nocp-vnd-poll">${esc(t("ui.pollAllSavedBtn", "Poll All Saved"))}</button>
        </div>
        <div id="nocp-vnd-out"></div>
      </div>
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:6px;display:inline-flex;align-items:center;gap:6px">${ico("radio", 14)} ${esc(t("ui.savedIntegrationsTitle", "Saved Integrations & Live Polled State"))}</div>
        <div id="nocp-vnd-saved"></div>
      </div>
    `;
    const typeEl = document.getElementById("nocp-vnd-type");
    const portEl = document.getElementById("nocp-vnd-port");
    typeEl.onchange = () => {
      const defPorts = { zte_goform: 80, huawei: 80, tplink_smarthome: 9999, tplink_cloud: 443, tplink_c6u: 80, netgear_soap: 5000, linksys_jnap: 80, fortinet: 443, homekit_hap: 51827 };
      portEl.value = defPorts[typeEl.value] || "";
    };
    typeEl.onchange();
    const saveConfigs = async (configs) => {
      const r = await authFetch(`${apiBase()}/api/noc/vendor-configs`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ configs }) });
      const d = await r.json().catch(() => ({}));
      document.getElementById("nocp-vnd-out").innerHTML = r.ok ? "" : `<span style="color:var(--red)">${esc(errText(d))}</span>`;
      loadSaved();
    };
    const loadSaved = async () => {
      try {
        const [cr, lr] = await Promise.all([
          authFetch(`${apiBase()}/api/noc/vendor-configs`).then((r) => r.json()),
          authFetch(`${apiBase()}/api/noc/vendor-live`).then((r) => r.json()),
        ]);
        const cfgs = cr.configs || [];
        const items = lr.items || [];
        const el = document.getElementById("nocp-vnd-saved");
        if (!el) return;
        const state = (lv) => (lv ? `<span class="badge ${lv.ok ? "ok" : "warn"}">${lv.ok ? "OK" : esc(errText(lv))}</span> <span class="hint">${esc(window.LanMapI18n?.formatTs?.(lv.polledAt) ?? lv.polledAt ?? "")}</span>` : "—");
        const own = cfgs.map((c, idx) => `<tr><td><b>${esc(c.vendor)}</b></td><td>${esc(c.host)}</td><td>${state(items.find((x) => x.id === c.id))}</td><td><button type="button" class="btn xs nocp-vc-del" data-idx="${idx}">✕</button></td></tr>`);
        const other = items.filter((x) => !cfgs.some((c) => c.id === x.id)).map((x) => `<tr><td><b>${esc(x.name)}</b></td><td>${esc(x.host)}</td><td>${state(x)}</td><td></td></tr>`);
        el.innerHTML = `<div class="hint" style="margin-bottom:6px">${esc(t("ui.vndEvery", "Z9 asks these every 15 minutes."))}</div>` + (own.length + other.length
          ? `<table class="nocp-table"><tbody>${[...own, ...other].join("")}</tbody></table>`
          : `<span class="hint">${esc(t("ui.noSavedIntegrations", "No saved vendor integrations yet."))}</span>`);
        el.querySelectorAll(".nocp-vc-del").forEach((b) => {
          b.onclick = async () => {
            cfgs.splice(Number(b.dataset.idx), 1);
            await saveConfigs(cfgs);
          };
        });
      } catch (_) {}
    };
    loadSaved();
    document.getElementById("nocp-vnd-save").onclick = async () => {
      if (typeEl.value !== "tplink_cloud" && !document.getElementById("nocp-vnd-host").value.trim()) {
        document.getElementById("nocp-vnd-out").innerHTML = `<span style="color:var(--red)">${esc(t("ui.hwErrHost", "Enter the device's host name or IP address."))}</span>`;
        return;
      }
      const cr = await authFetch(`${apiBase()}/api/noc/vendor-configs`).then((r) => r.json());
      const cfgs = cr.configs || [];
      cfgs.push({
        vendor: typeEl.value,
        host: document.getElementById("nocp-vnd-host").value.trim(),
        port: Number(portEl.value || 0),
        username: document.getElementById("nocp-vnd-user").value.trim(),
        password: document.getElementById("nocp-vnd-pass").value,
        apiToken: document.getElementById("nocp-vnd-pass").value,
        enabled: true,
      });
      await saveConfigs(cfgs);
    };
    document.getElementById("nocp-vnd-poll").onclick = async () => {
      const out = document.getElementById("nocp-vnd-out");
      out.innerHTML = `<span class="hint">${esc(t("ui.loadingWord", "Loading..."))}</span>`;
      const d = await authFetch(`${apiBase()}/api/noc/vendor-poll`, { method: "POST" }).then((r) => r.json());
      out.innerHTML = d.ok ? "" : `<span style="color:var(--red)">${esc(errText(d))}</span>`;  // the answers are in the list below
      loadSaved();
    };
    document.getElementById("nocp-vnd-run").onclick = async () => {
      const out = document.getElementById("nocp-vnd-out");
      out.innerHTML = `<span class="hint">${esc(t("ui.loadingWord", "Loading..."))}</span>`;
      const r = await authFetch(`${apiBase()}/api/noc/vendor-probe`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          vendor: typeEl.value,
          host: document.getElementById("nocp-vnd-host").value.trim(),
          port: Number(portEl.value || 0),
          username: document.getElementById("nocp-vnd-user").value.trim(),
          password: document.getElementById("nocp-vnd-pass").value,
          apiToken: document.getElementById("nocp-vnd-pass").value,
        }),
      });
      const d = await r.json();
      out.innerHTML = d.ok
        ? `${d.onlyReachable ? `<div class="hint">${esc(t("ui.vndOnlyReachable", "The router answers, but Z9 cannot read this model's data."))}</div>` : ""}<pre class="nocp-diff">${esc(JSON.stringify(d, null, 2))}</pre>`
        : `<span style="color:var(--red)">${esc(errText(d))}</span>`;
    };
  }

  // --- Tab 4c: Syslog & SNMP Trap Receiver ---
  async function renderSyslogTab(body) {
    const d = await authFetch(`${apiBase()}/api/noc/syslog`).then((r) => r.json());
    const evs = d.events || [];
    body.innerHTML = `
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("fileText", 14)} ${esc(t("ui.syslogTitle", "Syslog & SNMP Trap Receiver"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.syslogDesc", "Listen for incoming UDP Syslog messages and SNMP Traps from routers, firewalls, and switches and correlate them to devices on your map."))}</div>
        <div class="nocp-row">
          <span>${esc(t("ui.listenerStatusLabel", "Status:"))} <b style="color:${d.running ? "var(--green)" : "var(--muted)"}">${esc(d.running ? t("ui.runningWord", "Running") : t("ui.stoppedWord", "Stopped"))}</b></span>
          <input type="number" id="nocp-sys-p1" value="${d.syslogPort || 5140}" style="width:85px" title="${esc(t("ui.syslogUdpPortTitle", "Syslog UDP Port"))}" />
          <input type="number" id="nocp-sys-p2" value="${d.trapPort || 1620}" style="width:85px" title="${esc(t("ui.snmpTrapUdpPortTitle", "SNMP Trap UDP Port"))}" />
          <button type="button" class="btn primary xs" id="nocp-sys-start">${esc(t("ui.startListenersBtn", "Start Listeners"))}</button>
          <button type="button" class="btn xs" id="nocp-sys-stop">${esc(t("ui.stopBtn", "Stop"))}</button>
          <button type="button" class="btn xs" id="nocp-sys-test">${esc(t("ui.testEventBtn", "Test Event"))}</button>
          <button type="button" class="btn xs" id="nocp-sys-clear">${esc(t("ui.clearBtn", "Clear"))}</button>
        </div>
        ${d.lastError ? `<div style="color:var(--red);font-size:12px">${esc(d.lastError)}</div>` : ""}
      </div>
      <div class="nocp-card">
        ${evs.length ? `<table class="nocp-table"><thead><tr><th>${esc(t("ui.colTime", "Time"))}</th><th>${esc(t("ui.colType", "Type"))}</th><th>${esc(t("ui.colDevice", "Device"))}</th><th>${esc(t("ui.colMessage", "Message"))}</th></tr></thead><tbody>${
          evs.slice(0, 80).map((e) => `<tr><td>${esc((e.ts || "").slice(11, 19))}</td><td><span class="badge">${esc(e.kind)}/${esc(e.severity)}</span></td><td>${esc(e.nodeName || e.sourceIp)}</td><td>${esc(e.message)}</td></tr>`).join("")
        }</tbody></table>` : `<div class="hint">${esc(t("ui.noSyslogEvents", "No syslog or SNMP trap events captured yet."))}</div>`}
      </div>
    `;
    const postSys = async (payload) => {
      const r = await authFetch(`${apiBase()}/api/noc/syslog`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      if (!r.ok) { window.LanMapCore.toast(errText(await r.json().catch(() => ({}))), "error"); return; }
      renderSyslogTab(body);
    };
    document.getElementById("nocp-sys-start").onclick = () => postSys({ action: "start", syslogPort: Number(document.getElementById("nocp-sys-p1").value || 5140), trapPort: Number(document.getElementById("nocp-sys-p2").value || 1620) });
    document.getElementById("nocp-sys-stop").onclick = () => postSys({ action: "stop" });
    document.getElementById("nocp-sys-test").onclick = () => postSys({ action: "test" });
    document.getElementById("nocp-sys-clear").onclick = () => postSys({ action: "clear" });
  }

  // --- Tab 4d: Path Tracer, Rack Power Tree, DHCP/DNS & Firmware EOL ---
  function renderDiagPlusTab(body) {
    body.innerHTML = `
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("activity", 14)} ${esc(t("ui.pathTracerTitle", "Interactive Cable Tracer & Rack Power Tree"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.pathTracerDesc", "Trace every switch port, VLAN hop, and upstream UPS power source from any selected device back to your WAN gateway."))}</div>
        <div class="nocp-row">
          <select id="nocp-tr-node"><option value="">${esc(t("ui.selectDeviceOpt", "-- Select device --"))}</option>${nodeOptionsHtml()}</select>
          <button type="button" class="btn primary xs" id="nocp-tr-run">${esc(t("ui.tracePathBtn", "Trace Path"))}</button>
        </div>
        <div id="nocp-tr-out"></div>
      </div>
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("search", 14)} ${esc(t("ui.dhcpDnsTitle", "DHCP Lease / IP Conflict & DNS Record Explorer"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.dhcpDnsDesc", "Detect duplicate IPs or MAC collisions on the LAN and verify forward/reverse DNS (A vs PTR) records for every host."))}</div>
        <button type="button" class="btn xs" id="nocp-dd-run">${esc(t("ui.analyzeDhcpDnsBtn", "Analyze IP Conflicts & DNS"))}</button>
        <div id="nocp-dd-out" style="margin-top:8px"></div>
      </div>
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("shield", 14)} ${esc(t("ui.firmwareEolTitle", "Hardware / Firmware Lifecycle & EOL Tracker"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.firmwareEolDesc", "Compares the versions your devices report with a short list of old ones. It does not tell whether a version is the newest."))}</div>
        <button type="button" class="btn xs" id="nocp-fw-run">${esc(t("ui.scanFirmwareBtn", "Check Firmware & EOL"))}</button>
        <div id="nocp-fw-out" style="margin-top:8px"></div>
      </div>
    `;
    document.getElementById("nocp-tr-run").onclick = async () => {
      const sel = document.getElementById("nocp-tr-node");
      const nid = sel.selectedOptions[0]?.dataset?.nid || "";
      if (!nid) return;
      const d = await authFetch(`${apiBase()}/api/noc/trace-path?nodeId=${encodeURIComponent(nid)}`).then((r) => r.json());
      const out = document.getElementById("nocp-tr-out");
      if (!d.ok) { out.innerHTML = `<span style="color:var(--red)">${esc(trText(d.error || ""))}</span>`; return; }
      const chain = (d.hops || []).map((h) => `<span class="badge ok">${esc(h.label)}${h.port ? ` [${esc(h.port)}]` : ""}${h.vlan ? ` VLAN ${esc(h.vlan)}` : ""}</span>`).join(" → ");
      const upsHtml = (d.poweredBy || []).map((u) => `<span class="badge">${ico("battery", 12)} ${esc(u.label)}</span>`).join(" ");
      out.innerHTML = `<div style="margin:6px 0">${chain} ${upsHtml ? ` ← ${upsHtml}` : ""}</div>${d.reachesRouter === false ? `<div class="hint">${esc(t("ui.traceNoRouter", "The map has no unbroken line of links from this device to a router."))}</div>` : ""}`;
    };
    document.getElementById("nocp-dd-run").onclick = async () => {
      const out = document.getElementById("nocp-dd-out");
      out.innerHTML = `<span class="hint">${esc(t("ui.loadingWord", "Loading..."))}</span>`;
      const d = await authFetch(`${apiBase()}/api/noc/dhcp-dns`).then((r) => r.json());
      const confHtml = [...(d.ipConflicts || []).map((c) => `IP ${esc(c.ip)}: ${esc(c.devices.join(", "))}`), ...(d.macConflicts || []).map((c) => `MAC ${esc(c.mac)}: ${esc(c.devices.join(", "))}`)].join("<br>");
      out.innerHTML = `${confHtml ? `<div class="nocp-disclaimer">${confHtml}</div>` : `<div class="hint">${esc(t("ui.dhcpNoConflict", "No address is used by two devices on the map."))}</div>`}<table class="nocp-table"><thead><tr><th>${esc(t("ui.colDevice", "Device"))}</th><th>IP</th><th>PTR</th><th>${esc(t("ui.colStatus", "Status"))}</th></tr></thead><tbody>${
        (d.dnsRows || []).slice(0, 40).map((r) => `<tr><td>${esc(r.label)}</td><td>${esc(r.ip)}</td><td>${esc(r.ptr || "—")}</td><td>${r.mismatch ? `<span class="badge warn">${esc(t("ui.dnsMismatch", "The name leads to another address"))}</span>` : (r.ptr && r.forwardIp ? `<span class="badge ok">OK</span>` : "—")}</td></tr>`).join("")
      }</tbody></table>${d.dnsTotal > Math.min(40, (d.dnsRows || []).length) ? `<div class="hint">${esc(t("ui.shownOf", "{n} of {total} shown", { n: Math.min(40, (d.dnsRows || []).length), total: d.dnsTotal }))}</div>` : ""}`;
    };
    document.getElementById("nocp-fw-run").onclick = async () => {
      const out = document.getElementById("nocp-fw-out");
      out.innerHTML = `<span class="hint">${esc(t("ui.loadingWord", "Loading..."))}</span>`;
      const d = await authFetch(`${apiBase()}/api/noc/firmware-eol`).then((r) => r.json());
      const verdict = (it) => ({ fwOldRouterOs: t("ui.fwOldRouterOs", "RouterOS 6: the old main version"), fwOldSystem: t("ui.fwOldSystem", "No longer updated by its maker") }[it.note]
        || (it.status === "unlisted" ? t("ui.fwUnlisted", "Not on the list of old versions") : t("ui.unknown", "Unknown")));
      out.innerHTML = `<table class="nocp-table"><thead><tr><th>${esc(t("ui.colDevice", "Device"))}</th><th>${esc(t("ui.colModel", "Model"))}</th><th>${esc(t("ui.colFirmware", "Firmware"))}</th><th>${esc(t("ui.colStatus", "Status"))}</th></tr></thead><tbody>${
        (d.items || []).map((it) => `<tr><td>${esc(it.label)}</td><td>${esc(it.model || it.vendor || "—")}</td><td>${esc(it.firmware || "—")}</td><td><span class="badge ${it.status === "outdated" ? "warn" : ""}">${esc(verdict(it))}</span></td></tr>`).join("")
      }</tbody></table>`;
    };
  }

  // --- Tab 5: Saved Views, Kiosk Auto-Rotate & Read-Only Guest Links ---
  async function renderViewsGuestTab(body) {
    const [vr, gr] = await Promise.all([
      authFetch(`${apiBase()}/api/noc/saved-views`).then((r) => r.json()),
      authFetch(`${apiBase()}/api/noc/guest-tokens`).then((r) => r.json()),
    ]);
    let views = vr.views || [];
    const tokens = gr.tokens || [];
    const day = (sec) => window.LanMapI18n.formatTs(sec);
    const linkEnd = (tk) => (!tk.endsTs ? t("guestNoEnd", "No end date")
      : tk.ended ? t("guestEnded", "Ended {when}", { when: day(tk.endsTs) }) : t("guestUntil", "Works until {when}", { when: day(tk.endsTs) }));

    body.innerHTML = `
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("monitor", 14)} ${esc(t("ui.savedViewsKioskTitle", "Saved Views & Kiosk / Wall-Display Mode"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.savedViewsKioskDesc", "Save filtered map presets (e.g. Server Room, Wi-Fi APs) and auto-cycle through them on a NOC wall screen."))}</div>
        <div class="nocp-row">
          <input type="text" id="nocp-sv-name" placeholder="${esc(t("ui.viewNamePh", "View name (e.g. Server Room)"))}" />
          <input type="text" id="nocp-sv-search" placeholder="${esc(t("ui.filterSearchPh", "Filter / Search text"))}" />
          <input type="number" id="nocp-sv-sec" value="15" min="5" max="300" style="width:80px" />
          <button type="button" class="btn primary xs" id="nocp-sv-add">${esc(t("ui.saveViewBtn", "Save View"))}</button>
          <button type="button" class="btn xs" id="nocp-sv-kiosk">${ico("monitor", 12)} ${esc(t("ui.startKioskBtn", "Start Kiosk Rotate"))}</button>
        </div>
        <div id="nocp-sv-list"></div>
      </div>
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("key", 14)} ${esc(t("ui.guestLinksTitle", "RBAC / Read-Only Guest Share Links"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.guestLinksDesc", "Create revocable, strictly read-only shareable URLs for family TVs, clients, or managers without giving them admin PIN access."))}</div>
        <div class="nocp-row">
          <input type="text" id="nocp-gt-label" placeholder="${esc(t("ui.guestLabelPh", "Label (e.g. Family TV)"))}" />
          <select id="nocp-gt-days" title="${esc(t("guestDays", "How long the link works"))}" aria-label="${esc(t("guestDays", "How long the link works"))}">${[7, 30, 90, 365].map((n) => `<option value="${n}" ${n === 30 ? "selected" : ""}>${esc(t("ipamDays", "{n} days", { n }))}</option>`).join("")}<option value="0">${esc(t("guestNoEnd", "No end date"))}</option></select>
          <button type="button" class="btn primary xs" id="nocp-gt-create">${esc(t("ui.createGuestLinkBtn", "Generate Read-Only Link"))}</button>
        </div>
        <div id="nocp-gt-created"></div>
        <div id="nocp-gt-list">${
          tokens.length ? `<table class="nocp-table"><tbody>${
            tokens.map((tk) => `<tr><td>${esc(tk.label)}</td><td><code>${esc(tk.preview)}</code></td><td><span class="${tk.ended ? "badge warn" : "hint"}">${esc(linkEnd(tk))}</span></td><td class="hint">${esc(tk.usedTs ? t("guestUsed", "Last used {when}", { when: day(tk.usedTs) }) : t("guestUnused", "Not used yet"))}</td><td><button type="button" class="btn xs nocp-gt-rev" data-id="${esc(tk.id)}">${esc(t("ui.revokeBtn", "Revoke"))}</button></td></tr>`).join("")
          }</tbody></table>` : `<span class="hint">${esc(t("ui.noGuestTokens", "No active guest links."))}</span>`
        }</div>
      </div>
      <div class="nocp-card">
        <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico("fileText", 14)} ${esc(t("ui.stringOverridesTitle", "Custom UI String Overrides"))}</div>
        <div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(t("ui.stringOverridesDesc", "Rename any Z9 Control Center heading, button, or label without editing code by entering its translation key (e.g. ui.nocSuiteTitle) and your custom text — great for white-labeling."))}</div>
        <div class="nocp-row">
          <input type="text" id="nocp-ov-key" placeholder="ui.nocSuiteTitle" style="width:180px" />
          <input type="text" id="nocp-ov-val" placeholder="${esc(t("ui.customLabelPh", "Custom label text"))}" style="width:220px" />
          <button type="button" class="btn primary xs" id="nocp-ov-save">${esc(t("ui.saveOverrideBtn", "Save Override"))}</button>
          <button type="button" class="btn xs" id="nocp-ov-reset">${esc(t("ui.resetDefault", "Reset to Default"))}</button>
        </div>
        <div id="nocp-ov-msg" class="hint"></div>
      </div>
    `;

    const drawViews = () => {
      const el = document.getElementById("nocp-sv-list");
      el.innerHTML = views.length ? `<table class="nocp-table"><tbody>${
        views.map((v, idx) => `<tr><td><b>${esc(v.name)}</b></td><td><code>${esc(v.search || "*")}</code></td><td>${v.kioskSeconds}s</td><td><button type="button" class="btn xs nocp-sv-apply" data-idx="${idx}">${esc(t("ui.applyBtn", "Apply"))}</button> <button type="button" class="btn xs nocp-sv-del" data-idx="${idx}">✕</button></td></tr>`).join("")
      }</tbody></table>` : `<span class="hint">${esc(t("ui.noSavedViews", "No saved views yet."))}</span>`;
      el.querySelectorAll(".nocp-sv-apply").forEach((b) => { b.onclick = () => { applySavedView(views[Number(b.dataset.idx)]); document.getElementById("nocp-suite-backdrop")?.classList.remove("open"); }; });
      el.querySelectorAll(".nocp-sv-del").forEach((b) => {
        b.onclick = async () => {
          await changeViews({ action: "delete", id: views[Number(b.dataset.idx)].id });
        };
      });
    };
    drawViews();
    // One change at a time: somebody else may have saved a view since this page was opened.
    const changeViews = async (body) => {
      const d = await authFetch(`${apiBase()}/api/noc/saved-views`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
        .then((r) => r.json()).catch((err) => ({ ok: false, error: err.message }));
      if (d.ok) views = d.views;
      drawViews();
      if (!d.ok) document.getElementById("nocp-sv-list").insertAdjacentHTML("afterbegin", `<div style="color:var(--red)">${esc(errText(d))}</div>`);
    };

    document.getElementById("nocp-sv-add").onclick = async () => {
      await changeViews({ action: "add", view: {
        name: document.getElementById("nocp-sv-name").value.trim() || "View",
        search: document.getElementById("nocp-sv-search").value.trim(),
        kioskSeconds: Number(document.getElementById("nocp-sv-sec").value || 15),
      } });
    };
    document.getElementById("nocp-sv-kiosk").onclick = () => {
      document.getElementById("nocp-suite-backdrop")?.classList.remove("open");
      startKioskMode(views);
    };

    document.getElementById("nocp-gt-create").onclick = async () => {
      const r = await authFetch(`${apiBase()}/api/noc/guest-tokens`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "create", label: document.getElementById("nocp-gt-label").value.trim() || "Read-Only Guest", days: Number(document.getElementById("nocp-gt-days").value) }),
      });
      const d = await r.json();
      if (d.ok && d.token) {
        const url = `${window.location.origin}${window.location.pathname}?guest=${encodeURIComponent(d.token)}`;
        document.getElementById("nocp-gt-created").innerHTML = `<div class="nocp-disclaimer">${esc(t("ui.copyGuestLinkOnce", "Copy this read-only link now (shown once):"))} <br><code>${esc(url)}</code></div>`;
      } else {
        document.getElementById("nocp-gt-created").innerHTML = `<span style="color:var(--red)">${esc(errText(d))}</span>`;
      }
    };
    body.querySelectorAll(".nocp-gt-rev").forEach((b) => {
      b.onclick = async () => {
        await authFetch(`${apiBase()}/api/noc/guest-tokens`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "revoke", id: b.dataset.id }) });
        renderViewsGuestTab(body);
      };
    });
    const ovSave = document.getElementById("nocp-ov-save");
    const ovReset = document.getElementById("nocp-ov-reset");
    if (ovSave) ovSave.onclick = () => {
      const k = document.getElementById("nocp-ov-key").value.trim();
      const v = document.getElementById("nocp-ov-val").value;
      if (!k) return;
      let cur = {};
      try { cur = JSON.parse(localStorage.getItem("lanmap_custom_i18n_v1") || "{}"); } catch {}
      cur[k] = v;
      localStorage.setItem("lanmap_custom_i18n_v1", JSON.stringify(cur));
      document.getElementById("nocp-ov-msg").textContent = `✓ ${k} = ${v}`;
    };
    if (ovReset) ovReset.onclick = () => {
      localStorage.removeItem("lanmap_custom_i18n_v1");
      document.getElementById("nocp-ov-msg").textContent = "✓";
    };
  }

  // ---------------------------------------------------------------------------
  // Topbar Buttons & Global Keyboard Shortcuts
  // ---------------------------------------------------------------------------
  // The NOC suite opens from the Tools tab and the command palette (Ctrl+K / "/"); the toolbar has one
  // Search button (Search All) instead of separate NOC, Ctrl+K and Search All buttons.
  window.LanMapNocPlus = Object.assign(window.LanMapNocPlus || {}, { openNocSuite: (tab) => openNocSuite(tab || "ports"), openCommandPalette: () => openCommandPalette() });

  document.addEventListener("keydown", (e) => {
    const tag = (e.target && e.target.tagName || "").toLowerCase();
    const isTyping = tag === "input" || tag === "textarea" || tag === "select" || e.target?.isContentEditable;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      openCommandPalette();
    } else if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey && !isTyping) {
      e.preventDefault();
      openCommandPalette();
    } else if (e.key === "Escape" && kioskTimer) {
      stopKioskMode();
    }
  });

  window.addEventListener("DOMContentLoaded", () => {
    loadSavedCustomTheme();
    initGuestMode();
    const dispBtn = document.getElementById("btn-open-theme-editor");
    if (dispBtn) {
      dispBtn.textContent = `🎨 ${t("ui.customColorEditorBtn", "Custom Color Editor")}`;
      dispBtn.onclick = openThemeEditor;
    }
    if (new URLSearchParams(window.location.search).get("kiosk") === "1") {
      authFetch(`${apiBase()}/api/noc/saved-views`).then((r) => r.json()).then((d) => startKioskMode(d.views || [])).catch(() => {});
    }
  });

  window.LanmapNocPlus = {
    openCommandPalette,
    openNocSuite,
    openThemeEditor,
    startKioskMode,
    stopKioskMode,
  };

  const _regHelp = (k, tk, tf, b) => window.LanMapHelp ? window.LanMapHelp.registerTopic(k, tk, tf, b) : (window.__LanMapHelpQueue = window.__LanMapHelpQueue || []).push({ key: k, titleKey: tk, titleFallback: tf, bullets: b });
  _regHelp("nocsuite", ...["v90HelpTNocSuite", "Operations Suite", [["v59HelpNocSuite1", "Deep Scan & Latency: Run full 1–65,535 TCP port scans on a device (or all online devices), inspect latency/jitter sparklines, and poll SNMP IF-MIB bandwidth counters."], ["v59HelpNocSuite2", "Rogue MAC, Maintenance & Uptime: Acknowledge or quarantine unknown MACs, schedule alert mute windows, and view 7d/30d uptime percentages."], ["v59HelpNocSuite3", "UPS/Proxmox/Configs, Syslog & Views: Probe UPS units (with explicit APC safety confirmation), pull Proxmox/config diffs, capture Syslog/SNMP traps, and manage Kiosk/Guest links or Custom UI String Overrides."]]]);
  _regHelp("guest", ...["v90HelpTGuest", "Read-only view", [["v90HelpGuest1", "You opened a read-only link: you can look at the map, its history and the racks, but you cannot change anything."], ["v90HelpGuest2", "Ask whoever runs this Z9 Control Center for an account or the Admin PIN if you need to make changes."]]]);
})();
