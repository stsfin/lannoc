/* Z9 Control Center — The tags of tickets: on the page of one, in the list, and for several at once. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, askServer } = window.Z9Core;
  const Desk = window.Z9TicketDesk;

  // All tags, the most used first.
  const known = (tickets) => {
    const count = new Map();
    tickets.forEach((tk) => (tk.tags || []).forEach((x) => count.set(x, (count.get(x) || 0) + 1)));
    return [...count].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([x]) => x);
  };
  const chip = (tag, more = "") => `<span class="badge" data-i18n-skip style="display:inline-flex;gap:3px;align-items:center;font-weight:400">${esc(tag)}${more}</span>`;
  const chips = (tk) => (tk.tags || []).map((x) => ` ${chip(x)}`).join("");
  const field = (id, d, mine = []) => `<input type="text" id="${id}" list="${id}-known" maxlength="200" autocomplete="off" placeholder="${esc(t("tktTagAdd", "Add tag"))}" aria-label="${esc(t("tktTagAdd", "Add tag"))}" style="min-width:0;width:130px" />
    <datalist id="${id}-known">${known(d.all).filter((x) => !mine.includes(x)).map((x) => `<option value="${esc(x)}"></option>`).join("")}</datalist>`;

  // Enter or a choice from the suggestions adds what is in the field.
  function onAdd(input, d, run) {
    let busy = false;
    const add = async () => {
      const text = input.value.trim();
      if (!text || busy) return;
      busy = true;
      input.value = "";
      try { await run(text); } catch (e) { input.value = text; toast(trMsg(e.message), "err"); }
      busy = false;
    };
    input?.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); add(); } });
    input?.addEventListener("input", (e) => { if (!e.inputType || e.inputType === "insertReplacementText") add(); });
  }

  const side = (tk, d) => `<div data-tags style="font-size:12px;display:flex;flex-direction:column;gap:5px"><span class="hint" style="margin:0;font-size:11.5px">${esc(t("tktTags", "Tags"))}</span>
    <div style="display:flex;gap:4px;flex-wrap:wrap;align-items:center">${(tk.tags || []).map((x) => chip(x, `<button type="button" data-untag="${esc(x)}" title="${esc(t("quarRelease", "Remove"))}" aria-label="${esc(`${t("quarRelease", "Remove")}: ${x}`)}" style="all:unset;cursor:pointer;display:inline-flex">${ico("close", 10, true)}</button>`)).join("")}${field("tkt-tag-new", d, tk.tags)}</div></div>`;

  function bind(box, tk, d) {
    const send = async (change) => { await askServer("/api/v57/tickets/tags", { ids: [tk.id], ...change }); await d.again(); };
    onAdd(box.querySelector("#tkt-tag-new"), d, async (add) => { await send({ add }); box.querySelector("#tkt-tag-new")?.focus(); });
    box.querySelectorAll("[data-untag]").forEach((b) => b.addEventListener("click", () => send({ remove: [b.dataset.untag] }).catch((e) => toast(trMsg(e.message), "err"))));
  }

  // For the bar that stands over the list when tickets are ticked.
  const bulkField = (d) => field("tkt-bulk-tag", d);
  const bindBulk = (box, d, ids) => onAdd(box.querySelector("#tkt-bulk-tag"), d, async (add) => { await askServer("/api/v57/tickets/tags", { ids: ids(), add }); await d.again(true); });

  Desk.tags = { side, bind, chips, known, bulkField, bindBulk };
})();
