/* Z9 Control Center — Reports by e-mail: the settings card, sending one now, the mailbox sign-in and the download. */
(() => {
  "use strict";

  const { t, esc, fetchJson, errorFrom, serverText, saveFile, askServer, cardButton, fillFields, sendCard, notLoaded } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  function toggleReportProviderFields() {
    const prov = byId("set-rep-provider")?.value || "smtp";
    const isOauth = prov === "gmail" || prov === "m365";
    const smtpEl = byId("set-rep-smtp-fields");
    const oauthEl = byId("set-rep-oauth-fields");
    if (smtpEl) smtpEl.style.display = isOauth ? "none" : "";
    if (oauthEl) oauthEl.style.display = isOauth ? "" : "none";
    const port = byId("set-rep-smtp-port");  // the usual port of the other kind; an own port stays
    if (port && prov === "smtps" && port.value === "587") port.value = "465";
    if (port && prov === "smtp" && port.value === "465") port.value = "587";
  }

  function showReportMsg(kind, text) {
    const el = byId("set-reports-msg");
    if (el) { el.textContent = text; el.className = `settings-msg ${kind}`; }
  }

  // When the last report went out, and why the newest one did not (also a scheduled one that nobody watched).
  function renderReportLast(rep) {
    const el = byId("set-reports-last");
    if (!el) return;
    const why = rep.lastError ? serverText(rep.lastErrorKey, rep.lastError, rep.lastErrorParams) : "";
    const when = rep.lastSentAt ? `${t("ui.v69LastSent", "Last sent")}: ${window.LanMapI18n?.formatDateTime?.(rep.lastSentAt) || rep.lastSentAt}` : "";
    el.innerHTML = [when ? esc(when) : "", why ? `<span style="color:var(--red)">⚠ ${esc(why)}</span>` : ""].filter(Boolean).join("<br>");
    el.style.display = when || why ? "" : "none";
  }

  let reportsLoaded = false;

  async function loadReportSettings() {
    try {
      const rep = (await fetchJson("/api/reports/settings")).reports;
      if (!rep) return;
      reportsLoaded = true;
      fillFields({
        "set-rep-enabled": rep.enabled,
        "set-rep-mode": rep.mode || "executive",
        "set-rep-format": rep.format || "pdf",
        "set-rep-sched": rep.scheduleHours || 0,
        "set-rep-provider": rep.provider || "smtp",
        "set-rep-to": rep.to,
        "set-rep-from": rep.from,
        "set-rep-smtp-host": rep.smtpHost,
        "set-rep-smtp-port": rep.smtpPort || 587,
        "set-rep-user": rep.username,
        "set-rep-pass": "",
        "set-rep-cid": rep.clientId,
        "set-rep-csec": "",
        "set-rep-tenant": rep.tenantId || "common",
      });
      toggleReportProviderFields();
      const b = byId("set-reports-badge");
      if (b) {
        b.className = "badge";
        if (rep.ready) {
          b.classList.add("ok");
          b.textContent = t("ui.configuredLabel", "Configured");
        } else {
          b.textContent = t("ui.notConfiguredLabel", "Not Configured");
        }
      }
      for (const [id, saved] of [["set-rep-pass", rep.hasPassword], ["set-rep-csec", rep.hasClientSecret]]) {
        const el = byId(id);
        if (el) { el.placeholder = saved ? t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)") : ""; }
      }
      renderReportLast(rep);
    } catch {} // Save says that nothing is loaded; the next visit to Settings asks again
  }

  byId("set-rep-provider")?.addEventListener("change", toggleReportProviderFields);
  const saveReports = () => {
    if (!reportsLoaded) { loadReportSettings(); throw notLoaded(); }
    return sendCard("settings-reports-card", () => askServer("/api/reports/settings", {
      enabled: Boolean(byId("set-rep-enabled")?.checked),
      mode: byId("set-rep-mode")?.value || "executive",
      format: byId("set-rep-format")?.value || "pdf",
      scheduleHours: Number(byId("set-rep-sched")?.value || 0),
      provider: byId("set-rep-provider")?.value || "smtp",
      to: byId("set-rep-to")?.value || "",
      from: byId("set-rep-from")?.value || "",
      smtpHost: byId("set-rep-smtp-host")?.value || "",
      smtpPort: Number(byId("set-rep-smtp-port")?.value || 587),
      username: byId("set-rep-user")?.value || "",
      password: byId("set-rep-pass")?.value || "",
      clientId: byId("set-rep-cid")?.value || "",
      clientSecret: byId("set-rep-csec")?.value || "",
      tenantId: byId("set-rep-tenant")?.value || "common",
    }));
  };
  const repT = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
  cardButton("btn-save-reports", "set-reports-msg", async () => {
    await saveReports();
    showReportMsg("ok", t("ui.reportsSaved", "✓ Report settings saved."));
    loadReportSettings();
  });
  cardButton("btn-send-report-now", "set-reports-msg", async () => {
    try {
      await saveReports();  // send with what the card shows, not with what was saved before
      const w = (await askServer("/api/reports/send", {})).warning;
      showReportMsg(w ? "err" : "ok", t("ui.reportSent", "✓ Report sent.") + (w ? ` ⚠ ${serverText(w.error_key, w.error, w.error_params)}` : ""));
    } finally { loadReportSettings(); }
  }, ["sendingReport", "⏳ Sending report…"]);
  cardButton("btn-rep-oauth-connect", "set-reports-msg", async () => {
    await saveReports();  // the provider's answer is checked with the saved client ID and secret
    const res = await fetchJson(`/api/reports/oauth-url?provider=${encodeURIComponent(byId("set-rep-provider")?.value || "gmail")}&origin=${encodeURIComponent(location.origin)}`);
    if (!/^https:\/\//i.test(String(res.url || ""))) throw errorFrom(res, "");
    window.open(res.url, "lanmap_report_oauth", "width=560,height=680");
  });
  window.addEventListener("message", (ev) => {
    if (ev.origin !== window.location.origin) return;
    if (ev?.data?.type === "lanmap-report-oauth-fail") showReportMsg("err", `⚠ ${errorFrom(ev.data, "").message}`);
    if (ev?.data?.type === "lanmap-report-oauth-ok") {
      showReportMsg("ok", t("ui.emlConnected", "✓ Mailbox connected."));
      loadReportSettings();
    }
  });
  for (const fmt of ["pdf", "xml"]) {
    byId(`btn-dl-report-${fmt}`)?.addEventListener("click", async () => {
      const mode = byId("set-rep-mode")?.value || "executive";
      try {
        const resp = await fetch(`/api/reports/download?format=${fmt}&mode=${encodeURIComponent(mode)}`);
        if (!resp.ok) throw errorFrom(await resp.json().catch(() => ({})), resp.status);
        saveFile(`lannoc-${mode}-report.${fmt}`, await resp.blob());
      } catch (err) {
        showReportMsg("err", `⚠ ${err.message}`);
      }
    });
  }

  // Shown to administrators only: asked again after a sign-in
  window.addEventListener("lanmap:signed-in", loadReportSettings);
  window.addEventListener("lanmap:tab", (e) => { if (e.detail === "settings") loadReportSettings(); });
})();
