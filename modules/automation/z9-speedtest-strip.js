/* Z9 Control Center — The latest speed test under the internet latency chart. */
(() => {
  "use strict";

  const { t, esc, fetchJson } = window.LanMapCore;

  async function mountSpeedtestOverlay() {
    const latChart = document.getElementById("wan-lat-chart");
    if (!latChart) return;
    try {
      // The speedtest history (Stats > Speedtest): newest entry last.
      const st = await fetchJson("/api/v42/speedtest").catch(() => null);
      const last = (st?.history || []).filter((h) => Number(h.downMbps) > 0).pop();
      if (!last) return;
      const d = { downloadMbps: last.downMbps, uploadMbps: last.upMbps, pingMs: last.pingMs != null && Number(last.pingMs) >= 0 ? last.pingMs : null };
      const strip = document.createElement("div");
      document.getElementById("v29-st-overlay")?.remove();
      strip.id = "v29-st-overlay";
      strip.style.cssText = "margin-top:8px;padding:7px 10px;border-radius:8px;background:var(--panel2);border:1px solid rgba(56,189,248,0.28);display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;font-size:11.5px";
      strip.innerHTML = `
        <span>⚡ <b>${esc(t("v29SpeedOverlayLbl", "Latest ISP Speedtest"))}</b></span>
        <span style="color:var(--accent)">↓ <b>${Number(d.downloadMbps || 0).toFixed(1)}</b> Mbps</span>
        ${d.uploadMbps ? `<span style="color:var(--green)">↑ <b>${Number(d.uploadMbps).toFixed(1)}</b> Mbps</span>` : ""}
        ${d.pingMs != null ? `<span style="color:var(--amber)">📶 <b>${Number(d.pingMs).toFixed(1)}</b> ms</span>` : ""}
      `;
      latChart.parentElement?.appendChild(strip);
    } catch (_) {}
  }

  function boot() {
    setTimeout(mountSpeedtestOverlay, 800);
    window.addEventListener("lanmap:speedtest", mountSpeedtestOverlay);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
