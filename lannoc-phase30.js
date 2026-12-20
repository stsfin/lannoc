/**
 * Z9 Control Center — Phase 30 Wave 1 Frontend:
 * - 30.2 Ed25519 RMM Command Signing Key Info
 * - 30.3 Automated CVE & Software Vulnerability Scanner + 1-Click Patch
 * - 30.5 Zero-Trust Break-Glass Ephemeral Local Admin (Built-In LAPS)
 */
(function () {
  "use strict";

  const C = window.LanMapCore || {};
  const esc = (s) => (C.escHtml ? C.escHtml(s) : String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])));
  const t = (k, fb) => {
    try { return (window.LanMapI18n && window.LanMapI18n.t) ? window.LanMapI18n.t("ui." + k, fb) : fb; } catch (_) { return fb; }
  };
  const tf = (k, fb, vars) => {
    let s = String(t(k, fb) || fb);
    for (const [vk, vv] of Object.entries(vars || {})) s = s.replaceAll(`{${vk}}`, String(vv));
    return s;
  };
  const toast = (m, kind) => {
    if (typeof window.showToast === "function") window.showToast(m, kind || "ok");
    else if (C.showToast) C.showToast(m, kind || "ok");
  };
  const hdrs = (extra) => {
    const h = { "Content-Type": "application/json", ...(extra || {}) };
    try {
      const p = window.getAdminPin ? window.getAdminPin() : "";
      if (p) h["X-LanMap-Pin"] = p;
      const tk = localStorage.getItem("lanmap_auth_token_v1") || "";
      if (tk) h["X-LanMap-Token"] = tk;
      const stp = (typeof window.getRmmStepUpToken === "function" && window.getRmmStepUpToken()) || "";
      if (stp) h["X-LanMap-StepUp-Token"] = stp;
    } catch (_) {}
    return h;
  };
  const api = async (url, opts) => {
    const r = await fetch(url, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) {
      const err = new Error(d.error || `HTTP ${r.status}`);
      err.stepUpRequired = Boolean(d.step_up_required);
      throw err;
    }
    return d;
  };

  let _activeTab = "cve";

  function mountPhase30SecurityCard() {
    const host = document.getElementById("settings-panel") || document.getElementById("settings-content");
    if (!host || host.querySelector("#p30-security-card")) return;

    const card = document.createElement("div");
    card.id = "p30-security-card";
    card.className = "card settings-card";
    card.dataset.settingsCat = "security";
    card.style.marginTop = "12px";
    host.appendChild(card);
    if (typeof window._refreshSettingsHub === "function") window._refreshSettingsHub();

    const render = async () => {
      let cve = { findings: [], severity_counts: {}, total_findings: 0, affected_endpoints: 0 };
      let laps = { policy: { rotation_days: 14, password_length: 20, win_account: "Administrator", linux_account: "root", auto_rotate: true }, endpoints: [] };
      let edKey = { algorithm: "Ed25519", public_key: "", fingerprint: "" };
      let agents = [];
      try {
        const [rCve, rLaps, rEd, rAg] = await Promise.all([
          api("/api/v86/cve/report", { headers: hdrs() }).catch(() => cve),
          api("/api/v86/laps/state", { headers: hdrs() }).catch(() => laps),
          api("/api/v56/rmm-agent/signing-key", { headers: hdrs() }).catch(() => edKey),
          api("/api/v56/rmm-agent/list", { headers: hdrs() }).catch(() => ({ agents: [] })),
        ]);
        cve = rCve; laps = rLaps; edKey = rEd; agents = rAg.agents || [];
      } catch (_) {}

      const tabBtn = (id, label) =>
        `<button type="button" class="btn xs ${_activeTab === id ? "primary" : ""}" data-p30-tab="${id}">${esc(label)}</button>`;

      let body = "";
      if (_activeTab === "cve") {
        const sc = cve.severity_counts || {};
        const rows = (cve.findings || []).slice(0, 30).map((f) => {
          const pill = f.severity === "critical" ? "bad" : (f.severity === "high" ? "warn" : "");
          return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
            <div style="min-width:0">
              <span class="v24-pill ${pill}" style="font-size:10px;text-transform:uppercase">${esc(f.severity)} ${esc(f.cvss)}</span>
              <b>${esc(f.cve)}</b> · ${esc(f.hostname)} · <code>${esc(f.software)} ${esc(f.installed_version)}</code> → <code>${esc(f.fixed_version)}</code>
              <div class="hint" style="margin:2px 0 0;font-size:11px">${esc(f.summary)}</div>
            </div>
            ${f.patchable ? `<button type="button" class="btn xs primary" data-p30-patch-aid="${esc(f.agent_id)}" data-p30-patch-cve="${esc(f.cve)}">${esc(t("v86CvePatchBtn", "Patch App"))}</button>` : ""}
          </div>`;
        }).join("") || `<div class="hint">${esc(t("v86CveEmpty", "No known CVEs detected across enrolled endpoints."))}</div>`;
        body = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
            <div style="display:flex;gap:8px;font-size:12px">
              <span class="v24-pill ${(sc.critical || 0) > 0 ? "bad" : "ok"}">${esc(t("v86CveCrit", "Critical"))}: ${sc.critical || 0}</span>
              <span class="v24-pill ${(sc.high || 0) > 0 ? "warn" : ""}">${esc(t("v86CveHigh", "High"))}: ${sc.high || 0}</span>
              <span class="v24-pill">${esc(t("v86CveAffected", "Affected Endpoints"))}: ${cve.affected_endpoints || 0}</span>
            </div>
            <button type="button" class="btn xs primary" id="p30-cve-scan">${esc(t("v86CveScanBtn", "Scan Fleet Now"))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:5px;max-height:300px;overflow:auto">${rows}</div>`;
      } else if (_activeTab === "laps") {
        const pol = laps.policy || {};
        const epMap = new Map((laps.endpoints || []).map((e) => [e.agent_id, e]));
        const epRows = (agents || []).map((a) => {
          const rec = epMap.get(a.agent_id);
          const statusTxt = rec
            ? `${esc(rec.account)} · ${rec.expired ? `<span style="color:var(--danger,#ef4444)">${esc(t("v86LapsExpired", "Expired"))}</span>` : esc(tf("v86LapsDaysLeft", "{n}d left", { n: rec.days_left }))}`
            : esc(t("v86LapsNotEscrowed", "Not rotated yet"));
          const extraTxt = rec?.pending
            ? ` · <span class="hint">${esc(t("v86LapsPending", "Waiting for the endpoint to confirm the new password"))}</span>`
            : (rec?.last_error ? ` · <span style="color:var(--danger,#ef4444)">${esc(t("v86LapsRotFailed", "Last rotation did not run on the endpoint"))}</span>` : "");
          return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
            <div><b>${esc(a.hostname || a.agent_id)}</b> <span class="hint">(${esc(a.os || "")})</span> · ${statusTxt}${extraTxt}</div>
            <div style="display:flex;gap:5px">
              <button type="button" class="btn xs" data-p30-laps-rot="${esc(a.agent_id)}">${esc(t("v86LapsRotateBtn", "Rotate"))}</button>
              ${rec?.has_escrow ? `<button type="button" class="btn xs primary" data-p30-laps-rev="${esc(a.agent_id)}">${esc(t("v86LapsRevealBtn", "Reveal (Step-Up)"))}</button>` : ""}
            </div>
          </div>`;
        }).join("") || `<div class="hint">${esc(t("v86LapsNoAgents", "No RMM endpoints enrolled yet."))}</div>`;
        body = `
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:12px">
            <label>${esc(t("v86LapsRotDays", "Rotation (days)"))}: <input id="p30-laps-days" type="number" min="7" max="90" value="${Number(pol.rotation_days || 14)}" style="width:62px" /></label>
            <label>${esc(t("v86LapsWinAcct", "Win Account"))}: <input id="p30-laps-win" type="text" value="${esc(pol.win_account || "Administrator")}" style="width:115px" /></label>
            <label>${esc(t("v86LapsLinAcct", "Linux Account"))}: <input id="p30-laps-lin" type="text" value="${esc(pol.linux_account || "root")}" style="width:85px" /></label>
            <label style="display:inline-flex;align-items:center;gap:4px"><input id="p30-laps-auto" type="checkbox" ${pol.auto_rotate !== false ? "checked" : ""} /> ${esc(t("v86LapsAuto", "Auto-rotate"))}</label>
            <button type="button" class="btn xs primary" id="p30-laps-save">${esc(t("v82SaveBtn", "Save"))}</button>
          </div>
          <div id="p30-laps-reveal-box" style="display:none;margin-bottom:8px;padding:8px 10px;border:1px solid var(--accent,#38bdf8);border-radius:6px;background:rgba(56,189,248,0.1);font-size:12px"></div>
          <div style="display:flex;flex-direction:column;gap:5px;max-height:260px;overflow:auto">${epRows}</div>`;
      } else {
        body = `
          <div style="padding:8px 10px;border:1px solid var(--border);border-radius:6px;font-size:12px">
            <div style="font-weight:700;margin-bottom:4px">${esc(t("v86Ed25519Title", "Asymmetric Ed25519 RMM Command & Update Signing"))}</div>
            <div class="hint" style="margin:0 0 6px">${esc(t("v86Ed25519Desc", "All RMM commands, self-updates, and uninstall envelopes are signed with this server's Ed25519 private key and pinned by Rust agents at enrollment (with HMAC-SHA256 fallback for legacy agents)."))}</div>
            <div><b>${esc(t("v86Ed25519Fp", "Fingerprint"))}:</b> <code>${esc(edKey.fingerprint || "—")}</code></div>
            <div style="margin-top:4px;word-break:break-all"><b>${esc(t("v86Ed25519Pub", "Public Key (Hex)"))}:</b> <code>${esc(edKey.public_key || "—")}</code></div>
          </div>`;
      }

      card.innerHTML = `
        <div class="card-hd" style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
          <div style="font-weight:700">${esc(t("v86SecSuiteTitle", "CVE Vulnerability Radar, Built-In LAPS & Ed25519 Signing"))}</div>
          <div style="display:flex;gap:4px;flex-wrap:wrap">
            ${tabBtn("cve", t("v86TabCve", "CVE Radar"))}
            ${tabBtn("laps", t("v86TabLaps", "Built-In LAPS"))}
            ${tabBtn("ed25519", t("v86TabEd25519", "Ed25519 Key"))}
          </div>
        </div>
        <div style="margin-top:8px">${body}</div>`;

      card.querySelectorAll("[data-p30-tab]").forEach((b) => b.addEventListener("click", () => { _activeTab = b.dataset.p30Tab; render(); }));
      card.querySelector("#p30-cve-scan")?.addEventListener("click", async () => {
        try {
          const r = await api("/api/v86/cve/scan", { method: "POST", headers: hdrs(), body: "{}" });
          toast(tf("v86CveScanDone", "CVE scan complete: {n} finding(s) across {e} endpoint(s).", { n: r.total_findings || 0, e: r.affected_endpoints || 0 }));
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelectorAll("[data-p30-patch-cve]").forEach((b) => b.addEventListener("click", async () => {
        try {
          await api("/api/v86/cve/patch", { method: "POST", headers: hdrs(), body: JSON.stringify({ agent_id: b.dataset.p30PatchAid, cve: b.dataset.p30PatchCve }) });
          toast(t("v86CvePatchSent", "Signed patch command dispatched."));
        } catch (e) { toast(e.message, "err"); }
      }));
      card.querySelector("#p30-laps-save")?.addEventListener("click", async () => {
        try {
          await api("/api/v86/laps/policy", {
            method: "POST",
            headers: hdrs(),
            body: JSON.stringify({
              rotation_days: Number(card.querySelector("#p30-laps-days").value || 14),
              win_account: card.querySelector("#p30-laps-win").value.trim(),
              linux_account: card.querySelector("#p30-laps-lin").value.trim(),
              auto_rotate: card.querySelector("#p30-laps-auto").checked,
            }),
          });
          toast(t("v82Saved", "Saved"));
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelectorAll("[data-p30-laps-rot]").forEach((b) => b.addEventListener("click", async () => {
        try {
          if (typeof window.ensureRmmStepUp === "function" && !(await window.ensureRmmStepUp("LAPS Rotate"))) return;
          await api("/api/v86/laps/rotate", { method: "POST", headers: hdrs(), body: JSON.stringify({ agent_id: b.dataset.p30LapsRot }) });
          toast(t("v86LapsRotateQueued", "Rotation sent. The new password is escrowed once the endpoint confirms the change."));
          render();
        } catch (e) { toast(e.message, "err"); }
      }));
      card.querySelectorAll("[data-p30-laps-rev]").forEach((b) => b.addEventListener("click", async () => {
        try {
          if (typeof window.ensureRmmStepUp === "function" && !(await window.ensureRmmStepUp("LAPS Reveal"))) return;
          const r = await api("/api/v86/laps/reveal", { method: "POST", headers: hdrs(), body: JSON.stringify({ agent_id: b.dataset.p30LapsRev, reason: "UI break-glass reveal" }) });
          const box = card.querySelector("#p30-laps-reveal-box");
          if (box) {
            box.style.display = "";
            box.innerHTML = `<b>${esc(r.hostname)} (${esc(r.account)}):</b> <code style="user-select:all;font-size:13px">${esc(r.password)}</code>${r.pending_password ? ` · ${esc(t("v86LapsPendingPw", "Newer password, not confirmed yet:"))} <code style="user-select:all;font-size:13px">${esc(r.pending_password)}</code>` : (r.unconfirmed ? ` · <span class="hint">${esc(t("v86LapsPending", "Waiting for the endpoint to confirm the new password"))}</span>` : "")} · <span class="hint">${esc(t("v86LapsAuditNote", "Access logged to SHA-256 audit chain."))}</span>`;
          }
        } catch (e) { toast(e.message, "err"); }
      }));
    };

    render();
  }

  window.LanNocPhase30 = { mountPhase30SecurityCard };
  const _boot30 = () => {
    setTimeout(mountPhase30SecurityCard, 450);
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(mountPhase30SecurityCard, 150));
  };
  if (document.readyState === "loading") window.addEventListener("DOMContentLoaded", _boot30);
  else _boot30();
})();
