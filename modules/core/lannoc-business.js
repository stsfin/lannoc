/* Z9 Control Center — A window that compares PostgreSQL with the built-in SQLite, for whoever has to choose one. */
(() => {
  "use strict";

  const { t, esc, openModal } = window.LanMapCore;

  const boxHtml = ({ border, back, color }, name, pros, cons) => `
    <div style="padding:12px;border:1px solid ${border};border-radius:10px;background:${back};font-size:12.5px;line-height:1.5">
      <div style="font-weight:700;margin-bottom:6px;color:${color}">${name}</div>
      <div><b>✅ ${esc(t("v43DbPros", "Pros"))}:</b> ${esc(pros)}</div>
      <div style="margin-top:4px"><b>⚠️ ${esc(t("v43DbCons", "Cons"))}:</b> ${esc(cons)}</div>
    </div>`;

  function open() {
    const m = openModal("v43-db-compare-modal", `❓ ${esc(t("v43DbCmpTitle", "PostgreSQL vs. Bundled SQLite — Pros & Cons"))}`,
      boxHtml({ border: "#22c55e", back: "rgba(34,197,94,.07)", color: "#16a34a" }, `🐘 ${esc(t("v43BmOptPg", "PostgreSQL (External SQL — Recommended)"))}`,
        t("v43DbPgPros", "True multi-host / Docker / Kubernetes concurrency, high write throughput, accessible over the network, enterprise backups & replication, ideal for teams and production."),
        t("v43DbPgCons", "Requires running or hosting an external PostgreSQL server."))
      + boxHtml({ border: "#f59e0b", back: "rgba(245,158,11,.07)", color: "#d97706" }, `📦 ${esc(t("v43BmOptSqlite", "Bundled SQLite (Windows / RDS Fallback)"))}`,
        t("v43DbSqPros", "Zero setup (bundled with Z9 Control Center), single database file, full RBAC, sessions, audit log, and optimistic locking on a single Windows or RDS host."),
        t("v43DbSqCons", "Single-host file locking only (WAL mode is not safe over SMB/NFS network shares), lower concurrent write throughput, not intended for multi-node or high-availability deployments.")));
    m.style.zIndex = "10050"; // also over the setup wizard
  }

  window.LanMapDatabaseCompare = { open };
})();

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
  const listeners = [];

  function setConfig(cfg) {
    config = cfg || config;
    drawButton();
    listeners.forEach((fn) => fn(config));
  }

  // fn(config, error) runs each time the configuration was asked for; config is null as long as it has never been loaded.
  const onConfig = (fn) => { listeners.push(fn); };

  async function loadConfig() {
    try {
      setConfig((await fetchJson("/api/v34/business/config", { headers: authHeaders(), ...TIMEOUT })).config || {});
    } catch (e) {
      listeners.forEach((fn) => fn(config, e));
    }
  }

  function ssoButtonHtml(preset) {
    const [icon, text] = {
      google: [GOOGLE_SVG, t("v37SignInGoogle", "Sign in with Google")],
      entra: [MS_SVG, t("v37SignInMs", "Sign in with Microsoft")],
    }[preset || window.LanMapSso?.preset()] || ["🔑", t("v35OidcLoginBtn", "Sign in with OIDC / SSO")];
    return `<a href="/api/v35/oidc/login" class="btn" style="display:flex;align-items:center;justify-content:center;gap:8px;text-decoration:none">${icon} ${esc(text)}</a>`;
  }

  // Name, password and (once the server asks for it) the 2FA code. prefix keeps the ids of two forms apart.
  const formHtml = (prefix) => `
    <input id="${prefix}-user" type="text" placeholder="${esc(t("v34UserPh", "Username (default: admin)"))}" autocomplete="username" />
    <input id="${prefix}-pass" type="password" placeholder="${esc(t("v34PassPh", "Password"))}" autocomplete="current-password" />
    <input id="${prefix}-totp" type="text" inputmode="numeric" maxlength="6" placeholder="${esc(t("v37TotpCodePh", "6-digit 2FA code (if enabled)"))}" autocomplete="one-time-code" style="display:none;letter-spacing:3px;text-align:center" />
    <button type="button" class="btn primary" id="${prefix}-submit">🔐 ${esc(t("v34SignInBtn", "Sign In"))}</button>`;

  // done(token) runs after a sign-in that the server accepted.
  function wireForm(box, prefix, msg, done) {
    const q = (name) => box.querySelector(`#${prefix}-${name}`);
    const submit = q("submit");
    const signIn = async () => {
      if (submit.disabled) return;
      submit.disabled = true;
      msg.textContent = t("v24Loading", "Loading…");
      try {
        const r = await fetch("/api/v34/business/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username: q("user").value.trim(), password: q("pass").value, totpCode: q("totp").value.trim() }),
        });
        const res = await r.json().catch(() => ({}));
        if (!r.ok) {
          if (res.requiresTotp) {
            q("totp").style.display = "";
            q("totp").focus();
          }
          throw errorFrom(res, r.status);
        }
        await done(res.token || "");
      } catch (e) {
        msg.textContent = "❌ " + trMsg(e.message);
      }
      submit.disabled = false;
    };
    submit.addEventListener("click", signIn);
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

