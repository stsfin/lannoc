/* LAN Map — Media, Photos, Undo/Redo, Box Multi-Select, Floorplan, Camera Bookmarks & Auto-Layout
 * Exposes window.LanMapMedia (Contract D) and integrates with window.LanMapApp (Contract B).
 */
(() => {
  "use strict";

  const BOOKMARKS_KEY = "lanmap_bookmarks_v1";
  const MAX_UNDO = 35;
  const SVG_NS = "http://www.w3.org/2000/svg";
  const XLINK_NS = "http://www.w3.org/1999/xlink";

  const DEFAULT_BOOKMARKS = [
    { id: "preset-full", name: "Full Map", preset: "full", custom: false }
  ];

  const CAT_LAYOUT_ORDER = {
    wan: 0,
    modem: 1,
    router: 2,
    switch: 3,
    unmanaged_switch: 4,
    poe_injector: 5,
    patch_panel: 6,
    ap: 7,
    server: 8,
    cluster: 9,
    pc: 10,
    smarthome: 11,
    google: 12,
    iot: 13,
    media: 14,
    unknown: 15
  };

  const ROOM_LAYOUT_ORDER = [
    "Living Room",
    "Office",
    "Pi Cluster",
    "Master Bedroom",
    "Kids Room",
    "Kitchen",
    "Living Room (Desk)",
    "Balcony",
    "Hallway",
    "Front Yard",
    "Outdoor",
    "Mobile"
  ];

  let app = null;
  let initialized = false;
  let undoStack = [];
  let redoStack = [];
  let multiSelectedIds = new Set();
  let boxSelectMode = false;
  let marqueeActive = false;
  let marqueeSuppressClickUntil = 0;
  let pendingPhotoNodeId = null;
  let activeBookmarkId = "preset-full";
  let fpUndoArmed = false;
  let preFloorplanSnapshot = null;
  let activeAutoLayoutMode = null;
  let lastAutoLayoutVw = 0;
  let lastAutoLayoutVh = 0;
  let resizeRelayoutTimer = null;
  const naturalDimCache = new Map();

  function getViewportMetrics() {
    const wrap = byId("canvas-wrap");
    const vw = wrap?.clientWidth || window.innerWidth || 1600;
    const vh = wrap?.clientHeight || window.innerHeight || 900;
    return { vw, vh, aspect: vw / Math.max(1, vh) };
  }

  const byId = (id) => document.getElementById(id);

  function esc(s) {
    if (s === null || s === undefined) return "";
    if (app && typeof app.escapeHtml === "function") return app.escapeHtml(String(s));
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function apiBase() {
    if (app && typeof app.apiBase === "function") return app.apiBase();
    return location.protocol.startsWith("http") ? "" : "http://127.0.0.1:8765";
  }

  function apiUrl(path) {
    return `${apiBase()}${path}`;
  }

  function apiFetch(path, opts) {
    const url = apiUrl(path);
    if (app && typeof app.authFetch === "function") return app.authFetch(url, opts);
    return fetch(url, opts);
  }

  function isReadOnly() {
    return Boolean(app?.isReadOnly?.() || document.body.classList.contains("readonly-mode"));
  }

  function showFpMsg(kind, text) {
    const el = byId("set-fp-msg");
    if (!el) return;
    el.classList.remove("ok", "err", "info", "hidden");
    if (!text) {
      el.textContent = "";
      el.classList.add("hidden");
      return;
    }
    el.classList.add(kind === "ok" || kind === "err" || kind === "info" ? kind : "info");
    el.textContent = text;
  }

  // ==================== Safe Image URL Validation & Resizing ====================

  function isSafePhotoUrl(url) {
    if (typeof url !== "string") return false;
    const s = url.trim();
    if (!s || s.includes("..")) return false;
    if (/^\/api\/images\/[a-zA-Z0-9._-]+$/.test(s)) return true;
    if (/^data:image\/(?:jpeg|png|webp|gif);base64,[A-Za-z0-9+/=\s]+$/i.test(s)) return true;
    return false;
  }

  function isSafeFloorplanUrl(url) {
    if (isSafePhotoUrl(url)) return true;
    if (typeof url !== "string") return false;
    const s = url.trim();
    if (!s || s.includes("..")) return false;
    return /^data:image\/svg\+xml;base64,[A-Za-z0-9+/=\s]+$/i.test(s);
  }

  function resolveSafePhotoDisplayUrl(url) {
    if (typeof url !== "string") return "";
    const s = url.trim();
    if (!s || s.includes("..")) return "";
    if (/^\/api\/images\/[a-zA-Z0-9._-]+$/.test(s)) return apiUrl(s);
    const base = apiBase();
    if (base && s.startsWith(base + "/api/images/")) {
      const tail = s.slice((base + "/api/images/").length);
      if (/^[a-zA-Z0-9._-]+$/.test(tail)) return s;
    }
    if (/^data:image\/(?:jpeg|png|webp|gif);base64,[A-Za-z0-9+/=\s]+$/i.test(s)) return s;
    return "";
  }

  function resolveSafeFloorplanDisplayUrl(url) {
    const basePhoto = resolveSafePhotoDisplayUrl(url);
    if (basePhoto) return basePhoto;
    if (typeof url !== "string") return "";
    const s = url.trim();
    if (!s || s.includes("..")) return "";
    if (/^data:image\/svg\+xml;base64,[A-Za-z0-9+/=\s]+$/i.test(s)) return s;
    return "";
  }

  function resizeImageFile(file, maxDim, mime, quality) {
    return new Promise((resolve, reject) => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const reader = new FileReader();
      reader.onerror = () => reject(new Error(t("ui.couldNotReadImg", "Could not read image file")));
      reader.onload = () => {
        const img = new Image();
        img.onerror = () => reject(new Error(t("ui.unsupportedCorruptImg", "Unsupported or corrupt image file")));
        img.onload = () => {
          const nw = Math.max(1, img.naturalWidth || img.width || 1);
          const nh = Math.max(1, img.naturalHeight || img.height || 1);
          const scale = Math.min(1, maxDim / Math.max(nw, nh));
          const w = Math.max(1, Math.round(nw * scale));
          const h = Math.max(1, Math.round(nh * scale));
          const canvas = document.createElement("canvas");
          canvas.width = w;
          canvas.height = h;
          const ctx = canvas.getContext("2d");
          if (mime === "image/jpeg") {
            ctx.fillStyle = "#ffffff";
            ctx.fillRect(0, 0, w, h);
          } else {
            ctx.clearRect(0, 0, w, h);
          }
          ctx.drawImage(img, 0, 0, w, h);
          resolve({
            dataUrl: canvas.toDataURL(mime, quality),
            width: w,
            height: h
          });
        };
        img.src = reader.result;
      };
      reader.readAsDataURL(file);
    });
  }

  function sanitizeFloorplanSvg(svgText) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const doc = new DOMParser().parseFromString(svgText, "image/svg+xml");
    if (doc.querySelector("parsererror")) {
      throw new Error(t("ui.invalidSvgFile", "Invalid SVG file"));
    }
    const root = doc.documentElement;
    if (!root || root.tagName.toLowerCase() !== "svg") {
      throw new Error(t("ui.missingSvgRoot", "Uploaded file does not have an <svg> root element"));
    }
    root.querySelectorAll("script, foreignObject, iframe, object, embed").forEach((el) => el.remove());
    const all = [root, ...root.querySelectorAll("*")];
    for (const el of all) {
      for (const attr of [...el.attributes]) {
        const name = attr.name.toLowerCase();
        const val = (attr.value || "").trim();
        if (name.startsWith("on")) {
          el.removeAttribute(attr.name);
        } else if (
          (name === "href" || name === "xlink:href" || name === "src") &&
          (/^\s*javascript:/i.test(val) || /^\s*data:text\/html/i.test(val))
        ) {
          el.removeAttribute(attr.name);
        }
      }
    }
    if (!root.getAttribute("xmlns")) root.setAttribute("xmlns", SVG_NS);
    let w = parseFloat(root.getAttribute("width") || "0");
    let h = parseFloat(root.getAttribute("height") || "0");
    if (!(w > 0 && h > 0)) {
      const vb = (root.getAttribute("viewBox") || "").trim().split(/[\s,]+/).map(Number);
      if (vb.length === 4 && vb[2] > 0 && vb[3] > 0) {
        w = vb[2];
        h = vb[3];
      } else {
        w = 1600;
        h = 1000;
      }
    }
    const serialized = new XMLSerializer().serializeToString(root);
    const bytes = new TextEncoder().encode(serialized);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return {
      dataUrl: "data:image/svg+xml;base64," + btoa(bin),
      width: Math.round(w),
      height: Math.round(h)
    };
  }

  async function uploadImageToServer(dataUrl, prefix) {
    const resp = await apiFetch("/api/images", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dataUrl, prefix })
    });
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (resp.status === 401 || resp.status === 403) {
      const err = new Error(t("ui.adminPinUploadImgErr", "Admin PIN required to upload images"));
      err.authBlocked = true;
      throw err;
    }
    if (!resp.ok) {
      const res = await resp.json().catch(() => ({}));
      const err = new Error(res.error || `HTTP ${resp.status}`);
      err.httpStatus = resp.status;
      throw err;
    }
    const res = await resp.json().catch(() => ({}));
    if (!res.ok || !res.url) {
      throw new Error(res.error || t("ui.invalidServerResp", "Invalid server response"));
    }
    return res;
  }

  // ==================== Feature 11: Device Photo & Lightbox ====================

  function openLightbox(url, title, sub) {
    const lb = byId("photo-lightbox");
    const img = byId("lightbox-img");
    const titleEl = byId("lightbox-title");
    const subEl = byId("lightbox-sub");
    const safeUrl = resolveSafePhotoDisplayUrl(url || "");
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!lb || !img || !safeUrl) {
      if (url && !safeUrl) app?.flashBanner?.(t("ui.blockedUnsafeImg", "⚠ Blocked unsafe or invalid image URL"), 4000);
      return;
    }
    const hwPhoto = t("ui.hardwarePhotoLabel", "Hardware Photo");
    img.src = safeUrl;
    img.alt = title || hwPhoto;
    if (titleEl) titleEl.textContent = title || hwPhoto;
    if (subEl) subEl.textContent = sub || "";
    lb.classList.remove("hidden");
    lb.classList.add("open");
  }

  function closeLightbox() {
    const lb = byId("photo-lightbox");
    const img = byId("lightbox-img");
    if (lb) lb.classList.remove("open");
    if (img) img.removeAttribute("src");
  }

  function renderInspectorPhotoHtml(node) {
    if (!node) return "";
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const hwPhoto = t("ui.hardwarePhotoLabel", "Hardware Photo");
    const uploadPhotoBtn = t("ui.uploadPhotoBtn", "📷 Upload Photo");
    const displayUrl = resolveSafePhotoDisplayUrl(node.photo || "");
    if (displayUrl) {
      return `
        <div class="field">
          <label>${esc(hwPhoto)}</label>
          <div class="photo-thumb" id="insp-photo-thumb" role="button" tabindex="0" title="${esc(t("ui.clickZoomPhoto", "Click to zoom hardware photo"))}">
            <img src="${esc(displayUrl)}" alt="${esc(node.label || hwPhoto)}" />
            <span class="photo-thumb-cap">${esc(t("ui.clickToZoom", "🔍 Click to zoom"))}</span>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px">
            <button type="button" class="btn xs admin-only" id="btn-upload-photo">${esc(uploadPhotoBtn)}</button>
            <button type="button" class="btn xs danger admin-only" id="btn-remove-photo">${esc(t("ui.removeBtn", "🗑 Remove"))}</button>
          </div>
        </div>
      `;
    }
    return `
      <div class="field admin-only">
        <label>${esc(hwPhoto)}</label>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <button type="button" class="btn xs admin-only" id="btn-upload-photo">${esc(uploadPhotoBtn)}</button>
          <span class="hint" style="font-size:10.5px">${esc(t("ui.photoFormatsHint", "PNG, JPG, WebP, GIF (max 1200px)"))}</span>
        </div>
      </div>
    `;
  }

  function bindInspectorPhoto(container, node) {
    if (!container || !node) return;
    const upBtn = container.querySelector("#btn-upload-photo");
    if (upBtn) {
      upBtn.addEventListener("click", () => {
        if (isReadOnly()) return;
        pendingPhotoNodeId = node.id;
        const inp = byId("photo-upload-input");
        if (inp) {
          inp.value = "";
          inp.click();
        }
      });
    }

    const thumb = container.querySelector("#insp-photo-thumb");
    if (thumb && node.photo) {
      const open = () => {
        const sub = [node.vendor, (node.ips || []).join(", "), node.room].filter(Boolean).join(" · ");
        openLightbox(node.photo, node.label || "Hardware Photo", sub);
      };
      thumb.addEventListener("click", open);
      thumb.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          open();
        }
      });
    }

    const remBtn = container.querySelector("#btn-remove-photo");
    if (remBtn) {
      remBtn.addEventListener("click", async () => {
        if (isReadOnly()) return;
        const oldUrl = String(node.photo || "").trim();
        if (oldUrl.startsWith("/api/images/")) {
          const filename = oldUrl.split("/").pop();
          if (filename && /^[a-zA-Z0-9._-]+$/.test(filename)) {
            try {
              const resp = await apiFetch("/api/images/delete", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ filename })
              });
              if (resp.status === 401 || resp.status === 403) {
                app?.flashBanner?.(window.LanMapI18n?.t?.("ui.adminPinDeletePhoto", "🔒 Admin PIN required to delete photo") || "🔒 Admin PIN required to delete photo", 4500);
                return;
              }
            } catch {
              // Offline / server unavailable: allow clearing local reference
            }
          }
        }
        if (typeof app?.pushUndoState === "function") app.pushUndoState("Remove photo");
        else pushUndo("Remove photo");
        delete node.photo;
        app?.saveData?.();
        app?.render?.();
        app?.renderInspector?.();
        app?.flashBanner?.(window.LanMapI18n?.t?.("ui.photoRemovedBanner", "🗑 Hardware photo removed") || "🗑 Hardware photo removed", 3500);
      });
    }
  }

  async function handleDevicePhotoFile(file, nodeId) {
    if (!file || !nodeId) return;
    const node = app?.getNode?.(nodeId);
    if (!node) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const isValid = /^image\/(png|jpeg|jpg|webp|gif)$/i.test(file.type || "") ||
      /\.(png|jpe?g|webp|gif)$/i.test(file.name || "");
    if (!isValid) {
      throw new Error(t("ui.unsupportedPhotoFmt", "Unsupported image format. Choose PNG, JPG, WebP, or GIF."));
    }
    if (file.size > 15 * 1024 * 1024) {
      throw new Error(t("ui.photoTooLarge", "Photo file is too large (max 15 MB before resize)."));
    }

    const resized = await resizeImageFile(file, 1200, "image/jpeg", 0.85);
    const prefix = ("dev-" + String(node.id).replace(/[^a-z0-9_-]/gi, "").slice(0, 16)) || "device";

    let finalUrl = "";
    let usedFallback = false;
    try {
      const res = await uploadImageToServer(resized.dataUrl, prefix);
      if (!isSafePhotoUrl(res.url)) {
        throw new Error(t("ui.unsafeServerImgUrl", "Server returned an unsafe image URL"));
      }
      finalUrl = res.url;
    } catch (err) {
      if (err?.authBlocked) throw err;
      if (err?.httpStatus && err.httpStatus >= 400 && err.httpStatus < 500 && err.httpStatus !== 404) {
        throw err;
      }
      // Offline / file:// fallback: resize smaller to keep localStorage lean
      const smaller = await resizeImageFile(file, 600, "image/jpeg", 0.8);
      if (!isSafePhotoUrl(smaller.dataUrl)) {
        throw new Error(t("ui.fallbackPhotoEncodeErr", "Failed to encode fallback photo"));
      }
      finalUrl = smaller.dataUrl;
      usedFallback = true;
    }

    if (typeof app?.pushUndoState === "function") app.pushUndoState("Upload photo");
    else pushUndo("Upload photo");
    node.photo = finalUrl;
    app?.saveData?.(true);
    app?.render?.();
    app?.renderInspector?.();
    app?.flashBanner?.(
      (usedFallback
        ? t("ui.photoSavedOffline", '📷 Saved photo locally for "{name}" (offline mode) — click 💾 Save * when server is back')
        : t("ui.photoUploadedOk", '📷 Uploaded photo for "{name}" — click 💾 Save * to persist to topology.json')
      ).replace("{name}", node.label),
      5500
    );
  }

  // ==================== Undo / Redo Stack (Ctrl+Z / Ctrl+Y) ====================

  function serializeTopology(d) {
    const src = d || {};
    return JSON.stringify({
      nodes: Array.isArray(src.nodes) ? src.nodes : [],
      links: Array.isArray(src.links) ? src.links : [],
      meta: src.meta && typeof src.meta === "object" ? src.meta : {},
      customIcons: src.customIcons && typeof src.customIcons === "object" ? src.customIcons : {}
    });
  }

  function updateUndoButtons() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const undoBtn = byId("btn-undo");
    const redoBtn = byId("btn-redo");
    if (undoBtn) {
      undoBtn.disabled = undoStack.length === 0;
      const top = undoStack[undoStack.length - 1];
      undoBtn.title = top
        ? t("ui.undoReasonTip", "Undo: {reason} (Ctrl+Z)").replace("{reason}", top.reason)
        : t("ui.undoEmptyTip", "Undo (Ctrl+Z)");
    }
    if (redoBtn) {
      redoBtn.disabled = redoStack.length === 0;
      const top = redoStack[redoStack.length - 1];
      redoBtn.title = top
        ? t("ui.redoReasonTip", "Redo: {reason} (Ctrl+Y)").replace("{reason}", top.reason)
        : t("ui.redoEmptyTip", "Redo (Ctrl+Y)");
    }
  }

  function canUndo() {
    return undoStack.length > 0;
  }

  function canRedo() {
    return redoStack.length > 0;
  }

  function pushUndo(reason) {
    const d = app?.getData?.();
    if (!d) return;
    const json = serializeTopology(d);
    if (undoStack.length && undoStack[undoStack.length - 1].json === json) {
      return;
    }
    undoStack.push({ json, reason: String(reason || "Edit") });
    if (undoStack.length > MAX_UNDO) {
      undoStack.shift();
    }
    redoStack = [];
    updateUndoButtons();
  }

  function applySnapshot(entry) {
    const snap = JSON.parse(entry.json);
    const curData = app?.getData?.() || {};
    const merged = Object.assign({}, curData, {
      nodes: Array.isArray(snap.nodes) ? snap.nodes : [],
      links: Array.isArray(snap.links) ? snap.links : [],
      meta: snap.meta || {},
      customIcons: snap.customIcons || {}
    });
    app?.setData?.(merged);

    const nodeIds = new Set(merged.nodes.map((n) => n.id));
    const linkIds = new Set(merged.links.map((l) => l.id));
    for (const id of [...multiSelectedIds]) {
      if (!nodeIds.has(id)) multiSelectedIds.delete(id);
    }

    const sel = app?.getSelected?.();
    if (sel?.kind === "node" && !nodeIds.has(sel.id)) app?.setSelected?.(null);
    else if (sel?.kind === "link" && !linkIds.has(sel.id)) app?.setSelected?.(null);

    app?.saveData?.(true);
    app?.render?.();
    app?.renderInspector?.();
    app?.renderNewDevices?.();
    if (app?.getActiveTab?.() === "settings") {
      app?.renderCustomIconsGallery?.();
    }
    renderFloorplan();
    syncFloorplanUi();
    renderMultiSelectBar();
    updateUndoButtons();
  }

  function undo() {
    if (!undoStack.length || isReadOnly()) return false;
    const d = app?.getData?.();
    const entry = undoStack.pop();
    if (d) {
      redoStack.push({ json: serializeTopology(d), reason: entry.reason });
      if (redoStack.length > MAX_UNDO) redoStack.shift();
    }
    applySnapshot(entry);
    app?.flashBanner?.((window.LanMapI18n?.t?.("ui.undidBanner", "↩ Undid: {reason}") || "↩ Undid: {reason}").replace("{reason}", entry.reason), 3000);
    return true;
  }

  function redo() {
    if (!redoStack.length || isReadOnly()) return false;
    const d = app?.getData?.();
    const entry = redoStack.pop();
    if (d) {
      undoStack.push({ json: serializeTopology(d), reason: entry.reason });
      if (undoStack.length > MAX_UNDO) undoStack.shift();
    }
    applySnapshot(entry);
    app?.flashBanner?.((window.LanMapI18n?.t?.("ui.redidBanner", "↪ Redid: {reason}") || "↪ Redid: {reason}").replace("{reason}", entry.reason), 3000);
    return true;
  }

  // ==================== Box Multi-Select & Align Tools ====================

  function getSelectedIds() {
    return multiSelectedIds;
  }

  function isBoxSelecting() {
    return boxSelectMode;
  }

  function setBoxSelectMode(force) {
    boxSelectMode = typeof force === "boolean" ? force : !boxSelectMode;
    const btn = byId("btn-box-select");
    if (btn) btn.classList.toggle("active", boxSelectMode);
    const wrap = app?.getCanvasWrap?.() || byId("canvas-wrap");
    if (wrap) wrap.classList.toggle("box-select-mode", boxSelectMode);
  }

  function clearMultiSelection(skipRender = false) {
    if (multiSelectedIds.size === 0) {
      renderMultiSelectBar();
      return;
    }
    multiSelectedIds.clear();
    renderMultiSelectBar();
    if (skipRender) {
      document.querySelectorAll("#nodes-layer .node-group.multi-selected").forEach((el) => {
        el.classList.remove("multi-selected");
      });
    } else {
      app?.render?.();
    }
  }

  function getSelectedNodesList() {
    const d = app?.getData?.();
    if (!d || !Array.isArray(d.nodes)) return [];
    return d.nodes.filter((n) => multiSelectedIds.has(n.id));
  }

  function alignMultiSelected(mode) {
    if (isReadOnly()) return;
    const nodes = getSelectedNodesList();
    if (nodes.length < 2) return;
    const snap10 = (v) => Math.round(v / 10) * 10;

    if (mode === "left") {
      pushUndo("Align left");
      const minX = snap10(Math.min(...nodes.map((n) => Number(n.x) || 0)));
      for (const n of nodes) n.x = minX;
    } else if (mode === "top") {
      pushUndo("Align top");
      const minY = snap10(Math.min(...nodes.map((n) => Number(n.y) || 0)));
      for (const n of nodes) n.y = minY;
    } else if (mode === "dist-h") {
      pushUndo("Distribute horizontally");
      const sorted = [...nodes].sort((a, b) => (a.x - b.x) || (a.y - b.y));
      const minX = Number(sorted[0].x) || 0;
      const maxX = Number(sorted[sorted.length - 1].x) || 0;
      const span = maxX - minX;
      sorted.forEach((n, i) => {
        n.x = snap10(minX + (span * i) / (sorted.length - 1));
      });
    } else if (mode === "dist-v") {
      pushUndo("Distribute vertically");
      const sorted = [...nodes].sort((a, b) => (a.y - b.y) || (a.x - b.x));
      const minY = Number(sorted[0].y) || 0;
      const maxY = Number(sorted[sorted.length - 1].y) || 0;
      const span = maxY - minY;
      sorted.forEach((n, i) => {
        n.y = snap10(minY + (span * i) / (sorted.length - 1));
      });
    }
    app?.saveData?.(true);
    app?.render?.();
  }

  function renderMultiSelectBar() {
    const bar = byId("multi-select-bar");
    if (!bar) return;
    const count = getSelectedNodesList().length;
    if (count < 2) {
      bar.classList.add("hidden");
      bar.innerHTML = "";
      return;
    }
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    bar.classList.remove("hidden");
    bar.innerHTML = `
      <span class="ms-count">${esc(t("ui.msSelected", "{n} selected")).replace("{n}", `<b>${count}</b>`)}</span>
      <button type="button" class="btn xs" data-ms-act="left" title="${esc(t("ui.msAlignLeftTitle", "Align Left edges"))}">${esc(t("ui.msAlignLeftBtn", "⬅ Align Left"))}</button>
      <button type="button" class="btn xs" data-ms-act="top" title="${esc(t("ui.msAlignTopTitle", "Align Top edges"))}">${esc(t("ui.msAlignTopBtn", "⬆ Align Top"))}</button>
      <button type="button" class="btn xs" data-ms-act="dist-h" title="${esc(t("ui.msDistHTitle", "Distribute Horizontally"))}">${esc(t("ui.msDistHBtn", "↔ Distribute H"))}</button>
      <button type="button" class="btn xs" data-ms-act="dist-v" title="${esc(t("ui.msDistVTitle", "Distribute Vertically"))}">${esc(t("ui.msDistVBtn", "↕ Distribute V"))}</button>
      <button type="button" class="btn xs" data-ms-act="clear" title="${esc(t("ui.msClearTitle", "Clear multi-selection"))}">${esc(t("ui.msClearBtn", "✕ Clear"))}</button>
    `;
  }

  function bindBoxSelectionEvents() {
    const wrap = app?.getCanvasWrap?.() || byId("canvas-wrap");
    const svg = app?.getSvg?.() || byId("svg");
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
      if (isReadOnly()) return;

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
        const v = app?.getView?.() || { x: 0, y: 0, scale: 1 };
        const scale = v.scale || 1;
        const worldMinX = (curLeft - v.x) / scale;
        const worldMaxX = (curLeft + curW - v.x) / scale;
        const worldMinY = (curTop - v.y) / scale;
        const worldMaxY = (curTop + curH - v.y) / scale;

        const size = app?.getCardSize?.() || { w: 158, h: 56 };
        const halfW = (size.w ?? size.width ?? 158) / 2;
        const halfH = (size.h ?? size.height ?? 56) / 2;

        const nextIds = new Set();
        const nodes = app?.getData?.()?.nodes || [];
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
          app?.setSelected?.({ kind: "node", id: onlyId });
        } else if (multiSelectedIds.size >= 2) {
          app?.setSelected?.(null);
        }
        renderMultiSelectBar();
        app?.render?.();
        app?.renderInspector?.();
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

  // ==================== Floorplan Background Overlay ====================

  function getSelectedFpTarget() {
    const sel = byId("set-fp-floor");
    const v = sel ? String(sel.value || "").trim() : "__default__";
    return v && v !== "__default__" ? v : "__default__";
  }

  function getFloorplanMeta() {
    const d = app?.getData?.();
    if (!d || !d.meta) return null;
    const activeFl = app?.getFloorFilter?.();
    if (activeFl && activeFl !== "all" && d.meta.floorplans && typeof d.meta.floorplans[activeFl] === "object") {
      return d.meta.floorplans[activeFl];
    }
    const target = getSelectedFpTarget();
    if (target !== "__default__" && d.meta.floorplans && typeof d.meta.floorplans[target] === "object") {
      return d.meta.floorplans[target];
    }
    if (!d.meta.floorplan || typeof d.meta.floorplan !== "object") return null;
    return d.meta.floorplan;
  }

  function ensureFloorplanMeta() {
    const d = app?.getData?.();
    if (!d) return null;
    if (!d.meta || typeof d.meta !== "object") d.meta = {};
    const target = getSelectedFpTarget();
    if (target !== "__default__") {
      if (!d.meta.floorplans || typeof d.meta.floorplans !== "object") d.meta.floorplans = {};
      if (!d.meta.floorplans[target] || typeof d.meta.floorplans[target] !== "object") {
        d.meta.floorplans[target] = { url: "", opacity: 0.35, scale: 1.0, x: 0, y: 0, visible: false };
      }
      return d.meta.floorplans[target];
    }
    if (!d.meta.floorplan || typeof d.meta.floorplan !== "object") {
      d.meta.floorplan = { url: "", opacity: 0.35, scale: 1.0, x: 0, y: 0, visible: false };
    }
    return d.meta.floorplan;
  }

  function syncFloorplanUi() {
    const fp = getFloorplanMeta();
    const hasFp = Boolean(fp && fp.url && resolveSafeFloorplanDisplayUrl(fp.url));
    const badge = byId("fp-status-badge");
    if (badge) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      if (!hasFp) {
        badge.textContent = t("ui.fpNone", "None");
        badge.style.color = "var(--muted)";
        badge.style.borderColor = "var(--border)";
        badge.style.background = "var(--surface)";
      } else if (fp.visible !== true) {
        badge.textContent = t("ui.fpHidden", "Hidden");
        badge.style.color = "var(--amber)";
        badge.style.borderColor = "rgba(251, 191, 36, 0.45)";
        badge.style.background = "rgba(251, 191, 36, 0.12)";
      } else {
        badge.textContent = t("ui.fpActive", "Active");
        badge.style.color = "var(--green)";
        badge.style.borderColor = "rgba(52, 211, 153, 0.45)";
        badge.style.background = "rgba(52, 211, 153, 0.12)";
      }
    }

    const remBtn = byId("btn-remove-floorplan");
    if (remBtn) remBtn.disabled = !hasFp;
    const arrBtn = byId("btn-fp-arrange-fit");
    if (arrBtn) arrBtn.disabled = !hasFp;
    const fitBtn = byId("btn-fp-fit-only");
    if (fitBtn) fitBtn.disabled = !hasFp;
    const resetBtn = byId("btn-fp-reset");
    if (resetBtn) resetBtn.disabled = !hasFp;

    const visEl = byId("set-fp-visible");
    if (visEl) {
      visEl.checked = Boolean(fp && fp.visible === true);
      visEl.disabled = !hasFp;
    }

    const opEl = byId("set-fp-opacity");
    if (opEl) {
      const rawOp = fp && fp.opacity !== undefined ? Number(fp.opacity) : 0.35;
      const clampedOp = Math.max(0, Math.min(1, Number.isFinite(rawOp) ? rawOp : 0.35));
      const maxAttr = parseFloat(opEl.max || "1");
      opEl.value = String(maxAttr > 1.5 ? Math.round(clampedOp * 100) : clampedOp);
      opEl.disabled = !hasFp;
    }

    const scaleEl = byId("set-fp-scale");
    if (scaleEl) {
      const s = fp && Number.isFinite(Number(fp.scale)) ? Number(fp.scale) : 1.0;
      scaleEl.value = String(s);
      scaleEl.disabled = !hasFp;
    }

    const xEl = byId("set-fp-x");
    if (xEl) {
      xEl.value = String(fp && Number.isFinite(Number(fp.x)) ? Number(fp.x) : 0);
      xEl.disabled = !hasFp;
    }

    const yEl = byId("set-fp-y");
    if (yEl) {
      yEl.value = String(fp && Number.isFinite(Number(fp.y)) ? Number(fp.y) : 0);
      yEl.disabled = !hasFp;
    }
  }

  function renderFloorplan() {
    const layer = byId("floorplan-layer");
    if (!layer) return;
    layer.innerHTML = "";

    const fp = getFloorplanMeta();
    if (!fp || !fp.url || fp.visible !== true) return;
    const displayUrl = resolveSafeFloorplanDisplayUrl(fp.url);
    if (!displayUrl) return;

    const x = Number.isFinite(Number(fp.x)) ? Number(fp.x) : 0;
    const y = Number.isFinite(Number(fp.y)) ? Number(fp.y) : 0;
    const scale = Math.max(0.05, Math.min(10, Number(fp.scale) || 1.0));
    const opacity = Math.max(0, Math.min(1, fp.opacity !== undefined ? Number(fp.opacity) : 0.35));

    const cachedDims = naturalDimCache.get(displayUrl);
    const baseW = Number(fp.width) > 0 ? Number(fp.width) : (cachedDims?.w || 1600);
    const baseH = Number(fp.height) > 0 ? Number(fp.height) : (cachedDims?.h || 1000);

    const img = document.createElementNS(SVG_NS, "image");
    img.setAttribute("x", String(x));
    img.setAttribute("y", String(y));
    img.setAttribute("width", String(Math.round(baseW * scale)));
    img.setAttribute("height", String(Math.round(baseH * scale)));
    img.setAttribute("opacity", String(opacity));
    img.setAttribute("preserveAspectRatio", "xMidYMid meet");
    img.setAttribute("href", displayUrl);
    img.setAttributeNS(XLINK_NS, "xlink:href", displayUrl);
    img.style.pointerEvents = "none";
    layer.appendChild(img);
    window.LanMapViz?.renderMinimap?.();

    if (!(Number(fp.width) > 0) && !cachedDims) {
      const probe = new Image();
      probe.onload = () => {
        const w = probe.naturalWidth || 1600;
        const h = probe.naturalHeight || 1000;
        naturalDimCache.set(displayUrl, { w, h });
        img.setAttribute("width", String(Math.round(w * scale)));
        img.setAttribute("height", String(Math.round(h * scale)));
      };
      probe.src = displayUrl;
    }
  }

  async function handleFloorplanFile(file) {
    if (!file) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const isSvg = file.type === "image/svg+xml" || /\.svg$/i.test(file.name || "");
    const isRaster = /^image\/(png|jpeg|jpg|webp)$/i.test(file.type || "") ||
      /\.(png|jpe?g|webp)$/i.test(file.name || "");
    if (!isSvg && !isRaster) {
      throw new Error(t("ui.unsupportedFpFmt", "Unsupported floorplan format. Choose PNG, JPG, WebP, or SVG."));
    }

    let prepared;
    let fallbackPrepared = null;
    if (isSvg) {
      if (file.size > 1.5 * 1024 * 1024) throw new Error(t("ui.svgFpTooLarge", "SVG floorplan must be 1.5 MB or smaller."));
      prepared = sanitizeFloorplanSvg(await file.text());
      fallbackPrepared = prepared;
    } else {
      if (file.size > 15 * 1024 * 1024) throw new Error(t("ui.rasterFpTooLarge", "Raster floorplan must be 15 MB or smaller."));
      const isPngLike = /png|webp/i.test(file.type || "") || /\.(png|webp)$/i.test(file.name || "");
      prepared = await resizeImageFile(file, 2000, isPngLike ? "image/png" : "image/jpeg", 0.86);
      if (prepared.dataUrl.length > 2_350_000) {
        prepared = await resizeImageFile(file, 2000, "image/jpeg", 0.85);
      }
    }

    let finalUrl = "";
    let usedFallback = false;
    try {
      const res = await uploadImageToServer(prepared.dataUrl, "floorplan");
      if (!isSafeFloorplanUrl(res.url)) {
        throw new Error(t("ui.unsafeFpUrl", "Server returned an unsafe floorplan URL"));
      }
      finalUrl = res.url;
    } catch (err) {
      if (err?.authBlocked) throw err;
      if (err?.httpStatus && err.httpStatus >= 400 && err.httpStatus < 500 && err.httpStatus !== 404) {
        throw err;
      }
      if (!isSvg) {
        fallbackPrepared = await resizeImageFile(file, 1200, "image/jpeg", 0.78);
      }
      if (!fallbackPrepared || !isSafeFloorplanUrl(fallbackPrepared.dataUrl)) {
        throw new Error(t("ui.fallbackFpFail", "Failed to prepare fallback floorplan"));
      }
      finalUrl = fallbackPrepared.dataUrl;
      prepared = fallbackPrepared;
      usedFallback = true;
    }

    pushUndo("Upload floorplan");
    const prev = getFloorplanMeta() || {};
    const d = app?.getData?.();
    if (!d.meta || typeof d.meta !== "object") d.meta = {};
    const fpObj = {
      url: finalUrl,
      opacity: prev.opacity !== undefined ? Number(prev.opacity) : 0.35,
      scale: Number(prev.scale) || 1.0,
      x: Number(prev.x) || 0,
      y: Number(prev.y) || 0,
      visible: true,
      width: prepared.width,
      height: prepared.height
    };
    const target = getSelectedFpTarget();
    if (target !== "__default__") {
      if (!d.meta.floorplans || typeof d.meta.floorplans !== "object") d.meta.floorplans = {};
      d.meta.floorplans[target] = fpObj;
    } else {
      d.meta.floorplan = fpObj;
    }
    app?.saveData?.(true);
    renderFloorplan();
    syncFloorplanUi();
    showFpMsg(
      "ok",
      usedFallback
        ? t("ui.fpLoadedOffline", "✓ Floorplan loaded locally (offline mode) — click 💾 Save * when connected.")
        : t("ui.fpUploadedOk", "✓ Floorplan uploaded — click 💾 Save * in toolbar to persist to topology.json.")
    );
  }

  async function removeFloorplan() {
    if (isReadOnly()) return;
    const fp = getFloorplanMeta();
    if (!fp || !fp.url) return;
    showFpMsg("", "");

    const oldUrl = String(fp.url).trim();
    if (oldUrl.startsWith("/api/images/")) {
      const filename = oldUrl.split("/").pop();
      if (filename && /^[a-zA-Z0-9._-]+$/.test(filename)) {
        try {
          const resp = await apiFetch("/api/images/delete", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ filename })
          });
          if (resp.status === 401 || resp.status === 403) {
            showFpMsg("err", window.LanMapI18n?.t?.("ui.adminPinRemoveFp", "Admin PIN required to remove floorplan.") || "Admin PIN required to remove floorplan.");
            return;
          }
        } catch {
          // Allow removing locally if server unreachable
        }
      }
    }

    pushUndo("Remove floorplan");
    const d = app?.getData?.();
    if (d?.meta) delete d.meta.floorplan;
    app?.saveData?.(true);
    renderFloorplan();
    syncFloorplanUi();
    showFpMsg("ok", window.LanMapI18n?.t?.("ui.fpRemovedOk", "✓ Floorplan overlay removed.") || "✓ Floorplan overlay removed.");
  }

  function bindFloorplanControls() {
    const upBtn = byId("btn-upload-floorplan");
    const fpInput = byId("floorplan-upload-input");
    if (upBtn && fpInput) {
      upBtn.addEventListener("click", () => {
        if (isReadOnly()) return;
        showFpMsg("", "");
        fpInput.value = "";
        fpInput.click();
      });
      fpInput.addEventListener("change", async (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        try {
          await handleFloorplanFile(file);
        } catch (err) {
          const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
          showFpMsg("err", `${t("ui.fpUploadFailed", "Floorplan upload failed:")} ${err?.message || err}`);
        } finally {
          fpInput.value = "";
        }
      });
    }

    const remBtn = byId("btn-remove-floorplan");
    if (remBtn) remBtn.addEventListener("click", removeFloorplan);

    const visEl = byId("set-fp-visible");
    if (visEl) {
      visEl.addEventListener("change", (e) => {
        if (isReadOnly()) return;
        const fp = getFloorplanMeta();
        if (!fp) return;
        pushUndo("Toggle floorplan visibility");
        fp.visible = Boolean(e.target.checked);
        app?.saveData?.(true);
        renderFloorplan();
        syncFloorplanUi();
      });
    }

    const armFpUndo = () => {
      if (!fpUndoArmed && getFloorplanMeta()?.url) {
        pushUndo("Adjust floorplan");
        fpUndoArmed = true;
      }
    };
    const commitFpUndo = () => {
      fpUndoArmed = false;
    };

    const opEl = byId("set-fp-opacity");
    if (opEl) {
      const onOp = () => {
        if (isReadOnly()) return;
        const fp = ensureFloorplanMeta();
        if (!fp) return;
        armFpUndo();
        const maxAttr = parseFloat(opEl.max || "1");
        const raw = parseFloat(opEl.value);
        if (!Number.isFinite(raw)) return;
        const norm = maxAttr > 1.5 ? raw / 100 : raw;
        fp.opacity = Math.max(0, Math.min(1, norm));
        app?.saveData?.(true);
        renderFloorplan();
      };
      opEl.addEventListener("pointerdown", armFpUndo);
      opEl.addEventListener("input", onOp);
      opEl.addEventListener("change", () => { onOp(); commitFpUndo(); });
    }

    const bindNumInput = (el, key, minVal, maxVal, fallback) => {
      if (!el) return;
      const onVal = () => {
        if (isReadOnly()) return;
        const fp = ensureFloorplanMeta();
        if (!fp) return;
        armFpUndo();
        const raw = parseFloat(el.value);
        if (!Number.isFinite(raw)) return;
        fp[key] = Math.max(minVal, Math.min(maxVal, raw));
        app?.saveData?.(true);
        renderFloorplan();
      };
      el.addEventListener("focus", armFpUndo);
      el.addEventListener("input", onVal);
      el.addEventListener("change", () => {
        if (!Number.isFinite(parseFloat(el.value))) el.value = String(fallback);
        onVal();
        commitFpUndo();
      });
    };

    bindNumInput(byId("set-fp-scale"), "scale", 0.05, 10, 1.0);
    bindNumInput(byId("set-fp-x"), "x", -10000, 10000, 0);
    bindNumInput(byId("set-fp-y"), "y", -10000, 10000, 0);

    const arrBtn = byId("btn-fp-arrange-fit");
    if (arrBtn) {
      arrBtn.addEventListener("click", () => {
        if (isReadOnly()) return;
        runAutoLayout("floorplan-rooms");
      });
    }
    const fitBtn = byId("btn-fp-fit-only");
    if (fitBtn) {
      fitBtn.addEventListener("click", () => {
        if (isReadOnly()) return;
        fitFloorplanToNodes();
      });
    }
    const resetFpBtn = byId("btn-fp-reset");
    if (resetFpBtn) {
      resetFpBtn.addEventListener("click", () => {
        if (isReadOnly()) return;
        resetFloorplanAndLayout();
      });
    }
  }

  // ==================== Feature 7: Camera Bookmarks ====================

  function loadBookmarks() {
    let custom = [];
    try {
      const raw = localStorage.getItem(BOOKMARKS_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) {
          custom = parsed.filter(
            (b) =>
              b &&
              b.custom === true &&
              typeof b.name === "string" &&
              b.view &&
              typeof b.view.x === "number" &&
              typeof b.view.y === "number" &&
              typeof b.view.scale === "number"
          );
        }
      }
    } catch {
      custom = [];
    }
    const nodes = app?.getData?.()?.nodes || [];
    const roomSet = [];
    const seenRooms = new Set();
    nodes.forEach((n) => {
      const rm = String(n?.room || "").trim();
      if (rm && rm.toLowerCase() !== "all" && !seenRooms.has(rm)) {
        seenRooms.add(rm);
        roomSet.push(rm);
      }
    });
    const dynamicPresets = [];
    const hasRack = nodes.length > 4 && nodes.some((n) => {
      const room = String(n?.room || "").toLowerCase();
      const text = `${n?.label || ""} ${n?.vendor || ""} ${n?.notes || ""}`;
      return room === "pi cluster" || /\b(?:rack|10g|10gbe|nas|cluster|lab)\b/i.test(text);
    });
    if (hasRack) {
      dynamicPresets.push({ id: "preset-rack", name: "Rack / 10G Lab", preset: "rack", custom: false });
    }
    const defaultSingleRooms = new Set(["network", "verkko", "nätverk", "netzwerk", "réseau", "síť", "rete", "sieć", "võrk", "tīkls", "tinklas"]);
    const showRooms = roomSet.length > 1 || (roomSet.length === 1 && !defaultSingleRooms.has(roomSet[0].toLowerCase()));
    if (showRooms) {
      roomSet.slice(0, 8).forEach((rm) => {
        const slug = rm.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "room";
        dynamicPresets.push({ id: `preset-room-${slug}`, name: rm, preset: "room", room: rm, custom: false });
      });
    }
    const merged = [...DEFAULT_BOOKMARKS.map((b) => Object.assign({}, b)), ...dynamicPresets, ...custom];
    try {
      if (!localStorage.getItem(BOOKMARKS_KEY)) {
        localStorage.setItem(BOOKMARKS_KEY, JSON.stringify(merged));
      }
    } catch {
      // Ignore restricted storage
    }
    return merged;
  }

  function saveBookmarksList(list) {
    try {
      localStorage.setItem(BOOKMARKS_KEY, JSON.stringify(list));
    } catch {
      // Ignore restricted storage
    }
  }

  function zoomToNodes(nodes, emptyMsg) {
    if (!nodes || !nodes.length) {
      app?.flashBanner?.(emptyMsg || (window.LanMapI18n?.t?.("ui.noMatchingBmDevs", "No matching devices for this camera bookmark") || "No matching devices for this camera bookmark"), 3500);
      return;
    }
    const wrap = app?.getCanvasWrap?.() || byId("canvas-wrap");
    if (!wrap) return;
    const rect = wrap.getBoundingClientRect();
    if (!(rect.width > 0 && rect.height > 0)) return;
    const size = app?.getCardSize?.() || { w: 158, h: 56 };
    const cw = size.w ?? size.width ?? 158;
    const ch = size.h ?? size.height ?? 56;
    const padX = cw / 2 + 56;
    const padY = ch / 2 + 56;
    const xs = nodes.map((n) => Number(n.x) || 0);
    const ys = nodes.map((n) => Number(n.y) || 0);
    const minX = Math.min(...xs) - padX;
    const maxX = Math.max(...xs) + padX;
    const minY = Math.min(...ys) - padY;
    const maxY = Math.max(...ys) + padY;
    const spanX = Math.max(140, maxX - minX);
    const spanY = Math.max(140, maxY - minY);
    const scale = Math.min(1.35, Math.max(0.32, Math.min(rect.width / spanX, rect.height / spanY)));
    const x = (rect.width - spanX * scale) / 2 - minX * scale;
    const y = (rect.height - spanY * scale) / 2 - minY * scale;
    app?.setView?.({ x, y, scale });
    app?.applyTransform?.();
    window.LanMapViz?.renderMinimap?.();
  }

  function activateBookmark(bm) {
    if (!bm) return;
    activeBookmarkId = bm.id;
    const nodes = app?.getData?.()?.nodes || [];

    if (bm.preset === "full") {
      app?.setIsolatedCustomIds?.(null, { skipFit: true });
      app?.setRoomFilter?.("all");
      app?.fitView?.();
    } else if (bm.preset === "rack") {
      const rackNodes = nodes.filter((n) => {
        const room = String(n.room || "").toLowerCase();
        const text = `${n.label || ""} ${n.vendor || ""} ${n.notes || ""}`;
        return room === "pi cluster" || /\b(?:rack|10g|10gbe|nas|cluster|lab)\b/i.test(text);
      });
      if (app?.getIsolateRoom?.() && rackNodes.length) {
        app?.setRoomFilter?.("all");
        app?.setIsolatedCustomIds?.(rackNodes.map((n) => n.id), { skipFit: true });
      } else {
        app?.setIsolatedCustomIds?.(null, { skipFit: true });
      }
      zoomToNodes(rackNodes, window.LanMapI18n?.t?.("ui.noRackDevs", "No Rack / 10G Lab devices found") || "No Rack / 10G Lab devices found");
    } else if (bm.preset === "room" && bm.room) {
      const target = bm.room.toLowerCase();
      const roomNodes = nodes.filter((n) => {
        const r = String(n.room || "").trim().toLowerCase();
        return r === target || r.startsWith(target + " ");
      });
      app?.setIsolatedCustomIds?.(null, { skipFit: true });
      app?.setRoomFilter?.(bm.room);
      zoomToNodes(roomNodes, (window.LanMapI18n?.t?.("ui.noDevsInRoom", 'No devices found in "{room}"') || 'No devices found in "{room}"').replace("{room}", bm.room));
    } else if (bm.view) {
      app?.setIsolatedCustomIds?.(null, { skipFit: true });
      app?.setView?.(bm.view);
      app?.applyTransform?.();
      window.LanMapViz?.renderMinimap?.();
    }
    renderBookmarks();
  }

  function renderBookmarks() {
    const bar = byId("bookmarks-bar");
    if (!bar) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const list = loadBookmarks();
    const isIsolated = Boolean(app?.getIsolateRoom?.());
    const pillsHtml = list.map((bm) => {
      const activeCls = bm.id === activeBookmarkId ? " active" : "";
      const delHtml = bm.custom
        ? `<span class="bm-del" data-bm-del="${esc(bm.id)}" title="${esc(t("ui.removeBookmarkTitle", "Remove bookmark"))}">×</span>`
        : "";
      const label = (!bm.custom && bm.name === "Full Map") ? t("ui.bmFullMap", bm.name) : bm.name;
      return `<button type="button" class="bookmark-pill${activeCls}" data-bm-id="${esc(bm.id)}">${esc(label)}${delHtml}</button>`;
    }).join("");
    const isZigbeeMap = app?.getProtocolSubMap?.() === "zigbee";
    const isoLabel = isIsolated ? t("ui.onlyRoomOn", "🎯 Room Only: ON") : t("ui.onlyRoom", "🎯 Only Room");
    const zbLabel = t("ui.zigbeeMap", "📡 IoT Map");
    const saveViewLabel = t("ui.saveView", "+ Save View");
    const isoPillHtml = `<button type="button" class="bookmark-pill isolate-pill${isIsolated ? " active" : ""}" id="btn-bm-isolate" title="${esc(t("ui.onlyRoomTitle", "Only show devices in the selected room / view"))}">${esc(isoLabel)}</button>`;
    const zbPillHtml = `<button type="button" class="bookmark-pill${isZigbeeMap ? " active" : ""}" id="btn-bm-zigbee" title="${esc(t("ui.zigbeeMapTitle", "Open IoT Devices Sub-Map"))}">${esc(zbLabel)}</button>`;
    bar.innerHTML = `${pillsHtml}${zbPillHtml}${isoPillHtml}<button type="button" class="bookmark-pill add-bm" id="btn-save-bookmark" title="${esc(t("ui.saveViewTitle", "Save current camera pan & zoom"))}">${esc(saveViewLabel)}</button>`;
  }

  // ==================== Auto-Layout Engine (Tree & Room Grid) ====================

  function snap10(v) {
    return Math.round(v / 10) * 10;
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

  function layoutHierarchicalTree(nodes, links) {
    let showZbInline = false;
    try { showZbInline = localStorage.getItem("lanmap_show_zigbee_inline_v1") === "true"; } catch {}
    const hideZb = Boolean(window.LanMapDirigera?.isZigbeeHidden?.()) || !showZbInline;
    const isZbChild = (n) => (typeof app?.isZigbeeChildNode === "function") ? app.isZigbeeChildNode(n) : Boolean(n?.zigbee || n?.matter);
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

    const { aspect } = getViewportMetrics();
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
    const groups = new Map();
    for (const n of nodes) {
      const r = String(n.room || "").trim() || "Unassigned";
      if (!groups.has(r)) groups.set(r, []);
      groups.get(r).push(n);
    }

    const roomRank = (name) => {
      if (name === "Unassigned") return 9999;
      const idx = ROOM_LAYOUT_ORDER.indexOf(name);
      return idx >= 0 ? idx : 500;
    };

    const sortedRooms = [...groups.entries()].sort(([ra, la], [rb, lb]) => {
      const diff = roomRank(ra) - roomRank(rb);
      if (diff !== 0) return diff;
      if (lb.length !== la.length) return lb.length - la.length;
      return ra.localeCompare(rb);
    });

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

  function getFloorplanNaturalSize(fp) {
    const displayUrl = fp?.url ? resolveSafeFloorplanDisplayUrl(fp.url) : "";
    const cached = displayUrl ? naturalDimCache.get(displayUrl) : null;
    const w = Number(fp?.width) > 0 ? Number(fp.width) : (cached?.w || 986);
    const h = Number(fp?.height) > 0 ? Number(fp.height) : (cached?.h || 1176);
    return { w, h };
  }

  function fitFloorplanToNodes() {
    if (isReadOnly()) return;
    const d = app?.getData?.();
    const fp = getFloorplanMeta();
    if (!d || !fp || !fp.url) {
      app?.flashBanner?.(window.LanMapI18n?.t?.("ui.uploadFpBeforeScale", "Upload a floorplan first before scaling it to fit.") || "Upload a floorplan first before scaling it to fit.", 3500);
      return;
    }
    const nodes = d.nodes || [];
    if (!nodes.length) return;
    if (!preFloorplanSnapshot) preFloorplanSnapshot = serializeTopology(d);
    pushUndo("Scale floorplan to fit");
    const { w: natW, h: natH } = getFloorplanNaturalSize(fp);
    const xs = nodes.map((n) => Number(n.x) || 0);
    const ys = nodes.map((n) => Number(n.y) || 0);
    const minX = Math.min(...xs) - 120;
    const maxX = Math.max(...xs) + 120;
    const minY = Math.min(...ys) - 80;
    const maxY = Math.max(...ys) + 80;
    const spanW = Math.max(400, maxX - minX);
    const spanH = Math.max(400, maxY - minY);
    const scale = Math.round(Math.max(0.2, Math.min(8, Math.max(spanW / natW, spanH / natH))) * 20) / 20;
    fp.scale = scale;
    fp.x = Math.round((minX + spanW / 2 - (natW * scale) / 2) / 10) * 10;
    fp.y = Math.round((minY + spanH / 2 - (natH * scale) / 2) / 10) * 10;
    fp.visible = true;

    syncFloorplanUi();
    renderFloorplan();
    app?.saveData?.(true);
    app?.fitView?.();
    app?.flashBanner?.(`📐 Scaled floorplan to fit nodes (scale ${scale}×, Ctrl+Z to undo)`, 4500);
  }

  function layoutFloorplanRooms(nodes, fp) {
    const { w: natW, h: natH } = getFloorplanNaturalSize(fp);
    // Floorplan room boxes in native 986x1176 SVG coordinate space
    const FP_ROOMS = {
      "Kids Room":      { x: 64,  y: 162, w: 236, h: 324 },
      "Office":         { x: 320, y: 162, w: 238, h: 382 },
      "Balcony":        { x: 576, y: 152, w: 326, h: 146 },
      "Living Room":    { x: 576, y: 318, w: 326, h: 434 },
      "Hallway":        { x: 176, y: 566, w: 380, h: 158 },
      "Kitchen":        { x: 176, y: 888, w: 380, h: 232 },
      "Master Bedroom": { x: 576, y: 774, w: 326, h: 344 }
    };

    const normalizeRoom = (n) => {
      const r = String(n.room || "").trim();
      if (r === "Living Room (Desk)") return "Living Room";
      if (FP_ROOMS[r]) return r;
      if (n.category === "wan" || n.category === "modem") return "__wan";
      if (r === "Pi Cluster") return "__rack";
      if (r === "Outdoor" || r === "Front Yard") return "__outdoor";
      if (r === "Mobile") return "__mobile";
      return "__other";
    };

    const groups = new Map();
    for (const n of nodes) {
      const key = normalizeRoom(n);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(n);
    }

    const CELL_W = 172;
    const CELL_H = 74;
    // Pick floorplan scale large enough so every mapped room holds all its nodes cleanly
    let reqScale = 2.4;
    for (const [rName, box] of Object.entries(FP_ROOMS)) {
      const list = groups.get(rName) || [];
      if (!list.length) continue;
      const ratio = box.w / Math.max(1, box.h);
      const cols = Math.max(1, Math.min(list.length, Math.round(Math.sqrt(list.length * ratio))));
      const rows = Math.ceil(list.length / cols);
      const needW = cols * CELL_W + 40;
      const needH = rows * CELL_H + 56;
      reqScale = Math.max(reqScale, needW / box.w, needH / box.h);
    }
    const fpScale = Math.round(Math.min(5.0, reqScale) * 20) / 20;
    const fpX = 240;
    const fpY = 120;

    fp.scale = fpScale;
    fp.x = fpX;
    fp.y = fpY;
    fp.visible = true;

    const sortGroup = (list) => list.sort((a, b) => {
      const ca = CAT_LAYOUT_ORDER[a.category] ?? 99;
      const cb = CAT_LAYOUT_ORDER[b.category] ?? 99;
      if (ca !== cb) return ca - cb;
      return String(a.label || "").localeCompare(String(b.label || ""));
    });

    for (const [rName, box] of Object.entries(FP_ROOMS)) {
      const list = groups.get(rName) || [];
      if (!list.length) continue;
      sortGroup(list);
      const bx = fpX + box.x * fpScale;
      const by = fpY + box.y * fpScale;
      const bw = box.w * fpScale;
      const bh = box.h * fpScale;
      const maxCols = Math.max(1, Math.floor((bw - 24) / CELL_W));
      const cols = Math.min(list.length, maxCols);
      const rows = Math.ceil(list.length / cols);
      const gridW = cols * CELL_W;
      const gridH = rows * CELL_H;
      const startX = bx + Math.max(12, (bw - gridW) / 2);
      const startY = by + Math.max(24, (bh - gridH) / 2);
      list.forEach((n, idx) => {
        const col = idx % cols;
        const row = Math.floor(idx / cols);
        n.x = snap10(startX + col * CELL_W + CELL_W / 2);
        n.y = snap10(startY + row * CELL_H + CELL_H / 2);
      });
    }

    // Place external groups cleanly around the apartment perimeter
    const fpRight = fpX + natW * fpScale;
    const fpBottom = fpY + natH * fpScale;

    const wanNodes = groups.get("__wan") || [];
    if (wanNodes.length) {
      sortGroup(wanNodes);
      wanNodes.forEach((n, idx) => {
        n.x = snap10(fpX + (natW * fpScale) * 0.72);
        n.y = snap10(fpY - 110 + idx * 80);
      });
    }

    const rackNodes = groups.get("__rack") || [];
    if (rackNodes.length) {
      sortGroup(rackNodes);
      const cols = Math.min(2, rackNodes.length);
      rackNodes.forEach((n, idx) => {
        const col = idx % cols;
        const row = Math.floor(idx / cols);
        n.x = snap10(fpX - 240 - col * 185);
        n.y = snap10(fpY + 280 + row * 86);
      });
    }

    const outNodes = groups.get("__outdoor") || [];
    if (outNodes.length) {
      sortGroup(outNodes);
      outNodes.forEach((n, idx) => {
        n.x = snap10(fpRight + 130);
        n.y = snap10(fpY + 260 + idx * 95);
      });
    }

    const bottomExtra = [...(groups.get("__mobile") || []), ...(groups.get("__other") || [])];
    if (bottomExtra.length) {
      sortGroup(bottomExtra);
      const cols = Math.min(6, bottomExtra.length);
      bottomExtra.forEach((n, idx) => {
        const col = idx % cols;
        const row = Math.floor(idx / cols);
        n.x = snap10(fpX + 180 + col * 185);
        n.y = snap10(fpBottom + 110 + row * 90);
      });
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

  function runAutoLayout(mode) {
    if (isReadOnly()) return;
    const d = app?.getData?.();
    if (!d || !Array.isArray(d.nodes) || !d.nodes.length) return;
    const layoutMode = (mode === "room-grid" || mode === "floorplan-rooms" || mode === "star") ? mode : "tree";

    if (layoutMode === "floorplan-rooms") {
      const fp = ensureFloorplanMeta();
      if (!fp || !fp.url) {
        app?.flashBanner?.(window.LanMapI18n?.t?.("ui.uploadFpBeforeArrange", "Upload a floorplan first to use Arrange Rooms + Fit Floorplan.") || "Upload a floorplan first to use Arrange Rooms + Fit Floorplan.", 4000);
        return;
      }
      if (!preFloorplanSnapshot) preFloorplanSnapshot = serializeTopology(d);
      pushUndo("Auto-arrange rooms & fit floorplan");
      layoutFloorplanRooms(d.nodes, fp);
      syncFloorplanUi();
    } else {
      if (!preFloorplanSnapshot) preFloorplanSnapshot = serializeTopology(d);
      pushUndo(`Auto-layout (${layoutMode})`);
      if (layoutMode === "tree") {
        layoutHierarchicalTree(d.nodes, d.links || []);
      } else if (layoutMode === "star") {
        layoutStarRadial(d.nodes, d.links || []);
      } else {
        layoutRoomGrid(d.nodes);
      }
    }
    activeAutoLayoutMode = (layoutMode === "tree" || layoutMode === "room-grid" || layoutMode === "star") ? layoutMode : null;
    const vm = getViewportMetrics();
    lastAutoLayoutVw = vm.vw;
    lastAutoLayoutVh = vm.vh;

    app?.saveData?.(true);
    app?.render?.();
    app?.fitView?.();
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const starMsg = t("ui.starLayoutBanner", "⭐ Applied Star / Radial layout (Ctrl+Z to undo)");
    app?.flashBanner?.(
      layoutMode === "tree"
        ? t("ui.treeLayoutBanner", "🌳 Applied Hierarchy Tree layout (Ctrl+Z to undo)")
        : (layoutMode === "star"
            ? starMsg
            : (layoutMode === "floorplan-rooms"
                ? t("ui.fpRoomsLayoutBanner", "📐 Arranged rooms inside floorplan & scaled to {s}× (Ctrl+Z to undo)").replace("{s}", String(getFloorplanMeta()?.scale || 1))
                : t("ui.roomGridLayoutBanner", "🏠 Applied Room Grid layout (Ctrl+Z to undo)"))),
      5000
    );
  }

  function relayoutForViewport() {
    if (isReadOnly() || !activeAutoLayoutMode) return false;
    const mapView = byId("map-view");
    if (mapView && mapView.classList.contains("hidden")) return false;
    const d = app?.getData?.();
    if (!d || !Array.isArray(d.nodes) || !d.nodes.length) return false;
    const { vw, vh, aspect } = getViewportMetrics();
    const prevAspect = lastAutoLayoutVw / Math.max(1, lastAutoLayoutVh || 1);
    if (Math.abs(vw - lastAutoLayoutVw) < 60 && Math.abs(aspect - prevAspect) < 0.15) return false;
    lastAutoLayoutVw = vw;
    lastAutoLayoutVh = vh;
    if (activeAutoLayoutMode === "tree") {
      layoutHierarchicalTree(d.nodes, d.links || []);
    } else if (activeAutoLayoutMode === "star") {
      layoutStarRadial(d.nodes, d.links || []);
    } else if (activeAutoLayoutMode === "room-grid") {
      layoutRoomGrid(d.nodes);
    } else {
      return false;
    }
    app?.saveData?.(true);
    app?.render?.();
    return true;
  }

  function restoreDefaultLayoutAndFloorplan(hideFloorplan = true) {
    if (isReadOnly()) return;
    activeAutoLayoutMode = null;
    if (preFloorplanSnapshot) {
      const snap = preFloorplanSnapshot;
      preFloorplanSnapshot = null;
      pushUndo("Restore default view");
      applySnapshot({ json: snap, reason: "Restore default view" });
    }
    const fp = getFloorplanMeta();
    if (hideFloorplan && fp && fp.visible) {
      fp.visible = false;
      syncFloorplanUi();
      renderFloorplan();
      app?.saveData?.(true);
      app?.render?.();
    }
  }

  function resetFloorplanAndLayout() {
    if (isReadOnly()) return;
    activeAutoLayoutMode = null;
    const d = app?.getData?.();
    if (!d) return;
    pushUndo("Reset floorplan & layout");
    if (preFloorplanSnapshot) {
      const snap = preFloorplanSnapshot;
      preFloorplanSnapshot = null;
      applySnapshot({ json: snap, reason: "Reset floorplan & layout" });
      app?.flashBanner?.(window.LanMapI18n?.t?.("ui.restoredPreArrange", "↺ Restored pre-arrange node positions & floorplan scale") || "↺ Restored pre-arrange node positions & floorplan scale", 4500);
      return;
    }
    const fp = getFloorplanMeta();
    if (!fp || !fp.url) return;
    fp.scale = 1.25;
    fp.x = 280;
    fp.y = 20;
    fp.opacity = 0.34;
    fp.visible = true;
    syncFloorplanUi();
    renderFloorplan();
    app?.saveData?.(true);
    app?.fitView?.();
    app?.flashBanner?.(window.LanMapI18n?.t?.("ui.resetFpDefaults", "↺ Reset floorplan alignment & scale to defaults") || "↺ Reset floorplan alignment & scale to defaults", 4000);
  }

  // ==================== Lifecycle & Event Binding ====================

  function bindGlobalEvents() {
    window.addEventListener("resize", () => {
      if (!activeAutoLayoutMode) return;
      clearTimeout(resizeRelayoutTimer);
      resizeRelayoutTimer = setTimeout(() => {
        if (relayoutForViewport()) {
          app?.fitView?.();
        }
      }, 220);
    });

    const undoBtn = byId("btn-undo");
    if (undoBtn) undoBtn.addEventListener("click", () => undo());

    const redoBtn = byId("btn-redo");
    if (redoBtn) redoBtn.addEventListener("click", () => redo());

    const boxBtn = byId("btn-box-select");
    if (boxBtn) {
      boxBtn.addEventListener("click", () => {
        if (isReadOnly()) return;
        setBoxSelectMode();
      });
    }

    const msBar = byId("multi-select-bar");
    if (msBar) {
      msBar.addEventListener("click", (e) => {
        const btn = e.target.closest("[data-ms-act]");
        if (!btn) return;
        const act = btn.dataset.msAct;
        if (act === "clear") clearMultiSelection();
        else alignMultiSelected(act);
      });
    }

    const layoutSel = byId("viz-layout");
    if (layoutSel) {
      layoutSel.addEventListener("change", (e) => {
        const mode = e.target.value;
        e.target.value = "";
        if (mode === "tree" || mode === "room-grid" || mode === "floorplan-rooms" || mode === "star") {
          runAutoLayout(mode);
        }
      });
    }
    byId("btn-restore-layout")?.addEventListener("click", () => resetFloorplanAndLayout());

    const bmBar = byId("bookmarks-bar");
    if (bmBar) {
      bmBar.addEventListener("click", (e) => {
        const zbBtn = e.target.closest("#btn-bm-zigbee");
        if (zbBtn) {
          e.stopPropagation();
          const cur = app?.getProtocolSubMap?.();
          app?.setProtocolSubMap?.(cur === "zigbee" ? null : "zigbee");
          renderBookmarks();
          return;
        }
        const isoBtn = e.target.closest("#btn-bm-isolate");
        if (isoBtn) {
          e.stopPropagation();
          app?.setIsolateRoom?.(!app?.getIsolateRoom?.());
          return;
        }
        const delEl = e.target.closest("[data-bm-del]");
        if (delEl) {
          e.stopPropagation();
          const delId = delEl.dataset.bmDel;
          const next = loadBookmarks().filter((b) => !(b.custom && b.id === delId));
          saveBookmarksList(next);
          if (activeBookmarkId === delId) activeBookmarkId = "preset-full";
          renderBookmarks();
          return;
        }
        const saveBtn = e.target.closest("#btn-save-bookmark");
        if (saveBtn) {
          const list = loadBookmarks();
          const customCount = list.filter((b) => b.custom).length;
          const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
          const name = (prompt(t("ui.bmPromptName", "Camera bookmark name:"), t("ui.bmDefaultView", "View {n}").replace("{n}", String(customCount + 1))) || "").trim().slice(0, 32);
          if (!name) return;
          const v = app?.getView?.() || { x: 40, y: 20, scale: 0.72 };
          const bm = {
            id: "bm-" + Date.now(),
            name,
            custom: true,
            view: {
              x: Math.round((Number(v.x) || 0) * 10) / 10,
              y: Math.round((Number(v.y) || 0) * 10) / 10,
              scale: Math.round((Number(v.scale) || 1) * 1000) / 1000
            }
          };
          list.push(bm);
          saveBookmarksList(list);
          activeBookmarkId = bm.id;
          renderBookmarks();
          app?.flashBanner?.(t("ui.bmSavedBanner", '🔖 Saved camera view "{name}"').replace("{name}", name), 3000);
          return;
        }
        const pill = e.target.closest("[data-bm-id]");
        if (pill) {
          const bm = loadBookmarks().find((b) => b.id === pill.dataset.bmId);
          if (bm) activateBookmark(bm);
        }
      });
    }

    const photoInput = byId("photo-upload-input");
    if (photoInput) {
      photoInput.addEventListener("change", async (e) => {
        const file = e.target.files?.[0];
        const targetId = pendingPhotoNodeId;
        pendingPhotoNodeId = null;
        if (!file || !targetId) return;
        try {
          await handleDevicePhotoFile(file, targetId);
        } catch (err) {
          const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
          app?.flashBanner?.(`${t("ui.photoUploadFailed", "⚠ Photo upload failed:")} ${err?.message || err}`, 6000);
        } finally {
          photoInput.value = "";
        }
      });
    }

    const lbClose = byId("btn-close-lightbox");
    if (lbClose) lbClose.addEventListener("click", closeLightbox);
    const lbEl = byId("photo-lightbox");
    if (lbEl) {
      lbEl.addEventListener("click", (e) => {
        if (e.target === lbEl) closeLightbox();
      });
    }

    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        const lb = byId("photo-lightbox");
        if (lb && lb.classList.contains("open")) {
          closeLightbox();
          return;
        }
        if (boxSelectMode && !document.querySelector(".modal-backdrop.open")) {
          setBoxSelectMode(false);
        }
        return;
      }

      const tag = e.target?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || e.target?.isContentEditable) {
        return;
      }
      if (document.querySelector(".modal-backdrop.open")) return;
      if (isReadOnly()) return;

      if ((e.ctrlKey || e.metaKey) && !e.altKey) {
        const k = String(e.key || "").toLowerCase();
        if (k === "z") {
          e.preventDefault();
          if (e.shiftKey) redo();
          else undo();
        } else if (k === "y" && !e.shiftKey) {
          e.preventDefault();
          redo();
        }
      }
    });

    bindBoxSelectionEvents();
    bindFloorplanControls();
  }

  function onTabChanged(tab) {
    if (tab === "map") {
      if (app?.getSelected?.() && multiSelectedIds.size > 0) {
        clearMultiSelection();
      }
      renderFloorplan();
      renderBookmarks();
      renderMultiSelectBar();
    } else if (tab === "settings") {
      syncFloorplanUi();
    }
  }

  function onDataLoaded() {
    const nodeIds = new Set((app?.getData?.()?.nodes || []).map((n) => n.id));
    for (const id of [...multiSelectedIds]) {
      if (!nodeIds.has(id)) multiSelectedIds.delete(id);
    }
    renderFloorplan();
    renderBookmarks();
    renderMultiSelectBar();
    syncFloorplanUi();
    updateUndoButtons();
  }

  function init(appBridge) {
    app = appBridge;
    if (!initialized) {
      initialized = true;
      bindGlobalEvents();
    }
    onDataLoaded();
  }

  window.LanMapMedia = {
    init,
    pushUndo,
    undo,
    redo,
    canUndo,
    canRedo,
    getSelectedIds,
    clearSelection: clearMultiSelection,
    isBoxSelecting,
    renderFloorplan,
    renderBookmarks,
    renderInspectorPhotoHtml,
    bindInspectorPhoto,
    openLightbox,
    runAutoLayout,
    relayoutForViewport,
    restoreDefaultLayoutAndFloorplan,
    fitFloorplanToNodes,
    onTabChanged,
    onDataLoaded
  };
})();
