/* Z9 Control Center — Off-hours power (Settings): what switching devices off at night saves, and the schedules that do it. */
(() => {
  "use strict";

  const { t, esc, ico, toast, serverText, authHeaders, stepUpHeaders, fetchOk, newSettingsCard, drawCard, loadOrSay, press, askDelete, onTabOpen, say, trMsg } = window.Z9Core;
  const ID = "settings-v61-green-card";
  const title = () => t("offHoursTitle", "Off-Hours Power Savings Calculator");
  const head = () => `${ico("zap", 16)} ${esc(title())}`;
  const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
  const dayName = (d) => new Intl.DateTimeFormat(window.Z9I18n?.getLang?.() || "en", { weekday: "short", timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, 1 + DAYS.indexOf(d))));
  const nameOf = (s) => s.name || (s.targets || []).slice(0, 3).join(", ");
  const post = (what, body, headers) => fetchOk(`/api/v61/green-energy/${what}`, { method: "POST", headers: headers || authHeaders(), body: JSON.stringify(body) });

  const rowHtml = (s, perMonth) => `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border,#334155);border-radius:8px;font-size:11.5px;flex-wrap:wrap">
      <div>
        <strong>${esc(nameOf(s))}</strong> ${s.execute_enabled ? `<span class="badge" style="background:rgba(34,197,94,.18);color:var(--green)">⚡ ${esc(t("offHoursWsActive", "Active"))}</span>` : ""} · ${esc((s.days || []).map(dayName).join(", "))} · ${esc(s.shutdown_time)} → ${esc(s.wake_time)} · <span title="${esc((s.targets || []).join(", "))}">${esc(t("offHoursDevs", "Devices: {n}", { n: (s.targets || []).length }))}</span>
        <span class="badge ok">${esc(perMonth(s.savings || {}))} · ${esc(t("offHoursPerYearCo2", "{kg} kg CO₂ per year", { kg: s.savings?.annual_co2_kg_saved || 0 }))}</span>
      </div>
      <div style="display:flex;gap:4px">
        <button type="button" class="btn xs v61-grn-prev" data-id="${esc(s.id)}">${esc(t("gitLibPreviewBtn", "Preview"))}</button>
        <button type="button" class="btn xs v61-grn-del" data-id="${esc(s.id)}" data-name="${esc(nameOf(s))}">✕</button>
      </div>
    </div>`;

  async function mount(fresh) {
    const card = newSettingsCard(ID, "automation");
    if (!card) return;
    const data = await loadOrSay(card, head(), "/api/v61/green-energy/schedules", () => mount());
    if (!data) return;
    const totals = data.totals || {};
    const perMonth = (x) => t("offHoursPerMonth", "{kwh} kWh / {cost} per month", { kwh: x.monthly_kwh_saved || 0, cost: `${x.monthly_cost_saved || 0} ${totals.currency || "EUR"}` });
    const timeField = (id, value, label) => `<input type="time" id="${id}" value="${value}" title="${esc(label)}" aria-label="${esc(label)}" />`;
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${head()}</h3>
        <span class="badge ok">${esc(perMonth(totals))}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("offHoursDesc", "Works out what switching devices off outside working hours would save in kWh, cost and CO₂. With the box ticked, Z9 also shuts them down through its agent and wakes them with Wake-on-LAN."))}</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:6px;margin-bottom:8px">
        <input type="text" id="v61-grn-name" placeholder="${esc(t("offHoursNamePh", "Schedule name"))}" />
        <input type="text" id="v61-grn-targets" placeholder="${esc(t("offHoursTargetsPh", "MACs or Hostnames (comma-sep)"))}" />
        ${timeField("v61-grn-off", "20:00", t("offHoursOff", "Off from"))}
        ${timeField("v61-grn-on", "07:00", t("offHoursOn", "On again from"))}
        <input type="number" id="v61-grn-watts" value="65" min="1" title="${esc(t("offHoursWatts", "Watts per device"))}" aria-label="${esc(t("offHoursWatts", "Watts per device"))}" />
        <div style="grid-column:1/-1;display:flex;gap:10px;flex-wrap:wrap;font-size:12px" id="v61-grn-days">
          ${DAYS.map((d, i) => `<label class="check-row" style="margin:0"><input type="checkbox" id="v61-grn-day-${d}" value="${d}" ${i < 5 ? "checked" : ""} /><span>${esc(dayName(d))}</span></label>`).join("")}
        </div>
        <div style="grid-column:1/-1;display:flex;gap:12px;flex-wrap:wrap;font-size:12px;align-items:center">
          <label class="check-row" style="margin:0"><input type="checkbox" id="v61-grn-exec" /><span>${esc(t("offHoursExecLbl", "Switch devices automatically (asks confirmation)"))}</span></label>
          <label class="check-row" style="margin:0"><input type="checkbox" id="v61-grn-skip" checked /><span>${esc(t("offHoursSkipUse", "Skip devices in use"))}</span></label>
        </div>
        <button type="button" class="btn xs primary" id="v61-grn-add">+ ${esc(t("offHoursAdd", "Add Schedule"))}</button>
      </div>
      <div id="v61-grn-msg" class="hint" style="font-size:11.5px;margin-bottom:6px"></div>
      <div style="display:flex;flex-direction:column;gap:5px">
        ${(data.schedules || []).map((s) => rowHtml(s, perMonth)).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("offHoursEmpty", "No green power schedules yet."))}</div>`}
      </div>`, fresh);
    const q = (id) => card.querySelector(`#v61-grn-${id}`);
    press(q("add"), async () => {
      const body = {
        name: q("name").value, targets: q("targets").value,
        shutdown_time: q("off").value || "20:00", wake_time: q("on").value || "07:00",
        days: [...card.querySelectorAll("#v61-grn-days input:checked")].map((x) => x.value),
        watts_per_device: Number(q("watts").value || 65),
        execute_enabled: q("exec").checked, skip_in_use: q("skip").checked,
      };
      const headers = body.execute_enabled ? await stepUpHeaders(title()) : authHeaders();
      if (!headers) return;
      await post("save", body, headers);
      toast(t("commonSaved", "Saved"), "ok");
      await mount(true);
    });
    card.querySelectorAll(".v61-grn-prev").forEach((b) => b.addEventListener("click", async () => {
      b.disabled = true;
      try {
        const [off, on] = await Promise.all(["shutdown", "wake"].map((action) => post("run", { id: b.dataset.id, action, dry_run: true })));
        const how = { wol: "Wake-on-LAN", rmm_shutdown: "✓" };
        const list = (r) => (r.results || []).map((x) => `${x.target} (${how[x.method] || serverText(x.detailKey, x.detail, x.detailParams)})`).join(", ");
        say("v61-grn-msg", `🔍 ${t("offHoursOff", "Off from")}: ${list(off)} · ${t("offHoursOn", "On again from")}: ${list(on)}`);
      } catch (e) { say("v61-grn-msg", "❌ " + trMsg(e.message)); }
      b.disabled = false;
    }));
    card.querySelectorAll(".v61-grn-del").forEach((b) => press(b, async () => {
      if (!(await askDelete(b.dataset.name))) return;
      await post("delete", { id: b.dataset.id });
      await mount();
    }));
  }

  function init() {
    mount();
    onTabOpen("tab-settings", () => mount());
  }

  window.addEventListener("z9:langchange", () => { if (document.getElementById(ID)) mount(); });
  init();
})();
