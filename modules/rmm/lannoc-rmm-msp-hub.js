/* Z9 Control Center — Policy folders, a tab of the hub for service providers: settings that endpoints inherit from folder to folder. */
(() => {
  "use strict";

  const { t, esc, toast, rmmHeaders, fetchJson, postJson, drawCard, press, askDelete } = window.LanMapCore;
  const { msp, customers, nameIn, customerSelect, faultLine } = window.LanNocRmmHubs;
  const URL = "/api/v56/policies";

  async function render(box, again, fresh) {
    const [data, custs] = await Promise.all([fetchJson(URL, { headers: rmmHeaders() }), customers()]);
    const folders = data.folders || [];
    // The folder in the form; none: a new one
    if (fresh === true || !folders.some((f) => f.id === box.dataset.editing)) box.dataset.editing = "";
    drawCard(box, `
      <div style="margin-bottom:10px"><strong>${esc(t("v271PolTitle", "Hierarchical Policy Folders & Inheritance Engine"))}</strong>
        <div class="hint" style="margin-top:4px;font-size:11px">${esc(t("v85PolAppliedHint", "Watched and ignored services, the limits for processor, memory and disk, and the tray name apply to the endpoints in a folder. The patch schedule is saved only for now."))}</div></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:10px;font-size:12px">
        <input id="v271-name" type="text" placeholder="${esc(t("v271NamePh", "Policy name (e.g. Acme Servers)"))}" />
        <select id="v271-parent" aria-label="${esc(t("v271RootOpt", "— Root / Base Policy —"))}">
          <option value="">${esc(t("v271RootOpt", "— Root / Base Policy —"))}</option>
          ${folders.map((f) => `<option value="${esc(f.id)}">${esc(f.name)}</option>`).join("")}
        </select>
        ${customerSelect("v271-cust", custs)}
        <input id="v271-svcs" type="text" placeholder="${esc(t("v271SvcsPh", "Watched services (comma-sep)"))}" />
        <input id="v271-disk" type="number" title="${esc(t("v83DiskPctPh", "Disk % (e.g. 90)"))}" placeholder="${esc(t("v83DiskPctPh", "Disk % (e.g. 90)"))}" min="50" max="99" />
        <input id="v271-brand" type="text" placeholder="${esc(t("v271BrandPh", "Tray brand override"))}" />
        <button type="button" class="btn xs primary" id="v271-add">${esc(t("v271AddBtn", "+ Save Policy Folder"))}</button>
        <button type="button" class="btn xs" id="v271-cancel" hidden>${esc(t("cancelBtn", "Cancel"))}</button>
      </div>
      ${faultLine(custs)}
      <div style="display:flex;flex-direction:column;gap:8px">
        ${folders.length ? folders.map((f) => `
          <div style="padding:10px 12px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <div>
                <strong>${esc(f.name)}</strong>
                <span class="badge" style="font-size:10px;margin-left:6px">${Number(f.member_count || 0)} ${esc(t("v271Endpoints", "endpoints"))}</span>
                ${f.customer_id ? `<span class="hint" style="margin-left:6px;font-size:11px">${esc(t("v75Customer", "Customer"))}: ${esc(nameIn(custs, f.customer_id))}</span>` : ""}
                <span class="hint" style="margin-left:6px;font-size:11px">${(f.chain || []).map((c) => esc(c.name)).join(" → ")}</span>
              </div>
              <span style="display:inline-flex;gap:4px">
                <button type="button" class="btn xs v271-edit" data-id="${esc(f.id)}">${esc(t("v74RoleEdit", "Edit"))}</button>
                <button type="button" class="btn xs v271-del" data-id="${esc(f.id)}" aria-label="${esc(t("deleteBtn", "Delete"))}" title="${esc(t("deleteBtn", "Delete"))}">✕</button>
              </span>
            </div>
            <div class="hint" style="margin:4px 0 0;font-size:11px">
              ${esc(t("v83PolEffDisk", "Disk ≥ {n}%", { n: Number(f.effective?.alert_thresholds?.disk_pct || 90) }))} · ${esc(t("v83PolEffCpu", "CPU ≥ {n}%", { n: Number(f.effective?.alert_thresholds?.cpu_pct || 95) }))} ·
              ${esc(t("v83PolWatched", "Watched services"))}: ${esc((f.effective?.watched_services || []).join(", ") || "—")}
              ${f.effective?.tray_brand_name ? ` · ${esc(t("v83PolTray", "Tray name"))}: <strong>${esc(f.effective.tray_brand_name)}</strong>` : ""}
            </div>
          </div>`).join("") : `<div class="hint">${esc(t("v271Empty", "No policy folders yet. Create a Base Policy and inherit child policies per Customer or role."))}</div>`}
      </div>`, fresh);
    const $ = (id) => box.querySelector(`#v271-${id}`);
    const byId = (id) => folders.find((f) => f.id === id);
    const showForm = () => {
      $("cancel").hidden = !box.dataset.editing;
      [...$("parent").options].forEach((o) => { o.disabled = Boolean(o.value) && o.value === box.dataset.editing; });  // not below itself
    };
    const edit = (f) => {
      const own = f?.overrides || {}, cust = $("cust");
      box.dataset.editing = f?.id || "";
      $("name").value = f?.name || "";
      $("parent").value = f?.parent_id || "";
      if (f?.customer_id && ![...cust.options].some((o) => o.value === f.customer_id)) cust.add(new Option(f.customer_id, f.customer_id));
      cust.value = f?.customer_id || "";
      $("svcs").value = (own.watched_services || []).join(", ");
      $("disk").value = own.alert_thresholds?.disk_pct ?? "";
      $("brand").value = own.tray_brand_name || "";
      showForm();
      if (f) $("name").focus();
    };
    showForm();
    $("cancel").addEventListener("click", () => edit(null));
    box.querySelectorAll(".v271-edit").forEach((b) => b.addEventListener("click", () => edit(byId(b.dataset.id))));
    press($("add"), async () => {
      const old = byId(box.dataset.editing);
      const { watched_services, alert_thresholds, tray_brand_name, ...overrides } = old?.overrides || {};  // what the form does not show stays
      const svcs = $("svcs").value.split(",").map((x) => x.trim()).filter(Boolean), brand = $("brand").value.trim();
      const { disk_pct, ...limits } = alert_thresholds || {};
      if ($("disk").value) limits.disk_pct = Number($("disk").value);
      if (svcs.length) overrides.watched_services = svcs;
      if (Object.keys(limits).length) overrides.alert_thresholds = limits;
      if (brand) overrides.tray_brand_name = brand;
      await postJson(`${URL}/save`, { ...(old ? { id: old.id, description: old.description } : {}), name: $("name").value, parent_id: $("parent").value, customer_id: $("cust").value, overrides });
      toast(t("v271SavedToast", "Policy folder saved."), "ok");
      await again(true);
    });
    box.querySelectorAll(".v271-del").forEach((b) => press(b, async () => {
      if (!(await askDelete(byId(b.dataset.id)?.name || ""))) return;
      await postJson(`${URL}/delete`, { id: b.dataset.id });
      if (box.dataset.editing === b.dataset.id) edit(null);
      await again();
    }));
  }

  msp.addTab("policies", () => t("v271TabPol", "Policy Tree"), render);
  window.LanMapHelp.registerTopic("rmm_policies", "v271TabPol", "Policy Tree", [
    ["v85HelpPol1", "Create parent and child Policy Folders (for example Base → Customer → Servers) so child folders inherit patching, watched services, tray branding, and disk thresholds from their parent."],
    ["v85HelpPol2", "Use a folder's ID in Auto-Assignment Rules to assign matching endpoints automatically."],
  ]);
})();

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

