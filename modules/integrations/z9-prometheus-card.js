/* Z9 Control Center — Settings card for Prometheus and Grafana: the address, the scrape configuration and a dashboard. */
(() => {
  "use strict";

  const urlInp = document.getElementById("prom-metrics-url");
  const msgEl = document.getElementById("set-prom-msg");
  const showMsg = (ok, txt) => {
    if (!msgEl) return;
    msgEl.className = `settings-msg ${ok ? "ok" : "err"}`;
    msgEl.textContent = txt;
    msgEl.classList.remove("hidden");
  };
  const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
  if (urlInp) {
    urlInp.value = "";
    urlInp.placeholder = `${location.protocol === "https:" ? "https" : "http"}://<z9-host>/metrics`;
  }
  document.getElementById("btn-copy-prom-url")?.addEventListener("click", async () => {
    const origin = (location.origin && location.origin !== "null") ? location.origin : "http://127.0.0.1:8765";
    const val = urlInp?.value || `${origin}/metrics`;
    try {
      await navigator.clipboard.writeText(val);
      showMsg(true, t("ui.promUrlCopied", "✓ Metrics URL copied to clipboard."));
    } catch {
      urlInp?.select();
      showMsg(true, val);
    }
  });
  document.getElementById("btn-copy-prom-cfg")?.addEventListener("click", async () => {
    const host = location.host || "127.0.0.1:8765";
    const scheme = location.protocol === "https:" ? "https" : "http";
    const yml = [
      "scrape_configs:",
      "  - job_name: 'z9'",
      `    scheme: ${scheme}`,
      "    scrape_interval: 30s",
      "    metrics_path: '/metrics'",
      "    authorization:",
      "      credentials: '<YOUR_Z9_API_KEY>'",
      ...(scheme === "https" ? ["    # Only for a self-signed certificate:", "    # tls_config:", "    #   insecure_skip_verify: true"] : []),
      "    static_configs:",
      `      - targets: ['${host}']`
    ].join("\n");
    try {
      await navigator.clipboard.writeText(yml);
      showMsg(true, t("ui.promCfgCopied", "✓ prometheus.yml scrape config copied to clipboard."));
    } catch {
      showMsg(false, t("ui.clipboardErr", "Could not access clipboard."));
    }
  });
  document.getElementById("btn-dl-grafana-json")?.addEventListener("click", () => {
    const dashboard = {
      title: "Z9 Control Center — Overview",
      uid: "lan-noc-overview",
      schemaVersion: 38,
      version: 1,
      refresh: "30s",
      panels: [
        {
          id: 1, type: "stat", title: "Devices Online / Offline / Total",
          gridPos: { x: 0, y: 0, w: 8, h: 5 },
          targets: [
            { expr: "lanmap_nodes_online", legendFormat: "Online" },
            { expr: "lanmap_nodes_offline", legendFormat: "Offline" },
            { expr: "lanmap_nodes_total", legendFormat: "Total" }
          ]
        },
        {
          id: 2, type: "timeseries", title: "WAN Throughput (Mbps)",
          gridPos: { x: 8, y: 0, w: 8, h: 7 },
          targets: [
            { expr: "lanmap_wan_rx_mbps", legendFormat: "Download Mbps" },
            { expr: "lanmap_wan_tx_mbps", legendFormat: "Upload Mbps" }
          ]
        },
        {
          id: 3, type: "timeseries", title: "WAN Latency (ms)",
          gridPos: { x: 16, y: 0, w: 8, h: 7 },
          targets: [
            { expr: "lanmap_wan_latency_ms", legendFormat: "Internet RTT (ms)" }
          ]
        },
        {
          id: 4, type: "stat", title: "TrueNAS Pool Health (1=Healthy)",
          gridPos: { x: 0, y: 5, w: 8, h: 5 },
          targets: [
            { expr: "lanmap_truenas_pool_healthy", legendFormat: "{{nas}} · {{pool}}" }
          ]
        }
      ]
    };
    const blob = new Blob([JSON.stringify(dashboard, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "z9-grafana-dashboard.json";
    a.click();
    URL.revokeObjectURL(a.href);
    showMsg(true, t("ui.grafanaDownloaded", "✓ Downloaded z9-grafana-dashboard.json."));
  });
})();
