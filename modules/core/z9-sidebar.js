/* Z9 Control Center — The sidebar: the same tab buttons as in the top bar, moved to the left under headings that fold.
 * z9-tab-visibility.js decides whether it is shown, and loads this. Who hides a tab does so as before: its row goes with it. */
(() => {
  "use strict";

  const { t, esc, ico, openModal, subpages } = window.Z9Core;
  const MENU_KEY = "z9_sidebar_menu_v1", FOLD_KEY = "z9_sidebar_collapsed_v1";
  const byId = (id) => document.getElementById(id);

  // Heading -> its entries. A tab that is not here (of a plugin) comes under the first heading.
  const GROUPS = [
    ["views", () => t("navViews", "Views"), ["map", "table", "campus", "rack", "ipam", "zigbee", "services"]],
    ["dashboards", () => t("navDashboards", "Dashboards"), ["msp", "stats"]],
    ["work", () => t("navWork", "Endpoints & tickets"), ["rmm", "tickets", "kb"]],
    ["cmdb", () => "CMDB", ["cmdb"]],
    ["itam", () => "ITAM", ["itam"]],
    ["passwords", () => t("pwNavTitle", "Passwords"), ["passwords"]],
    ["actions", () => t("colActions", "Actions"), ["flows", "tools"]],
    ["reports", () => t("navReports", "Reports"), ["audit"]],
    ["config", () => t("navConfig", "Configuration"), ["settings"]],
  ];
  const ICONS = {
    map: "map", table: "table", campus: "building", rack: "server", ipam: "network", zigbee: "radio", services: "services", msp: "activity", stats: "barChart",
    rmm: "monitor", tickets: "ticket", kb: "book", cmdb: "database", itam: "box", passwords: "key", flows: "zap", tools: "tools", audit: "shield", settings: "settings",
  };
  const TOP_BAR = ["map", "msp", "table", "rack", "campus", "ipam", "zigbee", "services", "stats", "audit", "flows", "rmm", "tools", "settings"];
  const ALWAYS = ["map", "settings"]; // can't be taken out: nobody should lose the way back
  // The entries below a tab come with the scripts of its page.
  const FEATURE = { rmm: "rmm", tickets: "ops", kb: "ops", cmdb: "cmdb", itam: "itam", passwords: "passwords", flows: "flows", tools: "tools" };

  // The choices of this browser: order and hidden (ids), closed (headings), open ({tab: true or false}; not there: open while its page is).
  const menu = { order: [], hidden: [], closed: [], open: {} };
  try {
    const saved = JSON.parse(localStorage.getItem(MENU_KEY) || "{}");
    for (const k of ["order", "hidden", "closed"]) if (Array.isArray(saved[k])) menu[k] = saved[k].map(String);
    if (saved.open && typeof saved.open === "object") menu.open = saved.open;
  } catch (_) { /* the usual menu */ }
  const save = () => { try { localStorage.setItem(MENU_KEY, JSON.stringify(menu)); } catch (_) { /* until the next reload */ } };

  const small = window.matchMedia("(max-width: 900px)");
  let folded = false, over = false; // over: unfolded over the page, in a small window
  try { folded = localStorage.getItem(FOLD_KEY) === "1"; } catch (_) { /* unfolded */ }
  const isStrip = () => (small.matches ? !over : folded);

  let nav = null, watch = null, queued = 0;
  const idOf = (btn) => btn.id.slice(4);
  const buttons = () => [...document.querySelectorAll(".tab-btn[id^='tab-']")];
  const nameOf = (btn) => btn.textContent.trim();
  const isOn = (btn) => getComputedStyle(btn).display !== "none"; // also when only its heading is folded
  const sorted = (ids) => {
    const place = (id) => { const i = menu.order.indexOf(id); return i < 0 ? 1000 + ids.indexOf(id) : i; };
    return ids.slice().sort((a, b) => place(a) - place(b));
  };

  function build() {
    nav = document.createElement("nav");
    nav.id = "z9-sidebar";
    nav.setAttribute("aria-label", t("navTitle", "Main menu"));
    nav.innerHTML = `<div id="z9-nav-customer" data-i18n-skip></div><div id="z9-nav-list"></div>
      <button type="button" id="z9-nav-edit" data-i18n-skip></button>`;
    nav.querySelector("#z9-nav-edit").addEventListener("click", edit);
    nav.addEventListener("click", (e) => {
      const head = e.target.closest("[data-nav-group]"), more = e.target.closest("[data-nav-more]"), sub = e.target.closest("[data-nav-sub]");
      if (head) toggle(menu.closed, head.dataset.navGroup);
      else if (more) openMore(more.dataset.navMore);
      else if (sub) subpages[sub.dataset.navOf].open(sub.dataset.navSub);
      if (sub || e.target.closest(".tab-btn")) closeOver();
    });
    const fold = document.createElement("button");
    fold.type = "button";
    fold.id = "z9-sidebar-fold";
    fold.className = "btn";
    fold.dataset.i18nSkip = "";
    fold.addEventListener("click", () => {
      if (small.matches) over = !over;
      else {
        folded = !folded;
        try { localStorage.setItem(FOLD_KEY, folded ? "1" : "0"); } catch (_) { /* until the next reload */ }
      }
      layout();
    });
    document.querySelector(".topbar-left").prepend(fold);
    window.Z9SidebarCustomer.mount(nav.querySelector("#z9-nav-customer"));
  }

  function toggle(list, id) {
    const i = list.indexOf(id);
    if (i < 0) list.push(id); else list.splice(i, 1);
    save();
    refresh();
  }

  async function openMore(id) {
    const open = !isMoreOpen(id);
    if (open && !subpages[id]) await window.Z9Features.open(FEATURE[id], () => {});
    menu.open[id] = open;
    save();
    refresh();
  }
  const isMoreOpen = (id) => menu.open[id] ?? Boolean(byId(`tab-${id}`)?.classList.contains("active"));

  // The headings with their rows. The tab buttons themselves are moved, so everything that uses them goes on working.
  function place() {
    const list = nav.querySelector("#z9-nav-list");
    const known = GROUPS.flatMap(([, , ids]) => ids);
    const others = buttons().map(idOf).filter((id) => !known.includes(id));
    for (const gid of sorted(GROUPS.map(([id]) => id))) {
      const [, , own] = GROUPS.find(([id]) => id === gid);
      let box = list.querySelector(`[data-group="${gid}"]`);
      if (!box) {
        box = document.createElement("section");
        box.dataset.group = gid;
        box.innerHTML = `<button type="button" class="z9-nav-head" data-nav-group="${gid}" data-i18n-skip></button><div class="z9-nav-rows"></div>`;
      }
      list.appendChild(box);
      const rows = box.querySelector(".z9-nav-rows");
      sorted(gid === GROUPS[0][0] ? [...own, ...others] : own).forEach((id) => {
        const btn = byId(`tab-${id}`);
        if (!btn) return;
        let row = nav.querySelector(`[data-row="${CSS.escape(id)}"]`);
        if (!row) {
          row = document.createElement("div");
          row.dataset.row = id;
          row.innerHTML = `<div class="z9-nav-line"><span class="z9-nav-icon" aria-hidden="true" data-i18n-skip>${ico(ICONS[id] || "box", 17)}</span></div><div class="z9-nav-subs" data-i18n-skip></div>`;
          if (FEATURE[id] || subpages[id]) {
            const more = document.createElement("button");
            more.type = "button";
            more.className = "z9-nav-more";
            more.dataset.navMore = id;
            more.dataset.i18nSkip = "";
            more.innerHTML = ico("chevronDown", 14);
            row.firstElementChild.appendChild(more);
          }
        }
        rows.appendChild(row);
        if (btn.parentElement !== row.firstElementChild) row.firstElementChild.insertBefore(btn, row.querySelector(".z9-nav-more"));
      });
    }
  }

  // Only what has changed is drawn: the observer below looks at the same elements.
  const drawn = new WeakMap();
  const setHtml = (el, html) => { if (drawn.get(el) !== html) { el.innerHTML = html; drawn.set(el, html); } };

  function subsHtml(id) {
    if (isStrip() || !isMoreOpen(id) || !subpages[id]) return "";
    const active = byId(`tab-${id}`).classList.contains("active") ? subpages[id].current() : "";
    return subpages[id].list().map((x) => `<button type="button" class="z9-nav-sub" data-nav-of="${id}" data-nav-sub="${esc(x.id)}" ${x.id === active ? 'aria-current="page"' : ""}>${esc(x.label.replace(/^[^\p{L}\p{N}]+/u, ""))}</button>`).join(""); // without its emoji
  }

  function refresh() {
    if (!watch) return;
    if (buttons().some((b) => !nav.contains(b))) place();
    const strip = isStrip();
    for (const [gid, name] of GROUPS) {
      const box = nav.querySelector(`[data-group="${gid}"]`);
      const head = box.querySelector(".z9-nav-head");
      const closed = menu.closed.includes(gid) && !strip;
      let shown = 0;
      box.querySelectorAll("[data-row]").forEach((row) => {
        const id = row.dataset.row, btn = byId(`tab-${id}`);
        row.hidden = !btn || !isOn(btn) || (menu.hidden.includes(id) && !ALWAYS.includes(id));
        if (row.hidden) return;
        shown += 1;
        if (btn.classList.contains("active")) btn.setAttribute("aria-current", "page"); else btn.removeAttribute("aria-current");
        row.firstElementChild.title = strip ? nameOf(btn) : "";
        setHtml(row.querySelector(".z9-nav-subs"), subsHtml(id));
        const more = row.querySelector(".z9-nav-more");
        if (more) {
          more.setAttribute("aria-expanded", String(isMoreOpen(id)));
          more.setAttribute("aria-label", t("navMore", "Show or hide what is under {name}", { name: nameOf(btn) }));
        }
      });
      box.hidden = !shown;
      setHtml(head, `<span>${esc(name())}</span>${ico("chevronDown", 13)}`);
      head.setAttribute("aria-expanded", String(!closed));
      box.querySelector(".z9-nav-rows").hidden = closed;
    }
    window.Z9SidebarCustomer.draw();
  }
  const soon = () => { if (!queued) queued = requestAnimationFrame(() => { queued = 0; refresh(); }); };

  function layout() {
    const strip = isStrip();
    document.body.classList.toggle("z9-nav-strip", folded || small.matches);
    document.body.classList.toggle("z9-nav-over", over && small.matches);
    nav.classList.toggle("strip", strip);
    const fold = byId("z9-sidebar-fold");
    fold.innerHTML = ico("sidebar", 16);
    fold.title = t("uiSidebarToggle", "Collapse / Expand Sidebar");
    fold.setAttribute("aria-label", fold.title);
    fold.setAttribute("aria-expanded", String(!strip));
    const change = byId("z9-nav-edit");
    change.innerHTML = `${ico("sliders", 15)}<span>${esc(t("navEdit", "Change menu"))}</span>`;
    change.title = strip ? t("navEdit", "Change menu") : "";
    refresh();
    window.dispatchEvent(new Event("resize")); // the map and the charts have another width now
  }

  // The window that chooses the entries and their order.
  function edit() {
    const row = (id, name, box, first, last) => `<div class="z9-nav-pick${box ? "" : " head"}">
      ${box ? `<label class="check-row"><input type="checkbox" data-pick="${esc(id)}" ${menu.hidden.includes(id) ? "" : "checked"} ${ALWAYS.includes(id) ? "checked disabled" : ""} /> ${esc(name)}</label>` : `<strong>${esc(name)}</strong>`}
      <span><button type="button" class="btn xs" data-move="-1" data-id="${esc(id)}" ${first ? "disabled" : ""} aria-label="${esc(`${t("moveUp", "Move up")}: ${name}`)}">${ico("chevronDown", 13)}</button>
      <button type="button" class="btn xs" data-move="1" data-id="${esc(id)}" ${last ? "disabled" : ""} aria-label="${esc(`${t("moveDown", "Move down")}: ${name}`)}">${ico("chevronDown", 13)}</button></span></div>`;
    const win = openModal("z9-nav-window", `${ico("sliders", 16)} ${esc(t("navEdit", "Change menu"))}`, `<p class="hint" style="margin:0">${esc(t("navEditHint", "Tick what the sidebar shows and move it to its place. This changes only this browser. Tabs that are switched off for everybody or by your role are not listed."))}</p>
      <div id="z9-nav-picks" data-i18n-skip></div>
      <div><button type="button" class="btn xs" id="z9-nav-reset">${esc(t("resetDefault", "Reset to Default"))}</button></div>`);
    const picks = win.querySelector("#z9-nav-picks");
    const shownIn = (box) => [...box.querySelectorAll("[data-row]")].map((r) => r.dataset.row).filter((id) => isOn(byId(`tab-${id}`)));
    const draw = () => {
      const boxes = [...nav.querySelectorAll("[data-group]")].filter((box) => shownIn(box).length);
      picks.innerHTML = boxes.map((box, i) => {
        const ids = shownIn(box), gid = box.dataset.group;
        return row(gid, GROUPS.find(([id]) => id === gid)[1](), false, i === 0, i === boxes.length - 1)
          + ids.map((id, n) => row(id, nameOf(byId(`tab-${id}`)), true, n === 0, n === ids.length - 1)).join("");
      }).join("");
    };
    draw();
    picks.addEventListener("change", (e) => toggle(menu.hidden, e.target.dataset.pick));
    picks.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-move]");
      if (!btn) return;
      const { id, move } = btn.dataset, step = Number(move);
      const own = nav.querySelector(`[data-group="${id}"]`) || nav.querySelector(`[data-row="${id}"]`);
      const attr = own.dataset.group ? "group" : "row";
      const all = [...own.parentElement.children].map((el) => el.dataset[attr]);
      const seen = all.filter((x) => (attr === "row" ? isOn(byId(`tab-${x}`)) : shownIn(nav.querySelector(`[data-group="${x}"]`)).length));
      const other = seen[seen.indexOf(id) + step];
      all.splice(all.indexOf(id), 1);
      all.splice(all.indexOf(other) + (step > 0 ? 1 : 0), 0, id);
      menu.order = [...menu.order.filter((x) => !all.includes(x)), ...all];
      save();
      arrange();
      draw();
      const again = [...picks.querySelectorAll(`[data-id="${id}"]`)];
      (again.find((b) => b.dataset.move === move && !b.disabled) || again.find((b) => !b.disabled))?.focus();
    });
    win.querySelector("#z9-nav-reset").addEventListener("click", () => {
      Object.assign(menu, { order: [], hidden: [], closed: [], open: {} });
      save();
      arrange();
      draw();
    });
  }
  const arrange = () => { place(); refresh(); };

  function show(on) {
    if (on === Boolean(watch)) return;
    if (!on) {
      watch.disconnect();
      watch = null;
      window.Z9SidebarPages.leave();
      const { S, pickCustomer } = window.Z9RmmStore;
      if (S.siteFilter) pickCustomer(S.custFilter); // the top bar has a list of customers, but not of their sites
      const bar = document.querySelector(".tab-group");
      const rank = (id) => { const i = TOP_BAR.indexOf(id); return i < 0 ? 99 : i; };
      buttons().sort((a, b) => rank(idOf(a)) - rank(idOf(b))).forEach((b) => { b.removeAttribute("aria-current"); bar.appendChild(b); });
      nav.remove();
      byId("z9-sidebar-fold").hidden = true;
      window.dispatchEvent(new Event("resize"));
      return;
    }
    if (!nav) build();
    byId("z9-sidebar-fold").hidden = false;
    document.body.prepend(nav);
    window.Z9SidebarPages.enter();
    // Tabs come and go through their classes, through style rules in the head, and through buttons that are added later.
    watch = new MutationObserver(soon);
    watch.observe(nav, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["class", "style"] });
    watch.observe(document.head, { childList: true, subtree: true, characterData: true });
    watch.observe(document.querySelector(".tab-group"), { childList: true });
    place();
    layout();
  }

  // For the tour: the row of a tab, with its heading open.
  function reveal(btn) {
    const gid = nav?.contains(btn) && btn.closest("[data-group]")?.dataset.group;
    if (gid && menu.closed.includes(gid)) toggle(menu.closed, gid);
    btn?.scrollIntoView?.({ block: "nearest" });
  }

  small.addEventListener("change", () => { over = false; if (watch) layout(); });
  const closeOver = () => { if (over && watch) { over = false; layout(); } };
  window.addEventListener("keydown", (e) => { if (e.key === "Escape") closeOver(); });
  document.addEventListener("mousedown", (e) => { if (over && !nav.contains(e.target) && !byId("z9-sidebar-fold").contains(e.target)) closeOver(); });
  for (const name of ["z9:tab", "z9:subpage", "z9:page-loaded", "z9:customer"]) window.addEventListener(name, soon);
  window.addEventListener("z9:langchange", () => { if (watch) { nav.setAttribute("aria-label", t("navTitle", "Main menu")); layout(); } });

  window.Z9Sidebar = { show, edit, reveal };
})();
