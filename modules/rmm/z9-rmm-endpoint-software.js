/* Z9 Control Center — Tab of an endpoint: installed apps, processes, the recovery key and waking it up. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.Z9Core;
  const { fimDiffText, fimKindText, opStageText, taskTime } = window.Z9RmmWords;
  const { S, hasRmmPerm, renderRmmTabView, rmmHeaders, uiConfirm } = window.Z9RmmStore;
  const { followRmmToast, trackRmmOp } = window.Z9RmmCommands;
  const { paneHid } = window.Z9RmmFacts;

  function softwarePane(ep) {
    const { sel, execOn } = ep;
    return `<div class="ep-pane" data-ep-pane="software" ${paneHid("software")}>
    ${(() => {
      const inv = sel.inventory || {};
      const apps = Array.isArray(inv.software) ? inv.software : [];
      const pend = Object.values(inv.uninstalling || {});
      const errs = inv.uninstall_errors || {};
      const canRemove = execOn && hasRmmPerm("rmm_scripting");
      const srcLbl = { registry: "Windows", dpkg: "apt", rpm: "rpm", apk: "apk", brew: "Homebrew", cask: "Homebrew cask", app: t("epSoftSrcApp", "App") };
      const rows = apps.map((a) => {
        const busy = pend.some((p) => p.uid === a.uid);
        const err = errs[a.uid];
        const q = `${a.name || ""} ${a.publisher || ""} ${a.version || ""}`.toLowerCase();
        return `<tr data-app-q="${esc(q)}">
          <td><strong>${esc(a.name)}</strong>${err ? `<div style="color:var(--danger,#ef4444);font-size:11px">${esc(/NO_SILENT_UNINSTALL/.test(err) ? t("epSoftNoSilent", "No silent uninstaller: remove it over Remote Desktop.") : err)}</div>` : ""}</td>
          <td>${esc(a.version || "—")}</td>
          <td>${esc(a.publisher || "—")}</td>
          <td>${esc(srcLbl[a.source] || a.source || "—")}</td>
          <td style="white-space:nowrap">${esc(/^\d{8}$/.test(a.installed || "") ? `${a.installed.slice(0, 4)}-${a.installed.slice(4, 6)}-${a.installed.slice(6)}` : (a.installed || ""))}</td>
          <td style="text-align:right">${busy ? `<span class="v24-pill warn" style="font-size:10px">${esc(t("epSoftRemoving", "Uninstalling…"))}</span>`
            : (canRemove && a.uninstallable ? `<button type="button" class="btn xs v74-app-rm" data-uid="${esc(a.uid)}" data-name="${esc(a.name)}" style="color:var(--danger,#ef4444)">${ico("trash", 11)} ${esc(t("epSoftUninstall", "Uninstall"))}</button>` : "")}</td>
        </tr>`;
      }).join("");
      return `<div class="ep-sec" id="v74-apps-det">
        <div class="ep-sec-h">${ico("box", 14)} ${esc(t("epSoftTitle", "Installed apps"))} <span class="badge" style="font-size:10px">${apps.length}</span>${pend.length ? `<span class="v24-pill warn" style="font-size:10px">${esc(t("epSoftRemoving", "Uninstalling…"))} ${pend.length}</span>` : ""}</div>
        <div style="display:flex;flex-direction:column;gap:8px;font-size:12px">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <input type="search" id="v74-apps-q" value="${esc(S.appsQ)}" placeholder="${esc(t("epSoftSearchPh", "Search apps, publishers, versions…"))}" style="flex:1;min-width:200px;max-width:360px" />
            <button type="button" class="btn xs" id="v74-apps-scan" ${!execOn ? "disabled" : ""}>${ico("refresh", 12)} ${esc(t("epSoftScan", "Scan now"))}</button>
            <label class="check-row" style="margin:0;font-size:11.5px" title="${esc(t("epSoftSkipTip", "Third-party app patching (Settings → MSP & RMM) leaves this endpoint alone."))}"><input type="checkbox" id="v74-apps-skip" ${sel.app_patch_skip ? "checked" : ""} ${hasRmmPerm("rmm_update_scheduler") ? "" : "disabled"} /> ${esc(t("epSoftSkip", "No app auto-updates on this endpoint"))}</label>
            <span class="hint" style="margin:0">${inv.software_scanned_at ? `${esc(t("commonAppsScanned", "Last scan"))}: ${esc(window.Z9I18n?.formatTs?.(inv.software_scanned_at) || inv.software_scanned_at)}` : ""}</span>
          </div>
          ${apps.length ? `<div style="max-height:420px;overflow:auto;border:1px solid var(--border);border-radius:8px">
            <table class="inv-table" style="font-size:12px"><thead style="position:sticky;top:0;z-index:1"><tr>
              <th>${esc(t("commonAppsColName", "Name"))}</th><th>${esc(t("epSoftColVer", "Version"))}</th><th>${esc(t("epSoftColPub", "Publisher"))}</th><th>${esc(t("epSoftColSrc", "Source"))}</th><th>${esc(t("epSoftColInst", "Installed"))}</th><th></th>
            </tr></thead><tbody>${rows}</tbody></table>
          </div>` : `<div class="hint" style="margin:0">${esc(execOn ? t("epSoftEmpty", "No app list yet. Click Scan now.") : t("epSoftNoExec", "Turn on remote execution for this agent to list and remove apps."))}</div>`}
        </div>
      </div>`;
    })()}
    ${(() => {
      const inv = sel.inventory || {};
      const sw = inv.software || [];
      const enc = inv.encryption || {};
      const hw = inv.hardware_health || {};
      const procs = sel.live_processes || [];
      const opBusy = !!(S.opTrack && S.opTrack.agentId === sel.agent_id);
      return `<div class="ep-sec">
        <div class="ep-sec-h">${ico("cpu", 14)} ${esc(t("epSoftOpsTitle", "Task Manager, Software Inventory, S.M.A.R.T., Encryption & WoL Relay"))}</div>
        <div style="display:flex;flex-direction:column;gap:10px;font-size:12px">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
            <button type="button" class="btn xs" id="v56-ops-procs" ${!execOn || opBusy ? "disabled" : ""}>${ico("refresh", 12)} ${esc(t("epSoftOpsProcsBtn", "Refresh Processes"))}</button>
            <button type="button" class="btn xs" id="v56-ops-inv" ${!execOn || opBusy ? "disabled" : ""} ${/^win/i.test(sel.os || "") ? `title="${esc(t("epScanKeyTip", "Also saves the BitLocker recovery key here. The automatic scans keep it up to date after that, but never collect it by themselves first."))}"` : ""}>${ico("search", 12)} ${esc(t("epSoftOpsInvBtn", "Scan Software / S.M.A.R.T. / Encryption"))}</button>
            ${!/win|mac|darwin/i.test(sel.os || "") && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v78-ops-identify" ${!execOn ? "disabled" : ""} title="${esc(t("epSoftIdentifyHostTip", "Blink Raspberry Pi / chassis LEDs and flash primary NIC port LED for 30 seconds"))}">${ico("zap", 12)} ${esc(t("epSoftIdentifyHostBtn", "Identify Host"))}</button>` : ""}
            ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v78-ops-fim" ${!execOn ? "disabled" : ""} title="${esc(t("rmmGrpFimTip", "Hash critical config files (/etc/ssh/sshd_config, authorized_keys, hosts) and alert on changes"))}">${ico("shield", 12)} ${esc(t("epSoftFimBtn", "FIM Check"))}</button>` : ""}
            ${sel.has_escrow_key ? `<button type="button" class="btn xs primary" id="v56-ops-escrow">${ico("key", 12)} ${esc(t("epSoftOpsRevealKey", "Reveal BitLocker Key (PIN)"))}</button>` : ""}
            ${enc.status ? `<span class="v24-pill ${/on|encrypt/i.test(enc.status) ? "ok" : "warn"}" style="font-size:10px">${esc(enc.method || "Disk")}: ${esc(enc.status)}</span>` : ""}
            ${hw.battery_pct != null ? `<span class="badge" style="font-size:10px">${esc(t("epOverBattery", "Battery"))}: ${Number(hw.battery_pct)}%</span>` : ""}
          </div>
          ${opBusy ? `<div role="status" aria-live="polite" style="display:flex;flex-direction:column;gap:5px">
            <span style="font-size:11.5px"><strong>${esc(S.opTrack.kind === "procs" ? t("epSoftOpsProcsBtn", "Refresh Processes") : t("epSoftOpsInvBtn", "Scan Software / S.M.A.R.T. / Encryption"))}</strong> · <span id="v68-op-stage">${esc(opStageText(S.opTrack.stage))}</span></span>
            <div class="v68-indet"><span></span></div>
          </div>` : ""}
          ${procs.length ? `<div style="max-height:170px;overflow-y:auto;display:flex;flex-direction:column;gap:3px">
            ${procs.slice(0, 15).map((pr) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:3px 7px;border:1px solid var(--border);border-radius:6px;background:var(--panel);font-family:monospace;font-size:11px">
              <span><strong>${esc(pr.name)}</strong> (PID ${Number(pr.pid)}) · CPU ${pr.cpu != null ? Number(pr.cpu) : "—"} · ${pr.mem_mb != null ? Number(pr.mem_mb) : "—"} MB</span>
              ${execOn && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs v56-ops-kill" data-pid="${Number(pr.pid)}" style="color:var(--danger,#ef4444)">${esc(t("epSoftTmKill", "End task"))}</button>` : ""}
            </div>`).join("")}
          </div>` : ""}
          ${sw.length ? `<div class="hint" style="margin:0">${esc(t("epSoftOpsSwCount", "Installed Software"))}: <strong>${sw.length}</strong> (${sw.slice(0, 6).map((s) => esc(s.name)).join(", ")}${sw.length > 6 ? "…" : ""})</div>` : ""}
          ${Array.isArray(sel.fim_events) && sel.fim_events.length ? `<div style="padding:7px 9px;border:1px solid rgba(245,158,11,0.45);border-radius:8px;background:rgba(245,158,11,0.08)">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:4px">
              <strong style="color:var(--amber)">${esc(t("epSoftFimDriftTitle", "File Integrity Drift Detected"))} (${sel.fim_events.length})</strong>
              <button type="button" class="btn xs" id="v78-fim-accept-all">${esc(t("epSoftFimAcceptBtn", "Accept Baseline"))}</button>
            </div>
            ${sel.fim_events.slice(0, 4).map((fe) => `<details style="margin-top:4px"><summary style="cursor:pointer;font-family:monospace;font-size:11px">${esc(fe.path)} <span class="hint">(${esc(fimKindText(fe))} · ${esc(taskTime(fe.detected_at))})</span></summary><pre style="margin:4px 0 0;padding:6px;background:var(--panel);border-radius:6px;max-height:140px;overflow:auto;font-size:10.5px">${esc(fimDiffText(fe))}</pre></details>`).join("")}
          </div>` : ""}
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;padding-top:6px;border-top:1px solid var(--border)">
            <span class="hint" style="margin:0;font-weight:600">${esc(t("epSoftOpsWolLbl", "Subnet WoL Relay"))}:</span>
            <input id="v56-ops-wol-mac" type="text" placeholder="AA:BB:CC:DD:EE:FF" style="width:165px;font-family:monospace;font-size:11.5px" ${!execOn ? "disabled" : ""} />
            <button type="button" class="btn xs" id="v56-ops-wol-send" ${!execOn ? "disabled" : ""}>${ico("zap", 12)} ${esc(t("epSoftOpsWolBtn", "Wake MAC via Agent"))}</button>
          </div>
        </div>
      </div>`;
    })()}
    </div>`;
  }

  function wireSoftware(view, sel) {
    view.querySelector("#v78-ops-identify")?.addEventListener("click", async () => {
      try {
        const sent = await fetchJson("/api/v56/rmm-agent/ops/identify", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, duration_sec: 30 }) });
        toast(opStageText("queued"));
        if (sent.command?.cmd_id) await followRmmToast(sel.agent_id, sent.command.cmd_id, t("epSoftIdentifyHostToast", "Blinking chassis / NIC LEDs for 30 seconds"), false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelector("#v56-ops-procs")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v56/rmm-agent/ops/processes", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
        if (r.command?.cmd_id) trackRmmOp(sel.agent_id, r.command.cmd_id, "procs");
        else toast(t("epSoftOpsQueuedToast", "Signed diagnostics command queued — refresh after next check-in."));
      } catch (e) { toast(e.message, "err"); }
    });
    const applyAppsFilter = () => {
      const q = S.appsQ.trim().toLowerCase();
      view.querySelectorAll("#v74-apps-det tr[data-app-q]").forEach((tr) => { tr.style.display = !q || tr.dataset.appQ.includes(q) ? "" : "none"; });
    };
    applyAppsFilter();
    view.querySelector("#v74-apps-q")?.addEventListener("input", (ev) => { S.appsQ = ev.target.value; applyAppsFilter(); });
    view.querySelector("#v74-apps-scan")?.addEventListener("click", () => view.querySelector("#v56-ops-inv")?.click());
    view.querySelector("#v74-apps-skip")?.addEventListener("change", async (ev) => {
      try {
        await fetchJson("/api/v56/rmm-agent/apps/auto-update", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, skip: ev.target.checked }) });
        sel.app_patch_skip = ev.target.checked;
      } catch (e) { ev.target.checked = !ev.target.checked; toast(e.message, "err"); }
    });
    view.querySelectorAll(".v74-app-rm").forEach((b) => {
      b.addEventListener("click", async () => {
        const ok = await uiConfirm(t("epSoftUninstallQ", "Uninstall {app} from {host}? It is removed silently, without asking the signed-in user.").replace("{app}", b.dataset.name).replace("{host}", sel.hostname || sel.agent_id));
        if (!ok) return;
        if (!(await window.ensureRmmStepUp(`${t("epSoftUninstall", "Uninstall")} ${b.dataset.name}`, "/api/v56/rmm-agent/apps/uninstall"))) return;
        b.disabled = true;
        try {
          await fetchJson("/api/v56/rmm-agent/apps/uninstall", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, uid: b.dataset.uid }) });
          toast(t("epSoftQueued", "Uninstall sent to the endpoint. The list updates when it finishes."));
          renderRmmTabView();
        } catch (e) { b.disabled = false; toast(e.message, "err"); }
      });
    });
    view.querySelector("#v56-ops-inv")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v56/rmm-agent/ops/inventory", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
        if (r.command?.cmd_id) trackRmmOp(sel.agent_id, r.command.cmd_id, "inv");
        else toast(t("epSoftOpsQueuedToast", "Signed diagnostics command queued — refresh after next check-in."));
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelectorAll(".v56-ops-kill").forEach((b) => {
      b.addEventListener("click", async () => {
        const ok = await uiConfirm(t("epSoftTerminateQ", "End process PID {pid}? Unsaved work in it is lost.").replace("{pid}", b.dataset.pid));
        if (!ok) return;
        try {
          const sent = await fetchJson("/api/v56/rmm-agent/ops/action", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, action: "kill_pid", target: b.dataset.pid }) });
          toast(opStageText("queued"));
          if (sent.command?.cmd_id && await followRmmToast(sel.agent_id, sent.command.cmd_id, "", false)) view.querySelector("#v56-ops-procs")?.click();
        } catch (e) { toast(e.message, "err"); }
      });
    });
    view.querySelector("#v56-ops-escrow")?.addEventListener("click", async () => {
      const okStep = await window.ensureRmmStepUp(t("epSoftOpsRevealKey", "Reveal BitLocker Key (PIN)"));
      if (!okStep) return;
      try {
        const res = await fetchJson("/api/v56/rmm-agent/ops/escrow-key", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
        window.Z9UI?.alert?.(res.recovery_key, { title: t("epSoftEscrowOf", "BitLocker recovery key of {host}").replace("{host}", sel.hostname || sel.agent_id) });
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelector("#v56-ops-wol-send")?.addEventListener("click", async () => {
      const mac = view.querySelector("#v56-ops-wol-mac")?.value || "";
      try {
        const sent = await fetchJson("/api/v56/rmm-agent/ops/wol", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ relay_agent_id: sel.agent_id, mac }) });
        toast(t("epSoftOpsWolQueuedToast", "Wake-on-LAN Magic Packet relay queued on endpoint."));
        if (sent.command?.cmd_id) await followRmmToast(sel.agent_id, sent.command.cmd_id, t("epSoftWolSent", "The wake-up packet was sent to {mac}.").replace("{mac}", mac), false);
      } catch (e) { toast(e.message, "err"); }
    });
  }

  window.Z9RmmSoftware = { softwarePane, wireSoftware };
})();
