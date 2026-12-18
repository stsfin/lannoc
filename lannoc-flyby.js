/* LAN Map — SGI IRIX fsn-style WebGL 3D Flyby Mode ("It's a LAN system! I know this!")
 * Zero-dependency WebGL renderer + 2D HUD label projection overlay.
 * Exposes window.LanMapFlyby and integrates with window.LanMapApp.
 */
(() => {
  "use strict";

  const CAT_RGB = {
    wan:              [0.22, 0.74, 0.97],
    modem:            [0.06, 0.65, 0.91],
    router:           [0.22, 0.74, 0.97],
    ap:               [0.18, 0.83, 0.75],
    switch:           [0.98, 0.75, 0.14],
    unmanaged_switch: [0.96, 0.62, 0.04],
    poe_injector:     [0.98, 0.45, 0.09],
    patch_panel:      [0.92, 0.70, 0.03],
    server:           [0.65, 0.55, 0.98],
    cluster:          [0.51, 0.55, 0.97],
    pc:               [0.38, 0.65, 0.98],
    smarthome:        [0.20, 0.83, 0.60],
    google:           [0.20, 0.83, 0.60],
    iot:              [0.18, 0.83, 0.75],
    media:            [0.96, 0.45, 0.71],
    unknown:          [0.39, 0.45, 0.55]
  };

  const LINK_RGB = {
    "10gbe":   [0.98, 0.75, 0.14],
    optical:   [0.98, 0.80, 0.08],
    "2.5gbe":  [0.22, 0.74, 0.97],
    ethernet:  [0.22, 0.74, 0.97],
    poe:       [0.98, 0.57, 0.24],
    backhaul:  [0.18, 0.83, 0.75],
    wifi:      [0.20, 0.83, 0.60],
    zigbee:    [0.75, 0.52, 0.99],
    wan:       [0.98, 0.45, 0.09],
    virtual:   [0.51, 0.55, 0.97],
    inferred:  [0.45, 0.52, 0.62]
  };

  let app = null;
  let initialized = false;
  let active = false;
  let autopilot = true;
  let rafId = 0;
  let lastTs = 0;

  let overlayEl = null;
  let glCanvas = null;
  let hudCanvas = null;
  let hudCtx = null;
  let gl = null;
  let prog = null;
  let unif = {};
  let cubeGeo = null;
  let gridGeo = null;

  // Scene layout in 3D world units
  let sceneNodes = [];
  let sceneRooms = [];
  let sceneLinks = [];
  let selectedIdx = -1;
  let hoveredIdx = -1;

  // Camera state
  const cam = {
    x: 0,
    y: 54,
    z: 145,
    yaw: 0,
    pitch: -0.34,
    flyPhase: 0,
    targetX: 0,
    targetY: 8,
    targetZ: 0,
    focusUntil: 0
  };
  const keys = new Set();
  let dragging = false;
  let dragMoved = false;
  let lastMouseX = 0;
  let lastMouseY = 0;

  const byId = (id) => document.getElementById(id);

  // ==================== Minimal Mat4 Helpers ====================

  function mat4Perspective(fovRad, aspect, near, far) {
    const f = 1.0 / Math.tan(fovRad / 2);
    const nf = 1 / (near - far);
    return new Float32Array([
      f / aspect, 0, 0, 0,
      0, f, 0, 0,
      0, 0, (far + near) * nf, -1,
      0, 0, (2 * far * near) * nf, 0
    ]);
  }

  function mat4Multiply(a, b) {
    const out = new Float32Array(16);
    for (let c = 0; c < 4; c++) {
      for (let r = 0; r < 4; r++) {
        out[c * 4 + r] =
          a[0 * 4 + r] * b[c * 4 + 0] +
          a[1 * 4 + r] * b[c * 4 + 1] +
          a[2 * 4 + r] * b[c * 4 + 2] +
          a[3 * 4 + r] * b[c * 4 + 3];
      }
    }
    return out;
  }

  function mat4LookAt(eye, target, up) {
    let zx = eye[0] - target[0], zy = eye[1] - target[1], zz = eye[2] - target[2];
    let len = Math.hypot(zx, zy, zz) || 1;
    zx /= len; zy /= len; zz /= len;

    let xx = up[1] * zz - up[2] * zy;
    let xy = up[2] * zx - up[0] * zz;
    let xz = up[0] * zy - up[1] * zx;
    len = Math.hypot(xx, xy, xz) || 1;
    xx /= len; xy /= len; xz /= len;

    const yx = zy * xz - zz * xy;
    const yy = zz * xx - zx * xz;
    const yz = zx * xy - zy * xx;

    return new Float32Array([
      xx, yx, zx, 0,
      xy, yy, zy, 0,
      xz, yz, zz, 0,
      -(xx * eye[0] + xy * eye[1] + xz * eye[2]),
      -(yx * eye[0] + yy * eye[1] + yz * eye[2]),
      -(zx * eye[0] + zy * eye[1] + zz * eye[2]),
      1
    ]);
  }

  function mat4Model(tx, ty, tz, sx, sy, sz) {
    return new Float32Array([
      sx, 0, 0, 0,
      0, sy, 0, 0,
      0, 0, sz, 0,
      tx, ty, tz, 1
    ]);
  }

  function projectPoint(vp, wx, wy, wz, width, height) {
    const x = vp[0] * wx + vp[4] * wy + vp[8] * wz + vp[12];
    const y = vp[1] * wx + vp[5] * wy + vp[9] * wz + vp[13];
    const z = vp[2] * wx + vp[6] * wy + vp[10] * wz + vp[14];
    const w = vp[3] * wx + vp[7] * wy + vp[11] * wz + vp[15];
    if (w <= 0.1) return null;
    const ndcX = x / w;
    const ndcY = y / w;
    const ndcZ = z / w;
    if (ndcZ < -1 || ndcZ > 1) return null;
    return {
      sx: (ndcX * 0.5 + 0.5) * width,
      sy: (-ndcY * 0.5 + 0.5) * height,
      depth: w
    };
  }

  // ==================== WebGL Shader & Geometry ====================

  function createShader(type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      const msg = gl.getShaderInfoLog(sh);
      gl.deleteShader(sh);
      throw new Error(msg || (window.LanMapI18n?.t?.("ui.flybyShaderFail", "Shader compile failed") || "Shader compile failed"));
    }
    return sh;
  }

  function initGl() {
    gl = glCanvas.getContext("webgl", { antialias: true, alpha: false });
    if (!gl) throw new Error(window.LanMapI18n?.t?.("ui.flybyWebglMissing", "WebGL is not available in this browser") || "WebGL is not available in this browser");

    const vsSrc = `
      attribute vec3 aPos;
      attribute vec3 aNorm;
      uniform mat4 uVP;
      uniform mat4 uModel;
      varying vec3 vNorm;
      varying vec3 vWorldPos;
      void main() {
        vec4 wp = uModel * vec4(aPos, 1.0);
        vWorldPos = wp.xyz;
        vNorm = aNorm;
        gl_Position = uVP * wp;
      }
    `;
    const fsSrc = `
      precision mediump float;
      uniform vec3 uColor;
      uniform float uAlpha;
      uniform float uUnlit;
      uniform vec3 uFogColor;
      varying vec3 vNorm;
      varying vec3 vWorldPos;
      void main() {
        vec3 base = uColor;
        if (uUnlit < 0.5) {
          vec3 lightDir = normalize(vec3(0.45, 0.85, 0.35));
          float diff = max(dot(normalize(vNorm), lightDir), 0.0);
          float rim = 0.25 + 0.75 * diff;
          base = uColor * rim + vec3(0.06, 0.10, 0.14);
        }
        float dist = length(vWorldPos.xz);
        float fog = clamp((dist - 140.0) / 260.0, 0.0, 0.88);
        vec3 col = mix(base, uFogColor, fog);
        gl_FragColor = vec4(col, uAlpha);
      }
    `;

    const vs = createShader(gl.VERTEX_SHADER, vsSrc);
    const fs = createShader(gl.FRAGMENT_SHADER, fsSrc);
    prog = gl.createProgram();
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    gl.useProgram(prog);

    unif = {
      aPos: gl.getAttribLocation(prog, "aPos"),
      aNorm: gl.getAttribLocation(prog, "aNorm"),
      uVP: gl.getUniformLocation(prog, "uVP"),
      uModel: gl.getUniformLocation(prog, "uModel"),
      uColor: gl.getUniformLocation(prog, "uColor"),
      uAlpha: gl.getUniformLocation(prog, "uAlpha"),
      uUnlit: gl.getUniformLocation(prog, "uUnlit"),
      uFogColor: gl.getUniformLocation(prog, "uFogColor")
    };

    // Unit cube [-0.5 .. 0.5] with normals (36 vertices)
    const p = [
      // +Z
      -0.5,-0.5, 0.5,  0.5,-0.5, 0.5,  0.5, 0.5, 0.5,  -0.5,-0.5, 0.5,  0.5, 0.5, 0.5, -0.5, 0.5, 0.5,
      // -Z
       0.5,-0.5,-0.5, -0.5,-0.5,-0.5, -0.5, 0.5,-0.5,   0.5,-0.5,-0.5, -0.5, 0.5,-0.5,  0.5, 0.5,-0.5,
      // +X
       0.5,-0.5, 0.5,  0.5,-0.5,-0.5,  0.5, 0.5,-0.5,   0.5,-0.5, 0.5,  0.5, 0.5,-0.5,  0.5, 0.5, 0.5,
      // -X
      -0.5,-0.5,-0.5, -0.5,-0.5, 0.5, -0.5, 0.5, 0.5,  -0.5,-0.5,-0.5, -0.5, 0.5, 0.5, -0.5, 0.5,-0.5,
      // +Y
      -0.5, 0.5, 0.5,  0.5, 0.5, 0.5,  0.5, 0.5,-0.5,  -0.5, 0.5, 0.5,  0.5, 0.5,-0.5, -0.5, 0.5,-0.5,
      // -Y
      -0.5,-0.5,-0.5,  0.5,-0.5,-0.5,  0.5,-0.5, 0.5,  -0.5,-0.5,-0.5,  0.5,-0.5, 0.5, -0.5,-0.5, 0.5
    ];
    const n = [
      0,0,1, 0,0,1, 0,0,1, 0,0,1, 0,0,1, 0,0,1,
      0,0,-1, 0,0,-1, 0,0,-1, 0,0,-1, 0,0,-1, 0,0,-1,
      1,0,0, 1,0,0, 1,0,0, 1,0,0, 1,0,0, 1,0,0,
      -1,0,0, -1,0,0, -1,0,0, -1,0,0, -1,0,0, -1,0,0,
      0,1,0, 0,1,0, 0,1,0, 0,1,0, 0,1,0, 0,1,0,
      0,-1,0, 0,-1,0, 0,-1,0, 0,-1,0, 0,-1,0, 0,-1,0
    ];

    const posBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, posBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(p), gl.STATIC_DRAW);

    const normBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, normBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(n), gl.STATIC_DRAW);

    cubeGeo = { posBuf, normBuf, count: 36 };

    // Ground horizon grid lines
    const gridVerts = [];
    const extent = 260;
    const step = 12;
    for (let v = -extent; v <= extent; v += step) {
      gridVerts.push(v, 0, -extent, v, 0, extent);
      gridVerts.push(-extent, 0, v, extent, 0, v);
    }
    const gridPosBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, gridPosBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(gridVerts), gl.STATIC_DRAW);
    const gridNormBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, gridNormBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(gridVerts.length).fill(1), gl.STATIC_DRAW);
    gridGeo = { posBuf: gridPosBuf, normBuf: gridNormBuf, count: gridVerts.length / 3 };

    gl.enable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
  }

  function bindGeo(geo) {
    gl.bindBuffer(gl.ARRAY_BUFFER, geo.posBuf);
    gl.enableVertexAttribArray(unif.aPos);
    gl.vertexAttribPointer(unif.aPos, 3, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ARRAY_BUFFER, geo.normBuf);
    gl.enableVertexAttribArray(unif.aNorm);
    gl.vertexAttribPointer(unif.aNorm, 3, gl.FLOAT, false, 0, 0);
  }

  function drawBox(vp, tx, ty, tz, sx, sy, sz, color, alpha = 1.0, unlit = 0.0) {
    gl.uniformMatrix4fv(unif.uVP, false, vp);
    gl.uniformMatrix4fv(unif.uModel, false, mat4Model(tx, ty, tz, sx, sy, sz));
    gl.uniform3fv(unif.uColor, color);
    gl.uniform1f(unif.uAlpha, alpha);
    gl.uniform1f(unif.uUnlit, unlit);
    gl.drawArrays(gl.TRIANGLES, 0, cubeGeo.count);
  }

  // ==================== Scene Builder ====================

  function buildScene() {
    const d = app?.getData?.() || { nodes: [], links: [] };
    const nodes = d.nodes || [];
    const links = d.links || [];
    if (!nodes.length) {
      sceneNodes = [];
      sceneRooms = [];
      sceneLinks = [];
      return;
    }

    const nodeMap = new Map();
    sceneNodes = nodes.map((n, idx) => {
      const cat = n.category || "unknown";
      const isCore = cat === "wan" || cat === "router" || cat === "modem";
      const isSwitch = cat === "switch" || cat === "unmanaged_switch" || cat === "ap";
      const isServer = cat === "server" || cat === "cluster";
      const h = isCore ? 14 : (isSwitch ? 10 : (isServer ? 8.5 : 5.2));
      const w = isCore ? 5.6 : (isSwitch ? 4.8 : (isServer ? 4.4 : 3.4));
      const online = app?.getNodeOnlineState?.(n);
      const baseRgb = CAT_RGB[cat] || CAT_RGB.unknown;
      const item = {
        idx,
        node: n,
        wx: 0,
        wz: 0,
        w,
        h,
        online,
        rgb: online === false ? [0.94, 0.27, 0.27] : baseRgb,
        screen: null
      };
      nodeMap.set(n.id, item);
      return item;
    });

    // Group into distinct, well-separated 3D Room Islands
    const ROOM_ORDER = [
      "Living Room", "Office", "Pi Cluster", "Master Bedroom",
      "Kids Room", "Kitchen", "Living Room (Desk)", "Balcony",
      "Hallway", "Front Yard", "Outdoor", "Mobile", "Other"
    ];
    const getFloorY = (fl) => {
      const s = String(fl || "").trim().toLowerCase();
      if (!s) return 0;
      if (s.includes("base") || s === "b" || s === "b1" || s === "0f") return -14;
      const m = s.match(/(\d+)/);
      if (m) {
        const n = parseInt(m[1], 10);
        if (n >= 2) return (n - 1) * 18;
      }
      return 0;
    };

    const byRoom = new Map();
    for (const sn of sceneNodes) {
      const rBase = String(sn.node.room || "").trim() || "Other";
      const bldg = String(sn.node.building || "").trim();
      const fl = String(sn.node.floor || "").trim();
      const rKey = [bldg, fl, rBase].filter(Boolean).join(" · ");
      sn.baseY = getFloorY(fl);
      if (!byRoom.has(rKey)) byRoom.set(rKey, { room: rKey, baseY: sn.baseY, nodes: [] });
      byRoom.get(rKey).nodes.push(sn);
    }

    const sortedRooms = [...byRoom.entries()].sort(([, ga], [, gb]) => {
      const ia = ROOM_ORDER.findIndex(x => ga.room.endsWith(x));
      const ib = ROOM_ORDER.findIndex(x => gb.room.endsWith(x));
      if (ia >= 0 && ib >= 0) return ia - ib;
      if (ia >= 0) return -1;
      if (ib >= 0) return 1;
      return gb.nodes.length - ga.nodes.length;
    });

    const CELL = 9.5;
    const PAD = 6.5;
    const GAP_X = 28;
    const GAP_Z = 28;
    const MAX_ROW_W = 210;

    let curX = 0;
    let curZ = 0;
    let rowMaxD = 0;
    const placedIslands = [];

    for (const [room, grp] of sortedRooms) {
      const rNodes = grp.nodes;
      rNodes.sort((a, b) => b.h - a.h || String(a.node.label || "").localeCompare(String(b.node.label || "")));
      const cols = rNodes.length <= 2 ? rNodes.length : Math.min(4, Math.ceil(Math.sqrt(rNodes.length)));
      const rows = Math.ceil(rNodes.length / Math.max(1, cols));
      const iw = Math.max(14, cols * CELL + PAD * 2);
      const id = Math.max(14, rows * CELL + PAD * 2);

      if (curX > 0 && curX + iw > MAX_ROW_W) {
        curX = 0;
        curZ += rowMaxD + GAP_Z;
        rowMaxD = 0;
      }

      placedIslands.push({ room, baseY: grp.baseY, rNodes, cols, rows, left: curX, top: curZ, w: iw, d: id });
      curX += iw + GAP_X;
      if (id > rowMaxD) rowMaxD = id;
    }

    // Center all islands around (0, 0)
    const totalMinX = 0;
    const totalMaxX = Math.max(...placedIslands.map((p) => p.left + p.w));
    const totalMinZ = 0;
    const totalMaxZ = Math.max(...placedIslands.map((p) => p.top + p.d));
    const offX = (totalMinX + totalMaxX) / 2;
    const offZ = (totalMinZ + totalMaxZ) / 2;

    sceneRooms = [];
    for (const isl of placedIslands) {
      const cxRoom = isl.left + isl.w / 2 - offX;
      const czRoom = isl.top + isl.d / 2 - offZ;
      const gridW = isl.cols * CELL;
      const gridD = isl.rows * CELL;
      const startX = cxRoom - gridW / 2 + CELL / 2;
      const startZ = czRoom - gridD / 2 + CELL / 2;
      isl.rNodes.forEach((sn, idx) => {
        const col = idx % isl.cols;
        const row = Math.floor(idx / isl.cols);
        sn.wx = startX + col * CELL;
        sn.wz = startZ + row * CELL;
      });
      sceneRooms.push({
        room: isl.room,
        baseY: isl.baseY || 0,
        cx: cxRoom,
        cz: czRoom,
        w: isl.w,
        d: isl.d,
        count: isl.rNodes.length
      });
    }

    // Build 3D Links
    sceneLinks = [];
    for (const l of links) {
      const a = nodeMap.get(l.from);
      const b = nodeMap.get(l.to);
      if (!a || !b) continue;
      sceneLinks.push({
        a,
        b,
        type: l.type || "inferred",
        rgb: LINK_RGB[l.type] || LINK_RGB.inferred,
        confirmed: Boolean(l.confirmed)
      });
    }

    selectedIdx = -1;
    hoveredIdx = -1;
  }

  // ==================== Render Loop ====================

  function stepCamera(dt) {
    const now = performance.now();
    const moveSpeed = (keys.has("ShiftLeft") || keys.has("ShiftRight")) ? 95 : 52;
    const fwdX = -Math.sin(cam.yaw);
    const fwdZ = -Math.cos(cam.yaw);
    const rightX = Math.cos(cam.yaw);
    const rightZ = -Math.sin(cam.yaw);

    let manualInput = false;
    if (keys.has("KeyW") || keys.has("ArrowUp")) { cam.x += fwdX * moveSpeed * dt; cam.z += fwdZ * moveSpeed * dt; manualInput = true; }
    if (keys.has("KeyS") || keys.has("ArrowDown")) { cam.x -= fwdX * moveSpeed * dt; cam.z -= fwdZ * moveSpeed * dt; manualInput = true; }
    if (keys.has("KeyA") || keys.has("ArrowLeft")) { cam.x -= rightX * moveSpeed * dt; cam.z -= rightZ * moveSpeed * dt; manualInput = true; }
    if (keys.has("KeyD") || keys.has("ArrowRight")) { cam.x += rightX * moveSpeed * dt; cam.z += rightZ * moveSpeed * dt; manualInput = true; }
    if (keys.has("KeyE") || keys.has("Space")) { cam.y += moveSpeed * 0.7 * dt; manualInput = true; }
    if (keys.has("KeyQ") || keys.has("KeyC")) { cam.y = Math.max(4, cam.y - moveSpeed * 0.7 * dt); manualInput = true; }

    if (manualInput && autopilot) {
      setAutopilot(false);
    }

    if (now < cam.focusUntil) {
      // Smooth fly-to clicked node
      const desiredX = cam.targetX + 26;
      const desiredY = cam.targetY + 18;
      const desiredZ = cam.targetZ + 32;
      const k = Math.min(1, dt * 4.5);
      cam.x += (desiredX - cam.x) * k;
      cam.y += (desiredY - cam.y) * k;
      cam.z += (desiredZ - cam.z) * k;
      return;
    }

    if (autopilot && !dragging) {
      cam.flyPhase += dt * 0.22;
      const rad = 128 + Math.sin(cam.flyPhase * 1.3) * 28;
      const desiredX = Math.sin(cam.flyPhase) * rad;
      const desiredZ = Math.cos(cam.flyPhase) * rad;
      const desiredY = 48 + Math.sin(cam.flyPhase * 1.7) * 16;
      const k = Math.min(1, dt * 2.2);
      cam.x += (desiredX - cam.x) * k;
      cam.y += (desiredY - cam.y) * k;
      cam.z += (desiredZ - cam.z) * k;
      const lookX = Math.sin(cam.flyPhase + 0.5) * 18;
      const lookZ = Math.cos(cam.flyPhase + 0.5) * 18;
      const dx = lookX - cam.x;
      const dy = 4 - cam.y;
      const dz = lookZ - cam.z;
      cam.yaw = Math.atan2(-dx, -dz);
      cam.pitch = Math.atan2(dy, Math.hypot(dx, dz));
    }
  }

  function renderFrame(ts) {
    if (!active) return;
    const dt = lastTs ? Math.min(0.08, (ts - lastTs) / 1000) : 0.016;
    lastTs = ts;

    // Resize canvases cleanly
    const rect = overlayEl.getBoundingClientRect();
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const pw = Math.max(1, Math.round(rect.width * dpr));
    const ph = Math.max(1, Math.round(rect.height * dpr));
    if (glCanvas.width !== pw || glCanvas.height !== ph) {
      glCanvas.width = pw;
      glCanvas.height = ph;
      hudCanvas.width = pw;
      hudCanvas.height = ph;
    }

    stepCamera(dt);

    gl.viewport(0, 0, pw, ph);
    gl.clearColor(0.02, 0.04, 0.09, 1.0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.uniform3f(unif.uFogColor, 0.02, 0.04, 0.09);

    const proj = mat4Perspective((58 * Math.PI) / 180, pw / ph, 0.5, 600);
    let viewM;
    if (performance.now() < cam.focusUntil) {
      viewM = mat4LookAt([cam.x, cam.y, cam.z], [cam.targetX, cam.targetY, cam.targetZ], [0, 1, 0]);
    } else {
      const lx = cam.x - Math.sin(cam.yaw) * Math.cos(cam.pitch);
      const ly = cam.y + Math.sin(cam.pitch);
      const lz = cam.z - Math.cos(cam.yaw) * Math.cos(cam.pitch);
      viewM = mat4LookAt([cam.x, cam.y, cam.z], [lx, ly, lz], [0, 1, 0]);
    }
    const vp = mat4Multiply(proj, viewM);

    // 1. Horizon Grid (IRIX cyan-teal lines)
    bindGeo(gridGeo);
    gl.uniformMatrix4fv(unif.uVP, false, vp);
    gl.uniformMatrix4fv(unif.uModel, false, mat4Model(0, 0, 0, 1, 1, 1));
    gl.uniform3f(unif.uColor, 0.06, 0.38, 0.48);
    gl.uniform1f(unif.uAlpha, 0.55);
    gl.uniform1f(unif.uUnlit, 1.0);
    gl.drawArrays(gl.LINES, 0, gridGeo.count);

    // 2. Room Pedestals
    bindGeo(cubeGeo);
    for (const rm of sceneRooms) {
      const by = rm.baseY || 0;
      drawBox(vp, rm.cx, by + 0.45, rm.cz, rm.w, 0.9, rm.d, [0.07, 0.16, 0.28], 0.72, 0.0);
      drawBox(vp, rm.cx, by + 0.95, rm.cz, rm.w + 0.15, 0.12, rm.d + 0.15, [0.16, 0.55, 0.75], 0.8, 1.0);
    }

    // 3. Elevated 3D Links (rendered as thin oriented 3D segments via GL_LINES or elongated boxes)
    const tSec = ts / 1000;
    for (let i = 0; i < sceneLinks.length; i++) {
      const ln = sceneLinks[i];
      const yA = (ln.a.baseY || 0) + ln.a.h * 0.72 + 0.9;
      const yB = (ln.b.baseY || 0) + ln.b.h * 0.72 + 0.9;
      // Draw 6-segment catenary/arc with small glowing beams & animated packet
      const segs = 6;
      const archH = 2.5 + Math.min(8, Math.hypot(ln.b.wx - ln.a.wx, ln.b.wz - ln.a.wz) * 0.08);
      for (let s = 0; s < segs; s++) {
        const t = (s + 0.5) / segs;
        const px = ln.a.wx + (ln.b.wx - ln.a.wx) * t;
        const pz = ln.a.wz + (ln.b.wz - ln.a.wz) * t;
        const py = yA + (yB - yA) * t + Math.sin(t * Math.PI) * archH;
        drawBox(vp, px, py, pz, 0.42, 0.42, 0.42, ln.rgb, ln.confirmed ? 0.85 : 0.4, 1.0);
      }
      // Flying data packet (speed scales with live ASUS WAN throughput)
      const wanMbps = Number(window.LanMapViz?.getState?.()?.wanMbps) || 0;
      const pktSpeed = 0.55 + Math.min(2.2, wanMbps * 0.04);
      const pt = (tSec * pktSpeed + (i * 0.17)) % 1.0;
      const qx = ln.a.wx + (ln.b.wx - ln.a.wx) * pt;
      const qz = ln.a.wz + (ln.b.wz - ln.a.wz) * pt;
      const qy = yA + (yB - yA) * pt + Math.sin(pt * Math.PI) * archH;
      drawBox(vp, qx, qy, qz, 0.9, 0.9, 0.9, [1.0, 1.0, 1.0], 0.95, 1.0);
    }

    // 4. Device Pillars + 2D Screen Projections
    const cssW = rect.width;
    const cssH = rect.height;
    for (let i = 0; i < sceneNodes.length; i++) {
      const sn = sceneNodes[i];
      const by = sn.baseY || 0;
      const isSel = i === selectedIdx;
      const isHov = i === hoveredIdx;
      const pulse = sn.online === true ? (0.94 + 0.06 * Math.sin(tSec * 3.0 + i)) : 1.0;
      const col = isSel ? [1.0, 1.0, 1.0] : [sn.rgb[0] * pulse, sn.rgb[1] * pulse, sn.rgb[2] * pulse];
      drawBox(vp, sn.wx, by + 0.9 + sn.h / 2, sn.wz, sn.w, sn.h, sn.w, col, 0.94, 0.0);
      // Glowing cap ring
      drawBox(vp, sn.wx, by + 0.9 + sn.h + 0.25, sn.wz, sn.w + (isSel || isHov ? 0.9 : 0.35), 0.35, sn.w + (isSel || isHov ? 0.9 : 0.35), isSel || isHov ? [1, 1, 1] : sn.rgb, 0.95, 1.0);

      sn.screen = projectPoint(vp, sn.wx, by + 0.9 + sn.h + 1.4, sn.wz, cssW, cssH);
    }

    // 5. 2D HUD Label Overlay
    hudCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
    hudCtx.clearRect(0, 0, cssW, cssH);

    // Room floor labels
    hudCtx.font = "700 11px ui-monospace, Consolas, monospace";
    hudCtx.textAlign = "center";
    for (const rm of sceneRooms) {
      const p = projectPoint(vp, rm.cx, (rm.baseY || 0) + 1.6, rm.cz + rm.d * 0.42, cssW, cssH);
      if (!p || p.depth > 220) continue;
      hudCtx.fillStyle = "rgba(56, 189, 248, 0.85)";
      hudCtx.fillText(`${rm.room.toUpperCase()} (${rm.count})`, p.sx, p.sy);
    }

    // Device labels (closer or selected/hovered)
    hudCtx.font = "600 11px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
    const sortedForLabels = [...sceneNodes]
      .filter((s) => s.screen && (s.screen.depth < 115 || s.idx === selectedIdx || s.idx === hoveredIdx))
      .sort((a, b) => a.screen.depth - b.screen.depth)
      .slice(0, 28);

    for (const sn of sortedForLabels) {
      const { sx, sy } = sn.screen;
      const isSel = sn.idx === selectedIdx;
      const isHov = sn.idx === hoveredIdx;
      const lbl = sn.node.label || sn.node.id;
      const tw = hudCtx.measureText(lbl).width + 12;
      hudCtx.fillStyle = isSel ? "rgba(2, 132, 199, 0.92)" : (isHov ? "rgba(15, 23, 42, 0.92)" : "rgba(7, 12, 24, 0.72)");
      hudCtx.strokeStyle = isSel ? "#ffffff" : (sn.online === false ? "#ef4444" : "rgba(56, 189, 248, 0.45)");
      hudCtx.lineWidth = 1;
      hudCtx.beginPath();
      hudCtx.roundRect(sx - tw / 2, sy - 18, tw, 18, 4);
      hudCtx.fill();
      hudCtx.stroke();
      hudCtx.fillStyle = "#f8fafc";
      hudCtx.fillText(lbl, sx, sy - 5);
    }

    rafId = requestAnimationFrame(renderFrame);
  }

  // ==================== UI & Interaction ====================

  function setAutopilot(flag) {
    autopilot = Boolean(flag);
    const btn = byId("btn-flyby-auto");
    if (btn) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      btn.classList.toggle("active", autopilot);
      btn.textContent = autopilot ? t("ui.flybyAutoOn", "🚀 Auto Flyby: ON") : t("ui.flybyAutoOff", "🚀 Auto Flyby: OFF");
    }
  }

  function updateSelectedHud() {
    const box = byId("flyby-selected-card");
    if (!box) return;
    if (selectedIdx < 0 || !sceneNodes[selectedIdx]) {
      box.classList.add("hidden");
      box.innerHTML = "";
      return;
    }
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const sn = sceneNodes[selectedIdx];
    const n = sn.node;
    const ip = (n.ips || []).join(", ") || t("ui.layer2", "Layer 2");
    const statusText = sn.online === true ? t("ui.onlineWord", "Online") : (sn.online === false ? t("ui.offlineWord", "Offline") : t("ui.passiveWord", "Passive"));
    const statusCol = sn.online === true ? "#34d399" : (sn.online === false ? "#f87171" : "#94a3b8");
    const esc = (s) => window.LanMapCore?.esc ? window.LanMapCore.esc(s) : String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    box.classList.remove("hidden");
    box.innerHTML = `
      <div style="font-weight:700;font-size:13px;color:#fff">${esc(n.label || n.id)}</div>
      <div style="font-size:11.5px;color:#cbd5e1;font-family:ui-monospace,Consolas,monospace">${esc(ip)}${n.mac ? " · " + esc(n.mac) : ""}</div>
      <div style="font-size:11.5px;color:#94a3b8">${esc(t("ui.roomWord", "Room"))}: <b>${esc(n.room || t("ui.unassignedWord", "Unassigned"))}</b> · <span style="color:${statusCol};font-weight:700">${esc(statusText)}</span></div>
      <div style="display:flex;gap:6px;margin-top:4px">
        <button type="button" class="btn xs primary" id="btn-flyby-inspect">${esc(t("ui.openInInspector", "🔍 Open in Inspector"))}</button>
      </div>
    `;
    const inspBtn = byId("btn-flyby-inspect");
    if (inspBtn) {
      inspBtn.addEventListener("click", () => {
        stop();
        app?.setSelected?.({ kind: "node", id: n.id });
        app?.switchTab?.("map");
        app?.render?.();
        app?.renderInspector?.();
      });
    }
  }

  function ensureOverlay() {
    if (overlayEl) return;
    overlayEl = document.createElement("div");
    overlayEl.id = "flyby-overlay";
    overlayEl.className = "flyby-overlay hidden";
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    overlayEl.innerHTML = `
      <canvas id="flyby-gl"></canvas>
      <canvas id="flyby-hud-canvas"></canvas>
      <div class="flyby-topbar">
        <div class="flyby-title">
          <span class="flyby-badge">SGI IRIX fsn</span>
          <b>${t("ui.flybyTitle", "LAN 3D Navigator")}</b>
          <span class="flyby-hint">${t("ui.flybyHint", "WASD/Arrows: Fly · Q/E: Altitude · Drag: Look · Wheel: Zoom · Click: Focus Node · Esc: Exit")}</span>
        </div>
        <div class="flyby-actions">
          <select class="btn" id="flyby-room-jump" title="${t("ui.flybyRoomJumpTitle", "Dive camera straight to a room pedestal")}">
            <option value="">${t("ui.flybyJumpRoom", "🏠 Jump to Room…")}</option>
          </select>
          <button type="button" class="btn active" id="btn-flyby-auto">${t("ui.flybyAutoOn", "🚀 Auto Flyby: ON")}</button>
          <button type="button" class="btn" id="btn-flyby-reset">${t("ui.flybyResetCam", "🧭 Reset Cam")}</button>
          <button type="button" class="btn danger" id="btn-flyby-exit">${t("ui.flybyExit", "✕ Exit 3D (Esc)")}</button>
        </div>
      </div>
      <div class="flyby-selected hidden" id="flyby-selected-card"></div>
    `;
    document.body.appendChild(overlayEl);

    glCanvas = byId("flyby-gl");
    hudCanvas = byId("flyby-hud-canvas");
    hudCtx = hudCanvas.getContext("2d");

    byId("btn-flyby-auto").addEventListener("click", () => setAutopilot(!autopilot));
    const roomSel = byId("flyby-room-jump");
    if (roomSel) {
      roomSel.addEventListener("change", (e) => {
        const targetRoom = e.target.value;
        e.target.value = "";
        const rm = sceneRooms.find((r) => r.room === targetRoom);
        if (!rm) return;
        setAutopilot(false);
        cam.targetX = rm.cx;
        cam.targetY = 4;
        cam.targetZ = rm.cz;
        cam.focusUntil = performance.now() + 1000;
      });
    }
    byId("btn-flyby-reset").addEventListener("click", () => {
      cam.x = 0; cam.y = 42; cam.z = 105; cam.yaw = 0; cam.pitch = -0.34; cam.flyPhase = 0; cam.focusUntil = 0;
      setAutopilot(true);
    });
    byId("btn-flyby-exit").addEventListener("click", () => stop());

    hudCanvas.addEventListener("mousedown", (e) => {
      dragging = true;
      dragMoved = false;
      lastMouseX = e.clientX;
      lastMouseY = e.clientY;
    });
    window.addEventListener("mousemove", (e) => {
      if (!active) return;
      if (dragging) {
        const dx = e.clientX - lastMouseX;
        const dy = e.clientY - lastMouseY;
        if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
          dragMoved = true;
          if (autopilot) setAutopilot(false);
        }
        lastMouseX = e.clientX;
        lastMouseY = e.clientY;
        cam.yaw -= dx * 0.0055;
        cam.pitch = Math.max(-1.35, Math.min(0.65, cam.pitch - dy * 0.0045));
      } else {
        const rect = hudCanvas.getBoundingClientRect();
        const mx = e.clientX - rect.left;
        const my = e.clientY - rect.top;
        let best = -1, bestDist = 28;
        for (const sn of sceneNodes) {
          if (!sn.screen) continue;
          const d = Math.hypot(sn.screen.sx - mx, sn.screen.sy - my);
          if (d < bestDist) { bestDist = d; best = sn.idx; }
        }
        hoveredIdx = best;
        hudCanvas.style.cursor = best >= 0 ? "pointer" : "grab";
      }
    });
    window.addEventListener("mouseup", (e) => {
      if (!active || !dragging) return;
      dragging = false;
      if (!dragMoved) {
        const rect = hudCanvas.getBoundingClientRect();
        const mx = e.clientX - rect.left;
        const my = e.clientY - rect.top;
        let best = -1, bestDist = 32;
        for (const sn of sceneNodes) {
          if (!sn.screen) continue;
          const d = Math.hypot(sn.screen.sx - mx, sn.screen.sy - my);
          if (d < bestDist) { bestDist = d; best = sn.idx; }
        }
        selectedIdx = best;
        if (best >= 0) {
          const sn = sceneNodes[best];
          setAutopilot(false);
          cam.targetX = sn.wx;
          cam.targetY = sn.h * 0.7;
          cam.targetZ = sn.wz;
          cam.focusUntil = performance.now() + 900;
        }
        updateSelectedHud();
      }
    });
    hudCanvas.addEventListener("wheel", (e) => {
      if (!active) return;
      e.preventDefault();
      if (autopilot) setAutopilot(false);
      const step = e.deltaY < 0 ? 10 : -10;
      cam.x += -Math.sin(cam.yaw) * step;
      cam.z += -Math.cos(cam.yaw) * step;
      cam.y = Math.max(4, cam.y + Math.sin(cam.pitch) * step);
    }, { passive: false });
  }

  function start() {
    if (active) return;
    ensureOverlay();
    if (!gl) {
      try {
        initGl();
      } catch (err) {
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        app?.flashBanner?.(`⚠ ${t("ui.flybyUnavailable", "3D Flyby unavailable")}: ${window.LanMapI18n?.translateMsg?.(err?.message || String(err)) || err?.message || err}`, 4500);
        return;
      }
    }
    buildScene();
    const roomSel = byId("flyby-room-jump");
    if (roomSel) {
      const sortedRooms = [...sceneRooms].sort((a, b) => a.room.localeCompare(b.room));
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const esc = (s) => window.LanMapCore?.esc ? window.LanMapCore.esc(s) : String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
      roomSel.innerHTML = `<option value="">${esc(t("ui.flybyJumpRoom", "🏠 Jump to Room…"))}</option>` +
        sortedRooms.map((r) => `<option value="${esc(r.room)}">${esc(r.room)} (${Number(r.count) || 0})</option>`).join("");
    }
    updateSelectedHud();
    setAutopilot(true);
    cam.x = 0; cam.y = 42; cam.z = 105; cam.flyPhase = 0; cam.focusUntil = 0;
    active = true;
    overlayEl.classList.remove("hidden");
    const btn = byId("btn-flyby-3d");
    if (btn) btn.classList.add("active");
    lastTs = 0;
    rafId = requestAnimationFrame(renderFrame);
  }

  function stop() {
    if (!active) return;
    active = false;
    keys.clear();
    if (rafId) cancelAnimationFrame(rafId);
    rafId = 0;
    if (overlayEl) overlayEl.classList.add("hidden");
    const btn = byId("btn-flyby-3d");
    if (btn) btn.classList.remove("active");
  }

  function toggle() {
    if (active) stop();
    else start();
  }

  function bindGlobal() {
    const btn = byId("btn-flyby-3d");
    if (btn) btn.addEventListener("click", () => toggle());

    window.addEventListener("keydown", (e) => {
      if (active) {
        if (e.key === "Escape") {
          e.preventDefault();
          stop();
          return;
        }
        keys.add(e.code);
        if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Space"].includes(e.code)) {
          e.preventDefault();
        }
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const tag = e.target?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || e.target?.isContentEditable) return;
      if (document.querySelector(".modal-backdrop.open")) return;
      if (e.key === "f" || e.key === "F") {
        e.preventDefault();
        start();
      }
    });
    window.addEventListener("keyup", (e) => {
      keys.delete(e.code);
    });
  }

  function init(appBridge) {
    app = appBridge;
    if (!initialized) {
      initialized = true;
      bindGlobal();
    }
    if (/^#(?:flyby|3d)(?:\b|$)/i.test(window.location.hash || "") || /[?&](?:flyby|3d)=1/i.test(window.location.search || "")) {
      setTimeout(() => start(), 200);
    }
  }

  window.LanMapFlyby = {
    init,
    start,
    stop,
    toggle,
    isActive: () => active
  };
})();