/* Z9 Control Center — Business Mode (Settings): the SQL database with the map, accounts and audit log. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchOk, newSettingsCard, cardError, dbTlsOf, say } = window.LanMapCore;
  const BM = window.LanMapBusiness;
  const ID = "settings-v34-pg-card";
  const MSG = "v34-pg-msg";
  const title = () => `${BM.DB_SVG} ${esc(t("v34PgTitle", "Business Mode — SQL Multi-User Backend"))}`;
  const EXAMPLES = {
    postgresql: "postgresql://user:pass@192.168.0.10:5432/lanmap?sslmode=prefer",
    mysql: "mysql://user:pass@192.168.0.10:3306/lanmap",
    mssql: "mssql://sa:pass@192.168.0.10:1433/lanmap",
    sqlite: "sqlite://business.db",
  };
  const FIELDS = ["v34-bm-en", "v34-db-engine", "v34-pg-ttl", "v34-pg-dsn", "v34-db-tls"];
  const BUTTONS = ["v34-pg-save", "v34-pg-test", "v34-pg-migrate"];
  const el = (id) => document.getElementById(id);
  const readOnly = () => Boolean(window.LanMapViewLock?.isReadOnly?.() || document.body.classList.contains("readonly-mode"));

  let typed = false; // somebody has changed a field and not saved it
  let busy = false;

  const engineOf = (cfg) => (EXAMPLES[cfg.engine] ? cfg.engine : "postgresql");
  const engines = () => [
    ["postgresql", "🐘", t("v43BmOptPg", "PostgreSQL (External SQL — Recommended)")],
    ["mysql", "🐬", t("v44BmOptMysql", "MySQL / MariaDB (External SQL)")],
    ["mssql", "🗄️", t("v44BmOptMssql", "Microsoft SQL Server (MSSQL)")],
    ["sqlite", "📦", t("v43BmOptSqlite", "Bundled SQLite (Windows / RDS Fallback)")],
  ];
  const tlsModes = (engine) => [
    ["prefer", t("bmTlsAuto", "Automatic"), t("bmTlsHintAuto", "Encrypts only when the server asks for it, as MySQL 8 does. PostgreSQL and MariaDB stay unencrypted.")],
    ["require", t("bmTlsRequire", "Encrypted"), t("bmTlsHintRequire", "Requires TLS encryption without checking the server certificate.")],
    ["verify-full", t("bmTlsVerify", "Encrypted (check certificate)"), t("bmTlsHintVerify", "Requires TLS encryption and verifies the server certificate and hostname.")],
    ["disable", t("bmTlsDisable", "Never encrypted"), t("bmTlsHintDisable", "Sends traffic unencrypted. Only use on a trusted local link.")],
  ].filter(([mode]) => engine !== "mssql" || mode === "require" || mode === "verify-full");

  const showTlsHint = () => say("v34-db-tls-hint", tlsModes("").find(([mode]) => mode === el("v34-db-tls").value)?.[2] || "");

  // Fits the rows of the form to the picked engine.
  function showEngine(engine, tls) {
    const own = engine === "sqlite";
    el("v34-sqlite-warn").style.display = own ? "block" : "none";
    el("v34-pg-dsn-row").style.display = own ? "none" : "flex";
    el("v34-db-tls-row").style.display = own ? "none" : "flex";
    el("v34-pg-test").style.display = own ? "none" : "";
    const modes = tlsModes(engine);
    el("v34-db-tls").innerHTML = modes.map(([mode, name]) => `<option value="${mode}">${esc(name)}</option>`).join("");
    el("v34-db-tls").value = modes.some(([mode]) => mode === tls) ? tls : modes[0][0];
    showTlsHint();
  }

  const values = () => ({ enabled: el("v34-bm-en").checked, dsn: el("v34-pg-dsn").value.trim(), tlsMode: el("v34-db-tls").value, sessionTtlHours: Number(el("v34-pg-ttl").value || 24) });

  function draw(cfg) {
    const card = newSettingsCard(ID, "business");
    if (!card) return;
    const engine = engineOf(cfg);
    const badge = !cfg.enabled ? t("notConfiguredLabel", "Not Configured") : { sqlite: "SQLite", mysql: "MySQL", mssql: "MSSQL" }[engine] || t("v37TotpOn", "Enabled");
    const placeholder = cfg.hasDsn ? t("v34DsnSavedPh", "{dsn} (saved; type a new one to replace it)", { dsn: cfg.dsnMasked || "••••" }) : EXAMPLES[engine];
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${title()}</h2>
          <span class="badge ${cfg.enabled ? "ok" : ""}" id="v34-pg-badge">${esc(badge)}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v34-pg-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v34-pg-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v34PgHint", "Keeps the map, sign-ins, user groups and audit log in an SQL database (PostgreSQL, MySQL/MariaDB, MSSQL or the built-in SQLite), so several people can work at the same time without overwriting each other's changes."))}</p>
      <label class="chk" style="margin:4px 0 8px">
        <input type="checkbox" id="v34-bm-en" ${cfg.enabled ? "checked" : ""} />
        <span>${esc(t("v34PgEnable", "Enable Business Mode (SQL-Backed Multi-User)"))}</span>
      </label>
      <div class="v24-row" style="margin-bottom:6px">
        <select id="v34-db-engine" class="btn xs" style="min-width:260px">${engines().map(([id, icon, name]) => `<option value="${id}" ${id === engine ? "selected" : ""}>${icon} ${esc(name)}</option>`).join("")}</select>
        <button type="button" class="btn xs" id="v34-db-help" title="${esc(t("v43DbCmpTitle", "PostgreSQL vs. Bundled SQLite — Pros & Cons"))}">❓</button>
        <input id="v34-pg-ttl" type="number" min="1" max="720" value="${esc(cfg.sessionTtlHours || 24)}" title="${esc(t("v34TtlLbl", "How long a sign-in lasts (hours)"))}" style="width:74px" />
      </div>
      <div id="v34-sqlite-warn" style="margin:0 0 8px;padding:8px 10px;border:1px solid #f59e0b;border-radius:8px;background:rgba(245,158,11,.10);color:var(--amber,#fbbf24);font-size:11.5px;line-height:1.45">
        ⚠️ ${esc(t("v43SqliteWarn", "External SQL server (PostgreSQL) is strongly recommended for production and multi-host deployments. Bundled SQLite (WAL mode) is intended as a zero-setup fallback for single-host Windows / RDS environments."))}
      </div>
      <div class="v24-row" id="v34-pg-dsn-row">
        <input id="v34-pg-dsn" type="password" autocomplete="off" value="${engine === "sqlite" ? esc(cfg.dsnMasked || EXAMPLES.sqlite) : ""}" placeholder="${esc(placeholder)}" style="flex:1;min-width:240px" />
      </div>
      <div class="v24-row" id="v34-db-tls-row" style="margin-top:6px;align-items:center;gap:8px;flex-wrap:wrap">
        <label style="display:inline-flex;align-items:center;gap:6px;font-size:12px">
          <span class="hint">${esc(t("bmTlsLabel", "Encryption:"))}</span>
          <select id="v34-db-tls" class="btn xs" style="width:auto"></select>
        </label>
        <span id="v34-db-tls-hint" class="hint" style="font-size:11.5px"></span>
      </div>
      <div class="v24-row" style="margin-top:8px">
        <button type="button" class="btn xs" id="v34-pg-migrate">🗄 ${esc(t("v34MigrateBtn", "Init Schema & Migrate JSON → SQL"))}</button>
      </div>
      <div class="hint" id="${MSG}" style="margin-top:6px"></div>`;
    card.dataset.loaded = "1";
    typed = false;
    showEngine(engine, cfg.tlsMode);
    for (const id of FIELDS) el(id).addEventListener("input", () => { typed = true; });
    el("v34-db-help").addEventListener("click", () => window.LanMapDatabaseCompare.open());
    el("v34-db-tls").addEventListener("change", showTlsHint);
    el("v34-pg-dsn").addEventListener("input", (e) => {
      const mode = dbTlsOf(e.target.value);
      if (mode) showEngine(el("v34-db-engine").value, mode);
    });
    el("v34-db-engine").addEventListener("change", (e) => {
      const now = e.target.value;
      const dsn = el("v34-pg-dsn");
      if (now === "sqlite") dsn.value = EXAMPLES.sqlite;
      else if (/^sqlite:/i.test(dsn.value.trim())) dsn.value = "";
      dsn.placeholder = now === engine ? placeholder : EXAMPLES[now];
      showEngine(now, el("v34-db-tls").value);
    });
    action("v34-pg-test", test);
    action("v34-pg-save", save);
    action("v34-pg-migrate", migrate);
    lock();
  }

  // What a button does; its answer goes to the message line. No other button of the card works meanwhile.
  const action = (id, run) => el(id).addEventListener("click", async () => {
    busy = true;
    lock();
    say(MSG, t("v24Loading", "Loading…"));
    let text;
    try { text = await run(); } catch (e) { text = "❌ " + trMsg(e.message); }
    busy = false;
    lock();
    say(MSG, text);
  });

  const post = (what, body) => fetchOk(`/api/v34/business/${what}`, { method: "POST", headers: authHeaders(), body: JSON.stringify(body) });

  async function test() {
    const { dsn, tlsMode } = values();
    const res = await post("test", { dsn, tlsMode });
    return `✅ ${res.database || "SQL"} — ${(res.version || "").split(",")[0]}`;
  }

  async function save() {
    const res = await post("config", values());
    typed = false;
    BM.setConfig(res.config);
    draw(res.config);
    return t("v24SavedOk", "✓ Saved.");
  }

  async function migrate() {
    if (!(await window.LanMapUI.confirm(t("migrateAsk", "Write this map into the database? It replaces the map that is there now; earlier versions stay in the database.")))) return "";
    const { dsn, tlsMode } = values();
    const res = await post("migrate", { dsn, tlsMode });
    window.dispatchEvent(new Event("lanmap:accounts-changed"));
    // The password only comes when this run created the admin account: shown once, never stored in clear.
    return `✅ ${t("v34MigratedOk", "Schema ready & topology migrated")} (v${res.version}).`
      + (res.defaultPassword ? " " + t("v34MigrateAdminPw", "Sign in as {user} with the password {pw}. It is shown only once: note it down, or set your own under Users & Security Groups.", { user: res.defaultUser, pw: res.defaultPassword }) : "");
  }

  // Without administrator rights the card can only be read.
  function lock() {
    if (!el("v34-bm-en")) return;
    const ro = readOnly();
    const why = ro ? t("authLockedTitle", "Admin PIN is locked — click to enter PIN and unlock") : "";
    for (const id of [...FIELDS, ...BUTTONS]) el(id).disabled = ro || (busy && BUTTONS.includes(id));
    const label = el("v34-bm-en").closest("label");
    label.style.opacity = ro ? "0.6" : "";
    label.style.cursor = ro ? "not-allowed" : "";
    label.title = why;
  }

  BM.onConfig((cfg, error) => {
    if (cfg) {
      if (!typed && !busy) {
        const said = el(MSG)?.textContent; // it may be the password that is shown only once
        draw(cfg);
        if (said) say(MSG, said);
      }
      return;
    }
    const card = newSettingsCard(ID, "business");
    if (card) cardError(card, title(), error, () => BM.loadConfig());
  });

  window.addEventListener("lanmap:langchange", () => {
    const cfg = BM.config();
    if (!cfg || busy || !el("v34-bm-en")) return;
    const kept = typed && values();
    const engine = el("v34-db-engine").value;
    draw(cfg);
    if (!kept) return;
    el("v34-bm-en").checked = kept.enabled;
    el("v34-db-engine").value = engine;
    el("v34-pg-dsn").value = kept.dsn;
    el("v34-pg-ttl").value = kept.sessionTtlHours;
    showEngine(engine, kept.tlsMode);
    typed = true;
  });
  new MutationObserver(lock).observe(document.body, { attributes: true, attributeFilter: ["class"] });
})();

/* Z9 Control Center — Accounts and security groups of Business Mode (Settings). */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, authHeaders, fetchJson, fetchOk, newSettingsCard, drawCard, askDelete, say, press } = window.LanMapCore;
  const BM = window.LanMapBusiness;
  const ID = "settings-v34-users-card";
  const PERMISSIONS = ["map:read", "map:write", "devices:power", "ansible:run", "settings:write", "users:manage", "audit:read"];
  const el = (id) => document.getElementById(id);
  const post = (url, body) => fetchOk(url, { method: "POST", headers: authHeaders(), body: JSON.stringify(body), ...BM.TIMEOUT });
  let asked = 0;

  const ROW = "display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08)";
  const editBtn = (cls, name) => `<button type="button" class="btn xs ${cls}" data-name="${esc(name)}" title="${esc(t("v74RoleEdit", "Edit"))}">${ico("edit", 13)}</button>`;
  const deleteBtn = (cls, id, name) => `<button type="button" class="btn xs danger ${cls}" data-id="${esc(id)}" data-name="${esc(name)}" title="${esc(t("v24DelBtn", "Delete"))}">${ico("trash", 13)}</button>`;

  function userRow(u, groups) {
    const names = (u.groupIds || []).map((id) => groups.find((g) => g.id === id)?.name || id).join(", ");
    return `<div style="${ROW}">
      <span><b>${esc(u.username)}</b> (${esc(u.display_name || "")}) · <span class="badge">${esc(names || t("v34NoGroup", "No group"))}</span>${u.is_active ? "" : ` <span class="badge">${esc(t("v37TotpOff", "Disabled"))}</span>`}${u.twoFactor ? ` <span class="badge ok">2FA</span>` : ""}</span>
      <span style="display:flex;gap:4px;flex-shrink:0">
        ${editBtn("v34-u-edit", u.username)}
        ${u.twoFactor && u.username !== BM.getMe()?.user?.username ? `<button type="button" class="btn xs v34-u-2fa" data-name="${esc(u.username)}">${esc(t("v37TotpDisableBtn", "Disable 2FA"))}</button>` : ""}
        ${u.username !== "admin" ? deleteBtn("v34-u-del", u.id, u.username) : ""}
      </span>
    </div>`;
  }

  function drawUsers(box, { users = [], groups = [], adminHasDefaultPassword }, fresh) {
    drawCard(box, `
      ${adminHasDefaultPassword ? `<div class="hint" style="color:#f59e0b;margin-bottom:8px">⚠️ ${esc(t("v34AdminDefaultPwWarn", "The admin account still has the old default password \"admin\". Signing in with it is refused: enter admin and a new password below and save."))}</div>` : ""}
      <div style="font-weight:700;margin-bottom:4px">${esc(t("v34AddUserLbl", "Add / Update User"))}</div>
      <div class="v24-row" style="margin-bottom:6px">
        <input id="v34-nu-name" type="text" placeholder="${esc(t("v34UserPh", "Username"))}" autocomplete="off" style="width:120px" />
        <input id="v34-nu-disp" type="text" placeholder="${esc(t("v34DispPh", "Display Name"))}" style="width:130px" />
        <input id="v34-nu-pass" type="password" placeholder="${esc(t("v34PassPh", "Password"))}" autocomplete="new-password" style="width:120px" />
        <button type="button" class="btn xs primary" id="v34-nu-save">＋ ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:6px">
        ${groups.map((g) => `<label class="chk" style="margin:0"><input type="checkbox" class="v34-u-grp" id="v34-u-grp-${esc(g.id)}" value="${esc(g.id)}" /><span>${esc(g.name)}</span></label>`).join("")}
      </div>
      <label class="chk" style="margin:0 0 6px"><input type="checkbox" id="v34-nu-active" checked /><span>${esc(t("v34ActiveLbl", "The account is on"))}</span></label>
      <div class="hint" id="v34-nu-msg" style="margin-bottom:10px"></div>
      <div style="font-weight:700;margin-bottom:4px">${esc(t("v34UsersListLbl", "Accounts"))} (${users.length})</div>
      <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:10px">${users.map((u) => userRow(u, groups)).join("")}</div>`, fresh);

    // Saving writes the groups that are ticked, so an existing account is shown with its own first.
    const showUser = (name) => {
      const u = users.find((x) => x.username === String(name || "").trim());
      el("v34-nu-pass").placeholder = u ? t("v34PwKeepPh", "New password (empty: no change)") : t("v34PassPh", "Password");
      if (!u) return;
      el("v34-nu-name").value = u.username;
      el("v34-nu-disp").value = u.display_name || "";
      el("v34-nu-active").checked = Boolean(u.is_active);
      box.querySelectorAll(".v34-u-grp").forEach((cb) => { cb.checked = (u.groupIds || []).includes(Number(cb.value)); });
    };
    el("v34-nu-name").addEventListener("change", (e) => showUser(e.target.value));
    box.querySelectorAll(".v34-u-edit").forEach((b) => b.addEventListener("click", () => {
      showUser(b.dataset.name);
      el("v34-nu-pass").focus();
    }));
    button(el("v34-nu-save"), "v34-nu-msg", async () => {
      await post("/api/v34/business/users", {
        username: el("v34-nu-name").value.trim(),
        displayName: el("v34-nu-disp").value.trim(),
        password: el("v34-nu-pass").value,
        groupIds: [...box.querySelectorAll(".v34-u-grp:checked")].map((cb) => Number(cb.value)),
        isActive: el("v34-nu-active").checked,
      });
      await load({ users: true });
      say("v34-nu-msg", t("v24SavedOk", "✓ Saved."));
    });
    box.querySelectorAll(".v34-u-2fa").forEach((b) => button(b, "v34-nu-msg", async () => {
      if (!(await window.LanMapUI.confirm(t("twoFactorOffAsk", "Turn off 2FA for {name}? The password alone is then enough to sign in.", { name: b.dataset.name }), { danger: true }))) return;
      await post("/api/v37/totp/disable", { username: b.dataset.name });
      await load();
    }));
    box.querySelectorAll(".v34-u-del").forEach((b) => button(b, "v34-nu-msg", async () => {
      if (!(await window.LanMapUI.confirm(t("v34DelConfirm", "Delete the account {name}? It is signed out everywhere at once.", { name: b.dataset.name }), { danger: true }))) return;
      await post("/api/v34/business/users/delete", { id: Number(b.dataset.id) });
      await load();
    }));
  }

  function drawGroups(box, { groups = [] }, fresh) {
    drawCard(box, `
      <div style="font-weight:700;margin-bottom:4px">${esc(t("v34GroupsLbl", "Security Groups"))} (${groups.length})</div>
      <div style="font-weight:600;font-size:11.5px;margin-bottom:4px">${esc(t("v34AddGroupLbl", "Add / Update Security Group"))}</div>
      <div class="v24-row" style="margin-bottom:6px">
        <input id="v34-ng-name" type="text" placeholder="${esc(t("v34GroupNamePh", "Group name"))}" style="width:140px" />
        <input id="v34-ng-desc" type="text" placeholder="${esc(t("v34GroupDescPh", "Description"))}" style="width:180px" />
        <button type="button" class="btn xs primary" id="v34-ng-save">＋ ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px">
        ${PERMISSIONS.map((p) => `<label class="chk" style="margin:0;font-size:11.5px"><input type="checkbox" class="v34-g-perm" id="v34-g-perm-${p.replace(":", "-")}" value="${p}" ${p === "map:read" ? "checked" : ""} /><code>${p}</code></label>`).join("")}
      </div>
      <div class="hint" id="v34-ng-msg" style="margin-bottom:8px"></div>
      <div style="display:flex;flex-direction:column;gap:4px">
        ${groups.map((g) => `<div style="${ROW};font-size:11.5px">
          <span><b>${esc(g.name)}</b>${g.description ? ` <span class="hint">(${esc(g.description)})</span>` : ""} — <code>${esc((g.permissions || []).join(", "))}</code></span>
          <span style="display:flex;gap:4px;flex-shrink:0">${editBtn("v34-g-edit", g.name)}${g.name !== "Administrators" ? deleteBtn("v34-g-del", g.id, g.name) : ""}</span>
        </div>`).join("")}
      </div>`, fresh);

    // Saving writes the ticked permissions, so an existing group is shown with its own first.
    const showGroup = (name) => {
      const g = groups.find((x) => x.name === String(name || "").trim());
      if (!g) return;
      el("v34-ng-name").value = g.name;
      el("v34-ng-desc").value = g.description || "";
      box.querySelectorAll(".v34-g-perm").forEach((cb) => { cb.checked = (g.permissions || []).includes(cb.value); });
    };
    el("v34-ng-name").addEventListener("change", (e) => showGroup(e.target.value));
    box.querySelectorAll(".v34-g-edit").forEach((b) => b.addEventListener("click", () => {
      showGroup(b.dataset.name);
      el("v34-ng-name").focus();
    }));
    button(el("v34-ng-save"), "v34-ng-msg", async () => {
      await post("/api/v34/business/groups", {
        name: el("v34-ng-name").value.trim(),
        description: el("v34-ng-desc").value.trim(),
        permissions: [...box.querySelectorAll(".v34-g-perm:checked")].map((cb) => cb.value),
      });
      await load({ groups: true });
      say("v34-ng-msg", t("v34GroupSaved", "✓ Security group saved."));
    });
    box.querySelectorAll(".v34-g-del").forEach((b) => button(b, "v34-ng-msg", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      await post("/api/v34/business/groups/delete", { id: Number(b.dataset.id) });
      await load();
    }));
  }

  const button = (btn, msgId, run) => press(btn, async () => {
    say(msgId, "");
    try { await run(); } catch (e) { say(msgId, "❌ " + trMsg(e.message)); }
  });

  // fresh: which of the two forms was just saved and may be emptied.
  async function load(fresh = {}) {
    const body = el("v34-ug-body");
    if (!body) return;
    const mine = ++asked;
    if (!BM.config()?.hasDsn) {
      body.textContent = t("v34ConfigureFirst", "Configure & save your PostgreSQL URL above, then click Init Schema & Migrate.");
      return;
    }
    let data;
    try {
      data = await fetchJson("/api/v34/business/users", { headers: authHeaders(), ...BM.TIMEOUT });
    } catch (e) {
      if (mine !== asked) return;
      if (el("v34-ug-users")) say("v34-nu-msg", "❌ " + trMsg(e.message));
      else body.innerHTML = `<span style="color:#f87171">❌ ${esc(trMsg(e.message))}</span>`;
      return;
    }
    if (mine !== asked) return;
    if (!el("v34-ug-users")) body.innerHTML = `<div id="v34-ug-users"></div><div id="v34-ug-groups"></div>`;
    drawUsers(el("v34-ug-users"), data, fresh.users);
    drawGroups(el("v34-ug-groups"), data, fresh.groups);
  }

  function mount() {
    const card = newSettingsCard(ID, "business");
    if (!card) return;
    if (!el("v34-ug-body")) {
      card.innerHTML = `
        <div class="settings-card-head"><h2 id="v34-ug-title"></h2><button type="button" class="btn xs" id="v34-ug-refresh">🔄</button></div>
        <div id="v34-ug-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>`;
      press(el("v34-ug-refresh"), () => load());
    }
    say("v34-ug-title", `👥 ${t("v34UsersTitle", "Users & Security Groups (RBAC)")}`);
    load();
  }

  BM.onConfig((cfg) => { if (cfg) mount(); });
  window.addEventListener("lanmap:accounts-changed", () => load());
  window.addEventListener("lanmap:langchange", () => { if (el("v34-ug-body")) mount(); });
})();

