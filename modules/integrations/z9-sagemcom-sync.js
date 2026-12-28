/* Z9 Control Center — The buttons that read a Sagemcom modem now, in the Sync menu and on Stats. */
(() => {
  "use strict";

  const { serverText, askServer } = window.Z9Core;
  const byId = (id) => document.getElementById(id);

  const runSagSync = async () => {
    window.Z9App?.flashBanner?.(serverText("syncingSagBanner", "📶 Syncing Sagemcom Integration…"), 3500);
    try {
      const res = await askServer("/api/sagemcom/sync", {});
      window.Z9IntegrationCard.showOnMap(res);
      const sn = res.snapshot || {};
      window.Z9App?.flashBanner?.(`📶 ${serverText("sagSynced", "Sagemcom synced")}: ${sn.dsCount || 0} DS / ${sn.usCount || 0} US · DS ${sn.avgDsPowerDbmv ?? "—"} dBmV / ${sn.avgDsSnrDb ?? "—"} dB SNR · US ${sn.avgUsPowerDbmv ?? "—"} dBmV.`, 5000);
    } catch (err) {
      window.Z9App?.flashBanner?.(`⚠ Sagemcom: ${err.message}`, 5000);
    }
  };
  byId("btn-sagemcom-toolbar-sync")?.addEventListener("click", runSagSync);
  byId("btn-stats-sagemcom-sync")?.addEventListener("click", async () => {
    await runSagSync();
    byId("tab-stats")?.classList.contains("active") && byId("tab-stats").click();
  });
})();
