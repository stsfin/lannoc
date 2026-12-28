/* Z9 Control Center — The newest log entries on an endpoint's page: Windows Event Viewer or journalctl, with an explanation by the local AI. */
(() => {
  "use strict";

  const { t, esc, trMsg, rmmHeaders, fetchJson, postJson, serverText, press } = window.Z9Core;

  const fmtLogLevel = (raw) => {
    const k = String(raw || "").trim().toLowerCase();
    if (k === "error" || k === "err") return t("logTailLvlError", "Error");
    if (k === "critical" || k === "crit" || k === "fatal" || k === "alert" || k === "emerg") return t("logTailLvlCritical", "Critical");
    if (k === "warning" || k === "warn") return t("logTailLvlWarning", "Warning");
    if (k === "information" || k === "info" || k === "notice") return t("logTailLvlInfo", "Information");
    if (k === "verbose" || k === "debug") return t("logTailLvlDebug", "Debug");
    return String(raw || "");
  };

  function mount(container, agent) {
    if (!container || !agent) return;
    const { isWindows, run, statusLine, can } = window.Z9EpTools;
    const isWin = isWindows(agent.os);
    const mayRead = !!agent.capabilities?.remote_exec && can("rmm_scripting");
    container.innerHTML = `
      <div class="ep-sec" style="margin-top:10px">
        <div class="ep-sec-h" style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
          <span>${esc(t("logTailTitle", "Live Event Viewer & journalctl Log Tailer"))}</span>
          ${isWin
            ? `<select id="v2511-chan" style="font-size:11.5px"><option value="System">${esc(t("logTailChSystem", "System"))}</option><option value="Application">${esc(t("logTailChApp", "Application"))}</option><option value="Security">${esc(t("logTailChSecurity", "Security"))}</option></select>`
            : `<input id="v2511-unit" type="text" placeholder="${esc(t("logTailSystemdUnitPh", "systemd unit (optional)"))}" style="font-size:11.5px;width:155px" />`}
          <select id="v2511-lvl" style="font-size:11.5px">
            <option value="all">${esc(t("logTailLvlAll", "All Levels"))}</option>
            <option value="warning">${esc(t("logTailLvlWarn", "Warning+"))}</option>
            <option value="error">${esc(t("logTailLvlErr", "Errors Only"))}</option>
          </select>
          <button type="button" class="btn xs primary" id="v2511-tail" ${mayRead ? "" : "disabled"}>${esc(t("logTailBtn", "Fetch Live Logs"))}</button>
          <button type="button" class="btn xs" id="v2511-refresh">${esc(t("logTailRefreshBtn", "Reload"))}</button>
        </div>
        ${statusLine("v2511-line")}
        <div id="v2511-ai-out" style="display:none;margin:6px 0;padding:8px 10px;border-radius:8px;border:1px solid var(--accent,#38bdf8);background:var(--panel2);font-size:12px;white-space:pre-wrap"></div>
        <div id="v2511-rows" style="max-height:300px;overflow:auto;font-size:11.5px"></div>
      </div>`;
    let asked = false; // fetched on this page, so an empty list means there was nothing to show
    const loadSnap = async () => {
      const rowsEl = container.querySelector("#v2511-rows");
      let entries;
      try {
        entries = (await fetchJson(`/api/v56/rmm-agent/ops/logs?agent_id=${encodeURIComponent(agent.agent_id)}`, { headers: rmmHeaders() })).snapshot?.entries || [];
      } catch (e) { rowsEl.innerHTML = `<div class="hint" style="margin:6px 0;color:var(--danger,#ef4444)">⚠️ ${esc(trMsg(e.message))}</div>`; return; }
      if (!entries.length) {
        rowsEl.innerHTML = `<div class="hint" style="margin:6px 0">${esc(asked ? t("epMergeNone", "Nothing matches.") : t("logTailNoLogs", "Click Fetch Live Logs to tail recent events from this endpoint."))}</div>`;
        return;
      }
      rowsEl.innerHTML = `<table class="v56-tbl" style="width:100%;font-size:11.5px">
        <thead><tr><th>${esc(t("wanTestColTime", "Time"))}</th><th>${esc(t("logTailColLevel", "Level"))}</th><th>${esc(t("v74AppsColSrc", "Source"))}</th><th>${esc(t("flowBlkCfgMessage", "Message"))}</th><th></th></tr></thead>
        <tbody>${entries.map((e, i) => `<tr>
          <td style="white-space:nowrap;font-family:monospace">${esc((Date.parse(e.ts) && window.Z9I18n?.formatTs?.(e.ts)) || e.ts || "")}</td>
          <td><span class="v24-pill ${/err|crit|alert|emerg/i.test(e.level) ? "err" : (/warn/i.test(e.level) ? "warn" : "ok")}" style="font-size:10px">${esc(fmtLogLevel(e.level))}</span></td>
          <td>${esc(e.source)}${e.id ? ` #${Number(e.id)}` : ""}</td>
          <td style="word-break:break-word">${esc(e.message)}</td>
          <td><button type="button" class="btn xs v2511-ai" data-i="${i}">${esc(t("logTailExplainBtn", "Explain with AI"))}</button></td>
        </tr>`).join("")}</tbody></table>`;
      rowsEl.querySelectorAll(".v2511-ai").forEach((b) => press(b, async () => {
        const out = container.querySelector("#v2511-ai-out");
        out.style.display = "";
        out.textContent = t("logTailAiThinking", "Analyzing log entry with Local AI (Ollama)…");
        try {
          const ex = await postJson("/api/v56/rmm-agent/ops/logs/explain", { entry: entries[Number(b.dataset.i)], os: agent.os });
          out.textContent = `[${ex.source === "ai" ? ex.model : t("logTailBuiltinAnalysis", "Built-in Analysis")}]\n${serverText(ex.explanation_key, ex.explanation, ex.explanation_params)}`;
        } catch (e) { out.textContent = `❌ ${trMsg(e.message)}`; }
      }));
    };
    const val = (id, other) => container.querySelector(`#v2511-${id}`)?.value || other;
    container.querySelector("#v2511-tail").addEventListener("click", async (ev) => {
      const ok = await run(agent.agent_id, "ops/logs", { channel: val("chan", "System"), unit: val("unit", ""), level: val("lvl", "all"), lines: 60 },
        { line: container.querySelector(".v2511-line"), buttons: [ev.currentTarget] });
      if (ok) { asked = true; await loadSnap(); }
    });
    press(container.querySelector("#v2511-refresh"), loadSnap);
    loadSnap();
  }

  window.Z9LogTailer = { mount };
})();
