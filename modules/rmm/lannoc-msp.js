/* Z9 Control Center — The company's own name and logos: on the top bar and the browser tab, and their card in Settings → Customization. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.LanMapCore;

  // The topbar slot of the page holds the Z9 logo until a company logo takes its place.
  const DEFAULT_LOGO_SVG = '<svg width="24" height="24" viewBox="0 0 512 512" style="flex-shrink:0;border-radius:5px" aria-hidden="true"><rect x="20" y="20" width="472" height="472" rx="112" fill="#0b1220" stroke="#1e293b" stroke-width="6"/><g fill="none" stroke="#22d3ee" stroke-width="24" stroke-linecap="round"><path d="M 98 328 A 174 174 0 0 1 324 96"/><path d="M 416 188 A 174 174 0 0 1 184 414"/></g><circle cx="378" cy="134" r="20" fill="#10b981"/><g fill="none" stroke="#ffffff" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"><path d="M 142 186 H 236 L 142 326 H 236"/><path d="M 358 228 A 42 42 0 1 0 316 270 H 358 V 228 A 42 42 0 0 0 316 186 M 358 228 V 284 A 42 42 0 0 1 316 326 H 284"/></g></svg>';

  const applyBranding = (cfg) => {
    const slot = document.getElementById("lanmap-brand-slot");
    if (!slot) return;
    if (!(cfg.enabled && (cfg.hasTopbarLogo || cfg.hasLogo || cfg.brandName))) {
      slot.innerHTML = `${DEFAULT_LOGO_SVG}<span>Z9 CC</span>`;
      slot.title = document.title = "Z9 Control Center";
      return;
    }
    const name = cfg.brandName || "Z9 CC";
    const topUrl = cfg.topbarLogoUrl || cfg.logoUrl || "";
    const logo = topUrl
      ? `<img src="${esc(topUrl)}" alt="" style="max-height:${logoHeight(cfg.topbarMaxHeightPx)}px;max-width:140px;width:auto;height:auto;object-fit:contain;border-radius:4px;vertical-align:middle;flex-shrink:0" />`
      : (cfg.hideDefaultIcon ? "" : DEFAULT_LOGO_SVG);
    slot.innerHTML = `${logo}<span>${esc(name)}</span>`;
    slot.title = document.title = cfg.brandSubtitle ? `${name} — ${cfg.brandSubtitle}` : name;
    const favUrl = cfg.faviconLogoUrl || topUrl;
    if (!favUrl) return;
    let fav = document.querySelector("link[rel='icon'], link[rel='shortcut icon']");
    if (!fav) {
      fav = document.createElement("link");
      fav.rel = "icon";
      document.head.appendChild(fav);
    }
    fav.href = favUrl;
  };
  const logoHeight = (px) => Math.max(16, Math.min(36, Number(px || 24)));

  // The three pictures: name in the request, element ids, text, size limit in MB.
  const SLOTS = [
    { id: "top", name: "topbar", remove: "removeTopbarLogo", title: ["v48BrandSlotTop", "Topbar Logo"], hint: ["v48BrandSlotTopHint", "Max 1 MB · ≤ 320×64 px (auto-capped at 140×36 px)"], mb: 1, has: "hasTopbarLogo", url: "topbarLogoUrl" },
    { id: "rep", name: "report", remove: "removeReportLogo", title: ["v48BrandSlotRep", "Reports & Posters"], hint: ["v48BrandSlotRepHint", "Max 3 MB · High-res PDF, Post-Mortem & QR Poster"], mb: 3, has: "hasReportLogo", url: "reportLogoUrl" },
    { id: "fav", name: "favicon", remove: "removeFaviconLogo", title: ["v48BrandSlotFav", "Favicon / Icon"], hint: ["v48BrandSlotFavHint", "Max 512 KB · Square 32×32–192×192 PNG/ICO/SVG"], mb: 0.5, has: "hasFaviconLogo", url: "faviconLogoUrl" },
  ];
  let picked = {};  // new pictures that have not been saved yet, by slot name

  async function mountBrandingCard(fresh) {
    const card = newSettingsCard("settings-v48-branding-card", "customization");
    if (!card) return;
    const title = `${ico("building", 15)} ${esc(t("v48BrandTitle", "Company White-Label Branding"))}`;
    const cfg = await loadOrSay(card, title, "/api/v48/branding", mountBrandingCard);
    if (!cfg) return;
    if (fresh === true) picked = {};
    applyBranding(cfg);
    const check = (id, key, english, on) => `<label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="${id}" ${on ? "checked" : ""} /> ${esc(t(key, english))}</label>`;
    const src = (s) => picked[s.name] || (cfg[s.has] ? cfg[s.url] : "");
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v48-br-reset">${ico("refresh", 13)} ${esc(t("v48BrandReset", "Reset to Default"))}</button>
          <button type="button" class="btn xs primary" id="v48-br-save">${ico("save", 13)} ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v48BrandDesc", "Upload your company logo (PNG, SVG, WebP, JPG, or ICO) and set a custom brand title to overwrite the default 🗺️ Z9 Control Center logo text, browser tab, reports, QR posters, and Wallboard TV header.").replace(/🗺️? ?/g, ""))}</p>
      <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
        <div id="v48-br-preview" style="display:inline-flex;align-items:center;gap:6px;font-weight:700;font-size:14px"></div>
        <span class="hint" id="v48-br-status" role="status" style="margin-left:auto;font-size:11px"></span>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48BrandNameLbl", "Custom Brand Title"))}</span>
          <input id="v48-br-name" type="text" value="${esc(cfg.brandName || "")}" placeholder="Acme NOC" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48BrandSubLbl", "Subtitle (Tab & Reports)"))}</span>
          <input id="v48-br-sub" type="text" value="${esc(cfg.brandSubtitle || "")}" />
        </label>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin-bottom:8px">
        ${SLOTS.map((s, i) => `
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:5px">
          <div style="font-size:11.5px;font-weight:700">${i + 1}. ${esc(t(...s.title))}</div>
          <div class="hint" style="font-size:10.5px">${esc(t(...s.hint))}</div>
          <div id="v48-br-prev-${s.id}" style="min-height:28px;display:flex;align-items:center"></div>
          <div style="display:flex;gap:4px;flex-wrap:wrap">
            <label class="btn xs" style="cursor:pointer;display:inline-flex;align-items:center;gap:4px">${ico("upload", 13)}${esc(t("v48BrandUploadShort", "Upload"))}<input id="v48-br-file-${s.id}" type="file" accept=".png,.svg,.webp,.jpg,.jpeg,.ico,image/*" style="display:none" /></label>
            <button type="button" class="btn xs" id="v48-br-rm-${s.id}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}: ${esc(t(...s.title))}" style="display:inline-flex;align-items:center">${ico("trash", 13)}</button>
          </div>
        </div>`).join("")}
      </div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        ${check("v48-br-en", "v48BrandEnable", "Enable White-Label", cfg.enabled)}
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-hideicon" ${cfg.hideDefaultIcon !== false ? "checked" : ""} /> ${esc(t("v48BrandHideIcon", "Replace 🗺️ icon").replace(/🗺️? ?/g, ""))}</label>
        <label style="display:inline-flex;align-items:center;gap:6px">${esc(t("v48BrandMaxH", "Topbar Height"))}: <input id="v48-br-maxh" type="range" min="16" max="36" value="${logoHeight(cfg.topbarMaxHeightPx)}" style="width:76px" /> <span id="v48-br-maxh-val"></span></label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px;font-size:11.5px">
        ${check("v48-br-rep", "v48BrandReports", "Executive & Post-Mortem Reports", cfg.applyToReports !== false)}
        ${check("v48-br-pos", "v48BrandPosters", "Guest Wi-Fi QR Posters", cfg.applyToPosters !== false)}
        ${check("v48-br-tv", "v48BrandWallboard", "Wallboard TV Header", cfg.applyToWallboard !== false)}
      </div>
    `, fresh);

    const $ = (id) => card.querySelector(`#v48-br-${id}`);
    const status = (text) => { $("status").textContent = text; };
    const preview = () => {
      const name = $("name").value.trim(), sub = $("sub").value.trim(), top = src(SLOTS[0]), height = logoHeight($("maxh").value);
      $("maxh-val").textContent = `${height}px`;
      const logo = top ? `<img src="${esc(top)}" alt="" style="max-height:${height}px;max-width:140px;object-fit:contain;border-radius:4px"/>` : (name && $("hideicon").checked ? "" : DEFAULT_LOGO_SVG);
      $("preview").innerHTML = `${logo}<span>${esc(name || "Z9 CC")}</span>${sub ? `<span class="hint" style="font-weight:400;font-size:11.5px;margin-left:4px">— ${esc(sub)}</span>` : ""}`;
      SLOTS.forEach((s, i) => {
        $(`prev-${s.id}`).innerHTML = src(s) ? `<img src="${esc(src(s))}" alt="" style="max-height:30px;max-width:130px;object-fit:contain"/>` : `<span class="hint">${i ? esc(t("v48BrandFallbackTop", "Uses Topbar Logo")) : "—"}</span>`;
        $(`rm-${s.id}`).disabled = !src(s);
      });
    };
    preview();
    ["name", "sub", "hideicon", "maxh"].forEach((id) => $(id).addEventListener("input", preview));

    SLOTS.forEach((s) => {
      $(`file-${s.id}`).addEventListener("change", (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        if (file.size > s.mb * 1048576) {
          e.target.value = "";
          status(`${t(...s.title)}: ${t("bundleErrSize", "This file is too large. The limit is {mb} MB.", { mb: s.mb })}`);
          return;
        }
        const fr = new FileReader();
        fr.onload = () => {
          e.target.value = "";
          picked[s.name] = String(fr.result || "");
          $("en").checked = true;
          status(`${t(...s.title)}: ${file.name} (${Math.round(file.size / 1024)} KB)`);
          preview();
        };
        fr.readAsDataURL(file);
      });
      press($(`rm-${s.id}`), async () => {
        if (picked[s.name]) { delete picked[s.name]; preview(); return; }  // a new picture that was never saved
        if (!(await window.LanMapCore.askDelete(t(...s.title)))) return;
        await postJson("/api/v48/branding", { [s.remove]: true });
        mountBrandingCard();
      });
    });

    press($("save"), async () => {
      const body = {
        enabled: $("en").checked, brandName: $("name").value, brandSubtitle: $("sub").value, hideDefaultIcon: $("hideicon").checked,
        topbarMaxHeightPx: Number($("maxh").value || 24), applyToReports: $("rep").checked, applyToPosters: $("pos").checked, applyToWallboard: $("tv").checked,
      };
      for (const [name, data] of Object.entries(picked)) body[`${name}LogoDataUrl`] = data;
      await postJson("/api/v48/branding", body);
      await mountBrandingCard(true);
      document.getElementById("v48-br-status").textContent = t("v48SavedOk", "Saved ✓");
    });
    press($("reset"), async () => {
      if (!(await window.LanMapUI.confirm(`${t("v48BrandReset", "Reset to Default")}?`, { danger: true, title: t("v48BrandTitle", "Company White-Label Branding") }))) return;
      await postJson("/api/v48/branding/reset", {});
      await mountBrandingCard(true);
      document.getElementById("v48-br-status").textContent = t("v87Done", "Done.");
    });
  }

  keepCard(mountBrandingCard);
  fetchJson("/api/v48/branding").then(applyBranding).catch(() => {});  // also where Settings is not on the page
})();

/* Z9 Control Center — The settings card for the helpdesk (Zendesk, Jira, Zoho Desk, Zammad): its address and rules, and the tickets Z9 has opened there. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, safeHttpUrl, fetchJson, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press, moreRows } = window.LanMapCore;

  const PRIORITIES = [["urgent", "prioUrgent", "Urgent"], ["high", "v69MobPrHigh", "High"], ["normal", "v52SimNormBtn", "Normal"], ["low", "v69MobPrLow", "Low"]];
  const STATES = { open: ["v28IncOpen", "Open"], resolved: ["v28IncResolved", "Resolved"], closed: ["v28IncClosed", "Closed"] };
  const field = (key, english, html) => `<label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t(key, english))}</span>${html}</label>`;

  async function mountHelpdeskCard(fresh) {
    const card = newSettingsCard("settings-v48-ticketing-card", "rmm");
    if (!card) return;
    const title = `${ico("inbox", 15)} ${esc(t("v48TicketTitle", "Ticketing System Integrations (Zendesk / Jira / Zoho / Zammad)"))}`;
    const c = await loadOrSay(card, title, "/api/v48/ticketing/config", mountHelpdeskCard);
    if (!c) return;
    const options = (rows, now) => rows.map(([v, label]) => `<option value="${v}" ${v === now ? "selected" : ""}>${esc(label)}</option>`).join("");
    const check = (id, key, english, on) => `<label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="${id}" ${on ? "checked" : ""} /> ${esc(t(key, english))}</label>`;
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <button type="button" class="btn xs" id="v48-tk-test">${ico("plug", 13)} ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v48TicketDesc", "Opens a helpdesk ticket when the internet, a critical device or a monitored service goes down, and closes it when it is back. Automation flows can open tickets too. The token can be a secret such as ${ENV:VAR}."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        ${field("v48TkProv", "Provider", `<select id="v48-tk-prov">${options([["zendesk", "Zendesk"], ["jira", "Jira Service Management"], ["zoho", "Zoho Desk"], ["zammad", "Zammad"]], c.provider || "zendesk")}</select>`)}
        ${field("v48TkUrl", "Base URL", `<input id="v48-tk-url" type="text" value="${esc(c.baseUrl || "")}" placeholder="https://company.zendesk.com" />`)}
        ${field("v48TkEmail", "Agent Email / User", `<input id="v48-tk-email" type="text" value="${esc(c.email || "")}" placeholder="noc@company.com" />`)}
        ${field("v48TkToken", "API Token", `<input id="v48-tk-tok" type="password" autocomplete="new-password" placeholder="${esc(c.apiTokenMasked || "")}" />`)}
        ${field("v48TkProj", "Project Key / Dept / Group", `<input id="v48-tk-proj" type="text" value="${esc(c.projectKey || "")}" placeholder="NOC / Users / OrgID" />`)}
        ${field("v48TkPrio", "Default Priority", `<select id="v48-tk-prio">${options(PRIORITIES.map(([v, key, english]) => [v, t(key, english)]), c.defaultPriority || "high")}</select>`)}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        ${check("v48-tk-en", "v48Enabled", "Enabled", c.enabled)}
        ${check("v48-tk-auto", "v48TkAutoCreate", "Auto-create on outage", c.autoCreateOnOutage !== false)}
        ${check("v48-tk-res", "v48TkAutoResolve", "Auto-resolve on recovery", c.autoResolveOnRecovery !== false)}
        ${check("v48-tk-dedup", "v48TkDedup", "Deduplicate open tickets", c.deduplicateOpen !== false)}
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:8px">
        <button type="button" class="btn xs primary" id="v48-tk-save">${ico("save", 13)} ${esc(t("v24SaveBtn", "Save"))}</button>
        <span class="hint" id="v48-tk-status" role="status" style="font-size:11px"></span>
      </div>
      <details id="v48-tk-newbox" style="margin-bottom:8px;font-size:11.5px" ${card.querySelector("#v48-tk-newbox")?.open ? "open" : ""}>
        <summary style="cursor:pointer">${esc(t("v48TkCreateManual", "Create Ticket"))}</summary>
        <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px">
          <input id="v48-tk-subj" type="text" maxlength="200" placeholder="${esc(t("v41CfgSubject", "Subject"))}" aria-label="${esc(t("v41CfgSubject", "Subject"))}" />
          <textarea id="v48-tk-desc" rows="2" placeholder="${esc(t("v34GroupDescPh", "Description"))}" aria-label="${esc(t("v34GroupDescPh", "Description"))}"></textarea>
          <div><button type="button" class="btn xs" id="v48-tk-new">${ico("plus", 13)} ${esc(t("v48TkCreateManual", "Create Ticket"))}</button></div>
        </div>
      </details>
      <div id="v48-tk-list" style="max-height:190px;overflow:auto;font-size:11.5px;border-top:1px solid var(--border);padding-top:6px"></div>
    `, fresh);

    const $ = (id) => card.querySelector(`#v48-tk-${id}`);
    const status = (text) => { const el = document.getElementById("v48-tk-status"); if (el) el.textContent = text; };
    const work = (id, fn) => press($(id), async () => { try { await fn(); } catch (e) { status(`✕ ${trMsg(e.message)}`); } });

    async function loadTickets() {
      const box = $("list");
      let rows;
      try { rows = (await fetchJson("/api/v48/ticketing/tickets")).tickets || []; } catch (e) {
        box.innerHTML = `<div class="hint">⚠️ ${esc(trMsg(e.message))}</div>`;
        return;
      }
      box.innerHTML = rows.slice(0, 50).map((tk) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border)">
          <div style="min-width:0;overflow-wrap:anywhere">
            <span class="badge" style="color:${tk.status === "open" ? "#f59e0b" : "#22c55e"}">${esc(STATES[tk.status] ? t(...STATES[tk.status]) : tk.status)}</span>
            <b>${esc(tk.subject)}</b> ${tk.remoteId ? `<span class="hint">#${esc(tk.remoteId)}</span>` : ""}
            <div class="hint" style="font-size:10.5px">${esc([tk.provider, tk.nodeIp || (tk.source === "manual" ? "" : tk.source), tk.note].filter(Boolean).join(" · "))}</div>
          </div>
          <div style="display:flex;gap:4px;flex-shrink:0">
            ${safeHttpUrl(tk.remoteUrl) ? `<a class="btn xs" href="${esc(safeHttpUrl(tk.remoteUrl))}" target="_blank" rel="noopener" aria-label="${esc(t("v24OpenLinkBtn", "Open"))}">↗</a>` : ""}
            ${tk.status === "open" ? `<button type="button" class="btn xs v48-tk-resbtn" data-id="${esc(tk.id)}" title="${esc(t("v28IncResolved", "Resolved"))}" aria-label="${esc(t("v28IncResolved", "Resolved"))}">✓</button>` : ""}
          </div>
        </div>`).join("") + moreRows(rows.length, 50) || `<div class="hint">${esc(t("v48TkEmpty", "No tickets logged yet."))}</div>`;
      box.querySelectorAll(".v48-tk-resbtn").forEach((b) => press(b, async () => {
        try {
          const r = await postJson("/api/v48/ticketing/resolve", { id: b.dataset.id });
          status(r.remote === false ? `⚠ ${t("v48TkRemoteOpen", "Closed here, but still open in the helpdesk.")} ${r.ticket?.note || ""}` : "");
        } catch (e) { status(`✕ ${trMsg(e.message)}`); }
        await loadTickets();
      }));
    }
    loadTickets();

    work("save", async () => {
      await postJson("/api/v48/ticketing/config", {
        enabled: $("en").checked, provider: $("prov").value, baseUrl: $("url").value, email: $("email").value, apiToken: $("tok").value, projectKey: $("proj").value,
        defaultPriority: $("prio").value, autoCreateOnOutage: $("auto").checked, autoResolveOnRecovery: $("res").checked, deduplicateOpen: $("dedup").checked,
      });
      await mountHelpdeskCard(true);
      status(t("v48SavedOk", "Saved ✓"));
    });
    work("test", async () => {
      status(t("v24Testing", "Testing…"));
      const r = await postJson("/api/v48/ticketing/test", {});
      status(`✓ ${r.provider}: ${r.identity}`);
    });
    work("new", async () => {
      const subject = $("subj").value.trim();
      if (!subject) { $("subj").focus(); return; }
      status(t("v24Loading", "Loading…"));
      await postJson("/api/v48/ticketing/create", { subject, description: $("desc").value, source: "manual" });
      $("subj").value = $("desc").value = "";
      status("");
      await loadTickets();
    });
  }

  keepCard(mountHelpdeskCard);
})();

/* Z9 Control Center — The settings card for IT Glue: sends the devices on the map to one organization there. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.LanMapCore;
  const field = (key, english, html) => `<label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t(key, english))}</span>${html}</label>`;

  async function mountItGlueCard(fresh) {
    const card = newSettingsCard("settings-v48-itglue-card", "rmm");
    if (!card) return;
    const title = `${ico("fileText", 15)} ${esc(t("v48ItgTitle", "IT Glue MSP Documentation Sync"))}`;
    const c = await loadOrSay(card, title, "/api/v48/itglue/config", mountItGlueCard);
    if (!c) return;
    const region = c.region || "eu";
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <button type="button" class="btn xs" id="v48-itg-test">${ico("plug", 13)} ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v48ItgDesc", "Sends the devices on the map (name, IP, MAC and serial number) to one IT Glue organization as configurations, by hand or on a schedule. One way: nothing is read back from IT Glue."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        ${field("v48ItgRegion", "IT Glue Region", `<select id="v48-itg-reg">${[["eu", "EU (api.eu.itglue.com)"], ["us", "US (api.itglue.com)"], ["au", "AU (api.au.itglue.com)"]].map(([v, l]) => `<option value="${v}" ${v === region ? "selected" : ""}>${l}</option>`).join("")}</select>`)}
        ${field("v48ItgKey", "API Key", `<input id="v48-itg-key" type="password" autocomplete="new-password" placeholder="${esc(c.apiKeyMasked || "ITG.••••••••")}" />`)}
        ${field("v48ItgOrgId", "Organization ID", `<input id="v48-itg-org" type="text" value="${esc(c.organizationId || "")}" placeholder="1234567" />`)}
        ${field("v48ItgInterval", "Sync Interval (min)", `<input id="v48-itg-int" type="number" min="5" max="1440" value="${esc(c.syncIntervalMin || 60)}" />`)}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-itg-en" ${c.enabled ? "checked" : ""} /> ${esc(t("v48Enabled", "Enabled"))}</label>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v48-itg-save">${ico("save", 13)} ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v48-itg-dry">${esc(t("v48DryPreview", "Preview Sync"))}</button>
        <button type="button" class="btn xs" id="v48-itg-sync">${ico("refresh", 13)} ${esc(t("v48SyncNow", "Sync Now"))}</button>
        <span class="hint" id="v48-itg-status" role="status" style="font-size:11px">${c.lastSyncSummary ? `${esc(window.LanMapI18n?.formatTs?.(c.lastSyncAt) ?? c.lastSyncAt)}: ${esc(c.lastSyncSummary)}` : ""}</span>
      </div>
    `, fresh);

    const $ = (id) => card.querySelector(`#v48-itg-${id}`);
    const status = (text) => { const el = document.getElementById("v48-itg-status"); if (el) el.textContent = text; };
    const work = (id, busy, fn) => press($(id), async () => {
      status(busy);
      try { status(await fn()); } catch (e) { status(`✕ ${trMsg(e.message)}`); }
    });
    // Testing and sending use what is on the card, so that is saved first.
    const save = async () => {
      await postJson("/api/v48/itglue/config", {
        enabled: $("en").checked, region: $("reg").value, apiKey: $("key").value, organizationId: $("org").value, syncIntervalMin: Number($("int").value || 60),
      });
      $("key").value = "";
    };
    work("save", "", async () => {
      await save();
      await mountItGlueCard(true);
      return t("v48SavedOk", "Saved ✓");
    });
    work("test", t("v24Testing", "Testing…"), async () => {
      await save();
      const r = await postJson("/api/v48/itglue/test", {});
      return `✓ ${t("v28DnsConnected", "Connected")} (${(r.organizations || []).map((o) => o.name || o.id).slice(0, 3).join(", ")})`;
    });
    const sync = async (dryRun) => {
      await save();
      const r = await postJson("/api/v48/itglue/sync", { dryRun });
      return dryRun ? t("v48ItgPreview", "Devices to send: {n}", { n: r.deviceCount })
        : `${r.ok ? "✓" : "⚠"} ${t("v48ItgSent", "Devices sent: {done} of {n}", { done: r.syncedCount, n: r.deviceCount })}${r.errors?.length ? ` · ${r.errors[0]}` : ""}`;
    };
    work("dry", t("v24Loading", "Loading…"), () => sync(true));
    work("sync", t("v24Loading", "Loading…"), () => sync(false));
  }

  keepCard(mountItGlueCard);
})();

/* Z9 Control Center — Hidden tabs: which tabs of the top bar this server hides (card in Settings → Customization), and which tabs
 * and device panels the RMM role of somebody who is signed in shows. */
