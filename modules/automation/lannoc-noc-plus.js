/* Z9 Control Center — Theme editor: colours of the user's own over the chosen theme, kept in this browser. */
(() => {
  "use strict";

  const { t, esc, saveFile, escapeCloses } = window.LanMapCore;
  const THEME_STORAGE_KEY = "lanmap_custom_theme_v1";
  const THEME_VARS = [
    { key: "--bg", labelKey: "themeVarBg", fallback: "Background" },
    { key: "--panel", labelKey: "themeVarPanel", fallback: "Panel" },
    { key: "--panel-2", labelKey: "themeVarPanel2", fallback: "Secondary Panel" },
    { key: "--surface", labelKey: "themeVarSurface", fallback: "Surface" },
    { key: "--border", labelKey: "themeVarBorder", fallback: "Border" },
    { key: "--text", labelKey: "themeVarText", fallback: "Primary Text" },
    { key: "--muted", labelKey: "themeVarMuted", fallback: "Muted Text" },
    { key: "--accent", labelKey: "themeVarAccent", fallback: "Accent" },
    { key: "--green", labelKey: "themeVarGreen", fallback: "Online / Green" },
    { key: "--amber", labelKey: "themeVarAmber", fallback: "Warning / Amber" },
    { key: "--red", labelKey: "themeVarRed", fallback: "Offline / Red" },
    { key: "--card-fill", labelKey: "themeVarCardFill", fallback: "Node Card Fill" },
    { key: "--card-title", labelKey: "themeVarCardTitle", fallback: "Node Title" },
    { key: "--card-sub", labelKey: "themeVarCardSub", fallback: "Node Subtitle" },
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

  // A variable that is not in vars follows the chosen theme.
  function applyCustomThemeVars(vars) {
    const root = document.documentElement;
    for (const { key } of THEME_VARS) {
      if (vars?.[key]) root.style.setProperty(key, vars[key]);
      else root.style.removeProperty(key);
    }
  }

  function savedTheme() {
    try { return JSON.parse(localStorage.getItem(THEME_STORAGE_KEY)) || {}; } catch (_) { return {}; }
  }

  // Any CSS colour as the #rrggbb that a colour field needs; how see-through it is gets lost.
  function toHex(css) {
    const ctx = document.createElement("canvas").getContext("2d");
    ctx.fillStyle = css;
    const v = ctx.fillStyle;
    return v.startsWith("#") ? v : `#${v.match(/[\d.]+/g).slice(0, 3).map((n) => Math.round(n).toString(16).padStart(2, "0")).join("")}`;
  }

  function closeEditor() {
    applyCustomThemeVars(savedTheme());  // what was tried and not saved goes away
    document.getElementById("nocp-theme-backdrop")?.remove();
  }

  function openThemeEditor() {
    if (document.body.classList.contains("nocp-readonly")) return;
    closeEditor();
    const bd = document.createElement("div");
    bd.id = "nocp-theme-backdrop";
    bd.className = "nocp-backdrop open";
    bd.innerHTML = `
      <div class="nocp-modal" style="width:min(700px,95vw)">
        <div class="nocp-head">
          <strong>🎨 ${esc(t("themeEditorTitle", "Custom Theme Color Editor"))}</strong>
          <button type="button" class="btn xs" id="nocp-theme-close">✕</button>
        </div>
        <div class="nocp-body">
          <div class="nocp-row">
            <span class="hint">${esc(t("themePresetsLabel", "Presets:"))}</span>
            <button type="button" class="btn xs" data-preset="midnightCyber">${esc(t("presetMidnight", "Midnight Cyber"))}</button>
            <button type="button" class="btn xs" data-preset="matrixEmerald">${esc(t("presetMatrix", "Matrix Emerald"))}</button>
            <button type="button" class="btn xs" data-preset="amberNoc">${esc(t("presetAmber", "Amber NOC"))}</button>
            <button type="button" class="btn xs" data-preset="highContrast">${esc(t("presetContrast", "High Contrast"))}</button>
          </div>
          <div class="nocp-grid" id="nocp-theme-grid"></div>
          <div class="nocp-row" style="margin-top:14px;justify-content:flex-end">
            <button type="button" class="btn xs" id="nocp-theme-reset">${esc(t("resetDefault", "Reset to Default"))}</button>
            <button type="button" class="btn xs" id="nocp-theme-export">${esc(t("exportJsonBtn", "Export JSON"))}</button>
            <button type="button" class="btn primary xs" id="nocp-theme-save">${esc(t("saveThemeBtn", "Save Custom Theme"))}</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(bd);
    const q = (sel) => bd.querySelector(sel);
    const chosen = savedTheme();  // only what the user has set; the rest follows the theme
    const shown = () => {
      const cs = getComputedStyle(document.documentElement);
      return Object.fromEntries(THEME_VARS.map(({ key }) => [key, toHex(cs.getPropertyValue(key).trim())]));
    };

    const renderInputs = () => {
      const now = shown();
      q("#nocp-theme-grid").innerHTML = THEME_VARS.map((v) => `
        <div class="nocp-card" style="margin:0;display:flex;align-items:center;justify-content:space-between;gap:8px">
          <span style="font-size:12px">${esc(t(v.labelKey, v.fallback))}</span>
          <input type="color" data-var="${esc(v.key)}" value="${esc(now[v.key])}" aria-label="${esc(t(v.labelKey, v.fallback))}" style="width:42px;height:26px;border:none;background:none;cursor:pointer" />
        </div>
      `).join("");
      bd.querySelectorAll("input[type='color']").forEach((inp) => {
        inp.oninput = () => {
          chosen[inp.dataset.var] = inp.value;
          applyCustomThemeVars(chosen);
        };
      });
    };
    renderInputs();

    bd.querySelectorAll("[data-preset]").forEach((btn) => {
      btn.onclick = () => {
        Object.assign(chosen, THEME_PRESETS[btn.dataset.preset]);
        applyCustomThemeVars(chosen);
        renderInputs();
      };
    });
    bd.addEventListener("click", (e) => { if (e.target === bd) closeEditor(); });
    q("#nocp-theme-close").onclick = closeEditor;
    q("#nocp-theme-reset").onclick = () => { localStorage.removeItem(THEME_STORAGE_KEY); closeEditor(); };
    q("#nocp-theme-save").onclick = () => { localStorage.setItem(THEME_STORAGE_KEY, JSON.stringify(chosen)); closeEditor(); };
    q("#nocp-theme-export").onclick = () => saveFile("lannoc-theme.json", new Blob([JSON.stringify(shown(), null, 2)], { type: "application/json" }));
  }
  escapeCloses("nocp-theme-backdrop", closeEditor);

  function drawButton() {
    const btn = document.getElementById("btn-open-theme-editor");
    if (!btn) return;
    btn.textContent = `🎨 ${t("customColorEditorBtn", "Custom Color Editor")}`;
    btn.onclick = openThemeEditor;
  }

  window.addEventListener("DOMContentLoaded", () => { applyCustomThemeVars(savedTheme()); drawButton(); });
  window.addEventListener("lanmap:langchange", drawButton);

  window.LanMapThemeEditor = { open: openThemeEditor };
})();

/* Z9 Control Center — Command palette (Ctrl+K or /): goes to a device, a page, a group of settings or a tool. */
(() => {
  "use strict";

  const { t, esc, nodeIp, moreRows, escapeCloses } = window.LanMapCore;
  const MAX_DEVICES = 20;
  let cmdSelIdx = 0;

  const palette = () => document.getElementById("nocp-cmd-backdrop");
  const closePalette = () => palette()?.remove();
  const kbd = (key) => `<kbd style="padding:1px 5px;border:1px solid var(--border);border-radius:4px;background:var(--panel-2)">${key}</kbd>`;

  function openCommandPalette() {
    closePalette();
    const bd = document.createElement("div");
    bd.id = "nocp-cmd-backdrop";
    bd.className = "nocp-backdrop open";
    bd.innerHTML = `
      <div class="nocp-modal nocp-cmd-modal">
        <div class="nocp-head">
          <strong>⌘ ${esc(t("cmdPaletteTitle", "Command Palette"))}</strong>
          <button type="button" class="btn xs" id="nocp-cmd-close">✕</button>
        </div>
        <div style="padding:10px 14px;border-bottom:1px solid var(--border)">
          <input type="text" id="nocp-cmd-input" style="width:100%" placeholder="${esc(t("cmdPalettePh", "Search devices (IP, MAC, name), tabs, or NOC actions..."))}" />
        </div>
        <div class="nocp-body" id="nocp-cmd-list" style="padding:8px 14px"></div>
        <div style="padding:7px 14px;border-top:1px solid var(--border);display:flex;gap:12px;flex-wrap:wrap;align-items:center;font-size:11px;color:var(--muted)">
          <span>${kbd("Ctrl+K")} / ${kbd("⌘K")} / ${kbd("/")}</span><span>${kbd("↑↓")}</span><span>${kbd("Enter")}</span><span>${kbd("Esc")}</span>
        </div>
      </div>
    `;
    document.body.appendChild(bd);
    bd.addEventListener("click", (e) => { if (e.target === bd) closePalette(); });
    bd.querySelector("#nocp-cmd-close").onclick = closePalette;
    const inp = bd.querySelector("#nocp-cmd-input");
    cmdSelIdx = 0;
    renderCmdList("");
    inp.focus();
    inp.oninput = () => { cmdSelIdx = 0; renderCmdList(inp.value); };
    inp.onkeydown = (e) => {
      const items = [...bd.querySelectorAll(".nocp-cmd-item")];
      const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (step) {
        e.preventDefault();
        cmdSelIdx = Math.max(0, Math.min(items.length - 1, cmdSelIdx + step));
        items.forEach((el, i) => el.classList.toggle("sel", i === cmdSelIdx));
        items[cmdSelIdx]?.scrollIntoView({ block: "nearest" });
      } else if (e.key === "Enter" && items[cmdSelIdx]) { e.preventDefault(); items[cmdSelIdx].click(); }
    };
  }
  escapeCloses("nocp-cmd-backdrop", closePalette);

  // The pages as they stand in the page's own row of tabs: translated, and without the ones that are switched off.
  const pages = () => [...document.querySelectorAll(".tab-btn[id^='tab-']")].filter((el) => getComputedStyle(el).display !== "none")
    .map((el) => ({ label: el.textContent.trim(), sub: t("v27CmdTab", "Tab"), run: () => el.click() }));

  const settingsGroups = () => [
    ["🎨", "v26CatAppearance", "Appearance & Map", "appearance"],
    ["📡", "v26CatDiscovery", "Discovery & Networks", "discovery"],
    ["🌐", "v26CatNetwork", "Hardware", "network"],
    ["🛡️", "v34CatDns", "DNS & Ad-Blocking", "dns"],
    ["📊", "v34CatTelemetry", "Telemetry & Metrics", "telemetry"],
    ["🖥️", "v26CatServers", "Servers, NAS & Homelab", "servers"],
    ["☁️", "v33CatCloud", "Cloud & Hybrid", "cloud"],
    ["🏢", "v33CatRmm", "MSP & RMM", "rmm"],
    ["🤖", "v33CatAutomation", "Automation & Power", "automation"],
    ["🏠", "v26CatSmarthome", "Smart Home & IoT", "smarthome"],
    ["🔔", "v26CatBackups", "Alerts, Backups & Reports", "backups"],
    ["🔐", "v26CatSecurity", "Security & API", "security"],
    ["🏢", "v34CatBusiness", "Business Mode (PostgreSQL)", "business"],
    ["ℹ️", "v33CatAbout", "About & Updates", "about"],
  ].map(([icon, key, fb, cat]) => ({ label: `${icon} ${t(key, fb)}`, sub: t("v27CmdSettings", "Settings"), run: () => window._openSettingsCategory?.(cat) }));

  const actions = () => [
    ["🕰️", "v42TimeTravel", "Topology Time-Travel", () => window.LanMapTimeTravel.open()],
    ["📡", "v42PathTracer", "Visual Path & Hop Tracer", () => window.LanMapPathTrace.open()],
    ["📶", "v42WifiHeat", "Toggle Wi-Fi Heatmap", () => window.LanMapWifiRings.toggle()],
    ["🆕", "v42InboxTitle", "Discovered Devices Inbox", () => window.LanMapInbox.open()],
    ["📺", "v42Wallboard", "NOC Wallboard TV Mode", () => window.LanMapWallboard.toggle()],
    ["🔍", "nocTabPortsLatency", "Deep Port Scan (1-65535) & Latency", () => window.LanMapNocSuite.open("ports")],
    ["🛡", "nocTabRogue", "Rogue MAC Watchdog", () => window.LanMapNocSuite.open("rogue")],
    ["🔕", "nocTabMaint", "Maintenance Windows & Uptime", () => window.LanMapNocSuite.open("maint")],
    ["🔋", "nocTabInfra", "UPS / Proxmox / Config Backups", () => window.LanMapNocSuite.open("infra")],
    ["🔌", "nocTabVendors", "Vendor & IoT APIs (TP-Link, ZTE, Netgear, Linksys, FortiGate, Huawei, HomeKit)", () => window.LanMapNocSuite.open("vendors")],
    ["📜", "nocTabSyslog", "Syslog & SNMP Traps", () => window.LanMapNocSuite.open("syslog")],
    ["🧭", "nocTabDiagPlus", "Path Tracer, DHCP/DNS & Firmware EOL", () => window.LanMapNocSuite.open("diagplus")],
    ["📺", "nocTabViews", "Saved Views, Kiosk & Guest Links", () => window.LanMapNocSuite.open("views")],
    ["🎨", "themeEditorTitle", "Custom Theme Color Editor", () => window.LanMapThemeEditor.open()],
  ].map(([icon, key, fb, run]) => ({ label: `${icon} ${t(key, fb)}`, sub: t("actionLabel", "Action"), run }));

  const devices = (words) => (window.LanMapApp?.getData?.()?.nodes || [])
    .filter((n) => !words || `${n.label || ""} ${nodeIp(n)} ${n.mac || ""} ${n.room || ""} ${n.vlan || ""}`.toLowerCase().includes(words));

  function deviceRow(n) {
    const up = window.LanMapApp.getNodeOnlineState(n);
    return {
      label: `${n.label || n.id} (${nodeIp(n) || n.mac || n.category || ""})`,
      sub: `${up === true ? "🟢" : up === false ? "🔴" : "⚪"} ${n.room || n.category || ""}`,
      run: () => window.LanMapJump.toDevice(n.id),
    };
  }

  function renderCmdList(typed) {
    const listEl = document.getElementById("nocp-cmd-list");
    if (!listEl) return;
    const words = String(typed || "").trim().toLowerCase();
    const found = devices(words);
    const matched = [
      ...[...pages(), ...settingsGroups(), ...actions()].filter((a) => !words || `${a.label} ${a.sub}`.toLowerCase().includes(words)),
      ...found.slice(0, MAX_DEVICES).map(deviceRow),
    ];
    listEl.innerHTML = matched.length
      ? matched.map((m, idx) => `<div class="nocp-cmd-item ${idx === cmdSelIdx ? "sel" : ""}" data-idx="${idx}"><span>${esc(m.label)}</span><span class="hint">${esc(m.sub)}</span></div>`).join("") + moreRows(found.length, MAX_DEVICES)
      : `<div class="hint" style="padding:12px">${esc(t("noMatchesFound", "No matching devices or actions"))}</div>`;
    listEl.querySelectorAll(".nocp-cmd-item").forEach((el) => {
      el.onclick = () => { closePalette(); matched[Number(el.dataset.idx)].run(); };
    });
  }

  document.addEventListener("keydown", (e) => {
    const typing = e.target?.closest?.("input, textarea, select") || e.target?.isContentEditable;
    const ctrlK = (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k";
    if (!ctrlK && (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || typing)) return;
    e.preventDefault();
    openCommandPalette();
  });

  window.LanMapCommandPalette = { open: openCommandPalette };
})();

/* Z9 Control Center — The window Operations Suite: its tabs and styles. What a tab shows is in the files of the features: each
   adds a box with addBox and draws only that box, so a slow answer never lands on the tab that was opened meanwhile. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, authHeaders, nodeIp, fetchOk, escapeCloses } = window.LanMapCore;
  const TABS = [
    ["ports", "search", "nocTabPortsLatency", "Deep Scan & Latency"],
    ["rogue", "shield", "nocTabRogue", "Rogue MAC Watchdog"],
    ["maint", "bell", "nocTabMaint", "Maintenance & Uptime"],
    ["infra", "plug", "nocTabInfra", "UPS / Proxmox / Configs"],
    ["vendors", "cpu", "nocTabVendorsShort", "Vendor & IoT APIs"],
    ["syslog", "fileText", "nocTabSyslog", "Syslog & Traps"],
    ["diagplus", "activity", "nocTabDiagPlusShort", "Tracer / DHCP / FW"],
    ["views", "monitor", "nocTabViews", "Views / Kiosk / Guest"],
  ];
  const boxes = {};

  function ensureStyles() {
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
  ensureStyles();

  const closeSuite = () => document.getElementById("nocp-suite-backdrop")?.remove();

  function openNocSuite(tab = "ports") {
    closeSuite();
    const bd = document.createElement("div");
    bd.id = "nocp-suite-backdrop";
    bd.className = "nocp-backdrop open";
    bd.innerHTML = `
      <div class="nocp-modal">
        <div class="nocp-head">
          <strong style="display:inline-flex;align-items:center;gap:6px">${ico("wrench", 16)} ${esc(t("nocSuiteTitle", "Z9 Control Center Operations Suite"))}</strong>
          <button type="button" class="btn xs" id="nocp-suite-close">✕</button>
        </div>
        <div class="nocp-tabs" id="nocp-suite-tabs">
          ${TABS.map(([id, icon, key, fb]) => `<button type="button" class="nocp-tab" data-tab="${id}">${ico(icon, 13)} ${esc(t(key, fb))}</button>`).join("")}
        </div>
        <div class="nocp-body" id="nocp-suite-body"></div>
      </div>
    `;
    document.body.appendChild(bd);
    bd.addEventListener("click", (e) => { if (e.target === bd) closeSuite(); });
    bd.querySelector("#nocp-suite-close").onclick = closeSuite;
    bd.querySelectorAll(".nocp-tab").forEach((b) => { b.onclick = () => renderNocTab(b.dataset.tab); });
    renderNocTab(tab);
  }
  escapeCloses("nocp-suite-backdrop", closeSuite);

  function renderNocTab(tab) {
    document.querySelectorAll("#nocp-suite-tabs .nocp-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    const body = document.getElementById("nocp-suite-body");
    body.innerHTML = "";
    for (const { draw } of boxes[tab] || []) {
      const box = document.createElement("div");
      box.className = "nocp-card";
      body.appendChild(box);
      draw(box);
    }
  }

  // Adds a box to a tab. draw(box) fills it each time the tab is opened, and may be called again by the box itself.
  function addBox(tab, order, draw) {
    (boxes[tab] ||= []).push({ order, draw });
    boxes[tab].sort((a, b) => a.order - b.order);
  }

  // The title of a box, and what it is for.
  const boxHead = (icon, title, hint) => `
    <div style="font-weight:700;margin-bottom:4px;display:inline-flex;align-items:center;gap:6px">${ico(icon, 14)} ${esc(title)}</div>
    ${hint ? `<div class="hint" style="margin-bottom:8px;font-size:11.5px">${esc(hint)}</div>` : ""}`;

  const redText = (text) => `<span style="color:var(--red)">${esc(trMsg(text))}</span>`;
  const loadingText = () => `<span class="hint">${esc(t("loadingWord", "Loading..."))}</span>`;

  const get = (path) => fetchOk(path, { headers: authHeaders() });
  const post = (path, body) => fetchOk(path, { method: "POST", headers: authHeaders(), body: JSON.stringify(body || {}) });

  // Shows in out what work() answers as HTML, or why it failed. A button given with it can't be pressed again meanwhile.
  async function fillOut(out, work, btn) {
    out.innerHTML = loadingText();
    if (btn) btn.disabled = true;
    try { out.innerHTML = (await work()) || ""; } catch (e) { out.innerHTML = redText(e.message); }
    if (btn) btn.disabled = false;
  }

  const allNodes = () => window.LanMapApp?.getData?.()?.nodes || [];
  const nodeOptions = () => allNodes().map((n) => [n, nodeIp(n)]).filter(([, ip]) => ip)
    .map(([n, ip]) => `<option value="${esc(ip)}" data-nid="${esc(n.id)}">${esc(n.label || n.id)} (${esc(ip)})</option>`).join("");

  window.LanMapNocSuite = { open: openNocSuite, close: closeSuite, addBox, boxHead, redText, loadingText, get, post, fillOut, allNodes, nodeOptions };

  window.LanMapHelp.registerTopic("nocsuite", "v90HelpTNocSuite", "Operations Suite", [["v59HelpNocSuite1", "Deep Scan & Latency: Run full 1–65,535 TCP port scans on a device (or all online devices), inspect latency/jitter sparklines, and poll SNMP IF-MIB bandwidth counters."], ["v59HelpNocSuite2", "Rogue MAC, Maintenance & Uptime: Acknowledge or quarantine unknown MACs, schedule alert mute windows, and view 7d/30d uptime percentages."], ["v59HelpNocSuite3", "UPS/Proxmox/Configs, Syslog & Views: Probe UPS units (with explicit APC safety confirmation), pull Proxmox/config diffs, capture Syslog/SNMP traps, and manage Kiosk/Guest links or Custom UI String Overrides."]]);
})();

/* Z9 Control Center — Deep port scan: all 65,535 TCP ports of one device, or of every online device one after the other. */
(() => {
  "use strict";

  const { t, esc, trMsg, nodeIp, fmtNum } = window.LanMapCore;
  const { addBox, boxHead, redText, get, post, allNodes, nodeOptions } = window.LanMapNocSuite;
  const PATH = "/api/noc/deep-ports";
  const ALL_PORTS = 65535;
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));

  // The running or the last scan. It goes on when the window is closed, and shows again when it is opened.
  let scan = null;

  const statusWord = (status) => ({
    running: t("runningWord", "Running"), done: t("v90SvcExited", "Finished"), cancelled: t("v64CmdStCancelled", "cancelled"),
  }[status] || t("loadingWord", "Loading..."));

  const portBadges = (ports) => (ports || []).map((p) => `<span class="badge ok" style="margin:2px">${esc(p.port)}${p.service ? ` (${esc(p.service)})` : ""}</span>`).join("");

  function progressHtml() {
    const { targets, at, job } = scan;
    const pct = Math.max(0, Math.min(100, Number(job.percent || 0)));
    const many = targets.length > 1;
    const overall = Math.min(100, Math.round(((at + pct / 100) / targets.length) * 100));
    return `
      ${many ? `
        <div class="nocp-row" style="margin-bottom:4px;font-size:11.5px"><span><strong>${esc(t("allDevicesOpt", "All Devices (Online)"))}</strong> — ${at + 1} / ${targets.length} (${overall}%)</span></div>
        <div class="nocp-prog" style="margin-bottom:8px;height:7px"><div style="width:${overall}%"></div></div>` : ""}
      <div class="nocp-row"><span><strong>${esc(many ? `${targets[at].label} (${targets[at].ip})` : targets[at].ip)}</strong> · ${esc(statusWord(job.status))} — ${fmtNum(job.scanned || 0)} / ${fmtNum(ALL_PORTS)} (${pct}%)</span><span class="hint">${((job.durationMs || 0) / 1000).toFixed(1)}s</span></div>
      <div class="nocp-prog" style="height:8px"><div style="width:${pct || 2}%"></div></div>
      <div style="margin-top:4px">${portBadges(job.openPorts) || (scan.running ? `<span class="hint">${esc(t("noOpenPortsYet", "No open ports found yet..."))}</span>` : "—")}</div>`;
  }

  const resultsHtml = () => `
    <table class="nocp-table" style="margin-top:6px"><thead><tr><th>${esc(t("colDevice", "Device"))}</th><th>IP</th><th>${esc(t("openPortsCol", "Open Ports"))}</th></tr></thead><tbody>${
      scan.results.map((r) => `<tr><td>${esc(r.label)}</td><td>${esc(r.ip)}</td><td>${r.error ? redText(r.error) : `${portBadges(r.openPorts) || "—"}${r.status === "cancelled" ? ` <span class="hint">${esc(statusWord(r.status))}</span>` : ""}`}</td></tr>`).join("")
    }</tbody></table>`;

  function show() {
    const out = document.getElementById("nocp-ps-status");
    if (!out || !scan) return;
    const failed = scan.targets.length === 1 && scan.results[0]?.error;
    out.innerHTML = failed ? redText(failed) : scan.running || scan.targets.length === 1 ? progressHtml() : resultsHtml();
    document.getElementById("nocp-ps-start").disabled = scan.running;
    const cancel = document.getElementById("nocp-ps-cancel");
    cancel.style.display = scan.running ? "" : "none";
    cancel.disabled = scan.stopped;
  }

  // One device: asks every second how far it is. A question that is lost on the way is asked again.
  async function scanOne(ip) {
    scan.job = {};
    show();
    scan.job = await post(PATH, { ip, profile: scan.profile });
    let lost = 0;
    while (scan.job.status === "running") {
      show();
      if (scan.stopped) {
        await post(PATH, { action: "cancel", jobId: scan.job.jobId });
        return { ...scan.job, status: "cancelled" };
      }
      await wait(1000);
      try {
        scan.job = await get(`${PATH}?jobId=${encodeURIComponent(scan.job.jobId)}`);
        lost = 0;
      } catch (e) {
        if (e.status || ++lost > 4) throw e;
      }
    }
    if (scan.job.status === "error") throw new Error(trMsg(scan.job.error || t("errorWord", "Error")));
    return scan.job;
  }

  async function startScan(targets, profile) {
    scan = { targets, profile, at: 0, job: {}, results: [], running: true, stopped: false };
    for (const [i, target] of targets.entries()) {
      if (scan.stopped) break;
      scan.at = i;
      let res;
      try { res = await scanOne(target.ip); } catch (e) { res = { error: e.message }; }
      scan.job = { ...scan.job, status: res.status };
      scan.results.push({ ...target, ...res, ip: target.ip });
    }
    scan.running = false;
    show();
  }

  function draw(box) {
    box.innerHTML = `
      ${boxHead("search", t("deepPortScannerTitle", "Deep / Slow TCP Port Scanner (All 1–65,535 Ports)"), t("deepPortScannerDesc", "Scan all 65,535 TCP ports on a single host or sequentially across all online devices to uncover hidden services and non-standard ports."))}
      <div class="nocp-row">
        <select id="nocp-ps-node"><option value="">${esc(t("selectDeviceOpt", "-- Select device --"))}</option><option value="__all__">${esc(t("allDevicesOpt", "All Devices (Online)"))}</option>${nodeOptions()}</select>
        <input type="text" id="nocp-ps-ip" placeholder="192.168.0.1" style="width:140px" />
        <select id="nocp-ps-profile">
          <option value="deep">${esc(t("deepScanFast", "Deep Scan (All 65,535 ports — Fast)"))}</option>
          <option value="slow">${esc(t("slowScanStealth", "Slow / Throttled Scan (All 65,535 ports — Gentle)"))}</option>
        </select>
        <button type="button" class="btn primary xs" id="nocp-ps-start">${esc(t("startDeepScan", "Start Full Scan"))}</button>
        <button type="button" class="btn xs" id="nocp-ps-cancel" style="display:none">${esc(t("cancelBtn", "Cancel"))}</button>
      </div>
      <div id="nocp-ps-status"></div>
    `;
    const q = (sel) => box.querySelector(sel);
    const sel = q("#nocp-ps-node"), ipInp = q("#nocp-ps-ip");
    sel.onchange = () => {
      const all = sel.value === "__all__";
      ipInp.disabled = all;
      ipInp.placeholder = all ? t("allDevicesOpt", "All Devices (Online)") : "192.168.0.1";
      if (all) ipInp.value = "";
      else if (sel.value) ipInp.value = sel.value;
    };
    const hint = (text) => { q("#nocp-ps-status").innerHTML = `<span class="hint">${esc(text)}</span>`; };
    q("#nocp-ps-start").onclick = () => {
      const ip = ipInp.value.trim();
      const targets = sel.value === "__all__"
        ? allNodes().filter((n) => nodeIp(n) && window.LanMapApp.getNodeOnlineState(n) !== false).map((n) => ({ label: n.label || n.id, ip: nodeIp(n) }))
        : ip ? [{ label: ip, ip }] : null;
      if (!targets) hint(t("selectDeviceOpt", "-- Select device --"));
      else if (!targets.length) hint(t("noOnlineDevices", "No online devices with IP addresses found."));
      else startScan(targets, q("#nocp-ps-profile").value);
    };
    q("#nocp-ps-cancel").onclick = () => { scan.stopped = true; show(); };
    show();
  }

  addBox("ports", 10, draw);
})();

/* Z9 Control Center — Latency, jitter and lost pings of each device, from the scans that run by themselves. */
(() => {
  "use strict";

  const { t, esc, nodeIp, moreRows } = window.LanMapCore;
  const { addBox, boxHead, get, fillOut, allNodes } = window.LanMapNocSuite;
  const PATH = "/api/noc/latency";
  const MAX_ROWS = 30;

  // The line of the answer times. A lost ping leaves a gap in it and a red mark at the bottom.
  function buildSparklineSvg(points) {
    const nums = points.filter((v) => v !== null);
    if (!nums.length) return `<span class="hint">${esc(t("noSamplesYet", "No samples yet"))}</span>`;
    const w = 180, h = 36, pad = 3;
    const min = Math.min(...nums), span = Math.max(0.5, Math.max(...nums) - min);
    const x = (i) => (pad + (i / Math.max(1, points.length - 1)) * (w - pad * 2)).toFixed(1);
    const y = (v) => (h - pad - ((v - min) / span) * (h - pad * 2)).toFixed(1);
    const lines = [[]];
    points.forEach((v, i) => (v === null ? lines.push([]) : lines[lines.length - 1].push(`${x(i)},${y(v)}`)));
    const drawn = lines.filter((l) => l.length).map((l) => (l.length > 1
      ? `<polyline fill="none" stroke="var(--accent)" stroke-width="1.8" points="${l.join(" ")}" />`
      : `<circle cx="${l[0].split(",")[0]}" cy="${l[0].split(",")[1]}" r="1.6" fill="var(--accent)" />`));
    const lost = points.map((v, i) => (v === null ? `<line x1="${x(i)}" x2="${x(i)}" y1="${h - 9}" y2="${h}" stroke="var(--red)" stroke-width="2" />` : ""));
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" style="vertical-align:middle">${drawn.join("")}${lost.join("")}</svg>`;
  }

  function tableHtml(sums) {
    const names = Object.fromEntries(allNodes().map((n) => [nodeIp(n), n.label || n.id]));
    const rows = Object.entries(sums);
    if (!rows.length) return `<span class="hint">${esc(t("noLatencyHistory", "Latency history will appear after live scans run."))}</span>`;
    return `<table class="nocp-table"><thead><tr><th>${esc(t("colDevice", "Device"))}</th><th>IP</th><th>${esc(t("colSparkline", "Sparkline"))}</th><th>${esc(t("colAvgJitterLoss", "Avg / Jitter / Loss"))}</th></tr></thead><tbody>${
      rows.slice(0, MAX_ROWS).map(([ip, s]) => `<tr><td>${esc(names[ip] || ip)}</td><td>${esc(ip)}</td><td>${buildSparklineSvg(s.points || [])}</td><td>${s.avgMs ?? "—"} ms / ${s.jitterMs ?? "—"} ms / ${s.lossPct ?? "—"}%</td></tr>`).join("")
    }</tbody></table>${moreRows(rows.length, MAX_ROWS)}`;
  }

  function draw(box) {
    box.innerHTML = `
      ${boxHead("activity", t("latencySparklinesTitle", "Latency, Jitter & Packet-Loss Sparklines"), t("latencySparklinesDesc", "Rolling ping RTT, jitter, and packet-loss trends recorded automatically from background LAN scans."))}
      <div id="nocp-lat-list"></div>
    `;
    fillOut(box.querySelector("#nocp-lat-list"), async () => tableHtml((await get(PATH)).summaries || {}));
  }

  addBox("ports", 20, draw);
})();

/* Z9 Control Center — The interfaces of a switch or router over SNMP: speed, traffic and errors. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { addBox, boxHead, post, fillOut } = window.LanMapNocSuite;

  const tableHtml = (interfaces) => `<table class="nocp-table"><thead><tr><th>IF</th><th>${esc(t("colSpeed", "Speed"))}</th><th>RX / TX Mbps</th><th>${esc(t("colUtil", "Util %"))}</th><th>${esc(t("colErrors", "Errors"))}</th></tr></thead><tbody>${
    interfaces.map((f) => `<tr><td>${esc(f.name)}</td><td>${esc(f.speedMbps ?? "—")}</td><td>${esc(f.rxMbps ?? "—")} / ${esc(f.txMbps ?? "—")}</td><td>${f.utilPct != null ? `${esc(f.utilPct)}%` : "—"}</td><td>${esc(f.inErrors)}/${esc(f.outErrors)}</td></tr>`).join("")
  }</tbody></table>`;

  function draw(box) {
    box.innerHTML = `
      ${boxHead("network", t("snmpBwTitle", "SNMP Interface Bandwidth & Error Counters"), t("snmpBwDesc", "Poll IF-MIB counters on SNMP-enabled switches or routers. Poll twice to calculate live RX/TX Mbps throughput and interface errors."))}
      <div class="nocp-row">
        <input type="text" id="nocp-bw-ip" placeholder="${esc(t("switchIpPh", "Switch / Router IP"))}" style="width:150px" />
        <input type="text" id="nocp-bw-comm" value="public" placeholder="public" style="width:110px" />
        <button type="button" class="btn xs" id="nocp-bw-run">${esc(t("pollSnmpBw", "Poll Interfaces"))}</button>
      </div>
      <div id="nocp-bw-out"></div>
    `;
    const q = (sel) => box.querySelector(sel);
    q("#nocp-bw-run").onclick = () => fillOut(q("#nocp-bw-out"), async () => tableHtml((await post("/api/noc/snmp-bandwidth", {
      ip: q("#nocp-bw-ip").value.trim(), community: q("#nocp-bw-comm").value.trim() || "public",
    })).interfaces || []), q("#nocp-bw-run"));
  }

  addBox("ports", 30, draw);
})();

/* Z9 Control Center — Rogue MAC watchdog: devices that Z9 has not seen before, and two devices on one IP address. */
(() => {
  "use strict";

  const { t, esc, press } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post } = window.LanMapNocSuite;
  const PATH = "/api/noc/rogue";

  function alertRow(a, quarantined) {
    const held = quarantined.has(a.mac);
    return `<tr>
      <td><span class="badge ${a.acked ? "" : "warn"}">${esc(a.type === "mac_conflict" ? t("macConflictType", "IP/MAC Conflict") : t("newMacType", "New MAC"))}</span></td>
      <td><code>${esc(a.mac)}</code></td><td>${esc(a.ip)}</td><td>${esc(a.name)}</td>
      <td>
        <button type="button" class="btn xs nocp-r-act" data-mac="${esc(a.mac)}" data-act="ack" ${a.acked && !held ? "disabled" : ""}>${esc(t("ackBtn", "Ack"))}</button>
        <button type="button" class="btn xs nocp-r-act" data-mac="${esc(a.mac)}" data-act="quarantine" ${held ? "disabled" : ""}>${esc(t("quarantineBtn", "Quarantine"))}</button>
      </td>
    </tr>`;
  }

  async function draw(box) {
    const title = boxHead("shield", t("nocTabRogue", "Rogue MAC Watchdog"));
    if (!box.innerHTML) box.innerHTML = title + `<div>${loadingText()}</div>`;
    let d;
    try { d = await get(PATH); } catch (e) { box.innerHTML = title + `<div>${redText(e.message)}</div>`; return; }
    const alerts = d.alerts || [];
    const quarantined = new Set((d.known || []).filter((k) => k.quarantined).map((k) => k.mac));
    box.innerHTML = `
      ${title}
      <div class="nocp-row" style="justify-content:space-between">
        <div><strong>${esc(t("rogueSummary", "Known MACs: {known} · Unacknowledged: {unacked} · Quarantined: {quar}", { known: d.knownCount || 0, unacked: d.unackedCount || 0, quar: d.quarantinedCount || 0 }))}</strong></div>
        <button type="button" class="btn xs" id="nocp-rogue-ackall" ${d.unackedCount ? "" : "disabled"}>${esc(t("ackAllBtn", "Acknowledge All"))}</button>
      </div>
      ${alerts.length ? `<table class="nocp-table"><thead><tr><th>${esc(t("colType", "Type"))}</th><th>MAC</th><th>IP</th><th>${esc(t("colDevice", "Device"))}</th><th>${esc(t("colActions", "Actions"))}</th></tr></thead><tbody>${alerts.map((a) => alertRow(a, quarantined)).join("")}</tbody></table>`
        : `<div class="hint">${esc(t("noRogueAlerts", "No rogue MAC or IP-MAC conflict alerts."))}</div>`}
    `;
    const act = async (body) => { await post(PATH, body); await draw(box); };
    press(box.querySelector("#nocp-rogue-ackall"), () => act({ action: "ack_all" }));
    box.querySelectorAll(".nocp-r-act:not([disabled])").forEach((b) => press(b, () => act({ mac: b.dataset.mac, action: b.dataset.act })));
  }

  addBox("rogue", 10, draw);
})();

