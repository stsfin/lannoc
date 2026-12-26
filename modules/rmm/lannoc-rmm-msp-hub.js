/* Z9 Control Center — MSP Hub UI (Policy Folders & Inheritance,
 * 27.2 PSA Timers/Contracts/Invoicing, 27.3 Customer Self-Service Portal,
 * 27.5 Custom Fields, 27.6 Alert Dedup/SLA,
 * 27.7 M365 & EDR Integrations).
 */
(function () {
  "use strict";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k, fb) => (window.LanMapI18n && typeof window.LanMapI18n.t === "function" ? window.LanMapI18n.t(k, fb) : (fb || k));
  // {name} placeholders filled from params (server data, counts).
  const tf = (k, fb, p) => String(t(k, fb)).replace(/\{(\w+)\}/g, (m, x) => (p && Object.prototype.hasOwnProperty.call(p, x) ? String(p[x]) : m));
  const ftLabel = (s) => ({ text: t("v83FtText", "Text"), secret: t("v85FtSecretHidden", "Secret (hidden in the console)"), number: t("v83FtNumber", "Number"), checkbox: t("v83FtCheckbox", "Checkbox") }[s] || s);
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
      throw Object.assign(new Error(msg), { key: j.error_key || "" });
    }
    return j;
  };

  // Module switches (Settings > Modules); a part of a module that is switched off is not shown.
  const modOn = (k) => !k || (window.Z9_ENABLED_MODULES || {})[k] !== false;
  const TAB_MODULE = { psa: "psa_billing", portal: "portal", integrations: "integrations" };

  let _p27Tab = "policies"; // policies | psa | portal | fields | integrations

  // ── 27.1 Policy Folders & Inheritance ──────────────────────────────────────
  async function renderPolicies(box) {
    box.innerHTML = `<div class="hint">${esc(t("v25Loading", "Loading…"))}</div>`;
    let data;
    try { data = await api("/api/v56/policies"); } catch (e) { box.innerHTML = `<div class="hint" style="color:var(--danger,#ef4444)">${esc(e.message)}</div>`; return; }
    const folders = data.folders || [];
    const customers = (await api("/api/v56/rmm-agent/customers", { headers: hdrs() }).catch(() => ({}))).customers || [];
    const custName = (id) => customers.find((c) => c.id === id)?.name || id;
    box.innerHTML = `
      <div style="margin-bottom:10px"><strong>${esc(t("v271PolTitle", "Hierarchical Policy Folders & Inheritance Engine"))}</strong>
        <div class="hint" style="margin-top:4px;font-size:11px">${esc(t("v85PolAppliedHint", "Watched and ignored services, the limits for processor, memory and disk, and the tray name apply to the endpoints in a folder. The patch schedule is saved only for now."))}</div></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:10px;font-size:12px">
        <input id="v271-name" type="text" placeholder="${esc(t("v271NamePh", "Policy name (e.g. Acme Servers)"))}" />
        <select id="v271-parent">
          <option value="">${esc(t("v271RootOpt", "— Root / Base Policy —"))}</option>
          ${folders.map((f) => `<option value="${esc(f.id)}">${esc(f.name)}</option>`).join("")}
        </select>
        <select id="v271-cust">
          <option value="">${esc(t("v75Customer", "Customer"))}: —</option>
          ${customers.map((c) => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join("")}
        </select>
        <input id="v271-svcs" type="text" placeholder="${esc(t("v271SvcsPh", "Watched services (comma-sep)"))}" />
        <input id="v271-disk" type="number" placeholder="${esc(t("v83DiskPctPh", "Disk % (e.g. 90)"))}" min="50" max="99" />
        <input id="v271-brand" type="text" placeholder="${esc(t("v271BrandPh", "Tray brand override"))}" />
        <button type="button" class="btn xs primary" id="v271-add">${esc(t("v271AddBtn", "+ Save Policy Folder"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:8px">
        ${folders.length ? folders.map((f) => `
          <div style="padding:10px 12px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <div>
                <strong>${esc(f.name)}</strong>
                <span class="badge" style="font-size:10px;margin-left:6px">${Number(f.member_count || 0)} ${esc(t("v271Endpoints", "endpoints"))}</span>
                ${f.customer_id ? `<span class="hint" style="margin-left:6px;font-size:11px">${esc(t("v75Customer", "Customer"))}: ${esc(custName(f.customer_id))}</span>` : ""}
                <span class="hint" style="margin-left:6px;font-size:11px">${(f.chain || []).map((c) => esc(c.name)).join(" → ")}</span>
              </div>
              <button type="button" class="btn xs v271-del" data-id="${esc(f.id)}">✕</button>
            </div>
            <div class="hint" style="margin:4px 0 0;font-size:11px">
              ${esc(tf("v83PolEffDisk", "Disk ≥ {n}%", { n: Number(f.effective?.alert_thresholds?.disk_pct || 90) }))} · ${esc(tf("v83PolEffCpu", "CPU ≥ {n}%", { n: Number(f.effective?.alert_thresholds?.cpu_pct || 95) }))} ·
              ${esc(t("v83PolWatched", "Watched services"))}: ${esc((f.effective?.watched_services || []).join(", ") || "—")}
              ${f.effective?.tray_brand_name ? ` · ${esc(t("v83PolTray", "Tray name"))}: <strong>${esc(f.effective.tray_brand_name)}</strong>` : ""}
            </div>
          </div>`).join("") : `<div class="hint">${esc(t("v271Empty", "No policy folders yet. Create a Base Policy and inherit child policies per Customer or role."))}</div>`}
      </div>`;
    box.querySelector("#v271-add")?.addEventListener("click", async () => {
      try {
        const svcs = (box.querySelector("#v271-svcs").value || "").split(",").map((x) => x.trim()).filter(Boolean);
        const disk = box.querySelector("#v271-disk").value;
        const brand = (box.querySelector("#v271-brand").value || "").trim();
        const overrides = {};
        if (svcs.length) overrides.watched_services = svcs;
        if (disk) overrides.alert_thresholds = { disk_pct: Number(disk) };
        if (brand) overrides.tray_brand_name = brand;
        await api("/api/v56/policies/save", {
          method: "POST", headers: hdrs(),
          body: JSON.stringify({ name: box.querySelector("#v271-name").value, parent_id: box.querySelector("#v271-parent").value, customer_id: box.querySelector("#v271-cust").value, overrides }),
        });
        toast(t("v271SavedToast", "Policy folder saved."));
        renderPolicies(box);
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelectorAll(".v271-del").forEach((b) => b.addEventListener("click", async () => {
      try { await api("/api/v56/policies/delete", { method: "POST", headers: hdrs(), body: JSON.stringify({ id: b.dataset.id }) }); renderPolicies(box); } catch (e) { toast(e.message, "err"); }
    }));
  }

  // ── 27.2 & 27.6 PSA Core (Timers, Contracts, Invoices, SLA Dedup) ──────────
  async function renderPsa(box) {
    box.innerHTML = `<div class="hint">${esc(t("v25Loading", "Loading…"))}</div>`;
    let data;
    try { data = await api("/api/v56/psa/summary"); } catch (e) { box.innerHTML = `<div class="hint" style="color:var(--danger,#ef4444)">${esc(e.message)}</div>`; return; }
    const contracts = (data.contracts || []).filter((c) => c.active !== false);
    const invoices = data.invoices || [];
    const dedup = data.dedup_open_tickets || [];
    box.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;font-size:12px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px">${esc(t("v272ContractsTitle", "Recurring Per-Endpoint Contracts"))}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px">
            <input id="v272-cname" placeholder="${esc(t("v272ContractPh", "Contract name"))}" />
            <input id="v272-cid" placeholder="${esc(t("v272CustIdPh", "Customer ID"))}" />
            <input id="v272-base" type="number" placeholder="${esc(t("v83BaseFeePh", "Base fee (€)"))}" />
            <input id="v272-ep" type="number" placeholder="${esc(t("v83PerEpPh", "Per endpoint (€)"))}" />
          </div>
          <div style="display:flex;gap:6px;margin-bottom:8px">
            <button type="button" class="btn xs primary" id="v272-save-ctr">${esc(t("v272SaveCtr", "+ Save Contract"))}</button>
            <button type="button" class="btn xs" id="v272-gen-inv">${esc(t("v272GenInv", "Generate Invoice"))}</button>
          </div>
          ${contracts.map((c) => `<div style="padding:4px 0;border-top:1px solid var(--border)"><strong>${esc(c.name)}</strong> (<code>${esc(c.customer_id)}</code>) — ${esc(tf("v83CtrPrice", "{base} + {rate} per endpoint {cur}", { base: Number(c.base_monthly_fee), rate: Number(c.rate_per_endpoint), cur: c.currency || "" }))} <button type="button" class="btn xs v272-ctr-del" data-id="${esc(c.id)}" aria-label="${esc(tf("askDelete", "Delete “{name}”?", { name: c.name }))}">✕</button></div>`).join("") || `<div class="hint">${esc(t("v272NoCtr", "No contracts yet."))}</div>`}
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px">${esc(t("v272TimeTitle", "Log Billable Ticket Time"))}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px">
            <input id="v272-tid" placeholder="${esc(t("v83TicketIdPh", "Ticket ID"))}" />
            <input id="v272-tcust" placeholder="${esc(t("v272CustIdPh", "Customer ID"))}" />
            <input id="v272-mins" type="number" value="30" placeholder="${esc(t("v83MinutesPh", "Minutes"))}" />
            <input id="v272-rate" type="number" value="95" placeholder="${esc(t("v83HourlyRatePh", "Hourly rate (€)"))}" />
          </div>
          <input id="v272-note" placeholder="${esc(t("v272NotePh", "Work performed…"))}" style="width:100%;margin-bottom:6px" />
          <button type="button" class="btn xs primary" id="v272-log-time">${esc(t("v272LogBtn", "+ Log Time"))}</button>
          <div style="margin-top:8px;font-weight:700">${esc(t("v272InvoicesTitle", "Generated Invoices"))} (${invoices.length})</div>
          ${invoices.slice(0, 6).map((inv) => `<div style="padding:4px 0;border-top:1px solid var(--border)"><code>${esc(inv.id)}</code> · ${esc(inv.customer_id)} · <strong>${Number(inv.subtotal)} ${esc(inv.currency)}</strong> (${Number(inv.endpoint_count)} ep) ${inv.status === "draft" ? `<button type="button" class="btn xs v272-inv-sent" data-id="${esc(inv.id)}" title="${esc(t("psaSentHint", "The customer then sees the invoice on the portal."))}">${esc(t("psaMarkSent", "Mark as sent"))}</button>` : `<span class="badge" style="font-size:10px">${esc(t("psaSent", "Sent"))}</span>`}</div>`).join("") || `<div class="hint">${esc(t("v272NoInv", "No invoices generated yet."))}</div>`}
        </div>
      </div>
      <div style="margin-top:10px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px">
        <div style="font-weight:700;margin-bottom:4px">${esc(t("v276DedupTitle", "Deduplicated Alert Tickets & SLA Status"))} <span class="v24-pill ${data.sla_breached_count ? "err" : "ok"}" style="font-size:10px">${esc(tf("v83SlaBreaches", "SLA breaches: {n}", { n: Number(data.sla_breached_count || 0) }))}</span></div>
        ${dedup.length ? dedup.map((d) => `<div style="padding:4px 0;border-top:1px solid var(--border)"><code>${esc(d.id)}</code> <strong>${esc(d.title_key ? tf(d.title_key, d.title, d.title_params || {}) : d.title)}</strong> · ×${Number(d.occurrences)} · ${esc(tf("v83Due", "Due {when}", { when: (d.sla_resolve_due || "").slice(0, 16) }))} <button type="button" class="btn xs v276-close" data-key="${esc(d.alert_key)}">${esc(t("close", "Close"))}</button>${d.description ? `<div class="hint" style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(d.description)}</div>` : ""}</div>`).join("") : `<div class="hint">${esc(t("v276NoDedup", "No open deduplicated alert tickets."))}</div>`}
      </div>`;
    box.querySelector("#v272-save-ctr")?.addEventListener("click", async () => {
      try {
        await api("/api/v56/psa/contracts/save", {
          method: "POST", headers: hdrs(),
          body: JSON.stringify({ name: box.querySelector("#v272-cname").value, customer_id: box.querySelector("#v272-cid").value, base_monthly_fee: Number(box.querySelector("#v272-base").value || 0), rate_per_endpoint: Number(box.querySelector("#v272-ep").value || 0) }),
        });
        toast(t("v272CtrSaved", "Contract saved."));
        renderPsa(box);
      } catch (e) { toast(e.message, "err"); }
    });
    const act = (sel, path, body) => box.querySelectorAll(sel).forEach((b) => b.addEventListener("click", async () => {
      const payload = body(b);
      if (!payload) return;
      try { await api("/api/v56/psa/" + path, { method: "POST", headers: hdrs(), body: JSON.stringify(payload) }); renderPsa(box); } catch (e) { toast(e.message, "err"); }
    }));
    act(".v272-ctr-del", "contracts/save", (b) => {
      const c = contracts.find((x) => x.id === b.dataset.id);
      return window.confirm(tf("askDelete", "Delete “{name}”?", { name: c.name })) && { ...c, active: false };
    });
    act(".v272-inv-sent", "invoices/sent", (b) => ({ id: b.dataset.id }));
    act(".v276-close", "alerts/autoclose", (b) => ({ alert_key: b.dataset.key, reason: "Closed by hand" }));
    box.querySelector("#v272-gen-inv")?.addEventListener("click", async () => {
      const cid = (box.querySelector("#v272-cid").value || "").trim() || (contracts[0] && contracts[0].customer_id) || "";
      if (!cid) { toast(t("v85EnterCustomerId", "Enter a Customer ID first."), "err"); return; }
      try {
        const make = (again) => api("/api/v56/psa/invoices/generate", { method: "POST", headers: hdrs(), body: JSON.stringify({ customer_id: cid, again }) });
        let res;
        try { res = await make(false); } catch (e) {
          if (e.key !== "v88ErrAlreadyInvoiced") throw e;
          if (!window.confirm(e.message)) return;
          res = await make(true);
        }
        toast(tf("v83InvoiceCreated", "Invoice {id} ({total} {cur}) created.", { id: res.invoice.id, total: res.invoice.subtotal, cur: res.invoice.currency }));
        renderPsa(box);
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelector("#v272-log-time")?.addEventListener("click", async () => {
      try {
        await api("/api/v56/psa/time", {
          method: "POST", headers: hdrs(),
          body: JSON.stringify({ ticket_id: box.querySelector("#v272-tid").value, customer_id: box.querySelector("#v272-tcust").value, minutes: Number(box.querySelector("#v272-mins").value || 30), hourly_rate: Number(box.querySelector("#v272-rate").value || 0), note: box.querySelector("#v272-note").value, billable: true }),
        });
        toast(t("v272TimeSaved", "Billable time logged."));
        renderPsa(box);
      } catch (e) { toast(e.message, "err"); }
    });
  }

  // ── 27.3 Customer Self-Service Portals & Tokens ────────────────────────────
  async function renderPortal(box) {
    box.innerHTML = `
      <div style="font-size:12px;display:flex;flex-direction:column;gap:10px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:8px">
          <strong>${esc(t("cpAdminHeading", "Customer Portal Pages (/portal/<slug>)"))}</strong>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <input id="v60-cp-slug" placeholder="${esc(t("cpAdminSlugPh", "Portal slug (e.g. acme)"))}" style="min-width:130px" />
            <select id="v60-cp-cid" style="min-width:130px"><option value="">${esc(t("v75Customer", "Customer"))}: —</option></select>
            <input id="v60-cp-brand" placeholder="${esc(t("cpAdminBrandPh", "Brand / company name"))}" style="flex:1;min-width:140px" />
            <input id="v60-cp-color" type="color" value="#38bdf8" style="width:38px;padding:2px" />
            <input id="v60-cp-pw" type="password" autocomplete="new-password" placeholder="${esc(t("cpAdminPwPh", "Password (min 8 chars; blank keeps existing)"))}" style="min-width:180px;flex:1" />
          </div>
          <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center">
            <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v60-cp-en" checked /> ${esc(t("cpAdminEnabled", "Enabled"))}</label>
            <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v60-cp-tkt" checked /> ${esc(t("cpAdminAllowTickets", "Allow new support tickets"))}</label>
            <button type="button" class="btn xs primary" id="v60-cp-save">${esc(t("cpAdminSaveBtn", "Save Portal"))}</button>
          </div>
          <div id="v60-cp-list"></div>
        </div>
        <strong>${esc(t("v273PortalTitle", "Branded Customer Self-Service Portal"))}</strong>
        <p class="hint" style="margin:0">${esc(t("v273PortalDesc", "Generate customer-scoped portal tokens so clients can view their own managed assets, open/reply to tickets, and inspect invoices via /api/v56/portal/view."))}</p>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <input id="v273-cid" placeholder="${esc(t("v83CustIdEgPh", "Customer ID (e.g. acme)"))}" />
          <input id="v273-lbl" placeholder="${esc(t("v83ContactNamePh", "Contact name (e.g. Jane Doe)"))}" />
          <button type="button" class="btn xs primary" id="v273-gen">${esc(t("v273GenBtn", "Create Portal Token"))}</button>
        </div>
        <div id="v273-out"></div>
        <div id="v273-list"></div>
      </div>`;

    const custSel = box.querySelector("#v60-cp-cid");
    const customers = (await api("/api/v56/rmm-agent/customers", { headers: hdrs() }).catch(() => ({}))).customers || [];
    const custName = (id) => customers.find((c) => c.id === id)?.name || id;
    customers.forEach((c) => custSel.add(new Option(c.name || c.id, c.id)));
    const showPortals = async () => {
      const list = box.querySelector("#v60-cp-list");
      let rows = [];
      try { rows = (await api("/api/v60/portals", { headers: hdrs() })).portals || []; } catch (e) { list.innerHTML = `<div class="hint">${esc(e.message)}</div>`; return; }
      if (!rows.length) {
        list.innerHTML = `<div class="hint">${esc(t("cpAdminEmpty", "No customer portals created yet."))}</div>`;
        return;
      }
      list.innerHTML = rows.map((p) => `
        <div style="padding:6px 0;border-top:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
          <span>
            <span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${esc(p.brand_color || "#38bdf8")};margin-right:5px"></span>
            <strong>${esc(p.brand_name || p.slug)}</strong>
            <code>/portal/${esc(p.slug)}</code> · ${esc(custName(p.customer_id))}
            ${p.enabled ? "" : `<span class="badge" style="font-size:10px">${esc(t("v74DcOff", "OFF"))}</span>`}
            ${p.allow_ticket_submit ? `<span class="badge" style="font-size:10px">${esc(t("cpTickets", "Support Tickets"))}</span>` : ""}
          </span>
          <span style="display:inline-flex;gap:4px">
            <a class="btn xs" href="/portal/${encodeURIComponent(p.slug)}" target="_blank" rel="noopener">${esc(t("cpAdminOpenBtn", "Open"))}</a>
            <button type="button" class="btn xs v60-cp-edit" data-slug="${esc(p.slug)}">${esc(t("cpAdminEditBtn", "Edit"))}</button>
            <button type="button" class="btn xs v60-cp-del" data-slug="${esc(p.slug)}">${esc(t("cpAdminDeleteBtn", "Delete"))}</button>
          </span>
        </div>`).join("");
      list.querySelectorAll(".v60-cp-edit").forEach((b) => b.addEventListener("click", () => {
        const p = rows.find((x) => x.slug === b.dataset.slug);
        if (!p) return;
        box.querySelector("#v60-cp-slug").value = p.slug || "";
        if (p.customer_id && ![...custSel.options].some((o) => o.value === p.customer_id)) custSel.add(new Option(p.customer_id, p.customer_id));
        custSel.value = p.customer_id || "";
        box.querySelector("#v60-cp-brand").value = p.brand_name || "";
        box.querySelector("#v60-cp-color").value = /^#[0-9a-f]{6}$/i.test(p.brand_color || "") ? p.brand_color : "#38bdf8";
        box.querySelector("#v60-cp-pw").value = "";
        box.querySelector("#v60-cp-en").checked = Boolean(p.enabled);
        box.querySelector("#v60-cp-tkt").checked = Boolean(p.allow_ticket_submit);
      }));
      list.querySelectorAll(".v60-cp-del").forEach((b) => b.addEventListener("click", async () => {
        if (!(await window.LanMapUI.confirm(tf("v90DelQ", "Delete {name}?", { name: `/portal/${b.dataset.slug}` }), { danger: true }))) return;
        try {
          await api("/api/v60/portals/delete", { method: "POST", headers: hdrs(), body: JSON.stringify({ slug: b.dataset.slug }) });
          showPortals();
        } catch (e) { toast(e.message, "err"); }
      }));
    };
    showPortals();
    box.querySelector("#v60-cp-save")?.addEventListener("click", async () => {
      try {
        const pw = box.querySelector("#v60-cp-pw").value;
        await api("/api/v60/portals/save", {
          method: "POST",
          headers: hdrs(),
          body: JSON.stringify({
            slug: box.querySelector("#v60-cp-slug").value.trim(),
            customer_id: custSel.value,
            brand_name: box.querySelector("#v60-cp-brand").value.trim(),
            brand_color: box.querySelector("#v60-cp-color").value,
            password: pw || "__KEEP__",
            enabled: Boolean(box.querySelector("#v60-cp-en").checked),
            allow_ticket_submit: Boolean(box.querySelector("#v60-cp-tkt").checked),
          }),
        });
        box.querySelector("#v60-cp-pw").value = "";
        toast(t("v82Saved", "Saved"));
        showPortals();
      } catch (e) { toast(e.message, "err"); }
    });

    const showTokens = async () => {
      const list = box.querySelector("#v273-list");
      let rows = [];
      try { rows = (await api("/api/v56/portal/tokens")).tokens || []; } catch (e) { list.innerHTML = `<div class="hint">${esc(e.message)}</div>`; return; }
      list.innerHTML = rows.map((r) => `<div style="padding:5px 0;border-top:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;gap:8px"><span><strong>${esc(r.customer_id)}</strong> · ${esc(r.label)} · <code>${esc(r.token_hint)}</code></span><button type="button" class="btn xs v273-revoke" data-id="${esc(r.id)}">${esc(t("v63TokRevoke", "Revoke"))}</button></div>`).join("");
      list.querySelectorAll(".v273-revoke").forEach((b) => b.addEventListener("click", async () => {
        try { await api("/api/v56/portal/tokens/revoke", { method: "POST", headers: hdrs(), body: JSON.stringify({ id: b.dataset.id }) }); showTokens(); } catch (e) { toast(e.message, "err"); }
      }));
    };
    showTokens();
    box.querySelector("#v273-gen")?.addEventListener("click", async () => {
      try {
        const res = await api("/api/v56/portal/tokens/create", { method: "POST", headers: hdrs(), body: JSON.stringify({ customer_id: box.querySelector("#v273-cid").value, label: box.querySelector("#v273-lbl").value }) });
        box.querySelector("#v273-out").innerHTML = `<div style="padding:10px;border:1px solid var(--accent,#22d3ee);border-radius:8px;background:var(--panel2);font-family:monospace">${esc(t("v83TokenCopyOnce", "Token (shown once, copy it now)"))}: <strong>${esc(res.token)}</strong></div>`;
        showTokens();
      } catch (e) { toast(e.message, "err"); }
    });
  }

  // ── 27.5 Custom Asset & Customer Fields ────────────────────────────────────
  async function renderFields(box) {
    let data;
    try { data = await api("/api/v56/psa/summary"); } catch (e) { box.innerHTML = `<div class="hint">${esc(e.message)}</div>`; return; }
    const defs = data.custom_field_defs || [];
    box.innerHTML = `
      <div style="font-size:12px">
        <strong>${esc(t("v275FieldsTitle", "Custom Asset & Customer Fields + Script Variables"))}</strong>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">
          <input id="v275-key" placeholder="${esc(t("v83FieldKeyPh", "key (e.g. bitlocker_key)"))}" />
          <input id="v275-lbl" placeholder="${esc(t("v83DisplayLabelPh", "Display label"))}" />
          <select id="v275-scope"><option value="asset">${esc(t("v83ScopeAsset", "Asset"))}</option><option value="customer">${esc(t("v75Customer", "Customer"))}</option></select>
          <select id="v275-type"><option value="text">${esc(t("v83FtText", "Text"))}</option><option value="secret">${esc(t("v85FtSecretHidden", "Secret (hidden in the console)"))}</option><option value="number">${esc(t("v83FtNumber", "Number"))}</option><option value="checkbox">${esc(t("v83FtCheckbox", "Checkbox"))}</option></select>
          <button type="button" class="btn xs primary" id="v275-add">${esc(t("v275AddBtn", "+ Add Field"))}</button>
        </div>
        ${defs.length ? defs.map((d) => `<div style="padding:5px 0;border-top:1px solid var(--border)"><code>{{${esc(d.scope)}.${esc(d.key)}}}</code> — <strong>${esc(d.label)}</strong> <span class="badge" style="font-size:10px">${esc(ftLabel(d.field_type))}</span></div>`).join("") : `<div class="hint">${esc(t("v275Empty", "No custom fields defined yet."))}</div>`}
        ${defs.length ? `
        <div style="margin-top:10px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px">${esc(t("v85FieldValueTitle", "Set a field value"))}</div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <select id="v275-vkey">${defs.map((d) => `<option value="${esc(d.scope)}|${esc(d.key)}" data-secret="${d.field_type === "secret" ? "1" : ""}">${esc(d.scope)}.${esc(d.key)}</option>`).join("")}</select>
            <input id="v275-vtarget" placeholder="${esc(t("v85FieldTargetPh", "Endpoint ID or customer ID"))}" />
            <input id="v275-vval" placeholder="${esc(t("v85FieldValuePh", "Value"))}" />
            <button type="button" class="btn xs primary" id="v275-vsave">${esc(t("v85FieldSaveBtn", "Save value"))}</button>
          </div>
          <div class="hint" style="margin-top:6px;font-size:11px">${esc(t("v85FieldUseHint", "Scripts can use {{asset.key}} and {{customer.key}}: they are filled in for each endpoint when the script is sent."))}</div>
        </div>` : ""}
      </div>`;
    const vkey = box.querySelector("#v275-vkey");
    const syncSecret = () => { const o = vkey && vkey.selectedOptions[0]; const vv = box.querySelector("#v275-vval"); if (vv) vv.type = o && o.dataset.secret ? "password" : "text"; };
    vkey?.addEventListener("change", syncSecret);
    syncSecret();
    box.querySelector("#v275-vsave")?.addEventListener("click", async () => {
      const [scope, key] = String(vkey.value || "").split("|");
      try {
        await api("/api/v56/psa/custom-fields/set", {
          method: "POST", headers: hdrs(),
          body: JSON.stringify({ scope, target_id: (box.querySelector("#v275-vtarget").value || "").trim(), values: { [key]: box.querySelector("#v275-vval").value } }),
        });
        box.querySelector("#v275-vval").value = "";
        toast(t("v85FieldSaved", "Field value saved."));
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelector("#v275-add")?.addEventListener("click", async () => {
      try {
        await api("/api/v56/psa/custom-fields/def", {
          method: "POST", headers: hdrs(),
          body: JSON.stringify({ key: box.querySelector("#v275-key").value, label: box.querySelector("#v275-lbl").value, scope: box.querySelector("#v275-scope").value, field_type: box.querySelector("#v275-type").value }),
        });
        toast(t("v275Saved", "Custom field saved."));
        renderFields(box);
      } catch (e) { toast(e.message, "err"); }
    });
  }

  // ── 27.7 Microsoft 365 / Entra ID & EDR Connectors ─────────────────────────
  async function renderIntegrations(box) {
    let data;
    try { data = await api("/api/v56/integrations/summary"); } catch (e) { box.innerHTML = `<div class="hint">${esc(e.message)}</div>`; return; }
    box.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px;font-size:12px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px">${esc(t("v83M365Title", "Microsoft 365 / Entra ID tenant sync"))}</div><div class="hint" style="margin:0 0 6px;font-size:11px">${esc(t("v83NotActiveYet", "Saved only: nothing uses this setting yet."))}</div>
          <div style="display:flex;flex-direction:column;gap:6px">
            <input id="v277-mcust" placeholder="${esc(t("v272CustIdPh", "Customer ID"))}" />
            <input id="v277-mtid" placeholder="${esc(t("v83EntraTenantPh", "Entra tenant ID (GUID)"))}" />
            <input id="v277-mcid" placeholder="${esc(t("v83AppClientIdPh", "App (client) ID"))}" />
            <input id="v277-msec" type="password" placeholder="${esc(t("v83ClientSecretPh", "Client secret"))}" />
            <button type="button" class="btn xs primary" id="v277-msave">${esc(t("v277SaveM365", "Save M365 Tenant"))}</button>
          </div>
          ${(data.m365_tenants || []).map((x) => `<div style="margin-top:6px;padding-top:6px;border-top:1px solid var(--border)"><strong>${esc(x.customer_id)}</strong> · <code>${esc(x.tenant_id)}</code></div>`).join("")}
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px">${esc(t("v83EdrTitle", "EDR / AV connectors (Defender / Bitdefender / SentinelOne / Huntress)"))}</div><div class="hint" style="margin:0 0 6px;font-size:11px">${esc(t("v83NotActiveYet", "Saved only: nothing uses this setting yet."))}</div>
          <div style="display:flex;flex-direction:column;gap:6px">
            <select id="v277-evend"><option value="defender">Microsoft Defender for Business</option><option value="bitdefender">Bitdefender GravityZone</option><option value="sentinelone">SentinelOne</option><option value="huntress">Huntress</option></select>
            <input id="v277-eurl" placeholder="${esc(t("v83ApiBaseUrlPh", "API base URL"))}" />
            <input id="v277-ekey" type="password" placeholder="${esc(t("v83ApiKeyPh", "API key"))}" />
            <button type="button" class="btn xs primary" id="v277-esave">${esc(t("v277SaveEdr", "Save EDR Connector"))}</button>
          </div>
          ${(data.edr_connectors || []).map((c) => `<div style="margin-top:6px;padding-top:6px;border-top:1px solid var(--border)"><strong>${esc(c.vendor)}</strong> · ${esc(c.enabled ? t("v37TotpOn", "Enabled") : t("v37TotpOff", "Disabled"))}</div>`).join("")}
        </div>
      </div>`;
    box.querySelector("#v277-msave")?.addEventListener("click", async () => {
      try {
        await api("/api/v56/integrations/m365/save", { method: "POST", headers: hdrs(), body: JSON.stringify({ customer_id: box.querySelector("#v277-mcust").value, tenant_id: box.querySelector("#v277-mtid").value, client_id: box.querySelector("#v277-mcid").value, client_secret: box.querySelector("#v277-msec").value || "__KEEP__" }) });
        toast(t("v83M365Saved", "Microsoft 365 tenant saved."));
        renderIntegrations(box);
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelector("#v277-esave")?.addEventListener("click", async () => {
      try {
        await api("/api/v56/integrations/edr/save", { method: "POST", headers: hdrs(), body: JSON.stringify({ vendor: box.querySelector("#v277-evend").value, api_url: box.querySelector("#v277-eurl").value, api_key: box.querySelector("#v277-ekey").value || "__KEEP__" }) });
        toast(t("v83EdrSaved", "EDR connector saved."));
        renderIntegrations(box);
      } catch (e) { toast(e.message, "err"); }
    });
  }

  function mountPhase27Hub(container) {
    if (!container) return;
    if (!modOn(TAB_MODULE[_p27Tab])) _p27Tab = "policies";
    container.innerHTML = `
      <div class="settings-card" style="margin:0;gap:12px">
        <div style="display:flex;gap:6px;flex-wrap:wrap;border-bottom:1px solid var(--border);padding-bottom:8px">
          <button type="button" class="btn xs ${_p27Tab === "policies" ? "primary" : ""}" data-p27="policies">${esc(t("v271TabPol", "Policy Tree"))}</button>
          <button type="button" class="btn xs ${_p27Tab === "psa" ? "primary" : ""}" data-p27="psa">${esc(t("v272TabPsa", "PSA & Invoicing"))}</button>
          <button type="button" class="btn xs ${_p27Tab === "portal" ? "primary" : ""}" data-p27="portal">${esc(t("v273TabPortal", "Customer Portal"))}</button>
          <button type="button" class="btn xs ${_p27Tab === "fields" ? "primary" : ""}" data-p27="fields">${esc(t("v275TabFields", "Custom Fields"))}</button>
          <button type="button" class="btn xs ${_p27Tab === "integrations" ? "primary" : ""}" data-p27="integrations">${esc(t("v277TabInt", "M365 & EDR"))}</button>
          <button type="button" class="btn xs ${_p27Tab === "nocpro" ? "primary" : ""}" data-p27="nocpro">${esc(t("v28TabNocPro", "Rules, Probes & Quick Jobs"))}</button>
        </div>
        <div id="v27-hub-body"></div>
      </div>`;
    container.querySelectorAll("[data-p27]").forEach((b) => b.classList.toggle("hidden", !modOn(TAB_MODULE[b.dataset.p27])));
    container.querySelectorAll("[data-p27]").forEach((b) => b.addEventListener("click", () => { _p27Tab = b.dataset.p27; mountPhase27Hub(container); }));
    const body = container.querySelector("#v27-hub-body");
    if (_p27Tab === "policies") renderPolicies(body);
    else if (_p27Tab === "psa") renderPsa(body);
    else if (_p27Tab === "portal") renderPortal(body);
    else if (_p27Tab === "fields") renderFields(body);
    else if (_p27Tab === "nocpro") window.LanNocNocPro?.renderNocProTab?.(body);
    else renderIntegrations(body);
  }

  const _regHelp = (key, titleKey, titleFallback, bullets) => {
    if (window.LanMapHelp?.registerTopic) window.LanMapHelp.registerTopic(key, titleKey, titleFallback, bullets);
    else (window.__LanMapHelpQueue = window.__LanMapHelpQueue || []).push({ key, titleKey, titleFallback, bullets });
  };
  _regHelp("rmm_policies", "v271TabPol", "Policy Tree", [["v85HelpPol1", "Create parent and child Policy Folders (for example Base → Customer → Servers) so child folders inherit patching, watched services, tray branding, and disk thresholds from their parent."], ["v85HelpPol2", "Use a folder's ID in Auto-Assignment Rules to assign matching endpoints automatically."]]);
  _regHelp("rmm_psa", "v272TabPsa", "PSA & Invoicing", [["v85HelpPsa1", "Track billable/non-billable time entries on tickets, manage per-customer Recurring Contracts, and generate monthly invoices."], ["v85HelpPsa2", "Repeated RMM alerts are deduplicated into a single open ticket with SLA status tracking."]]);
  _regHelp("rmm_portal", "v273TabPortal", "Customer Portal", [["v85HelpPortal1", "Generate a customer-scoped portal token so a client can view only their own managed endpoints and invoices via /api/v56/portal/view."], ["v85HelpPortal2", "Copy the token once when created and revoke it anytime if access is no longer needed."]]);
  _regHelp("rmm_fields", "v275TabFields", "Custom Fields", [["v85HelpFields1", "Define custom Asset or Customer fields (Text, Encrypted secret, Number, Checkbox) to store extra metadata such as rack IDs, warranty dates, or tenant codes."], ["v85HelpFields2", "Custom fields can be referenced as typed runtime variables in RMM scripts."]]);
  _regHelp("rmm_integrations", "v277TabInt", "M365 & EDR", [["v85HelpInt1", "Store Microsoft 365 / Entra ID tenant credentials and EDR connector settings (Defender, Bitdefender, SentinelOne, Huntress)."], ["v85HelpInt2", "Note: these connectors are currently saved-only (not active yet) and secrets are redacted on read."]]);

  window.LanNocMspHub = { mountPhase27Hub };
})();
