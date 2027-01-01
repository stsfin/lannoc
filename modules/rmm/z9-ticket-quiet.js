/* Z9 Control Center — "Don't send notifications to the customer": a ticket about which Z9 sends the customer nothing by itself. */
(() => {
  "use strict";

  const { t, esc, toast, trMsg } = window.Z9Core;
  const Desk = window.Z9TicketDesk;

  const check = (on) => `<label class="chk" style="font-size:12px"><input type="checkbox" data-quiet ${on ? "checked" : ""} /><span>${esc(t("tktQuiet", "Don't send notifications to the customer"))}</span></label>`;

  // At the side of a ticket, below the address that the notifications would go to.
  const side = (tk) => (tk.requester_email && !Desk.isDone(tk) ? check(tk.no_mail) : "");

  function bind(box, tk) {
    const el = box.querySelector("[data-quiet]");
    el?.addEventListener("change", async () => {
      el.disabled = true;
      try {
        await Desk.change({ id: tk.id, no_mail: el.checked });
        el.defaultChecked = el.checked;
        toast(t("commonSaved", "Saved"), "ok");
      } catch (e) {
        el.checked = !el.checked;
        toast(trMsg(e.message), "err");
      }
      el.disabled = false;
    });
  }

  Desk.quiet = { check, side, bind };
})();
