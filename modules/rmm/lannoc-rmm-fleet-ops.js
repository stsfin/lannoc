/* Z9 Control Center — Fleet Operations UI (Maintenance Windows, 25.10 Canary Patch-Rings,
 * 25.11 Live Event/journalctl Log Tailer + Ollama Explain, 25.12 Admin/sudo Drift Radar,
 * 25.13 TLS Certificate Expiry Radar, 25.14 Unified Docker/Podman Fleet View).
 */
(function () {
  "use strict";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k, fb) => (window.LanMapI18n && typeof window.LanMapI18n.t === "function" ? window.LanMapI18n.t(k, fb) : (fb || k));
  // {name} placeholders filled from params (server data, counts).
  const tf = (k, fb, p) => String(t(k, fb)).replace(/\{(\w+)\}/g, (m, x) => (p && Object.prototype.hasOwnProperty.call(p, x) ? String(p[x]) : m));
  const scopeLabel = (s) => ({ all: t("v259ScopeAll", "All Endpoints"), customer: t("v259ScopeCust", "Customer"), site: t("v259ScopeSite", "Site"), group: t("v259ScopeGroup", "Asset Group"), agent: t("v259ScopeAgent", "Endpoint ID"), device: t("v259ScopeDevice", "Map device (IP / ID / CIDR)") }[s] || s);
  const recLabel = (s) => ({ weekly: t("v259RecWeekly", "Weekly"), daily: t("v259RecDaily", "Daily"), monthly: t("v259RecMonthly", "Monthly"), once: t("v259RecOnce", "One-off") }[s] || s);
  // 0 = Monday, as the server counts; 2024-01-01 was a Monday.
  const dayName = (d) => {
    const lang = (window.LanMapI18n && typeof window.LanMapI18n.getLang === "function" && window.LanMapI18n.getLang()) || document.documentElement.lang || undefined;
    try { return new Intl.DateTimeFormat(lang, { weekday: "short", timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, 1 + Number(d)))); } catch (_) { return String(d); }
  };
  const rolloutLabel = (s) => ({ soaking: t("v83RollSoaking", "Soaking"), pilot_running: t("v83RollPilot", "Pilot running"), promoted: t("v83RollPromoted", "Promoted"), halted: t("v83RollHalted", "Halted") }[s] || s);
  const sevLabel = (s) => ({ ok: t("v83SevOk", "OK"), warning: t("v83SevWarn", "warning"), urgent: t("v83SevUrgent", "urgent"), critical: t("v83SevCritical", "critical"), expired: t("v83SevExpired", "expired"), error: t("v83SevError", "error"), pending: t("v83SevPending", "pending") }[s] || s);
  // The shared toast lives on LanMapUI (window.showToast does not exist, so messages were dropped).
  const toast = (msg, kind) => { const ui = window.LanMapUI; if (ui && typeof ui.toast === "function") ui.toast(msg, kind || "ok"); else console.log("[Z9 Control Center]", msg); };
  const hdrs = () => {
    const h = { "Content-Type": "application/json" };
    if (window.LANMAP_ADMIN_PIN) h["X-Admin-Pin"] = window.LANMAP_ADMIN_PIN;
    return h;
  };
  const api = async (url, opts) => {
    const r = await fetch(url, opts || {});
    const j = await r.json().catch(() => ({ ok: false, error: `HTTP ${r.status}` }));
    if (!r.ok || j.ok === false) {
      const msg = j.error_key ? tf(j.error_key, j.error || `HTTP ${r.status}`, j.error_params || {}) : (j.error || `HTTP ${r.status}`);
      throw new Error(msg);
    }
    return j;
  };
  const fmtLogLevel = (raw) => {
    const k = String(raw || "").trim().toLowerCase();
    if (k === "error" || k === "err") return t("v84LvlError", "Error");
    if (k === "critical" || k === "crit" || k === "fatal" || k === "alert" || k === "emerg") return t("v84LvlCritical", "Critical");
    if (k === "warning" || k === "warn") return t("v84LvlWarning", "Warning");
    if (k === "information" || k === "info" || k === "notice") return t("v84LvlInfo", "Information");
    if (k === "verbose" || k === "debug") return t("v84LvlDebug", "Debug");
    return String(raw || "");
  };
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

  // Module switches (Settings > Modules); a part of a module that is switched off is not shown.
  const modOn = (k) => !k || (window.Z9_ENABLED_MODULES || {})[k] !== false;
  const TAB_MODULE = { rings: "patching", tls: "ops_radars", containers: "ops_radars", wan: "ops_radars" };
  let _opsTab = "maint"; // maint | rings | tls | containers

  // ── 25.9 Maintenance Windows & Alert Silencing ─────────────────────────────
  async function renderMaint(box) {
    box.innerHTML = `<div class="hint">${esc(t("v25Loading", "Loading…"))}</div>`;
    let data;
    try { data = await api("/api/v56/maintenance-windows"); } catch (e) { box.innerHTML = `<div class="hint" style="color:var(--danger,#ef4444)">${esc(e.message)}</div>`; return; }
    const rows = data.windows || [];
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <strong>${esc(t("v259MaintTitle", "Maintenance Windows & Alert Silencing Calendar"))}</strong>
          <span class="v24-pill ${data.active_count ? "warn" : "ok"}" style="margin-left:6px;font-size:10.5px">${data.active_count} ${esc(t("v259ActiveNow", "Active now"))}</span>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:10px;font-size:12px">
        <input id="v259-name" type="text" placeholder="${esc(t("v259NamePh", "Window name (e.g. Sunday Patching)"))}" />
        <select id="v259-scope">
          <option value="all">${esc(t("v259ScopeAll", "All Endpoints"))}</option>
          <option value="customer">${esc(t("v259ScopeCust", "Customer"))}</option>
          <option value="site">${esc(t("v259ScopeSite", "Site"))}</option>
          <option value="group">${esc(t("v259ScopeGroup", "Asset Group"))}</option>
          <option value="agent">${esc(t("v259ScopeAgent", "Endpoint ID"))}</option>
          <option value="device">${esc(t("v259ScopeDevice", "Map device (IP / ID / CIDR)"))}</option>
        </select>
        <span id="v259-scope-wrap" hidden><input id="v259-scope-id" type="text" list="v259-scope-list" placeholder="ID" style="width:100%" /><datalist id="v259-scope-list"></datalist></span>
        <select id="v259-rec">
          <option value="weekly">${esc(t("v259RecWeekly", "Weekly"))}</option>
          <option value="daily">${esc(t("v259RecDaily", "Daily"))}</option>
          <option value="monthly">${esc(t("v259RecMonthly", "Monthly"))}</option>
          <option value="once">${esc(t("v259RecOnce", "One-off"))}</option>
        </select>
        <span id="v259-days" style="display:flex;gap:6px;flex-wrap:wrap;grid-column:1/-1">${[0, 1, 2, 3, 4, 5, 6].map((d) => `<label style="display:inline-flex;gap:3px;align-items:center"><input type="checkbox" value="${d}" ${d === 6 ? "checked" : ""} />${esc(dayName(d))}</label>`).join("")}</span>
        <input id="v259-dom" type="number" value="1" min="1" max="31" title="1–31" hidden />
        <input id="v259-time" type="text" value="02:00" placeholder="HH:MM (UTC)" title="HH:MM (UTC)" />
        <input id="v259-start" type="datetime-local" hidden />
        <input id="v259-dur" type="number" value="120" min="5" max="10080" placeholder="${esc(t("v83DurationMinPh", "Duration (min)"))}" />
        <input id="v259-banner" type="text" placeholder="${esc(t("v259BannerPh", "Status page banner message"))}" />
        <button type="button" class="btn xs primary" id="v259-add">${esc(t("v259AddBtn", "+ Add Maintenance Window"))}</button>
      </div>
      <div style="overflow:auto">
        <table class="v56-tbl" style="width:100%;font-size:12px">
          <thead><tr><th>${esc(t("v259ColName", "Name"))}</th><th>${esc(t("v259ColScope", "Scope"))}</th><th>${esc(t("v259ColSched", "Schedule"))}</th><th>${esc(t("v259ColStatus", "Status"))}</th><th></th></tr></thead>
          <tbody>
            ${rows.length ? rows.map((w) => `<tr>
              <td><strong>${esc(w.name)}</strong>${w.banner_message ? `<div class="hint" style="margin:0;font-size:11px">${esc(w.banner_message)}</div>` : ""}</td>
              <td>${esc(scopeLabel(w.scope_type))}${w.scope_id ? `: <code>${esc(w.scope_id)}</code>` : ""}</td>
              <td>${w.recurrence === "once" ? `${esc(w.start_iso)} → ${esc(w.end_iso)}` : `${esc(recLabel(w.recurrence))}${w.recurrence === "weekly" ? ` (${esc((w.weekdays || []).map(dayName).join(", "))})` : (w.recurrence === "monthly" ? ` (${Number(w.day_of_month || 1)}.)` : "")} @ ${esc(w.start_time)} ${esc(w.time_zone === "local" ? t("v259LocalTime", "local time") : "UTC")} (${esc(tf("v83MinutesShort", "{n} min", { n: Number(w.duration_min) }))})`}</td>
              <td><span class="v24-pill ${w.active_now ? "warn" : "ok"}" style="font-size:10.5px">${w.active_now ? esc(t("v259ActiveBadge", "Silencing Alerts")) : esc(t("v259ScheduledBadge", "Scheduled"))}</span></td>
              <td><button type="button" class="btn xs v259-del" data-id="${esc(w.id)}">✕</button></td>
            </tr>`).join("") : `<tr><td colspan="5" class="hint">${esc(t("v259Empty", "No maintenance windows configured yet."))}</td></tr>`}
          </tbody>
        </table>
      </div>`;
    const scopeSel = box.querySelector("#v259-scope");
    const recSel = box.querySelector("#v259-rec");
    const showFields = () => {
      const rec = recSel.value;
      box.querySelector("#v259-days").style.display = rec === "weekly" ? "flex" : "none";
      box.querySelector("#v259-dom").hidden = rec !== "monthly";
      box.querySelector("#v259-time").hidden = rec === "once";
      box.querySelector("#v259-start").hidden = rec !== "once";
    };
    recSel.addEventListener("change", showFields);
    showFields();
    const nowLocal = new Date(Date.now() - new Date().getTimezoneOffset() * 60000);
    box.querySelector("#v259-start").value = nowLocal.toISOString().slice(0, 16);
    // The names behind the IDs, so nobody has to know an ID by heart.
    scopeSel.addEventListener("change", async () => {
      const st = scopeSel.value;
      box.querySelector("#v259-scope-wrap").hidden = st === "all";
      box.querySelector("#v259-scope-id").value = "";
      const list = box.querySelector("#v259-scope-list");
      list.innerHTML = "";
      let opts = [];
      try {
        if (st === "customer") opts = ((await api("/api/v56/rmm-agent/customers", { headers: hdrs() })).customers || []).map((c) => [c.id, c.name]);
        else if (st === "group") opts = ((await api("/api/v56/rmm-agent/groups", { headers: hdrs() })).groups || []).map((g) => [g.id, g.name]);
        else if (st === "agent" || st === "site") {
          const ags = (await api("/api/v56/rmm-agent/list", { headers: hdrs() })).agents || [];
          opts = st === "agent" ? ags.map((a) => [a.agent_id, a.hostname]) : [...new Set(ags.map((a) => a.site).filter(Boolean))].map((x) => [x, x]);
        }
      } catch (_) { /* the ID can still be typed */ }
      if (scopeSel.value === st) list.innerHTML = opts.map(([id, name]) => `<option value="${esc(id)}">${esc(name || id)}</option>`).join("");
    });
    box.querySelector("#v259-add")?.addEventListener("click", async () => {
      try {
        const rec = box.querySelector("#v259-rec").value;
        const payload = {
          name: box.querySelector("#v259-name").value,
          scope_type: box.querySelector("#v259-scope").value,
          scope_id: box.querySelector("#v259-scope-id").value,
          recurrence: rec,
          start_time: box.querySelector("#v259-time").value || "02:00",
          weekdays: [...box.querySelectorAll("#v259-days input:checked")].map((x) => Number(x.value)),
          day_of_month: Number(box.querySelector("#v259-dom").value || 1),
          duration_min: Number(box.querySelector("#v259-dur").value || 120),
          banner_message: box.querySelector("#v259-banner").value,
          mute_alerts: true,
          show_status_banner: true,
        };
        if (rec === "once") {
          const from = new Date(box.querySelector("#v259-start").value || Date.now());
          payload.start_iso = from.toISOString();
          payload.end_iso = new Date(from.getTime() + payload.duration_min * 60000).toISOString();
        }
        await api("/api/v56/maintenance-windows/save", { method: "POST", headers: hdrs(), body: JSON.stringify(payload) });
        toast(t("v259SavedToast", "Maintenance window saved."));
        renderMaint(box);
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelectorAll(".v259-del").forEach((b) => b.addEventListener("click", async () => {
      try {
        await api("/api/v56/maintenance-windows/delete", { method: "POST", headers: hdrs(), body: JSON.stringify({ id: b.dataset.id }) });
        toast(t("v259DeletedToast", "Maintenance window deleted."));
        renderMaint(box);
      } catch (e) { toast(e.message, "err"); }
    }));
  }

  // ── 25.10 Canary / Patch-Ring Rollouts ─────────────────────────────────────
  async function renderRings(box) {
    box.innerHTML = `<div class="hint">${esc(t("v25Loading", "Loading…"))}</div>`;
    let data;
    try { data = await api("/api/v56/rmm-agent/patch-rings"); } catch (e) { box.innerHTML = `<div class="hint" style="color:var(--danger,#ef4444)">${esc(e.message)}</div>`; return; }
    const rows = data.rollouts || [];
    box.innerHTML = `
      <div style="margin-bottom:10px"><strong>${esc(t("v2510RingsTitle", "Canary / Patch-Ring Rollouts (Pilot → Production)"))}</strong><div class="hint" style="margin:2px 0 0;font-size:11px">${esc(t("v83NotActiveYet", "Saved only: nothing uses this setting yet."))}</div></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:10px;font-size:12px">
        <input id="v2510-name" type="text" placeholder="${esc(t("v2510NamePh", "Rollout name (e.g. Monthly Win Patches)"))}" />
        <input id="v2510-pilot" type="text" placeholder="${esc(t("v2510PilotPh", "Pilot Group ID"))}" />
        <input id="v2510-prod" type="text" placeholder="${esc(t("v2510ProdPh", "Production Group ID"))}" />
        <select id="v2510-type">
          <option value="all">${esc(t("v2510TypeAll", "OS + 3rd-Party"))}</option>
          <option value="os">${esc(t("v2510TypeOs", "OS Updates Only"))}</option>
          <option value="third_party">${esc(t("v2510Type3p", "3rd-Party Apps Only"))}</option>
        </select>
        <input id="v2510-soak" type="number" value="24" min="1" max="168" title="${esc(t("v83SoakHoursTip", "Soak hours"))}" />
        <button type="button" class="btn xs primary" id="v2510-add">${esc(t("v2510StartBtn", "+ Start Canary Rollout"))}</button>
      </div>
      <div style="overflow:auto">
        <table class="v56-tbl" style="width:100%;font-size:12px">
          <thead><tr><th>${esc(t("v259ColName", "Name"))}</th><th>${esc(t("v2510ColRings", "Pilot → Prod"))}</th><th>${esc(t("v2510ColSoak", "Soak Until"))}</th><th>${esc(t("v259ColStatus", "Status"))}</th><th>${esc(t("v2510ColActions", "Actions"))}</th></tr></thead>
          <tbody>
            ${rows.length ? rows.map((r) => `<tr>
              <td><strong>${esc(r.name)}</strong><div class="hint" style="margin:0;font-size:11px">${esc(r.patch_type === "os" ? t("v2510TypeOs", "OS Updates Only") : (r.patch_type === "all" ? t("v2510TypeAll", "OS + 3rd-Party") : r.patch_type))}</div></td>
              <td><code>${esc(r.pilot_group_id)}</code> → <code>${esc(r.prod_group_id)}</code></td>
              <td>${esc(r.soak_until || "")}</td>
              <td><span class="v24-pill ${r.status === "promoted" ? "ok" : (r.status === "halted" ? "err" : "warn")}" style="font-size:10.5px">${esc(rolloutLabel(r.status))}</span>${r.halted_reason ? `<div class="hint" style="margin:0;font-size:11px;color:var(--danger,#ef4444)">${esc(r.halted_reason_key ? tf(r.halted_reason_key, r.halted_reason, r.halted_reason_params) : r.halted_reason)}</div>` : ""}</td>
              <td style="white-space:nowrap">
                <button type="button" class="btn xs v2510-eval" data-id="${esc(r.id)}">${esc(t("v2510EvalBtn", "Check Health"))}</button>
                <button type="button" class="btn xs primary v2510-prom" data-id="${esc(r.id)}">${esc(t("v2510PromoteBtn", "Promote"))}</button>
                <button type="button" class="btn xs v2510-halt" data-id="${esc(r.id)}">${esc(t("v2510HaltBtn", "Halt"))}</button>
                <button type="button" class="btn xs v2510-del" data-id="${esc(r.id)}">✕</button>
              </td>
            </tr>`).join("") : `<tr><td colspan="5" class="hint">${esc(t("v2510Empty", "No canary patch rollouts yet."))}</td></tr>`}
          </tbody>
        </table>
      </div>`;
    box.querySelector("#v2510-add")?.addEventListener("click", async () => {
      try {
        await api("/api/v56/rmm-agent/patch-rings/save", {
          method: "POST", headers: hdrs(),
          body: JSON.stringify({
            name: box.querySelector("#v2510-name").value,
            pilot_group_id: box.querySelector("#v2510-pilot").value,
            prod_group_id: box.querySelector("#v2510-prod").value,
            patch_type: box.querySelector("#v2510-type").value,
            soak_hours: Number(box.querySelector("#v2510-soak").value || 24),
            auto_promote: true,
          }),
        });
        toast(t("v2510CreatedToast", "Canary rollout started."));
        renderRings(box);
      } catch (e) { toast(e.message, "err"); }
    });
    const wire = (cls, url, msg) => box.querySelectorAll(cls).forEach((b) => b.addEventListener("click", async () => {
      try { await api(url, { method: "POST", headers: hdrs(), body: JSON.stringify({ id: b.dataset.id }) }); toast(msg); renderRings(box); } catch (e) { toast(e.message, "err"); }
    }));
    wire(".v2510-eval", "/api/v56/rmm-agent/patch-rings/evaluate", t("v2510EvalToast", "Pilot health evaluated."));
    wire(".v2510-prom", "/api/v56/rmm-agent/patch-rings/promote", t("v2510PromToast", "Rollout promoted to Production."));
    wire(".v2510-halt", "/api/v56/rmm-agent/patch-rings/halt", t("v2510HaltToast", "Rollout halted."));
    wire(".v2510-del", "/api/v56/rmm-agent/patch-rings/delete", t("v2510DelToast", "Rollout deleted."));
  }

  // ── 25.13 TLS Certificate Expiry Radar ─────────────────────────────────────
  async function renderTls(box) {
    box.innerHTML = `<div class="hint">${esc(t("v25Loading", "Loading…"))}</div>`;
    let data;
    try { data = await api("/api/v56/tls-radar"); } catch (e) { box.innerHTML = `<div class="hint" style="color:var(--danger,#ef4444)">${esc(e.message)}</div>`; return; }
    const rows = data.targets || [];
    const pill = (sev) => sev === "ok" ? "ok" : (sev === "warning" ? "warn" : "err");
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <strong>${esc(t("v2513TlsTitle", "Internal & External TLS Certificate Expiry Radar"))}</strong>
          <span class="v24-pill ${data.expiring_count ? "err" : "ok"}" style="margin-left:6px;font-size:10.5px">${data.expiring_count} ${esc(t("v2513ExpiringSoon", "Expiring ≤30d"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v2513-scan">${esc(t("v2513ScanNow", "Scan All Certificates Now"))}</button>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <input id="v2513-host" type="text" placeholder="${esc(t("v83TlsHostPh", "example.com or 192.168.50.10"))}" style="flex:1;min-width:180px" />
        <input id="v2513-port" type="number" value="443" style="width:90px" />
        <input id="v2513-lbl" type="text" placeholder="${esc(t("v2513LabelPh", "Label (e.g. Proxmox Web)"))}" style="flex:1;min-width:150px" />
        <button type="button" class="btn xs" id="v2513-add">+ ${esc(t("v2513AddTarget", "Add Target"))}</button>
      </div>
      <div style="overflow:auto">
        <table class="v56-tbl" style="width:100%;font-size:12px">
          <thead><tr><th>${esc(t("v2513ColTarget", "Target"))}</th><th>${esc(t("v2513ColSubject", "Subject / Issuer"))}</th><th>${esc(t("v2513ColExpiry", "Expires"))}</th><th>${esc(t("v259ColStatus", "Status"))}</th><th></th></tr></thead>
          <tbody>
            ${rows.length ? rows.map((row) => {
              const r = row.result || {};
              const dl = typeof r.days_left === "number" ? tf("v83DaysShort", "{n} d", { n: r.days_left }) : "—";
              return `<tr>
                <td><strong>${esc(row.label)}</strong><div class="hint" style="margin:0;font-size:11px"><code>${esc(row.host)}:${Number(row.port)}</code> (${esc(row.source)})</div></td>
                <td>${r.subject_cn ? `${esc(r.subject_cn)}<div class="hint" style="margin:0;font-size:11px">${esc(r.issuer_cn || "")}${r.self_signed ? ` · ${esc(t("v83SelfSigned", "Self-signed"))}` : ""}</div>` : `<span class="hint">${esc(r.error || t("v2513NotScanned", "Not scanned yet"))}</span>`}</td>
                <td>${esc((r.not_after || "").slice(0, 10) || "—")} (${esc(dl)})</td>
                <td><span class="v24-pill ${pill(r.severity || "")}" style="font-size:10.5px">${esc(sevLabel(r.severity || "pending"))}</span></td>
                <td style="white-space:nowrap">
                  ${r.sha256 ? `<button type="button" class="btn xs v2513-insp" data-sha="${esc(r.sha256)}" data-info="${esc(JSON.stringify(r))}">${esc(t("v2513Inspect", "Inspect"))}</button>` : ""}
                  ${row.source === "custom" ? `<button type="button" class="btn xs v2513-del" data-id="${esc(row.id)}">✕</button>` : ""}
                </td>
              </tr>`;
            }).join("") : `<tr><td colspan="5" class="hint">${esc(t("v2513Empty", "No TLS targets found. Add a domain or internal host above."))}</td></tr>`}
          </tbody>
        </table>
      </div>
      <div id="v2513-detail" style="margin-top:8px"></div>`;
    box.querySelector("#v2513-add")?.addEventListener("click", async () => {
      try {
        await api("/api/v56/tls-radar/targets/add", {
          method: "POST", headers: hdrs(),
          body: JSON.stringify({ host: box.querySelector("#v2513-host").value, port: Number(box.querySelector("#v2513-port").value || 443), label: box.querySelector("#v2513-lbl").value }),
        });
        toast(t("v2513AddedToast", "TLS target added."));
        renderTls(box);
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelector("#v2513-scan")?.addEventListener("click", async () => {
      try {
        toast(t("v2513ScanningToast", "Probing TLS certificates…"));
        await api("/api/v56/tls-radar/scan", { method: "POST", headers: hdrs(), body: "{}" });
        toast(t("v2513ScannedToast", "TLS certificate scan complete."));
        renderTls(box);
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelectorAll(".v2513-del").forEach((b) => b.addEventListener("click", async () => {
      try { await api("/api/v56/tls-radar/targets/delete", { method: "POST", headers: hdrs(), body: JSON.stringify({ id: b.dataset.id }) }); renderTls(box); } catch (e) { toast(e.message, "err"); }
    }));
    box.querySelectorAll(".v2513-insp").forEach((b) => b.addEventListener("click", () => {
      const r = JSON.parse(b.dataset.info || "{}");
      const d = box.querySelector("#v2513-detail");
      if (!d) return;
      d.innerHTML = `<div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:11.5px;font-family:monospace">
        <div><strong>${esc(t("v83TlsSubject", "Subject"))}:</strong> ${esc(r.subject_cn)} | <strong>${esc(t("v83TlsIssuer", "Issuer"))}:</strong> ${esc(r.issuer_cn)}</div>
        <div><strong>${esc(t("v83TlsValid", "Valid"))}:</strong> ${esc(r.not_before)} → ${esc(r.not_after)} (${esc(tf("v83DaysShort", "{n} d", { n: r.days_left }))})</div>
        <div><strong>${esc(t("v83TlsProtocol", "Protocol"))}:</strong> ${esc(r.protocol)} / ${esc(r.cipher)} | <strong>${esc(t("v83TlsVerified", "Verified"))}:</strong> ${esc(r.verified ? t("v75Yes", "Yes") : t("v83No", "No"))}</div>
        <div><strong>${esc(t("v83TlsSans", "Alternative names (SAN)"))}:</strong> ${esc((r.sans || []).join(", ") || "—")}</div>
        <div><strong>SHA-256:</strong> ${esc(r.sha256)}</div>
      </div>`;
    }));
  }

  // ── 25.14 Unified Docker / Podman Fleet View ───────────────────────────────
  async function renderContainers(box) {
    box.innerHTML = `<div class="hint">${esc(t("v25Loading", "Loading…"))}</div>`;
    let data;
    try { data = await api("/api/v56/rmm-agent/fleet/containers"); } catch (e) { box.innerHTML = `<div class="hint" style="color:var(--danger,#ef4444)">${esc(e.message)}</div>`; return; }
    const rows = data.containers || [];
    const { run, statusLine, can } = window.LanNocEpTools;
    const hosts = can("rmm_scripting") ? ((await api("/api/v56/rmm-agent/list", { headers: hdrs() }).catch(() => ({}))).agents || []).filter((a) => !a.revoked && a.capabilities?.remote_exec) : [];
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <strong>${esc(t("v2514FleetTitle", "Unified Docker / Podman Fleet View"))}</strong>
          <span class="v24-pill ok" style="margin-left:6px;font-size:10.5px">${Number(data.running || 0)}/${Number(data.total || 0)} ${esc(t("v2514Running", "Running"))}</span>
          ${data.restart_loops ? `<span class="v24-pill err" style="margin-left:4px;font-size:10.5px">${data.restart_loops} ${esc(t("v2514Loops", "Restart loop"))}</span>` : ""}
        </div>
        <input id="v2514-q" type="text" placeholder="${esc(t("v2514SearchPh", "Filter host, container, image…"))}" style="min-width:220px" />
      </div>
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
      </div>`;
    box.querySelector("#v2514-q")?.addEventListener("input", (ev) => {
      const q = (ev.target.value || "").toLowerCase();
      box.querySelectorAll("#v2514-tbody tr[data-s]").forEach((tr) => { tr.style.display = tr.dataset.s.includes(q) ? "" : "none"; });
    });
    const line = box.querySelector(".v2514-line");
    // Draws the new list and keeps the last message and the chosen endpoint.
    const reload = async (msg, bad, host = box.querySelector("#v2514-host")?.value) => {
      await renderContainers(box);
      const l = box.querySelector(".v2514-line");
      if (l) { l.textContent = msg; l.style.color = bad ? "var(--danger,#ef4444)" : ""; }
      const h = box.querySelector("#v2514-host");
      if (h && host) h.value = host;
    };
    box.querySelectorAll(".v2514-op").forEach((b) => b.addEventListener("click", async () => {
      const act = b.dataset.act;
      const res = await run(b.dataset.aid, "ops/containers", { action: act, container_id: b.dataset.cid }, {
        line, buttons: [...box.querySelectorAll(".v2514-op")],
        done: act === "logs" ? " " : `${b.textContent}: ${b.dataset.name} · ${t("v87Done", "Done.")}`,
      });
      if (act === "logs") {
        if (res) window.LanMapUI.openModal({ title: `${t("v2514Logs", "Logs")} — ${b.dataset.name}`, icon: "terminal", maxWidth: "900px",
          content: `<pre style="margin:0;max-height:60vh;overflow:auto;font-size:11.5px;white-space:pre-wrap;overflow-wrap:anywhere">${esc(res.output || t("v90CtNoLog", "The container has written nothing."))}</pre>` });
        return;
      }
      if (box.isConnected) await reload(res && act === "pull_update" && /^OK:latest/m.test(res.output) ? t("v90CtLatest", "The container already runs the newest image.") : line.textContent, !res);
    }));
    box.querySelector("#v2514-scan")?.addEventListener("click", async (ev) => {
      const aid = box.querySelector("#v2514-host").value;
      const res = await run(aid, "ops/containers", { action: "list" }, { line, buttons: [ev.currentTarget] });
      const none = res && /^OK:0\b|^OK:\s*$/m.test(res.output);
      if (res && box.isConnected) await reload(none ? t("v90CtNoRuntime", "Neither Docker nor Podman was found on this endpoint.") : line.textContent, false, aid);
    });
  }

  // ── 25.17 Scheduled WAN Speedtest, Bufferbloat & ISP SLA Tracker ───────────
  async function renderWan(box) {
    box.innerHTML = `<div class="hint">${esc(t("v25Loading", "Loading…"))}</div>`;
    let data;
    try { data = await api("/api/v56/wan-speedtest"); } catch (e) { box.innerHTML = `<div class="hint" style="color:var(--danger,#ef4444)">${esc(e.message)}</div>`; return; }
    const cfg = data.config || {};
    const sum = data.summary || {};
    const hist = data.history || [];
    const latest = sum.latest || null;
    const gradePill = (g) => (/^A/.test(g || "") ? "ok" : (/^[BC]/.test(g || "") ? "warn" : "err"));

    // Build crisp SVG trend chart (chronological order)
    const pts = hist.slice(0, 24).reverse();
    let svgHtml = "";
    if (pts.length >= 2) {
      const W = 560, H = 120, pad = 12;
      const maxY = Math.max(Number(cfg.contracted_down_mbps || 100), ...pts.map((p) => Math.max(Number(p.down_mbps || 0), Number(p.up_mbps || 0))), 10);
      const sx = (i) => pad + (i / (pts.length - 1)) * (W - pad * 2);
      const sy = (v) => H - pad - (Math.max(0, Number(v || 0)) / maxY) * (H - pad * 2);
      const dPath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${sy(p.down_mbps).toFixed(1)}`).join(" ");
      const uPath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${sy(p.up_mbps).toFixed(1)}`).join(" ");
      const slaY = sy((Number(cfg.contracted_down_mbps || 100) * Number(cfg.sla_min_pct || 80)) / 100);
      svgHtml = `<div style="margin-bottom:10px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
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

    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <strong>${esc(t("v2517WanTitle", "Scheduled WAN Speedtest, Bufferbloat & ISP SLA Tracker"))}</strong>
          ${latest?.grade ? `<span class="v24-pill ${gradePill(latest.grade)}" style="margin-left:6px;font-size:10.5px">${esc(t("v2517BloatGrade", "Bufferbloat"))}: ${esc(latest.grade)} (+${Number(latest.bloat_ms || 0)}ms)</span>` : ""}
          ${sum.sla_compliance_pct != null ? `<span class="v24-pill ${sum.sla_compliance_pct >= 95 ? "ok" : "warn"}" style="margin-left:4px;font-size:10.5px">SLA: ${Number(sum.sla_compliance_pct)}%</span>` : ""}
        </div>
        <button type="button" class="btn xs primary" id="v2517-run">${esc(t("v2517RunNow", "Run Speedtest Now"))}</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:10px;font-size:12px">
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517IspName", "ISP / Link Name"))}</span><input id="v2517-isp" type="text" value="${esc(cfg.isp_name || "Primary WAN")}" /></label>
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517ContractDown", "Contracted Down (Mbps)"))}</span><input id="v2517-cdown" type="number" value="${Number(cfg.contracted_down_mbps || 100)}" min="1" /></label>
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517ContractUp", "Contracted Up (Mbps)"))}</span><input id="v2517-cup" type="number" value="${Number(cfg.contracted_up_mbps || 50)}" min="1" /></label>
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517SlaMin", "SLA Min %"))}</span><input id="v2517-sla" type="number" value="${Number(cfg.sla_min_pct || 80)}" min="10" max="100" /></label>
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517IntervalH", "Schedule (hours)"))}</span><input id="v2517-int" type="number" value="${Number(cfg.interval_hours || 6)}" min="1" max="168" /></label>
        <div style="display:flex;flex-direction:column;justify-content:flex-end;gap:4px">
          <label class="check-row"><input type="checkbox" id="v2517-en" ${cfg.enabled ? "checked" : ""} /> ${esc(t("v2517AutoSched", "Auto-Schedule"))}</label>
          <button type="button" class="btn xs" id="v2517-save">${esc(t("v2517SaveCfg", "Save SLA Config"))}</button>
        </div>
      </div>
      ${svgHtml}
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
      </div>`;
    box.querySelector("#v2517-save")?.addEventListener("click", async () => {
      try {
        await api("/api/v56/wan-speedtest/config", {
          method: "POST", headers: hdrs(),
          body: JSON.stringify({
            isp_name: box.querySelector("#v2517-isp").value,
            contracted_down_mbps: Number(box.querySelector("#v2517-cdown").value || 100),
            contracted_up_mbps: Number(box.querySelector("#v2517-cup").value || 50),
            sla_min_pct: Number(box.querySelector("#v2517-sla").value || 80),
            interval_hours: Number(box.querySelector("#v2517-int").value || 6),
            enabled: Boolean(box.querySelector("#v2517-en").checked),
          }),
        });
        toast(t("v2517SavedToast", "WAN Speedtest & ISP SLA configuration saved."));
        renderWan(box);
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelector("#v2517-run")?.addEventListener("click", async () => {
      const btn = box.querySelector("#v2517-run");
      if (btn) btn.disabled = true;
      toast(t("speedRunning", "Speed test running. It takes from 15 seconds to about two minutes."));
      try {
        await api("/api/v56/wan-speedtest/run", { method: "POST", headers: hdrs(), body: "{}" });
        toast(t("v2517DoneToast", "WAN speedtest complete."));
        window.dispatchEvent(new CustomEvent("lanmap:speedtest", { detail: "rmm" }));
        renderWan(box);
      } catch (e) {
        toast(e.message, "err");
        if (btn) btn.disabled = false;
      }
    });
  }

  function mountOps25Hub(container) {
    if (!container) return;
    if (!modOn(TAB_MODULE[_opsTab])) _opsTab = "maint";
    container.innerHTML = `
      <div class="settings-card" style="margin:0;gap:12px">
        <div style="display:flex;gap:6px;flex-wrap:wrap;border-bottom:1px solid var(--border);padding-bottom:8px">
          <button type="button" class="btn xs ${_opsTab === "maint" ? "primary" : ""}" data-o25="maint">${esc(t("v259TabMaint", "Maintenance Windows"))}</button>
          <button type="button" class="btn xs ${_opsTab === "rings" ? "primary" : ""}" data-o25="rings">${esc(t("v2510TabRings", "Canary Patch Rings"))}</button>
          <button type="button" class="btn xs ${_opsTab === "tls" ? "primary" : ""}" data-o25="tls">${esc(t("v2513TabTls", "TLS Cert Radar"))}</button>
          <button type="button" class="btn xs ${_opsTab === "containers" ? "primary" : ""}" data-o25="containers">${esc(t("v2514TabContainers", "Docker / Podman Fleet"))}</button>
          <button type="button" class="btn xs ${_opsTab === "wan" ? "primary" : ""}" data-o25="wan">${esc(t("v2517TabWan", "WAN Speedtest & SLA"))}</button>
          <button type="button" class="btn xs ${_opsTab === "nocpro" ? "primary" : ""}" data-o25="nocpro">${esc(t("v28TabNocPro", "Rules, Probes & Quick Jobs"))}</button>
        </div>
        <div id="v25-ops-body"></div>
      </div>`;
    container.querySelectorAll("[data-o25]").forEach((b) => b.classList.toggle("hidden", !modOn(TAB_MODULE[b.dataset.o25])));
    container.querySelectorAll("[data-o25]").forEach((b) => b.addEventListener("click", () => {
      _opsTab = b.dataset.o25;
      mountOps25Hub(container);
    }));
    const body = container.querySelector("#v25-ops-body");
    if (_opsTab === "maint") renderMaint(body);
    else if (_opsTab === "rings") renderRings(body);
    else if (_opsTab === "tls") renderTls(body);
    else if (_opsTab === "wan") renderWan(body);
    else if (_opsTab === "nocpro") window.LanNocNocPro?.renderNocProTab(body);
    else renderContainers(body);
  }

  // ── 25.11 Live Event Viewer & journalctl Log Tailer (+ Ollama AI Explain) ──
  async function mountLogTailer(container, agent) {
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
      try {
        const res = await api(`/api/v56/rmm-agent/ops/logs?agent_id=${encodeURIComponent(agent.agent_id)}`);
        const entries = (res.snapshot && res.snapshot.entries) || [];
        if (!entries.length) {
          rowsEl.innerHTML = `<div class="hint" style="margin:6px 0">${esc(asked ? t("v68MgNone", "Nothing matches.") : t("v2511NoLogs", "Click Fetch Live Logs to tail recent events from this endpoint."))}</div>`;
          return;
        }
        rowsEl.innerHTML = `<table class="v56-tbl" style="width:100%;font-size:11.5px">
          <thead><tr><th>${esc(t("v2517ColTime", "Time"))}</th><th>${esc(t("v83ColLevel", "Level"))}</th><th>${esc(t("v74AppsColSrc", "Source"))}</th><th>${esc(t("v41CfgMessage", "Message"))}</th><th></th></tr></thead>
          <tbody>${entries.map((e, i) => `<tr>
            <td style="white-space:nowrap;font-family:monospace">${esc(Date.parse(e.ts) ? new Date(e.ts).toLocaleString() : e.ts || "")}</td>
            <td><span class="v24-pill ${/err|crit|alert|emerg/i.test(e.level) ? "err" : (/warn/i.test(e.level) ? "warn" : "ok")}" style="font-size:10px">${esc(fmtLogLevel(e.level))}</span></td>
            <td>${esc(e.source)}${e.id ? ` #${Number(e.id)}` : ""}</td>
            <td style="word-break:break-word">${esc(e.message)}</td>
            <td><button type="button" class="btn xs v2511-ai" data-i="${i}">${esc(t("v2511ExplainBtn", "Explain with AI"))}</button></td>
          </tr>`).join("")}</tbody></table>`;
        rowsEl.querySelectorAll(".v2511-ai").forEach((b) => b.addEventListener("click", async () => {
          const entry = entries[Number(b.dataset.i)];
          const outEl = container.querySelector("#v2511-ai-out");
          outEl.style.display = "";
          outEl.textContent = t("v2511AiThinking", "Analyzing log entry with Local AI (Ollama)…");
          try {
            const ex = await api("/api/v56/rmm-agent/ops/logs/explain", {
              method: "POST", headers: hdrs(),
              body: JSON.stringify({ entry, os: agent.os }),
            });
            const bodyTxt = ex.explanation_key ? tf(ex.explanation_key, ex.explanation, ex.explanation_params || {}) : ex.explanation;
            outEl.textContent = `[${ex.source === "ai" ? ex.model : t("v83BuiltinAnalysis", "Built-in Analysis")}]\n${bodyTxt}`;
          } catch (err) { outEl.textContent = err.message; }
        }));
      } catch (err) { rowsEl.innerHTML = `<div class="hint">${esc(err.message)}</div>`; }
    };
    container.querySelector("#v2511-tail")?.addEventListener("click", async () => {
      const ok = await run(agent.agent_id, "ops/logs", {
        channel: container.querySelector("#v2511-chan")?.value || "System",
        unit: container.querySelector("#v2511-unit")?.value || "",
        level: container.querySelector("#v2511-lvl")?.value || "all",
        lines: 60,
      }, { line: container.querySelector(".v2511-line"), buttons: [container.querySelector("#v2511-tail")] });
      if (ok) { asked = true; loadSnap(); }
    });
    container.querySelector("#v2511-refresh")?.addEventListener("click", loadSnap);
    loadSnap();
  }

  const _regOpsHelp = (key, titleKey, titleFallback, bullets) => {
    if (window.LanMapHelp?.registerTopic) window.LanMapHelp.registerTopic(key, titleKey, titleFallback, bullets);
    else (window.__LanMapHelpQueue = window.__LanMapHelpQueue || []).push({ key, titleKey, titleFallback, bullets });
  };
  _regOpsHelp("rmm_maint", "v259TabMaint", "Maintenance Windows", [["v85HelpMaint1", "Schedule recurring or one-off maintenance windows scoped to All, a Customer, a Site, an Asset Group, or a single endpoint."], ["v85HelpMaint2", "During an active window, outage and reboot alerts are silenced and a maintenance banner appears on public Status Pages."]]);
  _regOpsHelp("rmm_rings", "v2510TabRings", "Canary Patch Rings", [["v85HelpRings1", "Roll OS and software updates to a Pilot group first, then evaluate Pilot health (stopped watched services, failed installs, crash events) over the soak window."], ["v85HelpRings2", "Promote to Production once the Pilot ring is healthy, or Halt immediately if regressions appear."]]);
  _regOpsHelp("rmm_tls", "v2513TabTls", "TLS Cert Radar", [["v85HelpTls1", "Probe HTTPS, LDAPS, Proxmox, iDRAC, switch, or custom host:port endpoints to track certificate expiry dates and self-signed chains."], ["v85HelpTls2", "Alerts trigger at 30, 14, and 7 days before expiry so certificates can be renewed before services break."]]);
  _regOpsHelp("rmm_containers", "v2514TabContainers", "Docker / Podman Fleet", [["v85HelpCont1", "View Docker and Podman containers reported across all RMM hosts in one searchable table, including CPU/RAM and restart-loop warnings."], ["v85HelpCont2", "Use Logs, Restart, or Pull & Update to send a signed command directly to the host running that container."]]);
  _regOpsHelp("rmm_wan", "v2517TabWan", "WAN Speedtest & SLA", [["v85HelpWan1", "Run on-demand or scheduled WAN throughput and loaded-latency tests to track download/upload Mbps, jitter, and Bufferbloat grade (A+ to F)."], ["v85HelpWan2", "Compare measured speeds against your contracted ISP SLA to spot slowdowns over time."]]);

  window.LanNocOps25 = { mountOps25Hub, mountLogTailer };
})();
