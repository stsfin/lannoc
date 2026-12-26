/* Z9 Control Center — What modems, switches, controllers and servers report about themselves, in the side panel of a device. */
(() => {
  "use strict";

  const { t, esc, serverText } = window.LanMapCore;

  window.LanMapDevicePanel.add("top", 60, { html: (node) => `
      ${node.sagemcom && typeof node.sagemcom === "object" ? (() => {
        const sg = node.sagemcom;
        const upH = sg.uptimeSec ? `${Math.floor(sg.uptimeSec / 3600)}h ${Math.floor((sg.uptimeSec % 3600) / 60)}m` : "—";
        const dsRows = (Array.isArray(sg.dsChannels) ? sg.dsChannels : []).slice(0, 8).map(c =>
          `<div class="kv-row" style="font-size:10.5px"><span>DS #${esc(c.id ?? "?")} (${esc(c.freqMhz ?? "?")} MHz)</span><span>${esc(c.powerDbmv ?? "—")} dBmV · ${esc(c.snrDb ?? "—")} dB</span></div>`
        ).join("");
        const usRows = (Array.isArray(sg.usChannels) ? sg.usChannels : []).slice(0, 4).map(c =>
          `<div class="kv-row" style="font-size:10.5px"><span>US #${esc(c.id ?? "?")} (${esc(c.freqMhz ?? "?")} MHz)</span><span>${esc(c.powerDbmv ?? "—")} dBmV · ${esc(c.modulation || "")}</span></div>`
        ).join("");
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">${esc(t("ui.sagemcomIntTitle", "📶 Sagemcom Integration"))}</div>
          <div class="kv-row"><span>${esc(t("ui.modelFwLabel", "Model / FW"))}</span><span>${esc(sg.model || "F-3896")}${sg.firmwareVersion ? ` · ${esc(sg.firmwareVersion)}` : ""}</span></div>
          <div class="kv-row"><span>${esc(t("ui.uptimeLabel", "Uptime"))}</span><span>${esc(upH)}</span></div>
          <div class="kv-row"><span>${esc(t("ui.downstreamLabel", "Downstream"))}</span><span>${esc(sg.dsCount || 0)} ch · ${esc(sg.avgDsSnrDb ?? "—")} dB SNR · ${esc(sg.avgDsPowerDbmv ?? "—")} dBmV</span></div>
          <div class="kv-row"><span>${esc(t("ui.upstreamLabel", "Upstream"))}</span><span>${esc(sg.usCount || 0)} ch · ${esc(sg.avgUsPowerDbmv ?? "—")} dBmV</span></div>
          <div class="kv-row"><span>${esc(t("ui.uncorrectablesLabel", "Uncorrectables"))}</span><span style="color:${(sg.uncorrectables || 0) > 0 ? "var(--amber)" : "var(--green)"}">${esc(sg.uncorrectables ?? 0)}</span></div>
          ${dsRows || usRows ? `<div style="margin-top:6px;border-top:1px solid var(--border);padding-top:4px">${dsRows}${usRows}</div>` : ""}
        </div>`;
      })() : ""}
      ${node.snmp && typeof node.snmp === "object" ? (() => {
        const sn = node.snmp;
        const upH = sn.uptimeSec ? `${Math.floor(sn.uptimeSec / 3600)}h ${Math.floor((sn.uptimeSec % 3600) / 60)}m` : "—";
        const cRows = (Array.isArray(sn.custom) ? sn.custom : []).map(q =>
          `<div class="kv-row" style="font-size:10.5px"><span>${esc(q.label || q.oid)}</span><span>${q.error ? `<span style="color:var(--red)">${esc(serverText(q.error_key, q.error, q.error_params))}</span>` : `${esc(q.value ?? "—")}${q.unit ? ` ${esc(q.unit)}` : ""}`}</span></div>`
        ).join("");
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">${esc(t("ui.snmpHealthTitle", "📡 SNMP Health"))}</div>
          ${sn.sysName ? `<div class="kv-row"><span>sysName</span><span>${esc(sn.sysName)}</span></div>` : ""}
          ${sn.sysDescr ? `<div class="kv-row"><span>sysDescr</span><span style="max-width:190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(sn.sysDescr)}">${esc(sn.sysDescr)}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.uptimeLabel", "Uptime"))}</span><span>${esc(upH)}</span></div>
          <div class="kv-row"><span>${esc(t("ui.interfacesLabel", "Interfaces"))}</span><span>${esc(sn.ifUp ?? 0)} / ${esc(sn.ifTotal ?? 0)} ${esc(t("ui.upLower", "up"))}</span></div>
          ${cRows ? `<div style="margin-top:6px;border-top:1px solid var(--border);padding-top:4px">${cRows}</div>` : ""}
        </div>`;
      })() : ""}
      ${node.ilo && typeof node.ilo === "object" ? (() => {
        const il = node.ilo;
        const bmcTitle = il.bmcKind === "idrac" ? "🖥 Dell iDRAC (Redfish)" : t("ui.hpIloTitle", "🖥 HP iLO (Redfish)");
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">${esc(bmcTitle)}</div>
          <div class="kv-row"><span>${esc(t("ui.modelWord", "Model"))}</span><span>${esc(il.model || "—")}</span></div>
          ${il.iloVersion ? `<div class="kv-row"><span>${il.bmcKind === "idrac" ? "iDRAC FW" : "iLO FW"}</span><span>${esc(il.iloVersion)}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.powerHealthLabel", "Power / Health"))}</span><span style="color:${il.health === "OK" ? "var(--green)" : il.health ? "var(--amber)" : "inherit"}">${esc(il.powerState || "—")} · ${esc(il.health || "—")}</span></div>
          ${il.cpuCount || il.memoryGiB ? `<div class="kv-row"><span>${esc(t("ui.computeLabel", "Compute"))}</span><span>${esc(il.cpuCount || 0)} CPU · ${esc(il.memoryGiB ?? "—")} GiB</span></div>` : ""}
          ${il.inletTempC != null || il.maxTempC != null ? `<div class="kv-row"><span>${esc(t("ui.thermalLabel", "Thermal"))}</span><span>${esc(t("ui.inletWord", "Inlet"))} ${esc(il.inletTempC ?? "—")}°C · ${esc(t("ui.maxWord", "Max"))} ${esc(il.maxTempC ?? "—")}°C</span></div>` : ""}
          ${il.powerWatts != null ? `<div class="kv-row"><span>${esc(t("ui.powerDrawLabel", "Power Draw"))}</span><span>${esc(il.powerWatts)} W</span></div>` : ""}
        </div>`;
      })() : ""}
      ${node.ups && typeof node.ups === "object" ? (() => {
        const u = node.ups;
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">🔋 UPS (${esc(u.protocol || "NUT")})</div>
          ${u.model ? `<div class="kv-row"><span>${esc(t("ui.modelWord", "Model"))}</span><span>${esc(u.model)}</span></div>` : ""}
          ${u.status ? `<div class="kv-row"><span>${esc(t("ui.statusLabel", "Status"))}</span><span>${esc(u.status)}</span></div>` : ""}
          ${u.chargePct != null ? `<div class="kv-row"><span>${esc(t("ui.batteryLabel", "Battery"))}</span><span>${esc(u.chargePct)}%${u.loadPct != null ? ` · ${esc(t("ui.loadWord", "Load"))} ${esc(u.loadPct)}%` : ""}</span></div>` : ""}
          ${u.powerWatts != null ? `<div class="kv-row"><span>${esc(t("ui.powerDrawLabel", "Power Draw"))}</span><span><strong>${esc(u.powerWatts)} W</strong></span></div>` : ""}
        </div>`;
      })() : ""}
      ${node.swos && typeof node.swos === "object" ? (() => {
        const sw = node.swos;
        const upH = sw.uptimeSec ? `${Math.floor(sw.uptimeSec / 3600)}h ${Math.floor((sw.uptimeSec % 3600) / 60)}m` : "—";
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">⚡ MikroTik SwOS</div>
          <div class="kv-row"><span>${esc(t("ui.boardVerLabel", "Board / Ver"))}</span><span>${esc(sw.board || "SwOS")}${sw.version ? ` · v${esc(sw.version)}` : ""}</span></div>
          ${sw.serial ? `<div class="kv-row"><span>${esc(t("ui.serialLabel", "Serial"))}</span><span>${esc(sw.serial)}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.uptimeLabel", "Uptime"))}</span><span>${esc(upH)}</span></div>
          <div class="kv-row"><span>${esc(t("ui.portsUpLabel", "Ports Up"))}</span><span>${esc(sw.upCount ?? 0)} / ${esc(sw.portCount ?? 0)}${sw.sfpCount ? ` (${esc(sw.sfpCount)} SFP+)` : ""}</span></div>
          ${sw.tempC != null ? `<div class="kv-row"><span>${esc(t("ui.temperatureWord", "Temperature"))}</span><span>${esc(sw.tempC)} °C</span></div>` : ""}
        </div>`;
      })() : ""}
      ${node.routeros && typeof node.routeros === "object" ? (() => {
        const ros = node.routeros;
        const upH = ros.uptimeSec ? `${Math.floor(ros.uptimeSec / 3600)}h ${Math.floor((ros.uptimeSec % 3600) / 60)}m` : "—";
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">🛰 MikroTik RouterOS</div>
          <div class="kv-row"><span>${esc(t("ui.identityBoardLabel", "Identity / Board"))}</span><span>${esc(ros.identity || "MikroTik")} · ${esc(ros.board || "RouterOS")}</span></div>
          ${ros.version ? `<div class="kv-row"><span>${esc(t("ui.versionLabel", "Version"))}</span><span>v${esc(ros.version)}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.uptimeLabel", "Uptime"))}</span><span>${esc(upH)}</span></div>
          ${ros.cpuLoad != null || ros.memPct != null ? `<div class="kv-row"><span>${esc(t("ui.cpuRamLabel", "CPU / RAM"))}</span><span>${esc(ros.cpuLoad ?? "—")}% · ${esc(ros.memPct ?? "—")}%</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.interfacesUpLabel", "Interfaces Up"))}</span><span>${esc(ros.upCount ?? 0)} / ${esc(ros.portCount ?? 0)}</span></div>
        </div>`;
      })() : ""}
      ${node.nebula && typeof node.nebula === "object" ? (() => {
        const nb = node.nebula;
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">☁ Zyxel Nebula</div>
          <div class="kv-row"><span>${esc(t("ui.modelTypeLabel", "Model / Type"))}</span><span>${esc(nb.model || "—")}${nb.type ? ` (${esc(nb.type)})` : ""}</span></div>
          ${nb.siteName ? `<div class="kv-row"><span>${esc(t("ui.siteLabel", "Site"))}</span><span>${esc(nb.siteName)}</span></div>` : ""}
          ${nb.firmware ? `<div class="kv-row"><span>${esc(t("ui.firmwareLabel", "Firmware"))}</span><span>${esc(nb.firmware)}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.statusLabel", "Status"))}</span><span>${esc(nb.status || "—")}${nb.clients != null ? ` · ${esc(nb.clients)} ${esc(t("ui.clientsLower", "clients"))}` : ""}</span></div>
        </div>`;
      })() : ""}
      ${node.aruba && typeof node.aruba === "object" ? (() => {
        const ar = node.aruba;
        const poe = (Array.isArray(node.switchPorts) ? node.switchPorts : []).map((p) => Number(p?.poeWatts) || 0).filter((w) => w > 0);
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">🔷 HP Aruba Switch</div>
          <div class="kv-row"><span>${esc(t("ui.modelWord", "Model"))}</span><span>${esc(ar.model || "HPE Aruba")}</span></div>
          ${ar.firmware ? `<div class="kv-row"><span>${esc(t("ui.firmwareLabel", "Firmware"))}</span><span>${esc(ar.firmware)}</span></div>` : ""}
          ${ar.serial ? `<div class="kv-row"><span>${esc(t("ui.serialLabel", "Serial"))}</span><span>${esc(ar.serial)}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.portsUpLabel", "Ports Up"))}</span><span>${esc(ar.upCount ?? 0)} / ${esc(ar.portCount ?? 0)}</span></div>
          ${poe.length ? `<div class="kv-row"><span>PoE</span><span>${esc(Math.round(poe.reduce((a, b) => a + b, 0) * 10) / 10)} W · ${esc(t("ui.v24ColPorts", "Ports"))} ${esc(poe.length)}</span></div>` : ""}
        </div>`;
      })() : ""}
      ${node.arubaCentral && typeof node.arubaCentral === "object" ? (() => {
        const ac = node.arubaCentral;
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">📶 HPE Aruba Central</div>
          <div class="kv-row"><span>${esc(t("ui.modelWord", "Model"))}</span><span>${esc(ac.model || "Aruba AP")}</span></div>
          ${ac.firmware ? `<div class="kv-row"><span>${esc(t("ui.firmwareLabel", "Firmware"))}</span><span>${esc(ac.firmware)}</span></div>` : ""}
          ${ac.site || ac.group ? `<div class="kv-row"><span>${esc(t("ui.siteGroupLabel", "Site / Group"))}</span><span>${esc([ac.site, ac.group].filter(Boolean).join(" · "))}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.statusClientsLabel", "Status / Clients"))}</span><span>${esc(ac.status || "—")} · ${esc(ac.clientCount ?? 0)} ${esc(t("ui.clientsLower", "clients"))}</span></div>
          ${ac.cpuPct != null ? `<div class="kv-row"><span>CPU</span><span>${esc(ac.cpuPct)}%</span></div>` : ""}
        </div>`;
      })() : ""}
      ${node.homey && typeof node.homey === "object" ? (() => {
        const hm = node.homey;
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">🏠 Athom Homey</div>
          <div class="kv-row"><span>${esc(t("ui.modelFwLabel", "Model / FW"))}</span><span>${esc(hm.model || "Homey Pro")}${hm.version ? ` · v${esc(hm.version)}` : ""}</span></div>
          <div class="kv-row"><span>${esc(t("ui.devicesWord", "Devices"))}</span><span>${esc(hm.reachableCount ?? 0)} / ${esc(hm.deviceCount ?? 0)} ${esc(t("ui.onlineLower", "online"))}</span></div>
          ${hm.lowBatteryCount ? `<div class="kv-row"><span>${esc(t("ui.lowBatteryLabel", "Low Battery"))}</span><span style="color:var(--amber)">${esc(hm.lowBatteryCount)} ${esc(t("ui.deviceCountSuffix", "device(s)"))}</span></div>` : ""}
        </div>`;
      })() : ""}
    ` });
})();