(() => {
  "use strict";

  const { t, esc, ico, rmmHeaders, fetchJson, postJson, newSettingsCard, keepCard, drawCard, cardError, press } = window.LanMapCore;

  const TAB_MAP = [
    { id: "table",    el: "tab-table",    labelKey: "p17TabTable",    fb: "Table" },
    { id: "rack",     el: "tab-rack",     labelKey: "p17TabRack",     fb: "Rack" },
    { id: "ipam",     el: "tab-ipam",     labelKey: "p17TabIpam",     fb: "IPAM" },
    { id: "zigbee",   el: "tab-zigbee",   labelKey: "p17TabIot",      fb: "IoT" },
    { id: "services", el: "tab-services", labelKey: "p17TabServices", fb: "Services" },
    { id: "campus",   el: "tab-campus",   labelKey: "p17TabCampus",   fb: "Campus" },
    { id: "stats",    el: "tab-stats",    labelKey: "p17TabStats",    fb: "Stats" },
    { id: "audit",    el: "tab-audit",    labelKey: "p17TabAudit",    fb: "Audit" },
    { id: "rmm",      el: "tab-rmm",      labelKey: "p17TabRmm",      fb: "RMM" },
    { id: "tools",    el: "tab-tools",    labelKey: "p17TabTools",    fb: "Tools" },
  ];
  // The panels of a device that a role can leave out.
  const PANELS = {
    diagnostics: "[data-panel='diagnostics']", ansible: "[data-panel='ansible']", docker: "[data-panel='docker']", ups: "[data-panel='ups']",
    rmm_quick: "#v56-insp-rmm-box", device_edit: "#btn-del-node, #btn-rewire-from, [data-panel='device_edit']",
  };

  let hidden = null;  // the ids of the tabs that are hidden for everybody; null: not loaded yet
  let role = null;    // the RMM role of somebody whose sign-in groups give one

  // One style rule, because panels and buttons are drawn again all the time and other code shows and hides the same tabs by itself.
  function applyTabs() {
    const off = new Set(hidden || []);
    let panels = [];
    if (role && role.id !== "ugrp_admins") {
      if (Array.isArray(role.visible_tabs)) TAB_MAP.forEach((x) => { if (!role.visible_tabs.includes(x.id)) off.add(x.id); });
      if (role.onlyOne === false) off.delete("rmm");  // the role is switched there
      if (!role.permissions?.settings_access) off.add("settings");
      if (Array.isArray(role.sidebar_panels)) panels = Object.keys(PANELS).filter((p) => !role.sidebar_panels.includes(p)).map((p) => PANELS[p]);
    }
    let st = document.getElementById("z9-hidden-tabs");
    if (!st) { st = document.createElement("style"); st.id = "z9-hidden-tabs"; document.head.appendChild(st); }
    const sel = [...off].map((id) => `#tab-${id}, .v42-dep-link[data-tab="${id}"]`).concat(panels);
    st.textContent = sel.length ? `${sel.join(", ")} { display: none !important; }` : "";
    if (off.has("settings") && document.getElementById("settings-view")?.classList.contains("hidden") === false) document.getElementById("tab-map")?.click();
  }

  async function loadRole() {
    try {
      const mine = await fetchJson("/api/v56/rmm-agent/my-roles", { headers: rmmHeaders() });
      const groups = mine.restricted ? (await fetchJson("/api/v56/rmm-agent/user-groups", { headers: rmmHeaders() })).groups || [] : [];
      const own = groups.find((g) => g.id === mine.active);
      role = own ? { ...own, onlyOne: (mine.allowed || []).length < 2 } : null;
      applyTabs();
    } catch (_) {}  // no RMM or no sign-in: nothing is hidden by a role
  }

  async function mountVisibilityCard(fresh) {
    let fault = null;
    try { hidden = (await fetchJson("/api/v57/ui-visibility")).hidden_tabs || []; } catch (e) { fault = e; }
    applyTabs();
    const card = newSettingsCard("p17-ui-visibility-card", "customization");
    if (!card) return;
    const title = `${ico("layers", 15)} ${esc(t("p17UiVisTitle", "Top-Bar & Sidebar Feature Visibility"))}`;
    if (fault) { if (!hidden) cardError(card, title, fault, mountVisibilityCard); return; }
    const box = (attrs, text) => `<label class="badge" style="cursor:pointer"><input type="checkbox" ${attrs}> ${esc(text)}</label>`;
    drawCard(card, `
      <div class="settings-card-head">
        <h2>${title}</h2>
        <span class="badge ok">${esc(t("p17UiVisBadge", "Map & Settings Locked ON"))}</span>
      </div>
      <p class="hint" style="margin:0 0 10px">${esc(t("p17UiVisDesc", "Hide unused tabs from the top navigation bar and sidebar. Map and Settings always stay accessible in single-user mode."))}</p>
      <div id="p17-vis-checks" style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        ${box("checked disabled", t("p17MapLocked", "Map (locked)"))}
        ${box("checked disabled", t("p17SettingsLocked", "Settings (locked)"))}
        ${box(`id="p17-vis-msp" ${window.LanMapMspDashboard?.tabShown() ? "checked" : ""}`, t("v61TabMsp", "MSP"))}
        ${TAB_MAP.map((it) => box(`id="p17-vis-${it.id}" data-vis-tab="${it.id}" ${hidden.includes(it.id) ? "" : "checked"}`, t(it.labelKey, it.fb))).join("")}
      </div>
      <button type="button" class="btn primary sm" id="p17-vis-save">${esc(t("p17SaveVis", "Save Visibility"))}</button>
      <span id="p17-vis-msg" class="hint" role="status" style="margin-left:8px"></span>`, fresh);
    press(card.querySelector("#p17-vis-save"), async () => {
      await postJson("/api/v57/ui-visibility", { hidden_tabs: [...card.querySelectorAll("[data-vis-tab]")].filter((cb) => !cb.checked).map((cb) => cb.dataset.visTab) });
      window.LanMapMspDashboard?.showTab(card.querySelector("#p17-vis-msp").checked);
      await mountVisibilityCard(true);
      document.getElementById("p17-vis-msg").textContent = t("saved", "Saved!");
    });
  }

  keepCard(mountVisibilityCard);
  keepCard(loadRole);
})();

