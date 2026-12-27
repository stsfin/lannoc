/* Z9 Control Center — Loading and saving the map: what is not saved yet, its copy in this browser, the Save button and Reset. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const {
    S, isReadOnly, authFetch, apiBase, STORAGE_KEY, clone, reportRequestError, flashBanner, ensureCustomIcons,
    renderCustomIconsGallery,
  } = P;

  const saveServerBtn = document.getElementById("btn-save-server");

  // What was changed here and not saved yet outlives a reload: UNSAVED_KEY is "1" while the copy of the map in this
  // browser holds such changes, and BASE_KEY then holds the server's map they were made on.
  const UNSAVED_KEY = "lanmap_unsaved_v1", BASE_KEY = "lanmap_server_map_v1";
  const stored = (key) => { try { return localStorage.getItem(key); } catch (_) { return null; } };
  function store(key, value) {
    try {
      if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value);
      return true;
    } catch (_) { return false; }  // no storage, or it is full
  }
  const isGuest = new URLSearchParams(location.search).has("guest");  // a guest's browser keeps no copy of the map

  function setDirty(dirty) {
    const was = S.isDirty;
    S.isDirty = !!dirty;
    if (S.isDirty) {
      S.edits++;
      store(UNSAVED_KEY, "1");
      if (!was && S.serverState) store(BASE_KEY, JSON.stringify(S.serverState));
    } else if (was || stored(UNSAVED_KEY) === null) {
      store(UNSAVED_KEY, "0");
      store(BASE_KEY, null);
    }
    if (!saveServerBtn) return;
    saveServerBtn.disabled = !S.isDirty;
    saveServerBtn.classList.toggle("dirty", S.isDirty);
    saveServerBtn.textContent = S.isDirty
      ? (window.LanMapI18n?.t?.("ui.saveDirty", "💾 Save*") || "💾 Save*")
      : (window.LanMapI18n?.t?.("ui.v61Saved", "Saved") ? `💾 ${window.LanMapI18n.t("ui.v61Saved", "Saved")}` : "💾 Saved");
  }

  // The devices and links the server is known to have. What it has beyond these is new and belongs on this page; what is
  // known but missing here was deleted here and not saved yet.
  const KNOWN_KEY = "lanmap_server_ids_v1";
  const idsOf = (topo) => [...(topo?.nodes || []).map((n) => n.id), ...(topo?.links || []).map((l) => `l:${l.id}`)];

  function serverHas(topo) {
    S.serverState = clone(topo);
    if (isGuest) return;
    store(KNOWN_KEY, JSON.stringify(idsOf(topo)));
    if (S.isDirty) store(BASE_KEY, JSON.stringify(topo));
  }
  function knownServerIds() {
    try { const ids = JSON.parse(localStorage.getItem(KNOWN_KEY) || ""); if (Array.isArray(ids)) return new Set(ids); } catch (_) {}
    return new Set(idsOf(S.data));
  }

  const networkOf = (topo) => topo?.meta?.workspaceId || "";  // the client network a map belongs to, empty for the main one

  const parsedMap = (key) => {
    try { const topo = JSON.parse(stored(key)); return Array.isArray(topo?.nodes) && Array.isArray(topo.links) ? topo : null; } catch (_) { return null; }
  };
  // The copy with changes that were not saved yet, when it belongs to the same client network as the server's map.
  function unsavedCopy(srvTopo) {
    const copy = isGuest ? null : parsedMap(STORAGE_KEY);
    const flag = stored(UNSAVED_KEY);
    if (!copy || flag === "0" || (srvTopo && networkOf(copy) !== networkOf(srvTopo))) return null;
    if (flag === "1" || !srvTopo) return copy;
    // Before 5.38 nothing told whether the copy was saved.
    const drawn = (topo) => JSON.stringify([topo.nodes.map((n) => [n.id, n.x, n.y, n.label, n.room]), topo.links.map((l) => [l.id, l.from, l.to])]);
    return (copy.meta?.version || 0) === (srvTopo.meta?.version || 1) && drawn(copy) !== drawn(srvTopo) ? copy : null;
  }
  function showUnsaved(copy) {
    S.data = copy;
    S.serverState = parsedMap(BASE_KEY);
    setDirty(true);
  }

  function loadData() {
    if (window.LANMAP_LOGIN_REQUIRED && !window.TOPOLOGY_DATA) {
      // Not signed in: the server keeps its map back, and the copy in this browser isn't shown either. Version 0, so
      // that the server's map is taken after the sign-in.
      S.data = { meta: { version: 0 }, nodes: [], links: [], customIcons: {} };
      return;
    }
    const copy = unsavedCopy(window.TOPOLOGY_DATA);
    if (copy) {
      showUnsaved(copy);
    } else {
      S.data = clone(window.TOPOLOGY_DATA || { meta: { version: 1 }, nodes: [], links: [], customIcons: {} });
      serverHas(S.data);
      keepCopy();
    }
    ensureCustomIcons();
  }
  function keepCopy() {
    // Another tab may have put changes there that are not saved yet.
    if (isGuest || (!S.isDirty && stored(UNSAVED_KEY) === "1" && stored(STORAGE_KEY))) return;
    const text = JSON.stringify(S.data);
    if (store(STORAGE_KEY, text)) return;
    store(BASE_KEY, null);  // full: the map itself comes first
    store(STORAGE_KEY, text);
  }
  // Signed out of a server that shows its map only after a sign-in. What was not saved yet stays for the next one.
  function forgetCopy() {
    if (stored(UNSAVED_KEY) === "1") return;
    for (const key of [STORAGE_KEY, KNOWN_KEY, BASE_KEY]) store(key, null);
  }
  function saveData(markDirty = true) {
    if (markDirty) setDirty(true);
    keepCopy();
    P.updateStats();
  }

  loadData();

  saveServerBtn.addEventListener("click", async () => {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const needAdmin = window.LanMapCore.serverText("mapNeedAdmin", "Only a signed-in administrator can save the map.");
    if (isReadOnly()) {
      if (window.LanMapViewLock.isLocked()) window.LanMapViewLock.openPinModal(needAdmin);
      else flashBanner(window.LanMapCore.serverText("mapReadOnly", "This page is in read-only mode. Switch to admin mode to save the map."), 3500);
      return;
    }
    if (S.saving) return;
    S.saving = true;
    saveServerBtn.disabled = true;
    saveServerBtn.textContent = t("ui.savingBtn", "⏳ Saving...");
    try {
      let resp, res, sent, editsSent, merged = false;
      for (let tries = 0; ; tries++) {
        sent = clone(S.data);
        editsSent = S.edits;
        resp = await authFetch(`${apiBase()}/api/save-topology`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...sent, expectedVersion: Number(sent.meta?.version) || 1 })
        });
        res = await resp.json().catch(() => ({}));
        if (resp.status !== 409 || !res.serverVersion || tries > 2) break;
        // The map was changed meanwhile: take that over, then save both.
        const latest = await authFetch(`${apiBase()}/api/topology`, { cache: "no-store" });
        if (!latest.ok) break;
        P.mergeNewerMap(await latest.json());
        merged = true;
      }
      if (resp.status === 401) {
        setDirty(true);
        flashBanner(`🔒 ${needAdmin}`, 3500);
        return;
      }
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      const saved = { version: res.version, ...(res.pgVersion ? { pgVersion: res.pgVersion } : {}) };
      sent.meta = { ...sent.meta, ...saved };
      S.data.meta = { ...S.data.meta, ...saved };
      serverHas(sent);
      setDirty(S.edits !== editsSent);  // what was changed during the save is not in it
      saveData(false);
      P.pruneDiscoveredMacs();
      P.renderNewDevices();
      if (!S.selected) P.renderInspector();
      window.LanMapMapBackups.onMapSaved();
      flashBanner(merged
        ? window.LanMapCore.serverText("mapSavedBoth", "✓ Map saved. It had been changed elsewhere meanwhile, and those changes are kept too.")
        : window.LanMapCore.serverText("mapSaved", "✓ Map saved on the server (version {v}).", { v: res.version }), 4500);
    } catch (err) {
      setDirty(true);
      reportRequestError(err, t("v24SaveBtn", "Save"));
    } finally {
      S.saving = false;
    }
  });

  const tellUnsaved = () => flashBanner(window.LanMapCore.serverText("mapUnsavedBack", "Your changes to the map that were not saved yet are still here. Press Save to keep them."), 7000);

  document.getElementById("btn-reset").addEventListener("click", async () => {
    if (S.saving) return;
    if (!(await window.LanMapUI.confirm(window.LanMapCore.serverText("mapResetAsk", "Discard the unsaved changes in this browser and load the map from the server again?"), { danger: true }))) return;
    const before = S.data;
    setDirty(false);
    store(STORAGE_KEY, null);
    let loadedFromServer = false;
    if (location.protocol.startsWith("http")) {
      try {
        const resp = await authFetch("/api/topology");
        if (resp.ok) {
          S.data = await resp.json();
          serverHas(S.data);
          ensureCustomIcons();
          keepCopy();
          loadedFromServer = true;
        }
      } catch {}
    }
    if (!loadedFromServer) loadData();
    ensureCustomIcons();
    S.selected = null;
    P.tellMapLoaded(before);
    window.LanMapMerge?.onDataLoaded?.();
    P.render(); P.renderInspector(); P.fitView();
    if (S.activeTab === "settings") renderCustomIconsGallery();
  });

  setDirty(S.isDirty);
  if (S.isDirty) tellUnsaved();

  Object.assign(P, { setDirty, serverHas, knownServerIds, networkOf, unsavedCopy, showUnsaved, forgetCopy, saveData, tellUnsaved });
})();
