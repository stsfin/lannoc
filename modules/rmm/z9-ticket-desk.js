/* Z9 Control Center — The ticket desk, a tab of the window "Enterprise Ops": Z9's own tickets. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, drawCard, press, askDelete, subpages, tellSubpage } = window.Z9Core;

  const People = window.Z9People;
  const { S, isPicked } = window.Z9RmmStore;
  const open = new Set(); // the tickets whose notes are open
  let queue = "all";

  const STATES = () => ({ open: t("spStateOpen", "Open"), in_progress: t("searchAllStInProgress", "In Progress"), pending: t("tktPending", "Waiting"), resolved: t("spStateResolved", "Resolved"), closed: t("spStateClosed", "Closed") });
  const isMine = (tk) => {
    const me = window.Z9UserMenu.account();
    return Boolean(tk.assignee && me) && [me.username, me.displayName].some((n) => String(n || "").toLowerCase() === tk.assignee.toLowerCase());
  };
  const inQueue = (tk, q) => (q === "all" ? true : q === "mine" ? isMine(tk) : q === "unassigned" ? !tk.assignee : (tk.status || "open") === q);
  const queues = () => [["all", t("tktAll", "All tickets")], ["mine", t("tktMine", "My tickets")], ["unassigned", t("unassignedWord", "Unassigned")], ...Object.entries(STATES())];

  // A helpdesk that is connected writes as psa:<its name>.
  const who = (name) => (/^psa:/.test(name || "") ? esc(t("tktHelpdesk", "Helpdesk")) : People.tag(name));

  // Who works on it: the accounts that are on, and whoever is there already (a helpdesk may name others).
  function assigneeSelect(tk, people) {
    const mine = String(tk.assignee || "").toLowerCase();
    const known = people.find((p) => p.names.some((n) => String(n).toLowerCase() === mine));
    const names = people.filter((p) => p.active || p === known).map((p) => [p === known ? tk.assignee : p.username, p.displayName || p.username]);
    if (tk.assignee && !known) names.push([tk.assignee, tk.assignee]);
    return `<select class="v57-tkt-who" data-id="${esc(tk.id)}" aria-label="${esc(t("tktAssigned", "Assigned to"))}" style="font-size:11px;padding:2px 4px">
      <option value="">${esc(t("unassignedWord", "Unassigned"))}</option>
      ${names.map(([v, label]) => `<option value="${esc(v)}" ${v === tk.assignee ? "selected" : ""}>${esc(label)}</option>`).join("")}</select>`;
  }

  function notesHtml(tk) {
    const when = (x) => window.Z9I18n.formatDateTime(x) || "";
    return `<details data-tkt-notes="${esc(tk.id)}" ${open.has(tk.id) ? "open" : ""} style="margin-top:6px">
      <summary style="cursor:pointer">${esc(t("commonProbeNotes", "Notes"))} (${(tk.notes || []).length})</summary>
      <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px">
        ${(tk.notes || []).map((n) => `<div>${who(n.author)} <span class="hint">${esc(when(n.at))}</span><div style="white-space:pre-wrap">${esc(n.text)}</div></div>`).join("")}
        <div style="display:flex;gap:6px;align-items:flex-end">
          <textarea rows="2" maxlength="2000" style="flex:1" aria-label="${esc(t("tktNoteAdd", "Add note"))}"></textarea>
          <button type="button" class="btn xs" data-tkt-note="${esc(tk.id)}">${esc(t("tktNoteAdd", "Add note"))}</button>
        </div>
      </div></details>`;
  }

  async function render(box, again, fresh) {
    const [d, people] = await Promise.all([fetchJson("/api/v57/tickets"), People.load()]);
    // Of the customer that is chosen in the sidebar or in RMM. A ticket has no site.
    const ofCustomer = (d.tickets || []).filter((tk) => isPicked(tk.customer_id));
    const tickets = ofCustomer.filter((tk) => inQueue(tk, queue));
    const customer = S.customers.find((c) => c.id === S.custFilter);
    const states = STATES();
    drawCard(box, `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0;display:flex;align-items:center;gap:6px;flex-wrap:wrap">${ico("fileText", 14)} ${esc(t("ticketTabTickets", "Ticket Desk"))} (${tickets.length})${S.custFilter ? ` <span class="badge" data-i18n-skip>${esc(customer?.name || t("rmmPageNoCustomer", "No customer"))}</span>` : ""}
              <select id="v57-tkt-queue" aria-label="${esc(t("tktQueue", "Queue"))}" style="margin-inline-start:auto">${queues().map(([id, label]) => `<option value="${id}" ${id === queue ? "selected" : ""}>${esc(label)} (${ofCustomer.filter((tk) => inQueue(tk, id)).length})</option>`).join("")}</select></h4>
            <div style="display:grid;grid-template-columns:1fr 120px 130px;gap:6px">
              <input id="v57-tkt-title" type="text" placeholder="${esc(t("ticketTitlePh", "Ticket title"))}" />
              <select id="v57-tkt-prio">
                <option value="low">${esc(t("mobPrLow", "Low"))}</option>
                <option value="medium" selected>${esc(t("mobPrMed", "Medium"))}</option>
                <option value="high">${esc(t("mobPrHigh", "High"))}</option>
                <option value="critical">${esc(t("mobPrCrit", "Critical"))}</option>
              </select>
              <button type="button" class="btn primary xs" id="v57-tkt-create">${esc(t("ticketCreateBtn", "Create ticket"))}</button>
            </div>
            <textarea id="v57-tkt-desc" rows="2" placeholder="${esc(t("bizUserGroupDescPh", "Description"))}"></textarea>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">
            ${tickets.map((tk) => `<div data-ops-item="${esc(tk.id)}" style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
                <span><b>${esc(tk.title || tk.id)}</b> <span class="badge">${esc({ low: t("mobPrLow", "Low"), medium: t("mobPrMed", "Medium"), high: t("mobPrHigh", "High"), critical: t("mobPrCrit", "Critical") }[tk.priority || "medium"] || tk.priority)}</span> <span class="hint">${esc(tk.id)}</span></span>
                <span style="display:inline-flex;gap:4px;align-items:center">
                  <select class="v57-tkt-st" aria-label="${esc(t("commonColStatus", "Status"))}" data-id="${esc(tk.id)}" style="font-size:11px;padding:2px 4px">
                    ${Object.entries(states).map(([st, label]) => `<option value="${st}" ${(tk.status || "open") === st ? "selected" : ""}>${esc(label)}</option>`).join("")}
                  </select>
                  <button type="button" class="btn xs" data-tkt-del="${esc(tk.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button>
                </span>
              </div>
              ${tk.description ? `<div class="hint" style="white-space:pre-wrap;margin-top:4px">${esc(tk.description)}</div>` : ""}
              <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:6px">
                <span class="hint" style="margin:0">${esc(t("tktCreatedBy", "Opened by"))}</span> ${who(tk.created_by)}
                <label style="display:inline-flex;gap:6px;align-items:center"><span class="hint" style="margin:0">${esc(t("tktAssigned", "Assigned to"))}</span> ${assigneeSelect(tk, people)}</label>
              </div>
              ${notesHtml(tk)}
            </div>`).join("") || `<div class="hint">${esc((d.tickets || []).length ? t("navNothing", "Nothing found.") : t("ticketEmpty", "No tickets yet."))}</div>`}
          </div>
    `, fresh);

    const $ = (id) => box.querySelector(`#v57-tkt-${id}`);
    $("queue").addEventListener("change", (e) => { queue = e.target.value; again(true); });
    press($("create"), async () => {
      const title = $("title").value.trim();
      if (!title) { $("title").focus(); return; }
      await postJson("/api/v57/tickets/create", { title, priority: $("prio").value, description: $("desc").value, ...(customer ? { customer_id: customer.id, customer_name: customer.name, site: S.siteFilter } : {}) });
      await again(true);
    });
    box.querySelectorAll("[data-tkt-notes]").forEach((el) => el.addEventListener("toggle", () => open[el.open ? "add" : "delete"](el.dataset.tktNotes)));
    box.querySelectorAll("[data-tkt-note]").forEach((b) => press(b, async () => {
      const text = b.parentElement.querySelector("textarea");
      if (!text.value.trim()) { text.focus(); return; }
      await postJson("/api/v57/tickets/update", { id: b.dataset.tktNote, note: text.value });
      text.value = "";
      await again(true);
    }));
    // A choice that is saved at once, and put back when that fails.
    const savesAt = (cls, field, empty) => box.querySelectorAll(cls).forEach((sel) => sel.addEventListener("change", async () => {
      const tk = tickets.find((x) => x.id === sel.dataset.id);
      sel.disabled = true;
      try {
        await postJson("/api/v57/tickets/update", { id: tk.id, [field]: sel.value });
        tk[field] = sel.value;
        [...sel.options].forEach((o) => { o.defaultSelected = o.value === tk[field]; });
        toast(t("commonSaved", "Saved"), "ok");
      } catch (e) {
        sel.value = tk[field] || empty;
        toast(window.Z9Core.trMsg(e.message), "err");
      }
      sel.disabled = false;
    }));
    savesAt(".v57-tkt-st", "status", "open");
    savesAt(".v57-tkt-who", "assignee", "");
    box.querySelectorAll("[data-tkt-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(tickets.find((x) => x.id === b.dataset.tktDel)?.title || b.dataset.tktDel))) return;
      await postJson("/api/v57/tickets/delete", { id: b.dataset.tktDel });
      await again();
    }));
    window.Z9OpsWindow.showWanted(box);
    tellSubpage();
  }

  subpages.tickets = {
    list: () => queues().map(([id, label]) => ({ id, label })),
    current: () => queue,
    open: (id) => { queue = id; document.getElementById("tab-tickets").click(); },
  };

  window.Z9TicketDesk = { render };
  window.Z9OpsWindow.addTab("tickets", () => t("ticketTabTickets", "Ticket Desk"), render);
})();
