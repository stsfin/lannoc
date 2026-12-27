/* Z9 Control Center — Wallboard mode: the map without the page around it, its bar with the figures, the tour of the rooms and its address. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const { nodeOnline } = window.LanMapLook;
  const Views = window.LanMapWallboardViews;
  const byId = (id) => document.getElementById(id);
  const app = () => window.LanMapApp;
  let on = false;
  let tourTimer = null;
  let tourSec = 20;
  let beforeTour = null;  // the room filter as it was

  function updateWallboardSummary() {
    const sumEl = document.getElementById("wb-summary");
    if (!sumEl || !app()) return;

    const data = app().getData?.();
    const nodes = data?.nodes || [];
    const online = nodes.filter(n => nodeOnline(n) === true).length;
    const offline = nodes.filter(n => nodeOnline(n) === false).length;
    const live = window.LanMapLiveFeed.state().latestLive;
    const rt = data?.meta?.router;

    const parts = [
      `🟢 ${online} ${t("onlineLower", "online")}`,
      `🔴 ${offline} ${t("offlineLower", "offline")}`,
      `${nodes.length} ${t("devices", "devices")}`
    ];
    if (live?.wan && (live.wan.rxMbps != null || live.wan.txMbps != null)) {
      parts.push(`WAN ↓${live.wan.rxMbps ?? 0} ↑${live.wan.txMbps ?? 0} Mbps`);
    } else if (rt && (rt.wanRxMbps != null || rt.wanTxMbps != null)) {
      parts.push(`WAN ↓${rt.wanRxMbps ?? 0} ↑${rt.wanTxMbps ?? 0} Mbps`);
    } else if (window.LanMapLook.wanMbps() > 0) {
      parts.push(`WAN ${window.LanMapLook.wanMbps().toFixed(1)} Mbps`);
    }
    if (data?.meta?.scannedAt && app().formatScanTime) {
      parts.push(`${t("scanWord", "Scan")} ${app().formatScanTime(data.meta.scannedAt)}`);
    }
    sumEl.textContent = parts.join(" · ");
  }

  function parseWallboardUrlParams() {
    const out = { enabled: false, room: "", site: "", kiosk: false, cycleSec: 0, mapCycleSec: 0 };
    try {
      const hash = window.location.hash || "";
      if (/^#(?:wallboard|kiosk)(?:\b|$)/i.test(hash)) {
        out.enabled = true;
        if (/^#kiosk(?:\b|$)/i.test(hash) || /(?:&|\?)kiosk=(?:1|true|yes)/i.test(hash)) out.kiosk = true;
        const mRoom = hash.match(/(?:&|\?)room=([^&]+)/i);
        if (mRoom) out.room = decodeURIComponent(mRoom[1]);
        const mSite = hash.match(/(?:&|\?)site=([^&]+)/i);
        if (mSite) out.site = decodeURIComponent(mSite[1]);
        const mCyc = hash.match(/(?:&|\?)cycle=(\d+)/i);
        if (mCyc) out.cycleSec = Math.max(5, Math.min(300, Number(mCyc[1]) || 0));
        const mMaps = hash.match(/(?:&|\?)maps=(\d+)/i);
        if (mMaps) out.mapCycleSec = Math.max(5, Math.min(300, Number(mMaps[1]) || 0));
      }
      const qs = new URLSearchParams(window.location.search || "");
      const wb = (qs.get("wallboard") || "").toLowerCase();
      if (wb === "1" || wb === "true" || wb === "yes") out.enabled = true;
      if ((qs.get("kiosk") || "").toLowerCase() === "1") out.kiosk = true;
      if (qs.get("room")) out.room = qs.get("room") || out.room;
      if (qs.get("site")) out.site = qs.get("site") || out.site;
      if (qs.get("cycle")) out.cycleSec = Math.max(5, Math.min(300, Number(qs.get("cycle")) || 0));
      if (qs.get("maps")) out.mapCycleSec = Math.max(5, Math.min(300, Number(qs.get("maps")) || 0));
    } catch {}
    return out;
  }

  function syncWallboardSiteOptions() {
    const wbSite = document.getElementById("wb-site-select");
    const filterSite = document.getElementById("filter-site");
    if (!wbSite || !filterSite) return;
    const prev = filterSite.value || "all";
    wbSite.innerHTML = filterSite.innerHTML;
    wbSite.value = prev;
    wbSite.style.display = wbSite.options.length > 1 ? "" : "none";
  }

  function labelTour() {
    const btn = byId("btn-wb-tour");
    if (!btn) return;
    btn.classList.toggle("active", Boolean(tourTimer));
    btn.textContent = tourTimer ? t("tourBtnActive", "🔄 Tour ({s}s)", { s: tourSec }) : t("autoTourBtn", "🔄 Auto-Tour");
  }

  function stopTour() {
    clearInterval(tourTimer);
    tourTimer = null;
    labelTour();
    if (!beforeTour) return;
    app().setIsolateRoom(beforeTour.isolated, { silent: true, skipFit: true });
    app().setRoomFilter(beforeTour.room);
    beforeTour = null;
    app().fitView();
  }

  // Shows one room after the other. When it ends, the map shows what it showed before.
  function startTour(seconds = 20) {
    stopTour();
    const rooms = [...new Set((app().getData()?.nodes || []).map((n) => String(n.room || "").trim()).filter((r) => r && r !== "Mobile"))].sort();
    const stops = ["all", ...rooms];
    let idx = 0;
    beforeTour = { room: app().getRoomFilter(), isolated: app().getIsolateRoom() };
    tourSec = Math.max(5, seconds);
    tourTimer = setInterval(() => {
      if (!on) return stopTour();
      idx = (idx + 1) % stops.length;
      const room = stops[idx];
      app().setIsolateRoom(room !== "all", { silent: true, skipFit: true });
      app().setRoomFilter(room, { zoom: room !== "all" });
      if (room === "all") app().fitView();
      updateWallboardSummary();
    }, tourSec * 1000);
    labelTour();
  }

  function syncWallboardHash(enabled) {
    try {
      const h = window.location.hash || "";
      if (enabled && !/^#(?:wallboard|kiosk)(?:\b|$)/i.test(h)) {
        window.history.replaceState(null, "", window.location.pathname + window.location.search + "#wallboard");
      } else if (!enabled && /^#(?:wallboard|kiosk)(?:\b|$)/i.test(h)) {
        window.history.replaceState(null, "", window.location.pathname + window.location.search);
      }
    } catch {}
  }

  function toggleWallboard(force) {
    const next = typeof force === "boolean" ? force : !on;
    if (next && app()?.getActiveTab?.() !== "map") app()?.switchTab?.("map");
    on = next;
    document.body.classList.toggle("wallboard-mode", next);
    syncWallboardHash(next);
    byId("wallboard-bar")?.classList.toggle("hidden", !next);
    byId("btn-wallboard")?.classList.toggle("active", next);

    if (!next) {
      stopTour();
      Views.stop();
      if (window.LanMapFlyby?.isActive?.()) window.LanMapFlyby.stop();
      window.LanMapRoomView.hide();
      window.LanMapAutomationSlide?.close();
      if (app()?.getProtocolSubMap?.()) app().setProtocolSubMap(null);
    } else {
      syncWallboardSiteOptions();
      const params = parseWallboardUrlParams();
      const fs = byId("filter-site");
      if (params.site && [...(fs?.options || [])].some((o) => o.value === params.site)) {
        fs.value = params.site;
        fs.dispatchEvent(new Event("change"));
        syncWallboardSiteOptions();
      }
      updateWallboardSummary();
      Views.start();
      if (params.kiosk) setTimeout(() => window.LanMapWallboard.toggle(true), 200);
    }
    setTimeout(() => {
      app()?.fitView?.();
      window.LanMapMinimap?.draw?.();
    }, 60);
  }

  // What the address of the page asks for: wallboard, a room, a tour, views that change.
  function startFromAddress() {
    if (parseWallboardUrlParams().enabled) openFromAddress();
  }

  // ?kiosk=1 alone belongs to the saved views (lannoc-saved-views.js), which come here when there are none.
  function openFromAddress() {
    const params = parseWallboardUrlParams();
    toggleWallboard(true);
    if (params.cycleSec > 0) startTour(params.cycleSec);
    if (params.room) {
      app().setIsolateRoom(true, { silent: true, skipFit: true });
      app().setRoomFilter(params.room, { zoom: true });
    }
    if (params.mapCycleSec > 0) Views.start(params.mapCycleSec);
  }

  byId("btn-wallboard")?.addEventListener("click", () => toggleWallboard());
  byId("btn-exit-wallboard")?.addEventListener("click", () => toggleWallboard(false));
  byId("btn-wb-tour")?.addEventListener("click", () => { if (tourTimer) stopTour(); else startTour(20); });
  byId("btn-wb-kiosk")?.addEventListener("click", () => window.LanMapWallboard.toggle(true));
  byId("wb-site-select")?.addEventListener("change", (e) => {
    const val = e.target.value || "all";
    const fs = byId("filter-site");
    if (fs && fs.value !== val) {
      fs.value = val;
      fs.dispatchEvent(new Event("change"));
    }
    if (byId("v50-iso-slide")) window.LanMapRoomView.show({ site: val });
    updateWallboardSummary();
  });

  // Before the windows get the key: an Escape that closes one of them does not also end the wallboard.
  window.addEventListener("keydown", (e) => {
    if (document.querySelector(".modal-backdrop.open, .lmui-backdrop, .modal-card, #map-node-ctx-menu")) return;
    if (e.key === "Escape") {
      if (on) toggleWallboard(false);
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey || !app()) return;
    const tag = e.target?.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || e.target?.isContentEditable) return;
    if (e.key === "w" || e.key === "W") {
      e.preventDefault();
      toggleWallboard();
    }
  }, true);
  window.addEventListener("hashchange", () => {
    const wanted = parseWallboardUrlParams().enabled;
    if (wanted !== on) toggleWallboard(wanted);
  });
  window.addEventListener("lanmap:langchange", () => { labelTour(); updateWallboardSummary(); });
  window.addEventListener("lanmap:ready", startFromAddress);

  window.LanMapWallboardMode = { toggle: toggleWallboard, openFromAddress, isOn: () => on, summary: updateWallboardSummary };
})();
