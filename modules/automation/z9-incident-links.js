/* Z9 Control Center — What an incident has to do with: its devices and items in the CMDB, its tickets, and a new ticket made from it. */
(() => {
  "use strict";

  const { t, esc, ico, press, postJson, serverText } = window.Z9Core;
  const Pick = window.Z9CmdbPick;
  const off = (what, id, name) => `<button type="button" class="btn xs" data-inc-off="${what}" data-ref="${esc(id)}" title="${esc(t("quarRelease", "Remove"))}" aria-label="${esc(`${t("quarRelease", "Remove")}: ${name}`)}" style="padding:2px 4px">${ico("close", 10, true)}</button>`;
  const pair = (html, more = "") => `<span class="${more}" style="display:inline-flex;gap:2px;align-items:center">${html}</span>`;

  // tickets: {number in the incident: {id, title, status}}, those that the account may see.
  function html(inc, tickets) {
    const nodes = (inc.affectedNodes || []).slice(0, 6).map((n) => `<button type="button" class="v24-pill" data-cmdb-item="device:${esc(n.id)}" style="font-size:10px;cursor:pointer" data-i18n-skip>${esc(n.label || n.id)}</button>`);
    const items = (inc.items || []).map((x) => pair(`<button type="button" class="btn xs" data-cmdb-item="${esc(x.key)}" data-i18n-skip>${ico("database", 11)} ${esc(x.name)}</button>${off("removeItem", x.key, x.name)}`, "z9-in-cmdb"));
    const linked = (inc.tickets || []).filter((id) => tickets[id]).map((id) => pair(`<button type="button" class="btn xs" data-inc-ticket="${esc(tickets[id].id)}" data-i18n-skip style="${["resolved", "closed"].includes(tickets[id].status) ? "opacity:.7" : ""}">${ico("ticket", 11)} ${esc(tickets[id].title)}</button>${off("removeTicket", id, tickets[id].title)}`));
    return `<div data-inc-links="${esc(inc.id)}" style="margin-top:6px;display:flex;gap:4px;flex-wrap:wrap;align-items:center">${[...nodes, ...items, ...linked].join("")}
      <button type="button" class="btn xs z9-in-cmdb" data-inc-item>${ico("plus", 11)} ${esc(t("cmdbAttach", "Attach item"))}</button>
      <button type="button" class="btn xs" data-inc-link>${ico("link", 11)} ${esc(t("tktLinkAdd", "Link a ticket"))}</button>
      <button type="button" class="btn xs" data-inc-make>${ico("ticket", 11)} ${esc(t("ticketCreateBtn", "Create ticket"))}</button></div>`;
  }

  function bind(list, incidents, again) {
    list.querySelectorAll("[data-inc-links]").forEach((box) => {
      const inc = incidents.find((x) => x.id === box.dataset.incLinks);
      const change = async (more) => { await postJson("/api/v28/incidents/link", { id: inc.id, ...more }); await again(); };
      box.querySelectorAll("[data-inc-off]").forEach((b) => press(b, () => change({ [b.dataset.incOff]: b.dataset.ref })));
      box.querySelectorAll("[data-inc-ticket]").forEach((b) => b.addEventListener("click", () => window.Z9TicketLink.go(b.dataset.incTicket)));
      press(box.querySelector("[data-inc-item]"), () => Pick.item(t("cmdbAttach", "Attach item"), (i) => (inc.items || []).every((x) => x.key !== i.key), (i) => change({ items: [i.key] })));
      press(box.querySelector("[data-inc-link]"), () => Pick.ticket((x) => !(inc.tickets || []).includes(x.id) && !x.merged_into, (x) => change({ ticket: x.id })));
      press(box.querySelector("[data-inc-make]"), async () => {
        const { ticket } = await postJson("/api/v28/incidents/ticket", { id: inc.id, title: serverText(inc.titleKey, inc.title, inc.titleParams) });
        await again();
        window.Z9TicketLink.go(ticket.id);
      });
    });
  }

  window.Z9IncidentLinks = { html, bind };
})();
