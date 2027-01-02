/* Z9 Control Center — The CMDB items that a ticket is about: on the page of a ticket, on the page for a new one, and a new ticket that starts from an
 * item. Below them are the incidents that name the ticket (they are linked in the incident log). */
(() => {
  "use strict";

  const { t, esc, ico, press, askServer, serverText } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  const Pick = window.Z9CmdbPick;
  const head = (text) => `<span class="hint" style="margin:0;font-size:11.5px">${esc(text)}</span>`;

  const list = (items) => items.map((x) => `<div style="display:flex;gap:4px;align-items:center"><button type="button" class="btn xs" data-cmdb-item="${esc(x.key)}" data-i18n-skip style="flex:1;min-width:0;text-align:start;justify-content:flex-start;white-space:normal">${ico("database", 12)} ${esc(x.name)}</button>
    <button type="button" class="btn xs" data-item-off="${esc(x.key)}" title="${esc(t("quarRelease", "Remove"))}" aria-label="${esc(`${t("quarRelease", "Remove")}: ${x.name}`)}" style="padding:2px 5px">${ico("close", 11, true)}</button></div>`).join("");
  const block = (items) => `<div data-items class="z9-in-cmdb" style="display:flex;flex-direction:column;gap:5px;font-size:12px">${head(t("cmdbItems", "Configuration items"))}${list(items)}
    <button type="button" class="btn xs" data-item-add style="align-self:flex-start">${ico("plus", 12)} ${esc(t("cmdbAttach", "Attach item"))}</button></div>`;

  // Items of another customer are not offered.
  const pick = (customerId, items, onPick) => Pick.item(t("cmdbAttach", "Attach item"), (i) => items.every((x) => x.key !== i.key) && !(customerId && i.customerId && i.customerId !== customerId), onPick);

  function side(tk, d) {
    const incidents = (d.incidents[tk.id] || []).map((x) => `<button type="button" class="btn xs" data-open-incidents style="text-align:start;justify-content:flex-start;white-space:normal;${x.status === "resolved" ? "opacity:.7" : ""}" data-i18n-skip>${ico("alert", 12)} ${esc(serverText(x.titleKey, x.title, x.titleParams))}</button>`).join("");
    return block(tk.items || []) + (incidents ? `<div style="display:flex;flex-direction:column;gap:5px;font-size:12px">${head(t("cmdbIncidents", "Incidents"))}${incidents}</div>` : "");
  }

  function bind(box, tk, d) {
    const send = async (change) => { await askServer("/api/v57/tickets/items", { id: tk.id, ...change }); await d.again(); };
    press(box.querySelector("[data-item-add]"), () => pick(tk.customer_id, tk.items || [], (i) => send({ add: [i.key] })));
    box.querySelectorAll("[data-item-off]").forEach((b) => press(b, () => send({ remove: [b.dataset.itemOff] })));
    box.querySelectorAll("[data-open-incidents]").forEach((b) => b.addEventListener("click", () => {
      document.getElementById("v60-ent-modal")?.remove();
      document.getElementById("tab-audit").click();
    }));
  }

  // For the page of a new ticket: typed.items are the items it will have.
  function bindNew(box, typed, redraw) {
    press(box.querySelector("[data-item-add]"), () => pick(typed.customer_id, typed.items, (i) => { typed.items = [...typed.items, { key: i.key, name: i.name, customerId: i.customerId || "" }]; redraw(); }));
    box.querySelectorAll("[data-item-off]").forEach((b) => b.addEventListener("click", () => { typed.items = typed.items.filter((x) => x.key !== b.dataset.itemOff); redraw(); }));
  }

  Desk.cmdb = { side, bind, block, bindNew };
})();
