/* Z9 Control Center — Pinch to zoom and two-finger pan on the map. */
(() => {
  "use strict";

  function boot() {
    const wrap = document.getElementById("canvas-wrap");
    if (wrap && !wrap.dataset.v24TouchBound) {
      wrap.dataset.v24TouchBound = "1";
      let pinchDist = 0;
      let lastMid = null;
      const dist = (a, b) => Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
      wrap.addEventListener("touchstart", (e) => {
        if (e.touches.length === 2) {
          pinchDist = dist(e.touches[0], e.touches[1]);
          lastMid = { x: (e.touches[0].clientX + e.touches[1].clientX) / 2, y: (e.touches[0].clientY + e.touches[1].clientY) / 2 };
        }
      }, { passive: true });
      wrap.addEventListener("touchmove", (e) => {
        if (e.touches.length === 2 && pinchDist > 0 && window.LanMapApp?.getView && window.LanMapApp?.setView) {
          e.preventDefault();
          const curDist = dist(e.touches[0], e.touches[1]);
          const curMid = { x: (e.touches[0].clientX + e.touches[1].clientX) / 2, y: (e.touches[0].clientY + e.touches[1].clientY) / 2 };
          const v = window.LanMapApp.getView();
          const factor = curDist / pinchDist;
          const nextScale = Math.max(0.2, Math.min(2.8, (v.scale || 1) * factor));
          const dx = lastMid ? (curMid.x - lastMid.x) : 0;
          const dy = lastMid ? (curMid.y - lastMid.y) : 0;
          window.LanMapApp.setView({ x: (v.x || 0) + dx, y: (v.y || 0) + dy, scale: nextScale });
          window.LanMapApp.applyTransform?.();
          pinchDist = curDist;
          lastMid = curMid;
        }
      }, { passive: false });
      wrap.addEventListener("touchend", () => { pinchDist = 0; lastMid = null; }, { passive: true });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 150));
  else setTimeout(boot, 150);
})();
