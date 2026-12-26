/* Z9 Control Center — Snapshots of the map: the list with download and restore, the schedule, and a copy to Google Drive. */
(() => {
  "use strict";

  const { t, esc, errorFrom, serverText, saveFile, showBoxMsg, fillFields, onSettings, saveSettings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  let backupsCache = [];
  const sizeText = (bytes) => ((bytes || 0) < 1024 ? `${bytes || 0} B` : `${(bytes / 1024).toFixed(1)} KB`);

  function renderBackupsList(backups) {
    backupsCache = Array.isArray(backups) ? backups : [];
    const countEl = byId("backups-count");
    const listEl = byId("backups-list");
    if (countEl) {
      const unit = backupsCache.length === 1 ? t("ui.snapshotSingular", "snapshot") : t("ui.snapshotPlural", "snapshots");
      countEl.textContent = `${backupsCache.length} ${unit}`;
    }
    if (!listEl) return;

    if (!backupsCache.length) {
      listEl.innerHTML = `<div class="hint">${t("ui.noBackupsYet", "No topology snapshots saved yet. Click <b>📸 Create Snapshot</b> or save topology changes to create one.")}</div>`;
      return;
    }

    const nodesUnit = t("ui.nodesUnit", "nodes");
    const linksUnit = t("ui.linksUnit", "links");
    const dlTxt = t("ui.downloadBtn", "⬇ Download");
    const resTxt = t("ui.restoreBtn", "↺ Restore");
    listEl.innerHTML = backupsCache.map(b => {
      const savedStr = window.LanMapApp?.formatScanTime ? window.LanMapApp.formatScanTime(b.savedAt) : (b.savedAt || "");
      return `<div class="backup-row">
        <div style="min-width:0;flex:1">
          <div style="font-size:12.5px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(b.name)}</div>
          <div class="hint" style="font-size:11px">v${esc(b.version ?? "?")} · ${esc(savedStr)} · ${Number(b.nodeCount) || 0} ${esc(nodesUnit)} · ${Number(b.linkCount) || 0} ${esc(linksUnit)} · ${esc(sizeText(b.sizeBytes))}</div>
        </div>
        <div style="display:flex;gap:6px;flex-shrink:0">
          <button type="button" class="btn xs btn-download-backup" data-backup-name="${esc(b.name)}" title="${esc(t("ui.downloadSnapshotTitle", "Download snapshot JSON"))}">${esc(dlTxt)}</button>
          <button type="button" class="btn xs primary btn-restore-backup" data-backup-name="${esc(b.name)}">${esc(resTxt)}</button>
        </div>
      </div>`;
    }).join("");
  }

  async function loadBackupsList() {
    try {
      renderBackupsList((await window.LanMapCore.fetchOk("/api/backups")).backups);
    } catch (err) {
      const why = err.status ? `⚠ ${err.message}` : serverText("backupsUnavailOffline", "Backups unavailable while server is unreachable.");
      const countEl = byId("backups-count");
      const listEl = byId("backups-list");
      if (countEl) countEl.textContent = err.status ? "—" : serverText("offlineWord", "Offline");
      if (listEl) listEl.innerHTML = `<div class="hint">${esc(why)}</div>`;
    }
  }

  async function createManualBackup() {
    showBoxMsg("set-backups-msg", "info", t("ui.creatingSnapshot", "Creating topology snapshot…"));
    const btn = byId("btn-create-backup");
    if (btn) btn.disabled = true;
    try {
      const resp = await fetch("/api/backups", { method: "POST" });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);
      renderBackupsList(res.backups || []);
      showBoxMsg("set-backups-msg", "ok", `${t("ui.createdSnapshot", "✓ Created snapshot")} ${res.backup?.name || ""}.`);
    } catch (err) {
      showBoxMsg("set-backups-msg", "err", err.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function downloadBackupByName(name) {
    if (!name) return;
    try {
      const resp = await fetch(`/api/backups/download?name=${encodeURIComponent(name)}`);
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw errorFrom(err, resp.status);
      }
      saveFile(name, await resp.blob());
    } catch (err) {
      showBoxMsg("set-backups-msg", "err", err.message);
    }
  }

  async function restoreBackupByName(name) {
    if (!name) return;
    if (!(await window.LanMapUI.confirm(t("ui.confirmRestoreBackup", 'Restore topology snapshot "{name}"? Your current topology.json will be backed up automatically first.').replace("{name}", name), { danger: true }))) {
      return;
    }
    try {
      const resp = await fetch("/api/backups/restore", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok || !res.topology) {
        throw errorFrom(res, resp.status);
      }
      if (!res.topology.customIcons || typeof res.topology.customIcons !== "object") {
        res.topology.customIcons = {};
      }
      window.LanMapApp?.setData(res.topology);
      window.LanMapApp?.saveData(false);
      window.LanMapApp?.setDirty(false);
      window.LanMapApp?.render();
      window.LanMapApp?.renderInspector();
      window.LanMapApp?.renderNewDevices();
      window.LanMapApp?.renderCustomIconsGallery();
      if (Array.isArray(res.backups)) renderBackupsList(res.backups);
      else await loadBackupsList();
      const done = t("ui.restoredTopoBanner", "↺ Restored topology v{ver} from {name}").replace("{ver}", String(res.version)).replace("{name}", name);
      showBoxMsg("set-backups-msg", "ok", done);
      window.LanMapApp?.flashBanner(done, 5500);
    } catch (err) {
      showBoxMsg("set-backups-msg", "err", err.message);
    }
  }

  const createBakBtn = byId("btn-create-backup");
  if (createBakBtn) createBakBtn.addEventListener("click", createManualBackup);

  const bakList = byId("backups-list");
  if (bakList) {
    bakList.addEventListener("click", (e) => {
      const dlBtn = e.target.closest(".btn-download-backup");
      if (dlBtn && dlBtn.dataset.backupName) {
        downloadBackupByName(dlBtn.dataset.backupName);
        return;
      }
      const btn = e.target.closest(".btn-restore-backup");
      if (btn && btn.dataset.backupName) {
        restoreBackupByName(btn.dataset.backupName);
      }
    });
  }

  const runCloudBackup = async (btn, msgElId, resetText) => {
    const msgEl = byId(msgElId);
    if (btn) { btn.disabled = true; btn.textContent = t("ui.uploadingBtn", "⏳ Uploading…"); }
    try {
      const resp = await fetch("/api/cloud-backup", { method: "POST" });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);
      if (msgEl) {
        msgEl.classList.remove("hidden", "err", "info");
        msgEl.classList.add("ok");
        msgEl.textContent = `${t("ui.gdriveUploaded", "✓ Uploaded to Google Drive")}: ${res.fileName || res.message || ""}`;
      }
    } catch (err) {
      if (msgEl) {
        msgEl.classList.remove("hidden", "ok", "info");
        msgEl.classList.add("err");
        const rawErr = String(err?.message || "");
        const errTxt = /failed to fetch/i.test(rawErr) ? t("ui.failedToFetch", rawErr) : rawErr;
        msgEl.textContent = `⚠ ${errTxt}`;
      }
    } finally {
      if (btn && btn.isConnected) { btn.disabled = false; btn.textContent = resetText(); }
    }
  };

  byId("btn-cloud-backup")?.addEventListener("click", () =>
    runCloudBackup(byId("btn-cloud-backup"), "set-backups-msg", () => t("ui.cloudBackupBtn", "☁ Cloud Backup (Google Drive)"))
  );

  onSettings((res) => {
    const autoBakSel = byId("set-auto-backup");
    if (autoBakSel && res.autoBackupHours !== undefined && res.autoBackupHours !== null) {
      const valStr = String(res.autoBackupHours);
      if (![...autoBakSel.options].some(o => o.value === valStr)) {
        const opt = document.createElement("option");
        opt.value = valStr;
        opt.textContent = t("ui.everyHoursOpt", "Every {h}h").replace("{h}", valStr);
        autoBakSel.appendChild(opt);
      }
      fillFields({ "set-auto-backup": valStr });
    }
    const cloudBakSel = byId("set-cloud-auto-backup");
    if (cloudBakSel && res.cloudAutoBackupHours !== undefined && res.cloudAutoBackupHours !== null) {
      fillFields({ "set-cloud-auto-backup": res.cloudAutoBackupHours });
    }
    const cloudLastEl = byId("cloud-auto-last");
    if (cloudLastEl) {
      const last = Number(res.cloudAutoBackupHours) > 0 ? res.cloudAutoBackupLast : null;
      cloudLastEl.style.display = last ? "" : "none";
      cloudLastEl.style.color = last && !last.ok ? "var(--danger, #f87171)" : "";
      cloudLastEl.textContent = !last ? "" : last.ok
        ? t("gdriveAutoLastOk", "Last scheduled Google Drive backup: {when}").replace("{when}", () => window.LanMapI18n?.formatDateTime?.(last.at) || new Date(last.at).toLocaleString())
        : t("gdriveAutoLastFail", "The last scheduled Google Drive backup failed: {error}").replace("{error}", () => serverText(last.errorKey, last.error, last.errorParams));
    }
  });

  for (const [id, key] of [["set-auto-backup", "autoBackupHours"], ["set-cloud-auto-backup", "cloudAutoBackupHours"]]) {
    byId(id)?.addEventListener("change", async () => {
      try {
        await saveSettings(id, { [key]: Number(byId(id).value) || 0 });
        showBoxMsg("set-backups-msg", "ok", serverText("autoBackupSaved", "✓ Auto-backup schedule saved."));
      } catch (err) {
        showBoxMsg("set-backups-msg", "err", `${serverText("saveFailed", "Failed to save settings")}: ${err.message}`);
      }
    });
  }

  window.addEventListener("lanmap:tab", (e) => { if (e.detail === "settings") loadBackupsList(); });

  // Every saved map makes a snapshot
  window.LanMapMapBackups = { onMapSaved: () => { if (window.LanMapApp?.getActiveTab() === "settings") loadBackupsList(); } };
})();
