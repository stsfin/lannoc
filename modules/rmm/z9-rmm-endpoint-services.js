/* Z9 Control Center — Tab of an endpoint: its services and which of them are watched. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.LanMapCore;
  const { opStageText, svcKey, svcStartupText, svcStatusText, taskTime } = window.LanMapRmmWords;
  const { S, hasRmmPerm, reloadRmmPage, rmmHeaders } = window.LanMapRmmStore;
  const { followRmmToast } = window.LanMapRmmCommands;
  const { paneHid } = window.LanMapRmmFacts;

  const warnRejected = (res) => {
    const bad = res?.rejected || [];
    if (bad.length) toast(t("v90SvcRejected", "Not service names, so they were left out: {names}").replace("{names}", bad.join(", ")), "err");
    return bad.length > 0;
  };

  function servicesPane(ep) {
    const { sel, execOn } = ep;
    return `<div class="ep-pane" data-ep-pane="services" ${paneHid("services")}>${(() => {
      const svInv = (sel.service_inventory && typeof sel.service_inventory === "object") ? sel.service_inventory : {};
      const svList = Array.isArray(svInv.services) ? svInv.services : [];
      const tkList = Array.isArray(svInv.tasks) ? svInv.tasks : [];
      const wl = (sel.service_watchlist && typeof sel.service_watchlist === "object") ? sel.service_watchlist : {};
      const effW = new Set((wl.effective_watched || []).map(svcKey));
      const ownW = new Set((wl.watched || []).map(svcKey));
      // Watched services the endpoint does not have at all stand first, so they are not overlooked.
      const known = new Set(svList.map((s) => svcKey(s.name)));
      const shownSvcs = [...(svList.length ? (sel.watched_services_down || []) : []).filter((d) => d.status === "missing" && !known.has(svcKey(d.service)))
        .map((d) => ({ name: d.service, status: "missing", startup: "" })), ...svList];
      const rows = shownSvcs.map((s) => {
        const nm = String(s.name || "");
        const st = String(s.status || "unknown").toLowerCase();
        const isRun = /^(running|active|started|ok)$/.test(st);
        const isQuiet = /^(idle|exited)$/.test(st); // waits for its trigger, or did its one job
        const isWatched = effW.has(svcKey(nm));
        const isOwnW = ownW.has(svcKey(nm));
        return `<tr data-svc-row="${esc(nm.toLowerCase())} ${esc(String(s.display || "").toLowerCase())}" data-svc-w="${isWatched ? "1" : "0"}">
          <td><div style="font-weight:600;font-family:monospace;font-size:11.5px">${esc(nm)}</div>${s.display && s.display !== nm ? `<div class="hint" style="margin:0;font-size:10.5px">${esc(s.display)}</div>` : ""}</td>
          <td><span class="${isQuiet ? "badge" : `v24-pill ${isRun ? "ok" : (isWatched ? "err" : "warn")}`}" style="font-size:10px">${esc(svcStatusText(st))}</span></td>
          <td style="font-size:11.5px;color:var(--muted)">${esc(svcStartupText(s.startup))}</td>
          <td><button type="button" class="btn xs ${isWatched ? "primary" : ""}" data-svc-watch="${esc(nm)}" title="${esc(t("v79SvcWatchTip", "Toggle whether this service is watched (alerts & Flow triggers if stopped)"))}">${isWatched ? "★" : "☆"}${isWatched && !isOwnW ? ` (${esc(t("v90SvcFromGroup", "from its group"))})` : ""}</button></td>
          <td style="white-space:nowrap">
            ${hasRmmPerm("rmm_scripting") ? `
              <button type="button" class="btn xs" data-svc-act="start" data-svc-name="${esc(nm)}" ${!execOn || isRun || st === "missing" ? "disabled" : ""}>${esc(t("v79SvcStart", "Start"))}</button>
              <button type="button" class="btn xs" data-svc-act="restart" data-svc-name="${esc(nm)}" ${!execOn || st === "missing" ? "disabled" : ""}>${esc(t("v79SvcRestart", "Restart"))}</button>
              <button type="button" class="btn xs" data-svc-act="stop" data-svc-name="${esc(nm)}" ${!execOn || !isRun ? "disabled" : ""}>${esc(t("v79SvcStop", "Stop"))}</button>
            ` : "—"}
          </td>
        </tr>`;
      }).join("");
      const tkRows = tkList.map((tk) => `<tr>
        <td style="font-family:monospace;font-size:11.5px">${esc(tk.name)}</td>
        <td><span class="badge" style="font-size:10px">${esc(svcStatusText(tk.status))}</span></td>
        <td style="font-size:11px;color:var(--muted)">${esc(taskTime(tk.next_run))}</td>
        <td style="font-size:11px;color:var(--muted)">${esc(taskTime(tk.last_run))}</td>
      </tr>`).join("");
      return `<div class="ep-sec" style="display:flex;flex-direction:column;gap:10px">
        <div class="ep-sec-h" style="flex-wrap:wrap;gap:6px">
          ${ico("cpu", 14)} ${esc(t("v79SvcTitle", "Services, Daemons & Scheduled Tasks"))}
          ${svList.length ? `<span class="badge" style="font-size:10px">${svList.length}</span>` : ""}
          ${(wl.effective_watched || []).length ? `<span class="v24-pill ok" style="font-size:10px">★ ${(wl.effective_watched || []).length} ${esc(t("v79SvcWatchedLbl", "watched"))}</span>` : ""}
          <div style="margin-left:auto;display:flex;gap:6px;flex-wrap:wrap;align-items:center">
            <input type="search" id="v79-svc-filter" placeholder="${esc(t("v79SvcFilterPh", "Filter services…"))}" style="width:180px;font-size:11.5px;padding:3px 8px" />
            <label class="chk" style="margin:0;font-size:11.5px"><input type="checkbox" id="v79-svc-only-watched" /><span>${esc(t("v79SvcOnlyWatched", "Watched only"))}</span></label>
            ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v79-svc-wl-edit">${ico("edit", 11)} ${esc(t("v79SvcEditWl", "Edit Watchlist"))}</button>` : ""}
            ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs primary" id="v79-svc-scan" ${!execOn ? "disabled" : ""}>${ico("refresh", 11)} ${esc(t("v79SvcScan", "Scan Services"))}</button>` : ""}
          </div>
        </div>
        <div style="overflow-x:auto;border:1px solid var(--border);border-radius:8px;max-height:460px;overflow-y:auto">
          <table class="inv-table" style="font-size:12px">
            <thead><tr>
              <th>${esc(t("v79SvcColName", "Service"))}</th>
              <th>${esc(t("v78FimColStatus", "Status"))}</th>
              <th>${esc(t("v79SvcColStartup", "Startup"))}</th>
              <th>${esc(t("v79SvcColWatch", "Watch"))}</th>
              <th>${esc(t("v79SvcColActions", "Actions"))}</th>
            </tr></thead>
            <tbody id="v79-svc-tbody">${rows || `<tr><td colspan="5" class="hint">${esc(t("v79SvcEmpty", "No service list collected yet. Click Scan Services to load live services & scheduled tasks."))}</td></tr>`}</tbody>
          </table>
        </div>
        ${tkList.length ? `<details style="border:1px solid var(--border);border-radius:8px;padding:8px 10px">
          <summary style="cursor:pointer;font-weight:600;font-size:12px">${ico("clock", 12)} ${esc(t("v79SvcTasksTitle", "Scheduled Tasks / Timers"))} (${tkList.length})</summary>
          <div style="overflow-x:auto;margin-top:8px">
            <table class="inv-table" style="font-size:11.5px">
              <thead><tr><th>${esc(t("v79SvcColName", "Name"))}</th><th>${esc(t("v78FimColStatus", "Status"))}</th><th>${esc(t("v79SvcNextRun", "Next run"))}</th><th>${esc(t("v79SvcLastRun", "Last run"))}</th></tr></thead>
              <tbody>${tkRows}</tbody>
            </table>
          </div>
        </details>` : ""}
      </div>`;
    })()}</div>`;
  }

  function wireServices(view, sel) {
    view.querySelector("#v79-svc-scan")?.addEventListener("click", async (ev) => {
      const b = ev.currentTarget;
      const orig = b.innerHTML;
      b.disabled = true;
      b.textContent = t("v79SvcScanning", "Scanning…");
      try {
        const sent = await fetchJson("/api/v56/rmm-agent/ops/services", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, action: "list" }) });
        toast(t("v79SvcScanQueued", "Service scan queued — refreshing shortly…"), "ok");
        if (sent.command?.cmd_id && !(await followRmmToast(sel.agent_id, sent.command.cmd_id))) { b.disabled = false; b.innerHTML = orig; }
      } catch (e) { toast(e.message, "err"); b.disabled = false; b.innerHTML = orig; }
    });
    const filterSvcRows = () => {
      const q = String(view.querySelector("#v79-svc-filter")?.value || "").trim().toLowerCase();
      const onlyW = Boolean(view.querySelector("#v79-svc-only-watched")?.checked);
      view.querySelectorAll("#v79-svc-tbody tr[data-svc-row]").forEach((tr) => {
        const matchQ = !q || tr.dataset.svcRow.includes(q);
        const matchW = !onlyW || tr.dataset.svcW === "1";
        tr.style.display = (matchQ && matchW) ? "" : "none";
      });
    };
    view.querySelector("#v79-svc-filter")?.addEventListener("input", filterSvcRows);
    view.querySelector("#v79-svc-only-watched")?.addEventListener("change", filterSvcRows);
    view.querySelectorAll("[data-svc-act]").forEach((btn) => btn.addEventListener("click", async () => {
      const act = btn.dataset.svcAct;
      const nm = btn.dataset.svcName;
      btn.disabled = true;
      try {
        const label = `${btn.textContent.trim()}: ${nm}`;
        const sent = await fetchJson("/api/v56/rmm-agent/ops/services", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, action: act, service_name: nm }) });
        toast(`${label} · ${opStageText("queued")}`);
        if (sent.command?.cmd_id && !(await followRmmToast(sel.agent_id, sent.command.cmd_id, `${label} · ${t("v87Done", "Done.")}`))) btn.disabled = false;
      } catch (e) { toast(e.message, "err"); btn.disabled = false; }
    }));
    view.querySelectorAll("[data-svc-watch]").forEach((btn) => btn.addEventListener("click", async () => {
      const nm = btn.dataset.svcWatch;
      const wl = sel.service_watchlist || {};
      const cur = Array.isArray(wl.watched) ? wl.watched.slice() : [];
      const idx = cur.findIndex((x) => svcKey(x) === svcKey(nm));
      if (idx >= 0) cur.splice(idx, 1); else cur.push(nm);
      try {
        warnRejected(await fetchJson("/api/v56/rmm-agent/services/watchlist", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ target_type: "agent", target_id: sel.agent_id, watched: cur, ignored: wl.ignored || [] }) }));
        await reloadRmmPage();
      } catch (e) { toast(e.message, "err"); }
    }));
    view.querySelector("#v79-svc-wl-edit")?.addEventListener("click", () => {
      const wl = sel.service_watchlist || {};
      const grpOpts = (S.groups || []).map((g) => `<option value="group:${esc(g.id)}">${esc(g.name || g.id)}</option>`).join("");
      const mEl = document.createElement("div");
      mEl.style.cssText = "display:flex;flex-direction:column;gap:10px";
      mEl.innerHTML = `
        <label style="font-size:12px"><span>${esc(t("v78FimTargetLbl", "Apply to"))}</span>
          <select id="v79-swl-tgt" style="width:100%;margin-top:4px">
            <option value="agent:${esc(sel.agent_id)}">${esc(sel.hostname || sel.agent_id)}</option>
            ${grpOpts}
          </select>
        </label>
        <label style="font-size:12px"><span>${esc(t("v79SvcWatchedHint", "Watched services (one per line — alerts & Flow triggers if stopped):"))}</span>
          <textarea id="v79-swl-w" rows="5" style="width:100%;margin-top:4px;font-family:monospace;font-size:12px">${esc((wl.watched || []).join("\n"))}</textarea>
        </label>
        <label style="font-size:12px"><span>${esc(t("v79SvcIgnoredHint", "Ignored services (one per line — suppress alerts):"))}</span>
          <textarea id="v79-swl-i" rows="3" style="width:100%;margin-top:4px;font-family:monospace;font-size:12px">${esc((wl.ignored || []).join("\n"))}</textarea>
        </label>
        <div style="display:flex;justify-content:flex-end;gap:8px">
          <button type="button" class="btn xs primary" id="v79-swl-save">${esc(t("save", "Save"))}</button>
        </div>`;
      const modal = window.LanMapUI?.openModal?.({ title: t("v79SvcEditWl", "Edit Service Watchlist"), icon: "cpu", maxWidth: "540px", content: mEl });
      mEl.querySelector("#v79-swl-save")?.addEventListener("click", async () => {
        const [tt, tid] = String(mEl.querySelector("#v79-swl-tgt")?.value || "").split(":");
        const watched = String(mEl.querySelector("#v79-swl-w")?.value || "");
        const ignored = String(mEl.querySelector("#v79-swl-i")?.value || "");
        try {
          const saved = await fetchJson("/api/v56/rmm-agent/services/watchlist", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ target_type: tt || "agent", target_id: tid || sel.agent_id, watched, ignored }) });
          if (!warnRejected(saved)) toast(t("v79SvcWlSaved", "Service watchlist saved"), "ok");
          window.LanMapUI?.closeModal?.(modal);
          await reloadRmmPage();
        } catch (e) { toast(e.message, "err"); }
      });
    });
  }

  window.LanMapRmmServices = { servicesPane, wireServices };
})();
