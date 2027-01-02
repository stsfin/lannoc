/* Z9 Control Center — One-time encrypted share links (key stays in URL #fragment) and Vault Audit Log. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, toast, copyText } = window.Z9Core;

  async function renderShares(box, again) {
    const C = window.Z9PasswordsCrypto;
    if (!C || !C.isSecure()) {
      box.innerHTML = `<div class="settings-card"><p class="muted" style="font-size:13px">${esc(t("pwHttpsRequiredTitle", "HTTPS or localhost required"))}</p></div>`;
      return;
    }
    const res = await fetchJson("/api/passwords/shares");
    const shares = res.shares || [];
    box.innerHTML = `
      <div style="display:grid;gap:12px;max-width:780px">
        <div class="settings-card">
          <h3 style="margin:0 0 6px;font-size:15px">${ico("send", 15)} ${esc(t("pwShareCreateTitle", "Send a secret once"))}</h3>
          <p class="muted" style="font-size:12.5px;margin:0 0 10px">${esc(t("pwShareCreateDesc", "Encrypted in your browser before sending. The decryption key lives only in the # part of the link and is never sent to the Z9 server."))}</p>
          <div style="display:grid;gap:8px">
            <textarea id="pw-s-secret" class="input" rows="3" placeholder="${esc(t("pwShareSecretPh", "Paste the password or secret text to share…"))}" style="width:100%;font-family:monospace"></textarea>
            <div style="display:grid;grid-template-columns:1fr 140px 120px;gap:8px">
              <input id="pw-s-note" type="text" class="input" placeholder="${esc(t("pwShareNotePh", "Optional label (shown unencrypted, e.g. Wi-Fi password)"))}" />
              <select id="pw-s-ttl" class="input">
                <option value="3600">${esc(t("pwShareTtl1h", "1 hour"))}</option>
                <option value="86400" selected>${esc(t("pwShareTtl24h", "24 hours"))}</option>
                <option value="604800">${esc(t("pwShareTtl7d", "7 days"))}</option>
              </select>
              <select id="pw-s-views" class="input">
                <option value="1" selected>${esc(t("pwShareViews1", "1 view"))}</option>
                <option value="3">${esc(t("pwShareViews3", "3 views"))}</option>
                <option value="5">${esc(t("pwShareViews5", "5 views"))}</option>
              </select>
            </div>
            <div><button type="button" id="pw-s-go" class="btn primary">${ico("link", 14)} ${esc(t("pwShareCreateBtn", "Create encrypted link"))}</button></div>
            <div id="pw-s-out" style="display:none;padding:10px;background:var(--bg2);border-radius:6px">
              <div style="font-size:12px;margin-bottom:4px" class="muted">${esc(t("pwShareCopyOnce", "Copy this link now — Z9 does not store the decryption key:"))}</div>
              <div style="display:flex;gap:6px"><input id="pw-s-url" type="text" class="input" readonly style="flex:1;font-family:monospace;font-size:12px" /><button type="button" id="pw-s-copy" class="btn sm primary">${ico("copy", 13)} ${esc(t("copyBtn", "Copy"))}</button></div>
            </div>
          </div>
        </div>

        <div class="settings-card">
          <h3 style="margin:0 0 8px;font-size:14px">${esc(t("pwShareListTitle", "Recent share links"))}</h3>
          ${shares.length ? `<div style="display:grid;gap:6px">
            ${shares.map((s) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px 10px;background:var(--bg2);border-radius:6px;font-size:12.5px">
              <div>
                <strong>${esc(s.note || s.id.slice(0, 10))}</strong>
                <span class="muted" style="margin-left:6px">${s.views}/${s.maxViews} ${esc(t("pwShareViewsLbl", "views"))} · ${esc((s.expiresAt || "").replace("T", " ").slice(0, 16))}</span>
                <span class="badge" style="margin-left:6px">${esc(s.active ? t("pwShareActive", "Active") : s.revoked ? t("pwShareRevoked", "Revoked") : t("pwShareExpired", "Expired"))}</span>
              </div>
              ${s.active ? `<button type="button" class="btn sm danger" data-pw-srev="${esc(s.id)}">${esc(t("pwShareRevoke", "Revoke"))}</button>` : ""}
            </div>`).join("")}
          </div>` : `<p class="muted" style="font-size:12.5px;margin:0">${esc(t("pwShareNone", "No one-time share links created yet."))}</p>`}
        </div>
      </div>`;

    box.querySelector("#pw-s-go").addEventListener("click", async () => {
      const text = box.querySelector("#pw-s-secret").value;
      if (!text.trim()) return;
      const enc = await C.encryptOneTimeShare({ secret: text });
      const created = await postJson("/api/passwords/shares/create", {
        ciphertext: enc.ciphertext,
        iv: enc.iv,
        expiresInSec: Number(box.querySelector("#pw-s-ttl").value),
        maxViews: Number(box.querySelector("#pw-s-views").value),
        note: box.querySelector("#pw-s-note").value.trim(),
      });
      const url = `${location.origin}/secret-share.html?id=${encodeURIComponent(created.share.id)}#${enc.fragmentKey}`;
      box.querySelector("#pw-s-url").value = url;
      box.querySelector("#pw-s-out").style.display = "";
      box.querySelector("#pw-s-secret").value = "";
      toast(t("pwShareCreated", "Encrypted one-time link created."), "ok");
    });
    box.querySelector("#pw-s-copy").addEventListener("click", () => copyText(box.querySelector("#pw-s-url").value));
    box.querySelectorAll("[data-pw-srev]").forEach((b) => b.addEventListener("click", async () => {
      await postJson("/api/passwords/shares/revoke", { id: b.dataset.pwSrev });
      again();
    }));
  }

  async function renderAudit(box) {
    const res = await fetchJson("/api/passwords/audit");
    const entries = res.entries || [];
    box.innerHTML = `
      <div class="settings-card" style="max-width:860px">
        <h3 style="margin:0 0 8px;font-size:15px">${ico("shield", 15)} ${esc(t("pwAuditTitle", "Password vault audit log"))}</h3>
        ${entries.length ? `<div style="display:grid;gap:4px;max-height:540px;overflow:auto">
          ${entries.map((e) => `<div style="display:grid;grid-template-columns:150px 130px 120px 1fr;gap:8px;padding:6px 8px;background:var(--bg2);border-radius:4px;font-size:12px">
            <span class="muted">${esc((e.at || "").replace("T", " ").slice(0, 19))}</span>
            <strong>${esc(e.actor || "")}</strong>
            <code>${esc(e.action || "")}</code>
            <span class="muted">${esc(e.detail || e.itemId || e.folderId || "")}</span>
          </div>`).join("")}
        </div>` : `<p class="muted" style="font-size:12.5px;margin:0">${esc(t("pwAuditEmpty", "No audit events recorded yet."))}</p>`}
      </div>`;
  }

  window.Z9PasswordsShares = { renderShares, renderAudit };
})();
