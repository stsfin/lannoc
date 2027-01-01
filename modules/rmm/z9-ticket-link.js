/* Z9 Control Center — The address of a ticket: /tickets/<number> leads to /?ticket=<number>, and this opens it, after the sign-in if one is needed. */
(() => {
  "use strict";

  const { t, toast } = window.Z9Core;
  const getAuthToken = () => window.Z9Page.getAuthToken();
  const KEY = "z9_open_ticket"; // a sign-in loads the page anew, and single sign-on comes back without the number
  let wanted = new URLSearchParams(location.search).get("ticket") || "";
  try {
    if (wanted) {
      sessionStorage.setItem(KEY, wanted);
      history.replaceState(null, "", location.pathname); // loading the page again later is not to open it again
    } else wanted = sessionStorage.getItem(KEY) || "";
  } catch (_) { /* no storage: it works without a sign-in only */ }

  const go = (id) => window.Z9Features.open("sidebar", () => window.Z9TicketPage.openTicket(id));

  async function open() {
    const door = await window.Z9Core.fetchJson("/api/v37/security/require-login", { headers: window.Z9Core.authHeaders() }).catch(() => null);
    if (!door || (door.requireLogin && !door.authenticated)) return false; // a locked page has a session, but shows nothing yet
    const res = await window.Z9Page.authFetch("/api/v57/tickets").catch(() => null);
    if (!res?.ok) return false;
    const { tickets = [] } = await res.json();
    try { sessionStorage.removeItem(KEY); } catch (_) { /* nothing was kept */ }
    const found = tickets.find((tk) => tk.id.toLowerCase() === wanted.toLowerCase());
    if (found) go(found.id);
    else toast(t("tktLinkNone", "Ticket {id} is not there, or your account may not see it.", { id: wanted }), "err");
    return true;
  }

  // Without a sign-in the server refuses. Then it waits until there is another one.
  async function start() {
    const token = getAuthToken();
    if (await open()) return;
    const timer = setInterval(() => { if (getAuthToken() !== token) { clearInterval(timer); start(); } }, 1000);
  }
  if (wanted) window.addEventListener("load", () => setTimeout(start, 500));

  window.Z9TicketLink = {
    go,
    isOpening: () => Boolean(wanted),
    address: (id) => `${location.origin}/tickets/${id}`,
  };
})();
