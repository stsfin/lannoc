/* Z9 Control Center — The page for a new ticket: how it came in, whose it is, and what it is about. Beside it are the open tickets of the customer, so
 * that none is opened twice. What was typed stays until the ticket is made or the text is thrown away. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, askServer, serverText, drawCard, press } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  const Editor = window.Z9TextEditor;
  const { S, custOptions } = window.Z9RmmStore;
  const EMPTY = { source: "phone", customer_id: "", site: "", agent_id: "", requester_email: "", title: "", description: "", html: "", priority: "medium", assignee: "", checklist: "", no_mail: false, items: [] };
  let typed = null; // what stands on the page

  // The ways a technician can choose. "email": the ticket starts with an e-mail from us.
  const SOURCES = () => ({ phone: t("tktViaPhone", "They called"), call: t("tktViaCall", "We called"), person: t("tktViaPerson", "In person"), email: t("tktViaWrite", "We write an e-mail") });
  const draftText = () => (typed ? `${typed.title}${typed.description}` : "");

  // A ticket that starts from somewhere else, such as an item of the CMDB. A text that somebody was writing is not thrown away for it.
  let start = null;
  Desk.startNew = (from) => {
    if (typed && !draftText().trim()) typed = null;
    start = from;
  };

  Desk.views.new = (box, d, fresh) => {
    if (!typed) typed = { ...EMPTY, customer_id: d.customer?.id || "", site: d.customer ? S.siteFilter : "", assignee: window.Z9UserMenu.account()?.username || "", ...start };
    else if (start) typed.items = [...typed.items, ...start.items.filter((x) => typed.items.every((y) => y.key !== x.key))];
    start = null;
    const field = (label, html, wide) => `<label style="display:flex;flex-direction:column;gap:4px;font-size:12px${wide ? ";grid-column:1/-1" : ""}"><span>${esc(label)}</span>${html}</label>`;
    const input = (name, more = "") => `<input type="text" data-new="${name}" value="${esc(typed[name])}" ${more} />`;
    const select = (name, html) => `<select data-new="${name}">${html}</select>`;
    const agents = S.agents.filter((a) => !a.revoked && (!typed.customer_id || a.customer_id === typed.customer_id) && (!typed.site || !a.site || a.site === typed.site))
      .sort((a, b) => String(a.hostname).localeCompare(String(b.hostname)));
    const theirs = typed.customer_id ? d.all.filter((tk) => tk.customer_id === typed.customer_id && !Desk.isDone(tk)) : [];
    const sends = typed.source === "email";
    drawCard(box, `
      <div style="display:flex;gap:8px;align-items:center;margin-bottom:10px"><button type="button" class="btn xs" data-back>${ico("arrowLeft", 13)} ${esc(t("tktAll", "All tickets"))}</button><h3 style="margin:0;font-size:16px">${esc(t("mobNewTkt", "New ticket"))}</h3></div>
      <div style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start">
        <div class="settings-card" style="flex:999 1 420px;min-width:0;margin:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(200px,100%),1fr));gap:12px">
          ${field(t("tktVia", "How it came in"), select("source", Desk.options(SOURCES(), typed.source)))}
          ${field(t("tktRequester", "E-mail address of the customer"), input("requester_email", 'inputmode="email" maxlength="254"'))}
          ${field(t("commonCustomer", "Customer"), select("customer_id", custOptions(typed.customer_id)))}
          ${field(t("commonSite", "Site"), select("site", Desk.siteOptions(typed.customer_id, typed.site)))}
          ${field(t("commonRmmColEndpoint", "Endpoint"), select("agent_id", `<option value="">—</option>${agents.map((a) => `<option value="${esc(a.agent_id)}" ${a.agent_id === typed.agent_id ? "selected" : ""}>${esc(a.hostname || a.agent_id)}</option>`).join("")}`))}
          ${field(t("flowBlkCfgPriority", "Priority"), select("priority", Desk.options(Desk.PRIORITIES(), typed.priority)))}
          ${field(t("tktAssigned", "Assigned to"), select("assignee", Desk.assigneeOptions(d.people, typed.assignee)))}
          ${d.templates.length ? field(t("tktList", "Checklist"), select("checklist", `<option value="">—</option>${Desk.checklist.templateOptions(d, typed.checklist)}`)) : ""}
          ${field(t("flowBlkCfgTitle", "Title"), input("title", 'maxlength="180"'), true)}
          ${field(t("bizUserGroupDescPh", "Description"), Editor.field({ id: "tkt-new-text", label: t("bizUserGroupDescPh", "Description"), rows: 8 }), true)}
          <div style="grid-column:1/-1;display:flex;flex-direction:column;gap:6px;align-items:flex-start">${Desk.files.button()}${Desk.files.place()}</div>
          <div style="grid-column:1/-1">${Desk.cmdb.block(typed.items)}</div>
          <div style="grid-column:1/-1">${Desk.quiet.check(typed.no_mail)}</div>
          ${sends && !d.canMail ? `<div class="hint" style="grid-column:1/-1;margin:0;color:var(--amber)">${esc(t("tktMailErrSetUp", "E-mail is not set up yet (Settings, Email)."))}</div>` : ""}
          <div style="grid-column:1/-1;display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap">
            <button type="button" class="btn xs" data-discard ${draftText().trim() ? "" : "hidden"}>${esc(t("tktDiscard", "Discard text"))}</button>
            <button type="button" class="btn primary" data-make ${sends && !d.canMail ? "disabled" : ""}>${esc(sends ? t("tktCreateSend", "Create ticket and send e-mail") : t("ticketCreateBtn", "Create ticket"))}</button></div>
        </div>
        ${typed.customer_id ? `<div style="flex:1 1 230px;display:flex;flex-direction:column;gap:6px;font-size:12px"><b>${esc(t("commonMobOpenTkts", "Open tickets"))} (${theirs.length})</b>
          ${theirs.slice(0, 15).map((tk) => `<button type="button" class="btn xs" data-open-tkt="${esc(tk.id)}" style="text-align:start;justify-content:flex-start;white-space:normal" data-i18n-skip>${Desk.wayIcon(tk)} ${esc(tk.title)}</button>`).join("") || `<div class="hint">${esc(t("mobTicketNoTkts", "No open tickets."))}</div>`}</div>` : ""}
      </div>`, true);

    const redraw = () => Desk.views.new(box, d, true);
    const discard = box.querySelector("[data-discard]");
    const about = Editor.wake(box, "tkt-new-text", { max: 4000 });
    about.html = typed.html;
    about.dataset.new = "description";
    box.querySelectorAll("[data-new]").forEach((el) => el.addEventListener(el.tagName === "SELECT" ? "change" : "input", () => {
      const name = el.dataset.new;
      typed[name] = el.value;
      if (name === "description") typed.html = el.html;
      discard.hidden = !any();
      Desk.drafts.set("new", any() ? "📎" : "");
      if (name === "customer_id") Object.assign(typed, { site: "", agent_id: "", items: typed.items.filter((x) => !x.customerId || !el.value || x.customerId === el.value) });
      if (name === "site") typed.agent_id = "";
      if (name === "agent_id") { // the computer says whose it is
        const a = S.agents.find((x) => x.agent_id === el.value);
        if (a && !typed.customer_id && a.customer_id) Object.assign(typed, { customer_id: a.customer_id, site: a.site || "" });
      }
      if (["customer_id", "site", "agent_id", "source"].includes(name)) { redraw(); box.querySelector(`[data-new="${name}"]`)?.focus(); }
    }));
    box.querySelector("[data-quiet]").addEventListener("change", (e) => { typed.no_mail = e.target.checked; });
    Desk.cmdb.bindNew(box, typed, redraw);
    const any = () => Boolean(draftText().trim()) || Desk.files.any("new");
    Desk.files.bindField(box, "new", () => { discard.hidden = !any(); Desk.drafts.set("new", any() ? "📎" : ""); });
    discard.hidden = !any();
    const forget = () => { typed = null; Desk.drafts.delete("new"); Desk.files.forget("new"); };
    box.querySelector("[data-back]").addEventListener("click", () => d.go("list"));
    box.querySelectorAll("[data-open-tkt]").forEach((b) => b.addEventListener("click", () => d.go("ticket", b.dataset.openTkt)));
    press(discard, async () => {
      if (!(await window.Z9UI.confirm(t("tktDiscardAsk", "Throw away the text that has not been sent?"), { danger: true }))) return;
      forget();
      redraw();
    });
    press(box.querySelector("[data-make]"), async () => {
      const missing = [["title"], ...(sends ? [["requester_email"], ["description"]] : [])].map(([n]) => n).find((n) => !typed[n].trim());
      if (missing) { box.querySelector(`[data-new="${missing}"]`).focus(); return; }
      const agent = S.agents.find((a) => a.agent_id === typed.agent_id);
      const made = (await askServer("/api/v57/tickets/create", { ...typed, items: typed.items.map((x) => x.key), files: await Desk.files.ready("new"), hostname: agent?.hostname || "" })).ticket;
      const text = typed.html;
      if (sends) Desk.files.move("new", made.id); // until they are sent
      forget();
      if (sends) {
        try {
          await askServer("/api/v57/tickets/reply", { id: made.id, first: true });
          Desk.files.forget(made.id);
          toast(serverText("tktMailedTo", "sent to {to}", { to: made.requester_email }), "ok");
        } catch (e) { // the ticket is there: the text waits in its field to be sent again
          Desk.drafts.set(made.id, text);
          toast(trMsg(e.message), "err");
        }
      }
      await d.go("ticket", made.id);
    });
    if (fresh === true && !typed.title) box.querySelector('[data-new="source"]').focus({ preventScroll: true });
  };
})();
