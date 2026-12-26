/* Z9 Control Center v3.4.0 — Business Mode UI (PostgreSQL Multi-User, Security Groups, Sessions & Audit Log) */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // Themed SQL Database Cylinder SVG Icon
  const PG_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="var(--accent,currentColor)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-3px"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M21 16.5c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>`;

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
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
      const guest = new URLSearchParams(window.location.search).get("guest");
      if (guest) h["X-Guest-Token"] = guest;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), 12000) : null;
    try {
      const r = await fetch(url, ctrl ? Object.assign({ signal: ctrl.signal }, opts || {}) : opts);
      const txt = await r.text();
      let j = null;
      try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
      if (!r.ok) throw window.LanMapCore.errorFrom(j, r.status);
      return j || {};
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  function openDbCompareModal() {
    let m = document.getElementById("v43-db-compare-modal");
    if (!m) {
      m = document.createElement("div");
      m.id = "v43-db-compare-modal";
      m.className = "modal-backdrop";
      m.style.cssText = "position:fixed;inset:0;z-index:10050;background:rgba(2,6,23,.74);display:flex;align-items:center;justify-content:center;padding:16px";
      m.addEventListener("click", (e) => { if (e.target === m) m.remove(); });
      document.body.appendChild(m);
    }
    m.innerHTML = `
      <div class="modal-card" style="max-width:640px;width:100%;max-height:86vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>❓ ${esc(t("v43DbCmpTitle", "PostgreSQL vs. Bundled SQLite — Pros & Cons"))}</h3>
          <button type="button" class="btn xs" data-close="1">✕</button>
        </div>
        <div style="padding:14px 16px;overflow:auto;display:grid;gap:12px;font-size:12.5px;line-height:1.5">
          <div style="padding:12px;border:1px solid #22c55e;border-radius:10px;background:rgba(34,197,94,.07)">
            <div style="font-weight:700;margin-bottom:6px;color:#4ade80">🐘 ${esc(t("v43BmOptPg", "PostgreSQL (External SQL — Recommended)"))}</div>
            <div><b>✅ ${esc(t("v43DbPros", "Pros"))}:</b> ${esc(t("v43DbPgPros", "True multi-host / Docker / Kubernetes concurrency, high write throughput, accessible over the network, enterprise backups & replication, ideal for teams and production."))}</div>
            <div style="margin-top:4px"><b>⚠️ ${esc(t("v43DbCons", "Cons"))}:</b> ${esc(t("v43DbPgCons", "Requires running or hosting an external PostgreSQL server."))}</div>
          </div>
          <div style="padding:12px;border:1px solid #f59e0b;border-radius:10px;background:rgba(245,158,11,.07)">
            <div style="font-weight:700;margin-bottom:6px;color:#fbbf24">📦 ${esc(t("v43BmOptSqlite", "Bundled SQLite (Windows / RDS Fallback)"))}</div>
            <div><b>✅ ${esc(t("v43DbPros", "Pros"))}:</b> ${esc(t("v43DbSqPros", "Zero setup (bundled with Z9 Control Center), single database file, full RBAC, sessions, audit log, and optimistic locking on a single Windows or RDS host."))}</div>
            <div style="margin-top:4px"><b>⚠️ ${esc(t("v43DbCons", "Cons"))}:</b> ${esc(t("v43DbSqCons", "Single-host file locking only (WAL mode is not safe over SMB/NFS network shares), lower concurrent write throughput, not intended for multi-node or high-availability deployments."))}</div>
          </div>
        </div>
      </div>`;
    m.querySelector("[data-close]")?.addEventListener("click", () => m.remove());
  }

  let _cfg = null;
  let _me = null;

  // ── 1. Topbar User Badge & Login Modal ────────────────────────────────────
  function renderTopbarUserBadge() {
    const bar = document.querySelector(".topbar-right") || document.getElementById("btn-auth-lock")?.parentElement;
    if (!bar) return;
    let btn = document.getElementById("v34-bm-user-btn");
    if (!_cfg?.enabled) {
      if (btn) btn.style.display = "none";
      return;
    }
    if (!btn) {
      btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v34-bm-user-btn";
      btn.className = "btn xs";
      btn.addEventListener("click", openLoginModal);
      bar.prepend(btn);
    }
    btn.style.display = "";
    if (_me?.user) {
      btn.innerHTML = `${PG_SVG} ${esc(_me.user.username)} <span class="badge ok" style="margin-left:4px">${esc((_me.user.groups || [])[0] || t("v34NoGroup", "No group"))}</span>`;
      btn.title = _me.user.displayName;
    } else {
      btn.innerHTML = `${PG_SVG} ${esc(t("v34SignInBtn", "Sign In"))}`;
      btn.title = t("v34SignInTitle", "Sign in to Business Mode");
    }
  }

  const GOOGLE_SVG = `<svg viewBox="0 0 24 24" width="15" height="15" style="vertical-align:-2px"><path d="M21.8 12.2c0-.7-.1-1.4-.2-2H12v3.9h5.5a4.7 4.7 0 0 1-2 3.1v2.5h3.3c1.9-1.8 3-4.4 3-7.5z" fill="#4285F4"/><path d="M12 22c2.7 0 5-.9 6.7-2.4l-3.3-2.5c-.9.6-2.1 1-3.4 1-2.6 0-4.8-1.8-5.6-4.2H3v2.6A10 10 0 0 0 12 22z" fill="#34A853"/><path d="M6.4 13.9a6 6 0 0 1 0-3.8V7.5H3a10 10 0 0 0 0 9l3.4-2.6z" fill="#FBBC05"/><path d="M12 5.9c1.5 0 2.8.5 3.9 1.5l2.9-2.9A10 10 0 0 0 3 7.5l3.4 2.6C7.2 7.7 9.4 5.9 12 5.9z" fill="#EA4335"/></svg>`;
  const MS_SVG = `<svg viewBox="0 0 24 24" width="14" height="14" style="vertical-align:-2px"><rect x="2" y="2" width="9.2" height="9.2" fill="#F25022"/><rect x="12.8" y="2" width="9.2" height="9.2" fill="#7FBA00"/><rect x="2" y="12.8" width="9.2" height="9.2" fill="#00A4EF"/><rect x="12.8" y="12.8" width="9.2" height="9.2" fill="#FFB900"/></svg>`;

  function ssoLoginButtonHtml(preset) {
    const p = String(preset || window.LanMapSso?.preset() || "custom");
    if (p === "google") {
      return `<a href="/api/v35/oidc/login" class="btn" style="display:flex;align-items:center;justify-content:center;gap:8px;text-decoration:none">${GOOGLE_SVG} ${esc(t("v37SignInGoogle", "Sign in with Google"))}</a>`;
    }
    if (p === "entra") {
      return `<a href="/api/v35/oidc/login" class="btn" style="display:flex;align-items:center;justify-content:center;gap:8px;text-decoration:none">${MS_SVG} ${esc(t("v37SignInMs", "Sign in with Microsoft"))}</a>`;
    }
    return `<a href="/api/v35/oidc/login" class="btn" style="display:flex;align-items:center;justify-content:center;gap:8px;text-decoration:none">🔑 ${esc(t("v35OidcLoginBtn", "Sign in with OIDC / SSO"))}</a>`;
  }

  function openLoginModal() {
    let modal = document.getElementById("v34-login-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v34-login-modal";
      modal.className = "modal-backdrop";
      modal.innerHTML = `
        <div class="modal-card" style="max-width:400px">
          <div class="modal-head">
            <h3>${PG_SVG} ${esc(t("v34LoginTitle", "Business Mode Account"))}</h3>
            <button type="button" class="btn xs" id="v34-login-close">✕</button>
          </div>
          <div id="v34-login-body" style="padding:14px"></div>
        </div>
      `;
      document.body.appendChild(modal);
      modal.querySelector("#v34-login-close")?.addEventListener("click", () => modal.classList.remove("open"));
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("open"); });
    }
    const body = modal.querySelector("#v34-login-body");
    if (_me?.user) {
      body.innerHTML = `
        <p style="margin:0 0 8px"><b>${esc(_me.user.displayName)}</b> (<code>@${esc(_me.user.username)}</code>)</p>
        <p class="hint" style="margin:0 0 8px">${esc(t("v34GroupsLbl", "Security Groups"))}: <b>${esc((_me.user.groups || []).join(", ") || "—")}</b></p>
        <p class="hint" style="margin:0 0 12px">${esc(t("v34PermsLbl", "Permissions"))}: <code>${esc((_me.user.permissions || []).join(", "))}</code></p>
        <button type="button" class="btn danger" id="v34-logout-btn">🚪 ${esc(t("v34SignOutBtn", "Sign Out"))}</button>
      `;
      body.querySelector("#v34-logout-btn")?.addEventListener("click", async () => {
        try { await fetchJson("/api/v34/business/logout", { method: "POST", headers: adminHeaders() }); } catch (_) {}
        try { localStorage.removeItem("lanmap_admin_token_v1"); } catch (_) {}
        try { sessionStorage.removeItem("lanmap_auth_token_v1"); } catch (_) {}
        try { window.LanMapApp?.setAuthToken?.(""); } catch (_) {}
        modal.classList.remove("open");
        await loadMe();
        location.reload();
      });
    } else {
      body.innerHTML = `
        <div style="display:flex;flex-direction:column;gap:8px">
          <input id="v34-in-user" type="text" placeholder="${esc(t("v34UserPh", "Username (default: admin)"))}" autocomplete="username" />
          <input id="v34-in-pass" type="password" placeholder="${esc(t("v34PassPh", "Password"))}" autocomplete="current-password" />
          <input id="v34-in-totp" type="text" inputmode="numeric" maxlength="6" placeholder="${esc(t("v37TotpCodePh", "6-digit 2FA code (if enabled)"))}" style="display:none;letter-spacing:3px;text-align:center" />
          <button type="button" class="btn primary" id="v34-login-submit">🔐 ${esc(t("v34SignInBtn", "Sign In"))}</button>
          ${window.LanMapSso?.enabled() ? ssoLoginButtonHtml() : ""}
          <div class="hint" id="v34-login-msg"></div>
        </div>
      `;
      const doLogin = async () => {
        const msg = body.querySelector("#v34-login-msg");
        const totpEl = body.querySelector("#v34-in-totp");
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const r = await fetch("/api/v34/business/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              username: body.querySelector("#v34-in-user")?.value?.trim() || "",
              password: body.querySelector("#v34-in-pass")?.value || "",
              totpCode: totpEl?.value?.trim() || "",
            }),
          });
          const res = await r.json().catch(() => ({}));
          if (!r.ok) {
            if (res.requiresTotp && totpEl) {
              totpEl.style.display = "";
              totpEl.focus();
            }
            throw window.LanMapCore.errorFrom(res, r.status);
          }
          if (res.token) {
            try { localStorage.setItem("lanmap_admin_token_v1", res.token); } catch (_) {}
            try { sessionStorage.setItem("lanmap_auth_token_v1", res.token); } catch (_) {}
            try { window.LanMapApp?.setAuthToken?.(res.token); } catch (_) {}
          }
          modal.classList.remove("open");
          await loadMe();
          location.reload();
        } catch (e) {
          if (msg) msg.textContent = "❌ " + trMsg(e.message);
        }
      };
      body.querySelector("#v34-login-submit")?.addEventListener("click", doLogin);
      body.querySelector("#v34-in-pass")?.addEventListener("keydown", (e) => { if (e.key === "Enter") doLogin(); });
      body.querySelector("#v34-in-totp")?.addEventListener("keydown", (e) => { if (e.key === "Enter") doLogin(); });
    }
    modal.classList.add("open");
  }

  // ── 2. Settings Cards (Business Mode Bubble) ──────────────────────────────
  function mountBusinessSettingsCards() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;

    // Card A: PostgreSQL Connection & Migration
    let cPg = document.getElementById("settings-v34-pg-card");
    if (!cPg) {
      cPg = document.createElement("div");
      cPg.className = "settings-card";
      cPg.id = "settings-v34-pg-card";
      cPg.dataset.v26Cat = "business";
      grid.appendChild(cPg);
    }
    const cfg = _cfg || {};
    const pgActive = Boolean(cfg.enabled);
    const curEngine = ["sqlite", "mysql", "mssql"].includes(cfg.engine) ? cfg.engine : "postgresql";
    const enginePlaceholder = (eng) => ({
      postgresql: "postgresql://user:pass@192.168.0.10:5432/lanmap?sslmode=prefer",
      mysql: "mysql://user:pass@192.168.0.10:3306/lanmap",
      mssql: "mssql://sa:pass@192.168.0.10:1433/lanmap",
      sqlite: "sqlite://business.db",
    }[eng] || "postgresql://user:pass@192.168.0.10:5432/lanmap?sslmode=prefer");
    const badgeLabel = pgActive ? ({ sqlite: "SQLite", mysql: "MySQL", mssql: "MSSQL", postgresql: t("v37TotpOn", "Enabled") }[curEngine] || t("v37TotpOn", "Enabled")) : t("notConfiguredLabel", "Not Configured");
    cPg.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${PG_SVG} ${esc(t("v34PgTitle", "Business Mode — SQL Multi-User Backend"))}</h2>
          <span class="badge ${pgActive ? "ok" : ""}" id="v34-pg-badge">${esc(badgeLabel)}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v34-pg-test" style="display:${curEngine === "sqlite" ? "none" : ""}">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v34-pg-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v34PgHint", "Keeps the map, sign-ins, user groups and audit log in an SQL database (PostgreSQL, MySQL/MariaDB, MSSQL or the built-in SQLite), so several people can work at the same time without overwriting each other's changes."))}</p>
      <label class="chk" style="margin:4px 0 8px">
        <input type="checkbox" id="v34-bm-en" ${cfg.enabled ? "checked" : ""} />
        <span>${esc(t("v34PgEnable", "Enable Business Mode (SQL-Backed Multi-User)"))}</span>
      </label>
      <div class="v24-row" style="margin-bottom:6px">
        <select id="v34-db-engine" class="btn xs" style="min-width:260px">
          <option value="postgresql" ${curEngine === "postgresql" ? "selected" : ""}>🐘 ${esc(t("v43BmOptPg", "PostgreSQL (External SQL — Recommended)"))}</option>
          <option value="mysql" ${curEngine === "mysql" ? "selected" : ""}>🐬 ${esc(t("v44BmOptMysql", "MySQL / MariaDB (External SQL)"))}</option>
          <option value="mssql" ${curEngine === "mssql" ? "selected" : ""}>🗄️ ${esc(t("v44BmOptMssql", "Microsoft SQL Server (MSSQL)"))}</option>
          <option value="sqlite" ${curEngine === "sqlite" ? "selected" : ""}>📦 ${esc(t("v43BmOptSqlite", "Bundled SQLite (Windows / RDS Fallback)"))}</option>
        </select>
        <button type="button" class="btn xs" id="v34-db-help" title="${esc(t("v43DbCmpTitle", "PostgreSQL vs. Bundled SQLite — Pros & Cons"))}">❓</button>
        <input id="v34-pg-ttl" type="number" min="1" max="720" value="${esc(cfg.sessionTtlHours || 24)}" title="${esc(t("v34TtlLbl", "How long a sign-in lasts (hours)"))}" style="width:74px" />
      </div>
      <div id="v34-sqlite-warn" style="display:${curEngine === "sqlite" ? "block" : "none"};margin:0 0 8px;padding:8px 10px;border:1px solid #f59e0b;border-radius:8px;background:rgba(245,158,11,.10);color:#fbbf24;font-size:11.5px;line-height:1.45">
        ⚠️ ${esc(t("v43SqliteWarn", "External SQL server (PostgreSQL) is strongly recommended for production and multi-host deployments. Bundled SQLite (WAL mode) is intended as a zero-setup fallback for single-host Windows / RDS environments."))}
      </div>
      <div class="v24-row" id="v34-pg-dsn-row" style="display:${curEngine === "sqlite" ? "none" : "flex"}">
        <input id="v34-pg-dsn" type="${curEngine === "sqlite" ? "text" : "password"}" value="${curEngine === "sqlite" ? esc(cfg.dsnMasked || "sqlite://business.db") : ""}" placeholder="${esc(cfg.hasDsn ? t("v34DsnSavedPh", "{dsn} (saved; type a new one to replace it)").replace("{dsn}", cfg.dsnMasked || "••••") : enginePlaceholder(curEngine))}" style="flex:1;min-width:240px" />
      </div>
      <div class="v24-row" id="v34-db-tls-row" style="display:${curEngine === "sqlite" ? "none" : "flex"};margin-top:6px;align-items:center;gap:8px;flex-wrap:wrap">
        <label style="display:inline-flex;align-items:center;gap:6px;font-size:12px">
          <span class="hint">${esc(t("bmTlsLabel", "Encryption:"))}</span>
          <select id="v34-db-tls" class="btn xs" style="width:auto"></select>
        </label>
        <span id="v34-db-tls-hint" class="hint" style="font-size:11.5px"></span>
      </div>
      <div class="v24-row" style="margin-top:8px">
        <button type="button" class="btn xs" id="v34-pg-migrate">🗄 ${esc(t("v34MigrateBtn", "Init Schema & Migrate JSON → SQL"))}</button>
      </div>
      <div class="hint" id="v34-pg-msg" style="margin-top:6px"></div>
    `;

    cPg.querySelector("#v34-db-help")?.addEventListener("click", openDbCompareModal);

    cPg.querySelector("#v34-bm-en")?.addEventListener("change", (e) => {
      if (isReadOnly()) {
        e.preventDefault();
        e.target.checked = Boolean(_cfg?.enabled);
      }
    });
    applyAdminLockToBusinessCard();

    const tlsHintText = (mode) => ({
      prefer: t("bmTlsHintAuto", "Encrypts only when the server asks for it, as MySQL 8 does. PostgreSQL and MariaDB stay unencrypted."),
      require: t("bmTlsHintRequire", "Requires TLS encryption without checking the server certificate."),
      "verify-full": t("bmTlsHintVerify", "Requires TLS encryption and verifies the server certificate and hostname."),
      disable: t("bmTlsHintDisable", "Sends traffic unencrypted. Only use on a trusted local link."),
    }[mode] || "");

    const populateTlsOptions = (eng, chosen) => {
      const row = cPg.querySelector("#v34-db-tls-row");
      const sel = cPg.querySelector("#v34-db-tls");
      const hint = cPg.querySelector("#v34-db-tls-hint");
      if (!row || !sel) return;
      if (eng === "sqlite") { row.style.display = "none"; return; }
      row.style.display = "flex";
      const opts = eng === "mssql"
        ? [["require", t("bmTlsRequire", "Encrypted")], ["verify-full", t("bmTlsVerify", "Encrypted (check certificate)")]]
        : [
            ["prefer", t("bmTlsAuto", "Automatic")],
            ["require", t("bmTlsRequire", "Encrypted")],
            ["verify-full", t("bmTlsVerify", "Encrypted (check certificate)")],
            ["disable", t("bmTlsDisable", "Never encrypted")],
          ];
      sel.innerHTML = opts.map(([v, lbl]) => `<option value="${v}">${esc(lbl)}</option>`).join("");
      const def = eng === "mssql" ? "require" : "prefer";
      sel.value = opts.some(([v]) => v === chosen) ? chosen : def;
      if (hint) hint.textContent = tlsHintText(sel.value);
    };
    populateTlsOptions(curEngine, cfg.tlsMode || (curEngine === "mssql" ? "require" : "prefer"));
    cPg.querySelector("#v34-db-tls")?.addEventListener("change", (ev) => {
      const hint = cPg.querySelector("#v34-db-tls-hint");
      if (hint) hint.textContent = tlsHintText(ev.target.value);
    });

    cPg.querySelector("#v34-pg-dsn")?.addEventListener("input", (ev) => {
      const mode = window.LanMapCore.dbTlsOf(ev.target.value);
      if (mode) populateTlsOptions(cPg.querySelector("#v34-db-engine")?.value || curEngine, mode);
    });

    cPg.querySelector("#v34-db-engine")?.addEventListener("change", (e) => {
      const eng = e.target.value;
      const warn = cPg.querySelector("#v34-sqlite-warn");
      const dsnRow = cPg.querySelector("#v34-pg-dsn-row");
      const dsnIn = cPg.querySelector("#v34-pg-dsn");
      const testBtn = cPg.querySelector("#v34-pg-test");
      if (warn) warn.style.display = eng === "sqlite" ? "block" : "none";
      if (dsnRow) dsnRow.style.display = eng === "sqlite" ? "none" : "flex";
      if (testBtn) testBtn.style.display = eng === "sqlite" ? "none" : "";
      populateTlsOptions(eng, cPg.querySelector("#v34-db-tls")?.value || "");
      if (dsnIn) {
        if (eng === "sqlite") {
          dsnIn.type = "text";
          dsnIn.value = "sqlite://business.db";
        } else {
          dsnIn.type = "password";
          dsnIn.placeholder = enginePlaceholder(eng);
          if (dsnIn.value.trim().toLowerCase().startsWith("sqlite://")) dsnIn.value = "";
        }
      }
    });

    cPg.querySelector("#v34-pg-test")?.addEventListener("click", async () => {
      const msg = cPg.querySelector("#v34-pg-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v34/business/test", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            dsn: cPg.querySelector("#v34-pg-dsn")?.value?.trim() || "",
            tlsMode: cPg.querySelector("#v34-db-tls")?.value || "",
          }),
        });
        if (msg) msg.textContent = `✅ ${res.database || "PostgreSQL"} — ${(res.version || "").split(",")[0]}`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });

    cPg.querySelector("#v34-pg-save")?.addEventListener("click", async () => {
      const msg = cPg.querySelector("#v34-pg-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v34/business/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: Boolean(cPg.querySelector("#v34-bm-en")?.checked),
            dsn: cPg.querySelector("#v34-pg-dsn")?.value?.trim() || "",
            tlsMode: cPg.querySelector("#v34-db-tls")?.value || "",
            sessionTtlHours: Number(cPg.querySelector("#v34-pg-ttl")?.value || 24),
          }),
        });
        _cfg = res.config || _cfg;
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
        renderTopbarUserBadge();
        loadAdminPanels();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });

    cPg.querySelector("#v34-pg-migrate")?.addEventListener("click", async () => {
      const msg = cPg.querySelector("#v34-pg-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v34/business/migrate", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ dsn: cPg.querySelector("#v34-pg-dsn")?.value?.trim() || "" }),
        });
        if (msg) {
          msg.textContent = `✅ ${t("v34MigratedOk", "Schema ready & topology migrated")} (v${res.version}).`;
          if (res.defaultPassword) {  // only when this run created the admin account: shown once, never stored in clear
            msg.textContent += " " + t("v34MigrateAdminPw", "Sign in as {user} with the password {pw}. It is shown only once: note it down, or set your own under Users & Security Groups.")
              .replace("{user}", res.defaultUser).replace("{pw}", res.defaultPassword);
          }
        }
        loadAdminPanels();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });

    // Card B: Users & Security Groups
    let cUg = document.getElementById("settings-v34-users-card");
    if (!cUg) {
      cUg = document.createElement("div");
      cUg.className = "settings-card";
      cUg.id = "settings-v34-users-card";
      cUg.dataset.v26Cat = "business";
      grid.appendChild(cUg);
    }
    cUg.innerHTML = `
      <div class="settings-card-head">
        <h2>👥 ${esc(t("v34UsersTitle", "Users & Security Groups (RBAC)"))}</h2>
        <button type="button" class="btn xs" id="v34-ug-refresh">🔄</button>
      </div>
      <div id="v34-ug-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    cUg.querySelector("#v34-ug-refresh")?.addEventListener("click", loadAdminPanels);

    // Card C: Active Sessions & Audit Log
    let cSa = document.getElementById("settings-v34-audit-card");
    if (!cSa) {
      cSa = document.createElement("div");
      cSa.className = "settings-card";
      cSa.id = "settings-v34-audit-card";
      cSa.dataset.v26Cat = "business";
      grid.appendChild(cSa);
    }
    cSa.innerHTML = `
      <div class="settings-card-head">
        <h2>🛡️ ${esc(t("v34SessionsTitle", "Active Sessions & Audit Log"))}</h2>
        <button type="button" class="btn xs" id="v34-sa-refresh">🔄</button>
      </div>
      <div id="v34-sa-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    cSa.querySelector("#v34-sa-refresh")?.addEventListener("click", loadAdminPanels);
  }

  async function loadAdminPanels() {
    const ugBody = document.getElementById("v34-ug-body");
    const saBody = document.getElementById("v34-sa-body");
    if (!_cfg?.hasDsn) {
      const msg = esc(t("v34ConfigureFirst", "Configure & save your PostgreSQL URL above, then click Init Schema & Migrate."));
      if (ugBody) ugBody.innerHTML = msg;
      if (saBody) saBody.innerHTML = msg;
      return;
    }

    if (ugBody) {
      try {
        const j = await fetchJson("/api/v34/business/users", { headers: adminHeaders() });
        const groups = j.groups || [];
        const users = j.users || [];
        const gOpts = groups.map((g) => `<label class="chk" style="margin:0"><input type="checkbox" class="v34-u-grp" value="${g.id}" /><span>${esc(g.name)}</span></label>`).join("");
        ugBody.innerHTML = `
          ${j.adminHasDefaultPassword ? `<div class="hint" style="color:#f59e0b;margin-bottom:8px">⚠️ ${esc(t("v34AdminDefaultPwWarn", "The admin account still has the old default password \"admin\". Signing in with it is refused: enter admin and a new password below and save."))}</div>` : ""}
          <div style="font-weight:700;margin-bottom:4px">${esc(t("v34AddUserLbl", "Add / Update User"))}</div>
          <div class="v24-row" style="margin-bottom:6px">
            <input id="v34-nu-name" type="text" placeholder="${esc(t("v34UserPh", "Username"))}" style="width:120px" />
            <input id="v34-nu-disp" type="text" placeholder="${esc(t("v34DispPh", "Display Name"))}" style="width:130px" />
            <input id="v34-nu-pass" type="password" placeholder="${esc(t("v34PassPh", "Password"))}" style="width:120px" />
            <button type="button" class="btn xs primary" id="v34-nu-save">＋ ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:6px">${gOpts}</div>
          <label class="chk" style="margin:0 0 6px"><input type="checkbox" id="v34-nu-active" checked /><span>${esc(t("v34ActiveLbl", "The account is on"))}</span></label>
          <div class="hint" id="v34-nu-msg" style="margin-bottom:10px"></div>
          <div style="font-weight:700;margin-bottom:4px">${esc(t("v34UsersListLbl", "Accounts"))} (${users.length})</div>
          <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:10px">
            ${users.map((u) => {
              const gNames = (u.groupIds || []).map((gid) => (groups.find((g) => g.id === gid) || {}).name || gid).join(", ");
              return `<div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08)">
                <span><b>${esc(u.username)}</b> (${esc(u.display_name || "")}) · <span class="badge">${esc(gNames || t("v34NoGroup", "No group"))}</span>${u.is_active ? "" : ` <span class="badge">${esc(t("v37TotpOff", "Disabled"))}</span>`}${u.twoFactor ? ` <span class="badge ok">2FA</span>` : ""}</span>
                <span style="display:flex;gap:4px">
                  <button type="button" class="btn xs v34-u-edit" data-name="${esc(u.username)}" title="${esc(t("v74RoleEdit", "Edit"))}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("edit", 13, false) : "✎"}</button>
                  ${u.twoFactor && u.username !== _me?.user?.username ? `<button type="button" class="btn xs v34-u-2fa" data-name="${esc(u.username)}">${esc(t("v37TotpDisableBtn", "Disable 2FA"))}</button>` : ""}
                  ${u.username !== "admin" ? `<button type="button" class="btn xs danger v34-u-del" data-id="${u.id}" data-name="${esc(u.username)}" title="${esc(t("v24DelBtn", "Delete"))}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("trash", 13, false) : "🗑"}</button>` : ""}
                </span>
              </div>`;
            }).join("")}
          </div>
          <div style="font-weight:700;margin-bottom:4px">${esc(t("v34GroupsLbl", "Security Groups"))} (${groups.length})</div>
          <div style="font-weight:600;font-size:11.5px;margin-bottom:4px">${esc(t("v34AddGroupLbl", "Add / Update Security Group"))}</div>
          <div class="v24-row" style="margin-bottom:6px">
            <input id="v34-ng-name" type="text" placeholder="${esc(t("v34GroupNamePh", "Group name"))}" style="width:140px" />
            <input id="v34-ng-desc" type="text" placeholder="${esc(t("v34GroupDescPh", "Description"))}" style="width:180px" />
            <button type="button" class="btn xs primary" id="v34-ng-save">＋ ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px">
            ${["map:read", "map:write", "devices:power", "ansible:run", "settings:write", "users:manage", "audit:read"].map((pm) => `<label class="chk" style="margin:0;font-size:11.5px"><input type="checkbox" class="v34-g-perm" value="${pm}" ${pm === "map:read" ? "checked" : ""} /><code>${pm}</code></label>`).join("")}
          </div>
          <div class="hint" id="v34-ng-msg" style="margin-bottom:8px"></div>
          <div style="display:flex;flex-direction:column;gap:4px">
            ${groups.map((g) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08);font-size:11.5px">
              <span><b>${esc(g.name)}</b>${g.description ? ` <span class="hint">(${esc(g.description)})</span>` : ""} — <code>${esc((g.permissions || []).join(", "))}</code></span>
              <span style="display:flex;gap:4px;flex-shrink:0">
                <button type="button" class="btn xs v34-g-edit" data-gname="${esc(g.name)}" title="${esc(t("v74RoleEdit", "Edit"))}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("edit", 13, false) : "✎"}</button>
                ${g.name !== "Administrators" ? `<button type="button" class="btn xs danger v34-g-del" data-gid="${g.id}" data-gname="${esc(g.name)}" title="${esc(t("v24DelBtn", "Delete"))}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("trash", 13, false) : "🗑"}</button>` : ""}
              </span>
            </div>`).join("")}
          </div>
        `;
        const el = (id) => ugBody.querySelector(id);
        const showGroup = (gname) => {
          const g = groups.find((x) => x.name === gname);
          if (!g) return;
          el("#v34-ng-name").value = g.name;
          el("#v34-ng-desc").value = g.description || "";
          const perms = new Set(g.permissions || []);
          ugBody.querySelectorAll(".v34-g-perm").forEach((cb) => { cb.checked = perms.has(cb.value); });
        };
        ugBody.querySelectorAll(".v34-g-edit").forEach((b) => b.addEventListener("click", () => {
          showGroup(b.dataset.gname);
          el("#v34-ng-name").focus();
        }));
        el("#v34-ng-save")?.addEventListener("click", async () => {
          const permissions = [...ugBody.querySelectorAll(".v34-g-perm:checked")].map((cb) => cb.value);
          try {
            await fetchJson("/api/v34/business/groups", {
              method: "POST",
              headers: adminHeaders(),
              body: JSON.stringify({
                name: el("#v34-ng-name")?.value?.trim() || "",
                description: el("#v34-ng-desc")?.value?.trim() || "",
                permissions,
              }),
            });
            if (el("#v34-ng-msg")) el("#v34-ng-msg").textContent = t("v34GroupSaved", "✓ Security group saved.");
            loadAdminPanels();
          } catch (e) {
            if (el("#v34-ng-msg")) el("#v34-ng-msg").textContent = "❌ " + trMsg(e.message);
          }
        });
        ugBody.querySelectorAll(".v34-g-del").forEach((b) => b.addEventListener("click", async () => {
          try {
            await fetchJson("/api/v34/business/groups/delete", {
              method: "POST",
              headers: adminHeaders(),
              body: JSON.stringify({ id: Number(b.dataset.gid) }),
            });
            loadAdminPanels();
          } catch (e) {
            if (el("#v34-ng-msg")) el("#v34-ng-msg").textContent = "❌ " + trMsg(e.message);
          }
        }));
        // Saving writes the groups that are ticked, so an existing account is shown with its own first.
        const showUser = (name) => {
          const u = users.find((x) => x.username === String(name || "").trim());
          el("#v34-nu-pass").placeholder = u ? t("v34PwKeepPh", "New password (empty: no change)") : t("v34PassPh", "Password");
          if (!u) return;
          el("#v34-nu-name").value = u.username;
          el("#v34-nu-disp").value = u.display_name || "";
          el("#v34-nu-active").checked = Boolean(u.is_active);
          ugBody.querySelectorAll(".v34-u-grp").forEach((cb) => { cb.checked = (u.groupIds || []).includes(Number(cb.value)); });
        };
        el("#v34-nu-name").addEventListener("change", (e) => showUser(e.target.value));
        ugBody.querySelectorAll(".v34-u-edit").forEach((b) => b.addEventListener("click", () => {
          showUser(b.dataset.name);
          el("#v34-nu-pass").focus();
        }));
        const failed = (e) => { el("#v34-nu-msg").textContent = "❌ " + trMsg(e.message); };
        ugBody.querySelector("#v34-nu-save")?.addEventListener("click", async () => {
          const groupIds = [...ugBody.querySelectorAll(".v34-u-grp:checked")].map((cb) => Number(cb.value));
          try {
            await fetchJson("/api/v34/business/users", {
              method: "POST",
              headers: adminHeaders(),
              body: JSON.stringify({
                username: ugBody.querySelector("#v34-nu-name")?.value?.trim() || "",
                displayName: ugBody.querySelector("#v34-nu-disp")?.value?.trim() || "",
                password: ugBody.querySelector("#v34-nu-pass")?.value || "",
                groupIds,
                isActive: Boolean(el("#v34-nu-active")?.checked),
              }),
            });
            loadAdminPanels();
          } catch (e) { failed(e); }
        });
        ugBody.querySelectorAll(".v34-u-2fa").forEach((b) => b.addEventListener("click", async () => {
          const ask = t("twoFactorOffAsk", "Turn off 2FA for {name}? The password alone is then enough to sign in.").replace("{name}", b.dataset.name);
          if (!(await window.LanMapUI.confirm(ask, { danger: true }))) return;
          try {
            await fetchJson("/api/v37/totp/disable", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ username: b.dataset.name }) });
            loadAdminPanels();
            loadTotpStatus();
          } catch (e) { failed(e); }
        }));
        ugBody.querySelectorAll(".v34-u-del").forEach((b) => {
          b.addEventListener("click", async () => {
            const ask = t("v34DelConfirm", "Delete the account {name}? It is signed out everywhere at once.").replace("{name}", b.dataset.name);
            if (!(await window.LanMapUI.confirm(ask, { danger: true }))) return;
            try {
              await fetchJson("/api/v34/business/users/delete", {
                method: "POST",
                headers: adminHeaders(),
                body: JSON.stringify({ id: Number(b.dataset.id) }),
              });
              loadAdminPanels();
            } catch (e) { failed(e); }
          });
        });
      } catch (e) {
        ugBody.innerHTML = `<span style="color:#f87171">❌ ${esc(trMsg(e.message))}</span>`;
      }
    }

    if (saBody) {
      try {
        const j = await fetchJson("/api/v34/business/sessions", { headers: adminHeaders() });
        const sess = j.sessions || [];
        const aud = j.audit || [];
        saBody.innerHTML = `
          <div style="font-weight:700;margin-bottom:4px">${esc(t("v34ActiveSessLbl", "Active Sessions"))} (${sess.length})</div>
          <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:10px;max-height:160px;overflow:auto">
            ${sess.map((s) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08);font-size:11px">
              <span><b>${esc(s.username)}</b> · ${esc(s.ip_addr || "—")} · <code>${esc(s.token_prefix)}…</code></span>
              <button type="button" class="btn xs v34-s-rev" data-pfx="${esc(s.token_prefix)}">${esc(t("v34RevokeBtn", "Revoke"))}</button>
            </div>`).join("") || `<div class="hint">—</div>`}
          </div>
          <div style="font-weight:700;margin-bottom:4px">${esc(t("v34AuditLbl", "Recent Audit Log"))}</div>
          <div style="display:flex;flex-direction:column;gap:3px;max-height:190px;overflow:auto;font-size:11px">
            ${aud.slice(0, 25).map((a) => `<div style="padding:3px 6px;border-radius:4px;background:rgba(148,163,184,.06)"><b>${esc(a.username)}</b> · <code>${esc(a.action)}</code> ${esc(a.target || "")} <span class="hint">${esc(String(a.ts || "").slice(0, 19))}</span></div>`).join("") || `<div class="hint">—</div>`}
          </div>
        `;
        saBody.querySelectorAll(".v34-s-rev").forEach((b) => {
          b.addEventListener("click", async () => {
            try {
              await fetchJson("/api/v34/business/sessions/revoke", {
                method: "POST",
                headers: adminHeaders(),
                body: JSON.stringify({ tokenPrefix: b.dataset.pfx }),
              });
              loadAdminPanels();
            } catch (e) { (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(e.message)); }
          });
        });
      } catch (e) {
        saBody.innerHTML = `<span style="color:#f87171">❌ ${esc(trMsg(e.message))}</span>`;
      }
    }
  }

  let _gateInfo = null;
  // Why a single sign-on failed: the server sends the browser back with the key of the text.
  let _signInError = "";
  {
    const m = /^#sign-in-error=(signInErr\w+)$/.exec(window.location.hash || "");
    if (m) {
      _signInError = m[1];
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
  }
  let _totpStatus = null;

  // ── v3.7 Full-Screen Login Gate (Private Mode) ─────────────────────────────
  async function checkRequireLoginGate() {
    try {
      const info = await fetchJson("/api/v37/security/require-login", { headers: adminHeaders() });
      _gateInfo = info;
      mountSecurityGateCard();
      if (!info.requireLogin || info.authenticated || info.guest) {
        document.getElementById("v37-login-gate")?.remove();
        if (_signInError) {
          (window.LanMapUI ? window.LanMapUI.alert : alert)(t(_signInError, _signInError));
          _signInError = "";
        }
        return;
      }
      let gate = document.getElementById("v37-login-gate");
      if (!gate) {
        gate = document.createElement("div");
        gate.id = "v37-login-gate";
        gate.style.cssText = "position:fixed;inset:0;z-index:99999;background:var(--bg,#0f1115);display:flex;align-items:center;justify-content:center;padding:20px";
        document.body.appendChild(gate);
      }
      const showUserPass = Boolean(info.businessEnabled);
      const showPin = Boolean(info.pinEnabled);  // also with accounts: the only way in when their database is down
      gate.innerHTML = `
        <div class="modal-card" style="max-width:410px;width:100%;padding:22px;box-shadow:0 24px 64px rgba(0,0,0,.55)">
          <div style="text-align:center;margin-bottom:14px">
            <div style="display:flex;align-items:center;justify-content:center;gap:10px;margin-bottom:8px">
              <svg width="42" height="42" viewBox="0 0 512 512" style="border-radius:9px" aria-hidden="true"><rect x="20" y="20" width="472" height="472" rx="112" fill="#0b1220" stroke="#1e293b" stroke-width="6"/><g fill="none" stroke="#22d3ee" stroke-width="24" stroke-linecap="round"><path d="M 98 328 A 174 174 0 0 1 324 96"/><path d="M 416 188 A 174 174 0 0 1 184 414"/></g><circle cx="378" cy="134" r="20" fill="#10b981"/><g fill="none" stroke="#ffffff" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"><path d="M 142 186 H 236 L 142 326 H 236"/><path d="M 358 228 A 42 42 0 1 0 316 270 H 358 V 228 A 42 42 0 0 0 316 186 M 358 228 V 284 A 42 42 0 0 1 316 326 H 284"/></g></svg>
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
            </div>
            <h2 style="margin:0;font-size:18px;color:var(--text)">${esc(t("v37GateTitle", "Z9 Control Center — Sign In Required"))}</h2>
            <p class="hint" style="margin:4px 0 0">${esc(t("v37GateHint", "This instance is protected. Sign in to view or manage the network."))}</p>
          </div>
          <div style="display:flex;flex-direction:column;gap:9px">
            ${showUserPass ? `
              <input id="v37-g-user" type="text" placeholder="${esc(t("v34UserPh", "Username (default: admin)"))}" autocomplete="username" />
              <input id="v37-g-pass" type="password" placeholder="${esc(t("v34PassPh", "Password"))}" autocomplete="current-password" />
              <input id="v37-g-totp" type="text" inputmode="numeric" maxlength="6" placeholder="${esc(t("v37TotpCodePh", "6-digit 2FA code (if enabled)"))}" style="display:none;letter-spacing:3px;text-align:center" />
              <button type="button" class="btn primary" id="v37-g-submit">🔐 ${esc(t("v34SignInBtn", "Sign In"))}</button>
            ` : ""}
            ${info.oidcEnabled ? ssoLoginButtonHtml(info.oidcPreset) : ""}
            ${showPin ? `
              ${showUserPass ? `<button type="button" class="btn" id="v37-g-use-pin">${esc(t("gateUsePin", "Sign in with the Admin PIN instead"))}</button>` : ""}
              <div id="v37-g-pin-box" style="display:${showUserPass ? "none" : "flex"};flex-direction:column;gap:9px">
                <input id="v37-g-pin" type="password" placeholder="${esc(t("v37GatePinPh", "Admin PIN"))}" autocomplete="current-password" />
                <button type="button" class="btn primary" id="v37-g-pin-btn">🔓 ${esc(t("v37GateUnlockBtn", "Unlock with PIN"))}</button>
              </div>
            ` : ""}
            <button type="button" class="btn" id="v37-g-emergency" style="display:none">${esc(t("bgUse", "Use an emergency code"))}</button>
            <div class="hint" id="v37-g-msg" style="text-align:center;min-height:16px">${_signInError ? `❌ ${esc(t(_signInError, _signInError))}` : ""}</div>
          </div>
        </div>
      `;
      gate.querySelector("#v37-g-use-pin")?.addEventListener("click", (e) => {
        e.currentTarget.remove();
        gate.querySelector("#v37-g-pin-box").style.display = "flex";
        gate.querySelector("#v37-g-pin").focus();
      });
      const emergency = gate.querySelector("#v37-g-emergency");
      emergency.addEventListener("click", () => window.LanNocBreakGlass.open());
      window.LanNocBreakGlass.follow(emergency);
      const doUserLogin = async () => {
        const msg = gate.querySelector("#v37-g-msg");
        const totpEl = gate.querySelector("#v37-g-totp");
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const r = await fetch("/api/v34/business/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              username: gate.querySelector("#v37-g-user")?.value?.trim() || "",
              password: gate.querySelector("#v37-g-pass")?.value || "",
              totpCode: totpEl?.value?.trim() || "",
            }),
          });
          const res = await r.json().catch(() => ({}));
          if (!r.ok) {
            if (res.requiresTotp && totpEl) {
              totpEl.style.display = "";
              totpEl.focus();
            }
            throw window.LanMapCore.errorFrom(res, r.status);
          }
          if (res.token) {
            try { localStorage.setItem("lanmap_admin_token_v1", res.token); } catch (_) {}
            try {
              sessionStorage.setItem("lanmap_auth_token_v1", res.token);
              sessionStorage.setItem("lanmap_unlocked_admin_v1", "1");
            } catch (_) {}
          }
          try { gate.remove(); } catch (_) {}
          window.location.replace(window.location.pathname + window.location.search);
        } catch (e) {
          if (msg) msg.textContent = "❌ " + trMsg(e.message);
        }
      };
      gate.querySelector("#v37-g-submit")?.addEventListener("click", doUserLogin);
      gate.querySelector("#v37-g-pass")?.addEventListener("keydown", (e) => { if (e.key === "Enter") doUserLogin(); });
      gate.querySelector("#v37-g-totp")?.addEventListener("keydown", (e) => { if (e.key === "Enter") doUserLogin(); });
      const doPinLogin = async () => {
        const msg = gate.querySelector("#v37-g-msg");
        const pinVal = gate.querySelector("#v37-g-pin")?.value || "";
        if (!pinVal.trim()) {
          if (msg) msg.textContent = "❌ " + t("authEnterPin", "Enter your Admin PIN");
          return;
        }
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const res = await fetchJson("/api/auth/unlock", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ pin: pinVal }),
          });
          if (res.token) {
            try { localStorage.setItem("lanmap_admin_token_v1", res.token); } catch (_) {}
            try {
              sessionStorage.setItem("lanmap_auth_token_v1", res.token);
              sessionStorage.setItem("lanmap_unlocked_admin_v1", "1");
            } catch (_) {}
          } else {
            try { sessionStorage.setItem("lanmap_unlocked_admin_v1", "1"); } catch (_) {}
          }
          try { gate.remove(); } catch (_) {}
          window.location.replace(window.location.pathname + window.location.search);
        } catch (e) {
          if (msg) msg.textContent = "❌ " + trMsg(e.message);
        }
      };
      gate.querySelector("#v37-g-pin-btn")?.addEventListener("click", doPinLogin);
      gate.querySelector("#v37-g-pin")?.addEventListener("keydown", (e) => { if (e.key === "Enter") doPinLogin(); });
    } catch (_) {}
  }

  // ── v3.7 Require Login Screen Card (Security Bubble) ───────────────────────
  function mountSecurityGateCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v37-require-login-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v37-require-login-card";
      card.dataset.v26Cat = "security";
      grid.appendChild(card);
    }
    const gi = _gateInfo || {};
    const rlActive = Boolean(gi.requireLogin);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🔒 ${esc(t("v37ReqLoginTitle", "Require Login Screen (Private Mode)"))}</h2>
          <span class="badge ${rlActive ? "ok" : ""}" id="v37-rl-badge">${esc(rlActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v37-rl-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v37ReqLoginHint", "Block all unauthenticated access and API reads behind a full-screen login gate supporting Username + Password, 2FA (TOTP), SSO (Google / Entra ID / OIDC), or Admin PIN."))}</p>
      <label class="chk" style="margin:6px 0"><input type="checkbox" id="v37-rl-en" ${gi.requireLogin ? "checked" : ""} /><span>${esc(t("v37ReqLoginEnable", "Require Sign-In to Access Z9 Control Center"))}</span></label>
      <div class="hint" id="v37-rl-msg" style="margin-top:4px">${!gi.canEnable ? "⚠️ " + esc(t("v37ReqLoginNeedAuth", "Configure Business Mode, OIDC/SSO, or an Admin PIN first to avoid lockout.")) : ""}</div>
    `;
    card.querySelector("#v37-rl-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v37-rl-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const want = Boolean(card.querySelector("#v37-rl-en")?.checked);
        if (!want && rlActive && !(await window.LanMapUI.confirm(t("reqLoginOffAsk", "Turn the sign-in off? Then anyone who reaches this server can see the map, the devices and their addresses."), { danger: true }))) {
          mountSecurityGateCard();
          return;
        }
        await fetchJson("/api/v37/security/require-login", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ requireLogin: want }),
        });
        if (_gateInfo) _gateInfo.requireLogin = want;
        mountSecurityGateCard();
        document.getElementById("v37-rl-msg").textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── v3.7 TOTP 2FA Card (Business Mode Bubble) ──────────────────────────────
  function mountTotpCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v37-totp-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v37-totp-card";
      card.dataset.v26Cat = "security";
      grid.appendChild(card);
    }
    const ts = _totpStatus || {};
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🛡️ ${esc(t("v37TotpTitle", "Two-Factor Authentication (TOTP 2FA)"))}</h2>
        <span class="badge ${ts.enabled ? "ok" : ""}">${ts.available ? `${esc(ts.username)} · ` : ""}${ts.enabled ? esc(t("v37TotpOn", "Enabled")) : esc(t("v37TotpOff", "Disabled"))}</span>
      </div>
      <p class="hint">${esc(t("v37TotpHint", "Protect Business Mode accounts with RFC 6238 6-digit TOTP codes (Google Authenticator, Bitwarden, 1Password, Authy — zero external dependencies)."))}</p>
      ${ts.available === false ? `<div class="hint">⚠️ ${esc(t("totpErrNeedsBm", "2FA protects the accounts of Business Mode. Turn Business Mode on first."))}</div>` : ""}
      <div class="v24-row" style="${ts.available === false ? "display:none" : ""}">
        ${ts.enabled && ts.own ? `<input id="v37-totp-now" type="text" inputmode="numeric" maxlength="6" placeholder="${esc(t("totpCodeNowPh", "Current 2FA code"))}" autocomplete="one-time-code" style="width:170px;text-align:center" />` : ""}
        <button type="button" class="btn xs primary" id="v37-totp-setup">🔑 ${esc(t("v37TotpSetupBtn", "Generate 2FA Secret"))}</button>
        ${ts.enabled ? `<button type="button" class="btn xs danger" id="v37-totp-disable">✕ ${esc(t("v37TotpDisableBtn", "Disable 2FA"))}</button>` : ""}
      </div>
      <div id="v37-totp-box" style="display:none;margin-top:8px;padding:10px;border:1px solid var(--border);border-radius:8px">
        <div style="display:flex;gap:14px;align-items:flex-start;flex-wrap:wrap">
          <div id="v37-totp-qr" style="flex-shrink:0;border-radius:8px;overflow:hidden;line-height:0;background:#fff;display:none"></div>
          <div style="flex:1;min-width:200px">
            <div class="hint" style="margin-bottom:4px">${esc(t("v37TotpSecretLbl", "Secret Key (add to Authenticator app):"))}</div>
            <code id="v37-totp-secret" style="display:block;font-size:13px;letter-spacing:2px;margin-bottom:6px;user-select:all"></code>
            <div class="hint" style="margin-bottom:6px;word-break:break-all"><code id="v37-totp-uri" style="font-size:10.5px"></code></div>
            <div class="v24-row">
              <input id="v37-totp-verify-in" type="text" inputmode="numeric" maxlength="6" placeholder="123456" style="width:120px;text-align:center;letter-spacing:2px" />
              <button type="button" class="btn xs primary" id="v37-totp-verify-btn">✅ ${esc(t("v37TotpVerifyBtn", "Verify & Enable"))}</button>
            </div>
          </div>
        </div>
      </div>
      <div class="hint" id="v37-totp-msg" style="margin-top:6px"></div>
    `;
    const codeNow = () => card.querySelector("#v37-totp-now")?.value?.trim() || "";
    card.querySelector("#v37-totp-setup")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v37-totp-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v37/totp/setup", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ code: codeNow() }) });
        card.querySelector("#v37-totp-box").style.display = "";
        card.querySelector("#v37-totp-secret").textContent = res.secret || "";
        card.querySelector("#v37-totp-uri").textContent = res.otpauthUri || "";
        const qrBox = card.querySelector("#v37-totp-qr");
        if (qrBox) {
          const svg = res.otpauthUri && window.LanMapCore?.qrSvg ? window.LanMapCore.qrSvg(res.otpauthUri, 168) : "";
          qrBox.innerHTML = svg;
          qrBox.style.display = svg ? "" : "none";
        }
        if (msg) msg.textContent = "";
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelector("#v37-totp-verify-btn")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v37-totp-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        await fetchJson("/api/v37/totp/enable", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ code: card.querySelector("#v37-totp-verify-in")?.value?.trim() || "" }),
        });
        await loadTotpStatus();
        if (msg) msg.textContent = `✅ ${t("v37TotpOn", "Enabled")}`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelector("#v37-totp-disable")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v37-totp-msg");
      try {
        await fetchJson("/api/v37/totp/disable", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ code: codeNow() }) });
        await loadTotpStatus();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  async function loadTotpStatus() {
    try {
      _totpStatus = await fetchJson("/api/v37/totp/status", { headers: adminHeaders() });
      mountTotpCard();
    } catch (_) {}
  }

  async function loadConfig() {
    try {
      const j = await fetchJson("/api/v34/business/config", { headers: adminHeaders() });
      _cfg = j.config || {};
      mountBusinessSettingsCards();
      mountSecurityGateCard();
      mountTotpCard();
      loadAdminPanels();
      renderTopbarUserBadge();
    } catch (_) {}
  }

  async function loadMe() {
    try {
      _me = await fetchJson("/api/v34/business/me", { headers: adminHeaders() });
      renderTopbarUserBadge();
    } catch (_) {}
    // The signed-in user's own language, date style, clock and time zone.
    try {
      if (_me?.user) {
        // /me carries the user's preferences; older servers need the separate request.
        const prefs = _me.prefs || (await fetchJson("/api/v34/business/prefs", { headers: adminHeaders() })).prefs || {};
        // The page's settings script may not have run yet: it picks these up when it does.
        if (window.LanMapDisplayPrefs?.apply) window.LanMapDisplayPrefs.apply(prefs);
        else window.__lanmapPendingUserPrefs = prefs;
      }
    } catch (_) {}
    window.LanMapDisplayPrefs?.refreshHint?.();
  }

  async function saveMyPrefs(partial) {
    const r = await fetchJson("/api/v34/business/prefs", { method: "POST", headers: adminHeaders(), body: JSON.stringify(partial || {}) });
    if (r && r.ok === false) throw new Error(r.error || "Could not save");
    return r;
  }

  function refreshLanguage() {
    mountBusinessSettingsCards();
    mountSecurityGateCard();
    mountTotpCard();
    loadAdminPanels();
    renderTopbarUserBadge();
  }

  window.LanMapBusiness = { PG_SVG, refreshLanguage, loadConfig, loadMe, openLoginModal, openDbCompareModal, saveMyPrefs, getMe: () => _me };

  function isReadOnly() {
    return Boolean(window.LanMapViewLock?.isReadOnly?.() || document.body.classList.contains("readonly-mode"));
  }

  function applyAdminLockToBusinessCard() {
    const ro = isReadOnly();
    const card = document.getElementById("settings-v34-pg-card");
    if (!card) return;
    const roTitle = ro ? t("authLockedTitle", "Admin PIN is locked — click to enter PIN and unlock") : "";
    ["#v34-bm-en", "#v34-db-engine", "#v34-pg-ttl", "#v34-pg-dsn", "#v34-pg-save", "#v34-pg-test", "#v34-pg-migrate"].forEach((sel) => {
      const el = card.querySelector(sel);
      if (!el) return;
      el.disabled = ro;
      if (ro) el.title = roTitle;
      else if (sel !== "#v34-pg-ttl") el.removeAttribute("title");
    });
    const chkLbl = card.querySelector("#v34-bm-en")?.closest("label");
    if (chkLbl) {
      chkLbl.style.opacity = ro ? "0.6" : "";
      chkLbl.style.cursor = ro ? "not-allowed" : "";
      if (ro) chkLbl.title = roTitle;
      else chkLbl.removeAttribute("title");
    }
  }

  function boot() {
    checkRequireLoginGate();
    loadConfig();
    loadMe();
    loadTotpStatus();
    // The session ended while the page was open (24 hours, another PIN, signed out elsewhere).
    let lastCheck = 0;
    window.addEventListener("lanmap:login-required", () => {
      if (document.getElementById("v37-login-gate") || Date.now() - lastCheck < 20000) return;
      lastCheck = Date.now();
      checkRequireLoginGate();
    });
    document.getElementById("tab-settings")?.addEventListener("click", () => { loadConfig(); loadTotpStatus(); if (!document.getElementById("v37-login-gate")) checkRequireLoginGate(); });
    if (typeof MutationObserver !== "undefined" && document.body) {
      new MutationObserver(applyAdminLockToBusinessCard).observe(document.body, { attributes: true, attributeFilter: ["class"] });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
