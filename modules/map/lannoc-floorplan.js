/* Z9 Control Center — The floor plan behind the map: which one is shown, and drawing it. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const { planUrl } = window.LanMapImages;
  const SVG_NS = "http://www.w3.org/2000/svg";
  const XLINK_NS = "http://www.w3.org/1999/xlink";
  const app = () => window.LanMapApp;
  const sizes = new Map();  // pictures without a saved size: what the browser measured

  // A floor has its own plan (key: its name). The key "" is the plan for all floors.
  function planOf(key) {
    const meta = app()?.getData?.()?.meta;
    const plan = key ? meta?.floorplans?.[key] : meta?.floorplan;
    return plan && typeof plan === "object" ? plan : null;
  }

  // The plan the map shows now: that of the chosen floor, or else the one for all floors.
  function shown() {
    const floor = app()?.getFloorFilter?.();
    const key = floor && floor !== "all" && planOf(floor) ? floor : "";
    return { key, plan: planOf(key) };
  }

  function nodesOn(key) {
    const nodes = app()?.getData?.()?.nodes || [];
    return key ? nodes.filter((n) => app().getNodeFloorKey(n) === key) : nodes;
  }

  function sizeOf(plan) {
    const known = sizes.get(planUrl(plan?.url));
    return { w: Number(plan?.width) || known?.w || 1600, h: Number(plan?.height) || known?.h || 1000 };
  }

  function draw() {
    const layer = document.getElementById("floorplan-layer");
    if (!layer) return;
    layer.innerHTML = "";
    const { plan } = shown();
    const url = planUrl(plan?.url);
    if (url && plan.visible === true) {
      const scale = Math.max(0.05, Math.min(10, Number(plan.scale) || 1));
      const img = document.createElementNS(SVG_NS, "image");
      const setSize = () => {
        const { w, h } = sizeOf(plan);
        img.setAttribute("width", String(Math.round(w * scale)));
        img.setAttribute("height", String(Math.round(h * scale)));
      };
      img.setAttribute("x", String(Number(plan.x) || 0));
      img.setAttribute("y", String(Number(plan.y) || 0));
      setSize();
      img.setAttribute("opacity", String(Math.max(0, Math.min(1, plan.opacity !== undefined ? Number(plan.opacity) : 0.35))));
      img.setAttribute("preserveAspectRatio", "xMidYMid meet");
      img.setAttribute("href", url);
      img.setAttributeNS(XLINK_NS, "xlink:href", url);
      img.style.pointerEvents = "none";
      layer.appendChild(img);
      if (!(Number(plan.width) > 0) && !sizes.has(url)) {
        const probe = new Image();
        probe.onload = () => {
          sizes.set(url, { w: probe.naturalWidth || 1600, h: probe.naturalHeight || 1000 });
          setSize();
        };
        probe.src = url;
      }
    }
    window.LanMapWifiCoverage?.draw?.();  // the walls lie on the plan
  }

  // Makes a plan so large that it lies behind all its devices.
  function fit({ key, plan }) {
    if (app().isReadOnly()) return;
    if (!plan?.url) {
      app().flashBanner(t("uploadFpBeforeScale", "Upload a floorplan first before scaling it to fit."), 3500);
      return;
    }
    const nodes = nodesOn(key);
    if (!nodes.length) return;
    window.LanMapUndo.push(t("undoPlan", "Floor plan"));
    const { w, h } = sizeOf(plan);
    const span = (axis, pad) => {
      const all = nodes.map((n) => Number(n[axis]) || 0);
      const from = Math.min(...all) - pad;
      return { from, size: Math.max(400, Math.max(...all) + pad - from) };
    };
    const x = span("x", 120);
    const y = span("y", 80);
    const scale = Math.round(Math.max(0.2, Math.min(8, Math.max(x.size / w, y.size / h))) * 20) / 20;
    plan.scale = scale;
    plan.x = Math.round((x.from + x.size / 2 - (w * scale) / 2) / 10) * 10;
    plan.y = Math.round((y.from + y.size / 2 - (h * scale) / 2) / 10) * 10;
    plan.visible = true;
    changed();
    app().fitView();
    app().flashBanner(t("fpScaled", "📐 Scaled the floor plan to {s}× (Ctrl+Z to undo)", { s: scale }), 4500);
  }

  function changed() {
    app().saveData(true);
    draw();
    sync();
  }

  const sync = () => window.LanMapFloorplanCard?.sync?.();

  window.addEventListener("lanmap:map-loaded", () => { draw(); sync(); });

  window.LanMapFloorplan = { planOf, shown, nodesOn, sizeOf, draw, fit, changed, sync };
})();