/* Z9 Control Center — Report library & schedules: opens any report now, or e-mails a set of them on a schedule. Part of the card
 * "Automated Reports & Email" in Settings. */
(() => {
  "use strict";

  const { t, esc, trMsg, rmmHeaders, fetchJson, postJson, errorFrom, saveFile, openWindow, keepCard, drawCard, press, askDelete } = window.LanMapCore;

  // A schedule's UTC run hour as a clock time in the user's own zone (Settings > My preferences), e.g. "09:00".
  function utcHourLocal(h) {
    const n = new Date();
    const d = new Date(Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate(), Number(h) || 0, 0, 0));
    return window.LanMapI18n?.formatTime ? window.LanMapI18n.formatTime(d, { second: undefined }) : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }
  const reportGroups = () => [
        [t("v69RptGrpNetwork", "Network (whole network)"), [
          ["network_executive", t("v69RptNetExec", "Network Executive Summary (PDF)")],
          ["network_full", t("v69RptNetFull", "Full Network Report (PDF)")],
          ["network_inventory", t("v69RptNetInv", "Device Inventory (PDF)")],
          ["network_changes", t("v69RptNetChg", "Changes & Drift (PDF)")],
          ["exec_report", t("v69RptExecHtml", "Executive Network Health Report (HTML)")],
          ["assets_csv", t("v43RepAssetsCsv", "Asset Register (CSV)")],
          ["compliance_pack", t("v44CompPackBtn", "Compliance & MSP Audit Pack (ZIP)")],
        ]],
        [t("v69RptGrpRmm", "RMM endpoints (per customer)"), [
          ["patch_summary", t("p17RptPatch", "Patch Summary (Missing / Needed / Critical)")],
          ["disk_smart_health", t("p17RptDisk", "Disk Space, S.M.A.R.T. & Hardware Health")],
          ["security_encryption", t("p17RptSec", "Security & Encryption Posture")],
          ["software_eol", t("p17RptSw", "Software Inventory & OS EOL")],
          ["customer_exec_summary", t("p17RptExec", "Per-Customer Monthly MSP Executive Summary")],
          ["rmm_audit_activity", t("p17RptAudit", "RMM Audit & Remote Access Activity")],
          ["terminal_usage", t("v68RptTerminal", "Web Terminal Usage (last 30 days, with AI summaries)")],
        ]],
        [t("v69RptGrpOpen", "Open in the browser only (not for e-mail)"), [
          ["health_report", t("healthReportBtn", "Health Report")],
          ["binder", t("v43RepBinder", "Runbook Binder (PDF)")],
        ]],
  ];
  const openOnly = (rt) => rt === "health_report" || rt === "binder";
  const isNet = (rt) => rt.startsWith("network_") || ["exec_report", "assets_csv", "compliance_pack"].includes(rt);
  const NET_FILES = {
    network_executive: "/api/reports/download?format=pdf&mode=executive", network_full: "/api/reports/download?format=pdf&mode=full",
    network_inventory: "/api/reports/download?format=pdf&mode=inventory", network_changes: "/api/reports/download?format=pdf&mode=changes",
    exec_report: "/api/v40/exec-report", assets_csv: "/api/v40/assets.csv", compliance_pack: "/api/v44/compliance-pack",
  };

  let customers = [];

  function mountReportLibrary(fresh) {
    const repCard = document.getElementById("settings-reports-card");
    if (!repCard) return;
    let box = document.getElementById("p17-reports-center");
    if (!box) {
      box = document.createElement("div");
      box.id = "p17-reports-center";
      box.style.cssText = "margin-top:12px;padding-top:10px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:8px";
      repCard.insertBefore(box, repCard.querySelector("#set-reports-msg"));
    }
    const groups = reportGroups();
    const labelOf = Object.fromEntries(groups.flatMap(([, items]) => items));
    const customerSelect = (id) => `<select id="${id}" class="btn sm" aria-label="${esc(t("v75Customer", "Customer"))}"><option value="">${esc(t("v56MspAllCusts", "All Customers"))}</option>${customers.map((c) => `<option value="${esc(c.id)}">${esc(c.name || c.id)}</option>`).join("")}</select>`;
    drawCard(box, `
        <div style="font-size:12.5px;font-weight:700">${esc(t("v69RptLibTitle", "Report library & schedules"))}</div>
        <p class="hint" style="margin:0;font-size:11.5px">${esc(t("v69RptLibHint", "Open any report now, or e-mail a set of reports on a schedule using the mail settings above. RMM reports can be limited to one customer; network reports always cover the whole network."))}</p>
        <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
          <select id="p17-rpt-type" class="btn sm" style="max-width:100%">
            ${groups.map(([g, items]) => `<optgroup label="${esc(g)}">${items.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("")}</optgroup>`).join("")}
          </select>
        ${customerSelect("p17-rpt-cust")}
          <button type="button" class="btn primary sm" id="p17-rpt-run-html">${esc(t("p17RptOpenHtml", "Preview / Print PDF"))}</button>
          <button type="button" class="btn sm" id="p17-rpt-run-csv">${esc(t("p17RptCsv", "Export CSV"))}</button>
        </div>
        <div id="p17-rpt-msg" class="hint" style="margin:0;font-size:11.5px"></div>
        <details id="p17-rpt-new" ${fresh !== true && box.querySelector("#p17-rpt-new")?.open ? "open" : ""}>
          <summary style="cursor:pointer;font-size:12px">${esc(t("v69RptNewSched", "New e-mail schedule"))}</summary>
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px">
            <input id="p17-rpt-name" placeholder="${esc(t("p17RptSchedName", "Schedule name (e.g. Weekly Patch Digest)"))}">
            <div id="p17-rpt-types" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:2px 10px;font-size:11.5px">
              ${groups.filter(([, items]) => !openOnly(items[0][0])).map(([g, items]) => `<div style="grid-column:1/-1;font-weight:600;margin-top:4px">${esc(g)}</div>` + items.map(([v, l]) => `<label class="check-row" style="margin:0"><input type="checkbox" id="p17-rpt-t-${v}" value="${v}"> ${esc(l)}</label>`).join("")).join("")}
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
              <select id="p17-rpt-freq" class="btn sm">
                <option value="daily">${esc(t("v69FreqDaily", "Every day"))}</option>
                <option value="weekly" selected>${esc(t("v69FreqWeekly", "Every week (from Monday)"))}</option>
                <option value="monthly">${esc(t("v69FreqMonthly", "Every month (from the 1st)"))}</option>
              </select>
              <label class="hint" style="margin:0" for="p17-rpt-hour">${esc(t("v69RunHour", "at (UTC hour)"))}</label>
              <input id="p17-rpt-hour" type="number" min="0" max="23" value="7" style="width:66px">
              <span class="hint" id="p17-rpt-hour-local" style="margin:0"></span>
              ${customerSelect("p17-rpt-scust")}
            </div>
            <input id="p17-rpt-to" placeholder="${esc(t("v69RptTo", "Recipients (optional, comma-separated; default: the recipients above)"))}">
            <button type="button" class="btn sm primary" id="p17-rpt-save-sched" style="align-self:flex-start">${esc(t("p17RptAddSched", "Add Schedule"))}</button>
          </div>
        </details>
        <div id="p17-rpt-sched-list" class="hint" style="margin:0"></div>`, fresh);

    const $ = (id) => box.querySelector(`#p17-rpt-${id}`);
    const say = (text, bad) => { $("msg").textContent = text ? (bad ? "❌ " : "") + text : ""; };
    const work = (el, fn) => press(el, async (ev) => { say(""); try { await fn(ev); } catch (e) { say(trMsg(e.message), true); } });

    const fitType = () => {
      const rt = $("type").value;
      $("cust").disabled = isNet(rt) || openOnly(rt);
      $("run-csv").disabled = (isNet(rt) && rt !== "assets_csv") || openOnly(rt);
    };
    $("type").addEventListener("change", fitType);
    fitType();
    const showLocalHour = () => { $("hour-local").textContent = `= ${utcHourLocal($("hour").value)} ${t("v74YourTime", "your time")}`; };
    $("hour").addEventListener("input", showLocalHour);
    showLocalHour();

    async function loadSchedules() {
      const el = $("sched-list");
      let rows;
      try { rows = (await fetchJson("/api/v57/reports/schedules", { headers: rmmHeaders() })).schedules || []; } catch (e) {
        el.textContent = `⚠️ ${trMsg(e.message)}`;
        return;
      }
        const freqLbl = { daily: t("v69FreqDaily", "Every day"), weekly: t("v69FreqWeekly", "Every week (from Monday)"), monthly: t("v69FreqMonthly", "Every month (from the 1st)") };
      const customerName = (id) => customers.find((c) => c.id === id)?.name || id;
      el.innerHTML = rows.map((s) => `<div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;padding:6px 0;border-bottom:1px solid var(--border);font-size:11.5px">
              <span style="min-width:0"><b>${esc(s.name)}</b> · ${esc(freqLbl[s.frequency] || s.frequency)}, ${esc(String(s.run_hour))}:00 UTC (${esc(utcHourLocal(s.run_hour))} ${esc(t("v74YourTime", "your time"))})${s.customer_id ? ` · ${esc(customerName(s.customer_id))}` : ""}${(s.recipients || []).length ? ` · ${esc(s.recipients.join(", "))}` : ""}
                <br><span style="opacity:.8">${esc((s.report_types || []).map((x) => labelOf[x] || x).join(", "))}</span>
                ${s.last_run ? `<br><span class="v24-pill ${s.last_status === "sent" ? "ok" : "err"}" style="font-size:10px">${esc(s.last_status === "sent" ? t("v69LastSent", "Last sent") : t("v69LastFailed", "Last attempt failed"))} ${esc((window.LanMapI18n?.formatTs?.(s.last_run) ?? String(s.last_run).replace("T", " ").slice(0, 16)))}</span>${s.last_error ? ` <span style="opacity:.8">${esc(s.last_error)}</span>` : ""}` : ""}
              </span>
              <span style="display:flex;gap:4px;flex-shrink:0">
                <button type="button" class="btn xs" data-run-sched="${esc(s.id)}">${esc(t("v69SendNow", "Send now"))}</button>
                <button type="button" class="btn xs" data-del-sched="${esc(s.id)}" title="${esc(t("v56RmmDelete", "Delete"))}" aria-label="${esc(t("v56RmmDelete", "Delete"))}">✕</button>
              </span></div>`).join("") || esc(t("p17NoScheds", "No report schedules configured yet."));
      el.querySelectorAll("[data-del-sched]").forEach((b) => work(b, async () => {
        if (!(await askDelete(rows.find((s) => s.id === b.dataset.delSched)?.name || ""))) return;
        await postJson("/api/v57/reports/schedules/delete", { id: b.dataset.delSched });
        await loadSchedules();
      }));
      el.querySelectorAll("[data-run-sched]").forEach((b) => work(b, async () => {
        say(t("v69Sending", "Sending…"));
        try {
          await postJson("/api/v57/reports/schedules/run", { id: b.dataset.runSched });
          say(`✓ ${t("v69SentOk", "Sent.")}`);
        } finally { await loadSchedules(); }
      }));
    }
    loadSchedules();

    const openReport = async (format) => {
      const rt = $("type").value;
      if (rt === "health_report") { document.getElementById("btn-health-report")?.click(); return; }
      if (rt === "binder") { window.LanMapBinder.open(); return; }
      if (isNet(rt)) {
        const a = Object.assign(document.createElement("a"), { href: NET_FILES[rt], target: "_blank", rel: "noopener" });
        document.body.appendChild(a);
        a.click();  // a link of the page carries the sign-in along
        a.remove();
        return;
      }
      const w = format === "html" ? openWindow() : null;
      if (format === "html" && !w) return;
      try {
        const r = await fetch("/api/v57/reports/generate", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ report_type: rt, format, customer_id: $("cust").value }) });
        if (!r.ok) throw errorFrom(await r.json().catch(() => ({})), r.status);
        if (!w) { saveFile(`z9-${rt}.csv`, await r.blob()); return; }
        w.document.write(await r.text());
        w.document.close();
      } catch (e) {
        w?.close();
        throw e;
      }
    };
    work($("run-html"), () => openReport("html"));
    work($("run-csv"), () => openReport("csv"));
    work($("save-sched"), async () => {
      const types = [...box.querySelectorAll("#p17-rpt-types input:checked")].map((c) => c.value);
      if (!types.length) throw new Error(t("v69PickReport", "Pick at least one report."));
      await postJson("/api/v57/reports/schedules/save", {
        name: $("name").value.trim() || t("v69DefSchedName", "Scheduled reports"), report_types: types, frequency: $("freq").value,
        run_hour: Number($("hour").value || 7), customer_id: $("scust").value, recipients: $("to").value, enabled: true,
      });
      mountReportLibrary(true);
      document.getElementById("p17-rpt-msg").textContent = `✓ ${t("v69SchedSaved", "Schedule saved. The first e-mail goes out in the next period; use Send now to try it.")}`;
    });
  }

  keepCard(async () => {
    try { customers = (await fetchJson("/api/v56/rmm-agent/customers", { headers: rmmHeaders() })).customers || []; } catch (_) {}  // without the right to see them: all customers
    mountReportLibrary();
  });
})();

