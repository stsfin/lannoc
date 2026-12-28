/* Z9 Control Center — Mobile page (/mobile): sign-in (Admin PIN, Business Mode + 2FA, OIDC/SSO) and authenticated requests. */
(() => {
  "use strict";

  const M = window.Z9Mobile;
  const { t, ico, esc, $, setHtml, toast, errText, clearState } = M;

  const token = () => {
    try {
      return sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1") || "";
    } catch (_) { return ""; }
  };
  const authUser = () => {
    try { return sessionStorage.getItem("lanmap_auth_user_v1") || localStorage.getItem("lanmap_auth_user_v1") || ""; } catch (_) { return ""; }
  };
  const clearStoredAuth = () => {
    try {
      localStorage.removeItem("lanmap_admin_token_v1");
      sessionStorage.removeItem("lanmap_auth_token_v1");
      localStorage.removeItem("lanmap_auth_user_v1");
      sessionStorage.removeItem("lanmap_auth_user_v1");
    } catch (_) {}
  };
  const isSignedIn = () => !!token();
  const headers = () => {
    const h = { "Content-Type": "application/json" };
    const tok = token();
    if (tok) { h["X-LanMap-Token"] = tok; h["X-Admin-Token"] = tok; }
    return h;
  };
  const showAuth = () => {
    const on = isSignedIn();
    const uname = authUser();
    setHtml("m-pin-btn", ico(on ? "unlock" : "key", 13) + esc(on ? (uname || t("mobAuthAdmin", "Admin")) : t("mobAuthSignIn", "Sign in")));
    const btn = $("m-pin-btn");
    if (btn) btn.title = on ? t("mobAuthLockTip", "Signed in. Tap to sign out.") : t("mobAuthPinTip", "Sign in with an account or the Admin PIN");
  };

  async function api(url, opts = {}) {
    const sent = token();
    const r = await fetch(url, Object.assign({ headers: headers(), credentials: "same-origin" }, opts));
    const j = await r.json().catch(() => ({}));
    if (r.status === 401) {
      // The session has ended: what it could see goes too. Not when somebody signed in again in the meantime.
      if (sent && sent === token()) { clearStoredAuth(); clearState(); showAuth(); M.load(); }
      throw Object.assign(new Error(t("mobNeedPin", "Sign in first.")), { auth: true });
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
            ? t("cloudBakSignInGoogle", "Sign in with Google")
            : (_oidcPreset === "microsoft" ? t("mobAuthSignInMs", "Sign in with Microsoft") : t("mobAuthOidcLoginBtn", "Sign in with OIDC / SSO"));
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
            <strong style="display:inline-flex;align-items:center;gap:6px;font-size:14px">${ico("key", 15)} ${esc(t("mobAuthSignIn", "Sign in"))}</strong>
            <button type="button" class="btn sm" data-x>✕</button>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:12px">
            <button type="button" class="btn sm" id="m-tab-acct">${esc(t("mobAuthAcctTab", "Account"))}</button>
            <button type="button" class="btn sm" id="m-tab-pin">${esc(t("stepUpSetAdminPin", "Admin PIN"))}</button>
          </div>
          <form id="m-form-acct" style="display:none">
            <input id="m-acct-user" class="inp" type="text" autocomplete="username" placeholder="${esc(t("bizUserPh", "Username"))}" style="margin-bottom:8px" />
            <input id="m-acct-pass" class="inp" type="password" autocomplete="current-password" placeholder="${esc(t("bizUserPassPh", "Password"))}" style="margin-bottom:8px" />
            <input id="m-acct-totp" class="inp" type="text" inputmode="numeric" autocomplete="one-time-code" placeholder="2FA (TOTP)" style="margin-bottom:10px;display:none" />
            <div id="m-acct-phone" style="display:none;margin-bottom:10px;padding:10px;border:1px solid var(--border);border-radius:10px;text-align:center">
              <div style="font-size:13px">${esc(t("mobAuthPhoneApproveTitle", "Approve this sign-in on your phone"))}</div>
              <b style="font-size:28px;letter-spacing:4px"></b>
              <div style="font-size:11px;color:var(--muted)">${esc(t("mobAuthPhoneApproveHint", "Tap this number in Z9 Companion, or enter your 6-digit authenticator code below."))}</div>
            </div>
            <button type="submit" class="btn accent">${esc(t("mobAuthSignIn", "Sign in"))}</button>
            <div id="m-sso-wrap" style="display:none;margin-top:10px;padding-top:10px;border-top:1px solid var(--border)">
              <a id="m-sso-btn" href="/api/v35/oidc/login?next=/mobile" class="btn" style="display:flex;align-items:center;justify-content:center;gap:6px;text-decoration:none">${esc(t("mobAuthOidcLoginBtn", "Sign in with OIDC / SSO"))}</a>
            </div>
          </form>
          <form id="m-form-pin">
            <input id="m-pin-input" class="inp" type="password" autocomplete="current-password" placeholder="${esc(t("stepUpSetAdminPin", "Admin PIN"))}" style="margin-bottom:12px" />
            <button type="submit" class="btn accent">${esc(t("stPageUnlock", "Unlock"))}</button>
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
          if (!r.ok || !j.token) throw new Error(t(j.error_key || "stPagePinWrong", j.error || "Wrong PIN.").replace("{s}", j.error_params?.s ?? ""));
          try {
            localStorage.setItem("lanmap_admin_token_v1", j.token);
            sessionStorage.setItem("lanmap_auth_token_v1", j.token);
            localStorage.removeItem("lanmap_auth_user_v1");
            sessionStorage.removeItem("lanmap_auth_user_v1");
          } catch (_) {}
          inp.value = "";
          close();
          clearState();
          showAuth();
          M.load();
        } catch (e) { toast("⚠ " + e.message); }
      });
      let poll = 0; // counts the sign-ins: only the newest one keeps asking whether the phone has answered
      const waitForPhone = async (ap) => {
        const mine = ++poll;
        const box = $("m-acct-phone");
        const until = Date.now() + Number(ap.expiresInSec || 120) * 1000;
        box.querySelector("b").textContent = String(ap.number || "");
        box.style.display = "";
        let status = "pending";
        while (status === "pending" && Date.now() < until) {
          await new Promise((ok) => setTimeout(ok, 1500));
          if (mine !== poll || bd.style.display === "none") return;
          try {
            const r = await fetch("/api/v34/business/login/approval-status", {
              method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: ap.id, secret: ap.secret }),
            });
            status = (await r.json()).status || "expired";
          } catch (_) { /* no answer this time */ }
        }
        if (mine !== poll) return;
        box.style.display = "none";
        if (status === "approved") { signIn({ approvalId: ap.id, approvalSecret: ap.secret }); return; }
        toast("⚠ " + (status === "denied" ? t("mobAuthPhoneDenied", "Sign-in was declined on your phone.")
          : t("mobAuthPhoneExpired", "Phone approval expired. Enter a 6-digit code or sign in again.")));
      };
      const signIn = async (extra) => {
        const uEl = $("m-acct-user"), pEl = $("m-acct-pass"), tEl = $("m-acct-totp");
        if (!uEl.value.trim() || !pEl.value) return;
        try {
          const r = await fetch("/api/v34/business/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username: uEl.value.trim(), password: pEl.value, totpCode: tEl.value.trim(), ...extra }),
          });
          const j = await r.json().catch(() => ({}));
          if (j.requiresTotp && tEl) { tEl.style.display = ""; if (!j.signInApproval) tEl.focus(); }
          if (j.signInApproval?.id) { waitForPhone(j.signInApproval); return; }
          if (!r.ok || !j.token) throw new Error(t(j.error_key || "", j.error || "Sign-in failed.").replace("{s}", j.error_params?.s ?? ""));
          const uname = j.user?.display_name || j.user?.username || uEl.value.trim();
          try {
            localStorage.setItem("lanmap_admin_token_v1", j.token);
            sessionStorage.setItem("lanmap_auth_token_v1", j.token);
            localStorage.setItem("lanmap_auth_user_v1", uname);
            sessionStorage.setItem("lanmap_auth_user_v1", uname);
          } catch (_) {}
          poll += 1;
          $("m-acct-phone").style.display = "none";
          pEl.value = "";
          tEl.value = "";
          tEl.style.display = "none";
          close();
          clearState();
          showAuth();
          M.load();
        } catch (e) { toast("⚠ " + e.message); }
      };
      bd.querySelector("#m-form-acct").addEventListener("submit", (ev) => { ev.preventDefault(); signIn(); });
    }
    bd.style.display = "flex";
    syncMode();
  };

  $("m-pin-btn")?.addEventListener("click", async () => {
    if (!isSignedIn()) { openPin(); return; }
    if (!confirm(t("mobAuthLockQ", "Lock the Admin session on this phone?"))) return;
    const tok = token();
    try {
      // Ends an account's session as well as the Admin PIN's, and the cookie.
      await fetch("/api/auth/lock", {
        method: "POST",
        credentials: "same-origin",
        headers: tok ? { "X-LanMap-Token": tok } : {},
      });
    } catch (_) {}
    clearStoredAuth();
    clearState();
    ["m-dev-search", "m-rmm-search", "m-calc-in", "m-tkt-subj", "m-tkt-desc"].forEach((id) => { $(id).value = ""; });
    showAuth();
    M.load();
  });

  Object.assign(M, { api, post, showAuth, openPin });
})();
