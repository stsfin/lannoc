/* Z9 Control Center — The small window with the router's live figures over the map. */
(() => {
  "use strict";

  const { t, esc, settings, fmtMbps, fmtPct, fmtTimeShort } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  const HUD_COLLAPSE_KEY = "lanmap_hud_collapsed_v1";
  let hudCollapsed = localStorage.getItem(HUD_COLLAPSE_KEY) === "true";

  function buildHudSparkSvg(samples) {
    const pts = samples.slice(-32);
    if (pts.length < 2) {
      return `<svg class="spark-svg" viewBox="0 0 216 34" aria-hidden="true">
        <line x1="2" y1="28" x2="214" y2="28" stroke="var(--border)" stroke-width="1" stroke-dasharray="3 3" />
        <text x="108" y="19" text-anchor="middle" fill="var(--muted)" font-size="9.5">${esc(t("ui.collectingSamples", "Collecting throughput samples…"))}</text>
      </svg>`;
    }
    const rxVals = pts.map(p => Number(p.wan?.rxMbps) || 0);
    const txVals = pts.map(p => Number(p.wan?.txMbps) || 0);
    const maxV = Math.max(1, ...rxVals, ...txVals);
    const W = 216, H = 34, padX = 2, padY = 4;
    const usableW = W - padX * 2;
    const usableH = H - padY * 2;

    const toCoords = (vals) => vals.map((v, idx) => {
      const x = padX + (idx / (vals.length - 1)) * usableW;
      const y = padY + usableH - (Math.min(v, maxV) / maxV) * usableH;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });

    const rxCoords = toCoords(rxVals);
    const txCoords = toCoords(txVals);
    const areaCoords = `${padX},${(H - padY).toFixed(1)} ${rxCoords.join(" ")} ${(W - padX).toFixed(1)},${(H - padY).toFixed(1)}`;

    return `<svg class="spark-svg" viewBox="0 0 ${W} ${H}" aria-label="${esc(t("ui.wanSparkAria", "WAN throughput sparkline"))}">
      <polygon points="${areaCoords}" fill="#38bdf8" fill-opacity="0.16" />
      <polyline points="${rxCoords.join(" ")}" fill="none" stroke="#38bdf8" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" />
      <polyline points="${txCoords.join(" ")}" fill="none" stroke="#34d399" stroke-width="1.2" stroke-linejoin="round" stroke-linecap="round" stroke-opacity="0.9" />
    </svg>`;
  }

  function applyHudCollapsedUi() {
    const hud = byId("live-hud");
    const body = byId("live-hud-body");
    const btn = byId("btn-hud-collapse");
    if (hud) hud.classList.toggle("collapsed", hudCollapsed);
    if (body) body.classList.toggle("hidden", hudCollapsed);
    if (btn) {
      btn.textContent = hudCollapsed ? "+" : "−";
      btn.title = hudCollapsed ? t("ui.hudExpandTitle", "Expand Live Telemetry HUD") : t("ui.hudCollapseTitle", "Collapse Live Telemetry HUD");
    }
  }

  function renderHud() {
    const { liveMode, liveMessage, livePollSeconds, latestLive, telemetrySamples } = window.LanMapLiveFeed.state();
    const hud = byId("live-hud");
    const body = byId("live-hud-body");
    if (!hud || !body) return;

    const topoRouter = window.LanMapApp?.getData()?.meta?.router;
    const hasLive = Boolean(latestLive);

    // Stay hidden when offline with no router snapshot so static file:// preview remains clean
    if (liveMode === "offline" && !hasLive && !topoRouter) {
      hud.classList.add("hidden");
      return;
    }

    hud.classList.remove("hidden");
    applyHudCollapsedUi();

    if (hasLive) {
      const rx = latestLive.wan?.rxMbps;
      const tx = latestLive.wan?.txMbps;
      const cpu = latestLive.cpuPct;
      const mem = latestLive.memPct;
      const badgeLabel = liveMode === "sse" ? "SSE" : (liveMode === "poll" ? `${livePollSeconds}s` : t("ui.paused", "Paused"));
      const badgeColor = liveMode === "sse" || liveMode === "poll" ? "var(--green)" : "var(--amber)";

      body.innerHTML = `
        <div class="hud-grid">
          <div class="hud-stat">
            <span class="hint">${esc(t("ui.download", "Download ↓"))}</span>
            <strong style="color:var(--accent)">${esc(fmtMbps(rx))} <small>Mbps</small></strong>
          </div>
          <div class="hud-stat">
            <span class="hint">${esc(t("ui.upload", "Upload ↑"))}</span>
            <strong style="color:var(--green)">${esc(fmtMbps(tx))} <small>Mbps</small></strong>
          </div>
          <div class="hud-stat">
            <span class="hint">CPU</span>
            <strong>${esc(fmtPct(cpu))}</strong>
          </div>
          <div class="hud-stat">
            <span class="hint">${esc(t("ui.memoryWord", "RAM"))}</span>
            <strong>${esc(fmtPct(mem))}</strong>
          </div>
        </div>
        ${buildHudSparkSvg(telemetrySamples)}
        <div style="display:flex;justify-content:space-between;align-items:center;font-size:10.5px;color:var(--muted);margin-top:2px">
          <span style="color:${badgeColor}">● ${esc(badgeLabel)}${liveMessage ? " · " + esc(liveMessage) : ""}</span>
          <span>${esc(latestLive.uptimeHuman ? t("ui.upPrefix", "Up ") + (window.LanMapI18n?.formatUptime?.(latestLive.uptimeHuman) || latestLive.uptimeHuman) : fmtTimeShort(latestLive.ts))}</span>
        </div>
      `;
      return;
    }

    if (topoRouter && (liveMode === "windows" || liveMode === "unconfigured" || liveMode === "offline")) {
      body.innerHTML = `
        <div class="hud-grid">
          <div class="hud-stat"><span class="hint">${esc(t("ui.download", "Download ↓"))}</span><strong style="color:var(--accent)">${esc(fmtMbps(topoRouter.wanRxMbps))} <small>Mbps</small></strong></div>
          <div class="hud-stat"><span class="hint">${esc(t("ui.upload", "Upload ↑"))}</span><strong style="color:var(--green)">${esc(fmtMbps(topoRouter.wanTxMbps))} <small>Mbps</small></strong></div>
          <div class="hud-stat"><span class="hint">CPU</span><strong>${esc(fmtPct(topoRouter.cpuPct))}</strong></div>
          <div class="hud-stat"><span class="hint">${esc(t("ui.memoryWord", "RAM"))}</span><strong>${esc(fmtPct(topoRouter.memPct))}</strong></div>
        </div>
        <div class="hint" style="font-size:10.5px;margin-top:4px">${esc(liveMessage || t("ui.snapshotLastSync", "From the last router sync"))}</div>
      `;
      return;
    }

    if (liveMode === "unconfigured") {
      body.innerHTML = `
        <div class="hint" style="font-size:11px;display:flex;align-items:center;justify-content:space-between;gap:8px">
          <span>${esc(settings()?.asus?.configured && liveMessage ? liveMessage : t("ui.routerApiNotConfigured", "Router telemetry paused (not configured)"))}</span>
          <button type="button" class="btn xs" id="btn-hud-config">⚙ ${esc(t("ui.hudSetupBtn", "Setup"))}</button>
        </div>
      `;
      const cfgBtn = byId("btn-hud-config");
      if (cfgBtn) cfgBtn.addEventListener("click", () => window.LanMapApp?.switchTab("settings"));
      return;
    }

    body.innerHTML = `<div class="hint" style="font-size:11px">${esc(liveMessage || t("ui.waitingRouterTelemetry", "Waiting for router telemetry…"))}</div>`;
  }

  byId("btn-hud-collapse")?.addEventListener("click", () => {
    hudCollapsed = !hudCollapsed;
    localStorage.setItem(HUD_COLLAPSE_KEY, hudCollapsed ? "true" : "false");
    applyHudCollapsedUi();
  });
  window.addEventListener("lanmap:ready", applyHudCollapsedUi);

  window.LanMapLiveHud = { render: renderHud };
})();
