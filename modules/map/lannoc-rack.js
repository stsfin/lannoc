/* LAN Map — Full Rack & Switch Front-Panel Faceplate View
 * Exposes window.LanMapRack and integrates with window.LanMapApp.
 * Draws a 1U switch front-panel faceplate with live port LEDs (link up, alerting, off),
 * per-port PoE watts, and live VLAN / Label / PoE / Bounce PoE controls for managed switches.
 */
(() => {
  "use strict";

  let app = null;
  let managedMap = {};
  let capsLoadedAt = 0;
  const byId = (id) => document.getElementById(id);

  function esc(s) {
    if (s === null || s === undefined) return "";
    if (app && typeof app.escapeHtml === "function") return app.escapeHtml(String(s));
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function ensureFaceplateStyles() {
    if (document.getElementById("z9-faceplate-css")) return;
    const st = document.createElement("style");
    st.id = "z9-faceplate-css";
    st.textContent = `
      .z9-fp-chassis{position:relative;display:flex;align-items:stretch;background:linear-gradient(180deg,#161e2e 0%,#0d1320 100%);border:1px solid rgba(148,163,184,.28);border-radius:8px;overflow:hidden;box-shadow:inset 0 1px 0 rgba(255,255,255,.06)}
      .z9-fp-ear{width:14px;flex:0 0 14px;background:linear-gradient(180deg,#273247,#171f2e);border-right:1px solid rgba(148,163,184,.2);display:flex;flex-direction:column;justify-content:space-around;align-items:center;padding:6px 0}
      .z9-fp-ear.right{border-right:none;border-left:1px solid rgba(148,163,184,.2)}
      .z9-fp-hole{width:6px;height:6px;border-radius:50%;background:#060b16;border:1px solid rgba(148,163,184,.35)}
      .z9-fp-body{flex:1;min-width:0;padding:8px 10px}
      .z9-fp-ports{display:grid;grid-template-columns:repeat(auto-fill,minmax(88px,1fr));gap:6px}
      .z9-fp-port{position:relative;display:flex;flex-direction:column;gap:3px;padding:6px 7px;border-radius:6px;background:#0a0f1c;border:1px solid rgba(148,163,184,.22);color:var(--text,#e2e8f0);text-align:left;cursor:pointer;transition:border-color .15s,transform .1s}
      .z9-fp-port:hover{border-color:#38bdf8;transform:translateY(-1px)}
      .z9-fp-port.is-sfp{background:#11182b;border-style:dashed}
      .z9-fp-port.is-alert{border-color:rgba(239,68,68,.75);box-shadow:0 0 0 1px rgba(239,68,68,.25)}
      .z9-fp-top{display:flex;align-items:center;gap:5px;font-size:10.5px;font-weight:700}
      .z9-fp-led{width:8px;height:8px;border-radius:50%;flex:0 0 8px}
      .z9-fp-led.up{background:#22c55e;box-shadow:0 0 6px #22c55e}
      .z9-fp-led.fast{background:#fbbf24;box-shadow:0 0 6px #fbbf24}
      .z9-fp-led.mid{background:#38bdf8;box-shadow:0 0 6px #38bdf8}
      .z9-fp-led.alert{background:#ef4444;box-shadow:0 0 7px #ef4444;animation:z9FpPulse 1.3s ease-in-out infinite}
      .z9-fp-led.off{background:#334155}
      @keyframes z9FpPulse{0%,100%{opacity:1}50%{opacity:.35}}
      .z9-fp-poe{font-size:9.5px;font-family:ui-monospace,monospace;color:#fb923c;font-weight:600;margin-left:auto}
      .z9-fp-lbl{font-size:10.5px;color:#cbd5e1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .z9-fp-sub{display:flex;align-items:center;justify-content:space-between;gap:4px;font-size:9.5px;color:#94a3b8}
    `;
    document.head.appendChild(st);
  }

  function refreshCapabilities() {
    if (Date.now() - capsLoadedAt < 15000) return;
    capsLoadedAt = Date.now();
    window.LanMapCore?.fetchJson?.("/api/v52/switch/capabilities")
      .then((res) => {
        if (res && res.ok && res.managed) {
          const prev = JSON.stringify(managedMap);
          managedMap = res.managed;
          if (JSON.stringify(managedMap) !== prev) renderRackView();
        }
      })
      .catch(() => {});
  }

  function livePortMap(sw) {
    const out = new Map();
    const arr = Array.isArray(sw?.switchPorts) ? sw.switchPorts : [];
    for (const p of arr) {
      if (!p || typeof p !== "object") continue;
      const num = String(p.port ?? "").trim();
      if (num) out.set(num, p);
    }
    return out;
  }

  function portWatts(sp) {
    if (!sp) return null;
    const raw = sp.poeWatts ?? sp.poe_watts ?? sp.poe_w;
    if (raw === null || raw === undefined || raw === "") return null;
    const n = Number(raw);
    return Number.isFinite(n) && n >= 0 ? n : null;
  }

  function portLedState(sp, link, peerOnline) {
    const hasErr = Boolean(sp && (sp.alerting || sp.poeFault || Number(sp.errors || 0) > 0));
    if (hasErr || peerOnline === false) return { cls: "alert", label: "Alert" };
    const spUp = sp ? sp.up === true : null;
    const isUp = spUp !== null ? spUp : Boolean(link);
    if (!isUp) return { cls: "off", label: "Off" };
    const spd = String(sp?.speed || link?.type || "").toLowerCase();
    if (spd.includes("10g") || spd.includes("40g") || spd.includes("optical") || sp?.sfp) return { cls: "fast", label: sp?.speed || "10G" };
    if (spd.includes("2.5g") || spd.includes("5g")) return { cls: "mid", label: sp?.speed || "2.5G" };
    return { cls: "up", label: sp?.speed || "Up" };
  }

  function renderRackView() {
    ensureFaceplateStyles();
    refreshCapabilities();
    const host = byId("rack-grid-host");
    const sumEl = byId("rack-summary");
    if (!host || !app) return;

    const d = app.getData?.() || { nodes: [], links: [] };
    const nodes = d.nodes || [];
    const links = d.links || [];
    const nodeMap = new Map(nodes.map((n) => [n.id, n]));

    const rackNodes = nodes.filter((n) =>
      ["modem", "router", "ap", "switch", "unmanaged_switch", "patch_panel", "poe_injector"].includes(n.category)
    ).sort((a, b) => {
      const ord = { modem: 0, router: 1, ap: 2, switch: 3, unmanaged_switch: 4, patch_panel: 5, poe_injector: 6 };
      const diff = (ord[a.category] ?? 9) - (ord[b.category] ?? 9);
      if (diff !== 0) return diff;
      return String(a.label || "").localeCompare(String(b.label || ""));
    });

    let totalPorts = 0;
    let usedPorts = 0;
    let fast10g = 0;
    let poeLinks = 0;
    let totalWattsAll = 0;

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);

    const cardsHtml = rackNodes.map((sw) => {
      const isRouterOrAp = sw.category === "router" || sw.category === "ap" || sw.category === "modem";
      const swLinks = links.filter((l) =>
        app.isPhysicalPortLink
          ? app.isPhysicalPortLink(l, sw)
          : ((l.from === sw.id || l.to === sw.id) &&
            (!isRouterOrAp || !["wifi", "zigbee", "matter"].includes(String(l.type || "").toLowerCase())))
      );
      const spMap = livePortMap(sw);
      const stats = app.getSwitchPortStats?.(sw);
      const cap = Math.max(stats?.capacity || 0, spMap.size, swLinks.length, sw.category === "router" ? 7 : 5);
      totalPorts += cap;

      const portSlots = new Array(cap).fill(null);
      const unassigned = [];
      for (const l of swLinks) {
        const pNum = l.from === sw.id ? Number(l.srcPort) : Number(l.dstPort);
        if (pNum >= 1 && pNum <= cap && !portSlots[pNum - 1]) {
          portSlots[pNum - 1] = l;
        } else {
          unassigned.push(l);
        }
      }
      for (const l of unassigned) {
        const freeIdx = portSlots.findIndex((x) => !x);
        if (freeIdx >= 0) portSlots[freeIdx] = l;
      }

      const activeCount = portSlots.filter((l, idx) => Boolean(l) || spMap.get(String(idx + 1))?.up === true).length;
      usedPorts += activeCount;

      const freeTxt = t("ui.free", "Free");
      const portsTxt = t("ui.rackPorts", "ports");
      const layer2Txt = t("ui.layer2", "Layer 2");
      const portWord = t("ui.portWord", "Port");
      const trunkWord = t("ui.vlanTrunk", "Trunk");
      const accessWord = t("ui.vlanAccess", "Access");
      const offlineBadge = t("ui.offlineBracket", " [OFFLINE]");
      const managedVendor = managedMap[sw.id] || "";
      let swWatts = 0;

      const portsHtml = portSlots.map((l, idx) => {
        const portNum = idx + 1;
        const pKey = String(portNum);
        const sp = spMap.get(pKey) || null;
        const pv = (sw.portVlans && sw.portVlans[pKey]) || (sp?.vlan ? { vlan: String(sp.vlan), mode: "access" } : null);
        const pvBadge = pv && pv.vlan ? `<span class="badge" style="font-size:9px;padding:0 4px">${pv.mode === "trunk" ? "TRK" : "V"}${esc(pv.vlan)}</span>` : "";
        const pvTip = pv && pv.vlan ? ` · ${pv.mode === "trunk" ? trunkWord : accessWord} VLAN ${pv.vlan}` : "";
        const watts = portWatts(sp);
        if (watts !== null) {
          swWatts += watts;
          totalWattsAll += watts;
          if (watts > 0) poeLinks++;
        } else if (l?.type === "poe") {
          poeLinks++;
        }
        const peerId = l ? (l.from === sw.id ? l.to : l.from) : "";
        const peer = peerId ? nodeMap.get(peerId) : null;
        const peerOnline = peer ? app.getNodeOnlineState?.(peer) : undefined;
        const peerName = peer ? peer.label : peerId;
        const led = portLedState(sp, l, peerOnline);
        if (led.cls === "fast" || l?.type === "10gbe" || l?.type === "optical") fast10g++;
        const customLbl = (sw.portLabels && sw.portLabels[pKey]) || sp?.label || "";
        const showName = customLbl || peerName || sp?.name || freeTxt;
        const poeBadge = watts !== null && watts > 0 ? `<span class="z9-fp-poe">⚡${watts.toFixed(1)}W</span>` : (l?.type === "poe" ? `<span class="z9-fp-poe">⚡PoE</span>` : "");
        const tip = `${portWord} ${portNum}${peerName ? ` → ${peerName}` : ""}${sp?.speed ? ` (${sp.speed})` : ""}${watts !== null ? ` · ${watts.toFixed(1)}W PoE` : ""}${pvTip}${customLbl ? ` · ${customLbl}` : ""}${peerOnline === false ? offlineBadge : ""}`;
        return `<button type="button" class="rack-port z9-fp-port ${sp?.sfp ? "is-sfp" : ""} ${led.cls === "alert" ? "is-alert" : ""}" data-sw-id="${esc(sw.id)}" data-sw-name="${esc(sw.label)}" data-sw-vendor="${esc(managedVendor)}" data-port-num="${portNum}" data-peer-id="${esc(peerId)}" data-peer-name="${esc(peerName)}" data-port-lbl="${esc(customLbl)}" data-port-vlan="${esc(pv?.vlan || "")}" data-port-watts="${watts !== null ? watts.toFixed(1) : ""}" data-port-state="${esc(led.label)}" title="${esc(tip)}">
          <div class="z9-fp-top">
            <span class="z9-fp-led ${led.cls}"></span>
            <span>P${portNum}</span>
            ${poeBadge}
          </div>
          <div class="z9-fp-lbl">${esc(showName)}</div>
          <div class="z9-fp-sub"><span>${esc(led.label)}</span>${pvBadge}</div>
        </button>`;
      }).join("");

      const onlineState = app.getNodeOnlineState?.(sw);
      const statusDot = onlineState === false ? "#ef4444" : (onlineState === true ? "#22c55e" : "#94a3b8");
      const ipStr = (sw.ips || [])[0] || layer2Txt;
      const swInRack = Boolean(window.LanMapRackDesigner?.isNodeInRack?.(sw.id));
      const vendorBadge = managedVendor
        ? `<span class="badge ok" style="font-size:10px">${esc(managedVendor.toUpperCase())} · ${esc(t("ui.fpManagedBadge", "Managed"))}</span>`
        : `<span class="badge" style="font-size:10px">${esc(t("ui.fpMapOnlyBadge", "Map only"))}</span>`;
      const poeSumBadge = swWatts > 0 ? `<span class="badge warn" style="font-size:10px">⚡ ${swWatts.toFixed(1)} W</span>` : "";

      const connectedRows = portSlots
        .map((l, idx) => {
          if (!l) return "";
          const peerId = l.from === sw.id ? l.to : l.from;
          const peer = nodeMap.get(peerId);
          if (!peer) return "";
          const pOn = app.getNodeOnlineState?.(peer);
          const pDot = pOn === false ? "#ef4444" : (pOn === true ? "#22c55e" : "#94a3b8");
          const pIp = (peer.ips || [])[0] || peer.ip || "";
          const inR = Boolean(window.LanMapRackDesigner?.isNodeInRack?.(peer.id));
          return `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:4px 8px;border-bottom:1px solid rgba(148,163,184,0.12);font-size:12px">
            <div style="display:flex;align-items:center;gap:7px;min-width:0">
              <span class="rack-led" style="background:${pDot}"></span>
              <span class="badge" style="font-size:10px">P${idx + 1}</span>
              <a href="#" data-nid="${esc(peer.id)}" style="color:var(--text);text-decoration:none;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(peer.label || peer.id)}</a>
              ${pIp ? `<small class="hint" style="font-family:ui-monospace,monospace">${esc(pIp)}</small>` : ""}
            </div>
            <button type="button" class="btn xs${inR ? "" : " primary"}" data-rack-add-id="${esc(peer.id)}" data-rack-add-lbl="${esc(peer.label || peer.id)}" ${inR ? "disabled" : ""}>${inR ? `✓ ${esc(t("ui.v29InRack", "In Rack"))}` : `＋ ${esc(t("ui.v29AddToRack", "Add to Rack"))}`}</button>
          </div>`;
        })
        .filter(Boolean)
        .join("");

      return `<div class="rack-unit">
        <div class="rack-unit-head">
          <div class="rack-unit-title" data-nid="${esc(sw.id)}" title="${esc(t("ui.clickInspectMap", "Click to inspect on map"))}">
            <span class="rack-led" style="background:${statusDot}"></span>
            ${app.iconHtml ? app.iconHtml(sw, 16) : ""}
            <b>${esc(sw.label)}</b>
            <span class="badge">${esc(sw.room || t("ui.rackWord", "Rack"))}</span>
            ${vendorBadge}
            ${poeSumBadge}
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="hint" style="font-family:ui-monospace,Consolas,monospace">${esc(ipStr)} · ${activeCount}/${cap} ${esc(portsTxt)}</span>
            ${connectedRows ? `<button type="button" class="btn xs" data-rack-expand="${esc(sw.id)}">▾ ${esc(t("ui.v29ConnectedDevs", "Devices"))} (${activeCount})</button>` : ""}
            <button type="button" class="btn xs${swInRack ? "" : " primary"}" data-rack-add-id="${esc(sw.id)}" data-rack-add-lbl="${esc(sw.label || sw.id)}" ${swInRack ? "disabled" : ""}>${swInRack ? `✓ ${esc(t("ui.v29InRack", "In Rack"))}` : `＋ ${esc(t("ui.v29AddToRack", "Add to Rack"))}`}</button>
          </div>
        </div>
        <div class="z9-fp-chassis">
          <div class="z9-fp-ear"><span class="z9-fp-hole"></span><span class="z9-fp-hole"></span></div>
          <div class="z9-fp-body"><div class="z9-fp-ports">${portsHtml}</div></div>
          <div class="z9-fp-ear right"><span class="z9-fp-hole"></span><span class="z9-fp-hole"></span></div>
        </div>
        <div class="hidden" data-port-ctrl="${esc(sw.id)}" style="margin-top:6px;padding:8px 10px;border-radius:8px;background:var(--panel2);border:1px solid rgba(56,189,248,0.4);font-size:12px"></div>
        ${connectedRows ? `<div class="hidden" data-rack-conn-list="${esc(sw.id)}" style="margin-top:4px;border-radius:7px;background:var(--panel2);border:1px solid rgba(148,163,184,0.16)">${connectedRows}</div>` : ""}
      </div>`;
    }).join("");

    if (sumEl) {
      sumEl.textContent = `${rackNodes.length} ${t("ui.rackChassis", "chassis")} · ${usedPorts}/${totalPorts} ${t("ui.rackPortsUsed", "ports used")} · ${fast10g} ${t("ui.rackFiber", "10GbE/Fiber")} · ${poeLinks} PoE` + (totalWattsAll > 0 ? ` (${totalWattsAll.toFixed(1)} W)` : "");
    }
    host.innerHTML = cardsHtml || `<div class="hint">${esc(t("ui.rackEmpty", "No switches, routers, or patch panels found in topology."))}</div>`;

    // Live Switch Front-Panel Port Control (VLAN, Label, PoE On/Off, Bounce PoE)
    host.querySelectorAll(".rack-port[data-sw-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const swId = btn.dataset.swId || "";
        const swName = btn.dataset.swName || swId;
        const swVendor = btn.dataset.swVendor || "";
        const portNum = btn.dataset.portNum || "1";
        const peerId = btn.dataset.peerId || "";
        const peerName = btn.dataset.peerName || "";
        const curVlan = btn.dataset.portVlan || "";
        const curLbl = btn.dataset.portLbl || "";
        const curWatts = btn.dataset.portWatts || "";
        const curState = btn.dataset.portState || "";
        const box = host.querySelector(`[data-port-ctrl="${CSS.escape(swId)}"]`);
        if (!box) return;
        box.classList.remove("hidden");
        box.innerHTML = `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
            <div>
              <b>${window.LanMapIcons?.svgIcon?.("ethernetPort", 14) || ""} ${esc(swName)} · ${esc(t("ui.portWord", "Port"))} ${esc(portNum)}</b>
              ${curState ? `<span class="badge" style="font-size:10px;margin-left:4px">${esc(curState)}</span>` : ""}
              ${curWatts ? `<span class="badge warn" style="font-size:10px;margin-left:4px">⚡ ${esc(curWatts)} W</span>` : ""}
              ${peerName ? `<span class="hint"> → ${esc(peerName)}</span>` : `<span class="hint"> (${esc(t("ui.free", "Free"))})</span>`}
            </div>
            <div style="display:flex;gap:5px;align-items:center;flex-wrap:wrap">
              <input type="text" data-pa-vlan value="${esc(curVlan)}" placeholder="VLAN" style="width:62px;font-size:11px;padding:2px 5px" />
              <button type="button" class="btn xs" data-pa="set_vlan">${esc(t("ui.v52SetVlanBtn", "Set VLAN"))}</button>
              <input type="text" data-pa-lbl value="${esc(curLbl)}" placeholder="${esc(t("ui.v52PortLblPh", "Port description"))}" style="width:120px;font-size:11px;padding:2px 5px" />
              <button type="button" class="btn xs" data-pa="set_label">${esc(t("ui.v52SetLblBtn", "Label"))}</button>
              ${swVendor === "swos" ? "" : `<button type="button" class="btn xs" data-pa="poe_bounce" ${swVendor ? "" : `title="${esc(t("ui.fpConnectSwitchTip", "Connect this switch in Settings → Hardware to control PoE"))}"`}>⚡ ${esc(t("ui.fpBouncePoeBtn", "Bounce PoE"))}</button>
              <button type="button" class="btn xs" data-pa="set_poe" data-poe-val="on">${esc(t("ui.fpPoeOnBtn", "PoE On"))}</button>
              <button type="button" class="btn xs" data-pa="set_poe" data-poe-val="off">${esc(t("ui.fpPoeOffBtn", "PoE Off"))}</button>`}
              ${peerId ? `<button type="button" class="btn xs primary" data-jump-peer="${esc(peerId)}">${esc(t("ui.v52InspectMapBtn", "Map"))}</button>` : ""}
              <button type="button" class="btn xs" data-pa-close>✕</button>
            </div>
          </div>
          <div class="hint" data-pa-msg style="margin-top:4px;font-size:11px">${swVendor ? esc(`${swVendor.toUpperCase()} — ${t("ui.fpLiveModeHint", "Changes are sent directly to the switch and saved to the map.")}`) : esc(t("ui.fpMapOnlyHint", "Switch not connected in Settings → Hardware: VLAN and label update the map only."))}</div>
        `;
        box.querySelector("[data-pa-close]")?.addEventListener("click", () => box.classList.add("hidden"));
        box.querySelector("[data-jump-peer]")?.addEventListener("click", () => {
          const target = app.getNode?.(peerId);
          app.setSelected?.({ kind: "node", id: peerId });
          app.switchTab?.("map");
          if (target) {
            const wrap = app.getCanvasWrap?.();
            const v = app.getView?.() || { scale: 0.9 };
            if (wrap) {
              const rect = wrap.getBoundingClientRect();
              app.setView?.({ x: rect.width / 2 - target.x * v.scale, y: rect.height / 2 - target.y * v.scale });
              app.applyTransform?.();
            }
          }
          app.render?.();
          app.renderInspector?.();
        });
        box.querySelectorAll("[data-pa]").forEach((ab) => {
          ab.addEventListener("click", async () => {
            const act = ab.dataset.pa;
            const msgEl = box.querySelector("[data-pa-msg]");
            if (act === "poe_bounce" || act === "set_poe") {
              const q = act === "poe_bounce"
                ? `${t("ui.fpBouncePoeBtn", "Bounce PoE")}: ${swName} ${t("ui.portWord", "Port")} ${portNum}?`
                : `${ab.textContent}: ${swName} ${t("ui.portWord", "Port")} ${portNum}?`;
              if (window.LanMapUI?.confirm && !(await window.LanMapUI.confirm(q, { title: swName, confirmText: ab.textContent, cancelText: t("v64CmdCancel", "Cancel"), danger: act === "poe_bounce" || ab.dataset.poeVal === "off" }))) {
                return;
              }
            }
            if (msgEl) msgEl.textContent = "…";
            try {
              const payload = {
                switchId: swId,
                switchName: swName,
                port: portNum,
                action: act,
                vlan: box.querySelector("[data-pa-vlan]")?.value?.trim() || "",
                label: box.querySelector("[data-pa-lbl]")?.value?.trim() || "",
                poeEnabled: ab.dataset.poeVal !== "off",
              };
              // What goes to the switch itself needs a fresh confirmation; a note on the map does not.
              const headers = swVendor ? await window.LanMapCore.stepUpHeaders(swName, "/api/v52/switch/port-action") : undefined;
              if (headers === null) { if (msgEl) msgEl.textContent = ""; return; }
              const j = await window.LanMapCore.postJson("/api/v52/switch/port-action", payload, headers);
              const done = window.LanMapCore.serverText(j.message_key, j.message, j.message_params);
              if (msgEl) msgEl.textContent = done;
              window.LanMapCore.toast?.(done, "ok");
              if (act === "set_vlan" || act === "set_label" || act === "set_poe") {
                await app.reloadTopology?.();
              }
            } catch (err) {
              if (msgEl) msgEl.textContent = err.message || String(err);
            }
          });
        });
      });
    });

    host.querySelectorAll("[data-nid]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.preventDefault();
        const nid = el.dataset.nid;
        const target = app.getNode?.(nid);
        app.setSelected?.({ kind: "node", id: nid });
        app.switchTab?.("map");
        if (target) {
          const wrap = app.getCanvasWrap?.();
          const v = app.getView?.() || { scale: 0.9 };
          if (wrap) {
            const rect = wrap.getBoundingClientRect();
            app.setView?.({
              x: rect.width / 2 - target.x * v.scale,
              y: rect.height / 2 - target.y * v.scale
            });
            app.applyTransform?.();
          }
        }
        app.render?.();
        app.renderInspector?.();
      });
    });

    host.querySelectorAll("[data-rack-expand]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const list = host.querySelector(`[data-rack-conn-list="${CSS.escape(btn.dataset.rackExpand || "")}"]`);
        if (list) list.classList.toggle("hidden");
      });
    });

    host.querySelectorAll("[data-rack-add-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nid = btn.dataset.rackAddId;
        const lbl = btn.dataset.rackAddLbl;
        if (window.LanMapRackDesigner?.quickAddNodeToRack?.(nid, lbl)) {
          btn.disabled = true;
          btn.classList.remove("primary");
          btn.textContent = `✓ ${t("ui.v29InRack", "In Rack")}`;
        }
      });
    });
  }

  function onTabChanged(tab) {
    if (tab === "rack") renderRackView();
  }

  function init(appBridge) {
    app = appBridge;
  }

  window.LanMapRack = {
    init,
    renderRackView,
    render: renderRackView,
    onTabChanged
  };
})();
