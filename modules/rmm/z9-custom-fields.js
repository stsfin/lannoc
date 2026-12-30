/* Z9 Control Center — Own fields of endpoints and customers, a tab of the hub for service providers. Scripts can use their values. */
(() => {
  "use strict";

  const { t, esc, trMsg, toast, rmmHeaders, fetchJson, postJson, drawCard, press, askDelete } = window.Z9Core;
  const { msp, lookup, customers, faultLine, reset } = window.Z9RmmHubs;

  const ftLabel = (s) => ({ text: t("agentCardFtText", "Text"), secret: t("custFieldFtSecretHidden", "Secret (hidden in the console)"), number: t("custFieldFtNumber", "Number"), checkbox: t("custFieldFtCheckbox", "Checkbox") }[s] || s);

  async function render(box, again, fresh) {
    const [data, custs, agents] = await Promise.all([fetchJson("/api/v56/psa/summary", { headers: rmmHeaders() }), customers(), lookup("/api/v56/rmm-agent/list", "agents")]);
    const defs = data.custom_field_defs || [];
    const field = (key, english) => `placeholder="${esc(t(key, english))}" aria-label="${esc(t(key, english))}"`;
    drawCard(box, `
      <div style="font-size:12px">
        <strong>${esc(t("custFieldTitle", "Custom Asset & Customer Fields + Script Variables"))}</strong>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">
          <input id="v275-key" ${field("custFieldKeyPh", "key (e.g. bitlocker_key)")} />
          <input id="v275-lbl" ${field("custFieldDisplayLabelPh", "Display label")} />
          <select id="v275-scope"><option value="asset">${esc(t("custFieldScopeAsset", "Asset"))}</option><option value="customer">${esc(t("commonCustomer", "Customer"))}</option></select>
          <select id="v275-type"><option value="text">${esc(t("agentCardFtText", "Text"))}</option><option value="secret">${esc(t("custFieldFtSecretHidden", "Secret (hidden in the console)"))}</option><option value="number">${esc(t("custFieldFtNumber", "Number"))}</option><option value="checkbox">${esc(t("custFieldFtCheckbox", "Checkbox"))}</option></select>
          <button type="button" class="btn xs primary" id="v275-add">${esc(t("custFieldAddBtn", "+ Add Field"))}</button>
        </div>
        ${defs.length ? defs.map((d) => `<div style="padding:5px 0;border-top:1px solid var(--border);display:flex;align-items:center;gap:6px"><code>{{${esc(d.scope)}.${esc(d.key)}}}</code> — <strong>${esc(d.label)}</strong> <span class="badge" style="font-size:10px">${esc(ftLabel(d.field_type))}</span><button type="button" class="btn xs v275-del" data-scope="${esc(d.scope)}" data-key="${esc(d.key)}" data-lbl="${esc(d.label)}" style="margin-inline-start:auto" title="${esc(t("commonDelBtn", "Delete"))}">✕</button></div>`).join("") : `<div class="hint">${esc(t("custFieldEmpty", "No custom fields defined yet."))}</div>`}
        ${defs.length ? `
        <div style="margin-top:10px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px">${esc(t("custFieldValueTitle", "Set a field value"))}</div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <select id="v275-vkey">${defs.map((d) => `<option value="${esc(d.scope)}|${esc(d.key)}" data-secret="${d.field_type === "secret" ? "1" : ""}">${esc(d.scope)}.${esc(d.key)}</option>`).join("")}</select>
            <select id="v275-vtarget" aria-label="${esc(t("commonCfgTarget", "Target"))}"></select>
            <input id="v275-vval" autocomplete="new-password" ${field("custFieldValuePh", "Value")} />
            <button type="button" class="btn xs primary" id="v275-vsave">${esc(t("custFieldSaveBtn", "Save value"))}</button>
          </div>
          <div id="v275-vsay" class="hint" role="status" style="margin-top:6px;font-size:11px"></div>
          ${faultLine(custs, agents)}
          <div class="hint" style="margin-top:6px;font-size:11px">${esc(t("custFieldUseHint", "Scripts can use {{asset.key}} and {{customer.key}}: they are filled in for each endpoint when the script is sent."))}</div>
        </div>` : ""}
      </div>`, fresh);
    const $ = (id) => box.querySelector(`#v275-${id}`);
    press($("add"), async () => {
      await postJson("/api/v56/psa/custom-fields/def", { key: $("key").value, label: $("lbl").value, scope: $("scope").value, field_type: $("type").value });
      toast(t("custFieldSaved", "Custom field saved."), "ok");
      reset(box, "v275-key", "v275-lbl", "v275-scope", "v275-type");
      await again();
    });
    box.querySelectorAll(".v275-del").forEach((btn) => btn.addEventListener("click", async () => {
      if (!await askDelete(btn.dataset.lbl || btn.dataset.key)) return;
      try {
        await postJson("/api/v56/psa/custom-fields/def/delete", { scope: btn.dataset.scope, key: btn.dataset.key });
        await again();
      } catch (e) { toast(e.message, "err"); }
    }));
    if (!defs.length) return;

    const picked = () => { const [scope, key] = $("vkey").value.split("|"); return { scope, key, secret: Boolean($("vkey").selectedOptions[0].dataset.secret) }; };
    // The endpoints or the customers, whichever the field belongs to
    const showTargets = () => {
      const { scope } = picked(), chosen = box.dataset.target || "";
      const rows = scope === "customer" ? custs.rows.map((c) => [c.id, c.name]) : agents.rows.filter((a) => !a.revoked).map((a) => [a.agent_id, a.hostname]);
      $("vtarget").innerHTML = `<option value="">${esc(scope === "customer" ? t("commonCustomer", "Customer") : t("commonRmmColEndpoint", "Endpoint"))}: —</option>${rows.map(([id, name]) => `<option value="${esc(id)}">${esc(name || id)}</option>`).join("")}`;
      if (rows.some(([id]) => id === chosen)) $("vtarget").value = chosen;
    };
    // The value that is saved now. A secret one is only named, never shown.
    const showValue = async () => {
      const { scope, key, secret } = picked(), target = $("vtarget").value, val = $("vval"), line = $("vsay");
      box.dataset.target = target;
      val.type = secret ? "password" : "text";
      val.value = "";
      line.textContent = "";
      $("vsave").disabled = !target;
      if (!target) return;
      try {
        const saved = (await fetchJson(`/api/v56/psa/custom-fields?scope=${scope}&target_id=${encodeURIComponent(target)}`, { headers: rmmHeaders() })).values?.[key];
        if (!val.isConnected || $("vtarget").value !== target || picked().key !== key || val.value) return;
        if (secret) line.textContent = saved ? t("fieldSecretSet", "A secret value is saved.") : "";
        else val.value = saved ?? "";
      } catch (e) { line.textContent = `⚠️ ${trMsg(e.message)}`; }
    };
    $("vkey").addEventListener("change", () => { showTargets(); showValue(); });
    $("vtarget").addEventListener("change", showValue);
    const typed = fresh === true ? "" : $("vval").value;
    showTargets();
    if (typed) { $("vval").type = picked().secret ? "password" : "text"; } else showValue();
    press($("vsave"), async () => {
      const { scope, key } = picked();
      await postJson("/api/v56/psa/custom-fields/set", { scope, target_id: $("vtarget").value, values: { [key]: $("vval").value } });
      toast(t("custFieldFieldSaved", "Field value saved."), "ok");
      await showValue();
    });
  }

  msp.addTab("fields", () => t("custFieldTabFields", "Custom Fields"), render);
})();
