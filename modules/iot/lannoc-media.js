/* Z9 Control Center — Pictures for the map: checks their addresses, makes them smaller and sends them to the server. */
(() => {
  "use strict";

  const { t, authHeaders, fetchOk } = window.LanMapCore;
  const SVG_NS = "http://www.w3.org/2000/svg";
  const apiBase = () => window.LanMapApp?.apiBase?.() || "";

  // The address of a device photo as the page may show it, "" for anything that is no picture.
  function photoUrl(url) {
    const s = typeof url === "string" ? url.trim() : "";
    if (!s || s.includes("..")) return "";
    if (/^\/api\/images\/[a-zA-Z0-9._-]+$/.test(s)) return apiBase() + s;
    const base = apiBase();
    if (base && s.startsWith(`${base}/api/images/`) && /^[a-zA-Z0-9._-]+$/.test(s.slice(`${base}/api/images/`.length))) return s;
    return /^data:image\/(?:jpeg|png|webp|gif);base64,[A-Za-z0-9+/=\s]+$/i.test(s) ? s : "";
  }

  // The same for a floor plan, which may also be an SVG drawing.
  function planUrl(url) {
    const s = typeof url === "string" ? url.trim() : "";
    return photoUrl(s) || (/^data:image\/svg\+xml;base64,[A-Za-z0-9+/=\s]+$/i.test(s) ? s : "");
  }

  function resizeImageFile(file, maxDim, mime, quality) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error(t("couldNotReadImg", "Could not read image file")));
      reader.onload = () => {
        const img = new Image();
        img.onerror = () => reject(new Error(t("unsupportedCorruptImg", "Unsupported or corrupt image file")));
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
    const doc = new DOMParser().parseFromString(svgText, "image/svg+xml");
    if (doc.querySelector("parsererror")) {
      throw new Error(t("invalidSvgFile", "Invalid SVG file"));
    }
    const root = doc.documentElement;
    if (!root || root.tagName.toLowerCase() !== "svg") {
      throw new Error(t("missingSvgRoot", "Uploaded file does not have an <svg> root element"));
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

  // Saves a picture on the server. Only when the server cannot be reached, the map itself keeps a smaller copy, made by small().
  async function upload(dataUrl, prefix, small) {
    try {
      const res = await fetchOk("/api/images", { method: "POST", headers: authHeaders(), body: JSON.stringify({ dataUrl, prefix }) });
      if (!planUrl(res.url)) throw new Error(t("unsafeServerImgUrl", "Server returned an unsafe image URL"));
      return { url: res.url, offline: false };
    } catch (e) {
      if (e.status === 401 || e.status === 403) throw new Error(t("adminPinUploadImgErr", "Admin PIN required to upload images"));
      if (!(e instanceof TypeError)) throw e;  // the server answered: it did not want the picture or could not store it
      const kept = await small();
      return { url: kept.dataUrl, offline: true, width: kept.width, height: kept.height };
    }
  }

  // A picture takes a while to send. The map may be another one by then, and must not get it.
  function sameMap() {
    const network = () => window.LanMapApp?.getData?.()?.meta?.workspaceId || "";
    const before = network();
    return () => {
      if (network() !== before || window.LanMapApp?.isReadOnly?.()) throw new Error(t("mapChangedUpload", "The map has changed in the meantime. Please choose the picture again."));
    };
  }

  window.LanMapImages = { photoUrl, planUrl, resize: resizeImageFile, cleanSvg: sanitizeFloorplanSvg, upload, sameMap };
})();

/* Z9 Control Center — The photo of a device: in the panel, as a large picture, upload and removal. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { photoUrl, resize, upload, sameMap } = window.LanMapImages;
  const byId = (id) => document.getElementById(id);
  const app = () => window.LanMapApp;
  let photoFor = null;
  let sending = false;

  function openLightbox(url, title, sub) {
    const lb = byId("photo-lightbox");
    const img = byId("lightbox-img");
    const safe = photoUrl(url);
    if (!lb || !img || !safe) {
      if (url && !safe) app()?.flashBanner?.(t("blockedUnsafeImg", "⚠ Blocked unsafe or invalid image URL"), 4000);
      return;
    }
    const name = title || t("hardwarePhotoLabel", "Hardware Photo");
    img.src = safe;
    img.alt = name;
    if (byId("lightbox-title")) byId("lightbox-title").textContent = name;
    if (byId("lightbox-sub")) byId("lightbox-sub").textContent = sub || "";
    lb.classList.remove("hidden");
    lb.classList.add("open");
  }

  function closeLightbox() {
    byId("photo-lightbox")?.classList.remove("open");
    byId("lightbox-img")?.removeAttribute("src");
  }

  function photoHtml(node) {
    if (!node) return "";
    const label = t("hardwarePhotoLabel", "Hardware Photo");
    const uploadBtn = `<button type="button" class="btn xs admin-only" id="btn-upload-photo" ${sending ? "disabled" : ""}>${esc(t("uploadPhotoBtn", "📷 Upload Photo"))}</button>`;
    const url = photoUrl(node.photo);
    if (url) {
      return `
        <div class="field">
          <label>${esc(label)}</label>
          <div class="photo-thumb" id="insp-photo-thumb" role="button" tabindex="0" title="${esc(t("clickZoomPhoto", "Click to zoom hardware photo"))}">
            <img src="${esc(url)}" alt="${esc(node.label || label)}" />
            <span class="photo-thumb-cap">${esc(t("clickToZoom", "🔍 Click to zoom"))}</span>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px">
            ${uploadBtn}
            <button type="button" class="btn xs danger admin-only" id="btn-remove-photo">${esc(t("removeBtn", "🗑 Remove"))}</button>
          </div>
        </div>
      `;
    }
    return `
      <div class="field admin-only">
        <label>${esc(label)}</label>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          ${uploadBtn}
          <span class="hint" style="font-size:10.5px">${esc(t("photoFormatsHint", "PNG, JPG, WebP, GIF (max 1200px)"))}</span>
        </div>
      </div>
    `;
  }

  function changed() {
    app().saveData();
    app().render();
    app().renderInspector();
  }

  function bindPhoto(container, node) {
    if (!container || !node) return;
    container.querySelector("#btn-upload-photo")?.addEventListener("click", () => {
      const inp = byId("photo-upload-input");
      if (app().isReadOnly() || sending || !inp) return;
      photoFor = node.id;
      inp.value = "";
      inp.click();
    });

    const thumb = container.querySelector("#insp-photo-thumb");
    const open = () => openLightbox(node.photo, node.label, [node.vendor, (node.ips || []).join(", "), node.room].filter(Boolean).join(" · "));
    thumb?.addEventListener("click", open);
    thumb?.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      e.preventDefault();
      open();
    });

    container.querySelector("#btn-remove-photo")?.addEventListener("click", () => {
      const now = app().getNode(node.id);
      if (app().isReadOnly() || !now) return;
      // The file stays on the server: undo, an unsaved page and the map's backups still point to it.
      window.LanMapUndo.push(t("hardwarePhotoLabel", "Hardware Photo"));
      delete now.photo;
      changed();
      app().flashBanner(t("photoRemovedBanner", "🗑 Hardware photo removed"), 3500);
    });
  }

  async function addPhoto(file, nodeId) {
    const node = app()?.getNode?.(nodeId);
    if (!node) return;
    if (!/^image\/(png|jpeg|jpg|webp|gif)$/i.test(file.type || "") && !/\.(png|jpe?g|webp|gif)$/i.test(file.name || "")) {
      throw new Error(t("unsupportedPhotoFmt", "Unsupported image format. Choose PNG, JPG, WebP, or GIF."));
    }
    if (file.size > 15 * 1024 * 1024) throw new Error(t("photoTooLarge", "Photo file is too large (max 15 MB before resize)."));

    const checkMap = sameMap();
    const picture = await resize(file, 1200, "image/jpeg", 0.85);
    const name = String(node.id).replace(/[^a-z0-9_-]/gi, "").slice(0, 16);
    const { url, offline } = await upload(picture.dataUrl, `dev-${name}`, () => resize(file, 600, "image/jpeg", 0.8));
    checkMap();
    const now = app().getNode(nodeId);  // the map may have been loaded again while the picture was on its way
    if (!now) throw new Error(t("mapChangedUpload", "The map has changed in the meantime. Please choose the picture again."));

    window.LanMapUndo.push(t("hardwarePhotoLabel", "Hardware Photo"));
    now.photo = url;
    changed();
    app().flashBanner((offline
      ? t("photoSavedOffline", '📷 Saved photo locally for "{name}" (offline mode) — click 💾 Save * when server is back')
      : t("photoUploadedOk", '📷 Uploaded photo for "{name}" — click 💾 Save * to persist to topology.json')
    ).replace("{name}", now.label), 5500);
  }

  byId("photo-upload-input")?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    const nodeId = photoFor;
    photoFor = null;
    if (!file || !nodeId || sending) return;
    const button = (off) => { const b = byId("btn-upload-photo"); if (b) b.disabled = off; };
    sending = true;
    button(true);
    try {
      await addPhoto(file, nodeId);
    } catch (err) {
      app()?.flashBanner?.(`${t("photoUploadFailed", "⚠ Photo upload failed:")} ${err?.message || err}`, 6000);
    } finally {
      sending = false;
      button(false);
      e.target.value = "";
    }
  });

  byId("btn-close-lightbox")?.addEventListener("click", closeLightbox);
  byId("photo-lightbox")?.addEventListener("click", (e) => { if (e.target === e.currentTarget) closeLightbox(); });
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !byId("photo-lightbox")?.classList.contains("open")) return;
    e.stopImmediatePropagation();
    closeLightbox();
  }, true);

  window.LanMapDevicePhoto = { html: photoHtml, bind: bindPhoto, open: openLightbox };
})();

/* Z9 Control Center — Undo and redo for changes on the map. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);
  const app = () => window.LanMapApp;
  const MAX_STEPS = 35;
  // Written by the server and the scans. A step back must not bring back old values of these.
  const SERVER_META = ["version", "pgVersion", "workspaceId", "scannedAt", "router"];
  const LIVE = ["online", "lastSeen", "pingMs", "wifi", "metrics"];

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

/* Z9 Control Center — The floor plan behind the map: which one is shown, and drawing it. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const { planUrl } = window.LanMapImages;
  const SVG_NS = "http://www.w3.org/2000/svg";
  const XLINK_NS = "http://www.w3.org/1999/xlink";
  const app = () => window.LanMapApp;
  const sizes = new Map();  // pictures without a saved size: what the browser measured

  // A floor has its own plan (key: its name). The key "" is the plan for all floors.
  function planOf(key) {
    const meta = app()?.getData?.()?.meta;
    const plan = key ? meta?.floorplans?.[key] : meta?.floorplan;
    return plan && typeof plan === "object" ? plan : null;
  }

  // The plan the map shows now: that of the chosen floor, or else the one for all floors.
  function shown() {
    const floor = app()?.getFloorFilter?.();
    const key = floor && floor !== "all" && planOf(floor) ? floor : "";
    return { key, plan: planOf(key) };
  }

  function nodesOn(key) {
    const nodes = app()?.getData?.()?.nodes || [];
    return key ? nodes.filter((n) => app().getNodeFloorKey(n) === key) : nodes;
  }

  function sizeOf(plan) {
    const known = sizes.get(planUrl(plan?.url));
    return { w: Number(plan?.width) || known?.w || 1600, h: Number(plan?.height) || known?.h || 1000 };
  }

  function draw() {
    const layer = document.getElementById("floorplan-layer");
    if (!layer) return;
    layer.innerHTML = "";
    const { plan } = shown();
    const url = planUrl(plan?.url);
    if (url && plan.visible === true) {
      const scale = Math.max(0.05, Math.min(10, Number(plan.scale) || 1));
      const img = document.createElementNS(SVG_NS, "image");
      const setSize = () => {
        const { w, h } = sizeOf(plan);
        img.setAttribute("width", String(Math.round(w * scale)));
        img.setAttribute("height", String(Math.round(h * scale)));
      };
      img.setAttribute("x", String(Number(plan.x) || 0));
      img.setAttribute("y", String(Number(plan.y) || 0));
      setSize();
      img.setAttribute("opacity", String(Math.max(0, Math.min(1, plan.opacity !== undefined ? Number(plan.opacity) : 0.35))));
      img.setAttribute("preserveAspectRatio", "xMidYMid meet");
      img.setAttribute("href", url);
      img.setAttributeNS(XLINK_NS, "xlink:href", url);
      img.style.pointerEvents = "none";
      layer.appendChild(img);
      if (!(Number(plan.width) > 0) && !sizes.has(url)) {
        const probe = new Image();
        probe.onload = () => {
          sizes.set(url, { w: probe.naturalWidth || 1600, h: probe.naturalHeight || 1000 });
          setSize();
        };
        probe.src = url;
      }
    }
    window.LanMapWifiCoverage?.draw?.();  // the walls lie on the plan
  }

  // Makes a plan so large that it lies behind all its devices.
  function fit({ key, plan }) {
    if (app().isReadOnly()) return;
    if (!plan?.url) {
      app().flashBanner(t("uploadFpBeforeScale", "Upload a floorplan first before scaling it to fit."), 3500);
      return;
    }
    const nodes = nodesOn(key);
    if (!nodes.length) return;
    window.LanMapUndo.push(t("undoPlan", "Floor plan"));
    const { w, h } = sizeOf(plan);
    const span = (axis, pad) => {
      const all = nodes.map((n) => Number(n[axis]) || 0);
      const from = Math.min(...all) - pad;
      return { from, size: Math.max(400, Math.max(...all) + pad - from) };
    };
    const x = span("x", 120);
    const y = span("y", 80);
    const scale = Math.round(Math.max(0.2, Math.min(8, Math.max(x.size / w, y.size / h))) * 20) / 20;
    plan.scale = scale;
    plan.x = Math.round((x.from + x.size / 2 - (w * scale) / 2) / 10) * 10;
    plan.y = Math.round((y.from + y.size / 2 - (h * scale) / 2) / 10) * 10;
    plan.visible = true;
    changed();
    app().fitView();
    app().flashBanner(t("fpScaled", "📐 Scaled the floor plan to {s}× (Ctrl+Z to undo)", { s: scale }), 4500);
  }

  function changed() {
    app().saveData(true);
    draw();
    sync();
  }

  const sync = () => window.LanMapFloorplanCard?.sync?.();

  window.addEventListener("lanmap:map-loaded", () => { draw(); sync(); });

  window.LanMapFloorplan = { planOf, shown, nodesOn, sizeOf, draw, fit, changed, sync };
})();

/* Z9 Control Center — The floor plan card in Settings: upload, placement, visibility and removal, for all floors or for one. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const { planUrl, resize, cleanSvg, upload, sameMap } = window.LanMapImages;
  const FP = window.LanMapFloorplan;
  const byId = (id) => document.getElementById(id);
  const app = () => window.LanMapApp;
  let editing = false;  // one undo step for a whole drag of the slider

  // The floor picked on the card, "" for all floors.
  const pickedKey = () => { const v = byId("set-fp-floor")?.value || ""; return v === "__default__" ? "" : v; };
  const picked = () => { const key = pickedKey(); return { key, plan: FP.planOf(key) }; };

  function showFpMsg(kind, text) {
    const el = byId("set-fp-msg");
    if (!el) return;
    el.classList.remove("ok", "err", "info", "hidden");
    el.classList.add(text ? kind : "hidden");
    el.textContent = text || "";
  }

  function sync() {
    const { plan } = picked();
    const has = Boolean(planUrl(plan?.url));
    const badge = byId("fp-status-badge");
    if (badge) {
      const look = !has ? ["fpNone", "None", "var(--muted)", "var(--border)", "var(--surface)"]
        : plan.visible !== true ? ["fpHidden", "Hidden", "var(--amber)", "rgba(251, 191, 36, 0.45)", "rgba(251, 191, 36, 0.12)"]
        : ["fpActive", "Active", "var(--green)", "rgba(52, 211, 153, 0.45)", "rgba(52, 211, 153, 0.12)"];
      badge.textContent = t(look[0], look[1]);
      Object.assign(badge.style, { color: look[2], borderColor: look[3], background: look[4] });
    }
    for (const id of ["btn-remove-floorplan", "btn-fp-arrange-fit", "btn-fp-fit-only", "btn-fp-reset"]) if (byId(id)) byId(id).disabled = !has;
    if (byId("btn-fp-arrange-fit")) {
      byId("btn-fp-arrange-fit").title = t("fpArrangeTip", "Tidies up the devices of each room around the place where they are now, and enlarges the plan when a room needs more space. Drag the devices roughly to their rooms first.");
    }
    if (byId("set-fp-visible")) Object.assign(byId("set-fp-visible"), { checked: plan?.visible === true, disabled: !has });
    const values = { "set-fp-opacity": plan?.opacity ?? 0.35, "set-fp-scale": plan?.scale ?? 1, "set-fp-x": plan?.x ?? 0, "set-fp-y": plan?.y ?? 0 };
    for (const [id, value] of Object.entries(values)) {
      const el = byId(id);
      if (!el) continue;
      el.disabled = !has;
      if (document.activeElement !== el || !editing) el.value = String(Number(value) || 0);
    }
  }

  function bindValue(id, key, min, max) {
    const el = byId(id);
    if (!el) return;
    const take = () => {
      const { plan } = picked();
      const raw = parseFloat(el.value);
      if (app().isReadOnly() || !plan?.url || !Number.isFinite(raw)) return;
      const value = Math.max(min, Math.min(max, raw));
      if (value === plan[key]) return;
      if (!editing) window.LanMapUndo.push(t("undoPlan", "Floor plan"));
      editing = true;
      plan[key] = value;
      FP.changed();
    };
    el.addEventListener("input", take);
    el.addEventListener("change", () => { take(); editing = false; sync(); });
  }

  async function addPlan(file, key) {
    const isSvg = file.type === "image/svg+xml" || /\.svg$/i.test(file.name || "");
    if (!isSvg && !/^image\/(png|jpeg|jpg|webp)$/i.test(file.type || "") && !/\.(png|jpe?g|webp)$/i.test(file.name || "")) {
      throw new Error(t("unsupportedFpFmt", "Unsupported floorplan format. Choose PNG, JPG, WebP, or SVG."));
    }
    const checkMap = sameMap();
    let picture;
    if (isSvg) {
      if (file.size > 1.5 * 1024 * 1024) throw new Error(t("svgFpTooLarge", "SVG floorplan must be 1.5 MB or smaller."));
      picture = cleanSvg(await file.text());
    } else {
      if (file.size > 15 * 1024 * 1024) throw new Error(t("rasterFpTooLarge", "Raster floorplan must be 15 MB or smaller."));
      const pngLike = /png|webp/i.test(file.type || "") || /\.(png|webp)$/i.test(file.name || "");
      picture = await resize(file, 2000, pngLike ? "image/png" : "image/jpeg", 0.86);
      if (picture.dataUrl.length > 2_350_000) picture = await resize(file, 2000, "image/jpeg", 0.85);
    }
    const sent = await upload(picture.dataUrl, "floorplan", async () => (isSvg ? picture : resize(file, 1200, "image/jpeg", 0.78)));
    checkMap();

    window.LanMapUndo.push(t("undoPlan", "Floor plan"));
    const d = app().getData();
    const old = FP.planOf(key) || {};
    const plan = {
      url: sent.url, opacity: old.opacity ?? 0.35, scale: Number(old.scale) || 1, x: Number(old.x) || 0, y: Number(old.y) || 0,
      visible: true, width: sent.width || picture.width, height: sent.height || picture.height,
    };
    if (!d.meta || typeof d.meta !== "object") d.meta = {};
    if (key) d.meta.floorplans = Object.assign({}, d.meta.floorplans, { [key]: plan });
    else d.meta.floorplan = plan;
    FP.changed();
    showFpMsg("ok", sent.offline
      ? t("fpLoadedOffline", "✓ Floorplan loaded locally (offline mode) — click 💾 Save * when connected.")
      : t("fpUploadedOk", "✓ Floorplan uploaded — click 💾 Save * in toolbar to persist to topology.json."));
  }

  function removePlan() {
    const { key, plan } = picked();
    if (app().isReadOnly() || !plan) return;
    // Its file stays: undo and the map's backups point to it.
    window.LanMapUndo.push(t("undoPlan", "Floor plan"));
    const meta = app().getData().meta;
    if (key) delete meta.floorplans[key];
    else delete meta.floorplan;
    FP.changed();
    showFpMsg("ok", t("fpRemovedOk", "✓ Floorplan overlay removed."));
  }

  const upBtn = byId("btn-upload-floorplan");
  const input = byId("floorplan-upload-input");
  let uploadKey = "";
  upBtn?.addEventListener("click", () => {
    if (app().isReadOnly() || !input) return;
    showFpMsg("", "");
    uploadKey = pickedKey();
    input.value = "";
    input.click();
  });
  input?.addEventListener("change", async () => {
    const file = input.files?.[0];
    if (!file || upBtn?.disabled) return;
    if (upBtn) upBtn.disabled = true;
    try {
      await addPlan(file, uploadKey);
    } catch (err) {
      showFpMsg("err", `${t("fpUploadFailed", "Floorplan upload failed:")} ${err?.message || err}`);
    } finally {
      if (upBtn) upBtn.disabled = false;
      input.value = "";
    }
  });

  byId("btn-remove-floorplan")?.addEventListener("click", removePlan);
  byId("set-fp-floor")?.addEventListener("change", () => { editing = false; showFpMsg("", ""); sync(); });
  byId("set-fp-visible")?.addEventListener("change", (e) => {
    const { plan } = picked();
    if (app().isReadOnly() || !plan) return sync();
    window.LanMapUndo.push(t("undoPlan", "Floor plan"));
    plan.visible = e.target.checked;
    FP.changed();
  });
  bindValue("set-fp-opacity", "opacity", 0, 1);
  bindValue("set-fp-scale", "scale", 0.05, 10);
  bindValue("set-fp-x", "x", -10000, 10000);
  bindValue("set-fp-y", "y", -10000, 10000);
  byId("btn-fp-arrange-fit")?.addEventListener("click", () => window.LanMapAutoLayout.run("floorplan-rooms", picked()));
  byId("btn-fp-fit-only")?.addEventListener("click", () => FP.fit(picked()));
  byId("btn-fp-reset")?.addEventListener("click", () => {
    const { plan } = picked();
    if (app().isReadOnly() || !plan || window.LanMapAutoLayout.restore()) return;
    window.LanMapUndo.push(t("undoPlan", "Floor plan"));
    Object.assign(plan, { scale: 1, x: 0, y: 0, opacity: 0.35, visible: true });
    FP.changed();
    app().flashBanner(t("resetFpDefaults", "↺ Reset floorplan alignment & scale to defaults"), 4000);
  });
  window.addEventListener("lanmap:tab", (e) => { if (e.detail === "settings") sync(); });
  window.addEventListener("lanmap:langchange", sync);

  window.LanMapFloorplanCard = { sync };
})();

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

/* Z9 Control Center — Arranges the devices by itself, fits the result to the window and can put everything back. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const Shapes = window.LanMapLayoutShapes;
  const FP = window.LanMapFloorplan;
  const app = () => window.LanMapApp;
  let before = null;  // positions before the first automatic layout
  let last = null;    // the layout that still stands as it was made: { mode, vw, vh, changes }
  let resizeTimer = null;

  function windowSize() {
    const wrap = document.getElementById("canvas-wrap");
    const vw = wrap?.clientWidth || window.innerWidth || 1600;
    const vh = wrap?.clientHeight || window.innerHeight || 900;
    return { vw, vh, aspect: vw / Math.max(1, vh) };
  }

  const network = () => app()?.getData?.()?.meta?.workspaceId || "";

  function rememberPositions() {
    if (before?.network === network()) return;
    const d = app().getData();
    const plans = [["", d.meta?.floorplan], ...Object.entries(d.meta?.floorplans || {})].filter(([, p]) => p);
    before = {
      network: network(),
      nodes: new Map(d.nodes.map((n) => [n.id, { x: n.x, y: n.y }])),
      plans: plans.map(([key, p]) => [key, { x: p.x, y: p.y, scale: p.scale, visible: p.visible }]),
    };
  }

  function arrange(mode) {
    const { nodes, links = [] } = app().getData();
    if (mode === "tree") Shapes.tree(nodes, links, windowSize().aspect);
    else if (mode === "star") Shapes.star(nodes, links);
    else Shapes.roomGrid(nodes);
  }

  function run(mode, target = FP.shown()) {
    const d = app()?.getData?.();
    if (!d?.nodes?.length || app().isReadOnly()) return;
    const onPlan = mode === "floorplan-rooms";
    if (onPlan && !target.plan?.url) {
      app().flashBanner(t("uploadFpBeforeArrange", "Upload a floorplan first to use Arrange Rooms + Fit Floorplan."), 4000);
      return;
    }
    rememberPositions();
    window.LanMapUndo.push(t("undoArrange", "Arrange devices"));
    if (onPlan) {
      const nodes = FP.nodesOn(target.key);
      if (nodes.length) Shapes.floorplanRooms(nodes, target.plan, FP.sizeOf(target.plan));
    } else arrange(mode);
    const { vw, vh } = windowSize();
    last = onPlan ? null : { mode, vw, vh, changes: window.LanMapUndo.changes() };

    app().saveData(true);
    app().render();
    FP.sync();
    app().fitView();
    app().flashBanner({
      tree: () => t("treeLayoutBanner", "🌳 Applied Hierarchy Tree layout (Ctrl+Z to undo)"),
      star: () => t("starLayoutBanner", "⭐ Applied Star / Radial layout (Ctrl+Z to undo)"),
      "room-grid": () => t("roomGridLayoutBanner", "🏠 Applied Room Grid layout (Ctrl+Z to undo)"),
      "floorplan-rooms": () => t("fpRoomsLayoutBanner", "📐 Arranged rooms inside floorplan & scaled to {s}× (Ctrl+Z to undo)", { s: target.plan?.scale || 1 }),
    }[mode](), 5000);
  }

  // The window has another shape: the layout is made again for it. Not once anything on the map has been changed since.
  function refit() {
    if (!last || app()?.isReadOnly?.() || document.getElementById("map-view")?.classList.contains("hidden")) return false;
    if (last.changes !== window.LanMapUndo.changes()) {
      last = null;
      return false;
    }
    const { vw, vh, aspect } = windowSize();
    if (Math.abs(vw - last.vw) < 60 && Math.abs(aspect - last.vw / Math.max(1, last.vh)) < 0.15) return false;
    Object.assign(last, { vw, vh });
    arrange(last.mode);
    app().saveData(true);
    app().render();
    return true;
  }

  // Back to the positions before the first automatic layout. Devices that came later stay where they are.
  function restore() {
    if (app().isReadOnly() || !before || before.network !== network()) return false;
    const saved = before;
    window.LanMapUndo.push(t("undoArrange", "Arrange devices"));
    before = null;
    last = null;
    for (const n of app().getData().nodes) if (saved.nodes.has(n.id)) Object.assign(n, saved.nodes.get(n.id));
    for (const [key, values] of saved.plans) if (FP.planOf(key)) Object.assign(FP.planOf(key), values);
    app().saveData(true);
    app().render();
    FP.sync();
    app().fitView();
    app().flashBanner(t("restoredPreArrange", "↺ Restored pre-arrange node positions & floorplan scale"), 4500);
    return true;
  }

  document.getElementById("viz-layout")?.addEventListener("change", (e) => {
    const mode = e.target.value;
    e.target.value = "";
    if (["tree", "room-grid", "floorplan-rooms", "star"].includes(mode)) run(mode);
  });
  document.getElementById("btn-restore-layout")?.addEventListener("click", () => {
    if (!app().isReadOnly() && !restore()) app().flashBanner(t("layoutNothing", "No automatic layout has been used since this page was opened, so there is nothing to restore."), 4500);
  });
  window.addEventListener("resize", () => {
    if (!last) return;
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => { if (refit()) app().fitView(); }, 220);
  });

  window.LanMapAutoLayout = { run, refit, restore };
})();
