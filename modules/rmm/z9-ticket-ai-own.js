/* Z9 Control Center — The card "Your own writing tools" (Settings, Local AI): instructions that stand in the writing menu of a ticket. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, newSettingsCard, onSettings, press, authHeaders } = window.Z9Core;
  const PATH = "/api/v51/ai/ticket-writing";

  // The example that Z9 brings, in the language of the page. Once it is saved, it is a text of the team like the others.
  const shown = (x) => (x.id === "example" ? { id: x.id, name: t("tktAiOwnMail", "Full e-mail from my notes"), do: t("tktAiOwnMailDo", "Write a complete, polite e-mail to the customer from these bullet points or this short summary. Use a greeting, short paragraphs and a closing line. Add no facts, dates or promises that are not in the text.") } : x);

  const row = (x) => `<div data-own="${esc(x.id || "")}" style="display:flex;gap:6px;flex-wrap:wrap;align-items:flex-start;padding:8px;border:1px solid var(--border);border-radius:8px">
    <input type="text" data-own-name maxlength="60" value="${esc(x.name || "")}" placeholder="${esc(t("commonName", "Name"))}" aria-label="${esc(t("commonName", "Name"))}" style="flex:1 1 150px" />
    <textarea data-own-do rows="2" maxlength="1000" placeholder="${esc(t("flowBlkCfgInstr", "Instruction"))}" aria-label="${esc(t("flowBlkCfgInstr", "Instruction"))}" style="flex:3 1 260px">${esc(x.do || "")}</textarea>
    <button type="button" class="btn xs danger" data-own-del aria-label="${esc(t("deleteBtn", "Delete"))}">${ico("trash", 12)}</button></div>`;

  async function mount() {
    const card = newSettingsCard("settings-ticket-writing-card", "ai");
    const lang = window.Z9I18n.getLang();
    if (!card || card.dataset.lang === lang) return; // what was typed and not saved stays
    card.dataset.lang = lang;
    document.getElementById("settings-v51-ai-opts-card")?.after(card); // below the switches for tickets
    card.innerHTML = `<div class="settings-card-head"><h3>${ico("sparkles", 16)} ${esc(t("tktAiOwn", "Your own writing tools"))}</h3></div>
      <p class="hint">${esc(t("tktAiOwnHint", "They are in the menu for writing help in a ticket. Write what the AI should do with the text, for example: Translate it into English."))}</p>
      <div data-rows style="display:flex;flex-direction:column;gap:8px"></div>
      <div style="display:flex;gap:8px"><button type="button" class="btn xs" data-add>${ico("plus", 12)} ${esc(t("addBtn", "Add"))}</button><button type="button" class="btn xs primary" data-save disabled>${ico("save", 12)} ${esc(t("commonSave", "Save"))}</button></div>`;
    const rows = card.querySelector("[data-rows]"), save = card.querySelector("[data-save]");
    const draw = (tools) => { rows.innerHTML = tools.map((x) => row(shown(x))).join(""); };
    rows.addEventListener("click", (e) => e.target.closest("[data-own-del]")?.closest("[data-own]").remove());
    card.querySelector("[data-add]").addEventListener("click", () => { rows.insertAdjacentHTML("beforeend", row({})); rows.lastElementChild.querySelector("input").focus(); });
    press(save, async () => {
      const tools = [...rows.children].map((el) => ({ id: el.dataset.own, name: el.querySelector("[data-own-name]").value, do: el.querySelector("[data-own-do]").value }));
      draw((await postJson(PATH, { tools }, authHeaders())).tools);
      toast(t("commonSaved", "Saved"), "ok");
    });
    try {
      draw((await fetchJson(PATH, { headers: authHeaders() })).tools);
      save.disabled = false; // not before: an empty card would take away what is saved
    } catch (e) { rows.innerHTML = `<div class="hint">⚠ ${esc(e.message)}</div>`; }
  }

  onSettings(mount);
})();
