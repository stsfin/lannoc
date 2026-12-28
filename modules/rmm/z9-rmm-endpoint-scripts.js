/* Z9 Control Center — Tab of an endpoint: scripts from the library or written here, with the AI's help if it is on. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.Z9Core;
  const { S, renderRmmTabView, rmmHeaders } = window.Z9RmmStore;
  const { paneHid } = window.Z9RmmFacts;

  function scriptsPane(ep) {
    const { sel, execOn } = ep;
    const { scripts } = S;
    const defaultShell = sel.os === "windows" ? "powershell" : "bash";
    return `<div class="ep-pane" data-ep-pane="scripts" ${paneHid("scripts")}>
    <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:8px">
      <div style="font-weight:700;font-size:13px;display:flex;align-items:center;justify-content:space-between;gap:8px">
        <span>${ico("tools", 14)} ${esc(t("epScriptRunOnHost", "Signed Remote Scripting & Remediation"))}</span>
        ${!execOn ? `<span class="v24-pill warn" style="font-size:10.5px">${esc(t("epOverModeRo", "Read-Only Telemetry"))}</span>` : ""}
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px">
        <select id="v56-rmm-d-lib" style="flex:1;min-width:200px">
          <option value="">${esc(t("rmmGrpSelectLib", "— Load Remediation Template —"))}</option>
          ${scripts.filter((s) => {
            const sos = String(s.os || "any").toLowerCase();
            const aos = String(sel.os || "").toLowerCase();
            if (!sos || sos === "any" || sos === "all" || !aos) return true;
            if (aos.startsWith("win")) return sos.startsWith("win");
            if (aos.startsWith("mac") || aos === "darwin") return sos.startsWith("mac") || sos === "darwin" || sos === "linux";
            return sos === "linux" || sos === "unix";
          }).map((s) => `<option value="${esc(s.id)}">[${esc(s.os)}] ${esc(s.name)}</option>`).join("")}
        </select>
        <select id="v56-rmm-d-shell" style="width:150px">
          <option value="bash" ${defaultShell === "bash" ? "selected" : ""}>Bash (Linux / macOS)</option>
          <option value="powershell" ${defaultShell === "powershell" ? "selected" : ""}>PowerShell (Windows)</option>
        </select>
      </div>
      <details id="v64-ai-details" style="${S.aiEnabled ? "" : "display:none;"}padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel)">
        <summary style="cursor:pointer;font-size:11.5px;font-weight:700;display:flex;align-items:center;justify-content:space-between;gap:8px;list-style:none">
          <span style="display:inline-flex;align-items:center;gap:5px">${ico("bot", 13)} ${esc(t("epScriptAiScriptTitle", "AI Script Assistant (Local Ollama)"))}</span>
          <span class="hint" style="margin:0;font-size:11px;font-weight:500">${esc(t("commonClickExpand", "Click to expand"))} ▾</span>
        </summary>
        <div style="display:flex;flex-direction:column;gap:6px;margin-top:8px">
          <div style="display:flex;align-items:center;justify-content:flex-end;gap:8px;flex-wrap:wrap">
            <span style="font-size:10.5px;color:var(--muted);display:inline-flex;align-items:center;gap:5px">${ico("link", 11)} ${esc(t("toolsDepsLbl", "Links"))}: <button type="button" id="v64-ai-relies-link" style="cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:rgba(56,189,248,.10);border:1px solid rgba(56,189,248,.38);color:var(--accent,#38bdf8);font-weight:600">● ${esc(t("epScriptCatAi", "Local AI & Copilot"))} ↗</button></span>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
            <input id="v64-ai-prompt" type="text" placeholder="${esc(t("epScriptAiScriptPh", "Describe a script to draft (e.g. restart Print Spooler if stopped, find logs >500MB)..."))}" style="flex:1;min-width:200px;font-size:11.5px" />
            <button type="button" class="btn xs primary" id="v64-ai-draft-btn">${ico("bot", 12)} ${esc(t("epScriptAiDraftBtn", "Draft Script"))}</button>
            <button type="button" class="btn xs" id="v64-ai-explain-btn">${esc(t("epScriptAiExplainBtn", "Explain Script"))}</button>
          </div>
          <div id="v64-ai-out" class="hint" style="margin:0;font-size:11px;white-space:pre-wrap"></div>
        </div>
      </details>
      <textarea id="v56-rmm-d-script" rows="3" placeholder="${defaultShell === "powershell" ? "Get-Service | Where-Object Status -ne Running" : "uptime && df -h /"}" style="font-family:monospace;font-size:12px" ${!execOn ? "disabled" : ""}></textarea>
      <input id="v56-rmm-d-vars" type="text" placeholder="${esc(t("epScriptVarsPh", "Runtime variables (optional, e.g. SERVICE=nginx, MAX_DAYS=7)"))}" style="font-family:monospace;font-size:11.5px" ${!execOn ? "disabled" : ""} />
      <details style="border:1px solid var(--border);border-radius:8px;padding:6px 10px;background:var(--panel);font-size:11.5px">
        <summary style="cursor:pointer;font-weight:600">${esc(t("epScriptSdkRefTitle", "Built-In RMM Scripting SDK Helpers (Auto-Injected)"))}</summary>
        <div style="margin-top:6px;font-family:monospace;line-height:1.6">
          <div><strong>PowerShell:</strong> <code>Rmm-Alert</code>, <code>Rmm-Log</code>, <code>Rmm-SetCustomField</code>, <code>Rmm-CreateTicket</code>, <code>Rmm-UploadArtifact</code>, <code>$env:LANNOC_VAR_*</code></div>
          <div><strong>Bash:</strong> <code>rmm_alert</code>, <code>rmm_log</code>, <code>rmm_set_field</code>, <code>rmm_create_ticket</code>, <code>rmm_upload_artifact</code>, <code>$LANNOC_VAR_*</code></div>
        </div>
      </details>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v56-rmm-d-run" ${!execOn ? "disabled" : ""}>${ico("send", 12)} ${esc(t("epScriptDispatchBtn", "Sign & Dispatch Command"))}</button>
        <input id="v56-rmm-d-sname" type="text" placeholder="${esc(t("epScriptSaveScriptPh", "Custom script name..."))}" style="width:180px;font-size:11.5px" />
        <button type="button" class="btn xs" id="v56-rmm-d-save-scr">${ico("save", 12)} ${esc(t("epScriptSaveScriptBtn", "Save Script"))}</button>
        <span class="hint" style="margin:0">${esc(t("epScriptSignNote", "Signed with per-agent HMAC-SHA256 + 60s anti-replay nonce & recorded in Audit Log."))}</span>
      </div>
    </div>
    </div>`;
  }

  function wireScripts(view, sel) {
    const { scripts } = S;
    view.querySelector("#v56-rmm-d-lib")?.addEventListener("change", (ev) => {
      const found = scripts.find((s) => s.id === ev.target.value);
      if (found) {
        const ta = view.querySelector("#v56-rmm-d-script");
        const sh = view.querySelector("#v56-rmm-d-shell");
        if (ta) ta.value = found.script || "";
        if (sh && found.shell) sh.value = found.shell;
      }
    });
    view.querySelector("#v64-ai-relies-link")?.addEventListener("click", () => {
      document.getElementById("tab-settings")?.click();
      setTimeout(() => window._openSettingsCategory?.("ai"), 80);
    });
    view.querySelector("#v64-ai-draft-btn")?.addEventListener("click", async () => {
      const pr = view.querySelector("#v64-ai-prompt")?.value?.trim() || "";
      const outEl = view.querySelector("#v64-ai-out");
      if (!pr) { toast(t("epScriptAiScriptPh", "Describe a script to draft"), "warn"); return; }
      if (outEl) outEl.textContent = t("epScriptAiDrafting", "Drafting a script with the AI…");
      try {
        const r = await fetchJson("/api/v63/rmm/ai-script", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ prompt: pr, os: sel.os || "linux", mode: "draft", lang: window.Z9I18n?.getLang?.() || "en" }),
        });
        const scrEl = view.querySelector("#v56-rmm-d-script");
        if (scrEl && r.script) scrEl.value = r.script;
        // The draft is written for this endpoint's shell (PowerShell on Windows, bash elsewhere).
        const shSel = view.querySelector("#v56-rmm-d-shell");
        if (shSel && r.shell && [...shSel.options].some((o) => o.value === r.shell)) shSel.value = r.shell;
        if (outEl) outEl.textContent = t("epScriptAiReviewWarn", "Draft inserted — review carefully before clicking Sign & Dispatch Command.");
      } catch (e) {
        if (outEl) outEl.textContent = e.message;
      }
    });
    view.querySelector("#v64-ai-explain-btn")?.addEventListener("click", async () => {
      const scr = view.querySelector("#v56-rmm-d-script")?.value?.trim() || "";
      const outEl = view.querySelector("#v64-ai-out");
      if (!scr) { toast(t("epScriptAiNeedScript", "Enter or load a script first"), "warn"); return; }
      if (outEl) outEl.textContent = t("epScriptAiAnalyzing", "Explaining the script with the AI…");
      try {
        const r = await fetchJson("/api/v63/rmm/ai-script", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ existing_script: scr, os: sel.os || "linux", mode: "explain", lang: window.Z9I18n?.getLang?.() || "en" }),
        });
        if (outEl) outEl.textContent = r.explanation || "";
      } catch (e) {
        if (outEl) outEl.textContent = e.message;
      }
    });
    view.querySelector("#v56-rmm-d-save-scr")?.addEventListener("click", async () => {
      const name = String(view.querySelector("#v56-rmm-d-sname")?.value || "").trim();
      const script = String(view.querySelector("#v56-rmm-d-script")?.value || "").trim();
      const shell = view.querySelector("#v56-rmm-d-shell")?.value || "bash";
      if (!name || !script) { toast(t("epScriptSaveScriptReq", "Enter both a script name and script body."), "err"); return; }
      try {
        await fetchJson("/api/v56/rmm-agent/scripts/save", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ name, os: sel.os || "linux", shell, script }),
        });
        toast(t("epScriptSaveScriptOk", "Custom script saved to library."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelector("#v56-rmm-d-run")?.addEventListener("click", async () => {
      const script = view.querySelector("#v56-rmm-d-script")?.value || "";
      const shell = view.querySelector("#v56-rmm-d-shell")?.value || "bash";
      const libSel = view.querySelector("#v56-rmm-d-lib");
      const sname = (libSel?.value && libSel.selectedOptions[0]?.textContent) || "Ad-Hoc Script";
      const rawVars = String(view.querySelector("#v56-rmm-d-vars")?.value || "").trim();
      const variables = {};
      if (rawVars) {
        // A comma starts a new variable only before NAME=, so a value may contain commas ("MSG=hi, all,PORT=80").
        rawVars.split(/\n|,(?=\s*[A-Za-z_][A-Za-z0-9_]*\s*=)/).forEach((pair) => {
          const idx = pair.indexOf("=");
          if (idx > 0) {
            const k = pair.slice(0, idx).trim();
            const v = pair.slice(idx + 1).trim();
            if (k) variables[k] = v;
          }
        });
      }
      const okStep = await window.ensureRmmStepUp(`${t("commonPermScript", "Script Runner")} (${sel.hostname})`, "/api/v56/rmm-agent/dispatch");
      if (!okStep) return;
      try {
        await fetchJson("/api/v56/rmm-agent/dispatch", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ agent_id: sel.agent_id, script, shell, script_name: sname, variables }),
        });
        toast(t("epScriptDispatchedToast", "Signed command queued for next agent check-in."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
  }

  window.Z9RmmScripts = { scriptsPane, wireScripts };
})();
