/* Z9 Control Center — Rack designer: 10" and 19" racks with their devices, power, cost and the two power feeds. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, errorFrom, fetchJson, serverText, toast } = window.LanMapCore;

  let rackCabinets = [];
  let activeCabIdx = 0;
  let rackSideFilter = "all";  // "all" | "front" | "rear"
  let rackSimFail = "none";    // "none" | "pdu-a" | "pdu-b"
  let rackLoaded = false;      // before that nothing may be saved: it would replace the real racks
  let rackLoadError = "";

  const renderRackSubTabs = () => window.LanMapRackTabs.render(rackCabinets[activeCabIdx]?.slots || []);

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
        rackCabinets = (await fetchJson("/api/v24/racks")).cabinets;
        rackLoaded = true;
      } catch (err) {
        rackLoadError = trMsg(err.message || err);
        if (!rackLoaded) {
          host.innerHTML = `<div class="hint">⚠ ${esc(rackLoadError)}</div>`;
          renderRackSubTabs();  // hides the designer when its tab is not the chosen one
          return;
        }
      }
    }
    if (activeCabIdx >= rackCabinets.length) activeCabIdx = 0;
    renderRackDesigner(host);
    renderRackSubTabs();
  }

  function renderRackDesigner(host) {
    if (!host || !rackLoaded) return;
    const cab = rackCabinets[activeCabIdx] || rackCabinets[0];
    if (cab.kwhPrice === undefined || cab.kwhPrice === null) cab.kwhPrice = 0.15;
    if (!cab.currency) cab.currency = window.LanMapCurrency?.symbol || "€";

    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    const nodeById = new Map(nodes.map((n) => [n.id, n]));
    const allSlots = cab.slots || [];
    const visibleSlots = rackSideFilter === "all" ? allSlots : allSlots.filter((s) => (s.side || "front") === rackSideFilter);

    const totalWatts = allSlots.reduce((acc, s) => acc + (Number(s.watts) || 0), 0);
    const totalBtu = Math.round(totalWatts * 3.412);
    const monthlyKwh = (totalWatts * 24 * 30.44) / 1000;
    const kwhPrice = Math.max(0, Number(cab.kwhPrice) || 0);
    const cur = cab.currency || window.LanMapCurrency?.symbol || "€";
    const monthlyCost = monthlyKwh * kwhPrice;
    const yearlyCost = monthlyCost * 12;

    // v5.2 Dual-PSU & UPS A/B Power Bus Redundancy calculations
    const per = (unit) => {  // the browser knows the word in every language
      try { return esc(new Intl.DisplayNames(window.LanMapI18n?.getLang?.() || document.documentElement.lang || "en", { type: "dateTimeField", style: "narrow" }).of(unit)); } catch (_) { return unit; }
    };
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
      for (let u = s.startU; u < s.startU + s.heightU; u++) usedU.add(u);
    });
    const topU = Math.max(0, ...usedU);  // a smaller rack would push the devices above its end down
    let freeU = 1;
    while (freeU < cab.totalU && usedU.has(freeU)) freeU++;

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
                <span class="v24-rack-led ${ledCls}" title="${ledCls === "none" ? "" : esc(ledCls === "up" ? t("onlineWord", "online") : t("offlineWord", "offline"))}"></span>
                ${labelHtml}
                <small style="opacity:0.82;white-space:nowrap">(${metaTxt})</small>
                ${simTag}
              </div>
              <div style="display:flex;align-items:center;gap:4px;flex-shrink:0">
                <button type="button" class="btn xs" data-cycle-psu="${esc(s.id)}" title="${esc(t("v52PsuCycleTip", "Click to cycle PDU-A / PDU-B / Dual-PSU (A+B)"))}" style="font-size:10px;padding:1px 7px;font-weight:700;background:${isDual ? "rgba(22,163,74,.32)" : (pa === "pdu-b" ? "rgba(167,139,250,.28)" : "rgba(56,189,248,.24)")};border-color:${isDual ? "var(--green)" : (pa === "pdu-b" ? "var(--purple)" : "var(--accent)")}">${psuBadgeTxt}</button>
                <button type="button" class="btn xs" data-rm-slot="${esc(s.id)}" title="${esc(t("v27RackRemoveSlot", "Remove"))}">✕</button>
              </div>
            </div>`;
          }).join("");
          rowsHtml += `<div class="v24-rack-u" data-drop-u="${u}" data-drop-side="${sideName}" style="min-height:${maxH * 32}px">
            <div class="v24-rack-u-num" data-pick-u="${u}" data-pick-side="${sideName}" style="cursor:pointer" title="${esc(t("v27RackClickEmptyU", "Click to select U slot"))}">U${u}</div>
            <div style="display:flex;gap:3px;align-items:stretch;min-width:0;padding:0 2px">${slotsHtml}</div>
            <div class="v24-rack-rail-r" data-pick-u="${u}" data-pick-side="${sideName}" style="cursor:pointer" title="${esc(t("v27RackClickEmptyU", "Click to select U slot"))}">+</div>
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
            ${[...new Set([4, 6, 8, 10, 12, 18, 24, 42, cab.totalU])].sort((a, b) => a - b).map((u) => `<option value="${u}"${cab.totalU === u ? " selected" : ""}${u < topU ? " disabled" : ""}>${u}U</option>`).join("")}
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
          <span class="val">${monthlyKwh.toFixed(1)} kWh</span>
        </div>
        <div class="v24-power-stat">
          <span class="lbl">💶 ${esc(t("v27PowerEstCost", "Est. Electricity Cost"))}</span>
          <span class="val">${esc(cur)}${monthlyCost.toFixed(2)}/${per("month")} <small style="color:var(--muted);font-weight:500">(${esc(cur)}${yearlyCost.toFixed(0)}/${per("year")})</small></span>
        </div>
        <div class="v24-power-stat">
          <span class="lbl">🏷 ${esc(t("v27PowerRateLbl", "Electricity Rate"))} (${esc(cur)}/kWh)</span>
          <div style="display:flex;gap:4px;align-items:center">
            <input id="v24-rack-kwh" type="number" min="0" step="0.01" value="${kwhPrice}" style="width:74px" />
            <span class="hint" style="font-size:11px">${usedU.size}/${cab.totalU}U</span>
          </div>
        </div>
      </div>
      <div class="v24-power-bar" style="margin-top:-2px;background:var(--panel2);border:1px solid ${rackSimFail !== "none" ? "#ef4444" : "var(--border,#334155)"};border-radius:10px;padding:8px 12px;align-items:center">
        <div class="v24-power-stat">
          <span class="lbl">🔌 ${esc(t("v52PduALbl", "PDU-A (UPS 1)"))}</span>
          <span class="val" style="color:${rackSimFail === "pdu-a" ? "var(--red)" : "var(--accent)"}">${rackSimFail === "pdu-a" ? esc(t("v52Offline0W", "OFFLINE (0 W)")) : `${busAW.toFixed(1)} W`}</span>
        </div>
        <div class="v24-power-stat">
          <span class="lbl">🔌 ${esc(t("v52PduBLbl", "PDU-B (UPS 2)"))}</span>
          <span class="val" style="color:${rackSimFail === "pdu-b" ? "var(--red)" : "var(--purple)"}">${rackSimFail === "pdu-b" ? esc(t("v52Offline0W", "OFFLINE (0 W)")) : `${busBW.toFixed(1)} W`}</span>
        </div>
        <div class="v24-power-stat">
          <span class="lbl">🛡️ ${esc(t("v52RedundLbl", "A/B Redundancy"))}</span>
          <span class="val" style="font-size:12.5px"><span style="color:var(--green)">${dualCnt} A+B</span> · <span style="color:${spofCnt ? "var(--amber)" : "var(--green)"}">${spofCnt} SPOF</span>${rackSimFail !== "none" ? ` · <span style="color:var(--red)">${downCnt} DOWN</span>` : ""}</span>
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
          ${nodes.map((n) => `<option value="${esc(n.id)}">${n.online ? "🟢" : n.online === false ? "🔴" : "⚪"} ${esc(n.label || n.id)}</option>`).join("")}
        </select>
        <input id="v24-slot-label" type="text" placeholder="${esc(t("v24RackLabelPh", "Device label"))}" style="width:140px" />
        <label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;color:var(--muted)" title="${esc(t("v24StartU", "Start U"))}"><span style="font-weight:600">U</span><input id="v24-slot-u" type="number" min="1" max="${cab.totalU}" value="${freeU}" style="width:52px" /></label>
        <select id="v24-slot-h" class="btn xs"><option value="1">1U</option><option value="2">2U</option><option value="3">3U</option><option value="4">4U</option></select>
        <select id="v24-slot-side" class="btn xs"><option value="front">${esc(t("v24FrontOpt", "Front"))}</option><option value="rear">${esc(t("v24RearOpt", "Rear"))}</option></select>
        <label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;color:var(--muted)" title="${esc(t("v53PowerDrawTip", "Power draw (Watts)"))}"><span style="font-weight:600">${esc(t("v53PowerLbl", "Power"))}</span><input id="v24-slot-w" type="number" min="0" step="1" placeholder="15" style="width:58px" /><span style="font-weight:600">W</span></label>
        <label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;color:var(--muted)" title="${esc(t("v52DualPsuTip", "Dual Power Supply (PDU-A + PDU-B failover)"))}"><span style="font-weight:600">${esc(t("v53FeedLbl", "Power Feed"))}:</span>
          <select id="v24-slot-feed" class="btn xs">
            <option value="pdu-a">${esc(t("v53FeedA", "Single — PDU-A (UPS 1)"))}</option>
            <option value="pdu-b">${esc(t("v53FeedB", "Single — PDU-B (UPS 2)"))}</option>
            <option value="dual">${esc(t("v53FeedDual", "Dual-PSU — A+B (Redundant)"))}</option>
          </select>
        </label>
        <input id="v24-slot-color" type="color" value="#1e40af" style="width:30px;height:26px;padding:1px;cursor:pointer" />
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
        currency: cab.currency || window.LanMapCurrency?.symbol || "€",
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
    host.querySelector("#v24-rack-guide")?.addEventListener("click", window.LanMapRackGuide.open);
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
          window.selectNodeById(nid);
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
          if (msg) msg.textContent = `⚠ ${j.error ? trMsg(j.error) : t("rackHaNone", "Home Assistant has no power sensors.")}`;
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
          ? `⚡ ${serverText("rackHaSynced", "Power taken from Home Assistant for {n} of {total} devices. Press Save to keep it.", { n: matched, total: (cab.slots || []).length })}`
          : `⚡ ${serverText("rackHaNoMatch", "None of the {n} power sensors in Home Assistant has the name of a device in this rack: {names}", { n: j.sensors.length, names: j.sensors.slice(0, 4).map((x) => x.name).join(", ") })}`;
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
    host.querySelector("#v24-rack-save")?.addEventListener("click", async () => {
      const msg = host.querySelector("#v24-rack-msg");
      try {
        const resp = await fetch("/api/v24/racks", { method: "POST", headers: authHeaders(), body: JSON.stringify({ cabinets: rackCabinets }) });
        const j = await resp.json();
        if (!resp.ok || !j.ok) throw errorFrom(j, resp.status);
        rackCabinets = j.cabinets;
        renderRackDesigner(host);  // its buttons still changed the racks from before the save
        renderRackSubTabs();
        const done = host.querySelector("#v24-rack-msg");
        if (done) done.textContent = t("v24SavedOk", "✓ Saved.");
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
    if (!rackLoaded) {
      toast(`⚠ ${rackLoadError || t("v24Loading", "Loading…")}`, "err");
      return false;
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
      watts: 0,  // unknown until the user or Home Assistant gives it
      color: colors[cab.slots.length % colors.length],
    });
    const host = document.getElementById("v24-rack-designer");
    if (host) renderRackDesigner(host);
    renderRackSubTabs();
    // "✓ In Rack" was only true until the next reload unless Save was pressed in the designer
    fetchJson("/api/v24/racks", { method: "POST", headers: authHeaders(), body: JSON.stringify({ cabinets: rackCabinets }) })
      .then((j) => {
        rackCabinets = j.cabinets;
        if (host) renderRackDesigner(host);
      })
      .catch((e) => {
        cab.slots = cab.slots.filter((s) => s.nodeId !== nodeId);
        if (host) renderRackDesigner(host);
        renderRackSubTabs();
        window.LanMapRack?.render?.();
        toast(e.message, "err");
      });
    return true;
  }

  function onRackTabOpen() {
    mountRackDesigner(false);
  }

  window.LanMapRackDesigner = { onRackTabOpen, quickAddNodeToRack, isNodeInRack };

  function boot() {
    mountRackDesigner();
    window.addEventListener("lanmap:signed-in", () => {
      if (!rackLoaded) mountRackDesigner().then(() => window.LanMapRack?.render?.());
    });
    window.addEventListener("lanmap:langchange", () => {
      renderRackDesigner(document.getElementById("v24-rack-designer"));
      renderRackSubTabs();
    });
  }

  (() => {
    const item = { key: "rack", titleKey: "v90HelpTRack", titleFallback: "Rack", bullets: [["v54HelpRack1", "Drag devices into U-slots and choose Single PDU-A, Single PDU-B, or Dual-PSU A+B power feeds."], ["v54HelpRack2", "Simulate UPS-A or UPS-B failure to highlight single-corded SPOFs in your cabinets."]] };
    if (window.LanMapHelp?.registerTopic) window.LanMapHelp.registerTopic(item.key, item.titleKey, item.titleFallback, item.bullets);
    else (window.__LanMapHelpQueue = window.__LanMapHelpQueue || []).push(item);
  })();

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 150));
  else setTimeout(boot, 150);
})();