/* Z9 Control Center — Customer portals, a tab of the hub for service providers: the pages of customers, and tokens for reading their data. */
(() => {
  "use strict";

  const { t, esc, toast, postJson, drawCard, press, askDelete } = window.LanMapCore;
  const { msp, lookup, customers, nameIn, customerSelect, faultLine, reset } = window.LanNocRmmHubs;

  async function render(box, again, fresh) {
    const [custs, portals, tokens] = await Promise.all([customers(), lookup("/api/v60/portals", "portals"), lookup("/api/v56/portal/tokens", "tokens")]);
    // The portal in the form; none: a new one
    if (fresh === true || !portals.rows.some((p) => p.slug === box.dataset.editing)) box.dataset.editing = "";
    const field = (key, english) => `placeholder="${esc(t(key, english))}" aria-label="${esc(t(key, english))}"`;
    drawCard(box, `
      ${faultLine(custs)}
      <div style="font-size:12px;display:flex;flex-direction:column;gap:10px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:8px">
          <strong>${esc(t("cpAdminHeading", "Customer Portal Pages (/portal/<slug>)"))}</strong>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <input id="v60-cp-slug" ${field("cpAdminSlugPh", "Portal slug (e.g. acme)")} style="min-width:130px" />
            ${customerSelect("v60-cp-cid", custs)}
            <input id="v60-cp-brand" ${field("cpAdminBrandPh", "Brand / company name")} style="flex:1;min-width:140px" />
            <input id="v60-cp-color" type="color" value="#38bdf8" aria-label="${esc(t("cpColor", "Color"))}" style="width:38px;padding:2px" />
            <input id="v60-cp-pw" type="password" autocomplete="new-password" ${field("cpAdminPwPh", "Password (min 8 chars; blank keeps existing)")} style="min-width:180px;flex:1" />
          </div>
          <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center">
            <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v60-cp-en" checked /> ${esc(t("cpAdminEnabled", "Enabled"))}</label>
            <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v60-cp-tkt" checked /> ${esc(t("cpAdminAllowTickets", "Allow new support tickets"))}</label>
            <button type="button" class="btn xs primary" id="v60-cp-save">${esc(t("cpAdminSaveBtn", "Save Portal"))}</button>
            <button type="button" class="btn xs" id="v60-cp-cancel" hidden>${esc(t("cancelBtn", "Cancel"))}</button>
          </div>
          <div id="v60-cp-list">${faultLine(portals)}${portals.rows.map((p) => `
        <div style="padding:6px 0;border-top:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
          <span>
            <span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${esc(p.brand_color || "#38bdf8")};margin-right:5px"></span>
            <strong>${esc(p.brand_name || p.slug)}</strong>
            <code>/portal/${esc(p.slug)}</code> · ${esc(nameIn(custs, p.customer_id))}
            ${p.enabled ? "" : `<span class="badge" style="font-size:10px">${esc(t("v74DcOff", "OFF"))}</span>`}
            ${p.allow_ticket_submit ? `<span class="badge" style="font-size:10px">${esc(t("cpTickets", "Support Tickets"))}</span>` : ""}
          </span>
          <span style="display:inline-flex;gap:4px">
            <a class="btn xs" href="/portal/${encodeURIComponent(p.slug)}" target="_blank" rel="noopener">${esc(t("cpAdminOpenBtn", "Open"))}</a>
            <button type="button" class="btn xs v60-cp-edit" data-slug="${esc(p.slug)}">${esc(t("cpAdminEditBtn", "Edit"))}</button>
            <button type="button" class="btn xs v60-cp-del" data-slug="${esc(p.slug)}">${esc(t("cpAdminDeleteBtn", "Delete"))}</button>
          </span>
        </div>`).join("") || (portals.fault ? "" : `<div class="hint">${esc(t("cpAdminEmpty", "No customer portals created yet."))}</div>`)}</div>
        </div>
        <strong>${esc(t("v273PortalTitle", "Branded Customer Self-Service Portal"))}</strong>
        <p class="hint" style="margin:0">${esc(t("v273PortalDesc", "Generate customer-scoped portal tokens so clients can view their own managed assets, open/reply to tickets, and inspect invoices via /api/v56/portal/view."))}</p>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          ${customerSelect("v273-cid", custs)}
          <input id="v273-lbl" ${field("v83ContactNamePh", "Contact name (e.g. Jane Doe)")} />
          <button type="button" class="btn xs primary" id="v273-gen">${esc(t("v273GenBtn", "Create Portal Token"))}</button>
        </div>
        <div id="v273-out"></div>
        <div id="v273-list">${faultLine(tokens)}${tokens.rows.map((r) => `<div style="padding:5px 0;border-top:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;gap:8px"><span><strong>${esc(nameIn(custs, r.customer_id))}</strong> · ${esc(r.label)} · <code>${esc(r.token_hint)}</code></span><button type="button" class="btn xs v273-revoke" data-id="${esc(r.id)}">${esc(t("v63TokRevoke", "Revoke"))}</button></div>`).join("") || (tokens.fault ? "" : `<div class="hint">${esc(t("portalNoTokens", "No tokens yet."))}</div>`)}</div>
      </div>`, fresh);
    const $ = (id) => box.querySelector(`#v60-cp-${id}`);
    const FORM = ["slug", "cid", "brand", "color", "pw", "en", "tkt"].map((x) => `v60-cp-${x}`);
    const clear = () => { reset(box, ...FORM); box.dataset.editing = ""; showForm(); };
    const showForm = () => {
      $("cancel").hidden = !box.dataset.editing;
      $("slug").readOnly = Boolean(box.dataset.editing);  // another address would make another portal
    };
    showForm();
    $("cancel").addEventListener("click", clear);
    box.querySelectorAll(".v60-cp-edit").forEach((b) => b.addEventListener("click", () => {
      const p = portals.rows.find((x) => x.slug === b.dataset.slug), cust = $("cid");
      if (p.customer_id && ![...cust.options].some((o) => o.value === p.customer_id)) cust.add(new Option(p.customer_id, p.customer_id));
      box.dataset.editing = p.slug;
      $("slug").value = p.slug;
      cust.value = p.customer_id || "";
      $("brand").value = p.brand_name || "";
      $("color").value = /^#[0-9a-f]{6}$/i.test(p.brand_color || "") ? p.brand_color : "#38bdf8";
      $("pw").value = "";
      $("en").checked = Boolean(p.enabled);
      $("tkt").checked = Boolean(p.allow_ticket_submit);
      showForm();
      $("brand").focus();
    }));
    press($("save"), async () => {
      await postJson("/api/v60/portals/save", {
        slug: $("slug").value.trim(),
        customer_id: $("cid").value,
        brand_name: $("brand").value.trim(),
        brand_color: $("color").value,
        password: $("pw").value || "__KEEP__",
        enabled: $("en").checked,
        allow_ticket_submit: $("tkt").checked,
      });
      toast(t("v82Saved", "Saved"), "ok");
      clear();
      await again();
    });
    box.querySelectorAll(".v60-cp-del").forEach((b) => press(b, async () => {
      if (!(await askDelete(`/portal/${b.dataset.slug}`))) return;
      await postJson("/api/v60/portals/delete", { slug: b.dataset.slug });
      if (box.dataset.editing === b.dataset.slug) clear();
      await again();
    }));
    press(box.querySelector("#v273-gen"), async () => {
      const res = await postJson("/api/v56/portal/tokens/create", { customer_id: box.querySelector("#v273-cid").value, label: box.querySelector("#v273-lbl").value });
      reset(box, "v273-cid", "v273-lbl");
      await again();
      box.querySelector("#v273-out").innerHTML = `<div style="padding:10px;border:1px solid var(--accent,#22d3ee);border-radius:8px;background:var(--panel2);font-family:monospace">${esc(t("v83TokenCopyOnce", "Token (shown once, copy it now)"))}: <strong>${esc(res.token)}</strong></div>`;
    });
    box.querySelectorAll(".v273-revoke").forEach((b) => press(b, async () => {
      const r = tokens.rows.find((x) => x.id === b.dataset.id);
      if (!(await window.LanMapUI.confirm(`${nameIn(custs, r.customer_id)} · ${r.label} · ${r.token_hint}`, { title: b.textContent, confirmText: b.textContent, danger: true }))) return;
      await postJson("/api/v56/portal/tokens/revoke", { id: r.id });
      await again();
    }));
  }

  msp.addTab("portal", () => t("v273TabPortal", "Customer Portal"), render, "portal");
  window.LanMapHelp.registerTopic("rmm_portal", "v273TabPortal", "Customer Portal", [
    ["v85HelpPortal1", "Generate a customer-scoped portal token so a client can view only their own managed endpoints and invoices via /api/v56/portal/view."],
    ["v85HelpPortal2", "Copy the token once when created and revoke it anytime if access is no longer needed."],
  ]);
})();

