/* Z9 Control Center — Names on the RMM page for what the server stores as plain words: states, roles, levels, services, file changes. */
(() => {
  "use strict";

  const { t, esc } = window.Z9Core;

  const alertText = (al, field) => (al[`${field}_key`] ? t(al[`${field}_key`], al[field], al[`${field}_params`]) : al[field]);
  const sevLabel = (s) => ({ critical: t("commonSevCritical", "critical"), warn: t("commonSevWarn", "warning"), warning: t("commonSevWarn", "warning"), info: t("searchAllSevInfo", "info") }[String(s || "").toLowerCase()] || s);
  // A translated whole sentence with {0}, {1}… where HTML pieces (code, emphasis) go, so each language can
  // put them where its word order needs them. The sentence is escaped; the pieces are trusted HTML.
  const tFill = (key, fb, ...html) => esc(t(key, fb)).replace(/\{(\d)\}/g, (m, i) => (html[i] != null ? html[i] : m));

  // Names for what the server stores as plain words: operating systems and roles in filters, states, what a run does.
  const osLabel = (os) => ({ linux: "Linux", windows: "Windows", macos: "macOS", darwin: "macOS" }[os] || os);
  const roleLabel = (r) => ({ server: t("rmmGrpRoleServer", "Server"), workstation: t("rmmGrpRoleWorkstation", "Workstation") }[r] || r);
  const cmdStateLabel = (s, neverSent) => (neverSent ? t("epCmdNeverSent", "not sent: the endpoint was off for too long") : {
    completed: t("commonCmdStCompleted", "completed"), done: t("commonCmdStCompleted", "completed"), queued: t("commonCmdStQueued", "queued"), pending: t("commonCmdStQueued", "queued"),
    running: t("rmmWordCmdStRunning", "running"), dispatched: t("rmmWordCmdStRunning", "running"), waiting_online: t("rmmWordRollRestart", "waiting for it to come back"),
    failed: t("rmmWordCmdStFailed", "failed"), timed_out: t("rmmWordRollNoResult", "No result in time"), cancelled: t("commonCmdStCancelled", "cancelled"), aborted: t("commonCmdStCancelled", "cancelled"),
  }[s] || s);
  const runTypeLabel = (r) => ({ script: t("epOverUpcScript", "Script"), flow: t("epOverUpcFlow", "Automation flow"), patch: t("epOverUpcPatch", "OS updates"), updates: t("epOverUpcPatch", "OS updates"),
    apps: t("epOverUpcAppPatch", "App updates"), reboot: t("commonRebootBtn", "Restart") }[r] || r);
  const lastRunText = (s) => window.Z9Core.serverText(s.last_run_key, s.last_run_summary || "", s.last_run_params);

  const opStageText = (stage) => stage === "running"
    ? t("rmmWordOpRunning", "Running on the endpoint…")
    : t("commonOpWaiting", "Queued: waiting for the endpoint to pick it up…");

  // The same service under its long and short name ("nginx.service", "nginx").
  const svcKey = (name) => String(name || "").trim().toLowerCase().replace(/\.service$/, "");
  const svcStatusText = (s) => {
    const st = String(s || "").toLowerCase();
    return ({
      running: t("commonRunning", "Running"), active: t("commonRunning", "Running"), stopped: t("stoppedWord", "Stopped"), dead: t("stoppedWord", "Stopped"),
      inactive: t("stoppedWord", "Stopped"), failed: t("commonStFailed", "Failed"), exited: t("rmmWordSvcExited", "Finished"), idle: t("rmmWordSvcIdle", "Waits for its trigger"),
      missing: t("epSecSvcMissing", "Not on this endpoint"), ready: t("dnsCtlBinReady", "Ready"), disabled: t("disabledLabel", "Disabled"),
      unknown: t("unknown", "Unknown"), "": "—",
    })[st] || st;
  };
  const svcStartupText = (s) => {
    const v = String(s || "").toLowerCase();
    return ({
      auto: t("rmmWordSvcAuto", "Automatic"), automatic: t("rmmWordSvcAuto", "Automatic"), enabled: t("rmmWordSvcAuto", "Automatic"), manual: t("guestWifiManual", "Manual"),
      disabled: t("disabledLabel", "Disabled"), static: t("rmmWordSvcStatic", "Started by others"), "": "—",
    })[v] || v;
  };
  const winEvtLevel = (lvl) => ({ critical: t("logTailLvlCritical", "Critical"), error: t("logTailLvlError", "Error"), warning: t("logTailLvlWarning", "Warning"), information: t("logTailLvlInfo", "Information"),
    auditfailure: t("rmmAuditFailure", "Audit failure") })[String(lvl || "").toLowerCase()] || lvl;
  const taskTime = (ts) => (/^\d{4}-\d\d-\d\d/.test(ts || "") ? window.Z9I18n?.formatTs?.(ts) || ts : ts || "—");

  const fimKindText = (ev) => ({ missing: t("rmmWordFimMissing", "Deleted"), created: t("rmmWordFimCreated", "New file") })[ev.kind] || t("rmmWordFimStDrift", "Warning · Drift");
  const fimDiffText = (ev) => ev.diff || (ev.kind === "missing" ? t("epSecSvcMissing", "Not on this endpoint") : t("rmmWordFimNoDiff", "The content changed. What changed is not shown for this file."));

  window.Z9RmmWords = { alertText, cmdStateLabel, fimDiffText, fimKindText, lastRunText, opStageText, osLabel, roleLabel, runTypeLabel, sevLabel, svcKey, svcStartupText, svcStatusText, tFill, taskTime, winEvtLevel };
})();
