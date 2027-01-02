/* Z9 Control Center — Hidden tabs: which tabs of the top bar this server hides (card in Settings → Customization), and which tabs
 * and device panels the RMM role of somebody who is signed in shows. Who may use the CMDB and ITAM, and an account that has nothing but
 * these, is in the security groups (z9_register_rights.py). And whether the tabs are in the top bar or in the sidebar: the CMDB
 * is made for the sidebar, and there with the top bar only if this server wants it. */
(() => {
  "use strict";

  const { t, esc, ico, rmmHeaders, fetchJson, postJson, newSettingsCard, keepCard, drawCard, cardError, press, toast } = window.Z9Core;

  const TAB_MAP = [
    { id: "table",    el: "tab-table",    labelKey: "tabVisTable",    fb: "Table" },
    { id: "rack",     el: "tab-rack",     labelKey: "tabVisRack",     fb: "Rack" },
    { id: "ipam",     el: "tab-ipam",     labelKey: "tabVisIpam",     fb: "IPAM" },
    { id: "zigbee",   el: "tab-zigbee",   labelKey: "tabVisIot",      fb: "IoT" },
    { id: "services", el: "tab-services", labelKey: "tabVisServices", fb: "Services" },
    { id: "campus",   el: "tab-campus",   labelKey: "tabVisCampus",   fb: "Campus" },
    { id: "stats",    el: "tab-stats",    labelKey: "tabVisStats",    fb: "Stats" },
    { id: "audit",    el: "tab-audit",    labelKey: "tabVisAudit",    fb: "Audit" },
    { id: "rmm",      el: "tab-rmm",      labelKey: "tabVisRmm",      fb: "RMM" },
    { id: "tools",    el: "tab-tools",    labelKey: "tabVisTools",    fb: "Tools" },
  ];
  // The panels of a device that a role can leave out.
  const PANELS = {
    diagnostics: "[data-panel='diagnostics']", ansible: "[data-panel='ansible']", docker: "[data-panel='docker']", ups: "[data-panel='ups']",
    rmm_quick: "#v56-insp-rmm-box", device_edit: "#btn-del-node, #btn-rewire-from, [data-panel='device_edit']",
  };

  let hidden = null;  // the ids of the tabs that are hidden for everybody; null: not loaded yet
  let withTopBar = []; // what is made for the sidebar and this server shows with the top bar too
  let external = true; // whether the database is on a server of its own
  let role = null;    // the RMM role of somebody whose sign-in groups give one
  let rights = { cmdb: "", itam: "", only: false, passwordsOnly: false, admin: false }; // "write", "read" or ""; only: nothing else of Z9 is for this account

  // One style rule, because panels and buttons are drawn again all the time and other code shows and hides the same tabs by itself.
  function applyTabs() {
    const off = new Set(hidden || []);
    let panels = [];
    if (role && (role.id !== "ugrp_admins" || role.limited)) {
      if (role.id !== "ugrp_admins" && Array.isArray(role.visible_tabs)) TAB_MAP.forEach((x) => { if (!role.visible_tabs.includes(x.id)) off.add(x.id); });
      if (role.onlyOne === false) off.delete("rmm");  // the role is switched there
      if (!role.permissions?.settings_access) off.add("settings");
      if (role.id !== "ugrp_admins" && Array.isArray(role.sidebar_panels)) panels = Object.keys(PANELS).filter((p) => !role.sidebar_panels.includes(p)).map((p) => PANELS[p]);
    }
    let st = document.getElementById("z9-hidden-tabs");
    if (!st) { st = document.createElement("style"); st.id = "z9-hidden-tabs"; document.head.appendChild(st); }
    const sel = [...panels];
    const without = (id) => {
      const no = !rights[id] || (!wantsSidebar() && !withTopBar.includes(id));
      if (!rights[id]) off.add(id);
      if (rights[id] !== "write") sel.push(`.z9-edit-${id}`);
      document.body.classList.toggle(`z9-no-${id}`, no);
      if (no) sel.push(`.z9-in-${id}`); // what is only there for the CMDB or ITAM
      return no;
    };
    const noCmdb = without("cmdb");
    without("itam");
    sel.push(...[...off].map((id) => `#tab-${id}, .v42-dep-link[data-tab="${id}"]`));
    if (!rights.admin) sel.push(".z9-edit-server");
    if (rights.only) sel.push(".z9-elsewhere", ".tab-btn:not(#tab-cmdb):not(#tab-itam)", "#subnet-badge", "#btn-quick-scan", "#menu-sync", "#menu-export", "#v61-omni-btn", "#v42-tools-btn", "#z9-nav-edit", "#z9-nav-customer");
    if (rights.passwordsOnly) sel.push(".z9-elsewhere", ".tab-btn:not(#tab-passwords)", "#subnet-badge", "#btn-quick-scan", "#menu-sync", "#menu-export", "#v61-omni-btn", "#v42-tools-btn", "#z9-nav-edit", "#z9-nav-customer");
    document.body.classList.toggle("z9-only-registers", Boolean(rights.only || rights.passwordsOnly));
    st.textContent = (sel.length ? `${sel.join(", ")} { display: none !important; }` : "") + (noCmdb ? " [data-cmdb-item] { pointer-events: none; }" : "");
    if (off.has("settings") && document.getElementById("settings-view")?.classList.contains("hidden") === false) document.getElementById("tab-map")?.click();
  }

  async function loadRole() {
    if (rights.only || rights.passwordsOnly) return;
    try {
      const mine = await fetchJson("/api/v56/rmm-agent/my-roles", { headers: rmmHeaders() });
      const groups = mine.restricted ? (await fetchJson("/api/v56/rmm-agent/user-groups", { headers: rmmHeaders() })).groups || [] : [];
      const own = groups.find((g) => g.id === mine.active);
      role = own ? { ...own, onlyOne: (mine.allowed || []).length < 2 } : null;
      applyTabs();
    } catch (_) {}  // no RMM or no sign-in: nothing is hidden by a role
  }

  const askFirst = async () => { await window.Z9Features.load("advice"); return window.Z9DatabaseAdvice.ask(); };

  // An account with nothing but the CMDB or ITAM gets the sidebar with these, and the first of them open.
  async function applyRights(now) {
    const before = rights.only;
    rights = now;
    if (rights.only !== before) { window.dispatchEvent(new Event("z9:page-rights")); await applyNavigation(); }
    if (rights.only && !before && !window.Z9CmdbLink.isOpening()) document.getElementById(rights.cmdb ? "tab-cmdb" : "tab-itam")?.click();
  }

  async function mountVisibilityCard(fresh) {
    let fault = null;
    try {
      const d = await fetchJson("/api/v57/ui-visibility", { headers: rmmHeaders() });
      [hidden, withTopBar, external] = [d.hidden_tabs || [], d.with_top_bar || [], d.external_database];
      await applyRights(d.rights);
    } catch (e) { fault = e; }
    applyTabs();
    if (rights.only) return;
    const card = newSettingsCard("p17-ui-visibility-card", "customization");
    if (!card) return;
    const title = `${ico("layers", 15)} ${esc(t("tabVisUiVisTitle", "Top-Bar & Sidebar Feature Visibility"))}`;
    if (fault) { if (!hidden) cardError(card, title, fault, mountVisibilityCard); return; }
    const box = (attrs, text) => `<label class="badge" style="cursor:pointer"><input type="checkbox" ${attrs}> ${esc(text)}</label>`;
    drawCard(card, `
      <div class="settings-card-head">
        <h2>${title}</h2>
        <span class="badge ok">${esc(t("tabVisUiVisBadge", "Map & Settings Locked ON"))}</span>
      </div>
      <p class="hint" style="margin:0 0 10px">${esc(t("tabVisUiVisDesc", "Hide unused tabs from the top navigation bar and sidebar. Map and Settings always stay accessible in single-user mode."))}</p>
      <div id="p17-vis-checks" style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        ${box("checked disabled", t("tabVisMapLocked", "Map (locked)"))}
        ${box("checked disabled", t("tabVisSettingsLocked", "Settings (locked)"))}
        ${box(`id="p17-vis-msp" ${window.Z9MspDashboard?.tabShown() ? "checked" : ""}`, t("tabVisMsp", "MSP"))}
        ${TAB_MAP.map((it) => box(`id="p17-vis-${it.id}" data-vis-tab="${it.id}" ${hidden.includes(it.id) ? "" : "checked"}`, t(it.labelKey, it.fb))).join("")}
      </div>
      <label style="display:flex;gap:8px;align-items:center;cursor:pointer;font-size:12.5px"><input type="checkbox" id="p17-vis-cmdb" ${withTopBar.includes("cmdb") ? "checked" : ""}> ${esc(t("tabVisCmdb", "Show the CMDB with the top bar too"))}</label>
      <p class="hint" style="margin:2px 0 10px">${esc(t("tabVisCmdbHint", "The CMDB is made for the sidebar and is always there. With the top bar, it is then also in the tools, in the search, and on the pages of devices and tickets."))}</p>
      <label style="display:flex;gap:8px;align-items:center;cursor:pointer;font-size:12.5px"><input type="checkbox" id="p17-vis-itam" ${withTopBar.includes("itam") ? "checked" : ""}> ${esc(t("tabVisItam", "Show ITAM with the top bar too"))}</label>
      <p class="hint" style="margin:2px 0 10px">${esc(t("tabVisItamHint", "IT asset management is made for the sidebar and is always there. With the top bar, it is then also in the tools and on the pages of the CMDB."))}</p>
      <button type="button" class="btn primary sm" id="p17-vis-save">${esc(t("tabVisSaveVis", "Save Visibility"))}</button>
      <span id="p17-vis-msg" class="hint" role="status" style="margin-inline-start:8px"></span>`, fresh);
    press(card.querySelector("#p17-vis-save"), async () => {
      const wanted = ["cmdb", "itam"].filter((id) => card.querySelector(`#p17-vis-${id}`).checked);
      if (wanted.some((id) => !withTopBar.includes(id)) && !external && !(await askFirst())) return;
      await postJson("/api/v57/ui-visibility", { with_top_bar: wanted, hidden_tabs: [...card.querySelectorAll("[data-vis-tab]")].filter((cb) => !cb.checked).map((cb) => cb.dataset.visTab) });
      window.Z9MspDashboard?.showTab(card.querySelector("#p17-vis-msp").checked);
      await mountVisibilityCard(true);
      document.getElementById("p17-vis-msg").textContent = t("saved", "Saved!");
    });
  }

  // The choice of this browser: "1" the sidebar, "0" the top bar. Without one it goes by the deployment profile, as the server said last.
  const NAV_KEY = "z9_sidebar_nav_v1", AUTO_KEY = "z9_sidebar_auto_v1";
  const kept = (key) => { try { return localStorage.getItem(key); } catch (_) { return null; } };
  const keep = (key, v) => { try { if (v === "") localStorage.removeItem(key); else localStorage.setItem(key, v); } catch (_) { /* until the next reload */ } };
  const wantsSidebar = () => rights.only || (kept(NAV_KEY) ?? kept(AUTO_KEY)) === "1";
  const makeRoom = (on) => document.body.classList.toggle("z9-sidebar-on", on);

  async function applyNavigation() {
    const on = wantsSidebar();
    makeRoom(on);
    applyTabs();
    if (on) {
      try { await window.Z9Features.load("sidebar"); } catch (e) { makeRoom(false); toast(e.message, "err"); return; }
    }
    if (on === wantsSidebar()) window.Z9Sidebar?.show(on);
    mountNavigationCard();
  }

  function mountNavigationCard() {
    const card = window.Z9UserMenu.card("account-navigation-card", "display");
    const own = kept(NAV_KEY) ?? "";
    card.dataset.i18nSkip = "";
    card.innerHTML = `<div class="settings-card-head"><h2>${ico("sidebar", 15)} ${esc(t("navTitle", "Main menu"))}</h2></div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <select id="z9-nav-choice" aria-label="${esc(t("navTitle", "Main menu"))}">
          ${[["", t("navByProfile", "By deployment profile")], ["1", t("navSidebar", "Sidebar on the left")], ["0", t("navTopBar", "Tabs in the top bar")]].map(([v, label]) => `<option value="${v}" ${v === own ? "selected" : ""}>${esc(label)}</option>`).join("")}
        </select>
        ${wantsSidebar() ? `<button type="button" class="btn xs" id="z9-nav-choose">${esc(t("navEdit", "Change menu"))}</button>` : ""}
      </div>
      <p class="hint" style="margin:8px 0 0">${esc(t("navChoiceHint", "By deployment profile: {smb} and {msp} show the sidebar, {home} the top bar. Your choice is kept in this browser.", { smb: t("modProfSmb", "SMB IT"), msp: t("modProfEnt", "Enterprise MSP (Full)"), home: t("modProfHome", "Home Lite (Minimal)") }))}</p>`;
    card.querySelector("#z9-nav-choice").addEventListener("change", (e) => { keep(NAV_KEY, e.target.value); applyNavigation(); });
    card.querySelector("#z9-nav-choose")?.addEventListener("click", () => window.Z9Sidebar.edit());
  }

  makeRoom(wantsSidebar()); // before the first drawing: the page does not jump
  window.addEventListener("z9:modules", (e) => {
    const before = wantsSidebar();
    keep(AUTO_KEY, e.detail.sidebar ? "1" : "0");
    if (wantsSidebar() !== before) applyNavigation();
  });
  window.addEventListener("z9:langchange", mountNavigationCard);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", applyNavigation);
  else applyNavigation();

  keepCard(mountVisibilityCard);
  keepCard(loadRole);

  window.Z9PageRights = () => rights; // z9-user-menu.js and z9-live-presence.js draw again at z9:page-rights
})();
