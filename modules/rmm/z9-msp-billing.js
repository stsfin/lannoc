/* Z9 Control Center — Billing on the MSP dashboard: seats and price per customer and month, the prices and the CSV file. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, fetchJson, fetchOk, authHeaders, rmmHeaders, errorFrom, saveFile, press } = window.LanMapCore;
  const title = () => t("v61BillTitle", "Multi-Tenant MSP Billing & Asset Seat Summary");
  const money = (n) => Number(n || 0).toFixed(2);
  let month = ""; // "": this month
  let asked = 0;

  const RATES = [
    ["server", "srv", () => t("v61BrServer", "Server")],
    ["workstation", "wks", () => t("v61BrWks", "Workstation")],
    ["network_gear", "net", () => t("v61BillNet", "Network Gear")],
    ["mdm_device", "mdm", () => "MDM"],
    ["backup_agent", "bak", () => t("v61BillBackups", "Backups")],
  ];

  const ratesHtml = (b) => `
    <div id="v61-bill-rates-box" style="display:none;margin-bottom:12px;padding:10px;border:1px solid var(--border,#334155);border-radius:8px;background:var(--panel-2,#111827)">
      <div style="font-size:11.5px;font-weight:600;margin-bottom:6px">${esc(t("v62BillRatesHead", "Monthly Unit Prices per Seat"))}</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;align-items:end;font-size:11.5px">
        <label>${esc(t("v61BrCurrency", "Currency"))}<input id="v61-br-cur" type="text" value="${esc(b.currency)}" style="width:100%" /></label>
        ${RATES.map(([key, id, label]) => `<label>${esc(label())}<input id="v61-br-${id}" type="number" step="0.5" min="0" value="${esc(b.rates?.[key] ?? "")}" style="width:100%" /></label>`).join("")}
        <button type="button" class="btn xs primary" id="v61-br-save">${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
    </div>`;

  const TD = "padding:6px 8px";
  const tableHtml = (b) => `
    <div style="overflow-x:auto">
      <table style="width:100%;border-collapse:collapse;font-size:12px">
        <thead>
          <tr style="border-bottom:1px solid var(--border,#334155);text-align:left;color:var(--muted,#94a3b8)">
            ${[t("v61BillCust", "Customer"), t("v61BillSrv", "Servers"), t("v61BillWks", "Workstations"), t("v61BillNet", "Network Gear"), "MDM", t("v61BillBackups", "Backups"), t("v61BillSeats", "Seats")].map((x) => `<th style="${TD}">${esc(x)}</th>`).join("")}
            <th style="${TD};text-align:right">${esc(t("v61BillTotal", "Monthly"))} (${esc(b.currency)})</th>
          </tr>
        </thead>
        <tbody>
          ${(b.customers || []).map((r) => `
            <tr style="border-bottom:1px solid rgba(148,163,184,0.12)">
              <td style="${TD};font-weight:600">${esc(window.LanMapMspPage.customerName(r.customer_id, r.customer_name))}</td>
              ${[r.servers, r.workstations, r.network_gear, r.mdm_devices, r.backups ?? 0].map((n) => `<td style="${TD}">${esc(n)}</td>`).join("")}
              <td style="${TD}"><strong>${esc(r.total_seats)}</strong></td>
              <td style="${TD};text-align:right;font-weight:700">${money(r.monthly_total)}</td>
            </tr>`).join("") || `<tr><td colspan="8" class="hint" style="padding:10px">${esc(t("v61BillEmpty", "No billable assets recorded yet."))}</td></tr>`}
        </tbody>
      </table>
    </div>`;

  async function draw() {
    const box = document.getElementById("v61-msp-billing");
    if (!box) return;
    const mine = ++asked;
    let b;
    try {
      b = await fetchJson(`/api/v61/msp-billing/summary${month ? `?month=${encodeURIComponent(month)}` : ""}`, { headers: rmmHeaders() });
    } catch (e) {
      if (mine !== asked) return;
      month = "";
      // Billing can be switched off on its own; the rest of the page doesn't need it.
      box.innerHTML = `<div class="hint">${esc(title())}: ${esc(trMsg(e.message))} <button type="button" class="btn xs" id="v61-bill-again" title="${esc(t("v61Refresh", "Refresh"))}">↻</button></div>`;
      box.querySelector("#v61-bill-again").addEventListener("click", draw);
      return;
    }
    if (mine !== asked) return;
    b.currency ||= "EUR";
    const months = b.available_months || [];
    box.innerHTML = `
      <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:12px;padding:14px">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
          <div>
            <strong style="font-size:13.5px">${ico("file", 15)} ${esc(title())} (${esc(b.month || "")})</strong>
            <div class="hint" style="font-size:11.5px">${esc(b.total_seats || 0)} ${esc(t("v61TotalSeats", "billable seats"))} · ${esc(t("v61EstMonthly", "Est. Monthly Total"))}: <strong>${money(b.grand_total)} ${esc(b.currency)}</strong></div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
            ${months.length > 1 ? `<select id="v61-bill-month" class="btn xs" style="width:auto" aria-label="${esc(title())}">${months.map((m) => `<option value="${esc(m)}" ${m === b.month ? "selected" : ""}>${esc(m)}</option>`).join("")}</select>` : ""}
            ${b.is_snapshot ? "" /* the prices of that month: saving them would change today's */ : `<button type="button" class="btn xs" id="v61-bill-rates-tog">${ico("settings", 12)} ${esc(t("v62BillRatesBtn", "Billing Rates"))}</button>`}
            <button type="button" class="btn xs primary" id="v61-bill-csv">${esc(t("v61BillExportCsv", "Export Billing CSV"))}</button>
            <button type="button" class="btn xs" id="v61-bill-print">${esc(t("v61BillPrint", "Print / PDF"))}</button>
          </div>
        </div>
        ${b.is_snapshot ? "" : ratesHtml(b)}
        ${tableHtml(b)}
      </div>`;
    const q = (id) => box.querySelector(`#v61-${id}`);
    q("bill-month")?.addEventListener("change", (ev) => {
      month = ev.target.selectedIndex ? ev.target.value : ""; // the first one is this month
      draw();
    });
    // Fetched with the picked role, so the file holds the same customers as the table.
    press(q("bill-csv"), async () => {
      const r = await fetch(`/api/v61/msp-billing/export.csv${b.month ? `?month=${encodeURIComponent(b.month)}` : ""}`, { headers: rmmHeaders() });
      if (!r.ok) throw errorFrom(await r.json().catch(() => null), r.status);
      saveFile(`z9-msp-billing-${b.month}.csv`, await r.blob());
    });
    q("bill-print").addEventListener("click", () => window.print());
    q("bill-rates-tog")?.addEventListener("click", () => {
      const rates = q("bill-rates-box");
      rates.style.display = rates.style.display === "none" ? "block" : "none";
    });
    press(q("br-save"), async () => {
      const body = { currency: q("br-cur").value || "EUR" };
      for (const [key, id] of RATES) body[key] = Number(q(`br-${id}`).value || 0);
      await fetchOk("/api/v61/msp-billing/rates", { method: "POST", headers: authHeaders(), body: JSON.stringify(body) });
      toast(t("v61Saved", "Saved"), "ok");
      await draw();
    });
  }

  window.addEventListener("lanmap:msp-rendered", draw);
})();
