/* Z9 Control Center — Ticketing as a page of its own, for the sidebar. The ticket desk itself is z9-ticket-desk.js. */
(() => {
  "use strict";

  const { t, esc, tabView } = window.Z9Core;
  const byId = (id) => document.getElementById(id);
  const isOpen = () => byId("tickets-view")?.classList.contains("hidden") === false;

  function hide() {
    byId("tickets-view")?.classList.add("hidden");
    byId("tab-tickets")?.classList.remove("active");
  }

  // Every click on the button leads to the list. A ticket that somebody is in stays open when only the language changes.
  function openList() {
    window.Z9TicketDesk?.openAt(null);
    open();
  }
  function openTicket(id) {
    window.Z9Features.open("ops", () => {
      const sidebar = byId("tab-tickets")?.classList.contains("hidden") === false;
      window.Z9TicketDesk.openAt({ view: "ticket", id });
      if (sidebar) open();
      else window.Z9OpsWindow.open("tickets");
    });
  }

  async function open() {
    window.Z9MspDashboard.hide();
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.id === "tab-tickets"));
    ["map-subbar", "map-view", "table-view", "rack-view", "ipam-view", "zigbee-view", "services-view", "campus-view", "stats-view", "audit-view", "flows-view", "rmm-view", "tools-view", "settings-view"]
      .forEach((id) => byId(id)?.classList.add("hidden"));
    const view = byId("tickets-view");
    view.classList.remove("hidden");
    if (await window.Z9Features.loadInto(view, "ops", open)) draw();
  }

  function draw() {
    const view = byId("tickets-view");
    view.innerHTML = `<div hidden></div><div style="max-width:1400px;margin:0 auto"></div>`;
    tabView(view.firstElementChild, view.lastElementChild, [{ id: "tickets", name: () => t("ticketTabTickets", "Ticket Desk"), render: window.Z9TicketDesk.render }], "tickets");
  }

  // The button exists only with the sidebar: the top bar has the ticket desk in the window Enterprise Ops.
  function enter() {
    if (!byId("tab-tickets")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "tab-btn";
      btn.id = "tab-tickets";
      btn.addEventListener("click", openList);
      document.querySelector(".tab-group").appendChild(btn);
      const view = document.createElement("div");
      view.id = "tickets-view";
      view.className = "table-view hidden";
      byId("tools-view").after(view);
    }
    byId("tab-tickets").classList.remove("hidden");
    name();
  }
  function leave() {
    if (isOpen()) byId("tab-map").click();
    byId("tab-tickets")?.classList.add("hidden");
  }
  const name = () => { const btn = byId("tab-tickets"); if (btn) btn.innerHTML = esc(t("mobTabTickets", "Tickets")); };

  document.addEventListener("click", (e) => {
    const tab = e.target.closest?.(".tab-btn");
    if (tab && tab.id !== "tab-tickets") hide();
  }, true);
  window.addEventListener("z9:tab", hide); // a link that opens another tab
  window.addEventListener("z9:langchange", () => { name(); if (isOpen()) { window.Z9TicketDesk?.openAt(window.Z9TicketDesk.place()); open(); } });
  window.addEventListener("z9:customer", () => { if (isOpen()) open(); });

  window.Z9TicketPage = { enter, leave, openTicket };
})();
