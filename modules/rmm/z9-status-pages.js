/* Z9 Control Center — A tab of the window "Enterprise Ops": the customers' status pages, and the webhook that hands tickets to a helpdesk. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, drawCard, press, askDelete } = window.Z9Core;
  const PROVIDERS = [["none", ""], ["zammad", "Zammad"], ["jira", "Jira"], ["freshdesk", "Freshdesk"], ["halopsa", "HaloPSA"], ["servicenow", "ServiceNow"], ["generic", "Webhook"]];

  async function render(box, again, fresh) {
    const { customers, nameIn, customerSelect, faultLine } = window.Z9RmmHubs;
    const [sp, tickets, custs] = await Promise.all([fetchJson("/api/v57/status-pages"), fetchJson("/api/v57/tickets"), customers()]);
    const pages = sp.pages || [], psa = tickets.psa_config || {};
    const del = esc(t("deleteBtn", "Delete"));
    drawCard(box, `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("globe", 14)} ${esc(t("stPagesTitle", "Customer Status Pages"))}</h4>
            ${faultLine(custs)}
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:6px">
              <input id="v57-sp-slug" type="text" placeholder="${esc(t("stPagesSlugPh", "slug (e.g. acme)"))}" />
              <input id="v57-sp-title" type="text" placeholder="${esc(t("ticketTitlePh", "Title"))}" />
              <input id="v57-sp-pw" type="password" autocomplete="new-password" placeholder="${esc(t("stPagesPwPh", "Optional password"))}" />
              ${customerSelect("v57-sp-cust", custs, t("commonMspAllCusts", "All Customers"))}
            </div>
            <div style="display:flex;gap:8px;align-items:center">
              <label style="font-size:11.5px;display:inline-flex;gap:4px;align-items:center"><input type="checkbox" id="v57-sp-mw" checked /> ${esc(t("rmmHelpTabMaint", "Maintenance Windows"))}</label>
              <button type="button" class="btn primary xs" id="v57-sp-save">${esc(t("commonSaveBtn", "Save"))}</button>
            </div>
            <div style="display:flex;flex-direction:column;gap:4px">
              ${pages.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
                <span><b>${esc(p.title || p.slug)}</b> · ${esc(p.customer_id ? nameIn(custs, p.customer_id) : t("commonMspAllCusts", "All Customers"))} · <a href="/status/${encodeURIComponent(p.slug)}" target="_blank" rel="noopener">/status/${esc(p.slug)} ↗</a></span>
                <button type="button" class="btn xs" data-sp-del="${esc(p.slug)}" title="${del}" aria-label="${del}">✕</button>
              </div>`).join("")}
            </div>
          </div>
          <div class="settings-card" style="margin:0;gap:8px">
            <h4 style="margin:0">${ico("link", 14)} ${esc(t("stPagesPsaTitle", "Helpdesk / PSA Webhook"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <label style="font-size:12px;display:inline-flex;gap:4px;align-items:center"><input type="checkbox" id="v57-psa-en" ${psa.enabled ? "checked" : ""} /> ${esc(t("commonPlugEnable", "Enable"))}</label>
              <select id="v57-psa-prov">
                ${PROVIDERS.map(([pr, name]) => `<option value="${pr}" ${(psa.provider || "none") === pr ? "selected" : ""}>${esc(name || t("commonDcMdmNone", "None"))}</option>`).join("")}
              </select>
              <input id="v57-psa-url" type="url" value="${esc(psa.webhook_url || "")}" placeholder="https://helpdesk.example/webhook" style="flex:1;min-width:200px" />
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr auto;gap:6px">
              <input id="v57-psa-tok" type="password" autocomplete="new-password" placeholder="${esc(psa.has_api_token ? "••••••••" : t("helpdeskToken", "API Token"))}" />
              <input id="v57-psa-sec" type="password" autocomplete="new-password" placeholder="${esc(psa.has_inbound_secret ? "••••••••" : t("psaInboundSecret", "Secret for incoming webhooks"))}" />
              <button type="button" class="btn primary xs" id="v57-psa-save">${esc(t("commonSaveBtn", "Save"))}</button>
            </div>
          </div>
    `, fresh);

    const $ = (id) => box.querySelector(`#v57-${id}`);
    // Each half has a Save of its own: what is typed in the other half stays.
    const saved = async (...ids) => {
      ids.forEach((id) => { const el = $(id); if (el.type === "checkbox") el.checked = el.defaultChecked; else if (el.options) el.selectedIndex = 0; else el.value = el.defaultValue; });
      toast(t("commonSaved", "Saved"), "ok");
      await again();
    };
    press($("sp-save"), async () => {
      const slug = $("sp-slug").value.trim();
      if (!slug) { $("sp-slug").focus(); return; }
      await postJson("/api/v57/status-pages/save", { slug, title: $("sp-title").value.trim() || slug, customer_id: $("sp-cust").value, password: $("sp-pw").value, show_maintenance: $("sp-mw").checked });
      await saved("sp-slug", "sp-title", "sp-pw", "sp-cust", "sp-mw");
    });
    box.querySelectorAll("[data-sp-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(pages.find((p) => p.slug === b.dataset.spDel)?.title || b.dataset.spDel))) return;
      await postJson("/api/v57/status-pages/delete", { slug: b.dataset.spDel });
      await again();
    }));
    press($("psa-save"), async () => {
      const body = { enabled: $("psa-en").checked, provider: $("psa-prov").value, webhook_url: $("psa-url").value.trim() };
      if ($("psa-tok").value) body.api_token = $("psa-tok").value;
      if ($("psa-sec").value) body.inbound_secret = $("psa-sec").value;
      await postJson("/api/v57/tickets/psa-config", body);
      await saved("psa-tok", "psa-sec");
    });
  }

  window.Z9OpsWindow.addTab("status_psa", () => t("stPagesTabPsa", "Status Pages & Helpdesk"), render);
})();
