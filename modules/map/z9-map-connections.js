/* Z9 Control Center — Connections between devices: making one, a switch put into one, the ports in use and the links of a device. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const { S, isReadOnly, pushUndoState, canvasWrap, inspBody, showBanner, getNode, getLink, saveData } = P;

  // A link physically occupies a switch/router port unless it is wireless, virtual,
  // or an auto-generated logical "lan" membership link (onboarding star links to the
  // gateway) that has no confirmed port assignment.
  function isPhysicalPortLink(l, node) {
    if (!l || !node || (l.from !== node.id && l.to !== node.id)) return false;
    const ty = String(l.type || "").toLowerCase();
    const isRouterOrAp = node.category === "router" || node.category === "ap" || node.category === "modem";
    if (isRouterOrAp && ["wifi", "zigbee", "matter", "thread", "bluetooth"].includes(ty)) return false;
    if (ty === "virtual" || ty === "vpn" || ty === "tunnel") return false;
    const portForNode = l.from === node.id ? l.srcPort : l.dstPort;
    if (ty === "lan" && !l.confirmed && !portForNode) return false;
    return true;
  }

  function getSwitchPortStats(node) {
    if (!["switch", "unmanaged_switch", "router", "ap", "modem"].includes(node.category)) return null;
    const isRouterOrAp = node.category === "router" || node.category === "ap" || node.category === "modem";
    const wiredLinks = S.data.links.filter(l => isPhysicalPortLink(l, node));
    const used = wiredLinks.length;
    let cap = Number(node.portCapacity) || 0;
    if (!cap) {
      const txt = `${node.vendor || ""} ${node.label || ""}`;
      const combo = txt.match(/(\d+)\s*[×x]\s*[^+]+\+\s*(\d+)\s*[×x]/i);
      if (combo) cap = Number(combo[1]) + Number(combo[2]);
      else {
        const pmatch = txt.match(/(\d+)\s*-?\s*port/i);
        if (pmatch) cap = Number(pmatch[1]);
      }
      if (!cap && isRouterOrAp) {
        if (/rt-ax88/i.test(txt)) cap = 9;
        else if (/gt-ax6000/i.test(txt)) cap = 6;
        else if (/rt-ax59|rt-ax57|rt-ac|f-?3896|sagemcom/i.test(txt) || node.category === "modem") cap = 4;
        else if (/rp-ax58|tp-link/i.test(txt)) cap = 1;
        else cap = node.category === "router" ? 6 : 4;
      }
    }
    if (!cap) cap = Math.max(used, 5);
    // Respect an explicit / Nebula-provided port capacity instead of growing to the link count
    const explicitCap = Number(node.portCapacity) || 0;
    return { used, capacity: explicitCap ? explicitCap : Math.max(used, cap) };
  }

  function getServiceLinks(node) {
    const ip = window.LanMapCore.nodeIp(node);
    if (!ip) return { urls: [], cli: [] };
    const h = String(ip).includes(":") ? `[${ip}]` : ip; // IPv6 needs brackets in a URL
    const ports = new Set((node.ports || []).map(Number));
    const urls = [];
    const cli = [];
    const seen = new Set();
    const pushUrl = (label, href, icon) => {
      if (seen.has(href)) return;
      seen.add(href);
      urls.push({ label, href, icon });
    };

    if (ports.has(8123)) pushUrl("Home Assistant", `http://${h}:8123`, "🏠");
    if (ports.has(32400)) pushUrl("Plex", `http://${h}:32400/web`, "🎬");
    if (ports.has(8443) && node.category !== "google" && !ports.has(8008)) pushUrl("Admin :8443", `https://${h}:8443`, "⚙️");
    if (ports.has(443) && ["router", "ap", "server", "cluster"].includes(node.category)) pushUrl("HTTPS", `https://${h}`, "🔒");
    if (ports.has(80)) pushUrl(window.LanMapI18n?.t?.("ui.webUi", "Web UI") || "Web UI", `http://${h}`, "🌐");
    if (ports.has(9100) && node.metrics?.cpuLoad1 != null) pushUrl(`${window.LanMapI18n?.t?.("ui.metrics", "Metrics") || "Metrics"} :9100`, `http://${h}:9100/metrics`, "📊");
    if (ports.has(22)) cli.push({ label: `SSH ${ip}`, cmd: `ssh ${ip}`, icon: "💻" });
    if (ports.has(3389)) cli.push({ label: `RDP ${ip}`, cmd: `mstsc /v:${ip}`, icon: "🖥️" });
    return { urls, cli };
  }

  function handleConnectClick(nodeId) {
    if (!S.connectFromId) {
      S.connectFromId = nodeId;
      const n = getNode(nodeId);
      showBanner(window.LanMapCore.t("mapConnFrom", "Connect from {name}: click the other device (Esc cancels).", { name: n.label }));
      P.render();
      return;
    }
    if (S.connectFromId === nodeId) {
      S.connectFromId = null;
      showBanner(window.LanMapCore.t("mapConnFirst", "Connect: click the first device, then the second (Esc cancels)."));
      P.render();
      return;
    }
    const existing = S.data.links.find(l =>
      (l.from === S.connectFromId && l.to === nodeId) || (l.from === nodeId && l.to === S.connectFromId)
    );
    if (!existing) {
      pushUndoState(window.LanMapCore.t("undoAddLink", "Add connection"));
      const newLink = {
        id: "l-" + Date.now(),
        from: S.connectFromId,
        to: nodeId,
        type: "ethernet",
        label: "1GbE",
        confirmed: true
      };
      S.data.links.push(newLink);
      S.selected = { kind: "link", id: newLink.id };
      saveData();
    } else {
      S.selected = { kind: "link", id: existing.id };
    }
    S.connectFromId = null;
    toggleConnectMode(false);
    P.render();
    P.renderInspector();
  }

  function toggleConnectMode(force) {
    const next = typeof force === "boolean" ? force : !S.connectMode;
    if (next && isReadOnly()) return;
    S.connectMode = next;
    S.connectFromId = null;
    document.getElementById("btn-connect").classList.toggle("active", S.connectMode);
    canvasWrap.classList.toggle("connect-mode", S.connectMode);
    showBanner(S.connectMode ? window.LanMapCore.t("mapConnFirst", "Connect: click the first device, then the second (Esc cancels).") : "");
    P.render();
  }

  function insertSwitchOnLink(linkId) {
    if (isReadOnly()) return;
    const link = getLink(linkId);
    if (!link) return;
    const a = getNode(link.from);
    const b = getNode(link.to);
    if (!a || !b) return;
    pushUndoState(window.LanMapCore.t("hwAdd", "Add device"));
    const swId = "sw-" + Date.now();
    const sw = {
      id: swId,
      label: "Unmanaged Switch",
      category: "unmanaged_switch",
      discovered: false,
      confirmed: true,
      ips: [],
      mac: null,
      vendor: "Unmanaged Switch",
      ports: [],
      pingMs: null,
      room: b.room || a.room || "",
      notes: "Inserted between " + a.label + " and " + b.label,
      x: Math.round((a.x + b.x) / 2),
      y: Math.round((a.y + b.y) / 2)
    };
    S.data.nodes.push(sw);
    // Split link
    S.data.links = S.data.links.filter(l => l.id !== link.id);
    S.data.links.push({ id: "l-" + Date.now() + "a", from: a.id, to: swId, type: link.type === "inferred" ? "ethernet" : link.type, label: "Uplink", confirmed: true, ...(link.srcPort ? { srcPort: link.srcPort } : {}) });
    S.data.links.push({ id: "l-" + Date.now() + "b", from: swId, to: b.id, type: link.type === "inferred" ? "ethernet" : link.type, label: "", confirmed: true, ...(link.dstPort ? { dstPort: link.dstPort } : {}) });
    S.selected = { kind: "node", id: swId };
    saveData();
    P.render();
    P.renderInspector();
  }

  inspBody.addEventListener("click", (e) => {
    const fold = e.target.closest?.("[data-fold] > summary")?.parentElement;
    if (!fold) return;
    // Before the browser opens or closes it. The choice holds for every device.
    try { localStorage.setItem(`lanmap_insp_${fold.dataset.fold}_v1`, fold.open ? "closed" : "open"); } catch (_) {}
  });

  document.getElementById("btn-connect").addEventListener("click", () => toggleConnectMode());

  Object.assign(P, {
    isPhysicalPortLink, getSwitchPortStats, getServiceLinks, handleConnectClick, toggleConnectMode,
    insertSwitchOnLink,
  });
})();
