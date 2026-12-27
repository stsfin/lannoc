/* Z9 Control Center — The settings card for single sign-on (Google, Entra ID, Authentik, Authelia, Keycloak). */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, drawCard, loadSettings, secretGone } = window.LanMapCore;

  let _oidcCfg = null;

  function mountOidcSettingsCard(fresh) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v35-oidc-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v35-oidc-card";
      card.dataset.v26Cat = "security";
      grid.appendChild(card);
    }
    const c = _oidcCfg || {};
    const ready = "issuerUrl" in c;  // before a sign-in only two values arrive
    const preset = c.providerPreset || "custom";
    const PRESETS = {
      google:    { iss: "https://accounts.google.com", scopes: "openid profile email" },
      entra:     { iss: "https://login.microsoftonline.com/<TENANT_ID>/v2.0", scopes: "openid profile email" },
      authentik: { iss: "https://auth.example.com/application/o/lannoc/", scopes: "openid profile email groups" },
      authelia:  { iss: "https://auth.example.com", scopes: "openid profile email groups" },
      keycloak:  { iss: "https://keycloak.example.com/realms/master", scopes: "openid profile email groups" },
    };
    const oidcActive = Boolean(c.enabled);
    drawCard(card, `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🔑 ${esc(t("v35OidcTitle", "OIDC / SSO Login (Google, Entra ID, Authentik, Authelia, Keycloak)"))}</h2>
          <span class="badge ${oidcActive ? "ok" : ""}" id="v35-oidc-badge">${esc(oidcActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v35-oidc-save" ${ready ? "" : "disabled"}>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v35OidcHint", "Allow users to sign in via Google, Microsoft Entra ID, or any OpenID Connect (PKCE) IdP with domain filtering and automatic RBAC group/email mapping."))}</p>
      <p class="hint" style="margin-top:-2px">${esc(t("v35OidcStepUpNote", "SSO step-up requires the provider to return auth_time in the ID token. Providers that omit it (such as Google) use Admin PIN or a passkey for step-up instead."))}</p>
      <div class="v24-row" style="justify-content:space-between;margin:4px 0 8px">
        <label class="chk"><input type="checkbox" id="v35-oidc-en" ${c.enabled ? "checked" : ""} /><span>${esc(t("v35OidcEnable", "Enable OIDC / SSO Sign-In"))}</span></label>
        <label class="chk"><input type="checkbox" id="v35-oidc-tls" ${c.verifySsl !== false ? "checked" : ""} /><span>${esc(t("hwVerify", "Check the TLS certificate"))}</span></label>
        <select id="v35-oidc-preset" style="width:210px">
          <option value="google" ${preset === "google" ? "selected" : ""}>Google / Google Workspace</option>
          <option value="entra" ${preset === "entra" ? "selected" : ""}>Microsoft Entra ID (Azure AD)</option>
          <option value="authentik" ${preset === "authentik" ? "selected" : ""}>Authentik</option>
          <option value="authelia" ${preset === "authelia" ? "selected" : ""}>Authelia</option>
          <option value="keycloak" ${preset === "keycloak" ? "selected" : ""}>Keycloak</option>
          <option value="custom" ${preset === "custom" ? "selected" : ""}>${esc(t("v37OidcPresetCustom", "Custom OIDC"))}</option>
        </select>
      </div>
      <div class="v24-row">
        <input id="v35-oidc-iss" type="text" placeholder="https://accounts.google.com" value="${esc(c.issuerUrl || "")}" style="flex:1.4;min-width:210px" />
        <input id="v35-oidc-cid" type="text" placeholder="${esc(t("v31AzureClientPh", "Client ID"))}" value="${esc(c.clientId || "")}" style="flex:1;min-width:130px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v35-oidc-sec" type="password" placeholder="${esc(c.hasSecret ? t("v31AzureSecretSavedPh", "Client Secret (saved)") : t("v31AzureSecretPh", "Client Secret (optional for PKCE)"))}" style="flex:1;min-width:140px" />
        <input id="v35-oidc-scopes" type="text" placeholder="${esc(t("v37OidcScopesPh", "Scopes (default: openid profile email groups)"))}" value="${esc(c.scopes || "")}" style="flex:1;min-width:150px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v35-oidc-dom" type="text" placeholder="${esc(t("v37OidcDomainPh", "Allowed domain (e.g. company.com)"))}" value="${esc(c.allowedDomain || "")}" style="flex:1;min-width:160px" />
        <input id="v35-oidc-aem" type="text" placeholder="${esc(t("v37OidcAdminEmailsPh", "Admin emails (comma-separated)"))}" value="${esc(c.adminEmails || "")}" style="flex:1.3;min-width:180px" />
      </div>
      <p class="hint" style="margin:8px 0 4px">${esc(t("v37OidcGroupsHint", "IdP Group Mapping (optional): Enter the group names from your identity provider (Authentik, Keycloak, Entra ID, etc.) that grant Administrators, Network Engineers, or Operators access in Z9 Control Center. Leave blank to use defaults or Admin emails above."))}</p>
      <div class="v24-row">
        <input id="v35-oidc-ga" type="text" placeholder="${esc(t("v37OidcAdminGrpPh", "Admin group (default: Administrators)"))}" value="${esc(c.adminGroup || "")}" style="flex:1;min-width:130px" />
        <input id="v35-oidc-ge" type="text" placeholder="${esc(t("v37OidcEngGrpPh", "Engineer group (default: Network Engineers)"))}" value="${esc(c.engineerGroup || "")}" style="flex:1;min-width:130px" />
        <input id="v35-oidc-go" type="text" placeholder="${esc(t("v37OidcOpGrpPh", "Operator group (default: Operators)"))}" value="${esc(c.operatorGroup || "")}" style="flex:1;min-width:130px" />
      </div>
      <div class="hint" id="v35-oidc-msg" style="margin-top:6px">${c.needsBusinessMode ? `⚠️ ${esc(t("oidcNeedsBm", "Single sign-on needs Business Mode, which is off. Until then nobody sees the sign-in button."))}` : ""}</div>
    `, fresh);
    card.querySelector("#v35-oidc-preset")?.addEventListener("change", (ev) => {
      const p = PRESETS[ev.target.value];
      if (!p) return;
      const issEl = card.querySelector("#v35-oidc-iss");
      const scEl = card.querySelector("#v35-oidc-scopes");
      if (issEl) issEl.value = p.iss;
      if (scEl) scEl.value = p.scopes;
    });
    card.querySelector("#v35-oidc-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v35-oidc-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v35/oidc/config", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v35-oidc-en")?.checked),
            verifySsl: Boolean(card.querySelector("#v35-oidc-tls")?.checked),
            providerPreset: card.querySelector("#v35-oidc-preset")?.value || "custom",
            issuerUrl: card.querySelector("#v35-oidc-iss")?.value?.trim() || "",
            clientId: card.querySelector("#v35-oidc-cid")?.value?.trim() || "",
            clientSecret: card.querySelector("#v35-oidc-sec")?.value?.trim() || "",
            scopes: card.querySelector("#v35-oidc-scopes")?.value?.trim() || "",
            allowedDomain: card.querySelector("#v35-oidc-dom")?.value?.trim() || "",
            adminEmails: card.querySelector("#v35-oidc-aem")?.value?.trim() || "",
            adminGroup: card.querySelector("#v35-oidc-ga")?.value?.trim() || "",
            engineerGroup: card.querySelector("#v35-oidc-ge")?.value?.trim() || "",
            operatorGroup: card.querySelector("#v35-oidc-go")?.value?.trim() || "",
          }),
        });
        const gone = secretGone(_oidcCfg, res.config, "hasSecret");
        _oidcCfg = res.config || _oidcCfg;
        mountOidcSettingsCard(true);
        const done = document.getElementById("v35-oidc-msg");
        done.textContent = `${t("v24SavedOk", "✓ Saved.")}${gone} ${done.textContent}`.trim();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  const load = () => loadSettings("/api/v35/oidc/config", "v35-oidc-msg", (c) => { _oidcCfg = c; }, mountOidcSettingsCard);

  window.LanMapSso = { enabled: () => Boolean(_oidcCfg?.enabled), preset: () => String(_oidcCfg?.providerPreset || "custom") };

  function boot() {
    load();
    document.getElementById("tab-settings")?.addEventListener("click", load);
    window.addEventListener("lanmap:signed-in", load);
    window.addEventListener("lanmap:langchange", () => mountOidcSettingsCard());
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
