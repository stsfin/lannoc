/* Z9 Control Center — How devices and links look on the map: colour views (Wi-Fi, speed, VLAN, battery), line shape, small cards, moving lines. */
(() => {
  "use strict";

  const app = () => window.LanMapApp;
  const nodeOnline = (n) => app()?.getNodeOnlineState?.(n) ?? n?.online;
  const getFocusSets = (data) => window.LanMapPathFocus?.sets?.(data) || null;
  const VALID_LENS = ["normal", "wifi", "speed", "vlan", "battery"];
  const VALID_ROUTE = ["bezier", "ortho", "straight"];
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

  const read = (name, valid, fb) => {
    try { const v = localStorage.getItem(name); return valid.includes(v) ? v : fb; } catch (_) { return fb; }
  };
  const save = (name, value) => { try { localStorage.setItem(name, String(value)); } catch (_) { /* no storage: it lasts until the page is closed */ } };
  const KEYS = { compact: "lanmap_viz_compact_v1", animFlow: "lanmap_viz_anim_flow_v1", lens: "lanmap_viz_lens_v1", route: "lanmap_viz_route_v1" };
  const state = {
    compact: read(KEYS.compact, ["true", "false"], "false") === "true",
    animFlow: read(KEYS.animFlow, ["true", "false"], "false") === "true",
    lens: read(KEYS.lens, VALID_LENS, "normal"),
    route: read(KEYS.route, VALID_ROUTE, "bezier"),
    wanMbps: 0,
  };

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
    window.LanMapWallboardMode?.summary?.();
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
    const data = app()?.getData?.();
    const isPortHighlight = window.LanMapPatchPanel?.isHighlighted?.(link);

    pathEl.classList.remove("flow-anim", "focus-hit");

    if (state.lens === "wifi") {
      if (link.type === "wifi") {
        const rssi = getLinkWifiRssi(link, a, b);
        const rm = rssi !== null ? app()?.rssiMeta?.(rssi) : null;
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
    const data = app()?.getData?.();
    const links = data?.links || [];
    const isOffline = nodeOnline(node) === false;

    if (state.compact) gEl.classList.add("compact");
    else gEl.classList.remove("compact");

    if (state.lens === "wifi") {
      const hasRssi = Boolean(node.wifi && typeof node.wifi.rssi === "number");
      const hasWifiLink = links.some(l => l.type === "wifi" && (l.from === node.id || l.to === node.id));
      const isApOrRouter = ["router", "ap"].includes(node.category) || Boolean(node.aimesh);
      if (hasRssi && !isOffline) {
        const rm = app()?.rssiMeta?.(node.wifi.rssi);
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
      const hasBatt = Number.isFinite(node.batteryPct);
      if (isOffline) {
        rectEl.setAttribute("stroke", "#ef4444");
        barEl.setAttribute("fill", "#ef4444");
      } else if (hasBatt) {
        const bCol = node.batteryPct <= 15 ? "#ef4444" : (node.batteryPct <= 30 ? "#fbbf24" : "#34d399");
        rectEl.setAttribute("stroke", bCol);
        barEl.setAttribute("fill", bCol);
      } else {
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

  function bindToolbar() {
    const redraw = () => { app()?.render?.(); window.LanMapMinimap?.draw?.(); };
    const select = (id, name, valid) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.value = state[name];
      el.addEventListener("change", () => {
        state[name] = valid.includes(el.value) ? el.value : valid[0];
        save(KEYS[name], state[name]);
        redraw();
      });
    };
    const button = (id, name) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.classList.toggle("active", state[name]);
      el.addEventListener("click", () => {
        state[name] = !state[name];
        save(KEYS[name], state[name]);
        el.classList.toggle("active", state[name]);
        redraw();
      });
    };
    select("viz-lens", "lens", VALID_LENS);
    select("viz-route", "route", VALID_ROUTE);
    button("btn-compact", "compact");
    button("btn-anim-flow", "animFlow");
  }

  bindToolbar();
  setLiveThroughput(0);

  window.LanMapLook = {
    isCompact: () => state.compact, isMoving: () => state.animFlow, wanMbps: () => state.wanMbps, setLiveThroughput,
    linkPath: computeLinkPath, styleLink: styleLinkElement, styleNode: styleNodeElement, SPEED_COLORS, nodeOnline,
  };
})();

/* Z9 Control Center — The way of a device to the internet, and what goes down with it: marks on the map, the bar above it and the right-click menu. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const app = () => window.LanMapApp;
  let focus = null;  // { mode: "trace" | "blast", nodeId }
  let frameFocusCache = null;
  let frameFocusPendingClear = false;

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
    if (!focus || !data || !Array.isArray(data.nodes) || !Array.isArray(data.links)) {
      return null;
    }
    const { mode, nodeId } = focus;
    const rootNode = data.nodes.find(n => n.id === nodeId);
    if (!rootNode) {
      focus = null;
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
    if (!focus) return null;
    const d = data || app()?.getData?.();
    if (!d) return null;
    if (
      frameFocusCache &&
      frameFocusCache.data === d &&
      frameFocusCache.mode === focus.mode &&
      frameFocusCache.nodeId === focus.nodeId
    ) {
      return frameFocusCache.result;
    }
    const result = computeFocusSetsInternal(d);
    frameFocusCache = {
      data: d,
      mode: focus?.mode,
      nodeId: focus?.nodeId,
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
    const portWord = t("portWord", "Port");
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
    const chips = shown.map(v => `<span class="focus-impact-chip ${chipClass || ""}">${esc(v)}</span>`).join("")
      + (extra > 0 ? `<span class="focus-impact-chip ${chipClass || ""}" title="${esc(items.slice(maxShow).join(", "))}">+${extra}</span>` : "");
    return `<span class="focus-impact-group"><span class="focus-impact-label">${esc(label)} (${total || items.length}):</span>${chips}</span>`;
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

    const data = app()?.getData?.();
    const rootNode = data?.nodes?.find(n => n.id === sets.rootId);
    const label = rootNode?.label || sets.rootId;

    if (sets.mode === "trace") {
      const { wanNode, gwNode } = findWanAndGateway(data?.nodes || []);
      const reachedWan =
        (wanNode && sets.nodeIds.has(wanNode.id)) ||
        (gwNode && sets.nodeIds.has(gwNode.id));
      textEl.textContent = reachedWan
        ? t("traceWanBanner", "🧭 Trace to WAN: {label} ({nodes} nodes · {hops} hops)")
            .replace("{label}", label)
            .replace("{nodes}", String(sets.nodeIds.size))
            .replace("{hops}", String(sets.linkIds.size))
        : t("traceWanNoPath", "🧭 Trace to WAN: {label} (no path to WAN/router)").replace("{label}", label);
      banner.classList.remove("has-details");
      if (detailsEl) { detailsEl.innerHTML = ""; detailsEl.classList.add("hidden"); }
    } else {
      if (window.LanMapCustomers && !window.LanMapCustomers.loaded?.()) {
        window.LanMapCustomers.list?.().then(() => {
          if (focus?.mode === "blast") updateFocusBanner(getFocusSets());
        }).catch(() => {});
      }
      const impact = computeBlastImpact(data, sets);
      const svcPart = impact.serviceCount > 0 ? ` · ${impact.serviceCount} ${t("v27BlastServicesAffected", "service(s) affected")}` : "";
      textEl.textContent = t("blastRadiusBanner", "💥 Blast Radius: {label} → {affected} downstream device(s) ({links} links)")
        .replace("{label}", label)
        .replace("{affected}", String(impact.affectedCount))
        .replace("{links}", String(impact.linkCount)) + svcPart;
      if (detailsEl) {
        const groups = [
          _renderImpactGroupHtml(t("blastImpactVlans", "Affected VLANs"), impact.vlans, "vlan"),
          _renderImpactGroupHtml(t("blastImpactServices", "Affected services"), impact.services, "", impact.serviceCount),
          _renderImpactGroupHtml(t("blastImpactCustomers", "Affected customers"), impact.customers, "customer"),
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
    const isBlastHere = focus?.mode === "blast" && focus.nodeId === node.id;
    const isTraceHere = focus?.mode === "trace" && focus.nodeId === node.id;
    const menu = document.createElement("div");
    menu.id = "map-node-ctx-menu";
    menu.className = "map-node-ctx-menu";
    menu.setAttribute("role", "menu");
    menu.innerHTML = `
      <div class="map-node-ctx-header">${esc(node.label || node.id)}</div>
      <button type="button" class="map-node-ctx-item danger" data-ctx-action="blast" role="menuitem">
        <span>💥</span><span>${esc(isBlastHere ? t("blastCtxClearOutage", "Clear outage simulation") : t("blastCtxSimulateOutage", "Simulate outage"))}</span>
      </button>
      <button type="button" class="map-node-ctx-item" data-ctx-action="trace" role="menuitem">
        <span>🧭</span><span>${esc(isTraceHere ? t("blastCtxClearTrace", "Clear trace to WAN") : t("traceToWanBtn", "🧭 Trace to WAN").replace(/^🧭\s*/u, ""))}</span>
      </button>
      <button type="button" class="map-node-ctx-item" data-ctx-action="inspect" role="menuitem">
        <span>ⓘ</span><span>${esc(t("blastCtxInspectDevice", "Open device details"))}</span>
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
      app()?.setSelected?.({ kind: "node", id: node.id });
      if (action === "blast") {
        setFocus(isBlastHere ? null : "blast", node.id);
      } else if (action === "trace") {
        setFocus(isTraceHere ? null : "trace", node.id);
      } else {
        app()?.render?.();
      }
      app()?.renderInspector?.();
    });
  }

  function setFocus(mode, nodeId) {
    frameFocusCache = null;
    focus = mode && nodeId ? { mode: mode === "blast" ? "blast" : "trace", nodeId } : null;
    updateFocusBanner(getFocusSets());
    app()?.render?.();
    window.LanMapMinimap?.draw?.();
  }

  function clearFocus() {
    setFocus(null);
    app()?.renderInspector?.();
  }

  // The two buttons in the panel of a device.
  function buttonsHtml(node) {
    const isOn = (mode) => focus?.mode === mode && focus.nodeId === node.id;
    return `
      <div class="field">
        <label>${esc(t("pathDepFocus", "Path & Dependency Focus"))}</label>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs ${isOn("trace") ? "active" : ""}" id="btn-trace-wan" style="flex:1">${esc(t("traceToWanBtn", "🧭 Trace to WAN"))}</button>
          <button type="button" class="btn xs ${isOn("blast") ? "active" : ""}" id="btn-blast-radius" style="flex:1">${esc(t("blastRadiusBtn", "💥 Blast Radius"))}</button>
        </div>
      </div>
    `;
  }

  function bindButtons(container, node) {
    for (const [sel, mode] of [["#btn-trace-wan", "trace"], ["#btn-blast-radius", "blast"]]) {
      container?.querySelector(sel)?.addEventListener("click", () => {
        setFocus(focus?.mode === mode && focus.nodeId === node.id ? null : mode, node.id);
        app()?.renderInspector?.();
      });
    }
  }

  document.getElementById("btn-clear-focus")?.addEventListener("click", clearFocus);
  // Before the windows get the key: an Escape that closes one of them does not also clear the marks.
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !focus || _ctxMenuEl || document.body.classList.contains("wallboard-mode")) return;
    if (document.querySelector(".modal-backdrop.open, .lmui-backdrop, .modal-card") || app()?.getActiveTab?.() !== "map") return;
    clearFocus();
  }, true);
  const redrawBanner = () => { frameFocusCache = null; updateFocusBanner(getFocusSets()); };
  window.addEventListener("lanmap:map-loaded", redrawBanner);
  window.addEventListener("lanmap:langchange", redrawBanner);
  updateFocusBanner(null);

  window.LanMapPathFocus = { sets: getFocusSets, set: setFocus, impact: computeBlastImpact, buttonsHtml, bindButtons, openMenu: openNodeContextMenu };
})();

