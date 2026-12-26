/* Z9 Control Center — The two hubs of the RMM page, one for operations and one for service providers: a row of tabs that come from the
 * files of their features (addTab), and what those tabs share. */
(() => {
  "use strict";

  const { t, esc, trMsg, rmmHeaders, fetchJson, tabView } = window.LanMapCore;

  // The RMM page is drawn again all the time. The hub stays the same element, so what is typed in it stays too.
  function hub(order) {
    const tabs = {};
    let current = order[0], root = null, refresh = null;

    function mount(container) {
      if (!container) return;
      // A part of a module that is switched off (Settings → Modules) is not shown.
      const shown = order.map((id) => tabs[id]).filter((x) => x && (window.Z9_ENABLED_MODULES || {})[x.module] !== false);
      const key = [window.LanMapI18n?.getLang?.(), ...shown.map((x) => x.id)].join();
      if (root?.dataset.key === key) {
        container.replaceChildren(root);
        refresh?.();
        return;
      }
      root = document.createElement("div");
      root.className = "settings-card";
      root.style.cssText = "margin:0;gap:12px";
      root.dataset.key = key;
      root.innerHTML = `<div style="display:flex;gap:6px;flex-wrap:wrap;border-bottom:1px solid var(--border);padding-bottom:8px"></div><div></div>`;
      container.replaceChildren(root);
      tabView(root.firstElementChild, root.lastElementChild, shown, current, (id) => { current = id; });
    }
    window.addEventListener("lanmap:langchange", () => { if (root?.isConnected) mount(root.parentElement); });

    const addTab = (id, name, render, module = "") => {
      tabs[id] = { id, name, module, render: (box, again, fresh) => { if (id === current) refresh = again; return render(box, again, fresh); } };
    };
    return { addTab, mount };
  }

  // A list that only helps to choose: the tab also opens without it, and says why it is missing.
  async function lookup(url, name) {
    try { return { rows: (await fetchJson(url, { headers: rmmHeaders() }))[name] || [], fault: "" }; } catch (e) { return { rows: [], fault: trMsg(e.message) }; }
  }
  const customers = () => lookup("/api/v56/rmm-agent/customers", "customers");
  const nameIn = (list, id) => list.rows.find((x) => x.id === id)?.name || id;
  const customerSelect = (id, list) => `<select id="${id}" aria-label="${esc(t("v75Customer", "Customer"))}"><option value="">${esc(t("v75Customer", "Customer"))}: —</option>${list.rows.map((c) => `<option value="${esc(c.id)}">${esc(c.name || c.id)}</option>`).join("")}</select>`;
  const faultLine = (...lists) => [...new Set(lists.map((x) => x.fault).filter(Boolean))].map((f) => `<div class="hint" role="alert" style="margin:0 0 8px;color:var(--danger,#ef4444)">⚠️ ${esc(f)}</div>`).join("");

  // Empties the fields of one form: what is typed in the others of the tab stays.
  const reset = (box, ...ids) => ids.forEach((id) => {
    const el = box.querySelector(`#${id}`);
    if (el.type === "checkbox") el.checked = el.defaultChecked;
    else if (el.options) el.selectedIndex = Math.max(0, [...el.options].findIndex((o) => o.defaultSelected));
    else el.value = el.defaultValue;
  });

  const ops = hub(["maint", "rings", "tls", "containers", "wan", "nocpro"]);
  const msp = hub(["policies", "psa", "portal", "fields", "integrations", "nocpro"]);
  [ops, msp].forEach((h) => h.addTab("nocpro", () => t("v28TabNocPro", "Rules, Probes & Quick Jobs"), (box) => window.LanNocNocPro.renderNocProTab(box)));

  window.LanNocRmmHubs = { ops, msp, lookup, customers, nameIn, customerSelect, faultLine, reset };
})();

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

