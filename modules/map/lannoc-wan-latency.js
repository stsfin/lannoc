/* Z9 Control Center — The internet connection's delay and losses, on Stats. */
(() => {
  "use strict";

  const { t, esc, setHtml, fmtNum, fmtMs, fmtTimeShort } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  let wanLatFetchSeq = 0;

  const wanLatencyState = {
    enabled: true,
    current: null,
    history: [],
    error: ""
  };

  // The labels name the usual address; another one may be the one that is measured.
  const ofTarget = (label) => label.replace("1.1.1.1", () => wanLatencyState.current?.wanTarget || "1.1.1.1");

  function buildWanLatencyChartSvg(history) {
    const samples = Array.isArray(history) ? history.filter(s => s && typeof s === "object") : [];
    if (samples.length < 2) {
      const note = wanLatencyState.enabled === false
        ? t("ui.wanLatDisabled", "WAN latency monitoring is disabled in Settings.")
        : (samples.length === 1
          ? t("ui.wanLatOneSample", "1 latency sample collected — click Refresh or wait ~60s for trend chart.")
          : t("ui.wanLatNoHistory", "No WAN latency history yet — click Refresh to run a quick burst probe."));
      return `<div class="hint" style="padding:26px 12px;text-align:center">${esc(note)}</div>`;
    }

    const W = 560, H = 172, padL = 42, padR = 12, padT = 14, padB = 24;
    const uW = W - padL - padR;
    const uH = H - padT - padB;

    let maxV = 10;
    for (const s of samples) {
      if (typeof s.gwMs === "number" && Number.isFinite(s.gwMs)) maxV = Math.max(maxV, s.gwMs);
      if (typeof s.wanMs === "number" && Number.isFinite(s.wanMs)) maxV = Math.max(maxV, s.wanMs);
    }
    maxV = Math.ceil(maxV * 1.18);

    const gridYs = [0, 0.5, 1].map(frac => {
      const y = padT + uH * (1 - frac);
      const val = maxV * frac;
      const lbl = val >= 100 ? val.toFixed(0) : val.toFixed(1);
      return `
        <line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-dasharray="${frac === 0 ? "" : "3 3"}" stroke-width="1" />
        <text x="${padL - 6}" y="${(y + 3).toFixed(1)}" text-anchor="end" fill="var(--muted)" font-size="9.5">${esc(lbl)}</text>
      `;
    }).join("");

    const seriesDefs = [
      { label: ofTarget(t("ui.wanSeriesLbl", "WAN (1.1.1.1 ms)")), color: "#38bdf8", get: s => s.wanMs },
      { label: t("ui.gwSeriesLbl", "Gateway (ms)"), color: "#34d399", get: s => s.gwMs }
    ];

    const seriesSvg = seriesDefs.map(sd => {
      const segments = [];
      let currentSeg = [];
      const dots = [];
      samples.forEach((s, idx) => {
        const raw = sd.get(s);
        if (raw === null || raw === undefined || !Number.isFinite(Number(raw))) {
          if (currentSeg.length >= 2) segments.push(currentSeg);
          currentSeg = [];
          return;
        }
        const v = Math.max(0, Number(raw));
        const x = padL + (idx / (samples.length - 1)) * uW;
        const y = padT + uH - (v / maxV) * uH;
        currentSeg.push(`${x.toFixed(1)},${y.toFixed(1)}`);
        const tsLbl = fmtTimeShort(s.ts);
        dots.push(
          `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.3" fill="${sd.color}" fill-opacity="0.9"><title>${esc(sd.label)}: ${esc(fmtMs(v))} ms${tsLbl ? " (" + esc(tsLbl) + ")" : ""}</title></circle>`
        );
      });
      if (currentSeg.length >= 2) segments.push(currentSeg);

      const polylines = segments.map(seg =>
        `<polyline points="${seg.join(" ")}" fill="none" stroke="${sd.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />`
      ).join("");
      return `${polylines}${dots.join("")}`;
    }).join("");

    const firstT = fmtTimeShort(samples[0].ts);
    const midT = fmtTimeShort(samples[Math.floor(samples.length / 2)].ts);
    const lastT = fmtTimeShort(samples[samples.length - 1].ts);

    const legend = seriesDefs.map(sd =>
      `<span style="display:inline-flex;align-items:center;gap:5px;font-size:11px;color:var(--muted)"><span style="width:10px;height:3px;border-radius:2px;background:${sd.color}"></span>${esc(sd.label)}</span>`
    ).join("");

    return `
      <div style="display:flex;gap:14px;flex-wrap:wrap;margin-bottom:4px">${legend}</div>
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block" aria-label="${esc(t("ui.wanLatChartAria", "WAN latency and gateway latency chart"))}">
        ${gridYs}
        ${seriesSvg}
        <text x="${padL}" y="${H - 6}" text-anchor="start" fill="var(--muted)" font-size="9.5">${esc(firstT)}</text>
        <text x="${padL + uW / 2}" y="${H - 6}" text-anchor="middle" fill="var(--muted)" font-size="9.5">${esc(midT)}</text>
        <text x="${W - padR}" y="${H - 6}" text-anchor="end" fill="var(--muted)" font-size="9.5">${esc(lastT)}</text>
      </svg>
    `;
  }

  function renderWanLatencyDom() {
    const kpiEl = byId("wan-lat-kpi");
    const chartEl = byId("wan-lat-chart");
    const cur = wanLatencyState.current;

    if (kpiEl) {
      const lossVal = cur?.wanLossPct;
      const lossColor = lossVal == null ? "inherit" : (Number(lossVal) > 0 ? "var(--red)" : "var(--green)");
      setHtml(kpiEl, `
        <div class="hud-stat" title="${esc(cur?.gwIp ? `${t("ui.gatewayWord", "Gateway")} ${cur.gwIp}` : t("ui.gatewayRtt", "Gateway RTT"))}"><span class="hint">${esc(t("textMap.Gateway ms", "Gateway ms"))}</span><strong style="color:var(--green)">${esc(fmtMs(cur?.gwMs))} <small>ms</small></strong></div>
        <div class="hud-stat" title="${esc(cur?.wanTarget || "1.1.1.1")}"><span class="hint">${esc(ofTarget(t("ui.wanMsLabel", "WAN 1.1.1.1 ms")))}</span><strong style="color:var(--accent)">${esc(fmtMs(cur?.wanMs))} <small>ms</small></strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("textMap.Jitter ms", "Jitter ms"))}</span><strong>${esc(fmtMs(cur?.wanJitterMs))} <small>ms</small></strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("textMap.Loss %", "Loss %"))}</span><strong style="color:${lossColor}">${lossVal != null ? esc(fmtNum(lossVal, 0) + "%") : "—"}</strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("ui.dnsMsLabel", "DNS ms"))}</span><strong>${esc(fmtMs(cur?.dnsMs))} <small>ms</small></strong></div>
      `);
    }
    if (chartEl) {
      if (wanLatencyState.error) {
        setHtml(chartEl, `<div class="hint" style="padding:18px 10px;text-align:center">${esc(wanLatencyState.error)}</div>`);
      } else {
        setHtml(chartEl, buildWanLatencyChartSvg(wanLatencyState.history));
      }
    }
  }

  function syncWanNodesFromLatency(sample) {
    if (!sample || typeof sample !== "object" || !window.LanMapApp) return;
    const hasLoss = sample.wanLossPct !== null && sample.wanLossPct !== undefined && Number.isFinite(Number(sample.wanLossPct));
    const hasDns = sample.dnsMs !== null && sample.dnsMs !== undefined && Number.isFinite(Number(sample.dnsMs));
    if (!hasLoss && !hasDns) return;

    const internetOnline = (hasLoss && Number(sample.wanLossPct) < 100) || hasDns;
    const wanRtt = (sample.wanMs !== null && sample.wanMs !== undefined && Number.isFinite(Number(sample.wanMs)))
      ? Math.round(Number(sample.wanMs))
      : null;

    const data = window.LanMapApp.getData?.();
    const nodes = data?.nodes || [];
    const isWanCategory = (n) => window.LanMapApp.isWanNode
      ? window.LanMapApp.isWanNode(n)
      : Boolean(n && (n.category === "wan" || n.category === "modem"));

    let changed = false;
    for (const node of nodes) {
      if (!isWanCategory(node)) continue;
      if (node.online !== internetOnline) {
        node.online = internetOnline;
        changed = true;
      }
      if (internetOnline) {
        if (sample.ts) node.lastSeen = sample.ts;
        if (node.category === "wan" && wanRtt !== null) {
          node.pingMs = wanRtt;
        }
      }
    }

    if (changed) {
      window.LanMapApp.saveData?.(false);
      window.LanMapApp.render?.();
      window.LanMapApp.renderInspector?.();
    }
  }

  async function renderWanLatencyCard(forceRefresh = false) {
    const seq = ++wanLatFetchSeq;
    const btn = byId("btn-refresh-wan-lat");
    const prevText = btn ? btn.textContent : "";
    if (forceRefresh && btn) {
      btn.disabled = true;
      btn.textContent = t("ui.probingBtn", "⏳ Probing…");
    }
    try {
      const path = forceRefresh ? "/api/wan-latency?refresh=true" : "/api/wan-latency";
      const res = await window.LanMapCore.fetchOk(path);
      if (seq !== wanLatFetchSeq) return;
      wanLatencyState.enabled = res.enabled !== false;
      wanLatencyState.current = res.current || null;
      wanLatencyState.history = Array.isArray(res.history) ? res.history : [];
      wanLatencyState.error = "";
      syncWanNodesFromLatency(wanLatencyState.current);
    } catch (err) {
      if (seq !== wanLatFetchSeq) return;
      wanLatencyState.error = `${t("ui.wanLatUnavail", "WAN latency unavailable")} (${err.message}).`;
    } finally {
      if (forceRefresh && btn) {
        btn.disabled = false;
        btn.textContent = prevText || t("ui.refreshBtn", "🔄 Refresh");
      }
      renderWanLatencyDom();
    }
  }

  byId("btn-refresh-wan-lat")?.addEventListener("click", () => renderWanLatencyCard(true));
  window.addEventListener("lanmap:tab", (e) => { if (e.detail === "stats") renderWanLatencyCard(false); });
})();
