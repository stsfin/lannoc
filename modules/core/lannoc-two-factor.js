/* Z9 Control Center — Two-factor sign-in (Settings): makes the secret for an authenticator app, checks its first code, turns 2FA off. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, fetchOk, newSettingsCard, cardError, drawCard, press, say } = window.LanMapCore;
  const BM = window.LanMapBusiness;
  const ID = "settings-v37-totp-card";
  const MSG = "v37-totp-msg";
  const title = () => `🛡️ ${esc(t("v37TotpTitle", "Two-Factor Authentication (TOTP 2FA)"))}`;
  let status = null; // null: not loaded from the server
  let made = null; // a new secret whose first code has not been checked yet: {secret, otpauthUri}

  function secretHtml(res) {
    const qr = window.LanMapCore.qrSvg(res.otpauthUri || "", 168);
    return `
      <div style="margin-top:8px;padding:10px;border:1px solid var(--border);border-radius:8px;display:flex;gap:14px;align-items:flex-start;flex-wrap:wrap">
        ${qr ? `<div id="v37-totp-qr" style="flex-shrink:0;border-radius:8px;overflow:hidden;line-height:0;background:#fff">${qr}</div>` : ""}
        <div style="flex:1;min-width:200px">
          <div class="hint" style="margin-bottom:4px">${esc(t("v37TotpSecretLbl", "Secret Key (add to Authenticator app):"))}</div>
          <code id="v37-totp-secret" style="display:block;font-size:13px;letter-spacing:2px;margin-bottom:6px;user-select:all">${esc(res.secret)}</code>
          <div class="hint" style="margin-bottom:6px;word-break:break-all"><code id="v37-totp-uri" style="font-size:10.5px">${esc(res.otpauthUri)}</code></div>
          <div class="v24-row">
            <input id="v37-totp-verify-in" type="text" inputmode="numeric" maxlength="6" placeholder="123456" autocomplete="one-time-code" style="width:120px;text-align:center;letter-spacing:2px" />
            <button type="button" class="btn xs primary" id="v37-totp-verify-btn">✅ ${esc(t("v37TotpVerifyBtn", "Verify & Enable"))}</button>
          </div>
        </div>
      </div>`;
  }

  const post = (what, body) => fetchOk(`/api/v37/totp/${what}`, { method: "POST", headers: authHeaders(), body: JSON.stringify(body), ...BM.TIMEOUT });

  function draw(fresh) {
    const card = newSettingsCard(ID, "security");
    if (!card || !status) return;
    const { enabled, available, own, username } = status;
    const usable = available !== false;
    drawCard(card, `
      <div class="settings-card-head">
        <h2>${title()}</h2>
        <span class="badge ${enabled ? "ok" : ""}">${available ? `${esc(username)} · ` : ""}${esc(enabled ? t("v37TotpOn", "Enabled") : t("v37TotpOff", "Disabled"))}</span>
      </div>
      <p class="hint">${esc(t("v37TotpHint", "Protect Business Mode accounts with RFC 6238 6-digit TOTP codes (Google Authenticator, Bitwarden, 1Password, Authy — zero external dependencies)."))}</p>
      ${usable ? `
        <div class="v24-row">
          ${enabled && own ? `<input id="v37-totp-now" type="text" inputmode="numeric" maxlength="6" placeholder="${esc(t("totpCodeNowPh", "Current 2FA code"))}" autocomplete="one-time-code" style="width:170px;text-align:center" />` : ""}
          <button type="button" class="btn xs primary" id="v37-totp-setup">🔑 ${esc(t("v37TotpSetupBtn", "Generate 2FA Secret"))}</button>
          ${enabled ? `<button type="button" class="btn xs danger" id="v37-totp-disable">✕ ${esc(t("v37TotpDisableBtn", "Disable 2FA"))}</button>` : ""}
        </div>
        ${made ? secretHtml(made) : ""}` : `<div class="hint">⚠️ ${esc(t("totpErrNeedsBm", "2FA protects the accounts of Business Mode. Turn Business Mode on first."))}</div>`}
      <div class="hint" id="${MSG}" style="margin-top:6px"></div>`, fresh);
    const code = () => card.querySelector("#v37-totp-now")?.value.trim() || "";
    // Runs a step, draws the card anew and says how it went.
    const step = (id, run) => press(card.querySelector(id), async () => {
      say(MSG, t("v24Loading", "Loading…"));
      try { say(MSG, await run() || ""); } catch (e) { say(MSG, "❌ " + trMsg(e.message)); }
    });
    step("#v37-totp-setup", async () => {
      made = await post("setup", { code: code() });
      draw(true);
    });
    step("#v37-totp-verify-btn", async () => {
      await post("enable", { code: card.querySelector("#v37-totp-verify-in").value.trim() });
      made = null;
      await load(true);
      window.dispatchEvent(new Event("lanmap:accounts-changed"));
      return `✅ ${t("v37TotpOn", "Enabled")}`;
    });
    step("#v37-totp-disable", async () => {
      if (!(await window.LanMapUI.confirm(t("twoFactorOffAsk", "Turn off 2FA for {name}? The password alone is then enough to sign in.", { name: username || "" }), { danger: true }))) return;
      await post("disable", { code: code() });
      made = null;
      await load(true);
      window.dispatchEvent(new Event("lanmap:accounts-changed"));
    });
  }

  async function load(fresh) {
    try {
      status = await fetchJson("/api/v37/totp/status", { headers: authHeaders(), ...BM.TIMEOUT });
    } catch (e) {
      const card = !status && newSettingsCard(ID, "security");
      if (card) cardError(card, title(), e, () => load());
      return;
    }
    if (!fresh && document.getElementById(MSG) && document.getElementById(ID).contains(document.activeElement)) return; // somebody is typing
    const said = document.getElementById(MSG)?.textContent;
    draw(fresh === true);
    if (said) say(MSG, said);
  }

  function boot() {
    load();
    document.getElementById("tab-settings")?.addEventListener("click", () => load());
    window.addEventListener("lanmap:signed-in", () => load());
    window.addEventListener("lanmap:accounts-changed", () => load());
  }

  window.addEventListener("lanmap:langchange", () => draw());
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else setTimeout(boot, 0);
})();
