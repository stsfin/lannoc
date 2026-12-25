/* Z9 Control Center — Enterprise NOC, ComStore & Scalability UI:
 * 29.1 No-Code Endpoint Automation Blocks (Flow Builder)
 * 29.2 Multi-Tier Tenancy (SO -> Customer -> Site) & Co-Managed IT Scoped RBAC
 * 29.3 Enterprise Patch Approval Policies & Local LAN Probe Patch Caching
 * 29.4 Scheduled Config Compliance & Drift Alerts
 * 29.5 Executive Health Scorecards, Patch Compliance % & SLA Uptime Reports
 * 29.6 Built-In ComStore & Policy-Driven Third-Party Software Catalog
 * 29.7 Immutable Compliance Audit Chain, Optional RD Recording & Mobile On-Call PWA
 * 29.8 Lazy-Loaded Frontend Bundles & Optional PostgreSQL Horizontal Scalability
 */
(function () {
  "use strict";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k, fb) => (window.LanMapI18n && typeof window.LanMapI18n.t === "function" ? window.LanMapI18n.t("ui." + k, fb) : (fb || k));
  // {name} placeholders filled from params (server data, counts).
  const tf = (k, fb, p) => String(t(k, fb)).replace(/\{(\w+)\}/g, (m, x) => (p && Object.prototype.hasOwnProperty.call(p, x) ? String(p[x]) : m));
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

  // ── 29.8 Dynamic Lazy Bundle Loader (for Lite Mode on-demand loading) ─────
  const _loadedBundles = new Set();
  window.LanMapLazy = {
    loadBundle(src) {
      if (_loadedBundles.has(src) || document.querySelector(`script[src="${src}"]`)) {
        _loadedBundles.add(src);
        return Promise.resolve(true);
      }
      return new Promise((resolve, reject) => {
        const s = document.createElement("script");
        s.src = src;
        s.async = true;
        s.onload = () => { _loadedBundles.add(src); resolve(true); };
        s.onerror = () => reject(new Error(`Failed to lazy-load ${src}`));
        document.head.appendChild(s);
      });
    },
    isLoaded(src) {
      return _loadedBundles.has(src) || !!document.querySelector(`script[src="${src}"]`);
    },
  };

  // ── Settings Card: Enterprise NOC, ComStore, Compliance & Scale (29.2-29.8) ─
  let _renderPhase29 = null;
  async function mountPhase29Card() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("z9-phase29-card");
    if (card) {
      if (_renderPhase29) _renderPhase29();
      return;
    }

    card = document.createElement("div");
    card.className = "settings-card hidden";
    card.id = "z9-phase29-card";
    card.dataset.v26Cat = "rmm";
    card.dataset.settingsCat = "rmm";
    grid.appendChild(card);
    window._refreshSettingsHub?.();

    let activeTab = "scorecard";

    const render = async () => {
      let data;
      try {
        data = await api("/api/v82/overview");
      } catch (_) {
        return;
      }
      const sc = data.scorecard || {};
      const ten = data.tenancy || { service_org: {}, scopes: [] };
      const pe = data.patch_enterprise || { policies: [], cache_nodes: [] };
      const cc = data.config_compliance || { rules: [], drift_alerts: [] };
      const cs = data.comstore || { catalog: [], policies: [], deployments: [] };
      const aud = data.compliance_audit || { chain_valid: true, total_records: 0, records: [] };
      const rd = data.rd_recording || {};
      const scl = data.scale || { bundle_plan: {} };

      const pct = (v) => (v == null ? "—" : `${v}%`);  // a value no endpoint has reported is not 100%
      const tabBtn = (id, label) =>
        `<button type="button" class="btn xs ${activeTab === id ? "primary" : ""}" data-p29-tab="${id}">${esc(label)}</button>`;

      let body = "";
      if (activeTab === "scorecard") {
        body = `
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;margin-bottom:10px">
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px;text-align:center">
              <div class="hint" style="font-size:11px">${esc(t("v82GradeLbl", "Executive Grade"))}</div>
              <div style="font-size:20px;font-weight:700;color:var(--ok,#22c55e)">${esc(sc.grade || "—")}${sc.composite_score == null ? "" : ` (${esc(sc.composite_score)})`}</div>
            </div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px;text-align:center">
              <div class="hint" style="font-size:11px">${esc(t("v82PatchPctLbl", "Patch Compliance"))}</div>
              <div style="font-size:18px;font-weight:700">${esc(pct(sc.patch_compliance_pct))}</div>
            </div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px;text-align:center">
              <div class="hint" style="font-size:11px">${esc(t("v47MobOnline", "Online"))}</div>
              <div style="font-size:18px;font-weight:700">${esc(pct(sc.sla_uptime_pct))}</div>
            </div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px;text-align:center">
              <div class="hint" style="font-size:11px">${esc(t("v82EncPctLbl", "Encryption"))}</div>
              <div style="font-size:18px;font-weight:700">${esc(pct(sc.encryption_pct))}</div>
            </div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <a class="btn xs primary" href="/api/v82/scorecard?format=html" target="_blank" rel="noopener">${esc(t("v82ExportScorecard", "Open Printable Scorecard"))}</a>
            <span class="hint" style="font-size:11.5px;align-self:center">${esc(t("v82LifecycleCount", "Hardware lifecycle flags"))}: ${(sc.lifecycle_flags || []).length}</span>
          </div>`;
      } else if (activeTab === "tenancy") {
        const scopesHtml = (ten.scopes || []).map((s) =>
          `<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
            <span><b>${esc(s.principal)}</b> (${esc(s.principal_type)}) · ${esc(t("v83CustomersLbl", "Customers"))}: ${esc((s.customer_ids || []).join(", ") || t("v56RmmFltAll", "All"))} · ${esc(s.read_only ? t("v83ReadOnly", "Read-only") : t("v83ReadWrite", "Read/write"))}</span>
            <button type="button" class="btn xs" data-del-scope="${esc(s.id)}">✕</button>
          </div>`
        ).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v82NoScopes", "No co-managed tenant scopes configured yet."))}</div>`;
        body = `
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
            <input id="p29-so-name" type="text" value="${esc(ten.service_org?.name || t("v83SoDefaultName", "Z9 Service Organization"))}" placeholder="${esc(t("v83SoNamePh", "Service organization name"))}" style="flex:1;min-width:160px" />
            <label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px"><input type="checkbox" id="p29-so-iso" ${ten.service_org?.enforce_isolation ? "checked" : ""}/> ${esc(t("v82EnforceIso", "Strict Tenant Isolation"))}</label>
            <button type="button" class="btn xs primary" id="p29-so-save">${esc(t("v82SaveBtn", "Save"))}</button>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
            <input id="p29-sc-prin" type="text" placeholder="${esc(t("v83CoMgdPh", "Co-managed user / group"))}" style="flex:1;min-width:130px" />
            <input id="p29-sc-cust" type="text" placeholder="${esc(t("v83CustIdsPh", "Customer IDs (comma-separated)"))}" style="flex:1;min-width:140px" />
            <button type="button" class="btn xs" id="p29-sc-add">+ ${esc(t("v82AddScopeBtn", "Add Scope"))}</button>
          </div>
          <div class="hint" style="margin:-2px 0 8px;font-size:11px">${esc(t("v83NotActiveYet", "Saved only: nothing uses this setting yet."))}</div>
          <div style="display:flex;flex-direction:column;gap:5px">${scopesHtml}</div>`;
      } else if (activeTab === "patch") {
        const polList = pe.policies || [];
        const polRows = polList.map((p, idx) =>
          `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:5px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
            <span><span class="badge" style="font-size:10px;margin-right:4px">#${idx + 1}</span><b>${esc(p.name)}</b> · ${esc((p.categories || []).join(","))} → <code>${esc(({ approve: t("v83PpApprove", "Auto-approve"), manual: t("v83PpManual", "Manual review"), decline: t("v83PpDecline", "Decline") })[p.action] || p.action)}</code> (${esc(tf("v83DelayDays", "delay {n} d", { n: p.delay_days }))})</span>
            <span style="display:inline-flex;gap:3px;flex-shrink:0">
              <button type="button" class="btn xs" data-move-ppol="${idx}" data-dir="-1" ${idx === 0 ? "disabled" : ""} title="▲">▲</button>
              <button type="button" class="btn xs" data-move-ppol="${idx}" data-dir="1" ${idx === polList.length - 1 ? "disabled" : ""} title="▼">▼</button>
              <button type="button" class="btn xs" data-del-ppol="${esc(p.id)}">✕</button>
            </span>
          </div>`
        ).join("");
        body = `
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
            <input id="p29-pp-name" type="text" placeholder="${esc(t("v83PolicyNamePh", "Policy name"))}" style="flex:1;min-width:140px" />
            <select id="p29-pp-act"><option value="approve">${esc(t("v83PpApprove", "Auto-approve"))}</option><option value="manual">${esc(t("v83PpManual", "Manual review"))}</option><option value="decline">${esc(t("v83PpDecline", "Decline"))}</option></select>
            <input id="p29-pp-delay" type="number" min="0" max="90" value="3" style="width:66px" title="${esc(t("v83DelayDaysTip", "Delay (days)"))}" />
            <button type="button" class="btn xs primary" id="p29-pp-add">+ ${esc(t("v82AddPolicyBtn", "Add Policy"))}</button>
            <button type="button" class="btn xs" id="p29-pp-eval">${esc(t("v86EvalPatchesBtn", "Evaluate Now"))}</button>
          </div>
          <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;margin-bottom:8px"><input type="checkbox" id="p29-pp-auto" ${pe.auto_install ? "checked" : ""} /> ${esc(t("v86PatchAutoInstall", "Install approved updates automatically (checked every 15 minutes)"))}</label>
          <div style="display:flex;flex-direction:column;gap:5px;margin-bottom:8px">${polRows}</div>
          <div class="hint" style="font-size:11.5px">${esc(t("v82PatchCacheLbl", "LAN Probe Patch Cache Nodes"))}: ${(pe.cache_nodes || []).length} (${esc(t("v83NotActiveShort", "not active yet"))})</div>`;
      } else if (activeTab === "comstore") {
        const items = (cs.catalog || []).map((c) =>
          `<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
            <span><b>${esc(c.name)}</b> <span class="hint">(${esc(c.category)} · ${esc((c.os || []).map((o) => ({ windows: "Windows", macos: "macOS", linux: "Linux" })[o] || o).join(", "))})</span></span>
            <button type="button" class="btn xs" data-cs-deploy="${esc(c.id)}">${esc(t("v82QueueDeploy", "Queue"))}</button>
          </div>`
        ).join("");
        body = `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:6px">${items}</div>`;
      } else if (activeTab === "audit") {
        const rows = (aud.records || []).slice(0, 6).map((r) =>
          `<div style="font-size:11.5px;padding:4px 6px;border-bottom:1px solid var(--border)"><code>#${esc(r.seq)}</code> <b>${esc(r.actor)}</b> · ${esc(r.action)} · ${esc(r.target)} <span class="hint">${esc(String(r.hash || "").slice(0, 10))}…</span></div>`
        ).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v82NoAuditRecs", "No compliance chain entries recorded yet."))}</div>`;
        body = `
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:8px">
            <span class="v24-pill ${aud.chain_valid ? "ok" : "err"}" style="font-size:11px">${aud.chain_valid ? esc(t("v82ChainValid", "SHA-256 Audit Chain Verified")) : esc(t("v82ChainBroken", "Audit Chain Integrity Warning"))} (${esc(aud.total_records || 0)})</span>
            <label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px"><input type="checkbox" id="p29-rd-rec" ${rd.enabled ? "checked" : ""}/> ${esc(t("v82RdRecToggle", "RD Session Recording"))} <span class="hint" style="font-size:11px">(${esc(t("v83NotActiveShort", "not active yet"))})</span></label>
            <button type="button" class="btn xs primary" id="p29-rd-save">${esc(t("v82SaveBtn", "Save"))}</button>
          </div>
          <div>${rows}</div>`;
      } else if (activeTab === "scale") {
        const bp = scl.bundle_plan || {};
        body = `
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:12px">
            <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="p29-lazy-en" ${scl.lazy_bundles_enabled !== false ? "checked" : ""}/> ${esc(t("v82LazyBundles", "Lazy-Load Optional Bundles"))} <span class="hint" style="font-size:11px">(${esc(t("v83NotActiveShort", "not active yet"))})</span></label>
            <select id="p29-db-be">
              <option value="sqlite" ${scl.db_backend === "sqlite" ? "selected" : ""}>${esc(t("v83DbSqliteDefault", "SQLite (default)"))}</option>
              <option value="postgresql" ${scl.db_backend === "postgresql" ? "selected" : ""}>PostgreSQL (${esc(t("v83NotActiveShort", "not active yet"))})</option>
            </select>
            <input id="p29-pg-pool" type="number" min="4" max="200" value="${esc(scl.pg_pool_size || 20)}" style="width:68px" title="${esc(t("v83PgPoolTip", "PostgreSQL pool size"))}" />
            <span class="hint" style="font-size:11px">(${esc(t("v83NotActiveShort", "not active yet"))})</span>
            <button type="button" class="btn xs primary" id="p29-scale-save">${esc(t("v82SaveBtn", "Save"))}</button>
          </div>
          <div class="hint" style="margin:-4px 0 6px;font-size:11px">${esc(t("v83NotActiveYet", "Saved only: nothing uses this setting yet."))}</div>
          <div class="hint" style="font-size:11.5px">${esc(t("v82BundlePlan", "Bundles loaded"))}: ${esc(bp.loaded_count ?? 0)} / ${esc(bp.total_bundles ?? 0)} · ${esc(t("v82DeferredSaved", "Deferred savings"))}: ~${esc(bp.estimated_saved_kb ?? 0)} KB · ${esc(t("v82ProbeRelays", "Distributed Probe Relays"))}: ${(scl.probe_relays || []).length}</div>`;
      }

      card.innerHTML = `
        <div class="settings-card-head">
          <h2>🏢 ${esc(t("v82CardTitle", "Enterprise NOC, ComStore & Scalability"))}</h2>
        </div>
        <p class="hint" style="margin:0 0 8px;font-size:12px">${esc(t("v82CardDesc", "Multi-tier tenancy, enterprise patch approval & LAN caching, config compliance, executive scorecards, ComStore catalog, immutable NIS2/ISO 27001 audit chain, and horizontal scaling."))}</p>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
          ${tabBtn("scorecard", t("v82TabScorecard", "Scorecard"))}
          ${tabBtn("tenancy", t("v82TabTenancy", "Tenancy & Co-Managed"))}
          ${tabBtn("patch", t("v82TabPatch", "Patch Policies"))}
          ${tabBtn("comstore", t("v82TabComStore", "ComStore"))}
          ${data.compliance_audit ? tabBtn("audit", t("v82TabAudit", "Compliance & RD Rec")) : ""}
          ${tabBtn("scale", t("v82TabScale", "Scale & Lazy Load"))}
        </div>
        <div>${body}</div>
      `;

      card.querySelectorAll("[data-p29-tab]").forEach((b) => {
        b.addEventListener("click", () => { activeTab = b.dataset.p29Tab; render(); });
      });
      card.querySelector("#p29-so-save")?.addEventListener("click", async () => {
        try {
          await api("/api/v82/tenancy/so", { method: "POST", headers: hdrs(), body: JSON.stringify({ name: card.querySelector("#p29-so-name").value, enforce_isolation: card.querySelector("#p29-so-iso").checked }) });
          toast(t("v82Saved", "Saved")); render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#p29-sc-add")?.addEventListener("click", async () => {
        try {
          const prin = card.querySelector("#p29-sc-prin").value.trim();
          const custs = card.querySelector("#p29-sc-cust").value.split(",").map((s) => s.trim()).filter(Boolean);
          await api("/api/v82/tenancy/scope/save", { method: "POST", headers: hdrs(), body: JSON.stringify({ principal: prin, customer_ids: custs }) });
          toast(t("v82Saved", "Saved")); render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelectorAll("[data-del-scope]").forEach((b) => b.addEventListener("click", async () => {
        try { await api("/api/v82/tenancy/scope/delete", { method: "POST", headers: hdrs(), body: JSON.stringify({ id: b.dataset.delScope }) }); render(); } catch (e) { toast(e.message, "err"); }
      }));
      card.querySelector("#p29-pp-add")?.addEventListener("click", async () => {
        try {
          await api("/api/v82/patch-policies/save", { method: "POST", headers: hdrs(), body: JSON.stringify({ name: card.querySelector("#p29-pp-name").value.trim(), action: card.querySelector("#p29-pp-act").value, delay_days: Number(card.querySelector("#p29-pp-delay").value || 0), categories: ["security", "critical"] }) });
          toast(t("v82Saved", "Saved")); render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#p29-pp-auto")?.addEventListener("change", async (ev) => {
        try {
          const ok = ev.target.checked ? await window.LanMapCore.stepUpHeaders(t("v86PatchAutoInstall", "Install approved updates automatically (checked every 15 minutes)")) : {};
          if (!ok) { ev.target.checked = false; return; }
          await api("/api/v82/patch-enterprise/auto-install", { method: "POST", headers: { ...hdrs(), ...ok }, body: JSON.stringify({ enabled: ev.target.checked }) });
          toast(t("v82Saved", "Saved"));
        } catch (e) { ev.target.checked = !ev.target.checked; toast(e.message, "err"); }
      });
      card.querySelector("#p29-pp-eval")?.addEventListener("click", async () => {
        try {
          const ok = await window.LanMapCore.stepUpHeaders(t("v82TabPatch", "Patch Policies"));  // it installs what they approve
          if (!ok) return;
          const r = await api("/api/v82/patch-enterprise/evaluate-now", { method: "POST", headers: { ...hdrs(), ...ok }, body: "{}" });
          (r.failed || []).slice(0, 5).forEach((f) => toast(`${f.hostname}: ${f.error_key ? tf(f.error_key, f.error, f.error_params || {}) : f.error}`, "err"));
          toast(tf("v86PatchesEvaluated", "Evaluated {n} pending patches ({d} endpoints dispatched).", { n: r.evaluated || 0, d: r.dispatched_endpoints || 0 }));
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelectorAll("[data-move-ppol]").forEach((b) => b.addEventListener("click", async () => {
        const ids = (pe.policies || []).map((p) => p.id);
        const i = Number(b.dataset.movePpol);
        const j = i + Number(b.dataset.dir);
        if (j < 0 || j >= ids.length) return;
        [ids[i], ids[j]] = [ids[j], ids[i]];
        try { await api("/api/v82/patch-policies/reorder", { method: "POST", headers: hdrs(), body: JSON.stringify({ ordered_ids: ids }) }); render(); } catch (e) { toast(e.message, "err"); }
      }));
      card.querySelectorAll("[data-del-ppol]").forEach((b) => b.addEventListener("click", async () => {
        try { await api("/api/v82/patch-policies/delete", { method: "POST", headers: hdrs(), body: JSON.stringify({ id: b.dataset.delPpol }) }); render(); } catch (e) { toast(e.message, "err"); }
      }));
      card.querySelectorAll("[data-cs-deploy]").forEach((b) => b.addEventListener("click", async () => {
        try {
          const agRes = await api("/api/v56/rmm-agent/list", { headers: hdrs() }).catch(() => ({ agents: [] }));
          const item = (cs.catalog || []).find((c) => c.id === b.dataset.csDeploy);
          const osKind = (o) => (/mac|darwin/i.test(o) ? "macos" : (/^win/i.test(o) ? "windows" : "linux"));
          const eligible = (agRes.agents || []).filter((a) => a.online && !a.revoked && (item?.os || []).includes(osKind(String(a.os || ""))));
          const none = tf("v88ComstoreNone", "Nothing was sent: no online endpoint can take {name}.", { name: item?.name || b.dataset.csDeploy });
          if (!eligible.length) { toast(none, "err"); return; }
          const customers = [...new Set(eligible.map((a) => a.customer_name || a.customer_id || "").filter(Boolean))].sort();
          const wrap = document.createElement("div");
          wrap.style.cssText = "max-width:460px;display:flex;flex-direction:column;gap:8px;font-size:12px";
          wrap.innerHTML = `
            ${customers.length ? `<select id="cs-pick-cust"><option value="">${esc(t("v86ComstoreAllCust", "All customers"))}</option>${customers.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>` : ""}
            <div id="cs-pick-list" style="max-height:220px;overflow:auto;border:1px solid var(--border);border-radius:8px;padding:6px;display:flex;flex-direction:column;gap:4px"></div>
            <div style="display:flex;justify-content:flex-end;gap:6px"><button type="button" class="btn xs primary" id="cs-pick-go">${esc(t("v86ComstoreDeployBtn", "Install"))}</button></div>
          `;
          const renderList = () => {
            const cf = wrap.querySelector("#cs-pick-cust")?.value || "";
            const rows = eligible.filter((a) => !cf || (a.customer_name || a.customer_id || "") === cf);
            wrap.querySelector("#cs-pick-list").innerHTML = rows.map((a) => `<label style="display:flex;align-items:center;gap:6px"><input type="checkbox" class="cs-pick-cb" value="${esc(a.agent_id)}" checked /> <strong>${esc(a.hostname || a.agent_id)}</strong> <span class="hint">${esc(a.customer_name || a.os || "")}</span></label>`).join("");
          };
          renderList();
          wrap.querySelector("#cs-pick-cust")?.addEventListener("change", renderList);
          const modal = window.LanMapUI?.openModal?.({ title: `${t("v86ComstorePickTitle", "Select target endpoints")}: ${item?.name || b.dataset.csDeploy}`, content: wrap });
          wrap.querySelector("#cs-pick-go")?.addEventListener("click", async () => {
            const chosen = [...wrap.querySelectorAll(".cs-pick-cb:checked")].map((c) => c.value);
            if (!chosen.length) { toast(none, "err"); return; }
            const headers = await window.LanMapCore.stepUpHeaders(item?.name || b.dataset.csDeploy);
            if (!headers) return;
            try {
              const r = await api("/api/v82/comstore/install", { method: "POST", headers: { ...hdrs(), ...headers }, body: JSON.stringify({ item_id: b.dataset.csDeploy, target_agent_ids: chosen }) });
              modal?.close?.();
              const n = r.deployment?.dispatched_count || 0;
              if (n > 0) toast(tf("v86ComstoreDispatched", "Dispatched to {n} online endpoint(s).", { n })); else toast(none, "err");
            } catch (e) { toast(e.message, "err"); }
          });
        } catch (e) { toast(e.message, "err"); }
      }));
      card.querySelector("#p29-rd-save")?.addEventListener("click", async () => {
        try {
          await api("/api/v82/rd-recording/save", { method: "POST", headers: hdrs(), body: JSON.stringify({ enabled: card.querySelector("#p29-rd-rec").checked }) });
          toast(t("v82Saved", "Saved")); render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#p29-scale-save")?.addEventListener("click", async () => {
        try {
          await api("/api/v82/scale/save", { method: "POST", headers: hdrs(), body: JSON.stringify({ lazy_bundles_enabled: card.querySelector("#p29-lazy-en").checked, db_backend: card.querySelector("#p29-db-be").value, pg_pool_size: Number(card.querySelector("#p29-pg-pool").value || 20) }) });
          toast(t("v82Saved", "Saved")); render();
        } catch (e) { toast(e.message, "err"); }
      });
    };

    _renderPhase29 = render;
    render();
  }

  const _boot29 = () => {
    setTimeout(mountPhase29Card, 350);
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(mountPhase29Card, 120));
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", _boot29);
  } else {
    _boot29();
  }
})();
