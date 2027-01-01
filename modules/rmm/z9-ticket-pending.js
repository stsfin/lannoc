/* Z9 Control Center — A ticket that waits: the date on which it comes back or closes by itself. */
(() => {
  "use strict";

  const { t, esc, toast, trMsg, askServer } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  const waits = (tk) => tk.status === "pending";

  // The time as a field of the browser writes it: in the zone of this person.
  const local = (iso) => { const at = new Date(iso); return iso && !Number.isNaN(at.getTime()) ? new Date(at - at.getTimezoneOffset() * 60000).toISOString().slice(0, 16) : ""; };
  const until = (tk) => (waits(tk) && tk.pending_until ? t("tktPendBadge", "until {when}", { when: window.Z9I18n.formatDateTime(tk.pending_until) }) : "");

  function side(tk) {
    if (!waits(tk)) return "";
    const label = (name, html) => `<label style="display:flex;flex-direction:column;gap:3px;font-size:11.5px;flex:1 1 130px"><span class="hint" style="margin:0">${esc(name)}</span>${html}</label>`;
    return `<div data-pending style="display:flex;gap:6px;flex-wrap:wrap">
      ${label(t("tktPendUntil", "Waits until"), `<input type="datetime-local" id="tkt-pend-until" value="${esc(local(tk.pending_until))}" min="${esc(local(Date.now()))}" />`)}
      ${label(t("tktPendThen", "Then"), `<select id="tkt-pend-then">${Desk.options({ open: t("tktPendOpen", "Open it again"), close: t("tktPendClose", "Close it") }, tk.pending_then || "open")}</select>`)}</div>`;
  }

  function bind(box, tk, d) {
    const date = box.querySelector("#tkt-pend-until"), then = box.querySelector("#tkt-pend-then");
    const save = async () => {
      if (date.value === local(tk.pending_until) && (!date.value || then.value === tk.pending_then)) return;
      try {
        await askServer("/api/v57/tickets/pending", { id: tk.id, until: date.value ? new Date(date.value).toISOString() : "", then: then.value });
        toast(t("commonSaved", "Saved"), "ok");
        date.defaultValue = date.value; // no longer something typed that a redraw has to keep
        [...then.options].forEach((o) => { o.defaultSelected = o.selected; });
        await d.again();
      } catch (e) { toast(trMsg(e.message), "err"); }
    };
    // "change" comes with every digit that is typed, so the date is saved when the field is left.
    date?.addEventListener("blur", save);
    then?.addEventListener("change", save);
  }

  Desk.pending = { side, bind, until };
})();
