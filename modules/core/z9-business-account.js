/* Z9 Control Center — Accounts, with and without Business Mode: who is signed in, the window to sign in, and their own preferences.
   window.Z9Business also holds the configuration of Business Mode for the cards in Settings. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, authHeaders, fetchJson, fetchOk, errorFrom, escapeCloses } = window.Z9Core;
  const TIMEOUT = { timeoutMs: 12000 };
  const MODAL = "v34-login-modal";
  const LOCKED = "z9_page_locked_v1";

  // SQL database cylinder
  const DB_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="var(--accent,currentColor)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-3px"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M21 16.5c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>`;
  const GOOGLE_SVG = `<svg viewBox="0 0 24 24" width="15" height="15" style="vertical-align:-2px"><path d="M21.8 12.2c0-.7-.1-1.4-.2-2H12v3.9h5.5a4.7 4.7 0 0 1-2 3.1v2.5h3.3c1.9-1.8 3-4.4 3-7.5z" fill="#4285F4"/><path d="M12 22c2.7 0 5-.9 6.7-2.4l-3.3-2.5c-.9.6-2.1 1-3.4 1-2.6 0-4.8-1.8-5.6-4.2H3v2.6A10 10 0 0 0 12 22z" fill="#34A853"/><path d="M6.4 13.9a6 6 0 0 1 0-3.8V7.5H3a10 10 0 0 0 0 9l3.4-2.6z" fill="#FBBC05"/><path d="M12 5.9c1.5 0 2.8.5 3.9 1.5l2.9-2.9A10 10 0 0 0 3 7.5l3.4 2.6C7.2 7.7 9.4 5.9 12 5.9z" fill="#EA4335"/></svg>`;
  const MS_SVG = `<svg viewBox="0 0 24 24" width="14" height="14" style="vertical-align:-2px"><rect x="2" y="2" width="9.2" height="9.2" fill="#F25022"/><rect x="12.8" y="2" width="9.2" height="9.2" fill="#7FBA00"/><rect x="2" y="12.8" width="9.2" height="9.2" fill="#00A4EF"/><rect x="12.8" y="12.8" width="9.2" height="9.2" fill="#FFB900"/></svg>`;

  let config = null; // null: not loaded from the server
  let me = null;
  let answer = null; // the last one, for a card that comes later
  const listeners = [];
  const tell = (...what) => { answer = what; listeners.forEach((fn) => fn(...what)); };

  function setConfig(cfg) {
    config = cfg || config;
    if (config?.storeApp) window.Z9Features?.load("storeapp").catch(() => {}); // its card in Settings; the next answer tries again
    tell(config);
  }

  // fn(config, error) runs each time the configuration was asked for; config is null as long as it has never been loaded.
  const onConfig = (fn) => { listeners.push(fn); if (answer) fn(...answer); };

  // For teams and agents: the Windows program of one user answers only on its own computer, and the service nobody in a public network.
  // forTeam: where Business Mode is turned on, it also recommends the versions that are made for a server.
  const LINKS = { GitHub: "https://github.com/stsfin/lannoc/releases/latest", Docker: "https://github.com/stsfin/lannoc#docker-recommended-on-linux" };
  const useServerHtml = () => `<div style="${whoCannot() ? "margin-top:6px" : "display:inline"};font-weight:600">${esc(t("bizUseServer", "For a team or a company, we strongly recommend the server installer from GitHub, which can run as a service, or the Docker version."))
    .replace(/GitHub|Docker/g, (name) => `<a href="${LINKS[name]}" target="_blank" rel="noopener" style="color:inherit;text-decoration:underline">${name}</a>`)}</div>`;
  const whoCannot = () => (config?.onlyHere && config.storeApp
    ? t("bizOnlyHereStore", "Other computers can't open this Z9, and agents on them can't connect: it answers only on this computer. To change that, turn on “{name}” in Settings → {section}.", { name: t("storeNetwork", "Let other computers connect"), section: t("commonCatSecurity", "Security & API") })
    : config?.onlyHere ? t("bizOnlyHere", "Other computers can't open this Z9, and agents on them can't connect: it answers only on this computer. To change that, run Z9-Setup from GitHub and choose “Server for the whole network”.")
      : config?.publicNetwork ? t("bizPublicNet", "Other computers can't open this Z9, and agents on them can't connect: Windows treats the network of this server as public. On the server, open Windows settings → Network & internet, choose the connection, and set it to private.") : "");
  const onlyHereHtml = (forTeam) => {
    const team = forTeam && (config?.onlyHere || config?.storeApp);
    return !whoCannot() && !team ? "" : `<div style="margin:0 0 8px;padding:8px 10px;border:1px solid #f59e0b;border-radius:8px;background:rgba(245,158,11,.10);color:var(--amber,#fbbf24);font-size:11.5px;line-height:1.45">
    ⚠️ ${esc(whoCannot())}${team ? useServerHtml() : ""}</div>`;
  };

  async function loadConfig() {
    try {
      setConfig((await fetchJson("/api/v34/business/config", { headers: authHeaders(), ...TIMEOUT })).config || {});
    } catch (e) {
      tell(config, e);
    }
  }

  function ssoButtonHtml(preset) {
    const [icon, text] = {
      google: [GOOGLE_SVG, t("cloudBakSignInGoogle", "Sign in with Google")],
      entra: [MS_SVG, t("mobAuthSignInMs", "Sign in with Microsoft")],
    }[preset || window.Z9Sso?.preset()] || ["🔑", t("mobAuthOidcLoginBtn", "Sign in with OIDC / SSO")];
    return `<a href="/api/v35/oidc/login" class="btn" style="display:flex;align-items:center;justify-content:center;gap:8px;text-decoration:none">${icon} ${esc(text)}</a>`;
  }

  // ways: what the server says before anybody has signed in, pinFor (the account whose PIN this browser may use) and phoneSignIn.
  // The PIN comes first then; data-other-ways of the window around it (single sign-on, an old Admin PIN) waits behind a button.
  const formHtml = (prefix, ways) => `
    <div id="${prefix}-pin-box" style="display:none;flex-direction:column;gap:9px">
      <div id="${prefix}-pin-who" style="display:flex;align-items:center;gap:10px" data-i18n-skip></div>
      <input id="${prefix}-pin" type="password" placeholder="${esc(t("pinTitle", "Your PIN"))}" aria-label="${esc(t("pinTitle", "Your PIN"))}" autocomplete="off" />
      <button type="button" class="btn primary" id="${prefix}-pin-open">${ico("unlock", 14)} ${esc(t("stPageUnlock", "Unlock"))}</button>
      <button type="button" class="btn" id="${prefix}-pin-other">${esc(t("pinOtherWay", "Sign in another way"))}</button>
    </div>
    <div id="${prefix}-full" style="display:flex;flex-direction:column;gap:9px">${passwordHtml(prefix)}
      ${ways?.phoneSignIn ? `<button type="button" class="btn" id="${prefix}-by-phone">${ico("tabletSmartphone", 14)} ${esc(t("pinWithPhone", "Sign in with your phone and PIN"))}</button>` : ""}
    </div>`;

  // A server from before accounts keeps its Admin PIN until an administrator signs in with an account.
  const oldPinHtml = (prefix, ways) => (!ways?.pinEnabled ? "" : `<div data-other-ways style="display:contents">
      <button type="button" class="btn" id="${prefix}-use-old">${esc(t("gateUsePin", "Sign in with the Admin PIN instead"))}</button>
      <div id="${prefix}-old-box" style="display:none;flex-direction:column;gap:9px">
        <input id="${prefix}-old" type="password" placeholder="${esc(t("gatePinPh", "Admin PIN"))}" aria-label="${esc(t("gatePinPh", "Admin PIN"))}" autocomplete="off" />
        <button type="button" class="btn primary" id="${prefix}-old-open">${ico("unlock", 14)} ${esc(t("gateUnlockBtn", "Unlock with PIN"))}</button>
      </div></div>`);

  function wireOldPin(box, prefix, msg, done, ways) {
    const q = (name) => box.querySelector(`#${prefix}-${name}`);
    q("use-old")?.addEventListener("click", (e) => {
      if (ways.moveRequired) { window.location.assign("/setup.html"); return; } // there it makes the first account
      e.currentTarget.remove();
      q("old-box").style.display = "flex";
      q("old").focus();
    });
    const open = async () => {
      const btn = q("old-open"), pin = q("old").value;
      if (btn.disabled) return;
      if (!pin.trim()) { msg.textContent = "❌ " + t("authEnterPin", "Enter your Admin PIN"); return; }
      btn.disabled = true;
      msg.textContent = t("commonLoading", "Loading…");
      try {
        await done((await fetchOk("/api/auth/unlock", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pin }), ...TIMEOUT })).token || "");
      } catch (e) {
        msg.textContent = "❌ " + trMsg(e.message);
      }
      btn.disabled = false;
    };
    q("old-open")?.addEventListener("click", open);
    q("old")?.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
  }

  // Name, password and (once the server asks for it) the 2FA code or phone approval. prefix keeps the ids of two forms apart.
  const passwordHtml = (prefix) => `
    <input id="${prefix}-user" type="text" placeholder="${esc(t("signInNamePh", "Username or email address"))}" autocomplete="username" />
    <input id="${prefix}-pass" type="password" placeholder="${esc(t("bizUserPassPh", "Password"))}" autocomplete="current-password" />
    <div id="${prefix}-phone-box" style="display:none;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);text-align:center">
      <div style="font-size:12px;font-weight:600;margin-bottom:4px">${esc(t("mobAuthPhoneApproveTitle", "Approve this sign-in on your phone"))}</div>
      <div id="${prefix}-phone-num" style="font-size:28px;font-weight:700;letter-spacing:4px;color:var(--accent,#38bdf8);margin:4px 0"></div>
      <div class="hint" id="${prefix}-phone-hint" style="font-size:11px">${esc(t("mobAuthPhoneApproveHint", "Tap this number in Z9 Companion, or enter your 6-digit authenticator code below."))}</div>
    </div>
    <input id="${prefix}-totp" type="text" inputmode="numeric" maxlength="6" placeholder="${esc(t("bizAcctTotpCodePh", "6-digit 2FA code (if enabled)"))}" autocomplete="one-time-code" style="display:none;letter-spacing:3px;text-align:center" />
    <button type="button" class="btn primary" id="${prefix}-submit">🔐 ${esc(t("bizAcctSignInBtn", "Sign In"))}</button>`;

  // done(token) runs after a sign-in that the server accepted.
  function wireForm(box, prefix, msg, done, ways) {
    const q = (name) => box.querySelector(`#${prefix}-${name}`);
    const submit = q("submit");
    let pollTimer = 0;
    let waiting = null; // the question on the phone, until it is answered or too old
    const stopPoll = () => { if (pollTimer) { clearTimeout(pollTimer); pollTimer = 0; } };
    const startPhonePoll = (ap) => {
      stopPoll();
      const pbox = q("phone-box"), pnum = q("phone-num");
      if (pbox && pnum) {
        pnum.textContent = String(ap.number || "");
        q("phone-hint").textContent = ap.noPassword
          ? t("pinPhoneHint", "Tap this number in Z9 Companion, then enter your PIN here. No question comes if the account has no paired phone or no PIN.")
          : t("mobAuthPhoneApproveHint", "Tap this number in Z9 Companion, or enter your 6-digit authenticator code below.");
        pbox.style.display = "";
      }
      ap.deadline = ap.deadline || Date.now() + Number(ap.expiresInSec || 120) * 1000;
      const deadline = ap.deadline;
      waiting = ap;
      const tick = async () => {
        if (!box.isConnected || Date.now() > deadline) {
          stopPoll();
          if (box.isConnected) msg.textContent = "❌ " + t("mobAuthPhoneExpired", "Phone approval expired. Enter a 6-digit code or sign in again.");
          return;
        }
        try {
          const sr = await fetch("/api/v34/business/login/approval-status", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: ap.id, secret: ap.secret }),
          });
          const sdata = await sr.json().catch(() => ({}));
          if (sdata.status && sdata.status !== "pending") waiting = null;
          if (sdata.status === "approved") {
            stopPoll();
            if (ap.noPassword) { showPin({ username: q("user").value.trim() }, { approvalId: ap.id, approvalSecret: ap.secret }); return; }
            await signIn({ approvalId: ap.id, approvalSecret: ap.secret });
            return;
          }
          if (sdata.status === "denied") {
            stopPoll();
            msg.textContent = "❌ " + t("mobAuthPhoneDenied", "Sign-in was declined on your phone.");
            return;
          }
          if (!sr.ok || sdata.status === "expired") {
            stopPoll();
            msg.textContent = "❌ " + t("mobAuthPhoneExpired", "Phone approval expired. Enter a 6-digit code or sign in again.");
            return;
          }
        } catch (_) { /* transient network glitch, keep polling */ }
        pollTimer = setTimeout(tick, 1500);
      };
      pollTimer = setTimeout(tick, 1500);
    };
    const signIn = async (extra = {}) => {
      if (submit.disabled) return;
      stopPoll();
      submit.disabled = true;
      msg.textContent = t("commonLoading", "Loading…");
      try {
        const r = await fetch("/api/v34/business/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            username: q("user").value.trim(),
            password: q("pass").value,
            totpCode: q("totp").value.trim(),
            ...extra,
          }),
        });
        const res = await r.json().catch(() => ({}));
        if (!r.ok) {
          if (res.requiresTotp) {
            q("totp").style.display = "";
            if (!res.signInApproval) q("totp").focus();
          }
          if (res.signInApproval?.id && res.signInApproval?.secret) {
            startPhonePoll(res.signInApproval);
            msg.textContent = t("bizAcctPhoneWaiting", "Waiting for approval on your phone…");
            submit.disabled = false;
            return;
          }
          throw errorFrom(res, r.status);
        }
        await done(res.token || "");
      } catch (e) {
        msg.textContent = "❌ " + trMsg(e.message);
        if (waiting && Date.now() < waiting.deadline) startPhonePoll(waiting); // a mistyped code does not end the question on the phone
      }
      submit.disabled = false;
    };
    // The PIN: in a browser that knows the account, or once its phone has said yes (approval).
    let approval = null;
    const others = [...box.querySelectorAll("[data-other-ways]")].map((el) => [el, el.style.display]);
    const show = (pin) => {
      q("pin-box").style.display = pin ? "flex" : "none";
      q("full").style.display = pin ? "none" : "flex";
      others.forEach(([el, was]) => { el.style.display = pin ? "none" : was; });
      q(pin ? "pin" : "user").focus();
    };
    const showPin = (who, yes = null) => {
      approval = yes;
      q("phone-box").style.display = "none";
      q("pin-who").innerHTML = `${window.Z9People.face(who, 36)}<div><b>${esc(who.displayName || who.username)}</b><div class="hint" style="margin:0">@${esc(who.username)}</div></div>`;
      msg.textContent = yes ? t("pinPhoneYes", "Your phone said yes. Enter your PIN.") : "";
      show(true);
    };
    const send = (path, body) => fetchOk(`/api/v34/business/login/${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), ...TIMEOUT });
    const openWithPin = async () => {
      const btn = q("pin-open");
      if (btn.disabled || !q("pin").value) return;
      btn.disabled = true;
      msg.textContent = t("commonLoading", "Loading…");
      try {
        await done((await send("pin", { pin: q("pin").value, ...approval })).token || "");
      } catch (e) {
        q("pin").value = "";
        if (["pinErrWrong", "failedToFetch"].includes(e.key) || !e.status) q("pin").focus();
        else show(false); // the tries are used up, or the browser does not know the account any more
        msg.textContent = "❌ " + trMsg(e.message);
      }
      btn.disabled = false;
    };
    q("pin-open").addEventListener("click", openWithPin);
    q("pin").addEventListener("keydown", (e) => { if (e.key === "Enter") openWithPin(); });
    q("pin-other").addEventListener("click", () => { msg.textContent = ""; show(false); });
    q("by-phone")?.addEventListener("click", async () => {
      stopPoll();
      msg.textContent = "";
      try {
        const ap = (await send("phone", { username: q("user").value.trim() })).signInApproval;
        startPhonePoll({ ...ap, noPassword: true });
        msg.textContent = t("bizAcctPhoneWaiting", "Waiting for approval on your phone…");
      } catch (e) {
        msg.textContent = "❌ " + trMsg(e.message);
        q("user").focus();
      }
    });
    if (ways?.pinFor) showPin(ways.pinFor);

    submit.addEventListener("click", () => signIn());
    for (const name of ["user", "pass", "totp"]) q(name).addEventListener("keydown", (e) => { if (e.key === "Enter") signIn(); });
  }

  // The token of a new sign-in, for this window and for later visits ("" forgets it).
  function keepToken(token) {
    try {
      if (token) localStorage.setItem("z9_admin_token_v1", token);
      else localStorage.removeItem("z9_admin_token_v1");
    } catch (_) { /* only this window then */ }
    try {
      if (token) sessionStorage.setItem("z9_auth_token_v1", token);
      else sessionStorage.removeItem("z9_auth_token_v1");
    } catch (_) { /* no storage at all */ }
    try { window.Z9App?.setAuthToken?.(token); } catch (_) { /* the page is loaded anew anyway */ }
  }

  const closeWindow = () => document.getElementById(MODAL)?.remove();

  // What the sign-in window may offer: asked anew each time, since the PIN ends after 30 days or five wrong ones.
  async function loadWays() {
    try { return await fetchJson("/api/v37/security/require-login", { headers: authHeaders(), ...TIMEOUT }); } catch (_) { return {}; }
  }

  // The window to sign in with an account. why: what the page was asked for when the session had ended.
  async function openSignIn(why = "") {
    if (why && document.getElementById(MODAL)) return; // several requests can end at the same moment
    const ways = await loadWays();
    if (why && document.getElementById(MODAL)) return;
    closeWindow();
    const modal = document.createElement("div");
    modal.id = MODAL;
    modal.className = "modal-backdrop open";
    modal.innerHTML = `
      <div class="modal-card" style="max-width:400px">
        <div class="modal-head">
          <h3>${ico("key", 16)} ${esc(t("bizAcctSignInBtn", "Sign In"))}</h3>
          <button type="button" class="btn xs" id="v34-login-close">✕</button>
        </div>
        <div id="v34-login-body" style="padding:14px">
          <div style="display:flex;flex-direction:column;gap:8px">
            ${formHtml("v34-in", ways)}
            ${window.Z9Sso?.enabled() ? `<div data-other-ways>${ssoButtonHtml()}</div>` : ""}
            ${oldPinHtml("v34-in", ways)}
            <button type="button" class="btn" id="v34-login-emergency" style="display:none">${esc(t("bgUse", "Use an emergency code"))}</button>
            <div class="hint" id="v34-login-msg"></div>
          </div>
        </div>
      </div>`;
    document.body.appendChild(modal);
    modal.querySelector("#v34-login-close").addEventListener("click", closeWindow);
    modal.addEventListener("click", (e) => { if (e.target === modal) closeWindow(); });
    window.Z9BreakGlass.follow(modal.querySelector("#v34-login-emergency"));
    modal.querySelector("#v34-login-emergency").addEventListener("click", () => { closeWindow(); window.Z9BreakGlass.open(); });
    const args = [modal, "v34-in", modal.querySelector("#v34-login-msg"), (token) => {
      if (token) keepToken(token);
      location.reload();
    }, ways];
    wireForm(...args);
    wireOldPin(...args);
    if (!ways.pinFor) modal.querySelector("#v34-in-user").focus();
    if (typeof why === "string" && why) modal.querySelector("#v34-login-msg").textContent = why;
  }

  async function signOut() {
    // This browser forgets the sign-in in any case, also when the database cannot be reached.
    try { await fetchOk("/api/v34/business/logout", { method: "POST", headers: authHeaders(), body: "{}", ...TIMEOUT }); } catch (_) { /* it ends by itself */ }
    keepToken("");
    location.reload();
  }
  // Ends the session, but this browser still knows the account: its PIN opens the page again.
  async function lock() {
    await fetchOk("/api/v90/account/lock", { method: "POST", headers: authHeaders(), body: "{}", ...TIMEOUT });
    keepToken("");
    try { sessionStorage.setItem(LOCKED, "1"); } catch (_) { /* the page then opens without the window */ }
    location.reload();
  }
  escapeCloses(MODAL, closeWindow);

  // Who is signed in, and their own language, date style, clock and time zone.
  async function loadMe() {
    try {
      me = await fetchJson("/api/v34/business/me", { headers: authHeaders(), ...TIMEOUT });
      if (me.user) {
        // The page's settings script may not have run yet: it picks these up when it does.
        if (window.Z9DisplayPrefs?.apply) window.Z9DisplayPrefs.apply(me.prefs || {});
        else window.__z9PendingUserPrefs = me.prefs || {};
      }
    } catch (_) { /* as nobody signed in */ }
    window.Z9DisplayPrefs?.refreshHint?.();
  }

  const saveMyPrefs = (prefs) => fetchOk("/api/v34/business/prefs", { method: "POST", headers: authHeaders(), body: JSON.stringify(prefs || {}), ...TIMEOUT });

  window.Z9Business = { onlyHereHtml, DB_SVG, TIMEOUT, config: () => config, setConfig, onConfig, loadConfig, getMe: () => me, saveMyPrefs, ssoButtonHtml, oldPinHtml, wireOldPin, formHtml, wireForm, openSignIn, signOut, lock };

  // The cards of the files after this one want to hear the first answer.
  function boot() {
    loadConfig();
    loadMe();
    let locked = false;
    try { locked = sessionStorage.getItem(LOCKED) === "1"; sessionStorage.removeItem(LOCKED); } catch (_) { /* no storage at all */ }
    if (locked) loadWays().then((w) => { if (!w.requireLogin) openSignIn(); }); // otherwise the sign-in page is there
    document.getElementById("tab-settings")?.addEventListener("click", loadConfig);
    window.addEventListener("z9:signed-in", () => { loadConfig(); loadMe(); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else setTimeout(boot, 0);
})();