/* Z9 Control Center — Maintenance windows: when the alerts of a device or of all devices are muted. The same windows as in the RMM calendar. */
(() => {
  "use strict";

  const { t, esc, press, askDelete } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post } = window.LanMapNocSuite;
  const PATH = "/api/v56/maintenance-windows";

  function scopeText(w) {
    if (w.scope_type === "device") return w.scope_id;
    if (w.scope_type === "all") return t("v259ScopeAll", "All Endpoints");
    const lbl = { customer: t("v259ScopeCust", "Customer"), site: t("v259ScopeSite", "Site"), group: t("v259ScopeGroup", "Asset Group"), agent: t("v259ScopeAgent", "Endpoint ID") }[w.scope_type] || w.scope_type;
    return w.scope_id ? `${lbl}: ${w.scope_id}` : lbl;
  }

  function schedText(w) {
    const when = window.LanMapI18n.formatTs;
    if (w.recurrence === "once") return `${when(w.start_iso)} → ${when(w.end_iso)}`;
    const rec = { daily: t("v259RecDaily", "Daily"), weekly: t("v259RecWeekly", "Weekly"), monthly: t("v259RecMonthly", "Monthly") }[w.recurrence] || w.recurrence;
    const zone = w.time_zone === "local" ? t("v259LocalTime", "local time") : "UTC";
    return `${rec} @ ${w.start_time} ${zone} (${t("v83MinutesShort", "{n} min", { n: Number(w.duration_min) })})`;
  }

  const minutes = (hhmm) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5));

  // A Date as the value of a datetime-local field: the clock of this computer.
  const localValue = (d) => new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

  function draw(box) {
    box.innerHTML = `
      ${boxHead("bell", t("maintWindowsTitle", "Maintenance Windows / Mute Schedules"), t("maintWindowsDesc", "Suppress offline and alert notifications for specific hosts, CIDRs, or all devices during planned reboots or maintenance."))}
      <div class="nocp-row">
        <input type="text" id="nocp-mw-name" maxlength="96" required placeholder="${esc(t("maintNamePh", "Window name (e.g. Nightly Reboot)"))}" />
        <input type="text" id="nocp-mw-target" placeholder="${esc(t("maintTargetPh", "All / IP / CIDR"))}" style="width:130px" />
        <select id="nocp-mw-mode">
          <option value="daily">${esc(t("v259RecDaily", "Daily"))}</option>
          <option value="once">${esc(t("v259RecOnce", "One-off"))}</option>
        </select>
        <input type="time" id="nocp-mw-start" required />
        <input type="time" id="nocp-mw-end" required />
        <button type="button" class="btn primary xs" id="nocp-mw-add">${esc(t("addBtn", "Add"))}</button>
      </div>
      <div id="nocp-mw-list">${loadingText()}</div>
    `;
    const q = (sel) => box.querySelector(sel);
    const mode = q("#nocp-mw-mode"), start = q("#nocp-mw-start"), end = q("#nocp-mw-end");
    mode.onchange = () => {
      const once = mode.value === "once";
      start.type = end.type = once ? "datetime-local" : "time";
      const hour = new Date(Math.ceil(Date.now() / 3600000) * 3600000);
      start.value = once ? localValue(hour) : "02:00";
      end.value = once ? localValue(new Date(hour.getTime() + 3600000)) : "02:30";
    };
    mode.onchange();

    const drawList = (windows) => {
      const el = q("#nocp-mw-list");
      el.innerHTML = windows.length ? `<table class="nocp-table"><tbody>${
        windows.map((w, i) => `<tr><td>${esc(w.name)}</td><td><code>${esc(scopeText(w))}</code></td><td>${esc(schedText(w))}</td><td><button type="button" class="btn xs nocp-mw-del" data-idx="${i}" title="${esc(t("deleteBtn", "Delete"))}">✕</button></td></tr>`).join("")
      }</tbody></table>` : `<span class="hint">${esc(t("noMaintWindows", "No maintenance windows configured."))}</span>`;
      el.querySelectorAll(".nocp-mw-del").forEach((b) => press(b, async () => {
        const w = windows[Number(b.dataset.idx)];
        if (!(await askDelete(w.name))) return;
        await post(`${PATH}/delete`, { id: w.id });
        await load();
      }));
    };
    const load = async () => {
      try { drawList((await get(PATH)).windows || []); } catch (e) { q("#nocp-mw-list").innerHTML = redText(e.message); }
    };
    load();

    press(q("#nocp-mw-add"), async () => {
      if (![q("#nocp-mw-name"), start, end].every((f) => f.reportValidity())) return;
      const target = q("#nocp-mw-target").value.trim();
      const all = !target || target.toLowerCase() === "all";
      const daily = mode.value === "daily";
      await post(`${PATH}/save`, {
        name: q("#nocp-mw-name").value.trim(),
        scope_type: all ? "all" : "device",
        scope_id: all ? "" : target,
        mute_alerts: true,
        show_status_banner: false,
        // Every day by the clock of the server; once at a moment, whatever the clock of the server says.
        ...(daily
          ? { recurrence: "daily", time_zone: "local", start_time: start.value, duration_min: Math.max(5, (minutes(end.value) - minutes(start.value) + 1440) % 1440) }
          : { recurrence: "once", time_zone: "utc", start_iso: new Date(start.value).toISOString(), end_iso: new Date(end.value).toISOString() }),
      });
      q("#nocp-mw-name").value = "";
      await load();
    });
  }

  addBox("maint", 10, draw);
})();

