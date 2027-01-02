/* Z9 Control Center — Password manager: links that show a secret once. The key is in the part of the link after "#": the server never gets it. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, toast, copyText, press } = window.Z9Core;
  const V = window.Z9PasswordsVault, C = window.Z9PasswordsCrypto;
  const when = (iso) => window.Z9I18n.formatDateTime(iso) || "";

  let made = ""; // a new link: shown once, when the page is drawn again with the link in its list

  async function render(box, again) {
    if (!(await window.Z9PasswordsUnlock.gate(box, again))) return;
    const { shares } = await fetchJson("/api/passwords/shares");
    const pick = (name, label, rows) => `<select name="${name}" aria-label="${esc(label)}">${rows.map(([v, text, on]) => `<option value="${v}" ${on ? "selected" : ""}>${esc(text)}</option>`).join("")}</select>`;
    box.innerHTML = `<div style="display:flex;flex-direction:column;gap:12px;max-width:820px"><form class="settings-card" style="gap:10px">
        <h3 style="margin:0;font-size:15px;display:flex;gap:6px;align-items:center">${ico("send", 15)} ${esc(t("pwShareCreateTitle", "Send a secret once"))}</h3>
        <p class="hint" style="margin:0">${esc(t("pwShareCreateDesc", "Encrypted in your browser before sending. The decryption key lives only in the # part of the link and is never sent to the Z9 server."))}</p>
        <textarea name="secret" rows="3" required spellcheck="false" placeholder="${esc(t("pwShareSecretPh", "Paste the password or secret text to share…"))}" aria-label="${esc(t("pwFieldSecret", "Password / secret"))}"></textarea>
        <div style="display:flex;gap:8px;flex-wrap:wrap"><input name="note" maxlength="140" placeholder="${esc(t("pwShareNotePh", "Optional label (shown unencrypted, e.g. Wi-Fi password)"))}" aria-label="${esc(t("pwShareNotePh", "Optional label (shown unencrypted, e.g. Wi-Fi password)"))}" style="flex:1 1 260px">
          ${pick("ttl", t("itamUntil", "Valid until"), [[3600, t("pwShareTtl1h", "1 hour")], [86400, t("pwShareTtl24h", "24 hours"), true], [604800, t("pwShareTtl7d", "7 days")]])}
          ${pick("views", t("pwShareViewsLbl", "views"), [[1, t("pwShareViews1", "1 view"), true], [3, t("pwShareViews3", "3 views")], [5, t("pwShareViews5", "5 views")]])}</div>
        <div><button type="submit" class="btn primary">${ico("link", 14)} ${esc(t("pwShareCreateBtn", "Create encrypted link"))}</button></div><div data-out></div></form>
      <div class="settings-card" style="gap:8px"><h3 style="margin:0;font-size:14px">${esc(t("pwShareListTitle", "Recent share links"))}</h3>
        ${shares.map((s) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;border:1px solid var(--border);border-radius:8px;padding:8px 10px"><div data-i18n-skip><b>${esc(s.note || when(s.createdAt))}</b>
          <span class="badge ${s.active ? "ok" : ""}">${esc(s.active ? t("pwShareActive", "Active") : s.revoked ? t("pwShareRevoked", "Revoked") : s.views >= s.maxViews ? t("guestVchUsed", "Used") : t("pwShareExpired", "Expired"))}</span>
          <div class="hint">${esc([`${s.views}/${s.maxViews} ${t("pwShareViewsLbl", "views")}`, when(s.expiresAt), `@${s.createdBy}`].join(" · "))}</div>${s.accessLog.map((a) => `<div class="hint">${ico("eye", 11)} ${esc(`${when(a.at)} · ${a.ip}`)}</div>`).join("")}</div>
          ${s.active ? `<button type="button" class="btn xs danger" data-revoke="${esc(s.id)}">${esc(t("pwShareRevoke", "Revoke"))}</button>` : ""}</div>`).join("") || `<p class="hint" style="margin:0">${esc(t("pwShareNone", "No one-time share links created yet."))}</p>`}</div></div>`;
    const form = box.querySelector("form");
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const v = Object.fromEntries(new FormData(form));
      try {
        const { fragmentKey, ...enc } = await C.encryptOneTimeShare({ secret: v.secret });
        const { share } = await postJson("/api/passwords/shares/create", { ...enc, expiresInSec: Number(v.ttl), maxViews: Number(v.views), note: v.note.trim() });
        made = `${location.origin}/secret-share.html?id=${encodeURIComponent(share.id)}#${fragmentKey}`;
        await again(true);
      } catch (err) { toast(err.message, "err"); }
    });
    if (made) showMade(box.querySelector("[data-out]"));
    box.querySelectorAll("[data-revoke]").forEach((b) => press(b, async () => { await postJson("/api/passwords/shares/revoke", { id: b.dataset.revoke }); await again(true); }));
  }

  function showMade(out) {
    const url = made;
    made = "";
    out.innerHTML = `<div class="hint">${esc(t("pwShareCopyOnce", "Copy this link now — Z9 does not store the decryption key:"))}</div><div style="display:flex;gap:6px"><input readonly value="${esc(url)}" aria-label="${esc(t("pwTabShares", "One-time links"))}" style="flex:1;min-width:0">
      <button type="button" class="btn sm primary">${ico("copy", 13)} ${esc(t("copyBtn", "Copy"))}</button></div>`;
    out.querySelector("button").addEventListener("click", () => copyText(url));
  }

  window.Z9PasswordsShares = { render };
})();
