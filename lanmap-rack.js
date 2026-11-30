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
        (l.from === sw.id || l.to === sw.id) &&
        (!isRouterOrAp || !["wifi", "zigbee", "matter"].includes(String(l.type || "").toLowerCase()))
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
          return `<div class="rack-port free" title="${esc(portWord)} ${portNum}: ${esc(freeTxt)}${esc(pvTip)}">
            <span class="rack-led" style="background:#334155"></span>
            <span class="rack-pnum">${portNum}</span>
            <span class="rack-pdev">${esc(freeTxt)}</span>
            ${pvBadge}
          </div>`;
        }
        const peerId = l.from === sw.id ? l.to : l.from;
        const peer = nodeMap.get(peerId);
        const peerOnline = peer ? app.getNodeOnlineState?.(peer) : undefined;
        const ledColor = portSpeedColor(l.type, peerOnline);
        if (l.type === "10gbe" || l.type === "optical") fast10g++;
        if (l.type === "poe") poeLinks++;
        const peerName = peer ? peer.label : peerId;
        const tip = `${portWord} ${portNum} → ${peerName} (${l.label || l.type})${pvTip}${peerOnline === false ? offlineBadge : ""}`;
        return `<button type="button" class="rack-port used" data-nid="${esc(peerId)}" title="${esc(tip)}" style="border-color:${ledColor}55">
          <span class="rack-led" style="background:${ledColor}"></span>
          <span class="rack-pnum">${portNum}</span>
          <span class="rack-pdev">${esc(peerName)}</span>
          ${pvBadge}
        </button>`;
      }).join("");

      const onlineState = app.getNodeOnlineState?.(sw);
      const statusDot = onlineState === false ? "#ef4444" : (onlineState === true ? "#22c55e" : "#94a3b8");
      const ipStr = (sw.ips || [])[0] || layer2Txt;

      return `<div class="rack-unit">
        <div class="rack-unit-head">
          <div class="rack-unit-title" data-nid="${esc(sw.id)}" title="${esc(t("ui.clickInspectMap", "Click to inspect on map"))}">
            <span class="rack-led" style="background:${statusDot}"></span>
            ${app.iconHtml ? app.iconHtml(sw, 16) : ""}
            <b>${esc(sw.label)}</b>
            <span class="badge">${esc(sw.room || t("ui.rackWord", "Rack"))}</span>
          </div>
          <div class="hint" style="font-family:ui-monospace,Consolas,monospace">${esc(ipStr)} · ${activeCount}/${cap} ${esc(portsTxt)}</div>
        </div>
        <div class="rack-port-strip">${portsHtml}</div>
      </div>`;
    }).join("");

    if (sumEl) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      sumEl.textContent = `${rackNodes.length} ${t("ui.rackChassis", "chassis")} · ${usedPorts}/${totalPorts} ${t("ui.rackPortsUsed", "ports used")} · ${fast10g} ${t("ui.rackFiber", "10GbE/Fiber")} · ${poeLinks} PoE`;
    }
    host.innerHTML = cardsHtml || `<div class="hint">${esc(t("ui.rackEmpty", "No switches, routers, or patch panels found in topology."))}</div>`;

    host.querySelectorAll("[data-nid]").forEach((el) => {
      el.addEventListener("click", () => {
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
    onTabChanged
  };
})();
