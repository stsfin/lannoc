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
})();