/* Z9 Control Center — The ports of a switch or router in the device panel: what is plugged in where, and the VLANs of a port. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { SPEED_COLORS } = window.LanMapLook;
  const app = () => window.LanMapApp;
  let selectedPort = null;     // { nodeId, port }
  let highlightedLink = null;  // { nodeId, linkId }

  const isHighlighted = (link) => {
    const sel = app()?.getSelected?.();
    return Boolean(highlightedLink) && highlightedLink.linkId === link.id && sel?.kind === "node" && sel.id === highlightedLink.nodeId;
  };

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
    const data = app()?.getData?.();
    const links = (data?.links || []).filter((l) => app().isPhysicalPortLink(l, node));
    const stats = app()?.getSwitchPortStats?.(node) || { used: links.length, capacity: Math.max(links.length, 5) };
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
    return app()?.getNode?.(peerId)?.label || peerId || "?";
  }

  function hwSpeedColor(spd) {
    const s = String(spd || "").toUpperCase();
    if (s.includes("10G")) return SPEED_COLORS["10gbe"];
    if (s.includes("2.5G") || s.includes("5G")) return SPEED_COLORS["2.5gbe"];
    return s.includes("1G") ? "#22c55e" : "#f59e0b";
  }

  const hwText = (hw) => (hw.up ? `${t("upUpper", "UP")} ${hw.speed || ""}${hw.poeWatts ? ` · PoE ${hw.poeWatts} W` : ""}` : (hw.speed || t("downWord", "Down")));

  function portHtml(node, model, idx) {
    const portNum = idx + 1;
    const portWord = t("portWord", "Port");
    const slot = model.slots[idx];
    const link = slot?.link || null;
    const hw = model.hwPorts?.[idx] || null;
    const isSfp = model.sfpFlags[idx] || link?.type === "optical" || Boolean(hw?.sfp);
    const color = link ? (SPEED_COLORS[link.type] || "#38bdf8") : (hw?.up ? hwSpeedColor(hw.speed) : "");
    const sfp = isSfp ? " (SFP)" : "";
    const hwLabel = hw ? `${hw.name || `${portWord} ${portNum}`}: ${hwText(hw)}` : "";
    const tip = link
      ? `${portWord} ${portNum}${sfp}: ${getPeerLabel(node.id, link)} · ${link.label || link.type}${hwLabel ? ` · ${hwLabel}` : ""}${slot.pinned ? t("assignedBracket", " [Assigned]") : t("autoBracket", " [Auto]")}`
      : (hwLabel ? `${hwLabel}${sfp}${t("clickAssignLink", " — click to assign link")}` : `${portWord} ${portNum}${sfp}: ${t("freeClickAssign", "Free — click to assign")}`);
    const cls = ["patch-port", color ? "used" : "free", isSfp ? "sfp" : "", selectedPort?.nodeId === node.id && selectedPort.port === portNum ? "selected-port" : ""].filter(Boolean).join(" ");
    const tag = isSfp ? "SFP" : (link?.type === "poe" ? "PoE" : (hw?.up && hw.speed ? hw.speed : ""));
    return `<button type="button" class="${cls}" data-port="${portNum}" title="${esc(tip)}" ${color ? `style="--port-color:${color}"` : ""}>
      <span>${portNum}</span>
      ${tag ? `<span class="patch-port-tag">${esc(tag)}</span>` : ""}
    </button>`;
  }

  // Below the ports: what the picked port is linked to and which VLANs it carries.
  function pickedPortHtml(node, model) {
    const port = selectedPort?.nodeId === node.id ? selectedPort.port : 0;
    if (!port || port > model.capacity) return "";
    const off = app()?.isReadOnly?.() ? "disabled" : "";
    const slot = model.slots[port - 1];
    const link = slot?.link || null;
    const hw = model.hwPorts?.[port - 1] || null;
    const options = model.links.map((l) => {
      const at = l.from === node.id ? l.srcPort : l.dstPort;
      return `<option value="${esc(l.id)}" ${link?.id === l.id ? "selected" : ""}>${esc(getPeerLabel(node.id, l))} (${esc(l.label || l.type)})${at ? ` [P${esc(at)}]` : ""}</option>`;
    }).join("");
    const vlan = node.portVlans?.[String(port)] || {};
    return `
      <div class="patch-assign-box">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
          <strong>${esc(hw?.name || `${t("portWord", "Port")} ${port}`)}${model.sfpFlags[port - 1] ? " (SFP)" : ""}${hw ? esc(` · ${hwText(hw)}`) : ""}</strong>
          <span style="color:var(--muted);font-size:10.5px">${esc(link
            ? `${getPeerLabel(node.id, link)} · ${slot.pinned ? t("assignedWord", "Assigned") : t("autoWord", "Auto")}`
            : t("emptySlot", "Empty slot"))}</span>
        </div>
        <div class="patch-assign-row">
          <select id="patch-port-link-sel" ${off}>
            <option value="">${esc(t("freeUnassignPort", "— Free / Unassign Port —"))}</option>
            ${options}
          </select>
          ${link ? `<button type="button" class="btn xs" id="btn-patch-open-link" title="${esc(t("openLinkInspector", "Open link in Inspector"))}">${esc(t("editBtn", "🔗 Edit"))}</button>` : ""}
        </div>
        <div class="patch-assign-row" style="margin-top:6px;gap:6px">
          <select id="patch-port-vlan-mode" style="max-width:110px" ${off}>
            <option value="access">${esc(t("portAccessOpt", "Access"))}</option>
            <option value="trunk" ${vlan.mode === "trunk" ? "selected" : ""}>${esc(t("portTrunkOpt", "Trunk"))}</option>
          </select>
          <input id="patch-port-vlan-id" type="text" value="${esc(vlan.vlan || "")}" placeholder="${esc(t("portVlanPh", "VLAN ID (e.g. 10 or 1,10,20)"))}" style="flex:1;min-width:90px" ${off} />
        </div>
      </div>
    `;
  }

  function uplinkHtml(links) {
    const gbps = (type) => (type === "10gbe" || type === "optical") ? 10 : (type === "2.5gbe" ? 2.5 : (type === "wifi" ? 0.5 : 1));
    const speeds = links.map((l) => gbps(l.type));
    const up = speeds.length ? Math.max(...speeds) : 1;
    const down = Math.max(0, speeds.reduce((a, b) => a + b, 0) - up);
    const ratio = down / up;
    return `<div class="kv-box"><div class="kv-row"><span>${esc(t("textMap.Uplink Oversubscription", "Uplink Oversubscription"))}</span><span style="font-weight:600;color:${ratio > 2 ? "var(--amber)" : "var(--green)"}">${down.toFixed(1)}G / ${up.toFixed(1)}G (${ratio.toFixed(1)}×)</span></div></div>`;
  }

  function panelHtml(node) {
    if (!node || !["switch", "unmanaged_switch", "router", "ap", "modem"].includes(node.category)) return "";
    const model = buildSwitchPatchModel(node);
    const pinned = model.slots.filter((s) => s?.pinned).length;
    const free = model.capacity - model.links.length;
    return `
      ${uplinkHtml(model.links)}
      <div class="field">
        <label>${esc(t("switchPatchPanel", "Switch Patch Panel"))} (${model.links.length}/${model.capacity} ${esc(t("linksWord", "links"))}${pinned ? ` · ${pinned} ${esc(t("pinnedWord", "pinned"))}` : ""})</label>
        <div class="patch-panel">
          <div class="patch-head">
            <span>${esc(t("patchClickHint", "Click any port to highlight or assign link"))}</span>
            <span>${free > 0 ? `${free} ${esc(t("freeLower", "free"))}` : esc(t("fullWord", "Full"))}</span>
          </div>
          <div class="patch-strip">${model.slots.map((_, idx) => portHtml(node, model, idx)).join("")}</div>
          ${pickedPortHtml(node, model)}
          ${model.overflow.length ? `<div class="hint" style="color:var(--amber)">${esc(t("patchOverflow", "⚠ {n} connected link(s) exceed {cap}-port capacity.", { n: model.overflow.length, cap: model.capacity }))}</div>` : ""}
        </div>
      </div>
    `;
  }

  // Changes the device as it is on the map now: the panel may still show an older copy of it.
  function change(nodeId, fn) {
    const node = app()?.getNode?.(nodeId);
    if (!node || app().isReadOnly()) return;
    window.LanMapUndo.push(t("editDevice", "Edit Device"));
    fn(node);
    app().saveData();
    app().render();
    app().renderInspector();
  }

  function assignLink(nodeId, port, linkId) {
    change(nodeId, () => {
      const links = app().getData().links.filter((l) => l.from === nodeId || l.to === nodeId);
      const side = (l) => (l.from === nodeId ? "srcPort" : "dstPort");
      for (const l of links) if (Number(l[side(l)]) === port) delete l[side(l)];
      const target = links.find((l) => l.id === linkId);
      if (target) target[side(target)] = port;
      highlightedLink = target ? { nodeId, linkId } : null;
    });
  }

  function bindPanel(container, node) {
    if (!container || !node) return;
    if (highlightedLink?.nodeId !== node.id) highlightedLink = null;
    if (selectedPort?.nodeId !== node.id) selectedPort = null;
    const ports = container.querySelectorAll(".patch-port[data-port]");
    if (!ports.length) return;
    const model = buildSwitchPatchModel(node);
    const linkAt = (port) => model.slots[port - 1]?.link || null;
    ports.forEach((btn) => btn.addEventListener("click", () => {
      const port = Number(btn.dataset.port);
      selectedPort = { nodeId: node.id, port };
      highlightedLink = linkAt(port) ? { nodeId: node.id, linkId: linkAt(port).id } : null;
      app().render();
      app().renderInspector();
    }));
    if (!selectedPort) return;
    const { port } = selectedPort;
    container.querySelector("#patch-port-link-sel")?.addEventListener("change", (e) => assignLink(node.id, port, e.target.value));
    container.querySelector("#btn-patch-open-link")?.addEventListener("click", () => {
      const link = linkAt(port);
      if (!link) return;
      highlightedLink = null;
      selectedPort = null;
      app().setSelected({ kind: "link", id: link.id });
      app().render();
      app().renderInspector();
    });
    const mode = container.querySelector("#patch-port-vlan-mode");
    const ids = container.querySelector("#patch-port-vlan-id");
    const saveVlan = () => {
      const vlan = ids.value.trim();
      const old = app()?.getNode?.(node.id)?.portVlans?.[String(port)];
      if ((old?.vlan || "") === vlan && (!vlan || old.mode === mode.value)) return;
      change(node.id, (now) => {
        now.portVlans = Object.assign({}, now.portVlans);
        if (vlan) now.portVlans[String(port)] = { mode: mode.value === "trunk" ? "trunk" : "access", vlan };
        else delete now.portVlans[String(port)];
      });
    };
    mode?.addEventListener("change", saveVlan);
    ids?.addEventListener("change", saveVlan);
  }

  window.LanMapPatchPanel = { html: panelHtml, bind: bindPanel, isHighlighted };
})();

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

/* Z9 Control Center — The small map in the corner: the whole network, and the part of it the window shows. */
(() => {
  "use strict";

  const { SPEED_COLORS, nodeOnline } = window.LanMapLook;
  const MINIMAP_KEY = "lanmap_viz_minimap_v1";
  const MINIMAP_W = 210;
  const MINIMAP_H = 140;
  const MINIMAP_PAD = 8;
  const byId = (id) => document.getElementById(id);
  const app = () => window.LanMapApp;
  const getFocusSets = (data) => window.LanMapPathFocus?.sets?.(data) || null;
  let shown = true;
  try { shown = localStorage.getItem(MINIMAP_KEY) !== "false"; } catch (_) { /* no storage */ }
  let minimapTransform = null; // { scale, offsetX, offsetY }

  function updateMinimapViewportRect() {
    const mmSvg = document.getElementById("minimap-svg");
    const canvasWrap = app()?.getCanvasWrap?.();
    const view = app()?.getView?.();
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

  function renderMinimap() {
    window.LanMapWifiCoverage?.draw?.();
    window.LanMapWallboardMode?.summary?.();
    const mmBox = document.getElementById("minimap-box");
    const mmSvg = document.getElementById("minimap-svg");
    if (mmBox) mmBox.classList.toggle("hidden", !shown);
    if (!shown || !mmSvg || !app()) return;

    const data = app().getData?.();
    const allNodes = data?.nodes || [];
    const links = data?.links || [];
    let showZbInline = false;
    try { showZbInline = localStorage.getItem("lanmap_show_zigbee_inline_v1") === "true"; } catch {}
    const protocolSubMap = app().getProtocolSubMap?.() || null;
    const isZbChild = (n) => app().isZigbeeChildNode(n);
    const nodes = allNodes.filter(n => {
      if (protocolSubMap) {
        const kind = app().getNodeProtocolKind(n);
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

    const { w: cardW, h: cardH } = app().getCardSize();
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

    const nodeById = new Map(nodes.map(n => [n.id, n]));
    const focusSets = getFocusSets(data);
    const sel = app().getSelected?.();

    const linkParts = [];
    for (const l of links) {
      const a = nodeById.get(l.from);
      const b = nodeById.get(l.to);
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

    let grab = { x: 0, y: 0 };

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
      const canvasWrap = app()?.getCanvasWrap?.();
      const view = app()?.getView?.();
      if (!canvasWrap || !view) return;
      const rect = canvasWrap.getBoundingClientRect();
      const next = {
        x: rect.width / 2 - worldCX * view.scale,
        y: rect.height / 2 - worldCY * view.scale,
        scale: view.scale
      };
      app().setView?.(next);
      app().applyTransform?.();
      updateMinimapViewportRect();
    }

    mmSvg.style.touchAction = "none";
    mmSvg.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || !minimapTransform || !app()) return;
      e.preventDefault();
      e.stopPropagation();
      const { wx, wy } = clientToWorld(e.clientX, e.clientY);
      const rect = app().getCanvasWrap().getBoundingClientRect();
      const view = app().getView();
      grab = { x: 0, y: 0 };
      // Inside the frame it is dragged from where it was taken, elsewhere the map jumps there first.
      if (e.target.classList?.contains("minimap-vp")) grab = { x: wx - (rect.width / 2 - view.x) / view.scale, y: wy - (rect.height / 2 - view.y) / view.scale };
      else panMainToWorldCenter(wx, wy);
      const onMove = (ev) => {
        if (!minimapTransform) return;
        const pos = clientToWorld(ev.clientX, ev.clientY);
        panMainToWorldCenter(pos.wx - grab.x, pos.wy - grab.y);
      };
      const onUp = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
        window.removeEventListener("pointercancel", onUp);
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
      window.addEventListener("pointercancel", onUp);
    });
  }

  const btn = byId("btn-minimap");
  btn?.classList.toggle("active", shown);
  btn?.addEventListener("click", () => {
    shown = !shown;
    try { localStorage.setItem(MINIMAP_KEY, String(shown)); } catch (_) { /* no storage: it lasts until the page is closed */ }
    btn.classList.toggle("active", shown);
    renderMinimap();
  });
  bindMinimapInteraction();

  // The frame follows the map when it is moved or zoomed.
  const follow = () => requestAnimationFrame(updateMinimapViewportRect);
  const wrap = byId("canvas-wrap");
  wrap?.addEventListener("wheel", follow, { passive: true });
  window.addEventListener("mousemove", () => { if (wrap?.classList.contains("panning")) updateMinimapViewportRect(); });
  window.addEventListener("resize", follow);
  for (const id of ["btn-zin", "btn-zout", "btn-fit"]) byId(id)?.addEventListener("click", follow);

  window.LanMapMinimap = { draw: renderMinimap };
})();

/* Z9 Control Center — The map as a picture: SVG and PNG. */
(() => {
  "use strict";

  const { t, press, saveFile, authHeaders } = window.LanMapCore;
  const SVG_NS = "http://www.w3.org/2000/svg";
  const XLINK_NS = "http://www.w3.org/1999/xlink";
  const app = () => window.LanMapApp;

  // A saved picture cannot load anything by itself, so the floor plan and the icons go into it.
  async function embedPictures(svg) {
    await Promise.all([...svg.querySelectorAll("image")].map(async (img) => {
      const url = img.getAttribute("href") || img.getAttributeNS(XLINK_NS, "href") || "";
      if (url.startsWith("data:")) return;
      try {
        const r = await fetch(url, { headers: authHeaders() });
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const blob = await r.blob();
        const data = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(reader.result);
          reader.onerror = () => reject(reader.error);
          reader.readAsDataURL(blob);
        });
        img.setAttribute("href", data);
        img.setAttributeNS(XLINK_NS, "xlink:href", data);
      } catch (_) {
        img.remove();  // a missing icon is no reason to export nothing
      }
    }));
  }

  // null when there is nothing on the map.
  async function mapSvg() {
    const svg = app()?.getData?.()?.nodes?.length ? app().buildExportSvgNode() : null;
    if (!svg) {
      app()?.flashBanner?.(t("nothingToExport", "Nothing on the map to export"), 3500);
      return null;
    }
    await embedPictures(svg);
    return svg;
  }

  async function exportSvg() {
    const svg = await mapSvg();
    if (!svg) return;
    saveFile("lan-network-map.svg", new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml;charset=utf-8" }));
    app().flashBanner("🖼 lan-network-map.svg", 3500);
  }

  const failed = (why) => { app()?.flashBanner?.(`${t("pngExportFailed", "⚠ PNG export failed")}${why ? `: ${why}` : ""}`, 5000); };

  async function exportPng() {
    const svg = await mapSvg();
    if (!svg) return;
    const w = parseFloat(svg.getAttribute("width")) || 1200;
    const h = parseFloat(svg.getAttribute("height")) || 800;
    const MAX_DIM = 6144;
    const scale = Math.min(2, MAX_DIM / w, MAX_DIM / h);
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(w * scale));
    canvas.height = Math.max(1, Math.round(h * scale));

    // The picture has no style sheet of the page: the colours of the theme go along.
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

    svg.insertBefore(extraStyle, svg.firstChild);

    const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml;charset=utf-8" }));
    try {
      const img = new Image();
      await new Promise((resolve, reject) => {
        img.onload = resolve;
        img.onerror = () => reject(new Error(t("svgToPngFail", "⚠ Failed to render SVG into PNG image")));
        img.src = url;
      });
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = v("--bg", "#121214");
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      const png = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
      if (!png) return failed();
      saveFile("lan-network-map.png", png);
      app().flashBanner(t("exportedPng", "📸 Exported lan-network-map.png ({w}×{h})", { w: canvas.width, h: canvas.height }), 4000);
    } catch (err) {
      failed(err?.message || err);
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  press(document.getElementById("btn-export-png"), exportPng);
  press(document.getElementById("btn-export-svg"), exportSvg);
})();

/* Z9 Control Center — The views of the wallboard: showing one, changing them by the clock, and the list with their order in Settings. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);
  const app = () => window.LanMapApp;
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

  const KEYS = { on: "lanmap_viz_wb_mapcycle_v1", sec: "lanmap_viz_wb_mapcycle_sec_v1", rotation: "lanmap_viz_wb_rotation_v1" };
  const state = { wbMapCycle: false, wbMapCycleSec: 20, wbRotation: DEFAULT_WB_ROTATION.map((x) => ({ ...x })) };
  let wbMapCycleTimer = null;
  let wbMapIdx = 0;
  let wbShown = "";  // the view on the screen

  const savePref = (key, val) => { try { localStorage.setItem(key, String(val)); } catch (_) { /* no storage: it lasts until the page is closed */ } };
  const secondsOf = (v) => Math.max(5, Math.min(300, parseInt(v, 10) || 20));
  const restart = () => { if (window.LanMapWallboardMode.isOn() && state.wbMapCycle) startWallboardMapCycle(); };

  function readPrefs() {
    try {
      state.wbMapCycle = localStorage.getItem(KEYS.on) === "true";
      state.wbMapCycleSec = secondsOf(localStorage.getItem(KEYS.sec));
      const saved = JSON.parse(localStorage.getItem(KEYS.rotation) || "[]");
      if (!Array.isArray(saved) || !saved.length) return;
      const known = new Set(DEFAULT_WB_ROTATION.map((x) => x.id));
      const list = saved.filter((x, i) => known.has(x?.id) && saved.findIndex((y) => y?.id === x.id) === i).map((x) => ({ id: x.id, enabled: Boolean(x.enabled) }));
      state.wbRotation = [...list, ...DEFAULT_WB_ROTATION.filter((x) => !list.some((y) => y.id === x.id)).map((x) => ({ ...x }))];
    } catch (_) { /* no storage, or not ours: the default order */ }
  }

  function wbViewLabel(id) {
    switch (id) {
      case "lan": return t("wbViewLan", "🗺️ Main LAN Map");
      case "iso3d": return t("wbViewIso3d", "🧊 Isometric 3D Floor");
      case "zigbee": return t("wbViewZigbee", "📡 Zigbee Sub-Map");
      case "matter": return t("wbViewMatter", "🔷 Matter Sub-Map");
      case "stats": return t("wbViewStats", "📊 Live Stats");
      case "rack": return t("wbViewRack", "🗄️ Rack View");
      case "ipam": return t("wbViewIpam", "🔢 IPAM Subnet Grid");
      case "table": return t("wbViewTable", "📋 Inventory Table");
      case "zigbee-tab": return t("wbViewSmartHome", "🏠 Smart Home Devices");
      case "flyby": return t("wbViewFlyby", "🛸 3D Flyby");
      default: return id;
    }
  }

  function saveWbRotation() {
    savePref(KEYS.rotation, JSON.stringify(state.wbRotation));
    window.LanMapUiPreferences.save({ wbRotation: state.wbRotation });
    renderWbRotationList();
    restart();
  }

  function moveView(from, to) {
    if (from === null || from === to || to < 0 || to >= state.wbRotation.length) return;
    const [item] = state.wbRotation.splice(from, 1);
    state.wbRotation.splice(to, 0, item);
    saveWbRotation();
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
        item.enabled = chk.checked;
        saveWbRotation();
      });
      const txt = document.createElement("span");
      txt.textContent = wbViewLabel(item.id);
      left.append(handle, chk, txt);

      const btns = document.createElement("div");
      btns.style.cssText = "display:flex;gap:4px";
      for (const [sign, to] of [["▲", idx - 1], ["▼", idx + 1]]) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn xs";
        btn.textContent = sign;
        btn.disabled = to < 0 || to >= state.wbRotation.length;
        btn.addEventListener("click", () => moveView(idx, to));
        btns.append(btn);
      }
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
        moveView(dragIdx, idx);
      });
      listEl.appendChild(row);
    });
  }

  function labelButton() {
    const btn = byId("btn-wb-mapcycle");
    if (!btn) return;
    btn.classList.toggle("active", Boolean(wbMapCycleTimer));
    btn.textContent = wbMapCycleTimer ? `🔁 ${t("mapsWord", "Views")} (${state.wbMapCycleSec}s)` : t("wbRotateBtn", "🔁 Rotate Views");
  }

  function stopWallboardMapCycle() {
    clearInterval(wbMapCycleTimer);
    wbMapCycleTimer = null;
    labelButton();
  }

  function applyWallboardView(viewId) {
    wbShown = viewId;
    const viewSel = document.getElementById("wb-view-select");
    if (viewSel && [...viewSel.options].some(o => o.value === viewId)) viewSel.value = viewId;
    if (viewId !== "iso3d") {
      window.LanMapRoomView.hide();
    }
    if (viewId !== "auto-mon") {
      window.LanMapV55?.closeAutoMonitorSlide?.();
    }
    if (viewId === "auto-mon") {
      if (window.LanMapFlyby?.isActive?.()) window.LanMapFlyby.stop();
      window.LanMapV55?.openAutoMonitorSlide?.();
      window.LanMapWallboardMode.summary();
      return;
    }
    if (viewId === "iso3d") {
      if (window.LanMapFlyby?.isActive?.()) window.LanMapFlyby.stop();
      const curSite = document.getElementById("wb-site-select")?.value || document.getElementById("filter-site")?.value || "all";
      window.LanMapRoomView.show({ site: curSite });
      window.LanMapWallboardMode.summary();
      return;
    }
    if (viewId === "flyby") {
      app()?.switchTab?.("map", { skipLoad: true });
      window.LanMapFlyby?.start?.();
      window.LanMapWallboardMode.summary();
      return;
    }
    if (window.LanMapFlyby?.isActive?.()) {
      window.LanMapFlyby.stop();
    }
    if (viewId === "lan") {
      app()?.switchTab?.("map", { skipLoad: true });
      app()?.setProtocolSubMap?.(null);
    } else if (viewId === "zigbee" || viewId === "matter") {
      app()?.switchTab?.("map", { skipLoad: true });
      app()?.setProtocolSubMap?.(viewId);
    } else if (viewId === "zigbee-tab") {
      app()?.switchTab?.("zigbee");
    } else if (viewId === "stats" || viewId === "rack" || viewId === "ipam" || viewId === "table" || viewId === "audit" || viewId === "flows") {
      app()?.switchTab?.(viewId);
    }
    window.LanMapWallboardMode.summary();
  }

  function startWallboardMapCycle() {
    clearInterval(wbMapCycleTimer);
    wbMapIdx = 0;
    const stepMap = () => {
      if (!window.LanMapWallboardMode.isOn()) return stopWallboardMapCycle();
      const counts = app()?.getProtocolCounts?.() || { zigbee: 0, matter: 0 };
      const empty = (id) => (id === "zigbee" || id === "matter") && !counts[id];
      const picked = state.wbRotation.filter((x) => x.enabled && !empty(x.id)).map((x) => x.id);
      const seq = picked.length ? picked : ["lan", "zigbee", "matter"].filter((id) => !empty(id));
      wbMapIdx = (wbMapIdx + 1) % seq.length;
      if (wbShown !== seq[wbMapIdx]) applyWallboardView(seq[wbMapIdx]);
    };
    wbMapCycleTimer = setInterval(stepMap, state.wbMapCycleSec * 1000);
    labelButton();
  }

  // The seconds may come from the address of the page: then the views change without saving that.
  function start(seconds) {
    if (seconds) state.wbMapCycleSec = secondsOf(seconds);
    else if (!state.wbMapCycle) return;
    startWallboardMapCycle();
  }

  function syncFields() {
    if (byId("set-wb-mapcycle")) byId("set-wb-mapcycle").checked = state.wbMapCycle;
    if (byId("set-wb-mapcycle-sec")) byId("set-wb-mapcycle-sec").value = String(state.wbMapCycleSec);
  }

  function setCycle(on) {
    state.wbMapCycle = on;
    savePref(KEYS.on, on);
    syncFields();
    if (!window.LanMapWallboardMode.isOn()) return;
    if (on) startWallboardMapCycle();
    else stopWallboardMapCycle();
  }

  byId("btn-wb-mapcycle")?.addEventListener("click", () => setCycle(!wbMapCycleTimer));
  byId("set-wb-mapcycle")?.addEventListener("change", (e) => setCycle(e.target.checked));
  byId("set-wb-mapcycle-sec")?.addEventListener("change", (e) => {
    state.wbMapCycleSec = secondsOf(e.target.value);
    savePref(KEYS.sec, state.wbMapCycleSec);
    syncFields();
    restart();
  });
  byId("wb-view-select")?.addEventListener("change", (e) => applyWallboardView(e.target.value || "lan"));
  window.addEventListener("lanmap:langchange", () => { renderWbRotationList(); labelButton(); });
  readPrefs();
  syncFields();
  renderWbRotationList();

  window.LanMapWallboardViews = { start, stop: stopWallboardMapCycle };
})();

