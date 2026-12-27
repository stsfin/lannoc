/* Z9 Control Center — What the map page offers to all other features (LanMapApp), and its start. */
(() => {
  "use strict";

  const { esc } = window.LanMapCore;
  const {
    S, getAuthToken, setAuthToken, isReadOnly, authFetch, apiBase, optionText, pushUndoState, openPhotoLightbox,
    clone, svg, canvasWrap, rssiMeta, formatScanTime, applyTransform, getNode, getLink, isWanNode, isZigbeeChildNode,
    getNodeProtocolKind, getNodeOnlineState, getNodeFloorKey, flashBanner, CAT_STYLE, ensureCustomIcons, iconHtml,
    renderCustomIconsGallery, setDirty, forgetCopy, saveData, setIsolateRoom, setRoomFilter, setIsolatedCustomIds,
    refreshRoomFilter, isPhysicalPortLink, getSwitchPortStats, getServiceLinks, toggleConnectMode, getCardSize,
    render, fitView, pruneDiscoveredMacs, renderNewDevices, renderInspector, switchTab, replaceWithServerTopology,
    reloadTopologyFromServer, mergeServerSnapshot, pollTopologyVersion, checkServerState, scanHelpModal,
    asusHelpModal, isIpv6Enabled, renderNetworksSettings, closeAllToolbarMenus, addModal, openAddDeviceWithIp,
    buildExportSvgNode,
  } = window.LanMapPage;

  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeAllToolbarMenus();
      if (S.connectMode) toggleConnectMode(false);
      addModal.classList.remove("open");
      scanHelpModal.classList.remove("open");
      asusHelpModal.classList.remove("open");
      window.LanMapMerge?.closeMergeModal?.();
    }
  });

  window.LanMapApp = {
    getData: () => S.data,
    loadNewerMap: pollTopologyVersion,
    setData: (next) => {
      S.data = next || { meta: { version: 1 }, nodes: [], links: [], customIcons: {} };
      ensureCustomIcons();
      pruneDiscoveredMacs();
    },
    getView: () => S.view,
    setView: (next) => {
      if (!next || typeof next !== "object") return;
      if (typeof next.x === "number") S.view.x = next.x;
      if (typeof next.y === "number") S.view.y = next.y;
      if (typeof next.scale === "number") S.view.scale = next.scale;
    },
    highlight: (ids) => { S.highlightIds = ids && ids.length ? new Set(ids) : null; render(); },
    getSelected: () => S.selected,
    setSelected: (sel) => {
      S.selected = sel || null;
      if (S.selected) window.LanMapMultiSelect.clear(true);
    },
    getActiveTab: () => S.activeTab,
    getNode,
    categoryLabel: (k) => { const c = CAT_STYLE[k] || CAT_STYLE.unknown; return optionText(`${c.icon} ${c.label}`); },
    getLink,
    isWanNode,
    getNodeOnlineState,
    getSwitchPortStats,
    isPhysicalPortLink,
    getServiceLinks,
    getDiscoveredNewMacs: () => S.discoveredNewMacs,
    openAddDeviceWithIp,
    pushUndoState,
    getAuthToken,
    setAuthToken,
    isReadOnly,
    authFetch,
    openPhotoLightbox,
    applyAuthUi: (status) => {
      if (status?.readOnly) {
        if (S.connectMode) toggleConnectMode(false);
        window.LanMapMultiSelect.clear(true);
      }
    },
    apiBase,
    clone,
    escapeHtml: esc,
    formatScanTime,
    rssiMeta,
    iconHtml,
    render,
    renderInspector,
    renderNewDevices,
    renderCustomIconsGallery,
    saveData,
    setDirty,
    forgetCopy,
    applyTransform,
    fitView,
    flashBanner,
    switchTab,
    getSelectedNode: () => (S.selected?.kind === "node" ? (S.data?.nodes || []).find(n => n.id === S.selected.id) || null : null),
    inspectNode: (nid) => {
      if (!nid) return;
      S.selected = { kind: "node", id: nid };
      const target = getNode(nid);
      if (target && isZigbeeChildNode(target) && !S.showZigbeeInline && S.protocolSubMap !== getNodeProtocolKind(target)) {
        S.protocolSubMap = getNodeProtocolKind(target);
      }
      switchTab("map", { focusNodeId: nid });
      render();
      renderInspector();
    },
    mergeServerSnapshot,
    applyLiveTopology: (srvTopo) => replaceWithServerTopology(srvTopo),
    reloadTopology: () => reloadTopologyFromServer(),
    buildExportSvgNode,
    getRoomFilter: () => S.roomFilter,
    getFloorFilter: () => S.floorFilter,
    getNodeFloorKey,
    setFloorFilter: (fl) => {
      S.floorFilter = fl && fl !== "all" ? String(fl) : "all";
      refreshRoomFilter(); // syncs the floor <select> + floor tab pills (and resets unknown floors)
      render();
    },
    getSiteFilter: () => S.siteFilter,
    isIpv6Enabled,
    renderNetworksSettings,
    getProtocolSubMap: () => S.protocolSubMap,
    setProtocolSubMap: (kind) => {
      S.protocolSubMap = kind === "zigbee" || kind === "matter" ? kind : null;
      S.selected = null;
      render();
      renderInspector();
      fitView();
    },
    getProtocolCounts: () => ({
      zigbee: S.data.nodes.filter(n => getNodeProtocolKind(n) === "zigbee").length,
      matter: S.data.nodes.filter(n => getNodeProtocolKind(n) === "matter").length
    }),
    isZigbeeChildNode,
    getNodeProtocolKind,
    setRoomFilter,
    getIsolateRoom: () => S.isolateRoom,
    setIsolateRoom,
    setIsolatedCustomIds,
    getCanvasWrap: () => canvasWrap,
    getSvg: () => svg,
    getCardSize
  };

  window.LanMapViewLock.init();
  window.dispatchEvent(new CustomEvent("lanmap:ready")); // the live figures, the history and the counters load now
  window.LanMapDirigera?.init?.(window.LanMapApp);
  window.LanMapHue?.init?.(window.LanMapApp);
  window.LanMapHA?.init?.(window.LanMapApp);
  window.LanMapRack?.init?.(window.LanMapApp);
  window.LanMapMerge?.init?.(window.LanMapApp);
  window.LanMapFlyby?.init?.(window.LanMapApp);
  window.LanMapReplay?.init?.(window.LanMapApp);
  window.LanMapOnboarding?.init?.(window.LanMapApp);

  render();
  renderInspector();
  fitView();
  checkServerState().then(() => {
    setTimeout(() => window.LanMapMerge?.checkAndPrompt?.(), 600);
  });
})();
