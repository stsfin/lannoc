/* Z9 Control Center — Microsoft 365 tenants and antivirus consoles, a tab of the hub for service providers. Nothing uses them yet. */
(() => {
  "use strict";

  const { t, esc, toast, rmmHeaders, fetchJson, postJson, drawCard, press } = window.Z9Core;
  const { msp, customers, nameIn, customerSelect, faultLine, reset } = window.Z9RmmHubs;
  const VENDORS = { defender: "Microsoft Defender for Business", bitdefender: "Bitdefender GravityZone", sentinelone: "SentinelOne", huntress: "Huntress" };

  async function render(box, again, fresh) {
    const [data, custs] = await Promise.all([fetchJson("/api/v56/integrations/summary", { headers: rmmHeaders() }), customers()]);
    const field = (key, english) => `placeholder="${esc(t(key, english))}" aria-label="${esc(t(key, english))}"`;
    drawCard(box, `
      ${faultLine(custs)}
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px;font-size:12px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px">${esc(t("m365Title", "Microsoft 365 / Entra ID tenant sync"))}</div><div class="hint" style="margin:0 0 6px;font-size:11px">${esc(t("m365NotActiveYet", "Saved only: nothing uses this setting yet."))}</div>
          <div style="display:flex;flex-direction:column;gap:6px">
            ${customerSelect("v277-mcust", custs)}
            <input id="v277-mtid" ${field("m365EntraTenantPh", "Entra tenant ID (GUID)")} />
            <input id="v277-mcid" ${field("m365AppClientIdPh", "App (client) ID")} />
            <input id="v277-msec" type="password" autocomplete="new-password" ${field("m365ClientSecretPh", "Client secret")} />
            <button type="button" class="btn xs primary" id="v277-msave">${esc(t("m365SaveM365", "Save M365 Tenant"))}</button>
          </div>
          ${(data.m365_tenants || []).map((x) => `<div style="margin-top:6px;padding-top:6px;border-top:1px solid var(--border)"><strong>${esc(nameIn(custs, x.customer_id))}</strong> · <code>${esc(x.tenant_id)}</code></div>`).join("")}
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="font-weight:700;margin-bottom:6px">${esc(t("m365EdrTitle", "EDR / AV connectors (Defender / Bitdefender / SentinelOne / Huntress)"))}</div><div class="hint" style="margin:0 0 6px;font-size:11px">${esc(t("m365NotActiveYet", "Saved only: nothing uses this setting yet."))}</div>
          <div style="display:flex;flex-direction:column;gap:6px">
            <select id="v277-evend" aria-label="EDR">${Object.entries(VENDORS).map(([id, name]) => `<option value="${id}">${name}</option>`).join("")}</select>
            <input id="v277-eurl" ${field("m365ApiBaseUrlPh", "API base URL")} />
            <input id="v277-ekey" type="password" autocomplete="new-password" ${field("m365ApiKeyPh", "API key")} />
            <button type="button" class="btn xs primary" id="v277-esave">${esc(t("m365SaveEdr", "Save EDR Connector"))}</button>
          </div>
          ${(data.edr_connectors || []).map((c) => `<div style="margin-top:6px;padding-top:6px;border-top:1px solid var(--border)"><strong>${esc(VENDORS[c.vendor] || c.vendor)}</strong> · ${esc(c.enabled ? t("commonTotpOn", "Enabled") : t("commonTotpOff", "Disabled"))}</div>`).join("")}
        </div>
      </div>`, fresh);
    const val = (id) => box.querySelector(`#v277-${id}`).value;
    press(box.querySelector("#v277-msave"), async () => {
      await postJson("/api/v56/integrations/m365/save", { customer_id: val("mcust"), tenant_id: val("mtid"), client_id: val("mcid"), client_secret: val("msec") || "__KEEP__" });
      toast(t("m365Saved", "Microsoft 365 tenant saved."), "ok");
      reset(box, "v277-mcust", "v277-mtid", "v277-mcid", "v277-msec");
      await again();
    });
    press(box.querySelector("#v277-esave"), async () => {
      await postJson("/api/v56/integrations/edr/save", { vendor: val("evend"), api_url: val("eurl"), api_key: val("ekey") || "__KEEP__" });
      toast(t("m365EdrSaved", "EDR connector saved."), "ok");
      reset(box, "v277-evend", "v277-eurl", "v277-ekey");
      await again();
    });
  }

  msp.addTab("integrations", () => t("rmmHelpTabInt", "M365 & EDR"), render, "integrations");
})();