/* Z9 Control Center — How much of the last 7 and 30 days each device answered, and when devices went off or came back. */
(() => {
  "use strict";

  const { t, esc, moreRows } = window.LanMapCore;
  const { addBox, boxHead, get, fillOut } = window.LanMapNocSuite;
  const PATH = "/api/noc/incidents?days=30";
  const MAX_DEVICES = 30;
  const MAX_EVENTS = 40;

  const pct = (v) => (v == null ? "—" : `${v}%`);

  const uptimeHtml = (rows) => (rows.length ? `<table class="nocp-table"><thead><tr><th>${esc(t("colDevice", "Device"))}</th><th>IP</th><th>7d %</th><th>30d %</th></tr></thead><tbody>${
    rows.slice(0, MAX_DEVICES).map((u) => `<tr><td>${esc(u.name)}</td><td>${esc(u.ip)}</td><td>${pct(u.uptime7d)}</td><td>${pct(u.uptime30d)}</td></tr>`).join("")
  }</tbody></table>${moreRows(rows.length, MAX_DEVICES)}` : `<div class="hint">${esc(t("noUptimeData", "Uptime stats build automatically from live scans."))}</div>`);

  const eventsHtml = (rows) => (rows.length ? `<table class="nocp-table"><thead><tr><th>${esc(t("colTime", "Time"))}</th><th>${esc(t("colDevice", "Device"))}</th><th>${esc(t("colStatus", "Status"))}</th></tr></thead><tbody>${
    rows.slice(0, MAX_EVENTS).map((ev) => `<tr><td>${esc(window.LanMapI18n.formatTs(ev.iso))}</td><td>${esc(ev.name)} (${esc(ev.ip)})</td><td><span class="badge ${ev.status === "up" ? "ok" : "warn"}">${esc(ev.status === "up" ? t("v61Online", "online") : t("v61Offline", "offline"))}</span></td></tr>`).join("")
  }</tbody></table>${moreRows(rows.length, MAX_EVENTS)}` : `<div class="hint">${esc(t("noIncidentsYet", "No up/down transitions recorded yet."))}</div>`);

  let answer;  // the two boxes are drawn one after the other and show the same answer

  addBox("maint", 20, (box) => {
    answer = get(PATH);
    box.innerHTML = `
      ${boxHead("activity", t("uptimeStatsTitle", "Device Uptime % (7d / 30d)"), t("uptimeStatsDesc", "How much of the last 7 and 30 days each device was reachable. Only time that Z9 has a record of counts, and \"—\" means that there is none yet."))}
      <div class="nocp-out"></div>`;
    fillOut(box.querySelector(".nocp-out"), async () => uptimeHtml((await answer).uptime || []));
  });

  addBox("maint", 30, (box) => {
    box.innerHTML = `
      ${boxHead("clock", t("incidentTimelineTitle", "Incident Timeline"), t("incidentTimelineDesc", "Chronological log of recent device online/offline state changes detected during scans."))}
      <div class="nocp-out"></div>`;
    fillOut(box.querySelector(".nocp-out"), async () => eventsHtml((await answer).events || []));
  });
})();

