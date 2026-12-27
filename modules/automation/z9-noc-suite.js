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
