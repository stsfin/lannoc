/* LAN NOC v3.4.0 — Business Mode UI (PostgreSQL Multi-User, Security Groups, Sessions & Audit Log) */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // Official-style PostgreSQL Elephant SVG Icon
  const PG_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px"><path d="M16.9 4.4c-1.3-.7-2.8-.6-4 .1-.7-.4-1.6-.6-2.5-.5-2.6.2-4.6 2.3-4.6 5.2 0 1.9.7 3.7 1.7 5 .5.6.9 1.6.9 2.6v2.1c0 .9.7 1.6 1.6 1.6.7 0 1.3-.5 1.5-1.1l.4-1.4c.4.1.8.1 1.2.1.5 0 1-.1 1.4-.2.3 1 .9 2.1 1.9 2.1.8 0 1.4-.6 1.4-1.4 0-.4-.2-.7-.4-1-.4-.5-.5-1.2-.3-1.8.7-1.2 1.2-2.8 1.4-4.5.3.2.7.3 1.1.2.9-.2 1.5-1.1 1.3-2-.2-1-.9-1.7-1.6-2.1-.1-1.3-.6-2.4-1.4-3z" fill="#336791" stroke="#fff" stroke-width="1.1" stroke-linejoin="round"/><circle cx="9.6" cy="8.2" r="0.9" fill="#fff"/><circle cx="14.1" cy="8.2" r="0.9" fill="#fff"/></svg>`;

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = localStorage.getItem("lanmap_admin_token_v1");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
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
      btn.innerHTML = `${PG_SVG} ${esc(_me.user.username)} <span class="badge ok" style="margin-left:4px">${esc((_me.user.groups || [])[0] || "User")}</span>`;
      btn.title = `Signed in as ${_me.user.displayName}`;
    } else {
      btn.innerHTML = `${PG_SVG} ${esc(t("v34SignInBtn", "Sign In"))}`;
      btn.title = t("v34SignInTitle", "Sign in to Business Mode");
    }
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
        modal.classList.remove("open");
        await loadMe();
        location.reload();
      });
    } else {
      body.innerHTML = `
        <div style="display:flex;flex-direction:column;gap:8px">
          <input id="v34-in-user" type="text" placeholder="${esc(t("v34UserPh", "Username (default: admin)"))}" autocomplete="username" />
          <input id="v34-in-pass" type="password" placeholder="${esc(t("v34PassPh", "Password"))}" autocomplete="current-password" />
          <button type="button" class="btn primary" id="v34-login-submit">🔐 ${esc(t("v34SignInBtn", "Sign In"))}</button>
          ${window.LanMapV35?.getOidcEnabled?.() ? `<a href="/api/v35/oidc/login" class="btn" style="text-align:center;text-decoration:none">🔑 ${esc(t("v35OidcLoginBtn", "Sign in with OIDC / SSO"))}</a>` : ""}
          <div class="hint" id="v34-login-msg"></div>
        </div>
      `;
      const doLogin = async () => {
        const msg = body.querySelector("#v34-login-msg");
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const res = await fetchJson("/api/v34/business/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              username: body.querySelector("#v34-in-user")?.value?.trim() || "",
              password: body.querySelector("#v34-in-pass")?.value || "",
            }),
          });
          if (res.token) {
            try { localStorage.setItem("lanmap_admin_token_v1", res.token); } catch (_) {}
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
    cPg.innerHTML = `
      <div class="settings-card-head">
        <h2>${PG_SVG} ${esc(t("v34PgTitle", "Business Mode — PostgreSQL Backend"))}</h2>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v34-pg-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v34-pg-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v34PgHint", "Enable Business Mode to store topology with optimistic version locking (prevents multi-user overwrites), persistent multi-browser sessions, Security Groups (RBAC), and an Audit Log in PostgreSQL (zero external drivers required)."))}</p>
      <label class="chk" style="margin:4px 0 8px">
        <input type="checkbox" id="v34-bm-en" ${cfg.enabled ? "checked" : ""} />
        <span>${esc(t("v34PgEnable", "Enable Business Mode (PostgreSQL Multi-User)"))}</span>
      </label>
      <div class="v24-row">
        <input id="v34-pg-dsn" type="password" placeholder="${esc(cfg.hasDsn ? (cfg.dsnMasked + " (saved — enter new to replace)") : "postgresql://user:pass@192.168.0.10:5432/lanmap?sslmode=prefer")}" style="flex:1;min-width:240px" />
        <input id="v34-pg-ttl" type="number" min="1" max="720" value="${esc(cfg.sessionTtlHours || 24)}" title="Session TTL (hours)" style="width:74px" />
      </div>
      <div class="v24-row" style="margin-top:8px">
        <button type="button" class="btn xs" id="v34-pg-migrate">🗄 ${esc(t("v34MigrateBtn", "Init Schema & Migrate JSON → PostgreSQL"))}</button>
      </div>
      <div class="hint" id="v34-pg-msg" style="margin-top:6px"></div>
    `;

    cPg.querySelector("#v34-pg-test")?.addEventListener("click", async () => {
      const msg = cPg.querySelector("#v34-pg-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v34/business/test", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ dsn: cPg.querySelector("#v34-pg-dsn")?.value?.trim() || "" }),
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
        if (msg) msg.textContent = `✅ ${t("v34MigratedOk", "Schema ready & topology migrated")} (v${res.version}). Default: ${res.defaultUser} / ${res.defaultPassword}`;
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
        const j = await fetchJson("/api/v34/business/users");
        const groups = j.groups || [];
        const users = j.users || [];
        const gOpts = groups.map((g) => `<label class="chk" style="margin:0"><input type="checkbox" class="v34-u-grp" value="${g.id}" /><span>${esc(g.name)}</span></label>`).join("");
        ugBody.innerHTML = `
          <div style="font-weight:700;margin-bottom:4px">${esc(t("v34AddUserLbl", "Add / Update User"))}</div>
          <div class="v24-row" style="margin-bottom:6px">
            <input id="v34-nu-name" type="text" placeholder="${esc(t("v34UserPh", "Username"))}" style="width:120px" />
            <input id="v34-nu-disp" type="text" placeholder="${esc(t("v34DispPh", "Display Name"))}" style="width:130px" />
            <input id="v34-nu-pass" type="password" placeholder="${esc(t("v34PassPh", "Password"))}" style="width:120px" />
            <button type="button" class="btn xs primary" id="v34-nu-save">＋ ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px">${gOpts}</div>
          <div style="font-weight:700;margin-bottom:4px">${esc(t("v34UsersListLbl", "Accounts"))} (${users.length})</div>
          <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:10px">
            ${users.map((u) => {
              const gNames = (u.groupIds || []).map((gid) => (groups.find((g) => g.id === gid) || {}).name || gid).join(", ");
              return `<div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08)">
                <span><b>${esc(u.username)}</b> (${esc(u.display_name || "")}) · <span class="badge">${esc(gNames || "No group")}</span></span>
                ${u.username !== "admin" ? `<button type="button" class="btn xs danger v34-u-del" data-id="${u.id}">🗑</button>` : ""}
              </div>`;
            }).join("")}
          </div>
          <div style="font-weight:700;margin-bottom:4px">${esc(t("v34GroupsLbl", "Security Groups"))} (${groups.length})</div>
          <div style="display:flex;flex-direction:column;gap:4px">
            ${groups.map((g) => `<div style="padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08);font-size:11.5px"><b>${esc(g.name)}</b> — <code>${esc((g.permissions || []).join(", "))}</code></div>`).join("")}
          </div>
        `;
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
                isActive: true,
              }),
            });
            loadAdminPanels();
          } catch (e) { alert(trMsg(e.message)); }
        });
        ugBody.querySelectorAll(".v34-u-del").forEach((b) => {
          b.addEventListener("click", async () => {
            try {
              await fetchJson("/api/v34/business/users/delete", {
                method: "POST",
                headers: adminHeaders(),
                body: JSON.stringify({ id: Number(b.dataset.id) }),
              });
              loadAdminPanels();
            } catch (e) { alert(trMsg(e.message)); }
          });
        });
      } catch (e) {
        ugBody.innerHTML = `<span style="color:#f87171">❌ ${esc(trMsg(e.message))}</span>`;
      }
    }

    if (saBody) {
      try {
        const j = await fetchJson("/api/v34/business/sessions");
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
            } catch (e) { alert(trMsg(e.message)); }
          });
        });
      } catch (e) {
        saBody.innerHTML = `<span style="color:#f87171">❌ ${esc(trMsg(e.message))}</span>`;
      }
    }
  }

  async function loadConfig() {
    try {
      const j = await fetchJson("/api/v34/business/config");
      _cfg = j.config || {};
      mountBusinessSettingsCards();
      loadAdminPanels();
      renderTopbarUserBadge();
    } catch (_) {}
  }

  async function loadMe() {
    try {
      _me = await fetchJson("/api/v34/business/me", { headers: adminHeaders() });
      renderTopbarUserBadge();
    } catch (_) {}
  }

  function refreshLanguage() {
    mountBusinessSettingsCards();
    loadAdminPanels();
    renderTopbarUserBadge();
  }

  window.LanMapBusiness = { PG_SVG, refreshLanguage, loadConfig, loadMe, openLoginModal };

  function boot() {
    loadConfig();
    loadMe();
    document.getElementById("tab-settings")?.addEventListener("click", () => loadConfig());
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
