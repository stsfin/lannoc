/* Z9 Control Center — Map GUI Overlays: which parts lie over the map (settings card, window and button). */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;

  const MAP_GUI_PREFS_KEY = "lanmap_map_gui_prefs_v1";
  const MAP_GUI_ITEMS = [
    { key: "hideRooms", cls: "ln-hide-rooms", labelKey: "v54GuiHideRooms", fb: "Hide Room Selector / Bookmarks bar" },
    { key: "hideLegend", cls: "ln-hide-legend", labelKey: "v54GuiHideLegend", fb: "Hide Map Legend" },
    { key: "hideHud", cls: "ln-hide-hud", labelKey: "v54GuiHideHud", fb: "Hide Live Telemetry HUD" },
    { key: "hideMinimap", cls: "ln-hide-minimap", labelKey: "v54GuiHideMinimap", fb: "Hide Minimap" },
    { key: "hideZoom", cls: "ln-hide-zoom", labelKey: "v54GuiHideZoom", fb: "Hide Zoom Controls (+ / −)" },
    { key: "hideHelpBtn", cls: "ln-hide-help-btn", labelKey: "v54GuiHideHelp", fb: "Hide Floating Help (?) Button" },
  ];

  function loadMapGuiPrefs() {
    try { return JSON.parse(localStorage.getItem(MAP_GUI_PREFS_KEY) || "{}") || {}; } catch (_) { return {}; }
  }
  function saveMapGuiPrefs(p) {
    try { localStorage.setItem(MAP_GUI_PREFS_KEY, JSON.stringify(p || {})); } catch (_) {}
  }
  function applyMapGuiPrefs() {
    if (!document.getElementById("v54-map-gui-styles")) {
      const st = document.createElement("style");
      st.id = "v54-map-gui-styles";
      st.textContent = `
        body.ln-hide-rooms #bookmarks-bar { display: none !important; }
        body.ln-hide-legend #map-legend { display: none !important; }
        body.ln-hide-hud #live-hud { display: none !important; }
        body.ln-hide-minimap #minimap-box { display: none !important; }
        body.ln-hide-zoom .zoom-controls { display: none !important; }
        body.ln-hide-help-btn #v54-ctx-help-btn { display: none !important; }
      `;
      document.head.appendChild(st);
    }
    const p = loadMapGuiPrefs();
    MAP_GUI_ITEMS.forEach((it) => {
      document.body.classList.toggle(it.cls, Boolean(p[it.key]));
    });
  }

  function renderMapGuiCheckboxes(container, onToggle) {
    const p = loadMapGuiPrefs();
    container.innerHTML = MAP_GUI_ITEMS.map((it) => `
      <label class="check-row" style="font-size:12.5px">
        <input type="checkbox" data-gui-k="${it.key}" ${p[it.key] ? "checked" : ""} />
        <span>${esc(t(it.labelKey, it.fb))}</span>
      </label>
    `).join("");
    container.querySelectorAll("input[data-gui-k]").forEach((inp) => {
      inp.addEventListener("change", () => {
        const cur = loadMapGuiPrefs();
        cur[inp.dataset.guiK] = Boolean(inp.checked);
        saveMapGuiPrefs(cur);
        applyMapGuiPrefs();
        if (onToggle) onToggle();
      });
    });
  }

  function renderMapGuiSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v54-map-gui-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v54-map-gui-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "appearance";
      const anchor = document.getElementById("settings-floorplan-card") || document.getElementById("settings-custom-icons-card");
      if (anchor && anchor.parentElement === grid) anchor.insertAdjacentElement("afterend", card);
      else grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h3 style="margin:0;display:inline-flex;align-items:center">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("layers", 16) : ""}${esc(t("v54GuiCardTitle", "Map GUI Overlays"))}</h3>
        <button type="button" class="btn xs" id="v54-gui-reset">${esc(t("v54GuiShowAll", "Show All"))}</button>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v54GuiCardHint", "Hide map overlay widgets you don't need for a cleaner topology canvas."))}</p>
      <div id="v54-gui-list" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:8px 14px"></div>
    `;
    const listEl = card.querySelector("#v54-gui-list");
    renderMapGuiCheckboxes(listEl);
    card.querySelector("#v54-gui-reset")?.addEventListener("click", () => {
      saveMapGuiPrefs({});
      applyMapGuiPrefs();
      renderMapGuiCheckboxes(listEl);
    });
  }

  function openMapGuiModal() {
    document.getElementById("v54-map-gui-modal")?.remove();
    const modal = document.createElement("div");
    modal.id = "v54-map-gui-modal";
    modal.style.cssText = "position:fixed;inset:0;z-index:9990;background:rgba(2,6,23,.65);display:flex;align-items:center;justify-content:center;padding:16px";
    modal.innerHTML = `
      <div class="modal-card" style="width:min(420px,94vw)">
        <div class="modal-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;font-size:14px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("layers", 16) : ""}${esc(t("v54GuiCardTitle", "Map GUI Overlays"))}</h3>
          <button type="button" class="btn xs" id="v54-gui-mx">✕</button>
        </div>
        <div style="padding:14px 16px;display:flex;flex-direction:column;gap:10px">
          <div class="hint" style="font-size:12px">${esc(t("v54GuiCardHint", "Hide map overlay widgets you don't need for a cleaner topology canvas."))}</div>
          <div id="v54-gui-mlist" style="display:flex;flex-direction:column;gap:8px"></div>
          <div style="display:flex;justify-content:space-between;gap:8px;padding-top:8px;border-top:1px solid var(--border)">
            <button type="button" class="btn xs" id="v54-gui-mreset">${esc(t("v54GuiShowAll", "Show All"))}</button>
            <button type="button" class="btn xs primary" id="v54-gui-mdone">${esc(t("v24CloseBtn", "Close"))}</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    const mlist = modal.querySelector("#v54-gui-mlist");
    renderMapGuiCheckboxes(mlist, () => renderMapGuiSettingsCard());
    modal.querySelector("#v54-gui-mreset")?.addEventListener("click", () => {
      saveMapGuiPrefs({});
      applyMapGuiPrefs();
      renderMapGuiCheckboxes(mlist, () => renderMapGuiSettingsCard());
      renderMapGuiSettingsCard();
    });
    const close = () => modal.remove();
    modal.querySelector("#v54-gui-mx")?.addEventListener("click", close);
    modal.querySelector("#v54-gui-mdone")?.addEventListener("click", close);
    modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
  }

  window.LanMapHelp.registerLink("map", { k: "v54GuiCardTitle", fb: "Map GUI Overlays", fn: openMapGuiModal });

  function mountMapViewGuiButton() {
    const minimapBtn = document.getElementById("btn-minimap");
    if (!minimapBtn || !minimapBtn.parentElement) return;
    let btn = document.getElementById("v54-btn-map-gui");
    if (!btn) {
      btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn";
      btn.id = "v54-btn-map-gui";
      btn.addEventListener("click", openMapGuiModal);
      minimapBtn.insertAdjacentElement("afterend", btn);
    }
    btn.innerHTML = `${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("layers", 14) : ""}${esc(t("v54GuiCardTitle", "Map GUI Overlays"))}`;
  }

  function refreshAll() {
    applyMapGuiPrefs();
    renderMapGuiSettingsCard();
    mountMapViewGuiButton();
  }

  function boot() {
    applyMapGuiPrefs();
    setTimeout(refreshAll, 600);
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(renderMapGuiSettingsCard, 150));
    window.addEventListener("lanmap:langchange", refreshAll);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