/* Z9 Control Center — Own fields of endpoints and customers, a tab of the hub for service providers. Scripts can use their values. */
(() => {
  "use strict";

  const { t, esc, trMsg, toast, rmmHeaders, fetchJson, postJson, drawCard, press } = window.LanMapCore;
  const { msp, lookup, customers, faultLine, reset } = window.LanNocRmmHubs;

  const ftLabel = (s) => ({ text: t("v83FtText", "Text"), secret: t("v85FtSecretHidden", "Secret (hidden in the console)"), number: t("v83FtNumber", "Number"), checkbox: t("v83FtCheckbox", "Checkbox") }[s] || s);

  async function render(box, again, fresh) {
    const [data, custs, agents] = await Promise.all([fetchJson("/api/v56/psa/summary", { headers: rmmHeaders() }), customers(), lookup("/api/v56/rmm-agent/list", "agents")]);
    const defs = data.custom_field_defs || [];
    const field = (key, english) => `placeholder="${esc(t(key, english))}" aria-label="${esc(t(key, english))}"`;
    drawCard(box, `
      <div style="font-size:12px">
        <strong>${esc(t("v275FieldsTitle", "Custom Asset & Customer Fields + Script Variables"))}</strong>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">
          <input id="v275-key" ${field("v83FieldKeyPh", "key (e.g. bitlocker_key)")} />
          <input id="v275-lbl" ${field("v83DisplayLabelPh", "Display label")} />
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
            <select id="v275-vtarget" aria-label="${esc(t("v41CfgTarget", "Target"))}"></select>
            <input id="v275-vval" autocomplete="new-password" ${field("v85FieldValuePh", "Value")} />
            <button type="button" class="btn xs primary" id="v275-vsave">${esc(t("v85FieldSaveBtn", "Save value"))}</button>
          </div>
          <div id="v275-vsay" class="hint" role="status" style="margin-top:6px;font-size:11px"></div>
          ${faultLine(custs, agents)}
          <div class="hint" style="margin-top:6px;font-size:11px">${esc(t("v85FieldUseHint", "Scripts can use {{asset.key}} and {{customer.key}}: they are filled in for each endpoint when the script is sent."))}</div>
        </div>` : ""}
      </div>`, fresh);
    const $ = (id) => box.querySelector(`#v275-${id}`);
    press($("add"), async () => {
      await postJson("/api/v56/psa/custom-fields/def", { key: $("key").value, label: $("lbl").value, scope: $("scope").value, field_type: $("type").value });
      toast(t("v275Saved", "Custom field saved."), "ok");
      reset(box, "v275-key", "v275-lbl", "v275-scope", "v275-type");
      await again();
    });
    if (!defs.length) return;

    const picked = () => { const [scope, key] = $("vkey").value.split("|"); return { scope, key, secret: Boolean($("vkey").selectedOptions[0].dataset.secret) }; };
    // The endpoints or the customers, whichever the field belongs to
    const showTargets = () => {
      const { scope } = picked(), chosen = box.dataset.target || "";
      const rows = scope === "customer" ? custs.rows.map((c) => [c.id, c.name]) : agents.rows.filter((a) => !a.revoked).map((a) => [a.agent_id, a.hostname]);
      $("vtarget").innerHTML = `<option value="">${esc(scope === "customer" ? t("v75Customer", "Customer") : t("v74RmmColEndpoint", "Endpoint"))}: —</option>${rows.map(([id, name]) => `<option value="${esc(id)}">${esc(name || id)}</option>`).join("")}`;
      if (rows.some(([id]) => id === chosen)) $("vtarget").value = chosen;
    };
    // The value that is saved now. A secret one is only named, never shown.
    const showValue = async () => {
      const { scope, key, secret } = picked(), target = $("vtarget").value, val = $("vval"), line = $("vsay");
      box.dataset.target = target;
      val.type = secret ? "password" : "text";
      val.value = "";
      line.textContent = "";
      $("vsave").disabled = !target;
      if (!target) return;
      try {
        const saved = (await fetchJson(`/api/v56/psa/custom-fields?scope=${scope}&target_id=${encodeURIComponent(target)}`, { headers: rmmHeaders() })).values?.[key];
        if (!val.isConnected || $("vtarget").value !== target || picked().key !== key || val.value) return;
        if (secret) line.textContent = saved ? t("fieldSecretSet", "A secret value is saved.") : "";
        else val.value = saved ?? "";
      } catch (e) { line.textContent = `⚠️ ${trMsg(e.message)}`; }
    };
    $("vkey").addEventListener("change", () => { showTargets(); showValue(); });
    $("vtarget").addEventListener("change", showValue);
    const typed = fresh === true ? "" : $("vval").value;
    showTargets();
    if (typed) { $("vval").type = picked().secret ? "password" : "text"; } else showValue();
    press($("vsave"), async () => {
      const { scope, key } = picked();
      await postJson("/api/v56/psa/custom-fields/set", { scope, target_id: $("vtarget").value, values: { [key]: $("vval").value } });
      toast(t("v85FieldSaved", "Field value saved."), "ok");
      await showValue();
    });
  }

  msp.addTab("fields", () => t("v275TabFields", "Custom Fields"), render);
  window.LanMapHelp.registerTopic("rmm_fields", "v275TabFields", "Custom Fields", [
    ["v85HelpFields1", "Define custom Asset or Customer fields (Text, Encrypted secret, Number, Checkbox) to store extra metadata such as rack IDs, warranty dates, or tenant codes."],
    ["v85HelpFields2", "Custom fields can be referenced as typed runtime variables in RMM scripts."],
  ]);
})();

