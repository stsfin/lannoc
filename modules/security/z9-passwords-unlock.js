/* Z9 Control Center — Password manager: the way into the vault, for every page that needs it: the first setup, the master password, the Recovery Key,
 * another master password, and starting over when both are lost. */
(() => {
  "use strict";

  const { t, esc, ico, postJson, copyText, press, saveFile } = window.Z9Core;
  const C = window.Z9PasswordsCrypto, V = window.Z9PasswordsVault;
  const field = (name, label, type = "password", auto = "new-password") => `<label class="field"><span class="hint">${esc(label)}</span><input name="${name}" type="${type}" autocomplete="${auto}"></label>`;
  const NEW = () => field("p1", t("pwNewMaster", "New master password (at least 12 characters)")) + field("p2", t("pwMasterPass2", "Repeat master password"));
  const button = (icon, text, extra = "") => `<button type="submit" class="btn primary" ${extra}>${ico(icon, 14)} ${esc(text)}</button>`;

  // A form that says under its fields what went wrong. run gets the values by name.
  function onSubmit(form, busy, run) {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const say = form.querySelector("[role=alert]"), btn = form.querySelector("[type=submit]");
      btn.disabled = true;
      say.textContent = busy;
      try { await run(Object.fromEntries(new FormData(form))); } catch (err) { say.textContent = err.message; }
      btn.disabled = false;
    });
  }
  const shell = (icon, title, text, body) => `<div class="settings-card" style="max-width:520px;margin:0 auto">
    <h3 style="margin:0;display:flex;gap:6px;align-items:center;font-size:15px">${ico(icon, 16)} ${esc(title)}</h3>
    <p class="hint" style="margin:0">${esc(text)}</p>${body}</div>`;
  const form = (body) => `<form style="display:flex;flex-direction:column;gap:10px">${body}<div role="alert" class="hint" style="color:var(--amber)"></div></form>`;

  function newMaster({ p1, p2 }) {
    if (p1.length < 12) throw new Error(t("pwErrPassShort", "Use at least 12 characters for your master password."));
    if (p1 !== p2) throw new Error(t("pwErrPassMatch", "The two master passwords do not match."));
    return p1;
  }

  // Shown once. Whoever closes the window without saving it makes another with a new master password.
  function showRecoveryKey(key, done) {
    const d = V.dialog({
      title: t("pwRecoveryTitle", "Save your Recovery Key"), closed: done, html: `<div style="display:flex;flex-direction:column;gap:12px">
        <p class="hint" style="margin:0">${esc(t("pwRecoveryWarn", "Print or store this Recovery Key in a safe place. It is shown only once and is the only way to reset a forgotten master password."))}</p>
        <code style="font-size:15px;padding:12px;border:1px solid var(--border);border-radius:8px;user-select:all;overflow-wrap:anywhere" data-i18n-skip>${esc(key)}</code>
        <div style="display:flex;gap:8px"><button type="button" class="btn sm" data-copy>${ico("copy", 13)} ${esc(t("copyBtn", "Copy"))}</button>
          <button type="button" class="btn sm" data-file>${ico("download", 13)} ${esc(t("downloadWord", "Download"))}</button></div>
        <label class="check-row"><input type="checkbox" data-ack> ${esc(t("pwRecoveryAck", "I have saved my Recovery Key safely"))}</label>
        <div><button type="button" class="btn primary" data-done disabled>${esc(t("pwContinueVault", "Open vault"))}</button></div></div>`,
    });
    const at = (sel) => d.el.querySelector(sel);
    at("[data-copy]").addEventListener("click", () => copyText(key));
    at("[data-file]").addEventListener("click", () => saveFile("z9-recovery-key.txt", new Blob([`${location.origin}\n@${V.status().username}\n${key}\n`], { type: "text/plain" })));
    at("[data-ack]").addEventListener("change", (e) => { at("[data-done]").disabled = !e.target.checked; });
    at("[data-done]").addEventListener("click", d.close);
  }

  function drawSetup(box, again) {
    box.innerHTML = shell("key", t("pwSetupTitle", "Set up your password vault"), t("pwSetupDesc", "Choose a strong master password. It never leaves your browser — the Z9 server only stores encrypted data. You will also get a one-time Recovery Key in case you forget it."),
      form(`${field("p1", t("pwMasterPass", "Master password (at least 12 characters)"))}${field("p2", t("pwMasterPass2", "Repeat master password"))}<div>${button("lock", t("pwSetupBtn", "Create encrypted vault"))}</div>`));
    onSubmit(box.querySelector("form"), t("pwGeneratingKeys", "Generating your encryption keys in the browser…"), async (v) => {
      const made = await C.makeVault(newMaster(v));
      await postJson("/api/passwords/setup", made.payload);
      await V.opened(made);
      showRecoveryKey(made.recoveryKey, again);
    });
  }

  function drawUnlock(box, again) {
    box.innerHTML = shell("lock", t("pwUnlockTitle", "Unlock password vault"), t("pwUnlockDesc", "Enter your master password to decrypt your vault in this browser."),
      form(`${field("master", t("pwMasterPassPh", "Master password"), "password", "off")}<div style="display:flex;gap:8px;justify-content:space-between;flex-wrap:wrap">${button("unlock", t("pwUnlockBtn", "Unlock"))}
        <button type="button" class="btn sm" data-recover>${esc(t("pwForgotMaster", "Use Recovery Key…"))}</button></div>`));
    onSubmit(box.querySelector("form"), t("pwUnlocking", "Decrypting keys…"), async ({ master }) => {
      const keys = await C.openVault(V.status(), master).catch(() => { throw new Error(t("pwWrongMaster", "Wrong master password.")); });
      await V.opened(keys);
      again();
    });
    box.querySelector("[data-recover]").addEventListener("click", () => recover(again));
    box.querySelector("input").focus({ preventScroll: true });
  }

  function recover(again) {
    const d = V.dialog({
      title: t("pwRecoverModalTitle", "Reset master password with Recovery Key"),
      html: form(`${field("key", t("pwRecoveryKeyLbl", "Recovery Key"), "text", "off")}${NEW()}<div style="display:flex;gap:8px;justify-content:space-between;flex-wrap:wrap">${button("key", t("pwRecoverBtn", "Reset master password"))}
        <button type="button" class="btn sm danger" data-over>${esc(t("pwStartOver", "Start over with an empty vault"))}</button></div>`),
    });
    onSubmit(d.el.querySelector("form"), t("pwUnlocking", "Decrypting keys…"), async (v) => change(d, v.key.toUpperCase().replace(/[^A-Z0-9]/g, ""), true, v, again));
    press(d.el.querySelector("[data-over]"), () => startOver(d, again));
  }

  // The keys of the vault stay the same, encrypted with the new master password and a new Recovery Key.
  async function change(d, secret, isRecovery, values, again) {
    const master = newMaster(values);
    const made = await C.changeMaster(V.status(), secret, isRecovery, master)
      .catch(() => { throw new Error(isRecovery ? t("pwWrongRecovery", "Invalid Recovery Key.") : t("pwWrongMaster", "Wrong master password.")); });
    await postJson("/api/passwords/master", made.payload);
    await V.opened(made);
    d?.close();
    showRecoveryKey(made.recoveryKey, again);
  }

  async function startOver(d, again) {
    const sure = await window.Z9UI.confirm(t("pwStartOverWarn", "Your own passwords are deleted, and so are team folders that only you can open. Nobody can bring them back. You see other team folders again once somebody who manages them has opened Z9."),
      { danger: true, title: t("pwStartOver", "Start over with an empty vault"), confirmText: t("pwStartOver", "Start over with an empty vault") });
    if (!sure) return;
    await postJson("/api/passwords/reset", {});
    d?.close();
    V.lock();
    again();
  }

  // For a page that shows something of the vault: true when it is open. Otherwise the way to open it is in the box, and again() is called afterwards.
  async function gate(box, again) {
    V.watch(box, again);
    if (!C.isSecure()) {
      const admin = window.Z9PageRights?.().admin;
      box.innerHTML = shell("lock", t("pwHttpsRequiredTitle", "HTTPS or localhost required"), t("pwHttpsRequiredDesc", "The password manager encrypts and decrypts everything inside your browser using WebCrypto. Browsers disable WebCrypto over plain HTTP on a network. Open Z9 over HTTPS or on localhost to use the password manager."),
        admin ? `<div><button type="button" class="btn primary" data-https>${ico("shield", 14)} ${esc(t("pwOpenHttpsSettings", "Open HTTPS / TLS settings"))}</button></div>` : "");
      box.querySelector("[data-https]")?.addEventListener("click", () => { document.getElementById("z9-my-passwords")?.remove(); window.Z9SettingsCards.open("settings-v56-tls-card", "security"); });
      return false;
    }
    if (V.isOpen()) { await V.reload(); return V.isOpen(); }
    (await V.loadStatus()).initialized ? drawUnlock(box, again) : drawSetup(box, again);
    return false;
  }

  // The gate in a window of its own, for a card that shows a few entries.
  function askOpen(again) {
    const d = V.dialog({ title: t("pwNavTitle", "Passwords"), html: "<div></div>" });
    const box = d.el.querySelector(".lmui-dialog-body > div");
    const draw = async () => { if (await gate(box, draw)) { d.close(); again(); } };
    draw().catch((e) => { box.textContent = e.message; });
  }

  // "Master password" in the window My passwords.
  async function renderMaster(box, again) {
    if (!(await gate(box, again))) return;
    box.innerHTML = `${shell("key", t("pwMasterChange", "Change master password"), t("pwRecoveryWarn", "Print or store this Recovery Key in a safe place. It is shown only once and is the only way to reset a forgotten master password."),
      form(`${field("master", t("pwMasterOld", "Current master password"), "password", "off")}${NEW()}<div>${button("lock", t("pwMasterChange", "Change master password"))}</div>`))}
      <div style="max-width:520px;margin:12px auto 0;display:flex;gap:8px;justify-content:space-between;flex-wrap:wrap"><button type="button" class="btn" data-lock>${ico("lock", 14)} ${esc(t("pwLockBtn", "Lock vault"))}</button>
      <button type="button" class="btn danger" data-over>${esc(t("pwStartOver", "Start over with an empty vault"))}</button></div>`;
    onSubmit(box.querySelector("form"), t("pwUnlocking", "Decrypting keys…"), (v) => change(null, v.master, false, v, again));
    box.querySelector("[data-lock]").addEventListener("click", () => V.lock());
    press(box.querySelector("[data-over]"), () => startOver(null, again));
  }

  window.Z9PasswordsUnlock = { gate, askOpen, renderMaster };
})();
