/* Z9 Control Center — The checklist of a ticket, and the window for the templates that checklists come from. */
(() => {
  "use strict";

  const { t, esc, ico, press, askServer, askDelete } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  let editing = ""; // the ticket whose items can be renamed, sorted and removed

  const openItems = (tk) => (tk.checklist || []).filter((x) => !x.done).length;
  const ofAll = (tk) => `${tk.checklist.length - openItems(tk)}/${tk.checklist.length}`;
  const badge = (tk) => (tk.checklist?.length ? ` <span class="badge" title="${esc(t("tktList", "Checklist"))}" style="display:inline-flex;gap:3px;align-items:center;${openItems(tk) ? "" : "color:var(--green);border-color:var(--green)"}">${ico("listChecks", 11)}${esc(ofAll(tk))}</span>` : "");
  // What somebody reads who wants to close tickets with open items. "" when nothing is open.
  const openText = (tickets) => { const n = tickets.reduce((sum, tk) => sum + openItems(tk), 0); return n ? t("tktListAsk", "Checklist items still open: {n}. Close the ticket anyway?", { n }) : ""; };

  const small = (name, icon, label, more = "") => `<button type="button" class="btn xs" data-list-${name} title="${esc(label)}" aria-label="${esc(label)}" style="padding:2px 5px" ${more}>${ico(icon, 11, true)}</button>`;

  function row(x, d, at, last, edit) {
    const far = x.ticket && d.all.find((tk) => tk.id === x.ticket); // one that this person may not see has only its number
    const name = x.ticket ? (far ? `<button type="button" class="btn xs" data-list-open="${esc(x.ticket)}" style="white-space:normal;text-align:start">${ico("ticket", 11)} <span data-i18n-skip>${esc(far.title)}</span></button>` : `<code>${esc(x.ticket)}</code>`) : `<span data-i18n-skip>${esc(x.text)}</span>`;
    return `<div data-item="${esc(x.id)}" style="display:flex;gap:6px;align-items:flex-start"><label style="display:flex;gap:6px;flex:1;min-width:0;align-items:flex-start;overflow-wrap:anywhere">
        <input type="checkbox" data-list-tick data-id="${esc(x.id)}" ${x.done ? "checked" : ""} ${x.ticket ? "disabled" : ""} style="margin-top:2px" /><span style="${x.done ? "opacity:.65" : ""}">${name}
        ${x.done_at ? `<span class="hint" style="margin:0;font-size:11px;display:block">${window.Z9People.tag(x.done_by)} ${esc(window.Z9I18n.formatDateTime(x.done_at))}</span>` : ""}</span></label>
      ${edit ? `<span style="display:flex;gap:2px">${small("up", "arrowUp", t("moveUp", "Move up"), at ? "" : "disabled")}${small("down", "arrowDown", t("moveDown", "Move down"), at < last ? "" : "disabled")}${x.ticket ? "" : small("rename", "edit", t("dashProfileWsRename", "Rename"))}${small("remove", "close", t("quarRelease", "Remove"))}</span>` : ""}</div>`;
  }

  function side(tk, d) {
    const rows = tk.checklist || [], edit = editing === tk.id && rows.length;
    return `<div data-checklist style="display:flex;flex-direction:column;gap:6px;font-size:12px">
      <div style="display:flex;gap:6px;align-items:center"><span class="hint" style="margin:0;font-size:11.5px">${esc(t("tktList", "Checklist"))}${rows.length ? ` · ${esc(ofAll(tk))}` : ""}</span>
        ${rows.length ? `<button type="button" class="btn xs ${edit ? "primary" : ""}" data-list-edit aria-pressed="${Boolean(edit)}" title="${esc(t("commonRoleEdit", "Edit"))}" aria-label="${esc(t("commonRoleEdit", "Edit"))}" style="padding:1px 4px;margin-inline-start:auto">${ico("edit", 12, true)}</button>` : ""}</div>
      ${rows.length ? `<progress max="${rows.length}" value="${rows.length - openItems(tk)}" aria-label="${esc(ofAll(tk))}" style="width:100%;height:6px;accent-color:var(--green)"></progress>` : ""}
      ${rows.map((x, i) => row(x, d, i, rows.length - 1, edit)).join("")}
      <div style="display:flex;gap:4px"><input type="text" id="tkt-list-new" maxlength="200" placeholder="${esc(t("tktListAdd", "New item"))}" aria-label="${esc(t("tktListAdd", "New item"))}" style="flex:1;min-width:0" />
        ${small("add", "plus", t("addBtn", "Add"))}${small("ticket", "ticket", t("tktListTicket", "Add a ticket as an item"))}</div>
      <select id="tkt-list-use" data-list-use aria-label="${esc(t("tktListUse", "Add from a template"))}"><option value="">${esc(t("tktListUse", "Add from a template"))}…</option>${templateOptions(d)}<option value="+">${esc(t("tktListTpls", "Checklist templates"))}…</option></select>
      ${edit ? `<button type="button" class="btn xs" data-list-keep style="align-self:flex-start">${ico("save", 12)} ${esc(t("tktListSaveAs", "Save as template"))}</button>` : ""}</div>`;
  }

  const templateOptions = (d, current = "") => d.templates.map((x) => `<option value="${esc(x.id)}" ${x.id === current ? "selected" : ""}>${esc(x.name)}</option>`).join("");

  function bind(box, tk, d) {
    const part = box.querySelector("[data-checklist]");
    const send = async (change) => { await askServer("/api/v57/tickets/checklist", { id: tk.id, ...change }); await d.again(); };
    const each = (name, run) => part.querySelectorAll(`[data-list-${name}]`).forEach((b) => press(b, () => run(b.closest("[data-item]")?.dataset.item, b)));
    each("edit", async () => { editing = editing === tk.id ? "" : tk.id; await d.again(); });
    each("open", (_item, b) => d.go("ticket", b.dataset.listOpen));
    each("up", (item) => send({ item, move: -1 }));
    each("down", (item) => send({ item, move: 1 }));
    each("remove", (item) => send({ item, remove: true }));
    each("rename", async (item) => {
      const text = await window.Z9UI.prompt(t("dashProfileWsRename", "Rename"), tk.checklist.find((x) => x.id === item).text);
      if (text?.trim()) await send({ item, text });
    });
    part.querySelectorAll("[data-list-tick]").forEach((el) => el.addEventListener("change", async () => {
      el.disabled = true;
      try { await send({ item: el.closest("[data-item]").dataset.item, done: el.checked }); } catch (e) { el.checked = !el.checked; el.disabled = false; window.Z9Core.toast(window.Z9Core.trMsg(e.message), "err"); }
    }));
    const field = part.querySelector("#tkt-list-new"), add = part.querySelector("[data-list-add]");
    press(add, async () => {
      const text = field.value;
      if (text.trim()) { field.value = ""; try { await send({ add: text }); } catch (e) { field.value = text; throw e; } }
      box.querySelector("#tkt-list-new")?.focus();
    });
    field.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); add.click(); } });
    each("ticket", async () => {
      const far = await Desk.links.askTicket(d, t("tktListTicket", "Add a ticket as an item"), (x) => x.id !== tk.id && !(tk.checklist || []).some((y) => y.ticket === x.id));
      if (far) await send({ add_ticket: far.id });
    });
    part.querySelector("[data-list-use]").addEventListener("change", async (e) => {
      const use = e.target.value;
      e.target.value = "";
      if (use === "+") { openTemplates(d); return; }
      try { await send({ use }); } catch (err) { window.Z9Core.toast(window.Z9Core.trMsg(err.message), "err"); }
    });
    each("keep", () => openTemplates(d, tk.checklist.map((x) => x.text || d.all.find((y) => y.id === x.ticket)?.title).filter(Boolean)));
  }

  // The window for the templates. items: what a new one begins with.
  function openTemplates(d, items) {
    window.Z9UI.openModal({
      title: t("tktListTpls", "Checklist templates"), icon: "listChecks", maxWidth: "560px", bodyHtml: "<div data-tpl></div>",
      onMount: (bd, close) => {
        const box = bd.querySelector("[data-tpl]");
        const draw = (id) => {
          const now = d.templates.find((x) => x.id === id) || { id: "", name: "", items: items || [], ways: [] };
          const label = (name, html) => `<label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(name)}</span>${html}</label>`;
          box.innerHTML = `<div style="display:flex;flex-direction:column;gap:12px">
            ${d.templates.length ? `<select data-which aria-label="${esc(t("tktListTpls", "Checklist templates"))}"><option value="">${esc(t("tktListNew", "New template"))}</option>${templateOptions(d, now.id)}</select>` : ""}
            ${label(t("commonColName", "Name"), `<input type="text" data-name maxlength="80" value="${esc(now.name)}" />`)}
            ${label(t("tktListItems", "Items, one per line"), `<textarea data-items rows="9">${esc(now.items.join("\n"))}</textarea>`)}
            <fieldset style="border:1px solid var(--border);border-radius:8px;padding:8px 10px;margin:0;display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px"><legend style="padding:0 4px">${esc(t("tktListAuto", "Add by itself to new tickets that came in like this"))}</legend>
              ${Object.entries(Desk.WAYS()).map(([way, [icon, name]]) => `<label style="display:inline-flex;gap:5px;align-items:center"><input type="checkbox" data-way="${way}" ${now.ways.includes(way) ? "checked" : ""} />${ico(icon, 12)}${esc(name)}</label>`).join("")}</fieldset>
            <div style="display:flex;gap:8px">${now.id ? `<button type="button" class="btn xs danger" data-del>${ico("trash", 12)} ${esc(t("deleteBtn", "Delete"))}</button>` : ""}<button type="button" class="btn primary" data-save style="margin-inline-start:auto">${esc(t("commonSave", "Save"))}</button></div></div>`;
          box.querySelector("[data-which]")?.addEventListener("change", (e) => draw(e.target.value));
          const done = async () => { close(); await d.again(); };
          press(box.querySelector("[data-save]"), async () => {
            const empty = ["name", "items"].map((x) => box.querySelector(`[data-${x}]`)).find((el) => !el.value.trim());
            if (empty) { empty.focus(); return; }
            await askServer("/api/v57/tickets/checklist-template", { id: now.id, name: box.querySelector("[data-name]").value, items: box.querySelector("[data-items]").value.split("\n"),
              ways: [...box.querySelectorAll("[data-way]:checked")].map((el) => el.dataset.way) });
            await done();
          });
          press(box.querySelector("[data-del]"), async () => {
            if (!(await askDelete(now.name))) return;
            await askServer("/api/v57/tickets/checklist-template", { id: now.id, delete: true });
            await done();
          });
        };
        draw("");
      },
    });
  }

  Desk.checklist = { side, bind, badge, openText, openTemplates, templateOptions };
})();