/* Z9 Control Center — Microsoft 365 tenants and antivirus consoles, a tab of the hub for service providers. Nothing uses them yet. */
(() => {
  "use strict";

  const { t, esc, toast, rmmHeaders, fetchJson, postJson, drawCard, press } = window.LanMapCore;
  const { msp, customers, nameIn, customerSelect, faultLine, reset } = window.LanNocRmmHubs;
  const VENDORS = { defender: "Microsoft Defender for Business", bitdefender: "Bitdefender GravityZone", sentinelone: "SentinelOne", huntress: "Huntress" };

  async function render(box, again, fresh) {
    const [data, custs] = await Promise.all([fetchJson("/api/v56/integrations/summary", { headers: rmmHeaders() }), customers()]);
    const field = (key, english) => `placeholder="${esc(t(key, english))}" aria-label="${esc(t(key, english))}"`;
    drawCard(box, `
      ${faultLine(custs)}
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px;font-size:12px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px">${esc(t("v83M365Title", "Microsoft 365 / Entra ID tenant sync"))}</div><div class="hint" style="margin:0 0 6px;font-size:11px">${esc(t("v83NotActiveYet", "Saved only: nothing uses this setting yet."))}</div>
          <div style="display:flex;flex-direction:column;gap:6px">
            ${customerSelect("v277-mcust", custs)}
            <input id="v277-mtid" ${field("v83EntraTenantPh", "Entra tenant ID (GUID)")} />
            <input id="v277-mcid" ${field("v83AppClientIdPh", "App (client) ID")} />
            <input id="v277-msec" type="password" autocomplete="new-password" ${field("v83ClientSecretPh", "Client secret")} />
            <button type="button" class="btn xs primary" id="v277-msave">${esc(t("v277SaveM365", "Save M365 Tenant"))}</button>
          </div>
          ${(data.m365_tenants || []).map((x) => `<div style="margin-top:6px;padding-top:6px;border-top:1px solid var(--border)"><strong>${esc(nameIn(custs, x.customer_id))}</strong> · <code>${esc(x.tenant_id)}</code></div>`).join("")}
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px">${esc(t("v83EdrTitle", "EDR / AV connectors (Defender / Bitdefender / SentinelOne / Huntress)"))}</div><div class="hint" style="margin:0 0 6px;font-size:11px">${esc(t("v83NotActiveYet", "Saved only: nothing uses this setting yet."))}</div>
          <div style="display:flex;flex-direction:column;gap:6px">
            <select id="v277-evend" aria-label="EDR">${Object.entries(VENDORS).map(([id, name]) => `<option value="${id}">${name}</option>`).join("")}</select>
            <input id="v277-eurl" ${field("v83ApiBaseUrlPh", "API base URL")} />
            <input id="v277-ekey" type="password" autocomplete="new-password" ${field("v83ApiKeyPh", "API key")} />
            <button type="button" class="btn xs primary" id="v277-esave">${esc(t("v277SaveEdr", "Save EDR Connector"))}</button>
          </div>
          ${(data.edr_connectors || []).map((c) => `<div style="margin-top:6px;padding-top:6px;border-top:1px solid var(--border)"><strong>${esc(VENDORS[c.vendor] || c.vendor)}</strong> · ${esc(c.enabled ? t("v37TotpOn", "Enabled") : t("v37TotpOff", "Disabled"))}</div>`).join("")}
        </div>
      </div>`, fresh);
    const val = (id) => box.querySelector(`#v277-${id}`).value;
    press(box.querySelector("#v277-msave"), async () => {
      await postJson("/api/v56/integrations/m365/save", { customer_id: val("mcust"), tenant_id: val("mtid"), client_id: val("mcid"), client_secret: val("msec") || "__KEEP__" });
      toast(t("v83M365Saved", "Microsoft 365 tenant saved."), "ok");
      reset(box, "v277-mcust", "v277-mtid", "v277-mcid", "v277-msec");
      await again();
    });
    press(box.querySelector("#v277-esave"), async () => {
      await postJson("/api/v56/integrations/edr/save", { vendor: val("evend"), api_url: val("eurl"), api_key: val("ekey") || "__KEEP__" });
      toast(t("v83EdrSaved", "EDR connector saved."), "ok");
      reset(box, "v277-evend", "v277-eurl", "v277-ekey");
      await again();
    });
  }

  msp.addTab("integrations", () => t("v277TabInt", "M365 & EDR"), render, "integrations");
  window.LanMapHelp.registerTopic("rmm_integrations", "v277TabInt", "M365 & EDR", [
    ["v85HelpInt1", "Store Microsoft 365 / Entra ID tenant credentials and EDR connector settings (Defender, Bitdefender, SentinelOne, Huntress)."],
    ["v85HelpInt2", "Note: these connectors are currently saved-only (not active yet) and secrets are redacted on read."],
  ]);
})();
