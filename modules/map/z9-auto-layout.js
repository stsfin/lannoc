/* Z9 Control Center — Arranges the devices by itself, fits the result to the window and can put everything back. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const Shapes = window.LanMapLayoutShapes;
  const FP = window.LanMapFloorplan;
  const app = () => window.LanMapApp;
  let before = null;  // positions before the first automatic layout
  let last = null;    // the layout that still stands as it was made: { mode, vw, vh, changes }
  let resizeTimer = null;

  function windowSize() {
    const wrap = document.getElementById("canvas-wrap");
    const vw = wrap?.clientWidth || window.innerWidth || 1600;
    const vh = wrap?.clientHeight || window.innerHeight || 900;
    return { vw, vh, aspect: vw / Math.max(1, vh) };
  }

  const network = () => app()?.getData?.()?.meta?.workspaceId || "";

  function rememberPositions() {
    if (before?.network === network()) return;
    const d = app().getData();
    const plans = [["", d.meta?.floorplan], ...Object.entries(d.meta?.floorplans || {})].filter(([, p]) => p);
    before = {
      network: network(),
      nodes: new Map(d.nodes.map((n) => [n.id, { x: n.x, y: n.y }])),
      plans: plans.map(([key, p]) => [key, { x: p.x, y: p.y, scale: p.scale, visible: p.visible }]),
    };
  }

  function arrange(mode) {
    const { nodes, links = [] } = app().getData();
    if (mode === "tree") Shapes.tree(nodes, links, windowSize().aspect);
    else if (mode === "star") Shapes.star(nodes, links);
    else Shapes.roomGrid(nodes);
  }

  function run(mode, target = FP.shown()) {
    const d = app()?.getData?.();
    if (!d?.nodes?.length || app().isReadOnly()) return;
    const onPlan = mode === "floorplan-rooms";
    if (onPlan && !target.plan?.url) {
      app().flashBanner(t("uploadFpBeforeArrange", "Upload a floorplan first to use Arrange Rooms + Fit Floorplan."), 4000);
      return;
    }
    rememberPositions();
    window.LanMapUndo.push(t("undoArrange", "Arrange devices"));
    if (onPlan) {
      const nodes = FP.nodesOn(target.key);
      if (nodes.length) Shapes.floorplanRooms(nodes, target.plan, FP.sizeOf(target.plan));
    } else arrange(mode);
    const { vw, vh } = windowSize();
    last = onPlan ? null : { mode, vw, vh, changes: window.LanMapUndo.changes() };

    app().saveData(true);
    app().render();
    FP.sync();
    app().fitView();
    app().flashBanner({
      tree: () => t("treeLayoutBanner", "🌳 Applied Hierarchy Tree layout (Ctrl+Z to undo)"),
      star: () => t("starLayoutBanner", "⭐ Applied Star / Radial layout (Ctrl+Z to undo)"),
      "room-grid": () => t("roomGridLayoutBanner", "🏠 Applied Room Grid layout (Ctrl+Z to undo)"),
      "floorplan-rooms": () => t("fpRoomsLayoutBanner", "📐 Arranged rooms inside floorplan & scaled to {s}× (Ctrl+Z to undo)", { s: target.plan?.scale || 1 }),
    }[mode](), 5000);
  }

  // The window has another shape: the layout is made again for it. Not once anything on the map has been changed since.
  function refit() {
    if (!last || app()?.isReadOnly?.() || document.getElementById("map-view")?.classList.contains("hidden")) return false;
    if (last.changes !== window.LanMapUndo.changes()) {
      last = null;
      return false;
    }
    const { vw, vh, aspect } = windowSize();
    if (Math.abs(vw - last.vw) < 60 && Math.abs(aspect - last.vw / Math.max(1, last.vh)) < 0.15) return false;
    Object.assign(last, { vw, vh });
    arrange(last.mode);
    app().saveData(true);
    app().render();
    return true;
  }

  // Back to the positions before the first automatic layout. Devices that came later stay where they are.
  function restore() {
    if (app().isReadOnly() || !before || before.network !== network()) return false;
    const saved = before;
    window.LanMapUndo.push(t("undoArrange", "Arrange devices"));
    before = null;
    last = null;
    for (const n of app().getData().nodes) if (saved.nodes.has(n.id)) Object.assign(n, saved.nodes.get(n.id));
    for (const [key, values] of saved.plans) if (FP.planOf(key)) Object.assign(FP.planOf(key), values);
    app().saveData(true);
    app().render();
    FP.sync();
    app().fitView();
    app().flashBanner(t("restoredPreArrange", "↺ Restored pre-arrange node positions & floorplan scale"), 4500);
    return true;
  }

  document.getElementById("viz-layout")?.addEventListener("change", (e) => {
    const mode = e.target.value;
    e.target.value = "";
    if (["tree", "room-grid", "floorplan-rooms", "star"].includes(mode)) run(mode);
  });
  document.getElementById("btn-restore-layout")?.addEventListener("click", () => {
    if (!app().isReadOnly() && !restore()) app().flashBanner(t("layoutNothing", "No automatic layout has been used since this page was opened, so there is nothing to restore."), 4500);
  });
  window.addEventListener("resize", () => {
    if (!last) return;
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => { if (refit()) app().fitView(); }, 220);
  });

  window.LanMapAutoLayout = { run, refit, restore };
})();
