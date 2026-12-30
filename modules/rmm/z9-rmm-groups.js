/* Z9 Control Center — The tab with asset groups and scheduled runs. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.Z9Core;
  const { lastRunText, osLabel, runTypeLabel } = window.Z9RmmWords;
  const { S, deleteWithQuestion, pauseOrResume, renderRmmTabView, rmmHeaders } = window.Z9RmmStore;

  function groupsHtml() {
    const { agents, scripts } = S;
    const grpCards = S.groups.length
      ? S.groups.map((g) => `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;font-size:12px">
          <div>
            <strong>${esc(g.name)}</strong> <span class="v24-pill ok" style="font-size:10.5px;margin-inline-start:4px">${Number(g.member_count || 0)} ${esc(t("rmmGrpAssetsWord", "asset(s)"))}</span>
            ${g.os_filter ? `<span class="badge" style="font-size:10px;margin-inline-start:4px">${esc(osLabel(g.os_filter))}</span>` : ""}
            ${g.site_filter ? `<span class="badge" style="font-size:10px;margin-inline-start:4px">${esc(t("commonSite", "Site"))}: ${esc(g.site_filter)}</span>` : ""}
            ${Array.isArray(g.fim_paths) && g.fim_paths.length ? `<span class="badge" style="font-size:10px;margin-inline-start:4px">FIM: ${g.fim_paths.length}</span>` : ""}
            ${g.description ? `<div class="hint" style="margin:2px 0 0">${esc(g.description)}</div>` : ""}
          </div>
          <div style="display:flex;gap:6px">
            <button type="button" class="btn xs" data-grp-fim="${esc(g.id)}" title="${esc(t("rmmGrpFimTip", "Hash critical config files (/etc/ssh/sshd_config, authorized_keys, hosts) and alert on changes"))}">${ico("shield", 11)} FIM</button>
            <button type="button" class="btn xs" data-grp-del="${esc(g.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("commonRmmDelete", "Delete"))}</button>
          </div>
        </div>`).join("")
      : `<div class="hint" style="padding:10px;border:1px dashed var(--border);border-radius:8px">${esc(t("rmmGrpNoGroups", "No asset groups created yet. Bundle Windows servers, Pi clusters, or sites below to run scripts & flows across multiple machines at once."))}</div>`;

    const schCards = S.scheds.length
      ? S.scheds.map((s) => {
          let patchSummary = "";
          if (s.run_type === "patch" && s.patch_policy) {
            const p = s.patch_policy;
            const winEx = [];
            if (p.win_exclude_service_packs) winEx.push(t("rmmGrpPatchExSP", "Exclude Service Packs"));
            if (p.win_exclude_feature_updates) winEx.push(t("rmmGrpPatchExFeat", "Exclude Feature Updates"));
            if (p.win_exclude_drivers) winEx.push(t("rmmGrpPatchExDrv", "Exclude Driver Updates"));
            if (p.win_exclude_firmware) winEx.push(t("rmmGrpPatchExFW", "Exclude Firmware / BIOS"));
            if (p.win_exclude_previews) winEx.push(t("rmmGrpPatchExPrev", "Exclude Preview / Optional"));
            if ((p.win_exclude_kbs || []).length) winEx.push(`− ${p.win_exclude_kbs.join(", ")}`);
            const linEx = [p.linux_mode === "security_only" ? t("rmmGrpPatchLinSec", "Security updates only") : t("rmmGrpPatchLinAll", "All non-blocked upgrades")];
            if (p.linux_exclude_kernel) linEx.push(t("rmmGrpPatchExKernel", "Exclude kernel packages"));
            if ((p.linux_exclude_packages || []).length) linEx.push(`− ${p.linux_exclude_packages.join(", ")}`);
            patchSummary = `<div class="hint" style="margin:2px 0 0;font-size:11px">${winEx.length ? `Windows: ${esc(winEx.join(" · "))}<br>` : ""}Linux: ${esc(linEx.join(" · "))}${p.rolling ? ` · <span class="badge" style="font-size:10px">${esc(t("rmmGrpRollingLbl", "Rolling (one at a time)"))}</span>` : ""}</div>`;
          }
          const tgt = s.target_type === "group" ? S.groups.find((g) => g.id === s.target_id)?.name : agents.find((a) => a.agent_id === s.target_id)?.hostname;
          return `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;font-size:12px">
          <div style="flex:1;min-width:220px">
            <span class="v24-pill ${s.enabled ? "ok" : ""}" style="font-size:10px;margin-inline-end:6px">${esc(s.enabled ? t("rmmGrpSchActive", "Active") : t("rmmGrpSchPaused", "Paused"))}</span>
            <strong>${esc(s.name)}</strong> · <span class="badge" style="font-size:10px">${esc(runTypeLabel(s.run_type))}</span> → <strong>${esc(tgt || t("rmmGrpSchedGone", "The group or endpoint no longer exists."))}</strong> · ${esc(t("rmmGrpEveryMin", "every {n} min").replace("{n}", String(Number(s.interval_min))))}
            ${s.enabled && s.next_run_ts ? `<div class="hint" style="margin:2px 0 0">${esc(t("rmmGrpNextRun", "Next run"))}: ${esc(window.Z9I18n?.formatTs?.(Number(s.next_run_ts) * 1000) || new Date(Number(s.next_run_ts) * 1000).toLocaleString())}</div>` : ""}
            ${patchSummary}
            ${s.last_run_at ? `<div class="hint" style="margin:2px 0 0">${esc(t("rmmGrpLastRun", "Last run"))}: ${esc(window.Z9I18n?.formatTs?.(s.last_run_at) || s.last_run_at)} — ${esc(lastRunText(s))}</div>` : ""}
          </div>
          <div style="display:flex;gap:6px">
            <button type="button" class="btn xs primary" data-sch-run="${esc(s.id)}">${ico("play", 11)} ${esc(t("rmmGrpRunNowBtn", "Run Now"))}</button>
            <button type="button" class="btn xs" data-sch-pause="${esc(s.id)}">${esc(s.enabled ? t("rmmGrpPlPause", "Pause") : t("rmmGrpResume", "Resume"))}</button>
            <button type="button" class="btn xs" data-sch-del="${esc(s.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("commonRmmDelete", "Delete"))}</button>
          </div>
        </div>`;
        }).join("")
      : `<div class="hint" style="padding:10px;border:1px dashed var(--border);border-radius:8px">${esc(t("rmmGrpNoScheds", "No scheduled script or flow runs yet."))}</div>`;

    return `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:14px;align-items:start">
        <div class="settings-card" style="margin:0;gap:10px">
          <h3 style="margin:0;display:inline-flex;align-items:center">${ico("layers", 15)} ${esc(t("rmmGrpTitle", "Asset Groups (Bundle Endpoints)"))}</h3>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px">
            <input id="v56-grp-name" type="text" placeholder="${esc(t("rmmGrpNamePh", "Group name (e.g. Pi Cluster)"))}" />
            <select id="v56-grp-cust">
              <option value="">${esc(t("commonMspAllCusts", "All Customers"))}</option>
              ${S.customers.map((c) => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join("")}
            </select>
            <select id="v56-grp-role">
              <option value="">${esc(t("rmmGrpOnbAnyRole", "Any Role"))}</option>
              <option value="server">${esc(t("rmmGrpRoleServer", "Server"))}</option>
              <option value="workstation">${esc(t("rmmGrpRoleWorkstation", "Workstation"))}</option>
            </select>
            <select id="v56-grp-os">
              <option value="">${esc(t("rmmGrpAnyOs", "Any OS (manual pick)"))}</option>
              <option value="linux">Linux</option>
              <option value="windows">Windows</option>
              <option value="macos">macOS</option>
            </select>
            <input id="v56-grp-site" type="text" placeholder="${esc(t("rmmGrpSiteOptPh", "Site filter (optional)"))}" />
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:6px;max-height:110px;overflow-y:auto">
            ${agents.filter((a) => !a.revoked).map((a) => `<label class="check-row" style="padding:4px 8px;border:1px solid var(--border);border-radius:6px;background:var(--panel2);font-size:11.5px"><input type="checkbox" class="v56-grp-ag-cb" value="${esc(a.agent_id)}" /> ${esc(a.hostname)}</label>`).join("")}
          </div>
          <button type="button" class="btn xs primary" id="v56-grp-save">${ico("save", 12)} ${esc(t("rmmGrpSaveGrpBtn", "Create Asset Group"))}</button>
          <div style="display:flex;flex-direction:column;gap:6px">${grpCards}</div>
        </div>

        <div class="settings-card" style="margin:0;gap:10px">
          <h3 style="margin:0;display:inline-flex;align-items:center">${ico("clock", 15)} ${esc(t("rmmGrpSchedTitle", "Scheduled Script & Flow Runs (Assets & Groups)"))}</h3>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px">
            <input id="v56-sch-name" type="text" placeholder="${esc(t("rmmGrpSchedNamePh", "Schedule name"))}" />
            <select id="v56-sch-target">
              <optgroup label="${esc(t("rmmGrpTitle", "Asset Groups"))}">
                ${S.groups.map((g) => `<option value="group:${esc(g.id)}">${esc(g.name)} (${g.member_count})</option>`).join("")}
              </optgroup>
              <optgroup label="${esc(t("rmmGrpSubEndpoints", "Endpoints"))}">
                ${agents.filter((a) => !a.revoked).map((a) => `<option value="agent:${esc(a.agent_id)}">${esc(a.hostname)}</option>`).join("")}
              </optgroup>
            </select>
            <select id="v56-sch-type">
              <option value="script">${esc(t("rmmGrpRunScriptOpt", "Signed Script"))}</option>
              <option value="flow">${esc(t("rmmGrpRunFlowOpt", "Automation Flow"))}</option>
              <option value="patch">${esc(t("rmmGrpRunPatchOpt", "OS Update / Patch Policy"))}</option>
            </select>
            <select id="v56-sch-int">
              <option value="15">${esc(t("rmmGrpInt15", "Every 15 min"))}</option>
              <option value="60">${esc(t("rmmGrpInt60", "Hourly"))}</option>
              <option value="360">${esc(t("rmmGrpInt360", "Every 6 hours"))}</option>
              <option value="1440" selected>${esc(t("rmmGrpInt1440", "Daily"))}</option>
              <option value="10080">${esc(t("rmmGrpInt10080", "Weekly"))}</option>
            </select>
            <label class="hint" style="display:inline-flex;align-items:center;gap:4px;margin:0" title="${esc(t("rmmGrpFirstRunTitle", "Time of the first run, in your own time zone. Empty: one interval after saving."))}">${esc(t("rmmGrpFirstRunLbl", "First run at"))} <input type="time" id="v56-sch-at" style="width:110px" /></label>
          </div>
          <div id="v56-sch-script-box" style="display:flex;flex-direction:column;gap:6px">
            <div style="display:flex;gap:6px">
              <select id="v56-sch-lib" style="flex:1">
                <option value="">${esc(t("rmmGrpSelectLib", "— Load Remediation Template —"))}</option>
                ${scripts.map((s) => `<option value="${esc(s.id)}">[${esc(s.os)}] ${esc(s.name)}</option>`).join("")}
              </select>
              <select id="v56-sch-shell" style="width:130px">
                <option value="bash">Bash</option>
                <option value="powershell">PowerShell</option>
              </select>
            </div>
            <textarea id="v56-sch-script" rows="2" placeholder="uptime && df -h /" style="font-family:monospace;font-size:11.5px"></textarea>
          </div>
          <div id="v56-sch-flow-box" style="display:none">
            <select id="v56-sch-flow" style="width:100%">
              ${S.flows.map((fl) => `<option value="${esc(fl.id)}">${esc(fl.name || fl.id)}</option>`).join("") || `<option value="">${esc(t("rmmGrpNoFlows", "No saved flows"))}</option>`}
            </select>
          </div>
          <div id="v56-sch-patch-box" style="display:none;flex-direction:column;gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel);font-size:11.5px">
            <div style="font-weight:700">${esc(t("rmmGrpPatchWinHead", "Windows Update Exclusions"))}</div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:5px">
              <label class="check-row"><input type="checkbox" id="v56-pp-sp" checked /> ${esc(t("rmmGrpPatchExSP", "Exclude Service Packs"))}</label>
              <label class="check-row"><input type="checkbox" id="v56-pp-feat" checked /> ${esc(t("rmmGrpPatchExFeat", "Exclude Feature Updates"))}</label>
              <label class="check-row"><input type="checkbox" id="v56-pp-drv" checked /> ${esc(t("rmmGrpPatchExDrv", "Exclude Driver Updates"))}</label>
              <label class="check-row"><input type="checkbox" id="v56-pp-fw" checked /> ${esc(t("rmmGrpPatchExFW", "Exclude Firmware / BIOS"))}</label>
              <label class="check-row"><input type="checkbox" id="v56-pp-prev" checked /> ${esc(t("rmmGrpPatchExPrev", "Exclude Preview / Optional"))}</label>
              <label class="check-row"><input type="checkbox" id="v56-pp-wrb" /> ${esc(t("rmmGrpPatchAutoReboot", "Auto-reboot if required"))}</label>
            </div>
            <input id="v56-pp-kbs" type="text" placeholder="${esc(t("rmmGrpPatchExKbsPh", "Exclude specific KBs (comma-separated, e.g. KB5044284, KB5039212)"))}" style="font-family:monospace;font-size:11px" />
            <div style="font-weight:700;margin-top:2px">${esc(t("rmmGrpPatchLinHead", "Linux Patch Settings (APT / RPM / APK / Zypper)"))}</div>
            <div class="hint" style="margin:0;font-size:11px">${esc(t("rmmGrpPatchLinSupport", "Supported: APT (Debian 11/12/13, Ubuntu 20.04/22.04/24.04 LTS, Raspberry Pi OS) · RPM/DNF/YUM (RHEL 8/9, Rocky, Alma, Fedora, CentOS Stream) · APK (Alpine 3.x) · Zypper (openSUSE/SLES)."))}</div>
            <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
              <select id="v56-pp-lmode" style="min-width:190px">
                <option value="all">${esc(t("rmmGrpPatchLinAll", "All non-blocked upgrades"))}</option>
                <option value="security_only">${esc(t("rmmGrpPatchLinSec", "Security updates only"))}</option>
              </select>
              <label class="check-row"><input type="checkbox" id="v56-pp-lkern" /> ${esc(t("rmmGrpPatchExKernel", "Exclude kernel packages"))}</label>
              <label class="check-row"><input type="checkbox" id="v56-pp-lrb" /> ${esc(t("rmmGrpPatchAutoReboot", "Auto-reboot if required"))}</label>
            </div>
            <input id="v56-pp-lpkgs" type="text" placeholder="${esc(t("rmmGrpPatchExPkgsPh", "Exclude specific Linux packages (comma-separated, e.g. docker-ce, nginx)"))}" style="font-family:monospace;font-size:11px" />
            <label class="check-row" style="margin-top:2px" title="${esc(t("rmmGrpRollingTip", "Run on one endpoint at a time and wait for it to check back in healthy before moving to the next."))}"><input type="checkbox" id="v56-pp-rolling" /> ${esc(t("rmmGrpRollingPolicyLbl", "Rolling execution (one endpoint at a time, wait for healthy check-in)"))}</label>
            <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:2px">
              <label class="check-row" style="margin:0"><input type="checkbox" id="v56-pp-wake" /> ${esc(t("rmmGrpWakeBeforePatchLbl", "Wake offline hosts (WoL) before patching"))}</label>
              <label style="display:inline-flex;align-items:center;gap:5px;font-size:11.5px;margin:0">
                <span>${esc(t("rmmGrpAfterPatchLbl", "After patching:"))}</span>
                <select id="v56-pp-after" style="font-size:11.5px;padding:2px 6px">
                  <option value="">${esc(t("rmmGrpAfterPatchKeep", "Keep awake"))}</option>
                  <option value="sleep">${esc(t("rmmGrpAfterPatchSleep", "Sleep"))}</option>
                  <option value="shutdown">${esc(t("rmmGrpAfterPatchShutdown", "Shut down"))}</option>
                </select>
              </label>
            </div>
          </div>
          <button type="button" class="btn xs primary" id="v56-sch-save">${ico("save", 12)} ${esc(t("rmmGrpSaveSchedBtn", "Save Schedule"))}</button>
          <div style="display:flex;flex-direction:column;gap:6px">${schCards}</div>
        </div>
      </div>
    `;
  }

  function wireGroups(view) {
    const { scripts } = S;
    view.querySelector("#v56-grp-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v56/rmm-agent/groups/save", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({
            name: view.querySelector("#v56-grp-name")?.value || "",
            customer_id: view.querySelector("#v56-grp-cust")?.value || "",
            role_filter: view.querySelector("#v56-grp-role")?.value || "",
            os_filter: view.querySelector("#v56-grp-os")?.value || "",
            site_filter: view.querySelector("#v56-grp-site")?.value || "",
            agent_ids: Array.from(view.querySelectorAll(".v56-grp-ag-cb:checked")).map((c) => c.value),
          }),
        });
        toast(t("rmmDeployGrpSavedToast", "Asset group saved."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelectorAll("[data-grp-fim]").forEach((b) => {
      b.addEventListener("click", () => {
        const gid = b.getAttribute("data-grp-fim") || "";
        const grp = S.groups.find((x) => x.id === gid);
        if (!grp) return;
        const curPaths = Array.isArray(grp.fim_paths) ? grp.fim_paths : [];
        window.Z9UI.openModal({ title: `${t("rmmGrpFimModalTitle", "File Integrity Monitor (FIM)")} — ${grp.name}`, icon: "shield", maxWidth: "540px", content: `<div style="display:flex;flex-direction:column;gap:12px">
          <p class="hint" style="margin:0;font-size:11.5px">${esc(t("rmmGrpFimGrpHint", "Endpoints in this Asset Group inherit these watched file paths unless they have their own per-device override."))}</p>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span><strong>${esc(t("rmmGrpFimPathsLbl", "Monitored files (one absolute path per line, max 20)"))}</strong></span>
            <textarea id="v78-gfim-paths" rows="6" placeholder="/etc/ssh/sshd_config&#10;/etc/hosts" style="font-family:monospace;font-size:11.5px;width:100%;box-sizing:border-box">${esc(curPaths.join("\n"))}</textarea>
          </label>
          <div style="display:flex;justify-content:flex-end;gap:8px">
            <button type="button" class="btn xs" id="v78-gfim-c">${esc(t("cancelBtn", "Cancel"))}</button>
            <button type="button" class="btn xs primary" id="v78-gfim-save">${ico("save", 12)} ${esc(t("rmmGrpFimSaveBtn", "Save Watchlist"))}</button>
          </div>
        </div>`, onMount: (bg, closeM) => {
        bg.querySelector("#v78-gfim-c")?.addEventListener("click", closeM);
        bg.querySelector("#v78-gfim-save")?.addEventListener("click", async () => {
          try {
            const paths = String(bg.querySelector("#v78-gfim-paths")?.value || "").split(/\r?\n/).map((s) => s.trim()).filter(Boolean).slice(0, 20);
            await fetchJson("/api/v56/rmm-agent/ops/fim-paths", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ group_id: gid, paths }) });
            closeM();
            toast(t("rmmGrpFimSavedToast", "FIM watchlist saved."), "ok");
            renderRmmTabView(false);
          } catch (e) { toast(e.message, "err"); }
        });
        } });
      });
    });
    view.querySelectorAll("[data-grp-del]").forEach((b) => {
      b.addEventListener("click", async () => {
        deleteWithQuestion("groups", S.groups, b.getAttribute("data-grp-del"), "rmmGrpDelGrpQ", "Delete the group {name}? Schedules aimed at it are paused.");
      });
    });
    view.querySelector("#v56-sch-type")?.addEventListener("change", (ev) => {
      const val = ev.target.value;
      const sb = view.querySelector("#v56-sch-script-box");
      const fb = view.querySelector("#v56-sch-flow-box");
      const pb = view.querySelector("#v56-sch-patch-box");
      if (sb) sb.style.display = val === "script" ? "flex" : "none";
      if (fb) fb.style.display = val === "flow" ? "block" : "none";
      if (pb) pb.style.display = val === "patch" ? "flex" : "none";
    });
    view.querySelector("#v56-sch-lib")?.addEventListener("change", (ev) => {
      const found = scripts.find((s) => s.id === ev.target.value);
      if (found) {
        const ta = view.querySelector("#v56-sch-script");
        const sh = view.querySelector("#v56-sch-shell");
        if (ta) ta.value = found.script || "";
        if (sh && found.shell) sh.value = found.shell;
      }
    });
    view.querySelector("#v56-sch-save")?.addEventListener("click", async () => {
      const rawTgt = String(view.querySelector("#v56-sch-target")?.value || "");
      const [ttype, tid] = rawTgt.split(":", 2);
      const runType = view.querySelector("#v56-sch-type")?.value || "script";
      const patchPolicy = runType === "patch" ? {
        win_exclude_service_packs: !!view.querySelector("#v56-pp-sp")?.checked,
        win_exclude_feature_updates: !!view.querySelector("#v56-pp-feat")?.checked,
        win_exclude_drivers: !!view.querySelector("#v56-pp-drv")?.checked,
        win_exclude_firmware: !!view.querySelector("#v56-pp-fw")?.checked,
        win_exclude_previews: !!view.querySelector("#v56-pp-prev")?.checked,
        win_exclude_kbs: String(view.querySelector("#v56-pp-kbs")?.value || ""),
        win_auto_reboot: !!view.querySelector("#v56-pp-wrb")?.checked,
        linux_mode: view.querySelector("#v56-pp-lmode")?.value || "all",
        linux_exclude_kernel: !!view.querySelector("#v56-pp-lkern")?.checked,
        linux_exclude_packages: String(view.querySelector("#v56-pp-lpkgs")?.value || ""),
        linux_auto_reboot: !!view.querySelector("#v56-pp-lrb")?.checked,
        rolling: !!view.querySelector("#v56-pp-rolling")?.checked,
        wake_before_patch: !!view.querySelector("#v56-pp-wake")?.checked,
        shutdown_after_patch: String(view.querySelector("#v56-pp-after")?.value || ""),
      } : null;
      const schLabel = `${t("commonPermScript", "Script Runner")} (${view.querySelector("#v56-sch-name")?.value || ""})`;
      if (runType === "script" && !(await window.ensureRmmStepUp(schLabel, "/api/v56/rmm-agent/schedules/save"))) return;
      try {
        await fetchJson("/api/v56/rmm-agent/schedules/save", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({
            name: view.querySelector("#v56-sch-name")?.value || "",
            target_type: ttype || "group",
            target_id: tid || "",
            run_type: runType,
            interval_min: Number(view.querySelector("#v56-sch-int")?.value || 1440),
            first_run_ts: (() => {
              const v = view.querySelector("#v56-sch-at")?.value || "";
              if (!/^\d{2}:\d{2}$/.test(v)) return 0;
              const d = new Date(); d.setHours(Number(v.slice(0, 2)), Number(v.slice(3)), 0, 0);
              if (d.getTime() <= Date.now()) d.setDate(d.getDate() + 1);
              return Math.floor(d.getTime() / 1000);
            })(),
            shell: view.querySelector("#v56-sch-shell")?.value || "bash",
            script: view.querySelector("#v56-sch-script")?.value || "",
            flow_id: view.querySelector("#v56-sch-flow")?.value || "",
            patch_policy: patchPolicy,
            enabled: true,
          }),
        });
        toast(t("rmmGrpSchedSavedToast", "Scheduled RMM run saved."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelectorAll("[data-sch-run]").forEach((b) => {
      b.addEventListener("click", async () => {
        const sch = (S.scheds || []).find((s) => s.id === b.getAttribute("data-sch-run"));
        if (sch?.run_type === "script" && !(await window.ensureRmmStepUp(`${t("commonPermScript", "Script Runner")} (${sch.name || ""})`, "/api/v56/rmm-agent/schedules/run-now"))) return;
        try {
          const res = await fetchJson("/api/v56/rmm-agent/schedules/run-now", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ id: b.getAttribute("data-sch-run") }) });
          toast(window.Z9Core.serverText(res.summary_key, res.summary || t("rmmGrpExecuted", "Started"), res.summary_params));
        } catch (e) { toast(e.message, "err"); }
        renderRmmTabView(false);
      });
    });
    view.querySelectorAll("[data-sch-del]").forEach((b) => {
      b.addEventListener("click", async () => {
        deleteWithQuestion("schedules", S.scheds, b.getAttribute("data-sch-del"), "rmmGrpDelQ", "Delete {name}?");
      });
    });
    view.querySelectorAll("[data-sch-pause]").forEach((b) => b.addEventListener("click", () => pauseOrResume("schedules", S.scheds, b.dataset.schPause)));
  }

  window.Z9RmmGroups = { groupsHtml, wireGroups };
})();