/* Z9 Control Center — The settings card for a standby server: where agents go when this server does not answer, and the copy of the
 * map, endpoints and tickets that the standby server gets. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, authHeaders, fetchJson, postJson, stepUpHeaders, saveFile, newSettingsCard, keepCard, drawCard, cardError, press } = window.LanMapCore;
  const when = (ts) => window.LanMapI18n?.formatTs?.(ts) ?? ts;
  const cardTitle = () => t("p17HaTitle", "Active-Passive HA Failover");

  async function mountStandbyCard(fresh) {
    const card = newSettingsCard("p17-ha-card", "backups");
    if (!card) return;
    let ha, sync;
    try {
      const got = await Promise.all(["/api/v57/ha/config", "/api/v63/ha/sync-config"].map((url) => fetchJson(url, { headers: authHeaders() })));
      ha = got[0].ha || {};
      sync = got[1];
      card.dataset.loaded = "1";
    } catch (e) {
      if (!card.dataset.loaded) cardError(card, `${ico("refresh", 15)} ${esc(cardTitle())}`, e, mountStandbyCard);
      return;
    }
    const lastCopy = [sync.last_pushed_at && `↑ ${when(sync.last_pushed_at)}`, sync.last_received_at && `↓ ${when(sync.last_received_at)}`, sync.last_error && `⚠ ${trMsg(sync.last_error)}`].filter(Boolean).join(" · ");
    drawCard(card, `
        <div class="settings-card-head">
          <h2>${ico("refresh", 15)} ${esc(cardTitle())}</h2>
          <span class="badge">${esc(t("p17HaBadge", "Agent Failover"))}</span>
        </div>
        <p class="hint" style="margin:0 0 8px">${esc(t("p17HaDesc", "Enter the main server and its standby servers. Agents that you install after saving move to a standby server by themselves when the main one does not answer; agents installed earlier need a new install."))}</p>
        <div class="hint" style="margin:0 0 10px;padding:8px 10px;border-radius:8px;border:1px solid var(--border);background:var(--panel2);font-size:11.5px;line-height:1.45">
          <strong>${esc(t("p17HaSyncNoteTitle", "Real-Time Data Sync Note:"))}</strong> ${esc(t("p17HaSyncNoteBody", "The first part of this card only tells the agents which server to try next. The map, the endpoints and the tickets reach the standby server as a copy: sent automatically, or downloaded here and loaded there. Settings and users are not in it. The copy holds the keys that sign commands to the endpoints, so keep it safe."))}
        </div>
        <div style="display:grid;gap:6px;margin-bottom:8px">
          <input id="p17-ha-primary" value="${esc(ha.primary_url || "")}" placeholder="${esc(t("haPrimaryPh", "Primary server"))}: https://noc-primary.example.com">
          <input id="p17-ha-standby" value="${esc((ha.standby_urls || []).join(", "))}" placeholder="${esc(t("haStandbyPh", "Standby servers, separated by commas"))}: https://noc-dr.example.com">
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <button type="button" class="btn primary sm" id="p17-ha-save">${esc(t("save", "Save"))}</button>
          <button type="button" class="btn sm" id="p17-ha-probe">${esc(t("p17HaProbe", "Probe HA Peers"))}</button>
          <button type="button" class="btn sm" id="p17-ha-copy">${esc(t("p17HaExportSnap", "Download a copy"))}</button>
          <button type="button" class="btn sm" id="p17-ha-load">${esc(t("haLoad", "Load a copy"))}</button>
          <input type="file" id="p17-ha-file" accept=".json,application/json" hidden>
          <span id="p17-ha-status" class="hint" role="status"></span>
        </div>
        <div style="margin-top:10px;padding-top:10px;border-top:1px solid var(--border);display:grid;gap:6px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <label style="display:inline-flex;align-items:center;gap:6px;font-size:12px"><input type="checkbox" id="p17-ha-sched-en" ${sync.enabled ? "checked" : ""}> ${esc(t("haSyncOn", "Send a copy to the standby server automatically"))}</label>
            <span id="p17-ha-sync-age" class="hint" style="font-size:11.5px">${esc(lastCopy)}</span>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr 90px;gap:6px">
            <input id="p17-ha-sync-peer" value="${esc(sync.peer_url || "")}" placeholder="https://standby.example.com">
            <input id="p17-ha-sync-secret" type="password" autocomplete="new-password" value="${sync.shared_secret_set ? "__KEEP__" : ""}" placeholder="${esc(t("haSyncSecret", "Shared secret, the same on both servers, at least 12 characters"))}">
            <input id="p17-ha-sync-int" type="number" min="1" max="1440" value="${esc(sync.interval_min || 15)}" title="${esc(t("v48ItgInterval", "Sync Interval (min)"))}" aria-label="${esc(t("v48ItgInterval", "Sync Interval (min)"))}">
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <button type="button" class="btn sm" id="p17-ha-sync-save">${esc(t("save", "Save"))}</button>
            <button type="button" class="btn sm primary" id="p17-ha-sync-now">${esc(t("v69SendNow", "Send now"))}</button>
          </div>
        </div>`, fresh);

    const $ = (id) => card.querySelector(`#p17-ha-${id}`);
    const status = (text) => { const el = document.getElementById("p17-ha-status"); if (el) el.textContent = text; };
    const work = (id, fn) => press($(id), async () => { status(""); try { await fn(); } catch (e) { status(`❌ ${trMsg(e.message)}`); } });
    // Both halves of the card have a Save of their own: what is typed in the other half stays.
    const saved = async (...ids) => {
      ids.forEach((id) => { const el = $(id); if (el.type === "checkbox") el.defaultChecked = el.checked; else el.defaultValue = el.value; });
      await mountStandbyCard();
      status(t("saved", "Saved!"));
    };

    work("save", async () => {
      await postJson("/api/v57/ha/config", { enabled: true, primary_url: $("primary").value.trim(), standby_urls: $("standby").value.trim() });
      await saved("primary", "standby");
    });
    work("probe", async () => {
      status(t("v24Testing", "Testing…"));
      const peers = Object.entries((await postJson("/api/v57/ha/probe", {})).peers || {});
      status(peers.map(([url, p]) => `${url}: ${p.online ? `${t("v56OnlineLbl", "Online")} (${p.latency_ms} ms)` : t("v56OfflineLbl", "Offline")}`).join(" | ") || t("v74DcMdmNone", "None"));
    });
    work("sync-save", async () => {
      const headers = await stepUpHeaders(cardTitle());
      if (!headers) return;
      await postJson("/api/v63/ha/sync-config", { enabled: $("sched-en").checked, peer_url: $("sync-peer").value.trim(), shared_secret: $("sync-secret").value.trim(), interval_min: Number($("sync-int").value || 15) }, headers);
      await saved("sched-en", "sync-peer", "sync-secret", "sync-int");
    });
    work("sync-now", async () => {
      const headers = await stepUpHeaders(cardTitle());
      if (!headers) return;
      status(t("v69Sending", "Sending…"));
      let done = `✓ ${t("v69SentOk", "Sent.")}`;
      try { await postJson("/api/v63/ha/push-now", {}, headers); } catch (e) { done = `❌ ${trMsg(e.message)}`; }
      await mountStandbyCard();
      status(done);
    });
    // The copy holds everything, also the keys that sign commands: an administrator confirms both ways (lannoc_ha_snapshot.py).
    work("copy", async () => {
      const headers = await stepUpHeaders(t("p17HaExportSnap", "Download a copy"));
      if (!headers) return;
      const copy = await fetchJson("/api/v63/ha/sync-snapshot", { headers });
      saveFile(`z9-standby-copy-${copy.generated_at.slice(0, 10)}.json`, new Blob([JSON.stringify(copy)], { type: "application/json" }));
    });
    $("load").addEventListener("click", () => $("file").click());
    $("file").addEventListener("change", async (ev) => {
      const file = ev.target.files?.[0];
      if (!file) return;
      const label = t("haLoad", "Load a copy");
      try {
        let copy = null;
        try { copy = JSON.parse(await file.text()); } catch (_) {}
        ev.target.value = "";
        if (!copy?.files) throw new Error(t("v63ErrHaFile", "This is no copy from a Z9 server."));
        if (!(await window.LanMapUI.confirm(t("haLoadQ", "Replace the map, endpoints, tickets and golden templates of this server with the copy from {date}?", { date: when(copy.generated_at) }), { title: label, confirmText: label, cancelText: t("v64CmdCancel", "Cancel"), danger: true }))) return;
        const headers = await stepUpHeaders(label);
        if (!headers) return;
        await postJson("/api/v63/ha/sync-snapshot", copy, headers);
        window.location.reload();
      } catch (e) { status(`❌ ${trMsg(e.message)}`); }
    });
  }

  keepCard(mountStandbyCard);
})();

/* Z9 Control Center — The settings card for Checkmk: the connection, and its open problems with acknowledge and downtime. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, rmmHeaders, postJson, errorText, newSettingsCard, keepCard, drawCard, loadOrSay, press, moreRows } = window.LanMapCore;

  async function mountCheckmkCard(fresh) {
    const card = newSettingsCard("p19-checkmk-card", "telemetry");
    if (!card) return;
    const title = `${ico("activity", 15)} ${esc(t("p19CmkTitle", "Checkmk REST API v1"))}`;
    const res = await loadOrSay(card, title, "/api/v59/checkmk/status", mountCheckmkCard, rmmHeaders());
    if (!res) return;
    const c = res.config || {};
    const names = { DOWN: t("offlineWord", "Offline"), UNREACH: t("offlineWord", "Offline"), CRIT: t("v28SevCrit", "Critical"), WARN: t("v28SevWarn", "Warning"), UNKNOWN: t("v69StUnknown", "Unknown") };
    const live = res.enabled && res.ok;
    const rows = live ? (res.problems || []).slice(0, 12) : [];
    const problems = !live ? esc(res.ok ? "" : errorText(res)) : rows.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border)">
            <span style="min-width:0;overflow-wrap:anywhere;${p.acknowledged || p.in_downtime ? "opacity:.6" : ""}"><b style="color:${["DOWN", "CRIT"].includes(p.state_label) ? "#ef4444" : "#f59e0b"}">${esc(names[p.state_label] || p.state_label)}</b> ${esc(p.host_name)}${p.service ? ` / ${esc(p.service)}` : ""}</span>
            <span style="display:flex;gap:4px;flex-shrink:0" data-cmk-host="${esc(p.host_name)}" data-cmk-svc="${esc(p.service)}">
              ${p.acknowledged ? "" : `<button type="button" class="btn xs" data-cmk-do="acknowledge">${esc(t("p19CmkAck", "Ack"))}</button>`}
              ${p.in_downtime ? "" : `<button type="button" class="btn xs" data-cmk-do="downtime">${esc(t("p19CmkDowntime", "1h Downtime"))}</button>`}
            </span>
          </div>`).join("") || esc(t("p19CmkNoProbs", "No active Checkmk problems."));
    drawCard(card, `
      <div class="settings-card-head">
        <h2>${title}</h2>
        <span class="badge" id="p19-cmk-badge">${esc(live ? t("cmkCounts", "Hosts: {hosts} ({down} down) · critical: {crit} · warning: {warn}", res.counts || {}) : t("p19CmkBadge", "Monitoring"))}</span>
      </div>
        <p class="hint" style="margin:0 0 8px">${esc(t("p19CmkDesc", "Connect to Checkmk Raw / Enterprise / Cloud using an Automation User to sync hosts, live OK/WARN/CRIT service states, acknowledge problems, and schedule downtimes."))}</p>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px">
          <input id="p19-cmk-url" value="${esc(c.url || "")}" placeholder="https://cmk.example.com">
          <input id="p19-cmk-site" value="${esc(c.site || "")}" placeholder="${esc(t("p19CmkSitePh", "Site name (e.g. prod)"))}">
          <input id="p19-cmk-user" value="${esc(c.username || "")}" placeholder="${esc(t("p19CmkUserPh", "Automation user (e.g. automation)"))}">
          <input id="p19-cmk-sec" type="password" autocomplete="new-password" placeholder="${esc(t("p19CmkSecPh", "Automation secret"))}">
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
          <label class="badge" style="cursor:pointer"><input type="checkbox" id="p19-cmk-en" ${c.enabled ? "checked" : ""}> ${esc(t("v48Enabled", "Enabled"))}</label>
          <label class="badge" style="cursor:pointer"><input type="checkbox" id="p19-cmk-insec" ${c.insecure ? "checked" : ""}> ${esc(t("p19CmkSkipTls", "Skip TLS verify"))}</label>
          <button type="button" class="btn primary sm" id="p19-cmk-save">${esc(t("v24SaveBtn", "Save"))}</button>
          <button type="button" class="btn sm" id="p19-cmk-test">${esc(t("v48TestConn", "Test Connection"))}</button>
          <span id="p19-cmk-msg" class="hint" role="status"></span>
        </div>
        <div id="p19-cmk-problems" class="hint">${problems}${live ? moreRows(res.problem_total || 0, rows.length) : ""}</div>`, fresh);

    const el = (id) => card.querySelector(`#p19-cmk-${id}`);
    const say = (text) => { const line = document.getElementById("p19-cmk-msg"); if (line) line.textContent = text; };
    const work = (id, fn) => press(el(id), async () => {
      say(t("v24Loading", "Loading…"));
      try { say(await fn()); } catch (e) { say(`❌ ${trMsg(e.message)}`); }
    });
    const form = () => ({ enabled: el("en").checked, url: el("url").value.trim(), site: el("site").value.trim(), username: el("user").value.trim(), secret: el("sec").value.trim(), insecure: el("insec").checked });
    work("save", async () => {
      await postJson("/api/v59/checkmk/config", form());
      await mountCheckmkCard(true);
      return t("v24SavedOk", "✓ Saved.");
    });
    work("test", async () => {
      const done = await postJson("/api/v59/checkmk/test", form());
      return t("cmkTestOk", "Connected to Checkmk {version}. Hosts: {n}", { version: done.version, n: done.host_count });
    });
    card.querySelectorAll("[data-cmk-do]").forEach((b) => press(b, async () => {
      const at = b.parentElement.dataset;
      await postJson(`/api/v59/checkmk/${b.dataset.cmkDo}`, { host_name: at.cmkHost, service: at.cmkSvc, duration_min: 60 });
      setTimeout(mountCheckmkCard, 1500);  // Checkmk needs a moment before its lists show it
    }));
  }

  keepCard(mountCheckmkCard);
})();

/* Z9 Control Center — The settings card for the fresh confirmation before risky actions: which methods count, which actions ask, and
 * the registered passkeys. */
