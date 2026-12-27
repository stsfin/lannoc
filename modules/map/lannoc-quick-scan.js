/* Z9 Control Center — The Online Status button: checks which devices can be reached. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const {
    S, apiBase, showBanner, reportRequestError, flashBanner, renderCustomIconsGallery, saveData, render,
    renderNewDevices, renderInspector, mergeServerSnapshot,
  } = P;

  // Quick Online Status Scan
  const btnQuickScan = document.getElementById("btn-quick-scan");
  const scanHelpModal = document.getElementById("scan-help-modal");

  btnQuickScan.addEventListener("click", async () => {
    const apiUrl = `${apiBase()}/api/quick-scan`;
    btnQuickScan.disabled = true;
    btnQuickScan.textContent = window.LanMapI18n?.t?.("ui.checkingBtn", "⏳ Checking...") || "⏳ Checking...";
    showBanner(window.LanMapI18n?.t?.("ui.quickScanRunning", "Running quick LAN online/offline check (~2s)...") || "Running quick LAN online/offline check (~2s)...");
    try {
      const resp = await fetch(apiUrl, { method: "POST" });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const res = await resp.json();
      if (!res.ok || !res.topology) throw new Error(res.error || "Scan failed");

      mergeServerSnapshot(res.topology, {
        scannedAt: res.scannedAt,
        version: res.version,
        router: res.asus?.router
      });
      S.discoveredNewMacs = Array.isArray(res.newMacs) ? res.newMacs : [];
      saveData(false);
      renderNewDevices();
      render();
      renderInspector();
      if (S.activeTab === "settings") renderCustomIconsGallery();

      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const secStr = (res.durationMs / 1000).toFixed(1);
      const parts = [
        t("ui.scanUpdatedIn", "✓ Updated in {sec}s: {online} online, {offline} offline")
          .replace("{sec}", secStr)
          .replace("{online}", String(res.online))
          .replace("{offline}", String(res.offline))
      ];
      if (res.cameOnline && res.cameOnline.length) parts.push(t("ui.cameOnline", "+{n} came online").replace("{n}", String(res.cameOnline.length)));
      if (res.wentOffline && res.wentOffline.length) parts.push(t("ui.wentOffline", "-{n} went offline").replace("{n}", String(res.wentOffline.length)));
      if (res.asus?.roamed?.length) parts.push(`📡 ${res.asus.roamed.length} ${t("ui.roamedWord", "roamed")}`);
      if (S.discoveredNewMacs.length) parts.push(t("ui.newDevicesFound", "🆕 {n} new device(s)").replace("{n}", String(S.discoveredNewMacs.length)));
      flashBanner(parts.join(" · "), 6500);
    } catch (err) {
      reportRequestError(err, window.LanMapI18n?.t?.("ui.quickScanWord", "Quick scan") || "Quick scan");
    } finally {
      btnQuickScan.disabled = false;
      btnQuickScan.textContent = window.LanMapI18n?.t?.("ids.btn-quick-scan", "🔄 Scan") || "🔄 Scan";
    }
  });

  document.getElementById("btn-close-scan-help").addEventListener("click", () => scanHelpModal.classList.remove("open"));
  document.getElementById("btn-copy-scan-cmd").addEventListener("click", (e) => {
    const inp = document.getElementById("scan-help-cmd");
    window.LanMapCore.copyText(inp.value);
  });

  Object.assign(P, { scanHelpModal });
})();
