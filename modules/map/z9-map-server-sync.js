/* Z9 Control Center — Follows the map on the server: takes over what changed there without losing what was changed here. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const {
    S, authFetch, apiBase, clone, formatScanTime, getNode, flashBanner, ensureCustomIcons, renderCustomIconsGallery,
    serverHas, knownServerIds, networkOf, unsavedCopy, showUnsaved, saveData, tellUnsaved, render, isGenericVendor,
    renderNewDevices, renderInspector,
  } = P;

  // An integration sync (Nokia, SNMP, Homey, Hue, RouterOS, …) rewrote topology.json on the server: take it over
  // whole. The partial merge below only knows a few fields, dropped imported nodes and links, kept removed ones,
  // and the next Save then wrote that stale copy back over the sync.
  const SYNC_ID_KEYS = ["dirigeraId", "hueId", "homeyId", "haEntityId", "nokia", "unifi", "omada", "snmp", "routeros", "swos", "aruba", "arubaCentral", "nebula", "ilo"];
  function replaceWithServerTopology(srvTopo) {
    if (!srvTopo || !Array.isArray(srvTopo.nodes)) return;
    if (S.isDirty && S.serverState && networkOf(srvTopo) === networkOf(S.data)) {
      mergeNewerMap(srvTopo);
      return;
    }
    const next = clone(srvTopo);
    serverHas(srvTopo);
    next.links = Array.isArray(next.links) ? next.links : [];
    const keepDirty = S.isDirty;
    if (keepDirty) {
      // unsaved local work: keep moved positions and devices / links added here but not saved yet
      const local = new Map(S.data.nodes.map((n) => [n.id, n]));
      for (const n of next.nodes) {
        const l = local.get(n.id);
        if (l && Number.isFinite(l.x) && Number.isFinite(l.y)) { n.x = l.x; n.y = l.y; }
      }
      const ids = new Set(next.nodes.map((n) => n.id));
      for (const l of S.data.nodes) {
        if (!ids.has(l.id) && !SYNC_ID_KEYS.some((k) => l[k]) && !l.source) { next.nodes.push(clone(l)); ids.add(l.id); }
      }
      const linkIds = new Set(next.links.map((l) => l.id));
      for (const l of S.data.links) {
        if (!linkIds.has(l.id) && ids.has(l.from) && ids.has(l.to) && !l.source) next.links.push(clone(l));
      }
    }
    if (keepDirty && S.data.customIcons && typeof S.data.customIcons === "object") next.customIcons = Object.assign({}, next.customIcons || {}, S.data.customIcons);
    const before = S.data;
    S.data = next;
    ensureCustomIcons();
    saveData(keepDirty);
    tellMapLoaded(before);
    window.LanMapMerge?.onDataLoaded?.();
    if (S.selected?.kind === "node" && !getNode(S.selected.id)) S.selected = null;
    render();
    renderInspector();
  }

  async function reloadTopologyFromServer() {
    const r = await authFetch("/api/topology", { cache: "no-store" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    replaceWithServerTopology(await r.json());
  }

  const sameValue = (a, b) => a === b || JSON.stringify(a) === JSON.stringify(b);
  // Takes over what changed on the server since base. What was changed here since then stays.
  function takeChanges(mine, base, theirs, skip = []) {
    for (const k of new Set([...Object.keys(base), ...Object.keys(theirs)])) {
      if (skip.includes(k) || sameValue(base[k], theirs[k]) || !sameValue(mine[k], base[k])) continue;
      if (theirs[k] === undefined) delete mine[k];
      else mine[k] = clone(theirs[k]);
    }
  }
  function takeServerChanges(srvTopo) {
    if (!S.serverState) return;
    takeChanges(S.data, S.serverState, srvTopo, ["meta", "nodes", "links", "customIcons"]);
    const byId = (list) => new Map((list || []).map((x) => [x.id, x]));
    const gone = new Set();
    for (const kind of ["nodes", "links"]) {
      const base = byId(S.serverState[kind]), theirs = byId(srvTopo[kind]);
      // deleted on the server and not touched here
      S.data[kind] = S.data[kind].filter((x) => {
        const stays = !base.has(x.id) || theirs.has(x.id) || !sameValue(x, base.get(x.id));
        if (!stays && kind === "nodes") gone.add(x.id);
        return stays;
      });
      for (const x of S.data[kind]) if (base.has(x.id) && theirs.has(x.id)) takeChanges(x, base.get(x.id), theirs.get(x.id));
    }
    S.data.links = S.data.links.filter((l) => !gone.has(l.from) && !gone.has(l.to));
  }

  // The page has another map now. before: the one shown until then, when it came from the same server.
  const tellMapLoaded = (before) => window.dispatchEvent(new CustomEvent("lanmap:map-loaded", { detail: { before } }));

  function mergeServerSnapshot(srvTopo, extraMeta = {}) {
    if (!srvTopo) return;
    const before = { nodes: S.data.nodes.map((n) => ({ ...n })), links: S.data.links.map((l) => ({ ...l })) };
    takeServerChanges(srvTopo);
    if (srvTopo.customIcons && typeof srvTopo.customIcons === "object" && !Array.isArray(srvTopo.customIcons)) {
      S.data.customIcons = Object.assign({}, srvTopo.customIcons, ensureCustomIcons());
    }
    const byId = new Map((srvTopo.nodes || []).map(n => [n.id, n]));
    for (const n of S.data.nodes) {
      const fresh = byId.get(n.id);
      if (!fresh) continue;
      if (typeof fresh.online === "boolean") n.online = fresh.online;
      if (fresh.lastSeen) n.lastSeen = fresh.lastSeen;
      if (fresh.pingMs !== undefined) n.pingMs = fresh.pingMs;
      if (fresh.ips && fresh.ips.length) n.ips = fresh.ips;
      if (fresh.mac) n.mac = fresh.mac;
      if (fresh.macs) n.macs = fresh.macs;
      if (fresh.macIpMap) n.macIpMap = fresh.macIpMap;
      if (fresh.macInfo) n.macInfo = fresh.macInfo;
      if (fresh.vendor && isGenericVendor(n.vendor)) n.vendor = fresh.vendor;
      if (fresh.wifi) n.wifi = fresh.wifi; else delete n.wifi;
      if (fresh.aimesh) n.aimesh = fresh.aimesh; else delete n.aimesh;
      if (fresh.dhcpName) n.dhcpName = fresh.dhcpName;
      if (fresh.services) n.services = fresh.services;
      if (fresh.metrics) n.metrics = fresh.metrics;
      if (typeof fresh.dhcpStatic === "boolean") n.dhcpStatic = fresh.dhcpStatic; else delete n.dhcpStatic;
      if (Array.isArray(fresh.portForwards)) n.portForwards = fresh.portForwards; else delete n.portForwards;
      if (fresh.photo) n.photo = fresh.photo;
      if (Array.isArray(fresh.ports) && fresh.ports.length) n.ports = fresh.ports;
      if (Array.isArray(fresh.switchPorts)) n.switchPorts = fresh.switchPorts;
      if (Array.isArray(fresh.mergedNodes) && !Array.isArray(n.mergedNodes)) n.mergedNodes = clone(fresh.mergedNodes);
      if (fresh.dirigera) n.dirigera = fresh.dirigera;
      if (fresh.dirigeraId) n.dirigeraId = fresh.dirigeraId;
      if (fresh.dirigeraMeta) n.dirigeraMeta = fresh.dirigeraMeta;
      if (fresh.hue) n.hue = fresh.hue;
      if (fresh.hueId) n.hueId = fresh.hueId;
      if (fresh.hueMeta) n.hueMeta = fresh.hueMeta;
      if (fresh.sagemcom) n.sagemcom = fresh.sagemcom;
      if (fresh.hubId) n.hubId = fresh.hubId;
      if (fresh.protocol) n.protocol = fresh.protocol;
      if (typeof fresh.batteryPct === "number") n.batteryPct = fresh.batteryPct;
      else if ((fresh.dirigeraId || fresh.hueId) && fresh.batteryPct == null) delete n.batteryPct;
    }
    const known = knownServerIds();
    const existingNodeIds = new Set(S.data.nodes.map(n => n.id));
    for (const fn of (srvTopo.nodes || [])) {
      if (fn?.id && !existingNodeIds.has(fn.id) && !known.has(fn.id)) {
        S.data.nodes.push(clone(fn));
        existingNodeIds.add(fn.id);
      }
    }
    const freshLinksById = new Map((srvTopo.links || []).map(l => [l.id, l]));
    for (const l of S.data.links) {
      const fl = freshLinksById.get(l.id);
      if (fl && l.type === "wifi") {
        l.from = fl.from;
        if (fl.label) l.label = fl.label;
      }
    }
    const existingLinkIds = new Set(S.data.links.map(l => l.id));
    for (const fl of (srvTopo.links || [])) {
      if (fl?.id && !existingLinkIds.has(fl.id) && !known.has(`l:${fl.id}`) && existingNodeIds.has(fl.from) && existingNodeIds.has(fl.to)) {
        S.data.links.push(clone(fl));
        existingLinkIds.add(fl.id);
      }
    }
    serverHas(srvTopo);
    const dismissedSet = new Set([
      ...(Array.isArray(S.data.meta?.dismissedMergePairs) ? S.data.meta.dismissedMergePairs : []),
      ...(Array.isArray(srvTopo.meta?.dismissedMergePairs) ? srvTopo.meta.dismissedMergePairs : [])
    ]);
    S.data.meta = Object.assign({}, S.data.meta || {}, {
      scannedAt: extraMeta.scannedAt || srvTopo.meta?.scannedAt || S.data.meta?.scannedAt,
      version: extraMeta.version || srvTopo.meta?.version || S.data.meta?.version || 1,  // never made up: a save compares it
      router: extraMeta.router || srvTopo.meta?.router || S.data.meta?.router,
      dismissedMergePairs: dismissedSet.size ? [...dismissedSet] : S.data.meta?.dismissedMergePairs
    });
    tellMapLoaded(before);
    window.LanMapMerge?.onDataLoaded?.();
    window.LanMapMovedDevice?.check?.();
    window.LanMapLiveHud.render();
  }

  function mergeNewerMap(srvTopo) {
    mergeServerSnapshot(srvTopo, { version: srvTopo.meta?.version });
    if (srvTopo.meta?.pgVersion) S.data.meta.pgVersion = srvTopo.meta.pgVersion;
    if (S.selected?.kind === "node" && !getNode(S.selected.id)) S.selected = null;
    saveData(true);
    render();
    renderInspector();
  }

  let pointerDown = false;
  window.addEventListener("pointerdown", () => { pointerDown = true; }, true);
  for (const type of ["pointerup", "pointercancel", "blur"]) window.addEventListener(type, () => { pointerDown = false; }, true);
  // Drawing the map again would drop a device that is being dragged and what is being typed about it.
  const busyOnMap = () => pointerDown || !!document.activeElement?.closest?.("#insp-body input, #insp-body textarea, #insp-body select");

  async function pollTopologyVersion() {
    if (!location.protocol.startsWith("http") || document.hidden || S.saving || busyOnMap()) return;
    // Also an older one: a backup of the server was put back.
    const isOther = (v) => Number(v || 0) > 0 && Number(v) !== Number(S.data.meta?.version || 0);
    try {
      const vr = await authFetch(`${apiBase()}/api/topology/version`);
      if (!vr.ok) return;
      const now = await vr.json();
      const switched = (now.workspaceId || "") !== networkOf(S.data);
      if (switched && S.isDirty) {  // what was changed here belongs to the network shown before
        flashBanner(`⚠ ${window.LanMapCore.serverText("v50WsErrOther", "The server now shows another client network, so this map was not saved. Load the page again.")}`, 14000);
        return;
      }
      if (!switched && !isOther(now.version)) return;
      const topoResp = await authFetch(`${apiBase()}/api/topology`, { cache: "no-store" });
      if (!topoResp.ok) return;
      const srvTopo = await topoResp.json();
      if (S.saving || busyOnMap() || (!switched && !isOther(srvTopo.meta?.version))) return;
      if (S.isDirty) mergeNewerMap(srvTopo);
      else replaceWithServerTopology(srvTopo);
    } catch {}
  }
  setInterval(pollTopologyVersion, 15000);

  async function checkServerState() {
    try {
      if (location.protocol.startsWith("http")) {
        const topoResp = await authFetch("/api/topology", { cache: "no-store" });
        if (topoResp.ok) {
          const srvTopo = await topoResp.json();
          const back = !S.isDirty && !S.data.meta?.version ? unsavedCopy(srvTopo) : null;  // from before the sign-in
          if (back) {
            showUnsaved(back);
            ensureCustomIcons();
            tellUnsaved();
          }
          const sameNetwork = networkOf(srvTopo) === networkOf(S.data);
          const sameVersion = sameNetwork && (srvTopo.meta?.version || 0) === (S.data.meta?.version || 0);
          if (sameVersion && (S.data.nodes.length || !srvTopo.nodes?.length)) {
            S.serverState = srvTopo;
            if (back) { tellMapLoaded(); render(); renderInspector(); }
          } else if (!S.isDirty) {
            replaceWithServerTopology(srvTopo);
            if (S.activeTab === "settings") renderCustomIconsGallery();
          } else if (sameNetwork) {
            mergeNewerMap(srvTopo);
          }
        }
      }
      const ndResp = await fetch(`${apiBase()}/api/new-devices`);
      if (ndResp.ok) {
        const ndRes = await ndResp.json();
        if (ndRes.ok && Array.isArray(ndRes.newMacs) && ndRes.newMacs.length) {
          S.discoveredNewMacs = ndRes.newMacs;
          renderNewDevices();
        }
      }
      const asResp = await fetch(`${apiBase()}/api/asus-status`);
      if (asResp.ok) {
        const st = await asResp.json();
        if (st.configured) {
          P.btnAsusSync.title = `${(P.ROUTER_BRANDS[st.routerType] || P.ROUTER_BRANDS.asus).name}: ${st.host}${st.lastSyncAt ? " · " + formatScanTime(st.lastSyncAt) : ""}`;
          if (st.router && !S.data.meta?.router) {
            S.data.meta = Object.assign({}, S.data.meta || {}, { router: st.router });
            if (!S.selected) renderInspector();
          }
        } else {
          P.btnAsusSync.title = window.LanMapCore.serverText("routerNotSetUp", "No router is set up yet. Add it in Settings.");
        }
      }
    } catch {}
  }

  Object.assign(P, {
    replaceWithServerTopology, reloadTopologyFromServer, tellMapLoaded, mergeServerSnapshot, mergeNewerMap,
    pollTopologyVersion, checkServerState,
  });
})();