/* Z9 Control Center — Wallboard mode: the map without the page around it, its bar with the figures, the tour of the rooms and its address. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const { nodeOnline } = window.LanMapLook;
  const Views = window.LanMapWallboardViews;
  const byId = (id) => document.getElementById(id);
  const app = () => window.LanMapApp;
  let on = false;
  let tourTimer = null;
  let tourSec = 20;
  let beforeTour = null;  // the room filter as it was

  function updateWallboardSummary() {
    const sumEl = document.getElementById("wb-summary");
    if (!sumEl || !app()) return;

    const data = app().getData?.();
    const nodes = data?.nodes || [];
    const online = nodes.filter(n => nodeOnline(n) === true).length;
    const offline = nodes.filter(n => nodeOnline(n) === false).length;
    const live = window.LanMapLiveFeed.state().latestLive;
    const rt = data?.meta?.router;

    const parts = [
      `🟢 ${online} ${t("onlineLower", "online")}`,
      `🔴 ${offline} ${t("offlineLower", "offline")}`,
      `${nodes.length} ${t("devices", "devices")}`
    ];
    if (live?.wan && (live.wan.rxMbps != null || live.wan.txMbps != null)) {
      parts.push(`WAN ↓${live.wan.rxMbps ?? 0} ↑${live.wan.txMbps ?? 0} Mbps`);
    } else if (rt && (rt.wanRxMbps != null || rt.wanTxMbps != null)) {
      parts.push(`WAN ↓${rt.wanRxMbps ?? 0} ↑${rt.wanTxMbps ?? 0} Mbps`);
    } else if (window.LanMapLook.wanMbps() > 0) {
      parts.push(`WAN ${window.LanMapLook.wanMbps().toFixed(1)} Mbps`);
    }
    if (data?.meta?.scannedAt && app().formatScanTime) {
      parts.push(`${t("scanWord", "Scan")} ${app().formatScanTime(data.meta.scannedAt)}`);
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

  function syncWallboardSiteOptions() {
    const wbSite = document.getElementById("wb-site-select");
    const filterSite = document.getElementById("filter-site");
    if (!wbSite || !filterSite) return;
    const prev = filterSite.value || "all";
    wbSite.innerHTML = filterSite.innerHTML;
    wbSite.value = prev;
    wbSite.style.display = wbSite.options.length > 1 ? "" : "none";
  }

  function labelTour() {
    const btn = byId("btn-wb-tour");
    if (!btn) return;
    btn.classList.toggle("active", Boolean(tourTimer));
    btn.textContent = tourTimer ? t("tourBtnActive", "🔄 Tour ({s}s)", { s: tourSec }) : t("autoTourBtn", "🔄 Auto-Tour");
  }

  function stopTour() {
    clearInterval(tourTimer);
    tourTimer = null;
    labelTour();
    if (!beforeTour) return;
    app().setIsolateRoom(beforeTour.isolated, { silent: true, skipFit: true });
    app().setRoomFilter(beforeTour.room);
    beforeTour = null;
    app().fitView();
  }

  // Shows one room after the other. When it ends, the map shows what it showed before.
  function startTour(seconds = 20) {
    stopTour();
    const rooms = [...new Set((app().getData()?.nodes || []).map((n) => String(n.room || "").trim()).filter((r) => r && r !== "Mobile"))].sort();
    const stops = ["all", ...rooms];
    let idx = 0;
    beforeTour = { room: app().getRoomFilter(), isolated: app().getIsolateRoom() };
    tourSec = Math.max(5, seconds);
    tourTimer = setInterval(() => {
      if (!on) return stopTour();
      idx = (idx + 1) % stops.length;
      const room = stops[idx];
      app().setIsolateRoom(room !== "all", { silent: true, skipFit: true });
      app().setRoomFilter(room, { zoom: room !== "all" });
      if (room === "all") app().fitView();
      updateWallboardSummary();
    }, tourSec * 1000);
    labelTour();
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
    const next = typeof force === "boolean" ? force : !on;
    if (next && app()?.getActiveTab?.() !== "map") app()?.switchTab?.("map");
    on = next;
    document.body.classList.toggle("wallboard-mode", next);
    syncWallboardHash(next);
    byId("wallboard-bar")?.classList.toggle("hidden", !next);
    byId("btn-wallboard")?.classList.toggle("active", next);

    if (!next) {
      stopTour();
      Views.stop();
      if (window.LanMapFlyby?.isActive?.()) window.LanMapFlyby.stop();
      window.LanMapRoomView.hide();
      window.LanMapV55?.closeAutoMonitorSlide?.();
      if (app()?.getProtocolSubMap?.()) app().setProtocolSubMap(null);
    } else {
      syncWallboardSiteOptions();
      const params = parseWallboardUrlParams();
      const fs = byId("filter-site");
      if (params.site && [...(fs?.options || [])].some((o) => o.value === params.site)) {
        fs.value = params.site;
        fs.dispatchEvent(new Event("change"));
        syncWallboardSiteOptions();
      }
      updateWallboardSummary();
      Views.start();
      if (params.kiosk) setTimeout(() => window.LanMapWallboard.toggle(true), 200);
    }
    setTimeout(() => {
      app()?.fitView?.();
      window.LanMapMinimap?.draw?.();
    }, 60);
  }

  // What the address of the page asks for: wallboard, a room, a tour, views that change.
  function startFromAddress() {
    const params = parseWallboardUrlParams();
    if (!params.enabled) return;
    toggleWallboard(true);
    if (params.cycleSec > 0) startTour(params.cycleSec);
    if (params.room) {
      app().setIsolateRoom(true, { silent: true, skipFit: true });
      app().setRoomFilter(params.room, { zoom: true });
    }
    if (params.mapCycleSec > 0) Views.start(params.mapCycleSec);
  }

  byId("btn-wallboard")?.addEventListener("click", () => toggleWallboard());
  byId("btn-exit-wallboard")?.addEventListener("click", () => toggleWallboard(false));
  byId("btn-wb-tour")?.addEventListener("click", () => { if (tourTimer) stopTour(); else startTour(20); });
  byId("btn-wb-kiosk")?.addEventListener("click", () => window.LanMapWallboard.toggle(true));
  byId("wb-site-select")?.addEventListener("change", (e) => {
    const val = e.target.value || "all";
    const fs = byId("filter-site");
    if (fs && fs.value !== val) {
      fs.value = val;
      fs.dispatchEvent(new Event("change"));
    }
    if (byId("v50-iso-slide")) window.LanMapRoomView.show({ site: val });
    updateWallboardSummary();
  });

  // Before the windows get the key: an Escape that closes one of them does not also end the wallboard.
  window.addEventListener("keydown", (e) => {
    if (document.querySelector(".modal-backdrop.open, .lmui-backdrop, .modal-card, #map-node-ctx-menu")) return;
    if (e.key === "Escape") {
      if (on) toggleWallboard(false);
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey || !app()) return;
    const tag = e.target?.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || e.target?.isContentEditable) return;
    if (e.key === "w" || e.key === "W") {
      e.preventDefault();
      toggleWallboard();
    }
  }, true);
  window.addEventListener("hashchange", () => {
    const wanted = parseWallboardUrlParams().enabled;
    if (wanted !== on) toggleWallboard(wanted);
  });
  window.addEventListener("lanmap:langchange", () => { labelTour(); updateWallboardSummary(); });
  window.addEventListener("lanmap:ready", startFromAddress);

  window.LanMapWallboardMode = { toggle: toggleWallboard, isOn: () => on, summary: updateWallboardSummary };
})();
