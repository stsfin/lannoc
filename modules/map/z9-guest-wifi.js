/* Z9 Control Center — Guest Wi-Fi (Tools): the password on the router, its QR code, posters, info screen, printing and signage. */
(() => {
  "use strict";

  const { t, esc, trMsg, serverText, errorText, authHeaders, fetchOk, drawCard, copyText, languageOptions, say } = window.LanMapCore;
  const svgI = (name, size = 14) => window.LanMapIcons?.svgIcon?.(name, size, true) || "";
  const when = (at) => (at ? window.LanMapI18n.formatTs(at) : "");
  const told = (d) => (d.ok ? "✅ " : "❌ ") + serverText(d.key, d.text, d.params); // how a message, a printing or an upload went
  const fault = (e) => "❌ " + trMsg(e.message);
  const post = (what, body) => fetchOk(`/api/v47/guest-wifi${what}`, { method: "POST", headers: authHeaders(), body: JSON.stringify(body) });

  function pageHtml(c, brands) {
    const qrUrl = `/guest-wifi/qr.svg?qr_only=1&t=${encodeURIComponent(c.lastRotated || Date.now())}`;
    const selLang = c.posterLang || window.LanMapI18n?.getLang?.() || "en";
    const selTheme = c.infoscreenTheme === "light" ? "light" : "dark";
    const origin = window.location.origin || "";
    const screenPath = `/guest-wifi/screen?lang=${encodeURIComponent(selLang)}&theme=${selTheme}`;
    const svgPath = `/guest-wifi/qr.svg?lang=${encodeURIComponent(selLang)}&theme=${selTheme}`;
    const pngPath = `/guest-wifi/qr.png?theme=${selTheme}`;
    const pdfPath = `/api/v47/guest-wifi/poster.pdf?lang=${encodeURIComponent(selLang)}`;
    const histRows = (c.history || []).slice(0, 6).map((h) => `
      <div style="display:flex;justify-content:space-between;font-size:11.5px;padding:4px 7px;border:1px solid var(--border);border-radius:6px">
        <span><b>${esc(h.ssid)}</b> · <code>${esc(h.password)}</code></span>
        <span class="hint">${esc(when(h.ts))}</span>
      </div>`).join("");
    return `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:14px;align-items:stretch">
        <div class="settings-card" style="margin:0;display:flex;flex-direction:column">
          <div class="settings-card-head">
            <h3 style="display:inline-flex;align-items:center;gap:6px">${svgI("wifi", 16)} ${esc(t("v47GuestTitle", "Daily Guest Wi-Fi Login & Auto-Rotating QR"))}</h3>
            <div style="display:flex;gap:6px">
              <button type="button" class="btn xs primary" id="v47-gw-rotate">${svgI("refresh", 12)} ${esc(t("v47GuestRotateBtn", "Rotate Password Now"))}</button>
              <button type="button" class="btn xs" id="v47-gw-save">${svgI("save", 12)} ${esc(t("v24SaveBtn", "Save"))}</button>
            </div>
          </div>
          ${window.LanMapToolsTab.linksHtml([{ key: "v26CatNetwork", label: "Hardware", cat: "network" }, { key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }])}
          <p class="hint">${esc(t("v47GuestHint", "Changes the guest Wi-Fi password on the router and shows it as a QR code on the card, the posters and the info screen. It can also be sent to Home Assistant, Telegram or Discord."))}</p>
          <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
            <input id="v47-gw-ssid" type="text" value="${esc(c.ssid || "")}" placeholder="Guest-WiFi" style="flex:1;min-width:140px" />
            <select id="v47-gw-rot" class="btn xs">${[["daily", t("v47GwDaily", "Daily")], ["weekly", t("v47GwWeekly", "Weekly")], ["schedule", t("guestRotSchedule", "By the schedule below")], ["manual", t("v47GwManual", "Manual")]].map(([id, name]) => `<option value="${id}" ${c.rotation === id ? "selected" : ""}>${esc(name)}</option>`).join("")}</select>
            <select id="v47-gw-rday" class="btn xs" title="${esc(t("guestRotAtTitle", "When the password changes"))}">${[1, 2, 3, 4, 5, 6, 7].map((d) => `<option value="${d}" ${Number(c.rotationDay || 1) === d ? "selected" : ""}>${esc(new Date(2024, 0, d).toLocaleDateString(window.LanMapI18n?.getLang?.() || "en", { weekday: "long" }))}</option>`).join("")}</select>
            <input id="v47-gw-rat" type="time" value="${esc((c.rotationAt || "06:00").padStart(5, "0"))}" title="${esc(t("guestRotAtTitle", "When the password changes"))}" style="width:104px" />
            <select id="v47-gw-style" class="btn xs"><option value="readable" ${c.wordStyle !== "strong" ? "selected" : ""}>${esc(t("v47GwReadable", "Readable (Word-Word-123)"))}</option><option value="strong" ${c.wordStyle === "strong" ? "selected" : ""}>${esc(t("v47GwStrong", "Strong 14-char"))}</option></select>
          </div>
          <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
            <select id="v47-gw-rtype" class="btn xs" style="min-width:190px">
              <option value="manual" ${c.routerType === "manual" ? "selected" : ""}>${esc(t("v47GwManualOnly", "Manual / Local QR Only"))}</option>
              ${brands.map((b) => `<option value="${esc(b.id)}" ${c.routerType === b.id ? "selected" : ""}>${esc(b.name)}</option>`).join("")}
            </select>
            <input id="v47-gw-rurl" type="text" value="${esc(c.routerUrl || "")}" placeholder="${esc(t("guestRouterUrlPh", "Router address (empty: the device from Settings)"))}" style="flex:1;min-width:200px" />
          </div>
          <div class="v24-row" id="v47-gw-login-row" style="margin-bottom:6px;flex-wrap:wrap">
            <input id="v47-gw-ruser" type="text" value="${esc(c.routerUser || "")}" placeholder="${esc(t("v52GwUserPh", "Username"))}" autocomplete="off" style="width:150px" />
            <input id="v47-gw-rpass" type="password" value="${esc(c.routerPass || "")}" placeholder="${esc(t("v52GwPassPh", "Password"))}" autocomplete="new-password" style="flex:1;min-width:140px" />
          </div>
          <p class="hint" id="v47-gw-untested" style="margin:0 0 6px">${esc(t("guestUntested", "Not tested against real hardware yet and may have bugs. If something does not work, please report it on"))} <a href="https://github.com/stsfin/lannoc/issues" target="_blank" rel="noopener">GitHub</a></p>
          <div class="v24-row" style="margin-bottom:8px">
            <input id="v47-gw-wh" type="text" value="${esc(c.notifyWebhook || "")}" placeholder="${esc(t("v47GwWebhookPh", "Optional Discord / Telegram / Home Assistant Webhook URL"))}" style="flex:1" />
          </div>
          <div id="v47-gw-msg" class="hint" style="margin-bottom:8px"></div>
          <div style="font-size:11.5px;font-weight:700;margin-bottom:4px;color:var(--muted)">${esc(t("v47GwRecentLbl", "Recent Rotations"))}</div>
          <div style="display:flex;flex-direction:column;gap:4px">${histRows || `<div class="hint">${esc(t("v47GwNoHist", "No rotation history yet."))}</div>`}</div>
        </div>
        <div class="settings-card" style="margin:0;text-align:center;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px">
          <div style="font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--accent);font-weight:700;display:inline-flex;align-items:center;gap:5px">${svgI("wifi", 13)} ${esc(t("v47GwLiveCardLbl", "Live Guest Wi-Fi Card"))}</div>
          <h2 style="margin:2px 0">${esc(c.ssid || "—")}</h2>
          <div style="background:#fff;padding:12px;border-radius:12px;width:224px;height:224px;display:flex;align-items:center;justify-content:center;box-sizing:border-box">
            <img src="${qrUrl}" width="200" height="200" alt="${esc(t("v47PsOptWifi", "Guest Wi-Fi QR Card"))}" style="display:block;width:200px;height:200px" />
          </div>
          <div style="width:100%;box-sizing:border-box;font-family:ui-monospace,Consolas,monospace;font-size:17px;font-weight:700;padding:8px 12px;border-radius:8px;background:var(--surface,#0b1120);border:1px solid var(--border)">${esc(c.password || "")}</div>
          <div class="hint" style="font-size:11px;margin:0">${esc(t("v47GwUpdatedLbl", "Updated"))} ${esc(when(c.lastRotated))}</div>
          <div style="display:flex;gap:6px;justify-content:center;align-items:center;flex-wrap:wrap">
            <select id="v47-gw-plang" class="btn xs" title="${esc(t("languageLabel", "Language"))}" aria-label="${esc(t("languageLabel", "Language"))}">
              ${languageOptions(selLang)}
            </select>
            <a id="v47-gw-poster-link" href="/api/v47/guest-wifi/poster?lang=${encodeURIComponent(selLang)}" target="_blank" class="btn xs primary" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px">${svgI("printer", 12)} ${esc(t("v47GuestPosterBtn", "Open Lobby / Print Poster"))}</a>
            <a id="v47-gw-pdf-link" href="${pdfPath}" target="_blank" class="btn xs" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px">${svgI("fileText", 12)} ${esc(t("v52GwPdfBtn", "A4 PDF"))}</a>
            <a id="v47-gw-screen-link" href="${screenPath}" target="_blank" class="btn xs" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px">${svgI("monitor", 12)} ${esc(t("v52GwScreenBtn", "Infoscreen"))}</a>
          </div>
        </div>
      </div>

      <div class="settings-card" style="margin:14px 0 0">
        <div class="settings-card-head">
          <h3 style="display:inline-flex;align-items:center;gap:6px">${svgI("monitor", 16)} ${esc(t("v52GwDeliveryTitle", "Automated Printing, Signage FTP/SFTP Push & Public Infoscreen"))}</h3>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="v52-gw-test-print">${svgI("printer", 12)} ${esc(t("v52GwTestPrintBtn", "Test Print Now"))}</button>
            <button type="button" class="btn xs" id="v52-gw-test-ftp">${svgI("upload", 12)} ${esc(t("v52GwTestFtpBtn", "Push Signage Now"))}</button>
            <button type="button" class="btn xs primary" id="v52-gw-save2">${svgI("save", 12)} ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
        </div>
        <p class="hint" style="margin-bottom:10px">${esc(t("v52GwDeliveryHint", "Expose zero-login white-label lobby TV / infoscreen endpoints, schedule morning QR sheet auto-printing (IPP :631, RAW :9100, CUPS, Windows), and push fresh PNG/SVG posters to external digital signage via FTP/FTPS/SFTP."))}</p>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;align-items:stretch">
          <!-- Public Infoscreen -->
          <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface,#0b1120);display:flex;flex-direction:column;gap:8px">
            <div style="font-size:12px;font-weight:700;display:inline-flex;align-items:center;gap:6px">${svgI("monitor", 13)} ${esc(t("v52GwInfoHdr", "Public Infoscreen & Image Endpoints"))}</div>
            <label class="check-row" style="font-size:12px">
              <input id="v52-gw-pub" type="checkbox" ${c.publicInfoscreen !== false ? "checked" : ""} />
              <span>${esc(t("v52GwPubLbl", "Allow public zero-login access (/guest-wifi/*)"))}</span>
            </label>
            <div class="v24-row" style="gap:6px;align-items:center">
              <select id="v52-gw-theme" class="btn xs" style="flex:1">
                <option value="dark" ${selTheme === "dark" ? "selected" : ""}>${esc(t("v52GwThemeDark", "Dark Theme"))}</option>
                <option value="light" ${selTheme === "light" ? "selected" : ""}>${esc(t("v52GwThemeLight", "Light Theme"))}</option>
              </select>
              <input id="v52-gw-refresh" type="number" min="30" max="3600" value="${Number(c.infoscreenRefreshSec || 300)}" title="${esc(t("guestRefreshTitle", "How often the info screen refreshes, in seconds"))}" style="width:76px" />
              <span class="hint" style="font-size:11px;margin:0">${esc(t("guestSecUnit", "sec"))}</span>
            </div>
            <div style="display:flex;flex-direction:column;gap:5px;font-size:11.5px;margin-top:auto">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <a href="${screenPath}" target="_blank" style="color:var(--accent);text-decoration:none;overflow:hidden;text-overflow:ellipsis"><code>/guest-wifi/screen</code></a>
                <button type="button" class="btn xs v52-copy-url" data-url="${esc(origin + screenPath)}" title="${esc(t("v43WhCopyUrl", "Copy URL"))}">${svgI("copy", 12)}</button>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <a href="${svgPath}" target="_blank" style="color:var(--accent);text-decoration:none"><code>/guest-wifi/qr.svg</code></a>
                <button type="button" class="btn xs v52-copy-url" data-url="${esc(origin + svgPath)}" title="${esc(t("v43WhCopyUrl", "Copy URL"))}">${svgI("copy", 12)}</button>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <a href="${pngPath}" target="_blank" style="color:var(--accent);text-decoration:none"><code>/guest-wifi/qr.png</code></a>
                <button type="button" class="btn xs v52-copy-url" data-url="${esc(origin + pngPath)}" title="${esc(t("v43WhCopyUrl", "Copy URL"))}">${svgI("copy", 12)}</button>
              </div>
            </div>
          </div>

          <!-- Cron Schedule & Auto-Print -->
          <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface,#0b1120);display:flex;flex-direction:column;gap:8px">
            <div style="font-size:12px;font-weight:700;display:inline-flex;align-items:center;gap:6px">${svgI("printer", 13)} ${esc(t("v52GwPrintHdr", "Cron Schedule & Auto-Print"))}</div>
            <div class="v24-row" style="gap:8px;align-items:center">
              <label class="check-row" style="font-size:12px;white-space:nowrap">
                <input id="v52-gw-sched-en" type="checkbox" ${c.autoScheduleEnabled ? "checked" : ""} />
                <span>${esc(t("v52GwCronLbl", "Schedule"))}</span>
              </label>
              <input id="v52-gw-cron" type="text" value="${esc(c.autoScheduleCron || "06:00")}" placeholder="06:00 / 0 6 * * 1-5" style="flex:1;min-width:110px" />
            </div>
            <div style="display:flex;gap:12px;flex-wrap:wrap;font-size:11.5px">
              <label class="check-row"><input id="v52-gw-aprint" type="checkbox" ${c.autoPrintOnRotate ? "checked" : ""} /><span>${esc(t("v52GwAutoPrint", "Auto-Print"))}</span></label>
              <label class="check-row"><input id="v52-gw-aftp" type="checkbox" ${c.autoFtpOnRotate ? "checked" : ""} /><span>${esc(t("v52GwAutoFtp", "Auto-FTP"))}</span></label>
            </div>
            <div class="v24-row" style="margin-bottom:6px;gap:6px">
              <select id="v52-gw-pmode" class="btn xs" style="flex:1">
                <option value="ipp" ${c.printMode === "ipp" ? "selected" : ""}>IPP (:631) / CUPS</option>
                <option value="raw9100" ${c.printMode === "raw9100" ? "selected" : ""}>RAW TCP (:9100)</option>
                <option value="cups_lp" ${c.printMode === "cups_lp" ? "selected" : ""}>Linux CUPS (lp)</option>
                <option value="windows" ${c.printMode === "windows" ? "selected" : ""}>Windows Printer</option>
              </select>
              <select id="v52-gw-pfmt" class="btn xs" style="width:92px">
                <option value="pdf" ${c.printFormat !== "ps" && c.printFormat !== "png" ? "selected" : ""}>PDF</option>
                <option value="ps" ${c.printFormat === "ps" ? "selected" : ""}>PostScript</option>
                <option value="png" ${c.printFormat === "png" ? "selected" : ""}>PNG</option>
              </select>
            </div>
            <input id="v52-gw-ptarget" type="text" value="${esc(c.printTarget || "")}" placeholder="http://192.168.1.50:631/ipp/print / 192.168.1.50:9100" style="width:100%;margin-bottom:4px" />
            <div class="hint" style="font-size:10.5px">${c.lastPrint ? esc(told(c.lastPrint)) + " · " + esc(when(c.lastPrint.at)) : c.lastPrintStatus ? esc(c.lastPrintStatus) + (c.lastPrintAt ? " · " + esc(when(c.lastPrintAt)) : "") : esc(t("v52GwNoPrintYet", "No print job sent yet."))}</div>
          </div>

          <!-- FTP / FTPS / SFTP Push -->
          <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface,#0b1120);display:flex;flex-direction:column;gap:8px">
            <div style="font-size:12px;font-weight:700;display:inline-flex;align-items:center;gap:6px">${svgI("upload", 13)} ${esc(t("v52GwFtpHdr", "Digital Signage FTP / FTPS / SFTP Push"))}</div>
            <div class="v24-row" style="gap:6px">
              <select id="v52-gw-fproto" class="btn xs" style="width:78px">
                <option value="ftp" ${c.ftpProtocol === "ftp" ? "selected" : ""}>FTP</option>
                <option value="ftps" ${c.ftpProtocol === "ftps" ? "selected" : ""}>FTPS</option>
                <option value="sftp" ${c.ftpProtocol === "sftp" ? "selected" : ""}>SFTP</option>
              </select>
              <input id="v52-gw-fhost" type="text" value="${esc(c.ftpHost || "")}" placeholder="signage.lan" style="flex:1;min-width:110px" />
              <input id="v52-gw-fport" type="number" value="${Number(c.ftpPort || 21)}" style="width:66px" />
            </div>
            <div class="v24-row" style="margin-bottom:6px;gap:6px">
              <input id="v52-gw-fuser" type="text" value="${esc(c.ftpUser || "")}" placeholder="${esc(t("v52GwUserPh", "Username"))}" style="flex:1" />
              <input id="v52-gw-fpass" type="password" value="${esc(c.ftpPass || "")}" placeholder="${esc(t("v52GwPassPh", "Password"))}" style="flex:1" />
            </div>
            <div class="v24-row" style="margin-bottom:4px;gap:6px">
              <input id="v52-gw-fdir" type="text" value="${esc(c.ftpRemoteDir || "/")}" placeholder="/signage" style="flex:1" />
              <input id="v52-gw-fname" type="text" value="${esc(c.ftpFilename || "guest-wifi")}" placeholder="guest-wifi" style="width:94px" />
              <select id="v52-gw-ffmt" class="btn xs" style="width:76px">
                <option value="png" ${c.ftpFormat === "png" ? "selected" : ""}>PNG</option>
                <option value="svg" ${c.ftpFormat === "svg" ? "selected" : ""}>SVG</option>
                <option value="both" ${c.ftpFormat === "both" ? "selected" : ""}>PNG+SVG</option>
              </select>
            </div>
            <div class="hint" style="font-size:10.5px">${c.lastFtp ? esc(told(c.lastFtp)) + " · " + esc(when(c.lastFtp.at)) : c.lastFtpStatus ? esc(c.lastFtpStatus) + (c.lastFtpAt ? " · " + esc(when(c.lastFtpAt)) : "") : esc(t("v52GwNoFtpYet", "No signage push sent yet."))}</div>
          </div>
        </div>
        <div id="v52-gw-deliv-msg" class="hint" style="margin-top:8px"></div>
      </div>
    `;
  }

  const load = () => fetchOk("/api/v47/guest-wifi", { headers: authHeaders() });

  // What somebody has typed and not saved stays, unless fresh is true. The first time a failed request leaves no form at all:
  // saving an empty one would wipe the settings on the server.
  async function draw(body, fresh) {
    let r;
    if (!body.dataset.loaded) body.innerHTML = `<div class="hint" style="padding:20px">${esc(t("v24Loading", "Loading…"))}</div>`;
    try {
      r = await load();
    } catch (e) {
      if (body.dataset.loaded) return say("v47-gw-msg", fault(e));
      body.innerHTML = `<div class="settings-card" style="margin:0"><div class="hint">${esc(fault(e))}</div><button type="button" class="btn xs" id="v47-gw-again">↻ ${esc(t("v61Refresh", "Refresh"))}</button></div>`;
      body.querySelector("#v47-gw-again").addEventListener("click", () => draw(body));
      return undefined;
    }
    const c = r.config || {};
    const brands = r.brands || []; // the routers whose password can be changed: {id, name, tested}
    body.querySelector(".v42-dep-bar")?.remove();
    drawCard(body, pageHtml(c, brands), fresh);
    body.dataset.loaded = "1";
    wire(body, c, brands, Boolean(r.limited)); // limited: without administrator rights the server sends only the guest login
    return undefined;
  }

  function wire(body, c, brands, limited) {
    const q = (sel) => body.querySelector(sel);
    window.LanMapToolsTab.wireLinks(body);
    const showRouterFields = () => {
      const id = q("#v47-gw-rtype").value;
      const typed = id !== "manual" && id !== "zyxel"; // Nebula has its sign-in on its own card
      const show = (sel, on, how) => { q(sel).style.display = on ? how : "none"; };
      show("#v47-gw-rurl", typed, "");
      show("#v47-gw-login-row", typed, "flex");
      show("#v47-gw-untested", brands.some((b) => b.id === id && !b.tested), "");
    };
    q("#v47-gw-rtype").addEventListener("change", showRouterFields);
    showRouterFields();
    const showRotation = () => {
      const how = q("#v47-gw-rot").value;
      q("#v47-gw-rday").style.display = how === "weekly" ? "" : "none";
      q("#v47-gw-rat").style.display = how === "weekly" || how === "daily" ? "" : "none";
      const sched = q("#v52-gw-sched-en");
      sched.disabled = how === "schedule"; // the password follows it
      if (how === "schedule") sched.checked = true;
    };
    q("#v47-gw-rot").addEventListener("change", showRotation);
    showRotation();
    q("#v52-gw-fproto").addEventListener("change", (e) => {
      const port = q("#v52-gw-fport");
      if (["", "21", "22"].includes(port.value)) port.value = e.target.value === "sftp" ? 22 : 21;
    });
    if (c.lastFailure) {
      say("v47-gw-msg", "❌ " + serverText("guestLastFailed", "Last change failed {when}: {reason}", { when: when(c.lastFailure.at), reason: errorText(c.lastFailure) }));
    }
    const showLinks = () => {
      const lg = encodeURIComponent(q("#v47-gw-plang").value);
      q("#v47-gw-poster-link").href = `/api/v47/guest-wifi/poster?lang=${lg}`;
      q("#v47-gw-pdf-link").href = `/api/v47/guest-wifi/poster.pdf?lang=${lg}`;
      q("#v47-gw-screen-link").href = `/guest-wifi/screen?lang=${lg}&theme=${encodeURIComponent(q("#v52-gw-theme").value)}`;
    };
    q("#v47-gw-plang").addEventListener("change", showLinks);
    q("#v52-gw-theme").addEventListener("change", showLinks);
    showLinks();
    const buttons = ["#v47-gw-rotate", "#v47-gw-save", "#v52-gw-save2", "#v52-gw-test-print", "#v52-gw-test-ftp"].map(q);
    if (limited) {
      say("v47-gw-msg", t("errSettingsLimited", "Sign in as an administrator to see and change these settings."));
      buttons.forEach((b) => { b.disabled = true; });
    }
    for (const inp of [q("#v47-gw-rpass"), q("#v52-gw-fpass")]) inp.addEventListener("focus", () => inp.select()); // a saved password shows as dots: typing replaces them
    body.querySelectorAll(".v52-copy-url").forEach((b) => b.addEventListener("click", () => copyText(b.dataset.url)));

    const collect = () => ({
      ssid: q("#v47-gw-ssid").value.trim(),
      rotation: q("#v47-gw-rot").value,
      rotationAt: q("#v47-gw-rat").value || "06:00",
      rotationDay: Number(q("#v47-gw-rday").value || 1),
      wordStyle: q("#v47-gw-style").value,
      posterLang: q("#v47-gw-plang").value || "en",
      routerType: q("#v47-gw-rtype").value,
      routerUrl: q("#v47-gw-rurl").value.trim(),
      routerUser: q("#v47-gw-ruser").value.trim(),
      routerPass: q("#v47-gw-rpass").value,
      notifyWebhook: q("#v47-gw-wh").value.trim(),
      publicInfoscreen: !!q("#v52-gw-pub").checked,
      infoscreenTheme: q("#v52-gw-theme").value || "dark",
      infoscreenRefreshSec: Number(q("#v52-gw-refresh").value || 300),
      autoScheduleEnabled: !!q("#v52-gw-sched-en").checked,
      autoScheduleCron: q("#v52-gw-cron").value.trim() || "06:00",
      autoPrintOnRotate: !!q("#v52-gw-aprint").checked,
      autoFtpOnRotate: !!q("#v52-gw-aftp").checked,
      printMode: q("#v52-gw-pmode").value || "ipp",
      printFormat: q("#v52-gw-pfmt").value || "pdf",
      printTarget: q("#v52-gw-ptarget").value.trim() || "",
      ftpProtocol: q("#v52-gw-fproto").value || "ftp",
      ftpHost: q("#v52-gw-fhost").value.trim() || "",
      ftpPort: Number(q("#v52-gw-fport").value || 21),
      ftpUser: q("#v52-gw-fuser").value.trim() || "",
      ftpPass: q("#v52-gw-fpass").value || "",
      ftpRemoteDir: q("#v52-gw-fdir").value.trim() || "/",
      ftpFilename: q("#v52-gw-fname").value.trim() || "guest-wifi",
      ftpFormat: q("#v52-gw-ffmt").value || "png",
    });
    // Saves the form, runs what the button does on top, draws the page anew and says how it went.
    const button = (sel, msgId, busy, run, ask) => q(sel).addEventListener("click", async () => {
      if (ask && !(await window.LanMapUI.confirm(ask()))) return;
      buttons.forEach((b) => { b.disabled = true; }); // the router can take half a minute
      say(msgId, busy);
      try {
        await post("", collect());
        const done = await run?.();
        await draw(body, true);
        say(msgId, done || t("v24SavedOk", "✓ Saved."));
      } catch (e) {
        buttons.forEach((b) => { b.disabled = false; });
        say(msgId, fault(e));
      }
    });
    const sent = (r) => "✅ " + serverText(r.message_key, r.message, r.message_params);
    button("#v47-gw-save", "v47-gw-msg", "…");
    button("#v52-gw-save2", "v52-gw-deliv-msg", "…");
    button("#v52-gw-test-print", "v52-gw-deliv-msg", "🖨️ …", async () => sent(await post("/print", {})));
    button("#v52-gw-test-ftp", "v52-gw-deliv-msg", "📤 …", async () => sent(await post("/ftp-push", {})));
    button("#v47-gw-rotate", "v47-gw-msg", "…", async () => {
      const r = await post("/rotate", {});
      const said = !r.router ? t("guestLocalDone", "The card has a new password. Change it on the router too.")
        : serverText(...(r.router.checked ? ["guestRouterDone", "{vendor} now has the new password."]
          : ["guestRouterTold", "{vendor} accepted the new password, but does not show it for checking."]), r.router);
      return `✅ ${[said, ...(r.delivery || []).map(told)].join(" · ")}`;
    }, () => t("guestRotateAsk", "Change the guest Wi-Fi password now? Guests who are connected have to join again with the new one."));
  }

  window.LanMapToolsTab.addPage({ id: "guestwifi", label: () => `📶 ${t("v47ToolsGuestTab", "Daily Guest Wi-Fi & QR")}`, draw: (box) => draw(box) });
  window.LanMapHelp.registerTopic("guestwifi", "v90HelpTGuestWifi", "Guest Wi-Fi & QR", [["v90HelpGuestWifi1", "Create a new guest Wi-Fi password every day or when you want, sent to your router through its API (OpenWrt, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel)."], ["v90HelpGuestWifi2", "Open Lobby / Print Poster shows the QR code guests scan to join."]]);
})();
