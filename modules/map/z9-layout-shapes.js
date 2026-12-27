/* Z9 Control Center — The shapes of the automatic layout: tree, room grid, star, and rooms on the floor plan. They only set positions. */
(() => {
  "use strict";

  const ORDER = ["wan", "modem", "router", "switch", "unmanaged_switch", "poe_injector", "patch_panel", "ap", "server", "cluster", "pc", "smarthome", "google", "iot", "media", "unknown"];
  const CAT_LAYOUT_ORDER = Object.fromEntries(ORDER.map((c, i) => [c, i]));
  const app = () => window.LanMapApp;
  const snap10 = (v) => Math.round(v / 10) * 10;
  const byKind = (a, b) => (CAT_LAYOUT_ORDER[a.category] ?? 99) - (CAT_LAYOUT_ORDER[b.category] ?? 99) || String(a.label || "").localeCompare(String(b.label || ""));

  function byRoom(nodes) {
    const rooms = new Map();
    for (const n of nodes) {
      const r = String(n.room || "").trim();
      if (!rooms.has(r)) rooms.set(r, []);
      rooms.get(r).push(n);
    }
    return rooms;
  }

  function resolveCollisions(nodes) {
    const seen = new Set();
    for (const n of nodes) {
      let key = `${n.x},${n.y}`;
      while (seen.has(key)) {
        n.x += 180;
        key = `${n.x},${n.y}`;
      }
      seen.add(key);
    }
  }

  // aspect: width of the map window divided by its height.
  function layoutHierarchicalTree(nodes, links, aspect) {
    let showZbInline = false;
    try { showZbInline = localStorage.getItem("lanmap_show_zigbee_inline_v1") === "true"; } catch {}
    const hideZb = !showZbInline;
    const isZbChild = (n) => app().isZigbeeChildNode(n);
    const activeNodes = hideZb ? nodes.filter((n) => !isZbChild(n)) : nodes;
    const hiddenZbNodes = hideZb ? nodes.filter((n) => isZbChild(n)) : [];
    const layoutNodes = activeNodes.length ? activeNodes : nodes;

    const byIdMap = new Map(layoutNodes.map((n) => [n.id, n]));
    const root =
      layoutNodes.find((n) => n.id === "wan") ||
      layoutNodes.find((n) => n.category === "wan") ||
      layoutNodes.find((n) => n.id === "modem-isp") ||
      layoutNodes.find((n) => n.id === "gw-1") ||
      layoutNodes.find((n) => n.category === "router") ||
      layoutNodes[0];
    if (!root) return;

    const adj = new Map();
    for (const n of layoutNodes) adj.set(n.id, []);
    const linkScore = (l) => (l.confirmed ? 0 : 10) + (l.type === "wifi" ? 4 : l.type === "inferred" ? 8 : 0);
    const sortedLinks = [...links].sort((a, b) => linkScore(a) - linkScore(b));

    for (const l of sortedLinks) {
      if (!byIdMap.has(l.from) || !byIdMap.has(l.to) || l.from === l.to) continue;
      adj.get(l.from).push(l.to);
      adj.get(l.to).push(l.from);
    }

    for (const [id, neighbors] of adj.entries()) {
      const uniq = [...new Set(neighbors)].sort((aId, bId) => {
        const na = byIdMap.get(aId);
        const nb = byIdMap.get(bId);
        const ca = CAT_LAYOUT_ORDER[na?.category] ?? 99;
        const cb = CAT_LAYOUT_ORDER[nb?.category] ?? 99;
        if (ca !== cb) return ca - cb;
        return String(na?.label || "").localeCompare(String(nb?.label || ""));
      });
      adj.set(id, uniq);
    }

    const visited = new Set([root.id]);
    const children = new Map();
    for (const n of layoutNodes) children.set(n.id, []);
    const queue = [root.id];

    while (queue.length) {
      const cur = queue.shift();
      for (const nxt of adj.get(cur) || []) {
        if (visited.has(nxt)) continue;
        visited.add(nxt);
        children.get(cur).push(nxt);
        queue.push(nxt);
      }
    }

    const wide = aspect >= 1.95;
    const CELL_W = wide ? 190 : 172;
    const LEVEL_H = wide ? 130 : 138;
    const LEAF_ROW_H = wide ? 90 : 92;
    const LEAF_WRAP_COLS = wide ? 5 : (aspect < 1.35 ? 2 : 3);
    const stackLeavesBelow = !wide;
    const meta = new Map();

    function measure(id) {
      const chIds = children.get(id) || [];
      if (!chIds.length) {
        const info = { w: CELL_W, h: LEAF_ROW_H, branches: [], leaves: [], leafCols: 0 };
        meta.set(id, info);
        return info;
      }
      const branches = [];
      const leaves = [];
      for (const cid of chIds) {
        if ((children.get(cid) || []).length > 0) branches.push(cid);
        else leaves.push(cid);
      }

      let branchWidth = 0;
      for (const bid of branches) {
        branchWidth += measure(bid).w;
      }

      let leafCols = 0;
      let leafBlockW = 0;
      if (leaves.length) {
        leafCols = leaves.length > 4 || (branches.length > 0 && leaves.length > 2)
          ? Math.min(LEAF_WRAP_COLS, leaves.length)
          : leaves.length;
        leafBlockW = leafCols * CELL_W;
        for (const lid of leaves) {
          meta.set(lid, { w: CELL_W, h: LEAF_ROW_H, branches: [], leaves: [], leafCols: 0 });
        }
      }

      const combinedW = (stackLeavesBelow && branches.length > 0 && leaves.length > 0)
        ? Math.max(branchWidth, leafBlockW)
        : (branchWidth + leafBlockW);
      const totalW = Math.max(CELL_W, combinedW);
      const info = { w: totalW, h: LEVEL_H, branches, leaves, leafCols, branchWidth, leafBlockW };
      meta.set(id, info);
      return info;
    }

    measure(root.id);
    let maxY = 80;

    function place(id, leftX, y) {
      const node = byIdMap.get(id);
      const info = meta.get(id);
      if (!node || !info) return y;

      node.x = snap10(leftX + info.w / 2);
      node.y = snap10(y);
      if (node.y > maxY) maxY = node.y;
      let subMaxY = node.y;

      const childY = y + LEVEL_H;
      let cursorX = (stackLeavesBelow && info.branches.length && info.leaves.length)
        ? leftX + Math.max(0, (info.w - info.branchWidth) / 2)
        : leftX + Math.max(0, (info.w - (info.branchWidth + info.leafBlockW)) / 2);

      let branchMaxY = childY - LEAF_ROW_H;
      for (const bid of info.branches) {
        const bInfo = meta.get(bid);
        const bEnd = place(bid, cursorX, childY);
        if (bEnd > branchMaxY) branchMaxY = bEnd;
        if (bEnd > subMaxY) subMaxY = bEnd;
        cursorX += bInfo.w;
      }

      if (info.leaves.length) {
        const cols = Math.max(1, info.leafCols);
        const leafStartX = (stackLeavesBelow && info.branches.length)
          ? leftX + Math.max(0, (info.w - info.leafBlockW) / 2)
          : cursorX;
        const leafStartY = (stackLeavesBelow && info.branches.length)
          ? branchMaxY + LEAF_ROW_H
          : childY;
        info.leaves.forEach((lid, idx) => {
          const col = idx % cols;
          const row = Math.floor(idx / cols);
          const ln = byIdMap.get(lid);
          if (!ln) return;
          ln.x = snap10(leafStartX + col * CELL_W + CELL_W / 2);
          ln.y = snap10(leafStartY + row * LEAF_ROW_H);
          if (ln.y > maxY) maxY = ln.y;
          if (ln.y > subMaxY) subMaxY = ln.y;
        });
      }
      return subMaxY;
    }

    place(root.id, 80, 60);

    const orphans = layoutNodes.filter((n) => !visited.has(n.id));
    if (orphans.length) {
      const cols = Math.min(6, orphans.length);
      const startY = snap10(maxY + 150);
      orphans.forEach((n, idx) => {
        const col = idx % cols;
        const row = Math.floor(idx / cols);
        n.x = snap10(160 + col * CELL_W);
        n.y = snap10(startY + row * LEAF_ROW_H);
        if (n.y > maxY) maxY = n.y;
      });
    }

    resolveCollisions(layoutNodes);

    if (hiddenZbNodes.length) {
      const zbCols = 5;
      const zbStartY = snap10(maxY + 180);
      hiddenZbNodes.forEach((n, idx) => {
        const col = idx % zbCols;
        const row = Math.floor(idx / zbCols);
        n.x = snap10(820 + col * 180);
        n.y = snap10(zbStartY + row * 90);
      });
    }
  }

  function layoutRoomGrid(nodes) {
    const groups = byRoom(nodes);

    // Large rooms first, devices without a room last.
    const sortedRooms = [...groups.entries()].sort(([ra, la], [rb, lb]) =>
      (ra === "") - (rb === "") || lb.length - la.length || ra.localeCompare(rb));

    const CELL_W = 185;
    const CELL_H = 95;
    const BLOCK_GAP_X = 100;
    const BLOCK_GAP_Y = 110;
    const MAX_ROW_W = 2150;

    let cursorX = 120;
    let cursorY = 100;
    let rowMaxH = 0;

    for (const [, rNodes] of sortedRooms) {
      rNodes.sort((a, b) => {
        const ca = CAT_LAYOUT_ORDER[a.category] ?? 99;
        const cb = CAT_LAYOUT_ORDER[b.category] ?? 99;
        if (ca !== cb) return ca - cb;
        return String(a.label || "").localeCompare(String(b.label || ""));
      });

      const cols = rNodes.length <= 2 ? rNodes.length : Math.min(4, Math.ceil(Math.sqrt(rNodes.length)));
      const rows = Math.ceil(rNodes.length / Math.max(1, cols));
      const blockW = cols * CELL_W;
      const blockH = rows * CELL_H;

      if (cursorX > 120 && cursorX + blockW > MAX_ROW_W) {
        cursorX = 120;
        cursorY += rowMaxH + BLOCK_GAP_Y;
        rowMaxH = 0;
      }

      rNodes.forEach((n, idx) => {
        const col = idx % cols;
        const row = Math.floor(idx / cols);
        n.x = snap10(cursorX + col * CELL_W + CELL_W / 2);
        n.y = snap10(cursorY + row * CELL_H + CELL_H / 2);
      });

      cursorX += blockW + BLOCK_GAP_X;
      if (blockH > rowMaxH) rowMaxH = blockH;
    }

    resolveCollisions(nodes);
  }

  function layoutStarRadial(nodes, links) {
    if (!nodes.length) return;
    const adj = new Map();
    for (const n of nodes) adj.set(n.id, new Set());
    for (const l of (links || [])) {
      if (!l || !adj.has(l.from) || !adj.has(l.to)) continue;
      adj.get(l.from).add(l.to);
      adj.get(l.to).add(l.from);
    }
    const core = [...nodes].sort((a, b) => {
      const aScore = (a.category === "router" ? 1000 : (a.category === "switch" ? 400 : 0)) + (adj.get(a.id)?.size || 0);
      const bScore = (b.category === "router" ? 1000 : (b.category === "switch" ? 400 : 0)) + (adj.get(b.id)?.size || 0);
      return bScore - aScore;
    })[0];

    const depth = new Map([[core.id, 0]]);
    const queue = [core.id];
    while (queue.length) {
      const cur = queue.shift();
      const d = depth.get(cur);
      const neighbors = [...(adj.get(cur) || [])].sort((a, b) => (adj.get(b)?.size || 0) - (adj.get(a)?.size || 0));
      for (const nxt of neighbors) {
        if (!depth.has(nxt)) {
          depth.set(nxt, d + 1);
          queue.push(nxt);
        }
      }
    }
    let maxD = 0;
    for (const v of depth.values()) maxD = Math.max(maxD, v);
    const rings = new Map();
    for (const n of nodes) {
      const d = depth.has(n.id) ? depth.get(n.id) : maxD + 1;
      if (!rings.has(d)) rings.set(d, []);
      rings.get(d).push(n);
    }

    const cx = 1200;
    const cy = 900;
    const snap = (v) => Math.round(v / 10) * 10;
    let prevRadius = 0;
    for (const d of [...rings.keys()].sort((a, b) => a - b)) {
      const grp = rings.get(d);
      if (d === 0 && grp.length === 1) {
        grp[0].x = cx;
        grp[0].y = cy;
        continue;
      }
      const minStepR = prevRadius + 240;
      const circumferenceR = (grp.length * 190) / (2 * Math.PI);
      const r = Math.max(minStepR, circumferenceR);
      prevRadius = r;
      grp.forEach((n, idx) => {
        const ang = (idx / grp.length) * Math.PI * 2 - Math.PI / 2;
        n.x = snap(cx + Math.cos(ang) * r);
        n.y = snap(cy + Math.sin(ang) * r);
      });
    }
  }

  // Each room stays where its devices are now, only tidied up into a block. Blocks that overlap move apart, and the plan grows
  // when they need more space than it has. Devices without a room go below the plan.
  function layoutFloorplanRooms(nodes, plan, size) {
    const CELL_W = 172;
    const CELL_H = 74;
    const rooms = byRoom(nodes);
    const homeless = rooms.get("") || [];
    rooms.delete("");
    const mean = (list, axis) => list.reduce((sum, n) => sum + (Number(n[axis]) || 0), 0) / list.length;
    const blocks = [...rooms.values()].map((list) => {
      const cols = Math.ceil(Math.sqrt(list.length));
      return { list: list.sort(byKind), cols, w: cols * CELL_W + 40, h: Math.ceil(list.length / cols) * CELL_H + 40, x: mean(list, "x"), y: mean(list, "y") };
    });

    const old = { x: Number(plan.x) || 0, y: Number(plan.y) || 0, scale: Number(plan.scale) || 1 };
    let w = size.w * old.scale;
    let h = size.h * old.scale;
    const need = blocks.reduce((sum, b) => sum + b.w * b.h, 0) * 1.6;
    const wide = Math.max(0, ...blocks.map((b) => b.w / w), ...blocks.map((b) => b.h / h));
    const grow = Math.max(1, Math.sqrt(need / (w * h)), wide);
    const scale = Math.round(Math.min(10, old.scale * grow) * 20 + 0.499) / 20;
    w = size.w * scale;
    h = size.h * scale;

    // Rooms that lie on the plan keep their place on it. If most lie elsewhere, all are spread over the plan as they lie to each other.
    const inside = blocks.filter((b) => b.x >= old.x && b.x <= old.x + size.w * old.scale && b.y >= old.y && b.y <= old.y + size.h * old.scale);
    const from = { x: old.x, y: old.y, w: size.w * old.scale, h: size.h * old.scale };
    if (inside.length * 2 < blocks.length) {
      const xs = blocks.map((b) => b.x);
      const ys = blocks.map((b) => b.y);
      Object.assign(from, { x: Math.min(...xs), y: Math.min(...ys), w: Math.max(1, Math.max(...xs) - Math.min(...xs)), h: Math.max(1, Math.max(...ys) - Math.min(...ys)) });
    }
    const keepOn = (b) => {
      b.x = Math.max(old.x + b.w / 2, Math.min(old.x + w - b.w / 2, b.x));
      b.y = Math.max(old.y + b.h / 2, Math.min(old.y + h - b.h / 2, b.y));
    };
    for (const b of blocks) {
      b.x = old.x + ((b.x - from.x) / from.w) * w;
      b.y = old.y + ((b.y - from.y) / from.h) * h;
      keepOn(b);
    }
    for (let round = 0; round < 300; round++) {
      let moved = false;
      blocks.forEach((a, i) => blocks.slice(i + 1).forEach((b) => {
        const overX = (a.w + b.w) / 2 - Math.abs(a.x - b.x);
        const overY = (a.h + b.h) / 2 - Math.abs(a.y - b.y);
        if (overX <= 1 || overY <= 1) return;
        moved = true;
        const axis = overX < overY ? "x" : "y";
        const by = (Math.min(overX, overY) / 2 + 1) * (a[axis] <= b[axis] ? 1 : -1);
        a[axis] -= by;
        b[axis] += by;
        keepOn(a);
        keepOn(b);
      }));
      if (!moved) break;
    }

    const place = (list, cols, left, top, cellW, cellH) => list.forEach((n, i) => {
      n.x = snap10(left + (i % cols) * cellW + cellW / 2);
      n.y = snap10(top + Math.floor(i / cols) * cellH + cellH / 2);
    });
    for (const b of blocks) place(b.list, b.cols, b.x - b.w / 2 + 20, b.y - b.h / 2 + 20, CELL_W, CELL_H);
    if (homeless.length) place(homeless.sort(byKind), Math.min(6, homeless.length), old.x, old.y + h + 60, 185, 90);
    Object.assign(plan, { scale, x: old.x, y: old.y, visible: true });
    resolveCollisions(nodes);
  }

  window.LanMapLayoutShapes = { tree: layoutHierarchicalTree, roomGrid: layoutRoomGrid, star: layoutStarRadial, floorplanRooms: layoutFloorplanRooms };
})();
