/* Z9 Control Center — The MSP dashboard: the figures of all customers and their health cards. z9-msp-tab.js loads and opens it.
   Other parts add their sections after "z9:msp-rendered" (billing, contracts). */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, fetchJson, rmmHeaders } = window.Z9Core;
  const customerName = (id, name) => name || (id === "default" ? t("rmmPageNoCustomer", "No customer") : id);
  const pct = (v) => (v == null ? "—" : `${v}%`); // null: no endpoint has reported it yet
  let asked = 0;

  const kpiCard = (label, val, sub, color) => `
    <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-inline-start:4px solid ${color};border-radius:10px;padding:12px 14px">
      <div style="font-size:11px;color:var(--muted,#94a3b8);font-weight:600;text-transform:uppercase">${esc(label)}</div>
      <div style="font-size:24px;font-weight:800;margin:4px 0;color:${color}">${esc(val)}</div>
      <div class="hint" style="font-size:11.5px">${esc(sub)}</div>
    </div>`;

  function pageHtml(dash) {
    const fl = dash.fleet || {};
    const pa = dash.patching || {};
    const se = dash.security || {};
    const op = dash.operations || {};
    const custs = dash.customers || [];
    return `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px">
        <div>
          <h2 style="margin:0;display:flex;align-items:center;gap:8px">${ico("shield", 20)}<span>${esc(t("mspDashTitle", "MSP Command Dashboard"))}</span></h2>
          <div class="hint" style="font-size:12px">${esc(t("mspDashSub", "Fleet-wide patch compliance, security posture, customer health, and monthly billable seats."))}</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v61-msp-omni">${ico("search", 13)} ${esc(t("searchAllBtn", "Search All"))}</button>
          <button type="button" class="btn xs" id="v61-msp-go-map">${ico("network", 13)} ${esc(t("mspDashOpenMap", "Open LAN Map"))}</button>
          <button type="button" class="btn xs primary" id="v61-msp-ref">↻ ${esc(t("commonRefresh", "Refresh"))}</button>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin-bottom:18px">
        ${kpiCard(
          t("mspDashKpiPatch", "Patch Compliance"),
          pct(pa.patch_compliance_pct),
          `${pa.agents_needing_updates ?? 0} ${t("mspDashNeedUpdates", "need updates")}`,
          pa.patch_compliance_pct == null ? "var(--muted)" : (pa.not_updated_pct || 0) > 20 ? "var(--red)" : ((pa.not_updated_pct || 0) > 0 ? "var(--amber)" : "var(--green)")
        )}
        ${kpiCard(
          t("mspDashKpiFleet", "Managed Endpoints"),
          `${fl.online_agents ?? 0} / ${fl.total_agents ?? 0}`,
          `${fl.offline_agents ?? 0} ${t("commonOffline", "offline")} · ${fl.stale_agents_7d ?? 0} ${t("mspDashStale7d", "stale (>7d)")} · ${fl.mdm_devices ?? 0} MDM`,
          "#0ea5e9"
        )}
        ${kpiCard(
          t("mspDashKpiSec", "AV & Disk Encryption"),
          pct(se.encryption_compliant_pct),
          `AV ${pct(se.av_protected_pct)} · ${se.active_critical_alerts ?? 0} ${t("mspDashCritAlerts", "critical alerts")}`,
          se.encryption_compliant_pct == null ? "var(--muted)" : se.encryption_compliant_pct < 80 ? "var(--amber)" : "var(--green)"
        )}
        ${kpiCard(
          t("mspDashKpiOps", "Tickets & Warranties"),
          `${op.open_tickets ?? 0} ${t("searchAllOpen", "open")}`,
          `${op.sla_breaches ?? 0} ${t("mspDashSlaBreach", "SLA/critical")} · ${op.expiring_warranties_90d ?? 0} ${t("mspDashExpWar", "warranties <90d")}`,
          (op.sla_breaches || 0) > 0 ? "var(--red)" : "var(--purple)"
        )}
      </div>

      <div style="margin-bottom:18px">
        <div style="font-weight:700;font-size:13.5px;margin-bottom:8px;display:flex;align-items:center;gap:6px">
          ${ico("building", 15)}<span>${esc(t("mspDashCustHealthHead", "Per-Customer Health Cards"))}</span>
          <span class="badge">${custs.length}</span>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px">
          ${custs.length ? custs.map((c) => `
            <div class="v61-cust-card" data-cid="${esc(c.customer_id)}" style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:10px;padding:12px;cursor:pointer">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <strong style="font-size:13px">${esc(customerName(c.customer_id, c.name))}</strong>
                <span class="badge ${c.status === "healthy" ? "ok" : (c.status === "critical" ? "err" : "")}">${pct(c.health_score)}</span>
              </div>
              <div class="hint" style="font-size:11.5px;margin-top:6px">
                ${c.online}/${c.agents} ${esc(t("commonOnline", "online"))} · ${esc(t("mspDashPatchShort", "Patches"))} ${pct(c.patch_compliance_pct)} · ${c.open_tickets} ${esc(t("mspDashTicketsShort", "tickets"))}
              </div>
            </div>`).join("") : `<div class="hint">${esc(t("mspDashNoCustomers", "No customers or enrolled RMM agents yet. Enroll an endpoint in RMM to populate live fleet health."))}</div>`}
        </div>
      </div>

      <div id="v61-msp-billing"></div>`;
  }

  // atStart: opened as the start page. Somebody who may not see it gets the map instead.
  async function draw(view, atStart) {
    const { open, hide } = window.Z9MspDashboard;
    const mine = ++asked;
    if (!view.querySelector("#v61-msp-ref")) view.innerHTML = `<div class="hint" style="padding:24px">${esc(t("mspDashLoading", "Loading MSP Command Dashboard..."))}</div>`;
    let dash;
    try {
      dash = await fetchJson("/api/v61/msp-dashboard", { headers: rmmHeaders() });
    } catch (e) {
      if (mine !== asked) return;
      if (atStart) {
        hide();
        document.getElementById("tab-map")?.click();
        return;
      }
      view.innerHTML = `<div class="hint" style="padding:20px;color:var(--red)">❌ ${esc(trMsg(e.message))} <button type="button" class="btn xs" id="v61-msp-ref">↻ ${esc(t("commonRefresh", "Refresh"))}</button></div>`;
      view.querySelector("#v61-msp-ref").addEventListener("click", () => open());
      return;
    }
    if (mine !== asked) return;
    view.innerHTML = pageHtml(dash);
    view.querySelector("#v61-msp-ref").addEventListener("click", () => open());
    view.querySelector("#v61-msp-omni").addEventListener("click", () => window.Z9SearchAll.open());
    view.querySelector("#v61-msp-go-map").addEventListener("click", () => { hide(); document.getElementById("tab-map")?.click(); });
    view.querySelectorAll(".v61-cust-card").forEach((c) => c.addEventListener("click", () => {
      hide();
      window.Z9RmmConsole?.openCustomer(c.dataset.cid === "default" ? "-" : c.dataset.cid); // "-": without a customer
    }));
    window.dispatchEvent(new Event("z9:msp-rendered"));
  }

  window.Z9MspPage = { draw, customerName };
})();
