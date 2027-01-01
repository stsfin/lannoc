/* Z9 Control Center — The line of links under a card's title, to the features that it takes its data from. */
(() => {
  "use strict";

  const { t, esc } = window.Z9Core;

  const MODULE_DEPS = {
    "settings-v39-diff-card": [{ key: "featLinkGitCfg", label: "Git Config Backup", cat: "backups", cardId: "settings-v36-git-backup-card" }],
    "settings-v40-selfheal-card": [{ key: "featLinkAnsible", label: "Ansible", cat: "automation", cardId: "settings-v30-ansible-card" }, { key: "featLinkPlugs", label: "Smart Plugs", cat: "smarthome" }],
    "settings-v37-quick-actions-card": [{ key: "featLinkSrvDckPve", label: "Servers / Docker / Proxmox", cat: "servers" }],
    "settings-v35-oidc-card": [{ key: "featLinkLogin2fa", label: "Private Login Gate & 2FA", cat: "security", cardId: "settings-v37-require-login-card" }],
    "settings-v40-maint-card": [{ key: "featLinkAlertSla", label: "Alert Routing & SLA", cat: "backups", cardId: "settings-v38-alerts-card" }],
    "settings-v39-lldp-card": [{ key: "toolsDepSnmpSw", label: "SNMP & Switches", cat: "network" }],
    "settings-v38-agent-card": [{ key: "toolsDepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v41-backup-audit-card": [{ key: "featLinkGitBkp", label: "Git Backup", cat: "backups", cardId: "settings-v36-git-backup-card" }, { key: "featLinkGdrive", label: "Google Drive", cat: "backups", cardId: "v52-cloud-backup-card" }, { key: "featLinkTruenas", label: "TrueNAS", cat: "servers", cardId: "settings-truenas-card" }],
    "v41-power-cost-card": [{ key: "featLinkRack", label: "Rack Designer", tab: "tab-rack" }, { key: "featLinkPlugs", label: "Smart Plugs", cat: "smarthome" }, { key: "commonCatAutomation", label: "Automation & Power", cat: "automation", cardId: "settings-v41-power-card" }],
    "v42-docker-card": [{ key: "featLinkDckSrv", label: "Docker / Servers", cat: "servers" }],
    "v40-advisor-card": [{ key: "featLinkSsl", label: "SSL Watchtower", tab: "tab-audit", scroll: "domains-certs" }, { key: "featLinkArp", label: "ARP Guard", scroll: "v42-arp-card" }],
    "v25-vpn-card": [{ key: "commonCatNetwork", label: "Hardware", cat: "network", cardId: "settings-v35-vpn-card" }],
    "v24-truenas-apps-card": [{ key: "featLinkTruenas", label: "TrueNAS", cat: "servers", cardId: "settings-truenas-card" }],
    "v29-zfs-card": [{ key: "featLinkTruenas", label: "TrueNAS", cat: "servers", cardId: "settings-truenas-card" }],
    "v24-containers-card": [{ key: "featLinkDckSrv", label: "Docker / Servers", cat: "servers" }],
    "v28-dnsblocker-card": [{ key: "commonCatDns", label: "DNS & Ad-Blocking", cat: "dns", cardId: "settings-dnsblocker-card" }],
    "v30-rmm-card": [{ key: "commonCatRmm", label: "MSP & RMM", cat: "rmm", cardId: "settings-v30-rmm-card" }],
    "v30-ansible-card": [{ key: "featLinkAnsible", label: "Ansible", cat: "automation", cardId: "settings-v30-ansible-card" }],
    "v25-sla-card": [{ key: "wanTestSpeedTitle", label: "WAN Speedtest", tab: "tab-stats", scroll: "v42-speed-card" }],
    "v24-expiry-card": [{ key: "assetTitle", label: "MSP Hardware Asset Register", cat: "rmm", cardId: "settings-v40-assets-card" }, { key: "featLinkSsl", label: "Domains & SSL", tab: "tab-audit", scroll: "domains-certs" }],
    "v25-vlan-card": [{ key: "toolsDepSnmpSw", label: "SNMP & Switches", cat: "network" }],
    "v29-portdiff-card": [{ key: "toolsDepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v42-arp-card": [{ key: "toolsDepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v44-net-intel-card": [{ key: "commonCatNetwork", label: "Hardware", cat: "network" }, { key: "commonCatSecurity", label: "Security & API", cat: "security" }],
    "v44-config-drift-card": [{ key: "toolsDepSnmpSw", label: "SNMP & Switches", cat: "network" }, { key: "featLinkAlertSla", label: "Alert Routing & SLA", cat: "backups" }],
    "v45-proxy-card": [{ key: "featLinkDckSrv", label: "Docker / Servers", cat: "servers" }],
    "v45-watchdog-card": [{ key: "toolsDepFlowsTab", label: "Flows Tab", tab: "tab-flows" }, { key: "featLinkAlertSla", label: "Alert Routing & SLA", cat: "backups" }],
    "v45-shutdown-card": [{ key: "featLinkPlugs", label: "Smart Plugs & UPS", cat: "smarthome" }],
    "v46-cve-card": [{ key: "toolsDepDiscNet", label: "Discovery & Networks", cat: "discovery" }, { key: "commonCatSecurity", label: "Security & API", cat: "security" }],
    "v46-canary-card": [{ key: "commonCatSecurity", label: "Security & API", cat: "security" }],
    "v49-postmortem-card": [{ key: "toolsDepFlowsTab", label: "Flows Tab", tab: "tab-flows" }],
    "v50-prusa-stats-card": [{ key: "commonCatServers", label: "Servers & Printers", cat: "servers" }],
    "stats-v33-cloud-card": [{ key: "helpCatCloud", label: "Cloud & Hybrid", cat: "cloud" }],
    "v51-ai-exec-card": [{ key: "commonCatAi", label: "Local AI & Copilot", cat: "ai" }],
    "v52-isp-sla-card": [{ key: "commonCatNetwork", label: "Hardware", cat: "network" }],
    "v54-netbrain-card": [{ key: "commonCatAi", label: "Local AI & Copilot", cat: "ai" }, { key: "toolsDepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v55-multiwan-card": [{ key: "commonCatNetwork", label: "Hardware", cat: "network" }],
    "v59-dnsbl-audit-card": [{ key: "commonCatSecurity", label: "Security & API", cat: "security" }, { key: "commonCatNetwork", label: "Hardware", cat: "network" }],
    "v59-net-intel-audit-card": [{ key: "toolsDepSnmpSw", label: "SNMP & Switches", cat: "network" }, { key: "toolsDepFlowsTab", label: "Flows Tab", tab: "tab-flows" }],
    "v46-smart-card": [{ key: "commonCatServers", label: "Servers & NAS", cat: "servers" }],
    "v46-cameras-card": [{ key: "commonCatServers", label: "Servers & Cameras", cat: "servers" }],
    "v46-ipv6-card": [{ key: "toolsDepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v46-fed-card": [{ key: "commonCatSecurity", label: "Multi-Site Federation", cat: "security" }],
    "v46-poe-card": [{ key: "toolsDepSnmpSw", label: "SNMP & Switches", cat: "network" }],
    "v46-ping-matrix-card": [{ key: "commonCatNetwork", label: "Hardware", cat: "network" }],
    "v46-changes-card": [{ key: "commonCatRmm", label: "MSP & RMM", cat: "rmm" }],
    "v46-blame-card": [{ key: "toolsDepSnmpSw", label: "SNMP & Switches", cat: "network" }],
    "v49-presence-card": [{ key: "toolsDepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v49-spot-price-card": [{ key: "commonCatAutomation", label: "Automation & Power", cat: "automation" }],
    "v49-wifi-radar-card": [{ key: "featLinkCatSwitches", label: "Hardware", cat: "network" }],
    "v52-netflow-card": [{ key: "commonCatNetwork", label: "Hardware", cat: "network" }],
    "v52-rack-env-card": [{ key: "commonCatServers", label: "Servers & iLO", cat: "servers" }],
    "v63-golden-card": [{ key: "commonCatRmm", label: "MSP & RMM", cat: "rmm" }],
    "v63-finops-card": [{ key: "commonCatServers", label: "Servers & NAS", cat: "servers" }, { key: "commonCatRmm", label: "MSP & RMM", cat: "rmm" }],
    "v63-corr-card": [{ key: "featLinkAlertSla", label: "Alert Routing & SLA", cat: "backups" }],
    "v63-honeypot-card": [{ key: "canaryPortTitle", label: "Canary", scroll: "v46-canary-card" }],
  };

  function isDepActive(d) {
    if (d.tab) return true; // built-in tab (Flows, Rack, Stats) is always available
    if (d.cardId) {
      const target = document.getElementById(d.cardId);
      if (target && target.querySelector(".badge.ok")) return true;
      return false;
    }
    if (d.scroll) {
      const target = document.getElementById(d.scroll) || document.querySelector(`[data-stats-id="${d.scroll}"]`);
      return Boolean(target);
    }
    if (d.cat) {
      const cards = document.querySelectorAll(`#settings-view .settings-card[data-v26-cat="${d.cat}"], #settings-view .settings-card[data-settings-cat="${d.cat}"]`);
      for (const c of cards) {
        if (c.querySelector(".badge.ok")) return true;
      }
    }
    return false;
  }

  function mountLinks(force = false) {
    for (const [cardId, deps] of Object.entries(MODULE_DEPS)) {
      const card = document.getElementById(cardId);
      if (!card) continue;
      const existing = card.querySelector(".v42-dep-bar");
      if (existing) {
        if (!force) continue;
        existing.remove();
      }
      const head = card.querySelector(".settings-card-head, .v24-head");
      if (!head) continue;
      const bar = document.createElement("div");
      bar.className = "v42-dep-bar";
      bar.style.cssText = "display:flex;align-items:center;gap:5px;flex-wrap:wrap;margin:-2px 0 8px;font-size:10.5px;color:var(--muted)";
      const linkIco = window.Z9Icons?.svgIcon ? window.Z9Icons.svgIcon("link", 12, false) : "";
      const cleanLbl = (raw) => String(raw || "").replace(/^\s*(?:[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{2300}-\u{23FF}\u{2139}][\uFE0F\u200D]?)+\s*/u, "");
      bar.innerHTML = `<span style="display:inline-flex;align-items:center">${linkIco}${esc(t("toolsDepsLbl", "Links"))}:</span>` + deps.map((d, i) => {
        const active = isDepActive(d);
        const st = active
          ? "cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:rgba(34,197,94,.12);border:1px solid rgba(34,197,94,.5);color:var(--green);font-weight:600;display:inline-flex;align-items:center;gap:3px"
          : "cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:transparent;border:1px dashed var(--border);color:var(--muted);font-weight:500;display:inline-flex;align-items:center;gap:3px";
        return `<button type="button" class="v42-dep-link" data-idx="${i}" style="${st}">${active ? "●" : "○"} ${esc(cleanLbl(t(d.key, d.label)))} ↗</button>`;
      }).join("");
      bar.querySelectorAll(".v42-dep-link").forEach((btn) => {
        btn.addEventListener("click", () => {
          const d = deps[Number(btn.dataset.idx)];
          const scrollEl = (s) => document.getElementById(s) || document.querySelector(`[data-stats-id="${s}"]`);
          if (d.tab && d.scroll) window.Z9Core.showCard(d.tab, d.scroll);
          else if (d.tab) document.getElementById(d.tab)?.click();
          else if (d.cat) { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.(d.cat), 60); }
          else if (d.scroll) scrollEl(d.scroll)?.scrollIntoView({ behavior: "smooth", block: "center" });
        });
      });
      head.insertAdjacentElement("afterend", bar);
    }
  }

  // The dot of a link says whether a card of Settings is in use. Those load once the page has its answers, or after a minute.
  function loadTheirCards(tries = 60) {
    if (tries && window.Z9Core.isAsking()) { setTimeout(() => loadTheirCards(tries - 1), 1000); return; }
    const deps = Object.entries(MODULE_DEPS).filter(([id]) => document.getElementById(id)?.offsetParent).flatMap(([, list]) => list);
    window.Z9SettingsCards?.loadQuietly(deps.map((d) => d.cat).filter(Boolean));
    setTimeout(() => mountLinks(true), 3000); // some cards know it only after an answer of the server
  }

  function boot() {
    const again = () => setTimeout(() => mountLinks(true), 450);
    again();
    for (const id of ["tab-stats", "tab-audit", "tab-flows", "tab-settings"]) document.getElementById(id)?.addEventListener("click", again);
    window.addEventListener("z9:langchange", again);
    window.addEventListener("z9:page-loaded", again);
    window.addEventListener("z9:page-loaded", (e) => { if (["stats", "audit", "flows"].includes(e.detail)) setTimeout(() => loadTheirCards(), 1500); });
    for (const id of ["stats-grid", "audit-grid"]) {
      const grid = document.getElementById(id);
      if (grid) new MutationObserver(() => mountLinks()).observe(grid, { childList: true });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
