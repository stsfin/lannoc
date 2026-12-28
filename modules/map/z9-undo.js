/* Z9 Control Center — Undo and redo for changes on the map. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);
  const app = () => window.LanMapApp;
  const MAX_STEPS = 35;
  // Written by the server and the scans. A step back must not bring back old values of these.
  const SERVER_META = ["version", "pgVersion", "workspaceId", "scannedAt", "router"];
  const LIVE = ["online", "lastSeen", "pingMs", "wifi", "metrics", "ipv6Found", "ipv6SeenAt"];

  let undoStack = [];
  let redoStack = [];
  let network = "";  // the client network the steps belong to
  let count = 0;     // goes up at every change of the map, so that others can tell whether it is still as they left it

  const keep = (target, source, keys) => {
    for (const k of keys) {
      if (source?.[k] === undefined) delete target[k];
      else target[k] = source[k];
    }
  };

  function serialize(d) {
    return JSON.stringify({ nodes: d.nodes || [], links: d.links || [], meta: d.meta || {}, customIcons: d.customIcons || {} });
  }

  function updateButtons() {
    const set = (id, stack, reasonText, emptyText) => {
      const btn = byId(id);
      if (!btn) return;
      const top = stack[stack.length - 1];
      btn.disabled = !top;
      btn.title = top ? reasonText().replace("{reason}", top.reason) : emptyText();
    };
    set("btn-undo", undoStack, () => t("undoReasonTip", "Undo: {reason} (Ctrl+Z)"), () => t("undoEmptyTip", "Undo (Ctrl+Z)"));
    set("btn-redo", redoStack, () => t("redoReasonTip", "Redo: {reason} (Ctrl+Y)"), () => t("redoEmptyTip", "Redo (Ctrl+Y)"));
  }

  // Steps of one client network must never be put on the map of another.
  function sameNetwork() {
    const now = app()?.getData?.()?.meta?.workspaceId || "";
    if (now === network) return true;
    network = now;
    undoStack = [];
    redoStack = [];
    count += 1;
    updateButtons();
    return false;
  }

  function remember(stack, entry) {
    stack.push(entry);
    if (stack.length > MAX_STEPS) stack.shift();
  }

  // Call it before a change. reason: the change in a few words, in the language of the page.
  function push(reason) {
    const d = app()?.getData?.();
    if (!d) return;
    sameNetwork();
    count += 1;
    const json = serialize(d);
    if (undoStack.length && undoStack[undoStack.length - 1].json === json) return;
    remember(undoStack, { json, reason: String(reason || t("editDevice", "Edit Device")) });
    redoStack = [];
    updateButtons();
  }

  function show(entry) {
    const snap = JSON.parse(entry.json);
    const cur = app().getData() || {};
    const now = new Map((cur.nodes || []).map((n) => [n.id, n]));
    for (const n of snap.nodes) if (now.has(n.id)) keep(n, now.get(n.id), LIVE);
    keep(snap.meta, cur.meta, SERVER_META);
    app().setData(Object.assign({}, cur, snap));

    const sel = app().getSelected();
    const list = sel?.kind === "node" ? snap.nodes : sel?.kind === "link" ? snap.links : null;
    if (list && !list.some((x) => x.id === sel.id)) app().setSelected(null);

    app().saveData(true);
    app().render();
    app().renderInspector();
    app().renderNewDevices?.();
    app().renderNetworksSettings?.();
    if (app().getActiveTab() === "settings") app().renderCustomIconsGallery?.();
    window.LanMapFloorplan.sync();
    window.LanMapMultiSelect.draw();
    updateButtons();
  }

  function step(from, to, said) {
    if (!sameNetwork() || !from.length || app().isReadOnly()) return;
    const entry = from.pop();
    remember(to, { json: serialize(app().getData()), reason: entry.reason });
    count += 1;
    show(entry);
    app().flashBanner(said().replace("{reason}", entry.reason), 3000);
  }
  const undo = () => step(undoStack, redoStack, () => t("undidBanner", "↩ Undid: {reason}"));
  const redo = () => step(redoStack, undoStack, () => t("redidBanner", "↪ Redid: {reason}"));

  // The server had a newer map. What it added, changed or deleted goes into the steps too, or undo would take it back.
  function follow(before) {
    if (!sameNetwork() || !before) return;
    const after = app().getData();
    const changes = ["nodes", "links"].map((kind) => {
      const old = new Map((before[kind] || []).map((x) => [x.id, JSON.stringify(x)]));
      const next = new Map((after[kind] || []).map((x) => [x.id, x]));
      const added = [...next.values()].filter((x) => !old.has(x.id));
      const gone = new Set([...old.keys()].filter((id) => !next.has(id)));
      const edited = new Set([...old.keys()].filter((id) => next.has(id) && JSON.stringify(next.get(id)) !== old.get(id)));
      return { kind, old, next, added, gone, edited };
    });
    if (!changes.some((c) => c.added.length || c.gone.size || c.edited.size)) return;
    count += 1;
    for (const entry of [...undoStack, ...redoStack]) {
      const snap = JSON.parse(entry.json);
      for (const c of changes) {
        const ids = new Set(snap[c.kind].map((x) => x.id));
        snap[c.kind] = snap[c.kind]
          .filter((x) => !c.gone.has(x.id))
          .map((x) => (c.edited.has(x.id) && JSON.stringify(x) === c.old.get(x.id) ? c.next.get(x.id) : x))
          .concat(c.added.filter((x) => !ids.has(x.id)));
      }
      const nodeIds = new Set(snap.nodes.map((n) => n.id));
      snap.links = snap.links.filter((l) => nodeIds.has(l.from) && nodeIds.has(l.to));
      entry.json = JSON.stringify(snap);
    }
  }

  byId("btn-undo")?.addEventListener("click", undo);
  byId("btn-redo")?.addEventListener("click", redo);
  window.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || !app()) return;
    const tag = e.target?.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || e.target?.isContentEditable) return;
    if (document.querySelector(".modal-backdrop.open, .lmui-backdrop") || app().isReadOnly()) return;
    const k = String(e.key || "").toLowerCase();
    if (k !== "z" && (k !== "y" || e.shiftKey)) return;
    e.preventDefault();
    if (k === "y" || e.shiftKey) redo();
    else undo();
  });
  window.addEventListener("lanmap:ready", () => { network = app().getData()?.meta?.workspaceId || ""; updateButtons(); });
  window.addEventListener("lanmap:map-loaded", (e) => { follow(e.detail?.before); updateButtons(); });
  window.addEventListener("lanmap:langchange", updateButtons);

  window.LanMapUndo = { push, changes: () => { sameNetwork(); return count; } };
})();
