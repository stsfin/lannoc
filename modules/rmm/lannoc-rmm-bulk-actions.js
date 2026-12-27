/* Z9 Control Center — Actions for several endpoints of the list at once, one after another if wanted, and the banner of such a run. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.LanMapCore;
  const { cmdStateLabel, runTypeLabel } = window.LanMapRmmWords;
  const { S, custOptions, renderRmmTabView, rmmHeaders, uiConfirm } = window.LanMapRmmStore;

  function rollingBanner() {
    const rollHidden = (() => { try { return JSON.parse(localStorage.getItem("lannoc_roll_hidden_v1") || "[]"); } catch (_) { return []; } })();
    const activeRollRuns = (S.rollingRuns || []).filter((r) => r.state === "running"
      || (r.state === "aborted" && !rollHidden.includes(r.id) && Date.now() / 1000 - Number(r.finished_ts || 0) < 86400));
    return activeRollRuns.map((r) => {
      const steps = r.steps || [];
      const doneCnt = steps.filter((s) => s.status === "done").length;
      const pills = steps.map((s) => {
        const cls = s.status === "done" ? "ok" : (s.status === "failed" || s.status === "aborted" ? "err" : (s.status === "running" || s.status === "waiting_online" ? "warn" : ""));
        return `<span class="v24-pill ${cls}" style="font-size:10px">${esc(s.hostname)}: ${esc(cmdStateLabel(s.status))}</span>`;
      }).join(" ");
      const bad = steps.find((s) => s.status === "failed");
      const st = window.LanMapCore.serverText;
      const why = bad ? `${bad.hostname}: ${st(bad.note_key, bad.note, bad.note_params)}` : st(r.abort_key, r.abort_reason || "", r.abort_params);
      const running = r.state === "running";
      const name = /^Rolling /.test(r.label || "") ? `${t("v78RollingActive", "Rolling cluster run")}: ${runTypeLabel(r.action)}` : r.label;
      return `<div style="padding:10px 12px;border:1px solid rgba(56,189,248,0.45);border-radius:10px;background:rgba(14,165,233,0.08);display:flex;flex-direction:column;gap:6px;margin-bottom:8px">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <strong style="font-size:12.5px;display:inline-flex;align-items:center;gap:6px">${ico("refresh", 14)} ${esc(name)} (${doneCnt}/${steps.length})</strong>
          ${running ? `<button type="button" class="btn xs v78-roll-abort" data-roll-id="${esc(r.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v78RollingAbort", "Abort"))}</button>`
    : `<button type="button" class="btn xs" data-roll-hide="${esc(r.id)}" aria-label="${esc(t("closeBtn", "Close"))}">✕</button>`}
        </div>
        ${running ? "" : `<div style="font-size:12px;color:var(--danger,#ef4444)">${esc(why)}</div>`}
        <div style="display:flex;gap:5px;flex-wrap:wrap">${pills}</div>
      </div>`;
    }).join("");
  }

  function bulkBar(validVisibleIds) {
    const bulkHidden = [...S.bulkSel].filter((id) => !validVisibleIds.includes(id)).length;
    return S.bulkSel.size > 0 ? `<div id="v78-bulk-bar" style="padding:8px 12px;border:1px solid var(--accent,#0ea5e9);border-radius:10px;background:rgba(14,165,233,0.08);display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px;font-size:12px">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
        <strong>${esc(t("v78BulkSelected", "{n} selected").replace("{n}", String(S.bulkSel.size)))}${bulkHidden ? ` · ${esc(t("rmmBulkHidden", "{n} of them hidden by the filter").replace("{n}", String(bulkHidden)))}` : ""}</strong>
        <button type="button" class="btn xs" id="v78-bulk-clear">${esc(t("v78BulkClear", "Clear"))}</button>
        <label class="check-row" style="margin:0;font-size:11.5px" title="${esc(t("v78RollingTip", "Run on one endpoint at a time and wait for it to check back in healthy before moving to the next."))}"><input type="checkbox" id="v78-bulk-rolling" ${S.bulkRolling ? "checked" : ""} /> ${esc(t("v78RollingLbl", "Rolling (one at a time)"))}</label>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v78-bulk-updates">${ico("download", 12)} ${esc(t("v78BulkUpdates", "Install Updates"))}</button>
        <button type="button" class="btn xs" id="v78-bulk-script">${ico("tools", 12)} ${esc(t("v78BulkScript", "Run Script"))}</button>
        <button type="button" class="btn xs" id="v78-bulk-forceupd">${ico("refresh", 12)} ${esc(t("v78BulkForceUpd", "Force Agent Update"))}</button>
        <button type="button" class="btn xs" id="v78-bulk-assign">${ico("map", 12)} ${esc(t("v78BulkAssign", "Assign Customer / Site"))}</button>
        <button type="button" class="btn xs" id="v78-bulk-reboot" style="color:var(--warn,#f59e0b);border-color:var(--warn,#f59e0b)">${ico("refresh", 12)} ${esc(t("v68RebootBtn", "Restart"))}</button>
      </div>
    </div>` : "";
  }

  function wireBulk(view, validVisibleIds) {
    view.querySelectorAll(".v78-bulk-cell").forEach((td) => {
      td.addEventListener("click", (e) => e.stopPropagation());
    });
    view.querySelectorAll(".v78-bulk-cb").forEach((cb) => {
      cb.addEventListener("change", () => {
        const id = cb.value;
        if (cb.checked) S.bulkSel.add(id);
        else S.bulkSel.delete(id);
        renderRmmTabView(true);
      });
    });
    view.querySelector("#v78-bulk-all")?.addEventListener("change", (ev) => {
      if (ev.target.checked) validVisibleIds.forEach((id) => S.bulkSel.add(id));
      else validVisibleIds.forEach((id) => S.bulkSel.delete(id));
      renderRmmTabView(true);
    });
    view.querySelector("#v78-bulk-clear")?.addEventListener("click", () => {
      S.bulkSel.clear();
      renderRmmTabView(true);
    });
    view.querySelector("#v78-bulk-rolling")?.addEventListener("change", (ev) => {
      S.bulkRolling = Boolean(ev.target.checked);
    });
    view.querySelectorAll("[data-roll-hide]").forEach((b) => b.addEventListener("click", () => {
      try {
        const ids = JSON.parse(localStorage.getItem("lannoc_roll_hidden_v1") || "[]");
        localStorage.setItem("lannoc_roll_hidden_v1", JSON.stringify([...ids, b.dataset.rollHide].slice(-40)));
      } catch (_) {}
      renderRmmTabView(true);
    }));
    view.querySelectorAll(".v78-roll-abort").forEach((b) => {
      b.addEventListener("click", async () => {
        const rid = b.getAttribute("data-roll-id") || "";
        try {
          await fetchJson("/api/v56/rmm-agent/rolling-runs/abort", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ run_id: rid }) });
          toast(t("v78RollingAborted", "Rolling run aborted."));
          renderRmmTabView(false);
        } catch (e) { toast(e.message, "err"); }
      });
    });

    // ids: the endpoints that the question or window was about, even if the choice has changed since.
    const runBulk = async (action, ids, extra = {}, needStepUp = false) => {
      if (!ids.length) return;
      if (needStepUp) {
        const ok = await window.ensureRmmStepUp(`${action === "reboot" ? t("v68RebootBtn", "Restart") : t("v78BulkScript", "Run Script")} (${ids.length})`, action === "reboot" ? "" : "/api/v56/rmm-agent/bulk-action");
        if (!ok) return;
      }
      try {
        const r = await window.LanMapCore.sendUnlessLocked((more) => window.LanMapCore.postJson("/api/v56/rmm-agent/bulk-action", { action, agent_ids: ids, rolling: S.bulkRolling, ...extra, ...more }, rmmHeaders()));
        if (!r) return;
        toast(r.rolling
          ? t("v78RollingStarted", "Rolling run started across {n} endpoint(s).").replace("{n}", String(r.count || 0))
          : t("v78BulkDone", "Bulk action dispatched to {n} endpoint(s).").replace("{n}", String(r.count || 0)));
        const why = (r.skipped || [])[0];
        if (why) toast(`${t("v90SchedSent", "Sent to {n} endpoint(s), skipped {s}").replace("{n}", String(r.count || 0)).replace("{s}", String(r.skipped.length))}: ${why.error_key ? t(why.error_key, why.reason) : why.reason}`, "err");
        S.bulkSel.clear();
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    };

    const askBulk = (id, action, key, english, needStepUp = false) => view.querySelector(id)?.addEventListener("click", async () => {
      const ids = Array.from(S.bulkSel);
      if (await uiConfirm(t(key, english).replace("{n}", String(ids.length)))) runBulk(action, ids, {}, needStepUp);
    });
    askBulk("#v78-bulk-updates", "updates", "rmmBulkUpdatesQ", "Install all updates that are not blocked on {n} endpoint(s)?");
    askBulk("#v78-bulk-forceupd", "force_update", "rmmBulkForceQ", "Update the agent on {n} endpoint(s) at the next check-in?");
    askBulk("#v78-bulk-reboot", "reboot", "v78BulkRebootQ", "Restart {n} selected endpoint(s)?", true);
    view.querySelector("#v78-bulk-script")?.addEventListener("click", () => {
      const ids = Array.from(S.bulkSel);
      window.LanMapUI.openModal({
        title: `${t("v78BulkScript", "Run Script")} (${ids.length})`, icon: "tools", maxWidth: "520px",
        content: `<div style="display:flex;flex-direction:column;gap:10px">
          <select id="v78-bs-sh" aria-label="${esc(t("v74UpcScript", "Script"))}"><option value="bash">Bash (Linux / macOS)</option><option value="powershell">PowerShell (Windows)</option></select>
          <textarea id="v78-bs-code" rows="6" placeholder="${esc(t("v78BulkScriptPh", "Enter script commands to run on selected endpoints..."))}" style="font-family:monospace;font-size:12px"></textarea></div>`,
        footerHtml: `<button type="button" class="btn xs" id="v78-bs-c">${esc(t("cancelBtn", "Cancel"))}</button><button type="button" class="btn xs primary" id="v78-bs-go">${ico("play", 11)} ${esc(t("v78BulkRunBtn", "Run"))}</button>`,
        onMount: (bd, close) => {
          bd.querySelector("#v78-bs-code").focus();
          bd.querySelector("#v78-bs-c").addEventListener("click", close);
          bd.querySelector("#v78-bs-go").addEventListener("click", () => {
            const script = bd.querySelector("#v78-bs-code").value.trim();
            const shell = bd.querySelector("#v78-bs-sh").value;
            if (!script) return;
            close();
            runBulk("script", ids, { script, shell, script_name: "[Bulk Script]" }, true);
          });
        },
      });
    });
    view.querySelector("#v78-bulk-assign")?.addEventListener("click", () => {
      const ids = Array.from(S.bulkSel);
      window.LanMapUI.openModal({
        title: `${t("v78BulkAssign", "Assign Customer / Site")} (${ids.length})`, icon: "map", maxWidth: "440px",
        content: `<div style="display:flex;flex-direction:column;gap:10px;font-size:12px">
          <label style="display:flex;flex-direction:column;gap:4px"><span>${esc(t("v75Customer", "Customer"))}</span><select id="v78-ba-cust"><option value="*">${esc(t("rmmLeaveAsIs", "Leave as it is"))}</option>${custOptions("", "")}</select></label>
          <label class="check-row" style="margin:0"><input type="checkbox" id="v78-ba-set" /> ${esc(t("rmmBulkSetSite", "Change the site too (empty removes it)"))}</label>
          <input id="v78-ba-site" type="text" maxlength="64" aria-label="${esc(t("v75Site", "Site"))}" placeholder="${esc(t("v78BulkSitePh", "Site name (e.g. HQ, Office)"))}" /></div>`,
        footerHtml: `<button type="button" class="btn xs" id="v78-ba-c">${esc(t("cancelBtn", "Cancel"))}</button><button type="button" class="btn xs primary" id="v78-ba-go">${ico("save", 11)} ${esc(t("v78BulkApplyBtn", "Apply"))}</button>`,
        onMount: (bd, close) => {
          const [cust, setSite, site] = ["#v78-ba-cust", "#v78-ba-set", "#v78-ba-site"].map((id) => bd.querySelector(id));
          cust.value = "*";
          site.addEventListener("input", () => { setSite.checked = true; });
          bd.querySelector("#v78-ba-c").addEventListener("click", close);
          bd.querySelector("#v78-ba-go").addEventListener("click", () => {
            // Only what was chosen is sent: the server changes a value whenever it gets one, also an empty one.
            const change = { ...(cust.value === "*" ? {} : { customer_id: cust.value }), ...(setSite.checked ? { site: site.value.trim() } : {}) };
            close();
            if (Object.keys(change).length) runBulk("assign_location", ids, change);
          });
        },
      });
    });
  }

  window.LanMapRmmBulk = { bulkBar, rollingBanner, wireBulk };
})();
