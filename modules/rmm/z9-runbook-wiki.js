/* Z9 Control Center — Knowledge Base (Runbook Wiki): categorized articles with draft/technician/customer visibility, pictures, and an optional encrypted secret. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, postConfirmed, drawCard, press, askDelete } = window.Z9Core;

  const VIS_LABEL = () => ({
    draft: t("kbVisDraft", "Draft"),
    internal: t("kbVisInternal", "Technicians only"),
    customer: t("kbVisCustomer", "Customers (Portal)"),
  });
  const VIS_COLOR = { draft: "var(--amber)", internal: "var(--accent)", customer: "var(--green)" };

  function readFileAsBase64(file) {
    return new Promise((resolve, reject) => {
      const fr = new FileReader();
      fr.onload = () => resolve(String(fr.result || ""));
      fr.onerror = () => reject(new Error("Could not read file."));
      fr.readAsDataURL(file);
    });
  }

  async function render(box, again, fresh) {
    const rmmStore = window.Z9RmmStore;
    if (rmmStore && !(rmmStore.S.customers || []).length) {
      await rmmStore.refreshRmmCoreCache().catch(() => {});
    }
    const custs = rmmStore?.S?.customers || [];
    const custName = (cid) => (!cid ? "" : custs.find((c) => c.id === cid)?.name || cid);
    const data = await fetchJson("/api/v60/wiki");
    const articles = data.articles || [];
    const categories = data.categories || [];
    const visMap = VIS_LABEL();

    if (fresh === true || !articles.some((a) => a.id === box.dataset.editing)) box.dataset.editing = "";
    const fltQ = (box.dataset.fltQ || "").trim().toLowerCase();
    const fltCat = box.dataset.fltCat || "";
    const fltVis = box.dataset.fltVis || "";

    const shown = articles.filter((a) => {
      if (fltCat && (a.category || "") !== fltCat) return false;
      if (fltVis && (a.visibility || "internal") !== fltVis) return false;
      if (fltQ && !`${a.title || ""} ${a.category || ""} ${a.body_md || ""} ${(a.tags || []).join(" ")}`.toLowerCase().includes(fltQ)) return false;
      return true;
    });

    const custOptHtml = `<option value="">${esc(t("kbAllCustomers", "All customers"))}</option>${custs.map((c) => `<option value="${esc(c.id)}">${esc(c.name || c.id)}</option>`).join("")}`;

    drawCard(box, `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("book", 14)} ${esc(t("kbTitle", "Knowledge Base"))}</h4>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
              <input id="v60-wk-title" type="text" placeholder="${esc(t("wikiTitlePh", "SOP / runbook title"))}" />
              <input id="v60-wk-cat" type="text" list="v60-wk-cat-list" maxlength="60" placeholder="${esc(t("kbCategoryPh", "Category (e.g. Network, Printers)"))}" />
              <datalist id="v60-wk-cat-list">${categories.map((c) => `<option value="${esc(c)}"></option>`).join("")}</datalist>
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px">
              <select id="v60-wk-vis" aria-label="${esc(t("kbVisibilityLbl", "Visibility"))}">
                <option value="internal">${esc(visMap.internal)}</option>
                <option value="draft">${esc(visMap.draft)}</option>
                <option value="customer">${esc(visMap.customer)}</option>
              </select>
              <select id="v60-wk-cust" aria-label="${esc(t("commonCustomer", "Customer"))}">${custOptHtml}</select>
              <input id="v60-wk-tags" type="text" placeholder="${esc(t("wikiTagsPh", "Tags (comma-separated)"))}" />
            </div>
            <textarea id="v60-wk-body" rows="3" placeholder="${esc(t("wikiBodyPh", "SOP steps in Markdown…"))}"></textarea>
            <input id="v60-wk-secret" type="password" autocomplete="new-password" placeholder="${esc(t("wikiSecretPh", "Optional secret (encrypted at rest, shown after Step-Up)"))}" />
            <div class="hint" style="margin:0;font-size:11.5px">${esc(t("kbSecretNeverPortal", "Passwords stay encrypted in Z9 and never appear in the customer portal."))}</div>
            <div><button type="button" class="btn primary xs" id="v60-wk-save">${esc(t("wikiSave", "Save runbook"))}</button> <button type="button" class="btn xs" id="v60-wk-cancel" hidden>${esc(t("cancelBtn", "Cancel"))}</button> <span id="v60-wk-msg" class="hint" role="status" style="font-size:12px"></span></div>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px;align-items:center">
            <input id="v60-wk-search" type="search" value="${esc(box.dataset.fltQ || "")}" placeholder="${esc(t("kbSearchPh", "Search articles…"))}" style="flex:1 1 180px" />
            <select id="v60-wk-flt-cat" aria-label="${esc(t("kbCategoryLbl", "Category"))}" style="flex:0 1 160px">
              <option value="">${esc(t("kbAllCategories", "All categories"))}</option>
              ${categories.map((c) => `<option value="${esc(c)}" ${c === fltCat ? "selected" : ""}>${esc(c)}</option>`).join("")}
            </select>
            <select id="v60-wk-flt-vis" aria-label="${esc(t("kbVisibilityLbl", "Visibility"))}" style="flex:0 1 160px">
              <option value="">${esc(t("kbAllVisibility", "All visibility"))}</option>
              <option value="draft" ${fltVis === "draft" ? "selected" : ""}>${esc(visMap.draft)}</option>
              <option value="internal" ${fltVis === "internal" ? "selected" : ""}>${esc(visMap.internal)}</option>
              <option value="customer" ${fltVis === "customer" ? "selected" : ""}>${esc(visMap.customer)}</option>
            </select>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">
            ${shown.map((a) => {
              const vis = a.visibility || "internal";
              const imgs = a.images || [];
              return `<div data-ops-item="${esc(a.id)}" style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
                <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
                  <span style="display:inline-flex;flex-wrap:wrap;gap:4px;align-items:center">
                    <b>${esc(a.title)}</b>
                    <span class="badge" style="border-color:${VIS_COLOR[vis] || "var(--border)"};color:${VIS_COLOR[vis] || "inherit"}">${esc(visMap[vis] || vis)}</span>
                    ${a.category ? `<span class="badge">${esc(a.category)}</span>` : ""}
                    ${a.customer_id ? `<span class="badge">${esc(custName(a.customer_id))}</span>` : ""}
                    ${(a.tags || []).map((x) => `<span class="badge">${esc(x)}</span>`).join("")}
                  </span>
                  <span style="display:inline-flex;gap:4px;flex-shrink:0">
                    <label class="btn xs" style="cursor:pointer;margin:0" title="${esc(t("kbAddPicture", "Add picture"))}">${ico("upload", 12)} ${esc(t("kbAddPicture", "Add picture"))}<input type="file" accept="image/png,image/jpeg,image/webp,image/gif" data-wk-img-add="${esc(a.id)}" hidden /></label>
                    ${a.has_secret_snippet ? `<button type="button" class="btn xs" data-wk-reveal="${esc(a.id)}">${esc(t("wikiShowSecret", "Show secret"))}</button>` : ""}
                    <button type="button" class="btn xs" data-wk-edit="${esc(a.id)}">${esc(t("commonRoleEdit", "Edit"))}</button>
                    <button type="button" class="btn xs" data-wk-del="${esc(a.id)}" title="${esc(t("wikiDel", "Delete runbook"))}" aria-label="${esc(t("wikiDel", "Delete runbook"))}">✕</button>
                  </span>
                </div>
                <div class="hint" style="white-space:pre-wrap;margin-top:4px">${esc(a.body_md)}</div>
                ${imgs.length ? `<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:8px">${imgs.map((im) => `<div style="position:relative;border:1px solid var(--border);border-radius:6px;padding:3px;background:var(--bg-2)"><a href="/api/v60/wiki/image/${encodeURIComponent(a.id)}/${encodeURIComponent(im.id)}" target="_blank" rel="noopener"><img src="/api/v60/wiki/image/${encodeURIComponent(a.id)}/${encodeURIComponent(im.id)}" alt="${esc(im.name)}" style="height:68px;max-width:140px;object-fit:cover;border-radius:4px;display:block" /></a><button type="button" class="btn xs" data-wk-img-del="${esc(a.id)}::${esc(im.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}" style="position:absolute;top:2px;right:2px;padding:0 4px">✕</button></div>`).join("")}</div>` : ""}
                ${a.has_secret_snippet ? `<div class="hint" data-wk-sec-out="${esc(a.id)}" style="margin-top:4px;font-family:monospace;font-size:11.5px;display:none"></div>` : ""}
              </div>`;
            }).join("") || `<div class="hint">${esc(t("wikiEmpty", "No runbooks yet."))}</div>`}
          </div>
    `, fresh);

    const $ = (id) => box.querySelector(`#v60-wk-${id}`);
    const showForm = () => {
      const a = articles.find((x) => x.id === box.dataset.editing);
      $("body").rows = a ? 10 : 3;
      $("secret").placeholder = a?.has_secret_snippet ? t("wikiSecretKeepPh", "Leave blank to keep existing secret") : t("wikiSecretPh", "Optional secret (encrypted at rest, shown after Step-Up)");
      $("cancel").hidden = !a;
    };
    const edit = (a) => {
      box.dataset.editing = a?.id || "";
      $("title").value = a?.title || "";
      $("cat").value = a?.category || "";
      $("vis").value = a?.visibility || "internal";
      $("cust").value = a?.customer_id || "";
      $("tags").value = (a?.tags || []).join(", ");
      $("body").value = a?.body_md || "";
      $("secret").value = "";
      showForm();
      if (a) $("title").focus();
    };
    showForm();
    $("cancel").addEventListener("click", () => edit(null));
    box.querySelectorAll("[data-wk-edit]").forEach((b) => b.addEventListener("click", () => edit(articles.find((a) => a.id === b.dataset.wkEdit))));

    let searchTimer = null;
    $("search").addEventListener("input", (e) => {
      box.dataset.fltQ = e.target.value;
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => again(), 180);
    });
    $("flt-cat").addEventListener("change", (e) => { box.dataset.fltCat = e.target.value; again(); });
    $("flt-vis").addEventListener("change", (e) => { box.dataset.fltVis = e.target.value; again(); });

    press($("save"), async () => {
      const id = box.dataset.editing, secret = $("secret").value;
      const body = {
        title: $("title").value,
        category: $("cat").value,
        visibility: $("vis").value,
        customer_id: $("cust").value,
        tags: $("tags").value,
        body_md: $("body").value,
      };
      if (id) body.id = id;
      if (!id || secret) body.secret_snippet = secret;
      try { await postJson("/api/v60/wiki/save", body); } catch (e) {
        $("msg").textContent = "❌ " + window.Z9Core.trMsg(e.message);
        return;
      }
      toast(t("wikiSaved", "Runbook saved."), "ok");
      await again(true);
    });

    box.querySelectorAll("[data-wk-img-add]").forEach((inp) => inp.addEventListener("change", async () => {
      const file = inp.files && inp.files[0];
      if (!file) return;
      try {
        const data_b64 = await readFileAsBase64(file);
        await postJson("/api/v60/wiki/image/upload", { article_id: inp.dataset.wkImgAdd, name: file.name, data_b64 });
        toast(t("kbPictureAdded", "Picture added."), "ok");
        await again();
      } catch (e) {
        toast(window.Z9Core.trMsg(e.message), "err");
      }
    }));

    box.querySelectorAll("[data-wk-img-del]").forEach((b) => press(b, async () => {
      const [aid, iid] = (b.dataset.wkImgDel || "").split("::");
      await postJson("/api/v60/wiki/image/delete", { article_id: aid, image_id: iid });
      await again();
    }));

    box.querySelectorAll("[data-wk-reveal]").forEach((b) => press(b, async () => {
      const out = box.querySelector(`[data-wk-sec-out="${CSS.escape(b.dataset.wkReveal)}"]`);
      const show = out.style.display === "none";
      const res = show ? await postConfirmed("/api/v60/wiki/reveal", { id: b.dataset.wkReveal }, t("wikiShowSecret", "Show secret")) : {};
      if (!res) return;
      out.textContent = res.secret_snippet || "";
      out.style.display = show ? "block" : "none";
      b.textContent = show ? t("wikiHideSecret", "Hide secret") : t("wikiShowSecret", "Show secret");
    }));

    box.querySelectorAll("[data-wk-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(articles.find((a) => a.id === b.dataset.wkDel)?.title || ""))) return;
      await postJson("/api/v60/wiki/delete", { id: b.dataset.wkDel });
      if (box.dataset.editing === b.dataset.wkDel) edit(null);
      await again();
    }));
    window.Z9OpsWindow.showWanted(box);
  }

  window.Z9OpsWindow.addTab("wiki", () => t("kbTitle", "Knowledge Base"), render);
})();
