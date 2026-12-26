/* Z9 Control Center — Backups to a folder, WebDAV or S3: the settings, sending one now, and restoring from a file. */
(() => {
  "use strict";

  const { t, fetchJson, serverText, showBoxMsg, askServer, cardButton, fillFields, sendCard, notLoaded } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  function fmtSizeKb(bytes) {
    const b = Number(bytes) || 0;
    if (b < 1024) return `${b} B`;
    return `${(b / 1024).toFixed(1)} KB`;
  }

  let offsiteLoaded = false;

  async function loadOffsiteBackupConfig() {
    if (!byId("v78-offsite-type")) return;
    try {
      const c = (await fetchJson("/api/backups/offsite-config")).config || {};
      offsiteLoaded = true;
      fillFields({
        "v78-offsite-enabled": c.enabled,
        "v78-offsite-type": c.target_type || "local_folder",
        "v78-offsite-keep": c.keep_count || 14,
        "v78-offsite-enc": c.encrypt !== false,
        "v78-offsite-pass": "",
        "v78-offsite-local-path": c.local_path,
        "v78-offsite-dav-url": c.webdav_url,
        "v78-offsite-dav-user": c.webdav_user,
        "v78-offsite-dav-pass": "",
        "v78-offsite-s3-ep": c.s3_endpoint,
        "v78-offsite-s3-bucket": c.s3_bucket,
        "v78-offsite-s3-prefix": c.s3_prefix || "lannoc-backups/",
        "v78-offsite-s3-region": c.s3_region || "us-east-1",
        "v78-offsite-s3-ak": c.s3_access_key,
        "v78-offsite-s3-sk": "",
      });
      const stEl = byId("v78-offsite-status");
      if (stEl) stEl.textContent = c.enabled ? (c.last_sync_ok === false ? t("errorLabel", "Error") : t("v48Enabled", "Enabled")) : t("v75Off", "Off");
      const lastEl = byId("v78-offsite-last");
      if (lastEl) lastEl.textContent = c.last_sync_at ? `${t("lastSyncLabel", "Last sync")}: ${window.LanMapI18n?.formatDateTime?.(c.last_sync_at) || c.last_sync_at}${c.last_file ? ` (${c.last_file})` : ""}${c.last_sync_error ? ` · ${serverText(c.last_sync_error_key, c.last_sync_error, c.last_sync_error_params)}` : ""}` : "";
      toggleOffsiteTargetFields();
    } catch (_) {} // Save says that nothing is loaded; the next visit to Settings asks again
  }

  function toggleOffsiteTargetFields() {
    const typ = byId("v78-offsite-type")?.value || "local_folder";
    const loc = byId("v78-offsite-local-fields");
    const dav = byId("v78-offsite-webdav-fields");
    const s3 = byId("v78-offsite-s3-fields");
    if (loc) loc.style.display = typ === "local_folder" ? "grid" : "none";
    if (dav) dav.style.display = typ === "webdav" ? "grid" : "none";
    if (s3) s3.style.display = typ === "s3" ? "grid" : "none";
  }

  async function saveOffsiteBackupConfig() {
    if (!offsiteLoaded) { loadOffsiteBackupConfig(); throw notLoaded(); }
    const body = {
      enabled: !!byId("v78-offsite-enabled")?.checked,
      target_type: byId("v78-offsite-type")?.value || "local_folder",
      keep_count: Number(byId("v78-offsite-keep")?.value || 14),
      encrypt: !!byId("v78-offsite-enc")?.checked,
      passphrase: byId("v78-offsite-pass")?.value || "__KEEP__",
      local_path: byId("v78-offsite-local-path")?.value || "",
      webdav_url: byId("v78-offsite-dav-url")?.value || "",
      webdav_user: byId("v78-offsite-dav-user")?.value || "",
      webdav_password: byId("v78-offsite-dav-pass")?.value || "__KEEP__",
      s3_endpoint: byId("v78-offsite-s3-ep")?.value || "",
      s3_bucket: byId("v78-offsite-s3-bucket")?.value || "",
      s3_prefix: byId("v78-offsite-s3-prefix")?.value || "lannoc-backups/",
      s3_region: byId("v78-offsite-s3-region")?.value || "us-east-1",
      s3_access_key: byId("v78-offsite-s3-ak")?.value || "",
      s3_secret_key: byId("v78-offsite-s3-sk")?.value || "__KEEP__",
    };
    await sendCard("v78-offsite-backup-wrap", () => askServer("/api/backups/offsite-config", body));
    showBoxMsg("v78-offsite-msg", "ok", `✓ ${t("offsiteSaved", "Offsite backup settings saved.")}`);
    loadOffsiteBackupConfig();
  }

  async function runOffsiteBackupSyncNow() {
    try {
      const res = await askServer("/api/backups/offsite-sync", {});
      showBoxMsg("v78-offsite-msg", "ok", `✓ ${t("offsiteSynced", "Offsite backup uploaded")}: ${res.file || ""} (${fmtSizeKb(res.bytes)})`);
    } finally { loadOffsiteBackupConfig(); }
  }

  // A backup file from the folder, WebDAV or S3 back in: first a look at what is in it, then a question, then the restore
  async function restoreFromOffsiteFile(file) {
    const core = window.LanMapCore;
    const label = t("offsiteRestoreBtn", "Restore from Offsite Backup");
    const btn = byId("v78-offsite-restore");
    btn.disabled = true;
    showBoxMsg("v78-offsite-msg", "", "");
    try {
      const data = await new Promise((resolve, reject) => {
        const rd = new FileReader();
        rd.onload = () => resolve(String(rd.result).split(",")[1] || "");
        rd.onerror = () => reject(rd.error);
        rd.readAsDataURL(file);
      });
      const body = { data, passphrase: byId("v78-offsite-restore-pass").value };
      const found = await core.postJson("/api/backups/offsite-restore", { ...body, check: true });
      const when = window.LanMapI18n?.formatDateTime?.(found.createdAt) || found.createdAt;
      const ask = core.serverText("offsiteRestoreAsk", "Backup from {when} with {n} devices. Replace the map of this server with it? The current map is backed up first.", { when, n: found.devices });
      if (!(await window.LanMapUI.confirm(ask, { title: label, confirmText: label, danger: true }))) return;
      const headers = await core.stepUpHeaders(label, "/api/backups/offsite-restore");
      if (!headers) return;
      await core.postJson("/api/backups/offsite-restore", { ...body, settings: byId("v78-offsite-restore-set").checked, endpoints: byId("v78-offsite-restore-ep").checked }, headers);
      window.location.reload();
    } catch (err) {
      showBoxMsg("v78-offsite-msg", "err", err.message);
    } finally {
      btn.disabled = false;
    }
  }

  byId("v78-offsite-type")?.addEventListener("change", toggleOffsiteTargetFields);
  cardButton("v78-offsite-save", "v78-offsite-msg", saveOffsiteBackupConfig);
  cardButton("v78-offsite-sync", "v78-offsite-msg", runOffsiteBackupSyncNow, ["offsiteUploading", "Uploading the backup…"]);
  byId("v78-offsite-restore")?.addEventListener("click", () => byId("v78-offsite-restore-file")?.click());
  byId("v78-offsite-restore-file")?.addEventListener("change", (ev) => {
    const file = ev.target.files?.[0];
    ev.target.value = "";
    if (file) restoreFromOffsiteFile(file);
  });

  // Shown to administrators only: asked again after a sign-in
  window.addEventListener("lanmap:signed-in", loadOffsiteBackupConfig);
  window.addEventListener("lanmap:tab", (e) => { if (e.detail === "settings") loadOffsiteBackupConfig(); });
})();
