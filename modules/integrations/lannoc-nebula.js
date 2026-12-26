/* Z9 Control Center — Zyxel Nebula: the settings card, the test and the sync. */
(() => {
  "use strict";

  const { serverText, problemsText, fillFields, onSettings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  const card = window.LanMapIntegrationCard;

  onSettings((res) => {
    const nb = res?.nebula;
    if (nb) {
      fillFields({
        "set-nebula-enabled": nb.enabled, "set-nebula-org": nb.orgId, "set-nebula-site": nb.siteId, "set-nebula-key": "",
        "set-nebula-autoscan": nb.autoSyncOnScan,
      });
      if (byId("btn-nebula-clear-key")) byId("btn-nebula-clear-key").disabled = !nb.hasApiKey;
    }
    card.badge("set-nebula-badge", nb, nb?.deviceCount || 0);
  });

  card.setup({
    id: "nebula", section: "nebula", card: "settings-nebula-card", name: "Zyxel Nebula", api: "/api/nebula", secrets: ["set-nebula-key"], clearBtn: "btn-nebula-clear-key", clear: "clearApiKey",
    savedKey: "nebulaSaved", savedText: "Zyxel Nebula settings saved.",
    read: () => {
      const out = {
        enabled: Boolean(byId("set-nebula-enabled")?.checked),
        orgId: (byId("set-nebula-org")?.value || "").trim(),
        siteId: (byId("set-nebula-site")?.value || "").trim(),
        autoSyncOnScan: Boolean(byId("set-nebula-autoscan")?.checked),
      };
      const k = (byId("set-nebula-key")?.value || "").trim();
      if (k) out.apiKey = k;
      return out;
    },
    tested: (res) => `${serverText("nebTested", "Connected. Sites: {sites} · devices online: {online}/{total}", { sites: res.siteCount || 0, online: res.onlineCount || 0, total: res.deviceCount || 0 })}${res.warning ? ` · ${problemsText([res.warning])}` : ""}`,
    synced: (res) => {
      const topo = res.topologyResult || {};
      const links = topo.links > 0 ? ` · ${topo.source === "api"
        ? serverText("nebulaTopoApi", "Topology: {n} link(s) from Nebula.", { n: topo.links })
        : serverText("nebulaTopoInferred", "Topology: {n} link(s) inferred (gateway → switch → AP).", { n: topo.links })}` : "";
      return `${serverText("cliMatched", "Synced. On the map: {matched}/{total}", { matched: (res.matched || 0) + (res.imported || 0), total: res.snapshot?.deviceCount || 0 })}${card.importedText(res)}${res.snapshot?.warning ? ` · ${problemsText([res.snapshot.warning])}` : ""}${links}`;
    },
  });
})();
