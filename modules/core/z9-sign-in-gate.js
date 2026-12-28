/* Z9 Control Center — The sign-in page over everything when the server asks for a sign-in, and the setting that turns it on. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, fetchOk, newSettingsCard, cardError, drawCard, press, say } = window.Z9Core;
  const BM = window.Z9Business;
  const ID = "settings-v37-require-login-card";
  const GATE = "v37-login-gate";
  const cardTitle = () => `🔒 ${esc(t("gateReqLoginTitle", "Require Login Screen (Private Mode)"))}`;
  let info = null; // null: not loaded from the server
  let tries = 0;

  // Why a single sign-on failed: the server sends the browser back with the key of the text.
  let ssoError = (/^#sign-in-error=(signInErr\w+)$/.exec(window.location.hash || "") || [])[1] || "";
  if (ssoError) window.history.replaceState(null, "", window.location.pathname + window.location.search);

  async function check() {
    try {
      info = await fetchJson("/api/v37/security/require-login", { headers: authHeaders(), ...BM.TIMEOUT });
    } catch (e) {
      drawSetting(e);
      // Without this answer nobody would be asked to sign in: the page stayed empty.
      if (!info && ++tries <= 5) setTimeout(check, tries * 3000);
      return;
    }
    drawSetting();
    if (info.requireLogin && !info.authenticated && !info.guest) {
      window.Z9App?.forgetCopy();
      if (info.moveRequired && !info.accountsEnabled && !window.location.hash.startsWith("#break-glass")) {
        window.location.replace("/setup.html"); // the only thing to do here is to make the first account
        return;
      }
      drawGate();
      return;
    }
    document.getElementById(GATE)?.remove();
    if (ssoError) window.Z9UI.alert(t(ssoError, ssoError));
    ssoError = "";
    if (info.choosePin) askForPin();
  }

  // Once in each window, after the server has moved from the Admin PIN to accounts.
  async function askForPin() {
    try {
      if (sessionStorage.getItem("z9_pin_asked_v1")) return;
      sessionStorage.setItem("z9_pin_asked_v1", "1");
    } catch (_) { return; }
    if (await window.Z9UI.confirm(t("pinChooseAsk", "Choose a PIN for your account? It opens a locked page and confirms risky actions, in place of your password."), { title: t("pinTitle", "Your PIN"), confirmText: t("pinChooseBtn", "Choose a PIN"), cancelText: t("pinChooseLater", "Later") })) window.Z9UserMenu.open("signin");
  }

  // Loads the page anew with the sign-in.
  function enter(token) {
    try { if (token) localStorage.setItem("z9_admin_token_v1", token); } catch (_) { /* only this window then */ }
    try {
      if (token) sessionStorage.setItem("z9_auth_token_v1", token);
      sessionStorage.setItem("z9_unlocked_admin_v1", "1");
    } catch (_) { /* no storage at all */ }
    window.location.replace(window.location.pathname + window.location.search);
  }

  const LOGO = `<svg width="42" height="42" viewBox="0 0 512 512" style="border-radius:9px" aria-hidden="true"><rect x="20" y="20" width="472" height="472" rx="112" fill="#0b1220" stroke="#1e293b" stroke-width="6"/><g fill="none" stroke="#22d3ee" stroke-width="24" stroke-linecap="round"><path d="M 98 328 A 174 174 0 0 1 324 96"/><path d="M 416 188 A 174 174 0 0 1 184 414"/></g><circle cx="378" cy="134" r="20" fill="#10b981"/><g fill="none" stroke="#ffffff" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"><path d="M 142 186 H 236 L 142 326 H 236"/><path d="M 358 228 A 42 42 0 1 0 316 270 H 358 V 228 A 42 42 0 0 0 316 186 M 358 228 V 284 A 42 42 0 0 1 316 326 H 284"/></g></svg>
    <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>`;

  const gateHtml = (accounts, pin) => `
    <div class="modal-card" style="max-width:410px;width:100%;padding:22px;box-shadow:0 24px 64px rgba(0,0,0,.55)">
      <div style="text-align:center;margin-bottom:14px">
        <div style="display:flex;align-items:center;justify-content:center;gap:10px;margin-bottom:8px">${LOGO}</div>
        <h2 style="margin:0;font-size:18px;color:var(--text)">${esc(t("gateTitle", "Z9 Control Center — Sign In Required"))}</h2>
        <p class="hint" style="margin:4px 0 0">${esc(t("gateHint", "This instance is protected. Sign in to view or manage the network."))}</p>
      </div>
      <div style="display:flex;flex-direction:column;gap:9px">
        ${accounts ? BM.formHtml("v37-g", info) : ""}
        ${info.oidcEnabled ? `<div data-other-ways>${BM.ssoButtonHtml(info.oidcPreset)}</div>` : ""}
        ${pin ? `<div data-other-ways style="display:contents">
          ${accounts ? `<button type="button" class="btn" id="v37-g-use-pin">${esc(t("gateUsePin", "Sign in with the Admin PIN instead"))}</button>` : ""}
          <div id="v37-g-pin-box" style="display:${accounts ? "none" : "flex"};flex-direction:column;gap:9px">
            <input id="v37-g-pin" type="password" placeholder="${esc(t("gatePinPh", "Admin PIN"))}" autocomplete="current-password" />
            <button type="button" class="btn primary" id="v37-g-pin-btn">🔓 ${esc(t("gateUnlockBtn", "Unlock with PIN"))}</button>
          </div></div>` : ""}
        <button type="button" class="btn" id="v37-g-emergency" style="display:none">${esc(t("bgUse", "Use an emergency code"))}</button>
        <div class="hint" id="v37-g-msg" style="text-align:center;min-height:16px">${ssoError ? `❌ ${esc(t(ssoError, ssoError))}` : ""}</div>
      </div>
    </div>`;

  function drawGate() {
    let gate = document.getElementById(GATE);
    if (!gate) {
      gate = document.createElement("div");
      gate.id = GATE;
      gate.style.cssText = "position:fixed;inset:0;z-index:99999;background:var(--bg,#0f1115);display:flex;align-items:center;justify-content:center;padding:20px";
      document.body.appendChild(gate);
    }
    const accounts = Boolean(info.accountsEnabled);
    const pin = Boolean(info.pinEnabled); // also with accounts: the only way in when their database is down
    gate.innerHTML = gateHtml(accounts, pin);
    const q = (name) => gate.querySelector(`#v37-g-${name}`);
    if (accounts) BM.wireForm(gate, "v37-g", q("msg"), enter, info);
    q("use-pin")?.addEventListener("click", (e) => {
      if (info.moveRequired) { window.location.assign("/setup.html"); return; }
      e.currentTarget.remove();
      q("pin-box").style.display = "flex";
      q("pin").focus();
    });
    window.Z9BreakGlass.follow(q("emergency"));
    q("emergency").addEventListener("click", () => window.Z9BreakGlass.open());
    if (!pin) return;
    const unlock = async () => {
      if (q("pin-btn").disabled) return;
      const typed = q("pin").value;
      if (!typed.trim()) {
        q("msg").textContent = "❌ " + t("authEnterPin", "Enter your Admin PIN");
        return;
      }
      q("pin-btn").disabled = true;
      q("msg").textContent = t("commonLoading", "Loading…");
      try {
        enter((await fetchOk("/api/auth/unlock", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pin: typed }), ...BM.TIMEOUT })).token || "");
      } catch (e) {
        q("msg").textContent = "❌ " + trMsg(e.message);
        q("pin-btn").disabled = false;
      }
    };
    q("pin-btn").addEventListener("click", unlock);
    q("pin").addEventListener("keydown", (e) => { if (e.key === "Enter") unlock(); });
  }

  // The setting; error: why its state could not be loaded.
  function drawSetting(error, fresh) {
    const card = newSettingsCard(ID, "security");
    if (!card) return;
    if (!info) {
      cardError(card, cardTitle(), error, check);
      return;
    }
    if (error) return;
    const on = Boolean(info.requireLogin);
    drawCard(card, `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${cardTitle()}</h2>
          <span class="badge ${on ? "ok" : ""}" id="v37-rl-badge">${esc(on ? t("commonTotpOn", "Enabled") : t("commonTotpOff", "Disabled"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v37-rl-save">💾 ${esc(t("commonSave", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("gateReqLoginHint", "Block all unauthenticated access and API reads behind a full-screen login gate supporting Username + Password, 2FA (TOTP), SSO (Google / Entra ID / OIDC), or Admin PIN."))}</p>
      <label class="chk" style="margin:6px 0"><input type="checkbox" id="v37-rl-en" ${on ? "checked" : ""} /><span>${esc(t("gateReqLoginEnable", "Require Sign-In to Access Z9 Control Center"))}</span></label>
      <div class="hint" id="v37-rl-msg" style="margin-top:4px">${info.canEnable ? "" : "⚠️ " + esc(t("gateReqLoginNeedAuth", "Configure Business Mode, OIDC/SSO, or an Admin PIN first to avoid lockout."))}</div>`, fresh);
    press(card.querySelector("#v37-rl-save"), async () => {
      const want = card.querySelector("#v37-rl-en").checked;
      if (!want && on && !(await window.Z9UI.confirm(t("reqLoginOffAsk", "Turn the sign-in off? Then anyone who reaches this server can see the map, the devices and their addresses."), { danger: true }))) {
        drawSetting(null, true);
        return;
      }
      say("v37-rl-msg", t("commonLoading", "Loading…"));
      try {
        await fetchOk("/api/v37/security/require-login", { method: "POST", headers: authHeaders(), body: JSON.stringify({ requireLogin: want }), ...BM.TIMEOUT });
        info.requireLogin = want;
        drawSetting(null, true);
        say("v37-rl-msg", t("commonSavedTick", "✓ Saved."));
      } catch (e) {
        say("v37-rl-msg", "❌ " + trMsg(e.message));
      }
    });
  }

  function boot() {
    check();
    // The session ended while the page was open (24 hours, another PIN, signed out elsewhere).
    let last = 0;
    window.addEventListener("z9:login-required", () => {
      if (document.getElementById(GATE) || Date.now() - last < 20000) return;
      last = Date.now();
      check();
    });
    window.addEventListener("z9:signed-in", check); // also from the PIN window or with an emergency code
    document.getElementById("tab-settings")?.addEventListener("click", () => { if (!document.getElementById(GATE)) check(); });
  }

  window.addEventListener("z9:langchange", () => { if (info) drawSetting(); });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else setTimeout(boot, 0);
})();