/* Z9 Control Center — Asks a UPS for its battery, load and run time over NUT, SNMP, apcupsd or the APC protocol. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { addBox, boxHead, post, fillOut } = window.LanMapNocSuite;
  const PORTS = { nut: 3493, snmp: 161, apcupsd: 3551, apc_smart: 3000 };

  function answerHtml(d) {
    const min = d.estMinutes ?? (d.runtimeSec != null ? Math.round(d.runtimeSec / 60) : null);
    const load = d.outputLoadPct ?? d.loadPct;
    return `${[
      ["UPS", [d.model]],
      [t("statusLabel", "Status"), [d.status]],
      [t("batteryLabel", "Battery"), [d.chargePct != null && `${d.chargePct}%`, min != null && t("v83MinutesShort", "{n} min", { n: min })]],
      [t("loadPowerLabel", "Load / Power"), [load != null && `${load}%`, d.realPowerW != null && `${d.realPowerW} W`]],
    ].map(([k, vals]) => [k, vals.filter(Boolean).join(" · ")]).filter(([, v]) => v)
      .map(([k, v]) => `<div class="kv-row"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}<details><summary class="hint">JSON</summary><pre class="nocp-diff">${esc(JSON.stringify(d, null, 2))}</pre></details>`;
  }

  function draw(box) {
    box.innerHTML = `
      ${boxHead("plug", t("upsMonitorTitle", "UPS / Power Monitor (NUT, SNMP, apcupsd, APC Smart Protocol)"), t("upsMonitorDesc", "Query battery charge, runtime, load %, and input voltage from network-attached UPS units over NUT, SNMP, apcupsd, or APC Smart Protocol."))}
      <div class="nocp-disclaimer">⚠️ ${esc(t("apcUpsDisclaimer", "APC Smart Protocol (kirbah/apc-ups) Disclaimer: Be very careful with APC UPS commands as write/EEPROM commands may erase all configuration and render the UPS unusable. Z9 Control Center issues strictly read-only query commands."))}</div>
      <div class="nocp-row">
        <select id="nocp-ups-proto">
          <option value="nut">NUT (TCP 3493)</option>
          <option value="snmp">SNMP (UPS-MIB / APC PowerNet-MIB)</option>
          <option value="apcupsd">apcupsd NIS (TCP 3551)</option>
          <option value="apc_smart">${esc(t("optApcSmart", "APC Smart Protocol (kirbah/apc-ups, Read-Only)"))}</option>
        </select>
        <input type="text" id="nocp-ups-host" placeholder="192.168.0.x" style="width:140px" />
        <input type="number" id="nocp-ups-port" value="3493" style="width:80px" />
        <input type="text" id="nocp-ups-extra" value="ups" placeholder="ups / public" style="width:110px" />
        <button type="button" class="btn primary xs" id="nocp-ups-probe">${esc(t("probeUpsBtn", "Probe UPS"))}</button>
      </div>
      <label id="nocp-apc-confirm-wrap" style="display:none;align-items:center;gap:8px;margin-top:6px;padding:7px 10px;border:1px solid rgba(245,158,11,.55);border-radius:8px;background:rgba(245,158,11,.08);font-size:12px;cursor:pointer">
        <input type="checkbox" id="nocp-apc-confirm" />
        <span>${esc(t("apcConfirmCheck", "I understand the APC UPS protocol risks (wrong commands/EEPROM writes can brick or power-cycle a UPS) and I swear I know what I am doing."))}</span>
      </label>
      <div id="nocp-ups-out"></div>
    `;
    const q = (sel) => box.querySelector(sel);
    const proto = q("#nocp-ups-proto"), port = q("#nocp-ups-port"), extra = q("#nocp-ups-extra"), sure = q("#nocp-apc-confirm");
    const isApc = () => proto.value !== "nut";
    proto.onchange = () => {
      port.value = PORTS[proto.value];
      // The name of the UPS, or the SNMP community.
      if (["", "ups", "public"].includes(extra.value.trim())) extra.value = { nut: "ups", snmp: "public" }[proto.value] || "";
      q("#nocp-apc-confirm-wrap").style.display = isApc() ? "flex" : "none";
      if (!isApc()) sure.checked = false;
    };
    q("#nocp-ups-probe").onclick = (ev) => {
      if (isApc() && !sure.checked) {
        q("#nocp-ups-out").innerHTML = `<span style="color:var(--amber,#f59e0b)">⚠️ ${esc(t("apcConfirmRequired", "Please tick the APC confirmation checkbox above before probing an APC UPS."))}</span>`;
        return;
      }
      fillOut(q("#nocp-ups-out"), async () => answerHtml(await post("/api/noc/ups-probe", {
        protocol: proto.value, ip: q("#nocp-ups-host").value.trim(), port: Number(port.value || 3493),
        upsName: extra.value.trim(), community: extra.value.trim() || "public",
      })), ev.currentTarget);
    };
  }

  addBox("infra", 10, draw);
})();

/* Z9 Control Center — Asks a Proxmox VE host once for the virtual machines and containers of its cluster. Nothing is saved. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { addBox, boxHead, post, fillOut } = window.LanMapNocSuite;

  const statusWord = (status) => ({ running: t("runningWord", "Running"), stopped: t("stoppedWord", "Stopped") }[status] || status);

  const guestsHtml = (guests) => `<table class="nocp-table"><thead><tr><th>VMID</th><th>${esc(t("colName", "Name"))}</th><th>${esc(t("colType", "Type"))}</th><th>${esc(t("v24ColNode", "Node"))}</th><th>${esc(t("colStatus", "Status"))}</th><th>CPU / RAM</th></tr></thead><tbody>${
    guests.map((g) => `<tr><td>${esc(g.vmid)}</td><td>${esc(g.name)}</td><td>${esc(g.type)}</td><td>${esc(g.node)}</td><td><span class="badge ${g.status === "running" ? "ok" : ""}">${esc(statusWord(g.status))}</span></td><td>${esc(g.cpuPct)}% / ${esc(g.memPct)}%</td></tr>`).join("")
  }</tbody></table>`;

  function draw(box) {
    box.innerHTML = `
      ${boxHead("server", t("proxmoxTitle", "Proxmox VE Cluster & VM/LXC Discovery"), t("proxmoxDesc", "Connect to a Proxmox VE host with a read-only API token to enumerate cluster nodes, QEMU VMs, and LXC containers."))}
      <div class="nocp-row">
        <input type="text" id="nocp-pve-host" placeholder="192.168.0.10" style="width:140px" />
        <input type="text" id="nocp-pve-tid" placeholder="root@pam!lanmap" style="width:150px" />
        <input type="password" id="nocp-pve-sec" autocomplete="new-password" placeholder="${esc(t("tokenSecretPh", "API Token Secret"))}" style="width:150px" />
        <label class="hint" style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="nocp-pve-verify" checked /> ${esc(t("hwVerify", "Check the TLS certificate"))}</label>
        <button type="button" class="btn primary xs" id="nocp-pve-run">${esc(t("queryProxmoxBtn", "Fetch Cluster"))}</button>
      </div>
      <div id="nocp-pve-out"></div>
    `;
    const q = (sel) => box.querySelector(sel);
    q("#nocp-pve-run").onclick = (ev) => fillOut(q("#nocp-pve-out"), async () => guestsHtml((await post("/api/noc/proxmox", {
      host: q("#nocp-pve-host").value.trim(), tokenId: q("#nocp-pve-tid").value.trim(),
      tokenSecret: q("#nocp-pve-sec").value.trim(), verifySsl: q("#nocp-pve-verify").checked,
    })).guests || []), ev.currentTarget);
  }

  addBox("infra", 20, draw);
})();

/* Z9 Control Center — Backups of the configuration of switches and routers: now, on a schedule, and what changed between two of them. */
(() => {
  "use strict";

  const { t, esc, press, askDelete, errorText } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post, fillOut, allNodes, nodeOptions } = window.LanMapNocSuite;
  const BACKUPS = "/api/noc/config-backups";
  const SCHEDULES = "/api/noc/config-schedules";
  const HOURS = [6, 12, 24, 72, 168];

  const when = (sec) => window.LanMapI18n.formatTs(sec);
  const everyText = (h) => t("everyHoursOpt", "Every {h}h", { h });

  function schedState(s) {
    if (s.lastError) return `<span style="color:var(--red)">${esc(t("cfgSchedFailed", "Failed (×{n}): {why}", { n: s.failCount || 1, why: errorText(s.lastError) }))}</span>`;
    if (!s.lastOkTs) return `<span class="hint">${esc(t("cfgSchedNotYet", "Not run yet"))}</span>`;
    return `<span style="color:var(--green)">✓ ${esc(when(s.lastOkTs))}</span>`;
  }

  const schedRow = (s, i) => `<tr data-idx="${i}" ${s.enabled ? "" : 'style="opacity:.6"'}>
    <td>${esc(s.label || s.nodeId)}<div class="hint">${esc(s.ip)}</div></td>
    <td>${esc(everyText(s.intervalHours))}${s.enabled ? "" : ` · ${esc(t("paused", "Paused"))}`}</td>
    <td>${schedState(s)}${s.lastChangeTs ? `<div class="hint">${esc(t("cfgSchedChanged", "Last change: {when}", { when: when(s.lastChangeTs) }))}</div>` : ""}</td>
    <td>${s.nextRunTs ? esc(when(Math.max(s.nextRunTs, Date.now() / 1000))) : "–"}</td>
    <td style="white-space:nowrap">
      <button type="button" class="btn xs" data-act="run">${esc(t("v56RmmRunNowBtn", "Run Now"))}</button>
      <button type="button" class="btn xs" data-act="toggle">${esc(s.enabled ? t("v73TmPause", "Pause") : t("v73TmResume", "Resume"))}</button>
      <button type="button" class="btn xs" data-act="edit">${esc(t("v87EditProv", "Edit"))}</button>
      <button type="button" class="btn xs danger" data-act="delete">${esc(t("deleteBtn", "Delete"))}</button>
    </td></tr>`;

  const formHtml = () => `
    ${boxHead("save", t("configBackupTitle", "Switch / Router Config Backups & Diffs"), t("configBackupDesc", "Pull running-config snapshots from MikroTik RouterOS or SSH-enabled switches, compare diffs, and alert on unexpected configuration drift."))}
    <div class="nocp-row">
      <select id="nocp-cfg-node"><option value="">${esc(t("selectDeviceOpt", "-- Select device --"))}</option>${nodeOptions()}</select>
      <select id="nocp-cfg-kind">
        <option value="routeros_rest">MikroTik RouterOS (REST)</option>
        <option value="routeros">MikroTik RouterOS (SSH)</option>
        <option value="ssh">${esc(t("optGenericSsh", "Generic SSH (running-config)"))}</option>
      </select>
      <input type="text" id="nocp-cfg-user" placeholder="admin" style="width:100px" />
      <input type="password" id="nocp-cfg-pass" autocomplete="new-password" placeholder="${esc(t("passwordPh", "Password"))}" style="width:110px" />
      <input type="number" id="nocp-cfg-port" value="22" min="1" max="65535" title="${esc(t("portPh", "Port"))} (SSH)" aria-label="${esc(t("portPh", "Port"))} (SSH)" style="width:70px" />
      <button type="button" class="btn primary xs" id="nocp-cfg-snap">${esc(t("snapshotNowBtn", "Snapshot Now"))}</button>
    </div>
    <div class="nocp-row">
      <select id="nocp-cfg-every">${HOURS.map((h) => `<option value="${h}" ${h === 24 ? "selected" : ""}>${esc(everyText(h))}</option>`).join("")}</select>
      <label class="hint" style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="nocp-cfg-alert" checked /> ${esc(t("cfgSchedAlert", "Alert me when the configuration changes"))}</label>
      <label class="hint" style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="nocp-cfg-key" /> ${esc(t("cfgSchedUseKey", "Sign in with the SSH key of the Z9 server instead of a password"))}</label>
      <button type="button" class="btn xs" id="nocp-cfg-sched">${esc(t("cfgSchedSave", "Save schedule"))}</button>
    </div>
    <div id="nocp-cfg-out"></div>
    <div style="font-weight:600;margin:10px 0 2px">${esc(t("cfgSchedTitle", "Scheduled backups"))}</div>
    <div class="hint" style="font-size:11.5px;margin-bottom:6px">${esc(t("cfgSchedHint", "A failed backup is alerted too, when alerts are turned on."))}</div>
    <div id="nocp-cfg-list">${loadingText()}</div>
  `;

  function draw(box) {
    box.innerHTML = formHtml();
    const q = (sel) => box.querySelector(sel);
    const sel = q("#nocp-cfg-node"), pass = q("#nocp-cfg-pass"), useKey = q("#nocp-cfg-key"), out = q("#nocp-cfg-out");
    const nodeId = () => sel.selectedOptions[0]?.dataset.nid || "";
    // Runs a button's work; what goes wrong stands under the form.
    const act = (btn, work) => press(btn, async () => { try { await work(); } catch (e) { out.innerHTML = redText(e.message); } });
    const form = () => ({
      nodeId: nodeId(), ip: sel.value, kind: q("#nocp-cfg-kind").value,
      username: q("#nocp-cfg-user").value.trim() || "admin",
      password: useKey.checked ? "" : pass.value,
      port: Number(q("#nocp-cfg-port").value) || 22,
    });

    // The saved backups of the chosen device, two of which can be compared.
    async function showFiles() {
      const id = nodeId();
      if (!id) { out.innerHTML = ""; return; }
      out.innerHTML = loadingText();
      const files = (await get(`${BACKUPS}?nodeId=${encodeURIComponent(id)}`)).files || [];
      if (id !== nodeId()) return;  // another device was chosen meanwhile
      const options = (chosen) => files.map((f, i) => `<option ${i === chosen ? "selected" : ""}>${esc(f)}</option>`).join("");
      out.innerHTML = files.length
        ? `<div class="nocp-row"><select id="nocp-diff-a">${options(0)}</select><select id="nocp-diff-b">${options(1)}</select><button type="button" class="btn xs" id="nocp-diff-btn">${esc(t("compareDiffBtn", "Compare Diff"))}</button></div><div id="nocp-diff-view"></div>`
        : `<span class="hint">${esc(t("noConfigBackups", "No config snapshots saved for this device yet."))}</span>`;
      const btn = q("#nocp-diff-btn");
      if (btn) btn.onclick = () => fillOut(q("#nocp-diff-view"), async () => {
        const d = await post(BACKUPS, { action: "diff", nodeId: id, fileA: q("#nocp-diff-a").value, fileB: q("#nocp-diff-b").value });
        return `<pre class="nocp-diff">${esc(d.same ? t("cfgDiffSame", "No differences") : d.diff)}</pre>`;
      }, btn);
    }
    const refreshFiles = () => showFiles().catch((e) => { out.innerHTML = redText(e.message); });
    sel.onchange = () => { pass.placeholder = t("passwordPh", "Password"); refreshFiles(); };
    useKey.onchange = () => { pass.disabled = useKey.checked; };

    act(q("#nocp-cfg-snap"), async () => {
      if (!sel.value) { sel.focus(); return; }
      out.innerHTML = loadingText();
      await post(BACKUPS, { action: "backup", ...form() });
      await showFiles();
    });

    function edit(s) {
      const opt = [...sel.options].find((o) => o.dataset.nid === s.nodeId) || [...sel.options].find((o) => o.value === s.ip);
      if (opt) opt.selected = true;
      q("#nocp-cfg-kind").value = s.kind;
      q("#nocp-cfg-user").value = s.username;
      q("#nocp-cfg-port").value = s.port;
      pass.value = "";
      pass.placeholder = s.hasPassword ? t("v43SecTokSavedPh", "saved, leave empty to keep it") : t("passwordPh", "Password");
      useKey.checked = !s.hasPassword;
      useKey.onchange();
      const every = q("#nocp-cfg-every");
      if (![...every.options].some((o) => Number(o.value) === s.intervalHours)) every.add(new Option(everyText(s.intervalHours), s.intervalHours));
      every.value = s.intervalHours;
      q("#nocp-cfg-alert").checked = s.alertOnDrift;
      refreshFiles();
    }

    const ACTS = {
      edit,
      run: async (s) => { showSchedules(await post(SCHEDULES, { action: "run", id: s.id })); await showFiles(); },
      toggle: async (s) => showSchedules(await post(SCHEDULES, { action: "save", schedule: { id: s.id, enabled: !s.enabled } })),
      delete: async (s) => { if (await askDelete(s.label || s.ip)) showSchedules(await post(SCHEDULES, { action: "delete", id: s.id })); },
    };

    function showSchedules(d) {
      const list = d.schedules || [];
      const el = q("#nocp-cfg-list");
      el.innerHTML = list.length
        ? `<table class="nocp-table"><thead><tr><th>${esc(t("colDevice", "Device"))}</th><th></th><th>${esc(t("colStatus", "Status"))}</th><th>${esc(t("v56RmmNextRun", "Next run"))}</th><th></th></tr></thead><tbody>${list.map(schedRow).join("")}</tbody></table>`
        : `<span class="hint">${esc(t("cfgSchedNone", "No scheduled backups yet."))}</span>`;
      el.querySelectorAll("[data-act]").forEach((btn) => act(btn, () => ACTS[btn.dataset.act](list[Number(btn.closest("tr").dataset.idx)])));
    }

    act(q("#nocp-cfg-sched"), async () => {
      if (!sel.value) { sel.focus(); return; }
      const d = await post(SCHEDULES, { action: "save", schedule: {
        ...form(), label: allNodes().find((n) => n.id === nodeId())?.label || "", clearPassword: useKey.checked,
        intervalHours: Number(q("#nocp-cfg-every").value), alertOnDrift: q("#nocp-cfg-alert").checked, enabled: true,
      } });
      pass.value = "";
      out.innerHTML = "";
      showSchedules(d);
    });
    get(SCHEDULES).then(showSchedules).catch((e) => { q("#nocp-cfg-list").innerHTML = redText(e.message); });
  }

  addBox("infra", 30, draw);
})();

