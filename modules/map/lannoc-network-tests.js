/* Z9 Control Center — The card with the iPerf3 test and the ping of all devices on the Stats page. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, addStatsCard, fetchJson } = window.LanMapCore;

  function mount() {
    addStatsCard("v24-perf-card", `
      <div class="v24-head">
        <h3>🚀 ${esc(t("v24PerfTitle", "iPerf3 LAN Throughput & Mesh Latency Matrix"))}</h3>
      </div>
      <div class="v24-row">
        <input id="v24-iperf-ip" type="text" placeholder="${esc(t("v24IperfIpPh", "iPerf3 server IP (e.g. 192.168.0.10)"))}" style="width:190px" />
        <input id="v24-iperf-port" type="number" value="5201" style="width:70px" />
        <button type="button" class="btn xs primary" id="v24-run-iperf">▶ ${esc(t("v24RunIperfBtn", "Run iPerf3"))}</button>
        <button type="button" class="btn xs" id="v24-run-mesh">📡 ${esc(t("v24RunMeshBtn", "Run Mesh Ping Matrix"))}</button>
      </div>
      <div id="v24-perf-body" class="hint"></div>
    `);
    document.getElementById("v24-run-iperf")?.addEventListener("click", runIperfPanel);
    document.getElementById("v24-run-mesh")?.addEventListener("click", runMeshPanel);
  }

  async function runIperfPanel(e) {
    if (e && e.preventDefault) { e.preventDefault(); e.stopPropagation(); }
    const sv = document.getElementById("stats-view");
    const savedScroll = sv ? sv.scrollTop : 0;
    const out = document.getElementById("v24-perf-body");
    const ipEl = document.getElementById("v24-iperf-ip");
    const target = (ipEl?.value || "").trim();
    const port = Number(document.getElementById("v24-iperf-port")?.value) || 5201;
    if (!out) return;
    if (!target) {
      out.innerHTML = `<span class="v24-pill warn">⚠ ${esc(t("v24IperfIpPh", "iPerf3 server IP (e.g. 192.168.0.10)"))}</span>`;
      ipEl?.focus?.({ preventScroll: true });
      if (sv) sv.scrollTop = savedScroll;
      return;
    }
    out.textContent = t("v24RunningIperf", "Running iPerf3 test…");
    try {
      const j = await fetchJson("/api/v24/perf/iperf3", { method: "POST", headers: authHeaders(), body: JSON.stringify({ target, port, duration: 5 }) });
      if (j.ok) {
        out.innerHTML = `<span class="v24-pill ok">⬇ ${j.downloadMbps} Mbps</span> <span class="v24-pill ok">⬆ ${j.uploadMbps} Mbps</span> (${esc(j.target)}:${j.port})`;
      } else {
        out.innerHTML = `<span class="v24-pill warn">⚠ ${esc(trMsg(j.error || t("v24TestFailed", "Test failed")))}</span>`;
      }
    } catch (err) {
      out.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
    if (sv) sv.scrollTop = savedScroll;
  }

  async function runMeshPanel() {
    const out = document.getElementById("v24-perf-body");
    if (!out) return;
    out.textContent = t("v24RunningMesh", "Running multi-host ping matrix…");
    try {
      const j = await fetchJson("/api/v24/perf/mesh-ping", { method: "POST", headers: authHeaders(), body: JSON.stringify({ samples: 3 }) });
      const rows = (j.results || []).map((x) => `<tr><td>${esc(x.label)}</td><td>${esc(x.ip)}</td><td>${x.avgMs ?? "—"} ms</td><td>${x.jitterMs ?? "—"} ms</td><td><span class="v24-pill ${x.lossPct === 0 ? "ok" : "err"}">${x.lossPct}%</span></td></tr>`).join("");
      out.innerHTML = `<table class="v24-table"><thead><tr><th>${esc(t("v24ColHost", "Host"))}</th><th>IP</th><th>${esc(t("v24ColAvgRtt", "Avg RTT"))}</th><th>${esc(t("v24ColJitter", "Jitter"))}</th><th>${esc(t("v24ColLoss", "Loss"))}</th></tr></thead><tbody>${rows}</tbody></table>`
        + ((j.results || []).length < (j.total || 0) ? `<div class="hint">${esc(t("meshShown", "{n} of {total} devices with an IP address measured.").replace("{n}", j.results.length).replace("{total}", j.total))}</div>` : "");
    } catch (err) {
      out.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  function boot() {
    mount();
    window.addEventListener("lanmap:langchange", () => {
      const ip = document.getElementById("v24-iperf-ip")?.value || "";
      const port = document.getElementById("v24-iperf-port")?.value || "5201";
      document.getElementById("v24-perf-card")?.remove();
      mount();
      if (document.getElementById("v24-iperf-ip") && ip) document.getElementById("v24-iperf-ip").value = ip;
      if (document.getElementById("v24-iperf-port") && port) document.getElementById("v24-iperf-port").value = port;
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 150));
  else setTimeout(boot, 150);
})();
