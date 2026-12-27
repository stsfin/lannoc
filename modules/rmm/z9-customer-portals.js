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
