/* Z9 Control Center — The settings card for flows and compliance rules from Git repositories. */
(() => {
  "use strict";

  const { t, esc, authHeaders, stepUpHeaders, serverText, fetchOk, loadCard, onClick, askDelete, ensureCardVisibility } = window.LanMapCore;
  const API = "/api/automation/git-library";
  const TITLE = "Git-Backed Library (Flows & Rules)";

  async function mountGitLibraryCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-git-library-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-git-library-card";
      card.dataset.v26Cat = "automation";
      card.dataset.moduleKey = "flows";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const data = await loadCard(card, API, { repos: [], git_available: true });
    if (!data) return;
    const rows = data.repos.map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px;flex-wrap:wrap">
        <div style="min-width:0">
          <strong>${esc(r.name)}</strong> <span class="badge" style="font-size:10px">${esc(r.branch)}</span>
          ${r.sync_interval_hours ? `<span class="badge" style="font-size:10px">⏱ ${esc(r.sync_interval_hours)}h</span>` : ""}
          ${r.last_commit ? `<code>${esc(r.last_commit)}</code> <span class="hint">${esc(window.LanMapI18n?.formatTs?.(r.last_sync_at) || r.last_sync_at)}</span>` : ""}
          <div class="hint" style="font-size:11px;word-break:break-all">${esc(r.repo_url)}</div>
          ${(r.held || []).length ? `<div style="font-size:11.5px">⚠ ${esc(serverText("gitLibHeld", "Changed software, taken over only when you click “Sync Now”: {names}", { names: r.held.join(", ") }))}</div>` : ""}
        </div>
        <span style="display:inline-flex;gap:4px">
          <button type="button" class="btn xs" data-gl-prev="${esc(r.id)}">${esc(t("gitLibPreviewBtn", "Preview"))}</button>
          <button type="button" class="btn xs primary" data-gl-sync="${esc(r.id)}">${esc(t("gitLibSyncBtn", "Sync Now"))}</button>
          <button type="button" class="btn xs" data-gl-del="${esc(r.id)}" data-name="${esc(r.name)}">✕</button>
        </span>
      </div>`).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("gitLibEmpty", "No Git repositories subscribed yet."))}</div>`;
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📦 ${esc(t("gitLibTitle", TITLE))}</h2>
        <span class="badge">${data.repos.length}</span>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("gitLibHint", "Subscribe to a Git repository with flows/*.json and rules/*.json. New and changed flows are switched off until you have looked at them."))}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
        <input id="gl-name" type="text" placeholder="${esc(t("gitLibNamePh", "Library name"))}" style="min-width:120px" />
        <input id="gl-url" type="text" placeholder="https://github.com/org/z9-library.git" style="flex:1;min-width:200px" />
        <input id="gl-branch" type="text" value="main" placeholder="main" style="width:86px" />
        <input id="gl-hours" type="number" min="0" max="168" value="0" title="${esc(t("ui.everyHoursOpt", "Every {h}h", { h: "0–168" }))}" aria-label="${esc(t("ui.everyHoursOpt", "Every {h}h", { h: "0–168" }))}" style="width:68px" />
        <input id="gl-tok" type="password" autocomplete="new-password" placeholder="${esc(t("gitLibTokPh", "Access token (optional)"))}" style="min-width:150px" />
        <button type="button" class="btn xs primary" id="gl-add">+ ${esc(t("gitLibAddBtn", "Add Repo"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px">${rows}</div>
      <div id="gl-msg" class="hint" style="margin-top:6px;font-size:11.5px;white-space:pre-wrap">${data.git_available ? "" : `⚠ ${esc(t("gitLibErrNoGit", "Git is not installed on the Z9 server."))}`}</div>
    `;
    const say = (text) => { const el = document.getElementById("gl-msg"); if (el) el.textContent = text; };
    const val = (id) => card.querySelector(id).value.trim();
    const post = (path, body, headers) => fetchOk(API + path, { method: "POST", headers: headers || authHeaders(), body: JSON.stringify(body) });
    const report = (sign, r) => {
      const list = (n, names) => (names.length ? `${n} (${names.join(", ")})` : `${n}`);
      const csCount = r.summary && r.summary.comstore ? ` · ComStore: ${list(r.summary.comstore, (r.names && r.names.comstore) || [])}` : "";
      say([`${sign} ${r.commit}: ${serverText("gitLibDone", "Flows: {flows} · Rules: {rules}", { flows: list(r.summary.flows, r.names.flows), rules: list(r.summary.rules, r.names.rules) })}${csCount}`,
        r.turned_off.length && `⚠ ${serverText("gitLibOff", "Changed and switched off until you have looked at them: {names}", { names: r.turned_off.join(", ") })}`,
        r.skipped.length && `⚠ ${serverText("gitLibSkipped", "Not taken over, because something of your own has the same ID or it is not valid: {names}", { names: r.skipped.join(", ") })}`].filter(Boolean).join("\n"));
    };
    onClick(card, "#gl-add", "#gl-msg", async () => {
      await post("/save", { name: val("#gl-name"), repo_url: val("#gl-url"), branch: val("#gl-branch") || "main", sync_interval_hours: Number(val("#gl-hours") || 0), token: val("#gl-tok") });
      mountGitLibraryCard();
    });
    const each = (key, fn) => card.querySelectorAll(`[data-gl-${key}]`).forEach((b) => b.addEventListener("click", async () => {
      try { await fn(b.getAttribute(`data-gl-${key}`), b); } catch (e) { say("❌ " + e.message); }
    }));
    each("prev", async (id) => {
      say(t("v24Loading", "Loading…"));
      report("🔍", await post("/sync", { id, dry_run: true }));
    });
    each("sync", async (id) => {
      const headers = await stepUpHeaders(t("gitLibTitle", TITLE));
      if (!headers) return;
      say(t("v24Loading", "Loading…"));
      const r = await post("/sync", { id }, headers);
      await mountGitLibraryCard();
      report("✅", r);
    });
    each("del", async (id, b) => {
      if (!(await askDelete(b.dataset.name))) return;
      await post("/delete", { id });
      mountGitLibraryCard();
    });
  }

  function boot() {
    mountGitLibraryCard();
    window.addEventListener("lanmap:signed-in", mountGitLibraryCard);
    window.addEventListener("lanmap:langchange", mountGitLibraryCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  else setTimeout(boot, 500);
})();
