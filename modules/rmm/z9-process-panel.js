/* Z9 Control Center — The processes of an endpoint beside Remote Desktop and the Web Terminal: Task Manager on Windows, top on Linux and macOS. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, rmmHeaders } = window.LanMapCore;
  const API = "/api/v56/rmm-agent/";
  // On by default; the choice is remembered for every endpoint and OS.
  const AUTO_KEY = "lannoc_tm_autorefresh_v1";
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const gb = (mb) => (Number(mb) / 1024).toFixed(1);
  const upTime = (sec) => {
    const d = Math.floor(sec / 86400), h = Math.floor((sec % 86400) / 3600), m = Math.floor((sec % 3600) / 60);
    return `${d ? d + "d " : ""}${h}:${String(m).padStart(2, "0")}`;
  };

  // Puts the button into toolbarEl and the panel beside stageEl. Collapsed by default; while open it asks the agent for
  // a fresh process list every few seconds. onLayout: called when the room beside the panel has changed.
  function attach(stageEl, toolbarEl, ag, onLayout) {
    const isWin = String(ag.os || "").toLowerCase() === "windows";
    const title = isWin ? t("v73TmTitle", "Task Manager") : t("v73TmTop", "Processes (top)");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn xs";
    btn.setAttribute("aria-expanded", "false");
    btn.innerHTML = `${ico("activity", 12)} ${esc(title)}`;
    toolbarEl?.insertBefore(btn, toolbarEl.lastElementChild);
    const row = document.createElement("div");
    row.style.cssText = "display:flex;gap:8px;align-items:stretch;flex:1 1 0;min-width:0";
    stageEl.parentNode.insertBefore(row, stageEl);
    row.appendChild(stageEl);
    stageEl.style.flex = "1 1 auto";
    stageEl.style.minWidth = "0";
    const panel = document.createElement("aside");
    panel.className = "v73-tm";
    panel.style.cssText = "flex:0 0 360px;max-width:42vw;display:none;flex-direction:column;gap:6px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);padding:8px;font-size:11.5px;min-height:0;max-height:min(68vh,640px)";
    panel.innerHTML = `
      <div style="display:flex;align-items:center;gap:6px;justify-content:space-between">
        <strong style="font-size:12px">${esc(title)}</strong>
        <span class="hint v73-tm-at" style="margin:0;font-size:10.5px"></span>
      </div>
      <pre class="v73-tm-sum" style="margin:0;padding:6px;border-radius:6px;background:var(--panel);font:11px/1.45 ui-monospace,Consolas,monospace;white-space:pre-wrap"></pre>
      <div style="display:flex;gap:6px">
        <input type="search" class="v73-tm-q" placeholder="${esc(t("v73TmFilter", "Filter by name, user or PID"))}" style="flex:1;min-width:0;font-size:11.5px" />
        <label class="chk" style="margin:0;white-space:nowrap;font-size:11px" title="${esc(t("v73TmAutoTip", "Refresh the process list every few seconds"))}"><input type="checkbox" class="v73-tm-auto" /> ${esc(t("v73TmAuto", "Auto-refresh"))}</label>
        <button type="button" class="btn xs v73-tm-refresh" title="${esc(t("v73TmRefreshTip", "Refresh once now"))}">${ico("refresh", 11)}</button>
      </div>
      <div class="v73-tm-list" style="overflow:auto;flex:1;min-height:120px"></div>
      <div class="hint v73-tm-msg" style="margin:0;font-size:11px"></div>`;
    row.appendChild(panel);
    const q = panel.querySelector(".v73-tm-q");
    const listEl = panel.querySelector(".v73-tm-list");
    const msgEl = panel.querySelector(".v73-tm-msg");
    const autoChk = panel.querySelector(".v73-tm-auto");
    const refreshBtn = panel.querySelector(".v73-tm-refresh");
    let paused = localStorage.getItem(AUTO_KEY) === "0";
    autoChk.checked = !paused;
    let open = false, timer = 0, busy = false, lastAt = "", data = null, once = false;
    let sortKey = "cpu", sortDir = -1;
    const canKill = Boolean(ag.capabilities?.remote_exec) && window.LanMapRmmConsole.can("rmm_scripting");
    const render = () => {
      if (!data) return;
      const sm = data.summary || {};
      const lines = [];
      const up = sm.uptime_sec != null ? `${t("v73TmUp", "up")} ${upTime(Number(sm.uptime_sec) || 0)}` : "";
      const load = Array.isArray(sm.load) ? `${t("v73TmLoad", "load average")}: ${sm.load.map((x) => Number(x).toFixed(2)).join(", ")}` : "";
      lines.push([up, load].filter(Boolean).join(",  "));
      lines.push(`${t("v73TmTasks", "Tasks")}: ${sm.tasks ?? (data.processes || []).length}   ${t("v73TmCpu", "CPU")}: ${sm.cpu_pct != null ? Number(sm.cpu_pct).toFixed(1) + "%" : "—"}${sm.cores ? ` (${t("v90TmCores", "{n} cores", { n: sm.cores })})` : ""}`);
      if (sm.mem_total_mb) lines.push(`${t("v73TmMem", "Mem")}: ${gb(sm.mem_used_mb)} / ${gb(sm.mem_total_mb)} GB (${Math.round((100 * sm.mem_used_mb) / sm.mem_total_mb)}%)`);
      if (sm.swap_total_mb) lines.push(`${t("v73TmSwap", "Swap")}: ${gb(sm.swap_used_mb)} / ${gb(sm.swap_total_mb)} GB`);
      panel.querySelector(".v73-tm-sum").textContent = lines.filter(Boolean).join("\n");
      panel.querySelector(".v73-tm-at").textContent = data.at ? window.LanMapI18n.formatTime(data.at) : "";
      const needle = (q.value || "").trim().toLowerCase();
      const rows = (data.processes || []).filter((r) => !needle || `${r.name} ${r.user || ""} ${r.pid}`.toLowerCase().includes(needle));
      rows.sort((a, b) => {
        const va = a[sortKey], vb = b[sortKey];
        return (typeof va === "string" || typeof vb === "string" ? String(va || "").localeCompare(String(vb || "")) : (Number(va) || 0) - (Number(vb) || 0)) * sortDir;
      });
      const cols = [["pid", "PID"], ["name", t("v73TmName", "Name")]].concat(isWin ? [] : [["user", t("v73TmUser", "User")]]).concat([["cpu", "CPU %"], ["mem_mb", t("v73TmMemCol", "Memory (MB)")]]);
      const th = cols.map(([k, l]) => `<th data-k="${k}" style="cursor:pointer;text-align:${k === "name" || k === "user" ? "left" : "right"};padding:3px 4px;position:sticky;top:0;background:var(--panel2);white-space:nowrap">${esc(l)}${sortKey === k ? (sortDir < 0 ? " ▾" : " ▴") : ""}</th>`).join("");
      listEl.innerHTML = `<table style="width:100%;border-collapse:collapse;font:11px/1.35 ui-monospace,Consolas,monospace"><thead><tr>${th}${canKill ? "<th></th>" : ""}</tr></thead><tbody>${rows.map((r) => `<tr style="border-top:1px solid var(--border)">
        <td style="text-align:right;padding:2px 4px">${Number(r.pid)}</td>
        <td style="padding:2px 4px;max-width:150px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(r.name)}">${esc(r.name)}</td>
        ${isWin ? "" : `<td style="padding:2px 4px;max-width:70px;overflow:hidden;text-overflow:ellipsis">${esc(r.user || "")}</td>`}
        <td style="text-align:right;padding:2px 4px;${Number(r.cpu) >= 50 ? "color:var(--danger,#ef4444);font-weight:600" : ""}">${r.cpu != null ? Number(r.cpu).toFixed(1) : "—"}</td>
        <td style="text-align:right;padding:2px 4px">${r.mem_mb != null ? Number(r.mem_mb).toFixed(0) : "—"}</td>
        ${canKill ? `<td style="padding:2px 2px"><button type="button" class="btn xs v73-tm-kill" data-pid="${Number(r.pid)}" data-name="${esc(r.name)}" title="${esc(t("v73TmKill", "End task"))}" style="padding:0 5px;color:var(--danger,#ef4444)">✕</button></td>` : ""}
      </tr>`).join("")}</tbody></table>`;
    };
    async function endProcess(pid, name) {
      if (!(await window.LanMapUI.confirm(t("v73TmKillQ", "End process {name} (PID {pid})? Unsaved work in it is lost.", { name, pid }), { danger: true }))) return;
      try {
        const sent = await postJson(`${API}ops/action`, { agent_id: ag.agent_id, action: "kill_pid", target: pid });
        toast(t("v73TmKilled", "End-task sent to PID {pid}.", { pid }));
        const { follow, failText } = window.LanNocEpTools;
        const res = await follow(ag.agent_id, sent.command?.cmd_id || "", null, 2);
        if (!res?.ok) toast(failText(res), "err");
        tick();
      } catch (e) { toast(e.message, "err"); }
    }
    listEl.addEventListener("click", (ev) => {
      const head = ev.target.closest("th[data-k]");
      if (head) {
        const k = head.dataset.k;
        if (sortKey === k) sortDir = -sortDir;
        else { sortKey = k; sortDir = k === "name" || k === "user" ? 1 : -1; }
        render();
        return;
      }
      const kill = ev.target.closest(".v73-tm-kill");
      if (kill) endProcess(kill.dataset.pid, kill.dataset.name);
    });
    q.addEventListener("input", render);
    autoChk.addEventListener("change", () => {
      paused = !autoChk.checked;
      try { localStorage.setItem(AUTO_KEY, paused ? "0" : "1"); } catch (_) {}
      if (!paused) tick(); else clearTimeout(timer);
    });
    refreshBtn.addEventListener("click", () => { once = true; tick(); });
    const tick = async () => {
      clearTimeout(timer);
      // Paused: only a Refresh click (or the first fill when the panel opens) asks the endpoint.
      if (!open || busy || !panel.isConnected || (paused && !once && data)) return;
      once = false;
      busy = true;
      refreshBtn.disabled = true;
      try {
        if (!ag.capabilities?.remote_exec) { msgEl.textContent = t("v73TmNoExec", "Remote execution is turned off on this agent, so its processes cannot be listed."); return; }
        if (!data) msgEl.textContent = t("v73TmWaiting", "Asking the endpoint for its process list…");
        const cmdId = (await postJson(`${API}ops/processes`, { agent_id: ag.agent_id })).command?.cmd_id || "";
        const aid = encodeURIComponent(ag.agent_id);
        for (let i = 0; i < 20 && open && panel.isConnected; i++) {
          await sleep(i < 3 ? 700 : 1500);
          const r = await fetchJson(`${API}ops/processes?agent_id=${aid}`, { headers: rmmHeaders() });
          if (r.at && r.at !== lastAt) { lastAt = r.at; data = r; msgEl.textContent = ""; render(); break; }
          if (cmdId && i > 2 && i % 3 === 0) {
            const c = (await fetchJson(`${API}commands/history?agent_id=${aid}&cmd_id=${encodeURIComponent(cmdId)}`, { headers: rmmHeaders() })).command;
            if (c && (c.status === "failed" || c.status === "timed_out")) {
              msgEl.textContent = window.LanNocEpTools.failText({ output: c.stderr || c.stdout || "", code: c.exit_code });
              break;
            }
          }
          if (i === 19) msgEl.textContent = t("v73TmSlow", "The endpoint has not answered yet; retrying.");
        }
      } catch (e) {
        msgEl.textContent = e.message;
      } finally {
        busy = false;
        refreshBtn.disabled = false;
        if (open && !paused && panel.isConnected) timer = setTimeout(tick, 4000);
      }
    };
    btn.addEventListener("click", () => {
      open = !open;
      panel.style.display = open ? "flex" : "none"; // an inline display wins over the hidden attribute
      btn.setAttribute("aria-expanded", String(open));
      btn.classList.toggle("primary", open);
      if (onLayout) requestAnimationFrame(onLayout);
      if (open) tick(); else clearTimeout(timer);
    });
  }

  window.LanMapProcessPanel = { attach };
})();
