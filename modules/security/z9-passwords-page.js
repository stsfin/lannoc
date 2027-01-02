/* Z9 Control Center — Password manager: the page "Team passwords" of the sidebar. With the top bar it opens in a window, from Tools. The own passwords
 * are in the menu with the name of who is signed in (z9-my-passwords.js). */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, tabWindow, subpages, tellSubpage } = window.Z9Core;
  const PARTS = () => [
    ["", "key", t("pwNavTitle", "Passwords"), (...a) => window.Z9PasswordsList.render(...a, false)],
    ["certs", "shield", t("pwTabCerts", "Certificates"), (...a) => window.Z9PasswordsCerts.render(...a)],
    ["shares", "send", t("pwTabShares", "One-time links"), (...a) => window.Z9PasswordsShares.render(...a), true],
    ["tokens", "terminal", t("pwTabTokens", "Script tokens"), (...a) => window.Z9PasswordsTokens.render(...a), true],
    ["import", "upload", t("pwTabImport", "Import"), (...a) => window.Z9PasswordsImport.render(...a, false), true],
    ["audit", "clock", t("pwTabAudit", "Audit log"), (...a) => window.Z9PasswordsLog.render(...a)],
  ].filter(([, , , , change]) => !change || (window.Z9PasswordsVault?.status()?.keepsTeam ?? !window.Z9PageRights?.().only)); // not for somebody who only uses passwords
  const pageName = () => t("pwTeam", "Team passwords");
  let at = "";

  // For somebody without a vault: it is their own, also here. Without a team folder to open, there is nothing to set one up for.
  async function renderFirst(box, again, mayCreate) {
    const has = mayCreate || (await fetchJson("/api/passwords/folders")).folders.some((f) => f.kind === "shared");
    box.innerHTML = `<div class="settings-card" style="max-width:520px;margin:0 auto 12px"><p class="hint" style="margin:0">${esc(has ? t("pwTeamOwnVault", "There is no common password for the team: you open team folders with a vault of your own, which only you have the master password of. Administrators, and people they allow it, make the team folders and choose who may open them.")
      : t("pwTeamNone", "Nobody has shared a folder with you yet."))}</p></div><div></div>`;
    if (has) await window.Z9PasswordsUnlock.gate(box.lastElementChild, again);
  }

  async function render(box, again) {
    const V = window.Z9PasswordsVault, status = V.isOpen() ? V.status() : await V.loadStatus();
    if (!status.initialized) { tellSubpage(); await renderFirst(box, again, status.mayCreate); return; }
    const parts = PARTS(), part = parts.find(([id]) => id === at) || parts[0];
    at = part[0];
    box.innerHTML = `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">${parts.map(([id, icon, name]) => `<button type="button" class="btn sm ${id === at ? "primary" : ""}" data-part="${id}" aria-pressed="${id === at}">${ico(icon, 14)} ${esc(name)}</button>`).join("")}</div><div></div>`;
    box.querySelectorAll("[data-part]").forEach((b) => b.addEventListener("click", () => { at = b.dataset.part; again(); }));
    tellSubpage();
    await part[3](box.lastElementChild, again);
  }

  const page = window.Z9SidebarPages.add({ id: "passwords", name: pageName, feature: "passwords", render });

  // The entries below the page in the sidebar.
  subpages.passwords = {
    list: () => (window.Z9PasswordsVault?.status()?.initialized === false ? [] : PARTS()).map(([id, , label]) => ({ id, label })),
    current: () => at,
    open: (id) => { at = id; document.getElementById("tab-passwords").click(); },
  };

  function open() {
    window.Z9Features.open("passwords", () => {
      if (page.isThere()) page.open();
      else tabWindow("z9-passwords-window", `${ico("key", 16)} ${esc(pageName())}`, [{ id: "passwords", name: pageName, render }], "passwords", { width: 1180 });
    });
  }

  window.Z9PasswordsPage = { open };
})();
