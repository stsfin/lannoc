/* Z9 Control Center — Room zones: the coloured areas behind the devices of a room. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const { S, ZONES_KEY, zonesLayer, isZigbeeChildNode, getNodeProtocolKind } = P;

  document.getElementById("btn-zones").classList.toggle("active", S.showZones);

  function renderZones(matchingIds, filtering, isolatedIds = null, isVisibleFn = null) {
    zonesLayer.innerHTML = "";
    if (!S.showZones) return;
    const { w: cw, h: ch } = P.getCardSize();
    const visibleCheck = typeof isVisibleFn === "function"
      ? isVisibleFn
      : (n => (S.protocolSubMap ? getNodeProtocolKind(n) === S.protocolSubMap : (S.showZigbeeInline || !isZigbeeChildNode(n))));
    const byRoom = {};
    for (const n of S.data.nodes) {
      if (!visibleCheck(n)) continue;
      if (isolatedIds && !isolatedIds.has(n.id)) continue;
      const r = (n.room || "").trim();
      if (!r || r === "Mobile") continue;
      if (!byRoom[r]) byRoom[r] = [];
      byRoom[r].push(n);
    }

    const clusters = [];
    for (const [room, rNodes] of Object.entries(byRoom)) {
      const visited = new Set();
      for (let i = 0; i < rNodes.length; i++) {
        if (visited.has(i)) continue;
        const queue = [i];
        visited.add(i);
        const grp = [];
        while (queue.length) {
          const idx = queue.shift();
          const cur = rNodes[idx];
          grp.push(cur);
          for (let j = 0; j < rNodes.length; j++) {
            if (visited.has(j)) continue;
            const nxt = rNodes[j];
            if (Math.abs(cur.x - nxt.x) <= 380 && Math.abs(cur.y - nxt.y) <= 260) {
              visited.add(j);
              queue.push(j);
            }
          }
        }
        if (grp.length >= 2) clusters.push({ room, nodes: grp });
      }
    }

    const padX = 24, padTop = 32, padBot = 20;
    for (const cl of clusters) {
      const minX = Math.min(...cl.nodes.map(n => n.x - cw / 2)) - padX;
      const maxX = Math.max(...cl.nodes.map(n => n.x + cw / 2)) + padX;
      const minY = Math.min(...cl.nodes.map(n => n.y - ch / 2)) - padTop;
      const maxY = Math.max(...cl.nodes.map(n => n.y + ch / 2)) + padBot;

      const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
      g.classList.add("room-zone-group");
      if (filtering && !cl.nodes.some(n => matchingIds.has(n.id))) g.classList.add("dimmed");

      const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      rect.setAttribute("x", minX);
      rect.setAttribute("y", minY);
      rect.setAttribute("width", maxX - minX);
      rect.setAttribute("height", maxY - minY);
      rect.classList.add("room-zone-rect");

      const lbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
      lbl.setAttribute("x", minX + 12);
      lbl.setAttribute("y", minY + 18);
      lbl.classList.add("room-zone-label");
      lbl.textContent = `${cl.room} (${cl.nodes.length})`;

      g.appendChild(rect);
      g.appendChild(lbl);
      zonesLayer.appendChild(g);
    }
  }

  // Room Zones switcher (persisted in localStorage, synced with Settings tab)
  const btnZones = document.getElementById("btn-zones");
  const setZonesChk = document.getElementById("set-zones");
  function applyZones(enabled) {
    S.showZones = Boolean(enabled);
    localStorage.setItem(ZONES_KEY, S.showZones ? "true" : "false");
    if (btnZones) btnZones.classList.toggle("active", S.showZones);
    if (setZonesChk) setZonesChk.checked = S.showZones;
  }
  applyZones(S.showZones);
  if (btnZones) {
    btnZones.addEventListener("click", () => {
      applyZones(!S.showZones);
      P.render();
    });
  }
  if (setZonesChk) {
    setZonesChk.addEventListener("change", (e) => {
      applyZones(e.target.checked);
      P.render();
    });
  }

  Object.assign(P, { renderZones });
})();
