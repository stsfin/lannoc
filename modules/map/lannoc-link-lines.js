/* Z9 Control Center — Draws the connections on the map, with their labels, ports and speeds. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const { S, linksLayer, getNode, LINK_STYLE } = P;

  // What it is given is worked out in render() of lannoc-map-drawing.js.
  function drawLinks({ focusSets, isolatedIds, matchingIds, filtering, isVisibleInSubMap, isWifiOrUnconfirmedNode }) {
    for (const link of S.data.links) {
      const a = getNode(link.from);
      const b = getNode(link.to);
      if (!a || !b) continue;
      if (!isVisibleInSubMap(a) || !isVisibleInSubMap(b)) continue;
      if (S.hideWifi && (link.type === "wifi" || (!link.confirmed && link.type === "inferred") || isWifiOrUnconfirmedNode(a) || isWifiOrUnconfirmedNode(b))) continue;
      if (isolatedIds && (!isolatedIds.has(a.id) || !isolatedIds.has(b.id))) continue;

      const style = LINK_STYLE[link.type] || LINK_STYLE.inferred;
      const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
      g.classList.add("link-group");
      g.dataset.from = link.from; // the Filters popover (presets / types / VLAN) finds links by these
      g.dataset.to = link.to;

      const mx = (a.x + b.x) / 2;
      const my = (a.y + b.y) / 2;
      const d = window.LanMapLook.linkPath(a.x, a.y, b.x, b.y);

      const hit = document.createElementNS("http://www.w3.org/2000/svg", "path");
      hit.setAttribute("d", d);
      hit.classList.add("link-hit");
      hit.addEventListener("click", (e) => {
        e.stopPropagation();
        S.selected = { kind: "link", id: link.id };
        P.render();
        P.renderInspector();
      });

      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", d);
      path.classList.add("link-line");
      const isSel = S.selected?.kind === "link" && S.selected.id === link.id;
      path.setAttribute("stroke", isSel ? "#ffffff" : style.color);
      path.setAttribute("stroke-width", isSel ? style.width + 1.5 : style.width);
      path.setAttribute("stroke-opacity", link.confirmed || isSel ? "0.95" : "0.45");
      if (link.type === "zigbee") {
        path.setAttribute("stroke-dasharray", "4 3");
      } else if (!link.confirmed || link.type === "wifi") {
        path.setAttribute("stroke-dasharray", link.type === "wifi" ? "3 4" : "6 5");
      }

      const linkViz = window.LanMapLook.styleLink(path, link, a, b, isSel, style);
      const filterDimmed = filtering && !(matchingIds.has(a.id) || matchingIds.has(b.id));
      if ((filterDimmed && !(focusSets && focusSets.linkIds.has(link.id))) || linkViz.dimmed) {
        g.classList.add("dimmed");
      }

      g.appendChild(hit);
      g.appendChild(path);

      const portTags = [];
      if (link.srcPort) portTags.push(`P${link.srcPort}`);
      if (link.dstPort) portTags.push(`P${link.dstPort}`);
      const portSuffix = portTags.length ? `[${portTags.join("→")}]` : "";
      const heatSuffix = window.LanMapHover?.getHeatLinkSuffix(link, a, b) || "";
      const linkLabelText = [link.label, portSuffix, heatSuffix].filter(Boolean).join(" ");
      if (linkLabelText && (heatSuffix || link.confirmed || isSel || linkViz.forceLabel || link.type === "10gbe" || link.type === "optical" || link.type === "2.5gbe" || link.type === "backhaul" || link.type === "wan")) {
        const lbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
        lbl.setAttribute("x", mx);
        lbl.setAttribute("y", my - 4);
        lbl.classList.add("link-label");
        lbl.textContent = linkLabelText;
        g.appendChild(lbl);
      }
      const tp = window.LanMapLiveFeed.linkThroughput(link, a, b);
      window.LanMapHover?.styleHeatLink(path, link, a, b, isSel, style, tp);
      window.LanMapHover?.bindLinkHoverTooltip(hit, link, a, b, style, tp);
      if (tp) {
        const fmt = (v) => v >= 100 ? Math.round(v) : v.toFixed(1);
        const tpTxt = document.createElementNS("http://www.w3.org/2000/svg", "text");
        tpTxt.setAttribute("x", mx);
        tpTxt.setAttribute("y", my + 10);
        tpTxt.setAttribute("text-anchor", "middle");
        tpTxt.setAttribute("font-size", "9");
        tpTxt.setAttribute("fill", "var(--accent, #38bdf8)");
        tpTxt.textContent = `↓${fmt(tp.rxMbps)} ↑${fmt(tp.txMbps)} Mbps`;
        g.appendChild(tpTxt);
        if (Array.isArray(tp.history) && tp.history.length >= 2) {
          const maxV = Math.max(1, ...tp.history);
          const pts = tp.history.map((v, idx) => {
            const sx = (mx - 14) + (idx / (tp.history.length - 1)) * 28;
            const sy = (my + 22) - (v / maxV) * 8;
            return `${sx.toFixed(1)},${sy.toFixed(1)}`;
          }).join(" ");
          const pl = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
          pl.setAttribute("points", pts);
          pl.setAttribute("fill", "none");
          pl.setAttribute("stroke", "#34d399");
          pl.setAttribute("stroke-width", "1.3");
          g.appendChild(pl);
        }
      }
      linksLayer.appendChild(g);
    }
  }

  Object.assign(P, { drawLinks });
})();
