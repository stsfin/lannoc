/* Z9 Control Center — The router's cards on Stats: traffic, Wi-Fi, load and access points. */
(() => {
  "use strict";

  const { t, esc, serverText, setHtml, settings, fmtMbps, fmtPct, fmtTimeShort } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  function buildMultiSeriesChartSvg(samples, seriesDefs, emptyText) {
    if (!samples.length || samples.length < 2) {
      return `<div class="hint" style="padding:28px 12px;text-align:center">${esc(emptyText || t("ui.waitingSamples", "Waiting for at least 2 live samples…"))}</div>`;
    }
    const W = 560, H = 172, padL = 42, padR = 12, padT = 14, padB = 24;
    const uW = W - padL - padR;
    const uH = H - padT - padB;

    let maxV = 1;
    const seriesVals = seriesDefs.map(sd => samples.map(s => {
      const v = sd.get(s);
      const n = (v === null || v === undefined || !Number.isFinite(Number(v))) ? 0 : Math.max(0, Number(v));
      if (n > maxV) maxV = n;
      return n;
    }));
    // Nice headroom
    maxV = maxV <= 5 ? Math.ceil(maxV * 1.2) : Math.ceil(maxV * 1.15);

    const gridYs = [0, 0.5, 1].map(frac => {
      const y = padT + uH * (1 - frac);
      const val = maxV * frac;
      const lbl = val >= 100 ? val.toFixed(0) : (val >= 10 ? val.toFixed(1) : val.toFixed(1));
      return `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-dasharray="${frac === 0 ? "" : "3 3"}" stroke-width="1" />
              <text x="${padL - 6}" y="${(y + 3).toFixed(1)}" text-anchor="end" fill="var(--muted)" font-size="9.5">${esc(lbl)}</text>`;
    }).join("");

    const seriesSvg = seriesDefs.map((sd, sIdx) => {
      const vals = seriesVals[sIdx];
      const coords = vals.map((v, idx) => {
        const x = padL + (idx / (vals.length - 1)) * uW;
        const y = padT + uH - (v / maxV) * uH;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      });
      const area = `${padL},${(padT + uH).toFixed(1)} ${coords.join(" ")} ${(W - padR).toFixed(1)},${(padT + uH).toFixed(1)}`;
      const dots = vals.map((v, idx) => {
        const x = padL + (idx / (vals.length - 1)) * uW;
        const y = padT + uH - (v / maxV) * uH;
        const tsLabel = fmtTimeShort(samples[idx].ts || samples[idx].epochMs);
        return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.3" fill="${sd.color}" fill-opacity="0.85"><title>${esc(sd.label)}: ${esc(fmtMbps(v))} Mbps (${esc(tsLabel)})</title></circle>`;
      }).join("");
      return `
        ${sd.fill ? `<polygon points="${area}" fill="${sd.color}" fill-opacity="0.14" />` : ""}
        <polyline points="${coords.join(" ")}" fill="none" stroke="${sd.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />
        ${dots}
      `;
    }).join("");

    const firstT = fmtTimeShort(samples[0].ts || samples[0].epochMs);
    const midT = fmtTimeShort(samples[Math.floor(samples.length / 2)].ts || samples[Math.floor(samples.length / 2)].epochMs);
    const lastT = fmtTimeShort(samples[samples.length - 1].ts || samples[samples.length - 1].epochMs);

    const legend = seriesDefs.map(sd =>
      `<span style="display:inline-flex;align-items:center;gap:5px;font-size:11px;color:var(--muted)"><span style="width:10px;height:3px;border-radius:2px;background:${sd.color}"></span>${esc(sd.label)}</span>`
    ).join("");

    return `
      <div style="display:flex;gap:14px;flex-wrap:wrap;margin-bottom:4px">${legend}</div>
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block" aria-label="${esc(t("ui.throughputChartAria", "Throughput chart"))}">
        ${gridYs}
        ${seriesSvg}
        <text x="${padL}" y="${H - 6}" text-anchor="start" fill="var(--muted)" font-size="9.5">${esc(firstT)}</text>
        <text x="${padL + uW / 2}" y="${H - 6}" text-anchor="middle" fill="var(--muted)" font-size="9.5">${esc(midT)}</text>
        <text x="${W - padR}" y="${H - 6}" text-anchor="end" fill="var(--muted)" font-size="9.5">${esc(lastT)}</text>
      </svg>
    `;
  }

  function renderStatsStatusBadge() {
    const { liveMode, livePollSeconds } = window.LanMapLiveFeed.state();
    const badge = byId("stats-status-badge");
    if (!badge) return;
    badge.style.color = "";
    badge.style.borderColor = "";
    badge.style.background = "";
    if (liveMode === "sse") {
      badge.textContent = t("ui.statusLiveSse", "● Live SSE");
      badge.style.color = "var(--green)";
      badge.style.borderColor = "rgba(52, 211, 153, 0.45)";
    } else if (liveMode === "poll") {
      badge.textContent = t("ui.statusPollingSec", "● Polling ({s}s)").replace("{s}", String(livePollSeconds));
      badge.style.color = "var(--accent)";
      badge.style.borderColor = "var(--badge-border)";
    } else if (liveMode === "windows") {
      badge.textContent = t("ui.statusWinSnapshot", "Windows (Snapshot)");
      badge.style.color = "var(--amber)";
    } else if (liveMode === "error") {
      badge.textContent = t("ui.statusTelemetryErr", "⚠ Telemetry Error");
      badge.style.color = "var(--danger-text)";
      badge.style.borderColor = "var(--danger-border)";
      badge.style.background = "var(--danger-bg)";
    } else if (liveMode === "offline") {
      badge.textContent = t("ui.statusServerOffline", "Server Offline");
      badge.style.color = "var(--muted)";
    } else {
      badge.textContent = t("ui.statusUnconfigured", "Unconfigured");
      badge.style.color = "var(--muted)";
    }
  }

  function renderStatsCharts() {
    const { liveMode, liveMessage, latestLive, telemetrySamples } = window.LanMapLiveFeed.state();
    const wanKpi = byId("stats-wan-kpi");
    const wanChart = byId("stats-wan-chart");
    const radioKpi = byId("stats-radio-kpi");
    const radioChart = byId("stats-radio-chart");
    const sysKpi = byId("stats-sys-kpi");
    const cpuCores = byId("stats-cpu-cores");

    const cur = latestLive;
    const topoRt = window.LanMapApp?.getData()?.meta?.router;

    // WAN KPI + Chart
    if (wanKpi) {
      const rxNow = cur?.wan?.rxMbps ?? topoRt?.wanRxMbps;
      const txNow = cur?.wan?.txMbps ?? topoRt?.wanTxMbps;
      const rxSamples = telemetrySamples.map(s => s.wan?.rxMbps).filter(v => typeof v === "number");
      const peakRx = rxSamples.length ? Math.max(...rxSamples) : rxNow;
      const avgRx = rxSamples.length ? (rxSamples.reduce((a, b) => a + b, 0) / rxSamples.length) : rxNow;
      wanKpi.innerHTML = `
        <div class="hud-stat"><span class="hint">${esc(t("ui.downloadWord", "Download"))}</span><strong style="color:var(--accent)">${esc(fmtMbps(rxNow))} <small>Mbps</small></strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("ui.uploadWord", "Upload"))}</span><strong style="color:var(--green)">${esc(fmtMbps(txNow))} <small>Mbps</small></strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("ui.peakDown", "Peak ↓"))}</span><strong>${esc(fmtMbps(peakRx))} <small>Mbps</small></strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("ui.avgDown", "Avg ↓"))}</span><strong>${esc(fmtMbps(avgRx))} <small>Mbps</small></strong></div>
      `;
    }
    if (wanChart) {
      const emptyMsg = liveMode === "unconfigured" || liveMode === "windows"
        ? (liveMessage || t("ui.routerNotSetUp", "No router is set up yet. Add it in Settings."))
        : t("ui.collectingWanSamples", "Collecting live WAN throughput samples…");
      wanChart.innerHTML = buildMultiSeriesChartSvg(
        telemetrySamples,
        [
          { label: t("ui.downloadMbps", "Download (Mbps)"), color: "#38bdf8", fill: true, get: s => s.wan?.rxMbps },
          { label: t("ui.uploadMbps", "Upload (Mbps)"), color: "#34d399", fill: true, get: s => s.wan?.txMbps }
        ],
        emptyMsg
      );
    }

    // Radio / Wired Breakdown
    const sumRadio = (obj) => {
      if (!obj) return null;
      const r = obj.rxMbps, t = obj.txMbps;
      if (r === null && t === null) return null;
      if (r === undefined && t === undefined) return null;
      return (Number(r) || 0) + (Number(t) || 0);
    };
    if (radioKpi) {
      radioKpi.innerHTML = `
        <div class="hud-stat"><span class="hint">5 GHz</span><strong style="color:var(--purple)">${esc(fmtMbps(sumRadio(cur?.wifi5g)))} <small>Mbps</small></strong></div>
        <div class="hud-stat"><span class="hint">2.4 GHz</span><strong style="color:var(--amber)">${esc(fmtMbps(sumRadio(cur?.wifi2g)))} <small>Mbps</small></strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("ui.wiredLan", "Wired LAN"))}</span><strong style="color:var(--teal)">${esc(fmtMbps(sumRadio(cur?.wired)))} <small>Mbps</small></strong></div>
      `;
    }
    if (radioChart) {
      radioChart.innerHTML = buildMultiSeriesChartSvg(
        telemetrySamples,
        [
          { label: "5 GHz", color: "#a78bfa", fill: false, get: s => sumRadio(s.wifi5g) },
          { label: "2.4 GHz", color: "#fbbf24", fill: false, get: s => sumRadio(s.wifi2g) },
          { label: t("ui.wiredLan", "Wired LAN"), color: "#2dd4bf", fill: false, get: s => sumRadio(s.wired) }
        ],
        t("ui.collectingPerIfaceSamples", "Collecting per-interface (2.4 GHz / 5 GHz / Wired) throughput samples…")
      );
    }

    // System & CPU Cores
    if (sysKpi) {
      const cpu = cur?.cpuPct ?? topoRt?.cpuPct;
      const mem = cur?.memPct ?? topoRt?.memPct;
      const memDetail = (cur?.memUsedMb != null && cur?.memTotalMb != null)
        ? `${cur.memUsedMb}/${cur.memTotalMb} MB`
        : (topoRt?.memUsedMb != null && topoRt?.memTotalMb != null ? `${topoRt.memUsedMb}/${topoRt.memTotalMb} MB` : "");
      const uptime = window.LanMapI18n?.formatUptime?.(cur?.uptimeHuman || topoRt?.uptimeHuman || "—") || (cur?.uptimeHuman || topoRt?.uptimeHuman || "—");
      const temps = cur?.temps && typeof cur.temps === "object" ? Object.entries(cur.temps) : [];
      const tempWord = t("ui.tempWord", "Temp");
      const tempHtml = temps.map(([k, v]) =>
        `<div class="hud-stat"><span class="hint">${esc(tempWord)} ${esc(k)}</span><strong>${esc(v)}°C</strong></div>`
      ).join("");

      sysKpi.innerHTML = `
        <div class="hud-stat"><span class="hint">${esc(t("ui.totalCpu", "Total CPU"))}</span><strong>${esc(fmtPct(cpu))}</strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("ui.memoryWord", "RAM"))}</span><strong>${esc(fmtPct(mem))}${memDetail ? ` <small class="hint">(${esc(memDetail)})</small>` : ""}</strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("ui.uptimeWord", "Uptime"))}</span><strong>${esc(uptime)}</strong></div>
        ${tempHtml}
      `;
    }

    if (cpuCores) {
      const cores = Array.isArray(cur?.cpuCores) ? cur.cpuCores : [];
      const memPctVal = cur?.memPct ?? topoRt?.memPct;
      const barColor = (pct) => pct >= 85 ? "#ef4444" : (pct >= 60 ? "#fbbf24" : "#34d399");

      const coreRows = cores.map((val, idx) => {
        const pct = Math.max(0, Math.min(100, Number(val) || 0));
        return `<div class="cpu-core-row">
          <span style="min-width:54px;font-size:11.5px;color:var(--muted)">${esc(t("ui.coreWord", "Core"))} ${idx + 1}</span>
          <div class="cpu-bar"><div class="cpu-bar-fill" style="width:${pct.toFixed(1)}%;background:${barColor(pct)}"></div></div>
          <span style="min-width:42px;text-align:right;font-size:11.5px;font-family:ui-monospace,Consolas,monospace">${pct.toFixed(1)}%</span>
        </div>`;
      }).join("");

      const ramRow = (memPctVal !== null && memPctVal !== undefined)
        ? `<div class="cpu-core-row" style="margin-top:4px;padding-top:6px;border-top:1px solid var(--border)">
            <span style="min-width:54px;font-size:11.5px;color:var(--muted)">${esc(t("ui.memoryWord", "Memory"))}</span>
            <div class="cpu-bar"><div class="cpu-bar-fill" style="width:${Math.max(0, Math.min(100, Number(memPctVal) || 0)).toFixed(1)}%;background:#38bdf8"></div></div>
            <span style="min-width:42px;text-align:right;font-size:11.5px;font-family:ui-monospace,Consolas,monospace">${Number(memPctVal).toFixed(1)}%</span>
          </div>`
        : "";

      cpuCores.innerHTML = (coreRows || `<div class="hint" style="font-size:11.5px">${esc(t("ui.perCoreCpuHint", "Per-core CPU telemetry available when streaming from ASUS router."))}</div>`) + ramRow;
    }
  }

  function renderAiMeshList() {
    const el = byId("stats-aimesh-list");
    if (!el) return;
    const d = window.LanMapApp?.getData();
    const nodes = d?.nodes || [];
    const links = d?.links || [];
    const routerMeta = d?.meta?.router;

    const apNodes = nodes.filter(n =>
      n.aimesh ||
      n.category === "router" ||
      (n.category === "ap" && (n.icon === "asus" || /asus|aimesh/i.test(`${n.vendor || ""} ${n.label || ""}`)))
    );

    if (!apNodes.length) {
      setHtml(el, `<div class="hint">${esc(serverText("noApNodes", "There are no routers or access points on the map yet."))}</div>`);
      return;
    }

    const html = apNodes.map(n => {
      const am = n.aimesh || {};
      const online = typeof am.online === "boolean" ? am.online : (n.online !== false);
      const model = am.model || n.vendor || "";
      const fw = am.fwver || (n.category === "router" ? routerMeta?.fwver : "") || "";
      const countFromLinks = nodes.filter(c => c.wifi?.apId === n.id).length ||
        links.filter(l => l.from === n.id && l.type === "wifi").length;
      const clientCount = typeof am.clientCount === "number" ? am.clientCount : countFromLinks;
      const ip = (n.ips && n.ips[0]) || "";

      return `<div class="event-row aimesh-jump" data-nid="${esc(n.id)}" style="cursor:pointer">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%">
          <div style="display:flex;align-items:center;gap:8px;min-width:0">
            ${window.LanMapApp?.iconHtml ? window.LanMapApp.iconHtml(n, 16) : ""}
            <div style="min-width:0">
              <div style="font-weight:600;font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(n.label)}</div>
              <div class="hint" style="font-size:11px">${esc([model, ip, fw ? "FW " + fw : ""].filter(Boolean).join(" · "))}</div>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-shrink:0">
            <span class="badge">${clientCount} ${clientCount === 1 ? t("ui.clientSingular", "client") : t("ui.clientPlural", "clients")}</span>
            <span class="event-badge ${online ? "online" : "offline"}">${online ? t("ui.onlineStatus", "Online") : t("ui.offlineStatus", "Offline")}</span>
          </div>
        </div>
      </div>`;
    }).join("");
    setHtml(el, html);
  }

  function updateStatsSourceBadges() {
    const { latestLive } = window.LanMapLiveFeed.state();
    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    const routerNode = nodes.find(n => n.category === "router");
    const routerName = latestLive?.model || routerNode?.model || routerNode?.label || settings()?.asus?.host || "";
    const modemNode = nodes.find(n => n?.sagemcom && typeof n.sagemcom === "object");
    const modemName = modemNode?.sagemcom?.model || modemNode?.label || "";
    const setBadge = (statsId, label) => {
      const head = document.querySelector(`#stats-grid .stats-chart-card[data-stats-id="${statsId}"] .settings-card-head`);
      if (!head) return;
      let b = head.querySelector(".stats-source-badge");
      if (!label) {
        if (b) b.remove();
        return;
      }
      if (!b) {
        b = document.createElement("span");
        b.className = "badge stats-source-badge";
        b.style.marginLeft = "auto";
        head.appendChild(b);
      }
      b.textContent = label;
    };
    setBadge("wan", routerName);
    setBadge("radio", routerName);
    setBadge("sys", routerName);
    setBadge("aimesh", routerName);
    setBadge("sagemcom", modemName);
  }

  byId("stats-aimesh-list")?.addEventListener("click", (e) => {
    const row = e.target.closest(".aimesh-jump[data-nid]");
    if (row) window.LanMapJump.toDevice(row.dataset.nid);
  });
  for (const fn of [updateStatsSourceBadges, renderStatsStatusBadge, renderStatsCharts, renderAiMeshList]) window.LanMapStatsView.onDraw(fn);
})();
