/* Z9 Control Center — The settings card for the backup of the map into a Git repository, with its history. */
(() => {
  "use strict";

  const { t, esc, drawCard, loadSettings, secretGone } = window.LanMapCore;

  let _gitCfg = null;

  function mountGitBackupCard(fresh) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v36-git-backup-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v36-git-backup-card";
      card.dataset.v26Cat = "backups";
      grid.appendChild(card);
    }
    const g = _gitCfg || {};
    const prov = g.provider || "github";
    const hist = Array.isArray(g.pushHistory) ? g.pushHistory.slice(0, 5) : [];
    const histHtml = hist.length
      ? `<div style="margin-top:8px;display:flex;flex-direction:column;gap:4px;font-size:11.5px">${hist
          .map((h) => {
            const sha = esc(String(h.sha || "").slice(0, 8));
            const shaEl = h.url
              ? `<a href="${esc(h.url)}" target="_blank" rel="noopener" style="color:var(--accent);text-decoration:none;font-family:ui-monospace,Consolas,monospace">${sha}</a>`
              : `<span style="font-family:ui-monospace,Consolas,monospace;color:var(--accent)">${sha}</span>`;
            return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 8px;border:1px solid var(--border);border-radius:6px">
              <span>${shaEl} · ${esc((h.files || []).join(", "))} <span style="color:var(--muted)">(${esc(window.LanMapI18n?.formatDateTime?.(h.pushedAt) || h.pushedAt || "")})</span></span>
              <span style="display:flex;gap:4px">
                <button type="button" class="btn xs v37-git-diff" data-sha="${esc(h.sha || "")}">🔍 ${esc(t("v37GitDiffBtn", "Diff"))}</button>
                <button type="button" class="btn xs v37-git-restore" data-sha="${esc(h.sha || "")}">↩ ${esc(t("v37GitRestoreBtn", "Restore"))}</button>
              </span>
            </div>`;
          })
          .join("")}</div>`
      : "";
    const core = window.LanMapCore;
    const noConfigs = () => t("gitNoSwitchConfigs", "The switch configurations could not be read, so only the map was pushed.");
    const call = (what, body) => core.postJson(`/api/v36/git-backup/${what}`, body, core.authHeaders());
    const gitActive = Boolean(g.enabled);
    drawCard(card, `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🌿 ${esc(t("v36GitTitle", "Git-Backed Topology & Config History"))}</h2>
          <span class="badge ${gitActive ? "ok" : ""}" id="v36-git-badge">${esc(gitActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v36-git-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs" id="v36-git-push">⬆️ ${esc(t("v36GitPushBtn", "Push Now"))}</button>
          <button type="button" class="btn xs primary" id="v36-git-save" ${_gitCfg ? "" : "disabled"}>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v36GitHint", "Auto-commit topology.json and switch config snapshots to a private GitHub, Gitea/Forgejo, or GitLab repository for full line-by-line history and diffs (zero external git binary required)."))}</p>
      <div class="v24-row" style="gap:14px;margin:4px 0 8px">
        <label class="chk"><input type="checkbox" id="v36-git-en" ${g.enabled ? "checked" : ""} /><span>${esc(t("v36GitEnable", "Enable Git Backup"))}</span></label>
        <label class="chk"><input type="checkbox" id="v36-git-auto" ${g.autoPushOnSave ? "checked" : ""} /><span>${esc(t("v36GitAutoPush", "Auto-push on Topology Save"))}</span></label>
        <label class="chk"><input type="checkbox" id="v36-git-sw" ${g.includeSwitchConfigs !== false ? "checked" : ""} /><span>${esc(t("v36GitIncludeSw", "Include Switch Config Snapshots"))}</span></label>
      </div>
      <div class="v24-row">
        <select id="v36-git-prov" style="width:155px">
          <option value="github" ${prov === "github" ? "selected" : ""}>GitHub</option>
          <option value="gitea" ${prov === "gitea" ? "selected" : ""}>Gitea / Forgejo</option>
          <option value="gitlab" ${prov === "gitlab" ? "selected" : ""}>GitLab</option>
        </select>
        <input id="v36-git-repo" type="text" placeholder="${esc(t("v36GitRepoPh", "owner/repo"))}" value="${esc(g.repo || "")}" style="flex:1.2;min-width:150px" />
        <input id="v36-git-branch" type="text" placeholder="main" value="${esc(g.branch || "main")}" style="width:100px" />
        <input id="v36-git-prefix" type="text" placeholder="lannoc-backups" value="${esc(g.pathPrefix ?? "lannoc-backups")}" style="flex:1;min-width:120px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v36-git-base" type="text" placeholder="https://git.example.com (Gitea / GitLab)" value="${esc(g.apiBase || "")}" style="flex:1;min-width:180px" />
        <input id="v36-git-tok" type="password" placeholder="${esc(g.hasToken ? t("v36GitTokenSavedPh", "Personal Access Token (saved)") : t("v36GitTokenPh", "Personal Access Token"))}" style="flex:1;min-width:170px" />
      </div>
      <div class="hint" id="v36-git-msg" style="margin-top:6px">${g.lastStatus === "error" && g.lastError ? "❌ " + esc(core.errorText({ error: g.lastError, error_key: g.lastErrorKey, error_params: g.lastErrorParams })) : g.lastWarning ? "⚠ " + esc(noConfigs()) : ""}</div>
      ${histHtml}
    `, fresh);
    const collect = () => ({
      enabled: Boolean(card.querySelector("#v36-git-en")?.checked),
      autoPushOnSave: Boolean(card.querySelector("#v36-git-auto")?.checked),
      includeSwitchConfigs: Boolean(card.querySelector("#v36-git-sw")?.checked),
      provider: card.querySelector("#v36-git-prov")?.value || "github",
      repo: card.querySelector("#v36-git-repo")?.value?.trim() || "",
      branch: card.querySelector("#v36-git-branch")?.value?.trim() || "main",
      pathPrefix: card.querySelector("#v36-git-prefix")?.value?.trim() || "",
      apiBase: card.querySelector("#v36-git-base")?.value?.trim() || "",
      token: card.querySelector("#v36-git-tok")?.value?.trim() || "",
    });
    card.querySelector("#v36-git-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v36-git-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await call("config", collect());
        const gone = secretGone(_gitCfg, res.config, "hasToken");
        _gitCfg = res.config || _gitCfg;
        mountGitBackupCard(true);
        const m2 = document.querySelector("#settings-v36-git-backup-card #v36-git-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.") + gone;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
    card.querySelector("#v36-git-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v36-git-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await call("test", collect());
        const notes = [`✅ ${res.repo} (${res.branch})`];
        if (!res.branchFound) notes.push(`⚠ ${core.t("gitNoBranch", "The branch {branch} does not exist yet. Make it in the repository first.", { branch: res.branch })}`);
        if (!res.private) notes.push(`⚠ ${t("gitPublicWarn", "This repository is public: anyone who can open the server can read your map there.")}`);
        if (msg) msg.textContent = notes.join(" ");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
    card.querySelector("#v36-git-push")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v36-git-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await call("push", {});
        if (res.config) _gitCfg = res.config;
        mountGitBackupCard();
        const m2 = document.querySelector("#settings-v36-git-backup-card #v36-git-msg");
        if (m2) m2.textContent = (res.unchanged ? t("gitUnchanged", "Nothing has changed since the last push.") : `${t("v36GitPushedOk", "✓ Pushed to Git")} (${res.commitSha.slice(0, 8)})`) + (res.warning ? ` ⚠ ${noConfigs()}` : "");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
    card.querySelectorAll(".v37-git-diff").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = card.querySelector("#v36-git-msg");
        const sha = btn.dataset.sha;
        if (!sha) return;
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const d = await call("diff", { sha });
          const names = (rows) => (rows.length ? rows.slice(0, 8).join(", ") + (rows.length > 8 ? ` ${core.t("listMore", "+{n} more", { n: rows.length - 8 })}` : "") : "–");
          if (msg) msg.textContent = `🔍 ${core.t("gitDiffLine", "Devices since {sha}: {old} → {now}. Added: {added}. Removed: {removed}. Changed: {changed}.", { sha: sha.slice(0, 8), old: d.commitNodes, now: d.currentNodes, added: names(d.addedSinceCommit), removed: names(d.removedSinceCommit), changed: names(d.changedNodes) })}`;
        } catch (e) {
          if (msg) msg.textContent = "❌ " + e.message;
        }
      });
    });
    card.querySelectorAll(".v37-git-restore").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = card.querySelector("#v36-git-msg");
        const sha = btn.dataset.sha;
        if (!sha) return;
        if (!(await window.LanMapUI.confirm(t("v37GitRestoreConfirm", "Restore topology.json from this Git commit? A local safety backup will be created first."), { danger: true }))) return;
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const r = await call("restore", { sha });
          if (msg) msg.textContent = `✅ ${core.t("gitRestored", "The map from {sha} is back (devices: {n}). The page reloads now.", { sha: sha.slice(0, 8), n: r.nodes })}`;
          setTimeout(() => window.location.reload(), 900);
        } catch (e) {
          if (msg) msg.textContent = "❌ " + e.message;
        }
      });
    });
  }

  const load = () => loadSettings("/api/v36/git-backup/config", "v36-git-msg", (c) => { _gitCfg = c; }, mountGitBackupCard);

  function boot() {
    load();
    document.getElementById("tab-settings")?.addEventListener("click", load);
    window.addEventListener("lanmap:signed-in", load);
    window.addEventListener("lanmap:langchange", () => mountGitBackupCard());
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
