/* Z9 Control Center — The MSP dashboard: its tab, the figures of all customers and their health cards.
   Other parts add their sections after "lanmap:msp-rendered" (billing, contracts). */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, fetchJson, rmmHeaders } = window.LanMapCore;
  const TAB_KEY = "lanmap_show_msp_tab_v1";
  const customerName = (id, name) => name || (id === "default" ? t("v61NoCustomer", "No customer") : id);
  const pct = (v) => (v == null ? "—" : `${v}%`); // null: no endpoint has reported it yet
  let asked = 0;

  const kpiCard = (label, val, sub, color) => `
    <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-left:4px solid ${color};border-radius:10px;padding:12px 14px">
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
          <h2 style="margin:0;display:flex;align-items:center;gap:8px">${ico("shield", 20)}<span>${esc(t("v61MspTitle", "MSP Command Dashboard"))}</span></h2>
          <div class="hint" style="font-size:12px">${esc(t("v61MspSub", "Fleet-wide patch compliance, security posture, customer health, and monthly billable seats."))}</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v61-msp-omni">${ico("search", 13)} ${esc(t("v61OmniBtn", "Search All"))}</button>
          <button type="button" class="btn xs" id="v61-msp-go-map">${ico("network", 13)} ${esc(t("v61MspOpenMap", "Open LAN Map"))}</button>
          <button type="button" class="btn xs primary" id="v61-msp-ref">↻ ${esc(t("v61Refresh", "Refresh"))}</button>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin-bottom:18px">
        ${kpiCard(
          t("v61KpiPatch", "Patch Compliance"),
          pct(pa.patch_compliance_pct),
          `${pa.agents_needing_updates ?? 0} ${t("v61NeedUpdates", "need updates")}`,
          pa.patch_compliance_pct == null ? "var(--muted)" : (pa.not_updated_pct || 0) > 20 ? "var(--red)" : ((pa.not_updated_pct || 0) > 0 ? "var(--amber)" : "var(--green)")
        )}
        ${kpiCard(
          t("v61KpiFleet", "Managed Endpoints"),
          `${fl.online_agents ?? 0} / ${fl.total_agents ?? 0}`,
          `${fl.offline_agents ?? 0} ${t("v61Offline", "offline")} · ${fl.stale_agents_7d ?? 0} ${t("v61Stale7d", "stale (>7d)")} · ${fl.mdm_devices ?? 0} MDM`,
          "#0ea5e9"
        )}
        ${kpiCard(
          t("v61KpiSec", "AV & Disk Encryption"),
          pct(se.encryption_compliant_pct),
          `AV ${pct(se.av_protected_pct)} · ${se.active_critical_alerts ?? 0} ${t("v61CritAlerts", "critical alerts")}`,
          se.encryption_compliant_pct == null ? "var(--muted)" : se.encryption_compliant_pct < 80 ? "var(--amber)" : "var(--green)"
        )}
        ${kpiCard(
          t("v61KpiOps", "Tickets & Warranties"),
          `${op.open_tickets ?? 0} ${t("v61Open", "open")}`,
          `${op.sla_breaches ?? 0} ${t("v61SlaBreach", "SLA/critical")} · ${op.expiring_warranties_90d ?? 0} ${t("v61ExpWar", "warranties <90d")}`,
          (op.sla_breaches || 0) > 0 ? "var(--red)" : "var(--purple)"
        )}
      </div>

      <div style="margin-bottom:18px">
        <div style="font-weight:700;font-size:13.5px;margin-bottom:8px;display:flex;align-items:center;gap:6px">
          ${ico("building", 15)}<span>${esc(t("v61CustHealthHead", "Per-Customer Health Cards"))}</span>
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
                ${c.online}/${c.agents} ${esc(t("v61Online", "online"))} · ${esc(t("v61PatchShort", "Patches"))} ${pct(c.patch_compliance_pct)} · ${c.open_tickets} ${esc(t("v61TicketsShort", "tickets"))}
              </div>
            </div>`).join("") : `<div class="hint">${esc(t("v61NoCustomers", "No customers or enrolled RMM agents yet. Enroll an endpoint in RMM to populate live fleet health."))}</div>`}
        </div>
      </div>

      <div id="v61-msp-billing"></div>`;
  }

  function hide() {
    document.getElementById("v61-msp-view")?.classList.add("hidden");
    document.getElementById("tab-msp")?.classList.remove("active");
  }

  function show() {
    ["map-subbar", "map-view", "table-view", "rack-view", "ipam-view", "zigbee-view", "services-view",
      "campus-view", "stats-view", "audit-view", "flows-view", "rmm-view", "tools-view", "settings-view"
    ].forEach((id) => document.getElementById(id)?.classList.add("hidden"));
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.getElementById("tab-msp")?.classList.add("active");

    let view = document.getElementById("v61-msp-view");
    if (!view) {
      view = document.createElement("div");
      view.id = "v61-msp-view";
      view.style.cssText = "padding:16px 20px 64px;max-width:1460px;margin:0 auto;overflow-y:auto";
      const mapEl = document.getElementById("map-view");
      if (mapEl && mapEl.parentNode) mapEl.parentNode.insertBefore(view, mapEl);
      else document.body.appendChild(view);
    }
    view.classList.remove("hidden");
    return view;
  }

  // atStart: opened as the start page. Somebody who may not see it gets the map instead.
  async function open({ atStart = false } = {}) {
    const view = show();
    const mine = ++asked;
    if (!view.firstElementChild) view.innerHTML = `<div class="hint" style="padding:24px">${esc(t("v61MspLoading", "Loading MSP Command Dashboard..."))}</div>`;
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
      view.innerHTML = `<div class="hint" style="padding:20px;color:var(--red)">❌ ${esc(trMsg(e.message))} <button type="button" class="btn xs" id="v61-msp-ref">↻ ${esc(t("v61Refresh", "Refresh"))}</button></div>`;
      view.querySelector("#v61-msp-ref").addEventListener("click", () => open());
      return;
    }
    if (mine !== asked) return;
    view.innerHTML = pageHtml(dash);
    view.querySelector("#v61-msp-ref").addEventListener("click", () => open());
    view.querySelector("#v61-msp-omni").addEventListener("click", () => window.LanMapSearchAll.open());
    view.querySelector("#v61-msp-go-map").addEventListener("click", () => { hide(); document.getElementById("tab-map")?.click(); });
    view.querySelectorAll(".v61-cust-card").forEach((c) => c.addEventListener("click", () => {
      hide();
      window.LanMapRmmConsole?.openCustomer(c.dataset.cid === "default" ? "-" : c.dataset.cid); // "-": without a customer
    }));
    window.dispatchEvent(new Event("lanmap:msp-rendered"));
  }

  const tabShown = () => { try { return localStorage.getItem(TAB_KEY) === "1"; } catch (_) { return false; } };

  // Shows or hides the tab; keep: also after a reload of the page.
  function showTab(on, keep = true) {
    if (keep) try { localStorage.setItem(TAB_KEY, on ? "1" : "0"); } catch (_) { /* until the next reload */ }
    document.getElementById("tab-msp")?.classList.toggle("hidden", !on);
    for (const id of ["v61-msp-tab-vis", "p17-vis-msp"]) {
      const box = document.getElementById(id);
      if (box) box.checked = on;
    }
  }

  const tabHtml = () => `${ico("shield", 13)}<span>${esc(t("v61TabMsp", "MSP"))}</span>`;

  function mountTab() {
    const mapTab = document.getElementById("tab-map");
    if (!mapTab?.parentNode || document.getElementById("tab-msp")) return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "tab-btn" + (tabShown() ? "" : " hidden");
    btn.id = "tab-msp";
    btn.style.cssText = "display:inline-flex;align-items:center;gap:5px";
    btn.innerHTML = tabHtml();
    btn.title = t("v61MspTitle", "MSP Command Dashboard");
    btn.addEventListener("click", () => open());
    mapTab.parentNode.insertBefore(btn, mapTab.nextSibling);
    // Hide the page whenever any other tab is clicked, also one that is added later (RMM)
    document.addEventListener("click", (ev) => {
      const tab = ev.target.closest?.(".tab-btn");
      if (tab && tab.id !== "tab-msp") hide();
    }, true);
  }

  window.LanMapMspDashboard = { open, hide, customerName, tabShown, showTab };

  window.addEventListener("lanmap:langchange", () => {
    const btn = document.getElementById("tab-msp");
    if (btn) {
      btn.innerHTML = tabHtml();
      btn.title = t("v61MspTitle", "MSP Command Dashboard");
    }
    if (document.getElementById("v61-msp-view")?.classList.contains("hidden") === false) open();
  });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(mountTab, 200));
  else setTimeout(mountTab, 200);
})();
