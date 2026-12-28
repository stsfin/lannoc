/* Z9 Control Center v3.2.0 — Fiber ONT, Inteno IOPSYS & Google/Nest Wifi Integration */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const FIBER_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px"><rect x="2" y="2" width="20" height="20" rx="5" fill="#0F172A" stroke="#38BDF8" stroke-width="1.5"/><path d="M5 15c3-6 5-6 7 0s4 6 7 0" fill="none" stroke="#38BDF8" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="7.5" r="2" fill="#34D399"/></svg>`;

  const { fetchJson, authHeaders: adminHeaders, errorText, addMapNode } = window.LanMapCore;

  // The state of the line: Z9 says up or down only when the device does.
  function lineState(d) {
    const word = d.linkUp === true ? t("svcUpWord", "up") : d.linkUp === false ? t("svcDownWord", "down") : t("v69StUnknown", "Unknown");
    return d.ponState ? `${word} (${d.ponState})` : word;
  }

  function fmtUptime(sec) {
    const s = Number(sec) || 0;
    if (s <= 0) return "";
    const d = Math.floor(s / 86400);
    const h = Math.floor((s % 86400) / 3600);
    const m = Math.floor((s % 3600) / 60);
    return d > 0 ? `${d}d ${h}h` : (h > 0 ? `${h}h ${m}m` : `${m}m`);
  }

  let _lastData = null;

  function addFiberToMap() {
    const data = _lastData;
    const app = window.LanMapApp;
    const topo = app?.getData?.() || window.topologyData;
    if (!data || !topo || !Array.isArray(topo.nodes)) return;
    const host = data.host || "";
    const existing = topo.nodes.find((n) => (host && (n.ip === host || (n.ips || []).includes(host))) || n.id === "fiber-ont-gw");
    if (existing) {
      window.LanMapUI.alert(t("v32FiberAlreadyOnMap", "This Fiber ONT / Gateway is already on your Topology Map."));
      return;
    }
    const key = String(data.modelKey || "").toLowerCase();
    const icon = [["huawei", "huawei"], ["genexis", "genexis"], ["inteno", "inteno"], ["alcatel", "nokia"], ["google", "google"], ["airlink", "airlink"], ["zyxel", "zyxel"]].find(([k]) => key.includes(k))?.[1] || "router";
    const isRouter = /google|deco|zyxel|airlink|hilink|k572/.test(key);
    addMapNode({
      id: "fiber-ont-gw",
      label: data.model || "ONT",
      ips: host ? [host] : [],
      category: isRouter ? "router" : "modem",
      vendor: data.vendor || "",
      icon,
      online: Boolean(data.ok),
      dx: -200,
      dy: -80,
    }, isRouter ? { type: "ethernet", label: "" } : { type: "wan", label: "WAN" });
    window.LanMapUI.alert(t("v32FiberAddedToMap", "Added Fiber ONT / Gateway to your Topology Map! Click 💾 Save in the toolbar to persist."));
  }

  function renderStatsCard(data) {
    const grid = document.getElementById("stats-grid") || document.querySelector("#stats-view .stats-grid") || document.getElementById("stats-view");
    if (!grid) return;
    let card = document.getElementById("stats-v32-fiber-card");
    if (!data || !data.enabled || !data.configured) {
      if (card) card.style.display = "none";
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "stats-v32-fiber-card";
      card.dataset.statsId = "v32-fiber";
      grid.appendChild(card);
    }
    card.style.display = "";

    const rxColor = data.rxDbm == null ? "" : (data.rxDbm >= -25 && data.rxDbm <= -8 ? "var(--green)" : (data.rxDbm >= -28 ? "var(--amber)" : "var(--red)"));

    let html = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h2 style="margin:0;display:flex;align-items:center;gap:6px;flex-wrap:wrap">${FIBER_SVG} ${esc(data.model || t("v32FiberTitle", "Fiber ONT / Gateway"))} ${data.host ? `<span class="badge">${esc(data.host)}</span>` : ""}</h2>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v32-fib-add-map">＋ ${esc(t("v31AzureAddMapBtn", "Add to Map"))}</button>
          <button type="button" class="btn xs" id="v32-fib-refresh">🔄</button>
        </div>
      </div>
    `;

    if (data.error) {
      html += `<div class="hint" style="color:var(--red)">❌ ${esc(errorText(data))}</div>`;
    } else {
      html += `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px">`;
      html += `<span class="badge ${data.linkUp === true ? "ok" : ""}" ${data.linkUp === false ? 'style="color:var(--red)"' : ""}>● ${esc(lineState(data))}</span>`;
      if (data.signalDbm != null) html += `<span class="badge">RSRP: <b>${esc(data.signalDbm)} dBm</b></span>`;
      if (data.rxDbm != null) html += `<span class="badge" style="color:${rxColor}">⬇ Rx: <b>${esc(data.rxDbm)} dBm</b></span>`;
      if (data.txDbm != null) html += `<span class="badge">⬆ Tx: <b>${esc(data.txDbm)} dBm</b></span>`;
      if (data.tempC != null) html += `<span class="badge">🌡 <b>${esc(data.tempC)}°C</b></span>`;
      if (data.voltageV != null) html += `<span class="badge">⚡ <b>${esc(data.voltageV)} V</b></span>`;
      if (data.wanIp) html += `<span class="badge">🌍 WAN: <b>${esc(data.wanIp)}</b></span>`;
      if (data.firmware) html += `<span class="badge">FW: ${esc(data.firmware)}</span>`;
      if (data.uptimeSec) html += `<span class="badge">⏱ ${esc(fmtUptime(data.uptimeSec))}</span>`;
      html += `</div>`;

      if (Array.isArray(data.ports) && data.ports.length) {
        html += `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px">`;
        for (const pt of data.ports) {
          html += `<span class="badge" style="border-color:${pt.up ? "rgba(52,211,153,.5)" : "rgba(148,163,184,.25)"};color:${pt.up ? "var(--green)" : "var(--muted)"}">${esc(pt.name)}: ${pt.up ? esc(pt.speed || "UP") : "DOWN"}</span>`;
        }
        html += `</div>`;
      }
    }

    card.innerHTML = html;
    card.querySelector("#v32-fib-refresh")?.addEventListener("click", (ev) => { ev.currentTarget.disabled = true; refreshStats(); });
    card.querySelector("#v32-fib-add-map")?.addEventListener("click", () => addFiberToMap());
  }

  async function refreshStats() {
    try {
      const data = await fetchJson("/api/v32/fiber", { headers: adminHeaders() });
      _lastData = data;
      renderStatsCard(data);
    } catch (e) {
      const btn = document.getElementById("v32-fib-refresh");
      if (btn) { btn.disabled = false; window.LanMapCore.toast(e.message, "err"); }
    }
  }

  function refreshLanguage() {
    if (_lastData) renderStatsCard(_lastData);
  }

  window.addEventListener("lanmap:langchange", refreshLanguage);

  function boot() {
    refreshStats();
    document.getElementById("tab-stats")?.addEventListener("click", () => refreshStats());
  }

  boot();
})();
