/* Z9 Control Center — The window Operations Suite: its tabs. What a tab shows is in the files of the features: each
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
})();
