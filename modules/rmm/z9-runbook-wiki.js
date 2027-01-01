/* Z9 Control Center — Knowledge Base: articles in two repositories, internal for technicians and public for customers, with categories,
 * pictures and an optional encrypted password. With the sidebar it is a page of its own (z9-kb-page.js), else a tab of Enterprise Ops. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, postConfirmed, press, askDelete, trMsg, subpages, tellSubpage } = window.Z9Core;
  const { S, refreshRmmCoreCache } = window.Z9RmmStore;
  const Editor = window.Z9TextEditor;
  const TEXT = { max: 100000, maxPicture: 2 * 1024 * 1024, markdown: async (text) => (await postJson("/api/v60/wiki/markdown", { text })).html };
  const REPOS = () => [
    ["internal", "lock", t("kbRepoInternal", "Internal"), t("kbRepoInternalHint", "Only technicians read these articles.")],
    ["public", "globe", t("kbRepoPublic", "Public"), t("kbRepoPublicHint", "Customers read these articles in the customer portal, except drafts.")],
  ];

  let repo = "internal", words = "", category = "";
  let form = null; // what is being written. It stays when somebody looks at another page
  let editor = null; // the field with its text
  let wanted = ""; // the article to show first
  const opened = new Set();

  const custName = (id) => S.customers.find((c) => c.id === id)?.name || id;
  // The customer chosen in the sidebar or in RMM: its articles and those for everybody.
  const isHere = (a) => !S.custFilter || !a.customer_id || a.customer_id === S.custFilter;
  const isFound = (a) => (!category || a.category === category)
    && `${a.title} ${a.category} ${a.body_md} ${(a.tags || []).join(" ")}`.toLowerCase().includes(words.trim().toLowerCase());

  const readFile = (file) => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error(t("tktErrFileGone", "The file {name} is no longer there.", { name: file.name })));
    reader.readAsDataURL(file);
  });

  // --- the form ---------------------------------------------------------------------------------------------------------------
  const keepText = () => { if (form && editor) form.body_html = editor.html; };
  const endForm = () => { form = null; editor = null; };
  const startForm = (a) => {
    editor = null;
    form = a ? { ...a, tags: (a.tags || []).join(", "), secret_snippet: "" }
      : { id: "", title: "", category, repo, draft: false, customer_id: S.customers.some((c) => c.id === S.custFilter) ? S.custFilter : "", tags: "", body_html: "", secret_snippet: "" };
  };

  function formHtml(categories) {
    const field = (id, label, html) => `<div class="field" style="margin:0"><label for="kb-${id}">${esc(label)}</label>${html}</div>`;
    const text = (id, key, more = "") => `<input id="kb-${id}" data-kb-field="${key}" type="text" value="${esc(form[key])}" ${more} />`;
    const row = (html) => `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px">${html}</div>`;
    return `<div class="settings-card" data-kb-form style="margin:0;gap:10px">
      ${row(field("title", t("flowBlkCfgTitle", "Title"), text("title", "title", 'maxlength="200"'))
        + field("category", t("kbCategoryLbl", "Category"), `${text("category", "category", `list="kb-categories" maxlength="60" placeholder="${esc(t("kbCategoryPh", "Category (e.g. Network, Printers)"))}"`)}
          <datalist id="kb-categories">${categories.map((c) => `<option value="${esc(c)}"></option>`).join("")}</datalist>`))}
      ${row(field("repo", t("kbRepo", "Repository"), `<select id="kb-repo" data-kb-field="repo">${REPOS().map(([id, , name]) => `<option value="${id}" ${id === form.repo ? "selected" : ""}>${esc(name)}</option>`).join("")}</select>`)
        + field("customer", t("commonCustomer", "Customer"), `<select id="kb-customer" data-kb-field="customer_id" data-i18n-skip><option value="">${esc(t("kbAllCustomers", "All customers"))}</option>${[...S.customers, ...(form.customer_id && !S.customers.some((c) => c.id === form.customer_id) ? [{ id: form.customer_id }] : [])].map((c) => `<option value="${esc(c.id)}" ${c.id === form.customer_id ? "selected" : ""}>${esc(c.name || c.id)}</option>`).join("")}</select>`)
        + field("tags", t("wikiTagsPh", "Tags (comma-separated)"), text("tags", "tags")))}
      <div class="hint" data-kb-who style="margin:0"></div>
      <div class="field" style="margin:0"><label>${esc(t("kbBody", "Text of the article"))}</label>${Editor.field({ id: "kb-body", label: t("kbBody", "Text of the article"), rows: 12, article: true, hint: "" })}</div>
      ${field("secret", t("wikiSecretPh", "Optional secret (encrypted at rest, shown after Step-Up)"), `<input id="kb-secret" data-kb-field="secret_snippet" type="password" autocomplete="new-password" value="${esc(form.secret_snippet)}" placeholder="${esc(form.has_secret_snippet ? t("wikiSecretKeepPh", "Leave blank to keep existing secret") : "")}" />`)}
      <div class="hint" style="margin:0">${esc(t("kbSecretNeverPortal", "Passwords stay encrypted in Z9 and never appear in the customer portal."))}</div>
      <label class="chk" style="margin:0"><input type="checkbox" data-kb-field="draft" ${form.draft ? "checked" : ""} /> ${esc(t("kbVisDraft", "Draft"))}</label>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap"><button type="button" class="btn primary" data-kb-save>${esc(t("commonSave", "Save"))}</button>
        <button type="button" class="btn" data-kb-cancel>${esc(t("cancelBtn", "Cancel"))}</button><span class="hint" role="status" data-kb-msg style="margin:0"></span></div>
    </div>`;
  }

  function bindForm(box, again) {
    const card = box.querySelector("[data-kb-form]");
    if (!card) return;
    editor = Editor.wake(box, "kb-body", TEXT);
    editor.html = form.body_html || "";
    const sayWho = () => { card.querySelector("[data-kb-who]").textContent = REPOS().find(([id]) => id === form.repo)[3]; };
    card.addEventListener("input", (e) => {
      const key = e.target.dataset.kbField;
      if (key) form[key] = e.target.type === "checkbox" ? e.target.checked : e.target.value;
      sayWho();
    });
    sayWho();
    card.querySelector("[data-kb-cancel]").addEventListener("click", () => { endForm(); again(); });
    press(card.querySelector("[data-kb-save]"), async () => {
      keepText();
      const body = Object.fromEntries(["title", "category", "repo", "draft", "customer_id", "tags", "body_html"].map((k) => [k, form[k]]));
      if (form.id) body.id = form.id;
      if (!form.id || form.secret_snippet) body.secret_snippet = form.secret_snippet;
      let saved;
      try { saved = (await postJson("/api/v60/wiki/save", body)).article; } catch (e) {
        card.querySelector("[data-kb-msg]").textContent = "❌ " + trMsg(e.message);
        return;
      }
      toast(t("commonSaved", "Saved"), "ok");
      endForm();
      wanted = saved.id;
      await again();
    });
  }

  // --- one article ------------------------------------------------------------------------------------------------------------
  const head = (a) => `<summary style="cursor:pointer;padding:10px 12px;font-size:13.5px">
      <span style="display:inline-flex;gap:6px;align-items:center;flex-wrap:wrap;max-width:calc(100% - 24px);vertical-align:middle"><b data-i18n-skip style="font-size:13.5px">${esc(a.title)}</b>
        ${a.draft ? `<span class="badge" style="border-color:var(--amber);color:var(--amber)">${esc(t("kbVisDraft", "Draft"))}</span>` : ""}
        ${a.category ? `<span class="badge" data-i18n-skip>${esc(a.category)}</span>` : ""}
        ${a.customer_id ? `<span class="badge" data-i18n-skip>${esc(custName(a.customer_id))}</span>` : ""}
        ${(a.images || []).length ? `<span class="hint" style="margin:0;display:inline-flex">${ico("image", 13)}</span>` : ""}
        ${a.has_secret_snippet ? `<span class="hint" style="margin:0;display:inline-flex">${ico("key", 13)}</span>` : ""}</span></summary>`;

  function bodyHtml(a) {
    const below = (a.images || []).filter((im) => !im.in_text);
    const src = (im) => `/api/v60/wiki/image/${encodeURIComponent(a.id)}/${encodeURIComponent(im.id)}`;
    const del = t("deleteBtn", "Delete");
    return `<div style="padding:0 12px 12px;display:flex;flex-direction:column;gap:10px">
      <div class="z9-rich" data-i18n-skip style="font-size:13px">${a.body_html || ""}</div>
      ${below.length ? `<div style="display:flex;flex-wrap:wrap;gap:8px">${below.map((im) => `<div style="position:relative;border:1px solid var(--border);border-radius:6px;padding:3px"><a href="${src(im)}" target="_blank" rel="noopener"><img src="${src(im)}" alt="${esc(im.name)}" style="height:96px;max-width:200px;object-fit:cover;border-radius:4px;display:block" /></a><button type="button" class="btn xs" data-kb-pic="${esc(im.id)}" title="${esc(del)}" aria-label="${esc(`${del}: ${im.name}`)}" style="position:absolute;top:4px;right:4px;padding:0 4px">${ico("close", 11, true)}</button></div>`).join("")}</div>` : ""}
      ${(a.tags || []).length ? `<div data-i18n-skip style="display:flex;gap:4px;flex-wrap:wrap">${a.tags.map((x) => `<span class="badge">${esc(x)}</span>`).join("")}</div>` : ""}
      <code data-kb-secret data-i18n-skip hidden style="user-select:all"></code>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
        <button type="button" class="btn xs" data-kb-edit>${ico("edit", 12)} ${esc(t("commonRoleEdit", "Edit"))}</button>
        <button type="button" class="btn xs" data-kb-move>${a.repo === "public" ? `${ico("lock", 12)} ${esc(t("kbToInternal", "Move to Internal"))}` : `${ico("globe", 12)} ${esc(t("kbToPublic", "Move to Public"))}`}</button>
        <button type="button" class="btn xs" data-kb-add>${ico("image", 12)} ${esc(t("kbAddPicture", "Add picture"))}</button><input type="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden />
        ${a.has_secret_snippet ? `<button type="button" class="btn xs" data-kb-reveal>${ico("key", 12)} ${esc(t("wikiShowSecret", "Show secret"))}</button>` : ""}
        <button type="button" class="btn xs danger" data-kb-del>${ico("trash", 12)} ${esc(del)}</button>
        <span class="hint" data-i18n-skip style="margin:0;margin-inline-start:auto">${esc(window.Z9I18n.formatDateTime(a.updated_at) || "")}${a.updated_by ? ` · ${esc(a.updated_by)}` : ""}</span>
      </div></div>`;
  }

  function bindArticle(el, a, again) {
    const on = (sel, fn) => { const b = el.querySelector(sel); if (b) press(b, fn); };
    on("[data-kb-edit]", async () => { startForm(a); await again(); });
    on("[data-kb-move]", async () => {
      const to = a.repo === "public" ? "internal" : "public";
      const who = a.customer_id ? custName(a.customer_id) : t("kbAllCustomers", "All customers");
      if (to === "public" && !a.draft && !(await window.Z9UI.confirm(t("kbToPublicAsk", 'Customers can then read "{name}" in the customer portal: {who}. Move it?', { name: a.title, who })))) return;
      await postJson("/api/v60/wiki/save", { id: a.id, title: a.title, repo: to });
      if (form?.id === a.id) form.repo = to;
      toast(t("commonSaved", "Saved"), "ok");
      await again();
    });
    on("[data-kb-del]", async () => {
      if (!(await askDelete(a.title))) return;
      await postJson("/api/v60/wiki/delete", { id: a.id });
      if (form?.id === a.id) endForm();
      await again();
    });
    on("[data-kb-reveal]", async () => {
      const out = el.querySelector("[data-kb-secret]"), button = el.querySelector("[data-kb-reveal]");
      if (out.hidden) {
        const res = await postConfirmed("/api/v60/wiki/reveal", { id: a.id }, t("wikiShowSecret", "Show secret"));
        if (!res) return;
        out.textContent = res.secret_snippet || "";
      } else out.textContent = "";
      out.hidden = !out.hidden;
      button.textContent = out.hidden ? t("wikiShowSecret", "Show secret") : t("wikiHideSecret", "Hide secret");
    });
    el.querySelectorAll("[data-kb-pic]").forEach((b) => press(b, async () => {
      if (!(await askDelete(a.images.find((im) => im.id === b.dataset.kbPic).name))) return;
      await postJson("/api/v60/wiki/image/delete", { article_id: a.id, image_id: b.dataset.kbPic });
      await again();
    }));
    const file = el.querySelector("input[type=file]");
    el.querySelector("[data-kb-add]").addEventListener("click", () => file.click());
    file.addEventListener("change", async () => {
      if (!file.files[0]) return;
      try {
        await postJson("/api/v60/wiki/image/upload", { article_id: a.id, name: file.files[0].name, data_b64: await readFile(file.files[0]) });
        toast(t("kbPictureAdded", "Picture added."), "ok");
        await again();
      } catch (e) { toast(trMsg(e.message), "err"); }
    });
  }

  // --- the page ---------------------------------------------------------------------------------------------------------------
  async function render(box, again) {
    keepText();
    if (!S.customers.length) await refreshRmmCoreCache().catch(() => {});
    const data = await fetchJson("/api/v60/wiki");
    const articles = data.articles || [], categories = data.categories || [];
    const first = articles.find((a) => a.id === wanted);
    if (first) { repo = first.repo; words = ""; category = ""; opened.add(first.id); }
    if (!categories.includes(category)) category = "";

    keepText(); // also what was written while the list came
    box.innerHTML = `<div style="display:flex;flex-direction:column;gap:10px">
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <span role="group" aria-label="${esc(t("kbRepo", "Repository"))}" data-kb-repos style="display:inline-flex;gap:6px"></span>
        <span class="hint" data-kb-hint style="margin:0;flex:1;min-width:160px"></span>
        <button type="button" class="btn xs primary" data-kb-new>${ico("plus", 13)} ${esc(t("kbNew", "New article"))}</button></div>
      ${form ? formHtml(categories) : ""}
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <input type="search" id="kb-search" value="${esc(words)}" placeholder="${esc(t("kbSearchPh", "Search articles…"))}" aria-label="${esc(t("kbSearchPh", "Search articles…"))}" style="flex:1 1 200px;max-width:420px" />
        ${categories.length ? `<select id="kb-only" aria-label="${esc(t("kbCategoryLbl", "Category"))}" style="flex:0 1 200px"><option value="">${esc(t("kbAllCategories", "All categories"))}</option>${categories.map((c) => `<option value="${esc(c)}" data-i18n-skip ${c === category ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>` : ""}
      </div>
      <div data-kb-list style="display:flex;flex-direction:column;gap:6px"></div></div>`;
    const $ = (sel) => box.querySelector(sel);

    const draw = () => {
      const found = articles.filter((a) => a.id === wanted || (isHere(a) && isFound(a)));
      const shown = found.filter((a) => a.repo === repo);
      $("[data-kb-repos]").innerHTML = REPOS().map(([id, icon, name]) => `<button type="button" class="btn xs ${id === repo ? "primary" : ""}" data-kb-repo="${id}" aria-pressed="${id === repo}">${ico(icon, 12)} ${esc(name)} (${found.filter((a) => a.repo === id).length})</button>`).join("");
      box.querySelectorAll("[data-kb-repo]").forEach((b) => b.addEventListener("click", () => { repo = b.dataset.kbRepo; draw(); tellSubpage(); }));
      $("[data-kb-hint]").textContent = REPOS().find(([id]) => id === repo)[3];
      const list = $("[data-kb-list]");
      list.innerHTML = shown.map((a) => `<details data-kb-item="${esc(a.id)}" style="border:1px solid var(--border);border-radius:8px">${head(a)}</details>`).join("")
        || `<div class="hint">${esc(articles.length ? t("navNothing", "Nothing found.") : t("kbEmpty", "No articles yet."))}</div>`;
      // What is in an article is drawn when somebody opens it.
      list.querySelectorAll("[data-kb-item]").forEach((el) => {
        const a = shown.find((x) => x.id === el.dataset.kbItem);
        const fill = () => {
          if (el.childElementCount > 1) return;
          el.insertAdjacentHTML("beforeend", bodyHtml(a));
          bindArticle(el, a, again);
        };
        if (opened.has(a.id)) { fill(); el.open = true; }
        el.addEventListener("toggle", () => { if (el.open) { opened.add(a.id); fill(); } else opened.delete(a.id); });
      });
    };
    draw();
    tellSubpage();
    bindForm(box, again);
    $("#kb-search").addEventListener("input", (e) => { words = e.target.value; draw(); });
    $("#kb-only")?.addEventListener("change", (e) => { category = e.target.value; draw(); });
    $("[data-kb-new]").addEventListener("click", () => {
      if (!form || form.id) startForm(null);
      again().then(() => $("#kb-title")?.focus());
    });
    if (first) {
      const el = $(`[data-kb-item="${CSS.escape(first.id)}"]`);
      el.style.outline = "2px solid var(--accent, #0ea5e9)";
      el.scrollIntoView({ block: "center" });
    } else if (form) $("[data-kb-form]").scrollIntoView({ block: "nearest" });
    wanted = "";
  }

  subpages.kb = {
    list: () => REPOS().map(([id, , label]) => ({ id, label })),
    current: () => repo,
    open: (id) => { repo = id; document.getElementById("tab-kb").click(); },
  };
  window.Z9OpsWindow.addTab("wiki", () => t("kbTitle", "Knowledge Base"), render);
  window.Z9KnowledgeBase = { render, want: (id) => { wanted = id || ""; } };
})();
