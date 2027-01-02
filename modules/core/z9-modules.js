/* Z9 Control Center — Deployment profiles (Home Lite / SMB IT / Enterprise MSP) and per-module
 * feature switches: the Settings card, and hiding the top-bar tabs of modules that are switched off.
 */
(function () {
  "use strict";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k, fb) => (window.Z9I18n && typeof window.Z9I18n.t === "function" ? window.Z9I18n.t(k, fb) : (fb || k));
  // {name} placeholders filled from params (server data, counts).
  const tf = (k, fb, p) => String(t(k, fb)).replace(/\{(\w+)\}/g, (m, x) => (p && Object.prototype.hasOwnProperty.call(p, x) ? String(p[x]) : m));
  // The shared toast lives on Z9UI (window.showToast does not exist, so messages were dropped).
  const toast = (msg, kind) => { const ui = window.Z9UI; if (ui && typeof ui.toast === "function") ui.toast(msg, kind || "ok"); else console.log("[Z9 Control Center]", msg); };
  const hdrs = () => ({ "Content-Type": "application/json" });
  const api = async (url, opts) => {
    const r = await fetch(url, opts || {});
    const j = await r.json().catch(() => ({ ok: false, error: `HTTP ${r.status}` }));
    if (!r.ok || j.ok === false) {
      const msg = j.error_key ? tf(j.error_key, j.error || `HTTP ${r.status}`, j.error_params || {}) : (j.error || `HTTP ${r.status}`);
      throw new Error(msg);
    }
    return j;
  };

  // Cards outside a module's own tab that can't work without it. A card not listed here stays, so its routes name no switch.
  const MODULE_CARDS = {
    dns_zones: ["dns-control-card"],
    audit: ["settings-v46-canary-card", "settings-v59-mxtoolbox-card"],
    iot: ["settings-dirigera-card", "settings-hue-card", "settings-homey-card", "settings-ha-card"],
    rack_ipam: ["v52-rack-env-card"],
    rmm: ["settings-v56-rmm-agent-card", "settings-v62-apppatch-card", "settings-v60-mdm-card", "settings-v60-warranty-card", "settings-v30-rmm-card", "z9-phase29-card"],
    remote_desktop: ["settings-v88-rdwebrtc-card"],
    passwords: ["tab-passwords"], // made only when the sidebar is there
  };

  // ── Apply module visibility to the top bar, and the Settings card ──────────
  function applyModuleVisibility(mods) {
    if (!mods || typeof mods !== "object") return;
    const mapTab = [
      ["tab-table", "devices"],
      ["tab-rack", "rack_ipam"],
      ["tab-ipam", "rack_ipam"],
      ["tab-zigbee", "iot"],
      ["tab-services", "services_view"],
      ["tab-stats", "stats"],
      ["tab-audit", "audit"],
      ["tab-flows", "flows"],
      ["tab-rmm", "rmm"],
    ];
    for (const [id, key] of mapTab) {
      const el = document.getElementById(id);
      if (el) el.style.display = mods[key] === false ? "none" : "";
    }
    // A style rule, because some cards are drawn later, and the Settings page shows and hides cards by itself.
    let st = document.getElementById("z9-modules-off");
    if (!st) { st = document.createElement("style"); st.id = "z9-modules-off"; document.head.appendChild(st); }
    const off = Object.keys(mods).filter((k) => mods[k] === false);
    const sel = off.flatMap((k) => [...(MODULE_CARDS[k] || []).flatMap((id) => [`#${id}`, `[data-waits-for="${id}"]`]), `[data-module-key="${k}"]`]);
    st.textContent = sel.length ? `${sel.join(",")}{display:none!important}` : "";
    window.Z9_ENABLED_MODULES = mods;
  }

  let _renderModules = null;
  async function mountModulesCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("z9-modules-card");
    if (card) {
      if (_renderModules) _renderModules();
      return;
    }
    card = document.createElement("div");
    card.className = "settings-card hidden";
    card.id = "z9-modules-card";
    card.dataset.v26Cat = "customization";
    card.dataset.settingsCat = "customization";
    card.style.order = "2";
    grid.appendChild(card);
    window._refreshSettingsHub?.();

    const render = async () => {
      let data;
      try { data = await api("/api/v56/modules"); } catch (_) { return; }
      const mods = data.modules || {};
      applyModuleVisibility(mods);
      window.dispatchEvent(new CustomEvent("z9:modules", { detail: data }));
      const labels = {
        devices: t("modDevices", "Devices Table"), rack_ipam: t("modRackIpam", "Rack & IPAM"), iot: t("modIot", "IoT / Zigbee"),
        services_view: t("modServices", "Services View"), stats: t("modStats", "Stats & Timeline"), audit: t("modAudit", "Security & Audit"),
        flows: t("searchAllGrpFlows", "Automation Flows"), rmm: t("modRmm", "RMM Agents"), remote_desktop: t("epPageRdBtn", "Remote Desktop"),
        patching: t("epPageTabPatching", "Patching"), ops_radars: t("modRadars", "Ops Radars (TLS/Docker/WAN)"),
        psa_billing: t("psaTabPsa", "PSA & Invoicing"), portal: t("portalTabPortal", "Customer Portal"), integrations: t("rmmHelpTabInt", "M365 & EDR"),
        dns_zones: t("modDnsZones", "DNS Zones & ACME"), passwords: t("pwManager", "Password manager"),
      };
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>🧩 ${esc(t("modTitle", "Deployment Profile & Modular Features"))}</h2>
          <span class="v24-pill ok" style="font-size:10.5px">${esc(({ home_lite: t("modProfHome", "Home Lite (Minimal)"), smb_it: t("modProfSmb", "SMB IT"), enterprise_msp: t("modProfEnt", "Enterprise MSP (Full)") })[data.profile || "enterprise_msp"] || data.profile)}</span>
        </div>
        <p class="hint" style="margin:0 0 8px;font-size:12px">${esc(t("modDesc", "Scale Z9 Control Center from an ultra-lean Home/Raspberry Pi NOC to a full Enterprise MSP platform by enabling only the modules you need."))}</p>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">
          <button type="button" class="btn xs ${data.profile === "home_lite" ? "primary" : ""}" data-prof="home_lite">${esc(t("modProfHome", "Home Lite (Minimal)"))}</button>
          <button type="button" class="btn xs ${data.profile === "smb_it" ? "primary" : ""}" data-prof="smb_it">${esc(t("modProfSmb", "SMB IT"))}</button>
          <button type="button" class="btn xs ${data.profile === "enterprise_msp" ? "primary" : ""}" data-prof="enterprise_msp">${esc(t("modProfEnt", "Enterprise MSP (Full)"))}</button>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:6px;font-size:12px">
          ${Object.entries(labels).map(([k, lbl]) => `<label class="check-row"><input type="checkbox" class="v281-chk" data-k="${k}" ${mods[k] !== false ? "checked" : ""} /> ${esc(lbl)}</label>`).join("")}
        </div>
        <div style="margin-top:10px">
          <button type="button" class="btn xs primary" id="v281-save">${esc(t("modSaveBtn", "Save Module Selection"))}</button>
        </div>`;
      card.querySelectorAll("[data-prof]").forEach((b) => b.addEventListener("click", async () => {
        try {
          await api("/api/v56/modules/save", { method: "POST", headers: hdrs(), body: JSON.stringify({ profile: b.dataset.prof }) });
          toast(t("modSavedToast", "Deployment profile applied."));
          render();
        } catch (e) { toast(e.message, "err"); }
      }));
      card.querySelector("#v281-save")?.addEventListener("click", async () => {
        const next = { map: true };
        card.querySelectorAll(".v281-chk").forEach((c) => { next[c.dataset.k] = Boolean(c.checked); });
        try {
          await api("/api/v56/modules/save", { method: "POST", headers: hdrs(), body: JSON.stringify({ modules: next }) });
          toast(t("modSavedToast", "Deployment profile applied."));
          render();
        } catch (e) { toast(e.message, "err"); }
      });
    };
    _renderModules = render;
    render();
  }

  window.Z9Modules = { mountModulesCard, applyModuleVisibility };
  const _boot = () => {
    setTimeout(mountModulesCard, 350);
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(mountModulesCard, 120));
  };
  if (document.readyState === "loading") window.addEventListener("DOMContentLoaded", _boot);
  else _boot();
})();