(() => {
  "use strict";

  const { t, esc, ico, toast, authHeaders, fetchJson, postConfirmed, newSettingsCard, keepCard, drawCard, loadOrSay, press, askDelete } = window.LanMapCore;
  const cardTitle = () => t("v60StepUpTitle", "RMM Destructive-Task Step-Up Confirmation & Passkeys / SSO");
  const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const unb64u = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), (c) => c.charCodeAt(0));

  // Creates a key in the browser or on the YubiKey. null: the user cancelled or ran out of time.
  async function createPasskey(label, passkeys) {
    const ch = await fetchJson("/api/v60/stepup/challenge", { headers: authHeaders() });
    const existing = passkeys.filter((pk) => pk.public_key && pk.rp_id === window.location.hostname);
    try {
      return await navigator.credentials.create({
            publicKey: {
              challenge: unb64u(ch.challenge),
              rp: { name: "Z9 Control Center", id: window.location.hostname },
              user: { id: crypto.getRandomValues(new Uint8Array(16)), name: "admin", displayName: label },
              // ES256 (YubiKeys, most passkeys), EdDSA, RS256 (Windows Hello)
              pubKeyCredParams: [{ alg: -7, type: "public-key" }, { alg: -8, type: "public-key" }, { alg: -257, type: "public-key" }],
              excludeCredentials: existing.map((pk) => ({ type: "public-key", id: unb64u(pk.credential_id) })),
              authenticatorSelection: { userVerification: "preferred", residentKey: "discouraged" },
              attestation: "none",
              timeout: 120000,
            },
      });
    } catch (e) {
      if (e.name === "NotAllowedError") return null;
      throw e;
    }
  }

  async function mountStepUpCard(fresh) {
    const card = newSettingsCard("settings-v60-stepup-card", "security");
    if (!card) return;
    const title = `${ico("key", 15)} ${esc(cardTitle())}`;
    const d = await loadOrSay(card, title, "/api/v60/stepup/policy", mountStepUpCard);
    if (!d) return;
    const p = d.policy || {}, acts = p.actions || {}, passkeys = p.passkeys || [];
    const actRow = (k, key, english) => `<label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-act-${k}" class="v60-su-act" data-act="${k}" ${acts[k] !== false ? "checked" : ""} /> ${esc(t(key, english))}</label>`;
    drawCard(card, `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${title}</h2>
          <span class="badge ok">${passkeys.length} ${esc(t("v60SuPasskeysBadge", "Passkey(s)"))}</span>
        </div>
        <p class="hint" style="margin:0">${esc(t("v60StepUpDesc", "Destructive and risky RMM actions ask you to confirm again: with the Admin PIN, an SSO sign-in or a registered passkey, whichever is set up."))}</p>
        <div style="display:flex;gap:12px;flex-wrap:wrap;font-size:12px">
          <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-pin" ${p.allow_pin !== false ? "checked" : ""} /> ${esc(t("v60SuAdminPin", "Admin PIN"))}</label>
          <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-sso" ${p.allow_sso !== false ? "checked" : ""} /> ${esc(t("v60SuSsoMethod", "Single Sign-On (SSO)"))}</label>
          <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-pk" ${p.allow_passkey !== false ? "checked" : ""} /> ${esc(t("v60SuPasskeyWebAuthn", "Hardware Passkey / YubiKey (WebAuthn)"))}</label>
        </div>
        <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;font-size:12px">
          <div style="font-weight:600;margin-bottom:5px">${esc(t("v60SuActionsLbl", "Actions that require confirmation"))}</div>
          <div style="display:flex;gap:10px;flex-wrap:wrap">
            ${actRow("rmm_commands", "v60SuActRmm", "Remote scripts, schedules & software policies")}
            ${actRow("secrets_and_laps", "v60SuActSecrets", "LAPS passwords, runbook secrets & Private CA")}
            ${actRow("dns_and_certs", "v60SuActDns", "DNS pushes & live ACME certificates")}
            ${actRow("switch_and_power", "v60SuActSwitch", "Switch port changes & power-cycle")}
            ${actRow("backups_and_restore", "v60SuActBackups", "Offsite backup restore")}
          </div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn primary xs" id="v60-su-save">${esc(t("v82SaveBtn", "Save"))}</button>
          <input id="v60-pk-lbl" type="text" placeholder="${esc(t("v60SuPkLabelPh", "Passkey label (e.g. YubiKey 5C)"))}" style="width:185px" />
          <button type="button" class="btn xs" id="v60-pk-reg">${ico("key", 12)} ${esc(t("v60SuPkRegBtn", "Register Passkey / YubiKey"))}</button>
        </div>
        ${passkeys.length ? `<div style="display:flex;gap:6px;flex-wrap:wrap">${passkeys.map((pk) => `<span class="badge">${esc(pk.label)}${pk.public_key ? ` <span class="hint" style="font-size:10.5px">${esc(pk.rp_id || "")}</span>` : ` <span style="color:var(--danger,#ef4444);font-size:10.5px">(${esc(t("v87PkNeedsReReg", "remove and register again"))})</span>`} <button type="button" class="btn xs" data-pk-del="${esc(pk.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}" style="padding:0 4px;margin-left:4px">✕</button></span>`).join("")}</div>` : ""}
        <div class="hint" style="margin:2px 0 0;font-size:11px">${esc(t("v87PkHint", "A registered passkey or YubiKey can confirm Step-Up instead of the Admin PIN: touch the key when asked. It works on the address it was registered on, over HTTPS (or on localhost)."))}</div>
    `, fresh);
    press(card.querySelector("#v60-su-save"), async () => {
      const on = (sel) => card.querySelector(sel).checked;
      const actions = Object.fromEntries([...card.querySelectorAll(".v60-su-act")].map((cb) => [cb.dataset.act, cb.checked]));
      if (!(await postConfirmed("/api/v60/stepup/policy", { allow_pin: on("#v60-su-pin"), allow_sso: on("#v60-su-sso"), allow_passkey: on("#v60-su-pk"), actions }, cardTitle()))) return;
      toast(t("v87SuPolicySaved", "Step-Up confirmation policy saved"), "ok");
      await mountStepUpCard(true);
    });
    press(card.querySelector("#v60-pk-reg"), async () => {
      const label = card.querySelector("#v60-pk-lbl").value.trim() || t("v60SuPasskeyWebAuthn", "Hardware Passkey / YubiKey (WebAuthn)");
      const action = t("v60SuPkRegBtn", "Register Passkey / YubiKey");
      if (!(window.PublicKeyCredential && navigator.credentials && window.isSecureContext)) throw new Error(t("v87PkErrInsecure", "Passkeys need HTTPS (or localhost). Open Z9 Control Center over HTTPS to register or use a YubiKey."));
      // Confirmed before the key is touched, so that a refusal doesn't leave a key on it that Z9 doesn't know.
      if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(action))) return;
      const cred = await createPasskey(label, passkeys);
      if (!cred) return;
      if (!(await postConfirmed("/api/v60/stepup/passkeys/register", { label, credential_id: b64u(cred.rawId), attestation_object: b64u(cred.response.attestationObject), client_data_json: b64u(cred.response.clientDataJSON) }, action))) return;
      toast(t("v87PkRegistered", "Passkey {label} registered", { label }), "ok");
      card.querySelector("#v60-pk-lbl").value = "";
      await mountStepUpCard();
    });
    card.querySelectorAll("[data-pk-del]").forEach((b) => press(b, async () => {
      const label = passkeys.find((k) => k.id === b.dataset.pkDel)?.label || "";
      if (await askDelete(label) && await postConfirmed("/api/v60/stepup/passkeys/delete", { id: b.dataset.pkDel }, label)) await mountStepUpCard();
    }));
  }

  keepCard(mountStepUpCard);
})();

