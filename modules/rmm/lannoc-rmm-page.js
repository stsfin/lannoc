/* Z9 Control Center — The RMM tab: its button, its head with the tabs, drawing it, and what other parts of Z9 open in it. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, authHeaders } = window.LanMapCore;
  const { RMM_SEEN_KEY, S, afterLoad, hasRmmPerm, refreshRmmCache, refreshRmmCoreCache, refreshRmmSecondaryCache, reloadRmmPage, renderRmmTabView, rmmHeaders } = window.LanMapRmmStore;
  const { renderRustRmmCard } = window.LanMapRmmAgentCard;
  const { listHtml, listedAgents, wireList } = window.LanMapRmmList;
  const { probePageHtml, wireProbePage } = window.LanMapRmmProbePage;
  const { deployHtml, wireDeploy } = window.LanMapRmmDeploy;
  const { logAlertsHtml, wireLogAlerts } = window.LanMapRmmLogAlerts;
  const { rolesHtml, wireRoles } = window.LanMapRmmRoles;
  const { customersHtml, wireCustomers } = window.LanMapRmmCustomers;
  const { groupsHtml, wireGroups } = window.LanMapRmmGroups;
  const { endpointPageHtml, wireEndpointPage } = window.LanMapRmmEndpointPage;
  const { injectInspectorRmmQuickActions } = window.LanMapRmmInspectorBox;
  const { offerLinks } = window.LanMapRmmLinkSuggestions;

  const RMM_TAB_KEY = "lanmap_rmm_tab_v1";

  function isRmmTabEnabled(enrolledCount = -1) {
    try {
      const v = localStorage.getItem(RMM_TAB_KEY);
      if (v === "1") return true;
      if (v === "0") return false;
      if (enrolledCount >= 0) return enrolledCount > 0;
      if (S.agents.length > 0) return true;
      return localStorage.getItem(RMM_SEEN_KEY) === "1";
    } catch (_) {}
    return enrolledCount > 0 || S.agents.length > 0;
  }

  function setRmmTabEnabled(v) {
    try { localStorage.setItem(RMM_TAB_KEY, v ? "1" : "0"); } catch (_) {}
    syncRmmTabVisibility();
  }

  function openRmmTabForAgent(agentId = "") {
    if (agentId) S.selId = agentId;
    if (!isRmmTabEnabled()) setRmmTabEnabled(true);
    syncRmmTabVisibility();
    document.getElementById("tab-rmm")?.click();
  }

  // Opens RMM with only this customer's endpoints ("" for all).
  function openRmmTabForCustomer(customerId = "") {
    S.custFilter = customerId;
    S.search = "";
    S.selId = "";
    openRmmTabForAgent();
  }

  // For search results and links in other tabs.
  window.LanMapRmmConsole = {
    showAgent: (id) => openRmmTabForAgent(id), // with the list's filters as they are
    openAgent: (id) => { S.custFilter = ""; S.search = ""; openRmmTabForAgent(id); },
    openCustomer: openRmmTabForCustomer,
    headers: () => rmmHeaders(),
    can: (perm) => hasRmmPerm(perm),
  };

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

  // The tabs beside the endpoints. lannoc-rmm-hubs.js draws the last two.
  const TABS = {
    deploy: { html: deployHtml, wire: wireDeploy },
    logalerts: { html: logAlertsHtml, wire: wireLogAlerts },
    rbac: { html: rolesHtml, wire: wireRoles },
    customers: { html: customersHtml, wire: wireCustomers },
    groups: { html: groupsHtml, wire: wireGroups },
    ops25: { html: () => `<div id="v25-ops-hub"></div>`, wire: (view) => window.LanNocRmmHubs.ops.mount(view.querySelector("#v25-ops-hub")) },
    msp27: { html: () => `<div id="v27-msp-hub"></div>`, wire: (view) => window.LanNocRmmHubs.msp.mount(view.querySelector("#v27-msp-hub")) },
  };

  function subTabsHtml(sel, filtered) {
    return `
      <div style="display:flex;gap:6px;margin-bottom:12px;border-bottom:1px solid var(--border);padding-bottom:8px;flex-wrap:wrap;align-items:center">
        ${sel && S.sub === "endpoints" ? "" : `<button type="button" class="btn xs ${S.sub === "endpoints" ? "primary" : ""}" data-rmm-sub="endpoints">${ico("monitor", 13)} ${esc(t("v56RmmSubEndpoints", "Endpoints"))} (${filtered.length})</button>`}
        <button type="button" class="btn xs ${S.sub === "deploy" ? "primary" : ""}" data-rmm-sub="deploy">${ico("key", 13)} ${esc(t("v58RmmSubDeploy", "Deploy / Enroll Agent"))}</button>
        <button type="button" class="btn xs ${S.sub === "groups" ? "primary" : ""}" data-rmm-sub="groups">${ico("layers", 13)} ${esc(t("v56RmmSubGroups", "Asset Groups & Scheduled Runs"))} (${S.groups.length} / ${S.scheds.length})</button>
        <button type="button" class="btn xs ${S.sub === "customers" ? "primary" : ""}" data-rmm-sub="customers">${ico("building", 13)} ${esc(t("v56MspSubTab", "Customers & Onboarding"))} (${S.customers.length} / ${S.onboarding.length})</button>
        <button type="button" class="btn xs ${S.sub === "logalerts" ? "primary" : ""}" data-rmm-sub="logalerts">${ico("fileText", 13)} ${esc(t("v56LogAlrtSubTab", "Log & Event Alerts"))} (${S.logAlerts.length})</button>
        <button type="button" class="btn xs ${S.sub === "rbac" ? "primary" : ""}" data-rmm-sub="rbac">${ico("key", 13)} ${esc(t("v56RbacSubTab", "User Groups (RBAC)"))} (${S.userGroups.length})</button>
        <button type="button" class="btn xs ${S.sub === "ops25" ? "primary" : ""}" data-rmm-sub="ops25">${ico("sliders", 13)} ${esc(t("v25OpsHubSubTab", "Ops & Radars"))}</button>
        <button type="button" class="btn xs ${S.sub === "msp27" ? "primary" : ""}" data-rmm-sub="msp27">${ico("building", 13)} ${esc(t("v27MspHubSubTab", "Policies & PSA"))}</button>
        <button type="button" class="btn xs primary" id="v59-rmm-apps-btn">${ico("box", 13)} ${esc(t("v74DcAppStoreBtn", "App Store (winget / choco / apt)"))}</button>
        <button type="button" class="btn xs" id="v59-rmm-deep-btn">${ico("shield", 13)} ${esc(t("v59DeepControlBtn", "Deep Control & Apps"))}</button>
        <div style="margin-left:auto;display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          ${S.myRoles && !(S.myRoles.allowed || []).length ? `<span class="v24-pill warn" style="font-size:10.5px" title="${esc(t("v68RoleNoneTip", "Your sign-in groups ({g}) are not mapped to an RMM role. An administrator can map them under RMM › User Groups.").replace("{g}", (S.myRoles.signin_groups || []).join(", ") || "-"))}">${esc(t("v68RoleNone", "No RMM role"))}</span>` : ""}
          ${S.userGroups.length && !(S.myRoles && (S.myRoles.allowed || []).length < 2) ? `<select id="v56-rmm-ugrp-sel" title="${esc(t("v56RbacActiveTip", "Active User Group (enforces tool permissions server-side & in UI)"))}" style="font-size:11.5px;min-width:135px">
            ${S.userGroups.filter((ug) => !S.myRoles || (S.myRoles.allowed || []).includes(ug.id)).map((ug) => `<option value="${esc(ug.id)}" ${S.activeGroupId === ug.id ? "selected" : ""}>${esc(t("v68RoleLbl", "Role: {r}").replace("{r}", ug.name))}</option>`).join("")}
          </select>` : (S.myRoles && (S.myRoles.allowed || []).length === 1 ? `<span class="v24-pill" style="font-size:10.5px">${esc(t("v68RoleLbl", "Role: {r}").replace("{r}", (S.userGroups.find((g) => g.id === S.myRoles.allowed[0]) || {}).name || S.myRoles.allowed[0]))}</span>` : "")}
          ${S.customers.length ? `<select id="v56-rmm-cust-filter" style="font-size:11.5px;min-width:160px">
            <option value="">${esc(t("v56MspAllCusts", "All Customers"))}</option>
            <option value="-" ${S.custFilter === "-" ? "selected" : ""}>${esc(t("v61NoCustomer", "No customer"))}</option>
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
    const { filtered, probesShown, sortedAgents } = listedAgents();
    const tab = TABS[S.sub] || (sel ? { html: () => endpointPageHtml(sel, sortedAgents), wire: () => wireEndpointPage(view, sel, sortedAgents) }
      : selProbe ? { html: () => probePageHtml(selProbe), wire: () => wireProbePage(view, selProbe) }
      : { html: () => listHtml(sortedAgents, probesShown), wire: () => wireList(view, sortedAgents) });

    const page = [S.sub, S.selId, S.probeId].join("|");
    // An install command that was just made is shown only once: nothing is drawn over it.
    if (keep && view.dataset.page === page && view.querySelector("#v55-rmm-install-box")?.style.display === "flex") return;
    // The page of one endpoint has many forms: saving one must not empty the others.
    const kept = (keep || (sel && S.sub === "endpoints")) && view.dataset.page === page ? window.LanMapRmmRedraw.remember(view) : null;
    view.dataset.page = page;
    const loadErrs = [...new Set(S.loadErrs.values())];
    view.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:10px">
        <div style="display:flex;align-items:center;gap:10px">
          <h2 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 18)}${esc(t("v56RmmFleetTitle", "Z9 Control Center RMM — Managed Endpoints"))}</h2>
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
      ${loadErrs.length ? `<div class="hint" role="alert" style="margin:0 0 10px;color:var(--danger,#ef4444)">${ico("alert", 13)} ${esc(t("rmmLoadFailed", "Not everything could be loaded: {why}").replace("{why}", loadErrs.join(" · ")))}</div>` : ""}
      ${subTabsHtml(sel, filtered)}
      ${!sel && S.sub === "endpoints" ? `<div id="v78-rmm-autolink-slot"></div>` : ""}
      ${tab.html()}
    `;

    kept?.parts();
    view.querySelector("#v63-btn-replays")?.addEventListener("click", () => window.LanMapSessionLog?.open());
    view.querySelector("#v63-btn-merge")?.addEventListener("click", () => window.LanMapEndpointMerge?.open());
    offerLinks(view);
    view.querySelectorAll("[data-rmm-sub]").forEach((b) => {
      b.addEventListener("click", () => {
        S.sub = b.getAttribute("data-rmm-sub") || "endpoints";
        if (S.sub === "endpoints") { S.selId = ""; S.probeId = ""; }
        renderRmmTabView(true);
      });
    });
    view.querySelector("#v56-rmm-cust-filter")?.addEventListener("change", (ev) => {
      S.custFilter = ev.target.value || "";
      renderRmmTabView(true);
    });
    view.querySelector("#v56-rmm-ugrp-sel")?.addEventListener("change", (ev) => {
      S.activeGroupId = ev.target.value || "ugrp_admins";
      try { localStorage.setItem("lanmap_rmm_ugrp_v1", S.activeGroupId); } catch (_) {}
      reloadRmmPage(); // another role sees other endpoints and lists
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
    tab.wire(view);
    window.LanMapRmmRedraw.settle(view);
    kept?.fields();
  }

  window.LanMapRmmPage = { draw: drawPage, isRmmTabEnabled, setRmmTabEnabled };

  afterLoad.push(() => syncRmmTabVisibility(S.agents.length));

  async function checkAiAssistantEnabled() {
    try {
      const r = await fetchJson("/api/v45/ai/config", { headers: authHeaders() });
      const cfg = (r && r.config) || r || {};
      S.aiEnabled = Boolean(cfg.enabled);
      const det = document.getElementById("v64-ai-details");
      if (det) det.style.display = S.aiEnabled ? "" : "none";
    } catch (_) {}
  }

  // ── Boot & Observers ──────────────────────────────────────────────────────
  function boot() {
    syncRmmTabVisibility();
    refreshRmmCache();
    setTimeout(() => { checkAiAssistantEnabled(); renderRustRmmCard(); }, 750);
    const shown = () => { const v = document.getElementById("rmm-view"); return v && !v.classList.contains("hidden"); };
    window.addEventListener("lanmap:signed-in", () => {
      checkAiAssistantEnabled();
      renderRustRmmCard();
      if (shown()) reloadRmmPage(); else refreshRmmCache();
    });
    window.addEventListener("lanmap:langchange", () => {
      syncRmmTabVisibility();
      renderRustRmmCard();
      injectInspectorRmmQuickActions();
      if (shown()) renderRmmTabView(true);
    });
    const inspEl = document.getElementById("insp-body") || document.getElementById("inspector");
    if (inspEl) {
      let itmr = 0;
      new MutationObserver((muts) => {
        if (muts.every((m) => Array.from(m.addedNodes).concat(Array.from(m.removedNodes)).every((n) => n?.id === "v56-insp-rmm-box"))) return;
        clearTimeout(itmr);
        itmr = setTimeout(injectInspectorRmmQuickActions, 100);
      }).observe(inspEl, { childList: true, subtree: false });
    }
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(renderRustRmmCard, 200));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