/* Z9 Control Center — Routers, modems and smart home devices that are asked over the interface of their maker: once, or every 15 minutes. */
(() => {
  "use strict";

  const { t, esc, press, askDelete, errorText } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post, fillOut } = window.LanMapNocSuite;
  const CONFIGS = "/api/noc/vendor-configs";
  const PORTS = { zte_goform: 80, huawei: 80, tplink_smarthome: 9999, tplink_cloud: 443, tplink_c6u: 80, netgear_soap: 5000, linksys_jnap: 80, fortinet: 443, homekit_hap: 51827 };

  let drawSaved = () => {};  // the box of the saved ones, drawn again after a change in the form

  function draw(box) {
    box.innerHTML = `
      ${boxHead("plug", t("vendorsTitle", "Router, Cellular Modem & IoT Vendor APIs"), t("homekitNote", "Note: Apple HMHomeManager is iOS/macOS-only; Z9 Control Center probes HomeKit Accessory Protocol (HAP) directly over IP/TCP."))}
      <div class="nocp-row">
        <select id="nocp-vnd-type">
          <option value="zte_goform">${esc(t("optVndZte", "ZTE LTE/5G Modem (Goform / MF286 / CPE)"))}</option>
          <option value="huawei">${esc(t("optVndHuawei", "Huawei Router / HiLink XML API"))}</option>
          <option value="tplink_smarthome">${esc(t("optVndTplinkLocal", "TP-Link SmartHome (Local TCP :9999)"))}</option>
          <option value="tplink_cloud">TP-Link Cloud (Kasa)</option>
          <option value="tplink_c6u">TP-Link Archer C6U</option>
          <option value="netgear_soap">${esc(t("optVndNetgear", "Netgear Router (SOAP :5000)"))}</option>
          <option value="linksys_jnap">Linksys Smart Wi-Fi (JNAP)</option>
          <option value="fortinet">Fortinet FortiGate (FortiOS REST API)</option>
          <option value="homekit_hap">${esc(t("optVndHomekit", "Apple HomeKit Accessory (HAP / IP)"))}</option>
        </select>
        <input type="text" id="nocp-vnd-host" placeholder="192.168.0.1" style="width:140px" />
        <input type="number" id="nocp-vnd-port" placeholder="${esc(t("portPh", "Port"))}" style="width:80px" />
      </div>
      <div class="nocp-row">
        <input type="text" id="nocp-vnd-user" autocomplete="off" placeholder="${esc(t("usernameOptionalPh", "Username / Email (optional)"))}" style="width:180px" />
        <input type="password" id="nocp-vnd-pass" autocomplete="new-password" placeholder="${esc(t("passwordOrTokenPh", "Password / API Token"))}" style="width:180px" />
        <button type="button" class="btn primary xs" id="nocp-vnd-run">${esc(t("probeVendorBtn", "Query Device"))}</button>
        <button type="button" class="btn xs" id="nocp-vnd-save">${esc(t("saveIntegrationBtn", "Save for Auto-Poll"))}</button>
        <button type="button" class="btn xs" id="nocp-vnd-poll">${esc(t("pollAllSavedBtn", "Poll All Saved"))}</button>
      </div>
      <div id="nocp-vnd-out"></div>
    `;
    const q = (sel) => box.querySelector(sel);
    const type = q("#nocp-vnd-type"), host = q("#nocp-vnd-host"), pass = q("#nocp-vnd-pass"), out = q("#nocp-vnd-out");
    type.onchange = () => { q("#nocp-vnd-port").value = PORTS[type.value]; };
    type.onchange();
    const form = () => ({
      vendor: type.value, host: host.value.trim(), port: Number(q("#nocp-vnd-port").value || 0),
      username: q("#nocp-vnd-user").value.trim(), password: pass.value, apiToken: pass.value,
    });
    q("#nocp-vnd-run").onclick = (ev) => fillOut(out, async () => {
      const d = await post("/api/noc/vendor-probe", form());
      return `${d.onlyReachable ? `<div class="hint">${esc(t("vndOnlyReachable", "The router answers, but Z9 cannot read this model's data."))}</div>` : ""}<pre class="nocp-diff">${esc(JSON.stringify(d, null, 2))}</pre>`;
    }, ev.currentTarget);
    q("#nocp-vnd-save").onclick = (ev) => fillOut(out, async () => {
      if (type.value !== "tplink_cloud" && !host.value.trim()) throw new Error(t("hwErrHost", "Enter the device's host name or IP address."));
      await post(CONFIGS, { action: "add", config: form() });
      pass.value = "";
      drawSaved();
    }, ev.currentTarget);
    q("#nocp-vnd-poll").onclick = (ev) => fillOut(out, async () => {
      await post("/api/noc/vendor-poll");
      drawSaved();  // the answers are in the list below
    }, ev.currentTarget);
  }

  const stateHtml = (lv) => (lv ? `<span class="badge ${lv.ok ? "ok" : "warn"}">${lv.ok ? "OK" : esc(errorText(lv))}</span> <span class="hint">${esc(window.LanMapI18n.formatTs(lv.polledAt))}</span>` : "—");

  async function drawList(box) {
    drawSaved = () => drawList(box);
    const title = boxHead("radio", t("savedIntegrationsTitle", "Saved Integrations & Live Polled State"));
    if (!box.innerHTML) box.innerHTML = title + `<div>${loadingText()}</div>`;
    let saved, live;
    try {
      [saved, live] = await Promise.all([get(CONFIGS), get("/api/noc/vendor-live")]);
    } catch (e) { box.innerHTML = title + `<div>${redText(e.message)}</div>`; return; }
    const cfgs = saved.configs || [], items = live.items || [];
    const own = cfgs.map((c, i) => `<tr><td><b>${esc(c.vendor)}</b></td><td>${esc(c.host)}</td><td>${stateHtml(items.find((x) => x.id === c.id))}</td><td><button type="button" class="btn xs nocp-vc-del" data-idx="${i}" title="${esc(t("deleteBtn", "Delete"))}">✕</button></td></tr>`);
    const other = items.filter((x) => !cfgs.some((c) => c.id === x.id)).map((x) => `<tr><td><b>${esc(x.name)}</b></td><td>${esc(x.host)}</td><td>${stateHtml(x)}</td><td></td></tr>`);
    box.innerHTML = `${title}<div id="nocp-vnd-saved"><div class="hint" style="margin-bottom:6px">${esc(t("vndEvery", "Z9 asks these every 15 minutes."))}</div>${own.length + other.length
      ? `<table class="nocp-table"><tbody>${[...own, ...other].join("")}</tbody></table>`
      : `<span class="hint">${esc(t("noSavedIntegrations", "No saved vendor integrations yet."))}</span>`}</div>`;
    box.querySelectorAll(".nocp-vc-del").forEach((b) => press(b, async () => {
      const c = cfgs[Number(b.dataset.idx)];
      if (!(await askDelete(`${c.vendor} ${c.host}`.trim()))) return;
      await post(CONFIGS, { action: "delete", id: c.id });
      await drawList(box);
    }));
  }

  addBox("vendors", 10, draw);
  addBox("vendors", 20, drawList);
})();

