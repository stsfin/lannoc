/* Z9 Control Center — The card "Tickets by email" (Settings, Email): which mailbox is read, who may open tickets, and who is told. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, serverText, askServer, cardButton, fillFields, sendCard, showBoxMsg, redrawCard, notLoaded } = window.Z9Core;
  const CARD = "settings-ticket-mail-card";
  const MSG = "tkt-mail-msg";
  const byId = (id) => document.getElementById(id);
  let loaded = false;

  // Why an e-mail did not become a ticket.
  const WHY = () => ({
    reply: t("tktMailWhyAuto", "automatic e-mail"), bounce: t("tktMailWhyAuto", "automatic e-mail"), list: t("tktMailWhyList", "mailing list"),
    own: t("tktMailWhyAuto", "automatic e-mail"), many: t("tktMailWhyMany", "too many from one sender"), unknown: t("tktMailWhyUnknown", "unknown sender"),
  });

  function mount() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || byId(CARD)) return;
    const card = document.createElement("div");
    card.id = CARD;
    card.className = "settings-card";
    card.dataset.v26Cat = "email";
    const check = (id, text) => `<label class="chk"><input type="checkbox" id="tkt-mail-${id}" /><span>${esc(text)}</span></label>`;
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>${ico("ticket", 16)} ${esc(t("tktMailTitle", "Tickets by Email"))}</h2>
        <label class="check-row"><input type="checkbox" id="tkt-mail-on" /> ${esc(t("tktMailOn", "Turn new e-mails into tickets"))}</label>
      </div>
      <p class="hint">${esc(t("tktMailHint", "Z9 checks the inbox every minute. A new e-mail opens a ticket, a reply becomes a note there. Nothing in the mailbox is changed or deleted."))}</p>
      <div id="tkt-mail-service" class="hint" style="display:none;color:var(--amber)"></div>
      <div id="tkt-mail-imap" style="display:none">
        <div class="row-2">
          <div class="field"><label>${esc(t("tktMailImapHost", "IMAP server"))}</label><input type="text" id="tkt-mail-host" placeholder="imap.example.com" /></div>
          <div class="field"><label>${esc(t("commonLblPort", "Port"))}</label><input type="number" id="tkt-mail-port" min="1" max="65535" value="993" /></div>
        </div>
        <div class="row-2">
          <div class="field"><label>${esc(t("nokiaLblUser", "Username"))}</label><input type="text" id="tkt-mail-user" autocomplete="off" /></div>
          <div class="field"><label>${esc(t("nokiaLblPass", "Password"))}</label><input type="password" id="tkt-mail-pass" autocomplete="new-password" /></div>
        </div>
      </div>
      <div class="row-2">
        <div class="field"><label>${esc(t("tktMailWho", "Who may open tickets"))}</label>
          <select id="tkt-mail-who"><option value="all">${esc(t("tktMailAll", "Everybody"))}</option><option value="known">${esc(t("tktMailKnown", "Only customers with a saved address"))}</option></select></div>
        <div class="field"><label>${esc(t("tktMailNotify", "Notify these addresses of new tickets"))}</label><input type="text" id="tkt-mail-notify" placeholder="support@example.com" /></div>
      </div>
      <div style="display:flex;flex-direction:column;gap:6px;font-size:12px">
        ${check("confirm", t("tktMailConfirm", "Send the customer the ticket number"))}
        ${check("logged", t("tktMailTellLogged", "Also when a technician enters the ticket, for example after a call"))}
        ${check("done", t("tktMailTellDone", "Tell the customer when the ticket is completed"))}
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">
        <button type="button" class="btn primary" id="tkt-mail-save">${ico("save", 14)} ${esc(t("commonSave", "Save"))}</button>
        <button type="button" class="btn" id="tkt-mail-check">${ico("refresh", 14)} ${esc(t("alertCorrEvalBtn", "Check now"))}</button>
      </div>
      <div class="settings-msg hidden" id="${MSG}"></div>
      <div class="hint" id="tkt-mail-state"></div>`;
    grid.appendChild(card);

    cardButton("tkt-mail-save", MSG, async () => {
      await save();
      showBoxMsg(MSG, "ok", t("commonSavedOk", "Saved ✓"));
      await load();
    });
    cardButton("tkt-mail-check", MSG, async () => {
      await save(); // look with what the card shows
      try {
        const r = await askServer("/api/mail/tickets/check", {});
        showBoxMsg(MSG, "ok", serverText("tktMailChecked", "✓ New tickets: {tickets} · Replies: {notes} · Left out: {skipped}", r));
      } finally { await load(); }
    });
  }

  function save() {
    if (!loaded) { load(); throw notLoaded(); }
    return sendCard(CARD, () => askServer("/api/mail/tickets", {
      enabled: byId("tkt-mail-on").checked,
      who: byId("tkt-mail-who").value,
      confirm: byId("tkt-mail-confirm").checked,
      tellLogged: byId("tkt-mail-logged").checked,
      tellDone: byId("tkt-mail-done").checked,
      notify: byId("tkt-mail-notify").value,
      imapHost: byId("tkt-mail-host").value,
      imapPort: byId("tkt-mail-port").value || 993,
      imapUser: byId("tkt-mail-user").value,
      imapPassword: byId("tkt-mail-pass").value,
    }));
  }

  function drawState(s) {
    const when = (x) => window.Z9I18n?.formatDateTime?.(x) || x;
    const lines = [];
    if (s.lastCheck) lines.push(esc(serverText("tktMailState", "Last check: {when} · Tickets so far: {n}", { when: when(s.lastCheck), n: s.made })));
    if (s.lastError) lines.push(`<span style="color:var(--red)">⚠ ${esc(serverText(s.lastErrorKey, s.lastError, s.lastErrorParams))}</span>`);
    if (s.left.length) {
      const why = WHY();
      lines.push(esc(t("tktMailLeft", "Left out lately:")), ...s.left.map((x) => `<span data-i18n-skip>${esc([x.from, x.subject].filter(Boolean).join(" · "))}</span>: ${esc(why[x.why] || x.why)}`));
    }
    byId("tkt-mail-state").innerHTML = lines.join("<br>");
  }

  async function load() {
    let d;
    try { d = await fetchJson("/api/mail/tickets"); } catch { return; } // Save says that nothing is loaded
    if (!byId(CARD) || !d.tickets) return;
    loaded = true;
    const c = d.tickets;
    fillFields({
      "tkt-mail-on": c.enabled, "tkt-mail-who": c.who, "tkt-mail-confirm": c.confirm, "tkt-mail-logged": c.tellLogged, "tkt-mail-done": c.tellDone, "tkt-mail-notify": c.notify,
      "tkt-mail-host": c.imapHost, "tkt-mail-port": c.imapPort, "tkt-mail-user": c.imapUser, "tkt-mail-pass": "",
    });
    byId("tkt-mail-pass").placeholder = c.hasPassword ? t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)") : "";
    byId("tkt-mail-imap").style.display = d.service ? "none" : "";
    const line = byId("tkt-mail-service");
    const again = d.service && c.enabled && !d.mayRead; // it was connected for sending only
    line.style.display = again ? "" : "none";
    line.textContent = again ? `⚠ ${t("emlErrMayNotRead", "Z9 may only send with this mailbox. Connect it again so that it may also read e-mails.")}` : "";
    drawState(d.state);
  }

  mount();
  load();
  window.addEventListener("z9:mail-account", load);
  window.addEventListener("z9:signed-in", load);
  window.addEventListener("z9:langchange", () => { redrawCard(CARD, mount); load(); });
  window.addEventListener("z9:tab", (e) => { if (e.detail === "settings") load(); });
})();
