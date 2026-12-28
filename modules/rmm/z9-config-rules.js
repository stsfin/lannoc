/* Z9 Control Center — Configuration rules, a tab of the window "Enterprise Ops": lines that a device's configuration must or must not have. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, drawCard, press, askDelete, moreRows } = window.Z9Core;

  async function render(box, again, fresh) {
    const cc = (await fetchJson("/api/v82/config-compliance")).config_compliance || {};
    const rules = cc.rules || [], alerts = cc.drift_alerts || [];
    const kinds = { switch: t("cfgRuleSwitch", "Switch"), router: t("nokiaColRouter", "Router"), firewall: t("cfgRuleFirewall", "Firewall") };
    const del = esc(t("deleteBtn", "Delete"));
    // The rule in the form; none: a new one
    if (fresh === true || !rules.some((r) => r.id === box.dataset.editing)) box.dataset.editing = "";
    drawCard(box, `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <h4 style="margin:0">${ico("shield", 14)} ${esc(t("cfgRuleTabCompliance", "Configuration Rules"))}</h4>
              <button type="button" class="btn xs" id="v82-cc-run">${esc(t("cfgRuleRunCheckBtn", "Run check now"))}</button>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
              <input id="v82-cc-name" type="text" placeholder="${esc(t("cfgRuleNamePh", "Rule name"))}" style="flex:1;min-width:160px" />
              ${Object.entries(kinds).map(([dt, label]) => `<label style="font-size:11.5px;display:inline-flex;gap:3px;align-items:center"><input type="checkbox" class="v82-cc-dt" id="v82-cc-dt-${dt}" value="${dt}" checked />${esc(label)}</label>`).join("")}
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
              <textarea id="v82-cc-req" rows="2" placeholder="${esc(t("cfgRuleReqLinesPh", "Required lines (one per line)"))}" style="font-family:monospace;font-size:11.5px"></textarea>
              <textarea id="v82-cc-forb" rows="2" placeholder="${esc(t("cfgRuleForbLinesPh", "Forbidden lines (one per line)"))}" style="font-family:monospace;font-size:11.5px"></textarea>
            </div>
            <div><button type="button" class="btn primary xs" id="v82-cc-save">${esc(t("commonSaveBtn", "Save"))}</button> <button type="button" class="btn xs" id="v82-cc-cancel" hidden>${esc(t("cancelBtn", "Cancel"))}</button></div>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px">
            ${rules.map((r) => `<div style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <span><b>${esc(r.name)}</b> <span class="badge">${esc((r.device_types || []).map((dt) => kinds[dt] || dt).join(", "))}</span></span>
                <span style="display:inline-flex;gap:4px">
                  <button type="button" class="btn xs" data-cc-edit="${esc(r.id)}">${esc(t("commonRoleEdit", "Edit"))}</button>
                  <button type="button" class="btn xs" data-cc-del="${esc(r.id)}" title="${del}" aria-label="${del}">✕</button>
                </span>
              </div>
              <div class="hint" style="margin-top:4px;font-size:11px">+${(r.required_lines || []).length} / -${(r.forbidden_lines || []).length}</div>
            </div>`).join("")}
          </div>
          ${alerts.length ? `<div style="display:flex;flex-direction:column;gap:4px">${alerts.slice(0, 10).map((a) => `<div style="padding:6px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px"><b>${esc(a.device_name || a.device_id)}</b> · <span class="badge err">✕ ${(a.violation_count || 0) + (a.drift_count || 0)}</span> <span class="hint">${esc([...(a.violations || []).map((v) => (v.kind === "missing_required" ? "+ " : "− ") + v.pattern), ...(a.drifts || []).map((d) => `± ${d.changed_lines}`)].join(" · "))}</span></div>`).join("")}</div>${moreRows(alerts.length, 10)}` : ""}
    `, fresh);

    const $ = (id) => box.querySelector(`#v82-cc-${id}`);
    const boxes = [...box.querySelectorAll(".v82-cc-dt")];
    $("cancel").hidden = !box.dataset.editing;
    const edit = (r) => {
      box.dataset.editing = r?.id || "";
      $("name").value = r?.name || "";
      $("req").value = (r?.required_lines || []).join("\n");
      $("forb").value = (r?.forbidden_lines || []).join("\n");
      boxes.forEach((c) => { c.checked = !r || (r.device_types || []).includes(c.value); });
      $("cancel").hidden = !r;
      if (r) $("name").focus();
    };
    $("cancel").addEventListener("click", () => edit(null));
    box.querySelectorAll("[data-cc-edit]").forEach((b) => b.addEventListener("click", () => edit(rules.find((r) => r.id === b.dataset.ccEdit))));

    press($("save"), async () => {
      const name = $("name").value.trim(), id = box.dataset.editing;
      if (!name) { $("name").focus(); return; }
      const lines = (field) => $(field).value.split("\n").map((x) => x.trim()).filter(Boolean);
      await postJson("/api/v82/config-compliance/save", { ...(id ? { id } : {}), name, device_types: boxes.filter((c) => c.checked).map((c) => c.value), required_lines: lines("req"), forbidden_lines: lines("forb") });
      toast(t("commonSaved", "Saved"), "ok");
      await again(true);
    });
    press($("run"), async () => {
      const r = await postJson("/api/v82/config-compliance/run-scheduled", {});
      toast(`✓ ${(r.checked || 0) - (r.drift_count || 0)} · ✕ ${r.drift_count || 0}`, r.drift_count ? "warn" : "ok");
      await again();
    });
    box.querySelectorAll("[data-cc-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(rules.find((r) => r.id === b.dataset.ccDel)?.name || b.dataset.ccDel))) return;
      await postJson("/api/v82/config-compliance/delete", { id: b.dataset.ccDel });
      if (box.dataset.editing === b.dataset.ccDel) edit(null);
      await again();
    }));
  }

  window.Z9OpsWindow.addTab("compliance", () => t("cfgRuleTabCompliance", "Configuration Rules"), render);
})();