/* Z9 Control Center — Patch rings, a tab of the operations hub: updates go to a pilot group first and later to the rest. */
(() => {
  "use strict";

  const { t, esc, toast, rmmHeaders, fetchJson, postJson, serverText, drawCard, press, askDelete } = window.LanMapCore;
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
      <div style="margin-bottom:10px"><strong>${esc(t("v2510RingsTitle", "Canary / Patch-Ring Rollouts (Pilot → Production)"))}</strong><div class="hint" style="margin:2px 0 0;font-size:11px">${esc(t("v83NotActiveYet", "Saved only: nothing uses this setting yet."))}</div></div>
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
            ${rows.length ? rows.map((r) => `<tr>
              <td><strong>${esc(r.name)}</strong><div class="hint" style="margin:0;font-size:11px">${esc(typeLabel(r.patch_type))}</div></td>
              <td>${esc(nameOf(r.pilot_group_id))} → ${esc(nameOf(r.prod_group_id))}</td>
              <td>${esc(window.LanMapI18n?.formatTs?.(r.soak_until) || r.soak_until || "")}</td>
              <td><span class="v24-pill ${r.status === "promoted" ? "ok" : (r.status === "halted" ? "err" : "warn")}" style="font-size:10.5px">${esc(rolloutLabel(r.status))}</span>${r.halted_reason ? `<div class="hint" style="margin:0;font-size:11px;color:var(--danger,#ef4444)">${esc(serverText(r.halted_reason_key, r.halted_reason, r.halted_reason_params))}</div>` : ""}</td>
              <td style="white-space:nowrap">
                <button type="button" class="btn xs v2510-eval" data-id="${esc(r.id)}">${esc(t("v2510EvalBtn", "Check Health"))}</button>
                <button type="button" class="btn xs primary v2510-prom" data-id="${esc(r.id)}">${esc(t("v2510PromoteBtn", "Promote"))}</button>
                <button type="button" class="btn xs v2510-halt" data-id="${esc(r.id)}">${esc(t("v2510HaltBtn", "Halt"))}</button>
                <button type="button" class="btn xs v2510-del" data-id="${esc(r.id)}" aria-label="${esc(t("deleteBtn", "Delete"))}" title="${esc(t("deleteBtn", "Delete"))}">✕</button>
              </td>
            </tr>`).join("") : `<tr><td colspan="5" class="hint">${esc(t("v2510Empty", "No canary patch rollouts yet."))}</td></tr>`}
          </tbody>
        </table>
      </div>`, fresh);
    const $ = (id) => box.querySelector(`#v2510-${id}`);
    press($("add"), async () => {
      if (!$("pilot").value || !$("prod").value) { toast(t("errFillFields", "Fill in the empty fields first."), "err"); return; }
      await postJson(`${URL}/save`, { name: $("name").value, pilot_group_id: $("pilot").value, prod_group_id: $("prod").value, patch_type: $("type").value, soak_hours: Number($("soak").value || 24), auto_promote: true });
      toast(t("v2510CreatedToast", "Canary rollout started."), "ok");
      await again(true);
    });
    const nameBy = (b) => rows.find((r) => r.id === b.dataset.id)?.name || "";
    const ask = (b) => window.LanMapUI.confirm(nameBy(b), { title: b.textContent, confirmText: b.textContent });
    const wire = (cls, path, done, question) => box.querySelectorAll(cls).forEach((b) => press(b, async () => {
      if (question && !(await question(b))) return;
      await postJson(`${URL}/${path}`, { id: b.dataset.id });
      toast(done(), "ok");
      await again();
    }));
    wire(".v2510-eval", "evaluate", () => t("v2510EvalToast", "Pilot health evaluated."));
    wire(".v2510-prom", "promote", () => t("v2510PromToast", "Rollout promoted to Production."), ask);
    wire(".v2510-halt", "halt", () => t("v2510HaltToast", "Rollout halted."), ask);
    wire(".v2510-del", "delete", () => t("v2510DelToast", "Rollout deleted."), (b) => askDelete(nameBy(b)));
  }

  ops.addTab("rings", () => t("v2510TabRings", "Canary Patch Rings"), render, "patching");
  window.LanMapHelp.registerTopic("rmm_rings", "v2510TabRings", "Canary Patch Rings", [
    ["v85HelpRings1", "Roll OS and software updates to a Pilot group first, then evaluate Pilot health (stopped watched services, failed installs, crash events) over the soak window."],
    ["v85HelpRings2", "Promote to Production once the Pilot ring is healthy, or Halt immediately if regressions appear."],
  ]);
})();

