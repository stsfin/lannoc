/* Z9 Control Center — The user's own device icons: uploading a picture, and their gallery in Settings. */
(() => {
  "use strict";

  const { esc } = window.LanMapCore;
  const P = window.LanMapPage;
  const {
    S, isReadOnly, pushUndoState, getNode, flashBanner, ensureCustomIcons, isSafeIconDataUrl, iconHtml,
    buildIconOptionsHtml,
  } = P;

  function sanitizeSvgToDataUrl(svgText) {
    const doc = new DOMParser().parseFromString(svgText, "image/svg+xml");
    if (doc.querySelector("parsererror")) {
      throw new Error("Invalid SVG file");
    }
    const root = doc.documentElement;
    if (!root || root.tagName.toLowerCase() !== "svg") {
      throw new Error("Uploaded file does not have an <svg> root element");
    }
    root.querySelectorAll("script, foreignObject, iframe, object, embed").forEach(el => el.remove());
    const all = [root, ...root.querySelectorAll("*")];
    for (const el of all) {
      for (const attr of [...el.attributes]) {
        const name = attr.name.toLowerCase();
        const val = (attr.value || "").trim();
        if (name.startsWith("on")) {
          el.removeAttribute(attr.name);
        } else if ((name === "href" || name === "xlink:href" || name === "src") &&
                   (/^\s*javascript:/i.test(val) || /^\s*data:text\/html/i.test(val))) {
          el.removeAttribute(attr.name);
        }
      }
    }
    if (!root.getAttribute("xmlns")) root.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    const serialized = new XMLSerializer().serializeToString(root);
    const bytes = new TextEncoder().encode(serialized);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return "data:image/svg+xml;base64," + btoa(bin);
  }

  function resizeRasterToDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error("Could not read image file"));
      reader.onload = () => {
        const img = new Image();
        img.onerror = () => reject(new Error("Unsupported or corrupt image file"));
        img.onload = () => {
          const size = 64;
          const canvas = document.createElement("canvas");
          canvas.width = size;
          canvas.height = size;
          const ctx = canvas.getContext("2d");
          ctx.clearRect(0, 0, size, size);
          const scale = Math.min(size / Math.max(1, img.width), size / Math.max(1, img.height));
          const w = img.width * scale;
          const h = img.height * scale;
          ctx.drawImage(img, (size - w) / 2, (size - h) / 2, w, h);
          resolve(canvas.toDataURL("image/png"));
        };
        img.src = reader.result;
      };
      reader.readAsDataURL(file);
    });
  }

  const newCatSel = document.getElementById("new-cat");
  const newIconSel = document.getElementById("new-icon");
  const iconUploadInput = document.getElementById("icon-upload-input");
  let pendingIconUploadTarget = null;

  function updateNewIconPreview() {
    const prev = document.getElementById("new-icon-preview");
    if (!prev) return;
    const cat = newCatSel ? newCatSel.value : "unmanaged_switch";
    const icon = newIconSel ? newIconSel.value : "";
    prev.innerHTML = iconHtml({ category: cat, icon }, 18);
  }

  /** Trigger hidden file input for uploading a custom device icon. */
  function startIconUpload(target) {
    pendingIconUploadTarget = target || { mode: "settings" };
    if (!iconUploadInput) return;
    iconUploadInput.value = "";
    iconUploadInput.click();
  }

  /** Validate, sanitize/resize, store, and apply an uploaded custom icon file. */
  async function handleCustomIconFile(file) {
    if (!file) return;
    const isSvg = file.type === "image/svg+xml" || /\.svg$/i.test(file.name || "");
    const isRaster = /^image\/(png|jpeg|jpg|webp|gif)$/i.test(file.type || "") ||
      /\.(png|jpe?g|webp|gif)$/i.test(file.name || "");
    if (!isSvg && !isRaster) {
      throw new Error("Unsupported image format. Please choose PNG, SVG, WebP, JPG, or GIF.");
    }

    let dataUrl;
    if (isSvg) {
      if (file.size > 64 * 1024) throw new Error("SVG icon must be 64 KB or smaller.");
      dataUrl = sanitizeSvgToDataUrl(await file.text());
    } else {
      if (file.size > 2 * 1024 * 1024) throw new Error("Raster icon must be 2 MB or smaller.");
      dataUrl = await resizeRasterToDataUrl(file);
    }
    if (!isSafeIconDataUrl(dataUrl)) {
      throw new Error("Processed icon produced an invalid data URL.");
    }

    const rawBase = (file.name || "icon").replace(/\.[^.]+$/, "").trim();
    const slug = rawBase.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 24) || "icon";
    const rand4 = () => Math.random().toString(36).slice(2, 6).padEnd(4, "0");
    pushUndoState(window.LanMapCore.t("undoIcon", "Custom icon"));
    const customMap = ensureCustomIcons();
    let key = `custom-${slug}-${rand4()}`;
    while (customMap[key]) key = `custom-${slug}-${rand4()}`;
    const name = (rawBase || "Custom Icon").slice(0, 48);
    customMap[key] = { name, dataUrl };

    const target = pendingIconUploadTarget || { mode: "settings" };
    if (target.mode === "node") {
      const node = target.nodeId ? getNode(target.nodeId) : null;
      if (node) node.icon = key;
      P.saveData(true);
      P.render();
      P.renderInspector();
    } else if (target.mode === "new-device") {
      S.lastNewIconVal = key;
      if (newIconSel) {
        newIconSel.innerHTML = buildIconOptionsHtml(key);
        newIconSel.value = key;
      }
      updateNewIconPreview();
      P.saveData(true);
    } else {
      P.saveData(true);
      P.render();
      if (S.selected?.kind === "node") P.renderInspector();
    }

    renderCustomIconsGallery();
    flashBanner(window.LanMapCore.t("mapIconAdded", "Icon {name} added. Save the map to keep it.", { name }), 5500);
  }

  if (iconUploadInput) {
    iconUploadInput.addEventListener("change", async (e) => {
      const file = e.target.files && e.target.files[0];
      if (!file) {
        pendingIconUploadTarget = null;
        return;
      }
      try {
        await handleCustomIconFile(file);
      } catch (err) {
        const msg = err?.message || String(err);
        window.LanMapCore.toast(window.LanMapCore.t("mapIconFailed", "The icon could not be uploaded: {why}", { why: window.LanMapCore.trMsg(msg) }), "err");
      } finally {
        iconUploadInput.value = "";
        pendingIconUploadTarget = null;
      }
    });
  }

  function renderCustomIconsGallery() {
    const gallery = document.getElementById("custom-icons-gallery");
    const countEl = document.getElementById("custom-icons-count");
    const customMap = ensureCustomIcons();
    const entries = Object.entries(customMap);
    if (countEl) {
      const unit = window.LanMapI18n?.t?.("ui.uploadedUnit", "uploaded") || "uploaded";
      countEl.textContent = `${entries.length} ${unit}`;
    }
    if (!gallery) return;

    if (!entries.length) {
      gallery.innerHTML = `<div class="hint" style="grid-column:1/-1">${esc(window.LanMapI18n?.t?.("ui.noCustomIcons", "No custom icons uploaded yet. Click ⬆ Upload Custom Icon or upload directly from a device's Inspector.") || "No custom icons uploaded yet. Click ⬆ Upload Custom Icon or upload directly from a device's Inspector.")}</div>`;
      return;
    }

    const usageCounts = {};
    for (const n of (S.data.nodes || [])) {
      if (n.icon && customMap[n.icon]) {
        usageCounts[n.icon] = (usageCounts[n.icon] || 0) + 1;
      }
    }

    gallery.innerHTML = entries.map(([key, item]) => {
      const used = usageCounts[key] || 0;
      const safeUrl = isSafeIconDataUrl(item?.dataUrl) ? item.dataUrl.trim() : "";
      const thumbHtml = safeUrl
        ? `<img src="${esc(safeUrl)}" alt="" width="24" height="24" style="width:24px;height:24px;object-fit:contain;border-radius:3px" />`
        : `<span style="font-size:14px">⚠️</span>`;
      const name = item?.name || key;
      const usedText = used === 1 ? "Used by 1 device" : `Used by ${used} devices`;
      return `<div class="icon-tile">
        <div style="display:flex;align-items:center;gap:9px;min-width:0;flex:1">
          <span class="icon-preview-box">${thumbHtml}</span>
          <div class="icon-tile-meta">
            <div style="font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(name)}">${esc(name)}</div>
            <div class="hint" style="font-size:10.5px">${usedText}</div>
          </div>
        </div>
        <button type="button" class="btn xs danger del-custom-icon" data-icon-key="${esc(key)}">Delete</button>
      </div>`;
    }).join("");

    gallery.querySelectorAll(".del-custom-icon").forEach(btn => {
      btn.addEventListener("click", async () => {
        if (isReadOnly()) return;
        const key = btn.dataset.iconKey;
        const item = customMap[key];
        const used = usageCounts[key] || 0;
        if (used > 0 && !(await window.LanMapUI.confirm(window.LanMapCore.t("mapIconDelAsk", "Delete the icon {name}? {n} device(s) use it and get their standard icon back.", { name: item?.name || key, n: used }), { danger: true }))) {
          return;
        }
        pushUndoState(window.LanMapCore.t("undoIcon", "Custom icon"));
        for (const n of (S.data.nodes || [])) {
          if (n.icon === key) delete n.icon;
        }
        delete customMap[key];
        if (newIconSel && P.addModal && P.addModal.classList.contains("open")) {
          const nextNew = newIconSel.value === key ? "" : newIconSel.value;
          S.lastNewIconVal = nextNew;
          newIconSel.innerHTML = buildIconOptionsHtml(nextNew);
          newIconSel.value = nextNew;
          updateNewIconPreview();
        }
        P.saveData(true);
        P.render();
        P.renderInspector();
        renderCustomIconsGallery();
      });
    });
  }

  document.getElementById("btn-settings-upload-icon").addEventListener("click", () => {
    startIconUpload({ mode: "settings" });
  });

  // Add Device Modal
  if (newCatSel) newCatSel.addEventListener("change", () => updateNewIconPreview());
  if (newIconSel) {
    newIconSel.addEventListener("change", (e) => {
      const val = e.target.value;
      if (val === "__upload__") {
        e.target.value = S.lastNewIconVal;
        startIconUpload({ mode: "new-device" });
        return;
      }
      S.lastNewIconVal = val;
      updateNewIconPreview();
    });
  }
  document.getElementById("btn-new-upload-icon").addEventListener("click", () => {
    startIconUpload({ mode: "new-device" });
  });

  Object.assign(P, { newIconSel, updateNewIconPreview, startIconUpload, renderCustomIconsGallery });
})();
