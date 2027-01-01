/* Z9 Control Center — The update pill in the top bar, its window and the settings card for updates. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, errorText, ensureCardVisibility, copyText } = window.Z9Core;

  let _updInfo = null;
  let _updCfg = null;  // null: not loaded, so Save would replace the webhook with an empty one
  let _updErr = "";

  // ── 6. Topbar Update Bubble, Modal & Self-Update Card (About Bubble) ──────
  function renderTopbarUpdatePill() {
    const verBadge = document.getElementById("app-version-badge");
    if (!verBadge || !verBadge.parentNode) return;
    let pill = document.getElementById("v39-update-pill");
    if (!_updInfo || !_updInfo.updateAvailable) {
      if (pill) pill.remove();
      return;
    }
    if (!pill) {
      pill = document.createElement("button");
      pill.id = "v39-update-pill";
      pill.type = "button";
      pill.className = "badge ok";
      pill.style.cssText = "cursor:pointer;margin-inline-start:6px;font-weight:700";
      verBadge.insertAdjacentElement("afterend", pill);
      pill.addEventListener("click", openUpdateModal);
    }
    pill.textContent = `🆕 v${_updInfo.latestVersion}`;
    pill.title = `${t("selfUpdAvailTip", "New version available — click to update")} (v${_updInfo.latestVersion})`;
  }

  // The server is away while it restarts, and a container may take minutes: a page loaded too early shows the old version or nothing.
  function reloadWhenUpdated(from, msg) {
    let tries = 0;
    const timer = setInterval(async () => {
      try {
        const now = (await fetchJson("/api/v39/update/check?force=0", { headers: authHeaders(), timeoutMs: 4000 })).currentVersion;
        if (now && now !== from) { clearInterval(timer); return window.location.reload(); }
      } catch (_) {}  // not back yet
      if (++tries < 60) return;
      clearInterval(timer);
      if (msg) msg.textContent = `⚠ ${t("updNotBack", "The new version is not running after 5 minutes. Look at the server's log, then reload this page.")}`;
    }, 5000);
  }

  function openUpdateModal() {
    let modal = document.getElementById("v39-update-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v39-update-modal";
      modal.className = "modal-backdrop";
      document.body.appendChild(modal);
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("open"); });
    }
    const u = _updInfo || {};
    const modeLabel = {
      git: t("updModeGit", "Git: fetches the new version and restarts"),
      windows_exe: t("updModeWin", "Windows: installs the new version in the background"),
      windows_store: t("updModeStore", "Microsoft Store: the Store installs new versions"),
      windows_service: u.canOneClick ? t("updModeServiceAgent", "Windows service: the agent on this computer installs the new version")
        : t("updModeService", "Windows service: download the new installer and run it on the server"),
      docker: "Docker",
      kubernetes: "Kubernetes",
      manual: t("updModeManual", "Installed by hand"),
    }[u.runtimeMode] || u.runtimeMode || "—";
    modal.innerHTML = `
      <div class="modal-card" style="max-width:520px;width:94%">
        <div class="modal-head">
          <h3>🚀 ${esc(t("selfUpdModalTitle", "Update Z9 Control Center"))}</h3>
          <button type="button" class="btn xs" id="v39-upd-close">✕</button>
        </div>
        <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
            <span><b>v${esc(u.currentVersion || "?")}</b> → <span class="badge ok">v${esc(u.latestVersion || "?")}</span></span>
            <span class="badge">${esc(modeLabel)}</span>
          </div>
          ${u.releaseNotes ? `<pre style="margin:0;max-height:200px;overflow:auto;white-space:pre-wrap;font-size:11.5px;background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:10px">${esc(u.releaseNotes)}</pre>` : ""}
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            ${u.canOneClick
              ? `<button type="button" class="btn primary" id="v39-upd-run">⬆️ ${esc(t("selfUpdNowBtn", "Update Now"))}</button>`
              : u.storeUrl ? `<a href="${esc(u.storeUrl)}" target="_blank" rel="noopener" class="btn primary" style="text-decoration:none">↗ Microsoft Store</a>`
              : !u.cliHint ? "" : `<button type="button" class="btn primary" id="v39-upd-copy">📋 ${esc(t("selfUpdCopyBtn", "Copy Update Command"))}</button>`
            }
            <a href="${esc(u.releaseUrl || "https://github.com/stsfin/lannoc/releases")}" target="_blank" rel="noopener" class="btn" style="text-decoration:none">↗ GitHub Release</a>
            ${u.windowsAssetUrl ? `<a href="${esc(u.windowsAssetUrl)}" target="_blank" rel="noopener" class="btn" style="text-decoration:none">🪟 Windows .exe</a>` : ""}
          </div>
          ${!u.canOneClick && u.cliHint ? `<code style="font-size:11.5px;padding:6px 8px;background:var(--surface);border:1px solid var(--border);border-radius:6px">${esc(u.cliHint)}</code>` : ""}
          <div class="hint" id="v39-upd-modal-msg">${u.runtimeMode === "windows_service" && !u.canOneClick ? esc(t("updServiceNoAgent", "\"Update Now\" appears here once the Windows agent runs on this computer too and may run commands.")) : ""}</div>
        </div>
      </div>
    `;
    modal.querySelector("#v39-upd-close")?.addEventListener("click", () => modal.classList.remove("open"));
    modal.querySelector("#v39-upd-copy")?.addEventListener("click", () => {
      copyText(u.cliHint, t("selfUpdCopied", "Command copied to clipboard."));
    });
    modal.querySelector("#v39-upd-run")?.addEventListener("click", async (ev) => {
      ev.currentTarget.disabled = true;
      const run = ev.currentTarget;
      const m = modal.querySelector("#v39-upd-modal-msg");
      if (m) m.textContent = `⏳ ${t("selfUpdRunning", "Creating safety backup & updating…")}`;
      try {
        await fetchJson("/api/v39/update/apply", { method: "POST", headers: authHeaders(), body: JSON.stringify({}) });
        if (m) m.textContent = `✅ ${t("selfUpdSuccess", "The update has started. This page reloads by itself as soon as the new version is running.")}`;
        reloadWhenUpdated(u.currentVersion, m);
      } catch (e) {
        if (m) m.textContent = "❌ " + e.message;
        run.disabled = false;
      }
    });
    modal.classList.add("open");
  }

  function mountUpdaterSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v39-updater-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v39-updater-card";
      card.dataset.v26Cat = "about";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const u = _updInfo || {};
    const c = _updCfg || {};
    const avail = Boolean(u.updateAvailable);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🚀 ${esc(t("selfUpdCardTitle", "Software Updates & 1-Click Self-Update"))}</h2>
          <span class="badge ${avail ? "ok" : ""}">${avail ? `🆕 v${esc(u.latestVersion)}` : u.ok && !u.checkOff ? esc(t("selfUpdUpToDate", "Up to date")) : "—"}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v39-upd-check">🔍 ${esc(t("selfUpdCheckBtn", "Check Now"))}</button>
          ${avail ? `<button type="button" class="btn xs primary" id="v39-upd-open">⬆️ ${esc(t("selfUpdNowBtn", "Update Now"))}</button>` : ""}
          <button type="button" class="btn xs primary" id="v39-upd-save" ${_updCfg ? "" : "disabled"}>💾 ${esc(t("commonSave", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("selfUpdCardHint", "Automatically checks GitHub Releases for new Z9 Control Center versions and shows a topbar badge. Supports 1-click Git pull & restart, silent Windows installer upgrades, or Watchtower / Portainer webhooks for Docker/Kubernetes."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v39-upd-auto" ${c.autoCheck !== false ? "checked" : ""} /><span>${esc(t("selfUpdAutoChk", "Check GitHub for new versions automatically"))}</span></label>
      <div class="v24-row">
        <input id="v39-upd-hook" type="text" placeholder="${esc(t("selfUpdHookPh", "Optional Watchtower / Portainer Update Webhook URL (Docker/K8s)"))}" value="${esc(c.webhookUrl || "")}" style="flex:1.4;min-width:200px" />
        <input id="v39-upd-tok" type="password" placeholder="${esc(c.hasToken ? t("gitBackupTokenSavedPh", "Webhook Token (saved)") : t("selfUpdTokPh", "Webhook Bearer Token (optional)"))}" style="flex:1;min-width:150px" />
      </div>
      <div class="hint" id="v39-upd-msg" style="margin-top:6px">${_updErr ? `❌ ${esc(_updErr)}` : ""}</div>
    `;
    card.querySelector("#v39-upd-open")?.addEventListener("click", openUpdateModal);
    card.querySelector("#v39-upd-check")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-upd-msg");
      if (msg) msg.textContent = t("commonLoading", "Loading…");
      await checkUpdates(true);
      const m2 = document.querySelector("#settings-v39-updater-card #v39-upd-msg");
      if (m2 && !_updErr) m2.textContent = _updInfo?.updateAvailable
        ? `🆕 ${t("selfUpdAvailLbl", "Update available")}: v${_updInfo.latestVersion}`
        : _updInfo?.disabled ? `⚠ ${t("extLkDisabled", "This outside lookup is turned off in Settings → Security & API → Outside Lookups.")}`
        : _updInfo?.ok === false ? `⚠ ${errorText(_updInfo)}`
        : `✓ ${t("selfUpdUpToDate", "Up to date")} (v${_updInfo?.currentVersion || ""})`;
    });
    card.querySelector("#v39-upd-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-upd-msg");
      if (msg) msg.textContent = t("commonLoading", "Loading…");
      try {
        const res = await fetchJson("/api/v39/update/config", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            autoCheck: Boolean(card.querySelector("#v39-upd-auto")?.checked),
            webhookUrl: card.querySelector("#v39-upd-hook")?.value?.trim() || "",
            webhookToken: card.querySelector("#v39-upd-tok")?.value?.trim() || "",
          }),
        });
        _updCfg = res.config || _updCfg;
        await checkUpdates(false);
        const m2 = document.querySelector("#settings-v39-updater-card #v39-upd-msg");
        if (m2 && !_updErr) m2.textContent = t("commonSavedTick", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
  }

  async function checkUpdates(force) {
    try {
      const headers = authHeaders();
      _updCfg = (await fetchJson("/api/v39/update/config", { headers })).config || {};
      _updInfo = await fetchJson(`/api/v39/update/check?force=${force ? "1" : "0"}`, { headers });
      _updErr = "";
      if (_updCfg.autoCheck !== false) renderTopbarUpdatePill();
      else document.getElementById("v39-update-pill")?.remove();
    } catch (e) { _updErr = e.message; }
    mountUpdaterSettingsCard();
  }

  function refreshLanguage() {
    mountUpdaterSettingsCard();
    renderTopbarUpdatePill();
  }

  function boot() {
    mountUpdaterSettingsCard();
    checkUpdates(false);
    document.getElementById("tab-settings")?.addEventListener("click", () => { if (!_updCfg) checkUpdates(false); });  // drawn again only then: something may be typed in it
    window.addEventListener("z9:signed-in", () => checkUpdates(false));
    window.addEventListener("z9:langchange", refreshLanguage);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
