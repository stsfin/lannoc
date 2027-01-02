/* Z9 Control Center — Business Mode (Settings): the SQL database with the map, accounts and audit log. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchOk, newSettingsCard, cardError, dbTlsOf, say } = window.Z9Core;
  const BM = window.Z9Business;
  const ID = "settings-v34-pg-card";
  const MSG = "v34-pg-msg";
  const title = () => `${BM.DB_SVG} ${esc(t("bizDbPgTitle", "Business Mode — SQL Multi-User Backend"))}`;
  const EXAMPLES = {
    postgresql: "postgresql://user:pass@192.168.0.10:5432/lanmap?sslmode=prefer",
    mysql: "mysql://user:pass@192.168.0.10:3306/lanmap",
    mssql: "mssql://sa:pass@192.168.0.10:1433/lanmap",
    sqlite: "sqlite://business.db",
  };
  const FIELDS = ["v34-bm-en", "v34-db-engine", "v34-pg-ttl", "v34-pg-dsn", "v34-db-tls"];
  const BUTTONS = ["v34-pg-save", "v34-pg-test", "v34-pg-migrate"];
  const el = (id) => document.getElementById(id);
  const readOnly = () => Boolean(window.Z9ViewLock?.isReadOnly?.() || document.body.classList.contains("readonly-mode"));

  let typed = false; // somebody has changed a field and not saved it
  let busy = false;

  const engineOf = (cfg) => (EXAMPLES[cfg.engine] ? cfg.engine : "postgresql");
  const engines = () => [
    ["postgresql", "🐘", t("bizDbBmOptPg", "PostgreSQL (External SQL — Recommended)")],
    ["mysql", "🐬", t("bizDbBmOptMysql", "MySQL / MariaDB (External SQL)")],
    ["mssql", "🗄️", t("bizDbBmOptMssql", "Microsoft SQL Server (MSSQL)")],
    ["sqlite", "📦", t("bizDbBmOptSqlite", "Bundled SQLite (Windows / RDS Fallback)")],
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
    const badge = !cfg.enabled ? t("notConfiguredLabel", "Not Configured") : { sqlite: "SQLite", mysql: "MySQL", mssql: "MSSQL" }[engine] || t("commonTotpOn", "Enabled");
    const placeholder = cfg.hasDsn ? t("bizDbDsnSavedPh", "{dsn} (saved; type a new one to replace it)", { dsn: cfg.dsnMasked || "••••" }) : EXAMPLES[engine];
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${title()}</h2>
          <span class="badge ${cfg.enabled ? "ok" : ""}" id="v34-pg-badge">${esc(badge)}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v34-pg-test">🧪 ${esc(t("commonAzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v34-pg-save">💾 ${esc(t("commonSave", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("bizDbPgHint", "Keeps the map, sign-ins, user groups and audit log in an SQL database (PostgreSQL, MySQL/MariaDB, MSSQL or the built-in SQLite), so several people can work at the same time without overwriting each other's changes."))}</p>
      ${BM.onlyHereHtml(true)}
      <label class="chk" style="margin:4px 0 8px">
        <input type="checkbox" id="v34-bm-en" ${cfg.enabled ? "checked" : ""} />
        <span>${esc(t("bizDbPgEnable", "Enable Business Mode (SQL-Backed Multi-User)"))}</span>
      </label>
      <div class="v24-row" style="margin-bottom:6px">
        <select id="v34-db-engine" class="btn xs" style="min-width:260px">${engines().map(([id, icon, name]) => `<option value="${id}" ${id === engine ? "selected" : ""}>${icon} ${esc(name)}</option>`).join("")}</select>
        <button type="button" class="btn xs" id="v34-db-help" title="${esc(t("bizDbCmpTitle", "PostgreSQL vs. Bundled SQLite — Pros & Cons"))}">❓</button>
        <input id="v34-pg-ttl" type="number" min="1" max="720" value="${esc(cfg.sessionTtlHours || 24)}" title="${esc(t("bizDbTtlLbl", "How long a sign-in lasts (hours)"))}" style="width:74px" />
      </div>
      <div id="v34-sqlite-warn" style="margin:0 0 8px;padding:8px 10px;border:1px solid #f59e0b;border-radius:8px;background:rgba(245,158,11,.10);color:var(--amber,#fbbf24);font-size:11.5px;line-height:1.45">
        ⚠️ ${esc(t("bizDbSqliteWarn", "External SQL server (PostgreSQL) is strongly recommended for production and multi-host deployments. Bundled SQLite (WAL mode) is intended as a zero-setup fallback for single-host Windows / RDS environments."))}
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
        <button type="button" class="btn xs" id="v34-pg-migrate">🗄 ${esc(t("bizDbMigrateBtn", "Init Schema & Migrate JSON → SQL"))}</button>
      </div>
      <div class="hint" id="${MSG}" style="margin-top:6px"></div>`;
    card.dataset.loaded = "1";
    typed = false;
    showEngine(engine, cfg.tlsMode);
    for (const id of FIELDS) el(id).addEventListener("input", () => { typed = true; });
    el("v34-db-help").addEventListener("click", () => window.Z9Features.open("dbcompare", () => window.Z9DatabaseCompare.open()));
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
    say(MSG, t("commonLoading", "Loading…"));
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
    const more = res.accountsLeft ? t("bizDbAccountsLeft", "The database did not answer, so its accounts could not be copied. Add an account for yourself now, before you sign out.")
      : res.otherPassword?.length ? t("bizDbOtherPw", "These accounts were already in the database and keep the password they have there: {names}.", { names: res.otherPassword.join(", ") }) : "";
    const data = res.dataLeft ? t("bizDbDataLeft", "The old database did not answer, so what was written in the CMDB could not be copied from it.") : "";
    return `${t("commonSavedTick", "✓ Saved.")}${[more, data].filter(Boolean).map((x) => ` ⚠️ ${x}`).join("")}`;
  }

  async function migrate() {
    if (!(await window.Z9UI.confirm(t("migrateAsk", "Write this map into the database? It replaces the map that is there now; earlier versions stay in the database.")))) return "";
    const { dsn, tlsMode } = values();
    const res = await post("migrate", { dsn, tlsMode });
    window.dispatchEvent(new Event("z9:accounts-changed"));
    // The password only comes when this run created the admin account: shown once, never stored in clear.
    return `✅ ${t("bizDbMigratedOk", "Schema ready & topology migrated")} (v${res.version}).`
      + (res.defaultPassword ? " " + t("bizDbMigrateAdminPw", "Sign in as {user} with the password {pw}. It is shown only once: note it down, or set your own under Users & Security Groups.", { user: res.defaultUser, pw: res.defaultPassword }) : "");
  }

  // Without administrator rights the card can only be read.
  function lock() {
    if (!el("v34-bm-en")) return;
    const ro = readOnly();
    const why = ro ? t("baselineAuthReq", "Sign in as an administrator, or use an API key.") : "";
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

  window.addEventListener("z9:langchange", () => {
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
