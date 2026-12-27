/* Z9 Control Center — Moving and zooming the map, fitting it to the window, and the view it opens with. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const {
    S, isReadOnly, pushUndoState, svg, canvasWrap, applyTransform, getNode, isZigbeeChildNode, getNodeProtocolKind,
    flashBanner, getIsolatedVisibleIds, matchesFilter, toggleConnectMode, getCardSize, render,
  } = P;

  // Pan & Zoom
  let panning = false, panStartX = 0, panStartY = 0, panOrigX = 0, panOrigY = 0;
  canvasWrap.addEventListener("mousedown", (e) => {
    if (e.target !== svg && e.target !== canvasWrap) return;
    if (e.shiftKey || window.LanMapMultiSelect.isActive()) return;
    if (S.connectMode) { toggleConnectMode(false); return; }
    S.selected = null;
    render(); P.renderInspector();
    panning = true;
    canvasWrap.classList.add("panning");
    panStartX = e.clientX; panStartY = e.clientY;
    panOrigX = S.view.x; panOrigY = S.view.y;
  });
  window.addEventListener("mousemove", (e) => {
    if (!panning) return;
    S.view.x = panOrigX + (e.clientX - panStartX);
    S.view.y = panOrigY + (e.clientY - panStartY);
    applyTransform();
  });
  window.addEventListener("mouseup", () => {
    panning = false;
    canvasWrap.classList.remove("panning");
  });
  canvasWrap.addEventListener("wheel", (e) => {
    e.preventDefault();
    const rect = canvasWrap.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const factor = e.deltaY < 0 ? 1.1 : 0.9;
    const nextScale = Math.min(2.2, Math.max(0.08, S.view.scale * factor));
    S.view.x = mx - (mx - S.view.x) * (nextScale / S.view.scale);
    S.view.y = my - (my - S.view.y) * (nextScale / S.view.scale);
    S.view.scale = nextScale;
    applyTransform();
  }, { passive: false });

  function fitView() {
    window.LanMapAutoLayout.refit();
    if (!S.data.nodes.length) return;
    const isolatedIds = getIsolatedVisibleIds();
    const subMapHubIds = new Set();
    if (S.protocolSubMap) {
      for (const l of (S.data.links || [])) {
        const a = getNode(l.from);
        const b = getNode(l.to);
        if (a && b) {
          if (getNodeProtocolKind(a) === S.protocolSubMap) subMapHubIds.add(b.id);
          if (getNodeProtocolKind(b) === S.protocolSubMap) subMapHubIds.add(a.id);
        }
      }
    }
    const baseVisible = S.data.nodes.filter(n => {
      if (isolatedIds && !isolatedIds.has(n.id)) return false;
      if (S.protocolSubMap) return getNodeProtocolKind(n) === S.protocolSubMap || subMapHubIds.has(n.id);
      if (!S.showZigbeeInline && isZigbeeChildNode(n)) return false;
      return true;
    });
    const filtering = !isolatedIds && (S.highlightIds !== null || S.searchTerm !== "" || S.siteFilter !== "all" || S.roomFilter !== "all" || S.floorFilter !== "all" || S.catFilter !== "all" || S.statusFilter !== "all");
    const filteredVisible = filtering ? baseVisible.filter(matchesFilter) : baseVisible;
    const targetNodes = filteredVisible.length ? filteredVisible : (baseVisible.length ? baseVisible : S.data.nodes);
    const { w: cw, h: ch } = getCardSize();
    const xs = targetNodes.map(n => n.x);
    const ys = targetNodes.map(n => n.y);
    const minX = Math.min(...xs) - (cw / 2 + 40), maxX = Math.max(...xs) + (cw / 2 + 40);
    const minY = Math.min(...ys) - (ch / 2 + 40), maxY = Math.max(...ys) + (ch / 2 + 60);
    const rect = canvasWrap.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const scaleX = rect.width / (maxX - minX);
    const scaleY = rect.height / (maxY - minY);
    S.view.scale = Math.min(1.25, Math.max(0.08, Math.min(scaleX, scaleY)));
    S.view.x = (rect.width - (maxX - minX) * S.view.scale) / 2 - minX * S.view.scale;
    S.view.y = (rect.height - (maxY - minY) * S.view.scale) / 2 - minY * S.view.scale;
    applyTransform();
    window.LanMapMinimap.draw();
  }

  // Toolbar controls
  function zoomBy(factor) {
    const rect = canvasWrap.getBoundingClientRect();
    const cx = rect.width / 2;
    const cy = rect.height / 2;
    const nextScale = Math.min(2.2, Math.max(0.08, S.view.scale * factor));
    S.view.x = cx - (cx - S.view.x) * (nextScale / S.view.scale);
    S.view.y = cy - (cy - S.view.y) * (nextScale / S.view.scale);
    S.view.scale = nextScale;
    applyTransform();
  }

  const DEFAULT_VIEW_KEY = "lanmap_default_view_v1";
  function getSavedDefaultView() {
    try {
      const raw = localStorage.getItem(DEFAULT_VIEW_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (typeof parsed?.x === "number" && typeof parsed.y === "number" && typeof parsed.scale === "number") {
          return { x: parsed.x, y: parsed.y, scale: parsed.scale, floorplanVisible: Boolean(parsed.floorplanVisible) };
        }
      }
    } catch {}
    return { x: 40, y: 20, scale: 0.72 };
  }
  document.getElementById("btn-reset-view")?.addEventListener("click", () => {
    const def = getSavedDefaultView();
    window.LanMapAutoLayout.restore();
    const { plan } = window.LanMapFloorplan.shown();
    if (plan && def.floorplanVisible !== undefined && def.floorplanVisible !== (plan.visible === true) && !isReadOnly()) {
      pushUndoState(window.LanMapCore.t("undoPlan", "Floor plan"));
      plan.visible = def.floorplanVisible;
      window.LanMapFloorplan.changed();
    }
    S.view = { x: def.x, y: def.y, scale: def.scale };
    applyTransform();
    window.LanMapMinimap.draw();
  });
  document.getElementById("btn-save-default-view")?.addEventListener("click", async () => {
    const { t } = window.LanMapCore;
    if (!P.bundlesAllowed()) return;
    const shown = { ...S.view };
    if (!(await window.LanMapUI.confirm(t("dvAsk", "Save the current view as the default view? It replaces the one saved before.")))) return;
    try {
      const dv = {
        ...shown,
        floorplanVisible: window.LanMapFloorplan.shown().plan?.visible === true
      };
      localStorage.setItem(DEFAULT_VIEW_KEY, JSON.stringify(dv));
      window.LanMapUiPreferences.save({ defaultView: dv });
      flashBanner(t("dvSaved", "📌 This view is now the default view"), 3500);
    } catch {}
  });

  document.getElementById("btn-zin").addEventListener("click", () => zoomBy(1.18));
  document.getElementById("btn-zout").addEventListener("click", () => zoomBy(0.84));

  document.getElementById("btn-fit").addEventListener("click", fitView);

  Object.assign(P, { fitView });
})();
