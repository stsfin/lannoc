/* Z9 Control Center — The ports of a switch or router in the device panel: what is plugged in where, and the VLANs of a port. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { SPEED_COLORS } = window.LanMapLook;
  const app = () => window.LanMapApp;
  let selectedPort = null;     // { nodeId, port }
  let highlightedLink = null;  // { nodeId, linkId }

  const isHighlighted = (link) => {
    const sel = app()?.getSelected?.();
    return Boolean(highlightedLink) && highlightedLink.linkId === link.id && sel?.kind === "node" && sel.id === highlightedLink.nodeId;
  };

  function getSwitchSfpFlags(node, capacity) {
    const flags = new Array(capacity).fill(false);
    if (Array.isArray(node.switchPorts) && node.switchPorts.length) {
      for (let i = 0; i < Math.min(capacity, node.switchPorts.length); i++) {
        if (node.switchPorts[i]?.sfp) flags[i] = true;
      }
      if (flags.some(Boolean)) return flags;
    }
    const txt = `${node.vendor || ""} ${node.label || ""} ${node.notes || ""}`;
    const comboSfp = txt.match(/(\d+)\s*[×x]\s*[^+]+\+\s*(\d+)\s*[×x][^,;()]*sfp/i);
    if (comboSfp) {
      const sfpCount = Math.min(capacity, Number(comboSfp[2]) || 0);
      for (let i = capacity - sfpCount; i < capacity; i++) {
        if (i >= 0) flags[i] = true;
      }
      return flags;
    }
    if (/\bsfp\b/i.test(txt) && !/\+/.test(txt)) {
      return new Array(capacity).fill(true);
    }
    return flags;
  }

  function buildSwitchPatchModel(node) {
    const data = app()?.getData?.();
    const links = (data?.links || []).filter((l) => app().isPhysicalPortLink(l, node));
    const stats = app()?.getSwitchPortStats?.(node) || { used: links.length, capacity: Math.max(links.length, 5) };
    const hwPorts = Array.isArray(node.switchPorts) && node.switchPorts.length && typeof node.switchPorts[0] === "object" ? node.switchPorts : null;
    const rawCap = hwPorts ? Math.max(Number(stats.capacity) || 0, hwPorts.length) : (Number(stats.capacity) || 5);
    const capacity = Math.max(1, Math.min(64, rawCap));
    const sfpFlags = getSwitchSfpFlags(node, capacity);
    const slots = new Array(capacity).fill(null);
    const placedLinkIds = new Set();

    // 1. Place links that explicitly specify srcPort / dstPort for this switch
    for (const link of links) {
      const isSrc = link.from === node.id;
      const rawPort = Number(isSrc ? link.srcPort : link.dstPort);
      if (Number.isInteger(rawPort) && rawPort >= 1 && rawPort <= capacity && !slots[rawPort - 1]) {
        slots[rawPort - 1] = { link, pinned: true };
        placedLinkIds.add(link.id);
      }
    }

    // 2. Place links whose label mentions "Port N"
    for (const link of links) {
      if (placedLinkIds.has(link.id)) continue;
      const m = String(link.label || "").match(/\bport\s*#?(\d+)\b/i);
      if (m) {
        const p = Number(m[1]);
        if (Number.isInteger(p) && p >= 1 && p <= capacity && !slots[p - 1]) {
          slots[p - 1] = { link, pinned: false };
          placedLinkIds.add(link.id);
        }
      }
    }

    // 3. Auto-slot remaining unassigned links into open ports for visual overview
    const overflow = [];
    for (const link of links) {
      if (placedLinkIds.has(link.id)) continue;
      const preferSfp = link.type === "optical" || link.type === "10gbe";
      let idx = -1;
      if (preferSfp) {
        idx = slots.findIndex((s, i) => !s && sfpFlags[i]);
      }
      if (idx < 0) idx = slots.findIndex(s => !s);
      if (idx >= 0) {
        slots[idx] = { link, pinned: false };
        placedLinkIds.add(link.id);
      } else {
        overflow.push(link);
      }
    }

    return { capacity, sfpFlags, slots, links, overflow, hwPorts };
  }

  function getPeerLabel(nodeId, link) {
    const peerId = link.from === nodeId ? link.to : link.from;
    return app()?.getNode?.(peerId)?.label || peerId || "?";
  }

  function hwSpeedColor(spd) {
    const s = String(spd || "").toUpperCase();
    if (s.includes("10G")) return SPEED_COLORS["10gbe"];
    if (s.includes("2.5G") || s.includes("5G")) return SPEED_COLORS["2.5gbe"];
    return s.includes("1G") ? "#22c55e" : "#f59e0b";
  }

  const hwText = (hw) => (hw.up ? `${t("upUpper", "UP")} ${hw.speed || ""}${hw.poeWatts ? ` · PoE ${hw.poeWatts} W` : ""}` : (hw.speed || t("downWord", "Down")));

  function portHtml(node, model, idx) {
    const portNum = idx + 1;
    const portWord = t("portWord", "Port");
    const slot = model.slots[idx];
    const link = slot?.link || null;
    const hw = model.hwPorts?.[idx] || null;
    const isSfp = model.sfpFlags[idx] || link?.type === "optical" || Boolean(hw?.sfp);
    const color = link ? (SPEED_COLORS[link.type] || "#38bdf8") : (hw?.up ? hwSpeedColor(hw.speed) : "");
    const sfp = isSfp ? " (SFP)" : "";
    const hwLabel = hw ? `${hw.name || `${portWord} ${portNum}`}: ${hwText(hw)}` : "";
    const tip = link
      ? `${portWord} ${portNum}${sfp}: ${getPeerLabel(node.id, link)} · ${link.label || link.type}${hwLabel ? ` · ${hwLabel}` : ""}${slot.pinned ? t("assignedBracket", " [Assigned]") : t("autoBracket", " [Auto]")}`
      : (hwLabel ? `${hwLabel}${sfp}${t("clickAssignLink", " — click to assign link")}` : `${portWord} ${portNum}${sfp}: ${t("freeClickAssign", "Free — click to assign")}`);
    const cls = ["patch-port", color ? "used" : "free", isSfp ? "sfp" : "", selectedPort?.nodeId === node.id && selectedPort.port === portNum ? "selected-port" : ""].filter(Boolean).join(" ");
    const tag = isSfp ? "SFP" : (link?.type === "poe" ? "PoE" : (hw?.up && hw.speed ? hw.speed : ""));
    return `<button type="button" class="${cls}" data-port="${portNum}" title="${esc(tip)}" ${color ? `style="--port-color:${color}"` : ""}>
      <span>${portNum}</span>
      ${tag ? `<span class="patch-port-tag">${esc(tag)}</span>` : ""}
    </button>`;
  }

  // Below the ports: what the picked port is linked to and which VLANs it carries.
  function pickedPortHtml(node, model) {
    const port = selectedPort?.nodeId === node.id ? selectedPort.port : 0;
    if (!port || port > model.capacity) return "";
    const off = app()?.isReadOnly?.() ? "disabled" : "";
    const slot = model.slots[port - 1];
    const link = slot?.link || null;
    const hw = model.hwPorts?.[port - 1] || null;
    const options = model.links.map((l) => {
      const at = l.from === node.id ? l.srcPort : l.dstPort;
      return `<option value="${esc(l.id)}" ${link?.id === l.id ? "selected" : ""}>${esc(getPeerLabel(node.id, l))} (${esc(l.label || l.type)})${at ? ` [P${esc(at)}]` : ""}</option>`;
    }).join("");
    const vlan = node.portVlans?.[String(port)] || {};
    return `
      <div class="patch-assign-box">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
          <strong>${esc(hw?.name || `${t("portWord", "Port")} ${port}`)}${model.sfpFlags[port - 1] ? " (SFP)" : ""}${hw ? esc(` · ${hwText(hw)}`) : ""}</strong>
          <span style="color:var(--muted);font-size:10.5px">${esc(link
            ? `${getPeerLabel(node.id, link)} · ${slot.pinned ? t("assignedWord", "Assigned") : t("autoWord", "Auto")}`
            : t("emptySlot", "Empty slot"))}</span>
        </div>
        <div class="patch-assign-row">
          <select id="patch-port-link-sel" ${off}>
            <option value="">${esc(t("freeUnassignPort", "— Free / Unassign Port —"))}</option>
            ${options}
          </select>
          ${link ? `<button type="button" class="btn xs" id="btn-patch-open-link" title="${esc(t("openLinkInspector", "Open link in Inspector"))}">${esc(t("editBtn", "🔗 Edit"))}</button>` : ""}
        </div>
        <div class="patch-assign-row" style="margin-top:6px;gap:6px">
          <select id="patch-port-vlan-mode" style="max-width:110px" ${off}>
            <option value="access">${esc(t("portAccessOpt", "Access"))}</option>
            <option value="trunk" ${vlan.mode === "trunk" ? "selected" : ""}>${esc(t("portTrunkOpt", "Trunk"))}</option>
          </select>
          <input id="patch-port-vlan-id" type="text" value="${esc(vlan.vlan || "")}" placeholder="${esc(t("portVlanPh", "VLAN ID (e.g. 10 or 1,10,20)"))}" style="flex:1;min-width:90px" ${off} />
        </div>
      </div>
    `;
  }

  function uplinkHtml(links) {
    const gbps = (type) => (type === "10gbe" || type === "optical") ? 10 : (type === "2.5gbe" ? 2.5 : (type === "wifi" ? 0.5 : 1));
    const speeds = links.map((l) => gbps(l.type));
    const up = speeds.length ? Math.max(...speeds) : 1;
    const down = Math.max(0, speeds.reduce((a, b) => a + b, 0) - up);
    const ratio = down / up;
    return `<div class="kv-box"><div class="kv-row"><span>${esc(t("textMap.Uplink Oversubscription", "Uplink Oversubscription"))}</span><span style="font-weight:600;color:${ratio > 2 ? "var(--amber)" : "var(--green)"}">${down.toFixed(1)}G / ${up.toFixed(1)}G (${ratio.toFixed(1)}×)</span></div></div>`;
  }

  function panelHtml(node) {
    if (!node || !["switch", "unmanaged_switch", "router", "ap", "modem"].includes(node.category)) return "";
    const model = buildSwitchPatchModel(node);
    const pinned = model.slots.filter((s) => s?.pinned).length;
    const free = model.capacity - model.links.length;
    return `
      ${uplinkHtml(model.links)}
      <div class="field">
        <label>${esc(t("switchPatchPanel", "Switch Patch Panel"))} (${model.links.length}/${model.capacity} ${esc(t("linksWord", "links"))}${pinned ? ` · ${pinned} ${esc(t("pinnedWord", "pinned"))}` : ""})</label>
        <div class="patch-panel">
          <div class="patch-head">
            <span>${esc(t("patchClickHint", "Click any port to highlight or assign link"))}</span>
            <span>${free > 0 ? `${free} ${esc(t("freeLower", "free"))}` : esc(t("fullWord", "Full"))}</span>
          </div>
          <div class="patch-strip">${model.slots.map((_, idx) => portHtml(node, model, idx)).join("")}</div>
          ${pickedPortHtml(node, model)}
          ${model.overflow.length ? `<div class="hint" style="color:var(--amber)">${esc(t("patchOverflow", "⚠ {n} connected link(s) exceed {cap}-port capacity.", { n: model.overflow.length, cap: model.capacity }))}</div>` : ""}
        </div>
      </div>
    `;
  }

  // Changes the device as it is on the map now: the panel may still show an older copy of it.
  function change(nodeId, fn) {
    const node = app()?.getNode?.(nodeId);
    if (!node || app().isReadOnly()) return;
    window.LanMapUndo.push(t("editDevice", "Edit Device"));
    fn(node);
    app().saveData();
    app().render();
    app().renderInspector();
  }

  function assignLink(nodeId, port, linkId) {
    change(nodeId, () => {
      const links = app().getData().links.filter((l) => l.from === nodeId || l.to === nodeId);
      const side = (l) => (l.from === nodeId ? "srcPort" : "dstPort");
      for (const l of links) if (Number(l[side(l)]) === port) delete l[side(l)];
      const target = links.find((l) => l.id === linkId);
      if (target) target[side(target)] = port;
      highlightedLink = target ? { nodeId, linkId } : null;
    });
  }

  function bindPanel(container, node) {
    if (!container || !node) return;
    if (highlightedLink?.nodeId !== node.id) highlightedLink = null;
    if (selectedPort?.nodeId !== node.id) selectedPort = null;
    const ports = container.querySelectorAll(".patch-port[data-port]");
    if (!ports.length) return;
    const model = buildSwitchPatchModel(node);
    const linkAt = (port) => model.slots[port - 1]?.link || null;
    ports.forEach((btn) => btn.addEventListener("click", () => {
      const port = Number(btn.dataset.port);
      selectedPort = { nodeId: node.id, port };
      highlightedLink = linkAt(port) ? { nodeId: node.id, linkId: linkAt(port).id } : null;
      app().render();
      app().renderInspector();
    }));
    if (!selectedPort) return;
    const { port } = selectedPort;
    container.querySelector("#patch-port-link-sel")?.addEventListener("change", (e) => assignLink(node.id, port, e.target.value));
    container.querySelector("#btn-patch-open-link")?.addEventListener("click", () => {
      const link = linkAt(port);
      if (!link) return;
      highlightedLink = null;
      selectedPort = null;
      app().setSelected({ kind: "link", id: link.id });
      app().render();
      app().renderInspector();
    });
    const mode = container.querySelector("#patch-port-vlan-mode");
    const ids = container.querySelector("#patch-port-vlan-id");
    const saveVlan = () => {
      const vlan = ids.value.trim();
      const old = app()?.getNode?.(node.id)?.portVlans?.[String(port)];
      if ((old?.vlan || "") === vlan && (!vlan || old.mode === mode.value)) return;
      change(node.id, (now) => {
        now.portVlans = Object.assign({}, now.portVlans);
        if (vlan) now.portVlans[String(port)] = { mode: mode.value === "trunk" ? "trunk" : "access", vlan };
        else delete now.portVlans[String(port)];
      });
    };
    mode?.addEventListener("change", saveVlan);
    ids?.addEventListener("change", saveVlan);
  }

  window.LanMapPatchPanel = { html: panelHtml, bind: bindPanel, isHighlighted };
})();
