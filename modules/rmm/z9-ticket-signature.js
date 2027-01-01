/* Z9 Control Center — "My account": the signature below the e-mails that this person sends to customers from a ticket. */
(() => {
  "use strict";

  const { t, esc, ico, toast, postJson, authHeaders, drawCard, press } = window.Z9Core;
  const Menu = window.Z9UserMenu;

  function draw() {
    const me = Menu.account();
    if (!me || me.kind === "emergency") return;
    const card = Menu.card("account-signature-card", "profile");
    card.style.order = "1"; // below the name, whichever script is done first
    drawCard(card, `
      <div class="settings-card-head"><h2>${ico("mail", 15)} ${esc(t("tktSign", "E-mail signature for tickets"))}</h2></div>
      <p class="hint">${esc(t("tktSignHint", "Z9 puts it below the e-mails that you send to customers from a ticket. Write your name and phone number, for example."))}</p>
      <textarea id="acct-signature" rows="4" maxlength="1000" aria-label="${esc(t("tktSign", "E-mail signature for tickets"))}" data-i18n-skip>${esc(me.signature || "")}</textarea>
      <div><button type="button" class="btn primary" id="acct-signature-save">${ico("save", 13)} ${esc(t("commonSave", "Save"))}</button></div>`);
    press(card.querySelector("#acct-signature-save"), async () => {
      await postJson("/api/v90/account/profile", { signature: card.querySelector("#acct-signature").value }, authHeaders());
      await Menu.reload();
      toast(t("commonSaved", "Saved"), "ok");
    });
  }

  window.addEventListener("z9:my-account", draw);
  window.addEventListener("z9:langchange", draw);
  draw();
})();
