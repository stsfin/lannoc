/* Z9 Control Center — First-Run Onboarding Wizard (reads strings from window.Z9I18n) */
(function () {
  "use strict";

  const FALLBACK = {
    obBadge: "WELCOME TO Z9 Control Center",
    obTitle: "Set Up Your Network Map",
    obSubtitle: "Choose your language, theme, and how you want to start exploring your network.",
    obLangEn: "🇬🇧 English",
    obLangFi: "🇫🇮 Suomi",
    obThemeLabel: "Theme",
    obDetectedLabel: "Detected Local Network",
    obCustomRangeOpt: "✏️ Custom range (CIDR)…",
    obCustomSubnetPlaceholder: "e.g. 192.168.0.0/24",
    obInvalidSubnet: "Invalid subnet CIDR (e.g. 192.168.0.0/24)",
    obMacLookupLabel: "Run MAC device recognition (SLOW — queries MAC vendor API during initial scan)",
    obResetConfirm: "Reset all settings, integrations, and topology to start from scratch in fresh-install onboarding mode?",
    obResetNote: "The map is backed up first, the settings are not: export a migration bundle if you may need them. The accounts are removed too. To set the server up again you need the setup token that Z9 Control Center writes to its log and to setup-token.txt in its data folder. Endpoints, tickets and history stay.",
    obResetFailed: "Reset failed: ",
    obResetModalTitle: "🔄 Reset & Start from Scratch",
    obResetCheckLabel: "I understand this will erase all settings, integrations, and topology.",
    obResetConfirmBtn: "🔄 Reset Everything",
    obResetCancelBtn: "Cancel",
    obDemoTitle: "Load Sample Demo Network",
    obDemoDesc: "Explore a pre-built homelab topology with switches, PoE ports, Wi-Fi APs, NAS, and Zigbee devices — great for testing 3D Flyby, Lenses & Patch Panels.",
    obScanTitle: "Scan My Network Now",
    obScanDesc: "Create a clean map for your detected subnet and run an automatic OS discovery scan (ICMP + ARP / PowerShell / nmap) right away.",
    obBlankTitle: "Start with Blank Map",
    obBlankDesc: "Begin with just Internet (WAN) + Main Router and add or wire devices manually.",
    obApplying: "Setting up your workspace…",
    obScanning: "Scanning your local network…",
    obScanStage1: "Initializing clean topology…",
    obScanStage2: "Sweeping subnet (ICMP ping)…",
    obScanStage3: "Reading ARP / PowerShell / nmap neighbors…",
    obScanStage4: "Enriching MAC vendors & hostnames…",
    obScanDone: "Scan complete! Opening map…",
    obErrorPrefix: "Setup failed: ",
    obTip: "Tip: Press W for Wallboard, F for 3D Flyby, or open ⚙️ Settings anytime to connect routers, switches, or smart-home hubs.",
    defaultRoomNetwork: "Network"
  };

  function tr(key) {
    return window.Z9I18n?.t?.(`ui.${key}`, FALLBACK[key]) || FALLBACK[key] || key;
  }

  const ALL_LANGS = ["en", "fi", "sv", "de", "fr", "cs", "it", "pl", "et", "lv", "lt", "nb", "da", "nl", "el", "bg", "hu", "sk", "sl", "ga", "mt", "uk", "sq", "is", "sr", "es", "pt", "hi", "th", "ko", "ja",
    "ro", "hr", "tr", "pt-br", "id", "fil", "zh-cn", "zh-tw", "ar", "ur"];
  let appRef = null;
  let overlayEl = null;
  let currentLang = "en";
  let currentTheme = "charcoal";
  let subnetMode = "auto";
  let customSubnet = "";
  let runMacLookup = false;
  let businessModeOn = false;
  let businessEngine = "postgresql";
  let businessDsn = "";
  let statusInfo = {
    detectedSubnet: "",
    detectedGateway: "",
    detectedSubnets: [],
    hasDemo: true,
  };

  function renderModal() {
    if (!overlayEl) return;
    overlayEl.innerHTML = `
      <div class="ob-card" role="dialog" aria-modal="true">
        <div class="ob-top-row">
          <div class="ob-badge">${tr("obBadge")}</div>
          <select id="ob-lang" class="ob-lang-select" aria-label="${window.Z9I18n?.t?.("ui.languageLabel", "Language") || "Language"}">
            <option value="en"${currentLang === "en" ? " selected" : ""}>🇬🇧 English</option>
            <option value="fi"${currentLang === "fi" ? " selected" : ""}>🇫🇮 Suomi</option>
            <option value="sv"${currentLang === "sv" ? " selected" : ""}>🇸🇪 Svenska</option>
            <option value="de"${currentLang === "de" ? " selected" : ""}>🇩🇪 Deutsch</option>
            <option value="fr"${currentLang === "fr" ? " selected" : ""}>🇫🇷 Français</option>
            <option value="cs"${currentLang === "cs" ? " selected" : ""}>🇨🇿 Čeština</option>
            <option value="it"${currentLang === "it" ? " selected" : ""}>🇮🇹 Italiano</option>
            <option value="pl"${currentLang === "pl" ? " selected" : ""}>🇵🇱 Polski</option>
            <option value="et"${currentLang === "et" ? " selected" : ""}>🇪🇪 Eesti</option>
            <option value="lv"${currentLang === "lv" ? " selected" : ""}>🇱🇻 Latviešu</option>
            <option value="lt"${currentLang === "lt" ? " selected" : ""}>🇱🇹 Lietuvių</option>
            <option value="nb"${currentLang === "nb" ? " selected" : ""}>🇳🇴 Norsk (Bokmål)</option>
            <option value="da"${currentLang === "da" ? " selected" : ""}>🇩🇰 Dansk</option>
            <option value="nl"${currentLang === "nl" ? " selected" : ""}>🇳🇱 Nederlands</option>
            <option value="el"${currentLang === "el" ? " selected" : ""}>🇬🇷 Ελληνικά</option>
            <option value="bg"${currentLang === "bg" ? " selected" : ""}>🇧🇬 Български</option>
            <option value="hu"${currentLang === "hu" ? " selected" : ""}>🇭🇺 Magyar</option>
            <option value="sk"${currentLang === "sk" ? " selected" : ""}>🇸🇰 Slovenčina</option>
            <option value="sl"${currentLang === "sl" ? " selected" : ""}>🇸🇮 Slovenščina</option>
            <option value="ga"${currentLang === "ga" ? " selected" : ""}>🇮🇪 Gaeilge</option>
            <option value="mt"${currentLang === "mt" ? " selected" : ""}>🇲🇹 Malti</option>
            <option value="uk"${currentLang === "uk" ? " selected" : ""}>🇺🇦 Українська</option>
            <option value="sq"${currentLang === "sq" ? " selected" : ""}>🇦🇱 Shqip</option>
            <option value="is"${currentLang === "is" ? " selected" : ""}>🇮🇸 Íslenska</option>
            <option value="sr"${currentLang === "sr" ? " selected" : ""}>🇷🇸 Srpski</option>
            <option value="es"${currentLang === "es" ? " selected" : ""}>🇪🇸 Español</option>
            <option value="pt"${currentLang === "pt" ? " selected" : ""}>🇵🇹 Português (Portugal)</option>
            <option value="hi"${currentLang === "hi" ? " selected" : ""}>🇮🇳 हिन्दी</option>
            <option value="th"${currentLang === "th" ? " selected" : ""}>🇹🇭 ไทย</option>
            <option value="ko"${currentLang === "ko" ? " selected" : ""}>🇰🇷 한국어</option>
            <option value="ja"${currentLang === "ja" ? " selected" : ""}>🇯🇵 日本語</option>
            <option value="ro"${currentLang === "ro" ? " selected" : ""}>🇷🇴 Română</option>
            <option value="hr"${currentLang === "hr" ? " selected" : ""}>🇭🇷 Hrvatski</option>
            <option value="tr"${currentLang === "tr" ? " selected" : ""}>🇹🇷 Türkçe</option>
            <option value="pt-br"${currentLang === "pt-br" ? " selected" : ""}>🇧🇷 Português (Brasil)</option>
            <option value="id"${currentLang === "id" ? " selected" : ""}>🇮🇩 Bahasa Indonesia</option>
            <option value="fil"${currentLang === "fil" ? " selected" : ""}>🇵🇭 Filipino</option>
            <option value="zh-cn"${currentLang === "zh-cn" ? " selected" : ""}>🇨🇳 简体中文</option>
            <option value="zh-tw"${currentLang === "zh-tw" ? " selected" : ""}>🇹🇼 繁體中文</option>
            <option value="ar"${currentLang === "ar" ? " selected" : ""}>🇸🇦 العربية</option>
            <option value="ur"${currentLang === "ur" ? " selected" : ""}>🇵🇰 اردو</option>
          </select>
        </div>
        <h2 class="ob-title">${tr("obTitle")}</h2>
        <p class="ob-sub">${tr("obSubtitle")}</p>

        <div class="ob-prefs">
          <div class="ob-pref-item">
            <label for="ob-theme">${tr("obThemeLabel")}</label>
            <select id="ob-theme">
              <option value="charcoal"${currentTheme === "charcoal" || currentTheme === "dark" ? " selected" : ""}>${window.Z9I18n?.t?.("ui.themeCharcoal", "🌑 Dark (Charcoal)") || "🌑 Dark (Charcoal)"}</option>
              <option value="navy"${currentTheme === "navy" ? " selected" : ""}>${window.Z9I18n?.t?.("ui.themeNavy", "🌌 Dark (Navy)") || "🌌 Dark (Navy)"}</option>
              <option value="slate"${currentTheme === "slate" ? " selected" : ""}>${window.Z9I18n?.t?.("ui.themeSlate", "🌫️ Soft Light (Slate)") || "🌫️ Soft Light (Slate)"}</option>
              <option value="paper"${currentTheme === "paper" ? " selected" : ""}>${window.Z9I18n?.t?.("ui.themePaper", "📜 Soft Light (Paper)") || "📜 Soft Light (Paper)"}</option>
              <option value="light"${currentTheme === "light" ? " selected" : ""}>${window.Z9I18n?.t?.("ui.themeLight", "☀️ Light") || "☀️ Light"}</option>
            </select>
          </div>
          <div class="ob-pref-item">
            <label for="ob-subnet-mode">${tr("obDetectedLabel")}</label>
            <select id="ob-subnet-mode">
              ${statusInfo.detectedSubnets.map((n, idx) => {
                const val = `preset:${n.subnet}`;
                const sel = (subnetMode === val || (subnetMode === "auto" && idx === 0)) ? " selected" : "";
                return `<option value="${val}"${sel}>${n.subnet} · ${n.gateway}</option>`;
              }).join("")}
              <option value="custom"${subnetMode === "custom" ? " selected" : ""}>${tr("obCustomRangeOpt")}</option>
            </select>
            <input id="ob-custom-subnet" type="text" class="ob-subnet-input${subnetMode === "custom" ? " active" : ""}" value="${(customSubnet || statusInfo.detectedSubnet || "").replace(/"/g, "&quot;")}" placeholder="${tr("obCustomSubnetPlaceholder")}" spellcheck="false" autocomplete="off" />
          </div>
          <label class="ob-mac-check">
            <input type="checkbox" id="ob-mac-lookup"${runMacLookup ? " checked" : ""} />
            <span>${window.Z9Icons.svgIcon("search", 14)}${tr("obMacLookupLabel")}</span>
          </label>
        </div>

        <div class="ob-prefs" style="display:block;margin-bottom:14px">
          <label class="ob-mac-check" style="margin:0;justify-content:space-between;width:100%">
            <span class="ob-choice-title" style="margin:0">${window.Z9Icons.svgIcon("building", 15)}${window.Z9I18n?.t?.("ui.bizDbPgEnable", "Enable Business Mode (SQL-Backed Multi-User)") || "Enable Business Mode (SQL-Backed Multi-User)"}</span>
            <input type="checkbox" id="ob-bm-toggle"${businessModeOn ? " checked" : ""} />
          </label>
          <div class="ob-choice-desc" style="margin-top:4px">${window.Z9I18n?.t?.("ui.setHubBusinessDesc", "Multi-user SQL backend (PostgreSQL, MySQL, MSSQL, SQLite), Security Groups (RBAC), persistent sessions, conflict-safe topology locking, and Audit Log.") || "Multi-user SQL backend (PostgreSQL, MySQL, MSSQL, SQLite), Security Groups (RBAC), persistent sessions, conflict-safe topology locking, and Audit Log."}</div>
          <div id="ob-bm-box" style="display:${businessModeOn ? "flex" : "none"};gap:8px;align-items:center;margin-top:10px;flex-wrap:wrap">
            <div id="ob-bm-team" style="width:100%">${window.Z9Business?.onlyHereHtml(true) || ""}</div>
            <div style="display:flex;gap:6px;align-items:center;width:100%">
              <select id="ob-bm-engine" class="ob-select" style="flex:1;max-width:340px">
                <option value="postgresql"${businessEngine === "postgresql" ? " selected" : ""}>🐘 ${window.Z9I18n?.t?.("ui.bizDbBmOptPg", "PostgreSQL (External SQL — Recommended)") || "PostgreSQL (External SQL — Recommended)"}</option>
                <option value="mysql"${businessEngine === "mysql" ? " selected" : ""}>🐬 ${window.Z9I18n?.t?.("ui.bizDbBmOptMysql", "MySQL / MariaDB (External SQL)") || "MySQL / MariaDB (External SQL)"}</option>
                <option value="mssql"${businessEngine === "mssql" ? " selected" : ""}>🗄️ ${window.Z9I18n?.t?.("ui.bizDbBmOptMssql", "Microsoft SQL Server (MSSQL)") || "Microsoft SQL Server (MSSQL)"}</option>
                <option value="sqlite"${businessEngine === "sqlite" ? " selected" : ""}>📦 ${window.Z9I18n?.t?.("ui.bizDbBmOptSqlite", "Bundled SQLite (Windows / RDS Fallback)") || "Bundled SQLite (Windows / RDS Fallback)"}</option>
              </select>
              <button type="button" class="btn xs" id="ob-bm-db-help" title="${window.Z9I18n?.t?.("ui.bizDbCmpTitle", "PostgreSQL vs. Bundled SQLite — Pros & Cons") || "PostgreSQL vs. Bundled SQLite — Pros & Cons"}">❓</button>
            </div>
            <div id="ob-bm-sqlite-warn" style="display:${businessEngine === "sqlite" ? "block" : "none"};width:100%;padding:7px 10px;border:1px solid #f59e0b;border-radius:8px;background:rgba(245,158,11,.10);color:var(--amber);font-size:11px;line-height:1.4">
              ⚠️ ${window.Z9I18n?.t?.("ui.bizDbSqliteWarn", "External SQL server (PostgreSQL) is strongly recommended for production and multi-host deployments. Bundled SQLite (WAL mode) is intended as a zero-setup fallback for single-host Windows / RDS environments.") || "External SQL server (PostgreSQL) is strongly recommended for production and multi-host deployments. Bundled SQLite (WAL mode) is intended as a zero-setup fallback for single-host Windows / RDS environments."}
            </div>
            <input id="ob-bm-dsn" type="text" class="ob-subnet-input active" style="display:${businessEngine === "sqlite" ? "none" : "block"};flex:1;min-width:240px;margin:0" value="${(businessDsn || "").replace(/"/g, "&quot;")}" placeholder="postgresql://user:pass@192.168.0.10:5432/lanmap?sslmode=prefer" spellcheck="false" autocomplete="off" />
            <select id="ob-bm-tls" class="ob-select" style="display:${businessEngine === "sqlite" ? "none" : "inline-block"};max-width:220px" title="${window.Z9I18n?.t?.("ui.bmTlsLabel", "Encryption:") || "Encryption:"}">
              ${businessEngine === "mssql" ? `
                <option value="require" selected>${window.Z9I18n?.t?.("ui.bmTlsRequire", "Encrypted") || "Encrypted"}</option>
                <option value="verify-full">${window.Z9I18n?.t?.("ui.bmTlsVerify", "Encrypted (check certificate)") || "Encrypted (check certificate)"}</option>
              ` : `
                <option value="prefer" selected>${window.Z9I18n?.t?.("ui.bmTlsAuto", "Automatic") || "Automatic"}</option>
                <option value="require">${window.Z9I18n?.t?.("ui.bmTlsRequire", "Encrypted") || "Encrypted"}</option>
                <option value="verify-full">${window.Z9I18n?.t?.("ui.bmTlsVerify", "Encrypted (check certificate)") || "Encrypted (check certificate)"}</option>
                <option value="disable">${window.Z9I18n?.t?.("ui.bmTlsDisable", "Never encrypted") || "Never encrypted"}</option>
              `}
            </select>
            <button type="button" class="btn xs" id="ob-bm-test" style="display:${businessEngine === "sqlite" ? "none" : ""}">🧪 ${window.Z9I18n?.t?.("ui.commonAzureTestBtn", "Test") || "Test"}</button>
            <span id="ob-bm-msg" class="hint" style="font-size:11px;width:100%"></span>
          </div>
        </div>

        <div class="ob-choices">
          <button type="button" class="ob-choice-btn" data-ob-action="scan">
            <div class="ob-choice-ico">${window.Z9Icons.svgIcon("radar", 24, true)}</div>
            <div>
              <div class="ob-choice-title">${tr("obScanTitle")}</div>
              <div class="ob-choice-desc">${tr("obScanDesc")}</div>
            </div>
          </button>
          <button type="button" class="ob-choice-btn" data-ob-action="blank">
            <div class="ob-choice-ico">${window.Z9Icons.svgIcon("map", 24, true)}</div>
            <div>
              <div class="ob-choice-title">${tr("obBlankTitle")}</div>
              <div class="ob-choice-desc">${tr("obBlankDesc")}</div>
            </div>
          </button>
          ${statusInfo.hasDemo ? `
          <button type="button" class="ob-choice-btn" data-ob-action="demo">
            <div class="ob-choice-ico">${window.Z9Icons.svgIcon("gamepad2", 24, true)}</div>
            <div>
              <div class="ob-choice-title">${tr("obDemoTitle")}</div>
              <div class="ob-choice-desc">${tr("obDemoDesc")}</div>
            </div>
          </button>` : ""}
          <button type="button" class="ob-choice-btn" data-ob-action="enterprise-demo">
            <div class="ob-choice-ico">${window.Z9Icons.svgIcon("building2", 24, true)}</div>
            <div>
              <div class="ob-choice-title">${window.Z9I18n?.t?.("ui.onboardObEntTitle", "Enterprise Multi-Site Demo") || "Enterprise Multi-Site Demo"}</div>
              <div class="ob-choice-desc">${window.Z9I18n?.t?.("ui.onboardObEntDesc", "HQ Campus (3 floors) + Branch Office, Dual-WAN ISPs, VLANs & core/access switches.") || "HQ Campus (3 floors) + Branch Office, Dual-WAN ISPs, VLANs & core/access switches."}</div>
            </div>
          </button>
        </div>

        <div class="ob-status" id="ob-status"></div>
        <div class="ob-progress-wrap" id="ob-progress-wrap">
          <div class="ob-progress-head">
            <span id="ob-progress-stage"></span>
            <span class="ob-progress-pct" id="ob-progress-pct">0%</span>
          </div>
          <div class="ob-progress-track">
            <div class="ob-progress-fill" id="ob-progress-fill"></div>
          </div>
        </div>
        <div class="ob-tip">${tr("obTip")}</div>
      </div>
    `;

    overlayEl.querySelector("#ob-lang")?.addEventListener("change", (ev) => {
      const chosen = ev.target.value;
      currentLang = ALL_LANGS.includes(chosen) ? chosen : "en";
      try {
        window.Z9I18n?.setLang?.(currentLang, { skipSave: true });
      } catch (_) {}
      renderModal();
    });

    overlayEl.querySelector("#ob-subnet-mode")?.addEventListener("change", (ev) => {
      subnetMode = ev.target.value || "auto";
      const inp = overlayEl.querySelector("#ob-custom-subnet");
      if (inp) {
        inp.classList.toggle("active", subnetMode === "custom");
        if (subnetMode === "custom") {
          if (!inp.value.trim()) inp.value = statusInfo.detectedSubnet || "192.168.0.0/24";
          customSubnet = inp.value.trim();
          inp.focus();
          inp.select();
        }
      }
    });

    overlayEl.querySelector("#ob-custom-subnet")?.addEventListener("input", (ev) => {
      customSubnet = ev.target.value.trim();
    });

    overlayEl.querySelector("#ob-mac-lookup")?.addEventListener("change", (ev) => {
      runMacLookup = Boolean(ev.target.checked);
    });

    overlayEl.querySelector("#ob-bm-toggle")?.addEventListener("change", (ev) => {
      businessModeOn = Boolean(ev.target.checked);
      const box = overlayEl.querySelector("#ob-bm-box");
      if (box) box.style.display = businessModeOn ? "flex" : "none";
      overlayEl.querySelector("#ob-bm-team").innerHTML = window.Z9Business?.onlyHereHtml(true) || ""; // the page may not have known it earlier
    });

    overlayEl.querySelector("#ob-bm-db-help")?.addEventListener("click", () => {
      window.Z9Features.open("dbcompare", () => window.Z9DatabaseCompare.open());
    });

    overlayEl.querySelector("#ob-bm-engine")?.addEventListener("change", (ev) => {
      businessEngine = ["sqlite", "mysql", "mssql"].includes(ev.target.value) ? ev.target.value : "postgresql";
      const warn = overlayEl.querySelector("#ob-bm-sqlite-warn");
      const dsnIn = overlayEl.querySelector("#ob-bm-dsn");
      const tlsSel = overlayEl.querySelector("#ob-bm-tls");
      const testBtn = overlayEl.querySelector("#ob-bm-test");
      const msg = overlayEl.querySelector("#ob-bm-msg");
      if (warn) warn.style.display = businessEngine === "sqlite" ? "block" : "none";
      if (testBtn) testBtn.style.display = businessEngine === "sqlite" ? "none" : "";
      if (tlsSel) {
        tlsSel.style.display = businessEngine === "sqlite" ? "none" : "inline-block";
        const ti = (k, fb) => window.Z9I18n?.t?.("ui." + k, fb) || fb;
        const opts = businessEngine === "mssql"
          ? [["require", ti("bmTlsRequire", "Encrypted")], ["verify-full", ti("bmTlsVerify", "Encrypted (check certificate)")]]
          : [["prefer", ti("bmTlsAuto", "Automatic")], ["require", ti("bmTlsRequire", "Encrypted")], ["verify-full", ti("bmTlsVerify", "Encrypted (check certificate)")], ["disable", ti("bmTlsDisable", "Never encrypted")]];
        tlsSel.innerHTML = opts.map(([v, lbl]) => `<option value="${v}">${lbl}</option>`).join("");
      }
      if (msg) msg.textContent = "";
      if (dsnIn) {
        if (businessEngine === "sqlite") {
          dsnIn.style.display = "none";
          dsnIn.value = "sqlite://business.db";
          businessDsn = "sqlite://business.db";
        } else {
          dsnIn.style.display = "block";
          dsnIn.placeholder = businessEngine === "mysql"
            ? "mysql://user:pass@192.168.0.10:3306/lanmap"
            : (businessEngine === "mssql" ? "mssql://sa:pass@192.168.0.10:1433/lanmap" : "postgresql://user:pass@192.168.0.10:5432/lanmap?sslmode=prefer");
          if (dsnIn.value.trim().toLowerCase().startsWith("sqlite://")) {
            dsnIn.value = "";
            businessDsn = "";
          }
        }
      }
    });

    overlayEl.querySelector("#ob-bm-dsn")?.addEventListener("input", (ev) => {
      businessDsn = ev.target.value || "";
    });

    overlayEl.querySelector("#ob-bm-dsn")?.addEventListener("input", (ev) => {
      const mode = window.Z9Core.dbTlsOf(ev.target.value), sel = overlayEl.querySelector("#ob-bm-tls");
      if (sel && [...sel.options].some((x) => x.value === mode)) sel.value = mode;
    });
    overlayEl.querySelector("#ob-bm-test")?.addEventListener("click", async () => {
      const msg = overlayEl.querySelector("#ob-bm-msg");
      const dsn = (overlayEl.querySelector("#ob-bm-dsn")?.value || "").trim();
      if (msg) msg.textContent = window.Z9I18n?.t?.("ui.commonLoading", "Loading…") || "Loading…";
      try {
        const tlsMode = overlayEl.querySelector("#ob-bm-tls")?.value || "";
        const r = await fetch("/api/v34/business/test", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ dsn, tlsMode }),
        });
        const j = await r.json().catch(() => ({}));
        if (!r.ok || !j.ok) throw window.Z9Core.errorFrom(j, r.status);
        if (msg) msg.textContent = `✅ ${j.database || "PostgreSQL"} — ${(j.version || "").split(",")[0]}`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + (e.message || e);
      }
    });

    overlayEl.querySelector("#ob-theme")?.addEventListener("change", (ev) => {
      const val = ev.target.value;
      currentTheme = ["charcoal", "navy", "slate", "paper", "light"].includes(val) ? val : "charcoal";
      try {
        document.documentElement.setAttribute("data-theme", currentTheme);
        localStorage.setItem("z9_theme_v1", currentTheme);
        const themeSel = document.getElementById("theme-select");
        if (themeSel) {
          themeSel.value = currentTheme;
          themeSel.dispatchEvent(new Event("change"));
        }
      } catch (_) {}
    });

    overlayEl.querySelectorAll("[data-ob-action]").forEach((btn) => {
      btn.addEventListener("click", () => handleAction(btn.getAttribute("data-ob-action")));
    });
  }

  function isValidIpv4Cidr(cidr) {
    const m = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\/(\d{1,2})$/.exec((cidr || "").trim());
    if (!m) return false;
    for (let i = 1; i <= 4; i++) {
      const oct = Number(m[i]);
      if (oct < 0 || oct > 255) return false;
    }
    const prefix = Number(m[5]);
    return prefix >= 8 && prefix <= 30;
  }

  async function handleAction(action) {
    const statusEl = overlayEl?.querySelector("#ob-status");
    const progWrap = overlayEl?.querySelector("#ob-progress-wrap");
    const progStage = overlayEl?.querySelector("#ob-progress-stage");
    const progPct = overlayEl?.querySelector("#ob-progress-pct");
    const progFill = overlayEl?.querySelector("#ob-progress-fill");
    let chosenSubnet = "";
    if (action === "scan" || action === "blank") {
      if (subnetMode === "custom") {
        chosenSubnet = (overlayEl?.querySelector("#ob-custom-subnet")?.value || customSubnet || "").trim();
        if (!isValidIpv4Cidr(chosenSubnet)) {
          if (statusEl) {
            statusEl.className = "ob-status err";
            statusEl.textContent = `${tr("obErrorPrefix")}${tr("obInvalidSubnet")}`;
          }
          overlayEl?.querySelector("#ob-custom-subnet")?.focus();
          return;
        }
      } else if (subnetMode.startsWith("preset:")) {
        chosenSubnet = subnetMode.slice(7);
      } else {
        chosenSubnet = statusInfo.detectedSubnet || "";
      }
    }
    const buttons = overlayEl?.querySelectorAll("button") || [];
    buttons.forEach((b) => { b.disabled = true; });
    if (statusEl) {
      statusEl.className = "ob-status";
      statusEl.textContent = action === "scan" ? tr("obScanning") : tr("obApplying");
    }

    let timer = null;
    let pct = 0;
    const setProgress = (val, stageKey) => {
      pct = Math.max(pct, Math.min(100, Math.round(val)));
      if (progFill) progFill.style.width = `${pct}%`;
      if (progPct) progPct.textContent = `${pct}%`;
      if (progStage && stageKey) progStage.textContent = tr(stageKey);
    };

    if (action === "scan" && progWrap) {
      progWrap.classList.add("active");
      setProgress(5, "obScanStage1");
      const startedAt = Date.now();
      timer = setInterval(() => {
        const elapsed = (Date.now() - startedAt) / 1000;
        // Asymptotic curve up to 94% so progress always feels alive without stalling at 99%
        const nextPct = Math.min(94, 5 + 89 * (1 - Math.exp(-elapsed / 4.2)));
        let stage = "obScanStage1";
        if (nextPct >= 72) stage = "obScanStage4";
        else if (nextPct >= 45) stage = "obScanStage3";
        else if (nextPct >= 15) stage = "obScanStage2";
        setProgress(nextPct, stage);
      }, 200);
    }

    try {
      const said = async (resp) => {
        const j = await resp.json().catch(() => ({}));
        if (!resp.ok || !j.ok) throw window.Z9Core.errorFrom(j, resp.status);
        return j;
      };
      const post = (path, body) => fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then(said);
      const dsnVal = !businessModeOn ? "" : businessEngine === "sqlite" ? "sqlite://business.db" : (overlayEl?.querySelector("#ob-bm-dsn")?.value || businessDsn || "").trim();
      if (businessModeOn && !dsnVal) throw new Error(window.Z9I18n?.t?.("ui.onboardObDsnRequired", "Database connection URL is required for Business Mode") || "Database connection URL is required for Business Mode");
      if (dsnVal && businessEngine !== "sqlite") {
        const tlsMode = overlayEl?.querySelector("#ob-bm-tls")?.value || "";
        await post("/api/v34/business/test", { dsn: dsnVal, tlsMode }); // before the map is replaced
      }
      const apiAction = action === "enterprise-demo" ? "blank" : action;
      await post("/api/onboarding/complete", { action: apiAction, lang: currentLang, theme: currentTheme, roomName: tr("defaultRoomNetwork"), subnet: chosenSubnet, macLookup: runMacLookup });
      if (action === "enterprise-demo") {
        await post("/api/v55/demo/enterprise", {});
        try { localStorage.setItem("z9_campus_mode_v1", "1"); } catch (_) {}
      }
      if (timer) clearInterval(timer);
      if (action === "scan" && progWrap) {
        setProgress(100, "obScanDone");
        await new Promise((r) => setTimeout(r, 350));
      }
      if (businessModeOn) {
        const tlsMode = businessEngine === "sqlite" ? "" : (overlayEl?.querySelector("#ob-bm-tls")?.value || "");
        await post("/api/v34/business/config", { enabled: true, dsn: dsnVal, tlsMode });
        await post("/api/v34/business/migrate", {});
      }
      try {
        localStorage.removeItem("z9_topology_v1");
        sessionStorage.setItem("z9_tour_pending_v1", "1"); // z9-tour.js starts the tour after the reload
      } catch (_) {}
      close();
      window.location.reload();
    } catch (err) {
      if (timer) clearInterval(timer);
      if (progWrap) progWrap.classList.remove("active");
      buttons.forEach((b) => { b.disabled = false; });
      if (statusEl) {
        statusEl.className = "ob-status err";
        statusEl.textContent = `${tr("obErrorPrefix")}${err.message || err}`;
      }
    }
  }

  // The server names its networks only to an administrator once it is set up: somebody may have signed in since the page loaded.
  async function readStatus() {
    const resp = await fetch("/api/onboarding/status", { headers: window.Z9Core?.authHeaders?.() || {} });
    const st = resp.ok ? await resp.json() : null;
    if (!st?.ok) return null;
    statusInfo = {
      needsOnboarding: Boolean(st.needsOnboarding),
      detectedSubnet: st.detectedSubnet || "",
      detectedGateway: st.detectedGateway || "",
      detectedSubnets: Array.isArray(st.detectedSubnets) ? st.detectedSubnets : [],
      hasDemo: st.hasDemo !== false,
    };
    return st;
  }

  async function open() {
    if (!statusInfo.detectedSubnets.length) await readStatus().catch(() => null);
    currentLang = window.Z9I18n?.getLang?.() || currentLang || "en";
    try {
      const lsTheme = localStorage.getItem("z9_theme_v1");
      if (["charcoal", "navy", "slate", "paper", "light"].includes(lsTheme)) currentTheme = lsTheme;
    } catch (_) {}
    if (!overlayEl) {
      overlayEl = document.createElement("div");
      overlayEl.className = "ob-backdrop";
      overlayEl.addEventListener("click", (ev) => {
        if (ev.target === overlayEl && !statusInfo.needsOnboarding) {
          close();
        }
      });
      document.body.appendChild(overlayEl);
    }
    renderModal();
  }

  function close() {
    if (overlayEl) {
      overlayEl.remove();
      overlayEl = null;
    }
  }

  let keyBound = false;

  function openResetConfirmModal() {
    const modal = document.createElement("div");
    modal.className = "ob-backdrop";
    modal.innerHTML = `
      <div class="ob-card" role="dialog" aria-modal="true" style="max-width:460px">
        <h2 class="ob-title" style="font-size:19px;margin-bottom:8px">${tr("obResetModalTitle")}</h2>
        <p class="ob-sub" style="margin-bottom:10px">${tr("obResetConfirm")}</p>
        <p class="ob-sub" style="margin-bottom:14px">${tr("obResetNote")}</p>
        <label class="ob-mac-check" style="margin-bottom:16px;padding:10px 12px;border-radius:10px;background:rgba(248,113,113,0.08);border:1px solid rgba(248,113,113,0.28);color:var(--text,#e2e8f0)">
          <input type="checkbox" id="ob-reset-ack" />
          <span>${tr("obResetCheckLabel")}</span>
        </label>
        <div class="ob-status err" id="ob-reset-err" style="min-height:0"></div>
        <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:8px">
          <button type="button" class="btn" id="ob-reset-cancel">${tr("obResetCancelBtn")}</button>
          <button type="button" class="btn danger" id="ob-reset-go" disabled>${tr("obResetConfirmBtn")}</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    const ack = modal.querySelector("#ob-reset-ack");
    const goBtn = modal.querySelector("#ob-reset-go");
    const cancelBtn = modal.querySelector("#ob-reset-cancel");
    const errEl = modal.querySelector("#ob-reset-err");
    const closeModal = () => modal.remove();
    modal.addEventListener("click", (ev) => { if (ev.target === modal) closeModal(); });
    cancelBtn?.addEventListener("click", closeModal);
    ack?.addEventListener("change", () => {
      if (goBtn) goBtn.disabled = !ack.checked;
    });
    goBtn?.addEventListener("click", async () => {
      if (!ack?.checked) return;
      goBtn.disabled = true;
      if (cancelBtn) cancelBtn.disabled = true;
      if (errEl) errEl.textContent = "";
      try {
        const headers = await window.Z9Core.stepUpHeaders(tr("obResetModalTitle"));
        if (!headers) {
          goBtn.disabled = false;
          if (cancelBtn) cancelBtn.disabled = false;
          return;
        }
        await window.Z9Core.postJson("/api/onboarding/reset", {}, headers);
        try {
          [
            "z9_topology_v1",
            "z9_bookmarks_v1",
            "z9_theme_v1",
            "z9_lang_v1",
            "z9_time_format_v1",
            "z9_date_format_v1",
            "z9_ipv6_enabled_v1",
            "z9_custom_theme_v1",
          ].forEach((k) => localStorage.removeItem(k));
        } catch (_) {}
        window.location.reload();
      } catch (err) {
        goBtn.disabled = !ack?.checked;
        if (cancelBtn) cancelBtn.disabled = false;
        if (errEl) errEl.textContent = `${tr("obResetFailed")}${err.message || err}`;
      }
    });
  }

  async function init(app) {
    appRef = app;
    const btnSettingsOb = document.getElementById("btn-open-onboarding");
    if (btnSettingsOb) {
      btnSettingsOb.addEventListener("click", openResetConfirmModal);
    }
    if (!keyBound) {
      keyBound = true;
      window.addEventListener("keydown", (e) => {
        if (e.key !== "Escape") return;
        if (overlayEl) {
          if (!statusInfo.needsOnboarding) {
            close();
            e.stopPropagation();
          }
        }
      }, true);
    }

    const h = (window.location.hash || "").toLowerCase();
    if (h.includes("wallboard") || h.includes("flyby")) return;

    try {
      const st = await readStatus();
      if (!st) return;
      currentLang = window.Z9I18n?.getLang?.() || (ALL_LANGS.includes(st.lang) ? st.lang : "en");
      let lsTheme = null;
      try { lsTheme = localStorage.getItem("z9_theme_v1"); } catch (_) {}
      const srvTheme = st.theme === "dark" ? "charcoal" : st.theme;
      currentTheme = ["charcoal", "navy", "slate", "paper", "light"].includes(lsTheme) ? lsTheme : (["charcoal", "navy", "slate", "paper", "light"].includes(srvTheme) ? srvTheme : "charcoal");
      if (st.needsOnboarding) {
        open();
      }
    } catch (_) {
      // Non-blocking if running offline/file://
    }
  }

  init(window.Z9App);
  window.Z9Onboarding = { open, close };
})();
