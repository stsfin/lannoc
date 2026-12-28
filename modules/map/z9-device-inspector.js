/* Z9 Control Center — The side panel with everything about the selected device or connection. */
(() => {
  "use strict";

  const { esc } = window.LanMapCore;
  const P = window.LanMapPage;
  const {
    S, isReadOnly, authFetch, apiBase, pushUndoState, canvasWrap, inspTitle, inspBody, NO_ROOM, rssiMeta,
    formatScanTime, showBanner, getNode, getLink, isWanNode, getNodeOnlineState, reportRequestError, flashBanner,
    CAT_STYLE, iconHtml, buildIconOptionsHtml, startIconUpload, saveData, setRoomFilter, refreshRoomFilter,
    getSwitchPortStats, getServiceLinks, insertSwitchOnLink, render,
  } = P;

  async function sendWolForNode(node) {
    if (isReadOnly()) {
      if (window.LanMapViewLock.isLocked()) window.LanMapViewLock.openPinModal(window.LanMapCore.serverText("wolNeedAdmin", "Only a signed-in administrator can send Wake-on-LAN."));
      else flashBanner(window.LanMapCore.serverText("wolNeedAdmin", "Only a signed-in administrator can send Wake-on-LAN."), 3500);
      return;
    }
    const macVal = (node.macs && node.macs.length) ? node.macs.join("/") : node.mac;
    if (!macVal) return;
    try {
      const resp = await authFetch(`${apiBase()}/api/wol`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ nodeId: node.id, mac: macVal })
      });
      const res = await resp.json().catch(() => ({}));
      if (resp.status === 401) {
        flashBanner(`🔒 ${window.LanMapCore.serverText("wolNeedAdmin", "Only a signed-in administrator can send Wake-on-LAN.")}`, 3500);
        return;
      }
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      flashBanner(`⚡ ${window.LanMapI18n?.t?.("ui.v41WolSent", "Magic Packet sent to") || "Magic Packet sent to"} ${node.label} (${macVal})`, 5000);
    } catch (err) {
      reportRequestError(err, "Wake-on-LAN");
    }
  }

  /** A list of the side panel that opens and closes: as last chosen, else only a short one is open. */
  function foldHtml(name, title, count, body, color = "") {
    let chosen = "";
    try { chosen = localStorage.getItem(`lanmap_insp_${name}_v1`) || ""; } catch (_) {}
    const open = chosen ? chosen === "open" : count <= 6;
    return `
        <details class="field insp-fold" data-fold="${name}" ${open ? "open" : ""}>
          <summary${color ? ` style="color:${color}"` : ""}><span>${esc(title)}</span> (${count})</summary>
          <div class="link-list">${body}</div>
        </details>`;
  }

  function renderInspector() {
    document.body.classList.toggle("mobile-insp-open", Boolean(S.selected && window.innerWidth <= 768));
    if (!S.selected) {
      inspTitle.textContent = window.LanMapI18n?.t?.("ui.topologyOverview", "Topology Overview") || "Topology Overview";
      const unconf = S.data.links.filter(l => !l.confirmed).length;
      const onlineCnt = S.data.nodes.filter(n => getNodeOnlineState(n) === true).length;
      const offlineNodes = S.data.nodes.filter(n => getNodeOnlineState(n) === false);
      const byRoom = {};
      for (const n of S.data.nodes) {
        const r = String(n.room || "").trim() || NO_ROOM;
        byRoom[r] = (byRoom[r] || 0) + 1;
      }
      const roomChips = Object.entries(byRoom).sort((a, b) => b[1] - a[1]).map(([r, c]) =>
        `<div class="link-chip room-jump" data-room="${esc(r)}" style="${S.roomFilter === r ? 'border-color:var(--accent)' : ''}">
          <span>🏠 ${esc(r === NO_ROOM ? (window.LanMapI18n?.t?.("ui.noRoomChip", "No room") || "No room") : r)}</span>
          <span style="color:var(--muted);font-size:11px;font-family:ui-monospace,Consolas,monospace">${c}</span>
        </div>`
      ).join("");
      const offlineChips = offlineNodes.map(n =>
        `<div class="link-chip offline-jump" data-nid="${esc(n.id)}" style="border-color:rgba(239,68,68,0.35)">
          <span style="display:flex;align-items:center;gap:6px;overflow:hidden"><span style="width:7px;height:7px;border-radius:50%;background:#ef4444;flex-shrink:0"></span><span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(n.label)}</span></span>
          <span style="color:#94a3b8;font-size:11px;font-family:ui-monospace,Consolas,monospace">${esc((n.ips||[])[0] || "")}</span>
        </div>`
      ).join("");
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const rt = S.data.meta?.router;
      // Not every brand tells whether the internet line is up: then there is nothing to say about it.
      const wanTxt = rt ? [
        rt.wanConnected == null ? "" : esc(rt.wanConnected ? t("ui.dotConnected", "● Connected") : t("ui.dotDown", "● Down")),
        rt.wanRxMbps != null ? `↓${esc(rt.wanRxMbps)} ↑${esc(rt.wanTxMbps ?? "—")} Mbps` : ""
      ].filter(Boolean).join(" · ") : "";
      const routerBoxHtml = rt ? `
        <div class="field">
          <label>${esc(t("ui.v73NkColRouter", "Router"))}${rt.model ? ` (${esc(rt.model)})` : ""}</label>
          <div class="kv-box">
            ${wanTxt ? `<div class="kv-row"><span>WAN Status</span><span style="color:${rt.wanConnected == null ? "inherit" : rt.wanConnected ? "var(--green)" : "var(--red)"};font-weight:600">${wanTxt}</span></div>` : ""}
            ${rt.uptimeHuman ? `<div class="kv-row"><span>Uptime</span><span>${esc(window.LanMapI18n?.formatUptime?.(rt.uptimeHuman) || rt.uptimeHuman)}</span></div>` : ""}
            ${(rt.cpuPct != null || rt.memPct != null) ? `<div class="kv-row"><span>CPU / RAM</span><span>${rt.cpuPct != null ? esc(rt.cpuPct) + '%' : '—'} / ${rt.memPct != null ? esc(rt.memPct) + '%' : '—'}</span></div>` : ""}
            ${rt.aimeshTotal ? `<div class="kv-row"><span>AiMesh Nodes</span><span>${esc(rt.aimeshOnline ?? 0)}/${esc(rt.aimeshTotal)} ${esc(t("ui.onlineLower", "online"))}</span></div>` : ""}
            ${rt.fwver ? `<div class="kv-row"><span>Firmware</span><span>${esc(rt.fwver)}</span></div>` : ""}
          </div>
        </div>` : "";
      inspBody.innerHTML = `
        <div class="kv-box">
          <div class="kv-row"><span>Subnet</span><span>${esc(S.data.meta?.subnet || "—")}</span></div>
          <div class="kv-row"><span>Gateway</span><span>${esc(S.data.meta?.gateway || "—")}</span></div>
          <div class="kv-row"><span>Total Devices</span><span>${S.data.nodes.length} (v${esc(S.data.meta?.version || 1)})</span></div>
          <div class="kv-row"><span>Last Scan</span><span>${esc(formatScanTime(S.data.meta?.scannedAt))}</span></div>
          <div class="kv-row"><span>Live Status</span><span><span style="color:var(--green)">${onlineCnt} ${esc(t("ui.onlineLower", "online"))}</span> · <span style="color:var(--red)">${offlineNodes.length} ${esc(t("ui.offlineLower", "offline"))}</span></span></div>
          <div class="kv-row"><span>Unconfirmed Links</span><span>${unconf}</span></div>
        </div>
        ${routerBoxHtml}
        ${offlineNodes.length ? foldHtml("offline", t("ui.offlineSinceScan", "Offline Since Last Scan"), offlineNodes.length, offlineChips, "#f87171") : ""}
        ${foldHtml("rooms", "Devices by Room (click to filter)", Object.keys(byRoom).length, roomChips)}
        <p class="hint" id="insp-overview-tip">
          Click <b>🔄 Scan</b> to see what is online and to find new devices. Drag devices or edit their details, then click <b>💾 Save</b>.
        </p>
      `;
      inspBody.querySelectorAll(".offline-jump").forEach(el => {
        el.addEventListener("click", () => {
          S.selected = { kind: "node", id: el.dataset.nid };
          render();
          renderInspector();
        });
      });
      inspBody.querySelectorAll(".room-jump").forEach(el => {
        el.addEventListener("click", () => {
          const r = el.dataset.room;
          setRoomFilter(S.roomFilter === r ? "all" : r, { zoom: S.isolateRoom });
        });
      });
      window.LanMapI18n?.translateInspector?.();
      return;
    }

    if (S.selected.kind === "node") {
      const node = getNode(S.selected.id);
      if (!node) { S.selected = null; renderInspector(); return; }
      inspTitle.textContent = window.LanMapI18n?.t?.("ui.editDevice", "Edit Device") || "Edit Device";
      const wanLike = isWanNode(node);
      const onlineState = getNodeOnlineState(node);
      const connectedLinks = S.data.links.filter(l => l.from === node.id || l.to === node.id);
      const portStats = getSwitchPortStats(node);
      const svcs = getServiceLinks(node);
      const hasMac = (node.macs && node.macs.length > 0) || Boolean(node.mac);

      const catOpts = Object.entries(CAT_STYLE).map(([k, v]) =>
        `<option value="${k}" ${node.category===k?"selected":""}>${v.icon} ${v.label}</option>`
      ).join("");

      const linkChips = connectedLinks.map(l => {
        const other = getNode(l.from === node.id ? l.to : l.from);
        return `<div class="link-chip" data-lid="${esc(l.id)}">
          <span>${l.confirmed ? "✅" : "⋯"} ${esc(other ? other.label : "?")}</span>
          <span style="color:#94a3b8;font-size:11px">${esc(l.label || l.type)}</span>
        </div>`;
      }).join("");

      const svcHtml = (svcs.urls.length || svcs.cli.length) ? `
        <div class="field">
          <label>Quick Access</label>
          <div class="svc-grid">
            ${svcs.urls.map(u => `<a class="svc-btn" href="${esc(window.LanMapCore?.safeHttpUrl?.(u.href) || u.href)}" target="_blank" rel="noopener">${u.icon} ${esc(u.label)}</a>`).join("")}
            ${svcs.cli.map(c => `<button class="svc-btn cli-copy" type="button" data-cmd="${esc(c.cmd)}" title="Copy command">${c.icon} ${esc(c.label)}</button>`).join("")}
          </div>
        </div>` : "";

      const pct = portStats ? Math.min(100, Math.round((portStats.used / portStats.capacity) * 100)) : 0;
      const barColor = portStats ? (portStats.used >= portStats.capacity ? "var(--red)" : (pct >= 80 ? "var(--amber)" : "var(--green)")) : "var(--green)";
      const portBoxHtml = portStats ? (() => {
        const poeUsedW = connectedLinks.reduce((acc, l) => acc + (Number(l.poeWatts) || 0), 0);
        const poeMaxW = Number(node.poeBudgetW) || 0;
        const poeRow = (poeUsedW > 0 || poeMaxW > 0)
          ? `<div class="kv-row" style="margin-top:4px"><span>PoE Power</span><span style="color:var(--amber);font-weight:600">⚡ ${poeUsedW.toFixed(1)}W${poeMaxW > 0 ? " / " + poeMaxW + "W" : ""}</span></div>`
          : "";
        return `
        <div class="kv-box">
          <div class="kv-row"><span>Switch Ports</span><span style="font-weight:600;color:${barColor}">${portStats.used} / ${portStats.capacity} ${esc(window.LanMapI18n?.t?.("ui.usedWord", "used") || "used")} (${Math.max(0, portStats.capacity - portStats.used)} ${esc(window.LanMapI18n?.t?.("ui.freeLower", "free") || "free")})</span></div>
          <div class="port-bar-wrap"><div class="port-bar-fill" style="width:${pct}%;background:${barColor}"></div></div>
          ${poeRow}
          <div class="row-2" style="margin-top:4px">
            <div class="field"><label>Total Port Capacity</label><input id="f-portcap" type="number" min="1" max="64" value="${portStats.capacity}" /></div>
            <div class="field"><label>PoE Budget (W)</label><input id="f-poe-budget" type="number" min="0" max="2000" value="${poeMaxW || ""}" placeholder="e.g. 120" /></div>
          </div>
        </div>`;
      })() : "";

      const wf = node.wifi;
      const wfRssi = wf && typeof wf.rssi === "number" ? rssiMeta(wf.rssi) : null;
      const wifiBoxHtml = wf ? `
        <div class="kv-box">
          <div class="kv-row"><span>Wi-Fi AP</span><span>${wf.apId ? `<a href="#" class="wifi-ap-jump" data-nid="${esc(wf.apId)}" style="color:var(--accent);text-decoration:none">${esc(wf.apLabel || wf.apId)}</a>` : esc(wf.apLabel || "—")}</span></div>
          ${wfRssi ? `<div class="kv-row"><span>Signal (RSSI)</span><span style="color:${wfRssi.textColor};font-weight:600">${esc([wf.band, wf.rssi + " dBm (" + wfRssi.label + ")"].filter(Boolean).join(" · "))}</span></div>` : (wf.band ? `<div class="kv-row"><span>Band</span><span>${esc(wf.band)}</span></div>` : "")}
          ${(wf.txMbps || wf.rxMbps) ? `<div class="kv-row"><span>Link Rate</span><span>Tx ${esc(wf.txMbps ?? "—")} / Rx ${esc(wf.rxMbps ?? "—")} Mbps</span></div>` : ""}
          ${wf.dhcpName ? `<div class="kv-row"><span>DHCP Name</span><span>${esc(wf.dhcpName)}</span></div>` : ""}
        </div>` : "";

      const am = node.aimesh;
      const aimeshBoxHtml = am ? `
        <div class="kv-box">
          <div class="kv-row"><span>${esc(window.LanMapI18n?.t?.("hwCovClients", "Clients") || "Clients")}</span><span>${esc(am.clientCount ?? 0)} ${esc(window.LanMapI18n?.t?.("ui.associatedWord", "associated") || "associated")}</span></div>
          ${am.fwver ? `<div class="kv-row"><span>Firmware</span><span>${esc(am.fwver)}</span></div>` : ""}
        </div>` : "";

      inspBody.innerHTML = `
        <div class="field"><label>Name</label><input id="f-label" type="text" value="${esc(node.label)}" /></div>
        <div class="row-2">
          <div class="field"><label>Category</label><select id="f-cat">${catOpts}</select></div>
          <div class="field"><label>Room / Zone</label><input id="f-room" type="text" value="${esc(node.room||"")}" placeholder="e.g. Office" /></div>
        </div>
        <div class="row-2">
          <div class="field"><label>Building</label><input id="f-building" type="text" value="${esc(node.building||"")}" placeholder="e.g. Main House" /></div>
          <div class="field"><label>Floor / Level</label><input id="f-floor" type="text" value="${esc(node.floor||"")}" placeholder="e.g. 1F, 2F, B1" /></div>
        </div>
        <div class="row-2">
          <div class="field"><label>${esc(window.LanMapI18n?.t?.("ui.v75Customer", "Customer") || "Customer")}</label><select id="f-customer"></select></div>
          <div class="field"><label>Site</label><select id="f-site"><option value="${esc(node.site||"")}">${esc(node.site||"—")}</option></select></div>
        </div>
        <div class="row-2">
          <div class="field"><label>VLAN / Subnet Tag</label><input id="f-vlan" type="text" value="${esc(node.vlan||"")}" placeholder="e.g. 10, 20 (IoT), Guest" /></div>
        </div>
        ${(P.isIpv6Enabled() || (Array.isArray(node.ipv6) && node.ipv6.length)) ? `<div class="field"><label>IPv6 Address(es)</label><input id="f-ipv6" type="text" value="${esc((node.ipv6||[]).join(", "))}" placeholder="e.g. fd00:10::5, 2001:db8::5" />${P.isIpv6Enabled() && (node.ipv6Found||[]).length ? `<div class="hint">${esc(window.LanMapCore.t("ipv6Found", "Found by the scan"))}: ${node.ipv6Found.map(a => `<code>${esc(a)}</code>`).join(", ")}</div>` : ""}</div>` : ""}
        <div class="field">
          <label>Device Icon</label>
          <div class="icon-picker-row">
            <span class="icon-preview-box" id="f-icon-preview">${iconHtml(node, 18)}</span>
            <select id="f-icon">${buildIconOptionsHtml(node.icon || "")}</select>
            <button type="button" class="btn xs" id="btn-upload-icon" title="Upload custom PNG, SVG, WebP, JPG, or GIF icon">⬆ Upload</button>
          </div>
        </div>
        <div class="field"><label>Vendor / Model</label><input id="f-vendor" type="text" value="${esc(node.vendor||"")}" /></div>
        <div class="field"><label>Notes</label><textarea id="f-notes">${esc(node.notes||"")}</textarea></div>
        <label class="check-row"><input id="f-conf" type="checkbox" ${node.confirmed?"checked":""}/> Confirmed &amp; Identified</label>
        ${node.confirmed === false ? `<div class="kv-box" style="border-color:rgba(251,191,36,0.45);background:rgba(251,191,36,0.08)"><div style="display:flex;align-items:center;justify-content:space-between;gap:8px"><span style="font-size:11px;font-weight:700;color:var(--amber)">⚠ UNAPPROVED DEVICE</span><button type="button" class="btn xs primary" id="btn-approve-node">✅ Approve &amp; Trust</button></div></div>` : ""}
        ${window.LanMapDevicePanel.html("top", node)}
        ${window.LanMapDirigera?.renderInspectorDirigeraHtml?.(node) || ""}
        ${window.LanMapHue?.renderInspectorHueHtml?.(node) || ""}
        ${window.LanMapHA?.renderInspectorHaHtml?.(node) || ""}
        ${window.LanMapPathFocus.buttonsHtml(node)}
        ${window.LanMapPatchPanel.html(node)}
        ${window.LanMapDevicePhoto.html(node)}
        ${window.LanMapMerge?.renderInspectorMergedHtml?.(node) || ""}
        ${window.LanMapDevicePanel.html("tools", node)}
        ${svcHtml}
        ${portBoxHtml}
        ${wifiBoxHtml}
        ${aimeshBoxHtml}
        <div class="kv-box">
          ${typeof onlineState === "boolean" ? `<div class="kv-row"><span>${wanLike ? "Internet Status" : "Scan Status"}</span><span style="color:${onlineState ? 'var(--green)' : 'var(--red)'};font-weight:600">${onlineState ? (wanLike ? esc(window.LanMapI18n?.t?.("ui.dotConnected", "● Connected") || "● Connected") : esc(window.LanMapI18n?.t?.("ui.dotOnline", "● Online") || "● Online")) : (wanLike ? esc(window.LanMapI18n?.t?.("ui.dotDisconnected", "● Disconnected") || "● Disconnected") : esc(window.LanMapI18n?.t?.("ui.dotOfflineLastScan", "● Offline (Last Scan)") || "● Offline (Last Scan)"))}</span></div>` : `<div class="kv-row"><span>Scan Status</span><span>${esc(window.LanMapI18n?.t?.("textMap.Layer 2 (Passive)", "Layer 2 (Passive)") || "Layer 2 (Passive)")}</span></div>`}
          ${typeof onlineState === "boolean" && (node.lastSeen || !wanLike) ? `<div class="kv-row"><span>Last Seen</span><span style="color:${onlineState ? 'inherit' : 'var(--red)'}">${esc(formatScanTime(node.lastSeen))}</span></div>` : ""}
          <div class="kv-row"><span>IP(s)</span><span>${esc((node.ips||[]).join(", ")) || (wanLike ? esc(window.LanMapI18n?.t?.("ui.wanIspUplink", "WAN / ISP Uplink") || "WAN / ISP Uplink") : esc(window.LanMapI18n?.t?.("textMap.None (Layer 2)", "None (Layer 2)") || "None (Layer 2)"))}</span></div>
          ${(!wf && node.dhcpName) ? `<div class="kv-row"><span>DHCP Name</span><span>${esc(node.dhcpName)}</span></div>` : ""}
          <div class="kv-row"><span>MAC</span><span>${esc(node.mac || "—")}</span></div>
          <div class="kv-row"><span>Open Ports</span><span>${esc((node.ports||[]).filter(p => typeof p === "number" || typeof p === "string").join(", ") || "—")}</span></div>
          <div class="kv-row"><span>Ping</span><span>${node.pingMs !== null && node.pingMs !== undefined ? esc(node.pingMs) + " ms" : "—"}</span></div>
        </div>
        ${foldHtml("connections", window.LanMapI18n?.t?.("ui.connectionsLabel", "Connections") || "Connections", connectedLinks.length, linkChips || '<span class="hint">No connections yet.</span>')}
        <div style="display:flex;gap:8px;margin-top:4px;flex-wrap:wrap">
          <button class="btn" id="btn-rewire-from" style="flex:1">🔗 Connect From Here</button>
          ${hasMac ? `<button class="btn wol" id="btn-wol" title="Send Wake-on-LAN magic packet">⚡ Wake</button>` : ""}
          <button class="btn danger" id="btn-del-node">Delete</button>
        </div>
      `;

      const bind = (id, fn) => {
        const el = document.getElementById(id);
        if (!el) return;
        let armed = true;
        el.addEventListener("focus", () => { armed = true; });
        el.addEventListener("input", (e) => {
          if (isReadOnly()) return;
          if (armed) { armed = false; pushUndoState(window.LanMapCore.t("editDevice", "Edit Device")); }
          fn(e);
        });
      };
      bind("f-label", e => { node.label = e.target.value; saveData(); render(); });
      document.getElementById("f-cat").addEventListener("change", e => {
        if (isReadOnly()) return;
        pushUndoState(window.LanMapCore.t("editDevice", "Edit Device"));
        node.category = e.target.value;
        saveData(); render(); renderInspector();
      });
      document.getElementById("f-icon").addEventListener("change", e => {
        if (isReadOnly()) return;
        const val = e.target.value;
        if (val === "__upload__") {
          e.target.value = node.icon || "";
          startIconUpload({ mode: "node", nodeId: node.id });
          return;
        }
        pushUndoState(window.LanMapCore.t("editDevice", "Edit Device"));
        if (val) node.icon = val;
        else delete node.icon;
        const prev = document.getElementById("f-icon-preview");
        if (prev) prev.innerHTML = iconHtml(node, 18);
        saveData();
        render();
      });
      document.getElementById("btn-upload-icon").addEventListener("click", () => {
        if (isReadOnly()) return;
        startIconUpload({ mode: "node", nodeId: node.id });
      });
      bind("f-room", e => { node.room = e.target.value; saveData(); render(); });
      bind("f-building", e => { node.building = e.target.value; refreshRoomFilter(); saveData(); render(); });
      bind("f-floor", e => { node.floor = e.target.value; refreshRoomFilter(); saveData(); render(); });
      // Site: one shared list (map, networks, RMM, probes) with "Create new…" (window.LanMapSites).
      const mapSites = [
        ...(S.data.nodes || []).map(n => n.site),
        ...(S.data.meta?.networks || []).map(n => n.site),
        ...(Array.isArray(S.data.meta?.sites) ? S.data.meta.sites : []),
      ].map(s => String(s || "").trim()).filter(Boolean);
      const fSiteSel = document.getElementById("f-site");
      if (fSiteSel && isReadOnly()) fSiteSel.disabled = true;
      window.LanMapSites?.mountPicker(fSiteSel, node.site || "", (val, { created }) => {
        if (isReadOnly()) return;
        pushUndoState(window.LanMapCore.t("editDevice", "Edit Device"));
        node.site = String(val || "").trim();
        if (created && node.site) {
          S.data.meta = S.data.meta || {};
          if (!Array.isArray(S.data.meta.sites)) S.data.meta.sites = [];
          if (!S.data.meta.sites.some(s => String(s).toLowerCase() === node.site.toLowerCase())) S.data.meta.sites.push(node.site);
        }
        refreshRoomFilter(); saveData(); render();
      }, mapSites);
      const fCustSel = document.getElementById("f-customer");
      if (fCustSel && isReadOnly()) fCustSel.disabled = true;
      window.LanMapCustomers?.mountPicker(fCustSel, node.customerId || "", (id, name) => {
        if (isReadOnly()) return;
        pushUndoState(window.LanMapCore.t("editDevice", "Edit Device"));
        if (id) { node.customerId = id; node.customer = name; } else { delete node.customerId; delete node.customer; }
        saveData(); render();
      }, node.customer || "");
      bind("f-vlan", e => { node.vlan = e.target.value; saveData(); render(); });
      const ipv6Inp = document.getElementById("f-ipv6");
      if (ipv6Inp) {
        ipv6Inp.addEventListener("change", e => {
          if (isReadOnly()) return;
          pushUndoState(window.LanMapCore.t("editDevice", "Edit Device"));
          node.ipv6 = e.target.value.split(",").map(s => s.trim()).filter(Boolean);
          saveData(); render();
        });
      }
      bind("f-vendor", e => { node.vendor = e.target.value; saveData(); render(); });
      bind("f-notes", e => { node.notes = e.target.value; saveData(); });
      document.getElementById("f-conf").addEventListener("change", e => {
        if (isReadOnly()) return;
        pushUndoState(window.LanMapCore.t("editDevice", "Edit Device"));
        node.confirmed = e.target.checked;
        saveData(); render();
      });
      const approveBtn = document.getElementById("btn-approve-node");
      if (approveBtn) {
        approveBtn.addEventListener("click", () => {
          if (isReadOnly()) return;
          pushUndoState(window.LanMapCore.t("editDevice", "Edit Device"));
          node.confirmed = true;
          for (const l of S.data.links) {
            if ((l.from === node.id || l.to === node.id) && !l.confirmed) {
              l.confirmed = true;
            }
          }
          saveData(true);
          render();
          renderInspector();
          flashBanner(window.LanMapCore.t("mapDevTrusted", "{name} is now marked as a known device.", { name: node.label }), 3000);
        });
      }
      const portCapInput = document.getElementById("f-portcap");
      if (portCapInput) {
        let capArmed = true;
        portCapInput.addEventListener("focus", () => { capArmed = true; });
        portCapInput.addEventListener("input", e => {
          if (isReadOnly()) return;
          const val = parseInt(e.target.value, 10);
          if (val >= 1 && val <= 64) {
            if (capArmed) { capArmed = false; pushUndoState(window.LanMapCore.t("editDevice", "Edit Device")); }
            node.portCapacity = val;
            saveData();
            render();
          }
        });
      }
      const poeBudgetInput = document.getElementById("f-poe-budget");
      if (poeBudgetInput) {
        poeBudgetInput.addEventListener("focus", () => pushUndoState(window.LanMapCore.t("editDevice", "Edit Device")));
        poeBudgetInput.addEventListener("input", e => {
          if (isReadOnly()) return;
          const v = parseFloat(e.target.value);
          node.poeBudgetW = Number.isFinite(v) && v > 0 ? v : 0;
          saveData();
          render();
        });
      }
      inspBody.querySelectorAll(".cli-copy").forEach(btn => {
        btn.addEventListener("click", () => {
          window.LanMapCore.copyText(btn.dataset.cmd);
        });
      });
      const wolBtn = document.getElementById("btn-wol");
      if (wolBtn) wolBtn.addEventListener("click", () => sendWolForNode(node));
      inspBody.querySelectorAll(".wifi-ap-jump").forEach(el => {
        el.addEventListener("click", (e) => {
          e.preventDefault();
          S.selected = { kind: "node", id: el.dataset.nid };
          render();
          renderInspector();
        });
      });

      inspBody.querySelectorAll(".link-chip").forEach(el => {
        el.addEventListener("click", () => {
          S.selected = { kind: "link", id: el.dataset.lid };
          render();
          renderInspector();
        });
      });

      document.getElementById("btn-rewire-from").addEventListener("click", () => {
        if (isReadOnly()) return;
        S.connectMode = true;
        S.connectFromId = node.id;
        document.getElementById("btn-connect").classList.add("active");
        canvasWrap.classList.add("connect-mode");
        showBanner(window.LanMapCore.t("mapConnFrom", "Connect from {name}: click the other device (Esc cancels).", { name: node.label }));
        render();
      });

      document.getElementById("btn-del-node").addEventListener("click", () => {
        if (isReadOnly()) return;
        pushUndoState(window.LanMapCore.t("undoDelDevice", "Delete device"));
        S.data.nodes = S.data.nodes.filter(n => n.id !== node.id);
        S.data.links = S.data.links.filter(l => l.from !== node.id && l.to !== node.id);
        S.selected = null;
        saveData(); render(); renderInspector();
      });

      window.LanMapPathFocus.bindButtons(inspBody, node);
      window.LanMapPatchPanel.bind(inspBody, node);
      window.LanMapDevicePanel.bind("top", inspBody, node);
      window.LanMapDirigera?.bindInspectorDirigera?.(inspBody, node);
      window.LanMapDevicePhoto.bind(inspBody, node);
      window.LanMapMerge?.bindInspectorMerged?.(inspBody, node);
      window.LanMapDevicePanel.bind("tools", inspBody, node);
      window.LanMapPrusa?.bindInspector?.(inspBody, node);
      window.LanMapInspectorRmm?.mount(inspBody, node);
    } else if (S.selected.kind === "link") {
      const link = getLink(S.selected.id);
      if (!link) { S.selected = null; renderInspector(); return; }
      const a = getNode(link.from);
      const b = getNode(link.to);
      inspTitle.textContent = window.LanMapI18n?.t?.("ui.editConnection", "Edit Connection") || "Edit Connection";

      const sortedNodes = [...S.data.nodes].sort((x, y) =>
        String(x.label || x.id || "").localeCompare(String(y.label || y.id || ""), undefined, { numeric: true, sensitivity: "base" })
      );
      const nodeOpts = (selId) => sortedNodes.map(n =>
        `<option value="${esc(n.id)}" ${n.id===selId?"selected":""}>${esc(n.label)}</option>`
      ).join("");

      inspBody.innerHTML = `
        <div class="field"><label>From (Uplink)</label><select id="fl-from">${nodeOpts(link.from)}</select></div>
        <div class="field"><label>To (Downlink)</label><select id="fl-to">${nodeOpts(link.to)}</select></div>
        <div class="row-2">
          <div class="field">
            <label>Link Type</label>
            <select id="fl-type">
              <option value="ethernet" ${link.type==="ethernet"?"selected":""}>1GbE Ethernet</option>
              <option value="poe" ${link.type==="poe"?"selected":""}>PoE Ethernet</option>
              <option value="2.5gbe" ${link.type==="2.5gbe"?"selected":""}>2.5GbE / 2G Link</option>
              <option value="10gbe" ${link.type==="10gbe"?"selected":""}>10GbE Copper / DAC</option>
              <option value="optical" ${link.type==="optical"?"selected":""}>10G Optical / Fiber SFP+</option>
              <option value="backhaul" ${link.type==="backhaul"?"selected":""}>Mesh Backhaul</option>
              <option value="virtual" ${link.type==="virtual"?"selected":""}>VM / Virtual Bridge</option>
              <option value="wifi" ${link.type==="wifi"?"selected":""}>Wi-Fi</option>
              <option value="zigbee" ${link.type==="zigbee"?"selected":""}>Zigbee / Matter (Smart Home)</option>
              <option value="wan" ${link.type==="wan"?"selected":""}>WAN / Fiber / Coax</option>
              <option value="s2s-vpn" ${link.type==="s2s-vpn"?"selected":""}>Site-to-Site VPN</option>
              <option value="inferred" ${link.type==="inferred"?"selected":""}>Inferred (Unverified)</option>
              ${["ethernet","poe","2.5gbe","10gbe","optical","backhaul","virtual","wifi","zigbee","wan","s2s-vpn","inferred"].includes(link.type) ? "" : `<option value="${esc(link.type || "")}" selected>${esc(link.type || "?")}</option>`}
            </select>
          </div>
          <div class="field"><label>Port / Label</label><input id="fl-label" type="text" value="${esc(link.label||"")}" placeholder="e.g. Port 3" /></div>
        </div>
        <label class="check-row"><input id="fl-conf" type="checkbox" ${link.confirmed?"checked":""}/> Confirmed Physical/Wi-Fi Link</label>
        <button class="btn primary" id="btn-insert-sw">🔀 Insert Unmanaged Switch Here</button>
        <button class="btn danger" id="btn-del-link">Delete Connection</button>
        <p class="hint">Tip: Changing "From (Uplink)" is the fastest way to move a device from the main router onto an unmanaged switch or AiMesh AP!</p>
      `;

      // Moving one end to another device: refuse loops / duplicates, and drop that end's port number
      // (port 5 of the old switch is not port 5 of the new one).
      const moveLinkEnd = (end, val, sel) => {
        if (isReadOnly()) { sel.value = link[end]; return; }
        const other = end === "from" ? link.to : link.from;
        if (val === other) { flashBanner("⚠ " + (window.LanMapI18n?.t?.("ui.linkSelfLoop", "A connection needs two different devices.") || "A connection needs two different devices."), 3500); sel.value = link[end]; return; }
        const dup = S.data.links.some((l) => l !== link && ((l.from === val && l.to === other) || (l.to === val && l.from === other)));
        if (dup) { flashBanner("⚠ " + (window.LanMapI18n?.t?.("ui.linkDuplicate", "These two devices are already connected.") || "These two devices are already connected."), 3500); sel.value = link[end]; return; }
        pushUndoState(window.LanMapCore.t("editConnection", "Edit Connection"));
        link[end] = val;
        delete link[end === "from" ? "srcPort" : "dstPort"];
        saveData(); render(); renderInspector();
      };
      document.getElementById("fl-from").addEventListener("change", e => moveLinkEnd("from", e.target.value, e.target));
      document.getElementById("fl-to").addEventListener("change", e => moveLinkEnd("to", e.target.value, e.target));
      document.getElementById("fl-type").addEventListener("change", e => {
        if (isReadOnly()) return;
        pushUndoState(window.LanMapCore.t("editConnection", "Edit Connection"));
        link.type = e.target.value; saveData(); render();
      });
      const flLabelEl = document.getElementById("fl-label");
      let flLabelArmed = true;
      flLabelEl.addEventListener("focus", () => { flLabelArmed = true; });
      flLabelEl.addEventListener("input", e => {
        if (isReadOnly()) return;
        if (flLabelArmed) { flLabelArmed = false; pushUndoState(window.LanMapCore.t("editConnection", "Edit Connection")); }
        link.label = e.target.value; saveData(); render();
      });
      document.getElementById("fl-conf").addEventListener("change", e => {
        if (isReadOnly()) return;
        pushUndoState(window.LanMapCore.t("editConnection", "Edit Connection"));
        link.confirmed = e.target.checked; saveData(); render();
      });
      document.getElementById("btn-insert-sw").addEventListener("click", () => insertSwitchOnLink(link.id));
      document.getElementById("btn-del-link").addEventListener("click", () => {
        if (isReadOnly()) return;
        pushUndoState(window.LanMapCore.t("undoDelLink", "Delete connection"));
        S.data.links = S.data.links.filter(l => l.id !== link.id);
        S.selected = null;
        saveData(); render(); renderInspector();
      });
    }
    window.LanMapI18n?.translateInspector?.();
  }

  const INSP_HIDDEN_KEY = "lanmap_insp_hidden_v1";
  const btnToggleInsp = document.getElementById("btn-toggle-inspector");
  const btnHideInsp = document.getElementById("btn-hide-inspector");
  function setInspectorHidden(hidden) {
    document.body.classList.toggle("insp-collapsed", Boolean(hidden));
    try { localStorage.setItem(INSP_HIDDEN_KEY, String(Boolean(hidden))); } catch {}
    if (btnToggleInsp) {
      btnToggleInsp.classList.toggle("active", !hidden);
      btnToggleInsp.textContent = hidden
        ? (window.LanMapI18n?.t?.("ui.showPanel", "◧ Show Panel") || "◧ Show Panel")
        : (window.LanMapI18n?.t?.("ui.hidePanel", "◧ Hide Panel") || "◧ Hide Panel");
    }
    window.LanMapMinimap.draw();
  }
  try {
    setInspectorHidden(localStorage.getItem(INSP_HIDDEN_KEY) === "true");
  } catch {}
  btnToggleInsp?.addEventListener("click", () => {
    setInspectorHidden(!document.body.classList.contains("insp-collapsed"));
  });
  btnHideInsp?.addEventListener("click", () => setInspectorHidden(true));

  const mobileCloseBtn = document.getElementById("btn-mobile-insp-close");
  if (mobileCloseBtn) {
    mobileCloseBtn.addEventListener("click", () => {
      document.body.classList.remove("mobile-insp-open");
      S.selected = null;
      render();
      renderInspector();
    });
  }

  Object.assign(P, { renderInspector });
})();
