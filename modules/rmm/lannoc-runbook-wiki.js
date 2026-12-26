/* Z9 Control Center — The runbook wiki, a tab of the window "Enterprise Ops": instructions in Markdown, each with an optional secret. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, postConfirmed, drawCard, press, askDelete } = window.LanMapCore;

  async function render(box, again, fresh) {
    const articles = (await fetchJson("/api/v60/wiki")).articles || [];
    // The runbook in the form; none: a new one
    if (fresh === true || !articles.some((a) => a.id === box.dataset.editing)) box.dataset.editing = "";
    drawCard(box, `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("fileText", 14)} ${esc(t("v60WikiTitle", "Runbook & knowledge base wiki"))}</h4>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
              <input id="v60-wk-title" type="text" placeholder="${esc(t("v60WikiTitlePh", "SOP / runbook title"))}" />
              <input id="v60-wk-tags" type="text" placeholder="${esc(t("v60WikiTagsPh", "Tags (comma-separated)"))}" />
            </div>
            <textarea id="v60-wk-body" rows="3" placeholder="${esc(t("v60WikiBodyPh", "SOP steps in Markdown…"))}"></textarea>
            <input id="v60-wk-secret" type="password" autocomplete="new-password" placeholder="${esc(t("v60WikiSecretPh", "Optional secret (encrypted at rest, shown after Step-Up)"))}" />
            <div><button type="button" class="btn primary xs" id="v60-wk-save">${esc(t("v60WikiSave", "Save runbook"))}</button> <button type="button" class="btn xs" id="v60-wk-cancel" hidden>${esc(t("cancelBtn", "Cancel"))}</button> <span id="v60-wk-msg" class="hint" role="status" style="font-size:12px"></span></div>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">
            ${articles.map((a) => `<div data-ops-item="${esc(a.id)}" style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:12px"><div style="display:flex;justify-content:space-between"><span><b>${esc(a.title)}</b>${(a.tags || []).map((x) => ` <span class="badge">${esc(x)}</span>`).join("")}</span><span style="display:inline-flex;gap:4px;flex-shrink:0">${a.has_secret_snippet ? `<button type="button" class="btn xs" data-wk-reveal="${esc(a.id)}">${esc(t("v60WikiShowSecret", "Show secret"))}</button>` : ""}<button type="button" class="btn xs" data-wk-edit="${esc(a.id)}">${esc(t("v74RoleEdit", "Edit"))}</button><button type="button" class="btn xs" data-wk-del="${esc(a.id)}" title="${esc(t("v60WikiDel", "Delete runbook"))}" aria-label="${esc(t("v60WikiDel", "Delete runbook"))}">✕</button></span></div><div class="hint" style="white-space:pre-wrap;margin-top:4px">${esc(a.body_md)}</div>${a.has_secret_snippet ? `<div class="hint" data-wk-sec-out="${esc(a.id)}" style="margin-top:4px;font-family:monospace;font-size:11.5px;display:none"></div>` : ""}</div>`).join("") || `<div class="hint">${esc(t("v60WikiEmpty", "No runbooks yet."))}</div>`}
          </div>
    `, fresh);

    const $ = (id) => box.querySelector(`#v60-wk-${id}`);
    const showForm = () => {
      const a = articles.find((x) => x.id === box.dataset.editing);
      $("body").rows = a ? 10 : 3;
      $("secret").placeholder = a?.has_secret_snippet ? t("v60WikiSecretKeepPh", "Leave blank to keep existing secret") : t("v60WikiSecretPh", "Optional secret (encrypted at rest, shown after Step-Up)");
      $("cancel").hidden = !a;
    };
    const edit = (a) => {
      box.dataset.editing = a?.id || "";
      $("title").value = a?.title || "";
      $("tags").value = (a?.tags || []).join(", ");
      $("body").value = a?.body_md || "";
      $("secret").value = "";
      showForm();
      if (a) $("title").focus();
    };
    showForm();
    $("cancel").addEventListener("click", () => edit(null));
    box.querySelectorAll("[data-wk-edit]").forEach((b) => b.addEventListener("click", () => edit(articles.find((a) => a.id === b.dataset.wkEdit))));

    press($("save"), async () => {
      const id = box.dataset.editing, secret = $("secret").value;
      const body = { title: $("title").value, tags: $("tags").value, body_md: $("body").value };
      if (id) body.id = id;
      if (!id || secret) body.secret_snippet = secret;
      try { await postJson("/api/v60/wiki/save", body); } catch (e) {
        $("msg").textContent = "❌ " + window.LanMapCore.trMsg(e.message);
        return;
      }
      toast(t("v60WikiSaved", "Runbook saved."), "ok");
      await again(true);
    });
    box.querySelectorAll("[data-wk-reveal]").forEach((b) => press(b, async () => {
      const out = box.querySelector(`[data-wk-sec-out="${CSS.escape(b.dataset.wkReveal)}"]`);
      const show = out.style.display === "none";
      const res = show ? await postConfirmed("/api/v60/wiki/reveal", { id: b.dataset.wkReveal }, t("v60WikiShowSecret", "Show secret")) : {};
      if (!res) return;
      out.textContent = res.secret_snippet || "";
      out.style.display = show ? "block" : "none";
      b.textContent = show ? t("v60WikiHideSecret", "Hide secret") : t("v60WikiShowSecret", "Show secret");
    }));
    box.querySelectorAll("[data-wk-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(articles.find((a) => a.id === b.dataset.wkDel)?.title || ""))) return;
      await postJson("/api/v60/wiki/delete", { id: b.dataset.wkDel });
      if (box.dataset.editing === b.dataset.wkDel) edit(null);
      await again();
    }));
    window.LanMapOpsWindow.showWanted(box);
  }

  window.LanMapOpsWindow.addTab("wiki", () => t("v60TabWiki", "Runbook Wiki"), render);
})();
