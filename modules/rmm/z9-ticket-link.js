/* Z9 Control Center — The address of a ticket: /tickets/<number> leads to /?ticket=<number>, and this opens it, after the sign-in if one is needed. */
(() => {
  "use strict";

  const { t, toast } = window.Z9Core;
  const go = (id) => window.Z9Features.open("sidebar", () => window.Z9TicketPage.openTicket(id));

  const { Z9LinkOpener } = window;
  const opening = Z9LinkOpener.open("ticket", async (wanted) => {
    const res = await window.Z9Page.authFetch("/api/v57/tickets").catch(() => null);
    if (!res?.ok) return false;
    const { tickets = [] } = await res.json();
    const found = tickets.find((tk) => tk.id.toLowerCase() === wanted.toLowerCase());
    if (found) go(found.id);
    else toast(t("tktLinkNone", "Ticket {id} is not there, or your account may not see it.", { id: wanted }), "err");
    return true;
  });

  window.Z9TicketLink = {
    go,
    isOpening: () => opening,
    address: (id) => `${location.origin}/tickets/${id}`,
  };
})();
