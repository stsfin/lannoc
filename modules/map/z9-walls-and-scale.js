/* Z9 Control Center — On a floor plan: setting its scale and drawing walls. */
(() => {
  "use strict";

  const { S, isReadOnly, pushUndoState, svg, flashBanner, saveData } = window.LanMapPage;

  let wallDrawMode = false;
  let wallStartPt = null;
  let wallMaterial = "concrete";
  let calibrateMode = false;
  let calStartPt = null;
  const setCalibrateMode = (on) => {
    calibrateMode = Boolean(on) && !isReadOnly();
    calStartPt = null;
    if (calibrateMode) setWallMode(false);
    document.getElementById("btn-fp-calibrate")?.classList.toggle("active", calibrateMode);
    document.body.classList.toggle("wall-draw-mode", calibrateMode || wallDrawMode);
  };
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (calibrateMode) setCalibrateMode(false);
    if (wallDrawMode) setWallMode(false);
  });
  document.getElementById("btn-fp-calibrate")?.addEventListener("click", () => {
    setCalibrateMode(!calibrateMode);
    if (calibrateMode) flashBanner(window.LanMapCore.t("mapCalStart", "Scale: click two points on the floor plan whose distance you know."), 5000);
  });
  svg.addEventListener("click", async (ev) => {
    if (!calibrateMode || isReadOnly()) return;
    const rect = svg.getBoundingClientRect();
    const wx = (ev.clientX - rect.left - S.view.x) / S.view.scale;
    const wy = (ev.clientY - rect.top - S.view.y) / S.view.scale;
    if (!calStartPt) {
      calStartPt = { x: wx, y: wy };
      flashBanner(window.LanMapCore.t("mapClickEnd", "Now click the end point."), 3500);
    } else {
      const pxDist = Math.hypot(wx - calStartPt.x, wy - calStartPt.y);
      setCalibrateMode(false);
      const rawM = await window.LanMapUI.prompt(window.LanMapCore.t("mapCalAsk", "Distance between the two points in metres"), "10");
      const meters = parseFloat(String(rawM || "").replace(",", "."));
      if (Number.isFinite(meters) && meters > 0 && pxDist > 5) {
        pushUndoState(window.LanMapCore.t("undoPlan", "Floor plan"));
        if (!S.data.meta) S.data.meta = {};
        S.data.meta.pxPerMeter = Math.round((pxDist / meters) * 100) / 100;
        saveData(true);
        window.LanMapMinimap.draw();
        flashBanner(window.LanMapCore.t("mapCalDone", "Scale set: {n} pixels per metre.", { n: S.data.meta.pxPerMeter }), 4000);
      }
    }
  });
  const btnDrawWall = document.getElementById("btn-draw-wall");
  const btnClearWalls = document.getElementById("btn-clear-walls");
  const wallBar = document.getElementById("wall-draw-bar");
  const setWallMode = (on) => {
    wallDrawMode = Boolean(on) && !isReadOnly();
    wallStartPt = null;
    if (wallDrawMode) setCalibrateMode(false);
    if (btnDrawWall) btnDrawWall.classList.toggle("active", wallDrawMode);
    if (wallBar) wallBar.classList.toggle("hidden", !wallDrawMode);
    document.body.classList.toggle("wall-draw-mode", wallDrawMode || calibrateMode);
  };
  if (btnDrawWall) btnDrawWall.addEventListener("click", () => setWallMode(!wallDrawMode));
  document.getElementById("btn-wall-done")?.addEventListener("click", () => setWallMode(false));
  const WALL_MATERIAL_DB = { glass: 2.0, drywall: 3.5, wood: 4.0, brick: 8.0, concrete: 12.0, metal: 20.0 };
  const wallMatSelect = document.getElementById("wall-material-select");
  if (wallMatSelect) {
    wallMatSelect.addEventListener("change", () => {
      const val = String(wallMatSelect.value || "concrete").toLowerCase();
      wallMaterial = Object.prototype.hasOwnProperty.call(WALL_MATERIAL_DB, val) ? val : "concrete";
    });
  }
  if (btnClearWalls) {
    btnClearWalls.addEventListener("click", () => {
      if (isReadOnly()) return;
      if (!S.data.meta?.walls?.length) return;
      pushUndoState(window.LanMapCore.t("undoPlan", "Floor plan"));
      S.data.meta.walls = [];
      saveData(true);
      window.LanMapMinimap.draw();
      flashBanner(window.LanMapCore.t("mapWallsCleared", "All walls removed."), 3000);
    });
  }
  svg.addEventListener("click", (ev) => {
    if (!wallDrawMode || isReadOnly()) return;
    if (ev.target && ev.target.classList?.contains("fp-wall")) {
      const idx = parseInt(ev.target.getAttribute("data-wall-idx") || "-1", 10);
      if (idx >= 0 && Array.isArray(S.data.meta?.walls)) {
        pushUndoState(window.LanMapCore.t("undoPlan", "Floor plan"));
        S.data.meta.walls.splice(idx, 1);
        wallStartPt = null;
        saveData(true);
        window.LanMapMinimap.draw();
        flashBanner(window.LanMapCore.t("mapWallRemoved", "Wall removed."), 2200);
      }
      return;
    }
    const rect = svg.getBoundingClientRect();
    const wx = Math.round(((ev.clientX - rect.left - S.view.x) / S.view.scale) / 10) * 10;
    const wy = Math.round(((ev.clientY - rect.top - S.view.y) / S.view.scale) / 10) * 10;
    if (!wallStartPt) {
      wallStartPt = { x: wx, y: wy };
      flashBanner(window.LanMapCore.t("mapClickEnd", "Now click the end point."), 3500);
    } else {
      pushUndoState(window.LanMapCore.t("undoPlan", "Floor plan"));
      if (!S.data.meta) S.data.meta = {};
      if (!Array.isArray(S.data.meta.walls)) S.data.meta.walls = [];
      const lossDb = WALL_MATERIAL_DB[wallMaterial] ?? 12.0;
      S.data.meta.walls.push({ x1: wallStartPt.x, y1: wallStartPt.y, x2: wx, y2: wy, kind: wallMaterial, loss_db: lossDb });
      wallStartPt = null;
      saveData(true);
      window.LanMapMinimap.draw();
      flashBanner(window.LanMapCore.t("mapWallAdded", "Wall added: {name}", { name: wallMatSelect?.selectedOptions[0]?.textContent || wallMaterial }), 2500);
    }
  });
})();
