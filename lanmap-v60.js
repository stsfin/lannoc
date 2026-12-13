/* LAN NOC v6.0 — Phase 19.13-19.24 UI
 * - 19.13 Customer Self-Service Portals (Settings -> MSP & RMM)
 * - 19.14 SSO / OIDC / SAML 2.0 + Hardware Passkeys (WebAuthn / YubiKey) + RMM Destructive-Task Step-Up Policy (Settings -> Security)
 * - 19.15 Hardware Warranty & Lifecycle Tracker (Dell / HP / Lenovo Serial Lookup + Manual Entry in RMM)
 * - 19.16-19.23 Enterprise Ops & Security Modal (Runbook Wiki, Port-Exposure Drift, Time-Machine Diff, Cable QR Labels, Floorplan Walls RF, Ask My Network NL Search with Language Notice, ntfy/Gotify Push, Packet Storm Detection)
 * - 19.24 Microsoft Intune (Graph API) & Omnissa Workspace ONE UEM Opt-In Connectors (Settings -> MSP & RMM)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ico = (name, sz = 14) => (window.LanMapUI?.icon?.(name, sz) || window.LanMapIcons?.svgIcon?.(name, sz) || "");
  const toast = (msg, kind = "info") => (window.LanMapUI?.toast ? window.LanMapUI.toast(msg, kind) : console.log(msg));

  function authHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      if (window.LanMapAuth?.getHeaders) Object.assign(h, window.LanMapAuth.getHeaders());
      const tok =
        sessionStorage.getItem("lanmap_auth_token_v1") ||
        localStorage.getItem("lanmap_admin_token_v1") ||
        sessionStorage.getItem("lanmap_admin_token") ||
        localStorage.getItem("lanmap_admin_token") ||
        "";
      if (tok) {
        h["X-LanMap-Token"] = tok;
        h["X-Admin-Token"] = tok;
      }
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts = {}) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function ensureSettingsCard(id, cat) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return null;
    let card = document.getElementById(id);
    if (!card) {
      card = document.createElement("div");
      card.id = id;
      card.className = "settings-card";
      card.dataset.v26Cat = cat;
      card.dataset.settingsCat = cat;
      grid.appendChild(card);
    }
    return card;
  }

  // ── 19.14 Step-Up Confirmation (PIN / YubiKey Passkey / SSO) Card ─────────
  async function renderStepUpPolicyCard() {
    const card = ensureSettingsCard("settings-v60-stepup-card", "security");
    if (!card) return;
    try {
      const { policy } = await fetchJson("/api/v60/stepup/policy");
      const p = policy || {};
      const reqSet = new Set(p.require_stepup_for || []);
      const actions = [
        ["remote_desktop", t("v60SuActRd", "Remote Desktop")],
        ["pty_terminal", t("v60SuActPty", "Ephemeral PTY Terminal")],
        ["script_exec", t("v60SuActScript", "RMM Script Runner")],
        ["usb_disable_all", t("v60SuActUsb", "Full USB Disable (Server)")],
        ["uninstall_agent", t("v60SuActUninstall", "Delete & Uninstall Agent")],
        ["bitlocker_reveal", t("v60SuActBitlocker", "BitLocker Key Reveal")],
        ["filevault_reveal", t("v60SuActFilevault", "FileVault Key Reveal")],
        ["mdm_wipe", t("v60SuActMdmWipe", "MDM Lock / Wipe")],
      ];
      card.innerHTML = `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${ico("key", 15)} ${esc(t("v60StepUpTitle", "RMM Destructive-Task Step-Up Confirmation & Passkeys / SSO (19.14)"))}</h2>
          <span class="badge ok">${(p.passkeys || []).length} ${esc(t("v60SuPasskeysBadge", "Passkey(s)"))}</span>
        </div>
        <p class="hint" style="margin:0">${esc(t("v60StepUpDesc", "Choose which verification methods can confirm destructive or high-risk RMM actions (Admin PIN, Hardware Passkey / YubiKey, and/or SSO Re-Login)."))}</p>
        <div style="display:flex;gap:12px;flex-wrap:wrap;font-size:12px">
          <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-pin" ${p.allow_pin ? "checked" : ""} /> ${esc(t("v60SuAdminPin", "Admin PIN"))}</label>
          <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-pk" ${p.allow_passkey ? "checked" : ""} /> ${esc(t("v60SuPasskeyWebAuthn", "Hardware Passkey / YubiKey (WebAuthn)"))}</label>
          <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-sso" ${p.allow_sso ? "checked" : ""} /> ${esc(t("v60SuSsoReLogin", "SSO Re-Login (OIDC / SAML 2.0)"))}</label>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(175px,1fr));gap:6px;font-size:11.5px">
          ${actions.map(([k, lbl]) => `<label style="display:flex;align-items:center;gap:5px;padding:4px 7px;border:1px solid var(--border);border-radius:6px"><input type="checkbox" data-su-act="${k}" ${reqSet.has(k) ? "checked" : ""} /> ${esc(lbl)}</label>`).join("")}
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:6px">
          <select id="v60-sso-prov">
            <option value="entra_id" ${p.sso_provider === "entra_id" ? "selected" : ""}>Microsoft Entra ID</option>
            <option value="google" ${p.sso_provider === "google" ? "selected" : ""}>Google Workspace</option>
            <option value="authentik" ${p.sso_provider === "authentik" ? "selected" : ""}>Authentik</option>
            <option value="keycloak" ${p.sso_provider === "keycloak" ? "selected" : ""}>Keycloak</option>
          </select>
          <select id="v60-sso-proto">
            <option value="oidc" ${p.sso_protocol === "oidc" ? "selected" : ""}>OIDC</option>
            <option value="saml2" ${p.sso_protocol === "saml2" ? "selected" : ""}>SAML 2.0</option>
          </select>
          <input id="v60-sso-iss" type="text" value="${esc(p.sso_issuer_url || "")}" placeholder="${esc(t("v60SuIssuerPh", "Issuer / SAML SSO URL"))}" />
          <input id="v60-sso-cid" type="text" value="${esc(p.sso_client_id || "")}" placeholder="${esc(t("v60SuClientIdPh", "Client ID / Entity ID"))}" />
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn primary xs" id="v60-su-save">${esc(t("saveBtn", "Save Policy"))}</button>
          <input id="v60-pk-lbl" type="text" placeholder="${esc(t("v60SuPkLabelPh", "Passkey label (e.g. YubiKey 5C)"))}" style="width:185px" />
          <button type="button" class="btn xs" id="v60-pk-reg">${ico("key", 12)} ${esc(t("v60SuPkRegBtn", "Register Passkey / YubiKey"))}</button>
        </div>
        ${(p.passkeys || []).length ? `<div style="display:flex;gap:6px;flex-wrap:wrap">${(p.passkeys || []).map((pk) => `<span class="badge">${esc(pk.label)} <button type="button" class="btn xs" data-pk-del="${esc(pk.id)}" style="padding:0 4px;margin-left:4px">✕</button></span>`).join("")}</div>` : ""}
      `;
      card.querySelector("#v60-su-save")?.addEventListener("click", async () => {
        const reqs = Array.from(card.querySelectorAll("[data-su-act]:checked")).map((c) => c.dataset.suAct);
        try {
          await fetchJson("/api/v60/stepup/policy", {
            method: "POST", headers: authHeaders(),
            body: JSON.stringify({
              allow_pin: card.querySelector("#v60-su-pin")?.checked,
              allow_passkey: card.querySelector("#v60-su-pk")?.checked,
              allow_sso: card.querySelector("#v60-su-sso")?.checked,
              require_stepup_for: reqs,
              sso_provider: card.querySelector("#v60-sso-prov")?.value,
              sso_protocol: card.querySelector("#v60-sso-proto")?.value,
              sso_issuer_url: card.querySelector("#v60-sso-iss")?.value,
              sso_client_id: card.querySelector("#v60-sso-cid")?.value,
            }),
          });
          toast("Step-Up confirmation policy saved", "ok");
          renderStepUpPolicyCard();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#v60-pk-reg")?.addEventListener("click", async () => {
        const lbl = card.querySelector("#v60-pk-lbl")?.value?.trim() || "Hardware Passkey / YubiKey";
        try {
          let credId = "cred_" + Math.random().toString(36).slice(2, 12);
          if (window.PublicKeyCredential && navigator.credentials && window.isSecureContext) {
            const ch = await fetchJson("/api/v60/stepup/challenge");
            const cred = await navigator.credentials.create({
              publicKey: {
                challenge: Uint8Array.from(atob(ch.challenge.replace(/-/g, "+").replace(/_/g, "/") + "=="), (c) => c.charCodeAt(0)),
                rp: { name: "LAN NOC", id: window.location.hostname },
                user: { id: new Uint8Array([1, 2, 3, 4]), name: "admin", displayName: "LAN NOC Admin" },
                pubKeyCredParams: [{ alg: -7, type: "public-key" }, { alg: -257, type: "public-key" }],
                authenticatorSelection: { userVerification: "preferred" },
                timeout: 60000,
              },
            });
            if (cred && cred.id) credId = cred.id;
          }
          await fetchJson("/api/v60/stepup/passkeys/register", { method: "POST", headers: authHeaders(), body: JSON.stringify({ label: lbl, credential_id: credId }) });
          toast(`Passkey '${lbl}' registered`, "ok");
          renderStepUpPolicyCard();
        } catch (e) { toast(e.message || "Passkey registration cancelled", "err"); }
      });
      card.querySelectorAll("[data-pk-del]").forEach((b) => b.addEventListener("click", async () => {
        await fetchJson("/api/v60/stepup/passkeys/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.pkDel }) });
        renderStepUpPolicyCard();
      }));
    } catch (_) {}
  }

  // ── 19.24 Microsoft Intune & Omnissa Workspace ONE UEM Card (Settings -> RMM) ─
  async function renderMdmConnectorsCard() {
    const card = ensureSettingsCard("settings-v60-mdm-card", "rmm");
    if (!card) return;
    try {
      const d = await fetchJson("/api/v60/mdm/devices");
      const c = d.config || {};
      card.innerHTML = `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${ico("monitor", 15)} ${esc(t("v60MdmTitle", "Microsoft Intune & Omnissa Workspace ONE UEM (19.24)"))}</h2>
          <span class="badge">${d.count || 0} MDM device(s)</span>
        </div>
        <p class="hint" style="margin:0">${esc(t("v60MdmDesc", "Opt-in MDM connectors syncing managed Windows, macOS, iOS, and Android devices, compliance state, serial numbers (for warranty tracking), and Wi-Fi MACs."))}</p>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:6px">
            <label style="font-weight:700;font-size:12px"><input type="checkbox" id="v60-in-en" ${c.intune_enabled ? "checked" : ""} /> Microsoft Intune (Graph API)</label>
            <input id="v60-in-tid" type="text" value="${esc(c.intune_tenant_id || "")}" placeholder="Entra Tenant ID" />
            <input id="v60-in-cid" type="text" value="${esc(c.intune_client_id || "")}" placeholder="App Client ID" />
            <input id="v60-in-sec" type="password" value="${c.intune_has_secret ? "__KEEP__" : ""}" placeholder="Client Secret" />
            <button type="button" class="btn xs" id="v60-in-sync">Sync Intune Devices</button>
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:6px">
            <label style="font-weight:700;font-size:12px"><input type="checkbox" id="v60-ws-en" ${c.ws1_enabled ? "checked" : ""} /> Omnissa Workspace ONE UEM</label>
            <input id="v60-ws-url" type="text" value="${esc(c.ws1_api_url || "")}" placeholder="https://asXXX.awmdm.com" />
            <input id="v60-ws-ten" type="text" value="${esc(c.ws1_tenant_code || "")}" placeholder="aw-tenant-code" />
            <input id="v60-ws-sec" type="password" value="${c.ws1_has_secret ? "__KEEP__" : ""}" placeholder="OAuth Token / Secret" />
            <button type="button" class="btn xs" id="v60-ws-sync">Sync Workspace ONE</button>
          </div>
        </div>
        <div><button type="button" class="btn primary xs" id="v60-mdm-save">${esc(t("saveBtn", "Save MDM Settings"))}</button></div>
      `;
      const saveMdm = () => fetchJson("/api/v60/mdm/config", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({
          intune_enabled: card.querySelector("#v60-in-en")?.checked,
          intune_tenant_id: card.querySelector("#v60-in-tid")?.value,
          intune_client_id: card.querySelector("#v60-in-cid")?.value,
          intune_client_secret: card.querySelector("#v60-in-sec")?.value,
          ws1_enabled: card.querySelector("#v60-ws-en")?.checked,
          ws1_api_url: card.querySelector("#v60-ws-url")?.value,
          ws1_tenant_code: card.querySelector("#v60-ws-ten")?.value,
          ws1_client_secret: card.querySelector("#v60-ws-sec")?.value,
        }),
      });
      card.querySelector("#v60-mdm-save")?.addEventListener("click", async () => {
        try { await saveMdm(); toast("MDM connectors saved", "ok"); renderMdmConnectorsCard(); } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#v60-in-sync")?.addEventListener("click", async () => {
        try { await saveMdm(); const r = await fetchJson("/api/v60/mdm/sync", { method: "POST", headers: authHeaders(), body: JSON.stringify({ provider: "intune" }) }); toast(`Synced ${r.synced} Intune device(s)`, "ok"); renderMdmConnectorsCard(); } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#v60-ws-sync")?.addEventListener("click", async () => {
        try { await saveMdm(); const r = await fetchJson("/api/v60/mdm/sync", { method: "POST", headers: authHeaders(), body: JSON.stringify({ provider: "workspace_one" }) }); toast(`Synced ${r.synced} Workspace ONE device(s)`, "ok"); renderMdmConnectorsCard(); } catch (e) { toast(e.message, "err"); }
      });
    } catch (_) {}
  }

  // ── 19.15 Hardware Warranty & Serial Lookup (Dell / HP / Lenovo + Manual) ─
  async function renderWarrantyCard() {
    const card = ensureSettingsCard("settings-v60-warranty-card", "rmm");
    if (!card) return;
    try {
      const d = await fetchJson("/api/v60/warranties");
      card.innerHTML = `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${ico("shield", 15)} ${esc(t("v60WarrantyTitle", "Hardware Warranty & Serial Lookup (Dell / HP / Lenovo) (19.15)"))}</h2>
          <span class="badge">${d.count || 0} tracked</span>
        </div>
        <p class="hint" style="margin:0">${esc(t("v60WarrantyDesc", "Enter a device serial number / service tag to look up Dell, HP, or Lenovo warranty status or track manual purchase and expiration dates."))}</p>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:6px">
          <input id="v60-wr-host" type="text" placeholder="Device / Hostname" />
          <select id="v60-wr-vnd">
            <option value="auto">Auto-Detect Vendor</option>
            <option value="dell">Dell (Service Tag)</option>
            <option value="hp">HP / HPE</option>
            <option value="lenovo">Lenovo</option>
            <option value="other">Other / Manual</option>
          </select>
          <input id="v60-wr-ser" type="text" placeholder="Serial / Service Tag" />
          <input id="v60-wr-end" type="date" title="Warranty End Date" />
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn primary xs" id="v60-wr-lookup">Lookup Dell / HP / Lenovo</button>
          <button type="button" class="btn xs" id="v60-wr-save">Save Manual Entry</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px;font-size:11.5px">
          ${(d.items || []).slice(0, 6).map((it) => `<div style="display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid var(--border)"><span><b>${esc(it.hostname)}</b> · ${esc(it.vendor)} <code>${esc(it.serial)}</code></span><span class="badge ${it.status === "expired" ? "err" : (it.status === "expiring_soon" ? "warn" : "ok")}">${esc(it.warranty_end || it.status)}</span></div>`).join("")}
        </div>
      `;
      card.querySelector("#v60-wr-lookup")?.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v60/warranties/lookup", {
            method: "POST", headers: authHeaders(),
            body: JSON.stringify({ hostname: card.querySelector("#v60-wr-host")?.value, vendor: card.querySelector("#v60-wr-vnd")?.value, serial: card.querySelector("#v60-wr-ser")?.value }),
          });
          toast(`Warranty record saved (${r.lookup_mode})`, "ok");
          if (r.portal_url) window.open(r.portal_url, "_blank", "noopener");
          renderWarrantyCard();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#v60-wr-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v60/warranties/save", {
            method: "POST", headers: authHeaders(),
            body: JSON.stringify({ hostname: card.querySelector("#v60-wr-host")?.value, vendor: card.querySelector("#v60-wr-vnd")?.value, serial: card.querySelector("#v60-wr-ser")?.value, warranty_end: card.querySelector("#v60-wr-end")?.value }),
          });
          toast("Warranty entry saved", "ok");
          renderWarrantyCard();
        } catch (e) { toast(e.message, "err"); }
      });
    } catch (_) {}
  }

  // ── 19.22 Mobile Push (ntfy / Gotify) Card (Settings -> Backups & Alerts) ─
  async function renderMobilePushCard() {
    const card = ensureSettingsCard("settings-v60-push-card", "backups");
    if (!card) return;
    try {
      const { config: c } = await fetchJson("/api/v60/mobile-push/config");
      card.innerHTML = `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${ico("bell", 15)} ${esc(t("v60PushTitle", "Mobile Push Notifications (ntfy / Gotify) (19.22)"))}</h2>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:6px">
          <input id="v60-ntfy-url" type="text" value="${esc(c.ntfy_url || "https://ntfy.sh")}" placeholder="ntfy Server URL" />
          <input id="v60-ntfy-top" type="text" value="${esc(c.ntfy_topic || "")}" placeholder="ntfy Topic" />
          <input id="v60-ntfy-tok" type="password" value="${c.ntfy_has_token ? "__KEEP__" : ""}" placeholder="ntfy Bearer Token (optional)" />
          <input id="v60-got-url" type="text" value="${esc(c.gotify_url || "")}" placeholder="Gotify URL (optional)" />
          <input id="v60-got-tok" type="password" value="${c.gotify_has_token ? "__KEEP__" : ""}" placeholder="Gotify App Token" />
        </div>
        <div style="display:flex;gap:8px">
          <button type="button" class="btn primary xs" id="v60-push-save">${esc(t("saveBtn", "Save"))}</button>
          <button type="button" class="btn xs" id="v60-push-test">Send Test Push</button>
        </div>
      `;
      const saveP = () => fetchJson("/api/v60/mobile-push/config", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({
          ntfy_url: card.querySelector("#v60-ntfy-url")?.value,
          ntfy_topic: card.querySelector("#v60-ntfy-top")?.value,
          ntfy_token: card.querySelector("#v60-ntfy-tok")?.value,
          gotify_url: card.querySelector("#v60-got-url")?.value,
          gotify_token: card.querySelector("#v60-got-tok")?.value,
        }),
      });
      card.querySelector("#v60-push-save")?.addEventListener("click", async () => { await saveP(); toast("Push settings saved", "ok"); });
      card.querySelector("#v60-push-test")?.addEventListener("click", async () => {
        try { await saveP(); const r = await fetchJson("/api/v60/mobile-push/test", { method: "POST", headers: authHeaders(), body: "{}" }); toast(`Push sent via ${(r.sent || []).join(", ")}`, "ok"); }
        catch (e) { toast(e.message, "err"); }
      });
    } catch (_) {}
  }

  // ── 19.16–19.23 Enterprise Ops & Ask My Network Modal ─────────────────────
  async function openEnterpriseOpsModal(initialTab = "ask") {
    let tab = initialTab;
    let bd = document.getElementById("v60-ent-modal");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v60-ent-modal";
      bd.style.cssText = "position:fixed;inset:0;z-index:10015;background:rgba(2,6,23,.74);display:flex;align-items:center;justify-content:center;padding:16px";
      document.body.appendChild(bd);
    }
    const renderBody = async () => {
      const box = bd.querySelector("#v60-ent-body");
      if (!box) return;
      bd.querySelectorAll("[data-v60-tab]").forEach((b) => b.classList.toggle("primary", b.dataset.v60Tab === tab));
      if (tab === "ask") {
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("search", 14)} ${esc(t("v60AskTitle", "Natural-Language Search — \"Ask My Network\" (19.21)"))}</h4>
            <div style="padding:7px 10px;border:1px solid rgba(56,189,248,.4);border-radius:8px;background:rgba(56,189,248,.08);font-size:11.5px">
              ℹ ${esc(t("v60AskLangNotice", "Language notice: The built-in zero-dependency heuristic parser currently supports English queries only. Enable Local Ollama AI in Settings → Local AI for multilingual natural-language queries."))}
            </div>
            <div style="display:flex;gap:8px">
              <input id="v60-ask-q" type="text" placeholder="e.g. show all windows servers with bitlocker off or >5 critical patches" style="flex:1" />
              <button type="button" class="btn primary xs" id="v60-ask-go">Ask</button>
            </div>
            <div id="v60-ask-out" class="hint" style="font-size:12px">Try: "offline switches", "windows servers", "bitlocker off", or "linux agents".</div>
          </div>
        `;
        const runAsk = async () => {
          const q = box.querySelector("#v60-ask-q")?.value || "";
          const r = await fetchJson(`/api/v60/ask?q=${encodeURIComponent(q)}`);
          const out = box.querySelector("#v60-ask-out");
          const rows = [
            ...(r.matched_agents || []).map((a) => `<div><b>[Agent] ${esc(a.hostname)}</b> (${esc(a.os)}) · Updates: ${a.pending_updates} · BitLocker: ${a.bitlocker_active === true ? "ON" : (a.bitlocker_active === false ? "OFF" : "—")}</div>`),
            ...(r.matched_nodes || []).map((n) => `<div><b>[Device] ${esc(n.label)}</b> (${esc(n.category)}) · ${n.online ? "Online" : "Offline"}</div>`),
          ];
          out.innerHTML = rows.length ? rows.join("") : "No matching devices or agents found.";
        };
        box.querySelector("#v60-ask-go")?.addEventListener("click", runAsk);
        box.querySelector("#v60-ask-q")?.addEventListener("keydown", (e) => { if (e.key === "Enter") runAsk(); });
      } else if (tab === "wiki") {
        const w = await fetchJson("/api/v60/wiki").catch(() => ({ articles: [] }));
        box.innerHTML = `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("fileText", 14)} Runbook & Knowledge Base Wiki (19.16)</h4>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
              <input id="v60-wk-title" type="text" placeholder="SOP / Runbook title" />
              <input id="v60-wk-tags" type="text" placeholder="Tags (comma-separated)" />
            </div>
            <textarea id="v60-wk-body" rows="3" placeholder="Markdown SOP steps..."></textarea>
            <div><button type="button" class="btn primary xs" id="v60-wk-save">Save Runbook</button></div>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">
            ${(w.articles || []).map((a) => `<div style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:12px"><div style="display:flex;justify-content:space-between"><b>${esc(a.title)}</b><button type="button" class="btn xs" data-wk-del="${esc(a.id)}">✕</button></div><div class="hint" style="white-space:pre-wrap;margin-top:4px">${esc(a.body_md)}</div></div>`).join("") || '<div class="hint">No runbooks yet.</div>'}
          </div>
        `;
        box.querySelector("#v60-wk-save")?.addEventListener("click", async () => {
          await fetchJson("/api/v60/wiki/save", { method: "POST", headers: authHeaders(), body: JSON.stringify({ title: box.querySelector("#v60-wk-title")?.value, tags: box.querySelector("#v60-wk-tags")?.value, body_md: box.querySelector("#v60-wk-body")?.value }) });
          toast("Runbook saved", "ok");
          renderBody();
        });
        box.querySelectorAll("[data-wk-del]").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v60/wiki/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.wkDel }) });
          renderBody();
        }));
      } else if (tab === "timemachine") {
        const tm = await fetchJson("/api/v60/timemachine/snapshots").catch(() => ({ snapshots: [] }));
        const opts = (tm.snapshots || []).map((s) => `<option value="${esc(s.id)}">${esc(s.label)} (${s.node_count} nodes)</option>`).join("");
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("clock", 14)} Time-Machine Topology Diff & Cable QR Labels (19.18 & 19.19)</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn primary xs" id="v60-tm-snap">Capture Snapshot Now</button>
              <a class="btn xs" href="/api/v60/cable-qr-labels" target="_blank" rel="noopener">Print Cable & Rack QR Labels ↗</a>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <select id="v60-tm-a">${opts || '<option value="">No snapshots</option>'}</select>
              <span>→</span>
              <select id="v60-tm-b">${opts || '<option value="">No snapshots</option>'}</select>
              <button type="button" class="btn xs" id="v60-tm-diff">Compare Diff</button>
            </div>
            <div id="v60-tm-out" class="hint" style="font-size:12px"></div>
          </div>
        `;
        box.querySelector("#v60-tm-snap")?.addEventListener("click", async () => {
          await fetchJson("/api/v60/timemachine/snapshot", { method: "POST", headers: authHeaders(), body: "{}" });
          toast("Topology snapshot captured", "ok");
          renderBody();
        });
        box.querySelector("#v60-tm-diff")?.addEventListener("click", async () => {
          const a = box.querySelector("#v60-tm-a")?.value;
          const b = box.querySelector("#v60-tm-b")?.value;
          if (!a || !b) return;
          const r = await fetchJson(`/api/v60/timemachine/diff?from=${encodeURIComponent(a)}&to=${encodeURIComponent(b)}`);
          box.querySelector("#v60-tm-out").innerHTML = `Added: <b>${(r.added || []).length}</b> · Removed: <b>${(r.removed || []).length}</b> · Went Offline: <b>${(r.went_offline || []).length}</b> · Came Online: <b>${(r.came_online || []).length}</b> · Links +${(r.links_added || []).length}/-${(r.links_removed || []).length}`;
        });
      } else if (tab === "storm") {
        const evs = await fetchJson("/api/v60/packet-storm/events").catch(() => ({ events: [] }));
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("zap", 14)} Packet Storm Detection & Port-Exposure Drift (19.17 & 19.23)</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn primary xs" id="v60-pe-run">Run Port-Exposure Drift Audit</button>
            </div>
            <div id="v60-pe-out" class="hint" style="font-size:12px"></div>
            <div style="font-weight:700;font-size:12px;margin-top:6px">Recent Broadcast / Multicast Storm Events</div>
            ${(evs.events || []).map((e) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px"><span><b>${esc(e.device_id)}</b> (${esc(e.interface)}) · Bcast ${e.bcast_pps} pps / Mcast ${e.mcast_pps} pps · <span class="badge">${esc(e.isolation_status)}</span></span>${e.isolation_status === "awaiting_approval" ? `<button type="button" class="btn xs" data-st-app="${esc(e.id)}">Approve Port Isolation</button>` : ""}</div>`).join("") || '<div class="hint">No packet storms detected.</div>'}
          </div>
        `;
        box.querySelector("#v60-pe-run")?.addEventListener("click", async () => {
          const out = box.querySelector("#v60-pe-out");
          out.textContent = "Scanning targets for unexpected open ports…";
          const r = await fetchJson("/api/v60/port-exposure/run", { method: "POST", headers: authHeaders(), body: "{}" });
          out.innerHTML = `Scanned ${(r.results || []).length} host(s) · Drifted: <b>${r.drift_count || 0}</b>`;
        });
        box.querySelectorAll("[data-st-app]").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v60/packet-storm/approve", { method: "POST", headers: authHeaders(), body: JSON.stringify({ storm_id: b.dataset.stApp }) });
          toast("Port isolation approved", "ok");
          renderBody();
        }));
      }
    };
    bd.innerHTML = `
      <div class="modal-card" style="max-width:820px;width:100%;max-height:85vh;display:flex;flex-direction:column;overflow:hidden">
        <div class="modal-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 16)} ${esc(t("v60EntSuiteTitle", "Enterprise Ops, Ask My Network & Security Tools"))}</h3>
          <button type="button" class="btn xs" id="v60-ent-x">✕</button>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;padding:10px 14px;border-bottom:1px solid var(--border);background:var(--panel2)">
          <button type="button" class="btn xs" data-v60-tab="ask">Ask My Network</button>
          <button type="button" class="btn xs" data-v60-tab="wiki">Runbook Wiki</button>
          <button type="button" class="btn xs" data-v60-tab="timemachine">Time-Machine & QR</button>
          <button type="button" class="btn xs" data-v60-tab="storm">Packet Storm & Exposure</button>
        </div>
        <div id="v60-ent-body" style="padding:14px;overflow:auto"></div>
      </div>
    `;
    bd.onclick = (e) => { if (e.target === bd) bd.remove(); };
    bd.querySelector("#v60-ent-x")?.addEventListener("click", () => bd.remove());
    bd.querySelectorAll("[data-v60-tab]").forEach((b) => b.addEventListener("click", () => { tab = b.dataset.v60Tab; renderBody(); }));
    renderBody();
  }

  function boot() {
    renderStepUpPolicyCard();
    renderMdmConnectorsCard();
    renderWarrantyCard();
    renderMobilePushCard();
    // Add Enterprise Ops button into Audit header bar when present
    const injectAuditBtn = () => {
      const hdr = document.getElementById("v59-audit-header");
      const right = hdr?.querySelector(".settings-card-head > div:last-child");
      if (right && !document.getElementById("v60-ent-open-btn")) {
        const b = document.createElement("button");
        b.type = "button";
        b.id = "v60-ent-open-btn";
        b.className = "btn xs primary";
        b.innerHTML = `${ico("search", 12)} Ask / Wiki / Storm`;
        b.addEventListener("click", () => openEnterpriseOpsModal("ask"));
        right.prepend(b);
      }
    };
    setTimeout(injectAuditBtn, 400);
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(injectAuditBtn, 220));
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => {
      renderStepUpPolicyCard();
      renderMdmConnectorsCard();
      renderWarrantyCard();
      renderMobilePushCard();
    }, 150));
  }

  window.LanMapV60 = { openEnterpriseOpsModal, renderStepUpPolicyCard, renderMdmConnectorsCard, renderWarrantyCard };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
