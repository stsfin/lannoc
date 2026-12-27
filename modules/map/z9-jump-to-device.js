/* Z9 Control Center — Opens the map on one device, with its side panel. */
(() => {
  "use strict";

  function toDevice(nodeId, banner) {
    if (!nodeId || !window.LanMapApp) return;
    const node = window.LanMapApp.getNode(nodeId);
    if (!node) return;
    if (typeof window.LanMapApp.setSelected === "function") {
      window.LanMapApp.setSelected({ kind: "node", id: nodeId });
    }
    window.LanMapApp.switchTab("map", { focusNodeId: nodeId });
    if (typeof window.LanMapApp.getCanvasWrap === "function" && typeof window.LanMapApp.getView === "function" && typeof window.LanMapApp.applyTransform === "function") {
      const wrap = window.LanMapApp.getCanvasWrap();
      const v = window.LanMapApp.getView();
      if (wrap && v) {
        const rect = wrap.getBoundingClientRect();
        const nextView = {
          x: rect.width / 2 - node.x * v.scale,
          y: rect.height / 2 - node.y * v.scale,
          scale: v.scale
        };
        if (typeof window.LanMapApp.setView === "function") window.LanMapApp.setView(nextView);
        else { v.x = nextView.x; v.y = nextView.y; }
        window.LanMapApp.applyTransform();
      }
    }
    window.LanMapApp.render();
    window.LanMapApp.renderInspector();
    if (banner) window.LanMapApp.flashBanner(banner, 6000);
  }

  // Other cards link to a device through this.
  window.selectNodeById = (id) => { toDevice(id); return true; };

  window.LanMapJump = { toDevice };
})();