/* Z9 Control Center — The settings card for device management: Microsoft Intune and Omnissa Workspace ONE, and the devices they report. */
(() => {
  "use strict";

  const { t, esc, ico, toast, serverText, rmmHeaders, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.LanMapCore;
  const NAMES = { intune: "Microsoft Intune", workspace_one: "Workspace ONE" };
  const when = (v) => (v && !Number.isNaN(Date.parse(v)) ? window.LanMapI18n?.formatDateTime?.(v) || v : "—");
  const COMPLIANCE = { compliant: ["v61StCompliant", "compliant", "ok"], noncompliant: ["v61StNoncompliant", "not compliant", "err"], unknown: ["unknown", "Unknown", ""] };

  async function mountMdmCard(fresh) {
    const card = newSettingsCard("settings-v60-mdm-card", "rmm");
    if (!card) return;
    const title = `${ico("monitor", 15)} ${esc(t("v60MdmTitle", "Microsoft Intune & Omnissa Workspace ONE UEM"))}`;
    const d = await loadOrSay(card, title, "/api/v60/mdm/devices", mountMdmCard, rmmHeaders());
    if (!d) return;
    const c = d.config || {};
    const how = (provider) => {
      const st = (d.state || {})[provider] || {};
      const err = st.error ? serverText(st.error.error_key, st.error.error, st.error.error_params) : "";
        return `<div class="hint" style="margin:0;font-size:11px">${esc(t("lastSyncLabel", "Last sync"))}: ${esc(when(st.synced_at))}${err ? `<div style="color:var(--danger,#ef4444)">${esc(err)}</div>` : ""}</div>`;
    };
    const state = (s) => (COMPLIANCE[s] ? [t(COMPLIANCE[s][0], COMPLIANCE[s][1]), COMPLIANCE[s][2]] : [s, ""]);
    drawCard(card, `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${title}</h2>
          <span class="badge">${d.count || 0}</span>
        </div>
        <p class="hint" style="margin:0">${esc(t("v60MdmDesc", "Opt-in MDM connectors syncing managed Windows, macOS, iOS, and Android devices, compliance state, serial numbers, and Wi-Fi MACs."))}</p>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px">
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:6px">
            <label style="font-weight:700;font-size:12px"><input type="checkbox" id="v60-in-en" ${c.intune_enabled ? "checked" : ""} /> Microsoft Intune (Graph API)</label>
            <input id="v60-in-tid" type="text" value="${esc(c.intune_tenant_id || "")}" placeholder="Entra Tenant ID" />
            <input id="v60-in-cid" type="text" value="${esc(c.intune_client_id || "")}" placeholder="App Client ID" />
            <input id="v60-in-sec" type="password" value="${c.intune_has_secret ? "__KEEP__" : ""}" placeholder="Client Secret" />
            <button type="button" class="btn xs" id="v60-in-sync" data-mdm-sync="intune">${esc(t("v48SyncNow", "Sync Now"))}</button>
            ${how("intune")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:6px">
            <label style="font-weight:700;font-size:12px"><input type="checkbox" id="v60-ws-en" ${c.ws1_enabled ? "checked" : ""} /> Omnissa Workspace ONE UEM</label>
            <input id="v60-ws-url" type="text" value="${esc(c.ws1_api_url || "")}" placeholder="https://asXXX.awmdm.com" />
            <input id="v60-ws-ten" type="text" value="${esc(c.ws1_tenant_code || "")}" placeholder="aw-tenant-code" />
            <input id="v60-ws-cid" type="text" value="${esc(c.ws1_client_id || "")}" placeholder="OAuth Client ID" />
            <input id="v60-ws-tokurl" type="text" value="${esc(c.ws1_token_url || "")}" placeholder="https://emea.uemauth.workspaceone.com/connect/token" />
            <input id="v60-ws-sec" type="password" value="${c.ws1_has_secret ? "__KEEP__" : ""}" placeholder="OAuth Token / Secret" />
            <button type="button" class="btn xs" id="v60-ws-sync" data-mdm-sync="workspace_one">${esc(t("v48SyncNow", "Sync Now"))}</button>
            ${how("workspace_one")}
          </div>
        </div>
        <p class="hint" style="margin:0;font-size:11px">${esc(t("v60MdmHint", "A connector that is on syncs every 6 hours. Workspace ONE: with an OAuth client, enter its ID, secret and the token address of your region. Without a client ID the secret is sent as a ready-made token, which expires."))}</p>
        <div><button type="button" class="btn primary xs" id="v60-mdm-save">${esc(t("v82SaveBtn", "Save"))}</button></div>
        ${(d.devices || []).length ? `<div style="max-height:260px;overflow:auto;font-size:11.5px">${d.devices.map((x) => { const [label, cls] = state(x.compliance); return `<div style="display:flex;justify-content:space-between;gap:8px;padding:4px 0;border-bottom:1px solid var(--border)"><span style="min-width:0;overflow-wrap:anywhere"><b>${esc(x.name)}</b> · ${esc([x.os, x.os_version, x.user, x.serial].filter(Boolean).join(" · "))}<div class="hint" style="margin:0;font-size:10.5px">${esc(NAMES[x.provider] || x.provider)} · ${esc(when(x.last_sync))}</div></span><span class="badge ${cls}" style="align-self:center">${esc(label)}</span></div>`; }).join("")}</div>` : ""}
    `, fresh);

    const val = (id) => card.querySelector(`#v60-${id}`).value;
    const on = (id) => card.querySelector(`#v60-${id}`).checked;
    const save = () => postJson("/api/v60/mdm/config", {
      intune_enabled: on("in-en"), intune_tenant_id: val("in-tid"), intune_client_id: val("in-cid"), intune_client_secret: val("in-sec"),
      ws1_enabled: on("ws-en"), ws1_api_url: val("ws-url"), ws1_tenant_code: val("ws-ten"), ws1_client_id: val("ws-cid"), ws1_token_url: val("ws-tokurl"), ws1_client_secret: val("ws-sec"),
    });
    press(card.querySelector("#v60-mdm-save"), async () => {
      await save();
      toast(t("v61Saved", "Saved"), "ok");
      await mountMdmCard(true);
    });
    card.querySelectorAll("[data-mdm-sync]").forEach((b) => press(b, async () => {
      await save();
      try {
        const r = await postJson("/api/v60/mdm/sync", { provider: b.dataset.mdmSync });
        toast(t("v60MdmSynced", "{name}: {n} devices synced", { name: NAMES[b.dataset.mdmSync], n: r.synced }), "ok");
      } finally { await mountMdmCard(true); }  // a sync that failed leaves its reason on the card
    }));
  }

  keepCard(mountMdmCard);
})();

/* Z9 Control Center — The settings card for hardware warranties: the vendors' API keys, a look-up by serial number and the saved list. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press, askDelete } = window.LanMapCore;

  async function mountWarrantyCard(fresh) {
    const card = newSettingsCard("settings-v60-warranty-card", "rmm");
    if (!card) return;
    const title = `${ico("shield", 15)} ${esc(t("v60WarrantyTitle", "Hardware Warranty & Serial Lookup (Dell / HP / Lenovo)"))}`;
    const d = await loadOrSay(card, title, "/api/v60/warranties", mountWarrantyCard, rmmHeaders());
    if (!d) return;
    const ac = d.api_config || {};
    drawCard(card, `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${title}</h2>
          <span class="badge">${d.count || 0}</span>
        </div>
        <p class="hint" style="margin:0">${esc(t("v60WarrantyDesc", "Enter a device serial number / service tag to look up Dell, HP, or Lenovo warranty status or track manual purchase and expiration dates."))}</p>
        <div style="border:1px solid var(--border);border-radius:8px;padding:10px;display:flex;flex-direction:column;gap:8px;background:var(--panel)">
          <div style="font-weight:600;font-size:12px">${esc(t("v77WarrantyApiTitle", "Vendor Warranty API Credentials (Dell / HP / Lenovo)"))}</div>
          <p class="hint" style="margin:0;font-size:11px">${esc(t("v77WarrantyApiDesc", "Configure API credentials to automatically pull warranty expiry dates for Dell and HP RMM endpoints. Lenovo works without a key — add a Client ID only if throttled in high-traffic MSP environments."))}</p>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:6px">
            <input id="v77-wr-dell-cid" type="text" value="${esc(ac.dell_client_id || "")}" placeholder="${esc(t("v77DellClientId", "Dell TechDirect Client ID"))}" />
            <input id="v77-wr-dell-sec" type="password" value="${ac.dell_has_secret ? "__KEEP__" : ""}" placeholder="${esc(t("v77DellClientSecret", "Dell TechDirect Client Secret"))}" />
            <input id="v77-wr-hp-key" type="password" value="${ac.hp_has_api_key ? "__KEEP__" : ""}" placeholder="${esc(t("v77HpApiKey", "HP Warranty API Key"))}" />
            <input id="v77-wr-hp-sec" type="password" value="${ac.hp_has_api_secret ? "__KEEP__" : ""}" placeholder="${esc(t("v77HpApiSecret", "HP Warranty API Secret"))}" />
            <input id="v77-wr-len-key" type="password" value="${ac.lenovo_has_api_key ? "__KEEP__" : ""}" placeholder="${esc(t("v77LenovoApiKey", "Lenovo Client ID / API Key (optional — use if throttled)"))}" />
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <button type="button" class="btn primary xs" id="v77-wr-api-save">${ico("save", 12)} ${esc(t("v77SaveWarrantyApi", "Save API Credentials"))}</button>
            <span class="hint" style="font-size:11px">${[ac.dell_client_id && ac.dell_has_secret ? "Dell ✓" : "", ac.hp_has_api_key && ac.hp_has_api_secret ? "HP ✓" : "", ac.lenovo_has_api_key ? "Lenovo ✓" : ""].filter(Boolean).join(" · ") || esc(t("v77NoWarrantyApiSet", "No vendor API keys configured"))}</span>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:6px">
          <input id="v60-wr-host" type="text" placeholder="${esc(t("v83Hostname", "Hostname"))}" />
          <select id="v60-wr-vnd">
            <option value="auto">${esc(t("v60WrAuto", "Detect the vendor"))}</option>
            <option value="dell">Dell</option>
            <option value="hp">HP / HPE</option>
            <option value="lenovo">Lenovo</option>
            <option value="asus">ASUS</option>
            <option value="other">${esc(t("v60WrOther", "Other / manual"))}</option>
          </select>
          <input id="v60-wr-ser" type="text" placeholder="${esc(t("v75Serial", "Serial number"))}" />
          <input id="v60-wr-end" type="date" title="${esc(t("v2513ColExpiry", "Expires"))}" aria-label="${esc(t("v2513ColExpiry", "Expires"))}" />
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn primary xs" id="v60-wr-lookup">${esc(t("v60WrLookup", "Look up warranty"))}</button>
          <button type="button" class="btn xs" id="v60-wr-save">${esc(t("v60WrSaveManual", "Save manual entry"))}</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px;font-size:11.5px;max-height:260px;overflow:auto">
          ${(d.items || []).map((it) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid var(--border)"><span style="min-width:0;overflow-wrap:anywhere"><b>${esc(it.hostname)}</b> · ${esc(it.vendor)} <code>${esc(it.serial)}</code>${/^https?:\/\//i.test(it.portal_url || "") ? ` <a href="${esc(it.portal_url)}" target="_blank" rel="noopener noreferrer">${esc(t("v77WarrantyPortal", "Portal"))} ↗</a>` : ""}</span><span style="display:inline-flex;gap:6px;align-items:center;flex-shrink:0"><span class="badge ${{ expired: "err", expiring_soon: "warn", api_key_required: "warn", active: "ok" }[it.status] || ""}">${esc(it.warranty_end || (it.needs_api_key ? t("v77ApiKeyNeededBadge", "API key needed") : t("unknown", "Unknown")))}</span><button type="button" class="btn xs" data-wr-del="${esc(it.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button></span></div>`).join("")}
          <div id="v60-wr-note" class="hint" role="status"></div>
        </div>
    `, fresh);

    const val = (id) => card.querySelector(`#${id}`).value;
    // Keys and entry have a button of their own: after one of them, what is typed for the other stays.
    const saved = async (...ids) => {
      ids.forEach((id) => { const el = card.querySelector(`#${id}`); if (el.options) el.selectedIndex = 0; else el.value = el.defaultValue; });
      await mountWarrantyCard();
    };
    press(card.querySelector("#v77-wr-api-save"), async () => {
      const ids = { dell_client_id: "v77-wr-dell-cid", dell_client_secret: "v77-wr-dell-sec", hp_api_key: "v77-wr-hp-key", hp_api_secret: "v77-wr-hp-sec", lenovo_api_key: "v77-wr-len-key" };
      await postJson("/api/v60/warranties/config", Object.fromEntries(Object.entries(ids).map(([name, id]) => [name, val(id)])));
      toast(t("v77WarrantyApiSaved", "Warranty API credentials saved"), "ok");
      await saved(...Object.values(ids));
    });
    card.querySelectorAll("[data-wr-del]").forEach((b) => press(b, async () => {
      const it = (d.items || []).find((x) => x.id === b.dataset.wrDel) || {};
      if (!(await askDelete(`${it.hostname || ""} ${it.serial || ""}`.trim()))) return;
      await postJson("/api/v60/warranties/delete", { id: b.dataset.wrDel });
      await mountWarrantyCard();
    }));
    const entry = ["v60-wr-host", "v60-wr-vnd", "v60-wr-ser", "v60-wr-end"];
    press(card.querySelector("#v60-wr-lookup"), async () => {
      const r = await postJson("/api/v60/warranties/lookup", { hostname: val("v60-wr-host"), vendor: val("v60-wr-vnd"), serial: val("v60-wr-ser") });
      await saved(...entry);
      if (r.found) { toast(t("v60WrFound", "Warranty until {date}", { date: r.item.warranty_end }), "ok"); return; }
      // A window can't be opened after the answer has come: the vendor's page is offered as a link.
      const why = window.LanMapCore.serverText(r.note_key, r.api_note || "No warranty date found.", r.note_params);
      const link = window.LanMapCore.safeHttpUrl(r.portal_url);
      document.getElementById("v60-wr-note").innerHTML = `${esc(why)}${link ? ` <a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${esc(t("v77WarrantyPortal", "Portal"))} ↗</a>` : ""}`;
    });
    press(card.querySelector("#v60-wr-save"), async () => {
      await postJson("/api/v60/warranties/save", { hostname: val("v60-wr-host"), vendor: val("v60-wr-vnd"), serial: val("v60-wr-ser"), warranty_end: val("v60-wr-end") });
      toast(t("v61Saved", "Saved"), "ok");
      await saved(...entry);
    });
  }

  keepCard(mountWarrantyCard);
})();

/* Z9 Control Center — The settings card for alerts on a phone over ntfy or Gotify. */
(() => {
  "use strict";

  const { t, esc, ico, toast, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.LanMapCore;

  async function mountMobilePushCard(fresh) {
    const card = newSettingsCard("settings-v60-push-card", "backups");
    if (!card) return;
    const title = `${ico("bell", 15)} ${esc(t("v60PushTitle", "Mobile Push Notifications (ntfy / Gotify)"))}`;
    const c = (await loadOrSay(card, title, "/api/v60/mobile-push/config", mountMobilePushCard))?.config;
    if (!c) return;
    drawCard(card, `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${title}</h2>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:6px">
          <input id="v60-ntfy-url" type="text" value="${esc(c.ntfy_url || "https://ntfy.sh")}" placeholder="https://ntfy.sh" />
          <input id="v60-ntfy-top" type="text" value="${esc(c.ntfy_topic || "")}" placeholder="ntfy Topic" />
          <input id="v60-ntfy-tok" type="password" value="${c.ntfy_has_token ? "__KEEP__" : ""}" placeholder="${esc(t("v38AlertTokPh", "Token (optional, Ntfy/Gotify)"))}" />
          <input id="v60-got-url" type="text" value="${esc(c.gotify_url || "")}" placeholder="https://gotify.example.com" />
          <input id="v60-got-tok" type="password" value="${c.gotify_has_token ? "__KEEP__" : ""}" placeholder="${esc(t("v38AlertTokPh", "Token (optional, Ntfy/Gotify)"))}" />
        </div>
        <div class="hint" style="margin:0;font-size:11.5px">${esc(t("v60PushAlerts", "Alerts are sent this way too. Which ones, and the quiet hours, are chosen on the card: {card}", { card: t("v38AlertTitle", "Alert Routing, Quiet Hours & Native Presets") }))}</div>
        <div style="display:flex;gap:8px">
          <button type="button" class="btn primary xs" id="v60-push-save">${esc(t("v82SaveBtn", "Save"))}</button>
          <button type="button" class="btn xs" id="v60-push-test">${esc(t("v43PushTest", "Send Test Push"))}</button>
        </div>
    `, fresh);
    const val = (id) => card.querySelector(`#v60-${id}`).value;
    const save = async () => {
      await postJson("/api/v60/mobile-push/config", { ntfy_url: val("ntfy-url"), ntfy_topic: val("ntfy-top"), ntfy_token: val("ntfy-tok"), gotify_url: val("got-url"), gotify_token: val("got-tok") });
      await mountMobilePushCard(true);
    };
    press(card.querySelector("#v60-push-save"), async () => {
      await save();
      toast(t("v61Saved", "Saved"), "ok");
    });
    press(card.querySelector("#v60-push-test"), async () => {
      await save();
      const r = await postJson("/api/v60/mobile-push/test", {});
      if (r.sent?.length) toast(`${t("v69MobTestSent", "Test alert sent")}: ${r.sent.join(", ")}`, "ok");
      if (r.errors?.length) toast(t("v60ErrPushSend", "The notification could not be sent: {detail}", { detail: r.errors.join("; ") }), "err");
    });
  }

  keepCard(mountMobilePushCard);
})();

/* Z9 Control Center — The window "Enterprise Ops": its tabs come from the files of their features (addTab), and two are here: the
 * keyword search over devices and endpoints, and time travel with the QR labels. Opened from Audit and from Search All. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, press, tabWindow, escapeCloses } = window.LanMapCore;
  const WINDOW = "v60-ent-modal";
  const ORDER = ["ask", "wiki", "tickets", "compliance", "status_psa", "timemachine", "storm"];
  const tabs = {};
  let wanted = "";  // the entry that Search All opened the window for

  const addTab = (id, name, render) => { tabs[id] = { id, name, render }; };

  function open(tab = "ask", itemId = "") {
    wanted = itemId;
    tabWindow(WINDOW, `${ico("shield", 16)} ${esc(t("v60EntSuiteTitle", "Enterprise Ops, Ask My Network & Security Tools"))}`, ORDER.filter((id) => tabs[id]).map((id) => tabs[id]), tab);
  }

  // Marks the wanted entry (data-ops-item) in a tab that has just been drawn.
  function showWanted(box) {
    const row = wanted && [...box.querySelectorAll("[data-ops-item]")].find((x) => x.dataset.opsItem === wanted);
    wanted = "";
    if (row) { row.style.outline = "2px solid var(--accent, #0ea5e9)"; row.scrollIntoView({ block: "center" }); }
  }

  addTab("ask", () => t("v60TabAsk", "Ask My Network"), (box) => {
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("search", 14)} ${esc(t("v60AskTitle", "Natural-Language Search — \"Ask My Network\""))}</h4>
            <div style="padding:7px 10px;border:1px solid rgba(56,189,248,.4);border-radius:8px;background:rgba(56,189,248,.08);font-size:11.5px">
              ℹ ${esc(t("v60AskLangNotice", "This search understands English keywords only, and does not use Local AI: offline, switch, router, windows, linux, macos, server, agent, bitlocker off, antivirus off, >N patches, or part of a device name."))}
            </div>
            <div style="display:flex;gap:8px">
              <input id="v60-ask-q" type="text" placeholder="${esc(t("v60AskPh", "e.g. {example}", { example: "windows server bitlocker off" }))}" style="flex:1" />
              <button type="button" class="btn primary xs" id="v60-ask-go">${esc(t("v60AskBtn", "Ask"))}</button>
            </div>
            <div id="v60-ask-out" class="hint" style="font-size:12px">${esc(t("v60AskTry", "Try: {examples}", { examples: '"offline", "switch", "windows server", "bitlocker off", "linux agent", ">5 patches"' }))}</div>
          </div>
        `;
    const input = box.querySelector("#v60-ask-q"), go = box.querySelector("#v60-ask-go");
    const kind = (cat) => window.LanMapApp?.categoryLabel?.(cat) || cat;
    press(go, async () => {
      const out = box.querySelector("#v60-ask-out");
      out.textContent = t("v24Loading", "Loading…");
      let r;
      try { r = await fetchJson(`/api/v60/ask?q=${encodeURIComponent(input.value)}`); } catch (e) {
        out.textContent = "❌ " + window.LanMapCore.trMsg(e.message);
        return;
      }
      const rows = [
            ...(r.matched_agents || []).map((a) => `<div><b>[${esc(t("v60AskAgent", "Agent"))}] ${esc(a.hostname)}</b> (${esc(a.os)}) · ${esc(t("v60AskUpdates", "Updates: {n}", { n: a.pending_updates }))} · BitLocker: ${esc(a.bitlocker_active === true ? t("v60AskOn", "On") : (a.bitlocker_active === false ? t("v60AskOff", "Off") : "—"))}</div>`),
            ...(r.matched_nodes || []).map((n) => `<div><b>[${esc(t("v60AskDevice", "Device"))}] ${esc(n.label)}</b> (${esc(kind(n.category))}) · ${esc(n.online === true ? t("v60AskOnline", "Online") : (n.online === false ? t("v60AskOffline", "Offline") : t("unknown", "Unknown")))}</div>`),
      ];
      out.innerHTML = rows.join("") || esc(t("v60AskNone", "No matching devices or agents found."));
    });
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") go.click(); });
    input.focus();
  });

  // The same view as Tools → Topology Time-Travel (modules/map/lannoc-time-travel.js).
  addTab("timemachine", () => t("timeTravelTabBtn", "Time travel & QR labels"), async (box) => {
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("clock", 14)} ${esc(t("timeTravelTitle", "Topology time travel"))}</h4>
            <div id="v60-tm-view"></div>
            <div><a class="btn xs" href="/api/v60/cable-qr-labels?title=${encodeURIComponent(t("timeTravelQrLabels", "Print cable & rack QR labels"))}" target="_blank" rel="noopener">${esc(t("timeTravelQrLabels", "Print cable & rack QR labels"))} ↗</a></div>
            ${/^(localhost|127\.|\[::1\])/.test(location.hostname) ? `<div class="hint" style="color:var(--warn,#f59e0b);font-size:11.5px">${esc(t("timeTravelQrLocal", "The codes open the address you are using now, {host}, which no phone can reach. Open Z9 Control Center at its network address before you print.", { host: location.host }))}</div>` : ""}
          </div>
        `;
        await window.LanMapTimeTravel.render(box.querySelector("#v60-tm-view"));
  });

  // The button in the header of the Audit page, which modules/core/lannoc-card-visibility.js draws.
  window.addEventListener("lanmap:audit-header", (ev) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "v60-ent-open-btn";
    btn.className = "btn xs primary";
    btn.innerHTML = `${ico("search", 12)} ${esc(t("v60AuditBtn", "Ask / Wiki / Storm"))}`;
    btn.addEventListener("click", () => open());
    ev.detail.prepend(btn);
  });

  escapeCloses(WINDOW, () => document.getElementById(WINDOW).remove());
  window.LanMapOpsWindow = { open, addTab, showWanted };
  window.LanMapHelp.registerTopic("msp", "v90HelpTMsp", "MSP dashboard", [["v61HelpMsp1", "This is your morning health check: see at a glance what % of endpoints need OS patches, how many are offline/stale (>7 days), and whether Antivirus & BitLocker/FileVault are turned on."], ["v61HelpMsp2", "Click any Customer Health Card to jump straight into that customer's endpoints in RMM, or scroll down to export monthly billable seat counts as CSV."], ["v61HelpMsp3", "Want this as your first page on login? Go to Settings → Appearance & Map → Default Home View and pick MSP Command Dashboard."]]);
})();

/* Z9 Control Center — The runbook wiki, a tab of the window "Enterprise Ops": instructions in Markdown, each with an optional secret. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, postConfirmed, drawCard, press, askDelete } = window.LanMapCore;

  async function render(box, again, fresh) {
    const articles = (await fetchJson("/api/v60/wiki")).articles || [];
    // The runbook in the form; none: a new one
    if (fresh === true || !articles.some((a) => a.id === box.dataset.editing)) box.dataset.editing = "";
    drawCard(box, `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("fileText", 14)} ${esc(t("v60WikiTitle", "Runbook & knowledge base wiki"))}</h4>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
              <input id="v60-wk-title" type="text" placeholder="${esc(t("v60WikiTitlePh", "SOP / runbook title"))}" />
              <input id="v60-wk-tags" type="text" placeholder="${esc(t("v60WikiTagsPh", "Tags (comma-separated)"))}" />
            </div>
            <textarea id="v60-wk-body" rows="3" placeholder="${esc(t("v60WikiBodyPh", "SOP steps in Markdown…"))}"></textarea>
            <input id="v60-wk-secret" type="password" autocomplete="new-password" placeholder="${esc(t("v60WikiSecretPh", "Optional secret (encrypted at rest, shown after Step-Up)"))}" />
            <div><button type="button" class="btn primary xs" id="v60-wk-save">${esc(t("v60WikiSave", "Save runbook"))}</button> <button type="button" class="btn xs" id="v60-wk-cancel" hidden>${esc(t("cancelBtn", "Cancel"))}</button> <span id="v60-wk-msg" class="hint" role="status" style="font-size:12px"></span></div>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">
            ${articles.map((a) => `<div data-ops-item="${esc(a.id)}" style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:12px"><div style="display:flex;justify-content:space-between"><span><b>${esc(a.title)}</b>${(a.tags || []).map((x) => ` <span class="badge">${esc(x)}</span>`).join("")}</span><span style="display:inline-flex;gap:4px;flex-shrink:0">${a.has_secret_snippet ? `<button type="button" class="btn xs" data-wk-reveal="${esc(a.id)}">${esc(t("v60WikiShowSecret", "Show secret"))}</button>` : ""}<button type="button" class="btn xs" data-wk-edit="${esc(a.id)}">${esc(t("v74RoleEdit", "Edit"))}</button><button type="button" class="btn xs" data-wk-del="${esc(a.id)}" title="${esc(t("v60WikiDel", "Delete runbook"))}" aria-label="${esc(t("v60WikiDel", "Delete runbook"))}">✕</button></span></div><div class="hint" style="white-space:pre-wrap;margin-top:4px">${esc(a.body_md)}</div>${a.has_secret_snippet ? `<div class="hint" data-wk-sec-out="${esc(a.id)}" style="margin-top:4px;font-family:monospace;font-size:11.5px;display:none"></div>` : ""}</div>`).join("") || `<div class="hint">${esc(t("v60WikiEmpty", "No runbooks yet."))}</div>`}
          </div>
    `, fresh);

    const $ = (id) => box.querySelector(`#v60-wk-${id}`);
    const showForm = () => {
      const a = articles.find((x) => x.id === box.dataset.editing);
      $("body").rows = a ? 10 : 3;
      $("secret").placeholder = a?.has_secret_snippet ? t("v60WikiSecretKeepPh", "Leave blank to keep existing secret") : t("v60WikiSecretPh", "Optional secret (encrypted at rest, shown after Step-Up)");
      $("cancel").hidden = !a;
    };
    const edit = (a) => {
      box.dataset.editing = a?.id || "";
      $("title").value = a?.title || "";
      $("tags").value = (a?.tags || []).join(", ");
      $("body").value = a?.body_md || "";
      $("secret").value = "";
      showForm();
      if (a) $("title").focus();
    };
    showForm();
    $("cancel").addEventListener("click", () => edit(null));
    box.querySelectorAll("[data-wk-edit]").forEach((b) => b.addEventListener("click", () => edit(articles.find((a) => a.id === b.dataset.wkEdit))));

    press($("save"), async () => {
      const id = box.dataset.editing, secret = $("secret").value;
      const body = { title: $("title").value, tags: $("tags").value, body_md: $("body").value };
      if (id) body.id = id;
      if (!id || secret) body.secret_snippet = secret;
      try { await postJson("/api/v60/wiki/save", body); } catch (e) {
        $("msg").textContent = "❌ " + window.LanMapCore.trMsg(e.message);
        return;
      }
      toast(t("v60WikiSaved", "Runbook saved."), "ok");
      await again(true);
    });
    box.querySelectorAll("[data-wk-reveal]").forEach((b) => press(b, async () => {
      const out = box.querySelector(`[data-wk-sec-out="${CSS.escape(b.dataset.wkReveal)}"]`);
      const show = out.style.display === "none";
      const res = show ? await postConfirmed("/api/v60/wiki/reveal", { id: b.dataset.wkReveal }, t("v60WikiShowSecret", "Show secret")) : {};
      if (!res) return;
      out.textContent = res.secret_snippet || "";
      out.style.display = show ? "block" : "none";
      b.textContent = show ? t("v60WikiHideSecret", "Hide secret") : t("v60WikiShowSecret", "Show secret");
    }));
    box.querySelectorAll("[data-wk-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(articles.find((a) => a.id === b.dataset.wkDel)?.title || ""))) return;
      await postJson("/api/v60/wiki/delete", { id: b.dataset.wkDel });
      if (box.dataset.editing === b.dataset.wkDel) edit(null);
      await again();
    }));
    window.LanMapOpsWindow.showWanted(box);
  }

  window.LanMapOpsWindow.addTab("wiki", () => t("v60TabWiki", "Runbook Wiki"), render);
})();

/* Z9 Control Center — The ticket desk, a tab of the window "Enterprise Ops": Z9's own tickets. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, drawCard, press, askDelete } = window.LanMapCore;

  async function render(box, again, fresh) {
    const tickets = (await fetchJson("/api/v57/tickets")).tickets || [];
    const states = { open: t("spStateOpen", "Open"), in_progress: t("v47StInProgress", "In Progress"), resolved: t("spStateResolved", "Resolved"), closed: t("spStateClosed", "Closed") };
    drawCard(box, `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("fileText", 14)} ${esc(t("v57TabTickets", "Ticket Desk"))} (${tickets.length})</h4>
            <div style="display:grid;grid-template-columns:1fr 120px 130px;gap:6px">
              <input id="v57-tkt-title" type="text" placeholder="${esc(t("v57TicketTitlePh", "Ticket title"))}" />
              <select id="v57-tkt-prio">
                <option value="low">${esc(t("v69MobPrLow", "Low"))}</option>
                <option value="medium" selected>${esc(t("v69MobPrMed", "Medium"))}</option>
                <option value="high">${esc(t("v69MobPrHigh", "High"))}</option>
                <option value="critical">${esc(t("v69MobPrCrit", "Critical"))}</option>
              </select>
              <button type="button" class="btn primary xs" id="v57-tkt-create">${esc(t("v57TicketCreateBtn", "Create ticket"))}</button>
            </div>
            <textarea id="v57-tkt-desc" rows="2" placeholder="${esc(t("v34GroupDescPh", "Description"))}"></textarea>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">
            ${tickets.map((tk) => `<div data-ops-item="${esc(tk.id)}" style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
                <span><b>${esc(tk.title || tk.id)}</b> <span class="badge">${esc({ low: t("v69MobPrLow", "Low"), medium: t("v69MobPrMed", "Medium"), high: t("v69MobPrHigh", "High"), critical: t("v69MobPrCrit", "Critical") }[tk.priority || "medium"] || tk.priority)}</span> <span class="hint">${esc(tk.id)}</span></span>
                <span style="display:inline-flex;gap:4px;align-items:center">
                  <select class="v57-tkt-st" aria-label="${esc(t("v259ColStatus", "Status"))}" data-id="${esc(tk.id)}" style="font-size:11px;padding:2px 4px">
                    ${Object.entries(states).map(([st, label]) => `<option value="${st}" ${(tk.status || "open") === st ? "selected" : ""}>${esc(label)}</option>`).join("")}
                  </select>
                  <button type="button" class="btn xs" data-tkt-del="${esc(tk.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button>
                </span>
              </div>
              ${tk.description ? `<div class="hint" style="white-space:pre-wrap;margin-top:4px">${esc(tk.description)}</div>` : ""}
            </div>`).join("") || `<div class="hint">${esc(t("v57TicketEmpty", "No tickets yet."))}</div>`}
          </div>
    `, fresh);

    const $ = (id) => box.querySelector(`#v57-tkt-${id}`);
    press($("create"), async () => {
      const title = $("title").value.trim();
      if (!title) { $("title").focus(); return; }
      await postJson("/api/v57/tickets/create", { title, priority: $("prio").value, description: $("desc").value });
      await again(true);
    });
    box.querySelectorAll(".v57-tkt-st").forEach((sel) => sel.addEventListener("change", async () => {
      const tk = tickets.find((x) => x.id === sel.dataset.id);
      sel.disabled = true;
      try {
        await postJson("/api/v57/tickets/update", { id: tk.id, status: sel.value });
        tk.status = sel.value;
        [...sel.options].forEach((o) => { o.defaultSelected = o.value === tk.status; });
        toast(t("v61Saved", "Saved"), "ok");
      } catch (e) {
        sel.value = tk.status || "open";
        toast(window.LanMapCore.trMsg(e.message), "err");
      }
      sel.disabled = false;
    }));
    box.querySelectorAll("[data-tkt-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(tickets.find((x) => x.id === b.dataset.tktDel)?.title || b.dataset.tktDel))) return;
      await postJson("/api/v57/tickets/delete", { id: b.dataset.tktDel });
      await again();
    }));
    window.LanMapOpsWindow.showWanted(box);
  }

  window.LanMapOpsWindow.addTab("tickets", () => t("v57TabTickets", "Ticket Desk"), render);
})();

/* Z9 Control Center — Configuration rules, a tab of the window "Enterprise Ops": lines that a device's configuration must or must not have. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, drawCard, press, askDelete, moreRows } = window.LanMapCore;

  async function render(box, again, fresh) {
    const cc = (await fetchJson("/api/v82/config-compliance")).config_compliance || {};
    const rules = cc.rules || [], alerts = cc.drift_alerts || [];
    const kinds = { switch: t("cfgRuleSwitch", "Switch"), router: t("v73NkColRouter", "Router"), firewall: t("cfgRuleFirewall", "Firewall") };
    const del = esc(t("deleteBtn", "Delete"));
    // The rule in the form; none: a new one
    if (fresh === true || !rules.some((r) => r.id === box.dataset.editing)) box.dataset.editing = "";
    drawCard(box, `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <h4 style="margin:0">${ico("shield", 14)} ${esc(t("v82TabCompliance", "Configuration Rules"))}</h4>
              <button type="button" class="btn xs" id="v82-cc-run">${esc(t("v82RunCheckBtn", "Run check now"))}</button>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
              <input id="v82-cc-name" type="text" placeholder="${esc(t("v82RuleNamePh", "Rule name"))}" style="flex:1;min-width:160px" />
              ${Object.entries(kinds).map(([dt, label]) => `<label style="font-size:11.5px;display:inline-flex;gap:3px;align-items:center"><input type="checkbox" class="v82-cc-dt" id="v82-cc-dt-${dt}" value="${dt}" checked />${esc(label)}</label>`).join("")}
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
              <textarea id="v82-cc-req" rows="2" placeholder="${esc(t("v82ReqLinesPh", "Required lines (one per line)"))}" style="font-family:monospace;font-size:11.5px"></textarea>
              <textarea id="v82-cc-forb" rows="2" placeholder="${esc(t("v82ForbLinesPh", "Forbidden lines (one per line)"))}" style="font-family:monospace;font-size:11.5px"></textarea>
            </div>
            <div><button type="button" class="btn primary xs" id="v82-cc-save">${esc(t("v82SaveBtn", "Save"))}</button> <button type="button" class="btn xs" id="v82-cc-cancel" hidden>${esc(t("cancelBtn", "Cancel"))}</button></div>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px">
            ${rules.map((r) => `<div style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <span><b>${esc(r.name)}</b> <span class="badge">${esc((r.device_types || []).map((dt) => kinds[dt] || dt).join(", "))}</span></span>
                <span style="display:inline-flex;gap:4px">
                  <button type="button" class="btn xs" data-cc-edit="${esc(r.id)}">${esc(t("v74RoleEdit", "Edit"))}</button>
                  <button type="button" class="btn xs" data-cc-del="${esc(r.id)}" title="${del}" aria-label="${del}">✕</button>
                </span>
              </div>
              <div class="hint" style="margin-top:4px;font-size:11px">+${(r.required_lines || []).length} / -${(r.forbidden_lines || []).length}</div>
            </div>`).join("")}
          </div>
          ${alerts.length ? `<div style="display:flex;flex-direction:column;gap:4px">${alerts.slice(0, 10).map((a) => `<div style="padding:6px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px"><b>${esc(a.device_name || a.device_id)}</b> · <span class="badge err">✕ ${(a.violation_count || 0) + (a.drift_count || 0)}</span> <span class="hint">${esc([...(a.violations || []).map((v) => (v.kind === "missing_required" ? "+ " : "− ") + v.pattern), ...(a.drifts || []).map((d) => `± ${d.changed_lines}`)].join(" · "))}</span></div>`).join("")}</div>${moreRows(alerts.length, 10)}` : ""}
    `, fresh);

    const $ = (id) => box.querySelector(`#v82-cc-${id}`);
    const boxes = [...box.querySelectorAll(".v82-cc-dt")];
    $("cancel").hidden = !box.dataset.editing;
    const edit = (r) => {
      box.dataset.editing = r?.id || "";
      $("name").value = r?.name || "";
      $("req").value = (r?.required_lines || []).join("\n");
      $("forb").value = (r?.forbidden_lines || []).join("\n");
      boxes.forEach((c) => { c.checked = !r || (r.device_types || []).includes(c.value); });
      $("cancel").hidden = !r;
      if (r) $("name").focus();
    };
    $("cancel").addEventListener("click", () => edit(null));
    box.querySelectorAll("[data-cc-edit]").forEach((b) => b.addEventListener("click", () => edit(rules.find((r) => r.id === b.dataset.ccEdit))));

    press($("save"), async () => {
      const name = $("name").value.trim(), id = box.dataset.editing;
      if (!name) { $("name").focus(); return; }
      const lines = (field) => $(field).value.split("\n").map((x) => x.trim()).filter(Boolean);
      await postJson("/api/v82/config-compliance/save", { ...(id ? { id } : {}), name, device_types: boxes.filter((c) => c.checked).map((c) => c.value), required_lines: lines("req"), forbidden_lines: lines("forb") });
      toast(t("v61Saved", "Saved"), "ok");
      await again(true);
    });
    press($("run"), async () => {
      const r = await postJson("/api/v82/config-compliance/run-scheduled", {});
      toast(`✓ ${(r.checked || 0) - (r.drift_count || 0)} · ✕ ${r.drift_count || 0}`, r.drift_count ? "warn" : "ok");
      await again();
    });
    box.querySelectorAll("[data-cc-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(rules.find((r) => r.id === b.dataset.ccDel)?.name || b.dataset.ccDel))) return;
      await postJson("/api/v82/config-compliance/delete", { id: b.dataset.ccDel });
      if (box.dataset.editing === b.dataset.ccDel) edit(null);
      await again();
    }));
  }

  window.LanMapOpsWindow.addTab("compliance", () => t("v82TabCompliance", "Configuration Rules"), render);
})();

/* Z9 Control Center — A tab of the window "Enterprise Ops": the customers' status pages, and the webhook that hands tickets to a helpdesk. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, drawCard, press, askDelete } = window.LanMapCore;
  const PROVIDERS = [["none", ""], ["zammad", "Zammad"], ["jira", "Jira"], ["freshdesk", "Freshdesk"], ["halopsa", "HaloPSA"], ["servicenow", "ServiceNow"], ["generic", "Webhook"]];

  async function render(box, again, fresh) {
    const [sp, tickets] = await Promise.all(["/api/v57/status-pages", "/api/v57/tickets"].map((url) => fetchJson(url)));
    const pages = sp.pages || [], psa = tickets.psa_config || {};
    const del = esc(t("deleteBtn", "Delete"));
    drawCard(box, `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("globe", 14)} ${esc(t("v57SpTitle", "Customer Status Pages"))}</h4>
            <div style="display:grid;grid-template-columns:130px 1fr 1fr;gap:6px">
              <input id="v57-sp-slug" type="text" placeholder="${esc(t("v57SpSlugPh", "slug (e.g. acme)"))}" />
              <input id="v57-sp-title" type="text" placeholder="${esc(t("v57TicketTitlePh", "Title"))}" />
              <input id="v57-sp-pw" type="password" autocomplete="new-password" placeholder="${esc(t("v57SpPwPh", "Optional password"))}" />
            </div>
            <div style="display:flex;gap:8px;align-items:center">
              <label style="font-size:11.5px;display:inline-flex;gap:4px;align-items:center"><input type="checkbox" id="v57-sp-mw" checked /> ${esc(t("v259TabMaint", "Maintenance Windows"))}</label>
              <button type="button" class="btn primary xs" id="v57-sp-save">${esc(t("v82SaveBtn", "Save"))}</button>
            </div>
            <div style="display:flex;flex-direction:column;gap:4px">
              ${pages.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
                <span><b>${esc(p.title || p.slug)}</b> · <a href="/status/${encodeURIComponent(p.slug)}" target="_blank" rel="noopener">/status/${esc(p.slug)} ↗</a></span>
                <button type="button" class="btn xs" data-sp-del="${esc(p.slug)}" title="${del}" aria-label="${del}">✕</button>
              </div>`).join("")}
            </div>
          </div>
          <div class="settings-card" style="margin:0;gap:8px">
            <h4 style="margin:0">${ico("link", 14)} ${esc(t("v57PsaTitle", "Helpdesk / PSA Webhook"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <label style="font-size:12px;display:inline-flex;gap:4px;align-items:center"><input type="checkbox" id="v57-psa-en" ${psa.enabled ? "checked" : ""} /> ${esc(t("v53PlugEnable", "Enable"))}</label>
              <select id="v57-psa-prov">
                ${PROVIDERS.map(([pr, name]) => `<option value="${pr}" ${(psa.provider || "none") === pr ? "selected" : ""}>${esc(name || t("v74DcMdmNone", "None"))}</option>`).join("")}
              </select>
              <input id="v57-psa-url" type="url" value="${esc(psa.webhook_url || "")}" placeholder="https://helpdesk.example/webhook" style="flex:1;min-width:200px" />
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr auto;gap:6px">
              <input id="v57-psa-tok" type="password" autocomplete="new-password" placeholder="${esc(psa.has_api_token ? "••••••••" : t("v48TkToken", "API Token"))}" />
              <input id="v57-psa-sec" type="password" autocomplete="new-password" placeholder="${esc(psa.has_inbound_secret ? "••••••••" : t("psaInboundSecret", "Secret for incoming webhooks"))}" />
              <button type="button" class="btn primary xs" id="v57-psa-save">${esc(t("v82SaveBtn", "Save"))}</button>
            </div>
          </div>
    `, fresh);

    const $ = (id) => box.querySelector(`#v57-${id}`);
    // Each half has a Save of its own: what is typed in the other half stays.
    const saved = async (...ids) => {
      ids.forEach((id) => { const el = $(id); if (el.type === "checkbox") el.checked = el.defaultChecked; else el.value = el.defaultValue; });
      toast(t("v61Saved", "Saved"), "ok");
      await again();
    };
    press($("sp-save"), async () => {
      const slug = $("sp-slug").value.trim();
      if (!slug) { $("sp-slug").focus(); return; }
      await postJson("/api/v57/status-pages/save", { slug, title: $("sp-title").value.trim() || slug, password: $("sp-pw").value, show_maintenance: $("sp-mw").checked });
      await saved("sp-slug", "sp-title", "sp-pw", "sp-mw");
    });
    box.querySelectorAll("[data-sp-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(pages.find((p) => p.slug === b.dataset.spDel)?.title || b.dataset.spDel))) return;
      await postJson("/api/v57/status-pages/delete", { slug: b.dataset.spDel });
      await again();
    }));
    press($("psa-save"), async () => {
      const body = { enabled: $("psa-en").checked, provider: $("psa-prov").value, webhook_url: $("psa-url").value.trim() };
      if ($("psa-tok").value) body.api_token = $("psa-tok").value;
      if ($("psa-sec").value) body.inbound_secret = $("psa-sec").value;
      await postJson("/api/v57/tickets/psa-config", body);
      await saved("psa-tok", "psa-sec");
    });
  }

  window.LanMapOpsWindow.addTab("status_psa", () => t("v57TabStatusPsa", "Status Pages & Helpdesk"), render);
})();

/* Z9 Control Center — A tab of the window "Enterprise Ops": the check for newly opened high-risk ports, and the packet storms that were reported. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, fetchJson, postJson, drawCard, press } = window.LanMapCore;

  async function render(box, again, fresh) {
    const [storms, cfg] = await Promise.all(["/api/v60/packet-storm/events", "/api/v60/port-exposure/config"].map((url) => fetchJson(url)));
    const peSched = Number(cfg.schedule_hours || 0);
    const peAlert = cfg.alert_on_drift !== false;
    drawCard(box, `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("zap", 14)} ${esc(t("v60StormTitle", "Packet storm detection & port-exposure drift"))}</h4>
            <div class="hint" style="font-size:11.5px">${esc(t("v60ExposureHint", "Checks up to 256 devices from the map for open high-risk TCP ports. A device's first check saves its baseline; later checks report ports that were closed then."))}</div>
            <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
              <button type="button" class="btn primary xs" id="v60-pe-run">${esc(t("v60ExposureRun", "Run port-exposure drift audit"))}</button>
              <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px">
                <span class="hint">${esc(t("dnsblSchedLabel", "Auto-check:"))}</span>
                <select id="v60-pe-sched" style="width:auto;padding:2px 6px;font-size:12px">
                  <option value="0" ${peSched === 0 ? "selected" : ""}>${esc(t("dnsblSchedManual", "Manual only"))}</option>
                  <option value="1" ${peSched === 1 ? "selected" : ""}>${esc(t("dnsblSched1h", "Every 1 hour"))}</option>
                  <option value="6" ${peSched === 6 ? "selected" : ""}>${esc(t("dnsblSched6h", "Every 6 hours"))}</option>
                  <option value="12" ${peSched === 12 ? "selected" : ""}>${esc(t("dnsblSched12h", "Every 12 hours"))}</option>
                  <option value="24" ${peSched === 24 ? "selected" : ""}>${esc(t("dnsblSched24h", "Every 24 hours"))}</option>
                </select>
              </label>
              <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;cursor:pointer">
                <input id="v60-pe-alert" type="checkbox" ${peAlert ? "checked" : ""} />
                <span>${esc(t("v60ExposureAlert", "Alert when a new port opens"))}</span>
              </label>
            </div>
            <div id="v60-pe-out" class="hint" role="status" style="font-size:12px"></div>
            <div style="font-weight:700;font-size:12px;margin-top:6px">${esc(t("v60StormRecent", "Recent broadcast / multicast storm events"))}</div>
            <div class="hint" style="font-size:11.5px">${esc(t("v60StormHint", "Storm events appear only when switch counters are sent to POST /api/v60/packet-storm/evaluate; Z9 does not poll switches for them yet. Approving an isolation records it in the audit log. Z9 does not shut the port: do that on the switch."))}</div>
            ${(storms.events || []).map((e) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px"><span><b>${esc(e.device_id)}</b> (${esc(e.interface)}) · ${esc(t("v60StormRates", "Broadcast {b} pps / multicast {m} pps", { b: e.bcast_pps, m: e.mcast_pps }))} · <span class="badge">${esc(e.isolation_status === "awaiting_approval" ? t("v60StormAwaiting", "Awaiting approval") : (e.isolation_status === "approved_isolated" ? t("v60StormIsolated", "Approved (shut the port on the switch)") : e.isolation_status))}</span></span>${e.isolation_status === "awaiting_approval" ? `<button type="button" class="btn xs" data-st-app="${esc(e.id)}">${esc(t("v60StormApprove", "Approve isolation"))}</button>` : ""}</div>`).join("") || `<div class="hint">${esc(t("v60StormNone", "No packet storms detected."))}</div>`}
          </div>
    `, fresh);

    const $ = (id) => box.querySelector(`#v60-pe-${id}`);
    const out = $("out");
    const show = (r) => {
      const rows = r.results || [];
      const drifted = rows.filter((x) => x.drifted);
      const silent = rows.filter((x) => x.answered === false).map((x) => x.label);
      const head = [t("v60ExposureResult", "Scanned {n} hosts · drifted: {d}", { n: rows.length, d: r.drift_count || 0 })];
      if (silent.length) head.push(t("noAnswerFrom", "No answer from: {list}", { list: silent.slice(0, 20).join(", ") + (silent.length > 20 ? " …" : "") }));
      out.innerHTML = `<div>${esc(head.join(" · "))}</div>${drifted.map((x) => `<div>${esc(t("v60ExposureDrift", "{host}: newly open ports {ports}", { host: x.label, ports: x.unexpected_ports.join(", ") }))}</div>`).join("")}
        ${drifted.length ? `<button type="button" class="btn xs" id="v60-pe-accept" style="margin-top:6px">${esc(t("v78FimAcceptBtn", "Accept Baseline"))}</button>` : ""}`;
      press($("accept"), async () => {
        await postJson("/api/v60/port-exposure/run", { accept_ips: drifted.map((x) => x.ip) });
        out.textContent = t("v61Saved", "Saved");
      });
    };
    if (cfg.last_run_at) show(cfg);
    press($("run"), async () => {
      out.textContent = t("v60ExposureScanning", "Scanning for unexpected open ports…");
      try { show(await postJson("/api/v60/port-exposure/run", {})); } catch (e) { out.textContent = "❌ " + trMsg(e.message); }
    });
    [$("sched"), $("alert")].forEach((el) => el.addEventListener("change", async () => {
      try {
        await postJson("/api/v60/port-exposure/config", { schedule_hours: Number($("sched").value), alert_on_drift: $("alert").checked });
        toast(t("v61Saved", "Saved"), "ok");
      } catch (e) {
        toast(trMsg(e.message), "err");
        again(true);  // back to what is saved
      }
    }));
    box.querySelectorAll("[data-st-app]").forEach((b) => press(b, async () => {
      await postJson("/api/v60/packet-storm/approve", { storm_id: b.dataset.stApp });
      toast(t("v60StormApproved", "Isolation approved. Shut the port on the switch."), "ok");
      await again();
    }));
  }

  window.LanMapOpsWindow.addTab("storm", () => t("v60TabStorm", "Packet Storm & Exposure"), render);
})();
