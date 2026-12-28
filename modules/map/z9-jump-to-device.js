/* Z9 Control Center — Opens the map on one device, with its side panel. */
(() => {
  "use strict";

  function toDevice(nodeId, banner) {
    if (!nodeId || !window.Z9App) return;
    const node = window.Z9App.getNode(nodeId);
    if (!node) return;
    if (typeof window.Z9App.setSelected === "function") {
      window.Z9App.setSelected({ kind: "node", id: nodeId });
    }
    window.Z9App.switchTab("map", { focusNodeId: nodeId });
    if (typeof window.Z9App.getCanvasWrap === "function" && typeof window.Z9App.getView === "function" && typeof window.Z9App.applyTransform === "function") {
      const wrap = window.Z9App.getCanvasWrap();
      const v = window.Z9App.getView();
      if (wrap && v) {
        const rect = wrap.getBoundingClientRect();
        const nextView = {
          x: rect.width / 2 - node.x * v.scale,
          y: rect.height / 2 - node.y * v.scale,
          scale: v.scale
        };
        if (typeof window.Z9App.setView === "function") window.Z9App.setView(nextView);
        else { v.x = nextView.x; v.y = nextView.y; }
        window.Z9App.applyTransform();
      }
    }
    window.Z9App.render();
    window.Z9App.renderInspector();
    if (banner) window.Z9App.flashBanner(banner, 6000);
  }

  // Other cards link to a device through this.
  window.selectNodeById = (id) => { toDevice(id); return true; };

  window.Z9Jump = { toDevice };
})();
