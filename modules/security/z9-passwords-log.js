/* Z9 Control Center — Password manager: who did what, in the folders that somebody manages. What an entry is called is read from the opened vault: the
 * server does not know it. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson } = window.Z9Core;
  const V = window.Z9PasswordsVault;
  const WHAT = {
    vault: () => t("pwTabVault", "Vault"), folder: () => t("pwOneFolder", "Folder"), item: () => t("expiryColItem", "Item"), cert: () => t("expSsl", "Certificate"), share: () => t("pwTabShares", "One-time links"), token: () => t("pwTabTokens", "Script tokens"),
  };
  const added = () => t("timeTravelAdded", "Added"), changed = () => t("pwLogChanged", "Changed"), deleted = () => t("rmmWordFimMissing", "Deleted"), shown = () => t("tktRptOpened", "Opened"), access = () => t("pwShareFolderTitle", "Folder access");
  const DID = {
    init: added, create: added, update: changed, rename: changed, delete: deleted, reset: deleted, open: shown, read: shown, copy: () => t("copiedLabel", "Copied"), revoke: () => t("pwShareRevoked", "Revoked"),
    master: () => t("pwMasterChange", "Change master password"), grant: access, keys: access, creators: () => t("pwCreators", "Who may make team folders"), rotate: () => t("pwLogNewKey", "New folder key"),
  };

  async function render(box, again) {
    if (!(await window.Z9PasswordsUnlock.gate(box, again))) return;
    const { entries } = await fetchJson("/api/passwords/audit");
    const names = new Map(V.items().map((i) => [i.id, i.plain?.title]));
    const row = (e) => {
      const [what, did] = e.action.split("_");
      return `<tr><td>${esc(window.Z9I18n.formatDateTime(e.at) || e.at)}</td><td>${esc(e.actor)}</td><td>${esc(WHAT[what]?.() || what)}: ${esc(DID[did]?.() || did)}</td><td>${esc(V.nameOf(e))}</td><td style="overflow-wrap:anywhere">${esc([names.get(e.itemId), e.detail].filter(Boolean).join(" · "))}</td></tr>`;
    };
    box.innerHTML = `<div class="settings-card" style="gap:8px"><h3 style="margin:0;font-size:15px;display:flex;gap:6px;align-items:center">${ico("shield", 15)} ${esc(t("pwAuditTitle", "Password vault audit log"))}</h3>
      ${entries.length ? `<div style="overflow:auto;max-height:65vh"><table class="v24-table" data-i18n-skip><thead><tr>${[t("colTime", "Time"), t("slogUser", "User"), t("actionLabel", "Action"), t("pwOneFolder", "Folder"), t("expiryColDetails", "Details")].map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${entries.map(row).join("")}</tbody></table></div>` : `<p class="hint" style="margin:0">${esc(t("pwAuditEmpty", "No audit events recorded yet."))}</p>`}</div>`;
  }

  window.Z9PasswordsLog = { render };
})();
