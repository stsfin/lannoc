/* Power, PDU load and heat per rack, above the racks (Rack tab). */
(() => {
  "use strict";
  const { t, esc, ico, rmmHeaders, fetchJson, onTabOpen } = window.LanMapCore;

  function render() {
    const view = document.getElementById("rack-view");
    if (!view || document.getElementById("v63-rack-thermal")) return;
    const bar = document.createElement("div");
    bar.id = "v63-rack-thermal";
    bar.className = "rack-card";
    bar.style.cssText = "margin-bottom:12px;padding:12px 16px";
    bar.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("zap", 15)} ${esc(t("v70RackPowerTitle", "Rack Power, PDU Load & Heat"))}</h3>
        <button type="button" class="btn xs primary" id="v63-rack-refresh">${esc(t("v70RackRefresh", "Recalculate"))}</button>
      </div>
      <div id="v63-rack-out" class="hint" style="font-size:11.5px">${esc(t("v70RackPowerHint", "Load per rack and per PDU feed, from the devices mounted in the Rack Elevation Designer. Temperatures appear only for devices with a measured value."))}</div>
    `;
    const subtabs = view.querySelector(".v24-rack-subtabs, #v24-rack-subtabs");
    if (subtabs && subtabs.parentNode === view) subtabs.insertAdjacentElement("afterend", bar);
    else view.prepend(bar);
    const load = async () => {
      try {
        const r = await fetchJson("/api/v63/rack/thermal-power", { headers: rmmHeaders() });
        const rks = r.racks || [];
        bar.querySelector("#v63-rack-out").innerHTML = rks.map((rk) => {
          const cls = rk.overload_status === "critical" ? "err" : rk.overload_status === "warn" ? "warn" : "ok";
          return `<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:4px">
            <strong>${esc(rk.name)}</strong>
            <span class="badge ${cls}">${rk.total_watts}W / ${rk.budget_watts}W (${rk.load_pct}%)</span>
            <span class="badge">${rk.total_amps}A / ${rk.circuit_amps}A @ ${rk.voltage}V</span>
            ${["pdu-a", "pdu-b"].map((f) => { const fd = (rk.feeds || {})[f]; if (!fd || (!fd.watts && f === "pdu-b")) return ""; const fc = fd.load_pct >= 95 ? "err" : fd.load_pct >= 80 ? "warn" : ""; return `<span class="badge ${fc}" title="${esc(t("v70RackFeedTip", "Each PDU is assumed to be on its own circuit of the size above. Dual-PSU devices count half on each feed."))}">${f === "pdu-a" ? "PDU-A" : "PDU-B"}: ${fd.amps}A (${fd.load_pct}%)</span>`; }).join("")}
            ${rk.failover_pct == null ? "" : `<span class="badge ${rk.failover_pct >= 95 ? "warn" : ""}" title="${esc(t("rackFailTip", "Devices with two power supplies then take all their power from the feed that is left."))}">${esc(t("rackFail", "If one feed fails: {p}%", { p: rk.failover_pct }))}</span>`}
            <span class="badge" title="${esc(t("v70RackHeatTip", "Heat the rack gives off: every watt of power becomes 3.412 BTU/h of heat."))}">${esc(t("v70RackHeat", "Heat"))}: ${Number(rk.heat_btu_h || 0).toLocaleString()} BTU/h</span>
            ${rk.max_temp_c != null ? `<span class="badge ${rk.max_temp_c >= 48 ? "err" : rk.max_temp_c >= 38 ? "warn" : ""}">${esc(t("v70RackMaxTemp", "Highest measured"))}: ${rk.max_temp_c}°C</span>` : `<span class="hint" style="font-size:11px" title="${esc(t("v70RackNoTempTip", "Add inlet_temp_c / exhaust_temp_c to a device's metadata on the map (for example from SNMP or Home Assistant) to show temperatures here."))}">${esc(t("v70RackNoTemp", "No temperature sensors"))}</span>`}
            <span class="hint" style="font-size:11px">${rk.slots?.length || 0} ${esc(t("v63RackDevCount", "rack device(s)"))}</span>
          </div>`;
        }).join("") || esc(t("v63RackNone", "No rack devices found."));
      } catch (e) { bar.querySelector("#v63-rack-out").textContent = e.message; }
    };
    bar.querySelector("#v63-rack-refresh")?.addEventListener("click", load);
    window.addEventListener("lanmap:racks-saved", load);
    load();
  }

  render();
  onTabOpen("tab-rack", render);
})();
