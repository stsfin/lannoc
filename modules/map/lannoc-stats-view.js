/* Z9 Control Center — The Stats and Audit tabs: which cards show, and when they are drawn again. */
(() => {
  "use strict";

  const { onSettings, settings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  const cards = [];
  const onDraw = (fn) => cards.push(fn);
  const draw = () => cards.forEach((fn) => fn());
  const open = () => ["stats", "audit"].includes(window.LanMapApp?.getActiveTab());

  function updateStatsCardVisibility(res) {
    const grid = byId("stats-grid");
    if (!grid) return;
    const s = res || {};
    const asusOn = Boolean(s.asus?.enabled);
    const dnsOn = Boolean(s.dnsGuard?.enabled);
    const tnOn = Boolean(s.integrations?.truenasEnabled);
    const winOn = Boolean(s.integrations?.windowsEnabled);
    const sagOn = Boolean(s.sagemcom?.enabled);
    const ispOn = Boolean(s.speedtestTracker?.enabled);
    const anyOn = asusOn || dnsOn || tnOn || winOn || sagOn || ispOn;
    const vis = {
      header: anyOn,
      wan: asusOn,
      radio: asusOn,
      sys: asusOn,
      aimesh: asusOn,
      dns: dnsOn,
      truenas: tnOn,
      windows: winOn,
      sagemcom: sagOn,
      isp: ispOn,
      latency: anyOn,
      uptime: anyOn,
      events: anyOn,
    };
    grid.querySelectorAll(".stats-chart-card[data-stats-id]").forEach(card => {
      const sid = card.dataset.statsId;
      if (sid === "empty") {
        card.classList.toggle("hidden", anyOn);
      } else if (sid in vis) {
        card.classList.toggle("hidden", !vis[sid]);
      }
    });
  }

  onSettings(updateStatsCardVisibility);
  window.addEventListener("lanmap:tab", () => {
    if (!open()) return;
    updateStatsCardVisibility(settings());
    draw();
  });
  // The lists of the open tab in the new language
  window.addEventListener("lanmap:langchange", () => { if (open()) draw(); });

  window.LanMapStatsView = { onDraw, draw };
})();
