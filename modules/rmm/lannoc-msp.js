/* Z9 Control Center — MSP: white-label branding, ticketing integrations, built-in ticketing & PSA webhooks, config backups, report library & schedules, customer portals, SSO/passkeys & step-up policy.
 *
 * Merged from the release-numbered modules lannoc-v48.js, lannoc-v57.js, lannoc-v60.js.
 * Each section below is one self-contained module (its own scope), kept in its original load order. */

/* ═══ formerly lannoc-v48.js ═══ */
/* Z9 Control Center v4.8 — Phase 7 Enterprise Ticketing, White-Label Branding & MSP Documentation Bridges:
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
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) {
      // Server errors with an error_key are shown in the user's language.
      let msg = (j && (j.error || j.message)) || `HTTP ${r.status}`;
      if (j && j.error_key && window.LanMapI18n?.t) {
        msg = String(window.LanMapI18n.t(`ui.${j.error_key}`, msg)).replace(/\{(\w+)\}/g, (m, k) => (j.error_params && k in j.error_params ? String(j.error_params[k]) : m));
      }
      const err = new Error(msg);
      err.stepUpRequired = Boolean(j && j.step_up_required);
      throw err;
    }
    return j || {};
  }

  let _branding = null;
  let _tickets = [];

  // ── 1. Apply Company White-Label Branding across UI ───────────────────────

  const DEFAULT_LOGO_SVG = '<svg width="24" height="24" viewBox="0 0 512 512" style="flex-shrink:0;border-radius:5px" aria-hidden="true"><rect x="20" y="20" width="472" height="472" rx="112" fill="#0b1220" stroke="#1e293b" stroke-width="6"/><g fill="none" stroke="#22d3ee" stroke-width="24" stroke-linecap="round"><path d="M 98 328 A 174 174 0 0 1 324 96"/><path d="M 416 188 A 174 174 0 0 1 184 414"/></g><circle cx="378" cy="134" r="20" fill="#10b981"/><g fill="none" stroke="#ffffff" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"><path d="M 142 186 H 236 L 142 326 H 236"/><path d="M 358 228 A 42 42 0 1 0 316 270 H 358 V 228 A 42 42 0 0 0 316 186 M 358 228 V 284 A 42 42 0 0 1 316 326 H 284"/></g></svg>';

  function applyBrandingToDom(cfg) {
    _branding = cfg || null;
    const h1 = document.querySelector(".topbar h1, header h1");
    if (h1) {
      let slot = document.getElementById("lanmap-brand-slot");
      if (!slot) {
        slot = document.createElement("span");
        slot.id = "lanmap-brand-slot";
        slot.style.cssText = "display:inline-flex;align-items:center;gap:6px;vertical-align:middle;cursor:default";
        const first = h1.firstChild;
        if (first && first.nodeType === Node.TEXT_NODE) {
          slot.innerHTML = `${DEFAULT_LOGO_SVG}<span>Z9 CC</span>`;
          slot.title = "Z9 Control Center";
          h1.replaceChild(slot, first);
          h1.insertBefore(document.createTextNode(" "), slot.nextSibling);
        } else {
          slot.innerHTML = `${DEFAULT_LOGO_SVG}<span>Z9 CC</span>`;
          slot.title = "Z9 Control Center";
          h1.prepend(slot);
        }
      }
      if (cfg && cfg.enabled && (cfg.hasTopbarLogo || cfg.hasLogo || cfg.brandName)) {
        const name = cfg.brandName || "Z9 CC";
        const maxH = Math.max(16, Math.min(36, Number(cfg.topbarMaxHeightPx || 24)));
        const topUrl = cfg.topbarLogoUrl || cfg.logoUrl || "";
        const imgHtml = topUrl
          ? `<img src="${esc(topUrl)}" alt="${esc(name)}" style="max-height:${maxH}px;max-width:140px;width:auto;height:auto;object-fit:contain;border-radius:4px;vertical-align:middle;flex-shrink:0" />`
          : (cfg.hideDefaultIcon ? "" : DEFAULT_LOGO_SVG);
        slot.innerHTML = `${imgHtml}<span>${esc(name)}</span>`;
        slot.title = cfg.brandSubtitle ? `${name} — ${cfg.brandSubtitle}` : name;
        document.title = cfg.brandSubtitle ? `${name} — ${cfg.brandSubtitle}` : `${name} — Network Operations`;
        const favUrl = cfg.faviconLogoUrl || topUrl;
        if (favUrl) {
          let fav = document.querySelector("link[rel='icon'], link[rel='shortcut icon']");
          if (!fav) {
            fav = document.createElement("link");
            fav.rel = "icon";
            document.head.appendChild(fav);
          }
          fav.href = favUrl;
        }
      } else {
        slot.innerHTML = `${DEFAULT_LOGO_SVG}<span>Z9 CC</span>`;
        slot.title = "Z9 Control Center";
        document.title = "Z9 Control Center — Interactive Network Operations & Topology";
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
    card.dataset.v26Cat = "customization";
    const MINI_LOGO_SVG = `<svg width="14" height="14" viewBox="0 0 512 512" style="vertical-align:-2px;margin:0 2px;display:inline-block;border-radius:3px" aria-hidden="true"><rect x="20" y="20" width="472" height="472" rx="112" fill="#0b1220" stroke="#1e293b" stroke-width="8"/><g fill="none" stroke="#22d3ee" stroke-width="28" stroke-linecap="round"><path d="M 98 328 A 174 174 0 0 1 324 96"/><path d="M 416 188 A 174 174 0 0 1 184 414"/></g><circle cx="378" cy="134" r="22" fill="#10b981"/><g fill="none" stroke="#ffffff" stroke-width="34" stroke-linecap="round" stroke-linejoin="round"><path d="M 142 186 H 236 L 142 326 H 236"/><path d="M 358 228 A 42 42 0 1 0 316 270 H 358 V 228 A 42 42 0 0 0 316 186 M 358 228 V 284 A 42 42 0 0 1 316 326 H 284"/></g></svg>`;
    const swapLogo = (s) => esc(s).replace(/🗺️?/g, MINI_LOGO_SVG);
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🏢 ${esc(t("v48BrandTitle", "Company White-Label Branding"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v48-br-reset">↺ ${esc(t("v48BrandReset", "Reset to Default"))}</button>
          <button type="button" class="btn xs primary" id="v48-br-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint" style="margin:0 0 8px">${swapLogo(t("v48BrandDesc", "Upload your company logo (PNG, SVG, WebP, JPG, or ICO) and set a custom brand title to overwrite the default 🗺️ Z9 Control Center logo text, browser tab, reports, QR posters, and Wallboard TV header."))}</p>
      <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))">
        <div id="v48-br-preview" style="display:inline-flex;align-items:center;gap:6px;font-weight:700;font-size:14px">${DEFAULT_LOGO_SVG}<span>Z9 CC</span></div>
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
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:8px">
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:5px">
          <div style="font-size:11.5px;font-weight:700">1. ${esc(t("v48BrandSlotTop", "Topbar Logo"))}</div>
          <div class="hint" style="font-size:10.5px">${esc(t("v48BrandSlotTopHint", "Max 1 MB · ≤ 320×64 px (auto-capped at 140×36 px)"))}</div>
          <div id="v48-br-prev-top" style="min-height:28px;display:flex;align-items:center"></div>
          <div style="display:flex;gap:4px;flex-wrap:wrap">
            <label class="btn xs" style="cursor:pointer;display:inline-flex;align-items:center;gap:4px"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>${esc(t("v48BrandUploadShort", "Upload"))}<input id="v48-br-file-top" type="file" accept=".png,.svg,.webp,.jpg,.jpeg,image/*" style="display:none" /></label>
            <button type="button" class="btn xs" id="v48-br-rm-top" style="display:inline-flex;align-items:center"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg></button>
          </div>
        </div>
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:5px">
          <div style="font-size:11.5px;font-weight:700">2. ${esc(t("v48BrandSlotRep", "Reports & Posters"))}</div>
          <div class="hint" style="font-size:10.5px">${esc(t("v48BrandSlotRepHint", "Max 3 MB · High-res PDF, Post-Mortem & QR Poster"))}</div>
          <div id="v48-br-prev-rep" style="min-height:28px;display:flex;align-items:center"></div>
          <div style="display:flex;gap:4px;flex-wrap:wrap">
            <label class="btn xs" style="cursor:pointer;display:inline-flex;align-items:center;gap:4px"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>${esc(t("v48BrandUploadShort", "Upload"))}<input id="v48-br-file-rep" type="file" accept=".png,.svg,.webp,.jpg,.jpeg,image/*" style="display:none" /></label>
            <button type="button" class="btn xs" id="v48-br-rm-rep" style="display:inline-flex;align-items:center"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg></button>
          </div>
        </div>
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:5px">
          <div style="font-size:11.5px;font-weight:700">3. ${esc(t("v48BrandSlotFav", "Favicon / Icon"))}</div>
          <div class="hint" style="font-size:10.5px">${esc(t("v48BrandSlotFavHint", "Max 512 KB · Square 32×32–192×192 PNG/ICO/SVG"))}</div>
          <div id="v48-br-prev-fav" style="min-height:28px;display:flex;align-items:center"></div>
          <div style="display:flex;gap:4px;flex-wrap:wrap">
            <label class="btn xs" style="cursor:pointer;display:inline-flex;align-items:center;gap:4px"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>${esc(t("v48BrandUploadShort", "Upload"))}<input id="v48-br-file-fav" type="file" accept=".png,.svg,.ico,.webp,image/*" style="display:none" /></label>
            <button type="button" class="btn xs" id="v48-br-rm-fav" style="display:inline-flex;align-items:center"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg></button>
          </div>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-en" /> ${esc(t("v48BrandEnable", "Enable White-Label"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-hideicon" checked /> ${swapLogo(t("v48BrandHideIcon", "Replace 🗺️ icon"))}</label>
        <label style="display:inline-flex;align-items:center;gap:6px">${esc(t("v48BrandMaxH", "Topbar Height"))}: <input id="v48-br-maxh" type="range" min="16" max="36" value="24" style="width:76px" /> <span id="v48-br-maxh-val">24px</span></label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-rep" checked /> ${esc(t("v48BrandReports", "Executive & Post-Mortem Reports"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-pos" checked /> ${esc(t("v48BrandPosters", "Guest Wi-Fi QR Posters"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-tv" checked /> ${esc(t("v48BrandWallboard", "Wallboard TV Header"))}</label>
      </div>
    `;
    grid.appendChild(card);

    const pending = { topbar: "", report: "", favicon: "" };
    const updatePreview = (cfg) => {
      const prev = card.querySelector("#v48-br-preview");
      if (!prev) return;
      const en = card.querySelector("#v48-br-en")?.checked;
      const name = (card.querySelector("#v48-br-name")?.value || "").trim() || "Z9 CC";
      const sub = (card.querySelector("#v48-br-sub")?.value || "").trim();
      const hideIcon = card.querySelector("#v48-br-hideicon")?.checked;
      const maxH = Math.max(16, Math.min(36, Number(card.querySelector("#v48-br-maxh")?.value || 24)));
      const maxHLbl = card.querySelector("#v48-br-maxh-val");
      if (maxHLbl) maxHLbl.textContent = `${maxH}px`;
      const topSrc = pending.topbar || (cfg && cfg.hasTopbarLogo ? cfg.topbarLogoUrl : "");
      const repSrc = pending.report || (cfg && cfg.hasReportLogo ? cfg.reportLogoUrl : "");
      const favSrc = pending.favicon || (cfg && cfg.hasFaviconLogo ? cfg.faviconLogoUrl : "");
      if (topSrc || name !== "Z9 CC" || sub) {
        const icoHtml = topSrc
          ? `<img src="${esc(topSrc)}" style="max-height:${maxH}px;max-width:140px;object-fit:contain;border-radius:4px"/>`
          : (hideIcon ? "" : DEFAULT_LOGO_SVG);
        const subHtml = sub ? `<span class="hint" style="font-weight:400;font-size:11.5px;margin-left:4px">— ${esc(sub)}</span>` : "";
        prev.innerHTML = `${icoHtml}<span>${esc(name)}</span>${subHtml}`;
      } else {
        prev.innerHTML = `${DEFAULT_LOGO_SVG}<span>Z9 CC</span>`;
      }
      const pTop = card.querySelector("#v48-br-prev-top");
      const pRep = card.querySelector("#v48-br-prev-rep");
      const pFav = card.querySelector("#v48-br-prev-fav");
      if (pTop) pTop.innerHTML = topSrc ? `<img src="${esc(topSrc)}" style="max-height:24px;max-width:120px;object-fit:contain"/>` : `<span class="hint">—</span>`;
      if (pRep) pRep.innerHTML = repSrc ? `<img src="${esc(repSrc)}" style="max-height:32px;max-width:140px;object-fit:contain"/>` : `<span class="hint">${esc(t("v48BrandFallbackTop", "Uses Topbar Logo"))}</span>`;
      if (pFav) pFav.innerHTML = favSrc ? `<img src="${esc(favSrc)}" style="width:24px;height:24px;object-fit:contain"/>` : `<span class="hint">${esc(t("v48BrandFallbackTop", "Uses Topbar Logo"))}</span>`;
    };

    const hydrate = (cfg) => {
      if (!cfg) return;
      card.querySelector("#v48-br-en").checked = !!cfg.enabled;
      card.querySelector("#v48-br-name").value = cfg.brandName || "";
      card.querySelector("#v48-br-sub").value = cfg.brandSubtitle || "";
      card.querySelector("#v48-br-hideicon").checked = cfg.hideDefaultIcon !== false;
      card.querySelector("#v48-br-maxh").value = String(cfg.topbarMaxHeightPx || 24);
      card.querySelector("#v48-br-rep").checked = cfg.applyToReports !== false;
      card.querySelector("#v48-br-pos").checked = cfg.applyToPosters !== false;
      card.querySelector("#v48-br-tv").checked = cfg.applyToWallboard !== false;
      updatePreview(cfg);
    };

    loadBranding().then(hydrate);

    ["v48-br-name", "v48-br-sub", "v48-br-en", "v48-br-hideicon", "v48-br-maxh"].forEach((id) => {
      card.querySelector("#" + id)?.addEventListener("input", () => updatePreview(_branding));
      card.querySelector("#" + id)?.addEventListener("change", () => updatePreview(_branding));
    });

    const wireSlotUpload = (inputId, slot, maxBytes) => {
      card.querySelector("#" + inputId)?.addEventListener("change", (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        const st = card.querySelector("#v48-br-status");
        if (file.size > maxBytes) {
          st.textContent = `${slot}: max ${Math.round(maxBytes / 1024)} KB`;
          return;
        }
        const fr = new FileReader();
        fr.onload = () => {
          pending[slot] = String(fr.result || "");
          card.querySelector("#v48-br-en").checked = true;
          st.textContent = `${slot}: ${file.name} (${Math.round(file.size / 1024)} KB)`;
          updatePreview(_branding);
        };
        fr.readAsDataURL(file);
      });
    };
    wireSlotUpload("v48-br-file-top", "topbar", 1 * 1024 * 1024);
    wireSlotUpload("v48-br-file-rep", "report", 3 * 1024 * 1024);
    wireSlotUpload("v48-br-file-fav", "favicon", 512 * 1024);

    card.querySelector("#v48-br-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v48-br-status");
      st.textContent = t("v24Saving", "Saving…");
      try {
        const payload = {
          enabled: card.querySelector("#v48-br-en").checked,
          brandName: card.querySelector("#v48-br-name").value,
          brandSubtitle: card.querySelector("#v48-br-sub").value,
          hideDefaultIcon: card.querySelector("#v48-br-hideicon").checked,
          topbarMaxHeightPx: Number(card.querySelector("#v48-br-maxh").value || 24),
          applyToReports: card.querySelector("#v48-br-rep").checked,
          applyToPosters: card.querySelector("#v48-br-pos").checked,
          applyToWallboard: card.querySelector("#v48-br-tv").checked,
        };
        if (pending.topbar) payload.topbarLogoDataUrl = pending.topbar;
        if (pending.report) payload.reportLogoDataUrl = pending.report;
        if (pending.favicon) payload.faviconLogoDataUrl = pending.favicon;
        const res = await fetchJson("/api/v48/branding", { method: "POST", headers: adminHeaders(), body: JSON.stringify(payload) });
        pending.topbar = pending.report = pending.favicon = "";
        applyBrandingToDom(res);
        hydrate(res);
        st.textContent = t("v48SavedOk", "Saved ✓");
      } catch (err) {
        st.textContent = err.message;
      }
    });

    const wireSlotRm = (btnId, slot, key) => {
      card.querySelector("#" + btnId)?.addEventListener("click", async () => {
        pending[slot] = "";
        const res = await fetchJson("/api/v48/branding", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ [key]: true }) });
        applyBrandingToDom(res);
        hydrate(res);
      });
    };
    wireSlotRm("v48-br-rm-top", "topbar", "removeTopbarLogo");
    wireSlotRm("v48-br-rm-rep", "report", "removeReportLogo");
    wireSlotRm("v48-br-rm-fav", "favicon", "removeFaviconLogo");

    card.querySelector("#v48-br-reset")?.addEventListener("click", async () => {
      pending.topbar = pending.report = pending.favicon = "";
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
      <p class="hint" style="margin:0 0 8px">${esc(t("v48TicketDesc", "Opens a helpdesk ticket when the internet, a critical device or a monitored service goes down, and closes it when it is back. Automation flows can open tickets too. The token can be a secret such as ${ENV:VAR}."))}</p>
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
          const st = card.querySelector("#v48-tk-status");
          try {
            const r = await fetchJson("/api/v48/ticketing/resolve", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
            st.textContent = r.remote === false ? `⚠ ${t("v48TkRemoteOpen", "Closed here, but still open in the helpdesk.")} ${r.ticket?.note || ""}` : "";
          } catch (e) { st.textContent = `✕ ${e.message}`; }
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
      st.textContent = t("v24Testing", "Testing…");
      try {
        const r = await fetchJson("/api/v48/ticketing/test", { method: "POST", headers: adminHeaders(), body: "{}" });
        st.textContent = `✓ ${r.provider}: ${r.identity}`;
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });

    card.querySelector("#v48-tk-new")?.addEventListener("click", async () => {
      const subj = window.prompt(t("v48TkPromptSubj", "Ticket subject:"), "Z9 Control Center Manual Incident");
      if (!subj) return;
      const desc = window.prompt(t("v48TkPromptDesc", "Description:"), "Created from Z9 Control Center Ticketing integration.") || "";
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
      <p class="hint" style="margin:0 0 8px">${esc(t("v48ItgDesc", "Sends the devices on the map (name, IP, MAC and serial number) to one IT Glue organization as configurations, by hand or on a schedule. One way: nothing is read back from IT Glue."))}</p>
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
      if (c.lastSyncSummary) card.querySelector("#v48-itg-status").textContent = `${window.LanMapI18n?.formatTs?.(c.lastSyncAt) ?? c.lastSyncAt}: ${c.lastSyncSummary}`;
    }).catch(() => {});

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
          }),
        });
        st.textContent = t("v48SavedOk", "Saved ✓");
      } catch (e) { st.textContent = e.message; }
    });

    card.querySelector("#v48-itg-test")?.addEventListener("click", async () => {
      const st = card.querySelector("#v48-itg-status");
      st.textContent = t("v24Testing", "Testing…");
      try {
        const r = await fetchJson("/api/v48/itglue/test", { method: "POST", headers: adminHeaders(), body: "{}" });
        st.textContent = `✓ ${t("v28DnsConnected", "Connected")} (${(r.organizations || []).map((o) => o.name || o.id).slice(0, 3).join(", ")})`;
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });

    const doSync = async (dryRun) => {
      const st = card.querySelector("#v48-itg-status");
      st.textContent = t("v24Loading", "Loading…");
      try {
        const r = await fetchJson("/api/v48/itglue/sync", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ dryRun }) });
        st.textContent = dryRun
          ? t("v48ItgPreview", "Devices to send: {n}").replace("{n}", r.deviceCount)
          : `${r.ok ? "✓" : "⚠"} ${t("v48ItgSent", "Devices sent: {done} of {n}").replace("{done}", r.syncedCount).replace("{n}", r.deviceCount)}${r.errors?.length ? ` · ${r.errors[0]}` : ""}`;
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
    getOpenTicketsForNode: (nodeId, nodeIp) => _tickets.filter((tk) => tk.status === "open" && ((nodeId && tk.nodeId === nodeId) || (nodeIp && tk.nodeIp === nodeIp))),
  };
})();;

/* ═══ formerly lannoc-v57.js ═══ */
/* Z9 Control Center Phase 17 UI Module (lannoc-msp.js):
 * - 17.1 Built-In Ticketing Lite & Two-Way PSA Webhooks
 * - 17.2 Network Switch/Router Config Backup & Drift Detection
 * - 17.3 Per-Customer & Site-Specific Public / Password-Protected Status Pages
 * - 17.4 Local AI Root-Cause Correlator
 * - 17.5 Native macOS Rust RMM Agent Installer (launchd)
 * - 17.6 Active-Passive HA Failover Config & Health Probe
 * - 17.7 Single-User Top-Bar Feature Visibility + Dynamic Per-User-Group RBAC (Tabs, Scripts, Sidebar Panels, Settings Lock)
 * - 17.8 Unified Scheduled Reports Center (6 MSP/RMM Reports)
 */
