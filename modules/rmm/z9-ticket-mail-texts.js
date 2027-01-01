/* Z9 Control Center — The card "Texts of the e-mails to customers" (Settings, Email): what Z9 writes when a ticket is opened or completed. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, newSettingsCard, onSettings, press, authHeaders } = window.Z9Core;
  const PATH = "/api/mail/tickets/texts";
  const PLACES = ["id", "title", "name"];

  // The same texts as in z9_ticket_mail_texts.py. A customer gets them in their own language, as long as there is no own text.
  const KINDS = () => [
    ["received", t("tktTxtReceived", "When an e-mail opens a ticket"), t("tktMailGotIt", "We have received your message. Its number is {id}. To add something, reply to this e-mail.")],
    ["logged", t("tktTxtLogged", "When a technician enters a ticket"), t("tktMailLogged", "We have opened a ticket for your request. Its number is {id}. To add something, reply to this e-mail.")],
    ["done", t("tktTxtDone", "When a ticket is completed"), t("tktMailDone", "Your request {id} has been completed. If something is still missing, reply to this e-mail.")],
  ];
  const NAMES = () => ({ id: t("custFieldFtNumber", "Number"), title: t("flowBlkCfgTitle", "Title"), name: t("tktTxtName", "Customer's name") });

  // As _filled() in z9_ticket_mail_texts.py does it.
  const filled = (text, values) => text.replace(/\{(id|title|name)\}/g, (_, key) => values[key]);

  function part([kind, label, standard], own) {
    return `<div data-kind="${kind}" style="display:flex;flex-direction:column;gap:6px">
      <b style="font-size:12.5px">${esc(label)}</b>
      <textarea rows="4" maxlength="2000" aria-label="${esc(label)}" data-i18n-skip>${esc(own || standard)}</textarea>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;font-size:12px"><span class="hint" style="margin:0">${esc(t("tktTxtInsert", "Insert:"))}</span>
        ${PLACES.map((p) => `<button type="button" class="btn xs" data-put="${p}">${esc(NAMES()[p])}</button>`).join("")}
        <span style="margin-inline-start:auto"></span>
        <button type="button" class="btn xs" data-look>${ico("eye", 12)} ${esc(t("cmdbPreviewBtn", "Preview"))}</button>
        <button type="button" class="btn xs" data-standard>↩ ${esc(t("tktTxtStandard", "Text of Z9"))}</button></div>
    </div>`;
  }

  function preview(label, text) {
    const values = { id: "TKT-1A2B3C", title: t("tktTxtSample", "The printer does not print"), name: window.Z9UserMenu.account()?.displayName || t("commonCustomer", "Customer") };
    window.Z9UI.openModal({
      title: label, icon: "mail", maxWidth: "560px",
      bodyHtml: `<div data-i18n-skip style="display:flex;flex-direction:column;gap:10px"><b>[${esc(values.id)}] ${esc(values.title)}</b><div style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(filled(text, values))}</div></div>`,
    });
  }

  async function mount() {
    const card = newSettingsCard("settings-ticket-texts-card", "email");
    const lang = window.Z9I18n.getLang();
    if (!card || card.dataset.lang === lang) return; // what was typed and not saved stays
    card.dataset.lang = lang;
    const kinds = KINDS();
    card.innerHTML = `<div class="settings-card-head"><h2>${ico("mail", 16)} ${esc(t("tktTxtTitle", "Texts of the E-mails to Customers"))}</h2></div>
      <p class="hint">${esc(t("tktTxtHint", "Z9 sends these by itself. Which of them go out is set under Tickets by Email. Without changes, each customer gets the text of Z9 in their own language."))}</p>
      <div data-rows style="display:flex;flex-direction:column;gap:14px"></div>
      <div><button type="button" class="btn primary" data-save disabled>${ico("save", 14)} ${esc(t("commonSave", "Save"))}</button></div>`;
    const rows = card.querySelector("[data-rows]"), save = card.querySelector("[data-save]");
    const draw = (own) => { rows.innerHTML = kinds.map((k) => part(k, own[k[0]])).join(""); };
    const of = (el) => { const box = el.closest("[data-kind]"); return { text: box.querySelector("textarea"), kind: kinds.find((k) => k[0] === box.dataset.kind) }; };
    rows.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (!button) return;
      const { text, kind } = of(button);
      if (button.dataset.put) {
        text.setRangeText(`{${button.dataset.put}}`, text.selectionStart, text.selectionEnd, "end");
        text.focus();
      } else if ("standard" in button.dataset) text.value = kind[2];
      else preview(kind[1], text.value.trim() || kind[2]);
    });
    press(save, async () => {
      const own = {};
      for (const box of rows.children) {
        const { text, kind } = of(box);
        if (text.value.trim() !== kind[2]) own[kind[0]] = text.value;
      }
      draw((await postJson(PATH, { own }, authHeaders())).own);
      toast(t("commonSaved", "Saved"), "ok");
    });
    try {
      draw((await fetchJson(PATH, { headers: authHeaders() })).own);
      save.disabled = false; // not before: an empty card would take away what is saved
    } catch (e) {
      rows.innerHTML = `<div class="hint">⚠ ${esc(e.message)}</div>`;
      delete card.dataset.lang; // the next visit asks again
    }
  }

  onSettings(mount);
})();
