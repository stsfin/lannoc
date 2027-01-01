/* Z9 Control Center — "My account": what stands below the e-mails that this person sends to customers from a ticket. Without a signature of the
 * company it is their own text. With one, they see it here, and give the phone number for it. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, authHeaders, drawCard, press } = window.Z9Core;
  const Menu = window.Z9UserMenu;

  async function draw() {
    const me = Menu.account();
    if (!me || me.kind === "emergency") return;
    const card = Menu.card("account-signature-card", "profile");
    card.style.order = "1"; // below the name, whichever script is done first
    const now = await fetchJson("/api/v57/tickets/signature", { headers: authHeaders() }).catch(() => ({})); // an account without tickets has no say here
    const title = t("tktSign", "E-mail signature for tickets");
    const save = `<div><button type="button" class="btn primary" id="acct-signature-save">${ico("save", 13)} ${esc(t("commonSave", "Save"))}</button></div>`;
    drawCard(card, `
      <div class="settings-card-head"><h2>${ico("mail", 15)} ${esc(title)}</h2></div>
      ${now.company ? `<p class="hint">${esc(t("tktSignCo", "Your company has one signature for everybody. Z9 puts your name and phone number in it."))}</p>
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(t("tktPhone", "Phone number"))}</span><input type="text" inputmode="tel" id="acct-phone" maxlength="40" value="${esc(me.phone || "")}" /></label>
        <iframe sandbox="" data-sign title="${esc(title)}" style="width:100%;height:180px;border:1px solid var(--border);border-radius:6px;background:#fff"></iframe>`
      : `<p class="hint">${esc(t("tktSignHint", "Z9 puts it below the e-mails that you send to customers from a ticket. Write your name and phone number, for example."))}</p>
        <textarea id="acct-signature" rows="4" maxlength="1000" aria-label="${esc(title)}" data-i18n-skip>${esc(me.signature || "")}</textarea>`}${save}`);
    const frame = card.querySelector("[data-sign]");
    if (frame) frame.srcdoc = now.html;
    press(card.querySelector("#acct-signature-save"), async () => {
      const phone = card.querySelector("#acct-phone");
      await postJson("/api/v90/account/profile", phone ? { phone: phone.value } : { signature: card.querySelector("#acct-signature").value }, authHeaders());
      await Menu.reload();
      window.dispatchEvent(new Event("z9:ticket-signature"));
      toast(t("commonSaved", "Saved"), "ok");
    });
  }

  window.addEventListener("z9:my-account", draw);
  window.addEventListener("z9:langchange", draw);
  draw();
})();
