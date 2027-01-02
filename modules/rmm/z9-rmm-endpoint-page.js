/* Z9 Control Center — The page of one endpoint: its head with the actions, the tiles, its tabs, and stepping to the next one. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, stepUpHeaders, press } = window.Z9Core;
  const { S, hasRmmPerm, renderRmmTabView, rmmHeaders, uiConfirm } = window.Z9RmmStore;
  const { followRmmToast, redrawAgent, trackRmmOp, trackRmmUpdates } = window.Z9RmmCommands;
  const { MIN_INTERACTIVE_AGENT, agentTooOldForInteractive, endpointFacts, epBar, fmtUptimeShort, gb, isMacAgent, macRdReady, mapNodeForAgent, osLogo, pctLvl, renderAgentVerBadge, renderRebootPill } = window.Z9RmmFacts;
  const { overviewPane, wireOverview } = window.Z9RmmOverview;
  const { smartPane, wireSmart } = window.Z9RmmSmart;
  const { servicesPane, wireServices } = window.Z9RmmServices;
  const { securityPane, wireSecurity } = window.Z9RmmSecurity;
  const { settingsPane, wireSettings } = window.Z9RmmSettings;
  const { patchingPane, wirePatching } = window.Z9RmmPatching;
  const { scriptsPane, wireScripts } = window.Z9RmmScripts;
  const { softwarePane, wireSoftware } = window.Z9RmmSoftware;
  const { activityPane, renderCmdHistory, wireActivity } = window.Z9RmmActivity;
  const { knowledgePane, wireKnowledge } = window.Z9RmmKnowledge;

  function endpointPageHtml(sel, sortedAgents) {
    const ep = endpointFacts(sel);
    const { tel, execOn, disks, inv0, updOpen, updSec, badSvcs } = ep;
    const interactiveOld = agentTooOldForInteractive(sel);
    const interactiveOldMsg = (sel.os === "windows"
      ? t("epPageRdNeedsUpdate", "Remote Desktop is disabled: this agent is v{cur}, and remote desktop needs agent v{min} or newer. Update the agent first.")
      : t("epPagePtyNeedsUpdate", "Web Terminal is disabled: this agent is v{cur}, and the web terminal needs agent v{min} or newer. Update the agent first."))
      .replace("{cur}", String(sel.agent_version || "?").replace(/^v/i, "")).replace("{min}", MIN_INTERACTIVE_AGENT);
    const apps0 = Array.isArray(inv0.software) ? inv0.software : [];
    const sized = disks.filter((d) => Number.isFinite(Number(d.used_pct ?? NaN)));
    const sysDisk = sized.find((d) => /^(c:\\?|\/)$/i.test(String(d.mount || ""))) || sized[0] || null;
    const tile = (lbl, val, sub, lvl, pct) => `<div class="ep-tile ${lvl || ""}"><div class="ep-tile-l">${esc(lbl)}</div><div class="ep-tile-v">${val}</div>${pct != null ? epBar(pct) : ""}${sub ? `<div class="ep-tile-s" title="${esc(sub)}">${esc(sub)}</div>` : ""}</div>`;
    const memSub = tel.mem_total_mb ? `${gb((Number(tel.mem_used_mb) || 0) / 1024)} / ${gb(Number(tel.mem_total_mb) / 1024)} GB` : "";
    const card = `
      <div class="settings-card ep-page" style="margin:0;gap:14px">
        <div class="ep-head">
          <div class="ep-osicon" title="${esc(sel.os_version || sel.os || "")}">${osLogo(sel, 26)}</div>
          <div class="ep-id">
            <h2>
              ${esc(sel.hostname || sel.agent_id)}
              <span class="v24-pill ${sel.revoked ? "err" : (sel.online ? "ok" : "warn")}" style="font-size:11px">${sel.revoked ? esc(t("epPageRevoked", "Revoked")) : esc(sel.online ? t("commonOnlineLbl", "Online") : t("commonOfflineLbl", "Offline"))}</span>
              ${renderAgentVerBadge(sel, true)}
              ${renderRebootPill(sel)}
              ${tel.safe_mode ? `<span class="v24-pill warn" style="font-size:10px" title="${esc(t("epPageSafeModePillTip", "This Windows endpoint is currently booted in Safe Mode."))}">${esc(t("epPageSafeModePill", "Safe Mode"))}</span>` : ""}
              ${sel.pending_uninstall ? `<span class="v24-pill warn" style="font-size:10px">${esc(t("epPageUninstallingBadge", "Uninstalling…"))}</span>` : ""}
            </h2>
            <div class="hint" style="margin:4px 0 0">${esc(sel.os_version || [sel.os, sel.arch].filter(Boolean).join("/"))} · <code>${esc(sel.ip || sel.source_ip || "—")}</code> · ${esc(sel.device_role === "server" ? t("epPageRoleServer", "Server") : t("epPageRoleWorkstation", "Workstation"))}${sel.customer_name ? ` · ${esc(sel.customer_name)}` : ""}${sel.site ? ` · ${esc(sel.site)}` : ""}${sel.last_seen ? ` · ${esc(t("epPageLastSeen", "Last seen"))} ${esc(window.Z9I18n?.formatTs?.(sel.last_seen) || String(sel.last_seen))}` : ""}</div>
            ${Array.isArray(tel.status_notes) && tel.status_notes.length ? `<div class="hint" style="margin:2px 0 0">${tel.status_notes.map((n) => esc(String(n))).join(" · ")}</div>` : ""}
            ${interactiveOld && !sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_remote_desktop") ? `<div class="hint" id="v67-interactive-old" style="margin:6px 0 0;color:var(--amber);display:flex;align-items:center;gap:6px">${ico("alert", 12)} ${esc(interactiveOldMsg)}</div>` : ""}
          </div>
          <div class="ep-actions">
            <button type="button" class="btn xs" id="v75-rmm-refresh" title="${esc(execOn || (sel.features || []).includes("report-now") ? t("epPageRefreshTip2", "Reload this endpoint's data now and ask the agent for a fresh software inventory and update list.") : t("epPageRefreshTipOld", "Reload this endpoint's latest data from the server. To also get a fresh software inventory and update list, update this agent."))}">${ico("refresh", 12)} ${esc(t("commonRefreshBtn", "Refresh"))}</button>
            ${window.Z9CmdbLink.button(`endpoint:${sel.agent_id}`)}
            ${(() => { const _mn = mapNodeForAgent(sel); return _mn ? `<button type="button" class="btn xs" id="v79-rmm-show-map" data-map-nid="${esc(_mn.id)}" title="${esc(t("epPageShowOnMapTip", "Switch to the Network Map tab, center on this linked device, and open its inspector."))}">${ico("map", 12)} ${esc(t("epPageShowOnMap", "Show on Map"))}</button>` : ""; })()}
            ${(sel.os === "windows" || isMacAgent(sel)) && !sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_remote_desktop") && (window.Z9_ENABLED_MODULES || {}).remote_desktop !== false ? `<button type="button" class="btn xs primary" id="v56-rmm-rd-btn" ${!execOn || interactiveOld || (isMacAgent(sel) && !macRdReady(sel)) ? "disabled" : ""} title="${esc(interactiveOld ? interactiveOldMsg : (isMacAgent(sel) && !macRdReady(sel)) ? t("epPageMacRdNeedsUpdate", "Remote Desktop on a Mac needs the native Z9 Control Center agent v5.13.1 or newer. Update the agent first.") : isMacAgent(sel) ? t("epPageMacRdBtnTip", "Show and control this Mac's screen. The first time, someone at the Mac has to allow Screen Recording and Accessibility; Z9 Control Center shows you the steps. Asks for your PIN.") : t("epPageRdBtnTip", "Start a Zero-Trust outbound Windows Remote Desktop session (requires your PIN)."))}">${ico("monitor", 12)} ${esc(t("epPageRdBtn", "Remote Desktop"))}</button>` : ""}
            ${sel.os !== "windows" && !sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_remote_desktop") ? `<button type="button" class="btn xs primary" id="v56-rmm-pty-btn" ${!execOn || interactiveOld ? "disabled" : ""} title="${esc(interactiveOld ? interactiveOldMsg : t("epPageWebTermTip", "Open a terminal on this Linux or Mac endpoint. The agent connects out to Z9 Control Center, so no SSH port is needed. Asks for your PIN."))}">${ico("terminal", 12)} ${esc(t("epPageWebTermBtn", "Web Terminal"))}</button>` : ""}
            ${!sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v69-rmm-fm-btn" ${!execOn || (sel.os === "windows" && !(sel.features || []).includes("fs-helper")) ? "disabled" : ""} title="${esc(sel.os === "windows" && !(sel.features || []).includes("fs-helper") ? t("commonFmNeedsUpdate", "This agent has no file manager yet. Update the agent first.") : t("epPageFmBtnTip", "Browse this endpoint's files and copy files to and from it (requires your PIN)."))}">${ico("folder", 12)} ${esc(t("commonFmTitle", "Files"))}</button>` : ""}
            ${!sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v68-rmm-reboot" ${!execOn ? "disabled" : ""} title="${esc(execOn ? t("epPageRebootTip", "Restart this computer (60 s delay). Needs a fresh PIN or SSO sign-in.") : t("epPageRebootNeedsExec", "Restart needs Remote Exec on this endpoint."))}">${ico("refresh", 12)} ${esc(t("commonRebootBtn", "Restart"))}</button>` : ""}
            ${sel.os === "windows" && !sel.revoked && !sel.pending_uninstall && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs ${tel.safe_mode ? "primary" : ""}" id="v78-rmm-safemode" ${!execOn ? "disabled" : ""} title="${esc(execOn ? t("epPageSafeModeBtnTip", "Register LANNOCAgent for Safe Mode with Networking or reboot into / out of Safe Mode for server maintenance.") : t("epPageRebootNeedsExec", "Restart needs Remote Exec on this endpoint."))}">${ico("shield", 12)} ${esc(tel.safe_mode ? t("epPageSafeModeExitBtn", "Exit Safe Mode") : t("epPageSafeModeBtn", "Safe Mode"))}</button>` : ""}
            ${hasRmmPerm("rmm_agent_admin") ? `<button type="button" class="btn xs" id="v68-rmm-log" title="${esc(t("epPageLogEndpointTip", "Web Terminal recordings, script runs and Remote Desktop access for this endpoint"))}">${ico("play", 12)} ${esc(t("epPageLogEndpointBtn", "Session log"))}</button>` : ""}
            ${hasRmmPerm("rmm_agent_admin") ? `<details class="ep-more">
              <summary class="btn xs" title="${esc(t("epPageMoreTip", "Remote exec mode, revoke and uninstall"))}">${esc(t("epPageMore", "More"))} ▾</summary>
              <div class="ep-more-menu">
                ${!sel.revoked && !sel.pending_uninstall ? `<button type="button" class="btn xs" id="v56-rmm-d-exec" title="${esc(execOn ? t("epPageLockRoTip", "Switch this endpoint back to Read-Only Telemetry mode — blocks all remote scripts, patch installs, and self-healing commands while keeping live monitoring active.") : t("epPageEnableExecTip", "Opt this endpoint in to signed remote script execution, patch installs, and self-healing commands (HMAC-SHA256 verified with 60s anti-replay)."))}">${execOn ? esc(t("epPageLockRo", "Lock Read-Only")) : esc(t("epPageEnableExec", "Allow Remote Exec"))}</button>` : ""}
                ${!sel.revoked && !sel.pending_uninstall ? `<button type="button" class="btn xs ep-danger" id="v56-rmm-d-rev" title="${esc(t("epPageRevokeTip", "Immediately invalidate this agent's Bearer token and signing key on the server so it can no longer check in or run commands (requires re-enrollment to reconnect)."))}">${esc(t("epPageRevoke", "Revoke"))}</button>` : ""}
                <button type="button" class="btn xs ep-danger" id="v56-rmm-d-del" title="${esc(t("epPageDelUninstTip", "Send a signed uninstall command to remove the agent from this computer (bypasses Windows Uninstall PIN) and delete it from Z9 Control Center."))}">${esc(sel.pending_uninstall ? t("epPageForceDel", "Force Delete") : t("epPageDelUninst", "Delete & Uninstall"))}</button>
              </div>
            </details>` : ""}
          </div>
        </div>

        <div class="ep-health">
          ${tile(t("epPageCpu", "CPU"), tel.cpu_pct != null ? `${Math.round(tel.cpu_pct)}%` : "—", tel.load_1m != null ? `${t("epPageLoad", "Load")} ${tel.load_1m}` : "", tel.cpu_pct != null ? pctLvl(Number(tel.cpu_pct)) : "", tel.cpu_pct != null ? Number(tel.cpu_pct) : null)}
          ${tile(t("epPageMem", "Memory"), tel.mem_pct != null ? `${Math.round(tel.mem_pct)}%` : "—", memSub, tel.mem_pct != null ? pctLvl(Number(tel.mem_pct)) : "", tel.mem_pct != null ? Number(tel.mem_pct) : null)}
          ${tile(sysDisk ? `${t("epPageDisk", "Disk")} ${sysDisk.mount}` : t("epPageDisk", "Disk"), sysDisk ? `${Math.round(Number(sysDisk.used_pct))}%` : "—", sysDisk && sysDisk.total_gb ? t("epPageDiskFree", "{f} GB free of {t} GB").replace("{f}", gb(Number(sysDisk.total_gb) * (100 - Number(sysDisk.used_pct)) / 100)).replace("{t}", gb(Number(sysDisk.total_gb))) : "", sysDisk ? pctLvl(Number(sysDisk.used_pct)) : "", sysDisk ? Number(sysDisk.used_pct) : null)}
          ${tile(t("epPagePatches", "Pending Updates"), String(updOpen), updSec ? t("epPageSecCount", "{n} security").replace("{n}", updSec) : (tel.updates_scanned_at ? t("epPageUpToDateScan", "Checked {d}").replace("{d}", window.Z9I18n?.formatTs?.(tel.updates_scanned_at) || tel.updates_scanned_at) : ""), updSec ? "err" : (updOpen ? "warn" : ""), null)}
          ${tile(t("epPageServices", "Services"), badSvcs.length ? String(badSvcs.length) : "✓", badSvcs.length ? t("epPageSvcStopped", "not running") : t("epPageSvcAllOk", "All monitored running"), badSvcs.length ? "err" : "", null)}
          ${tile(t("epPageUptime", "Uptime"), tel.uptime_sec != null ? esc(fmtUptimeShort(Number(tel.uptime_sec))) : "—", "", "", null)}
        </div>

        <div class="ep-tabs" role="tablist">
          ${[["overview", t("epPageTabOverview", "Overview"), ""],
            ["software", t("epPageTabSoftware", "Software"), apps0.length ? `<span class="ep-n">${apps0.length}</span>` : ""],
            ["patching", t("epPageTabPatching", "Patching"), updOpen ? `<span class="ep-n ${updSec ? "err" : "warn"}">${updOpen}</span>` : ""],
            ["smart", "S.M.A.R.T.", (() => { const sd = Array.isArray(inv0.hardware_health?.disks) ? inv0.hardware_health.disks : []; if (!sd.length) return ""; const anyBad = sd.some((d) => /fail|unhealthy|warn|degrad|bad|crit|error/i.test(String(d.health || d.status || ""))); return `<span class="ep-n ${anyBad ? "err" : ""}">${sd.length}</span>`; })()],
            ["services", t("epPageTabServices", "Services"), (() => { const wd = Array.isArray(sel.watched_services_down) ? sel.watched_services_down.length : 0; if (wd) return `<span class="ep-n err">${wd}</span>`; const sc = Array.isArray(sel.service_inventory?.services) ? sel.service_inventory.services.length : 0; return sc ? `<span class="ep-n">${sc}</span>` : ""; })()],
            ["scripts", t("epPageTabScripts", "Scripts"), ""],
            ["security", t("epPageSecurity", "Security"), Array.isArray(sel.fim_events) && sel.fim_events.length ? `<span class="ep-n err">${sel.fim_events.length}</span>` : ""],
            ["activity", t("epPageTabActivity", "Activity"), ""],
            ["knowledge", t("epPageTabKnowledge", "Tickets & KB"), ""],
            ["settings", t("epPageTabSettings", "Settings"), ""]]
            .filter(([k]) => k !== "patching" || (window.Z9_ENABLED_MODULES || {}).patching !== false)
            .map(([k, l, n]) => `<button type="button" class="ep-tab" role="tab" data-ep-tab="${k}" aria-selected="${S.epTab === k ? "true" : "false"}">${esc(l)}${n}</button>`).join("")}
        </div>
        ${overviewPane(ep)}
        ${smartPane(ep)}
        ${servicesPane(ep)}
        ${securityPane(ep)}
        ${settingsPane(ep)}
        ${patchingPane(ep)}
        ${scriptsPane(ep)}
        ${softwarePane(ep)}
        ${activityPane(ep)}
        ${knowledgePane(ep)}
      </div>
    `;
    const curIdx = sortedAgents.findIndex((a) => a.agent_id === sel.agent_id);
    return `
    <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap">
      <button type="button" class="btn xs primary" id="v74-rmm-back">← ${esc(t("epPageBack", "All endpoints"))}</button>
      <button type="button" class="btn xs" data-rmm-step="-1" ${curIdx > 0 ? "" : "disabled"} title="${esc(t("epPagePrev", "Previous endpoint"))}">‹</button>
      <button type="button" class="btn xs" data-rmm-step="1" ${curIdx >= 0 && curIdx < sortedAgents.length - 1 ? "" : "disabled"} title="${esc(t("epPageNext", "Next endpoint"))}">›</button>
      ${curIdx >= 0 ? `<span class="hint" style="margin:0">${curIdx + 1} / ${sortedAgents.length}</span>` : ""}
      <div class="ep-jump">
        <input id="v75-rmm-jump" type="search" autocomplete="off" value="${esc(S.search)}" placeholder="${esc(t("epPageSearchPh", "Search hostname, IP, OS, site..."))}" aria-label="${esc(t("epPageJumpLbl", "Find an endpoint"))}" />
        <div class="ep-jump-list" id="v75-rmm-jump-list" role="listbox" hidden></div>
      </div>
    </div>
    <div style="min-width:0">${card}</div>`;
  }

  function wireEndpointPage(view, sel, sortedAgents) {
    const { agents } = S;
    view.querySelector("#v74-rmm-back")?.addEventListener("click", () => { S.selId = ""; renderRmmTabView(true); });
    // Endpoint page: search box next to ‹ ›. Shares the list page's search; picking a match opens it.
    const jumpInp = view.querySelector("#v75-rmm-jump");
    const jumpList = view.querySelector("#v75-rmm-jump-list");
    if (jumpInp && jumpList) {
      let hits = [];
      let act = 0;
      const openAgent = (id) => { S.selId = id; renderRmmTabView(true); view.scrollTop = 0; };
      const draw = () => {
        const q = jumpInp.value.trim().toLowerCase();
        hits = q ? agents.filter((a) => `${a.hostname || ""} ${a.ip || ""} ${a.os || ""} ${a.os_version || ""} ${a.customer_name || ""} ${a.site || ""} ${a.device_role || ""} ${a.model || ""} ${a.agent_id || ""}`.toLowerCase().includes(q)).slice(0, 8) : [];
        act = Math.min(act, Math.max(0, hits.length - 1));
        jumpList.innerHTML = q ? (hits.length ? hits.map((a, i) => `<button type="button" role="option" class="ep-jump-item${i === act ? " act" : ""}" data-jump="${esc(a.agent_id)}" aria-selected="${i === act}">
            <span class="ep-jump-dot ${a.online ? "on" : ""}"></span><strong>${esc(a.hostname || a.agent_id)}</strong>
            <span class="ep-jump-sub">${esc([a.os_version || a.os, a.ip || a.source_ip, a.customer_name || a.site].filter(Boolean).join(" · "))}</span>
          </button>`).join("") : `<div class="ep-jump-none">${esc(t("epPageJumpNone", "No endpoints match."))}</div>`) : "";
        jumpList.hidden = !q;
        jumpList.querySelectorAll("[data-jump]").forEach((b) => b.addEventListener("mousedown", (ev) => { ev.preventDefault(); openAgent(b.dataset.jump); }));
      };
      jumpInp.addEventListener("input", () => { S.search = jumpInp.value; act = 0; draw(); });
      jumpInp.addEventListener("focus", () => { if (jumpInp.value.trim()) draw(); });
      jumpInp.addEventListener("blur", () => { jumpList.hidden = true; });
      jumpInp.addEventListener("keydown", (ev) => {
        if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
          if (!hits.length) return;
          ev.preventDefault();
          act = (act + (ev.key === "ArrowDown" ? 1 : hits.length - 1)) % hits.length;
          draw();
        } else if (ev.key === "Enter") {
          ev.preventDefault();
          if (hits[act]) openAgent(hits[act].agent_id);
        } else if (ev.key === "Escape") {
          ev.preventDefault();
          ev.stopPropagation();
          jumpInp.value = "";
          S.search = "";
          renderRmmTabView(true);
        }
      });
    }

    view.querySelectorAll("[data-rmm-step]").forEach((b) => {
      b.addEventListener("click", () => {
        const i = sortedAgents.findIndex((a) => a.agent_id === S.selId) + Number(b.getAttribute("data-rmm-step"));
        if (sortedAgents[i]) { S.selId = sortedAgents[i].agent_id; renderRmmTabView(true); view.scrollTop = 0; }
      });
    });
    // The remote windows load when they are opened (z9-feature-loader.js).
    const opens = (btn, feature, open) => press(view.querySelector(btn), async () => { await window.Z9Features.load(feature); open(); });
    opens("#v56-rmm-rd-btn", "desktop", () => window.Z9RemoteDesktop.open(sel));
    opens("#v56-rmm-pty-btn", "terminal", () => window.Z9WebTerminal.open(sel));
    opens("#v69-rmm-fm-btn", "files", () => window.Z9FileManager.open(sel));
    const jumpToMapNode = (ev) => {
      ev?.preventDefault?.();
      const nid = ev?.currentTarget?.dataset?.mapNid || mapNodeForAgent(sel)?.id;
      if (nid) window.Z9App?.inspectNode?.(nid);
    };
    view.querySelector("#v79-rmm-show-map")?.addEventListener("click", jumpToMapNode);
    view.querySelector("#v79-rmm-map-link")?.addEventListener("click", jumpToMapNode);
    view.querySelector("#v56-rmm-d-exec")?.addEventListener("click", async () => {
      try {
        const enabling = !sel.capabilities?.remote_exec;
        const headers = enabling ? await stepUpHeaders(t("epPageEnableExec", "Enable Remote Exec")) : rmmHeaders();
        if (!headers) return;
        await fetchJson("/api/v56/rmm-agent/capabilities", {
          method: "POST",
          headers,
          body: JSON.stringify({ agent_id: sel.agent_id, remote_exec: enabling }),
        });
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelector("#v56-rmm-force-upd")?.addEventListener("click", async () => {
      const ok = await uiConfirm(t("epPageForceUpdConfirm", "Force an immediate signed agent update on this endpoint at its next heartbeat?"));
      if (!ok) return;
      try {
        const res = await fetchJson("/api/v56/rmm-agent/force-update", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ agent_id: sel.agent_id }),
        });
        if (window.Z9UI && window.Z9UI.toast) window.Z9UI.toast(t(res.message_key || "epPageForceUpdQueued", res.message || "Force update queued!"), "ok");
        renderRmmTabView(false);
      } catch (err) {
        toast(err.message, "err");
      }
    });
    view.querySelector("#v68-rmm-log")?.addEventListener("click", () => window.Z9SessionLog?.open({ agentId: sel.agent_id }));
    view.querySelector("#v68-rmm-reboot")?.addEventListener("click", async () => {
      const ok = await uiConfirm(t("epPageRebootConfirm", "Restart {h}? The computer restarts 60 seconds after the agent receives the command; unsaved work of anyone signed in there is lost.").replace("{h}", sel.hostname || sel.agent_id));
      if (!ok) return;
      const label = `${t("commonRebootBtn", "Restart")} (${sel.hostname || sel.agent_id})`;
      const send = () => window.Z9Core.sendUnlessLocked((extra) => window.Z9Core.postJson("/api/v56/rmm-agent/reboot", { agent_id: sel.agent_id, delay_sec: 60, ...extra }, rmmHeaders()));
      // A restart always asks for a fresh PIN / SSO sign-in, even if an earlier step-up is still valid.
      window.Z9StepUp.forget();
      if (!(await window.ensureRmmStepUp(label))) return;
      try {
        if (!(await send())) return;
        toast(t("epPageRebootQueued", "Restart queued: the endpoint restarts 60 seconds after its next check-in."));
        window.Z9StepUp.forget();
        renderCmdHistory(view, sel, 1);
      } catch (e) { toast(e.message, "err"); }
    });

    view.querySelector("#v78-rmm-safemode")?.addEventListener("click", async () => {
      const host = sel.hostname || sel.agent_id;
      const runSafeModeAction = async (act, closeFn) => {
        const msg = act === "enter"
          ? t("epPageSafeModeEnterConfirm", "Reboot {h} into Safe Mode with Networking? LANNOCAgent will be registered under SafeBoot\\Network and the host will restart in 15 seconds.").replace("{h}", host)
          : t("epPageSafeModeExitConfirm", "Exit Safe Mode on {h} and reboot back into Normal Windows mode in 15 seconds?").replace("{h}", host);
        if (!(await uiConfirm(msg))) return;
        window.Z9StepUp.forget();
        if (!(await window.ensureRmmStepUp(`${t("epPageSafeModeTitle", "Windows Safe Mode Maintenance")} (${host})`))) return;
        try {
          const sent = await fetchJson("/api/v56/rmm-agent/ops/safe-mode", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, action: act, delay_sec: 15 }),
          });
          if (closeFn) closeFn();
          toast(act === "enter"
            ? t("epPageSafeModeEnterQueued", "Safe Mode with Networking queued — endpoint will reboot in ~15 seconds.")
            : t("epPageSafeModeExitQueued", "Normal Boot restored — endpoint will reboot in ~15 seconds."));
          window.Z9StepUp.forget();
          renderCmdHistory(view, sel, 1);
          if (sent.command?.cmd_id) await followRmmToast(sel.agent_id, sent.command.cmd_id);
        } catch (e) { toast(e.message, "err"); }
      };
      // If the endpoint is already booted in Safe Mode, skip the modal and exit Safe Mode directly.
      if (sel?.telemetry?.safe_mode) {
        await runSafeModeAction("exit", null);
        return;
      }
      window.Z9UI.openModal({ title: `${t("epPageSafeModeTitle", "Windows Safe Mode Maintenance")} — ${host}`, icon: "shield", maxWidth: "480px", content: `<div style="display:flex;flex-direction:column;gap:12px">
        <p class="hint" style="margin:0;line-height:1.5">${esc(t("epPageSafeModeDesc", "Register LANNOCAgent under SafeBoot\\Network so this Windows host stays reachable in Safe Mode with Networking for maintenance (Remote Desktop, PowerShell, Files)."))}</p>
        <div style="display:flex;flex-direction:column;gap:8px">
          <button type="button" class="btn sm primary" data-sm-act="enter">${ico("refresh", 13)} ${esc(t("epPageSafeModeEnterBtn", "Reboot into Safe Mode (Networking)"))}</button>
          <button type="button" class="btn sm" data-sm-act="exit">${ico("check", 13)} ${esc(t("epPageSafeModeExitBtn", "Exit Safe Mode (Normal Boot)"))}</button>
        </div>
      </div>`, onMount: (bg, closeM) => bg.querySelectorAll("[data-sm-act]").forEach((btn) => {
        btn.addEventListener("click", () => runSafeModeAction(btn.getAttribute("data-sm-act"), closeM));
      }) });
    });

    view.querySelector("#v56-rmm-d-rev")?.addEventListener("click", async () => {
      const ok = await uiConfirm(t("epPageRevokeConfirm", "Revoke this agent's credentials? It will immediately lose access and require re-enrollment to reconnect."));
      if (!ok) return;
      try {
        await fetchJson("/api/v56/rmm-agent/revoke", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ agent_id: sel.agent_id, delete: false }),
        });
        toast(t("epPageRevokedToast", "Agent credentials revoked immediately."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelector("#v56-rmm-d-del")?.addEventListener("click", async () => {
      const isPend = !!sel.pending_uninstall;
      const ok = await uiConfirm((isPend
        ? t("epPageForceDelConfirm", "Force-remove this agent record from Z9 Control Center immediately (use if the computer is permanently offline)?")
        : t("epPageDelUninstConfirm", "Delete & Uninstall this agent? Z9 Control Center will send a signed uninstall command to remove the agent from the computer on its next check-in and delete the record."))
        + (sel.has_escrow_key ? `\n\n${t("epDelKeyWarn", "The saved BitLocker recovery key of this computer is deleted too. If its disk stays encrypted, show the key first and save it somewhere else.")}` : ""));
      if (!ok) return;
      try {
        const res = await fetchJson("/api/v56/rmm-agent/revoke", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ agent_id: sel.agent_id, delete: true, uninstall: !isPend, force_delete: isPend }),
        });
        toast(res.pending_uninstall
          ? t("epPageUninstQueuedToast", "Signed uninstall command queued — agent will self-remove on next check-in.")
          : t("epPageDeletedToast", "Agent record deleted."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    const setEpTab = (p) => {
      S.epTab = p;
      view.querySelectorAll("[data-ep-pane]").forEach((el) => { el.hidden = el.dataset.epPane !== p; });
      view.querySelectorAll("[data-ep-tab]").forEach((b) => b.setAttribute("aria-selected", b.dataset.epTab === p ? "true" : "false"));
    };
    view.querySelectorAll("[data-ep-tab]").forEach((b) => b.addEventListener("click", () => setEpTab(b.dataset.epTab)));
    view.querySelectorAll("[data-ep-act]").forEach((b) => b.addEventListener("click", () => {
      const act = b.dataset.epAct;
      if (act.startsWith("tab:")) setEpTab(act.slice(4));
      else if (act === "reboot") view.querySelector("#v68-rmm-reboot")?.click();
      else if (act === "agent-upd") view.querySelector("#v56-rmm-force-upd")?.click();
    }));
    if (!window.__epMoreBound) {
      window.__epMoreBound = true;
      document.addEventListener("click", (ev) => {
        document.querySelectorAll("details.ep-more[open]").forEach((d) => { if (!d.contains(ev.target)) d.open = false; });
      });
    }
    view.querySelector("#v75-rmm-refresh")?.addEventListener("click", async (ev) => {
      const b = ev.currentTarget;
      b.disabled = true;
      const busy = !!(S.opTrack && S.opTrack.agentId === sel.agent_id);
      if (!sel.capabilities?.remote_exec || sel.revoked) {
        // Read-only: the agent runs its own built-in scans when asked (agents with "report-now").
        if (!sel.revoked && (sel.features || []).includes("report-now") && hasRmmPerm("rmm_updates")) {
          try {
            await fetchJson("/api/v56/rmm-agent/ops/report-now", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
            toast(t("epPageRefreshQueued", "Asked the agent for fresh data. It arrives at its next check-in."));
            [8, 25, 60, 120].forEach((s) => setTimeout(() => redrawAgent(sel.agent_id), s * 1000));
          } catch (e) { toast(e.message, "err"); }
        } else if (!sel.revoked) {
          toast(t("epPageRefreshOldToast", "Reloaded. This agent is too old to report on request: update it to refresh its software inventory and update list."));
        }
        await renderRmmTabView(false);
        return;
      }
      // Both scans are queued as signed commands; each re-renders with fresh data when it finishes.
      let invId = "";
      if (hasRmmPerm("rmm_scripting") && !busy) {
        try { invId = (await fetchJson("/api/v56/rmm-agent/ops/inventory", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) })).command?.cmd_id || ""; }
        catch (e) { toast(e.message, "err"); }
      }
      let updId = "";
      if (hasRmmPerm("rmm_updates")) {
        try { const r = await fetchJson("/api/v56/rmm-agent/updates/scan", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) }); updId = r.cmd_id || r.command?.cmd_id || ""; }
        catch (e) { toast(e.message, "err"); }
      }
      if (invId || updId) toast(t("epPageRefreshQueued", "Asked the agent for fresh data. It arrives at its next check-in."));
      if (invId) trackRmmOp(sel.agent_id, invId, "inv");
      if (updId) trackRmmUpdates(sel.agent_id, updId, t("epPageScanningUpd", "Scanning endpoint for available updates..."));
      if (!invId && !updId) await renderRmmTabView(false);
    });
    wireOverview(view, sel);
    wireSmart(view);
    wireServices(view, sel);
    wireSecurity(view, sel);
    wireSettings(view, sel);
    wirePatching(view, sel);
    wireScripts(view, sel);
    wireSoftware(view, sel);
    wireActivity(view, sel);
    wireKnowledge(view, sel);
  }

  window.Z9RmmEndpointPage = { endpointPageHtml, wireEndpointPage };
})();
