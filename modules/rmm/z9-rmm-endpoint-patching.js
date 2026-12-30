/* Z9 Control Center — Tab of an endpoint: waiting updates, installing and blocking them. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.Z9Core;
  const { opStageText } = window.Z9RmmWords;
  const { S, hasRmmPerm, renderRmmTabView, rmmHeaders, uiConfirm } = window.Z9RmmStore;
  const { trackRmmUpdates } = window.Z9RmmCommands;
  const { paneHid } = window.Z9RmmFacts;

  function patchingPane(ep) {
    const { sel, tel, execOn } = ep;
    return `<div class="ep-pane" data-ep-pane="patching" ${paneHid("patching")}>
    ${(() => {
      const availUpd = tel.available_updates || [];
      const blockedSet = new Set(sel.blocked_updates || []);
      const secCnt = availUpd.filter((u) => !blockedSet.has(u.id) && (u.severity === "security" || u.severity === "critical")).length;
      const unblockedCnt = availUpd.filter((u) => !blockedSet.has(u.id)).length;
      const extraBlocked = (sel.blocked_updates || []).filter((bid) => !availUpd.some((u) => u.id === bid));
      const pmKnown = Array.isArray(sel.package_managers);
      const pmList = pmKnown ? sel.package_managers : [];
      const noPm = pmKnown && pmList.length === 0;
    const updBusy = S.updTrack?.agentId === sel.agent_id;
      return `<div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:8px" id="v56-rmm-upd-card">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            <strong style="font-size:13px">${ico("download", 14)} ${esc(t("epPatchUpdTitle", "Available Updates & Patch Management"))}</strong>
            ${!noPm ? `<span class="v24-pill ${unblockedCnt > 0 ? "warn" : "ok"}" style="font-size:10.5px">${unblockedCnt} ${esc(t("epPatchUpdAvailLbl", "available"))}</span>` : ""}
            ${secCnt > 0 ? `<span class="v24-pill err" style="font-size:10.5px">${secCnt} ${esc(t("epPatchUpdSecLbl", "security"))}</span>` : ""}
            ${blockedSet.size > 0 ? `<span class="badge" style="font-size:10.5px">${blockedSet.size} ${esc(t("epPatchUpdBlockedLbl", "blocked"))}</span>` : ""}
            ${pmList.map((pm) => `<span class="badge" style="font-size:10px;opacity:0.85">${esc(pm)}</span>`).join("")}
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="v56-rmm-upd-scan" ${!execOn || noPm || updBusy ? "disabled" : ""}>${ico("refresh", 12)} ${esc(t("epPatchUpdScanBtn", "Scan Updates"))}</button>
            <button type="button" class="btn xs primary" id="v56-rmm-upd-inst-sel" ${!execOn || !unblockedCnt || noPm || updBusy ? "disabled" : ""}>${ico("download", 12)} ${esc(t("epPatchUpdInstSelBtn", "Install Selected"))}</button>
            <button type="button" class="btn xs" id="v56-rmm-upd-inst-all" ${!execOn || noPm || updBusy ? "disabled" : ""}>${ico("download", 12)} ${esc(t("epPatchUpdInstAllBtn", "Install All Unblocked"))}</button>
          </div>
        </div>
        ${noPm ? `<div style="padding:10px 12px;border:1px solid rgba(245,158,11,0.45);border-radius:8px;background:rgba(245,158,11,0.1);color:var(--warn,#f59e0b);font-size:12px;display:flex;align-items:center;gap:8px">${ico("alert", 15)} <span>${esc(t("epPatchNoPmBanner", "No usable package managers found — patch management is not available on this endpoint."))}</span></div>` : ""}
        ${updBusy ? `<div role="status" aria-live="polite" style="display:flex;flex-direction:column;gap:5px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;background:var(--panel)">
      <span style="font-size:11.5px"><strong>${esc(S.updTrack.label)}</strong> · <span id="v56-rmm-upd-prog-stage">${esc(opStageText(S.updTrack.stage))}</span></span>
      <div class="v68-indet"><span></span></div>
    </div>` : ""}
    ${availUpd.length || extraBlocked.length ? `
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:11.5px">
            <label class="check-row" style="gap:5px"><input type="checkbox" id="v56-rmm-upd-selall" ${!unblockedCnt ? "disabled" : ""} /> ${esc(t("epPatchUpdSelAll", "Select all unblocked"))}</label>
            <input id="v56-rmm-upd-filter" type="search" placeholder="${esc(t("epPatchUpdFilterPh", "Filter packages or KBs..."))}" style="flex:1;min-width:150px;font-size:11.5px;padding:3px 8px" />
            ${tel.updates_scanned_at ? `<span class="hint" style="margin:0;font-size:10.5px">${esc(t("epPatchUpdScanned", "Last scanned"))}: ${esc((window.Z9I18n?.formatTs?.(tel.updates_scanned_at) ?? tel.updates_scanned_at.replace("T", " ").slice(0, 19)))}</span>` : ""}
          </div>
          <div id="v56-rmm-upd-list" style="display:flex;flex-direction:column;gap:4px;max-height:260px;overflow-y:auto">
            ${availUpd.map((u) => {
              const isBlk = blockedSet.has(u.id);
              const sevCls = (u.severity === "security" || u.severity === "critical") ? "err" : (u.severity === "important" ? "warn" : "");
              const verTxt = (u.current_version && u.available_version) ? `${u.current_version} → ${u.available_version}` : (u.available_version || "");
              return `<div class="v56-rmm-upd-row" data-upd-search="${esc((u.id + " " + u.name + " " + u.source + " " + u.severity).toLowerCase())}" style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:7px;background:var(--panel);font-size:11.5px;${isBlk ? "opacity:0.65" : ""}">
                <label style="display:flex;align-items:center;gap:7px;min-width:0;flex:1;cursor:${isBlk ? "default" : "pointer"}">
                  <input type="checkbox" class="v56-rmm-upd-cb" value="${esc(u.id)}" ${isBlk ? "disabled" : ""} />
                  <div style="min-width:0;flex:1">
                    <div style="display:flex;align-items:center;gap:5px;flex-wrap:wrap">
                      <strong style="word-break:break-word">${esc(u.name)}</strong>
                      ${u.name !== u.id ? `<code style="font-size:10.5px">${esc(u.id)}</code>` : ""}
                      ${sevCls ? `<span class="v24-pill ${sevCls}" style="font-size:9.5px">${esc({ security: t("epPatchUpdSecLbl", "security"), critical: t("commonSevCritical", "critical") }[u.severity] || t("rmmUpdImportant", "important"))}</span>` : ""}
                      <span class="badge" style="font-size:9.5px">${esc(u.source || "os")}</span>
                      ${isBlk ? `<span class="v24-pill warn" style="font-size:9.5px">${esc(t("epPatchUpdBlockedBadge", "Blocked"))}</span>` : ""}
                    </div>
                    ${verTxt ? `<div class="hint" style="margin:0;font-family:monospace;font-size:10.5px">${esc(verTxt)}</div>` : ""}
                  </div>
                </label>
                <div style="display:flex;gap:4px;flex-shrink:0">
                  ${!isBlk && execOn ? `<button type="button" class="btn xs primary v56-rmm-upd-one" data-uid="${esc(u.id)}">${esc(t("epPatchUpdInstallBtn", "Install"))}</button>` : ""}
                  <button type="button" class="btn xs v56-rmm-upd-blk" data-uid="${esc(u.id)}" data-blk="${isBlk ? "0" : "1"}">${esc(isBlk ? t("epPatchUpdUnblockBtn", "Unblock") : t("epPatchUpdBlockBtn", "Block"))}</button>
                </div>
              </div>`;
            }).join("")}
            ${extraBlocked.map((bid) => `<div class="v56-rmm-upd-row" data-upd-search="${esc(bid.toLowerCase())}" style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:7px;background:var(--panel);font-size:11.5px;opacity:0.7">
              <span><code>${esc(bid)}</code> <span class="v24-pill warn" style="font-size:9.5px">${esc(t("epPatchUpdBlockedBadge", "Blocked"))}</span></span>
              <button type="button" class="btn xs v56-rmm-upd-blk" data-uid="${esc(bid)}" data-blk="0">${esc(t("epPatchUpdUnblockBtn", "Unblock"))}</button>
            </div>`).join("")}
          </div>
        ` : `<div class="hint" style="margin:0">${esc(t("epPatchUpdEmpty", "No update list collected yet (or endpoint is up to date). Click Scan Updates to query available OS/package updates."))}</div>`}
        <div style="border-top:1px solid var(--border);padding-top:8px;margin-top:2px;display:flex;align-items:center;justify-content:flex-start;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v77-pm-info-btn" title="${esc(t("epPatchPmSupportBtn", "Supported package managers"))}">${ico("info", 12)} ${esc(t("epPatchPmSupportBtn", "Supported package managers"))}</button>
          ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v78-patch-appstore" ${!execOn ? "disabled" : ""}>${ico("box", 12)} ${esc(t("epPatchAppStoreBtn", "Install 3rd-Party Apps"))}</button>` : ""}
        </div>
      </div>`;
    })()}
    </div>`;
  }

  function wirePatching(view, sel) {
    view.querySelector("#v77-pm-info-btn")?.addEventListener("click", () => {
      const pmKnown = Array.isArray(sel?.package_managers);
      const pmList = pmKnown ? sel.package_managers : [];
      window.Z9UI.openModal({ title: t("epPatchPmSupportTitle", "Supported Package Managers"), icon: "info", maxWidth: "520px", content: `<div style="display:flex;flex-direction:column;gap:10px">
        ${pmKnown ? `<div style="font-size:12px;padding:8px 10px;border-radius:8px;border:1px solid var(--border);background:var(--panel2)">
          <strong>${esc(t("epPatchPmDetectedLbl", "Detected on this endpoint"))}:</strong>
          ${pmList.length ? pmList.map((p) => `<span class="badge" style="margin-inline-start:4px">${esc(p)}</span>`).join("") : `<span style="color:var(--warn,#f59e0b);margin-inline-start:4px">${esc(t("epPatchPmNoneDetected", "None — patch management is not available"))}</span>`}
        </div>` : ""}
        <div style="display:flex;flex-direction:column;gap:8px;font-size:12px;line-height:1.45">
          <div><strong>Linux</strong>: <code>apt</code> / <code>dpkg</code> (Debian, Ubuntu, Raspberry Pi OS), <code>dnf</code> / <code>yum</code> / <code>rpm</code> (Fedora, RHEL, Rocky, Alma, CentOS), <code>zypper</code> (openSUSE / SLES), <code>apk</code> (Alpine), <code>pacman</code> (Arch, Manjaro, SteamOS), <code>flatpak</code>, <code>snap</code></div>
          <div><strong>Windows</strong>: Windows Update (WUA), <code>winget</code> &amp; Chocolatey (<code>choco</code>)</div>
          <div><strong>macOS</strong>: <code>softwareupdate</code> &amp; Homebrew (<code>brew</code>)</div>
        </div>
        <p class="hint" style="margin:0;font-size:11px">${esc(t("epPatchPmSupportHint", "If a Linux device uses an unsupported or read-only embedded distribution without any of the package managers above, patch management is automatically disabled for that endpoint."))}</p>
      </div>` });
    });
    view.querySelector("#v56-rmm-upd-selall")?.addEventListener("change", (ev) => {
      const chk = !!ev.target.checked;
      view.querySelectorAll(".v56-rmm-upd-cb:not(:disabled)").forEach((cb) => {
        const row = cb.closest(".v56-rmm-upd-row");
        if (!row || row.style.display !== "none") cb.checked = chk;
      });
    });
    view.querySelector("#v56-rmm-upd-filter")?.addEventListener("input", (ev) => {
      const q = String(ev.target.value || "").trim().toLowerCase();
      view.querySelectorAll(".v56-rmm-upd-row").forEach((row) => {
        const hay = row.dataset.updSearch || "";
        row.style.display = (!q || hay.includes(q)) ? "flex" : "none";
      });
    });
    view.querySelector("#v56-rmm-upd-scan")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v56/rmm-agent/updates/scan", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ agent_id: sel.agent_id }),
        });
        trackRmmUpdates(sel.agent_id, r.cmd_id || r.command?.cmd_id, t("epPageScanningUpd", "Scanning endpoint for available updates..."));
      } catch (e) { toast(e.message, "err"); }
    });
    const dispatchUpdInstall = async (ids, allUnblocked = false) => {
      try {
        const r = await fetchJson("/api/v56/rmm-agent/updates/install", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ agent_id: sel.agent_id, update_ids: ids, install_all_unblocked: allUnblocked }),
        });
        trackRmmUpdates(sel.agent_id, r.cmd_id || r.command?.cmd_id, t("epPatchInstallingUpd", "Installing selected updates (re-scans automatically when finished)..."));
      } catch (e) { toast(e.message, "err"); }
    };
    view.querySelector("#v56-rmm-upd-inst-sel")?.addEventListener("click", () => {
      const ids = Array.from(view.querySelectorAll(".v56-rmm-upd-cb:checked")).map((cb) => cb.value);
      if (!ids.length) { toast(t("epPatchUpdPickOne", "Select at least one update first."), "err"); return; }
      dispatchUpdInstall(ids, false);
    });
    view.querySelector("#v56-rmm-upd-inst-all")?.addEventListener("click", async () => {
      const ok = await uiConfirm(t("epPatchUpdInstAllConfirm", "Install all unblocked updates on this endpoint?"));
      if (ok) dispatchUpdInstall([], true);
    });
    view.querySelectorAll(".v56-rmm-upd-one").forEach((btn) => {
      btn.addEventListener("click", () => dispatchUpdInstall([btn.dataset.uid], false));
    });
    view.querySelectorAll(".v56-rmm-upd-blk").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const blk = btn.dataset.blk === "1";
          await fetchJson("/api/v56/rmm-agent/updates/block", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, update_id: btn.dataset.uid, blocked: blk }),
          });
          toast(blk ? t("epPatchUpdBlockedToast", "Update blocked for this endpoint.") : t("epPatchUpdUnblockedToast", "Update unblocked."));
          renderRmmTabView(false);
        } catch (e) { toast(e.message, "err"); }
      });
    });
    view.querySelector("#v78-patch-appstore")?.addEventListener("click", () => window.Z9DeepControl.open("apps", sel.agent_id));
  }

  window.Z9RmmPatching = { patchingPane, wirePatching };
})();
