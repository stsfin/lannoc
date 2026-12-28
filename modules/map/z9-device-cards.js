/* Z9 Control Center — Draws the devices on the map, and moves, selects and connects them with the mouse. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const {
    S, isReadOnly, pushUndoState, nodesLayer, rssiMeta, isWanNode, getNodeOnlineState, CAT_STYLE, getNodeIconInfo,
    saveData, getSwitchPortStats, handleConnectClick,
  } = P;

  // What it is given is worked out in render() of z9-map-drawing.js.
  function drawNodes({ cw, ch, compact, multiIds, isolatedIds, matchingIds, filtering, isVisibleInSubMap, isWifiOrUnconfirmedNode }) {
    for (const node of S.data.nodes) {
      if (!isVisibleInSubMap(node)) continue;
      if (S.hideWifi && isWifiOrUnconfirmedNode(node)) continue;
      if (isolatedIds && !isolatedIds.has(node.id)) continue;
      const st = CAT_STYLE[node.category] || CAT_STYLE.unknown;
      const wanLike = isWanNode(node);
      const onlineState = getNodeOnlineState(node);
      const isOffline = onlineState === false;
      const hasStatus = typeof onlineState === "boolean";
      const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
      g.classList.add("node-group");
      g.dataset.id = node.id;
      if (isOffline) g.classList.add("offline");
      if (S.selected?.kind === "node" && S.selected.id === node.id) g.classList.add("selected");
      if (multiIds?.has?.(node.id)) g.classList.add("multi-selected");
      if (S.connectFromId === node.id) g.classList.add("connect-src");
      if (filtering && !matchingIds.has(node.id)) g.classList.add("dimmed");
      g.setAttribute("transform", `translate(${node.x - cw / 2},${node.y - ch / 2})`);

      const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      rect.setAttribute("width", cw);
      rect.setAttribute("height", ch);
      rect.setAttribute("stroke", isOffline ? "#ef4444" : st.color);
      if (!node.discovered && !wanLike && !isOffline) {
        rect.setAttribute("fill", "var(--card-manual-fill)");
      }
      rect.classList.add("node-card");

      // Left accent strip (inset inside rounded card corners so it never protrudes)
      const barPadY = compact ? 5 : 7;
      const bar = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      bar.setAttribute("x", compact ? 2.5 : 3);
      bar.setAttribute("y", barPadY);
      bar.setAttribute("width", compact ? 3 : 3.5);
      bar.setAttribute("height", Math.max(8, ch - barPadY * 2));
      bar.setAttribute("rx", 1.75);
      bar.setAttribute("fill", isOffline ? "#ef4444" : st.color);

      const iconInfo = getNodeIconInfo(node);
      const hasGraphic = iconInfo.kind === "svg" || iconInfo.kind === "image";
      const portStats = getSwitchPortStats(node);
      const wifiRssi = (!portStats && !isOffline && node.wifi && typeof node.wifi.rssi === "number") ? node.wifi.rssi : null;
      const hasRightBadge = Boolean(portStats || wifiRssi !== null);

      const title = document.createElementNS("http://www.w3.org/2000/svg", "text");
      title.setAttribute("x", compact ? (hasGraphic ? 25 : 10) : (hasGraphic ? 29 : 13));
      title.setAttribute("y", compact ? 14 : 21);
      title.classList.add("node-title");
      const maxChars = compact ? (hasStatus ? 13 : 15) : (hasStatus ? 16 : 18);
      const shortLabel = node.label.length > maxChars ? node.label.slice(0, maxChars - 1) + "…" : node.label;
      title.textContent = hasGraphic ? shortLabel : `${iconInfo.emoji} ${shortLabel}`;

      const sub = document.createElementNS("http://www.w3.org/2000/svg", "text");
      sub.setAttribute("x", compact ? 10 : 13);
      sub.setAttribute("y", compact ? 27 : 37);
      sub.classList.add("node-sub");
      const ipText = (node.ips && node.ips.length)
        ? (compact ? node.ips[0] : (node.ips.length > 1 ? `${node.ips[0]} (+${node.ips.length-1})` : node.ips[0]))
        : (window.LanMapCore.nodeIp(node) || (compact ? (node.room || node.vendor || st.label) : (node.vendor || st.label)));
      const subMax = compact ? 19 : 22;
      sub.textContent = ipText.length > subMax ? ipText.slice(0, subMax - 1) + "…" : ipText;

      g.appendChild(rect);
      g.appendChild(bar);
      if (iconInfo.kind === "svg") {
        const ico = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        ico.setAttribute("x", compact ? 9 : 11);
        ico.setAttribute("y", compact ? 4 : 8);
        ico.setAttribute("width", compact ? 13 : 15);
        ico.setAttribute("height", compact ? 13 : 15);
        ico.setAttribute("viewBox", "0 0 24 24");
        ico.innerHTML = iconInfo.svg;
        g.appendChild(ico);
      } else if (iconInfo.kind === "image") {
        const imgEl = document.createElementNS("http://www.w3.org/2000/svg", "image");
        imgEl.setAttribute("x", compact ? 9 : 11);
        imgEl.setAttribute("y", compact ? 4 : 8);
        imgEl.setAttribute("width", compact ? 13 : 15);
        imgEl.setAttribute("height", compact ? 13 : 15);
        imgEl.setAttribute("preserveAspectRatio", "xMidYMid meet");
        imgEl.setAttribute("href", iconInfo.dataUrl);
        imgEl.setAttributeNS("http://www.w3.org/1999/xlink", "xlink:href", iconInfo.dataUrl);
        g.appendChild(imgEl);
      }
      g.appendChild(title);
      g.appendChild(sub);

      if (!compact) {
        const meta = document.createElementNS("http://www.w3.org/2000/svg", "text");
        meta.setAttribute("x", 13); meta.setAttribute("y", 50);
        meta.classList.add("node-tag");
        meta.setAttribute("fill", isOffline ? "var(--red, #f87171)" : (node.room ? "var(--accent, #38bdf8)" : "var(--muted, #64748b)"));
        const pingTag = !isOffline && node.pingMs !== null && node.pingMs !== undefined ? `${node.pingMs}ms` : "";
        const rightInfo = [node.room, isOffline ? "OFFLINE" : pingTag, !node.discovered && !wanLike && !hasStatus && !portStats ? "MANUAL" : ""].filter(Boolean).join(" · ");
        meta.textContent = rightInfo.slice(0, hasRightBadge ? 15 : 24);
        g.appendChild(meta);

        if (portStats) {
          const pt = document.createElementNS("http://www.w3.org/2000/svg", "text");
          pt.setAttribute("x", cw - 8);
          pt.setAttribute("y", 50);
          pt.setAttribute("text-anchor", "end");
          pt.classList.add("node-tag");
          const full = portStats.used >= portStats.capacity;
          const high = portStats.used / portStats.capacity >= 0.8;
          pt.setAttribute("fill", full ? "var(--red, #f87171)" : (high ? "var(--amber, #fbbf24)" : "var(--muted, #94a3b8)"));
          pt.textContent = full ? `${portStats.used}/${portStats.capacity} ${window.LanMapI18n?.t?.("ui.fullUpper") || "FULL"}` : `${portStats.used}/${portStats.capacity}p`;
          g.appendChild(pt);
        } else if (wifiRssi !== null) {
          const rm = rssiMeta(wifiRssi);
          const rt = document.createElementNS("http://www.w3.org/2000/svg", "text");
          rt.setAttribute("x", cw - 8);
          rt.setAttribute("y", 50);
          rt.setAttribute("text-anchor", "end");
          rt.classList.add("node-tag");
          rt.setAttribute("fill", rm.textColor);
          rt.textContent = `${wifiRssi}dB`;
          g.appendChild(rt);
        }
      }

      if (hasStatus) {
        const ring = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        ring.setAttribute("cx", cw - 10);
        ring.setAttribute("cy", compact ? 10 : 11);
        ring.setAttribute("r", compact ? 4.8 : 5.5);
        ring.setAttribute("fill", isOffline ? "rgba(239,68,68,0.25)" : "rgba(34,197,94,0.22)");
        g.appendChild(ring);

        const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        dot.setAttribute("cx", cw - 10);
        dot.setAttribute("cy", compact ? 10 : 11);
        dot.setAttribute("r", compact ? 3.0 : 3.4);
        dot.setAttribute("fill", isOffline ? "#ef4444" : "#22c55e");
        const tip = document.createElementNS("http://www.w3.org/2000/svg", "title");
        tip.textContent = wanLike
          ? (isOffline ? "Internet disconnected" : "Internet connected")
          : (isOffline ? "Offline since last scan" : "Online in last scan");
        dot.appendChild(tip);
        g.appendChild(dot);
      }

      window.LanMapLook.styleNode(g, rect, bar, node);
      window.LanMapCardBadges.draw(node, g, cw, ch);
      window.LanMapDirigera?.renderNodeDirigeraBadges?.(node, g, cw, ch);
      window.LanMapHue?.renderNodeHueBadges?.(node, g, cw, ch);
      window.LanMapHover?.bindNodeHoverTooltip(g, node);

      // Drag & click
      let dragging = false, moved = false, startX = 0, startY = 0, dragGroup = [];
      g.addEventListener("mousedown", (e) => {
        if (e.button !== 0) return;
        e.stopPropagation();
        if (S.connectMode) {
          if (!isReadOnly()) handleConnectClick(node.id);
          return;
        }
        dragging = true; moved = false;
        startX = e.clientX; startY = e.clientY;
        const curMulti = window.LanMapMultiSelect.ids();
        if (!isReadOnly() && curMulti && curMulti.has(node.id) && curMulti.size > 1) {
          dragGroup = S.data.nodes
            .filter(n => curMulti.has(n.id))
            .map(n => ({ n, ox: n.x, oy: n.y }));
        } else {
          dragGroup = [{ n: node, ox: node.x, oy: node.y }];
        }

        let dragRaf = 0;
        const onMove = (ev) => {
          if (!dragging || isReadOnly()) return;
          const dx = (ev.clientX - startX) / S.view.scale;
          const dy = (ev.clientY - startY) / S.view.scale;
          if (!moved) {
            if (Math.abs(dx) <= 3 && Math.abs(dy) <= 3) return;
            pushUndoState(window.LanMapCore.t("undoMove", "Move devices"));
            moved = true;
          }
          for (const item of dragGroup) {
            item.n.x = Math.round((item.ox + dx) / 10) * 10;
            item.n.y = Math.round((item.oy + dy) / 10) * 10;
          }
          // at most one redraw per frame (mousemove fires far more often on big maps)
          if (!dragRaf) dragRaf = requestAnimationFrame(() => { dragRaf = 0; P.render(); });
        };
        const onUp = () => {
          window.removeEventListener("mousemove", onMove);
          window.removeEventListener("mouseup", onUp);
          dragging = false;
          if (moved) {
            saveData();
          } else {
            window.LanMapMultiSelect.clear(true);
            S.selected = { kind: "node", id: node.id };
            P.render();
            P.renderInspector();
          }
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
      });

      g.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        e.stopPropagation();
        window.LanMapPathFocus.openMenu(e.clientX, e.clientY, node);
      });

      nodesLayer.appendChild(g);
    }
  }

  Object.assign(P, { drawNodes });
})();
