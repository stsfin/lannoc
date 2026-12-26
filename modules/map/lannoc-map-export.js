/* Z9 Control Center — The map as a picture: SVG and PNG. */
(() => {
  "use strict";

  const { t, press, saveFile, authHeaders } = window.LanMapCore;
  const SVG_NS = "http://www.w3.org/2000/svg";
  const XLINK_NS = "http://www.w3.org/1999/xlink";
  const app = () => window.LanMapApp;

  // A saved picture cannot load anything by itself, so the floor plan and the icons go into it.
  async function embedPictures(svg) {
    await Promise.all([...svg.querySelectorAll("image")].map(async (img) => {
      const url = img.getAttribute("href") || img.getAttributeNS(XLINK_NS, "href") || "";
      if (url.startsWith("data:")) return;
      try {
        const r = await fetch(url, { headers: authHeaders() });
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const blob = await r.blob();
        const data = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(reader.result);
          reader.onerror = () => reject(reader.error);
          reader.readAsDataURL(blob);
        });
        img.setAttribute("href", data);
        img.setAttributeNS(XLINK_NS, "xlink:href", data);
      } catch (_) {
        img.remove();  // a missing icon is no reason to export nothing
      }
    }));
  }

  // null when there is nothing on the map.
  async function mapSvg() {
    const svg = app()?.getData?.()?.nodes?.length ? app().buildExportSvgNode() : null;
    if (!svg) {
      app()?.flashBanner?.(t("nothingToExport", "Nothing on the map to export"), 3500);
      return null;
    }
    await embedPictures(svg);
    return svg;
  }

  async function exportSvg() {
    const svg = await mapSvg();
    if (!svg) return;
    saveFile("lan-network-map.svg", new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml;charset=utf-8" }));
    app().flashBanner("🖼 lan-network-map.svg", 3500);
  }

  const failed = (why) => { app()?.flashBanner?.(`${t("pngExportFailed", "⚠ PNG export failed")}${why ? `: ${why}` : ""}`, 5000); };

  async function exportPng() {
    const svg = await mapSvg();
    if (!svg) return;
    const w = parseFloat(svg.getAttribute("width")) || 1200;
    const h = parseFloat(svg.getAttribute("height")) || 800;
    const MAX_DIM = 6144;
    const scale = Math.min(2, MAX_DIM / w, MAX_DIM / h);
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(w * scale));
    canvas.height = Math.max(1, Math.round(h * scale));

    // The picture has no style sheet of the page: the colours of the theme go along.
    const cs = getComputedStyle(document.documentElement);
    const v = (name, fallback) => cs.getPropertyValue(name).trim() || fallback;
    const extraStyle = document.createElementNS(SVG_NS, "style");
    extraStyle.textContent = `
      :root {
        --bg: ${v("--bg", "#121214")};
        --panel: ${v("--panel", "#1a1a1e")};
        --panel-2: ${v("--panel-2", "#24242a")};
        --surface: ${v("--surface", "#151518")};
        --border: ${v("--border", "#2e2e36")};
        --text: ${v("--text", "#eceef2")};
        --muted: ${v("--muted", "#989aa6")};
        --accent: ${v("--accent", "#38bdf8")};
        --green: ${v("--green", "#34d399")};
        --amber: ${v("--amber", "#fbbf24")};
        --red: ${v("--red", "#f87171")};
        --card-fill: ${v("--card-fill", "#1c1c21")};
        --card-manual-fill: ${v("--card-manual-fill", "#232018")};
        --card-title: ${v("--card-title", "#f3f4f6")};
        --card-sub: ${v("--card-sub", "#9ca3af")};
        --sel-stroke: ${v("--sel-stroke", "#ffffff")};
      }
      * { animation: none !important; }
      .node-group.dimmed, .node-group.offline.dimmed { opacity: 0.22; }
      .link-group.dimmed { opacity: 0.1; }
      .room-zone-group.dimmed { opacity: 0.2; }
      .node-group.focus-hit .node-card { stroke: ${v("--accent", "#38bdf8")}; stroke-width: 2.8px; }
      .node-group.focus-root .node-card { stroke: ${v("--amber", "#fbbf24")}; stroke-width: 3.2px; }
    `;

    svg.insertBefore(extraStyle, svg.firstChild);

    const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml;charset=utf-8" }));
    try {
      const img = new Image();
      await new Promise((resolve, reject) => {
        img.onload = resolve;
        img.onerror = () => reject(new Error(t("svgToPngFail", "⚠ Failed to render SVG into PNG image")));
        img.src = url;
      });
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = v("--bg", "#121214");
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      const png = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
      if (!png) return failed();
      saveFile("lan-network-map.png", png);
      app().flashBanner(t("exportedPng", "📸 Exported lan-network-map.png ({w}×{h})", { w: canvas.width, h: canvas.height }), 4000);
    } catch (err) {
      failed(err?.message || err);
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  press(document.getElementById("btn-export-png"), exportPng);
  press(document.getElementById("btn-export-svg"), exportSvg);
})();
