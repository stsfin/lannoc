/* Z9 Control Center — Latency, jitter and lost pings of each device, from the scans that run by themselves. */
(() => {
  "use strict";

  const { t, esc, nodeIp, moreRows } = window.LanMapCore;
  const { addBox, boxHead, get, fillOut, allNodes } = window.LanMapNocSuite;
  const PATH = "/api/noc/latency";
  const MAX_ROWS = 30;

  // The line of the answer times. A lost ping leaves a gap in it and a red mark at the bottom.
  function buildSparklineSvg(points) {
    const nums = points.filter((v) => v !== null);
    if (!nums.length) return `<span class="hint">${esc(t("noSamplesYet", "No samples yet"))}</span>`;
    const w = 180, h = 36, pad = 3;
    const min = Math.min(...nums), span = Math.max(0.5, Math.max(...nums) - min);
    const x = (i) => (pad + (i / Math.max(1, points.length - 1)) * (w - pad * 2)).toFixed(1);
    const y = (v) => (h - pad - ((v - min) / span) * (h - pad * 2)).toFixed(1);
    const lines = [[]];
    points.forEach((v, i) => (v === null ? lines.push([]) : lines[lines.length - 1].push(`${x(i)},${y(v)}`)));
    const drawn = lines.filter((l) => l.length).map((l) => (l.length > 1
      ? `<polyline fill="none" stroke="var(--accent)" stroke-width="1.8" points="${l.join(" ")}" />`
      : `<circle cx="${l[0].split(",")[0]}" cy="${l[0].split(",")[1]}" r="1.6" fill="var(--accent)" />`));
    const lost = points.map((v, i) => (v === null ? `<line x1="${x(i)}" x2="${x(i)}" y1="${h - 9}" y2="${h}" stroke="var(--red)" stroke-width="2" />` : ""));
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" style="vertical-align:middle">${drawn.join("")}${lost.join("")}</svg>`;
  }

  function tableHtml(sums) {
    const names = Object.fromEntries(allNodes().map((n) => [nodeIp(n), n.label || n.id]));
    const rows = Object.entries(sums);
    if (!rows.length) return `<span class="hint">${esc(t("noLatencyHistory", "Latency history will appear after live scans run."))}</span>`;
    return `<table class="nocp-table"><thead><tr><th>${esc(t("colDevice", "Device"))}</th><th>IP</th><th>${esc(t("colSparkline", "Sparkline"))}</th><th>${esc(t("colAvgJitterLoss", "Avg / Jitter / Loss"))}</th></tr></thead><tbody>${
      rows.slice(0, MAX_ROWS).map(([ip, s]) => `<tr><td>${esc(names[ip] || ip)}</td><td>${esc(ip)}</td><td>${buildSparklineSvg(s.points || [])}</td><td>${s.avgMs ?? "—"} ms / ${s.jitterMs ?? "—"} ms / ${s.lossPct ?? "—"}%</td></tr>`).join("")
    }</tbody></table>${moreRows(rows.length, MAX_ROWS)}`;
  }

  function draw(box) {
    box.innerHTML = `
      ${boxHead("activity", t("latencySparklinesTitle", "Latency, Jitter & Packet-Loss Sparklines"), t("latencySparklinesDesc", "Rolling ping RTT, jitter, and packet-loss trends recorded automatically from background LAN scans."))}
      <div id="nocp-lat-list"></div>
    `;
    fillOut(box.querySelector("#nocp-lat-list"), async () => tableHtml((await get(PATH)).summaries || {}));
  }

  addBox("ports", 20, draw);
})();
