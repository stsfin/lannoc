/* Z9 Control Center — The small map in the corner: the whole network, and the part of it the window shows. */
(() => {
  "use strict";

  const { SPEED_COLORS, nodeOnline } = window.Z9Look;
  const MINIMAP_KEY = "z9_viz_minimap_v1";
  const MINIMAP_W = 210;
  const MINIMAP_H = 140;
  const MINIMAP_PAD = 8;
  const byId = (id) => document.getElementById(id);
  const app = () => window.Z9App;
  const getFocusSets = (data) => window.Z9PathFocus?.sets?.(data) || null;
  let shown = true;
  try { shown = localStorage.getItem(MINIMAP_KEY) !== "false"; } catch (_) { /* no storage */ }
  let minimapTransform = null; // { scale, offsetX, offsetY }

  function updateMinimapViewportRect() {
    const vp = document.querySelector(".minimap-vp");
    if (!vp || !minimapTransform) return;
    const { width, height } = app().getCanvasWrap().getBoundingClientRect();
    const view = app().getView();
    const { scale, offsetX, offsetY } = minimapTransform;
    const k = scale / view.scale;
    const set = (name, v) => vp.setAttribute(name, v.toFixed(1));
    set("x", offsetX - view.x * k);
    set("y", offsetY - view.y * k);
    set("width", Math.max(8, width * k));
    set("height", Math.max(6, height * k));
  }

  function renderMinimap() {
    window.Z9WifiCoverage?.draw?.();
    window.Z9WallboardMode?.summary?.();
    const mmBox = document.getElementById("minimap-box");
    const mmSvg = document.getElementById("minimap-svg");
    if (mmBox) mmBox.classList.toggle("hidden", !shown);
    if (!shown || !mmSvg || !app()) return;

    const data = app().getData?.();
    const allNodes = data?.nodes || [];
    const links = data?.links || [];
    let showZbInline = false;
    try { showZbInline = localStorage.getItem("z9_show_zigbee_inline_v1") === "true"; } catch {}
    const protocolSubMap = app().getProtocolSubMap?.() || null;
    const isZbChild = (n) => app().isZigbeeChildNode(n);
    const nodes = allNodes.filter(n => {
      if (protocolSubMap) {
        const kind = app().getNodeProtocolKind(n);
        return kind === protocolSubMap || n.category === "smarthome" || n.category === "router";
      }
      if (!showZbInline && isZbChild(n)) return false;
      return true;
    });
    if (!nodes.length) {
      mmSvg.innerHTML = "";
      minimapTransform = null;
      return;
    }

    mmSvg.setAttribute("viewBox", `0 0 ${MINIMAP_W} ${MINIMAP_H}`);

    const { w: cardW, h: cardH } = app().getCardSize();
    const minX = Math.min(...nodes.map(n => n.x - cardW / 2)) - 60;
    const maxX = Math.max(...nodes.map(n => n.x + cardW / 2)) + 60;
    const minY = Math.min(...nodes.map(n => n.y - cardH / 2)) - 60;
    const maxY = Math.max(...nodes.map(n => n.y + cardH / 2)) + 60;
    const worldW = Math.max(200, maxX - minX);
    const worldH = Math.max(150, maxY - minY);

    const mmScale = Math.min(
      (MINIMAP_W - MINIMAP_PAD * 2) / worldW,
      (MINIMAP_H - MINIMAP_PAD * 2) / worldH
    );
    const offsetX = (MINIMAP_W - worldW * mmScale) / 2 - minX * mmScale;
    const offsetY = (MINIMAP_H - worldH * mmScale) / 2 - minY * mmScale;

    minimapTransform = { scale: mmScale, offsetX, offsetY };

    const nodeById = new Map(nodes.map(n => [n.id, n]));
    const focusSets = getFocusSets(data);
    const sel = app().getSelected?.();

    const px = (x) => (x * mmScale + offsetX).toFixed(1), py = (y) => (y * mmScale + offsetY).toFixed(1);
    const linkParts = [];
    for (const l of links) {
      const a = nodeById.get(l.from);
      const b = nodeById.get(l.to);
      if (!a || !b) continue;
      const inFocus = focusSets?.linkIds.has(l.id);
      const stroke = inFocus ? "#38bdf8" : (SPEED_COLORS[l.type] || "#64748b");
      const op = focusSets ? (inFocus ? "0.95" : "0.14") : "0.48";
      linkParts.push(
        `<line x1="${px(a.x)}" y1="${py(a.y)}" x2="${px(b.x)}" y2="${py(b.y)}" stroke="${stroke}" stroke-opacity="${op}" stroke-width="${inFocus ? 1.5 : 1}" />`
      );
    }

    const nw = Math.max(4, cardW * mmScale);
    const nh = Math.max(2.5, cardH * mmScale);
    const nodeParts = [];
    for (const n of nodes) {
      const isSel = sel?.kind === "node" && sel.id === n.id;
      const inFocus = focusSets ? focusSets.nodeIds.has(n.id) : true;
      const fill = isSel
        ? "#ffffff"
        : nodeOnline(n) === false
          ? "#ef4444"
          : focusSets?.nodeIds.has(n.id)
            ? "#38bdf8"
            : "#94a3b8";
      const op = focusSets && !inFocus ? "0.22" : "0.92";
      nodeParts.push(
        `<rect x="${px(n.x - cardW / 2)}" y="${py(n.y - cardH / 2)}" width="${nw.toFixed(1)}" height="${nh.toFixed(1)}" rx="1.2" fill="${fill}" fill-opacity="${op}" />`
      );
    }

    mmSvg.innerHTML = `${linkParts.join("")}${nodeParts.join("")}<rect class="minimap-vp"></rect>`;
    updateMinimapViewportRect();
  }

  function bindMinimapInteraction() {
    const mmBox = document.getElementById("minimap-box");
    const mmSvg = document.getElementById("minimap-svg");
    if (!mmSvg) return;

    mmBox.addEventListener("mousedown", (e) => e.stopPropagation());
    mmBox.addEventListener("wheel", (e) => e.stopPropagation(), { passive: true });

    let grab = { x: 0, y: 0 };

    function clientToWorld(clientX, clientY) {
      const rect = mmSvg.getBoundingClientRect();
      const mx = ((clientX - rect.left) / Math.max(1, rect.width)) * MINIMAP_W;
      const my = ((clientY - rect.top) / Math.max(1, rect.height)) * MINIMAP_H;
      return {
        wx: (mx - minimapTransform.offsetX) / minimapTransform.scale,
        wy: (my - minimapTransform.offsetY) / minimapTransform.scale
      };
    }

    const panMainToWorldCenter = (x, y) => { window.Z9Jump.centerOn(x, y); updateMinimapViewportRect(); };

    mmSvg.style.touchAction = "none";
    mmSvg.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || !minimapTransform || !app()) return;
      e.preventDefault();
      e.stopPropagation();
      const { wx, wy } = clientToWorld(e.clientX, e.clientY);
      const rect = app().getCanvasWrap().getBoundingClientRect();
      const view = app().getView();
      grab = { x: 0, y: 0 };
      // Inside the frame it is dragged from where it was taken, elsewhere the map jumps there first.
      if (e.target.classList?.contains("minimap-vp")) grab = { x: wx - (rect.width / 2 - view.x) / view.scale, y: wy - (rect.height / 2 - view.y) / view.scale };
      else panMainToWorldCenter(wx, wy);
      const onMove = (ev) => {
        if (!minimapTransform) return;
        const pos = clientToWorld(ev.clientX, ev.clientY);
        panMainToWorldCenter(pos.wx - grab.x, pos.wy - grab.y);
      };
      const until = new AbortController(), { signal } = until;
      window.addEventListener("pointermove", onMove, { signal });
      for (const end of ["pointerup", "pointercancel"]) window.addEventListener(end, () => until.abort(), { signal });
    });
  }

  const btn = byId("btn-minimap");
  btn?.classList.toggle("active", shown);
  btn?.addEventListener("click", () => {
    shown = !shown;
    try { localStorage.setItem(MINIMAP_KEY, String(shown)); } catch (_) { /* no storage: it lasts until the page is closed */ }
    btn.classList.toggle("active", shown);
    renderMinimap();
  });
  bindMinimapInteraction();

  // The frame follows the map when it is moved or zoomed.
  const follow = () => requestAnimationFrame(updateMinimapViewportRect);
  const wrap = byId("canvas-wrap");
  wrap?.addEventListener("wheel", follow, { passive: true });
  window.addEventListener("mousemove", () => { if (wrap?.classList.contains("panning")) updateMinimapViewportRect(); });
  window.addEventListener("resize", follow);
  for (const id of ["btn-zin", "btn-zout", "btn-fit"]) byId(id)?.addEventListener("click", follow);

  window.Z9Minimap = { draw: renderMinimap };
})();
