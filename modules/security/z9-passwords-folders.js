/* Z9 Control Center — Password manager: a new team folder, who may make one, and who may do what in one. The key of a folder is encrypted here for each person. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, toast, askDelete, press } = window.Z9Core;
  const V = window.Z9PasswordsVault, C = window.Z9PasswordsCrypto;
  const LEVELS = () => [["", t("pwRightNone", "No access")], ["use", t("pwRightUse", "Use only (copy)")], ["read", t("pwRightRead", "Read & view")], ["write", t("pwRightWrite", "Read & edit")], ["share", t("pwRightShare", "Manage & share")]];

  function create(made) {
    const d = V.dialog({
      title: t("pwNewFolderTitle", "New shared folder"), icon: "folder", html: `<form style="display:flex;flex-direction:column;gap:10px"><label class="field"><span class="hint">${esc(t("pwFolderName", "Folder name"))}</span>
        <input name="name" required maxlength="120" placeholder="${esc(t("pwFolderNamePh", "e.g. Network Infrastructure or Customer A"))}"></label><div role="alert" class="hint" style="color:var(--amber)"></div>
        <div><button type="submit" class="btn primary">${ico("plus", 14)} ${esc(t("pwCreateFolderBtn", "Create shared folder"))}</button></div></form>`,
    });
    const form = d.el.querySelector("form");
    form.elements.name.focus();
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const wrappedKey = await C.wrapFolderKeyFor(await C.generateFolderKey(), V.status().publicKeyJwk);
        const { folder } = await postJson("/api/passwords/folders/save", { name: form.elements.name.value.trim(), wrappedKey });
        d.close();
        made(folder.id);
      } catch (err) { form.querySelector("[role=alert]").textContent = err.message; }
    });
  }

  // Administrators always may. Here they choose who else, such as the leader of a team.
  async function creators() {
    const { users } = await fetchJson("/api/passwords/creators");
    const rows = users.filter((u) => u.always || !u.never);
    const d = V.dialog({
      title: t("pwCreators", "Who may make team folders"), icon: "users", html: `<div style="display:flex;flex-direction:column;gap:10px">
        <p class="hint" style="margin:0">${esc(t("pwCreatorsHint", "Administrators always may. Somebody you tick can make team folders and share them, without any other right of an administrator. Accounts that are read-only or limited to some customers are not in the list."))}</p>
        <div style="max-height:46vh;overflow:auto;display:flex;flex-direction:column;gap:6px" data-i18n-skip>${rows.map((u) => `<label class="check-row"><input type="checkbox" value="${esc(u.key)}" ${u.may ? "checked" : ""} ${u.always ? "disabled" : ""}> <b>${esc(u.displayName)}</b> <span class="hint">@${esc(u.username)}</span></label>`).join("")}</div>
        <div role="alert" class="hint" style="color:var(--amber)"></div><div style="text-align:end"><button type="button" class="btn primary" data-save>${ico("check", 14)} ${esc(t("save", "Save"))}</button></div></div>`,
    });
    d.el.querySelector("[data-save]").addEventListener("click", async () => {
      try {
        await postJson("/api/passwords/creators", { users: [...d.el.querySelectorAll("input:checked:not(:disabled)")].map((c) => c.value) });
        toast(t("commonSavedTick", "✓ Saved."));
        d.close();
      } catch (err) { d.el.querySelector("[role=alert]").textContent = err.message; }
    });
  }

  // Everything in the folder, encrypted with another key. Each part must be read first: what cannot be is not thrown away, so then the key stays.
  async function withNewKey(f, key) {
    const all = await fetchJson(`/api/passwords/folders/contents?folderId=${encodeURIComponent(f.id)}`), old = V.key(f.id);
    const again = (rows, aad) => Promise.all(rows.map(async (x) => ({ id: x.id, version: x.version, ...(await C.encryptItem(key, await C.decryptItem(old, x.ciphertext, x.iv, aad), aad)) })));
    try {
      return { items: await again(all.items, `folder:${f.id}`), history: await again(all.history, `folder:${f.id}`), certs: await again(all.certs, `cert:${f.id}`) };
    } catch (_) { throw new Error(t("pwErrRotate", "One of the entries cannot be decrypted, so the key of the folder was not changed. Delete that entry first.")); }
  }

  async function access(f, again) {
    const { users, groups } = await fetchJson("/api/passwords/directory");
    const row = (sort, id, name, note, level) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0"><span style="min-width:0" data-i18n-skip><b>${esc(name)}</b> <span class="hint">${esc(note)}</span></span>
      <select data-${sort}="${esc(id)}" aria-label="${esc(name)}" style="flex:0 0 170px">${LEVELS().map(([v, l]) => `<option value="${v}" ${v === (level || "") ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></div>`;
    const ready = (g) => g.members.filter((m) => users.some((u) => u.key === m && u.publicKeyJwk)).length;
    const d = V.dialog({
      title: `${t("pwShareFolderTitle", "Folder access")}: ${f.name}`, icon: "users", width: 640, html: `<div style="display:flex;flex-direction:column;gap:10px">
        <label class="field"><span class="hint">${esc(t("pwFolderName", "Folder name"))}</span><input data-name maxlength="120" value="${esc(f.name)}"></label>
        <p class="hint" style="margin:0">${esc(t("pwAccessHint", "Somebody with rights from a group and of their own has the higher one. “Use only” hides a password on the page, but the browser of that person gets it to copy it."))}</p>
        <div style="max-height:42vh;overflow:auto"><b>${esc(t("pwShareGroups", "User groups"))}</b>${groups.map((g) => row("group", g.id, g.name, `${ready(g)}/${g.members.length} ${t("pwVaultReady", "vault ready")}`, f.grants.groups[g.id])).join("")}
          <b style="display:block;margin-top:10px">${esc(t("pwShareUsers", "Individual users"))}</b>${users.map((u) => row("user", u.key, u.displayName, `@${u.username}${u.publicKeyJwk ? "" : ` · ${t("pwNoVaultYet", "vault not set up yet")}`}`, f.grants.users[u.key])).join("")}</div>
        <label class="check-row"><input type="checkbox" data-rotate> ${esc(t("pwRotateKeyLbl", "Rotate folder encryption key and re-encrypt entries (recommended when removing someone)"))}</label>
        <p class="hint" style="margin:0" data-rotate-note hidden>${esc(t("pwRotateNote", "Script tokens no longer open this folder afterwards. Somebody who leaves may still know the passwords: change these too."))}</p>
        <div role="alert" class="hint" style="color:var(--amber)"></div>
        <div style="display:flex;justify-content:space-between;gap:8px"><button type="button" class="btn sm danger" data-del>${ico("trash", 13)} ${esc(t("pwDeleteFolder", "Delete folder"))}</button><button type="button" class="btn primary" data-save>${ico("check", 14)} ${esc(t("save", "Save"))}</button></div></div>`,
    });
    const at = (sel) => d.el.querySelector(sel), picked = (sort) => Object.fromEntries([...d.el.querySelectorAll(`[data-${sort}]`)].filter((s) => s.value).map((s) => [s.dataset[sort], s.value]));
    const entitled = () => {
      const u = picked("user"), g = picked("group");
      return new Set([...Object.keys(u), ...groups.filter((x) => g[x.id]).flatMap((x) => x.members)]);
    };
    const note = () => { at("[data-rotate-note]").hidden = !at("[data-rotate]").checked; };
    // Somebody who had the key of the folder and may no longer open it: another key is the safe choice.
    const check = () => { const now = entitled(); at("[data-rotate]").checked = f.holders.some((k) => !now.has(k)); note(); };
    d.el.querySelectorAll("select").forEach((s) => s.addEventListener("change", check));
    at("[data-rotate]").addEventListener("change", note);
    check();
    at("[data-save]").addEventListener("click", async (e) => {
      const btn = e.currentTarget, say = at("[role=alert]"), rotate = at("[data-rotate]").checked, name = at("[data-name]").value.trim();
      btn.disabled = true;
      say.textContent = "";
      try {
        const key = rotate ? await C.generateFolderKey() : V.key(f.id), may = entitled(), keys = {};
        for (const u of users) if (may.has(u.key) && u.publicKeyJwk && (rotate || !f.holders.includes(u.key))) keys[u.key] = await C.wrapFolderKeyFor(key, u.publicKeyJwk);
        if (name && name !== f.name) await postJson("/api/passwords/folders/save", { id: f.id, name });
        await postJson("/api/passwords/folders/access", { folderId: f.id, keyVersion: f.keyVersion, users: picked("user"), groups: picked("group"), keys, ...(rotate ? { newKey: await withNewKey(f, key) } : {}) });
        toast(t("pwGrantsSaved", "Folder permissions saved."));
        d.close();
        await again();
      } catch (err) { say.textContent = err.message; btn.disabled = false; }
    });
    press(at("[data-del]"), async () => {
      if (!(await askDelete(f.name))) return;
      await postJson("/api/passwords/folders/delete", { folderId: f.id });
      d.close();
      await again();
    });
  }

  window.Z9PasswordsFolders = { create, access, creators };
})();
