/* Z9 Control Center — Password Manager sidebar page (Vault, Share Links, Import, Audit). */
(() => {
  "use strict";

  const { t, esc, ico, tabWindow, subpages, tellSubpage } = window.Z9Core;
  const PARTS = () => {
    const pwOnly = Boolean(window.Z9PageRights && window.Z9PageRights().passwordsOnly);
    const all = [
      ["", "key", t("pwTabVault", "Vault")],
      ["certs", "shield", t("pwTabCerts", "Certificates")],
      ["shares", "send", t("pwTabShares", "One-time links")],
      ["tokens", "terminal", t("pwTabTokens", "Script tokens")],
      ["import", "upload", t("pwTabImport", "Import")],
      ["audit", "shield", t("pwTabAudit", "Audit log")],
    ];
    return pwOnly ? all.slice(0, 1) : all;
  };
  const pageName = () => t("pwNavTitle", "Passwords");
  let at = "";

  async function render(box, again) {
    const body = document.createElement("div");
    if (at === "") await window.Z9PasswordsVault.render(body, again);
    else if (at === "certs") await window.Z9PasswordsCerts.render(body, again);
    else if (at === "shares") await window.Z9PasswordsShares.renderShares(body, again);
    else if (at === "tokens") await window.Z9PasswordsTokens.render(body, again);
    else if (at === "import") await window.Z9PasswordsImport.render(body, again);
    else if (at === "audit") await window.Z9PasswordsShares.renderAudit(body, again);

    box.innerHTML = `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">${PARTS().map(([id, icon, name]) => `<button type="button" class="btn sm ${id === at ? "primary" : ""}" data-pw-part="${id}" aria-pressed="${id === at}">${ico(icon, 14)} ${esc(name)}</button>`).join("")}</div>`;
    box.appendChild(body);
    box.querySelectorAll("[data-pw-part]").forEach((b) => b.addEventListener("click", () => { at = b.dataset.pwPart; again(); }));
    tellSubpage();
  }

  const page = window.Z9SidebarPages.add({ id: "passwords", name: pageName, feature: "passwords", render });

  subpages.passwords = {
    list: () => PARTS().map(([id, , label]) => ({ id, label })),
    current: () => at,
    open: (id) => { at = id; document.getElementById("tab-passwords")?.click(); },
  };

  function open() {
    window.Z9Features.open("passwords", () => {
      if (page.isThere()) page.open();
      else tabWindow("z9-passwords-window", `${ico("key", 16)} ${esc(pageName())}`, [{ id: "passwords", name: pageName, render }], "passwords", { width: 1180 });
    });
  }

  window.Z9PasswordsPage = { open };
})();
