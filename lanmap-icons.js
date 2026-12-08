/* LAN NOC v5.3 — Unified Custom SVG Icon System (Zero-Dependency Inline Lucide-Style SVGs)
 * Replaces inconsistent OS emojis on top tabs, Settings category bubbles, and card headings
 * with crisp, theme-aware 15x15 inline SVGs while remaining 100% compatible with LanMapI18n.
 */
(() => {
  "use strict";

  const ICONS = {
    map: '<polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/>',
    rack: '<rect x="2" y="2" width="20" height="8" rx="2"/><rect x="2" y="14" width="20" height="8" rx="2"/><line x1="6" y1="6" x2="6.01" y2="6"/><line x1="6" y1="18" x2="6.01" y2="18"/>',
    services: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/>',
    stats: '<line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/>',
    audit: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    flows: '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    tools: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
    ipam: '<circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
    zigbee: '<path d="M5 12.55a11 11 0 0 1 14.08 0"/><path d="M1.42 9a16 16 0 0 1 21.16 0"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><line x1="12" y1="20" x2="12.01" y2="20"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
    palette: '<circle cx="13.5" cy="6.5" r=".5"/><circle cx="17.5" cy="10.5" r=".5"/><circle cx="8.5" cy="7.5" r=".5"/><circle cx="6.5" cy="12.5" r=".5"/><path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.926 0 1.648-.746 1.648-1.688 0-.437-.18-.835-.437-1.125-.29-.289-.438-.652-.438-1.125a1.64 1.64 0 0 1 1.668-1.668h1.996c3.051 0 5.555-2.503 5.555-5.554C21.965 6.012 17.461 2 12 2z"/>',
    cloud: '<path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z"/>',
    bell: '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
    lock: '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    building: '<rect x="4" y="2" width="16" height="20" rx="2"/><line x1="9" y1="6" x2="9.01" y2="6"/><line x1="15" y1="6" x2="15.01" y2="6"/><line x1="9" y1="10" x2="9.01" y2="10"/><line x1="15" y1="10" x2="15.01" y2="10"/><line x1="9" y1="14" x2="9.01" y2="14"/><line x1="15" y1="14" x2="15.01" y2="14"/><path d="M9 22v-4h6v4"/>',
    cpu: '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><line x1="9" y1="1" x2="9" y2="4"/><line x1="15" y1="1" x2="15" y2="4"/><line x1="9" y1="20" x2="9" y2="23"/><line x1="15" y1="20" x2="15" y2="23"/><line x1="20" y1="9" x2="23" y2="9"/><line x1="20" y1="14" x2="23" y2="14"/><line x1="1" y1="9" x2="4" y2="9"/><line x1="1" y1="14" x2="4" y2="14"/>',
    home: '<path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>',
    info: '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>',
    plug: '<path d="M12 22v-5"/><path d="M9 8V2"/><path d="M15 8V2"/><path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"/>',
    radio: '<circle cx="12" cy="12" r="2"/><path d="M16.24 7.76a6 6 0 0 1 0 8.49m-8.48-.01a6 6 0 0 1 0-8.49m11.31-2.82a10 10 0 0 1 0 14.14m-14.14 0a10 10 0 0 1 0-14.14"/>',
    alert: '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    printer: '<polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/>',
  };

  function svgIcon(name, size = 15) {
    const body = ICONS[name] || ICONS.info;
    return `<svg class="ln-svg-ico" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  }

  function injectStyles() {
    if (document.getElementById("ln-svg-icon-styles")) return;
    const st = document.createElement("style");
    st.id = "ln-svg-icon-styles";
    st.textContent = `
      .ln-svg-ico{display:inline-block;vertical-align:-2px;flex-shrink:0;margin-right:6px;opacity:.92}
      .tab-btn{display:inline-flex;align-items:center;gap:2px}
      #tab-settings{margin-left:4px;border-left:1px solid var(--border,#334155);padding-left:10px}
      .v26-cat-bubble .ln-svg-ico{color:var(--accent,#38bdf8);margin-right:7px}
      .settings-card-head h2 .ln-svg-ico,.settings-card-head h3 .ln-svg-ico,.v24-head h3 .ln-svg-ico{color:var(--accent,#38bdf8)}
    `;
    document.head.appendChild(st);
  }

  const TAB_ICON_MAP = {
    "tab-map": "map",
    "tab-rack": "rack",
    "tab-services": "services",
    "tab-stats": "stats",
    "tab-audit": "audit",
    "tab-flows": "flows",
    "tab-tools": "tools",
    "tab-ipam": "ipam",
    "tab-zigbee": "zigbee",
    "tab-settings": "settings",
  };

  const CAT_ICON_MAP = {
    appearance: "palette",
    discovery: "radio",
    network: "ipam",
    dns: "audit",
    telemetry: "stats",
    switches: "plug",
    servers: "rack",
    cloud: "cloud",
    rmm: "building",
    automation: "flows",
    ai: "cpu",
    smarthome: "home",
    backups: "bell",
    security: "lock",
    business: "building",
    about: "info",
  };

  const EMOJI_PREFIX_RE = /^\s*(?:[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}][\uFE0F\u200D]?)+/u;

  function swapLeadingEmoji(el, iconName, size = 15) {
    if (!el || el.querySelector(":scope > .ln-svg-ico")) return;
    // Find first non-empty text node and strip its leading emoji glyph
    for (const node of el.childNodes) {
      if (node.nodeType === 3 && node.nodeValue && node.nodeValue.trim()) {
        node.nodeValue = node.nodeValue.replace(EMOJI_PREFIX_RE, "").replace(/^\s+/, "");
        break;
      }
    }
    el.insertAdjacentHTML("afterbegin", svgIcon(iconName, size));
  }

  function applyIcons() {
    injectStyles();
    // 1. Top Navigation Tabs
    Object.entries(TAB_ICON_MAP).forEach(([id, ico]) => {
      const el = document.getElementById(id);
      if (el) swapLeadingEmoji(el, ico, 15);
    });
    // 2. Settings Category Hub Bubbles
    document.querySelectorAll(".v26-cat-bubble[data-cat]").forEach((b) => {
      const ico = CAT_ICON_MAP[b.dataset.cat];
      const titleSpan = b.querySelector("span");
      if (ico && titleSpan) swapLeadingEmoji(titleSpan, ico, 16);
    });
    // 3. Tools sub-tab pills
    const pillMap = { utilities: "tools", studio: "printer", guestwifi: "zigbee" };
    document.querySelectorAll("#tools-view .v41-pill[data-sub]").forEach((p) => {
      const ico = pillMap[p.dataset.sub];
      if (ico) swapLeadingEmoji(p, ico, 14);
    });
  }

  let _timer = null;
  function scheduleApply() {
    clearTimeout(_timer);
    _timer = setTimeout(applyIcons, 80);
  }

  function init() {
    applyIcons();
    const obs = new MutationObserver(scheduleApply);
    obs.observe(document.body, { childList: true, subtree: true });
    document.getElementById("lang-select")?.addEventListener("change", () => setTimeout(applyIcons, 250));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  window.LanMapIcons = { svgIcon, applyIcons };
})();
