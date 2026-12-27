/* Z9 Control Center — Draws the boxes on the map that stand for all Zigbee or Matter devices of a hub. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const { S, isReadOnly, linksLayer, nodesLayer, isZigbeeChildNode, getNodeOnlineState, saveData } = P;

  // Only on the main map. What it is given is worked out in render() of lannoc-map-drawing.js.
  function drawProtocolBoxes({ cw, ch, isolatedIds, zigbeeNodes, matterNodes }) {
    if (!S.protocolSubMap && !S.showZigbeeInline && !isolatedIds) {
      const fallbackHub = S.data.nodes.find(n => n.category === "smarthome") || S.data.nodes.find(n => n.category === "router") || S.data.nodes[0];
      const findHubFor = (node) => {
        const directId = node.bridgeId || node.hubId || node.parentId || "";
        if (directId) {
          const hit = S.data.nodes.find(n => n.id === directId);
          if (hit) return hit;
        }
        const src = String(node.source || node.integration || node.vendor || node.notes || "").toLowerCase();
        const matchers = [
          [/dirigera|ikea/, /dirigera|ikea/],
          [/hue|philips|signify/, /hue|philips/],
          [/homey|athom/, /homey/],
          [/home\s*assistant|\bha\b|zha|zigbee2mqtt/, /home\s*assistant|hass/],
        ];
        for (const [srcRe, hubRe] of matchers) {
          if (srcRe.test(src)) {
            const hit = S.data.nodes.find(n => !isZigbeeChildNode(n) && hubRe.test(`${n.label || ""} ${n.vendor || ""} ${n.notes || ""} ${n.id || ""}`.toLowerCase()));
            if (hit) return hit;
          }
        }
        return fallbackHub;
      };
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const onlineW = t("ui.onlineLower", "online");
      const openMapW = t("ui.clickToOpenMap", "Click to open map");
      const byHub = new Map();
      const addToHub = (kind, arr) => {
        arr.forEach(n => {
          const h = findHubFor(n);
          if (!h) return;
          const key = `${h.id}::${kind}`;
          if (!byHub.has(key)) byHub.set(key, { hub: h, kind, nodes: [] });
          byHub.get(key).nodes.push(n);
        });
      };
      addToHub("zigbee", zigbeeNodes);
      addToHub("matter", matterNodes);
      const hubOffsetCount = new Map();
      const groups = [];
      for (const entry of byHub.values()) {
        const h = entry.hub;
        const idxOnHub = hubOffsetCount.get(h.id) || 0;
        hubOffsetCount.set(h.id, idxOnHub + 1);
        const isZig = entry.kind === "zigbee";
        const hubShort = byHub.size > 1 && h.label ? ` · ${h.label.slice(0, 14)}` : "";
        groups.push({
          hub: h,
          kind: entry.kind,
          title: `${isZig ? t("ui.zigbeePortalTitle", "📡 Zigbee Devices") : t("ui.matterPortalTitle", "🌐 Matter Devices")} (${entry.nodes.length})`,
          sub: `${entry.nodes.filter(n => getNodeOnlineState(n) === true).length} ${onlineW}${hubShort}`, // unknown is not "online"
          sub2: openMapW,
          color: isZig ? "#c084fc" : "#2dd4bf",
          dx: idxOnHub === 0 ? -95 : (idxOnHub === 1 ? 95 : (idxOnHub - 1) * 140),
          dy: 105,
        });
      }
      if (groups.length) {
        let savedPortalPos = {};
        try { savedPortalPos = JSON.parse(localStorage.getItem("lanmap_portal_pos_v1") || "{}") || {}; } catch (_) {}
        for (const grp of groups) {
          const hub = grp.hub;
          const pKey = `${hub.id}::${grp.kind}`;
          const storedP = (S.data.meta && S.data.meta.portalPositions && S.data.meta.portalPositions[pKey]) || savedPortalPos[pKey];
          let gx = (storedP && Number.isFinite(Number(storedP.x))) ? Number(storedP.x) : (hub.x + grp.dx);
          let gy = (storedP && Number.isFinite(Number(storedP.y))) ? Number(storedP.y) : (hub.y + grp.dy);
          const lpath = document.createElementNS("http://www.w3.org/2000/svg", "path");
          lpath.setAttribute("d", `M ${hub.x} ${hub.y} L ${gx} ${gy}`);
          lpath.setAttribute("stroke", grp.color);
          lpath.setAttribute("stroke-width", "1.8");
          lpath.setAttribute("stroke-dasharray", "5 4");
          lpath.setAttribute("fill", "none");
          lpath.classList.add("link-line");
          if (window.LanMapLook.isMoving() && getNodeOnlineState(hub) !== false) {
            lpath.classList.add("flow-anim");
          }
          const lhit = document.createElementNS("http://www.w3.org/2000/svg", "path");
          lhit.setAttribute("d", `M ${hub.x} ${hub.y} L ${gx} ${gy}`);
          lhit.classList.add("link-hit");
          window.LanMapHover?.bindLinkHoverTooltip(
            lhit,
            { type: grp.kind, from: hub.id, to: grp.kind, label: grp.sub, _noTelemetry: true },
            hub,
            { label: grp.title.replace(/^[^\p{L}\p{N}]+/u, "") },
            { color: grp.color, width: 1.8 },
            null
          );
          linksLayer.appendChild(lhit);
          linksLayer.appendChild(lpath);

          const gch = Math.max(ch, 62);
          const gg = document.createElementNS("http://www.w3.org/2000/svg", "g");
          gg.classList.add("node-group", "protocol-group-box");
          gg.setAttribute("data-protocol-group", grp.kind);
          gg.setAttribute("transform", `translate(${gx - cw / 2},${gy - gch / 2})`);
          gg.style.cursor = "grab";

          const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
          rect.setAttribute("width", cw);
          rect.setAttribute("height", gch);
          rect.setAttribute("rx", "10");
          rect.setAttribute("ry", "10");
          rect.setAttribute("stroke", grp.color);
          rect.setAttribute("stroke-width", "2");
          rect.classList.add("node-card");

          const bar = document.createElementNS("http://www.w3.org/2000/svg", "rect");
          bar.setAttribute("x", "3");
          bar.setAttribute("y", "8");
          bar.setAttribute("width", "3.5");
          bar.setAttribute("height", String(Math.max(12, gch - 16)));
          bar.setAttribute("rx", "2");
          bar.setAttribute("fill", grp.color);

          const t1 = document.createElementNS("http://www.w3.org/2000/svg", "text");
          t1.setAttribute("x", "13");
          t1.setAttribute("y", "21");
          t1.classList.add("node-title");
          t1.textContent = grp.title;

          const t2 = document.createElementNS("http://www.w3.org/2000/svg", "text");
          t2.setAttribute("x", "13");
          t2.setAttribute("y", "37");
          t2.classList.add("node-sub");
          t2.textContent = grp.sub;

          const t3 = document.createElementNS("http://www.w3.org/2000/svg", "text");
          t3.setAttribute("x", "13");
          t3.setAttribute("y", "51");
          t3.classList.add("node-sub");
          t3.textContent = grp.sub2 || "";

          gg.appendChild(rect);
          gg.appendChild(bar);
          gg.appendChild(t1);
          gg.appendChild(t2);
          gg.appendChild(t3);

          let pDragging = false;
          let pMoved = false;
          let pStartClient = { x: 0, y: 0 };
          let pStartPos = { x: gx, y: gy };
          gg.addEventListener("pointerdown", (ev) => {
            if (ev.button !== 0) return;
            ev.stopPropagation();
            pDragging = true;
            pMoved = false;
            pStartClient = { x: ev.clientX, y: ev.clientY };
            pStartPos = { x: gx, y: gy };
            gg.style.cursor = "grabbing";
            try { gg.setPointerCapture(ev.pointerId); } catch (_) {}
          });
          gg.addEventListener("pointermove", (ev) => {
            if (!pDragging || isReadOnly()) return;
            const dxPx = ev.clientX - pStartClient.x;
            const dyPx = ev.clientY - pStartClient.y;
            if (!pMoved && Math.hypot(dxPx, dyPx) < 4) return;
            pMoved = true;
            const sc = (typeof S.view !== "undefined" && S.view && S.view.scale) ? S.view.scale : 1;
            gx = Math.round(pStartPos.x + dxPx / sc);
            gy = Math.round(pStartPos.y + dyPx / sc);
            gg.setAttribute("transform", `translate(${gx - cw / 2},${gy - gch / 2})`);
            lpath.setAttribute("d", `M ${hub.x} ${hub.y} L ${gx} ${gy}`);
            lhit.setAttribute("d", `M ${hub.x} ${hub.y} L ${gx} ${gy}`);
          });
          const endDrag = (ev) => {
            if (!pDragging) return;
            pDragging = false;
            gg.style.cursor = "grab";
            try { gg.releasePointerCapture(ev.pointerId); } catch (_) {}
            if (pMoved && !isReadOnly()) {
              savedPortalPos[pKey] = { x: gx, y: gy };
              try { localStorage.setItem("lanmap_portal_pos_v1", JSON.stringify(savedPortalPos)); } catch (_) {}
              S.data.meta = S.data.meta || {};
              S.data.meta.portalPositions = S.data.meta.portalPositions || {};
              S.data.meta.portalPositions[pKey] = { x: gx, y: gy };
              saveData(true);
            }
          };
          gg.addEventListener("pointerup", endDrag);
          gg.addEventListener("pointercancel", endDrag);
          gg.addEventListener("click", (ev) => {
            ev.stopPropagation();
            if (pMoved) { pMoved = false; return; }
            S.protocolSubMap = grp.kind;
            S.selected = null;
            P.render();
            P.renderInspector();
            P.fitView();
          });
          nodesLayer.appendChild(gg);
        }
      }
    }
  }

  Object.assign(P, { drawProtocolBoxes });
})();
