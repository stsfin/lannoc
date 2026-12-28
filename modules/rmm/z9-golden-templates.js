/* Golden endpoint templates (Audit): how endpoints should be set up, which ones differ, and a fix for USB storage and updates. */
(() => {
  "use strict";
  const { t, esc, ico, toast, rmmHeaders, stepUpHeaders, fetchJson, postJson, onTabOpen } = window.Z9Core;
  const ID = "v63-golden-card";
  const API = "/api/v63/golden-templates";
  const $ = (s) => document.getElementById(ID)?.querySelector(s);
  let templates = [];
  let customers = [];
  let editing = "";

  const customerName = (id) => (id ? customers.find((c) => c.id === id)?.name || id : t("commonMspAllCusts", "All Customers"));
  const wanted = (field) => ({
    encryption: t("commonEncryption", "Disk encryption"), pending_updates: t("gldUpd", "Waiting updates, at most"), usb_storage_blocked: t("gldUsb", "USB storage blocked"),
  }[field] || field.replace(/^service:/, ""));

  function fillForm(tpl) {
    const d = tpl?.desired || { bitlocker_required: true, max_pending_updates: 5 };
    editing = tpl?.id || "";
    $("#v63-gtpl-name").value = tpl?.name || "";
    $("#v63-gtpl-cust").value = tpl?.customer_id || "";
    $("#v63-gtpl-bl").checked = Boolean(d.bitlocker_required);
    $("#v63-gtpl-usb").checked = Boolean(d.usb_storage_blocked);
    $("#v63-gtpl-upd").value = d.max_pending_updates;
    $("#v63-gtpl-svc").value = (d.required_services || []).join(", ");
    $("#v63-gtpl-cancel").hidden = !editing;
  }

  async function load() {
    try {
      const [list, cust] = await Promise.all([
        fetchJson(API, { headers: rmmHeaders() }),
        fetchJson("/api/v56/rmm-agent/customers", { headers: rmmHeaders() }).catch(() => ({ customers: [] })),
      ]);
      templates = list.templates || [];
      customers = cust.customers || [];
    } catch (e) { $("#v63-gtpl-list").textContent = e.message; return; }
    const picked = $("#v63-gtpl-cust").value;
    $("#v63-gtpl-cust").innerHTML = `<option value="">${esc(t("commonMspAllCusts", "All Customers"))}</option>` + customers.map((c) => `<option value="${esc(c.id)}">${esc(c.name || c.id)}</option>`).join("");
    $("#v63-gtpl-cust").value = picked;
    $("#v63-gtpl-list").innerHTML = templates.map((x) => `
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;padding:5px 0;border-top:1px solid var(--border)">
        <span style="flex:1;min-width:140px"><strong>${esc(x.name)}</strong> <span class="badge">${esc(customerName(x.customer_id))}</span></span>
        <button type="button" class="btn xs primary" data-check="${esc(x.id)}">${esc(t("v63GoldenCheckBtn", "Check Drift"))}</button>
        <button type="button" class="btn xs" data-edit="${esc(x.id)}">${esc(t("commonRoleEdit", "Edit"))}</button>
        <button type="button" class="btn xs" data-del="${esc(x.id)}">${esc(t("commonDelBtn", "Delete"))}</button>
      </div>`).join("");
  }

  async function check(id) {
    const out = $("#v63-gtpl-out");
    try {
      const r = await fetchJson(`${API}/drift?id=${encodeURIComponent(id)}`, { headers: rmmHeaders() });
      const cross = ico("close", 11);
      out.innerHTML = `
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:8px 0 4px"><strong>${esc(r.template_name)}</strong>
          <span>${esc(t("gldSum", "As wanted: {ok} · different: {bad} · not known: {unk}", { ok: r.compliant_count, bad: r.drift_count, unk: r.unknown_count }))}</span>
          ${r.drift_count ? `<button type="button" class="btn xs primary" data-fix="${esc(id)}">${esc(t("gldFix", "Fix now"))}</button>` : ""}</div>
        <div style="max-height:260px;overflow:auto">${r.results.filter((x) => x.compliant !== true).map((x) => `
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;padding:3px 0">
            <strong>${esc(x.hostname)}</strong>
            ${x.drifts.map((d) => `<span class="badge err" style="display:inline-flex;align-items:center;gap:4px">${cross} ${esc(d.field === "pending_updates" ? t("v75AttUpd", "{n} updates waiting", { n: d.actual }) : wanted(d.field))}</span>`).join("")}
            ${x.unknown.map((f) => `<span class="badge">${esc(wanted(f))}: ${esc(t("commonStUnknown", "Unknown"))}</span>`).join("")}
          </div>`).join("")}</div>
        ${r.results.some((x) => x.unknown.some((u) => u.startsWith("service:"))) ? `<p class="hint" style="margin:6px 0 0">${esc(t("gldSvcOld", "Services are known for 7 days after the service list of an endpoint was read. Read it again on its Services tab, or watch the service there."))}</p>` : ""}`;
    } catch (e) { out.textContent = e.message; }
  }

  async function fix(id) {
    const label = t("gldFix", "Fix now");
    if (!(await window.Z9UI.confirm(t("gldFixQ", "Block USB storage and install the waiting updates on the endpoints that differ? Only endpoints that are online get the commands."), { title: label, confirmText: label, cancelText: t("commonCmdCancel", "Cancel") }))) return;
    const headers = await stepUpHeaders(label, `${API}/remediate`);
    if (!headers) return;
    const r = await postJson(`${API}/remediate`, { id }, headers);
    const byHand = r.manual.map((m) => `${m.hostname} (${m.fields.map(wanted).join(", ")})`).join("; ") || t("commonDcMdmNone", "None");
    const line = document.createElement("div");
    line.textContent = [t("gldFixDone", "Sent to {n} endpoints. Offline: {off}. To do by hand: {man}.", { n: r.queued_count, off: r.skipped_offline, man: byHand }), ...r.failed.map((f) => `${f.hostname}: ${t(f.error_key || "", f.error, f.error_params)}`)].join(" ");
    $("#v63-gtpl-out").prepend(line);
  }

  function render() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    if (document.getElementById(ID)) { load(); return; }
    const c = document.createElement("div");
    c.id = ID;
    c.className = "stats-chart-card";
    c.innerHTML = `
      <div class="settings-card-head"><h3>${ico("shield", 15)} ${esc(t("v63GoldenTitle", "Golden Device Templates & Config Drift"))}</h3></div>
      <p class="hint" style="font-size:11.5px;margin:0 0 8px">${esc(t("gldHint", "Say how your endpoints should be set up and see which ones differ."))}</p>
      <form style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:11.5px">
        <input id="v63-gtpl-name" type="text" maxlength="80" placeholder="${esc(t("commonAppsColName", "Name"))}" style="flex:1;min-width:140px" />
        <select id="v63-gtpl-cust" class="btn xs" aria-label="${esc(t("commonCustomer", "Customer"))}"></select>
        <label class="check-row"><input type="checkbox" id="v63-gtpl-bl" /> ${esc(t("commonEncryption", "Disk encryption"))}</label>
        <label class="check-row"><input type="checkbox" id="v63-gtpl-usb" /> ${esc(t("gldUsb", "USB storage blocked"))}</label>
        <label class="check-row">${esc(t("gldUpd", "Waiting updates, at most"))} <input type="number" id="v63-gtpl-upd" min="0" max="999" style="width:64px" /></label>
        <input id="v63-gtpl-svc" type="text" placeholder="${esc(t("gldSvc", "Services that must run, separated by commas"))}" style="flex:1;min-width:200px" />
        <button type="submit" class="btn xs primary">${esc(t("save", "Save"))}</button>
        <button type="button" class="btn xs" id="v63-gtpl-cancel" hidden>${esc(t("commonCmdCancel", "Cancel"))}</button>
      </form>
      <div id="v63-gtpl-list" style="font-size:12px"></div>
      <div id="v63-gtpl-out" style="font-size:11.5px"></div>`;
    grid.appendChild(c);
    fillForm(null);
    c.querySelector("form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        await postJson(`${API}/save`, {
          ...(editing ? { id: editing } : {}), name: $("#v63-gtpl-name").value, customer_id: $("#v63-gtpl-cust").value,
          bitlocker_required: $("#v63-gtpl-bl").checked, usb_storage_blocked: $("#v63-gtpl-usb").checked, max_pending_updates: $("#v63-gtpl-upd").value,
          required_services: $("#v63-gtpl-svc").value.split(","),
        });
        toast(t("commonSaved", "Saved"), "ok");
        fillForm(null);
        load();
      } catch (e) { toast(e.message, "err"); }
    });
    c.addEventListener("click", async (ev) => {
      const b = ev.target.closest("button");
      if (!b) return;
      try {
        if (b.id === "v63-gtpl-cancel") fillForm(null);
        else if (b.dataset.check) await check(b.dataset.check);
        else if (b.dataset.edit) fillForm(templates.find((x) => x.id === b.dataset.edit));
        else if (b.dataset.fix) await fix(b.dataset.fix);
        else if (b.dataset.del) {
          const tpl = templates.find((x) => x.id === b.dataset.del);
          const label = t("commonDelBtn", "Delete");
          if (!(await window.Z9UI.confirm(`${label}: ${tpl?.name}?`, { title: label, confirmText: label, cancelText: t("commonCmdCancel", "Cancel"), danger: true }))) return;
          await postJson(`${API}/delete`, { id: b.dataset.del });
          $("#v63-gtpl-out").textContent = "";
          fillForm(null);
          await load();
        }
      } catch (e) { toast(e.message, "err"); }
    });
    load();
  }

  render();
  onTabOpen("tab-audit", render);
})();
