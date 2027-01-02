/* Z9 Control Center — A page that only the sidebar has, such as Tickets, Knowledge Base and CMDB. With the top bar, the same content is in a window.
 * Each page is a button "tab-ID" and a view "ID-view". The sidebar calls enter() and leave() when it comes and goes. */
(() => {
  "use strict";

  const { t, esc, tabView } = window.Z9Core;
  const byId = (id) => document.getElementById(id);
  const pages = [];
  const VIEWS = ["map-subbar", "map-view", "table-view", "rack-view", "ipam-view", "zigbee-view", "services-view", "campus-view", "stats-view", "audit-view", "flows-view", "rmm-view", "tools-view", "settings-view"];

  // name: () => the text of the button. feature: whose scripts it needs (z9-feature-loader.js). render: (box, again, fresh). onClick: before the page opens by its button. onLang: before it is drawn in another language.
  function add({ id, name, feature = "ops", render, onClick, onLang }) {
    const tab = () => byId(`tab-${id}`), view = () => byId(`${id}-view`);
    const isOpen = () => view()?.classList.contains("hidden") === false;
    const hide = () => { view()?.classList.add("hidden"); tab()?.classList.remove("active"); };
    const label = () => { if (tab()) tab().innerHTML = esc(name()); };

    async function open() {
      window.Z9MspDashboard.hide();
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === tab()));
      VIEWS.forEach((x) => byId(x)?.classList.add("hidden"));
      pages.forEach((p) => { if (p !== page) p.hide(); });
      view().classList.remove("hidden");
      if (!(await window.Z9Features.loadInto(view(), feature, open))) return;
      view().innerHTML = `<div hidden></div><div style="max-width:1400px;margin:0 auto"></div>`;
      tabView(view().firstElementChild, view().lastElementChild, [{ id, name, render }], id);
    }

    function enter() {
      if (!tab()) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "tab-btn";
        btn.id = `tab-${id}`;
        btn.addEventListener("click", () => { onClick?.(); open(); });
        document.querySelector(".tab-group").appendChild(btn);
        const box = document.createElement("div");
        box.id = `${id}-view`;
        box.className = "table-view hidden";
        byId("tools-view").after(box);
      }
      tab().classList.remove("hidden");
      label();
    }
    function leave() {
      if (isOpen()) byId("tab-map").click();
      tab()?.classList.add("hidden");
    }

    document.addEventListener("click", (e) => {
      const other = e.target.closest?.(".tab-btn");
      if (other && other !== tab()) hide();
    }, true);
    window.addEventListener("z9:tab", hide); // a link that opens another tab
    window.addEventListener("z9:langchange", () => { label(); if (isOpen()) { onLang?.(); open(); } });
    window.addEventListener("z9:customer", () => { if (isOpen()) open(); });

    const page = { enter, leave, hide, open, isThere: () => tab()?.classList.contains("hidden") === false };
    pages.push(page);
    return page;
  }

  window.Z9SidebarPages = { add, enter: () => pages.forEach((p) => p.enter()), leave: () => pages.forEach((p) => p.leave()) };
})();