/* Z9 Control Center — The TLS radar, a tab of the operations hub: which certificates in the network expire soon. */
(() => {
  "use strict";

  const { t, esc, trMsg, toast, rmmHeaders, fetchJson, postJson, drawCard, press, askDelete } = window.LanMapCore;
  const { ops, reset } = window.LanNocRmmHubs;
  const URL = "/api/v56/tls-radar";

  const sevLabel = (s) => ({ ok: t("v83SevOk", "OK"), warning: t("v83SevWarn", "warning"), urgent: t("v83SevUrgent", "urgent"), critical: t("v83SevCritical", "critical"), expired: t("v83SevExpired", "expired"), error: t("v83SevError", "error"), pending: t("v83SevPending", "pending") }[s] || s);
  const pill = (sev) => (sev === "ok" ? "ok" : sev === "warning" ? "warn" : "err");
  const day = (iso) => window.LanMapI18n?.formatTs?.(iso) || iso || "—";

  async function render(box, again, fresh) {
    const data = await fetchJson(URL, { headers: rmmHeaders() });
    const rows = data.targets || [];
    drawCard(box, `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <strong>${esc(t("v2513TlsTitle", "Internal & External TLS Certificate Expiry Radar"))}</strong>
          <span class="v24-pill ${data.expiring_count ? "err" : "ok"}" style="margin-left:6px;font-size:10.5px">${data.expiring_count} ${esc(t("v2513ExpiringSoon", "Expiring ≤30d"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v2513-scan">${esc(t("v2513ScanNow", "Scan All Certificates Now"))}</button>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <input id="v2513-host" type="text" placeholder="${esc(t("v83TlsHostPh", "example.com or 192.168.50.10"))}" style="flex:1;min-width:180px" />
        <input id="v2513-port" type="number" min="1" max="65535" value="443" aria-label="Port" title="Port" style="width:90px" />
        <input id="v2513-lbl" type="text" placeholder="${esc(t("v2513LabelPh", "Label (e.g. Proxmox Web)"))}" style="flex:1;min-width:150px" />
        <button type="button" class="btn xs" id="v2513-add">+ ${esc(t("v2513AddTarget", "Add Target"))}</button>
      </div>
      <div style="overflow:auto">
        <table class="v56-tbl" style="width:100%;font-size:12px">
          <thead><tr><th>${esc(t("v2513ColTarget", "Target"))}</th><th>${esc(t("v2513ColSubject", "Subject / Issuer"))}</th><th>${esc(t("v2513ColExpiry", "Expires"))}</th><th>${esc(t("v259ColStatus", "Status"))}</th><th></th></tr></thead>
          <tbody>
            ${rows.length ? rows.map((row) => {
              const r = row.result || {};
              const dl = typeof r.days_left === "number" ? t("v83DaysShort", "{n} d", { n: r.days_left }) : "—";
              return `<tr>
                <td><strong>${esc(row.label)}</strong><div class="hint" style="margin:0;font-size:11px"><code>${esc(row.host)}:${Number(row.port)}</code> ${row.source === "topology" ? `(${esc(t("v74TabMap", "Map"))})` : ""}</div></td>
                <td>${r.subject_cn ? `${esc(r.subject_cn)}<div class="hint" style="margin:0;font-size:11px">${esc(r.issuer_cn || "")}${r.self_signed ? ` · ${esc(t("v83SelfSigned", "Self-signed"))}` : ""}</div>` : `<span class="hint">${esc(trMsg(r.error) || t("v2513NotScanned", "Not scanned yet"))}</span>`}</td>
                <td>${esc((r.not_after || "").slice(0, 10) || "—")} (${esc(dl)})</td>
                <td><span class="v24-pill ${pill(r.severity || "")}" style="font-size:10.5px">${esc(sevLabel(r.severity || "pending"))}</span></td>
                <td style="white-space:nowrap">
                  ${r.sha256 ? `<button type="button" class="btn xs v2513-insp" data-id="${esc(row.id)}">${esc(t("v2513Inspect", "Inspect"))}</button>` : ""}
                  ${row.source === "custom" ? `<button type="button" class="btn xs v2513-del" data-id="${esc(row.id)}" aria-label="${esc(t("deleteBtn", "Delete"))}" title="${esc(t("deleteBtn", "Delete"))}">✕</button>` : ""}
                </td>
              </tr>`;
            }).join("") : `<tr><td colspan="5" class="hint">${esc(t("v2513Empty", "No TLS targets found. Add a domain or internal host above."))}</td></tr>`}
          </tbody>
        </table>
      </div>
      <div id="v2513-detail" style="margin-top:8px"></div>`, fresh);
    const $ = (id) => box.querySelector(`#v2513-${id}`);
    press($("add"), async () => {
      await postJson(`${URL}/targets/add`, { host: $("host").value, port: Number($("port").value || 443), label: $("lbl").value });
      toast(t("v2513AddedToast", "TLS target added."), "ok");
      reset(box, "v2513-host", "v2513-port", "v2513-lbl");
      await again();
    });
    press($("scan"), async () => {
      toast(t("v2513ScanningToast", "Probing TLS certificates…"));
      await postJson(`${URL}/scan`, {});
      toast(t("v2513ScannedToast", "TLS certificate scan complete."), "ok");
      await again();
    });
    box.querySelectorAll(".v2513-del").forEach((b) => press(b, async () => {
      if (!(await askDelete(rows.find((x) => x.id === b.dataset.id)?.label || ""))) return;
      await postJson(`${URL}/targets/delete`, { id: b.dataset.id });
      await again();
    }));
    box.querySelectorAll(".v2513-insp").forEach((b) => b.addEventListener("click", () => {
      const r = rows.find((x) => x.id === b.dataset.id).result;
      $("detail").innerHTML = `<div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:11.5px;font-family:monospace">
        <div><strong>${esc(t("v83TlsSubject", "Subject"))}:</strong> ${esc(r.subject_cn)} | <strong>${esc(t("v83TlsIssuer", "Issuer"))}:</strong> ${esc(r.issuer_cn)}</div>
        <div><strong>${esc(t("v83TlsValid", "Valid"))}:</strong> ${esc(day(r.not_before))} → ${esc(day(r.not_after))} (${esc(t("v83DaysShort", "{n} d", { n: r.days_left }))})</div>
        <div><strong>${esc(t("v83TlsProtocol", "Protocol"))}:</strong> ${esc(r.protocol)} / ${esc(r.cipher)} | <strong>${esc(t("v83TlsVerified", "Verified"))}:</strong> ${esc(r.verified ? t("v75Yes", "Yes") : t("v83No", "No"))}</div>
        <div><strong>${esc(t("v83TlsSans", "Alternative names (SAN)"))}:</strong> ${esc((r.sans || []).join(", ") || "—")}</div>
        <div><strong>SHA-256:</strong> ${esc(r.sha256)}</div>
      </div>`;
    }));
  }

  ops.addTab("tls", () => t("v2513TabTls", "TLS Cert Radar"), render, "ops_radars");
  window.LanMapHelp.registerTopic("rmm_tls", "v2513TabTls", "TLS Cert Radar", [
    ["v85HelpTls1", "Probe HTTPS, LDAPS, Proxmox, iDRAC, switch, or custom host:port endpoints to track certificate expiry dates and self-signed chains."],
    ["v85HelpTls2", "Alerts trigger at 30, 14, and 7 days before expiry so certificates can be renewed before services break."],
  ]);
})();

