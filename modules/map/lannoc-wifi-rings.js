/* Z9 Control Center — Rings on the map that show roughly how far each access point reaches. */
(() => {
  "use strict";

  // Wi-Fi Coverage Heatmap Overlay (SVG rings over AP / router nodes)
  let _wifiHeatOn = false;
  function toggleWifiHeatmap() {
    _wifiHeatOn = !_wifiHeatOn;
    if (_wifiHeatOn && document.getElementById("map-view")?.classList.contains("hidden")) {
      document.getElementById("tab-map")?.click();
    }
    const svg = document.getElementById("svg") || document.querySelector("#map-wrap svg, svg#canvas, svg#network-svg");
    const old = document.getElementById("v42-wifi-heat-layer");
    if (old) old.remove();
    if (!_wifiHeatOn || !svg) return;
    const vp = document.getElementById("viewport") || svg.querySelector("g#viewport, g.viewport, g") || svg;
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.id = "v42-wifi-heat-layer";
    g.setAttribute("pointer-events", "none");
    const nodes = window.LanMapApp?.getData?.()?.nodes || window.TOPOLOGY_DATA?.nodes || window.__lanmapTopology?.nodes || [];
    nodes.filter((n) => ["ap", "wifi", "router", "mesh"].includes(String(n.category || "").toLowerCase()) || /\b(ap|access point|eap\w*|deco|orbi|aimesh)\b/i.test(String(n.label || ""))).forEach((n) => {
      const cx = Number(n.x || 0) + 75, cy = Number(n.y || 0) + 32;
      [[260, "rgba(56,189,248,0.08)", "#38bdf8"], [165, "rgba(34,197,94,0.12)", "#22c55e"], [85, "rgba(34,197,94,0.18)", "#4ade80"]].forEach(([r, fill, stroke]) => {
        const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        c.setAttribute("cx", cx); c.setAttribute("cy", cy); c.setAttribute("r", r);
        c.setAttribute("fill", fill); c.setAttribute("stroke", stroke); c.setAttribute("stroke-opacity", "0.35"); c.setAttribute("stroke-dasharray", "5 4");
        g.appendChild(c);
      });
    });
    vp.insertBefore(g, vp.firstChild);
  }

  window.LanMapWifiRings = { toggle: toggleWifiHeatmap };
})();
