/* Z9 Control Center — Search All (Ctrl+Shift+F): devices, endpoints, cables, racks, tickets, runbooks, flows, alerts, customers and settings at once. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, fetchJson, rmmHeaders, escapeCloses } = window.Z9Core;
  const ID = "v61-omni-backdrop";
  let last = "";
  let timer = null;
  let asked = 0;

  const GROUPS = [
    ["devices", "searchAllGrpDev", "Topology Devices", "network"],
    ["rmm_agents", "searchAllGrpRmm", "RMM Endpoints", "monitor"],
    ["cmdb", "cmdbPageTitle", "CMDB: devices, racks and cables", "database"],
    ["mdm_devices", "searchAllGrpMdm", "MDM Devices", "smartphone"],
    ["tickets", "searchAllGrpTkt", "Tickets & Change-Requests", "file"],
    ["warranties", "searchAllGrpWar", "Warranties", "shield"],
    ["wiki", "kbTitle", "Knowledge Base", "book"],
    ["flows", "searchAllGrpFlows", "Automation Flows", "zap"],
    ["alerts", "searchAllGrpAlerts", "Alerts & Events", "bell"],
    ["customers", "searchAllGrpCust", "Customers & Sites", "building"],
    ["settings", "searchAllGrpSet", "Settings Cards", "settings"],
  ];

  function mark(card) {
    card.style.outline = "2px solid var(--accent, #0ea5e9)";
    setTimeout(() => { card.style.outline = ""; }, 1800);
  }

  const openOps = (tab, id) => window.Z9Features.open("ops", () => window.Z9OpsWindow.open(tab, id));

  function openHit(hit) {
    close();
    window.Z9MspDashboard?.hide();
    const open = {
      focus_device: () => window.Z9Jump.toDevice(hit.id),
      open_rmm_agent: () => window.Z9RmmConsole?.openAgent(hit.id),
      open_customer: () => window.Z9RmmConsole?.openCustomer(hit.id),
      open_wiki: () => window.Z9Features.open("sidebar", () => window.Z9KbPage.openArticle(hit.id)),
      open_ticket: () => window.Z9Features.open("sidebar", () => window.Z9TicketPage.openTicket(hit.id)),
      open_item: () => window.Z9CmdbLink.go(hit.id),
      open_flow: () => { document.getElementById("tab-flows")?.click(); setTimeout(() => window.Z9Features.open("flows", () => window.Z9FlowBuilder.open(hit.id)), 150); },
      open_audit_card: () => window.Z9Core.showCard("tab-audit", hit.id, mark),
      open_settings_card: () => window.Z9SettingsCards.open(hit.id, hit.cat),
    }[hit.action];
    open?.();
  }

  // The states the server names; others (written by hand, or by another system) are shown as they are.
  const statusText = (s) => ({
    online: () => t("commonOnline", "online"), offline: () => t("commonOffline", "offline"), open: () => t("searchAllOpen", "open"),
    in_progress: () => t("searchAllStInProgress", "In Progress"), pending: () => t("dnsCtlStPending", "Pending"),
    resolved: () => t("searchAllStResolved", "resolved"), closed: () => t("searchAllStClosed", "closed"), completed: () => t("searchAllStClosed", "closed"),
    critical: () => t("searchAllCritical", "critical"), warning: () => t("commonSevWarn", "warning"), info: () => t("searchAllSevInfo", "info"),
    enabled: () => t("commonTotpOn", "Enabled"), disabled: () => t("commonTotpOff", "Disabled"),
    expired: () => t("tlsRadarSevExpired", "expired"), expiring_soon: () => t("searchAllStExpiring", "expires soon"),
    compliant: () => t("searchAllStCompliant", "compliant"), noncompliant: () => t("searchAllStNoncompliant", "not compliant"),
  }[s]?.() ?? s);
  const statusClass = (s) => (["online", "compliant"].includes(s) ? "ok" : ["offline", "critical", "expired", "noncompliant"].includes(s) ? "err" : "");

  // Settings are searched in the page itself: every settings card that exists, by its title first and then by
  // everything written on it (labels, hints, options), the same as the search inside Settings. A card whose script waits has
  // only its title: search() loads those and looks again.
  function searchSettingsCards(q, limit) {
    const toks = String(q || "").toLowerCase().split(/\s+/).filter(Boolean);
    if (!toks.length) return [];
    const hits = [];
    document.querySelectorAll("#settings-view .settings-card:is([id], [data-waits-for])").forEach((card) => {
      if (card.dataset.settingsCat === "retired") return; // its devices are in the Network devices card
      const cardId = card.id || card.dataset.waitsFor;
      const head = card.querySelector(".settings-card-head h2, .settings-card-head h3") || card.querySelector("h2, h3");
      let title = "";
      if (head) { const c = head.cloneNode(true); c.querySelectorAll("svg").forEach((x) => x.remove()); title = c.textContent; }
      title = title.replace(/\s+/g, " ").trim().slice(0, 90);
      if (!title) return;
      const extra = [...card.querySelectorAll("input[placeholder], option")].map((e) => e.placeholder || e.textContent).join(" ");
      // data-search-words: extra words a card can be found by that are not written on it.
      const hay = (card.textContent + " " + extra + " " + cardId + " " + (card.dataset.searchWords || "")).toLowerCase();
      // A card that has every word comes first; with three or more words, one that misses a single word still
      // shows, lower down ("dns zones gemini" still finds the DNS Zones card).
      const missing = toks.filter((tk) => !hay.includes(tk)).length;
      if (missing > (toks.length >= 3 ? 1 : 0)) return;
      const tl = title.toLowerCase();
      const score = missing * 3 + (toks.every((tk) => tl.includes(tk)) ? 0 : (toks.some((tk) => tl.includes(tk)) ? 1 : 2));
      const hint = card.querySelector(".hint, p");
      hits.push({
        id: cardId, title, score, action: "open_settings_card",
        cat: card.dataset.settingsCat || card.dataset.v26Cat || "all",
        subtitle: (hint ? hint.textContent : "").replace(/\s+/g, " ").trim().slice(0, 120),
        status: t("searchAllSetting", "setting"),
      });
    });
    hits.sort((a, b) => a.score - b.score || a.title.localeCompare(b.title));
    return hits.slice(0, limit);
  }

  const hitHtml = (hit, group, i) => `
    <button type="button" class="v61-omni-item" data-grp="${group}" data-idx="${i}" ${hit.action ? "" : "disabled"}
      style="display:flex;justify-content:space-between;align-items:center;gap:10px;width:100%;text-align:start;padding:8px 10px;border-radius:8px;border:1px solid var(--border,#334155);background:var(--panel-2,#111827);color:var(--text,#e2e8f0);cursor:${hit.action ? "pointer" : "default"}">
      <div style="min-width:0">
        <div style="font-weight:600;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(hit.title)}</div>
        ${hit.subtitle ? `<div class="hint" style="font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(hit.subtitle)}</div>` : ""}
      </div>
      ${hit.status ? `<span class="badge ${statusClass(hit.status)}" style="font-size:10px;flex-shrink:0">${esc(statusText(hit.status))}</span>` : ""}
    </button>`;

  async function search(q) {
    const out = document.getElementById("v61-omni-results");
    if (!out) return;
    last = q;
    const mine = ++asked; // an answer to an earlier text may come after the one to the last text
    out.innerHTML = `<div class="hint" style="padding:14px;text-align:center">${esc(t("searchAllSearching", "Searching across Z9 Control Center..."))}</div>`;
    let groups = {};
    let fault = "";
    try {
      groups = (await fetchJson("/api/v61/omni-search?limit=8&q=" + encodeURIComponent(q), { headers: rmmHeaders() })).groups || {};
    } catch (e) {
      fault = `<div class="hint" style="padding:0 0 10px;color:var(--red)">❌ ${esc(trMsg(e.message))}</div>`;
    }
    if (mine !== asked) return;
    if (!window.Z9CmdbLink.shown()) delete groups.cmdb;
    for (const hit of groups.devices || []) {
      if (hit.category) hit.subtitle = [hit.subtitle, window.Z9App?.categoryLabel?.(hit.category) || hit.category].filter(Boolean).join(" · ");
    }
    const audit = (groups.settings || []).filter((hit) => hit.action === "open_audit_card")
      .map((hit) => ({ ...hit, title: hit.id === "v59-dnsbl-audit-card" ? t("dnsblTitle", hit.title) : hit.title }));
    const draw = () => {
      groups.settings = searchSettingsCards(q, 10).concat(audit);
      drawHits(out, groups, fault);
    };
    draw();
    const cards = window.Z9SettingsCards;
    if (!q.trim() || !cards.isWaiting()) return;
    const found = groups.settings.length;
    await cards.loadAll();
    setTimeout(() => { // the cards have drawn themselves by now
      if (mine === asked && !out.contains(document.activeElement) && searchSettingsCards(q, 10).length + audit.length !== found) draw();
    }, 400);
  }

  function drawHits(out, groups, fault) {
    const html = GROUPS.filter(([key]) => groups[key]?.length).map(([key, tk, fb, icon]) => `
      <div style="margin-bottom:10px">
        <div style="font-size:11px;font-weight:700;text-transform:uppercase;color:var(--muted,#94a3b8);padding:4px 8px;display:flex;align-items:center;gap:6px">
          ${ico(icon, 13)}<span>${esc(t(tk, fb))}</span><span class="badge" style="font-size:10px">${groups[key].length}</span>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px">${groups[key].map((hit, i) => hitHtml(hit, key, i)).join("")}</div>
      </div>`).join("");
    out.innerHTML = fault + (html || (fault ? "" : `<div class="hint" style="padding:18px;text-align:center">${esc(t("searchAllNoRes", "No matches found. Try an IP, hostname, serial number, ticket keyword, or setting name (e.g. smtp, tray, pin)."))}</div>`));
    out.querySelectorAll(".v61-omni-item").forEach((b) => b.addEventListener("click", () => openHit(groups[b.dataset.grp][Number(b.dataset.idx)])));
  }

  const close = () => {
    clearTimeout(timer);
    asked += 1;
    document.getElementById(ID)?.remove();
  };

  // The arrow keys walk through the results, Enter in the search field opens the first one.
  function onKey(e, bd) {
    const input = bd.querySelector("#v61-omni-input");
    const hits = [...bd.querySelectorAll(".v61-omni-item:not([disabled])")];
    if (e.key === "Enter" && e.target === input) {
      e.preventDefault();
      if (input.value === last) hits[0]?.click();
      return;
    }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const at = hits.indexOf(document.activeElement) + (e.key === "ArrowDown" ? 1 : -1);
    if (at < 0) input.focus();
    else hits[Math.min(at, hits.length - 1)]?.focus();
  }

  function open(text = "") {
    close();
    const bd = document.createElement("div");
    bd.id = ID;
    bd.className = "open";
    bd.style.cssText = "position:fixed;inset:0;z-index:10020;background:rgba(2,6,23,0.72);backdrop-filter:blur(4px);display:flex;align-items:flex-start;justify-content:center;padding:64px 16px 24px";
    bd.innerHTML = `
      <div style="width:min(760px,100%);max-height:80vh;display:flex;flex-direction:column;background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:14px;box-shadow:0 24px 60px rgba(0,0,0,0.55);overflow:hidden">
        <div style="display:flex;align-items:center;gap:8px;padding:12px 14px;border-bottom:1px solid var(--border,#334155)">
          ${ico("search", 16)}
          <input type="text" id="v61-omni-input" autocomplete="off" value="${esc(text || last)}"
            placeholder="${esc(t("searchAllPlaceholder", "Search everything: devices, RMM agents, MDM, tickets, wiki, flows, alerts, customers, settings..."))}"
            style="flex:1;background:transparent;border:none;outline:none;color:var(--text,#f8fafc);font-size:14px" />
          <span class="badge" style="font-size:10px">Ctrl+Shift+F</span>
          <button type="button" class="btn xs" id="v61-omni-close">✕</button>
        </div>
        <div id="v61-omni-results" style="padding:12px 14px;overflow-y:auto;flex:1"></div>
      </div>`;
    document.body.appendChild(bd);
    bd.addEventListener("click", (e) => { if (e.target === bd) close(); });
    bd.addEventListener("keydown", (e) => onKey(e, bd));
    bd.querySelector("#v61-omni-close").addEventListener("click", close);
    const input = bd.querySelector("#v61-omni-input");
    input.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(() => search(input.value), 160);
    });
    setTimeout(() => { input.focus(); input.select(); }, 30);
    search(input.value);
  }
  escapeCloses(ID, close);

  // The button in the toolbar.
  function mountButton() {
    let btn = document.getElementById("v61-omni-btn");
    if (!btn) {
      const bar = document.querySelector(".topbar-actions");
      if (!bar) return;
      btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v61-omni-btn";
      btn.className = "btn";
      btn.style.cssText = "display:inline-flex;align-items:center;gap:5px;white-space:nowrap";
      btn.addEventListener("click", () => open());
      bar.appendChild(btn);
    }
    btn.title = t("searchAllBtnTip", "Search everything across Devices, RMM, MDM, Tickets, Wiki, Flows, Alerts & Settings (Ctrl+Shift+F)");
    btn.innerHTML = `${ico("search", 13)}<span>${esc(t("searchAllBtn", "Search All"))}</span>`;
  }

  window.Z9SearchAll = { open };
  window.addEventListener("z9:langchange", mountButton);
  window.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || !e.shiftKey || e.key.toLowerCase() !== "f") return;
    e.preventDefault();
    open();
  });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(mountButton, 250));
  else setTimeout(mountButton, 250);
})();
