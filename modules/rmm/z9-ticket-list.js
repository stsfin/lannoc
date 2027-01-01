/* Z9 Control Center — The list of tickets: the queues on top, a table with sorting and pages, and what can be done with several at once. */
(() => {
  "use strict";

  const { t, esc, ico, drawCard, press, postJson } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  const { S } = window.Z9RmmStore;
  const PER_PAGE = 25;
  const picked = new Set();
  let sort = { key: "last_contact_at", dir: -1 }, page = 1, words = "", way = "", tag = "";

  const PRIO_ORDER = ["low", "medium", "high", "critical"], STATE_ORDER = ["open", "in_progress", "pending", "resolved", "closed"];
  const COLUMNS = () => [
    ["id", "#"], ["title", t("flowBlkCfgTitle", "Title")], ["customer_name", t("commonCustomer", "Customer")], ["status", t("commonColStatus", "Status")], ["priority", t("flowBlkCfgPriority", "Priority")],
    ["assignee", t("tktAssigned", "Assigned to")], ["last_contact_at", t("tktLast", "Last contact")], ["created_at", t("contFleetDockCreated", "Created")],
  ];
  const value = (tk, key) => (key === "priority" ? PRIO_ORDER.indexOf(tk.priority) : key === "status" ? STATE_ORDER.indexOf(tk.status) : String(tk[key] || "").toLowerCase());
  const inOrder = (a, b) => { const x = value(a, sort.key), y = value(b, sort.key); return (x < y ? -1 : x > y ? 1 : 0) * sort.dir || String(b.created_at).localeCompare(String(a.created_at)); };
  const matches = (tk) => (!way || tk.way_in === way) && (!tag || (tk.tags || []).includes(tag)) && Desk.matches(tk, words);
  const when = (x) => window.Z9I18n.formatDateTime(x) || "";

  function row(tk) {
    const states = Desk.STATES(), prios = Desk.PRIORITIES();
    const prio = tk.priority || "medium";
    return `<tr data-tkt="${esc(tk.id)}" ${Desk.isDone(tk) ? 'style="opacity:.7"' : ""}>
      <td style="width:28px;text-align:center"><input type="checkbox" data-tick="${esc(tk.id)}" ${picked.has(tk.id) ? "checked" : ""} aria-label="${esc(tk.id)}" /></td>
      <td style="white-space:nowrap"><span style="display:inline-flex;gap:6px;align-items:center">${Desk.wayIcon(tk)}<code>${esc(tk.id.replace(/^TKT-/, ""))}</code></span></td>
      <td style="min-width:180px"><button type="button" data-open-tkt="${esc(tk.id)}" data-i18n-skip style="all:unset;cursor:pointer;font-weight:600">${esc(tk.title || tk.id)}</button>
        ${Desk.drafts.get(tk.id)?.trim() ? ` <span class="badge" style="border-color:var(--amber);color:var(--amber)">${esc(t("tktDraft", "Not sent yet"))}</span>` : ""}${Desk.checklist.badge(tk)}${Desk.tags.chips(tk)}
        ${tk.sla_breached ? ` <span title="${esc(t("tktOverdue", "Overdue since {when}", { when: when(tk.sla_due_at) }))}" style="color:var(--red);display:inline-flex;vertical-align:middle">${ico("clock", 13, true)}</span>` : ""}</td>
      <td data-i18n-skip>${esc(tk.customer_name || "—")}${tk.site ? `<div class="hint" style="margin:0;font-size:11px">${esc(tk.site)}</div>` : ""}</td>
      <td style="white-space:nowrap">${esc(states[tk.status || "open"] || tk.status)}${Desk.pending.until(tk) ? `<div class="hint" style="margin:0;font-size:11px;white-space:normal">${esc(Desk.pending.until(tk))}</div>` : ""}</td>
      <td>${["high", "critical"].includes(prio) ? `<span class="v24-pill ${prio === "critical" ? "err" : "warn"}">${esc(prios[prio])}</span>` : esc(prios[prio] || prio)}</td>
      <td>${tk.assignee ? window.Z9People.tag(tk.assignee) : "—"}</td>
      <td style="min-width:78px">${esc(when(tk.last_contact_at))}</td>
      <td style="min-width:78px">${esc(when(tk.created_at))}</td>
    </tr>`;
  }

  Desk.views.list = (box, d, fresh) => {
    const queue = Desk.getQueue();
    const rows = d.tickets.filter((tk) => Desk.inQueue(tk) && matches(tk)).sort(inOrder);
    const pages = Math.max(1, Math.ceil(rows.length / PER_PAGE));
    page = Math.min(page, pages);
    const shown = rows.slice((page - 1) * PER_PAGE, page * PER_PAGE);
    [...picked].forEach((id) => { if (!rows.some((tk) => tk.id === id)) picked.delete(id); });
    const tags = Desk.tags.known(d.tickets);
    if (tag && !tags.includes(tag)) { tag = ""; Desk.views.list(box, d, fresh); return; } // the last ticket with it has lost it
    const ways = Object.entries(Desk.WAYS()).filter(([id]) => id === way || d.tickets.some((tk) => tk.way_in === id));
    drawCard(box, `
      <div style="display:flex;flex-direction:column;gap:10px">
        <nav aria-label="${esc(t("tktQueue", "Queue"))}" style="display:flex;flex-wrap:wrap;gap:4px">
          ${Desk.queues().map(([id, label]) => `<button type="button" class="btn xs ${id === queue ? "primary" : ""}" data-queue="${id}" ${id === queue ? 'aria-current="page"' : ""} style="gap:6px"><span>${esc(label)}</span><span style="opacity:.75">${d.tickets.filter((tk) => Desk.inQueue(tk, id)).length}</span></button>`).join("")}
        </nav>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <input id="tkt-search" type="search" value="${esc(words)}" placeholder="${esc(t("tktSearch", "Search number, title, customer or person…"))}" style="flex:1;min-width:200px;max-width:420px" />
            <select id="tkt-way" aria-label="${esc(t("tktVia", "How it came in"))}"><option value="">${esc(t("tktVia", "How it came in"))}: ${esc(t("epListFltAll", "All"))}</option>${ways.map(([id, [, name]]) => `<option value="${id}" ${id === way ? "selected" : ""}>${esc(name)}</option>`).join("")}</select>
            ${tags.length ? `<select id="tkt-tag" aria-label="${esc(t("tktTags", "Tags"))}"><option value="">${esc(t("tktTags", "Tags"))}: ${esc(t("epListFltAll", "All"))}</option>${tags.map((x) => `<option value="${esc(x)}" ${x === tag ? "selected" : ""} data-i18n-skip>${esc(x)}</option>`).join("")}</select>` : ""}
            ${S.custFilter ? `<span class="badge" data-i18n-skip>${esc(d.customer?.name || t("rmmPageNoCustomer", "No customer"))}</span>` : ""}
            <button type="button" class="btn xs" id="tkt-templates" style="margin-inline-start:auto">${ico("listChecks", 13)} ${esc(t("tktListTpls", "Checklist templates"))}</button>
            <button type="button" class="btn xs primary" id="tkt-new">${ico("plus", 13)} ${esc(t("mobNewTkt", "New ticket"))}</button>
          </div>
          ${picked.size ? `<div style="padding:8px 12px;border:1px solid var(--accent);border-radius:10px;display:flex;gap:8px;flex-wrap:wrap;align-items:center;font-size:12px">
            <strong>${esc(t("bulkSelected", "{n} selected", { n: picked.size }))}</strong><button type="button" class="btn xs" id="tkt-clear">${esc(t("bulkClear", "Clear"))}</button>
            <label style="margin-inline-start:auto;display:inline-flex;gap:6px;align-items:center">${esc(t("tktAssigned", "Assigned to"))} <select id="tkt-bulk-who"><option value="-" selected>…</option>${Desk.assigneeOptions(d.people)}</select></label>
            ${Desk.tags.bulkField(d)}<button type="button" class="btn xs" id="tkt-bulk-close">${ico("check", 13)} ${esc(t("tktCloseAs", "Close with a reason"))}</button></div>` : ""}
          ${shown.length ? `<div class="table-card" style="overflow-x:auto;margin:0"><table class="inv-table">
            <thead><tr><th style="text-align:center"><input type="checkbox" id="tkt-all" aria-label="${esc(t("stPageDevSelAll", "Select All"))}" ${shown.every((tk) => picked.has(tk.id)) ? "checked" : ""} /></th>
              ${COLUMNS().map(([key, label]) => `<th aria-sort="${key !== sort.key ? "none" : sort.dir > 0 ? "ascending" : "descending"}"><button type="button" data-sort="${key}" style="all:unset;cursor:pointer;white-space:nowrap">${esc(label)}${key === sort.key ? (sort.dir > 0 ? " ▲" : " ▼") : ""}</button></th>`).join("")}</tr></thead>
            <tbody>${shown.map(row).join("")}</tbody></table></div>` : `<div class="hint">${esc(d.tickets.length ? t("navNothing", "Nothing found.") : t("ticketEmpty", "No tickets yet."))}</div>`}
          ${pages > 1 ? `<div style="display:flex;gap:8px;align-items:center;justify-content:flex-end"><button type="button" class="btn xs" data-page="-1" ${page === 1 ? "disabled" : ""} aria-label="◀">◀</button>
            <span class="hint" style="margin:0">${esc(t("slogHistPage", "Page {p} of {n}", { p: page, n: pages }))}</span><button type="button" class="btn xs" data-page="1" ${page === pages ? "disabled" : ""} aria-label="▶">▶</button></div>` : ""}
      </div>`, true);

    const redraw = () => Desk.views.list(box, d, true);
    const $ = (id) => box.querySelector(`#tkt-${id}`);
    const on = (sel, run) => box.querySelectorAll(sel).forEach((el) => el.addEventListener("click", () => run(el)));
    on("[data-queue]", (b) => { Desk.setQueue(b.dataset.queue); page = 1; picked.clear(); d.again(true); });
    on("[data-sort]", (b) => { const key = b.dataset.sort; sort = { key, dir: key === sort.key ? -sort.dir : /_at$|priority/.test(key) ? -1 : 1 }; redraw(); });
    on("[data-page]", (b) => { page += Number(b.dataset.page); redraw(); });
    on("tr[data-tkt] td:not(:first-child)", (td) => { if (!String(getSelection())) d.go("ticket", td.parentElement.dataset.tkt); });
    $("new").addEventListener("click", () => d.go("new"));
    $("templates").addEventListener("click", () => Desk.checklist.openTemplates(d));
    $("search").addEventListener("input", (e) => {
      const at = e.target.selectionStart;
      words = e.target.value; page = 1;
      redraw();
      const field = box.querySelector("#tkt-search");
      field.focus();
      field.setSelectionRange(at, at);
    });
    $("way").addEventListener("change", (e) => { way = e.target.value; page = 1; redraw(); });
    $("tag")?.addEventListener("change", (e) => { tag = e.target.value; page = 1; redraw(); });
    Desk.tags.bindBulk(box, d, () => [...picked]);
    const tick = (id, yes) => picked[yes ? "add" : "delete"](id);
    box.querySelectorAll("[data-tick]").forEach((el) => el.addEventListener("change", () => { tick(el.dataset.tick, el.checked); redraw(); }));
    $("all")?.addEventListener("change", (e) => { shown.forEach((tk) => tick(tk.id, e.target.checked)); redraw(); });
    $("clear")?.addEventListener("click", () => { picked.clear(); redraw(); });
    const forAll = async (change) => { await postJson("/api/v57/tickets/bulk", { ids: [...picked], ...change }); picked.clear(); await d.again(true); };
    $("bulk-who")?.addEventListener("change", async (e) => {
      try { await forAll({ assignee: e.target.value }); } catch (err) { window.Z9Core.toast(window.Z9Core.trMsg(err.message), "err"); redraw(); }
    });
    press($("bulk-close"), async () => { const reason = await Desk.askReason(d.tickets.filter((tk) => picked.has(tk.id))); if (reason) await forAll({ status: "closed", close_reason: reason }); });
  };
})();
