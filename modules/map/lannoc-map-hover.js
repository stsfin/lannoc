/* Z9 Control Center — Heat lines, and the boxes that appear when the mouse is on a device or a link of the map. */
(() => {
  "use strict";

  const { t, esc, ico } = window.LanMapCore;

  function ensureStyles() {
    if (document.getElementById("lannoc-map-hover-css")) return;
    const st = document.createElement("style");
    st.id = "lannoc-map-hover-css";
    st.textContent = `
      .v28-hover-tip { position: fixed; z-index: 2500; pointer-events: none; min-width: 210px; max-width: 280px; padding: 9px 11px; border-radius: 10px; background: var(--panel, #0f172a); backdrop-filter: blur(10px); border: 1px solid rgba(56,189,248,0.55); box-shadow: 0 14px 34px rgba(0,0,0,0.72); color: var(--text, #f8fafc); font-size: 11.5px; display: none; }
      .v28-hover-tip.show { display: block; }
      .v28-bar-row { display: grid; grid-template-columns: 44px 1fr 38px; align-items: center; gap: 6px; margin-top: 4px; font-size: 10.5px; }
      .v28-bar-track { height: 5px; border-radius: 999px; background: rgba(148,163,184,0.22); overflow: hidden; }
      .v28-bar-fill { height: 100%; border-radius: 999px; }
    `;
    document.head.appendChild(st);
  }

  let heatLinesOn = false;
  try { heatLinesOn = localStorage.getItem("lanmap_v28_heatlines_v1") === "true"; } catch (_) {}

  function initHeatLinesToggle() {
    const btn = document.getElementById("btn-heat-lines");
    if (!btn) return;
    btn.title = t(
      "v78HeatLinesTip",
      "Heat Lines — Wired: Green <5ms, Blue 5–24ms, Amber 25–79ms, Orange ≥80ms. Wireless: Green <30ms, Blue 30–149ms, Amber 150–499ms, Orange ≥500ms. Red dashed = Offline."
    );
    if (btn.dataset.v28Bound) return;
    btn.dataset.v28Bound = "1";
    btn.classList.toggle("active", heatLinesOn);
    btn.addEventListener("click", () => {
      heatLinesOn = !heatLinesOn;
      try { localStorage.setItem("lanmap_v28_heatlines_v1", String(heatLinesOn)); } catch (_) {}
      btn.classList.toggle("active", heatLinesOn);
      window.LanMapApp?.render?.();
    });
  }

  function getNodeLatencyMs(node) {
    if (!node) return null;
    if (node.pingMs != null && Number.isFinite(Number(node.pingMs))) return Number(node.pingMs);
    if (node.latencyMs != null && Number.isFinite(Number(node.latencyMs))) return Number(node.latencyMs);
    if (node.rttMs != null && Number.isFinite(Number(node.rttMs))) return Number(node.rttMs);
    if (Array.isArray(node.services)) {
      const lats = node.services
        .filter((s) => s && s.ok && s.latencyMs != null && Number.isFinite(Number(s.latencyMs)))
        .map((s) => Number(s.latencyMs));
      if (lats.length) return Math.min(...lats);
    }
    return null;
  }

  function getInferredSwitchLatencyMs(node) {
    if (!node) return null;
    const direct = getNodeLatencyMs(node);
    if (direct !== null) return direct;
    // Unmanaged switch / L2 device without an IP: infer from fastest online connected neighbor
    const hasIp = (Array.isArray(node.ips) && node.ips.length > 0) || Boolean(node.ip);
    if (hasIp) return null;
    const data = window.LanMapApp?.getData?.();
    if (!data || !Array.isArray(data.links) || !Array.isArray(data.nodes)) return null;
    const byId = new Map(data.nodes.map((n) => [n.id, n]));
    const neighborLats = [];
    for (const l of data.links) {
      let other = null;
      if (l.from === node.id) other = byId.get(l.to);
      else if (l.to === node.id) other = byId.get(l.from);
      if (!other || other.online === false) continue;
      const ol = getNodeLatencyMs(other);
      if (ol !== null) neighborLats.push(ol);
    }
    return neighborLats.length ? Math.min(...neighborLats) : null;
  }

  // Nobody pings a device behind a smart-home hub, and the ping of the hub says nothing about its radio link.
  const isHubChild = (n) => Boolean(n && (n.dirigeraId || n.hueId || n.homeyId || n.haEntityId));

  /** The slower end of a link, or null when that is not known. */
  function getLinkLatencyMs(a, b) {
    if ([a, b].some((n) => isHubChild(n) && getNodeLatencyMs(n) === null)) return null;
    const vals = [getInferredSwitchLatencyMs(a), getInferredSwitchLatencyMs(b)].filter((v) => v !== null);
    return vals.length ? Math.max(...vals) : null;
  }

  function getHeatLinkSuffix(link, a, b) {
    if (!heatLinesOn) return "";
    if (a?.online === false || b?.online === false) {
      return `(${t("offlineWord", "Offline")})`;
    }
    const maxLat = getLinkLatencyMs(a, b);
    if (maxLat === null) return "";
    return `(${maxLat < 1 ? "<1" : Math.round(maxLat)}ms)`;
  }

  const LINK_TYPE_NAMES = {
    wan: "WAN / ISP",
    "10gbe": "10GbE",
    optical: "10G Optical / SFP+",
    "2.5gbe": "2.5GbE",
    ethernet: "1GbE Ethernet",
    lan: "1GbE Ethernet",
    poe: "PoE Ethernet",
    virtual: "VM / Virtual Bridge",
    vm: "VM / Virtual Bridge",
    backhaul: "Mesh Backhaul",
    wifi: "Wi-Fi",
    zigbee: "Zigbee / Matter",
    matter: "Zigbee / Matter",
    "s2s-vpn": "Site-to-Site VPN",
    vpn: "Site-to-Site VPN",
    inferred: "Inferred (Unverified)",
  };

  function getHeatMeta(link, a, b) {
    const offline = a?.online === false || b?.online === false;
    const isWireless = link?.type === "wifi" || link?.type === "zigbee" || link?.type === "matter";
    const tBlue = isWireless ? 30 : 5;
    const tAmber = isWireless ? 150 : 25;
    const tOrange = isWireless ? 500 : 80;
    if (offline) {
      return { offline: true, isWireless, tBlue, tAmber, tOrange, maxLat: null, color: "#ef4444", label: t("offlineWord", "Offline") };
    }
    const maxLat = getLinkLatencyMs(a, b);
    if (maxLat === null) {
      return { offline: false, isWireless, tBlue, tAmber, tOrange, maxLat, color: "#94a3b8", label: t("noDataShort", "no data") };
    }
    let color = "#22c55e";
    let label = t("v78HeatFast", "Fast");
    if (maxLat >= tOrange) { color = "#f97316"; label = t("v78HeatHigh", "High latency"); }
    else if (maxLat >= tAmber) { color = "#f59e0b"; label = t("v78HeatElevated", "Elevated latency"); }
    else if (maxLat >= tBlue) { color = "#38bdf8"; label = t("v78HeatNormal", "Normal"); }
    return { offline: false, isWireless, tBlue, tAmber, tOrange, maxLat, color, label };
  }

  function styleHeatLink(path, link, a, b, isSel, baseStyle, tp) {
    if (!heatLinesOn || isSel || !path) return;
    const hm = getHeatMeta(link, a, b);
    if (hm.offline) {
      path.setAttribute("stroke", "#ef4444");
      path.setAttribute("stroke-width", "2.6");
      path.setAttribute("stroke-dasharray", "6 4");
      path.setAttribute("stroke-opacity", "0.85");
      return;
    }
    if (hm.maxLat === null && !tp) return;  // nothing measured: the link keeps its own colour
    const mbps = tp ? (Number(tp.rxMbps || 0) + Number(tp.txMbps || 0)) : 0;
    // Scale stroke width smoothly with throughput (2.2px .. 6px)
    const baseW = Number(baseStyle?.width || 2.2);
    const heatW = mbps > 0 ? Math.min(6.2, Math.max(baseW + 0.6, 2.2 + Math.log10(mbps + 1) * 1.6)) : (hm.maxLat >= hm.tAmber ? baseW + 1.0 : baseW + 0.4);
    path.setAttribute("stroke", hm.color);
    path.setAttribute("stroke-width", heatW.toFixed(1));
    path.setAttribute("stroke-opacity", "0.95");
  }

  function bindLinkHoverTooltip(hitEl, link, a, b, baseStyle, tp) {
    if (!hitEl || !link) return;
    hitEl.addEventListener("mouseenter", (e) => {
      const tip = ensureHoverTip();
      const name = LINK_TYPE_NAMES[link.type] || link.type || "";
      const typeName = name && t(`ui.textMap.${name}`, name);
      const fromLbl = a?.label || link.from || "?";
      const toLbl = b?.label || link.to || "?";
      const swatch = (col, dashed) =>
        `<span style="display:inline-block;width:14px;height:0;border-top:2.5px ${dashed ? "dashed" : "solid"} ${col};vertical-align:middle;flex-shrink:0"></span>`;
      let rows = "";
      if (link._noTelemetry || ((link.type === "zigbee" || link.type === "matter") && getLinkLatencyMs(a, b) === null)) {
        const col = baseStyle?.color || (link.type === "matter" ? "#2dd4bf" : "#c084fc");
        rows += `<div style="display:flex;align-items:center;gap:6px;margin-top:5px;font-size:11px">${swatch(col, true)}<span style="color:var(--muted,#94a3b8)">${esc(t("v78ZigbeeNoData", "Zigbee / Matter — no live link data available"))}</span></div>`;
      } else if (heatLinesOn) {
        const hm = getHeatMeta(link, a, b);
        const latStr = hm.offline || hm.maxLat === null ? "" : ` (${hm.maxLat < 1 ? "<1" : Math.round(hm.maxLat)} ms)`;
        rows += `<div style="display:flex;align-items:center;gap:6px;margin-top:5px;font-size:11px">${swatch(hm.color, hm.offline || hm.isWireless)}<b style="color:${hm.color}">${esc(hm.label)}${esc(latStr)}</b></div>`;
        rows += `<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:5px;padding-top:4px;border-top:1px solid rgba(148,163,184,0.18);font-size:9.5px;color:var(--muted,#94a3b8)">` +
          `<span style="display:inline-flex;align-items:center;gap:3px"><span style="width:6px;height:6px;border-radius:50%;background:#22c55e"></span>&lt;${hm.tBlue}ms</span>` +
          `<span style="display:inline-flex;align-items:center;gap:3px"><span style="width:6px;height:6px;border-radius:50%;background:#38bdf8"></span>${hm.tBlue}–${hm.tAmber - 1}ms</span>` +
          `<span style="display:inline-flex;align-items:center;gap:3px"><span style="width:6px;height:6px;border-radius:50%;background:#f59e0b"></span>${hm.tAmber}–${hm.tOrange - 1}ms</span>` +
          `<span style="display:inline-flex;align-items:center;gap:3px"><span style="width:6px;height:6px;border-radius:50%;background:#f97316"></span>≥${hm.tOrange}ms</span>` +
          `<span style="display:inline-flex;align-items:center;gap:3px"><span style="width:6px;height:6px;border-radius:50%;background:#ef4444"></span>${esc(t("offlineWord", "Offline"))}</span>` +
          `</div>`;
      } else {
        const col = baseStyle?.color || "#64748b";
        const dashed = !link.confirmed || link.type === "wifi" || link.type === "zigbee";
        rows += `<div style="display:flex;align-items:center;gap:6px;margin-top:5px;font-size:11px">${swatch(col, dashed)}<span>${esc(typeName)}</span>${link.label ? `<span style="color:var(--muted,#94a3b8)">· ${esc(link.label)}</span>` : ""}</div>`;
      }
      if (tp) {
        const fmt = (v) => v >= 100 ? Math.round(v) : Number(v || 0).toFixed(1);
        rows += `<div style="margin-top:4px;font-size:10.5px;color:var(--accent);font-family:ui-monospace,monospace">↓${fmt(tp.rxMbps)} ↑${fmt(tp.txMbps)} Mbps</div>`;
      }
      tip.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;font-weight:700;font-size:11.5px">
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(fromLbl)} → ${esc(toLbl)}</span>
          <small style="color:var(--muted,#94a3b8);font-weight:500;flex-shrink:0">${esc(typeName)}</small>
        </div>
        ${rows}
      `;
      tip.classList.add("show");
      positionHoverTip(e);
    });
    hitEl.addEventListener("mousemove", positionHoverTip);
    hitEl.addEventListener("mousedown", () => {
      if (hoverTipEl) hoverTipEl.classList.remove("show");
    });
    hitEl.addEventListener("mouseleave", () => {
      if (hoverTipEl) hoverTipEl.classList.remove("show");
    });
  }

  let hoverTipEl = null;
  function ensureHoverTip() {
    if (hoverTipEl) return hoverTipEl;
    ensureStyles();
    hoverTipEl = document.createElement("div");
    hoverTipEl.id = "v28-hover-tip";
    hoverTipEl.className = "v28-hover-tip";
    document.body.appendChild(hoverTipEl);
    return hoverTipEl;
  }

  function barRow(label, pct, unitVal) {
    const p = Math.max(0, Math.min(100, Number(pct) || 0));
    const col = p >= 85 ? "#ef4444" : p >= 65 ? "#f59e0b" : "#38bdf8";
    return `<div class="v28-bar-row"><span style="color:#94a3b8">${esc(label)}</span><div class="v28-bar-track"><div class="v28-bar-fill" style="width:${p.toFixed(0)}%;background:${col}"></div></div><span style="text-align:right;font-family:ui-monospace,monospace">${esc(unitVal)}</span></div>`;
  }

  function bindNodeHoverTooltip(g, node) {
    if (!g || !node) return;
    g.addEventListener("mouseenter", (e) => {
      const m = (node.metrics && typeof node.metrics === "object") ? node.metrics : {};
      const ip = (node.ips && node.ips[0]) || node.ip || "";
      const svcs = Array.isArray(node.services) ? node.services : [];
      const lat = getNodeLatencyMs(node);
      const dnsCli = window.LanMapDnsBlockers.clientStats(ip);
      const tip = ensureHoverTip();
      const cpu = m.cpuPct ?? m.cpu;
      const load1 = m.cpuLoad1;
      const ram = m.memPct ?? m.ramPct ?? m.memoryPct;
      const disk = m.diskPct ?? m.disk;
      const temp = m.tempC ?? m.temperatureC;

      const ico = (name) => (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(name, 12, false) : "");
      const metaParts = [node.room, node.vendor || node.category, node.mac].filter(Boolean);
      let rows = metaParts.length ? `<div style="color:var(--muted,#94a3b8);font-size:10.5px;margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(metaParts.slice(0, 2).join(" · "))}</div>` : "";
      if (lat !== undefined && lat !== null) {
        const lCol = Number(lat) >= 80 ? "var(--red)" : Number(lat) >= 25 ? "var(--amber)" : "var(--green)";
        rows += `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:4px;font-size:11px"><span style="color:var(--muted,#94a3b8);display:inline-flex;align-items:center">${ico("wifi")}${esc(t("v30BtnPing", "Ping"))}</span><b style="color:${lCol}">${Number(lat).toFixed(1)} ms</b></div>`;
      }
      if (svcs.length) {
        const upCnt = svcs.filter((s) => s && (s.ok || s.up)).length;
        rows += `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:3px;font-size:11px"><span style="color:var(--muted,#94a3b8);display:inline-flex;align-items:center">${ico("services")}${esc(t("tabServices", "Services"))}</span><b style="color:${upCnt === svcs.length ? "var(--green)" : "var(--amber)"}">${upCnt}/${svcs.length}</b></div>`;
      }
      if (cpu !== undefined && cpu !== null) rows += barRow("CPU", cpu, `${Math.round(cpu)}%`);
      else if (load1 !== undefined && load1 !== null) rows += `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:3px;font-size:11px"><span style="color:var(--muted,#94a3b8);display:inline-flex;align-items:center">${ico("cpu")}${esc(t("v56LoadLbl", "Load"))}</span><b>${Number(load1).toFixed(2)}</b></div>`;
      if (ram !== undefined && ram !== null) rows += barRow(t("v56RamLbl", "RAM"), ram, `${Math.round(ram)}%`);
      if (disk !== undefined && disk !== null) rows += barRow(t("v75Disk", "Disk"), disk, `${Math.round(disk)}%`);
      if (temp !== undefined && temp !== null) rows += barRow(t("tempWord", "Temp"), Math.min(100, Number(temp)), `${Math.round(temp)}°C`);
      if (dnsCli) {
        rows += `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:4px;font-size:11px"><span style="color:var(--muted,#94a3b8);display:inline-flex;align-items:center">${ico("shield")}DNS</span><b>${Number(dnsCli.queries).toLocaleString()} q</b></div>`;
      }
      rows += window.LanMapPrusa?.hoverHtml?.(node) || "";
      const dotCol = node.online === false ? "#ef4444" : node.online === true ? "#22c55e" : "#94a3b8";
      tip.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;font-weight:700">
          <span style="display:inline-flex;align-items:center;gap:6px"><span style="width:8px;height:8px;border-radius:50%;background:${dotCol};flex-shrink:0"></span>${esc(node.label || node.id)}</span>
          ${ip ? `<small style="color:var(--muted,#94a3b8);font-family:ui-monospace,monospace;font-weight:500">${esc(ip)}</small>` : ""}
        </div>
        ${rows}
      `;
      tip.classList.add("show");
      positionHoverTip(e);
    });
    g.addEventListener("mousemove", positionHoverTip);
    g.addEventListener("mousedown", () => {
      if (hoverTipEl) hoverTipEl.classList.remove("show");
    });
    g.addEventListener("mouseleave", () => {
      if (hoverTipEl) hoverTipEl.classList.remove("show");
    });
  }

  function positionHoverTip(e) {
    if (!hoverTipEl || !hoverTipEl.classList.contains("show")) return;
    const pad = 14;
    let left = e.clientX + pad;
    let top = e.clientY + pad;
    const rect = hoverTipEl.getBoundingClientRect();
    if (left + rect.width > window.innerWidth - 8) left = Math.max(8, e.clientX - rect.width - pad);
    if (top + rect.height > window.innerHeight - 8) top = Math.max(8, e.clientY - rect.height - pad);
    hoverTipEl.style.left = `${left}px`;
    hoverTipEl.style.top = `${top}px`;
  }

  window.LanMapHover = { styleHeatLink, getHeatLinkSuffix, bindNodeHoverTooltip, bindLinkHoverTooltip };

  function boot() {
    ensureStyles();
    initHeatLinesToggle();
    window.addEventListener("lanmap:langchange", initHeatLinesToggle);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  else setTimeout(boot, 220);
})();
