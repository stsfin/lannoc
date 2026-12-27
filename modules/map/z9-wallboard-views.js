/* Z9 Control Center — The views of the wallboard: showing one, changing them by the clock, and the list with their order in Settings. */
(() => {
  "use strict";

  const { t, onSettings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);
  const app = () => window.LanMapApp;
  const DEFAULT_WB_ROTATION = [
    { id: "lan", enabled: true },
    { id: "iso3d", enabled: true },
    { id: "zigbee", enabled: true },
    { id: "matter", enabled: true },
    { id: "stats", enabled: false },
    { id: "rack", enabled: false },
    { id: "ipam", enabled: false },
    { id: "table", enabled: false },
    { id: "zigbee-tab", enabled: false },
    { id: "flyby", enabled: false }
  ];

  const KEYS = { on: "lanmap_viz_wb_mapcycle_v1", sec: "lanmap_viz_wb_mapcycle_sec_v1", rotation: "lanmap_viz_wb_rotation_v1" };
  const state = { wbMapCycle: false, wbMapCycleSec: 20, wbRotation: DEFAULT_WB_ROTATION.map((x) => ({ ...x })) };
  let wbMapCycleTimer = null;
  let wbMapIdx = 0;
  let wbShown = "";  // the view on the screen

  const savePref = (key, val) => { try { localStorage.setItem(key, String(val)); } catch (_) { /* no storage: it lasts until the page is closed */ } };
  const secondsOf = (v) => Math.max(5, Math.min(300, parseInt(v, 10) || 20));
  const restart = () => { if (window.LanMapWallboardMode.isOn() && state.wbMapCycle) startWallboardMapCycle(); };

  function readPrefs() {
    try {
      state.wbMapCycle = localStorage.getItem(KEYS.on) === "true";
      state.wbMapCycleSec = secondsOf(localStorage.getItem(KEYS.sec));
      const saved = JSON.parse(localStorage.getItem(KEYS.rotation) || "[]");
      if (!Array.isArray(saved) || !saved.length) return;
      const known = new Set(DEFAULT_WB_ROTATION.map((x) => x.id));
      const list = saved.filter((x, i) => known.has(x?.id) && saved.findIndex((y) => y?.id === x.id) === i).map((x) => ({ id: x.id, enabled: Boolean(x.enabled) }));
      state.wbRotation = [...list, ...DEFAULT_WB_ROTATION.filter((x) => !list.some((y) => y.id === x.id)).map((x) => ({ ...x }))];
    } catch (_) { /* no storage, or not ours: the default order */ }
  }

  function wbViewLabel(id) {
    switch (id) {
      case "lan": return t("wbViewLan", "🗺️ Main LAN Map");
      case "iso3d": return t("wbViewIso3d", "🧊 Isometric 3D Floor");
      case "zigbee": return t("wbViewZigbee", "📡 Zigbee Sub-Map");
      case "matter": return t("wbViewMatter", "🔷 Matter Sub-Map");
      case "stats": return t("wbViewStats", "📊 Live Stats");
      case "rack": return t("wbViewRack", "🗄️ Rack View");
      case "ipam": return t("wbViewIpam", "🔢 IPAM Subnet Grid");
      case "table": return t("wbViewTable", "📋 Inventory Table");
      case "zigbee-tab": return t("wbViewSmartHome", "🏠 Smart Home Devices");
      case "flyby": return t("wbViewFlyby", "🛸 3D Flyby");
      default: return id;
    }
  }

  function saveWbRotation() {
    savePref(KEYS.rotation, JSON.stringify(state.wbRotation));
    window.LanMapUiPreferences.save({ wbRotation: state.wbRotation });
    renderWbRotationList();
    restart();
  }

  function moveView(from, to) {
    if (from === null || from === to || to < 0 || to >= state.wbRotation.length) return;
    const [item] = state.wbRotation.splice(from, 1);
    state.wbRotation.splice(to, 0, item);
    saveWbRotation();
  }

  function renderWbRotationList() {
    const listEl = document.getElementById("wb-rotation-list");
    if (!listEl) return;
    listEl.innerHTML = "";
    let dragIdx = null;
    state.wbRotation.forEach((item, idx) => {
      const row = document.createElement("div");
      row.draggable = true;
      row.dataset.idx = String(idx);
      row.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);cursor:grab";
      const left = document.createElement("label");
      left.style.cssText = "display:flex;align-items:center;gap:8px;cursor:pointer;flex:1;font-size:12.5px;text-transform:none;letter-spacing:0;color:var(--text)";
      const handle = document.createElement("span");
      handle.textContent = "⠿";
      handle.style.cssText = "color:var(--muted);font-size:14px;cursor:grab;user-select:none";
      const chk = document.createElement("input");
      chk.type = "checkbox";
      chk.checked = Boolean(item.enabled);
      chk.addEventListener("change", () => {
        item.enabled = chk.checked;
        saveWbRotation();
      });
      const txt = document.createElement("span");
      txt.textContent = wbViewLabel(item.id);
      left.append(handle, chk, txt);

      const btns = document.createElement("div");
      btns.style.cssText = "display:flex;gap:4px";
      for (const [sign, to] of [["▲", idx - 1], ["▼", idx + 1]]) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn xs";
        btn.textContent = sign;
        btn.disabled = to < 0 || to >= state.wbRotation.length;
        btn.addEventListener("click", () => moveView(idx, to));
        btns.append(btn);
      }
      row.append(left, btns);

      row.addEventListener("dragstart", (e) => {
        dragIdx = idx;
        row.style.opacity = "0.5";
        if (e.dataTransfer) e.dataTransfer.effectAllowed = "move";
      });
      row.addEventListener("dragend", () => {
        row.style.opacity = "";
        dragIdx = null;
      });
      row.addEventListener("dragover", (e) => {
        e.preventDefault();
        if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
      });

      row.addEventListener("drop", (e) => {
        e.preventDefault();
        moveView(dragIdx, idx);
      });
      listEl.appendChild(row);
    });
  }

  function labelButton() {
    const btn = byId("btn-wb-mapcycle");
    if (!btn) return;
    btn.classList.toggle("active", Boolean(wbMapCycleTimer));
    btn.textContent = wbMapCycleTimer ? `🔁 ${t("mapsWord", "Views")} (${state.wbMapCycleSec}s)` : t("wbRotateBtn", "🔁 Rotate Views");
  }

  function stopWallboardMapCycle() {
    clearInterval(wbMapCycleTimer);
    wbMapCycleTimer = null;
    labelButton();
  }

  function applyWallboardView(viewId) {
    wbShown = viewId;
    const viewSel = document.getElementById("wb-view-select");
    if (viewSel && [...viewSel.options].some(o => o.value === viewId)) viewSel.value = viewId;
    if (viewId !== "iso3d") {
      window.LanMapRoomView.hide();
    }
    if (viewId !== "auto-mon") {
      window.LanMapAutomationSlide?.close();
    }
    if (viewId === "auto-mon") {
      if (window.LanMapFlyby?.isActive?.()) window.LanMapFlyby.stop();
      window.LanMapAutomationSlide?.open();
      window.LanMapWallboardMode.summary();
      return;
    }
    if (viewId === "iso3d") {
      if (window.LanMapFlyby?.isActive?.()) window.LanMapFlyby.stop();
      const curSite = document.getElementById("wb-site-select")?.value || document.getElementById("filter-site")?.value || "all";
      window.LanMapRoomView.show({ site: curSite });
      window.LanMapWallboardMode.summary();
      return;
    }
    if (viewId === "flyby") {
      app()?.switchTab?.("map", { skipLoad: true });
      window.LanMapFlyby?.start?.();
      window.LanMapWallboardMode.summary();
      return;
    }
    if (window.LanMapFlyby?.isActive?.()) {
      window.LanMapFlyby.stop();
    }
    if (viewId === "lan") {
      app()?.switchTab?.("map", { skipLoad: true });
      app()?.setProtocolSubMap?.(null);
    } else if (viewId === "zigbee" || viewId === "matter") {
      app()?.switchTab?.("map", { skipLoad: true });
      app()?.setProtocolSubMap?.(viewId);
    } else if (viewId === "zigbee-tab") {
      app()?.switchTab?.("zigbee");
    } else if (viewId === "stats" || viewId === "rack" || viewId === "ipam" || viewId === "table" || viewId === "audit" || viewId === "flows") {
      app()?.switchTab?.(viewId);
    }
    window.LanMapWallboardMode.summary();
  }

  function startWallboardMapCycle() {
    clearInterval(wbMapCycleTimer);
    wbMapIdx = 0;
    const stepMap = () => {
      if (!window.LanMapWallboardMode.isOn()) return stopWallboardMapCycle();
      const counts = app()?.getProtocolCounts?.() || { zigbee: 0, matter: 0 };
      const empty = (id) => (id === "zigbee" || id === "matter") && !counts[id];
      const picked = state.wbRotation.filter((x) => x.enabled && !empty(x.id)).map((x) => x.id);
      const seq = picked.length ? picked : ["lan", "zigbee", "matter"].filter((id) => !empty(id));
      wbMapIdx = (wbMapIdx + 1) % seq.length;
      if (wbShown !== seq[wbMapIdx]) applyWallboardView(seq[wbMapIdx]);
    };
    wbMapCycleTimer = setInterval(stepMap, state.wbMapCycleSec * 1000);
    labelButton();
  }

  // The seconds may come from the address of the page: then the views change without saving that.
  function start(seconds) {
    if (seconds) state.wbMapCycleSec = secondsOf(seconds);
    else if (!state.wbMapCycle) return;
    startWallboardMapCycle();
  }

  function syncFields() {
    if (byId("set-wb-mapcycle")) byId("set-wb-mapcycle").checked = state.wbMapCycle;
    if (byId("set-wb-mapcycle-sec")) byId("set-wb-mapcycle-sec").value = String(state.wbMapCycleSec);
  }

  function setCycle(on) {
    state.wbMapCycle = on;
    savePref(KEYS.on, on);
    syncFields();
    if (!window.LanMapWallboardMode.isOn()) return;
    if (on) startWallboardMapCycle();
    else stopWallboardMapCycle();
  }

  byId("btn-wb-mapcycle")?.addEventListener("click", () => setCycle(!wbMapCycleTimer));
  byId("set-wb-mapcycle")?.addEventListener("change", (e) => setCycle(e.target.checked));
  byId("set-wb-mapcycle-sec")?.addEventListener("change", (e) => {
    state.wbMapCycleSec = secondsOf(e.target.value);
    savePref(KEYS.sec, state.wbMapCycleSec);
    syncFields();
    restart();
  });
  byId("wb-view-select")?.addEventListener("change", (e) => applyWallboardView(e.target.value || "lan"));
  window.addEventListener("lanmap:langchange", () => { renderWbRotationList(); labelButton(); });
  readPrefs();
  syncFields();
  renderWbRotationList();
  onSettings((res) => { // a browser that has no order of its own takes the saved one
    const saved = res?.uiPreferences?.wbRotation;
    try { if (!Array.isArray(saved) || localStorage.getItem(KEYS.rotation) !== null) return; } catch (_) { return; }
    savePref(KEYS.rotation, JSON.stringify(saved));
    readPrefs();
    renderWbRotationList();
  });

  window.LanMapWallboardViews = { start, stop: stopWallboardMapCycle };
})();
