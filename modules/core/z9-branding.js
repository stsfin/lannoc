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
