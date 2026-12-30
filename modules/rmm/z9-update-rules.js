/* Z9 Control Center — Rules for operating system updates, a tab of the scorecard card: which are approved, after how many days. */
(() => {
  "use strict";

  const { t, esc, trMsg, toast, serverText, postJson, postConfirmed, drawCard, press, askDelete } = window.Z9Core;
  const RULES = "/api/v82/patch-policies";
  const ACTIONS = () => ({ approve: t("updRulePpApprove", "Auto-approve"), manual: t("updRulePpManual", "Manual review"), decline: t("flowSchedPpDecline", "Decline") });
  const kind = (c) => ({ security: t("epPageSecurity", "Security"), critical: t("logTailLvlCritical", "Critical"), feature: t("updKindFeature", "Features"), preview: t("updKindPreview", "Previews") }[c] || c);

  function render(box, data, again, fresh) {
    const pe = data.patch_enterprise || { policies: [] };
    const polList = pe.policies || [];
    const polRows = polList.map((p, idx) =>
      `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:5px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
        <span><span class="badge" style="font-size:10px;margin-inline-end:4px">#${idx + 1}</span><b>${esc(p.name)}</b> · ${esc((p.categories || []).map(kind).join(", "))} → <code>${esc(ACTIONS()[p.action] || p.action)}</code> (${esc(t("updRuleDelayDays", "delay {n} d", { n: p.delay_days }))})</span>
        <span style="display:inline-flex;gap:3px;flex-shrink:0">
          <button type="button" class="btn xs" data-move-ppol="${idx}" data-dir="-1" ${idx === 0 ? "disabled" : ""} title="${esc(t("moveUp", "Move up"))}" aria-label="${esc(t("moveUp", "Move up"))}">▲</button>
          <button type="button" class="btn xs" data-move-ppol="${idx}" data-dir="1" ${idx === polList.length - 1 ? "disabled" : ""} title="${esc(t("moveDown", "Move down"))}" aria-label="${esc(t("moveDown", "Move down"))}">▼</button>
          <button type="button" class="btn xs" data-del-ppol="${esc(p.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button>
        </span>
      </div>`
    ).join("");
    drawCard(box, `
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
        <input id="p29-pp-name" type="text" placeholder="${esc(t("updRulePolicyNamePh", "Policy name"))}" aria-label="${esc(t("updRulePolicyNamePh", "Policy name"))}" style="flex:1;min-width:140px" />
        <select id="p29-pp-act">${Object.entries(ACTIONS()).map(([id, name]) => `<option value="${id}">${esc(name)}</option>`).join("")}</select>
        <input id="p29-pp-delay" type="number" min="0" max="90" value="3" style="width:66px" title="${esc(t("updRuleDelayDaysTip", "Delay (days)"))}" aria-label="${esc(t("updRuleDelayDaysTip", "Delay (days)"))}" />
        <button type="button" class="btn xs primary" id="p29-pp-add">+ ${esc(t("updRuleAddPolicyBtn", "Add Policy"))}</button>
        <button type="button" class="btn xs" id="p29-pp-eval">${esc(t("updRuleEvalPatchesBtn", "Evaluate Now"))}</button>
      </div>
      <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;margin-bottom:8px"><input type="checkbox" id="p29-pp-auto" ${pe.auto_install ? "checked" : ""} /> ${esc(t("updRulePatchAutoInstall", "Install approved updates automatically (checked every 15 minutes)"))}</label>
      <div style="display:flex;flex-direction:column;gap:5px">${polRows}</div>`, fresh);
    const $ = (id) => box.querySelector(`#p29-pp-${id}`);
    press($("add"), async () => {
      await postJson(`${RULES}/save`, { name: $("name").value.trim(), action: $("act").value, delay_days: Number($("delay").value || 0), categories: ["security", "critical"] });
      toast(t("commonSavedToast", "Saved"), "ok");
      await again(true);
    });
    const auto = $("auto");
    auto.addEventListener("change", async () => {
      const url = "/api/v82/patch-enterprise/auto-install", body = { enabled: auto.checked };
      auto.disabled = true;
      try {
        if (await (auto.checked ? postConfirmed(url, body, t("updRulePatchAutoInstall", "Install approved updates automatically (checked every 15 minutes)")) : postJson(url, body))) {
          auto.defaultChecked = body.enabled;
          toast(t("commonSavedToast", "Saved"), "ok");
        }
      } catch (e) { toast(trMsg(e.message), "err"); }
      auto.checked = auto.defaultChecked;
      auto.disabled = false;
    });
    press($("eval"), async () => {
      const r = await postConfirmed("/api/v82/patch-enterprise/evaluate-now", {}, t("scoreTabPatch", "Patch Policies"));  // it installs what they approve
      if (!r) return;
      const failed = r.failed || [];
      failed.slice(0, 5).forEach((f) => toast(`${f.hostname}: ${serverText(f.error_key, f.error, f.error_params)}`, "err"));
      if (failed.length > 5) toast(serverText("listMore", "+{n} more", { n: failed.length - 5 }), "err");
      toast(t("updRulePatchesEvaluated", "Evaluated {n} pending patches ({d} endpoints dispatched).", { n: r.evaluated || 0, d: r.dispatched_endpoints || 0 }), "ok");
    });
    box.querySelectorAll("[data-move-ppol]").forEach((b) => press(b, async () => {
      const ids = polList.map((p) => p.id), i = Number(b.dataset.movePpol), j = i + Number(b.dataset.dir);
      [ids[i], ids[j]] = [ids[j], ids[i]];
      await postJson(`${RULES}/reorder`, { ordered_ids: ids });
      await again();
    }));
    box.querySelectorAll("[data-del-ppol]").forEach((b) => press(b, async () => {
      if (!(await askDelete(polList.find((p) => p.id === b.dataset.delPpol)?.name || ""))) return;
      await postJson(`${RULES}/delete`, { id: b.dataset.delPpol });
      await again();
    }));
  }

  window.Z9FleetScorecard.addTab("patch", () => t("scoreTabPatch", "Patch Policies"), render);
})();
