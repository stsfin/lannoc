/* LAN Map — Advanced Visualization, Routing, Lenses, Minimap, Patch Panel, Wallboard & PNG Export
 * Exposes window.LanMapViz (Contract C) and wires Contract E DOM controls.
 */
(() => {
  const PREF_KEYS = {
    compact: "lanmap_viz_compact_v1",
    lens: "lanmap_viz_lens_v1",
    route: "lanmap_viz_route_v1",
    minimap: "lanmap_viz_minimap_v1",
    animFlow: "lanmap_viz_anim_flow_v1",
    apRings: "lanmap_viz_ap_rings_v1",
    wbMapCycle: "lanmap_viz_wb_mapcycle_v1",
    wbMapCycleSec: "lanmap_viz_wb_mapcycle_sec_v1",
    wbRotation: "lanmap_viz_wb_rotation_v1"
  };

  const DEFAULT_WB_ROTATION = [
    { id: "lan", enabled: true },
    { id: "iso3d", enabled: true },
    { id: "zigbee", enabled: true },
    { id: "matter", enabled: true },
    { id: "stats", enabled: false },
    { id: "rack", enabled: false },
    { id: "ipam", enabled: false },
    { id: "table", enabled: false },
    { id: "zigbee-tab", enabled: false },
    { id: "flyby", enabled: false }
  ];

  const VALID_LENS = new Set(["normal", "wifi", "speed", "vlan", "battery"]);
  const VLAN_COLORS = ["#38bdf8", "#34d399", "#fbbf24", "#a78bfa", "#f472b6", "#fb923c", "#2dd4bf", "#f87171"];
  function getVlanColor(rawVlan) {
    const s = String(rawVlan ?? "").trim();
    if (!s) return null;
    const num = parseInt(s, 10);
    if (Number.isFinite(num)) return VLAN_COLORS[Math.abs(num) % VLAN_COLORS.length];
    let hash = 0;
    for (let i = 0; i < s.length; i++) hash = (hash * 31 + s.charCodeAt(i)) | 0;
    return VLAN_COLORS[Math.abs(hash) % VLAN_COLORS.length];
  }
  const VALID_ROUTE = new Set(["bezier", "ortho", "straight"]);
  const SVG_NS = "http://www.w3.org/2000/svg";
  const MINIMAP_W = 210;
  const MINIMAP_H = 140;
  const MINIMAP_PAD = 8;

  const SPEED_COLORS = {
    "10gbe": "#fbbf24",
    optical: "#facc15",
    "2.5gbe": "#f97316",
    wan: "#38bdf8",
    backhaul: "#2dd4bf",
    wifi: "#4ade80",
    zigbee: "#c084fc",
    poe: "#fb923c",
    ethernet: "#38bdf8",
    virtual: "#a78bfa",
    inferred: "#64748b"
  };

  let app = null;
  let listenersBound = false;
  let frameFocusCache = null;
  let frameFocusPendingClear = false;
  let minimapTransform = null; // { scale, offsetX, offsetY, worldMinX, worldMinY, worldW, worldH }

  const state = {
    compact: false,
    lens: "normal",
    route: "bezier",
    animFlow: false,
    minimap: true,
    apRings: false,
    wallboard: false,
    wbMapCycle: false,
    wbMapCycleSec: 20,
    wbRotation: DEFAULT_WB_ROTATION.map(x => ({ ...x })),
    wanMbps: 0,
    focus: null, // { mode: "trace"|"blast", nodeId: string }
    selectedPort: null, // { nodeId: string, port: number }
    highlightedLinkId: null,
    highlightedNodeId: null
  };

  function readPrefs() {
    try {
      const c = localStorage.getItem(PREF_KEYS.compact);
      if (c === "true" || c === "false") state.compact = c === "true";

      const l = localStorage.getItem(PREF_KEYS.lens);
      if (l && VALID_LENS.has(l)) state.lens = l;

      const r = localStorage.getItem(PREF_KEYS.route);
      if (r && VALID_ROUTE.has(r)) state.route = r;

      const m = localStorage.getItem(PREF_KEYS.minimap);
      if (m === "true" || m === "false") state.minimap = m === "true";

      const f = localStorage.getItem(PREF_KEYS.animFlow);
      if (f === "true" || f === "false") state.animFlow = f === "true";

      const apR = localStorage.getItem(PREF_KEYS.apRings);
      if (apR === "true" || apR === "false") state.apRings = apR === "true";

      const wbm = localStorage.getItem(PREF_KEYS.wbMapCycle);
      if (wbm === "true" || wbm === "false") state.wbMapCycle = wbm === "true";

      const wbms = parseInt(localStorage.getItem(PREF_KEYS.wbMapCycleSec) || "20", 10);
      if (Number.isFinite(wbms) && wbms >= 5) state.wbMapCycleSec = Math.min(300, wbms);

      const rawRot = localStorage.getItem(PREF_KEYS.wbRotation);
      if (rawRot) {
        const parsed = JSON.parse(rawRot);
        if (Array.isArray(parsed) && parsed.length) {
          const validIds = new Set(DEFAULT_WB_ROTATION.map(x => x.id));
          const seen = new Set();
          const normalized = [];
          for (const item of parsed) {
            if (item && validIds.has(item.id) && !seen.has(item.id)) {
              seen.add(item.id);
              normalized.push({ id: item.id, enabled: Boolean(item.enabled) });
            }
          }
          for (const def of DEFAULT_WB_ROTATION) {
            if (!seen.has(def.id)) normalized.push({ ...def });
          }
          state.wbRotation = normalized;
        }
      }
    } catch {
      // Ignore storage errors in restricted contexts
    }
  }

  function savePref(key, val) {
    try {
      localStorage.setItem(key, String(val));
    } catch {
      // Ignore storage errors
    }
  }

  function getCardDims() {
    const raw = app?.getCardSize?.();
    if (raw && typeof raw === "object") {
      const w = Number(raw.width ?? raw.w);
      const h = Number(raw.height ?? raw.h);
      if (w > 0 && h > 0) return { w, h };
    }
    return state.compact ? { w: 138, h: 34 } : { w: 158, h: 56 };
  }

  function escapeStr(s) {
    if (app && typeof app.escapeHtml === "function") return app.escapeHtml(s);
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function nodeOnline(n) {
    if (!n) return undefined;
    if (app && typeof app.getNodeOnlineState === "function") return app.getNodeOnlineState(n);
    return n.online;
  }

  function syncToolbarUi() {
    const lensEl = document.getElementById("viz-lens");
    if (lensEl) lensEl.value = state.lens;

    const routeEl = document.getElementById("viz-route");
    if (routeEl) routeEl.value = state.route;

    const compactBtn = document.getElementById("btn-compact");
    if (compactBtn) compactBtn.classList.toggle("active", state.compact);

    const flowBtn = document.getElementById("btn-anim-flow");
    if (flowBtn) flowBtn.classList.toggle("active", state.animFlow);

    const mmBtn = document.getElementById("btn-minimap");
    if (mmBtn) mmBtn.classList.toggle("active", state.minimap);

    const mmBox = document.getElementById("minimap-box");
    if (mmBox) mmBox.classList.toggle("hidden", !state.minimap);

    const wbBtn = document.getElementById("btn-wallboard");
    if (wbBtn) wbBtn.classList.toggle("active", state.wallboard);

    const apBtn = document.getElementById("btn-ap-rings");
    if (apBtn) apBtn.classList.toggle("active", state.apRings);

    const wbmChk = document.getElementById("set-wb-mapcycle");
    if (wbmChk) wbmChk.checked = Boolean(state.wbMapCycle);
    const wbmSec = document.getElementById("set-wb-mapcycle-sec");
    if (wbmSec) wbmSec.value = String(state.wbMapCycleSec || 20);
    renderWbRotationList();
  }

  function invalidateFocusCache() {
    frameFocusCache = null;
  }

  function scheduleFocusCacheClear() {
    if (frameFocusPendingClear) return;
    frameFocusPendingClear = true;
    Promise.resolve().then(() => {
      frameFocusCache = null;
      frameFocusPendingClear = false;
    });
  }

  function buildAdjacency(nodes, links) {
    const nodeIds = new Set(nodes.map(n => n.id));
    const adj = new Map();
    for (const n of nodes) adj.set(n.id, []);

    const rank = (l) => {
      let score = l.confirmed ? 0 : 10;
      if (l.type === "wifi") score += 4;
      else if (l.type === "inferred") score += 8;
      return score;
    };

    const sortedLinks = [...links].sort((a, b) => rank(a) - rank(b));
    for (const l of sortedLinks) {
      if (!nodeIds.has(l.from) || !nodeIds.has(l.to)) continue;
      adj.get(l.from).push({ to: l.to, link: l });
      if (l.from !== l.to) {
        adj.get(l.to).push({ to: l.from, link: l });
      }
    }
    return adj;
  }

  function findWanAndGateway(nodes) {
    const wanNode = nodes.find(n => n.id === "wan") || nodes.find(n => n.category === "wan") || null;
    const gwNode =
      nodes.find(n => n.id === "gw-1") ||
      nodes.find(n => n.category === "router") ||
      nodes.find(n => n.category === "modem") ||
      null;
    return { wanNode, gwNode };
  }

  function bfsDistances(startId, adj) {
    const dist = new Map();
    if (!startId || !adj.has(startId)) return dist;
    dist.set(startId, 0);
    const q = [startId];
    let head = 0;
    while (head < q.length) {
      const u = q[head++];
      const d = dist.get(u) + 1;
      for (const edge of adj.get(u) || []) {
        if (!dist.has(edge.to)) {
          dist.set(edge.to, d);
          q.push(edge.to);
        }
      }
    }
    return dist;
  }

  function computeFocusSetsInternal(data) {
    if (!state.focus || !data || !Array.isArray(data.nodes) || !Array.isArray(data.links)) {
      return null;
    }
    const { mode, nodeId } = state.focus;
    const rootNode = data.nodes.find(n => n.id === nodeId);
    if (!rootNode) {
      state.focus = null;
      updateFocusBanner(null);
      return null;
    }

    const adj = buildAdjacency(data.nodes, data.links);
    const { wanNode, gwNode } = findWanAndGateway(data.nodes);

    if (mode === "trace") {
      const parent = new Map(); // nodeId -> { prev, link } | null
      parent.set(nodeId, null);
      const q = [nodeId];
      let head = 0;
      while (head < q.length) {
        const u = q[head++];
        for (const edge of adj.get(u) || []) {
          if (!parent.has(edge.to)) {
            parent.set(edge.to, { prev: u, link: edge.link });
            q.push(edge.to);
          }
        }
      }

      let targetId = null;
      if (wanNode && parent.has(wanNode.id)) targetId = wanNode.id;
      else if (gwNode && parent.has(gwNode.id)) targetId = gwNode.id;

      const nodeIds = new Set([nodeId]);
      const linkIds = new Set();
      if (targetId) {
        let cur = targetId;
        while (cur && cur !== nodeId) {
          nodeIds.add(cur);
          const step = parent.get(cur);
          if (!step) break;
          linkIds.add(step.link.id);
          cur = step.prev;
        }
      }

      return { nodeIds, linkIds, mode: "trace", rootId: nodeId };
    }

    if (mode === "blast") {
      // Orient links away from WAN/gateway root so upstream infrastructure isn't pulled in,
      // while allowing upstream nodes (wan/modem) to cascade downstream into gw-1 and the LAN.
      let dist = new Map();
      if (wanNode) {
        dist = bfsDistances(wanNode.id, adj);
        if (gwNode && !dist.has(gwNode.id)) {
          const gwDist = bfsDistances(gwNode.id, adj);
          for (const [k, v] of gwDist.entries()) dist.set(k, v);
        }
      } else if (gwNode) {
        dist = bfsDistances(gwNode.id, adj);
      }

      const nodeIds = new Set([nodeId]);
      const linkIds = new Set();
      const q = [nodeId];
      let head = 0;
      while (head < q.length) {
        const u = q[head++];
        for (const edge of adj.get(u) || []) {
          const v = edge.to;
          let downstream = false;
          if (dist.has(u) && dist.has(v)) {
            downstream = dist.get(v) > dist.get(u);
          } else if (!dist.has(u)) {
            downstream = edge.link.from === u;
          }
          if (!downstream) continue;
          linkIds.add(edge.link.id);
          if (!nodeIds.has(v)) {
            nodeIds.add(v);
            q.push(v);
          }
        }
      }

      return { nodeIds, linkIds, mode: "blast", rootId: nodeId };
    }

    return null;
  }

  function getFocusSets(data) {
    if (!state.focus) return null;
    const d = data || app?.getData?.();
    if (!d) return null;
    if (
      frameFocusCache &&
      frameFocusCache.data === d &&
      frameFocusCache.mode === state.focus.mode &&
      frameFocusCache.nodeId === state.focus.nodeId
    ) {
      return frameFocusCache.result;
    }
    const result = computeFocusSetsInternal(d);
    frameFocusCache = {
      data: d,
      mode: state.focus?.mode,
      nodeId: state.focus?.nodeId,
      result
    };
    scheduleFocusCacheClear();
    return result;
  }

  function _splitVlanValues(raw) {
    if (raw == null) return [];
    const s = String(raw).trim();
    if (!s) return [];
    return s.split(/[,;/\s]+/).map(x => x.trim()).filter(Boolean).map(v => (/^\d+$/.test(v) ? `VLAN ${v}` : v));
  }

  function _collectNodeServices(node) {
    const portWord = window.LanMapI18n?.t?.("ui.portWord", "Port") || "Port";
    const out = [];
    const named = new Set(); // ports already in the list by name
    if (Array.isArray(node?.services)) {
      for (const s of node.services) {
        if (typeof s === "string" && s.trim()) out.push(s.trim());
        else if (s && typeof s === "object") {
          const name = String(s.name || s.label || s.service || s.proto || "").trim();
          const port = s.port != null ? String(s.port).trim() : "";
          if (port) named.add(port);
          if (name && port) out.push(`${name} (${port})`);
          else if (name) out.push(name);
          else if (port) out.push(`${portWord} ${port}`);
        }
      }
    }
    for (const p of Array.isArray(node?.ports) ? node.ports : []) {
      const port = String(p ?? "").trim();
      if (/^\d+$/.test(port) && !named.has(port)) { named.add(port); out.push(`${portWord} ${port}`); }
    }
    return out;
  }

  function _defaultResolveCustomer(node) {
    if (!node) return "";
    const C = window.LanMapCustomers;
    if (C) {
      if (node.customerId) return String(C.nameFor?.(node.customerId) || node.customer || "").trim();
      const byIp = C.forIps?.(node.ips);
      if (byIp) return String(byIp).trim();
    }
    return String(node.customer || "").trim();
  }

  function computeBlastImpact(data, sets, opts) {
    const empty = { affectedCount: 0, linkCount: 0, serviceCount: 0, vlans: [], services: [], customers: [], downstreamIds: [] };
    if (!data || !sets || sets.mode !== "blast") return empty;
    const nodes = Array.isArray(data.nodes) ? data.nodes : [];
    const links = Array.isArray(data.links) ? data.links : [];
    const nodeById = new Map(nodes.map(n => [n.id, n]));
    const resolveCustomer = typeof opts?.resolveCustomer === "function" ? opts.resolveCustomer : _defaultResolveCustomer;

    const vlanSet = new Set();
    const svcSet = new Map(); // name -> on how many devices
    const custSet = new Set();
    const downstreamIds = [];

    for (const n of nodes) {
      if (!sets.nodeIds.has(n.id)) continue;
      if (n.id !== sets.rootId) downstreamIds.push(n.id);
      for (const v of _splitVlanValues(n.vlan)) vlanSet.add(v);
      if (n.portVlans && typeof n.portVlans === "object") {
        // Only include port VLANs on downstream nodes or links participating in the blast
        if (n.id !== sets.rootId) {
          for (const pv of Object.values(n.portVlans)) {
            for (const v of _splitVlanValues(pv?.vlan)) vlanSet.add(v);
          }
        }
      }
      for (const s of _collectNodeServices(n)) svcSet.set(s, (svcSet.get(s) || 0) + 1);
      const cust = String(resolveCustomer(n) || "").trim();
      if (cust) custSet.add(cust);
    }

    for (const l of links) {
      if (!sets.linkIds.has(l.id)) continue;
      for (const v of _splitVlanValues(l.vlan)) vlanSet.add(v);
      const a = nodeById.get(l.from);
      const b = nodeById.get(l.to);
      if (l.srcPort && a?.portVlans?.[String(l.srcPort)]?.vlan) {
        for (const v of _splitVlanValues(a.portVlans[String(l.srcPort)].vlan)) vlanSet.add(v);
      }
      if (l.dstPort && b?.portVlans?.[String(l.dstPort)]?.vlan) {
        for (const v of _splitVlanValues(b.portVlans[String(l.dstPort)].vlan)) vlanSet.add(v);
      }
    }

    const sortAlpha = (a, b) => a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" });
    return {
      affectedCount: downstreamIds.length,
      linkCount: sets.linkIds.size,
      vlans: [...vlanSet].sort(sortAlpha),
      services: [...svcSet.keys()].sort(sortAlpha).map(s => (svcSet.get(s) > 1 ? `${s} ×${svcSet.get(s)}` : s)),
      serviceCount: [...svcSet.values()].reduce((a, b) => a + b, 0),
      customers: [...custSet].sort(sortAlpha),
      downstreamIds,
    };
  }

  function _renderImpactGroupHtml(label, items, chipClass, total) {
    if (!items || !items.length) return "";
    const maxShow = 6;
    const shown = items.slice(0, maxShow);
    const extra = items.length - shown.length;
    const chips = shown.map(v => `<span class="focus-impact-chip ${chipClass || ""}">${escapeStr(v)}</span>`).join("")
      + (extra > 0 ? `<span class="focus-impact-chip ${chipClass || ""}" title="${escapeStr(items.slice(maxShow).join(", "))}">+${extra}</span>` : "");
    return `<span class="focus-impact-group"><span class="focus-impact-label">${escapeStr(label)} (${total || items.length}):</span>${chips}</span>`;
  }

  function updateFocusBanner(sets) {
    const banner = document.getElementById("focus-banner");
    const textEl = document.getElementById("focus-banner-text");
    const detailsEl = document.getElementById("focus-banner-details");
    if (!banner || !textEl) return;

    if (!sets) {
      banner.classList.add("hidden");
      banner.classList.remove("has-details");
      textEl.textContent = "";
      if (detailsEl) { detailsEl.innerHTML = ""; detailsEl.classList.add("hidden"); }
      return;
    }

    const data = app?.getData?.();
    const rootNode = data?.nodes?.find(n => n.id === sets.rootId);
    const label = rootNode?.label || sets.rootId;

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (sets.mode === "trace") {
      const { wanNode, gwNode } = findWanAndGateway(data?.nodes || []);
      const reachedWan =
        (wanNode && sets.nodeIds.has(wanNode.id)) ||
        (gwNode && sets.nodeIds.has(gwNode.id));
      textEl.textContent = reachedWan
        ? t("ui.traceWanBanner", "🧭 Trace to WAN: {label} ({nodes} nodes · {hops} hops)")
            .replace("{label}", label)
            .replace("{nodes}", String(sets.nodeIds.size))
            .replace("{hops}", String(sets.linkIds.size))
        : t("ui.traceWanNoPath", "🧭 Trace to WAN: {label} (no path to WAN/router)").replace("{label}", label);
      banner.classList.remove("has-details");
      if (detailsEl) { detailsEl.innerHTML = ""; detailsEl.classList.add("hidden"); }
    } else {
      if (window.LanMapCustomers && !window.LanMapCustomers.loaded?.()) {
        window.LanMapCustomers.list?.().then(() => {
          if (state.focus?.mode === "blast") updateFocusBanner(getFocusSets());
        }).catch(() => {});
      }
      const impact = computeBlastImpact(data, sets);
      const svcPart = impact.serviceCount > 0 ? ` · ${impact.serviceCount} ${t("ui.v27BlastServicesAffected", "service(s) affected")}` : "";
      textEl.textContent = t("ui.blastRadiusBanner", "💥 Blast Radius: {label} → {affected} downstream device(s) ({links} links)")
        .replace("{label}", label)
        .replace("{affected}", String(impact.affectedCount))
        .replace("{links}", String(impact.linkCount)) + svcPart;
      if (detailsEl) {
        const groups = [
          _renderImpactGroupHtml(t("ui.blastImpactVlans", "Affected VLANs"), impact.vlans, "vlan"),
          _renderImpactGroupHtml(t("ui.blastImpactServices", "Affected services"), impact.services, "", impact.serviceCount),
          _renderImpactGroupHtml(t("ui.blastImpactCustomers", "Affected customers"), impact.customers, "customer"),
        ].filter(Boolean);
        if (groups.length) {
          detailsEl.innerHTML = groups.join("");
          detailsEl.classList.remove("hidden");
          banner.classList.add("has-details");
        } else {
          detailsEl.innerHTML = "";
          detailsEl.classList.add("hidden");
          banner.classList.remove("has-details");
        }
      }
    }
    banner.classList.remove("hidden");
  }

  let _ctxMenuEl = null;
  function closeNodeContextMenu() {
    if (_ctxMenuEl) {
      _ctxMenuEl.remove();
      _ctxMenuEl = null;
    }
  }
  document.addEventListener("mousedown", (e) => {
    if (_ctxMenuEl && !_ctxMenuEl.contains(e.target)) closeNodeContextMenu();
  }, true); // devices and the map keep the event to themselves
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && _ctxMenuEl) closeNodeContextMenu();
  });
  window.addEventListener("resize", closeNodeContextMenu);

  function openNodeContextMenu(clientX, clientY, node) {
    closeNodeContextMenu();
    if (!node || !node.id) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const isBlastHere = state.focus?.mode === "blast" && state.focus.nodeId === node.id;
    const isTraceHere = state.focus?.mode === "trace" && state.focus.nodeId === node.id;
    const menu = document.createElement("div");
    menu.id = "map-node-ctx-menu";
    menu.className = "map-node-ctx-menu";
    menu.setAttribute("role", "menu");
    menu.innerHTML = `
      <div class="map-node-ctx-header">${escapeStr(node.label || node.id)}</div>
      <button type="button" class="map-node-ctx-item danger" data-ctx-action="blast" role="menuitem">
        <span>💥</span><span>${escapeStr(isBlastHere ? t("ui.blastCtxClearOutage", "Clear outage simulation") : t("ui.blastCtxSimulateOutage", "Simulate outage"))}</span>
      </button>
      <button type="button" class="map-node-ctx-item" data-ctx-action="trace" role="menuitem">
        <span>🧭</span><span>${escapeStr(isTraceHere ? t("ui.blastCtxClearTrace", "Clear trace to WAN") : t("ui.traceToWanBtn", "🧭 Trace to WAN").replace(/^🧭\s*/u, ""))}</span>
      </button>
      <button type="button" class="map-node-ctx-item" data-ctx-action="inspect" role="menuitem">
        <span>ⓘ</span><span>${escapeStr(t("ui.blastCtxInspectDevice", "Open device details"))}</span>
      </button>
    `;
    document.body.appendChild(menu);
    _ctxMenuEl = menu;

    const rect = menu.getBoundingClientRect();
    const maxX = Math.max(8, window.innerWidth - rect.width - 8);
    const maxY = Math.max(8, window.innerHeight - rect.height - 8);
    menu.style.left = `${Math.min(Math.max(8, clientX), maxX)}px`;
    menu.style.top = `${Math.min(Math.max(8, clientY), maxY)}px`;

    menu.addEventListener("click", (ev) => {
      const btn = ev.target.closest?.("[data-ctx-action]");
      if (!btn) return;
      const action = btn.dataset.ctxAction;
      closeNodeContextMenu();
      app?.setSelected?.({ kind: "node", id: node.id });
      if (action === "blast") {
        setFocus(isBlastHere ? null : "blast", node.id);
      } else if (action === "trace") {
        setFocus(isTraceHere ? null : "trace", node.id);
      } else {
        app?.render?.();
      }
      app?.renderInspector?.();
    });
  }

  function setFocus(mode, nodeId) {
    invalidateFocusCache();
    if (!mode || !nodeId) {
      state.focus = null;
      updateFocusBanner(null);
    } else {
      state.focus = { mode: mode === "blast" ? "blast" : "trace", nodeId };
      const sets = getFocusSets(app?.getData?.());
      updateFocusBanner(sets);
    }
    app?.render?.();
    renderMinimap();
  }

  function isCompact() {
    return Boolean(state.compact);
  }

  function getState() {
    return {
      compact: state.compact,
      lens: state.lens,
      route: state.route,
      animFlow: state.animFlow,
      minimap: state.minimap,
      wallboard: state.wallboard,
      wanMbps: state.wanMbps,
      focus: state.focus ? { mode: state.focus.mode, nodeId: state.focus.nodeId } : null
    };
  }

  function computeLinkPath(ax, ay, bx, by) {
    const x1 = Number(ax) || 0;
    const y1 = Number(ay) || 0;
    const x2 = Number(bx) || 0;
    const y2 = Number(by) || 0;
    const my = Math.round(((y1 + y2) / 2) * 100) / 100;

    if (state.route === "ortho") {
      return `M ${x1} ${y1} L ${x1} ${my} L ${x2} ${my} L ${x2} ${y2}`;
    }
    if (state.route === "straight") {
      return `M ${x1} ${y1} L ${x2} ${y2}`;
    }
    return `M ${x1} ${y1} C ${x1} ${my}, ${x2} ${my}, ${x2} ${y2}`;
  }

  function setLiveThroughput(wanMbps) {
    const mbps = Math.max(0, Number(wanMbps) || 0);
    state.wanMbps = mbps;
    const durSec =
      mbps <= 0.1
        ? 2.4
        : Math.max(0.35, Math.min(2.4, 2.2 / (1 + Math.log10(1 + mbps) * 1.6)));
    document.documentElement.style.setProperty("--flow-speed", `${durSec.toFixed(2)}s`);
    if (state.wallboard) updateWallboardSummary();
  }

  function getLinkWifiRssi(link, a, b) {
    if (b?.wifi && typeof b.wifi.rssi === "number") return b.wifi.rssi;
    if (a?.wifi && typeof a.wifi.rssi === "number") return a.wifi.rssi;
    return null;
  }

  function getNodeSpeedMeta(node, links) {
    let bestRank = 0;
    let bestColor = null;
    for (const l of links) {
      if (l.from !== node.id && l.to !== node.id) continue;
      if (l.type === "10gbe" || l.type === "optical") {
        return { rank: 4, color: "#fbbf24" };
      }
      if (l.type === "2.5gbe" || l.type === "wan") {
        if (bestRank < 3) {
          bestRank = 3;
          bestColor = l.type === "wan" ? "#38bdf8" : "#f97316";
        }
      } else if (l.type === "backhaul") {
        if (bestRank < 2) {
          bestRank = 2;
          bestColor = "#2dd4bf";
        }
      } else if (l.type === "wifi" && l.confirmed) {
        if (bestRank < 1) {
          bestRank = 1;
          bestColor = "#4ade80";
        }
      }
    }
    return { rank: bestRank, color: bestColor };
  }

  function styleLinkElement(pathEl, link, a, b, isSel, baseStyle) {
    let dimmed = false;
    let forceLabel = false;
    const baseW = Number(baseStyle?.width) || 2;
    const data = app?.getData?.();
    const sel = app?.getSelected?.();
    const isPortHighlight =
      Boolean(state.highlightedLinkId) &&
      state.highlightedLinkId === link.id &&
      sel?.kind === "node" &&
      sel.id === state.highlightedNodeId;

    pathEl.classList.remove("flow-anim", "focus-hit");

    if (state.lens === "wifi") {
      if (link.type === "wifi") {
        const rssi = getLinkWifiRssi(link, a, b);
        const rm = rssi !== null ? app?.rssiMeta?.(rssi) : null;
        if (!isSel && rm) pathEl.setAttribute("stroke", rm.color);
        pathEl.setAttribute("stroke-width", String(isSel ? baseW + 1.5 : Math.max(2.2, baseW)));
        pathEl.setAttribute("stroke-opacity", "0.95");
        forceLabel = true;
      } else {
        if (!isSel) dimmed = true;
      }
    } else if (state.lens === "speed") {
      if (link.type === "10gbe" || link.type === "optical") {
        if (!isSel) pathEl.setAttribute("stroke", "#fbbf24");
        pathEl.setAttribute("stroke-width", String(isSel ? baseW + 1.5 : Math.max(3.2, baseW)));
        pathEl.setAttribute("stroke-opacity", "1");
        forceLabel = true;
      } else if (link.type === "2.5gbe") {
        if (!isSel) pathEl.setAttribute("stroke", "#f97316");
        pathEl.setAttribute("stroke-width", String(isSel ? baseW + 1.5 : Math.max(2.8, baseW)));
        pathEl.setAttribute("stroke-opacity", "0.98");
        forceLabel = true;
      } else if (link.type === "wan") {
        if (!isSel) pathEl.setAttribute("stroke", "#38bdf8");
        pathEl.setAttribute("stroke-width", String(isSel ? baseW + 1.5 : Math.max(3, baseW)));
        pathEl.setAttribute("stroke-opacity", "0.98");
        forceLabel = true;
      } else if (link.type === "backhaul") {
        if (!isSel) pathEl.setAttribute("stroke", "#2dd4bf");
        pathEl.setAttribute("stroke-width", String(isSel ? baseW + 1.5 : Math.max(2.6, baseW)));
        pathEl.setAttribute("stroke-opacity", "0.95");
        forceLabel = true;
      } else if (link.type === "wifi" && link.confirmed) {
        if (!isSel) pathEl.setAttribute("stroke", "#4ade80");
        pathEl.setAttribute("stroke-width", String(isSel ? baseW + 1.5 : Math.max(1.8, baseW)));
        pathEl.setAttribute("stroke-opacity", "0.85");
      } else if (!isSel) {
        dimmed = true;
      }
    } else if (state.lens === "vlan") {
      const srcPv = link.srcPort ? a?.portVlans?.[String(link.srcPort)]?.vlan : "";
      const dstPv = link.dstPort ? b?.portVlans?.[String(link.dstPort)]?.vlan : "";
      const vTag = link.vlan || srcPv || dstPv || (a?.vlan && a.vlan === b?.vlan ? a.vlan : "");
      const vCol = getVlanColor(vTag);
      if (vCol) {
        if (!isSel) pathEl.setAttribute("stroke", vCol);
        pathEl.setAttribute("stroke-width", String(isSel ? baseW + 1.5 : Math.max(2.4, baseW)));
        pathEl.setAttribute("stroke-opacity", "0.95");
        forceLabel = true;
      } else if (!isSel) {
        dimmed = true;
      }
    }

    const focusSets = getFocusSets(data);
    if (focusSets) {
      if (focusSets.linkIds.has(link.id)) {
        dimmed = false;
        forceLabel = true;
        pathEl.classList.add("focus-hit");
        if (!isSel) {
          pathEl.setAttribute("stroke-opacity", "1");
          pathEl.setAttribute("stroke-width", String(Math.max(baseW + 0.6, 2.8)));
        }
      } else if (!isSel) {
        dimmed = true;
      }
    }

    if (isPortHighlight) {
      dimmed = false;
      forceLabel = true;
      pathEl.classList.add("focus-hit");
      pathEl.setAttribute("stroke", "var(--sel-stroke)");
      pathEl.setAttribute("stroke-width", String(baseW + 2));
      pathEl.setAttribute("stroke-opacity", "1");
    }

    if (state.animFlow) {
      const endpointsUp = nodeOnline(a) !== false && nodeOnline(b) !== false;
      const eligible = endpointsUp && link.type !== "inferred" && (link.confirmed || isSel);
      if (eligible && !dimmed) {
        pathEl.classList.add("flow-anim");
        pathEl.setAttribute("stroke-dasharray", link.type === "wifi" ? "3 4" : "8 6");
      }
    }

    return { dimmed, forceLabel };
  }

  function styleNodeElement(gEl, rectEl, barEl, node) {
    const data = app?.getData?.();
    const links = data?.links || [];
    const isOffline = nodeOnline(node) === false;

    if (state.compact) gEl.classList.add("compact");
    else gEl.classList.remove("compact");

    if (state.lens === "wifi") {
      const hasRssi = Boolean(node.wifi && typeof node.wifi.rssi === "number");
      const hasWifiLink = links.some(l => l.type === "wifi" && (l.from === node.id || l.to === node.id));
      const isApOrRouter = ["router", "ap"].includes(node.category) || Boolean(node.aimesh);
      if (hasRssi && !isOffline) {
        const rm = app?.rssiMeta?.(node.wifi.rssi);
        if (rm) {
          rectEl.setAttribute("stroke", rm.color);
          barEl.setAttribute("fill", rm.color);
        }
      } else if (!hasWifiLink && !isApOrRouter) {
        gEl.classList.add("dimmed");
      }
    } else if (state.lens === "speed") {
      const sm = getNodeSpeedMeta(node, links);
      if (sm.rank >= 2 && sm.color && !isOffline) {
        rectEl.setAttribute("stroke", sm.color);
        barEl.setAttribute("fill", sm.color);
      } else if (sm.rank === 0 && !["wan", "modem", "router"].includes(node.category)) {
        gEl.classList.add("dimmed");
      }
    } else if (state.lens === "vlan") {
      const vCol = getVlanColor(node.vlan);
      if (vCol && !isOffline) {
        rectEl.setAttribute("stroke", vCol);
        barEl.setAttribute("fill", vCol);
      } else {
        gEl.classList.add("dimmed");
      }
    } else if (state.lens === "battery") {
      const hasBatt = typeof node.battery === "number" && Number.isFinite(node.battery);
      if (isOffline) {
        rectEl.setAttribute("stroke", "#ef4444");
        barEl.setAttribute("fill", "#ef4444");
      } else if (hasBatt) {
        const bCol = node.battery <= 15 ? "#ef4444" : (node.battery <= 30 ? "#fbbf24" : "#34d399");
        rectEl.setAttribute("stroke", bCol);
        barEl.setAttribute("fill", bCol);
      } else if (!node.dirigeraId && !node.haEntityId) {
        gEl.classList.add("dimmed");
      }
    }

    const focusSets = getFocusSets(data);
    if (focusSets) {
      if (focusSets.nodeIds.has(node.id)) {
        gEl.classList.remove("dimmed");
        gEl.classList.add("focus-hit");
        if (node.id === focusSets.rootId) gEl.classList.add("focus-root");
      } else {
        gEl.classList.add("dimmed");
      }
    }
  }

  function getSwitchSfpFlags(node, capacity) {
    const flags = new Array(capacity).fill(false);
    if (Array.isArray(node.switchPorts) && node.switchPorts.length) {
      for (let i = 0; i < Math.min(capacity, node.switchPorts.length); i++) {
        if (node.switchPorts[i]?.sfp) flags[i] = true;
      }
      if (flags.some(Boolean)) return flags;
    }
    const txt = `${node.vendor || ""} ${node.label || ""} ${node.notes || ""}`;
    const comboSfp = txt.match(/(\d+)\s*[×x]\s*[^+]+\+\s*(\d+)\s*[×x][^,;()]*sfp/i);
    if (comboSfp) {
      const sfpCount = Math.min(capacity, Number(comboSfp[2]) || 0);
      for (let i = capacity - sfpCount; i < capacity; i++) {
        if (i >= 0) flags[i] = true;
      }
      return flags;
    }
    if (/\bsfp\b/i.test(txt) && !/\+/.test(txt)) {
      return new Array(capacity).fill(true);
    }
    return flags;
  }

  function buildSwitchPatchModel(node) {
    const data = app?.getData?.();
    const isRouterOrAp = node.category === "router" || node.category === "ap" || node.category === "modem";
    const links = (data?.links || []).filter(l =>
      app?.isPhysicalPortLink
        ? app.isPhysicalPortLink(l, node)
        : ((l.from === node.id || l.to === node.id) &&
          (!isRouterOrAp || !["wifi", "zigbee", "matter"].includes(String(l.type || "").toLowerCase())))
    );
    const stats = app?.getSwitchPortStats?.(node) || { used: links.length, capacity: Math.max(links.length, 5) };
    const hwPorts = Array.isArray(node.switchPorts) && node.switchPorts.length && typeof node.switchPorts[0] === "object" ? node.switchPorts : null;
    const rawCap = hwPorts ? Math.max(Number(stats.capacity) || 0, hwPorts.length) : (Number(stats.capacity) || 5);
    const capacity = Math.max(1, Math.min(64, rawCap));
    const sfpFlags = getSwitchSfpFlags(node, capacity);
    const slots = new Array(capacity).fill(null);
    const placedLinkIds = new Set();

    // 1. Place links that explicitly specify srcPort / dstPort for this switch
    for (const link of links) {
      const isSrc = link.from === node.id;
      const rawPort = Number(isSrc ? link.srcPort : link.dstPort);
      if (Number.isInteger(rawPort) && rawPort >= 1 && rawPort <= capacity && !slots[rawPort - 1]) {
        slots[rawPort - 1] = { link, pinned: true };
        placedLinkIds.add(link.id);
      }
    }

    // 2. Place links whose label mentions "Port N"
    for (const link of links) {
      if (placedLinkIds.has(link.id)) continue;
      const m = String(link.label || "").match(/\bport\s*#?(\d+)\b/i);
      if (m) {
        const p = Number(m[1]);
        if (Number.isInteger(p) && p >= 1 && p <= capacity && !slots[p - 1]) {
          slots[p - 1] = { link, pinned: false };
          placedLinkIds.add(link.id);
        }
      }
    }

    // 3. Auto-slot remaining unassigned links into open ports for visual overview
    const overflow = [];
    for (const link of links) {
      if (placedLinkIds.has(link.id)) continue;
      const preferSfp = link.type === "optical" || link.type === "10gbe";
      let idx = -1;
      if (preferSfp) {
        idx = slots.findIndex((s, i) => !s && sfpFlags[i]);
      }
      if (idx < 0) idx = slots.findIndex(s => !s);
      if (idx >= 0) {
        slots[idx] = { link, pinned: false };
        placedLinkIds.add(link.id);
      } else {
        overflow.push(link);
      }
    }

    return { capacity, sfpFlags, slots, links, overflow, hwPorts };
  }

  function getPeerLabel(nodeId, link) {
    const peerId = link.from === nodeId ? link.to : link.from;
    return app?.getNode?.(peerId)?.label || peerId || "?";
  }

  function renderInspectorExtrasHtml(node) {
    if (!node) return "";
    const isTraceActive = state.focus?.mode === "trace" && state.focus.nodeId === node.id;
    const isBlastActive = state.focus?.mode === "blast" && state.focus.nodeId === node.id;

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    let html = `
      <div class="field">
        <label>${escapeStr(t("ui.pathDepFocus", "Path & Dependency Focus"))}</label>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs ${isTraceActive ? "active" : ""}" id="btn-trace-wan" style="flex:1">${escapeStr(t("ui.traceToWanBtn", "🧭 Trace to WAN"))}</button>
          <button type="button" class="btn xs ${isBlastActive ? "active" : ""}" id="btn-blast-radius" style="flex:1">${escapeStr(t("ui.blastRadiusBtn", "💥 Blast Radius"))}</button>
        </div>
      </div>
    `;

    if (["switch", "unmanaged_switch", "router", "ap", "modem"].includes(node.category)) {
      const model = buildSwitchPatchModel(node);
      const speedGbps = (t) => (t === "10gbe" || t === "optical") ? 10 : (t === "2.5gbe" ? 2.5 : (t === "wifi" ? 0.5 : 1));
      const allLinks = model.links || [];
      const maxUp = allLinks.length ? Math.max(...allLinks.map(l => speedGbps(l.type))) : 1;
      const totDown = allLinks.reduce((a, l) => a + speedGbps(l.type), 0) - maxUp;
      const ratio = maxUp > 0 ? (totDown / maxUp).toFixed(1) : "—";
      html += `<div class="kv-box"><div class="kv-row"><span>${escapeStr(window.LanMapI18n?.t?.("textMap.Uplink Oversubscription", "Uplink Oversubscription") || "Uplink Oversubscription")}</span><span style="font-weight:600;color:${Number(ratio) > 2 ? "var(--amber)" : "var(--green)"}">${totDown.toFixed(1)}G / ${maxUp.toFixed(1)}G (${ratio}×)</span></div></div>`;
      const pinnedCount = model.slots.filter(s => s?.pinned).length;
      const selPort =
        state.selectedPort && state.selectedPort.nodeId === node.id
          ? state.selectedPort.port
          : null;

      const hwSpeedColor = (spd) => {
        const s = String(spd || "").toUpperCase();
        if (s.includes("10G")) return SPEED_COLORS["10gbe"] || "#a855f7";
        if (s.includes("2.5G") || s.includes("5G")) return SPEED_COLORS["2.5gbe"] || "#38bdf8";
        if (s.includes("1G")) return "#22c55e";
        return "#f59e0b";
      };
      const portWord = t("ui.portWord", "Port");
      const upWord = t("ui.upUpper", "UP");
      const downWord = t("ui.downWord", "Down");
      const assignedTag = t("ui.assignedBracket", " [Assigned]");
      const autoTag = t("ui.autoBracket", " [Auto]");
      const clickAssignLink = t("ui.clickAssignLink", " — click to assign link");
      const freeClickAssign = t("ui.freeClickAssign", "Free — click to assign");
      const portsHtml = model.slots
        .map((slot, idx) => {
          const portNum = idx + 1;
          const link = slot?.link || null;
          const hw = model.hwPorts?.[idx] || null;
          const isHwUp = Boolean(hw?.up);
          const isSfp = model.sfpFlags[idx] || link?.type === "optical" || Boolean(hw?.sfp);
          const color = link ? (SPEED_COLORS[link.type] || "#38bdf8") : (isHwUp ? hwSpeedColor(hw.speed) : "");
          const peer = link ? getPeerLabel(node.id, link) : "";
          const hwLabel = hw ? `${hw.name || `${portWord} ${portNum}`}: ${hw.up ? `${upWord} (${hw.speed}${hw.poeWatts ? ` · PoE ${hw.poeWatts} W` : ""})` : (hw.speed || downWord)}` : "";
          const tip = link
            ? `${portWord} ${portNum}${isSfp ? " (SFP+)" : ""}: ${peer} · ${link.label || link.type}${hwLabel ? ` · ${hwLabel}` : ""}${slot.pinned ? assignedTag : autoTag}`
            : (hwLabel ? `${hwLabel}${isSfp ? " (SFP+)" : ""}${clickAssignLink}` : `${portWord} ${portNum}${isSfp ? " (SFP+)" : ""}: ${freeClickAssign}`);
          const cls = [
            "patch-port",
            (link || isHwUp) ? "used" : "free",
            isSfp ? "sfp" : "",
            selPort === portNum ? "selected-port" : ""
          ]
            .filter(Boolean)
            .join(" ");
          const styleAttr = (link || isHwUp) ? `style="--port-color:${color}"` : "";
          const tag = isSfp ? "SFP" : (link?.type === "poe" ? "PoE" : (isHwUp && hw?.speed ? hw.speed : ""));
          return `<button type="button" class="${cls}" data-port="${portNum}" title="${escapeStr(tip)}" ${styleAttr}>
            <span>${portNum}</span>
            ${tag ? `<span class="patch-port-tag">${escapeStr(tag)}</span>` : ""}
          </button>`;
        })
        .join("");

      let assignBoxHtml = "";
      if (selPort && selPort >= 1 && selPort <= model.capacity) {
        const curSlot = model.slots[selPort - 1];
        const curLink = curSlot?.link || null;
        const curHw = model.hwPorts?.[selPort - 1] || null;
        const linkOptions = model.links
          .map(l => {
            const peer = getPeerLabel(node.id, l);
            const assignedPort = l.from === node.id ? l.srcPort : l.dstPort;
            const portSuffix = assignedPort ? ` [P${assignedPort}]` : "";
            return `<option value="${escapeStr(l.id)}" ${curLink?.id === l.id ? "selected" : ""}>${escapeStr(peer)} (${escapeStr(l.label || l.type)})${escapeStr(portSuffix)}</option>`;
          })
          .join("");

        const portWord = t("ui.portWord", "Port");
        const editBtnTxt = t("ui.editBtn", "🔗 Edit");
        const hwBadge = curHw ? ` · ${curHw.up ? `${t("ui.upUpper", "UP")} ${curHw.speed}${curHw.poeWatts ? ` · PoE ${curHw.poeWatts} W` : ""}` : (curHw.speed || t("ui.downWord", "Down"))}` : "";
        const pv = (node.portVlans && node.portVlans[String(selPort)]) || {};
        const pvMode = pv.mode === "trunk" ? "trunk" : "access";
        const pvVlan = pv.vlan || "";
        assignBoxHtml = `
          <div class="patch-assign-box">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
              <strong>${escapeStr(curHw?.name || `${portWord} ${selPort}`)}${model.sfpFlags[selPort - 1] ? " (SFP+)" : ""}${escapeStr(hwBadge)}</strong>
              <span style="color:var(--muted);font-size:10.5px">${
                curLink
                  ? `${escapeStr(getPeerLabel(node.id, curLink))} · ${curSlot.pinned ? t("ui.assignedWord", "Assigned") : t("ui.autoWord", "Auto")}`
                  : t("ui.emptySlot", "Empty slot")
              }</span>
            </div>
            <div class="patch-assign-row">
              <select id="patch-port-link-sel">
                <option value="">${escapeStr(t("ui.freeUnassignPort", "— Free / Unassign Port —"))}</option>
                ${linkOptions}
              </select>
              ${
                curLink
                  ? `<button type="button" class="btn xs" id="btn-patch-open-link" title="${escapeStr(t("ui.openLinkInspector", "Open link in Inspector"))}">${escapeStr(editBtnTxt)}</button>`
                  : ""
              }
            </div>
            <div class="patch-assign-row" style="margin-top:6px;gap:6px">
              <select id="patch-port-vlan-mode" style="max-width:110px">
                <option value="access" ${pvMode === "access" ? "selected" : ""}>${escapeStr(t("ui.portAccessOpt", "Access"))}</option>
                <option value="trunk" ${pvMode === "trunk" ? "selected" : ""}>${escapeStr(t("ui.portTrunkOpt", "Trunk"))}</option>
              </select>
              <input id="patch-port-vlan-id" type="text" value="${escapeStr(pvVlan)}" placeholder="${escapeStr(t("ui.portVlanPh", "VLAN ID (e.g. 10 or 1,10,20)"))}" style="flex:1;min-width:90px" />
            </div>
          </div>
        `;
      }

      const overflowHtml = model.overflow.length
        ? `<div class="hint" style="color:var(--amber)">${escapeStr(t("ui.patchOverflow", "⚠ {n} connected link(s) exceed {cap}-port capacity.").replace("{n}", String(model.overflow.length)).replace("{cap}", String(model.capacity)))}</div>`
        : "";

      const swPanelLbl = t("ui.switchPatchPanel", "Switch Patch Panel");
      const linksW = t("ui.linksWord", "links");
      const pinnedW = t("ui.pinnedWord", "pinned");
      const freeW = t("ui.freeLower", "free");
      const fullW = t("ui.fullWord", "Full");
      html += `
        <div class="field">
          <label>${escapeStr(swPanelLbl)} (${model.links.length}/${model.capacity} ${escapeStr(linksW)}${pinnedCount ? ` · ${pinnedCount} ${escapeStr(pinnedW)}` : ""})</label>
          <div class="patch-panel">
            <div class="patch-head">
              <span>${escapeStr(t("ui.patchClickHint", "Click any port to highlight or assign link"))}</span>
              <span>${model.capacity - model.links.length >= 0 ? `${model.capacity - model.links.length} ${escapeStr(freeW)}` : escapeStr(fullW)}</span>
            </div>
            <div class="patch-strip">${portsHtml}</div>
            ${assignBoxHtml}
            ${overflowHtml}
          </div>
        </div>
      `;
    }

    return html;
  }

  function assignLinkToSwitchPort(node, portNum, linkId) {
    const data = app?.getData?.();
    if (!data) return;
    const swLinks = data.links.filter(l => l.from === node.id || l.to === node.id);

    // Clear previous explicit assignment for this port on this switch
    for (const l of swLinks) {
      if (l.from === node.id && Number(l.srcPort) === portNum) delete l.srcPort;
      if (l.to === node.id && Number(l.dstPort) === portNum) delete l.dstPort;
    }

    if (linkId) {
      const target = swLinks.find(l => l.id === linkId);
      if (target) {
        if (target.from === node.id) target.srcPort = portNum;
        else if (target.to === node.id) target.dstPort = portNum;
        state.highlightedLinkId = target.id;
        state.highlightedNodeId = node.id;
      }
    } else {
      state.highlightedLinkId = null;
    }

    app?.saveData?.();
    app?.render?.();
    app?.renderInspector?.();
  }

  function bindInspectorExtras(container, node) {
    if (!container || !node) return;
    if (state.highlightedNodeId !== node.id) {
      state.highlightedLinkId = null;
      state.highlightedNodeId = null;
    }
    if (state.selectedPort && state.selectedPort.nodeId !== node.id) {
      state.selectedPort = null;
    }

    const traceBtn = container.querySelector("#btn-trace-wan");
    if (traceBtn) {
      traceBtn.addEventListener("click", () => {
        const isSame = state.focus?.mode === "trace" && state.focus.nodeId === node.id;
        setFocus(isSame ? null : "trace", node.id);
        app?.renderInspector?.();
      });
    }

    const blastBtn = container.querySelector("#btn-blast-radius");
    if (blastBtn) {
      blastBtn.addEventListener("click", () => {
        const isSame = state.focus?.mode === "blast" && state.focus.nodeId === node.id;
        setFocus(isSame ? null : "blast", node.id);
        app?.renderInspector?.();
      });
    }

    const portButtons = container.querySelectorAll(".patch-port[data-port]");
    if (portButtons.length) {
      const model = buildSwitchPatchModel(node);
      portButtons.forEach(btn => {
        btn.addEventListener("click", () => {
          const portNum = Number(btn.dataset.port);
          const slot = model.slots[portNum - 1];
          state.selectedPort = { nodeId: node.id, port: portNum };
          state.highlightedNodeId = node.id;
          state.highlightedLinkId = slot?.link?.id || null;
          app?.render?.();
          app?.renderInspector?.();
        });
      });

      const linkSel = container.querySelector("#patch-port-link-sel");
      if (linkSel && state.selectedPort?.nodeId === node.id) {
        linkSel.addEventListener("change", (e) => {
          assignLinkToSwitchPort(node, state.selectedPort.port, e.target.value);
        });
      }

      const openLinkBtn = container.querySelector("#btn-patch-open-link");
      if (openLinkBtn && state.selectedPort?.nodeId === node.id) {
        openLinkBtn.addEventListener("click", () => {
          const slot = model.slots[state.selectedPort.port - 1];
          if (!slot?.link) return;
          state.highlightedLinkId = null;
          state.selectedPort = null;
          app?.setSelected?.({ kind: "link", id: slot.link.id });
          app?.render?.();
          app?.renderInspector?.();
        });
      }

      const pvModeSel = container.querySelector("#patch-port-vlan-mode");
      const pvVlanInp = container.querySelector("#patch-port-vlan-id");
      const savePortVlan = () => {
        if (!state.selectedPort || state.selectedPort.nodeId !== node.id) return;
        const pKey = String(state.selectedPort.port);
        const mode = pvModeSel?.value === "trunk" ? "trunk" : "access";
        const vlan = String(pvVlanInp?.value || "").trim();
        node.portVlans = node.portVlans || {};
        if (!vlan) {
          delete node.portVlans[pKey];
        } else {
          node.portVlans[pKey] = { mode, vlan };
        }
        app?.saveData?.();
        app?.render?.();
        app?.renderInspector?.();
      };
      if (pvModeSel && state.selectedPort?.nodeId === node.id) pvModeSel.addEventListener("change", savePortVlan);
      if (pvVlanInp && state.selectedPort?.nodeId === node.id) pvVlanInp.addEventListener("change", savePortVlan);
    }
  }

  function updateMinimapViewportRect() {
    const mmSvg = document.getElementById("minimap-svg");
    const canvasWrap = app?.getCanvasWrap?.();
    const view = app?.getView?.();
    if (!mmSvg || !canvasWrap || !view || !minimapTransform) return;

    let vp = mmSvg.querySelector(".minimap-vp");
    if (!vp) return;

    const rect = canvasWrap.getBoundingClientRect();
    const cw = Math.max(1, rect.width);
    const ch = Math.max(1, rect.height);
    const scale = Math.max(0.05, Number(view.scale) || 1);

    const worldX = -view.x / scale;
    const worldY = -view.y / scale;
    const worldW = cw / scale;
    const worldH = ch / scale;

    const { scale: mmScale, offsetX, offsetY } = minimapTransform;
    const x = worldX * mmScale + offsetX;
    const y = worldY * mmScale + offsetY;
    const w = Math.max(8, worldW * mmScale);
    const h = Math.max(6, worldH * mmScale);

    vp.setAttribute("x", x.toFixed(1));
    vp.setAttribute("y", y.toFixed(1));
    vp.setAttribute("width", w.toFixed(1));
    vp.setAttribute("height", h.toFixed(1));
  }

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
  const WALL_MATERIAL_LOSS_DB = {
    glass: 2.0,
    drywall: 3.5,
    wood: 4.0,
    brick: 8.0,
    concrete: 12.0,
    metal: 20.0,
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
      const loss = Number.isFinite(Number(w.loss_db)) ? Number(w.loss_db) : WALL_MATERIAL_LOSS_DB[mat];
      const line = document.createElementNS(SVG_NS, "line");
      line.setAttribute("x1", w.x1);
      line.setAttribute("y1", w.y1);
      line.setAttribute("x2", w.x2);
      line.setAttribute("y2", w.y2);
      line.setAttribute("data-wall-idx", String(idx));
      line.setAttribute("data-wall-mat", mat);
      line.setAttribute("class", `fp-wall fp-wall-${mat}`);
      const title = document.createElementNS(SVG_NS, "title");
      title.textContent = `${mat} (-${loss} dB)`;
      line.appendChild(title);
      wg.appendChild(line);
    });
    fpLayer.appendChild(wg);
  }

  function renderApCoverageRings() {
    const hostLayer = document.getElementById("zones-layer") || document.getElementById("floorplan-layer");
    if (!hostLayer) return;
    hostLayer.querySelectorAll(".ap-coverage-group").forEach(el => el.remove());
    const data = app?.getData?.() || {};
    const walls = Array.isArray(data.meta?.walls) ? data.meta.walls : [];
    renderFloorplanWalls(walls);
    if (!state.apRings || !app || app.getProtocolSubMap?.()) return;

    const nodes = data.nodes || [];
    const activeFl = app?.getFloorFilter?.() || "all";
    const nodeFlKey = (n) => [String(n?.building || "").trim(), String(n?.floor || "").trim()].filter(Boolean).join(" · ");
    const aps = nodes.filter(n => n && (n.category === "router" || n.category === "ap") && n.online !== false && (activeFl === "all" || nodeFlKey(n) === activeFl));
    if (!aps.length) return;

    const g = document.createElementNS(SVG_NS, "g");
    g.setAttribute("class", "ap-coverage-group");
    g.setAttribute("pointer-events", "none");

    for (const ap of aps) {
      const cx = Number(ap.x) || 0;
      const cy = Number(ap.y) || 0;

      const ppm = Number(data.meta?.pxPerMeter) || 0;
      const r24 = ppm > 0 ? Math.round(ppm * 18) : 340;
      const r5 = ppm > 0 ? Math.round(ppm * 10) : 200;

      if (walls.length) {
        const buildPoly = (baseR, cls) => {
          const pts = [];
          const rays = 48;
          for (let i = 0; i < rays; i++) {
            const ang = (i / rays) * Math.PI * 2;
            const dx = Math.cos(ang);
            const dy = Math.sin(ang);
            let r = baseR;
            for (const w of walls) {
              if (rayHitsSegment(cx, cy, dx, dy, r, Number(w.x1), Number(w.y1), Number(w.x2), Number(w.y2))) {
                r *= WALL_MATERIAL_FACTOR[_wallMat(w)];
              }
            }
            pts.push(`${(cx + dx * r).toFixed(1)},${(cy + dy * r).toFixed(1)}`);
          }
          const poly = document.createElementNS(SVG_NS, "polygon");
          poly.setAttribute("class", cls);
          poly.setAttribute("points", pts.join(" "));
          g.appendChild(poly);
        };
        buildPoly(r24, "ap-ring ap-ring-24");
        buildPoly(r5, "ap-ring ap-ring-5");
      } else {
        const c24 = document.createElementNS(SVG_NS, "circle");
        c24.setAttribute("class", "ap-ring ap-ring-24");
        c24.setAttribute("cx", cx);
        c24.setAttribute("cy", cy);
        c24.setAttribute("r", String(r24));
        g.appendChild(c24);

        const c5 = document.createElementNS(SVG_NS, "circle");
        c5.setAttribute("class", "ap-ring ap-ring-5");
        c5.setAttribute("cx", cx);
        c5.setAttribute("cy", cy);
        c5.setAttribute("r", String(r5));
        g.appendChild(c5);
      }

      const lbl = document.createElementNS(SVG_NS, "text");
      lbl.setAttribute("class", "ap-ring-label");
      lbl.setAttribute("x", cx);
      lbl.setAttribute("y", cy - r5 - 4);
      lbl.setAttribute("text-anchor", "middle");
      const wallAtten = window.LanMapI18n?.t?.("ui.wallAtten", " (Wall-Atten)") || " (Wall-Atten)";
      lbl.textContent = `${ap.label || "AP"} · ${ppm > 0 ? "10m / 18m" : "5GHz / 2.4GHz"}${walls.length ? wallAtten : ""}`;
      g.appendChild(lbl);
    }

    hostLayer.appendChild(g);
  }

  function renderMinimap() {
    renderApCoverageRings();
    if (state.wallboard) updateWallboardSummary();
    const mmBox = document.getElementById("minimap-box");
    const mmSvg = document.getElementById("minimap-svg");
    if (mmBox) mmBox.classList.toggle("hidden", !state.minimap);
    if (!state.minimap || !mmSvg || !app) return;

    const data = app.getData?.();
    const allNodes = data?.nodes || [];
    const links = data?.links || [];
    let showZbInline = false;
    try { showZbInline = localStorage.getItem("lanmap_show_zigbee_inline_v1") === "true"; } catch {}
    const protocolSubMap = app.getProtocolSubMap?.() || null;
    const isZbChild = (n) => (typeof app.isZigbeeChildNode === "function") ? app.isZigbeeChildNode(n) : Boolean(n?.zigbee || n?.matter);
    const nodes = allNodes.filter(n => {
      if (protocolSubMap) {
        const kind = app.getNodeProtocolKind(n);
        return kind === protocolSubMap || n.category === "smarthome" || n.category === "router";
      }
      if (!showZbInline && isZbChild(n)) return false;
      return true;
    });
    if (!nodes.length) {
      mmSvg.innerHTML = "";
      minimapTransform = null;
      return;
    }

    mmSvg.setAttribute("viewBox", `0 0 ${MINIMAP_W} ${MINIMAP_H}`);

    const { w: cardW, h: cardH } = getCardDims();
    const minX = Math.min(...nodes.map(n => n.x - cardW / 2)) - 60;
    const maxX = Math.max(...nodes.map(n => n.x + cardW / 2)) + 60;
    const minY = Math.min(...nodes.map(n => n.y - cardH / 2)) - 60;
    const maxY = Math.max(...nodes.map(n => n.y + cardH / 2)) + 60;
    const worldW = Math.max(200, maxX - minX);
    const worldH = Math.max(150, maxY - minY);

    const mmScale = Math.min(
      (MINIMAP_W - MINIMAP_PAD * 2) / worldW,
      (MINIMAP_H - MINIMAP_PAD * 2) / worldH
    );
    const offsetX = (MINIMAP_W - worldW * mmScale) / 2 - minX * mmScale;
    const offsetY = (MINIMAP_H - worldH * mmScale) / 2 - minY * mmScale;

    minimapTransform = {
      scale: mmScale,
      offsetX,
      offsetY,
      worldMinX: minX,
      worldMinY: minY,
      worldW,
      worldH
    };

    const byId = new Map(nodes.map(n => [n.id, n]));
    const focusSets = getFocusSets(data);
    const sel = app.getSelected?.();

    const linkParts = [];
    for (const l of links) {
      const a = byId.get(l.from);
      const b = byId.get(l.to);
      if (!a || !b) continue;
      const x1 = (a.x * mmScale + offsetX).toFixed(1);
      const y1 = (a.y * mmScale + offsetY).toFixed(1);
      const x2 = (b.x * mmScale + offsetX).toFixed(1);
      const y2 = (b.y * mmScale + offsetY).toFixed(1);
      const inFocus = focusSets ? focusSets.linkIds.has(l.id) : false;
      const stroke = inFocus ? "#38bdf8" : (SPEED_COLORS[l.type] || "#64748b");
      const op = focusSets ? (inFocus ? "0.95" : "0.14") : "0.48";
      linkParts.push(
        `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${stroke}" stroke-opacity="${op}" stroke-width="${inFocus ? 1.5 : 1}" />`
      );
    }

    const nw = Math.max(4, cardW * mmScale);
    const nh = Math.max(2.5, cardH * mmScale);
    const nodeParts = [];
    for (const n of nodes) {
      const x = (n.x * mmScale + offsetX - nw / 2).toFixed(1);
      const y = (n.y * mmScale + offsetY - nh / 2).toFixed(1);
      const isSel = sel?.kind === "node" && sel.id === n.id;
      const inFocus = focusSets ? focusSets.nodeIds.has(n.id) : true;
      const fill = isSel
        ? "#ffffff"
        : nodeOnline(n) === false
          ? "#ef4444"
          : (focusSets && focusSets.nodeIds.has(n.id))
            ? "#38bdf8"
            : "#94a3b8";
      const op = focusSets && !inFocus ? "0.22" : "0.92";
      nodeParts.push(
        `<rect x="${x}" y="${y}" width="${nw.toFixed(1)}" height="${nh.toFixed(1)}" rx="1.2" fill="${fill}" fill-opacity="${op}" />`
      );
    }

    mmSvg.innerHTML = `${linkParts.join("")}${nodeParts.join("")}<rect class="minimap-vp"></rect>`;
    updateMinimapViewportRect();
  }

  function bindMinimapInteraction() {
    const mmBox = document.getElementById("minimap-box");
    const mmSvg = document.getElementById("minimap-svg");
    if (!mmSvg) return;

    if (mmBox) {
      mmBox.addEventListener("mousedown", (e) => e.stopPropagation());
      mmBox.addEventListener("wheel", (e) => e.stopPropagation(), { passive: true });
    }

    let dragging = false;
    let grabOffsetWorldX = 0;
    let grabOffsetWorldY = 0;

    function clientToWorld(clientX, clientY) {
      const rect = mmSvg.getBoundingClientRect();
      const mx = ((clientX - rect.left) / Math.max(1, rect.width)) * MINIMAP_W;
      const my = ((clientY - rect.top) / Math.max(1, rect.height)) * MINIMAP_H;
      return {
        wx: (mx - minimapTransform.offsetX) / minimapTransform.scale,
        wy: (my - minimapTransform.offsetY) / minimapTransform.scale
      };
    }

    function panMainToWorldCenter(worldCX, worldCY) {
      const canvasWrap = app?.getCanvasWrap?.();
      const view = app?.getView?.();
      if (!canvasWrap || !view) return;
      const rect = canvasWrap.getBoundingClientRect();
      const next = {
        x: rect.width / 2 - worldCX * view.scale,
        y: rect.height / 2 - worldCY * view.scale,
        scale: view.scale
      };
      app.setView?.(next);
      app.applyTransform?.();
      updateMinimapViewportRect();
    }

    mmSvg.addEventListener("mousedown", (e) => {
      if (e.button !== 0 || !minimapTransform) return;
      e.preventDefault();
      e.stopPropagation();

      const canvasWrap = app?.getCanvasWrap?.();
      const view = app?.getView?.();
      if (!canvasWrap || !view) return;

      const { wx, wy } = clientToWorld(e.clientX, e.clientY);
      const rect = canvasWrap.getBoundingClientRect();
      const curCenterX = (rect.width / 2 - view.x) / view.scale;
      const curCenterY = (rect.height / 2 - view.y) / view.scale;

      if (e.target && e.target.classList?.contains("minimap-vp")) {
        grabOffsetWorldX = wx - curCenterX;
        grabOffsetWorldY = wy - curCenterY;
      } else {
        grabOffsetWorldX = 0;
        grabOffsetWorldY = 0;
        panMainToWorldCenter(wx, wy);
      }
      dragging = true;

      const onMove = (ev) => {
        if (!dragging || !minimapTransform) return;
        const pos = clientToWorld(ev.clientX, ev.clientY);
        panMainToWorldCenter(pos.wx - grabOffsetWorldX, pos.wy - grabOffsetWorldY);
      };
      const onUp = () => {
        dragging = false;
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
      };
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
  }

  function exportPng() {
    if (!app) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const data = app.getData?.();
    if (!data?.nodes?.length) {
      app.flashBanner?.(t("ui.nothingToExport", "Nothing on the map to export"), 3500);
      return;
    }

    let exportSvg = null;
    try {
      exportSvg = app.buildExportSvgNode?.();
    } catch (err) {
      app.flashBanner?.(`${t("ui.pngExportFailed", "⚠ PNG export failed")}: ${err?.message || err}`, 5000);
      return;
    }
    if (!exportSvg) {
      app.flashBanner?.(t("ui.exportSvgUnavailable", "⚠ Export SVG unavailable"), 4000);
      return;
    }

    let w = parseFloat(exportSvg.getAttribute("width") || "0");
    let h = parseFloat(exportSvg.getAttribute("height") || "0");
    if (!(w > 0 && h > 0)) {
      const vb = (exportSvg.getAttribute("viewBox") || "").trim().split(/\s+/).map(Number);
      if (vb.length === 4 && vb[2] > 0 && vb[3] > 0) {
        w = vb[2];
        h = vb[3];
      } else {
        w = 1200;
        h = 800;
      }
    }

    const MAX_DIM = 6144;
    let scale = 2;
    if (w * scale > MAX_DIM || h * scale > MAX_DIM) {
      scale = Math.min(MAX_DIM / w, MAX_DIM / h);
    }
    const cw = Math.max(1, Math.round(w * scale));
    const ch = Math.max(1, Math.round(h * scale));

    // Inline computed theme variables and viz classes so standalone SVG Blob rasterizes accurately
    const cs = getComputedStyle(document.documentElement);
    const v = (name, fallback) => cs.getPropertyValue(name).trim() || fallback;
    const extraStyle = document.createElementNS(SVG_NS, "style");
    extraStyle.textContent = `
      :root {
        --bg: ${v("--bg", "#121214")};
        --panel: ${v("--panel", "#1a1a1e")};
        --panel-2: ${v("--panel-2", "#24242a")};
        --surface: ${v("--surface", "#151518")};
        --border: ${v("--border", "#2e2e36")};
        --text: ${v("--text", "#eceef2")};
        --muted: ${v("--muted", "#989aa6")};
        --accent: ${v("--accent", "#38bdf8")};
        --green: ${v("--green", "#34d399")};
        --amber: ${v("--amber", "#fbbf24")};
        --red: ${v("--red", "#f87171")};
        --card-fill: ${v("--card-fill", "#1c1c21")};
        --card-manual-fill: ${v("--card-manual-fill", "#232018")};
        --card-title: ${v("--card-title", "#f3f4f6")};
        --card-sub: ${v("--card-sub", "#9ca3af")};
        --sel-stroke: ${v("--sel-stroke", "#ffffff")};
      }
      * { animation: none !important; }
      .node-group.dimmed, .node-group.offline.dimmed { opacity: 0.22; }
      .link-group.dimmed { opacity: 0.1; }
      .room-zone-group.dimmed { opacity: 0.2; }
      .node-group.focus-hit .node-card { stroke: ${v("--accent", "#38bdf8")}; stroke-width: 2.8px; }
      .node-group.focus-root .node-card { stroke: ${v("--amber", "#fbbf24")}; stroke-width: 3.2px; }
    `;
    exportSvg.setAttribute("xmlns", SVG_NS);
    exportSvg.setAttribute("xmlns:xlink", "http://www.w3.org/1999/xlink");
    exportSvg.insertBefore(extraStyle, exportSvg.firstChild);

    const svgMarkup = new XMLSerializer().serializeToString(exportSvg);
    const svgBlob = new Blob([svgMarkup], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(svgBlob);

    const img = new Image();
    img.onload = () => {
      try {
        const canvas = document.createElement("canvas");
        canvas.width = cw;
        canvas.height = ch;
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = v("--bg", "#121214");
        ctx.fillRect(0, 0, cw, ch);
        ctx.drawImage(img, 0, 0, cw, ch);
        canvas.toBlob((pngBlob) => {
          URL.revokeObjectURL(url);
          if (!pngBlob) {
            app.flashBanner?.(t("ui.pngExportFailed", "⚠ PNG export failed"), 4500);
            return;
          }
          const dlUrl = URL.createObjectURL(pngBlob);
          const a = document.createElement("a");
          a.href = dlUrl;
          a.download = "lan-network-map.png";
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(dlUrl), 1000);
          app.flashBanner?.(t("ui.exportedPng", "📸 Exported lan-network-map.png ({w}×{h})").replace("{w}", String(cw)).replace("{h}", String(ch)), 4000);
        }, "image/png");
      } catch (err) {
        URL.revokeObjectURL(url);
        app.flashBanner?.(`${t("ui.pngExportFailed", "⚠ PNG export failed")}: ${err?.message || err}`, 5000);
      }
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      app.flashBanner?.(t("ui.svgToPngFail", "⚠ Failed to render SVG into PNG image"), 5000);
    };
    img.src = url;
  }

  function updateWallboardSummary() {
    const sumEl = document.getElementById("wb-summary");
    if (!sumEl || !app) return;

    const data = app.getData?.();
    const nodes = data?.nodes || [];
    const online = nodes.filter(n => nodeOnline(n) === true).length;
    const offline = nodes.filter(n => nodeOnline(n) === false).length;
    const live = window.LanMapLive?.getLatestStats?.();
    const rt = data?.meta?.router;

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const parts = [
      `🟢 ${online} ${t("ui.onlineLower", "online")}`,
      `🔴 ${offline} ${t("ui.offlineLower", "offline")}`,
      `${nodes.length} ${t("ui.devices", "devices")}`
    ];
    if (live?.wan && (live.wan.rxMbps != null || live.wan.txMbps != null)) {
      parts.push(`WAN ↓${live.wan.rxMbps ?? 0} ↑${live.wan.txMbps ?? 0} Mbps`);
    } else if (rt && (rt.wanRxMbps != null || rt.wanTxMbps != null)) {
      parts.push(`WAN ↓${rt.wanRxMbps ?? 0} ↑${rt.wanTxMbps ?? 0} Mbps`);
    } else if (state.wanMbps > 0) {
      parts.push(`WAN ${state.wanMbps.toFixed(1)} Mbps`);
    }
    if (data?.meta?.scannedAt && app.formatScanTime) {
      parts.push(`${t("ui.scanWord", "Scan")} ${app.formatScanTime(data.meta.scannedAt)}`);
    }
    sumEl.textContent = parts.join(" · ");
  }

  function parseWallboardUrlParams() {
    const out = { enabled: false, room: "", site: "", kiosk: false, cycleSec: 0, mapCycleSec: 0 };
    try {
      const hash = window.location.hash || "";
      if (/^#(?:wallboard|kiosk)(?:\b|$)/i.test(hash)) {
        out.enabled = true;
        if (/^#kiosk(?:\b|$)/i.test(hash) || /(?:&|\?)kiosk=(?:1|true|yes)/i.test(hash)) out.kiosk = true;
        const mRoom = hash.match(/(?:&|\?)room=([^&]+)/i);
        if (mRoom) out.room = decodeURIComponent(mRoom[1]);
        const mSite = hash.match(/(?:&|\?)site=([^&]+)/i);
        if (mSite) out.site = decodeURIComponent(mSite[1]);
        const mCyc = hash.match(/(?:&|\?)cycle=(\d+)/i);
        if (mCyc) out.cycleSec = Math.max(5, Math.min(300, Number(mCyc[1]) || 0));
        const mMaps = hash.match(/(?:&|\?)maps=(\d+)/i);
        if (mMaps) out.mapCycleSec = Math.max(5, Math.min(300, Number(mMaps[1]) || 0));
      }
      const qs = new URLSearchParams(window.location.search || "");
      const wb = (qs.get("wallboard") || qs.get("kiosk") || "").toLowerCase();
      if (wb === "1" || wb === "true" || wb === "yes") out.enabled = true;
      if ((qs.get("kiosk") || "").toLowerCase() === "1") out.kiosk = true;
      if (qs.get("room")) out.room = qs.get("room") || out.room;
      if (qs.get("site")) out.site = qs.get("site") || out.site;
      if (qs.get("cycle")) out.cycleSec = Math.max(5, Math.min(300, Number(qs.get("cycle")) || 0));
      if (qs.get("maps")) out.mapCycleSec = Math.max(5, Math.min(300, Number(qs.get("maps")) || 0));
    } catch {}
    return out;
  }

  function wantsUrlWallboard() {
    return parseWallboardUrlParams().enabled;
  }

  let wbTourTimer = null;
  let wbTourRooms = [];
  let wbTourIdx = 0;
  let wbMapCycleTimer = null;
  let wbMapIdx = 0;

  function wbViewLabel(id) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    switch (id) {
      case "lan": return t("ui.wbViewLan", "🗺️ Main LAN Map");
      case "iso3d": return t("ui.wbViewIso3d", "🧊 Isometric 3D Floor");
      case "zigbee": return t("ui.wbViewZigbee", "📡 Zigbee Sub-Map");
      case "matter": return t("ui.wbViewMatter", "🔷 Matter Sub-Map");
      case "stats": return t("ui.wbViewStats", "📊 Live Stats");
      case "rack": return t("ui.wbViewRack", "🗄️ Rack View");
      case "ipam": return t("ui.wbViewIpam", "🔢 IPAM Subnet Grid");
      case "table": return t("ui.wbViewTable", "📋 Inventory Table");
      case "zigbee-tab": return t("ui.wbViewSmartHome", "🏠 Smart Home Devices");
      case "flyby": return t("ui.wbViewFlyby", "🛸 3D Flyby");
      default: return id;
    }
  }

  function saveWbRotation() {
    savePref(PREF_KEYS.wbRotation, JSON.stringify(state.wbRotation));
    window.LanMapLive?.saveUiPreferences?.({ wbRotation: state.wbRotation });
  }

  function renderWbRotationList() {
    const listEl = document.getElementById("wb-rotation-list");
    if (!listEl) return;
    listEl.innerHTML = "";
    let dragIdx = null;
    state.wbRotation.forEach((item, idx) => {
      const row = document.createElement("div");
      row.draggable = true;
      row.dataset.idx = String(idx);
      row.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);cursor:grab";
      const left = document.createElement("label");
      left.style.cssText = "display:flex;align-items:center;gap:8px;cursor:pointer;flex:1;font-size:12.5px;text-transform:none;letter-spacing:0;color:var(--text)";
      const handle = document.createElement("span");
      handle.textContent = "⠿";
      handle.style.cssText = "color:var(--muted);font-size:14px;cursor:grab;user-select:none";
      const chk = document.createElement("input");
      chk.type = "checkbox";
      chk.checked = Boolean(item.enabled);
      chk.addEventListener("change", () => {
        state.wbRotation[idx].enabled = Boolean(chk.checked);
        saveWbRotation();
        if (state.wallboard && state.wbMapCycle) startWallboardMapCycle(state.wbMapCycleSec || 20);
      });
      const txt = document.createElement("span");
      txt.textContent = wbViewLabel(item.id);
      left.append(handle, chk, txt);

      const btns = document.createElement("div");
      btns.style.cssText = "display:flex;gap:4px";
      const upBtn = document.createElement("button");
      upBtn.type = "button";
      upBtn.className = "btn xs";
      upBtn.textContent = "▲";
      upBtn.disabled = idx === 0;
      upBtn.addEventListener("click", () => {
        if (idx <= 0) return;
        const [m] = state.wbRotation.splice(idx, 1);
        state.wbRotation.splice(idx - 1, 0, m);
        saveWbRotation();
        renderWbRotationList();
        if (state.wallboard && state.wbMapCycle) startWallboardMapCycle(state.wbMapCycleSec || 20);
      });
      const dnBtn = document.createElement("button");
      dnBtn.type = "button";
      dnBtn.className = "btn xs";
      dnBtn.textContent = "▼";
      dnBtn.disabled = idx === state.wbRotation.length - 1;
      dnBtn.addEventListener("click", () => {
        if (idx >= state.wbRotation.length - 1) return;
        const [m] = state.wbRotation.splice(idx, 1);
        state.wbRotation.splice(idx + 1, 0, m);
        saveWbRotation();
        renderWbRotationList();
        if (state.wallboard && state.wbMapCycle) startWallboardMapCycle(state.wbMapCycleSec || 20);
      });
      btns.append(upBtn, dnBtn);
      row.append(left, btns);

      row.addEventListener("dragstart", (e) => {
        dragIdx = idx;
        row.style.opacity = "0.5";
        if (e.dataTransfer) e.dataTransfer.effectAllowed = "move";
      });
      row.addEventListener("dragend", () => {
        row.style.opacity = "";
        dragIdx = null;
      });
      row.addEventListener("dragover", (e) => {
        e.preventDefault();
        if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
      });
      row.addEventListener("drop", (e) => {
        e.preventDefault();
        if (dragIdx === null || dragIdx === idx) return;
        const [moved] = state.wbRotation.splice(dragIdx, 1);
        state.wbRotation.splice(idx, 0, moved);
        dragIdx = null;
        saveWbRotation();
        renderWbRotationList();
        if (state.wallboard && state.wbMapCycle) startWallboardMapCycle(state.wbMapCycleSec || 20);
      });
      listEl.appendChild(row);
    });
  }

  function stopWallboardMapCycle() {
    if (wbMapCycleTimer) {
      clearInterval(wbMapCycleTimer);
      wbMapCycleTimer = null;
    }
    const btn = document.getElementById("btn-wb-mapcycle");
    if (btn) {
      btn.classList.remove("active");
      btn.textContent = window.LanMapI18n?.t?.("ui.wbRotateBtn", "🔁 Rotate Views") || "🔁 Rotate Views";
    }
  }

  function syncWallboardSiteOptions() {
    const wbSite = document.getElementById("wb-site-select");
    const filterSite = document.getElementById("filter-site");
    if (!wbSite || !filterSite) return;
    const prev = filterSite.value || "all";
    wbSite.innerHTML = filterSite.innerHTML;
    wbSite.value = prev;
    wbSite.style.display = wbSite.options.length > 1 ? "" : "none";
  }

  function applyWallboardView(viewId) {
    const viewSel = document.getElementById("wb-view-select");
    if (viewSel && [...viewSel.options].some(o => o.value === viewId)) viewSel.value = viewId;
    if (viewId !== "iso3d") {
      window.LanMapV50?.closeIsometricSlide?.();
    }
    if (viewId !== "auto-mon") {
      window.LanMapV55?.closeAutoMonitorSlide?.();
    }
    if (viewId === "auto-mon") {
      if (window.LanMapFlyby?.isActive?.()) window.LanMapFlyby.stop();
      window.LanMapV55?.openAutoMonitorSlide?.();
      updateWallboardSummary();
      return;
    }
    if (viewId === "iso3d") {
      if (window.LanMapFlyby?.isActive?.()) window.LanMapFlyby.stop();
      const curSite = document.getElementById("wb-site-select")?.value || document.getElementById("filter-site")?.value || "all";
      window.LanMapV50?.openIsometricSlide?.({ site: curSite });
      updateWallboardSummary();
      return;
    }
    if (viewId === "flyby") {
      app?.switchTab?.("map", { skipLoad: true });
      window.LanMapFlyby?.start?.();
      updateWallboardSummary();
      return;
    }
    if (window.LanMapFlyby?.isActive?.()) {
      window.LanMapFlyby.stop();
    }
    if (viewId === "lan") {
      app?.switchTab?.("map", { skipLoad: true });
      app?.setProtocolSubMap?.(null);
    } else if (viewId === "zigbee" || viewId === "matter") {
      app?.switchTab?.("map", { skipLoad: true });
      app?.setProtocolSubMap?.(viewId);
    } else if (viewId === "zigbee-tab") {
      app?.switchTab?.("zigbee");
    } else if (viewId === "stats" || viewId === "rack" || viewId === "ipam" || viewId === "table" || viewId === "audit" || viewId === "flows") {
      app?.switchTab?.(viewId);
    }
    updateWallboardSummary();
  }

  function startWallboardMapCycle(intervalSec = state.wbMapCycleSec || 20) {
    stopWallboardMapCycle();
    const sec = Math.max(5, Math.min(300, Number(intervalSec) || 20));
    wbMapIdx = 0;
    const stepMap = () => {
      if (!state.wallboard) {
        stopWallboardMapCycle();
        return;
      }
      const counts = app?.getProtocolCounts?.() || { zigbee: 0, matter: 0 };
      let seq = (state.wbRotation || [])
        .filter(x => x.enabled)
        .map(x => x.id)
        .filter(id => (id !== "zigbee" || counts.zigbee > 0) && (id !== "matter" || counts.matter > 0));
      if (!seq.length) {
        seq = ["lan"];
        if (counts.zigbee > 0) seq.push("zigbee");
        if (counts.matter > 0) seq.push("matter");
      }
      if (seq.length <= 1) {
        if (seq.length === 1) applyWallboardView(seq[0]);
        return;
      }
      wbMapIdx = (wbMapIdx + 1) % seq.length;
      applyWallboardView(seq[wbMapIdx]);
    };
    wbMapCycleTimer = setInterval(stepMap, sec * 1000);
    const btn = document.getElementById("btn-wb-mapcycle");
    if (btn) {
      btn.classList.add("active");
      btn.textContent = `🔁 ${window.LanMapI18n?.t?.("ui.mapsWord", "Views") || "Views"} (${sec}s)`;
    }
  }

  function stopWallboardTour() {
    if (wbTourTimer) {
      clearInterval(wbTourTimer);
      wbTourTimer = null;
    }
    const btn = document.getElementById("btn-wb-tour");
    if (btn) {
      btn.classList.remove("active");
      btn.textContent = window.LanMapI18n?.t?.("ui.autoTourBtn", "🔄 Auto-Tour") || "🔄 Auto-Tour";
    }
  }

  function startWallboardTour(intervalSec = 20) {
    stopWallboardTour();
    const nodes = app?.getData?.()?.nodes || [];
    const rooms = [...new Set(nodes.map((n) => String(n.room || "").trim()).filter((r) => r && r !== "Mobile"))].sort();
    wbTourRooms = ["all", ...rooms];
    wbTourIdx = 0;
    const stepTour = () => {
      if (!state.wallboard || !wbTourRooms.length) {
        stopWallboardTour();
        return;
      }
      wbTourIdx = (wbTourIdx + 1) % wbTourRooms.length;
      const r = wbTourRooms[wbTourIdx];
      if (r === "all") {
        app?.setIsolateRoom?.(false, { silent: true, skipFit: true });
        app?.setRoomFilter?.("all");
        app?.fitView?.();
      } else {
        app?.setIsolateRoom?.(true, { silent: true, skipFit: true });
        app?.setRoomFilter?.(r, { zoom: true });
      }
      updateWallboardSummary();
    };
    wbTourTimer = setInterval(stepTour, Math.max(5, intervalSec) * 1000);
    const btn = document.getElementById("btn-wb-tour");
    if (btn) {
      btn.classList.add("active");
      btn.textContent = (window.LanMapI18n?.t?.("ui.tourBtnActive", "🔄 Tour ({s}s)") || "🔄 Tour ({s}s)").replace("{s}", String(intervalSec));
    }
  }

  function syncWallboardHash(enabled) {
    try {
      const h = window.location.hash || "";
      if (enabled && !/^#(?:wallboard|kiosk)(?:\b|$)/i.test(h)) {
        window.history.replaceState(null, "", window.location.pathname + window.location.search + "#wallboard");
      } else if (!enabled && /^#(?:wallboard|kiosk)(?:\b|$)/i.test(h)) {
        window.history.replaceState(null, "", window.location.pathname + window.location.search);
      }
    } catch {}
  }

  function toggleWallboard(force) {
    const next = typeof force === "boolean" ? force : !state.wallboard;
    if (next && app?.getActiveTab?.() !== "map") {
      app?.switchTab?.("map");
    }
    state.wallboard = next;
    document.body.classList.toggle("wallboard-mode", next);
    syncWallboardHash(next);

    const wbBar = document.getElementById("wallboard-bar");
    if (wbBar) wbBar.classList.toggle("hidden", !next);

    const wbBtn = document.getElementById("btn-wallboard");
    if (wbBtn) wbBtn.classList.toggle("active", next);

    if (!next) {
      stopWallboardTour();
      stopWallboardMapCycle();
      window.LanMapV50?.closeIsometricSlide?.();
      window.LanMapV55?.closeAutoMonitorSlide?.();
      if (app?.getProtocolSubMap?.()) app?.setProtocolSubMap?.(null);
    }
    if (next) {
      syncWallboardSiteOptions();
      const params = parseWallboardUrlParams();
      if (params.site) {
        const fs = document.getElementById("filter-site");
        if (fs && [...fs.options].some(o => o.value === params.site)) {
          fs.value = params.site;
          fs.dispatchEvent(new Event("change"));
          syncWallboardSiteOptions();
        }
      }
      updateWallboardSummary();
      if (state.wbMapCycle) startWallboardMapCycle(state.wbMapCycleSec || 20);
      if (params.kiosk) setTimeout(() => window.LanMapV42?.toggleWallboardMode?.(true), 200);
    }
    setTimeout(() => {
      app?.fitView?.();
      renderMinimap();
    }, 60);
  }

  function bindToolbarAndKeyboard() {
    if (listenersBound) return;
    listenersBound = true;

    const lensEl = document.getElementById("viz-lens");
    if (lensEl) {
      lensEl.addEventListener("change", (e) => {
        const val = e.target.value;
        state.lens = VALID_LENS.has(val) ? val : "normal";
        savePref(PREF_KEYS.lens, state.lens);
        app?.render?.();
        renderMinimap();
      });
    }

    const routeEl = document.getElementById("viz-route");
    if (routeEl) {
      routeEl.addEventListener("change", (e) => {
        const val = e.target.value;
        state.route = VALID_ROUTE.has(val) ? val : "bezier";
        savePref(PREF_KEYS.route, state.route);
        app?.render?.();
      });
    }

    const compactBtn = document.getElementById("btn-compact");
    if (compactBtn) {
      compactBtn.addEventListener("click", () => {
        state.compact = !state.compact;
        savePref(PREF_KEYS.compact, state.compact);
        syncToolbarUi();
        app?.render?.();
        renderMinimap();
      });
    }

    const flowBtn = document.getElementById("btn-anim-flow");
    if (flowBtn) {
      flowBtn.addEventListener("click", () => {
        state.animFlow = !state.animFlow;
        savePref(PREF_KEYS.animFlow, state.animFlow);
        syncToolbarUi();
        app?.render?.();
      });
    }

    const mmBtn = document.getElementById("btn-minimap");
    if (mmBtn) {
      mmBtn.addEventListener("click", () => {
        state.minimap = !state.minimap;
        savePref(PREF_KEYS.minimap, state.minimap);
        syncToolbarUi();
        renderMinimap();
      });
    }

    const wbBtn = document.getElementById("btn-wallboard");
    if (wbBtn) {
      wbBtn.addEventListener("click", () => toggleWallboard());
    }

    const apBtn = document.getElementById("btn-ap-rings");
    if (apBtn) {
      apBtn.addEventListener("click", () => {
        state.apRings = !state.apRings;
        savePref(PREF_KEYS.apRings, state.apRings);
        syncToolbarUi();
        renderApCoverageRings();
      });
    }

    const exitWbBtn = document.getElementById("btn-exit-wallboard");
    if (exitWbBtn) {
      exitWbBtn.addEventListener("click", () => toggleWallboard(false));
    }
    document.getElementById("wb-site-select")?.addEventListener("change", (e) => {
      const val = e.target.value || "all";
      const fs = document.getElementById("filter-site");
      if (fs && fs.value !== val) {
        fs.value = val;
        fs.dispatchEvent(new Event("change"));
      }
      if (document.getElementById("v50-iso-slide")) {
        window.LanMapV50?.openIsometricSlide?.({ site: val });
      }
      updateWallboardSummary();
    });
    document.getElementById("wb-view-select")?.addEventListener("change", (e) => {
      applyWallboardView(e.target.value || "lan");
    });
    document.getElementById("btn-wb-kiosk")?.addEventListener("click", () => {
      window.LanMapV42?.toggleWallboardMode?.(true);
    });
    const tourWbBtn = document.getElementById("btn-wb-tour");
    if (tourWbBtn) {
      tourWbBtn.addEventListener("click", () => {
        if (wbTourTimer) stopWallboardTour();
        else startWallboardTour(20);
      });
    }
    const mapCycleBtn = document.getElementById("btn-wb-mapcycle");
    if (mapCycleBtn) {
      mapCycleBtn.addEventListener("click", () => {
        state.wbMapCycle = !wbMapCycleTimer;
        savePref(PREF_KEYS.wbMapCycle, state.wbMapCycle);
        syncToolbarUi();
        if (state.wbMapCycle) startWallboardMapCycle(state.wbMapCycleSec || 20);
        else stopWallboardMapCycle();
      });
    }
    document.getElementById("set-wb-mapcycle")?.addEventListener("change", (e) => {
      state.wbMapCycle = Boolean(e.target.checked);
      savePref(PREF_KEYS.wbMapCycle, state.wbMapCycle);
      if (state.wallboard) {
        if (state.wbMapCycle) startWallboardMapCycle(state.wbMapCycleSec || 20);
        else stopWallboardMapCycle();
      }
    });
    document.getElementById("set-wb-mapcycle-sec")?.addEventListener("change", (e) => {
      const v = Math.max(5, Math.min(300, parseInt(e.target.value || "20", 10) || 20));
      state.wbMapCycleSec = v;
      savePref(PREF_KEYS.wbMapCycleSec, v);
      if (state.wallboard && state.wbMapCycle) startWallboardMapCycle(v);
    });

    document.getElementById("btn-wifi-planner")?.addEventListener("click", () => openWifiPlanner());
    document.getElementById("btn-close-wifi-planner")?.addEventListener("click", () => {
      document.getElementById("wifi-planner-modal")?.classList.remove("open");
      const d = app?.getData?.();
      const fp = d?.meta?.floorplan;
      if (fp?.visible && fp?.url) {
        app?.render?.();
        renderApCoverageRings();
      }
    });
    document.getElementById("btn-wp-reset")?.addEventListener("click", () => {
      const d = app?.getData?.();
      if (!d) return;
      for (const n of (d.nodes || [])) {
        if (n.category === "router" || n.category === "ap") {
          delete n.fpX;
          delete n.fpY;
        }
      }
      app?.saveData?.(true);
      renderWifiPlanner();
    });

    const clearFocusBtn = document.getElementById("btn-clear-focus");
    if (clearFocusBtn) {
      clearFocusBtn.addEventListener("click", () => {
        setFocus(null);
        app?.renderInspector?.();
      });
    }

    const exportPngBtn = document.getElementById("btn-export-png");
    if (exportPngBtn) {
      exportPngBtn.addEventListener("click", () => exportPng());
    }

    bindMinimapInteraction();

    // Keep minimap viewport synced on canvas wheel/pan/zoom buttons
    const canvasWrap = app?.getCanvasWrap?.();
    if (canvasWrap) {
      canvasWrap.addEventListener("wheel", () => requestAnimationFrame(updateMinimapViewportRect), { passive: true });
      window.addEventListener("mousemove", () => {
        if (canvasWrap.classList.contains("panning")) {
          updateMinimapViewportRect();
        }
      });
      window.addEventListener("resize", () => {
        updateMinimapViewportRect();
      });
    }
    for (const zId of ["btn-zin", "btn-zout", "btn-fit"]) {
      const zEl = document.getElementById(zId);
      if (zEl) {
        zEl.addEventListener("click", () => requestAnimationFrame(updateMinimapViewportRect));
      }
    }

    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        if (state.wallboard) toggleWallboard(false);
        else if (state.focus) {
          setFocus(null);
          app?.renderInspector?.();
        }
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const tag = e.target?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || e.target?.isContentEditable) {
        return;
      }
      if (document.querySelector(".modal-backdrop.open")) return;
      if (e.key === "w" || e.key === "W") {
        e.preventDefault();
        toggleWallboard();
      }
    });

    window.addEventListener("hashchange", () => {
      const urlWb = wantsUrlWallboard();
      if (urlWb !== state.wallboard) toggleWallboard(urlWb);
    });
  }

  function init(appBridge) {
    app = appBridge;
    readPrefs();
    setLiveThroughput(state.wanMbps);
    syncToolbarUi();
    updateFocusBanner(null);

    const wbBar = document.getElementById("wallboard-bar");
    if (wbBar) wbBar.classList.toggle("hidden", !state.wallboard);

    bindToolbarAndKeyboard();
    const wbParams = parseWallboardUrlParams();
    if (wbParams.enabled) {
      toggleWallboard(true);
      if (wbParams.room) {
        app?.setIsolateRoom?.(true, { silent: true, skipFit: true });
        app?.setRoomFilter?.(wbParams.room, { zoom: true });
      }
      if (wbParams.cycleSec > 0) {
        startWallboardTour(wbParams.cycleSec);
      }
      if (wbParams.mapCycleSec > 0) {
        state.wbMapCycle = true;
        state.wbMapCycleSec = wbParams.mapCycleSec;
        syncToolbarUi();
        startWallboardMapCycle(wbParams.mapCycleSec);
      }
      setTimeout(() => {
        app?.fitView?.();
        renderMinimap();
      }, 150);
    }
    if (document.getElementById("nodes-layer")?.hasChildNodes()) {
      app?.render?.();
    }
    renderMinimap();
  }

  let wpSelectedApId = null;
  let wpFloorFilter = null;

  function renderWifiPlanner() {
    const svg = document.getElementById("wp-svg");
    const listEl = document.getElementById("wp-ap-list");
    const infoEl = document.getElementById("wp-scale-info");
    if (!svg || !app) return;

    const d = app.getData?.() || { meta: {}, nodes: [] };
    const nodeFlKey = (n) => [String(n?.building || "").trim(), String(n?.floor || "").trim()].filter(Boolean).join(" · ");
    const allFloors = [...new Set((d.nodes || []).map(nodeFlKey).filter(Boolean))].sort();
    if (wpFloorFilter === null) {
      const mainFl = app.getFloorFilter?.() || "all";
      wpFloorFilter = (mainFl !== "all" && allFloors.includes(mainFl)) ? mainFl : (allFloors[0] || "all");
    }
    if (wpFloorFilter !== "all" && !allFloors.includes(wpFloorFilter)) wpFloorFilter = "all";

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);

    // Inject / update multi-floor selector bar in Wi-Fi AP Planner
    if (listEl && listEl.parentElement) {
      let flBar = document.getElementById("wp-floor-bar");
      if (!flBar) {
        flBar = document.createElement("div");
        flBar.id = "wp-floor-bar";
        flBar.style.cssText = "display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;font-size:12px";
        listEl.parentElement.insertBefore(flBar, listEl);
      }
      if (allFloors.length > 0) {
        flBar.style.display = "flex";
        flBar.innerHTML = `<span class="hint" style="margin:0;font-weight:600">${escapeStr(t("ui.wpFloorLbl", "Floor / Building"))}:</span>
          <select id="wp-floor-sel" style="font-size:12px;min-width:170px">
            <option value="all" ${wpFloorFilter === "all" ? "selected" : ""}>${escapeStr(t("ui.wpAllFloors", "All Floors"))} (${allFloors.length})</option>
            ${allFloors.map(f => `<option value="${escapeStr(f)}" ${wpFloorFilter === f ? "selected" : ""}>${escapeStr(f)}</option>`).join("")}
          </select>`;
        flBar.querySelector("#wp-floor-sel")?.addEventListener("change", (ev) => {
          wpFloorFilter = ev.target.value || "all";
          renderWifiPlanner();
        });
      } else {
        flBar.style.display = "none";
      }
    }

    const fp = (wpFloorFilter !== "all" && d.meta?.floorplans && typeof d.meta.floorplans[wpFloorFilter] === "object")
      ? d.meta.floorplans[wpFloorFilter]
      : (d.meta?.floorplan || {});
    const fpW = Number(fp.width) > 0 ? Number(fp.width) : 986;
    const fpH = Number(fp.height) > 0 ? Number(fp.height) : 1176;
    svg.setAttribute("viewBox", `0 0 ${fpW} ${fpH}`);
    svg.innerHTML = "";

    const aps = (d.nodes || []).filter(n => n && (n.category === "router" || n.category === "ap") && (wpFloorFilter === "all" || nodeFlKey(n) === wpFloorFilter));
    if (listEl) {
      listEl.innerHTML = aps.length
        ? aps.map(ap => `<button type="button" class="btn xs wp-ap-chip${wpSelectedApId === ap.id ? " active" : ""}" data-apid="${escapeStr(ap.id)}">📡 ${escapeStr(ap.label || ap.id)}</button>`).join("")
        : `<span class="hint">${escapeStr(t("ui.wpNoAps", "No Router or Access Point nodes found in topology."))}</span>`;
      listEl.querySelectorAll(".wp-ap-chip").forEach(btn => {
        btn.addEventListener("click", () => {
          wpSelectedApId = btn.dataset.apid || null;
          renderWifiPlanner();
        });
      });
    }

    if (fp.url) {
      const img = document.createElementNS(SVG_NS, "image");
      img.setAttribute("x", "0");
      img.setAttribute("y", "0");
      img.setAttribute("width", String(fpW));
      img.setAttribute("height", String(fpH));
      img.setAttribute("opacity", "0.85");
      img.setAttribute("href", fp.url);
      img.style.pointerEvents = "none";
      svg.appendChild(img);
    } else {
      const bgTxt = document.createElementNS(SVG_NS, "text");
      bgTxt.setAttribute("x", String(fpW / 2));
      bgTxt.setAttribute("y", String(fpH / 2));
      bgTxt.setAttribute("text-anchor", "middle");
      bgTxt.setAttribute("fill", "#94a3b8");
      bgTxt.setAttribute("font-size", "16");
      bgTxt.textContent = t("ui.wpNoFp", "No floorplan uploaded yet — drag APs on grid or upload a floorplan in ⚙️ Settings");
      svg.appendChild(bgTxt);
    }

    const ppm = Number(d.meta?.pxPerMeter) || 0;
    const r5 = ppm > 0 ? Math.round(ppm * 10) : Math.round(Math.min(fpW, fpH) * 0.2);
    const r24 = ppm > 0 ? Math.round(ppm * 18) : Math.round(Math.min(fpW, fpH) * 0.34);
    if (infoEl) {
      infoEl.textContent = ppm > 0
        ? `${t("ui.wpCalibrated", "Calibrated")} (${ppm} px/m): 5 GHz = 10m, 2.4 GHz = 18m`
        : t("ui.wpDragHint", "Drag AP / Mesh markers onto the floorplan (use 📏 Calibrate Scale in Edit for exact meters)");
    }

    const walls = Array.isArray(d.meta?.walls) ? d.meta.walls : [];
    const fpX0 = Number(fp.x) || 0;
    const fpY0 = Number(fp.y) || 0;
    const fpSc = Math.max(0.05, Number(fp.scale) || 1);

    // Render calibrated walls mapped into floorplan local space if present
    for (const w of walls) {
      const lx1 = (Number(w.x1) - fpX0) / fpSc;
      const ly1 = (Number(w.y1) - fpY0) / fpSc;
      const lx2 = (Number(w.x2) - fpX0) / fpSc;
      const ly2 = (Number(w.y2) - fpY0) / fpSc;
      const wl = document.createElementNS(SVG_NS, "line");
      wl.setAttribute("x1", lx1);
      wl.setAttribute("y1", ly1);
      wl.setAttribute("x2", lx2);
      wl.setAttribute("y2", ly2);
      wl.setAttribute("class", `fp-wall fp-wall-${_wallMat(w)}`);
      svg.appendChild(wl);
    }

    // Coverage rings + draggable AP pins
    aps.forEach((ap, idx) => {
      if (ap.fpX == null || ap.fpY == null) {
        ap.fpX = Math.round(fpW * (0.28 + ((idx * 0.22) % 0.5)));
        ap.fpY = Math.round(fpH * (0.28 + (Math.floor(idx / 2) * 0.24) % 0.5));
      }
      const cx = Number(ap.fpX);
      const cy = Number(ap.fpY);

      const c24 = document.createElementNS(SVG_NS, "circle");
      c24.setAttribute("class", "ap-ring ap-ring-24");
      c24.setAttribute("cx", cx);
      c24.setAttribute("cy", cy);
      c24.setAttribute("r", String(r24));
      svg.appendChild(c24);

      const c5 = document.createElementNS(SVG_NS, "circle");
      c5.setAttribute("class", "ap-ring ap-ring-5");
      c5.setAttribute("cx", cx);
      c5.setAttribute("cy", cy);
      c5.setAttribute("r", String(r5));
      svg.appendChild(c5);

      const g = document.createElementNS(SVG_NS, "g");
      g.setAttribute("class", "wp-ap-marker");
      g.setAttribute("data-apid", ap.id);
      g.setAttribute("transform", `translate(${cx},${cy})`);
      g.style.cursor = "grab";

      const pin = document.createElementNS(SVG_NS, "circle");
      pin.setAttribute("r", "15");
      pin.setAttribute("fill", ap.category === "router" ? "#38bdf8" : "#2dd4bf");
      pin.setAttribute("stroke", wpSelectedApId === ap.id ? "#ffffff" : "#0f172a");
      pin.setAttribute("stroke-width", "3");

      const icon = document.createElementNS(SVG_NS, "text");
      icon.setAttribute("y", "5");
      icon.setAttribute("text-anchor", "middle");
      icon.setAttribute("font-size", "14");
      icon.textContent = "📡";

      const lbl = document.createElementNS(SVG_NS, "text");
      lbl.setAttribute("y", "29");
      lbl.setAttribute("text-anchor", "middle");
      lbl.setAttribute("fill", "#f8fafc");
      lbl.setAttribute("font-size", "12");
      lbl.setAttribute("font-weight", "700");
      lbl.setAttribute("paint-order", "stroke");
      lbl.setAttribute("stroke", "#0f172a");
      lbl.setAttribute("stroke-width", "3");
      lbl.textContent = ap.label || ap.id;

      g.appendChild(pin);
      g.appendChild(icon);
      g.appendChild(lbl);

      g.addEventListener("mousedown", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        wpSelectedApId = ap.id;
        const pt = svg.createSVGPoint();
        const toSvg = (cxClient, cyClient) => {
          pt.x = cxClient; pt.y = cyClient;
          return pt.matrixTransform(svg.getScreenCTM().inverse());
        };
        const onMove = (mv) => {
          const p = toSvg(mv.clientX, mv.clientY);
          ap.fpX = Math.max(0, Math.min(fpW, Math.round(p.x)));
          ap.fpY = Math.max(0, Math.min(fpH, Math.round(p.y)));
          if (fp.visible && fp.url) {
            const sc = Number(fp.scale) > 0 ? Number(fp.scale) : 1;
            ap.x = Math.round((Number(fp.x) || 0) + ap.fpX * sc);
            ap.y = Math.round((Number(fp.y) || 0) + ap.fpY * sc);
          }
          c24.setAttribute("cx", ap.fpX); c24.setAttribute("cy", ap.fpY);
          c5.setAttribute("cx", ap.fpX); c5.setAttribute("cy", ap.fpY);
          g.setAttribute("transform", `translate(${ap.fpX},${ap.fpY})`);
        };
        const onUp = () => {
          window.removeEventListener("mousemove", onMove);
          window.removeEventListener("mouseup", onUp);
          app?.saveData?.(true);
          try {
            const posMap = {};
            for (const a of aps) {
              if (a.fpX != null && a.fpY != null) posMap[a.id] = { fpX: a.fpX, fpY: a.fpY };
            }
            window.LanMapLive?.saveUiPreferences?.({ wifiPlannerPositions: posMap });
          } catch {}
          if (fp.visible && fp.url) {
            app?.render?.();
            renderApCoverageRings();
          }
          renderWifiPlanner();
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
      });

      svg.appendChild(g);
    });
  }

  function openWifiPlanner() {
    document.getElementById("wifi-planner-modal")?.classList.add("open");
    renderWifiPlanner();
  }

  window.LanMapViz = {
    init,
    getState,
    isCompact,
    computeLinkPath,
    getFocusSets,
    setFocus,
    computeBlastImpact,
    openNodeContextMenu,
    closeNodeContextMenu,
    styleLinkElement,
    styleNodeElement,
    renderMinimap,
    setLiveThroughput,
    renderInspectorExtrasHtml,
    bindInspectorExtras,
    exportPng,
    toggleWallboard,
    openWifiPlanner,
    renderWbRotationList
  };
})();
