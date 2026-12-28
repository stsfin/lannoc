/* Z9 Control Center — The card "Network Intelligence" on Audit: address pools and the gateway's MAC, SNMP traps, top talkers, and
 * VLAN mismatches with ports that nobody uses. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, serverText, statsCard, keepCard, drawCard, press, moreRows } = window.Z9Core;

  async function mountNetIntelCard() {
    const card = statsCard("audit-grid", "v59-net-intel-audit-card");
    if (!card) return;
    card.style.cssText = "min-width:0;max-width:100%;overflow:hidden;box-sizing:border-box";
    // Each part says by itself when it could not be read.
    const [dhcp, traps, nf, vlan] = await Promise.all(["/api/v59/dhcp-arp", "/api/v59/traps", "/api/v59/netflow/top-talkers?limit=8", "/api/v59/vlan-audit?stale_days=30"]
      .map((url) => fetchJson(url).catch((e) => ({ failed: e.message }))));
    const alertCnt = (dhcp.alert_count || 0) + (vlan.mismatch_count || 0);
    const failed = (o) => (o.failed ? `<div style="color:var(--red);margin-top:4px">⚠ ${esc(o.failed)}</div>` : "");
    const badgeCol = alertCnt > 0 || dhcp.failed || vlan.failed ? "var(--amber)" : "var(--green)";
    drawCard(card, `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("activity", 15)} ${esc(t("netIntelAuditTitle", "Network Intelligence: DHCP/ARP, SNMP Traps, NetFlow & VLAN Audit"))}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol}">${alertCnt} ${esc(t("netIntelAlerts", "alerts"))} · ${vlan.unused_count || 0} ${esc(t("netIntelUnusedPorts", "unused ports"))}</span>
          </div>
          <div style="display:flex;gap:5px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="v59-trap-toggle" ${traps.failed ? "disabled" : ""}>${traps.running ? esc(t("netIntelStopTraps", "Stop Traps")) : esc(t("netIntelStartTraps", "Start Traps :1162").replace("1162", traps.port || 1162))}</button>
            <button type="button" class="btn xs" id="v59-nf-toggle" ${nf.failed ? "disabled" : ""}>${nf.running ? esc(t("netIntelStopNetflow", "Stop NetFlow")) : esc(t("netIntelStartNetflow", "Start NetFlow :2055"))}</button>
            <button type="button" class="btn xs primary" id="v59-ni-refresh">${ico("refresh", 12)} ${esc(t("commonRefresh", "Refresh"))}</button>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;font-size:11.5px">
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("netIntelDhcpTitle", "DHCP Pools & ARP Guard"))}</b>
            ${failed(dhcp)}
            <div class="hint" style="margin-top:4px">${(dhcp.pools || []).slice(0, 4).map((p) => `${esc(p.cidr)}: ${p.used}/${p.pool_size} (${p.utilization_pct}%)`).join("<br>") || (dhcp.failed ? "" : esc(t("netIntelNoSubnets", "No subnets detected")))}</div>${moreRows((dhcp.pools || []).length, 4)}
            ${dhcp.from_map && (dhcp.pools || []).length ? `<div class="hint" style="margin-top:3px">${esc(t("netPoolsFromMap", "Counted from the addresses on the map."))}</div>` : ""}
            ${(dhcp.alerts || []).slice(0, 3).map((a) => `<div style="color:var(--red);margin-top:3px">⚠ ${esc(serverText(a.detail_key, a.detail, a.detail_params))}${a.type === "arp_spoof_gateway"
              ? ` <button type="button" class="btn xs" data-gw-ip="${esc(a.detail_params.ip)}" data-gw-mac="${esc(a.detail_params.new)}">${esc(t("netGwAccept", "Accept the new address"))}</button>` : ""}</div>`).join("")}${moreRows((dhcp.alerts || []).length, 3)}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("netIntelTrapsTitle", "SNMP Traps → Flows"))}</b>
            ${failed(traps)}
            <div class="hint" style="margin-top:4px" ${traps.failed ? "hidden" : ""}>${esc(t("netIntelListener", "Listener"))}: <b>${esc(traps.running ? t("netIntelRunningOn", "Running (:{port})").replace("{port}", traps.port) : t("netIntelStopped", "Stopped"))}</b> · ${esc(t("netIntelTrapCount", "{n} traps").replace("{n}", traps.count || 0))}</div>
            ${(traps.traps || []).slice(0, 3).map((tr) => `<div style="margin-top:3px"><code>${esc(tr.source_ip)}</code> ${esc(tr.summary)}</div>`).join("")}${moreRows((traps.traps || []).length, 3)}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("netIntelNfTitle", "NetFlow / sFlow / IPFIX Top Talkers"))}</b>
            ${failed(nf)}
            <div class="hint" style="margin-top:4px" ${nf.failed ? "hidden" : ""}>${esc(t("netIntelCollector", "Collector"))}: <b>${esc(nf.running ? t("netIntelRunningOn", "Running (:{port})").replace("{port}", nf.port) : t("netIntelStopped", "Stopped"))}</b> · ${esc(t("netIntelFlowCount", "{n} flows").replace("{n}", nf.total_flows || 0))}</div>
            ${(nf.talkers || []).slice(0, 3).map((tk) => `<div style="margin-top:3px"><code>${esc(tk.src_ip)} → ${esc(tk.dst_ip)}:${tk.dst_port}</code> (${(tk.bytes / 1048576).toFixed(2)} MB)</div>`).join("")}${moreRows((nf.talkers || []).length, 3)}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("netIntelVlanTitle", "VLAN & Unused Ports >30d"))}</b>
            ${failed(vlan)}
            <div class="hint" style="margin-top:4px" ${vlan.failed ? "hidden" : ""}>${esc(t("netIntelUnusedLbl", "Unused ports"))}: <b>${vlan.unused_count || 0}</b> · ${esc(t("netIntelMismatchLbl", "VLAN mismatches"))}: <b>${vlan.mismatch_count || 0}</b></div>
            ${vlan.down_count ? `<div class="hint" style="margin-top:3px">${esc(t("netPortsDownNow", "{n} more ports are down, but for less than {days} days since Z9 first saw it.", { n: vlan.down_count, days: vlan.stale_days }))}</div>` : ""}
            ${(vlan.vlan_mismatches || []).slice(0, 2).map((m) => `<div style="color:var(--amber);margin-top:3px">⚠ ${esc(m.source)} (VLAN ${esc(m.source_vlan)}) ↔ ${esc(m.target)} (VLAN ${esc(m.target_vlan)})</div>`).join("")}${moreRows((vlan.vlan_mismatches || []).length, 2)}
          </div>
        </div>
    `);
    const work = (el, fn) => press(el, async () => { await fn(); await mountNetIntelCard(); });
    work(card.querySelector("#v59-ni-refresh"), () => {});
    card.querySelectorAll("[data-gw-ip]").forEach((b) => work(b, () => postJson("/api/v59/dhcp-arp/config", { accept_gateway_macs: { [b.dataset.gwIp]: b.dataset.gwMac } })));
    work(card.querySelector("#v59-trap-toggle"), () => postJson("/api/v59/traps/control", { action: traps.running ? "stop" : "start", port: traps.port }));
    work(card.querySelector("#v59-nf-toggle"), () => postJson("/api/v59/netflow/control", { action: nf.running ? "stop" : "start", port: nf.port || 2055 }));
  }

  keepCard(mountNetIntelCard, "tab-audit");
})();
