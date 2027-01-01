/* Z9 Control Center — The card "Signature of the company" (Settings, Email): what stands below every e-mail to a customer, with logo, colors and links. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, newSettingsCard, onSettings, press, authHeaders } = window.Z9Core;
  const Editor = window.Z9TextEditor;
  const PATH = "/api/mail/tickets/signature";
  const PLACES = () => [["name", t("tktCoName", "Name of the technician")], ["phone", t("tktPhone", "Phone number")]];

  // An e-mail as the customer sees it. It is in a frame of its own, where nothing can run.
  async function look(title, body) {
    const { html } = await postJson("/api/mail/tickets/preview", body, authHeaders());
    window.Z9UI.openModal({
      title, icon: "mail", maxWidth: "640px",
      bodyHtml: '<iframe sandbox="" data-mail style="width:100%;height:min(420px,60vh);border:1px solid var(--border);border-radius:6px;background:#fff"></iframe>',
      onMount: (bd) => { const f = bd.querySelector("[data-mail]"); f.title = title; f.srcdoc = html; },
    });
  }

  async function mount() {
    const card = newSettingsCard("settings-ticket-signature-card", "email");
    const lang = window.Z9I18n.getLang();
    if (!card || card.dataset.lang === lang) return; // what was typed and not saved stays
    card.dataset.lang = lang;
    card.innerHTML = `<div class="settings-card-head"><h2>${ico("mail", 16)} ${esc(t("tktCoTitle", "Signature of the Company"))}</h2></div>
      <p class="hint">${esc(t("tktCoHint", "It stands below every e-mail that customers get from a ticket, in place of the signatures that technicians write themselves. The logo goes inside the e-mail."))}</p>
      ${Editor.field({ id: "tkt-co-sign", label: t("tktCoTitle", "Signature of the Company"), rows: 6, color: true })}
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;font-size:12px"><span class="hint" style="margin:0">${esc(t("tktTxtInsert", "Insert:"))}</span>
        ${PLACES().map(([id, name]) => `<button type="button" class="btn xs" data-put="${id}">${esc(name)}</button>`).join("")}</div>
      <p class="hint" style="margin:0">${esc(t("tktCoPlaces", "Z9 fills in the name and phone number that each person has in their profile. Put each on a line of its own: a line without a value is left out, also in e-mails that Z9 sends by itself."))}</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap"><button type="button" class="btn primary" data-save disabled>${ico("save", 14)} ${esc(t("commonSave", "Save"))}</button>
        <button type="button" class="btn" data-look>${ico("eye", 13)} ${esc(t("cmdbPreviewBtn", "Preview"))}</button></div>`;
    const text = Editor.wake(card, "tkt-co-sign", { max: 2000 }), save = card.querySelector("[data-save]");
    card.querySelectorAll("[data-put]").forEach((b) => {
      b.addEventListener("mousedown", (e) => e.preventDefault()); // the field keeps the cursor
      b.addEventListener("click", () => { text.setRangeText(`{${b.dataset.put}}`, text.selectionStart, text.selectionEnd); text.focus(); });
    });
    press(card.querySelector("[data-look]"), () => look(t("tktCoTitle", "Signature of the Company"), { text: t("tktCoSample", "This is how your answer looks."), html: text.html }));
    press(save, async () => {
      text.html = (await postJson(PATH, { html: text.html }, authHeaders())).html;
      window.dispatchEvent(new Event("z9:ticket-signature"));
      toast(t("commonSaved", "Saved"), "ok");
    });
    try {
      text.html = (await fetchJson(PATH, { headers: authHeaders() })).html;
      save.disabled = false; // not before: an empty card would take away what is saved
    } catch (e) {
      const why = document.createElement("div");
      why.className = "hint";
      why.textContent = `⚠ ${e.message}`;
      card.append(why);
      delete card.dataset.lang; // the next visit asks again
    }
  }

  window.Z9TicketMailLook = look;
  onSettings(mount);
})();