/* Z9 Control Center — Who is signed in to Business Mode, and its audit log (Settings). */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, fetchOk, newSettingsCard, press, say } = window.LanMapCore;
  const BM = window.LanMapBusiness;
  const ID = "settings-v34-audit-card";
  const el = (id) => document.getElementById(id);
  const when = (ts) => window.LanMapI18n.formatDateTime(ts) || String(ts || "");
  let asked = 0;

  async function load() {
    const body = el("v34-sa-body");
    if (!body) return;
    const mine = ++asked;
    if (!BM.config()?.hasDsn) {
      body.textContent = t("v34ConfigureFirst", "Configure & save your PostgreSQL URL above, then click Init Schema & Migrate.");
      return;
    }
    let data;
    try {
      data = await fetchJson("/api/v34/business/sessions", { headers: authHeaders(), ...BM.TIMEOUT });
    } catch (e) {
      if (mine === asked) body.innerHTML = `<span style="color:#f87171">❌ ${esc(trMsg(e.message))}</span>`;
      return;
    }
    if (mine !== asked) return;
    const { sessions = [], audit = [] } = data;
    body.innerHTML = `
      <div style="font-weight:700;margin-bottom:4px">${esc(t("v34ActiveSessLbl", "Active Sessions"))} (${sessions.length})</div>
      <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:10px;max-height:160px;overflow:auto">
        ${sessions.map((s) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08);font-size:11px">
          <span><b>${esc(s.username)}</b> · ${esc(s.ip_addr || "—")} · ${esc(when(s.created_at))} · <code>${esc(s.token_prefix)}…</code></span>
          <button type="button" class="btn xs v34-s-rev" data-pfx="${esc(s.token_prefix)}" data-name="${esc(s.username)}">${esc(t("v34RevokeBtn", "Revoke"))}</button>
        </div>`).join("") || `<div class="hint">—</div>`}
      </div>
      <div style="font-weight:700;margin-bottom:4px">${esc(t("v34AuditLbl", "Recent Audit Log"))}</div>
      <div style="display:flex;flex-direction:column;gap:3px;max-height:190px;overflow:auto;font-size:11px">
        ${audit.map((a) => `<div style="padding:3px 6px;border-radius:4px;background:rgba(148,163,184,.06)"><b>${esc(a.username)}</b> · <code>${esc(a.action)}</code> ${esc(a.target || "")} <span class="hint">${esc(when(a.ts))}</span></div>`).join("") || `<div class="hint">—</div>`}
      </div>`;
    body.querySelectorAll(".v34-s-rev").forEach((b) => press(b, async () => {
      if (!(await window.LanMapUI.confirm(t("sessionRevokeAsk", "End this sign-in of {name}? They have to sign in again on that device.", { name: b.dataset.name }), { danger: true }))) return;
      await fetchOk("/api/v34/business/sessions/revoke", { method: "POST", headers: authHeaders(), body: JSON.stringify({ tokenPrefix: b.dataset.pfx }), ...BM.TIMEOUT });
      await load();
    }));
  }

  function mount() {
    const card = newSettingsCard(ID, "business");
    if (!card) return;
    if (!el("v34-sa-body")) {
      card.innerHTML = `
        <div class="settings-card-head"><h2 id="v34-sa-title"></h2><button type="button" class="btn xs" id="v34-sa-refresh">🔄</button></div>
        <div id="v34-sa-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>`;
      press(el("v34-sa-refresh"), load);
    }
    say("v34-sa-title", `🛡️ ${t("v34SessionsTitle", "Active Sessions & Audit Log")}`);
    load();
  }

  BM.onConfig((cfg) => { if (cfg) mount(); });
  window.addEventListener("lanmap:accounts-changed", load);
  window.addEventListener("lanmap:langchange", () => { if (el("v34-sa-body")) mount(); });
})();

