/* Z9 Control Center — The power reading of a device's smart plug, in its side panel. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  let _plugMetersByNode = {};

  let _plugMetersFetchedAt = 0;

  let _plugMetersLoading = null;

  function buildDevicePlugMeterHtml(node) {
    if (!node || !node.id) return "";
    const m = _plugMetersByNode[node.id];
    if (!m || (m.watts == null && m.kwhTotal == null)) return "";
    return `<div class="kv-box">
      <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">⚡ ${esc(t("ui.smartPlugPowerTitle", "Smart Plug Power"))}</div>
      ${m.watts != null ? `<div class="kv-row"><span>${esc(t("ui.powerDrawLabel", "Power Draw"))}</span><span><strong>${esc(m.watts)} W</strong></span></div>` : ""}
      ${m.kwhTotal != null ? `<div class="kv-row"><span>kWh</span><span>${esc(m.kwhTotal)} kWh</span></div>` : ""}
      <div class="kv-row"><span>${esc(m.label || m.plugId || "")}</span><span class="hint">${esc(m.source || "")}</span></div>
    </div>`;
  }

  async function refreshPlugMetersCache(refreshNodeId) {
    if (Date.now() - _plugMetersFetchedAt > 30000) {
      _plugMetersFetchedAt = Date.now();
      _plugMetersLoading = fetchJson("/api/v62/smart-plugs/meters", { headers: authHeaders() })
        .then((res) => { if (res?.byNode && typeof res.byNode === "object") _plugMetersByNode = res.byNode; })
        .catch(() => {});  // the box stays away, and the next device opened after half a minute asks again
    }
    await _plugMetersLoading;  // also when another device asked just before
    if (refreshNodeId) {
      const slot = byId("insp-plug-meter-slot");
      const node = window.LanMapApp?.getNode(refreshNodeId);
      if (slot && node && slot.dataset.nid === node.id) slot.innerHTML = buildDevicePlugMeterHtml(node);
    }
  }

  window.LanMapDevicePanel.add("top", 40, { html: (node) => {
    refreshPlugMetersCache(node.id);
    return `<div id="insp-plug-meter-slot" data-nid="${esc(node.id)}">${buildDevicePlugMeterHtml(node)}</div>`;
  } });
})();
