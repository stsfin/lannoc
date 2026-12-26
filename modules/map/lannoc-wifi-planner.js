/* Z9 Control Center — The Wi-Fi planner: a window where access points are placed on the floor plan to see their reach. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { reach, svgEl, wallClass } = window.LanMapWifiCoverage;
  const FP = window.LanMapFloorplan;
  const { planUrl } = window.LanMapImages;
  const byId = (id) => document.getElementById(id);
  const app = () => window.LanMapApp;
  let pickedAp = null;
  let floor = null;  // null: not chosen yet

  const isAp = (n) => n?.category === "router" || n?.category === "ap";
  const isOpen = () => Boolean(byId("wifi-planner-modal")?.classList.contains("open"));

  function drawFloors(floors) {
    const listEl = byId("wp-ap-list");
    if (!listEl) return;
    let bar = byId("wp-floor-bar");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "wp-floor-bar";
      bar.style.cssText = "display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;font-size:12px";
      listEl.before(bar);
    }
    bar.style.display = floors.length ? "flex" : "none";
    bar.innerHTML = `<span class="hint" style="margin:0;font-weight:600">${esc(t("wpFloorLbl", "Floor / Building"))}:</span>
      <select id="wp-floor-sel" style="font-size:12px;min-width:170px">
        <option value="all">${esc(t("wpAllFloors", "All Floors"))} (${floors.length})</option>
        ${floors.map((f) => `<option value="${esc(f)}" ${floor === f ? "selected" : ""}>${esc(f)}</option>`).join("")}
      </select>`;
    byId("wp-floor-sel").addEventListener("change", (e) => { floor = e.target.value; draw(); });
  }

  // Where an access point stands on the plan. One that has not been placed yet gets a spot, without saving it.
  function spotOf(ap, idx, w, h) {
    if (ap.fpX != null && ap.fpY != null) return { x: Number(ap.fpX), y: Number(ap.fpY) };
    return { x: Math.round(w * (0.28 + ((idx * 0.22) % 0.5))), y: Math.round(h * (0.28 + ((Math.floor(idx / 2) * 0.24) % 0.5))) };
  }

  function savePlaces() {
    const places = {};
    for (const n of app().getData().nodes) if (isAp(n) && n.fpX != null && n.fpY != null) places[n.id] = { fpX: n.fpX, fpY: n.fpY };
    window.LanMapUiPreferences.save({ wifiPlannerPositions: places });
  }

  function saved() {
    app().saveData(true);
    savePlaces();
    app().render();
    window.LanMapWifiCoverage.draw();
    draw();
  }

  function draw() {
    const svg = byId("wp-svg");
    if (!svg || !app()) return;
    const d = app().getData() || {};
    const nodes = d.nodes || [];
    const floors = [...new Set(nodes.map((n) => app().getNodeFloorKey(n)).filter(Boolean))].sort();
    if (floor === null) {
      const onMap = app().getFloorFilter();
      floor = floors.includes(onMap) ? onMap : (floors[0] || "all");
    }
    if (!floors.includes(floor)) floor = "all";
    drawFloors(floors);

    const plan = (floor !== "all" && FP.planOf(floor)) || FP.planOf("") || {};
    const { w, h } = FP.sizeOf(plan);
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.innerHTML = "";

    const aps = nodes.filter((n) => isAp(n) && (floor === "all" || app().getNodeFloorKey(n) === floor));
    const listEl = byId("wp-ap-list");
    if (listEl) {
      listEl.innerHTML = aps.length
        ? aps.map((ap) => `<button type="button" class="btn xs wp-ap-chip${pickedAp === ap.id ? " active" : ""}" data-apid="${esc(ap.id)}">📡 ${esc(ap.label || ap.id)}</button>`).join("")
        : `<span class="hint">${esc(t("wpNoAps", "No Router or Access Point nodes found in topology."))}</span>`;
      listEl.querySelectorAll(".wp-ap-chip").forEach((btn) => btn.addEventListener("click", () => { pickedAp = btn.dataset.apid; draw(); }));
    }

    const url = planUrl(plan.url);
    if (url) {
      const img = svgEl("image", { x: 0, y: 0, width: w, height: h, opacity: 0.85, href: url });
      img.style.pointerEvents = "none";
      svg.appendChild(img);
    } else {
      const hint = svgEl("text", { x: w / 2, y: h / 2, "text-anchor": "middle", fill: "#94a3b8", "font-size": 24 });
      hint.textContent = t("wpNoFp", "No floorplan uploaded yet — drag APs on grid or upload a floorplan in ⚙️ Settings");
      svg.appendChild(hint);
    }

    const { ppm, r24, r5 } = reach(d.meta, Math.round(Math.min(w, h) * 0.34), Math.round(Math.min(w, h) * 0.2));
    // The scale is measured on the map, where the plan may be enlarged.
    const scale = Math.max(0.05, Number(plan.scale) || 1);
    const r = ppm > 0 ? { r24: r24 / scale, r5: r5 / scale } : { r24, r5 };
    if (byId("wp-scale-info")) {
      byId("wp-scale-info").textContent = ppm > 0
        ? `${t("wpCalibrated", "Calibrated")} (${ppm} px/m): 5 GHz = 10m, 2.4 GHz = 18m`
        : t("wpDragHint", "Drag AP / Mesh markers onto the floorplan (use 📏 Calibrate Scale in Edit for exact meters)");
    }

    const onPlan = (v, axis) => (Number(v) - (Number(plan[axis]) || 0)) / scale;
    for (const wall of Array.isArray(d.meta?.walls) ? d.meta.walls : []) {
      svg.appendChild(svgEl("line", { x1: onPlan(wall.x1, "x"), y1: onPlan(wall.y1, "y"), x2: onPlan(wall.x2, "x"), y2: onPlan(wall.y2, "y"), class: wallClass(wall) }));
    }
    aps.forEach((ap, idx) => drawAp(svg, ap, spotOf(ap, idx, w, h), r, { w, h, plan, scale }));
    if (byId("btn-wp-reset")) byId("btn-wp-reset").disabled = app().isReadOnly() || !aps.some((n) => n.fpX != null);
  }

  function drawAp(svg, ap, at, r, on) {
    const rings = [svgEl("circle", { class: "ap-ring ap-ring-24", r: r.r24 }), svgEl("circle", { class: "ap-ring ap-ring-5", r: r.r5 })];
    const g = svgEl("g", { class: "wp-ap-marker", "data-apid": ap.id });
    g.style.cursor = app().isReadOnly() ? "default" : "grab";
    g.appendChild(svgEl("circle", { r: 15, fill: ap.category === "router" ? "#38bdf8" : "#2dd4bf", stroke: pickedAp === ap.id ? "#ffffff" : "#0f172a", "stroke-width": 3 }));
    const icon = svgEl("text", { y: 5, "text-anchor": "middle", "font-size": 14 });
    icon.textContent = "📡";
    const label = svgEl("text", { y: 29, "text-anchor": "middle", fill: "#f8fafc", "font-size": 12, "font-weight": 700, "paint-order": "stroke", stroke: "#0f172a", "stroke-width": 3 });
    label.textContent = ap.label || ap.id;
    g.append(icon, label);
    const move = (x, y) => {
      at = { x: Math.max(0, Math.min(on.w, Math.round(x))), y: Math.max(0, Math.min(on.h, Math.round(y))) };
      for (const ring of rings) { ring.setAttribute("cx", at.x); ring.setAttribute("cy", at.y); }
      g.setAttribute("transform", `translate(${at.x},${at.y})`);
    };
    move(at.x, at.y);
    svg.append(...rings, g);

    g.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0) return;
      ev.preventDefault();
      pickedAp = ap.id;
      let moved = false;
      const onMove = (mv) => {
        if (app().isReadOnly()) return;
        const p = new DOMPoint(mv.clientX, mv.clientY).matrixTransform(svg.getScreenCTM().inverse());
        moved = true;
        move(p.x, p.y);
      };
      const onEnd = (up) => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onEnd);
        window.removeEventListener("pointercancel", onEnd);
        const now = app().getNode(ap.id);  // the map may have been loaded again meanwhile
        if (!moved || !now || up.type === "pointercancel") return draw();
        window.LanMapUndo.push(t("undoMove", "Move devices"));
        now.fpX = at.x;
        now.fpY = at.y;
        if (on.plan.visible && on.plan.url) {
          now.x = Math.round((Number(on.plan.x) || 0) + at.x * on.scale);
          now.y = Math.round((Number(on.plan.y) || 0) + at.y * on.scale);
        }
        saved();
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onEnd);
      window.addEventListener("pointercancel", onEnd);
    });
  }

  function open() {
    byId("wifi-planner-modal")?.classList.add("open");
    draw();
  }
  const close = () => byId("wifi-planner-modal")?.classList.remove("open");

  byId("btn-wifi-planner")?.addEventListener("click", open);
  byId("btn-close-wifi-planner")?.addEventListener("click", close);
  byId("btn-wp-reset")?.addEventListener("click", async () => {
    if (app().isReadOnly() || !(await window.LanMapUI.confirm(t("apResetAsk", "Put the access points shown here back to their starting places on the plan?"), { danger: true }))) return;
    window.LanMapUndo.push(t("undoMove", "Move devices"));
    for (const n of app().getData().nodes) {
      if (!isAp(n) || (floor !== "all" && app().getNodeFloorKey(n) !== floor)) continue;
      delete n.fpX;
      delete n.fpY;
    }
    saved();
  });
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !isOpen() || document.querySelector(".lmui-backdrop")) return;
    e.stopImmediatePropagation();
    close();
  }, true);
  const redraw = () => { if (isOpen()) draw(); };
  window.addEventListener("lanmap:langchange", redraw);
  window.addEventListener("lanmap:map-loaded", redraw);
})();
