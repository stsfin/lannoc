/* Z9 Control Center — The tab with the customers, their portal links and what happens to newly enrolled endpoints. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.Z9Core;
  const { osLabel, roleLabel, runTypeLabel } = window.Z9RmmWords;
  const { S, deleteWithQuestion, pauseOrResume, renderRmmTabView, rmmHeaders } = window.Z9RmmStore;

  function customersHtml() {
    const { scripts } = S;
    const custCards = S.customers.length
      ? S.customers.map((c) => `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;font-size:12px">
          <div>
            <strong>${esc(c.name)}</strong>
            <span class="v24-pill ${c.online_count > 0 ? "ok" : ""}" style="font-size:10px;margin-inline-start:6px">${esc(t("agentCardNOnline", "{n}/{total} online").replace("{n}", Number(c.online_count || 0)).replace("{total}", Number(c.agent_count || 0)))}</span>
            <div class="hint" style="margin:3px 0 0;font-size:11px">${esc(t("linkedSiteMspSitesLbl", "Sites"))}: ${(c.sites || []).map((s) => `<code>${esc(s)}</code>`).join(", ")}${c.contact ? ` · ${esc(c.contact)}` : ""}</div>
          </div>
          <button type="button" class="btn xs" data-cust-del="${esc(c.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("commonRmmDelete", "Delete"))}</button>
        </div>`).join("")
      : `<div class="hint" style="padding:10px;border:1px dashed var(--border);border-radius:8px">${esc(t("rmmCustMspNoCusts", "No MSP customers created yet. Add customers & sites below to segment endpoints, installers, and onboarding automations."))}</div>`;

    const custNameById = Object.fromEntries(S.customers.map((c) => [c.id, c.name]));
    const catNameById = Object.fromEntries(S.catalog.map((a) => [a.id, a.name]));
    const onbCards = S.onboarding.length
      ? S.onboarding.map((r) => {
          let appsSummary = "";
          if (r.run_type === "apps") {
            const catNames = (r.catalog_app_ids || []).map((id) => catNameById[id] || id);
            const rawPkgs = (r.packages || []);
            const allLabels = [...catNames, ...rawPkgs];
            appsSummary = `<div class="hint" style="margin:3px 0 0;font-size:11px"><span class="badge" style="font-size:10px;margin-inline-end:4px">${esc(r.pkg_manager || "winget")}</span>${allLabels.map((p) => `<code style="margin-inline-end:4px">${esc(p)}</code>`).join("")}</div>`;
          }
          return `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;font-size:12px">
          <div style="flex:1;min-width:220px">
            <span class="v24-pill ${r.enabled ? "ok" : ""}" style="font-size:10px;margin-inline-end:6px">${esc(r.enabled ? t("rmmGrpSchActive", "Active") : t("rmmGrpSchPaused", "Paused"))}</span>
            <strong>${esc(r.name)}</strong> · <span class="badge" style="font-size:10px">${esc(runTypeLabel(r.run_type))}</span>
            <div class="hint" style="margin:3px 0 0;font-size:11px">
              ${r.customer_id ? `${esc(custNameById[r.customer_id] || r.customer_id)}` : esc(t("commonMspAllCusts", "All Customers"))}
              ${r.site_filter ? ` · ${esc(t("commonSite", "Site"))}: ${esc(r.site_filter)}` : ""}
              · ${esc(r.role_filter ? roleLabel(r.role_filter) : t("rmmGrpOnbAnyRole", "Any Role"))}
              · ${esc(r.os_filter ? osLabel(r.os_filter) : t("rmmCustAnyOs", "Any OS"))}
            </div>
            ${appsSummary}
          </div>
          <button type="button" class="btn xs" data-onb-pause="${esc(r.id)}">${esc(r.enabled ? t("rmmGrpPlPause", "Pause") : t("rmmGrpResume", "Resume"))}</button>
          <button type="button" class="btn xs" data-onb-del="${esc(r.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("commonRmmDelete", "Delete"))}</button>
        </div>`;
        }).join("")
      : `<div class="hint" style="padding:10px;border:1px dashed var(--border);border-radius:8px">${esc(t("rmmCustEmpty", "No onboarding automations yet. Rules created here execute automatically once when a matching agent enrolls."))}</div>`;

    return `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:14px;align-items:start">
        <div class="settings-card" style="margin:0;gap:10px">
          <h3 style="margin:0;display:inline-flex;align-items:center">${ico("building", 15)} ${esc(t("rmmCustMspCustTitle", "MSP Customers & Sites"))}</h3>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px">
            <input id="v56-cust-name" type="text" placeholder="${esc(t("rmmCustMspCustNamePh", "Customer name (e.g. Acme Corp)"))}" />
            <input id="v56-cust-sites" type="text" value="" placeholder="${esc(t("rmmCustMspSitesPh", "Sites (comma-separated, e.g. HQ, Branch 1)"))}" />
            <input id="v56-cust-contact" type="text" placeholder="${esc(t("rmmCustMspContactPh", "Contact / SLA note (optional)"))}" />
          </div>
          <button type="button" class="btn xs primary" id="v56-cust-save">${ico("save", 12)} ${esc(t("rmmCustMspSaveCustBtn", "Save Customer"))}</button>
          <div style="display:flex;flex-direction:column;gap:6px">${custCards}</div>
        </div>

        <div class="settings-card" style="margin:0;gap:10px">
          <h3 style="margin:0;display:inline-flex;align-items:center">${ico("zap", 15)} ${esc(t("rmmCustTitle", "Agent Onboarding Automations (Run on First Install)"))}</h3>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px">
            <input id="v56-onb-name" type="text" placeholder="${esc(t("rmmCustNamePh", "Rule name (e.g. Server Baseline)"))}" />
            <select id="v56-onb-cust">
              <option value="">${esc(t("commonMspAllCusts", "All Customers"))}</option>
              ${S.customers.map((c) => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join("")}
            </select>
            <input id="v56-onb-site" type="text" placeholder="${esc(t("rmmGrpSiteOptPh", "Site filter (optional)"))}" />
            <select id="v56-onb-role">
              <option value="">${esc(t("rmmGrpOnbAnyRole", "Any Role"))}</option>
              <option value="server">${esc(t("rmmGrpRoleServer", "Server"))}</option>
              <option value="workstation">${esc(t("rmmGrpRoleWorkstation", "Workstation"))}</option>
            </select>
            <select id="v56-onb-os">
              <option value="">${esc(t("rmmCustAnyOs", "Any OS"))}</option>
              <option value="windows">Windows</option>
              <option value="linux">Linux</option>
              <option value="macos">macOS</option>
            </select>
            <select id="v56-onb-type">
              <option value="script">${esc(t("rmmGrpRunScriptOpt", "Signed Script"))}</option>
              <option value="apps">${esc(t("rmmCustRunAppsOpt", "Install Apps (winget / choco / apt / brew)"))}</option>
              <option value="patch">${esc(t("rmmGrpRunPatchOpt", "OS Update / Patch Policy"))}</option>
            </select>
          </div>
          <div id="v56-onb-script-box" style="display:flex;flex-direction:column;gap:6px">
            <div style="display:flex;gap:6px">
              <select id="v56-onb-lib" style="flex:1">
                <option value="">${esc(t("rmmGrpSelectLib", "— Load Remediation Template —"))}</option>
                ${scripts.map((s) => `<option value="${esc(s.id)}">[${esc(s.os)}] ${esc(s.name)}</option>`).join("")}
              </select>
              <select id="v56-onb-shell" style="width:130px">
                <option value="powershell">PowerShell</option>
                <option value="bash">Bash</option>
              </select>
            </div>
            <textarea id="v56-onb-script" rows="2" placeholder="Rmm-Log 'Endpoint onboarded'" style="font-family:monospace;font-size:11.5px"></textarea>
          </div>
          <div id="v56-onb-apps-box" style="display:none;flex-direction:column;gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <div style="display:grid;grid-template-columns:minmax(160px,220px) minmax(0,1fr);gap:8px;align-items:center">
              <select id="v56-onb-pkg-mgr">
                <option value="winget">winget (Windows)</option>
                <option value="choco">choco (Windows — Chocolatey)</option>
                <option value="apt">apt (Linux)</option>
                <option value="brew">brew (macOS)</option>
              </select>
              <input id="v56-onb-pkgs" type="text" placeholder="${esc(t("rmmCustPkgsPh", "Package IDs (comma-separated, e.g. 7zip.7zip, Git.Git or sysinternals)"))}" />
            </div>
            ${S.catalog.length ? `
              <div style="font-size:11px;color:var(--muted)">${esc(t("rmmCustCatHint", "Or select apps from Software Catalog (auto-uses winget / choco / apt / brew per OS):"))}</div>
              <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:5px;max-height:140px;overflow-y:auto;padding:2px">
                ${S.catalog.map((a) => `<label class="check-row" style="font-size:11.5px;padding:4px 6px;border:1px solid var(--border);border-radius:6px;background:var(--panel)"><input type="checkbox" class="v56-onb-cat-cb" value="${esc(a.id)}" /> <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(a.winget || a.choco || a.apt || a.brew || a.name)}">${esc(a.name)}</span></label>`).join("")}
              </div>` : ""}
          </div>
          <button type="button" class="btn xs primary" id="v56-onb-save">${ico("save", 12)} ${esc(t("rmmCustSaveBtn", "Save Onboarding Rule"))}</button>
          <div style="display:flex;flex-direction:column;gap:6px">${onbCards}</div>
        </div>
      </div>
    `;
  }

  function wireCustomers(view) {
    const { scripts } = S;
    view.querySelector("#v56-cust-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v56/rmm-agent/customers/save", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({
            name: view.querySelector("#v56-cust-name")?.value || "",
            sites: view.querySelector("#v56-cust-sites")?.value || "",
            contact: view.querySelector("#v56-cust-contact")?.value || "",
          }),
        });
        toast(t("rmmDeployMspCustSavedToast", "Customer saved."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelectorAll("[data-cust-del]").forEach((b) => {
      b.addEventListener("click", async () => {
        deleteWithQuestion("customers", S.customers, b.getAttribute("data-cust-del"), "rmmCustDelCustQ", "Delete the customer {name}? Its endpoints stay without a customer and its onboarding rules are paused.");
      });
    });
    view.querySelector("#v56-onb-type")?.addEventListener("change", (ev) => {
      const val = ev.target.value;
      const sb = view.querySelector("#v56-onb-script-box");
      const ab = view.querySelector("#v56-onb-apps-box");
      if (sb) sb.style.display = val === "script" ? "flex" : "none";
      if (ab) ab.style.display = val === "apps" ? "flex" : "none";
    });
    view.querySelector("#v56-onb-lib")?.addEventListener("change", (ev) => {
      const found = scripts.find((s) => s.id === ev.target.value);
      if (found) {
        const ta = view.querySelector("#v56-onb-script");
        const sh = view.querySelector("#v56-onb-shell");
        if (ta) ta.value = found.script || "";
        if (sh && found.shell) sh.value = found.shell;
      }
    });
    view.querySelector("#v56-onb-save")?.addEventListener("click", async () => {
      try {
        const runType = view.querySelector("#v56-onb-type")?.value || "script";
        const catIds = Array.from(view.querySelectorAll(".v56-onb-cat-cb:checked")).map((cb) => cb.value);
        if (runType === "script" && !(await window.ensureRmmStepUp(`${t("commonPermScript", "Script Runner")} (${view.querySelector("#v56-onb-name")?.value || ""})`, "/api/v56/rmm-agent/onboarding/save"))) return;
        await fetchJson("/api/v56/rmm-agent/onboarding/save", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({
            name: view.querySelector("#v56-onb-name")?.value || "",
            customer_id: view.querySelector("#v56-onb-cust")?.value || "",
            site_filter: view.querySelector("#v56-onb-site")?.value || "",
            role_filter: view.querySelector("#v56-onb-role")?.value || "",
            os_filter: view.querySelector("#v56-onb-os")?.value || "",
            run_type: runType,
            shell: view.querySelector("#v56-onb-shell")?.value || "powershell",
            script: view.querySelector("#v56-onb-script")?.value || "",
            pkg_manager: view.querySelector("#v56-onb-pkg-mgr")?.value || "winget",
            packages: view.querySelector("#v56-onb-pkgs")?.value || "",
            catalog_app_ids: catIds,
            enabled: true,
          }),
        });
        toast(t("rmmCustSavedToast", "Onboarding automation saved."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelectorAll("[data-onb-del]").forEach((b) => {
      b.addEventListener("click", async () => {
        deleteWithQuestion("onboarding", S.onboarding, b.getAttribute("data-onb-del"), "rmmGrpDelQ", "Delete {name}?");
      });
    });
    view.querySelectorAll("[data-onb-pause]").forEach((b) => b.addEventListener("click", () => pauseOrResume("onboarding", S.onboarding, b.dataset.onbPause)));
  }

  window.Z9RmmCustomers = { customersHtml, wireCustomers };
})();
