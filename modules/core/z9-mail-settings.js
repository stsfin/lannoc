/* Z9 Control Center — The mail account of the server (Settings, Email): SMTP, or a Gmail or Microsoft 365 mailbox, and a test mail.
   Says "z9:mail-account" when it was saved or connected, for the cards that send or read with it. */
(() => {
  "use strict";

  const { t, fetchJson, errorFrom, serverText, askServer, cardButton, fillFields, sendCard, showBoxMsg, notLoaded } = window.Z9Core;
  const byId = (id) => document.getElementById(id);
  const MSG = "set-mail-msg";

  function showProviderFields() {
    const prov = byId("set-mail-provider").value;
    const service = prov === "gmail" || prov === "m365";
    byId("set-mail-smtp-fields").style.display = service ? "none" : "";
    byId("set-mail-oauth-fields").style.display = service ? "" : "none";
    const port = byId("set-mail-smtp-port"); // the usual port of the other kind; an own port stays
    if (prov === "smtps" && port.value === "587") port.value = "465";
    if (prov === "smtp" && port.value === "465") port.value = "587";
  }

  let loaded = false;

  async function load() {
    let mail;
    try { mail = (await fetchJson("/api/mail/settings")).mail; } catch { return; } // Save says that nothing is loaded
    if (!mail) return;
    loaded = true;
    fillFields({
      "set-mail-provider": mail.provider,
      "set-mail-from": mail.from,
      "set-mail-smtp-host": mail.smtpHost,
      "set-mail-smtp-port": mail.smtpPort,
      "set-mail-user": mail.username,
      "set-mail-pass": "",
      "set-mail-cid": mail.clientId,
      "set-mail-csec": "",
      "set-mail-tenant": mail.tenantId,
    });
    showProviderFields();
    const badge = byId("set-mail-badge");
    badge.className = `badge${mail.ready ? " ok" : ""}`;
    badge.textContent = mail.ready ? t("ui.configuredLabel", "Configured") : t("ui.notConfiguredLabel", "Not Configured");
    for (const [id, saved] of [["set-mail-pass", mail.hasPassword], ["set-mail-csec", mail.hasClientSecret]]) {
      byId(id).placeholder = saved ? t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)") : "";
    }
  }

  const changed = () => { load(); window.dispatchEvent(new CustomEvent("z9:mail-account")); };

  function save() {
    if (!loaded) { load(); throw notLoaded(); }
    return sendCard("settings-mail-card", () => askServer("/api/mail/settings", {
      provider: byId("set-mail-provider").value,
      from: byId("set-mail-from").value,
      smtpHost: byId("set-mail-smtp-host").value,
      smtpPort: Number(byId("set-mail-smtp-port").value || 587),
      username: byId("set-mail-user").value,
      password: byId("set-mail-pass").value,
      clientId: byId("set-mail-cid").value,
      clientSecret: byId("set-mail-csec").value,
      tenantId: byId("set-mail-tenant").value || "common",
    }));
  }

  byId("set-mail-provider").addEventListener("change", showProviderFields);
  cardButton("btn-save-mail", MSG, async () => {
    await save();
    showBoxMsg(MSG, "ok", t("commonSavedOk", "Saved ✓"));
    changed();
  });
  cardButton("btn-mail-test", MSG, async () => {
    const to = byId("set-mail-test-to").value.trim();
    await save(); // test what the card shows, not what was saved before
    changed();
    const warning = (await askServer("/api/mail/test", { to })).warning;
    showBoxMsg(MSG, warning ? "err" : "ok", serverText("mailTestSent", "✓ Test e-mail sent to {to}.", { to })
      + (warning ? ` ⚠ ${serverText(warning.error_key, warning.error, warning.error_params)}` : ""));
  });
  cardButton("btn-mail-connect", MSG, async () => {
    await save(); // the provider's answer is checked with the saved client ID and secret
    const res = await fetchJson(`/api/reports/oauth-url?provider=${encodeURIComponent(byId("set-mail-provider").value)}&origin=${encodeURIComponent(location.origin)}`);
    if (!/^https:\/\//i.test(String(res.url || ""))) throw errorFrom(res, "");
    window.open(res.url, "z9_report_oauth", "width=560,height=680");
  });
  window.addEventListener("message", (ev) => {
    if (ev.origin !== window.location.origin) return;
    if (ev.data?.type === "z9-report-oauth-fail") showBoxMsg(MSG, "err", `⚠ ${errorFrom(ev.data, "").message}`);
    if (ev.data?.type === "z9-report-oauth-ok") {
      showBoxMsg(MSG, "ok", t("ui.emlConnected", "✓ Mailbox connected."));
      changed();
    }
  });

  // Shown to administrators only: asked again after a sign-in
  window.addEventListener("z9:signed-in", load);
  window.addEventListener("z9:langchange", load);
  window.addEventListener("z9:tab", (e) => { if (e.detail === "settings") load(); });
  load();
})();
