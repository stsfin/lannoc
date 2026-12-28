/* Z9 Control Center — What the files of the map page share: the map, what is selected, open and filtered, the parts of the drawing, and looking devices up. */
(() => {
  "use strict";

  const P = window.LanMapPage;

  const STORAGE_KEY = "lanmap_topology_v1";
  const ZONES_KEY = "lanmap_zones_v1";
  const ISOLATE_ROOM_KEY = "lanmap_isolate_room_v1";
  const LEGEND_COLLAPSED_KEY = "lanmap_legend_collapsed_v1";
  const SHOW_ZB_INLINE_KEY = "lanmap_show_zigbee_inline_v1";

  // What the page shows and what is chosen on it. Every file of the map page works on this one object.
  const S = {
    // the map
    data: null,
    isDirty: false,
    edits: 0, // counts up with every change
    saving: false,
    serverState: null, // the map as the server last had it, known only while this page is open
    discoveredNewMacs: [],
    // on the screen
    activeTab: "map",
    view: { x: 40, y: 20, scale: 0.72 },
    selected: null, // { kind: 'node'|'link', id }
    connectMode: false,
    connectFromId: null,
    showZones: localStorage.getItem(ZONES_KEY) !== "false",
    legendCollapsed: localStorage.getItem(LEGEND_COLLAPSED_KEY) === "true",
    // which devices
    searchTerm: "",
    highlightIds: null, // set by the map search: only these devices match
    siteFilter: "all", roomFilter: "all", floorFilter: "all", catFilter: "all", statusFilter: "all",
    hideWifi: false,
    isolateRoom: localStorage.getItem(ISOLATE_ROOM_KEY) === "true",
    isolatedCustomIds: null,
    protocolSubMap: null, // null | "zigbee" | "matter"
    showZigbeeInline: localStorage.getItem(SHOW_ZB_INLINE_KEY) === "true",
    lastNewIconVal: "", // the icon chosen in the window that adds a device
  };

  // The text of a choice in a list, in the language of the page.
  function optionText(text) {
    const I = window.LanMapI18n;
    return I?.TRANSLATIONS?.[I.getLang()]?.selectOptionMap?.[text] || text;
  }
  function pushUndoState(reason) {
    window.LanMapUndo.push(reason);
  }
  function openPhotoLightbox(url, title, subtitle) {
    window.LanMapDevicePhoto.open(url, title, subtitle);
  }

  function clone(obj) { return JSON.parse(JSON.stringify(obj)); }

  const svg = document.getElementById("svg");
  const viewport = document.getElementById("viewport");
  const zonesLayer = document.getElementById("zones-layer");
  const linksLayer = document.getElementById("links-layer");
  const nodesLayer = document.getElementById("nodes-layer");
  const canvasWrap = document.getElementById("canvas-wrap");
  const inspTitle = document.getElementById("insp-title");
  const inspBody = document.getElementById("insp-body");
  const statusBanner = document.getElementById("status-banner");
  const newDevTray = document.getElementById("new-devices-tray");
  const siteSel = document.getElementById("filter-site");
  const roomSel = document.getElementById("filter-room");
  const floorSel = document.getElementById("filter-floor");

  // Filter value for devices that have no room set (the "No room" chip / dropdown entry).
  const NO_ROOM = "__no_room__";

  // Topologies whose floors share one blueprint coordinate space (e.g. the enterprise demo)
  // can name the floor to open on, so devices from different floors don't stack.
  if (S.data?.meta?.defaultFloor && (S.data.nodes || []).some(n => getNodeFloorKey(n) === S.data.meta.defaultFloor)) {
    S.floorFilter = String(S.data.meta.defaultFloor);
  }

  function rssiMeta(rssi) {
    if (typeof rssi !== "number" || isNaN(rssi)) return null;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (rssi >= -60) return { label: t("ui.rssiExcellent", "Excellent"), color: "#34d399", textColor: "var(--green, #34d399)" };
    if (rssi >= -72) return { label: t("ui.rssiGood", "Good"), color: "#fbbf24", textColor: "var(--amber, #fbbf24)" };
    return { label: t("ui.rssiWeak", "Weak"), color: "#f87171", textColor: "var(--red, #f87171)" };
  }

  function formatScanTime(iso) {
    if (!iso) return window.LanMapI18n?.t?.("ui.scanNever", "Never") || "Never";
    if (window.LanMapI18n?.formatDateTime) return window.LanMapI18n.formatDateTime(iso);
    const d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
  }

  function applyTransform() {
    viewport.setAttribute("transform", `translate(${S.view.x},${S.view.y}) scale(${S.view.scale})`);
  }

  function showBanner(msg) {
    if (!msg) { statusBanner.classList.remove("show"); return; }
    statusBanner.textContent = window.LanMapI18n?.translateMsg?.(msg) ?? msg;
    statusBanner.classList.add("show");
  }

  // id → node index: render() looked every link end up with a linear find (O(nodes × links) per frame)
  let _nodeIdx = null, _nodeIdxArr = null, _nodeIdxLen = -1;
  function getNode(id) {
    if (_nodeIdxArr !== S.data.nodes || _nodeIdxLen !== S.data.nodes.length) {
      _nodeIdx = new Map();
      for (const n of S.data.nodes) if (n && !_nodeIdx.has(n.id)) _nodeIdx.set(n.id, n);
      _nodeIdxArr = S.data.nodes; _nodeIdxLen = S.data.nodes.length;
    }
    const hit = _nodeIdx.get(id);
    if (hit && hit.id === id) return hit;
    const slow = S.data.nodes.find(n => n.id === id); // an id was edited in place: rebuild next time
    if (slow) _nodeIdxLen = -1;
    return slow;
  }
  function getLink(id) { return S.data.links.find(l => l.id === id); }
  function isWanNode(node) {
    return Boolean(node && (node.category === "wan" || node.category === "modem"));
  }
  function isZigbeeChildNode(node) {
    // Homey devices carry node.zigbee / node.matter instead of a protocol field and never showed up
    return Boolean(node && (node.dirigeraId || node.hueId || node.haEntityId || node.protocol === "zigbee" || node.protocol === "matter"
      || (node.homeyId && (node.zigbee || node.matter))));
  }
  function getNodeProtocolKind(node) {
    if (!node) return null;
    if (node.protocol === "matter" || (node.homeyId && node.matter && !node.zigbee)) return "matter";
    if (isZigbeeChildNode(node)) return "zigbee";
    return null;
  }
  function getNodeOnlineState(node) {
    if (!node) return undefined;
    if (window.LanMapReplay?.isActive?.()) {
      return window.LanMapReplay?.getNodeStateAtReplay(node);
    }
    if (isWanNode(node)) {
      if (typeof node.online === "boolean") return node.online;
      if (S.data?.meta?.router?.wanConnected === false) return false;
      return true;
    }
    return typeof node.online === "boolean" ? node.online : undefined;
  }

  // The "start the server" help only fits when the server could not be reached at all (fetch throws a
  // TypeError). A refused save (409 conflict, 403 permission, 400 bad MAC …) must show the server's reason.
  function reportRequestError(err, what) {
    showBanner("");
    if (err instanceof TypeError) { P.scanHelpModal.classList.add("open"); return; }
    const msg = window.LanMapI18n?.translateMsg?.(err?.message) || err?.message || String(err);
    flashBanner(`⚠ ${what}: ${msg}`, 7000);
  }

  function getNodeFloorKey(n) {
    if (!n) return "";
    return [String(n.building || "").trim(), String(n.floor || "").trim()].filter(Boolean).join(" · ");
  }

  let bannerTimer = null;
  function flashBanner(msg, ms = 5000) {
    if (bannerTimer) clearTimeout(bannerTimer);
    showBanner(msg);
    bannerTimer = setTimeout(() => { if (!S.connectMode) showBanner(""); }, ms);
  }

  Object.assign(P, {
    S, STORAGE_KEY, ZONES_KEY, optionText, pushUndoState, openPhotoLightbox, clone, svg, zonesLayer, linksLayer,
    nodesLayer, canvasWrap, inspTitle, inspBody, newDevTray, siteSel, roomSel, floorSel, ISOLATE_ROOM_KEY,
    LEGEND_COLLAPSED_KEY, NO_ROOM, SHOW_ZB_INLINE_KEY, rssiMeta, formatScanTime, applyTransform, showBanner, getNode,
    getLink, isWanNode, isZigbeeChildNode, getNodeProtocolKind, getNodeOnlineState, reportRequestError,
    getNodeFloorKey, flashBanner,
  });
})();
