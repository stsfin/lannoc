/* Z9 Control Center — The small signs on a device card of the map: critical, away, services, static address, port forwards and load. */
(() => {
  "use strict";

  const { t, fmtNum } = window.LanMapCore;

  const SVG_NS = "http://www.w3.org/2000/svg";

  function createSvgPill(x, y, text, strokeColor, textColor, tooltipText) {
    const g = document.createElementNS(SVG_NS, "g");
    g.style.pointerEvents = "none";
    const width = Math.min(82, Math.max(18, Math.round(text.length * 5.2 + 9)));
    const height = 12;

    const rect = document.createElementNS(SVG_NS, "rect");
    rect.setAttribute("x", x);
    rect.setAttribute("y", y);
    rect.setAttribute("width", width);
    rect.setAttribute("height", height);
    rect.setAttribute("rx", 6);
    rect.setAttribute("fill", "var(--card-fill, #1c1c21)");
    rect.setAttribute("stroke", strokeColor);
    rect.setAttribute("stroke-width", "1");

    const lbl = document.createElementNS(SVG_NS, "text");
    lbl.setAttribute("x", x + width / 2);
    lbl.setAttribute("y", y + 8.8);
    lbl.setAttribute("text-anchor", "middle");
    lbl.setAttribute("font-size", "8");
    lbl.setAttribute("font-weight", "700");
    lbl.setAttribute("fill", textColor);
    lbl.textContent = text;

    if (tooltipText) {
      const tip = document.createElementNS(SVG_NS, "title");
      tip.textContent = tooltipText;
      g.appendChild(tip);
    }
    g.appendChild(rect);
    g.appendChild(lbl);
    return { el: g, width };
  }

  function summarizeNodeMetricsBadge(m) {
    if (!m || typeof m !== "object") return null;
    if (m.printerState) {
      const prog = typeof m.jobProgress === "number" ? `${Math.round(m.jobProgress)}%` : String(m.printerState).slice(0, 8);
      return {
        text: `🖨 ${prog}`,
        stroke: "#38bdf8",
        fill: "var(--accent, #7dd3fc)",
        tip: [
          `${t("ui.printerWord", "Printer:")} ${m.printerState}`,
          m.jobProgress != null ? `${t("ui.jobWord", "Job:")} ${fmtNum(m.jobProgress, 1)}%` : "",
          m.nozzleTemp != null ? `${t("ui.nozzleWord", "Nozzle:")} ${fmtNum(m.nozzleTemp, 1)}°C` : "",
          m.bedTemp != null ? `${t("ui.bedWord", "Bed:")} ${fmtNum(m.bedTemp, 1)}°C` : ""
        ].filter(Boolean).join(" · ")
      };
    }
    if (Array.isArray(m.pools) && m.pools.length) {
      const okCount = m.pools.filter(p => p && p.healthy !== false && String(p.status || "").toUpperCase() === "ONLINE").length;
      const allOk = okCount === m.pools.length;
      return {
        text: `💾 ${okCount}/${m.pools.length}`,
        stroke: allOk ? "#22c55e" : "#f59e0b",
        fill: allOk ? "var(--green, #4ade80)" : "var(--amber, #fbbf24)",
        tip: m.pools.map(p => `${p.name}: ${p.status || (p.healthy ? t("ui.onlineUpper", "ONLINE") : t("ui.warnUpper", "WARN"))}`).join("\n")
      };
    }
    const parts = [];
    if (typeof m.tempC === "number") parts.push(`${Math.round(m.tempC)}°C`);
    if (typeof m.cpuPct === "number") parts.push(`${Math.round(m.cpuPct)}%`);
    else if (typeof m.cpuLoad1 === "number") parts.push(`L${Number(m.cpuLoad1).toFixed(1)}`);
    else if (typeof m.memPct === "number") parts.push(`${Math.round(m.memPct)}%`);
    if (!parts.length) return null;
    return {
      text: parts.join(" · "),
      stroke: typeof m.tempC === "number" && m.tempC >= 75 ? "#ef4444" : "#a78bfa",
      fill: typeof m.tempC === "number" && m.tempC >= 75 ? "var(--red, #fca5a5)" : "var(--purple, #c4b5fd)",
      tip: [
        m.cpuPct != null ? `CPU: ${fmtNum(m.cpuPct, 0)}%` : "",
        m.cpuLoad1 != null ? `${t("ui.load1mShort", "Load 1m:")} ${fmtNum(m.cpuLoad1, 2)}` : "",
        m.memPct != null ? `${t("ui.ramShort", "RAM:")} ${fmtNum(m.memPct, 0)}%` : "",
        m.diskPct != null ? `${m.osKind === "windows" ? "C:" : t("ui.diskRootShort", "Disk /:")} ${fmtNum(m.diskPct, 0)}%` : "",
        m.tempC != null ? `${t("ui.tempShort", "Temp:")} ${fmtNum(m.tempC, 1)}°C` : ""
      ].filter(Boolean).join(" · ")
    };
  }

  function renderNodeHealthBadge(node, gEl, cardW, cardH) {
    if (!node || !gEl) return;
    const onlineState = window.LanMapApp && typeof window.LanMapApp.getNodeOnlineState === "function" ? window.LanMapApp.getNodeOnlineState(node) : node.online;
    const hasStatus = typeof onlineState === "boolean";
    const w = Number(cardW) || 158;

    // Mobile device away badge (amber crescent/dot when mobileDevice is off-premises)
    if (node.mobileDevice && onlineState === false) {
      const badge = document.createElementNS(SVG_NS, "rect");
      badge.setAttribute("x", String(w - 50));
      badge.setAttribute("y", "3");
      badge.setAttribute("width", "34");
      badge.setAttribute("height", "13");
      badge.setAttribute("rx", "6");
      badge.setAttribute("fill", "#1e293b");
      badge.setAttribute("stroke", "#38bdf8");
      badge.setAttribute("stroke-width", "0.9");
      badge.style.pointerEvents = "none";
      const lbl = document.createElementNS(SVG_NS, "text");
      lbl.setAttribute("x", String(w - 33));
      lbl.setAttribute("y", "12");
      lbl.setAttribute("text-anchor", "middle");
      lbl.setAttribute("fill", "#7dd3fc");
      lbl.setAttribute("font-size", "8");
      lbl.setAttribute("font-weight", "700");
      lbl.style.pointerEvents = "none";
      lbl.textContent = t("ui.mobileAwayBadge", "Away");
      const tip = document.createElementNS(SVG_NS, "title");
      const seenStr = node.lastSeen ? ` (${window.LanMapI18n?.formatDateTime?.(node.lastSeen) || node.lastSeen})` : "";
      tip.textContent = t("ui.mobileAwayTip", "Mobile device away from premises") + seenStr;
      badge.appendChild(tip);
      gEl.appendChild(badge);
      gEl.appendChild(lbl);
    }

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
      const star = document.createElementNS(SVG_NS, "polygon");
      star.setAttribute("points", pts.join(" "));
      star.setAttribute("fill", "#fbbf24");
      star.setAttribute("stroke", "#92400e");
      star.setAttribute("stroke-width", "0.7");
      star.style.pointerEvents = "none";
      const tip = document.createElementNS(SVG_NS, "title");
      tip.textContent = t("ui.criticalDevTip", "Critical device (alerts if offline)");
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

    const pillG = document.createElementNS(SVG_NS, "g");
    pillG.classList.add("svc-pill-svg");
    pillG.style.pointerEvents = "none";

    const bg = document.createElementNS(SVG_NS, "rect");
    bg.setAttribute("x", pillX);
    bg.setAttribute("y", pillY);
    bg.setAttribute("width", pillW);
    bg.setAttribute("height", pillH);
    bg.setAttribute("rx", 6.5);
    bg.setAttribute("fill", "var(--card-fill, #1c1c21)");
    bg.setAttribute("stroke", strokeCol);
    bg.setAttribute("stroke-width", "1.1");

    const txt = document.createElementNS(SVG_NS, "text");
    txt.setAttribute("x", pillX + pillW / 2);
    txt.setAttribute("y", pillY + 9.2);
    txt.setAttribute("text-anchor", "middle");
    txt.setAttribute("font-size", "8.2");
    txt.setAttribute("font-weight", "700");
    txt.setAttribute("fill", textCol);
    txt.textContent = labelText;

    const tip = document.createElementNS(SVG_NS, "title");
    tip.textContent = services.map(s => {
      const st = s.ok ? (s.statusCode ? `HTTP ${s.statusCode}` : t("ui.svcUpWord", "up")) : t("ui.svcDownWord", "down");
      const lat = s.latencyMs != null ? ` (${s.latencyMs}ms)` : "";
      return `${s.name || s.proto} :${s.port} — ${st}${lat}`;
    }).join("\n");

    pillG.appendChild(bg);
    pillG.appendChild(txt);
    pillG.appendChild(tip);
    gEl.appendChild(pillG);
  }

  function renderNodeProBadges(node, gEl, cardW, cardH) {
    if (!node || !gEl) return;
    if (window.LanMapLook?.isCompact?.() || Number(cardH) < 44) return;

    const routerMeta = window.LanMapDhcp.router();
    const isStatic = window.LanMapDhcp.isStatic(node, routerMeta) === true;
    const pfList = Array.isArray(node.portForwards) ? node.portForwards : [];
    const metricsPill = summarizeNodeMetricsBadge(node.metrics);

    if (!isStatic && !pfList.length && !metricsPill) return;

    const group = document.createElementNS(SVG_NS, "g");
    group.classList.add("pro-badges");
    group.style.pointerEvents = "none";

    // Top-left straddling border (x = 8..66), safely clear of online dot & svc-pill-svg
    let topX = 8;
    if (isStatic) {
      const p = createSvgPill(topX, -7, "📌", "#34d399", "#6ee7b7", t("ui.staticDhcpResTitle", "Static DHCP reservation"));
      group.appendChild(p.el);
      topX += p.width + 3;
    }
    if (pfList.length > 0 && topX < 52) {
      const label = pfList.length > 1 ? `🌍 ${pfList.length}` : t("ui.fwdBadge", "🌍 FWD");
      const ruleW = t("ui.ruleWord", "Rule");
      const tip = pfList.map(r => `${r.name || ruleW}: :${r.extPort} → :${r.intPort}/${r.proto || "TCP"}`).join("\n");
      const p = createSvgPill(topX, -7, label, "#38bdf8", "#7dd3fc", tip);
      group.appendChild(p.el);
    }

    // Bottom edge below y=50 text baseline (y = cardH - 3), never overlapping portStats or rssi
    if (metricsPill) {
      const h = Number(cardH) || 56;
      const p = createSvgPill(10, h - 3, metricsPill.text, metricsPill.stroke, metricsPill.fill, metricsPill.tip);
      group.appendChild(p.el);
    }

    gEl.appendChild(group);
  }

  window.LanMapCardBadges = { draw(node, gEl, cardW, cardH) {
    renderNodeHealthBadge(node, gEl, cardW, cardH);
    renderNodeProBadges(node, gEl, cardW, cardH);
  } };
})();
