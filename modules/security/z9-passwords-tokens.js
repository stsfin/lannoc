/* Z9 Control Center — Scoped read-only script tokens for the Password Manager.
 * Wraps only chosen folder keys with a one-time Z9_VAULT_KEY inside the browser so scripts can
 * decrypt secrets locally via scripts/z9_pass_cli.py without the server ever holding plaintext keys. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, toast, copyText } = window.Z9Core;

  async function render(box, again) {
    const vault = window.Z9PasswordsVault;
    const C = window.Z9PasswordsCrypto;
    if (!vault || !vault.isUnlocked()) {
      box.innerHTML = `<div class="settings-card"><p class="muted" style="font-size:13px">${esc(t("pwTokUnlockFirst", "Unlock your password vault first to create or manage script tokens."))}</p></div>`;
      return;
    }
    const res = await fetchJson("/api/passwords/tokens");
    const tokens = res.tokens || [];
    const shareable = vault.getFolders().filter((f) => (f.myRights || []).includes("share") && vault.getFolderKey(f.id));

    box.innerHTML = `
      <div style="display:grid;gap:12px;max-width:820px">
        <div class="settings-card">
          <h3 style="margin:0 0 6px;font-size:15px">${ico("terminal", 15)} ${esc(t("pwTokCreateTitle", "Create scoped script token"))}</h3>
          <p class="muted" style="font-size:12.5px;margin:0 0 10px">${esc(t("pwTokCreateDesc", "Read-only access for scripts and CI jobs, limited to the folders you choose. Z9 stores only the token hash and folder keys encrypted with a one-time key that never leaves your browser."))}</p>
          <div style="display:grid;gap:8px">
            <div style="display:grid;grid-template-columns:1fr 160px;gap:8px">
              <input id="pwt-name" type="text" class="input" placeholder="${esc(t("pwTokNamePh", "Token name (e.g. Nightly backup script)"))}" />
              <select id="pwt-exp" class="input">
                <option value="0">${esc(t("pwTokExpNever", "No expiry"))}</option>
                <option value="30">${esc(t("pwTokExp30", "30 days"))}</option>
                <option value="90" selected>${esc(t("pwTokExp90", "90 days"))}</option>
                <option value="365">${esc(t("pwTokExp365", "1 year"))}</option>
              </select>
            </div>
            <div style="font-size:12.5px">
              <div class="muted" style="margin-bottom:4px">${esc(t("pwTokPickFolders", "Folders this token may read:"))}</div>
              <div style="display:flex;flex-wrap:wrap;gap:8px">
                ${shareable.map((f) => `<label class="chk"><input type="checkbox" data-pwt-f="${esc(f.id)}" /><span>${esc(f.name)}</span></label>`).join("")
                  || `<span class="muted">${esc(t("pwTokNoFolders", "No folders with share rights available."))}</span>`}
              </div>
            </div>
            <div><button type="button" id="pwt-go" class="btn primary" ${shareable.length ? "" : "disabled"}>${ico("key", 14)} ${esc(t("pwTokCreateBtn", "Create script token"))}</button></div>
            <div id="pwt-out" style="display:none;padding:10px;background:var(--bg2);border-radius:6px;display:none;gap:6px">
              <div class="muted" style="font-size:12px">${esc(t("pwTokCopyOnce", "Copy both values now — neither the token nor the decryption key can be shown again:"))}</div>
              <pre id="pwt-cmd" style="margin:6px 0;padding:8px;background:var(--bg1,#090e1a);border-radius:4px;font-family:monospace;font-size:11.5px;white-space:pre-wrap;word-break:break-all"></pre>
              <button type="button" id="pwt-copy" class="btn sm primary">${ico("copy", 13)} ${esc(t("copyBtn", "Copy"))}</button>
            </div>
          </div>
        </div>

        <div class="settings-card">
          <h3 style="margin:0 0 8px;font-size:14px">${esc(t("pwTokListTitle", "Script tokens"))}</h3>
          ${tokens.length ? `<div style="display:grid;gap:6px">
            ${tokens.map((tok) => `<div style="padding:8px 10px;background:var(--bg2);border-radius:6px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12.5px">
              <div>
                <strong>${esc(tok.name)}</strong> <code>${esc(tok.prefix)}…</code>
                <span class="badge" style="margin-left:6px">${esc(tok.active ? t("pwShareActive", "Active") : tok.revoked ? t("pwShareRevoked", "Revoked") : t("pwShareExpired", "Expired"))}</span>
                <div class="muted" style="font-size:11.5px;margin-top:2px">${esc((tok.folderNames || []).join(", "))}${tok.lastUsedAt ? " · " + esc(tok.lastUsedAt.replace("T", " ").slice(0, 16)) : ""}</div>
              </div>
              ${tok.active ? `<button type="button" class="btn sm danger" data-pwt-rev="${esc(tok.id)}">${esc(t("pwShareRevoke", "Revoke"))}</button>` : ""}
            </div>`).join("")}
          </div>` : `<p class="muted" style="font-size:12.5px;margin:0">${esc(t("pwTokNone", "No script tokens created yet."))}</p>`}
        </div>
      </div>`;

    box.querySelector("#pwt-go").addEventListener("click", async () => {
      const name = box.querySelector("#pwt-name").value.trim();
      const fids = [...box.querySelectorAll("[data-pwt-f]:checked")].map((cb) => cb.dataset.pwtF);
      if (!name || !fids.length) { toast(t("pwErrTokenFolders", "Choose at least one folder for this script token."), "err"); return; }
      const { key, tokenKey } = await C.generateScriptKey();
      const wrappedFolderKeys = {};
      for (const fid of fids) {
        wrappedFolderKeys[fid] = await C.wrapFolderKeyWithScriptKey(vault.getFolderKey(fid), key);
      }
      const created = await postJson("/api/passwords/tokens/create", {
        name,
        folderIds: fids,
        wrappedFolderKeys,
        expiresInDays: Number(box.querySelector("#pwt-exp").value),
      });
      const snippet = `export Z9_VAULT_TOKEN="${created.token}"\nexport Z9_VAULT_KEY="${tokenKey}"\npython3 scripts/z9_pass_cli.py --url "${location.origin}" --list`;
      box.querySelector("#pwt-cmd").textContent = snippet;
      box.querySelector("#pwt-out").style.display = "block";
      box.querySelector("#pwt-name").value = "";
      toast(t("pwTokCreated", "Scoped script token created."), "ok");
    });
    box.querySelector("#pwt-copy").addEventListener("click", () => copyText(box.querySelector("#pwt-cmd").textContent));
    box.querySelectorAll("[data-pwt-rev]").forEach((b) => b.addEventListener("click", async () => {
      await postJson("/api/passwords/tokens/revoke", { id: b.dataset.pwtRev });
      again();
    }));
  }

  window.Z9PasswordsTokens = { render };
})();
