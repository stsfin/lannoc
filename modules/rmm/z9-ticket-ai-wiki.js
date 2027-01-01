/* Z9 Control Center — The local AI between a ticket and the knowledge base: the pages that fit, and a new page from a solved ticket.
   A draft is saved only when somebody has read it and presses Save. */
(() => {
  "use strict";

  const { t, esc, ico, press, askServer, postJson, toast } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  const Editor = window.Z9TextEditor;
  const found = new Map(); // ticket id -> the pages that fit

  function side(tk, tools) {
    const pages = found.get(tk.id);
    const draft = tools.draft && Desk.isDone(tk) ? `<button type="button" class="btn xs" data-wiki-draft style="align-self:flex-start">${ico("fileText", 13)} ${esc(t("tktAiDraft", "Knowledge Base: draft a page (AI)"))}</button>` : "";
    if (!tools.wiki) return draft;
    return `<div style="display:flex;flex-direction:column;gap:6px;font-size:12px">
      <button type="button" class="btn xs" data-wiki-find style="align-self:flex-start">${ico("book", 13)} ${esc(t("tktAiWiki", "Knowledge Base: pages that fit (AI)"))}</button>
      ${pages ? pages.map((p, i) => `<button type="button" data-wiki-page="${i}" data-i18n-skip style="all:unset;cursor:pointer;color:var(--accent)">${esc(p.title)}</button>`).join("") || `<div class="hint" style="margin:0">${esc(t("tktAiWikiNone", "Knowledge Base: no page fits."))}</div>` : ""}</div>${draft}`;
  }

  function showPage(page) {
    window.Z9UI.openModal({
      title: page.title, icon: "book", maxWidth: "680px",
      bodyHtml: `<div class="z9-rich" data-i18n-skip style="font-size:13px">${page.body_html || ""}</div>`,
      footerHtml: `<button type="button" class="btn xs" data-wiki>${esc(t("kbTitle", "Knowledge Base"))}</button><button type="button" class="btn xs primary" data-close>${esc(t("closeBtn", "Close"))}</button>`,
      onMount: (bd, close) => {
        bd.querySelector("[data-close]").addEventListener("click", close);
        bd.querySelector("[data-wiki]").addEventListener("click", () => { close(); Desk.kb.open(page.id); });
      },
    });
  }

  function askPage(tk, page) {
    const field = (id, label, html) => `<div class="field"><label for="tkt-wiki-${id}">${esc(label)}</label>${html}</div>`;
    window.Z9UI.openModal({
      title: t("tktAiDraft", "Knowledge Base: draft a page (AI)"), icon: "fileText", maxWidth: "720px",
      bodyHtml: `<p class="hint" style="color:var(--amber)">${esc(t("tktAiDraftHint", "The AI wrote this from the ticket. Check every step, and take out what others should not read."))}</p>
        <p class="hint">${esc(t("kbRepoInternal", "Internal"))}: ${esc(t("kbRepoInternalHint", "Only technicians read these articles."))}</p>
        ${field("title", t("flowBlkCfgTitle", "Title"), `<input type="text" id="tkt-wiki-title" maxlength="200" value="${esc(page.title)}" />`)}
        ${field("tags", t("wikiTagsPh", "Tags (comma-separated)"), `<input type="text" id="tkt-wiki-tags" value="${esc((tk.tags || []).join(", "))}" />`)}
        <div class="field"><label>${esc(t("kbBody", "Text of the article"))}</label>${Editor.field({ id: "tkt-wiki-body", label: t("kbBody", "Text of the article"), rows: 14, article: true, hint: "" })}</div>
        ${tk.customer_id ? `<label class="chk"><input type="checkbox" id="tkt-wiki-cust" checked /><span>${esc(t("tktAiDraftCust", "Only for {name}", { name: tk.customer_name || tk.customer_id }))}</span></label>` : ""}`,
      footerHtml: `<button type="button" class="btn xs" data-no>${esc(t("cancelBtn", "Cancel"))}</button><button type="button" class="btn xs primary" data-yes>${esc(t("commonSave", "Save"))}</button>`,
      onMount: (bd, close) => {
        const $ = (id) => bd.querySelector(`#tkt-wiki-${id}`);
        const text = Editor.wake(bd, "tkt-wiki-body", { max: 100000, maxPicture: 2 * 1024 * 1024, markdown: async (md) => (await postJson("/api/v60/wiki/markdown", { text: md })).html });
        text.html = page.body_html;
        bd.querySelector("[data-no]").addEventListener("click", close);
        press(bd.querySelector("[data-yes]"), async () => {
          await postJson("/api/v60/wiki/save", { title: $("title").value, tags: $("tags").value, body_html: text.html, customer_id: $("cust")?.checked ? tk.customer_id : "" });
          toast(t("commonSaved", "Saved"), "ok");
          found.delete(tk.id);
          close();
        });
      },
    });
  }

  function bind(box, tk, d) {
    press(box.querySelector("[data-wiki-find]"), async () => {
      found.set(tk.id, (await askServer("/api/v57/tickets/ai-wiki", { id: tk.id })).pages);
      await d.again();
    });
    press(box.querySelector("[data-wiki-draft]"), async () => askPage(tk, await askServer("/api/v57/tickets/ai-draft", { id: tk.id, lang: window.Z9I18n.getLang() })));
    box.querySelectorAll("[data-wiki-page]").forEach((b) => b.addEventListener("click", () => showPage(found.get(tk.id)[Number(b.dataset.wikiPage)])));
  }

  Desk.wiki = { side, bind };
})();
