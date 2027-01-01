/* Z9 Control Center — The strap label of 3D Tags: a flat flag with two slots and a ribbed strap, which goes around the cable and
 * through both slots. Printed flat in one piece. All lengths are millimetres. */
(() => {
  "use strict";

  const THIN = 0.8, FLAG = 1.2;       // heights: the strap has to bend, its ribs are as high as the flag
  const SLOT = 1.8, PLAY = 0.5;       // how wide a slot is, and how much longer than the strap at each end
  const APART = 3.5, RIM = 3;         // between the slots, and beside them
  const RIB = 1.2, PITCH = 2.4;
  const ROUND = 2.5;                  // corners of the flag
  const leastFor = (wide) => wide + 7; // the lowest flag that has room for the slots

  // For a flag with this much room for text, and a cable of this diameter, with a strap this wide: { flag, total, h, wide, slots: where they begin }.
  function sizeOf(room, h, cable, wide) {
    const slots = [room + RIM, room + RIM + SLOT + APART], flag = slots[1] + SLOT + RIM;
    return { flag, slots, h, wide, total: flag + Math.ceil(Math.PI * (cable + THIN)) + RIM + 2 * SLOT + APART + 6 + wide }; // the last ones to hold and pull it
  }

  // The label as columns from left to right. Six lines go through all of them, so that neighbours always share their corners:
  // edge of the flag, slot, strap, strap, slot, edge. levels: between the lines, up to the next column: 0 nothing, 1 strap, 2 flag.
  function columnsOf({ flag, total, h, wide, slots }) {
    const tip = wide, low = (h - wide) / 2, fillet = Math.min(2, (low - ROUND) * 0.8), out = [];
    const add = (x, edge, side, strap, levels) => out.push({ x, y: [edge, side, strap, h - strap, h - side, h - edge], levels });
    const inset = (x) => ROUND - Math.sqrt(Math.max(0, ROUND ** 2 - (ROUND - x) ** 2));
    const steps = Array.from({ length: 7 }, (_, i) => ROUND * (1 - Math.cos((i * Math.PI) / 12))), solid = [2, 2, 2, 2, 2], open = [2, 0, 0, 0, 2];
    for (const x of steps) add(x, inset(x), low - PLAY, low, solid);
    for (const x of slots) { add(x, 0, low - PLAY, low, open); add(x + SLOT, 0, low - PLAY, low, solid); }
    for (const x of [...steps].reverse().slice(0, -1)) add(flag - x, inset(x), low - PLAY, low, solid);
    for (let i = 0; i <= 5; i++) { // from the flag into the strap without a sharp corner, where it would tear
      const a = (i * Math.PI) / 10;
      add(flag + fillet * (1 - Math.cos(a)), ROUND, low - 0.1 - fillet * (1 - Math.sin(a)), low, i < 5 ? [0, 1, 1, 1, 0] : [0, 0, 1, 0, 0]);
    }
    for (let x = flag + 4; x + RIB < total - tip; x += PITCH) { add(x, 0, 0, low, [0, 0, 2, 0, 0]); add(x + RIB, 0, 0, low, [0, 0, 1, 0, 0]); }
    for (let i = 0; i <= 9; i++) {
      const a = (i * Math.PI) / 20;
      add(total - tip + tip * Math.sin(a), 0, 0, h / 2 - (wide / 2) * Math.cos(a), i < 9 ? [0, 0, 1, 0, 0] : [0, 0, 0, 0, 0]);
    }
    return out;
  }

  // Adds the label to a body { points, faces }.
  function addTo(m, size, x0, y0) {
    const columns = columnsOf(size), heights = [0, THIN, FLAG], known = new Map();
    const level = (i, j) => columns[i]?.levels[j] || 0;
    const p = (i, j, k) => {
      const key = `${i},${j},${k}`;
      if (!known.has(key)) {
        known.set(key, m.points.length);
        m.points.push([x0 + columns[i].x, y0 + columns[i].y[j], heights[k]]);
      }
      return known.get(key);
    };
    const quad = (a, b, c, d) => m.faces.push([a, b, c], [a, c, d]);
    columns.forEach((_, i) => {
      for (let j = 0; j < 5; j++) {
        const top = level(i, j);
        if (!top) continue;
        quad(p(i, j, top), p(i + 1, j, top), p(i + 1, j + 1, top), p(i, j + 1, top));
        quad(p(i, j, 0), p(i, j + 1, 0), p(i + 1, j + 1, 0), p(i + 1, j, 0));
        const wall = (beside, a, b) => { for (let k = beside; k < top; k++) quad(p(...a, k), p(...b, k), p(...b, k + 1), p(...a, k + 1)); };
        wall(level(i, j - 1), [i, j], [i + 1, j]);
        wall(level(i + 1, j), [i + 1, j], [i + 1, j + 1]);
        wall(level(i, j + 1), [i + 1, j + 1], [i, j + 1]);
        wall(level(i - 1, j), [i, j + 1], [i, j]);
      }
    });
  }

  // For the picture of the print bed: outlines as lists of points, first the label and then its slots.
  function outlinesOf(size) {
    const columns = columnsOf(size), { h, wide, slots } = size, low = (h - wide) / 2 - PLAY;
    const lower = columns.map((c, i) => [c.x, c.y[Math.max(0, (c.levels.some(Boolean) ? c : columns[i - 1]).levels.findIndex(Boolean))]]);
    return [[...lower, ...lower.map(([x, y]) => [x, h - y]).reverse()], ...slots.map((x) => [[x, low], [x + SLOT, low], [x + SLOT, h - low], [x, h - low]])];
  }

  window.Z9TagStrap = { sizeOf, addTo, outlinesOf, FLAG, leastFor };
})();
