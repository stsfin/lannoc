/* Z9 Control Center — Ticketing as a page of its own, for the sidebar. The ticket desk itself is z9-ticket-desk.js. */
(() => {
  "use strict";

  const { t } = window.Z9Core;
  const page = window.Z9SidebarPages.add({
    id: "tickets",
    name: () => t("mobTabTickets", "Tickets"),
    render: (...args) => window.Z9TicketDesk.render(...args),
    // Every click on the button leads to the list. A ticket that somebody is in stays open when only the language changes.
    onClick: () => window.Z9TicketDesk?.openAt(null),
    onLang: () => window.Z9TicketDesk?.openAt(window.Z9TicketDesk.place()),
  });

  const openAt = (place, before = () => {}) => window.Z9Features.open("ops", () => {
    const Desk = window.Z9TicketDesk;
    before(Desk);
    Desk.openAt(place);
    if (page.isThere()) page.open();
    else window.Z9OpsWindow.open("tickets");
  });
  const openTicket = (id) => openAt({ view: "ticket", id });
  // from: what the page for a new ticket begins with, such as {customer_id, items: [{key, name}]}.
  const newTicket = (from) => openAt({ view: "new", id: "" }, (Desk) => Desk.startNew(from));

  window.Z9TicketPage = { openTicket, newTicket };
})();
