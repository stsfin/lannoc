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
