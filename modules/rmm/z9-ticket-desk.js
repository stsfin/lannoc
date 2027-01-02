/* Z9 Control Center — The ticket desk: loads the tickets and shows the list (z9-ticket-list.js), one ticket (z9-ticket-view.js) or the page for
 * a new one (z9-ticket-new.js). Here is also what these share: queues, states, people, and the question for the reason of closing. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, subpages, tellSubpage } = window.Z9Core;
  const People = window.Z9People;
  const { S, isPicked, refreshRmmCoreCache } = window.Z9RmmStore;

  const views = {}; // list, ticket, new: each is (box, data, fresh)
  const drafts = new Map(); // ticket id -> the text that was written there and not sent
  let queue = "all";
  let place = { view: "list", id: "" };
  let wanted = null; // the place to open first, for a box that is not there yet
  let shownIn = null; // the box of the last drawing
  let round = 0;
  let askedCustomers = false;

  const STATES = () => ({ open: t("spStateOpen", "Open"), in_progress: t("searchAllStInProgress", "In Progress"), pending: t("tktPending", "Waiting"), resolved: t("spStateResolved", "Resolved"), closed: t("spStateClosed", "Closed") });
  const PRIORITIES = () => ({ low: t("mobPrLow", "Low"), medium: t("mobPrMed", "Medium"), high: t("mobPrHigh", "High"), critical: t("mobPrCrit", "Critical") });
  const REASONS = () => ({ solved: t("tktReasonSolved", "Solved"), no_reply: t("tktReasonNoReply", "The customer did not reply"), duplicate: t("tktReasonDup", "Duplicate"), spam: t("tktReasonSpam", "Spam"), not_ours: t("tktReasonNotOurs", "Not for us") });
  // How a ticket came in: its icon and name.
  const WAYS = () => ({
    phone: ["phoneIncoming", t("tktViaPhone", "They called")], call: ["phoneOutgoing", t("tktViaCall", "We called")], person: ["user", t("tktViaPerson", "In person")], email: ["mail", t("setCatEmail", "Email")],
    tray: ["monitor", t("tktViaTray", "Tray icon")], portal: ["globe", t("cpTitle", "Customer Portal")], alert: ["bell", t("epListFltAlerts", "Alerts")], flow: ["zap", t("searchAllGrpFlows", "Automation Flows")],
    helpdesk: ["link", t("tktHelpdesk", "Helpdesk")], other: ["ticket", t("tktViaOther", "Other")],
  });
  const wayIcon = (tk) => { const [icon, name] = WAYS()[tk.way_in] || WAYS().other; return `<span title="${esc(name)}" aria-label="${esc(name)}" role="img" style="display:inline-flex">${ico(icon, 14, true)}</span>`; };

  const isDone = (tk) => ["resolved", "closed"].includes(tk.status);
  const me = () => window.Z9UserMenu.account();
  const isMine = (tk) => Boolean(tk.assignee && me()) && [me().username, me().displayName].some((n) => String(n || "").toLowerCase() === tk.assignee.toLowerCase());
  const inQueue = (tk, q = queue) => (q === "all" ? true : q === "mine" ? isMine(tk) && !isDone(tk) : q === "unassigned" ? !tk.assignee && !isDone(tk) : (tk.status || "open") === q);
  const queues = () => [["dashboard", t("epPageTabOverview", "Overview")], ["all", t("tktAll", "All tickets")], ["mine", t("tktMine", "My tickets")], ["unassigned", t("unassignedWord", "Unassigned")], ...Object.entries(STATES())];

  // The buttons of the queues, with how many tickets are in each.
  const nav = (d) => `<nav aria-label="${esc(t("tktQueue", "Queue"))}" style="display:flex;flex-wrap:wrap;gap:4px">
    ${queues().map(([id, label]) => `<button type="button" class="btn xs ${id === queue ? "primary" : ""}" data-queue="${id}" ${id === queue ? 'aria-current="page"' : ""} style="gap:6px"><span>${esc(label)}</span>${id === "dashboard" ? "" : `<span style="opacity:.75">${d.tickets.filter((tk) => inQueue(tk, id)).length}</span>`}</button>`).join("")}</nav>`;
  const bindNav = (box, d, left = () => {}) => box.querySelectorAll("[data-queue]").forEach((b) => b.addEventListener("click", () => { queue = b.dataset.queue; left(); d.again(true); }));

  // A helpdesk that is connected writes as psa:<its name>, and somebody from outside as mail:<address>, portal:<name> or tray:<user>.
  const FROM = { mail: "mail", portal: "globe", tray: "monitor" };
  const isOutside = (name) => /^(mail|portal|tray):./.test(name || "");
  const who = (name) => {
    if (/^psa:/.test(name || "")) return esc(t("tktHelpdesk", "Helpdesk"));
    if (!isOutside(name)) return People.tag(name);
    const [kind, rest] = [name.slice(0, name.indexOf(":")), name.slice(name.indexOf(":") + 1)];
    return `<span data-i18n-skip style="display:inline-flex;align-items:center;gap:4px">${ico(FROM[kind], 13, true)}${esc(rest)}</span>`;
  };

  // Whether a ticket has all these words.
  const matches = (tk, words) => {
    const text = `${tk.id} ${tk.title} ${tk.customer_name || ""} ${tk.site || ""} ${tk.assignee || ""} ${tk.requester_email || ""} ${tk.hostname || ""} ${tk.created_by || ""} ${(tk.tags || []).join(" ")}`.toLowerCase();
    return words.toLowerCase().split(/\s+/).every((w) => text.includes(w));
  };

  // <option>s of the people who can work on a ticket: the accounts that are on, and whoever has it already (a helpdesk may name others).
  function assigneeOptions(people, current = "") {
    const now = current.toLowerCase();
    const known = now ? people.find((p) => p.names.some((n) => String(n).toLowerCase() === now)) : null;
    const names = people.filter((p) => p.active || p === known).map((p) => [p === known ? current : p.username, p.displayName || p.username]);
    if (current && !known) names.push([current, current]);
    return `<option value="">${esc(t("unassignedWord", "Unassigned"))}</option>${names.map(([v, label]) => `<option value="${esc(v)}" ${v === current ? "selected" : ""}>${esc(label)}</option>`).join("")}`;
  }
  const options = (all, current) => Object.entries(all).map(([v, label]) => `<option value="${esc(v)}" ${v === current ? "selected" : ""}>${esc(label)}</option>`).join("");
  const siteOptions = (customerId, current = "") => {
    const sites = [...new Set([...(S.customers.find((c) => c.id === customerId)?.sites || []), current].filter(Boolean))];
    return `<option value="">${esc(t("uiNone", "— No site —"))}</option>${sites.map((x) => `<option value="${esc(x)}" ${x === current ? "selected" : ""}>${esc(x)}</option>`).join("")}`;
  };

  // Asks why tickets are closed. Gives the reason, or "" when somebody thinks again.
  const askReason = (tickets) => new Promise((resolve) => {
    let reason = "";
    const { checklist } = window.Z9TicketDesk; // z9-ticket-checklist.js adds it
    const open = checklist.openText(tickets);
    window.Z9UI.openModal({
      title: t("tktCloseAs", "Close with a reason"), icon: "check", maxWidth: "420px",
      bodyHtml: `${open ? `<div style="color:var(--amber);margin-bottom:10px">${esc(open)}</div>` : ""}<label style="display:flex;flex-direction:column;gap:6px">${esc(t("slogReason", "Reason"))}<select data-reason>${options(REASONS(), "solved")}</select></label><div class="hint" style="margin-top:8px">${esc(t("tktReasonHint", "For spam and duplicates, the customer gets no e-mail."))}</div>`,
      footerHtml: `<button type="button" class="btn xs" data-no>${esc(t("cancelBtn", "Cancel"))}</button><button type="button" class="btn xs primary" data-yes>${esc(t("closeBtn", "Close"))}</button>`,
      onClose: () => resolve(reason),
      onMount: (bd, close) => {
        bd.querySelector("[data-no]").addEventListener("click", close);
        bd.querySelector("[data-yes]").addEventListener("click", () => { reason = bd.querySelector("[data-reason]").value; close(); });
        setTimeout(() => bd.querySelector("[data-reason]").focus(), 20);
      },
    });
  });

  async function render(box, again, fresh) {
    if (box !== shownIn) {
      shownIn = box;
      place = wanted || { view: "list", id: "" };
    }
    wanted = null;
    const mine = ++round;
    if (!S.customers.length && !askedCustomers) { askedCustomers = true; await refreshRmmCoreCache().catch(() => {}); }
    const [d, people] = await Promise.all([fetchJson("/api/v57/tickets"), People.load()]);
    if (mine !== round) return; // something else was opened meanwhile
    // Of the customer and site that are chosen in the sidebar or in RMM.
    const tickets = (d.tickets || []).filter((tk) => isPicked(tk.customer_id, S.siteFilter && tk.site ? tk.site : undefined));
    if (place.view === "ticket" && !(d.tickets || []).some((tk) => tk.id === place.id)) place = { view: "list", id: "" };
    const go = (view, id = "") => { place = { view, id }; box.scrollIntoView({ block: "start" }); return again(true); };
    await views[place.view === "list" && queue === "dashboard" ? "dashboard" : place.view](box, { tickets, all: d.tickets || [], people, tools: d.ai || {}, canMail: d.can_mail, templates: d.checklist_templates || [], incidents: d.incidents || {}, again, go, id: place.id, customer: S.customers.find((c) => c.id === S.custFilter) }, fresh);
    tellSubpage();
  }

  subpages.tickets = {
    list: () => queues().map(([id, label]) => ({ id, label })),
    current: () => queue,
    open: (id) => { queue = id; document.getElementById("tab-tickets").click(); },
  };

  // A browser asks before it closes a page with text in it.
  window.addEventListener("beforeunload", (e) => { if ([...drafts.values()].some((x) => x.trim())) e.preventDefault(); });

  window.Z9TicketDesk = {
    render, views, drafts, STATES, PRIORITIES, REASONS, WAYS, wayIcon, who, isOutside, isMine, isDone, inQueue, matches, nav, bindNav, assigneeOptions, siteOptions, options, askReason,
    getQueue: () => queue,
    change: (change) => postJson("/api/v57/tickets/update", change),
    place: () => place,
    openAt: (p) => { wanted = p; }, // for the next box
  };
  window.Z9OpsWindow.addTab("tickets", () => t("ticketTabTickets", "Ticket Desk"), render);
})();