/* Z9 Control Center — Receives syslog messages and SNMP traps, and shows which device sent them. */
(() => {
  "use strict";

  const { t, esc, press, moreRows } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post } = window.LanMapNocSuite;
  const PATH = "/api/noc/syslog";
  const MAX_ROWS = 80;

  const eventsHtml = (rows) => (rows.length ? `<table class="nocp-table"><thead><tr><th>${esc(t("colTime", "Time"))}</th><th>${esc(t("colType", "Type"))}</th><th>${esc(t("colDevice", "Device"))}</th><th>${esc(t("colMessage", "Message"))}</th></tr></thead><tbody>${
    rows.slice(0, MAX_ROWS).map((e) => `<tr><td style="white-space:nowrap">${esc(window.LanMapI18n.formatTs(e.ts, { seconds: true }))}</td><td><span class="badge">${esc(e.kind)}/${esc(e.severity)}</span></td><td>${esc(e.nodeName || e.sourceIp)}</td><td>${esc(e.message)}</td></tr>`).join("")
  }</tbody></table>${moreRows(rows.length, MAX_ROWS)}` : `<div class="hint">${esc(t("noSyslogEvents", "No syslog or SNMP trap events captured yet."))}</div>`);

  async function draw(box) {
    const title = boxHead("fileText", t("syslogTitle", "Syslog & SNMP Trap Receiver"), t("syslogDesc", "Listen for incoming UDP Syslog messages and SNMP Traps from routers, firewalls, and switches and correlate them to devices on your map."));
    if (!box.innerHTML) box.innerHTML = title + `<div>${loadingText()}</div>`;
    let d;
    try { d = await get(PATH); } catch (e) { box.innerHTML = title + `<div>${redText(e.message)}</div>`; return; }
    box.innerHTML = `
      ${title}
      <div class="nocp-row">
        <span>${esc(t("listenerStatusLabel", "Status:"))} <b style="color:${d.running ? "var(--green)" : "var(--muted)"}">${esc(d.running ? t("runningWord", "Running") : t("stoppedWord", "Stopped"))}</b></span>
        <input type="number" id="nocp-sys-p1" min="1" max="65535" value="${esc(d.syslogPort || 5140)}" style="width:85px" title="${esc(t("syslogUdpPortTitle", "Syslog UDP Port"))}" />
        <input type="number" id="nocp-sys-p2" min="1" max="65535" value="${esc(d.trapPort || 1620)}" style="width:85px" title="${esc(t("snmpTrapUdpPortTitle", "SNMP Trap UDP Port"))}" />
        <button type="button" class="btn primary xs" id="nocp-sys-start">${esc(t("startListenersBtn", "Start Listeners"))}</button>
        <button type="button" class="btn xs" id="nocp-sys-stop">${esc(t("stopBtn", "Stop"))}</button>
        <button type="button" class="btn xs" id="nocp-sys-test">${esc(t("testEventBtn", "Test Event"))}</button>
        <button type="button" class="btn xs" id="nocp-sys-clear">${esc(t("clearBtn", "Clear"))}</button>
      </div>
      ${d.lastError ? `<div style="color:var(--red);font-size:12px">${esc(d.lastError)}</div>` : ""}
      <div>${eventsHtml(d.events || [])}</div>
    `;
    const q = (sel) => box.querySelector(sel);
    const act = async (body) => { await post(PATH, body); await draw(box); };
    press(q("#nocp-sys-start"), () => act({ action: "start", syslogPort: Number(q("#nocp-sys-p1").value || 5140), trapPort: Number(q("#nocp-sys-p2").value || 1620) }));
    press(q("#nocp-sys-stop"), () => act({ action: "stop" }));
    press(q("#nocp-sys-test"), () => act({ action: "test" }));
    press(q("#nocp-sys-clear"), async () => {
      if (await window.LanMapUI.confirm(t("syslogClearAsk", "Delete all stored messages?"), { danger: true })) await act({ action: "clear" });
    });
  }

  addBox("syslog", 10, draw);
})();

