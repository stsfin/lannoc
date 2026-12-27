/* Z9 Control Center — The settings card that exports and imports everything in one file, for a move to another computer. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, ensureCardVisibility, redrawCard, saveFile, stepUpHeaders } = window.LanMapCore;

  function mountBundleSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!grid || document.getElementById("settings-v26-bundle-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v26-bundle-card";
    card.className = "settings-card";
    card.dataset.settingsCat = "backups";
    ensureCardVisibility(card);
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📦 ${esc(t("v26BundleTitle", "Migration Bundle (Export / Import All)"))}</h2>
      </div>
      <p class="hint">${esc(t("v26BundleHint", "Export topology, settings, rack layouts, and WoL schedules into a single JSON file to migrate between Docker and Windows."))}</p>
      <div class="v24-row">
        <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;cursor:pointer">
          <input type="checkbox" id="v26-bundle-secrets" />
          <span>${esc(t("v26BundleIncSecrets", "Include saved passwords & API keys"))}</span>
        </label>
        <button type="button" class="btn primary" id="v26-bundle-export">⬇ ${esc(t("v26BundleExportBtn", "Export Bundle"))}</button>
        <label class="btn" style="cursor:pointer;margin:0">
          ⬆ ${esc(t("v26BundleImportBtn", "Import Bundle"))}
          <input type="file" id="v26-bundle-file" accept=".json,application/json" style="display:none" />
        </label>
      </div>
      <div class="hint" id="v26-bundle-msg"></div>
    `;
    grid.appendChild(card);

    card.querySelector("#v26-bundle-export")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v26-bundle-msg");
      const incSec = !!card.querySelector("#v26-bundle-secrets")?.checked;
      try {
        const headers = incSec ? await stepUpHeaders(t("v26BundleExportBtn", "Export Bundle")) : authHeaders();
        if (!headers) return;
        const j = await fetchJson(`/api/v26/bundle/export?secrets=${incSec ? "1" : "0"}`, { headers });
        const blob = new Blob([JSON.stringify(j, null, 2)], { type: "application/json;charset=utf-8" });
        saveFile(`z9-bundle-${new Date().toISOString().slice(0, 10)}.json`, blob);
        if (msg) msg.textContent = t("v26BundleExportOk", "✓ Migration bundle exported.");
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err.message}`;
      }
    });

    card.querySelector("#v26-bundle-file")?.addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const msg = card.querySelector("#v26-bundle-msg");
      try {
        const core = window.LanMapCore;
        const label = t("v26BundleImportBtn", "Import Bundle");
        let bundle = null;
        try { bundle = JSON.parse(await file.text()); } catch (_) {}
        if (!bundle?.topology && !bundle?.settings) throw new Error(t("bundleErrFile", "This is no bundle from Z9 Control Center."));
        const when = window.LanMapI18n?.formatDateTime?.(bundle.exportedAt) || bundle.exportedAt || "—";
        const ask = core.t("bundleAskAll", "Bundle from {when} with {n} devices. Its map and settings replace the ones of this server. The current map is backed up first, the settings are not. The Admin PIN stays, and so do saved passwords the bundle does not hold, unless it names another address for them.", { when, n: bundle.topology?.nodes?.length || 0 });
        if (!(await window.LanMapUI.confirm(ask, { title: label, confirmText: label, danger: true }))) return;
        const headers = await core.stepUpHeaders(label);
        if (!headers) return;
        await core.postJson("/api/v26/bundle/import", bundle, headers);
        try { localStorage.removeItem("lanmap_topology_v1"); } catch (_) {}
        if (msg) msg.textContent = t("v26BundleImportOk", "✓ Bundle imported! Reloading…");
        setTimeout(() => location.reload(), 1200);
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err.message}`;
      } finally {
        e.target.value = "";
      }
    });
  }

  function boot() {
    mountBundleSettingsCard();
    window.addEventListener("lanmap:langchange", () => redrawCard("settings-v26-bundle-card", mountBundleSettingsCard));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 550));
  else setTimeout(boot, 550);
})();
