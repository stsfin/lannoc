/* Z9 Control Center — A tag or sleeve of 3D Tags as it will be printed, to turn with the mouse, a finger or the arrow keys. */
(() => {
  "use strict";

  const { bodiesOf } = window.Z9TagModel;
  const WIDE = 1000, HIGH = 460, LARGEST = 28; // pixels; the last one for a millimetre
  const LIGHT = [0.1, 0.5, 0.86];
  const turned = { yaw: 0.4, pitch: 0.3 }; // stays when the text changes

  // The corners of all triangles with the text towards you: [to the right, up, towards you], from the middle of the body.
  function trianglesOf(tag, colours) {
    const { plate, raised } = bodiesOf([{ tag, x: 0, y: 0 }], colours), long = tag.sleeve?.length;
    const place = long ? ([x, y, z]) => [z - long / 2, y - tag.h / 2, tag.w / 2 - x] : ([x, y, z]) => [x - tag.w / 2, y - tag.h / 2, z];
    const dark = colours || !long;
    return [[plate, [241, 245, 249]], [raised, dark ? [38, 50, 71] : [178, 190, 206]]].flatMap(([m, colour]) => {
      const points = m.points.map(place);
      return m.faces.map((f) => ({ corners: f.map((i) => points[i]), colour }));
    });
  }

  function paint(canvas, triangles) {
    const { yaw, pitch } = turned, [cy, sy, cp, sp] = [Math.cos(yaw), Math.sin(yaw), Math.cos(pitch), Math.sin(pitch)];
    const turn = ([x, y, z]) => { const w = z * cy - x * sy; return [x * cy + z * sy, y * cp - w * sp, y * sp + w * cp]; };
    let right = 0, up = 0;
    const seen = triangles.map(({ corners, colour }) => {
      const p = corners.map(turn);
      for (const [x, y] of p) { right = Math.max(right, Math.abs(x)); up = Math.max(up, Math.abs(y)); }
      return { p, colour };
    });
    const scale = Math.min(LARGEST, (WIDE * 0.46) / right, (HIGH * 0.46) / up);
    const g = canvas.getContext("2d"), image = g.createImageData(WIDE, HIGH), near = new Float32Array(WIDE * HIGH).fill(-1e9);
    for (const { p: [a, b, c], colour } of seen) {
      const [ux, uy, uz, vx, vy, vz] = [b[0] - a[0], b[1] - a[1], b[2] - a[2], c[0] - a[0], c[1] - a[1], c[2] - a[2]];
      const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
      if (nz <= 1e-9) continue; // seen from behind
      const bright = 0.5 + 0.6 * Math.max(0, (nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2]) / Math.hypot(nx, ny, nz));
      const flat = (q) => [WIDE / 2 + q[0] * scale, HIGH / 2 - q[1] * scale];
      const [A, B, C] = [flat(a), flat(b), flat(c)], area = (B[0] - A[0]) * (C[1] - A[1]) - (B[1] - A[1]) * (C[0] - A[0]);
      const span = (k, most) => [Math.max(0, Math.ceil(Math.min(A[k], B[k], C[k]) - 0.5)), Math.min(most - 1, Math.floor(Math.max(A[k], B[k], C[k]) - 0.5))];
      const [x0, x1] = span(0, WIDE), [y0, y1] = span(1, HIGH);
      for (let y = y0; y <= y1; y++) {
        for (let x = x0; x <= x1; x++) {
          const px = x + 0.5, py = y + 0.5;
          const inB = ((px - A[0]) * (C[1] - A[1]) - (py - A[1]) * (C[0] - A[0])) / area, inC = ((B[0] - A[0]) * (py - A[1]) - (B[1] - A[1]) * (px - A[0])) / area;
          if (inB < -1e-6 || inC < -1e-6 || inB + inC > 1 + 1e-6) continue;
          const z = a[2] + inB * uz + inC * vz, at = y * WIDE + x;
          if (z <= near[at]) continue;
          near[at] = z;
          for (let k = 0; k < 3; k++) image.data[at * 4 + k] = colour[k] * bright;
          image.data[at * 4 + 3] = 255;
        }
      }
    }
    g.putImageData(image, 0, 0);
  }

  // A picture of this tag. label: what a screen reader says.
  function viewOf(tag, colours, label) {
    const c = document.createElement("canvas"), triangles = trianglesOf(tag, colours);
    c.width = WIDE;
    c.height = HIGH;
    c.tabIndex = 0;
    c.setAttribute("role", "img");
    c.setAttribute("aria-label", label);
    c.style.cssText = "display:block;width:100%;background:#64748b;border:1px solid var(--border);border-radius:6px;cursor:grab;touch-action:pan-y";
    let waiting = false;
    const turnBy = (x, y) => {
      turned.yaw += x;
      turned.pitch = Math.max(-1.5, Math.min(1.5, turned.pitch + y));
      if (waiting) return;
      waiting = true;
      requestAnimationFrame(() => { waiting = false; paint(c, triangles); });
    };
    c.addEventListener("pointerdown", (e) => c.setPointerCapture(e.pointerId));
    c.addEventListener("pointermove", (e) => { if (e.buttons) turnBy(e.movementX * 0.01, e.movementY * 0.01); });
    c.addEventListener("keydown", (e) => {
      const step = { ArrowLeft: [-0.15, 0], ArrowRight: [0.15, 0], ArrowUp: [0, -0.15], ArrowDown: [0, 0.15] }[e.key];
      if (step) { e.preventDefault(); turnBy(...step); }
    });
    paint(c, triangles);
    return c;
  }

  window.Z9TagView = { viewOf };
})();