/* Z9 Control Center — Follows the links of the map from a device to the router, with the ports, VLANs and the UPS that feeds it. */
(() => {
  "use strict";

  const { t, esc, ico } = window.LanMapCore;
  const { addBox, boxHead, get, fillOut, nodeOptions } = window.LanMapNocSuite;

  function pathHtml(d) {
    const chain = (d.hops || []).map((h) => `<span class="badge ok">${esc(h.label)}${h.port ? ` [${esc(h.port)}]` : ""}${h.vlan ? ` VLAN ${esc(h.vlan)}` : ""}</span>`).join(" → ");
    const ups = (d.poweredBy || []).map((u) => `<span class="badge">${ico("battery", 12)} ${esc(u.label)}</span>`).join(" ");
    return `<div style="margin:6px 0">${chain} ${ups ? ` ← ${ups}` : ""}</div>${d.reachesRouter === false ? `<div class="hint">${esc(t("traceNoRouter", "The map has no unbroken line of links from this device to a router."))}</div>` : ""}`;
  }

  function draw(box) {
    box.innerHTML = `
      ${boxHead("activity", t("pathTracerTitle", "Interactive Cable Tracer & Rack Power Tree"), t("pathTracerDesc", "Trace every switch port, VLAN hop, and upstream UPS power source from any selected device back to your WAN gateway."))}
      <div class="nocp-row">
        <select id="nocp-tr-node"><option value="">${esc(t("selectDeviceOpt", "-- Select device --"))}</option>${nodeOptions()}</select>
        <button type="button" class="btn primary xs" id="nocp-tr-run">${esc(t("tracePathBtn", "Trace Path"))}</button>
      </div>
      <div id="nocp-tr-out"></div>
    `;
    const sel = box.querySelector("#nocp-tr-node");
    box.querySelector("#nocp-tr-run").onclick = (ev) => {
      const id = sel.selectedOptions[0].dataset.nid;
      if (!id) { sel.focus(); return; }
      fillOut(box.querySelector("#nocp-tr-out"), async () => pathHtml(await get(`/api/noc/trace-path?nodeId=${encodeURIComponent(id)}`)), ev.currentTarget);
    };
  }

  addBox("diagplus", 10, draw);
})();

