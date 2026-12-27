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
