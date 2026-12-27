/* Z9 Control Center v3.0.0 RMM / MSP Integrations (Syncro MSP + Datto RMM API v2) */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const core = () => window.LanMapCore;
  const adminHeaders = () => core().authHeaders();
  const fetchJson = (url, opts) => core().fetchJson(url, { headers: adminHeaders(), ...(opts || {}) });
  const says = (r) => core().serverText(r?.error_key, r?.error || "", r?.error_params);

  const MSP_SVG = `<svg class="ln-svg-ico" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="3"/><path d="M7.5 16V8l4.5 5 4.5-5v8"/></svg>`;
  const SYNCRO_SVG = `<svg class="ln-svg-ico" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" style="color:var(--accent,#38bdf8);margin-right:0" aria-hidden="true"><path d="M3 12a9 9 0 0 1 15.5-6.3L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-15.5 6.3L3 16"/><path d="M3 21v-5h5"/></svg>`;
  const DATTO_SVG = `<svg class="ln-svg-ico" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" style="color:var(--accent,#38bdf8);margin-right:0" aria-hidden="true"><rect x="2" y="3" width="20" height="7" rx="2"/><rect x="2" y="14" width="20" height="7" rx="2"/><line x1="6" y1="6.5" x2="6.01" y2="6.5"/><line x1="6" y1="17.5" x2="6.01" y2="17.5"/></svg>`;

  // The card used to open empty, and saving one service then forgot the other one's keys.
  let _cfg = null;
  function fillSettingsCard(cfg) {
    if (cfg) _cfg = cfg;
    const card = document.getElementById("settings-v30-rmm-card");
    if (!card || !_cfg) return;
    const kept = t("savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)");
    const key = (id, has, ph) => { const el = card.querySelector(id); el.value = ""; core().setPlaceholder(el, has ? kept : ph); };
    card.querySelector("#v30-syncro-url").value = _cfg.syncro.url;
    card.querySelector("#v30-datto-url").value = _cfg.datto.url;
    key("#v30-syncro-key", _cfg.syncro.hasKey, t("v30SyncroKeyPh", "Syncro API Key"));
    key("#v30-datto-key", _cfg.datto.hasKey, t("v30DattoKeyPh", "API Key"));
    key("#v30-datto-sec", _cfg.datto.hasSecret, t("v30DattoSecPh", "API Secret Key"));
    const on = _cfg.syncro.hasKey || _cfg.datto.hasKey;
    const b = card.querySelector("#v30-rmm-badge");
    b.className = on ? "badge ok" : "badge";
    b.textContent = on ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured");
  }

  async function loadSettingsCard() {
    try { fillSettingsCard((await fetchJson("/api/v30/rmm/config")).config); } catch (_) {}
  }

  function mountRmmSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v30-rmm-card")) return;
    const card = document.createElement("div");
    card.className = "settings-card";
    card.id = "settings-v30-rmm-card";
    card.dataset.v26Cat = "rmm";
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${MSP_SVG} Syncro MSP &amp; Datto RMM (API v2)</h2>
          <span class="badge" id="v30-rmm-badge">${esc(t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v30-rmm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v30RmmHint", "Connect Syncro MSP (REST API v1) and/or Datto RMM (API v2 OAuth2) to monitor managed endpoints, patch/reboot flags, and active RMM alerts on the Stats dashboard."))}</p>
      <div style="font-size:14px;font-weight:700;color:var(--text);margin:10px 0 6px;display:flex;align-items:center;gap:7px">${SYNCRO_SVG} Syncro MSP</div>
      <div class="v24-row">
        <input id="v30-syncro-url" type="text" placeholder="https://yourcompany.syncromsp.com" style="flex:1;min-width:190px" />
        <input id="v30-syncro-key" type="password" placeholder="${esc(t("v30SyncroKeyPh", "Syncro API Key"))}" style="flex:1;min-width:160px" />
      </div>
      <div style="font-size:14px;font-weight:700;color:var(--text);margin:14px 0 6px;padding-top:12px;border-top:1px solid var(--border);display:flex;align-items:center;gap:7px">${DATTO_SVG} Datto RMM (API v2)</div>
      <div class="v24-row">
        <input id="v30-datto-url" type="text" placeholder="https://pinotage-api.centrastage.net" style="flex:1;min-width:190px" />
        <input id="v30-datto-key" type="text" placeholder="${esc(t("v30DattoKeyPh", "API Key"))}" style="flex:1;min-width:130px" />
        <input id="v30-datto-sec" type="password" placeholder="${esc(t("v30DattoSecPh", "API Secret Key"))}" style="flex:1;min-width:130px" />
      </div>
      <div class="hint" id="v30-rmm-msg"></div>
    `;
    grid.appendChild(card);
    fillSettingsCard();

    card.querySelector("#v30-rmm-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v30-rmm-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v30/rmm/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            syncro: {
              url: card.querySelector("#v30-syncro-url")?.value || "",
              apiKey: card.querySelector("#v30-syncro-key")?.value || "",
            },
            datto: {
              url: card.querySelector("#v30-datto-url")?.value || "",
              apiKey: card.querySelector("#v30-datto-key")?.value || "",
              apiSecret: card.querySelector("#v30-datto-sec")?.value || "",
            },
          }),
        });
        fillSettingsCard(res.config);
        const parts = [["Syncro", res.syncro], ["Datto", res.datto]].filter(([, d]) => d?.configured)
          .map(([name, d]) => (d.ok ? `${name} ✓ (${d.total})` : `${name} ⚠ ${trMsg(d.error)}`));
        if (msg) msg.textContent = parts.length ? parts.join(" · ") : t("v24SavedOk", "✓ Saved.");
        renderRmmStatsCard(res);
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
  }

  function mountRmmStatsCard() {
    const statsGrid = document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v30-rmm-card")) return;
    const card = document.createElement("div");
    card.id = "v30-rmm-card";
    card.className = "v24-card hidden";
    card.innerHTML = `
      <div class="v24-head">
        <h3>${MSP_SVG} Syncro MSP &amp; Datto RMM</h3>
        <div class="v24-row" style="margin:0">
          <button type="button" class="btn xs" id="v30-rmm-cfg">⚙ ${esc(t("v27CmdSettings", "Settings"))}</button>
          <button type="button" class="btn xs" id="v30-rmm-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
        </div>
      </div>
      <div id="v30-rmm-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);
    card.querySelector("#v30-rmm-cfg")?.addEventListener("click", () => window._openSettingsCategory?.("rmm"));
    card.querySelector("#v30-rmm-refresh")?.addEventListener("click", () => loadRmmStats(true));
  }

  function renderRmmBlock(title, data) {
    if (!data || !data.configured) return "";
    if (!data.ok) return `<div class="v24-pill warn" style="margin-bottom:6px">⚠ ${esc(title)}: ${esc(trMsg(data.error || ""))}</div>`;
    const devs = data.devices || [];
    const state = (d) => (d.online === true ? ["ok", t("v56OnlineLbl", "Online")] : d.online === false ? ["err", t("v56OfflineLbl", "Offline")] : ["", t("v69StUnknown", "Unknown")]);
    const rows = devs.map((d) => `
      <tr>
        <td><b>${esc(d.name)}</b>${d.site ? ` <small class="hint">(${esc(d.site)})</small>` : ""}</td>
        <td style="font-family:ui-monospace,monospace">${esc(d.ip || "—")}</td>
        <td><span class="v24-pill ${state(d)[0]}">${esc(state(d)[1])}</span>${d.rebootRequired ? ` <span class="v24-pill warn">${esc(t("v69RebootPending", "Reboot pending"))}</span>` : ""}</td>
        <td style="text-align:right">${core().safeHttpUrl(d.portalUrl) ? `<a class="btn xs" href="${esc(core().safeHttpUrl(d.portalUrl))}" target="_blank" rel="noopener noreferrer">↗</a>` : ""}</td>
      </tr>
    `).join("");
    const alerts = data.alerts || [];
    const alHtml = data.alertsError
      ? `<div style="margin-top:6px"><span class="v24-pill warn">⚠ ${esc(core().serverText("rmmAlertsErr", "The alerts could not be read: {error}", { error: trMsg(data.alertsError) }))}</span></div>`
      : alerts.length
        ? `<details style="margin-top:6px"><summary style="cursor:pointer"><span class="v24-pill err">🚨 ${esc(core().serverText("rmmAlertsN", "Active alerts: {n}", { n: alerts.length }))}</span></summary>${alerts.map((a) => `<div style="font-size:11.5px;padding:3px 0"><b>${esc(a.device)}</b> ${esc(a.message)}</div>`).join("")}</details>`
        : "";
    const iconSvg = title.includes("Syncro") ? SYNCRO_SVG : DATTO_SVG;
    return `
      <div style="margin-bottom:10px">
        <div style="font-weight:700;margin-bottom:4px;display:flex;align-items:center;gap:6px">${iconSvg} ${esc(title)} (${data.online}/${data.total})</div>
        <div style="max-height:320px;overflow:auto"><table class="v24-table"><thead><tr><th>${esc(t("v24ColName", "Name"))}</th><th>IP</th><th>${esc(t("v24ColState", "State"))}</th><th></th></tr></thead><tbody>${rows || "<tr><td colspan='4' class='hint'>—</td></tr>"}</tbody></table></div>
        ${data.total > devs.length ? `<div class="hint">${esc(core().serverText("shownOf", "{n} of {total} shown", { n: devs.length, total: data.total }))}</div>` : ""}
        ${alHtml}
      </div>
    `;
  }

  function renderRmmStatsCard(j) {
    const card = document.getElementById("v30-rmm-card");
    const body = document.getElementById("v30-rmm-body");
    if (!card || !body || !j) return;
    const anyCfg = Boolean(j.syncro?.configured || j.datto?.configured);
    card.classList.toggle("hidden", !anyCfg);
    if (!anyCfg) return;
    body.innerHTML = renderRmmBlock("Syncro MSP", j.syncro) + renderRmmBlock("Datto RMM", j.datto);
  }

  async function loadRmmStats(fresh) {
    try {
      const j = await fetchJson(`/api/v30/rmm${fresh === true ? "?fresh=1" : ""}`);
      renderRmmStatsCard(j);
    } catch (_) {}
  }

  function refreshLanguage() {
    document.getElementById("settings-v30-rmm-card")?.remove();
    document.getElementById("v30-rmm-card")?.remove();
    mountRmmSettingsCard();
    mountRmmStatsCard();
    loadRmmStats();
  }

  window.LanMapRmm = { refreshLanguage };

  function boot() {
    mountRmmSettingsCard();
    mountRmmStatsCard();
    loadRmmStats();
    loadSettingsCard();
    core().onTabOpen("tab-settings", loadSettingsCard);
    core().onTabOpen("tab-stats", loadRmmStats);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 300));
  } else {
    setTimeout(boot, 300);
  }

  window.LanMapHelp.registerTopic("rmm", "v90HelpTRmm", "RMM endpoints", [["v90HelpRmm1", "The table lists every managed computer. Search, filter (Online, Offline, Updates, Alerts), sort by a column and choose columns with Columns. Click a row to open the endpoint."], ["v90HelpRmm2", "To add a computer, open Deploy / Enroll Agent, pick the system and run the one-line installer as Administrator or root."], ["v58HelpRmm3", "Manage Customers & Sites, Role-Based Onboarding Automations, Custom Log/Event Alerts, and User-Group RBAC using the sub-tabs at the top."]]);
  window.LanMapHelp.registerTopic("rmmep", "v90HelpTRmmEp", "RMM endpoint page", [["v90HelpRmmEp1", "The cards at the top show CPU, memory, disk, pending updates, services and uptime. The tabs below are Overview, Software, Patching, Scripts, Activity and Settings."], ["v90HelpRmmEp2", "Refresh asks the agent for a new inventory and update scan now. It also works when remote execution is off."], ["v90HelpRmmEp3", "Web Terminal, Files, Restart and Remote Desktop (Windows and macOS) need Allow Remote Exec on the endpoint and may ask for the Admin PIN again. Without it the agent only reports."], ["v90HelpRmmEp4", "The Settings tab has the location (customer, site, building, room, floor) and the drive choice. Delete & Uninstall removes the agent; Revoke cuts it off until it enrolls again."], ["v90HelpRmmEp5", "Use the ‹ › arrows next to All endpoints to go through the endpoints without going back to the list."], ["v90HelpRmmEp6", "Identify Host (Linux, under Software) blinks Raspberry Pi / chassis LEDs and flashes the primary NIC port LED for 30 seconds to locate physical hardware. FIM Check hashes critical config files and alerts with a diff on changes. On Windows, Safe Mode registers LANNOCAgent for Safe Mode with Networking or reboots into / out of Safe Mode for server maintenance."]]);
  window.LanMapHelp.registerTopic("rmmprobe", "v90HelpTRmmProbe", "Network probe", [["v90HelpRmmProbe1", "A probe scans its own network for Z9 Control Center and reports the devices it finds there."], ["v90HelpRmmProbe2", "Use the probe page for notes and to set its customer and site; a site set here overrides the one the probe reports."]]);
  window.LanMapHelp.registerTopic("rmmdeploy", "v90HelpTRmmDeploy", "Deploy / enroll agent", [["v90HelpRmmDeploy1", "Pick Windows, Linux or macOS and Server or Workstation, then copy the one-line installer and run it as Administrator (Windows) or root (Linux, macOS)."], ["v90HelpRmmDeploy2", "A normal token works once. A reusable token enrolls many computers until it expires, and one that never expires is meant for Autopilot or other MDM."], ["v90HelpRmmDeploy3", "Remote control stays off unless you allow remote execution, either here or later on the endpoint."]]);
  window.LanMapHelp.registerTopic("rmmgroups", "v90HelpTRmmGroups", "Asset groups & scheduled runs", [["v90HelpRmmGroups1", "Put endpoints in groups and schedule scripts, patching or app installs for a group. The next runs show on each endpoint's Overview."]]);
  window.LanMapHelp.registerTopic("rmmcustomers", "v90HelpTRmmCustomers", "Customers & onboarding", [["v90HelpRmmCustomers1", "Create customers and their sites. Endpoints, devices and user groups can be limited to a customer."], ["v90HelpRmmCustomers2", "Onboarding automations run scripts or install apps by themselves when a new endpoint of the chosen role enrolls."]]);
  window.LanMapHelp.registerTopic("rmmalerts", "v90HelpTRmmAlerts", "Log & event alerts", [["v90HelpRmmAlerts1", "Get an alert when a line in an endpoint's event log or system log matches a rule, for example repeated failed sign-ins or disk errors."]]);
  window.LanMapHelp.registerTopic("rmmrbac", "v90HelpTRmmRbac", "User groups (RBAC)", [["v90HelpRmmRbac1", "A user group decides what a technician may do in RMM (look, run scripts, remote access, patching) and which customers they see."], ["v90HelpRmmRbac2", "The Role menu at the top right shows RMM the way that group would see it."]]);
  window.LanMapHelp.registerTopic("rmmapps", "v90HelpTRmmApps", "App Store", [["v90HelpRmmApps1", "Install apps on an endpoint or a group with winget, Chocolatey or apt, from the catalogue or by package name."]]);
  window.LanMapHelp.registerTopic("rmmdeep", "v90HelpTRmmDeep", "Deep Control & Apps", [["v90HelpRmmDeep1", "Advanced controls for one endpoint. High-risk actions ask for the Admin PIN again and are written to the RMM audit log."]]);
  window.LanMapHelp.registerTopic("rd", "v90HelpTRd", "Remote Desktop", [["v90HelpRd1", "The person at the computer is asked to allow the session unless consent is turned off. You may be asked for the Admin PIN first."], ["v90HelpRd2", "The toolbar has the quality setting, Ctrl+Alt+Del, the clipboard and full screen. The side panel with the running processes opens from the toolbar and can refresh by itself."], ["v90HelpRd3", "On a Mac the user has to allow Screen Recording and Accessibility for the Z9 Control Center agent once; the guide on screen shows where. A black screen on a server without a monitor usually needs the virtual display option."], ["v90HelpRd4", "The Command Prompt and PowerShell tabs open an administrator (SYSTEM) shell on the same Windows computer."]]);
  window.LanMapHelp.registerTopic("term", "v90HelpTTerm", "Web Terminal", [["v90HelpTerm1", "A shell on the endpoint through the agent: root on Linux and macOS, and Command Prompt or PowerShell as SYSTEM on Windows. Nothing has to be opened in the endpoint's firewall."], ["v90HelpTerm2", "The process panel (Task Manager or top) shows what is running; tick auto refresh to keep it up to date."]]);
  window.LanMapHelp.registerTopic("files", "v90HelpTFiles", "Files", [["v90HelpFiles1", "Browse the endpoint's drives, download files to your computer and upload files to the endpoint."], ["v90HelpFiles2", "Files go through the Z9 Control Center server over the agent's own outbound connection."]]);
})();
