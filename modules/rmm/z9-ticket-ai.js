/* Z9 Control Center — The local AI in the ticket desk: the summary beside a ticket, help with writing, and a better title.
   Nothing it writes is saved or sent until the technician does that. Which of them are on is set at Settings, Local AI. */
(() => {
  "use strict";

  const { t, esc, ico, press, askServer, trMsg } = window.Z9Core;
  const opened = new Set(); // the tickets whose summary is open
  const made = new Map(); // ticket id -> its summary, {error} or nothing while it is being written
  const before = new Map(); // ticket id -> the text before the AI changed it

  const MOODS = () => ({ satisfied: ["smile", "var(--green)", t("tktAiSat", "Satisfied")], neutral: ["meh", "var(--muted)", t("tktAiNeu", "Neutral")], dissatisfied: ["frown", "var(--red)", t("tktAiDis", "Dissatisfied")] });
  const title = () => t("tktAiTab", "AI Summary");

  function summaryHtml(id, tools) {
    const s = made.get(id);
    if (!s) return `<div class="hint">${esc(t("commonLoading", "Loading…"))}</div>`;
    if (s.error) return `<div class="hint" style="color:var(--amber)">⚠ ${esc(s.error)}</div>`;
    const part = (name, html) => `<div><b>${esc(name)}</b><div style="white-space:pre-wrap;margin-top:2px">${html}</div></div>`;
    const list = (rows) => `<ul style="margin:0;padding-inline-start:16px">${rows.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
    const mood = MOODS()[s.mood];
    return [
      part(t("tktAiIntent", "Customer intent"), esc(s.intent || "–")),
      part(t("tktAiTalk", "Conversation summary"), esc(s.conversation || "–")),
      tools.questions && s.questions?.length ? part(t("tktAiQuestions", "Open questions"), list(s.questions)) : "",
      tools.events && s.events?.length ? part(t("tktAiEvents", "Upcoming events"), list(s.events)) : "",
      tools.mood && mood ? part(t("tktAiMood", "Customer sentiment"), `<span style="display:inline-flex;gap:5px;align-items:center;color:${mood[1]}">${ico(mood[0], 15)}${esc(mood[2])}</span>`) : "",
      `<div class="hint" style="margin:0">${esc(t("tktAiCheck", "Written by AI. Check that it is right."))}</div>`,
    ].join("");
  }

  // The tab at the side of a ticket, or the open summary in its place.
  function side(tk, tools) {
    if (!tools.summary) return "";
    const id = esc(tk.id);
    if (!opened.has(tk.id)) {
      return `<button type="button" class="btn xs" data-tkt-ai-open="${id}" aria-expanded="false" style="align-self:flex-start">${ico("sparkles", 13)} ${esc(title())}</button>`;
    }
    const button = (what, icon, label) => `<button type="button" class="btn xs" data-tkt-ai-${what}="${id}" title="${esc(label)}" aria-label="${esc(label)}">${icon}</button>`;
    return `<aside aria-label="${esc(title())}" style="border-top:1px solid var(--border);padding-top:10px;display:flex;flex-direction:column;gap:8px;font-size:12px">
      <div style="display:flex;align-items:center;gap:6px"><b style="display:inline-flex;align-items:center;gap:5px;margin-inline-end:auto">${ico("sparkles", 15)}${esc(title())}</b>
        ${button("again", ico("refresh", 13, true), t("commonRefreshBtn", "Refresh"))}${button("close", ico("close", 13, true), t("closeBtn", "Close"))}</div>
      <div data-tkt-ai-text="${id}" data-i18n-skip aria-live="polite" style="display:flex;flex-direction:column;gap:8px">${summaryHtml(tk.id, tools)}</div></aside>`;
  }

  const WRITE = () => [
    ["expand", t("tktAiExpand", "Expand draft into a well-written text")], ["fix", t("tktAiFix", "Fix spelling and grammar")],
    ["simple", t("tktAiSimple", "Make it easy to understand")], ["short", t("tktAiShort", "Shorten to about half")],
  ];

  // Beside the field for a note or a reply.
  function writeMenu(tk, tools) {
    if (!tools.write) return "";
    const label = t("tktAiWrite", "Writing help (AI)");
    return `<details data-tkt-ai-menu="${esc(tk.id)}" style="position:relative">
      <summary class="btn xs" style="list-style:none;cursor:pointer" title="${esc(label)}" aria-label="${esc(label)}">${ico("sparkles", 14, true)}</summary>
      <div style="position:absolute;bottom:100%;inset-inline-start:0;z-index:5;display:flex;flex-direction:column;gap:2px;padding:4px;margin-bottom:4px;min-width:230px;background:var(--panel);border:1px solid var(--border);border-radius:8px">
        ${WRITE().map(([how, text]) => `<button type="button" class="btn xs" data-how="${how}" style="text-align:start;border:0">${esc(text)}</button>`).join("")}
        ${(tools.own || []).map((x) => `<button type="button" class="btn xs" data-how="${esc(x.id)}" data-i18n-skip style="text-align:start;border:0">${esc(x.id === "example" ? t("tktAiOwnMail", "Full e-mail from my notes") : x.name)}</button>`).join("")}
        <button type="button" class="btn xs" data-undo ${before.has(tk.id) ? "" : "hidden"} style="text-align:start;border:0">↩ ${esc(t("mrgUndo", "Undo"))}</button>
      </div></details>`;
  }

  const titleButton = (tk, tools) => (tools.title ? `<button type="button" class="btn xs" data-tkt-ai-title="${esc(tk.id)}" title="${esc(t("tktAiTitle", "Suggest a better title (AI)"))}" aria-label="${esc(t("tktAiTitle", "Suggest a better title (AI)"))}" style="padding:1px 4px">${ico("sparkles", 12, true)}</button>` : "");

  const ofTicket = (box, name, id) => [...box.querySelectorAll(`[${name}]`)].find((el) => el.getAttribute(name) === id);

  async function write(box, id, tools, fresh) {
    made.delete(id);
    const show = () => { const el = ofTicket(box, "data-tkt-ai-text", id); if (el) el.innerHTML = summaryHtml(id, tools); };
    show();
    try {
      made.set(id, (await askServer("/api/v57/tickets/ai-summary", { id, lang: window.Z9I18n?.getLang?.() || "en", fresh })).summary);
    } catch (e) { made.set(id, { error: trMsg(e.message) }); }
    show();
  }

  // The suggestion stands in a field: it can be changed, and is saved only with the button.
  function askTitle(box, id, text, again) {
    const place = ofTicket(box, "data-tkt-name", id);
    place.innerHTML = `<form style="display:flex;gap:4px"><input type="text" id="tkt-ai-title-new" maxlength="180" style="flex:1;min-width:220px" aria-label="${esc(t("ticketTitlePh", "Ticket title"))}" />
      <button type="submit" class="btn xs primary">${esc(t("commonSave", "Save"))}</button><button type="button" class="btn xs" data-no>${esc(t("cancelBtn", "Cancel"))}</button></form>`;
    const input = place.querySelector("input");
    input.value = text;
    input.focus();
    const save = place.querySelector("[type=submit]");
    place.querySelector("form").addEventListener("submit", (e) => e.preventDefault());
    press(save, async () => {
      if (!input.value.trim()) { input.focus(); return; }
      await askServer("/api/v57/tickets/update", { id, title: input.value.trim() });
      input.value = input.defaultValue;
      await again();
    });
    place.querySelector("[data-no]").addEventListener("click", () => { input.value = input.defaultValue; again(); });
  }

  // fieldOf: the field of a ticket where a note or a reply is written. changed: called when its text is another one.
  function bind(box, tools, again, fieldOf, changed) {
    const each = (what, fn) => box.querySelectorAll(`[data-tkt-ai-${what}]`).forEach((el) => fn(el, el.getAttribute(`data-tkt-ai-${what}`)));
    each("open", (b, id) => b.addEventListener("click", async () => {
      opened.add(id);
      made.delete(id);
      await again();
      write(box, id, tools, false);
    }));
    each("close", (b, id) => b.addEventListener("click", () => { opened.delete(id); again(); }));
    each("again", (b, id) => press(b, () => write(box, id, tools, true)));
    each("title", (b, id) => press(b, async () => askTitle(box, id, (await askServer("/api/v57/tickets/ai-title", { id })).title, again)));
    each("menu", (menu, id) => {
      const field = fieldOf(id);
      const undo = menu.querySelector("[data-undo]");
      menu.querySelectorAll("[data-how]").forEach((b) => press(b, async () => {
        const all = field.value;
        // what is marked in the field, or else all of it
        const [from, to] = field.selectionEnd > field.selectionStart ? [field.selectionStart, field.selectionEnd] : [0, all.length];
        if (!all.slice(from, to).trim()) { field.focus(); return; }
        const text = (await askServer("/api/v57/tickets/ai-write", { how: b.dataset.how, text: all.slice(from, to) })).text;
        if (field.value !== all) return; // somebody went on writing: their text stays
        before.set(id, all);
        field.value = (all.slice(0, from) + text + all.slice(to)).slice(0, 2000);
        changed();
        undo.hidden = false;
        menu.open = false;
        field.focus();
      }));
      undo.addEventListener("click", () => {
        field.value = before.get(id) ?? field.value;
        changed();
        before.delete(id);
        undo.hidden = true;
        menu.open = false;
        field.focus();
      });
    });
  }

  window.Z9TicketAi = { side, writeMenu, titleButton, askTitle, bind, written: (id) => before.delete(id) };
})();
