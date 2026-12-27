/* Z9 Control Center — The Wi-Fi signal of a device over time, in its side panel. */
(() => {
  "use strict";

  const { t, esc, fmtTimeShort } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  function buildDeviceRssiSparkHtml(node) {
    const { rssi } = window.LanMapDeviceEvents.history();
    const samples = Array.isArray(rssi[node.id])
      ? rssi[node.id].filter(s => s && typeof s.rssi === "number" && Number.isFinite(s.rssi))
      : [];
    if (samples.length < 2) return "";

    const vals = samples.map(s => s.rssi);
    const minR = Math.min(...vals);
    const maxR = Math.max(...vals);
    const avgR = Math.round((vals.reduce((a, b) => a + b, 0) / vals.length) * 10) / 10;
    const latest = samples[samples.length - 1];
    const meta = window.LanMapApp?.rssiMeta ? window.LanMapApp.rssiMeta(latest.rssi) : null;
    const lineColor = meta?.color || "#38bdf8";

    const W = 264, H = 54, padX = 6, padY = 6;
    const domMin = Math.min(-90, minR - 4);
    const domMax = Math.max(-35, maxR + 4);
    const span = Math.max(10, domMax - domMin);
    const uW = W - padX * 2;
    const uH = H - padY * 2;

    const mapY = (dbm) => padY + uH - ((dbm - domMin) / span) * uH;
    const coords = samples.map((s, idx) => {
      const x = padX + (idx / (samples.length - 1)) * uW;
      const y = mapY(s.rssi);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    const area = `${padX},${(H - padY).toFixed(1)} ${coords.join(" ")} ${(W - padX).toFixed(1)},${(H - padY).toFixed(1)}`;
    const warnY = mapY(-72);

    const dots = samples.map((s, idx) => {
      const x = padX + (idx / (samples.length - 1)) * uW;
      const y = mapY(s.rssi);
      const tLabel = window.LanMapApp?.formatScanTime ? window.LanMapApp.formatScanTime(s.ts) : (s.ts || "");
      const tip = `${s.rssi} dBm${s.band ? " · " + s.band : ""}${s.apLabel ? " · " + s.apLabel : ""}${tLabel ? " (" + tLabel + ")" : ""}`;
      return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.2" fill="${lineColor}"><title>${esc(tip)}</title></circle>`;
    }).join("");

    const firstTime = fmtTimeShort(samples[0].ts) || (window.LanMapApp?.formatScanTime ? window.LanMapApp.formatScanTime(samples[0].ts) : "");
    const lastTime = fmtTimeShort(latest.ts) || (window.LanMapApp?.formatScanTime ? window.LanMapApp.formatScanTime(latest.ts) : "");

    return `
      <div class="kv-box">
        <div class="kv-row">
          <span>${esc(t("ui.wifiRssiTrend", "Wi-Fi RSSI Trend ({n})").replace("{n}", String(samples.length)))}</span>
          <span style="color:${meta?.textColor || "var(--accent)"};font-weight:600">${esc(latest.rssi)} dBm</span>
        </div>
        <svg class="spark-svg" viewBox="0 0 ${W} ${H}" style="width:100%;height:54px">
          <line x1="${padX}" y1="${warnY.toFixed(1)}" x2="${W - padX}" y2="${warnY.toFixed(1)}" stroke="#fbbf24" stroke-opacity="0.35" stroke-dasharray="3 3" stroke-width="1" />
          <polygon points="${area}" fill="${lineColor}" fill-opacity="0.16" />
          <polyline points="${coords.join(" ")}" fill="none" stroke="${lineColor}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" />
          ${dots}
        </svg>
        <div style="display:flex;justify-content:space-between;font-size:10.5px;color:var(--muted)">
          <span>${esc(t("ui.rssiMinAvgMax", "Min {min} · Avg {avg} · Max {max} dBm").replace("{min}", String(minR)).replace("{avg}", String(avgR)).replace("{max}", String(maxR)))}</span>
          <span>${esc(firstTime)} → ${esc(lastTime)}</span>
        </div>
      </div>
    `;
  }

  window.LanMapDevicePanel.add("top", 30, { html: (node) => {
    if (node.wifi && !window.LanMapDeviceEvents.loaded()) window.LanMapDeviceEvents.load();
    return `<div id="insp-rssi-spark-slot" data-nid="${esc(node.id)}">${buildDeviceRssiSparkHtml(node)}</div>`;
  } });

  // The history has come in while a panel is open
  window.addEventListener("lanmap:history", () => {
    const slot = byId("insp-rssi-spark-slot");
    const node = slot && window.LanMapApp?.getNode(slot.dataset.nid);
    if (node) slot.innerHTML = buildDeviceRssiSparkHtml(node);
  });
})();
