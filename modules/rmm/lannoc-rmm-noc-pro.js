/* Z9 Control Center — RMM endpoint response and NOC tools UI:
 * Ransomware Canary & Isolate Host, the device change timeline ("What Changed?"),
 * rule-based auto-assignment, custom SNMP OID / TCP / HTTP probes, and Quick Jobs with offline queueing.
 */
(function () {
  "use strict";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k, fb) => (window.LanMapI18n && typeof window.LanMapI18n.t === "function" ? window.LanMapI18n.t(k, fb) : (fb || k));
  // {name} placeholders filled from params (server data, counts).
  const tf = (k, fb, p) => String(t(k, fb)).replace(/\{(\w+)\}/g, (m, x) => (p && Object.prototype.hasOwnProperty.call(p, x) ? String(p[x]) : m));
  const probeLabel = (s) => ({ ok: t("v83SevOk", "OK"), warning: t("v83SevWarn", "warning"), critical: t("v83SevCritical", "critical"), pending_breach: t("v83ProbePending", "pending breach") }[s] || s);
  const probeState = (p) => {
    const why = p.unreachable ? t("v88ProbeNoAnswer", "no answer") : (p.no_number ? t("v90ProbeNoNum", "the answer is not a number") : "");
    return why && p.state !== "ok" ? `${probeLabel(p.state)} · ${why}` : probeLabel(p.state);
  };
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

  // ── Isolate Host & Canary, and the device change timeline ───────────────────
  async function mountEndpointSecurityOps(container, agent) {
    if (!container || !agent) return;
    let st;
    try { st = await api(`/api/v56/rmm-agent/ops/security-ops?agent_id=${encodeURIComponent(agent.agent_id)}`); } catch (_) { return; }
    const iso = st.isolation || {};
    const diffs = st.diffs || [];
    container.innerHTML = `
      <div class="ep-sec" style="margin-top:10px">
        <div class="ep-sec-h" style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px">
          <span>${esc(t("v282IsoTitle", "Ransomware Canary & Network Isolation (Isolate Host)"))}</span>
          <span class="v24-pill ${iso.isolated ? "err" : "ok"}" style="font-size:10.5px">${iso.isolated ? esc(t("v282IsolatedBadge", "HOST ISOLATED")) : esc(t("v282NormalBadge", "Normal Network"))}</span>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;font-size:12px">
          <input id="v282-pin" type="password" placeholder="${esc(t("v2512PinPh", "Admin Step-Up PIN"))}" style="width:150px" />
          <button type="button" class="btn xs ${iso.isolated ? "primary" : ""}" id="v282-iso-btn" style="${iso.isolated ? "" : "color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)"}">${iso.isolated ? esc(t("v282UnisolateBtn", "Restore Network")) : esc(t("v282IsolateBtn", "Isolate Host Now"))}</button>
          <button type="button" class="btn xs" id="v282-canary-btn">${esc(t("v282DeployCanary", "Deploy Canary Files"))}</button>
        </div>
        ${iso.isolated && iso.reason ? `<div class="hint" style="margin:6px 0 0;color:var(--danger,#ef4444);font-size:11.5px">${esc(iso.reason_key ? tf(iso.reason_key, iso.reason, iso.reason_params || {}) : iso.reason)}</div>` : ""}
      </div>
      <div class="ep-sec" style="margin-top:10px">
        <div class="ep-sec-h"><span>${esc(t("v286DiffTitle", "Device Audit Timeline (What Changed?)"))}</span> <span class="badge" style="font-size:10px">${diffs.length}</span></div>
        ${diffs.length ? `<table class="v56-tbl" style="width:100%;font-size:11.5px"><thead><tr><th>${esc(t("v2517ColTime", "Time"))}</th><th>${esc(t("v83ColField", "Field"))}</th><th>${esc(t("v83ColBeforeAfter", "Before → After"))}</th></tr></thead>
          <tbody>${diffs.slice(0, 20).map((d) => `<tr><td style="font-family:monospace;white-space:nowrap">${esc((d.ts || "").replace("T", " ").slice(0, 19))}</td><td><strong>${esc(d.field)}</strong></td><td><code>${esc(d.old)}</code> → <code>${esc(d.new)}</code></td></tr>`).join("")}</tbody></table>`
          : `<div class="hint" style="margin:4px 0 0">${esc(t("v286DiffEmpty", "No hardware, OS, IP, or security changes recorded yet."))}</div>`}
      </div>`;
    container.querySelector("#v282-iso-btn")?.addEventListener("click", async () => {
      try {
        await api("/api/v56/rmm-agent/ops/isolate", {
          method: "POST", headers: hdrs(),
          body: JSON.stringify({ agent_id: agent.agent_id, isolate: !iso.isolated, pin: container.querySelector("#v282-pin")?.value || "" }),
        });
        toast(!iso.isolated ? t("v282IsoQueued", "Host isolation queued — only Z9 server traffic remains allowed.") : t("v282RestoredQueued", "Network restore queued."));
        mountEndpointSecurityOps(container, agent);
      } catch (e) { toast(e.message, "err"); }
    });
    container.querySelector("#v282-canary-btn")?.addEventListener("click", async () => {
      try {
        await api("/api/v56/rmm-agent/ops/canary-deploy", { method: "POST", headers: hdrs(), body: JSON.stringify({ agent_id: agent.agent_id }) });
        toast(t("v282CanaryQueued", "Ransomware canary deployment queued."));
      } catch (e) { toast(e.message, "err"); }
    });
  }

  // ── Auto-assign rules, custom probes and Quick Jobs tab ────────────────────
  async function renderNocProTab(box) {
    box.innerHTML = `<div class="hint">${esc(t("v25Loading", "Loading…"))}</div>`;
    let data;
    try { data = await api("/api/v56/noc/pro-summary"); } catch (e) { box.innerHTML = `<div class="hint">${esc(e.message)}</div>`; return; }
    const rules = data.auto_rules || [];
    const probes = data.custom_probes || [];
    const jobs = data.quick_jobs || [];
    // The lists to pick from; without the permission to read them the fields stay empty.
    const [folders, agents] = await Promise.all([
      api("/api/v56/policies").then((r) => r.folders || []).catch(() => []),
      api("/api/v56/rmm-agent/list").then((r) => (r.agents || []).filter((a) => !a.revoked)).catch(() => []),
    ]);
    const folderName = (id) => (folders.find((f) => f.id === id) || {}).name || id;
    const jobState = (s) => ({ succeeded: t("v83SevOk", "OK"), running: t("v2514Running", "Running"), failed: t("v87StFailed", "Failed"), cancelled: t("v89JobCancelled", "cancelled"), queued_offline: t("v89JobWaiting", "waits for the endpoint") }[s] || s);
    const when = (ts) => (ts && window.LanMapI18n?.formatDateTime ? window.LanMapI18n.formatDateTime(ts) : ts || "");
    const probeValue = (p) => (p.last_value == null ? "" : `${Math.round(p.last_value * 100) / 100}${p.kind === "snmp_oid" ? "" : " ms"}`);
    box.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;font-size:12px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <strong>${esc(t("v283RulesTitle", "Auto-Assignment Rules"))}</strong>
            <button type="button" class="btn xs" id="v283-eval">${esc(t("v283EvalBtn", "Run Rules Now"))}</button>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:6px">
            <input id="v283-name" placeholder="${esc(t("v83RuleNamePh", "Rule name (e.g. Win Servers)"))}" />
            <select id="v283-fld"><option value="os">${esc(t("v74RmmColOs", "OS"))}</option><option value="hostname">${esc(t("v83Hostname", "Hostname"))}</option><option value="software">${esc(t("v75TabSoftware", "Software"))}</option><option value="service">${esc(t("v79SvcColName", "Service"))}</option><option value="ip_prefix">${esc(t("v83IpPrefix", "IP prefix"))}</option></select>
            <input id="v283-val" placeholder="${esc(t("v83RuleValuePh", "Contains (e.g. Server)"))}" />
            <select id="v283-pol"><option value="">${esc(t("v89PickFolder", "Policy folder: none"))}</option>${folders.map((f) => `<option value="${esc(f.id)}">${esc(f.name)}</option>`).join("")}</select>
            <input id="v283-svc" placeholder="${esc(t("v271SvcsPh", "Watched services (comma-sep)"))}" style="grid-column:1/-1" />
          </div>
          <button type="button" class="btn xs primary" id="v283-add">${esc(t("v283AddBtn", "+ Save Auto-Rule"))}</button>
          <div style="margin-top:8px">${rules.map((r) => `<div style="padding:4px 0;border-top:1px solid var(--border);display:flex;justify-content:space-between"><span><strong>${esc(r.name)}</strong> (${esc((r.conditions || []).map((c) => `${c.field}~${c.value}`).join(", "))}) → ${esc([r.target_policy_folder_id && folderName(r.target_policy_folder_id), ...(r.add_watched_services || [])].filter(Boolean).join(", "))}</span><button class="btn xs v283-del" data-id="${esc(r.id)}">✕</button></div>`).join("") || `<div class="hint">${esc(t("v283Empty", "No auto-assignment rules yet."))}</div>`}</div>
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px;display:flex;justify-content:space-between;align-items:center">
            <span>${esc(t("v284ProbesTitle", "Custom SNMP OID & Sustained Probes"))}</span>
            <button type="button" class="btn xs" id="v284-poll-now">${esc(t("v86PollNowBtn", "Poll Now"))}</button>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:6px">
            <input id="v284-name" placeholder="${esc(t("v83ProbeNamePh", "Probe name (e.g. UPS Battery)"))}" />
            <input id="v284-host" placeholder="${esc(t("v41CfgHost", "Host / IP"))}" />
            <select id="v284-kind"><option value="snmp_oid">${esc(t("v88ProbeKindSnmp", "SNMP OID"))}</option><option value="tcp">${esc(t("v88ProbeKindTcp", "TCP port (response ms)"))}</option><option value="http">${esc(t("v88ProbeKindHttp", "HTTP(S) URL (response ms)"))}</option></select>
            <select id="v284-comp"><option value="gt">${esc(t("v88ProbeAbove", "Alert when above"))}</option><option value="lt">${esc(t("v88ProbeBelow", "Alert when below"))}</option></select>
            <input id="v284-oid" placeholder="${esc(t("v83SnmpOidPh", "SNMP OID (e.g. 1.3.6.1…)"))}" />
            <input id="v284-comm" placeholder="${esc(t("v88ProbeCommunityPh", "SNMP community"))}" />
            <input id="v284-warn" type="number" step="any" placeholder="${esc(t("v88ProbeWarnPh", "Warning at"))}" />
            <input id="v284-crit" type="number" step="any" placeholder="${esc(t("v88ProbeCritPh", "Critical at"))}" />
            <input id="v284-sus" type="number" value="5" placeholder="${esc(t("v83SustainedMinPh", "Sustained (min)"))}" />
          </div>
          <div class="hint" style="margin:0 0 6px;font-size:11px">${esc(t("v88ProbeHint", "TCP: host:port. HTTP: the full URL. A probe that stays past a threshold for the sustained minutes, or gets no answer, opens a ticket that closes when it is OK again."))} ${esc(t("v89ProbeNoLimits", "Leave both limits empty to be told only when there is no answer."))}</div>
          <button type="button" class="btn xs primary" id="v284-add">${esc(t("v284AddBtn", "+ Add Probe"))}</button>
          <div style="margin-top:8px">${probes.map((p) => `<div style="padding:4px 0;border-top:1px solid var(--border);display:flex;justify-content:space-between"><span><strong>${esc(p.name)}</strong> (${esc(p.host)}) · ${esc(tf("v83MinutesShort", "{n} min", { n: Number(p.sustained_min) }))} · <span title="${esc(when(p.last_checked_at))}">${esc(probeValue(p) || "—")}</span> <span class="v24-pill ${p.state === "ok" ? "ok" : "warn"}" style="font-size:9.5px">${esc(probeState(p))}</span></span><button class="btn xs v284-del" data-id="${esc(p.id)}">✕</button></div>`).join("") || `<div class="hint">${esc(t("v284Empty", "No custom probes yet."))}</div>`}</div>
        </div>
      </div>
      <div style="margin-top:10px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px">
        <div style="font-weight:700;margin-bottom:6px">${esc(t("v285JobsTitle", "Ad-Hoc Quick Jobs (Offline Queue + Live Matrix)"))}</div>
        <div style="display:grid;grid-template-columns:1fr 1fr 110px;gap:6px;margin-bottom:6px">
          <input id="v285-name" placeholder="${esc(t("v83JobNamePh", "Job name (e.g. Flush DNS)"))}" />
          <select id="v285-tgts" multiple size="4" aria-label="${esc(t("v83ScEndpoints", "Endpoints"))}">${agents.map((a) => `<option value="${esc(a.agent_id)}">${a.online ? "●" : "○"} ${esc(a.hostname || a.agent_id)}</option>`).join("") || `<option disabled>${esc(t("v89NoEndpoints", "No endpoints yet"))}</option>`}</select>
          <select id="v285-sh"><option value="powershell">PowerShell</option><option value="bash">Bash</option></select>
        </div>
        <textarea id="v285-scr" rows="2" placeholder="ipconfig /flushdns" style="width:100%;font-family:monospace;font-size:11.5px;margin-bottom:6px"></textarea>
        <button type="button" class="btn xs primary" id="v285-run">${esc(t("v285RunBtn", "Launch Quick Job (Queue Offline)"))}</button>
        <div style="margin-top:8px">${jobs.map((j) => `<div style="padding:5px 0;border-top:1px solid var(--border)"><strong>${esc(j.name)}</strong> · <span class="v24-pill ok" style="font-size:10px">${esc(tf("v83JobOk", "OK {n}", { n: j.counts.succeeded }))}</span> <span class="v24-pill warn" style="font-size:10px">${esc(tf("v83JobRun", "Running {n}", { n: j.counts.running }))}</span> <span class="badge" style="font-size:10px">${esc(tf("v83JobQueued", "Queued offline {n}", { n: j.counts.queued_offline }))}</span> <span class="v24-pill err" style="font-size:10px">${esc(tf("v83JobFail", "Failed {n}", { n: j.counts.failed }))}</span>${j.counts.queued_offline ? ` <button type="button" class="btn xs v285-cancel" data-id="${esc(j.id)}">${esc(t("v89JobCancel", "Do not run on those waiting"))}</button>` : ""}
          <details style="margin-top:4px"><summary class="hint" style="cursor:pointer">${esc(t("v83ScEndpoints", "Endpoints"))} (${Number(j.counts.total)}) · ${esc(when(j.created_at))}</summary>${Object.values(j.targets || {}).map((x) => `<div>${esc(x.hostname)}: ${esc(jobState(x.status))}${x.exit_code != null ? ` (${Number(x.exit_code)})` : ""}${x.error ? ` · ${esc(x.error)}` : ""}</div>`).join("")}</details></div>`).join("") || `<div class="hint">${esc(t("v285Empty", "No quick jobs launched yet."))}</div>`}</div>
      </div>`;
    box.querySelector("#v283-add")?.addEventListener("click", async () => {
      try {
        await api("/api/v56/noc/rules/save", { method: "POST", headers: hdrs(), body: JSON.stringify({ name: box.querySelector("#v283-name").value, conditions: [{ field: box.querySelector("#v283-fld").value, op: "contains", value: box.querySelector("#v283-val").value }], target_policy_folder_id: box.querySelector("#v283-pol").value, add_watched_services: box.querySelector("#v283-svc").value.split(",").map((x) => x.trim()).filter(Boolean) }) });
        toast(t("v83RuleSaved", "Auto-assignment rule saved."));
        renderNocProTab(box);
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelector("#v283-eval")?.addEventListener("click", async () => {
      try { const r = await api("/api/v56/noc/rules/evaluate", { method: "POST", headers: hdrs(), body: "{}" }); toast(tf("v83RulesEvaluated", "Checked {n} endpoints ({m} matched).", { n: r.evaluated, m: r.matched })); } catch (e) { toast(e.message, "err"); }
    });
    box.querySelectorAll(".v283-del").forEach((b) => b.addEventListener("click", async () => {
      try { await api("/api/v56/noc/rules/delete", { method: "POST", headers: hdrs(), body: JSON.stringify({ id: b.dataset.id }) }); renderNocProTab(box); } catch (e) { toast(e.message, "err"); }
    }));
    box.querySelector("#v284-add")?.addEventListener("click", async () => {
      try {
        await api("/api/v56/noc/probes/save", { method: "POST", headers: hdrs(), body: JSON.stringify({
          name: box.querySelector("#v284-name").value, host: box.querySelector("#v284-host").value, kind: box.querySelector("#v284-kind").value,
          comparator: box.querySelector("#v284-comp").value, oid: box.querySelector("#v284-oid").value, community: box.querySelector("#v284-comm").value,
          warn_threshold: box.querySelector("#v284-warn").value === "" ? null : Number(box.querySelector("#v284-warn").value),
          crit_threshold: box.querySelector("#v284-crit").value === "" ? null : Number(box.querySelector("#v284-crit").value),
          sustained_min: Number(box.querySelector("#v284-sus").value || 5),
        }) });
        toast(t("v83ProbeSaved", "Custom probe saved."));
        renderNocProTab(box);
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelector("#v284-poll-now")?.addEventListener("click", async () => {
      try {
        const r = await api("/api/v81/noc-pro/probes/poll-now", { method: "POST", headers: hdrs(), body: "{}" });
        toast(tf("v86ProbesPolled", "Polled {n} probes ({u} updated).", { n: r.polled || 0, u: r.updated || 0 }));
        renderNocProTab(box);
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelectorAll(".v284-del").forEach((b) => b.addEventListener("click", async () => {
      try { await api("/api/v56/noc/probes/delete", { method: "POST", headers: hdrs(), body: JSON.stringify({ id: b.dataset.id }) }); renderNocProTab(box); } catch (e) { toast(e.message, "err"); }
    }));
    box.querySelectorAll(".v285-cancel").forEach((b) => b.addEventListener("click", async () => {
      try { await api("/api/v56/noc/quick-jobs/cancel", { method: "POST", headers: hdrs(), body: JSON.stringify({ id: b.dataset.id }) }); renderNocProTab(box); } catch (e) { toast(e.message, "err"); }
    }));
    box.querySelector("#v285-run")?.addEventListener("click", async () => {
      const tgts = [...box.querySelector("#v285-tgts").selectedOptions].map((o) => o.value);
      const headers = await window.LanMapCore.stepUpHeaders(box.querySelector("#v285-run").textContent);
      if (!headers) return;
      try {
        await api("/api/v56/noc/quick-jobs/create", { method: "POST", headers: { ...hdrs(), ...headers }, body: JSON.stringify({ name: box.querySelector("#v285-name").value, target_agent_ids: tgts, shell: box.querySelector("#v285-sh").value, script: box.querySelector("#v285-scr").value, queue_offline: true }) });
        toast(t("v83QuickJobLaunched", "Quick Job launched."));
        renderNocProTab(box);
      } catch (e) { toast(e.message, "err"); }
    });
  }

  window.LanNocNocPro = { mountEndpointSecurityOps, renderNocProTab };
})();
