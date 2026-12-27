/* Z9 Control Center — The settings card for backups to TrueNAS and Google Drive. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, onClick, errorFrom, saveFile, serverText } = window.LanMapCore;

  const post = (url, body) => fetchJson(url, { method: "POST", headers: authHeaders(), body: JSON.stringify(body || {}) });
  const when = (ts) => (ts ? window.LanMapI18n?.formatTs?.(ts) ?? ts : "");
  const say = (el, text) => { if (el) el.textContent = text; };

  async function mountCloudBackupCard() {
    const view = document.getElementById("settings-view");
    if (!view) return;
    let card = document.getElementById("v52-cloud-backup-card");
    if (!card) {
      const anchor = view.querySelector(".settings-grid") || view.querySelector("#settings-gdrive-card")?.parentNode || view;
      card = document.createElement("div");
      card.id = "v52-cloud-backup-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "backups";
      card.dataset.settingsCat = "backups";
      anchor.appendChild(card);
    }
    await refreshCloudBackupCard(card);
    window._refreshSettingsHub?.();
  }

  async function refreshCloudBackupCard(card) {
    if (!card) return;
    let d = { config: {} };
    let failed = "";
    try { d = await fetchJson("/api/v52/cloud-backup/config"); } catch (e) { failed = "❌ " + e.message; }
    const c = d.config || {};
    const off = failed ? "disabled" : "";  // without the saved settings the fields are empty, and saving them would clear the addresses
    // Saved passwords stay on the server: the field says that there is one, and leaving it empty keeps it.
    const secretPh = (name, label) => esc((c.saved || []).includes(name) ? `${label} (${t("v82Saved", "Saved")})` : label);
    const lastRun = (target) => {
      const run = (c.history || []).find((h) => h.target === target);
      if (!run) return esc(t("v52CbNotRun", "Not run yet."));
      return `${run.ok ? "✅" : "❌"} ${esc(when(run.ts))} · ${esc(run.ok ? run.file : serverText(run.error_key, run.message, run.error_params))}`;
    };
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>☁️ ${esc(t("v52CbTitle", "TrueNAS & Google Drive Automated Backups"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v52-cb-zip">⬇ ${esc(t("v52CbZipBtn", "Download ZIP"))}</button>
          <button type="button" class="btn xs" id="v52-cb-run-tn" ${off}>🗄️ ${esc(t("v52CbRunTn", "Backup to TrueNAS"))}</button>
          <button type="button" class="btn xs" id="v52-cb-run-gd" ${off}>📁 ${esc(t("v52CbRunGd", "Backup to Google Drive"))}</button>
          <button type="button" class="btn xs primary" id="v52-cb-save" ${off}>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:10px">${esc(t("v52CbHint", "Automatically archive settings.json, topology.json, rack layouts, branding logos, and state snapshots into a ZIP bundle pushed to TrueNAS (WebDAV / SFTP / API) and/or Google Drive."))} ${esc(t("cbSecretsNote", "The ZIP also holds saved passwords and keys, so keep it in a private place."))}</p>
      <div class="v24-row" style="margin-bottom:10px;gap:10px;align-items:center">
        <label style="cursor:pointer;font-size:12px"><input id="v52-cb-sched" type="checkbox" ${c.scheduleEnabled ? "checked" : ""} /> ${esc(t("v52CbSchedLbl", "Daily Schedule"))}</label>
        <input id="v52-cb-time" type="time" value="${esc(c.scheduleTime || "03:00")}" style="width:110px" />
        <span class="hint" style="font-size:11.5px">${esc(t("v52CbRetLbl", "Retention"))}:</span>
        <input id="v52-cb-ret" type="number" min="1" max="90" value="${Number(c.retentionCount || 14)}" style="width:62px" />
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface,#0b1120)">
          <label style="display:flex;align-items:center;gap:6px;font-weight:700;font-size:12.5px;margin-bottom:6px;cursor:pointer">
            <input id="v52-tn-en" type="checkbox" ${c.truenasEnabled ? "checked" : ""} /> <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="var(--accent,currentColor)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="12" x2="2" y2="12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/><line x1="6" y1="16" x2="6.01" y2="16"/><line x1="10" y1="16" x2="10.01" y2="16"/></svg> ${esc(t("v52CbTnTarget", "TrueNAS Target"))}
          </label>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v52-tn-mode" class="btn xs"><option value="webdav" ${c.truenasMode === "webdav" ? "selected" : ""}>WebDAV</option><option value="sftp" ${c.truenasMode === "sftp" ? "selected" : ""}>SFTP</option><option value="api" ${c.truenasMode === "api" ? "selected" : ""}>HTTP / S3</option></select>
            <input id="v52-tn-url" type="text" value="${esc(c.truenasUrl || "")}" placeholder="https://truenas.lan:8081/backups" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <input id="v52-tn-host" type="text" value="${esc(c.truenasHost || "")}" placeholder="SFTP Host (truenas.lan)" style="flex:1" />
            <input id="v52-tn-path" type="text" value="${esc(c.truenasPath || "/lannoc-backups")}" placeholder="/mnt/pool/backups" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:4px;gap:6px">
            <input id="v52-tn-user" type="text" value="${esc(c.truenasUser || "")}" placeholder="${esc(t("v52GwUserPh", "Username"))}" style="flex:1" />
            <input id="v52-tn-pass" type="password" autocomplete="new-password" placeholder="${secretPh("truenasPass", t("v52CbPassKeyPh", "Password / API Key"))}" style="flex:1" />
          </div>
          <div class="hint" style="font-size:10.5px">${lastRun("truenas")}</div>
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface,#0b1120)">
          <label style="display:flex;align-items:center;gap:6px;font-weight:700;font-size:12.5px;margin-bottom:6px;cursor:pointer">
            <input id="v52-gd-en" type="checkbox" ${c.gdriveEnabled ? "checked" : ""} /> <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="var(--accent,currentColor)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg> ${esc(t("v52CbGdTarget", "Google Drive Target"))}
          </label>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <input id="v52-gd-fid" type="text" value="${esc(c.gdriveFolderId || "")}" placeholder="${esc(t("v52CbGdFidPh", "Google Drive Folder ID (optional)"))}" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <input id="v52-gd-at" type="password" autocomplete="new-password" placeholder="${secretPh("gdriveAccessToken", t("v52CbGdAtPh", "OAuth2 Access Token"))}" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:4px;gap:6px">
            <input id="v52-gd-cid" type="text" value="${esc(c.gdriveClientId || "")}" placeholder="${esc(t("v52CbGdCidPh", "Client ID (for auto-refresh)"))}" style="flex:1" />
            <input id="v52-gd-csec" type="password" autocomplete="new-password" placeholder="${secretPh("gdriveClientSecret", t("v52CbGdCsecPh", "Client Secret"))}" style="flex:1" />
            <input id="v52-gd-rt" type="password" autocomplete="new-password" placeholder="${secretPh("gdriveRefreshToken", t("v52CbGdRtPh", "Refresh Token"))}" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:4px;gap:6px">
            <button type="button" class="btn xs" id="v52-gd-signin" ${off}>🔐 ${esc(t("v37SignInGoogle", "Sign in with Google"))}</button>
            <button type="button" class="btn xs" id="v52-gd-test" ${off}>${esc(t("testConnBtn", "🔌 Test Connection"))}</button>
            <button type="button" class="btn xs danger" id="v52-gd-clear" ${c.gdriveClientId || (c.saved || []).some((x) => x.startsWith("gdrive")) ? "" : "disabled"}>${esc(t("gdClear", "🗑 Clear Credentials"))}</button>
          </div>
          <details style="margin-bottom:4px;font-size:11.5px"><summary style="cursor:pointer">❓ ${esc(t("gdGuideTitle", "How to connect Google Drive"))}</summary>
            <p class="hint" style="margin:4px 0">${esc(t("gdGuide", "Google needs a client ID of your own. In the Google Cloud Console, enable the Google Drive API, add yourself under “OAuth consent screen” as a test user, and create an “OAuth client ID” of the type “Web application” with the redirect URI below. Paste the client ID and the client secret here and press “Sign in with Google”, which also saves them."))}</p>
            <p class="hint" style="margin:4px 0"><a href="https://console.cloud.google.com/apis/library/drive.googleapis.com" target="_blank" rel="noopener">Google Cloud Console</a> · <code style="word-break:break-all">${esc(location.origin + "/api/cloud-backup/oauth-callback")}</code></p>
          </details>
          <div class="hint" style="font-size:10.5px">${lastRun("gdrive")}</div>
        </div>
      </div>
      <div id="v52-cb-msg" class="hint" style="margin-top:8px">${esc(failed)}</div>
    `;
    const collect = () => ({
      scheduleEnabled: !!card.querySelector("#v52-cb-sched")?.checked,
      scheduleTime: card.querySelector("#v52-cb-time")?.value?.trim() || "03:00",
      retentionCount: Number(card.querySelector("#v52-cb-ret")?.value || 14),
      truenasEnabled: !!card.querySelector("#v52-tn-en")?.checked,
      truenasMode: card.querySelector("#v52-tn-mode")?.value || "webdav",
      truenasUrl: card.querySelector("#v52-tn-url")?.value?.trim() || "",
      truenasHost: card.querySelector("#v52-tn-host")?.value?.trim() || "",
      truenasPath: card.querySelector("#v52-tn-path")?.value?.trim() || "/lannoc-backups",
      truenasUser: card.querySelector("#v52-tn-user")?.value?.trim() || "",
      truenasPass: card.querySelector("#v52-tn-pass")?.value || "",
      gdriveEnabled: !!card.querySelector("#v52-gd-en")?.checked,
      gdriveFolderId: card.querySelector("#v52-gd-fid")?.value?.trim() || "",
      gdriveAccessToken: card.querySelector("#v52-gd-at")?.value?.trim() || "",
      gdriveClientId: card.querySelector("#v52-gd-cid")?.value?.trim() || "",
      gdriveClientSecret: card.querySelector("#v52-gd-csec")?.value || "",
      gdriveRefreshToken: card.querySelector("#v52-gd-rt")?.value || "",
    });
    const MSG = "#v52-cb-msg";
    const save = () => post("/api/v52/cloud-backup/config", collect());
    onClick(card, "#v52-cb-save", MSG, async () => {
      await save();
      await refreshCloudBackupCard(card);
      say(card.querySelector(MSG), t("v24SavedOk", "✓ Saved."));
    });
    onClick(card, "#v52-cb-zip", MSG, async () => {
      const r = await fetch("/api/v52/cloud-backup/download.zip", { headers: authHeaders() });
      if (!r.ok) throw errorFrom(await r.json().catch(() => null), r.status);
      saveFile((/filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "") || [])[1] || "lannoc-backup.zip", await r.blob());
    });
    const run = (target) => async () => {
      say(card.querySelector(MSG), "⏳ " + t("offsiteUploading", "Uploading the backup…"));
      await save();
      let text;
      try {
        const r = await post(`/api/v52/cloud-backup/run-${target}`);
        text = "✅ " + serverText(r.message_key, r.message, { file: r.file });
      } catch (e) { text = "❌ " + e.message; }
      await refreshCloudBackupCard(card);
      say(card.querySelector(MSG), text);
    };
    onClick(card, "#v52-cb-run-tn", MSG, run("truenas"));
    onClick(card, "#v52-cb-run-gd", MSG, run("gdrive"));
    onClick(card, "#v52-gd-signin", MSG, async () => {
      const cid = card.querySelector("#v52-gd-cid").value.trim();
      if (!cid) throw new Error(t("gdriveClientIdRequired", "Enter and save your OAuth2 Client ID & Client Secret first (see Setup Guide)."));
      await save();
      const r = await fetchJson(`/api/cloud-backup/oauth-url?origin=${encodeURIComponent(location.origin)}&clientId=${encodeURIComponent(cid)}`, { headers: authHeaders() });
      if (!r.ok) throw errorFrom(r, "");
      window.open(r.url, "lanmap_gdrive_oauth", "width=540,height=680");
    });
    onClick(card, "#v52-gd-test", MSG, async () => {
      say(card.querySelector(MSG), t("testingBtn", "⏳ Testing…"));
      const f = collect();
      const r = await post("/api/cloud-backup/test", { googleDrive: { clientId: f.gdriveClientId, clientSecret: f.gdriveClientSecret, refreshToken: f.gdriveRefreshToken, accessToken: f.gdriveAccessToken } });
      if (!r.ok) throw errorFrom(r, "");
      say(card.querySelector(MSG), [t("gdriveConnected", "✓ Google Drive connected"), r.user, r.email].filter(Boolean).join(" · "));
    });
    onClick(card, "#v52-gd-clear", MSG, async () => {
      if (!(await window.LanMapUI.confirm(`${t("gdClear", "🗑 Clear Credentials")}: Google Drive?`, { danger: true }))) return;
      await post("/api/v52/cloud-backup/config", { gdriveClear: true });
      await refreshCloudBackupCard(card);
      say(card.querySelector(MSG), t("gdriveCleared", "✓ Google Drive credentials cleared."));
    });
  }

  // The window of the Google sign-in reports here how it ended.
  window.addEventListener("message", async (ev) => {
    const kind = ev.origin === window.location.origin ? ev.data?.type : "";
    const card = document.getElementById("v52-cloud-backup-card");
    if (!card || (kind !== "lanmap-gdrive-oauth-ok" && kind !== "lanmap-gdrive-oauth-fail")) return;
    await refreshCloudBackupCard(card);
    say(card.querySelector("#v52-cb-msg"), kind.endsWith("ok") ? t("gdriveConnected", "✓ Google Drive connected") : "❌ " + errorFrom(ev.data, "").message);
  });

  function boot() {
    mountCloudBackupCard();
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(mountCloudBackupCard, 120));
    window.addEventListener("lanmap:signed-in", mountCloudBackupCard);
    window.addEventListener("lanmap:langchange", mountCloudBackupCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 800));
  else setTimeout(boot, 800);
})();
