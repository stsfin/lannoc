/* Z9 Control Center — The settings card for IT Glue: sends the devices on the map to one organization there. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.Z9Core;
  const field = (key, english, html) => `<label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t(key, english))}</span>${html}</label>`;

  async function mountItGlueCard(fresh) {
    const card = newSettingsCard("settings-v48-itglue-card", "rmm");
    if (!card) return;
    const title = `${ico("fileText", 15)} ${esc(t("itglueTitle", "IT Glue MSP Documentation Sync"))}`;
    const c = await loadOrSay(card, title, "/api/v48/itglue/config", mountItGlueCard);
    if (!c) return;
    const region = c.region || "eu";
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <button type="button" class="btn xs" id="v48-itg-test">${ico("plug", 13)} ${esc(t("commonTestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("itglueDesc", "Sends the devices on the map (name, IP, MAC and serial number) to one IT Glue organization as configurations, by hand or on a schedule. One way: nothing is read back from IT Glue."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        ${field("itglueRegion", "IT Glue Region", `<select id="v48-itg-reg">${[["eu", "EU (api.eu.itglue.com)"], ["us", "US (api.itglue.com)"], ["au", "AU (api.au.itglue.com)"]].map(([v, l]) => `<option value="${v}" ${v === region ? "selected" : ""}>${l}</option>`).join("")}</select>`)}
        ${field("itglueKey", "API Key", `<input id="v48-itg-key" type="password" autocomplete="new-password" placeholder="${esc(c.apiKeyMasked || "ITG.••••••••")}" />`)}
        ${field("itglueOrgId", "Organization ID", `<input id="v48-itg-org" type="text" value="${esc(c.organizationId || "")}" placeholder="1234567" />`)}
        ${field("standbyItgInterval", "Sync Interval (min)", `<input id="v48-itg-int" type="number" min="5" max="1440" value="${esc(c.syncIntervalMin || 60)}" />`)}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-itg-en" ${c.enabled ? "checked" : ""} /> ${esc(t("commonEnabled", "Enabled"))}</label>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v48-itg-save">${ico("save", 13)} ${esc(t("commonSave", "Save"))}</button>
        <button type="button" class="btn xs" id="v48-itg-dry">${esc(t("itglueDryPreview", "Preview Sync"))}</button>
        <button type="button" class="btn xs" id="v48-itg-sync">${ico("refresh", 13)} ${esc(t("mdmSyncNow", "Sync Now"))}</button>
        <span class="hint" id="v48-itg-status" role="status" style="font-size:11px">${c.lastSyncSummary ? `${esc(window.Z9I18n?.formatTs?.(c.lastSyncAt) ?? c.lastSyncAt)}: ${esc(c.lastSyncSummary)}` : ""}</span>
      </div>
    `, fresh);

    const $ = (id) => card.querySelector(`#v48-itg-${id}`);
    const status = (text) => { const el = document.getElementById("v48-itg-status"); if (el) el.textContent = text; };
    const work = (id, busy, fn) => press($(id), async () => {
      status(busy);
      try { status(await fn()); } catch (e) { status(`✕ ${trMsg(e.message)}`); }
    });
    // Testing and sending use what is on the card, so that is saved first.
    const save = async () => {
      await postJson("/api/v48/itglue/config", {
        enabled: $("en").checked, region: $("reg").value, apiKey: $("key").value, organizationId: $("org").value, syncIntervalMin: Number($("int").value || 60),
      });
      $("key").value = "";
    };
    work("save", "", async () => {
      await save();
      await mountItGlueCard(true);
      return t("commonSavedOk", "Saved ✓");
    });
    work("test", t("commonTesting", "Testing…"), async () => {
      await save();
      const r = await postJson("/api/v48/itglue/test", {});
      return `✓ ${t("dnsBlockConnected", "Connected")} (${(r.organizations || []).map((o) => o.name || o.id).slice(0, 3).join(", ")})`;
    });
    const sync = async (dryRun) => {
      await save();
      const r = await postJson("/api/v48/itglue/sync", { dryRun });
      return dryRun ? t("itgluePreview", "Devices to send: {n}", { n: r.deviceCount })
        : `${r.ok ? "✓" : "⚠"} ${t("itglueSent", "Devices sent: {done} of {n}", { done: r.syncedCount, n: r.deviceCount })}${r.errors?.length ? ` · ${r.errors[0]}` : ""}`;
    };
    work("dry", t("commonLoading", "Loading…"), () => sync(true));
    work("sync", t("commonLoading", "Loading…"), () => sync(false));
  }

  keepCard(mountItGlueCard);
})();
