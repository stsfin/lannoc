/* Z9 Control Center — The list of devices as a CSV or Markdown file. */
(() => {
  "use strict";

  const { t, saveFile } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  function csvCell(val) {
    let s = val === null || val === undefined ? "" : String(val);
    if (/^[=+\-@\t\r]/.test(s) && Number.isNaN(Number(s))) s = `'${s}`; // a spreadsheet would run it as a formula
    if (/[",\r\n]/.test(s)) {
      return `"${s.replace(/"/g, "\"\"")}"`;
    }
    return s;
  }

  function formatPortForwardsShort(pfList) {
    if (!Array.isArray(pfList) || !pfList.length) return "";
    return pfList.map(r => `${r.name || "Rule"}:${r.extPort}->${r.intPort}/${r.proto || "TCP"}`).join("; ");
  }

  function exportCsv() {
    const data = window.LanMapApp?.getData?.() || { meta: {}, nodes: [], links: [] };
    const routerMeta = window.LanMapDhcp.router(data);
    const headers = [
      "ID",
      "Label",
      "Category",
      "Room",
      "IPs",
      "MAC",
      "Vendor",
      "MAC Company",
      "Online",
      "Ping (ms)",
      "DHCP Type",
      "Ports",
      "Services",
      "Port Forwards",
      "Wi-Fi AP",
      "RSSI (dBm)",
      "Notes"
    ];

    const nodes = [...(data.nodes || [])].sort((a, b) => {
      const ra = a.room || "zzz";
      const rb = b.room || "zzz";
      if (ra !== rb) return ra.localeCompare(rb);
      return (a.label || "").localeCompare(b.label || "");
    });

    const lines = [headers.map(csvCell).join(",")];
    for (const n of nodes) {
      const st = window.LanMapDhcp.isStatic(n, routerMeta);
      const dhcpText = st === true ? "Static" : (st === false ? "Dynamic" : "");
      const onlineState = window.LanMapApp?.getNodeOnlineState ? window.LanMapApp.getNodeOnlineState(n) : n.online;
      const statusText = typeof onlineState === "boolean" ? (onlineState ? "Online" : "Offline") : "Layer 2";
      const svcs = Array.isArray(n.services)
        ? n.services.map(s => `${s.name || s.proto}:${s.port}(${s.ok ? "UP" : "DOWN"})`).join("; ")
        : "";
      const row = [
        n.id || "",
        n.label || "",
        n.category || "",
        n.room || "",
        (n.ips || []).join("; "),
        window.LanMapDhcp.macs(n).join("; "),
        n.vendor || "",
        n.macInfo?.company || "",
        statusText,
        n.pingMs !== null && n.pingMs !== undefined ? n.pingMs : "",
        dhcpText,
        (n.ports || []).join("; "),
        svcs,
        formatPortForwardsShort(n.portForwards),
        n.wifi?.apLabel || "",
        n.wifi && typeof n.wifi.rssi === "number" ? n.wifi.rssi : "",
        n.notes || ""
      ];
      lines.push(row.map(csvCell).join(","));
    }

    const csv = lines.join("\r\n");
    saveFile("lan-inventory.csv", new Blob(["\ufeff", csv], { type: "text/csv;charset=utf-8" })); // Excel needs the mark to read ä and š
    window.LanMapApp?.flashBanner?.((t("ui.exportedCsvBanner", "📄 Exported lan-inventory.csv ({n} devices)")).replace("{n}", String(nodes.length)), 3500);
    return csv;
  }

  function mdCell(val) {
    return String(val === null || val === undefined ? "" : val)
      .replace(/\|/g, "\\|")
      .replace(/\r?\n/g, " ")
      .trim();
  }

  function exportMarkdown() {
    const data = window.LanMapApp?.getData?.() || { meta: {}, nodes: [], links: [] };
    const nodes = [...(data.nodes || [])];
    const links = [...(data.links || [])];
    const routerMeta = window.LanMapDhcp.router(data);
    const byIdMap = new Map(nodes.map(n => [n.id, n]));

    const nodeOnlineState = (n) => (window.LanMapApp?.getNodeOnlineState ? window.LanMapApp.getNodeOnlineState(n) : n.online);
    const onlineCount = nodes.filter(n => nodeOnlineState(n) === true).length;
    const offlineCount = nodes.filter(n => nodeOnlineState(n) === false).length;
    const confirmedLinks = links.filter(l => l.confirmed).length;

    const out = [];
    out.push(`# ${data.meta?.name || "LAN Network Inventory"}`);
    out.push("");
    out.push(`- **Subnet:** \`${data.meta?.subnet || "—"}\``);
    out.push(`- **Gateway:** \`${data.meta?.gateway || "—"}\``);
    out.push(`- **Topology Version:** v${data.meta?.version || 1}`);
    out.push(`- **Last Scan:** ${window.LanMapApp?.formatScanTime ? window.LanMapApp.formatScanTime(data.meta?.scannedAt) : (data.meta?.scannedAt || "N/A")}`);
    out.push(`- **Exported:** ${new Date().toISOString()}`);
    out.push(`- **Summary:** ${nodes.length} devices (${onlineCount} online, ${offlineCount} offline) · ${confirmedLinks}/${links.length} confirmed links`);
    if (routerMeta.model) {
      const poolText = routerMeta.dhcpPool?.start && routerMeta.dhcpPool?.end
        ? ` · DHCP Pool \`${routerMeta.dhcpPool.start}–${routerMeta.dhcpPool.end}\``
        : "";
      out.push(`- **Router:** ${routerMeta.model}${routerMeta.fwver ? ` (FW ${routerMeta.fwver})` : ""}${poolText}`);
    }
    out.push("");

    // Summary Table
    out.push("## Inventory Summary");
    out.push("");
    out.push("| Device | Category | Room | IP(s) | MAC | Vendor / MAC Info | Status | DHCP | Ports |");
    out.push("| --- | --- | --- | --- | --- | --- | --- | --- | --- |");

    const sortedNodes = [...nodes].sort((a, b) => {
      const ra = a.room || "zzz";
      const rb = b.room || "zzz";
      if (ra !== rb) return ra.localeCompare(rb);
      return (a.label || "").localeCompare(b.label || "");
    });

    for (const n of sortedNodes) {
      const macs = window.LanMapDhcp.macs(n).join(", ");
      const macVendor = n.macInfo?.company
        ? `${n.macInfo.company}${n.macInfo.country ? ` [${n.macInfo.country}]` : ""}`
        : "";
      const vendorText = [n.vendor, macVendor && macVendor !== n.vendor ? `(${macVendor})` : ""].filter(Boolean).join(" ");
      const onlineState = nodeOnlineState(n);
      const statusText = typeof onlineState === "boolean"
        ? (onlineState ? `Online${n.pingMs != null ? ` (${n.pingMs}ms)` : ""}` : "Offline")
        : "Layer 2";
      const st = window.LanMapDhcp.isStatic(n, routerMeta);
      const dhcpText = st === true ? "Static" : (st === false ? "Dynamic" : "—");
      out.push(
        `| ${mdCell(n.label || n.id)} | ${mdCell(n.category || "")} | ${mdCell(n.room || "—")} | ${mdCell((n.ips || []).join(", ") || "—")} | ${mdCell(macs || "—")} | ${mdCell(vendorText || "—")} | ${mdCell(statusText)} | ${mdCell(dhcpText)} | ${mdCell((n.ports || []).join(", ") || "—")} |`
      );
    }
    out.push("");

    // Switch Ports
    const switches = sortedNodes.filter(n => ["switch", "unmanaged_switch"].includes(n.category));
    if (switches.length) {
      out.push("## Switch Ports");
      out.push("");
      for (const sw of switches) {
        const stats = window.LanMapApp?.getSwitchPortStats?.(sw);
        const capInfo = stats ? `${stats.used}/${stats.capacity} ports used` : "Switch";
        out.push(`### ${sw.label || sw.id} (${capInfo})`);
        if (sw.room || sw.vendor) {
          out.push(`- Location: ${sw.room || "Unassigned"}${sw.vendor ? ` · Hardware: ${sw.vendor}` : ""}`);
        }
        const swLinks = links.filter(l => l.from === sw.id || l.to === sw.id);
        if (!swLinks.length) {
          out.push("- _No links connected_");
        } else {
          for (const l of swLinks) {
            const isFrom = l.from === sw.id;
            const peer = byIdMap.get(isFrom ? l.to : l.from);
            const swPort = isFrom ? l.srcPort : l.dstPort;
            const portTxt = swPort ? `Port ${swPort}` : "Unassigned port";
            out.push(`- **${portTxt}** → ${peer ? (peer.label || peer.id) : "?"} (\`${l.label || l.type}\`${l.confirmed ? "" : ", unconfirmed"})`);
          }
        }
        out.push("");
      }
    }

    // Room Groups
    out.push("## Devices by Room");
    out.push("");
    const byRoom = new Map();
    for (const n of sortedNodes) {
      const r = n.room || "Unassigned";
      if (!byRoom.has(r)) byRoom.set(r, []);
      byRoom.get(r).push(n);
    }
    for (const [room, roomNodes] of byRoom.entries()) {
      out.push(`### ${room} (${roomNodes.length})`);
      out.push("");
      for (const n of roomNodes) {
        const ips = (n.ips || []).join(", ") || "No IP";
        const macs = window.LanMapDhcp.macs(n).join(", ") || "No MAC";
        const macVendorParts = [];
        if (n.macInfo?.company) macVendorParts.push(n.macInfo.company);
        if (n.macInfo?.country) macVendorParts.push(n.macInfo.country);
        if (n.macInfo?.isRand) macVendorParts.push("Randomized MAC");
        const macDetails = macVendorParts.length ? ` · OUI: ${macVendorParts.join(" / ")}` : "";
        const st = window.LanMapDhcp.isStatic(n, routerMeta);
        const dhcpNote = st === true ? " · Static DHCP" : (st === false ? " · Dynamic DHCP" : "");
        const pfNote = Array.isArray(n.portForwards) && n.portForwards.length
          ? ` · Port Forwards: ${formatPortForwardsShort(n.portForwards)}`
          : "";
        out.push(`- **${n.label || n.id}** (\`${ips}\` · \`${macs}\`${macDetails}${dhcpNote}${pfNote})`);
        if (n.notes) out.push(`  - Notes: ${n.notes.replace(/\r?\n/g, " ")}`);
      }
      out.push("");
    }

    // Static DHCP & Port-Forward Audit
    const staticNodes = sortedNodes.filter(n => window.LanMapDhcp.isStatic(n, routerMeta) === true);
    const pfEntries = [];
    for (const n of sortedNodes) {
      for (const r of (n.portForwards || [])) {
        pfEntries.push({
          device: n.label || n.id,
          intIp: r.intIp || (n.ips || [])[0] || "—",
          ...r
        });
      }
    }
    if (staticNodes.length || pfEntries.length) {
      out.push("## Static DHCP & Port-Forward Audit");
      out.push("");
      if (pfEntries.length) {
        out.push("| Rule | External Port | Target Device | Internal IP:Port | Protocol |");
        out.push("| --- | --- | --- | --- | --- |");
        for (const r of pfEntries) {
          out.push(`| ${mdCell(r.name || "Rule")} | ${mdCell(r.extPort)} | ${mdCell(r.device)} | ${mdCell(`${r.intIp}:${r.intPort}`)} | ${mdCell(r.proto || "TCP")} |`);
        }
        out.push("");
      }
      if (staticNodes.length) {
        out.push(`**Static DHCP Reservations (${staticNodes.length}):** ` + staticNodes.map(n => `${n.label} (${(n.ips || [])[0] || n.mac || n.id})`).join(", "));
        out.push("");
      }
    }

    const md = out.join("\n");
    saveFile("lan-inventory.md", new Blob([md], { type: "text/markdown;charset=utf-8" }));
    window.LanMapApp?.flashBanner?.((t("ui.exportedMdBanner", "📝 Exported lan-inventory.md ({n} devices)")).replace("{n}", String(nodes.length)), 3500);
    return md;
  }

  byId("btn-export-csv")?.addEventListener("click", exportCsv);
  byId("btn-export-md")?.addEventListener("click", exportMarkdown);
})();