/* Z9 Control Center — Containers of all endpoints, a tab of the operations hub: Docker and Podman with logs, start, stop and update. */
(() => {
  "use strict";

  const { t, esc, rmmHeaders, fetchJson, drawCard } = window.LanMapCore;
  const { ops, lookup, faultLine } = window.LanNocRmmHubs;

  const fmtDockerState = (raw) => {
    const k = String(raw || "").trim().toLowerCase();
    if (k === "running") return t("v84DockRunning", "Running");
    if (k === "exited" || k === "stopped") return t("v84DockExited", "Exited");
    if (k === "restarting") return t("v84DockRestarting", "Restarting");
    if (k === "paused") return t("v84DockPaused", "Paused");
    if (k === "created") return t("v84DockCreated", "Created");
    if (k === "dead") return t("v84DockDead", "Dead");
    return String(raw || "");
  };

  async function render(box, again, fresh) {
    const { run, statusLine, can } = window.LanNocEpTools;
    const mayRun = can("rmm_scripting");
    const [data, agents] = await Promise.all([
      fetchJson("/api/v56/rmm-agent/fleet/containers", { headers: rmmHeaders() }),
      mayRun ? lookup("/api/v56/rmm-agent/list", "agents") : { rows: [], fault: "" },
    ]);
    const rows = data.containers || [];
    const hosts = agents.rows.filter((a) => !a.revoked && a.capabilities?.remote_exec);
    const before = box.querySelector(".v2514-line");  // how the last command went stays on the screen
    const told = { text: before?.textContent || "", color: before?.style.color || "" };
    drawCard(box, `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <strong>${esc(t("v2514FleetTitle", "Unified Docker / Podman Fleet View"))}</strong>
          <span class="v24-pill ok" style="margin-left:6px;font-size:10.5px">${Number(data.running || 0)}/${Number(data.total || 0)} ${esc(t("v2514Running", "Running"))}</span>
          ${data.restart_loops ? `<span class="v24-pill err" style="margin-left:4px;font-size:10.5px">${data.restart_loops} ${esc(t("v2514Loops", "Restart loop"))}</span>` : ""}
        </div>
        <input id="v2514-q" type="search" aria-label="${esc(t("v2514SearchPh", "Filter host, container, image…"))}" placeholder="${esc(t("v2514SearchPh", "Filter host, container, image…"))}" style="min-width:220px" />
      </div>
      ${faultLine(agents)}
      ${hosts.length ? `<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;font-size:12px;margin-bottom:6px">
        <select id="v2514-host" aria-label="${esc(t("v2514ColHost", "Host"))}">${hosts.map((a) => `<option value="${esc(a.agent_id)}">${esc(a.hostname || a.agent_id)}</option>`).join("")}</select>
        <button type="button" class="btn xs" id="v2514-scan">${esc(t("v90CtScan", "Look for containers"))}</button></div>` : ""}
      ${statusLine("v2514-line")}
      <div style="overflow:auto">
        <table class="v56-tbl" style="width:100%;font-size:12px">
          <thead><tr><th>${esc(t("v2514ColHost", "Host"))}</th><th>${esc(t("v2514ColName", "Container"))}</th><th>${esc(t("v2514ColImage", "Image"))}</th><th>${esc(t("v259ColStatus", "Status"))}</th><th>${esc(t("v83CpuRam", "CPU / RAM"))}</th><th>${esc(t("v2510ColActions", "Actions"))}</th></tr></thead>
          <tbody id="v2514-tbody">
            ${rows.length ? rows.map((c) => `<tr data-s="${esc((c.hostname + " " + c.name + " " + c.image).toLowerCase())}">
              <td><strong>${esc(c.hostname)}</strong> <span class="badge" style="font-size:10px">${esc(c.runtime)}</span></td>
              <td><code>${esc(c.name || c.id)}</code></td>
              <td style="font-family:monospace;font-size:11px">${esc(c.image)}</td>
              <td><span class="v24-pill ${c.restart_loop ? "err" : (c.state === "running" ? "ok" : "warn")}" style="font-size:10.5px">${esc(fmtDockerState(c.state || c.status))}</span>${c.status && String(c.status).toLowerCase() !== String(c.state || "").toLowerCase() ? `<span class="hint" style="margin-left:5px;font-size:11px">${esc(c.status)}</span>` : ""}</td>
              <td style="font-family:monospace;font-size:11px">${esc(c.cpu || "—")} / ${esc(c.mem || "—")}</td>
              <td style="white-space:nowrap">
                ${[["logs", t("v2514Logs", "Logs")], c.state === "running" ? ["stop", t("v79SvcStop", "Stop")] : ["start", t("v79SvcStart", "Start")],
                  ["restart", t("v2514Restart", "Restart")], ["pull_update", t("v2514PullUpdate", "Pull & Update")]]
                  .map(([a, l]) => `<button type="button" class="btn xs ${a === "pull_update" ? "primary " : ""}v2514-op" data-act="${a}" data-aid="${esc(c.agent_id)}" data-cid="${esc(c.id)}" data-name="${esc(c.name || c.id)}" ${hosts.some((h) => h.agent_id === c.agent_id) ? "" : "disabled"}>${esc(l)}</button>`).join("\n                ")}
              </td>
            </tr>`).join("") : `<tr><td colspan="6" class="hint">${esc(t("v2514Empty", "No containers reported yet. Scan a Docker/Podman host from its endpoint page or telemetry."))}</td></tr>`}
          </tbody>
        </table>
      </div>`, fresh);
    const line = box.querySelector(".v2514-line"), search = box.querySelector("#v2514-q");
    const say = (text, color = "") => { line.textContent = text; line.style.color = color; };
    say(told.text, told.color);
    const filter = () => {
      const q = search.value.trim().toLowerCase();
      box.querySelectorAll("#v2514-tbody tr[data-s]").forEach((tr) => { tr.style.display = tr.dataset.s.includes(q) ? "" : "none"; });
    };
    search.addEventListener("input", filter);
    filter();
    box.querySelectorAll(".v2514-op").forEach((b) => b.addEventListener("click", async () => {
      const act = b.dataset.act;
      const res = await run(b.dataset.aid, "ops/containers", { action: act, container_id: b.dataset.cid }, {
        line, buttons: [...box.querySelectorAll(".v2514-op")].filter((x) => !x.disabled),
        done: act === "logs" ? " " : `${b.textContent}: ${b.dataset.name} · ${t("v87Done", "Done.")}`,
      });
      if (act === "logs") {
        if (res) window.LanMapUI.openModal({ title: `${t("v2514Logs", "Logs")} — ${b.dataset.name}`, icon: "terminal", maxWidth: "900px",
          content: `<pre style="margin:0;max-height:60vh;overflow:auto;font-size:11.5px;white-space:pre-wrap;overflow-wrap:anywhere">${esc(res.output || t("v90CtNoLog", "The container has written nothing."))}</pre>` });
        return;
      }
      if (res && act === "pull_update" && /^OK:latest/m.test(res.output)) say(t("v90CtLatest", "The container already runs the newest image."));
      if (line.isConnected) await again();
    }));
    box.querySelector("#v2514-scan")?.addEventListener("click", async (ev) => {
      const res = await run(box.querySelector("#v2514-host").value, "ops/containers", { action: "list" }, { line, buttons: [ev.currentTarget] });
      if (!res || !line.isConnected) return;
      if (/^OK:0\b|^OK:\s*$/m.test(res.output)) say(t("v90CtNoRuntime", "Neither Docker nor Podman was found on this endpoint."));
      await again();
    });
  }

  ops.addTab("containers", () => t("v2514TabContainers", "Docker / Podman Fleet"), render, "ops_radars");
  window.LanMapHelp.registerTopic("rmm_containers", "v2514TabContainers", "Docker / Podman Fleet", [
    ["v85HelpCont1", "View Docker and Podman containers reported across all RMM hosts in one searchable table, including CPU/RAM and restart-loop warnings."],
    ["v85HelpCont2", "Use Logs, Restart, or Pull & Update to send a signed command directly to the host running that container."],
  ]);
})();