/* Z9 Control Center — The sign-in page over everything when the server asks for a sign-in, and the setting that turns it on. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, fetchOk, newSettingsCard, cardError, drawCard, press, say } = window.LanMapCore;
  const BM = window.LanMapBusiness;
  const ID = "settings-v37-require-login-card";
  const GATE = "v37-login-gate";
  const cardTitle = () => `🔒 ${esc(t("v37ReqLoginTitle", "Require Login Screen (Private Mode)"))}`;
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
      drawGate();
      return;
    }
    document.getElementById(GATE)?.remove();
    if (ssoError) window.LanMapUI.alert(t(ssoError, ssoError));
    ssoError = "";
  }

  // Loads the page anew with the sign-in.
  function enter(token) {
    try { if (token) localStorage.setItem("lanmap_admin_token_v1", token); } catch (_) { /* only this window then */ }
    try {
      if (token) sessionStorage.setItem("lanmap_auth_token_v1", token);
      sessionStorage.setItem("lanmap_unlocked_admin_v1", "1");
    } catch (_) { /* no storage at all */ }
    window.location.replace(window.location.pathname + window.location.search);
  }

  const LOGO = `<svg width="42" height="42" viewBox="0 0 512 512" style="border-radius:9px" aria-hidden="true"><rect x="20" y="20" width="472" height="472" rx="112" fill="#0b1220" stroke="#1e293b" stroke-width="6"/><g fill="none" stroke="#22d3ee" stroke-width="24" stroke-linecap="round"><path d="M 98 328 A 174 174 0 0 1 324 96"/><path d="M 416 188 A 174 174 0 0 1 184 414"/></g><circle cx="378" cy="134" r="20" fill="#10b981"/><g fill="none" stroke="#ffffff" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"><path d="M 142 186 H 236 L 142 326 H 236"/><path d="M 358 228 A 42 42 0 1 0 316 270 H 358 V 228 A 42 42 0 0 0 316 186 M 358 228 V 284 A 42 42 0 0 1 316 326 H 284"/></g></svg>
    <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>`;

  const gateHtml = (accounts, pin) => `
    <div class="modal-card" style="max-width:410px;width:100%;padding:22px;box-shadow:0 24px 64px rgba(0,0,0,.55)">
      <div style="text-align:center;margin-bottom:14px">
        <div style="display:flex;align-items:center;justify-content:center;gap:10px;margin-bottom:8px">${LOGO}</div>
        <h2 style="margin:0;font-size:18px;color:var(--text)">${esc(t("v37GateTitle", "Z9 Control Center — Sign In Required"))}</h2>
        <p class="hint" style="margin:4px 0 0">${esc(t("v37GateHint", "This instance is protected. Sign in to view or manage the network."))}</p>
      </div>
      <div style="display:flex;flex-direction:column;gap:9px">
        ${accounts ? BM.formHtml("v37-g") : ""}
        ${info.oidcEnabled ? BM.ssoButtonHtml(info.oidcPreset) : ""}
        ${pin ? `
          ${accounts ? `<button type="button" class="btn" id="v37-g-use-pin">${esc(t("gateUsePin", "Sign in with the Admin PIN instead"))}</button>` : ""}
          <div id="v37-g-pin-box" style="display:${accounts ? "none" : "flex"};flex-direction:column;gap:9px">
            <input id="v37-g-pin" type="password" placeholder="${esc(t("v37GatePinPh", "Admin PIN"))}" autocomplete="current-password" />
            <button type="button" class="btn primary" id="v37-g-pin-btn">🔓 ${esc(t("v37GateUnlockBtn", "Unlock with PIN"))}</button>
          </div>` : ""}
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
    const accounts = Boolean(info.businessEnabled);
    const pin = Boolean(info.pinEnabled); // also with accounts: the only way in when their database is down
    gate.innerHTML = gateHtml(accounts, pin);
    const q = (name) => gate.querySelector(`#v37-g-${name}`);
    if (accounts) BM.wireForm(gate, "v37-g", q("msg"), enter);
    q("use-pin")?.addEventListener("click", (e) => {
      e.currentTarget.remove();
      q("pin-box").style.display = "flex";
      q("pin").focus();
    });
    window.LanNocBreakGlass.follow(q("emergency"));
    q("emergency").addEventListener("click", () => window.LanNocBreakGlass.open());
    if (!pin) return;
    const unlock = async () => {
      if (q("pin-btn").disabled) return;
      const typed = q("pin").value;
      if (!typed.trim()) {
        q("msg").textContent = "❌ " + t("authEnterPin", "Enter your Admin PIN");
        return;
      }
      q("pin-btn").disabled = true;
      q("msg").textContent = t("v24Loading", "Loading…");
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
          <span class="badge ${on ? "ok" : ""}" id="v37-rl-badge">${esc(on ? t("v37TotpOn", "Enabled") : t("v37TotpOff", "Disabled"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v37-rl-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v37ReqLoginHint", "Block all unauthenticated access and API reads behind a full-screen login gate supporting Username + Password, 2FA (TOTP), SSO (Google / Entra ID / OIDC), or Admin PIN."))}</p>
      <label class="chk" style="margin:6px 0"><input type="checkbox" id="v37-rl-en" ${on ? "checked" : ""} /><span>${esc(t("v37ReqLoginEnable", "Require Sign-In to Access Z9 Control Center"))}</span></label>
      <div class="hint" id="v37-rl-msg" style="margin-top:4px">${info.canEnable ? "" : "⚠️ " + esc(t("v37ReqLoginNeedAuth", "Configure Business Mode, OIDC/SSO, or an Admin PIN first to avoid lockout."))}</div>`, fresh);
    press(card.querySelector("#v37-rl-save"), async () => {
      const want = card.querySelector("#v37-rl-en").checked;
      if (!want && on && !(await window.LanMapUI.confirm(t("reqLoginOffAsk", "Turn the sign-in off? Then anyone who reaches this server can see the map, the devices and their addresses."), { danger: true }))) {
        drawSetting(null, true);
        return;
      }
      say("v37-rl-msg", t("v24Loading", "Loading…"));
      try {
        await fetchOk("/api/v37/security/require-login", { method: "POST", headers: authHeaders(), body: JSON.stringify({ requireLogin: want }), ...BM.TIMEOUT });
        info.requireLogin = want;
        drawSetting(null, true);
        say("v37-rl-msg", t("v24SavedOk", "✓ Saved."));
      } catch (e) {
        say("v37-rl-msg", "❌ " + trMsg(e.message));
      }
    });
  }

  function boot() {
    check();
    // The session ended while the page was open (24 hours, another PIN, signed out elsewhere).
    let last = 0;
    window.addEventListener("lanmap:login-required", () => {
      if (document.getElementById(GATE) || Date.now() - last < 20000) return;
      last = Date.now();
      check();
    });
    window.addEventListener("lanmap:signed-in", check); // also from the PIN window or with an emergency code
    document.getElementById("tab-settings")?.addEventListener("click", () => { if (!document.getElementById(GATE)) check(); });
  }

  window.addEventListener("lanmap:langchange", () => { if (info) drawSetting(); });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else setTimeout(boot, 0);
})();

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
