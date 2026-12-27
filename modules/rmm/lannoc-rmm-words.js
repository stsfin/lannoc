/* Z9 Control Center — Names on the RMM page for what the server stores as plain words: states, roles, levels, services, file changes. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;

  const alertText = (al, field) => (al[`${field}_key`] ? t(al[`${field}_key`], al[field], al[`${field}_params`]) : al[field]);
  const sevLabel = (s) => ({ critical: t("v83SevCritical", "critical"), warn: t("v83SevWarn", "warning"), warning: t("v83SevWarn", "warning"), info: t("v83SevInfo", "info") }[String(s || "").toLowerCase()] || s);
  // A translated whole sentence with {0}, {1}… where HTML pieces (code, emphasis) go, so each language can
  // put them where its word order needs them. The sentence is escaped; the pieces are trusted HTML.
  const tFill = (key, fb, ...html) => esc(t(key, fb)).replace(/\{(\d)\}/g, (m, i) => (html[i] != null ? html[i] : m));

  // Names for what the server stores as plain words: operating systems and roles in filters, states, what a run does.
  const osLabel = (os) => ({ linux: "Linux", windows: "Windows", macos: "macOS", darwin: "macOS" }[os] || os);
  const roleLabel = (r) => ({ server: t("v56RoleServer", "Server"), workstation: t("v56RoleWorkstation", "Workstation") }[r] || r);
  const cmdStateLabel = (s, neverSent) => (neverSent ? t("epCmdNeverSent", "not sent: the endpoint was off for too long") : {
    completed: t("v56CmdStCompleted", "completed"), done: t("v56CmdStCompleted", "completed"), queued: t("v56CmdStQueued", "queued"), pending: t("v56CmdStQueued", "queued"),
    running: t("v56CmdStRunning", "running"), dispatched: t("v56CmdStRunning", "running"), waiting_online: t("v90RollRestart", "waiting for it to come back"),
    failed: t("v56CmdStFailed", "failed"), timed_out: t("v90RollNoResult", "No result in time"), cancelled: t("v64CmdStCancelled", "cancelled"), aborted: t("v64CmdStCancelled", "cancelled"),
  }[s] || s);
  const runTypeLabel = (r) => ({ script: t("v74UpcScript", "Script"), flow: t("v74UpcFlow", "Automation flow"), patch: t("v74UpcPatch", "OS updates"), updates: t("v74UpcPatch", "OS updates"),
    apps: t("v74UpcAppPatch", "App updates"), reboot: t("v68RebootBtn", "Restart") }[r] || r);
  const lastRunText = (s) => window.LanMapCore.serverText(s.last_run_key, s.last_run_summary || "", s.last_run_params);

  const opStageText = (stage) => stage === "running"
    ? t("v68OpRunning", "Running on the endpoint…")
    : t("v68OpWaiting", "Queued: waiting for the endpoint to pick it up…");

  // The same service under its long and short name ("nginx.service", "nginx").
  const svcKey = (name) => String(name || "").trim().toLowerCase().replace(/\.service$/, "");
  const svcStatusText = (s) => {
    const st = String(s || "").toLowerCase();
    return ({
      running: t("v2514Running", "Running"), active: t("v2514Running", "Running"), stopped: t("stoppedWord", "Stopped"), dead: t("stoppedWord", "Stopped"),
      inactive: t("stoppedWord", "Stopped"), failed: t("v87StFailed", "Failed"), exited: t("v90SvcExited", "Finished"), idle: t("v90SvcIdle", "Waits for its trigger"),
      missing: t("v90SvcMissing", "Not on this endpoint"), ready: t("v87BinReady", "Ready"), disabled: t("disabledLabel", "Disabled"),
      unknown: t("unknown", "Unknown"), "": "—",
    })[st] || st;
  };
  const svcStartupText = (s) => {
    const v = String(s || "").toLowerCase();
    return ({
      auto: t("v90SvcAuto", "Automatic"), automatic: t("v90SvcAuto", "Automatic"), enabled: t("v90SvcAuto", "Automatic"), manual: t("v47GwManual", "Manual"),
      disabled: t("disabledLabel", "Disabled"), static: t("v90SvcStatic", "Started by others"), "": "—",
    })[v] || v;
  };
  const winEvtLevel = (lvl) => ({ critical: t("v84LvlCritical", "Critical"), error: t("v84LvlError", "Error"), warning: t("v84LvlWarning", "Warning"), information: t("v84LvlInfo", "Information"),
    auditfailure: t("rmmAuditFailure", "Audit failure") })[String(lvl || "").toLowerCase()] || lvl;
  const taskTime = (ts) => (/^\d{4}-\d\d-\d\d/.test(ts || "") ? window.LanMapI18n?.formatTs?.(ts) || ts : ts || "—");

  const fimKindText = (ev) => ({ missing: t("v90FimMissing", "Deleted"), created: t("v90FimCreated", "New file") })[ev.kind] || t("v78FimStDrift", "Warning · Drift");
  const fimDiffText = (ev) => ev.diff || (ev.kind === "missing" ? t("v90SvcMissing", "Not on this endpoint") : t("v90FimNoDiff", "The content changed. What changed is not shown for this file."));

  window.LanMapRmmWords = { alertText, cmdStateLabel, fimDiffText, fimKindText, lastRunText, opStageText, osLabel, roleLabel, runTypeLabel, sevLabel, svcKey, svcStartupText, svcStatusText, tFill, taskTime, winEvtLevel };
})();
