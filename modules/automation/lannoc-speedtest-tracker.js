/* Z9 Control Center — Speedtest Tracker: the settings card, the test and the sync of its results. */
(() => {
  "use strict";

  const { serverText, showBoxMsg, askServer, cardButton, clearButton, fillFields, onSettings, saveSettings, statusBadge } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  onSettings((res) => {
    const st = res?.speedtestTracker;
    if (st) {
      fillFields({
        "set-st-enabled": st.enabled, "set-st-host": st.host, "set-st-port": st.port || 80, "set-st-token": "", "set-st-https": st.https,
        "set-st-autoscan": st.autoSyncOnScan !== false, "set-st-use-isp": st.useForIspTest,
      });
      if (byId("btn-st-clear-token")) byId("btn-st-clear-token").disabled = !st.hasToken;
      statusBadge("set-st-badge", st.enabled, st.host);
    }
  });

  const readStPayload = () => {
    const host = (byId("set-st-host")?.value || "").trim();
    const port = Number(byId("set-st-port")?.value || 80) || 80;
    const https = Boolean(byId("set-st-https")?.checked);
    const token = (byId("set-st-token")?.value || "").trim();
    const enabled = Boolean(byId("set-st-enabled")?.checked);
    const autoSyncOnScan = Boolean(byId("set-st-autoscan")?.checked);
    const useForIspTest = Boolean(byId("set-st-use-isp")?.checked);
    const out = { enabled, host, port, https, autoSyncOnScan, useForIspTest };
    if (token) out.token = token;
    return out;
  };
  const showStMsg = (kind, text) => showBoxMsg("set-st-msg", kind, text);
  cardButton("btn-st-save", "set-st-msg", async () => {
    await saveSettings("settings-speedtest-card", { speedtestTracker: readStPayload() });
    showStMsg("ok", serverText("stSaved", "Speedtest Tracker settings saved."));
  });
  clearButton("btn-st-clear-token", "set-st-msg", () => "Speedtest Tracker", { speedtestTracker: { clearToken: true } }, () => serverText("stTokenCleared", "Speedtest Tracker token cleared."));
  cardButton("btn-st-test", "set-st-msg", async () => {
    const res = await askServer("/api/speedtest-tracker/test", { speedtestTracker: readStPayload() });
    const l = res.latest || {};
    showStMsg("ok", `${serverText("connectedLabel", "Connected")} (${res.count || 0} ${serverText("resultWord", "result(s)")}): ↓ ${l.mbps ?? "—"} / ↑ ${l.uploadMbps ?? "—"} Mbps · ${l.latencyMs ?? "—"} ms.`);
  }, ["testingBtn", "⏳ Testing…"]);
  cardButton("btn-st-sync", "set-st-msg", async () => {
    const res = await askServer("/api/speedtest-tracker/sync", { speedtestTracker: readStPayload() });
    const l = res.latest || {};
    window.dispatchEvent(new CustomEvent("lanmap:speedtest", { detail: "sync" }));
    showStMsg("ok", serverText("stSyncedHist", "Synced {n} result(s) into ISP Speedtest History (latest ↓ {down} / ↑ {up} Mbps).", { n: res.count || 0, down: l.mbps ?? "—", up: l.uploadMbps ?? "—" }));
  }, ["syncingBtn", "⏳ Syncing..."]);
})();
