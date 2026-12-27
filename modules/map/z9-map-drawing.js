/* Z9 Control Center — Draws the map: what is to be seen now, then zones, connections, devices and the open tab. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const {
    S, linksLayer, nodesLayer, getNode, isZigbeeChildNode, getNodeProtocolKind, getNodeFloorKey,
    getIsolatedVisibleIds, refreshRoomFilter, matchesFilter, updateStats, renderZones, drawProtocolBoxes, drawNodes,
    drawLinks,
  } = P;

  const CARD_W = 158;
  const CARD_H = 56;

  function getCardSize() {
    return window.LanMapLook.isCompact() ? { w: 138, h: 34 } : { w: CARD_W, h: CARD_H };
  }

  function render() {
    refreshRoomFilter();
    linksLayer.innerHTML = "";
    nodesLayer.innerHTML = "";
    window.LanMapFloorplan.draw();

    const { w: cw, h: ch } = getCardSize();
    const compact = window.LanMapLook.isCompact();
    const focusSets = window.LanMapPathFocus.sets(S.data);
    const multiIds = window.LanMapMultiSelect.ids();
    const isolatedIds = getIsolatedVisibleIds();
    const matchingIds = new Set(S.data.nodes.filter(matchesFilter).map(n => n.id));
    const filtering = !isolatedIds && (S.highlightIds !== null || S.searchTerm !== "" || S.roomFilter !== "all" || S.catFilter !== "all" || S.statusFilter !== "all");

    const zigbeeNodes = S.data.nodes.filter(n => getNodeProtocolKind(n) === "zigbee");
    const matterNodes = S.data.nodes.filter(n => getNodeProtocolKind(n) === "matter");
    const subMapHubIds = new Set();
    if (S.protocolSubMap) {
      for (const l of S.data.links) {
        const a = getNode(l.from);
        const b = getNode(l.to);
        if (a && b) {
          if (getNodeProtocolKind(a) === S.protocolSubMap) subMapHubIds.add(b.id);
          if (getNodeProtocolKind(b) === S.protocolSubMap) subMapHubIds.add(a.id);
        }
      }
      if (!subMapHubIds.size) {
        const fallbackHub = S.data.nodes.find(n => n.category === "smarthome") || S.data.nodes.find(n => n.category === "router");
        if (fallbackHub) subMapHubIds.add(fallbackHub.id);
      }
    }
    // Site and floor are scopes (show only that site/floor), unlike search/room/category which dim.
    const inSiteFloorScope = (n) =>
      (S.siteFilter === "all" || String(n.site || "").trim() === S.siteFilter) &&
      (S.floorFilter === "all" || getNodeFloorKey(n) === S.floorFilter);
    const isVisibleInSubMap = (n) => {
      if (!inSiteFloorScope(n)) return false;
      if (!S.protocolSubMap) return S.showZigbeeInline || !isZigbeeChildNode(n);
      return getNodeProtocolKind(n) === S.protocolSubMap || subMapHubIds.has(n.id);
    };
    const INFRA_CATS = new Set(["wan", "modem", "router", "ap", "switch", "unmanaged_switch", "poe_injector", "patch_panel", "smarthome"]);
    let linksByNode = null; // built once per render instead of filtering every link per node (O(L²))
    const isWifiOrUnconfirmedNode = (n) => {
      if (!n || INFRA_CATS.has(n.category)) return false;
      if (n.confirmed === false || Boolean(n.wifi)) return true;
      if (!linksByNode) {
        linksByNode = new Map();
        for (const l of S.data.links) {
          for (const end of [l.from, l.to]) {
            if (!linksByNode.has(end)) linksByNode.set(end, []);
            linksByNode.get(end).push(l);
          }
        }
      }
      const nLinks = linksByNode.get(n.id) || [];
      if (!nLinks.length) return false;
      return nLinks.every(l => l.type === "wifi" || (!l.confirmed && l.type === "inferred"));
    };

    const subBar = document.getElementById("protocol-submap-bar");
    const subTitle = document.getElementById("protocol-submap-title");
    if (subBar) subBar.classList.toggle("hidden", !S.protocolSubMap);
    window.LanMapBookmarks.draw();
    if (subTitle && S.protocolSubMap) {
      const cnt = S.protocolSubMap === "matter" ? matterNodes.length : zigbeeNodes.length;
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      subTitle.textContent = S.protocolSubMap === "matter"
        ? `${t("ui.matterSubMapTitle", "🌐 Matter Devices Sub-Map")} (${cnt})`
        : `${t("ui.zigbeeSubMapTitle", "📡 Zigbee Devices Sub-Map")} (${cnt})`;
    }

    renderZones(matchingIds, filtering, isolatedIds, n => inSiteFloorScope(n) && (S.protocolSubMap ? getNodeProtocolKind(n) === S.protocolSubMap : isVisibleInSubMap(n)) && !(S.hideWifi && isWifiOrUnconfirmedNode(n)));

    const seen = { cw, ch, compact, focusSets, multiIds, isolatedIds, matchingIds, filtering, zigbeeNodes, matterNodes, isVisibleInSubMap, isWifiOrUnconfirmedNode };
    drawLinks(seen);
    drawNodes(seen);
    window.LanMapNotes?.render();
    drawProtocolBoxes(seen);

    updateStats();
    if (S.activeTab === "table") P.renderTable();
    else if (S.activeTab === "ipam") window.LanMapIpam.render();
    else if (S.activeTab === "zigbee") P.renderZigbeeTab();
    window.LanMapMinimap.draw();
  }

  Object.assign(P, { getCardSize, render });
})();
