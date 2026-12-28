/* Z9 Control Center — The settings card for hardware warranties: the vendors' API keys, a look-up by serial number and the saved list. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press, askDelete } = window.Z9Core;

  async function mountWarrantyCard(fresh) {
    const card = newSettingsCard("settings-v60-warranty-card", "rmm");
    if (!card) return;
    const title = `${ico("shield", 15)} ${esc(t("warrantyTitle", "Hardware Warranty & Serial Lookup (Dell / HP / Lenovo)"))}`;
    const d = await loadOrSay(card, title, "/api/v60/warranties", mountWarrantyCard, rmmHeaders());
    if (!d) return;
    const ac = d.api_config || {};
    drawCard(card, `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${title}</h2>
          <span class="badge">${d.count || 0}</span>
        </div>
        <p class="hint" style="margin:0">${esc(t("warrantyDesc", "Enter a device serial number / service tag to look up Dell, HP, or Lenovo warranty status or track manual purchase and expiration dates."))}</p>
        <div style="border:1px solid var(--border);border-radius:8px;padding:10px;display:flex;flex-direction:column;gap:8px;background:var(--panel)">
          <div style="font-weight:600;font-size:12px">${esc(t("warrantyApiTitle", "Vendor Warranty API Credentials (Dell / HP / Lenovo)"))}</div>
          <p class="hint" style="margin:0;font-size:11px">${esc(t("warrantyApiDesc", "Configure API credentials to automatically pull warranty expiry dates for Dell and HP RMM endpoints. Lenovo works without a key — add a Client ID only if throttled in high-traffic MSP environments."))}</p>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:6px">
            <input id="v77-wr-dell-cid" type="text" value="${esc(ac.dell_client_id || "")}" placeholder="${esc(t("warrantyDellClientId", "Dell TechDirect Client ID"))}" />
            <input id="v77-wr-dell-sec" type="password" value="${ac.dell_has_secret ? "__KEEP__" : ""}" placeholder="${esc(t("warrantyDellClientSecret", "Dell TechDirect Client Secret"))}" />
            <input id="v77-wr-hp-key" type="password" value="${ac.hp_has_api_key ? "__KEEP__" : ""}" placeholder="${esc(t("warrantyHpApiKey", "HP Warranty API Key"))}" />
            <input id="v77-wr-hp-sec" type="password" value="${ac.hp_has_api_secret ? "__KEEP__" : ""}" placeholder="${esc(t("warrantyHpApiSecret", "HP Warranty API Secret"))}" />
            <input id="v77-wr-len-key" type="password" value="${ac.lenovo_has_api_key ? "__KEEP__" : ""}" placeholder="${esc(t("warrantyLenovoApiKey", "Lenovo Client ID / API Key (optional — use if throttled)"))}" />
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <button type="button" class="btn primary xs" id="v77-wr-api-save">${ico("save", 12)} ${esc(t("warrantySaveWarrantyApi", "Save API Credentials"))}</button>
            <span class="hint" style="font-size:11px">${[ac.dell_client_id && ac.dell_has_secret ? "Dell ✓" : "", ac.hp_has_api_key && ac.hp_has_api_secret ? "HP ✓" : "", ac.lenovo_has_api_key ? "Lenovo ✓" : ""].filter(Boolean).join(" · ") || esc(t("warrantyNoApiSet", "No vendor API keys configured"))}</span>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:6px">
          <input id="v60-wr-host" type="text" placeholder="${esc(t("commonHostname", "Hostname"))}" />
          <select id="v60-wr-vnd">
            <option value="auto">${esc(t("warrantyWrAuto", "Detect the vendor"))}</option>
            <option value="dell">Dell</option>
            <option value="hp">HP / HPE</option>
            <option value="lenovo">Lenovo</option>
            <option value="asus">ASUS</option>
            <option value="other">${esc(t("warrantyWrOther", "Other / manual"))}</option>
          </select>
          <input id="v60-wr-ser" type="text" placeholder="${esc(t("epOverSerial", "Serial number"))}" />
          <input id="v60-wr-end" type="date" title="${esc(t("tlsRadarColExpiry", "Expires"))}" aria-label="${esc(t("tlsRadarColExpiry", "Expires"))}" />
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn primary xs" id="v60-wr-lookup">${esc(t("warrantyWrLookup", "Look up warranty"))}</button>
          <button type="button" class="btn xs" id="v60-wr-save">${esc(t("warrantyWrSaveManual", "Save manual entry"))}</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px;font-size:11.5px;max-height:260px;overflow:auto">
          ${(d.items || []).map((it) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid var(--border)"><span style="min-width:0;overflow-wrap:anywhere"><b>${esc(it.hostname)}</b> · ${esc(it.vendor)} <code>${esc(it.serial)}</code>${/^https?:\/\//i.test(it.portal_url || "") ? ` <a href="${esc(it.portal_url)}" target="_blank" rel="noopener noreferrer">${esc(t("warrantyPortal", "Portal"))} ↗</a>` : ""}</span><span style="display:inline-flex;gap:6px;align-items:center;flex-shrink:0"><span class="badge ${{ expired: "err", expiring_soon: "warn", api_key_required: "warn", active: "ok" }[it.status] || ""}">${esc(it.warranty_end || (it.needs_api_key ? t("warrantyApiKeyNeededBadge", "API key needed") : t("unknown", "Unknown")))}</span><button type="button" class="btn xs" data-wr-del="${esc(it.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button></span></div>`).join("")}
          <div id="v60-wr-note" class="hint" role="status"></div>
        </div>
    `, fresh);

    const val = (id) => card.querySelector(`#${id}`).value;
    // Keys and entry have a button of their own: after one of them, what is typed for the other stays.
    const saved = async (...ids) => {
      ids.forEach((id) => { const el = card.querySelector(`#${id}`); if (el.options) el.selectedIndex = 0; else el.value = el.defaultValue; });
      await mountWarrantyCard();
    };
    press(card.querySelector("#v77-wr-api-save"), async () => {
      const ids = { dell_client_id: "v77-wr-dell-cid", dell_client_secret: "v77-wr-dell-sec", hp_api_key: "v77-wr-hp-key", hp_api_secret: "v77-wr-hp-sec", lenovo_api_key: "v77-wr-len-key" };
      await postJson("/api/v60/warranties/config", Object.fromEntries(Object.entries(ids).map(([name, id]) => [name, val(id)])));
      toast(t("warrantyApiSaved", "Warranty API credentials saved"), "ok");
      await saved(...Object.values(ids));
    });
    card.querySelectorAll("[data-wr-del]").forEach((b) => press(b, async () => {
      const it = (d.items || []).find((x) => x.id === b.dataset.wrDel) || {};
      if (!(await askDelete(`${it.hostname || ""} ${it.serial || ""}`.trim()))) return;
      await postJson("/api/v60/warranties/delete", { id: b.dataset.wrDel });
      await mountWarrantyCard();
    }));
    const entry = ["v60-wr-host", "v60-wr-vnd", "v60-wr-ser", "v60-wr-end"];
    press(card.querySelector("#v60-wr-lookup"), async () => {
      const r = await postJson("/api/v60/warranties/lookup", { hostname: val("v60-wr-host"), vendor: val("v60-wr-vnd"), serial: val("v60-wr-ser") });
      await saved(...entry);
      if (r.found) { toast(t("warrantyWrFound", "Warranty until {date}", { date: r.item.warranty_end }), "ok"); return; }
      // A window can't be opened after the answer has come: the vendor's page is offered as a link.
      const why = window.Z9Core.serverText(r.note_key, r.api_note || "No warranty date found.", r.note_params);
      const link = window.Z9Core.safeHttpUrl(r.portal_url);
      document.getElementById("v60-wr-note").innerHTML = `${esc(why)}${link ? ` <a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${esc(t("warrantyPortal", "Portal"))} ↗</a>` : ""}`;
    });
    press(card.querySelector("#v60-wr-save"), async () => {
      await postJson("/api/v60/warranties/save", { hostname: val("v60-wr-host"), vendor: val("v60-wr-vnd"), serial: val("v60-wr-ser"), warranty_end: val("v60-wr-end") });
      toast(t("commonSaved", "Saved"), "ok");
      await saved(...entry);
    });
  }

  keepCard(mountWarrantyCard);
})();
