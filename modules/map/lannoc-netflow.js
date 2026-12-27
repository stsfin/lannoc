/* Z9 Control Center — NetFlow, sFlow and IPFIX on the Stats page: the cards Live Top Talkers and Traffic Matrix. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, onClick, addStatsCard, fmtBytes, serverText } = window.LanMapCore;

  const post = (url, body) => fetchJson(url, { method: "POST", headers: authHeaders(), body: JSON.stringify(body || {}) });
  let netflowRunning = false;

  function mountTalkers() {
    addStatsCard("v25-talkers-card", `
      <div class="v24-head">
        <h3>📶 ${esc(t("v25TalkersTitle", "Live Top Talkers (NetFlow / sFlow / IPFIX)"))}</h3>
        <div class="v24-row" style="margin:0">
          <input id="v25-nf-port" type="number" value="2055" style="width:70px" />
          <button type="button" class="btn xs primary" id="v25-nf-toggle">▶ ${esc(t("v25NfStartBtn", "Start Collector"))}</button>
          <button type="button" class="btn xs" id="v25-refresh-talkers">🔄</button>
        </div>
      </div>
      <div id="v25-talkers-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `);
    document.getElementById("v25-refresh-talkers")?.addEventListener("click", loadTopTalkersCard);
    document.getElementById("v25-nf-toggle")?.addEventListener("click", toggleNetflowCollector);
    loadTopTalkersCard();
  }

  async function loadTopTalkersCard() {
    const body = document.getElementById("v25-talkers-body");
    const btn = document.getElementById("v25-nf-toggle");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v25/top-talkers");
      netflowRunning = !!j.collector?.running;
      if (btn) btn.textContent = netflowRunning ? `⏹ ${t("v25NfStopBtn", "Stop Collector")}` : `▶ ${t("v25NfStartBtn", "Start Collector")}`;
      if (document.getElementById("v25-nf-port") && j.collector?.port) {
        document.getElementById("v25-nf-port").value = j.collector.port;
      }
      if (j.collector?.error) {
        body.innerHTML = `<div class="v24-pill err">⚠ ${esc(serverText("nfErrStart", "The collector could not start: {why}", { why: j.collector.error }))}</div>`;
        return;
      }
      const rows = (j.talkers || []).slice(0, 12).map((tk) => `
        <tr>
          <td><b>${esc(tk.label)}</b> <small>${esc(tk.ip)}</small></td>
          <td>${fmtBytes(tk.rxBytes)} / ${fmtBytes(tk.txBytes)}</td>
          <td><b>${tk.kbps} kbps</b></td>
        </tr>
      `).join("");
      body.innerHTML = rows
        ? `<table class="v24-table"><thead><tr><th>${esc(t("v24ColHost", "Host"))}</th><th>${esc(t("v25ColTraffic", "RX / TX"))}</th><th>${esc(t("v25ColRate", "Rate"))}</th></tr></thead><tbody>${rows}</tbody></table>`
        : `<div class="hint">${esc(netflowRunning ? t("v25NfListening", "NetFlow / sFlow / IPFIX collector listening — point your router NetFlow export to this host:port.") : t("v25NfStopped", "Start the UDP NetFlow / sFlow / IPFIX collector to see live top bandwidth talkers."))}</div>`;
    } catch (err) {
      body.innerHTML = `<div class="v24-pill err">⚠ ${esc(trMsg(err.message || err))}</div>`;
    }
  }

  async function toggleNetflowCollector() {
    const btn = document.getElementById("v25-nf-toggle");
    const body = document.getElementById("v25-talkers-body");
    const port = Number(document.getElementById("v25-nf-port")?.value) || 2055;
    if (btn) btn.disabled = true;
    try {
      const j = await fetchJson("/api/v25/netflow/config", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ enabled: !netflowRunning, port }),
      });
      if (j.ok === false && j.error) {
        const msg = serverText("nfErrStart", "The collector could not start: {why}", { why: j.error });
        if (body) body.innerHTML = `<div class="v24-pill err">⚠ ${esc(msg)}</div>`;
        window.LanMapApp?.flashBanner?.(`⚠ ${msg}`, 4000);
        return;
      }
      await loadTopTalkersCard();
    } catch (err) {
      const msg = trMsg(err.message || err);
      if (body) body.innerHTML = `<div class="v24-pill err">⚠ ${esc(msg)}</div>`;
      window.LanMapApp?.flashBanner?.(`⚠ ${msg}`, 4000);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function mountNetflowCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v52-netflow-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v52-netflow-card";
      card.className = "stats-chart-card full-span";
      card.dataset.statsId = "v52-netflow-card";
      grid.appendChild(card);
    }
    await refreshNetflowCard(card);
  }

  async function refreshNetflowCard(card) {
    if (!card) return;
    let d = {}, failed = "";
    try { d = await fetchJson("/api/v52/netflow/matrix"); } catch (e) { failed = "❌ " + e.message; }
    const rows = (d.conversations || []).slice(0, 15).map((c) => `
      <tr>
        <td><b>${esc(c.srcName)}</b> <small class="hint">${esc(c.src)}</small></td>
        <td>→ <b>${esc(c.dstName)}</b> <small class="hint">${esc(c.dst)}</small></td>
        <td><code>${esc(c.proto)}/${esc(c.dstPort)}</code></td>
        <td><b>${esc(c.mb)} MB</b></td>
        <td>${esc(c.packets)}</td>
        <td>${c.crossVlan ? `<span class="badge" style="background:#f59e0b;color:#0f172a">${esc(t("v52NfCross", "Cross-VLAN"))}</span>` : `<span class="hint">${esc(t("v52NfSameLan", "Same-LAN"))}</span>`}</td>
      </tr>`).join("");
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>🌊 ${esc(t("v52NfTitle", "NetFlow / sFlow / IPFIX Traffic Matrix"))} <span class="badge" style="background:${d.running ? "#16a34a" : "#475569"};color:#fff">${failed ? "—" : d.running ? `${esc(t("onlineUpper", "ONLINE"))} :${d.netflowPort}/:${d.sflowPort}` : esc(t("v52NfStopped", "STOPPED"))}</span></h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs ${d.running ? "danger" : "primary"}" id="v52-nf-toggle" ${failed ? "disabled" : ""}>${d.running ? `⏹ ${esc(t("v52NfStop", "Stop Collector"))}` : `▶ ${esc(t("v52NfStart", "Start UDP :2055 / :6343"))}`}</button>
          <button type="button" class="btn xs" id="v52-nf-refresh">🔄</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v52NfHint", "Zero-dependency UDP collector for router/switch NetFlow v5/v9, IPFIX (:2055) & sFlow (:6343) exports. Highlights top talkers, destination ports, and cross-VLAN conversations."))}</p>
      <div style="display:flex;gap:14px;flex-wrap:wrap;font-size:12px;margin-bottom:8px;align-items:center">
        <span style="display:inline-flex;align-items:center;gap:4px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("box", 14, true) : ""}</span>${esc(t("v52NfFlows", "Flows"))}: <b>${d.flowsIngested || 0}</b></span>
        <span style="display:inline-flex;align-items:center;gap:4px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("barChart", 14, true) : ""}</span>${esc(t("v52NfTotal", "Volume"))}: <b>${d.totalMb || 0} MB</b></span>
        <span style="display:inline-flex;align-items:center;gap:4px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("shuffle", 14, true) : ""}</span>${esc(t("v52NfCross", "Cross-VLAN"))}: <b>${d.crossVlanCount || 0}</b></span>
        ${d.error ? `<span style="color:var(--red);display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("alert", 14, true) : "⚠"}${esc(serverText("nfErrStart", "The collector could not start: {why}", { why: d.error }))}</span>` : ""}
      </div>
      ${rows ? `<div style="overflow-x:auto"><table class="v24-table"><thead><tr><th>${esc(t("v52ColSrc", "Source"))}</th><th>${esc(t("v52ColDst", "Destination"))}</th><th>${esc(t("v52ColPort", "Port"))}</th><th>${esc(t("v52NfTotal", "Volume"))}</th><th>${esc(t("v52ColPkts", "Packets"))}</th><th>${esc(t("v52ColScope", "Scope"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`
        : `<div class="hint">${esc(failed || t("nfEmpty", "No flows recorded yet. Start the collector and send your router's NetFlow / sFlow / IPFIX export to this server."))}</div>`}
      <div class="hint" id="v52-nf-msg"></div>
    `;
    onClick(card, "#v52-nf-toggle", "#v52-nf-msg", async () => {
      await post(d.running ? "/api/v52/netflow/stop" : "/api/v52/netflow/start", { netflowPort: d.netflowPort || 2055, sflowPort: d.sflowPort || 6343 });
      await refreshNetflowCard(card);
    });
    card.querySelector("#v52-nf-refresh")?.addEventListener("click", () => refreshNetflowCard(card));
  }

  function boot() {
    mountTalkers();
    setTimeout(mountNetflowCard, 300);
    document.getElementById("tab-stats")?.addEventListener("click", () => setTimeout(mountNetflowCard, 120));
    window.addEventListener("lanmap:signed-in", () => {
      loadTopTalkersCard();
      mountNetflowCard();
    });
    window.addEventListener("lanmap:langchange", () => {
      document.getElementById("v25-talkers-card")?.remove();
      mountTalkers();
      mountNetflowCard();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  else setTimeout(boot, 500);
})();
