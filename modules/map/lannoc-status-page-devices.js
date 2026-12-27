/* Z9 Control Center — The settings card that picks which devices the public status page shows. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, loadOrSay, drawCard, say, onClick, ensureCardVisibility, nodeIp } = window.LanMapCore;

  const _stPick = new Map();  // device id → shown or not, as ticked here and not saved yet
  async function mountStatusPageCard(fresh) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v50-status-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v50-status-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "backups";
      card.dataset.settingsCat = "backups";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const title = `🟢 ${esc(t("v50StatusTitle", "White-Label Public / Internal Status Page"))}`;
    const got = await loadOrSay(card, title, "/api/v39/status-page/config", () => mountStatusPageCard());
    if (!got) return;
    const cfg = got.config || got;
    if (fresh === true) _stPick.clear();
    const mode = (id, key, english) => `<option value="${id}" ${(cfg.filterMode || "all") === id ? "selected" : ""}>${esc(t(key, english))}</option>`;
    const wasOpen = card.querySelector("#v50-st-pick-det")?.open;
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <a class="btn xs primary" href="/status" target="_blank" rel="noopener">↗ ${esc(t("v50StatusOpen", "Open /status"))}</a>
      </div>
      <p class="hint" style="margin:0 0 10px">${esc(t("v50StatusDesc", "Read-only Uptime-Kuma-style status page at /status using your Company White-Label Branding, 30-day device uptime bars, and planned maintenance windows."))}</p>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:8px;font-size:12px">
        <select id="v50-st-mode" style="min-width:210px">
          ${mode("all", "v50StModeAll", "All Devices (Online & Offline)")}
          ${mode("online_only", "v50StModeOnline", "Online Devices Only")}
          ${mode("offline_only", "v50StModeOffline", "Offline Devices Only")}
          ${mode("critical_only", "v50StModeCrit", "Critical / Core Infrastructure Only")}
          ${mode("custom", "v50StModeCustom", "Custom Device Selection")}
        </select>
        <label class="badge" style="cursor:pointer"><input type="checkbox" id="v50-st-on" ${cfg.showOnline === false ? "" : "checked"}> ${esc(t("v50StShowOn", "Show Online"))}</label>
        <label class="badge" style="cursor:pointer"><input type="checkbox" id="v50-st-off" ${cfg.showOffline === false ? "" : "checked"}> ${esc(t("v50StShowOff", "Show Offline"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;color:var(--muted)">${esc(t("v50StMaxLbl", "Max"))}:<input type="number" id="v50-st-max" min="1" max="500" value="${esc(cfg.maxDevices || 100)}" style="width:66px;padding:3px 6px"></label>
        <button type="button" class="btn xs primary" id="v50-st-save">${esc(t("v24SaveBtn", "Save"))}</button>
        <span id="v50-st-msg" class="hint" style="margin:0"></span>
      </div>
      <details id="v50-st-pick-det" ${wasOpen ? "open" : ""} style="border:1px solid var(--border);border-radius:8px;padding:6px 10px">
        <summary style="cursor:pointer;font-size:12px;font-weight:600;display:flex;align-items:center;justify-content:space-between">
          <span>${esc(t("v50StFilterList", "Filter Individual Devices (Include / Hide)"))}</span>
          <span class="hint" style="margin:0;font-size:11px">${esc(t("v62ClickExpand", "Click to expand"))} ▾</span>
        </summary>
        <div style="margin-top:8px">
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
            <input type="text" id="v50-st-search" placeholder="${esc(t("searchPlaceholder", "Search…"))}" style="flex:1;min-width:140px;font-size:11.5px;padding:4px 8px">
            <button type="button" class="btn xs" id="v50-st-sel-all">${esc(t("v50StSelAll", "Select All"))}</button>
            <button type="button" class="btn xs" id="v50-st-sel-none">${esc(t("v50StSelNone", "Clear"))}</button>
          </div>
          <div id="v50-st-dev-list" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:4px;max-height:175px;overflow:auto;font-size:11.5px"></div>
        </div>
      </details>
    `, fresh === true);

    const modeSel = card.querySelector("#v50-st-mode");
    const listEl = card.querySelector("#v50-st-dev-list");
    const search = card.querySelector("#v50-st-search");
    const details = card.querySelector("#v50-st-pick-det");
    const include = new Set(cfg.includeIds || []);
    const exclude = new Set(cfg.excludeIds || []);
    const nodes = () => (window.LanMapApp?.getData?.()?.nodes || []).filter((n) => n?.id);  // as the map is now
    const isShown = (id) => _stPick.get(id) ?? (cfg.filterMode === "custom" ? include.has(id) : !exclude.has(id));

    const drawList = () => {
      const q = search.value.trim().toLowerCase();
      listEl.innerHTML = nodes()
        .sort((a, b) => String(a.label || a.id).localeCompare(String(b.label || b.id)))
        .filter((n) => !q || `${n.label || ""} ${nodeIp(n)} ${n.type || ""}`.toLowerCase().includes(q))
        .map((n) => {
          const up = n.online !== false && String(n.status || "").toLowerCase() !== "offline";
          return `<label style="display:flex;align-items:center;gap:5px;padding:3px 6px;border:1px solid var(--border);border-radius:6px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis"><input type="checkbox" data-st-nid="${esc(n.id)}" ${isShown(n.id) ? "checked" : ""}><span style="color:${up ? "var(--green)" : "var(--red)"}">●</span><span style="overflow:hidden;text-overflow:ellipsis">${esc(n.label || n.id)}</span></label>`;
        }).join("") || `<span class="hint">${esc(t("v50StNoDev", "No devices discovered yet."))}</span>`;
      listEl.querySelectorAll("input[data-st-nid]").forEach((cb) => cb.addEventListener("change", () => _stPick.set(cb.dataset.stNid, cb.checked)));
    };
    drawList();
    search.addEventListener("input", drawList);
    details.addEventListener("toggle", drawList);
    modeSel.addEventListener("change", () => { if (modeSel.value === "custom") details.open = true; });
    const all = (on) => () => { nodes().forEach((n) => _stPick.set(n.id, on)); drawList(); };
    card.querySelector("#v50-st-sel-all").addEventListener("click", all(true));
    card.querySelector("#v50-st-sel-none").addEventListener("click", all(false));
    onClick(card, "#v50-st-save", "#v50-st-msg", async () => {
      const ids = nodes().map((n) => n.id);
      await fetchJson("/api/v39/status-page/config", { method: "POST", headers: authHeaders(), body: JSON.stringify({
        filterMode: modeSel.value,
        showOnline: card.querySelector("#v50-st-on").checked,
        showOffline: card.querySelector("#v50-st-off").checked,
        maxDevices: Number(card.querySelector("#v50-st-max").value || 100),
        ...(ids.length ? { includeIds: ids.filter(isShown), excludeIds: ids.filter((id) => !isShown(id)) } : {}),  // no map yet: leave the choice alone
      }) });
      await mountStatusPageCard(true);
      say("v50-st-msg", t("v61Saved", "Saved"));
    });
  }

  function boot() {
    mountStatusPageCard();
    document.getElementById("tab-settings")?.addEventListener("click", mountStatusPageCard);
    window.addEventListener("lanmap:signed-in", mountStatusPageCard);
    window.addEventListener("lanmap:langchange", mountStatusPageCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
