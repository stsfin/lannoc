/* Z9 Control Center — Password manager: one entry in full, its older versions, and the window to write one. The list is in z9-passwords-list.js. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, toast, copyText, askDelete, press } = window.Z9Core;
  const V = window.Z9PasswordsVault, C = window.Z9PasswordsCrypto;
  const KINDS = { login: ["user", () => t("pwKindLogin", "Login")], api_key: ["key", () => t("pwKindApiKey", "API key")], license: ["file", () => t("pwKindLicense", "License key")], note: ["edit", () => t("pwKindNote", "Secure note")] };
  const kindOf = (it) => KINDS[it.kind] || KINDS.login;
  const when = (iso) => window.Z9I18n.formatDateTime(iso) || "";
  const DOTS = "••••••••••••";
  const titleOf = (it) => it.plain?.title || (it.plain ? kindOf(it)[1]() : t("pwDecryptErr", "(Cannot decrypt — key changed)"));
  const webOf = (p) => (/^https?:\/\//i.test(p?.url || "") ? p.url : /^[\w-]+(\.[\w-]+)+([:/]\S*)?$/.test(p?.url || "") ? `https://${p.url}` : "");

  // "7 days ago", in the language of the page.
  function ago(iso) {
    const days = Math.floor((Date.now() - new Date(iso)) / 864e5), [n, unit] = days < 60 ? [days, "day"] : days < 730 ? [Math.floor(days / 30), "month"] : [Math.floor(days / 365), "year"];
    return new Intl.RelativeTimeFormat(window.Z9I18n.getLang(), { numeric: "auto" }).format(-n, unit);
  }

  async function remove(it, again) {
    if (!(await askDelete(titleOf(it)))) return;
    await postJson("/api/passwords/items/delete", { id: it.id });
    await again();
  }

  // One entry in a window. again() draws the page behind it once more.
  function show(it, again) {
    const p = it.plain, may = (right) => it.myRights.includes(right);
    const row = (label, body) => `<div class="hint" style="margin:0;padding-top:4px">${esc(label)}</div><div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;min-width:0">${body}</div>`;
    const copy = (what) => `<button type="button" class="btn xs" data-copy="${what}" title="${esc(t("copyBtn", "Copy"))}" aria-label="${esc(t("copyBtn", "Copy"))}">${ico("copy", 13)}</button>`;
    const code = (text, extra = "") => `<code style="overflow-wrap:anywhere;font-size:13.5px" ${extra}>${esc(text)}</code>`;
    const web = webOf(p), folder = V.folders().find((f) => f.id === it.folderId);
    const d = V.dialog({
      title: titleOf(it), icon: kindOf(it)[0], width: 620, html: `<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:12px" data-i18n-skip>
        <span class="hint">${esc([V.nameOf(folder), kindOf(it)[1]()].join(" · "))}</span>
        <span style="display:flex;gap:6px;flex-wrap:wrap">${p && may("read") && it.version > 1 ? `<button type="button" class="btn xs" data-old>${ico("clock", 13)} ${esc(t("pwHistoryBtn", "History"))}</button>` : ""}
          ${p && may("write") ? `<button type="button" class="btn xs" data-edit>${ico("edit", 13)} ${esc(t("commonRoleEdit", "Edit"))}</button>` : ""}${may("write") ? `<button type="button" class="btn xs danger" data-del title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">${ico("trash", 13)}</button>` : ""}</span></div>
      ${p ? `<div style="display:grid;grid-template-columns:minmax(90px,150px) minmax(0,1fr);gap:12px 14px;align-items:start" data-i18n-skip>${p.username ? row(t("pwFieldUser", "Username / email"), code(p.username) + copy("username")) : ""}
        ${p.password ? row(t("pwFieldSecret", "Password / secret"), code(DOTS, "data-secret") + (may("read") ? `<button type="button" class="btn xs" data-show aria-pressed="false">${ico("eye", 13)} ${esc(t("pwReveal", "Reveal"))}</button>` : "") + copy("password")) : ""}
        ${window.Z9PasswordsTotp.read(p.totp) ? row(t("pwTotpCode", "One-time code"), `<div style="border:1px solid var(--border);border-radius:8px;padding:8px 12px;text-align:center"><div style="height:6px;border-radius:3px;background:var(--panel-2);overflow:hidden;margin-bottom:6px"><div data-left style="height:100%;background:var(--accent)"></div></div><b data-code style="font-size:18px;letter-spacing:1px;font-variant-numeric:tabular-nums"></b></div>${copy("totp")}`) : ""}
        ${p.url ? row(t("pwFieldUrl", "Website / address"), (web ? `<a href="${esc(web)}" target="_blank" rel="noopener noreferrer" style="overflow-wrap:anywhere">${esc(p.url)}</a>` : code(p.url)) + copy("url")) : ""}
        ${p.notes && may("read") ? row(t("pwFieldNotes", "Notes"), `<div style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(p.notes)}</div>`) : ""}
        ${p.passwordChangedAt ? row(t("pwPassChanged", "Password changed"), `<span title="${esc(when(p.passwordChangedAt))}">${esc(ago(p.passwordChangedAt))}</span>`) : ""}
        ${it.rotateAt ? row(t("pwFieldRotateAt", "Rotation due"), `<span class="badge ${it.rotateAt <= new Date().toISOString().slice(0, 10) ? "warn" : ""}">${esc(window.Z9I18n.formatDate(it.rotateAt))}</span>`) : ""}
        ${row(t("pwLogChanged", "Changed"), esc(`${when(it.updatedAt)} · ${it.updatedBy}`))}</div>` : ""}`,
    });
    const el = d.el, drawn = async () => { d.close(); await again(); };
    wireCopy(el, it);
    el.querySelector("[data-show]")?.addEventListener("click", (e) => {
      const secret = el.querySelector("[data-secret]"), on = secret.textContent === DOTS;
      secret.textContent = on ? p.password : DOTS;
      e.currentTarget.setAttribute("aria-pressed", String(on));
      if (on) V.note("item", it.id, "open");
    });
    el.querySelector("[data-edit]")?.addEventListener("click", () => { d.close(); edit(it, {}, again); });
    press(el.querySelector("[data-old]"), () => oldVersions(it, drawn));
    press(el.querySelector("[data-del]"), () => remove(it, drawn));
    if (p && el.querySelector("[data-code]")) runCode(el, it);
  }

  function wireCopy(box, it) {
    box.querySelectorAll("[data-copy]").forEach((b) => press(b, async () => {
      const what = b.dataset.copy;
      await copyText(what === "totp" ? (await window.Z9PasswordsTotp.now(it.plain.totp)).code : it.plain[what]);
      if (what !== "username" && what !== "url") V.note("item", it.id, "copy");
    }));
  }

  async function runCode(box, it) {
    const el = box.querySelector("[data-code]"), left = box.querySelector("[data-left]");
    while (el.isConnected && V.isOpen()) {
      const n = await window.Z9PasswordsTotp.now(it.plain.totp);
      el.textContent = n.code.replace(/^(\d{3})(\d+)$/, "$1 $2");
      left.style.width = `${(100 * n.left) / window.Z9PasswordsTotp.read(it.plain.totp).period}%`;
      await new Promise((go) => { setTimeout(go, 1000); });
    }
  }

  // A new entry (old is null) or a change. first: what is filled in for a new one. saved(id) is called afterwards.
  function edit(old, first, saved) {
    const p = old?.plain || { title: first.title || "" }, kind = old?.kind || "login", home = old?.folderId || first.folderId;
    const inp = (name, label, value, extra = "") => `<label class="field"><span class="hint">${esc(label)}</span><input name="${name}" value="${esc(value || "")}" autocomplete="off" ${extra}></label>`;
    const two = (a, b) => `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px">${a}${b}</div>`;
    const d = V.dialog({
      title: old ? t("pwEditEntry", "Edit entry") : t("pwNewEntry", "New entry"), width: 580, html: `<form style="display:flex;flex-direction:column;gap:10px" data-i18n-skip>
        ${inp("title", t("pwFieldTitle", "Title"), p.title, "required maxlength=\"200\"")}
        ${two(`<label class="field"><span class="hint">${esc(t("pwFieldKind", "Type"))}</span><select name="kind">${Object.entries(KINDS).map(([k, [, name]]) => `<option value="${k}" ${k === kind ? "selected" : ""}>${esc(name())}</option>`).join("")}</select></label>`,
          `<label class="field"><span class="hint">${esc(t("pwOneFolder", "Folder"))}</span><select name="folder">${V.writable().map((f) => `<option value="${esc(f.id)}" ${f.id === home ? "selected" : ""}>${esc(V.nameOf(f))}</option>`).join("")}</select></label>`)}
        <div class="hint" data-moves hidden>${esc(t("pwMoveNote", "The entry moves to this folder without its older versions."))}</div>
        ${inp("username", t("pwFieldUser", "Username / email"), p.username)}
        <div class="field"><label class="hint" for="pw-secret" style="text-transform:none;font-size:11.5px;letter-spacing:0">${esc(t("pwFieldSecret", "Password / secret"))}</label><div style="display:flex;gap:6px"><input id="pw-secret" name="password" type="password" value="${esc(p.password || "")}" autocomplete="new-password" spellcheck="false" style="flex:1;min-width:0;font-family:ui-monospace,monospace">
          <button type="button" class="btn sm" data-show title="${esc(t("pwReveal", "Reveal"))}" aria-label="${esc(t("pwReveal", "Reveal"))}">${ico("eye", 13)}</button><button type="button" class="btn sm" data-make>${ico("refresh", 13)} ${esc(t("pwGenerate", "Generate"))}</button></div></div>
        ${inp("totp", t("pwTotp", "Authenticator key for one-time codes (OTP)"), p.totp, "type=\"password\" spellcheck=\"false\"")}
        <div class="hint" style="margin:-6px 0 0">${esc(t("pwTotpHint", "The website shows this key when you turn on two-step sign-in, often below the QR code as “enter it by hand”."))}</div>
        ${inp("url", t("pwFieldUrl", "Website / address"), p.url, "placeholder=\"https://\"")}
        <label class="field"><span class="hint">${esc(t("pwFieldNotes", "Notes"))}</span><textarea name="notes" rows="3">${esc(p.notes || "")}</textarea></label>
        ${inp("rotateAt", t("pwFieldRotateAt", "Rotation due"), old?.rotateAt, "type=\"date\"")}
        <div role="alert" class="hint" style="color:var(--amber)"></div><div style="text-align:end"><button type="submit" class="btn primary">${ico("lock", 14)} ${esc(t("pwEncryptSave", "Encrypt & save"))}</button></div></form>`,
    });
    const form = d.el.querySelector("form"), secret = form.elements.password, say = form.querySelector("[role=alert]");
    form.elements.folder.addEventListener("change", (e) => { form.querySelector("[data-moves]").hidden = !old || e.target.value === home; });
    form.querySelector("[data-show]").addEventListener("click", () => {
      secret.type = secret.type === "text" ? "password" : "text";
      if (old && secret.type === "text") V.note("item", old.id, "open");
    });
    form.querySelector("[data-make]").addEventListener("click", () => { secret.value = C.generatePassword(); secret.type = "text"; });
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const v = Object.fromEntries(new FormData(form)), btn = form.querySelector("[type=submit]");
      if (v.totp.trim() && !window.Z9PasswordsTotp.read(v.totp)) { say.textContent = t("pwErrTotp", "This is no authenticator key. It is a text of letters A to Z and digits 2 to 7, or an address that starts with otpauth://."); return; }
      btn.disabled = true;
      try {
        // What another program gave an entry beside these fields stays in it.
        const plain = { ...(old ? old.plain : {}), title: v.title.trim(), username: v.username, password: v.password, url: v.url.trim(), totp: v.totp.trim(), notes: v.notes };
        if (v.password !== (old?.plain.password || "")) plain.passwordChangedAt = new Date().toISOString();
        const item = await V.saveEntry(old, { folderId: v.folder, kind: v.kind, rotateAt: v.rotateAt, cmdbItemId: old ? old.cmdbItemId : first.cmdbItemId || "", plain });
        d.close();
        await saved(item.id, v.folder);
      } catch (err) { say.textContent = err.message; btn.disabled = false; }
    });
  }

  async function oldVersions(it, again) {
    const { history } = await fetchJson(`/api/passwords/items/history?itemId=${encodeURIComponent(it.id)}`);
    const rows = await Promise.all(history.map(async (h) => ({ ...h, plain: await V.decrypt(V.key(h.folderId), h) })));
    const d = V.dialog({
      title: `${t("pwHistoryTitle", "Version history")}: ${titleOf(it)}`, icon: "clock", width: 600, html: `<div style="display:flex;flex-direction:column;gap:8px">${rows.map((r, i) => `<div style="border:1px solid var(--border);border-radius:8px;padding:8px 10px">
          <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap" data-i18n-skip><b>${esc(r.plain?.title || t("pwDecryptErr", "(Cannot decrypt — key changed)"))}</b><span class="hint">${esc(`${r.savedBy} · ${when(r.savedAt)}`)}</span></div>
          ${r.plain ? `<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:6px"><code style="flex:1;overflow-wrap:anywhere" data-i18n-skip>${esc(r.plain.username || "")} <span data-at="${i}">${DOTS}</span></code><button type="button" class="btn xs" data-show="${i}">${ico("eye", 12)} ${esc(t("pwReveal", "Reveal"))}</button>
            ${it.myRights.includes("write") ? `<button type="button" class="btn xs" data-back="${i}">${esc(t("pwRestoreVer", "Restore this version"))}</button>` : ""}</div>` : ""}</div>`).join("") || `<p class="hint" style="margin:0">${esc(t("pwNoHistory", "No previous versions yet."))}</p>`}</div>`,
    });
    d.el.querySelectorAll("[data-show]").forEach((b) => b.addEventListener("click", () => {
      d.el.querySelector(`[data-at="${b.dataset.show}"]`).textContent = rows[b.dataset.show].plain.password || "";
      V.note("item", it.id, "open");
    }));
    d.el.querySelectorAll("[data-back]").forEach((b) => press(b, async () => {
      const back = { ...rows[b.dataset.back].plain };
      if (back.password !== it.plain.password) back.passwordChangedAt = new Date().toISOString();
      await V.saveEntry(it, { folderId: it.folderId, kind: it.kind, rotateAt: it.rotateAt, cmdbItemId: it.cmdbItemId, plain: back });
      toast(t("pwRestored", "Previous version restored."));
      d.close();
      await again();
    }));
  }

  window.Z9PasswordsEntries = { show, edit, remove, titleOf, webOf, kindName: (it) => kindOf(it)[1](), iconOf: (it) => kindOf(it)[0], wireCopy };
})();
