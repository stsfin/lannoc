/* Z9 Control Center — Canary patch rings, a tab of the operations hub: updates go to a pilot group first, are evaluated from command results & endpoint health, and then promote to production. */
(() => {
  "use strict";

  const { t, esc, toast, rmmHeaders, fetchJson, postJson, postConfirmed, serverText, drawCard, press, askDelete } = window.LanMapCore;
  const { ops, lookup, faultLine } = window.LanNocRmmHubs;
  const URL = "/api/v56/rmm-agent/patch-rings";

  const rolloutLabel = (s) => ({ soaking: t("v83RollSoaking", "Soaking"), pilot_running: t("v83RollPilot", "Pilot running"), promoted: t("v83RollPromoted", "Promoted"), halted: t("v83RollHalted", "Halted") }[s] || s);
  const typeLabel = (s) => ({ all: t("v2510TypeAll", "OS + 3rd-Party"), os: t("v2510TypeOs", "OS Updates Only"), third_party: t("v2510Type3p", "3rd-Party Apps Only") }[s] || s);

  async function render(box, again, fresh) {
    const [data, found] = await Promise.all([fetchJson(URL, { headers: rmmHeaders() }), lookup("/api/v56/rmm-agent/groups", "groups")]);
    const groups = { ...found, rows: found.rows.map((g) => ({ id: g.id || g.group_id, name: g.name || g.id || g.group_id })) };
    const nameOf = (id) => groups.rows.find((g) => g.id === id)?.name || id;
    const rows = data.rollouts || [];
    const groupSelect = (id, label) => `<select id="${id}" aria-label="${esc(label)}" ${groups.fault ? "disabled" : ""}><option value="">${esc(label)}</option>${groups.rows.map((g) => `<option value="${esc(g.id)}">${esc(g.name)}</option>`).join("")}</select>`;
    drawCard(box, `
      <div style="margin-bottom:10px">
        <strong>${esc(t("v2510RingsTitle", "Canary / Patch-Ring Rollouts (Pilot → Production)"))}</strong>
        <div class="hint" style="margin:2px 0 0;font-size:11px">${esc(t("v2510RingsActiveDesc", "Sends updates to online endpoints in the Pilot group first, checks command results and endpoint health during the soak window, halts with an alert on failure, and promotes to Production when clean."))}</div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:10px;font-size:12px">
        <input id="v2510-name" type="text" placeholder="${esc(t("v2510NamePh", "Rollout name (e.g. Monthly Win Patches)"))}" />
      ${groupSelect("v2510-pilot", t("ringPilot", "Pilot group"))}
      ${groupSelect("v2510-prod", t("ringProd", "Production group"))}
        <select id="v2510-type">
          <option value="all">${esc(t("v2510TypeAll", "OS + 3rd-Party"))}</option>
          <option value="os">${esc(t("v2510TypeOs", "OS Updates Only"))}</option>
          <option value="third_party">${esc(t("v2510Type3p", "3rd-Party Apps Only"))}</option>
        </select>
        <input id="v2510-soak" type="number" value="24" min="1" max="168" title="${esc(t("v83SoakHoursTip", "Soak hours"))}" />
        <button type="button" class="btn xs primary" id="v2510-add" ${groups.fault ? "disabled" : ""}>${esc(t("v2510StartBtn", "+ Start Canary Rollout"))}</button>
      </div>
      ${faultLine(groups)}
      <div style="overflow:auto">
        <table class="v56-tbl" style="width:100%;font-size:12px">
          <thead><tr><th>${esc(t("v259ColName", "Name"))}</th><th>${esc(t("v2510ColRings", "Pilot → Prod"))}</th><th>${esc(t("v2510ColSoak", "Soak Until"))}</th><th>${esc(t("v259ColStatus", "Status"))}</th><th>${esc(t("v2510ColActions", "Actions"))}</th></tr></thead>
          <tbody>
            ${rows.length ? rows.map((r) => {
              const pSent = (r.pilot_dispatch?.sent_agents || []).length;
              const dSent = (r.prod_dispatch?.sent_agents || []).length;
              const hs = r.health_summary || {};
              const dispLine = `${t("v2510PilotSent", "Pilot")}: ${pSent}${r.prod_dispatch?.dispatched_at ? ` · ${t("v2510ProdSent", "Prod")}: ${dSent}` : ""}${hs.pending_commands ? ` · ${hs.pending_commands} ${t("v2510PendingCmds", "running")}` : ""}`;
              return `<tr>
              <td><strong>${esc(r.name)}</strong><div class="hint" style="margin:0;font-size:11px">${esc(typeLabel(r.patch_type))} · ${esc(dispLine)}</div></td>
              <td>${esc(nameOf(r.pilot_group_id))} → ${esc(nameOf(r.prod_group_id))}</td>
              <td>${esc(window.LanMapI18n?.formatTs?.(r.soak_until) || r.soak_until || "")}</td>
              <td><span class="v24-pill ${r.status === "promoted" ? "ok" : (r.status === "halted" ? "err" : "warn")}" style="font-size:10.5px">${esc(rolloutLabel(r.status))}</span>${r.halted_reason ? `<div class="hint" style="margin:0;font-size:11px;color:var(--danger,#ef4444)">${esc(serverText(r.halted_reason_key, r.halted_reason, r.halted_reason_params))}</div>` : ""}</td>
              <td style="white-space:nowrap">
                <button type="button" class="btn xs v2510-eval" data-id="${esc(r.id)}">${esc(t("v2510EvalBtn", "Check Health"))}</button>
                <button type="button" class="btn xs primary v2510-prom" data-id="${esc(r.id)}">${esc(t("v2510PromoteBtn", "Promote"))}</button>
                <button type="button" class="btn xs v2510-halt" data-id="${esc(r.id)}">${esc(t("v2510HaltBtn", "Halt"))}</button>
                <button type="button" class="btn xs v2510-del" data-id="${esc(r.id)}" aria-label="${esc(t("deleteBtn", "Delete"))}" title="${esc(t("deleteBtn", "Delete"))}">✕</button>
              </td>
            </tr>`;
            }).join("") : `<tr><td colspan="5" class="hint">${esc(t("v2510Empty", "No canary patch rollouts yet."))}</td></tr>`}
          </tbody>
        </table>
      </div>`, fresh);
    const $ = (id) => box.querySelector(`#v2510-${id}`);
    press($("add"), async () => {
      if (!$("pilot").value || !$("prod").value) { toast(t("errFillFields", "Fill in the empty fields first."), "err"); return; }
      const r = await postConfirmed(`${URL}/save`, { name: $("name").value, pilot_group_id: $("pilot").value, prod_group_id: $("prod").value, patch_type: $("type").value, soak_hours: Number($("soak").value || 24), auto_promote: true }, t("v2510StartBtn", "+ Start Canary Rollout"));
      if (!r) return;
      toast(t("v2510CreatedToast", "Canary rollout started."), "ok");
      await again(true);
    });
    const nameBy = (b) => rows.find((r) => r.id === b.dataset.id)?.name || "";
    const ask = (b) => window.LanMapUI.confirm(nameBy(b), { title: b.textContent, confirmText: b.textContent });
    const wire = (cls, path, done, question, confirmed = false) => box.querySelectorAll(cls).forEach((b) => press(b, async () => {
      if (question && !(await question(b))) return;
      const r = confirmed
        ? await postConfirmed(`${URL}/${path}`, { id: b.dataset.id }, b.textContent)
        : await postJson(`${URL}/${path}`, { id: b.dataset.id });
      if (confirmed && !r) return;
      toast(done(), "ok");
      await again();
    }));
    wire(".v2510-eval", "evaluate", () => t("v2510EvalToast", "Pilot health evaluated."));
    wire(".v2510-prom", "promote", () => t("v2510PromToast", "Rollout promoted to Production."), ask, true);
    wire(".v2510-halt", "halt", () => t("v2510HaltToast", "Rollout halted."), ask);
    wire(".v2510-del", "delete", () => t("v2510DelToast", "Rollout deleted."), (b) => askDelete(nameBy(b)));
  }

  ops.addTab("rings", () => t("v2510TabRings", "Canary Patch Rings"), render, "patching");
})();
