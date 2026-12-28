/* CIS Level 1 Benchmark & NIS2 Hardening Score card (Audit tab). */
(() => {
  "use strict";
  const { t, esc, ico, toast, rmmHeaders, fetchJson, postJson, stepUpHeaders, onTabOpen } = window.Z9Core;
  const ID = "z9-cis-nis2-card";

  // Names of settings in Windows and SSH stay as they are; the colour says whether the setting is as it should be.
  const name = (id) => ({ firewall: t("filevaultFirewall", "Firewall:").replace(/\s*[:：]\s*$/, ""), smbv1_disabled: "SMBv1", rdp_nla: "RDP NLA", disk_encryption: t("commonEncryption", "Disk encryption"), uac_enabled: "UAC", ssh_root_login: "SSH root", unattended_upgrades: "unattended-upgrades" }[id] || id);

  async function refresh(box) {
    try {
      const d = await fetchJson("/api/security/cis-benchmark", { headers: rmmHeaders() });
      const rows = (d.endpoints || []).map((ep) => {
        const pills = (ep.checks || []).map((c) => {
          const cls = c.status === "pass" ? "ok" : (c.status === "fail" ? "err" : "");
          return `<span class="badge ${cls}" style="font-size:10px" title="CIS ${esc(c.cis)}">${esc(name(c.id))}</span>`;
        }).join(" ");
        const fixBtn = ep.safe_fixable?.length
          ? `<button type="button" class="btn xs primary" data-cis-fix="${esc(ep.agent_id)}">${esc(t("cisFixSafeBtn", "Fix all safe items"))} (${ep.safe_fixable.length})</button>`
          : "";
        return `<div style="padding:7px 0;border-bottom:1px solid var(--border)">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap">
            <span><b>${esc(ep.hostname)}</b> <span class="badge">${esc(ep.os)}</span> <span class="badge ${ep.nis2_grade === "A" ? "ok" : (ep.nis2_grade === "D" ? "err" : "warn")}">${ep.score_pct != null ? `${ep.score_pct}% (${ep.nis2_grade})` : "—"}</span>${ep.scanned_at ? ` <span class="hint">${esc(new Date(ep.scanned_at).toLocaleString())}</span>` : ""}</span>
            <span style="display:flex;gap:5px">
              <button type="button" class="btn xs" data-cis-scan="${esc(ep.agent_id)}">${esc(t("v59DnsblRun", "Scan"))}</button>
              ${fixBtn}
            </span>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:4px">${pills}</div>
        </div>`;
      }).join("") || `<div class="hint">${esc(t("scoreScNoEndpoints", "No endpoints in scope"))}</div>`;
      box.innerHTML = `<div style="margin-bottom:6px"><b>${esc(t("cisFleetScore", "Fleet NIS2 / CIS Score"))}:</b> ${d.fleet_score_pct != null ? `${d.fleet_score_pct}% (${esc(d.nis2_grade)})` : "—"} · ${esc(t("nocProScEndpoints", "Endpoints"))}: ${d.endpoint_count || 0}</div>${rows}`;
      box.querySelectorAll("[data-cis-scan]").forEach((b) => b.addEventListener("click", async () => {
        try {
          const hdrs = await stepUpHeaders(t("cisTitle", "CIS Level 1 & NIS2 Hardening Score"), "/api/security/cis-benchmark/scan");
          if (!hdrs) return;
          await postJson("/api/security/cis-benchmark/scan", { agent_id: b.dataset.cisScan }, hdrs);
          toast(t("commonOpWaiting", "Queued: waiting for the endpoint to pick it up…"), "ok");
        } catch (e) { toast(e.message, "err"); }
      }));
      box.querySelectorAll("[data-cis-fix]").forEach((b) => b.addEventListener("click", async () => {
        try {
          const hdrs = await stepUpHeaders(t("cisFixSafeBtn", "Fix all safe items"), "/api/security/cis-benchmark/fix-safe");
          if (!hdrs) return;
          const r = await postJson("/api/security/cis-benchmark/fix-safe", { agent_id: b.dataset.cisFix }, hdrs);
          toast(`${t("cisFixSafeBtn", "Fix all safe items")}: ${(r.dispatched_checks || []).map(name).join(", ") || "OK"}`, "ok");
          refresh(box);
        } catch (e) { toast(e.message, "err"); }
      }));
    } catch (e) { box.textContent = e.message; }
  }

  function render() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let c = document.getElementById(ID);
    if (!c) {
      c = document.createElement("div");
      c.id = ID;
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("shield", 15)} ${esc(t("cisTitle", "CIS Level 1 & NIS2 Hardening Score"))}</h3>
          <button type="button" class="btn xs" id="z9-cis-ref">${esc(t("alertCorrEvalBtn", "Check now"))}</button>
        </div>
        <div id="z9-cis-out" style="font-size:11.5px;max-height:280px;overflow:auto"></div>`;
      grid.appendChild(c);
      c.querySelector("#z9-cis-ref")?.addEventListener("click", () => refresh(c.querySelector("#z9-cis-out")));
    }
    refresh(c.querySelector("#z9-cis-out"));
  }

  render();
  onTabOpen("tab-audit", render);
})();
