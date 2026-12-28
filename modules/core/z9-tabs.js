/* Z9 Control Center — The tabs of the page: opening one, and telling the features which one is open. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const { S, canvasWrap, applyTransform, getNode, renderCustomIconsGallery, render, fitView, renderTable } = P;

  // The features of the tab that is open load and draw what they show there.
  const tellTab = () => window.dispatchEvent(new CustomEvent("lanmap:tab", { detail: S.activeTab }));

  // The rest of these pages loads when they are opened for the first time. Each script draws its part once it is there.
  const LATE_PAGES = {
    rack: () => window.LanMapFeatures.loadPage("rack", "rack-view"),
    ipam: () => window.LanMapFeatures.loadPage("ipam", "ipam-view"),
    zigbee: () => window.LanMapFeatures.loadPage("iot", "zigbee-view"),
    services: () => window.LanMapFeatures.loadPage("services", "services-view"),
    stats: () => window.LanMapFeatures.loadPage("stats", "stats-view"),
    audit: () => window.LanMapFeatures.loadPage("audit", "audit-view"),
  };

  function switchTab(tab, opts = {}) {
    S.activeTab = (tab === "table" || tab === "rack" || tab === "campus" || tab === "stats" || tab === "audit" || tab === "flows" || tab === "rmm" || tab === "tools" || tab === "ipam" || tab === "zigbee" || tab === "services" || tab === "settings") ? tab : "map";
    const mapSubbar = document.getElementById("map-subbar");
    if (mapSubbar) mapSubbar.classList.toggle("hidden", S.activeTab !== "map" && S.activeTab !== "table");
    document.querySelectorAll(".tb-menu.open").forEach(m => {
      m.classList.remove("open");
      m.querySelector(".tb-menu-btn")?.setAttribute("aria-expanded", "false");
    });
    document.getElementById("v61-msp-view")?.classList.add("hidden");
    document.getElementById("tab-msp")?.classList.remove("active");
    document.getElementById("map-view").classList.toggle("hidden", S.activeTab !== "map");
    document.getElementById("table-view").classList.toggle("hidden", S.activeTab !== "table");
    document.getElementById("rack-view").classList.toggle("hidden", S.activeTab !== "rack");
    document.getElementById("campus-view")?.classList.toggle("hidden", S.activeTab !== "campus");
    document.getElementById("ipam-view").classList.toggle("hidden", S.activeTab !== "ipam");
    document.getElementById("zigbee-view").classList.toggle("hidden", S.activeTab !== "zigbee");
    document.getElementById("services-view")?.classList.toggle("hidden", S.activeTab !== "services");
    document.getElementById("stats-view").classList.toggle("hidden", S.activeTab !== "stats");
    document.getElementById("audit-view")?.classList.toggle("hidden", S.activeTab !== "audit");
    document.getElementById("flows-view")?.classList.toggle("hidden", S.activeTab !== "flows");
    document.getElementById("rmm-view")?.classList.toggle("hidden", S.activeTab !== "rmm");
    document.getElementById("tools-view")?.classList.toggle("hidden", S.activeTab !== "tools");
    document.getElementById("settings-view").classList.toggle("hidden", S.activeTab !== "settings");
    document.getElementById("tab-map").classList.toggle("active", S.activeTab === "map");
    document.getElementById("tab-table").classList.toggle("active", S.activeTab === "table");
    document.getElementById("tab-rack").classList.toggle("active", S.activeTab === "rack");
    document.getElementById("tab-campus")?.classList.toggle("active", S.activeTab === "campus");
    document.getElementById("tab-ipam").classList.toggle("active", S.activeTab === "ipam");
    document.getElementById("tab-zigbee").classList.toggle("active", S.activeTab === "zigbee");
    document.getElementById("tab-services")?.classList.toggle("active", S.activeTab === "services");
    document.getElementById("tab-stats").classList.toggle("active", S.activeTab === "stats");
    document.getElementById("tab-audit")?.classList.toggle("active", S.activeTab === "audit");
    document.getElementById("tab-flows")?.classList.toggle("active", S.activeTab === "flows");
    document.getElementById("tab-rmm")?.classList.toggle("active", S.activeTab === "rmm");
    document.getElementById("tab-tools")?.classList.toggle("active", S.activeTab === "tools");
    document.getElementById("tab-settings").classList.toggle("active", S.activeTab === "settings");
    if (S.activeTab === "table") renderTable();
    else if (S.activeTab === "zigbee") P.renderZigbeeTab?.();
    else if (S.activeTab === "services") window.LanMapServices?.renderServicesTab?.();
    else if (S.activeTab === "flows") window.LanMapAutomationTab?.draw();
    else if (S.activeTab === "tools") window.LanMapToolsTab?.draw();
    else if (S.activeTab === "audit") {
      window.LanMapHealthAdvisor?.refresh();
    }
    else if (S.activeTab === "settings") {
      renderCustomIconsGallery();
      if (!opts.skipLoad) P.loadSettingsFromServer();
    } else if (S.activeTab === "map") {
      render();
      setTimeout(() => {
        // "locate on map" callers pass focusNodeId: centre on that device instead of zooming out to the whole map
        const focus = opts.focusNodeId ? getNode(opts.focusNodeId) : null;
        if (focus && Number.isFinite(focus.x) && Number.isFinite(focus.y)) {
          const rect = canvasWrap.getBoundingClientRect();
          S.view.x = rect.width / 2 - focus.x * S.view.scale;
          S.view.y = rect.height / 2 - focus.y * S.view.scale;
          applyTransform();
        } else if (!opts.keepView) {
          fitView();
        }
        window.LanMapMinimap.draw();
      }, 15);
    }
    tellTab();
    if (S.activeTab === "rack") {
      P.renderRack?.();
      window.LanMapRackDesigner?.onRackTabOpen();
    }
    LATE_PAGES[S.activeTab]?.();
    window.LanMapMerge?.onTabChanged?.(S.activeTab);
  }

  document.getElementById("tab-map").addEventListener("click", () => switchTab("map"));
  document.getElementById("tab-table").addEventListener("click", () => switchTab("table"));
  document.getElementById("tab-rack").addEventListener("click", () => switchTab("rack"));
  document.getElementById("tab-ipam").addEventListener("click", () => switchTab("ipam"));
  document.getElementById("tab-zigbee").addEventListener("click", () => switchTab("zigbee"));
  document.getElementById("tab-services")?.addEventListener("click", () => switchTab("services"));

  document.getElementById("tab-stats").addEventListener("click", () => switchTab("stats"));
  document.getElementById("tab-audit")?.addEventListener("click", () => switchTab("audit"));
  document.getElementById("tab-flows")?.addEventListener("click", () => switchTab("flows"));  // it draws the page too
  document.getElementById("tab-tools")?.addEventListener("click", () => switchTab("tools"));
  document.getElementById("tab-settings").addEventListener("click", () => {
    window._openSettingsHub?.();
    switchTab("settings");
  });

  Object.assign(P, { tellTab, switchTab });
})();
