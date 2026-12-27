/* Z9 Control Center — Athom Homey Pro: the settings card, the test and the sync. */
(() => {
  "use strict";

  const { t, serverText, showBoxMsg, askServer, cardButton, clearButton, fillFields, onSettings, saveSettings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  onSettings((res) => {
    const hm = res?.homey;
    if (hm) {
      fillFields({
        "set-homey-enabled": hm.enabled, "set-homey-host": hm.host, "set-homey-port": hm.port || 80, "set-homey-https": hm.https,
        "set-homey-token": "", "set-homey-sync-map": hm.syncToMap !== false, "set-homey-autoscan": hm.autoSyncOnScan,
      });
      if (byId("btn-homey-clear-token")) byId("btn-homey-clear-token").disabled = !hm.hasToken;
      const hmB = byId("set-homey-badge");
      if (hmB) {
        hmB.className = "badge";
        if (!hm.enabled) hmB.textContent = t("ui.disabledLabel", "Disabled");
        else if (hm.connected) { hmB.classList.add("ok"); hmB.textContent = `${t("ui.connectedLabel", "Connected")} (${hm.deviceCount || 0})`; }
        else if (hm.configured) { hmB.classList.add("ok"); hmB.textContent = t("ui.configuredLabel", "Configured"); }
        else hmB.textContent = t("ui.notConfiguredLabel", "Not Configured");
      }
    }
  });

  const showHomeyMsg = (kind, text) => showBoxMsg("set-homey-msg", kind, text);
  const readHomeyPayload = () => {
    const out = {
      enabled: Boolean(byId("set-homey-enabled")?.checked),
      host: (byId("set-homey-host")?.value || "").trim(),
      port: Number(byId("set-homey-port")?.value || 80) || 80,
      https: Boolean(byId("set-homey-https")?.checked),
      syncToMap: Boolean(byId("set-homey-sync-map")?.checked),
      autoSyncOnScan: Boolean(byId("set-homey-autoscan")?.checked),
    };
    const tok = (byId("set-homey-token")?.value || "").trim();
    if (tok) out.token = tok;
    return out;
  };
  cardButton("btn-homey-save", "set-homey-msg", async () => {
    await saveSettings("settings-homey-card", { homey: readHomeyPayload() });
    showHomeyMsg("ok", serverText("homeySaved", "Homey settings saved."));
  });
  clearButton("btn-homey-clear-token", "set-homey-msg", () => "Homey", { homey: { clearToken: true } }, () => serverText("shKeyCleared", "The saved key was removed."));
  cardButton("btn-homey-test", "set-homey-msg", async () => {
    const res = await askServer("/api/homey/test", { homey: readHomeyPayload() });
    showHomeyMsg("ok", `${serverText("connectedLabel", "Connected")}: ${res.name || "Homey"} (v${res.version || "?"} · ${res.reachableCount || 0}/${res.deviceCount || 0} ${serverText("deviceWord", "device(s)")} ${serverText("onlineWord", "online")}).`);
  }, ["testingBtn", "⏳ Testing…"]);
  cardButton("btn-homey-sync", "set-homey-msg", async () => {
    const res = await askServer("/api/homey/sync", {});
    window.LanMapIntegrationCard.showOnMap(res);
    showHomeyMsg("ok", `${serverText("swosSyncedWord", "Synced")} Homey: ${res.deviceCount || 0} ${serverText("deviceWord", "device(s)")} (+${res.added || 0} ${serverText("addedWord", "added")}, ${res.updated || 0} ${serverText("updatedWord", "updated")}).`);
  }, ["syncingBtn", "⏳ Syncing..."]);
  cardButton("btn-homey-clear-nodes", "set-homey-msg", async () => {
    const label = byId("btn-homey-clear-nodes").textContent.trim();
    if (!(await window.LanMapUI.confirm(`${label}?`, { danger: true, confirmText: label }))) return;
    const res = await askServer("/api/homey/clear-nodes", {});
    window.LanMapIntegrationCard.showOnMap(res);
    showHomeyMsg("ok", serverText("homeyRemovedMap", "Removed {n} Homey sub-device(s) from map.", { n: res.removedCount || 0 }) + window.LanMapDirigera.syncOffNote(res, "set-homey-sync-map"));
  });
})();
