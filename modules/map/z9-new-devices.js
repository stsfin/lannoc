/* Z9 Control Center — The list of devices found on the network that are not on the map yet. */
(() => {
  "use strict";

  const { esc } = window.Z9Core;
  const P = window.Z9Page;
  const { S, isReadOnly, pushUndoState, newDevTray, formatScanTime, getNode, flashBanner, saveData, render } = P;

  function knownMacSet() {
    const s = new Set();
    for (const n of S.data.nodes) {
      for (const m of (n.macs || [])) s.add(String(m).toUpperCase());
      if (n.mac) {
        for (const p of String(n.mac).split(/[/,;\s]+/)) {
          if (p.trim()) s.add(p.trim().toUpperCase());
        }
      }
    }
    return s;
  }

  function pruneDiscoveredMacs() {
    const known = knownMacSet();
    S.discoveredNewMacs = S.discoveredNewMacs.filter(d => !d.mac || !known.has(String(d.mac).toUpperCase()));
  }

  const GENERIC_VENDOR_RE = /^(Unknown|Unknown Vendor|Private \/ Randomized MAC)$/i;
  const BRAND_DEVICE_RULES = [
    { re: /\bapple\b/i, category: "pc", icon: "apple" },
    { re: /raspberry\s*pi/i, category: "cluster", icon: "cluster" },
    { re: /\basustek\b|\basus\b/i, category: (host) => (/router|aimesh|zenwifi|\b(?:rt|gt|xt|et|rp)-/i.test(host) ? "ap" : "pc"), icon: "asus" },
    { re: /\bgoogle\b/i, category: "google", icon: "google" },
    { re: /playstation|\bsony\b/i, category: "media", icon: "playstation" },
    { re: /\bnintendo\b/i, category: "media", icon: "nintendo" },
    { re: /\b(?:espressif|tuya|shelly|philips|signify|airthings|roborock|ikea)\b/i, category: "iot" }
  ];

  function isGenericVendor(v) {
    const s = String(v || "").trim();
    return !s || GENERIC_VENDOR_RE.test(s);
  }

  function inferDeviceCategoryAndIcon(brandText, hostname, isRandomized) {
    const text = String(brandText || "");
    const host = String(hostname || "");
    for (const rule of BRAND_DEVICE_RULES) {
      if (rule.re.test(text)) {
        const category = typeof rule.category === "function" ? rule.category(host) : rule.category;
        return { category, icon: rule.icon || "" };
      }
    }
    return { category: isRandomized ? "pc" : "unknown", icon: "" };
  }

  function addDiscoveredDevice(dev) {
    if (isReadOnly()) return;
    pruneDiscoveredMacs();
    const mac = String(dev.mac || "").toUpperCase();
    const ip = (dev.ips || [])[0] || "";
    const slug = ip ? ip.split(".").pop() : mac.slice(-5).replace(":", "").toLowerCase();
    const id = `dev-${slug}-${mac.slice(-5).replace(":", "").toLowerCase()}`;
    const rawVendor = String(dev.vendor || "").trim();
    const resolvedVendor = isGenericVendor(rawVendor)
      ? (dev.macInfo?.company || rawVendor || "Unknown")
      : rawVendor;
    const baseName = dev.hostname || (!isGenericVendor(resolvedVendor) ? resolvedVendor : "New Device");
    const label = ip ? `${baseName} (.${slug})` : baseName;
    const brandText = [dev.macInfo?.company, rawVendor, resolvedVendor].filter(Boolean).join(" ");
    const guessed = inferDeviceCategoryAndIcon(brandText, dev.hostname || "", Boolean(dev.randomized || dev.macInfo?.isRand));
    if (dev.category) guessed.category = dev.category;  // the device has said what it is

    // Pick a free non-overlapping slot in bottom area
    let px = 1540, py = 1300;
    const isTaken = (x, y) => S.data.nodes.some(n => Math.abs(n.x - x) < 160 && Math.abs(n.y - y) < 60);
    while (isTaken(px, py)) {
      px += 180;
      if (px > 2200) { px = 1160; py += 115; }
    }

    const newNode = {
      id,
      label,
      category: guessed.category,
      discovered: true,
      confirmed: false,
      ips: [...(dev.ips || [])],
      mac,
      macs: mac ? [mac] : [],
      macIpMap: mac ? { [mac]: [...(dev.ips || [])] } : {},
      vendor: resolvedVendor,
      ports: [],
      pingMs: dev.pingMs ?? null,
      room: dev.randomized ? "Mobile" : "",
      notes: `Added from live quick-scan on ${formatScanTime(dev.seenAt || S.data.meta?.scannedAt)}.`,
      lastSeen: dev.seenAt || new Date().toISOString(),
      online: true,
      x: px,
      y: py
    };
    if (dev.ipv6?.length) {
      newNode.ipv6Found = [...dev.ipv6];
      newNode.ipv6SeenAt = newNode.lastSeen;
    }
    if (guessed.icon) newNode.icon = guessed.icon;
    if (dev.macInfo) newNode.macInfo = dev.macInfo;
    if (dev.model) newNode.model = dev.model;
    pushUndoState(window.Z9Core.t("hwAdd", "Add device"));
    S.data.nodes.push(newNode);
    const gw = getNode("gw-1") || S.data.nodes.find((n) => n.category === "router") || S.data.nodes[0];
    if (gw) {
      S.data.links.push({
        id: `l-${id}-${Date.now()}`,
        from: gw.id,
        to: id,
        type: "wifi",
        label: "New?",
        confirmed: false
      });
    }
    S.discoveredNewMacs = S.discoveredNewMacs.filter((d) => d !== dev && (!mac || String(d.mac || "").toUpperCase() !== mac));
    S.selected = { kind: "node", id };
    saveData(true);
    renderNewDevices();
    render();
    P.renderInspector();
    flashBanner(window.Z9Core.t("mapDevAdded", "Added {name}. Check its details in the side panel and save the map.", { name: label }), 5000);
    window.Z9Merge?.checkAndPrompt?.({ focusNodeId: id });
  }

  function renderNewDevices() {
    pruneDiscoveredMacs();
    if (!S.discoveredNewMacs.length) {
      newDevTray.classList.add("hidden");
      newDevTray.innerHTML = "";
      return;
    }
    newDevTray.classList.remove("hidden");
    const t = (k, fb) => (window.Z9I18n?.t?.(k, fb) || fb);
    const itemsHtml = S.discoveredNewMacs.map((d, idx) => {
      const ipStr = [...(d.ips || []), ...(d.ipv6 || [])].join(", ") || "No IP";
      const sub = [ipStr, d.mac, d.hostname, d.model].filter(Boolean).join(" · ");
      const rawVendor = !isGenericVendor(d.vendor)
        ? d.vendor
        : (d.macInfo?.company || d.vendor || "Unknown Device");
      const displayVendor = rawVendor === "Private / Randomized MAC"
        ? t("ui.privateRandMac", "Private / Randomized MAC")
        : rawVendor;
      const countryBadge = d.macInfo?.country
        ? ` <span class="mac-pill">[${esc(d.macInfo.country)}]</span>`
        : "";
      return `<div class="new-dev-item">
        <div style="font-weight:600">${esc(displayVendor)}${countryBadge}</div>
        <div class="new-dev-meta">${esc(sub)}</div>
        <div class="new-dev-actions">
          <button class="btn xs primary add-new-dev" data-idx="${idx}">${esc(t("ui.addToMapBtn", "＋ Add to Map"))}</button>
          <button class="btn xs dismiss-new-dev" data-idx="${idx}">${esc(t("ui.dismissBtn", "Dismiss"))}</button>
        </div>
      </div>`;
    }).join("");
    const hdrText = S.discoveredNewMacs.length === 1
      ? t("ui.newUnmappedSingular", "New Unmapped Device")
      : t("ui.newUnmappedPlural", "New Unmapped Devices");
    let newDevCollapsed = false;
    try { newDevCollapsed = localStorage.getItem("z9_newdev_collapsed_v1") === "1"; } catch (_) {}
    const bellSvg = window.Z9Icons?.svgIcon ? `<span style="color:var(--amber,#fbbf24);display:inline-flex;margin-inline-end:4px">${window.Z9Icons.svgIcon("bell", 14, true)}</span>` : "";
    newDevTray.innerHTML = `
      <div class="new-dev-head" style="display:flex;align-items:center;justify-content:space-between;gap:6px">
        <span style="display:inline-flex;align-items:center">${bellSvg}${S.discoveredNewMacs.length} ${esc(hdrText)}</span>
        <span style="display:inline-flex;gap:4px;align-items:center">
          <button type="button" class="btn xs" id="btn-dismiss-all-new">${esc(t("ui.clearBtn", "Clear"))}</button>
          <button type="button" class="btn xs" id="btn-collapse-new-dev" title="Collapse / Expand">${newDevCollapsed ? "+" : "−"}</button>
        </span>
      </div>
      <div class="new-dev-body" id="new-dev-body" style="${newDevCollapsed ? "display:none" : "display:flex;flex-direction:column;gap:8px"}">${itemsHtml}</div>
    `;
    document.getElementById("btn-collapse-new-dev")?.addEventListener("click", (ev) => {
      newDevCollapsed = !newDevCollapsed;
      try { localStorage.setItem("z9_newdev_collapsed_v1", newDevCollapsed ? "1" : "0"); } catch (_) {}
      const bodyEl = document.getElementById("new-dev-body");
      if (bodyEl) bodyEl.style.display = newDevCollapsed ? "none" : "flex";
      ev.currentTarget.textContent = newDevCollapsed ? "+" : "−";
    });
    newDevTray.querySelectorAll(".add-new-dev").forEach(btn => {
      btn.addEventListener("click", () => {
        const dev = S.discoveredNewMacs[Number(btn.dataset.idx)];
        if (dev) addDiscoveredDevice(dev);
      });
    });
    newDevTray.querySelectorAll(".dismiss-new-dev").forEach(btn => {
      btn.addEventListener("click", () => {
        S.discoveredNewMacs.splice(Number(btn.dataset.idx), 1);
        renderNewDevices();
        if (!S.selected) P.renderInspector();
      });
    });
    document.getElementById("btn-dismiss-all-new").addEventListener("click", () => {
      S.discoveredNewMacs = [];
      renderNewDevices();
      if (!S.selected) P.renderInspector();
    });
  }

  Object.assign(P, { pruneDiscoveredMacs, isGenericVendor, renderNewDevices });
})();
