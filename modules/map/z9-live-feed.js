/* Z9 Control Center — The router's live figures: asks for them, keeps the last ones and tries again after a fault. */
(() => {
  "use strict";

  const { t, fetchJson, errorText, fillFields, onSettings, refreshSettings, settings } = window.Z9Core;
  const byId = (id) => document.getElementById(id);

  const MAX_TELEMETRY_SAMPLES = 120;
  let latestLive = null;
  let telemetrySamples = [];
  let livePollSeconds = 3;
  let liveMode = "init"; // "sse" | "poll" | "unconfigured" | "windows" | "offline" | "error"
  let liveMessage = "";
  let eventSource = null;
  let pollTimer = null;
  let slowRetryTimer = null;
  let pollFailCount = 0;
  let sseRetryCount = 0;
  let connecting = false;
  let started = false;
  let router = null; // what the connection was made with

  function clampPoll(val) {
    const n = parseInt(val, 10);
    if (!Number.isFinite(n)) return 3;
    return Math.max(2, Math.min(30, n));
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
    window.Z9Look.setLiveThroughput(total);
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
    window.Z9LiveHud.render();
    if (window.Z9App?.getActiveTab() === "stats") window.Z9StatsView.draw();
  }

  function handleLivePayload(payload, sourceMode) {
    if (!payload || typeof payload !== "object") return;
    if (payload.configured === false) {
      stopLiveTransport();
      const plat = payload.platform || settings()?.platform || "";
      if (plat === "windows") {
        setLiveState("windows", payload.error || t("ui.liveAsusWinMsg", "Live ASUS telemetry runs in Linux/Docker (serve_map.py)"));
      } else {
        setLiveState("unconfigured", errorText(payload));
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
      setLiveState("error", payload.error ? errorText(payload) : t("ui.routerTelemetryUnavail", "Router telemetry temporarily unavailable"));
    }
  }

  // One question at a time: a slow router is not asked again before it has answered.
  let liveAnswer = null;

  const fetchLiveOnce = () => (liveAnswer ||= askLive().finally(() => { liveAnswer = null; }));

  async function askLive() {
    try {
      const payload = await fetchJson("/api/asus-live");
      pollFailCount = 0;
      handleLivePayload(payload, eventSource ? "sse" : "poll");
      return payload;
    } catch (err) {
      pollFailCount += 1;
      if (pollFailCount >= 3) {
        stopLiveTransport();
        setLiveState("offline", t("ui.livePollingPaused", "Live polling paused (server unreachable) — retrying slowly"));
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
    setLiveState("poll", "");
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
      const es = new EventSource("/api/asus-stream");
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
        if (settings()?.asusSupported !== false && settings()?.asus?.configured) {
          startPolling(livePollSeconds * 1000);
        } else {
          setLiveState("error", t("ui.liveStreamDisc", "Live stream disconnected — retrying"));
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
    if (document.hidden) return; // see z9-live-presence.js

    if (settings()) {
      if (settings().platform === "windows" || settings().asusSupported === false) {
        setLiveState("windows", t("ui.liveAsusWinMsg", "Live ASUS telemetry runs in Linux/Docker (serve_map.py)"));
        return;
      }
      if (!settings().asus?.configured) {
        setLiveState("unconfigured", t("ui.routerNotSetUp", "No router is set up yet. Add it in Settings."));
        scheduleSlowRetry(30000);
        return;
      }
      if ((settings().asus.routerType || "asus") !== "asus") {
        setLiveState("unconfigured", t("routerLiveAsusOnly", "Live figures are only available for ASUS routers."));
        return;
      }
    }

    const first = await fetchLiveOnce();
    if (!first || first.configured === false || document.hidden) return;

    const canSse =
      location.protocol.startsWith("http") &&
      typeof EventSource === "function" &&
      settings()?.platform !== "windows" &&
      settings()?.asusSupported !== false;

    if (canSse) {
      startSseStream();
    } else {
      startPolling(livePollSeconds * 1000);
    }
  }

  async function bootstrapAndConnect() {
    connecting = true;
    try {
      await refreshSettings();
    } catch (err) {
      if (!err.status) {
        setLiveState("offline", t("ui.serverOfflineHint", "Server offline — start Z9 Control Center (the Windows service, Docker or serve_map.py)"));
        scheduleSlowRetry(45000);
        return;
      }
    } finally {
      connecting = false;
    }
    await connectLiveTransport();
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

  function addHistory(list) {
    if (!list?.length) return;
    mergeTelemetryHistory(list);
    window.Z9LiveHud.render();
  }

  // Connects again when another router or pace was saved
  onSettings((res) => {
    const before = router;
    if (res.livePollSeconds !== undefined && res.livePollSeconds !== null) {
      livePollSeconds = clampPoll(res.livePollSeconds);
      const pollSel = byId("set-live-poll");
      if (pollSel) {
        const valStr = String(livePollSeconds);
        if (![...pollSel.options].some(o => o.value === valStr)) {
          const opt = document.createElement("option");
          opt.value = valStr;
          opt.textContent = t("ui.everySecondsOpt", "Every {s}s").replace("{s}", valStr);
          pollSel.appendChild(opt);
        }
        fillFields({ "set-live-poll": valStr });
      }
    }
    router = JSON.stringify([Boolean(res.asus?.configured), res.asus?.host || "", res.asus?.routerType || "asus", res.asusSupported !== false, livePollSeconds]);
    if (started && !connecting && (before !== router || (res.asus?.configured && liveMode === "error"))) connectLiveTransport();
  });

  window.addEventListener("z9:ready", () => { started = true; bootstrapAndConnect(); });
  window.addEventListener("z9:tab", (e) => {
    const s = settings();
    if (e.detail === "stats" && s?.asus?.configured && s.asusSupported !== false) fetchLiveOnce();
  });
  window.addEventListener("beforeunload", stopLiveTransport);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stopLiveTransport();
    else if (started && !connecting) connectLiveTransport();
  });

  window.Z9LiveFeed = {
    state: () => ({ liveMode, liveMessage, livePollSeconds, latestLive, telemetrySamples }), addHistory, linkThroughput: getLinkThroughput,
  };
})();