/* Z9 Control Center — Speed tests of the internet connection, a tab of the operations hub: measured against what the contract promises. */
(() => {
  "use strict";

  const { t, esc, toast, rmmHeaders, fetchJson, postJson, drawCard, press } = window.LanMapCore;
  const { ops } = window.LanNocRmmHubs;
  const URL = "/api/v56/wan-speedtest";
  const gradePill = (g) => (/^A/.test(g || "") ? "ok" : (/^[BC]/.test(g || "") ? "warn" : "err"));

  // The last 24 tests, the oldest on the left
  function chart(hist, cfg) {
    const pts = hist.slice(0, 24).reverse();
    if (pts.length < 2) return "";
    const W = 560, H = 120, pad = 12;
    const maxY = Math.max(Number(cfg.contracted_down_mbps || 100), ...pts.map((p) => Math.max(Number(p.down_mbps || 0), Number(p.up_mbps || 0))), 10);
    const sx = (i) => pad + (i / (pts.length - 1)) * (W - pad * 2);
    const sy = (v) => H - pad - (Math.max(0, Number(v || 0)) / maxY) * (H - pad * 2);
    const dPath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${sy(p.down_mbps).toFixed(1)}`).join(" ");
    const uPath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${sy(p.up_mbps).toFixed(1)}`).join(" ");
    const slaY = sy((Number(cfg.contracted_down_mbps || 100) * Number(cfg.sla_min_pct || 80)) / 100);
    return `<div style="margin-bottom:10px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;max-height:130px;display:block">
        <line x1="${pad}" y1="${slaY.toFixed(1)}" x2="${W - pad}" y2="${slaY.toFixed(1)}" stroke="#f59e0b" stroke-dasharray="4 4" stroke-width="1" opacity="0.7" />
        <path d="${dPath}" fill="none" stroke="#38bdf8" stroke-width="2" />
        <path d="${uPath}" fill="none" stroke="#10b981" stroke-width="2" />
      </svg>
      <div style="display:flex;gap:12px;font-size:11px;opacity:.8;margin-top:4px">
        <span style="color:#38bdf8">● ${esc(t("v2517DownMbps", "Download Mbps"))}</span>
        <span style="color:#10b981">● ${esc(t("v2517UpMbps", "Upload Mbps"))}</span>
        <span style="color:#f59e0b">--- ${esc(t("v2517SlaTarget", "SLA Target"))} (${Math.round((Number(cfg.contracted_down_mbps || 100) * Number(cfg.sla_min_pct || 80)) / 100)} Mbps)</span>
      </div>
    </div>`;
  }

  async function render(box, again, fresh) {
    const data = await fetchJson(URL, { headers: rmmHeaders() });
    const cfg = data.config || {};
    const sum = data.summary || {};
    const hist = data.history || [];
    const latest = sum.latest || null;
    drawCard(box, `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <strong>${esc(t("v2517WanTitle", "Scheduled WAN Speedtest, Bufferbloat & ISP SLA Tracker"))}</strong>
          ${latest?.grade ? `<span class="v24-pill ${gradePill(latest.grade)}" style="margin-left:6px;font-size:10.5px">${esc(t("v2517BloatGrade", "Bufferbloat"))}: ${esc(latest.grade)} (+${Number(latest.bloat_ms || 0)}ms)</span>` : ""}
          ${sum.sla_compliance_pct != null ? `<span class="v24-pill ${sum.sla_compliance_pct >= 95 ? "ok" : "warn"}" style="margin-left:4px;font-size:10.5px">SLA: ${Number(sum.sla_compliance_pct)}%</span>` : ""}
        </div>
        <button type="button" class="btn xs primary" id="v2517-run">${esc(t("v2517RunNow", "Run Speedtest Now"))}</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:10px;font-size:12px">
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517IspName", "ISP / Link Name"))}</span><input id="v2517-isp" type="text" value="${esc(cfg.isp_name ?? "Primary WAN")}" /></label>
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517ContractDown", "Contracted Down (Mbps)"))}</span><input id="v2517-cdown" type="number" value="${Number(cfg.contracted_down_mbps ?? 100)}" min="1" /></label>
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517ContractUp", "Contracted Up (Mbps)"))}</span><input id="v2517-cup" type="number" value="${Number(cfg.contracted_up_mbps ?? 50)}" min="1" /></label>
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517SlaMin", "SLA Min %"))}</span><input id="v2517-sla" type="number" value="${Number(cfg.sla_min_pct ?? 80)}" min="10" max="100" /></label>
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517IntervalH", "Schedule (hours)"))}</span><input id="v2517-int" type="number" value="${Number(cfg.interval_hours ?? 6)}" min="1" max="168" /></label>
        <div style="display:flex;flex-direction:column;justify-content:flex-end;gap:4px">
          <label class="check-row"><input type="checkbox" id="v2517-en" ${cfg.enabled ? "checked" : ""} /> ${esc(t("v2517AutoSched", "Auto-Schedule"))}</label>
          <button type="button" class="btn xs" id="v2517-save">${esc(t("v2517SaveCfg", "Save SLA Config"))}</button>
        </div>
      </div>
      ${chart(hist, cfg)}
      <div style="overflow:auto">
        <table class="v56-tbl" style="width:100%;font-size:12px">
          <thead><tr><th>${esc(t("v2517ColTime", "Time"))}</th><th>${esc(t("v2517DownMbps", "Download Mbps"))}</th><th>${esc(t("v2517UpMbps", "Upload Mbps"))}</th><th>${esc(t("v2517ColLatency", "Idle / Loaded / Jitter"))}</th><th>${esc(t("v2517BloatGrade", "Bufferbloat"))}</th><th>SLA</th></tr></thead>
          <tbody>
            ${hist.length ? hist.slice(0, 20).map((h) => `<tr>
              <td style="font-family:monospace;white-space:nowrap">${esc(window.LanMapI18n.formatDateTime(h.ts))}</td>
              <td><strong>${Number(h.down_mbps || 0)}</strong> Mbps <span class="hint">(${Number(h.down_pct || 0)}%)</span></td>
              <td>${h.up_mbps == null ? "—" : `<strong>${Number(h.up_mbps)}</strong> Mbps <span class="hint">(${Number(h.up_pct || 0)}%)</span>`}</td>
              <td style="font-family:monospace">${h.idle_ms ?? "—"} / ${h.loaded_ms ?? "—"} / ±${h.jitter_ms ?? "—"} ms</td>
              <td>${h.grade ? `<span class="v24-pill ${gradePill(h.grade)}" style="font-size:10.5px">${esc(h.grade)} (+${Number(h.bloat_ms || 0)}ms)</span>` : "—"}</td>
              <td><span class="v24-pill ${h.sla_ok ? "ok" : "err"}" style="font-size:10.5px">${h.sla_ok ? esc(t("v2517SlaPass", "Pass")) : esc(t("v2517SlaBreach", "Breach"))}</span></td>
            </tr>`).join("") : `<tr><td colspan="6" class="hint">${esc(t("v2517Empty", "No WAN speedtests recorded yet. Click Run Speedtest Now to measure throughput and bufferbloat."))}</td></tr>`}
          </tbody>
        </table>
      </div>`, fresh);
    const $ = (id) => box.querySelector(`#v2517-${id}`);
    press($("save"), async () => {
      await postJson(`${URL}/config`, {
        isp_name: $("isp").value,
        contracted_down_mbps: Number($("cdown").value || 100),
        contracted_up_mbps: Number($("cup").value || 50),
        sla_min_pct: Number($("sla").value || 80),
        interval_hours: Number($("int").value || 6),
        enabled: $("en").checked,
      });
      toast(t("v2517SavedToast", "WAN Speedtest & ISP SLA configuration saved."), "ok");
      await again(true);
    });
    press($("run"), async () => {
      toast(t("speedRunning", "Speed test running. It takes from 15 seconds to about two minutes."));
      await postJson(`${URL}/run`, {});
      toast(t("v2517DoneToast", "WAN speedtest complete."), "ok");
      window.dispatchEvent(new CustomEvent("lanmap:speedtest", { detail: "rmm" }));
      await again();
    });
  }

  ops.addTab("wan", () => t("v2517TabWan", "WAN Speedtest & SLA"), render, "ops_radars");
  window.LanMapHelp.registerTopic("rmm_wan", "v2517TabWan", "WAN Speedtest & SLA", [
    ["v85HelpWan1", "Run on-demand or scheduled WAN throughput and loaded-latency tests to track download/upload Mbps, jitter, and Bufferbloat grade (A+ to F)."],
    ["v85HelpWan2", "Compare measured speeds against your contracted ISP SLA to spot slowdowns over time."],
  ]);
})();

