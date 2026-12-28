/* Z9 Control Center — Report library & schedules: opens any report now, or e-mails a set of them on a schedule. Part of the card
 * "Automated Reports & Email" in Settings. */
(() => {
  "use strict";

  const { t, esc, trMsg, rmmHeaders, fetchJson, postJson, errorFrom, saveFile, openWindow, keepCard, drawCard, press, askDelete } = window.LanMapCore;

  // A schedule's UTC run hour as a clock time in the user's own zone (Settings > My preferences), e.g. "09:00".
  function utcHourLocal(h) {
    const n = new Date();
    const d = new Date(Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate(), Number(h) || 0, 0, 0));
    return window.LanMapI18n?.formatTime ? window.LanMapI18n.formatTime(d, { second: undefined }) : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }
  const reportGroups = () => [
        [t("v69RptGrpNetwork", "Network (whole network)"), [
          ["network_executive", t("v69RptNetExec", "Network Executive Summary (PDF)")],
          ["network_full", t("v69RptNetFull", "Full Network Report (PDF)")],
          ["network_inventory", t("v69RptNetInv", "Device Inventory (PDF)")],
          ["network_changes", t("v69RptNetChg", "Changes & Drift (PDF)")],
          ["exec_report", t("v69RptExecHtml", "Executive Network Health Report (HTML)")],
          ["assets_csv", t("v43RepAssetsCsv", "Asset Register (CSV)")],
          ["compliance_pack", t("v44CompPackBtn", "Compliance & MSP Audit Pack (ZIP)")],
        ]],
        [t("v69RptGrpRmm", "RMM endpoints (per customer)"), [
          ["patch_summary", t("p17RptPatch", "Patch Summary (Missing / Needed / Critical)")],
          ["disk_smart_health", t("p17RptDisk", "Disk Space, S.M.A.R.T. & Hardware Health")],
          ["security_encryption", t("p17RptSec", "Security & Encryption Posture")],
          ["software_eol", t("p17RptSw", "Software Inventory & OS EOL")],
          ["customer_exec_summary", t("p17RptExec", "Per-Customer Monthly MSP Executive Summary")],
          ["rmm_audit_activity", t("p17RptAudit", "RMM Audit & Remote Access Activity")],
          ["terminal_usage", t("v68RptTerminal", "Web Terminal Usage (last 30 days, with AI summaries)")],
        ]],
        [t("v69RptGrpOpen", "Open in the browser only (not for e-mail)"), [
          ["health_report", t("healthReportBtn", "Health Report")],
          ["binder", t("v43RepBinder", "Runbook Binder (PDF)")],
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
    const customerSelect = (id) => `<select id="${id}" class="btn sm" aria-label="${esc(t("v75Customer", "Customer"))}"><option value="">${esc(t("v56MspAllCusts", "All Customers"))}</option>${customers.map((c) => `<option value="${esc(c.id)}">${esc(c.name || c.id)}</option>`).join("")}</select>`;
    drawCard(box, `
        <div style="font-size:12.5px;font-weight:700">${esc(t("v69RptLibTitle", "Report library & schedules"))}</div>
        <p class="hint" style="margin:0;font-size:11.5px">${esc(t("v69RptLibHint", "Open any report now, or e-mail a set of reports on a schedule using the mail settings above. RMM reports can be limited to one customer; network reports always cover the whole network."))}</p>
        <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
          <select id="p17-rpt-type" class="btn sm" style="max-width:100%">
            ${groups.map(([g, items]) => `<optgroup label="${esc(g)}">${items.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("")}</optgroup>`).join("")}
          </select>
        ${customerSelect("p17-rpt-cust")}
          <button type="button" class="btn primary sm" id="p17-rpt-run-html">${esc(t("p17RptOpenHtml", "Preview / Print PDF"))}</button>
          <button type="button" class="btn sm" id="p17-rpt-run-csv">${esc(t("p17RptCsv", "Export CSV"))}</button>
        </div>
        <div id="p17-rpt-msg" class="hint" style="margin:0;font-size:11.5px"></div>
        <details id="p17-rpt-new" ${fresh !== true && box.querySelector("#p17-rpt-new")?.open ? "open" : ""}>
          <summary style="cursor:pointer;font-size:12px">${esc(t("v69RptNewSched", "New e-mail schedule"))}</summary>
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px">
            <input id="p17-rpt-name" placeholder="${esc(t("p17RptSchedName", "Schedule name (e.g. Weekly Patch Digest)"))}">
            <div id="p17-rpt-types" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:2px 10px;font-size:11.5px">
              ${groups.filter(([, items]) => !openOnly(items[0][0])).map(([g, items]) => `<div style="grid-column:1/-1;font-weight:600;margin-top:4px">${esc(g)}</div>` + items.map(([v, l]) => `<label class="check-row" style="margin:0"><input type="checkbox" id="p17-rpt-t-${v}" value="${v}"> ${esc(l)}</label>`).join("")).join("")}
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
              <select id="p17-rpt-freq" class="btn sm">
                <option value="daily">${esc(t("v69FreqDaily", "Every day"))}</option>
                <option value="weekly" selected>${esc(t("v69FreqWeekly", "Every week (from Monday)"))}</option>
                <option value="monthly">${esc(t("v69FreqMonthly", "Every month (from the 1st)"))}</option>
              </select>
              <label class="hint" style="margin:0" for="p17-rpt-hour">${esc(t("v69RunHour", "at (UTC hour)"))}</label>
              <input id="p17-rpt-hour" type="number" min="0" max="23" value="7" style="width:66px">
              <span class="hint" id="p17-rpt-hour-local" style="margin:0"></span>
              ${customerSelect("p17-rpt-scust")}
            </div>
            <input id="p17-rpt-to" placeholder="${esc(t("v69RptTo", "Recipients (optional, comma-separated; default: the recipients above)"))}">
            <button type="button" class="btn sm primary" id="p17-rpt-save-sched" style="align-self:flex-start">${esc(t("p17RptAddSched", "Add Schedule"))}</button>
          </div>
        </details>
        <div id="p17-rpt-sched-list" class="hint" style="margin:0"></div>`, fresh);

    const $ = (id) => box.querySelector(`#p17-rpt-${id}`);
    const say = (text, bad) => { $("msg").textContent = text ? (bad ? "❌ " : "") + text : ""; };
    const work = (el, fn) => press(el, async (ev) => { say(""); try { await fn(ev); } catch (e) { say(trMsg(e.message), true); } });

    const fitType = () => {
      const rt = $("type").value;
      $("cust").disabled = isNet(rt) || openOnly(rt);
      $("run-csv").disabled = (isNet(rt) && rt !== "assets_csv") || openOnly(rt);
    };
    $("type").addEventListener("change", fitType);
    fitType();
    const showLocalHour = () => { $("hour-local").textContent = `= ${utcHourLocal($("hour").value)} ${t("v74YourTime", "your time")}`; };
    $("hour").addEventListener("input", showLocalHour);
    showLocalHour();

    async function loadSchedules() {
      const el = $("sched-list");
      let rows;
      try { rows = (await fetchJson("/api/v57/reports/schedules", { headers: rmmHeaders() })).schedules || []; } catch (e) {
        el.textContent = `⚠️ ${trMsg(e.message)}`;
        return;
      }
        const freqLbl = { daily: t("v69FreqDaily", "Every day"), weekly: t("v69FreqWeekly", "Every week (from Monday)"), monthly: t("v69FreqMonthly", "Every month (from the 1st)") };
      const customerName = (id) => customers.find((c) => c.id === id)?.name || id;
      el.innerHTML = rows.map((s) => `<div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;padding:6px 0;border-bottom:1px solid var(--border);font-size:11.5px">
              <span style="min-width:0"><b>${esc(s.name)}</b> · ${esc(freqLbl[s.frequency] || s.frequency)}, ${esc(String(s.run_hour))}:00 UTC (${esc(utcHourLocal(s.run_hour))} ${esc(t("v74YourTime", "your time"))})${s.customer_id ? ` · ${esc(customerName(s.customer_id))}` : ""}${(s.recipients || []).length ? ` · ${esc(s.recipients.join(", "))}` : ""}
                <br><span style="opacity:.8">${esc((s.report_types || []).map((x) => labelOf[x] || x).join(", "))}</span>
                ${s.last_run ? `<br><span class="v24-pill ${s.last_status === "sent" ? "ok" : "err"}" style="font-size:10px">${esc(s.last_status === "sent" ? t("v69LastSent", "Last sent") : t("v69LastFailed", "Last attempt failed"))} ${esc((window.LanMapI18n?.formatTs?.(s.last_run) ?? String(s.last_run).replace("T", " ").slice(0, 16)))}</span>${s.last_error ? ` <span style="opacity:.8">${esc(s.last_error)}</span>` : ""}` : ""}
              </span>
              <span style="display:flex;gap:4px;flex-shrink:0">
                <button type="button" class="btn xs" data-run-sched="${esc(s.id)}">${esc(t("v69SendNow", "Send now"))}</button>
                <button type="button" class="btn xs" data-del-sched="${esc(s.id)}" title="${esc(t("v56RmmDelete", "Delete"))}" aria-label="${esc(t("v56RmmDelete", "Delete"))}">✕</button>
              </span></div>`).join("") || esc(t("p17NoScheds", "No report schedules configured yet."));
      el.querySelectorAll("[data-del-sched]").forEach((b) => work(b, async () => {
        if (!(await askDelete(rows.find((s) => s.id === b.dataset.delSched)?.name || ""))) return;
        await postJson("/api/v57/reports/schedules/delete", { id: b.dataset.delSched });
        await loadSchedules();
      }));
      el.querySelectorAll("[data-run-sched]").forEach((b) => work(b, async () => {
        say(t("v69Sending", "Sending…"));
        try {
          await postJson("/api/v57/reports/schedules/run", { id: b.dataset.runSched });
          say(`✓ ${t("v69SentOk", "Sent.")}`);
        } finally { await loadSchedules(); }
      }));
    }
    loadSchedules();

    const openReport = async (format) => {
      const rt = $("type").value;
      if (rt === "health_report") { document.getElementById("btn-health-report")?.click(); return; }
      if (rt === "binder") { window.LanMapFeatures.open("export", () => window.LanMapBinder.open()); return; }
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
        const r = await fetch("/api/v57/reports/generate", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ report_type: rt, format, customer_id: $("cust").value }) });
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
      if (!types.length) throw new Error(t("v69PickReport", "Pick at least one report."));
      await postJson("/api/v57/reports/schedules/save", {
        name: $("name").value.trim() || t("v69DefSchedName", "Scheduled reports"), report_types: types, frequency: $("freq").value,
        run_hour: Number($("hour").value || 7), customer_id: $("scust").value, recipients: $("to").value, enabled: true,
      });
      mountReportLibrary(true);
      document.getElementById("p17-rpt-msg").textContent = `✓ ${t("v69SchedSaved", "Schedule saved. The first e-mail goes out in the next period; use Send now to try it.")}`;
    });
  }

  keepCard(async () => {
    try { customers = (await fetchJson("/api/v56/rmm-agent/customers", { headers: rmmHeaders() })).customers || []; } catch (_) {}  // without the right to see them: all customers
    mountReportLibrary();
  });
})();
