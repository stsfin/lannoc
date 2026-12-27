/* Z9 Control Center — The map as a file: picture, JSON and bundles, out of Z9 and back in. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const {
    S, isReadOnly, authFetch, apiBase, pushUndoState, svg, flashBanner, ensureCustomIcons, renderCustomIconsGallery,
    setDirty, serverHas, networkOf, saveData, getCardSize, render, fitView, renderInspector, tellMapLoaded,
  } = P;

  // Export / Import / Reset / Export SVG
  function buildExportSvgNode() {
    if (!S.data.nodes.length) return null;
    const cloneSvg = svg.cloneNode(true);
    const { w: cw, h: ch } = getCardSize();
    const xs = S.data.nodes.map(n => n.x);
    const ys = S.data.nodes.map(n => n.y);
    const minX = Math.min(...xs) - (cw / 2 + 60);
    const minY = Math.min(...ys) - (ch / 2 + 60);
    const w = Math.max(...xs) - minX + (cw / 2 + 60);
    const h = Math.max(...ys) - minY + (ch / 2 + 60);
    const cs = getComputedStyle(document.documentElement);
    const v = (name, fallback) => (cs.getPropertyValue(name).trim() || fallback);

    const styleEl = document.createElementNS("http://www.w3.org/2000/svg", "style");
    styleEl.textContent = `
      svg { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif; }
      .node-card { rx: 10px; ry: 10px; fill: ${v('--card-fill', '#1c1c21')}; stroke-width: 1.8px; }
      .node-title { font-size: 12px; font-weight: 600; fill: ${v('--card-title', '#f3f4f6')}; }
      .node-sub { font-size: 10.5px; fill: ${v('--card-sub', '#9ca3af')}; font-family: ui-monospace, Consolas, monospace; }
      .node-tag { font-size: 9.5px; font-weight: 600; }
      .node-group.compact .node-title { font-size: 11px; }
      .node-group.compact .node-sub { font-size: 9.5px; }
      .node-group.compact .node-tag { font-size: 8.5px; }
      .link-line { fill: none; }
      .link-label { font-size: 10px; fill: ${v('--card-sub', '#9ca3af')}; text-anchor: middle; paint-order: stroke; stroke: ${v('--bg', '#121214')}; stroke-width: 4px; stroke-linejoin: round; }
      .room-zone-rect { rx: 16px; ry: 16px; fill: ${v('--panel', '#1a1a1e')}; fill-opacity: 0.28; stroke: ${v('--border', '#2e2e36')}; stroke-width: 1.5px; stroke-dasharray: 6 5; }
      .room-zone-label { font-size: 11px; font-weight: 700; fill: ${v('--muted', '#989aa6')}; letter-spacing: 0.5px; text-transform: uppercase; }
      .node-group.offline { opacity: 0.72; }
    `;
    const bgRect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    bgRect.setAttribute("x", minX);
    bgRect.setAttribute("y", minY);
    bgRect.setAttribute("width", w);
    bgRect.setAttribute("height", h);
    bgRect.setAttribute("fill", v("--bg", "#121214"));

    cloneSvg.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    cloneSvg.setAttribute("xmlns:xlink", "http://www.w3.org/1999/xlink");
    cloneSvg.setAttribute("viewBox", `${minX} ${minY} ${w} ${h}`);
    cloneSvg.setAttribute("width", w);
    cloneSvg.setAttribute("height", h);
    cloneSvg.querySelector("#viewport")?.removeAttribute("transform");
    cloneSvg.insertBefore(bgRect, cloneSvg.firstChild);
    cloneSvg.insertBefore(styleEl, cloneSvg.firstChild);
    return cloneSvg;
  }

  document.getElementById("btn-export").addEventListener("click", () => {
    const blob = new Blob([JSON.stringify(S.data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = "topology.json"; a.click();
    URL.revokeObjectURL(url);
  });
  document.getElementById("btn-import").addEventListener("click", () => document.getElementById("import-file").click());
  document.getElementById("btn-backup-import-json")?.addEventListener("click", () => document.getElementById("import-file").click());
  const bundleText = (key, english, params) => window.LanMapCore.serverText(key, english, params);
  function bundlesAllowed() {
    if (!isReadOnly()) return true;
    const why = bundleText("baselineAuthReq", "Admin PIN or API Key required");
    if (window.LanMapViewLock.isLocked()) window.LanMapViewLock.openPinModal(why);
    else flashBanner(`🔒 ${why}`, 3500);
    return false;
  }
  function showImportedMap(topo) {
    S.data = topo;
    S.selected = null;
    ensureCustomIcons();
  }
  function redrawImportedMap() {
    tellMapLoaded();
    window.LanMapMerge?.onDataLoaded?.();
    render(); renderInspector(); fitView();
    if (S.activeTab === "settings") renderCustomIconsGallery();
  }
  document.getElementById("btn-export-bundle")?.addEventListener("click", async () => {
    if (!bundlesAllowed()) return;
    try {
      const resp = await authFetch(`${apiBase()}/api/export-bundle`);
      if (!resp.ok) throw window.LanMapCore.errorFrom(await resp.json().catch(() => ({})), resp.status);
      const url = URL.createObjectURL(await resp.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = `lanmap-bundle-v${S.data?.meta?.version || 1}.zip`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
      flashBanner(`📦 ${bundleText("mapBundleExported", "Map bundle exported")}`, 4000);
    } catch (err) {
      flashBanner(`⚠ ${err.message}`, 4500);
    }
  });
  document.getElementById("btn-import-bundle")?.addEventListener("click", () => {
    if (bundlesAllowed()) document.getElementById("import-bundle-file")?.click();
  });
  document.getElementById("import-bundle-file")?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const label = bundleText("v26BundleImportBtn", "Import Bundle");
    const ask = bundleText("mapBundleAsk", "Load {file}? Its map, pictures and history replace the ones of this server. The current map is backed up first.", { file: file.name });
    if (!(await window.LanMapUI.confirm(ask, { title: label, confirmText: label, danger: true }))) return;
    try {
      const resp = await authFetch(`${apiBase()}/api/import-bundle`, {
        method: "POST",
        headers: { "Content-Type": "application/zip" },
        body: file
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      showImportedMap(res.topology);
      serverHas(res.topology);
      setDirty(false);
      saveData(false);
      redrawImportedMap();
      const skipped = res.skippedImages ? ` ${bundleText("mapBundleSkipped", "Files left out because they are no pictures: {n}.", { n: res.skippedImages })}` : "";
      flashBanner(`📥 ${bundleText("mapBundleImported", "Bundle loaded: {n} devices, {pics} pictures.", { n: res.topology.nodes.length, pics: res.restoredImages })}${skipped}`, 6500);
    } catch (err) {
      flashBanner(`⚠ ${err.message}`, 5500);
    }
  });
  document.getElementById("import-file").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    let topo = null;
    try { topo = JSON.parse(await file.text()); } catch (_) {}
    const entries = (x) => Array.isArray(x) && x.every((y) => y && typeof y === "object" && !Array.isArray(y));
    if (topo && typeof topo === "object" && topo.links === undefined) topo.links = [];
    if (!entries(topo?.nodes) || !entries(topo.links) || !topo.nodes.every((n) => n.id)) {
      flashBanner(`⚠ ${bundleText("bundleErrMap", "The map in this file is damaged or incomplete. Nothing was changed.")}`, 5500);
      return;
    }
    const ask = bundleText("mapFileAsk", "Show the map from {file} with {n} devices instead of the current one? The server keeps its map until you save.", { file: file.name, n: topo.nodes.length });
    if (!(await window.LanMapUI.confirm(ask, { title: file.name, danger: true }))) return;
    topo.nodes.forEach((n, i) => {
      if (![n.x, n.y].every(Number.isFinite)) Object.assign(n, { x: 80 + (i % 8) * 200, y: 80 + Math.floor(i / 8) * 120 });
    });
    if (!topo.meta || typeof topo.meta !== "object") topo.meta = {};
    // Saved over the current map: its place in the database, not that of the file.
    if (S.data?.meta?.pgVersion) topo.meta.pgVersion = S.data.meta.pgVersion; else delete topo.meta.pgVersion;
    if (networkOf(S.data)) topo.meta.workspaceId = networkOf(S.data); else delete topo.meta.workspaceId;
    pushUndoState(window.LanMapCore.t("undoImport", "Import map"));
    showImportedMap(topo);
    saveData();
    redrawImportedMap();
  });

  Object.assign(P, { buildExportSvgNode, bundlesAllowed });
})();
