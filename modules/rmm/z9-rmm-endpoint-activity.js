/* Z9 Control Center — Tab of an endpoint: Windows events, live log and the history of its commands. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.LanMapCore;
  const { cmdStateLabel, winEvtLevel } = window.LanMapRmmWords;
  const { S, hasRmmPerm, rmmHeaders, uiConfirm } = window.LanMapRmmStore;
  const { paneHid } = window.LanMapRmmFacts;

  function activityPane(ep) {
    const { sel } = ep;
    return `${sel.os === "windows" ? `<div class="ep-pane" data-ep-pane="activity" ${paneHid("activity")}><details style="border:1px solid var(--border);border-radius:10px;padding:8px 12px;background:var(--panel2)" id="v56-rmm-winevt-det">
      <summary style="cursor:pointer;font-weight:600;font-size:12.5px;display:flex;align-items:center;gap:6px">${ico("fileText", 14)} ${esc(t("v56WinEvtTitle", "Windows Event Viewer Explorer (Filter by Log, Level, Event ID & Text)"))}</summary>
      <div style="margin-top:10px;display:flex;flex-direction:column;gap:8px">
        <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
          <select id="v56-we-log" style="width:125px">
            <option value="all">${esc(t("v56WinEvtAllLogs", "All Logs"))}</option>
            <option value="System">${esc(t("v83LogChSystem", "System"))}</option>
            <option value="Application">${esc(t("v83LogChApp", "Application"))}</option>
            <option value="Security">${esc(t("v83LogChSecurity", "Security"))}</option>
          </select>
          <select id="v56-we-lvl" style="width:120px">
            <option value="all">${esc(t("v56WinEvtAllLvls", "All Levels"))}</option>
            <option value="Critical">${esc(winEvtLevel("Critical"))}</option>
            <option value="Error">${esc(winEvtLevel("Error"))}</option>
            <option value="Warning">${esc(winEvtLevel("Warning"))}</option>
            <option value="AuditFailure">${esc(winEvtLevel("AuditFailure"))}</option>
          </select>
          <input id="v56-we-id" type="text" placeholder="${esc(t("v56WinEvtIdPh", "Event ID (e.g. 7034)"))}" style="width:130px;font-family:monospace" />
          <input id="v56-we-q" type="search" placeholder="${esc(t("v56WinEvtSearchPh", "Filter source or message..."))}" style="flex:1;min-width:150px" />
          <button type="button" class="btn xs primary" id="v56-we-run">${ico("search", 12)} ${esc(t("v56WinEvtFilterBtn", "Filter Events"))}</button>
        </div>
        <div class="hint" style="margin:0">${esc(t("v91WinEvtWhat", "Shows the 50 newest warnings and errors of System and of Application, and the 20 newest failed audits of Security, such as failed sign-ins. The agent reads them every couple of minutes. Older agents send only the newest errors of System, without a time."))}</div>
        <div id="v56-we-list" style="display:flex;flex-direction:column;gap:5px;max-height:260px;overflow-y:auto;font-size:11.5px">
          <div class="hint" style="margin:0">${esc(t("v56WinEvtHint", "Click Filter Events to inspect Windows Event Viewer entries. Use the Windows Event Viewer ID trigger block in Automation Flows to react automatically to any Event ID."))}</div>
        </div>
      </div>
    </details></div>` : ""}
    <div class="ep-pane" data-ep-pane="activity" ${paneHid("activity")}>
      <div id="v2511-log-tailer"></div>
      <div id="v68-cmd-hist" style="display:flex;flex-direction:column;gap:6px"></div>
    </div>`;
  }

  // Command history: 10 per page, newest first, loaded per endpoint from the server.
  async function renderCmdHistory(view, sel, page) {
    const box = view.querySelector("#v68-cmd-hist");
    if (!box) return;
    S.histPage = { agentId: sel.agent_id, page };
    let h;
    try {
      h = await fetchJson(`/api/v56/rmm-agent/commands/history?agent_id=${encodeURIComponent(sel.agent_id)}&page=${page}&per_page=10`, { headers: rmmHeaders() });
    } catch (e) { box.innerHTML = `<div class="hint" role="alert" style="margin:0;color:var(--danger,#ef4444)">${esc(t("v56RmmCmdHistory", "Command Execution History"))}: ${esc(e.message)}</div>`; return; }
    if (!h.total) { box.innerHTML = ""; return; }
    box.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
        <div style="font-weight:700;font-size:12.5px">${esc(t("v56RmmCmdHistory", "Command Execution History"))} <span class="hint" style="font-weight:400">(${h.total})</span></div>
        <span style="display:inline-flex;gap:6px">
          ${h.queued > 1 && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v64-rmm-cancel-all">${esc(t("v64CmdCancelAll", "Cancel all queued ({n})").replace("{n}", String(h.queued)))}</button>` : ""}
          ${hasRmmPerm("rmm_agent_admin") ? `<button type="button" class="btn xs" id="v56-rmm-clear-cmds">${esc(t("v58ClearHistory", "Clear History"))}</button>` : ""}
        </span>
      </div>
      ${h.commands.map((c) => {
        const cls = c.status === "completed" ? "ok" : ((c.status === "failed" || c.status === "timed_out") ? "err" : (c.status === "cancelled" ? "" : "warn"));
        return `<details data-cmd="${esc(c.cmd_id)}" ${S.openCmds.has(c.cmd_id) ? "open" : ""} style="border:1px solid var(--border);border-radius:8px;padding:6px 10px;background:var(--panel2);font-size:12px">
          <summary style="cursor:pointer;display:flex;justify-content:space-between;gap:8px;align-items:center">
            <span><span class="v24-pill ${cls}" style="font-size:10px;margin-right:6px">${esc(cmdStateLabel(c.status, c.never_sent))}</span><strong>${esc(c.script_name)}</strong> (${esc(c.shell)})${c.created_at ? ` <span class="hint" style="margin:0;font-size:10.5px">${esc((window.LanMapI18n?.formatTs?.(c.created_at) ?? String(c.created_at).replace("T", " ").slice(0, 16)))}</span>` : ""}</span>
            <span class="hint" style="margin:0;font-size:11px;display:inline-flex;align-items:center;gap:6px">${c.exit_code != null ? `exit ${Number(c.exit_code)}` : ""}${c.duration_ms != null ? ` · ${Number(c.duration_ms)} ms` : ""}${c.waits_until ? esc(t("epCmdWaitsUntil", "waits until {time}").replace("{time}", window.LanMapI18n?.formatTs?.(c.waits_until) ?? String(c.waits_until).replace("T", " ").slice(0, 16))) : ""}${c.status === "queued" && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" data-cancel-cmd="${esc(c.cmd_id)}" style="padding:0 6px;font-size:10.5px">${esc(t("v64CmdCancel", "Cancel"))}</button>` : ""}</span>
          </summary>
          ${(c.stdout || c.stderr) ? `<pre style="margin:6px 0 0;padding:8px;border-radius:6px;background:var(--panel);border:1px solid var(--border);overflow:auto;max-height:180px;font-size:11px">${esc((c.stdout || "") + (c.stderr ? "\n[stderr]\n" + c.stderr : ""))}</pre>` : ""}
        </details>`;
      }).join("")}
      ${h.pages > 1 ? `<div style="display:flex;align-items:center;justify-content:center;gap:8px;font-size:12px">
        <button type="button" class="btn xs" data-hist-page="${h.page - 1}" ${h.page <= 1 ? "disabled" : ""}>‹ ${esc(t("v68HistNewer", "Newer"))}</button>
        <span class="hint" style="margin:0">${esc(t("v68HistPage", "Page {p} of {n}").replace("{p}", String(h.page)).replace("{n}", String(h.pages)))}</span>
        <button type="button" class="btn xs" data-hist-page="${h.page + 1}" ${h.page >= h.pages ? "disabled" : ""}>${esc(t("v68HistOlder", "Older"))} ›</button>
      </div>` : ""}`;
    box.querySelectorAll("details[data-cmd]").forEach((d) => d.addEventListener("toggle", () => { if (d.isConnected) S.openCmds[d.open ? "add" : "delete"](d.dataset.cmd); }));
    box.querySelectorAll("[data-hist-page]").forEach((b) => b.addEventListener("click", () => renderCmdHistory(view, sel, Number(b.dataset.histPage))));
    const cancelCmds = async (body) => {
      try {
        const r = await fetchJson("/api/v56/rmm-agent/commands/cancel", { method: "POST", headers: rmmHeaders(), body: JSON.stringify(body) });
        toast(t("v64CmdCancelledToast", "Cancelled: {n} command(s) will not be sent to the endpoint.").replace("{n}", String(r.cancelled || 0)));
      } catch (err) {
        window.LanMapUI?.toast?.(t("v64CmdCancelTooLate", "Too late to cancel: the endpoint has already received this command."), "err");
      }
      renderCmdHistory(view, sel, h.page);
    };
    box.querySelectorAll("[data-cancel-cmd]").forEach((b) => b.addEventListener("click", (e) => {
      e.preventDefault(); e.stopPropagation();
      b.disabled = true;
      cancelCmds({ cmd_id: b.dataset.cancelCmd });
    }));
    box.querySelector("#v64-rmm-cancel-all")?.addEventListener("click", () => cancelCmds({ agent_id: sel.agent_id }));
    box.querySelector("#v56-rmm-clear-cmds")?.addEventListener("click", async () => {
      const ok = await uiConfirm(t("v58ClearHistoryConfirm", "Clear command execution history for this endpoint?"));
      if (!ok) return;
      try {
        await fetchJson("/api/v56/rmm-agent/commands/clear", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
        toast(t("v62HistoryCleared", "Command history cleared."));
        renderCmdHistory(view, sel, 1);
      } catch (err) {
        toast(err.message, "err");
      }
    });
  }

  function wireActivity(view, sel) {
    const logHost = view.querySelector("#v2511-log-tailer");
    if (logHost && !logHost.firstElementChild) window.LanNocLogTailer.mount(logHost, sel);
    const loadWinEvents = async () => {
      const listEl = view.querySelector("#v56-we-list");
      if (!listEl) return;
      listEl.innerHTML = `<div class="hint" style="margin:0">${esc(t("v24Loading", "Loading…"))}</div>`;
      try {
        const qs = new URLSearchParams({
          agent_id: sel.agent_id,
          log: view.querySelector("#v56-we-log")?.value || "all",
          level: view.querySelector("#v56-we-lvl")?.value || "all",
          event_id: view.querySelector("#v56-we-id")?.value || "",
          q: view.querySelector("#v56-we-q")?.value || "",
        });
        const res = await fetchJson(`/api/v56/rmm-agent/events?${qs.toString()}`, { headers: rmmHeaders() });
        const rows = res.events || [];
        if (!rows.length) {
          listEl.innerHTML = `<div class="hint" style="margin:0">${esc(t("v56WinEvtEmpty", "No matching Windows Event Viewer entries found."))}</div>`;
          return;
        }
        listEl.innerHTML = rows.map((ev) => {
          const lvl = String(ev.level || "Error");
          const cls = /crit|err/i.test(lvl) ? "err" : (/warn/i.test(lvl) ? "warn" : "ok");
          return `<div style="padding:7px 9px;border:1px solid var(--border);border-radius:8px;background:var(--panel);display:flex;flex-direction:column;gap:3px">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap">
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                <span class="v24-pill ${cls}" style="font-size:10px">${esc(winEvtLevel(lvl))}</span>
                <span class="badge" style="font-size:10px">${esc({ System: t("v83LogChSystem", "System"), Application: t("v83LogChApp", "Application"), Security: t("v83LogChSecurity", "Security") }[ev.log] || ev.log)}</span>
                <strong>ID ${esc(ev.event_id || "—")}</strong>
                <span class="hint" style="margin:0">${esc(ev.source)}</span>
              </div>
              <span class="hint" style="margin:0;font-size:10.5px">${esc(ev.time ? (window.LanMapI18n?.formatTs?.(ev.time) || ev.time) : "")}</span>
            </div>
            <div style="font-family:monospace;font-size:11px;word-break:break-word;opacity:.9">${esc(ev.message)}</div>
          </div>`;
        }).join("");
      } catch (e) {
        listEl.innerHTML = `<div style="color:var(--danger,#ef4444)">${esc(e.message)}</div>`;
      }
    };
    view.querySelector("#v56-we-run")?.addEventListener("click", loadWinEvents);
    view.querySelector("#v56-rmm-winevt-det")?.addEventListener("toggle", (ev) => {
      if (ev.target.open) loadWinEvents();
    });
    // Stay on the page the operator was looking at when the view refreshes.
    renderCmdHistory(view, sel, S.histPage.agentId === sel.agent_id ? S.histPage.page : 1);
  }

  window.LanMapRmmActivity = { activityPane, renderCmdHistory, wireActivity };
})();
