/* Z9 Control Center — Mobile page (/mobile): sign-in (Admin PIN, Business Mode + 2FA, OIDC/SSO) and authenticated requests. */
(() => {
  "use strict";

  const M = window.Z9Mobile;
  const { t, ico, esc, $, setHtml, toast, errText, clearState } = M;

  const token = () => {
    try {
      return sessionStorage.getItem("z9_auth_token_v1") || localStorage.getItem("z9_admin_token_v1") || "";
    } catch (_) { return ""; }
  };
  const authUser = () => {
    try { return sessionStorage.getItem("z9_auth_user_v1") || localStorage.getItem("z9_auth_user_v1") || ""; } catch (_) { return ""; }
  };
  const clearStoredAuth = () => {
    try {
      localStorage.removeItem("z9_admin_token_v1");
      sessionStorage.removeItem("z9_auth_token_v1");
      localStorage.removeItem("z9_auth_user_v1");
      sessionStorage.removeItem("z9_auth_user_v1");
    } catch (_) {}
  };
  const isSignedIn = () => !!token();
  const headers = () => {
    const h = { "Content-Type": "application/json" };
    const tok = token();
    if (tok) { h["X-Z9-Token"] = tok; h["X-Admin-Token"] = tok; }
    return h;
  };
  const showAuth = () => {
    const on = isSignedIn();
    const uname = authUser();
    setHtml("m-pin-btn", ico(on ? "unlock" : "key", 13) + esc(on ? (uname || t("mobAuthAdmin", "Admin")) : t("mobAuthSignIn", "Sign in")));
    const btn = $("m-pin-btn");
    if (btn) btn.title = on ? t("userMenuSignOutBtn", "Sign Out") : t("mobAuthSignIn", "Sign in");
  };

  async function api(url, opts = {}) {
    const sent = token();
    const r = await fetch(url, Object.assign({ headers: headers(), credentials: "same-origin" }, opts));
    const j = await r.json().catch(() => ({}));
    if (r.status === 401) {
      // The session has ended: what it could see goes too. Not when somebody signed in again in the meantime.
      if (sent && sent === token()) { clearStoredAuth(); clearState(); showAuth(); M.load(); }
      throw Object.assign(new Error(t("authLoginRequired", "Sign-in required")), { auth: true });
    }
    if (!r.ok || j.ok === false) throw new Error(errText(j, "HTTP " + r.status));
    return j;
  }
  const post = (url, body) => api(url, { method: "POST", headers: headers(), body: JSON.stringify(body || {}) });

  let _accounts = false;
  let _adminPin = false; // a server from before accounts, until an administrator signs in with one
  let _move = false; // the Admin PIN is only good for making the first account, on the setup page
  let _oidcEnabled = false;
  let _oidcPreset = "";
  let _pinFor = null; // the account whose PIN this browser may use
  let _phoneSignIn = false;
  // Inside Z9 Companion the phone is already there: the app makes this page known, and the PIN alone is enough.
  const inApp = document.documentElement.classList.contains("embedded");
  const askWays = () => fetch("/api/v37/security/require-login").then((r) => r.json()).then((j) => { // answers before anybody has signed in
    _accounts = Boolean(j?.accountsEnabled);
    _adminPin = Boolean(j?.pinEnabled);
    _move = Boolean(j?.moveRequired);
    _oidcEnabled = Boolean(j?.oidcEnabled);
    _oidcPreset = String(j?.oidcPreset || "");
    _pinFor = j?.pinFor || null;
    _phoneSignIn = Boolean(j?.phoneSignIn) && !inApp;
  }).catch(() => {});
  askWays().then(() => { if (inApp && _pinFor && !isSignedIn()) openPin(); });

  const openPin = async () => {
    await askWays(); // the PIN ends after 30 days or five wrong ones
    if (_move && !_accounts) { location.assign("/setup.html"); return; }
    let bd = $("m-pin-modal");
    let mode = "account";
    const syncMode = () => {
      if (!bd) return;
      bd.querySelector("#m-tab-pin")?.classList.toggle("accent", mode === "pin");
      bd.querySelector("#m-tab-acct")?.classList.toggle("accent", mode === "account");
      bd.querySelector("#m-tab-acct").parentElement.style.display = _adminPin ? "grid" : "none"; // nothing to choose from
      bd.querySelector("#m-form-pin").style.display = mode === "pin" ? "" : "none";
      bd.querySelector("#m-form-acct").style.display = mode === "account" ? "" : "none";
      const ssoWrap = bd.querySelector("#m-sso-wrap");
      if (ssoWrap) {
        ssoWrap.style.display = _oidcEnabled ? "" : "none";
        const ssoBtn = bd.querySelector("#m-sso-btn");
        if (ssoBtn) {
          ssoBtn.textContent = _oidcPreset === "google"
            ? t("cloudBakSignInGoogle", "Sign in with Google")
            : (_oidcPreset === "entra" ? t("mobAuthSignInMs", "Sign in with Microsoft") : t("mobAuthOidcLoginBtn", "Sign in with OIDC / SSO"));
        }
      }
      showOwnPin(_pinFor);
      bd.querySelector("#m-acct-by-phone").style.display = _phoneSignIn ? "" : "none";
      setTimeout(() => (mode === "account" && _pinFor ? $("m-own-pin") : mode === "account" ? $("m-acct-user") : $("m-pin-input"))?.focus(), 40);
    };
    // The own PIN in place of the password; approval: the yes of the paired phone in a browser that does not know the account.
    let approval = null;
    const showOwnPin = (who, yes = null) => {
      approval = yes;
      $("m-own-pin-box").style.display = who ? "" : "none";
      $("m-acct-full").style.display = who ? "none" : "";
      if (who) $("m-own-pin-who").textContent = who.displayName || who.username;
    };
    const signedIn = (j, fallback) => {
      const uname = j.user?.displayName || j.user?.username || fallback;
      try {
        localStorage.setItem("z9_admin_token_v1", j.token);
        sessionStorage.setItem("z9_auth_token_v1", j.token);
        localStorage.setItem("z9_auth_user_v1", uname);
        sessionStorage.setItem("z9_auth_user_v1", uname);
      } catch (_) {}
      bd.style.display = "none";
      clearState();
      showAuth();
      M.load();
    };
    const ask = async (path, body) => {
      const r = await fetch(`/api/v34/business/login/${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw Object.assign(new Error(errText(j, "HTTP " + r.status)), { key: j.error_key });
      return j;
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
            <button type="button" class="btn sm" id="m-tab-pin">${esc(t("gatePinPh", "Admin PIN"))}</button>
          </div>
          <form id="m-form-acct" style="display:none">
            <div id="m-own-pin-box" style="display:none">
              <b id="m-own-pin-who" style="display:block;margin-bottom:8px"></b>
              <input id="m-own-pin" class="inp" type="password" autocomplete="off" placeholder="${esc(t("pinTitle", "Your PIN"))}" aria-label="${esc(t("pinTitle", "Your PIN"))}" style="margin-bottom:10px" />
              <button type="submit" class="btn accent">${esc(t("stPageUnlock", "Unlock"))}</button>
              <button type="button" class="btn" id="m-own-pin-other" style="margin-top:8px">${esc(t("pinOtherWay", "Sign in another way"))}</button>
            </div>
            <div id="m-acct-full">
            <input id="m-acct-user" class="inp" type="text" autocomplete="username" placeholder="${esc(t("signInNamePh", "Username or email address"))}" style="margin-bottom:8px" />
            <input id="m-acct-pass" class="inp" type="password" autocomplete="current-password" placeholder="${esc(t("bizUserPassPh", "Password"))}" style="margin-bottom:8px" />
            <input id="m-acct-totp" class="inp" type="text" inputmode="numeric" autocomplete="one-time-code" placeholder="2FA (TOTP)" style="margin-bottom:10px;display:none" />
            <div id="m-acct-phone" style="display:none;margin-bottom:10px;padding:10px;border:1px solid var(--border);border-radius:10px;text-align:center">
              <div style="font-size:13px">${esc(t("mobAuthPhoneApproveTitle", "Approve this sign-in on your phone"))}</div>
              <b style="font-size:28px;letter-spacing:4px"></b>
              <div id="m-acct-phone-hint" style="font-size:11px;color:var(--muted)">${esc(t("mobAuthPhoneApproveHint", "Tap this number in Z9 Companion, or enter your 6-digit authenticator code below."))}</div>
            </div>
            <button type="submit" class="btn accent">${esc(t("mobAuthSignIn", "Sign in"))}</button>
            <button type="button" class="btn" id="m-acct-by-phone" style="margin-top:8px">${esc(t("pinWithPhone", "Sign in with your phone and PIN"))}</button>
            <div id="m-sso-wrap" style="display:none;margin-top:10px;padding-top:10px;border-top:1px solid var(--border)">
              <a id="m-sso-btn" href="/api/v35/oidc/login?next=/mobile" class="btn" style="display:flex;align-items:center;justify-content:center;gap:6px;text-decoration:none">${esc(t("mobAuthOidcLoginBtn", "Sign in with OIDC / SSO"))}</a>
            </div>
            </div>
          </form>
          <form id="m-form-pin">
            <input id="m-pin-input" class="inp" type="password" autocomplete="current-password" placeholder="${esc(t("gatePinPh", "Admin PIN"))}" style="margin-bottom:12px" />
            <button type="submit" class="btn accent">${esc(t("stPageUnlock", "Unlock"))}</button>
          </form>
        </div>`;
      document.body.appendChild(bd);
      const close = () => { bd.style.display = "none"; };
      bd.querySelector("[data-x]").addEventListener("click", close);
      bd.addEventListener("click", (ev) => { if (ev.target === bd) close(); });
      bd.querySelector("#m-tab-pin").addEventListener("click", () => { if (_move) { location.assign("/setup.html"); return; } mode = "pin"; syncMode(); });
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
            localStorage.setItem("z9_admin_token_v1", j.token);
            sessionStorage.setItem("z9_auth_token_v1", j.token);
            localStorage.removeItem("z9_auth_user_v1");
            sessionStorage.removeItem("z9_auth_user_v1");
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
        $("m-acct-phone-hint").textContent = ap.noPassword
          ? t("pinPhoneHint", "Tap this number in Z9 Companion, then enter your PIN here. No question comes if the account has no paired phone or no PIN.")
          : t("mobAuthPhoneApproveHint", "Tap this number in Z9 Companion, or enter your 6-digit authenticator code below.");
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
        if (status === "approved" && ap.noPassword) {
          showOwnPin({ username: $("m-acct-user").value.trim() }, { approvalId: ap.id, approvalSecret: ap.secret });
          $("m-own-pin").focus();
          return;
        }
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
          poll += 1;
          $("m-acct-phone").style.display = "none";
          pEl.value = "";
          tEl.value = "";
          tEl.style.display = "none";
          signedIn(j, uEl.value.trim());
        } catch (e) { toast("⚠ " + e.message); }
      };
      const openWithPin = async () => {
        const inp = $("m-own-pin");
        if (!inp.value) return;
        try { signedIn(await ask("pin", { pin: inp.value, ...approval }), ""); } catch (e) {
          if (e.key && e.key !== "pinErrWrong") showOwnPin(null);
          toast("⚠ " + e.message);
        }
        inp.value = "";
      };
      bd.querySelector("#m-own-pin-other").addEventListener("click", () => { showOwnPin(null); $("m-acct-user").focus(); });
      bd.querySelector("#m-acct-by-phone").addEventListener("click", async () => {
        try { waitForPhone({ ...(await ask("phone", { username: $("m-acct-user").value.trim() })).signInApproval, noPassword: true }); } catch (e) { toast("⚠ " + e.message); }
      });
      bd.querySelector("#m-form-acct").addEventListener("submit", (ev) => {
        ev.preventDefault();
        if ($("m-own-pin-box").style.display === "none") signIn(); else openWithPin();
      });
    }
    bd.style.display = "flex";
    syncMode();
  };

  $("m-pin-btn")?.addEventListener("click", async () => {
    if (!isSignedIn()) { openPin(); return; }
    if (!confirm(t("mobAuthLockQ", "Lock the session on this phone?"))) return;
    const tok = token();
    try {
      // Ends the session and the cookie.
      await fetch("/api/auth/lock", {
        method: "POST",
        credentials: "same-origin",
        headers: tok ? { "X-Z9-Token": tok } : {},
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
