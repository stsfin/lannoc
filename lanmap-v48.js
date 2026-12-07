/* LAN NOC v4.8 — Phase 7 Enterprise Ticketing, White-Label Branding & MSP Documentation Bridges:
 * 1. Company White-Label Branding (custom logo PNG/SVG/WebP/ICO + brand title/subtitle overwrite)
 * 2. Ticketing System API Integrations (Zendesk, Jira Service Management, Zoho Desk, Zammad)
 * 3. IT Glue MSP Documentation Integration (two-way sync + Device Inspector deep links)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = localStorage.getItem("lanmap_admin_token_v1") || sessionStorage.getItem("lanmap_admin_token");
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

  let _branding = null;
  let _itglueLinks = {};
  let _tickets = [];

  // ── 1. Apply Company White-Label Branding across UI ───────────────────────

  function applyBrandingToDom(cfg) {
    _branding = cfg || null;
    const h1 = document.querySelector(".topbar h1, header h1");
    if (h1) {
      let slot = document.getElementById("lanmap-brand-slot");
      if (!slot) {
        // Wrap leading text node ("🗺️ LAN NOC ") before badges without breaking badges
        slot = document.createElement("span");
        slot.id = "lanmap-brand-slot";
        slot.style.cssText = "display:inline-flex;align-items:center;gap:6px;vertical-align:middle";
        const first = h1.firstChild;
        if (first && first.nodeType === Node.TEXT_NODE) {
          slot.textContent = first.textContent.trim();
          h1.replaceChild(slot, first);
          h1.insertBefore(document.createTextNode(" "), slot.nextSibling);
        } else {
          slot.textContent = "🗺️ LAN NOC";
          h1.prepend(slot);
        }
      }
      if (cfg && cfg.enabled && (cfg.hasLogo || cfg.brandName)) {
        const name = cfg.brandName || "LAN NOC";
        const imgHtml = cfg.hasLogo && cfg.logoUrl
          ? `<img src="${esc(cfg.logoUrl)}" alt="${esc(name)}" style="height:22px;max-width:140px;object-fit:contain;border-radius:4px;vertical-align:middle" />`
          : (cfg.hideDefaultIcon ? "" : "🗺️ ");
        slot.innerHTML = `${imgHtml}<span>${esc(name)}</span>`;
        document.title = cfg.brandSubtitle ? `${name} — ${cfg.brandSubtitle}` : `${name} — Network Operations`;
        if (cfg.hasLogo && cfg.logoUrl) {
          let fav = document.querySelector("link[rel='icon'], link[rel='shortcut icon']");
          if (!fav) {
            fav = document.createElement("link");
            fav.rel = "icon";
            document.head.appendChild(fav);
          }
          fav.href = cfg.logoUrl;
        }
      } else {
        slot.textContent = "🗺️ LAN NOC";
        document.title = "LAN NOC — Interactive Network Operations & Topology";
      }
    }
  }

  async function loadBranding() {
    try {
      const cfg = await fetchJson("/api/v48/branding");
      applyBrandingToDom(cfg);
      return cfg;
    } catch (_) {
      return null;
    }
  }

  function mountBrandingCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v48-branding-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v48-branding-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "appearance";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🏢 ${esc(t("v48BrandTitle", "Company White-Label Branding"))}</h3>
        <button type="button" class="btn xs" id="v48-br-reset">↺ ${esc(t("v48BrandReset", "Reset to Default"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v48BrandDesc", "Upload your company logo (PNG, SVG, WebP, JPG, or ICO) and set a custom brand title to overwrite the default 🗺️ LAN NOC logo text, browser tab, reports, QR posters, and Wallboard TV header."))}</p>
      <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))">
        <div id="v48-br-preview" style="display:inline-flex;align-items:center;gap:6px;font-weight:700;font-size:14px">🗺️ LAN NOC</div>
        <span class="hint" id="v48-br-status" style="margin-left:auto;font-size:11px"></span>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48BrandNameLbl", "Custom Brand Title"))}</span>
          <input id="v48-br-name" type="text" placeholder="e.g. Acme Corp NOC" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48BrandSubLbl", "Subtitle (Tab & Reports)"))}</span>
          <input id="v48-br-sub" type="text" placeholder="e.g. Managed Network Operations" />
        </label>
      </div>
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
        <label class="btn xs" style="cursor:pointer">
          📤 ${esc(t("v48BrandUpload", "Upload Logo (PNG/SVG/WebP)"))}
          <input id="v48-br-file" type="file" accept=".png,.svg,.webp,.jpg,.jpeg,.ico,image/png,image/svg+xml,image/webp,image/jpeg,image/x-icon" style="display:none" />
        </label>
        <button type="button" class="btn xs" id="v48-br-rmlogo">🗑 ${esc(t("v48BrandRmLogo", "Remove Logo"))}</button>
        <label style="font-size:11.5px;display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-en" /> ${esc(t("v48BrandEnable", "Enable White-Label"))}</label>
        <label style="font-size:11.5px;display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-hideicon" checked /> ${esc(t("v48BrandHideIcon", "Replace 🗺️ icon"))}</label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-rep" checked /> ${esc(t("v48BrandReports", "Executive & Post-Mortem Reports"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-pos" checked /> ${esc(t("v48BrandPosters", "Guest Wi-Fi QR Posters"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-tv" checked /> ${esc(t("v48BrandWallboard", "Wallboard TV Header"))}</label>
      </div>
      <button type="button" class="btn xs primary" id="v48-br-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
    `;
    grid.appendChild(card);

    let pendingDataUrl = "";
    const updatePreview = (cfg) => {
      const prev = card.querySelector("#v48-br-preview");
      if (!prev) return;
      const en = card.querySelector("#v48-br-en")?.checked;
      const name = (card.querySelector("#v48-br-name")?.value || "").trim() || "LAN NOC";
      const hideIcon = card.querySelector("#v48-br-hideicon")?.checked;
      const imgSrc = pendingDataUrl || (cfg && cfg.hasLogo ? cfg.logoUrl : "");
      if (en && (imgSrc || name !== "LAN NOC")) {
        prev.innerHTML = `${imgSrc ? `<img src="${esc(imgSrc)}" style="height:22px;max-width:140px;object-fit:contain;border-radius:4px"/>` : (hideIcon ? "" : "🗺️ ")}<span>${esc(name)}</span>`;
      } else {
        prev.textContent = "🗺️ LAN NOC";
      }
    };

    const hydrate = (cfg) => {
      if (!cfg) return;
      card.querySelector("#v48-br-en").checked = !!cfg.enabled;
      card.querySelector("#v48-br-name").value = cfg.brandName || "";
      card.querySelector("#v48-br-sub").value = cfg.brandSubtitle || "";
      card.querySelector("#v48-br-hideicon").checked = cfg.hideDefaultIcon !== false;
      card.querySelector("#v48-br-rep").checked = cfg.applyToReports !== false;
      card.querySelector("#v48-br-pos").checked = cfg.applyToPosters !== false;
      card.querySelector("#v48-br-tv").checked = cfg.applyToWallboard !== false;
      updatePreview(cfg);
    };

    loadBranding().then(hydrate);

    ["v48-br-name", "v48-br-en", "v48-br-hideicon"].forEach((id) => {
      card.querySelector("#" + id)?.addEventListener("input", () => updatePreview(_branding));
      card.querySelector("#" + id)?.addEventListener("change", () => updatePreview(_branding));
    });

    card.querySelector("#v48-br-file")?.addEventListener("change", (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      if (file.size > 2 * 1024 * 1024) {
        card.querySelector("#v48-br-status").textContent = "Max 2 MB";
        return;
      }
      const fr = new FileReader();
      fr.onload = () => {
        pendingDataUrl = String(fr.result || "");
        card.querySelector("#v48-br-en").checked = true;
        card.querySelector("#v48-br-status").textContent = `${file.name} (${Math.round(file.size / 1024)} KB)`;
        updatePreview(_branding);
      };
      fr.readAsDataURL(file);
    });

    card.querySelector("#v48-br-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v48-br-status");
      st.textContent = t("v24Saving", "Saving…");
      try {
        const payload = {
          enabled: card.querySelector("#v48-br-en").checked,
          brandName: card.querySelector("#v48-br-name").value,
          brandSubtitle: card.querySelector("#v48-br-sub").value,
          hideDefaultIcon: card.querySelector("#v48-br-hideicon").checked,
          applyToReports: card.querySelector("#v48-br-rep").checked,
          applyToPosters: card.querySelector("#v48-br-pos").checked,
          applyToWallboard: card.querySelector("#v48-br-tv").checked,
        };
        if (pendingDataUrl) payload.logoDataUrl = pendingDataUrl;
        const res = await fetchJson("/api/v48/branding", { method: "POST", headers: adminHeaders(), body: JSON.stringify(payload) });
        pendingDataUrl = "";
        applyBrandingToDom(res);
        hydrate(res);
        st.textContent = t("v48SavedOk", "Saved ✓");
      } catch (err) {
        st.textContent = err.message;
      }
    });

    card.querySelector("#v48-br-rmlogo")?.addEventListener("click", async () => {
      pendingDataUrl = "";
      const res = await fetchJson("/api/v48/branding", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ removeLogo: true }) });
      applyBrandingToDom(res);
      hydrate(res);
    });

    card.querySelector("#v48-br-reset")?.addEventListener("click", async () => {
      pendingDataUrl = "";
      const res = await fetchJson("/api/v48/branding/reset", { method: "POST", headers: adminHeaders(), body: "{}" });
      applyBrandingToDom(res);
      hydrate(res);
      card.querySelector("#v48-br-status").textContent = t("v48BrandResetDone", "Reset to default ✓");
    });
  }

  // ── 2. Ticketing System API Integrations (Zendesk, Jira, Zoho, Zammad) ────

  function mountTicketingCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v48-ticketing-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v48-ticketing-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "rmm";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🎫 ${esc(t("v48TicketTitle", "Ticketing System Integrations (Zendesk / Jira / Zoho / Zammad)"))}</h3>
        <button type="button" class="btn xs" id="v48-tk-test">🔌 ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v48TicketDesc", "Auto-create, deduplicate, and auto-resolve helpdesk tickets from critical outages, SSL/Config Drift findings, and Automation Flows. Supports \${ENV:VAR} secrets."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkProv", "Provider"))}</span>
          <select id="v48-tk-prov">
            <option value="zendesk">Zendesk</option>
            <option value="jira">Jira Service Management</option>
            <option value="zoho">Zoho Desk</option>
            <option value="zammad">Zammad</option>
          </select>
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkUrl", "Base URL"))}</span>
          <input id="v48-tk-url" type="text" placeholder="https://company.zendesk.com" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkEmail", "Agent Email / User"))}</span>
          <input id="v48-tk-email" type="text" placeholder="noc@company.com" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkToken", "API Token"))}</span>
          <input id="v48-tk-tok" type="password" placeholder="••••••••" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkProj", "Project Key / Dept / Group"))}</span>
          <input id="v48-tk-proj" type="text" placeholder="NOC / Users / OrgID" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkPrio", "Default Priority"))}</span>
          <select id="v48-tk-prio">
            <option value="urgent">Urgent</option>
            <option value="high">High</option>
            <option value="normal">Normal</option>
            <option value="low">Low</option>
          </select>
        </label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-tk-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-tk-auto" checked /> ${esc(t("v48TkAutoCreate", "Auto-create on outage"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-tk-res" checked /> ${esc(t("v48TkAutoResolve", "Auto-resolve on recovery"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-tk-dedup" checked /> ${esc(t("v48TkDedup", "Deduplicate open tickets"))}</label>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:8px">
        <button type="button" class="btn xs primary" id="v48-tk-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v48-tk-new">＋ ${esc(t("v48TkCreateManual", "Create Ticket"))}</button>
        <span class="hint" id="v48-tk-status" style="font-size:11px"></span>
      </div>
      <div id="v48-tk-list" style="max-height:190px;overflow:auto;font-size:11.5px;border-top:1px solid var(--border);padding-top:6px"></div>
    `;
    grid.appendChild(card);

    const renderList = () => {
      const box = card.querySelector("#v48-tk-list");
      if (!box) return;
      if (!_tickets.length) {
        box.innerHTML = `<div class="hint">${esc(t("v48TkEmpty", "No tickets logged yet."))}</div>`;
        return;
      }
      box.innerHTML = _tickets.slice(0, 15).map((tk) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border)">
          <div style="min-width:0">
            <span class="badge" style="color:${tk.status === "open" ? "#f59e0b" : "#22c55e"}">${esc(tk.status)}</span>
            <b>${esc(tk.subject)}</b> ${tk.remoteId ? `<span class="hint">#${esc(tk.remoteId)}</span>` : ""}
            <div class="hint" style="font-size:10.5px">${esc(tk.provider)} · ${esc(tk.nodeIp || tk.source)} · ${esc(tk.note || "")}</div>
          </div>
          <div style="display:flex;gap:4px;flex-shrink:0">
            ${tk.remoteUrl ? `<a class="btn xs" href="${esc(tk.remoteUrl)}" target="_blank" rel="noopener">↗</a>` : ""}
            ${tk.status === "open" ? `<button type="button" class="btn xs v48-tk-resbtn" data-id="${esc(tk.id)}">✓</button>` : ""}
          </div>
        </div>
      `).join("");
      box.querySelectorAll(".v48-tk-resbtn").forEach((b) => {
        b.addEventListener("click", async () => {
          await fetchJson("/api/v48/ticketing/resolve", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
          await loadTickets();
        });
      });
    };

    const loadTickets = async () => {
      try {
        const res = await fetchJson("/api/v48/ticketing/tickets");
        _tickets = res.tickets || [];
        renderList();
      } catch (_) {}
    };

    fetchJson("/api/v48/ticketing/config").then((c) => {
      card.querySelector("#v48-tk-en").checked = !!c.enabled;
      card.querySelector("#v48-tk-prov").value = c.provider || "zendesk";
      card.querySelector("#v48-tk-url").value = c.baseUrl || "";
      card.querySelector("#v48-tk-email").value = c.email || "";
      card.querySelector("#v48-tk-tok").placeholder = c.apiTokenMasked || "API Token";
      card.querySelector("#v48-tk-proj").value = c.projectKey || "";
      card.querySelector("#v48-tk-prio").value = c.defaultPriority || "high";
      card.querySelector("#v48-tk-auto").checked = c.autoCreateOnOutage !== false;
      card.querySelector("#v48-tk-res").checked = c.autoResolveOnRecovery !== false;
      card.querySelector("#v48-tk-dedup").checked = c.deduplicateOpen !== false;
    }).catch(() => {});
    loadTickets();

    card.querySelector("#v48-tk-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v48-tk-status");
      try {
        await fetchJson("/api/v48/ticketing/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: card.querySelector("#v48-tk-en").checked,
            provider: card.querySelector("#v48-tk-prov").value,
            baseUrl: card.querySelector("#v48-tk-url").value,
            email: card.querySelector("#v48-tk-email").value,
            apiToken: card.querySelector("#v48-tk-tok").value,
            projectKey: card.querySelector("#v48-tk-proj").value,
            defaultPriority: card.querySelector("#v48-tk-prio").value,
            autoCreateOnOutage: card.querySelector("#v48-tk-auto").checked,
            autoResolveOnRecovery: card.querySelector("#v48-tk-res").checked,
            deduplicateOpen: card.querySelector("#v48-tk-dedup").checked,
          }),
        });
        st.textContent = t("v48SavedOk", "Saved ✓");
      } catch (e) { st.textContent = e.message; }
    });

    card.querySelector("#v48-tk-test")?.addEventListener("click", async () => {
      const st = card.querySelector("#v48-tk-status");
      st.textContent = "Testing…";
      try {
        const r = await fetchJson("/api/v48/ticketing/test", { method: "POST", headers: adminHeaders(), body: "{}" });
        st.textContent = `✓ ${r.provider}: ${r.identity}`;
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });

    card.querySelector("#v48-tk-new")?.addEventListener("click", async () => {
      const subj = window.prompt(t("v48TkPromptSubj", "Ticket subject:"), "LAN NOC Manual Incident");
      if (!subj) return;
      const desc = window.prompt(t("v48TkPromptDesc", "Description:"), "Created from LAN NOC Ticketing integration.") || "";
      await fetchJson("/api/v48/ticketing/create", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ subject: subj, description: desc, source: "manual" }) });
      await loadTickets();
    });
  }

  // ── 3. IT Glue MSP Documentation Integration ──────────────────────────────

  function mountItGlueCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v48-itglue-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v48-itglue-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "rmm";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>📘 ${esc(t("v48ItgTitle", "IT Glue MSP Documentation Sync"))}</h3>
        <button type="button" class="btn xs" id="v48-itg-test">🔌 ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v48ItgDesc", "Two-way / scheduled sync of discovered devices, IPs, MACs, serials, VLANs, SSL certificates, and topology snapshots into IT Glue Organizations & Flexible Assets with 1-click Device Inspector deep links."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48ItgRegion", "IT Glue Region"))}</span>
          <select id="v48-itg-reg">
            <option value="eu">EU (api.eu.itglue.com)</option>
            <option value="us">US (api.itglue.com)</option>
            <option value="au">AU (api.au.itglue.com)</option>
          </select>
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48ItgKey", "API Key"))}</span>
          <input id="v48-itg-key" type="password" placeholder="ITG.••••••••" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48ItgOrgId", "Organization ID"))}</span>
          <input id="v48-itg-org" type="text" placeholder="e.g. 1234567" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48ItgInterval", "Sync Interval (min)"))}</span>
          <input id="v48-itg-int" type="number" min="5" max="1440" value="60" />
        </label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-itg-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-itg-dev" checked /> ${esc(t("v48ItgDevices", "Devices"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-itg-vlan" checked /> VLANs</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-itg-ssl" checked /> SSL</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-itg-svg" checked /> Topology SVG</label>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v48-itg-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v48-itg-dry">👁️ ${esc(t("v48DryPreview", "Preview Sync"))}</button>
        <button type="button" class="btn xs" id="v48-itg-sync">🔄 ${esc(t("v48SyncNow", "Sync Now"))}</button>
        <span class="hint" id="v48-itg-status" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v48/itglue/config").then((c) => {
      card.querySelector("#v48-itg-en").checked = !!c.enabled;
      card.querySelector("#v48-itg-reg").value = c.region || "eu";
      card.querySelector("#v48-itg-key").placeholder = c.apiKeyMasked || "ITG.••••••••";
      card.querySelector("#v48-itg-org").value = c.organizationId || "";
      card.querySelector("#v48-itg-int").value = c.syncIntervalMin || 60;
      card.querySelector("#v48-itg-dev").checked = c.syncDevices !== false;
      card.querySelector("#v48-itg-vlan").checked = c.syncVlans !== false;
      card.querySelector("#v48-itg-ssl").checked = c.syncSsl !== false;
      card.querySelector("#v48-itg-svg").checked = c.syncTopologySvg !== false;
      if (c.lastSyncSummary) card.querySelector("#v48-itg-status").textContent = `${c.lastSyncSummary} (${c.linkedCount} linked)`;
    }).catch(() => {});

    fetchJson("/api/v48/itglue/links").then((r) => { _itglueLinks = r.links || {}; }).catch(() => {});

    card.querySelector("#v48-itg-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v48-itg-status");
      try {
        await fetchJson("/api/v48/itglue/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: card.querySelector("#v48-itg-en").checked,
            region: card.querySelector("#v48-itg-reg").value,
            apiKey: card.querySelector("#v48-itg-key").value,
            organizationId: card.querySelector("#v48-itg-org").value,
            syncIntervalMin: Number(card.querySelector("#v48-itg-int").value || 60),
            syncDevices: card.querySelector("#v48-itg-dev").checked,
            syncVlans: card.querySelector("#v48-itg-vlan").checked,
            syncSsl: card.querySelector("#v48-itg-ssl").checked,
            syncTopologySvg: card.querySelector("#v48-itg-svg").checked,
          }),
        });
        st.textContent = t("v48SavedOk", "Saved ✓");
      } catch (e) { st.textContent = e.message; }
    });

    card.querySelector("#v48-itg-test")?.addEventListener("click", async () => {
      const st = card.querySelector("#v48-itg-status");
      st.textContent = "Testing…";
      try {
        const r = await fetchJson("/api/v48/itglue/test", { method: "POST", headers: adminHeaders(), body: "{}" });
        st.textContent = `✓ Connected (${(r.organizations || []).length} orgs)`;
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });

    const doSync = async (dryRun) => {
      const st = card.querySelector("#v48-itg-status");
      st.textContent = dryRun ? "Previewing…" : "Syncing…";
      try {
        const r = await fetchJson("/api/v48/itglue/sync", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ dryRun }) });
        _itglueLinks = r.links || _itglueLinks;
        st.textContent = dryRun
          ? `Preview: ${r.deviceCount} devices · ${r.vlanCount} VLANs · ${r.sslCount} SSL`
          : `Synced ${r.syncedCount}/${r.deviceCount} devices${r.errors?.length ? ` (${r.errors.length} err)` : " ✓"}`;
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    };
    card.querySelector("#v48-itg-dry")?.addEventListener("click", () => doSync(true));
    card.querySelector("#v48-itg-sync")?.addEventListener("click", () => doSync(false));
  }

  function boot() {
    loadBranding();
    mountBrandingCard();
    mountTicketingCard();
    mountItGlueCard();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 180));
  } else {
    setTimeout(boot, 180);
  }

  window.LanMapV48 = {
    getBranding: () => _branding,
    loadBranding,
    getItGlueLink: (nodeId) => _itglueLinks[nodeId] || null,
    getOpenTicketsForNode: (nodeId, nodeIp) => _tickets.filter((tk) => tk.status === "open" && ((nodeId && tk.nodeId === nodeId) || (nodeIp && tk.nodeIp === nodeIp))),
  };
})();
