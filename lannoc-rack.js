/* LAN Map — Full Rack & Switch Port Elevation View
 * Exposes window.LanMapRack and integrates with window.LanMapApp.
 */
(() => {
  "use strict";

  let app = null;
  const byId = (id) => document.getElementById(id);

  function esc(s) {
    if (s === null || s === undefined) return "";
    if (app && typeof app.escapeHtml === "function") return app.escapeHtml(String(s));
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function portSpeedColor(linkType, isOnline) {
    if (isOnline === false) return "#ef4444";
    if (!linkType) return "#334155";
    const t = String(linkType).toLowerCase();
    if (t === "10gbe" || t === "optical") return "#fbbf24";
    if (t === "2.5gbe") return "#38bdf8";
    if (t === "poe") return "#fb923c";
    if (t === "backhaul") return "#2dd4bf";
    return "#22c55e";
  }

  function renderRackView() {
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

    const cardsHtml = rackNodes.map((sw) => {
      const isRouterOrAp = sw.category === "router" || sw.category === "ap" || sw.category === "modem";
      const swLinks = links.filter((l) =>
        app.isPhysicalPortLink
          ? app.isPhysicalPortLink(l, sw)
          : ((l.from === sw.id || l.to === sw.id) &&
            (!isRouterOrAp || !["wifi", "zigbee", "matter"].includes(String(l.type || "").toLowerCase())))
      );
      const stats = app.getSwitchPortStats?.(sw);
      const cap = stats?.capacity || Math.max(swLinks.length, sw.category === "router" ? 7 : 5);
      totalPorts += cap;

      // Map assigned physical ports first, then auto-fill remaining links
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

      const activeCount = portSlots.filter(Boolean).length;
      usedPorts += activeCount;

      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const freeTxt = t("ui.free", "Free");
      const portsTxt = t("ui.rackPorts", "ports");
      const layer2Txt = t("ui.layer2", "Layer 2");
      const portWord = t("ui.portWord", "Port");
      const trunkWord = t("ui.vlanTrunk", "Trunk");
      const accessWord = t("ui.vlanAccess", "Access");
      const offlineBadge = t("ui.offlineBracket", " [OFFLINE]");
      const portsHtml = portSlots.map((l, idx) => {
        const portNum = idx + 1;
        const pv = (sw.portVlans && sw.portVlans[String(portNum)]) || null;
        const pvBadge = pv && pv.vlan ? `<span class="badge" style="font-size:9px;padding:0 4px;margin-left:auto">${pv.mode === "trunk" ? "TRK" : "V"}${esc(pv.vlan)}</span>` : "";
        const pvTip = pv && pv.vlan ? ` · ${pv.mode === "trunk" ? trunkWord : accessWord} VLAN ${pv.vlan}` : "";
        if (!l) {
          return `<button type="button" class="rack-port free" data-sw-id="${esc(sw.id)}" data-sw-name="${esc(sw.label)}" data-port-num="${portNum}" data-peer-id="" data-peer-name="" title="${esc(portWord)} ${portNum}: ${esc(freeTxt)}${esc(pvTip)}">
            <span class="rack-led" style="background:#334155"></span>
            <span class="rack-pnum">${portNum}</span>
            <span class="rack-pdev">${esc((sw.portLabels && sw.portLabels[String(portNum)]) || freeTxt)}</span>
            ${pvBadge}
          </button>`;
        }
        const peerId = l.from === sw.id ? l.to : l.from;
        const peer = nodeMap.get(peerId);
        const peerOnline = peer ? app.getNodeOnlineState?.(peer) : undefined;
        const ledColor = portSpeedColor(l.type, peerOnline);
        if (l.type === "10gbe" || l.type === "optical") fast10g++;
        if (l.type === "poe") poeLinks++;
        const peerName = peer ? peer.label : peerId;
        const customLbl = (sw.portLabels && sw.portLabels[String(portNum)]) || "";
        const tip = `${portWord} ${portNum} → ${peerName} (${l.label || l.type})${pvTip}${customLbl ? ` · ${customLbl}` : ""}${peerOnline === false ? offlineBadge : ""}`;
        return `<button type="button" class="rack-port used" data-sw-id="${esc(sw.id)}" data-sw-name="${esc(sw.label)}" data-port-num="${portNum}" data-peer-id="${esc(peerId)}" data-peer-name="${esc(peerName)}" data-port-lbl="${esc(customLbl)}" data-port-vlan="${esc(pv?.vlan || "")}" title="${esc(tip)}" style="border-color:${ledColor}55">
          <span class="rack-led" style="background:${ledColor}"></span>
          <span class="rack-pnum">${portNum}</span>
          <span class="rack-pdev">${esc(customLbl || peerName)}</span>
          ${pvBadge}
        </button>`;
      }).join("");

      const onlineState = app.getNodeOnlineState?.(sw);
      const statusDot = onlineState === false ? "#ef4444" : (onlineState === true ? "#22c55e" : "#94a3b8");
      const ipStr = (sw.ips || [])[0] || layer2Txt;
      const swInRack = Boolean(window.LanMapV24?.isNodeInRack?.(sw.id));
      const connectedRows = portSlots
        .map((l, idx) => {
          if (!l) return "";
          const peerId = l.from === sw.id ? l.to : l.from;
          const peer = nodeMap.get(peerId);
          if (!peer) return "";
          const pOn = app.getNodeOnlineState?.(peer);
          const pDot = pOn === false ? "#ef4444" : (pOn === true ? "#22c55e" : "#94a3b8");
          const pIp = (peer.ips || [])[0] || peer.ip || "";
          const inR = Boolean(window.LanMapV24?.isNodeInRack?.(peer.id));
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
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="hint" style="font-family:ui-monospace,Consolas,monospace">${esc(ipStr)} · ${activeCount}/${cap} ${esc(portsTxt)}</span>
            ${connectedRows ? `<button type="button" class="btn xs" data-rack-expand="${esc(sw.id)}">▾ ${esc(t("ui.v29ConnectedDevs", "Devices"))} (${activeCount})</button>` : ""}
            <button type="button" class="btn xs${swInRack ? "" : " primary"}" data-rack-add-id="${esc(sw.id)}" data-rack-add-lbl="${esc(sw.label || sw.id)}" ${swInRack ? "disabled" : ""}>${swInRack ? `✓ ${esc(t("ui.v29InRack", "In Rack"))}` : `＋ ${esc(t("ui.v29AddToRack", "Add to Rack"))}`}</button>
          </div>
        </div>
        <div class="rack-port-strip">${portsHtml}</div>
        <div class="hidden" data-port-ctrl="${esc(sw.id)}" style="margin-top:6px;padding:8px 10px;border-radius:8px;background:var(--panel2);border:1px solid rgba(56,189,248,0.4);font-size:12px"></div>
        ${connectedRows ? `<div class="hidden" data-rack-conn-list="${esc(sw.id)}" style="margin-top:4px;border-radius:7px;background:var(--panel2);border:1px solid rgba(148,163,184,0.16)">${connectedRows}</div>` : ""}
      </div>`;
    }).join("");

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (sumEl) {
      sumEl.textContent = `${rackNodes.length} ${t("ui.rackChassis", "chassis")} · ${usedPorts}/${totalPorts} ${t("ui.rackPortsUsed", "ports used")} · ${fast10g} ${t("ui.rackFiber", "10GbE/Fiber")} · ${poeLinks} PoE`;
    }
    host.innerHTML = cardsHtml || `<div class="hint">${esc(t("ui.rackEmpty", "No switches, routers, or patch panels found in topology."))}</div>`;

    // v5.2 Active Switch Port Control (1-Click PoE Bounce, VLAN Swap & Port Label -> ITIL Log)
    host.querySelectorAll(".rack-port[data-sw-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const swId = btn.dataset.swId || "";
        const swName = btn.dataset.swName || swId;
        const portNum = btn.dataset.portNum || "1";
        const peerId = btn.dataset.peerId || "";
        const peerName = btn.dataset.peerName || "";
        const curVlan = btn.dataset.portVlan || "";
        const curLbl = btn.dataset.portLbl || "";
        const box = host.querySelector(`[data-port-ctrl="${CSS.escape(swId)}"]`);
        if (!box) return;
        box.classList.remove("hidden");
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        box.innerHTML = `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
            <div>
              <b>🔌 ${esc(swName)} · ${esc(t("ui.portWord", "Port"))} ${esc(portNum)}</b>
              ${peerName ? `<span class="hint"> → ${esc(peerName)}</span>` : `<span class="hint"> (${esc(t("ui.free", "Free"))})</span>`}
            </div>
            <div style="display:flex;gap:5px;align-items:center;flex-wrap:wrap">
              <button type="button" class="btn xs danger" data-pa="poe_bounce">⚡ ${esc(t("ui.v52PoeBounceBtn", "Bounce PoE"))}</button>
              <input type="text" data-pa-vlan value="${esc(curVlan)}" placeholder="VLAN" style="width:62px;font-size:11px;padding:2px 5px" />
              <button type="button" class="btn xs" data-pa="set_vlan">🏷️ ${esc(t("ui.v52SetVlanBtn", "Set VLAN"))}</button>
              <input type="text" data-pa-lbl value="${esc(curLbl)}" placeholder="${esc(t("ui.v52PortLblPh", "Port description"))}" style="width:120px;font-size:11px;padding:2px 5px" />
              <button type="button" class="btn xs" data-pa="set_label">✏️ ${esc(t("ui.v52SetLblBtn", "Label"))}</button>
              ${peerId ? `<button type="button" class="btn xs primary" data-jump-peer="${esc(peerId)}">🗺️ ${esc(t("ui.v52InspectMapBtn", "Map"))}</button>` : ""}
              <button type="button" class="btn xs" data-pa-close>✕</button>
            </div>
          </div>
          <div class="hint" data-pa-msg style="margin-top:4px;font-size:11px"></div>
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
            if (msgEl) msgEl.textContent = "⏳ …";
            try {
              const hdrs = window.LanMapCore?.adminHeaders?.() || { "Content-Type": "application/json" };
              const payload = {
                switchId: swId,
                switchName: swName,
                port: portNum,
                action: act,
                vlan: box.querySelector("[data-pa-vlan]")?.value?.trim() || "",
                label: box.querySelector("[data-pa-lbl]")?.value?.trim() || "",
              };
              const r = await fetch("/api/v52/switch/port-action", { method: "POST", headers: hdrs, body: JSON.stringify(payload) });
              const j = await r.json();
              if (!r.ok || !j.ok) throw new Error(j.error || `HTTP ${r.status}`);
              if (msgEl) msgEl.textContent = `✅ ${j.message} (logged to ITIL Change Log)`;
              if (act === "set_vlan" || act === "set_label") {
                await app.reloadTopology?.();
              }
            } catch (err) {
              if (msgEl) msgEl.textContent = `❌ ${err.message || err}`;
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
        if (window.LanMapV24?.quickAddNodeToRack?.(nid, lbl)) {
          btn.disabled = true;
          btn.classList.remove("primary");
          const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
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
    render: renderRackView, // callers (sub-tab switch, language change) use render(); it did not exist
    onTabChanged
  };
})();
