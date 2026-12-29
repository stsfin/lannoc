/* Z9 Control Center — Microsoft 365 tenants and antivirus services of the customers, a tab of the hub for service providers: their settings, and what was read. */
(() => {
  "use strict";

  const { t, esc, toast, rmmHeaders, fetchJson, postJson, drawCard, press, serverText, safeHttpUrl } = window.Z9Core;
  const { msp, customers, nameIn, customerSelect, faultLine, reset } = window.Z9RmmHubs;
  const VENDORS = {
    sentinelone: { name: "SentinelOne", url: "https://example.sentinelone.net" },
    huntress: { name: "Huntress", url: "https://api.huntress.io" },
    bitdefender: { name: "Bitdefender GravityZone", url: "https://cloud.gravityzone.bitdefender.com/api" },
  };
  const PARTS = { users: () => t("m365Users", "Users: {n}", { n: "–" }), two_factor: () => t("m365NoMfa", "Can't use two-factor sign-in: {n}, administrators among them: {a}", { n: "–", a: "–" }), licences: () => t("m365Licences", "Licences"), alerts: () => t("m365Alerts", "Open alerts: {n}", { n: "–" }) };

  const fault = (e) => `<div style="color:var(--danger)">${esc(serverText(e.error_key, e.error, e.error_params))}</div>`;

  function alertList(rows) {
    return `<div><strong>${esc(t("m365Alerts", "Open alerts: {n}", { n: rows.length }))}</strong></div>
      ${rows.length ? `<div style="max-height:200px;overflow:auto">${rows.map((a) => {
        const link = safeHttpUrl(a.url), title = esc(a.title);
        return `<div style="padding:3px 0;border-top:1px solid var(--border)"><span class="badge">${esc(a.severity)}</span> ${link ? `<a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${title}</a>` : title}
          <span class="hint">${esc([a.device, a.at && new Date(a.at).toLocaleString()].filter(Boolean).join(" · "))}</span></div>`;
      }).join("")}</div>` : ""}`;
  }

  // One saved service with its last reading.
  function entry(key, name, detail, r) {
    const buttons = `<span style="display:inline-flex;gap:6px"><button type="button" class="btn xs" data-read="${esc(key)}">${esc(t("mdmSyncNow", "Sync Now"))}</button><button type="button" class="btn xs" data-remove="${esc(key)}" data-name="${esc(name)}">${esc(t("m365Remove", "Remove"))}</button></span>`;
    const mfa = r?.two_factor;
    return `<div style="margin-top:8px;padding-top:8px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:4px">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap"><span><strong>${esc(name)}</strong> <code style="overflow-wrap:anywhere">${esc(detail)}</code></span>${buttons}</div>
      ${r?.error ? fault(r.error) : ""}
      ${r?.read_at ? `<div class="hint">${esc(t("m365ReadAt", "Last read: {time}", { time: new Date(r.read_at).toLocaleString() }))}</div>` : ""}
      ${r?.users !== undefined ? `<div>${esc(t("m365Users", "Users: {n}", { n: r.users }))}</div>` : ""}
      ${mfa ? `<div>${esc(t("m365NoMfa", "Can't use two-factor sign-in: {n}, administrators among them: {a}", { n: mfa.without, a: mfa.admins_without }))}</div>` : ""}
      ${r?.licences?.length ? `<div><strong>${esc(t("m365Licences", "Licences"))}</strong>: ${r.licences.map((l) => `${esc(l.name)} ${esc(l.used)}/${esc(l.bought)}`).join(", ")}</div>` : ""}
      ${r?.alerts ? alertList(r.alerts) : ""}
      ${Object.entries(r?.refused || {}).map(([part, e]) => `<div>${esc(PARTS[part]?.() || part)}</div>${fault(e)}`).join("")}</div>`;
  }

  async function render(box, again, fresh) {
    const [data, custs] = await Promise.all([fetchJson("/api/v56/integrations/summary", { headers: rmmHeaders() }), customers()]);
    const field = (key, english) => `placeholder="${esc(t(key, english))}" aria-label="${esc(t(key, english))}"`;
    const card = (title, hint, body) => `<div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);min-width:0">
          <div style="font-weight:700;margin-bottom:6px">${esc(title)}</div><div class="hint" style="margin:0 0 6px;font-size:11px">${esc(hint)}</div>${body}</div>`;
    drawCard(box, `
      ${faultLine(custs)}
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px;font-size:12px">
        ${card(t("m365Title", "Microsoft 365 / Entra ID tenant sync"), t("m365Help", "Z9 reads the users, two-factor sign-in, licences and open security alerts of the tenant every hour. It changes nothing there."), `
          <div style="display:flex;flex-direction:column;gap:6px">
            ${customerSelect("v277-mcust", custs)}
            <input id="v277-mtid" ${field("m365EntraTenantPh", "Entra tenant ID (GUID)")} />
            <input id="v277-mcid" ${field("m365AppClientIdPh", "App (client) ID")} />
            <input id="v277-msec" type="password" autocomplete="new-password" ${field("m365ClientSecretPh", "Client secret")} />
            <button type="button" class="btn xs primary" id="v277-msave">${esc(t("m365SaveM365", "Save M365 Tenant"))}</button>
          </div>
          ${(data.m365_tenants || []).map((x) => entry(`m365:${x.customer_id}`, nameIn(custs, x.customer_id), x.tenant_id, x.reading)).join("")}`)}
        ${card(t("m365EdrTitle", "EDR / AV connectors (Bitdefender / SentinelOne / Huntress)"), t("m365EdrHelp", "Z9 reads the open incidents every hour. New ones with the severity high or critical send an alert. Those of Microsoft Defender come with the Microsoft 365 tenant."), `
          <div style="display:flex;flex-direction:column;gap:6px">
            <select id="v277-evend" aria-label="EDR">${Object.entries(VENDORS).map(([id, v]) => `<option value="${id}">${esc(v.name)}</option>`).join("")}</select>
            <input id="v277-eurl" ${field("m365ApiBaseUrlPh", "API base URL")} />
            <input id="v277-ekey" type="password" autocomplete="new-password" ${field("m365ApiKeyPh", "API key")} />
            <button type="button" class="btn xs primary" id="v277-esave">${esc(t("m365SaveEdr", "Save EDR Connector"))}</button>
          </div>
          ${(data.edr_connectors || []).map((c) => entry(`edr:${c.vendor}`, VENDORS[c.vendor]?.name || c.vendor, c.api_url, c.reading)).join("")}`)}
      </div>`, fresh);
    const val = (id) => box.querySelector(`#v277-${id}`).value;
    const vendor = box.querySelector("#v277-evend"), url = box.querySelector("#v277-eurl");
    const showUrl = () => { url.placeholder = VENDORS[vendor.value].url; };
    vendor.addEventListener("change", showUrl);
    showUrl();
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
    box.querySelectorAll("[data-read]").forEach((b) => press(b, async () => {
      await postJson("/api/v56/integrations/read", { key: b.dataset.read });
      await again();
    }));
    box.querySelectorAll("[data-remove]").forEach((b) => press(b, async () => {
      if (!(await window.Z9UI.confirm(t("m365RemoveAsk", "Remove {name} and what was read from it?", { name: b.dataset.name }), { danger: true }))) return;
      const [kind, id] = b.dataset.remove.split(/:(.*)/);
      await postJson(`/api/v56/integrations/${kind}/save`, kind === "m365" ? { customer_id: id, remove: true } : { vendor: id, remove: true });
      await again();
    }));
  }

  msp.addTab("integrations", () => t("rmmHelpTabInt", "M365 & EDR"), render, "integrations");
})();