/* Z9 Control Center — The newest log entries on an endpoint's page: Windows Event Viewer or journalctl, with an explanation by the local AI. */
(() => {
  "use strict";

  const { t, esc, trMsg, rmmHeaders, fetchJson, postJson, serverText, press } = window.LanMapCore;

  const fmtLogLevel = (raw) => {
    const k = String(raw || "").trim().toLowerCase();
    if (k === "error" || k === "err") return t("v84LvlError", "Error");
    if (k === "critical" || k === "crit" || k === "fatal" || k === "alert" || k === "emerg") return t("v84LvlCritical", "Critical");
    if (k === "warning" || k === "warn") return t("v84LvlWarning", "Warning");
    if (k === "information" || k === "info" || k === "notice") return t("v84LvlInfo", "Information");
    if (k === "verbose" || k === "debug") return t("v84LvlDebug", "Debug");
    return String(raw || "");
  };

  function mount(container, agent) {
    if (!container || !agent) return;
    const { isWindows, run, statusLine, can } = window.LanNocEpTools;
    const isWin = isWindows(agent.os);
    const mayRead = !!agent.capabilities?.remote_exec && can("rmm_scripting");
    container.innerHTML = `
      <div class="ep-sec" style="margin-top:10px">
        <div class="ep-sec-h" style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
          <span>${esc(t("v2511LogTitle", "Live Event Viewer & journalctl Log Tailer"))}</span>
          ${isWin
            ? `<select id="v2511-chan" style="font-size:11.5px"><option value="System">${esc(t("v83LogChSystem", "System"))}</option><option value="Application">${esc(t("v83LogChApp", "Application"))}</option><option value="Security">${esc(t("v83LogChSecurity", "Security"))}</option></select>`
            : `<input id="v2511-unit" type="text" placeholder="${esc(t("v83SystemdUnitPh", "systemd unit (optional)"))}" style="font-size:11.5px;width:155px" />`}
          <select id="v2511-lvl" style="font-size:11.5px">
            <option value="all">${esc(t("v2511LvlAll", "All Levels"))}</option>
            <option value="warning">${esc(t("v2511LvlWarn", "Warning+"))}</option>
            <option value="error">${esc(t("v2511LvlErr", "Errors Only"))}</option>
          </select>
          <button type="button" class="btn xs primary" id="v2511-tail" ${mayRead ? "" : "disabled"}>${esc(t("v2511TailBtn", "Fetch Live Logs"))}</button>
          <button type="button" class="btn xs" id="v2511-refresh">${esc(t("v2511RefreshBtn", "Reload"))}</button>
        </div>
        ${statusLine("v2511-line")}
        <div id="v2511-ai-out" style="display:none;margin:6px 0;padding:8px 10px;border-radius:8px;border:1px solid var(--accent,#38bdf8);background:var(--panel2);font-size:12px;white-space:pre-wrap"></div>
        <div id="v2511-rows" style="max-height:300px;overflow:auto;font-size:11.5px"></div>
      </div>`;
    let asked = false; // fetched on this page, so an empty list means there was nothing to show
    const loadSnap = async () => {
      const rowsEl = container.querySelector("#v2511-rows");
      let entries;
      try {
        entries = (await fetchJson(`/api/v56/rmm-agent/ops/logs?agent_id=${encodeURIComponent(agent.agent_id)}`, { headers: rmmHeaders() })).snapshot?.entries || [];
      } catch (e) { rowsEl.innerHTML = `<div class="hint" style="margin:6px 0;color:var(--danger,#ef4444)">⚠️ ${esc(trMsg(e.message))}</div>`; return; }
      if (!entries.length) {
        rowsEl.innerHTML = `<div class="hint" style="margin:6px 0">${esc(asked ? t("v68MgNone", "Nothing matches.") : t("v2511NoLogs", "Click Fetch Live Logs to tail recent events from this endpoint."))}</div>`;
        return;
      }
      rowsEl.innerHTML = `<table class="v56-tbl" style="width:100%;font-size:11.5px">
        <thead><tr><th>${esc(t("v2517ColTime", "Time"))}</th><th>${esc(t("v83ColLevel", "Level"))}</th><th>${esc(t("v74AppsColSrc", "Source"))}</th><th>${esc(t("v41CfgMessage", "Message"))}</th><th></th></tr></thead>
        <tbody>${entries.map((e, i) => `<tr>
          <td style="white-space:nowrap;font-family:monospace">${esc((Date.parse(e.ts) && window.LanMapI18n?.formatTs?.(e.ts)) || e.ts || "")}</td>
          <td><span class="v24-pill ${/err|crit|alert|emerg/i.test(e.level) ? "err" : (/warn/i.test(e.level) ? "warn" : "ok")}" style="font-size:10px">${esc(fmtLogLevel(e.level))}</span></td>
          <td>${esc(e.source)}${e.id ? ` #${Number(e.id)}` : ""}</td>
          <td style="word-break:break-word">${esc(e.message)}</td>
          <td><button type="button" class="btn xs v2511-ai" data-i="${i}">${esc(t("v2511ExplainBtn", "Explain with AI"))}</button></td>
        </tr>`).join("")}</tbody></table>`;
      rowsEl.querySelectorAll(".v2511-ai").forEach((b) => press(b, async () => {
        const out = container.querySelector("#v2511-ai-out");
        out.style.display = "";
        out.textContent = t("v2511AiThinking", "Analyzing log entry with Local AI (Ollama)…");
        try {
          const ex = await postJson("/api/v56/rmm-agent/ops/logs/explain", { entry: entries[Number(b.dataset.i)], os: agent.os });
          out.textContent = `[${ex.source === "ai" ? ex.model : t("v83BuiltinAnalysis", "Built-in Analysis")}]\n${serverText(ex.explanation_key, ex.explanation, ex.explanation_params)}`;
        } catch (e) { out.textContent = `❌ ${trMsg(e.message)}`; }
      }));
    };
    const val = (id, other) => container.querySelector(`#v2511-${id}`)?.value || other;
    container.querySelector("#v2511-tail").addEventListener("click", async (ev) => {
      const ok = await run(agent.agent_id, "ops/logs", { channel: val("chan", "System"), unit: val("unit", ""), level: val("lvl", "all"), lines: 60 },
        { line: container.querySelector(".v2511-line"), buttons: [ev.currentTarget] });
      if (ok) { asked = true; await loadSnap(); }
    });
    press(container.querySelector("#v2511-refresh"), loadSnap);
    loadSnap();
  }

  window.LanNocLogTailer = { mount };
})();
