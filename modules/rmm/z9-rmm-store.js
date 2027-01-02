/* Z9 Control Center — What the RMM page knows: its lists, what is chosen, the role's rights, and loading it all again. */
(() => {
  "use strict";

  const { t, esc, toast, fetchJson, authHeaders } = window.Z9Core;

  const RMM_SEEN_KEY = "z9_rmm_seen_agents_v1"; // "1" when there have been endpoints: the tab is shown at once then

  // What the RMM page knows and what is chosen on it. The files of the page share this one object.
  const S = {
    // from the server
    agents: [], cmds: [], customers: [], probes: [], truenasHosts: [], proxmoxHosts: [], scripts: [], groups: [], scheds: [], flows: [], onboarding: [], catalog: [], userGroups: [], logAlerts: [], rollingRuns: [],
    myRoles: null, // the roles a signed-in user may pick, when the server limits them
    loadErrs: new Map(), // why a list could not be loaded, by address
    secondaryLoaded: false,
    aiEnabled: false,
    autoUpdate: {}, // the update policy of the agents, with the version they should have
    // chosen on the page
    activeGroupId: (() => { try { return localStorage.getItem("z9_rmm_ugrp_v1") || "ugrp_admins"; } catch (_) { return "ugrp_admins"; } })(),
    sub: "endpoints", // endpoints | deploy | groups | customers | logalerts | rbac | ops25 | msp27
    selId: "", // the endpoint whose page is open; empty: the list
    probeId: "", // a network probe's page (site and notes); only when no endpoint is open
    truenasId: "", // a TrueNAS SCALE host's page; only when no endpoint or probe is open
    truenasDetail: null,
    proxmoxId: "", // the same for a node of Proxmox VE
    proxmoxDetail: null,
    custFilter: "", siteFilter: "", // of the customer picker: a customer ("-": what has none) and one of its sites
    search: "",
    filter: "all", // all | online | offline | updates | alerts
    sort: { key: "hostname", dir: 1 }, // of the list; click a header
    cols: [], colsOpen: false,
    bulkSel: new Set(), bulkRolling: false,
    epTab: "overview", // open tab of an endpoint's page, kept across refreshes and endpoints
    appsQ: "",
    roleEditId: "", // role (user group) loaded into the editor
    histPage: { agentId: "", page: 1 },
    openCmds: new Set(), // commands of the history that are folded open
    opTrack: null, updTrack: null, // a scan or an update in progress: { agentId, cmdId, stage, … }. Kept outside the DOM so redraws keep it.
  };

  // Draws the page (z9-rmm-tab.js loads it first). keep: what is typed, folded open and scrolled to stays as it is.
  const renderRmmTabView = (skipFetch, keep) => window.Z9RmmTab.draw(skipFetch, keep);
  const afterLoad = []; // called when the endpoints have been loaded

  function uiConfirm(msg) {
    return window.Z9UI?.confirm
      ? window.Z9UI.confirm(msg, { danger: true })
      : Promise.resolve(window.confirm(msg));
  }

  function rmmHeaders(extra = {}) {
    const token = window.Z9StepUp.token();
    return { ...authHeaders(), "X-Z9-Rmm-Group": S.activeGroupId || "ugrp_admins", ...extra, ...(token ? { "X-Z9-StepUp-Token": token } : {}) };
  }

  function hasRmmPerm(perm) {
    if (S.activeGroupId === "ugrp_none") return false;
    if (!S.activeGroupId) return true;
    const g = S.userGroups.find((x) => x.id === S.activeGroupId);
    if (!g) return true;
    return Boolean((g.permissions || {})[perm]);
  }

  // <option>s for a customer <select>: none, every customer, and the current one if it was deleted.
  const custOptions = (cur, curName = "") => `<option value="">${esc(t("uiCustNone", "— No customer —"))}</option>`
    + S.customers.map((c) => `<option value="${esc(c.id)}" ${c.id === cur ? "selected" : ""}>${esc(c.name)}</option>`).join("")
    + (cur && !S.customers.some((c) => c.id === cur) ? `<option value="${esc(cur)}" selected>${esc(curName || cur)}</option>` : "");
  const probeCustomer = (p) => (S.customers.find((c) => c.id === p.customerId)?.name || "");

  // Why a list could not be loaded, by address. The page keeps what it had and says so; a role that may not see a list gets an empty one.
  async function loadList(url, field, had, headers = rmmHeaders()) {
    try {
      const rows = (await fetchJson(url, { headers }))[field];
      S.loadErrs.delete(url);
      return Array.isArray(rows) ? rows : [];
    } catch (e) {
      if ([401, 403, 404].includes(e.status)) { S.loadErrs.delete(url); return []; }
      S.loadErrs.set(url, e.message);
      return had;
    }
  }

  // The customer and site that this browser tab looks at. They stay after a reload.
  const PICK_KEY = "z9_customer_v1";
  try { [S.custFilter, S.siteFilter] = JSON.parse(sessionStorage.getItem(PICK_KEY) || "[]").concat("", "").slice(0, 2).map(String); } catch (_) { /* all */ }
  if (!document.body.classList.contains("z9-sidebar-on")) S.siteFilter = ""; // only the sidebar shows a site and can take it back
  function pickCustomer(customerId = "", site = "") {
    S.custFilter = customerId;
    S.siteFilter = site;
    try { sessionStorage.setItem(PICK_KEY, JSON.stringify([customerId, site])); } catch (_) { /* until the next reload */ }
    window.dispatchEvent(new CustomEvent("z9:customer"));
  }
  const isKnownCustomer = (id) => S.customers.some((c) => c.id === id);
  // Whether something of this customer and site belongs to the choice. A customer that was deleted counts as none.
  // site: left out for what has no site at all, such as a ticket.
  function isPicked(customerId, site) {
    if (S.custFilter === "-" ? isKnownCustomer(customerId) : S.custFilter && String(customerId || "") !== S.custFilter) return false;
    return site === undefined || !S.siteFilter || String(site || "").trim() === S.siteFilter;
  }

  // How many updates wait on an endpoint, without the blocked ones.
  const openUpdateCount = (a) => {
    const t0 = a?.telemetry || {};
    const av = Array.isArray(t0.available_updates) ? t0.available_updates : [];
    if (av.length) {
      const blk = new Set(a?.blocked_updates || []);
      return av.filter((u) => !blk.has(u.id)).length;
    }
    return Number(t0.pending_updates || 0);
  };

  async function refreshRmmCoreCache() {
    const list = "/api/v56/rmm-agent/list";
    const [listRes, customers, probes, truenasHosts, proxmoxHosts, rolesRes] = await Promise.all([
      fetchJson(list, { headers: rmmHeaders() }).then((r) => { S.loadErrs.delete(list); return r; }, (e) => {
        if (e.status === 401 || e.status === 403) S.loadErrs.delete(list);
        else S.loadErrs.set(list, e.message);
        return null;
      }),
      loadList("/api/v56/rmm-agent/customers", "customers", S.customers),
      loadList("/api/v52/probe/list", "probes", S.probes, authHeaders()),
      loadList("/api/v65/truenas-hosts", "hosts", S.truenasHosts),
      loadList("/api/proxmox-hosts", "hosts", S.proxmoxHosts),
      fetchJson("/api/v56/rmm-agent/my-roles", { headers: rmmHeaders() }).catch(() => (S.myRoles || { restricted: false })),
    ]);
    S.customers = customers.length ? customers : window.Z9PageRights?.().customers || []; // somebody without an RMM role, for the CMDB and ITAM
    S.probes = probes.filter((p) => !p.agentId); // the scan of a server is part of its endpoint
    // Added without a name, it is called after its address: then its own name says more.
    S.truenasHosts = truenasHosts.map((h) => ({ ...h, title: (h.name && h.name !== h.host ? h.name : h.hostname) || h.host || h.id }));
    S.proxmoxHosts = proxmoxHosts.map((h) => ({ ...h, title: h.name || h.host }));
    // Signed-in (Business Mode / SSO) users only get the roles their sign-in groups are mapped to; the
    // server enforces this, the dropdown just stops offering the others.
    S.myRoles = rolesRes && rolesRes.restricted ? rolesRes : null;
    if (S.myRoles && S.myRoles.active && S.myRoles.active !== S.activeGroupId) {
      S.activeGroupId = S.myRoles.active;
      try { localStorage.setItem("z9_rmm_ugrp_v1", S.activeGroupId); } catch (_) {}
    }
    if (!listRes) return;
    if (S.custFilter && S.custFilter !== "-" && !isKnownCustomer(S.custFilter) && !S.loadErrs.has("/api/v56/rmm-agent/customers")) pickCustomer(); // deleted, or not for this role
    S.agents = listRes.agents || [];
    window._rmmAgentsCache = S.agents; // the Devices table shows its RMM buttons from this
    S.cmds = listRes.commands || [];
    S.autoUpdate = listRes.auto_update || {};
    try { localStorage.setItem(RMM_SEEN_KEY, S.agents.length > 0 ? "1" : "0"); } catch (_) {}
    afterLoad.forEach((fn) => fn());
  }

  let _rmmSecondaryPromise = null;
  function refreshRmmSecondaryCache(rerenderAfter = false) {
    if (_rmmSecondaryPromise) return _rmmSecondaryPromise;
    _rmmSecondaryPromise = Promise.all([
      loadList("/api/v56/rmm-agent/scripts", "scripts", S.scripts),
      loadList("/api/v56/rmm-agent/groups", "groups", S.groups),
      loadList("/api/v56/rmm-agent/schedules", "schedules", S.scheds),
      loadList("/api/v41/flows", "flows", S.flows, authHeaders()),
      loadList("/api/v56/rmm-agent/onboarding", "rules", S.onboarding),
      loadList("/api/v56/rmm-agent/user-groups", "groups", S.userGroups),
      loadList("/api/v56/rmm-agent/log-alerts", "rules", S.logAlerts),
      loadList("/api/v59/software-catalog", "catalog", S.catalog, authHeaders()),
      loadList("/api/v56/rmm-agent/rolling-runs", "runs", S.rollingRuns),
    ]).then((lists) => {
      [S.scripts, S.groups, S.scheds, S.flows, S.onboarding, S.userGroups, S.logAlerts, S.catalog, S.rollingRuns] = lists;
      S.secondaryLoaded = true;
      if (rerenderAfter) {
        const view = document.getElementById("rmm-view");
        if (view && !view.classList.contains("hidden")) renderRmmTabView(true, true);
      }
    }).finally(() => {
      _rmmSecondaryPromise = null;
    });
    return _rmmSecondaryPromise;
  }

  async function refreshRmmCache() {
    await refreshRmmCoreCache();
    refreshRmmSecondaryCache(true);
  }

  // After a change: fetches first, then draws. renderRmmTabView(true) alone draws what the page already had.
  async function reloadRmmPage(keep = false) {
    await Promise.all([refreshRmmCoreCache(), refreshRmmSecondaryCache(false)]);
    await renderRmmTabView(true, keep);
  }

  async function deleteWithQuestion(what, rows, id, key, english) {
    const row = rows.find((x) => x.id === id);
    if (!(await uiConfirm(t(key, english).replace("{name}", row?.name || "")))) return;
    try {
      await fetchJson(`/api/v56/rmm-agent/${what}/delete`, { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ id }) });
    } catch (e) { toast(e.message, "err"); }
    renderRmmTabView(false);
  }

  // Saves the stored row again with the switch turned; a schedule keeps its usual time.
  async function pauseOrResume(what, rows, id) {
    const row = rows.find((x) => x.id === id);
    if (!row) return;
    const startsScript = row.run_type === "script" && !row.enabled;
    if (startsScript && !(await window.ensureRmmStepUp(`${t("commonPermScript", "Script Runner")} (${row.name || ""})`, `/api/v56/rmm-agent/${what}/save`))) return;
    try {
      await fetchJson(`/api/v56/rmm-agent/${what}/save`, { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ ...row, enabled: !row.enabled }) });
    } catch (e) { toast(e.message, "err"); }
    renderRmmTabView(false);
  }

  window.Z9RmmStore = { RMM_SEEN_KEY, S, isKnownCustomer, isPicked, pickCustomer, afterLoad, custOptions, deleteWithQuestion, hasRmmPerm, openUpdateCount, pauseOrResume, probeCustomer, refreshRmmCache, refreshRmmCoreCache, refreshRmmSecondaryCache, reloadRmmPage, renderRmmTabView, rmmHeaders, uiConfirm };
})();
