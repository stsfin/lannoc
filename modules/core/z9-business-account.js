/* Z9 Control Center — The account of Business Mode: who is signed in, the button and window for it, and their own preferences.
   window.LanMapBusiness also holds the configuration of Business Mode for the cards in Settings. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, fetchOk, errorFrom, escapeCloses, press } = window.LanMapCore;
  const TIMEOUT = { timeoutMs: 12000 };
  const MODAL = "v34-login-modal";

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
    drawButton();
    tell(config);
  }

  // fn(config, error) runs each time the configuration was asked for; config is null as long as it has never been loaded.
  const onConfig = (fn) => { listeners.push(fn); if (answer) fn(...answer); };

  async function loadConfig() {
    try {
      setConfig((await fetchJson("/api/v34/business/config", { headers: authHeaders(), ...TIMEOUT })).config || {});
    } catch (e) {
      tell(config, e);
    }
  }

  function ssoButtonHtml(preset) {
    const [icon, text] = {
      google: [GOOGLE_SVG, t("v37SignInGoogle", "Sign in with Google")],
      entra: [MS_SVG, t("v37SignInMs", "Sign in with Microsoft")],
    }[preset || window.LanMapSso?.preset()] || ["🔑", t("v35OidcLoginBtn", "Sign in with OIDC / SSO")];
    return `<a href="/api/v35/oidc/login" class="btn" style="display:flex;align-items:center;justify-content:center;gap:8px;text-decoration:none">${icon} ${esc(text)}</a>`;
  }

  // Name, password and (once the server asks for it) the 2FA code or phone approval. prefix keeps the ids of two forms apart.
  const formHtml = (prefix) => `
    <input id="${prefix}-user" type="text" placeholder="${esc(t("v34UserPh", "Username (default: admin)"))}" autocomplete="username" />
    <input id="${prefix}-pass" type="password" placeholder="${esc(t("v34PassPh", "Password"))}" autocomplete="current-password" />
    <div id="${prefix}-phone-box" style="display:none;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);text-align:center">
      <div style="font-size:12px;font-weight:600;margin-bottom:4px">${esc(t("v37PhoneApproveTitle", "Approve this sign-in on your phone"))}</div>
      <div id="${prefix}-phone-num" style="font-size:28px;font-weight:700;letter-spacing:4px;color:var(--accent,#38bdf8);margin:4px 0"></div>
      <div class="hint" style="font-size:11px">${esc(t("v37PhoneApproveHint", "Tap this number in Z9 Companion, or enter your 6-digit authenticator code below."))}</div>
    </div>
    <input id="${prefix}-totp" type="text" inputmode="numeric" maxlength="6" placeholder="${esc(t("v37TotpCodePh", "6-digit 2FA code (if enabled)"))}" autocomplete="one-time-code" style="display:none;letter-spacing:3px;text-align:center" />
    <button type="button" class="btn primary" id="${prefix}-submit">🔐 ${esc(t("v34SignInBtn", "Sign In"))}</button>`;

  // done(token) runs after a sign-in that the server accepted.
  function wireForm(box, prefix, msg, done) {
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
        pbox.style.display = "";
      }
      ap.deadline = ap.deadline || Date.now() + Number(ap.expiresInSec || 120) * 1000;
      const deadline = ap.deadline;
      waiting = ap;
      const tick = async () => {
        if (!box.isConnected || Date.now() > deadline) {
          stopPoll();
          if (box.isConnected) msg.textContent = "❌ " + t("v37PhoneExpired", "Phone approval expired. Enter a 6-digit code or sign in again.");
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
            await signIn({ approvalId: ap.id, approvalSecret: ap.secret });
            return;
          }
          if (sdata.status === "denied") {
            stopPoll();
            msg.textContent = "❌ " + t("v37PhoneDenied", "Sign-in was declined on your phone.");
            return;
          }
          if (!sr.ok || sdata.status === "expired") {
            stopPoll();
            msg.textContent = "❌ " + t("v37PhoneExpired", "Phone approval expired. Enter a 6-digit code or sign in again.");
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
      msg.textContent = t("v24Loading", "Loading…");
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
            msg.textContent = t("v37PhoneWaiting", "Waiting for approval on your phone…");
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
    submit.addEventListener("click", () => signIn());
    for (const name of ["user", "pass", "totp"]) q(name).addEventListener("keydown", (e) => { if (e.key === "Enter") signIn(); });
  }

  // The token of a new sign-in, for this window and for later visits ("" forgets it).
  function keepToken(token) {
    try {
      if (token) localStorage.setItem("lanmap_admin_token_v1", token);
      else localStorage.removeItem("lanmap_admin_token_v1");
    } catch (_) { /* only this window then */ }
    try {
      if (token) sessionStorage.setItem("lanmap_auth_token_v1", token);
      else sessionStorage.removeItem("lanmap_auth_token_v1");
    } catch (_) { /* no storage at all */ }
    try { window.LanMapApp?.setAuthToken?.(token); } catch (_) { /* the page is loaded anew anyway */ }
  }

  const closeWindow = () => document.getElementById(MODAL)?.remove();

  function openWindow() {
    closeWindow();
    const modal = document.createElement("div");
    modal.id = MODAL;
    modal.className = "modal-backdrop open";
    const user = me?.user;
    modal.innerHTML = `
      <div class="modal-card" style="max-width:400px">
        <div class="modal-head">
          <h3>${DB_SVG} ${esc(t("v34LoginTitle", "Business Mode Account"))}</h3>
          <button type="button" class="btn xs" id="v34-login-close">✕</button>
        </div>
        <div id="v34-login-body" style="padding:14px">${user ? `
          <p style="margin:0 0 8px"><b>${esc(user.displayName)}</b> (<code>@${esc(user.username)}</code>)</p>
          <p class="hint" style="margin:0 0 8px">${esc(t("v34GroupsLbl", "Security Groups"))}: <b>${esc((user.groups || []).join(", ") || "—")}</b></p>
          <p class="hint" style="margin:0 0 12px">${esc(t("v34PermsLbl", "Permissions"))}: <code>${esc((user.permissions || []).join(", "))}</code></p>
          <button type="button" class="btn danger" id="v34-logout-btn">🚪 ${esc(t("v34SignOutBtn", "Sign Out"))}</button>` : `
          <div style="display:flex;flex-direction:column;gap:8px">
            ${formHtml("v34-in")}
            ${window.LanMapSso?.enabled() ? ssoButtonHtml() : ""}
            <div class="hint" id="v34-login-msg"></div>
          </div>`}
        </div>
      </div>`;
    document.body.appendChild(modal);
    modal.querySelector("#v34-login-close").addEventListener("click", closeWindow);
    modal.addEventListener("click", (e) => { if (e.target === modal) closeWindow(); });
    if (!user) {
      wireForm(modal, "v34-in", modal.querySelector("#v34-login-msg"), (token) => {
        if (token) keepToken(token);
        location.reload();
      });
      modal.querySelector("#v34-in-user").focus();
      return;
    }
    press(modal.querySelector("#v34-logout-btn"), async () => {
      // This browser forgets the sign-in in any case, also when the database cannot be reached.
      try { await fetchOk("/api/v34/business/logout", { method: "POST", headers: authHeaders(), body: "{}", ...TIMEOUT }); } catch (_) { /* it ends by itself */ }
      keepToken("");
      location.reload();
    });
  }
  escapeCloses(MODAL, closeWindow);

  function drawButton() {
    const bar = document.querySelector(".topbar-right") || document.getElementById("btn-auth-lock")?.parentElement;
    let btn = document.getElementById("v34-bm-user-btn");
    if (!config?.enabled) {
      btn?.remove();
      return;
    }
    if (!btn) {
      if (!bar) return;
      btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v34-bm-user-btn";
      btn.className = "btn xs";
      btn.addEventListener("click", openWindow);
      bar.prepend(btn);
    }
    const user = me?.user;
    btn.innerHTML = user
      ? `${DB_SVG} ${esc(user.username)} <span class="badge ok" style="margin-left:4px">${esc((user.groups || [])[0] || t("v34NoGroup", "No group"))}</span>`
      : `${DB_SVG} ${esc(t("v34SignInBtn", "Sign In"))}`;
    btn.title = user ? user.displayName : t("v34SignInTitle", "Sign in to Business Mode");
  }

  // Who is signed in, and their own language, date style, clock and time zone.
  async function loadMe() {
    try {
      me = await fetchJson("/api/v34/business/me", { headers: authHeaders(), ...TIMEOUT });
      drawButton();
      if (me.user) {
        // The page's settings script may not have run yet: it picks these up when it does.
        if (window.LanMapDisplayPrefs?.apply) window.LanMapDisplayPrefs.apply(me.prefs || {});
        else window.__lanmapPendingUserPrefs = me.prefs || {};
      }
    } catch (_) { /* as nobody signed in */ }
    window.LanMapDisplayPrefs?.refreshHint?.();
  }

  const saveMyPrefs = (prefs) => fetchOk("/api/v34/business/prefs", { method: "POST", headers: authHeaders(), body: JSON.stringify(prefs || {}), ...TIMEOUT });

  window.LanMapBusiness = { DB_SVG, TIMEOUT, config: () => config, setConfig, onConfig, loadConfig, getMe: () => me, saveMyPrefs, ssoButtonHtml, formHtml, wireForm };
  window.addEventListener("lanmap:langchange", drawButton);

  // The cards of the files after this one want to hear the first answer.
  function boot() {
    loadConfig();
    loadMe();
    document.getElementById("tab-settings")?.addEventListener("click", loadConfig);
    window.addEventListener("lanmap:signed-in", () => { loadConfig(); loadMe(); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else setTimeout(boot, 0);
})();
