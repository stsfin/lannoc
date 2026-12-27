/* Z9 Control Center — The bar with views of the map: all of it, single rooms and own saved views. */
(() => {
  "use strict";

  const { t, esc, askDelete } = window.LanMapCore;
  const BOOKMARKS_KEY = "lanmap_bookmarks_v1";
  const app = () => window.LanMapApp;
  const nodesNow = () => app()?.getData?.()?.nodes || [];
  let activeId = "preset-full";

  // Own views, kept in this browser.
  function ownViews() {
    try {
      const list = JSON.parse(localStorage.getItem(BOOKMARKS_KEY) || "[]");
      return (Array.isArray(list) ? list : []).filter((b) => b?.custom === true && typeof b.name === "string"
        && ["x", "y", "scale"].every((k) => typeof b.view?.[k] === "number"));
    } catch (_) {
      return [];
    }
  }

  function saveOwnViews(list) {
    try { localStorage.setItem(BOOKMARKS_KEY, JSON.stringify(list)); } catch (_) { /* no storage: it lasts until the page is closed */ }
  }

  const isRackNode = (n) => /\b(?:rack|10g|10gbe|nas|cluster|lab)\b/i.test(`${n?.label || ""} ${n?.vendor || ""} ${n?.notes || ""} ${n?.room || ""}`);

  function allViews() {
    const nodes = nodesNow();
    const rooms = [...new Set(nodes.map((n) => String(n?.room || "").trim()).filter((r) => r && r.toLowerCase() !== "all"))];
    const views = [{ id: "preset-full", name: t("bmFullMap", "Full Map"), preset: "full" }];
    if (nodes.length > 4 && nodes.some(isRackNode)) views.push({ id: "preset-rack", name: t("bmRackLab", "Rack / 10G Lab"), preset: "rack" });
    const defaultRoom = ["network", "verkko", "nätverk", "netzwerk", "réseau", "síť", "rete", "sieć", "võrk", "tīkls", "tinklas"];
    if (rooms.length > 1 || (rooms.length === 1 && !defaultRoom.includes(rooms[0].toLowerCase()))) {
      for (const room of rooms.slice(0, 8)) views.push({ id: `preset-room-${room}`, name: room, preset: "room", room });
    }
    return [...views, ...ownViews()];
  }

  function zoomToNodes(nodes, emptyMsg) {
    if (!nodes.length) {
      app().flashBanner(emptyMsg, 3500);
      return;
    }
    const rect = app().getCanvasWrap().getBoundingClientRect();
    if (!(rect.width > 0 && rect.height > 0)) return;
    const { w: cw, h: ch } = app().getCardSize();
    const span = (axis, pad) => {
      const all = nodes.map((n) => Number(n[axis]) || 0);
      const from = Math.min(...all) - pad;
      return { from, size: Math.max(140, Math.max(...all) + pad - from) };
    };
    const x = span("x", cw / 2 + 56);
    const y = span("y", ch / 2 + 56);
    const scale = Math.min(1.35, Math.max(0.32, Math.min(rect.width / x.size, rect.height / y.size)));
    showView({ x: (rect.width - x.size * scale) / 2 - x.from * scale, y: (rect.height - y.size * scale) / 2 - y.from * scale, scale });
  }

  function showView(view) {
    app().setView(view);
    app().applyTransform();
    window.LanMapMinimap?.draw?.();
  }

  function activate(bm) {
    activeId = bm.id;
    if (bm.preset === "full") {
      app().setIsolatedCustomIds(null, { skipFit: true });
      app().setRoomFilter("all");
      app().fitView();
    } else if (bm.preset === "rack") {
      const rack = nodesNow().filter(isRackNode);
      app().setRoomFilter("all");
      app().setIsolatedCustomIds(app().getIsolateRoom() && rack.length ? rack.map((n) => n.id) : null, { skipFit: true });
      zoomToNodes(rack, t("noRackDevs", "No Rack / 10G Lab devices found"));
    } else if (bm.preset === "room") {
      app().setIsolatedCustomIds(null, { skipFit: true });
      app().setRoomFilter(bm.room);
      const inRoom = (n) => { const r = String(n.room || "").trim(); return r === bm.room || r.startsWith(`${bm.room} `); };  // as the room filter does
      zoomToNodes(nodesNow().filter(inRoom), t("noDevsInRoom", 'No devices found in "{room}"', { room: bm.room }));
    } else {
      app().setIsolatedCustomIds(null, { skipFit: true });
      showView(bm.view);
    }
    draw();
  }

  function draw() {
    const bar = document.getElementById("bookmarks-bar");
    if (!bar) return;
    const pill = (label, attrs, cls = "") => `<button type="button" class="bookmark-pill${cls}" ${attrs}>${label}</button>`;
    const isolated = Boolean(app()?.getIsolateRoom?.());
    bar.innerHTML = allViews().map((bm) => pill(
      esc(bm.name) + (bm.custom ? `<span class="bm-del" data-bm-del="${esc(bm.id)}" title="${esc(t("removeBookmarkTitle", "Remove bookmark"))}">×</span>` : ""),
      `data-bm-id="${esc(bm.id)}"`, bm.id === activeId ? " active" : "")).join("")
      + pill(esc(t("zigbeeMap", "📡 IoT Map")), `id="btn-bm-zigbee" title="${esc(t("zigbeeMapTitle", "Open IoT Devices Sub-Map"))}"`, app()?.getProtocolSubMap?.() === "zigbee" ? " active" : "")
      + pill(esc(isolated ? t("onlyRoomOn", "🎯 Room Only: ON") : t("onlyRoom", "🎯 Only Room")),
        `id="btn-bm-isolate" title="${esc(t("onlyRoomTitle", "Only show devices in the selected room / view"))}"`, ` isolate-pill${isolated ? " active" : ""}`)
      + pill(esc(t("saveView", "+ Save View")), `id="btn-save-bookmark" title="${esc(t("saveViewTitle", "Save current camera pan & zoom"))}"`, " add-bm");
  }

  async function addView() {
    const v = app().getView();  // as it is now: the map may move while the name is typed
    const view = { x: Math.round(v.x * 10) / 10, y: Math.round(v.y * 10) / 10, scale: Math.round(v.scale * 1000) / 1000 };
    const typed = await window.LanMapUI.prompt(t("bmPromptName", "Camera bookmark name:"), t("bmDefaultView", "View {n}", { n: ownViews().length + 1 }), { title: t("saveView", "+ Save View") });
    const name = String(typed || "").trim().slice(0, 32);
    if (!name) return;
    const bm = { id: `bm-${Date.now()}`, name, custom: true, view };
    saveOwnViews([...ownViews(), bm]);
    activeId = bm.id;
    draw();
    app().flashBanner(t("bmSavedBanner", '🔖 Saved camera view "{name}"', { name }), 3000);
  }

  async function removeView(id) {
    const bm = ownViews().find((b) => b.id === id);
    if (!bm || !(await askDelete(bm.name))) return;
    saveOwnViews(ownViews().filter((b) => b.id !== id));
    if (activeId === id) activeId = "preset-full";
    draw();
  }

  document.getElementById("bookmarks-bar")?.addEventListener("click", (e) => {
    const hit = (sel) => e.target.closest(sel);
    if (hit("#btn-bm-zigbee")) {
      app().setProtocolSubMap(app().getProtocolSubMap() === "zigbee" ? null : "zigbee");
      draw();
    } else if (hit("#btn-bm-isolate")) app().setIsolateRoom(!app().getIsolateRoom());
    else if (hit("[data-bm-del]")) removeView(hit("[data-bm-del]").dataset.bmDel);
    else if (hit("#btn-save-bookmark")) addView();
    else if (hit("[data-bm-id]")) {
      const bm = allViews().find((b) => b.id === hit("[data-bm-id]").dataset.bmId);
      if (bm) activate(bm);
    }
  });
  window.addEventListener("lanmap:map-loaded", draw);
  window.addEventListener("lanmap:tab", (e) => { if (e.detail === "map") draw(); });
  window.addEventListener("lanmap:langchange", draw);

  window.LanMapBookmarks = { draw };
})();
