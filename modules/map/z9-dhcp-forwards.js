/* Z9 Control Center — Static addresses and port forwards of a device, as the router has them. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;

  function getRouterMeta(data) {
    const d = data || window.LanMapApp?.getData?.();
    return d?.meta?.router && typeof d.meta.router === "object" ? d.meta.router : {};
  }

  function getNodeMacList(node) {
    const out = [];
    const seen = new Set();
    const pushMac = (m) => {
      const norm = String(m || "").trim().toUpperCase();
      if (norm && !seen.has(norm)) {
        seen.add(norm);
        out.push(norm);
      }
    };
    if (Array.isArray(node?.macs)) node.macs.forEach(pushMac);
    if (node?.mac) {
      String(node.mac).split(/[/,;\s]+/).forEach(pushMac);
    }
    return out;
  }

  function resolveNodeDhcpStatic(node, routerMeta) {
    if (!node) return null;
    if (typeof node.dhcpStatic === "boolean") return node.dhcpStatic;
    const staticMacs = routerMeta?.staticMacs;
    if (staticMacs && typeof staticMacs === "object") {
      const macs = getNodeMacList(node);
      for (const m of macs) {
        if (staticMacs[m]) return true;
      }
      if (macs.length && (node.ips || []).length) return false;
    }
    return null;
  }

  window.LanMapDevicePanel.add("tools", 60, { html: (node) => {
    const routerMeta = getRouterMeta();
    const dhcpStaticVal = resolveNodeDhcpStatic(node, routerMeta);
    const pfList = Array.isArray(node.portForwards) ? node.portForwards : [];
    const showDhcpAudit = dhcpStaticVal !== null || pfList.length > 0;
    const pfRows = pfList.map(r => `
      <div class="kv-row">
        <span>${esc(r.name || t("ui.forwardWord", "Forward"))}</span>
        <span>${esc(r.extPort)} → ${esc(r.intPort)}/${esc(r.proto || "TCP")}</span>
      </div>
    `).join("");

    return showDhcpAudit ? `
      <div class="kv-box">
        <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.dhcpPortFwdTitle", "DHCP & Port Forwarding"))}</div>
        ${dhcpStaticVal !== null ? `
          <div class="kv-row">
            <span>${esc(t("ui.dhcpLeaseLbl", "DHCP Lease"))}</span>
            <span style="color:${dhcpStaticVal ? "var(--green)" : "var(--muted)"};font-weight:600">${dhcpStaticVal ? t("textMap.📌 Static DHCP", "📌 Static DHCP") : t("textMap.Dynamic DHCP", "Dynamic DHCP")}</span>
          </div>` : ""}
        ${pfRows}
      </div>
    ` : "";
  } });

  window.LanMapDhcp = { router: getRouterMeta, macs: getNodeMacList, isStatic: resolveNodeDhcpStatic };
})();
