/* Z9 Control Center — Command palette (Ctrl+K or /): goes to a device, a page, a group of settings or a tool, or asks Z9 (z9-ask.js). */
(() => {
  "use strict";

  const { t, esc, nodeIp, moreRows, escapeCloses } = window.Z9Core;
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
          <input type="text" id="nocp-cmd-input" style="width:100%" placeholder="${esc(t("askPalettePh", "Search devices, pages and tools, or ask Z9 a question..."))}" />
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
    .map((el) => ({ label: el.textContent.trim(), sub: t("paletteCmdTab", "Tab"), run: () => el.click() }));

  const settingsGroups = () => [
    ["🎨", "commonCatAppearance", "Appearance & Map", "appearance"],
    ["📡", "helpCatDiscovery", "Discovery & Networks", "discovery"],
    ["🌐", "commonCatNetwork", "Hardware", "network"],
    ["🛡️", "commonCatDns", "DNS & Ad-Blocking", "dns"],
    ["📊", "commonCatTelemetry", "Telemetry & Metrics", "telemetry"],
    ["🖥️", "commonCatServers", "Servers, NAS & Homelab", "servers"],
    ["☁️", "helpCatCloud", "Cloud & Hybrid", "cloud"],
    ["🏢", "commonCatRmm", "MSP & RMM", "rmm"],
    ["🤖", "commonCatAutomation", "Automation & Power", "automation"],
    ["🏠", "helpCatSmarthome", "Smart Home & IoT", "smarthome"],
    ["✉️", "setCatEmail", "Email", "email"],
    ["🔔", "commonCatBackups", "Alerts, Backups & Reports", "backups"],
    ["🔐", "commonCatSecurity", "Security & API", "security"],
    ["🏢", "commonCatBusiness", "Business Mode (PostgreSQL)", "business"],
    ["ℹ️", "helpCatAbout", "About & Updates", "about"],
  ].map(([icon, key, fb, cat]) => ({ label: `${icon} ${t(key, fb)}`, sub: t("commonCmdSettings", "Settings"), run: () => window._openSettingsCategory?.(cat) }));

  const suite = (tab) => () => window.Z9Features.open("suite", () => window.Z9NocSuite.open(tab));
  const actions = () => [
    ["🕰️", "commonTimeTravel", "Topology Time-Travel", () => window.Z9Features.open("timetravel", () => window.Z9TimeTravel.open())],
    ["📡", "commonPathTracer", "Visual Path & Hop Tracer", () => window.Z9Features.open("pathtrace", () => window.Z9PathTrace.open())],
    ["📶", "paletteWifiHeat", "Toggle Wi-Fi Heatmap", () => window.Z9WifiRings.toggle()],
    ["🆕", "inboxTitle", "Discovered Devices Inbox", () => window.Z9Features.open("inbox", () => window.Z9Inbox.open())],
    ["📺", "paletteWallboard", "NOC Wallboard TV Mode", () => window.Z9Features.open("wallboard", () => window.Z9Wallboard.toggle())],
    ["🔍", "nocTabPortsLatency", "Deep Port Scan (1-65535) & Latency", suite("ports")],
    ["🛡", "nocTabRogue", "Rogue MAC Watchdog", suite("rogue")],
    ["🔕", "nocTabMaint", "Maintenance Windows & Uptime", suite("maint")],
    ["🔋", "nocTabInfra", "UPS / Proxmox / Config Backups", suite("infra")],
    ["🔌", "nocTabVendors", "Vendor & IoT APIs (TP-Link, ZTE, Netgear, Linksys, FortiGate, Huawei, HomeKit)", suite("vendors")],
    ["📜", "nocTabSyslog", "Syslog & SNMP Traps", suite("syslog")],
    ["🧭", "nocTabDiagPlus", "Path Tracer, DHCP/DNS & Firmware EOL", suite("diagplus")],
    ["📺", "nocTabViews", "Saved Views, Kiosk & Guest Links", suite("views")],
    ["🎨", "themeEditorTitle", "Custom Theme Color Editor", () => window.Z9ThemeEditor.open()],
  ].map(([icon, key, fb, run]) => ({ label: `${icon} ${t(key, fb)}`, sub: t("actionLabel", "Action"), run }));

  const devices = (words) => (window.Z9App?.getData?.()?.nodes || [])
    .filter((n) => !words || `${n.label || ""} ${nodeIp(n)} ${n.mac || ""} ${n.room || ""} ${n.vlan || ""}`.toLowerCase().includes(words));

  function deviceRow(n) {
    const up = window.Z9App.getNodeOnlineState(n);
    return {
      label: `${n.label || n.id} (${nodeIp(n) || n.mac || n.category || ""})`,
      sub: `${up === true ? "🟢" : up === false ? "🔴" : "⚪"} ${n.room || n.category || ""}`,
      run: () => window.Z9Jump.toDevice(n.id),
    };
  }

  // The answer takes the place of the list, until something else is typed.
  function askZ9(question) {
    window.Z9Features.open("ask", () => {
      const listEl = document.getElementById("nocp-cmd-list");
      if (listEl) window.Z9Ask.answer(listEl, question, closePalette);
    });
  }

  function renderCmdList(typed) {
    const listEl = document.getElementById("nocp-cmd-list");
    if (!listEl) return;
    const words = String(typed || "").trim().toLowerCase();
    const found = devices(words);
    const question = String(typed || "").trim();
    const ask = question.length < 3 ? [] : [{ label: `✨ ${t("askItem", "Ask Z9: {q}", { q: question })}`, sub: "", stays: true, run: () => askZ9(question) }];
    const matched = [
      ...[...pages(), ...settingsGroups(), ...actions()].filter((a) => !words || `${a.label} ${a.sub}`.toLowerCase().includes(words)),
      ...found.slice(0, MAX_DEVICES).map(deviceRow),
      ...ask,
    ];
    listEl.innerHTML = matched.length
      ? matched.map((m, idx) => `<div class="nocp-cmd-item ${idx === cmdSelIdx ? "sel" : ""}" data-idx="${idx}"><span>${esc(m.label)}</span><span class="hint">${esc(m.sub)}</span></div>`).join("") + moreRows(found.length, MAX_DEVICES)
      : `<div class="hint" style="padding:12px">${esc(t("noMatchesFound", "No matching devices or actions"))}</div>`;
    listEl.querySelectorAll(".nocp-cmd-item").forEach((el) => {
      el.onclick = () => {
        const chosen = matched[Number(el.dataset.idx)];
        if (!chosen.stays) closePalette();
        chosen.run();
      };
    });
  }

  document.addEventListener("keydown", (e) => {
    const typing = e.target?.closest?.("input, textarea, select") || e.target?.isContentEditable;
    const ctrlK = (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k";
    if (window.Z9PageRights?.().only) return; // there is nothing to go to
    if (!ctrlK && (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || typing)) return;
    e.preventDefault();
    openCommandPalette();
  });

  window.Z9CommandPalette = { open: openCommandPalette };
})();
