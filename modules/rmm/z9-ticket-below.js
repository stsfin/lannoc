/* Z9 Control Center — Below the field of a ticket: the signature that an e-mail from here gets. It is made by z9_ticket_signature.py. */
(() => {
  "use strict";

  const { t, fetchJson, authHeaders } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  let html = null; // asked for once, and again when somebody changes it
  window.addEventListener("z9:ticket-signature", () => { html = null; });
  window.addEventListener("z9:signed-in", () => { html = null; });

  async function show(place) {
    if (!place) return;
    html ??= fetchJson("/api/v57/tickets/signature", { headers: authHeaders() }).then((r) => r.html, () => { html = null; return ""; });
    const source = await html;
    if (!source) return;
    const frame = document.createElement("iframe"); // where nothing can run, and the colors are those of the e-mail
    frame.setAttribute("sandbox", "");
    frame.title = t("tktSign", "E-mail signature for tickets");
    frame.style.cssText = "width:100%;height:110px;border:1px solid var(--border);border-radius:6px;background:#fff";
    frame.srcdoc = source;
    place.replaceChildren(frame);
    place.hidden = false;
  }

  Desk.signature = { show };
})();
