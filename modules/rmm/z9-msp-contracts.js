/* Contract renewals, open tickets and the patch level on the MSP dashboard. */
(() => {
  "use strict";
  const { t, esc, ico, toast, rmmHeaders, fetchJson, postJson } = window.Z9Core;
  const ID = "v63-msp-exp";
  let data = null;

  async function load(sec) {
    const body = sec.querySelector("#v63-msp-exp-body");
    try {
      const [r, cust] = await Promise.all([
        fetchJson("/api/v63/msp/expanded", { headers: rmmHeaders() }),
        fetchJson("/api/v56/rmm-agent/customers", { headers: rmmHeaders() }),
      ]);
      data = r;
      const pick = sec.querySelector("#v63-msp-cust");
      const old = pick.value;
      pick.innerHTML = `<option value="">${esc(t("commonCustomer", "Customer"))}</option>` + (cust.customers || []).map((c) => `<option value="${esc(c.id)}">${esc(c.name || c.id)}</option>`).join("");
      pick.value = old;
      const renewals = (rows) => rows.map((x) => `<span class="badge ${x.days_left < 0 ? "err" : "warn"}">${esc(x.customer_name)} · ${esc(x.renewal_date)}</span>`).join(" ") || esc(t("commonDcMdmNone", "None"));
      const slaRows = (r.sla_status || []).map((s) => {
        const cls = s.sla_met === false ? "err" : s.sla_met === true ? "ok" : "";
        const val = s.measured_uptime_pct === null ? t("commonStUnknown", "Unknown") : `${s.measured_uptime_pct}%`;
        const tag = s.sla_met === false ? ` · ${t("mspSlaBreach", "Below SLA")}` : "";
        return `<span class="badge ${cls}">${esc(s.customer_name)}: ${esc(val)} / ${esc(s.sla_target_pct)}%${esc(tag)}</span>`;
      }).join(" ");
      const patch = r.current_compliance_pct === null ? t("commonStUnknown", "Unknown") : t("mspPatch", "{p}% of the {k} endpoints that have reported (of {n})", { p: r.current_compliance_pct, k: r.endpoints_known, n: r.endpoints_total });
      body.innerHTML = `
        <div><strong>${esc(t("mspDashKpiPatch", "Patch Compliance"))}:</strong> ${esc(patch)}</div>
        ${slaRows ? `<div><strong>${esc(t("mspSlaStatus", "Contract SLA (30d uptime)"))}:</strong> ${slaRows}</div>` : ""}
        <div><strong>${esc(t("mspRenew", "Contracts to renew within 60 days"))}:</strong> ${renewals(r.renewals_soon)}</div>
        ${r.renewals_overdue.length ? `<div><strong>${esc(t("mspOverdue", "Renewal date has passed"))}:</strong> ${renewals(r.renewals_overdue)}</div>` : ""}
        <div><strong>${esc(t("commonMobOpenTkts", "Open tickets"))}:</strong> ${esc(r.open_ticket_count)}</div>
        ${r.open_tickets_queue.map((x) => `<div style="padding-inline-start:12px">${esc(x.subject || x.title || x.id)}</div>`).join("")}`;
    } catch (e) { body.textContent = e.message; }
  }

  function render() {
    const view = document.getElementById("v61-msp-view");
    if (!view) return;
    let sec = document.getElementById(ID);
    if (!sec) {
      sec = document.createElement("div");
      sec.id = ID;
      sec.className = "stats-chart-card";
      sec.style.marginTop = "14px";
      sec.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("activity", 15)} ${esc(t("mspTitle", "Renewals, Open Tickets & Patch Level"))}</h3>
          <button type="button" class="btn xs" id="v63-msp-pdf">${ico("printer", 12)} ${esc(t("commonBillPrint", "Print / PDF"))}</button>
        </div>
        <div id="v63-msp-exp-body" style="font-size:12px;display:grid;gap:6px;margin-bottom:10px"></div>
        <form style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;font-size:12px">
          <select id="v63-msp-cust" class="btn xs" aria-label="${esc(t("commonCustomer", "Customer"))}"></select>
          <label>${esc(t("wanTestSlaTarget", "SLA Target"))} % <input type="number" id="v63-msp-sla" min="90" max="100" step="0.001" value="99.9" style="width:84px" /></label>
          <label>${esc(t("mspDate", "Renewal date"))} <input type="date" id="v63-msp-date" /></label>
          <button type="submit" class="btn xs primary">${esc(t("save", "Save"))}</button>
        </form>`;
      view.appendChild(sec);
      sec.querySelector("#v63-msp-pdf").addEventListener("click", () => window.print());
      sec.querySelector("#v63-msp-cust").addEventListener("change", (ev) => {
        const c = data?.contracts?.[ev.target.value];
        sec.querySelector("#v63-msp-sla").value = c?.sla_target_pct ?? 99.9;
        sec.querySelector("#v63-msp-date").value = String(c?.renewal_date || "").slice(0, 10);
      });
      sec.querySelector("form").addEventListener("submit", async (ev) => {
        ev.preventDefault();
        try {
          await postJson("/api/v63/msp/contract", { customer_id: sec.querySelector("#v63-msp-cust").value, sla_target_pct: sec.querySelector("#v63-msp-sla").value, renewal_date: sec.querySelector("#v63-msp-date").value });
          toast(t("commonSaved", "Saved"), "ok");
          load(sec);
        } catch (e) { toast(e.message, "err"); }
      });
    }
    load(sec);
  }

  window.addEventListener("z9:msp-rendered", render);
})();
