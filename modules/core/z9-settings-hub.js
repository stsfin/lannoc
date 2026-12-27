/* Z9 Control Center — The Settings tab: its sections, search, and how many columns the cards have. */
(() => {
  "use strict";

  const { esc } = window.LanMapCore;

  const sjBar = document.getElementById("settings-jump-bar");
  if (sjBar) {
    const tt = (k, fb) => (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb);
    const SETTINGS_CATS = [
      { id: "appearance", icon: "🎨", titleKey: "v26CatAppearance", titleFb: "Appearance & Map", descKey: "v26CatAppearanceDesc", descFb: "Language (31 languages), grid columns, clock & date format, themes, floorplans, custom icons, and duplicate merge/unmerge." },
      { id: "customization", icon: "🧩", titleKey: "v82CatCustom", titleFb: "Customization & Modules", descKey: "v82CatCustomDesc", descFb: "Deployment profiles (Home Lite / SMB / Enterprise), modular feature flags, custom dashboards, and white-label branding." },
      { id: "discovery",  icon: "📡", titleKey: "v26CatDiscovery",  titleFb: "Discovery & Networks", descKey: "v26CatDiscoveryDesc", descFb: "Auto-scan & scanner cadence, multi-subnet & VLAN definitions, MAC Lookup (OUI), and setup wizard / factory reset." },
      { id: "network",    get icon() { return window.LanMapIcons?.svgIcon?.("ethernetPort", 16) || ""; }, titleKey: "v26CatNetwork",    titleFb: "Hardware", descKey: "v26CatNetworkDesc", descFb: "Set up your routers, switches, Wi-Fi and other network devices here." },
      { id: "dns",        icon: "🛡️", titleKey: "v34CatDns",        titleFb: "DNS & Ad-Blocking", descKey: "v34CatDnsDesc", descFb: "Pi-hole (6 or newer) and AdGuard Home live DNS query, block-rate, and top-client monitoring." },
      { id: "telemetry",  icon: "📊", titleKey: "v34CatTelemetry",  titleFb: "Telemetry & Metrics", descKey: "v34CatTelemetryDesc", descFb: "Prometheus & Grafana metrics, SNMPv1/v2c custom OIDs, Speedtest Tracker, and WAN Monitor & Wallboard." },
      { id: "servers",    icon: "🖥️", titleKey: "v26CatServers",    titleFb: "Servers, NAS & Homelab", descKey: "v26CatServersDesc", descFb: "TrueNAS SCALE, HP iLO 4/5/6 Redfish, Windows Server metrics, and PrusaLink 3D printers." },
      { id: "cloud",      icon: "☁️", titleKey: "v33CatCloud",      titleFb: "Cloud & Hybrid", descKey: "v33CatCloudDesc", descFb: "Microsoft Azure (VNets, VPN/ER, VMs, Arc), Amazon AWS (VPC, VPN, EC2), and Cloudflare Tunnels & DNS." },
      { id: "rmm",        icon: "🏢", titleKey: "v33CatRmm",        titleFb: "MSP & RMM", descKey: "v33CatRmmDesc", descFb: "Built-in Z9 Control Center RMM, Microsoft Intune, NinjaOne, ConnectWise, HaloPSA, MeshCentral, Syncro MSP, Datto RMM, patch policies & auto-patching." },
      { id: "automation", icon: "🤖", titleKey: "v33CatAutomation", titleFb: "Automation & Power", descKey: "v33CatAutomationDesc", descFb: "Ansible playbooks & Semaphore/AWX bridge, Smart Plug power-cycle automation, and Wi-Fi / Asset QR codes." },
      { id: "ai",         icon: "🧠", titleKey: "v45CatAi",         titleFb: "Local AI & Copilot", descKey: "v45CatAiDesc", descFb: "100% local Ollama or OpenAI-compatible Z9 Copilot for querying live topology, events, open ports, and alerts in plain language." },
      { id: "smarthome",  icon: "🏠", titleKey: "v26CatSmarthome",  titleFb: "Smart Home & IoT", descKey: "v26CatSmarthomeDesc", descFb: "IKEA DIRIGERA, Philips Hue Bridge, Athom Homey Pro, and Home Assistant / Matter & Thread." },
      { id: "backups",    icon: "🔔", titleKey: "v26CatBackups",    titleFb: "Alerts, Backups & Reports", descKey: "v26CatBackupsDesc", descFb: "Discord / Telegram / HA webhooks, local & scheduled backups, Google Drive cloud backup, email reports, and migration bundles." },
      { id: "security",   icon: "🔐", titleKey: "v26CatSecurity",   titleFb: "Security & API", descKey: "v26CatSecurityDesc", descFb: "Admin PIN & access control, shareable read-only profiles, REST API keys, and Prometheus/Grafana metrics." },
      { id: "business",   icon: "🏢", titleKey: "v34CatBusiness",   titleFb: "Business Mode (SQL Multi-User)", descKey: "v34CatBusinessDesc", descFb: "Multi-user SQL backend (PostgreSQL, MySQL, MSSQL, SQLite), Security Groups (RBAC), persistent sessions, conflict-safe topology locking, and Audit Log." },
      { id: "about",      icon: "ℹ️", titleKey: "v33CatAbout",      titleFb: "About & Updates", descKey: "v33CatAboutDesc", descFb: "GitHub Releases software updates, version changelog, and About Z9 Control Center." },
    ];
    // Their devices are rows of the "Network devices" card now. The old cards stay in the page, unseen, because other
    // scripts still read and fill their fields.
    // Nokia, Nebula and Aruba Central stay: only their own cards have the SR OS services, the refresh token and the automatic scan.
    const RETIRED_CARDS = new Set(["settings-asus-card", "settings-v38-fw-card", "settings-v32-fiber-card"]);
    const classifyCard = (c) => {
      const cat = categoryOf(c);
      return cat === "switches" ? "network" : cat; // Routers & Modems and Switches & Wi-Fi APs are one page, Hardware
    };
    const categoryOf = (c) => {
      const id = c.id || "";
      if (RETIRED_CARDS.has(id)) return "retired";
      if (id === "settings-about-card" || id === "settings-v25-updates-card" || id === "settings-v39-updater-card") return "about";
      if (c.dataset.v26Cat || c.dataset.settingsCat || c.dataset.cat) return c.dataset.v26Cat || c.dataset.settingsCat || c.dataset.cat;
      if (id === "settings-v29-profiles-card" || id === "settings-v37-totp-card" || id === "settings-v37-require-login-card" || id === "settings-v35-oidc-card") return "security";
      if (id === "settings-dnsblocker-card") return "dns";
      if (id === "settings-prometheus-card" || id === "settings-snmp-card" || id === "settings-speedtest-card") return "telemetry";
      if (id === "settings-v32-fiber-card" || id === "settings-v33-pubip-card") return "network";
      if (id === "settings-v31-azure-card" || id === "settings-v33-cloud-card") return "cloud";
      if (id === "settings-v30-rmm-card" || id === "settings-v40-assets-card") return "rmm";
      if (id === "settings-v30-ansible-card" || id === "settings-v33-power-card" || id === "settings-v33-qr-card") return "automation";
      if (id === "settings-networks-card" || id === "settings-merge-card" || id === "settings-mobile-devices-card" || id === "settings-onboarding-card") return "discovery";
      if (id === "settings-v26-bundle-card" || id === "settings-reports-card") return "backups";
      if (id === "settings-language-card") return "appearance";
      if (id === "settings-aruba-central-card" || id === "settings-nebula-card" || id === "settings-nokia-card") return "switches";
      if (id === "settings-ilo-card" || id === "settings-truenas-card" || id === "settings-windows-card" || id === "settings-prusa-card") return "servers";
      if (id === "settings-dirigera-card" || id === "settings-hue-card" || id === "settings-homey-card" || id === "settings-ha-card") return "smarthome";
      const h2 = c.querySelector("h2");
      const txt = (h2?.dataset?.i18nOrig || h2?.textContent || "").toLowerCase();
      if (/display|floorplan|custom device icons|theme|clock/.test(txt)) return "appearance";
      if (/scanner|mac lookup|auto-scan|subnet/.test(txt)) return "discovery";
      if (/pi-hole|adguard/.test(txt)) return "dns";
      if (/wan monitor|prometheus|grafana/.test(txt)) return "telemetry";
      if (/router \/ aimesh/.test(txt)) return "network";
      if (/access control|admin pin|käyttöoikeus|api key/.test(txt)) return "security";
      if (/backup|webhook|auto-backups|report|bundle/.test(txt)) return "backups";
      return "appearance";
    };
    const GRID_COLS_KEY = "lanmap_grid_cols_v1";
    const applyGridCols = (val) => {
      const mode = ["auto", "2", "3", "4"].includes(String(val)) ? String(val) : "auto";
      try { localStorage.setItem(GRID_COLS_KEY, mode); } catch {}
      let st = document.getElementById("lanmap-grid-cols-style");
      if (!st) {
        st = document.createElement("style");
        st.id = "lanmap-grid-cols-style";
        document.head.appendChild(st);
      }
      if (mode === "auto") {
        st.textContent = `
          #stats-view .stats-grid, #stats-grid { grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)) !important; }
        `;
      } else if (mode === "3") {
        st.textContent = `
          #stats-view .stats-grid, #stats-grid {
            grid-template-columns: repeat(6, minmax(0, 1fr)) !important;
          }
          #stats-view .stats-grid > *, #stats-grid > * {
            grid-column: span 2;
          }
          #stats-view .stats-grid > .full-span, #stats-grid > .full-span,
          #stats-view .stats-grid > [data-stats-id="header"], #stats-grid > [data-stats-id="header"] {
            grid-column: 1 / -1 !important;
          }
          #v24-containers-card, #v24-truenas-apps-card {
            grid-column: span 3 !important;
          }
          @media (max-width: 960px) {
            #stats-view .stats-grid, #stats-grid {
              grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)) !important;
            }
            #stats-view .stats-grid > *, #stats-grid > *,
            #v24-containers-card, #v24-truenas-apps-card {
              grid-column: auto !important;
            }
          }
        `;
      } else {
        st.textContent = `
          #stats-view .stats-grid, #stats-grid {
            grid-template-columns: repeat(${mode}, minmax(0, 1fr)) !important;
          }
          ${mode === "4" ? "#v24-containers-card, #v24-truenas-apps-card { grid-column: span 2 !important; }" : ""}
          @media (max-width: 960px) {
            #stats-view .stats-grid, #stats-grid {
              grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)) !important;
            }
            #v24-containers-card, #v24-truenas-apps-card {
              grid-column: auto !important;
            }
          }
        `;
      }
      const sel = document.getElementById("v33-grid-cols");
      if (sel) sel.value = mode;
    };
    let savedCols = "auto";
    try { savedCols = localStorage.getItem(GRID_COLS_KEY) || "auto"; } catch {}
    applyGridCols(savedCols);
    document.getElementById("v33-grid-cols")?.addEventListener("change", (ev) => {
      savedCols = ev.target.value || "auto";
      applyGridCols(savedCols);
    });
    window._applyGridCols = applyGridCols;
    const SETTINGS_SUBTAB_KEY = "lanmap_settings_subtab_v1";
    let activeSettingsCat = "hub";
    let settingsSearchQuery = "";

    const renderSettingsHub = (cat = activeSettingsCat) => {
      if (cat === "switches") cat = "network"; // links to the page it became part of
      activeSettingsCat = cat;
      try { localStorage.setItem(SETTINGS_SUBTAB_KEY, cat); } catch {}
      const allCards = [...document.querySelectorAll("#settings-view .settings-card")];
      allCards.forEach(c => { if (!c.dataset.settingsCat || c.dataset.settingsCat === "switches") c.dataset.settingsCat = classifyCard(c); });
      const counts = {};
      for (const c of allCards) {
        const k = c.dataset.settingsCat || "appearance";
        counts[k] = (counts[k] || 0) + 1;
      }

      const q = settingsSearchQuery.trim().toLowerCase();
      if (q) {
        allCards.forEach(c => {
          const hay = `${c.textContent || ""} ${c.dataset.searchWords || ""}`.toLowerCase();
          c.style.display = "";
          c.classList.toggle("hidden", c.dataset.settingsCat === "retired" || !hay.includes(q));
        });
      } else {
        allCards.forEach(c => {
          c.style.display = "";
          c.classList.toggle("hidden", c.dataset.settingsCat === "retired" || cat === "hub" || (cat !== "all" && c.dataset.settingsCat !== cat));
        });
      }

      const activeMeta = SETTINGS_CATS.find(x => x.id === cat);
      const topBar = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;width:100%;margin-bottom:${cat === "hub" && !q ? "12px" : "4px"}">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            ${(cat !== "hub" || q) ? `<button type="button" class="btn primary" id="v26-set-back">← ${esc(tt("v26AllSettingsBtn", "All Settings"))}</button>` : ""}
            <h2 id="v26-set-hub-title" style="margin:0;font-size:15px;font-weight:800;display:inline-flex;align-items:center">
              ${q ? `🔍 ${esc(tt("v26SearchResults", "Search results"))}` : (activeMeta ? `${activeMeta.icon} ${esc(tt(activeMeta.titleKey, activeMeta.titleFb))}` : (cat === "all" ? `📋 ${esc(tt("v26ShowAllBtn", "Show All"))}` : `⚙️ ${esc(tt("v26SettingsHubTitle", "Settings Categories"))}`))}
            </h2>
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <input type="text" id="v26-set-search" value="${esc(settingsSearchQuery)}" placeholder="🔍 ${esc(tt("v26SearchSettingsPh", "Search settings (TrueNAS, Nokia, Hue, PIN…)"))}" style="width:270px;background:var(--bg,#0b1120);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);border-radius:8px;padding:6px 10px;font-size:12px" />
            ${cat !== "all" && !q ? `<button type="button" class="btn" id="v26-set-showall">📋 ${esc(tt("v26ShowAllBtn", "Show All"))}</button>` : ""}
          </div>
        </div>
      `;

      const introHtml = (cat === "network" && !q && activeMeta) ? `<p class="hint" style="margin:0">${esc(tt(activeMeta.descKey, activeMeta.descFb))}</p>` : "";
      const bubblesHtml = (cat === "hub" && !q) ? `
        <div class="v26-hub-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;width:100%">
          ${SETTINGS_CATS.map(c => `
            <button type="button" class="v26-cat-bubble" data-cat="${c.id}" style="text-align:left;padding:16px 18px;border-radius:14px;background:var(--panel,#111827);color:var(--text,#e2e8f0);cursor:pointer;display:flex;flex-direction:column;gap:6px">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%">
                <span style="font-size:15px;font-weight:800">${c.icon} ${esc(tt(c.titleKey, c.titleFb))}</span>
                <span class="badge">${counts[c.id] || 0}</span>
              </div>
              <div class="hint" style="font-size:12px;line-height:1.45;margin:0">${esc(tt(c.descKey, c.descFb))}</div>
            </button>
          `).join("")}
        </div>
      ` : "";

      sjBar.style.display = "flex";
      sjBar.style.flexDirection = "column";
      sjBar.innerHTML = topBar + introHtml + bubblesHtml;

      sjBar.querySelector("#v26-set-back")?.addEventListener("click", () => {
        settingsSearchQuery = "";
        renderSettingsHub("hub");
      });
      sjBar.querySelector("#v26-set-showall")?.addEventListener("click", () => {
        settingsSearchQuery = "";
        renderSettingsHub("all");
      });
      sjBar.querySelector("#v26-set-search")?.addEventListener("input", (e) => {
        settingsSearchQuery = e.target.value;
        renderSettingsHub(activeSettingsCat);
        const inp = document.getElementById("v26-set-search");
        if (inp) { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); }
      });
      sjBar.querySelectorAll(".v26-cat-bubble").forEach(b => {
        b.addEventListener("click", () => renderSettingsHub(b.dataset.cat));
      });
    };

    // Modules add their cards whenever their data arrives, often after the hub's first render.
    // Sort each new card into the open category as it is added (observer callbacks run before
    // the next paint), so cards of other categories never flash on the hub.
    const settingsViewEl = document.getElementById("settings-view");
    if (settingsViewEl && "MutationObserver" in window) {
      let hubRecount = 0;
      new MutationObserver((muts) => {
        let added = false;
        for (const m of muts) {
          for (const n of m.addedNodes) {
            if (n.nodeType !== 1 || sjBar.contains(n)) continue;
            const cards = n.matches(".settings-card") ? [n, ...n.querySelectorAll(".settings-card")] : [...n.querySelectorAll(".settings-card")];
            for (const c of cards) {
              if (!c.dataset.settingsCat) c.dataset.settingsCat = classifyCard(c);
              const q = settingsSearchQuery.trim().toLowerCase();
              const cat = activeSettingsCat;
              c.classList.toggle("hidden", c.dataset.settingsCat === "retired" || (q
                ? !`${c.textContent || ""} ${c.dataset.searchWords || ""}`.toLowerCase().includes(q)
                : (cat === "hub" || (cat !== "all" && c.dataset.settingsCat !== cat))));
              added = true;
            }
          }
        }
        // Keep the hub's per-category counts current (not while someone is typing in its search box).
        if (added && activeSettingsCat === "hub" && !settingsSearchQuery) {
          clearTimeout(hubRecount);
          hubRecount = setTimeout(() => {
            if (activeSettingsCat === "hub" && !settingsSearchQuery && document.activeElement?.id !== "v26-set-search") renderSettingsHub("hub");
          }, 400);
        }
      }).observe(settingsViewEl, { childList: true, subtree: true });
    }

    window._refreshSettingsHub = () => renderSettingsHub(activeSettingsCat);
    window._openSettingsHub = () => { settingsSearchQuery = ""; renderSettingsHub("hub"); };
    window._openSettingsCategory = (cat) => { settingsSearchQuery = ""; renderSettingsHub(cat || "hub"); };
    renderSettingsHub("hub");
    setTimeout(() => renderSettingsHub(activeSettingsCat), 700);
  }
})();