/* Z9 Control Center — Finds addresses that two devices on the map share, and checks the DNS name of each device both ways. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { addBox, boxHead, get, fillOut } = window.LanMapNocSuite;
  const MAX_ROWS = 40;

  function resultHtml(d) {
    const shared = [
      ...(d.ipConflicts || []).map((c) => `IP ${esc(c.ip)}: ${esc(c.devices.join(", "))}`),
      ...(d.macConflicts || []).map((c) => `MAC ${esc(c.mac)}: ${esc(c.devices.join(", "))}`),
    ].join("<br>");
    const rows = (d.dnsRows || []).slice(0, MAX_ROWS);
    return `
      ${shared ? `<div class="nocp-disclaimer">${shared}</div>` : `<div class="hint">${esc(t("dhcpNoConflict", "No address is used by two devices on the map."))}</div>`}
      <table class="nocp-table"><thead><tr><th>${esc(t("colDevice", "Device"))}</th><th>IP</th><th>PTR</th><th>${esc(t("colStatus", "Status"))}</th></tr></thead><tbody>${
        rows.map((r) => `<tr><td>${esc(r.label)}</td><td>${esc(r.ip)}</td><td>${esc(r.ptr || "—")}</td><td>${r.mismatch ? `<span class="badge warn">${esc(t("dnsMismatch", "The name leads to another address"))}</span>` : (r.ptr && r.forwardIp ? `<span class="badge ok">OK</span>` : "—")}</td></tr>`).join("")
      }</tbody></table>
      ${d.dnsTotal > rows.length ? `<div class="hint">${esc(t("shownOf", "{n} of {total} shown", { n: rows.length, total: d.dnsTotal }))}</div>` : ""}`;
  }

  function draw(box) {
    box.innerHTML = `
      ${boxHead("search", t("dhcpDnsTitle", "DHCP Lease / IP Conflict & DNS Record Explorer"), t("dhcpDnsDesc", "Detect duplicate IPs or MAC collisions on the LAN and verify forward/reverse DNS (A vs PTR) records for every host."))}
      <button type="button" class="btn xs" id="nocp-dd-run">${esc(t("analyzeDhcpDnsBtn", "Analyze IP Conflicts & DNS"))}</button>
      <div id="nocp-dd-out" style="margin-top:8px"></div>
    `;
    box.querySelector("#nocp-dd-run").onclick = (ev) => fillOut(box.querySelector("#nocp-dd-out"), async () => resultHtml(await get("/api/noc/dhcp-dns")), ev.currentTarget);
  }

  addBox("diagplus", 20, draw);
})();

/* Z9 Control Center — Compares the versions that devices report with a short list of versions that are no longer updated. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { addBox, boxHead, get, fillOut } = window.LanMapNocSuite;

  const verdict = (it) => ({ fwOldRouterOs: t("fwOldRouterOs", "RouterOS 6: the old main version"), fwOldSystem: t("fwOldSystem", "No longer updated by its maker") }[it.note]
    || (it.status === "unlisted" ? t("fwUnlisted", "Not on the list of old versions") : t("unknown", "Unknown")));

  const tableHtml = (items) => `<table class="nocp-table"><thead><tr><th>${esc(t("colDevice", "Device"))}</th><th>${esc(t("colModel", "Model"))}</th><th>${esc(t("colFirmware", "Firmware"))}</th><th>${esc(t("colStatus", "Status"))}</th></tr></thead><tbody>${
    items.map((it) => `<tr><td>${esc(it.label)}</td><td>${esc(it.model || it.vendor || "—")}</td><td>${esc(it.firmware || "—")}</td><td><span class="badge ${it.status === "outdated" ? "warn" : ""}">${esc(verdict(it))}</span></td></tr>`).join("")
  }</tbody></table>`;

  function draw(box) {
    box.innerHTML = `
      ${boxHead("shield", t("firmwareEolTitle", "Hardware / Firmware Lifecycle & EOL Tracker"), t("firmwareEolDesc", "Compares the versions your devices report with a short list of old ones. It does not tell whether a version is the newest."))}
      <button type="button" class="btn xs" id="nocp-fw-run">${esc(t("scanFirmwareBtn", "Check Firmware & EOL"))}</button>
      <div id="nocp-fw-out" style="margin-top:8px"></div>
    `;
    box.querySelector("#nocp-fw-run").onclick = (ev) => fillOut(box.querySelector("#nocp-fw-out"), async () => tableHtml((await get("/api/noc/firmware-eol")).items || []), ev.currentTarget);
  }

  addBox("diagplus", 30, draw);
})();

/* Z9 Control Center — Saved views: a name for a search on the map, and a wall screen (?kiosk=1) that shows them one after the other. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, toast, press, askDelete } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post, close } = window.LanMapNocSuite;
  const PATH = "/api/noc/saved-views";

  // The search and the group of devices as the map's own fields have them.
  function setField(id, value, event) {
    const el = document.getElementById(id);
    if (el.value === value) return;
    el.value = value;
    el.dispatchEvent(new Event(event, { bubbles: true }));
  }
  function applySavedView(v) {
    setField("search", v.search || "", "input");
    setField("filter-cat", v.category || "all", "change");
  }

  let kiosk = null;  // { timer, before }: the wall screen that is on, and the search from before it

  function stopKioskMode() {
    if (!kiosk) return;
    clearTimeout(kiosk.timer);
    const { before } = kiosk;
    kiosk = null;
    document.getElementById("nocp-kiosk-bar").remove();
    document.querySelector("header").style.display = "";
    applySavedView(before);
  }

  function startKioskMode(saved) {
    stopKioskMode();
    const views = saved.length ? saved : [{ name: t("defaultViewName", "Overview") }];
    kiosk = { timer: 0, before: { search: document.getElementById("search").value, category: document.getElementById("filter-cat").value } };
    document.querySelector("header").style.display = "none";
    const bar = document.createElement("div");
    bar.id = "nocp-kiosk-bar";
    bar.className = "nocp-kiosk-bar";
    bar.innerHTML = `<span id="nocp-kiosk-label"></span><button type="button" class="btn xs" id="nocp-kiosk-exit">${esc(t("exitKiosk", "Exit Kiosk (Esc)"))}</button>`;
    document.body.appendChild(bar);
    bar.querySelector("#nocp-kiosk-exit").onclick = stopKioskMode;
    const show = (i) => {
      const v = views[i];
      applySavedView(v);
      bar.querySelector("#nocp-kiosk-label").textContent = `📺 ${t("kioskActive", "Kiosk")}: ${v.name} (${i + 1}/${views.length})`;
      if (views.length > 1) kiosk.timer = setTimeout(() => show((i + 1) % views.length), Math.max(5, Number(v.kioskSeconds || 15)) * 1000);
    };
    show(0);
  }

  document.addEventListener("keydown", (e) => { if (e.key === "Escape") stopKioskMode(); });

  function draw(box) {
    box.innerHTML = `
      ${boxHead("monitor", t("savedViewsKioskTitle", "Saved Views & Kiosk / Wall-Display Mode"), t("savedViewsKioskDesc", "Save filtered map presets (e.g. Server Room, Wi-Fi APs) and auto-cycle through them on a NOC wall screen."))}
      <div class="nocp-row">
        <input type="text" id="nocp-sv-name" required placeholder="${esc(t("viewNamePh", "View name (e.g. Server Room)"))}" />
        <input type="text" id="nocp-sv-search" placeholder="${esc(t("filterSearchPh", "Filter / Search text"))}" />
        <input type="number" id="nocp-sv-sec" value="15" min="5" max="300" style="width:80px" title="${esc(t("guestSecUnit", "sec"))}" />
        <button type="button" class="btn primary xs" id="nocp-sv-add">${esc(t("saveViewBtn", "Save View"))}</button>
        <button type="button" class="btn xs" id="nocp-sv-kiosk" disabled>${ico("monitor", 12)} ${esc(t("startKioskBtn", "Start Kiosk Rotate"))}</button>
      </div>
      <div id="nocp-sv-list">${loadingText()}</div>
    `;
    const q = (sel) => box.querySelector(sel);

    function showViews(views) {
      const el = q("#nocp-sv-list");
      el.innerHTML = views.length ? `<table class="nocp-table"><tbody>${
        views.map((v, i) => `<tr><td><b>${esc(v.name)}</b></td><td><code>${esc(v.search || "*")}</code></td><td>${esc(v.kioskSeconds)} ${esc(t("guestSecUnit", "sec"))}</td><td><button type="button" class="btn xs nocp-sv-apply" data-idx="${i}">${esc(t("applyBtn", "Apply"))}</button> <button type="button" class="btn xs nocp-sv-del" data-idx="${i}" title="${esc(t("deleteBtn", "Delete"))}">✕</button></td></tr>`).join("")
      }</tbody></table>` : `<span class="hint">${esc(t("noSavedViews", "No saved views yet."))}</span>`;
      el.querySelectorAll(".nocp-sv-apply").forEach((b) => {
        b.onclick = () => { close(); document.getElementById("tab-map").click(); applySavedView(views[Number(b.dataset.idx)]); };
      });
      el.querySelectorAll(".nocp-sv-del").forEach((b) => press(b, async () => {
        const v = views[Number(b.dataset.idx)];
        if (await askDelete(v.name)) showViews((await post(PATH, { action: "delete", id: v.id })).views);
      }));
      q("#nocp-sv-kiosk").disabled = false;
      q("#nocp-sv-kiosk").onclick = () => { close(); document.getElementById("tab-map").click(); startKioskMode(views); };
    }

    press(q("#nocp-sv-add"), async () => {
      const name = q("#nocp-sv-name"), sec = q("#nocp-sv-sec");
      if (![name, sec].every((f) => f.reportValidity())) return;
      showViews((await post(PATH, { action: "add", view: { name: name.value.trim(), search: q("#nocp-sv-search").value.trim(), kioskSeconds: Number(sec.value || 15) } })).views);
      name.value = q("#nocp-sv-search").value = "";
    });
    get(PATH).then((d) => showViews(d.views || [])).catch((e) => { q("#nocp-sv-list").innerHTML = redText(e.message); });
  }

  addBox("views", 10, draw);

  window.addEventListener("DOMContentLoaded", () => {
    if (new URLSearchParams(window.location.search).get("kiosk") !== "1") return;
    get(PATH).then((d) => startKioskMode(d.views || [])).catch((e) => toast(trMsg(e.message), "err"));
  });

  window.LanMapSavedViews = { apply: applySavedView, startKiosk: startKioskMode, stopKiosk: stopKioskMode };
})();

/* Z9 Control Center — Guest links: addresses that show the map without a sign-in and without changing anything, and the page that they open (?guest=…). */
(() => {
  "use strict";

  const { t, esc, press, copyText, fetchJson } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post } = window.LanMapNocSuite;
  const PATH = "/api/noc/guest-tokens";

  function showBanner(text) {
    const banner = document.createElement("div");
    banner.className = "nocp-ro-banner";
    banner.textContent = text;
    document.body.appendChild(banner);
  }

  // The page of a guest: nothing on it can be changed. The server refuses changes too, whatever the page shows.
  async function initGuestMode() {
    const guest = new URLSearchParams(window.location.search).get("guest");
    if (!guest) return;
    window.LanMapViewLock.setViewReadOnly();
    document.body.classList.add("nocp-readonly");
    let valid = true;
    try { valid = (await fetchJson(`/api/noc/guest/check?guest=${encodeURIComponent(guest)}`)).readOnly !== false; } catch (_) {}
    showBanner(valid ? t("readOnlyGuestBanner", "Read-Only Guest Mode — editing, credentials, and control actions are disabled")
      : t("guestLinkOver", "This guest link has ended or was revoked. Ask for a new one."));
  }
  window.addEventListener("DOMContentLoaded", initGuestMode);

  const day = (sec) => window.LanMapI18n.formatTs(sec);
  const linkEnd = (tk) => (!tk.endsTs ? t("guestNoEnd", "No end date")
    : tk.ended ? t("guestEnded", "Ended {when}", { when: day(tk.endsTs) }) : t("guestUntil", "Works until {when}", { when: day(tk.endsTs) }));

  const rowHtml = (tk, i) => `<tr><td>${esc(tk.label)}</td><td><code>${esc(tk.preview)}</code></td><td><span class="${tk.ended ? "badge warn" : "hint"}">${esc(linkEnd(tk))}</span></td><td class="hint">${esc(tk.usedTs ? t("guestUsed", "Last used {when}", { when: day(tk.usedTs) }) : t("guestUnused", "Not used yet"))}</td><td><button type="button" class="btn xs nocp-gt-rev" data-idx="${i}">${esc(t("revokeBtn", "Revoke"))}</button></td></tr>`;

  function draw(box) {
    box.innerHTML = `
      ${boxHead("key", t("guestLinksTitle", "RBAC / Read-Only Guest Share Links"), t("guestLinksDesc", "Create revocable, strictly read-only shareable URLs for family TVs, clients, or managers without giving them admin PIN access."))}
      <div class="nocp-row">
        <input type="text" id="nocp-gt-label" required placeholder="${esc(t("guestLabelPh", "Label (e.g. Family TV)"))}" />
        <select id="nocp-gt-days" title="${esc(t("guestDays", "How long the link works"))}" aria-label="${esc(t("guestDays", "How long the link works"))}">${[7, 30, 90, 365].map((n) => `<option value="${n}" ${n === 30 ? "selected" : ""}>${esc(t("ipamDays", "{n} days", { n }))}</option>`).join("")}<option value="0">${esc(t("guestNoEnd", "No end date"))}</option></select>
        <button type="button" class="btn primary xs" id="nocp-gt-create">${esc(t("createGuestLinkBtn", "Generate Read-Only Link"))}</button>
      </div>
      <div id="nocp-gt-created"></div>
      <div id="nocp-gt-list">${loadingText()}</div>
    `;
    const q = (sel) => box.querySelector(sel);

    async function showLinks() {
      const el = q("#nocp-gt-list");
      let tokens;
      try { tokens = (await get(PATH)).tokens || []; } catch (e) { el.innerHTML = redText(e.message); return; }
      el.innerHTML = tokens.length ? `<table class="nocp-table"><tbody>${tokens.map(rowHtml).join("")}</tbody></table>`
        : `<span class="hint">${esc(t("noGuestTokens", "No active guest links."))}</span>`;
      el.querySelectorAll(".nocp-gt-rev").forEach((b) => press(b, async () => {
        const tk = tokens[Number(b.dataset.idx)];
        if (!(await window.LanMapUI.confirm(t("guestRevokeAsk", "Revoke the link “{name}”? Whoever uses it can no longer open the map.", { name: tk.label }), { danger: true }))) return;
        await post(PATH, { action: "revoke", id: tk.id });
        await showLinks();
      }));
    }
    showLinks();

    press(q("#nocp-gt-create"), async () => {
      const label = q("#nocp-gt-label");
      if (!label.reportValidity()) return;
      const d = await post(PATH, { action: "create", label: label.value.trim(), days: Number(q("#nocp-gt-days").value) });
      const url = `${window.location.origin}${window.location.pathname}?guest=${encodeURIComponent(d.token)}`;
      q("#nocp-gt-created").innerHTML = `<div class="nocp-disclaimer">${esc(t("copyGuestLinkOnce", "Copy this read-only link now (shown once):"))} <br><code>${esc(url)}</code> <button type="button" class="btn xs">${esc(t("v43WhCopyUrl", "Copy URL"))}</button></div>`;
      q("#nocp-gt-created button").onclick = () => copyText(url);
      label.value = "";
      await showLinks();
    });
  }

  addBox("views", 20, draw);

  window.LanMapHelp.registerTopic("guest", "v90HelpTGuest", "Read-only view", [["v90HelpGuest1", "You opened a read-only link: you can look at the map, its history and the racks, but you cannot change anything."], ["v90HelpGuest2", "Ask whoever runs this Z9 Control Center for an account or the Admin PIN if you need to make changes."]]);
})();

/* Z9 Control Center — Replaces one text of the page by its translation key, in the language that is in use and for everybody. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { addBox, boxHead, post, fillOut } = window.LanMapNocSuite;

  function draw(box) {
    box.innerHTML = `
      ${boxHead("fileText", t("stringOverridesTitle", "Custom UI String Overrides"), t("stringOverridesDesc", "Rename any Z9 Control Center heading, button, or label without editing code by entering its translation key (e.g. ui.nocSuiteTitle) and your custom text — great for white-labeling."))}
      <div class="nocp-row">
        <input type="text" id="nocp-ov-key" required placeholder="ui.nocSuiteTitle" style="width:180px" />
        <input type="text" id="nocp-ov-val" required placeholder="${esc(t("customLabelPh", "Custom label text"))}" style="width:220px" />
        <button type="button" class="btn primary xs" id="nocp-ov-save">${esc(t("saveOverrideBtn", "Save Override"))}</button>
        <button type="button" class="btn xs" id="nocp-ov-reset">${esc(t("resetDefault", "Reset to Default"))}</button>
      </div>
      <div id="nocp-ov-msg" class="hint"></div>
    `;
    const q = (sel) => box.querySelector(sel);
    const keyInp = q("#nocp-ov-key"), textInp = q("#nocp-ov-val");
    // An empty text takes the own text away, and the one that comes with Z9 is shown again.
    const store = (text, btn) => fillOut(q("#nocp-ov-msg"), async () => {
      const I = window.LanMapI18n;
      const typed = keyInp.value.trim();
      const key = typed.includes(".") ? typed : `ui.${typed}`;
      if (I.t(key) === key) throw new Error(t("textKeyUnknown", "There is no text with the key {key}.", { key }));
      const d = await post("/api/v56/i18n-overrides", { lang: I.getLang(), merge: true, overrides: { [key]: text } });
      I.setOverrides(d.overrides);
      I.apply();
      return `✓ ${esc(key)} = ${esc(I.t(key))}`;
    }, btn);
    q("#nocp-ov-save").onclick = (ev) => { if (keyInp.reportValidity() && textInp.reportValidity()) store(textInp.value.trim(), ev.currentTarget); };
    q("#nocp-ov-reset").onclick = (ev) => { if (keyInp.reportValidity()) store("", ev.currentTarget); };
  }

  addBox("views", 30, draw);
})();
