/**
 * LanMap Live Telemetry, Service Health Probes, History/RSSI Trends,
 * Webhook Alerts, and Topology Backups module (`window.LanMapLive`).
 */
(() => {
  "use strict";

  const HUD_COLLAPSE_KEY = "lanmap_hud_collapsed_v1";
  const MAX_TELEMETRY_SAMPLES = 120;
  const PROBE_PORTS = new Set([8123, 32400, 80, 443, 8443, 9100, 22, 3389]);

  let app = null;
  let initialized = false;
  let latestLive = null;
  let telemetrySamples = [];
  let cachedHistory = { events: [], rssi: {}, telemetry: [] };
  let historyLoadedOnce = false;
  let lastSettings = null;
  let livePollSeconds = 3;
  let liveMode = "init"; // "sse" | "poll" | "unconfigured" | "windows" | "offline" | "error"
  let liveMessage = "";
  let eventSource = null;
  let pollTimer = null;
  let slowRetryTimer = null;
  let pollFailCount = 0;
  let sseRetryCount = 0;
  let hudCollapsed = localStorage.getItem(HUD_COLLAPSE_KEY) === "true";
  let backupsCache = [];
  let snmpQueriesState = [];
  let renderSnmpQueriesFn = null;
  let swosSwitchesState = [];
  let renderSwosSwitchesFn = null;
  let rosDevicesState = [];
  let renderRosDevicesFn = null;
  let arubaSwitchesState = [];
  let renderArubaSwitchesFn = null;
  let serviceCheckBusy = false;
  let refreshIspSpeedFn = null;

  const byId = (id) => document.getElementById(id);

  function esc(s) {
    if (s === null || s === undefined) return "";
    if (app && typeof app.escapeHtml === "function") return app.escapeHtml(String(s));
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function apiUrl(path) {
    const base = app && typeof app.apiBase === "function"
      ? app.apiBase()
      : (location.protocol.startsWith("http") ? "" : "http://127.0.0.1:8765");
    return `${base}${path}`;
  }

  function apiFetch(path, opts = {}) {
    const headers = Object.assign({}, opts.headers || {});
    if (window.LanMapPro?.getAuthHeaders) {
      Object.assign(headers, window.LanMapPro.getAuthHeaders());
    }
    return fetch(apiUrl(path), Object.assign({}, opts, { headers }));
  }

  // JSON POST helper for the report settings, report sending and certificate check (they called an
  // authFetch that did not exist in this module, so saving report settings always failed).
  async function authFetch(path, opts = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    const resp = await apiFetch(path, Object.assign({}, opts, { headers }));
    const res = await resp.json().catch(() => ({}));
    if (!resp.ok && res.ok === undefined) throw new Error(res.error || `HTTP ${resp.status}`);
    if (res.ok === false && opts.method === "POST" && /\/settings$/.test(path)) throw new Error(res.error || `HTTP ${resp.status}`);
    return res;
  }

  function clampPoll(val) {
    const n = parseInt(val, 10);
    if (!Number.isFinite(n)) return 3;
    return Math.max(2, Math.min(30, n));
  }

  function fmtMbps(val) {
    if (val === null || val === undefined || !Number.isFinite(Number(val))) return "—";
    const n = Number(val);
    if (n >= 100) return n.toFixed(0);
    if (n >= 10) return n.toFixed(1);
    return n.toFixed(2);
  }

  function fmtPct(val) {
    if (val === null || val === undefined || !Number.isFinite(Number(val))) return "—";
    return `${Math.round(Number(val))}%`;
  }

  function fmtTimeShort(tsOrMs) {
    if (!tsOrMs) return "";
    if (window.LanMapI18n?.formatTime) return window.LanMapI18n.formatTime(tsOrMs);
    const d = new Date(tsOrMs);
    if (isNaN(d.getTime())) return "";
    return d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  }

  function fmtRelTime(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const diffSec = Math.max(0, Math.round((Date.now() - d.getTime()) / 1000));
    if (diffSec < 10) return t("ui.relJustNow", "just now");
    if (diffSec < 60) return t("ui.relSecAgo", "{n}s ago").replace("{n}", String(diffSec));
    const diffMin = Math.round(diffSec / 60);
    if (diffMin < 60) return t("ui.relMinAgo", "{n}m ago").replace("{n}", String(diffMin));
    const diffHr = Math.round(diffMin / 60);
    if (diffHr < 24) return t("ui.relHrAgo", "{n}h ago").replace("{n}", String(diffHr));
    return t("ui.relDayAgo", "{n}d ago").replace("{n}", String(Math.round(diffHr / 24)));
  }

  function fmtSizeKb(bytes) {
    const b = Number(bytes) || 0;
    if (b < 1024) return `${b} B`;
    return `${(b / 1024).toFixed(1)} KB`;
  }

  function showBoxMsg(elId, kind, text) {
    const el = byId(elId);
    if (!el) return;
    el.classList.remove("ok", "err", "info", "hidden");
    if (!text) {
      el.textContent = "";
      el.classList.add("hidden");
      return;
    }
    el.classList.add(kind === "ok" || kind === "err" || kind === "info" ? kind : "info");
    el.textContent = window.LanMapI18n?.translateMsg?.(text) ?? text;
  }

  function mergeTelemetryHistory(list) {
    if (!Array.isArray(list) || !list.length) return;
    const byKey = new Map();
    for (const s of telemetrySamples) {
      if (!s || typeof s !== "object") continue;
      const k = s.epochMs || s.ts;
      if (k) byKey.set(k, s);
    }
    for (const s of list) {
      if (!s || typeof s !== "object") continue;
      const k = s.epochMs || s.ts;
      if (k) byKey.set(k, s);
    }
    const merged = [...byKey.values()].sort((a, b) => {
      const ta = Number(a.epochMs) || Date.parse(a.ts || "") || 0;
      const tb = Number(b.epochMs) || Date.parse(b.ts || "") || 0;
      return ta - tb;
    });
    telemetrySamples = merged.slice(-MAX_TELEMETRY_SAMPLES);
    if (telemetrySamples.length) {
      latestLive = telemetrySamples[telemetrySamples.length - 1];
    }
  }

  function pushTelemetrySample(sample) {
    if (!sample || typeof sample !== "object") return;
    latestLive = sample;
    const k = sample.epochMs || sample.ts;
    if (k && telemetrySamples.length) {
      const last = telemetrySamples[telemetrySamples.length - 1];
      if ((last.epochMs || last.ts) === k) {
        telemetrySamples[telemetrySamples.length - 1] = sample;
        return;
      }
    }
    telemetrySamples.push(sample);
    if (telemetrySamples.length > MAX_TELEMETRY_SAMPLES) {
      telemetrySamples = telemetrySamples.slice(-MAX_TELEMETRY_SAMPLES);
    }
  }

  function notifyVizThroughput(live) {
    if (!live || !live.wan) return;
    const total = (Number(live.wan.rxMbps) || 0) + (Number(live.wan.txMbps) || 0);
    window.LanMapViz?.setLiveThroughput(total);
  }

  function stopLiveTransport() {
    if (eventSource) {
      try { eventSource.close(); } catch {}
      eventSource = null;
    }
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
    if (slowRetryTimer) {
      clearTimeout(slowRetryTimer);
      slowRetryTimer = null;
    }
  }

  function scheduleSlowRetry(delayMs = 45000) {
    if (slowRetryTimer) clearTimeout(slowRetryTimer);
    slowRetryTimer = setTimeout(() => {
      slowRetryTimer = null;
      bootstrapAndConnect();
    }, delayMs);
  }

  function setLiveState(mode, message) {
    liveMode = mode;
    liveMessage = message || "";
    renderHud();
    if (app?.getActiveTab() === "stats") {
      renderStatsView();
    }
  }

  function handleLivePayload(payload, sourceMode) {
    if (!payload || typeof payload !== "object") return;
    if (payload.configured === false) {
      stopLiveTransport();
      const plat = payload.platform || lastSettings?.platform || "";
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      if (plat === "windows") {
        setLiveState("windows", payload.error || t("ui.liveAsusWinMsg", "Live ASUS telemetry runs in Linux/Docker (serve_map.py)"));
      } else {
        setLiveState("unconfigured", (payload.error_key && t(payload.error_key, payload.error)) || payload.error || t("ui.asusNotConfigured", "ASUS router not configured"));
        if (!payload.error_key) scheduleSlowRetry(30000);
      }
      return;
    }

    if (Array.isArray(payload.history) && payload.history.length) {
      mergeTelemetryHistory(payload.history);
    }

    if (payload.ok && payload.live) {
      pollFailCount = 0;
      sseRetryCount = 0;
      pushTelemetrySample(payload.live);
      notifyVizThroughput(payload.live);
      setLiveState(sourceMode || (eventSource ? "sse" : "poll"), "");
      return;
    }

    if (payload.configured) {
      setLiveState("error", payload.error || (window.LanMapI18n?.t?.("ui.routerTelemetryUnavail", "Router telemetry temporarily unavailable") || "Router telemetry temporarily unavailable"));
    }
  }

  async function fetchLiveOnce() {
    try {
      const resp = await fetch(apiUrl("/api/asus-live"));
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const payload = await resp.json();
      pollFailCount = 0;
      handleLivePayload(payload, eventSource ? "sse" : "poll");
      return payload;
    } catch (err) {
      pollFailCount += 1;
      if (pollFailCount >= 3) {
        stopLiveTransport();
        setLiveState("offline", window.LanMapI18n?.t?.("ui.livePollingPaused", "Live polling paused (server unreachable) — retrying slowly") || "Live polling paused (server unreachable) — retrying slowly");
        scheduleSlowRetry(45000);
      }
      return null;
    }
  }

  function startPolling(intervalMs) {
    if (pollTimer) clearInterval(pollTimer);
    if (eventSource) {
      try { eventSource.close(); } catch {}
      eventSource = null;
    }
    const ms = Math.max(2000, Number(intervalMs) || livePollSeconds * 1000);
    setLiveState("poll", liveMessage);
    pollTimer = setInterval(() => {
      fetchLiveOnce();
    }, ms);
  }

  function startSseStream() {
    if (eventSource) {
      try { eventSource.close(); } catch {}
      eventSource = null;
    }
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
    try {
      const es = new EventSource(apiUrl("/api/asus-stream"));
      eventSource = es;
      setLiveState("sse", "");

      const onMsg = (ev) => {
        try {
          const payload = JSON.parse(ev.data);
          handleLivePayload(payload, "sse");
        } catch {}
      };
      es.addEventListener("stats", onMsg);
      es.onmessage = onMsg;
      es.onerror = () => {
        if (eventSource !== es) return;
        sseRetryCount += 1;
        try { es.close(); } catch {}
        eventSource = null;
        // Fall back cleanly to HTTP polling without spamming errors
        if (lastSettings?.asusSupported !== false && lastSettings?.asus?.configured) {
          startPolling(livePollSeconds * 1000);
        } else {
          setLiveState("error", window.LanMapI18n?.t?.("ui.liveStreamDisc", "Live stream disconnected — retrying") || "Live stream disconnected — retrying");
          scheduleSlowRetry(30000);
        }
      };
    } catch {
      startPolling(livePollSeconds * 1000);
    }
  }

  async function connectLiveTransport() {
    stopLiveTransport();
    pollFailCount = 0;

    if (lastSettings) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      if (lastSettings.platform === "windows" || lastSettings.asusSupported === false) {
        setLiveState("windows", t("ui.liveAsusWinMsg", "Live ASUS telemetry runs in Linux/Docker (serve_map.py)"));
        return;
      }
      if (!lastSettings.asus?.configured) {
        setLiveState("unconfigured", t("ui.asusNotConfigured", "ASUS router not configured"));
        scheduleSlowRetry(30000);
        return;
      }
      if ((lastSettings.asus.routerType || "asus") !== "asus") {
        setLiveState("unconfigured", t("routerLiveAsusOnly", "Live figures are only available for ASUS routers."));
        return;
      }
    }

    const first = await fetchLiveOnce();
    if (!first || first.configured === false) return;

    const canSse =
      location.protocol.startsWith("http") &&
      typeof EventSource === "function" &&
      lastSettings?.platform !== "windows" &&
      lastSettings?.asusSupported !== false;

    if (canSse) {
      startSseStream();
    } else {
      startPolling(livePollSeconds * 1000);
    }
  }

  async function bootstrapAndConnect() {
    try {
      const resp = await fetch(apiUrl("/api/settings"));
      if (resp.ok) {
        const res = await resp.json();
        lastSettings = res;
        if (res.livePollSeconds !== undefined && res.livePollSeconds !== null) {
          livePollSeconds = clampPoll(res.livePollSeconds);
        }
        onSettingsLoadedAll(res);
      }
    } catch {
      setLiveState("offline", window.LanMapI18n?.t?.("ui.serverOfflineHint", "Server offline — start Z9 Control Center (the Windows service, Docker or serve_map.py)") || "Server offline — start Z9 Control Center (the Windows service, Docker or serve_map.py)");
      scheduleSlowRetry(45000);
      return;
    }
    await connectLiveTransport();
  }

  // ==================== Canvas Floating HUD ====================

  function buildHudSparkSvg(samples) {
    const pts = samples.slice(-32);
    if (pts.length < 2) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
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

    return `<svg class="spark-svg" viewBox="0 0 ${W} ${H}" aria-label="${esc(window.LanMapI18n?.t?.("ui.wanSparkAria", "WAN throughput sparkline") || "WAN throughput sparkline")}">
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
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      btn.textContent = hudCollapsed ? "+" : "−";
      btn.title = hudCollapsed ? t("ui.hudExpandTitle", "Expand Live Telemetry HUD") : t("ui.hudCollapseTitle", "Collapse Live Telemetry HUD");
    }
  }

  function renderHud() {
    const hud = byId("live-hud");
    const body = byId("live-hud-body");
    if (!hud || !body) return;

    const topoRouter = app?.getData()?.meta?.router;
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
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const badgeLabel = liveMode === "sse" ? "SSE" : (liveMode === "poll" ? `${livePollSeconds}s` : t("ui.paused", "Paused"));
      const badgeColor = liveMode === "sse" || liveMode === "poll" ? "var(--green)" : "var(--amber)";

      body.innerHTML = `
        <div class="hud-grid">
          <div class="hud-stat">
            <span class="hint">${esc(t("ui.download", "Download ↓"))}</span>
            <strong style="color:#38bdf8">${esc(fmtMbps(rx))} <small>Mbps</small></strong>
          </div>
          <div class="hud-stat">
            <span class="hint">${esc(t("ui.upload", "Upload ↑"))}</span>
            <strong style="color:#34d399">${esc(fmtMbps(tx))} <small>Mbps</small></strong>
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
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      body.innerHTML = `
        <div class="hud-grid">
          <div class="hud-stat"><span class="hint">${esc(t("ui.download", "Download ↓"))}</span><strong style="color:#38bdf8">${esc(fmtMbps(topoRouter.wanRxMbps))} <small>Mbps</small></strong></div>
          <div class="hud-stat"><span class="hint">${esc(t("ui.upload", "Upload ↑"))}</span><strong style="color:#34d399">${esc(fmtMbps(topoRouter.wanTxMbps))} <small>Mbps</small></strong></div>
          <div class="hud-stat"><span class="hint">CPU</span><strong>${esc(fmtPct(topoRouter.cpuPct))}</strong></div>
          <div class="hud-stat"><span class="hint">${esc(t("ui.memoryWord", "RAM"))}</span><strong>${esc(fmtPct(topoRouter.memPct))}</strong></div>
        </div>
        <div class="hint" style="font-size:10.5px;margin-top:4px">${esc(liveMessage || t("ui.snapshotLastAsusSync", "Snapshot from last ASUS sync"))}</div>
      `;
      return;
    }

    if (liveMode === "unconfigured") {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      body.innerHTML = `
        <div class="hint" style="font-size:11px;display:flex;align-items:center;justify-content:space-between;gap:8px">
          <span>${esc(t("ui.routerApiNotConfigured", "Router telemetry paused (not configured)"))}</span>
          <button type="button" class="btn xs" id="btn-hud-config">⚙ ${esc(t("ui.hudSetupBtn", "Setup"))}</button>
        </div>
      `;
      const cfgBtn = byId("btn-hud-config");
      if (cfgBtn) cfgBtn.addEventListener("click", () => app?.switchTab("settings"));
      return;
    }

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    body.innerHTML = `<div class="hint" style="font-size:11px">${esc(liveMessage || t("ui.waitingRouterTelemetry", "Waiting for router telemetry…"))}</div>`;
  }

  // ==================== SVG Card Badges (Health & Critical) ====================

  function renderNodeHealthBadge(node, gEl, cardW, cardH) {
    if (!node || !gEl) return;
    const svgNs = "http://www.w3.org/2000/svg";
    const onlineState = app && typeof app.getNodeOnlineState === "function" ? app.getNodeOnlineState(node) : node.online;
    const hasStatus = typeof onlineState === "boolean";
    const w = Number(cardW) || 158;

    // Critical device star badge (placed left of top-right online dot without collision)
    if (node.critical) {
      const cx = hasStatus ? w - 23 : w - 11;
      const cy = 11;
      const rOut = 4.6;
      const rIn = 2.0;
      const pts = [];
      for (let i = 0; i < 10; i++) {
        const angle = (-Math.PI / 2) + (i * Math.PI / 5);
        const r = i % 2 === 0 ? rOut : rIn;
        pts.push(`${(cx + Math.cos(angle) * r).toFixed(1)},${(cy + Math.sin(angle) * r).toFixed(1)}`);
      }
      const star = document.createElementNS(svgNs, "polygon");
      star.setAttribute("points", pts.join(" "));
      star.setAttribute("fill", "#fbbf24");
      star.setAttribute("stroke", "#92400e");
      star.setAttribute("stroke-width", "0.7");
      star.style.pointerEvents = "none";
      const tip = document.createElementNS(svgNs, "title");
      tip.textContent = window.LanMapI18n?.t?.("ui.criticalDevTip", "Critical device (alerts if offline)") || "Critical device (alerts if offline)";
      star.appendChild(tip);
      gEl.appendChild(star);
    }

    // Service probe health pill (straddles top edge left of online dot / critical star)
    const services = Array.isArray(node.services) ? node.services : [];
    if (!services.length) return;

    const total = services.length;
    const upCount = services.filter(s => s && s.ok).length;
    const downCount = total - upCount;
    const latencies = services
      .filter(s => s && s.ok && s.latencyMs !== null && s.latencyMs !== undefined && Number.isFinite(Number(s.latencyMs)))
      .map(s => Number(s.latencyMs));
    const minLat = latencies.length ? Math.round(Math.min(...latencies)) : null;

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    let strokeCol = "#22c55e";
    let textCol = "#4ade80";
    let labelText = `${upCount}/${total}${minLat !== null ? " · " + minLat + "ms" : " " + t("ui.svcUpWord", "up")}`;
    if (upCount === 0) {
      strokeCol = "#ef4444";
      textCol = "#f87171";
      labelText = `0/${total} ${t("ui.svcDownWord", "down")}`;
    } else if (downCount > 0) {
      strokeCol = "#f59e0b";
      textCol = "#fbbf24";
      labelText = `${upCount}/${total} ${t("ui.svcWarnWord", "warn")}`;
    }

    const pillH = 13;
    const pillW = Math.min(72, Math.max(32, Math.round(labelText.length * 4.9 + 10)));
    const rightPad = (hasStatus ? 18 : 8) + (node.critical ? 14 : 0);
    const pillX = Math.max(10, w - pillW - rightPad);
    const pillY = -6.5;

    const pillG = document.createElementNS(svgNs, "g");
    pillG.classList.add("svc-pill-svg");
    pillG.style.pointerEvents = "none";

    const bg = document.createElementNS(svgNs, "rect");
    bg.setAttribute("x", pillX);
    bg.setAttribute("y", pillY);
    bg.setAttribute("width", pillW);
    bg.setAttribute("height", pillH);
    bg.setAttribute("rx", 6.5);
    bg.setAttribute("fill", "var(--card-fill, #1c1c21)");
    bg.setAttribute("stroke", strokeCol);
    bg.setAttribute("stroke-width", "1.1");

    const txt = document.createElementNS(svgNs, "text");
    txt.setAttribute("x", pillX + pillW / 2);
    txt.setAttribute("y", pillY + 9.2);
    txt.setAttribute("text-anchor", "middle");
    txt.setAttribute("font-size", "8.2");
    txt.setAttribute("font-weight", "700");
    txt.setAttribute("fill", textCol);
    txt.textContent = labelText;

    const tip = document.createElementNS(svgNs, "title");
    tip.textContent = services.map(s => {
      const st = s.ok ? (s.statusCode ? `HTTP ${s.statusCode}` : "UP") : "DOWN";
      const lat = s.latencyMs != null ? ` (${s.latencyMs}ms)` : "";
      return `${s.name || s.proto} :${s.port} — ${st}${lat}`;
    }).join("\n");

    pillG.appendChild(bg);
    pillG.appendChild(txt);
    pillG.appendChild(tip);
    gEl.appendChild(pillG);
  }

  // ==================== Device Inspector Extensions ====================

  function isRandomizedMac(mac) {
    const clean = String(mac || "").replace(/[^0-9a-f]/gi, "").toUpperCase();
    return clean.length >= 2 && "26AE".includes(clean[1]);
  }

  function pickLookupMac(node) {
    const candidates = [];
    if (node?.mac) candidates.push(String(node.mac).trim());
    if (Array.isArray(node?.macs)) {
      for (const m of node.macs) {
        const s = String(m || "").trim();
        if (s && !candidates.includes(s)) candidates.push(s);
      }
    }
    if (!candidates.length) return "";
    return candidates.find(m => !isRandomizedMac(m)) || candidates[0];
  }

  function renderMacMetaHtml(info, opts = {}) {
    if (!info || typeof info !== "object") return "";
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const pills = [];
    if (info.country) pills.push(`<span class="mac-pill">${esc(info.country)}</span>`);
    if (info.isRand) pills.push(`<span class="mac-pill warn">${esc(t("ui.randomizedWord", "Randomized"))}</span>`);
    if (info.isPrivate) pills.push(`<span class="mac-pill warn">${esc(t("ui.privateWord", "Private"))}</span>`);
    if (info.source) {
      pills.push(`<span class="mac-pill ${info.source === "maclookup.app" ? "ok" : ""}">${esc(info.source)}</span>`);
    }
    if (opts.showCached) {
      pills.push(`<span class="mac-pill ${opts.cached ? "" : "ok"}">${esc(opts.cached ? t("ui.cachedWord", "Cached") : t("ui.freshWord", "Fresh"))}</span>`);
    }

    const titleText = info.company
      ? info.company
      : (info.isRand ? t("ui.randomizedMacDesc", "Randomized / Locally Administered MAC") : t("ui.noOuiVendor", "No OUI vendor found"));
    const rows = [];
    if (opts.showMac && (info.mac || opts.mac)) {
      rows.push(`<span>MAC</span><span>${esc(info.mac || opts.mac)}</span>`);
    }
    const blockParts = [info.blockType, info.macPrefix].filter(Boolean);
    if (blockParts.length) {
      rows.push(`<span>${esc(t("textMap.Block / Prefix", "Block / Prefix"))}</span><span>${esc(blockParts.join(" · "))}</span>`);
    }
    if (info.blockStart || info.blockEnd) {
      const sizeStr = info.blockSize !== null && info.blockSize !== undefined && Number.isFinite(Number(info.blockSize))
        ? ` (${Number(info.blockSize).toLocaleString()})`
        : "";
      rows.push(`<span>${esc(t("textMap.Block Range", "Block Range"))}</span><span>${esc(`${info.blockStart || "?"}..${info.blockEnd || "?"}${sizeStr}`)}</span>`);
    }
    if (info.updated) {
      rows.push(`<span>${esc(t("textMap.Updated", "Updated"))}</span><span>${esc(window.LanMapI18n?.formatDate?.(info.updated) || info.updated)}</span>`);
    }
    if (info.address) {
      rows.push(`<span>${esc(t("textMap.Address", "Address"))}</span><span>${esc(info.address)}</span>`);
    }

    return `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap">
        <strong style="font-size:12px;color:var(--text);word-break:break-word">${esc(titleText)}</strong>
        <div style="display:flex;gap:4px;flex-wrap:wrap">${pills.join("")}</div>
      </div>
      ${rows.length ? `<div class="mac-meta-grid">${rows.join("")}</div>` : ""}
    `;
  }

  function buildDeviceRssiSparkHtml(node) {
    const samples = (cachedHistory.rssi && Array.isArray(cachedHistory.rssi[node.id]))
      ? cachedHistory.rssi[node.id].filter(s => s && typeof s.rssi === "number" && Number.isFinite(s.rssi))
      : [];
    if (samples.length < 2) return "";

    const vals = samples.map(s => s.rssi);
    const minR = Math.min(...vals);
    const maxR = Math.max(...vals);
    const avgR = Math.round((vals.reduce((a, b) => a + b, 0) / vals.length) * 10) / 10;
    const latest = samples[samples.length - 1];
    const meta = app?.rssiMeta ? app.rssiMeta(latest.rssi) : null;
    const lineColor = meta?.color || "#38bdf8";

    const W = 264, H = 54, padX = 6, padY = 6;
    const domMin = Math.min(-90, minR - 4);
    const domMax = Math.max(-35, maxR + 4);
    const span = Math.max(10, domMax - domMin);
    const uW = W - padX * 2;
    const uH = H - padY * 2;

    const mapY = (dbm) => padY + uH - ((dbm - domMin) / span) * uH;
    const coords = samples.map((s, idx) => {
      const x = padX + (idx / (samples.length - 1)) * uW;
      const y = mapY(s.rssi);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    const area = `${padX},${(H - padY).toFixed(1)} ${coords.join(" ")} ${(W - padX).toFixed(1)},${(H - padY).toFixed(1)}`;
    const warnY = mapY(-72);

    const dots = samples.map((s, idx) => {
      const x = padX + (idx / (samples.length - 1)) * uW;
      const y = mapY(s.rssi);
      const tLabel = app?.formatScanTime ? app.formatScanTime(s.ts) : (s.ts || "");
      const tip = `${s.rssi} dBm${s.band ? " · " + s.band : ""}${s.apLabel ? " · " + s.apLabel : ""}${tLabel ? " (" + tLabel + ")" : ""}`;
      return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.2" fill="${lineColor}"><title>${esc(tip)}</title></circle>`;
    }).join("");

    const firstTime = fmtTimeShort(samples[0].ts) || (app?.formatScanTime ? app.formatScanTime(samples[0].ts) : "");
    const lastTime = fmtTimeShort(latest.ts) || (app?.formatScanTime ? app.formatScanTime(latest.ts) : "");

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    return `
      <div class="kv-box">
        <div class="kv-row">
          <span>${esc(t("ui.wifiRssiTrend", "Wi-Fi RSSI Trend ({n})").replace("{n}", String(samples.length)))}</span>
          <span style="color:${lineColor};font-weight:600">${latest.rssi} dBm</span>
        </div>
        <svg class="spark-svg" viewBox="0 0 ${W} ${H}" style="width:100%;height:54px">
          <line x1="${padX}" y1="${warnY.toFixed(1)}" x2="${W - padX}" y2="${warnY.toFixed(1)}" stroke="#fbbf24" stroke-opacity="0.35" stroke-dasharray="3 3" stroke-width="1" />
          <polygon points="${area}" fill="${lineColor}" fill-opacity="0.16" />
          <polyline points="${coords.join(" ")}" fill="none" stroke="${lineColor}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" />
          ${dots}
        </svg>
        <div style="display:flex;justify-content:space-between;font-size:10.5px;color:var(--muted)">
          <span>${esc(t("ui.rssiMinAvgMax", "Min {min} · Avg {avg} · Max {max} dBm").replace("{min}", String(minR)).replace("{avg}", String(avgR)).replace("{max}", String(maxR)))}</span>
          <span>${esc(firstTime)} → ${esc(lastTime)}</span>
        </div>
      </div>
    `;
  }

  function renderInspectorLiveHtml(node) {
    if (!node) return "";
    if (!historyLoadedOnce && node.wifi) {
      fetchHistory({ refreshInspectorNodeId: node.id });
    }

    const rssiSparkHtml = buildDeviceRssiSparkHtml(node);
    const hasMac = Boolean(node.mac || (Array.isArray(node.macs) && node.macs.length));
    const macInfo = node.macInfo && typeof node.macInfo === "object" ? node.macInfo : null;
    const infoCompany = macInfo?.company ? String(macInfo.company).trim() : "";
    const curVendor = node.vendor ? String(node.vendor).trim() : "";
    const canApplyVendor = Boolean(infoCompany && infoCompany !== curVendor);
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const macBoxHtml = hasMac ? `
      <div class="mac-info-box">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap">
          <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.macVendorLookupTitle", "MAC Vendor Lookup"))}</span>
          <div style="display:flex;gap:5px;flex-wrap:wrap">
            ${canApplyVendor ? `<button type="button" class="btn xs" id="btn-insp-apply-vendor" title="${esc(t("ui.setVendorTitle", "Set Vendor / Model to {c}").replace("{c}", infoCompany))}">${esc(t("ui.setVendorBtn", "↩ Set Vendor"))}</button>` : ""}
            <button type="button" class="btn xs" id="btn-insp-mac-lookup">${esc(t("ui.lookupMacBtn", "🔍 Lookup MAC"))}</button>
          </div>
        </div>
        ${macInfo ? renderMacMetaHtml(macInfo) : `<div class="hint" style="font-size:11px">${esc(t("ui.noMacLookupYet", "No MAC lookup data yet."))}</div>`}
      </div>
    ` : "";

    const services = Array.isArray(node.services) ? node.services : [];
    const candidatePorts = (node.ports || []).filter(p => PROBE_PORTS.has(Number(p)));

    const svcRowsHtml = services.length
      ? services.map(s => {
          const stText = s.ok
            ? (s.statusCode ? `HTTP ${s.statusCode}` : "UP")
            : (s.statusCode ? `HTTP ${s.statusCode}` : "DOWN");
          const latText = s.latencyMs !== null && s.latencyMs !== undefined ? `${Math.round(Number(s.latencyMs))}ms` : "";
          const certDays = s.certDaysLeft !== null && s.certDaysLeft !== undefined ? Number(s.certDaysLeft) : null;
          const certHtml = certDays !== null
            ? `<span style="color:${certDays <= 7 ? "var(--red)" : (certDays <= 14 ? "var(--amber)" : "var(--green)")}" title="${esc(t("ui.tlsCertExpiresIn", "TLS Certificate expires in {d} day(s)").replace("{d}", String(certDays)))}">🔒${certDays}d</span>`
            : "";
          const rel = fmtRelTime(s.checkedAt);
          const fullTs = app?.formatScanTime ? app.formatScanTime(s.checkedAt) : (s.checkedAt || "");
          return `<div class="svc-row">
            <span style="display:flex;align-items:center;gap:6px;min-width:0">
              <span class="svc-dot ${s.ok ? "up" : "down"}"></span>
              <span style="font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(s.name || s.proto || t("ui.serviceWord", "Service"))}</span>
              <span class="hint" style="font-family:ui-monospace,Consolas,monospace">:${Number(s.port)}</span>
            </span>
            <span style="display:flex;align-items:center;gap:6px;font-size:11px;font-family:ui-monospace,Consolas,monospace;flex-shrink:0">
              ${certHtml}
              <span style="color:${s.ok ? "var(--green)" : "var(--red)"};font-weight:600">${esc(stText)}</span>
              ${latText ? `<span class="hint">${esc(latText)}</span>` : ""}
              ${rel ? `<span class="hint" title="${esc(fullTs)}">${esc(rel)}</span>` : ""}
            </span>
          </div>`;
        }).join("")
      : `<div class="hint" style="font-size:11px">${
          candidatePorts.length
            ? t("ui.probeablePortsHint", "Probeable ports detected ({ports}). Click <b>Probe Services</b> to check health.").replace("{ports}", esc(candidatePorts.join(", ")))
            : esc(t("ui.noProbedServices", "No probed services recorded on this device."))
        }</div>`;

    const catLc = String(node.category || "").toLowerCase();
    const isUnmanagedSwitch = catLc === "unmanaged_switch" || (catLc === "switch" &&
      (!(node.ips || []).length || /\bunmanaged\b/i.test(`${node.label || ""} ${node.vendor || ""} ${node.notes || ""}`)));
    const svcBoxHtml = (isUnmanagedSwitch && !services.length && !candidatePorts.length) ? "" : `
      <div class="kv-box">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:2px">
          <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.homelabSvcHealth", "Homelab Service Health"))}</span>
          <button type="button" class="btn xs" id="btn-insp-svc-check">${esc(t("ui.probeServicesBtn", "🩺 Probe Services"))}</button>
        </div>
        <div class="link-list">${svcRowsHtml}</div>
      </div>`;

    return `
      <label class="check-row"><input id="f-critical" type="checkbox" ${node.critical ? "checked" : ""}/> ${esc(t("ui.markCriticalDev", "Mark as Critical Device (alert if offline)"))}</label>
      ${macBoxHtml}
      <div id="insp-rssi-spark-slot" data-nid="${esc(node.id)}">${rssiSparkHtml}</div>
      ${svcBoxHtml}
      ${node.sagemcom && typeof node.sagemcom === "object" ? (() => {
        const sg = node.sagemcom;
        const upH = sg.uptimeSec ? `${Math.floor(sg.uptimeSec / 3600)}h ${Math.floor((sg.uptimeSec % 3600) / 60)}m` : "—";
        const dsRows = (Array.isArray(sg.dsChannels) ? sg.dsChannels : []).slice(0, 8).map(c =>
          `<div class="kv-row" style="font-size:10.5px"><span>DS #${esc(c.id ?? "?")} (${c.freqMhz ?? "?"} MHz)</span><span>${c.powerDbmv ?? "—"} dBmV · ${c.snrDb ?? "—"} dB</span></div>`
        ).join("");
        const usRows = (Array.isArray(sg.usChannels) ? sg.usChannels : []).slice(0, 4).map(c =>
          `<div class="kv-row" style="font-size:10.5px"><span>US #${esc(c.id ?? "?")} (${c.freqMhz ?? "?"} MHz)</span><span>${c.powerDbmv ?? "—"} dBmV · ${esc(c.modulation || "")}</span></div>`
        ).join("");
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">${esc(t("ui.sagemcomIntTitle", "📶 Sagemcom Integration"))}</div>
          <div class="kv-row"><span>${esc(t("ui.modelFwLabel", "Model / FW"))}</span><span>${esc(sg.model || "F-3896")}${sg.firmwareVersion ? ` · ${esc(sg.firmwareVersion)}` : ""}</span></div>
          <div class="kv-row"><span>${esc(t("ui.uptimeLabel", "Uptime"))}</span><span>${esc(upH)}</span></div>
          <div class="kv-row"><span>${esc(t("ui.downstreamLabel", "Downstream"))}</span><span>${esc(sg.dsCount || 0)} ch · ${sg.avgDsSnrDb ?? "—"} dB SNR · ${sg.avgDsPowerDbmv ?? "—"} dBmV</span></div>
          <div class="kv-row"><span>${esc(t("ui.upstreamLabel", "Upstream"))}</span><span>${esc(sg.usCount || 0)} ch · ${sg.avgUsPowerDbmv ?? "—"} dBmV</span></div>
          <div class="kv-row"><span>${esc(t("ui.uncorrectablesLabel", "Uncorrectables"))}</span><span style="color:${(sg.uncorrectables || 0) > 0 ? "var(--amber)" : "var(--green)"}">${esc(sg.uncorrectables ?? 0)}</span></div>
          ${dsRows || usRows ? `<div style="margin-top:6px;border-top:1px solid var(--border);padding-top:4px">${dsRows}${usRows}</div>` : ""}
        </div>`;
      })() : ""}
      ${node.snmp && typeof node.snmp === "object" ? (() => {
        const sn = node.snmp;
        const upH = sn.uptimeSec ? `${Math.floor(sn.uptimeSec / 3600)}h ${Math.floor((sn.uptimeSec % 3600) / 60)}m` : "—";
        const cRows = (Array.isArray(sn.custom) ? sn.custom : []).map(q =>
          `<div class="kv-row" style="font-size:10.5px"><span>${esc(q.label || q.oid)}</span><span>${q.error ? `<span style="color:var(--red)">${esc(q.error)}</span>` : `${esc(q.value ?? "—")}${q.unit ? ` ${esc(q.unit)}` : ""}`}</span></div>`
        ).join("");
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">${esc(t("ui.snmpHealthTitle", "📡 SNMP Health"))}</div>
          ${sn.sysName ? `<div class="kv-row"><span>sysName</span><span>${esc(sn.sysName)}</span></div>` : ""}
          ${sn.sysDescr ? `<div class="kv-row"><span>sysDescr</span><span style="max-width:190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(sn.sysDescr)}">${esc(sn.sysDescr)}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.uptimeLabel", "Uptime"))}</span><span>${esc(upH)}</span></div>
          <div class="kv-row"><span>${esc(t("ui.interfacesLabel", "Interfaces"))}</span><span>${esc(sn.ifUp ?? 0)} / ${esc(sn.ifTotal ?? 0)} ${esc(t("ui.upLower", "up"))}</span></div>
          ${cRows ? `<div style="margin-top:6px;border-top:1px solid var(--border);padding-top:4px">${cRows}</div>` : ""}
        </div>`;
      })() : ""}
      ${node.ilo && typeof node.ilo === "object" ? (() => {
        const il = node.ilo;
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">${esc(t("ui.hpIloTitle", "🖥 HP iLO (Redfish)"))}</div>
          <div class="kv-row"><span>${esc(t("ui.modelWord", "Model"))}</span><span>${esc(il.model || "HPE ProLiant")}</span></div>
          ${il.iloVersion ? `<div class="kv-row"><span>iLO FW</span><span>${esc(il.iloVersion)}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.powerHealthLabel", "Power / Health"))}</span><span style="color:${il.health === "OK" ? "var(--green)" : "var(--amber)"}">${esc(il.powerState || "—")} · ${esc(il.health || "—")}</span></div>
          ${il.cpuCount || il.memoryGiB ? `<div class="kv-row"><span>${esc(t("ui.computeLabel", "Compute"))}</span><span>${esc(il.cpuCount || 0)} CPU · ${esc(il.memoryGiB ?? "—")} GiB</span></div>` : ""}
          ${il.inletTempC != null || il.maxTempC != null ? `<div class="kv-row"><span>${esc(t("ui.thermalLabel", "Thermal"))}</span><span>${esc(t("ui.inletWord", "Inlet"))} ${il.inletTempC ?? "—"}°C · ${esc(t("ui.maxWord", "Max"))} ${il.maxTempC ?? "—"}°C</span></div>` : ""}
          ${il.powerWatts != null ? `<div class="kv-row"><span>${esc(t("ui.powerDrawLabel", "Power Draw"))}</span><span>${esc(il.powerWatts)} W</span></div>` : ""}
        </div>`;
      })() : ""}
      ${node.swos && typeof node.swos === "object" ? (() => {
        const sw = node.swos;
        const upH = sw.uptimeSec ? `${Math.floor(sw.uptimeSec / 3600)}h ${Math.floor((sw.uptimeSec % 3600) / 60)}m` : "—";
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">⚡ MikroTik SwOS</div>
          <div class="kv-row"><span>${esc(t("ui.boardVerLabel", "Board / Ver"))}</span><span>${esc(sw.board || "SwOS")}${sw.version ? ` · v${esc(sw.version)}` : ""}</span></div>
          ${sw.serial ? `<div class="kv-row"><span>${esc(t("ui.serialLabel", "Serial"))}</span><span>${esc(sw.serial)}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.uptimeLabel", "Uptime"))}</span><span>${esc(upH)}</span></div>
          <div class="kv-row"><span>${esc(t("ui.portsUpLabel", "Ports Up"))}</span><span>${esc(sw.upCount ?? 0)} / ${esc(sw.portCount ?? 0)}${sw.sfpCount ? ` (${esc(sw.sfpCount)} SFP+)` : ""}</span></div>
          ${sw.tempC != null ? `<div class="kv-row"><span>${esc(t("ui.temperatureWord", "Temperature"))}</span><span>${esc(sw.tempC)} °C</span></div>` : ""}
        </div>`;
      })() : ""}
      ${node.routeros && typeof node.routeros === "object" ? (() => {
        const ros = node.routeros;
        const upH = ros.uptimeSec ? `${Math.floor(ros.uptimeSec / 3600)}h ${Math.floor((ros.uptimeSec % 3600) / 60)}m` : "—";
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">🛰 MikroTik RouterOS</div>
          <div class="kv-row"><span>${esc(t("ui.identityBoardLabel", "Identity / Board"))}</span><span>${esc(ros.identity || "MikroTik")} · ${esc(ros.board || "RouterOS")}</span></div>
          ${ros.version ? `<div class="kv-row"><span>${esc(t("ui.versionLabel", "Version"))}</span><span>v${esc(ros.version)}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.uptimeLabel", "Uptime"))}</span><span>${esc(upH)}</span></div>
          ${ros.cpuLoad != null || ros.memPct != null ? `<div class="kv-row"><span>${esc(t("ui.cpuRamLabel", "CPU / RAM"))}</span><span>${ros.cpuLoad ?? "—"}% · ${ros.memPct ?? "—"}%</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.interfacesUpLabel", "Interfaces Up"))}</span><span>${esc(ros.upCount ?? 0)} / ${esc(ros.portCount ?? 0)}</span></div>
        </div>`;
      })() : ""}
      ${node.nebula && typeof node.nebula === "object" ? (() => {
        const nb = node.nebula;
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">☁ Zyxel Nebula</div>
          <div class="kv-row"><span>${esc(t("ui.modelTypeLabel", "Model / Type"))}</span><span>${esc(nb.model || "—")}${nb.type ? ` (${esc(nb.type)})` : ""}</span></div>
          ${nb.siteName ? `<div class="kv-row"><span>${esc(t("ui.siteLabel", "Site"))}</span><span>${esc(nb.siteName)}</span></div>` : ""}
          ${nb.firmware ? `<div class="kv-row"><span>${esc(t("ui.firmwareLabel", "Firmware"))}</span><span>${esc(nb.firmware)}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.statusLabel", "Status"))}</span><span>${esc(nb.status || "—")}${nb.clients != null ? ` · ${esc(nb.clients)} ${esc(t("ui.clientsLower", "clients"))}` : ""}</span></div>
        </div>`;
      })() : ""}
      ${node.aruba && typeof node.aruba === "object" ? (() => {
        const ar = node.aruba;
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">🔷 HP Aruba Switch</div>
          <div class="kv-row"><span>${esc(t("ui.modelWord", "Model"))}</span><span>${esc(ar.model || "HPE Aruba")}</span></div>
          ${ar.firmware ? `<div class="kv-row"><span>${esc(t("ui.firmwareLabel", "Firmware"))}</span><span>${esc(ar.firmware)}</span></div>` : ""}
          ${ar.serial ? `<div class="kv-row"><span>${esc(t("ui.serialLabel", "Serial"))}</span><span>${esc(ar.serial)}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.portsUpLabel", "Ports Up"))}</span><span>${esc(ar.upCount ?? 0)} / ${esc(ar.portCount ?? 0)}</span></div>
        </div>`;
      })() : ""}
      ${node.arubaCentral && typeof node.arubaCentral === "object" ? (() => {
        const ac = node.arubaCentral;
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">📶 HPE Aruba Central</div>
          <div class="kv-row"><span>${esc(t("ui.modelWord", "Model"))}</span><span>${esc(ac.model || "Aruba AP")}</span></div>
          ${ac.firmware ? `<div class="kv-row"><span>${esc(t("ui.firmwareLabel", "Firmware"))}</span><span>${esc(ac.firmware)}</span></div>` : ""}
          ${ac.site || ac.group ? `<div class="kv-row"><span>${esc(t("ui.siteGroupLabel", "Site / Group"))}</span><span>${esc([ac.site, ac.group].filter(Boolean).join(" · "))}</span></div>` : ""}
          <div class="kv-row"><span>${esc(t("ui.statusClientsLabel", "Status / Clients"))}</span><span>${esc(ac.status || "—")} · ${esc(ac.clientCount ?? 0)} ${esc(t("ui.clientsLower", "clients"))}</span></div>
          ${ac.cpuPct != null ? `<div class="kv-row"><span>CPU</span><span>${esc(ac.cpuPct)}%</span></div>` : ""}
        </div>`;
      })() : ""}
      ${node.homey && typeof node.homey === "object" ? (() => {
        const hm = node.homey;
        return `<div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:4px">🏠 Athom Homey</div>
          <div class="kv-row"><span>${esc(t("ui.modelFwLabel", "Model / FW"))}</span><span>${esc(hm.model || "Homey Pro")}${hm.version ? ` · v${esc(hm.version)}` : ""}</span></div>
          <div class="kv-row"><span>${esc(t("ui.devicesWord", "Devices"))}</span><span>${esc(hm.reachableCount ?? 0)} / ${esc(hm.deviceCount ?? 0)} ${esc(t("ui.onlineLower", "online"))}</span></div>
          ${hm.lowBatteryCount ? `<div class="kv-row"><span>${esc(t("ui.lowBatteryLabel", "Low Battery"))}</span><span style="color:var(--amber)">${esc(hm.lowBatteryCount)} ${esc(t("ui.deviceCountSuffix", "device(s)"))}</span></div>` : ""}
        </div>`;
      })() : ""}
    `;
  }

  function bindInspectorLive(container, node) {
    if (!node) return;
    const root = container || document;
    const critChk = root.querySelector ? root.querySelector("#f-critical") : byId("f-critical");
    if (critChk) {
      critChk.addEventListener("change", (e) => {
        if (app?.isReadOnly?.()) { e.target.checked = Boolean(node.critical); return; }
        app?.pushUndoState?.("Mark as critical");
        if (e.target.checked) node.critical = true;
        else delete node.critical;
        app?.saveData();
        app?.render();
      });
    }
    const probeBtn = root.querySelector ? root.querySelector("#btn-insp-svc-check") : byId("btn-insp-svc-check");
    if (probeBtn) {
      probeBtn.addEventListener("click", () => runServiceCheck(probeBtn, node.id));
    }
    const macLookupBtn = root.querySelector ? root.querySelector("#btn-insp-mac-lookup") : byId("btn-insp-mac-lookup");
    if (macLookupBtn) {
      macLookupBtn.addEventListener("click", () => lookupNodeMac(node, macLookupBtn));
    }
    const applyVendorBtn = root.querySelector ? root.querySelector("#btn-insp-apply-vendor") : byId("btn-insp-apply-vendor");
    if (applyVendorBtn) {
      applyVendorBtn.addEventListener("click", () => {
        const company = node.macInfo?.company ? String(node.macInfo.company).trim() : "";
        if (!company) return;
        node.vendor = company;
        app?.saveData?.();
        app?.render?.();
        app?.renderInspector?.();
        app?.flashBanner?.((window.LanMapI18n?.t?.("ui.setVendorBanner", '↩ Set vendor for "{name}" to {company}') || '↩ Set vendor for "{name}" to {company}').replace("{name}", node.label).replace("{company}", company), 4000);
      });
    }
  }

  async function lookupNodeMac(node, btn) {
    if (!node) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const primaryMac = pickLookupMac(node);
    if (!primaryMac) {
      app?.flashBanner?.(t("ui.noMacToLookup", "⚠ Device has no MAC address to look up."), 4000);
      return;
    }
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("ui.lookingUpBtn", "⏳ Looking up…");
    }
    let reRendered = false;
    try {
      const resp = await fetch(apiUrl("/api/mac-enrich"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ nodeId: node.id, force: true })
      });
      if (resp.status === 404) {
        const lkResp = await fetch(apiUrl(`/api/mac-lookup?mac=${encodeURIComponent(primaryMac)}&refresh=true`));
        const lkRes = await lkResp.json().catch(() => ({}));
        if (!lkResp.ok || !lkRes.ok || !lkRes.info) {
          throw new Error(lkRes.error || `HTTP ${lkResp.status}`);
        }
        node.macInfo = lkRes.info;
        if (lkRes.cacheCount !== undefined) updateMacCacheBadge(lkRes.cacheCount);
        app?.saveData?.(true);
        reRendered = true;
        app?.render?.();
        app?.renderInspector?.();
        const summary = lkRes.info.company
          ? `${lkRes.info.company}${lkRes.info.country ? " [" + lkRes.info.country + "]" : ""}`
          : (lkRes.info.isRand ? t("ui.randomizedMacWord", "Randomized MAC") : lkRes.info.source || t("ui.checkedWord", "Checked"));
        app?.flashBanner?.(t("ui.macLookupSaveBanner", "🏷 MAC lookup ({name}): {sum} — click 💾 Save * to persist").replace("{name}", node.label).replace("{sum}", summary), 5000);
        return;
      }
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) {
        throw new Error(res.error || `HTTP ${resp.status}`);
      }
      if (res.topology) {
        app?.mergeServerSnapshot?.(res.topology, { version: res.topology.meta?.version });
        const fresh = (res.topology.nodes || []).find(n => n.id === node.id);
        if (fresh?.macInfo) node.macInfo = fresh.macInfo;
      }
      if (res.cacheCount !== undefined) updateMacCacheBadge(res.cacheCount);
      app?.saveData?.(false);
      reRendered = true;
      app?.render?.();
      app?.renderInspector?.();
      const info = node.macInfo || {};
      const summary = info.company
        ? `${info.company}${info.country ? " [" + info.country + "]" : ""}`
        : (info.isRand ? t("ui.randomizedMacWord", "Randomized MAC") : info.source || t("ui.updatedWord", "Updated"));
      app?.flashBanner?.(t("ui.macEnrichedBanner", "🏷 MAC enriched ({name}): {sum}").replace("{name}", node.label).replace("{sum}", summary), 5000);
    } catch (err) {
      const trErr = window.LanMapI18n?.translateMsg?.(err.message) || err.message;
      app?.flashBanner?.(`${t("ui.macLookupFailed", "⚠ MAC lookup failed:")} ${trErr}`, 5500);
    } finally {
      if (btn && !reRendered && btn.isConnected) {
        btn.disabled = false;
        btn.textContent = t("ui.lookupMacBtn", "🔍 Lookup MAC");
      }
    }
  }

  // ==================== Service Check ====================

  async function runServiceCheck(triggerBtn, nodeId) {
    if (serviceCheckBusy) return;
    serviceCheckBusy = true;
    // From the side panel only that device is probed; the toolbar button probes the whole map.
    const toolbarBtn = nodeId ? null : byId("btn-service-check");
    const btns = [toolbarBtn, triggerBtn].filter(Boolean);
    const prevTexts = btns.map(b => b.textContent);
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    btns.forEach(b => {
      b.disabled = true;
      b.textContent = t("ui.probingBtn", "⏳ Probing...");
    });
    app?.flashBanner(t("ui.probingServices", "Probing homelab services (HTTP/TCP)..."), 12000);

    try {
      const resp = await fetch(apiUrl("/api/service-check"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(nodeId ? { nodeIds: [nodeId] } : {}),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const res = await resp.json();
      if (!res.ok || !res.topology) throw new Error(res.error || "Service probe failed");

      app?.mergeServerSnapshot(res.topology, { version: res.topology.meta?.version });
      // Ensure services array syncs even if mergeServerSnapshot doesn't copy empty arrays
      const dataNodes = app?.getData()?.nodes || [];
      const freshById = new Map((res.topology.nodes || []).map(n => [n.id, n]));
      for (const n of dataNodes) {
        const f = freshById.get(n.id);
        if (f && Array.isArray(f.services)) n.services = f.services;
      }

      app?.saveData(false);
      app?.render();
      app?.renderInspector();

      const secs = ((Number(res.durationMs) || 0) / 1000).toFixed(1);
      app?.flashBanner(
        `${t("ui.probedWord", "🩺 Probed")} ${res.checked || 0} ${t("ui.servicesWord", "service(s) in")} ${secs}s: ${res.up || 0} ${t("ui.svcUpWord", "up")}, ${res.down || 0} ${t("ui.svcDownWord", "down")}`,
        6000
      );
      if (app?.getActiveTab() === "stats" || app?.getActiveTab() === "audit") {
        fetchHistory();
      }
    } catch (err) {
      app?.flashBanner(`⚠ ${t("ui.probeFailed", "Service probe failed")}: ${err.message}`, 6000);
    } finally {
      serviceCheckBusy = false;
      btns.forEach((b, idx) => {
        b.disabled = false;
        b.textContent = prevTexts[idx];
      });
    }
  }

  // ==================== History & Live Stats Tab ====================

  let cachedAlertsHistory = [];
  let cachedServiceHistory = {};
  let cachedDomainsCerts = [];
  let cachedVpnInventory = [];

  async function fetchDomainsCerts(forceCheck) {
    try {
      const res = forceCheck
        ? await authFetch("/api/domains-certs/check", { method: "POST", body: JSON.stringify({}) })
        : await (await fetch(apiUrl("/api/domains-certs"))).json();
      if (res && res.ok) {
        cachedDomainsCerts = Array.isArray(res.items) ? res.items : [];
        renderDomainsCertsCard();
      }
    } catch {}
  }

  function renderDomainsCertsCard() {
    const el = byId("stats-domains-certs-list");
    if (!el) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!cachedDomainsCerts.length) {
      el.innerHTML = `<div class="hint">${esc(t("ui.noDomainsCerts", "No domains or SSL certificates tracked yet. Add one above."))}</div>`;
      return;
    }
    el.innerHTML = cachedDomainsCerts.map((item, idx) => {
      const days = item.daysLeft;
      const warn = Number(item.warnDays) || 14;
      const badgeCol = typeof days === "number"
        ? (days <= 7 ? "var(--red)" : (days <= warn ? "var(--amber)" : "var(--green)"))
        : "var(--muted)";
      const daysTxt = typeof days === "number" ? `${days}d` : (item.error ? t("ui.errorLabel", "Error") : "—");
      const metaTxt = item.type === "ssl"
        ? `:${item.port || 443}${item.issuer ? ` · ${item.issuer}` : ""}`
        : (item.registrar || "RDAP");
      return `<div class="event-row" style="justify-content:space-between;gap:8px">
        <div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
          <span class="badge">${esc(String(item.type || "domain").toUpperCase())}</span>
          <b>${esc(item.target)}</b>
          <span class="hint">${esc(metaTxt)}</span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-shrink:0">
          <span class="badge" style="color:${badgeCol};border-color:${badgeCol}">${esc(daysTxt)}</span>
          <button type="button" class="btn xs danger btn-del-dc" data-idx="${idx}">✕</button>
        </div>
      </div>`;
    }).join("");
    el.querySelectorAll(".btn-del-dc").forEach(btn => {
      btn.addEventListener("click", async () => {
        const idx = Number(btn.dataset.idx);
        const next = cachedDomainsCerts.filter((_, i) => i !== idx);
        try {
          const res = await authFetch("/api/domains-certs", { method: "POST", body: JSON.stringify({ items: next }) });
          if (res.ok) {
            cachedDomainsCerts = res.items || next;
            renderDomainsCertsCard();
          }
        } catch (err) {
          app?.flashBanner?.(`⚠ ${window.LanMapI18n?.translateMsg?.(err.message) || err.message}`, 4000);
        }
      });
    });
  }

  async function fetchVpnInventory() {
    try {
      const resp = await fetch(apiUrl("/api/vpn-inventory"));
      if (!resp.ok) return;
      const res = await resp.json();
      if (res && res.ok) {
        cachedVpnInventory = Array.isArray(res.items) ? res.items : [];
        renderVpnInventoryCard();
      }
    } catch {}
  }

  function renderVpnInventoryCard() {
    const el = byId("stats-vpn-inv-list");
    if (!el) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!cachedVpnInventory.length) {
      el.innerHTML = `<div class="hint">${esc(t("ui.noVpnInventory", "No WireGuard, Tailscale, or Site-to-Site VPN peers detected yet."))}</div>`;
      return;
    }
    el.innerHTML = cachedVpnInventory.map(v => `
      <div class="event-row" style="justify-content:space-between;gap:8px">
        <div style="min-width:0">
          <span style="color:${v.online ? "var(--green)" : "var(--red)"}">●</span>
          <span class="badge">${esc(v.type)}</span>
          <b>${esc(v.name)}</b>
          ${v.tunnelIp ? `<span class="hint">${esc(v.tunnelIp)}</span>` : ""}
          ${v.mac ? `<span class="hint">· ${esc(v.mac)}</span>` : ""}
        </div>
        <div class="hint" style="flex-shrink:0">${esc(v.connectedTo || "")}${v.site ? ` (${esc(v.site)})` : ""}</div>
      </div>
    `).join("");
  }

  function toggleReportProviderFields() {
    const prov = byId("set-rep-provider")?.value || "smtp";
    const isOauth = prov === "gmail" || prov === "m365";
    const smtpEl = byId("set-rep-smtp-fields");
    const oauthEl = byId("set-rep-oauth-fields");
    if (smtpEl) smtpEl.style.display = isOauth ? "none" : "";
    if (oauthEl) oauthEl.style.display = isOauth ? "" : "none";
    const port = byId("set-rep-smtp-port");  // the usual port of the other kind; an own port stays
    if (port && prov === "smtps" && port.value === "587") port.value = "465";
    if (port && prov === "smtp" && port.value === "465") port.value = "587";
  }

  function showReportMsg(kind, text) {
    const el = byId("set-reports-msg");
    if (el) { el.textContent = text; el.className = `settings-msg ${kind}`; }
  }

  // When the last report went out, and why the newest one did not (also a scheduled one that nobody watched).
  function renderReportLast(rep) {
    const el = byId("set-reports-last");
    if (!el) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const why = rep.lastError ? window.LanMapCore.serverText(rep.lastErrorKey, rep.lastError, rep.lastErrorParams) : "";
    const when = rep.lastSentAt ? `${t("ui.v69LastSent", "Last sent")}: ${window.LanMapI18n?.formatDateTime?.(rep.lastSentAt) || rep.lastSentAt}` : "";
    el.innerHTML = [when ? esc(when) : "", why ? `<span style="color:var(--red)">⚠ ${esc(why)}</span>` : ""].filter(Boolean).join("<br>");
    el.style.display = when || why ? "" : "none";
  }

  async function loadReportSettings() {
    try {
      const resp = await apiFetch("/api/reports/settings");
      if (!resp.ok) return;
      const res = await resp.json();
      const rep = res?.reports;
      if (!rep) return;
      if (byId("set-rep-enabled")) byId("set-rep-enabled").checked = Boolean(rep.enabled);
      if (byId("set-rep-mode")) byId("set-rep-mode").value = rep.mode || "executive";
      if (byId("set-rep-format")) byId("set-rep-format").value = rep.format || "pdf";
      if (byId("set-rep-sched")) byId("set-rep-sched").value = String(rep.scheduleHours || 0);
      if (byId("set-rep-provider")) byId("set-rep-provider").value = rep.provider || "smtp";
      if (byId("set-rep-to")) byId("set-rep-to").value = rep.to || "";
      if (byId("set-rep-from")) byId("set-rep-from").value = rep.from || "";
      if (byId("set-rep-smtp-host")) byId("set-rep-smtp-host").value = rep.smtpHost || "";
      if (byId("set-rep-smtp-port")) byId("set-rep-smtp-port").value = String(rep.smtpPort || 587);
      if (byId("set-rep-user")) byId("set-rep-user").value = rep.username || "";
      if (byId("set-rep-cid")) byId("set-rep-cid").value = rep.clientId || "";
      if (byId("set-rep-tenant")) byId("set-rep-tenant").value = rep.tenantId || "common";
      toggleReportProviderFields();
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const b = byId("set-reports-badge");
      if (b) {
        b.className = "badge";
        if (rep.ready) {
          b.classList.add("ok");
          b.textContent = t("ui.configuredLabel", "Configured");
        } else {
          b.textContent = t("ui.notConfiguredLabel", "Not Configured");
        }
      }
      for (const [id, saved] of [["set-rep-pass", rep.hasPassword], ["set-rep-csec", rep.hasClientSecret]]) {
        const el = byId(id);
        if (el) { el.value = ""; el.placeholder = saved ? t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)") : ""; }
      }
      renderReportLast(rep);
    } catch {}
  }

  async function fetchAlertHistory() {
    try {
      const resp = await fetch(apiUrl("/api/alerts/history"));
      if (!resp.ok) return;
      const res = await resp.json();
      if (!res.ok) return;
      cachedAlertsHistory = Array.isArray(res.alerts) ? res.alerts : [];
      cachedServiceHistory = (res.serviceHistory && typeof res.serviceHistory === "object") ? res.serviceHistory : {};
      renderServiceLatencyCard();
      renderAlertHistoryCard();
    } catch {}
  }

  let svcLatPage = 1;
  let svcLatShowAll = false;
  const SVC_LAT_PAGE_SIZE = 10;

  function renderServiceLatencyCard() {
    const el = byId("stats-services-list");
    if (!el) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const entries = Object.entries(cachedServiceHistory || {}).filter(([, arr]) => Array.isArray(arr) && arr.length);
    if (!entries.length) {
      el.innerHTML = `<div class="hint">${esc(t("ui.noServiceHistory", "Run 🩺 Probe Services to record service latency & TLS expiry."))}</div>`;
      return;
    }
    const totalPages = Math.max(1, Math.ceil(entries.length / SVC_LAT_PAGE_SIZE));
    if (svcLatPage > totalPages) svcLatPage = totalPages;
    if (svcLatPage < 1) svcLatPage = 1;
    const slice = svcLatShowAll
      ? entries
      : entries.slice((svcLatPage - 1) * SVC_LAT_PAGE_SIZE, svcLatPage * SVC_LAT_PAGE_SIZE);
    const rowsHtml = slice.map(([, samples]) => {
      const last = samples[samples.length - 1];
      const vals = samples.map(s => Number(s.ms) || 0);
      const maxMs = Math.max(1, ...vals);
      const pts = vals.map((v, idx) => {
        const x = vals.length === 1 ? 28 : (idx / (vals.length - 1)) * 56;
        const y = 14 - (v / maxMs) * 12;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      }).join(" ");
      const tlsWarn = (typeof last.tlsDaysLeft === "number" && last.tlsDaysLeft < 14)
        ? `<span class="badge" style="color:var(--amber);border-color:var(--amber)">🔒 ${last.tlsDaysLeft}d</span>`
        : (typeof last.tlsDaysLeft === "number" ? `<span class="hint">🔒 ${last.tlsDaysLeft}d</span>` : "");
      return `<div class="event-row" style="justify-content:space-between;gap:8px">
        <div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
          <span style="color:${last.ok ? "var(--green)" : "var(--red)"}">●</span>
          <b>${esc(last.label)}</b> · ${esc(last.name)} <span class="hint">(:${last.port})</span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-shrink:0">
          ${tlsWarn}
          <svg width="56" height="16" viewBox="0 0 56 16"><polyline fill="none" stroke="${last.ok ? "#38bdf8" : "#ef4444"}" stroke-width="1.5" points="${pts}"/></svg>
          <span class="hint" style="min-width:38px;text-align:right">${last.ok && last.ms != null ? `${last.ms}ms` : "—"}</span>
        </div>
      </div>`;
    }).join("");
    const pagerHtml = entries.length > SVC_LAT_PAGE_SIZE
      ? `<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-top:8px;padding-top:6px;border-top:1px solid var(--border);font-size:11.5px">
          <div style="display:flex;align-items:center;gap:6px">
            ${svcLatShowAll ? "" : `<button type="button" class="btn xs" id="svc-lat-prev" ${svcLatPage <= 1 ? "disabled" : ""}>◀</button>
            <span class="hint">${esc(t("ui.v27SvcPage", "Page"))} ${svcLatPage} / ${totalPages} (${entries.length})</span>
            <button type="button" class="btn xs" id="svc-lat-next" ${svcLatPage >= totalPages ? "disabled" : ""}>▶</button>`}
          </div>
          <button type="button" class="btn xs" id="svc-lat-all">${esc(svcLatShowAll ? t("ui.v27SvcPaginate", "10 / page") : `${t("ui.v27SvcShowAll", "Show All")} (${entries.length})`)}</button>
        </div>`
      : "";
    el.innerHTML = rowsHtml + pagerHtml;
    el.querySelector("#svc-lat-prev")?.addEventListener("click", () => { svcLatPage = Math.max(1, svcLatPage - 1); renderServiceLatencyCard(); });
    el.querySelector("#svc-lat-next")?.addEventListener("click", () => { svcLatPage = Math.min(totalPages, svcLatPage + 1); renderServiceLatencyCard(); });
    el.querySelector("#svc-lat-all")?.addEventListener("click", () => { svcLatShowAll = !svcLatShowAll; renderServiceLatencyCard(); });
  }

  function renderAlertHistoryCard() {
    const el = byId("stats-alerts-list");
    if (!el) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!cachedAlertsHistory.length) {
      el.innerHTML = `<div class="hint">${esc(t("ui.noAlertsHistory", "No webhook alerts recorded yet."))}</div>`;
      return;
    }
    el.innerHTML = cachedAlertsHistory.slice(0, 30).map(al => {
      const tsStr = window.LanMapI18n?.formatDateTime?.(al.ts) || String(al.ts || "").replace("T", " ").slice(0, 19);
      const statusBadge = al.ok
        ? `<span class="badge ok">${esc(t("ui.sentWord", "Sent"))}</span>`
        : `<span class="badge" style="color:var(--red)">${esc(t("ui.failedWord", "Failed"))}</span>`;
      const ackBtn = al.acked
        ? `<span class="hint">✓ ${esc(t("ui.ackedWord", "Acked"))}</span>`
        : `<button type="button" class="btn xs btn-ack-alert" data-aid="${esc(al.id)}">✅ ${esc(t("ui.ackBtn", "Ack"))}</button>`;
      return `<div class="event-row" style="justify-content:space-between;gap:8px;align-items:flex-start">
        <div style="min-width:0">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            ${statusBadge}
            <span class="badge">${esc(al.provider || "webhook")}</span>
            <b>${esc(al.label || al.kind || "")}</b>
            <span class="hint">${esc(tsStr)}</span>
          </div>
          <div class="hint" style="margin-top:2px">${esc(al.message || "")}</div>
          ${al.ok || !al.info ? "" : `<div class="hint" style="color:var(--red)">${esc(window.LanMapCore.serverText(al.infoKey, al.info, al.infoParams))}</div>`}
        </div>
        <div style="flex-shrink:0">${ackBtn}</div>
      </div>`;
    }).join("");
    el.querySelectorAll(".btn-ack-alert").forEach(btn => {
      btn.addEventListener("click", async () => {
        try {
          await window.LanMapCore.postJson(apiUrl("/api/alerts/ack"), { id: btn.dataset.aid });
          await fetchAlertHistory();
        } catch (err) {
          app?.flashBanner?.(`⚠ ${err.message}`, 4000);
        }
      });
    });
  }

  async function fetchHistory(opts = {}) {
    try {
      const resp = await fetch(apiUrl("/api/history"));
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const res = await resp.json();
      if (!res.ok) return;
      historyLoadedOnce = true;
      cachedHistory = {
        events: Array.isArray(res.events) ? res.events : [],
        rssi: (res.rssi && typeof res.rssi === "object") ? res.rssi : {},
        telemetry: Array.isArray(res.telemetry) ? res.telemetry : []
      };
      if (cachedHistory.telemetry.length) {
        mergeTelemetryHistory(cachedHistory.telemetry);
        renderHud();
      }
      if (opts.refreshInspectorNodeId) {
        const slot = byId("insp-rssi-spark-slot");
        const node = app?.getNode(opts.refreshInspectorNodeId);
        if (slot && node && slot.dataset.nid === node.id) {
          slot.innerHTML = buildDeviceRssiSparkHtml(node);
        }
      }
      if (opts.force) {
        const listEl = byId("stats-events-list");
        if (listEl) listEl._lastHtml = "";
      }
      if (app?.getActiveTab() === "stats") {
        renderStatsView();
      } else {
        renderEventsTimeline();
      }
      fetchAlertHistory();
      fetchDomainsCerts(false);
      fetchVpnInventory();
    } catch {
      // Silent fail when offline
    }
  }

  function buildMultiSeriesChartSvg(samples, seriesDefs, emptyText) {
    if (!samples.length || samples.length < 2) {
      return `<div class="hint" style="padding:28px 12px;text-align:center">${esc(emptyText || (window.LanMapI18n?.t?.("ui.waitingSamples", "Waiting for at least 2 live samples…") || "Waiting for at least 2 live samples…"))}</div>`;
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
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block" aria-label="${esc(window.LanMapI18n?.t?.("ui.throughputChartAria", "Throughput chart") || "Throughput chart")}">
        ${gridYs}
        ${seriesSvg}
        <text x="${padL}" y="${H - 6}" text-anchor="start" fill="var(--muted)" font-size="9.5">${esc(firstT)}</text>
        <text x="${padL + uW / 2}" y="${H - 6}" text-anchor="middle" fill="var(--muted)" font-size="9.5">${esc(midT)}</text>
        <text x="${W - padR}" y="${H - 6}" text-anchor="end" fill="var(--muted)" font-size="9.5">${esc(lastT)}</text>
      </svg>
    `;
  }

  function renderStatsStatusBadge() {
    const badge = byId("stats-status-badge");
    if (!badge) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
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
    const wanKpi = byId("stats-wan-kpi");
    const wanChart = byId("stats-wan-chart");
    const radioKpi = byId("stats-radio-kpi");
    const radioChart = byId("stats-radio-chart");
    const sysKpi = byId("stats-sys-kpi");
    const cpuCores = byId("stats-cpu-cores");

    const cur = latestLive;
    const topoRt = app?.getData()?.meta?.router;

    // WAN KPI + Chart
    if (wanKpi) {
      const rxNow = cur?.wan?.rxMbps ?? topoRt?.wanRxMbps;
      const txNow = cur?.wan?.txMbps ?? topoRt?.wanTxMbps;
      const rxSamples = telemetrySamples.map(s => s.wan?.rxMbps).filter(v => typeof v === "number");
      const peakRx = rxSamples.length ? Math.max(...rxSamples) : rxNow;
      const avgRx = rxSamples.length ? (rxSamples.reduce((a, b) => a + b, 0) / rxSamples.length) : rxNow;
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      wanKpi.innerHTML = `
        <div class="hud-stat"><span class="hint">${esc(t("ui.downloadWord", "Download"))}</span><strong style="color:#38bdf8">${esc(fmtMbps(rxNow))} <small>Mbps</small></strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("ui.uploadWord", "Upload"))}</span><strong style="color:#34d399">${esc(fmtMbps(txNow))} <small>Mbps</small></strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("ui.peakDown", "Peak ↓"))}</span><strong>${esc(fmtMbps(peakRx))} <small>Mbps</small></strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("ui.avgDown", "Avg ↓"))}</span><strong>${esc(fmtMbps(avgRx))} <small>Mbps</small></strong></div>
      `;
    }
    if (wanChart) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const emptyMsg = liveMode === "unconfigured" || liveMode === "windows"
        ? (liveMessage || t("ui.asusStreamConfigHint", "Configure ASUS router in Settings on Linux/Docker to stream live WAN bandwidth."))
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
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      radioKpi.innerHTML = `
        <div class="hud-stat"><span class="hint">5 GHz</span><strong style="color:#a78bfa">${esc(fmtMbps(sumRadio(cur?.wifi5g)))} <small>Mbps</small></strong></div>
        <div class="hud-stat"><span class="hint">2.4 GHz</span><strong style="color:#fbbf24">${esc(fmtMbps(sumRadio(cur?.wifi2g)))} <small>Mbps</small></strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("ui.wiredLan", "Wired LAN"))}</span><strong style="color:#2dd4bf">${esc(fmtMbps(sumRadio(cur?.wired)))} <small>Mbps</small></strong></div>
      `;
    }
    if (radioChart) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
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
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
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
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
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
    const d = app?.getData();
    const nodes = d?.nodes || [];
    const links = d?.links || [];
    const routerMeta = d?.meta?.router;

    const apNodes = nodes.filter(n =>
      n.aimesh ||
      n.category === "router" ||
      (n.category === "ap" && (n.icon === "asus" || /asus|aimesh/i.test(`${n.vendor || ""} ${n.label || ""}`)))
    );

    if (!apNodes.length) {
      el.innerHTML = `<div class="hint">${esc(window.LanMapI18n?.t?.("ui.noAsusAiMeshNodes", "No ASUS router or AiMesh nodes found in topology.") || "No ASUS router or AiMesh nodes found in topology.")}</div>`;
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
            ${app?.iconHtml ? app.iconHtml(n, 16) : ""}
            <div style="min-width:0">
              <div style="font-weight:600;font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(n.label)}</div>
              <div class="hint" style="font-size:11px">${esc([model, ip, fw ? "FW " + fw : ""].filter(Boolean).join(" · "))}</div>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-shrink:0">
            <span class="badge">${clientCount} ${clientCount === 1 ? (window.LanMapI18n?.t?.("ui.clientSingular", "client") || "client") : (window.LanMapI18n?.t?.("ui.clientPlural", "clients") || "clients")}</span>
            <span class="event-badge ${online ? "online" : "offline"}">${online ? (window.LanMapI18n?.t?.("ui.onlineStatus", "Online") || "Online") : (window.LanMapI18n?.t?.("ui.offlineStatus", "Offline") || "Offline")}</span>
          </div>
        </div>
      </div>`;
    }).join("");
    if (el._lastHtml !== html) {
      el._lastHtml = html;
      el.innerHTML = html;
    }
  }

  function renderEventsTimeline() {
    renderServiceLatencyCard();
    renderAlertHistoryCard();
    renderDomainsCertsCard();
    renderVpnInventoryCard();
    const listEl = byId("stats-events-list");
    const filterSel = byId("stats-events-filter");
    if (!listEl) return;

    const filter = filterSel ? filterSel.value : "all";
    const rawEvents = Array.isArray(cachedHistory.events) ? cachedHistory.events : [];
    const sorted = [...rawEvents].sort((a, b) => {
      const ta = Date.parse(a.ts || "") || 0;
      const tb = Date.parse(b.ts || "") || 0;
      return tb - ta;
    });

    const filtered = sorted.filter(ev => {
      if (!ev) return false;
      if (filter === "all") return true;
      if (filter === "offline") return ev.kind === "offline" || ev.kind === "wan_down" || ev.kind === "critical_offline";
      if (filter === "online") return ev.kind === "online" || ev.kind === "wan_up";
      return ev.kind === filter;
    });

    if (!filtered.length) {
      const t = (key, fb) => (window.LanMapI18n?.t?.(key, fb) || fb);
      const emptyHtml = `<div class="hint" style="padding:14px 4px">${esc(
        rawEvents.length
          ? t("ui.noEventsMatch", "No events match the selected filter.")
          : t("ui.noEventsYet", "No network events recorded yet. Run Check Online Status, Sync ASUS, or Probe Services to build history.")
      )}</div>`;
      if (listEl._lastHtml !== emptyHtml) {
        listEl._lastHtml = emptyHtml;
        listEl.innerHTML = emptyHtml;
      }
      return;
    }

    const kindLabel = (k) => {
      const t = (key, fb) => (window.LanMapI18n?.t?.(key, fb) || fb);
      const map = {
        offline: t("ui.evOffline", "OFFLINE"),
        critical_offline: t("ui.evCritical", "CRITICAL"),
        online: t("ui.evOnline", "ONLINE"),
        roam: t("ui.evRoam", "ROAM"),
        new_mac: t("ui.evNewMac", "NEW MAC"),
        service_down: t("ui.evSvcDown", "SVC DOWN"),
        wan_down: t("ui.evWanDown", "WAN DOWN"),
        wan_up: t("ui.evWanUp", "WAN UP")
      };
      return map[k] || String(k || "EVENT").toUpperCase();
    };

    const evHtml = filtered.slice(0, 120).map(ev => {
      const nodeExists = Boolean(ev.nodeId && app?.getNode(ev.nodeId));
      const tsStr = app?.formatScanTime ? app.formatScanTime(ev.ts) : (ev.ts || "");
      const badgeCls = ev.kind === "critical_offline" ? "critical_offline offline" : (ev.kind || "info");
      return `<div class="event-row${nodeExists ? " clickable" : ""}" ${nodeExists ? `data-nid="${esc(ev.nodeId)}" style="cursor:pointer"` : ""}>
        <span class="event-badge ${esc(badgeCls)}">${esc(kindLabel(ev.kind))}</span>
        <div style="flex:1;min-width:0">
          <div style="font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(ev.label || ev.nodeId || "Network")}</div>
          ${ev.detail ? `<div class="hint" style="font-size:11px">${esc(ev.detail)}</div>` : ""}
        </div>
        <span class="hint" style="font-size:10.5px;white-space:nowrap;flex-shrink:0">${esc(tsStr)}</span>
      </div>`;
    }).join("");
    if (listEl._lastHtml !== evHtml) {
      listEl._lastHtml = evHtml;
      listEl.innerHTML = evHtml;
    }
  }

  function computeUptimePct(nodeId, windowMs, isWan = false) {
    const now = Date.now();
    const start = now - windowMs;
    const events = (Array.isArray(cachedHistory.events) ? cachedHistory.events : [])
      .filter((ev) => {
        if (isWan) return (ev.kind === "wan_down" || ev.kind === "wan_up" || ((ev.nodeId === "wan" || ev.nodeId === "modem-isp") && (ev.kind === "offline" || ev.kind === "online")));
        return ev.nodeId === nodeId && (ev.kind === "offline" || ev.kind === "online" || ev.kind === "critical_offline");
      })
      .map((ev) => ({ ts: Date.parse(ev.ts), down: ev.kind === "offline" || ev.kind === "critical_offline" || ev.kind === "wan_down" }))
      .filter((ev) => Number.isFinite(ev.ts))
      .sort((a, b) => a.ts - b.ts);

    const node = app?.getNode?.(nodeId);
    const curDown = node ? (app?.getNodeOnlineState?.(node) === false) : false;
    if (!events.length) return curDown ? 0 : 100;

    let stateDown = false;
    for (const ev of events) {
      if (ev.ts <= start) stateDown = ev.down;
      else break;
    }
    let cursor = start;
    let downMs = 0;
    for (const ev of events) {
      if (ev.ts <= start) continue;
      if (ev.ts >= now) break;
      if (stateDown) downMs += (ev.ts - cursor);
      stateDown = ev.down;
      cursor = ev.ts;
    }
    if (stateDown) downMs += (now - cursor);
    return Math.max(0, Math.min(100, Math.round(((windowMs - downMs) / windowMs) * 1000) / 10));
  }

  function renderUptimePanel() {
    const el = byId("stats-uptime-list");
    if (!el || !app) return;
    const nodes = app.getData?.()?.nodes || [];
    const critical = nodes.filter((n) =>
      n.critical === true ||
      n.id === "wan" ||
      n.id === "modem-isp" ||
      n.id === "gw-1" ||
      /truenas|lancache|home assistant/i.test(n.label || "")
    ).slice(0, 10);

    const DAY_MS = 24 * 3600 * 1000;
    const WEEK_MS = 7 * DAY_MS;

    const uptimeHtml = critical.map((n) => {
      const isWan = n.category === "wan" || n.category === "modem";
      const u24 = computeUptimePct(n.id, DAY_MS, isWan);
      const u7d = computeUptimePct(n.id, WEEK_MS, isWan);
      const col = (u) => u >= 99.5 ? "#34d399" : (u >= 95 ? "#fbbf24" : "#f87171");
      return `<div class="event-row" data-nid="${esc(n.id)}">
        <div style="flex:1;min-width:0;display:flex;align-items:center;gap:8px">
          ${app.iconHtml ? app.iconHtml(n, 15) : ""}
          <span style="font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(n.label)}</span>
        </div>
        <div style="display:flex;gap:10px;font-family:ui-monospace,Consolas,monospace;font-size:11.5px;flex-shrink:0">
          <span>24h: <b style="color:${col(u24)}">${u24.toFixed(1)}%</b></span>
          <span>${esc(window.LanMapI18n?.t?.("ui.days7d", "7d:") || "7d:")} <b style="color:${col(u7d)}">${u7d.toFixed(1)}%</b></span>
        </div>
      </div>`;
    }).join("") || `<div class="hint">${esc(window.LanMapI18n?.t?.("ui.noCriticalDevs", "No critical devices marked yet.") || "No critical devices marked yet.")}</div>`;
    if (el._lastHtml !== uptimeHtml) {
      el._lastHtml = uptimeHtml;
      el.innerHTML = uptimeHtml;
    }
  }

  function updateStatsSourceBadges() {
    const nodes = app?.getData?.()?.nodes || [];
    const routerNode = nodes.find(n => n.category === "router");
    const routerName = latestLive?.model || routerNode?.model || routerNode?.label || lastSettings?.asus?.host || "";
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

  function renderStatsView() {
    updateStatsSourceBadges();
    renderStatsStatusBadge();
    renderStatsCharts();
    renderAiMeshList();
    renderUptimePanel();
    renderEventsTimeline();
  }

  function jumpToDeviceOnMap(nodeId) {
    if (!nodeId || !app) return;
    const node = app.getNode(nodeId);
    if (!node) return;
    if (typeof app.setSelected === "function") {
      app.setSelected({ kind: "node", id: nodeId });
    }
    app.switchTab("map", { focusNodeId: nodeId });
    if (typeof app.getCanvasWrap === "function" && typeof app.getView === "function" && typeof app.applyTransform === "function") {
      const wrap = app.getCanvasWrap();
      const v = app.getView();
      if (wrap && v) {
        const rect = wrap.getBoundingClientRect();
        const nextView = {
          x: rect.width / 2 - node.x * v.scale,
          y: rect.height / 2 - node.y * v.scale,
          scale: v.scale
        };
        if (typeof app.setView === "function") app.setView(nextView);
        else { v.x = nextView.x; v.y = nextView.y; }
        app.applyTransform();
      }
    }
    app.render();
    app.renderInspector();
  }

  // ==================== Settings: Live Poll, Webhook Alerts & Backups ====================

  function updateAlertPlaceholders(provider, alerts) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const urlEl = byId("set-alert-url");
    const chatEl = byId("set-alert-chatid");
    const tokEl = byId("set-alert-token");
    if (urlEl) {
      if (alerts?.hasWebhookUrl) {
        urlEl.placeholder = alerts.webhookMasked
          ? `${alerts.webhookMasked} (${t("ui.savedLeaveBlankShort", "saved — leave blank to keep")})`
          : t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)");
      } else {
        const ph = {
          discord: "https://discord.com/api/webhooks/...",
          slack: "https://hooks.slack.com/services/...",
          pushover: t("ui.pushoverUrlPh", "Not needed (enter App Token & User Key below)"),
          telegram: t("ui.telegramWebhookPh", "Optional (leave blank if using Bot Token + Chat ID)"),
          homeassistant: "https://homeassistant.local:8123/api/services/notify/notify",
          generic: "https://example.com/webhook"
        };
        urlEl.placeholder = ph[provider] || ph.generic;
      }
    }
    if (chatEl) {
      chatEl.placeholder = provider === "pushover"
        ? t("ui.pushoverUserPh", "Pushover User Key (e.g. uQiRzpo4DXghDmr9QzzfQu27cmVRsG)")
        : t("ui.telegramChatIdPh", "e.g. 123456789 (Telegram Chat ID)");
    }
    if (tokEl) {
      tokEl.placeholder = alerts?.hasAuthToken
        ? t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)")
        : (provider === "telegram"
            ? t("ui.telegramBotTokPh", "Telegram Bot Token (123456:ABC...)")
            : (provider === "pushover"
                ? t("ui.pushoverAppTokPh", "Pushover App Token (e.g. azGDORePK8gMaC0QOYAMyEEuzJnyUi)")
                : t("ui.optionalBearerPh", "Optional Bearer / Auth token")));
    }
  }

  // The Sync menu lists an integration only once it is set up in Settings (they used to be listed always,
  // and a click on one that was never configured only flashed an error).
  function syncMenuFollowsIntegrations(res) {
    const show = {
      "btn-asus-sync": res.asus?.configured,
      "btn-sagemcom-toolbar-sync": res.sagemcom?.configured,
      "btn-dirigera-toolbar-sync": res.dirigera?.configured,
      "btn-hue-toolbar-sync": res.hue?.configured,
      "btn-ha-toolbar-sync": res.homeAssistant?.configured,
    };
    for (const [id, on] of Object.entries(show)) {
      const b = byId(id);
      if (b && on !== undefined) b.classList.toggle("hidden", !on);
    }
  }

  function onSettingsLoaded(res) {
    if (!res || typeof res !== "object") return;
    try { syncMenuFollowsIntegrations(res); } catch (_) {}
    const prevConfigured = Boolean(lastSettings?.asus?.configured);
    const prevHost = String(lastSettings?.asus?.host || "") + "|" + String(lastSettings?.asus?.routerType || "asus");
    const prevSupported = lastSettings ? lastSettings.asusSupported !== false : null;
    const prevPoll = livePollSeconds;

    lastSettings = res;
    if (res.livePollSeconds !== undefined && res.livePollSeconds !== null) {
      livePollSeconds = clampPoll(res.livePollSeconds);
      const pollSel = byId("set-live-poll");
      if (pollSel) {
        const valStr = String(livePollSeconds);
        if (![...pollSel.options].some(o => o.value === valStr)) {
          const opt = document.createElement("option");
          opt.value = valStr;
          opt.textContent = (window.LanMapI18n?.t?.("ui.everySecondsOpt", "Every {s}s") || "Every {s}s").replace("{s}", valStr);
          pollSel.appendChild(opt);
        }
        pollSel.value = valStr;
      }
    }

    const alerts = res.alerts || {};
    const provider = alerts.provider || "discord";
    const enabledChk = byId("set-alert-enabled");
    const provSel = byId("set-alert-provider");
    const urlEl = byId("set-alert-url");
    const urlHintEl = byId("set-alert-url-hint");
    const clearUrlBtn = byId("btn-clear-alert-url");
    const chatEl = byId("set-alert-chatid");
    const tokEl = byId("set-alert-token");
    const tokHintEl = byId("set-alert-token-hint");
    const clearTokBtn = byId("btn-clear-alert-token");
    const newMacChk = byId("set-alert-newmac");
    const critChk = byId("set-alert-critical");
    const wanChk = byId("set-alert-wan");
    const roamChk = byId("set-alert-roam");
    const svcChk = byId("set-alert-svc");
    const baseChk = byId("set-alert-baseline");
    const coolInp = byId("set-alert-cooldown");

    if (enabledChk) enabledChk.checked = Boolean(alerts.enabled);
    if (provSel) provSel.value = provider;
    if (urlEl) urlEl.value = "";
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (urlHintEl) {
      urlHintEl.dataset.hasUrl = alerts.hasWebhookUrl ? "1" : "0";
      urlHintEl.dataset.masked = alerts.webhookMasked || "";
      urlHintEl.textContent = alerts.hasWebhookUrl
        ? t("ui.webhookSavedHint", "Webhook URL saved ({masked} — leave blank to keep existing).").replace("{masked}", alerts.webhookMasked || "masked")
        : t("ui.noWebhookSaved", "No webhook URL saved yet.");
    }
    if (clearUrlBtn) clearUrlBtn.disabled = !alerts.hasWebhookUrl;
    if (chatEl) chatEl.value = alerts.telegramChatId || "";
    if (tokEl) tokEl.value = "";
    if (tokHintEl) {
      tokHintEl.dataset.hasTok = alerts.hasAuthToken ? "1" : "0";
      tokHintEl.textContent = alerts.hasAuthToken
        ? t("ui.authTokenSavedHint", "Auth / Bot token saved on server (leave blank to keep existing).")
        : t("ui.noAuthTokenSaved", "No auth / bot token saved yet.");
    }
    if (clearTokBtn) clearTokBtn.disabled = !alerts.hasAuthToken;
    if (newMacChk) newMacChk.checked = alerts.onNewMac !== undefined ? Boolean(alerts.onNewMac) : true;
    if (critChk) critChk.checked = alerts.onCriticalOffline !== undefined ? Boolean(alerts.onCriticalOffline) : true;
    if (wanChk) wanChk.checked = alerts.onWanDown !== undefined ? Boolean(alerts.onWanDown) : true;
    if (roamChk) roamChk.checked = Boolean(alerts.onRoam);
    if (svcChk) svcChk.checked = alerts.onServiceDown !== undefined ? Boolean(alerts.onServiceDown) : true;
    if (baseChk) baseChk.checked = Boolean(alerts.onBaselineDrift);
    if (coolInp) coolInp.value = String(alerts.cooldownMinutes ?? 15);
    if (res.dnsGuard && typeof res.dnsGuard === "object") {
      if (byId("set-dns-enabled")) byId("set-dns-enabled").checked = Boolean(res.dnsGuard.enabled);
      if (byId("set-dns-type") && res.dnsGuard.type) byId("set-dns-type").value = res.dnsGuard.type;
      if (byId("set-dns-url") && res.dnsGuard.url) byId("set-dns-url").value = res.dnsGuard.url;
    }
    if (byId("set-asus-enabled") && res.asus) {
      byId("set-asus-enabled").checked = Boolean(res.asus.enabled);
    }
    updateStatsCardVisibility(res);
    updateAlertPlaceholders(provider, alerts);
    applyMacLookupSettingsUi(res);

    // Reconnect live telemetry if configuration or poll rate changed
    const nextConfigured = Boolean(res.asus?.configured);
    const nextHost = String(res.asus?.host || "") + "|" + String(res.asus?.routerType || "asus");
    const nextSupported = res.asusSupported !== false;
    if (initialized && (prevConfigured !== nextConfigured || prevHost !== nextHost || prevSupported !== nextSupported || prevPoll !== livePollSeconds || (nextConfigured && liveMode === "error"))) {
      connectLiveTransport();
    }
  }

  function readAlertPayloadFromForm() {
    const provider = byId("set-alert-provider")?.value || "discord";
    const webhookUrl = (byId("set-alert-url")?.value || "").trim();
    const telegramChatId = (byId("set-alert-chatid")?.value || "").trim();
    const authToken = (byId("set-alert-token")?.value || "").trim();
    const cooldownRaw = parseInt(byId("set-alert-cooldown")?.value || "15", 10);
    const cooldownMinutes = Number.isFinite(cooldownRaw) ? Math.max(1, Math.min(1440, cooldownRaw)) : 15;

    const payload = {
      enabled: Boolean(byId("set-alert-enabled")?.checked),
      provider,
      telegramChatId,
      onNewMac: Boolean(byId("set-alert-newmac")?.checked),
      onCriticalOffline: Boolean(byId("set-alert-critical")?.checked),
      onWanDown: Boolean(byId("set-alert-wan")?.checked),
      onRoam: Boolean(byId("set-alert-roam")?.checked),
      onServiceDown: Boolean(byId("set-alert-svc")?.checked),
      onBaselineDrift: Boolean(byId("set-alert-baseline")?.checked),
      cooldownMinutes
    };
    if (webhookUrl) payload.webhookUrl = webhookUrl;
    if (authToken) payload.authToken = authToken;
    return payload;
  }

  async function saveAlertSettings() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    showBoxMsg("set-alerts-msg", "", "");
    const btn = byId("btn-save-alerts");
    if (btn) btn.disabled = true;
    try {
      onSettingsLoadedAll(await window.LanMapCore.postJson(apiUrl("/api/settings"), { alerts: readAlertPayloadFromForm() }));
      showBoxMsg("set-alerts-msg", "ok", t("ui.alertsSaved", "✓ Webhook alert settings saved."));
    } catch (err) {
      showBoxMsg("set-alerts-msg", "err", `${t("ui.saveFailed", "Failed to save alert settings")}: ${err.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function testAlertSettings() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    showBoxMsg("set-alerts-msg", "info", t("ui.testingBtn", "Sending test alert…"));
    const btn = byId("btn-test-alerts");
    if (btn) btn.disabled = true;
    try {
      await window.LanMapCore.postJson(apiUrl("/api/alerts/test"), { alerts: readAlertPayloadFromForm() });
      showBoxMsg("set-alerts-msg", "ok", `✓ ${t("ui.v43PushTestSent", "Test alert sent")}`);
    } catch (err) {
      showBoxMsg("set-alerts-msg", "err", `${t("ui.alertsTestFailed", "Test alert failed")}: ${err.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function sendDigest() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const btn = byId("btn-send-digest");
    if (btn) btn.disabled = true;
    try {
      const d = (await window.LanMapCore.postJson(apiUrl("/api/alerts/digest"), {})).digest;
      const list = (items) => items.slice(0, 8).join(", ") + (items.length > 8 ? ` +${items.length - 8}` : "");
      showBoxMsg("set-alerts-msg", "ok", `${t("ui.digestSentPrefix", "✓ Digest sent:")} ${[
        `${d.online}/${d.total} ${t("ui.onlineWord", "online")}`,
        d.wanMs === null ? "" : `${t("ui.digestWanLatency", "WAN Latency:")} ${d.wanMs} ms (${t("ui.digestLossWord", "loss")} ${d.lossPct}%)`,
        d.offline.length ? `${t("ui.digestOfflineLabel", "Offline:")} ${list(d.offline)}` : "",
        d.pools.length ? `${t("ui.digestPoolWarnings", "Pool Warnings:")} ${list(d.pools)}` : "",
        d.certs.length ? `${t("ui.digestCerts", "Expiring certificates:")} ${list(d.certs)}` : "",
      ].filter(Boolean).join(" | ")}`);
    } catch (err) {
      showBoxMsg("set-alerts-msg", "err", `⚠ ${err.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
    fetchAlertHistory();
  }

  async function clearAlertSecret(fieldKey, inputId) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const label = byId(inputId)?.closest(".field")?.querySelector("label")?.textContent.replace(/\s*\(.*\)\s*$/, "") || fieldKey;
    if (!await window.LanMapUI.confirm(t("ui.clearSavedConfirm", "Clear saved {label} from server settings?").replace("{label}", label), { danger: true })) return;
    showBoxMsg("set-alerts-msg", "", "");
    try {
      onSettingsLoaded(await window.LanMapCore.postJson(apiUrl("/api/settings"), { alerts: { [fieldKey]: true } }));
      showBoxMsg("set-alerts-msg", "ok", t("ui.alSecretCleared", "✓ {label}: removed from the server.").replace("{label}", label));
    } catch (err) {
      showBoxMsg("set-alerts-msg", "err", `${t("ui.saveFailed", "Failed to save alert settings")}: ${err.message}`);
    }
  }

  // ==================== MAC Lookup API (maclookup.app v2) ====================

  function updateMacCacheBadge(count) {
    const n = Math.max(0, Number(count) || 0);
    if (lastSettings && typeof lastSettings === "object") {
      if (!lastSettings.maclookup || typeof lastSettings.maclookup !== "object") {
        lastSettings.maclookup = {};
      }
      lastSettings.maclookup.cacheCount = n;
    }
    const badge = byId("mac-cache-badge");
    if (badge) badge.textContent = `${n} ${window.LanMapI18n?.t?.("ui.cachedWord", "cached") || "cached"}`;
  }

  function applyMacLookupSettingsUi(res) {
    const macCfg = res?.maclookup || {};
    const enabledChk = byId("set-mac-enabled");
    const autoChk = byId("set-mac-auto");
    const ttlEl = byId("set-mac-ttl");
    const keyEl = byId("set-mac-apikey");
    const keyHintEl = byId("set-mac-apikey-hint");
    const clearKeyBtn = byId("btn-clear-mac-key");

    if (enabledChk) enabledChk.checked = macCfg.enabled !== undefined ? Boolean(macCfg.enabled) : true;
    if (autoChk) autoChk.checked = macCfg.autoEnrich !== undefined ? Boolean(macCfg.autoEnrich) : true;
    if (ttlEl) ttlEl.value = String(macCfg.cacheTtlDays ?? 30);

    const hasKey = Boolean(macCfg.hasApiKey);
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (keyEl) {
      keyEl.value = "";
      keyEl.dataset.hasKey = hasKey ? "1" : "0";
      const ph = hasKey
        ? t("ui.macKeySavedPh", "•••••••• (saved — leave blank to keep)")
        : t("ui.macKeyOptPh", "Optional — free v2 works without key");
      keyEl.placeholder = ph;
      keyEl.dataset.i18nPhOrig = hasKey ? "•••••••• (saved — leave blank to keep)" : "Optional — free v2 works without key";
    }
    if (keyHintEl) {
      keyHintEl.dataset.hasKey = hasKey ? "1" : "0";
      keyHintEl.textContent = hasKey
        ? t("ui.macKeySavedHint", "API key saved on server (leave blank to keep existing key, or enter a new one to replace it).")
        : t("ui.macKeyNoneHint", "No API key saved (using keyless maclookup.app v2).");
    }
    if (clearKeyBtn) clearKeyBtn.disabled = !hasKey;
    updateMacCacheBadge(macCfg.cacheCount ?? 0);
  }

  async function saveMacSettings() {
    showBoxMsg("set-mac-msg", "", "");
    const ttlRaw = parseInt(byId("set-mac-ttl")?.value || "30", 10);
    if (!Number.isFinite(ttlRaw) || ttlRaw < 1 || ttlRaw > 365) {
      showBoxMsg("set-mac-msg", "err", "Cache TTL must be a whole number between 1 and 365 days.");
      return;
    }
    const enabled = Boolean(byId("set-mac-enabled")?.checked);
    const autoEnrich = Boolean(byId("set-mac-auto")?.checked);
    const apiKey = (byId("set-mac-apikey")?.value || "").trim();
    const payload = {
      maclookup: {
        enabled,
        autoEnrich,
        cacheTtlDays: ttlRaw,
        ...(apiKey ? { apiKey } : {})
      }
    };
    const btn = byId("btn-save-mac");
    if (btn) btn.disabled = true;
    try {
      const resp = await fetch(apiUrl("/api/settings"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
      onSettingsLoadedAll(res);
      showBoxMsg("set-mac-msg", "ok", window.LanMapI18n?.t?.("ui.macSaved", "✓ MAC Lookup settings saved.") || "✓ MAC Lookup settings saved.");
    } catch (err) {
      showBoxMsg("set-mac-msg", "err", `Failed to save MAC settings: ${err.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function clearMacApiKey() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!confirm(t("ui.confirmClearMacKey", "Clear saved MACLookup.app API key from server settings?"))) return;
    showBoxMsg("set-mac-msg", "", "");
    const btn = byId("btn-clear-mac-key");
    const wasDisabled = btn ? btn.disabled : false;
    if (btn) btn.disabled = true;
    try {
      const resp = await fetch(apiUrl("/api/settings"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ maclookup: { clearApiKey: true } })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
      onSettingsLoaded(res);
      showBoxMsg("set-mac-msg", "ok", "✓ Saved MACLookup.app API key cleared.");
    } catch (err) {
      if (btn) btn.disabled = wasDisabled;
      showBoxMsg("set-mac-msg", "err", `Failed to clear API key: ${err.message}`);
    }
  }

  async function enrichAllMacs() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    showBoxMsg("set-mac-msg", "info", t("ui.macEnrichingMsg", "Enriching all devices with MAC addresses…"));
    const btn = byId("btn-mac-enrich-all");
    const prevText = btn ? btn.textContent : "";
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("ui.enrichingBtn", "⏳ Enriching…");
    }
    try {
      const resp = await fetch(apiUrl("/api/mac-enrich"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({})
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok || !res.topology) {
        throw new Error(res.error || `HTTP ${resp.status}`);
      }
      app?.mergeServerSnapshot?.(res.topology, { version: res.topology.meta?.version });
      app?.saveData?.(false);
      app?.render?.();
      app?.renderInspector?.();
      updateMacCacheBadge(res.cacheCount ?? 0);

      const enriched = Number(res.enriched) || 0;
      const fromCache = Number(res.fromCache) || 0;
      const apiCalls = Number(res.apiCalls) || 0;
      const errors = Number(res.errors) || 0;
      const totalNodes = Number(res.totalNodes) || 0;
      const summary = `${t("ui.macEnrichedSummary", "✓ Enriched")} ${enriched}/${totalNodes} ${t("ui.deviceWord", "device(s)")} (fromCache: ${fromCache}, apiCalls: ${apiCalls}, errors: ${errors}).`;
      showBoxMsg("set-mac-msg", errors > 0 && enriched === 0 ? "err" : "ok", summary);
    } catch (err) {
      showBoxMsg("set-mac-msg", "err", `MAC enrichment failed: ${err.message}`);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = prevText || t("ui.enrichAllBtn", "🔍 Enrich All Devices Now");
      }
    }
  }

  async function clearMacCache() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!confirm(t("ui.confirmClearMacCache", "Clear cached MAC vendor lookups from mac-cache.json?"))) return;
    showBoxMsg("set-mac-msg", "", "");
    const btn = byId("btn-mac-clear-cache");
    if (btn) btn.disabled = true;
    try {
      const resp = await fetch(apiUrl("/api/mac-cache/clear"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({})
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
      updateMacCacheBadge(res.cacheCount ?? 0);
      showBoxMsg("set-mac-msg", "ok", `✓ MAC lookup cache cleared (${Number(res.cacheCount) || 0} cached).`);
    } catch (err) {
      showBoxMsg("set-mac-msg", "err", `Failed to clear MAC cache: ${err.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function runMacLookupTest() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const inp = byId("mac-test-input");
    const resultEl = byId("mac-test-result");
    const mac = (inp?.value || "").trim();
    if (!mac) {
      if (resultEl) {
        resultEl.innerHTML = "";
        resultEl.classList.add("hidden");
      }
      showBoxMsg("set-mac-msg", "err", window.LanMapI18n?.t?.("ui.macEnterPrompt", "Enter a MAC address or OUI prefix (e.g. 08:BF:B8:AA:BB:CC).") || "Enter a MAC address or OUI prefix (e.g. 08:BF:B8:AA:BB:CC).");
      inp?.focus();
      return;
    }
    showBoxMsg("set-mac-msg", "", "");
    const btn = byId("btn-mac-test");
    const prevText = btn ? btn.textContent : "";
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("ui.lookingUpBtn", "⏳ Looking up…");
    }
    try {
      const resp = await fetch(apiUrl(`/api/mac-lookup?mac=${encodeURIComponent(mac)}`));
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok || !res.info) {
        throw new Error(res.error || `HTTP ${resp.status}`);
      }
      if (res.cacheCount !== undefined) updateMacCacheBadge(res.cacheCount);
      if (resultEl) {
        resultEl.innerHTML = renderMacMetaHtml(res.info, {
          showMac: true,
          mac: res.mac || mac,
          showCached: true,
          cached: Boolean(res.cached)
        });
        resultEl.classList.remove("hidden");
      }
    } catch (err) {
      if (resultEl) {
        resultEl.innerHTML = "";
        resultEl.classList.add("hidden");
      }
      showBoxMsg("set-mac-msg", "err", `MAC lookup test failed: ${err.message}`);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = prevText || (window.LanMapI18n?.t?.("ui.lookupTestBtn", "🔎 Lookup Test") || "🔎 Lookup Test");
      }
    }
  }

  // ==================== Topology Backups ====================

  function renderBackupsList(backups) {
    backupsCache = Array.isArray(backups) ? backups : [];
    const countEl = byId("backups-count");
    const listEl = byId("backups-list");
    if (countEl) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const unit = backupsCache.length === 1 ? t("ui.snapshotSingular", "snapshot") : t("ui.snapshotPlural", "snapshots");
      countEl.textContent = `${backupsCache.length} ${unit}`;
    }
    if (!listEl) return;

    if (!backupsCache.length) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      listEl.innerHTML = `<div class="hint">${t("ui.noBackupsYet", "No topology snapshots saved yet. Click <b>📸 Create Snapshot</b> or save topology changes to create one.")}</div>`;
      return;
    }

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const nodesUnit = t("ui.nodesUnit", "nodes");
    const linksUnit = t("ui.linksUnit", "links");
    const dlTxt = t("ui.downloadBtn", "⬇ Download");
    const resTxt = t("ui.restoreBtn", "↺ Restore");
    listEl.innerHTML = backupsCache.map(b => {
      const savedStr = app?.formatScanTime ? app.formatScanTime(b.savedAt) : (b.savedAt || "");
      return `<div class="backup-row">
        <div style="min-width:0;flex:1">
          <div style="font-size:12.5px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(b.name)}</div>
          <div class="hint" style="font-size:11px">v${esc(b.version ?? "?")} · ${esc(savedStr)} · ${Number(b.nodeCount) || 0} ${esc(nodesUnit)} · ${Number(b.linkCount) || 0} ${esc(linksUnit)} · ${esc(fmtSizeKb(b.sizeBytes))}</div>
        </div>
        <div style="display:flex;gap:6px;flex-shrink:0">
          <button type="button" class="btn xs btn-download-backup" data-backup-name="${esc(b.name)}" title="${esc(t("ui.downloadSnapshotTitle", "Download snapshot JSON"))}">${esc(dlTxt)}</button>
          <button type="button" class="btn xs primary btn-restore-backup" data-backup-name="${esc(b.name)}">${esc(resTxt)}</button>
        </div>
      </div>`;
    }).join("");
  }

  const offsiteT = (key, fb) => window.LanMapI18n?.t?.(key, fb) || fb;

  async function loadOffsiteBackupConfig() {
    if (!byId("v78-offsite-type")) return;
    try {
      const resp = await fetch(apiUrl("/api/backups/offsite-config"));
      if (!resp.ok) return;
      const res = await resp.json();
      const c = res.config || {};
      const setV = (id, v) => { const el = byId(id); if (el) el.value = v ?? ""; };
      const setC = (id, v) => { const el = byId(id); if (el) el.checked = !!v; };
      setC("v78-offsite-enabled", c.enabled);
      setV("v78-offsite-type", c.target_type || "local_folder");
      setV("v78-offsite-keep", c.keep_count || 14);
      setC("v78-offsite-enc", c.encrypt !== false);
      setV("v78-offsite-local-path", c.local_path || "");
      setV("v78-offsite-dav-url", c.webdav_url || "");
      setV("v78-offsite-dav-user", c.webdav_user || "");
      setV("v78-offsite-s3-ep", c.s3_endpoint || "");
      setV("v78-offsite-s3-bucket", c.s3_bucket || "");
      setV("v78-offsite-s3-prefix", c.s3_prefix || "lannoc-backups/");
      setV("v78-offsite-s3-region", c.s3_region || "us-east-1");
      setV("v78-offsite-s3-ak", c.s3_access_key || "");
      const stEl = byId("v78-offsite-status");
      if (stEl) stEl.textContent = c.enabled ? (c.last_sync_ok === false ? offsiteT("errorLabel", "Error") : offsiteT("v48Enabled", "Enabled")) : offsiteT("v75Off", "Off");
      const lastEl = byId("v78-offsite-last");
      if (lastEl) lastEl.textContent = c.last_sync_at ? `${offsiteT("lastSyncLabel", "Last sync")}: ${window.LanMapI18n?.formatDateTime?.(c.last_sync_at) || c.last_sync_at}${c.last_file ? ` (${c.last_file})` : ""}${c.last_sync_error ? ` · ${window.LanMapCore.serverText(c.last_sync_error_key, c.last_sync_error, c.last_sync_error_params)}` : ""}` : "";
      toggleOffsiteTargetFields();
    } catch (_) {}
  }

  function toggleOffsiteTargetFields() {
    const typ = byId("v78-offsite-type")?.value || "local_folder";
    const loc = byId("v78-offsite-local-fields");
    const dav = byId("v78-offsite-webdav-fields");
    const s3 = byId("v78-offsite-s3-fields");
    if (loc) loc.style.display = typ === "local_folder" ? "grid" : "none";
    if (dav) dav.style.display = typ === "webdav" ? "grid" : "none";
    if (s3) s3.style.display = typ === "s3" ? "grid" : "none";
  }

  async function saveOffsiteBackupConfig() {
    const body = {
      enabled: !!byId("v78-offsite-enabled")?.checked,
      target_type: byId("v78-offsite-type")?.value || "local_folder",
      keep_count: Number(byId("v78-offsite-keep")?.value || 14),
      encrypt: !!byId("v78-offsite-enc")?.checked,
      passphrase: byId("v78-offsite-pass")?.value || "__KEEP__",
      local_path: byId("v78-offsite-local-path")?.value || "",
      webdav_url: byId("v78-offsite-dav-url")?.value || "",
      webdav_user: byId("v78-offsite-dav-user")?.value || "",
      webdav_password: byId("v78-offsite-dav-pass")?.value || "__KEEP__",
      s3_endpoint: byId("v78-offsite-s3-ep")?.value || "",
      s3_bucket: byId("v78-offsite-s3-bucket")?.value || "",
      s3_prefix: byId("v78-offsite-s3-prefix")?.value || "lannoc-backups/",
      s3_region: byId("v78-offsite-s3-region")?.value || "us-east-1",
      s3_access_key: byId("v78-offsite-s3-ak")?.value || "",
      s3_secret_key: byId("v78-offsite-s3-sk")?.value || "__KEEP__",
    };
    try {
      const resp = await fetch(apiUrl("/api/backups/offsite-config"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      showBoxMsg("v78-offsite-msg", "ok", `✓ ${offsiteT("offsiteSaved", "Offsite backup settings saved.")}`);
      loadOffsiteBackupConfig();
    } catch (err) {
      showBoxMsg("v78-offsite-msg", "err", err.message);
    }
  }

  async function runOffsiteBackupSyncNow() {
    showBoxMsg("v78-offsite-msg", "info", offsiteT("offsiteUploading", "Uploading the backup…"));
    const btn = byId("v78-offsite-sync");
    if (btn) btn.disabled = true;
    try {
      const resp = await fetch(apiUrl("/api/backups/offsite-sync"), { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      showBoxMsg("v78-offsite-msg", "ok", `✓ ${offsiteT("offsiteSynced", "Offsite backup uploaded")}: ${res.file || ""} (${res.bytes || 0} B)`);
      loadOffsiteBackupConfig();
    } catch (err) {
      showBoxMsg("v78-offsite-msg", "err", err.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // A backup file from the folder, WebDAV or S3 back in: first a look at what is in it, then a question, then the restore
  async function restoreFromOffsiteFile(file) {
    const core = window.LanMapCore;
    const label = offsiteT("offsiteRestoreBtn", "Restore from Offsite Backup");
    const btn = byId("v78-offsite-restore");
    btn.disabled = true;
    showBoxMsg("v78-offsite-msg", "", "");
    try {
      const data = await new Promise((resolve, reject) => {
        const rd = new FileReader();
        rd.onload = () => resolve(String(rd.result).split(",")[1] || "");
        rd.onerror = () => reject(rd.error);
        rd.readAsDataURL(file);
      });
      const body = { data, passphrase: byId("v78-offsite-restore-pass").value };
      const found = await core.postJson("/api/backups/offsite-restore", { ...body, check: true });
      const when = window.LanMapI18n?.formatDateTime?.(found.createdAt) || found.createdAt;
      const ask = core.serverText("offsiteRestoreAsk", "Backup from {when} with {n} devices. Replace the map of this server with it? The current map is backed up first.", { when, n: found.devices });
      if (!(await window.LanMapUI.confirm(ask, { title: label, confirmText: label, danger: true }))) return;
      const headers = await core.stepUpHeaders(label);
      if (!headers) return;
      await core.postJson("/api/backups/offsite-restore", { ...body, settings: byId("v78-offsite-restore-set").checked, endpoints: byId("v78-offsite-restore-ep").checked }, headers);
      window.location.reload();
    } catch (err) {
      showBoxMsg("v78-offsite-msg", "err", err.message);
    } finally {
      btn.disabled = false;
    }
  }

  if (!window._v78OffsiteBound) {
    window._v78OffsiteBound = true;
    byId("v78-offsite-type")?.addEventListener("change", toggleOffsiteTargetFields);
    byId("v78-offsite-save")?.addEventListener("click", saveOffsiteBackupConfig);
    byId("v78-offsite-sync")?.addEventListener("click", runOffsiteBackupSyncNow);
    byId("v78-offsite-restore")?.addEventListener("click", () => byId("v78-offsite-restore-file")?.click());
    byId("v78-offsite-restore-file")?.addEventListener("change", (ev) => {
      const file = ev.target.files?.[0];
      ev.target.value = "";
      if (file) restoreFromOffsiteFile(file);
    });
  }

  async function loadBackupsList() {
    loadOffsiteBackupConfig();
    try {
      const resp = await fetch(apiUrl("/api/backups"));
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const res = await resp.json();
      if (!res.ok) throw new Error(res.error || "Failed to load backups");
      renderBackupsList(res.backups || []);
    } catch (err) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const countEl = byId("backups-count");
      const listEl = byId("backups-list");
      if (countEl) countEl.textContent = t("ui.offlineWord", "Offline");
      if (listEl) listEl.innerHTML = `<div class="hint">${esc(t("ui.backupsUnavailOffline", "Backups unavailable while server is unreachable."))}</div>`;
    }
  }

  async function createManualBackup() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    showBoxMsg("set-backups-msg", "info", t("ui.creatingSnapshot", "Creating topology snapshot…"));
    const btn = byId("btn-create-backup");
    if (btn) btn.disabled = true;
    try {
      const resp = await fetch(apiUrl("/api/backups"), { method: "POST" });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      renderBackupsList(res.backups || []);
      showBoxMsg("set-backups-msg", "ok", `${t("ui.createdSnapshot", "✓ Created snapshot")} ${res.backup?.name || ""}.`);
    } catch (err) {
      showBoxMsg("set-backups-msg", "err", err.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function downloadBackupByName(name) {
    if (!name) return;
    try {
      const resp = await fetch(apiUrl(`/api/backups/download?name=${encodeURIComponent(name)}`));
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw window.LanMapCore.errorFrom(err, resp.status);
      }
      window.LanMapCore.saveFile(name, await resp.blob());
    } catch (err) {
      showBoxMsg("set-backups-msg", "err", err.message);
    }
  }

  async function restoreBackupByName(name) {
    if (!name) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!(await window.LanMapUI.confirm(t("ui.confirmRestoreBackup", 'Restore topology snapshot "{name}"? Your current topology.json will be backed up automatically first.').replace("{name}", name), { danger: true }))) {
      return;
    }
    try {
      const resp = await fetch(apiUrl("/api/backups/restore"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok || !res.topology) {
        throw window.LanMapCore.errorFrom(res, resp.status);
      }
      if (!res.topology.customIcons || typeof res.topology.customIcons !== "object") {
        res.topology.customIcons = {};
      }
      app?.setData(res.topology);
      app?.saveData(false);
      app?.setDirty(false);
      app?.render();
      app?.renderInspector();
      app?.renderNewDevices();
      app?.renderCustomIconsGallery();
      if (Array.isArray(res.backups)) renderBackupsList(res.backups);
      else await loadBackupsList();
      const done = t("ui.restoredTopoBanner", "↺ Restored topology v{ver} from {name}").replace("{ver}", String(res.version)).replace("{name}", name);
      showBoxMsg("set-backups-msg", "ok", done);
      app?.flashBanner(done, 5500);
    } catch (err) {
      showBoxMsg("set-backups-msg", "err", err.message);
    }
  }

  // ==================== Lifecycle & Public API ====================

  function updateStatsCardVisibility(res = lastSettings) {
    const grid = byId("stats-grid");
    if (!grid) return;
    const s = res || {};
    const asusOn = Boolean(s.asus?.enabled);
    const dnsOn = Boolean(s.dnsGuard?.enabled);
    const tnOn = Boolean(s.integrations?.truenasEnabled);
    const winOn = Boolean(s.integrations?.windowsEnabled);
    const sagOn = Boolean(s.sagemcom?.enabled);
    const ispOn = Boolean(s.speedtestTracker?.enabled);
    const anyOn = asusOn || dnsOn || tnOn || winOn || sagOn || ispOn;
    const vis = {
      header: anyOn,
      wan: asusOn,
      radio: asusOn,
      sys: asusOn,
      aimesh: asusOn,
      dns: dnsOn,
      truenas: tnOn,
      windows: winOn,
      sagemcom: sagOn,
      isp: ispOn,
      latency: anyOn,
      uptime: anyOn,
      events: anyOn,
    };
    grid.querySelectorAll(".stats-chart-card[data-stats-id]").forEach(card => {
      const sid = card.dataset.statsId;
      if (sid === "empty") {
        card.classList.toggle("hidden", anyOn);
      } else if (sid in vis) {
        card.classList.toggle("hidden", !vis[sid]);
      }
    });
  }

  function onTabChanged(tab) {
    if (tab === "stats") {
      updateStatsCardVisibility(lastSettings);
      renderStatsView();
      fetchHistory();
      if (lastSettings?.asus?.configured && lastSettings?.asusSupported !== false) {
        fetchLiveOnce();
      }
    } else if (tab === "audit") {
      renderEventsTimeline();
      fetchHistory();
    } else if (tab === "settings") {
      loadBackupsList();
    }
  }

  function onTopologySaved() {
    if (app?.getActiveTab() === "settings") {
      loadBackupsList();
    }
  }

  function getLatestStats() {
    return latestLive;
  }

  async function runLldpDiscover() {
    const btn = byId("btn-lldp-discover");
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (btn) { btn.disabled = true; btn.textContent = t("ui.probingBtn", "⏳ Probing..."); }
    try {
      const res = await authFetch("/api/lldp/discover", { method: "POST", body: JSON.stringify({}) });
      if ((res.linksCreated || 0) > 0 || (res.linksConfirmed || 0) > 0) {
        await app?.reloadTopology?.();
      }
      const msg = `${t("ui.lldpSummary", "🔗 LLDP/CDP")}: ${res.polled || 0} ${t("ui.hostsWord", "hosts")}, ${res.neighborsFound || 0} ${t("ui.neighborsWord", "neighbors")}, +${res.linksCreated || 0} ${t("ui.createdWord", "created")}, ${res.linksConfirmed || 0} ${t("ui.confirmedWord", "confirmed")}`;
      app?.flashBanner?.(msg, 6000);
    } catch (err) {
      app?.flashBanner?.(`⚠ LLDP/CDP: ${window.LanMapI18n?.translateMsg?.(err.message) || err.message}`, 6000);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = window.LanMapI18n?.t?.("ids.btn-lldp-discover", "🔗 LLDP / CDP Auto-Wire") || "🔗 LLDP / CDP Auto-Wire";
      }
    }
  }

  function init(appBridge) {
    app = appBridge;
    if (!initialized) {
      initialized = true;

      const collapseBtn = byId("btn-hud-collapse");
      if (collapseBtn) {
        collapseBtn.addEventListener("click", () => {
          hudCollapsed = !hudCollapsed;
          localStorage.setItem(HUD_COLLAPSE_KEY, hudCollapsed ? "true" : "false");
          applyHudCollapsedUi();
        });
      }
      applyHudCollapsedUi();

      const svcBtn = byId("btn-service-check");
      if (svcBtn) svcBtn.addEventListener("click", () => runServiceCheck(svcBtn));
      byId("btn-lldp-discover")?.addEventListener("click", runLldpDiscover);

      const evFilter = byId("stats-events-filter");
      if (evFilter) evFilter.addEventListener("change", renderEventsTimeline);

      const refHistBtn = byId("btn-refresh-history");
      if (refHistBtn) refHistBtn.addEventListener("click", () => fetchHistory({ force: true }));
      byId("btn-refresh-alerts")?.addEventListener("click", () => fetchAlertHistory());
      byId("btn-refresh-domains-certs")?.addEventListener("click", () => fetchDomainsCerts(true));
      byId("btn-refresh-vpn-inv")?.addEventListener("click", () => fetchVpnInventory());
      byId("btn-add-domain-cert")?.addEventListener("click", async (e) => {
        const btn = e.currentTarget;
        const type = byId("dc-add-type")?.value || "domain";
        const rawTarget = String(byId("dc-add-target")?.value || "").trim();
        const target = rawTarget.replace(/^https?:\/\//i, "").split("/")[0].trim();
        const listEl = byId("stats-domains-certs-list");
        if (!target) {
          byId("dc-add-target")?.focus?.({ preventScroll: true });
          if (listEl && !cachedDomainsCerts.length) listEl.innerHTML = `<div class="hint" style="color:var(--amber)">⚠️ example.com</div>`;
          return;
        }
        const port = Number(byId("dc-add-port")?.value || 443);
        const warnDays = Number(byId("dc-add-warn")?.value || 14);
        const next = [...cachedDomainsCerts, { type, target, port, warnDays }];
        const origTxt = btn ? btn.textContent : "+ Add";
        if (btn) { btn.disabled = true; btn.textContent = "⏳…"; }
        try {
          const res = await authFetch("/api/domains-certs", { method: "POST", body: JSON.stringify({ items: next }) });
          if (res && res.ok) {
            cachedDomainsCerts = res.items || next;
            if (byId("dc-add-target")) byId("dc-add-target").value = "";
            renderDomainsCertsCard();
          } else {
            const msg = res?.error || "Failed (check Admin PIN / login)";
            app?.flashBanner?.(`⚠ ${msg}`, 4500);
            if (listEl) listEl.innerHTML = `<div class="hint" style="color:var(--amber)">⚠️ ${esc(msg)}</div>`;
          }
        } catch (err) {
          const msg = window.LanMapI18n?.translateMsg?.(err.message) || err.message;
          app?.flashBanner?.(`⚠ ${msg}`, 4500);
          if (listEl) listEl.innerHTML = `<div class="hint" style="color:var(--amber)">⚠️ ${esc(msg)}</div>`;
        } finally {
          if (btn) { btn.disabled = false; btn.textContent = origTxt; }
        }
      });

      byId("set-rep-provider")?.addEventListener("change", toggleReportProviderFields);
      const saveReports = () => window.LanMapCore.postJson(apiUrl("/api/reports/settings"), {
        enabled: Boolean(byId("set-rep-enabled")?.checked),
        mode: byId("set-rep-mode")?.value || "executive",
        format: byId("set-rep-format")?.value || "pdf",
        scheduleHours: Number(byId("set-rep-sched")?.value || 0),
        provider: byId("set-rep-provider")?.value || "smtp",
        to: byId("set-rep-to")?.value || "",
        from: byId("set-rep-from")?.value || "",
        smtpHost: byId("set-rep-smtp-host")?.value || "",
        smtpPort: Number(byId("set-rep-smtp-port")?.value || 587),
        username: byId("set-rep-user")?.value || "",
        password: byId("set-rep-pass")?.value || "",
        clientId: byId("set-rep-cid")?.value || "",
        clientSecret: byId("set-rep-csec")?.value || "",
        tenantId: byId("set-rep-tenant")?.value || "common",
      });
      const repT = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      byId("btn-save-reports")?.addEventListener("click", async () => {
        try {
          await saveReports();
          showReportMsg("ok", repT("ui.reportsSaved", "✓ Report settings saved."));
          loadReportSettings();
        } catch (err) {
          showReportMsg("err", `⚠ ${err.message}`);
        }
      });
      byId("btn-send-report-now")?.addEventListener("click", async () => {
        showReportMsg("ok", repT("ui.sendingReport", "⏳ Sending report…"));
        try {
          await saveReports();  // send with what the card shows, not with what was saved before
          const res = await window.LanMapCore.postJson(apiUrl("/api/reports/send"), {});
          const w = res.warning;
          showReportMsg(w ? "err" : "ok", repT("ui.reportSent", "✓ Report sent.")
            + (w ? ` ⚠ ${window.LanMapCore.serverText(w.error_key, w.error, w.error_params)}` : ""));
        } catch (err) {
          showReportMsg("err", `⚠ ${err.message}`);
        }
        loadReportSettings();
      });
      byId("btn-rep-oauth-connect")?.addEventListener("click", async () => {
        try {
          await saveReports();  // the provider's answer is checked with the saved client ID and secret
          const res = await window.LanMapCore.fetchJson(apiUrl(`/api/reports/oauth-url?provider=${encodeURIComponent(byId("set-rep-provider")?.value || "gmail")}&origin=${encodeURIComponent(location.origin)}`));
          if (!/^https:\/\//i.test(String(res.url || ""))) throw window.LanMapCore.errorFrom(res, "");
          window.open(res.url, "lanmap_report_oauth", "width=560,height=680");
        } catch (err) {
          showReportMsg("err", `⚠ ${err.message}`);
        }
      });
      window.addEventListener("message", (ev) => {
        if (ev.origin !== window.location.origin) return;
        if (ev?.data?.type === "lanmap-report-oauth-fail") showReportMsg("err", `⚠ ${window.LanMapCore.errorFrom(ev.data, "").message}`);
        if (ev?.data?.type === "lanmap-report-oauth-ok") {
          showReportMsg("ok", repT("ui.emlConnected", "✓ Mailbox connected."));
          loadReportSettings();
        }
      });
      for (const fmt of ["pdf", "xml"]) {
        byId(`btn-dl-report-${fmt}`)?.addEventListener("click", async () => {
          const mode = byId("set-rep-mode")?.value || "executive";
          try {
            const resp = await apiFetch(`/api/reports/download?format=${fmt}&mode=${encodeURIComponent(mode)}`);
            if (!resp.ok) throw window.LanMapCore.errorFrom(await resp.json().catch(() => ({})), resp.status);
            window.LanMapCore.saveFile(`lannoc-${mode}-report.${fmt}`, await resp.blob());
          } catch (err) {
            showReportMsg("err", `⚠ ${err.message}`);
          }
        });
      }
      loadReportSettings();

      const evList = byId("stats-events-list");
      if (evList) {
        evList.addEventListener("click", (e) => {
          const row = e.target.closest(".event-row[data-nid]");
          if (row) jumpToDeviceOnMap(row.dataset.nid);
        });
      }

      const amList = byId("stats-aimesh-list");
      if (amList) {
        amList.addEventListener("click", (e) => {
          const row = e.target.closest(".aimesh-jump[data-nid]");
          if (row) jumpToDeviceOnMap(row.dataset.nid);
        });
      }

      const provSel = byId("set-alert-provider");
      if (provSel) {
        provSel.addEventListener("change", () => {
          updateAlertPlaceholders(provSel.value, lastSettings?.alerts);
        });
      }

      const saveAlertsBtn = byId("btn-save-alerts");
      if (saveAlertsBtn) saveAlertsBtn.addEventListener("click", saveAlertSettings);

      const testAlertsBtn = byId("btn-test-alerts");
      if (testAlertsBtn) testAlertsBtn.addEventListener("click", testAlertSettings);

      const clearUrlBtn = byId("btn-clear-alert-url");
      if (clearUrlBtn) clearUrlBtn.addEventListener("click", () => clearAlertSecret("clearWebhookUrl", "set-alert-url"));

      const clearTokBtn = byId("btn-clear-alert-token");
      if (clearTokBtn) clearTokBtn.addEventListener("click", () => clearAlertSecret("clearAuthToken", "set-alert-token"));

      const saveMacBtn = byId("btn-save-mac");
      if (saveMacBtn) saveMacBtn.addEventListener("click", saveMacSettings);

      const clearMacKeyBtn = byId("btn-clear-mac-key");
      if (clearMacKeyBtn) clearMacKeyBtn.addEventListener("click", clearMacApiKey);

      const enrichMacBtn = byId("btn-mac-enrich-all");
      if (enrichMacBtn) enrichMacBtn.addEventListener("click", enrichAllMacs);

      const clearMacCacheBtn = byId("btn-mac-clear-cache");
      if (clearMacCacheBtn) clearMacCacheBtn.addEventListener("click", clearMacCache);

      const testMacBtn = byId("btn-mac-test");
      if (testMacBtn) testMacBtn.addEventListener("click", runMacLookupTest);

      const testMacInp = byId("mac-test-input");
      if (testMacInp) {
        testMacInp.addEventListener("keydown", (e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            runMacLookupTest();
          }
        });
      }

      const createBakBtn = byId("btn-create-backup");
      if (createBakBtn) createBakBtn.addEventListener("click", createManualBackup);

      const bakList = byId("backups-list");
      if (bakList) {
        bakList.addEventListener("click", (e) => {
          const dlBtn = e.target.closest(".btn-download-backup");
          if (dlBtn && dlBtn.dataset.backupName) {
            downloadBackupByName(dlBtn.dataset.backupName);
            return;
          }
          const btn = e.target.closest(".btn-restore-backup");
          if (btn && btn.dataset.backupName) {
            restoreBackupByName(btn.dataset.backupName);
          }
        });
      }

      async function refreshDnsGuardCard(overrideCfg) {
        const bodyEl = byId("stats-dns-body");
        const msgEl = byId("set-dns-msg");
        try {
          const resp = await apiFetch("/api/dns-guard", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(overrideCfg || {})
          });
          const res = await resp.json().catch(() => ({}));
          if (!res.ok) {
            const errTxt = window.LanMapI18n?.translateMsg?.(res.error || "") || res.error || (window.LanMapI18n?.t?.("ui.notConfiguredLabel", "Not configured") || "Not configured");
            if (bodyEl) bodyEl.innerHTML = `<div class="hint">${esc(errTxt)}</div>`;
            if (overrideCfg && msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = `⚠ ${errTxt}`; }
            return;
          }
          const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
          const html = `<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:4px">` +
            `<div><div class="hint" style="font-size:10.5px">${esc(t("ui.dnsQueriesWord", "Queries"))}</div><div style="font-size:16px;font-weight:700">${Number(res.totalQueries || 0).toLocaleString()}</div></div>` +
            `<div><div class="hint" style="font-size:10.5px">${esc(t("ui.dnsBlockedWord", "Blocked"))}</div><div style="font-size:16px;font-weight:700;color:var(--amber)">${Number(res.blockedQueries || 0).toLocaleString()}</div></div>` +
            `<div><div class="hint" style="font-size:10.5px">${esc(t("ui.dnsBlockRateWord", "Block Rate"))}</div><div style="font-size:16px;font-weight:700;color:var(--green)">${esc(res.blockedPct ?? 0)}%</div></div>` +
            `</div>`;
          if (bodyEl) bodyEl.innerHTML = html;
          if (overrideCfg && msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = `✓ ${t("ui.connectedLabel", "Connected")}: ${res.type} (${res.blockedPct}% ${t("ui.blockedLower", "blocked")})`; }
        } catch (err) {
          const errTxt = window.LanMapI18n?.translateMsg?.(err?.message || "") || err?.message || "";
          if (overrideCfg && msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = `⚠ ${errTxt}`; }
        }
      }

      byId("btn-refresh-dns")?.addEventListener("click", () => refreshDnsGuardCard());
      byId("btn-dns-test")?.addEventListener("click", () => {
        refreshDnsGuardCard({
          type: byId("set-dns-type")?.value || "pihole",
          url: (byId("set-dns-url")?.value || "").trim(),
          token: (byId("set-dns-token")?.value || "").trim()
        });
      });
      byId("btn-dns-save")?.addEventListener("click", async () => {
        const msgEl = byId("set-dns-msg");
        try {
          const payload = {
            dnsGuard: {
              enabled: Boolean(byId("set-dns-enabled")?.checked),
              type: byId("set-dns-type")?.value || "pihole",
              url: (byId("set-dns-url")?.value || "").trim(),
              token: (byId("set-dns-token")?.value || "").trim()
            }
          };
          const resp = await apiFetch("/api/settings", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
          });
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          if (msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = window.LanMapI18n?.t?.("ui.dnsSaved", "✓ DNS Guard settings saved.") || "✓ DNS Guard settings saved."; }
          refreshDnsGuardCard();
        } catch (err) {
          if (msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = `⚠ ${window.LanMapI18n?.t?.("ui.saveFailed", "Save failed") || "Save failed"}: ${err.message}`; }
        }
      });

      // Reorganizable Stats & Audit Cards (drag-and-drop + ◀ / ▶ buttons, persisted in localStorage + /data/settings.json)
      const initMovableGrid = (gridEl, storageKey, prefKey, scrollViewId, resetBtnId) => {
        if (!gridEl || gridEl.dataset.v53MovableInit) return;
        gridEl.dataset.v53MovableInit = "1";
        const isMovableCardEl = (c) => Boolean(
          c && c.nodeType === 1 &&
          (c.classList?.contains("stats-chart-card") || c.classList?.contains("v24-card") || c.classList?.contains("settings-card"))
        );
        const ensureKey = (c) => {
          if (!c.dataset.statsId && c.id) c.dataset.statsId = c.id;
          return c.dataset.statsId || "";
        };
        const movableCards = () => [...gridEl.children].filter(c => {
          if (!isMovableCardEl(c)) return false;
          const k = ensureKey(c);
          return Boolean(k && k !== "header" && c.id !== "stats-header-card");
        });
        const defaultOrder = movableCards().map(c => ensureKey(c));
        let currentSavedOrder = null;
        try {
          const ls = JSON.parse(localStorage.getItem(storageKey) || "null");
          if (Array.isArray(ls) && ls.length) currentSavedOrder = ls;
        } catch {}

        let isReordering = false;
        const persistOrderToServer = (orderArr) => {
          try {
            const headers = { "Content-Type": "application/json" };
            const tok = localStorage.getItem("lanmap_admin_token_v1");
            if (tok) headers["X-LanMap-Token"] = tok;
            fetch("/api/settings", {
              method: "POST",
              headers,
              body: JSON.stringify({ uiPreferences: { [prefKey]: orderArr } }),
            }).catch(() => {});
          } catch {}
        };
        const saveOrder = () => {
          const order = movableCards().map(c => ensureKey(c));
          currentSavedOrder = order;
          try { localStorage.setItem(storageKey, JSON.stringify(order)); } catch {}
          persistOrderToServer(order);
        };
        let obs = null;
        const applyOrder = (orderArr) => {
          if (!Array.isArray(orderArr) || !orderArr.length) return;
          const current = movableCards();
          const byKey = new Map(current.map(c => [ensureKey(c), c]));
          const desired = [];
          for (const id of orderArr) {
            const el = byKey.get(id);
            if (el) desired.push(el);
          }
          for (const [id, el] of byKey.entries()) {
            if (!orderArr.includes(id)) desired.push(el);
          }
          if (current.length === desired.length && current.every((el, i) => el === desired[i])) return;
          const sv = byId(scrollViewId);
          const savedTop = sv ? sv.scrollTop : 0;
          isReordering = true;
          if (obs) obs.disconnect();
          try {
            for (const el of desired) {
              gridEl.appendChild(el);
            }
          } finally {
            isReordering = false;
            if (obs) {
              obs.takeRecords();
              obs.observe(gridEl, { childList: true, subtree: true });
            }
            if (sv && savedTop > 0) sv.scrollTop = savedTop;
          }
        };

        let dragSrc = null;
        const wireCard = (card) => {
          if (!isMovableCardEl(card)) return;
          if (card.dataset.statsId === "header" || card.id === "stats-header-card") return;
          const key = ensureKey(card);
          if (!key) return;

          const head = card.querySelector(".settings-card-head") || card.querySelector(".v24-head");
          if (head) {
            // Unify header into clean 2-zone layout: Left (Title + Badges) | Right (Actions + ◀ ▶)
            let leftZone = head.querySelector(":scope > .ln-head-left");
            let rightZone = head.querySelector(":scope > .ln-head-right");
            if (!leftZone || !rightZone) {
              const kids = [...head.children];
              leftZone = document.createElement("div");
              leftZone.className = "ln-head-left";
              rightZone = document.createElement("div");
              rightZone.className = "ln-head-right";
              for (const ch of kids) {
                if (ch.classList?.contains("stats-move-btns")) {
                  rightZone.appendChild(ch);
                } else if (ch.matches?.("h2, h3, .badge") || (ch.tagName === "DIV" && ch.querySelector("h2, h3"))) {
                  leftZone.appendChild(ch);
                } else {
                  rightZone.appendChild(ch);
                }
              }
              head.appendChild(leftZone);
              head.appendChild(rightZone);
            }
            const existingBox = head.querySelector(".stats-move-btns");
            // Replace if wired for a different grid (e.g., card moved from #stats-grid -> #audit-grid)
            if (existingBox && existingBox.dataset.gridKey !== prefKey) {
              existingBox.remove();
            }
            if (!head.querySelector(".stats-move-btns")) {
              const box = document.createElement("div");
              box.className = "stats-move-btns";
              box.dataset.gridKey = prefKey;
              box.style.cssText = "display:inline-flex;gap:3px;flex-shrink:0";
              const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
              const bPrev = document.createElement("button");
              bPrev.type = "button"; bPrev.className = "btn xs"; bPrev.textContent = "◀"; bPrev.title = t("ui.moveBoxEarlier", "Move box earlier");
              const bNext = document.createElement("button");
              bNext.type = "button"; bNext.className = "btn xs"; bNext.textContent = "▶"; bNext.title = t("ui.moveBoxLater", "Move box later");
              bPrev.addEventListener("click", (ev) => {
                ev.stopPropagation();
                let prev = card.previousElementSibling;
                while (prev && (!isMovableCardEl(prev) || prev.dataset.statsId === "header")) prev = prev.previousElementSibling;
                if (prev && card.parentNode === gridEl) {
                  gridEl.insertBefore(card, prev);
                  saveOrder();
                }
              });
              bNext.addEventListener("click", (ev) => {
                ev.stopPropagation();
                let nxt = card.nextElementSibling;
                while (nxt && !isMovableCardEl(nxt)) nxt = nxt.nextElementSibling;
                if (nxt && card.parentNode === gridEl) {
                  gridEl.insertBefore(nxt, card);
                  saveOrder();
                }
              });
              box.appendChild(bPrev);
              box.appendChild(bNext);
              rightZone.appendChild(box);
            } else {
              // Ensure move arrows stay at the far right of rightZone
              const box = head.querySelector(".stats-move-btns");
              if (box && box.parentNode !== rightZone) rightZone.appendChild(box);
            }
          }

          if (card.dataset.v33MoveWired === prefKey) return;
          card.dataset.v33MoveWired = prefKey;
          card.draggable = false;
          card.addEventListener("pointerdown", (e) => {
            const onHead = e.target?.closest?.(".settings-card-head, .v24-head");
            const onInteractive = e.target?.closest?.("button, input, select, textarea, a, label");
            card.draggable = Boolean(onHead && !onInteractive);
          });
          card.addEventListener("pointerup", () => { card.draggable = false; });
          card.addEventListener("dragstart", (e) => {
            if (!card.draggable || (e.target && e.target.closest && e.target.closest("button, input, select, textarea, a"))) {
              e.preventDefault();
              card.draggable = false;
              return;
            }
            dragSrc = card;
            card.classList.add("dragging");
            if (e.dataTransfer) e.dataTransfer.effectAllowed = "move";
          });
          card.addEventListener("dragover", (e) => {
            if (!dragSrc || dragSrc === card || dragSrc.parentNode !== gridEl) return;
            e.preventDefault();
            card.classList.add("drag-over");
          });
          card.addEventListener("dragleave", () => card.classList.remove("drag-over"));
          card.addEventListener("drop", (e) => {
            e.preventDefault();
            card.classList.remove("drag-over");
            if (!dragSrc || dragSrc === card || dragSrc.parentNode !== gridEl) return;
            const all = movableCards();
            if (all.indexOf(dragSrc) < all.indexOf(card)) gridEl.insertBefore(dragSrc, card.nextSibling);
            else gridEl.insertBefore(dragSrc, card);
            saveOrder();
          });
          card.addEventListener("dragend", () => {
            card.draggable = false;
            card.classList.remove("dragging");
            movableCards().forEach(c => c.classList.remove("drag-over"));
            dragSrc = null;
          });
        };

        const wireAllCards = () => {
          [...gridEl.children].forEach(wireCard);
        };
        wireAllCards();
        if (Array.isArray(currentSavedOrder) && currentSavedOrder.length) {
          applyOrder(currentSavedOrder);
        }

        // Load server-persisted card order from /data/settings.json (survives updates & browsers)
        fetch("/api/settings").then(r => r.ok ? r.json() : null).then(s => {
          const srvOrder = s?.uiPreferences?.[prefKey];
          if (Array.isArray(srvOrder) && srvOrder.length) {
            currentSavedOrder = srvOrder;
            try { localStorage.setItem(storageKey, JSON.stringify(srvOrder)); } catch {}
            wireAllCards();
            applyOrder(srvOrder);
          }
        }).catch(() => {});

        // Auto-wire & re-apply saved order whenever cards mount or re-render their headers
        let wireTimer = null;
        let reorderTimer = null;
        obs = new MutationObserver((mutations) => {
          if (isReordering) return;
          clearTimeout(wireTimer);
          wireTimer = setTimeout(wireAllCards, 60);
          const hasChildAdd = mutations.some(m => m.target === gridEl && m.addedNodes && m.addedNodes.length > 0);
          if (hasChildAdd && Array.isArray(currentSavedOrder) && currentSavedOrder.length) {
            clearTimeout(reorderTimer);
            reorderTimer = setTimeout(() => applyOrder(currentSavedOrder), 90);
          }
        });
        obs.observe(gridEl, { childList: true, subtree: true });

        if (resetBtnId) {
          byId(resetBtnId)?.addEventListener("click", () => {
            currentSavedOrder = null;
            applyOrder(defaultOrder);
            try { localStorage.removeItem(storageKey); } catch {}
            persistOrderToServer([]);
          });
        }
      };

      const statsGrid = byId("stats-grid");
      if (statsGrid) initMovableGrid(statsGrid, "lanmap_stats_order_v1", "statsOrder", "stats-view", "btn-stats-reset-order");

      const tryInitAuditGrid = () => {
        const ag = byId("audit-grid");
        if (ag) initMovableGrid(ag, "lanmap_audit_order_v1", "auditOrder", "audit-view", "btn-audit-reset-order");
      };
      tryInitAuditGrid();
      setTimeout(tryInitAuditGrid, 500);
      setTimeout(tryInitAuditGrid, 1500);
      byId("tab-audit")?.addEventListener("click", () => setTimeout(tryInitAuditGrid, 80));

      const renderHostStatsWidgets = () => {
        const nodes = app?.getData?.()?.nodes || [];
        const tnBody = byId("stats-truenas-body");
        if (tnBody) {
          const tnNodes = nodes.filter(n => n?.metrics?.osKind === "truenas" || (Array.isArray(n?.metrics?.pools) && n.metrics.pools.length));
          const fmtSz = (bytes) => {
            if (typeof bytes !== "number" || !Number.isFinite(bytes) || bytes < 0) return "";
            if (bytes >= 1e12) return `${(bytes / 1e12).toFixed(2)} TB`;
            if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} GB`;
            return `${(bytes / 1e6).toFixed(0)} MB`;
          };
          if (tnNodes.length) {
            const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
            const freeW = t("ui.freeLower", "free");
            const usedW = t("ui.usedWord", "used");
            const loadW = t("ui.loadWord", "Load");
            tnBody.innerHTML = tnNodes.map(n => {
              const m = n.metrics || {};
              const poolsHtml = (m.pools || []).map(p => {
                const rawSt = String(p.status || "").toUpperCase();
                const ok = p.healthy !== false && rawSt === "ONLINE";
                const stText = rawSt === "ONLINE" ? t("ui.poolOnline", "ONLINE") : (rawSt === "DEGRADED" ? t("ui.poolDegraded", "DEGRADED") : (p.status || "?"));
                const hasSz = typeof p.sizeBytes === "number" && p.sizeBytes > 0 && typeof p.freeBytes === "number";
                const usedPct = hasSz ? Math.round(((p.sizeBytes - p.freeBytes) / p.sizeBytes) * 100) : null;
                const szText = hasSz ? `${fmtSz(p.freeBytes)} ${freeW} / ${fmtSz(p.sizeBytes)} (${usedPct}% ${usedW})` : "";
                return `<div class="kv-row" style="font-size:11px"><span>${esc(p.name)}</span><span>${szText ? `<span class="hint" style="margin-right:6px">${esc(szText)}</span>` : ""}<span style="color:${ok ? "var(--green)" : "var(--amber)"};font-weight:600">${esc(stText)}</span></span></div>`;
              }).join("");
              return `<div style="margin-bottom:6px"><b>${esc(n.label)}</b> <span class="hint">${m.cpuLoad1 != null ? `${esc(loadW)} ${m.cpuLoad1}` : ""}${m.tempC != null ? ` · ${m.tempC}°C` : ""}</span>${poolsHtml}</div>`;
            }).join("");
          }
        }
        const winBody = byId("stats-windows-body");
        if (winBody) {
          const winNodes = nodes.filter(n => n?.metrics?.osKind === "windows" || (Array.isArray(n?.metrics?.disks) && n.metrics.disks.length));
          if (winNodes.length) {
            const freeW = window.LanMapI18n?.t?.("ui.freeLower", "free") || "free";
            winBody.innerHTML = winNodes.map(n => {
              const m = n.metrics || {};
              const dHtml = (m.disks || []).map(d => `<span class="mac-pill ok" style="font-size:10px">${esc(d.drive)} ${esc(d.usedPct)}% (${esc(d.freeGb)}G ${esc(freeW)})</span>`).join(" ");
              return `<div style="margin-bottom:6px"><div class="kv-row" style="font-size:11px"><b>${esc(n.label)}</b><span>CPU ${m.cpuLoad1 ?? "—"}% · RAM ${m.memPct ?? "—"}%</span></div><div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:3px">${dHtml}</div></div>`;
            }).join("");
          }
        }
        const sagBody = byId("stats-sagemcom-body");
        if (sagBody) {
          const modem = nodes.find(n => n?.sagemcom && typeof n.sagemcom === "object");
          if (modem) {
            const sg = modem.sagemcom;
            const upH = sg.uptimeSec ? `${Math.floor(sg.uptimeSec / 3600)}h ${Math.floor((sg.uptimeSec % 3600) / 60)}m` : "—";
            const snrCol = sg.avgDsSnrDb != null && sg.avgDsSnrDb >= 35 ? "var(--green)" : "var(--amber)";
            const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
            sagBody.innerHTML = `
              <div class="kv-row" style="font-size:11.5px"><span>${esc(t("ui.modelFw", "Model / FW"))}</span><span><b>${esc(sg.model || "FAST3896")}</b>${sg.firmwareVersion ? ` · ${esc(sg.firmwareVersion)}` : ""}</span></div>
              <div class="kv-row" style="font-size:11.5px"><span>${esc(t("ui.uptimeWord", "Uptime"))}</span><span>${esc(upH)}</span></div>
              <div class="kv-row" style="font-size:11.5px"><span>${esc(t("ui.downstreamWord", "Downstream"))} (${esc(sg.dsCount || 0)} ${esc(t("ui.chUnit", "ch"))})</span><span style="color:${snrCol};font-weight:600">${sg.avgDsPowerDbmv ?? "—"} dBmV · ${sg.avgDsSnrDb ?? "—"} dB SNR</span></div>
              <div class="kv-row" style="font-size:11.5px"><span>${esc(t("ui.upstreamWord", "Upstream"))} (${esc(sg.usCount || 0)} ${esc(t("ui.chUnit", "ch"))})</span><span>${sg.avgUsPowerDbmv ?? "—"} dBmV</span></div>
              <div class="kv-row" style="font-size:11.5px"><span>${esc(t("ui.uncorrectablesWord", "Uncorrectables"))}</span><span style="color:${(sg.uncorrectables || 0) > 0 ? "var(--amber)" : "var(--green)"}">${esc(sg.uncorrectables ?? 0)}</span></div>
            `;
          }
        }
      };
      renderHostStatsWidgets();
      byId("tab-stats")?.addEventListener("click", renderHostStatsWidgets);

      const renderUptimeHeatmap = () => {
        const upEl = byId("stats-uptime-heatmap");
        if (!upEl) return;
        const nodes = (app?.getData?.()?.nodes || []).filter(n => n.critical || ["wan", "router", "server"].includes(n.category)).slice(0, 6);
        const now = Date.now();
        const evs = Array.isArray(cachedHistory?.events) ? cachedHistory.events : [];
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        const dropsWord = t("ui.dropsUnit", "drop(s)");
        upEl.innerHTML = nodes.length ? nodes.map(n => {
          const cells = [];
          for (let d = 29; d >= 0; d--) {
            const dStart = now - (d + 1) * 86400000;
            const dEnd = now - d * 86400000;
            const dayDrops = evs.filter(e => e.nodeId === n.id && (e.kind === "offline" || e.kind === "critical_offline" || e.kind === "wan_down") && Date.parse(e.ts) >= dStart && Date.parse(e.ts) < dEnd).length;
            const cls = dayDrops >= 2 ? "down" : (dayDrops === 1 ? "warn" : "");
            const dateStr = new Date(dEnd).toLocaleDateString();
            cells.push(`<span class="uptime-heat-cell ${cls}" title="${esc(n.label)} · ${esc(dateStr)}: ${dayDrops} ${esc(dropsWord)}"></span>`);
          }
          return `<div class="uptime-heat-row"><span><b>${esc(n.label)}</b></span><div class="uptime-heat-cells">${cells.join("")}</div></div>`;
        }).join("") : `<div class="hint">${esc(t("ui.heatmapEmptyHint", "Mark servers/routers as critical to view 30-day uptime heatmap."))}</div>`;
      };
      renderUptimeHeatmap();
      byId("tab-stats")?.addEventListener("click", renderUptimeHeatmap);

      async function refreshIspSpeedCard(runNow = false) {
        const bodyEl = byId("stats-isp-body");
        const btn = byId("btn-run-isp-speed");
        if (btn && runNow) { btn.disabled = true; btn.textContent = window.LanMapI18n?.t?.("ui.testingBtn", "⏳ Testing…") || "⏳ Testing…"; }
        try {
          const resp = await apiFetch("/api/isp-speedtest", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: runNow ? "run" : "history" })
          });
          const res = await resp.json().catch(() => ({}));
          const hist = Array.isArray(res.history) ? res.history : [];
          if (bodyEl) {
            if (!hist.length) {
              bodyEl.innerHTML = res.error
                ? `<div style="color:var(--amber)">${esc(res.error)}</div>`
                : `<div class="hint">${esc(window.LanMapI18n?.t?.("ui.noIspSamples", "No ISP speedtest samples yet. Click ⚡ Run Speedtest.") || "No ISP speedtest samples yet. Click ⚡ Run Speedtest.")}</div>`;
            } else {
              const latest = hist[hist.length - 1];
              const maxM = Math.max(10, ...hist.map(h => Number(h.mbps) || 0));
              const pts = hist.map((h, i) => {
                const x = hist.length === 1 ? 110 : Math.round((i / (hist.length - 1)) * 220);
                const y = Math.round(42 - ((Number(h.mbps) || 0) / maxM) * 36);
                return `${x},${y}`;
              }).join(" ");
              const ulStr = latest.uploadMbps != null ? ` / ↑ ${esc(latest.uploadMbps)}` : "";
              const srvStr = latest.server ? ` · ${esc(latest.server)}` : "";
              bodyEl.innerHTML =
                `<div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:4px"><span style="font-size:17px;font-weight:700;color:var(--green)">↓ ${esc(latest.mbps)}${ulStr} Mbps</span><span class="hint">${esc(latest.latencyMs ?? "—")} ms${srvStr} · ${hist.length} ${esc(window.LanMapI18n?.t?.("ui.samplesUnit", "sample(s)") || "sample(s)")}</span></div>` +
                `<svg viewBox="0 0 220 46" style="width:100%;height:46px"><polyline fill="none" stroke="var(--accent)" stroke-width="2" points="${pts}"/></svg>`;
            }
          }
        } catch (err) {
          if (bodyEl && runNow) bodyEl.innerHTML = `<div style="color:var(--amber)">${esc(err.message)}</div>`;
        } finally {
          if (btn && btn.isConnected) { btn.disabled = false; btn.textContent = window.LanMapI18n?.t?.("ui.runSpeedtestBtn", "⚡ Run Speedtest") || "⚡ Run Speedtest"; }
        }
      }
      refreshIspSpeedFn = refreshIspSpeedCard;
      refreshIspSpeedCard(false);
      byId("btn-run-isp-speed")?.addEventListener("click", () => refreshIspSpeedCard(true));
      byId("btn-send-digest")?.addEventListener("click", sendDigest);

      const runCloudBackup = async (btn, msgElId, resetText) => {
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        const msgEl = byId(msgElId);
        if (btn) { btn.disabled = true; btn.textContent = t("ui.uploadingBtn", "⏳ Uploading…"); }
        try {
          const resp = await apiFetch("/api/cloud-backup", { method: "POST" });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
          if (msgEl) {
            msgEl.classList.remove("hidden", "err", "info");
            msgEl.classList.add("ok");
            msgEl.textContent = `${t("ui.gdriveUploaded", "✓ Uploaded to Google Drive")}: ${res.fileName || res.message || ""}`;
          }
        } catch (err) {
          if (msgEl) {
            msgEl.classList.remove("hidden", "ok", "info");
            msgEl.classList.add("err");
            const rawErr = String(err?.message || "");
            const errTxt = /failed to fetch/i.test(rawErr) ? t("ui.failedToFetch", rawErr) : rawErr;
            msgEl.textContent = `⚠ ${errTxt}`;
          }
        } finally {
          if (btn && btn.isConnected) { btn.disabled = false; btn.textContent = resetText(); }
        }
      };

      byId("btn-cloud-backup")?.addEventListener("click", () =>
        runCloudBackup(byId("btn-cloud-backup"), "set-backups-msg", () => window.LanMapI18n?.t?.("ui.cloudBackupBtn", "☁ Cloud Backup (Google Drive)") || "☁ Cloud Backup (Google Drive)")
      );
      byId("btn-gdrive-backup-now")?.addEventListener("click", () =>
        runCloudBackup(byId("btn-gdrive-backup-now"), "set-gdrive-msg", () => window.LanMapI18n?.t?.("ui.cloudBackupUploadBtn", "☁️ Upload Backup Now") || "☁️ Upload Backup Now")
      );

      const showGdriveMsg = (kind, txt) => {
        const el = byId("set-gdrive-msg");
        if (!el) return;
        el.classList.remove("ok", "err", "info", "hidden");
        if (!txt) { el.textContent = ""; el.classList.add("hidden"); return; }
        el.classList.add(kind || "info");
        el.textContent = window.LanMapI18n?.translateMsg?.(txt) ?? txt;
      };
      const readGdrivePayload = () => {
        const out = {
          enabled: Boolean(byId("set-gdrive-enabled")?.checked),
          clientId: (byId("set-gdrive-client-id")?.value || "").trim(),
          folderId: (byId("set-gdrive-folder-id")?.value || "").trim()
        };
        const cs = (byId("set-gdrive-client-secret")?.value || "").trim();
        const rt = (byId("set-gdrive-refresh-token")?.value || "").trim();
        const at = (byId("set-gdrive-access-token")?.value || "").trim();
        if (cs) out.clientSecret = cs;
        if (rt) out.refreshToken = rt;
        if (at) out.accessToken = at;
        return out;
      };
      byId("btn-save-gdrive")?.addEventListener("click", async () => {
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        try {
          const resp = await apiFetch("/api/settings", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ googleDrive: readGdrivePayload() })
          });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
          onSettingsLoadedAll(res);
          showGdriveMsg("ok", t("ui.gdriveSaved", "✓ Google Drive settings saved."));
        } catch (err) { showGdriveMsg("err", err.message || String(err)); }
      });
      byId("btn-clear-gdrive")?.addEventListener("click", async () => {
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        try {
          const resp = await apiFetch("/api/settings", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ googleDrive: { clearCredentials: true } })
          });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
          onSettingsLoadedAll(res);
          showGdriveMsg("ok", t("ui.gdriveCleared", "✓ Google Drive credentials cleared."));
        } catch (err) { showGdriveMsg("err", err.message || String(err)); }
      });
      byId("btn-test-gdrive")?.addEventListener("click", async () => {
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        const btn = byId("btn-test-gdrive");
        if (btn) { btn.disabled = true; btn.textContent = t("ui.testingBtn", "⏳ Testing…"); }
        showGdriveMsg("info", t("ui.testingBtn", "⏳ Testing…"));
        try {
          const resp = await apiFetch("/api/cloud-backup/test", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ googleDrive: readGdrivePayload() })
          });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
          const who = [res.user, res.email].filter(Boolean).join(" · ");
          showGdriveMsg("ok", `${t("ui.gdriveConnected", "✓ Google Drive connected")}${who ? `: ${who}` : ""}`);
        } catch (err) {
          showGdriveMsg("err", String(err?.message || err));
        } finally {
          if (btn) { btn.disabled = false; btn.textContent = t("ui.testConnBtn", "🔌 Test Connection"); }
        }
      });
      const redirectUriEl = byId("gdrive-redirect-uri-code");
      if (redirectUriEl) redirectUriEl.textContent = `${location.origin}/api/cloud-backup/oauth-callback`;
      byId("btn-copy-gdrive-redirect")?.addEventListener("click", async () => {
        const uri = `${location.origin}/api/cloud-backup/oauth-callback`;
        try { await navigator.clipboard.writeText(uri); } catch {}
        showGdriveMsg("info", `${window.LanMapI18n?.t?.("ui.copiedLabel", "Copied") || "Copied"}: ${uri}`);
      });
      byId("btn-gdrive-guide")?.addEventListener("click", () => {
        byId("gdrive-guide-box")?.classList.toggle("hidden");
      });
      byId("btn-gdrive-signin")?.addEventListener("click", async () => {
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        const payload = readGdrivePayload();
        if (!payload.clientId) {
          showGdriveMsg("err", t("ui.gdriveClientIdRequired", "Enter and save your OAuth2 Client ID & Client Secret first (see Setup Guide)."));
          byId("gdrive-guide-box")?.classList.remove("hidden");
          return;
        }
        try {
          if (payload.clientSecret || payload.clientId) {
            await apiFetch("/api/settings", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ googleDrive: payload })
            });
          }
          const resp = await apiFetch(`/api/cloud-backup/oauth-url?origin=${encodeURIComponent(location.origin)}&clientId=${encodeURIComponent(payload.clientId)}`);
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || !res.ok || !/^https:\/\//i.test(String(res.url || ""))) throw window.LanMapCore.errorFrom(res, resp.status);
          window.open(res.url, "lanmap_gdrive_oauth", "width=540,height=680");
        } catch (err) {
          showGdriveMsg("err", err.message || String(err));
        }
      });
      window.addEventListener("message", async (ev) => {
        if (ev.origin !== window.location.origin) return;
        if (ev?.data?.type === "lanmap-gdrive-oauth-fail") showGdriveMsg("err", window.LanMapCore.errorFrom(ev.data, "").message);
        if (ev?.data?.type === "lanmap-gdrive-oauth-ok") {
          try {
            const resp = await apiFetch("/api/settings");
            const res = await resp.json().catch(() => ({}));
            if (res && res.ok) onSettingsLoadedAll(res);
          } catch {}
          showGdriveMsg("ok", window.LanMapI18n?.t?.("ui.gdriveConnected", "✓ Google Drive connected") || "✓ Google Drive connected");
        }
      });
    }

    const readSagemcomPayload = () => {
      const host = (byId("set-sag-host")?.value || "").trim();
      const port = Number(byId("set-sag-port")?.value || 80) || 80;
      const https = Boolean(byId("set-sag-https")?.checked);
      const user = (byId("set-sag-user")?.value || "admin").trim();
      const password = byId("set-sag-pass")?.value || "";
      const encryption = (byId("set-sag-enc")?.value || "auto").trim();
      const enabled = Boolean(byId("set-sag-enabled")?.checked);
      const autoSyncOnScan = Boolean(byId("set-sag-autoscan")?.checked);
      const out = { enabled, host, port, https, user, encryption, autoSyncOnScan };
      if (password) out.password = password;
      return out;
    };
    const showSagMsg = (kind, txt) => {
      const el = byId("set-sag-msg");
      if (!el) return;
      el.classList.remove("ok", "err", "info", "hidden");
      if (!txt) { el.textContent = ""; el.classList.add("hidden"); return; }
      el.classList.add(kind || "info");
      el.textContent = window.LanMapI18n?.translateMsg?.(txt) ?? txt;
    };
    byId("btn-sag-save")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      try {
        const resp = await apiFetch("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ sagemcom: readSagemcomPayload() })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        onSettingsLoadedAll(res);
        showSagMsg("ok", t("ui.sagSaved", "Sagemcom F-3896 settings saved."));
      } catch (err) { showSagMsg("err", err.message || String(err)); }
    });
    byId("btn-sag-clear-pw")?.addEventListener("click", async () => {
      try {
        const resp = await apiFetch("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ sagemcom: { clearPassword: true } })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        onSettingsLoadedAll(res);
        showSagMsg("ok", "Sagemcom password cleared.");
      } catch (err) { showSagMsg("err", err.message || String(err)); }
    });
    byId("btn-sag-test")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      showSagMsg("info", t("ui.sagTesting", "Testing Sagemcom /ws connection…"));
      try {
        const resp = await apiFetch("/api/sagemcom/test", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ sagemcom: readSagemcomPayload() })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        showSagMsg("ok", `${t("ui.sagConnected", "Connected to")} ${res.model || "Sagemcom"} (${res.dsCount || 0} DS / ${res.usCount || 0} US · DS ${res.avgDsPowerDbmv ?? "—"} dBmV / ${res.avgDsSnrDb ?? "—"} dB SNR · US ${res.avgUsPowerDbmv ?? "—"} dBmV).`);
      } catch (err) { showSagMsg("err", err.message || String(err)); }
    });
    const runSagSync = async (fromToolbar = false, importUnmatched = false) => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      if (!fromToolbar) showSagMsg("info", t("ui.syncingSagMsg", "Syncing Sagemcom DOCSIS telemetry…"));
      else app?.flashBanner?.(t("ui.syncingSagBanner", "📶 Syncing Sagemcom Integration…"), 3500);
      try {
        const resp = await apiFetch("/api/sagemcom/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ importUnmatched: !!importUnmatched }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
        const sn = res.snapshot || {};
        const impTxt = res.imported ? ` · imported ${res.imported}` : "";
        const msg = `${t("ui.sagSynced", "Sagemcom synced")}${impTxt}: ${sn.dsCount || 0} DS / ${sn.usCount || 0} US · DS ${sn.avgDsPowerDbmv ?? "—"} dBmV / ${sn.avgDsSnrDb ?? "—"} dB SNR · US ${sn.avgUsPowerDbmv ?? "—"} dBmV.`;
        if (fromToolbar) app?.flashBanner?.(`📶 ${msg}`, 5000);
        else {
          showSagMsg("ok", msg);
          appendUnmatchedImportPrompt("set-sag-msg", res, () => runSagSync(false, true));
        }
      } catch (err) {
        if (fromToolbar) app?.flashBanner?.(`⚠ Sagemcom: ${window.LanMapI18n?.translateMsg?.(err.message) || err.message}`, 5000);
        else showSagMsg("err", err.message || String(err));
      }
    };
    byId("btn-sag-sync")?.addEventListener("click", () => runSagSync(false));
    byId("btn-sagemcom-toolbar-sync")?.addEventListener("click", () => runSagSync(true));
    byId("btn-stats-sagemcom-sync")?.addEventListener("click", async () => {
      await runSagSync(true);
      byId("tab-stats")?.classList.contains("active") && byId("tab-stats").click();
    });

    // ==================== SNMP Health & Custom Queries ====================
    const showSnmpMsg = (kind, txt) => {
      const el = byId("set-snmp-msg");
      if (!el) return;
      el.classList.remove("ok", "err", "info", "hidden");
      if (!txt) { el.textContent = ""; el.classList.add("hidden"); return; }
      el.classList.add(kind || "info");
      el.textContent = window.LanMapI18n?.translateMsg?.(txt) ?? txt;
    };
    const populateSnmpNodeSelect = () => {
      const sel = byId("set-snmp-q-node");
      if (!sel) return;
      const curVal = sel.value;
      const nodes = (app?.getData?.()?.nodes || []).slice().sort((a, b) => (a.label || "").localeCompare(b.label || ""));
      sel.innerHTML = `<option value="">${esc(window.LanMapI18n?.t?.("ui.selectDeviceOpt", "Select device…") || "Select device…")}</option>` + nodes.map(n =>
        `<option value="${esc(n.id)}">${esc(n.label)}${n.ips?.[0] ? ` (${esc(n.ips[0])})` : ""}</option>`
      ).join("");
      if (curVal) sel.value = curVal;
    };
    const renderSnmpQueriesList = () => {
      populateSnmpNodeSelect();
      const box = byId("set-snmp-queries-list");
      if (!box) return;
      if (!snmpQueriesState.length) {
        box.innerHTML = `<div class="hint">${esc(window.LanMapI18n?.t?.("ui.noSnmpQueries", "No custom SNMP queries configured yet. Add one above (e.g., MikroTik CPU temp or switch OID).") || "No custom SNMP queries configured yet. Add one above (e.g., MikroTik CPU temp or switch OID).")}</div>`;
        return;
      }
      const nodesById = new Map((app?.getData?.()?.nodes || []).map(n => [n.id, n]));
      box.innerHTML = snmpQueriesState.map((q, idx) => {
        const nd = nodesById.get(q.nodeId);
        const hostLbl = q.host || nd?.ips?.[0] || "—";
        return `<div class="backup-row">
          <div style="min-width:0;flex:1">
            <div style="font-size:12.5px;font-weight:600">${esc(q.label || q.oid)}${q.unit ? ` <span class="badge">${esc(q.unit)}</span>` : ""}</div>
            <div class="hint" style="font-size:11px">${esc(nd?.label || q.nodeId || (window.LanMapI18n?.t?.("ui.unboundWord", "Unbound") || "Unbound"))} (${esc(hostLbl)}) · <code>${esc(q.oid)}</code></div>
          </div>
          <div style="display:flex;gap:6px;flex-shrink:0">
            <button type="button" class="btn xs btn-snmp-q-test" data-idx="${idx}">${window.LanMapI18n?.t?.("ui.rowSnmpTestBtn") || "▶ Test"}</button>
            <button type="button" class="btn xs danger btn-snmp-q-del" data-idx="${idx}">🗑</button>
          </div>
        </div>`;
      }).join("");
    };
    renderSnmpQueriesFn = renderSnmpQueriesList;
    const readSnmpPayload = () => ({
      enabled: Boolean(byId("set-snmp-enabled")?.checked),
      community: (byId("set-snmp-community")?.value || "").trim(),
      version: byId("set-snmp-version")?.value || "v2c",
      port: Number(byId("set-snmp-port")?.value || 161) || 161,
      timeoutSec: Number(byId("set-snmp-timeout")?.value || 2.5) || 2.5,
      autoSyncOnScan: Boolean(byId("set-snmp-autoscan")?.checked),
      queries: snmpQueriesState,
    });
    byId("btn-snmp-q-add")?.addEventListener("click", () => {
      const nodeId = byId("set-snmp-q-node")?.value || "";
      const oid = (byId("set-snmp-q-oid")?.value || "").trim();
      const label = (byId("set-snmp-q-label")?.value || "").trim() || oid;
      const host = (byId("set-snmp-q-host")?.value || "").trim();
      const community = (byId("set-snmp-q-comm")?.value || "").trim();
      const unit = (byId("set-snmp-q-unit")?.value || "").trim();
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      if (!nodeId && !host) { showSnmpMsg("err", t("ui.snmpSelectOrHost", "Select a device or enter a host/IP.")); return; }
      if (!oid) { showSnmpMsg("err", t("ui.snmpOidRequired", "OID is required.")); return; }
      snmpQueriesState.push({ id: `q-${Date.now()}`, nodeId, host, label, oid, community, unit });
      if (byId("set-snmp-q-oid")) byId("set-snmp-q-oid").value = "";
      if (byId("set-snmp-q-label")) byId("set-snmp-q-label").value = "";
      if (byId("set-snmp-q-comm")) byId("set-snmp-q-comm").value = "";
      renderSnmpQueriesList();
      showSnmpMsg("info", "Added query. Click 💾 Save SNMP Settings to persist.");
    });
    byId("set-snmp-queries-list")?.addEventListener("click", async (e) => {
      const del = e.target.closest(".btn-snmp-q-del");
      if (del) {
        snmpQueriesState.splice(Number(del.dataset.idx), 1);
        renderSnmpQueriesList();
        return;
      }
      const tst = e.target.closest(".btn-snmp-q-test");
      if (tst) {
        const q = snmpQueriesState[Number(tst.dataset.idx)];
        if (!q) return;
        const nd = (app?.getData?.()?.nodes || []).find(n => n.id === q.nodeId);
        const host = q.host || nd?.ips?.[0] || "";
        showSnmpMsg("info", `Testing ${q.oid} on ${host}…`);
        try {
          const resp = await apiFetch("/api/snmp/test", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              host,
              community: q.community || (byId("set-snmp-community")?.value || "").trim(),
              version: byId("set-snmp-version")?.value || "v2c",
              port: Number(byId("set-snmp-port")?.value || 161) || 161,
              oid: q.oid,
              label: q.label,
              unit: q.unit,
            })
          });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
          const c = (res.custom || [])[0];
          const valStr = c?.error ? `Error: ${c.error}` : `${c?.value ?? "—"}${q.unit ? ` ${q.unit}` : ""}`;
          showSnmpMsg(c?.error ? "err" : "ok", `${res.sysName || host}: ${q.label} = ${valStr} (${res.ifUp}/${res.ifTotal} ifaces up)`);
        } catch (err) {
          showSnmpMsg("err", err.message || String(err));
        }
      }
    });
    byId("btn-snmp-save")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      try {
        const resp = await apiFetch("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ snmp: readSnmpPayload() })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        onSettingsLoadedAll(res);
        showSnmpMsg("ok", t("ui.snmpSaved", "SNMP settings & custom queries saved."));
      } catch (err) {
        showSnmpMsg("err", err.message || String(err));
      }
    });
    byId("btn-snmp-sync")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      showSnmpMsg("info", t("ui.snmpPolling", "Polling SNMP devices…"));
      try {
        const resp = await apiFetch("/api/snmp/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
        const base = t("ui.snmpPolled", "Polled {n} device(s) in {ms}ms")
          .replace("{n}", String(res.polled || 0))
          .replace("{ms}", String(res.durationMs || 0));
        const errSuf = res.errors?.length ? ` · ${res.errors.length} ${t("ui.snmpErrorsSuffix", "error(s)")}` : "";
        showSnmpMsg(res.errors?.length && !res.polled ? "err" : "ok", `${base}${errSuf}.`);
      } catch (err) {
        showSnmpMsg("err", err.message || String(err));
      }
    });

    // ==================== HP iLO RESTful API (Redfish) ====================
    const showIloMsg = (kind, txt) => {
      const el = byId("set-ilo-msg");
      if (!el) return;
      el.classList.remove("ok", "err", "info", "hidden");
      if (!txt) { el.textContent = ""; el.classList.add("hidden"); return; }
      el.classList.add(kind || "info");
      el.textContent = window.LanMapI18n?.translateMsg?.(txt) ?? txt;
    };
    const readIloPayload = () => {
      const out = {
        enabled: Boolean(byId("set-ilo-enabled")?.checked),
        host: (byId("set-ilo-host")?.value || "").trim(),
        port: Number(byId("set-ilo-port")?.value || 443) || 443,
        user: (byId("set-ilo-user")?.value || "Administrator").trim() || "Administrator",
        verifySsl: Boolean(byId("set-ilo-verify-ssl")?.checked),
        autoSyncOnScan: Boolean(byId("set-ilo-autoscan")?.checked),
      };
      const pw = byId("set-ilo-pass")?.value || "";
      if (pw) out.password = pw;
      return out;
    };
    byId("btn-ilo-save")?.addEventListener("click", async () => {
      try {
        const resp = await apiFetch("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ilo: readIloPayload() })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        if (byId("set-ilo-pass")) byId("set-ilo-pass").value = "";
        onSettingsLoadedAll(res);
        showIloMsg("ok", window.LanMapI18n?.t?.("ui.iloSaved", "HP iLO settings saved.") || "HP iLO settings saved.");
      } catch (err) {
        showIloMsg("err", err.message || String(err));
      }
    });
    byId("btn-ilo-clear-pw")?.addEventListener("click", async () => {
      try {
        const resp = await apiFetch("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ilo: { clearPassword: true } })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        onSettingsLoadedAll(res);
        showIloMsg("ok", "HP iLO password cleared.");
      } catch (err) {
        showIloMsg("err", err.message || String(err));
      }
    });
    byId("btn-ilo-test")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      showIloMsg("info", t("ui.testingBtn", "⏳ Testing…"));
      try {
        const resp = await apiFetch("/api/ilo/test", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ilo: readIloPayload() })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        showIloMsg("ok", `${t("ui.connectedLabel", "Connected")}: ${res.model || "HPE ProLiant"} (${res.iloVersion || "iLO"} · ${res.powerState || "—"} · Health: ${res.health || "OK"} · ${res.powerWatts ?? "—"} W)`);
      } catch (err) {
        showIloMsg("err", err.message || String(err));
      }
    });
    const runIloSync = async (importUnmatched = false) => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      showIloMsg("info", t("ui.syncingBtn", "⏳ Syncing..."));
      try {
        const resp = await apiFetch("/api/ilo/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ importUnmatched: !!importUnmatched }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
        const sn = res.snapshot || {};
        const impTxt = res.imported ? ` · imported ${res.imported}` : "";
        showIloMsg("ok", `${t("ui.swosSyncedWord", "Synced")} ${sn.model || "HPE ProLiant"}${impTxt} (${sn.health || "OK"} · ${sn.inletTempC ?? "—"}°C inlet · ${sn.powerWatts ?? "—"} W).`);
        appendUnmatchedImportPrompt("set-ilo-msg", res, () => runIloSync(true));
      } catch (err) {
        showIloMsg("err", err.message || String(err));
      }
    };
    byId("btn-ilo-sync")?.addEventListener("click", () => runIloSync(false));

    // ==================== MikroTik SwOS ====================
    const showSwosMsg = (kind, txt) => {
      const el = byId("set-swos-msg");
      if (!el) return;
      el.classList.remove("ok", "err", "info", "hidden");
      if (!txt) { el.textContent = ""; el.classList.add("hidden"); return; }
      el.classList.add(kind || "info");
      el.textContent = window.LanMapI18n?.translateMsg?.(txt) ?? txt;
    };
    const renderSwosList = () => {
      const box = byId("set-swos-list");
      if (!box) return;
      if (!swosSwitchesState.length) {
        box.innerHTML = `<div class="hint">${window.LanMapI18n?.t?.("ui.noSwosSwitchesYet", "No SwOS switches added yet. Enter a switch IP & password above and click <b>+ Add Switch</b>.") || "No SwOS switches added yet. Enter a switch IP & password above and click <b>+ Add Switch</b>."}</div>`;
        return;
      }
      box.innerHTML = swosSwitchesState.map((s, idx) => `
        <div class="backup-row">
          <div style="min-width:0;flex:1">
            <div style="font-size:12.5px;font-weight:600">${esc(s.name || s.host)} <span class="badge">${esc(s.host)}:${esc(s.port || 80)}</span></div>
            <div class="hint" style="font-size:11px">${esc(window.LanMapI18n?.t?.("ui.userWord", "User:") || "User:")} ${esc(s.user || "admin")} · ${(s.password || s.hasPassword) ? esc(window.LanMapI18n?.t?.("ui.passwordSaved", "Password saved") || "Password saved") : esc(window.LanMapI18n?.t?.("ui.noPassword", "No password") || "No password")}</div>
          </div>
          <div style="display:flex;gap:6px;flex-shrink:0">
            <button type="button" class="btn xs btn-swos-row-test" data-idx="${idx}">${window.LanMapI18n?.t?.("ui.rowTestBtn") || "🔌 Test"}</button>
            <button type="button" class="btn xs primary btn-swos-row-sync" data-idx="${idx}">${window.LanMapI18n?.t?.("ui.rowSyncBtn") || "⚡ Sync"}</button>
            <button type="button" class="btn xs danger btn-swos-row-del" data-idx="${idx}">🗑</button>
          </div>
        </div>
      `).join("");
    };
    renderSwosSwitchesFn = renderSwosList;
    const readSwosFormEntry = () => ({
      id: `swos-${Date.now()}`,
      name: (byId("set-swos-name")?.value || "").trim(),
      host: (byId("set-swos-host")?.value || "").trim(),
      port: Number(byId("set-swos-port")?.value || 80) || 80,
      user: (byId("set-swos-user")?.value || "admin").trim() || "admin",
      password: byId("set-swos-pass")?.value || "",
    });
    byId("btn-swos-add")?.addEventListener("click", () => {
      const entry = readSwosFormEntry();
      if (!entry.host) { showSwosMsg("err", "Switch Host / IP is required."); return; }
      swosSwitchesState.push(entry);
      if (byId("set-swos-name")) byId("set-swos-name").value = "";
      if (byId("set-swos-host")) byId("set-swos-host").value = "";
      if (byId("set-swos-pass")) byId("set-swos-pass").value = "";
      renderSwosList();
      showSwosMsg("info", `Added ${entry.name || entry.host}. Click 💾 Save SwOS Settings to persist.`);
    });
    byId("set-swos-list")?.addEventListener("click", async (e) => {
      const del = e.target.closest(".btn-swos-row-del");
      if (del) {
        swosSwitchesState.splice(Number(del.dataset.idx), 1);
        renderSwosList();
        return;
      }
      const tst = e.target.closest(".btn-swos-row-test");
      if (tst) {
        const sw = swosSwitchesState[Number(tst.dataset.idx)];
        if (!sw) return;
        showSwosMsg("info", `Testing ${sw.host}…`);
        try {
          const resp = await apiFetch("/api/swos/test", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ switchId: sw.id, host: sw.host, port: sw.port, user: sw.user, password: sw.password || undefined })
          });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
          showSwosMsg("ok", `Connected to ${res.board || sw.host} v${res.version || "?"} (${res.upCount || 0}/${res.portCount || 0} ports up${res.tempC != null ? ` · ${res.tempC}°C` : ""}).`);
        } catch (err) {
          showSwosMsg("err", err.message || String(err));
        }
        return;
      }
      const syn = e.target.closest(".btn-swos-row-sync");
      if (syn) {
        const sw = swosSwitchesState[Number(syn.dataset.idx)];
        if (!sw) return;
        showSwosMsg("info", `Syncing ${sw.host}…`);
        try {
          const resp = await apiFetch("/api/swos/sync", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ switchId: sw.id })
          });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
          if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
          const sn = res.snapshot || {};
          showSwosMsg("ok", `Synced ${sn.board || sw.host} v${sn.version || "?"} (${sn.upCount || 0}/${sn.portCount || 0} ports up).`);
        } catch (err) {
          showSwosMsg("err", err.message || String(err));
        }
      }
    });
    const ensurePendingSwosEntryAdded = () => {
      const entry = readSwosFormEntry();
      if (!entry.host) return false;
      const dup = swosSwitchesState.some(s => s.host === entry.host && Number(s.port || 80) === Number(entry.port || 80));
      if (!dup) {
        swosSwitchesState.push(entry);
      }
      if (byId("set-swos-name")) byId("set-swos-name").value = "";
      if (byId("set-swos-host")) byId("set-swos-host").value = "";
      if (byId("set-swos-pass")) byId("set-swos-pass").value = "";
      renderSwosList();
      return true;
    };
    const saveSwosSettings = async (quiet = false) => {
      ensurePendingSwosEntryAdded();
      const resp = await apiFetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          swos: {
            enabled: Boolean(byId("set-swos-enabled")?.checked),
            autoSyncOnScan: Boolean(byId("set-swos-autoscan")?.checked),
            switches: swosSwitchesState.map(s => ({
              id: s.id,
              name: s.name || "",
              host: s.host,
              port: s.port || 80,
              user: s.user || "admin",
              ...(s.password ? { password: s.password } : {}),
            })),
          }
        })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
      onSettingsLoadedAll(res);
      if (!quiet) showSwosMsg("ok", "MikroTik SwOS settings & switch list saved.");
      return res;
    };
    byId("btn-swos-save")?.addEventListener("click", async () => {
      try {
        await saveSwosSettings(false);
      } catch (err) {
        showSwosMsg("err", err.message || String(err));
      }
    });
    byId("btn-swos-test")?.addEventListener("click", async () => {
      const entry = readSwosFormEntry();
      showSwosMsg("info", `Testing ${entry.host || "SwOS"} (/sys.b & /link.b)…`);
      try {
        const resp = await apiFetch("/api/swos/test", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ swos: entry })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        showSwosMsg("ok", `Connected to ${res.board || "MikroTik SwOS"} v${res.version || "?"} (${res.upCount || 0}/${res.portCount || 0} ports up${res.tempC != null ? ` · ${res.tempC}°C` : ""}).`);
      } catch (err) {
        showSwosMsg("err", err.message || String(err));
      }
    });
    function appendUnmatchedImportPrompt(msgElId, res, onImport) {
      const unmatched = Number(res?.unmatched || 0);
      if (unmatched <= 0) return;
      const el = byId(msgElId);
      if (!el) return;
      const t = (k, d) => window.LanMapI18n?.t?.(k, d) || d;
      const wrap = document.createElement("div");
      wrap.style.cssText = "margin-top:8px;display:flex;flex-wrap:wrap;align-items:center;gap:8px";
      const sp = document.createElement("span");
      sp.textContent = t("ui.genericImportPrompt", "{n} device(s) are not on your map yet. Import them now?").replace("{n}", unmatched);
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn xs primary";
      btn.textContent = t("ui.nebulaImportBtn", "Import {n} device(s)").replace("{n}", unmatched);
      btn.addEventListener("click", () => onImport());
      wrap.appendChild(sp);
      wrap.appendChild(btn);
      el.appendChild(wrap);
      const sample = Array.isArray(res?.unmatchedSample) ? res.unmatchedSample : [];
      if (sample.length) {
        const ul = document.createElement("div");
        ul.className = "hint";
        ul.style.cssText = "margin-top:6px;font-size:11px;line-height:1.5;white-space:pre-line";
        ul.textContent = sample.map((s) => `• ${s.name || s.model || "?"}${s.model && s.name ? ` (${s.model})` : ""}${s.mac ? ` · ${s.mac}` : ""}${s.ip ? ` · ${s.ip}` : ""}`).join("\n");
        el.appendChild(ul);
      }
    };
    const runSwosSync = async (importUnmatched = false) => {
      showSwosMsg("info", importUnmatched ? "Importing MikroTik SwOS switches…" : "Syncing all MikroTik SwOS switches…");
      try {
        if (!importUnmatched && (byId("set-swos-host")?.value || "").trim()) {
          await saveSwosSettings(true);
        }
        const resp = await apiFetch("/api/swos/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ importUnmatched: !!importUnmatched }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
        const impTxt = res.imported ? ` · imported ${res.imported}` : "";
        showSwosMsg(res.errors?.length && !res.synced ? "err" : "ok", `Synced ${res.synced || 0} SwOS switch(es)${impTxt} in ${res.durationMs || 0}ms${res.errors?.length ? ` · ${res.errors.length} error(s)` : ""}.`);
        appendUnmatchedImportPrompt("set-swos-msg", res, () => runSwosSync(true));
      } catch (err) {
        showSwosMsg("err", err.message || String(err));
      }
    };
    byId("btn-swos-sync")?.addEventListener("click", () => runSwosSync(false));

    // " · 2 error(s): First: timed out; …" when some of the devices did not answer
    const syncErrSuffix = (res) => (res.errors?.length
      ? ` · ${res.errors.length} ${window.LanMapI18n?.t?.("ui.snmpErrorsSuffix", "error(s)") || "error(s)"}: ${res.errors.slice(0, 3).join("; ")}` : "");

    // ==================== MikroTik RouterOS ====================
    const showRosMsg = (kind, txt) => {
      const el = byId("set-ros-msg");
      if (!el) return;
      el.classList.remove("ok", "err", "info", "hidden");
      if (!txt) { el.textContent = ""; el.classList.add("hidden"); return; }
      el.classList.add(kind || "info");
      el.textContent = window.LanMapI18n?.translateMsg?.(txt) ?? txt;
    };
    const renderRosList = () => {
      const box = byId("set-ros-list");
      if (!box) return;
      if (!rosDevicesState.length) {
        box.innerHTML = `<div class="hint">${esc(window.LanMapI18n?.t?.("ui.noRouterOs", "No RouterOS devices added yet.") || "No RouterOS devices added yet.")}</div>`;
        return;
      }
      box.innerHTML = rosDevicesState.map((d, idx) => `
        <div class="backup-row">
          <div style="min-width:0;flex:1">
            <div style="font-size:12.5px;font-weight:600">${esc(d.name || d.host)} <span class="badge">${esc(d.mode?.toUpperCase() || "REST")} · ${esc(d.host)}:${esc(d.port || 443)}</span></div>
            <div class="hint" style="font-size:11px">${esc(window.LanMapI18n?.t?.("ui.userWord", "User:") || "User:")} ${esc(d.user || "admin")} · ${(d.password || d.hasPassword) ? esc(window.LanMapI18n?.t?.("ui.passwordSaved", "Password saved") || "Password saved") : esc(window.LanMapI18n?.t?.("ui.noPassword", "No password") || "No password")}</div>
          </div>
          <div style="display:flex;gap:6px;flex-shrink:0">
            <button type="button" class="btn xs btn-ros-row-test" data-idx="${idx}">${window.LanMapI18n?.t?.("ui.rowTestBtn") || "🔌 Test"}</button>
            <button type="button" class="btn xs primary btn-ros-row-sync" data-idx="${idx}">${window.LanMapI18n?.t?.("ui.rowRosSyncBtn") || "🛰 Sync"}</button>
            <button type="button" class="btn xs danger btn-ros-row-del" data-idx="${idx}">🗑</button>
          </div>
        </div>`).join("");
    };
    renderRosDevicesFn = renderRosList;
    const readRosEntry = () => ({
      id: `ros-${Date.now()}`,
      name: (byId("set-ros-name")?.value || "").trim(),
      host: (byId("set-ros-host")?.value || "").trim(),
      mode: byId("set-ros-mode")?.value || "rest",
      port: Number(byId("set-ros-port")?.value || 443) || 443,
      https: Boolean(byId("set-ros-https")?.checked),
      user: (byId("set-ros-user")?.value || "admin").trim() || "admin",
      password: byId("set-ros-pass")?.value || "",
    });
    const saveRosSettings = async (quiet = false) => {
      const pending = readRosEntry();
      if (pending.host && !rosDevicesState.some(d => d.host === pending.host && Number(d.port) === Number(pending.port))) {
        rosDevicesState.push(pending);
        if (byId("set-ros-name")) byId("set-ros-name").value = "";
        if (byId("set-ros-host")) byId("set-ros-host").value = "";
        if (byId("set-ros-pass")) byId("set-ros-pass").value = "";
        renderRosList();
      }
      const resp = await apiFetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          routeros: {
            enabled: Boolean(byId("set-ros-enabled")?.checked),
            autoSyncOnScan: Boolean(byId("set-ros-autoscan")?.checked),
            devices: rosDevicesState.map(d => ({ ...d, ...(d.password ? { password: d.password } : {}) })),
          }
        })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
      onSettingsLoadedAll(res);
      if (!quiet) showRosMsg("ok", window.LanMapI18n?.t?.("ui.rosSaved", "MikroTik RouterOS settings saved.") || "MikroTik RouterOS settings saved.");
    };
    byId("btn-ros-add")?.addEventListener("click", () => {
      const e = readRosEntry();
      if (!e.host) { showRosMsg("err", window.LanMapI18n?.t?.("ui.rosHostRequired", "Host / IP is required.") || "Host / IP is required."); return; }
      rosDevicesState.push(e);
      if (byId("set-ros-name")) byId("set-ros-name").value = "";
      if (byId("set-ros-host")) byId("set-ros-host").value = "";
      if (byId("set-ros-pass")) byId("set-ros-pass").value = "";
      renderRosList();
      showRosMsg("info", `Added ${e.name || e.host}. Click 💾 Save RouterOS Settings to persist.`);
    });
    byId("set-ros-list")?.addEventListener("click", async (e) => {
      const del = e.target.closest(".btn-ros-row-del");
      if (del) { rosDevicesState.splice(Number(del.dataset.idx), 1); renderRosList(); return; }
      const tst = e.target.closest(".btn-ros-row-test");
      if (tst) {
        const d = rosDevicesState[Number(tst.dataset.idx)];
        if (!d) return;
        showRosMsg("info", `Testing ${d.host}…`);
        try {
          const resp = await apiFetch("/api/routeros/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ deviceId: d.id, ...d }) });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
          showRosMsg("ok", `Connected to ${res.identity} (${res.board} · v${res.version} · ${res.upCount}/${res.portCount} ifaces up)`);
        } catch (err) { showRosMsg("err", err.message || String(err)); }
        return;
      }
      const syn = e.target.closest(".btn-ros-row-sync");
      if (syn) {
        const d = rosDevicesState[Number(syn.dataset.idx)];
        if (!d) return;
        showRosMsg("info", `Syncing ${d.host}…`);
        try {
          const resp = await apiFetch("/api/routeros/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ deviceId: d.id }) });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
          if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
          showRosMsg("ok", `Synced ${res.snapshot?.identity || d.host}.`);
        } catch (err) { showRosMsg("err", err.message || String(err)); }
      }
    });
    byId("btn-ros-save")?.addEventListener("click", async () => {
      try { await saveRosSettings(false); } catch (err) { showRosMsg("err", err.message || String(err)); }
    });
    byId("btn-ros-test")?.addEventListener("click", async () => {
      const e = readRosEntry();
      showRosMsg("info", `Testing ${e.host || "RouterOS"}…`);
      try {
        const resp = await apiFetch("/api/routeros/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ routeros: e }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        showRosMsg("ok", `Connected to ${res.identity} (${res.board} · v${res.version} · ${res.upCount}/${res.portCount} ifaces up)`);
      } catch (err) { showRosMsg("err", err.message || String(err)); }
    });
    const runRosSync = async (importUnmatched = false) => {
      showRosMsg("info", importUnmatched ? "Importing RouterOS devices…" : "Syncing all RouterOS devices…");
      try {
        if (!importUnmatched && (byId("set-ros-host")?.value || "").trim()) await saveRosSettings(true);
        const resp = await apiFetch("/api/routeros/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ importUnmatched: !!importUnmatched }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
        const impTxt = res.imported ? ` · imported ${res.imported}` : "";
        showRosMsg("ok", `Synced ${res.synced || 0} RouterOS device(s)${impTxt}${syncErrSuffix(res)}.`);
        appendUnmatchedImportPrompt("set-ros-msg", res, () => runRosSync(true));
      } catch (err) { showRosMsg("err", err.message || String(err)); }
    };
    byId("btn-ros-sync")?.addEventListener("click", () => runRosSync(false));

    // ==================== Zyxel Nebula ====================
    const showNebulaMsg = (kind, txt) => {
      const el = byId("set-nebula-msg");
      if (!el) return;
      el.classList.remove("ok", "err", "info", "hidden");
      if (!txt) { el.textContent = ""; el.classList.add("hidden"); return; }
      el.classList.add(kind || "info");
      el.textContent = window.LanMapI18n?.translateMsg?.(txt) ?? txt;
    };
    const readNebulaPayload = () => {
      const out = {
        enabled: Boolean(byId("set-nebula-enabled")?.checked),
        orgId: (byId("set-nebula-org")?.value || "").trim(),
        siteId: (byId("set-nebula-site")?.value || "").trim(),
        autoSyncOnScan: Boolean(byId("set-nebula-autoscan")?.checked),
      };
      const k = (byId("set-nebula-key")?.value || "").trim();
      if (k) out.apiKey = k;
      return out;
    };
    byId("btn-nebula-save")?.addEventListener("click", async () => {
      try {
        const resp = await apiFetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ nebula: readNebulaPayload() }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        if (byId("set-nebula-key")) byId("set-nebula-key").value = "";
        onSettingsLoadedAll(res);
        showNebulaMsg("ok", window.LanMapI18n?.t?.("ui.nebulaSaved", "Zyxel Nebula settings saved.") || "Zyxel Nebula settings saved.");
      } catch (err) { showNebulaMsg("err", err.message || String(err)); }
    });
    byId("btn-nebula-clear-key")?.addEventListener("click", async () => {
      try {
        const resp = await apiFetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ nebula: { clearApiKey: true } }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        onSettingsLoadedAll(res);
        showNebulaMsg("ok", "Nebula API key cleared.");
      } catch (err) { showNebulaMsg("err", err.message || String(err)); }
    });
    byId("btn-nebula-test")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      showNebulaMsg("info", t("ui.testingBtn", "⏳ Testing…"));
      try {
        const resp = await apiFetch("/api/nebula/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ nebula: readNebulaPayload() }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        const warnTxt = Array.isArray(res.warnings) && res.warnings.length ? ` (${res.warnings[0]})` : "";
        showNebulaMsg("ok", `${t("ui.connectedLabel", "Connected")}: ${res.siteCount || 0} site(s), ${res.onlineCount || 0}/${res.deviceCount || 0} ${t("ui.deviceWord", "device(s)")} ${t("ui.onlineWord", "online")}.${warnTxt}`);
      } catch (err) { showNebulaMsg("err", err.message || String(err)); }
    });
    const runNebulaSync = async (importUnmatched = false) => {
      const t = (k, d) => window.LanMapI18n?.t?.(k, d) || d;
      showNebulaMsg("info", importUnmatched ? t("ui.nebulaImporting", "Importing Zyxel Nebula devices…") : "Syncing Zyxel Nebula devices…");
      try {
        const resp = await apiFetch("/api/nebula/sync", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ importUnmatched: !!importUnmatched }),
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
        const total = res.snapshot?.deviceCount || 0;
        const matched = res.matched || 0;
        const imported = res.imported || 0;
        const unmatched = res.unmatched || 0;
        if (imported > 0) {
          showNebulaMsg("ok", t("ui.nebulaImportedSummary", "Synced Nebula: matched {matched}, imported {imported} of {total} device(s).")
            .replace("{matched}", matched).replace("{imported}", imported).replace("{total}", total));
        } else {
          showNebulaMsg("ok", `Synced Nebula: matched ${matched} of ${total} device(s).`);
        }
        const topoRes = res.topologyResult || {};
        if (topoRes.links > 0) {
          const elT = byId("set-nebula-msg");
          if (elT) {
            const tl = document.createElement("div");
            tl.style.marginTop = "4px";
            tl.textContent = (topoRes.source === "api"
              ? t("ui.nebulaTopoApi", "Topology: {n} link(s) from Nebula.")
              : t("ui.nebulaTopoInferred", "Topology: {n} link(s) inferred (gateway → switch → AP)."))
              .replace("{n}", topoRes.links);
            elT.appendChild(tl);
          }
        }
        if (unmatched > 0) {
          const el = byId("set-nebula-msg");
          if (el) {
            const promptWrap = document.createElement("div");
            promptWrap.style.cssText = "margin-top:8px;display:flex;flex-wrap:wrap;align-items:center;gap:8px";
            const msgSpan = document.createElement("span");
            msgSpan.textContent = t("ui.nebulaImportPrompt", "{n} Nebula device(s) are not on your map yet. Import them now?").replace("{n}", unmatched);
            const impBtn = document.createElement("button");
            impBtn.type = "button";
            impBtn.className = "btn xs primary";
            impBtn.textContent = t("ui.nebulaImportBtn", "Import {n} device(s)").replace("{n}", unmatched);
            impBtn.addEventListener("click", () => runNebulaSync(true));
            promptWrap.appendChild(msgSpan);
            promptWrap.appendChild(impBtn);
            el.appendChild(promptWrap);
            const sample = Array.isArray(res.unmatchedSample) ? res.unmatchedSample : [];
            if (sample.length) {
              const ul = document.createElement("div");
              ul.className = "hint";
              ul.style.cssText = "margin-top:6px;font-size:11px;line-height:1.5";
              ul.textContent = sample.map((s) => `• ${s.name || s.model || "?"}${s.model && s.name ? ` (${s.model})` : ""}${s.mac ? ` · ${s.mac}` : ""}${s.ip ? ` · ${s.ip}` : ""}`).join("\n");
              ul.style.whiteSpace = "pre-line";
              el.appendChild(ul);
            }
          }
        }
      } catch (err) { showNebulaMsg("err", err.message || String(err)); }
    };
    byId("btn-nebula-sync")?.addEventListener("click", () => runNebulaSync(false));

    // ==================== HP ArubaOS-Switch REST API ====================
    const showArubaMsg = (kind, txt) => {
      const el = byId("set-aruba-msg");
      if (!el) return;
      el.classList.remove("ok", "err", "info", "hidden");
      if (!txt) { el.textContent = ""; el.classList.add("hidden"); return; }
      el.classList.add(kind || "info");
      el.textContent = window.LanMapI18n?.translateMsg?.(txt) ?? txt;
    };
    const renderArubaList = () => {
      const box = byId("set-aruba-list");
      if (!box) return;
      if (!arubaSwitchesState.length) {
        box.innerHTML = `<div class="hint">${esc(window.LanMapI18n?.t?.("ui.noArubaSwitches", "No Aruba switches added yet.") || "No Aruba switches added yet.")}</div>`;
        return;
      }
      box.innerHTML = arubaSwitchesState.map((s, idx) => `
        <div class="backup-row">
          <div style="min-width:0;flex:1">
            <div style="font-size:12.5px;font-weight:600">${esc(s.name || s.host)} <span class="badge">${esc(s.host)}:${esc(s.port || 443)}</span></div>
            <div class="hint" style="font-size:11px">${esc(window.LanMapI18n?.t?.("ui.userWord", "User:") || "User:")} ${esc(s.user || "admin")} · ${(s.password || s.hasPassword) ? esc(window.LanMapI18n?.t?.("ui.passwordSaved", "Password saved") || "Password saved") : esc(window.LanMapI18n?.t?.("ui.noPassword", "No password") || "No password")}</div>
          </div>
          <div style="display:flex;gap:6px;flex-shrink:0">
            <button type="button" class="btn xs btn-aruba-row-test" data-idx="${idx}">${window.LanMapI18n?.t?.("ui.rowTestBtn") || "🔌 Test"}</button>
            <button type="button" class="btn xs primary btn-aruba-row-sync" data-idx="${idx}">${window.LanMapI18n?.t?.("ui.rowArubaSyncBtn") || "🔷 Sync"}</button>
            <button type="button" class="btn xs danger btn-aruba-row-del" data-idx="${idx}">🗑</button>
          </div>
        </div>`).join("");
    };
    renderArubaSwitchesFn = renderArubaList;
    const readArubaEntry = () => ({
      id: `aruba-${Date.now()}`,
      name: (byId("set-aruba-name")?.value || "").trim(),
      host: (byId("set-aruba-host")?.value || "").trim(),
      port: Number(byId("set-aruba-port")?.value || 443) || 443,
      https: Boolean(byId("set-aruba-https")?.checked),
      user: (byId("set-aruba-user")?.value || "admin").trim() || "admin",
      password: byId("set-aruba-pass")?.value || "",
    });
    const saveArubaSettings = async (quiet = false) => {
      const pending = readArubaEntry();
      if (pending.host && !arubaSwitchesState.some(s => s.host === pending.host && Number(s.port) === Number(pending.port))) {
        arubaSwitchesState.push(pending);
        if (byId("set-aruba-name")) byId("set-aruba-name").value = "";
        if (byId("set-aruba-host")) byId("set-aruba-host").value = "";
        if (byId("set-aruba-pass")) byId("set-aruba-pass").value = "";
        renderArubaList();
      }
      const resp = await apiFetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          aruba: {
            enabled: Boolean(byId("set-aruba-enabled")?.checked),
            autoSyncOnScan: Boolean(byId("set-aruba-autoscan")?.checked),
            switches: arubaSwitchesState.map(s => ({ ...s, ...(s.password ? { password: s.password } : {}) })),
          }
        })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
      onSettingsLoadedAll(res);
      if (!quiet) showArubaMsg("ok", window.LanMapI18n?.t?.("ui.arubaSaved", "HP Aruba settings saved.") || "HP Aruba settings saved.");
    };
    byId("btn-aruba-add")?.addEventListener("click", () => {
      const e = readArubaEntry();
      if (!e.host) { showArubaMsg("err", window.LanMapI18n?.t?.("ui.rosHostRequired", "Host / IP is required.") || "Host / IP is required."); return; }
      arubaSwitchesState.push(e);
      if (byId("set-aruba-name")) byId("set-aruba-name").value = "";
      if (byId("set-aruba-host")) byId("set-aruba-host").value = "";
      if (byId("set-aruba-pass")) byId("set-aruba-pass").value = "";
      renderArubaList();
      showArubaMsg("info", `Added ${e.name || e.host}. Click 💾 Save Aruba Settings to persist.`);
    });
    byId("set-aruba-list")?.addEventListener("click", async (e) => {
      const del = e.target.closest(".btn-aruba-row-del");
      if (del) { arubaSwitchesState.splice(Number(del.dataset.idx), 1); renderArubaList(); return; }
      const tst = e.target.closest(".btn-aruba-row-test");
      if (tst) {
        const s = arubaSwitchesState[Number(tst.dataset.idx)];
        if (!s) return;
        showArubaMsg("info", `Testing ${s.host}…`);
        try {
          const resp = await apiFetch("/api/aruba/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ switchId: s.id, ...s }) });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
          showArubaMsg("ok", `Connected to ${res.model} (${res.upCount}/${res.portCount} ports up)`);
        } catch (err) { showArubaMsg("err", err.message || String(err)); }
        return;
      }
      const syn = e.target.closest(".btn-aruba-row-sync");
      if (syn) {
        const s = arubaSwitchesState[Number(syn.dataset.idx)];
        if (!s) return;
        showArubaMsg("info", `Syncing ${s.host}…`);
        try {
          const resp = await apiFetch("/api/aruba/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ switchId: s.id }) });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
          if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
          showArubaMsg("ok", `Synced ${res.snapshot?.model || s.host}.`);
        } catch (err) { showArubaMsg("err", err.message || String(err)); }
      }
    });
    byId("btn-aruba-save")?.addEventListener("click", async () => {
      try { await saveArubaSettings(false); } catch (err) { showArubaMsg("err", err.message || String(err)); }
    });
    byId("btn-aruba-test")?.addEventListener("click", async () => {
      const e = readArubaEntry();
      showArubaMsg("info", `Testing ${e.host || "Aruba"}…`);
      try {
        const resp = await apiFetch("/api/aruba/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ aruba: e }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        showArubaMsg("ok", `Connected to ${res.model} (${res.upCount}/${res.portCount} ports up)`);
      } catch (err) { showArubaMsg("err", err.message || String(err)); }
    });
    const runArubaSync = async (importUnmatched = false) => {
      showArubaMsg("info", importUnmatched ? "Importing HP Aruba switches…" : "Syncing all HP Aruba switches…");
      try {
        if (!importUnmatched && (byId("set-aruba-host")?.value || "").trim()) await saveArubaSettings(true);
        const resp = await apiFetch("/api/aruba/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ importUnmatched: !!importUnmatched }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
        const impTxt = res.imported ? ` · imported ${res.imported}` : "";
        showArubaMsg("ok", `Synced ${res.synced || 0} Aruba switch(es)${impTxt}${syncErrSuffix(res)}.`);
        appendUnmatchedImportPrompt("set-aruba-msg", res, () => runArubaSync(true));
      } catch (err) { showArubaMsg("err", err.message || String(err)); }
    };
    byId("btn-aruba-sync")?.addEventListener("click", () => runArubaSync(false));

    // ==================== HPE Aruba Central (Access Points) ====================
    const showAcMsg = (kind, txt) => {
      const el = byId("set-ac-msg");
      if (!el) return;
      el.classList.remove("ok", "err", "info", "hidden");
      if (!txt) { el.textContent = ""; el.classList.add("hidden"); return; }
      el.classList.add(kind || "info");
      el.textContent = window.LanMapI18n?.translateMsg?.(txt) ?? txt;
    };
    const readAcPayload = () => {
      const out = {
        enabled: Boolean(byId("set-ac-enabled")?.checked),
        baseUrl: (byId("set-ac-url")?.value || "").trim(),
        clientId: (byId("set-ac-cid")?.value || "").trim(),
        autoSyncOnScan: Boolean(byId("set-ac-autoscan")?.checked),
      };
      const tok = (byId("set-ac-token")?.value || "").trim();
      const csec = (byId("set-ac-csec")?.value || "").trim();
      const rtok = (byId("set-ac-rtok")?.value || "").trim();
      if (tok) out.accessToken = tok;
      if (csec) out.clientSecret = csec;
      if (rtok) out.refreshToken = rtok;
      return out;
    };
    byId("btn-ac-save")?.addEventListener("click", async () => {
      try {
        const resp = await apiFetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ arubaCentral: readAcPayload() }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        ["set-ac-token", "set-ac-csec", "set-ac-rtok"].forEach(id => { if (byId(id)) byId(id).value = ""; });
        onSettingsLoadedAll(res);
        showAcMsg("ok", window.LanMapI18n?.t?.("ui.acSaved", "Aruba Central settings saved.") || "Aruba Central settings saved.");
      } catch (err) { showAcMsg("err", err.message || String(err)); }
    });
    byId("btn-ac-clear-tokens")?.addEventListener("click", async () => {
      try {
        const resp = await apiFetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ arubaCentral: { clearTokens: true } }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        onSettingsLoadedAll(res);
        showAcMsg("ok", "Aruba Central tokens cleared.");
      } catch (err) { showAcMsg("err", err.message || String(err)); }
    });
    byId("btn-ac-test")?.addEventListener("click", async () => {
      showAcMsg("info", "Testing Aruba Central API (/monitoring/v2/aps)…");
      try {
        const resp = await apiFetch("/api/aruba-central/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ arubaCentral: readAcPayload() }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        showAcMsg("ok", `Connected: ${res.onlineCount || 0}/${res.apCount || 0} Aruba AP(s) online.`);
      } catch (err) { showAcMsg("err", err.message || String(err)); }
    });
    const runAcSync = async (importUnmatched = false) => {
      showAcMsg("info", importUnmatched ? "Importing Aruba Central Access Points…" : "Syncing Aruba Central Access Points…");
      try {
        const resp = await apiFetch("/api/aruba-central/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ importUnmatched: !!importUnmatched }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
        const impTxt = res.imported ? `, imported ${res.imported}` : "";
        showAcMsg("ok", `Synced Aruba Central: matched ${res.matched || 0}${impTxt} of ${res.snapshot?.apCount || 0} AP(s).`);
        appendUnmatchedImportPrompt("set-ac-msg", res, () => runAcSync(true));
      } catch (err) { showAcMsg("err", err.message || String(err)); }
    };
    byId("btn-ac-sync")?.addEventListener("click", () => runAcSync(false));

    // ==================== Athom Homey Pro (Local API) ====================
    const showHomeyMsg = (kind, txt) => {
      const el = byId("set-homey-msg");
      if (!el) return;
      el.classList.remove("ok", "err", "info", "hidden");
      if (!txt) { el.textContent = ""; el.classList.add("hidden"); return; }
      el.classList.add(kind || "info");
      el.textContent = window.LanMapI18n?.translateMsg?.(txt) ?? txt;
    };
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
    byId("btn-homey-save")?.addEventListener("click", async () => {
      try {
        const resp = await apiFetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ homey: readHomeyPayload() }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw window.LanMapCore.errorFrom(res, resp.status);
        if (byId("set-homey-token")) byId("set-homey-token").value = "";
        onSettingsLoadedAll(res);
        showHomeyMsg("ok", window.LanMapI18n?.t?.("ui.homeySaved", "Homey settings saved.") || "Homey settings saved.");
      } catch (err) { showHomeyMsg("err", err.message || String(err)); }
    });
    byId("btn-homey-clear-token")?.addEventListener("click", async () => {
      try {
        const resp = await apiFetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ homey: { clearToken: true } }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw window.LanMapCore.errorFrom(res, resp.status);
        onSettingsLoadedAll(res);
        showHomeyMsg("ok", window.LanMapI18n.t("ui.shKeyCleared", "The saved key was removed."));
      } catch (err) { showHomeyMsg("err", err.message || String(err)); }
    });
    byId("btn-homey-test")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      showHomeyMsg("info", t("ui.testingBtn", "⏳ Testing…"));
      try {
        const resp = await apiFetch("/api/homey/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ homey: readHomeyPayload() }) });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw window.LanMapCore.errorFrom(res, resp.status);
        showHomeyMsg("ok", `${t("ui.connectedLabel", "Connected")}: ${res.name || "Homey"} (v${res.version || "?"} · ${res.reachableCount || 0}/${res.deviceCount || 0} ${t("ui.deviceWord", "device(s)")} ${t("ui.onlineWord", "online")}).`);
      } catch (err) { showHomeyMsg("err", err.message || String(err)); }
    });
    byId("btn-homey-sync")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      showHomeyMsg("info", t("ui.syncingBtn", "⏳ Syncing..."));
      try {
        const resp = await apiFetch("/api/homey/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw window.LanMapCore.errorFrom(res, resp.status);
        if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
        showHomeyMsg("ok", `${t("ui.swosSyncedWord", "Synced")} Homey: ${res.deviceCount || 0} ${t("ui.deviceWord", "device(s)")} (+${res.added || 0} ${t("ui.addedWord", "added")}, ${res.updated || 0} ${t("ui.updatedWord", "updated")}).`);
      } catch (err) { showHomeyMsg("err", err.message || String(err)); }
    });
    byId("btn-homey-clear-nodes")?.addEventListener("click", async () => {
      try {
        const resp = await apiFetch("/api/homey/clear-nodes", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw window.LanMapCore.errorFrom(res, resp.status);
        if (res.topology && app?.applyLiveTopology) app.applyLiveTopology(res.topology);
        const tpl = window.LanMapI18n?.t?.("ui.homeyRemovedMap", "Removed {n} Homey sub-device(s) from map.") || "Removed {n} Homey sub-device(s) from map.";
        showHomeyMsg("ok", tpl.replace("{n}", String(res.removedCount || 0)) + window.LanMapDirigera.syncOffNote(res, "set-homey-sync-map"));
      } catch (err) { showHomeyMsg("err", err.message || String(err)); }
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
    const showStMsg = (kind, txt) => {
      const el = byId("set-st-msg");
      if (!el) return;
      el.classList.remove("ok", "err", "info", "hidden");
      if (!txt) { el.textContent = ""; el.classList.add("hidden"); return; }
      el.classList.add(kind || "info");
      el.textContent = window.LanMapI18n?.translateMsg?.(txt) ?? txt;
    };
    byId("btn-st-save")?.addEventListener("click", async () => {
      try {
        const resp = await apiFetch("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ speedtestTracker: readStPayload() })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        onSettingsLoadedAll(res);
        showStMsg("ok", window.LanMapI18n?.t?.("ui.stSaved", "Speedtest Tracker settings saved.") || "Speedtest Tracker settings saved.");
      } catch (err) { showStMsg("err", err.message || String(err)); }
    });
    byId("btn-st-clear-token")?.addEventListener("click", async () => {
      try {
        const resp = await apiFetch("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ speedtestTracker: { clearToken: true } })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error(res.error || `HTTP ${resp.status}`);
        onSettingsLoadedAll(res);
        showStMsg("ok", "Speedtest Tracker token cleared.");
      } catch (err) { showStMsg("err", err.message || String(err)); }
    });
    byId("btn-st-test")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      showStMsg("info", t("ui.testingBtn", "⏳ Testing…"));
      try {
        const resp = await apiFetch("/api/speedtest-tracker/test", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ speedtestTracker: readStPayload() })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error((res.error_key && t(res.error_key, res.error)) || res.error || `HTTP ${resp.status}`);
        const l = res.latest || {};
        showStMsg("ok", `${t("ui.connectedLabel", "Connected")} (${res.count || 0} ${t("ui.resultWord", "result(s)")}): ↓ ${l.mbps ?? "—"} / ↑ ${l.uploadMbps ?? "—"} Mbps · ${l.latencyMs ?? "—"} ms.`);
      } catch (err) { showStMsg("err", err.message || String(err)); }
    });
    byId("btn-st-sync")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      showStMsg("info", t("ui.syncingBtn", "⏳ Syncing..."));
      try {
        const resp = await apiFetch("/api/speedtest-tracker/sync", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ speedtestTracker: readStPayload() })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw new Error((res.error_key && t(res.error_key, res.error)) || res.error || `HTTP ${resp.status}`);
        const l = res.latest || {};
        refreshIspSpeedFn?.(false);
        const tpl = t("ui.stSyncedHist", "Synced {n} result(s) into ISP Speedtest History (latest ↓ {down} / ↑ {up} Mbps).");
        showStMsg("ok", tpl.replace("{n}", String(res.count || 0)).replace("{down}", String(l.mbps ?? "—")).replace("{up}", String(l.uploadMbps ?? "—")));
      } catch (err) { showStMsg("err", err.message || String(err)); }
    });

    bootstrapAndConnect();
    fetchHistory();
    window.addEventListener("beforeunload", stopLiveTransport);
  }

  function getLinkThroughput(link, a, b) {
    if (!link || !a || !b) return null;
    const isWanLink = link.type === "wan" || a.category === "wan" || b.category === "wan" ||
      ((a.category === "modem" || b.category === "modem") && (a.category === "router" || b.category === "router"));
    if (isWanLink) {
      const wan = latestLive?.wan;
      const rx = typeof wan?.rxMbps === "number" ? wan.rxMbps : null;
      const tx = typeof wan?.txMbps === "number" ? wan.txMbps : null;
      if (rx === null && tx === null) return null;
      const pts = telemetrySamples.slice(-12).map(s => (Number(s.wan?.rxMbps) || 0) + (Number(s.wan?.txMbps) || 0));
      return { rxMbps: rx || 0, txMbps: tx || 0, history: pts };
    }
    // only the downstream end's NIC traffic belongs to this link (a host's total was drawn on every link to its VMs)
    const m = b.metrics;
    if (m && (typeof m.netRxMbps === "number" || typeof m.netTxMbps === "number")) {
      return { rxMbps: Number(m.netRxMbps || 0), txMbps: Number(m.netTxMbps || 0), history: [] };
    }
    return null;
  }

  const origOnSettingsLoaded = onSettingsLoaded;
  function onSettingsLoadedAll(res, skipI18nApply = false) {
    origOnSettingsLoaded(res);
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const al = res?.alerts;
    const alBadge = byId("set-alerts-badge");
    if (alBadge && al) {
      alBadge.className = "badge";
      if (!al.enabled) alBadge.textContent = t("ui.disabledLabel", "Disabled");
      else if (al.hasWebhookUrl || al.hasAuthToken) { alBadge.classList.add("ok"); alBadge.textContent = t("ui.configuredLabel", "Configured"); }
      else alBadge.textContent = t("ui.notConfiguredLabel", "Not Configured");
    }
    const gd = res?.googleDrive;
    if (gd) {
      if (byId("set-gdrive-enabled")) byId("set-gdrive-enabled").checked = Boolean(gd.enabled);
      if (byId("set-gdrive-client-id")) byId("set-gdrive-client-id").value = gd.clientId || "";
      if (byId("set-gdrive-folder-id")) byId("set-gdrive-folder-id").value = gd.folderId || "";
      if (byId("btn-clear-gdrive")) byId("btn-clear-gdrive").disabled = !(gd.hasClientSecret || gd.hasRefreshToken || gd.hasAccessToken);
      const gdB = byId("set-gdrive-badge");
      if (gdB) {
        gdB.className = "badge";
        if (gd.configured) { gdB.classList.add("ok"); gdB.textContent = t("ui.configuredLabel", "Configured"); }
        else if (!gd.enabled) gdB.textContent = t("ui.notConfiguredLabel", "Not Configured");
        else gdB.textContent = t("ui.notConfiguredLabel", "Not Configured");
      }
    }
    const sg = res?.sagemcom;
    if (!sg) return;
    if (byId("set-sag-enabled")) byId("set-sag-enabled").checked = Boolean(sg.enabled);
    if (byId("set-sag-host")) byId("set-sag-host").value = sg.host || "192.168.100.1";
    if (byId("set-sag-port")) byId("set-sag-port").value = String(sg.port || 80);
    if (byId("set-sag-https")) byId("set-sag-https").checked = Boolean(sg.https);
    if (byId("set-sag-user")) byId("set-sag-user").value = sg.user || "admin";
    if (byId("set-sag-enc")) byId("set-sag-enc").value = sg.encryption || "auto";
    if (byId("set-sag-autoscan")) byId("set-sag-autoscan").checked = sg.autoSyncOnScan !== false;
    if (byId("btn-sag-clear-pw")) byId("btn-sag-clear-pw").disabled = !sg.hasPassword;
    const badge = byId("set-sag-badge");
    if (badge) {
      badge.className = "badge";
      if (!sg.enabled) badge.textContent = t("ui.disabledLabel", "Disabled");
      else if (sg.connected) { badge.classList.add("ok"); badge.textContent = `${t("ui.connectedLabel", "Connected")} (${sg.dsCount || 0} DS / ${sg.usCount || 0} US)`; }
      else if (sg.configured) { badge.classList.add(sg.lastError ? "err" : "ok"); badge.textContent = sg.lastError ? t("ui.errorLabel", "Error") : t("ui.configuredLabel", "Configured"); }
      else badge.textContent = t("ui.notConfiguredLabel", "Not Configured");
    }
    const st = res?.speedtestTracker;
    if (st) {
      if (byId("set-st-enabled")) byId("set-st-enabled").checked = Boolean(st.enabled);
      if (byId("set-st-host")) byId("set-st-host").value = st.host || "";
      if (byId("set-st-port")) byId("set-st-port").value = String(st.port || 80);
      if (byId("set-st-https")) byId("set-st-https").checked = Boolean(st.https);
      if (byId("set-st-autoscan")) byId("set-st-autoscan").checked = st.autoSyncOnScan !== false;
      if (byId("set-st-use-isp")) byId("set-st-use-isp").checked = Boolean(st.useForIspTest);
      if (byId("btn-st-clear-token")) byId("btn-st-clear-token").disabled = !st.hasToken;
      const stBadge = byId("set-st-badge");
      if (stBadge) {
        stBadge.className = "badge";
        if (!st.enabled) stBadge.textContent = t("ui.disabledLabel", "Disabled");
        else if (st.host) { stBadge.classList.add("ok"); stBadge.textContent = t("ui.configuredLabel", "Configured"); }
        else stBadge.textContent = t("ui.notConfiguredLabel", "Not Configured");
      }
    }
    const sn = res?.snmp;
    if (sn) {
      if (byId("set-snmp-enabled")) byId("set-snmp-enabled").checked = Boolean(sn.enabled);
      if (byId("set-snmp-version")) byId("set-snmp-version").value = sn.version || "v2c";
      if (byId("set-snmp-port")) byId("set-snmp-port").value = String(sn.port || 161);
      if (byId("set-snmp-timeout")) byId("set-snmp-timeout").value = String(sn.timeoutSec || 2.5);
      if (byId("set-snmp-autoscan")) byId("set-snmp-autoscan").checked = Boolean(sn.autoSyncOnScan);
      if (Array.isArray(sn.queries)) {
        snmpQueriesState = sn.queries.map(q => ({ ...q }));
        if (typeof renderSnmpQueriesFn === "function") renderSnmpQueriesFn();
      }
      const snBadge = byId("set-snmp-badge");
      if (snBadge) {
        snBadge.className = "badge";
        if (!sn.enabled) snBadge.textContent = t("ui.disabledLabel", "Disabled");
        else { snBadge.classList.add("ok"); snBadge.textContent = `${(sn.queries || []).length} ${t("ui.snmpQueriesWord", "queries")} · ${sn.polledDevices || 0} ${t("ui.snmpPolledWord", "polled")}`; }
      }
    }
    const il = res?.ilo;
    if (il) {
      if (byId("set-ilo-enabled")) byId("set-ilo-enabled").checked = Boolean(il.enabled);
      if (byId("set-ilo-host")) byId("set-ilo-host").value = il.host || "";
      if (byId("set-ilo-port")) byId("set-ilo-port").value = String(il.port || 443);
      if (byId("set-ilo-user")) byId("set-ilo-user").value = il.user || "Administrator";
      if (byId("set-ilo-verify-ssl")) byId("set-ilo-verify-ssl").checked = Boolean(il.verifySsl);
      if (byId("set-ilo-autoscan")) byId("set-ilo-autoscan").checked = Boolean(il.autoSyncOnScan);
      if (byId("btn-ilo-clear-pw")) byId("btn-ilo-clear-pw").disabled = !il.hasPassword;
      const ilBadge = byId("set-ilo-badge");
      if (ilBadge) {
        ilBadge.className = "badge";
        if (!il.enabled) ilBadge.textContent = t("ui.disabledLabel", "Disabled");
        else if (il.connected) { ilBadge.classList.add("ok"); ilBadge.textContent = `${t("ui.connectedLabel", "Connected")} (${il.health || "OK"})`; }
        else if (il.configured) { ilBadge.classList.add(il.lastError ? "err" : "ok"); ilBadge.textContent = il.lastError ? t("ui.errorLabel", "Error") : t("ui.configuredLabel", "Configured"); }
        else ilBadge.textContent = t("ui.notConfiguredLabel", "Not Configured");
      }
    }
    const sw = res?.swos;
    if (sw) {
      if (byId("set-swos-enabled")) byId("set-swos-enabled").checked = Boolean(sw.enabled);
      if (byId("set-swos-autoscan")) byId("set-swos-autoscan").checked = Boolean(sw.autoSyncOnScan);
      if (Array.isArray(sw.switches)) {
        swosSwitchesState = sw.switches.map(s => ({ ...s }));
        if (typeof renderSwosSwitchesFn === "function") renderSwosSwitchesFn();
      }
      const swBadge = byId("set-swos-badge");
      if (swBadge) {
        swBadge.className = "badge";
        if (!sw.enabled) swBadge.textContent = t("ui.disabledLabel", "Disabled");
        else if (sw.connected) { swBadge.classList.add("ok"); swBadge.textContent = `${(sw.switches || []).length || 1} ${t("ui.swosSwitchPlural", "switch(es)")} · ${sw.upCount || 0}/${sw.portCount || 0} ${t("ui.upWord", "up")}`; }
        else if (sw.configured) { swBadge.classList.add(sw.lastError ? "err" : "ok"); swBadge.textContent = `${(sw.switches || []).length} ${t("ui.configuredLabel", "Configured").toLowerCase()}`; }
        else swBadge.textContent = t("ui.notConfiguredLabel", "Not Configured");
      }
    }
    const ros = res?.routeros;
    if (ros) {
      if (byId("set-ros-enabled")) byId("set-ros-enabled").checked = Boolean(ros.enabled);
      if (byId("set-ros-autoscan")) byId("set-ros-autoscan").checked = Boolean(ros.autoSyncOnScan);
      if (Array.isArray(ros.devices)) {
        rosDevicesState = ros.devices.map(d => ({ ...d }));
        if (typeof renderRosDevicesFn === "function") renderRosDevicesFn();
      }
      const rb = byId("set-ros-badge");
      if (rb) {
        rb.className = "badge";
        if (!ros.enabled) rb.textContent = t("ui.disabledLabel", "Disabled");
        else if (ros.connected) { rb.classList.add("ok"); rb.textContent = `${t("ui.connectedLabel", "Connected")} (${ros.syncedCount || 0})`; }
        else if (ros.configured) { rb.classList.add("ok"); rb.textContent = `${(ros.devices || []).length} ${t("ui.configuredLabel", "Configured").toLowerCase()}`; }
        else rb.textContent = t("ui.notConfiguredLabel", "Not Configured");
      }
    }
    const nb = res?.nebula;
    if (nb) {
      if (byId("set-nebula-enabled")) byId("set-nebula-enabled").checked = Boolean(nb.enabled);
      if (byId("set-nebula-org")) byId("set-nebula-org").value = nb.orgId || "";
      if (byId("set-nebula-site")) byId("set-nebula-site").value = nb.siteId || "";
      if (byId("set-nebula-autoscan")) byId("set-nebula-autoscan").checked = Boolean(nb.autoSyncOnScan);
      if (byId("btn-nebula-clear-key")) byId("btn-nebula-clear-key").disabled = !nb.hasApiKey;
      const nbB = byId("set-nebula-badge");
      if (nbB) {
        nbB.className = "badge";
        if (!nb.enabled) nbB.textContent = t("ui.disabledLabel", "Disabled");
        else if (nb.connected) { nbB.classList.add("ok"); nbB.textContent = `${t("ui.connectedLabel", "Connected")} (${nb.deviceCount || 0})`; }
        else if (nb.configured) { nbB.classList.add("ok"); nbB.textContent = t("ui.configuredLabel", "Configured"); }
        else nbB.textContent = t("ui.notConfiguredLabel", "Not Configured");
      }
    }
    const ar = res?.aruba;
    if (ar) {
      if (byId("set-aruba-enabled")) byId("set-aruba-enabled").checked = Boolean(ar.enabled);
      if (byId("set-aruba-autoscan")) byId("set-aruba-autoscan").checked = Boolean(ar.autoSyncOnScan);
      if (Array.isArray(ar.switches)) {
        arubaSwitchesState = ar.switches.map(s => ({ ...s }));
        if (typeof renderArubaSwitchesFn === "function") renderArubaSwitchesFn();
      }
      const ab = byId("set-aruba-badge");
      if (ab) {
        ab.className = "badge";
        if (!ar.enabled) ab.textContent = t("ui.disabledLabel", "Disabled");
        else if (ar.connected) { ab.classList.add("ok"); ab.textContent = `${t("ui.connectedLabel", "Connected")} (${ar.syncedCount || 0})`; }
        else if (ar.configured) { ab.classList.add("ok"); ab.textContent = `${(ar.switches || []).length} ${t("ui.configuredLabel", "Configured").toLowerCase()}`; }
        else ab.textContent = t("ui.notConfiguredLabel", "Not Configured");
      }
    }
    const ac = res?.arubaCentral;
    if (ac) {
      if (byId("set-ac-enabled")) byId("set-ac-enabled").checked = Boolean(ac.enabled);
      if (byId("set-ac-url")) byId("set-ac-url").value = ac.baseUrl || "https://apigw-prod2.central.arubanetworking.com";
      if (byId("set-ac-cid")) byId("set-ac-cid").value = ac.clientId || "";
      if (byId("set-ac-autoscan")) byId("set-ac-autoscan").checked = Boolean(ac.autoSyncOnScan);
      if (byId("btn-ac-clear-tokens")) byId("btn-ac-clear-tokens").disabled = !(ac.hasAccessToken || ac.hasClientSecret || ac.hasRefreshToken);
      const acB = byId("set-ac-badge");
      if (acB) {
        acB.className = "badge";
        if (!ac.enabled) acB.textContent = t("ui.disabledLabel", "Disabled");
        else if (ac.connected) { acB.classList.add("ok"); acB.textContent = `${t("ui.connectedLabel", "Connected")} (${ac.apCount || 0} APs)`; }
        else if (ac.configured) { acB.classList.add("ok"); acB.textContent = t("ui.configuredLabel", "Configured"); }
        else acB.textContent = t("ui.notConfiguredLabel", "Not Configured");
      }
    }
    const ui = res?.uiPreferences;
    if (ui && typeof ui === "object") {
      try {
        if (ui.defaultView && !localStorage.getItem("lanmap_default_view_v1")) {
          localStorage.setItem("lanmap_default_view_v1", JSON.stringify(ui.defaultView));
        }
        if (ui.theme && !localStorage.getItem("lanmap_theme_v1")) {
          localStorage.setItem("lanmap_theme_v1", String(ui.theme));
        }
        if (ui.lang && !localStorage.getItem("lanmap_lang_v1")) {
          localStorage.setItem("lanmap_lang_v1", String(ui.lang));
        }
        if (ui.timeFormat && !localStorage.getItem("lanmap_time_format_v1")) {
          localStorage.setItem("lanmap_time_format_v1", String(ui.timeFormat));
          window.LanMapI18n?.setTimeFormat?.(String(ui.timeFormat));
          const tfSel = document.getElementById("time-format-select");
          if (tfSel) tfSel.value = String(ui.timeFormat);
        }
        if (ui.dateFormat && !localStorage.getItem("lanmap_date_format_v1")) {
          localStorage.setItem("lanmap_date_format_v1", String(ui.dateFormat));
          window.LanMapI18n?.setDateFormat?.(String(ui.dateFormat));
          const dfSel = document.getElementById("date-format-select");
          if (dfSel) dfSel.value = String(ui.dateFormat);
        }
        if (typeof ui.ipv6Enabled === "boolean" && localStorage.getItem("lanmap_ipv6_enabled_v1") === null) {
          localStorage.setItem("lanmap_ipv6_enabled_v1", ui.ipv6Enabled ? "true" : "false");
          const v6Chk = document.getElementById("set-ipv6-enabled");
          if (v6Chk) v6Chk.checked = ui.ipv6Enabled;
        }
        if (ui.wifiPlannerPositions && typeof ui.wifiPlannerPositions === "object") {
          const d = app?.getData?.();
          if (d && Array.isArray(d.nodes)) {
            for (const n of d.nodes) {
              const p = ui.wifiPlannerPositions[n.id];
              if (p && p.fpX != null && p.fpY != null && (n.fpX == null || n.fpY == null)) {
                n.fpX = Number(p.fpX);
                n.fpY = Number(p.fpY);
              }
            }
          }
        }
      } catch {}
    }
    const hm = res?.homey;
    if (hm) {
      if (byId("set-homey-enabled")) byId("set-homey-enabled").checked = Boolean(hm.enabled);
      if (byId("set-homey-host")) byId("set-homey-host").value = hm.host || "";
      if (byId("set-homey-port")) byId("set-homey-port").value = String(hm.port || 80);
      if (byId("set-homey-https")) byId("set-homey-https").checked = Boolean(hm.https);
      if (byId("set-homey-sync-map")) byId("set-homey-sync-map").checked = hm.syncToMap !== false;
      if (byId("set-homey-autoscan")) byId("set-homey-autoscan").checked = Boolean(hm.autoSyncOnScan);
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
    if (!skipI18nApply) window.LanMapI18n?.apply?.();
  }

  async function saveUiPreferences(partial) {
    if (!partial || typeof partial !== "object") return;
    if (document.body.classList.contains("readonly-mode")) return;
    try {
      await apiFetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ uiPreferences: partial })
      });
    } catch {}
  }

  function refreshAlertHints() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const urlHintEl = document.getElementById("set-alert-url-hint");
    if (urlHintEl) {
      const hasUrl = urlHintEl.dataset.hasUrl === "1";
      urlHintEl.textContent = hasUrl
        ? t("ui.webhookSavedHint", "Webhook URL saved ({masked} — leave blank to keep existing).").replace("{masked}", urlHintEl.dataset.masked || "masked")
        : t("ui.noWebhookSaved", "No webhook URL saved yet.");
    }
    const tokHintEl = document.getElementById("set-alert-token-hint");
    if (tokHintEl) {
      const hasTok = tokHintEl.dataset.hasTok === "1";
      tokHintEl.textContent = hasTok
        ? t("ui.authTokenSavedHint", "Auth / Bot token saved on server (leave blank to keep existing).")
        : t("ui.noAuthTokenSaved", "No auth / bot token saved yet.");
    }
    const macKeyEl = document.getElementById("set-mac-apikey");
    if (macKeyEl) {
      const hasMacKey = macKeyEl.dataset.hasKey === "1";
      macKeyEl.placeholder = hasMacKey
        ? t("ui.macKeySavedPh", "•••••••• (saved — leave blank to keep)")
        : t("ui.macKeyOptPh", "Optional — free v2 works without key");
    }
    const macHintEl = document.getElementById("set-mac-apikey-hint");
    if (macHintEl) {
      const hasMacKey = macHintEl.dataset.hasKey === "1";
      macHintEl.textContent = hasMacKey
        ? t("ui.macKeySavedHint", "API key saved on server (leave blank to keep existing key, or enter a new one to replace it).")
        : t("ui.macKeyNoneHint", "No API key saved (using keyless maclookup.app v2).");
    }
  }

  // Other cards link to a device through this.
  window.selectNodeById = (id) => { jumpToDeviceOnMap(id); return true; };

  window.LanMapLive = {
    init,
    jumpToDeviceOnMap,
    onTabChanged,
    onSettingsLoaded: onSettingsLoadedAll,
    refreshBadges: () => { if (lastSettings) onSettingsLoadedAll(lastSettings, true); renderAiMeshList(); },
    refreshAlertHints,
    saveUiPreferences,
    onTopologySaved,
    renderNodeHealthBadge,
    renderInspectorLiveHtml,
    bindInspectorLive,
    renderLiveHud: renderHud,
    getLatestStats,
    getLinkThroughput
  };
})();
