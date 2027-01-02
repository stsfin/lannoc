/* Z9 Control Center — Password manager: the window "My passwords" of the menu with the name of who is signed in. Nobody else sees what is in it. */
(() => {
  "use strict";

  const { t, esc, ico, tabWindow, escapeCloses } = window.Z9Core;
  const ID = "z9-my-passwords";

  function open() {
    tabWindow(ID, `${ico("key", 16)} ${esc(t("pwMine", "My passwords"))}`, [
      { id: "entries", name: () => t("pwNavTitle", "Passwords"), render: (box, again) => window.Z9PasswordsList.render(box, again, true) },
      { id: "import", name: () => t("pwTabImport", "Import"), render: (box, again) => window.Z9PasswordsImport.render(box, again, true) },
      { id: "master", name: () => t("pwMasterPassPh", "Master password"), render: window.Z9PasswordsUnlock.renderMaster },
    ], "entries", { width: 980 });
  }
  escapeCloses(ID, () => document.getElementById(ID).remove());

  window.Z9MyPasswords = { open };
})();
