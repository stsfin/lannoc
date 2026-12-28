/* Z9 Control Center — The settings card for device management: Microsoft Intune and Omnissa Workspace ONE, and the devices they report. */
(() => {
  "use strict";

  const { t, esc, ico, toast, serverText, rmmHeaders, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.Z9Core;
  const NAMES = { intune: "Microsoft Intune", workspace_one: "Workspace ONE" };
  const when = (v) => (v && !Number.isNaN(Date.parse(v)) ? window.Z9I18n?.formatDateTime?.(v) || v : "—");
  const COMPLIANCE = { compliant: ["searchAllStCompliant", "compliant", "ok"], noncompliant: ["searchAllStNoncompliant", "not compliant", "err"], unknown: ["unknown", "Unknown", ""] };

  async function mountMdmCard(fresh) {
    const card = newSettingsCard("settings-v60-mdm-card", "rmm");
    if (!card) return;
    const title = `${ico("monitor", 15)} ${esc(t("v60MdmTitle", "Microsoft Intune & Omnissa Workspace ONE UEM"))}`;
    const d = await loadOrSay(card, title, "/api/v60/mdm/devices", mountMdmCard, rmmHeaders());
    if (!d) return;
    const c = d.config || {};
    const how = (provider) => {
      const st = (d.state || {})[provider] || {};
      const err = st.error ? serverText(st.error.error_key, st.error.error, st.error.error_params) : "";
        return `<div class="hint" style="margin:0;font-size:11px">${esc(t("lastSyncLabel", "Last sync"))}: ${esc(when(st.synced_at))}${err ? `<div style="color:var(--danger,#ef4444)">${esc(err)}</div>` : ""}</div>`;
    };
    const state = (s) => (COMPLIANCE[s] ? [t(COMPLIANCE[s][0], COMPLIANCE[s][1]), COMPLIANCE[s][2]] : [s, ""]);
    const customers = d.customers || [];
    const agents = d.agents || [];
    const custOpts = (sel) => `<option value="">${esc(t("v60MdmNoCust", "No customer"))}</option>` + customers.map((cu) => `<option value="${esc(cu.id)}" ${cu.id === (sel || "") ? "selected" : ""}>${esc(cu.name)}</option>`).join("");
    const agOpts = (sel) => `<option value="">${esc(t("v60MdmNoAgent", "Unlinked endpoint"))}</option>` + agents.map((ag) => `<option value="${esc(ag.agent_id)}" ${ag.agent_id === (sel || "") ? "selected" : ""}>${esc(ag.hostname)}</option>`).join("");
    drawCard(card, `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${title}</h2>
          <span class="badge">${d.count || 0}</span>
        </div>
        <p class="hint" style="margin:0">${esc(t("v60MdmDesc", "Opt-in MDM connectors syncing managed Windows, macOS, iOS, and Android devices, compliance state, serial numbers, and Wi-Fi MACs."))}</p>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px">
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:6px">
            <label style="font-weight:700;font-size:12px"><input type="checkbox" id="v60-in-en" ${c.intune_enabled ? "checked" : ""} /> Microsoft Intune (Graph API)</label>
            <input id="v60-in-tid" type="text" value="${esc(c.intune_tenant_id || "")}" placeholder="Entra Tenant ID" />
            <input id="v60-in-cid" type="text" value="${esc(c.intune_client_id || "")}" placeholder="App Client ID" />
            <input id="v60-in-sec" type="password" value="${c.intune_has_secret ? "__KEEP__" : ""}" placeholder="Client Secret" />
            <button type="button" class="btn xs" id="v60-in-sync" data-mdm-sync="intune">${esc(t("v48SyncNow", "Sync Now"))}</button>
            ${how("intune")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:6px">
            <label style="font-weight:700;font-size:12px"><input type="checkbox" id="v60-ws-en" ${c.ws1_enabled ? "checked" : ""} /> Omnissa Workspace ONE UEM</label>
            <input id="v60-ws-url" type="text" value="${esc(c.ws1_api_url || "")}" placeholder="https://asXXX.awmdm.com" />
            <input id="v60-ws-ten" type="text" value="${esc(c.ws1_tenant_code || "")}" placeholder="aw-tenant-code" />
            <input id="v60-ws-cid" type="text" value="${esc(c.ws1_client_id || "")}" placeholder="OAuth Client ID" />
            <input id="v60-ws-tokurl" type="text" value="${esc(c.ws1_token_url || "")}" placeholder="https://emea.uemauth.workspaceone.com/connect/token" />
            <input id="v60-ws-sec" type="password" value="${c.ws1_has_secret ? "__KEEP__" : ""}" placeholder="OAuth Token / Secret" />
            <button type="button" class="btn xs" id="v60-ws-sync" data-mdm-sync="workspace_one">${esc(t("v48SyncNow", "Sync Now"))}</button>
            ${how("workspace_one")}
          </div>
        </div>
        <p class="hint" style="margin:0;font-size:11px">${esc(t("v60MdmHint", "A connector that is on syncs every 6 hours. Workspace ONE: with an OAuth client, enter its ID, secret and the token address of your region. Without a client ID the secret is sent as a ready-made token, which expires."))}</p>
        <div><button type="button" class="btn primary xs" id="v60-mdm-save">${esc(t("commonSaveBtn", "Save"))}</button></div>
        ${(d.devices || []).length ? `<div style="max-height:300px;overflow:auto;font-size:11.5px">${d.devices.map((x) => { const [label, cls] = state(x.compliance); return `<div style="display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-bottom:1px solid var(--border);flex-wrap:wrap;align-items:center"><span style="min-width:0;flex:1;overflow-wrap:anywhere"><b>${esc(x.name)}</b> · ${esc([x.os, x.os_version, x.user, x.serial].filter(Boolean).join(" · "))}<div class="hint" style="margin:0;font-size:10.5px">${esc(NAMES[x.provider] || x.provider)} · ${esc(when(x.last_sync))}</div></span><div style="display:flex;gap:5px;align-items:center;flex-wrap:wrap"><select class="btn xs" data-mdm-agent="${esc(x.id)}" aria-label="${esc(t("v60MdmLinkEp", "Linked endpoint"))}" style="max-width:140px">${agOpts(x.agent_id)}</select><select class="btn xs" data-mdm-cust="${esc(x.id)}" aria-label="${esc(t("v61BillCust", "Customer"))}" style="max-width:140px">${custOpts(x.customer_id)}</select><span class="badge ${cls}">${esc(label)}</span></div></div>`; }).join("")}</div>` : ""}
    `, fresh);

    const val = (id) => card.querySelector(`#v60-${id}`).value;
    const on = (id) => card.querySelector(`#v60-${id}`).checked;
    const save = () => postJson("/api/v60/mdm/config", {
      intune_enabled: on("in-en"), intune_tenant_id: val("in-tid"), intune_client_id: val("in-cid"), intune_client_secret: val("in-sec"),
      ws1_enabled: on("ws-en"), ws1_api_url: val("ws-url"), ws1_tenant_code: val("ws-ten"), ws1_client_id: val("ws-cid"), ws1_token_url: val("ws-tokurl"), ws1_client_secret: val("ws-sec"),
    });
    press(card.querySelector("#v60-mdm-save"), async () => {
      await save();
      toast(t("commonSaved", "Saved"), "ok");
      await mountMdmCard(true);
    });
    card.querySelectorAll("[data-mdm-sync]").forEach((b) => press(b, async () => {
      await save();
      try {
        const r = await postJson("/api/v60/mdm/sync", { provider: b.dataset.mdmSync });
        toast(t("v60MdmSynced", "{name}: {n} devices synced", { name: NAMES[b.dataset.mdmSync], n: r.synced }), "ok");
      } finally { await mountMdmCard(true); }  // a sync that failed leaves its reason on the card
    }));
    card.querySelectorAll("[data-mdm-agent]").forEach((sel) => sel.addEventListener("change", async () => {
      try {
        await postJson("/api/v60/mdm/assign", { device_id: sel.dataset.mdmAgent, agent_id: sel.value });
        toast(t("commonSaved", "Saved"), "ok");
        await mountMdmCard(true);
      } catch (e) { toast(e.message, "err"); }
    }));
    card.querySelectorAll("[data-mdm-cust]").forEach((sel) => sel.addEventListener("change", async () => {
      try {
        await postJson("/api/v60/mdm/assign", { device_id: sel.dataset.mdmCust, customer_id: sel.value });
        toast(t("commonSaved", "Saved"), "ok");
        await mountMdmCard(true);
      } catch (e) { toast(e.message, "err"); }
    }));
  }

  keepCard(mountMdmCard);
})();
