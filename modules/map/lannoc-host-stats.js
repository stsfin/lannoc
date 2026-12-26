/* Z9 Control Center — The TrueNAS, Windows Server and Sagemcom cards on Stats. */
(() => {
  "use strict";

  const { t, esc, setHtml } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  function renderHostStatsWidgets() {
    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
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
        const freeW = t("ui.freeLower", "free");
        const usedW = t("ui.usedWord", "used");
        const loadW = t("ui.loadWord", "Load");
        setHtml(tnBody, tnNodes.map(n => {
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
          return `<div style="margin-bottom:6px"><b>${esc(n.label)}</b> <span class="hint">${m.cpuLoad1 != null ? `${esc(loadW)} ${esc(m.cpuLoad1)}` : ""}${m.tempC != null ? ` · ${esc(m.tempC)}°C` : ""}</span>${poolsHtml}</div>`;
        }).join(""));
      }
    }
    const winBody = byId("stats-windows-body");
    if (winBody) {
      const winNodes = nodes.filter(n => n?.metrics?.osKind === "windows" || (Array.isArray(n?.metrics?.disks) && n.metrics.disks.length));
      if (winNodes.length) {
        const freeW = t("ui.freeLower", "free");
        setHtml(winBody, winNodes.map(n => {
          const m = n.metrics || {};
          const dHtml = (m.disks || []).map(d => `<span class="mac-pill ok" style="font-size:10px">${esc(d.drive)} ${esc(d.usedPct)}% (${esc(d.freeGb)}G ${esc(freeW)})</span>`).join(" ");
          return `<div style="margin-bottom:6px"><div class="kv-row" style="font-size:11px"><b>${esc(n.label)}</b><span>CPU ${esc(m.cpuPct ?? "—")}% · RAM ${esc(m.memPct ?? "—")}%</span></div><div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:3px">${dHtml}</div></div>`;
        }).join(""));
      }
    }
    const sagBody = byId("stats-sagemcom-body");
    if (sagBody) {
      const modem = nodes.find(n => n?.sagemcom && typeof n.sagemcom === "object");
      if (modem) {
        const sg = modem.sagemcom;
        const upH = sg.uptimeSec ? `${Math.floor(sg.uptimeSec / 3600)}h ${Math.floor((sg.uptimeSec % 3600) / 60)}m` : "—";
        const snrCol = sg.avgDsSnrDb != null && sg.avgDsSnrDb >= 35 ? "var(--green)" : "var(--amber)";
        setHtml(sagBody, `
          <div class="kv-row" style="font-size:11.5px"><span>${esc(t("ui.modelFw", "Model / FW"))}</span><span><b>${esc(sg.model || "FAST3896")}</b>${sg.firmwareVersion ? ` · ${esc(sg.firmwareVersion)}` : ""}</span></div>
          <div class="kv-row" style="font-size:11.5px"><span>${esc(t("ui.uptimeWord", "Uptime"))}</span><span>${esc(upH)}</span></div>
          <div class="kv-row" style="font-size:11.5px"><span>${esc(t("ui.downstreamWord", "Downstream"))} (${esc(sg.dsCount || 0)} ${esc(t("ui.chUnit", "ch"))})</span><span style="color:${snrCol};font-weight:600">${esc(sg.avgDsPowerDbmv ?? "—")} dBmV · ${esc(sg.avgDsSnrDb ?? "—")} dB SNR</span></div>
          <div class="kv-row" style="font-size:11.5px"><span>${esc(t("ui.upstreamWord", "Upstream"))} (${esc(sg.usCount || 0)} ${esc(t("ui.chUnit", "ch"))})</span><span>${esc(sg.avgUsPowerDbmv ?? "—")} dBmV</span></div>
          <div class="kv-row" style="font-size:11.5px"><span>${esc(t("ui.uncorrectablesWord", "Uncorrectables"))}</span><span style="color:${(sg.uncorrectables || 0) > 0 ? "var(--amber)" : "var(--green)"}">${esc(sg.uncorrectables ?? 0)}</span></div>
        `);
      }
    }
  }

  window.LanMapStatsView.onDraw(renderHostStatsWidgets);
})();
