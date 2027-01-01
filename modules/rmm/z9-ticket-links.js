/* Z9 Control Center — What tickets have to do with each other: merging a duplicate into another ticket, a new ticket from one message, and links. */
(() => {
  "use strict";

  const { t, esc, ico, press, askServer } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  const KINDS = () => ({ related: t("tktLinkRelated", "Related"), parent: t("tktLinkParent", "Above this one"), child: t("tktLinkChild", "Below this one") });
  const SHOWN = 12;

  // Asks for a ticket. allowed: which ones can be chosen. Gives { id, kind }, or null when somebody thinks again.
  const askTicket = (d, title, allowed, withKind) => new Promise((resolve) => {
    const rows = d.all.filter(allowed).sort((a, b) => Desk.isDone(a) - Desk.isDone(b) || String(b.created_at).localeCompare(String(a.created_at)));
    let answer = null;
    window.Z9UI.openModal({
      title, icon: "ticket", maxWidth: "560px",
      bodyHtml: `<div style="display:flex;flex-direction:column;gap:8px">${withKind ? `<select data-kind aria-label="${esc(title)}">${Desk.options(KINDS(), "related")}</select>` : ""}
        <input type="search" data-find placeholder="${esc(t("tktSearch", "Search number, title, customer or person…"))}" /><div data-rows style="display:flex;flex-direction:column;gap:4px;max-height:50vh;overflow:auto"></div></div>`,
      onClose: () => resolve(answer),
      onMount: (bd, close) => {
        const find = bd.querySelector("[data-find]"), list = bd.querySelector("[data-rows]");
        const draw = () => {
          const hits = rows.filter((tk) => Desk.matches(tk, find.value));
          list.innerHTML = hits.slice(0, SHOWN).map((tk) => `<button type="button" class="btn xs" data-pick="${esc(tk.id)}" style="text-align:start;justify-content:flex-start;white-space:normal;gap:8px;${Desk.isDone(tk) ? "opacity:.7" : ""}">
            ${Desk.wayIcon(tk)}<code>${esc(tk.id.replace(/^TKT-/, ""))}</code><span data-i18n-skip style="flex:1">${esc(tk.title)}${tk.customer_name ? ` · ${esc(tk.customer_name)}` : ""}</span><span>${esc(Desk.STATES()[tk.status] || tk.status)}</span></button>`).join("")
            || `<div class="hint">${esc(t("navNothing", "Nothing found."))}</div>`;
          list.querySelectorAll("[data-pick]").forEach((b) => b.addEventListener("click", () => { answer = { id: b.dataset.pick, kind: bd.querySelector("[data-kind]")?.value }; close(); }));
        };
        find.addEventListener("input", draw);
        draw();
        setTimeout(() => find.focus(), 20);
      },
    });
  });

  const open = (id) => `<button type="button" class="btn xs" data-open-tkt="${esc(id)}"`;

  // Above the conversation of a ticket that was merged into another one.
  const banner = (tk) => (tk.merged_into ? `<div style="border:1px solid var(--amber);border-radius:8px;padding:8px 10px;display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px">${ico("merge", 14)}
    ${open(tk.merged_into)}>${esc(t("tktMergedInto", "Merged into {id}", { id: tk.merged_into }))}</button></div>` : "");

  const mergeButton = (tk) => (tk.merged_into ? "" : `<button type="button" class="btn xs" data-merge>${ico("merge", 13)} ${esc(t("tktMerge", "Merge"))}</button>`);
  const splitLabel = () => t("tktSplit", "New ticket from this message");
  const splitButton = (noteId) => `<button type="button" class="btn xs" data-split="${esc(noteId)}" title="${esc(splitLabel())}" aria-label="${esc(splitLabel())}" style="padding:1px 4px">${ico("split", 12, true)}</button>`;

  function side(tk, d) {
    const rows = (tk.links || []).map((x) => {
      const far = d.all.find((other) => other.id === x.id); // one that this person may not see has only its number
      const kind = x.kind === "related" ? "" : `<span class="hint" style="margin:0;font-size:11px">${esc(KINDS()[x.kind] || "")}</span>`;
      return `<div style="display:flex;gap:4px;align-items:center">${far ? `${open(x.id)} style="flex:1;min-width:0;text-align:start;justify-content:flex-start;white-space:normal;${Desk.isDone(far) ? "opacity:.7" : ""}"><span data-i18n-skip>${esc(far.title)}</span></button>` : `<code style="flex:1">${esc(x.id)}</code>`}${kind}
        ${far ? `<button type="button" class="btn xs" data-unlink="${esc(x.id)}" title="${esc(t("tktLinkRemove", "Remove link"))}" aria-label="${esc(t("tktLinkRemove", "Remove link"))}" style="padding:2px 5px">${ico("close", 11, true)}</button>` : ""}</div>`;
    }).join("");
    return `<div style="display:flex;flex-direction:column;gap:5px;font-size:12px"><span class="hint" style="margin:0;font-size:11.5px">${esc(t("tktLinks", "Linked tickets"))}</span>${rows}
      <button type="button" class="btn xs" data-link style="align-self:flex-start">${ico("link", 12)} ${esc(t("tktLinkAdd", "Link a ticket"))}</button></div>`;
  }

  function bind(box, tk, d) {
    box.querySelectorAll("[data-open-tkt]").forEach((b) => b.addEventListener("click", () => d.go("ticket", b.dataset.openTkt)));
    press(box.querySelector("[data-merge]"), async () => {
      const into = await askTicket(d, t("tktMergeTitle", "Merge into another ticket"), (x) => x.id !== tk.id && !x.merged_into && !(x.customer_id && tk.customer_id && x.customer_id !== tk.customer_id));
      if (!into) return;
      if (!(await window.Z9UI.confirm(t("tktMergeAsk", "Merge {from} into {to}? The messages are copied there and {from} is closed. Later e-mails to it go to {to}. This can't be undone.", { from: tk.id, to: into.id })))) return;
      await askServer("/api/v57/tickets/merge", { id: tk.id, into: into.id });
      await d.go("ticket", into.id);
    });
    box.querySelectorAll("[data-split]").forEach((b) => press(b, async () => {
      const title = await window.Z9UI.prompt(t("tktSplitTitle", "Title of the new ticket"), tk.title, { title: splitLabel() });
      if (!title?.trim()) return;
      const made = await askServer("/api/v57/tickets/split", { id: tk.id, note: b.dataset.split, title });
      await d.go("ticket", made.ticket.id);
    }));
    const link = async (other, kind) => { await askServer("/api/v57/tickets/link", { id: tk.id, other, kind }); await d.again(); };
    press(box.querySelector("[data-link]"), async () => {
      const far = await askTicket(d, t("tktLinkAdd", "Link a ticket"), (x) => x.id !== tk.id, true);
      if (far) await link(far.id, far.kind);
    });
    box.querySelectorAll("[data-unlink]").forEach((b) => press(b, () => link(b.dataset.unlink, "")));
  }

  Desk.links = { askTicket, banner, mergeButton, splitButton, side, bind };
})();
