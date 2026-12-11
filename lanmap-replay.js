/* LAN Map — 24h Time-Lapse History Scrubber & Replay
 * Exposes window.LanMapReplay and integrates with window.LanMapApp.
 */
(() => {
  "use strict";

  let app = null;
  let initialized = false;
  let replayActive = false;
  let playing = false;
  let playTimer = null;
  let speedMult = 1;
  let eventsCache = [];
  let replayTs = Date.now();
  let windowStart = Date.now() - 24 * 3600 * 1000;
  let windowEnd = Date.now();

  const byId = (id) => document.getElementById(id);

  function apiBase() {
    return app?.apiBase ? app.apiBase() : (location.protocol.startsWith("http") ? "" : "http://127.0.0.1:8765");
  }

  async function loadHistoryForReplay() {
    try {
      const resp = await fetch(`${apiBase()}/api/history`);
      if (!resp.ok) return;
      const res = await resp.json();
      eventsCache = (Array.isArray(res.events) ? res.events : [])
        .map((ev) => ({
          ts: Date.parse(ev.ts),
          nodeId: String(ev.nodeId || ""),
          kind: String(ev.kind || "")
        }))
        .filter((ev) => Number.isFinite(ev.ts))
        .sort((a, b) => a.ts - b.ts);
    } catch {}
  }

  function getNodeStateAtReplay(node) {
    if (!replayActive || !node) return undefined;
    const isWan = app?.isWanNode?.(node);
    const relevant = eventsCache.filter((ev) =>
      (ev.nodeId === node.id || (isWan && (ev.kind === "wan_down" || ev.kind === "wan_up"))) &&
      ev.ts <= replayTs &&
      (ev.kind === "online" || ev.kind === "offline" || ev.kind === "critical_offline" || ev.kind === "wan_down" || ev.kind === "wan_up")
    );
    if (!relevant.length) return undefined;
    const last = relevant[relevant.length - 1];
    return last.kind === "online" || last.kind === "wan_up";
  }

  function updateReplayUi() {
    const slider = byId("replay-slider");
    const tsEl = byId("replay-ts-label");
    const playBtn = byId("btn-replay-play");
    const spdBtn = byId("btn-replay-speed");
    if (slider) {
      const pct = Math.max(0, Math.min(1000, Math.round(((replayTs - windowStart) / Math.max(1, windowEnd - windowStart)) * 1000)));
      slider.value = String(pct);
    }
    if (tsEl) {
      tsEl.textContent = window.LanMapI18n?.formatDateTime?.(replayTs, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })
        || new Date(replayTs).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
    }
    if (playBtn) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      playBtn.textContent = playing ? t("ui.replayPause", "⏸ Pause") : t("ui.replayPlay", "▶ Play");
    }
    if (spdBtn) spdBtn.textContent = `${speedMult}×`;
  }

  function setPlaying(next) {
    playing = Boolean(next);
    if (playTimer) {
      clearInterval(playTimer);
      playTimer = null;
    }
    if (playing && replayActive) {
      playTimer = setInterval(() => {
        replayTs += 10 * 60 * 1000 * speedMult; // 10 min per tick
        if (replayTs >= windowEnd) {
          replayTs = windowEnd;
          setPlaying(false);
        }
        updateReplayUi();
        app?.render?.();
      }, 280);
    }
    updateReplayUi();
  }

  function openReplay() {
    windowEnd = Date.now();
    windowStart = windowEnd - 24 * 3600 * 1000;
    replayTs = windowStart;
    replayActive = true;
    byId("replay-bar")?.classList.remove("hidden");
    byId("btn-replay-toggle")?.classList.add("active");
    updateReplayUi();
    app?.render?.();
    loadHistoryForReplay().then(() => {
      if (replayActive) {
        updateReplayUi();
        app?.render?.();
      }
    });
  }

  function closeReplay() {
    setPlaying(false);
    replayActive = false;
    byId("replay-bar")?.classList.add("hidden");
    byId("btn-replay-toggle")?.classList.remove("active");
    app?.render?.();
  }

  function bindEvents() {
    byId("btn-replay-toggle")?.addEventListener("click", () => {
      if (replayActive) closeReplay();
      else openReplay();
    });
    byId("btn-replay-close")?.addEventListener("click", closeReplay);
    byId("btn-replay-play")?.addEventListener("click", () => setPlaying(!playing));
    byId("btn-replay-speed")?.addEventListener("click", () => {
      speedMult = speedMult === 1 ? 4 : (speedMult === 4 ? 12 : 1);
      updateReplayUi();
    });
    const bar = byId("replay-bar");
    bar?.addEventListener("mousedown", (e) => e.stopPropagation());
    bar?.addEventListener("pointerdown", (e) => e.stopPropagation());
    const onScrub = (e) => {
      const frac = Math.max(0, Math.min(1, Number(e.target.value) / 1000));
      replayTs = Math.round(windowStart + frac * (windowEnd - windowStart));
      if (playing) setPlaying(false);
      else updateReplayUi();
      app?.render?.();
    };
    byId("replay-slider")?.addEventListener("input", onScrub);
    byId("replay-slider")?.addEventListener("change", onScrub);
  }

  function init(appBridge) {
    app = appBridge;
    if (!initialized) {
      initialized = true;
      bindEvents();
    }
  }

  window.LanMapReplay = {
    init,
    isActive: () => replayActive,
    getNodeStateAtReplay,
    openReplay,
    closeReplay
  };
})();
