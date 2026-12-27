/* Z9 Control Center — Mobile page (/mobile): sign-in (Admin PIN, Business Mode + 2FA, OIDC/SSO) and authenticated requests. */
(() => {
  "use strict";

  const M = window.LanMapMobile;
  const { t, ico, esc, $, setHtml, toast, errText, clearState } = M;

  let _cookieUser = "";
  const token = () => {
    try {
      return sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1") || "";
    } catch (_) { return ""; }
  };
  const authUser = () => {
    try { return sessionStorage.getItem("lanmap_auth_user_v1") || localStorage.getItem("lanmap_auth_user_v1") || _cookieUser; } catch (_) { return _cookieUser; }
  };
  const clearStoredAuth = () => {
    _cookieUser = "";
    try {
      localStorage.removeItem("lanmap_admin_token_v1");
      sessionStorage.removeItem("lanmap_auth_token_v1");
      localStorage.removeItem("lanmap_auth_user_v1");
      sessionStorage.removeItem("lanmap_auth_user_v1");
    } catch (_) {}
  };
  const isSignedIn = () => !!(token() || _cookieUser);
  const headers = () => {
    const h = { "Content-Type": "application/json" };
    const tok = token();
    if (tok) { h["X-LanMap-Token"] = tok; h["X-Admin-Token"] = tok; }
    return h;
  };
  const showAuth = () => {
    const on = isSignedIn();
    const uname = authUser();
    setHtml("m-pin-btn", ico(on ? "unlock" : "key", 13) + esc(on ? (uname || t("v69MobAdmin", "Admin")) : t("v69MobSignIn", "Sign in")));
    const btn = $("m-pin-btn");
    if (btn) btn.title = on ? t("v69MobLockTip", "Signed in. Tap to sign out.") : t("v69MobPinTip", "Sign in with an account or the Admin PIN");
  };

  async function api(url, opts = {}) {
    const hadAuth = isSignedIn();
    const r = await fetch(url, Object.assign({ headers: headers(), credentials: "same-origin" }, opts));
    const j = await r.json().catch(() => ({}));
    if (r.status === 401) {
      if (hadAuth) { clearStoredAuth(); showAuth(); }
      throw Object.assign(new Error(t("v69MobNeedPin", "Sign in first.")), { auth: true });
    }
    if (!r.ok || j.ok === false) throw new Error(errText(j, "HTTP " + r.status));
    return j;
  }
  const post = (url, body) => api(url, { method: "POST", headers: headers(), body: JSON.stringify(body || {}) });

  let _bmEnabled = false;
  let _oidcEnabled = false;
  let _oidcPreset = "";
  fetch("/api/v34/business/config").then((r) => r.json()).then((j) => { _bmEnabled = Boolean(j?.config?.enabled); }).catch(() => {});
  fetch("/api/v35/oidc/config").then((r) => r.json()).then((j) => {
    _oidcEnabled = Boolean(j?.config?.enabled);
    _oidcPreset = String(j?.config?.preset || "");
  }).catch(() => {});
  fetch("/api/v34/business/me", { headers: headers(), credentials: "same-origin" })
    .then((r) => (r.ok ? r.json() : null))
    .then((j) => {
      const u = j && j.user;
      if (u && (u.display_name || u.username)) {
        _cookieUser = String(u.display_name || u.username);
        showAuth();
      }
    }).catch(() => {});

  const openPin = () => {
    let bd = $("m-pin-modal");
    let mode = _bmEnabled ? "account" : "pin";
    const syncMode = () => {
      if (!bd) return;
      bd.querySelector("#m-tab-pin")?.classList.toggle("accent", mode === "pin");
      bd.querySelector("#m-tab-acct")?.classList.toggle("accent", mode === "account");
      bd.querySelector("#m-form-pin").style.display = mode === "pin" ? "" : "none";
      bd.querySelector("#m-form-acct").style.display = mode === "account" ? "" : "none";
      const ssoWrap = bd.querySelector("#m-sso-wrap");
      if (ssoWrap) {
        ssoWrap.style.display = (_bmEnabled && _oidcEnabled) ? "" : "none";
        const ssoBtn = bd.querySelector("#m-sso-btn");
        if (ssoBtn) {
          ssoBtn.textContent = _oidcPreset === "google"
            ? t("v37SignInGoogle", "Sign in with Google")
            : (_oidcPreset === "microsoft" ? t("v37SignInMs", "Sign in with Microsoft") : t("v35OidcLoginBtn", "Sign in with OIDC / SSO"));
        }
      }
      setTimeout(() => (mode === "account" ? $("m-acct-user") : $("m-pin-input"))?.focus(), 40);
    };
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "m-pin-modal";
      bd.style.cssText = "position:fixed;inset:0;z-index:9999;background:rgba(2,6,23,.78);display:flex;align-items:center;justify-content:center;padding:16px";
      bd.innerHTML = `
        <div style="width:100%;max-width:340px;background:var(--panel);border:1px solid var(--border);border-radius:14px;padding:16px">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px">
            <strong style="display:inline-flex;align-items:center;gap:6px;font-size:14px">${ico("key", 15)} ${esc(t("v69MobSignIn", "Sign in"))}</strong>
            <button type="button" class="btn sm" data-x>✕</button>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:12px">
            <button type="button" class="btn sm" id="m-tab-acct">${esc(t("v69MobAcctTab", "Account"))}</button>
            <button type="button" class="btn sm" id="m-tab-pin">${esc(t("v60SuAdminPin", "Admin PIN"))}</button>
          </div>
          <form id="m-form-acct" style="display:none">
            <input id="m-acct-user" class="inp" type="text" autocomplete="username" placeholder="${esc(t("v34UserPh", "Username"))}" style="margin-bottom:8px" />
            <input id="m-acct-pass" class="inp" type="password" autocomplete="current-password" placeholder="${esc(t("v34PassPh", "Password"))}" style="margin-bottom:8px" />
            <input id="m-acct-totp" class="inp" type="text" inputmode="numeric" autocomplete="one-time-code" placeholder="2FA (TOTP)" style="margin-bottom:10px;display:none" />
            <button type="submit" class="btn accent">${esc(t("v69MobSignIn", "Sign in"))}</button>
            <div id="m-sso-wrap" style="display:none;margin-top:10px;padding-top:10px;border-top:1px solid var(--border)">
              <a id="m-sso-btn" href="/api/v35/oidc/login?next=/mobile" class="btn" style="display:flex;align-items:center;justify-content:center;gap:6px;text-decoration:none">${esc(t("v35OidcLoginBtn", "Sign in with OIDC / SSO"))}</a>
            </div>
          </form>
          <form id="m-form-pin">
            <input id="m-pin-input" class="inp" type="password" autocomplete="current-password" placeholder="${esc(t("v60SuAdminPin", "Admin PIN"))}" style="margin-bottom:12px" />
            <button type="submit" class="btn accent">${esc(t("v69StUnlock", "Unlock"))}</button>
          </form>
        </div>`;
      document.body.appendChild(bd);
      const close = () => { bd.style.display = "none"; };
      bd.querySelector("[data-x]").addEventListener("click", close);
      bd.addEventListener("click", (ev) => { if (ev.target === bd) close(); });
      bd.querySelector("#m-tab-pin").addEventListener("click", () => { mode = "pin"; syncMode(); });
      bd.querySelector("#m-tab-acct").addEventListener("click", () => { mode = "account"; syncMode(); });
      bd.querySelector("#m-form-pin").addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const inp = $("m-pin-input");
        if (!inp.value) return;
        try {
          const r = await fetch("/api/auth/unlock", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pin: inp.value }) });
          const j = await r.json().catch(() => ({}));
          if (!r.ok || !j.token) throw new Error(t(j.error_key || "v69StPinWrong", j.error || "Wrong PIN.").replace("{s}", j.error_params?.s ?? ""));
          try {
            localStorage.setItem("lanmap_admin_token_v1", j.token);
            sessionStorage.setItem("lanmap_auth_token_v1", j.token);
            localStorage.removeItem("lanmap_auth_user_v1");
            sessionStorage.removeItem("lanmap_auth_user_v1");
          } catch (_) {}
          inp.value = "";
          close();
          showAuth();
          M.load();
        } catch (e) { toast("⚠ " + e.message); }
      });
      bd.querySelector("#m-form-acct").addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const uEl = $("m-acct-user"), pEl = $("m-acct-pass"), tEl = $("m-acct-totp");
        if (!uEl.value.trim() || !pEl.value) return;
        try {
          const r = await fetch("/api/v34/business/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username: uEl.value.trim(), password: pEl.value, totpCode: tEl.value.trim() }),
          });
          const j = await r.json().catch(() => ({}));
          if (j.requiresTotp && tEl) { tEl.style.display = ""; tEl.focus(); }
          if (!r.ok || !j.token) throw new Error(t(j.error_key || "", j.error || "Sign-in failed.").replace("{s}", j.error_params?.s ?? ""));
          const uname = j.user?.display_name || j.user?.username || uEl.value.trim();
          try {
            localStorage.setItem("lanmap_admin_token_v1", j.token);
            sessionStorage.setItem("lanmap_auth_token_v1", j.token);
            localStorage.setItem("lanmap_auth_user_v1", uname);
            sessionStorage.setItem("lanmap_auth_user_v1", uname);
          } catch (_) {}
          pEl.value = "";
          tEl.value = "";
          tEl.style.display = "none";
          close();
          showAuth();
          M.load();
        } catch (e) { toast("⚠ " + e.message); }
      });
    }
    bd.style.display = "flex";
    syncMode();
  };

  $("m-pin-btn")?.addEventListener("click", async () => {
    if (!isSignedIn()) { openPin(); return; }
    if (!confirm(t("v69MobLockQ", "Lock the Admin session on this phone?"))) return;
    const tok = token();
    const isAcct = Boolean(authUser());
    try {
      await fetch(isAcct ? "/api/v34/business/logout" : "/api/auth/lock", {
        method: "POST",
        credentials: "same-origin",
        headers: tok ? { "X-LanMap-Token": tok } : {},
      });
    } catch (_) {}
    clearStoredAuth();
    clearState();
    showAuth();
    M.load();
  });

  Object.assign(M, { api, post, showAuth, openPin });
})();
