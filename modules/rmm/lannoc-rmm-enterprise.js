/* Z9 Control Center — Settings → RMM: scorecard, update rules, ComStore and the audit log. */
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

  // ── Settings card ──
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
      const pe = data.patch_enterprise || { policies: [] };
      const cs = data.comstore || { catalog: [], policies: [], deployments: [] };
      const aud = data.compliance_audit || { chain_valid: true, total_records: 0, records: [] };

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
          <div style="display:flex;flex-direction:column;gap:5px">${polRows}</div>`;
      } else if (activeTab === "comstore") {
        let folders = [], foldersError = "";
        try {
          const fRes = await api("/api/v56/policies", { headers: hdrs() });
          folders = Array.isArray(fRes.folders) ? fRes.folders : [];
        } catch (err) { foldersError = err.message; }  // without the folders only "all endpoints" could be chosen
        const folderLabel = (fid) => {
          if (!fid || fid === "root") return t("csPolFolderAll", "All endpoints (root)");
          const f = folders.find((x) => String(x.id) === String(fid));
          return f ? String(f.name || fid) : String(fid);
        };
        const appCatalog = (cs.catalog || []).filter((c) => (c.kind || "app") === "app");
        const appName = (aid) => (appCatalog.find((c) => c.id === aid)?.name || aid);
        const polRows = (cs.policies || []).map((p) => {
          const flags = [
            p.auto_install ? t("csPolAutoInstall", "Auto-install missing apps") : "",
            p.auto_update ? t("csPolAutoUpdate", "Auto-update installed apps") : "",
            p.scheduled ? t("csPolScheduled", "Run automatically every 6 hours") : "",
          ].filter(Boolean).join(" · ");
          return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
            <div style="min-width:0">
              <b>${esc(p.name)}</b> <span class="badge" style="font-size:10px">${esc(folderLabel(p.policy_folder_id))}</span>
              <div class="hint" style="font-size:11px">${esc((p.app_ids || []).map(appName).join(", ") || "—")}${flags ? ` · ${esc(flags)}` : ""}</div>
            </div>
            <span style="display:inline-flex;gap:4px;flex-shrink:0">
              <button type="button" class="btn xs" data-cs-pol-enforce="${esc(p.id)}">${esc(t("csPolEnforceBtn", "Enforce Now"))}</button>
              <button type="button" class="btn xs" data-cs-pol-edit="${esc(p.id)}">${esc(t("v87EditProv", "Edit"))}</button>
              <button type="button" class="btn xs" data-cs-pol-del="${esc(p.id)}" title="${esc(tf("v90DelQ", "Delete {name}?", { name: p.name }))}" aria-label="${esc(tf("v90DelQ", "Delete {name}?", { name: p.name }))}">✕</button>
            </span>
          </div>`;
        }).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("csPolEmpty", "No ComStore software policies yet."))}</div>`;

        const items = (cs.catalog || []).map((c) =>
          `<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
            <span><b>${esc(c.name)}</b> <span class="hint">(${esc(c.category)} · ${esc((c.os || []).map((o) => ({ windows: "Windows", macos: "macOS", linux: "Linux" })[o] || o).join(", "))})</span></span>
            <button type="button" class="btn xs" data-cs-deploy="${esc(c.id)}">${esc(t("v82QueueDeploy", "Queue"))}</button>
          </div>`
        ).join("");
        body = `
          <div style="margin-bottom:12px;padding:10px;border:1px solid var(--border);border-radius:8px">
            <div style="font-weight:700;font-size:12.5px;margin-bottom:4px">📦 ${esc(t("csPolHeading", "Software Policies"))}</div>
            <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("csPolHint", "Automatically install and keep chosen ComStore apps up to date on endpoints in a policy folder."))}</div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
              <input id="p29-csp-name" type="text" placeholder="${esc(t("csPolNamePh", "Policy name"))}" style="flex:1;min-width:140px" />
              <select id="p29-csp-folder" style="min-width:150px">
                <option value="root">${esc(t("csPolFolderAll", "All endpoints (root)"))}</option>
                ${folders.map((f) => `<option value="${esc(f.id)}">${esc(f.name || f.id)}</option>`).join("")}
              </select>
              <button type="button" class="btn xs primary" id="p29-csp-save" ${foldersError ? "disabled" : ""}>+ ${esc(t("csPolSaveBtn", "Save Policy"))}</button>
            </div>
            ${foldersError ? `<div class="hint" style="color:var(--danger,#ef4444);margin-bottom:6px">❌ ${esc(foldersError)}</div>` : ""}
            <div style="display:flex;gap:10px;flex-wrap:wrap;font-size:11.5px;margin-bottom:6px">
              <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="p29-csp-inst" checked /> ${esc(t("csPolAutoInstall", "Auto-install missing apps"))}</label>
              <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="p29-csp-upd" checked /> ${esc(t("csPolAutoUpdate", "Auto-update installed apps"))}</label>
              <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="p29-csp-sched" /> ${esc(t("csPolScheduled", "Run automatically every 6 hours"))}</label>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;max-height:96px;overflow:auto;padding:6px;border:1px solid var(--border);border-radius:6px;margin-bottom:8px;font-size:11.5px">
              ${appCatalog.map((c) => `<label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" class="p29-csp-app" value="${esc(c.id)}" /> ${esc(c.name)}</label>`).join("")}
            </div>
            <div style="display:flex;flex-direction:column;gap:5px">${polRows}</div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:6px">${items}</div>`;
      } else if (activeTab === "audit") {
        const rows = (aud.records || []).slice(0, 6).map((r) =>
          `<div style="font-size:11.5px;padding:4px 6px;border-bottom:1px solid var(--border)"><code>#${esc(r.seq)}</code> <b>${esc(r.actor)}</b> · ${esc(r.action)} · ${esc(r.target)} <span class="hint">${esc(String(r.hash || "").slice(0, 10))}…</span></div>`
        ).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v82NoAuditRecs", "No compliance chain entries recorded yet."))}</div>`;
        body = `
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:8px">
            <span class="v24-pill ${aud.chain_valid ? "ok" : "err"}" style="font-size:11px">${aud.chain_valid ? esc(t("v82ChainValid", "SHA-256 Audit Chain Verified")) : esc(t("v82ChainBroken", "Audit Chain Integrity Warning"))} (${esc(aud.total_records || 0)})</span>
          </div>
          <div>${rows}</div>`;
      }

      card.innerHTML = `
        <div class="settings-card-head">
          <h2>🏢 ${esc([t("v82TabScorecard", "Scorecard"), t("v82TabPatch", "Patch Policies"), t("v82TabComStore", "ComStore"), t("v61AirgapLog", "Audit log")].join(" · "))}</h2>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
          ${tabBtn("scorecard", t("v82TabScorecard", "Scorecard"))}
          ${tabBtn("patch", t("v82TabPatch", "Patch Policies"))}
          ${tabBtn("comstore", t("v82TabComStore", "ComStore"))}
          ${data.compliance_audit ? tabBtn("audit", t("v61AirgapLog", "Audit log")) : ""}
        </div>
        <div>${body}</div>
      `;

      card.querySelectorAll("[data-p29-tab]").forEach((b) => {
        b.addEventListener("click", () => { activeTab = b.dataset.p29Tab; render(); });
      });
      card.querySelector("#p29-pp-add")?.addEventListener("click", async () => {
        try {
          await api("/api/v82/patch-policies/save", { method: "POST", headers: hdrs(), body: JSON.stringify({ name: card.querySelector("#p29-pp-name").value.trim(), action: card.querySelector("#p29-pp-act").value, delay_days: Number(card.querySelector("#p29-pp-delay").value || 0), categories: ["security", "critical"] }) });
          toast(t("v82Saved", "Saved")); render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#p29-pp-auto")?.addEventListener("change", async (ev) => {
        try {
          const ok = ev.target.checked ? await window.LanMapCore.stepUpHeaders(t("v86PatchAutoInstall", "Install approved updates automatically (checked every 15 minutes)"), "/api/v82/patch-enterprise/auto-install") : {};
          if (!ok) { ev.target.checked = false; return; }
          await api("/api/v82/patch-enterprise/auto-install", { method: "POST", headers: { ...hdrs(), ...ok }, body: JSON.stringify({ enabled: ev.target.checked }) });
          toast(t("v82Saved", "Saved"));
        } catch (e) { ev.target.checked = !ev.target.checked; toast(e.message, "err"); }
      });
      card.querySelector("#p29-pp-eval")?.addEventListener("click", async () => {
        try {
          const ok = await window.LanMapCore.stepUpHeaders(t("v82TabPatch", "Patch Policies"), "/api/v82/patch-enterprise/evaluate-now");  // it installs what they approve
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
      card.querySelector("#p29-csp-save")?.addEventListener("click", async () => {
        const appIds = [...card.querySelectorAll(".p29-csp-app:checked")].map((cb) => cb.value);
        if (!appIds.length) { toast(t("csPolPickApp", "Select at least one app first."), "warn"); return; }
        const id = card.querySelector("#p29-csp-save").dataset.policyId || "";
        const name = card.querySelector("#p29-csp-name")?.value?.trim() || "";
        const policy_folder_id = card.querySelector("#p29-csp-folder")?.value || "root";
        const auto_install = Boolean(card.querySelector("#p29-csp-inst")?.checked);
        const auto_update = Boolean(card.querySelector("#p29-csp-upd")?.checked);
        const scheduled = Boolean(card.querySelector("#p29-csp-sched")?.checked);
        const headers = await window.LanMapCore.stepUpHeaders(name || t("csPolHeading", "Software Policies"), "/api/v82/comstore/policies/save");
        if (!headers) return;
        try {
          await api("/api/v82/comstore/policies/save", {
            method: "POST",
            headers: { ...hdrs(), ...headers },
            body: JSON.stringify({ ...(id ? { id } : {}), name, policy_folder_id, app_ids: appIds, auto_install, auto_update, scheduled }),
          });
          toast(t("v82Saved", "Saved"));
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelectorAll("[data-cs-pol-edit]").forEach((b) => b.addEventListener("click", () => {
        const p = (cs.policies || []).find((x) => x.id === b.dataset.csPolEdit);
        if (!p) return;
        const folder = card.querySelector("#p29-csp-folder"), fid = p.policy_folder_id || "root";
        if (![...folder.options].some((o) => o.value === fid)) folder.add(new Option(fid, fid));  // a deleted folder must not turn into "all endpoints"
        folder.value = fid;
        card.querySelector("#p29-csp-name").value = p.name || "";
        card.querySelector("#p29-csp-inst").checked = Boolean(p.auto_install);
        card.querySelector("#p29-csp-upd").checked = Boolean(p.auto_update);
        card.querySelector("#p29-csp-sched").checked = Boolean(p.scheduled);
        card.querySelectorAll(".p29-csp-app").forEach((cb) => { cb.checked = (p.app_ids || []).includes(cb.value); });
        card.querySelector("#p29-csp-save").dataset.policyId = p.id;
        card.querySelector("#p29-csp-name").focus();
      }));
      card.querySelectorAll("[data-cs-pol-enforce]").forEach((b) => b.addEventListener("click", async () => {
        const headers = await window.LanMapCore.stepUpHeaders(t("csPolEnforceBtn", "Enforce Now"), "/api/v82/comstore/policies/enforce");
        if (!headers) return;
        try {
          const r = await api("/api/v82/comstore/policies/enforce", {
            method: "POST",
            headers: { ...hdrs(), ...headers },
            body: JSON.stringify({ policy_id: b.dataset.csPolEnforce }),
          });
          toast(tf("csPolEnforcedMsg", "Enforced policy: {n} command(s) dispatched.", { n: r.dispatched || 0 }));
          render();
        } catch (e) { toast(e.message, "err"); }
      }));
      card.querySelectorAll("[data-cs-pol-del]").forEach((b) => b.addEventListener("click", async () => {
        const name = (cs.policies || []).find((x) => x.id === b.dataset.csPolDel)?.name || b.dataset.csPolDel;
        if (!(await window.LanMapUI.confirm(tf("v90DelQ", "Delete {name}?", { name }), { danger: true }))) return;
        const headers = await window.LanMapCore.stepUpHeaders(t("csPolHeading", "Software Policies"), "/api/v82/comstore/policies/delete");
        if (!headers) return;
        try {
          await api("/api/v82/comstore/policies/delete", {
            method: "POST",
            headers: { ...hdrs(), ...headers },
            body: JSON.stringify({ id: b.dataset.csPolDel }),
          });
          render();
        } catch (e) { toast(e.message, "err"); }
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
            const headers = await window.LanMapCore.stepUpHeaders(item?.name || b.dataset.csDeploy, "/api/v82/comstore/install");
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
