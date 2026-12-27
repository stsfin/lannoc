/* Z9 Control Center — Billing, a tab of the hub for service providers: contracts, working time, invoices and the tickets of alerts. */
(() => {
  "use strict";

  const { t, esc, toast, rmmHeaders, fetchJson, postJson, serverText, drawCard, press, askDelete, moreRows } = window.LanMapCore;
  const { msp, customers, nameIn, customerSelect, faultLine, reset } = window.LanNocRmmHubs;
  const INVOICES = 6;

  async function render(box, again, fresh) {
    const [data, custs] = await Promise.all([fetchJson("/api/v56/psa/summary", { headers: rmmHeaders() }), customers()]);
    const contracts = (data.contracts || []).filter((c) => c.active !== false);
    const invoices = data.invoices || [];
    const dedup = data.dedup_open_tickets || [];
    const field = (key, english) => `placeholder="${esc(t(key, english))}" aria-label="${esc(t(key, english))}" title="${esc(t(key, english))}"`;
    drawCard(box, `
      ${faultLine(custs)}
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;font-size:12px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px">${esc(t("v272ContractsTitle", "Recurring Per-Endpoint Contracts"))}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px">
            <input id="v272-cname" ${field("v272ContractPh", "Contract name")} />
            ${customerSelect("v272-cid", custs)}
            <input id="v272-base" type="number" min="0" step="any" ${field("v83BaseFeePh", "Base fee (€)")} />
            <input id="v272-ep" type="number" min="0" step="any" ${field("v83PerEpPh", "Per endpoint (€)")} />
          </div>
          <div style="display:flex;gap:6px;margin-bottom:8px">
            <button type="button" class="btn xs primary" id="v272-save-ctr">${esc(t("v272SaveCtr", "+ Save Contract"))}</button>
            <button type="button" class="btn xs" id="v272-gen-inv">${esc(t("v272GenInv", "Generate Invoice"))}</button>
          </div>
          ${contracts.map((c) => `<div style="padding:4px 0;border-top:1px solid var(--border)"><strong>${esc(c.name)}</strong> (${esc(nameIn(custs, c.customer_id))}) — ${esc(t("v83CtrPrice", "{base} + {rate} per endpoint {cur}", { base: Number(c.base_monthly_fee), rate: Number(c.rate_per_endpoint), cur: c.currency || "" }))} <button type="button" class="btn xs v272-ctr-del" data-id="${esc(c.id)}" aria-label="${esc(t("askDelete", "Delete “{name}”?", { name: c.name }))}">✕</button></div>`).join("") || `<div class="hint">${esc(t("v272NoCtr", "No contracts yet."))}</div>`}
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px">${esc(t("v272TimeTitle", "Log Billable Ticket Time"))}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px">
            <input id="v272-tid" ${field("v83TicketIdPh", "Ticket ID")} />
            ${customerSelect("v272-tcust", custs)}
            <input id="v272-mins" type="number" value="30" min="1" ${field("v83MinutesPh", "Minutes")} />
            <input id="v272-rate" type="number" value="95" min="0" step="any" ${field("v83HourlyRatePh", "Hourly rate (€)")} />
          </div>
          <input id="v272-note" ${field("v272NotePh", "Work performed…")} style="width:100%;margin-bottom:6px" />
          <button type="button" class="btn xs primary" id="v272-log-time">${esc(t("v272LogBtn", "+ Log Time"))}</button>
          <div style="margin-top:8px;font-weight:700">${esc(t("v272InvoicesTitle", "Generated Invoices"))} (${invoices.length})</div>
          ${invoices.slice(0, INVOICES).map((inv) => `<div style="padding:4px 0;border-top:1px solid var(--border)"><code>${esc(inv.id)}</code> · ${esc(nameIn(custs, inv.customer_id))} · <strong>${Number(inv.subtotal)} ${esc(inv.currency)}</strong> (${Number(inv.endpoint_count)} ${esc(t("v271Endpoints", "endpoints"))}) ${inv.status === "draft" ? `<button type="button" class="btn xs v272-inv-sent" data-id="${esc(inv.id)}" title="${esc(t("psaSentHint", "The customer then sees the invoice on the portal."))}">${esc(t("psaMarkSent", "Mark as sent"))}</button>` : `<span class="badge" style="font-size:10px">${esc(t("psaSent", "Sent"))}</span>`}</div>`).join("") || `<div class="hint">${esc(t("v272NoInv", "No invoices generated yet."))}</div>`}${moreRows(invoices.length, INVOICES)}
        </div>
      </div>
      <div style="margin-top:10px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px">
        <div style="font-weight:700;margin-bottom:4px">${esc(t("v276DedupTitle", "Deduplicated Alert Tickets & SLA Status"))} <span class="v24-pill ${data.sla_breached_count ? "err" : "ok"}" style="font-size:10px">${esc(t("v83SlaBreaches", "SLA breaches: {n}", { n: Number(data.sla_breached_count || 0) }))}</span></div>
        ${dedup.length ? dedup.map((d) => `<div style="padding:4px 0;border-top:1px solid var(--border)"><code>${esc(d.id)}</code> <strong>${esc(serverText(d.title_key, d.title, d.title_params))}</strong> · ×${Number(d.occurrences)} · ${esc(t("v83Due", "Due {when}", { when: window.LanMapI18n?.formatTs?.(d.sla_resolve_due) || d.sla_resolve_due || "—" }))} <button type="button" class="btn xs v276-close" data-key="${esc(d.alert_key)}">${esc(t("close", "Close"))}</button>${d.description ? `<div class="hint" style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(d.description)}</div>` : ""}</div>`).join("") : `<div class="hint">${esc(t("v276NoDedup", "No open deduplicated alert tickets."))}</div>`}
      </div>`, fresh);
    const $ = (id) => box.querySelector(`#v272-${id}`);
    const send = (path, body) => postJson(`/api/v56/psa/${path}`, body);
    press($("save-ctr"), async () => {
      await send("contracts/save", { name: $("cname").value, customer_id: $("cid").value, base_monthly_fee: Number($("base").value || 0), rate_per_endpoint: Number($("ep").value || 0) });
      toast(t("v272CtrSaved", "Contract saved."), "ok");
      reset(box, "v272-cname", "v272-cid", "v272-base", "v272-ep");
      await again();
    });
    press($("gen-inv"), async () => {
      const customer_id = $("cid").value;
      if (!customer_id) { toast(t("v63ErrCustomer", "Pick a customer."), "err"); return; }
      const make = (once) => send("invoices/generate", { customer_id, again: once });
      let res;
      try { res = await make(false); } catch (e) {
        if (e.key !== "v88ErrAlreadyInvoiced") throw e;
        if (!(await window.LanMapUI.confirm(e.message))) return;
        res = await make(true);
      }
      for (const inv of res.invoices || [res.invoice]) toast(t("v83InvoiceCreated", "Invoice {id} ({total} {cur}) created.", { id: inv.id, total: inv.subtotal, cur: inv.currency }), "ok");
      await again();
    });
    press($("log-time"), async () => {
      await send("time", { ticket_id: $("tid").value, customer_id: $("tcust").value, minutes: Number($("mins").value || 30), hourly_rate: Number($("rate").value || 0), note: $("note").value, billable: true });
      toast(t("v272TimeSaved", "Billable time logged."), "ok");
      reset(box, "v272-tid", "v272-tcust", "v272-mins", "v272-rate", "v272-note");
      await again();
    });
    box.querySelectorAll(".v272-ctr-del").forEach((b) => press(b, async () => {
      const c = contracts.find((x) => x.id === b.dataset.id);
      if (!(await askDelete(c.name))) return;
      await send("contracts/save", { ...c, active: false });
      await again();
    }));
    box.querySelectorAll(".v272-inv-sent").forEach((b) => press(b, async () => { await send("invoices/sent", { id: b.dataset.id }); await again(); }));
    box.querySelectorAll(".v276-close").forEach((b) => press(b, async () => { await send("alerts/autoclose", { alert_key: b.dataset.key, reason: "Closed by hand" }); await again(); }));
  }

  msp.addTab("psa", () => t("v272TabPsa", "PSA & Invoicing"), render, "psa_billing");
  window.LanMapHelp.registerTopic("rmm_psa", "v272TabPsa", "PSA & Invoicing", [
    ["v85HelpPsa1", "Track billable/non-billable time entries on tickets, manage per-customer Recurring Contracts, and generate monthly invoices."],
    ["v85HelpPsa2", "Repeated RMM alerts are deduplicated into a single open ticket with SLA status tracking."],
  ]);
})();
