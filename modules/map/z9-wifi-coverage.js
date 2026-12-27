/* Z9 Control Center — Walls on the floor plan and the Wi-Fi reach of routers and access points. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const { nodeOnline } = window.LanMapLook;
  const SVG_NS = "http://www.w3.org/2000/svg";
  const RINGS_KEY = "lanmap_viz_ap_rings_v1";
  const app = () => window.LanMapApp;
  let ringsOn = false;
  try { ringsOn = localStorage.getItem(RINGS_KEY) === "true"; } catch (_) { /* no storage */ }

  function rayHitsSegment(ox, oy, dx, dy, maxR, x1, y1, x2, y2) {
    const sx = x2 - x1;
    const sy = y2 - y1;
    const denom = dx * sy - dy * sx;
    if (Math.abs(denom) < 1e-6) return false;
    const t = ((x1 - ox) * sy - (y1 - oy) * sx) / denom;
    const u = ((x1 - ox) * dy - (y1 - oy) * dx) / denom;
    return t > 2 && t < maxR && u >= 0 && u <= 1;
  }

  const WALL_MATERIAL_FACTOR = {
    glass: 0.90,
    drywall: 0.82,
    wood: 0.78,
    brick: 0.68,
    concrete: 0.58,
    metal: 0.40,
  };
  function _wallMat(w) {
    const k = String(w?.kind || w?.material || "concrete").toLowerCase();
    return Object.prototype.hasOwnProperty.call(WALL_MATERIAL_FACTOR, k) ? k : "concrete";
  }

  function renderFloorplanWalls(walls) {
    const fpLayer = document.getElementById("floorplan-layer");
    if (!fpLayer) return;
    fpLayer.querySelectorAll(".fp-walls-group").forEach(el => el.remove());
    if (!Array.isArray(walls) || !walls.length) return;
    const wg = document.createElementNS(SVG_NS, "g");
    wg.setAttribute("class", "fp-walls-group");
    walls.forEach((w, idx) => {
      if (!w || w.x1 === undefined || w.x2 === undefined) return;
      const mat = _wallMat(w);
      const line = document.createElementNS(SVG_NS, "line");
      line.setAttribute("x1", w.x1);
      line.setAttribute("y1", w.y1);
      line.setAttribute("x2", w.x2);
      line.setAttribute("y2", w.y2);
      line.setAttribute("data-wall-idx", String(idx));
      line.setAttribute("data-wall-mat", mat);
      line.setAttribute("class", `fp-wall fp-wall-${mat}`);
      const title = document.createElementNS(SVG_NS, "title");
      title.textContent = (document.getElementById(`wall-mat-opt-${mat}`)?.textContent || mat).trim();
      line.appendChild(title);
      wg.appendChild(line);
    });
    fpLayer.appendChild(wg);
  }

  const svgEl = (tag, attrs) => {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
    return el;
  };

  // Reach in map units: from the calibrated scale, or else a rough picture of it.
  const reach = (meta, r24, r5) => {
    const ppm = Number(meta?.pxPerMeter) || 0;
    return { ppm, r24: ppm > 0 ? Math.round(ppm * 18) : r24, r5: ppm > 0 ? Math.round(ppm * 10) : r5 };
  };

  // Every wall between shortens the reach in that direction.
  function reachPoints(cx, cy, baseR, walls) {
    const pts = [];
    const rays = 48;
    for (let i = 0; i < rays; i++) {
      const ang = (i / rays) * Math.PI * 2;
      const dx = Math.cos(ang);
      const dy = Math.sin(ang);
      let r = baseR;
      for (const w of walls) {
        if (rayHitsSegment(cx, cy, dx, dy, r, Number(w.x1), Number(w.y1), Number(w.x2), Number(w.y2))) r *= WALL_MATERIAL_FACTOR[_wallMat(w)];
      }
      pts.push(`${(cx + dx * r).toFixed(1)},${(cy + dy * r).toFixed(1)}`);
    }
    return pts.join(" ");
  }

  function draw() {
    const hostLayer = document.getElementById("zones-layer") || document.getElementById("floorplan-layer");
    if (!hostLayer) return;
    hostLayer.querySelectorAll(".ap-coverage-group").forEach((el) => el.remove());
    const data = app()?.getData?.() || {};
    const walls = Array.isArray(data.meta?.walls) ? data.meta.walls : [];
    renderFloorplanWalls(walls);
    if (!ringsOn || !app() || app().getProtocolSubMap()) return;

    const floor = app().getFloorFilter() || "all";
    const site = app().getSiteFilter() || "all";
    const aps = (data.nodes || []).filter((n) => ["router", "ap"].includes(n?.category) && nodeOnline(n) !== false
      && (floor === "all" || app().getNodeFloorKey(n) === floor) && (site === "all" || String(n.site || "").trim() === site));
    if (!aps.length) return;

    const g = svgEl("g", { class: "ap-coverage-group", "pointer-events": "none" });
    const { ppm, r24, r5 } = reach(data.meta, 340, 200);
    for (const ap of aps) {
      const cx = Number(ap.x) || 0;
      const cy = Number(ap.y) || 0;
      for (const [r, band] of [[r24, "24"], [r5, "5"]]) {
        g.appendChild(walls.length
          ? svgEl("polygon", { class: `ap-ring ap-ring-${band}`, points: reachPoints(cx, cy, r, walls) })
          : svgEl("circle", { class: `ap-ring ap-ring-${band}`, cx, cy, r }));
      }
      const lbl = svgEl("text", { class: "ap-ring-label", x: cx, y: cy - r5 - 4, "text-anchor": "middle" });
      lbl.textContent = `${ap.label || "AP"} · ${ppm > 0 ? "10m / 18m" : "5GHz / 2.4GHz"}${walls.length ? t("wallAtten", " (Wall-Atten)") : ""}`;
      g.appendChild(lbl);
    }
    hostLayer.appendChild(g);
  }

  const btn = document.getElementById("btn-ap-rings");
  btn?.classList.toggle("active", ringsOn);
  btn?.addEventListener("click", () => {
    ringsOn = !ringsOn;
    try { localStorage.setItem(RINGS_KEY, String(ringsOn)); } catch (_) { /* no storage: it lasts until the page is closed */ }
    btn.classList.toggle("active", ringsOn);
    draw();
  });

  window.LanMapWifiCoverage = { draw, reach, svgEl, wallClass: (w) => `fp-wall fp-wall-${_wallMat(w)}` };
})();
