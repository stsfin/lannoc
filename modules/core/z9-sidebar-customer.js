/* Z9 Control Center — The customer picker on top of the sidebar: a tree of the customers and their sites that this person may see.
 * What it chooses is kept in z9-rmm-store.js. The endpoints and tickets follow it, and the map when it has a site with that name. */
(() => {
  "use strict";

  const { t, esc, ico } = window.Z9Core;
  const { S, isKnownCustomer, pickCustomer } = window.Z9RmmStore;
  const byId = (id) => document.getElementById(id);
  const opened = new Set(); // customers whose sites are shown
  let box = null, open = false, search = "", drawn = "";

  const name = (v) => String(v || "").trim();
  const mapSites = () => [...(byId("filter-site")?.options || [])].map((o) => o.value).filter((v) => v !== "all");

  // [{ id, name, sites }]; "-" is what has no customer. Without any customer there are only sites.
  function tree() {
    const sites = new Map([["-", new Set()], ...S.customers.map((c) => [c.id, new Set()])]);
    const add = (customer, site) => { if (name(site)) sites.get(isKnownCustomer(customer) ? customer : "-").add(name(site)); };
    S.agents.forEach((a) => add(a.customer_id, a.site));
    S.probes.forEach((p) => { if (!p.revoked) add(p.customerId, p.siteName); });
    S.truenasHosts.forEach((h) => add(h.customerId, h.siteName));
    const taken = new Set([...sites.values()].flatMap((x) => [...x]));
    if (!S.myRoles?.limits?.customers) mapSites().forEach((s) => { if (!taken.has(s)) add("", s); });
    const sort = (x) => [...x].sort((a, b) => a.localeCompare(b));
    const rows = S.customers.map((c) => ({ id: c.id, name: c.name, sites: sort(sites.get(c.id)) })).sort((a, b) => a.name.localeCompare(b.name));
    return { customers: rows, rest: sort(sites.get("-")) };
  }

  const allName = () => (S.customers.length ? t("commonMspAllCusts", "All Customers") : t("allSitesPrefix", "All Sites"));
  function chosen() {
    const customer = S.custFilter === "-" ? t("rmmPageNoCustomer", "No customer") : S.customers.find((c) => c.id === S.custFilter)?.name || "";
    return { any: Boolean(S.custFilter || S.siteFilter), customer, site: S.siteFilter };
  }

  // A colour that stays the same for a customer.
  const hue = (id) => [...String(id)].reduce((n, c) => (n * 31 + c.codePointAt(0)) % 360, 7);
  const initials = (text) => { const w = text.split(/[\s._-]+/).filter(Boolean); return ((w[0]?.[0] || "?") + (w.length > 1 ? w[w.length - 1][0] : "")).toUpperCase(); };
  const badge = (id, text) => (id ? `<span class="z9-cust-face" aria-hidden="true" style="background:hsl(${hue(id)} 50% 34%)">${esc(initials(text))}</span>`
    : `<span class="z9-cust-face all" aria-hidden="true">${ico("globe", 15)}</span>`);

  // Says so when the open page shows more than what is chosen.
  function isFollowed() {
    const tab = document.querySelector("#z9-sidebar .tab-btn.active")?.id.slice(4);
    if (tab === "rmm") return S.sub === "endpoints";
    if (tab === "tickets" || tab === "kb") return Boolean(S.custFilter) && !S.siteFilter;
    if (tab === "map" || tab === "table") return Boolean(S.siteFilter) && byId("filter-site")?.value === S.siteFilter;
    return tab === "settings";
  }

  const line = (customer, site, text, cls, extra = "") => `<div class="z9-cust-line ${cls}">${extra}<button type="button" data-cust="${esc(customer)}" data-site="${esc(site)}" ${S.custFilter === customer && S.siteFilter === site ? 'aria-current="true"' : ""}>${text}</button></div>`;

  function listHtml() {
    const { customers, rest } = tree(), q = search.trim().toLowerCase();
    const hit = (text) => text.toLowerCase().includes(q);
    const group = (id, label, sites) => {
      const own = hit(label), found = own ? sites : sites.filter(hit);
      if (q && !own && !found.length) return "";
      const isOpen = opened.has(id) || S.custFilter === id || (q && !own);
      const more = sites.length ? `<button type="button" class="z9-cust-more" data-more="${esc(id)}" aria-expanded="${Boolean(isOpen)}" aria-label="${esc(t("navMore", "Show or hide what is under {name}", { name: label }))}">${ico("chevronDown", 13)}</button>` : `<span class="z9-cust-more"></span>`;
      return line(id, "", `${badge(id, label)}<span>${esc(label)}</span>`, "", more) + (isOpen ? found.map((s) => line(id, s, `${ico("mapPin", 13)}<span>${esc(s)}</span>`, "site")).join("") : "");
    };
    const all = q ? "" : line("", "", `${badge("", "")}<span>${esc(allName())}</span>`, "", `<span class="z9-cust-more"></span>`);
    const body = customers.length
      ? customers.map((c) => group(c.id, c.name, c.sites)).join("") + (S.myRoles?.limits?.customers ? "" : group("-", t("rmmPageNoCustomer", "No customer"), rest))
      : rest.filter(hit).map((s) => line("", s, `${ico("mapPin", 13)}<span>${esc(s)}</span>`, "site")).join("");
    return (all + body) || `<div class="hint" style="padding:8px">${esc(t("navNothing", "Nothing found."))}</div>`;
  }

  function draw(force) {
    if (!box) return;
    const { customers, rest } = tree();
    const now = chosen();
    box.hidden = !customers.length && rest.length < 2 && !now.any;
    if (box.hidden) { open = false; drawn = ""; box.replaceChildren(); return; }
    const title = now.customer || now.site || allName(), under = now.customer ? now.site || t("navAllSites", "All its sites") : "";
    const note = now.any && !isFollowed() ? t("navNotFollowed", "This page also shows what is not in this choice.") : "";
    const key = JSON.stringify([customers, rest, title, under, note, open, S.custFilter, S.siteFilter, [...opened]]);
    if (!force && key === drawn) return;
    drawn = key;
    const id = S.custFilter || S.siteFilter;
    box.style.setProperty("--cust", id ? `hsl(${hue(id)} 50% 45%)` : "var(--accent)");
    box.innerHTML = `<button type="button" id="z9-cust-btn" aria-haspopup="true" aria-expanded="${open}" title="${esc([title, under].filter(Boolean).join(" · "))}">
        ${badge(id, title)}<span class="z9-cust-name"><b>${esc(title)}</b>${under ? `<small>${esc(under)}</small>` : ""}</span>${ico("chevronDown", 14)}</button>
      ${note ? `<div class="z9-cust-note">${ico("info", 12)}<span>${esc(note)}</span></div>` : ""}
      ${open ? `<div id="z9-cust-list" role="group" aria-label="${esc(t("commonCustomer", "Customer"))}">
        ${customers.length + rest.length > 8 ? `<input type="search" id="z9-cust-search" value="${esc(search)}" placeholder="${esc(t("navSearch", "Search customers and sites"))}" aria-label="${esc(t("navSearch", "Search customers and sites"))}" />` : ""}
        <div id="z9-cust-tree">${listHtml()}</div></div>` : ""}`;
  }

  function setOpen(on) {
    open = on;
    search = "";
    draw(true);
    if (on) (byId("z9-cust-search") || box.querySelector("#z9-cust-tree [aria-current]") || box.querySelector("#z9-cust-tree button"))?.focus();
  }

  // The map shows the chosen site when it has one with that name, else all.
  function showOnMap() {
    const sel = byId("filter-site");
    const want = S.siteFilter && mapSites().includes(S.siteFilter) ? S.siteFilter : "all";
    if (!sel || sel.value === want) return;
    sel.value = want;
    sel.dispatchEvent(new Event("change"));
  }

  function mount(el) {
    box = el;
    box.addEventListener("click", (e) => {
      const more = e.target.closest("[data-more]"), row = e.target.closest("[data-cust]");
      if (e.target.closest("#z9-cust-btn")) setOpen(!open);
      else if (more) {
        const id = more.dataset.more;
        if (more.getAttribute("aria-expanded") === "true") opened.delete(id); else opened.add(id);
        byId("z9-cust-tree").innerHTML = listHtml();
      } else if (row) {
        const { cust, site } = row.dataset;
        S.selId = S.probeId = S.truenasId = ""; // the open endpoint may belong to somebody else
        open = false;
        pickCustomer(cust, site);
        showOnMap();
        draw(true);
        byId("z9-cust-btn")?.focus();
      }
    });
    box.addEventListener("input", (e) => {
      if (e.target.id !== "z9-cust-search") return;
      search = e.target.value;
      byId("z9-cust-tree").innerHTML = listHtml();
    });
    document.addEventListener("mousedown", (e) => { if (open && !box.contains(e.target)) setOpen(false); });
    window.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !open) return;
      e.stopImmediatePropagation();
      setOpen(false);
      byId("z9-cust-btn")?.focus();
    }, true);
    window.Z9RmmStore.afterLoad.push(() => draw());
    window.addEventListener("z9:map-loaded", () => draw());
    if (S.siteFilter && mapSites().length) showOnMap();
    else if (S.siteFilter) window.addEventListener("z9:map-loaded", () => setTimeout(showOnMap, 0), { once: true });
  }

  window.Z9SidebarCustomer = { mount, draw };
})();
