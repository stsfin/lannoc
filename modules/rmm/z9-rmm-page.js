/* Z9 Control Center — The RMM page: its head with the tabs, and drawing it. Its button in the top bar is in z9-rmm-tab.js, which loads this. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, authHeaders, subpages, tellSubpage } = window.Z9Core;
  const { S, hasRmmPerm, pickCustomer, refreshRmmCoreCache, refreshRmmSecondaryCache, reloadRmmPage, renderRmmTabView } = window.Z9RmmStore;
  const { listHtml, listedAgents, wireList } = window.Z9RmmList;
  const { probePageHtml, wireProbePage } = window.Z9RmmProbePage;
  const { deployHtml, wireDeploy } = window.Z9RmmDeploy;
  const { logAlertsHtml, wireLogAlerts } = window.Z9RmmLogAlerts;
  const { rolesHtml, wireRoles } = window.Z9RmmRoles;
  const { customersHtml, wireCustomers } = window.Z9RmmCustomers;
  const { groupsHtml, wireGroups } = window.Z9RmmGroups;
  const { endpointPageHtml, wireEndpointPage } = window.Z9RmmEndpointPage;
  const { offerLinks } = window.Z9RmmLinkSuggestions;

  // The tabs beside the endpoints. z9-rmm-hubs.js draws the last two.
  const TABS = {
    deploy: { html: deployHtml, wire: wireDeploy },
    logalerts: { html: logAlertsHtml, wire: wireLogAlerts },
    rbac: { html: rolesHtml, wire: wireRoles },
    customers: { html: customersHtml, wire: wireCustomers },
    groups: { html: groupsHtml, wire: wireGroups },
    ops25: { html: () => `<div id="v25-ops-hub"></div>`, wire: (view) => window.Z9RmmHubs.ops.mount(view.querySelector("#v25-ops-hub")) },
    msp27: { html: () => `<div id="v27-msp-hub"></div>`, wire: (view) => window.Z9RmmHubs.msp.mount(view.querySelector("#v27-msp-hub")) },
  };

  // [id, icon, name, how many]
  const subTabs = () => [
    ["endpoints", "monitor", t("rmmGrpSubEndpoints", "Endpoints")],
    ["deploy", "key", t("rmmPageSubDeploy", "Deploy / Enroll Agent")],
    ["groups", "layers", t("rmmPageSubGroups", "Asset Groups & Scheduled Runs"), `${S.groups.length} / ${S.scheds.length}`],
    ["customers", "building", t("rmmPageMspSubTab", "Customers & Onboarding"), `${S.customers.length} / ${S.onboarding.length}`],
    ["logalerts", "fileText", t("rmmPageLogAlrtSubTab", "Log & Event Alerts"), S.logAlerts.length],
    ["rbac", "key", t("rmmPageRbacSubTab", "User Groups (RBAC)"), S.userGroups.length],
    ["ops25", "sliders", t("rmmPageOpsHubSubTab", "Ops & Radars")],
    ["msp27", "building", t("rmmPageMspHubSubTab", "Policies & PSA")],
  ];

  function goTo(id) {
    S.sub = id;
    if (id === "endpoints") { S.selId = ""; S.probeId = ""; S.truenasId = ""; S.proxmoxId = ""; }
  }

  function subTabsHtml(sel, filtered) {
    return `
      <div style="display:flex;gap:6px;margin-bottom:12px;border-bottom:1px solid var(--border);padding-bottom:8px;flex-wrap:wrap;align-items:center">
        ${subTabs().filter(([id]) => !(sel && S.sub === "endpoints" && id === "endpoints")).map(([id, icon, name, count]) => {
          const n = id === "endpoints" ? filtered.length : count;
          return `<button type="button" class="btn xs ${S.sub === id ? "primary" : ""}" data-rmm-sub="${id}">${ico(icon, 13)} ${esc(name)}${n === undefined ? "" : ` (${n})`}</button>`;
        }).join("")}
        <button type="button" class="btn xs primary" id="v59-rmm-apps-btn">${ico("box", 13)} ${esc(t("rmmPageDcAppStoreBtn", "App Store (winget / choco / apt)"))}</button>
        <button type="button" class="btn xs" id="v59-rmm-deep-btn">${ico("shield", 13)} ${esc(t("rmmDeployDeepControlBtn", "Deep Control & Apps"))}</button>
        <div style="margin-inline-start:auto;display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          ${S.myRoles && !(S.myRoles.allowed || []).length ? `<span class="v24-pill warn" style="font-size:10.5px" title="${esc(t("rmmPageRoleNoneTip", "Your sign-in groups ({g}) are not mapped to an RMM role. An administrator can map them under RMM › User Groups.").replace("{g}", (S.myRoles.signin_groups || []).join(", ") || "-"))}">${esc(t("rmmPageRoleNone", "No RMM role"))}</span>` : ""}
          ${S.userGroups.length && !(S.myRoles && (S.myRoles.allowed || []).length < 2) ? `<select id="v56-rmm-ugrp-sel" title="${esc(t("rmmPageRbacActiveTip", "Active User Group (enforces tool permissions server-side & in UI)"))}" style="font-size:11.5px;min-width:135px">
            ${S.userGroups.filter((ug) => !S.myRoles || (S.myRoles.allowed || []).includes(ug.id)).map((ug) => `<option value="${esc(ug.id)}" ${S.activeGroupId === ug.id ? "selected" : ""}>${esc(t("rmmPageRoleLbl", "Role: {r}").replace("{r}", ug.name))}</option>`).join("")}
          </select>` : (S.myRoles && (S.myRoles.allowed || []).length === 1 ? `<span class="v24-pill" style="font-size:10.5px">${esc(t("rmmPageRoleLbl", "Role: {r}").replace("{r}", (S.userGroups.find((g) => g.id === S.myRoles.allowed[0]) || {}).name || S.myRoles.allowed[0]))}</span>` : "")}
          ${S.customers.length ? `<select id="v56-rmm-cust-filter" style="font-size:11.5px;min-width:160px">
            <option value="">${esc(t("commonMspAllCusts", "All Customers"))}</option>
            <option value="-" ${S.custFilter === "-" ? "selected" : ""}>${esc(t("rmmPageNoCustomer", "No customer"))}</option>
            ${S.customers.map((c) => `<option value="${esc(c.id)}" ${S.custFilter === c.id ? "selected" : ""}>${esc(c.name)} (${c.online_count}/${c.agent_count})</option>`).join("")}
          </select>` : ""}
        </div>
      </div>
    `;
  }

  let _rmmRefreshInFlight = null;

  // keep: nobody asked for this drawing, so what is typed, folded open and scrolled to stays as it is.
  async function drawPage(skipFetch = false, keep = false) {
    const view = document.getElementById("rmm-view");
    if (!view) return;
    if (!skipFetch) {
      const hasCached = (S.agents && S.agents.length > 0) || (S.probes && S.probes.length > 0);
      if (hasCached && S.sub === "endpoints") {
        // Stale-while-revalidate: paint immediately from cache, then refresh core + secondary in background
        if (!_rmmRefreshInFlight) {
          _rmmRefreshInFlight = refreshRmmCoreCache().then(() => {
            if (!view.classList.contains("hidden")) drawPage(true, true);
            refreshRmmSecondaryCache(true);
          }).finally(() => { _rmmRefreshInFlight = null; });
        }
      } else if (S.sub !== "endpoints" && !S.secondaryLoaded) {
        await Promise.all([refreshRmmCoreCache(), refreshRmmSecondaryCache(false)]);
      } else {
        await refreshRmmCoreCache();
        refreshRmmSecondaryCache(true);
      }
    }
    const agents = S.agents || [];
    if (window._rmmSelectAgentId) {
      S.selId = window._rmmSelectAgentId;
      S.sub = "endpoints";
      window._rmmSelectAgentId = "";
    }
    const onlineCount = agents.filter((a) => a.online).length;
    // No endpoint open (or it no longer exists): the start page lists them all.
    if (S.selId && !agents.some((a) => a.agent_id === S.selId)) S.selId = "";
    const sel = agents.find((a) => a.agent_id === S.selId) || null;
    const selProbe = !sel && S.probeId ? (S.probes.find((p) => p.id === S.probeId && !p.revoked) || null) : null;
    if (!selProbe) S.probeId = "";
    const selTruenas = !sel && !selProbe && S.truenasId ? ((S.truenasHosts || []).find((h) => h.id === S.truenasId) || null) : null;
    if (!selTruenas) S.truenasId = "";
    const selProxmox = !sel && !selProbe && !selTruenas && S.proxmoxId ? (S.proxmoxHosts.find((h) => h.id === S.proxmoxId) || null) : null;
    if (!selProxmox) S.proxmoxId = "";
    const { filtered, probesShown, truenasShown, proxmoxShown, sortedAgents } = listedAgents();
    const tab = TABS[S.sub] || (sel ? { html: () => endpointPageHtml(sel, sortedAgents), wire: () => wireEndpointPage(view, sel, sortedAgents) }
      : selProbe ? { html: () => probePageHtml(selProbe), wire: () => wireProbePage(view, selProbe) }
      : selTruenas ? { html: () => window.Z9RmmTruenasPage.truenasPageHtml(selTruenas), wire: () => window.Z9RmmTruenasPage.wireTruenasPage(view, selTruenas) }
      : selProxmox ? { html: () => window.Z9RmmProxmoxPage.proxmoxPageHtml(selProxmox), wire: () => window.Z9RmmProxmoxPage.wireProxmoxPage(view, selProxmox) }
      : { html: () => listHtml(sortedAgents, probesShown, truenasShown, proxmoxShown), wire: () => wireList(view, sortedAgents) });

    const page = [S.sub, S.selId, S.probeId, S.truenasId, S.proxmoxId].join("|");
    // An install command that was just made is shown only once: nothing is drawn over it.
    if (keep && view.dataset.page === page && view.querySelector("#v55-rmm-install-box")?.style.display === "flex") return;
    // The page of one endpoint has many forms: saving one must not empty the others.
    const kept = (keep || (sel && S.sub === "endpoints")) && view.dataset.page === page ? window.Z9RmmRedraw.remember(view) : null;
    view.dataset.page = page;
    const loadErrs = [...new Set(S.loadErrs.values())];
    view.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:10px">
        <div style="display:flex;align-items:center;gap:10px">
          <h2 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 18)}${esc(t("rmmPageFleetTitle", "Z9 Control Center RMM — Managed Endpoints"))}</h2>
          <span class="v24-pill ${onlineCount > 0 ? "ok" : ""}" style="font-size:11px">${esc(t("agentCardNOnline", "{n}/{total} online").replace("{n}", onlineCount).replace("{total}", agents.length))}</span>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          ${hasRmmPerm("rmm_remote_desktop") && (window.Z9_ENABLED_MODULES || {}).remote_desktop !== false ? `<button type="button" class="btn xs" id="z9-rmm-sos">${ico("monitor", 12)} ${esc(t("sosBtn", "Support with a PIN"))}</button>` : ""}
          <button type="button" class="btn xs" id="v63-btn-replays">${ico("play", 12)} ${esc(t("rmmPageLogBtn", "Session log & recordings"))}</button>
          <button type="button" class="btn xs" id="v63-btn-merge">${ico("link", 12)} ${esc(t("rmmPageMergeEndpointsBtn", "Merge / Link Endpoints"))}</button>
          <a class="btn xs" href="/api/v56/rmm-agent/compliance.csv" download="lannoc-fleet-compliance.csv" style="text-decoration:none">${ico("download", 12)} ${esc(t("rmmPageOpsCsvBtn", "Compliance CSV"))}</a>
          <button type="button" class="btn xs" id="v56-rmm-tab-ref">${ico("refresh", 12)} ${esc(t("commonRefreshBtn", "Refresh"))}</button>
          <button type="button" class="btn xs primary" id="v56-rmm-tab-enroll">${ico("settings", 12)} ${esc(t("rmmPageEnrollNew", "Agent Settings"))}</button>
        </div>
      </div>
      ${loadErrs.length ? `<div class="hint" role="alert" style="margin:0 0 10px;color:var(--danger,#ef4444)">${ico("alert", 13)} ${esc(t("rmmLoadFailed", "Not everything could be loaded: {why}").replace("{why}", loadErrs.join(" · ")))}</div>` : ""}
      ${subTabsHtml(sel, filtered)}
      ${!sel && S.sub === "endpoints" ? `<div id="v78-rmm-autolink-slot"></div>` : ""}
      ${tab.html()}
    `;

    kept?.parts();
    view.querySelector("#z9-rmm-sos")?.addEventListener("click", () => window.Z9Sos.open());
    view.querySelector("#v63-btn-replays")?.addEventListener("click", () => window.Z9SessionLog?.open());
    view.querySelector("#v63-btn-merge")?.addEventListener("click", () => window.Z9EndpointMerge?.open());
    offerLinks(view);
    view.querySelectorAll("[data-rmm-sub]").forEach((b) => {
      b.addEventListener("click", () => { goTo(b.dataset.rmmSub); renderRmmTabView(true); });
    });
    view.querySelector("#v56-rmm-cust-filter")?.addEventListener("change", (ev) => {
      pickCustomer(ev.target.value); // draws the page
    });
    view.querySelector("#v56-rmm-ugrp-sel")?.addEventListener("change", (ev) => {
      S.activeGroupId = ev.target.value || "ugrp_admins";
      try { localStorage.setItem("z9_rmm_ugrp_v1", S.activeGroupId); } catch (_) {}
      reloadRmmPage(); // another role sees other endpoints and lists
    });
    view.querySelector("#v56-rmm-tab-ref")?.addEventListener("click", () => renderRmmTabView(false));
    view.querySelector("#v56-rmm-tab-enroll")?.addEventListener("click", () => {
      window.Z9SettingsCards.open("settings-v56-rmm-agent-card");
    });
    tab.wire(view);
    window.Z9RmmRedraw.settle(view);
    kept?.fields();
    tellSubpage();
  }

  async function checkAiAssistantEnabled() {
    try {
      const r = await fetchJson("/api/v45/ai/config", { headers: authHeaders() });
      const cfg = (r && r.config) || r || {};
      S.aiEnabled = Boolean(cfg.enabled);
      const det = document.getElementById("v64-ai-details");
      if (det) det.style.display = S.aiEnabled ? "" : "none";
    } catch (_) {}
  }

  checkAiAssistantEnabled();
  window.addEventListener("z9:signed-in", checkAiAssistantEnabled);

  // In the sidebar, with the endpoints that have updates waiting as an entry of their own.
  subpages.rmm = {
    list: () => {
      const rows = subTabs().map(([id, , label]) => ({ id, label }));
      rows.splice(1, 0, { id: "updates", label: t("epListFltUpdates", "Updates") });
      return rows;
    },
    current: () => (S.sub === "endpoints" && S.filter === "updates" ? "updates" : S.sub),
    open: (id) => {
      if (id === "updates") S.filter = "updates";
      else if (id === "endpoints" && S.filter === "updates") S.filter = "all";
      goTo(id === "updates" ? "endpoints" : id);
      document.getElementById("tab-rmm").click();
    },
  };

  window.Z9RmmPage = { draw: drawPage };
})();
