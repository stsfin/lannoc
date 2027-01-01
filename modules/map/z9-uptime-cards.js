/* Z9 Control Center — How long the important devices were up: the list and the 30-day heatmap on Stats. */
(() => {
  "use strict";

  const { t, esc, setHtml, daysShort, emptyHint } = window.Z9Core;
  const byId = (id) => document.getElementById(id);

  let problem = "";
  let uptimeDays = { dates: [], devices: {} };

  // The devices of both uptime cards: the critical ones first, then the internet, modems, routers and servers.
  function uptimeNodes() {
    const nodes = window.Z9App?.getData?.()?.nodes || [];
    const kinds = ["wan", "modem", "router", "server"];
    return [...nodes.filter((n) => n.critical), ...kinds.flatMap((k) => nodes.filter((n) => !n.critical && n.category === k))].slice(0, 10);
  }

  async function fetchUptime() {
    try {
      uptimeDays = await window.Z9Core.fetchOk(`/api/uptime?nodes=${encodeURIComponent(uptimeNodes().map((n) => n.id).join(","))}`);
      problem = "";
    } catch (err) {
      problem = err.message;
    }
    renderUptimePanel();
  }

  function renderUptimePanel() {
    const nodes = uptimeNodes();
    const none = t("noDataShort", "no data");
    const pct = (u) => {
      const col = u >= 99.5 ? "var(--green)" : (u >= 95 ? "var(--amber)" : "var(--red)");
      return typeof u === "number" ? `<b style="color:${col}">${u.toFixed(1)}%</b>` : `<span title="${esc(none)}">—</span>`;
    };
    setHtml(byId("stats-uptime-list"), nodes.map((n) => {
      const h = uptimeDays.devices[n.id] || {};
      return `<div class="event-row" data-nid="${esc(n.id)}">
        <div style="flex:1;min-width:0;display:flex;align-items:center;gap:8px">
          ${window.Z9App.iconHtml ? window.Z9App.iconHtml(n, 15) : ""}
          <span style="font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(n.label)}</span>
        </div>
        <div style="display:flex;gap:10px;font-family:ui-monospace,Consolas,monospace;font-size:11.5px;flex-shrink:0">
          <span>${esc(daysShort(7))}: ${pct(h.uptime7d)}</span>
          <span>${esc(daysShort(30))}: ${pct(h.uptime_pct)}</span>
        </div>
      </div>`;
    }).join("") || emptyHint(problem, t("noCriticalDevs", "No critical devices marked yet.")));

    const cls = { ok: "", partial: "warn", down: "down", none: "none" };
    setHtml(byId("stats-uptime-heatmap"), nodes.length && uptimeDays.dates.length ? nodes.slice(0, 6).map((n) => {
      const h = uptimeDays.devices[n.id];
      const cells = uptimeDays.dates.map((day, i) => {
        const up = h?.daily[i];
        const tip = `${n.label} · ${window.Z9I18n?.formatDate?.(day) || day}: ${typeof up === "number" ? `${up}%` : none}`;
        return `<span class="uptime-heat-cell ${cls[h?.bars[i] || "none"]}" title="${esc(tip)}"></span>`;
      });
      return `<div class="uptime-heat-row"><span><b>${esc(n.label)}</b></span><div class="uptime-heat-cells">${cells.join("")}</div></div>`;
    }).join("") : nodes.length && !problem ? `<div class="hint">${esc(t("commonLoading", "Loading…"))}</div>` : emptyHint(problem, t("heatmapEmptyHint", "Mark servers/routers as critical to view 30-day uptime heatmap.")));
  }

  byId("btn-refresh-history")?.addEventListener("click", fetchUptime);
  window.Z9StatsView.onDraw(renderUptimePanel);
  window.addEventListener("z9:tab", (e) => { if (e.detail === "stats") fetchUptime(); });
})();
