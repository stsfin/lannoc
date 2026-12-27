/* Z9 Control Center — The Rack page's switch between the switch ports and the rack designer. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;

  let rackSubTab = "ports"; // "ports" | "designer" | "both"

  function applyRackSubTab() {
    const rackView = document.getElementById("rack-view");
    if (!rackView) return;
    const designer = document.getElementById("v24-rack-designer");
    const portsCard = rackView.querySelector(".rack-card");
    if (designer) designer.classList.toggle("hidden", rackSubTab === "ports");
    if (portsCard) portsCard.classList.toggle("hidden", rackSubTab === "designer");
    const bar = document.getElementById("v24-rack-subtabs");
    if (bar) {
      bar.querySelectorAll("[data-rack-tab]").forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.rackTab === rackSubTab);
      });
    }
  }

  // slots: what is mounted in the chosen rack
  function render(slots) {
    const rackView = document.getElementById("rack-view");
    if (!rackView) return;
    let bar = document.getElementById("v24-rack-subtabs");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "v24-rack-subtabs";
      bar.className = "v24-rack-subtabs";
      rackView.insertBefore(bar, rackView.firstChild);
    }
    const totalW = slots.reduce((acc, s) => acc + (Number(s.watts) || 0), 0);
    bar.innerHTML = `
      <div class="v24-rack-subtabs-group">
        <button type="button" class="v24-rack-subtab${rackSubTab === "ports" ? " active" : ""}" data-rack-tab="ports">${window.LanMapIcons?.svgIcon?.("ethernetPort", 14) || ""} ${esc(t("v27RackSubPorts", "Switch Port Elevation"))}</button>
        <button type="button" class="v24-rack-subtab${rackSubTab === "designer" ? " active" : ""}" data-rack-tab="designer">📐 ${esc(t("v27RackSubDesigner", "Rack Designer & Power"))}</button>
        <button type="button" class="v24-rack-subtab${rackSubTab === "both" ? " active" : ""}" data-rack-tab="both">🧩 ${esc(t("v27RackSubBoth", "Show Both"))}</button>
      </div>
      <span class="v24-pill ok">⚡ ${totalW.toFixed(1)} W · ${slots.length} ${esc(t("v27RackUnitsMounted", "mounted"))}</span>
    `;
    bar.querySelectorAll("[data-rack-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        rackSubTab = btn.dataset.rackTab || "designer";
        applyRackSubTab();
        if (rackSubTab !== "designer") window.LanMapRack?.render?.();
      });
    });
    applyRackSubTab();
  }

  window.LanMapRackTabs = { render };
})();
