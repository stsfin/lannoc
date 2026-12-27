/* Z9 Control Center — Tab of an endpoint: watched files, administrator accounts, registry and isolation. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.LanMapCore;
  const { fimDiffText, fimKindText, opStageText, taskTime } = window.LanMapRmmWords;
  const { hasRmmPerm, reloadRmmPage, renderRmmTabView, rmmHeaders } = window.LanMapRmmStore;
  const { followRmmToast } = window.LanMapRmmCommands;
  const { paneHid } = window.LanMapRmmFacts;

  function securityPane(ep) {
    const { sel, execOn } = ep;
    return `<div class="ep-pane" data-ep-pane="security" ${paneHid("security")}>${(() => {
      const effPaths = Array.isArray(sel.fim_effective_paths) && sel.fim_effective_paths.length
        ? sel.fim_effective_paths
        : (Array.isArray(sel.fim_default_paths) ? sel.fim_default_paths : []);
      const baseObj = (sel.fim_baseline && typeof sel.fim_baseline === "object") ? sel.fim_baseline : {};
      const driftList = Array.isArray(sel.fim_events) ? sel.fim_events : [];
      const driftMap = new Map(driftList.map((e) => [String(e.path || ""), e]));
      const allFiles = Array.from(new Set([...effPaths, ...Object.keys(baseObj), ...driftList.map((e) => String(e.path || "")).filter(Boolean)]));
      const srcBadge = sel.fim_paths_source === "group"
        ? `<span class="badge" style="font-size:10px">${esc(t("v78FimSrcGroup", "Inherited from Asset Group"))}</span>`
        : sel.fim_paths_source === "endpoint"
          ? `<span class="v24-pill ok" style="font-size:10px">${esc(t("v78FimSrcCustom", "Custom on this endpoint"))}</span>`
          : `<span class="badge" style="font-size:10px">${esc(t("v78FimSrcDefault", "OS defaults"))}</span>`;
      const rows = allFiles.map((fp) => {
        const dr = driftMap.get(fp);
        const bm = baseObj[fp];
        const stHtml = dr
          ? `<span class="v24-pill err" style="font-size:10px">${esc(fimKindText(dr))}</span>`
          : (sel.fim_unreadable || []).includes(fp)
            ? `<span class="v24-pill warn" style="font-size:10px">${esc(t("v90FimUnreadable", "Cannot be read"))}</span>`
          : bm?.missing
            ? `<span class="badge" style="font-size:10px">${esc(t("v90SvcMissing", "Not on this endpoint"))}</span>`
          : bm
            ? `<span class="v24-pill ok" style="font-size:10px">OK</span>`
            : `<span class="badge" style="font-size:10px">${esc(t("v78FimStUnscanned", "Unscanned"))}</span>`;
        const hash = dr?.new_sha256 || bm?.sha256 || "";
        const ts = dr?.detected_at || bm?.updated_at || "";
        return `<tr>
          <td style="font-family:monospace;font-size:11.5px">${esc(fp)}</td>
          <td>${stHtml}</td>
          <td style="font-family:monospace;font-size:11px;color:var(--muted)">${hash ? `${esc(String(hash).slice(0, 16))}…` : "—"}</td>
          <td style="font-size:11px;color:var(--muted);white-space:nowrap">${ts ? esc(window.LanMapI18n?.formatTs?.(ts) || String(ts).slice(0, 19).replace("T", " ")) : "—"}</td>
        </tr>`;
      }).join("");
      return `<div class="ep-sec" style="display:flex;flex-direction:column;gap:10px">
        <div class="ep-sec-h" style="flex-wrap:wrap;gap:6px">
          ${ico("shield", 14)} ${esc(t("v78FimModalTitle", "File Integrity Monitor (FIM)"))} ${srcBadge}
          <div style="margin-left:auto;display:flex;gap:6px;flex-wrap:wrap">
            ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v78-sec-fim-edit" ${!execOn ? "disabled" : ""}>${ico("edit", 11)} ${esc(t("v78FimEditBtn", "Edit Watchlist"))}</button>` : ""}
            ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs primary" id="v78-sec-fim-scan" ${!execOn ? "disabled" : ""}>${ico("refresh", 11)} ${esc(t("v78FimBtn", "FIM Check"))}</button>` : ""}
            ${driftList.length && hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs" id="v78-sec-fim-accept">${esc(t("v78FimAcceptBtn", "Accept Baseline"))}</button>` : ""}
          </div>
        </div>
        <div style="overflow-x:auto;border:1px solid var(--border);border-radius:8px">
          <table class="inv-table" style="font-size:12px">
            <thead><tr>
              <th>${esc(t("v78FimColFile", "Monitored File"))}</th>
              <th>${esc(t("v78FimColStatus", "Status"))}</th>
              <th>SHA-256</th>
              <th>${esc(t("v74AppsScanned", "Last scan"))}</th>
            </tr></thead>
            <tbody>${rows || `<tr><td colspan="4" class="hint">${esc(t("v78FimBaseEmpty", "No baseline recorded yet. Run a FIM scan to capture the initial file hashes."))}</td></tr>`}</tbody>
          </table>
        </div>
        ${driftList.length ? `<div style="padding:8px 10px;border:1px solid rgba(245,158,11,0.45);border-radius:8px;background:rgba(245,158,11,0.08)">
          <strong style="color:var(--amber);font-size:12px">${esc(t("v78FimDriftTitle", "File Integrity Drift Detected"))} (${driftList.length})</strong>
          ${driftList.map((fe) => `<details style="margin-top:6px"><summary style="cursor:pointer;font-family:monospace;font-size:11.5px">${esc(fe.path)} <span class="hint">(${esc(fimKindText(fe))} · ${esc(taskTime(fe.detected_at))})</span></summary><pre style="margin:4px 0 0;padding:6px;background:var(--panel);border-radius:6px;max-height:160px;overflow:auto;font-size:10.5px">${esc(fimDiffText(fe))}</pre></details>`).join("")}
        </div>` : ""}
      </div>
      <div id="v2512-admin-radar"></div>
      <div id="v274-reg-editor"></div>
      <div id="v282-sec-ops"></div>`;
    })()}</div>`;
  }

  function wireSecurity(view, sel) {
    const admHost = view.querySelector("#v2512-admin-radar");
    if (admHost) window.LanNocAdminAccounts?.mount(admHost, sel);
    const regHost = view.querySelector("#v274-reg-editor");
    if (regHost && !regHost.firstElementChild) window.LanNocRegistry?.mount(regHost, sel);
    const secOpsHost = view.querySelector("#v282-sec-ops");
    if (secOpsHost) window.LanNocHostIsolation?.mount(secOpsHost, sel);
    view.querySelector("#v78-ops-fim")?.addEventListener("click", () => {
      const host = sel.hostname || sel.agent_id;
      const defaults = Array.isArray(sel.fim_default_paths) && sel.fim_default_paths.length
        ? sel.fim_default_paths
        : (/^win/i.test(sel.os || "") ? ["C:\\Windows\\System32\\drivers\\etc\\hosts"] : ["/etc/ssh/sshd_config", "/root/.ssh/authorized_keys", "/etc/hosts", "/etc/sudoers"]);
      const curPaths = Array.isArray(sel.fim_effective_paths) && sel.fim_effective_paths.length ? sel.fim_effective_paths : defaults;
      const srcBadge = sel.fim_paths_source === "group"
        ? `<span class="badge" style="font-size:10px">${esc(t("v78FimSrcGroup", "Inherited from Asset Group"))}</span>`
        : sel.fim_paths_source === "endpoint"
          ? `<span class="v24-pill ok" style="font-size:10px">${esc(t("v78FimSrcCustom", "Custom on this endpoint"))}</span>`
          : `<span class="badge" style="font-size:10px">${esc(t("v78FimSrcDefault", "OS defaults"))}</span>`;
      const baseObj = (sel.fim_baseline && typeof sel.fim_baseline === "object") ? sel.fim_baseline : {};
      const baseRows = Object.entries(baseObj);
      window.LanMapUI.openModal({ title: `${t("v78FimModalTitle", "File Integrity Monitor (FIM)")} — ${host}`, icon: "shield", maxWidth: "560px", content: `<div style="display:flex;flex-direction:column;gap:12px">
        <div>${srcBadge}</div>
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
          <span><strong>${esc(t("v78FimPathsLbl", "Monitored files (one absolute path per line, max 20)"))}</strong></span>
          <textarea id="v78-fim-paths" rows="6" style="font-family:monospace;font-size:11.5px;width:100%;box-sizing:border-box">${esc(curPaths.join("\n"))}</textarea>
        </label>
        <div style="display:flex;flex-direction:column;gap:4px;font-size:11.5px">
          <strong>${esc(t("v78FimBaseLbl", "Recorded baseline"))} (${baseRows.length})</strong>
          ${baseRows.length ? `<div style="max-height:140px;overflow:auto;border:1px solid var(--border);border-radius:8px;padding:6px 8px;background:var(--panel2);font-family:monospace;font-size:11px;display:flex;flex-direction:column;gap:3px">
            ${baseRows.map(([fp, m]) => `<div style="display:flex;justify-content:space-between;gap:8px"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(fp)}</span><span class="hint" style="margin:0;white-space:nowrap">${m?.missing ? esc(t("v90SvcMissing", "Not on this endpoint")) : `${esc(String(m?.sha256 || "").slice(0, 12))}…`}</span></div>`).join("")}
          </div>` : `<div class="hint" style="margin:0">${esc(t("v78FimBaseEmpty", "No baseline recorded yet. Run a FIM scan to capture the initial file hashes."))}</div>`}
        </div>
        <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v78-fim-reset">${esc(t("v78FimResetBtn", "Reset / Inherit"))}</button>
          <div style="display:flex;gap:8px">
            <button type="button" class="btn xs" id="v78-fim-save">${ico("save", 12)} ${esc(t("v78FimSaveBtn", "Save Watchlist"))}</button>
            <button type="button" class="btn xs primary" id="v78-fim-run">${ico("shield", 12)} ${esc(t("v78FimSaveRunBtn", "Save & Run FIM Scan"))}</button>
          </div>
        </div>
      </div>`, onMount: (bg, closeM) => {
      bg.querySelector("#v78-fim-reset")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/ops/fim-paths", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, paths: [] }) });
          closeM();
          toast(t("v78FimSavedToast", "FIM watchlist saved."), "ok");
          renderRmmTabView(false);
        } catch (e) { toast(e.message, "err"); }
      });
      const readLines = () => String(bg.querySelector("#v78-fim-paths")?.value || "").split(/\r?\n/).map((s) => s.trim()).filter(Boolean).slice(0, 20);
      const doSave = async () => {
        const paths = readLines();
        await fetchJson("/api/v56/rmm-agent/ops/fim-paths", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, paths }) });
        return paths;
      };
      bg.querySelector("#v78-fim-save")?.addEventListener("click", async () => {
        try {
          await doSave();
          closeM();
          toast(t("v78FimSavedToast", "FIM watchlist saved."), "ok");
          renderRmmTabView(false);
        } catch (e) { toast(e.message, "err"); }
      });
      bg.querySelector("#v78-fim-run")?.addEventListener("click", async () => {
        try {
          const paths = await doSave();
          const sent = await fetchJson("/api/v56/rmm-agent/ops/fim-scan", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, paths }) });
          closeM();
          toast(opStageText("queued"));
          if (sent.command?.cmd_id) await followRmmToast(sel.agent_id, sent.command.cmd_id);
        } catch (e) { toast(e.message, "err"); }
      });
      } });
    });
    view.querySelector("#v78-sec-fim-edit")?.addEventListener("click", () => view.querySelector("#v78-ops-fim")?.click());
    view.querySelector("#v78-sec-fim-scan")?.addEventListener("click", async () => {
      try {
        const sent = await fetchJson("/api/v56/rmm-agent/ops/fim-scan", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
        toast(opStageText("queued"));
        if (sent.command?.cmd_id) await followRmmToast(sel.agent_id, sent.command.cmd_id);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelector("#v78-sec-fim-accept")?.addEventListener("click", () => view.querySelector("#v78-fim-accept-all")?.click());
    view.querySelector("#v78-fim-accept-all")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v56/rmm-agent/ops/fim-accept", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id }) });
        toast(t("v78FimAcceptedToast", "FIM baseline updated."), "ok");
        await reloadRmmPage();
      } catch (e) { toast(e.message, "err"); }
    });
  }

  window.LanMapRmmSecurity = { securityPane, wireSecurity };
})();
