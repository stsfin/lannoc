/* Z9 Control Center — Policy folders, a tab of the hub for service providers: settings that endpoints inherit from folder to folder. */
(() => {
  "use strict";

  const { t, esc, toast, rmmHeaders, fetchJson, postJson, drawCard, press, askDelete } = window.Z9Core;
  const { msp, customers, nameIn, customerSelect, faultLine } = window.Z9RmmHubs;
  const URL = "/api/v56/policies";

  const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

  function planText(day) {
    if (!day) return t("polUpdParent", "Updates: as the parent folder");
    if (day === "off") return t("polUpdOff", "Updates: not by this folder");
    if (day === "daily") return t("polUpdDaily", "Updates: every day");
    const name = new Date(Date.UTC(2024, 0, 1 + DAYS.indexOf(day))).toLocaleDateString(document.documentElement.lang || undefined, { weekday: "long", timeZone: "UTC" });
    return t("polUpdDay", "Updates: {day}", { day: name });
  }

  function planOf(f) {
    const plan = f.effective?.patch_schedule || {}, last = f.last_updates || {};
    if (!plan.enabled || !plan.time) return "";
    const when = last.at ? ` (${t("epOverUpcLast", "Last run")}: ${window.Z9I18n?.formatTs?.(last.at) || last.at}, ${t("commonSchedSent", "Sent to {n} endpoint(s), skipped {s}", { n: last.sent, s: last.skipped })})` : "";
    return ` · ${esc(`${planText(plan.day_of_week)}, ${plan.time}${when}`)}`;
  }

  async function render(box, again, fresh) {
    const [data, custs] = await Promise.all([fetchJson(URL, { headers: rmmHeaders() }), customers()]);
    const folders = data.folders || [];
    // The folder in the form; none: a new one
    if (fresh === true || !folders.some((f) => f.id === box.dataset.editing)) box.dataset.editing = "";
    drawCard(box, `
      <div style="margin-bottom:10px"><strong>${esc(t("policyPolTitle", "Hierarchical Policy Folders & Inheritance Engine"))}</strong>
        <div class="hint" style="margin-top:4px;font-size:11px">${esc(t("policyPolAppliedHint", "Watched and ignored services, the limits for processor, memory and disk, and the tray name apply to the endpoints in a folder. Planned updates leave out drivers, firmware, previews and new versions of Windows."))}</div></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:10px;font-size:12px">
        <input id="v271-name" type="text" placeholder="${esc(t("policyNamePh", "Policy name (e.g. Acme Servers)"))}" />
        <select id="v271-parent" aria-label="${esc(t("policyRootOpt", "— Root / Base Policy —"))}">
          <option value="">${esc(t("policyRootOpt", "— Root / Base Policy —"))}</option>
          ${folders.map((f) => `<option value="${esc(f.id)}">${esc(f.name)}</option>`).join("")}
        </select>
        ${customerSelect("v271-cust", custs)}
        <input id="v271-svcs" type="text" placeholder="${esc(t("nocProSvcsPh", "Watched services (comma-sep)"))}" />
        <input id="v271-disk" type="number" title="${esc(t("policyDiskPctPh", "Disk % (e.g. 90)"))}" placeholder="${esc(t("policyDiskPctPh", "Disk % (e.g. 90)"))}" min="50" max="99" />
        <input id="v271-brand" type="text" placeholder="${esc(t("policyBrandPh", "Tray brand override"))}" />
        <select id="v271-plan" aria-label="${esc(t("polUpdParent", "Updates: as the parent folder"))}">
          ${["", "off", "daily", ...DAYS].map((d) => `<option value="${d}">${esc(planText(d))}</option>`).join("")}
        </select>
        <input id="v271-time" type="time" title="${esc(t("polUpdAt", "Time by the server's clock"))}" aria-label="${esc(t("polUpdAt", "Time by the server's clock"))}" />
        <label style="display:flex;align-items:center;gap:6px"><input id="v271-restart" type="checkbox" /> ${esc(t("polUpdRestart", "Restart when the updates need it"))}</label>
        <button type="button" class="btn xs primary" id="v271-add">${esc(t("policyAddBtn", "+ Save Policy Folder"))}</button>
        <button type="button" class="btn xs" id="v271-cancel" hidden>${esc(t("cancelBtn", "Cancel"))}</button>
      </div>
      ${faultLine(custs)}
      <div style="display:flex;flex-direction:column;gap:8px">
        ${folders.length ? folders.map((f) => `
          <div style="padding:10px 12px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <div>
                <strong>${esc(f.name)}</strong>
                <span class="badge" style="font-size:10px;margin-inline-start:6px">${Number(f.member_count || 0)} ${esc(t("psaEndpoints", "endpoints"))}</span>
                ${f.customer_id ? `<span class="hint" style="margin-inline-start:6px;font-size:11px">${esc(t("commonCustomer", "Customer"))}: ${esc(nameIn(custs, f.customer_id))}</span>` : ""}
                <span class="hint" style="margin-inline-start:6px;font-size:11px">${(f.chain || []).map((c) => esc(c.name)).join(" → ")}</span>
              </div>
              <span style="display:inline-flex;gap:4px">
                <button type="button" class="btn xs v271-edit" data-id="${esc(f.id)}">${esc(t("commonRoleEdit", "Edit"))}</button>
                <button type="button" class="btn xs v271-del" data-id="${esc(f.id)}" aria-label="${esc(t("deleteBtn", "Delete"))}" title="${esc(t("deleteBtn", "Delete"))}">✕</button>
              </span>
            </div>
            <div class="hint" style="margin:4px 0 0;font-size:11px">
              ${esc(t("policyPolEffDisk", "Disk ≥ {n}%", { n: Number(f.effective?.alert_thresholds?.disk_pct || 90) }))} · ${esc(t("policyPolEffCpu", "CPU ≥ {n}%", { n: Number(f.effective?.alert_thresholds?.cpu_pct || 95) }))} ·
              ${esc(t("policyPolWatched", "Watched services"))}: ${esc((f.effective?.watched_services || []).join(", ") || "—")}
              ${planOf(f)}
              ${f.effective?.tray_brand_name ? ` · ${esc(t("policyPolTray", "Tray name"))}: <strong>${esc(f.effective.tray_brand_name)}</strong>` : ""}
            </div>
          </div>`).join("") : `<div class="hint">${esc(t("policyEmpty", "No policy folders yet. Create a Base Policy and inherit child policies per Customer or role."))}</div>`}
      </div>`, fresh);
    const $ = (id) => box.querySelector(`#v271-${id}`);
    const byId = (id) => folders.find((f) => f.id === id);
    const showForm = () => {
      $("cancel").hidden = !box.dataset.editing;
      $("time").disabled = $("restart").disabled = ["", "off"].includes($("plan").value);
      [...$("parent").options].forEach((o) => { o.disabled = Boolean(o.value) && o.value === box.dataset.editing; });  // not below itself
    };
    const edit = (f) => {
      const own = f?.overrides || {}, cust = $("cust");
      box.dataset.editing = f?.id || "";
      $("name").value = f?.name || "";
      $("parent").value = f?.parent_id || "";
      if (f?.customer_id && ![...cust.options].some((o) => o.value === f.customer_id)) cust.add(new Option(f.customer_id, f.customer_id));
      cust.value = f?.customer_id || "";
      $("svcs").value = (own.watched_services || []).join(", ");
      $("disk").value = own.alert_thresholds?.disk_pct ?? "";
      $("brand").value = own.tray_brand_name || "";
      const plan = own.patch_schedule || {};
      $("plan").value = plan.enabled ? plan.day_of_week : plan.enabled === false ? "off" : "";
      $("time").value = plan.time || "";
      $("restart").checked = Boolean(plan.auto_reboot);
      showForm();
      if (f) $("name").focus();
    };
    showForm();
    $("plan").addEventListener("change", showForm);
    $("cancel").addEventListener("click", () => edit(null));
    box.querySelectorAll(".v271-edit").forEach((b) => b.addEventListener("click", () => edit(byId(b.dataset.id))));
    press($("add"), async () => {
      const old = byId(box.dataset.editing);
      const { watched_services, alert_thresholds, tray_brand_name, patch_schedule, ...overrides } = old?.overrides || {};  // what the form does not show stays
      const svcs = $("svcs").value.split(",").map((x) => x.trim()).filter(Boolean), brand = $("brand").value.trim();
      const { disk_pct, ...limits } = alert_thresholds || {};
      if ($("disk").value) limits.disk_pct = Number($("disk").value);
      if (svcs.length) overrides.watched_services = svcs;
      if (Object.keys(limits).length) overrides.alert_thresholds = limits;
      if (brand) overrides.tray_brand_name = brand;
      const day = $("plan").value;
      if (day === "off") overrides.patch_schedule = { enabled: false };
      else if (day) overrides.patch_schedule = { enabled: true, day_of_week: day, time: $("time").value, auto_reboot: $("restart").checked };
      await postJson(`${URL}/save`, { ...(old ? { id: old.id, description: old.description } : {}), name: $("name").value, parent_id: $("parent").value, customer_id: $("cust").value, overrides });
      toast(t("policySavedToast", "Policy folder saved."), "ok");
      await again(true);
    });
    box.querySelectorAll(".v271-del").forEach((b) => press(b, async () => {
      if (!(await askDelete(byId(b.dataset.id)?.name || ""))) return;
      await postJson(`${URL}/delete`, { id: b.dataset.id });
      if (box.dataset.editing === b.dataset.id) edit(null);
      await again();
    }));
  }

  msp.addTab("policies", () => t("rmmHelpTabPol", "Policy Tree"), render);
})();
