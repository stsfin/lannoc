/* Z9 Control Center — The legend of the map, folded open or closed. */
(() => {
  "use strict";

  const { S, LEGEND_COLLAPSED_KEY } = window.LanMapPage;

  const legendEl = document.getElementById("map-legend");
  const btnLegendToggle = document.getElementById("btn-toggle-legend");

  function syncLegendUi() {
    if (!legendEl || !btnLegendToggle) return;
    legendEl.classList.toggle("collapsed", S.legendCollapsed);
    btnLegendToggle.textContent = S.legendCollapsed ? "Legend ▸" : "Legend ▾";
  }
  syncLegendUi();
  if (btnLegendToggle) {
    btnLegendToggle.addEventListener("click", () => {
      S.legendCollapsed = !S.legendCollapsed;
      try { localStorage.setItem(LEGEND_COLLAPSED_KEY, S.legendCollapsed ? "true" : "false"); } catch {}
      syncLegendUi();
    });
  }
})();
