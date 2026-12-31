/* Z9 Control Center — Opens the map on one device, with its side panel. */
(() => {
  "use strict";

  // Moves the map until a place of it is in the middle, at the same zoom.
  function centerOn(x, y) {
    const app = window.Z9App, { scale } = app.getView(), { width, height } = app.getCanvasWrap().getBoundingClientRect();
    app.setView({ x: width / 2 - x * scale, y: height / 2 - y * scale });
    app.applyTransform();
  }

  function toDevice(nodeId, banner) {
    const app = window.Z9App, node = nodeId && app?.getNode(nodeId);
    if (!node) return;
    app.setSelected({ kind: "node", id: nodeId });
    app.switchTab("map", { focusNodeId: nodeId });
    centerOn(node.x, node.y);
    app.render();
    app.renderInspector();
    if (banner) app.flashBanner(banner, 6000);
  }

  // Other cards link to a device through this.
  window.selectNodeById = (id) => { toDevice(id); return true; };

  window.Z9Jump = { toDevice, centerOn };
})();
