/* Z9 Control Center — Blocklist check of the public address, domains and mail servers: the card on Audit, and the one in Settings →
 * Security with the MXToolbox key. */
(() => {
  "use strict";

  const { t, esc, ico, toast, postJson, statsCard, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.LanMapCore;
  const URL = "/api/v59/dnsbl-audit";

  // No answer is neither listed nor clean.
  const dnsblOpen = (r) => !r.resolved_ip || (r.unchecked_zones || []).length > 0;
  const dnsblColor = (r) => (r.listed ? "var(--red)" : dnsblOpen(r) ? "var(--amber)" : "var(--green)");
  const dnsblKind = (kind) => (kind === "domain" ? t("expDomain", "Domain") : kind === "mail" ? t("dnsblMail", "Mail server") : "WAN IP");
  const dnsblText = (r) => {
    if (r.listed) return t("dnsblListed", "Listed: {zones}", { zones: (r.listed_zones || []).join(", ") });
    if (!r.resolved_ip) return t("dnsblNoAddress", "The name has no address");
    const parts = [];
    if (r.dnsbl_checked) parts.push(t("dnsblClean", "Not listed ({n} blocklists)", { n: r.dnsbl_checked }) + (r.mxtoolbox?.ok ? " + MXToolbox" : ""));
    if ((r.unchecked_zones || []).length) parts.push(t("dnsblUnchecked", "No answer from: {zones}", { zones: r.unchecked_zones.join(", ") }));
    return parts.join(" · ");
  };

  // Runs the work of a button of one card, then draws both: they show the same settings.
  const work = (card, sel, mount, fn, done) => press(card.querySelector(sel), async () => {
    await fn();
    toast(done(), "ok");
    await mount(true);
    await (mount === mountAuditCard ? mountSettingsCard : mountAuditCard)();
  });
  const saved = () => t("saved", "Saved");
  const checked = () => t("v59DnsblDone", "DNSBL & Mailhost audit complete");

  async function mountAuditCard(fresh) {
    const card = statsCard("audit-grid", "v59-dnsbl-audit-card");
    if (!card) return;
    card.style.cssText = "min-width:0;max-width:100%;overflow:hidden;box-sizing:border-box";
    const title = `${ico("shield", 15)} ${esc(t("v59DnsblTitle", "BGP / ASN, DNSBL & Mailhost Blacklist Audit"))}`;
    const d = await loadOrSay(card, title, URL, mountAuditCard);
    if (!d) return;
      const cfg = d.config || {};
      const domStr = (cfg.domains || []).join(", ");
      const open = (d.results || []).some((r) => dnsblOpen(r));
      const badgeCol = (d.total_listed || 0) > 0 ? "var(--red)" : open || !(d.results || []).length ? "var(--amber)" : "var(--green)";
      const rows = (d.results || []).map((r) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:5px 0;border-bottom:1px solid var(--border);font-size:12px">
          <span><b>${esc(r.target)}</b> ${r.resolved_ip && r.resolved_ip !== r.target ? `<span class="hint">(${esc(r.resolved_ip)})</span>` : ""} <span class="badge" style="font-size:10px">${esc(dnsblKind(r.kind))}</span></span>
          <span style="color:${dnsblColor(r)};font-weight:700">${esc(dnsblText(r))}</span>
        </div>
      `).join("") || `<div class="hint" style="font-size:12px">${esc(t("v59DnsblEmpty", "Add domains or mailhosts below and click Run Audit to check Spamhaus, SpamCop, Barracuda, and MXToolbox."))}</div>`;
    drawCard(card, `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${title}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol}">${esc(t("dnsblListedCount", "{n} listed", { n: d.total_listed || 0 }))}</span>
            ${d.asn_changed ? `<span class="badge warn">${esc(t("dnsblAsnChanged", "The provider (ASN) changed"))}</span>` : ""}
          </div>
          <button type="button" class="btn xs primary" id="v59-dnsbl-run">${ico("search", 12)} ${esc(t("v59RunAuditBtn", "Run Audit"))}</button>
        </div>
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">
          ${d.wan_ip ? `WAN IP: <b>${esc(d.wan_ip)}</b> · ASN: <b>${esc(d.wan_asn || "—")}</b> · ` : ""}
          MXToolbox API: <b>${esc(cfg.mxtoolbox_configured ? t("configured", "Configured") : t("optionalLabel", "optional"))}</b>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:6px;margin-bottom:6px">
          <input id="v59-dnsbl-doms" type="text" value="${esc(domStr)}" placeholder="${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}" />
          <input id="v59-dnsbl-mxt" type="password" autocomplete="new-password" value="${cfg.mxtoolbox_configured ? "__KEEP__" : ""}" placeholder="${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}" />
          <button type="button" class="btn xs" id="v59-dnsbl-save">${esc(t("saveBtn", "Save"))}</button>
        </div>
        <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px;font-size:12px">
          <label style="display:inline-flex;align-items:center;gap:6px">
            <span class="hint">${esc(t("dnsblSchedLabel", "Auto-check:"))}</span>
            <select id="v59-dnsbl-sched" style="width:auto;padding:2px 6px;font-size:12px">
              <option value="0" ${Number(cfg.schedule_hours || 0) === 0 ? "selected" : ""}>${esc(t("dnsblSchedManual", "Manual only"))}</option>
              <option value="1" ${Number(cfg.schedule_hours) === 1 ? "selected" : ""}>${esc(t("dnsblSched1h", "Every 1 hour"))}</option>
              <option value="6" ${Number(cfg.schedule_hours) === 6 ? "selected" : ""}>${esc(t("dnsblSched6h", "Every 6 hours"))}</option>
              <option value="12" ${Number(cfg.schedule_hours) === 12 ? "selected" : ""}>${esc(t("dnsblSched12h", "Every 12 hours"))}</option>
              <option value="24" ${Number(cfg.schedule_hours) === 24 ? "selected" : ""}>${esc(t("dnsblSched24h", "Every 24 hours"))}</option>
            </select>
          </label>
          <label style="display:inline-flex;align-items:center;gap:6px;cursor:pointer">
            <input id="v59-dnsbl-alert" type="checkbox" ${cfg.alert_on_listed !== false ? "checked" : ""} />
            <span>${esc(t("dnsblAlertOnListed", "Alert when listed"))}</span>
          </label>
        </div>
        <div>${rows}</div>
    `, fresh);
    const val = (id) => card.querySelector(`#v59-dnsbl-${id}`).value;
    const save = () => postJson(`${URL}/config`, { domains: val("doms"), mxtoolbox_api_key: val("mxt"), schedule_hours: Number(val("sched")), alert_on_listed: card.querySelector("#v59-dnsbl-alert").checked });
    work(card, "#v59-dnsbl-save", mountAuditCard, save, saved);
    work(card, "#v59-dnsbl-run", mountAuditCard, async () => { await save(); await postJson(`${URL}/run`, {}); }, checked);
  }

  async function mountSettingsCard(fresh) {
    const card = newSettingsCard("settings-v59-mxtoolbox-card", "security");
    if (!card) return;
    const title = `${ico("shield", 16)} ${esc(t("v59DnsblTitle", "DNSBL, Custom Domain & MXToolbox API"))}`;
    const cfg = (await loadOrSay(card, title, URL, mountSettingsCard))?.config;
    if (!cfg) return;
    const domStr = (cfg.domains || []).join(", ");
    drawCard(card, `
        <div class="settings-card-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${title}</h3>
          <span class="badge ${cfg.mxtoolbox_configured ? "ok" : ""}">MXToolbox: ${esc(cfg.mxtoolbox_configured ? t("configured", "Configured") : t("optionalLabel", "optional"))}</span>
        </div>
        <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v59DnsblEmpty", "Add domains or mailhosts below and click Run Audit to check Spamhaus, SpamCop, Barracuda, and MXToolbox."))}</div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span>${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}</span>
            <input id="v59-set-mxt-key" type="password" autocomplete="new-password" value="${cfg.mxtoolbox_configured ? "__KEEP__" : ""}" placeholder="${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}" />
          </label>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span>${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}</span>
            <input id="v59-set-mxt-doms" type="text" value="${esc(domStr)}" placeholder="${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}" />
          </label>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn xs primary" id="v59-set-mxt-save">${esc(t("saveBtn", "Save"))}</button>
          <button type="button" class="btn xs" id="v59-set-mxt-run">${ico("search", 12)} ${esc(t("v59RunAuditBtn", "Run Audit"))}</button>
          <button type="button" class="btn xs" id="v59-set-mxt-audit">${esc(t("v46OpenAuditBtn", "Open in Audit ↗"))}</button>
        </div>
    `, fresh);
    const save = () => postJson(`${URL}/config`, { domains: card.querySelector("#v59-set-mxt-doms").value, mxtoolbox_api_key: card.querySelector("#v59-set-mxt-key").value });
    work(card, "#v59-set-mxt-save", mountSettingsCard, save, saved);
    work(card, "#v59-set-mxt-run", mountSettingsCard, async () => { await save(); await postJson(`${URL}/run`, {}); }, checked);
    card.querySelector("#v59-set-mxt-audit").addEventListener("click", () => {
      document.getElementById("tab-audit")?.click();
      setTimeout(() => document.getElementById("v59-dnsbl-audit-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 220);
    });
  }

  keepCard(mountAuditCard, "tab-audit");
  keepCard(mountSettingsCard);
})();
