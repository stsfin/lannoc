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
