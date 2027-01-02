/* Z9 Control Center — Password manager: tokens with which a script reads chosen folders (scripts/z9_pass_cli.py). Their key is made here and shown once. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, toast, copyText, press } = window.Z9Core;
  const V = window.Z9PasswordsVault, C = window.Z9PasswordsCrypto;
  const when = (iso) => window.Z9I18n.formatDateTime(iso) || "";

  let made = ""; // the text with a new token: shown once, when the page is drawn again with the token in its list

  async function render(box, again) {
    if (!(await window.Z9PasswordsUnlock.gate(box, again))) return;
    const { tokens } = await fetchJson("/api/passwords/tokens");
    const folders = V.folders().filter((f) => V.can(f, "share"));
    box.innerHTML = `<div style="display:flex;flex-direction:column;gap:12px;max-width:860px"><form class="settings-card" style="gap:10px">
        <h3 style="margin:0;font-size:15px;display:flex;gap:6px;align-items:center">${ico("terminal", 15)} ${esc(t("pwTokCreateTitle", "Create scoped script token"))}</h3>
        <p class="hint" style="margin:0">${esc(t("pwTokCreateDesc", "Read-only access for scripts and CI jobs, limited to the folders you choose. Z9 stores only the token hash and folder keys encrypted with a one-time key that never leaves your browser."))}</p>
        <div style="display:flex;gap:8px;flex-wrap:wrap"><input name="name" required maxlength="120" placeholder="${esc(t("pwTokNamePh", "Token name (e.g. Nightly backup script)"))}" aria-label="${esc(t("pwTokNamePh", "Token name (e.g. Nightly backup script)"))}" style="flex:1 1 260px">
          <select name="days" aria-label="${esc(t("itamUntil", "Valid until"))}">${[[30, t("pwTokExp30", "30 days")], [90, t("pwTokExp90", "90 days")], [365, t("pwTokExp365", "1 year")], [0, t("pwTokExpNever", "No expiry")]].map(([v, l]) => `<option value="${v}" ${v === 90 ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></div>
        <div class="hint">${esc(t("pwTokPickFolders", "Folders this token may read:"))}</div><div style="display:flex;flex-wrap:wrap;gap:12px">${folders.map((f) => `<label class="check-row" data-i18n-skip><input type="checkbox" name="folder" value="${esc(f.id)}"> ${esc(V.nameOf(f))}</label>`).join("")}</div>
        <div><button type="submit" class="btn primary">${ico("key", 14)} ${esc(t("pwTokCreateBtn", "Create script token"))}</button></div><div data-out></div></form>
      <div class="settings-card" style="gap:8px"><h3 style="margin:0;font-size:14px">${esc(t("pwTokListTitle", "Script tokens"))}</h3>
        ${tokens.map((k) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;border:1px solid var(--border);border-radius:8px;padding:8px 10px"><div data-i18n-skip><b>${esc(k.name)}</b> <code>${esc(k.prefix)}…</code>
          <span class="badge ${k.active ? "ok" : ""}">${esc(k.active ? t("pwShareActive", "Active") : k.revoked ? t("pwShareRevoked", "Revoked") : t("pwShareExpired", "Expired"))}</span><div class="hint">${esc([k.folderNames.join(", "), `@${k.createdBy}`, k.expiresAt ? `${t("itamUntil", "Valid until")} ${when(k.expiresAt)}` : t("pwTokExpNever", "No expiry"), `${t("tokLastUsed", "Last used")}: ${when(k.lastUsedAt) || "—"}`].filter(Boolean).join(" · "))}</div></div>
          ${k.active ? `<button type="button" class="btn xs danger" data-revoke="${esc(k.id)}">${esc(t("pwShareRevoke", "Revoke"))}</button>` : ""}</div>`).join("") || `<p class="hint" style="margin:0">${esc(t("pwTokNone", "No script tokens created yet."))}</p>`}</div></div>`;
    const form = box.querySelector("form");
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const ids = [...form.querySelectorAll("[name=folder]:checked")].map((c) => c.value);
      try {
        if (!ids.length) throw new Error(t("pwErrTokenFolders", "Choose at least one folder for this script token."));
        const { key, tokenKey } = await C.generateScriptKey(), chosen = {};
        for (const id of ids) chosen[id] = { keyVersion: folders.find((f) => f.id === id).keyVersion, ...(await C.wrapFolderKeyWithScriptKey(V.key(id), key)) };
        const { token } = await postJson("/api/passwords/tokens/create", { name: form.elements.name.value.trim(), folders: chosen, expiresInDays: Number(form.elements.days.value) });
        made = `export Z9_VAULT_TOKEN="${token}"\nexport Z9_VAULT_KEY="${tokenKey}"\npython3 scripts/z9_pass_cli.py --url "${location.origin}" --list`;
        await again(true);
      } catch (err) { toast(err.message, "err"); }
    });
    if (made) showMade(box.querySelector("[data-out]"));
    box.querySelectorAll("[data-revoke]").forEach((b) => press(b, async () => { await postJson("/api/passwords/tokens/revoke", { id: b.dataset.revoke }); await again(true); }));
  }

  function showMade(out) {
    const text = made;
    made = "";
    out.innerHTML = `<div class="hint">${esc(t("pwTokCopyOnce", "Copy both values now — neither the token nor the decryption key can be shown again:"))}</div><pre style="white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid var(--border);border-radius:8px;padding:10px;margin:6px 0" data-i18n-skip>${esc(text)}</pre>
      <button type="button" class="btn sm primary">${ico("copy", 13)} ${esc(t("copyBtn", "Copy"))}</button>`;
    out.querySelector("button").addEventListener("click", () => copyText(text));
  }

  window.Z9PasswordsTokens = { render };
})();
