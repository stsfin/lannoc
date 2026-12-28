/* Z9 Control Center — Hidden tabs: which tabs of the top bar this server hides (card in Settings → Customization), and which tabs
 * and device panels the RMM role of somebody who is signed in shows. */
(() => {
  "use strict";

  const { t, esc, ico, rmmHeaders, fetchJson, postJson, newSettingsCard, keepCard, drawCard, cardError, press } = window.Z9Core;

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
  let role = null;    // the RMM role of somebody whose sign-in groups give one

  // One style rule, because panels and buttons are drawn again all the time and other code shows and hides the same tabs by itself.
  function applyTabs() {
    const off = new Set(hidden || []);
    let panels = [];
    if (role && role.id !== "ugrp_admins") {
      if (Array.isArray(role.visible_tabs)) TAB_MAP.forEach((x) => { if (!role.visible_tabs.includes(x.id)) off.add(x.id); });
      if (role.onlyOne === false) off.delete("rmm");  // the role is switched there
      if (!role.permissions?.settings_access) off.add("settings");
      if (Array.isArray(role.sidebar_panels)) panels = Object.keys(PANELS).filter((p) => !role.sidebar_panels.includes(p)).map((p) => PANELS[p]);
    }
    let st = document.getElementById("z9-hidden-tabs");
    if (!st) { st = document.createElement("style"); st.id = "z9-hidden-tabs"; document.head.appendChild(st); }
    const sel = [...off].map((id) => `#tab-${id}, .v42-dep-link[data-tab="${id}"]`).concat(panels);
    st.textContent = sel.length ? `${sel.join(", ")} { display: none !important; }` : "";
    if (off.has("settings") && document.getElementById("settings-view")?.classList.contains("hidden") === false) document.getElementById("tab-map")?.click();
  }

  async function loadRole() {
    try {
      const mine = await fetchJson("/api/v56/rmm-agent/my-roles", { headers: rmmHeaders() });
      const groups = mine.restricted ? (await fetchJson("/api/v56/rmm-agent/user-groups", { headers: rmmHeaders() })).groups || [] : [];
      const own = groups.find((g) => g.id === mine.active);
      role = own ? { ...own, onlyOne: (mine.allowed || []).length < 2 } : null;
      applyTabs();
    } catch (_) {}  // no RMM or no sign-in: nothing is hidden by a role
  }

  async function mountVisibilityCard(fresh) {
    let fault = null;
    try { hidden = (await fetchJson("/api/v57/ui-visibility")).hidden_tabs || []; } catch (e) { fault = e; }
    applyTabs();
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
      <button type="button" class="btn primary sm" id="p17-vis-save">${esc(t("tabVisSaveVis", "Save Visibility"))}</button>
      <span id="p17-vis-msg" class="hint" role="status" style="margin-left:8px"></span>`, fresh);
    press(card.querySelector("#p17-vis-save"), async () => {
      await postJson("/api/v57/ui-visibility", { hidden_tabs: [...card.querySelectorAll("[data-vis-tab]")].filter((cb) => !cb.checked).map((cb) => cb.dataset.visTab) });
      window.Z9MspDashboard?.showTab(card.querySelector("#p17-vis-msp").checked);
      await mountVisibilityCard(true);
      document.getElementById("p17-vis-msg").textContent = t("saved", "Saved!");
    });
  }

  keepCard(mountVisibilityCard);
  keepCard(loadRole);
})();
