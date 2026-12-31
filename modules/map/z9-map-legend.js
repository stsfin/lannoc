/* Z9 Control Center — The legend of the map. On a small map it is closed until somebody opens it. */
(() => {
  "use strict";

  const { S, LEGEND_COLLAPSED_KEY } = window.Z9Page;

  const legendEl = document.getElementById("map-legend"), btnLegendToggle = legendEl.querySelector("button");
  let small = false, openHere = false; // openHere: opened on a small map; that is not remembered

  function syncLegendUi() {
    const closed = small ? !openHere : S.legendCollapsed;
    legendEl.classList.toggle("collapsed", closed);
    btnLegendToggle.setAttribute("aria-expanded", String(!closed));
  }
  syncLegendUi();
  btnLegendToggle.addEventListener("click", () => {
    legendEl.classList.remove("peek"); // closed with the mouse still on it
    if (small) openHere = !openHere;
    else {
      S.legendCollapsed = !S.legendCollapsed;
      try { localStorage.setItem(LEGEND_COLLAPSED_KEY, S.legendCollapsed ? "true" : "false"); } catch {}
    }
    syncLegendUi();
  });

  // The mouse on a closed legend shows it for as long as it is there. A finger opens it with the button.
  legendEl.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") legendEl.classList.add("peek"); });
  legendEl.addEventListener("pointerleave", () => legendEl.classList.remove("peek"));

  new ResizeObserver(([entry]) => {
    const { width, height } = entry.contentRect;
    const now = width > 0 && (width < 900 || height < 420);
    if (now === small) return;
    small = now;
    openHere = false;
    syncLegendUi();
  }).observe(document.getElementById("canvas-wrap"));
})();
