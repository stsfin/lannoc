/* Z9 Control Center — Several devices at once: a selection box on the map, and aligning what it caught. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);
  const app = () => window.LanMapApp;
  let multiSelectedIds = new Set();
  let boxSelectMode = false;
  let marqueeActive = false;
  let marqueeSuppressClickUntil = 0;

  function setBoxSelectMode(on) {
    boxSelectMode = on;
    byId("btn-box-select")?.classList.toggle("active", on);
    byId("canvas-wrap")?.classList.toggle("box-select-mode", on);
  }

  // drawn: the caller draws the map itself, here only the marks go.
  function clearMultiSelection(drawn = false) {
    const had = multiSelectedIds.size > 0;
    multiSelectedIds.clear();
    renderMultiSelectBar();
    if (!had) return;
    if (drawn) document.querySelectorAll("#nodes-layer .node-group.multi-selected").forEach((el) => el.classList.remove("multi-selected"));
    else app()?.render?.();
  }

  const selectedNodes = () => (app()?.getData?.()?.nodes || []).filter((n) => multiSelectedIds.has(n.id));

  function alignMultiSelected(mode) {
    const nodes = selectedNodes();
    if (app().isReadOnly() || nodes.length < 2) return;
    const snap10 = (v) => Math.round(v / 10) * 10;
    const at = (n, axis) => Number(n[axis]) || 0;
    window.LanMapUndo.push(t("undoArrange", "Arrange devices"));

    if (mode === "left" || mode === "top") {
      const axis = mode === "left" ? "x" : "y";
      const min = snap10(Math.min(...nodes.map((n) => at(n, axis))));
      for (const n of nodes) n[axis] = min;
    } else {
      const [axis, other] = mode === "dist-h" ? ["x", "y"] : ["y", "x"];
      const sorted = [...nodes].sort((a, b) => at(a, axis) - at(b, axis) || at(a, other) - at(b, other));
      const min = at(sorted[0], axis);
      const span = at(sorted[sorted.length - 1], axis) - min;
      sorted.forEach((n, i) => { n[axis] = snap10(min + (span * i) / (sorted.length - 1)); });
    }
    app().saveData(true);
    app().render();
  }

  function renderMultiSelectBar() {
    const bar = byId("multi-select-bar");
    if (!bar) return;
    const count = selectedNodes().length;
    bar.classList.toggle("hidden", count < 2);
    if (count < 2) {
      bar.innerHTML = "";
      return;
    }
    const button = (act, label, title) => `<button type="button" class="btn xs" data-ms-act="${act}" title="${esc(title)}">${esc(label)}</button>`;
    bar.innerHTML = `
      <span class="ms-count">${esc(t("msSelected", "{n} selected")).replace("{n}", `<b>${count}</b>`)}</span>
      ${button("left", t("msAlignLeftBtn", "⬅ Align Left"), t("msAlignLeftTitle", "Align Left edges"))}
      ${button("top", t("msAlignTopBtn", "⬆ Align Top"), t("msAlignTopTitle", "Align Top edges"))}
      ${button("dist-h", t("msDistHBtn", "↔ Distribute H"), t("msDistHTitle", "Distribute Horizontally"))}
      ${button("dist-v", t("msDistVBtn", "↕ Distribute V"), t("msDistVTitle", "Distribute Vertically"))}
      ${button("clear", t("msClearBtn", "✕ Clear"), t("msClearTitle", "Clear multi-selection"))}
    `;
  }

  function bindBoxSelectionEvents() {
    const wrap = app()?.getCanvasWrap?.() || byId("canvas-wrap");
    const svg = app()?.getSvg?.() || byId("svg");
    if (!wrap || !svg) return;

    let downPos = null;
    let downOnBackground = false;
    let downOnItem = false;

    wrap.addEventListener("mousedown", (e) => {
      if (e.button !== 0) return;
      const target = e.target;
      const isBg = target === svg || target === wrap;
      downPos = { x: e.clientX, y: e.clientY };
      downOnBackground = isBg;
      downOnItem = Boolean(target.closest?.(".node-group") || target.closest?.(".link-hit"));

      if (!isBg) return;
      if (!(e.shiftKey || boxSelectMode)) return;
      if (app().isReadOnly()) return;

      e.preventDefault();
      marqueeActive = true;
      const rect = wrap.getBoundingClientRect();
      const x0 = e.clientX - rect.left;
      const y0 = e.clientY - rect.top;

      const box = document.createElement("div");
      box.className = "selection-marquee";
      box.style.left = `${x0}px`;
      box.style.top = `${y0}px`;
      box.style.width = "0px";
      box.style.height = "0px";
      wrap.appendChild(box);

      let curW = 0;
      let curH = 0;
      let curLeft = x0;
      let curTop = y0;

      const onMove = (ev) => {
        const x1 = ev.clientX - rect.left;
        const y1 = ev.clientY - rect.top;
        curLeft = Math.min(x0, x1);
        curTop = Math.min(y0, y1);
        curW = Math.abs(x1 - x0);
        curH = Math.abs(y1 - y0);
        box.style.left = `${curLeft}px`;
        box.style.top = `${curTop}px`;
        box.style.width = `${curW}px`;
        box.style.height = `${curH}px`;
      };

      const onUp = () => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        marqueeActive = false;
        box.remove();

        if (curW < 4 && curH < 4) {
          if (!e.shiftKey) clearMultiSelection();
          return;
        }

        marqueeSuppressClickUntil = Date.now() + 80;
        const v = app()?.getView?.() || { x: 0, y: 0, scale: 1 };
        const scale = v.scale || 1;
        const worldMinX = (curLeft - v.x) / scale;
        const worldMaxX = (curLeft + curW - v.x) / scale;
        const worldMinY = (curTop - v.y) / scale;
        const worldMaxY = (curTop + curH - v.y) / scale;

        const size = app()?.getCardSize?.() || { w: 158, h: 56 };
        const halfW = (size.w ?? size.width ?? 158) / 2;
        const halfH = (size.h ?? size.height ?? 56) / 2;

        const nextIds = new Set();
        const nodes = app()?.getData?.()?.nodes || [];
        // only devices that are actually drawn: not other floors / sites, folded Zigbee children,
        // isolated rooms, hidden Wi-Fi or map filters (Align / group-drag would move those unseen)
        const drawn = new Set(
          [...document.querySelectorAll("#nodes-layer .node-group[data-id]")]
            .filter((g) => !g.classList.contains("v55-filtered-out") && g.style.display !== "none")
            .map((g) => g.dataset.id)
        );
        for (const n of nodes) {
          if (!drawn.has(n.id)) continue;
          const nx = Number(n.x) || 0;
          const ny = Number(n.y) || 0;
          if (
            nx + halfW >= worldMinX &&
            nx - halfW <= worldMaxX &&
            ny + halfH >= worldMinY &&
            ny - halfH <= worldMaxY
          ) {
            nextIds.add(n.id);
          }
        }
        multiSelectedIds = nextIds;
        if (multiSelectedIds.size === 1) {
          const onlyId = [...multiSelectedIds][0];
          multiSelectedIds.clear();
          app()?.setSelected?.({ kind: "node", id: onlyId });
        } else if (multiSelectedIds.size >= 2) {
          app()?.setSelected?.(null);
        }
        renderMultiSelectBar();
        app()?.render?.();
        app()?.renderInspector?.();
      };

      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    }, true);

    window.addEventListener("mouseup", (e) => {
      if (!downPos || marqueeActive) {
        downPos = null;
        return;
      }
      if (Date.now() < marqueeSuppressClickUntil) {
        downPos = null;
        return;
      }
      const dist = Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y);
      const wasBg = downOnBackground;
      const wasItem = downOnItem;
      downPos = null;
      downOnBackground = false;
      downOnItem = false;

      if (dist <= 3 && !e.shiftKey && (wasBg || wasItem) && multiSelectedIds.size > 0) {
        clearMultiSelection(true);
      }
    });
  }

  byId("btn-box-select")?.addEventListener("click", () => { if (!app()?.isReadOnly()) setBoxSelectMode(!boxSelectMode); });
  byId("multi-select-bar")?.addEventListener("click", (e) => {
    const act = e.target.closest("[data-ms-act]")?.dataset.msAct;
    if (act === "clear") clearMultiSelection();
    else if (act) alignMultiSelected(act);
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && boxSelectMode && !document.querySelector(".modal-backdrop.open, .lmui-backdrop")) setBoxSelectMode(false);
  });

  window.addEventListener("lanmap:ready", bindBoxSelectionEvents);
  window.addEventListener("lanmap:map-loaded", () => {
    const ids = new Set((app().getData()?.nodes || []).map((n) => n.id));
    for (const id of [...multiSelectedIds]) if (!ids.has(id)) multiSelectedIds.delete(id);
    renderMultiSelectBar();
  });
  window.addEventListener("lanmap:tab", (e) => {
    if (e.detail !== "map") return;
    if (app()?.getSelected?.() && multiSelectedIds.size) clearMultiSelection();
    else renderMultiSelectBar();
  });
  window.addEventListener("lanmap:langchange", renderMultiSelectBar);

  window.LanMapMultiSelect = { ids: () => multiSelectedIds, clear: clearMultiSelection, isActive: () => boxSelectMode, draw: renderMultiSelectBar };
})();