(function () {
  "use strict";
  const ico = (name, sz = 14) => (window.LanMapUI?.icon?.(name, sz) || window.LanMapIcons?.svgIcon?.(name, sz) || "");

  const t = (k, fb) => {
    try {
      const fn = window.LanMapI18n && window.LanMapI18n.t;
      if (fn) {
        const res = fn(k, fb);
        if (res && res !== k) return res;
      }
    } catch (_) {}
    return fb || k;
  };
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  // A schedule's UTC run hour as a clock time in the user's own zone (Settings > My preferences), e.g. "09:00".
  function utcHourLocal(h) {
    const n = new Date();
    const d = new Date(Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate(), Number(h) || 0, 0, 0));
    return window.LanMapI18n?.formatTime ? window.LanMapI18n.formatTime(d, { second: undefined }) : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function activeGroupId() {
    try { return localStorage.getItem("lanmap_rmm_active_group") || "ugrp_admins"; } catch (_) { return "ugrp_admins"; }
  }

  function authHeaders(extra) {
    const h = Object.assign({ "Content-Type": "application/json", "X-LanMap-Rmm-Group": activeGroupId() }, extra || {});
    try {
      const tok = sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1") || "";
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function apiGet(url) {
    const r = await fetch(url, { headers: authHeaders() });
    return await r.json();
  }

  async function apiPost(url, body, headers) {
    const r = await fetch(url, { method: "POST", headers: headers || authHeaders(), body: JSON.stringify(body || {}) });
    const data = await r.json().catch(() => ({ ok: false, error: "HTTP " + r.status }));
    data._status = r.status;
    return data;
  }

  // -------------------------------------------------------------------------
  // 17.7 Top-Bar Visibility + Dynamic Per-Group RBAC Enforcement
  // -------------------------------------------------------------------------
  const TAB_MAP = [
    { id: "table",    el: "tab-table",    labelKey: "ui.p17TabTable",    fb: "Table" },
    { id: "rack",     el: "tab-rack",     labelKey: "ui.p17TabRack",     fb: "Rack" },
    { id: "ipam",     el: "tab-ipam",     labelKey: "ui.p17TabIpam",     fb: "IPAM" },
    { id: "zigbee",   el: "tab-zigbee",   labelKey: "ui.p17TabIot",      fb: "IoT" },
    { id: "services", el: "tab-services", labelKey: "ui.p17TabServices", fb: "Services" },
    { id: "campus",   el: "tab-campus",   labelKey: "ui.p17TabCampus",   fb: "Campus" },
    { id: "stats",    el: "tab-stats",    labelKey: "ui.p17TabStats",    fb: "Stats" },
    { id: "audit",    el: "tab-audit",    labelKey: "ui.p17TabAudit",    fb: "Audit" },
    { id: "rmm",      el: "tab-rmm",      labelKey: "ui.p17TabRmm",      fb: "RMM" },
    { id: "tools",    el: "tab-tools",    labelKey: "ui.p17TabTools",    fb: "Tools" },
  ];

  const SIDEBAR_PANELS = [
    { id: "diagnostics", fb: "Live Diagnostics (Ping/Port/DNS)", sel: "[data-panel='diagnostics']" },
    { id: "ansible",     fb: "Ansible & Ad-Hoc",                 sel: "[data-panel='ansible']" },
    { id: "docker",      fb: "Docker Containers",                sel: "[data-panel='docker']" },
    { id: "ups",         fb: "UPS / Power (NUT)",                sel: "[data-panel='ups']" },
    { id: "rmm_quick",   fb: "Z9 Control Center RMM Quick-Actions",        sel: "#v56-insp-rmm-box" },
    { id: "device_edit", fb: "Device Edit & Delete Controls",    sel: "#btn-del-node, #btn-rewire-from, [data-panel='device_edit']" },
  ];

  let _cachedVisibility = { hidden_tabs: [] };
  let _cachedGroups = [];

  function getActiveGroupObj() {
    const gid = activeGroupId();
    return _cachedGroups.find((g) => g.id === gid) || null;
  }

  function applyVisibilityAndRbac() {
    const hiddenGlobal = new Set((_cachedVisibility && _cachedVisibility.hidden_tabs) || []);
    const grp = getActiveGroupObj();
    const grpTabs = grp && Array.isArray(grp.visible_tabs) ? new Set(grp.visible_tabs) : null;
    const canSettings = !grp || grp.id === "ugrp_admins" || Boolean(grp.permissions && grp.permissions.settings_access);

    // 1. Apply tab visibility (Map is ALWAYS visible; Settings obeys canSettings only)
    for (const item of TAB_MAP) {
      const hidden = hiddenGlobal.has(item.id) || (grpTabs && !grpTabs.has(item.id));
      const btn = document.getElementById(item.el);
      if (btn) btn.style.display = hidden ? "none" : "";
      document.querySelectorAll(`[data-sidebar-tab="${item.id}"], [data-tab="${item.id}"]`).forEach((el) => {
        if (el.id !== "tab-map" && el.id !== "tab-settings") el.style.display = hidden ? "none" : "";
      });
    }
    const setBtn = document.getElementById("tab-settings");
    if (setBtn) setBtn.style.display = canSettings ? "" : "none";
    document.querySelectorAll('[data-sidebar-tab="settings"], [data-tab="settings"]').forEach((el) => {
      el.style.display = canSettings ? "" : "none";
    });
    // Redirect away from Settings if active group lost settings_access
    const setView = document.getElementById("settings-view");
    if (!canSettings && setView && !setView.classList.contains("hidden")) {
      const mapBtn = document.getElementById("tab-map");
      if (mapBtn) mapBtn.click();
    }

    // 2. Apply Device Inspector sidebar panel visibility per active group
    if (grp && Array.isArray(grp.sidebar_panels) && grp.id !== "ugrp_admins") {
      const allowedPanels = new Set(grp.sidebar_panels);
      for (const sp of SIDEBAR_PANELS) {
        document.querySelectorAll(sp.sel).forEach((el) => {
          el.style.display = allowedPanels.has(sp.id) ? "" : "none";
        });
      }
    }
  }

  async function refreshVisibilityAndGroups() {
    try {
      const [vRes, gRes] = await Promise.all([
        apiGet("/api/v57/ui-visibility").catch(() => ({ hidden_tabs: [] })),
        apiGet("/api/v56/rmm-agent/user-groups").catch(() => ({ groups: [] })),
      ]);
      if (vRes && Array.isArray(vRes.hidden_tabs)) _cachedVisibility = vRes;
      if (gRes && Array.isArray(gRes.groups)) _cachedGroups = gRes.groups;
      applyVisibilityAndRbac();
    } catch (_) {}
  }

  // -------------------------------------------------------------------------
  // Settings Cards: 17.7 Top-Bar Visibility, 17.6 HA Failover, 17.8 Reports Center
  // -------------------------------------------------------------------------
  function renderSettingsCards() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;

    // 1. Top-Bar & Sidebar Feature Visibility (Single-User)
    if (!document.getElementById("p17-ui-visibility-card")) {
      const card = document.createElement("div");
      card.className = "settings-card";
      card.id = "p17-ui-visibility-card";
      card.dataset.settingsCat = "customization";
      card.dataset.v26Cat = "customization";
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>${ico("layers", 15)} ${esc(t("ui.p17UiVisTitle", "Top-Bar & Sidebar Feature Visibility"))}</h2>
          <span class="badge ok">${esc(t("ui.p17UiVisBadge", "Map & Settings Locked ON"))}</span>
        </div>
        <p class="hint" style="margin:0 0 10px">${esc(t("ui.p17UiVisDesc", "Hide unused tabs from the top navigation bar and sidebar. Map and Settings always stay accessible in single-user mode."))}</p>
        <div id="p17-vis-checks" style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px"></div>
        <button type="button" class="btn primary sm" id="p17-vis-save">${esc(t("ui.p17SaveVis", "Save Visibility"))}</button>
        <span id="p17-vis-msg" class="hint" style="margin-left:8px"></span>`;
      grid.appendChild(card);

      const populate = () => {
        const box = document.getElementById("p17-vis-checks");
        if (!box) return;
        const hidden = new Set((_cachedVisibility && _cachedVisibility.hidden_tabs) || []);
        let mspOn = false;
        try { mspOn = localStorage.getItem("lanmap_show_msp_tab_v1") === "1"; } catch (_) {}
        box.innerHTML =
          `<label class="badge" style="opacity:.75"><input type="checkbox" checked disabled> ${esc(t("ui.p17MapLocked", "Map (locked)"))}</label>` +
          `<label class="badge" style="opacity:.75"><input type="checkbox" checked disabled> ${esc(t("ui.p17SettingsLocked", "Settings (locked)"))}</label>` +
          `<label class="badge" style="cursor:pointer"><input type="checkbox" id="p17-vis-msp" ${mspOn ? "checked" : ""}> ${esc(t("ui.v61TabMsp", "MSP"))}</label>` +
          TAB_MAP.map((it) =>
            `<label class="badge" style="cursor:pointer"><input type="checkbox" data-vis-tab="${it.id}" ${hidden.has(it.id) ? "" : "checked"}> ${esc(t(it.labelKey, it.fb))}</label>`
          ).join("");
        const mspCb = document.getElementById("p17-vis-msp");
        if (mspCb) {
          mspCb.addEventListener("change", () => {
            try { localStorage.setItem("lanmap_show_msp_tab_v1", mspCb.checked ? "1" : "0"); } catch (_) {}
            window._v61ApplyMspTabVisibility?.(mspCb.checked);
          });
        }
      };
      populate();
      document.getElementById("p17-vis-save").addEventListener("click", async () => {
        const hidden_tabs = [];
        document.querySelectorAll("#p17-vis-checks input[data-vis-tab]").forEach((cb) => {
          if (!cb.checked) hidden_tabs.push(cb.getAttribute("data-vis-tab"));
        });
        const res = await apiPost("/api/v57/ui-visibility", { hidden_tabs });
        const msg = document.getElementById("p17-vis-msg");
        if (res.ok) {
          _cachedVisibility = res;
          applyVisibilityAndRbac();
          if (msg) msg.textContent = t("ui.saved", "Saved!");
        } else if (msg) {
          msg.textContent = res.error || "Error";
        }
      });
    }

    // 2. Report library & schedules, inside "Automated Reports & Email" (one place for every report).
    const repCard = document.getElementById("settings-reports-card");
    if (repCard && !document.getElementById("p17-reports-center")) {
      document.getElementById("p17-reports-center-card")?.remove();
      const box = document.createElement("div");
      box.id = "p17-reports-center";
      box.style.cssText = "margin-top:12px;padding-top:10px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:8px";
      const groups = [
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
          ["patch_summary", t("ui.p17RptPatch", "Patch Summary (Missing / Needed / Critical)")],
          ["disk_smart_health", t("ui.p17RptDisk", "Disk Space, S.M.A.R.T. & Hardware Health")],
          ["security_encryption", t("ui.p17RptSec", "Security & Encryption Posture")],
          ["software_eol", t("ui.p17RptSw", "Software Inventory & OS EOL")],
          ["customer_exec_summary", t("ui.p17RptExec", "Per-Customer Monthly MSP Executive Summary")],
          ["rmm_audit_activity", t("ui.p17RptAudit", "RMM Audit & Remote Access Activity")],
          ["terminal_usage", t("v68RptTerminal", "Web Terminal Usage (last 30 days, with AI summaries)")],
        ]],
        [t("v69RptGrpOpen", "Open in the browser only (not for e-mail)"), [
          ["health_report", t("healthReportBtn", "Health Report")],
          ["binder", t("v43RepBinder", "Runbook Binder (PDF)")],
        ]],
      ];
      const openOnly = (rt) => rt === "health_report" || rt === "binder";
      const labelOf = Object.fromEntries(groups.flatMap(([, items]) => items));
      const isNet = (rt) => rt.startsWith("network_") || ["exec_report", "assets_csv", "compliance_pack"].includes(rt);
      box.innerHTML = `
        <div style="font-size:12.5px;font-weight:700">${esc(t("v69RptLibTitle", "Report library & schedules"))}</div>
        <p class="hint" style="margin:0;font-size:11.5px">${esc(t("v69RptLibHint", "Open any report now, or e-mail a set of reports on a schedule using the mail settings above. RMM reports can be limited to one customer; network reports always cover the whole network."))}</p>
        <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
          <select id="p17-rpt-type" class="btn sm" style="max-width:100%">
            ${groups.map(([g, items]) => `<optgroup label="${esc(g)}">${items.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("")}</optgroup>`).join("")}
          </select>
          <select id="p17-rpt-cust" class="btn sm"><option value="">${esc(t("v56MspAllCusts", "All Customers"))}</option></select>
          <button type="button" class="btn primary sm" id="p17-rpt-run-html">${esc(t("ui.p17RptOpenHtml", "Preview / Print PDF"))}</button>
          <button type="button" class="btn sm" id="p17-rpt-run-csv">${esc(t("ui.p17RptCsv", "Export CSV"))}</button>
        </div>
        <div id="p17-rpt-msg" class="hint" style="margin:0;font-size:11.5px"></div>
        <details id="p17-rpt-new">
          <summary style="cursor:pointer;font-size:12px">${esc(t("v69RptNewSched", "New e-mail schedule"))}</summary>
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px">
            <input id="p17-rpt-name" placeholder="${esc(t("ui.p17RptSchedName", "Schedule name (e.g. Weekly Patch Digest)"))}">
            <div id="p17-rpt-types" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:2px 10px;font-size:11.5px">
              ${groups.filter(([, items]) => !openOnly(items[0][0])).map(([g, items]) => `<div style="grid-column:1/-1;font-weight:600;margin-top:4px">${esc(g)}</div>` + items.map(([v, l]) => `<label class="check-row" style="margin:0"><input type="checkbox" value="${v}"> ${esc(l)}</label>`).join("")).join("")}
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
              <select id="p17-rpt-scust" class="btn sm"><option value="">${esc(t("v56MspAllCusts", "All Customers"))}</option></select>
            </div>
            <input id="p17-rpt-to" placeholder="${esc(t("v69RptTo", "Recipients (optional, comma-separated; default: the recipients above)"))}">
            <button type="button" class="btn sm primary" id="p17-rpt-save-sched" style="align-self:flex-start">${esc(t("ui.p17RptAddSched", "Add Schedule"))}</button>
          </div>
        </details>
        <div id="p17-rpt-sched-list" class="hint" style="margin:0"></div>`;
      const anchor = repCard.querySelector("#set-reports-msg");
      if (anchor) repCard.insertBefore(box, anchor); else repCard.appendChild(box);
      const msgEl = box.querySelector("#p17-rpt-msg");
      const say = (txt, bad) => { msgEl.textContent = txt ? (bad ? "❌ " : "✓ ") + txt : ""; };

      apiGet("/api/v56/rmm-agent/customers").then((r) => {
        const opts = (r.customers || []).map((c) => `<option value="${esc(c.id)}">${esc(c.name || c.id)}</option>`).join("");
        box.querySelectorAll("#p17-rpt-cust,#p17-rpt-scust").forEach((sel) => sel.insertAdjacentHTML("beforeend", opts));
      }).catch(() => {});
      const syncCust = () => {
        const rt = box.querySelector("#p17-rpt-type").value;
        box.querySelector("#p17-rpt-cust").disabled = isNet(rt) || openOnly(rt);
        box.querySelector("#p17-rpt-run-csv").disabled = (isNet(rt) && rt !== "assets_csv") || openOnly(rt);
      };
      box.querySelector("#p17-rpt-type").addEventListener("change", syncCust);
      syncCust();

      const loadScheds = async () => {
        const res = await apiGet("/api/v57/reports/schedules").catch(() => ({ schedules: [] }));
        const el = box.querySelector("#p17-rpt-sched-list");
        const arr = res.schedules || [];
        const freqLbl = { daily: t("v69FreqDaily", "Every day"), weekly: t("v69FreqWeekly", "Every week (from Monday)"), monthly: t("v69FreqMonthly", "Every month (from the 1st)") };
        el.innerHTML = arr.length
          ? arr.map((s) => `<div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;padding:6px 0;border-bottom:1px solid var(--border);font-size:11.5px">
              <span style="min-width:0"><b>${esc(s.name)}</b> · ${esc(freqLbl[s.frequency] || s.frequency)}, ${esc(String(s.run_hour))}:00 UTC (${esc(utcHourLocal(s.run_hour))} ${esc(t("v74YourTime", "your time"))})${s.customer_id ? ` · ${esc(s.customer_id)}` : ""}${(s.recipients || []).length ? ` · ${esc(s.recipients.join(", "))}` : ""}
                <br><span style="opacity:.8">${esc((s.report_types || []).map((x) => labelOf[x] || x).join(", "))}</span>
                ${s.last_run ? `<br><span class="v24-pill ${s.last_status === "sent" ? "ok" : "err"}" style="font-size:10px">${esc(s.last_status === "sent" ? t("v69LastSent", "Last sent") : t("v69LastFailed", "Last attempt failed"))} ${esc((window.LanMapI18n?.formatTs?.(s.last_run) ?? String(s.last_run).replace("T", " ").slice(0, 16)))}</span>${s.last_error ? ` <span style="opacity:.8">${esc(s.last_error)}</span>` : ""}` : ""}
              </span>
              <span style="display:flex;gap:4px;flex-shrink:0">
                <button type="button" class="btn xs" data-run-sched="${esc(s.id)}">${esc(t("v69SendNow", "Send now"))}</button>
                <button type="button" class="btn xs" data-del-sched="${esc(s.id)}" title="${esc(t("v56RmmDelete", "Delete"))}">✕</button>
              </span></div>`).join("")
          : esc(t("ui.p17NoScheds", "No report schedules configured yet."));
        el.querySelectorAll("[data-del-sched]").forEach((b) => b.addEventListener("click", async () => {
          await apiPost("/api/v57/reports/schedules/delete", { id: b.dataset.delSched });
          loadScheds();
        }));
        el.querySelectorAll("[data-run-sched]").forEach((b) => b.addEventListener("click", async () => {
          b.disabled = true;
          say(t("v69Sending", "Sending…"));
          const r = await apiPost("/api/v57/reports/schedules/run", { id: b.dataset.runSched });
          say(r.ok ? t("v69SentOk", "Sent.") : (r.error || "Error"), !r.ok);
          loadScheds();
        }));
      };
      loadScheds();

      const openNet = (rt) => {
        const map = {
          network_executive: "/api/reports/download?format=pdf&mode=executive", network_full: "/api/reports/download?format=pdf&mode=full",
          network_inventory: "/api/reports/download?format=pdf&mode=inventory", network_changes: "/api/reports/download?format=pdf&mode=changes",
          exec_report: "/api/v40/exec-report", assets_csv: "/api/v40/assets.csv", compliance_pack: "/api/v44/compliance-pack",
        };
        window.open(map[rt], "_blank", "noopener");
      };
      const runReport = async (fmt) => {
        const rt = box.querySelector("#p17-rpt-type").value;
        if (rt === "health_report") { document.getElementById("btn-health-report")?.click(); return; }
        if (rt === "binder") { window.LanMapV29?.openPrintableBinder ? window.LanMapV29.openPrintableBinder() : document.getElementById("btn-v29-binder")?.click(); return; }
        if (isNet(rt)) { openNet(rt); return; }
        say("");
        const r = await fetch("/api/v57/reports/generate", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({ report_type: rt, format: fmt, customer_id: box.querySelector("#p17-rpt-cust").value }),
        });
        if (!r.ok) { const j = await r.json().catch(() => ({})); say(j.error || `HTTP ${r.status}`, true); return; }
        if (fmt === "html") {
          const w = window.open("", "_blank");
          if (w) { w.document.write(await r.text()); w.document.close(); }
        } else {
          const a = document.createElement("a");
          a.href = URL.createObjectURL(await r.blob());
          a.download = `lannoc-${rt}.csv`;
          a.click();
        }
      };
      box.querySelector("#p17-rpt-run-html").addEventListener("click", () => runReport("html"));
      box.querySelector("#p17-rpt-run-csv").addEventListener("click", () => runReport("csv"));
      const hourIn = box.querySelector("#p17-rpt-hour");
      const showLocalHour = () => {
        const el = box.querySelector("#p17-rpt-hour-local");
        if (el) el.textContent = `= ${utcHourLocal(hourIn.value)} ${t("v74YourTime", "your time")}`;
      };
      hourIn?.addEventListener("input", showLocalHour);
      showLocalHour();
      box.querySelector("#p17-rpt-save-sched").addEventListener("click", async () => {
        const types = [...box.querySelectorAll("#p17-rpt-types input:checked")].map((c) => c.value);
        if (!types.length) { say(t("v69PickReport", "Pick at least one report."), true); return; }
        const res = await apiPost("/api/v57/reports/schedules/save", {
          name: (box.querySelector("#p17-rpt-name").value || "").trim() || t("v69DefSchedName", "Scheduled reports"),
          report_types: types,
          frequency: box.querySelector("#p17-rpt-freq").value,
          run_hour: parseInt(box.querySelector("#p17-rpt-hour").value || "7", 10),
          customer_id: box.querySelector("#p17-rpt-scust").value,
          recipients: box.querySelector("#p17-rpt-to").value,
          enabled: true,
        });
        if (!res.ok) { say(res.error || "Error", true); return; }
        say(t("v69SchedSaved", "Schedule saved. The first e-mail goes out in the next period; use Send now to try it."));
        box.querySelector("#p17-rpt-name").value = "";
        box.querySelectorAll("#p17-rpt-types input").forEach((c) => { c.checked = false; });
        box.querySelector("#p17-rpt-new").open = false;
        loadScheds();
      });
    }

    // 3. Active-Passive HA Failover Card (17.6)
    if (!document.getElementById("p17-ha-card")) {
      const card = document.createElement("div");
      card.className = "settings-card";
      card.id = "p17-ha-card";
      card.dataset.settingsCat = "backups";
      card.dataset.v26Cat = "backups";
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>${ico("refresh", 15)} ${esc(t("ui.p17HaTitle", "Active-Passive HA Failover"))}</h2>
          <span class="badge">${esc(t("ui.p17HaBadge", "Agent Failover"))}</span>
        </div>
        <p class="hint" style="margin:0 0 8px">${esc(t("ui.p17HaDesc", "Enter the main server and its standby servers. Agents that you install after saving move to a standby server by themselves when the main one does not answer; agents installed earlier need a new install."))}</p>
        <div class="hint" style="margin:0 0 10px;padding:8px 10px;border-radius:8px;border:1px solid var(--border);background:var(--panel2);font-size:11.5px;line-height:1.45">
          <strong>${esc(t("ui.p17HaSyncNoteTitle", "Real-Time Data Sync Note:"))}</strong> ${esc(t("ui.p17HaSyncNoteBody", "The first part of this card only tells the agents which server to try next. The map, the endpoints and the tickets reach the standby server as a copy: sent automatically, or downloaded here and loaded there. Settings and users are not in it. The copy holds the keys that sign commands to the endpoints, so keep it safe."))}
        </div>
        <div style="display:grid;gap:6px;margin-bottom:8px">
          <input id="p17-ha-primary" placeholder="${esc(t("haPrimaryPh", "Primary server"))}: https://noc-primary.example.com">
          <input id="p17-ha-standby" placeholder="${esc(t("haStandbyPh", "Standby servers, separated by commas"))}: https://noc-dr.example.com">
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <button type="button" class="btn primary sm" id="p17-ha-save">${esc(t("ui.save", "Save"))}</button>
          <button type="button" class="btn sm" id="p17-ha-probe">${esc(t("ui.p17HaProbe", "Probe HA Peers"))}</button>
          <button type="button" class="btn sm" id="p17-ha-copy">${esc(t("p17HaExportSnap", "Download a copy"))}</button>
          <button type="button" class="btn sm" id="p17-ha-load">${esc(t("haLoad", "Load a copy"))}</button>
          <input type="file" id="p17-ha-file" accept=".json,application/json" hidden>
          <span id="p17-ha-status" class="hint"></span>
        </div>
        <div style="margin-top:10px;padding-top:10px;border-top:1px solid var(--border);display:grid;gap:6px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <label style="display:inline-flex;align-items:center;gap:6px;font-size:12px"><input type="checkbox" id="p17-ha-sched-en"> ${esc(t("haSyncOn", "Send a copy to the standby server automatically"))}</label>
            <span id="p17-ha-sync-age" class="hint" style="font-size:11.5px"></span>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr 90px;gap:6px">
            <input id="p17-ha-sync-peer" placeholder="https://standby.example.com">
            <input id="p17-ha-sync-secret" type="password" placeholder="${esc(t("haSyncSecret", "Shared secret, the same on both servers, at least 12 characters"))}">
            <input id="p17-ha-sync-int" type="number" min="1" max="1440" value="15" title="${esc(t("v48ItgInterval", "Sync Interval (min)"))}" aria-label="${esc(t("v48ItgInterval", "Sync Interval (min)"))}">
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <button type="button" class="btn sm" id="p17-ha-sync-save">${esc(t("ui.save", "Save"))}</button>
            <button type="button" class="btn sm primary" id="p17-ha-sync-now">${esc(t("v69SendNow", "Send now"))}</button>
          </div>
        </div>`;
      grid.appendChild(card);
      const loadSyncCfg = () => apiGet("/api/v63/ha/sync-config").then((sc) => {
        if (!sc || !sc.ok) return;
        document.getElementById("p17-ha-sched-en").checked = Boolean(sc.enabled);
        document.getElementById("p17-ha-sync-peer").value = sc.peer_url || "";
        document.getElementById("p17-ha-sync-int").value = String(sc.interval_min || 15);
        document.getElementById("p17-ha-sync-secret").value = sc.shared_secret_set ? "__KEEP__" : "";
        const ageEl = document.getElementById("p17-ha-sync-age");
        if (ageEl) {
          const parts = [];
          if (sc.last_pushed_at) parts.push(`↑ ${sc.last_pushed_at.slice(0, 19).replace("T", " ")}`);
          if (sc.last_received_at) parts.push(`↓ ${sc.last_received_at.slice(0, 19).replace("T", " ")}`);
          if (sc.last_sync_age_sec != null) parts.push(`${Math.floor(sc.last_sync_age_sec / 60)}m`);
          if (sc.last_error) parts.push(`⚠ ${sc.last_error}`);
          ageEl.textContent = parts.join(" · ");
        }
      }).catch(() => {});
      loadSyncCfg();
      const haConfirmed = async (url, body) => {
        const headers = await window.LanMapCore.stepUpHeaders(t("ui.p17HaTitle", "Active-Passive HA Failover"));
        return headers ? apiPost(url, body, headers) : null;
      };
      document.getElementById("p17-ha-sync-save")?.addEventListener("click", async () => {
        const res = await haConfirmed("/api/v63/ha/sync-config", {
          enabled: Boolean(document.getElementById("p17-ha-sched-en").checked),
          peer_url: document.getElementById("p17-ha-sync-peer").value.trim(),
          shared_secret: document.getElementById("p17-ha-sync-secret").value.trim(),
          interval_min: Number(document.getElementById("p17-ha-sync-int").value || 15),
        });
        if (!res) return;
        document.getElementById("p17-ha-status").textContent = res.ok ? t("ui.saved", "Saved!") : window.LanMapCore.serverText(res.error_key, res.error || "Error", res.error_params);
        if (res.ok) loadSyncCfg();
      });
      document.getElementById("p17-ha-sync-now")?.addEventListener("click", async () => {
        const st = document.getElementById("p17-ha-status");
        st.textContent = "…";
        const res = await haConfirmed("/api/v63/ha/push-now", {});
        st.textContent = !res ? "" : res.ok ? t("v69SentOk", "Sent.") : window.LanMapCore.serverText(res.error_key, res.error || "Error", res.error_params);
        loadSyncCfg();
      });
      apiGet("/api/v57/ha/config").then((res) => {
        if (res && res.ha) {
          document.getElementById("p17-ha-primary").value = res.ha.primary_url || "";
          document.getElementById("p17-ha-standby").value = (res.ha.standby_urls || []).join(", ");
        }
      }).catch(() => {});
      document.getElementById("p17-ha-save").addEventListener("click", async () => {
        const res = await apiPost("/api/v57/ha/config", {
          enabled: true,
          primary_url: document.getElementById("p17-ha-primary").value.trim(),
          standby_urls: document.getElementById("p17-ha-standby").value.trim(),
        });
        document.getElementById("p17-ha-status").textContent = res.ok ? t("ui.saved", "Saved!") : window.LanMapCore.serverText(res.error_key, res.error || "Error", res.error_params);
      });
      document.getElementById("p17-ha-probe").addEventListener("click", async () => {
        const st = document.getElementById("p17-ha-status");
        st.textContent = "…";
        const res = await apiPost("/api/v57/ha/probe", {});
        const peers = res.peers || {};
        st.textContent = Object.keys(peers).map((u) => `${u}: ${peers[u].online ? `${t("v56OnlineLbl", "Online")} (${peers[u].latency_ms} ms)` : t("v56OfflineLbl", "Offline")}`).join(" | ") || t("v74DcMdmNone", "None");
      });
      // The copy holds everything, also the keys that sign commands: an administrator confirms both ways (lannoc_ha_snapshot.py).
      const core = window.LanMapCore;
      const status = (msg) => { document.getElementById("p17-ha-status").textContent = msg; };
      document.getElementById("p17-ha-copy").addEventListener("click", async (ev) => {
        try {
          const headers = await core.stepUpHeaders(ev.target.textContent);
          if (!headers) return;
          const copy = await core.fetchJson("/api/v63/ha/sync-snapshot", { headers });
          core.saveFile(`z9-standby-copy-${copy.generated_at.slice(0, 10)}.json`, new Blob([JSON.stringify(copy)], { type: "application/json" }));
        } catch (e) { status(e.message); }
      });
      document.getElementById("p17-ha-load").addEventListener("click", () => document.getElementById("p17-ha-file").click());
      document.getElementById("p17-ha-file").addEventListener("change", async (ev) => {
        const file = ev.target.files?.[0];
        ev.target.value = "";
        if (!file) return;
        const label = t("haLoad", "Load a copy");
        try {
          let copy = null;
          try { copy = JSON.parse(await file.text()); } catch (_) {}
          if (!copy?.files) throw new Error(t("v63ErrHaFile", "This is no copy from a Z9 server."));
          const when = window.LanMapI18n?.formatTs?.(copy.generated_at) ?? copy.generated_at;
          if (!(await window.LanMapUI.confirm(core.t("haLoadQ", "Replace the map, endpoints, tickets and golden templates of this server with the copy from {date}?", { date: when }), { title: label, confirmText: label, cancelText: t("v64CmdCancel", "Cancel"), danger: true }))) return;
          const headers = await core.stepUpHeaders(label);
          if (!headers) return;
          await core.postJson("/api/v63/ha/sync-snapshot", copy, headers);
          window.location.reload();
        } catch (e) { status(e.message); }
      });
    }

    // 4. Checkmk REST API v1 Integration Card (Phase 19.1)
    if (!document.getElementById("p19-checkmk-card")) {
      const core = window.LanMapCore;
      const card = document.createElement("div");
      card.className = "settings-card";
      card.id = "p19-checkmk-card";
      card.dataset.settingsCat = "telemetry";
      card.dataset.v26Cat = "telemetry";
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>${ico("activity", 15)} ${esc(t("ui.p19CmkTitle", "Checkmk REST API v1"))}</h2>
          <span class="badge" id="p19-cmk-badge">${esc(t("ui.p19CmkBadge", "Monitoring"))}</span>
        </div>
        <p class="hint" style="margin:0 0 8px">${esc(t("ui.p19CmkDesc", "Connect to Checkmk Raw / Enterprise / Cloud using an Automation User to sync hosts, live OK/WARN/CRIT service states, acknowledge problems, and schedule downtimes."))}</p>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px">
          <input id="p19-cmk-url" placeholder="https://cmk.example.com">
          <input id="p19-cmk-site" placeholder="${esc(t("ui.p19CmkSitePh", "Site name (e.g. prod)"))}">
          <input id="p19-cmk-user" placeholder="${esc(t("ui.p19CmkUserPh", "Automation user (e.g. automation)"))}">
          <input id="p19-cmk-sec" type="password" placeholder="${esc(t("ui.p19CmkSecPh", "Automation secret"))}">
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
          <label class="badge" style="cursor:pointer"><input type="checkbox" id="p19-cmk-en"> ${esc(t("ui.v48Enabled", "Enabled"))}</label>
          <label class="badge" style="cursor:pointer"><input type="checkbox" id="p19-cmk-insec"> ${esc(t("ui.p19CmkSkipTls", "Skip TLS verify"))}</label>
          <button type="button" class="btn primary sm" id="p19-cmk-save">${esc(t("ui.v24SaveBtn", "Save"))}</button>
          <button type="button" class="btn sm" id="p19-cmk-test">${esc(t("ui.v48TestConn", "Test Connection"))}</button>
          <span id="p19-cmk-msg" class="hint"></span>
        </div>
        <div id="p19-cmk-problems" class="hint"></div>`;
      grid.appendChild(card);

      const el = (id) => document.getElementById(id);
      const say = (text) => { el("p19-cmk-msg").textContent = text; };
      const showCmk = (res) => {
        const c = res.counts || {}, box = el("p19-cmk-problems");
        const names = { DOWN: t("ui.offlineWord", "Offline"), UNREACH: t("ui.offlineWord", "Offline"), CRIT: t("ui.v28SevCrit", "Critical"), WARN: t("ui.v28SevWarn", "Warning"), UNKNOWN: t("ui.v69StUnknown", "Unknown") };
        el("p19-cmk-badge").textContent = core.t("cmkCounts", "Hosts: {hosts} ({down} down) · critical: {crit} · warning: {warn}", c);
        const rows = (res.problems || []).slice(0, 12);
        box.innerHTML = rows.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border)">
            <span style="min-width:0;overflow-wrap:anywhere;${p.acknowledged || p.in_downtime ? "opacity:.6" : ""}"><b style="color:${["DOWN", "CRIT"].includes(p.state_label) ? "#ef4444" : "#f59e0b"}">${esc(names[p.state_label] || p.state_label)}</b> ${esc(p.host_name)}${p.service ? ` / ${esc(p.service)}` : ""}</span>
            <span style="display:flex;gap:4px;flex-shrink:0" data-cmk-host="${esc(p.host_name)}" data-cmk-svc="${esc(p.service)}">
              ${p.acknowledged ? "" : `<button type="button" class="btn xs" data-cmk-do="acknowledge">${esc(t("ui.p19CmkAck", "Ack"))}</button>`}
              ${p.in_downtime ? "" : `<button type="button" class="btn xs" data-cmk-do="downtime">${esc(t("ui.p19CmkDowntime", "1h Downtime"))}</button>`}
            </span>
          </div>`).join("") || esc(t("ui.p19CmkNoProbs", "No active Checkmk problems."));
        const more = (res.problem_total || 0) - rows.length;
        if (more > 0) box.insertAdjacentHTML("beforeend", `<div style="padding-top:4px">${esc(core.t("listMore", "+{n} more", { n: more }))}</div>`);
        box.querySelectorAll("[data-cmk-do]").forEach((b) => b.addEventListener("click", async () => {
          b.disabled = true;
          const at = b.parentElement.dataset;
          try {
            await core.postJson(`/api/v59/checkmk/${b.dataset.cmkDo}`, { host_name: at.cmkHost, service: at.cmkSvc, duration_min: 60 });
            setTimeout(loadCmk, 1500);  // Checkmk needs a moment before its lists show it
          } catch (e) { b.disabled = false; core.toast(e.message, "err"); }
        }));
      };
      const loadCmk = async () => {
        try {
          const res = await core.fetchJson("/api/v59/checkmk/status", { headers: core.rmmHeaders() });
          const c = res.config || {};
          for (const [id, v] of [["url", c.url], ["site", c.site], ["user", c.username]]) if (document.activeElement !== el(`p19-cmk-${id}`)) el(`p19-cmk-${id}`).value = v || "";
          el("p19-cmk-en").checked = Boolean(c.enabled);
          el("p19-cmk-insec").checked = Boolean(c.insecure);
          if (res.enabled && res.ok) showCmk(res);
          else {
            el("p19-cmk-badge").textContent = t("ui.p19CmkBadge", "Monitoring");
            el("p19-cmk-problems").textContent = res.ok ? "" : core.errorText(res);
          }
        } catch (e) { el("p19-cmk-problems").textContent = e.message; }
      };
      const form = () => ({ enabled: el("p19-cmk-en").checked, url: el("p19-cmk-url").value.trim(), site: el("p19-cmk-site").value.trim(), username: el("p19-cmk-user").value.trim(), secret: el("p19-cmk-sec").value.trim(), insecure: el("p19-cmk-insec").checked });
      loadCmk();
      el("p19-cmk-save").addEventListener("click", async () => {
        try {
          await core.postJson("/api/v59/checkmk/config", form());
          el("p19-cmk-sec").value = "";
          say(t("ui.v24SavedOk", "✓ Saved."));
          loadCmk();
        } catch (e) { say(e.message); }
      });
      el("p19-cmk-test").addEventListener("click", async () => {
        say(t("ui.v24Loading", "Loading…"));
        try {
          const res = await core.postJson("/api/v59/checkmk/test", form());
          say(core.t("cmkTestOk", "Connected to Checkmk {version}. Hosts: {n}", { version: res.version, n: res.host_count }));
        } catch (e) { say(e.message); }
      });
    }
  }

  // Expose helper for other modules & dynamic refresh
  window.LanMapV57 = {
    refreshVisibilityAndGroups,
    applyVisibilityAndRbac,
    renderSettingsCards,
  };

  function boot() {
    refreshVisibilityAndGroups();
    renderSettingsCards();
    const obs = new MutationObserver(() => {
      renderSettingsCards();
      applyVisibilityAndRbac();
    });
    const sv = document.getElementById("settings-view");
    if (sv) obs.observe(sv, { attributes: true, attributeFilter: ["class"] });
    const insp = document.getElementById("insp-body");
    if (insp) obs.observe(insp, { childList: true, subtree: true });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();;

/* ═══ formerly lannoc-v60.js ═══ */
/* Z9 Control Center v6.0 — Phase 19.13-19.24 UI
 * - 19.13 Customer Self-Service Portals (Settings -> MSP & RMM)
 * - 19.14 SSO / OIDC / SAML 2.0 + Hardware Passkeys (WebAuthn / YubiKey) + RMM Destructive-Task Step-Up Policy (Settings -> Security)
 * - 19.15 Hardware Warranty & Lifecycle Tracker (Dell / HP / Lenovo Serial Lookup + Manual Entry in RMM)
 * - 19.16-19.23 Enterprise Ops & Security Modal (Runbook Wiki, Port-Exposure Drift, Time-Machine Diff, Cable QR Labels, Floorplan Walls RF, Ask My Network NL Search with Language Notice, ntfy/Gotify Push, Packet Storm Detection)
 * - 19.24 Microsoft Intune (Graph API) & Omnissa Workspace ONE UEM Opt-In Connectors (Settings -> MSP & RMM)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ico = (name, sz = 14) => (window.LanMapUI?.icon?.(name, sz) || window.LanMapIcons?.svgIcon?.(name, sz) || "");
  const toast = (msg, kind = "info") => (window.LanMapUI?.toast ? window.LanMapUI.toast(msg, kind) : console.log(msg));
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const fill = (s, vars) => String(s).replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m));

  function authHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      if (window.LanMapAuth?.getHeaders) Object.assign(h, window.LanMapAuth.getHeaders());
      const tok =
        sessionStorage.getItem("lanmap_auth_token_v1") ||
        localStorage.getItem("lanmap_admin_token_v1") ||
        sessionStorage.getItem("lanmap_admin_token") ||
        localStorage.getItem("lanmap_admin_token") ||
        "";
      if (tok) {
        h["X-LanMap-Token"] = tok;
        h["X-Admin-Token"] = tok;
      }
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts = {}) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) {
      // Server errors with an error_key are shown in the user's language.
      let msg = (j && (j.error || j.message)) || `HTTP ${r.status}`;
      if (j && j.error_key && window.LanMapI18n?.t) {
        msg = String(window.LanMapI18n.t(`ui.${j.error_key}`, msg)).replace(/\{(\w+)\}/g, (m, k) => (j.error_params && k in j.error_params ? String(j.error_params[k]) : m));
      }
      const err = new Error(msg);
      err.stepUpRequired = Boolean(j && j.step_up_required);
      throw err;
    }
    return j || {};
  }

  function ensureSettingsCard(id, cat) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return null;
    let card = document.getElementById(id);
    if (!card) {
      card = document.createElement("div");
      card.id = id;
      card.className = "settings-card";
      card.dataset.v26Cat = cat;
      card.dataset.settingsCat = cat;
      grid.appendChild(card);
    }
    return card;
  }

  // ── 19.14 Step-Up Confirmation (PIN / YubiKey Passkey / SSO) Card ─────────
  // The server asks for a fresh confirmation before it changes who can confirm. null: the user gave up.
  async function postConfirmed(url, body, label) {
    if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(label, url))) return null;
    const tok = window.getRmmStepUpToken?.() || "";
    return fetchJson(url, { method: "POST", headers: { ...authHeaders(), ...(tok ? { "X-LanMap-StepUp-Token": tok } : {}) }, body: JSON.stringify(body) });
  }

  const askDelete = (name) => window.LanMapUI.confirm(fill(t("v90DelQ", "Delete {name}?"), { name }), { danger: true });

  async function renderStepUpPolicyCard() {
    const card = ensureSettingsCard("settings-v60-stepup-card", "security");
    if (!card) return;
    try {
      const { policy } = await fetchJson("/api/v60/stepup/policy");
      const p = policy || {};
      const acts = p.actions || {};
      const actRow = (k, i18nKey, fb) => `<label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" class="v60-su-act" data-act="${k}" ${acts[k] !== false ? "checked" : ""} /> ${esc(t(i18nKey, fb))}</label>`;
      card.innerHTML = `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${ico("key", 15)} ${esc(t("v60StepUpTitle", "RMM Destructive-Task Step-Up Confirmation & Passkeys / SSO"))}</h2>
          <span class="badge ok">${(p.passkeys || []).length} ${esc(t("v60SuPasskeysBadge", "Passkey(s)"))}</span>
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
        ${(p.passkeys || []).length ? `<div style="display:flex;gap:6px;flex-wrap:wrap">${(p.passkeys || []).map((pk) => `<span class="badge">${esc(pk.label)}${pk.public_key ? ` <span class="hint" style="font-size:10.5px">${esc(pk.rp_id || "")}</span>` : ` <span style="color:var(--danger,#ef4444);font-size:10.5px">(${esc(t("v87PkNeedsReReg", "remove and register again"))})</span>`} <button type="button" class="btn xs" data-pk-del="${esc(pk.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}" style="padding:0 4px;margin-left:4px">✕</button></span>`).join("")}</div>` : ""}
        <div class="hint" style="margin:2px 0 0;font-size:11px">${esc(t("v87PkHint", "A registered passkey or YubiKey can confirm Step-Up instead of the Admin PIN: touch the key when asked. It works on the address it was registered on, over HTTPS (or on localhost)."))}</div>
      `;
      card.querySelector("#v60-su-save")?.addEventListener("click", async () => {
        try {
          const actions = {};
          card.querySelectorAll(".v60-su-act").forEach((cb) => { actions[cb.dataset.act] = Boolean(cb.checked); });
          const done = await postConfirmed("/api/v60/stepup/policy", {
            allow_pin: card.querySelector("#v60-su-pin")?.checked,
            allow_sso: card.querySelector("#v60-su-sso")?.checked,
            allow_passkey: card.querySelector("#v60-su-pk")?.checked,
            actions,
          }, t("v60StepUpTitle", "RMM Destructive-Task Step-Up Confirmation & Passkeys / SSO"));
          if (!done) return;
          toast(t("v87SuPolicySaved", "Step-Up confirmation policy saved"), "ok");
          renderStepUpPolicyCard();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#v60-pk-reg")?.addEventListener("click", async () => {
        const lbl = card.querySelector("#v60-pk-lbl")?.value?.trim() || t("v60SuPasskeyWebAuthn", "Hardware Passkey / YubiKey (WebAuthn)");
        if (!(window.PublicKeyCredential && navigator.credentials && window.isSecureContext)) {
          toast(t("v87PkErrInsecure", "Passkeys need HTTPS (or localhost). Open Z9 Control Center over HTTPS to register or use a YubiKey."), "err");
          return;
        }
        const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
        const unb64u = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), (c) => c.charCodeAt(0));
        try {
          if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(t("v60SuPkRegBtn", "Register Passkey / YubiKey")))) return;
          const ch = await fetchJson("/api/v60/stepup/challenge", { headers: authHeaders() });
          const existing = (p.passkeys || []).filter((pk) => pk.public_key && pk.rp_id === window.location.hostname);
          const cred = await navigator.credentials.create({
            publicKey: {
              challenge: unb64u(ch.challenge),
              rp: { name: "Z9 Control Center", id: window.location.hostname },
              user: { id: crypto.getRandomValues(new Uint8Array(16)), name: "admin", displayName: lbl },
              // ES256 (YubiKeys, most passkeys), EdDSA, RS256 (Windows Hello)
              pubKeyCredParams: [{ alg: -7, type: "public-key" }, { alg: -8, type: "public-key" }, { alg: -257, type: "public-key" }],
              excludeCredentials: existing.map((pk) => ({ type: "public-key", id: unb64u(pk.credential_id) })),
              authenticatorSelection: { userVerification: "preferred", residentKey: "discouraged" },
              attestation: "none",
              timeout: 120000,
            },
          });
          if (!cred) return;
          const done = await postConfirmed("/api/v60/stepup/passkeys/register", {
            label: lbl,
            credential_id: b64u(cred.rawId),
            attestation_object: b64u(cred.response.attestationObject),
            client_data_json: b64u(cred.response.clientDataJSON),
          }, t("v60SuPkRegBtn", "Register Passkey / YubiKey"));
          if (!done) return;
          toast(t("v87PkRegistered", "Passkey {label} registered").replace("{label}", lbl), "ok");
          renderStepUpPolicyCard();
        } catch (e) {
          // NotAllowedError: the user cancelled or the browser timed out.
          if (e && e.name === "NotAllowedError") return;
          toast(e.message || t("v87PkErrRegister", "The passkey registration could not be verified."), "err");
        }
      });
      card.querySelectorAll("[data-pk-del]").forEach((b) => b.addEventListener("click", async () => {
        const label = (p.passkeys || []).find((k) => k.id === b.dataset.pkDel)?.label || "";
        if (!(await askDelete(label))) return;
        try {
          if (await postConfirmed("/api/v60/stepup/passkeys/delete", { id: b.dataset.pkDel }, label)) renderStepUpPolicyCard();
        } catch (e) { toast(e.message, "err"); }
      }));
    } catch (_) {}
  }

  // ── 19.24 Microsoft Intune & Omnissa Workspace ONE UEM Card (Settings -> RMM) ─
  async function renderMdmConnectorsCard() {
    const card = ensureSettingsCard("settings-v60-mdm-card", "rmm");
    if (!card) return;
    try {
      const d = await fetchJson("/api/v60/mdm/devices");
      const c = d.config || {};
      const NAMES = { intune: "Microsoft Intune", workspace_one: "Workspace ONE" };
      const when = (v) => (v && !Number.isNaN(Date.parse(v)) ? window.LanMapI18n?.formatDateTime?.(v) || v : "—");
      const how = (prov) => {
        const st = (d.state || {})[prov] || {};
        const err = st.error ? fill(t(st.error.error_key, st.error.error), st.error.error_params || {}) : "";
        return `<div class="hint" style="margin:0;font-size:11px">${esc(t("lastSyncLabel", "Last sync"))}: ${esc(when(st.synced_at))}${err ? `<div style="color:var(--danger,#ef4444)">${esc(err)}</div>` : ""}</div>`;
      };
      const state = (s) => ({ compliant: [t("v61StCompliant", "compliant"), "ok"], noncompliant: [t("v61StNoncompliant", "not compliant"), "err"], unknown: [t("unknown", "Unknown"), ""] }[s] || [s, ""]);
      card.innerHTML = `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${ico("monitor", 15)} ${esc(t("v60MdmTitle", "Microsoft Intune & Omnissa Workspace ONE UEM"))}</h2>
          <span class="badge">${d.count || 0}</span>
        </div>
        <p class="hint" style="margin:0">${esc(t("v60MdmDesc", "Opt-in MDM connectors syncing managed Windows, macOS, iOS, and Android devices, compliance state, serial numbers, and Wi-Fi MACs."))}</p>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:6px">
            <label style="font-weight:700;font-size:12px"><input type="checkbox" id="v60-in-en" ${c.intune_enabled ? "checked" : ""} /> Microsoft Intune (Graph API)</label>
            <input id="v60-in-tid" type="text" value="${esc(c.intune_tenant_id || "")}" placeholder="Entra Tenant ID" />
            <input id="v60-in-cid" type="text" value="${esc(c.intune_client_id || "")}" placeholder="App Client ID" />
            <input id="v60-in-sec" type="password" value="${c.intune_has_secret ? "__KEEP__" : ""}" placeholder="Client Secret" />
            <button type="button" class="btn xs" id="v60-in-sync">${esc(t("v48SyncNow", "Sync Now"))}</button>
            ${how("intune")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:6px">
            <label style="font-weight:700;font-size:12px"><input type="checkbox" id="v60-ws-en" ${c.ws1_enabled ? "checked" : ""} /> Omnissa Workspace ONE UEM</label>
            <input id="v60-ws-url" type="text" value="${esc(c.ws1_api_url || "")}" placeholder="https://asXXX.awmdm.com" />
            <input id="v60-ws-ten" type="text" value="${esc(c.ws1_tenant_code || "")}" placeholder="aw-tenant-code" />
            <input id="v60-ws-cid" type="text" value="${esc(c.ws1_client_id || "")}" placeholder="OAuth Client ID" />
            <input id="v60-ws-tokurl" type="text" value="${esc(c.ws1_token_url || "")}" placeholder="https://emea.uemauth.workspaceone.com/connect/token" />
            <input id="v60-ws-sec" type="password" value="${c.ws1_has_secret ? "__KEEP__" : ""}" placeholder="OAuth Token / Secret" />
            <button type="button" class="btn xs" id="v60-ws-sync">${esc(t("v48SyncNow", "Sync Now"))}</button>
            ${how("workspace_one")}
          </div>
        </div>
        <p class="hint" style="margin:0;font-size:11px">${esc(t("v60MdmHint", "A connector that is on syncs every 6 hours. Workspace ONE: with an OAuth client, enter its ID, secret and the token address of your region. Without a client ID the secret is sent as a ready-made token, which expires."))}</p>
        <div><button type="button" class="btn primary xs" id="v60-mdm-save">${esc(t("v82SaveBtn", "Save"))}</button></div>
        ${(d.devices || []).length ? `<div style="max-height:260px;overflow:auto;font-size:11.5px">${d.devices.map((x) => { const [label, cls] = state(x.compliance); return `<div style="display:flex;justify-content:space-between;gap:8px;padding:4px 0;border-bottom:1px solid var(--border)"><span style="min-width:0;overflow-wrap:anywhere"><b>${esc(x.name)}</b> · ${esc([x.os, x.os_version, x.user, x.serial].filter(Boolean).join(" · "))}<div class="hint" style="margin:0;font-size:10.5px">${esc(NAMES[x.provider] || x.provider)} · ${esc(when(x.last_sync))}</div></span><span class="badge ${cls}" style="align-self:center">${esc(label)}</span></div>`; }).join("")}</div>` : ""}
      `;
      const saveMdm = () => fetchJson("/api/v60/mdm/config", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({
          intune_enabled: card.querySelector("#v60-in-en")?.checked,
          intune_tenant_id: card.querySelector("#v60-in-tid")?.value,
          intune_client_id: card.querySelector("#v60-in-cid")?.value,
          intune_client_secret: card.querySelector("#v60-in-sec")?.value,
          ws1_enabled: card.querySelector("#v60-ws-en")?.checked,
          ws1_api_url: card.querySelector("#v60-ws-url")?.value,
          ws1_tenant_code: card.querySelector("#v60-ws-ten")?.value,
          ws1_client_id: card.querySelector("#v60-ws-cid")?.value,
          ws1_token_url: card.querySelector("#v60-ws-tokurl")?.value,
          ws1_client_secret: card.querySelector("#v60-ws-sec")?.value,
        }),
      });
      // After a refusal the page keeps what was typed; a sync that failed shows its reason in the card.
      const refreshState = async () => {
        const now = await fetchJson("/api/v60/mdm/devices").catch(() => null);
        if (now && JSON.stringify(now.state) !== JSON.stringify(d.state)) renderMdmConnectorsCard();
      };
      card.querySelector("#v60-mdm-save")?.addEventListener("click", async () => {
        try { await saveMdm(); toast(t("v61Saved", "Saved"), "ok"); renderMdmConnectorsCard(); } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#v60-in-sync")?.addEventListener("click", async () => {
        try { await saveMdm(); const r = await fetchJson("/api/v60/mdm/sync", { method: "POST", headers: authHeaders(), body: JSON.stringify({ provider: "intune" }) }); toast(fill(t("v60MdmSynced", "{name}: {n} devices synced"), { name: "Microsoft Intune", n: r.synced }), "ok"); renderMdmConnectorsCard(); } catch (e) { toast(e.message, "err"); refreshState(); }
      });
      card.querySelector("#v60-ws-sync")?.addEventListener("click", async () => {
        try { await saveMdm(); const r = await fetchJson("/api/v60/mdm/sync", { method: "POST", headers: authHeaders(), body: JSON.stringify({ provider: "workspace_one" }) }); toast(fill(t("v60MdmSynced", "{name}: {n} devices synced"), { name: "Workspace ONE", n: r.synced }), "ok"); renderMdmConnectorsCard(); } catch (e) { toast(e.message, "err"); refreshState(); }
      });
    } catch (_) {}
  }

  // ── 19.15 Hardware Warranty & Serial Lookup (Dell / HP / Lenovo + Manual) ─
  async function renderWarrantyCard() {
    const card = ensureSettingsCard("settings-v60-warranty-card", "rmm");
    if (!card) return;
    try {
      const d = await fetchJson("/api/v60/warranties");
      const ac = d.api_config || {};
      card.innerHTML = `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${ico("shield", 15)} ${esc(t("v60WarrantyTitle", "Hardware Warranty & Serial Lookup (Dell / HP / Lenovo)"))}</h2>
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
        </div>
      `;
      card.querySelector("#v77-wr-api-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v60/warranties/config", {
            method: "POST", headers: authHeaders(),
            body: JSON.stringify({
              dell_client_id: card.querySelector("#v77-wr-dell-cid")?.value || "",
              dell_client_secret: card.querySelector("#v77-wr-dell-sec")?.value || "",
              hp_api_key: card.querySelector("#v77-wr-hp-key")?.value || "",
              hp_api_secret: card.querySelector("#v77-wr-hp-sec")?.value || "",
              lenovo_api_key: card.querySelector("#v77-wr-len-key")?.value || "",
            }),
          });
          toast(t("v77WarrantyApiSaved", "Warranty API credentials saved"), "ok");
          renderWarrantyCard();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelectorAll("[data-wr-del]").forEach((b) => b.addEventListener("click", async () => {
        const it = (d.items || []).find((x) => x.id === b.dataset.wrDel) || {};
        if (!(await askDelete(`${it.hostname || ""} ${it.serial || ""}`.trim()))) return;
        try {
          await fetchJson("/api/v60/warranties/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.wrDel }) });
          renderWarrantyCard();
        } catch (e) { toast(e.message, "err"); }
      }));
      card.querySelector("#v60-wr-lookup")?.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v60/warranties/lookup", {
            method: "POST", headers: authHeaders(),
            body: JSON.stringify({ hostname: card.querySelector("#v60-wr-host")?.value, vendor: card.querySelector("#v60-wr-vnd")?.value, serial: card.querySelector("#v60-wr-ser")?.value }),
          });
          toast(r.found ? fill(t("v60WrFound", "Warranty until {date}"), { date: r.item.warranty_end })
            : fill(t(r.note_key, r.api_note || "No warranty date found."), r.note_params || {}), r.found ? "ok" : "err");
          if (!r.found && r.portal_url) window.open(r.portal_url, "_blank", "noopener");
          renderWarrantyCard();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#v60-wr-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v60/warranties/save", {
            method: "POST", headers: authHeaders(),
            body: JSON.stringify({ hostname: card.querySelector("#v60-wr-host")?.value, vendor: card.querySelector("#v60-wr-vnd")?.value, serial: card.querySelector("#v60-wr-ser")?.value, warranty_end: card.querySelector("#v60-wr-end")?.value }),
          });
          toast(t("v61Saved", "Saved"), "ok");
          renderWarrantyCard();
        } catch (e) { toast(e.message, "err"); }
      });
    } catch (_) {}
  }

  // ── 19.22 Mobile Push (ntfy / Gotify) Card (Settings -> Backups & Alerts) ─
  async function renderMobilePushCard() {
    const card = ensureSettingsCard("settings-v60-push-card", "backups");
    if (!card) return;
    try {
      const { config: c } = await fetchJson("/api/v60/mobile-push/config");
      card.innerHTML = `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${ico("bell", 15)} ${esc(t("v60PushTitle", "Mobile Push Notifications (ntfy / Gotify)"))}</h2>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:6px">
          <input id="v60-ntfy-url" type="text" value="${esc(c.ntfy_url || "https://ntfy.sh")}" placeholder="https://ntfy.sh" />
          <input id="v60-ntfy-top" type="text" value="${esc(c.ntfy_topic || "")}" placeholder="ntfy Topic" />
          <input id="v60-ntfy-tok" type="password" value="${c.ntfy_has_token ? "__KEEP__" : ""}" placeholder="${esc(t("v38AlertTokPh", "Token (optional, Ntfy/Gotify)"))}" />
          <input id="v60-got-url" type="text" value="${esc(c.gotify_url || "")}" placeholder="https://gotify.example.com" />
          <input id="v60-got-tok" type="password" value="${c.gotify_has_token ? "__KEEP__" : ""}" placeholder="${esc(t("v38AlertTokPh", "Token (optional, Ntfy/Gotify)"))}" />
        </div>
        <div class="hint" style="margin:0;font-size:11.5px">${esc(fill(t("v60PushAlerts", "Alerts are sent this way too. Which ones, and the quiet hours, are chosen on the card: {card}"), { card: t("v38AlertTitle", "Alert Routing, Quiet Hours & Native Presets") }))}</div>
        <div style="display:flex;gap:8px">
          <button type="button" class="btn primary xs" id="v60-push-save">${esc(t("v82SaveBtn", "Save"))}</button>
          <button type="button" class="btn xs" id="v60-push-test">${esc(t("v43PushTest", "Send Test Push"))}</button>
        </div>
      `;
      const saveP = () => fetchJson("/api/v60/mobile-push/config", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({
          ntfy_url: card.querySelector("#v60-ntfy-url")?.value,
          ntfy_topic: card.querySelector("#v60-ntfy-top")?.value,
          ntfy_token: card.querySelector("#v60-ntfy-tok")?.value,
          gotify_url: card.querySelector("#v60-got-url")?.value,
          gotify_token: card.querySelector("#v60-got-tok")?.value,
        }),
      });
      card.querySelector("#v60-push-save")?.addEventListener("click", async () => {
        try { await saveP(); toast(t("v61Saved", "Saved"), "ok"); } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#v60-push-test")?.addEventListener("click", async () => {
        try { await saveP(); const r = await fetchJson("/api/v60/mobile-push/test", { method: "POST", headers: authHeaders(), body: "{}" }); toast(`${t("v69MobTestSent", "Test alert sent")}: ${(r.sent || []).join(", ")}`, "ok"); if ((r.errors || []).length) toast(fill(t("v60ErrPushSend", "The notification could not be sent: {detail}"), { detail: r.errors.join("; ") }), "err"); }
        catch (e) { toast(e.message, "err"); }
      });
    } catch (_) {}
  }

  // ── 19.16–19.23 Enterprise Ops & Ask My Network Modal ─────────────────────
  async function openEnterpriseOpsModal(initialTab = "ask", itemId = "") {
    let tab = initialTab;
    let bd = document.getElementById("v60-ent-modal");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v60-ent-modal";
      bd.style.cssText = "position:fixed;inset:0;z-index:10015;background:rgba(2,6,23,.74);display:flex;align-items:center;justify-content:center;padding:16px";
      document.body.appendChild(bd);
    }
    const renderBody = async () => {
      const box = bd.querySelector("#v60-ent-body");
      if (!box) return;
      bd.querySelectorAll("[data-v60-tab]").forEach((b) => b.classList.toggle("primary", b.dataset.v60Tab === tab));
      if (tab === "ask") {
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("search", 14)} ${esc(t("v60AskTitle", "Natural-Language Search — \"Ask My Network\""))}</h4>
            <div style="padding:7px 10px;border:1px solid rgba(56,189,248,.4);border-radius:8px;background:rgba(56,189,248,.08);font-size:11.5px">
              ℹ ${esc(t("v60AskLangNotice", "This search understands English keywords only, and does not use Local AI: offline, switch, router, windows, linux, macos, server, agent, bitlocker off, antivirus off, >N patches, or part of a device name."))}
            </div>
            <div style="display:flex;gap:8px">
              <input id="v60-ask-q" type="text" placeholder="${esc(fill(t("v60AskPh", "e.g. {example}"), { example: "windows server bitlocker off" }))}" style="flex:1" />
              <button type="button" class="btn primary xs" id="v60-ask-go">${esc(t("v60AskBtn", "Ask"))}</button>
            </div>
            <div id="v60-ask-out" class="hint" style="font-size:12px">${esc(fill(t("v60AskTry", "Try: {examples}"), { examples: '"offline", "switch", "windows server", "bitlocker off", "linux agent", ">5 patches"' }))}</div>
          </div>
        `;
        const runAsk = async () => {
          const q = box.querySelector("#v60-ask-q")?.value || "";
          const out = box.querySelector("#v60-ask-out");
          let r;
          try {
            r = await fetchJson(`/api/v60/ask?q=${encodeURIComponent(q)}`);
          } catch (e) {
            out.textContent = "❌ " + trMsg(e.message);
            return;
          }
          const rows = [
            ...(r.matched_agents || []).map((a) => `<div><b>[${esc(t("v60AskAgent", "Agent"))}] ${esc(a.hostname)}</b> (${esc(a.os)}) · ${esc(fill(t("v60AskUpdates", "Updates: {n}"), { n: a.pending_updates }))} · BitLocker: ${esc(a.bitlocker_active === true ? t("v60AskOn", "On") : (a.bitlocker_active === false ? t("v60AskOff", "Off") : "—"))}</div>`),
            ...(r.matched_nodes || []).map((n) => `<div><b>[${esc(t("v60AskDevice", "Device"))}] ${esc(n.label)}</b> (${esc(n.category)}) · ${esc(n.online === true ? t("v60AskOnline", "Online") : (n.online === false ? t("v60AskOffline", "Offline") : t("unknown", "Unknown")))}</div>`),
          ];
          out.innerHTML = rows.length ? rows.join("") : esc(t("v60AskNone", "No matching devices or agents found."));
        };
        box.querySelector("#v60-ask-go")?.addEventListener("click", runAsk);
        box.querySelector("#v60-ask-q")?.addEventListener("keydown", (e) => { if (e.key === "Enter") runAsk(); });
      } else if (tab === "wiki") {
        const w = await fetchJson("/api/v60/wiki").catch(() => ({ articles: [] }));
        let editing = null; // the runbook in the form; null: a new one
        box.innerHTML = `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("fileText", 14)} ${esc(t("v60WikiTitle", "Runbook & knowledge base wiki"))}</h4>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
              <input id="v60-wk-title" type="text" placeholder="${esc(t("v60WikiTitlePh", "SOP / runbook title"))}" />
              <input id="v60-wk-tags" type="text" placeholder="${esc(t("v60WikiTagsPh", "Tags (comma-separated)"))}" />
            </div>
            <textarea id="v60-wk-body" rows="3" placeholder="${esc(t("v60WikiBodyPh", "SOP steps in Markdown…"))}"></textarea>
            <input id="v60-wk-secret" type="password" autocomplete="new-password" placeholder="${esc(t("v60WikiSecretPh", "Optional secret (encrypted at rest, shown after Step-Up)"))}" />
            <div><button type="button" class="btn primary xs" id="v60-wk-save">${esc(t("v60WikiSave", "Save runbook"))}</button> <button type="button" class="btn xs" id="v60-wk-cancel" hidden>${esc(t("cancelBtn", "Cancel"))}</button> <span id="v60-wk-msg" class="hint" style="font-size:12px"></span></div>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">
            ${(w.articles || []).map((a) => `<div data-wk-id="${esc(a.id)}" style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:12px"><div style="display:flex;justify-content:space-between"><span><b>${esc(a.title)}</b>${(a.tags || []).map((x) => ` <span class="badge">${esc(x)}</span>`).join("")}</span><span style="display:inline-flex;gap:4px;flex-shrink:0">${a.has_secret_snippet ? `<button type="button" class="btn xs" data-wk-reveal="${esc(a.id)}">${esc(t("v60WikiShowSecret", "Show secret"))}</button>` : ""}<button type="button" class="btn xs" data-wk-edit="${esc(a.id)}">${esc(t("v74RoleEdit", "Edit"))}</button><button type="button" class="btn xs" data-wk-del="${esc(a.id)}" title="${esc(t("v60WikiDel", "Delete runbook"))}" aria-label="${esc(t("v60WikiDel", "Delete runbook"))}">✕</button></span></div><div class="hint" style="white-space:pre-wrap;margin-top:4px">${esc(a.body_md)}</div>${a.has_secret_snippet ? `<div class="hint" data-wk-sec-out="${esc(a.id)}" style="margin-top:4px;font-family:monospace;font-size:11.5px;display:none"></div>` : ""}</div>`).join("") || `<div class="hint">${esc(t("v60WikiEmpty", "No runbooks yet."))}</div>`}
          </div>
        `;
        box.querySelector("#v60-wk-save")?.addEventListener("click", async () => {
          try {
            const secVal = box.querySelector("#v60-wk-secret")?.value;
            const payload = { ...(editing ? { id: editing } : {}), title: box.querySelector("#v60-wk-title")?.value, tags: box.querySelector("#v60-wk-tags")?.value, body_md: box.querySelector("#v60-wk-body")?.value };
            if (!editing || secVal) payload.secret_snippet = secVal || "";
            await fetchJson("/api/v60/wiki/save", { method: "POST", headers: authHeaders(), body: JSON.stringify(payload) });
          } catch (e) {
            const m = box.querySelector("#v60-wk-msg");
            if (m) m.textContent = "❌ " + trMsg(e.message);
            return;
          }
          toast(t("v60WikiSaved", "Runbook saved."), "ok");
          renderBody();
        });
        const fillForm = (a) => {
          editing = a ? a.id : null;
          box.querySelector("#v60-wk-title").value = a ? a.title : "";
          box.querySelector("#v60-wk-tags").value = a ? (a.tags || []).join(", ") : "";
          box.querySelector("#v60-wk-body").value = a ? a.body_md : "";
          box.querySelector("#v60-wk-body").rows = a ? 10 : 3;
          const secEl = box.querySelector("#v60-wk-secret");
          if (secEl) {
            secEl.value = "";
            secEl.placeholder = a && a.has_secret_snippet
              ? t("v60WikiSecretKeepPh", "Leave blank to keep existing secret")
              : t("v60WikiSecretPh", "Optional secret (encrypted at rest, shown after Step-Up)");
          }
          box.querySelector("#v60-wk-cancel").hidden = !a;
          if (a) box.querySelector("#v60-wk-title").focus();
        };
        box.querySelectorAll("[data-wk-reveal]").forEach((b) => b.addEventListener("click", async () => {
          const aid = b.dataset.wkReveal;
          const out = box.querySelector(`[data-wk-sec-out="${CSS.escape(aid)}"]`);
          if (out && out.style.display !== "none") {
            out.style.display = "none";
            out.textContent = "";
            b.textContent = t("v60WikiShowSecret", "Show secret");
            return;
          }
          try {
            const res = await postConfirmed("/api/v60/wiki/reveal", { id: aid }, t("v60WikiShowSecret", "Show secret"));
            if (!res) return;
            if (out) {
              out.textContent = res.secret_snippet || "";
              out.style.display = "block";
              b.textContent = t("v60WikiHideSecret", "Hide secret");
            }
          } catch (e) {
            toast("❌ " + trMsg(e.message), "error");
          }
        }));
        if (itemId) { // a runbook found with Search All
          const row = [...box.querySelectorAll("[data-wk-id]")].find((x) => x.dataset.wkId === itemId);
          itemId = "";
          if (row) { row.style.outline = "2px solid var(--accent, #0ea5e9)"; row.scrollIntoView({ block: "center" }); }
        }
        box.querySelector("#v60-wk-cancel")?.addEventListener("click", () => fillForm(null));
        box.querySelectorAll("[data-wk-edit]").forEach((b) => b.addEventListener("click", () => fillForm((w.articles || []).find((a) => a.id === b.dataset.wkEdit))));
        box.querySelectorAll("[data-wk-del]").forEach((b) => b.addEventListener("click", async () => {
          if (!(await askDelete((w.articles || []).find((a) => a.id === b.dataset.wkDel)?.title || ""))) return;
          try {
            await fetchJson("/api/v60/wiki/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.wkDel }) });
          } catch (e) { toast("❌ " + trMsg(e.message), "error"); return; }
          renderBody();
        }));
      } else if (tab === "timemachine") {
        // Same time-travel view as Tools → Topology Time-Travel (modules/security/lannoc-security.js).
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("clock", 14)} ${esc(t("timeTravelTitle", "Topology time travel"))}</h4>
            <div id="v60-tm-view"></div>
            <div><a class="btn xs" href="/api/v60/cable-qr-labels?title=${encodeURIComponent(t("timeTravelQrLabels", "Print cable & rack QR labels"))}" target="_blank" rel="noopener">${esc(t("timeTravelQrLabels", "Print cable & rack QR labels"))} ↗</a></div>
            ${/^(localhost|127\.|\[::1\])/.test(location.hostname) ? `<div class="hint" style="color:var(--warn,#f59e0b);font-size:11.5px">${esc(fill(t("timeTravelQrLocal", "The codes open the address you are using now, {host}, which no phone can reach. Open Z9 Control Center at its network address before you print."), { host: location.host }))}</div>` : ""}
          </div>
        `;
        if (window.LanMapV42?.renderTimeTravel) await window.LanMapV42.renderTimeTravel(box.querySelector("#v60-tm-view"));
      } else if (tab === "storm") {
        const [evs, peCfg] = await Promise.all([
          fetchJson("/api/v60/packet-storm/events").catch(() => ({ events: [] })),
          fetchJson("/api/v60/port-exposure/config").catch(() => ({ schedule_hours: 0, alert_on_drift: true })),
        ]);
        const peSched = Number(peCfg.schedule_hours || 0);
        const peAlert = peCfg.alert_on_drift !== false;
        box.innerHTML = `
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
            <div id="v60-pe-out" class="hint" style="font-size:12px"></div>
            <div style="font-weight:700;font-size:12px;margin-top:6px">${esc(t("v60StormRecent", "Recent broadcast / multicast storm events"))}</div>
            <div class="hint" style="font-size:11.5px">${esc(t("v60StormHint", "Storm events appear only when switch counters are sent to POST /api/v60/packet-storm/evaluate; Z9 does not poll switches for them yet. Approving an isolation records it in the audit log. Z9 does not shut the port: do that on the switch."))}</div>
            ${(evs.events || []).map((e) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px"><span><b>${esc(e.device_id)}</b> (${esc(e.interface)}) · ${esc(fill(t("v60StormRates", "Broadcast {b} pps / multicast {m} pps"), { b: e.bcast_pps, m: e.mcast_pps }))} · <span class="badge">${esc(e.isolation_status === "awaiting_approval" ? t("v60StormAwaiting", "Awaiting approval") : (e.isolation_status === "approved_isolated" ? t("v60StormIsolated", "Approved (shut the port on the switch)") : e.isolation_status))}</span></span>${e.isolation_status === "awaiting_approval" ? `<button type="button" class="btn xs" data-st-app="${esc(e.id)}">${esc(t("v60StormApprove", "Approve isolation"))}</button>` : ""}</div>`).join("") || `<div class="hint">${esc(t("v60StormNone", "No packet storms detected."))}</div>`}
          </div>
        `;
        const savePeCfg = async () => {
          try {
            await fetchJson("/api/v60/port-exposure/config", {
              method: "POST",
              headers: authHeaders(),
              body: JSON.stringify({
                schedule_hours: Number(box.querySelector("#v60-pe-sched")?.value || 0),
                alert_on_drift: Boolean(box.querySelector("#v60-pe-alert")?.checked),
              }),
            });
            toast(t("v61Saved", "Saved"), "ok");
          } catch (e) { toast("❌ " + trMsg(e.message), "error"); }
        };
        box.querySelector("#v60-pe-sched")?.addEventListener("change", savePeCfg);
        box.querySelector("#v60-pe-alert")?.addEventListener("change", savePeCfg);
        const showExposure = (r) => {
          const out = box.querySelector("#v60-pe-out");
          out.textContent = fill(t("v60ExposureResult", "Scanned {n} hosts · drifted: {d}"), { n: (r.results || []).length, d: r.drift_count || 0 });
          const drifted = (r.results || []).filter((x) => x.drifted);
          const silent = (r.results || []).filter((x) => x.answered === false).map((x) => x.label);
          if (silent.length) out.textContent += " · " + fill(t("noAnswerFrom", "No answer from: {list}"), { list: silent.slice(0, 20).join(", ") + (silent.length > 20 ? " …" : "") });
          if (drifted.length) {
            out.innerHTML = `<div>${esc(out.textContent)}</div>${drifted.map((x) => `<div>${esc(fill(t("v60ExposureDrift", "{host}: newly open ports {ports}"), { host: x.label, ports: x.unexpected_ports.join(", ") }))}</div>`).join("")}
              <button type="button" class="btn xs" id="v60-pe-accept" style="margin-top:6px">${esc(t("v78FimAcceptBtn", "Accept Baseline"))}</button>`;
            out.querySelector("#v60-pe-accept").addEventListener("click", async () => {
              try {
                await fetchJson("/api/v60/port-exposure/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ accept_ips: drifted.map((x) => x.ip) }) });
                out.textContent = t("v61Saved", "Saved");
              } catch (e) { toast("❌ " + trMsg(e.message), "error"); }
            });
          }
        };
        if (peCfg.last_run_at) showExposure(peCfg);
        box.querySelector("#v60-pe-run")?.addEventListener("click", async () => {
          const out = box.querySelector("#v60-pe-out");
          out.textContent = t("v60ExposureScanning", "Scanning for unexpected open ports…");
          try {
            showExposure(await fetchJson("/api/v60/port-exposure/run", { method: "POST", headers: authHeaders(), body: "{}" }));
          } catch (e) { out.textContent = "❌ " + trMsg(e.message); }
        });
        box.querySelectorAll("[data-st-app]").forEach((b) => b.addEventListener("click", async () => {
          try {
            await fetchJson("/api/v60/packet-storm/approve", { method: "POST", headers: authHeaders(), body: JSON.stringify({ storm_id: b.dataset.stApp }) });
          } catch (e) { toast("❌ " + trMsg(e.message), "error"); return; }
          toast(t("v60StormApproved", "Isolation approved. Shut the port on the switch."), "ok");
          renderBody();
        }));
      } else if (tab === "tickets") {
        const res = await fetchJson("/api/v57/tickets").catch(() => ({ tickets: [] }));
        const tickets = Array.isArray(res.tickets) ? res.tickets : [];
        box.innerHTML = `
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
            ${tickets.map((tk) => `<div data-tkt-id="${esc(tk.id)}" style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
                <span><b>${esc(tk.title || tk.id)}</b> <span class="badge">${esc({ low: t("v69MobPrLow", "Low"), medium: t("v69MobPrMed", "Medium"), high: t("v69MobPrHigh", "High"), critical: t("v69MobPrCrit", "Critical") }[tk.priority || "medium"] || tk.priority)}</span> <span class="hint">${esc(tk.id)}</span></span>
                <span style="display:inline-flex;gap:4px;align-items:center">
                  <select class="v57-tkt-st" data-tid="${esc(tk.id)}" style="font-size:11px;padding:2px 4px">
                    ${["open", "in_progress", "resolved", "closed"].map((st) => `<option value="${st}" ${(tk.status || "open") === st ? "selected" : ""}>${esc(st)}</option>`).join("")}
                  </select>
                  <button type="button" class="btn xs" data-tkt-del="${esc(tk.id)}" title="${esc(t("deleteBtn", "Delete"))}">✕</button>
                </span>
              </div>
              ${tk.description ? `<div class="hint" style="white-space:pre-wrap;margin-top:4px">${esc(tk.description)}</div>` : ""}
            </div>`).join("") || `<div class="hint">${esc(t("v57TicketEmpty", "No tickets yet."))}</div>`}
          </div>
        `;
        if (itemId) {
          const row = [...box.querySelectorAll("[data-tkt-id]")].find((x) => x.dataset.tktId === itemId);
          itemId = "";
          if (row) { row.style.outline = "2px solid var(--accent, #0ea5e9)"; row.scrollIntoView({ block: "center" }); }
        }
        box.querySelector("#v57-tkt-create")?.addEventListener("click", async () => {
          const title = box.querySelector("#v57-tkt-title")?.value?.trim();
          if (!title) return;
          try {
            await fetchJson("/api/v57/tickets/create", {
              method: "POST", headers: authHeaders(),
              body: JSON.stringify({ title, priority: box.querySelector("#v57-tkt-prio")?.value || "medium", description: box.querySelector("#v57-tkt-desc")?.value || "" }),
            });
            renderBody();
          } catch (e) { toast("❌ " + trMsg(e.message), "error"); }
        });
        box.querySelectorAll(".v57-tkt-st").forEach((sel) => sel.addEventListener("change", async () => {
          try {
            await fetchJson("/api/v57/tickets/update", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: sel.dataset.tid, status: sel.value }) });
            toast(t("v61Saved", "Saved"), "ok");
          } catch (e) { toast("❌ " + trMsg(e.message), "error"); }
        }));
        box.querySelectorAll("[data-tkt-del]").forEach((b) => b.addEventListener("click", async () => {
          if (!(await askDelete(b.dataset.tktDel))) return;
          try {
            await fetchJson("/api/v57/tickets/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.tktDel }) });
            renderBody();
          } catch (e) { toast("❌ " + trMsg(e.message), "error"); }
        }));
      } else if (tab === "compliance") {
        const st = await fetchJson("/api/v82/config-compliance").catch((e) => { toast("❌ " + trMsg(e.message), "error"); return {}; });
        const cc = st.config_compliance || { rules: [], drift_alerts: [] };
        const rules = Array.isArray(cc.rules) ? cc.rules : [];
        const alerts = Array.isArray(cc.drift_alerts) ? cc.drift_alerts : [];
        let editRid = "";
        box.innerHTML = `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <h4 style="margin:0">${ico("shield", 14)} ${esc(t("v82TabCompliance", "Configuration Rules"))}</h4>
              <button type="button" class="btn xs" id="v82-cc-run">${esc(t("v82RunCheckBtn", "Run check now"))}</button>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
              <input id="v82-cc-name" type="text" placeholder="${esc(t("v82RuleNamePh", "Rule name"))}" style="flex:1;min-width:160px" />
              ${["switch", "router", "firewall"].map((dt) => `<label style="font-size:11.5px;display:inline-flex;gap:3px;align-items:center"><input type="checkbox" class="v82-cc-dt" value="${dt}" checked />${dt}</label>`).join("")}
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
              <textarea id="v82-cc-req" rows="2" placeholder="${esc(t("v82ReqLinesPh", "Required lines (one per line)"))}" style="font-family:monospace;font-size:11.5px"></textarea>
              <textarea id="v82-cc-forb" rows="2" placeholder="${esc(t("v82ForbLinesPh", "Forbidden lines (one per line)"))}" style="font-family:monospace;font-size:11.5px"></textarea>
            </div>
            <div><button type="button" class="btn primary xs" id="v82-cc-save">${esc(t("v82SaveBtn", "Save"))}</button> <span id="v82-cc-msg" class="hint" style="font-size:11.5px"></span></div>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px">
            ${rules.map((r) => `<div style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <span><b>${esc(r.name)}</b> <span class="badge">${esc((r.device_types || []).join(", "))}</span></span>
                <span style="display:inline-flex;gap:4px">
                  <button type="button" class="btn xs" data-cc-edit="${esc(r.id)}">${esc(t("v74RoleEdit", "Edit"))}</button>
                  <button type="button" class="btn xs" data-cc-del="${esc(r.id)}">✕</button>
                </span>
              </div>
              <div class="hint" style="margin-top:4px;font-size:11px">+${(r.required_lines || []).length} / -${(r.forbidden_lines || []).length}</div>
            </div>`).join("")}
          </div>
          ${alerts.length ? `<div style="display:flex;flex-direction:column;gap:4px">${alerts.slice(0, 10).map((a) => `<div style="padding:6px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px"><b>${esc(a.device_name || a.device_id)}</b> · <span class="badge err">✕ ${(a.violation_count || 0) + (a.drift_count || 0)}</span> <span class="hint">${esc([...(a.violations || []).map((v) => (v.kind === "missing_required" ? "+ " : "− ") + v.pattern), ...(a.drifts || []).map((d) => `± ${d.changed_lines}`)].join(" · "))}</span></div>`).join("")}</div>` : ""}
        `;
        box.querySelector("#v82-cc-save")?.addEventListener("click", async () => {
          const name = box.querySelector("#v82-cc-name")?.value?.trim();
          if (!name) return;
          const lines = (sel) => (box.querySelector(sel)?.value || "").split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
          const dtypes = [...box.querySelectorAll(".v82-cc-dt:checked")].map((c) => c.value);
          try {
            await fetchJson("/api/v82/config-compliance/save", {
              method: "POST", headers: authHeaders(),
              body: JSON.stringify({ ...(editRid ? { id: editRid } : {}), name, device_types: dtypes, required_lines: lines("#v82-cc-req"), forbidden_lines: lines("#v82-cc-forb") }),
            });
            toast(t("v61Saved", "Saved"), "ok");
            renderBody();
          } catch (e) { toast("❌ " + trMsg(e.message), "error"); }
        });
        box.querySelector("#v82-cc-run")?.addEventListener("click", async () => {
          try {
            const r = await fetchJson("/api/v82/config-compliance/run-scheduled", { method: "POST", headers: authHeaders(), body: "{}" });
            const said = `✓ ${(r.checked || 0) - (r.drift_count || 0)} · ✕ ${r.drift_count || 0}`;
            toast(said, r.drift_count ? "warn" : "ok");
            renderBody();
          } catch (e) { toast("❌ " + trMsg(e.message), "error"); }
        });
        box.querySelectorAll("[data-cc-edit]").forEach((b) => b.addEventListener("click", () => {
          const r = rules.find((x) => x.id === b.dataset.ccEdit);
          if (!r) return;
          editRid = r.id;
          box.querySelector("#v82-cc-name").value = r.name || "";
          box.querySelector("#v82-cc-req").value = (r.required_lines || []).join("\n");
          box.querySelector("#v82-cc-forb").value = (r.forbidden_lines || []).join("\n");
          const set = new Set(r.device_types || []);
          box.querySelectorAll(".v82-cc-dt").forEach((c) => { c.checked = set.has(c.value); });
        }));
        box.querySelectorAll("[data-cc-del]").forEach((b) => b.addEventListener("click", async () => {
          if (!(await askDelete(rules.find((x) => x.id === b.dataset.ccDel)?.name || b.dataset.ccDel))) return;
          try {
            await fetchJson("/api/v82/config-compliance/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.ccDel }) });
            renderBody();
          } catch (e) { toast("❌ " + trMsg(e.message), "error"); }
        }));
      } else if (tab === "status_psa") {
        const [spRes, tktRes] = await Promise.all([
          fetchJson("/api/v57/status-pages").catch(() => ({ pages: [] })),
          fetchJson("/api/v57/tickets").catch(() => ({ psa_config: {} })),
        ]);
        const pages = Array.isArray(spRes.pages) ? spRes.pages : [];
        const psa = tktRes.psa_config || {};
        box.innerHTML = `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("globe", 14)} ${esc(t("v57SpTitle", "Customer Status Pages"))}</h4>
            <div style="display:grid;grid-template-columns:130px 1fr 1fr;gap:6px">
              <input id="v57-sp-slug" type="text" placeholder="${esc(t("v57SpSlugPh", "slug (e.g. acme)"))}" />
              <input id="v57-sp-title" type="text" placeholder="${esc(t("v57TicketTitlePh", "Title"))}" />
              <input id="v57-sp-pw" type="password" placeholder="${esc(t("v57SpPwPh", "Optional password"))}" />
            </div>
            <div style="display:flex;gap:8px;align-items:center">
              <label style="font-size:11.5px;display:inline-flex;gap:4px;align-items:center"><input type="checkbox" id="v57-sp-mw" checked /> ${esc(t("v63MaintTitle", "Maintenance Windows"))}</label>
              <button type="button" class="btn primary xs" id="v57-sp-save">${esc(t("v82SaveBtn", "Save"))}</button>
            </div>
            <div style="display:flex;flex-direction:column;gap:4px">
              ${pages.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
                <span><b>${esc(p.title || p.slug)}</b> · <a href="/status/${encodeURIComponent(p.slug)}" target="_blank" rel="noopener">/status/${esc(p.slug)} ↗</a></span>
                <button type="button" class="btn xs" data-sp-del="${esc(p.slug)}">✕</button>
              </div>`).join("")}
            </div>
          </div>
          <div class="settings-card" style="margin:0;gap:8px">
            <h4 style="margin:0">${ico("link", 14)} ${esc(t("v57PsaTitle", "Helpdesk / PSA Webhook"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <label style="font-size:12px;display:inline-flex;gap:4px;align-items:center"><input type="checkbox" id="v57-psa-en" ${psa.enabled ? "checked" : ""} /> ${esc(t("v53PlugEnable", "Enable"))}</label>
              <select id="v57-psa-prov">
                ${["none", "zammad", "jira", "freshdesk", "halopsa", "servicenow", "generic"].map((pr) => `<option value="${pr}" ${(psa.provider || "none") === pr ? "selected" : ""}>${pr}</option>`).join("")}
              </select>
              <input id="v57-psa-url" type="url" value="${esc(psa.webhook_url || "")}" placeholder="https://helpdesk.example/webhook" style="flex:1;min-width:200px" />
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr auto;gap:6px">
              <input id="v57-psa-tok" type="password" placeholder="${esc(psa.has_api_token ? "••••••••" : "API Token")}" />
              <input id="v57-psa-sec" type="password" placeholder="${esc(psa.has_inbound_secret ? "••••••••" : "Inbound Secret")}" />
              <button type="button" class="btn primary xs" id="v57-psa-save">${esc(t("v82SaveBtn", "Save"))}</button>
            </div>
          </div>
        `;
        box.querySelector("#v57-sp-save")?.addEventListener("click", async () => {
          const slug = box.querySelector("#v57-sp-slug")?.value?.trim();
          if (!slug) return;
          try {
            await fetchJson("/api/v57/status-pages/save", {
              method: "POST", headers: authHeaders(),
              body: JSON.stringify({ slug, title: box.querySelector("#v57-sp-title")?.value?.trim() || slug, password: box.querySelector("#v57-sp-pw")?.value || "", show_maintenance: Boolean(box.querySelector("#v57-sp-mw")?.checked) }),
            });
            toast(t("v61Saved", "Saved"), "ok");
            renderBody();
          } catch (e) { toast("❌ " + trMsg(e.message), "error"); }
        });
        box.querySelectorAll("[data-sp-del]").forEach((b) => b.addEventListener("click", async () => {
          if (!(await askDelete(b.dataset.spDel))) return;
          try {
            await fetchJson("/api/v57/status-pages/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ slug: b.dataset.spDel }) });
            renderBody();
          } catch (e) { toast("❌ " + trMsg(e.message), "error"); }
        }));
        box.querySelector("#v57-psa-save")?.addEventListener("click", async () => {
          try {
            const payload = {
              enabled: Boolean(box.querySelector("#v57-psa-en")?.checked),
              provider: box.querySelector("#v57-psa-prov")?.value || "generic",
              webhook_url: box.querySelector("#v57-psa-url")?.value?.trim() || "",
            };
            const tok = box.querySelector("#v57-psa-tok")?.value;
            const sec = box.querySelector("#v57-psa-sec")?.value;
            if (tok) payload.api_token = tok;
            if (sec) payload.inbound_secret = sec;
            await fetchJson("/api/v57/tickets/psa-config", { method: "POST", headers: authHeaders(), body: JSON.stringify(payload) });
            toast(t("v61Saved", "Saved"), "ok");
            renderBody();
          } catch (e) { toast("❌ " + trMsg(e.message), "error"); }
        });
      }
    };
    bd.innerHTML = `
      <div class="modal-card" style="max-width:820px;width:100%;max-height:85vh;display:flex;flex-direction:column;overflow:hidden">
        <div class="modal-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 16)} ${esc(t("v60EntSuiteTitle", "Enterprise Ops, Ask My Network & Security Tools"))}</h3>
          <button type="button" class="btn xs" id="v60-ent-x" aria-label="${esc(t("close", "Close"))}">✕</button>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;padding:10px 14px;border-bottom:1px solid var(--border);background:var(--panel2)">
          <button type="button" class="btn xs" data-v60-tab="ask">${esc(t("v60TabAsk", "Ask My Network"))}</button>
          <button type="button" class="btn xs" data-v60-tab="wiki">${esc(t("v60TabWiki", "Runbook Wiki"))}</button>
          <button type="button" class="btn xs" data-v60-tab="tickets">${esc(t("v57TabTickets", "Ticket Desk"))}</button>
          <button type="button" class="btn xs" data-v60-tab="compliance">${esc(t("v82TabCompliance", "Configuration Rules"))}</button>
          <button type="button" class="btn xs" data-v60-tab="status_psa">${esc(t("v57TabStatusPsa", "Status Pages & Helpdesk"))}</button>
          <button type="button" class="btn xs" data-v60-tab="timemachine">${esc(t("timeTravelTabBtn", "Time travel & QR labels"))}</button>
          <button type="button" class="btn xs" data-v60-tab="storm">${esc(t("v60TabStorm", "Packet Storm & Exposure"))}</button>
        </div>
        <div id="v60-ent-body" style="padding:14px;overflow:auto"></div>
      </div>
    `;
    bd.onclick = (e) => { if (e.target === bd) bd.remove(); };
    bd.querySelector("#v60-ent-x")?.addEventListener("click", () => bd.remove());
    bd.querySelectorAll("[data-v60-tab]").forEach((b) => b.addEventListener("click", () => { tab = b.dataset.v60Tab; renderBody(); }));
    renderBody();
  }

  function boot() {
    renderStepUpPolicyCard();
    renderMdmConnectorsCard();
    renderWarrantyCard();
    renderMobilePushCard();
    // Add Enterprise Ops button into Audit header bar when present
    const injectAuditBtn = () => {
      const hdr = document.getElementById("v59-audit-header");
      const right = hdr?.querySelector(".settings-card-head > div:last-child");
      if (right && !document.getElementById("v60-ent-open-btn")) {
        const b = document.createElement("button");
        b.type = "button";
        b.id = "v60-ent-open-btn";
        b.className = "btn xs primary";
        b.innerHTML = `${ico("search", 12)} ${esc(t("v60AuditBtn", "Ask / Wiki / Storm"))}`;
        b.addEventListener("click", () => openEnterpriseOpsModal("ask"));
        right.prepend(b);
      }
    };
    setTimeout(injectAuditBtn, 400);
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(injectAuditBtn, 220));
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => {
      renderStepUpPolicyCard();
      renderMdmConnectorsCard();
      renderWarrantyCard();
      renderMobilePushCard();
    }, 150));
  }

  window.LanMapV60 = { openEnterpriseOpsModal, renderStepUpPolicyCard, renderMdmConnectorsCard, renderWarrantyCard };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  const _regHelp = (k, tk, tf, b) => window.LanMapHelp ? window.LanMapHelp.registerTopic(k, tk, tf, b) : (window.__LanMapHelpQueue = window.__LanMapHelpQueue || []).push({ key: k, titleKey: tk, titleFallback: tf, bullets: b });
  _regHelp("msp", ...["v90HelpTMsp", "MSP dashboard", [["v61HelpMsp1", "This is your morning health check: see at a glance what % of endpoints need OS patches, how many are offline/stale (>7 days), and whether Antivirus & BitLocker/FileVault are turned on."], ["v61HelpMsp2", "Click any Customer Health Card to jump straight into that customer's endpoints in RMM, or scroll down to export monthly billable seat counts as CSV."], ["v61HelpMsp3", "Want this as your first page on login? Go to Settings → Appearance & Map → Default Home View and pick MSP Command Dashboard."]]]);
})();;
