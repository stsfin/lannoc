/* Z9 Control Center — The button that looks for devices answering SSDP / UPnP. */
(() => {
  "use strict";

  const { t, trMsg, askServer } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  window.LanMapCore.press(byId("btn-discover-ssdp"), async () => {
    try {
      const res = await askServer("/api/discover-services", {});
      const list = Array.isArray(res.found) ? res.found : [];
      const nodes = window.LanMapApp?.getData?.()?.nodes || [];
      const who = list.slice(0, 12).map((x) => {
        const name = nodes.find((n) => (n.ips || []).includes(x.ip))?.label || x.server;
        return name ? `${x.ip} (${name})` : x.ip;
      }).join(", ") + (list.length > 12 ? ` +${list.length - 12}` : "");
      window.LanMapApp?.flashBanner?.(`${t("ui.ssdpFound", "🔍 SSDP / UPnP scan found")} ${list.length} ${t("ui.ssdpEndpoints", "responding LAN endpoint(s)")}${who ? `: ${who}` : ""}`, list.length ? 12000 : 4500);
    } catch (err) {
      window.LanMapApp?.flashBanner?.(`${t("ui.ssdpFailed", "⚠ SSDP scan failed:")} ${trMsg(err.message)}`, 4500);
    }
  });
})();
