/* Z9 Control Center — Settings card for the RMM agents: automatic updates, the uninstall PIN and the tray menu on Windows. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.Z9Core;
  const { S, rmmHeaders } = window.Z9RmmStore;

  async function renderRustRmmCard() {
    const grid = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!grid) return;
    let card = document.getElementById("settings-v56-rmm-agent-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v56-rmm-agent-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "rmm";
      card.dataset.settingsCat = "rmm";
      grid.appendChild(card);
    }

    let listData = { agents: [] };
    try {
      listData = await fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() });
    } catch (e) {
      card.innerHTML = `<div class="settings-card-head"><h3 style="margin:0;display:inline-flex;align-items:center">${ico("shield", 16)}${esc(t("agentCardTitle", "Native Rust RMM Agents & Signed Scripting"))}</h3></div><p class="hint" style="margin:0;color:var(--danger,#ef4444)">${esc(e.message)}</p>`;
      return;
    }

    const agents = listData.agents || [];
    const autoUpd = listData.auto_update || {};
    S.autoUpdate = autoUpd;
    const onlineCount = agents.filter((a) => a.online).length;

    card.innerHTML = `
      <div class="settings-card-head" style="flex-wrap:wrap;gap:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center">${ico("shield", 16)}${esc(t("agentCardSettingsTitle", "RMM Agent Settings & Auto-Update Policy"))}</h3>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <label class="check-row" style="font-size:12px"><input type="checkbox" id="v56-rmm-tab-en" ${window.Z9RmmTab.isRmmTabEnabled(agents.length) ? "checked" : ""} /> ${esc(t("agentCardEnableTab", "Enable RMM Tab"))}</label>
          <span class="v24-pill ${onlineCount > 0 ? "ok" : ""}" style="font-size:11px">${esc(t("agentCardNOnline", "{n}/{total} online").replace("{n}", onlineCount).replace("{total}", agents.length))}</span>
          <button type="button" class="btn xs primary" id="v56-rmm-goto-deploy">${ico("key", 12)} ${esc(t("agentCardGotoDeploy", "Deploy / Enroll Agent →"))}</button>
        </div>
      </div>
      <p class="hint" style="margin:0">${esc(t("agentCardSetDesc", "Configure RMM tab visibility, signed SHA-256 agent auto-updates, Windows System Tray branding, and Windows Uninstall PIN tamper protection. Manage enrolled endpoints, scripts, and agent installer generation inside the RMM tab."))}</p>

      <div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:8px">
        <div style="font-weight:600;font-size:12.5px">${esc(t("agentCardUpdHead", "Signed Agent Auto-Update Policy (SHA-256 Verified)"))}</div>
        <p class="hint" style="margin:0">${esc(t("agentCardUpdDesc", "When enabled, outdated agents receive an HMAC-SHA256 signed update directive on check-in, verify the binary SHA-256 checksum before swapping, and restart cleanly via systemd / Windows Service."))}</p>
        <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center">
          <label class="check-row"><input type="checkbox" id="v56-rmm-upd-en" ${autoUpd.enabled !== false ? "checked" : ""} /> ${esc(t("agentCardUpdEnable", "Enable Auto-Update"))}</label>
          <span class="v24-pill ok" style="font-size:11px">${esc(t("rmmLatestVer", "Latest: {v}").replace("{v}", autoUpd.target_version ? `v${autoUpd.target_version}` : document.getElementById("app-version-badge")?.textContent || "—"))}</span>
          <button type="button" class="btn xs primary" id="v56-rmm-upd-save">${ico("save", 12)} ${esc(t("agentCardUpdSave", "Save Update Policy"))}</button>
          <button type="button" class="btn xs" id="v56-rmm-upd-check">${ico("refresh", 12)} ${esc(t("agentCardUpdCheckNow", "Check for updates now"))}</button>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;padding-top:6px;border-top:1px solid var(--border)">
          <label class="check-row"><input type="checkbox" id="v56-rmm-win-tray" ${autoUpd.win_show_tray_icon !== false ? "checked" : ""} /> ${esc(t("agentCardWinTray", "Show Windows System Tray Icon (next to clock, synced to HKLM\\SOFTWARE\\LAN-NOC\\Agent)"))}</label>
          <input id="v56-rmm-win-ico" type="text" value="${esc(autoUpd.win_tray_icon_path || "C:\\Program Files\\LAN-NOC-Agent\\lannoc-agent.ico")}" placeholder="C:\\Program Files\\LAN-NOC-Agent\\lannoc-agent.ico" style="flex:1;min-width:240px;font-family:monospace;font-size:11.5px" />
        </div>
        <details id="v257-tray-designer" style="border:1px solid var(--border);border-radius:10px;padding:10px 12px;background:var(--panel)">
          <summary style="cursor:pointer;font-weight:600;font-size:12.5px;display:flex;align-items:center;justify-content:space-between;gap:6px;list-style:none">
            <span style="display:inline-flex;align-items:center;gap:6px">${ico("sliders", 14)} ${esc(t("agentCardTrayDesignerTitle", "White-Label Windows Tray Popup & Live Designer"))}</span>
            <span class="hint" style="margin:0;font-size:11px;font-weight:500">${esc(t("commonClickExpand", "Click to expand"))} ▾</span>
          </summary>
          <div style="margin-top:10px;display:grid;grid-template-columns:minmax(260px,1.25fr) minmax(240px,0.95fr);gap:14px;align-items:start">
            <div style="display:flex;flex-direction:column;gap:8px;font-size:12px">
              <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
                <span style="font-weight:600">${esc(t("agentCardPalette", "Palette"))}:</span>
                <button type="button" class="btn xs v257-pal" data-pal="midnight">Midnight NOC</button>
                <button type="button" class="btn xs v257-pal" data-pal="arctic">Arctic Light</button>
                <button type="button" class="btn xs v257-pal" data-pal="emerald">Emerald MSP</button>
                <button type="button" class="btn xs v257-pal" data-pal="amber">Amber Ops</button>
              </div>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
                <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("agentCardBrandName", "Brand / Company Title"))}</span><input id="v257-brand" type="text" maxlength="64" /></label>
                <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("agentCardSubtitle", "Subtitle / Tagline"))}</span><input id="v257-sub" type="text" maxlength="96" /></label>
              </div>
              <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("agentCardLogoUrl", "Logo URL (optional HTTPS or data:image)"))}</span><input id="v257-logo" type="text" placeholder="https://example.com/logo.png" /></label>
              <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center">
                <label style="display:inline-flex;align-items:center;gap:4px"><span>${esc(t("rmmTrayBg", "Background"))}</span><input id="v257-bg" type="color" style="width:28px;height:24px;padding:0;border:none" /></label>
                <label style="display:inline-flex;align-items:center;gap:4px"><span>${esc(t("rmmTrayButtons", "Buttons"))}</span><input id="v257-card" type="color" style="width:28px;height:24px;padding:0;border:none" /></label>
                <label style="display:inline-flex;align-items:center;gap:4px"><span>${esc(t("rmmTrayAccent", "Accent"))}</span><input id="v257-acc" type="color" style="width:28px;height:24px;padding:0;border:none" /></label>
                <label style="display:inline-flex;align-items:center;gap:4px"><span>${esc(t("agentCardFtText", "Text"))}</span><input id="v257-txt" type="color" style="width:28px;height:24px;padding:0;border:none" /></label>
              </div>
              <div style="display:flex;flex-wrap:wrap;gap:10px">
                <label class="check-row"><input type="checkbox" id="v257-show-ip" /> ${esc(t("agentCardShowCopyIp", "Copy Hostname & IP"))}</label>
                <label class="check-row"><input type="checkbox" id="v257-show-sup" /> ${esc(t("agentCardShowSupport", "Request Remote Support"))}</label>
                <label class="check-row"><input type="checkbox" id="v257-show-net" /> ${esc(t("agentCardShowNet", "Quick Network Check"))}</label>
                <label class="check-row"><input type="checkbox" id="v257-show-rb" /> ${esc(t("agentCardShowReboot", "Reboot Snooze Banner"))}</label>
              </div>
              <div style="border-top:1px solid var(--border);padding-top:6px">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px">
                  <span style="font-weight:600">${esc(t("agentCardCustomLinks", "Custom Links (Support Portal, Intranet, Status Page)"))}</span>
                  <button type="button" class="btn xs" id="v257-add-link">+ ${esc(t("agentCardAddLink", "Add Link"))}</button>
                </div>
                <div id="v257-links-list" style="display:flex;flex-direction:column;gap:4px"></div>
              </div>
              <div style="display:flex;gap:8px;align-items:center">
                <button type="button" class="btn xs primary" id="v257-save-theme">${ico("save", 12)} ${esc(t("agentCardSaveTrayTheme", "Save Tray Theme"))}</button>
                <span class="hint" style="margin:0;font-size:11px">${esc(t("agentCardSyncHint", "Synced automatically to Windows endpoints on next check-in."))}</span>
              </div>
            </div>
            <div style="display:flex;flex-direction:column;gap:6px">
              <div class="hint" style="margin:0;font-size:11px;font-weight:600">${esc(t("agentCardLivePreview", "Live Windows Tray Popup Preview"))}</div>
              <div id="v257-preview" style="border-radius:12px;padding:14px;box-shadow:0 10px 28px rgba(0,0,0,.35);border:1px solid rgba(148,163,184,.25);min-height:220px"></div>
            </div>
          </div>
        </details>
        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding-top:6px;border-top:1px solid var(--border)">
          <span style="font-weight:600;font-size:12px">${esc(t("agentCardWinPinLbl", "Windows Uninstall PIN (Tamper Protection)"))}</span>
          <span class="v24-pill ${autoUpd.win_uninstall_pin_set ? "ok" : ""}" style="font-size:10.5px">${autoUpd.win_uninstall_pin_set ? esc(t("agentCardWinPinOn", "PIN Protected")) : esc(t("agentCardWinPinOff", "Self-Removal Allowed"))}</span>
          <input id="v56-rmm-win-pin" type="password" placeholder="${esc(t("agentCardWinPinKeepPh", "New PIN (leave empty to keep the current one)"))}" style="width:240px;font-size:11.5px" />
          ${autoUpd.win_uninstall_pin_set ? `<button type="button" class="btn xs" id="v56-rmm-win-pin-clr">${esc(t("agentCardWinPinClr", "Clear PIN"))}</button>` : ""}
        </div>
        <div class="hint" style="margin:0;font-size:11px">${esc(t("agentCardWinPinHint", "If set, users attempting to uninstall the Windows agent locally are prompted for this PIN (hashed with SHA-256 in HKLM\\SOFTWARE\\LAN-NOC\\Agent). Server-signed Delete & Uninstall always works without the PIN."))}</div>
        ${autoUpd.last_checked_at ? `<div class="hint" style="margin:0;font-size:11px">${esc(t("agentCardUpdLast", "Last GitHub check"))}: ${esc(autoUpd.last_checked_at)}</div>` : ""}
      </div>

      <details style="border:1px solid var(--border);border-radius:10px;padding:8px 12px;background:var(--panel2)">
        <summary style="cursor:pointer;font-weight:600;font-size:12.5px;display:flex;align-items:center;justify-content:space-between;gap:6px;list-style:none"><span style="display:inline-flex;align-items:center;gap:6px">${ico("info", 14)} ${esc(t("rmmDeployGuideTitle", "RMM Agent Install & Security Manual (Linux systemd, Windows Service / GPO & Auto-Update)"))}</span><span class="hint" style="margin:0;font-size:11px;font-weight:500">${esc(t("commonClickExpand", "Click to expand"))} ▾</span></summary>
        <div style="margin-top:8px;display:flex;flex-direction:column;gap:6px;font-size:12px;line-height:1.5">
          <div><strong>1. ${esc(t("agentCardGuideS1", "Zero Inbound Ports"))}:</strong> ${esc(t("agentCardGuideS1D", "Agents connect outbound-only over HTTPS to Z9 Control Center. No firewall ports need to be opened on managed endpoints (no WinRM or SSH required after enrollment)."))}</div>
          <div><strong>2. ${esc(t("agentCardGuideS2", "Linux (Debian/Ubuntu/Raspberry Pi)"))}:</strong> ${esc(t("agentCardGuideS2D", "Run the generated 1-line curl | sudo bash command. It installs /usr/local/bin/lannoc-agent, stores credentials in /etc/lannoc-agent/config.json (0600 root:root), and enables lannoc-agent.service."))}</div>
          <div><strong>3. ${esc(t("agentCardGuideS3", "Windows Server / Desktop / GPO"))}:</strong> ${esc(t("agentCardGuideS3D", "Run the generated PowerShell installer as Administrator (or deploy msiexec /i z9-agent-windows-x86_64.msi /qn SERVER=... TOKEN=... via GPO/Intune). Config ACLs are locked to SYSTEM & Administrators."))}</div>
          <div><strong>4. ${esc(t("agentCardGuideS4", "Signed Remote Scripting & Auto-Updates"))}:</strong> ${esc(t("agentCardGuideS4D", "Agents default to Read-Only Telemetry. Opt-in Remote Exec verifies per-agent HMAC-SHA256 signatures with a 60s anti-replay window; Auto-Updates verify SHA-256 binary checksums before atomic replacement."))}</div>
        </div>
      </details>
    `;

    card.querySelector("#v56-rmm-tab-en")?.addEventListener("change", (ev) => {
      window.Z9RmmTab.setRmmTabEnabled(Boolean(ev.target.checked));
    });
    card.querySelector("#v56-rmm-goto-deploy")?.addEventListener("click", () => {
      window.Z9RmmTab.setRmmTabEnabled(true);
      S.sub = "deploy";
      document.getElementById("tab-rmm")?.click();
    });

    card.querySelector("#v56-rmm-win-pin-clr")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v56/rmm-agent/update-policy", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ clear_win_uninstall_pin: true }),
        });
        toast(t("agentCardWinPinClearedToast", "Windows Uninstall PIN cleared — local self-removal is now allowed."));
        renderRustRmmCard();
      } catch (e) { toast(e.message, "err"); }
    });

    // Phase 25.7: Interactive White-Label Windows Tray Designer
    const _v257Palettes = {
      midnight: { bg_color: "#0f172a", card_color: "#1e293b", accent_color: "#38bdf8", text_color: "#f8fafc" },
      arctic:   { bg_color: "#f8fafc", card_color: "#ffffff", accent_color: "#2563eb", text_color: "#0f172a" },
      emerald:  { bg_color: "#06201a", card_color: "#0b3329", accent_color: "#10b981", text_color: "#ecfdf5" },
      amber:    { bg_color: "#1c1409", card_color: "#2e2110", accent_color: "#f59e0b", text_color: "#fffbeb" },
    };
    const _v257Theme = Object.assign({
      brand_name: "Z9 Control Center IT Support",
      subtitle: "Managed Endpoint & Helpdesk",
      palette: "midnight",
      bg_color: "#0f172a", card_color: "#1e293b", accent_color: "#38bdf8", text_color: "#f8fafc",
      logo_url: "", show_copy_ip: true, show_support: true, show_netcheck: true, show_reboot_banner: true,
      custom_links: [],
    }, (autoUpd.win_tray_theme && typeof autoUpd.win_tray_theme === "object") ? autoUpd.win_tray_theme : {});
    _v257Theme.custom_links = Array.isArray(_v257Theme.custom_links) ? _v257Theme.custom_links.map((x) => ({ label: x.label || "", url: x.url || "" })) : [];

    const _v257SyncInputs = () => {
      const setV = (id, v) => { const el = card.querySelector(id); if (el) el.value = v || ""; };
      const setC = (id, v) => { const el = card.querySelector(id); if (el) el.checked = v !== false; };
      setV("#v257-brand", _v257Theme.brand_name);
      setV("#v257-sub", _v257Theme.subtitle);
      setV("#v257-logo", _v257Theme.logo_url);
      setV("#v257-bg", _v257Theme.bg_color);
      setV("#v257-card", _v257Theme.card_color);
      setV("#v257-acc", _v257Theme.accent_color);
      setV("#v257-txt", _v257Theme.text_color);
      setC("#v257-show-ip", _v257Theme.show_copy_ip);
      setC("#v257-show-sup", _v257Theme.show_support);
      setC("#v257-show-net", _v257Theme.show_netcheck);
      setC("#v257-show-rb", _v257Theme.show_reboot_banner);
    };
    const _v257RenderLinks = () => {
      const box = card.querySelector("#v257-links-list");
      if (!box) return;
      box.innerHTML = _v257Theme.custom_links.map((lk, i) => `
        <div style="display:flex;gap:4px;align-items:center">
          <input class="v257-lk-lbl" data-i="${i}" type="text" value="${esc(lk.label)}" placeholder="Support Portal" style="width:38%;font-size:11.5px" />
          <input class="v257-lk-url" data-i="${i}" type="text" value="${esc(lk.url)}" placeholder="https://support.example.com" style="flex:1;font-size:11.5px;font-family:monospace" />
          <button type="button" class="btn xs v257-lk-del" data-i="${i}">✕</button>
        </div>`).join("") || `<div class="hint" style="margin:0;font-size:11px">${esc(t("agentCardNoLinks", "No custom links added yet."))}</div>`;
      box.querySelectorAll(".v257-lk-lbl").forEach((el) => el.addEventListener("input", () => { _v257Theme.custom_links[Number(el.dataset.i)].label = el.value; _v257RenderPreview(); }));
      box.querySelectorAll(".v257-lk-url").forEach((el) => el.addEventListener("input", () => { _v257Theme.custom_links[Number(el.dataset.i)].url = el.value; _v257RenderPreview(); }));
      box.querySelectorAll(".v257-lk-del").forEach((el) => el.addEventListener("click", () => { _v257Theme.custom_links.splice(Number(el.dataset.i), 1); _v257RenderLinks(); _v257RenderPreview(); }));
    };
    const _v257RenderPreview = () => {
      const prev = card.querySelector("#v257-preview");
      if (!prev) return;
      prev.style.background = _v257Theme.bg_color;
      prev.style.color = _v257Theme.text_color;
      const btnStyle = `display:flex;align-items:center;justify-content:space-between;width:100%;padding:7px 10px;border-radius:7px;background:${esc(_v257Theme.card_color)};color:${esc(_v257Theme.text_color)};border:1px solid ${esc(_v257Theme.accent_color)}55;font-size:12px;margin-top:6px;text-align:start`;
      const logoHtml = _v257Theme.logo_url && /^(https?:\/\/|data:image\/)/i.test(_v257Theme.logo_url)
        ? `<img src="${esc(_v257Theme.logo_url)}" alt="" style="width:26px;height:26px;border-radius:6px;object-fit:contain;background:rgba(255,255,255,.08)" />`
        : `<span style="display:inline-flex;align-items:center;justify-content:center;width:26px;height:26px;border-radius:6px;background:${esc(_v257Theme.accent_color)}22;color:${esc(_v257Theme.accent_color)};font-weight:700;font-size:12px">●</span>`;
      const items = [];
      if (_v257Theme.show_copy_ip) items.push(`<div style="${btnStyle}"><span>Copy Hostname &amp; IP</span><span style="opacity:.65;font-size:10.5px">PC-01 · 192.168.50.10</span></div>`);
      if (_v257Theme.show_support) items.push(`<div style="${btnStyle}"><span>Request Remote Support...</span><span style="color:${esc(_v257Theme.accent_color)}">→</span></div>`);
      if (_v257Theme.show_netcheck) items.push(`<div style="${btnStyle}"><span>Quick Network Check</span><span style="color:var(--green);font-size:10.5px">Online</span></div>`);
      for (const lk of _v257Theme.custom_links) {
        if ((lk.label || "").trim()) items.push(`<div style="${btnStyle}"><span>${esc(lk.label)}</span><span style="color:${esc(_v257Theme.accent_color)};font-size:11px">↗</span></div>`);
      }
      const rbHtml = _v257Theme.show_reboot_banner
        ? `<div style="margin-top:8px;padding:7px 9px;border-radius:7px;background:${esc(_v257Theme.accent_color)}1c;border:1px solid ${esc(_v257Theme.accent_color)}66;font-size:11px"><strong>Restart required</strong> · Updates installed <span style="float:right;opacity:.85">Snooze 1h / 4h</span></div>`
        : "";
      prev.innerHTML = `
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px">
          ${logoHtml}
          <div style="min-width:0">
            <div style="font-weight:700;font-size:13px;color:${esc(_v257Theme.accent_color)};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(_v257Theme.brand_name || "Z9 Control Center IT Support")}</div>
            <div style="font-size:11px;opacity:.78;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(_v257Theme.subtitle || "")}</div>
          </div>
        </div>
        ${items.join("")}
        ${rbHtml}`;
    };
    _v257SyncInputs();
    _v257RenderLinks();
    _v257RenderPreview();
    card.querySelectorAll(".v257-pal").forEach((b) => b.addEventListener("click", () => {
      const p = _v257Palettes[b.dataset.pal];
      if (!p) return;
      _v257Theme.palette = b.dataset.pal;
      Object.assign(_v257Theme, p);
      _v257SyncInputs();
      _v257RenderPreview();
    }));
    [["#v257-brand", "brand_name"], ["#v257-sub", "subtitle"], ["#v257-logo", "logo_url"], ["#v257-bg", "bg_color"], ["#v257-card", "card_color"], ["#v257-acc", "accent_color"], ["#v257-txt", "text_color"]].forEach(([sel, key]) => {
      card.querySelector(sel)?.addEventListener("input", (ev) => {
        _v257Theme[key] = ev.target.value;
        if (key.endsWith("_color")) _v257Theme.palette = "custom";
        _v257RenderPreview();
      });
    });
    [["#v257-show-ip", "show_copy_ip"], ["#v257-show-sup", "show_support"], ["#v257-show-net", "show_netcheck"], ["#v257-show-rb", "show_reboot_banner"]].forEach(([sel, key]) => {
      card.querySelector(sel)?.addEventListener("change", (ev) => {
        _v257Theme[key] = Boolean(ev.target.checked);
        _v257RenderPreview();
      });
    });
    card.querySelector("#v257-add-link")?.addEventListener("click", () => {
      if (_v257Theme.custom_links.length >= 8) return;
      _v257Theme.custom_links.push({ label: "", url: "https://" });
      _v257RenderLinks();
      _v257RenderPreview();
    });
    card.querySelector("#v257-save-theme")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v56/rmm-agent/update-policy", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ win_tray_theme: _v257Theme }),
        });
        toast(t("agentCardTraySavedToast", "White-label Windows tray theme saved and queued for endpoint sync."));
      } catch (e) { toast(e.message, "err"); }
    });

    card.querySelector("#v56-rmm-upd-save")?.addEventListener("click", async () => {
      try {
        const en = Boolean(card.querySelector("#v56-rmm-upd-en")?.checked);
        await fetchJson("/api/v56/rmm-agent/update-policy", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({
            enabled: en,
            win_show_tray_icon: Boolean(card.querySelector("#v56-rmm-win-tray")?.checked),
            win_tray_icon_path: card.querySelector("#v56-rmm-win-ico")?.value || "",
            win_uninstall_pin: card.querySelector("#v56-rmm-win-pin")?.value || "",
            win_tray_theme: _v257Theme,
          }),
        });
        if (en) {
          await fetchJson("/api/v56/rmm-agent/update-check-github", { method: "POST", headers: rmmHeaders(), body: "{}" }).catch(() => {});
        }
        toast(t("agentCardUpdSavedToast", "RMM Agent Auto-Update policy saved."));
        renderRustRmmCard();
      } catch (e) { toast(e.message, "err"); }
    });

    card.querySelector("#v56-rmm-upd-check")?.addEventListener("click", async () => {
      const btn = card.querySelector("#v56-rmm-upd-check");
      if (btn) btn.disabled = true;
      try {
        const res = await fetchJson("/api/v56/rmm-agent/update-check-github", {
          method: "POST",
          headers: rmmHeaders(),
          body: "{}",
        });
        const ver = res.tag || (res.policy && res.policy.target_version ? `v${res.policy.target_version}` : "—");
        toast(t("agentCardUpdCheckedToast", "Checked GitHub — latest agent release: {v}").replace("{v}", ver));
        renderRustRmmCard();
      } catch (e) {
        toast(e.message, "err");
        if (btn) btn.disabled = false;
      }
    });
  }

  renderRustRmmCard();
  ["z9:signed-in", "z9:langchange"].forEach((name) => window.addEventListener(name, renderRustRmmCard));
  document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(renderRustRmmCard, 200));
})();
