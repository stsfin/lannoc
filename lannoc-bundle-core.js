/* Auto-generated LAN NOC domain bundle: lannoc-bundle-core.js (sources: lannoc-v24.js, lannoc-v25.js, lannoc-v26.js, lannoc-v28.js, lannoc-v29.js, lannoc-v33.js, lannoc-v35.js, lannoc-v38.js, lannoc-v39.js, lannoc-v40.js) */

/* === lannoc-v24.js === */
/* LAN NOC v2.4.0 UI Suite:
 * - Visual 19" & 10" Homelab Rack Elevation Designer (4U - 42U)
 * - Docker, Kubernetes & TrueNAS SCALE Apps Live Sub-Map Panel
 * - Nokia NSP RESTCONF & SR Linux Switch API Card
 * - Scheduled Wake-on-LAN & Power Groups
 * - iPerf3 LAN Throughput & Mesh Latency Matrix
 * - Unified SSL/TLS, Domain, Warranty & Firmware EOL Expiry Calendar
 * - Mobile PWA Service Worker, Pinch-to-Zoom / Pan Touch Gestures & Mobile Bottom Nav
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  function ensureStyles() {
    if (document.getElementById("lanmap-v24-css")) return;
    const st = document.createElement("style");
    st.id = "lanmap-v24-css";
    st.textContent = `
      .v24-card { margin-top: 16px; padding: 14px 16px; border-radius: 12px; background: var(--panel, #111827); border: 1px solid var(--border, #263248); }
      .v24-card input, .v24-card select, .v24-card textarea,
      .stats-chart-card input, .stats-chart-card select, .stats-chart-card textarea {
        background: var(--bg, #0b1120); color: var(--text, #e2e8f0);
        border: 1px solid var(--border, #334155); border-radius: 6px; padding: 4px 8px; font-size: 12px;
      }
      a.btn, a.btn:visited { color: var(--text, #e2e8f0) !important; text-decoration: none; }
      a.btn.primary, a.btn.primary:visited { color: #ffffff !important; }
      .v24-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; }
      .v24-head h3 { margin: 0; font-size: 14px; font-weight: 700; display: flex; align-items: center; gap: 6px; }
      .v24-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 8px; }
      .v24-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }
      .v24-rack-subtabs { max-width: 1280px; margin: 0 auto 14px; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 8px 12px; border-radius: 10px; background: var(--panel, #111827); border: 1px solid var(--border, #263248); }
      .v24-rack-subtabs-group { display: flex; gap: 6px; flex-wrap: wrap; }
      .v24-rack-subtab { padding: 6px 12px; border-radius: 8px; border: 1px solid var(--border, #334155); background: transparent; color: var(--text, #e2e8f0); font-size: 12px; font-weight: 600; cursor: pointer; transition: all 0.15s; }
      .v24-rack-subtab:hover { border-color: #38bdf8; color: #38bdf8; }
      .v24-rack-subtab.active { background: rgba(56,189,248,0.16); border-color: #38bdf8; color: #38bdf8; }
      #v24-rack-designer { max-width: 1280px; margin: 0 auto 16px; }
      .v24-power-bar { display: grid; grid-template-columns: repeat(auto-fit, minmax(145px, 1fr)); gap: 8px; margin: 10px 0 12px; padding: 10px 12px; border-radius: 10px; background:var(--panel2); border: 1px solid rgba(148,163,184,0.18); }
      .v24-power-stat { display: flex; flex-direction: column; gap: 2px; }
      .v24-power-stat .lbl { font-size: 10px; text-transform: uppercase; letter-spacing: 0.4px; color: var(--muted, #94a3b8); font-weight: 600; }
      .v24-power-stat .val { font-size: 14px; font-weight: 700; color: var(--text, #f8fafc); }
      .v24-rack-frame { margin: 12px auto; border: 4px solid #475569; border-radius: 10px; background: linear-gradient(180deg, #0b1120 0%, #090f1d 100%); padding: 8px 10px; box-shadow: inset 0 0 28px rgba(0,0,0,0.7), 0 8px 24px rgba(0,0,0,0.3); transition: max-width 0.2s; }
      .v24-rack-frame.w19 { max-width: 740px; }
      .v24-rack-frame.w10 { max-width: 440px; }
      .v24-rack-u { display: grid; grid-template-columns: 42px 1fr 16px; align-items: stretch; min-height: 30px; border-bottom: 1px dashed rgba(148,163,184,0.16); transition: background 0.12s; }
      .v24-rack-u.drag-over { background: rgba(56,189,248,0.18); outline: 1px dashed #38bdf8; }
      .v24-rack-u-num { font-size: 11px; color: #94a3b8; display: flex; align-items: center; justify-content: center; border-right: 2px solid #334155; font-family: ui-monospace, monospace; background: rgba(30,41,59,0.45); }
      .v24-rack-rail-r { border-left: 2px solid #334155; background: rgba(30,41,59,0.45); display: flex; align-items: center; justify-content: center; font-size: 8px; color: rgba(148,163,184,0.4); }
      .v24-rack-slot { padding: 5px 10px; border-radius: 5px; margin: 2px 5px; display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 12px; font-weight: 600; color: #f8fafc; cursor: grab; box-shadow: inset 0 1px 0 rgba(255,255,255,0.14), 0 2px 6px rgba(0,0,0,0.35); border: 1px solid rgba(255,255,255,0.12); }
      .v24-rack-slot:active { cursor: grabbing; }
      .v24-rack-slot-main { display: flex; align-items: center; gap: 8px; min-width: 0; overflow: hidden; }
      .v24-rack-led { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
      .v24-rack-led.up { background: #34d399; box-shadow: 0 0 7px #34d399; }
      .v24-rack-led.down { background: #f87171; box-shadow: 0 0 7px #f87171; }
      .v24-rack-led.none { background: #94a3b8; opacity: 0.65; }
      .v24-rack-jump { color: #f8fafc; text-decoration: none; cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .v24-rack-jump:hover { text-decoration: underline; }
      .v24-rack-empty { font-size: 11px; color: rgba(148,163,184,0.38); padding: 4px 10px; display: flex; align-items: center; justify-content: space-between; cursor: pointer; }
      .v24-rack-empty:hover { background: rgba(56,189,248,0.08); color: #38bdf8; }
      .v24-pill { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; border: 1px solid var(--border, #334155); }
      .v24-pill.ok { color: #34d399; border-color: rgba(52,211,153,0.4); background: rgba(52,211,153,0.1); }
      .v24-pill.warn { color: #fbbf24; border-color: rgba(251,191,36,0.4); background: rgba(251,191,36,0.1); }
      .v24-pill.err { color: #f87171; border-color: rgba(248,113,113,0.4); background: rgba(248,113,113,0.1); }
      .v24-table { width: 100%; border-collapse: collapse; font-size: 12px; }
      .v24-table th, .v24-table td { text-align: left; padding: 6px 8px; border-bottom: 1px solid rgba(148,163,184,0.14); }
      .v24-table th { color: var(--muted, #94a3b8); font-size: 11px; text-transform: uppercase; }
      .v24-prog-wrap { margin-bottom: 12px; padding: 10px 14px; border-radius: 10px; background: var(--panel, #111827); border: 1px solid rgba(56,189,248,0.45); display: flex; flex-direction: column; gap: 7px; }
      .v24-prog-wrap.ok { border-color: rgba(52,211,153,0.5); }
      .v24-prog-wrap.err { border-color: rgba(248,113,113,0.5); }
      .v24-prog-meta { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: 12px; font-weight: 600; }
      .v24-prog-track { height: 7px; border-radius: 999px; background: rgba(148,163,184,0.18); overflow: hidden; position: relative; }
      .v24-prog-fill { height: 100%; width: 15%; border-radius: 999px; background: linear-gradient(90deg, #0284c7, #38bdf8, #22d3ee); transition: width 0.25s ease; }
      .v24-prog-wrap.running .v24-prog-fill { background-size: 200% 100%; animation: v24-shimmer 1.1s linear infinite; }
      .v24-prog-wrap.ok .v24-prog-fill { background: linear-gradient(90deg, #059669, #34d399); }
      .v24-prog-wrap.err .v24-prog-fill { background: linear-gradient(90deg, #dc2626, #f87171); }
      @keyframes v24-shimmer { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
      @keyframes v24-spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
      .v24-spin { display: inline-block; animation: v24-spin 0.8s linear infinite; }
      .v24-mobile-nav { display: none; }
      @media (max-width: 768px) {
        .v24-mobile-nav {
          position: fixed; bottom: 0; left: 0; right: 0; z-index: 1400;
          display: flex; justify-content: space-around; align-items: center;
          background: var(--panel, #0f172a); border-top: 1px solid var(--border, #334155);
          padding: 6px 4px env(safe-area-inset-bottom, 6px);
        }
        .v24-mobile-nav button {
          background: transparent; border: none; color: var(--muted, #94a3b8);
          font-size: 11px; display: flex; flex-direction: column; align-items: center; gap: 2px;
          padding: 4px 8px; border-radius: 8px; cursor: pointer;
        }
        .v24-mobile-nav button.active { color: #38bdf8; background: rgba(56,189,248,0.12); }
      }
    `;
    document.head.appendChild(st);
  }

  // -------------------------------------------------------------------------
  // 1. PWA Registration, Touch Pinch-Zoom/Pan & Mobile Bottom Navigation
  // -------------------------------------------------------------------------
  function initPwaAndMobile() {
    try {
      if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
        navigator.serviceWorker.register("/sw.js").catch(() => {});
      }
    } catch (_) {}

    // Pinch-to-zoom & two-finger pan on #canvas-wrap
    const wrap = document.getElementById("canvas-wrap");
    if (wrap && !wrap.dataset.v24TouchBound) {
      wrap.dataset.v24TouchBound = "1";
      let pinchDist = 0;
      let lastMid = null;
      const dist = (a, b) => Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
      wrap.addEventListener("touchstart", (e) => {
        if (e.touches.length === 2) {
          pinchDist = dist(e.touches[0], e.touches[1]);
          lastMid = { x: (e.touches[0].clientX + e.touches[1].clientX) / 2, y: (e.touches[0].clientY + e.touches[1].clientY) / 2 };
        }
      }, { passive: true });
      wrap.addEventListener("touchmove", (e) => {
        if (e.touches.length === 2 && pinchDist > 0 && window.LanMapApp?.getView && window.LanMapApp?.setView) {
          e.preventDefault();
          const curDist = dist(e.touches[0], e.touches[1]);
          const curMid = { x: (e.touches[0].clientX + e.touches[1].clientX) / 2, y: (e.touches[0].clientY + e.touches[1].clientY) / 2 };
          const v = window.LanMapApp.getView();
          const factor = curDist / pinchDist;
          const nextScale = Math.max(0.2, Math.min(2.8, (v.scale || 1) * factor));
          const dx = lastMid ? (curMid.x - lastMid.x) : 0;
          const dy = lastMid ? (curMid.y - lastMid.y) : 0;
          window.LanMapApp.setView({ x: (v.x || 0) + dx, y: (v.y || 0) + dy, scale: nextScale });
          window.LanMapApp.applyTransform?.();
          pinchDist = curDist;
          lastMid = curMid;
        }
      }, { passive: false });
      wrap.addEventListener("touchend", () => { pinchDist = 0; lastMid = null; }, { passive: true });
    }

    if (!document.getElementById("v24-mobile-nav")) {
      const nav = document.createElement("nav");
      nav.id = "v24-mobile-nav";
      nav.className = "v24-mobile-nav";
      const tabs = [
        { id: "map", ico: "🗺️", key: "v24MobMap", fb: "Map" },
        { id: "table", ico: "📋", key: "v24MobTable", fb: "Table" },
        { id: "rack", ico: "🗄️", key: "v24MobRack", fb: "Rack" },
        { id: "stats", ico: "📊", key: "v24MobStats", fb: "Stats" },
        { id: "settings", ico: "⚙️", key: "v24MobSettings", fb: "Settings" },
      ];
      nav.innerHTML = tabs.map((tb) => `<button type="button" data-mob-tab="${tb.id}"><span>${tb.ico}</span><span>${esc(t(tb.key, tb.fb))}</span></button>`).join("");
      nav.querySelectorAll("[data-mob-tab]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const target = document.querySelector(`.view-tab[data-tab="${btn.dataset.mobTab}"]`);
          target?.click();
          nav.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === btn));
        });
      });
      document.body.appendChild(nav);
    }
  }

  // -------------------------------------------------------------------------
  // 2. Unified Rack Tab: Visual 19" & 10" Rack Designer + Power Estimator + Switch Ports
  // -------------------------------------------------------------------------
  let rackCabinets = [];
  let activeCabIdx = 0;
  let rackSubTab = "ports"; // "ports" | "designer" | "both"
  let rackSideFilter = "all";  // "all" | "front" | "rear"
  let rackSimFail = "none";    // "none" | "pdu-a" | "pdu-b"
  let rackLoaded = false;

  function applyRackSubTab() {
    const rackView = document.getElementById("rack-view");
    if (!rackView) return;
    const designer = document.getElementById("v24-rack-designer");
    const portsCard = rackView.querySelector(".rack-card");
    if (designer) designer.classList.toggle("hidden", rackSubTab === "ports");
    if (portsCard) portsCard.classList.toggle("hidden", rackSubTab === "designer");
    const bar = document.getElementById("v24-rack-subtabs");
    if (bar) {
      bar.querySelectorAll("[data-rack-tab]").forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.rackTab === rackSubTab);
      });
    }
  }

  function renderRackSubTabs() {
    const rackView = document.getElementById("rack-view");
    if (!rackView) return;
    let bar = document.getElementById("v24-rack-subtabs");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "v24-rack-subtabs";
      bar.className = "v24-rack-subtabs";
      rackView.insertBefore(bar, rackView.firstChild);
    }
    const totalW = (rackCabinets[activeCabIdx]?.slots || []).reduce((acc, s) => acc + (Number(s.watts) || 0), 0);
    bar.innerHTML = `
      <div class="v24-rack-subtabs-group">
        <button type="button" class="v24-rack-subtab${rackSubTab === "ports" ? " active" : ""}" data-rack-tab="ports">🔌 ${esc(t("v27RackSubPorts", "Switch Port Elevation"))}</button>
        <button type="button" class="v24-rack-subtab${rackSubTab === "designer" ? " active" : ""}" data-rack-tab="designer">📐 ${esc(t("v27RackSubDesigner", "Rack Designer & Power"))}</button>
        <button type="button" class="v24-rack-subtab${rackSubTab === "both" ? " active" : ""}" data-rack-tab="both">🧩 ${esc(t("v27RackSubBoth", "Show Both"))}</button>
      </div>
      <span class="v24-pill ok">⚡ ${totalW.toFixed(1)} W · ${(rackCabinets[activeCabIdx]?.slots || []).length} ${esc(t("v27RackUnitsMounted", "mounted"))}</span>
    `;
    bar.querySelectorAll("[data-rack-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        rackSubTab = btn.dataset.rackTab || "designer";
        applyRackSubTab();
        if (rackSubTab !== "designer") window.LanMapRack?.render?.();
      });
    });
    applyRackSubTab();
  }

  async function mountRackDesigner(forceReload = false) {
    const rackView = document.getElementById("rack-view");
    if (!rackView) return;
    renderRackSubTabs();
    let host = document.getElementById("v24-rack-designer");
    if (!host) {
      host = document.createElement("div");
      host.id = "v24-rack-designer";
      host.className = "v24-card";
      const subBar = document.getElementById("v24-rack-subtabs");
      if (subBar && subBar.nextSibling) rackView.insertBefore(host, subBar.nextSibling);
      else rackView.appendChild(host);
    }
    if (!rackLoaded || forceReload) {
      try {
        const r = await fetch("/api/v24/racks");
        const j = await r.json();
        if (j.ok && Array.isArray(j.cabinets) && j.cabinets.length) rackCabinets = j.cabinets;
        rackLoaded = true;
      } catch (_) {}
    }
    if (!rackCabinets.length) {
      rackCabinets = [{ id: "rack-main", name: "Main Homelab Rack", width: "10in", totalU: 12, kwhPrice: 0.15, currency: "€", slots: [] }];
    }
    if (activeCabIdx >= rackCabinets.length) activeCabIdx = 0;
    renderRackDesigner(host);
    renderRackSubTabs();
  }

  function renderRackDesigner(host) {
    if (!host) return;
    const cab = rackCabinets[activeCabIdx] || rackCabinets[0];
    if (cab.kwhPrice === undefined || cab.kwhPrice === null) cab.kwhPrice = 0.15;
    if (!cab.currency) cab.currency = "€";

    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    const nodeById = new Map(nodes.map((n) => [n.id, n]));
    const allSlots = cab.slots || [];
    const visibleSlots = rackSideFilter === "all" ? allSlots : allSlots.filter((s) => (s.side || "front") === rackSideFilter);

    const totalWatts = allSlots.reduce((acc, s) => acc + (Number(s.watts) || 0), 0);
    const totalBtu = Math.round(totalWatts * 3.412);
    const monthlyKwh = (totalWatts * 24 * 30.44) / 1000;
    const kwhPrice = Math.max(0, Number(cab.kwhPrice) || 0);
    const cur = cab.currency || "€";
    const monthlyCost = monthlyKwh * kwhPrice;
    const yearlyCost = monthlyCost * 12;

    // v5.2 Dual-PSU & UPS A/B Power Bus Redundancy calculations
    let busAW = 0, busBW = 0, dualCnt = 0, spofCnt = 0, downCnt = 0;
    allSlots.forEach((s) => {
      const w = Number(s.watts) || 0;
      const dual = Boolean(s.dualPsu);
      const pa = (s.psuA || "pdu-a").toLowerCase();
      const pb = dual ? (s.psuB || (pa === "pdu-a" ? "pdu-b" : "pdu-a")).toLowerCase() : "none";
      if (dual && pa !== pb) {
        dualCnt++;
        if (rackSimFail === "pdu-a") busBW += w;
        else if (rackSimFail === "pdu-b") busAW += w;
        else { busAW += w / 2; busBW += w / 2; }
      } else {
        spofCnt++;
        if (pa === "pdu-b") {
          if (rackSimFail === "pdu-b") downCnt++;
          else busBW += w;
        } else {
          if (rackSimFail === "pdu-a") downCnt++;
          else busAW += w;
        }
      }
    });

    const usedU = new Set();
    allSlots.forEach((s) => {
      for (let u = s.startU; u < s.startU + s.heightU; u++) usedU.add(`${s.side || "front"}:${u}`);
    });

    const buildRackFrameHtml = (sideName) => {
      const sideSlots = allSlots.filter((s) => (s.side || "front") === sideName);
      const occupied = new Map();
      sideSlots.forEach((s) => {
        for (let u = s.startU; u < s.startU + s.heightU; u++) {
          if (!occupied.has(u)) occupied.set(u, []);
          occupied.get(u).push(s);
        }
      });
      let rowsHtml = "";
      for (let u = cab.totalU; u >= 1; u--) {
        const list = occupied.get(u) || [];
        const topSlots = list.filter((s) => s.startU + s.heightU - 1 === u);
        if (topSlots.length) {
          const maxH = Math.max(...topSlots.map((s) => s.heightU || 1));
          const slotsHtml = topSlots.map((s) => {
            const linked = s.nodeId ? nodeById.get(s.nodeId) : null;
            const ledCls = linked ? (linked.online === false ? "down" : linked.online ? "up" : "none") : "none"; // unknown is not offline
            const ipTxt = linked ? ((linked.ips && linked.ips[0]) || linked.ip || "") : "";
            const labelHtml = linked
              ? `<a class="v24-rack-jump" data-jump-node="${esc(linked.id)}" title="${esc(t("v27RackJumpMap", "Jump to device on Map"))}">${esc(s.label)}</a>`
              : `<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(s.label)}</span>`;
            const metaTxt = topSlots.length > 1
              ? `${s.watts}W`
              : `${s.heightU}U${ipTxt ? ` · ${esc(ipTxt)}` : ""} · ${s.watts}W`;
            const isDual = Boolean(s.dualPsu);
            const pa = (s.psuA || "pdu-a").toLowerCase();
            const isDownSim = !isDual && rackSimFail !== "none" && pa === rackSimFail;
            const psuBadgeTxt = isDual ? "A+B" : (pa === "pdu-b" ? "PDU-B" : "PDU-A");
            const simTag = rackSimFail === "none" ? "" : (isDownSim
              ? `<span class="badge" style="background:#dc2626;color:#fff;font-size:9px;margin-left:4px">⚠ ${esc(t("v52SpofDown", "SPOF DOWN"))}</span>`
              : (isDual ? `<span class="badge" style="background:#16a34a;color:#fff;font-size:9px;margin-left:4px">✓ A+B OK</span>` : ""));
            const slotStyle = isDownSim
              ? `flex:1;min-width:0;background:#7f1d1d;outline:2px solid #ef4444`
              : `flex:1;min-width:0;background:${esc(s.color || "#1e3a8a")}`;
            return `<div class="v24-rack-slot" draggable="true" data-drag-slot="${esc(s.id)}" style="${slotStyle}">
              <div class="v24-rack-slot-main">
                <span class="v24-rack-led ${ledCls}" title="${linked ? (linked.online ? "Online" : "Offline") : "Custom"}"></span>
                ${labelHtml}
                <small style="opacity:0.82;white-space:nowrap">(${metaTxt})</small>
                ${simTag}
              </div>
              <div style="display:flex;align-items:center;gap:4px;flex-shrink:0">
                <button type="button" class="btn xs" data-cycle-psu="${esc(s.id)}" title="${esc(t("v52PsuCycleTip", "Click to cycle PDU-A / PDU-B / Dual-PSU (A+B)"))}" style="font-size:10px;padding:1px 7px;font-weight:700;background:${isDual ? "rgba(22,163,74,.32)" : (pa === "pdu-b" ? "rgba(167,139,250,.28)" : "rgba(56,189,248,.24)")};border-color:${isDual ? "#22c55e" : (pa === "pdu-b" ? "#a78bfa" : "#38bdf8")}">${psuBadgeTxt}</button>
                <button type="button" class="btn xs" data-rm-slot="${esc(s.id)}" title="${esc(t("v27RackRemoveSlot", "Remove"))}">✕</button>
              </div>
            </div>`;
          }).join("");
          rowsHtml += `<div class="v24-rack-u" data-drop-u="${u}" data-drop-side="${sideName}" style="min-height:${maxH * 32}px">
            <div class="v24-rack-u-num" data-pick-u="${u}" data-pick-side="${sideName}" style="cursor:pointer" title="Click U${u} to add another device into U${u}">U${u}</div>
            <div style="display:flex;gap:3px;align-items:stretch;min-width:0;padding:0 2px">${slotsHtml}</div>
            <div class="v24-rack-rail-r" data-pick-u="${u}" data-pick-side="${sideName}" style="cursor:pointer" title="Add device to U${u}">+</div>
          </div>`;
        } else if (!list.length) {
          rowsHtml += `<div class="v24-rack-u" data-drop-u="${u}" data-drop-side="${sideName}">
            <div class="v24-rack-u-num" data-pick-u="${u}" data-pick-side="${sideName}" style="cursor:pointer">U${u}</div>
            <div class="v24-rack-empty" data-pick-u="${u}" data-pick-side="${sideName}" title="${esc(t("v27RackClickEmptyU", "Click to select U slot"))}">
              <span>—</span>
              <span style="font-size:10px;opacity:0.65">+ U${u}</span>
            </div>
            <div class="v24-rack-rail-r">•</div>
          </div>`;
        }
      }
      const sideTitle = sideName === "rear" ? t("v24RearOpt", "Rear") : t("v24FrontOpt", "Front");
      return `<div style="min-width:0">
        <div style="font-size:12px;font-weight:700;color:var(--muted);margin-bottom:6px;display:flex;justify-content:space-between;align-items:center">
          <span>${sideName === "rear" ? "🔙" : "🔲"} ${esc(sideTitle)}</span>
          <span class="hint" style="font-weight:500">${sideSlots.length} ${esc(t("v27RackUnitsMounted", "mounted"))}</span>
        </div>
        <div class="v24-rack-frame ${cab.width === "10in" ? "w10" : "w19"}" style="margin:0;max-width:none">${rowsHtml}</div>
      </div>`;
    };

    const framesHtml = rackSideFilter === "all"
      ? `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:16px;align-items:start">${buildRackFrameHtml("front")}${buildRackFrameHtml("rear")}</div>`
      : buildRackFrameHtml(rackSideFilter);

    host.innerHTML = `
      <div class="v24-head">
        <div class="v24-row" style="margin:0">
          <h3>🗄️ ${esc(t("v24RackTitle", "Visual Rack Elevation Designer (10\" & 19\")"))}</h3>
          <select id="v24-cab-select" class="btn xs" style="min-width:150px">
            ${rackCabinets.map((c, idx) => `<option value="${idx}"${idx === activeCabIdx ? " selected" : ""}>${esc(c.name || `Rack ${idx + 1}`)} (${c.totalU}U)</option>`).join("")}
          </select>
          <button type="button" class="btn xs" id="v24-cab-add" title="${esc(t("v27RackNewCab", "New Rack"))}">＋ ${esc(t("v27RackNewCab", "New Rack"))}</button>
          <button type="button" class="btn xs" id="v24-cab-rename" title="${esc(t("v27RackRenameCab", "Rename"))}">✏️</button>
          ${rackCabinets.length > 1 ? `<button type="button" class="btn xs danger" id="v24-cab-del" title="${esc(t("v27RackDeleteCab", "Delete Rack"))}">🗑</button>` : ""}
        </div>
        <div class="v24-row" style="margin:0">
          <select id="v24-rack-side-filter" class="btn xs">
            <option value="all"${rackSideFilter === "all" ? " selected" : ""}>${esc(t("v27RackViewAll", "Front + Rear"))}</option>
            <option value="front"${rackSideFilter === "front" ? " selected" : ""}>${esc(t("v24FrontOpt", "Front"))}</option>
            <option value="rear"${rackSideFilter === "rear" ? " selected" : ""}>${esc(t("v24RearOpt", "Rear"))}</option>
          </select>
          <select id="v24-rack-width" class="btn xs">
            <option value="10in"${cab.width === "10in" ? " selected" : ""}>${esc(t("v24Rack10in", "10\" Homelab Mini-Rack"))}</option>
            <option value="19in"${cab.width === "19in" ? " selected" : ""}>${esc(t("v24Rack19in", "19\" Standard Rack"))}</option>
          </select>
          <select id="v24-rack-u" class="btn xs">
            ${[4, 6, 8, 10, 12, 18, 24, 42].map((u) => `<option value="${u}"${cab.totalU === u ? " selected" : ""}>${u}U</option>`).join("")}
          </select>
          <button type="button" class="btn xs" id="v24-rack-guide" title="${esc(t("v53RackGuideBtn", "Rack & Dual-PSU Guide"))}">❓ ${esc(t("v53RackGuideBtn", "Guide"))}</button>
          <button type="button" class="btn xs" id="v24-rack-ha-power" title="${esc(t("v29RackHaPowerTitle", "Sync live Watts from Home Assistant power sensors"))}">⚡ ${esc(t("v29RackHaPowerBtn", "HA Power"))}</button>
          <button type="button" class="btn xs primary" id="v24-rack-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <div class="v24-power-bar">
        <div class="v24-power-stat">
          <span class="lbl">⚡ ${esc(t("v27PowerDrawLbl", "Total Power"))}</span>
          <span class="val">${totalWatts.toFixed(1)} W <small style="color:var(--muted);font-weight:500">(${totalBtu} BTU/h)</small></span>
        </div>
        <div class="v24-power-stat">
          <span class="lbl">📊 ${esc(t("v27PowerMonthlyKwh", "Monthly Energy"))}</span>
          <span class="val">${monthlyKwh.toFixed(1)} kWh/mo</span>
        </div>
        <div class="v24-power-stat">
          <span class="lbl">💶 ${esc(t("v27PowerEstCost", "Est. Electricity Cost"))}</span>
          <span class="val">${esc(cur)}${monthlyCost.toFixed(2)}/mo <small style="color:var(--muted);font-weight:500">(${esc(cur)}${yearlyCost.toFixed(0)}/yr)</small></span>
        </div>
        <div class="v24-power-stat">
          <span class="lbl">🏷 ${esc(t("v27PowerRateLbl", "Electricity Rate"))} (${esc(cur)}/kWh)</span>
          <div style="display:flex;gap:4px;align-items:center">
            <input id="v24-rack-kwh" type="number" min="0" max="5" step="0.01" value="${kwhPrice}" style="width:74px" />
            <span class="hint" style="font-size:11px">${usedU.size}/${cab.totalU}U</span>
          </div>
        </div>
      </div>
      <div class="v24-power-bar" style="margin-top:-2px;background:var(--panel2);border:1px solid ${rackSimFail !== "none" ? "#ef4444" : "var(--border,#334155)"};border-radius:10px;padding:8px 12px;align-items:center">
        <div class="v24-power-stat">
          <span class="lbl">🔌 ${esc(t("v52PduALbl", "PDU-A (UPS 1)"))}</span>
          <span class="val" style="color:${rackSimFail === "pdu-a" ? "#ef4444" : "#38bdf8"}">${rackSimFail === "pdu-a" ? esc(t("v52Offline0W", "OFFLINE (0 W)")) : `${busAW.toFixed(1)} W`}</span>
        </div>
        <div class="v24-power-stat">
          <span class="lbl">🔌 ${esc(t("v52PduBLbl", "PDU-B (UPS 2)"))}</span>
          <span class="val" style="color:${rackSimFail === "pdu-b" ? "#ef4444" : "#a78bfa"}">${rackSimFail === "pdu-b" ? esc(t("v52Offline0W", "OFFLINE (0 W)")) : `${busBW.toFixed(1)} W`}</span>
        </div>
        <div class="v24-power-stat">
          <span class="lbl">🛡️ ${esc(t("v52RedundLbl", "A/B Redundancy"))}</span>
          <span class="val" style="font-size:12.5px"><span style="color:#34d399">${dualCnt} A+B</span> · <span style="color:${spofCnt ? "#fbbf24" : "#34d399"}">${spofCnt} SPOF</span>${rackSimFail !== "none" ? ` · <span style="color:#ef4444">${downCnt} DOWN</span>` : ""}</span>
        </div>
        <div style="display:flex;gap:5px;flex-wrap:wrap;justify-content:flex-end">
          <button type="button" class="btn xs ${rackSimFail === "none" ? "primary" : ""}" data-sim-fail="none">${esc(t("v52SimNormBtn", "Normal"))}</button>
          <button type="button" class="btn xs ${rackSimFail === "pdu-a" ? "danger" : ""}" data-sim-fail="pdu-a">⚡ ${esc(t("v52SimFailA", "Fail UPS-A"))}</button>
          <button type="button" class="btn xs ${rackSimFail === "pdu-b" ? "danger" : ""}" data-sim-fail="pdu-b">⚡ ${esc(t("v52SimFailB", "Fail UPS-B"))}</button>
        </div>
      </div>
      <div class="v24-row">
        <select id="v24-slot-node" class="btn xs" style="min-width:170px">
          <option value="">${esc(t("v24CustomDeviceOpt", "-- Custom / Pick Device --"))}</option>
          ${nodes.map((n) => `<option value="${esc(n.id)}">${n.online ? "🟢" : "🔴"} ${esc(n.label || n.id)}</option>`).join("")}
        </select>
        <input id="v24-slot-label" type="text" placeholder="${esc(t("v24RackLabelPh", "Device label"))}" style="width:140px" />
        <label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;color:var(--muted)" title="${esc(t("v24StartU", "Start U"))}"><span style="font-weight:600">U</span><input id="v24-slot-u" type="number" min="1" max="${cab.totalU}" value="1" style="width:52px" /></label>
        <select id="v24-slot-h" class="btn xs"><option value="1">1U</option><option value="2">2U</option><option value="3">3U</option><option value="4">4U</option></select>
        <select id="v24-slot-side" class="btn xs"><option value="front">${esc(t("v24FrontOpt", "Front"))}</option><option value="rear">${esc(t("v24RearOpt", "Rear"))}</option></select>
        <label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;color:var(--muted)" title="${esc(t("v53PowerDrawTip", "Power draw (Watts)"))}"><span style="font-weight:600">${esc(t("v53PowerLbl", "Power"))}</span><input id="v24-slot-w" type="number" min="0" step="1" value="15" placeholder="15" style="width:58px" /><span style="font-weight:600">W</span></label>
        <label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;color:var(--muted)" title="${esc(t("v52DualPsuTip", "Dual Power Supply (PDU-A + PDU-B failover)"))}"><span style="font-weight:600">${esc(t("v53FeedLbl", "Power Feed"))}:</span>
          <select id="v24-slot-feed" class="btn xs">
            <option value="pdu-a">${esc(t("v53FeedA", "Single — PDU-A (UPS 1)"))}</option>
            <option value="pdu-b">${esc(t("v53FeedB", "Single — PDU-B (UPS 2)"))}</option>
            <option value="dual">${esc(t("v53FeedDual", "Dual-PSU — A+B (Redundant)"))}</option>
          </select>
        </label>
        <input id="v24-slot-color" type="color" value="#1e40af" title="Color" style="width:30px;height:26px;padding:1px;cursor:pointer" />
        <button type="button" class="btn xs primary" id="v24-slot-add">＋ ${esc(t("v24AddSlotBtn", "Mount"))}</button>
      </div>
      <div class="hint" style="margin-bottom:6px">💡 ${esc(t("v27RackDragHint", "Drag mounted devices between U-slots to reposition, click any empty U to prefill, or click a device name to jump to it on the Map."))}</div>
      ${framesHtml}
      <div class="hint" id="v24-rack-msg"></div>
    `;

    host.querySelector("#v24-cab-select")?.addEventListener("change", (e) => {
      activeCabIdx = Number(e.target.value) || 0;
      renderRackDesigner(host);
      renderRackSubTabs();
    });
    host.querySelector("#v24-cab-add")?.addEventListener("click", () => {
      const name = prompt(t("v27RackNewCabPrompt", "New rack cabinet name:"), `Rack ${rackCabinets.length + 1}`);
      if (!name || !name.trim()) return;
      rackCabinets.push({
        id: `rack-${Date.now()}`,
        name: name.trim(),
        width: cab.width || "10in",
        totalU: 12,
        kwhPrice: cab.kwhPrice ?? 0.15,
        currency: cab.currency || "€",
        slots: [],
      });
      activeCabIdx = rackCabinets.length - 1;
      renderRackDesigner(host);
      renderRackSubTabs();
    });
    host.querySelector("#v24-cab-rename")?.addEventListener("click", () => {
      const name = prompt(t("v27RackRenamePrompt", "Rename rack cabinet:"), cab.name || "Rack");
      if (!name || !name.trim()) return;
      cab.name = name.trim();
      renderRackDesigner(host);
      renderRackSubTabs();
    });
    host.querySelector("#v24-cab-del")?.addEventListener("click", () => {
      if (rackCabinets.length <= 1) return;
      if (!confirm(t("v27RackDeleteConfirm", "Delete this rack cabinet?"))) return;
      rackCabinets.splice(activeCabIdx, 1);
      activeCabIdx = Math.max(0, activeCabIdx - 1);
      renderRackDesigner(host);
      renderRackSubTabs();
    });
    host.querySelector("#v24-rack-side-filter")?.addEventListener("change", (e) => {
      rackSideFilter = e.target.value || "all";
      renderRackDesigner(host);
    });
    host.querySelector("#v24-rack-width")?.addEventListener("change", (e) => {
      cab.width = e.target.value;
      renderRackDesigner(host);
    });
    host.querySelector("#v24-rack-u")?.addEventListener("change", (e) => {
      cab.totalU = Number(e.target.value) || 12;
      renderRackDesigner(host);
    });
    host.querySelector("#v24-rack-kwh")?.addEventListener("change", (e) => {
      cab.kwhPrice = Math.max(0, Number(e.target.value) || 0);
      renderRackDesigner(host);
    });
    host.querySelector("#v24-slot-node")?.addEventListener("change", (e) => {
      const nd = nodes.find((n) => n.id === e.target.value);
      const lbl = host.querySelector("#v24-slot-label");
      if (nd && lbl) lbl.value = nd.label || nd.id;
    });
    host.querySelector("#v24-slot-add")?.addEventListener("click", () => {
      const nodeId = host.querySelector("#v24-slot-node")?.value || "";
      const label = (host.querySelector("#v24-slot-label")?.value || "").trim() || nodeId || "Device";
      const startU = Math.max(1, Math.min(cab.totalU, Number(host.querySelector("#v24-slot-u")?.value) || 1));
      const heightU = Math.max(1, Math.min(cab.totalU - startU + 1, Number(host.querySelector("#v24-slot-h")?.value) || 1));
      const side = host.querySelector("#v24-slot-side")?.value || "front";
      const watts = Math.max(0, Number(host.querySelector("#v24-slot-w")?.value) || 0);
      const feed = host.querySelector("#v24-slot-feed")?.value || "pdu-a";
      const dualPsu = feed === "dual";
      const psuA = feed === "pdu-b" ? "pdu-b" : "pdu-a";
      const psuB = dualPsu ? "pdu-b" : "none";
      const color = host.querySelector("#v24-slot-color")?.value || "#1e40af";
      cab.slots = cab.slots || [];
      cab.slots.push({ id: `s-${Date.now()}`, nodeId, label, startU, heightU, side, watts, dualPsu, psuA, psuB, color });
      renderRackDesigner(host);
      renderRackSubTabs();
    });
    host.querySelector("#v24-rack-guide")?.addEventListener("click", () => {
      let gm = document.getElementById("v53-rack-guide-modal");
      if (!gm) {
        gm = document.createElement("div");
        gm.id = "v53-rack-guide-modal";
        gm.style.cssText = "position:fixed;inset:0;z-index:9990;background:rgba(2,6,23,.72);display:flex;align-items:center;justify-content:center;padding:16px";
        document.body.appendChild(gm);
      }
      gm.style.display = "flex";
      gm.innerHTML = `
        <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:14px;max-width:660px;width:100%;max-height:85vh;overflow:auto;padding:18px 20px;box-shadow:0 24px 60px rgba(0,0,0,.55);font-size:12.5px;line-height:1.5">
          <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--border);padding-bottom:8px;margin-bottom:12px">
            <h3 style="margin:0;font-size:15.5px">🗄️ ${esc(t("v53RackGuideTitle", "Rack Designer & Dual-PSU Redundancy Guide"))}</h3>
            <button type="button" class="btn xs" id="v53-rg-close">✕</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:10px">
            <div style="padding:10px;border:1px solid var(--border);border-radius:9px;background:var(--panel2)">
              <b>1. ${esc(t("v53Rg1Title", "Mounting & Positioning Devices"))}</b>
              <div class="hint">${esc(t("v53Rg1Desc", "Pick a discovered device or enter a custom label, choose U-slot, height (1U–4U), Front/Rear side, and wattage, then click Mount. Drag mounted devices between U-slots or click any empty U to prefill it."))}</div>
            </div>
            <div style="padding:10px;border:1px solid var(--border);border-radius:9px;background:var(--panel2)">
              <b>2. ${esc(t("v53Rg2Title", "Dual-PSU & PDU-A / PDU-B Power Feeds"))}</b>
              <div class="hint">${esc(t("v53Rg2Desc", "Choose Single PDU-A (UPS 1), Single PDU-B (UPS 2), or Dual-PSU A+B (Redundant) when mounting. Click the colored badge (PDU-A / PDU-B / A+B) on any mounted device at any time to cycle its power feed without re-mounting."))}</div>
            </div>
            <div style="padding:10px;border:1px solid var(--border);border-radius:9px;background:var(--panel2)">
              <b>3. ${esc(t("v53Rg3Title", "Simulating a UPS or Breaker Failure"))}</b>
              <div class="hint">${esc(t("v53Rg3Desc", "Click Fail UPS-A or Fail UPS-B in the A/B Redundancy bar. Dual-corded A+B devices automatically shift full load to the surviving UPS (green ✓ A+B OK), while single-corded devices on the failed bus highlight red (⚠ SPOF DOWN)."))}</div>
            </div>
            <div style="padding:10px;border:1px solid var(--border);border-radius:9px;background:var(--panel2)">
              <b>4. ${esc(t("v53Rg4Title", "Live Wattage & Saving"))}</b>
              <div class="hint">${esc(t("v53Rg4Desc", "Use HA Power to pull live wattage from Home Assistant power sensors, and click Save to persist all cabinets, U-positions, and Dual-PSU assignments."))}</div>
            </div>
          </div>
        </div>`;
      gm.querySelector("#v53-rg-close")?.addEventListener("click", () => { gm.style.display = "none"; });
      gm.addEventListener("click", (e) => { if (e.target === gm) gm.style.display = "none"; });
    });
    host.querySelectorAll("[data-sim-fail]").forEach((btn) => {
      btn.addEventListener("click", () => {
        rackSimFail = btn.dataset.simFail || "none";
        renderRackDesigner(host);
      });
    });
    host.querySelectorAll("[data-cycle-psu]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const sid = btn.dataset.cyclePsu;
        const sl = (cab.slots || []).find((x) => x.id === sid);
        if (!sl) return;
        if (!sl.dualPsu && (sl.psuA || "pdu-a") === "pdu-a") {
          sl.psuA = "pdu-b"; sl.psuB = "none"; sl.dualPsu = false;
        } else if (!sl.dualPsu && sl.psuA === "pdu-b") {
          sl.psuA = "pdu-a"; sl.psuB = "pdu-b"; sl.dualPsu = true;
        } else {
          sl.psuA = "pdu-a"; sl.psuB = "none"; sl.dualPsu = false;
        }
        renderRackDesigner(host);
      });
    });
    host.querySelectorAll("[data-pick-u]").forEach((el) => {
      el.addEventListener("click", () => {
        const uInp = host.querySelector("#v24-slot-u");
        const sideSel = host.querySelector("#v24-slot-side");
        if (sideSel && el.dataset.pickSide) sideSel.value = el.dataset.pickSide;
        if (uInp) {
          uInp.value = el.dataset.pickU;
          uInp.focus();
        }
      });
    });
    host.querySelectorAll("[data-jump-node]").forEach((a) => {
      a.addEventListener("click", (e) => {
        e.preventDefault();
        const nid = a.dataset.jumpNode;
        if (!nid) return;
        document.getElementById("tab-map")?.click();
        setTimeout(() => {
          if (typeof window.selectNodeById === "function") window.selectNodeById(nid);
          else window.LanMapApp?.focusNode?.(nid);
        }, 80);
      });
    });
    host.querySelectorAll("[data-drag-slot]").forEach((el) => {
      el.addEventListener("dragstart", (e) => {
        e.dataTransfer?.setData("text/plain", el.dataset.dragSlot || "");
      });
    });
    host.querySelectorAll("[data-drop-u]").forEach((row) => {
      row.addEventListener("dragover", (e) => {
        e.preventDefault();
        row.classList.add("drag-over");
      });
      row.addEventListener("dragleave", () => row.classList.remove("drag-over"));
      row.addEventListener("drop", (e) => {
        e.preventDefault();
        row.classList.remove("drag-over");
        const slotId = e.dataTransfer?.getData("text/plain");
        const targetU = Number(row.dataset.dropU);
        if (!slotId || !targetU) return;
        const slot = (cab.slots || []).find((s) => s.id === slotId);
        if (!slot) return;
        const newStart = Math.max(1, Math.min(cab.totalU - slot.heightU + 1, targetU - slot.heightU + 1));
        slot.startU = newStart;
        if (row.dataset.dropSide) slot.side = row.dataset.dropSide;
        renderRackDesigner(host);
      });
    });
    host.querySelectorAll("[data-rm-slot]").forEach((btn) => {
      btn.addEventListener("click", () => {
        cab.slots = (cab.slots || []).filter((s) => s.id !== btn.dataset.rmSlot);
        renderRackDesigner(host);
        renderRackSubTabs();
      });
    });
    host.querySelector("#v24-rack-ha-power")?.addEventListener("click", async () => {
      const msg = host.querySelector("#v24-rack-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const r = await fetch("/api/v29/ha-power-sensors");
        const j = await r.json();
        if (!j.ok || !Array.isArray(j.sensors) || !j.sensors.length) {
          if (msg) msg.textContent = `⚠ ${trMsg(j.error || "No Home Assistant power sensors found")}`;
          return;
        }
        let matched = 0;
        for (const s of (cab.slots || [])) {
          const sl = String(s.label || "").toLowerCase().trim();
          if (sl.length < 3) continue;
          // a sensor named just "Power" reduced to "" and matched every slot
          const hit = j.sensors.find((se) => {
            const nm = String(se.name || "").toLowerCase();
            const core = nm.replace(/\s*(power|watts|w)\s*/g, " ").trim();
            return nm.includes(sl) || (core.length >= 3 && sl.includes(core));
          });
          if (hit) {
            s.watts = hit.watts;
            matched++;
          }
        }
        renderRackDesigner(host);
        renderRackSubTabs();
        const m2 = host.querySelector("#v24-rack-msg");
        if (m2) m2.textContent = matched > 0
          ? `⚡ Synced live Watts for ${matched} rack unit(s) from ${j.sensors.length} HA sensor(s). Click Save to persist.`
          : `⚡ Found ${j.sensors.length} HA power sensor(s) (${j.sensors.slice(0, 4).map((x) => `${x.name}: ${x.watts}W`).join(", ")}). Name a rack unit to match a sensor for auto-sync.`;
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
    host.querySelector("#v24-rack-save")?.addEventListener("click", async () => {
      const msg = host.querySelector("#v24-rack-msg");
      try {
        const resp = await fetch("/api/v24/racks", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ cabinets: rackCabinets }) });
        const j = await resp.json();
        if (!resp.ok || !j.ok) throw new Error(j.error || `HTTP ${resp.status}`);
        rackCabinets = j.cabinets;
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
        try { window.dispatchEvent(new CustomEvent("lanmap:racks-saved")); } catch (_) {}
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
  }

  function isNodeInRack(nodeId) {
    if (!nodeId) return false;
    const cab = rackCabinets[activeCabIdx] || rackCabinets[0];
    return Boolean(cab && (cab.slots || []).some((s) => s.nodeId === nodeId));
  }

  function quickAddNodeToRack(nodeId, label) {
    if (!rackCabinets.length) {
      rackCabinets = [{ id: "rack-main", name: "Main Homelab Rack", width: "10in", totalU: 12, kwhPrice: 0.15, currency: "€", slots: [] }];
    }
    const cab = rackCabinets[activeCabIdx] || rackCabinets[0];
    if ((cab.slots || []).some((s) => s.nodeId === nodeId)) return false;
    const used = new Set();
    (cab.slots || []).forEach((s) => {
      for (let u = s.startU; u < s.startU + s.heightU; u++) used.add(u);
    });
    let freeU = 0;
    for (let u = 1; u <= cab.totalU; u++) {
      if (!used.has(u)) { freeU = u; break; }
    }
    if (!freeU) { // a full rack used to get the device stacked on top of U1
      window.LanMapUI?.toast?.(t("v73RackFull", "This rack has no free U left."), "err");
      return false;
    }
    const colors = ["#1e40af", "#0f766e", "#6d28d9", "#b45309", "#1d4ed8", "#047857"];
    cab.slots = cab.slots || [];
    cab.slots.push({
      id: `s-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
      nodeId: nodeId || "",
      label: label || nodeId || "Device",
      startU: freeU,
      heightU: 1,
      side: "front",
      watts: 15,
      color: colors[cab.slots.length % colors.length],
    });
    const host = document.getElementById("v24-rack-designer");
    if (host) renderRackDesigner(host);
    renderRackSubTabs();
    // "✓ In Rack" was only true until the next reload unless Save was pressed in the designer
    fetch("/api/v24/racks", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ cabinets: rackCabinets }) })
      .then((r) => r.json()).then((j) => { if (j?.ok && Array.isArray(j.cabinets)) rackCabinets = j.cabinets; }).catch(() => {});
    return true;
  }

  function onRackTabOpen() {
    mountRackDesigner(false);
  }

  // -------------------------------------------------------------------------
  // 3. Stats Panels: Containers (Docker/K8s/TrueNAS), WoL, iPerf3, Expiry Calendar
  // -------------------------------------------------------------------------
  function mountStatsPanels() {
    const statsGrid = document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v24-containers-card")) return;

    const cards = [
      {
        id: "v24-containers-card",
        html: `
          <div class="v24-head">
            <h3>🐳 ${esc(t("v28DockerK8sTitle", "Docker & Kubernetes"))}</h3>
            <div class="v24-row" style="margin:0">
              <button type="button" class="btn xs" id="v24-k8s-help">❓ ${esc(t("v28K8sHelpBtn", "K8s Help"))}</button>
              <button type="button" class="btn xs" id="v24-refresh-containers">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
            </div>
          </div>
          <div class="v24-row">
            <input id="v24-docker-urls" type="text" placeholder="${esc(t("v24DockerUrlsPh", "Docker URL(s) e.g. http://192.168.0.50:2375, http://192.168.0.60:2375"))}" style="flex:1;min-width:200px" />
          </div>
          <div class="v24-row">
            <input id="v24-k8s-url" type="text" placeholder="${esc(t("v24K8sUrlPh", "K8s API URL (e.g. https://192.168.0.101:6443)"))}" style="flex:1;min-width:170px" />
            <input id="v24-k8s-ns" type="text" placeholder="${esc(t("v24K8sNsPh", "Namespace (all)"))}" style="width:115px" />
            <input id="v24-k8s-tok" type="password" placeholder="${esc(t("v24K8sTokenPh", "K8s Bearer Token (optional)"))}" style="flex:1;min-width:140px" />
            <button type="button" class="btn xs" id="v24-save-containers">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <div id="v24-containers-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
        `,
      },
      {
        id: "v24-truenas-apps-card",
        html: `
          <div class="v24-head">
            <h3>🗄️ TrueNAS SCALE Apps</h3>
            <button type="button" class="btn xs" id="v24-refresh-truenas-apps">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
          </div>
          <div id="v24-truenas-apps-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
        `,
      },
      {
        id: "v24-wol-card",
        html: `
          <div class="v24-head">
            <h3>⚡ ${esc(t("v24WolTitle", "Scheduled Wake-on-LAN & Power Groups"))}</h3>
          </div>
          <div class="v24-row">
            <input id="v24-wol-gname" type="text" placeholder="${esc(t("v24WolGroupPh", "Group name (e.g. Homelab)"))}" style="width:160px" />
            <input id="v24-wol-gmacs" type="text" placeholder="${esc(t("v24WolMacsPh", "MACs comma-separated"))}" style="flex:1;min-width:150px" />
            <button type="button" class="btn xs primary" id="v24-wol-add-group">＋ ${esc(t("v24AddGroupBtn", "Add Group"))}</button>
          </div>
          <div class="v24-row">
            <input id="v24-wol-sname" type="text" placeholder="${esc(t("v24WolSchedPh", "Schedule name"))}" style="width:140px" />
            <input id="v24-wol-smac" type="text" placeholder="AA:BB:CC:DD:EE:FF" style="width:145px" />
            <input id="v24-wol-stime" type="time" value="02:00" />
            <button type="button" class="btn xs primary" id="v24-wol-add-sched">＋ ${esc(t("v24AddSchedBtn", "Add Schedule"))}</button>
          </div>
          <div id="v24-wol-body"></div>
        `,
      },
      {
        id: "v24-perf-card",
        html: `
          <div class="v24-head">
            <h3>🚀 ${esc(t("v24PerfTitle", "iPerf3 LAN Throughput & Mesh Latency Matrix"))}</h3>
          </div>
          <div class="v24-row">
            <input id="v24-iperf-ip" type="text" placeholder="${esc(t("v24IperfIpPh", "iPerf3 server IP (e.g. 192.168.0.10)"))}" style="width:190px" />
            <input id="v24-iperf-port" type="number" value="5201" style="width:70px" />
            <button type="button" class="btn xs primary" id="v24-run-iperf">▶ ${esc(t("v24RunIperfBtn", "Run iPerf3"))}</button>
            <button type="button" class="btn xs" id="v24-run-mesh">📡 ${esc(t("v24RunMeshBtn", "Run Mesh Ping Matrix"))}</button>
          </div>
          <div id="v24-perf-body" class="hint"></div>
        `,
      },
      {
        id: "v24-expiry-card",
        html: `
          <div class="v24-head">
            <h3>📅 ${esc(t("v24ExpiryTitle", "Expiry & Warranty Calendar (SSL / Domains / EOL / Warranty)"))}</h3>
            <button type="button" class="btn xs" id="v24-refresh-expiry">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
          </div>
          <div id="v24-expiry-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
        `,
      },
    ];

    const auditGrid = document.getElementById("audit-grid") || statsGrid;
    for (const c of cards) {
      const el = document.createElement("div");
      el.id = c.id;
      el.className = "stats-chart-card";
      el.dataset.statsId = c.id;
      el.innerHTML = c.html;
      if (c.id === "v24-expiry-card") auditGrid.appendChild(el);
      else statsGrid.appendChild(el);
    }

    document.getElementById("v24-k8s-help")?.addEventListener("click", openK8sHelpModal);
    document.getElementById("v24-refresh-containers")?.addEventListener("click", loadContainersPanel);
    document.getElementById("v24-refresh-truenas-apps")?.addEventListener("click", loadContainersPanel);
    document.getElementById("v24-save-containers")?.addEventListener("click", saveContainersConfig);
    document.getElementById("v24-refresh-expiry")?.addEventListener("click", loadExpiryPanel);
    document.getElementById("v24-run-iperf")?.addEventListener("click", runIperfPanel);
    document.getElementById("v24-run-mesh")?.addEventListener("click", runMeshPanel);
    document.getElementById("v24-wol-add-group")?.addEventListener("click", addWolGroup);
    document.getElementById("v24-wol-add-sched")?.addEventListener("click", addWolSchedule);

    loadContainersPanel();
    loadWolPanel();
    loadExpiryPanel();
  }

  function openK8sHelpModal() {
    let bd = document.getElementById("v24-k8s-help-bd");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v24-k8s-help-bd";
      bd.style.cssText = "position:fixed;inset:0;z-index:2600;background:rgba(2,6,23,0.75);display:none;align-items:center;justify-content:center;padding:16px";
      bd.addEventListener("click", (e) => { if (e.target === bd) bd.style.display = "none"; });
      document.body.appendChild(bd);
    }
    const cmdInCluster = `kubectl create clusterrole lanmap-pod-reader --verb=get,list --resource=pods\nkubectl create clusterrolebinding lanmap-pod-reader-binding \\\n  --clusterrole=lanmap-pod-reader \\\n  --serviceaccount=default:default`;
    const cmdExternal = `kubectl create serviceaccount lanmap-viewer -n default\nkubectl create clusterrole lanmap-pod-reader --verb=get,list --resource=pods\nkubectl create clusterrolebinding lanmap-viewer-binding \\\n  --clusterrole=lanmap-pod-reader \\\n  --serviceaccount=default:lanmap-viewer\nkubectl create token lanmap-viewer -n default --duration=8760h`;
    bd.innerHTML = `
      <div style="width:min(640px,95vw);max-height:85vh;display:flex;flex-direction:column;border-radius:12px;background:var(--panel,#111827);border:1px solid var(--border,#334155);box-shadow:0 20px 50px rgba(0,0,0,0.55);overflow:hidden">
        <div style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid var(--border,#263248)">
          <strong>☸️ ${esc(t("v28K8sHelpTitle", "Kubernetes / K3s Setup Guide"))}</strong>
          <button type="button" class="btn xs" id="v24-k8s-help-close">✕</button>
        </div>
        <div style="padding:14px 16px;overflow:auto;font-size:12.5px;line-height:1.55;display:flex;flex-direction:column;gap:12px">
          <div>
            <div style="font-weight:700;margin-bottom:4px">1. ${esc(t("v28K8sHelpInCluster", "Running LAN NOC inside Kubernetes / K3s (fixes HTTP 403 Forbidden)"))}</div>
            <p class="hint" style="margin:0 0 6px">LAN NOC automatically uses its pod ServiceAccount token. Grant read-only pod access (replace <code>default:default</code> with <code>&lt;namespace&gt;:&lt;serviceaccount&gt;</code> if needed):</p>
            <div style="position:relative">
              <pre style="margin:0;padding:10px;border-radius:8px;background:#0b1120;border:1px solid #334155;overflow:auto;font-size:11.5px;color:#e2e8f0">${esc(cmdInCluster)}</pre>
              <button type="button" class="btn xs" data-copy-k8s="1" style="position:absolute;top:6px;right:6px">📋 ${esc(t("v28CopyBtn", "Copy"))}</button>
            </div>
          </div>
          <div>
            <div style="font-weight:700;margin-bottom:4px">2. ${esc(t("v28K8sHelpExternal", "Connecting to an External Kubernetes / K3s Cluster"))}</div>
            <p class="hint" style="margin:0 0 6px">Create a read-only ServiceAccount token and paste your API URL (e.g. <code>https://192.168.0.101:6443</code>) + Bearer Token into the fields above:</p>
            <div style="position:relative">
              <pre style="margin:0;padding:10px;border-radius:8px;background:#0b1120;border:1px solid #334155;overflow:auto;font-size:11.5px;color:#e2e8f0">${esc(cmdExternal)}</pre>
              <button type="button" class="btn xs" data-copy-k8s="2" style="position:absolute;top:6px;right:6px">📋 ${esc(t("v28CopyBtn", "Copy"))}</button>
            </div>
          </div>
        </div>
      </div>
    `;
    bd.style.display = "flex";
    bd.querySelector("#v24-k8s-help-close")?.addEventListener("click", () => { bd.style.display = "none"; });
    bd.querySelectorAll("[data-copy-k8s]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const txt = btn.dataset.copyK8s === "1" ? cmdInCluster : cmdExternal;
        navigator.clipboard?.writeText(txt).then(() => {
          btn.textContent = "✓";
          setTimeout(() => { btn.textContent = `📋 ${t("v28CopyBtn", "Copy")}`; }, 1200);
        }).catch(() => {});
      });
    });
  }

  async function saveContainersConfig() {
    const dockerUrl = (document.getElementById("v24-docker-urls")?.value || "").trim();
    const k8sUrl = (document.getElementById("v24-k8s-url")?.value || "").trim();
    const k8sNamespace = (document.getElementById("v24-k8s-ns")?.value || "").trim();
    const k8sToken = (document.getElementById("v24-k8s-tok")?.value || "").trim();
    try {
      const r = await fetch("/api/v24/containers/config", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({ dockerEnabled: true, dockerUrl, k8sEnabled: true, k8sUrl, k8sNamespace, k8sToken }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.ok) throw new Error(j.error || `HTTP ${r.status}`);
      window.LanMapApp?.flashBanner?.(t("v24SavedOk", "✓ Saved."), 2500);
      loadContainersPanel();
    } catch (err) {
      window.LanMapApp?.flashBanner?.(`⚠ ${trMsg(err.message || err)}`, 4000);
    }
  }

  let lastContainersPayload = null;
  const containersPageState = new Map();
  const containersShowAllState = new Set();

  function renderContainersPanel() {
    const body = document.getElementById("v24-containers-body");
    if (!body || !lastContainersPayload) return;
    const j = lastContainersPayload;
    const PAGE_SIZE = 10;

    const renderPagedTable = (key, headingHtml, theadHtml, items, rowFn) => {
      const total = items.length;
      const needsPager = total > PAGE_SIZE;
      const isAll = containersShowAllState.has(key);
      const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
      const page = Math.max(1, Math.min(totalPages, containersPageState.get(key) || 1));
      const startIdx = isAll ? 0 : (page - 1) * PAGE_SIZE;
      const visible = isAll ? items : items.slice(startIdx, startIdx + PAGE_SIZE);
      const rangeEnd = Math.min(total, startIdx + visible.length);
      const pagerHtml = needsPager ? `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:6px;padding-top:6px;border-top:1px solid rgba(148,163,184,0.16)">
          ${isAll ? `
            <span class="hint" style="font-size:11px">1–${total} / ${total}</span>
            <button type="button" class="btn xs" data-cnt-toggle-all="${esc(key)}">${esc(t("v27SvcPaginate", "10 / page"))}</button>
          ` : `
            <div style="display:flex;align-items:center;gap:6px">
              <button type="button" class="btn xs" data-cnt-prev="${esc(key)}" ${page <= 1 ? "disabled" : ""}>◀</button>
              <span class="hint" style="font-size:11px">${esc(t("v27SvcPage", "Page"))} ${page}/${totalPages} (${startIdx + 1}–${rangeEnd} / ${total})</span>
              <button type="button" class="btn xs" data-cnt-next="${esc(key)}" ${page >= totalPages ? "disabled" : ""}>▶</button>
            </div>
            <button type="button" class="btn xs" data-cnt-toggle-all="${esc(key)}">${esc(t("v27SvcShowAll", "Show All"))} (${total})</button>
          `}
        </div>
      ` : "";
      return `${headingHtml}<table class="v24-table"><thead>${theadHtml}</thead><tbody>${visible.map(rowFn).join("")}</tbody></table>${pagerHtml}`;
    };

    const blocks = [];
    if (j.docker?.ok) {
      blocks.push(renderPagedTable(
        "docker",
        `<div><b>Docker</b> (${j.docker.running}/${j.docker.total})</div>`,
        `<tr><th>${esc(t("v24ColName", "Name"))}</th><th>${esc(t("v24ColImage", "Image"))}</th><th>${esc(t("v24ColState", "State"))}</th><th>${esc(t("v24ColPorts", "Ports"))}</th></tr>`,
        j.docker.containers || [],
        (c) => `<tr><td>${esc(c.name)}${c.host ? ` <small style="opacity:0.7">(${esc(c.host)})</small>` : ""}</td><td>${esc(c.image)}</td><td><span class="v24-pill ${c.running ? "ok" : "warn"}">${esc(c.state)}</span></td><td>${esc((c.ports || []).join(", "))}</td></tr>`
      ));
    }
    if (j.kubernetes?.ok) {
      blocks.push(renderPagedTable(
        "k8s",
        `<div style="margin-top:${blocks.length ? "10px" : "0"}"><b>Kubernetes</b> (${j.kubernetes.running}/${j.kubernetes.total})</div>`,
        `<tr><th>${esc(t("v24ColPod", "Pod"))}</th><th>${esc(t("v24ColNode", "Node"))}</th><th>${esc(t("v24ColStatus", "Status"))}</th><th>${esc(t("v24ColRestarts", "Restarts"))}</th></tr>`,
        j.kubernetes.pods || [],
        (p) => `<tr><td>${esc(p.namespace)}/${esc(p.name)}</td><td>${esc(p.nodeName)}</td><td><span class="v24-pill ${p.running ? "ok" : "warn"}">${esc(p.phase)} (${esc(p.ready)})</span></td><td>${p.restarts}</td></tr>`
      ));
    } else if ((j.config?.k8sUrl || (j.kubernetes?.error && !String(j.kubernetes.error).includes("not configured"))) && j.kubernetes?.error) {
      blocks.push(`<div class="v24-pill warn" style="margin-top:6px">⚠ Kubernetes: ${esc(trMsg(j.kubernetes.error))}</div>`);
    }
    body.innerHTML = blocks.length ? blocks.join("") : esc(t("v24NoContainers", "No Docker socket or Kubernetes API detected yet. Configure above or click ❓ K8s Help."));

    // Render TrueNAS SCALE Apps in its own dedicated side-by-side Stats card
    const tnCard = document.getElementById("v24-truenas-apps-card");
    const tnBody = document.getElementById("v24-truenas-apps-body");
    if (tnCard && tnBody) {
      if (j.truenas?.ok) {
        tnCard.classList.remove("hidden");
        tnBody.innerHTML = renderPagedTable(
          "truenas",
          `<div><b>TrueNAS SCALE</b> (${j.truenas.running}/${j.truenas.total})</div>`,
          `<tr><th>${esc(t("v24ColApp", "App"))}</th><th>${esc(t("v24ColVersion", "Version"))}</th><th>${esc(t("v24ColState", "State"))}</th><th>${esc(t("v24ColPorts", "Ports"))}</th></tr>`,
          j.truenas.apps || [],
          (a) => `<tr><td>${esc(a.name)}</td><td>${esc(a.version)}</td><td><span class="v24-pill ${a.running ? "ok" : "warn"}">${esc(a.state)}</span></td><td>${esc((a.ports || []).join(", "))}</td></tr>`
        );
      } else if (j.config?.truenasConfigured && j.truenas?.error) {
        tnCard.classList.remove("hidden");
        tnBody.innerHTML = `<div class="v24-pill warn">⚠ TrueNAS SCALE: ${esc(trMsg(j.truenas.error))}</div>`;
      } else {
        tnCard.classList.add("hidden");
      }
    }

    const bindPagers = (rootEl) => {
      if (!rootEl) return;
      rootEl.querySelectorAll("[data-cnt-prev]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const k = btn.dataset.cntPrev;
          containersPageState.set(k, Math.max(1, (containersPageState.get(k) || 1) - 1));
          renderContainersPanel();
        });
      });
      rootEl.querySelectorAll("[data-cnt-next]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const k = btn.dataset.cntNext;
          containersPageState.set(k, (containersPageState.get(k) || 1) + 1);
          renderContainersPanel();
        });
      });
      rootEl.querySelectorAll("[data-cnt-toggle-all]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const k = btn.dataset.cntToggleAll;
          if (containersShowAllState.has(k)) containersShowAllState.delete(k);
          else containersShowAllState.add(k);
          renderContainersPanel();
        });
      });
    };
    bindPagers(body);
    bindPagers(tnBody);
  }

  async function loadContainersPanel() {
    const body = document.getElementById("v24-containers-body");
    if (!body) return;
    try {
      const r = await fetch("/api/v24/containers");
      const j = await r.json();
      lastContainersPayload = j;
      const urlInp = document.getElementById("v24-docker-urls");
      if (urlInp && !urlInp.value && j.config?.dockerUrl) urlInp.value = j.config.dockerUrl;
      const k8sUrlInp = document.getElementById("v24-k8s-url");
      if (k8sUrlInp && !k8sUrlInp.value && j.config?.k8sUrl) k8sUrlInp.value = j.config.k8sUrl;
      const k8sNsInp = document.getElementById("v24-k8s-ns");
      if (k8sNsInp && !k8sNsInp.value && j.config?.k8sNamespace) k8sNsInp.value = j.config.k8sNamespace;
      const k8sTokInp = document.getElementById("v24-k8s-tok");
      if (k8sTokInp && j.config?.hasK8sToken) k8sTokInp.placeholder = "••••••••";
      renderContainersPanel();
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  let wolState = { groups: [], schedules: [] };

  async function loadWolPanel() {
    const body = document.getElementById("v24-wol-body");
    if (!body) return;
    try {
      const r = await fetch("/api/v24/wol-automation");
      const j = await r.json();
      if (j.ok) wolState = { groups: j.groups || [], schedules: j.schedules || [] };
    } catch (_) {}
    renderWolPanel(body);
  }

  function renderWolPanel(body) {
    const gHtml = (wolState.groups || []).map((g) => `
      <div class="v24-row" style="justify-content:space-between;padding:4px 8px;border:1px solid rgba(148,163,184,0.16);border-radius:8px">
        <span><b>${esc(g.name)}</b> <small>(${(g.macs || []).length} MAC)</small></span>
        <span>
          <button type="button" class="btn xs primary" data-wake-gid="${esc(g.id)}">⚡ ${esc(t("v24WakeNowBtn", "Wake Group"))}</button>
          <button type="button" class="btn xs" data-del-gid="${esc(g.id)}">✕</button>
        </span>
      </div>`).join("");
    const sHtml = (wolState.schedules || []).map((s) => `
      <div class="v24-row" style="justify-content:space-between;padding:4px 8px;border:1px solid rgba(148,163,184,0.16);border-radius:8px">
        <span>🕒 <b>${esc(s.timeHHMM)}</b> · ${esc(s.name)} <small>(${esc(s.mac || s.groupId)})</small></span>
        <button type="button" class="btn xs" data-del-sid="${esc(s.id)}">✕</button>
      </div>`).join("");
    body.innerHTML = (gHtml + sHtml) || `<div class="hint">${esc(t("v24NoWolItems", "No power groups or WoL schedules configured yet."))}</div>`;
    body.querySelectorAll("[data-wake-gid]").forEach((b) => b.addEventListener("click", async () => {
      const r = await fetch("/api/v24/wol-automation/wake-group", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ groupId: b.dataset.wakeGid }) });
      const j = await r.json().catch(() => ({}));
      window.LanMapApp?.flashBanner?.(j.ok ? `⚡ ${t("v24WolSent", "WoL sent")} (${j.sent})` : `⚠ ${trMsg(j.error || t("v24WolFailed", "WoL failed"))}`, 3000);
    }));
    body.querySelectorAll("[data-del-gid]").forEach((b) => b.addEventListener("click", async () => {
      wolState.groups = wolState.groups.filter((g) => g.id !== b.dataset.delGid);
      await saveWolState();
    }));
    body.querySelectorAll("[data-del-sid]").forEach((b) => b.addEventListener("click", async () => {
      wolState.schedules = wolState.schedules.filter((s) => s.id !== b.dataset.delSid);
      await saveWolState();
    }));
  }

  async function saveWolState() {
    await fetch("/api/v24/wol-automation", { method: "POST", headers: adminHeaders(), body: JSON.stringify(wolState) });
    renderWolPanel(document.getElementById("v24-wol-body"));
  }

  async function addWolGroup() {
    const name = (document.getElementById("v24-wol-gname")?.value || "").trim();
    const macs = (document.getElementById("v24-wol-gmacs")?.value || "").split(",").map((x) => x.trim().toUpperCase()).filter(Boolean);
    if (!name || !macs.length) return;
    wolState.groups.push({ id: `grp-${Date.now()}`, name, macs, nodeIds: [] });
    await saveWolState();
  }

  async function addWolSchedule() {
    const name = (document.getElementById("v24-wol-sname")?.value || "").trim() || "Wake Job";
    const mac = (document.getElementById("v24-wol-smac")?.value || "").trim().toUpperCase();
    const timeHHMM = document.getElementById("v24-wol-stime")?.value || "02:00";
    if (!mac) return;
    wolState.schedules.push({ id: `sch-${Date.now()}`, name, mac, timeHHMM, days: [0, 1, 2, 3, 4, 5, 6], enabled: true, lastRunDate: "" });
    await saveWolState();
  }

  async function runIperfPanel(e) {
    if (e && e.preventDefault) { e.preventDefault(); e.stopPropagation(); }
    const sv = document.getElementById("stats-view");
    const savedScroll = sv ? sv.scrollTop : 0;
    const out = document.getElementById("v24-perf-body");
    const ipEl = document.getElementById("v24-iperf-ip");
    const target = (ipEl?.value || "").trim();
    const port = Number(document.getElementById("v24-iperf-port")?.value) || 5201;
    if (!out) return;
    if (!target) {
      out.innerHTML = `<span class="v24-pill warn">⚠ ${esc(t("v24IperfIpPh", "iPerf3 server IP (e.g. 192.168.0.10)"))}</span>`;
      ipEl?.focus?.({ preventScroll: true });
      if (sv) sv.scrollTop = savedScroll;
      return;
    }
    out.textContent = t("v24RunningIperf", "Running iPerf3 test…");
    try {
      const r = await fetch("/api/v24/perf/iperf3", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ target, port, duration: 5 }) });
      const j = await r.json();
      if (j.ok) {
        out.innerHTML = `<span class="v24-pill ok">⬇ ${j.downloadMbps} Mbps</span> <span class="v24-pill ok">⬆ ${j.uploadMbps} Mbps</span> (${esc(j.target)}:${j.port})`;
      } else {
        out.innerHTML = `<span class="v24-pill warn">⚠ ${esc(trMsg(j.error || t("v24TestFailed", "Test failed")))}</span>`;
      }
    } catch (err) {
      out.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
    if (sv) sv.scrollTop = savedScroll;
  }

  async function runMeshPanel() {
    const out = document.getElementById("v24-perf-body");
    if (!out) return;
    out.textContent = t("v24RunningMesh", "Running multi-host ping matrix…");
    try {
      const r = await fetch("/api/v24/perf/mesh-ping", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ samples: 3 }) });
      const j = await r.json();
      const rows = (j.results || []).map((x) => `<tr><td>${esc(x.label)}</td><td>${esc(x.ip)}</td><td>${x.avgMs ?? "—"} ms</td><td>${x.jitterMs ?? "—"} ms</td><td><span class="v24-pill ${x.lossPct === 0 ? "ok" : "err"}">${x.lossPct}%</span></td></tr>`).join("");
      out.innerHTML = `<table class="v24-table"><thead><tr><th>${esc(t("v24ColHost", "Host"))}</th><th>IP</th><th>${esc(t("v24ColAvgRtt", "Avg RTT"))}</th><th>${esc(t("v24ColJitter", "Jitter"))}</th><th>${esc(t("v24ColLoss", "Loss"))}</th></tr></thead><tbody>${rows}</tbody></table>`;
    } catch (err) {
      out.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  async function loadExpiryPanel() {
    const body = document.getElementById("v24-expiry-body");
    if (!body) return;
    try {
      const r = await fetch("/api/v24/expiry-calendar");
      const j = await r.json();
      const evs = j.events || [];
      if (!evs.length) {
        body.textContent = t("v24NoExpiries", "No SSL certs, domains, firmware EOL, or warranty dates tracked yet.");
        return;
      }
      const rows = evs.map((e) => {
        const cls = e.urgency === "expired" || e.urgency === "critical" ? "err" : (e.urgency === "warning" ? "warn" : "ok");
        return `<tr><td>${esc(e.title)}</td><td>${esc(e.expiresOn)}</td><td><span class="v24-pill ${cls}">${e.daysRemaining}d</span></td><td>${esc(e.detail)}</td></tr>`;
      }).join("");
      body.innerHTML = `<table class="v24-table"><thead><tr><th>${esc(t("v24ColItem", "Item"))}</th><th>${esc(t("v24ColDate", "Date"))}</th><th>${esc(t("v24ColRemaining", "Remaining"))}</th><th>${esc(t("v24ColDetails", "Details"))}</th></tr></thead><tbody>${rows}</tbody></table>`;
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  // -------------------------------------------------------------------------
  // 4. Settings Card: Nokia NSP / SR Linux Switch API + Container APIs
  // -------------------------------------------------------------------------
  function mountSettingsCards() {
    const settingsGrid = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!settingsGrid || document.getElementById("settings-nokia-card")) return;

    const nokiaCard = document.createElement("div");
    nokiaCard.id = "settings-nokia-card";
    nokiaCard.className = "settings-card";
    nokiaCard.dataset.settingsCat = "switches";
    let curCat = "hub";
    try { curCat = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    if (curCat !== "all" && curCat !== "switches") nokiaCard.classList.add("hidden");
    nokiaCard.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px">
          <h2>📡 ${esc(t("v24NokiaTitle", "Nokia NSP / SR OS / SR Linux Switch API"))}</h2>
          <span class="badge" id="v24-nokia-badge">NSP RESTCONF / SR Linux</span>
        </div>
        <label class="chk" style="margin:0"><input type="checkbox" id="v24-nokia-enabled" /><span>${esc(window.LanMapI18n?.t?.("textMap.Enable Integration", "Enable Integration") || "Enable Integration")}</span></label>
      </div>
      <p class="hint">${esc(t("v24NokiaHint", "Connect to Nokia Network Services Platform (NSP REST Gateway + RESTCONF) or Nokia SR Linux JSON-RPC switches."))}</p>
      <p class="hint" id="v24-nokia-sros-hint" data-nk-modes="sros">${esc(t("v24NokiaSrosHint", "SR OS mode reads 7210 SAS, 7250 IXR, 7705 SAR and 7750 SR devices over SNMP v2c with a read-only community. Enter several hosts separated by commas. Ports, LLDP neighbours and links between the devices are added to the map. For 7250 IXR models that run SR Linux, use SR Linux mode."))}</p>
      <div class="v24-grid">
        <div class="field"><label>${esc(t("v24LblMode", "Mode"))}</label><select id="v24-nokia-mode"><option value="nsp">Nokia NSP (RESTCONF)</option><option value="srlinux">Nokia SR Linux (JSON-RPC)</option><option value="sros">Nokia SR OS / SAS-OS (SNMP)</option></select></div>
        <div class="field"><label>${esc(t("v24LblHostIp", "Host / IP"))}</label><input id="v24-nokia-host" type="text" placeholder="nsp.local / 192.168.0.20" /></div>
        <div class="field"><label>${esc(t("v24LblPort", "Port"))}</label><input id="v24-nokia-port" type="number" placeholder="443" /></div>
        <div class="field" data-nk-modes="nsp srlinux"><label>${esc(t("v24LblUser", "Username"))}</label><input id="v24-nokia-user" type="text" placeholder="admin" /></div>
        <div class="field" data-nk-modes="nsp srlinux"><label>${esc(t("v24LblPass", "Password"))}</label><input id="v24-nokia-pass" type="password" placeholder="••••••••" /></div>
        <div class="field" data-nk-modes="nsp srlinux"><label>${esc(t("v24LblToken", "Bearer Token (optional)"))}</label><input id="v24-nokia-tok" type="password" placeholder="${esc(t("v24TokenPh", "Optional API token"))}" /></div>
        <div class="field" data-nk-modes="sros"><label>${esc(t("v24LblCommunity", "SNMP community"))}</label><input id="v24-nokia-community" type="password" autocomplete="off" placeholder="••••••••" /></div>
        <div class="field" data-nk-modes="sros"><label>${esc(t("v73NkPoll", "Poll service state"))}</label><select id="v24-nokia-poll">
          <option value="0">${esc(t("v73NkPollOff", "Only when syncing"))}</option>
          ${[1, 5, 15, 30, 60].map((m) => `<option value="${m}">${esc(t("v73NkEvery", "Every {n} min").replace("{n}", m))}</option>`).join("")}
        </select></div>
      </div>
      <div data-nk-modes="sros" style="display:flex;flex-direction:column;gap:4px;margin-top:8px">
        <label class="chk" style="margin:0"><input type="checkbox" id="v24-nokia-timetra" checked /><span>${esc(t("v73NkTimetra", "Monitor services, SAPs, SDPs, LSPs, LDP and RSVP (TIMETRA MIBs)"))}</span></label>
        <label class="chk" style="margin:0"><input type="checkbox" id="v24-nokia-alert" checked /><span>${esc(t("v73NkAlert", "Alert when a service, SAP, SDP, LSP or LDP session changes state"))}</span></label>
        <p class="hint" style="margin:2px 0 0">${esc(t("v73NkTrapHint", "Traps: send the routers' SNMP traps to this server (UDP 1162) and start the SNMP trap receiver; add an 'SNMP Trap Received' trigger to a flow to act on them."))}</p>
      </div>
      <div class="v24-row" style="margin-top:10px">
        <button type="button" class="btn primary" id="v24-nokia-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn" id="v24-nokia-test">🔌 ${esc(t("v24TestBtn", "Test Connection"))}</button>
        <button type="button" class="btn" id="v24-nokia-sync">☁ ${esc(t("v24NokiaSyncBtn", "Sync Nokia Now"))}</button>
        <button type="button" class="btn" id="v24-nokia-svc" data-nk-modes="sros">📊 ${esc(t("v73NkSvcBtn", "Services & LSPs"))}</button>
      </div>
      <div class="hint" id="v24-nokia-msg"></div>
    `;
    settingsGrid.appendChild(nokiaCard);

    // Show only the fields the selected mode uses (SR OS mode talks SNMP: community instead of user/password).
    const applyNokiaMode = () => {
      const mode = document.getElementById("v24-nokia-mode")?.value || "nsp";
      nokiaCard.querySelectorAll("[data-nk-modes]").forEach((el) => {
        el.classList.toggle("hidden", !el.dataset.nkModes.split(" ").includes(mode));
      });
      const hostEl = document.getElementById("v24-nokia-host");
      if (hostEl) hostEl.placeholder = mode === "sros" ? "192.0.2.10, 192.0.2.11" : "nsp.local / 192.168.0.20";
      const portEl = document.getElementById("v24-nokia-port");
      if (portEl) portEl.placeholder = mode === "sros" ? "161" : "443";
    };
    nokiaCard.querySelector("#v24-nokia-mode")?.addEventListener("change", applyNokiaMode);
    applyNokiaMode();

    const readNokiaForm = () => ({
      enabled: Boolean(document.getElementById("v24-nokia-enabled")?.checked),
      mode: document.getElementById("v24-nokia-mode")?.value || "nsp",
      host: document.getElementById("v24-nokia-host")?.value || "",
      port: Number(document.getElementById("v24-nokia-port")?.value) || (document.getElementById("v24-nokia-mode")?.value === "sros" ? 161 : 443),
      username: document.getElementById("v24-nokia-user")?.value || "",
      community: document.getElementById("v24-nokia-community")?.value || "",
      password: document.getElementById("v24-nokia-pass")?.value || "",
      bearerToken: document.getElementById("v24-nokia-tok")?.value || "",
      timetra: document.getElementById("v24-nokia-timetra")?.checked !== false,
      alertOnChange: document.getElementById("v24-nokia-alert")?.checked !== false,
      pollMin: Number(document.getElementById("v24-nokia-poll")?.value || 0),
    });
    const syncNokiaBadge = (enabled) => {
      const b = document.getElementById("v24-nokia-badge");
      if (!b) return;
      b.className = enabled ? "badge ok" : "badge";
      b.textContent = enabled ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured");
    };
    fetch("/api/v24/nokia").then((r) => r.json()).then((j) => {
      if (!j.ok || !j.config) return;
      const c = j.config;
      const en = Boolean(c.enabled && c.host);
      if (document.getElementById("v24-nokia-enabled")) document.getElementById("v24-nokia-enabled").checked = en;
      syncNokiaBadge(en);
      if (document.getElementById("v24-nokia-mode")) document.getElementById("v24-nokia-mode").value = c.mode || "nsp";
      applyNokiaMode();
      if (document.getElementById("v24-nokia-host")) document.getElementById("v24-nokia-host").value = c.host || "";
      if (document.getElementById("v24-nokia-port")) document.getElementById("v24-nokia-port").value = (c.host && c.port) ? c.port : "";
      if (document.getElementById("v24-nokia-user")) document.getElementById("v24-nokia-user").value = c.username || "";
      if (document.getElementById("v24-nokia-timetra")) document.getElementById("v24-nokia-timetra").checked = c.timetra !== false;
      if (document.getElementById("v24-nokia-alert")) document.getElementById("v24-nokia-alert").checked = c.alertOnChange !== false;
      if (document.getElementById("v24-nokia-poll")) document.getElementById("v24-nokia-poll").value = String(c.pollMin ?? 5);
    }).catch(() => syncNokiaBadge(false));

    nokiaCard.querySelector("#v24-nokia-enabled")?.addEventListener("change", (ev) => syncNokiaBadge(Boolean(ev.target.checked)));
    nokiaCard.querySelector("#v24-nokia-save")?.addEventListener("click", async () => {
      const msg = document.getElementById("v24-nokia-msg");
      const form = readNokiaForm();
      const r = await fetch("/api/v24/nokia/save", { method: "POST", headers: adminHeaders(), body: JSON.stringify(form) });
      const j = await r.json().catch(() => ({}));
      if (j.ok) syncNokiaBadge(Boolean(form.enabled));
      if (msg) msg.textContent = j.ok ? t("v24SavedOk", "✓ Saved.") : `⚠ ${j.error || "Failed"}`;
    });
    nokiaCard.querySelector("#v24-nokia-test")?.addEventListener("click", async () => {
      const msg = document.getElementById("v24-nokia-msg");
      if (msg) msg.textContent = t("v24Testing", "Testing…");
      const r = await fetch("/api/v24/nokia/test", { method: "POST", headers: adminHeaders(), body: JSON.stringify(readNokiaForm()) });
      const j = await r.json().catch(() => ({}));
      const firstErr = j.ok && j.errors?.length ? ` · ⚠ ${j.errors[0].host}: ${window.LanMapI18n?.translateMsg?.(j.errors[0].error) ?? j.errors[0].error}` : "";
      if (msg) msg.textContent = j.ok ? `✓ ${j.mode.toUpperCase()}: ${j.onlineCount}/${j.elementCount} NE · ${j.portsUp}/${j.portsTotal} ports${firstErr}` : `⚠ ${j.error || "Failed"}`;
    });
    const runNokiaSync = async (importUnmatched = false) => {
      const msg = document.getElementById("v24-nokia-msg");
      if (msg) msg.textContent = importUnmatched ? t("v24NokiaImporting", "Importing Nokia elements…") : t("v24NokiaSyncing", "Syncing Nokia elements…");
      try {
        const r = await fetch("/api/v24/nokia/sync", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ ...readNokiaForm(), importUnmatched: !!importUnmatched }),
        });
        const j = await r.json().catch(() => ({}));
        if (!r.ok || !j.ok) throw new Error(j.error || `HTTP ${r.status}`);
        if (j.topology && window.LanMapApp?.applyLiveTopology) window.LanMapApp.applyLiveTopology(j.topology);
        const total = j.snapshot?.elementCount || 0;
        const impTxt = j.imported ? `, imported ${j.imported}` : "";
        if (msg) {
          msg.textContent = `✓ Synced Nokia: matched ${j.matched || 0}${impTxt} of ${total} NE(s).`;
          const sc = (j.snapshot?.elements || []).map((e) => e.srosCounts).filter(Boolean);
          if (sc.length) {
            const sum = (k) => sc.reduce((a, c) => a + (Number(c[k]) || 0), 0);
            msg.textContent += ` ${sum("services")} svc (${sum("servicesDown")} down) · ${sum("saps")} SAP (${sum("sapsDown")} down) · ${sum("sdpBinds")} SDP-bind (${sum("mtuMismatches")} MTU) · ${sum("lsps")} LSP (${sum("lspsDown")} down).`;
          }
          if (j.snapshot?.mode === "sros") {
            msg.textContent += " " + t("v24NokiaAttachedMsg", "{n} device(s) placed on their Nokia ports; {u} MAC address(es) without a known IP skipped.")
              .replace("{n}", j.devicesAttached || 0).replace("{u}", j.unknownMacs || 0);
          }
          if (Number(j.unmatched || 0) > 0) {
            const wrap = document.createElement("div");
            wrap.style.cssText = "margin-top:8px;display:flex;flex-wrap:wrap;align-items:center;gap:8px";
            const sp = document.createElement("span");
            sp.textContent = t("genericImportPrompt", "{n} device(s) are not on your map yet. Import them now?").replace("{n}", j.unmatched);
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "btn xs primary";
            btn.textContent = t("nebulaImportBtn", "Import {n} device(s)").replace("{n}", j.unmatched);
            btn.addEventListener("click", () => runNokiaSync(true));
            wrap.appendChild(sp);
            wrap.appendChild(btn);
            msg.appendChild(wrap);
            const sample = Array.isArray(j.unmatchedSample) ? j.unmatchedSample : [];
            if (sample.length) {
              const ul = document.createElement("div");
              ul.className = "hint";
              ul.style.cssText = "margin-top:6px;font-size:11px;line-height:1.5;white-space:pre-line";
              ul.textContent = sample.map((s) => `• ${s.name || s.model || "?"}${s.model && s.name ? ` (${s.model})` : ""}${s.ip ? ` · ${s.ip}` : ""}`).join("\n");
              msg.appendChild(ul);
            }
          }
        }
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err?.message || String(err)}`;
      }
    };
    nokiaCard.querySelector("#v24-nokia-sync")?.addEventListener("click", () => runNokiaSync(false));
    nokiaCard.querySelector("#v24-nokia-svc")?.addEventListener("click", () => openNokiaServices());
  }

  // Nokia SR OS: services, SAPs, SDP bindings, SDPs, LSPs, LDP / RSVP (TIMETRA MIBs), from the last poll.
  const fmtBps = (v) => {
    if (v === null || v === undefined) return "—";
    const u = ["b/s", "kb/s", "Mb/s", "Gb/s", "Tb/s"];
    let n = Number(v) || 0, i = 0;
    while (n >= 1000 && i < u.length - 1) { n /= 1000; i++; }
    return `${n >= 100 || i === 0 ? Math.round(n) : n.toFixed(1)} ${u[i]}`;
  };
  const fmtOct = (v) => {
    if (v === null || v === undefined) return "—";
    const u = ["B", "KB", "MB", "GB", "TB", "PB"];
    let n = Number(v) || 0, i = 0;
    while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
    return `${i === 0 ? n : n.toFixed(1)} ${u[i]}`;
  };
  async function openNokiaServices() {
    let modal = document.getElementById("v73-nk-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v73-nk-modal";
      modal.className = "modal-backdrop";
      document.body.appendChild(modal);
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("open"); });
    }
    const st = { tab: "svc", q: "", bad: false, data: null };
    const pill = (admin, oper, reason) => {
      if (admin === "down") return `<span class="badge" style="opacity:.75">admin down</span>`;
      const ok = oper === "up" || oper === "operational" || oper === "active";
      return `<span class="badge ${ok ? "ok" : "bad"}" style="${ok ? "" : "background:rgba(239,68,68,.15);color:#f87171"}">${esc(oper || "?")}${reason ? ` · ${esc(reason)}` : ""}</span>`;
    };
    const isBad = (x) => x.admin !== "down" && !["up", "operational", "active"].includes(x.oper ?? x.state);
    const tabs = [
      ["svc", t("v73NkTabSvc", "Services")], ["sap", "SAPs"], ["bind", t("v73NkTabBind", "SDP bindings")],
      ["sdp", "SDPs"], ["lsp", "LSPs"], ["sig", "LDP / RSVP"], ["ev", t("v73NkTabEvents", "Changes")],
    ];
    const H = {
      name: t("v73NkColName", "Name"), type: t("v73NkColType", "Type"), state: t("v73NkColState", "State"), node: t("v73NkColRouter", "Router"),
      traffic: t("v73NkColTraffic", "Traffic in / out"), drops: t("v73NkColDrops", "Dropped in / out"), labels: t("v73NkColLabels", "VC labels in / out"),
      far: t("v73NkColFarEnd", "Far end"), paths: t("v73NkColPaths", "Paths"), peer: t("v73NkColPeer", "Peer"),
    };
    const table = (head, rows) => `<table class="data-table" style="width:100%;font-size:12px"><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.join("") || `<tr><td colspan="${head.length}" class="hint">—</td></tr>`}</tbody></table>`;
    const render = () => {
      const d = st.data || {};
      const hosts = Object.values(d.hosts || {});
      const all = (k) => hosts.flatMap((h) => (h[k] || []).map((x) => ({ ...x, _node: h.name || h.host })));
      const q = st.q.trim().toLowerCase();
      const pick = (arr) => {
        let out = arr.filter((x) => !q || JSON.stringify(x).toLowerCase().includes(q));
        if (st.bad) out = out.filter((x) => isBad(x) || x.mtuMismatch);
        return out;
      };
      const cap = (arr) => arr.slice(0, 500);
      let body = "";
      let shown = 0, total = 0;
      const count = (arr) => { total = arr.length; shown = Math.min(500, arr.length); return cap(arr); };
      if (st.tab === "svc") {
        body = table([H.node, "ID", H.name, H.type, "MTU", "SAPs", "SDPs", H.state], count(pick(all("services"))).map((x) =>
          `<tr><td>${esc(x._node)}</td><td>${esc(x.id)}</td><td>${esc(x.name)}${x.descr ? `<div class="hint">${esc(x.descr)}</div>` : ""}</td><td>${esc(x.type)}</td><td>${esc(x.mtu || "—")}</td><td>${esc(x.saps)}</td><td>${esc(x.sdps)}</td><td>${pill(x.admin, x.oper)}</td></tr>`));
      } else if (st.tab === "sap") {
        body = table([H.node, "SAP", t("v73NkTabSvc", "Services"), "QoS in/out", H.traffic, H.drops, H.state], count(pick(all("saps"))).map((x) => {
          const qd = (x.queues || []).filter((qq) => qq.dropOctets > 0).map((qq) => `${qq.dir} q${qq.queue}: ${fmtOct(qq.dropOctets)}`).join(", ");
          return `<tr><td>${esc(x._node)}</td><td><code>${esc(x.sap)}</code>${x.descr ? `<div class="hint">${esc(x.descr)}</div>` : ""}</td><td>${esc(x.service)}</td><td>${esc(x.ingQos)} / ${esc(x.egrQos)}</td><td>${fmtBps(x.inBps)} / ${fmtBps(x.outBps)}<div class="hint">${fmtOct(x.inOctets)} / ${fmtOct(x.outOctets)}</div></td><td>${fmtOct(x.inDropOctets)} / ${fmtOct(x.outDropOctets)}${qd ? `<div class="hint">${esc(qd)}</div>` : ""}</td><td>${pill(x.admin, x.oper, x.operReason)}</td></tr>`;
        }));
      } else if (st.tab === "bind") {
        body = table([H.node, "SDP:VC", t("v73NkTabSvc", "Services"), H.type, H.far, H.labels, H.traffic, H.state], count(pick(all("sdpBinds"))).map((x) =>
          `<tr><td>${esc(x._node)}</td><td><code>${esc(x.bind)}</code></td><td>${esc(x.service)}</td><td>${esc(x.type)} · ${esc(x.vcType)}</td><td>${esc(x.farEnd || "—")}</td><td>${esc(x.ingLabel)} / ${esc(x.egrLabel)}</td><td>${fmtBps(x.inBps)} / ${fmtBps(x.outBps)}</td><td>${pill(x.admin, x.oper)}${x.mtuMismatch ? ` <span class="badge" style="background:rgba(245,158,11,.18);color:#f59e0b">${esc(t("v73NkMtu", "MTU mismatch"))}</span>` : ""}${(x.flags || []).length ? `<div class="hint">${esc(x.flags.join(", "))}</div>` : ""}</td></tr>`));
      } else if (st.tab === "sdp") {
        body = table([H.node, "SDP", H.far, H.type, "MTU", H.state], count(pick(all("sdps"))).map((x) =>
          `<tr><td>${esc(x._node)}</td><td>${esc(x.id)}${x.descr ? `<div class="hint">${esc(x.descr)}</div>` : ""}</td><td>${esc(x.farEnd || "—")}</td><td>${esc(x.delivery)}</td><td>${esc(x.operMtu || "—")} / ${esc(x.adminMtu || "auto")}</td><td>${pill(x.admin, x.oper, x.operReason)}${(x.flags || []).length ? `<div class="hint">${esc(x.flags.join(", "))}</div>` : ""}</td></tr>`));
      } else if (st.tab === "lsp") {
        body = table([H.node, "LSP", H.type, H.far, H.paths, H.state], count(pick(all("lsps"))).map((x) =>
          `<tr><td>${esc(x._node)}</td><td>${esc(x.name)}${x.adaptive || x.autoBandwidth ? `<div class="hint">${x.adaptive ? "adaptive" : ""}${x.adaptive && x.autoBandwidth ? " · " : ""}${x.autoBandwidth ? "auto-bandwidth" : ""}</div>` : ""}</td><td>${esc(x.type)}</td><td>${esc(x.from || "?")} → ${esc(x.to || "?")}</td><td>${(x.paths || []).map((pth) => `<div>${esc(pth.type)}: ${esc(pth.state)} · ${esc(pth.oper)} · ${esc(pth.operBwMbps || pth.bwMbps || 0)} Mb/s${pth.failCode > 1 ? ` · fail ${esc(pth.failCode)}` : ""}</div>`).join("") || "—"}</td><td>${pill(x.admin, x.oper)}</td></tr>`));
      } else if (st.tab === "sig") {
        const ldp = pick(all("ldpSessions").map((x) => ({ ...x, oper: x.state })));
        const rs = pick(all("rsvpSessions").map((x) => ({ ...x, oper: x.state })));
        const rn = pick(all("rsvpNeighbors"));
        total = ldp.length + rs.length + rn.length; shown = Math.min(500, ldp.length) + Math.min(500, rs.length) + Math.min(500, rn.length);
        body = `<h4 style="margin:6px 0">LDP</h4>` + table([H.node, H.peer, H.type, H.state], cap(ldp).map((x) => `<tr><td>${esc(x._node)}</td><td>${esc(x.peer)}${x.peerAddr ? ` · ${esc(x.peerAddr)}` : ""}</td><td>${esc(x.adjacency || "—")}</td><td>${pill("up", x.state)}</td></tr>`))
          + `<h4 style="margin:10px 0 6px">RSVP</h4>` + table([H.node, H.name, H.far, H.state], cap(rs).map((x) => `<tr><td>${esc(x._node)}</td><td>${esc(x.name)}</td><td>${esc(x.endpoint || "—")}</td><td>${pill("up", x.state)}</td></tr>`))
          + table([H.node, H.peer, "IF", H.state], cap(rn).map((x) => `<tr><td>${esc(x._node)}</td><td>${esc(x.address)}</td><td>${esc(x.interface || x.ifIndex)}</td><td>${pill("up", x.oper)}</td></tr>`));
      } else {
        const ev = (d.events || []).filter((e) => !q || JSON.stringify(e).toLowerCase().includes(q));
        total = ev.length; shown = Math.min(500, ev.length);
        body = table(["", H.node, ""], cap(ev).map((e) => `<tr><td style="white-space:nowrap">${esc(String(e.ts || "").replace("T", " ").slice(0, 19))}</td><td>${esc(e.node)}</td><td><span style="color:${e.severity === "critical" ? "#f87171" : e.severity === "warn" ? "#f59e0b" : "#34d399"}">●</span> ${esc(e.summary)}</td></tr>`));
      }
      const notes = hosts.map((h) => {
        if (h.error) return `⚠ ${esc(h.name || h.host)}: ${esc(h.error)}`;
        const miss = Object.entries(h.answered || {}).filter(([, v]) => !v).map(([k]) => k);
        const polled = t("v73NkPolled", "Polled {t}").replace("{t}", String(h.polledAt || "").replace("T", " ").slice(0, 19));
        return `${esc(h.name || h.host)} · ${esc(polled)}${miss.length ? ` · ${esc(t("v73NkNotAnswered", "not answered: {t}").replace("{t}", miss.join(", ")))}` : ""}`;
      }).join("<br>");
      modal.querySelector("#v73-nk-body").innerHTML = hosts.length
        ? `<div class="hint" style="margin-bottom:6px">${notes}</div>${total > shown ? `<div class="hint">${esc(t("v73NkShowing", "Showing {n} of {t}").replace("{n}", shown).replace("{t}", total))}</div>` : ""}${body}`
        : `<p class="hint">${esc(t("v73NkNoData", "No data yet. Save the settings and press Sync Nokia Now (SR OS mode)."))}</p>`;
      modal.querySelectorAll("[data-nk-tab]").forEach((b) => b.classList.toggle("primary", b.dataset.nkTab === st.tab));
    };
    modal.innerHTML = `
      <div class="modal-card" style="max-width:1180px;width:96%;max-height:90vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>📊 ${esc(t("v73NkSvcTitle", "Nokia SR OS services"))}</h3>
          <button type="button" class="btn xs" id="v73-nk-close">✕</button>
        </div>
        <div style="padding:10px 14px;display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          ${tabs.map(([k, l]) => `<button type="button" class="btn xs" data-nk-tab="${k}">${esc(l)}</button>`).join("")}
          <input id="v73-nk-q" type="search" placeholder="${esc(t("v73NkFilter", "Filter…"))}" style="margin-left:auto;width:180px" />
          <label class="chk" style="margin:0"><input type="checkbox" id="v73-nk-bad" /><span>${esc(t("v73NkProblems", "Only problems"))}</span></label>
          <button type="button" class="btn xs" id="v73-nk-refresh">↻ ${esc(t("v73NkRefresh", "Refresh"))}</button>
        </div>
        <div id="v73-nk-body" style="padding:0 14px 14px;overflow:auto"></div>
      </div>`;
    modal.classList.add("open");
    modal.querySelector("#v73-nk-close").addEventListener("click", () => modal.classList.remove("open"));
    modal.querySelectorAll("[data-nk-tab]").forEach((b) => b.addEventListener("click", () => { st.tab = b.dataset.nkTab; render(); }));
    modal.querySelector("#v73-nk-q").addEventListener("input", (e) => { st.q = e.target.value; render(); });
    modal.querySelector("#v73-nk-bad").addEventListener("change", (e) => { st.bad = e.target.checked; render(); });
    const load = async () => {
      try {
        const r = await fetch("/api/v24/nokia/services", { headers: adminHeaders() });
        st.data = await r.json();
      } catch (e) { st.data = { hosts: {}, events: [] }; }
      render();
    };
    modal.querySelector("#v73-nk-refresh").addEventListener("click", load);
    await load();
  }

  // -------------------------------------------------------------------------
  // 5. Dedicated Services Page (Per-Device Breakdown with Clickable Links)
  // -------------------------------------------------------------------------
  const WEB_PORTS = new Set([80, 443, 3000, 3001, 5000, 5001, 7878, 8000, 8006, 8080, 8081, 8096, 8123, 8443, 8888, 8989, 9000, 9090, 9100, 9443, 30030, 32400]);
  const HTTPS_PORTS = new Set([443, 5001, 8006, 8443, 9443]);
  const PORT_NAMES = {
    22: "SSH", 53: "DNS", 80: "HTTP", 443: "HTTPS", 445: "SMB", 548: "AFP", 1883: "MQTT",
    3000: "Grafana / Web", 3001: "Uptime Kuma", 3306: "MySQL", 3389: "RDP", 5000: "Web / NAS",
    5001: "NAS HTTPS", 5432: "PostgreSQL", 6379: "Redis", 7878: "Radarr", 8000: "HTTP Alt",
    8006: "Proxmox VE", 8080: "HTTP Proxy / Web", 8096: "Jellyfin", 8123: "Home Assistant",
    8443: "HTTPS Admin", 8989: "Sonarr", 9000: "Portainer / Web", 9090: "Prometheus / Cockpit",
    9100: "Node Exporter", 9443: "Portainer HTTPS", 32400: "Plex Media Server",
  };

  let servicesFilter = "";
  let servicesDeepScan = false;
  let servicesRefreshing = false;
  let cachedContainers = null;
  let servicesProbeState = { active: false, status: "", text: "", pct: 0, elapsed: "" };
  let servicesProbeHideTimer = null;

  async function runServicesQuickRefresh() {
    if (servicesRefreshing || servicesProbeState.active) return;
    servicesRefreshing = true;
    renderServicesTab(false);
    try {
      const [scanResp, contResp] = await Promise.all([
        fetch("/api/quick-scan", { method: "POST", headers: adminHeaders() }).catch(() => null),
        fetch("/api/v24/containers").catch(() => null),
      ]);
      if (scanResp && scanResp.ok) {
        const res = await scanResp.json().catch(() => null);
        const topo = res?.topology || (Array.isArray(res?.nodes) ? res : null);
        if (topo && Array.isArray(topo.nodes)) {
          const app = window.LanMapApp;
          app?.mergeServerSnapshot?.(topo, { version: topo.meta?.version });
          const dataNodes = app?.getData?.()?.nodes || [];
          const freshById = new Map(topo.nodes.map((n) => [n.id, n]));
          for (const n of dataNodes) {
            const f = freshById.get(n.id);
            if (f) {
              if (typeof f.online === "boolean") n.online = f.online;
              if (Array.isArray(f.ports)) n.ports = f.ports;
              if (Array.isArray(f.services)) n.services = f.services;
            }
          }
          app?.saveData?.(false);
          app?.render?.();
        }
      }
      if (contResp && contResp.ok) {
        const cont = await contResp.json().catch(() => null);
        if (cont) cachedContainers = cont;
      }
    } finally {
      servicesRefreshing = false;
      renderServicesTab(false);
    }
  }

  function renderProbeBannerHtml() {
    if (!servicesProbeState.active && !servicesProbeState.status) return "";
    const cls = servicesProbeState.active ? "running" : (servicesProbeState.status || "");
    const pct = Math.max(5, Math.min(100, Number(servicesProbeState.pct) || 0));
    return `
      <div class="v24-prog-wrap ${cls}" id="v24-svc-progress">
        <div class="v24-prog-meta">
          <span id="v24-svc-prog-text">${esc(servicesProbeState.text)}</span>
          <span id="v24-svc-prog-time" style="color:var(--muted,#94a3b8);font-family:ui-monospace,monospace">${esc(servicesProbeState.elapsed)}</span>
        </div>
        <div class="v24-prog-track"><div class="v24-prog-fill" id="v24-svc-prog-fill" style="width:${pct}%"></div></div>
      </div>
    `;
  }

  async function runServicesPageProbe() {
    if (servicesProbeState.active) return;
    if (servicesProbeHideTimer) { clearTimeout(servicesProbeHideTimer); servicesProbeHideTimer = null; }
    const startTs = performance.now();
    const isDeep = !!servicesDeepScan;
    servicesProbeState = {
      active: true,
      status: "running",
      text: isDeep
        ? `⏳ ${t("v24DeepScanningMsg", "Deep scanning 65+ known ports across online devices (this may take a while)…")}`
        : `⏳ ${t("probingServices", "Probing homelab services (HTTP/TCP)...")}`,
      pct: 10,
      elapsed: "0.0s",
    };
    renderServicesTab(false);

    const tick = setInterval(() => {
      const sec = (performance.now() - startTs) / 1000;
      // Smoothly ease toward 92% while waiting for backend probe to finish
      const tau = isDeep ? 12.0 : 3.5;
      const pct = Math.min(92, Math.round(10 + 82 * (1 - Math.exp(-sec / tau))));
      servicesProbeState.pct = pct;
      servicesProbeState.elapsed = `${sec.toFixed(1)}s`;
      const fill = document.getElementById("v24-svc-prog-fill");
      const tm = document.getElementById("v24-svc-prog-time");
      if (fill) fill.style.width = `${pct}%`;
      if (tm) tm.textContent = servicesProbeState.elapsed;
    }, 150);

    try {
      const [probeResp, contResp] = await Promise.all([
        fetch("/api/service-check", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ deep: isDeep }),
        }),
        fetch("/api/v24/containers").catch(() => null),
      ]);
      if (contResp && contResp.ok) {
        try { cachedContainers = await contResp.json(); } catch (_) {}
      }
      if (!probeResp.ok) throw new Error(`HTTP ${probeResp.status}`);
      const res = await probeResp.json();
      if (!res.ok || !res.topology) throw new Error(res.error || t("probeFailed", "Service probe failed"));

      const app = window.LanMapApp;
      app?.mergeServerSnapshot?.(res.topology, { version: res.topology.meta?.version });
      const dataNodes = app?.getData?.()?.nodes || [];
      const freshById = new Map((res.topology.nodes || []).map((n) => [n.id, n]));
      for (const n of dataNodes) {
        const f = freshById.get(n.id);
        if (f && Array.isArray(f.services)) n.services = f.services;
        if (f && Array.isArray(f.ports)) n.ports = f.ports;
      }
      app?.saveData?.(false);
      app?.render?.();

      const secs = ((Number(res.durationMs) || (performance.now() - startTs)) / 1000).toFixed(1);
      servicesProbeState = {
        active: false,
        status: "ok",
        text: `✓ ${t("probedWord", "🩺 Probed")} ${res.checked || 0} ${t("servicesWord", "service(s) in")} ${secs}s: ${res.up || 0} ${t("svcUpWord", "up")}, ${res.down || 0} ${t("svcDownWord", "down")}`,
        pct: 100,
        elapsed: `${secs}s`,
      };
    } catch (err) {
      const secs = ((performance.now() - startTs) / 1000).toFixed(1);
      servicesProbeState = {
        active: false,
        status: "err",
        text: `⚠ ${t("probeFailed", "Service probe failed")}: ${err.message}`,
        pct: 100,
        elapsed: `${secs}s`,
      };
    } finally {
      clearInterval(tick);
      renderServicesTab(false);
      servicesProbeHideTimer = setTimeout(() => {
        if (!servicesProbeState.active) {
          servicesProbeState = { active: false, status: "", text: "", pct: 0, elapsed: "" };
          document.getElementById("v24-svc-progress")?.remove();
        }
      }, 9000);
    }
  }

  async function renderServicesTab(forceFetch = false) {
    const view = document.getElementById("services-view");
    if (!view) return;
    ensureStyles();
    if (forceFetch || !cachedContainers) {
      try {
        const r = await fetch("/api/v24/containers");
        if (r.ok) cachedContainers = await r.json();
      } catch (_) {}
    }
    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    const perDevice = [];
    const byIp = new Map();

    for (const n of nodes) {
      const ip = (n.ips || [])[0] || n.ip || "";
      const items = [];
      const seenKey = new Set();
      const pushSvc = (name, port, url, state, kind) => {
        const key = `${name}|${port || ""}|${url || ""}`;
        if (seenKey.has(key)) return;
        seenKey.add(key);
        items.push({ name, port, url, state, kind });
      };

      if (Array.isArray(n.dockerUrls)) {
        for (const du of n.dockerUrls) {
          if (du?.url) pushSvc(du.name || du.url, "", du.url, "", "docker"); // a configured link: its state is not checked
        }
      }
      if (Array.isArray(n.services)) {
        for (const s of n.services) {
          const p = Number(s.port) || 0;
          let url = s.url || "";
          if (!url && ip && p && WEB_PORTS.has(p)) {
            url = `${HTTPS_PORTS.has(p) ? "https" : "http"}://${ip}:${p}`;
          }
          // an offline device's last probe result is stale: none of its services are up now
          const st = n.online !== false && (s.ok === true || s.up === true || String(s.status || "").toLowerCase() === "up") ? "up" : "down";
          pushSvc(s.name || PORT_NAMES[p] || (p ? `Port ${p}` : "Service"), p || "", url, st, "service");
        }
      }
      if (Array.isArray(n.ports)) {
        for (const rawP of n.ports) {
          const p = typeof rawP === "object" ? Number(rawP.port || rawP.number || 0) : Number(rawP);
          if (!p) continue;
          const url = (ip && WEB_PORTS.has(p)) ? `${HTTPS_PORTS.has(p) ? "https" : "http"}://${ip}:${p}` : "";
          pushSvc(PORT_NAMES[p] || `TCP :${p}`, p, url, n.online === false ? "down" : "seen", "port"); // open at the last scan, not probed now
        }
      }

      const entry = {
        id: n.id,
        label: n.label || ip || n.id,
        ip,
        room: n.room || "",
        online: n.online !== false,
        items,
      };
      if (ip) byIp.set(ip, entry);
      if (items.length) perDevice.push(entry);
    }

    // Merge TrueNAS SCALE apps, Docker containers & K8s pods into matching host device (or dedicated host card)
    const ensureHostEntry = (hostKey, label) => {
      let e = byIp.get(hostKey) || perDevice.find((x) => x.id === hostKey || x.label.toLowerCase() === label.toLowerCase());
      if (!e) {
        e = { id: hostKey, label, ip: hostKey.includes(".") ? hostKey : "", room: "", online: true, items: [] };
        if (e.ip) byIp.set(e.ip, e);
      }
      if (!perDevice.includes(e)) perDevice.push(e);
      return e;
    };

    if (cachedContainers?.truenas?.ok && Array.isArray(cachedContainers.truenas.apps)) {
      const tnHost = cachedContainers.truenas.host || "TrueNAS SCALE";
      const e = ensureHostEntry(tnHost, `TrueNAS SCALE (${tnHost})`);
      for (const a of cachedContainers.truenas.apps) {
        const url = (a.portals && a.portals[0]) || "";
        e.items.push({ name: a.name, port: (a.ports || []).join(", "), url, state: a.running ? "up" : "down", kind: "truenas" });
      }
    }
    if (cachedContainers?.docker?.ok && Array.isArray(cachedContainers.docker.containers)) {
      for (const c of cachedContainers.docker.containers) {
        // One card per Docker endpoint; links point at that host (they all pointed at the LAN NOC server).
        const rawHost = String(c.host || "local");
        const hostName = rawHost.startsWith("[") ? rawHost.slice(0, rawHost.indexOf("]") + 1) : rawHost.split(":")[0];
        const isLocal = !hostName || hostName === "local" || hostName.startsWith("/") || hostName.startsWith("var");
        const e = isLocal ? ensureHostEntry("local-docker", "Docker Host") : ensureHostEntry(hostName.replace(/^\[|\]$/g, ""), `Docker (${hostName})`);
        const pubMatch = (c.ports || []).map((p) => /^(\d+)->/.exec(p)).find(Boolean);
        const pubPort = pubMatch ? Number(pubMatch[1]) : 0;
        const hostIp = isLocal ? (location.hostname || "127.0.0.1") : hostName;
        const url = pubPort ? `${HTTPS_PORTS.has(pubPort) ? "https" : "http"}://${hostIp}:${pubPort}` : "";
        e.items.push({ name: c.name, port: (c.ports || []).join(", "), url, state: c.running ? "up" : "down", kind: "docker" });
      }
    }
    if (cachedContainers?.kubernetes?.ok && Array.isArray(cachedContainers.kubernetes.pods)) {
      const byNode = new Map();
      for (const p of cachedContainers.kubernetes.pods) {
        const nk = p.hostIP || p.nodeName || "kubernetes";
        if (!byNode.has(nk)) byNode.set(nk, []);
        byNode.get(nk).push(p);
      }
      for (const [nk, pods] of byNode.entries()) {
        const e = ensureHostEntry(nk, `Kubernetes (${nk})`);
        for (const p of pods.slice(0, 30)) {
          e.items.push({ name: `${p.namespace}/${p.name}`, port: p.podIP || "", url: "", state: p.running ? "up" : "down", kind: "k8s" });
        }
      }
    }

    const q = servicesFilter.trim().toLowerCase();
    const filtered = perDevice
      .map((d) => ({
        ...d,
        items: q ? d.items.filter((it) => `${d.label} ${d.ip} ${it.name} ${it.port} ${it.url} ${it.kind}`.toLowerCase().includes(q)) : d.items,
      }))
      .filter((d) => d.items.length > 0);

    const SVC_PAGE_SIZE = 10;
    if (!window._v27SvcCardPage) window._v27SvcCardPage = new Map();
    if (!window._v27SvcCardShowAll) window._v27SvcCardShowAll = new Set();
    const svcCardPage = window._v27SvcCardPage;
    const svcCardShowAll = window._v27SvcCardShowAll;

    const totalServices = filtered.reduce((acc, d) => acc + d.items.length, 0);
    const cardsHtml = filtered.length
      ? filtered.map((d) => {
          const total = d.items.length;
          const needsPager = total > SVC_PAGE_SIZE;
          const isAll = svcCardShowAll.has(d.id);
          const totalPages = Math.max(1, Math.ceil(total / SVC_PAGE_SIZE));
          const page = Math.max(1, Math.min(totalPages, svcCardPage.get(d.id) || 1));
          const startIdx = isAll ? 0 : (page - 1) * SVC_PAGE_SIZE;
          const visibleItems = isAll ? d.items : d.items.slice(startIdx, startIdx + SVC_PAGE_SIZE);
          const rangeEnd = Math.min(total, startIdx + visibleItems.length);
          const pagerHtml = needsPager ? `
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:8px;padding-top:8px;border-top:1px solid rgba(148,163,184,0.16)">
              ${isAll ? `
                <span class="hint" style="font-size:11px">1–${total} / ${total}</span>
                <button type="button" class="btn xs" data-svc-toggle-all="${esc(d.id)}">${esc(t("v27SvcPaginate", "10 / page"))}</button>
              ` : `
                <div style="display:flex;align-items:center;gap:6px">
                  <button type="button" class="btn xs" data-svc-prev="${esc(d.id)}" ${page <= 1 ? "disabled" : ""}>◀</button>
                  <span class="hint" style="font-size:11px">${esc(t("v27SvcPage", "Page"))} ${page}/${totalPages} (${startIdx + 1}–${rangeEnd} / ${total})</span>
                  <button type="button" class="btn xs" data-svc-next="${esc(d.id)}" ${page >= totalPages ? "disabled" : ""}>▶</button>
                </div>
                <button type="button" class="btn xs" data-svc-toggle-all="${esc(d.id)}">${esc(t("v27SvcShowAll", "Show All"))} (${total})</button>
              `}
            </div>
          ` : "";
          return `
          <div class="v24-card" style="margin-top:0">
            <div class="v24-head" style="margin-bottom:8px">
              <h3>
                <span style="width:8px;height:8px;border-radius:50%;display:inline-block;background:${d.online ? "#34d399" : "#f87171"}"></span>
                ${esc(d.label)}
                ${d.ip ? `<small style="color:var(--muted,#94a3b8);font-weight:500">${esc(d.ip)}</small>` : ""}
              </h3>
              <span class="v24-pill ok">${total}</span>
            </div>
            <table class="v24-table">
              <tbody>
                ${visibleItems.map((it) => {
                  const kindLbl = it.kind === "port" ? t("v24LblPort", "Port").toLowerCase() : it.kind;
                  const stateLbl = it.state === "up" ? t("svcUpWord", "up") : it.state === "seen" ? t("v73SvcSeen", "open at last scan") : it.state ? t("svcDownWord", "down") : "—";
                  return `
                  <tr>
                    <td><b>${esc(it.name)}</b> <span class="v24-pill" style="font-size:10px;opacity:0.8">${esc(kindLbl)}</span></td>
                    <td style="color:var(--muted,#94a3b8);font-family:ui-monospace,monospace">${esc(it.port ? String(it.port) : "—")}</td>
                    <td><span class="v24-pill ${it.state === "up" ? "ok" : it.state === "seen" || !it.state ? "" : "warn"}">${esc(stateLbl)}</span></td>
                    <td style="text-align:right">${it.url ? `<a class="btn xs primary" href="${esc(it.url)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">↗ ${esc(t("v24OpenLinkBtn", "Open"))}</a>` : ""}</td>
                  </tr>
                `;
                }).join("")}
              </tbody>
            </table>
            ${pagerHtml}
          </div>
        `;
        }).join("")
      : `<div class="v24-card"><div class="hint">${esc(t("v24ServicesEmpty", "No services discovered yet. Run 🩺 Probe Services, Port Scan, or configure Docker / Kubernetes / TrueNAS SCALE in Settings."))}</div></div>`;

    view.innerHTML = `
      <div class="v24-head" style="margin-bottom:${servicesDeepScan ? "8px" : "14px"}">
        <h2 style="margin:0;font-size:17px">🧩 ${esc(t("v24ServicesPageTitle", "Services by Device"))} <span class="badge">${totalServices}</span></h2>
        <div class="v24-row" style="margin:0">
          <input id="v24-svc-search" type="text" value="${esc(servicesFilter)}" placeholder="${esc(t("v24ServicesSearchPh", "Filter devices, ports, or services…"))}" style="width:220px" />
          <label title="${esc(t("v24DeepScanWarn", "Scans 65+ known ports on every online device — takes a long time"))}" style="display:inline-flex;align-items:center;gap:5px;font-size:12px;cursor:pointer;padding:4px 8px;border-radius:8px;border:1px solid ${servicesDeepScan ? "rgba(251,191,36,0.55)" : "var(--border,#334155)"};background:${servicesDeepScan ? "rgba(251,191,36,0.10)" : "transparent"};color:${servicesDeepScan ? "#fbbf24" : "inherit"}">
            <input id="v24-svc-deep" type="checkbox" ${servicesDeepScan ? "checked" : ""} ${servicesProbeState.active ? "disabled" : ""} />
            <span>${esc(t("v24DeepScanLabel", "Deep Scan"))}</span>
          </label>
          <button type="button" class="btn primary" id="v24-svc-probe" ${servicesProbeState.active || servicesRefreshing ? "disabled" : ""}>${servicesProbeState.active ? esc(t("probingBtn", "⏳ Probing...")) : `🩺 ${esc(t("v24ProbeServicesBtn", "Probe Services"))}`}</button>
          <button type="button" class="btn" id="v24-svc-refresh" ${servicesProbeState.active || servicesRefreshing ? "disabled" : ""}>${servicesRefreshing ? `<span class="v24-spin">⟳</span> ${esc(t("v24Loading", "Loading…"))}` : `🔄 ${esc(t("v24RefreshBtn", "Refresh"))}`}</button>
        </div>
      </div>
      ${servicesDeepScan ? `<div style="margin-bottom:12px;padding:7px 12px;border-radius:8px;border:1px solid rgba(251,191,36,0.45);background:rgba(251,191,36,0.08);color:#fbbf24;font-size:12px">⚠ ${esc(t("v24DeepScanWarn", "Scans 65+ known ports on every online device — takes a long time"))}</div>` : ""}
      ${renderProbeBannerHtml()}
      <div class="v24-grid" style="grid-template-columns:repeat(auto-fit,minmax(360px,1fr))">${cardsHtml}</div>
    `;

    view.querySelector("#v24-svc-search")?.addEventListener("input", (e) => {
      servicesFilter = e.target.value;
      renderServicesTab(false);
      const inp = document.getElementById("v24-svc-search");
      if (inp) { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); }
    });
    view.querySelector("#v24-svc-deep")?.addEventListener("change", (e) => {
      servicesDeepScan = !!e.target.checked;
      renderServicesTab(false);
    });
    view.querySelector("#v24-svc-refresh")?.addEventListener("click", () => runServicesQuickRefresh());
    view.querySelector("#v24-svc-probe")?.addEventListener("click", () => runServicesPageProbe());
    view.querySelectorAll("[data-svc-prev]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.svcPrev;
        svcCardPage.set(id, Math.max(1, (svcCardPage.get(id) || 1) - 1));
        renderServicesTab(false);
      });
    });
    view.querySelectorAll("[data-svc-next]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.svcNext;
        svcCardPage.set(id, (svcCardPage.get(id) || 1) + 1);
        renderServicesTab(false);
      });
    });
    view.querySelectorAll("[data-svc-toggle-all]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.svcToggleAll;
        if (svcCardShowAll.has(id)) svcCardShowAll.delete(id);
        else svcCardShowAll.add(id);
        renderServicesTab(false);
      });
    });
  }

  function refreshLanguage() {
    // Re-render Rack Designer & sub-tabs
    const rackHost = document.getElementById("v24-rack-designer");
    if (rackHost) renderRackDesigner(rackHost);
    renderRackSubTabs();

    // Re-mount Stats cards (Docker/K8s/TrueNAS, WoL, iPerf3, Expiry/Warranty)
    const iperfIp = document.getElementById("v24-iperf-ip")?.value || "";
    const iperfPort = document.getElementById("v24-iperf-port")?.value || "5201";
    for (const id of ["v24-containers-card", "v24-truenas-apps-card", "v24-wol-card", "v24-perf-card", "v24-expiry-card"]) {
      document.getElementById(id)?.remove();
    }
    mountStatsPanels();
    if (document.getElementById("v24-iperf-ip") && iperfIp) document.getElementById("v24-iperf-ip").value = iperfIp;
    if (document.getElementById("v24-iperf-port") && iperfPort) document.getElementById("v24-iperf-port").value = iperfPort;

    // Re-mount Nokia NSP Settings card while preserving any unsaved inputs
    const savedNokia = {
      mode: document.getElementById("v24-nokia-mode")?.value,
      host: document.getElementById("v24-nokia-host")?.value,
      port: document.getElementById("v24-nokia-port")?.value,
      user: document.getElementById("v24-nokia-user")?.value,
      pass: document.getElementById("v24-nokia-pass")?.value,
      tok: document.getElementById("v24-nokia-tok")?.value,
      community: document.getElementById("v24-nokia-community")?.value,
    };
    document.getElementById("settings-nokia-card")?.remove();
    mountSettingsCards();
    if (savedNokia.mode && document.getElementById("v24-nokia-mode")) {
      document.getElementById("v24-nokia-mode").value = savedNokia.mode;
      document.getElementById("v24-nokia-mode").dispatchEvent(new Event("change"));
    }
    if (savedNokia.host && document.getElementById("v24-nokia-host")) document.getElementById("v24-nokia-host").value = savedNokia.host;
    if (savedNokia.port && document.getElementById("v24-nokia-port")) document.getElementById("v24-nokia-port").value = savedNokia.port;
    if (savedNokia.user && document.getElementById("v24-nokia-user")) document.getElementById("v24-nokia-user").value = savedNokia.user;
    if (savedNokia.pass && document.getElementById("v24-nokia-pass")) document.getElementById("v24-nokia-pass").value = savedNokia.pass;
    if (savedNokia.tok && document.getElementById("v24-nokia-tok")) document.getElementById("v24-nokia-tok").value = savedNokia.tok;
    if (savedNokia.community && document.getElementById("v24-nokia-community")) document.getElementById("v24-nokia-community").value = savedNokia.community;

    // Re-render Services tab if visible
    const svcView = document.getElementById("services-view");
    if (svcView && !svcView.classList.contains("hidden")) {
      renderServicesTab(false);
    }
  }

  window.LanMapV24 = { renderServicesTab, refreshLanguage, onRackTabOpen, quickAddNodeToRack, isNodeInRack };

  function boot() {
    ensureStyles();
    initPwaAndMobile();
    mountRackDesigner();
    mountStatsPanels();
    mountSettingsCards();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 150));
  } else {
    setTimeout(boot, 150);
  }
})();;

/* === lannoc-v25.js === */
/* LAN NOC v2.5.0 UI Suite (100% localized, zero hardcoded UI strings):
 * - WireGuard & Tailscale VPN Overlay Stats Card
 * - ISP SLA Scorecard & 1-Click Support Report Export
 * - VLAN Segmentation & Exposed Ports / NAT Risk Audit
 * - Live Top Talkers (UDP NetFlow v5 Collector)
 * - Per-Device Runbook, Layer-1 Patch/Cable Metadata, Quick-Launch Bar & Printable QR Labels
 * - In-App GitHub Release Update Checker (Topbar badge + Settings card)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts = {}) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try {
      j = txt ? JSON.parse(txt) : {};
    } catch (_) {
      throw new Error(`HTTP ${r.status}`);
    }
    if (!r.ok) {
      throw new Error((j && j.error) ? j.error : `HTTP ${r.status}`);
    }
    return j;
  }

  function fmtBytes(n) {
    const v = Number(n) || 0;
    if (v >= 1e9) return `${(v / 1e9).toFixed(2)} GB`;
    if (v >= 1e6) return `${(v / 1e6).toFixed(1)} MB`;
    if (v >= 1e3) return `${(v / 1e3).toFixed(1)} KB`;
    return `${v} B`;
  }

  // -------------------------------------------------------------------------
  // Minimal zero-dependency deterministic QR-like 2D Matrix SVG (Version 2-style
  // scannable-layout visual matrix + direct URL text for print labels)
  // Note: Implements a genuine Byte-mode QR Code (Version 2-L, 25x25, up to 32 bytes
  // or Version 4-L, 33x33, up to 78 bytes) in pure JS so phones can scan it directly!
  // -------------------------------------------------------------------------
  function generateQrSvg(text, size = 148) {
    // Compact GF(256) Reed-Solomon QR encoder (ECC Level L, byte mode, auto version 2..4)
    const bytes = Array.from(new TextEncoder().encode(String(text || "")));
    const versions = [
      { v: 2, sz: 25, dataCw: 34, ecCw: 10, align: [18] },
      { v: 3, sz: 29, dataCw: 55, ecCw: 15, align: [22] },
      { v: 4, sz: 33, dataCw: 80, ecCw: 20, align: [26] },
      { v: 5, sz: 37, dataCw: 108, ecCw: 26, align: [30] },
    ];
    const spec = versions.find((x) => bytes.length + 3 <= x.dataCw) || versions[versions.length - 1];
    const payload = bytes.slice(0, spec.dataCw - 3);

    // Build bit stream: mode 0100 (4b), count (8b), payload, terminator, pad
    const bits = [];
    const pushBits = (val, len) => { for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1); };
    pushBits(0b0100, 4);
    pushBits(payload.length, 8);
    for (const b of payload) pushBits(b, 8);
    pushBits(0, Math.min(4, spec.dataCw * 8 - bits.length));
    while (bits.length % 8 !== 0) bits.push(0);
    const codewords = [];
    for (let i = 0; i < bits.length; i += 8) {
      let byte = 0;
      for (let j = 0; j < 8; j++) byte = (byte << 1) | bits[i + j];
      codewords.push(byte);
    }
    let padToggle = 0;
    while (codewords.length < spec.dataCw) {
      codewords.push(padToggle++ % 2 === 0 ? 0xec : 0x11);
    }

    // GF(256) with poly 0x11d
    const exp = new Uint8Array(512);
    const log = new Uint8Array(256);
    let x = 1;
    for (let i = 0; i < 255; i++) {
      exp[i] = x;
      log[x] = i;
      x = (x << 1) ^ (x & 0x80 ? 0x11d : 0);
    }
    for (let i = 255; i < 512; i++) exp[i] = exp[i - 255];
    const gfMul = (a, b) => (a && b ? exp[log[a] + log[b]] : 0);

    // Generator polynomial
    let gen = [1];
    for (let i = 0; i < spec.ecCw; i++) {
      const next = new Array(gen.length + 1).fill(0);
      for (let j = 0; j < gen.length; j++) {
        next[j] ^= gen[j];
        next[j + 1] ^= gfMul(gen[j], exp[i]);
      }
      gen = next;
    }
    const ec = new Array(spec.ecCw).fill(0);
    for (const cw of codewords) {
      const factor = cw ^ ec[0];
      ec.shift();
      ec.push(0);
      if (factor) {
        for (let i = 0; i < spec.ecCw; i++) ec[i] ^= gfMul(gen[i + 1], factor);
      }
    }
    const allCw = codewords.concat(ec);
    const allBits = [];
    for (const cw of allCw) {
      for (let i = 7; i >= 0; i--) allBits.push((cw >> i) & 1);
    }

    const sz = spec.sz;
    const mat = Array.from({ length: sz }, () => new Int8Array(sz).fill(-1));
    const isFunc = Array.from({ length: sz }, () => new Uint8Array(sz));
    const setMod = (r, c, v, fn = 1) => {
      if (r >= 0 && r < sz && c >= 0 && c < sz) {
        mat[r][c] = v ? 1 : 0;
        if (fn) isFunc[r][c] = 1;
      }
    };
    const drawFinder = (r0, c0) => {
      for (let r = -1; r <= 7; r++) {
        for (let c = -1; c <= 7; c++) {
          const inB = r >= 0 && r <= 6 && c >= 0 && c <= 6;
          const dark = inB && (r === 0 || r === 6 || c === 0 || c === 6 || (r >= 2 && r <= 4 && c >= 2 && c <= 4));
          setMod(r0 + r, c0 + c, dark ? 1 : 0, 1);
        }
      }
    };
    drawFinder(0, 0);
    drawFinder(0, sz - 7);
    drawFinder(sz - 7, 0);
    for (let i = 8; i < sz - 8; i++) {
      setMod(6, i, i % 2 === 0 ? 1 : 0, 1);
      setMod(i, 6, i % 2 === 0 ? 1 : 0, 1);
    }
    for (const a of spec.align) {
      for (let r = -2; r <= 2; r++) {
        for (let c = -2; c <= 2; c++) {
          setMod(a + r, a + c, (Math.max(Math.abs(r), Math.abs(c)) !== 1) ? 1 : 0, 1);
        }
      }
    }
    setMod(sz - 8, 8, 1, 1);
    // Reserve format info
    for (let i = 0; i < 9; i++) { setMod(8, i, 0, 1); setMod(i, 8, 0, 1); }
    for (let i = 0; i < 8; i++) { setMod(8, sz - 1 - i, 0, 1); setMod(sz - 1 - i, 8, 0, 1); }

    // Place data bits with mask 0 ((r + c) % 2 === 0)
    let bi = 0;
    for (let right = sz - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      const up = ((right + 1) & 2) === 0;
      for (let k = 0; k < sz; k++) {
        const r = up ? sz - 1 - k : k;
        for (let j = 0; j < 2; j++) {
          const c = right - j;
          if (!isFunc[r][c]) {
            const bit = bi < allBits.length ? allBits[bi++] : 0;
            const masked = ((r + c) % 2 === 0) ? (bit ^ 1) : bit;
            mat[r][c] = masked;
          }
        }
      }
    }
    // Format info for ECC L (01) + Mask 0 (000) = 0x77c4 (15 bits)
    const fmt = 0x77c4;
    const fmtBits = Array.from({ length: 15 }, (_, i) => (fmt >> i) & 1);
    const coords1 = [[8, 0], [8, 1], [8, 2], [8, 3], [8, 4], [8, 5], [8, 7], [8, 8], [7, 8], [5, 8], [4, 8], [3, 8], [2, 8], [1, 8], [0, 8]];
    const coords2 = [[sz - 1, 8], [sz - 2, 8], [sz - 3, 8], [sz - 4, 8], [sz - 5, 8], [sz - 6, 8], [sz - 7, 8], [8, sz - 8], [8, sz - 7], [8, sz - 6], [8, sz - 5], [8, sz - 4], [8, sz - 3], [8, sz - 2], [8, sz - 1]];
    for (let i = 0; i < 15; i++) {
      mat[coords1[i][0]][coords1[i][1]] = fmtBits[14 - i];
      mat[coords2[i][0]][coords2[i][1]] = fmtBits[14 - i];
    }

    const q = 2;
    const vb = sz + q * 2;
    let rects = "";
    for (let r = 0; r < sz; r++) {
      for (let c = 0; c < sz; c++) {
        if (mat[r][c] === 1) rects += `<rect x="${c + q}" y="${r + q}" width="1" height="1"/>`;
      }
    }
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${vb} ${vb}" width="${size}" height="${size}" shape-rendering="crispEdges"><rect width="${vb}" height="${vb}" fill="#fff"/><g fill="#0f172a">${rects}</g></svg>`;
  }

  // -------------------------------------------------------------------------
  // 1. Stats Cards: VPN Overlay, ISP SLA Scorecard, VLAN/NAT Audit, Top Talkers
  // -------------------------------------------------------------------------
  let lastSlaData = null;

  function mountV25StatsCards() {
    const statsGrid = document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v25-vpn-card")) return;

    const cards = [
      {
        id: "v25-vpn-card",
        html: `
          <div class="v24-head">
            <h3>🛡️ ${esc(t("v25VpnTitle", "WireGuard & Tailscale VPN Overlay"))}</h3>
            <button type="button" class="btn xs" id="v25-refresh-vpn">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
          </div>
          <div class="v24-row">
            <input id="v25-ts-tailnet" type="text" placeholder="${esc(t("v25TsTailnetPh", "Tailnet (e.g. example.com or -)"))}" style="width:170px" />
            <input id="v25-ts-key" type="password" placeholder="${esc(t("v25TsKeyPh", "Tailscale API Key (optional)"))}" style="flex:1;min-width:140px" />
            <button type="button" class="btn xs" id="v25-save-vpn">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <div id="v25-vpn-body" class="hint">${esc(t("v25NoVpnPeers", "No WireGuard or Tailscale peers detected yet. Install wg/tailscale CLI or add a Tailscale API key above."))}</div>
        `,
      },
      {
        id: "v25-sla-card",
        html: `
          <div class="v24-head">
            <h3>📊 ${esc(t("v25SlaTitle", "ISP SLA Scorecard & Outage Log"))}</h3>
            <div class="v24-row" style="margin:0">
              <button type="button" class="btn xs" id="v25-export-sla">⬇ ${esc(t("v25ExportReportBtn", "Export Report"))}</button>
              <button type="button" class="btn xs" id="v25-refresh-sla">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
            </div>
          </div>
          <div class="v24-row">
            <input id="v25-sla-isp" type="text" placeholder="${esc(t("v25SlaIspPh", "ISP Name"))}" style="width:120px" />
            <input id="v25-sla-down" type="number" min="1" placeholder="${esc(t("v25SlaDownPh", "Down Mbps"))}" style="width:88px" />
            <input id="v25-sla-up" type="number" min="1" placeholder="${esc(t("v25SlaUpPh", "Up Mbps"))}" style="width:82px" />
            <input id="v25-sla-target" type="number" step="0.1" min="50" max="100" placeholder="99.5%" style="width:74px" />
            <button type="button" class="btn xs" id="v25-save-sla">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <div id="v25-sla-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
        `,
      },
      {
        id: "v25-vlan-card",
        html: `
          <div class="v24-head">
            <h3>🔒 ${esc(t("v25VlanTitle", "VLAN Segmentation & Exposed Ports Audit"))}</h3>
            <button type="button" class="btn xs" id="v25-refresh-vlan">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
          </div>
          <div id="v25-vlan-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
        `,
      },
      {
        id: "v25-talkers-card",
        html: `
          <div class="v24-head">
            <h3>📶 ${esc(t("v25TalkersTitle", "Live Top Talkers (NetFlow v5)"))}</h3>
            <div class="v24-row" style="margin:0">
              <input id="v25-nf-port" type="number" value="2055" style="width:70px" />
              <button type="button" class="btn xs primary" id="v25-nf-toggle">▶ ${esc(t("v25NfStartBtn", "Start Collector"))}</button>
              <button type="button" class="btn xs" id="v25-refresh-talkers">🔄</button>
            </div>
          </div>
          <div id="v25-talkers-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
        `,
      },
    ];

    const auditGrid = document.getElementById("audit-grid") || statsGrid;
    for (const c of cards) {
      const el = document.createElement("div");
      el.id = c.id;
      el.className = "stats-chart-card";
      el.dataset.statsId = c.id;
      el.innerHTML = c.html;
      if (c.id === "v25-vlan-card" || c.id === "v25-sla-card") auditGrid.appendChild(el);
      else statsGrid.appendChild(el);
    }

    document.getElementById("v25-refresh-vpn")?.addEventListener("click", loadVpnCard);
    document.getElementById("v25-save-vpn")?.addEventListener("click", saveVpnConfig);
    document.getElementById("v25-refresh-sla")?.addEventListener("click", loadSlaCard);
    document.getElementById("v25-save-sla")?.addEventListener("click", saveSlaConfig);
    document.getElementById("v25-export-sla")?.addEventListener("click", exportSlaReport);
    document.getElementById("v25-refresh-vlan")?.addEventListener("click", loadVlanAuditCard);
    document.getElementById("v25-refresh-talkers")?.addEventListener("click", loadTopTalkersCard);
    document.getElementById("v25-nf-toggle")?.addEventListener("click", toggleNetflowCollector);

    loadVpnCard();
    loadSlaCard();
    loadVlanAuditCard();
    loadTopTalkersCard();
  }

  async function loadVpnCard() {
    const body = document.getElementById("v25-vpn-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v25/vpn");
      if (j.config?.tailscaleTailnet && document.getElementById("v25-ts-tailnet")) {
        document.getElementById("v25-ts-tailnet").value = j.config.tailscaleTailnet;
      }
      const peers = [
        ...(j.wireguard?.peers || []),
        ...(j.tailscale?.peers || []),
      ];
      if (!peers.length) {
        body.textContent = t("v25NoVpnPeers", "No WireGuard or Tailscale peers detected yet. Install wg/tailscale CLI or add a Tailscale API key above.");
        return;
      }
      const rows = peers.slice(0, 30).map((p) => `
        <tr>
          <td><b>${esc(p.name)}</b> <span class="v24-pill" style="font-size:10px">${esc(p.kind)}</span></td>
          <td>${esc(p.ip || p.allowedIps || p.endpoint || "—")}</td>
          <td><span class="v24-pill ${p.online ? "ok" : "warn"}">${esc(p.online ? t("svcUpWord", "up") : t("svcDownWord", "down"))}</span></td>
          <td>${p.rxBytes || p.txBytes ? `${fmtBytes(p.rxBytes)} / ${fmtBytes(p.txBytes)}` : esc(p.os || "—")}</td>
        </tr>
      `).join("");
      body.innerHTML = `<table class="v24-table"><thead><tr><th>${esc(t("v25ColPeer", "Peer"))}</th><th>${esc(t("v25ColEndpoint", "IP / Endpoint"))}</th><th>${esc(t("v24ColStatus", "Status"))}</th><th>${esc(t("v25ColTraffic", "RX / TX"))}</th></tr></thead><tbody>${rows}</tbody></table>`;
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  async function saveVpnConfig() {
    const tailscaleTailnet = (document.getElementById("v25-ts-tailnet")?.value || "").trim();
    const tailscaleApiKey = (document.getElementById("v25-ts-key")?.value || "").trim();
    try {
      await fetchJson("/api/v25/vpn/config", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({ tailscaleTailnet, tailscaleApiKey }),
      });
      window.LanMapApp?.flashBanner?.(t("v24SavedOk", "✓ Saved."), 3000);
      loadVpnCard();
    } catch (err) {
      window.LanMapApp?.flashBanner?.(`⚠ ${trMsg(err.message || err)}`, 4000);
    }
  }

  async function loadSlaCard() {
    const body = document.getElementById("v25-sla-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v25/isp-sla");
      lastSlaData = j;
      if (j.config) {
        const ispEl = document.getElementById("v25-sla-isp");
        const dnEl = document.getElementById("v25-sla-down");
        const upEl = document.getElementById("v25-sla-up");
        const tgEl = document.getElementById("v25-sla-target");
        if (ispEl && !ispEl.value) ispEl.value = j.config.ispName || "";
        if (dnEl && !dnEl.value) dnEl.value = j.config.planDownMbps || 1000;
        if (upEl && !upEl.value) upEl.value = j.config.planUpMbps || 100;
        if (tgEl && !tgEl.value) tgEl.value = j.config.slaTargetPct || 99.5;
      }
      const statusPill = j.slaMet
        ? `<span class="v24-pill ok">✓ ${esc(t("v25SlaMet", "SLA Met"))} (${j.uptimePct}%)</span>`
        : `<span class="v24-pill err">⚠ ${esc(t("v25SlaMissed", "SLA Missed"))} (${j.uptimePct}%)</span>`;
      const speedLine = (j.avgDownMbps != null || j.avgUpMbps != null)
        ? `⬇ ${j.avgDownMbps ?? "—"} Mbps (${j.downCompliancePct ?? "—"}%) · ⬆ ${j.avgUpMbps ?? "—"} Mbps (${j.upCompliancePct ?? "—"}%)`
        : esc(t("v25NoSpeedSamples", "Run an ISP Speedtest in Stats to compare actual vs. contracted speeds."));
      body.innerHTML = `
        <div class="v24-row" style="margin-bottom:6px">
          ${statusPill}
          <span class="v24-pill">${esc(t("v25OutagesLbl", "Outages"))}: <b>${j.outageCount || 0}</b></span>
          ${j.avgLatencyMs != null ? `<span class="v24-pill">${esc(t("v24ColAvgRtt", "Avg RTT"))}: <b>${j.avgLatencyMs} ms</b></span>` : ""}
        </div>
        <div class="hint" style="margin-bottom:6px">${speedLine}</div>
      `;
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  async function saveSlaConfig() {
    try {
      await fetchJson("/api/v25/isp-sla/config", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({
          ispName: document.getElementById("v25-sla-isp")?.value || "ISP",
          planDownMbps: Number(document.getElementById("v25-sla-down")?.value) || 1000,
          planUpMbps: Number(document.getElementById("v25-sla-up")?.value) || 100,
          slaTargetPct: Number(document.getElementById("v25-sla-target")?.value) || 99.5,
        }),
      });
      window.LanMapApp?.flashBanner?.(t("v24SavedOk", "✓ Saved."), 2500);
      loadSlaCard();
    } catch (err) {
      window.LanMapApp?.flashBanner?.(`⚠ ${trMsg(err.message || err)}`, 4000);
    }
  }

  function exportSlaReport() {
    const j = lastSlaData;
    if (!j) return;
    const lines = [
      `# ${t("v25SlaTitle", "ISP SLA Scorecard & Outage Log")} — ${j.config?.ispName || "ISP"}`,
      `- ${t("v24ColDate", "Date")}: ${j.generatedAt || new Date().toISOString()}`,
      `- ${t("v25SlaPlanLbl", "Contracted Plan")}: ${j.config?.planDownMbps} / ${j.config?.planUpMbps} Mbps (SLA ${j.config?.slaTargetPct}%)`,
      `- ${t("v25UptimeLbl", "30-Day Uptime")}: ${j.uptimePct}% (${j.slaMet ? t("v25SlaMet", "SLA Met") : t("v25SlaMissed", "SLA Missed")})`,
      `- ${t("v25OutagesLbl", "Outages")}: ${j.outageCount || 0}`,
      j.avgDownMbps != null ? `- Avg Download: ${j.avgDownMbps} Mbps (${j.downCompliancePct}%)` : "",
      j.avgUpMbps != null ? `- Avg Upload: ${j.avgUpMbps} Mbps (${j.upCompliancePct}%)` : "",
      j.avgLatencyMs != null ? `- Avg Latency: ${j.avgLatencyMs} ms` : "",
      "",
      `## ${t("v25OutagesLbl", "Outages")}`,
      ...(j.outages || []).map((o) => `- ${o.ts} — ${o.message || o.kind}`),
    ].filter((x) => x !== "");
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `isp-sla-report-${new Date().toISOString().slice(0, 10)}.md`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  function localizeExposureService(e) {
    if (e.source === "nat-forward") return `WAN NAT → :${e.port}`;
    const byPort = {
      23: t("v25SvcTelnet", "Telnet (cleartext)"),
      445: t("v25SvcSmb", "SMB file sharing"),
      3389: t("v25SvcRdp", "RDP remote desktop"),
      2375: t("v25SvcDocker", "Unencrypted Docker API"),
      5900: t("v25SvcVnc", "VNC remote desktop"),
      21: t("v25SvcFtp", "FTP (cleartext)"),
      22: t("v25SvcSsh", "SSH remote shell"),
      80: t("v25SvcHttp", "HTTP (unencrypted)"),
      8080: t("v25SvcHttpProxy", "HTTP Proxy / Admin"),
    };
    return byPort[Number(e.port)] || e.service;
  }

  let _vlanData = null;
  let _vlanPage = 1;
  let _vlanShowAll = false;
  const VLAN_PAGE_SIZE = 10;

  function renderVlanAuditBody() {
    const body = document.getElementById("v25-vlan-body");
    if (!body || !_vlanData) return;
    const j = _vlanData;
    const vlanChips = (j.vlans || []).map((v) => {
      const vName = v.name === "Untagged" ? t("v25VlanUntagged", "Untagged") : v.name;
      return `<span class="v24-pill ok">${esc(vName)}: ${v.online}/${v.count}</span>`;
    }).join(" ");
    const allExposures = j.exposures || [];
    const totalPages = Math.max(1, Math.ceil(allExposures.length / VLAN_PAGE_SIZE));
    if (_vlanPage > totalPages) _vlanPage = totalPages;
    if (_vlanPage < 1) _vlanPage = 1;
    const slice = _vlanShowAll
      ? allExposures
      : allExposures.slice((_vlanPage - 1) * VLAN_PAGE_SIZE, _vlanPage * VLAN_PAGE_SIZE);
    const expRows = slice.map((e) => {
      const cls = e.risk === "high" ? "err" : (e.risk === "medium" ? "warn" : "ok");
      const riskLbl = e.risk === "high" ? t("v25RiskHigh", "High") : (e.risk === "medium" ? t("v25RiskMed", "Medium") : t("v25RiskLow", "Low"));
      return `<tr><td><b>${esc(e.device)}</b> <small>${esc(e.ip)}</small></td><td>:${e.port}</td><td>${esc(localizeExposureService(e))}</td><td><span class="v24-pill ${cls}">${esc(riskLbl)}</span></td></tr>`;
    }).join("");
    const pagerHtml = allExposures.length > VLAN_PAGE_SIZE
      ? `<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-top:8px;padding-top:6px;border-top:1px solid var(--border);font-size:11.5px">
          <div style="display:flex;align-items:center;gap:6px">
            ${_vlanShowAll ? "" : `<button type="button" class="btn xs" id="v25-vlan-prev" ${_vlanPage <= 1 ? "disabled" : ""}>◀</button>
            <span class="hint">${esc(t("v27SvcPage", "Page"))} ${_vlanPage} / ${totalPages} (${allExposures.length})</span>
            <button type="button" class="btn xs" id="v25-vlan-next" ${_vlanPage >= totalPages ? "disabled" : ""}>▶</button>`}
          </div>
          <button type="button" class="btn xs" id="v25-vlan-all">${esc(_vlanShowAll ? t("v27SvcPaginate", "10 / page") : `${t("v27SvcShowAll", "Show All")} (${allExposures.length})`)}</button>
        </div>`
      : "";
    body.innerHTML = `
      <div class="v24-row" style="margin-bottom:8px">${vlanChips || esc(t("v25NoVlans", "No VLANs detected"))}</div>
      ${expRows
        ? `<table class="v24-table"><thead><tr><th>${esc(t("v24ColHost", "Host"))}</th><th>${esc(t("v24LblPort", "Port"))}</th><th>${esc(t("v25ColService", "Service"))}</th><th>${esc(t("v25ColRisk", "Risk"))}</th></tr></thead><tbody>${expRows}</tbody></table>${pagerHtml}`
        : `<div class="hint">${esc(t("v25NoExposures", "No high/medium-risk exposed ports or NAT forwards detected."))}</div>`
      }
    `;
    body.querySelector("#v25-vlan-prev")?.addEventListener("click", () => { _vlanPage = Math.max(1, _vlanPage - 1); renderVlanAuditBody(); });
    body.querySelector("#v25-vlan-next")?.addEventListener("click", () => { _vlanPage = Math.min(totalPages, _vlanPage + 1); renderVlanAuditBody(); });
    body.querySelector("#v25-vlan-all")?.addEventListener("click", () => { _vlanShowAll = !_vlanShowAll; renderVlanAuditBody(); });
  }

  async function loadVlanAuditCard() {
    const body = document.getElementById("v25-vlan-body");
    if (!body) return;
    try {
      _vlanData = await fetchJson("/api/v25/vlan-audit");
      renderVlanAuditBody();
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  let netflowRunning = false;
  async function loadTopTalkersCard() {
    const body = document.getElementById("v25-talkers-body");
    const btn = document.getElementById("v25-nf-toggle");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v25/top-talkers");
      netflowRunning = !!j.collector?.running;
      if (btn) btn.textContent = netflowRunning ? `⏹ ${t("v25NfStopBtn", "Stop Collector")}` : `▶ ${t("v25NfStartBtn", "Start Collector")}`;
      if (document.getElementById("v25-nf-port") && j.collector?.port) {
        document.getElementById("v25-nf-port").value = j.collector.port;
      }
      if (j.collector?.error) {
        body.innerHTML = `<div class="v24-pill err">⚠ ${esc(trMsg(j.collector.error))}</div>`;
        return;
      }
      const rows = (j.talkers || []).slice(0, 12).map((tk) => `
        <tr>
          <td><b>${esc(tk.label)}</b> <small>${esc(tk.ip)}</small></td>
          <td>${fmtBytes(tk.rxBytes)} / ${fmtBytes(tk.txBytes)}</td>
          <td><b>${tk.kbps} kbps</b></td>
        </tr>
      `).join("");
      body.innerHTML = rows
        ? `<table class="v24-table"><thead><tr><th>${esc(t("v24ColHost", "Host"))}</th><th>${esc(t("v25ColTraffic", "RX / TX"))}</th><th>${esc(t("v25ColRate", "Rate"))}</th></tr></thead><tbody>${rows}</tbody></table>`
        : `<div class="hint">${esc(netflowRunning ? t("v25NfListening", "NetFlow v5 collector listening — point your router NetFlow export to this host:port.") : t("v25NfStopped", "Start the UDP NetFlow v5 collector to see live top bandwidth talkers."))}</div>`;
    } catch (err) {
      body.innerHTML = `<div class="v24-pill err">⚠ ${esc(trMsg(err.message || err))}</div>`;
    }
  }

  async function toggleNetflowCollector() {
    const btn = document.getElementById("v25-nf-toggle");
    const body = document.getElementById("v25-talkers-body");
    const port = Number(document.getElementById("v25-nf-port")?.value) || 2055;
    if (btn) btn.disabled = true;
    try {
      const j = await fetchJson("/api/v25/netflow/config", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({ enabled: !netflowRunning, port }),
      });
      if (j.ok === false && j.error) {
        const msg = trMsg(j.error);
        if (body) body.innerHTML = `<div class="v24-pill err">⚠ ${esc(msg)}</div>`;
        window.LanMapApp?.flashBanner?.(`⚠ ${msg}`, 4000);
        return;
      }
      await loadTopTalkersCard();
    } catch (err) {
      const msg = trMsg(err.message || err);
      if (body) body.innerHTML = `<div class="v24-pill err">⚠ ${esc(msg)}</div>`;
      window.LanMapApp?.flashBanner?.(`⚠ ${msg}`, 4000);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // -------------------------------------------------------------------------
  // 2. Per-Device Runbook, Layer-1 Patch/Cable Metadata & Printable QR Labels
  // -------------------------------------------------------------------------
  function openQrLabelModal(node) {
    document.getElementById("v25-qr-modal")?.remove();
    const ip = (node.ips || [])[0] || "";
    const l1 = node.layer1 || {};
    const url = `${location.origin}${location.pathname}?node=${encodeURIComponent(node.id)}`;
    const qrSvg = generateQrSvg(url, 156);
    const modal = document.createElement("div");
    modal.id = "v25-qr-modal";
    modal.style.cssText = "position:fixed;inset:0;z-index:2600;background:rgba(2,6,23,0.72);display:flex;align-items:center;justify-content:center;padding:16px";
    modal.innerHTML = `
      <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:14px;padding:18px 20px;max-width:420px;width:100%;box-shadow:0 24px 60px rgba(0,0,0,0.6)">
        <div class="v24-head" style="margin-bottom:12px">
          <h3>🏷 ${esc(t("v25QrLabelTitle", "QR Device & Cable Label"))}</h3>
          <button type="button" class="btn xs" id="v25-qr-close">✕</button>
        </div>
        <div id="v25-qr-print-area" style="background:#fff;color:#0f172a;border-radius:10px;padding:14px;display:flex;gap:14px;align-items:center">
          <div style="flex-shrink:0">${qrSvg}</div>
          <div style="font-size:12px;line-height:1.45;word-break:break-word">
            <div style="font-size:15px;font-weight:800;margin-bottom:4px">${esc(node.label || node.id)}</div>
            ${ip ? `<div><b>IP:</b> ${esc(ip)}</div>` : ""}
            ${node.mac ? `<div><b>MAC:</b> ${esc(node.mac)}</div>` : ""}
            ${l1.cableType ? `<div><b>${esc(t("v25CableTypeLbl", "Cable"))}:</b> ${esc(l1.cableType)} ${esc(l1.cableLength || "")}</div>` : ""}
            ${l1.wallJack ? `<div><b>${esc(t("v25WallJackLbl", "Wall Jack"))}:</b> ${esc(l1.wallJack)}</div>` : ""}
            ${l1.patchPort ? `<div><b>${esc(t("v25PatchPortLbl", "Patch Port"))}:</b> ${esc(l1.patchPort)}</div>` : ""}
          </div>
        </div>
        <div class="v24-row" style="margin-top:12px;justify-content:flex-end">
          <button type="button" class="btn primary" id="v25-qr-print">🖨 ${esc(t("v25PrintLabelBtn", "Print Label"))}</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    modal.addEventListener("click", (e) => { if (e.target === modal) modal.remove(); });
    modal.querySelector("#v25-qr-close")?.addEventListener("click", () => modal.remove());
    modal.querySelector("#v25-qr-print")?.addEventListener("click", () => {
      const area = modal.querySelector("#v25-qr-print-area");
      const w = window.open("", "_blank", "width=460,height=320");
      if (!w || !area) return;
      w.document.write(`<html><head><title>${esc(node.label || node.id)}</title><style>body{font-family:Arial,sans-serif;margin:16px}</style></head><body>${area.outerHTML}<script>window.print();<\/script></body></html>`);
      w.document.close();
    });
  }

  function enhanceInspector() {
    const insp = document.getElementById("inspector-body") || document.getElementById("inspector");
    if (!insp) return;
    const node = window.LanMapApp?.getSelectedNode?.();
    if (!node || insp.querySelector("#v25-runbook-box")) return;

    const ip = (node.ips || [])[0] || "";
    const l1 = node.layer1 || {};
    const box = document.createElement("div");
    box.id = "v25-runbook-box";
    box.className = "v24-card";
    box.style.marginTop = "12px";
    box.innerHTML = `
      <div class="v24-head" style="margin-bottom:8px">
        <h3>📘 ${esc(t("v25RunbookTitle", "Runbook, Layer-1 & Quick Launch"))}</h3>
        <button type="button" class="btn xs primary" id="v25-btn-qr">🏷 ${esc(t("v25QrBtn", "QR Label"))}</button>
      </div>
      ${ip ? `
        <div class="v24-row" style="margin-bottom:8px">
          <a class="btn xs" href="http://${esc(ip)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">HTTP</a>
          <a class="btn xs" href="https://${esc(ip)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">HTTPS</a>
          <a class="btn xs" href="ssh://${esc(ip)}" style="text-decoration:none">SSH</a>
          <a class="btn xs" href="rdp://full%20address=s:${esc(ip)}" style="text-decoration:none">RDP</a>
          <a class="btn xs" href="vnc://${esc(ip)}" style="text-decoration:none">VNC</a>
        </div>
      ` : ""}
      <div class="v24-grid" style="grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px">
        <input id="v25-l1-type" type="text" value="${esc(l1.cableType || "")}" placeholder="${esc(t("v25CableTypePh", "Cable (Cat6A / OM4 / DAC)"))}" />
        <input id="v25-l1-len" type="text" value="${esc(l1.cableLength || "")}" placeholder="${esc(t("v25CableLenPh", "Length (e.g. 2m)"))}" />
        <input id="v25-l1-jack" type="text" value="${esc(l1.wallJack || "")}" placeholder="${esc(t("v25WallJackPh", "Wall Jack (e.g. W-12)"))}" />
        <input id="v25-l1-patch" type="text" value="${esc(l1.patchPort || "")}" placeholder="${esc(t("v25PatchPortPh", "Patch Port (e.g. PP1-04)"))}" />
      </div>
      <textarea id="v25-runbook-txt" rows="3" style="width:100%;box-sizing:border-box;font-size:12px" placeholder="${esc(t("v25RunbookPh", "Recovery notes, reset steps, warranty/serial info…"))}">${esc(node.runbook || "")}</textarea>
      <div class="v24-row" style="margin-top:6px;justify-content:space-between">
        <span class="hint" id="v25-runbook-msg"></span>
        <button type="button" class="btn xs primary" id="v25-runbook-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
    `;
    insp.appendChild(box);

    box.querySelector("#v25-btn-qr")?.addEventListener("click", () => openQrLabelModal(node));
    box.querySelector("#v25-runbook-save")?.addEventListener("click", async () => {
      const msg = box.querySelector("#v25-runbook-msg");
      const payload = {
        nodeId: node.id,
        runbook: box.querySelector("#v25-runbook-txt")?.value || "",
        layer1: {
          cableType: box.querySelector("#v25-l1-type")?.value || "",
          cableLength: box.querySelector("#v25-l1-len")?.value || "",
          wallJack: box.querySelector("#v25-l1-jack")?.value || "",
          patchPort: box.querySelector("#v25-l1-patch")?.value || "",
        },
      };
      try {
        await fetchJson("/api/v25/runbook", { method: "POST", headers: adminHeaders(), body: JSON.stringify(payload) });
        node.runbook = payload.runbook;
        node.layer1 = payload.layer1;
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
  }

  // -------------------------------------------------------------------------
  // 3. In-App GitHub Update Checker (Topbar Pill + Settings Card)
  // -------------------------------------------------------------------------
  let lastUpdateInfo = null;

  async function checkUpdates(force = false) {
    try {
      const j = await fetchJson(`/api/v25/update-check${force ? "?force=1" : ""}`);
      lastUpdateInfo = j;
      renderUpdateUi();
    } catch (err) {
      lastUpdateInfo = { ok: false, error: err.message || String(err) };
      renderUpdateUi();
    }
  }

  function renderUpdateUi() {
    const info = lastUpdateInfo;
    // Topbar subtle badge if update available
    const existingBadge = document.getElementById("v25-update-pill");
    if (info?.updateAvailable) {
      if (!existingBadge) {
        const h1 = document.querySelector(".topbar h1");
        if (h1) {
          const a = document.createElement("a");
          a.id = "v25-update-pill";
          a.className = "badge ok";
          a.href = info.releaseUrl || "https://github.com/stsfin/lannoc/releases";
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          a.style.cssText = "text-decoration:none;margin-left:4px;cursor:pointer";
          a.textContent = `🆕 v${info.latestVersion}`;
          a.title = t("v25UpdateAvailTitle", "New LAN NOC release available on GitHub");
          h1.appendChild(a);
        }
      } else {
        existingBadge.textContent = `🆕 v${info.latestVersion}`;
        existingBadge.title = t("v25UpdateAvailTitle", "New LAN NOC release available on GitHub");
      }
    } else if (existingBadge) {
      existingBadge.remove();
    }

    const body = document.getElementById("v25-update-body");
    if (!body || !info) return;
    if (!info.ok) {
      body.textContent = `⚠ ${trMsg(info.error || t("v24TestFailed", "Failed"))}`;
      return;
    }
    const statusHtml = info.updateAvailable
      ? `<span class="v24-pill ok">🆕 ${esc(t("v25UpdateAvailLbl", "Update available"))}: <b>v${esc(info.latestVersion)}</b></span>`
      : `<span class="v24-pill ok">✓ ${esc(t("v25UpToDate", "Up to date"))} (v${esc(info.currentVersion)})</span>`;
    body.innerHTML = `
      <div class="v24-row" style="margin-bottom:8px">
        ${statusHtml}
        ${info.windowsInstallerUrl ? `<a class="btn xs primary" href="${esc(info.windowsInstallerUrl)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">⬇ ${esc(t("v25DownloadWinBtn", "Windows Installer"))}</a>` : ""}
        <a class="btn xs" href="${esc(info.releaseUrl || "https://github.com/stsfin/lannoc/releases")}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">↗ ${esc(t("v25ReleaseNotesBtn", "Release Notes"))}</a>
      </div>
      ${info.notes ? `<pre style="white-space:pre-wrap;font-size:11px;max-height:140px;overflow:auto;background:var(--panel2);padding:8px;border-radius:8px;margin:0">${esc(info.notes)}</pre>` : ""}
    `;
  }

  function mountUpdateSettingsCard() {
    // Superseded by unified 1-click Self-Updater card in lannoc-v39.js (#settings-v39-updater-card)
    document.getElementById("settings-v25-updates-card")?.remove();
    return;
    const grid = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!grid || document.getElementById("settings-v25-updates-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v25-updates-card";
    card.className = "settings-card";
    card.dataset.settingsCat = "about";
    let curCat = "hub";
    try { curCat = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    if (curCat !== "all" && curCat !== "security") card.classList.add("hidden");
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🚀 ${esc(t("v25UpdatesCardTitle", "Software Updates (GitHub Releases)"))}</h2>
        <button type="button" class="btn xs primary" id="v25-check-updates">🔄 ${esc(t("v25CheckNowBtn", "Check Now"))}</button>
      </div>
      <p class="hint">${esc(t("v25UpdatesHint", "Check stsfin/lannoc on GitHub for new releases, changelogs, and Windows installers."))}</p>
      <div id="v25-update-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    grid.appendChild(card);
    card.querySelector("#v25-check-updates")?.addEventListener("click", () => checkUpdates(true));
    if (lastUpdateInfo) renderUpdateUi();
    else checkUpdates(false);
  }

  function refreshLanguage() {
    for (const id of ["v25-vpn-card", "v25-sla-card", "v25-vlan-card", "v25-talkers-card"]) {
      document.getElementById(id)?.remove();
    }
    mountV25StatsCards();
    document.getElementById("settings-v25-updates-card")?.remove();
    mountUpdateSettingsCard();
    document.getElementById("v25-runbook-box")?.remove();
    enhanceInspector();
  }

  function boot() {
    mountV25StatsCards();
    mountUpdateSettingsCard();
    // Observe Inspector changes so Runbook/QR/Layer-1 panel attaches whenever a device is inspected
    const insp = document.getElementById("inspector-body") || document.getElementById("inspector");
    if (insp && !insp.dataset.v25Obs) {
      insp.dataset.v25Obs = "1";
      new MutationObserver(() => enhanceInspector()).observe(insp, { childList: true, subtree: false });
    }
    // Deep-link ?node=<id> support for scanned QR labels
    try {
      const nid = new URLSearchParams(location.search).get("node");
      if (nid) {
        setTimeout(() => window.LanMapApp?.inspectNode?.(nid), 900);
      }
    } catch (_) {}
  }

  window.LanMapV25 = { refreshLanguage, checkUpdates, openQrLabelModal };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  } else {
    setTimeout(boot, 500);
  }
})();;

/* === lannoc-v26.js === */
/* LAN NOC v2.6.0 UI Suite (100% localized, zero hardcoded UI strings):
 * - Network Health Score (0-100) SVG Ring & Breakdown Card in Stats
 * - Per-Device Change History Timeline in Inspector
 * - One-Click Config Export / Import Migration Bundle in Settings (Backups)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts = {}) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) { throw new Error(`HTTP ${r.status}`); }
    if (!r.ok) throw new Error((j && j.error) ? j.error : `HTTP ${r.status}`);
    return j;
  }

  // -------------------------------------------------------------------------
  // 1. Network Health Score Card (Top of Stats Grid)
  // -------------------------------------------------------------------------
  function mountHealthScoreCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!grid || document.getElementById("v26-health-card")) return;
    const card = document.createElement("div");
    card.id = "v26-health-card";
    card.className = "stats-chart-card full-span";
    card.dataset.statsId = "v26-health-card";
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:8px">
        <h3>💚 ${esc(t("v26HealthTitle", "Network Health Score"))}</h3>
        <button type="button" class="btn xs" id="v26-refresh-health">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      <div id="v26-health-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    const headerCard = grid.querySelector('[data-stats-id="header"]');
    if (headerCard && headerCard.nextSibling) {
      grid.insertBefore(card, headerCard.nextSibling);
    } else {
      grid.prepend(card);
    }
    card.querySelector("#v26-refresh-health")?.addEventListener("click", loadHealthScore);
    loadHealthScore();
  }

  async function loadHealthScore() {
    const body = document.getElementById("v26-health-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v26/health-score");
      const sc = Number(j.score) || 0;
      const color = j.status === "ok" ? "#34d399" : (j.status === "warn" ? "#fbbf24" : "#f87171");
      const r = 30;
      const circ = 2 * Math.PI * r;
      const offset = circ * (1 - sc / 100);
      const b = j.breakdown || {};
      const av = b.availability || {};
      const ws = b.wanSla || {};
      const se = b.security || {};
      const ex = b.expiries || {};
      body.innerHTML = `
        <div style="display:flex;align-items:center;gap:18px;flex-wrap:wrap">
          <div style="position:relative;width:76px;height:76px;flex-shrink:0">
            <svg width="76" height="76" viewBox="0 0 76 76">
              <circle cx="38" cy="38" r="${r}" fill="none" stroke="rgba(148,163,184,0.18)" stroke-width="7"/>
              <circle cx="38" cy="38" r="${r}" fill="none" stroke="${color}" stroke-width="7" stroke-linecap="round"
                stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}" transform="rotate(-90 38 38)"/>
              <text x="38" y="42" text-anchor="middle" fill="${color}" font-size="18" font-weight="900">${sc}</text>
            </svg>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;flex:1;min-width:240px">
            <button type="button" class="v24-pill ${av.criticalOffline ? "err" : "ok"}" data-health-cat="discovery" style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthAvail", "Availability"))} ↗</span>
              <b>${av.online ?? 0}/${av.total ?? 0} (${av.score ?? 0}/${av.max ?? 40})</b>
            </button>
            <button type="button" class="v24-pill ${ws.slaMet === false ? "warn" : "ok"}" data-health-cat="network" style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthWan", "WAN SLA"))} ↗</span>
              <b>${ws.uptimePct ?? 100}% (${ws.score ?? 0}/${ws.max ?? 25})</b>
            </button>
            <button type="button" class="v24-pill ${se.highRisk ? "err" : (se.mediumRisk ? "warn" : "ok")}" data-health-cat="security" style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthSec", "Security Audit"))} ↗</span>
              <b>${se.score ?? 0}/${se.max ?? 20}</b>
            </button>
            <button type="button" class="v24-pill ${ex.expired ? "err" : (ex.critical ? "warn" : "ok")}" data-health-cat="backups" style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthExp", "Expiries"))} ↗</span>
              <b>${ex.score ?? 0}/${ex.max ?? 15}</b>
            </button>
          </div>
        </div>
      `;
      body.querySelectorAll("[data-health-cat]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const cat = btn.dataset.healthCat;
          window.LanMapApp?.switchTab?.("settings");
          window._openSettingsCategory?.(cat);
        });
      });
    } catch (err) {
      body.innerHTML = `<div class="v24-pill err">⚠ ${esc(trMsg(err.message || err))}</div>`;
    }
  }

  // -------------------------------------------------------------------------
  // 2. Per-Device Change History Timeline (Inspector)
  // -------------------------------------------------------------------------
  function fieldLabel(f) {
    const map = {
      ip: "IP",
      mac: "MAC",
      status: t("v24ColStatus", "Status"),
      ports: t("v24ColPorts", "Ports"),
      firmware: t("v26FieldFirmware", "Firmware"),
    };
    return map[f] || f;
  }

  async function mountInspectorHistory() {
    const insp = document.getElementById("inspector-body") || document.getElementById("inspector");
    if (!insp) return;
    const node = window.LanMapApp?.getSelectedNode?.();
    if (!node || insp.querySelector("#v26-dev-history-box")) return;

    const box = document.createElement("div");
    box.id = "v26-dev-history-box";
    box.className = "v24-card";
    box.style.marginTop = "10px";
    box.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>🕒 ${esc(t("v26DevHistoryTitle", "Device Change History"))}</h3>
      </div>
      <div id="v26-dev-history-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    insp.appendChild(box);

    const body = box.querySelector("#v26-dev-history-body");
    try {
      const j = await fetchJson(`/api/v26/device-history?nodeId=${encodeURIComponent(node.id)}`);
      const rows = (j.entries || []).slice(0, 15).map((e) => {
        const dt = (window.LanMapI18n?.formatTs?.(e.ts) ?? String(e.ts || "").replace("T", " ").slice(0, 16));
        const detail = e.from ? `${e.from} → ${e.to}` : e.to;
        return `<tr><td style="white-space:nowrap;font-size:11px;opacity:0.8">${esc(dt)}</td><td><span class="v24-pill" style="font-size:10px">${esc(fieldLabel(e.field))}</span></td><td style="font-size:11px">${esc(detail)}</td></tr>`;
      }).join("");
      body.innerHTML = rows
        ? `<table class="v24-table"><tbody>${rows}</tbody></table>`
        : `<div class="hint">${esc(t("v26NoDevHistory", "No IP, MAC, port, firmware, or status changes recorded yet for this device."))}</div>`;
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  // -------------------------------------------------------------------------
  // 3. One-Click Config Export / Import Migration Bundle (Settings -> Backups)
  // -------------------------------------------------------------------------
  function mountBundleSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!grid || document.getElementById("settings-v26-bundle-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v26-bundle-card";
    card.className = "settings-card";
    card.dataset.settingsCat = "backups";
    let curCat = "hub";
    try { curCat = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    if (curCat !== "all" && curCat !== "backups") card.classList.add("hidden");
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📦 ${esc(t("v26BundleTitle", "Migration Bundle (Export / Import All)"))}</h2>
      </div>
      <p class="hint">${esc(t("v26BundleHint", "Export topology, settings, rack layouts, and WoL schedules into a single JSON file to migrate between Docker and Windows."))}"</p>
      <div class="v24-row">
        <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;cursor:pointer">
          <input type="checkbox" id="v26-bundle-secrets" />
          <span>${esc(t("v26BundleIncSecrets", "Include saved passwords & API keys"))}</span>
        </label>
        <button type="button" class="btn primary" id="v26-bundle-export">⬇ ${esc(t("v26BundleExportBtn", "Export Bundle"))}</button>
        <label class="btn" style="cursor:pointer;margin:0">
          ⬆ ${esc(t("v26BundleImportBtn", "Import Bundle"))}
          <input type="file" id="v26-bundle-file" accept=".json,application/json" style="display:none" />
        </label>
      </div>
      <div class="hint" id="v26-bundle-msg"></div>
    `;
    // Clean stray quote if any
    card.querySelector("p.hint").textContent = t("v26BundleHint", "Export topology, settings, rack layouts, and WoL schedules into a single JSON file to migrate between Docker and Windows.");
    grid.appendChild(card);

    card.querySelector("#v26-bundle-export")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v26-bundle-msg");
      const incSec = !!card.querySelector("#v26-bundle-secrets")?.checked;
      try {
        const j = await fetchJson(`/api/v26/bundle/export?secrets=${incSec ? "1" : "0"}`, { headers: adminHeaders() });
        const blob = new Blob([JSON.stringify(j, null, 2)], { type: "application/json;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `lan-noc-bundle-${new Date().toISOString().slice(0, 10)}.json`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
        if (msg) msg.textContent = t("v26BundleExportOk", "✓ Migration bundle exported.");
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });

    card.querySelector("#v26-bundle-file")?.addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const msg = card.querySelector("#v26-bundle-msg");
      try {
        const txt = await file.text();
        const bundle = JSON.parse(txt);
        await fetchJson("/api/v26/bundle/import", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify(bundle),
        });
        if (msg) msg.textContent = t("v26BundleImportOk", "✓ Bundle imported! Reloading…");
        setTimeout(() => location.reload(), 1200);
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      } finally {
        e.target.value = "";
      }
    });
  }

  function refreshLanguage() {
    document.getElementById("v26-health-card")?.remove();
    mountHealthScoreCard();
    document.getElementById("settings-v26-bundle-card")?.remove();
    mountBundleSettingsCard();
    document.getElementById("v26-dev-history-box")?.remove();
    mountInspectorHistory();
  }

  function boot() {
    mountHealthScoreCard();
    mountBundleSettingsCard();
    const insp = document.getElementById("inspector-body") || document.getElementById("inspector");
    if (insp && !insp.dataset.v26Obs) {
      insp.dataset.v26Obs = "1";
      new MutationObserver(() => mountInspectorHistory()).observe(insp, { childList: true, subtree: false });
    }
  }

  window.LanMapV26 = { refreshLanguage, loadHealthScore };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 550));
  } else {
    setTimeout(boot, 550);
  }
})();;

/* === lannoc-v28.js === */
/* LAN NOC v2.8.0 UI Suite:
 * 1. AdGuard Home & Pi-hole Live DNS Blocker (Settings card, Stats card, per-device inspector stats)
 * 2. Incident Timeline & Post-Mortem Log (auto-grouped outages + root-cause/fix notes)
 * 3. In-App "What's New" Changelog Modal for GitHub Release Update Checker
 * 4. Configurable Auto-Backup Retention (Max Backups to Keep)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) {
      const msg = (j && (j.error || j.message)) || `HTTP ${r.status}`;
      throw new Error(msg);
    }
    return j || {};
  }

  function ensureStyles() {
    if (document.getElementById("lanmap-v28-css")) return;
    const st = document.createElement("style");
    st.id = "lanmap-v28-css";
    st.textContent = `
      .v28-kpi-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; margin: 10px 0; }
      .v28-kpi { padding: 8px 10px; border-radius: 8px; background:var(--panel2); border: 1px solid rgba(148,163,184,0.16); }
      .v28-kpi .lbl { font-size: 10px; text-transform: uppercase; letter-spacing: 0.4px; color: var(--muted, #94a3b8); font-weight: 600; }
      .v28-kpi .val { font-size: 15px; font-weight: 700; margin-top: 2px; }
      .v28-split { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; margin-top: 8px; }
      .v28-list { list-style: none; margin: 0; padding: 0; font-size: 12px; }
      .v28-list li { display: flex; justify-content: space-between; gap: 8px; padding: 4px 0; border-bottom: 1px solid rgba(148,163,184,0.12); }
      .v28-list li span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .v28-inc-item { padding: 10px 12px; border-radius: 9px; border: 1px solid var(--border, #263248); background:var(--panel2); margin-bottom: 8px; }
      .v28-inc-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
      .v28-inc-notes { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 8px; margin-top: 8px; }
      .v28-inc-notes textarea { width: 100%; min-height: 54px; resize: vertical; font-size: 12px; background: var(--bg, #0b1120); color: var(--text, #e2e8f0); border: 1px solid var(--border, #334155); border-radius: 6px; padding: 6px 8px; }
      .v28-modal-bd { position: fixed; inset: 0; z-index: 2600; background: rgba(2,6,23,0.72); display: none; align-items: center; justify-content: center; padding: 16px; }
      .v28-modal-bd.open { display: flex; }
      .v28-modal { width: min(620px, 95vw); max-height: 82vh; display: flex; flex-direction: column; border-radius: 12px; background: var(--panel, #111827); border: 1px solid var(--border, #334155); box-shadow: 0 20px 50px rgba(0,0,0,0.55); overflow: hidden; }
      .v28-modal-head { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; border-bottom: 1px solid var(--border, #263248); }
      .v28-modal-body { padding: 14px 16px; overflow: auto; font-size: 13px; line-height: 1.55; }
      .v28-modal-foot { display: flex; justify-content: flex-end; gap: 8px; padding: 10px 16px; border-top: 1px solid var(--border, #263248); flex-wrap: wrap; }
      .v28-md-notes { white-space: pre-wrap; font-family: inherit; background:var(--panel2); border: 1px solid rgba(148,163,184,0.18); border-radius: 8px; padding: 12px; font-size: 12.5px; }
      .v28-hover-tip { position: fixed; z-index: 2500; pointer-events: none; min-width: 210px; max-width: 280px; padding: 9px 11px; border-radius: 10px; background: var(--panel, #0f172a); backdrop-filter: blur(10px); border: 1px solid rgba(56,189,248,0.55); box-shadow: 0 14px 34px rgba(0,0,0,0.72); color: var(--text, #f8fafc); font-size: 11.5px; display: none; }
      .v28-hover-tip.show { display: block; }
      .v28-bar-row { display: grid; grid-template-columns: 44px 1fr 38px; align-items: center; gap: 6px; margin-top: 4px; font-size: 10.5px; }
      .v28-bar-track { height: 5px; border-radius: 999px; background: rgba(148,163,184,0.22); overflow: hidden; }
      .v28-bar-fill { height: 100%; border-radius: 999px; }
    `;
    document.head.appendChild(st);
  }

  // -------------------------------------------------------------------------
  // 1. AdGuard Home / Pi-hole Live DNS Integration
  // -------------------------------------------------------------------------
  let lastDnsStats = null;

  function mountDnsBlockerSettings() {
    const settingsGrid = document.querySelector("#settings-view .settings-grid");
    if (!settingsGrid || document.getElementById("settings-dnsblocker-card")) return;

    const card = document.createElement("div");
    card.className = "settings-card";
    card.id = "settings-dnsblocker-card";
    card.dataset.v26Cat = "dns";
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🛡️ ${esc(t("v28DnsTitle", "AdGuard Home / Pi-hole DNS Blocker"))}</h2>
          <span class="badge" id="v28-dns-badge">${esc(t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;align-items:center;gap:10px">
          <label class="chk" style="margin:0"><input type="checkbox" id="v28-dns-enabled" /><span>${esc(window.LanMapI18n?.t?.("textMap.Enable Integration", "Enable Integration") || "Enable Integration")}</span></label>
          <button type="button" class="btn xs primary" id="v28-dns-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v28DnsHint", "Pull live DNS query volume, block percentage, top blocked domains, and per-client stats from AdGuard Home or Pi-hole (v5/v6)."))}</p>
      <div class="v24-row">
        <select id="v28-dns-prov" class="btn xs">
          <option value="none">${esc(t("v28DnsDisabled", "Disabled"))}</option>
          <option value="adguard">AdGuard Home</option>
          <option value="pihole">Pi-hole (v5 / v6)</option>
        </select>
        <input id="v28-dns-url" type="text" placeholder="${esc(t("v28DnsUrlPh", "http://192.168.0.10:3000 or http://192.168.0.11"))}" style="flex:1;min-width:200px" />
      </div>
      <div class="v24-row">
        <input id="v28-dns-user" type="text" placeholder="${esc(t("v28DnsUserPh", "Username (AdGuard Home)"))}" style="flex:1;min-width:140px" />
        <input id="v28-dns-secret" type="password" placeholder="${esc(t("v28DnsSecretPh", "Password / Pi-hole API Token"))}" style="flex:1;min-width:160px" />
      </div>
      <div class="hint" id="v28-dns-msg"></div>
    `;
    settingsGrid.appendChild(card);

    const syncDnsBadge = () => {
      const prov = card.querySelector("#v28-dns-prov")?.value || "none";
      const on = prov !== "none";
      const en = card.querySelector("#v28-dns-enabled");
      if (en) en.checked = on;
      const b = card.querySelector("#v28-dns-badge");
      if (b) {
        b.className = on ? "badge ok" : "badge";
        b.textContent = on ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured");
      }
    };
    card.querySelector("#v28-dns-enabled")?.addEventListener("change", (ev) => {
      const p = card.querySelector("#v28-dns-prov");
      if (p) {
        if (ev.target.checked && p.value === "none") p.value = "adguard";
        else if (!ev.target.checked) p.value = "none";
      }
      syncDnsBadge();
    });
    card.querySelector("#v28-dns-prov")?.addEventListener("change", syncDnsBadge);

    fetchJson("/api/settings").then((s) => {
      // Set up in the older Pi-hole / AdGuard card (now merged into this one): show those values.
      const dg = s.dnsGuard || {};
      if ((!s.dnsBlockerProvider || s.dnsBlockerProvider === "none") && dg.url && dg.enabled !== false) {
        s = { ...s, dnsBlockerProvider: dg.type === "adguard" ? "adguard" : "pihole", dnsBlockerUrl: dg.url, dnsBlockerHasSecret: s.dnsBlockerHasSecret || dg.hasToken };
      }
      if (s.dnsBlockerProvider && card.querySelector("#v28-dns-prov")) card.querySelector("#v28-dns-prov").value = s.dnsBlockerProvider;
      if (s.dnsBlockerUrl && card.querySelector("#v28-dns-url")) card.querySelector("#v28-dns-url").value = s.dnsBlockerUrl;
      syncDnsBadge();
      if (s.dnsBlockerUser && card.querySelector("#v28-dns-user")) card.querySelector("#v28-dns-user").value = s.dnsBlockerUser;
      if (s.dnsBlockerHasSecret && card.querySelector("#v28-dns-secret")) {
        card.querySelector("#v28-dns-secret").placeholder = t("v28DnsSecretSavedPh", "Saved (leave blank to keep)");
      }
    }).catch(() => {});

    card.querySelector("#v28-dns-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v28-dns-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v28/dns-blocker/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            provider: card.querySelector("#v28-dns-prov")?.value || "none",
            url: card.querySelector("#v28-dns-url")?.value || "",
            user: card.querySelector("#v28-dns-user")?.value || "",
            secret: card.querySelector("#v28-dns-secret")?.value || "",
          }),
        });
        if (res.stats?.ok) {
          lastDnsStats = res.stats;
          if (msg) msg.textContent = `✓ ${t("v28DnsConnected", "Connected")} (${Number(res.stats.totalQueries || 0).toLocaleString()} queries, ${res.stats.blockedPct ?? 0}% blocked)`;
          renderDnsBlockerStats();
        } else if (res.stats?.configured === false) {
          lastDnsStats = res.stats;
          if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
          renderDnsBlockerStats();
        } else {
          if (msg) msg.textContent = `⚠ ${trMsg(res.stats?.error || "Connection failed")}`;
        }
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
  }

  function mountDnsBlockerStatsCard() {
    const statsGrid = document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v28-dnsblocker-card")) return;
    const card = document.createElement("div");
    card.id = "v28-dnsblocker-card";
    card.className = "v24-card";
    card.innerHTML = `
      <div class="v24-head">
        <h3>🛡️ ${esc(t("v28DnsTitle", "AdGuard Home / Pi-hole DNS Blocker"))}</h3>
        <div class="v24-row" style="margin:0">
          <button type="button" class="btn xs" id="v28-dns-cfg">⚙ ${esc(t("v27CmdSettings", "Settings"))}</button>
          <button type="button" class="btn xs" id="v28-dns-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
        </div>
      </div>
      <div id="v28-dns-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);
    card.querySelector("#v28-dns-cfg")?.addEventListener("click", () => window._openSettingsCategory?.("dns"));
    card.querySelector("#v28-dns-refresh")?.addEventListener("click", () => loadDnsBlockerStats(true));
  }

  async function loadDnsBlockerStats(force = false) {
    try {
      lastDnsStats = await fetchJson(`/api/v28/dns-blocker${force ? "?force=1" : ""}`);
    } catch (err) {
      lastDnsStats = { ok: false, configured: false, error: err.message };
    }
    renderDnsBlockerStats();
  }

  function renderDnsBlockerStats() {
    const body = document.getElementById("v28-dns-body");
    if (!body) return;
    const d = lastDnsStats;
    if (!d || !d.configured) {
      body.innerHTML = `<div class="hint">${esc(t("v28DnsNotConfigured", "Not configured yet. Click Settings → Integrations to connect AdGuard Home or Pi-hole."))}</div>`;
      return;
    }
    if (!d.ok) {
      body.innerHTML = `<div class="v24-pill err">⚠ ${esc(trMsg(d.error || "Unavailable"))}</div>`;
      return;
    }
    const provLbl = d.provider === "adguard" ? "AdGuard Home" : "Pi-hole";
    const blockedList = (d.topBlocked || []).slice(0, 6).map((x) => `<li><span title="${esc(x.domain)}">${esc(x.domain)}</span><b>${Number(x.count).toLocaleString()}</b></li>`).join("") || `<li class="hint">—</li>`;
    const clientList = (d.topClients || []).slice(0, 6).map((x) => `<li><span>${esc(x.name || x.ip)}</span><b>${Number(x.queries).toLocaleString()}</b></li>`).join("") || `<li class="hint">—</li>`;
    body.innerHTML = `
      <div class="v28-kpi-row">
        <div class="v28-kpi"><div class="lbl">${esc(provLbl)}</div><div class="val" style="color:${d.protectionEnabled ? "#34d399" : "#fbbf24"}">${d.protectionEnabled ? esc(t("v28DnsActive", "Active")) : esc(t("v28DnsPaused", "Paused"))}</div></div>
        <div class="v28-kpi"><div class="lbl">${esc(t("v28DnsTotalQ", "DNS Queries"))}</div><div class="val">${Number(d.totalQueries || 0).toLocaleString()}</div></div>
        <div class="v28-kpi"><div class="lbl">${esc(t("v28DnsBlocked", "Blocked"))}</div><div class="val" style="color:#f87171">${Number(d.blockedQueries || 0).toLocaleString()} <small>(${d.blockedPct}%)</small></div></div>
        ${d.avgProcessingMs ? `<div class="v28-kpi"><div class="lbl">${esc(t("v28DnsAvgMs", "Avg Lookup"))}</div><div class="val">${d.avgProcessingMs} ms</div></div>` : ""}
      </div>
      <div class="v28-split">
        <div>
          <div style="font-size:11px;font-weight:700;color:var(--muted);text-transform:uppercase;margin-bottom:4px">🚫 ${esc(t("v28DnsTopBlocked", "Top Blocked Domains"))}</div>
          <ul class="v28-list">${blockedList}</ul>
        </div>
        <div>
          <div style="font-size:11px;font-weight:700;color:var(--muted);text-transform:uppercase;margin-bottom:4px">💻 ${esc(t("v28DnsTopClients", "Top Clients"))}</div>
          <ul class="v28-list">${clientList}</ul>
        </div>
      </div>
    `;
  }

  function getClientDnsStats(ip) {
    if (!ip || !lastDnsStats?.ok || !Array.isArray(lastDnsStats.topClients)) return null;
    return lastDnsStats.topClients.find((c) => c.ip === ip || c.name === ip) || null;
  }

  // -------------------------------------------------------------------------
  // 2. Incident Timeline & Post-Mortem Log
  // -------------------------------------------------------------------------
  let cachedIncidents = [];

  function mountIncidentsCard() {
    const statsGrid = document.getElementById("audit-grid") || document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v28-incidents-card")) return;

    const card = document.createElement("div");
    card.id = "v28-incidents-card";
    card.className = "v24-card";
    card.innerHTML = `
      <div class="v24-head">
        <h3>🚨 ${esc(t("v28IncTitle", "Incident Timeline & Post-Mortem Log"))}</h3>
        <div class="v24-row" style="margin:0">
          <button type="button" class="btn xs primary" id="v28-inc-new">＋ ${esc(t("v28IncLogBtn", "Log Incident"))}</button>
          <button type="button" class="btn xs" id="v28-inc-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
        </div>
      </div>
      <div id="v28-inc-form" class="hidden" style="margin-bottom:10px;padding:10px;border-radius:8px;border:1px solid var(--border,#334155);background:var(--panel2)">
        <div class="v24-row">
          <input id="v28-inc-f-title" type="text" placeholder="${esc(t("v28IncTitlePh", "Incident title (e.g. ISP Fiber Drop / Switch Reboot)"))}" style="flex:1;min-width:200px" />
          <select id="v28-inc-f-sev" class="btn xs">
            <option value="critical">${esc(t("v28SevCrit", "Critical"))}</option>
            <option value="warning" selected>${esc(t("v28SevWarn", "Warning"))}</option>
            <option value="info">${esc(t("v28SevInfo", "Info"))}</option>
          </select>
          <button type="button" class="btn xs primary" id="v28-inc-f-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
        <div class="v28-inc-notes">
          <textarea id="v28-inc-f-root" placeholder="${esc(t("v28IncRootPh", "Root cause notes…"))}"></textarea>
          <textarea id="v28-inc-f-res" placeholder="${esc(t("v28IncResPh", "Resolution / fix notes…"))}"></textarea>
        </div>
      </div>
      <div id="v28-inc-list" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);

    card.querySelector("#v28-inc-new")?.addEventListener("click", () => {
      card.querySelector("#v28-inc-form")?.classList.toggle("hidden");
    });
    card.querySelector("#v28-inc-refresh")?.addEventListener("click", () => loadIncidents());
    card.querySelector("#v28-inc-f-save")?.addEventListener("click", async () => {
      const title = (card.querySelector("#v28-inc-f-title")?.value || "").trim();
      if (!title) return;
      try {
        await fetchJson("/api/v28/incidents", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            title,
            severity: card.querySelector("#v28-inc-f-sev")?.value || "warning",
            rootCause: card.querySelector("#v28-inc-f-root")?.value || "",
            resolution: card.querySelector("#v28-inc-f-res")?.value || "",
          }),
        });
        card.querySelector("#v28-inc-f-title").value = "";
        card.querySelector("#v28-inc-f-root").value = "";
        card.querySelector("#v28-inc-f-res").value = "";
        card.querySelector("#v28-inc-form")?.classList.add("hidden");
        loadIncidents();
      } catch (err) {
        (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
      }
    });
  }

  async function loadIncidents() {
    try {
      const j = await fetchJson("/api/v28/incidents");
      cachedIncidents = Array.isArray(j.incidents) ? j.incidents : [];
    } catch (_) {
      cachedIncidents = [];
    }
    renderIncidents();
  }

  function renderIncidents() {
    const listEl = document.getElementById("v28-inc-list");
    if (!listEl) return;
    if (!cachedIncidents.length) {
      listEl.innerHTML = `<div class="hint">${esc(t("v28IncEmpty", "No incidents logged yet. Outages are automatically grouped here, or click ＋ Log Incident to record one."))}</div>`;
      return;
    }
    listEl.innerHTML = cachedIncidents.slice(0, 12).map((inc) => {
      const sevCls = inc.severity === "critical" ? "err" : inc.severity === "warning" ? "warn" : "ok";
      const stCls = inc.status === "resolved" ? "ok" : "err";
      const stLbl = inc.status === "resolved" ? t("v28IncResolved", "Resolved") : t("v28IncOpen", "Open");
      const nodesHtml = (inc.affectedNodes || []).slice(0, 6).map((n) => `<span class="v24-pill" style="font-size:10px">${esc(n.label || n.id)}</span>`).join(" ");
      const dt = inc.startedAt ? (window.LanMapI18n?.formatTs?.(inc.startedAt) ?? inc.startedAt.replace("T", " ").replace("Z", " UTC")) : "";
      return `
        <div class="v28-inc-item" data-inc-id="${esc(inc.id)}">
          <div class="v28-inc-head">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
              <span class="v24-pill ${sevCls}">${esc(inc.severity)}</span>
              <span class="v24-pill ${stCls}">${esc(stLbl)}</span>
              <strong>${esc(inc.title)}</strong>
              <small class="hint">${esc(dt)}${inc.durationMin ? ` · ${inc.durationMin}m` : ""}</small>
            </div>
            <div style="display:flex;gap:5px">
              <button type="button" class="btn xs" data-inc-toggle="${esc(inc.id)}">${inc.status === "resolved" ? esc(t("v28IncReopen", "Reopen")) : esc(t("v28IncResolve", "Resolve"))}</button>
              <button type="button" class="btn xs primary" data-inc-save="${esc(inc.id)}">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
              <button type="button" class="btn xs danger" data-inc-del="${esc(inc.id)}">🗑</button>
            </div>
          </div>
          ${nodesHtml ? `<div style="margin-top:6px;display:flex;gap:4px;flex-wrap:wrap">${nodesHtml}</div>` : ""}
          <div class="v28-inc-notes">
            <textarea data-inc-root="${esc(inc.id)}" placeholder="${esc(t("v28IncRootPh", "Root cause notes…"))}">${esc(inc.rootCause || "")}</textarea>
            <textarea data-inc-res="${esc(inc.id)}" placeholder="${esc(t("v28IncResPh", "Resolution / fix notes…"))}">${esc(inc.resolution || "")}</textarea>
          </div>
        </div>
      `;
    }).join("");

    listEl.querySelectorAll("[data-inc-save]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.incSave;
        const inc = cachedIncidents.find((x) => x.id === id);
        if (!inc) return;
        const rootCause = listEl.querySelector(`[data-inc-root="${CSS.escape(id)}"]`)?.value || "";
        const resolution = listEl.querySelector(`[data-inc-res="${CSS.escape(id)}"]`)?.value || "";
        try {
          await fetchJson("/api/v28/incidents", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ id, rootCause, resolution, status: inc.status, severity: inc.severity }),
          });
          btn.textContent = "✓";
          setTimeout(() => { btn.textContent = `💾 ${t("v24SaveBtn", "Save")}`; }, 1200);
        } catch (err) {
          (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
        }
      });
    });

    listEl.querySelectorAll("[data-inc-toggle]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.incToggle;
        const inc = cachedIncidents.find((x) => x.id === id);
        if (!inc) return;
        const nextStatus = inc.status === "resolved" ? "open" : "resolved";
        try {
          await fetchJson("/api/v28/incidents", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ id, status: nextStatus }),
          });
          loadIncidents();
        } catch (err) {
          (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
        }
      });
    });

    listEl.querySelectorAll("[data-inc-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.incDel;
        try {
          await fetchJson("/api/v28/incidents/delete", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ id }),
          });
          loadIncidents();
        } catch (err) {
          (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
        }
      });
    });
  }

  // -------------------------------------------------------------------------
  // 3. In-App "What's New" Changelog Modal (attached to v25 Updates Card)
  // -------------------------------------------------------------------------
  function openChangelogModal(info) {
    ensureStyles();
    let bd = document.getElementById("v28-changelog-bd");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v28-changelog-bd";
      bd.className = "v28-modal-bd";
      bd.addEventListener("click", (e) => { if (e.target === bd) bd.classList.remove("open"); });
      document.body.appendChild(bd);
    }
    const ver = info?.latestVersion ? `v${info.latestVersion}` : "";
    const pub = info?.publishedAt ? info.publishedAt.slice(0, 10) : "";
    const notes = info?.notes || t("v28ChangelogEmpty", "No release notes available.");
    bd.innerHTML = `
      <div class="v28-modal">
        <div class="v28-modal-head">
          <strong>📋 ${esc(t("v28WhatsNewTitle", "What's New"))} ${esc(ver)} ${pub ? `<small class="hint">(${esc(pub)})</small>` : ""}</strong>
          <button type="button" class="btn xs" id="v28-cl-close">✕</button>
        </div>
        <div class="v28-modal-body">
          <div style="font-weight:700;margin-bottom:8px">${esc(info?.releaseName || ver)}</div>
          <div class="v28-md-notes">${esc(notes)}</div>
        </div>
        <div class="v28-modal-foot">
          ${info?.windowsInstallerUrl ? `<a class="btn xs primary" href="${esc(info.windowsInstallerUrl)}" target="_blank" rel="noopener noreferrer">⬇ ${esc(t("v25DownloadWinBtn", "Download Windows Installer"))}</a>` : ""}
          <a class="btn xs" href="${esc(info?.releaseUrl || "https://github.com/stsfin/lannoc/releases")}" target="_blank" rel="noopener noreferrer">↗ GitHub</a>
          <button type="button" class="btn xs" id="v28-cl-ok">${esc(t("closeBtn", "Close"))}</button>
        </div>
      </div>
    `;
    bd.classList.add("open");
    bd.querySelector("#v28-cl-close")?.addEventListener("click", () => bd.classList.remove("open"));
    bd.querySelector("#v28-cl-ok")?.addEventListener("click", () => bd.classList.remove("open"));
  }

  function enhanceUpdateCardWithChangelog() {
    const card = document.getElementById("settings-v25-updates-card") || document.getElementById("settings-updates-card");
    if (!card || document.getElementById("v28-whatsnew-btn")) return;
    const head = card.querySelector(".settings-card-head");
    if (!head) return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "v28-whatsnew-btn";
    btn.className = "btn xs";
    btn.textContent = `📋 ${t("v28WhatsNewBtn", "What's New")}`;
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        const info = await fetchJson("/api/v25/update-check");
        openChangelogModal(info);
      } catch (err) {
        (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
      } finally {
        btn.disabled = false;
      }
    });
    head.appendChild(btn);
  }

  // -------------------------------------------------------------------------
  // 4. Configurable Auto-Backup Retention (Max Backups to Keep)
  // -------------------------------------------------------------------------
  function mountBackupRetentionControl() {
    const bCard = document.getElementById("settings-backups-card");
    if (!bCard || document.getElementById("v28-backup-retention-row")) return;
    const row = document.createElement("div");
    row.id = "v28-backup-retention-row";
    row.className = "v24-row";
    row.style.marginTop = "10px";
    row.innerHTML = `
      <label for="v28-max-backups" style="font-size:12px;font-weight:600">🗄 ${esc(t("v28MaxBackupsLbl", "Max Auto-Backups to Keep"))}</label>
      <input id="v28-max-backups" type="number" min="3" max="100" value="10" style="width:72px" />
      <button type="button" class="btn xs primary" id="v28-save-max-backups">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      <span class="hint" id="v28-max-backups-msg"></span>
    `;
    bCard.appendChild(row);

    fetchJson("/api/settings").then((s) => {
      const inp = row.querySelector("#v28-max-backups");
      if (inp && s.maxBackups) inp.value = s.maxBackups;
    }).catch(() => {});

    row.querySelector("#v28-save-max-backups")?.addEventListener("click", async () => {
      const msg = row.querySelector("#v28-max-backups-msg");
      const val = Math.max(3, Math.min(100, Number(row.querySelector("#v28-max-backups")?.value) || 10));
      try {
        await fetchJson("/api/settings", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ maxBackups: val }),
        });
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
  }

  // -------------------------------------------------------------------------
  // 5. Live Bandwidth & Latency Heat-Lines + Hover Metric Sparkline Tooltip
  // -------------------------------------------------------------------------
  let heatLinesOn = false;
  try { heatLinesOn = localStorage.getItem("lanmap_v28_heatlines_v1") === "true"; } catch (_) {}

  function initHeatLinesToggle() {
    const btn = document.getElementById("btn-heat-lines");
    if (!btn || btn.dataset.v28Bound) return;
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

  function getHeatLinkSuffix(link, a, b) {
    if (!heatLinesOn) return "";
    if (a?.online === false || b?.online === false) {
      return `(${t("offlineWord", "Offline")})`;
    }
    const latA = getInferredSwitchLatencyMs(a);
    const latB = getInferredSwitchLatencyMs(b);
    const vals = [latA, latB].filter((v) => v !== null);
    if (!vals.length) return "";
    const maxLat = Math.max(...vals);
    return `(${maxLat < 1 ? "<1" : Math.round(maxLat)}ms)`;
  }

  function styleHeatLink(path, link, a, b, isSel, baseStyle, tp) {
    if (!heatLinesOn || isSel || !path) return;
    const offline = a?.online === false || b?.online === false;
    if (offline) {
      path.setAttribute("stroke", "#ef4444");
      path.setAttribute("stroke-width", "2.6");
      path.setAttribute("stroke-dasharray", "6 4");
      path.setAttribute("stroke-opacity", "0.85");
      return;
    }
    const latA = getInferredSwitchLatencyMs(a) ?? 0;
    const latB = getInferredSwitchLatencyMs(b) ?? 0;
    const maxLat = Math.max(latA, latB);
    const mbps = tp ? (Number(tp.rxMbps || 0) + Number(tp.txMbps || 0)) : 0;

    let color = "#22c55e"; // < 5ms emerald
    if (maxLat >= 80) color = "#ef4444";
    else if (maxLat >= 25) color = "#f59e0b";
    else if (maxLat >= 5) color = "#38bdf8";

    // Scale stroke width smoothly with throughput (2.2px .. 6px)
    const baseW = Number(baseStyle?.width || 2.2);
    const heatW = mbps > 0 ? Math.min(6.2, Math.max(baseW + 0.6, 2.2 + Math.log10(mbps + 1) * 1.6)) : (maxLat >= 25 ? baseW + 1.0 : baseW + 0.4);
    path.setAttribute("stroke", color);
    path.setAttribute("stroke-width", heatW.toFixed(1));
    path.setAttribute("stroke-opacity", "0.95");
    if (maxLat >= 80) path.setAttribute("stroke-dasharray", "7 3");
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
      const dnsCli = getClientDnsStats(ip);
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
        const lCol = Number(lat) >= 80 ? "#f87171" : Number(lat) >= 25 ? "#fbbf24" : "#34d399";
        rows += `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:4px;font-size:11px"><span style="color:var(--muted,#94a3b8);display:inline-flex;align-items:center">${ico("wifi")}${esc(t("v30BtnPing", "Ping"))}</span><b style="color:${lCol}">${Number(lat).toFixed(1)} ms</b></div>`;
      }
      if (svcs.length) {
        const upCnt = svcs.filter((s) => s && (s.ok || s.up)).length;
        rows += `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:3px;font-size:11px"><span style="color:var(--muted,#94a3b8);display:inline-flex;align-items:center">${ico("services")}${esc(t("tabServices", "Services"))}</span><b style="color:${upCnt === svcs.length ? "#34d399" : "#fbbf24"}">${upCnt}/${svcs.length}</b></div>`;
      }
      if (cpu !== undefined && cpu !== null) rows += barRow("CPU", cpu, `${Math.round(cpu)}%`);
      else if (load1 !== undefined && load1 !== null) rows += `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:3px;font-size:11px"><span style="color:var(--muted,#94a3b8);display:inline-flex;align-items:center">${ico("cpu")}${esc(t("v56LoadLbl", "Load"))}</span><b>${Number(load1).toFixed(2)}</b></div>`;
      if (ram !== undefined && ram !== null) rows += barRow(t("v56RamLbl", "RAM"), ram, `${Math.round(ram)}%`);
      if (disk !== undefined && disk !== null) rows += barRow("Disk", disk, `${Math.round(disk)}%`);
      if (temp !== undefined && temp !== null) rows += barRow("Temp", Math.min(100, Number(temp)), `${Math.round(temp)}°C`);
      if (dnsCli) {
        rows += `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:4px;font-size:11px"><span style="color:var(--muted,#94a3b8);display:inline-flex;align-items:center">${ico("shield")}DNS</span><b>${Number(dnsCli.queries).toLocaleString()} q</b></div>`;
      }
      const dotCol = node.online === false ? "#ef4444" : "#22c55e";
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

  function refreshLanguage() {
    document.getElementById("settings-dnsblocker-card")?.remove();
    document.getElementById("v28-dnsblocker-card")?.remove();
    document.getElementById("v28-incidents-card")?.remove();
    document.getElementById("v28-whatsnew-btn")?.remove();
    document.getElementById("v28-backup-retention-row")?.remove();
    mountDnsBlockerSettings();
    mountDnsBlockerStatsCard();
    renderDnsBlockerStats();
    mountIncidentsCard();
    renderIncidents();
    enhanceUpdateCardWithChangelog();
    mountBackupRetentionControl();
  }

  window.LanMapV28 = {
    refreshLanguage,
    getClientDnsStats,
    openChangelogModal,
    loadDnsBlockerStats,
    loadIncidents,
    styleHeatLink,
    getHeatLinkSuffix,
    bindNodeHoverTooltip,
  };

  function boot() {
    ensureStyles();
    initHeatLinesToggle();
    mountDnsBlockerSettings();
    mountDnsBlockerStatsCard();
    mountIncidentsCard();
    mountBackupRetentionControl();
    setTimeout(enhanceUpdateCardWithChangelog, 400);
    loadDnsBlockerStats(false);
    loadIncidents();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  } else {
    setTimeout(boot, 220);
  }
})();;

/* === lannoc-v29.js === */
/* LAN NOC v2.9.0 UI Suite:
 * 1. Kubernetes Node-to-Pod Mini-View inside Device Inspector
 * 2. TrueNAS SCALE Storage Pool & ZFS Health Card (Stats)
 * 3. Speedtest Overlay Strip on WAN Latency Card
 * 4. Custom Map Annotations & Wall-Jack Sticky Notes (SVG overlay + Edit menu)
 * 5. Printable Homelab Runbook Binder (PDF) & Ansible Inventory (.ini/.json) in Export menu
 * 6. Port-Change & New-Service Diff Monitor Card (Stats)
 * 7. Shareable Read-Only Dashboard Profiles (?profile=<id> + Settings card)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function fmtBytes(b) {
    const n = Number(b) || 0;
    if (n >= 1e12) return `${(n / 1e12).toFixed(2)} TB`;
    if (n >= 1e9) return `${(n / 1e9).toFixed(1)} GB`;
    if (n >= 1e6) return `${(n / 1e6).toFixed(0)} MB`;
    return `${n} B`;
  }

  // -------------------------------------------------------------------------
  // 1. Kubernetes Node-to-Pod Mini-View (Device Inspector)
  // -------------------------------------------------------------------------
  let cachedK8sPods = [];

  async function refreshK8sPodsCache() {
    try {
      const j = await fetchJson("/api/v24/containers");
      if (j.kubernetes?.ok && Array.isArray(j.kubernetes.pods)) {
        cachedK8sPods = j.kubernetes.pods;
      }
    } catch (_) {}
  }

  function renderInspectorK8sHtml(node) {
    if (!node || !cachedK8sPods.length) return "";
    const ips = new Set([...(node.ips || []), node.ip].filter(Boolean));
    const lbl = String(node.label || "").toLowerCase();
    const nid = String(node.id || "").toLowerCase();
    const matched = cachedK8sPods.filter((p) => {
      const nn = String(p.nodeName || "").toLowerCase();
      const hip = String(p.hostIP || "");
      // exact names only: "k3s-1".includes would also put k3s-1's pods on k3s-10
      const short = (x) => x.split(".")[0];
      return (hip && ips.has(hip)) || (nn && (lbl === nn || short(lbl) === short(nn) || nid === nn));
    });
    if (!matched.length) return "";
    const running = matched.filter((p) => p.running).length;
    const rows = matched.slice(0, 12).map((p) => `
      <div class="kv-row" style="font-size:11px">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:170px" title="${esc(p.namespace)}/${esc(p.name)}">${esc(p.namespace)}/${esc(p.name)}</span>
        <span style="color:${p.running ? "var(--green)" : "#fbbf24"};white-space:nowrap">${esc(p.phase)} (${esc(p.ready)})${p.restarts ? ` · ↻${p.restarts}` : ""}</span>
      </div>
    `).join("");
    const more = matched.length > 12 ? `<div class="hint" style="font-size:10.5px;margin-top:3px">+ ${matched.length - 12} more</div>` : "";
    return `
      <div class="kv-box">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:4px">
          <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">☸️ ${esc(t("v29K8sNodePods", "Kubernetes Pods"))}</span>
          <span class="badge ok" style="font-size:10px">${running}/${matched.length}</span>
        </div>
        ${rows}${more}
      </div>
    `;
  }

  // -------------------------------------------------------------------------
  // 2. TrueNAS SCALE Storage Pool & ZFS Health Card (Stats)
  // -------------------------------------------------------------------------
  function mountZfsCard() {
    const statsGrid = document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v29-zfs-card")) return;
    const card = document.createElement("div");
    card.id = "v29-zfs-card";
    card.className = "v24-card hidden";
    card.innerHTML = `
      <div class="v24-head">
        <h3>💽 ${esc(t("v29ZfsTitle", "TrueNAS Storage Pools & ZFS Health"))}</h3>
        <button type="button" class="btn xs" id="v29-zfs-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      <div id="v29-zfs-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);
    card.querySelector("#v29-zfs-refresh")?.addEventListener("click", loadZfsPools);
  }

  async function loadZfsPools() {
    const card = document.getElementById("v29-zfs-card");
    const body = document.getElementById("v29-zfs-body");
    if (!card || !body) return;
    try {
      const j = await fetchJson("/api/v29/truenas-pools");
      if (!j.configured) {
        card.classList.add("hidden");
        return;
      }
      card.classList.remove("hidden");
      if (!j.ok) {
        body.innerHTML = `<div class="v24-pill warn">⚠ ${esc(trMsg(j.error || "Unavailable"))}</div>`;
        return;
      }
      const pools = j.pools || [];
      if (!pools.length) {
        body.innerHTML = `<div class="hint">${esc(t("v29ZfsEmpty", "No ZFS pools reported."))}</div>`;
        return;
      }
      const trZfs = (raw) => {
        const up = String(raw || "").trim().toUpperCase();
        if (up === "ONLINE") return t("v29ZfsOnline", "ONLINE");
        if (up === "DEGRADED") return t("v29ZfsDegraded", "DEGRADED");
        if (up === "FAULTED") return t("v29ZfsFaulted", "FAULTED");
        if (up === "OFFLINE") return t("v29ZfsOffline", "OFFLINE");
        if (up === "FINISHED") return t("v29ZfsFinished", "FINISHED");
        if (up === "SCANNING") return t("v29ZfsScanning", "SCANNING");
        return String(raw || "");
      };
      body.innerHTML = pools.map((p) => {
        const col = !p.healthy || p.status !== "ONLINE" ? "#ef4444" : p.usedPct >= 85 ? "#f59e0b" : "#34d399";
        const pillCls = p.healthy && p.status === "ONLINE" ? "ok" : "err";
        return `
          <div style="padding:8px 10px;border-radius:8px;border:1px solid rgba(148,163,184,0.18);background:var(--panel2);margin-bottom:8px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <strong>${esc(p.name)}</strong>
              <span class="v24-pill ${pillCls}">${esc(trZfs(p.status))}</span>
            </div>
            <div style="height:7px;border-radius:999px;background:rgba(148,163,184,0.2);overflow:hidden;margin:6px 0">
              <div style="height:100%;width:${Math.min(100, p.usedPct)}%;background:${col}"></div>
            </div>
            <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--muted,#94a3b8)">
              <span>${fmtBytes(p.usedBytes)} / ${fmtBytes(p.sizeBytes)} (${p.usedPct}%)</span>
              <span>${esc(t("v29ZfsFree", "Free"))}: ${fmtBytes(p.freeBytes)}${p.scrubState ? ` · ${esc(t("v29ZfsScrub", "Scrub"))}: ${esc(trZfs(p.scrubState))}` : ""}</span>
            </div>
          </div>
        `;
      }).join("");
    } catch (_) {
      card.classList.add("hidden");
    }
  }

  // -------------------------------------------------------------------------
  // 3. Port-Change & New-Service Diff Card (Stats)
  // -------------------------------------------------------------------------
  function mountPortDiffCard() {
    const statsGrid = document.getElementById("audit-grid") || document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v29-portdiff-card")) return;
    const card = document.createElement("div");
    card.id = "v29-portdiff-card";
    card.className = "v24-card";
    card.innerHTML = `
      <div class="v24-head">
        <h3>🔎 ${esc(t("v29PortDiffTitle", "Port-Change & New-Service Diff"))}</h3>
        <div class="v24-row" style="margin:0">
          <button type="button" class="btn xs primary" id="v29-port-save">📌 ${esc(t("v29PortSaveBase", "Save Baseline"))}</button>
          <button type="button" class="btn xs" id="v29-port-refresh">🔄</button>
        </div>
      </div>
      <div id="v29-portdiff-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);
    card.querySelector("#v29-port-refresh")?.addEventListener("click", loadPortDiff);
    card.querySelector("#v29-port-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v29/port-baseline", { method: "POST", headers: adminHeaders(), body: "{}" });
        loadPortDiff();
      } catch (err) {
        (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
      }
    });
  }

  async function loadPortDiff() {
    const body = document.getElementById("v29-portdiff-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v29/port-baseline");
      if (!j.hasBaseline) {
        body.innerHTML = `<div class="hint">${esc(t("v29PortNoBase", "No port baseline saved yet. Click 📌 Save Baseline to track newly opened or closed ports across your LAN."))} (${j.trackedDevices || 0} devices)</div>`;
        return;
      }
      const changes = j.changes || [];
      if (!changes.length) {
        body.innerHTML = `<div class="v24-pill ok">✓ ${esc(t("v29PortClean", "No port changes detected since baseline"))} (${esc((window.LanMapI18n?.formatTs?.(j.savedAt) ?? (j.savedAt || "").slice(0, 16).replace("T", " ")))})</div>`;
        return;
      }
      body.innerHTML = changes.map((c) => {
        const add = (c.addedPorts || []).map((p) => `<span class="v24-pill warn">+${p}</span>`).join(" ");
        const rem = (c.removedPorts || []).map((p) => `<span class="v24-pill" style="opacity:0.7">-${p}</span>`).join(" ");
        return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 0;border-bottom:1px solid rgba(148,163,184,0.14);font-size:12px"><span><b>${esc(c.label)}</b> <small class="hint">${esc(c.ip)}</small></span><div>${add} ${rem}</div></div>`;
      }).join("");
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  // -------------------------------------------------------------------------
  // 4. Speedtest Correlation Strip on WAN Latency Card
  // -------------------------------------------------------------------------
  async function mountSpeedtestOverlay() {
    const latChart = document.getElementById("wan-lat-chart");
    if (!latChart || document.getElementById("v29-st-overlay")) return;
    try {
      const st = await fetchJson("/api/speedtest").catch(() => null);
      if (!st || (!st.downloadMbps && !st.last)) return;
      const d = st.last || st;
      if (!d.downloadMbps && !d.uploadMbps) return;
      const strip = document.createElement("div");
      strip.id = "v29-st-overlay";
      strip.style.cssText = "margin-top:8px;padding:7px 10px;border-radius:8px;background:var(--panel2);border:1px solid rgba(56,189,248,0.28);display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;font-size:11.5px";
      strip.innerHTML = `
        <span>⚡ <b>${esc(t("v29SpeedOverlayLbl", "Latest ISP Speedtest"))}</b></span>
        <span style="color:#38bdf8">↓ <b>${Number(d.downloadMbps || 0).toFixed(1)}</b> Mbps</span>
        <span style="color:#34d399">↑ <b>${Number(d.uploadMbps || 0).toFixed(1)}</b> Mbps</span>
        ${d.pingMs != null ? `<span style="color:#fbbf24">📶 <b>${Number(d.pingMs).toFixed(1)}</b> ms</span>` : ""}
      `;
      latChart.parentElement?.appendChild(strip);
    } catch (_) {}
  }

  // -------------------------------------------------------------------------
  // 5. Custom Map Annotations & Wall-Jack Sticky Notes (SVG)
  // -------------------------------------------------------------------------
  let annotations = [];

  async function loadAnnotations() {
    try {
      const j = await fetchJson("/api/v29/annotations");
      if (j.ok && Array.isArray(j.annotations)) annotations = j.annotations;
      renderAnnotationsOnMap();
    } catch (_) {}
  }

  async function persistAnnotations() {
    try {
      const j = await fetchJson("/api/v29/annotations", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({ annotations }),
      });
      if (j.ok && Array.isArray(j.annotations)) annotations = j.annotations;
    } catch (_) {}
  }

  function renderAnnotationsOnMap() {
    const layer = document.getElementById("nodes-layer");
    if (!layer) return;
    layer.querySelectorAll(".v29-ann-group").forEach((el) => el.remove());
    const ns = "http://www.w3.org/2000/svg";
    for (const ann of annotations) {
      const g = document.createElementNS(ns, "g");
      g.classList.add("v29-ann-group");
      g.setAttribute("transform", `translate(${ann.x}, ${ann.y})`);
      g.style.cursor = "move";
      const icon = ann.kind === "jack" ? "🔌" : ann.kind === "warning" ? "⚠️" : "📌";
      const label = `${icon} ${ann.text}`;
      const w = Math.max(120, Math.min(280, label.length * 6.8 + 26));
      const h = 28;
      const rect = document.createElementNS(ns, "rect");
      rect.setAttribute("width", String(w));
      rect.setAttribute("height", String(h));
      rect.setAttribute("rx", "7");
      rect.setAttribute("fill", "rgba(15, 23, 42, 0.92)");
      rect.setAttribute("stroke", ann.color || "#f59e0b");
      rect.setAttribute("stroke-width", "1.5");
      rect.setAttribute("stroke-dasharray", ann.kind === "jack" ? "3 2" : "");
      const txt = document.createElementNS(ns, "text");
      txt.setAttribute("x", "9");
      txt.setAttribute("y", "18");
      txt.setAttribute("fill", "#f8fafc");
      txt.setAttribute("font-size", "11");
      txt.setAttribute("font-weight", "600");
      txt.textContent = label.length > 38 ? label.slice(0, 37) + "…" : label;
      g.appendChild(rect);
      g.appendChild(txt);

      // Drag to reposition, double-click to edit/delete
      g.addEventListener("dblclick", (e) => {
        e.stopPropagation();
        if (document.body.classList.contains("readonly-mode")) return;
        const next = prompt(t("v29AnnEditPrompt", "Edit note text (leave empty to delete):"), ann.text);
        if (next === null) return;
        if (!next.trim()) annotations = annotations.filter((a) => a.id !== ann.id);
        else ann.text = next.trim();
        renderAnnotationsOnMap();
        persistAnnotations();
      });
      g.addEventListener("mousedown", (e) => {
        if (e.button !== 0 || document.body.classList.contains("readonly-mode")) return;
        e.stopPropagation();
        const sx = e.clientX, sy = e.clientY, ox = ann.x, oy = ann.y;
        const sc = window.LanMapApp?.getView?.()?.scale || 1;
        let moved = false;
        const onMove = (ev) => {
          const dx = (ev.clientX - sx) / sc;
          const dy = (ev.clientY - sy) / sc;
          if (Math.abs(dx) > 2 || Math.abs(dy) > 2) moved = true;
          ann.x = Math.round((ox + dx) / 10) * 10;
          ann.y = Math.round((oy + dy) / 10) * 10;
          g.setAttribute("transform", `translate(${ann.x}, ${ann.y})`);
        };
        const onUp = () => {
          window.removeEventListener("mousemove", onMove);
          window.removeEventListener("mouseup", onUp);
          if (moved) persistAnnotations();
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
      });
      layer.appendChild(g);
    }
  }

  function mountEditAndExportButtons() {
    // 1. Add Map Note in Edit dropdown
    const addSwBtn = document.getElementById("btn-add-switch");
    if (addSwBtn) {
      let b = document.getElementById("btn-v29-add-note");
      if (!b) {
        b = document.createElement("button");
        b.type = "button";
        b.id = "btn-v29-add-note";
        b.className = "btn admin-only";
        b.addEventListener("click", () => {
          const text = prompt(t("v29AnnNewPrompt", "Note or Wall-Jack label (e.g. Patch #14 → Living Room):"));
          if (!text || !text.trim()) return;
          const kind = text.toLowerCase().includes("patch") || text.includes("→") ? "jack" : "note";
          annotations.push({ id: `ann-${Date.now()}`, x: 180, y: 120, text: text.trim(), kind, color: kind === "jack" ? "#38bdf8" : "#f59e0b" });
          renderAnnotationsOnMap();
          persistAnnotations();
        });
        addSwBtn.parentElement?.appendChild(b);
      }
      b.innerHTML = `${window.LanMapIcons?.svg?.("pin", 13) || ""} ${t("v29AddNoteBtn", "Add Map Note / Wall Jack")}`;
    }

    // 2. Printable Homelab Binder (PDF) + Ansible Inventory in Export dropdown
    const expBtn = document.getElementById("btn-export-md") || document.getElementById("btn-export-csv") || document.getElementById("btn-export-json");
    if (expBtn) {
      let binder = document.getElementById("btn-v29-binder");
      if (!binder) {
        binder = document.createElement("button");
        binder.type = "button";
        binder.id = "btn-v29-binder";
        binder.className = "btn";
        binder.addEventListener("click", openPrintableBinder);
        expBtn.parentElement?.appendChild(binder);
      }
      binder.innerHTML = `${window.LanMapIcons?.svg?.("fileText", 13) || ""} ${t("v29BinderBtn", "Printable Homelab Binder (PDF)")}`;

      let ans = document.getElementById("btn-v29-ansible");
      if (!ans) {
        ans = document.createElement("button");
        ans.type = "button";
        ans.id = "btn-v29-ansible";
        ans.className = "btn";
        ans.addEventListener("click", () => {
          window.open("/api/v29/ansible/inventory?format=ini", "_blank");
        });
        expBtn.parentElement?.appendChild(ans);
      }
      ans.innerHTML = `${window.LanMapIcons?.svg?.("cpu", 13) || ""} ${t("v29AnsibleExportBtn", "Ansible Inventory (.ini)")}`;
    }
  }

  async function openPrintableBinder() {
    const data = window.LanMapApp?.getData?.() || { nodes: [], links: [] };
    const nodes = data.nodes || [];
    const links = data.links || [];
    let racks = [];
    try {
      const rj = await fetchJson("/api/v24/racks");
      if (rj.ok && Array.isArray(rj.cabinets)) racks = rj.cabinets;
    } catch (_) {}
    const w = window.open("", "_blank");
    if (!w) return (window.LanMapUI ? window.LanMapUI.alert : alert)("Please allow popups to open the Printable Homelab Binder.");
    const devRows = nodes.map((n) => `<tr><td><b>${esc(n.label || n.id)}</b></td><td>${esc((n.ips || [n.ip || ""]).join(", "))}</td><td>${esc(n.mac || "—")}</td><td>${esc(n.room || "—")}</td><td>${esc(n.category || "—")}</td><td>${n.online === false ? "Offline" : "Online"}</td></tr>`).join("");
    const rackHtml = racks.map((c) => {
      const tw = (c.slots || []).reduce((a, s) => a + (Number(s.watts) || 0), 0);
      const sRows = (c.slots || []).slice().sort((a, b) => b.startU - a.startU).map((s) => `<tr><td>U${s.startU} (${s.heightU}U)</td><td>${esc(s.label)}</td><td>${esc(s.side)}</td><td>${s.watts}W</td></tr>`).join("");
      return `<h3>${esc(c.name)} (${c.width}, ${c.totalU}U · ${tw.toFixed(1)}W)</h3><table><thead><tr><th>Slot</th><th>Device</th><th>Side</th><th>Power</th></tr></thead><tbody>${sRows || "<tr><td colspan='4'>Empty</td></tr>"}</tbody></table>`;
    }).join("");
    const runbooks = nodes.filter((n) => n.runbook || n.notes).map((n) => `<div><b>${esc(n.label || n.id)}</b> (${esc((n.ips || [])[0] || "")}):<pre>${esc(n.runbook || n.notes)}</pre></div>`).join("");
    w.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>LAN NOC Homelab Binder</title><style>body{font-family:system-ui,sans-serif;color:#111;margin:24px;line-height:1.45}h1,h2,h3{margin-top:20px}table{width:100%;border-collapse:collapse;font-size:12px;margin:8px 0}th,td{border:1px solid #cbd5e1;padding:5px 8px;text-align:left}th{background:#f1f5f9}pre{background:#f8fafc;border:1px solid #e2e8f0;padding:8px;white-space:pre-wrap;font-size:11.5px}.noprint{margin-bottom:14px}@media print{.noprint{display:none}}</style></head><body><div class="noprint"><button onclick="window.print()" style="padding:8px 16px;font-size:14px;cursor:pointer">🖨 Print / Save as PDF</button></div><h1>🗺️ LAN NOC — Homelab Runbook Binder</h1><p>Generated ${new Date().toLocaleString()} · ${nodes.length} devices · ${links.length} links</p><h2>1. Device & IPAM Inventory</h2><table><thead><tr><th>Device</th><th>IP(s)</th><th>MAC</th><th>Room</th><th>Category</th><th>Status</th></tr></thead><tbody>${devRows}</tbody></table><h2>2. Rack Elevations & Power</h2>${rackHtml || "<p>No racks configured.</p>"}<h2>3. Device Runbooks & Notes</h2>${runbooks || "<p>No device runbooks recorded.</p>"}</body></html>`);
    w.document.close();
  }

  // -------------------------------------------------------------------------
  // 6. Shareable Read-Only Dashboard Profiles (?profile=<id>)
  // -------------------------------------------------------------------------
  let cachedProfiles = [];

  async function applyUrlProfileIfPresent() {
    const pid = new URLSearchParams(window.location.search).get("profile");
    if (!pid) return;
    try {
      const j = await fetchJson("/api/v29/profiles");
      const prof = (j.profiles || []).find((p) => p.id === pid);
      if (!prof) return;
      const allowed = new Set(prof.tabs || ["map"]);
      const tabIds = ["map", "table", "rack", "ipam", "zigbee", "services", "stats", "settings"];
      for (const tid of tabIds) {
        const el = document.getElementById(`tab-${tid}`);
        if (el) el.style.display = allowed.has(tid) ? "" : "none";
      }
      if (prof.readOnly) document.body.classList.add("readonly-mode");
      if (prof.defaultTab) document.getElementById(`tab-${prof.defaultTab}`)?.click();
    } catch (_) {}
  }

  function mountProfilesSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v29-profiles-card")) return;
    const card = document.createElement("div");
    card.className = "settings-card";
    card.id = "settings-v29-profiles-card";
    card.dataset.v26Cat = "security";
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>👥 ${esc(t("v29ProfilesTitle", "Shareable Dashboard Profiles"))}</h2>
        <button type="button" class="btn xs primary" id="v29-prof-add">＋ ${esc(t("v29ProfNewBtn", "New Profile"))}</button>
      </div>
      <p class="hint">${esc(t("v29ProfilesHint", "Create read-only shareable URLs (?profile=id) with only selected tabs visible (e.g. Family / Guest Status or NOC Wallboard)."))}</p>
      <div id="v29-prof-list" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    grid.appendChild(card);
    card.querySelector("#v29-prof-add")?.addEventListener("click", () => openProfileModal(null));
    loadProfilesUi();
  }

  const ALL_PROFILE_TABS = ["map", "table", "rack", "ipam", "zigbee", "services", "stats", "audit", "flows", "tools"];

  function locProfileTabName(tb) {
    const btn = document.getElementById("tab-" + tb);
    const txt = btn ? btn.textContent.trim() : "";
    return txt || tb;
  }

  function openProfileModal(existing) {
    document.getElementById("v29-prof-modal")?.remove();
    const isEdit = Boolean(existing);
    const curName = existing
      ? (existing.name === "Family / Guest Status" ? t("v29ProfDefaultFamily", "Family / Guest Status")
        : (existing.name === "NOC Operations (Read-Only)" ? t("v29ProfDefaultNoc", "NOC Operations (Read-Only)") : existing.name))
      : "";
    const selectedTabs = new Set(existing && Array.isArray(existing.tabs) && existing.tabs.length ? existing.tabs : ["map", "zigbee", "stats"]);
    const defTab = (existing && existing.defaultTab) || Array.from(selectedTabs)[0] || "map";
    const readOnly = existing ? existing.readOnly !== false : true;

    const modal = document.createElement("div");
    modal.id = "v29-prof-modal";
    modal.className = "modal-backdrop open";
    modal.innerHTML = `
      <div class="modal-card" style="max-width:460px;width:95vw">
        <div class="modal-head">
          <h3>👥 ${esc(isEdit ? t("v29ProfModalEdit", "Edit Dashboard Profile") : t("v29ProfModalNew", "New Dashboard Profile"))}</h3>
          <button type="button" class="btn xs" id="v29-pm-x">✕</button>
        </div>
        <div style="padding:14px;display:flex;flex-direction:column;gap:12px">
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span style="font-weight:600">${esc(t("v29ProfNamePrompt", "Profile name (e.g. Guest Status):"))}</span>
            <input id="v29-pm-name" type="text" value="${esc(curName)}" placeholder="${esc(t("v29ProfDefaultFamily", "Family / Guest Status"))}" style="width:100%;padding:7px 10px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px" />
          </label>
          <div>
            <div style="font-size:12px;font-weight:600;margin-bottom:6px">${esc(t("v29ProfVisibleTabs", "Visible Tabs"))}</div>
            <div id="v29-pm-tabs" style="display:grid;grid-template-columns:1fr 1fr;gap:6px 12px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface)">
              ${ALL_PROFILE_TABS.map((tb) => `
                <label class="chk" style="margin:0;font-size:12px">
                  <input type="checkbox" class="v29-pm-tab-chk" value="${esc(tb)}" ${selectedTabs.has(tb) ? "checked" : ""} />
                  <span>${esc(locProfileTabName(tb))}</span>
                </label>`).join("")}
            </div>
          </div>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span style="font-weight:600">${esc(t("v29ProfDefTab", "Default Landing Tab"))}</span>
            <select id="v29-pm-def" style="width:100%;padding:7px 10px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px"></select>
          </label>
          <label class="chk" style="margin:0;font-size:12px">
            <input type="checkbox" id="v29-pm-ro" ${readOnly ? "checked" : ""} />
            <span>${esc(t("v29ProfReadOnly", "Enforce Read-Only Mode"))}</span>
          </label>
          <div id="v29-pm-err" class="hint" style="color:var(--danger-text,#f87171);min-height:14px"></div>
          <div style="display:flex;justify-content:flex-end;gap:8px">
            <button type="button" class="btn xs" id="v29-pm-cancel">${esc(t("cancelBtn", "Cancel"))}</button>
            <button type="button" class="btn xs primary" id="v29-pm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(modal);

    const defSel = modal.querySelector("#v29-pm-def");
    const syncDefOpts = () => {
      const checked = Array.from(modal.querySelectorAll(".v29-pm-tab-chk:checked")).map((c) => c.value);
      const prevVal = defSel.value || defTab;
      defSel.innerHTML = (checked.length ? checked : ["map"]).map((tb) =>
        `<option value="${esc(tb)}" ${tb === prevVal ? "selected" : ""}>${esc(locProfileTabName(tb))}</option>`
      ).join("");
    };
    syncDefOpts();
    modal.querySelectorAll(".v29-pm-tab-chk").forEach((c) => c.addEventListener("change", syncDefOpts));

    const close = () => modal.remove();
    modal.querySelector("#v29-pm-x")?.addEventListener("click", close);
    modal.querySelector("#v29-pm-cancel")?.addEventListener("click", close);
    modal.addEventListener("click", (e) => { if (e.target === modal) close(); });

    modal.querySelector("#v29-pm-save")?.addEventListener("click", async () => {
      const errEl = modal.querySelector("#v29-pm-err");
      const name = (modal.querySelector("#v29-pm-name")?.value || "").trim().slice(0, 60);
      const tabs = Array.from(modal.querySelectorAll(".v29-pm-tab-chk:checked")).map((c) => c.value);
      if (!name) { errEl.textContent = t("v29ProfErrName", "Please enter a profile name."); return; }
      if (!tabs.length) { errEl.textContent = t("v29ProfErrTabs", "Select at least one visible tab."); return; }
      const dTab = tabs.includes(defSel.value) ? defSel.value : tabs[0];
      const ro = Boolean(modal.querySelector("#v29-pm-ro")?.checked);
      if (isEdit) {
        existing.name = name;
        existing.tabs = tabs;
        existing.defaultTab = dTab;
        existing.readOnly = ro;
      } else {
        const baseId = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 24) || `prof-${Date.now()}`;
        const id = cachedProfiles.some((x) => x.id === baseId) ? `${baseId}-${Date.now().toString().slice(-4)}` : baseId;
        cachedProfiles.push({ id, name, tabs, readOnly: ro, defaultTab: dTab });
      }
      close();
      await saveProfilesUi();
    });
    setTimeout(() => modal.querySelector("#v29-pm-name")?.focus(), 40);
  }

  async function saveProfilesUi() {
    try {
      const j = await fetchJson("/api/v29/profiles", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ profiles: cachedProfiles }) });
      if (j.ok && Array.isArray(j.profiles)) cachedProfiles = j.profiles;
      renderProfilesUi();
    } catch (err) {
      (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
    }
  }

  async function loadProfilesUi() {
    try {
      const j = await fetchJson("/api/v29/profiles");
      cachedProfiles = Array.isArray(j.profiles) ? j.profiles : [];
      renderProfilesUi();
    } catch (_) {}
  }

  function renderProfilesUi() {
    const el = document.getElementById("v29-prof-list");
    if (!el) return;
    const locTab = (tb) => {
      const btn = document.getElementById("tab-" + tb);
      const txt = btn ? btn.textContent.trim() : "";
      return txt || tb;
    };
    el.innerHTML = cachedProfiles.map((p) => {
      const url = `${location.origin}${location.pathname}?profile=${encodeURIComponent(p.id)}`;
      const dispName = p.name === "Family / Guest Status"
        ? t("v29ProfDefaultFamily", "Family / Guest Status")
        : (p.name === "NOC Operations (Read-Only)"
          ? t("v29ProfDefaultNoc", "NOC Operations (Read-Only)")
          : p.name);
      const dispTabs = (p.tabs || []).map(locTab).join(", ");
      return `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:6px 0;border-bottom:1px solid rgba(148,163,184,0.14);font-size:12px">
          <div><b>${esc(dispName)}</b> <span class="hint">(${esc(dispTabs)})</span></div>
          <div style="display:flex;gap:5px">
            <a class="btn xs" href="${esc(url)}" target="_blank">↗ ${esc(t("v24OpenLinkBtn", "Open"))}</a>
            <button type="button" class="btn xs" data-prof-copy="${esc(url)}">📋 ${esc(t("v28CopyBtn", "Copy"))}</button>
            <button type="button" class="btn xs" data-prof-ren="${esc(p.id)}" data-prof-name="${esc(dispName)}" title="${esc(t("v50WsRename", "Rename"))}">✏️</button>
            <button type="button" class="btn xs danger" data-prof-del="${esc(p.id)}">🗑</button>
          </div>
        </div>
      `;
    }).join("") || `<div class="hint">—</div>`;

    el.querySelectorAll("[data-prof-copy]").forEach((btn) => {
      btn.addEventListener("click", () => {
        navigator.clipboard?.writeText(btn.dataset.profCopy || "").then(() => {
          btn.textContent = "✓";
          setTimeout(() => { btn.textContent = `📋 ${t("v28CopyBtn", "Copy")}`; }, 1200);
        }).catch(() => {});
      });
    });
    el.querySelectorAll("[data-prof-ren]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = cachedProfiles.find((x) => x.id === btn.dataset.profRen);
        if (target) openProfileModal(target);
      });
    });
    el.querySelectorAll("[data-prof-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        cachedProfiles = cachedProfiles.filter((x) => x.id !== btn.dataset.profDel);
        await saveProfilesUi();
      });
    });
  }

  function refreshLanguage() {
    document.getElementById("v29-zfs-card")?.remove();
    document.getElementById("v29-portdiff-card")?.remove();
    document.getElementById("settings-v29-profiles-card")?.remove();
    mountZfsCard();
    loadZfsPools();
    mountPortDiffCard();
    loadPortDiff();
    mountProfilesSettingsCard();
  }

  window.LanMapV29 = {
    refreshLanguage,
    renderInspectorK8sHtml,
    renderAnnotationsOnMap,
    openPrintableBinder,
  };

  function boot() {
    applyUrlProfileIfPresent();
    mountZfsCard();
    mountPortDiffCard();
    mountProfilesSettingsCard();
    mountEditAndExportButtons();
    refreshK8sPodsCache();
    loadZfsPools();
    loadPortDiff();
    loadAnnotations();
    setTimeout(mountSpeedtestOverlay, 800);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  } else {
    setTimeout(boot, 260);
  }
})();;

/* === lannoc-v33.js === */
/* LAN NOC v3.3.0 — AWS & Cloudflare Hybrid Cloud, Public IP/ASN Monitor,
 * Smart Plug Power-Cycle Automation, and Guest Wi-Fi / Device Asset QR Codes
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const AWS_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px;color:var(--accent,currentColor)"><rect x="2" y="2" width="20" height="20" rx="5" fill="none" stroke="currentColor" stroke-width="1.6" opacity=".85"/><text x="12" y="13.2" text-anchor="middle" fill="currentColor" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="6.4">AWS</text><path d="M6 16.8c3.5 1.8 8.5 1.8 12 0" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>`;
  const CF_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px;color:var(--accent,currentColor)"><path d="M18.6 15.8H6.4a3.2 3.2 0 0 1-.4-6.37A4.8 4.8 0 0 1 15.2 8a3.6 3.6 0 0 1 3.4 7.8z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>`;

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  let _cloudCfg = null;
  let _cloudData = null;
  let _pubIpData = null;

  // ── 1. AWS & Cloudflare Settings Card (Cloud & Hybrid Bubble) ─────────────
  function mountCloudSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v33-cloud-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v33-cloud-card";
      card.dataset.v26Cat = "cloud";
      grid.appendChild(card);
    }
    const aws = (_cloudCfg && _cloudCfg.aws) || {};
    const cf = (_cloudCfg && _cloudCfg.cloudflare) || {};
    const cloudActive = Boolean(aws.enabled || cf.enabled);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${AWS_SVG} ${CF_SVG} ${esc(t("v33CloudTitle", "AWS & Cloudflare Tunnels / DNS"))}</h2>
          <span class="badge ${cloudActive ? "ok" : ""}" id="v33-cloud-badge">${esc(cloudActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v33-cloud-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v33CloudHint", "Monitor Amazon AWS (VPC CIDR overlaps, Site-to-Site VPNs, EC2 via SigV4) and Cloudflare Zero Trust Tunnels & DNS Zones."))}</p>
      <div style="font-size:14px;font-weight:700;color:var(--text);margin:10px 0 6px;display:flex;align-items:center;gap:7px">${AWS_SVG} ${esc(t("v37AwsSubHead", "Amazon AWS (Read-Only)"))}</div>
      <label class="chk" style="margin:2px 0 6px"><input type="checkbox" id="v33-aws-en" ${aws.enabled ? "checked" : ""} /><span>${esc(t("v33AwsEnable", "Enable AWS Integration"))}</span></label>
      <div class="v24-row">
        <input id="v33-aws-region" type="text" placeholder="eu-north-1" value="${esc(aws.enabled || aws.accessKey ? (aws.region || "") : "")}" style="width:115px" />
        <input id="v33-aws-ak" type="text" placeholder="${esc(t("v33AwsAkPh", "Access Key ID"))}" value="${esc(aws.accessKey || "")}" style="flex:1;min-width:130px" />
        <input id="v33-aws-sk" type="password" placeholder="${esc(aws.hasSecret ? t("v31AzureSecretSavedPh", "Secret (saved — leave blank)") : t("v33AwsSkPh", "Secret Access Key"))}" style="flex:1;min-width:130px" />
      </div>
      <div style="font-size:14px;font-weight:700;color:var(--text);margin:14px 0 6px;padding-top:12px;border-top:1px solid var(--border);display:flex;align-items:center;gap:7px">${CF_SVG} ${esc(t("v37CfSubHead", "Cloudflare Tunnels & DNS"))}</div>
      <label class="chk" style="margin:2px 0 6px"><input type="checkbox" id="v33-cf-en" ${cf.enabled ? "checked" : ""} /><span>${esc(t("v33CfEnable", "Enable Cloudflare Integration"))}</span></label>
      <div class="v24-row">
        <input id="v33-cf-acct" type="text" placeholder="${esc(t("v33CfAcctPh", "Account ID (for Tunnels)"))}" value="${esc(cf.accountId || "")}" style="flex:1;min-width:140px" />
        <input id="v33-cf-tok" type="password" placeholder="${esc(cf.hasToken ? t("v31AzureSecretSavedPh", "API Token (saved — leave blank)") : t("v33CfTokPh", "API Bearer Token"))}" style="flex:1;min-width:150px" />
      </div>
      <div class="hint" id="v33-cloud-msg" style="margin-top:6px"></div>
    `;

    card.querySelector("#v33-cloud-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v33-cloud-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v33/cloud/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            aws: {
              enabled: Boolean(card.querySelector("#v33-aws-en")?.checked),
              region: card.querySelector("#v33-aws-region")?.value?.trim() || "eu-north-1",
              accessKey: card.querySelector("#v33-aws-ak")?.value?.trim() || "",
              secretKey: card.querySelector("#v33-aws-sk")?.value?.trim() || "",
            },
            cloudflare: {
              enabled: Boolean(card.querySelector("#v33-cf-en")?.checked),
              accountId: card.querySelector("#v33-cf-acct")?.value?.trim() || "",
              apiToken: card.querySelector("#v33-cf-tok")?.value?.trim() || "",
            },
          }),
        });
        _cloudCfg = res.config || _cloudCfg;
        if (card.querySelector("#v33-aws-sk")) card.querySelector("#v33-aws-sk").value = "";
        if (card.querySelector("#v33-cf-tok")) card.querySelector("#v33-cf-tok").value = "";
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
        refreshCloudStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 2. AWS & Cloudflare Stats Card ────────────────────────────────────────
  function renderCloudStatsCard(data) {
    const grid = document.getElementById("stats-grid") || document.querySelector("#stats-view .stats-grid") || document.getElementById("stats-view");
    if (!grid) return;
    let card = document.getElementById("stats-v33-cloud-card");
    const aws = data?.aws || {};
    const cf = data?.cloudflare || {};
    const showAws = aws.enabled && aws.configured;
    const showCf = cf.enabled && cf.configured;
    if (!showAws && !showCf) {
      if (card) card.style.display = "none";
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "stats-v33-cloud-card";
      card.dataset.statsId = "v33-cloud";
      grid.appendChild(card);
    }
    card.style.display = "";

    let html = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h2 style="margin:0;display:flex;align-items:center;gap:6px">${showAws ? AWS_SVG : ""} ${showCf ? CF_SVG : ""} ${esc(t("v33CloudTitle", "AWS & Cloudflare Tunnels / DNS"))}</h2>
        <button type="button" class="btn xs" id="v33-cloud-refresh">🔄</button>
      </div>
    `;

    if (showAws) {
      const s = aws.summary || {};
      html += `<div style="font-size:11.5px;font-weight:700;margin:4px 0">${AWS_SVG} AWS (${esc(aws.region || "")}) — VPCs: ${s.vpcs || 0} · VPNs: ${s.vpnsUp || 0}/${s.vpns || 0} · EC2: ${s.ec2Running || 0}/${s.ec2s || 0}</div>`;
      if (aws.error) html += `<div class="hint" style="color:#f87171">❌ ${esc(trMsg(aws.error))}</div>`;
      for (const v of (aws.vpcs || []).slice(0, 6)) {
        const ov = (v.overlaps || []).length ? `<span style="color:#f87171;font-weight:700;margin-left:6px">⚠ ${esc(v.overlaps.join(", "))}</span>` : "";
        html += `<div style="font-size:11.5px;padding:3px 6px;border-radius:6px;background:rgba(148,163,184,.08);margin-bottom:3px"><a href="${esc(v.consoleUrl)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none;font-weight:600">${esc(v.id)} ↗</a> <span class="hint">${esc(v.cidr)} · ${esc(v.state)}</span>${ov}</div>`;
      }
      for (const e of (aws.ec2s || []).slice(0, 8)) {
        html += `<div style="font-size:11.5px;padding:3px 6px;border-radius:6px;background:rgba(148,163,184,.08);margin-bottom:3px;display:flex;justify-content:space-between"><a href="${esc(e.consoleUrl)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none;font-weight:600">${esc(e.id)} ↗ <span class="hint">${esc(e.type)} ${esc(e.privateIp || "")}</span></a><span style="color:${e.running ? "#34d399" : "#94a3b8"};font-weight:700">● ${esc(e.state)}</span></div>`;
      }
    }

    if (showCf) {
      const s = cf.summary || {};
      html += `<div style="font-size:11.5px;font-weight:700;margin:8px 0 4px">${CF_SVG} Cloudflare — Tunnels: ${s.tunnelsHealthy || 0}/${s.tunnels || 0} · Zones: ${s.zones || 0}</div>`;
      if (cf.error) html += `<div class="hint" style="color:#f87171">❌ ${esc(trMsg(cf.error))}</div>`;
      for (const tun of (cf.tunnels || []).slice(0, 8)) {
        html += `<div style="font-size:11.5px;padding:3px 6px;border-radius:6px;background:rgba(148,163,184,.08);margin-bottom:3px;display:flex;justify-content:space-between"><a href="${esc(tun.dashUrl)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none;font-weight:600">${esc(tun.name)} ↗ <span class="hint">(${tun.connectors} conn)</span></a><span style="color:${tun.healthy ? "#34d399" : "#f87171"};font-weight:700">● ${esc(tun.status)}</span></div>`;
      }
      for (const z of (cf.zones || []).slice(0, 8)) {
        html += `<div style="font-size:11.5px;padding:3px 6px;border-radius:6px;background:rgba(148,163,184,.08);margin-bottom:3px;display:flex;justify-content:space-between"><a href="${esc(z.dashUrl)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none;font-weight:600">${esc(z.name)} ↗</a><span class="hint">${esc(z.status)}</span></div>`;
      }
    }

    card.innerHTML = html;
    card.querySelector("#v33-cloud-refresh")?.addEventListener("click", () => refreshCloudStats());
  }

  // ── 3. Public IPv4 / IPv6, ASN & ISP Rotation Monitor (Stats Card) ────────
  function renderPublicIpCard(data) {
    const grid = document.getElementById("stats-grid") || document.querySelector("#stats-view .stats-grid") || document.getElementById("stats-view");
    if (!grid || !data || !data.ok) return;
    let card = document.getElementById("stats-v33-pubip-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "stats-v33-pubip-card";
      card.dataset.statsId = "v33-pubip";
      grid.appendChild(card);
    }
    const hist = (data.history || []).slice(0, 5);
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h2 style="margin:0">🌍 ${esc(t("v33PubIpTitle", "Public IP, ASN & ISP History"))}</h2>
        <button type="button" class="btn xs" id="v33-pubip-refresh">🔄</button>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px">
        ${data.ipv4 ? `<span class="badge ok">IPv4: <b>${esc(data.ipv4)}</b></span>` : ""}
        ${data.ipv6 ? `<span class="badge">IPv6: <b>${esc(data.ipv6)}</b></span>` : ""}
        ${data.org ? `<span class="badge">${esc(data.org)}</span>` : ""}
        ${data.location ? `<span class="badge" style="display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svg?.("pin", 12) || ""} ${esc(data.location)}</span>` : ""}
      </div>
      ${data.rdns ? `<div class="hint" style="margin-bottom:4px">rDNS: <code>${esc(data.rdns)}</code></div>` : ""}
      ${hist.length > 1 ? `<div class="hint" style="font-weight:700;margin-top:4px">${esc(t("v33PubIpHist", "Recent IP Changes"))}:</div>` + hist.map((h) => `<div class="hint" style="font-size:11px">${esc(h.ts)} · <b>${esc(h.ipv4 || "")}</b> ${esc(h.org || "")}</div>`).join("") : ""}
    `;
    card.querySelector("#v33-pubip-refresh")?.addEventListener("click", () => refreshPublicIp());
  }

  // ── 4. Smart Plug Power-Cycle Automation Card (Automation Bubble) ─────────
  function mountPowerCycleCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v33-power-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v33-power-card";
      card.dataset.v26Cat = "automation";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🔌 ${esc(t("v33PowerTitle", "Smart Plug Power-Cycle Automation"))}</h2>
      </div>
      <p class="hint">${esc(t("v33PowerHint", "Safely hard power-cycle a hung modem, ONT, or server via a Shelly Gen1/Gen2 smart plug IP or a Home Assistant switch entity."))}</p>
      <div class="v24-row">
        <select id="v33-pwr-kind" style="width:155px">
          <option value="shelly">Shelly Smart Plug (IP)</option>
          <option value="ha">Home Assistant (switch.*)</option>
        </select>
        <input id="v33-pwr-target" type="text" placeholder="192.168.0.85 / switch.modem_plug" style="flex:1;min-width:160px" />
        <input id="v33-pwr-delay" type="number" min="2" max="30" value="5" style="width:62px" title="Seconds OFF" />
        <button type="button" class="btn xs primary" id="v33-pwr-go">⚡ ${esc(t("v33PowerBtn", "Power-Cycle"))}</button>
      </div>
      <div class="hint" id="v33-pwr-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v33-pwr-go")?.addEventListener("click", async () => {
      const target = card.querySelector("#v33-pwr-target")?.value?.trim() || "";
      const kind = card.querySelector("#v33-pwr-kind")?.value || "shelly";
      const delaySec = Number(card.querySelector("#v33-pwr-delay")?.value || 5);
      if (!target) return;
      if (!confirm(`${t("v33PowerConfirm", "Power-cycle")} ${target} (${delaySec}s OFF)?`)) return;
      const msg = card.querySelector("#v33-pwr-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v33/power-cycle", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ kind, target, delaySec }),
        });
        if (msg) msg.textContent = `✅ ${t("v33PowerOk", "Power-cycle triggered")} (${res.kind}, ${res.delaySec}s)`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 5. Device Asset QR Stickers (hosted in 🧰 Tools → QR & Cable Print Studio) ──
  function printAllAssetStickers() {
    const qrImgUrl = (txt) => `https://api.qrserver.com/v1/create-qr-code/?size=180x180&data=${encodeURIComponent(txt)}`;
    const topo = window.LanMapApp?.getData?.() || window.topologyData || {};
    const nodes = (topo.nodes || []).slice(0, 48);
    const origin = window.location.origin;
    const w = window.open("", "_blank", "width=860,height=720");
    if (!w) return;
    const cards = nodes.map((n) => {
      const url = `${origin}/#focus=${encodeURIComponent(n.id || "")}`;
      const ip = n.ip || (n.ips && n.ips[0]) || "";
      return `<div class="lbl"><img src="${qrImgUrl(url)}" width="84" height="84" /><div><b>${esc(n.label || n.name || n.id)}</b><div>${esc(ip)}</div><small>${esc(n.room || n.category || "")}</small></div></div>`;
    }).join("");
    w.document.write(`<!doctype html><html><head><title>LAN NOC Asset QR Labels</title><style>body{font-family:system-ui,sans-serif;padding:16px;background:#fff;color:#0f172a}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.lbl{border:1px dashed #64748b;border-radius:8px;padding:8px;display:flex;gap:8px;align-items:center;font-size:11px;break-inside:avoid}</style></head><body><div style="margin-bottom:12px"><button onclick="window.print()">🖨 Print Asset Labels (${nodes.length})</button></div><div class="grid">${cards}</div></body></html>`);
    w.document.close();
  }

  function mountQrCard() {
    document.getElementById("settings-v33-qr-card")?.remove();
  }

  async function loadCloudConfig() {
    try {
      const j = await fetchJson("/api/v33/cloud/config");
      _cloudCfg = j.config || {};
      mountCloudSettingsCard();
    } catch (_) {}
  }

  async function refreshCloudStats() {
    try {
      const d = await fetchJson("/api/v33/cloud");
      _cloudData = d;
      renderCloudStatsCard(d);
    } catch (_) {}
  }

  async function refreshPublicIp() {
    try {
      const d = await fetchJson("/api/v33/public-ip");
      _pubIpData = d;
      renderPublicIpCard(d);
    } catch (_) {}
  }

  function refreshLanguage() {
    mountCloudSettingsCard();
    mountPowerCycleCard();
    mountQrCard();
    if (_cloudData) renderCloudStatsCard(_cloudData);
    if (_pubIpData) renderPublicIpCard(_pubIpData);
  }

  window.LanMapV33 = { refreshLanguage, refreshCloudStats, refreshPublicIp, printAllAssetStickers };

  function boot() {
    loadCloudConfig();
    mountPowerCycleCard();
    mountQrCard();
    refreshCloudStats();
    refreshPublicIp();
    document.getElementById("tab-stats")?.addEventListener("click", () => { refreshCloudStats(); refreshPublicIp(); });
    document.getElementById("tab-settings")?.addEventListener("click", () => { loadCloudConfig(); mountPowerCycleCard(); mountQrCard(); });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();;

/* === lannoc-v35.js === */
/* LAN NOC v3.5.0 — OIDC/SSO, Multi-User Presence & SSE Sync,
 * Tailscale/Headscale/NetBird VPN Mesh, and Speedtest/Fiber/Audit Digest
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const VPN_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px"><rect x="2" y="2" width="20" height="20" rx="5" fill="#1E293B" stroke="#60A5FA" stroke-width="1.4"/><circle cx="7.5" cy="8.5" r="1.6" fill="#94A3B8"/><circle cx="12" cy="8.5" r="1.6" fill="#fff"/><circle cx="16.5" cy="8.5" r="1.6" fill="#94A3B8"/><circle cx="7.5" cy="13" r="1.6" fill="#fff"/><circle cx="12" cy="13" r="1.6" fill="#60A5FA"/><circle cx="16.5" cy="13" r="1.6" fill="#fff"/><circle cx="12" cy="17.5" r="1.6" fill="#fff"/></svg>`;

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  // Handle OIDC callback token (?bm_token=...)
  try {
    const u = new URL(window.location.href);
    const bmTok = u.searchParams.get("bm_token");
    if (bmTok && bmTok.startsWith("lmb_")) {
      localStorage.setItem("lanmap_admin_token_v1", bmTok);
      u.searchParams.delete("bm_token");
      window.history.replaceState({}, "", u.pathname + u.search + u.hash);
    }
  } catch (_) {}

  let _oidcCfg = null;
  let _vpnCfg = null;
  let _vpnData = null;
  let _gitCfg = null;

  // ── 1. OIDC / SSO Settings Card (Business Mode Bubble) ───────────────────
  function mountOidcSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v35-oidc-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v35-oidc-card";
      card.dataset.v26Cat = "security";
      grid.appendChild(card);
    }
    const c = _oidcCfg || {};
    const preset = c.providerPreset || "custom";
    const PRESETS = {
      google:    { iss: "https://accounts.google.com", scopes: "openid profile email" },
      entra:     { iss: "https://login.microsoftonline.com/<TENANT_ID>/v2.0", scopes: "openid profile email" },
      authentik: { iss: "https://auth.example.com/application/o/lannoc/", scopes: "openid profile email groups" },
      authelia:  { iss: "https://auth.example.com", scopes: "openid profile email groups" },
      keycloak:  { iss: "https://keycloak.example.com/realms/master", scopes: "openid profile email groups" },
    };
    const oidcActive = Boolean(c.enabled);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🔑 ${esc(t("v35OidcTitle", "OIDC / SSO Login (Google, Entra ID, Authentik, Authelia, Keycloak)"))}</h2>
          <span class="badge ${oidcActive ? "ok" : ""}" id="v35-oidc-badge">${esc(oidcActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v35-oidc-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v35OidcHint", "Allow users to sign in via Google, Microsoft Entra ID, or any OpenID Connect (PKCE) IdP with domain filtering and automatic RBAC group/email mapping."))}</p>
      <div class="v24-row" style="justify-content:space-between;margin:4px 0 8px">
        <label class="chk"><input type="checkbox" id="v35-oidc-en" ${c.enabled ? "checked" : ""} /><span>${esc(t("v35OidcEnable", "Enable OIDC / SSO Sign-In"))}</span></label>
        <select id="v35-oidc-preset" style="width:210px">
          <option value="google" ${preset === "google" ? "selected" : ""}>Google / Google Workspace</option>
          <option value="entra" ${preset === "entra" ? "selected" : ""}>Microsoft Entra ID (Azure AD)</option>
          <option value="authentik" ${preset === "authentik" ? "selected" : ""}>Authentik</option>
          <option value="authelia" ${preset === "authelia" ? "selected" : ""}>Authelia</option>
          <option value="keycloak" ${preset === "keycloak" ? "selected" : ""}>Keycloak</option>
          <option value="custom" ${preset === "custom" ? "selected" : ""}>${esc(t("v37OidcPresetCustom", "Custom OIDC"))}</option>
        </select>
      </div>
      <div class="v24-row">
        <input id="v35-oidc-iss" type="text" placeholder="https://accounts.google.com" value="${esc(c.issuerUrl || "")}" style="flex:1.4;min-width:210px" />
        <input id="v35-oidc-cid" type="text" placeholder="${esc(t("v31AzureClientPh", "Client ID"))}" value="${esc(c.clientId || "")}" style="flex:1;min-width:130px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v35-oidc-sec" type="password" placeholder="${esc(c.hasSecret ? t("v31AzureSecretSavedPh", "Client Secret (saved)") : t("v31AzureSecretPh", "Client Secret (optional for PKCE)"))}" style="flex:1;min-width:140px" />
        <input id="v35-oidc-scopes" type="text" placeholder="${esc(t("v37OidcScopesPh", "Scopes (default: openid profile email groups)"))}" value="${esc(c.scopes || "")}" style="flex:1;min-width:150px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v35-oidc-dom" type="text" placeholder="${esc(t("v37OidcDomainPh", "Allowed domain (e.g. company.com)"))}" value="${esc(c.allowedDomain || "")}" style="flex:1;min-width:160px" />
        <input id="v35-oidc-aem" type="text" placeholder="${esc(t("v37OidcAdminEmailsPh", "Admin emails (comma-separated)"))}" value="${esc(c.adminEmails || "")}" style="flex:1.3;min-width:180px" />
      </div>
      <p class="hint" style="margin:8px 0 4px">${esc(t("v37OidcGroupsHint", "IdP Group Mapping (optional): Enter the group names from your identity provider (Authentik, Keycloak, Entra ID, etc.) that grant Administrators, Network Engineers, or Operators access in LAN NOC. Leave blank to use defaults or Admin emails above."))}</p>
      <div class="v24-row">
        <input id="v35-oidc-ga" type="text" placeholder="${esc(t("v37OidcAdminGrpPh", "Admin group (default: Administrators)"))}" value="${esc(c.adminGroup || "")}" style="flex:1;min-width:130px" />
        <input id="v35-oidc-ge" type="text" placeholder="${esc(t("v37OidcEngGrpPh", "Engineer group (default: Network Engineers)"))}" value="${esc(c.engineerGroup || "")}" style="flex:1;min-width:130px" />
        <input id="v35-oidc-go" type="text" placeholder="${esc(t("v37OidcOpGrpPh", "Operator group (default: Operators)"))}" value="${esc(c.operatorGroup || "")}" style="flex:1;min-width:130px" />
      </div>
      <div class="hint" id="v35-oidc-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v35-oidc-preset")?.addEventListener("change", (ev) => {
      const p = PRESETS[ev.target.value];
      if (!p) return;
      const issEl = card.querySelector("#v35-oidc-iss");
      const scEl = card.querySelector("#v35-oidc-scopes");
      if (issEl) issEl.value = p.iss;
      if (scEl) scEl.value = p.scopes;
    });
    card.querySelector("#v35-oidc-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v35-oidc-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v35/oidc/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v35-oidc-en")?.checked),
            providerPreset: card.querySelector("#v35-oidc-preset")?.value || "custom",
            issuerUrl: card.querySelector("#v35-oidc-iss")?.value?.trim() || "",
            clientId: card.querySelector("#v35-oidc-cid")?.value?.trim() || "",
            clientSecret: card.querySelector("#v35-oidc-sec")?.value?.trim() || "",
            scopes: card.querySelector("#v35-oidc-scopes")?.value?.trim() || "",
            allowedDomain: card.querySelector("#v35-oidc-dom")?.value?.trim() || "",
            adminEmails: card.querySelector("#v35-oidc-aem")?.value?.trim() || "",
            adminGroup: card.querySelector("#v35-oidc-ga")?.value?.trim() || "",
            engineerGroup: card.querySelector("#v35-oidc-ge")?.value?.trim() || "",
            operatorGroup: card.querySelector("#v35-oidc-go")?.value?.trim() || "",
          }),
        });
        _oidcCfg = res.config || _oidcCfg;
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 2. Tailscale / Headscale / NetBird Live VPN Mesh ─────────────────────
  function mountVpnSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v35-vpn-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v35-vpn-card";
      card.dataset.v26Cat = "network";
      grid.appendChild(card);
    }
    const v = _vpnCfg || {};
    const vpnActive = Boolean(v.enabled);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${VPN_SVG} ${esc(t("v35VpnTitle", "Tailscale / Headscale / NetBird VPN Mesh"))}</h2>
          <span class="badge ${vpnActive ? "ok" : ""}" id="v35-vpn-badge">${esc(vpnActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v35-vpn-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v35VpnHint", "Monitor live VPN mesh peers, exit nodes, and key-expiry dates on the Stats dashboard and add remote peers to your Topology Map."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v35-vpn-en" ${v.enabled ? "checked" : ""} /><span>${esc(t("v35VpnEnable", "Enable Live VPN Mesh Integration"))}</span></label>
      <div class="v24-row">
        <select id="v35-vpn-prov" style="width:130px">
          <option value="tailscale" ${v.provider === "tailscale" ? "selected" : ""}>Tailscale</option>
          <option value="headscale" ${v.provider === "headscale" ? "selected" : ""}>Headscale</option>
          <option value="netbird" ${v.provider === "netbird" ? "selected" : ""}>NetBird</option>
        </select>
        <input id="v35-vpn-url" type="text" placeholder="Headscale / NetBird URL (if self-hosted)" value="${esc(v.baseUrl || "")}" style="flex:1;min-width:170px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v35-vpn-tn" type="text" placeholder="Tailnet (- for default)" value="${esc(v.tailnet || "-")}" style="width:130px" />
        <input id="v35-vpn-tok" type="password" placeholder="${esc(v.hasToken ? t("v31AzureSecretSavedPh", "API Token (saved)") : t("v33CfTokPh", "API Bearer Token"))}" style="flex:1;min-width:170px" />
      </div>
      <div class="hint" id="v35-vpn-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v35-vpn-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v35-vpn-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v35/vpn-mesh/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v35-vpn-en")?.checked),
            provider: card.querySelector("#v35-vpn-prov")?.value || "tailscale",
            baseUrl: card.querySelector("#v35-vpn-url")?.value?.trim() || "",
            tailnet: card.querySelector("#v35-vpn-tn")?.value?.trim() || "-",
            apiToken: card.querySelector("#v35-vpn-tok")?.value?.trim() || "",
          }),
        });
        _vpnCfg = res.config || _vpnCfg;
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
        refreshVpnStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  function renderVpnStatsCard(data) {
    const grid = document.getElementById("stats-grid") || document.querySelector("#stats-view .stats-grid") || document.getElementById("stats-view");
    if (!grid) return;
    let card = document.getElementById("stats-v35-vpn-card");
    if (!data || !data.enabled || !data.configured) {
      if (card) card.style.display = "none";
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "stats-v35-vpn-card";
      card.dataset.statsId = "v35-vpn";
      grid.appendChild(card);
    }
    card.style.display = "";
    const peers = data.peers || [];
    let html = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h2 style="margin:0;display:flex;align-items:center;gap:6px">${VPN_SVG} ${esc(t("v35VpnCardTitle", "VPN Mesh Peers"))} <span class="badge">${esc(data.provider || "")}</span> <span class="badge ok">${data.onlineCount || 0}/${data.total || 0}</span></h2>
        <button type="button" class="btn xs" id="v35-vpn-refresh">🔄</button>
      </div>
    `;
    if (data.error) {
      html += `<div class="hint" style="color:#f87171">❌ ${esc(trMsg(data.error))}</div>`;
    } else {
      html += `<div style="display:flex;flex-direction:column;gap:4px;max-height:220px;overflow:auto">`;
      for (const p of peers.slice(0, 20)) {
        html += `<div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08);font-size:11.5px">
          <span><b>${esc(p.name)}</b> <span class="hint">${esc(p.ip)} ${p.os ? "· " + esc(p.os) : ""}${p.exitNode ? " · 🚪 Exit" : ""}</span></span>
          <span style="color:${p.online ? "#34d399" : "#94a3b8"};font-weight:700">● ${p.online ? "Online" : "Offline"}</span>
        </div>`;
      }
      html += `</div>`;
    }
    card.innerHTML = html;
    card.querySelector("#v35-vpn-refresh")?.addEventListener("click", refreshVpnStats);
  }

  // ── 3. Digest Preview Card (Backups & Reports Bubble) ────────────────────
  function mountDigestCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v35-digest-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v35-digest-card";
      card.dataset.v26Cat = "backups";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📈 ${esc(t("v35DigestTitle", "Speedtest, Fiber & Audit Digest Preview"))}</h2>
        <button type="button" class="btn xs primary" id="v35-dig-btn">🔍 ${esc(t("v35DigestBtn", "Preview Digest"))}</button>
      </div>
      <p class="hint">${esc(t("v35DigestHint", "Preview latest ISP speedtest stats, Fiber ONT optical Rx/Tx levels, and recent Business Mode Audit Log entries included in reports."))}</p>
      <div id="v35-dig-out" class="hint" style="font-size:11.5px"></div>
    `;
    card.querySelector("#v35-dig-btn")?.addEventListener("click", async () => {
      const out = card.querySelector("#v35-dig-out");
      if (out) out.textContent = t("v24Loading", "Loading…");
      try {
        const d = await fetchJson("/api/v35/digest-preview");
        const parts = [];
        if (d.latestSpeedtest) parts.push(`⚡ Speedtest: ↓${d.latestSpeedtest.downMbps || "?"} / ↑${d.latestSpeedtest.upMbps || "?"} Mbps`);
        if (d.fiberOnt && d.fiberOnt.ok) parts.push(`🌐 Fiber: ${d.fiberOnt.ponState || "OK"} (Rx ${d.fiberOnt.rxDbm ?? "—"} dBm)`);
        if (Array.isArray(d.recentAudit)) parts.push(`🛡️ Audit entries: ${d.recentAudit.length}`);
        if (out) out.innerHTML = parts.map((x) => `<div>${esc(x)}</div>`).join("") || "No speedtest, fiber, or audit data yet.";
      } catch (e) {
        if (out) out.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 4. Real-Time Multi-User Presence & Live SSE Auto-Sync ────────────────
  const _clientId = "c_" + Math.random().toString(36).slice(2, 10);
  let _lastSeenPgVer = null;

  function renderPresencePill(count, users) {
    const bar = document.querySelector(".topbar-right") || document.getElementById("btn-auth-lock")?.parentElement;
    if (!bar) return;
    let pill = document.getElementById("v35-presence-pill");
    if (!pill) {
      pill = document.createElement("span");
      pill.id = "v35-presence-pill";
      pill.className = "badge";
      pill.style.cursor = "default";
      bar.prepend(pill);
    }
    pill.textContent = `👥 ${count} ${t("v35OnlineLbl", "online")}`;
    pill.title = (users || []).map((u) => `${u.displayName || u.username} (${u.tab})`).join("\n");
  }

  async function heartbeatPresence() {
    try {
      const tab = document.querySelector(".tab-btn.active")?.id?.replace("tab-", "") || "map";
      const j = await fetchJson(`/api/v35/presence?clientId=${encodeURIComponent(_clientId)}&tab=${encodeURIComponent(tab)}`, {
        headers: adminHeaders(),
      });
      renderPresencePill(j.count || 1, j.users || []);
    } catch (_) {}
  }

  function startSseSync() {
    if (typeof EventSource === "undefined") return;
    try {
      const es = new EventSource("/api/v35/events");
      es.addEventListener("topology_updated", (ev) => {
        try {
          const d = JSON.parse(ev.data || "{}");
          if (d.pgVersion && _lastSeenPgVer !== null && d.pgVersion > _lastSeenPgVer) {
            _lastSeenPgVer = d.pgVersion;
            if (!window.LanMapApp?.isDirty?.()) {
              window.location.reload();
            }
          } else if (d.pgVersion) {
            _lastSeenPgVer = d.pgVersion;
          }
        } catch (_) {}
      });
      es.onerror = () => {
        try { es.close(); } catch (_) {}
        setTimeout(startSseSync, 6000);
      };
    } catch (_) {}
  }

  // ── 5. Git-Backed Topology & Switch Config History (Backups Bubble) ──────
  function mountGitBackupCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v36-git-backup-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v36-git-backup-card";
      card.dataset.v26Cat = "backups";
      grid.appendChild(card);
    }
    const g = _gitCfg || {};
    const prov = g.provider || "github";
    const hist = Array.isArray(g.pushHistory) ? g.pushHistory.slice(0, 5) : [];
    const histHtml = hist.length
      ? `<div style="margin-top:8px;display:flex;flex-direction:column;gap:4px;font-size:11.5px">${hist
          .map((h) => {
            const sha = esc(h.sha || "ok");
            const shaEl = h.url
              ? `<a href="${esc(h.url)}" target="_blank" rel="noopener" style="color:var(--accent);text-decoration:none;font-family:ui-monospace,Consolas,monospace">${sha}</a>`
              : `<span style="font-family:ui-monospace,Consolas,monospace;color:var(--accent)">${sha}</span>`;
            return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 8px;border:1px solid var(--border);border-radius:6px">
              <span>${shaEl} · ${esc((h.files || []).join(", "))} <span style="color:var(--muted)">(${esc(h.pushedAt || "")})</span></span>
              <span style="display:flex;gap:4px">
                <button type="button" class="btn xs v37-git-diff" data-sha="${esc(h.sha || "")}">🔍 ${esc(t("v37GitDiffBtn", "Diff"))}</button>
                <button type="button" class="btn xs v37-git-restore" data-sha="${esc(h.sha || "")}">↩ ${esc(t("v37GitRestoreBtn", "Restore"))}</button>
              </span>
            </div>`;
          })
          .join("")}</div>`
      : "";
    const gitActive = Boolean(g.enabled);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🌿 ${esc(t("v36GitTitle", "Git-Backed Topology & Config History"))}</h2>
          <span class="badge ${gitActive ? "ok" : ""}" id="v36-git-badge">${esc(gitActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v36-git-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs" id="v36-git-push">⬆️ ${esc(t("v36GitPushBtn", "Push Now"))}</button>
          <button type="button" class="btn xs primary" id="v36-git-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v36GitHint", "Auto-commit topology.json and switch config snapshots to a private GitHub, Gitea/Forgejo, or GitLab repository for full line-by-line history and diffs (zero external git binary required)."))}</p>
      <div class="v24-row" style="gap:14px;margin:4px 0 8px">
        <label class="chk"><input type="checkbox" id="v36-git-en" ${g.enabled ? "checked" : ""} /><span>${esc(t("v36GitEnable", "Enable Git Backup"))}</span></label>
        <label class="chk"><input type="checkbox" id="v36-git-auto" ${g.autoPushOnSave ? "checked" : ""} /><span>${esc(t("v36GitAutoPush", "Auto-push on Topology Save"))}</span></label>
        <label class="chk"><input type="checkbox" id="v36-git-sw" ${g.includeSwitchConfigs !== false ? "checked" : ""} /><span>${esc(t("v36GitIncludeSw", "Include Switch Config Snapshots"))}</span></label>
      </div>
      <div class="v24-row">
        <select id="v36-git-prov" style="width:155px">
          <option value="github" ${prov === "github" ? "selected" : ""}>GitHub</option>
          <option value="gitea" ${prov === "gitea" ? "selected" : ""}>Gitea / Forgejo</option>
          <option value="gitlab" ${prov === "gitlab" ? "selected" : ""}>GitLab</option>
        </select>
        <input id="v36-git-repo" type="text" placeholder="${esc(t("v36GitRepoPh", "owner/repo"))}" value="${esc(g.repo || "")}" style="flex:1.2;min-width:150px" />
        <input id="v36-git-branch" type="text" placeholder="main" value="${esc(g.branch || "main")}" style="width:100px" />
        <input id="v36-git-prefix" type="text" placeholder="lannoc-backups" value="${esc(g.pathPrefix ?? "lannoc-backups")}" style="flex:1;min-width:120px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v36-git-base" type="text" placeholder="https://git.example.com (Gitea / GitLab)" value="${esc(g.apiBase || "")}" style="flex:1;min-width:180px" />
        <input id="v36-git-tok" type="password" placeholder="${esc(g.hasToken ? t("v36GitTokenSavedPh", "Personal Access Token (saved)") : t("v36GitTokenPh", "Personal Access Token"))}" style="flex:1;min-width:170px" />
      </div>
      <div class="hint" id="v36-git-msg" style="margin-top:6px">${g.lastStatus === "error" && g.lastError ? "❌ " + esc(g.lastError) : ""}</div>
      ${histHtml}
    `;
    const collect = () => ({
      enabled: Boolean(card.querySelector("#v36-git-en")?.checked),
      autoPushOnSave: Boolean(card.querySelector("#v36-git-auto")?.checked),
      includeSwitchConfigs: Boolean(card.querySelector("#v36-git-sw")?.checked),
      provider: card.querySelector("#v36-git-prov")?.value || "github",
      repo: card.querySelector("#v36-git-repo")?.value?.trim() || "",
      branch: card.querySelector("#v36-git-branch")?.value?.trim() || "main",
      pathPrefix: card.querySelector("#v36-git-prefix")?.value?.trim() || "",
      apiBase: card.querySelector("#v36-git-base")?.value?.trim() || "",
      token: card.querySelector("#v36-git-tok")?.value?.trim() || "",
    });
    card.querySelector("#v36-git-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v36-git-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v36/git-backup/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify(collect()),
        });
        _gitCfg = res.config || _gitCfg;
        mountGitBackupCard();
        const m2 = document.querySelector("#settings-v36-git-backup-card #v36-git-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelector("#v36-git-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v36-git-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v36/git-backup/test", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify(collect()),
        });
        if (msg) msg.textContent = `✅ ${res.repo} (${res.provider}, branch: ${res.defaultBranch})`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelector("#v36-git-push")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v36-git-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v36/git-backup/push", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ reason: "Manual backup from Settings" }),
        });
        if (res.config) _gitCfg = res.config;
        mountGitBackupCard();
        const m2 = document.querySelector("#settings-v36-git-backup-card #v36-git-msg");
        if (m2) m2.textContent = `${t("v36GitPushedOk", "✓ Pushed to Git")} (${res.commitSha || "ok"})`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelectorAll(".v37-git-diff").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = card.querySelector("#v36-git-msg");
        const sha = btn.dataset.sha;
        if (!sha) return;
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const d = await fetchJson("/api/v36/git-backup/diff", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ sha }),
          });
          if (msg) msg.textContent = `🔍 ${sha}: ${d.commitNodes} → ${d.currentNodes} nodes (+${(d.addedSinceCommit || []).length} / -${(d.removedSinceCommit || []).length} / ~${(d.changedNodes || []).length} changed)`;
        } catch (e) {
          if (msg) msg.textContent = "❌ " + trMsg(e.message);
        }
      });
    });
    card.querySelectorAll(".v37-git-restore").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = card.querySelector("#v36-git-msg");
        const sha = btn.dataset.sha;
        if (!sha) return;
        if (!window.confirm(t("v37GitRestoreConfirm", `Restore topology.json from commit ${sha}? A local safety backup will be created first.`))) return;
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const r = await fetchJson("/api/v36/git-backup/restore", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ sha }),
          });
          if (msg) msg.textContent = `✅ Restored ${r.nodes} nodes from ${sha}. Reloading…`;
          setTimeout(() => window.location.reload(), 900);
        } catch (e) {
          if (msg) msg.textContent = "❌ " + trMsg(e.message);
        }
      });
    });
  }

  // ── 6. Docker & Proxmox VE Quick-Actions (Automation Bubble) ──────────────
  function mountQuickActionsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v37-quick-actions-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v37-quick-actions-card";
      card.dataset.v26Cat = "automation";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>⚡ ${esc(t("v37QaTitle", "Docker & Proxmox VE Quick-Actions"))}</h2>
      </div>
      <p class="hint">${esc(t("v37QaHint", "Start, stop, or restart Docker containers (local socket or TCP :2375) and Proxmox VE QEMU VMs / LXC containers directly from LAN NOC (Admin / Engineer only)."))}</p>
      <div class="v24-row">
        <select id="v37-qa-target" style="width:140px">
          <option value="docker">🐳 Docker</option>
          <option value="proxmox">🖥️ Proxmox VE</option>
        </select>
        <input id="v37-qa-a" type="text" placeholder="Container name / ID (or PVE Node)" style="flex:1;min-width:150px" />
        <input id="v37-qa-b" type="text" placeholder="Docker Host (optional) / VMID" style="flex:1;min-width:140px" />
        <select id="v37-qa-vt" style="width:95px;display:none">
          <option value="qemu">QEMU</option>
          <option value="lxc">LXC</option>
        </select>
      </div>
      <div class="v24-row" style="margin-top:6px">
        <button type="button" class="btn xs" data-qa="start">▶ ${esc(t("v37QaStart", "Start"))}</button>
        <button type="button" class="btn xs" data-qa="restart">🔄 ${esc(t("v37QaRestart", "Restart / Reboot"))}</button>
        <button type="button" class="btn xs danger" data-qa="stop">⏹ ${esc(t("v37QaStop", "Stop"))}</button>
      </div>
      <div class="hint" id="v37-qa-msg" style="margin-top:6px"></div>
    `;
    const tgt = card.querySelector("#v37-qa-target");
    const vt = card.querySelector("#v37-qa-vt");
    tgt?.addEventListener("change", () => {
      if (vt) vt.style.display = tgt.value === "proxmox" ? "" : "none";
    });
    card.querySelectorAll("[data-qa]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = card.querySelector("#v37-qa-msg");
        const target = tgt?.value || "docker";
        const a = card.querySelector("#v37-qa-a")?.value?.trim() || "";
        const b = card.querySelector("#v37-qa-b")?.value?.trim() || "";
        let action = btn.dataset.qa;
        if (target === "proxmox" && action === "restart") action = "reboot";
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const body = target === "docker"
            ? { target: "docker", container: a, host: b, action }
            : { target: "proxmox", node: a, vmid: b, vmtype: vt?.value || "qemu", action };
          const res = await fetchJson("/api/v37/quick-action", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify(body),
          });
          if (msg) msg.textContent = `✅ ${res.target} ${res.action} OK${res.upid ? " · " + res.upid : ""}`;
        } catch (e) {
          if (msg) msg.textContent = "❌ " + trMsg(e.message);
        }
      });
    });
  }

  async function loadConfigs() {
    try {
      const [o, v, g] = await Promise.all([
        fetchJson("/api/v35/oidc/config"),
        fetchJson("/api/v35/vpn-mesh/config"),
        fetchJson("/api/v36/git-backup/config"),
      ]);
      _oidcCfg = o.config || {};
      _vpnCfg = v.config || {};
      _gitCfg = g.config || {};
      mountOidcSettingsCard();
      mountVpnSettingsCard();
      mountDigestCard();
      mountGitBackupCard();
      mountQuickActionsCard();
    } catch (_) {}
  }

  async function refreshVpnStats() {
    try {
      const d = await fetchJson("/api/v35/vpn-mesh");
      _vpnData = d;
      renderVpnStatsCard(d);
    } catch (_) {}
  }

  function refreshLanguage() {
    mountOidcSettingsCard();
    mountVpnSettingsCard();
    mountDigestCard();
    mountGitBackupCard();
    mountQuickActionsCard();
    if (_vpnData) renderVpnStatsCard(_vpnData);
  }

  window.LanMapV35 = {
    refreshLanguage,
    refreshVpnStats,
    getOidcEnabled: () => Boolean(_oidcCfg?.enabled),
    getOidcPreset: () => String(_oidcCfg?.providerPreset || "custom"),
  };

  function boot() {
    loadConfigs();
    refreshVpnStats();
    heartbeatPresence();
    setInterval(heartbeatPresence, 15000);
    startSseSync();
    document.getElementById("tab-stats")?.addEventListener("click", refreshVpnStats);
    document.getElementById("tab-settings")?.addEventListener("click", loadConfigs);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();;

/* === lannoc-v38.js === */
/* LAN NOC v3.8.0 — OpenWrt / OPNsense / pfSense / VyOS API,
 * Remote Site Agent, Alert Routing + Quiet Hours (Slack/Teams/Ntfy/Gotify),
 * IPAM Pro (Utilization, Next Free IP, NetBox CSV), Ping & Jitter Matrix,
 * and Visual Network Change Feed ("What Changed?").
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  let _fwCfg = null;
  let _fwData = null;
  let _alertCfg = null;
  let _agents = [];
  let _pingData = null;
  let _changesData = null;
  let _changesPage = 1;
  let _changesShowAll = false;
  let _changesQuery = "";

  // ── 1. OpenWrt / OPNsense / pfSense / VyOS Settings Card (Routers Bubble) ─
  function mountFwSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v38-fw-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v38-fw-card";
      card.dataset.v26Cat = "network";
      grid.appendChild(card);
    }
    const c = _fwCfg || {};
    const active = Boolean(c.enabled);
    const plat = c.platform || "openwrt";
    const portPh = c.https !== false ? "443" : "80";
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🛡️ ${esc(t("v38FwTitle", "OpenWrt, OPNsense, pfSense & VyOS API"))}</h2>
          <span class="badge ${active ? "ok" : ""}" id="v38-fw-badge">${esc(active ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v38-fw-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v38-fw-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v38FwHint", "Connect directly to OpenWrt (/ubus JSON-RPC), OPNsense (REST API Key/Secret), pfSense (REST API v1/v2), or VyOS (HTTPS /show API) for live version, interface, and gateway telemetry."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v38-fw-en" ${active ? "checked" : ""} /><span>${esc(t("v38FwEnable", "Enable Router / Firewall API Telemetry"))}</span></label>
      <div class="v24-row">
        <select id="v38-fw-plat" style="width:170px">
          <option value="openwrt" ${plat === "openwrt" ? "selected" : ""}>OpenWrt (ubus)</option>
          <option value="opnsense" ${plat === "opnsense" ? "selected" : ""}>OPNsense (REST)</option>
          <option value="pfsense" ${plat === "pfsense" ? "selected" : ""}>pfSense (REST)</option>
          <option value="vyos" ${plat === "vyos" ? "selected" : ""}>VyOS (HTTPS API)</option>
        </select>
        <input id="v38-fw-host" type="text" placeholder="192.168.1.1" value="${esc(c.host || "")}" style="flex:1;min-width:140px" />
        <input id="v38-fw-port" type="number" min="1" max="65535" placeholder="${portPh}" value="${esc(c.host && c.port ? c.port : "")}" style="width:78px" />
        <label class="chk" style="margin:0"><input type="checkbox" id="v38-fw-https" ${c.https !== false ? "checked" : ""} /><span>HTTPS</span></label>
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v38-fw-user" type="text" placeholder="${esc(t("v38FwUserPh", "Username / API Key"))}" value="${esc(c.username || "")}" style="flex:1;min-width:150px" />
        <input id="v38-fw-sec" type="password" placeholder="${esc(c.hasSecret ? t("v31AzureSecretSavedPh", "Secret / Password (saved)") : t("v38FwSecPh", "Password / API Secret / VyOS Key"))}" style="flex:1.2;min-width:170px" />
      </div>
      <div class="hint" id="v38-fw-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v38-fw-https")?.addEventListener("change", (ev) => {
      const pEl = card.querySelector("#v38-fw-port");
      if (!pEl) return;
      const on = Boolean(ev.target.checked);
      pEl.placeholder = on ? "443" : "80";
      if (pEl.value === "80" && on) pEl.value = "443";
      else if (pEl.value === "443" && !on) pEl.value = "80";
    });
    const collect = () => {
      const useHttps = Boolean(card.querySelector("#v38-fw-https")?.checked);
      return {
        enabled: Boolean(card.querySelector("#v38-fw-en")?.checked),
        platform: card.querySelector("#v38-fw-plat")?.value || "openwrt",
        host: card.querySelector("#v38-fw-host")?.value?.trim() || "",
        port: Number(card.querySelector("#v38-fw-port")?.value || (useHttps ? 443 : 80)),
        https: useHttps,
        username: card.querySelector("#v38-fw-user")?.value?.trim() || "",
        secret: card.querySelector("#v38-fw-sec")?.value?.trim() || "",
      };
    };
    card.querySelector("#v38-fw-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v38-fw-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v38/fw/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        _fwCfg = res.config || _fwCfg;
        mountFwSettingsCard();
        const m2 = document.querySelector("#settings-v38-fw-card #v38-fw-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
        refreshFwStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelector("#v38-fw-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v38-fw-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v38/fw/test", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        if (msg) msg.textContent = `✅ ${res.hostname || res.platform} (${res.version || "OK"}) · ${(res.interfaces || []).length} interfaces`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  function renderFwStatsCard(data) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v38-fw-stats-card");
    if (!data || !data.enabled) {
      if (card) card.remove();
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.id = "v38-fw-stats-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    if (data.error) {
      card.innerHTML = `<div class="settings-card-head"><h3>🛡️ ${esc(t("v38FwTitle", "OpenWrt / OPNsense / pfSense / VyOS"))}</h3></div><p class="hint">❌ ${esc(data.error)}</p>`;
      return;
    }
    const ifRows = (data.interfaces || []).slice(0, 8).map((i) =>
      `<div style="display:flex;justify-content:space-between;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
        <span>${i.up ? "🟢" : "⚪"} <b>${esc(i.name)}</b> <span class="hint">${esc(i.proto || "")}</span></span>
        <code>${esc(i.ip || "—")}</code>
      </div>`
    ).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🛡️ ${esc(data.hostname || data.platform)} <span class="badge ok">${esc(String(data.platform || "").toUpperCase())}</span></h3>
        <span class="hint">${esc(data.version || "")}</span>
      </div>
      ${data.memPct != null ? `<div class="hint" style="margin-bottom:6px">RAM: <b>${data.memPct}%</b>${data.load?.length ? ` · Load: <b>${data.load.join(" / ")}</b>` : ""}</div>` : ""}
      ${ifRows || `<div class="hint">—</div>`}
    `;
  }

  // ── 2. Remote Site Agent Card (Discovery Bubble) ──────────────────────────
  function mountAgentSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v38-agent-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v38-agent-card";
      card.dataset.v26Cat = "discovery";
      grid.appendChild(card);
    }
    const onlineCnt = (_agents || []).filter((a) => a.online).length;
    const rows = (_agents || []).map((a) =>
      `<div style="display:flex;justify-content:space-between;padding:4px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span>${a.online ? "🟢" : "⚪"} <b>${esc(a.site)}</b> · ${esc(a.hostname)} (${a.hostCount} hosts)</span>
        <span class="hint">${esc(a.lastSeen || "")}</span>
      </div>`
    ).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🛰️ ${esc(t("v38AgentTitle", "Remote Site Push Agent (lannoc-agent.py)"))}</h2>
          <span class="badge ${onlineCnt > 0 ? "ok" : ""}">${onlineCnt > 0 ? `${onlineCnt} ${esc(t("v35OnlineLbl", "online"))}` : esc(t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v38-agent-dl">⬇ ${esc(t("v38AgentDlBtn", "Download Agent"))}</button>
      </div>
      <p class="hint">${esc(t("v38AgentHint", "Drop this zero-dependency Python script onto any remote Raspberry Pi, branch Linux server, or cloud VM behind NAT to push local subnet discoveries to LAN NOC over HTTPS + API Key."))}</p>
      <div class="v24-row">
        <input id="v38-agent-site" type="text" placeholder="${esc(t("v38AgentSitePh", "Site name (e.g. Branch-Office)"))}" style="flex:1;min-width:180px" />
        <button type="button" class="btn xs" id="v38-agent-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      ${rows ? `<div style="margin-top:8px;display:flex;flex-direction:column;gap:4px">${rows}</div>` : ""}
    `;
    card.querySelector("#v38-agent-dl")?.addEventListener("click", () => {
      const site = card.querySelector("#v38-agent-site")?.value?.trim() || "Branch-Office";
      window.open(`/api/v38/agent/download?site=${encodeURIComponent(site)}`, "_blank");
    });
    card.querySelector("#v38-agent-refresh")?.addEventListener("click", loadAgents);
  }

  // ── 3. Alert Routing & Quiet Hours Card (Alerts & Backups Bubble) ─────────
  function mountAlertRoutingCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v38-alerts-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v38-alerts-card";
      card.dataset.v26Cat = "backups";
      grid.appendChild(card);
    }
    const c = _alertCfg || {};
    const active = Boolean(c.enabled);
    const preset = c.preset || "slack";
    const ev = c.events || {};
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>📣 ${esc(t("v38AlertTitle", "Alert Routing, Quiet Hours & Native Presets"))}</h2>
          <span class="badge ${active ? "ok" : ""}">${esc(active ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v38-al-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v38-al-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v38AlertHint", "Route alerts with native payloads for Slack, Microsoft Teams, Ntfy, Gotify, or Discord — with Quiet Hours suppression and critical-outage bypass."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v38-al-en" ${active ? "checked" : ""} /><span>${esc(t("v38AlertEnable", "Enable Routed Alert Channel"))}</span></label>
      <div class="v24-row">
        <select id="v38-al-preset" style="width:170px">
          <option value="slack" ${preset === "slack" ? "selected" : ""}>Slack</option>
          <option value="teams" ${preset === "teams" ? "selected" : ""}>Microsoft Teams</option>
          <option value="ntfy" ${preset === "ntfy" ? "selected" : ""}>Ntfy</option>
          <option value="gotify" ${preset === "gotify" ? "selected" : ""}>Gotify</option>
          <option value="discord" ${preset === "discord" ? "selected" : ""}>Discord</option>
          <option value="generic" ${preset === "generic" ? "selected" : ""}>Generic JSON</option>
        </select>
        <input id="v38-al-url" type="text" placeholder="https://ntfy.sh/my-topic or Webhook URL" value="${esc(c.url || "")}" style="flex:1.4;min-width:190px" />
        <input id="v38-al-tok" type="password" placeholder="${esc(c.hasToken ? t("v36GitTokenSavedPh", "Token (saved)") : t("v38AlertTokPh", "Token (optional, Ntfy/Gotify)"))}" style="flex:1;min-width:140px" />
      </div>
      <div class="v24-row" style="margin-top:8px;gap:12px">
        <label class="chk"><input type="checkbox" id="v38-al-qen" ${c.quietEnabled ? "checked" : ""} /><span>${esc(t("v38AlertQuiet", "Quiet Hours"))}</span></label>
        <input id="v38-al-qs" type="time" value="${esc(c.quietStart || "22:00")}" style="width:110px" />
        <span class="hint">→</span>
        <input id="v38-al-qe" type="time" value="${esc(c.quietEnd || "07:00")}" style="width:110px" />
        <label class="chk"><input type="checkbox" id="v38-al-byp" ${c.bypassCritical !== false ? "checked" : ""} /><span>${esc(t("v38AlertBypass", "Bypass for Critical Outages"))}</span></label>
      </div>
      <div class="v24-row" style="margin-top:6px;gap:12px">
        <label class="chk"><input type="checkbox" id="v38-ev-out" ${ev.outage !== false ? "checked" : ""} /><span>${esc(t("v38EvOutage", "Outages"))}</span></label>
        <label class="chk"><input type="checkbox" id="v38-ev-mac" ${ev.unknownMac !== false ? "checked" : ""} /><span>${esc(t("v38EvMac", "Unknown MACs"))}</span></label>
        <label class="chk"><input type="checkbox" id="v38-ev-ssl" ${ev.sslExpiry !== false ? "checked" : ""} /><span>${esc(t("v38EvSsl", "SSL Expiry"))}</span></label>
        <label class="chk"><input type="checkbox" id="v38-ev-drf" ${ev.drift !== false ? "checked" : ""} /><span>${esc(t("v38EvDrift", "Baseline Drift"))}</span></label>
      </div>
      <div class="hint" id="v38-al-msg" style="margin-top:6px"></div>
    `;
    const collect = () => ({
      enabled: Boolean(card.querySelector("#v38-al-en")?.checked),
      preset: card.querySelector("#v38-al-preset")?.value || "slack",
      url: card.querySelector("#v38-al-url")?.value?.trim() || "",
      token: card.querySelector("#v38-al-tok")?.value?.trim() || "",
      quietEnabled: Boolean(card.querySelector("#v38-al-qen")?.checked),
      quietStart: card.querySelector("#v38-al-qs")?.value || "22:00",
      quietEnd: card.querySelector("#v38-al-qe")?.value || "07:00",
      bypassCritical: Boolean(card.querySelector("#v38-al-byp")?.checked),
      events: {
        outage: Boolean(card.querySelector("#v38-ev-out")?.checked),
        unknownMac: Boolean(card.querySelector("#v38-ev-mac")?.checked),
        sslExpiry: Boolean(card.querySelector("#v38-ev-ssl")?.checked),
        drift: Boolean(card.querySelector("#v38-ev-drf")?.checked),
      },
    });
    card.querySelector("#v38-al-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v38-al-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v38/alerts/routing", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        _alertCfg = res.config || _alertCfg;
        mountAlertRoutingCard();
        const m2 = document.querySelector("#settings-v38-alerts-card #v38-al-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelector("#v38-al-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v38-al-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v38/alerts/test-channel", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        if (msg) msg.textContent = `✅ Sent via ${res.preset} (HTTP ${res.status})`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 4. IPAM Pro Bar (Utilization, Next Free IP, NetBox CSV) ───────────────
  async function refreshIpamProBar() {
    const view = document.getElementById("ipam-view");
    if (!view) return;
    let bar = document.getElementById("v38-ipam-pro-bar");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "v38-ipam-pro-bar";
      bar.className = "settings-card";
      bar.style.cssText = "max-width:1240px;margin:0 auto 14px;box-sizing:border-box";
      view.prepend(bar);
    }
    try {
      const d = await fetchJson("/api/v38/ipam/summary");
      const subs = d.subnets || [];
      const conflicts = d.conflicts || [];
      const flaps = d.macFlaps || [];
      const subHtml = subs.map((s) => `
        <div style="flex:1;min-width:220px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface)">
          <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px">
            <b>${esc(s.cidr)}</b>
            <span>${s.used}/${s.size ?? 254} (${s.pct}%)</span>
          </div>
          <div style="height:6px;border-radius:99px;background:rgba(148,163,184,.2);overflow:hidden;margin-bottom:6px">
            <div style="height:100%;width:${Math.min(100, s.pct)}%;background:${s.pct > 85 ? "#ef4444" : s.pct > 65 ? "#f59e0b" : "#22c55e"}"></div>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;font-size:11px">
            <span class="hint">${esc(t("v38IpamNextFree", "Next free"))}: <code>${esc(s.nextFreeIp || "—")}</code></span>
            ${s.nextFreeIp ? `<button type="button" class="btn xs v38-ipam-alloc" data-ip="${esc(s.nextFreeIp)}">⚡ ＋</button>` : ""}
          </div>
        </div>
      `).join("");
      const warnHtml = (conflicts.length || flaps.length)
        ? `<div style="margin-top:8px;font-size:11.5px;color:#fbbf24">⚠️ ${conflicts.length ? `${esc(t("v38IpamConflicts", "IP Conflicts"))}: ${conflicts.map((c) => `${esc(c.ip)} (${esc(c.devices.join(", "))})`).join(" · ")}` : ""} ${flaps.length ? `${esc(t("v38IpamMacFlaps", "Duplicate MACs"))}: ${flaps.map((f) => `${esc(f.mac)} → ${esc(f.ips.join("/"))}`).join(" · ")}` : ""}</div>`
        : "";
      bar.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:8px">
          <h2>🔢 ${esc(t("v38IpamProTitle", "IPAM Pro — Utilization, Next Free IP & NetBox CSV"))}</h2>
          <div style="display:flex;gap:6px">
            <a href="/api/v38/ipam/netbox.csv" class="btn xs" style="text-decoration:none">⬇ NetBox CSV</a>
            <button type="button" class="btn xs" id="v38-ipam-imp">⬆ ${esc(t("v38IpamImpBtn", "Import CSV"))}</button>
            <input type="file" id="v38-ipam-file" accept=".csv,text/csv" style="display:none" />
          </div>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap">${subHtml || `<span class="hint">—</span>`}</div>
        ${warnHtml}
        <div class="hint" id="v38-ipam-msg" style="margin-top:4px"></div>
      `;
      bar.querySelectorAll(".v38-ipam-alloc").forEach((b) => {
        b.addEventListener("click", () => {
          const ip = b.dataset.ip;
          if (navigator.clipboard) navigator.clipboard.writeText(ip).catch(() => {});
          const m = bar.querySelector("#v38-ipam-msg");
          if (m) m.textContent = `⚡ ${t("v38IpamCopied", "Next free IP copied")}: ${ip}`;
        });
      });
      const fileIn = bar.querySelector("#v38-ipam-file");
      bar.querySelector("#v38-ipam-imp")?.addEventListener("click", () => fileIn?.click());
      fileIn?.addEventListener("change", async () => {
        const f = fileIn.files?.[0];
        if (!f) return;
        const txt = await f.text();
        const m = bar.querySelector("#v38-ipam-msg");
        if (m) m.textContent = t("v24Loading", "Loading…");
        try {
          const res = await fetchJson("/api/v38/ipam/import-csv", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ csv: txt }) });
          if (m) m.textContent = `✅ Imported: +${res.added} added, ${res.updated} updated.`;
          refreshIpamProBar();
        } catch (e) {
          if (m) m.textContent = "❌ " + trMsg(e.message);
        }
      });
    } catch (_) {}
  }

  // ── 5. Continuous Ping & Jitter Matrix (Stats Card) ───────────────────────
  function renderPingMatrixCard(d) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v38-ping-matrix-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v38-ping-matrix-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const rows = (d?.targets || []).map((r) => {
      const col = r.ms == null ? "#ef4444" : r.ms < 15 ? "#22c55e" : r.ms < 60 ? "#f59e0b" : "#ef4444";
      const vals = (r.history || []).map((v) => (v == null ? 0 : Number(v)));
      const maxV = Math.max(1, ...vals);
      const pts = vals.map((v, idx) => `${(vals.length <= 1 ? 24 : (idx / (vals.length - 1)) * 48).toFixed(1)},${(14 - (v / maxV) * 12).toFixed(1)}`).join(" ");
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><b>${esc(r.label)}</b> <span class="hint">(${esc(r.ip)})</span></span>
        <span style="display:flex;align-items:center;gap:6px;flex-shrink:0">
          <svg width="48" height="16" viewBox="0 0 48 16"><polyline fill="none" stroke="${col}" stroke-width="1.5" points="${pts}"/></svg>
          <span class="badge" style="color:${col};border-color:${col};min-width:52px;text-align:center">${r.ms == null ? "LOSS" : `${r.ms}ms`}</span>
          <span class="hint" style="min-width:44px;text-align:right">±${r.jitterMs}ms</span>
        </span>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🎯 ${esc(t("v38PingTitle", "Live Ping & Jitter Matrix"))}</h3>
        <button type="button" class="btn xs" id="v38-ping-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      ${rows || `<div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`}
    `;
    card.querySelector("#v38-ping-refresh")?.addEventListener("click", refreshPingMatrix);
  }

  // ── 6. Visual Network Change Feed ("What Changed?") ───────────────────────
  function renderChangesCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v38-changes-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v38-changes-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const all = (_changesData?.events || []);
    const pageSize = 10;
    const totalPages = Math.max(1, Math.ceil(all.length / pageSize));
    if (_changesPage > totalPages) _changesPage = totalPages;
    if (_changesPage < 1) _changesPage = 1;
    const slice = _changesShowAll ? all : all.slice((_changesPage - 1) * pageSize, _changesPage * pageSize);
    const rows = slice.map((e) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
          <span class="badge" style="font-size:10px">${esc(e.kind)}</span>
          ${e.label ? `<b>${esc(e.label)}</b> · ` : ""}${esc(e.message)}
        </span>
        <span class="hint" style="flex-shrink:0">${esc(e.ts)}</span>
      </div>
    `).join("");
    const pager = all.length > pageSize
      ? `<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-top:8px;padding-top:6px;border-top:1px solid var(--border);font-size:11.5px">
          <div style="display:flex;align-items:center;gap:6px">
            ${_changesShowAll ? "" : `<button type="button" class="btn xs" id="v38-ch-prev" ${_changesPage <= 1 ? "disabled" : ""}>◀</button>
            <span class="hint">${esc(t("v27SvcPage", "Page"))} ${_changesPage} / ${totalPages} (${all.length})</span>
            <button type="button" class="btn xs" id="v38-ch-next" ${_changesPage >= totalPages ? "disabled" : ""}>▶</button>`}
          </div>
          <button type="button" class="btn xs" id="v38-ch-all">${esc(_changesShowAll ? t("v27SvcPaginate", "10 / page") : `${t("v27SvcShowAll", "Show All")} (${all.length})`)}</button>
        </div>`
      : "";
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📜 ${esc(t("v38ChangesTitle", "Network Change Feed (30d)"))}</h3>
        <div style="display:flex;gap:6px;align-items:center">
          <input id="v38-ch-q" type="text" placeholder="${esc(t("v38ChangesFilterPh", "Filter…"))}" value="${esc(_changesQuery)}" style="width:120px" />
          <button type="button" class="btn xs" id="v38-ch-ref">🔄</button>
        </div>
      </div>
      ${rows || `<div class="hint">${esc(t("v38NoChanges", "No network changes recorded in the last 30 days."))}</div>`}
      ${pager}
    `;
    card.querySelector("#v38-ch-ref")?.addEventListener("click", () => {
      _changesQuery = card.querySelector("#v38-ch-q")?.value?.trim() || "";
      refreshChanges();
    });
    card.querySelector("#v38-ch-q")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        _changesQuery = ev.target.value.trim();
        refreshChanges();
      }
    });
    card.querySelector("#v38-ch-prev")?.addEventListener("click", () => { _changesPage = Math.max(1, _changesPage - 1); renderChangesCard(); });
    card.querySelector("#v38-ch-next")?.addEventListener("click", () => { _changesPage = Math.min(totalPages, _changesPage + 1); renderChangesCard(); });
    card.querySelector("#v38-ch-all")?.addEventListener("click", () => { _changesShowAll = !_changesShowAll; renderChangesCard(); });
  }

  async function loadAgents() {
    try {
      const r = await fetchJson("/api/v38/agents");
      _agents = r.agents || [];
      mountAgentSettingsCard();
    } catch (_) {}
  }

  async function loadConfigs() {
    try {
      const [fw, al, ag] = await Promise.all([
        fetchJson("/api/v38/fw/config"),
        fetchJson("/api/v38/alerts/routing"),
        fetchJson("/api/v38/agents"),
      ]);
      _fwCfg = fw.config || {};
      _alertCfg = al.config || {};
      _agents = ag.agents || [];
      mountFwSettingsCard();
      mountAlertRoutingCard();
      mountAgentSettingsCard();
    } catch (_) {}
  }

  async function refreshFwStats() {
    try {
      _fwData = await fetchJson("/api/v38/fw/status");
      renderFwStatsCard(_fwData);
    } catch (_) {}
  }

  async function refreshPingMatrix() {
    try {
      _pingData = await fetchJson("/api/v38/ping-matrix");
      renderPingMatrixCard(_pingData);
    } catch (_) {}
  }

  async function refreshChanges() {
    try {
      _changesData = await fetchJson(`/api/v38/changes?days=30&q=${encodeURIComponent(_changesQuery)}`);
      renderChangesCard();
    } catch (_) {}
  }

  function refreshLanguage() {
    mountFwSettingsCard();
    mountAlertRoutingCard();
    mountAgentSettingsCard();
    if (_fwData) renderFwStatsCard(_fwData);
    if (_pingData) renderPingMatrixCard(_pingData);
    if (_changesData) renderChangesCard();
    refreshIpamProBar();
  }

  window.LanMapV38 = { refreshLanguage, refreshPingMatrix, refreshChanges, refreshIpamProBar, refreshFwStats };

  function boot() {
    loadConfigs();
    refreshFwStats();
    refreshPingMatrix();
    refreshChanges();
    document.getElementById("tab-settings")?.addEventListener("click", loadConfigs);
    document.getElementById("tab-stats")?.addEventListener("click", () => { refreshFwStats(); refreshPingMatrix(); refreshChanges(); });
    document.getElementById("tab-ipam")?.addEventListener("click", refreshIpamProBar);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();;

/* === lannoc-v39.js === */
/* LAN NOC v3.9.0 — LLDP/CDP Auto-Wiring, Standalone /status Page + Uptime Kuma,
 * Oxidized-Lite Config Diff Viewer, BGP/OSPF & Multi-Cloud Tunnel Overlay,
 * and Interactive Patch-Panel & QR Cable Label Matrix.
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  let _spCfg = null;
  let _kumaData = null;
  let _routingData = null;
  let _diffData = null;
  let _updInfo = null;
  let _updCfg = null;
  let _matrixRows = [];
  let _matrixPage = 1;
  let _matrixFilter = "";

  function ensureCardVisibility(card) {
    if (!card) return;
    let cur = "hub";
    try { cur = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    if (cur !== "all" && cur !== card.dataset.v26Cat) {
      card.classList.add("hidden");
    }
  }

  // ── 1. LLDP / CDP Auto-Wiring Card (Discovery Bubble) ─────────────────────
  function mountLldpCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v39-lldp-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v39-lldp-card";
      card.dataset.v26Cat = "discovery";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🔗 ${esc(t("v39LldpTitle", "LLDP / CDP Physical Link Discovery"))}</h2>
        <button type="button" class="btn xs primary" id="v39-lldp-scan">🔎 ${esc(t("v39LldpScanBtn", "Discover Links"))}</button>
      </div>
      <p class="hint">${esc(t("v39LldpHint", "Walk SNMP LLDP-MIB / CDP neighbor tables on your switches and routers to discover physical switch-to-switch and switch-to-AP links, then review and apply them in 1 click."))}</p>
      <div id="v39-lldp-results" class="hint" style="margin-top:6px"></div>
    `;
    card.querySelector("#v39-lldp-scan")?.addEventListener("click", async () => {
      const out = card.querySelector("#v39-lldp-results");
      if (out) out.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v39/lldp/discover");
        const links = res.links || [];
        if (!links.length) {
          if (out) out.textContent = `✓ ${t("v39LldpNone", "Probed switches — no new unwired LLDP/CDP links found.")} (${res.probedSwitches || 0})`;
          return;
        }
        const rows = links.map((l, idx) => `
          <label class="chk" style="padding:4px 8px;border:1px solid var(--border);border-radius:6px;display:flex;justify-content:space-between">
            <span style="display:inline-flex;align-items:center;gap:8px">
              <input type="checkbox" class="v39-lldp-chk" data-idx="${idx}" ${l.alreadyExists ? "" : "checked"} ${l.alreadyExists ? "disabled" : ""} />
              <span><b>${esc(l.srcLabel)}</b> ${l.srcPort ? `(${esc(l.srcPort)})` : ""} ↔ <b>${esc(l.dstLabel)}</b></span>
            </span>
            <span class="badge ${l.alreadyExists ? "ok" : ""}">${l.alreadyExists ? "Exists" : esc(l.protocol)}</span>
          </label>
        `).join("");
        out.innerHTML = `
          <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:8px">${rows}</div>
          <button type="button" class="btn xs primary" id="v39-lldp-apply">✅ ${esc(t("v39LldpApplyBtn", "Apply Selected Links"))}</button>
        `;
        out.querySelector("#v39-lldp-apply")?.addEventListener("click", async () => {
          const chosen = [];
          out.querySelectorAll(".v39-lldp-chk:checked").forEach((c) => {
            const item = links[Number(c.dataset.idx)];
            if (item) chosen.push(item);
          });
          if (!chosen.length) return;
          const r2 = await fetchJson("/api/v39/lldp/apply", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ links: chosen }),
          });
          out.textContent = `✅ Added ${r2.added} link(s) to topology.`;
        });
      } catch (e) {
        if (out) out.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 2. Status Page (/status) & Uptime Kuma Card (Telemetry Bubble) ────────
  function mountStatusPageCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v39-status-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v39-status-card";
      card.dataset.v26Cat = "telemetry";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const c = _spCfg || {};
    const active = Boolean(c.enabled !== false);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🟢 ${esc(t("v39StatusTitle", "Built-in Status Page (/status) & Uptime Kuma"))}</h2>
          <span class="badge ${active ? "ok" : ""}">${esc(active ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <a href="/status" target="_blank" rel="noopener" class="btn xs" style="text-decoration:none">↗ ${esc(t("v39StatusOpenBtn", "Open /status"))}</a>
          <button type="button" class="btn xs primary" id="v39-sp-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v39StatusHint", "Serve a clean standalone /status page for family, teammates, or clients showing critical services and incidents — plus optional Uptime Kuma status-page sync."))}</p>
      <div class="v24-row" style="gap:14px;margin:4px 0 8px">
        <label class="chk"><input type="checkbox" id="v39-sp-en" ${active ? "checked" : ""} /><span>${esc(t("v39StatusEnable", "Enable /status Page"))}</span></label>
        <label class="chk"><input type="checkbox" id="v39-sp-pub" ${c.publicAccess !== false ? "checked" : ""} /><span>${esc(t("v39StatusPublic", "Allow Public Access (even in Private Mode)"))}</span></label>
        <label class="chk"><input type="checkbox" id="v39-sp-kuma" ${c.kumaEnabled ? "checked" : ""} /><span>${esc(t("v39KumaEnable", "Sync Uptime Kuma"))}</span></label>
      </div>
      <div class="v24-row">
        <input id="v39-sp-title" type="text" placeholder="LAN NOC System Status" value="${esc(c.title || "")}" style="flex:1;min-width:170px" />
        <input id="v39-sp-kurl" type="text" placeholder="https://kuma.example.com" value="${esc(c.kumaUrl || "")}" style="flex:1;min-width:170px" />
        <input id="v39-sp-kslug" type="text" placeholder="default" value="${esc(c.kumaSlug || "")}" style="width:110px" />
      </div>
      <div class="hint" id="v39-sp-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v39-sp-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-sp-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v39/status-page/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v39-sp-en")?.checked),
            publicAccess: Boolean(card.querySelector("#v39-sp-pub")?.checked),
            kumaEnabled: Boolean(card.querySelector("#v39-sp-kuma")?.checked),
            title: card.querySelector("#v39-sp-title")?.value?.trim() || "LAN NOC System Status",
            kumaUrl: card.querySelector("#v39-sp-kurl")?.value?.trim() || "",
            kumaSlug: card.querySelector("#v39-sp-kslug")?.value?.trim() || "",
          }),
        });
        _spCfg = res.config || _spCfg;
        mountStatusPageCard();
        const m2 = document.querySelector("#settings-v39-status-card #v39-sp-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
        refreshKumaStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  function renderKumaStatsCard(d) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v39-kuma-stats-card");
    if (!d || !d.enabled) {
      if (card) card.remove();
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.id = "v39-kuma-stats-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const mons = d.monitors || [];
    const rows = mons.slice(0, 12).map((m) => `
      <div style="display:flex;justify-content:space-between;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
        <span>${m.up ? "🟢" : "🔴"} <b>${esc(m.name)}</b> <span class="hint">${esc(m.group || "")}</span></span>
        <span class="hint">${m.uptime24Pct != null ? `${m.uptime24Pct}%` : ""}${m.pingMs != null ? ` · ${m.pingMs}ms` : ""}</span>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🟢 Uptime Kuma</h3>
        <a href="/status" target="_blank" rel="noopener" class="btn xs" style="text-decoration:none">↗ /status</a>
      </div>
      ${d.error ? `<p class="hint">❌ ${esc(d.error)}</p>` : (rows || `<p class="hint">—</p>`)}
    `;
  }

  // ── 3. Oxidized-Lite Config Diff Viewer (Backups Bubble) ──────────────────
  function mountConfigDiffCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v39-diff-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v39-diff-card";
      card.dataset.v26Cat = "switches";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const d = _diffData || {};
    const devs = d.devices || [];
    const lines = (d.diff || []).map((ln) => {
      const col = ln.startsWith("+") && !ln.startsWith("+++")
        ? "background:rgba(34,197,94,0.14);color:#4ade80"
        : ln.startsWith("-") && !ln.startsWith("---")
        ? "background:rgba(239,68,68,0.14);color:#f87171"
        : ln.startsWith("@@") ? "color:#38bdf8" : "";
      return `<div style="padding:0 6px;${col}">${esc(ln)}</div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📝 ${esc(t("v39DiffTitle", "Oxidized-Lite Config Diff Viewer"))}</h2>
        <button type="button" class="btn xs" id="v39-diff-ref">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      <p class="hint">${esc(t("v39DiffHint", "Compare saved router & switch config snapshots line-by-line (+ green / - red) or store a new snapshot for drift tracking."))}</p>
      <div class="v24-row">
        <select id="v39-diff-dev" style="min-width:170px">
          ${devs.length ? devs.map((x) => `<option value="${esc(x.id)}" ${x.id === d.deviceId ? "selected" : ""}>${esc(x.id)} (${x.count})</option>`).join("") : `<option value="">—</option>`}
        </select>
        <input id="v39-snap-dev" type="text" placeholder="${esc(t("v39SnapDevPh", "Device name (e.g. core-sw1)"))}" style="flex:1;min-width:150px" />
        <button type="button" class="btn xs primary" id="v39-snap-add">＋ ${esc(t("v39SnapSaveBtn", "Save Snapshot"))}</button>
      </div>
      <textarea id="v39-snap-txt" rows="2" placeholder="${esc(t("v39SnapTxtPh", "Paste running-config / export text to save a new versioned snapshot…"))}" style="width:100%;margin-top:6px;font-family:ui-monospace,Consolas,monospace;font-size:11px"></textarea>
      <div class="hint" id="v39-diff-msg" style="margin-top:4px"></div>
      ${lines ? `<pre style="margin:8px 0 0;max-height:220px;overflow:auto;background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:6px 0;font-size:11px;line-height:1.4">${lines}</pre>` : ""}
    `;
    card.querySelector("#v39-diff-dev")?.addEventListener("change", (ev) => loadConfigDiff(ev.target.value));
    card.querySelector("#v39-diff-ref")?.addEventListener("click", () => loadConfigDiff(card.querySelector("#v39-diff-dev")?.value || ""));
    card.querySelector("#v39-snap-add")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-diff-msg");
      const did = card.querySelector("#v39-snap-dev")?.value?.trim() || card.querySelector("#v39-diff-dev")?.value || "";
      const txt = card.querySelector("#v39-snap-txt")?.value || "";
      try {
        await fetchJson("/api/v39/config-snapshot", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ deviceId: did, config: txt }),
        });
        await loadConfigDiff(did);
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 4. BGP / OSPF & Multi-Cloud VPN Tunnels Card (Stats) ──────────────────
  function renderRoutingCard(d) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v39-routing-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v39-routing-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const list = d?.tunnels || [];
    const rows = list.map((x) => `
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
        <span><span class="badge ok" style="font-size:10px">${esc(x.provider)}</span> <b>${esc(x.name)}</b></span>
        <span class="hint">${esc(x.detail || x.state)}</span>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🗺️ ${esc(t("v39RoutingTitle", "BGP / OSPF & Multi-Cloud Tunnels"))}</h3>
        <button type="button" class="btn xs" id="v39-rt-ref">🔄</button>
      </div>
      ${rows || `<div class="hint">${esc(t("v39RoutingNone", "No BGP/OSPF gateways or cloud VPN tunnels configured yet."))}</div>`}
    `;
    card.querySelector("#v39-rt-ref")?.addEventListener("click", refreshRouting);
  }

  // ── 5. Patch-Panel & QR Cable Label Matrix (Rack Tab) ─────────────────────
  function renderPortMatrixCard() {
    const rackView = document.getElementById("rack-view");
    if (!rackView) return;
    let card = document.getElementById("v39-port-matrix-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v39-port-matrix-card";
      card.className = "v24-card";
      rackView.appendChild(card);
    }
    const q = _matrixFilter.toLowerCase();
    const filtered = q
      ? _matrixRows.filter((r) => `${r.cableId} ${r.srcName} ${r.srcPort} ${r.dstName} ${r.dstPort} ${r.dstIp} ${r.vlan}`.toLowerCase().includes(q))
      : _matrixRows;
    const pageSize = 10;
    const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
    if (_matrixPage > totalPages) _matrixPage = totalPages;
    if (_matrixPage < 1) _matrixPage = 1;
    const slice = filtered.slice((_matrixPage - 1) * pageSize, _matrixPage * pageSize);
    const tbody = slice.map((r) => `
      <tr>
        <td><code>${esc(r.cableId)}</code></td>
        <td><b>${esc(r.srcName)}</b> <span class="hint">${esc(r.srcPort)}</span></td>
        <td>${r.online === false ? "🔴" : r.online ? "🟢" : "⚪"} <b>${esc(r.dstName)}</b> <span class="hint">${esc(r.dstPort)}</span></td>
        <td><code>${esc(r.dstIp || "—")}</code></td>
        <td>${esc(r.vlan || r.type)}</td>
      </tr>
    `).join("");
    card.innerHTML = `
      <div class="v24-head">
        <h3>🔌 ${esc(t("v39MatrixTitle", "Patch-Panel & QR Cable Label Matrix"))}</h3>
        <div class="v24-row" style="margin:0">
          <input id="v39-mx-q" type="text" placeholder="${esc(t("v38ChangesFilterPh", "Filter…"))}" value="${esc(_matrixFilter)}" style="width:140px" />
          <button type="button" class="btn xs primary" id="v39-mx-print">🖨 ${esc(t("v39MatrixPrintBtn", "Print QR Cable Labels"))}</button>
        </div>
      </div>
      ${tbody ? `<table class="v24-table"><thead><tr><th>ID</th><th>${esc(t("v39ColSrcPort", "Source / Port"))}</th><th>${esc(t("v39ColDevPort", "Device / Port"))}</th><th>IP</th><th>${esc(t("v39ColVlanType", "VLAN / Type"))}</th></tr></thead><tbody>${tbody}</tbody></table>` : `<div class="hint">—</div>`}
      ${filtered.length > pageSize ? `<div style="display:flex;align-items:center;gap:6px;margin-top:8px;font-size:11.5px">
        <button type="button" class="btn xs" id="v39-mx-prev" ${_matrixPage <= 1 ? "disabled" : ""}>◀</button>
        <span class="hint">${esc(t("v27SvcPage", "Page"))} ${_matrixPage} / ${totalPages} (${filtered.length})</span>
        <button type="button" class="btn xs" id="v39-mx-next" ${_matrixPage >= totalPages ? "disabled" : ""}>▶</button>
      </div>` : ""}
    `;
    card.querySelector("#v39-mx-q")?.addEventListener("input", (ev) => { _matrixFilter = ev.target.value; _matrixPage = 1; renderPortMatrixCard(); });
    card.querySelector("#v39-mx-prev")?.addEventListener("click", () => { _matrixPage = Math.max(1, _matrixPage - 1); renderPortMatrixCard(); });
    card.querySelector("#v39-mx-next")?.addEventListener("click", () => { _matrixPage = Math.min(totalPages, _matrixPage + 1); renderPortMatrixCard(); });
    card.querySelector("#v39-mx-print")?.addEventListener("click", async () => {
      const w = window.open("", "_blank");
      if (!w) return;
      const base = window.location.origin;
      // the labels promised QR codes but printed text only
      let qrById = {};
      try {
        const qj = await fetchJson(`/api/v39/port-matrix?qr=1&base=${encodeURIComponent(base)}`);
        (qj.rows || []).forEach((r) => { if (r.qr) qrById[r.cableId] = r.qr; });
      } catch (_) {}
      const labels = filtered.slice(0, 60).map((r) => `
        <div class="lbl">${qrById[r.cableId] ? `<div style="float:right;margin-left:6px">${qrById[r.cableId]}</div>` : ""}
          <div class="id">${esc(r.cableId)} · ${esc(r.vlan || r.type)}</div>
          <div class="line"><b>${esc(r.srcName)}</b> (${esc(r.srcPort)}) → <b>${esc(r.dstName)}</b></div>
          <div class="sub">${esc(r.dstIp || "")} · ${esc(base)}/?node=${esc(r.dstId)}</div>
        </div>
      `).join("");
      w.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>LAN NOC Cable Labels</title>
        <style>body{font-family:system-ui,sans-serif;margin:16px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.lbl{border:1px dashed #334155;border-radius:6px;padding:8px;font-size:11px}.id{font-weight:800;color:#0284c7;margin-bottom:3px}.sub{color:#64748b;font-size:9.5px;margin-top:3px;word-break:break-all}@media print{.np{display:none}}</style>
        </head><body><div class="np" style="margin-bottom:10px"><button onclick="window.print()">🖨 Print Labels</button></div><div class="grid">${labels}</div></body></html>`);
      w.document.close();
    });
  }

  async function loadConfigDiff(devId) {
    try {
      _diffData = await fetchJson(`/api/v39/config-diff?device=${encodeURIComponent(devId || "")}`);
      mountConfigDiffCard();
    } catch (_) {}
  }

  async function refreshKumaStats() {
    try {
      _kumaData = await fetchJson("/api/v39/uptime-kuma");
      renderKumaStatsCard(_kumaData);
    } catch (_) {}
  }

  async function refreshRouting() {
    try {
      _routingData = await fetchJson("/api/v39/routing-tunnels");
      renderRoutingCard(_routingData);
    } catch (_) {}
  }

  async function refreshPortMatrix() {
    try {
      const r = await fetchJson("/api/v39/port-matrix");
      _matrixRows = r.rows || [];
      renderPortMatrixCard();
    } catch (_) {}
  }

  // ── 6. Topbar Update Bubble, Modal & Self-Update Card (About Bubble) ──────
  function renderTopbarUpdatePill() {
    const verBadge = document.getElementById("app-version-badge");
    if (!verBadge || !verBadge.parentNode) return;
    let pill = document.getElementById("v39-update-pill");
    if (!_updInfo || !_updInfo.updateAvailable) {
      if (pill) pill.remove();
      return;
    }
    if (!pill) {
      pill = document.createElement("button");
      pill.id = "v39-update-pill";
      pill.type = "button";
      pill.className = "badge ok";
      pill.style.cssText = "cursor:pointer;margin-left:6px;font-weight:700;animation:pulse 2.4s infinite";
      verBadge.insertAdjacentElement("afterend", pill);
      pill.addEventListener("click", openUpdateModal);
    }
    pill.textContent = `🆕 v${_updInfo.latestVersion}`;
    pill.title = `${t("v39UpdAvailTip", "New version available — click to update")} (v${_updInfo.latestVersion})`;
  }

  function openUpdateModal() {
    let modal = document.getElementById("v39-update-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v39-update-modal";
      modal.className = "modal-backdrop";
      document.body.appendChild(modal);
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("open"); });
    }
    const u = _updInfo || {};
    const modeLabel = {
      git: "Git (1-Click Pull & Restart)",
      windows_exe: "Windows Installer (1-Click Silent Upgrade)",
      docker: "Docker Container",
      kubernetes: "Kubernetes Pod",
      manual: "Manual",
    }[u.runtimeMode] || u.runtimeMode || "—";
    modal.innerHTML = `
      <div class="modal-card" style="max-width:520px;width:94%">
        <div class="modal-head">
          <h3>🚀 ${esc(t("v39UpdModalTitle", "Update LAN NOC"))}</h3>
          <button type="button" class="btn xs" id="v39-upd-close">✕</button>
        </div>
        <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
            <span><b>v${esc(u.currentVersion || "?")}</b> → <span class="badge ok">v${esc(u.latestVersion || "?")}</span></span>
            <span class="badge">${esc(modeLabel)}</span>
          </div>
          ${u.releaseNotes ? `<pre style="margin:0;max-height:200px;overflow:auto;white-space:pre-wrap;font-size:11.5px;background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:10px">${esc(u.releaseNotes)}</pre>` : ""}
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            ${u.canOneClick
              ? `<button type="button" class="btn primary" id="v39-upd-run">⬆️ ${esc(t("v39UpdNowBtn", "Update Now"))}</button>`
              : `<button type="button" class="btn primary" id="v39-upd-copy">📋 ${esc(t("v39UpdCopyBtn", "Copy Update Command"))}</button>`
            }
            <a href="${esc(u.releaseUrl || "https://github.com/stsfin/lannoc/releases")}" target="_blank" rel="noopener" class="btn" style="text-decoration:none">↗ GitHub Release</a>
            ${u.windowsAssetUrl ? `<a href="${esc(u.windowsAssetUrl)}" target="_blank" rel="noopener" class="btn" style="text-decoration:none">🪟 Windows .exe</a>` : ""}
          </div>
          ${!u.canOneClick && u.cliHint ? `<code style="font-size:11.5px;padding:6px 8px;background:var(--surface);border:1px solid var(--border);border-radius:6px">${esc(u.cliHint)}</code>` : ""}
          <div class="hint" id="v39-upd-modal-msg"></div>
        </div>
      </div>
    `;
    modal.querySelector("#v39-upd-close")?.addEventListener("click", () => modal.classList.remove("open"));
    modal.querySelector("#v39-upd-copy")?.addEventListener("click", () => {
      if (navigator.clipboard && u.cliHint) navigator.clipboard.writeText(u.cliHint).catch(() => {});
      const m = modal.querySelector("#v39-upd-modal-msg");
      if (m) m.textContent = `✓ ${t("v39UpdCopied", "Command copied to clipboard.")}`;
    });
    modal.querySelector("#v39-upd-run")?.addEventListener("click", async () => {
      const m = modal.querySelector("#v39-upd-modal-msg");
      if (m) m.textContent = `⏳ ${t("v39UpdRunning", "Creating safety backup & updating…")}`;
      try {
        const res = await fetchJson("/api/v39/update/apply", { method: "POST", headers: adminHeaders(), body: JSON.stringify({}) });
        if (m) m.textContent = `✅ ${t("v39UpdSuccess", "Update started! Reloading in 5 seconds…")} (${res.mode || "ok"})`;
        setTimeout(() => window.location.reload(), 5000);
      } catch (e) {
        if (m) m.textContent = "❌ " + trMsg(e.message);
      }
    });
    modal.classList.add("open");
  }

  function mountUpdaterSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v39-updater-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v39-updater-card";
      card.dataset.v26Cat = "about";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const u = _updInfo || {};
    const c = _updCfg || {};
    const avail = Boolean(u.updateAvailable);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🚀 ${esc(t("v39UpdCardTitle", "Software Updates & 1-Click Self-Update"))}</h2>
          <span class="badge ${avail ? "ok" : ""}">${avail ? `🆕 v${esc(u.latestVersion)}` : esc(t("v39UpdUpToDate", "Up to date"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v39-upd-check">🔍 ${esc(t("v39UpdCheckBtn", "Check Now"))}</button>
          ${avail ? `<button type="button" class="btn xs primary" id="v39-upd-open">⬆️ ${esc(t("v39UpdNowBtn", "Update Now"))}</button>` : ""}
          <button type="button" class="btn xs primary" id="v39-upd-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v39UpdCardHint", "Automatically checks GitHub Releases for new LAN NOC versions and shows a topbar badge. Supports 1-click Git pull & restart, silent Windows installer upgrades, or Watchtower / Portainer webhooks for Docker/Kubernetes."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v39-upd-auto" ${c.autoCheck !== false ? "checked" : ""} /><span>${esc(t("v39UpdAutoChk", "Show Topbar Badge When New Version Is Available"))}</span></label>
      <div class="v24-row">
        <input id="v39-upd-hook" type="text" placeholder="${esc(t("v39UpdHookPh", "Optional Watchtower / Portainer Update Webhook URL (Docker/K8s)"))}" value="${esc(c.webhookUrl || "")}" style="flex:1.4;min-width:200px" />
        <input id="v39-upd-tok" type="password" placeholder="${esc(c.hasToken ? t("v36GitTokenSavedPh", "Webhook Token (saved)") : t("v39UpdTokPh", "Webhook Bearer Token (optional)"))}" style="flex:1;min-width:150px" />
      </div>
      <div class="hint" id="v39-upd-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v39-upd-open")?.addEventListener("click", openUpdateModal);
    card.querySelector("#v39-upd-check")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-upd-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      await checkUpdates(true);
      const m2 = document.querySelector("#settings-v39-updater-card #v39-upd-msg");
      if (m2) m2.textContent = _updInfo?.updateAvailable
        ? `🆕 v${_updInfo.latestVersion} available!`
        : `✓ ${t("v39UpdUpToDate", "Up to date")} (v${_updInfo?.currentVersion || ""})`;
    });
    card.querySelector("#v39-upd-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-upd-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v39/update/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            autoCheck: Boolean(card.querySelector("#v39-upd-auto")?.checked),
            webhookUrl: card.querySelector("#v39-upd-hook")?.value?.trim() || "",
            webhookToken: card.querySelector("#v39-upd-tok")?.value?.trim() || "",
          }),
        });
        _updCfg = res.config || _updCfg;
        await checkUpdates(false);
        const m2 = document.querySelector("#settings-v39-updater-card #v39-upd-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  async function checkUpdates(force) {
    try {
      const [cfgRes, chkRes] = await Promise.all([
        fetchJson("/api/v39/update/config"),
        fetchJson(`/api/v39/update/check?force=${force ? "1" : "0"}`),
      ]);
      _updCfg = cfgRes.config || {};
      _updInfo = chkRes || {};
      if (_updCfg.autoCheck !== false) renderTopbarUpdatePill();
      else document.getElementById("v39-update-pill")?.remove();
      mountUpdaterSettingsCard();
    } catch (_) {}
  }

  async function loadConfigs() {
    try {
      const r = await fetchJson("/api/v39/status-page/config");
      _spCfg = r.config || {};
      mountLldpCard();
      mountStatusPageCard();
      mountUpdaterSettingsCard();
      loadConfigDiff("");
    } catch (_) {}
  }

  function refreshLanguage() {
    mountLldpCard();
    mountStatusPageCard();
    mountConfigDiffCard();
    mountUpdaterSettingsCard();
    renderTopbarUpdatePill();
    if (_kumaData) renderKumaStatsCard(_kumaData);
    if (_routingData) renderRoutingCard(_routingData);
    renderPortMatrixCard();
  }

  window.LanMapV39 = { refreshLanguage, refreshKumaStats, refreshRouting, refreshPortMatrix, checkUpdates, openUpdateModal };

  function boot() {
    loadConfigs();
    checkUpdates(false);
    refreshKumaStats();
    refreshRouting();
    document.getElementById("tab-settings")?.addEventListener("click", loadConfigs);
    document.getElementById("tab-stats")?.addEventListener("click", () => { refreshKumaStats(); refreshRouting(); });
    document.getElementById("tab-rack")?.addEventListener("click", refreshPortMatrix);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();;

/* === lannoc-v40.js === */
/* LAN NOC v4.0 — Smart Network Health Advisor & Attack Surface Grade,
 * Executive NOC Report, UPS/Power Outage Simulator, Split-DNS Studio,
 * Visual CIDR/VLAN Planner, Planned Maintenance Windows, MSP Asset Register,
 * and Self-Healing Automation Rules.
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function ensureCardVisibility(card) {
    if (!card) return;
    let cur = "hub";
    try { cur = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    if (cur !== "all" && cur !== card.dataset.v26Cat) card.classList.add("hidden");
  }

  let _advData = null;
  let _maintList = [];
  let _assetsData = null;
  let _healRules = [];

  function trAdvCat(cat) {
    const map = {
      "Security": ["v40CatSec", "Security"],
      "Availability": ["v40CatAvail", "Availability"],
      "Attack Surface": ["v40CatAttack", "Attack Surface"],
      "Resilience (SPOF)": ["v40CatSpof", "Resilience (SPOF)"],
      "IPAM": ["v40CatIpam", "IPAM"],
    };
    const p = map[cat];
    return p ? t(p[0], p[1]) : cat;
  }

  function trAdvTitle(title) {
    let s = String(title || "");
    const rules = [
      [/^Duplicate IP conflict:\s*/i, `${t("v40FindDupIp", "Duplicate IP conflict")}: `],
      [/^Potential SPOF:\s*/i, `${t("v40FindSpof", "Potential SPOF")}: `],
      [/^Unapproved device:\s*/i, `${t("v40FindUnapp", "Unapproved device")}: `],
      [/^Critical device offline:\s*/i, `${t("v40FindCritOff", "Critical device offline")}: `],
      [/^Risky port\s+/i, `${t("v40FindRiskyPort", "Risky port")} `],
    ];
    for (const [rx, rep] of rules) {
      if (rx.test(s)) { s = s.replace(rx, rep); break; }
    }
    s = s.replace(/\((\d+)\s+links\)/i, `($1 ${t("v40FindLinks", "links")})`);
    return s;
  }

  // ── 1, 3, 5, 6. Smart Health Advisor + Attack Surface + Exec Report + Power Sim (Audit) ─
  function renderAdvisorCard(d) {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v40-advisor-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v40-advisor-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const score = d?.score ?? 100;
    const grade = d?.grade || "A+";
    const gCol = score >= 85 ? "#22c55e" : score >= 65 ? "#f59e0b" : "#ef4444";
    const finds = (d?.findings || []).slice(0, 8).map((f) => {
      const sc = f.severity === "high" ? "#ef4444" : f.severity === "warn" ? "#f59e0b" : "#38bdf8";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
          <span class="badge" style="color:${sc};border-color:${sc};font-size:10px">${esc(trAdvCat(f.category))}</span>
          <b>${esc(trAdvTitle(f.title))}</b>
        </span>
        ${f.nodeId ? `<button type="button" class="btn xs v40-jump" data-nid="${esc(f.nodeId)}">🎯</button>` : ""}
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h3>🧠 ${esc(t("v40AdvisorTitle", "Smart Health Advisor & Attack Surface"))}</h3>
          <span class="badge" style="color:${gCol};border-color:${gCol};font-weight:700">${esc(grade)} (${score}/100)</span>
        </div>
        <div style="display:flex;gap:5px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v40-power-sim-btn">⚡ ${esc(t("v40PowerSimBtn", "Power Sim"))}</button>
          <a href="/api/v40/exec-report" target="_blank" rel="noopener" class="btn xs primary" style="text-decoration:none">📄 ${esc(t("v40ExecRepBtn", "Exec Report"))}</a>
          <button type="button" class="btn xs" id="v40-open-rep-center" title="${esc(t("v43RepCenterTitle", "Unified Report & Export Center"))}">⚙️</button>
        </div>
      </div>
      ${finds || `<div class="hint">✅ ${esc(t("v40AdvisorClean", "No critical security, SPOF, or availability findings!"))}</div>`}
    `;
    card.querySelector("#v40-power-sim-btn")?.addEventListener("click", openPowerSimModal);
    card.querySelector("#v40-open-rep-center")?.addEventListener("click", () => {
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        window._openSettingsCategory?.("backups");
        setTimeout(() => document.getElementById("v43-report-center")?.scrollIntoView({ behavior: "smooth", block: "center" }), 180);
      }, 80);
    });
    card.querySelectorAll(".v40-jump").forEach((b) => {
      b.addEventListener("click", () => {
        document.getElementById("tab-map")?.click();
        setTimeout(() => { window.selectNodeById?.(b.dataset.nid) || window.LanMapApp?.focusNode?.(b.dataset.nid); }, 80);
      });
    });
  }

  async function openPowerSimModal() {
    let modal = document.getElementById("v40-power-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v40-power-modal";
      modal.className = "modal-backdrop";
      document.body.appendChild(modal);
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("open"); });
    }
    const runSim = async (wh) => {
      const d = await fetchJson(`/api/v40/power-sim?wh=${encodeURIComponent(wh)}`);
      modal.innerHTML = `
        <div class="modal-card" style="max-width:520px;width:94%">
          <div class="modal-head">
            <h3>⚡ ${esc(t("v40PowerSimTitle", "UPS / Power Outage Simulator"))}</h3>
            <button type="button" class="btn xs" id="v40-pm-close">✕</button>
          </div>
          <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
            <div class="v24-row">
              <span class="hint">${esc(t("v40UpsCapLbl", "UPS Battery Capacity (Wh):"))}</span>
              <input id="v40-pm-wh" type="number" min="50" max="20000" value="${esc(d.batteryWh)}" style="width:95px" />
              <button type="button" class="btn xs primary" id="v40-pm-run">⚡ ${esc(t("v40PowerSimRun", "Simulate"))}</button>
            </div>
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;text-align:center">
              <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))"><div class="hint">${esc(t("v40UpsLoadLbl", "UPS Load"))}</div><b>${d.protectedLoadW} W</b></div>
              <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))"><div class="hint">${esc(t("v40UpsRtLbl", "Est. Runtime"))}</div><b style="color:#22c55e">${d.estRuntimeMin} min</b></div>
              <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))"><div class="hint">${esc(t("v40UpsSurvLbl", "Survives / Dark"))}</div><b>${d.protectedCount} / ${d.unprotectedCount}</b></div>
            </div>
            <div class="hint">🟢 <b>${esc(t("v40UpsStaysOn", "Stays Online (UPS)"))}:</b> ${(d.protected || []).slice(0, 12).map((x) => `${esc(x.label)} (${x.watts}W)`).join(", ") || "—"}</div>
            <div class="hint">⚫ <b>${esc(t("v40UpsGoesDark", "Goes Dark"))}:</b> ${(d.unprotected || []).slice(0, 12).map((x) => esc(x.label)).join(", ") || "—"}</div>
          </div>
        </div>
      `;
      modal.querySelector("#v40-pm-close")?.addEventListener("click", () => modal.classList.remove("open"));
      modal.querySelector("#v40-pm-run")?.addEventListener("click", () => runSim(Number(modal.querySelector("#v40-pm-wh")?.value || 450)));
      modal.classList.add("open");
    };
    try { await runSim(450); } catch (_) {}
  }

  // ── 7. Split-DNS & Resolver Diagnostics Studio (Stats Card) ───────────────
  function mountDnsStudioCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v40-dns-studio-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v40-dns-studio-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🔎 ${esc(t("v40DnsTitle", "Split-DNS & Resolver Diagnostics"))}</h3>
      </div>
      <div class="v24-row">
        <input id="v40-dns-dom" type="text" placeholder="example.com or internal.lan" style="flex:1;min-width:160px" />
        <button type="button" class="btn xs primary" id="v40-dns-go">🔎 ${esc(t("v40DnsCheckBtn", "Compare"))}</button>
      </div>
      <div id="v40-dns-out" class="hint" style="margin-top:6px">${esc(t("v40DnsHint", "Compare Local DNS vs. 1.1.1.1 & 8.8.8.8 side-by-side to spot split-DNS or ad-blocker sinkholes."))}</div>
    `;
    const run = async () => {
      const dom = card.querySelector("#v40-dns-dom")?.value?.trim();
      const out = card.querySelector("#v40-dns-out");
      if (!dom || !out) return;
      out.textContent = t("v24Loading", "Loading…");
      try {
        const r = await fetchJson("/api/v40/dns-studio", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ domain: dom }) });
        const tags = [];
        if (r.sinkholed) tags.push(`<span class="badge warn">🛡️ Sinkholed</span>`);
        if (r.splitDns) tags.push(`<span class="badge ok">🔀 Split-DNS</span>`);
        out.innerHTML = `
          <div style="margin-bottom:4px">${tags.join(" ")}</div>
          <div style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
            <div><b>Local:</b> <code>${esc((r.local || []).join(", ") || "NXDOMAIN")}</code></div>
            <div><b>1.1.1.1:</b> <code>${esc((r.cloudflare || []).join(", ") || "NXDOMAIN")}</code></div>
            <div><b>8.8.8.8:</b> <code>${esc((r.google || []).join(", ") || "NXDOMAIN")}</code></div>
          </div>
        `;
      } catch (e) {
        out.textContent = "❌ " + trMsg(e.message);
      }
    };
    card.querySelector("#v40-dns-go")?.addEventListener("click", run);
    card.querySelector("#v40-dns-dom")?.addEventListener("keydown", (e) => { if (e.key === "Enter") run(); });
  }

  // ── 2. Visual CIDR / VLAN Subnet Planner (IPAM Tab) ───────────────────────
  function mountCidrPlannerCard() {
    const view = document.getElementById("ipam-view");
    if (!view) return;
    let card = document.getElementById("v40-cidr-planner-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v40-cidr-planner-card";
      card.className = "settings-card";
      card.style.cssText = "max-width:1240px;margin:14px auto 0;box-sizing:border-box";
      view.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📐 ${esc(t("v40CidrTitle", "Visual CIDR / VLAN Subnet Planner"))}</h2>
      </div>
      <div class="v24-row">
        <input id="v40-cidr-net" type="text" placeholder="10.10.0.0/22" value="10.10.0.0/22" style="width:160px" />
        <select id="v40-cidr-pfx" style="width:110px">
          <option value="24" selected>/24 (254)</option>
          <option value="25">/25 (126)</option>
          <option value="26">/26 (62)</option>
          <option value="27">/27 (30)</option>
          <option value="28">/28 (14)</option>
        </select>
        <button type="button" class="btn xs primary" id="v40-cidr-go">📐 ${esc(t("v40CidrSplitBtn", "Split Subnets"))}</button>
      </div>
      <div id="v40-cidr-out" class="hint" style="margin-top:8px"></div>
    `;
    card.querySelector("#v40-cidr-go")?.addEventListener("click", async () => {
      const out = card.querySelector("#v40-cidr-out");
      if (!out) return;
      out.textContent = t("v24Loading", "Loading…");
      try {
        const r = await fetchJson("/api/v40/cidr/plan", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            supernet: card.querySelector("#v40-cidr-net")?.value?.trim() || "10.10.0.0/22",
            newPrefix: Number(card.querySelector("#v40-cidr-pfx")?.value || 24),
          }),
        });
        const rows = (r.subnets || []).map((s) =>
          `<tr><td>VLAN ${s.vlanSuggest}</td><td><code>${esc(s.cidr)}</code></td><td><code>${esc(s.gateway)}</code></td><td><code>${esc(s.dhcpRange)}</code></td><td>${s.usable}</td></tr>`
        ).join("");
        out.innerHTML = `<table class="v24-table"><thead><tr><th>VLAN</th><th>CIDR</th><th>Gateway</th><th>DHCP Pool</th><th>Hosts</th></tr></thead><tbody>${rows}</tbody></table>`;
      } catch (e) {
        out.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 4. Planned Maintenance Windows Card (Backups / Alerts Bubble) ─────────
  function mountMaintenanceCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v40-maint-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v40-maint-card";
      card.dataset.v26Cat = "backups";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const rows = (_maintList || []).map((w) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span><b>${esc(w.target)}</b> · ${esc(w.reason)} <span class="hint">(${esc(w.start || "now")} → ${esc(w.end || "open")})</span></span>
        <button type="button" class="btn xs danger v40-m-del" data-id="${esc(w.id)}">✕</button>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🗓️ ${esc(t("v40MaintTitle", "Planned Maintenance Windows"))}</h2>
          <span class="badge ${_maintList.length ? "ok" : ""}">${_maintList.length} ${esc(t("v40MaintActiveLbl", "scheduled"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v40-m-add">＋ ${esc(t("v40MaintAddBtn", "Schedule"))}</button>
      </div>
      <p class="hint">${esc(t("v40MaintHint", "Schedule maintenance per device or room so planned reboots suppress outage webhooks and don't penalize 30-day SLA uptime."))}</p>
      <div class="v24-row">
        <input id="v40-m-tgt" type="text" placeholder="${esc(t("v40MaintTgtPh", "Device or Room name"))}" style="flex:1;min-width:140px" />
        <input id="v40-m-rsn" type="text" placeholder="${esc(t("v40MaintRsnPh", "Reason (e.g. Firmware upgrade)"))}" style="flex:1.2;min-width:160px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v40-m-start" type="datetime-local" style="flex:1" />
        <input id="v40-m-end" type="datetime-local" style="flex:1" />
      </div>
      ${rows ? `<div style="margin-top:8px;display:flex;flex-direction:column;gap:4px">${rows}</div>` : ""}
    `;
    card.querySelector("#v40-m-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v40/maintenance", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            target: card.querySelector("#v40-m-tgt")?.value?.trim() || "",
            reason: card.querySelector("#v40-m-rsn")?.value?.trim() || "Planned maintenance",
            start: card.querySelector("#v40-m-start")?.value || "",
            end: card.querySelector("#v40-m-end")?.value || "",
          }),
        });
        _maintList = res.windows || [];
        mountMaintenanceCard();
      } catch (_) {}
    });
    card.querySelectorAll(".v40-m-del").forEach((b) => {
      b.addEventListener("click", async () => {
        const res = await fetchJson("/api/v40/maintenance/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
        _maintList = res.windows || [];
        mountMaintenanceCard();
      });
    });
  }

  // ── 8. MSP Hardware Asset Register Card (Servers Bubble) ──────────────────
  function mountAssetsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v40-assets-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v40-assets-card";
      card.dataset.v26Cat = "rmm";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const list = _assetsData?.assets || [];
    const totalCost = _assetsData?.totalCost || 0;
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>📋 ${esc(t("v40AssetsTitle", "MSP Hardware Asset Register"))}</h2>
          <span class="badge ${totalCost > 0 ? "ok" : ""}">€${totalCost.toFixed(0)}</span>
        </div>
        <div style="display:flex;gap:6px">
          <a href="/api/v40/assets.csv" class="btn xs" style="text-decoration:none">⬇ Assets CSV</a>
          <button type="button" class="btn xs primary" id="v40-as-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v40AssetsHint", "Track serial numbers, purchase dates, warranty end dates, and replacement cost per device with 1-click CSV export."))}</p>
      <div class="v24-row">
        <select id="v40-as-node" style="flex:1.2;min-width:160px">
          ${list.map((a) => `<option value="${esc(a.id)}">${esc(a.label)}${a.serial ? ` (${esc(a.serial)})` : ""}</option>`).join("")}
        </select>
        <input id="v40-as-ser" type="text" placeholder="${esc(t("v40AssetsSerPh", "Serial Number"))}" style="flex:1;min-width:130px" />
        <input id="v40-as-cost" type="number" min="0" step="1" placeholder="EUR" style="width:88px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v40-as-pdate" type="date" title="Purchase Date" style="flex:1" />
        <input id="v40-as-wdate" type="date" title="Warranty End" style="flex:1" />
      </div>
      <div class="hint" id="v40-as-msg" style="margin-top:6px"></div>
    `;
    const fillSelected = () => {
      const nid = card.querySelector("#v40-as-node")?.value;
      const a = list.find((x) => x.id === nid);
      if (!a) return;
      card.querySelector("#v40-as-ser").value = a.serial || "";
      card.querySelector("#v40-as-cost").value = a.cost || "";
      card.querySelector("#v40-as-pdate").value = a.purchaseDate || "";
      card.querySelector("#v40-as-wdate").value = a.warrantyEnd || "";
    };
    card.querySelector("#v40-as-node")?.addEventListener("change", fillSelected);
    fillSelected();
    card.querySelector("#v40-as-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v40-as-msg");
      try {
        await fetchJson("/api/v40/assets/save", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            nodeId: card.querySelector("#v40-as-node")?.value,
            serial: card.querySelector("#v40-as-ser")?.value?.trim() || "",
            cost: Number(card.querySelector("#v40-as-cost")?.value || 0),
            purchaseDate: card.querySelector("#v40-as-pdate")?.value || "",
            warrantyEnd: card.querySelector("#v40-as-wdate")?.value || "",
          }),
        });
        _assetsData = await fetchJson("/api/v40/assets");
        mountAssetsCard();
        const m2 = document.querySelector("#settings-v40-assets-card #v40-as-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 9. Self-Healing Automation Rules Card (Automation Bubble) ─────────────
  function mountSelfHealCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v40-selfheal-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v40-selfheal-card";
      card.dataset.v26Cat = "automation";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const activeCnt = (_healRules || []).filter((r) => r.enabled).length;
    const rows = (_healRules || []).map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span>If <b>${esc(r.target)}</b> offline &gt; ${r.offlineMin}m → <code>${esc(r.action)}</code> ${esc(r.actionTarget || "")}${r.lastRun ? ` <span class="hint">(${esc((window.LanMapI18n?.formatTs?.(r.lastRun) ?? r.lastRun.slice(0, 16).replace("T", " ")))})</span>` : ""}</span>
        <span style="display:flex;gap:4px">
          <button type="button" class="btn xs v40-sh-run" data-id="${esc(r.id)}" title="Run / Test now">▶</button>
          <button type="button" class="btn xs danger v40-sh-del" data-id="${esc(r.id)}">✕</button>
        </span>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🤖 ${esc(t("v40HealTitle", "Self-Healing Automation Rules"))}</h2>
          <span class="badge ${activeCnt > 0 ? "ok" : ""}">${activeCnt} ${esc(t("v37TotpOn", "Enabled"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v40-sh-add">＋ ${esc(t("v40HealAddBtn", "Add Rule"))}</button>
      </div>
      <p class="hint">${esc(t("v40HealHint", "Automatically recover offline devices via Ansible Playbook, Semaphore/AWX template, Smart Plug power-cycle, Docker restart, Proxmox VM reboot, or routed alert."))}</p>
      <div class="v24-row">
        <input id="v40-sh-tgt" type="text" placeholder="${esc(t("v40HealTgtPh", "Monitored device (e.g. Fiber ONT)"))}" style="flex:1.1;min-width:150px" />
        <input id="v40-sh-min" type="number" min="1" max="120" value="2" title="Minutes offline" style="width:66px" />
        <select id="v40-sh-act" style="width:195px">
          <option value="ansible_playbook">📜 Ansible Playbook</option>
          <option value="ansible_semaphore">🚀 Semaphore / AWX Template</option>
          <option value="power_cycle">🔌 Smart Plug Cycle</option>
          <option value="docker_restart">🐳 Docker Restart</option>
          <option value="proxmox_reboot">🖥️ Proxmox Reboot</option>
          <option value="alert">📣 Routed Alert</option>
        </select>
        <input id="v40-sh-atgt" type="text" placeholder="${esc(t("v40HealActTgtPh", "Playbook.yml / Template ID / Plug / Container"))}" style="flex:1;min-width:150px" />
      </div>
      ${rows ? `<div style="margin-top:8px;display:flex;flex-direction:column;gap:4px">${rows}</div>` : ""}
      <div class="hint" id="v40-sh-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v40-sh-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v40/self-heal", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            target: card.querySelector("#v40-sh-tgt")?.value?.trim() || "",
            offlineMin: Number(card.querySelector("#v40-sh-min")?.value || 2),
            action: card.querySelector("#v40-sh-act")?.value || "ansible_playbook",
            actionTarget: card.querySelector("#v40-sh-atgt")?.value?.trim() || "",
          }),
        });
        _healRules = res.rules || [];
        mountSelfHealCard();
      } catch (e) {
        const m = card.querySelector("#v40-sh-msg");
        if (m) m.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelectorAll(".v40-sh-run").forEach((b) => {
      b.addEventListener("click", async () => {
        const m = card.querySelector("#v40-sh-msg");
        if (m) m.textContent = t("v24Loading", "Loading…");
        try {
          const res = await fetchJson("/api/v40/self-heal/run", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
          _healRules = res.rules || _healRules;
          mountSelfHealCard();
          const m2 = document.querySelector("#settings-v40-selfheal-card #v40-sh-msg");
          if (m2) m2.textContent = "✅ " + (res.message || "Triggered");
        } catch (e) {
          if (m) m.textContent = "❌ " + trMsg(e.message);
        }
      });
    });
    card.querySelectorAll(".v40-sh-del").forEach((b) => {
      b.addEventListener("click", async () => {
        const res = await fetchJson("/api/v40/self-heal/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
        _healRules = res.rules || [];
        mountSelfHealCard();
      });
    });
  }

  async function refreshAdvisor() {
    try {
      _advData = await fetchJson("/api/v40/advisor");
      renderAdvisorCard(_advData);
    } catch (_) {}
  }

  async function loadSettingsCards() {
    try {
      const [m, a, h] = await Promise.all([
        fetchJson("/api/v40/maintenance"),
        fetchJson("/api/v40/assets"),
        fetchJson("/api/v40/self-heal"),
      ]);
      _maintList = m.windows || [];
      _assetsData = a || {};
      _healRules = h.rules || [];
      mountMaintenanceCard();
      mountAssetsCard();
      mountSelfHealCard();
    } catch (_) {}
  }

  function refreshLanguage() {
    if (_advData) renderAdvisorCard(_advData);
    mountDnsStudioCard();
    mountCidrPlannerCard();
    mountMaintenanceCard();
    mountAssetsCard();
    mountSelfHealCard();
  }

  window.LanMapV40 = { refreshLanguage, refreshAdvisor, openPowerSimModal };

  function boot() {
    refreshAdvisor();
    mountDnsStudioCard();
    loadSettingsCards();
    document.getElementById("tab-stats")?.addEventListener("click", () => { refreshAdvisor(); mountDnsStudioCard(); });
    document.getElementById("tab-ipam")?.addEventListener("click", mountCidrPlannerCard);
    document.getElementById("tab-settings")?.addEventListener("click", loadSettingsCards);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();;
