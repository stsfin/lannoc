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

  // The moving lines: one timer moves the dashes of all of them, a few steps a second. An animation of its own on each line
  // had the whole map painted anew at every frame of the screen, which kept the graphics card busy.
  const FLOW_FPS = 10;
  const FLOW_LAP = 126; // all dash patterns (14, 7 and 9 long) start over here, so the jump back is not seen
  let flowStep = 1;     // how far the dashes move each time
  let flowAt = 0;
  let flowTimer = 0;

  function moveLines() {
    const layer = document.getElementById("links-layer");
    if (document.hidden || !layer?.getClientRects().length || !layer.querySelector(".flow-anim")) return;
    flowAt = (flowAt + flowStep) % FLOW_LAP;
    layer.style.strokeDashoffset = String(-flowAt);
  }

  function syncFlow() {
    document.body.classList.toggle("map-lines-move", state.animFlow);
    clearInterval(flowTimer);
    flowTimer = state.animFlow ? setInterval(moveLines, 1000 / FLOW_FPS) : 0;
  }

  function setLiveThroughput(wanMbps) {
    const mbps = Math.max(0, Number(wanMbps) || 0);
    state.wanMbps = mbps;
    const durSec =
      mbps <= 0.1
        ? 2.4
        : Math.max(0.35, Math.min(2.4, 2.2 / (1 + Math.log10(1 + mbps) * 1.6)));
    flowStep = 28 / durSec / FLOW_FPS;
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
        syncFlow();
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
  syncFlow();

  window.LanMapLook = {
    isCompact: () => state.compact, isMoving: () => state.animFlow, wanMbps: () => state.wanMbps, setLiveThroughput,
    linkPath: computeLinkPath, styleLink: styleLinkElement, styleNode: styleNodeElement, SPEED_COLORS, nodeOnline,
  };
})();
