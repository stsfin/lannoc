/* Z9 Control Center — Reports by e-mail: the settings card, sending one now and the download. The mail account is in z9-mail-settings.js. */
(() => {
  "use strict";

  const { t, esc, fetchJson, errorFrom, serverText, saveFile, askServer, cardButton, fillFields, sendCard, notLoaded } = window.Z9Core;
  const byId = (id) => document.getElementById(id);

  function showReportMsg(kind, text) {
    const el = byId("set-reports-msg");
    if (el) { el.textContent = text; el.className = `settings-msg ${kind}`; }
  }

  // When the last report went out, and why the newest one did not (also a scheduled one that nobody watched).
  function renderReportLast(rep) {
    const el = byId("set-reports-last");
    if (!el) return;
    const why = rep.lastError ? serverText(rep.lastErrorKey, rep.lastError, rep.lastErrorParams) : "";
    const when = rep.lastSentAt ? `${t("ui.reportLastSent", "Last sent")}: ${window.Z9I18n?.formatDateTime?.(rep.lastSentAt) || rep.lastSentAt}` : "";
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
        "set-rep-to": rep.to,
      });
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
      renderReportLast(rep);
    } catch {} // Save says that nothing is loaded; the next visit to Settings asks again
  }

  const saveReports = () => {
    if (!reportsLoaded) { loadReportSettings(); throw notLoaded(); }
    return sendCard("settings-reports-card", () => askServer("/api/reports/settings", {
      enabled: Boolean(byId("set-rep-enabled")?.checked),
      mode: byId("set-rep-mode")?.value || "executive",
      format: byId("set-rep-format")?.value || "pdf",
      scheduleHours: Number(byId("set-rep-sched")?.value || 0),
      to: byId("set-rep-to")?.value || "",
    }));
  };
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
  byId("btn-rep-mail")?.addEventListener("click", () => window.Z9SettingsCards.open("settings-mail-card", "email"));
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
  window.addEventListener("z9:signed-in", loadReportSettings);
  window.addEventListener("z9:mail-account", loadReportSettings);
  window.addEventListener("z9:tab", (e) => { if (e.detail === "settings") loadReportSettings(); });
})();
