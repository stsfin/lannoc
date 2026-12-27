/* Z9 Control Center — Audit bundles from sites without internet (Settings): export one to a USB stick, import and read them. */
(() => {
  "use strict";

  const { t, esc, ico, toast, authHeaders, rmmHeaders, fetchJson, fetchOk, newSettingsCard, drawCard, loadOrSay, press, askDelete, onTabOpen, saveFile } = window.LanMapCore;
  const ID = "settings-v61-airgap-card";
  const title = () => `${ico("hardDrive", 16)} ${esc(t("v61AirgapTitle", "Audit Bundles from Sites Without Internet"))}`;
  const when = (ts) => window.LanMapI18n.formatDateTime(ts) || String(ts || "");

  // What came with a bundle: open tickets, devices and the audit log of that site.
  function siteHtml(r) {
    const list = (name, rows) => (rows.length ? `<div style="font-weight:700;margin-top:6px">${esc(name)} (${rows.length})</div>
      <div style="max-height:220px;overflow:auto;border:1px solid var(--border,#334155);border-radius:6px;padding:4px 8px">${rows.map((x) => `<div>${esc(x.filter(Boolean).join(" · "))}</div>`).join("")}</div>` : "");
    return list(t("v69MobOpenTkts", "Open tickets"), r.tickets.map((x) => [x.title, x.hostname, x.priority]))
      + list(t("v61AirgapLog", "Audit log"), r.audit.map((x) => [when(x.ts), x.actor, x.action, x.detail || x.name || x.hostname || x.agent_id || x.raw]))
      + list(t("v69MobDevices", "Devices"), r.devices.map((x) => [x.label, x.ip, x.mac, x.category && (window.LanMapApp?.categoryLabel?.(x.category) || x.category)]));
  }

  const rowHtml = (s) => `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border,#334155);border-radius:8px;font-size:11.5px;flex-wrap:wrap">
      <div>
        <strong>${esc(s.site_tag)}</strong> <span class="badge ok">SHA-256 ✓</span>
        <span class="hint">· ${esc(t("v61AirgapCounts", "Devices: {n} · audit entries: {a}", { n: s.node_count || 0, a: s.audit_entry_count || 0 }))} · v${esc(s.app_version || "")}</span>
      </div>
      <span style="display:inline-flex;gap:4px;align-items:center">
        <span class="hint" style="font-size:10.5px">${esc(when(s.exported_at))}</span>
        <button type="button" class="btn xs" data-ag-view="${esc(s.site_id)}">${esc(t("v75AttView", "View"))}</button>
        <button type="button" class="btn xs" data-ag-del="${esc(s.site_id)}" data-name="${esc(s.site_tag)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button>
      </span>
      <div data-ag-body="${esc(s.site_id)}" hidden style="flex-basis:100%"></div>
    </div>`;

  async function readBundle(file) {
    try { return JSON.parse(await file.text()); }
    catch (_) { throw new Error(t("v61AirgapBad", "This is no complete Z9 audit bundle, or it was changed after the export.")); }
  }

  async function mount() {
    const card = newSettingsCard(ID, "backups");
    if (!card) return;
    const data = await loadOrSay(card, title(), "/api/v61/airgap/sites", mount, rmmHeaders());
    if (!data) return;
    const sites = data.sites || [];
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title()}</h3>
        <span class="badge">${sites.length} ${esc(t("v61AirgapSites", "imported sites"))}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v61AirgapDesc", "Export a SHA-256 verifiable USB Audit-Pull bundle from an air-gapped Z9 Control Center instance, or import a bundle here for centralized auditing."))}</div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
        <input type="text" id="v61-ag-tag" value="airgap-site-1" placeholder="${esc(t("v61AirgapTagPh", "Site tag (e.g. ot-plant-a)"))}" style="width:180px" />
        <button type="button" class="btn xs primary" id="v61-ag-export">${esc(t("v61AirgapExport", "Export USB Audit Bundle (.json)"))}</button>
        <button type="button" class="btn xs" id="v61-ag-import">${esc(t("v61AirgapImport", "Import USB Audit Bundle"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px">
        ${sites.map(rowHtml).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v61AirgapNone", "No air-gapped remote site bundles imported yet."))}</div>`}
      </div>`);
    press(card.querySelector("#v61-ag-export"), async () => {
      const tag = card.querySelector("#v61-ag-tag").value.trim() || "airgap-site";
      const bundle = await fetchOk("/api/v61/airgap/export-audit?site_tag=" + encodeURIComponent(tag), { headers: rmmHeaders() });
      saveFile(`z9-usb-audit-${tag.replace(/[^a-z0-9_-]/gi, "_")}.json`, new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" }));
      toast(t("v61AirgapExported", "SHA-256 verified USB Audit Bundle downloaded"), "ok");
    });
    const importBtn = card.querySelector("#v61-ag-import");
    importBtn.addEventListener("click", () => {
      const pick = Object.assign(document.createElement("input"), { type: "file", accept: ".json,application/json" });
      pick.addEventListener("change", async () => {
        importBtn.disabled = true;
        try {
          const res = await fetchOk("/api/v61/airgap/import-audit", { method: "POST", headers: authHeaders(), body: JSON.stringify(await readBundle(pick.files[0])) });
          toast(t("v61AirgapImported", "Imported {site}; the checksum matches", { site: res.site?.site_tag || "" }), "ok");
          await mount();
        } catch (e) { toast(e.message, "err"); }
        importBtn.disabled = false;
      });
      pick.click();
    });
    card.querySelectorAll("[data-ag-view]").forEach((b) => press(b, async () => {
      const box = [...card.querySelectorAll("[data-ag-body]")].find((x) => x.dataset.agBody === b.dataset.agView);
      if (box.hidden) box.innerHTML = siteHtml(await fetchJson("/api/v61/airgap/site?id=" + encodeURIComponent(b.dataset.agView), { headers: rmmHeaders() }));
      box.hidden = !box.hidden;
    }));
    card.querySelectorAll("[data-ag-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(b.dataset.name))) return;
      await fetchOk("/api/v61/airgap/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.agDel }) });
      await mount();
    }));
  }

  function init() {
    mount();
    onTabOpen("tab-settings", mount);
  }

  window.addEventListener("lanmap:langchange", () => { if (document.getElementById(ID)) mount(); });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 250));
  else setTimeout(init, 250);
})();
