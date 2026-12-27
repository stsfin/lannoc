/* Z9 Control Center — Maintenance windows, a tab of the operations hub: when alerts stay silent, for whom, and the banner on the status page. */
(() => {
  "use strict";

  const { t, esc, toast, rmmHeaders, fetchJson, postJson, drawCard, press, askDelete } = window.LanMapCore;
  const { ops, lookup } = window.LanNocRmmHubs;
  const URL = "/api/v56/maintenance-windows";

  const scopeLabel = (s) => ({ all: t("v259ScopeAll", "All Endpoints"), customer: t("v259ScopeCust", "Customer"), site: t("v259ScopeSite", "Site"), group: t("v259ScopeGroup", "Asset Group"), agent: t("v259ScopeAgent", "Endpoint ID"), device: t("v259ScopeDevice", "Map device (IP / ID / CIDR)") }[s] || s);
  const recLabel = (s) => ({ weekly: t("v259RecWeekly", "Weekly"), daily: t("v259RecDaily", "Daily"), monthly: t("v259RecMonthly", "Monthly"), once: t("v259RecOnce", "One-off") }[s] || s);
  // 0 = Monday, as the server counts; 2024-01-01 was a Monday.
  const dayName = (d) => {
    const lang = (window.LanMapI18n && typeof window.LanMapI18n.getLang === "function" && window.LanMapI18n.getLang()) || document.documentElement.lang || undefined;
    try { return new Intl.DateTimeFormat(lang, { weekday: "short", timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, 1 + Number(d)))); } catch (_) { return String(d); }
  };
  const when = (iso) => window.LanMapI18n?.formatTs?.(iso) || iso;

  // The names behind the IDs, so nobody has to know an ID by heart. null: the ID is typed.
  async function targetsOf(scope) {
    if (scope === "customer" || scope === "group") {
      const list = await lookup(`/api/v56/rmm-agent/${scope}s`, `${scope}s`);
      return { ...list, rows: list.rows.map((x) => [x.id, x.name]) };
    }
    if (scope !== "agent" && scope !== "site") return null;
    const list = await lookup("/api/v56/rmm-agent/list", "agents");
    return { ...list, rows: scope === "agent" ? list.rows.map((a) => [a.agent_id, a.hostname]) : [...new Set(list.rows.map((a) => a.site).filter(Boolean))].map((x) => [x, x]) };
  }

  async function render(box, again, fresh) {
    const data = await fetchJson(URL, { headers: rmmHeaders() });
    const rows = data.windows || [];
    const nowLocal = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16);
    const field = (key, english) => `placeholder="${esc(t(key, english))}" aria-label="${esc(t(key, english))}"`;
    drawCard(box, `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <strong>${esc(t("v259MaintTitle", "Maintenance Windows & Alert Silencing Calendar"))}</strong>
          <span class="v24-pill ${data.active_count ? "warn" : "ok"}" style="margin-left:6px;font-size:10.5px">${data.active_count} ${esc(t("v259ActiveNow", "Active now"))}</span>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:10px;font-size:12px">
        <input id="v259-name" type="text" ${field("v259NamePh", "Window name (e.g. Sunday Patching)")} />
        <select id="v259-scope" aria-label="${esc(t("v259ColScope", "Scope"))}">
          <option value="all">${esc(t("v259ScopeAll", "All Endpoints"))}</option>
          <option value="customer">${esc(t("v259ScopeCust", "Customer"))}</option>
          <option value="site">${esc(t("v259ScopeSite", "Site"))}</option>
          <option value="group">${esc(t("v259ScopeGroup", "Asset Group"))}</option>
          <option value="agent">${esc(t("v259ScopeAgent", "Endpoint ID"))}</option>
          <option value="device">${esc(t("v259ScopeDevice", "Map device (IP / ID / CIDR)"))}</option>
        </select>
        <span id="v259-scope-wrap" hidden><input id="v259-scope-id" type="text" list="v259-scope-list" style="width:100%" /><datalist id="v259-scope-list"></datalist></span>
        <select id="v259-rec" aria-label="${esc(t("v259ColSched", "Schedule"))}">
          <option value="weekly">${esc(t("v259RecWeekly", "Weekly"))}</option>
          <option value="daily">${esc(t("v259RecDaily", "Daily"))}</option>
          <option value="monthly">${esc(t("v259RecMonthly", "Monthly"))}</option>
          <option value="once">${esc(t("v259RecOnce", "One-off"))}</option>
        </select>
        <span id="v259-days" style="display:flex;gap:6px;flex-wrap:wrap;grid-column:1/-1">${[0, 1, 2, 3, 4, 5, 6].map((d) => `<label style="display:inline-flex;gap:3px;align-items:center"><input type="checkbox" value="${d}" ${d === 6 ? "checked" : ""} />${esc(dayName(d))}</label>`).join("")}</span>
        <input id="v259-dom" type="number" value="1" min="1" max="31" title="1–31" hidden />
        <input id="v259-time" type="time" value="02:00" title="HH:MM (UTC)" aria-label="HH:MM (UTC)" />
        <input id="v259-start" type="datetime-local" value="${nowLocal}" aria-label="${esc(t("v259ColSched", "Schedule"))}" hidden />
        <input id="v259-dur" type="number" value="120" min="5" max="10080" ${field("v83DurationMinPh", "Duration (min)")} title="${esc(t("v83DurationMinPh", "Duration (min)"))}" />
        <input id="v259-banner" type="text" ${field("v259BannerPh", "Status page banner message")} />
        <button type="button" class="btn xs primary" id="v259-add">${esc(t("v259AddBtn", "+ Add Maintenance Window"))}</button>
      </div>
      <div style="overflow:auto">
        <table class="v56-tbl" style="width:100%;font-size:12px">
          <thead><tr><th>${esc(t("v259ColName", "Name"))}</th><th>${esc(t("v259ColScope", "Scope"))}</th><th>${esc(t("v259ColSched", "Schedule"))}</th><th>${esc(t("v259ColStatus", "Status"))}</th><th></th></tr></thead>
          <tbody>
            ${rows.length ? rows.map((w) => `<tr>
              <td><strong>${esc(w.name)}</strong>${w.banner_message ? `<div class="hint" style="margin:0;font-size:11px">${esc(w.banner_message)}</div>` : ""}</td>
              <td>${esc(scopeLabel(w.scope_type))}${w.scope_id ? `: <code>${esc(w.scope_id)}</code>` : ""}</td>
              <td>${w.recurrence === "once" ? `${esc(when(w.start_iso))} → ${esc(when(w.end_iso))}` : `${esc(recLabel(w.recurrence))}${w.recurrence === "weekly" ? ` (${esc((w.weekdays || []).map(dayName).join(", "))})` : (w.recurrence === "monthly" ? ` (${Number(w.day_of_month || 1)}.)` : "")} @ ${esc(w.start_time)} ${esc(w.time_zone === "local" ? t("v259LocalTime", "local time") : "UTC")} (${esc(t("v83MinutesShort", "{n} min", { n: Number(w.duration_min) }))})`}</td>
              <td><span class="v24-pill ${w.active_now ? "warn" : "ok"}" style="font-size:10.5px">${w.active_now ? esc(t("v259ActiveBadge", "Silencing Alerts")) : esc(t("v259ScheduledBadge", "Scheduled"))}</span></td>
              <td><button type="button" class="btn xs v259-del" data-id="${esc(w.id)}" aria-label="${esc(t("deleteBtn", "Delete"))}" title="${esc(t("deleteBtn", "Delete"))}">✕</button></td>
            </tr>`).join("") : `<tr><td colspan="5" class="hint">${esc(t("v259Empty", "No maintenance windows configured yet."))}</td></tr>`}
          </tbody>
        </table>
      </div>`, fresh);
    const $ = (id) => box.querySelector(`#v259-${id}`);
    const showFields = () => {
      const rec = $("rec").value;
      $("days").style.display = rec === "weekly" ? "flex" : "none";
      $("dom").hidden = rec !== "monthly";
      $("time").hidden = rec === "once";
      $("start").hidden = rec !== "once";
    };
    $("rec").addEventListener("change", showFields);
    showFields();
    const showTargets = async () => {
      const scope = $("scope").value, list = $("scope-list");
      $("scope-wrap").hidden = scope === "all";
      $("scope-id").placeholder = scopeLabel(scope);
      $("scope-id").setAttribute("aria-label", scopeLabel(scope));
      list.innerHTML = "";
      const targets = await targetsOf(scope);
      if (!targets || $("scope").value !== scope) return;
      list.innerHTML = targets.rows.map(([id, name]) => `<option value="${esc(id)}">${esc(name || id)}</option>`).join("");
      if (targets.fault) toast(targets.fault, "err");
    };
    $("scope").addEventListener("change", () => { $("scope-id").value = ""; showTargets(); });
    showTargets();
    press($("add"), async () => {
      const rec = $("rec").value;
      const payload = {
        name: $("name").value,
        scope_type: $("scope").value,
        scope_id: $("scope-id").value,
        recurrence: rec,
        start_time: $("time").value || "02:00",
        weekdays: [...box.querySelectorAll("#v259-days input:checked")].map((x) => Number(x.value)),
        day_of_month: Number($("dom").value || 1),
        duration_min: Number($("dur").value || 120),
        banner_message: $("banner").value,
        mute_alerts: true,
        show_status_banner: true,
      };
      if (rec === "weekly" && !payload.weekdays.length) { toast(t("maintNoDay", "Pick at least one weekday."), "err"); return; }
      if (rec === "once") {
        const from = new Date($("start").value || Date.now());
        payload.start_iso = from.toISOString();
        payload.end_iso = new Date(from.getTime() + payload.duration_min * 60000).toISOString();
      }
      await postJson(`${URL}/save`, payload);
      toast(t("v259SavedToast", "Maintenance window saved."), "ok");
      await again(true);
    });
    box.querySelectorAll(".v259-del").forEach((b) => press(b, async () => {
      if (!(await askDelete(rows.find((w) => w.id === b.dataset.id)?.name || ""))) return;
      await postJson(`${URL}/delete`, { id: b.dataset.id });
      toast(t("v259DeletedToast", "Maintenance window deleted."), "ok");
      await again();
    }));
  }

  ops.addTab("maint", () => t("v259TabMaint", "Maintenance Windows"), render);
  window.LanMapHelp.registerTopic("rmm_maint", "v259TabMaint", "Maintenance Windows", [
    ["v85HelpMaint1", "Schedule recurring or one-off maintenance windows scoped to All, a Customer, a Site, an Asset Group, or a single endpoint."],
    ["v85HelpMaint2", "During an active window, outage and reboot alerts are silenced and a maintenance banner appears on public Status Pages."],
  ]);
})();
