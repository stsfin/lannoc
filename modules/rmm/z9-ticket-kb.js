/* Z9 Control Center — The knowledge base in a ticket: the article that solved it, and putting the text of an article into the answer.
 * Passwords of articles never come along: the list that the server sends has none. */
(() => {
  "use strict";

  const { t, esc, ico, toast, press, fetchJson } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  const open = (id) => window.Z9Features.open("sidebar", () => window.Z9KbPage.openArticle(id)); // without an id: the list

  const button = () => `<button type="button" class="btn xs" data-kb-insert>${ico("book", 13)} ${esc(t("kbInsertAnswer", "Insert KB article"))}</button>`;

  const side = (tk) => `<div style="font-size:12px;display:flex;flex-direction:column;gap:4px">
      <span class="hint" style="margin:0;font-size:11.5px">${esc(t("kbSolvedBy", "Solved by article"))}</span>
      ${tk.kb_article_id
        ? `<div style="display:flex;gap:4px;align-items:center;flex-wrap:wrap"><button type="button" class="btn xs" data-kb-open="${esc(tk.kb_article_id)}" data-i18n-skip>${ico("book", 12)} ${esc(tk.kb_article_title || tk.kb_article_id)}</button><button type="button" class="btn xs" data-kb-clear title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">${ico("close", 11, true)}</button></div>`
        : `<button type="button" class="btn xs" data-kb-link style="align-self:flex-start">${ico("book", 12)} ${esc(t("kbLinkArticle", "Link KB article"))}</button>`}
    </div>`;

  const badges = (a) => `<span style="display:inline-flex;gap:4px">${a.draft ? `<span class="badge">${esc(t("kbVisDraft", "Draft"))}</span>` : ""}<span class="badge">${esc(a.repo === "public" ? t("kbRepoPublic", "Public") : t("kbRepoInternal", "Internal"))}</span></span>`;

  async function pick(title, fits, onPick) {
    const all = ((await fetchJson("/api/v60/wiki")).articles || []).filter(fits);
    window.Z9UI.openModal({
      title, icon: "book", maxWidth: "560px",
      bodyHtml: `<input type="search" id="tkt-kb-q" placeholder="${esc(t("kbSearchPh", "Search articles…"))}" aria-label="${esc(t("kbSearchPh", "Search articles…"))}" style="width:100%;margin-bottom:8px" /><div id="tkt-kb-list" style="display:flex;flex-direction:column;gap:6px;max-height:360px;overflow:auto"></div>`,
      onMount: (bd, close) => {
        const list = bd.querySelector("#tkt-kb-list"), q = bd.querySelector("#tkt-kb-q");
        const draw = () => {
          const want = q.value.trim().toLowerCase();
          const hits = all.filter((a) => `${a.title} ${a.category || ""} ${(a.tags || []).join(" ")} ${a.body_md || ""}`.toLowerCase().includes(want));
          list.innerHTML = hits.map((a) => `<button type="button" class="btn xs" data-pick="${esc(a.id)}" style="justify-content:space-between;text-align:start;padding:7px 9px"><span data-i18n-skip><b>${esc(a.title)}</b>${a.category ? ` · <span class="hint">${esc(a.category)}</span>` : ""}</span>${badges(a)}</button>`).join("") || `<div class="hint">${esc(all.length ? t("navNothing", "Nothing found.") : t("kbEmpty", "No articles yet."))}</div>`;
          list.querySelectorAll("[data-pick]").forEach((b) => press(b, async () => { await onPick(all.find((a) => a.id === b.dataset.pick)); close(); }));
        };
        q.addEventListener("input", draw);
        draw();
        q.focus();
      },
    });
  }

  function bind(box, tk, d, text, keep) {
    const own = (a) => !a.customer_id || a.customer_id === tk.customer_id; // never one of another customer
    const on = (sel, fn) => { const b = box.querySelector(sel); if (b) press(b, fn); };
    const link = async (id) => { await Desk.change({ id: tk.id, kb_article_id: id }); await d.again(); };
    // The text can go to the customer: only what customers may read.
    on("[data-kb-insert]", () => pick(t("kbInsertAnswer", "Insert KB article"), (a) => own(a) && a.repo === "public" && !a.draft, async (a) => {
      text.html = `${text.html ? `${text.html}<div><br></div>` : ""}<div><b>${esc(a.title)}</b></div>${(a.body_html || "").replace(/<img [^>]*>/g, "")}`; // the pictures belong to the article
      keep();
      if (!tk.kb_article_id) await link(a.id);
    }));
    on("[data-kb-link]", () => pick(t("kbLinkArticle", "Link KB article"), own, async (a) => { await link(a.id); toast(t("commonSaved", "Saved"), "ok"); }));
    on("[data-kb-clear]", () => link(""));
    box.querySelector("[data-kb-open]")?.addEventListener("click", (e) => open(e.currentTarget.dataset.kbOpen));
  }

  Desk.kb = { button, side, bind, open };
})();
