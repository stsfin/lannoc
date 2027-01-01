/* Z9 Control Center — Report library & schedules: opens any report now, or e-mails a set of them on a schedule. Part of the card
 * "Automated Reports & Email" in Settings. */
(() => {
  "use strict";

  const { t, esc, trMsg, rmmHeaders, fetchJson, postJson, errorFrom, saveFile, openWindow, keepCard, drawCard, press, askDelete } = window.Z9Core;

  // A schedule's UTC run hour as a clock time in the user's own zone (Settings > My preferences), e.g. "09:00".
  function utcHourLocal(h) {
    const n = new Date();
    const d = new Date(Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate(), Number(h) || 0, 0, 0));
    return window.Z9I18n?.formatTime ? window.Z9I18n.formatTime(d, { second: undefined }) : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }
  const reportGroups = () => [
        [t("reportGrpNetwork", "Network (whole network)"), [
          ["network_executive", t("reportNetExec", "Network Executive Summary (PDF)")],
          ["network_full", t("reportNetFull", "Full Network Report (PDF)")],
          ["network_inventory", t("reportNetInv", "Device Inventory (PDF)")],
          ["network_changes", t("reportNetChg", "Changes & Drift (PDF)")],
          ["exec_report", t("reportExecHtml", "Executive Network Health Report (HTML)")],
          ["assets_csv", t("reportRepAssetsCsv", "Asset Register (CSV)")],
          ["compliance_pack", t("reportCompPackBtn", "Compliance & MSP Audit Pack (ZIP)")],
        ]],
        [t("reportGrpRmm", "RMM endpoints (per customer)"), [
          ["patch_summary", t("reportPatch", "Patch Summary (Missing / Needed / Critical)")],
          ["disk_smart_health", t("reportDisk", "Disk Space, S.M.A.R.T. & Hardware Health")],
          ["security_encryption", t("reportSec", "Security & Encryption Posture")],
          ["software_eol", t("reportSw", "Software Inventory & OS EOL")],
          ["customer_exec_summary", t("reportExec", "Per-Customer Monthly MSP Executive Summary")],
          ["rmm_audit_activity", t("reportAudit", "RMM Audit & Remote Access Activity")],
          ["terminal_usage", t("reportTerminal", "Web Terminal Usage (last 30 days, with AI summaries)")],
        ]],
        [t("mobTabTickets", "Tickets"), [["ticket_desk", t("tktRptTitle", "Ticket report")]]],
        [t("reportGrpOpen", "Open in the browser only (not for e-mail)"), [
          ["health_report", t("healthReportBtn", "Health Report")],
          ["binder", t("reportRepBinder", "Runbook Binder (PDF)")],
        ]],
  ];
  const openOnly = (rt) => rt === "health_report" || rt === "binder";
  const isNet = (rt) => rt.startsWith("network_") || ["exec_report", "assets_csv", "compliance_pack"].includes(rt);
  const NET_FILES = {
    network_executive: "/api/reports/download?format=pdf&mode=executive", network_full: "/api/reports/download?format=pdf&mode=full",
    network_inventory: "/api/reports/download?format=pdf&mode=inventory", network_changes: "/api/reports/download?format=pdf&mode=changes",
    exec_report: "/api/v40/exec-report", assets_csv: "/api/v40/assets.csv", compliance_pack: "/api/v44/compliance-pack",
  };

  let customers = [];

  function mountReportLibrary(fresh) {
    const repCard = document.getElementById("settings-reports-card");
    if (!repCard) return;
    let box = document.getElementById("p17-reports-center");
    if (!box) {
      box = document.createElement("div");
      box.id = "p17-reports-center";
      box.style.cssText = "margin-top:12px;padding-top:10px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:8px";
      repCard.insertBefore(box, repCard.querySelector("#set-reports-msg"));
    }
    const groups = reportGroups();
    const labelOf = Object.fromEntries(groups.flatMap(([, items]) => items));
    const customerSelect = (id) => `<select id="${id}" class="btn sm" aria-label="${esc(t("commonCustomer", "Customer"))}"><option value="">${esc(t("commonMspAllCusts", "All Customers"))}</option>${customers.map((c) => `<option value="${esc(c.id)}">${esc(c.name || c.id)}</option>`).join("")}</select>`;
    drawCard(box, `
        <div style="font-size:12.5px;font-weight:700">${esc(t("reportLibTitle", "Report library & schedules"))}</div>
        <p class="hint" style="margin:0;font-size:11.5px">${esc(t("reportLibHint", "Open any report now, or e-mail a set of reports on a schedule. RMM reports can be limited to one customer; network reports always cover the whole network."))}</p>
        <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
          <select id="p17-rpt-type" class="btn sm" style="max-width:100%">
            ${groups.map(([g, items]) => `<optgroup label="${esc(g)}">${items.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("")}</optgroup>`).join("")}
          </select>
        ${customerSelect("p17-rpt-cust")}
          <select id="p17-rpt-days" class="btn sm" aria-label="${esc(t("tktDashPeriod", "Period"))}" hidden>${[7, 30, 90].map((n) => `<option value="${n}" ${n === 30 ? "selected" : ""}>${esc(t("ipamDays", "{n} days", { n }))}</option>`).join("")}</select>
          <button type="button" class="btn primary sm" id="p17-rpt-run-html">${esc(t("reportOpenHtml", "Preview / Print PDF"))}</button>
          <button type="button" class="btn sm" id="p17-rpt-run-csv">${esc(t("reportCsv", "Export CSV"))}</button>
        </div>
        <div id="p17-rpt-msg" class="hint" style="margin:0;font-size:11.5px"></div>
        <details id="p17-rpt-new" ${fresh !== true && box.querySelector("#p17-rpt-new")?.open ? "open" : ""}>
          <summary style="cursor:pointer;font-size:12px">${esc(t("helpRptNewSched", "New e-mail schedule"))}</summary>
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px">
            <input id="p17-rpt-name" placeholder="${esc(t("reportSchedName", "Schedule name (e.g. Weekly Patch Digest)"))}">
            <div id="p17-rpt-types" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:2px 10px;font-size:11.5px">
              ${groups.filter(([, items]) => !openOnly(items[0][0])).map(([g, items]) => `<div style="grid-column:1/-1;font-weight:600;margin-top:4px">${esc(g)}</div>` + items.map(([v, l]) => `<label class="check-row" style="margin:0"><input type="checkbox" id="p17-rpt-t-${v}" value="${v}"> ${esc(l)}</label>`).join("")).join("")}
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
              <select id="p17-rpt-freq" class="btn sm">
                <option value="daily">${esc(t("reportFreqDaily", "Every day"))}</option>
                <option value="weekly" selected>${esc(t("reportFreqWeekly", "Every week (from Monday)"))}</option>
                <option value="monthly">${esc(t("reportFreqMonthly", "Every month (from the 1st)"))}</option>
              </select>
              <label class="hint" style="margin:0" for="p17-rpt-hour">${esc(t("reportRunHour", "at (UTC hour)"))}</label>
              <input id="p17-rpt-hour" type="number" min="0" max="23" value="7" style="width:66px">
              <span class="hint" id="p17-rpt-hour-local" style="margin:0"></span>
              ${customerSelect("p17-rpt-scust")}
            </div>
            <input id="p17-rpt-to" placeholder="${esc(t("reportTo", "Recipients (optional, comma-separated; default: the recipients above)"))}">
            <button type="button" class="btn sm primary" id="p17-rpt-save-sched" style="align-self:flex-start">${esc(t("reportAddSched", "Add Schedule"))}</button>
          </div>
        </details>
        <div id="p17-rpt-sched-list" class="hint" style="margin:0"></div>`, fresh);

    const $ = (id) => box.querySelector(`#p17-rpt-${id}`);
    const say = (text, bad) => { $("msg").textContent = text ? (bad ? "❌ " : "") + text : ""; };
    const work = (el, fn) => press(el, async (ev) => { say(""); try { await fn(ev); } catch (e) { say(trMsg(e.message), true); } });

    const fitType = () => {
      const rt = $("type").value;
      $("days").hidden = rt !== "ticket_desk";
      $("cust").disabled = isNet(rt) || openOnly(rt);
      $("run-csv").disabled = (isNet(rt) && rt !== "assets_csv") || openOnly(rt);
    };
    $("type").addEventListener("change", fitType);
    fitType();
    const showLocalHour = () => { $("hour-local").textContent = `= ${utcHourLocal($("hour").value)} ${t("reportYourTime", "your time")}`; };
    $("hour").addEventListener("input", showLocalHour);
    showLocalHour();

    async function loadSchedules() {
      const el = $("sched-list");
      let rows;
      try { rows = (await fetchJson("/api/v57/reports/schedules", { headers: rmmHeaders() })).schedules || []; } catch (e) {
        el.textContent = `⚠️ ${trMsg(e.message)}`;
        return;
      }
        const freqLbl = { daily: t("reportFreqDaily", "Every day"), weekly: t("reportFreqWeekly", "Every week (from Monday)"), monthly: t("reportFreqMonthly", "Every month (from the 1st)") };
      const customerName = (id) => customers.find((c) => c.id === id)?.name || id;
      el.innerHTML = rows.map((s) => `<div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;padding:6px 0;border-bottom:1px solid var(--border);font-size:11.5px">
              <span style="min-width:0"><b>${esc(s.name)}</b> · ${esc(freqLbl[s.frequency] || s.frequency)}, ${esc(String(s.run_hour))}:00 UTC (${esc(utcHourLocal(s.run_hour))} ${esc(t("reportYourTime", "your time"))})${s.customer_id ? ` · ${esc(customerName(s.customer_id))}` : ""}${(s.recipients || []).length ? ` · ${esc(s.recipients.join(", "))}` : ""}
                <br><span style="opacity:.8">${esc((s.report_types || []).map((x) => labelOf[x] || x).join(", "))}</span>
                ${s.last_run ? `<br><span class="v24-pill ${s.last_status === "sent" ? "ok" : "err"}" style="font-size:10px">${esc(s.last_status === "sent" ? t("reportLastSent", "Last sent") : t("reportLastFailed", "Last attempt failed"))} ${esc((window.Z9I18n?.formatTs?.(s.last_run) ?? String(s.last_run).replace("T", " ").slice(0, 16)))}</span>${s.last_error ? ` <span style="opacity:.8">${esc(s.last_error)}</span>` : ""}` : ""}
              </span>
              <span style="display:flex;gap:4px;flex-shrink:0">
                <button type="button" class="btn xs" data-run-sched="${esc(s.id)}">${esc(t("reportSendNow", "Send now"))}</button>
                <button type="button" class="btn xs" data-del-sched="${esc(s.id)}" title="${esc(t("commonRmmDelete", "Delete"))}" aria-label="${esc(t("commonRmmDelete", "Delete"))}">✕</button>
              </span></div>`).join("") || esc(t("reportNoScheds", "No report schedules configured yet."));
      el.querySelectorAll("[data-del-sched]").forEach((b) => work(b, async () => {
        if (!(await askDelete(rows.find((s) => s.id === b.dataset.delSched)?.name || ""))) return;
        await postJson("/api/v57/reports/schedules/delete", { id: b.dataset.delSched });
        await loadSchedules();
      }));
      el.querySelectorAll("[data-run-sched]").forEach((b) => work(b, async () => {
        say(t("reportSending", "Sending…"));
        try {
          await postJson("/api/v57/reports/schedules/run", { id: b.dataset.runSched });
          say(`✓ ${t("reportSentOk", "Sent.")}`);
        } finally { await loadSchedules(); }
      }));
    }
    loadSchedules();

    const openReport = async (format) => {
      const rt = $("type").value;
      if (rt === "health_report") { document.getElementById("btn-health-report")?.click(); return; }
      if (rt === "binder") { window.Z9Features.open("export", () => window.Z9Binder.open()); return; }
      if (isNet(rt)) {
        const a = Object.assign(document.createElement("a"), { href: NET_FILES[rt], target: "_blank", rel: "noopener" });
        document.body.appendChild(a);
        a.click();  // a link of the page carries the sign-in along
        a.remove();
        return;
      }
      const w = format === "html" ? openWindow() : null;
      if (format === "html" && !w) return;
      try {
        const r = await fetch("/api/v57/reports/generate", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ report_type: rt, format, customer_id: $("cust").value, days: $("days").value, lang: window.Z9I18n.getLang() }) });
        if (!r.ok) throw errorFrom(await r.json().catch(() => ({})), r.status);
        if (!w) { saveFile(`z9-${rt}.csv`, await r.blob()); return; }
        w.document.write(await r.text());
        w.document.close();
      } catch (e) {
        w?.close();
        throw e;
      }
    };
    work($("run-html"), () => openReport("html"));
    work($("run-csv"), () => openReport("csv"));
    work($("save-sched"), async () => {
      const types = [...box.querySelectorAll("#p17-rpt-types input:checked")].map((c) => c.value);
      if (!types.length) throw new Error(t("reportPickReport", "Pick at least one report."));
      await postJson("/api/v57/reports/schedules/save", {
        name: $("name").value.trim() || t("reportDefSchedName", "Scheduled reports"), report_types: types, frequency: $("freq").value,
        run_hour: Number($("hour").value || 7), customer_id: $("scust").value, recipients: $("to").value, enabled: true,
      });
      mountReportLibrary(true);
      document.getElementById("p17-rpt-msg").textContent = `✓ ${t("reportSchedSaved", "Schedule saved. The first e-mail goes out in the next period; use Send now to try it.")}`;
    });
  }

  keepCard(async () => {
    try { customers = (await fetchJson("/api/v56/rmm-agent/customers", { headers: rmmHeaders() })).customers || []; } catch (_) {}  // without the right to see them: all customers
    mountReportLibrary();
  });
})();
