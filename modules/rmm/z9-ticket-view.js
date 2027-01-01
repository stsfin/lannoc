/* Z9 Control Center — The page of one ticket: the conversation with the field for an answer, and its facts at the side. Only here can somebody
 * write in a ticket. A text that isn't sent yet stays with its ticket until it is sent or thrown away. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, askServer, serverText, drawCard, press, askDelete } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  const { S, custOptions } = window.Z9RmmStore;
  const ai = window.Z9TicketAi;
  const when = (x) => window.Z9I18n.formatDateTime(x) || "";

  // One message. From the customer: at the start of the line. From us: further in, and marked when the customer does not see it.
  function message({ id, author, at, text, mailed_to: mailedTo, from_ticket: from }, people, first) {
    const outside = Desk.isOutside(author);
    const inside = !outside && !mailedTo && !first;
    const edge = outside ? "var(--accent)" : mailedTo ? "var(--green)" : inside ? "var(--amber)" : "var(--border)";
    return `<div style="border:1px solid var(--border);border-inline-start:3px solid ${edge};border-radius:8px;padding:8px 10px;${outside || first ? "margin-inline-end:24px" : "margin-inline-start:24px"}">
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;font-size:12px">${Desk.who(author)}<span class="hint" style="margin:0">${esc(when(at))}${mailedTo ? ` · ${esc(serverText("tktMailedTo", "sent to {to}", { to: mailedTo }))}` : ""}${from ? ` · ${esc(from)}` : ""}</span>
        ${inside ? `<span class="hint" style="margin:0;color:var(--amber)">${esc(t("tktInternal", "Only in Z9: the customer does not see it"))}</span>` : ""}<span style="margin-inline-start:auto">${Desk.links.splitButton(id)}</span></div>
      <div data-i18n-skip style="white-space:pre-wrap;overflow-wrap:anywhere;margin-top:4px">${inside ? Desk.people.marked(text || "", people) : esc(text)}</div></div>`;
  }

  const field = (label, html) => `<label style="display:flex;flex-direction:column;gap:3px;font-size:11.5px"><span class="hint" style="margin:0">${esc(label)}</span>${html}</label>`;
  const fact = (label, html) => `<div style="font-size:12px"><span class="hint" style="margin:0;display:block;font-size:11.5px">${esc(label)}</span>${html}</div>`;
  const select = (name, html) => `<select data-field="${name}">${html}</select>`;

  Desk.views.ticket = (box, d, fresh) => {
    const tk = d.all.find((x) => x.id === d.id);
    const canReply = d.canMail && tk.requester_email;
    const way = Desk.WAYS()[tk.way_in] || Desk.WAYS().other;
    const account = window.Z9UserMenu.account();
    drawCard(box, `
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px">
        <button type="button" class="btn xs" data-back>${ico("arrowLeft", 13)} ${esc(t("tktAll", "All tickets"))}</button>
        <h3 style="margin:0;flex:1 1 300px;font-size:16px;display:flex;gap:6px;flex-wrap:wrap;align-items:center"><span data-tkt-name="${esc(tk.id)}" style="display:inline-flex;gap:6px;align-items:center;flex-wrap:wrap"><span data-i18n-skip>${esc(tk.title || tk.id)}</span>
          <button type="button" class="btn xs" data-rename title="${esc(t("commonRoleEdit", "Edit"))}" aria-label="${esc(t("commonRoleEdit", "Edit"))}" style="padding:1px 4px">${ico("edit", 12, true)}</button>${ai.titleButton(tk, d.tools)}</span> <code style="font-size:12px;font-weight:400">${esc(tk.id)}</code></h3>
        ${Desk.isDone(tk) ? "" : `<button type="button" class="btn xs" data-close-as>${ico("check", 13)} ${esc(t("tktCloseAs", "Close with a reason"))}</button>`}
        <button type="button" class="btn xs" data-copy-link title="${esc(t("tktCopyLink", "Copy the link to this ticket"))}" aria-label="${esc(t("tktCopyLink", "Copy the link to this ticket"))}">${ico("link", 13, true)}</button>
        ${Desk.links.mergeButton(tk)}
        <button type="button" class="btn xs" data-delete title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">${ico("trash", 13, true)}</button>
      </div>${Desk.links.banner(tk)}
      <div style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start">
        <div style="flex:999 1 420px;min-width:0;display:flex;flex-direction:column;gap:8px;font-size:12.5px">
          ${message({ id: "first", author: tk.created_by, at: tk.created_at, text: tk.description || "—", mailed_to: tk.mailed_to }, d.people, true)}
          ${(tk.notes || []).map((n) => message(n, d.people)).join("")}
          <textarea id="tkt-text" rows="6" maxlength="2000" aria-label="${esc(t("tktWriteHere", "Answer or note"))}" placeholder="${esc(t("tktWriteHere", "Answer or note"))}" style="margin-top:6px"></textarea>
          ${canReply && account?.signature ? `<div class="hint" data-i18n-skip title="${esc(t("tktSign", "E-mail signature"))}" style="margin:0;padding-inline-start:10px;border-inline-start:2px solid var(--border);white-space:pre-line">${ico("mail", 12)} ${esc(account.signature)}</div>` : ""}
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">${ai.writeMenu(tk, d.tools)}
            <button type="button" class="btn xs" data-kb-insert>${ico("book", 13)} ${esc(t("kbInsertAnswer", "Insert KB article"))}</button>
            <button type="button" class="btn xs" data-discard hidden>${esc(t("tktDiscard", "Discard text"))}</button>
            <span style="margin-inline-start:auto"></span>
            <button type="button" class="btn xs" data-note>${esc(t("tktNoteAdd", "Add note"))}</button>
            ${canReply ? `<button type="button" class="btn xs primary" data-reply title="${esc(tk.requester_email)}">${ico("mail", 13)} ${esc(t("tktReply", "Reply by email"))}</button>` : ""}
          </div>
        </div>
        <div style="flex:1 1 230px;display:flex;flex-direction:column;gap:10px">
          ${tk.sla_breached ? `<div style="color:var(--red);font-size:12px;display:flex;gap:5px;align-items:center">${ico("clock", 13)}${esc(t("tktOverdue", "Overdue since {when}", { when: when(tk.sla_due_at) }))}</div>` : ""}
          ${field(t("commonColStatus", "Status"), select("status", Desk.options(Desk.STATES(), tk.status || "open")))}
          ${Desk.pending.side(tk)}
          ${tk.close_reason ? fact(t("slogReason", "Reason"), esc(Desk.REASONS()[tk.close_reason] || tk.close_reason)) : ""}
          ${field(t("flowBlkCfgPriority", "Priority"), select("priority", Desk.options(Desk.PRIORITIES(), tk.priority || "medium")))}
          ${field(t("tktAssigned", "Assigned to"), select("assignee", Desk.assigneeOptions(d.people, tk.assignee || "")))}
          ${account?.username && !Desk.isMine(tk) ? `<button type="button" class="btn xs" data-mine style="align-self:flex-start">${esc(t("tktToMe", "Assign to me"))}</button>` : ""}
          ${field(t("commonCustomer", "Customer"), select("customer_id", custOptions(tk.customer_id || "", tk.customer_name)))}
          ${tk.customer_name && !tk.customer_id ? `<div class="hint" data-i18n-skip style="margin:-6px 0 0">${esc(tk.customer_name)}</div>` : ""}
          ${field(t("commonSite", "Site"), select("site", Desk.siteOptions(tk.customer_id, tk.site || "")))}
          ${field(t("tktRequester", "E-mail address of the customer"), `<input type="email" data-field="requester_email" maxlength="254" value="${esc(tk.requester_email || "")}" />`)}
          ${tk.agent_id || tk.hostname ? fact(t("commonRmmColEndpoint", "Endpoint"), tk.agent_id ? `<button type="button" class="btn xs" data-agent="${esc(tk.agent_id)}" data-i18n-skip>${ico("monitor", 12)} ${esc(tk.hostname || tk.agent_id)}</button>` : esc(tk.hostname)) : ""}
          ${fact(t("tktVia", "How it came in"), `<span style="display:inline-flex;gap:5px;align-items:center">${ico(way[0], 13)}${esc(way[1])}</span>`)}
          ${fact(t("tktLast", "Last contact"), esc(when(tk.last_contact_at)))}
          ${Desk.tags.side(tk, d)}
          ${Desk.checklist.side(tk, d)}
          ${Desk.links.side(tk, d)}
          <div style="font-size:12px;display:flex;flex-direction:column;gap:4px">
            <span class="hint" style="margin:0;font-size:11.5px">${esc(t("kbSolvedBy", "Solved by article"))}</span>
            ${tk.kb_article_id
              ? `<div style="display:flex;gap:4px;align-items:center;flex-wrap:wrap"><button type="button" class="btn xs" data-kb-open="${esc(tk.kb_article_id)}" data-i18n-skip>${ico("book", 12)} ${esc(tk.kb_article_title || tk.kb_article_id)}</button><button type="button" class="btn xs" data-kb-clear title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button></div>`
              : `<button type="button" class="btn xs" data-kb-link style="align-self:flex-start">${ico("book", 12)} ${esc(t("kbLinkArticle", "Link KB article"))}</button>`}
          </div>
          ${ai.side(tk, d.tools)}${Desk.wiki.side(tk, d.tools)}
        </div>
      </div>`, fresh);

    const text = box.querySelector("#tkt-text"), discard = box.querySelector("[data-discard]");
    const keep = () => { if (text.value) Desk.drafts.set(tk.id, text.value); else Desk.drafts.delete(tk.id); discard.hidden = !text.value.trim(); };
    text.value = Desk.drafts.get(tk.id) || "";
    keep();
    text.addEventListener("input", keep);
    const button = (sel, run) => press(box.querySelector(sel), run);
    const sends = (sel, run) => button(sel, async () => {
      if (!text.value.trim()) { text.focus(); return; }
      await run(text.value);
      text.value = "";
      keep();
      ai.written(tk.id);
      await d.again(true);
    });
    sends("[data-note]", async (note) => Desk.people.report((await Desk.change({ id: tk.id, note })).named));
    sends("[data-reply]", async (body) => {
      await askServer("/api/v57/tickets/reply", { id: tk.id, text: body });
      toast(serverText("tktMailedTo", "sent to {to}", { to: tk.requester_email }), "ok");
    });
    button("[data-discard]", async () => {
      if (!(await window.Z9UI.confirm(t("tktDiscardAsk", "Throw away the text that has not been sent?"), { danger: true }))) return;
      text.value = "";
      keep();
      ai.written(tk.id);
    });
    box.querySelector("[data-back]").addEventListener("click", () => d.go("list"));
    box.querySelector("[data-agent]")?.addEventListener("click", (e) => { document.getElementById("v60-ent-modal")?.remove(); window.Z9RmmConsole.openAgent(e.currentTarget.dataset.agent); });
    button("[data-mine]", async () => { await Desk.change({ id: tk.id, assignee: account.username }); await d.again(); });
    const closeIt = async () => {
      const reason = await Desk.askReason([tk]);
      if (reason) await Desk.change({ id: tk.id, status: "closed", close_reason: reason });
      return d.again();
    };
    button("[data-close-as]", closeIt);
    button("[data-copy-link]", () => window.Z9Core.copyText(window.Z9TicketLink.address(tk.id)));
    button("[data-delete]", async () => {
      if (!(await askDelete(tk.title || tk.id))) return;
      await window.Z9Core.postJson("/api/v57/tickets/delete", { id: tk.id });
      Desk.drafts.delete(tk.id);
      await d.go("list");
    });
    box.querySelector("[data-rename]").addEventListener("click", () => ai.askTitle(box, tk.id, tk.title, d.again));
    // A choice is saved at once, and put back when that fails.
    box.querySelectorAll("[data-field]").forEach((el) => el.addEventListener("change", async () => {
      const name = el.dataset.field;
      if (name === "status" && el.value === "closed") { el.value = tk.status || "open"; await closeIt().catch((e) => toast(trMsg(e.message), "err")); return; }
      const open = name === "status" && el.value === "resolved" && Desk.checklist.openText([tk]);
      if (open && !(await window.Z9UI.confirm(open))) { el.value = tk.status || "open"; return; }
      el.disabled = true;
      try {
        await Desk.change({ id: tk.id, [name]: el.value });
        toast(t("commonSaved", "Saved"), "ok");
        el.defaultValue = el.value; // it is no longer something that was typed and not saved
        [...(el.options || [])].forEach((o) => { o.defaultSelected = o.value === el.value; });
        await d.again();
      } catch (e) {
        el.value = tk[name] || { status: "open", priority: "medium" }[name] || "";
        toast(trMsg(e.message), "err");
      }
      el.disabled = false;
    }));
    Desk.people.bind(box, text, d);
    Desk.pending.bind(box, tk, d);
    Desk.tags.bind(box, tk, d);
    Desk.checklist.bind(box, tk, d);
    Desk.links.bind(box, tk, d);
    Desk.wiki.bind(box, tk, d);
    ai.bind(box, d.tools, d.again, () => text, keep);

    // Knowledge base: link the article that solved this ticket, or insert an article's text into the answer with one click (never includes secrets).
    const pickKbArticle = async (title, onPick) => {
      const res = await window.Z9Core.fetchJson("/api/v60/wiki");
      const all = (res.articles || []).filter((a) => !a.customer_id || !tk.customer_id || a.customer_id === tk.customer_id);
      window.Z9UI.openModal({
        title, icon: "book", maxWidth: "560px",
        bodyHtml: `<input type="search" id="tkt-kb-q" placeholder="${esc(t("kbSearchPh", "Search articles…"))}" style="width:100%;margin-bottom:8px" /><div id="tkt-kb-list" style="display:flex;flex-direction:column;gap:6px;max-height:360px;overflow:auto"></div>`,
        footerHtml: `<button type="button" class="btn xs" data-close>${esc(t("closeBtn", "Close"))}</button>`,
        onMount: (bd, close) => {
          bd.querySelector("[data-close]").addEventListener("click", close);
          const list = bd.querySelector("#tkt-kb-list"), qEl = bd.querySelector("#tkt-kb-q");
          const draw = () => {
            const q = qEl.value.trim().toLowerCase();
            const hits = all.filter((a) => !q || `${a.title} ${a.category || ""} ${(a.tags || []).join(" ")} ${a.body_md || ""}`.toLowerCase().includes(q));
            list.innerHTML = hits.map((a) => `<button type="button" class="btn xs" data-pick="${esc(a.id)}" style="justify-content:space-between;text-align:start;padding:7px 9px"><span data-i18n-skip><b>${esc(a.title)}</b>${a.category ? ` · <span class="hint">${esc(a.category)}</span>` : ""}</span><span class="badge">${esc(a.visibility === "customer" ? t("kbVisCustomer", "Customers (Portal)") : a.visibility === "draft" ? t("kbVisDraft", "Draft") : t("kbVisInternal", "Technicians only"))}</span></button>`).join("") || `<div class="hint">${esc(t("wikiEmpty", "No runbooks yet."))}</div>`;
            list.querySelectorAll("[data-pick]").forEach((b) => b.addEventListener("click", async () => {
              const art = all.find((x) => x.id === b.dataset.pick);
              if (art) await onPick(art);
              close();
            }));
          };
          qEl.addEventListener("input", draw);
          draw();
          setTimeout(() => qEl.focus(), 20);
        },
      });
    };
    button("[data-kb-insert]", () => pickKbArticle(t("kbInsertAnswer", "Insert KB article"), async (art) => {
      const snippet = `${art.title}\n\n${art.body_md || ""}`.trim();
      text.value = text.value.trim() ? `${text.value.trimEnd()}\n\n${snippet}` : snippet;
      keep();
      if (!tk.kb_article_id) {
        await Desk.change({ id: tk.id, kb_article_id: art.id });
        await d.again();
      }
      text.focus();
    }));
    button("[data-kb-link]", () => pickKbArticle(t("kbLinkArticle", "Link KB article"), async (art) => {
      await Desk.change({ id: tk.id, kb_article_id: art.id });
      toast(t("commonSaved", "Saved"), "ok");
      await d.again();
    }));
    button("[data-kb-clear]", async () => {
      await Desk.change({ id: tk.id, kb_article_id: "" });
      await d.again();
    });
    box.querySelector("[data-kb-open]")?.addEventListener("click", (e) => window.Z9OpsWindow.open("wiki", e.currentTarget.dataset.kbOpen));
  };
})();
