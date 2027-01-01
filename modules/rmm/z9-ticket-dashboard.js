/* Z9 Control Center — The overview of the ticket desk: my numbers beside the average, how tickets came in, and what happened last. */
(() => {
  "use strict";

  const { t, esc, ico, drawCard, fetchJson } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  const { S } = window.Z9RmmStore;
  let days = 30;

  const number = (n, more) => new Intl.NumberFormat(window.Z9I18n.getLang(), { maximumFractionDigits: 1, ...more }).format(n);
  // The largest unit that fits: 40 min, 3.5 hr, 2 days.
  const duration = (s) => {
    if (s === null) return "—";
    const [unit, size] = s < 5400 ? ["minute", 60] : s < 172800 ? ["hour", 3600] : ["day", 86400];
    return number(unit === "minute" ? Math.max(1, Math.round(s / size)) : s / size, { style: "unit", unit, unitDisplay: unit === "day" ? "long" : "short" });
  };

  const TILES = () => [
    ["answer", "mail", t("tktDashAnswer", "Time until the first answer")], ["have", "ticket", t("tktMine", "My tickets")], ["in_progress", "wrench", t("searchAllStInProgress", "In Progress")],
    ["overdue", "clock", t("tktDashLate", "Over their time limit")], ["done", "check", t("tktDashDone", "Completed")], ["reopened", "refresh", t("tktDashAgain", "Opened again")],
  ];
  const EVENTS = () => ({
    created: ["plus", t("mobNewTkt", "New ticket")], customer: ["user", t("tktEvCustomer", "The customer wrote")], answer: ["mail", t("tktEvAnswer", "Answer sent")], note: ["edit", t("tktEvNote", "Note added")],
    reopened: ["refresh", t("tktDashAgain", "Opened again")],
  });

  const panel = (head, html) => `<section style="flex:1 1 320px;min-width:0;padding:14px;border:1px solid var(--border);border-radius:12px"><h3 style="margin:0 0 12px;font-size:13px">${esc(head)}</h3>${html}</section>`;

  function tile([key, icon, label], n) {
    const show = key === "answer" ? duration : number;
    return `<div style="padding:12px 14px;border:1px solid var(--border);border-radius:12px;min-width:0">
      <div class="hint" style="margin:0;display:flex;gap:6px;align-items:center">${ico(icon, 13, true)}<span>${esc(label)}</span></div>
      <div style="font-size:26px;font-weight:600;line-height:1.35">${esc(show(n.mine[key]))}</div>
      <div class="hint" style="margin:0">${esc(t("tktDashAverage", "Average: {n}", { n: show(n.average[key]) }))}</div></div>`;
  }

  // One bar for each way, with its number beside it.
  function ways(n) {
    const all = Object.entries(n.ways), most = Math.max(...all.map(([, x]) => x), 1);
    return all.length ? all.map(([id, x]) => {
      const [icon, name] = Desk.WAYS()[id] || Desk.WAYS().other;
      return `<div style="display:grid;grid-template-columns:minmax(90px,130px) 1fr 34px;gap:10px;align-items:center;font-size:12px;padding:4px 0">
        <span style="display:flex;gap:6px;align-items:center;min-width:0">${ico(icon, 13, true)}<span>${esc(name)}</span></span>
        <span aria-hidden="true"><span style="display:block;height:12px;width:${(x / most) * 100}%;min-width:3px;background:var(--accent);border-radius:0 4px 4px 0"></span></span>
        <span style="text-align:end;font-variant-numeric:tabular-nums">${esc(number(x))}</span></div>`;
    }).join("") : `<div class="hint">${esc(t("ticketEmpty", "No tickets yet."))}</div>`;
  }

  function event(e) {
    const [icon, text] = EVENTS()[e.what] || ["ticket", Desk.STATES()[e.what] || e.what];
    return `<button type="button" data-open-tkt="${esc(e.id)}" style="all:unset;cursor:pointer;display:flex;gap:10px;padding:7px 0;border-top:1px solid var(--border);width:100%;box-sizing:border-box">
      <span style="color:var(--muted);padding-top:1px">${ico(icon, 14, true)}</span>
      <span style="min-width:0;flex:1"><span data-i18n-skip style="display:block;font-weight:600;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(e.title || e.id)}</span>
        <span class="hint" style="margin:0;display:flex;flex-wrap:wrap;gap:3px 10px;align-items:center"><span>${esc(text)}</span>${e.by && e.by !== "z9" ? Desk.who(e.by) : ""}<span>${esc(window.Z9I18n.formatDateTime(e.at) || "")}</span></span></span></button>`;
  }

  Desk.views.dashboard = async (box, d, fresh) => {
    const n = await fetchJson(`/api/v57/tickets/dashboard?${new URLSearchParams({ days, customer: S.custFilter || "", site: S.siteFilter || "" })}`);
    if (Desk.getQueue() !== "dashboard" || Desk.place().view !== "list") return; // something else was opened meanwhile
    drawCard(box, `<div style="display:flex;flex-direction:column;gap:12px">${Desk.nav(d)}
      <label style="display:inline-flex;gap:8px;align-items:center;font-size:12px;align-self:flex-start">${esc(t("tktDashPeriod", "Period"))}
        <select id="tkt-days">${[7, 30, 90].map((x) => `<option value="${x}" ${x === days ? "selected" : ""}>${esc(number(x, { style: "unit", unit: "day", unitDisplay: "long" }))}</option>`).join("")}</select></label>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:10px">${TILES().map((x) => tile(x, n)).join("")}</div>
      <div class="hint" style="margin:0">${esc(t("tktDashHint", "The large number is yours. The average is that of everybody who has tickets ({n}).", { n: n.people }))}</div>
      <div style="display:flex;flex-wrap:wrap;gap:12px;align-items:flex-start">${panel(t("tktVia", "How it came in"), ways(n))}${panel(t("tktDashLast", "What happened last"), n.events.map(event).join("") || `<div class="hint">${esc(t("ticketEmpty", "No tickets yet."))}</div>`)}</div>
    </div>`, fresh);
    Desk.bindNav(box, d);
    box.querySelector("#tkt-days").addEventListener("change", (e) => { days = Number(e.target.value); d.again(true); });
    box.querySelectorAll("[data-open-tkt]").forEach((b) => b.addEventListener("click", () => d.go("ticket", b.dataset.openTkt)));
  };
})();
