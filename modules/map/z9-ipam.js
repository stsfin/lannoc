/* Z9 Control Center — The IPAM tab: every address of a subnet, with the free ones, the conflicts and the DHCP range. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  function isValidIpv4(ip) {
    const m = String(ip || "").trim().match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
    if (!m) return false;
    for (let i = 1; i <= 4; i++) {
      const oct = Number(m[i]);
      if (oct < 0 || oct > 255) return false;
    }
    return true;
  }

  function getSubnetPrefix(data) {
    const raw = String(data?.meta?.subnet || "").trim();
    const m = raw.match(/^(\d{1,3}\.\d{1,3}\.\d{1,3})(?:\.\d{1,3})?(?:\/\d{1,2})?$/);
    if (m) return m[1];
    const gw = String(data?.meta?.gateway || "").trim();
    const gm = gw.match(/^(\d{1,3}\.\d{1,3}\.\d{1,3})\.\d{1,3}$/);
    return gm ? gm[1] : "";
  }

  function parseDhcpPool(routerMeta, prefix) {
    const pool = routerMeta?.dhcpPool;
    if (!pool || typeof pool !== "object") return null;
    const parseOctet = (val) => {
      if (typeof val === "number" && val >= 1 && val <= 254) return Math.floor(val);
      const s = String(val || "").trim();
      if (/^\d{1,3}$/.test(s)) {
        const n = Number(s);
        return n >= 1 && n <= 254 ? n : null;
      }
      if (s.startsWith(prefix + ".")) {
        const n = Number(s.slice(prefix.length + 1));
        return Number.isInteger(n) && n >= 1 && n <= 254 ? n : null;
      }
      return null;
    };
    const startOct = parseOctet(pool.start);
    const endOct = parseOctet(pool.end);
    if (!startOct || !endOct) return null;
    return {
      startOctet: Math.min(startOct, endOct),
      endOctet: Math.max(startOct, endOct),
      startIp: `${prefix}.${Math.min(startOct, endOct)}`,
      endIp: `${prefix}.${Math.max(startOct, endOct)}`
    };
  }

  let ipamSelectedBlock = 0;

  function ipToInt(ip) {
    const p = String(ip || "").trim().split(".");
    if (p.length !== 4) return null;
    let v = 0;
    for (let i = 0; i < 4; i++) {
      const o = Number(p[i]);
      if (!Number.isInteger(o) || o < 0 || o > 255) return null;
      v = ((v << 8) | o) >>> 0;
    }
    return v;
  }

  function intToIp(num) {
    return [
      (num >>> 24) & 255,
      (num >>> 16) & 255,
      (num >>> 8) & 255,
      num & 255
    ].join(".");
  }

  function parseCidr(cidrStr) {
    const m = String(cidrStr || "").trim().match(/^(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\/(\d{1,2})$/);
    if (!m) return null;
    const rawInt = ipToInt(m[1]);
    const maskLen = Number(m[2]);
    // /8 to /32 (it silently dropped anything shorter than /16 and rejected /31 and /32)
    if (rawInt === null || !Number.isInteger(maskLen) || maskLen < 8 || maskLen > 32) return null;
    const mask = maskLen === 0 ? 0 : (0xffffffff << (32 - maskLen)) >>> 0;
    const netInt = (rawInt & mask) >>> 0;
    const size = Math.pow(2, 32 - maskLen);
    const bcastInt = (netInt + size - 1) >>> 0;
    const p2p = maskLen >= 31; // /31 point-to-point and /32 host routes have no network / broadcast address
    return {
      cidr: `${intToIp(netInt)}/${maskLen}`,
      maskLen,
      netInt,
      bcastInt,
      firstHostInt: p2p ? netInt : (netInt + 1) >>> 0,
      lastHostInt: p2p ? bcastInt : (bcastInt - 1) >>> 0,
      totalHosts: p2p ? size : Math.max(0, size - 2),
      basePrefix: intToIp(netInt).split(".").slice(0, 3).join(".")
    };
  }

  // The eight numbers of an IPv6 address, or null.
  function ipv6Parts(ip) {
    const s = String(ip || "").trim().toLowerCase();
    if (!/^[0-9a-f:]+$/.test(s)) return null;
    const [head, tail, more] = s.split("::");
    if (more !== undefined) return null;
    const words = (x) => (x ? x.split(":") : []);
    const h = words(head), rest = words(tail);
    const gap = 8 - h.length - rest.length;
    if (tail === undefined ? gap !== 0 : gap < 1) return null;
    const out = [...h, ...Array(tail === undefined ? 0 : gap).fill("0"), ...rest].map((w) => (/^[0-9a-f]{1,4}$/.test(w) ? parseInt(w, 16) : NaN));
    return out.some(Number.isNaN) ? null : out;
  }

  const sameNetwork = (a, b, bits) => a.every((v, i) => {
    const n = Math.max(0, Math.min(16, bits - i * 16));
    return (v >> (16 - n)) === (b[i] >> (16 - n));
  });

  // Every IPv6 address of the map under its network: those of Settings by name, all others by their /64.
  function renderIpv6Networks(data, configuredNets, gridEl, summaryEl) {
    const groups = configuredNets.map((n) => {
      const [ip, bits] = String(n.ipv6Cidr || "").split("/");
      return { cidr: n.ipv6Cidr, name: n.name || "", parts: ipv6Parts(ip), bits: bits === undefined ? 64 : Number(bits), cells: [] };
    }).filter((g) => g.parts && g.bits >= 0 && g.bits <= 128).sort((a, b) => b.bits - a.bits);
    const place = (addrs, cell) => {
      const byGroup = new Map();
      for (const addr of new Set(addrs.map((a) => String(a || "").trim()).filter((a) => a.includes(":")))) {
        const parts = ipv6Parts(addr) || [0, 0, 0, 0, 0, 0, 0, 0];
        let g = groups.find((x) => sameNetwork(parts, x.parts, x.bits));
        if (!g) {
          const p = parts.slice(0, 4);
          while (p.length && p[p.length - 1] === 0) p.pop();
          g = { cidr: `${p.map((v) => v.toString(16)).join(":")}::/64`, name: "", parts, bits: 64, cells: [] };
          groups.push(g);
        }
        byGroup.set(g, [...(byGroup.get(g) || []), addr]);
      }
      for (const [g, list] of byGroup) g.cells.push(cell(list));
      return byGroup.size ? 1 : 0;
    };
    const box = (cls, attrs, title, badge, list) => `
      <button type="button" class="ipam-cell ${cls}" ${attrs} style="grid-column:span 2;text-align:left">
        <div class="ipam-cell-top"><span class="ipam-oct">${esc(title)}</span>${badge ? `<span class="ipam-badges">${esc(badge)}</span>` : ""}</div>
        <div class="ipam-cell-lbl" style="font-family:monospace;font-size:10px">${list.map((a) => esc(a)).join("<br/>")}</div>
      </button>`;
    let devices = 0, unmapped = 0;
    for (const n of (data.nodes || [])) {
      devices += place([...(n.ipv6 || []), ...(n.ipv6Found || []), ...(n.ips || [])],
        (list) => box(n.online === false ? "ip-offline" : "ip-online", `data-nid="${esc(n.id)}"`, n.label || n.id, n.site, list));
    }
    for (const d of (window.LanMapApp?.getDiscoveredNewMacs?.() || [])) {
      unmapped += place(d.ipv6 || [], (list) => box("ip-unmapped", `data-unmapped-ip="${esc(list[0])}" title="${esc(t("ui.unmappedActiveDev", "Unmapped active device:"))} ${esc(d.mac || "")}"`,
        d.hostname || d.macInfo?.company || d.vendor || d.mac, "", list));
    }
    if (summaryEl) {
      summaryEl.classList.add("ipam-summary");
      summaryEl.innerHTML = `<span><b>IPv6</b></span><span>${esc(t("ui.devices", "devices"))}: <b>${devices}</b></span>`
        + `<span>${esc(t("ui.unmapped", "Unmapped"))}: <b style="color:${unmapped ? "var(--amber)" : "inherit"}">${unmapped}</b></span>`;
    }
    const shown = groups.filter((g) => g.cells.length || g.name);
    gridEl.innerHTML = shown.length
      ? shown.map((g) => `<div style="grid-column:1/-1;margin-top:6px"><b>${esc(g.name || g.cidr)}</b>${g.name ? ` <code>${esc(g.cidr)}</code>` : ""} <span class="badge">${g.cells.length}</span></div>${g.cells.join("")}`).join("")
      : `<div class="hint" style="grid-column:1/-1;padding:18px;text-align:center">${esc(t("ui.noIpv6Assigned", "No IPv6 addresses assigned to devices yet. Edit any device in the Inspector to add IPv6 addresses."))}</div>`;
  }

  function renderIpamGrid() {
    const gridEl = byId("ipam-grid");
    const summaryEl = byId("ipam-summary");
    if (!gridEl) return;
    const ipv6On = Boolean(window.LanMapApp?.isIpv6Enabled?.());

    let pagerEl = byId("ipam-block-pager");
    if (!pagerEl && gridEl.parentNode) {
      pagerEl = document.createElement("div");
      pagerEl.id = "ipam-block-pager";
      pagerEl.style.cssText = "display:none;flex-wrap:wrap;gap:6px;margin-bottom:10px";
      gridEl.parentNode.insertBefore(pagerEl, gridEl);
    }

    const data = window.LanMapApp?.getData?.() || { meta: {}, nodes: [], links: [] };
    const defaultPrefix = getSubnetPrefix(data);
    const configuredNets = Array.isArray(data.meta?.networks) ? data.meta.networks : [];
    const entries = [];
    const seenCidrs = new Set();
    const parsedConfigured = [];

    for (const net of configuredNets) {
      const p = parseCidr(net?.cidr);
      if (!p || seenCidrs.has(p.cidr)) continue;
      seenCidrs.add(p.cidr);
      parsedConfigured.push(p);
      entries.push({
        value: p.cidr,
        label: `${net.name || p.cidr} — ${p.cidr}${net.site ? ` (${net.site})` : ""}`,
        meta: net,
        parsed: p
      });
    }

    const isCoveredByConfigured = (ipInt) => parsedConfigured.some(p => ipInt >= p.netInt && ipInt <= p.bcastInt);
    const autoPrefixes = new Set();
    const defInt = defaultPrefix ? ipToInt(`${defaultPrefix}.1`) : null;
    if (defInt !== null && !isCoveredByConfigured(defInt)) autoPrefixes.add(defaultPrefix);
    for (const n of (data.nodes || [])) {
      for (const rawIp of (n.ips || [])) {
        const ip = String(rawIp || "").trim();
        if (isValidIpv4(ip)) {
          const iv = ipToInt(ip);
          if (iv !== null && !isCoveredByConfigured(iv)) {
            autoPrefixes.add(ip.split(".").slice(0, 3).join("."));
          }
        }
      }
    }
    for (const pfx of [...autoPrefixes].sort()) {
      const cidr = `${pfx}.0/24`;
      if (seenCidrs.has(cidr)) continue;
      seenCidrs.add(cidr);
      const p = parseCidr(cidr);
      entries.push({ value: cidr, label: cidr, meta: null, parsed: p });
    }
    if (!entries.length && !ipv6On) {
      byId("ipam-subnet-select")?.replaceChildren();
      if (summaryEl) summaryEl.textContent = "";
      pagerEl.style.display = "none";
      gridEl.innerHTML = `<div class="hint" style="grid-column:1/-1;padding:18px;text-align:center">${esc(t("ui.ipamNoNetwork", "No network is known yet. Scan the network, or add a device with an IP address."))}</div>`;
      return;
    }

    const subnetSel = byId("ipam-subnet-select");
    const firstVal = entries[0]?.value || "__ipv6__";
    let selectedVal = firstVal;
    if (subnetSel) {
      const prevVal = subnetSel.value;
      const opts = entries.map(e => `<option value="${esc(e.value)}">${esc(e.label)}</option>`);
      if (ipv6On) {
        opts.push(`<option value="__ipv6__">🌐 ${esc(t("ui.ipv6Addresses", "IPv6 Addresses"))}</option>`);
      }
      subnetSel.innerHTML = opts.join("");
      const validSet = new Set(entries.map(e => e.value));
      if (ipv6On) validSet.add("__ipv6__");
      selectedVal = (prevVal && validSet.has(prevVal)) ? prevVal : firstVal;
      subnetSel.value = selectedVal;
      if (!subnetSel.dataset.bound) {
        subnetSel.dataset.bound = "1";
        subnetSel.addEventListener("change", () => { ipamSelectedBlock = 0; renderIpamGrid(); });
      }
    }

    if (selectedVal === "__ipv6__" && ipv6On) {
      if (pagerEl) pagerEl.style.display = "none";
      renderIpv6Networks(data, configuredNets, gridEl, summaryEl);
      return;
    }

    const activeEntry = entries.find(e => e.value === selectedVal) || entries[0];
    const cidrObj = activeEntry.parsed;
    const netMeta = activeEntry.meta;
    const prefix = cidrObj.basePrefix;
    const routerMeta = window.LanMapDhcp.router(data);
    const dhcpPool = cidrObj.maskLen === 24 ? parseDhcpPool(routerMeta, prefix) : null;
    const filterVal = byId("ipam-filter")?.value || "all";

    const nodesByIp = new Map();
    const outOfSubnetNodes = [];
    for (const node of (data.nodes || [])) {
      const seenIpForNode = new Set();
      for (const rawIp of (node.ips || [])) {
        const ip = String(rawIp || "").trim();
        if (!ip || seenIpForNode.has(ip)) continue;
        seenIpForNode.add(ip);
        const iv = ipToInt(ip);
        if (iv !== null && iv >= cidrObj.netInt && iv <= cidrObj.bcastInt) {
          if (!nodesByIp.has(ip)) nodesByIp.set(ip, []);
          nodesByIp.get(ip).push(node);
        } else if (isValidIpv4(ip)) {
          outOfSubnetNodes.push({ ip, node });
        }
      }
    }

    const newMacs = window.LanMapApp?.getDiscoveredNewMacs?.() || [];
    const unmappedByIp = new Map();
    for (const dev of newMacs) {
      for (const rawIp of (dev?.ips || [])) {
        const ip = String(rawIp || "").trim();
        const iv = ipToInt(ip);
        if (iv === null || iv < cidrObj.netInt || iv > cidrObj.bcastInt) continue;
        if (!unmappedByIp.has(ip)) unmappedByIp.set(ip, []);
        unmappedByIp.get(ip).push(dev);
      }
    }

    let usedCount = 0;
    let freeCount = 0;
    let offlineCount = 0;
    let conflictCount = 0;
    let unmappedCount = 0;
    let staticCount = 0;

    // Count from the address maps instead of walking every host, so a /16 or larger stays fast.
    const inHosts = (ip) => { const iv = ipToInt(ip); return iv !== null && iv >= cidrObj.firstHostInt && iv <= cidrObj.lastHostInt; };
    for (const [ip, mapped] of nodesByIp) {
      if (!inHosts(ip)) continue;
      usedCount++;
      if (mapped.length >= 2) conflictCount++;
      if (mapped.every(n => n.online === false)) offlineCount++;
      if (mapped.some(n => window.LanMapDhcp.isStatic(n, routerMeta) === true)) staticCount++;
    }
    for (const ip of unmappedByIp.keys()) {
      if (inHosts(ip) && !nodesByIp.has(ip)) unmappedCount++;
    }
    freeCount = Math.max(0, cidrObj.totalHosts - usedCount - unmappedCount);

    let rangeStart = cidrObj.firstHostInt;
    let rangeEnd = cidrObj.lastHostInt;
    if (pagerEl) {
      if (cidrObj.totalHosts > 254) {
        const numBlocks = Math.ceil((cidrObj.bcastInt - cidrObj.netInt + 1) / 256);
        if (ipamSelectedBlock >= numBlocks) ipamSelectedBlock = 0;
        const blockStart = (cidrObj.netInt + ipamSelectedBlock * 256) >>> 0;
        // whole block (.0–.255 are ordinary hosts inside a /23 or larger); only the network's own first/last are left out
        rangeStart = Math.max(cidrObj.firstHostInt, blockStart);
        rangeEnd = Math.min(cidrObj.lastHostInt, (blockStart + 255) >>> 0);
        const usedPerBlock = new Map();
        for (const ip of nodesByIp.keys()) {
          const iv = ipToInt(ip);
          if (iv === null || iv < cidrObj.netInt || iv > cidrObj.bcastInt) continue;
          const b = Math.floor((iv - cidrObj.netInt) / 256);
          usedPerBlock.set(b, (usedPerBlock.get(b) || 0) + 1);
        }
        const blkLabel = (b) => {
          const bPfx = intToIp((cidrObj.netInt + b * 256) >>> 0).split(".").slice(0, 3).join(".");
          const u = usedPerBlock.get(b) || 0;
          return `${bPfx}.0/24${u ? ` (${u})` : ""}`;
        };
        if (numBlocks <= 32) {
          const pills = [];
          for (let b = 0; b < numBlocks; b++) {
            pills.push(`<button type="button" class="btn xs${b === ipamSelectedBlock ? " primary" : ""}" data-ipam-blk="${b}">${esc(blkLabel(b))}</button>`);
          }
          pagerEl.innerHTML = pills.join("");
        } else {
          // more than 32 blocks used to leave the rest unreachable: step through them, or pick one that is in use
          const usedBlocks = [...usedPerBlock.keys()].sort((a, b) => a - b).slice(0, 2000);
          pagerEl.innerHTML = `
            <button type="button" class="btn xs" data-ipam-blk="${Math.max(0, ipamSelectedBlock - 1)}" ${ipamSelectedBlock <= 0 ? "disabled" : ""}>◀</button>
            <span class="hint" style="margin:0 4px;font-family:ui-monospace,monospace">${esc(blkLabel(ipamSelectedBlock))} · ${ipamSelectedBlock + 1} / ${numBlocks}</span>
            <button type="button" class="btn xs" data-ipam-blk="${Math.min(numBlocks - 1, ipamSelectedBlock + 1)}" ${ipamSelectedBlock >= numBlocks - 1 ? "disabled" : ""}>▶</button>
            ${usedBlocks.length ? `<select class="btn xs" data-ipam-blk-sel aria-label="/24">${usedBlocks.map((b) => `<option value="${b}" ${b === ipamSelectedBlock ? "selected" : ""}>${esc(blkLabel(b))}</option>`).join("")}</select>` : ""}`;
          pagerEl.querySelector("[data-ipam-blk-sel]")?.addEventListener("change", (ev) => {
            ipamSelectedBlock = Number(ev.target.value) || 0;
            renderIpamGrid();
          });
        }
        pagerEl.style.display = "flex";
        pagerEl.querySelectorAll("button[data-ipam-blk]").forEach(btn => {
          btn.addEventListener("click", () => {
            ipamSelectedBlock = Number(btn.dataset.ipamBlk) || 0;
            renderIpamGrid();
          });
        });
      } else {
        pagerEl.style.display = "none";
      }
    }

    const cells = [];
    for (let iv = rangeStart; iv <= rangeEnd; iv++) {
      const fullIp = intToIp(iv);
      const oct = iv & 255;
      const mapped = nodesByIp.get(fullIp) || [];
      const unmapped = unmappedByIp.get(fullIp) || [];
      const inPool = Boolean(dhcpPool && oct >= dhcpPool.startOctet && oct <= dhcpPool.endOctet);
      const hasStatic = mapped.some(n => window.LanMapDhcp.isStatic(n, routerMeta) === true);
      const hasDynamicFlag = mapped.some(n => window.LanMapDhcp.isStatic(n, routerMeta) === false);
      const hasPortForward = mapped.some(n => Array.isArray(n.portForwards) && n.portForwards.length > 0);

      let kind = "free";
      if (mapped.length >= 2) {
        kind = "conflict";
      } else if (mapped.length === 1) {
        kind = mapped[0].online === false ? "offline" : "online";
      } else if (unmapped.length > 0) {
        kind = "unmapped";
      }

      let visible = true;
      if (filterVal === "used") visible = mapped.length > 0 || unmapped.length > 0;
      else if (filterVal === "free") visible = kind === "free";
      else if (filterVal === "offline") visible = mapped.some(n => n.online === false);
      else if (filterVal === "conflicts") visible = kind === "conflict";
      else if (filterVal === "dhcp") {
        visible = unmapped.length > 0 || hasDynamicFlag || (inPool && !hasStatic);
      }
      if (!visible) continue;

      const statusCls = kind === "conflict"
        ? "ip-conflict"
        : (kind === "online"
          ? "ip-online"
          : (kind === "offline"
            ? "ip-offline"
            : (kind === "unmapped" ? "ip-unmapped" : "ip-free")));

      let subLabel = t("ui.free", "Free");
      let tipParts = [fullIp];
      let attrs = `data-ip="${esc(fullIp)}" data-octet="${oct}"`;

      if (kind === "conflict") {
        const names = mapped.map(n => n.label || n.id);
        subLabel = t("ui.ipamConflictSub", "⚠ {n}x Conflict").replace("{n}", String(mapped.length));
        tipParts.push(`${t("ui.ipamConflictUpper", "CONFLICT:")} ${names.join(" / ")}`);
        attrs += ` data-nid="${esc(mapped[0].id)}" data-conflict="${esc(names.join(", "))}"`;
      } else if (mapped.length === 1) {
        const n = mapped[0];
        subLabel = n.label || n.id;
        tipParts.push(n.label || n.id);
        if (n.vendor) tipParts.push(n.vendor);
        if (n.mac) tipParts.push(n.mac);
        tipParts.push(n.online === false ? t("ui.offlineWord", "Offline") : (n.online === true ? t("ui.onlineWord", "Online") : t("ui.mappedWord", "Mapped")));
        if (hasStatic) tipParts.push(t("ui.staticDhcp", "Static DHCP"));
        else if (hasDynamicFlag) tipParts.push(t("ui.dynamicDhcp", "Dynamic DHCP"));
        if (hasPortForward) tipParts.push(t("ui.portForwardsCount", "{n} port forward(s)").replace("{n}", String(n.portForwards.length)));
        attrs += ` data-nid="${esc(n.id)}"`;
      } else if (unmapped.length > 0) {
        const d = unmapped[0];
        subLabel = d.hostname || d.macInfo?.company || d.vendor || d.mac || t("ui.newMacWord", "New MAC");
        tipParts.push(`${t("ui.unmappedActiveDev", "Unmapped active device:")} ${subLabel}`, d.mac || "");
        attrs += ` data-unmapped-ip="${esc(fullIp)}"`;
      } else {
        tipParts.push(inPool ? t("ui.freeInDhcpPool", "Free (inside DHCP pool)") : t("ui.freeIpClickAdd", "Free IP — click to add device"));
        attrs += ` data-free-ip="${esc(fullIp)}"`;
      }

      if (inPool) tipParts.push(`${t("ui.dhcpPoolLabel", "DHCP Pool")} (${dhcpPool.startIp}–${dhcpPool.endIp})`);

      const badgeIcons = [
        hasStatic ? `<span title="${esc(t("ui.staticDhcpResTitle", "Static DHCP Reservation"))}">📌</span>` : "",
        hasPortForward ? `<span title="${esc(t("ui.hasPortFwdTitle", "Has Port Forwarding Rule"))}">🌍</span>` : ""
      ].filter(Boolean).join("");

      cells.push(`
        <button type="button" class="ipam-cell ${statusCls}${inPool ? " in-pool" : ""}" ${attrs} title="${esc(tipParts.filter(Boolean).join(" · "))}">
          <div class="ipam-cell-top">
            <span class="ipam-oct">.${oct}</span>
            ${badgeIcons ? `<span class="ipam-badges">${badgeIcons}</span>` : ""}
          </div>
          <div class="ipam-cell-lbl">${esc(subLabel)}</div>
        </button>
      `);
    }

    if (summaryEl) {
      const chips = [
        `<span><b>${esc(cidrObj.cidr)}</b>${netMeta?.name ? ` · ${esc(netMeta.name)}` : ""}</span>`,
        netMeta?.site ? `<span>${esc(t("ui.siteLabel", "Site"))}: <b>${esc(netMeta.site)}</b></span>` : "",
        netMeta?.vlan ? `<span>VLAN: <b>${esc(netMeta.vlan)}</b></span>` : "",
        netMeta?.gateway ? `<span>GW: <b>${esc(netMeta.gateway)}</b></span>` : "",
        `<span>${esc(t("ui.used", "Used"))}: <b style="color:var(--green)">${usedCount}</b></span>`,
        `<span>${esc(t("ui.free", "Free"))}: <b>${freeCount}</b></span>`,
        `<span>${esc(t("ui.offline", "Offline"))}: <b style="color:${offlineCount ? "var(--red)" : "inherit"}">${offlineCount}</b></span>`,
        `<span>${esc(t("ui.conflicts", "Conflicts"))}: <b style="color:${conflictCount ? "var(--red)" : "inherit"}">${conflictCount}</b></span>`,
        `<span>${esc(t("ui.unmapped", "Unmapped"))}: <b style="color:${unmappedCount ? "var(--amber)" : "inherit"}">${unmappedCount}</b></span>`,
        `<span>${esc(t("ui.staticDhcp", "Static DHCP"))}: <b>${staticCount}</b></span>`
      ].filter(Boolean);
      if (dhcpPool) {
        chips.push(`<span>${esc(t("ui.dhcpPoolLabel", "DHCP Pool"))}: <b>${esc(dhcpPool.startIp)} – ${esc(dhcpPool.endIp)}</b></span>`);
      }
      if (outOfSubnetNodes.length) {
        chips.push(`<span title="${esc(outOfSubnetNodes.map(x => `${x.node.label}: ${x.ip}`).join(", "))}">${esc(t("ui.otherSubnets", "Other subnets"))}: <b>${outOfSubnetNodes.length}</b></span>`);
      }
      summaryEl.classList.add("ipam-summary");
      summaryEl.innerHTML = chips.join("");
    }

    gridEl.innerHTML = cells.length
      ? cells.join("")
      : `<div class="hint" style="grid-column:1/-1;padding:18px;text-align:center">${esc(t("ui.noIpamMatch", "No IP addresses match the selected IPAM filter."))}</div>`;
  }

  const ipamFilter = byId("ipam-filter");
  if (ipamFilter) ipamFilter.addEventListener("change", renderIpamGrid);

  const ipamGrid = byId("ipam-grid");
  if (ipamGrid) {
    ipamGrid.addEventListener("click", (e) => {
      const cell = e.target.closest(".ipam-cell");
      if (!cell) return;
      const nid = cell.dataset.nid;
      if (nid) {
        const conflictInfo = cell.dataset.conflict;
        const ip = cell.dataset.ip || "";
        const banner = conflictInfo ? t("ui.ipConflictBanner", "⚠ IP Conflict on {ip}: {info}").replace("{ip}", ip).replace("{info}", conflictInfo) : "";
        window.LanMapJump.toDevice(nid, banner);
        return;
      }
      const freeIp = cell.dataset.freeIp || cell.dataset.unmappedIp || cell.dataset.ip;
      if (freeIp) {
        if (window.LanMapViewLock.isReadOnly()) {
          if (window.LanMapViewLock.isLocked()) window.LanMapViewLock.openPinModal(t("ui.unlockPinAddDevice", "Unlock Admin PIN to add a device."));
          else window.LanMapApp?.flashBanner?.(t("ui.readOnlyAddDevice", "Read-Only mode active — switch to Admin mode to add devices."), 3500);
          return;
        }
        window.LanMapApp?.openAddDeviceWithIp?.(freeIp);
      }
    });
  }

  window.addEventListener("lanmap:tab", (e) => { if (e.detail === "ipam") renderIpamGrid(); });

  window.LanMapPage.renderIpam = renderIpamGrid;
  renderIpamGrid();
})();
