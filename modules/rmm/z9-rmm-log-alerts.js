/* Z9 Control Center — The tab with alerts for lines in log files and Windows events. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.Z9Core;
  const { S, deleteWithQuestion, renderRmmTabView, rmmHeaders } = window.Z9RmmStore;

  function logAlertsHtml() {
    const { agents } = S;
    const lgCards = S.logAlerts.length
      ? S.logAlerts.map((r) => `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;font-size:12px">
          <div style="flex:1;min-width:220px">
            <span class="v24-pill ${r.severity === "critical" ? "err" : (r.severity === "warn" ? "warn" : "ok")}" style="font-size:10px;margin-inline-end:6px">${esc(r.severity === "critical" ? t("logAlertSevCrit", "Critical") : r.severity === "warn" ? t("logAlertSevWarn", "Warning") : t("logAlertSevInfo", "Info"))}</span>
            <strong>${esc(r.name)}</strong> · <span class="badge" style="font-size:10px">${esc({ windows_event: "Windows Event Viewer", syslog: "Linux Syslog / Journald" }[r.source_type] || t("logAlertAlrtCustomFile", "Custom Log File Path"))}</span>
            <div class="hint" style="margin:3px 0 0;font-size:11px;font-family:monospace">
              ${r.log_path ? `${esc(r.log_path)} · ` : ""}${r.log_name ? `Log:${esc(r.log_name)} · ` : ""}${r.event_id ? `ID:${esc(r.event_id)} · ` : ""}${r.pattern ? `/${esc(r.pattern)}/` : ""} · ${esc(t("logAlertCooldown", "cooldown {n} min").replace("{n}", Number(r.cooldown_min || 15)))}
            </div>
            ${r.too_slow ? `<div class="hint" style="margin:3px 0 0;font-size:11px;color:var(--warn,#f59e0b)">${esc(t("epErrRegexSlow", "This search text could take for ever on some lines, so it is not used. Leave out repeats inside repeats, such as (a+)+."))}</div>` : ""}
            ${r.source_type === "custom_file" ? `<div class="hint" style="margin:3px 0 0;font-size:11px">${esc(t("logAlertFileAuto", "Scanned automatically every {n} min on matching endpoints.").replace("{n}", Math.max(5, Number(r.cooldown_min || 15))))}${r.last_scan_at ? ` ${esc(t("logAlertLastScan", "Last scan: {when}, {n} endpoint(s).").replace("{when}", window.Z9I18n?.formatTs?.(r.last_scan_at) || r.last_scan_at).replace("{n}", Number(r.last_scan_sent || 0)))}` : ""}</div>` : ""}
          </div>
          <div style="display:flex;gap:6px;align-items:center">
            ${r.source_type === "custom_file" && agents.length ? `<button type="button" class="btn xs primary" data-lg-scan="${esc(r.id)}" title="${esc(t("logAlertScanAllTip", "Scan this file now on every endpoint the rule applies to"))}">${ico("search", 11)} ${esc(t("logAlertAlrtScanBtn", "Run Scan"))}</button>` : ""}
            <button type="button" class="btn xs" data-lg-del="${esc(r.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("commonRmmDelete", "Delete"))}</button>
          </div>
        </div>`).join("")
      : `<div class="hint" style="padding:10px;border:1px dashed var(--border);border-radius:8px">${esc(t("logAlertAlrtEmpty", "No custom log alert rules yet. Match Windows Event Viewer IDs, Linux Syslog/Journald patterns, or custom log files below."))}</div>`;
    return `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:14px;align-items:start">
        <div class="settings-card" style="margin:0;gap:10px">
          <h3 style="margin:0;display:inline-flex;align-items:center">${ico("fileText", 15)} ${esc(t("logAlertAlrtCreateTitle", "Create Custom Log / Event Alert Rule"))}</h3>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px">
            <input id="v56-lg-name" type="text" placeholder="${esc(t("logAlertAlrtNamePh", "Rule name (e.g. Disk Fail / Nginx 502)"))}" />
            <select id="v56-lg-src">
              <option value="windows_event">Windows Event Viewer</option>
              <option value="syslog">Linux Syslog / Journald</option>
              <option value="custom_file">${esc(t("logAlertAlrtCustomFile", "Custom Log File Path"))}</option>
            </select>
            <select id="v56-lg-sev">
              <option value="warn">${esc(t("logAlertSevWarn", "Warning"))}</option>
              <option value="critical">${esc(t("logAlertSevCrit", "Critical"))}</option>
              <option value="info">${esc(t("logAlertSevInfo", "Info"))}</option>
            </select>
            <input id="v56-lg-cd" type="number" value="15" min="1" max="1440" placeholder="${esc(t("rmmCooldownPh", "Pause between alerts (min)"))}" title="${esc(t("rmmCooldownPh", "Pause between alerts (min)"))}" />
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px">
            <input id="v56-lg-log" type="text" placeholder="${esc(t("logAlertAlrtLogPh", "Event Log (System / Application)"))}" />
            <input id="v56-lg-eid" type="text" placeholder="${esc(t("logAlertAlrtEidPh", "Event ID (optional, e.g. 7034)"))}" style="font-family:monospace" />
            <input id="v56-lg-path" type="text" placeholder="${esc(t("logAlertAlrtPathPh", "Custom file (e.g. /var/log/nginx/error.log)"))}" style="font-family:monospace;display:none" />
          </div>
          <input id="v56-lg-pat" type="text" placeholder="${esc(t("logAlertAlrtPatPh", "Regex or text pattern to match (e.g. OutOfMemory|502 Bad Gateway)"))}" style="font-family:monospace;font-size:11.5px" />
          <button type="button" class="btn xs primary" id="v56-lg-save">${ico("save", 12)} ${esc(t("logAlertAlrtSaveBtn", "Save Log Alert Rule"))}</button>
        </div>
        <div class="settings-card" style="margin:0;gap:8px">
          <h3 style="margin:0;display:inline-flex;align-items:center">${ico("shield", 15)} ${esc(t("logAlertAlrtListTitle", "Active Log Alert Rules"))}</h3>
          <div style="display:flex;flex-direction:column;gap:6px">${lgCards}</div>
        </div>
      </div>
    `;
  }

  function wireLogAlerts(view) {
    view.querySelector("#v56-lg-src")?.addEventListener("change", (ev) => {
      const isFile = ev.target.value === "custom_file";
      const pEl = view.querySelector("#v56-lg-path");
      const lEl = view.querySelector("#v56-lg-log");
      const eEl = view.querySelector("#v56-lg-eid");
      if (pEl) pEl.style.display = isFile ? "block" : "none";
      if (lEl) lEl.style.display = isFile ? "none" : "block";
      if (eEl) eEl.style.display = isFile ? "none" : "block";
    });
    view.querySelector("#v56-lg-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v56/rmm-agent/log-alerts/save", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({
            name: view.querySelector("#v56-lg-name")?.value || "",
            source_type: view.querySelector("#v56-lg-src")?.value || "windows_event",
            severity: view.querySelector("#v56-lg-sev")?.value || "warn",
            cooldown_min: Number(view.querySelector("#v56-lg-cd")?.value || 15),
            log_name: view.querySelector("#v56-lg-log")?.value || "",
            event_id: view.querySelector("#v56-lg-eid")?.value || "",
            log_path: view.querySelector("#v56-lg-path")?.value || "",
            pattern: view.querySelector("#v56-lg-pat")?.value || "",
            enabled: true,
          }),
        });
        toast(t("logAlertAlrtSavedToast", "Log alert rule saved."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelectorAll("[data-lg-del]").forEach((b) => {
      b.addEventListener("click", async () => {
        deleteWithQuestion("log-alerts", S.logAlerts, b.getAttribute("data-lg-del"), "rmmGrpDelQ", "Delete {name}?");
      });
    });
    view.querySelectorAll("[data-lg-scan]").forEach((b) => {
      b.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v56/rmm-agent/log-alerts/scan", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ rule_id: b.getAttribute("data-lg-scan") }) });
          toast(t("logAlertScanSent", "Log scan sent to {n} endpoint(s).").replace("{n}", r.sent ?? 0));
          renderRmmTabView(false);
        } catch (e) { toast(e.message, "err"); }
      });
    });
  }

  window.Z9RmmLogAlerts = { logAlertsHtml, wireLogAlerts };
})();
