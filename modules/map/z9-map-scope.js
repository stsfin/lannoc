/* Z9 Control Center — Which devices the map shows: search, site, room, floor, category and status, and a room on its own. */
(() => {
  "use strict";

  const { esc } = window.LanMapCore;
  const P = window.LanMapPage;
  const {
    S, optionText, siteSel, roomSel, floorSel, ISOLATE_ROOM_KEY, NO_ROOM, SHOW_ZB_INLINE_KEY, getNodeOnlineState,
    getNodeFloorKey, flashBanner,
  } = P;

  const btnIsolateRoom = document.getElementById("btn-isolate-room");

  function roomMatches(nodeRoom, selectedRoom) {
    const r = String(nodeRoom || "").trim();
    const target = String(selectedRoom || "").trim();
    if (!target || target === "all") return true;
    if (target === NO_ROOM) return !r;
    return r === target || r.startsWith(target + " ");
  }

  function getIsolatedVisibleIds() {
    if (!S.isolateRoom) return null;
    if (S.isolatedCustomIds && S.isolatedCustomIds.size) return S.isolatedCustomIds;
    if (S.roomFilter !== "all") {
      return new Set(S.data.nodes.filter(n => roomMatches(n.room, S.roomFilter)).map(n => n.id));
    }
    return null;
  }

  function syncIsolateUi() {
    if (btnIsolateRoom) {
      btnIsolateRoom.classList.toggle("active", S.isolateRoom);
      const tr = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      btnIsolateRoom.textContent = S.isolateRoom
        ? tr("ui.onlyRoomOn", "🎯 Room Only: ON")
        : tr("ui.onlyRoom", "🎯 Only Room");
    }
    window.LanMapBookmarks.draw();
  }
  syncIsolateUi();

  function setIsolateRoom(flag, opts = {}) {
    S.isolateRoom = Boolean(flag);
    try { localStorage.setItem(ISOLATE_ROOM_KEY, S.isolateRoom ? "true" : "false"); } catch {}
    syncIsolateUi();
    P.render();
    if (S.isolateRoom && S.roomFilter === "all" && !(S.isolatedCustomIds && S.isolatedCustomIds.size) && !opts.silent) {
      flashBanner(window.LanMapCore.t("mapOnlyRoomOn", "Only Room is on. Choose the room to show."), 4000);
    } else if (!opts.skipFit) {
      P.fitView();
    }
  }

  function setRoomFilter(room, opts = {}) {
    S.roomFilter = (room && room !== "all") ? String(room) : "all";
    S.isolatedCustomIds = null;
    if (roomSel) roomSel.value = S.roomFilter;
    P.render();
    if (!S.selected) P.renderInspector();
    if (opts.zoom || (S.isolateRoom && S.roomFilter !== "all")) {
      P.fitView();
    }
  }

  function setIsolatedCustomIds(idsOrNull, opts = {}) {
    S.isolatedCustomIds = idsOrNull ? new Set(idsOrNull) : null;
    if (opts.enableIsolate) {
      S.isolateRoom = true;
      try { localStorage.setItem(ISOLATE_ROOM_KEY, "true"); } catch {}
    }
    syncIsolateUi();
    P.render();
    if (!opts.skipFit) P.fitView();
  }

  function refreshRoomFilter() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (siteSel) {
      const siteSet = new Set();
      for (const n of (S.data.nodes || [])) { if (String(n.site || "").trim()) siteSet.add(String(n.site).trim()); }
      for (const net of (S.data.meta?.networks || [])) { if (String(net.site || "").trim()) siteSet.add(String(net.site).trim()); }
      const sites = [...siteSet].sort();
      const curS = S.siteFilter;
      siteSel.innerHTML = `<option value="all">${t("ui.allSitesPrefix", "All Sites")} (${sites.length})</option>` +
        sites.map(s => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
      if (curS !== "all" && !sites.includes(curS)) S.siteFilter = "all";
      siteSel.value = S.siteFilter;
    }
    const rooms = [...new Set(S.data.nodes.map(n => n.room).filter(Boolean))].sort();
    const hasNoRoom = S.data.nodes.some(n => !String(n.room || "").trim());
    const cur = S.roomFilter;
    roomSel.innerHTML = `<option value="all">${esc(t("ui.allRoomsPrefix", "All Rooms"))} (${rooms.length})</option>` +
      rooms.map(r => `<option value="${esc(r)}">${esc(r)}</option>`).join("") +
      (hasNoRoom ? `<option value="${NO_ROOM}">${esc(t("ui.noRoomChip", "No room"))}</option>` : "");
    if (cur !== "all" && !rooms.includes(cur) && !(cur === NO_ROOM && hasNoRoom)) S.roomFilter = "all";
    roomSel.value = S.roomFilter;

    if (floorSel) {
      const floors = [...new Set(S.data.nodes.map(getNodeFloorKey).filter(Boolean))].sort();
      const curF = S.floorFilter;
      floorSel.innerHTML = `<option value="all">${esc(t("ui.allFloorsPrefix", "All Floors / Bldgs"))} (${floors.length})</option>` +
        floors.map(f => `<option value="${esc(f)}">${esc(f)}</option>`).join("");
      if (curF !== "all" && !floors.includes(curF)) S.floorFilter = "all";
      floorSel.value = S.floorFilter;

      const fpFloorSel = document.getElementById("set-fp-floor");
      if (fpFloorSel) {
        const prevFpFl = fpFloorSel.value || "__default__";
        fpFloorSel.innerHTML = `<option value="__default__">${esc(optionText("Default (All Floors)"))}</option>` +
          floors.map(f => `<option value="${esc(f)}">${esc(f)}</option>`).join("");
        fpFloorSel.value = floors.includes(prevFpFl) ? prevFpFl : "__default__";
      }

      const floorBar = document.getElementById("floor-tabs-bar");
      if (floorBar) {
        if (floors.length > 1) {
          floorBar.classList.remove("hidden");
          floorBar.innerHTML = `<button type="button" class="floor-tab-pill${S.floorFilter === "all" ? " active" : ""}" data-floor="all">${esc(t("ui.allFloorsPrefix", "All Floors / Bldgs"))} (${floors.length})</button>` +
            floors.map(f => `<button type="button" class="floor-tab-pill${S.floorFilter === f ? " active" : ""}" data-floor="${esc(f)}">🏢 ${esc(f)}</button>`).join("");
          floorBar.querySelectorAll(".floor-tab-pill").forEach(btn => {
            btn.addEventListener("click", () => {
              S.floorFilter = btn.dataset.floor || "all";
              if (floorSel) floorSel.value = S.floorFilter;
              P.render();
            });
          });
        } else {
          floorBar.classList.add("hidden");
          floorBar.innerHTML = "";
        }
      }
    }
  }

  function matchesFilter(node) {
    if (S.highlightIds && !S.highlightIds.has(node.id)) return false;
    if (S.siteFilter !== "all" && String(node.site || "").trim() !== S.siteFilter) return false;
    if (S.roomFilter !== "all" && !roomMatches(node.room, S.roomFilter)) return false;
    if (S.floorFilter !== "all" && getNodeFloorKey(node) !== S.floorFilter) return false;
    if (S.catFilter !== "all") {
      if (S.catFilter === "infra" && !["wan","modem","router","ap","switch","unmanaged_switch","poe_injector","patch_panel"].includes(node.category)) return false;
      if (S.catFilter === "compute" && !["server","cluster","pc"].includes(node.category)) return false;
      if (S.catFilter === "media" && node.category !== "media") return false;
      if (S.catFilter === "google" && node.category !== "google") return false;
      if (S.catFilter === "iot" && !["iot","smarthome"].includes(node.category)) return false;
      if (S.catFilter === "unknown" && node.category !== "unknown") return false;
    }
    const onlineState = getNodeOnlineState(node);
    if (S.statusFilter === "online" && onlineState !== true) return false;
    if (S.statusFilter === "offline" && onlineState !== false) return false;
    if (S.searchTerm) {
      const hay = [node.label, (node.ips||[]).join(" "), (node.ipv6||[]).join(" "), (node.ipv6Found||[]).join(" "), node.mac||"", node.vendor||"", node.macInfo?.company||"", node.macInfo?.country||"", node.site||"", node.room||"", node.building||"", node.floor||"", node.vlan||"", node.notes||"", onlineState === false ? "offline" : (onlineState === true ? "online" : "")].join(" ").toLowerCase();
      if (!hay.includes(S.searchTerm)) return false;
    }
    return true;
  }

  function updateStats() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const total = S.data.nodes.length;
    const online = S.data.nodes.filter(n => getNodeOnlineState(n) === true).length;
    const offline = S.data.nodes.filter(n => getNodeOnlineState(n) === false).length;
    const confirmedLinks = S.data.links.filter(l => l.confirmed).length;
    const totalLinks = S.data.links.length;
    const unapprovedNodes = S.data.nodes.filter(n => n.discovered && n.confirmed === false);
    const unapprovedHtml = unapprovedNodes.length
      ? `<span id="pill-unapproved-toggle" class="unapproved-pill" title="Click to inspect next unapproved discovered device">⚠ <b>${unapprovedNodes.length}</b> ${esc(t("ui.unapproved", "unapproved"))}</span>`
      : "";
    document.getElementById("stats-pill").innerHTML =
      `<span>${esc(t("ui.nodesLabel", "Nodes:"))} <b>${total}</b></span>` +
      `<span><span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:#22c55e;margin-right:4px"></span><b>${online}</b> ${esc(t("ui.onlineLower", "online"))}</span>` +
      `<span id="pill-offline-toggle" style="cursor:pointer" title="Click to filter offline devices"><span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:#ef4444;margin-right:4px"></span><b style="color:${offline ? 'var(--red)' : 'inherit'}">${offline}</b> ${esc(t("ui.offlineLower", "offline"))}</span>` +
      unapprovedHtml +
      `<span>${esc(t("ui.linksLabel", "Links:"))} <b>${confirmedLinks}/${totalLinks}</b></span>`;
    const pillOff = document.getElementById("pill-offline-toggle");
    if (pillOff) {
      pillOff.onclick = () => {
        S.statusFilter = S.statusFilter === "offline" ? "all" : "offline";
        document.getElementById("filter-status").value = S.statusFilter;
        P.render();
      };
    }
    const pillUnapp = document.getElementById("pill-unapproved-toggle");
    if (pillUnapp && unapprovedNodes.length) {
      pillUnapp.onclick = () => {
        const at = unapprovedNodes.findIndex((n) => S.selected?.kind === "node" && n.id === S.selected.id);
        S.selected = { kind: "node", id: unapprovedNodes[(at + 1) % unapprovedNodes.length].id };
        P.render();
        P.renderInspector();
      };
    }
    if (S.data.meta?.subnet) document.getElementById("subnet-badge").textContent = S.data.meta.subnet;
  }

  document.getElementById("search").addEventListener("input", e => { S.searchTerm = e.target.value.trim().toLowerCase(); P.render(); });
  if (siteSel) siteSel.addEventListener("change", e => { S.siteFilter = e.target.value; P.render(); });
  roomSel.addEventListener("change", e => { setRoomFilter(e.target.value); });
  if (floorSel) floorSel.addEventListener("change", e => { S.floorFilter = e.target.value; P.render(); });
  const btnShowZbInline = document.getElementById("btn-show-zigbee-inline");
  if (btnShowZbInline) {
    btnShowZbInline.classList.toggle("active", S.showZigbeeInline);
    btnShowZbInline.addEventListener("click", () => {
      S.showZigbeeInline = !S.showZigbeeInline;
      try { localStorage.setItem(SHOW_ZB_INLINE_KEY, String(S.showZigbeeInline)); } catch {}
      btnShowZbInline.classList.toggle("active", S.showZigbeeInline);
      P.render();
    });
  }
  document.getElementById("btn-exit-submap")?.addEventListener("click", () => {
    S.protocolSubMap = null;
    S.selected = null;
    P.render();
    P.renderInspector();
    P.fitView();
  });

  if (btnIsolateRoom) btnIsolateRoom.addEventListener("click", () => { setIsolateRoom(!S.isolateRoom); });

  document.getElementById("filter-cat").addEventListener("change", e => { S.catFilter = e.target.value; P.render(); });
  document.getElementById("filter-status").addEventListener("change", e => { S.statusFilter = e.target.value; P.render(); });
  document.getElementById("btn-toggle-wifi").addEventListener("click", (e) => {
    S.hideWifi = !S.hideWifi;
    e.target.classList.toggle("active", S.hideWifi);
    P.render();
  });

  Object.assign(P, {
    getIsolatedVisibleIds, syncIsolateUi, setIsolateRoom, setRoomFilter, setIsolatedCustomIds, refreshRoomFilter,
    matchesFilter, updateStats,
  });
})();
