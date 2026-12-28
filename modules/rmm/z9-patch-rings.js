/* Z9 Control Center — Canary patch rings, a tab of the operations hub: updates go to a pilot group first, are evaluated from command results & endpoint health, and then promote to production. */
(() => {
  "use strict";

  const { t, esc, toast, rmmHeaders, fetchJson, postJson, postConfirmed, serverText, drawCard, press, askDelete } = window.Z9Core;
  const { ops, lookup, faultLine } = window.Z9RmmHubs;
  const URL = "/api/v56/rmm-agent/patch-rings";

  const rolloutLabel = (s) => ({ soaking: t("ringRollSoaking", "Soaking"), pilot_running: t("ringRollPilot", "Pilot running"), promoted: t("ringRollPromoted", "Promoted"), halted: t("ringRollHalted", "Halted") }[s] || s);
  const typeLabel = (s) => ({ all: t("ringTypeAll", "OS + 3rd-Party"), os: t("ringTypeOs", "OS Updates Only"), third_party: t("ringType3p", "3rd-Party Apps Only") }[s] || s);

  async function render(box, again, fresh) {
    const [data, found] = await Promise.all([fetchJson(URL, { headers: rmmHeaders() }), lookup("/api/v56/rmm-agent/groups", "groups")]);
    const groups = { ...found, rows: found.rows.map((g) => ({ id: g.id || g.group_id, name: g.name || g.id || g.group_id })) };
    const nameOf = (id) => groups.rows.find((g) => g.id === id)?.name || id;
    const rows = data.rollouts || [];
    const groupSelect = (id, label) => `<select id="${id}" aria-label="${esc(label)}" ${groups.fault ? "disabled" : ""}><option value="">${esc(label)}</option>${groups.rows.map((g) => `<option value="${esc(g.id)}">${esc(g.name)}</option>`).join("")}</select>`;
    drawCard(box, `
      <div style="margin-bottom:10px">
        <strong>${esc(t("ringTitle", "Canary / Patch-Ring Rollouts (Pilot → Production)"))}</strong>
        <div class="hint" style="margin:2px 0 0;font-size:11px">${esc(t("ringActiveDesc", "Sends updates to online endpoints in the Pilot group first, checks command results and endpoint health during the soak window, halts with an alert on failure, and promotes to Production when clean."))}</div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:10px;font-size:12px">
        <input id="v2510-name" type="text" placeholder="${esc(t("ringNamePh", "Rollout name (e.g. Monthly Win Patches)"))}" />
      ${groupSelect("v2510-pilot", t("ringPilot", "Pilot group"))}
      ${groupSelect("v2510-prod", t("ringProd", "Production group"))}
        <select id="v2510-type">
          <option value="all">${esc(t("ringTypeAll", "OS + 3rd-Party"))}</option>
          <option value="os">${esc(t("ringTypeOs", "OS Updates Only"))}</option>
          <option value="third_party">${esc(t("ringType3p", "3rd-Party Apps Only"))}</option>
        </select>
        <input id="v2510-soak" type="number" value="24" min="1" max="168" title="${esc(t("ringSoakHoursTip", "Soak hours"))}" />
        <button type="button" class="btn xs primary" id="v2510-add" ${groups.fault ? "disabled" : ""}>${esc(t("ringStartBtn", "+ Start Canary Rollout"))}</button>
      </div>
      ${faultLine(groups)}
      <div style="overflow:auto">
        <table class="v56-tbl" style="width:100%;font-size:12px">
          <thead><tr><th>${esc(t("commonColName", "Name"))}</th><th>${esc(t("ringColRings", "Pilot → Prod"))}</th><th>${esc(t("ringColSoak", "Soak Until"))}</th><th>${esc(t("commonColStatus", "Status"))}</th><th>${esc(t("ringColActions", "Actions"))}</th></tr></thead>
          <tbody>
            ${rows.length ? rows.map((r) => {
              const pSent = (r.pilot_dispatch?.sent_agents || []).length;
              const dSent = (r.prod_dispatch?.sent_agents || []).length;
              const hs = r.health_summary || {};
              const dispLine = `${t("ringPilotSent", "Pilot")}: ${pSent}${r.prod_dispatch?.dispatched_at ? ` · ${t("ringProdSent", "Prod")}: ${dSent}` : ""}${hs.pending_commands ? ` · ${hs.pending_commands} ${t("ringPendingCmds", "running")}` : ""}`;
              return `<tr>
              <td><strong>${esc(r.name)}</strong><div class="hint" style="margin:0;font-size:11px">${esc(typeLabel(r.patch_type))} · ${esc(dispLine)}</div></td>
              <td>${esc(nameOf(r.pilot_group_id))} → ${esc(nameOf(r.prod_group_id))}</td>
              <td>${esc(window.Z9I18n?.formatTs?.(r.soak_until) || r.soak_until || "")}</td>
              <td><span class="v24-pill ${r.status === "promoted" ? "ok" : (r.status === "halted" ? "err" : "warn")}" style="font-size:10.5px">${esc(rolloutLabel(r.status))}</span>${r.halted_reason ? `<div class="hint" style="margin:0;font-size:11px;color:var(--danger,#ef4444)">${esc(serverText(r.halted_reason_key, r.halted_reason, r.halted_reason_params))}</div>` : ""}</td>
              <td style="white-space:nowrap">
                <button type="button" class="btn xs v2510-eval" data-id="${esc(r.id)}">${esc(t("ringEvalBtn", "Check Health"))}</button>
                <button type="button" class="btn xs primary v2510-prom" data-id="${esc(r.id)}">${esc(t("ringPromoteBtn", "Promote"))}</button>
                <button type="button" class="btn xs v2510-halt" data-id="${esc(r.id)}">${esc(t("ringHaltBtn", "Halt"))}</button>
                <button type="button" class="btn xs v2510-del" data-id="${esc(r.id)}" aria-label="${esc(t("deleteBtn", "Delete"))}" title="${esc(t("deleteBtn", "Delete"))}">✕</button>
              </td>
            </tr>`;
            }).join("") : `<tr><td colspan="5" class="hint">${esc(t("ringEmpty", "No canary patch rollouts yet."))}</td></tr>`}
          </tbody>
        </table>
      </div>`, fresh);
    const $ = (id) => box.querySelector(`#v2510-${id}`);
    press($("add"), async () => {
      if (!$("pilot").value || !$("prod").value) { toast(t("errFillFields", "Fill in the empty fields first."), "err"); return; }
      const r = await postConfirmed(`${URL}/save`, { name: $("name").value, pilot_group_id: $("pilot").value, prod_group_id: $("prod").value, patch_type: $("type").value, soak_hours: Number($("soak").value || 24), auto_promote: true }, t("ringStartBtn", "+ Start Canary Rollout"));
      if (!r) return;
      toast(t("ringCreatedToast", "Canary rollout started."), "ok");
      await again(true);
    });
    const nameBy = (b) => rows.find((r) => r.id === b.dataset.id)?.name || "";
    const ask = (b) => window.Z9UI.confirm(nameBy(b), { title: b.textContent, confirmText: b.textContent });
    const wire = (cls, path, done, question, confirmed = false) => box.querySelectorAll(cls).forEach((b) => press(b, async () => {
      if (question && !(await question(b))) return;
      const r = confirmed
        ? await postConfirmed(`${URL}/${path}`, { id: b.dataset.id }, b.textContent)
        : await postJson(`${URL}/${path}`, { id: b.dataset.id });
      if (confirmed && !r) return;
      toast(done(), "ok");
      await again();
    }));
    wire(".v2510-eval", "evaluate", () => t("ringEvalToast", "Pilot health evaluated."));
    wire(".v2510-prom", "promote", () => t("ringPromToast", "Rollout promoted to Production."), ask, true);
    wire(".v2510-halt", "halt", () => t("ringHaltToast", "Rollout halted."), ask);
    wire(".v2510-del", "delete", () => t("ringDelToast", "Rollout deleted."), (b) => askDelete(nameBy(b)));
  }

  ops.addTab("rings", () => t("ringTabRings", "Canary Patch Rings"), render, "patching");
})();
