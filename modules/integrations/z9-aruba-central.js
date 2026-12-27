/* Z9 Control Center — HPE Aruba Central: the settings card, the test and the sync. */
(() => {
  "use strict";

  const { serverText, fillFields, onSettings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  const card = window.LanMapIntegrationCard;

  onSettings((res) => {
    const ac = res?.arubaCentral;
    if (ac) {
      fillFields({
        "set-ac-enabled": ac.enabled, "set-ac-url": ac.baseUrl || "https://apigw-prod2.central.arubanetworking.com", "set-ac-cid": ac.clientId,
        "set-ac-token": "", "set-ac-csec": "", "set-ac-rtok": "", "set-ac-autoscan": ac.autoSyncOnScan,
      });
      if (byId("btn-ac-clear-tokens")) byId("btn-ac-clear-tokens").disabled = !(ac.hasAccessToken || ac.hasClientSecret || ac.hasRefreshToken);
    }
    card.badge("set-ac-badge", ac, `${ac?.apCount || 0} AP`);
  });

  card.setup({
    id: "ac", section: "arubaCentral", card: "settings-aruba-central-card", name: "Aruba Central", api: "/api/aruba-central", secrets: ["set-ac-token", "set-ac-csec", "set-ac-rtok"], clearBtn: "btn-ac-clear-tokens", clear: "clearTokens",
    savedKey: "acSaved", savedText: "Aruba Central settings saved.",
    read: () => {
      const out = {
        enabled: Boolean(byId("set-ac-enabled")?.checked),
        baseUrl: (byId("set-ac-url")?.value || "").trim(),
        clientId: (byId("set-ac-cid")?.value || "").trim(),
        autoSyncOnScan: Boolean(byId("set-ac-autoscan")?.checked),
      };
      for (const [k, id] of [["accessToken", "set-ac-token"], ["clientSecret", "set-ac-csec"], ["refreshToken", "set-ac-rtok"]]) {
        const v = (byId(id)?.value || "").trim();
        if (v) out[k] = v;
      }
      return out;
    },
    tested: (res) => serverText("acTested", "Connected. Access points online: {online}/{total}", { online: res.onlineCount || 0, total: res.apCount || 0 }),
    synced: (res) => `${serverText("cliMatched", "Synced. On the map: {matched}/{total}", { matched: (res.matched || 0) + (res.imported || 0), total: res.snapshot?.apCount || 0 })}${card.importedText(res)}`,
  });
})();
