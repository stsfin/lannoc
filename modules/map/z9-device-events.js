/* Z9 Control Center — What happened on the network: loads the history of the devices and shows the event list. */
(() => {
  "use strict";

  const { t, esc, setHtml, emptyHint } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  let cachedHistory = { events: [], rssi: {} };
  let loaded = false;
  let problem = "";

  async function load({ force = false } = {}) {
    try {
      const res = await window.LanMapCore.fetchOk("/api/history");
      problem = "";
      loaded = true;
      cachedHistory = {
        events: Array.isArray(res.events) ? res.events : [],
        rssi: (res.rssi && typeof res.rssi === "object") ? res.rssi : {},
      };
      window.LanMapLiveFeed.addHistory(res.telemetry);
      if (force) byId("stats-events-list")._lastHtml = "";
      window.LanMapStatsView.draw();
      window.dispatchEvent(new CustomEvent("lanmap:history")); // the other lists of the tab load after it
    } catch (err) {
      problem = err.message;
      renderEventsTimeline();
    }
  }

  function renderEventsTimeline() {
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
      setHtml(listEl, rawEvents.length
        ? `<div class="hint" style="padding:14px 4px">${esc(t("ui.noEventsMatch", "No events match the selected filter."))}</div>`
        : emptyHint(problem, t("ui.noEventsYet", "No network events recorded yet. Run Check Online Status, Sync ASUS, or Probe Services to build history.")));
      return;
    }

    const kindLabel = (k) => {
      const map = {
        offline: t("ui.evOffline", "OFFLINE"),
        critical_offline: t("ui.evCritical", "CRITICAL"),
        online: t("ui.evOnline", "ONLINE"),
        roam: t("ui.evRoam", "ROAM"),
        new_mac: t("ui.evNewMac", "NEW MAC"),
        service_down: t("ui.evSvcDown", "SVC DOWN"),
        service_up: t("ui.evOnline", "ONLINE"),
        wan_down: t("ui.evWanDown", "WAN DOWN"),
        wan_up: t("ui.evWanUp", "WAN UP")
      };
      return map[k] || String(k || "EVENT").toUpperCase();
    };

    const evHtml = filtered.slice(0, 120).map(ev => {
      const nodeExists = Boolean(ev.nodeId && window.LanMapApp?.getNode(ev.nodeId));
      const tsStr = window.LanMapApp?.formatScanTime ? window.LanMapApp.formatScanTime(ev.ts) : (ev.ts || "");
      const badgeCls = ev.kind === "critical_offline" ? "critical_offline offline" : (ev.kind || "info");
      return `<div class="event-row${nodeExists ? " clickable" : ""}" ${nodeExists ? `data-nid="${esc(ev.nodeId)}" style="cursor:pointer"` : ""}>
        <span class="event-badge ${esc(badgeCls)}">${esc(kindLabel(ev.kind))}</span>
        <div style="flex:1;min-width:0">
          <div style="font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(ev.label || ev.nodeId || t("defaultRoomNetwork", "Network"))}</div>
          ${ev.detail ? `<div class="hint" style="font-size:11px">${esc(ev.detail)}</div>` : ""}
        </div>
        <span class="hint" style="font-size:10.5px;white-space:nowrap;flex-shrink:0">${esc(tsStr)}</span>
      </div>`;
    }).join("");
    setHtml(listEl, evHtml);
  }

  byId("stats-events-filter")?.addEventListener("change", renderEventsTimeline);
  byId("btn-refresh-history")?.addEventListener("click", () => load({ force: true }));
  byId("stats-events-list")?.addEventListener("click", (e) => {
    const row = e.target.closest(".event-row[data-nid]");
    if (row) window.LanMapJump.toDevice(row.dataset.nid);
  });
  window.LanMapStatsView.onDraw(renderEventsTimeline);
  window.addEventListener("lanmap:ready", () => load());
  window.addEventListener("lanmap:tab", (e) => { if (["stats", "audit"].includes(e.detail)) load(); });

  window.LanMapDeviceEvents = { load, loaded: () => loaded, history: () => cachedHistory };
})();
