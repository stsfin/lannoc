/* Z9 Control Center — The tab with the roles (user groups) of RMM: rights, customers, visible tabs and sign-in groups. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.Z9Core;
  const { S, hasRmmPerm, renderRmmTabView, rmmHeaders, uiConfirm } = window.Z9RmmStore;

  function rolesHtml() {
    const permLabels = [
      ["rmm_view", t("rmmRolePermView", "RMM Read-Only")],
      ["rmm_remote_desktop", t("rmmRolePermRd", "Remote Desktop (Consent)")],
      ["rmm_remote_unattended", t("rmmRolePermRdUnatt", "Unattended Server RD")],
      ["rmm_scripting", t("commonPermScript", "Script Runner")],
      ["scheduled_scripts", t("rmmRolePermSchedScripts", "Scheduled scripts")],
      ["ansible_adhoc", t("rmmRolePermAnsible", "Ansible ad-hoc")],
      ["rmm_updates", t("rmmRolePermUpd", "Endpoint Updates")],
      ["rmm_update_scheduler", t("rmmRolePermSched", "Update Scheduler")],
      ["rmm_agent_admin", t("rmmRolePermAdmin", "Agent Admin")],
      ["settings_access", t("rmmRolePermSettings", "Settings & roles")],
    ];
    const tabLabels = [["map", t("rmmRoleTabMap", "Map")], ["table", t("rmmRoleTabDevices", "Devices")], ["rack", t("rmmRoleTabRack", "Rack")], ["ipam", "IPAM"], ["zigbee", "IoT"],
      ["services", t("rmmRoleTabServices", "Services")], ["campus", t("rmmRoleTabCampus", "Campus")], ["stats", t("rmmRoleTabStats", "Stats")], ["audit", t("rmmRoleTabAudit", "Audit")], ["rmm", "RMM"], ["tools", t("rmmRoleTabTools", "Tools")]];
    const panelLabels = [["diagnostics", t("rmmRolePanelDiag", "Diagnostics")], ["ansible", "Ansible"], ["docker", "Docker"], ["ups", "UPS"], ["rmm_quick", t("rmmRolePanelRmm", "RMM quick actions")], ["device_edit", t("rmmRolePanelEdit", "Device editing")]];
    const editing = S.userGroups.find((g) => g.id === S.roleEditId) || null;
    const ePerms = editing ? (editing.permissions || {}) : { rmm_view: true };
    const eCust = new Set(editing?.customer_ids || []);
    const eTabs = new Set(editing ? (editing.visible_tabs || tabLabels.map((x) => x[0])) : tabLabels.map((x) => x[0]));
    const ePanels = new Set(editing ? (editing.sidebar_panels || panelLabels.map((x) => x[0])) : panelLabels.map((x) => x[0]));
    const canEditRoles = hasRmmPerm("settings_access");
    const ugrpCards = S.userGroups.map((ug) => `<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:6px;font-size:12px">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
        <div><strong>${esc(ug.name)}</strong> ${ug.builtin ? `<span class="badge" style="font-size:10px;margin-left:4px">${esc(t("rmmRoleBuiltin", "Built-in"))}</span>` : ""}</div>
        <div style="display:flex;gap:6px">
          ${canEditRoles ? `<button type="button" class="btn xs ${S.roleEditId === ug.id ? "primary" : ""}" data-ugrp-edit="${esc(ug.id)}">${ico("edit", 11)} ${esc(t("commonRoleEdit", "Edit"))}</button>` : ""}
          ${!ug.builtin && canEditRoles ? `<button type="button" class="btn xs" data-ugrp-del="${esc(ug.id)}" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("commonRmmDelete", "Delete"))}</button>` : ""}
        </div>
      </div>
      <div class="hint" style="margin:0;font-size:11px">${esc(t("rmmRoleCustomers", "Customers"))}: ${(ug.customer_ids || []).length ? esc((ug.customer_ids || []).map((cid) => S.customers.find((c) => c.id === cid)?.name || cid).join(", ")) : esc(t("rmmRoleAllCustomers", "all"))}</div>
      ${ug.description ? `<div class="hint" style="margin:0;font-size:11px">${esc(ug.description)}</div>` : ""}
      <div style="display:flex;flex-wrap:wrap;gap:5px">
        ${permLabels.map(([pk, pl]) => `<span class="v24-pill ${ug.permissions?.[pk] ? "ok" : ""}" style="font-size:10px;opacity:${ug.permissions?.[pk] ? "1" : "0.45"}">${esc(pl)}</span>`).join("")}
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <label class="hint" style="margin:0;font-size:11px" for="v68-sg-${esc(ug.id)}">${esc(t("rmmRoleSigninGroups", "Sign-in groups"))}</label>
        <input id="v68-sg-${esc(ug.id)}" data-sg-input="${esc(ug.id)}" type="text" value="${esc((ug.signin_groups || []).join(", "))}" placeholder="${esc(t("rmmRoleSigninGroupsPh", "e.g. Administrators, Helpdesk"))}" style="flex:1;min-width:160px;font-size:11.5px" ${hasRmmPerm("settings_access") ? "" : "disabled"} />
        ${hasRmmPerm("settings_access") ? `<button type="button" class="btn xs" data-sg-save="${esc(ug.id)}">${esc(t("rmmRoleSave", "Save"))}</button>` : ""}
      </div>
    </div>`).join("");
    return `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:14px;align-items:start">
        <div class="settings-card" style="margin:0;gap:10px">
          <h3 style="margin:0;display:inline-flex;align-items:center">${ico("key", 15)} ${esc(editing ? t("rmmRoleEditTitle", "Edit role: {name}").replace("{name}", editing.name) : t("rmmRoleNewTitle", "New role"))}</h3>
          <input id="v56-ug-name" type="text" value="${esc(editing?.name || "")}" placeholder="${esc(t("rmmRoleRbacNamePh", "Group name (e.g. Level-1 Support, Patch Operators)"))}" ${canEditRoles ? "" : "disabled"} />
          <input id="v56-ug-desc" type="text" value="${esc(editing?.description || "")}" placeholder="${esc(t("rmmRoleRbacDescPh", "Description (optional)"))}" ${canEditRoles ? "" : "disabled"} />
          <div class="hint" style="margin:0;font-weight:600">${esc(t("rmmRolePerms", "Permissions"))}</div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:6px;font-size:12px">
            ${permLabels.map(([pk, pl]) => `<label class="check-row"><input type="checkbox" class="v56-ug-perm" value="${pk}" ${pk === "rmm_view" || ePerms[pk] ? "checked" : ""} ${pk === "rmm_view" || (pk === "settings_access" && editing?.id === "ugrp_admins") || !canEditRoles ? "disabled" : ""} /> ${esc(pl)}</label>`).join("")}
          </div>
          <div class="hint" style="margin:0;font-weight:600">${esc(t("rmmRoleCustomersLbl", "Customers this role can see (none ticked: all)"))}</div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:6px;font-size:12px">
            ${S.customers.length ? S.customers.map((c) => `<label class="check-row"><input type="checkbox" class="v74-ug-cust" value="${esc(c.id)}" ${eCust.has(c.id) ? "checked" : ""} ${canEditRoles ? "" : "disabled"} /> ${esc(c.name || c.id)}</label>`).join("") : `<span class="hint" style="margin:0">${esc(t("rmmRoleNoCustomers", "No customers yet."))}</span>`}
          </div>
          <details style="font-size:12px">
            <summary style="cursor:pointer" class="hint">${esc(t("rmmRoleUiLbl", "Visible tabs and side panels"))}</summary>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:6px;margin-top:6px">
              ${tabLabels.map(([k, l]) => `<label class="check-row"><input type="checkbox" class="v74-ug-tab" value="${k}" ${eTabs.has(k) || k === "map" ? "checked" : ""} ${k === "map" || !canEditRoles ? "disabled" : ""} /> ${esc(l)}</label>`).join("")}
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:6px;margin-top:8px">
              ${panelLabels.map(([k, l]) => `<label class="check-row"><input type="checkbox" class="v74-ug-panel" value="${k}" ${ePanels.has(k) ? "checked" : ""} ${canEditRoles ? "" : "disabled"} /> ${esc(l)}</label>`).join("")}
            </div>
          </details>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${canEditRoles ? `<button type="button" class="btn xs primary" id="v56-ug-save">${ico("save", 12)} ${esc(editing ? t("rmmRoleSaveChanges", "Save changes") : t("rmmRoleRbacSaveBtn", "Save User Group"))}</button>` : `<span class="hint" style="margin:0">${esc(t("rmmRoleNoRight", "Your role cannot change roles."))}</span>`}
            ${editing ? `<button type="button" class="btn xs" id="v74-ug-new">${ico("plus", 12)} ${esc(t("rmmRoleNew", "New role instead"))}</button>` : ""}
          </div>
        </div>
        <div class="settings-card" style="margin:0;gap:8px">
          <h3 style="margin:0;display:inline-flex;align-items:center">${ico("shield", 15)} ${esc(t("rmmRoleRbacListTitle", "Configured User Groups"))}</h3>
          <p class="hint" style="margin:0;font-size:11.5px">${esc(t("rmmRoleSigninGroupsHint", "With Business Mode or SSO, each signed-in user can only use the roles their sign-in groups are listed under (Business Mode security groups, or the groups SSO maps users to: Administrators, Network Engineers, Operators, Viewers). Users in none of them get no RMM access. With only an Admin PIN, the role is chosen in the menu above."))}</p>
          <div style="display:flex;flex-direction:column;gap:8px">${ugrpCards}</div>
        </div>
      </div>
    `;
  }

  function wireRoles(view) {
    view.querySelectorAll("[data-sg-save]").forEach((b) => b.addEventListener("click", async () => {
      const id = b.dataset.sgSave;
      const val = view.querySelector(`[data-sg-input="${CSS.escape(id)}"]`)?.value || "";
      try {
        await fetchJson("/api/v56/rmm-agent/user-groups/signin-map", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ id, signin_groups: val.split(",").map((x) => x.trim()).filter(Boolean) }) });
        toast(t("rmmRoleSigninSaved", "Sign-in groups saved."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    }));
    view.querySelector("#v56-ug-save")?.addEventListener("click", async () => {
      const permissions = {};
      view.querySelectorAll(".v56-ug-perm").forEach((cb) => { permissions[cb.value] = !!cb.checked; });
      const picked = (cls) => [...view.querySelectorAll(cls)].filter((cb) => cb.checked).map((cb) => cb.value);
      try {
        await fetchJson("/api/v56/rmm-agent/user-groups/save", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({
            ...(S.roleEditId ? { id: S.roleEditId } : {}),
            name: view.querySelector("#v56-ug-name")?.value || "",
            description: view.querySelector("#v56-ug-desc")?.value || "",
            permissions,
            // Always sent: a missing list would mean "all customers" and silently widen an edited role.
            customer_ids: picked(".v74-ug-cust"),
            visible_tabs: picked(".v74-ug-tab"),
            sidebar_panels: picked(".v74-ug-panel"),
          }),
        });
        toast(t("rmmRoleRbacSavedToast", "User group saved."));
        S.roleEditId = "";
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelectorAll("[data-ugrp-edit]").forEach((b) => {
      b.addEventListener("click", () => { S.roleEditId = S.roleEditId === b.dataset.ugrpEdit ? "" : b.dataset.ugrpEdit; renderRmmTabView(true); view.scrollTop = 0; });
    });
    view.querySelector("#v74-ug-new")?.addEventListener("click", () => { S.roleEditId = ""; renderRmmTabView(true); });
    view.querySelectorAll("[data-ugrp-del]").forEach((b) => {
      b.addEventListener("click", async () => {
        const ug = S.userGroups.find((g) => g.id === b.getAttribute("data-ugrp-del"));
        if (!(await uiConfirm(t("rmmRoleDeleteQ", "Delete the role {name}? Users who only had this role lose RMM access.").replace("{name}", ug?.name || "")))) return;
        try {
          await fetchJson("/api/v56/rmm-agent/user-groups/delete", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ id: b.getAttribute("data-ugrp-del") }) });
          if (S.roleEditId === b.getAttribute("data-ugrp-del")) S.roleEditId = "";
        } catch (e) { toast(e.message, "err"); }
        renderRmmTabView(false);
      });
    });
  }

  window.Z9RmmRoles = { rolesHtml, wireRoles };
})();
