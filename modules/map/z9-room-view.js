/* Z9 Control Center — The map as rooms with their devices: a window, and a page of the wallboard. */
(() => {
  "use strict";

  const { t, esc, fetchJson, nodeIp } = window.LanMapCore;

  let _isoMode = "tilt"; // "tilt" (2.5D) | "flat"

  function injectIsoStyles() {
    if (document.getElementById("v50-iso-styles")) return;
    const st = document.createElement("style");
    st.id = "v50-iso-styles";
    st.textContent = `
      .v50-iso-viewport{flex:1;overflow:hidden;position:relative;background:radial-gradient(circle at 50% 18%,color-mix(in srgb,var(--accent,#38bdf8) 14%,transparent),var(--bg,#060b16) 74%);display:flex;align-items:flex-start;justify-content:center;padding:18px 20px}
      .v50-iso-viewport.is-slide{padding-bottom:74px}
      .v50-iso-fit-wrap{transform-origin:top center;will-change:transform;transition:transform .25s ease;width:100%;max-width:1460px}
      .v50-iso-stage{width:100%;perspective:1400px;perspective-origin:50% 18%}
      .v50-iso-plane{width:100%;display:grid;grid-template-columns:repeat(auto-fill,minmax(275px,1fr));gap:20px;transform-style:preserve-3d;transition:transform .35s cubic-bezier(.22,1,.36,1);padding:20px;border-radius:16px;background-image:linear-gradient(color-mix(in srgb,var(--accent,#38bdf8) 8%,transparent) 1px,transparent 1px),linear-gradient(90deg,color-mix(in srgb,var(--accent,#38bdf8) 8%,transparent) 1px,transparent 1px);background-size:32px 32px;border:1px solid color-mix(in srgb,var(--accent,#38bdf8) 22%,transparent)}
      .v50-iso-plane.mode-tilt{transform:rotateX(14deg);transform-origin:center top}
      .v50-iso-plane.mode-flat{transform:none}
      .v50-iso-slab{position:relative;transform-style:preserve-3d;background:var(--panel,#0f172a);border:1px solid color-mix(in srgb,var(--accent,#38bdf8) 42%,var(--border,#334155));border-radius:12px;padding:12px 14px;box-shadow:0 14px 26px rgba(0,0,0,.45);transition:transform .2s ease,border-color .2s ease}
      .v50-iso-slab.has-offline{border-color:rgba(239,68,68,.75)}
      .v50-iso-plane.mode-tilt .v50-iso-slab::before{content:"";position:absolute;left:4px;right:4px;bottom:-9px;height:9px;background:linear-gradient(180deg,color-mix(in srgb,var(--accent,#38bdf8) 45%,var(--panel,#0f172a)),var(--bg,#060b16));transform-origin:top;transform:rotateX(-75deg);border-radius:0 0 8px 8px;border:1px solid color-mix(in srgb,var(--accent,#38bdf8) 28%,transparent);border-top:none;pointer-events:none}
      .v50-iso-plane.mode-tilt .v50-iso-slab.has-offline::before{background:linear-gradient(180deg,rgba(185,28,28,.55),var(--bg,#060b16));border-color:rgba(239,68,68,.38)}
      .v50-iso-chip{display:inline-flex;align-items:center;gap:5px;padding:3px 8px;border-radius:6px;font-size:10.5px;color:var(--text,#e2e8f0);box-shadow:0 2px 6px rgba(0,0,0,.28)}
      .v50-iso-chip.up{background:rgba(34,197,94,.16);border:1px solid rgba(34,197,94,.75)}
      .v50-iso-chip.down{background:rgba(239,68,68,.24);border:1px solid rgba(239,68,68,.9);font-weight:600}
      #v50-iso-slide h3 .ln-svg-ico,#v50-iso-modal h3 .ln-svg-ico,.v50-iso-slab .ln-svg-ico{color:var(--accent,#38bdf8)}
      #wallboard-bar{z-index:9992!important}
    `;
    document.head.appendChild(st);
  }

  function fitIsoToViewport(vp, isSlide) {
    if (!vp) return;
    const wrap = vp.querySelector(".v50-iso-fit-wrap");
    if (!wrap) return;
    wrap.style.transform = "scale(1)";
    const cs = getComputedStyle(vp);
    const padX = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0);
    const padY = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
    const availW = Math.max(200, vp.clientWidth - padX);
    const availH = Math.max(160, vp.clientHeight - padY - (isSlide ? 8 : 0));
    const rect = wrap.getBoundingClientRect();
    const contentW = Math.max(1, wrap.scrollWidth, rect.width);
    const contentH = Math.max(1, wrap.scrollHeight, rect.height);
    const scale = Math.min(1, availW / contentW, availH / contentH);
    wrap.style.transform = scale < 0.995 ? `scale(${scale.toFixed(4)})` : "scale(1)";
  }

  function renderIsoBody(container, nodes, siteFilter, mode, isSlide) {
    const filtered = (siteFilter && siteFilter !== "all")
      ? nodes.filter((n) => String(n.site || "").trim() === siteFilter)
      : nodes;
    const rooms = {};
    filtered.forEach((n) => {
      const rm = String(n.room || "").trim() || t("noRoomChip", "No room");
      (rooms[rm] = rooms[rm] || []).push(n);
    });
    const entries = Object.entries(rooms).sort((a, b) => {
      const aDown = a[1].filter((n) => n.online === false || String(n.status || "").toLowerCase() === "offline").length;
      const bDown = b[1].filter((n) => n.online === false || String(n.status || "").toLowerCase() === "offline").length;
      if (bDown !== aDown) return bDown - aDown;
      return b[1].length - a[1].length;
    });
    const roomCards = entries.map(([rm, arr]) => {
      const upCount = arr.filter((n) => n.online !== false && String(n.status || "").toLowerCase() !== "offline").length;
      const downCount = arr.length - upCount;
      const chips = arr.map((n) => {
        const up = n.online !== false && String(n.status || "").toLowerCase() !== "offline";
        return `<span class="v50-iso-chip ${up ? "up" : "down"}" title="${esc(nodeIp(n) || n.id || "")}">${up ? "●" : "✕"} ${esc(n.label || n.id)}</span>`;
      }).join("");
      return `
        <div class="v50-iso-slab ${downCount > 0 ? "has-offline" : ""}">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px">
            <div style="font-weight:700;font-size:12.5px;color:var(--accent,#38bdf8)">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("building", 14) : ""}${esc(rm)}</div>
            <span style="font-size:10.5px;padding:1px 7px;border-radius:999px;background:${downCount > 0 ? "rgba(239,68,68,.2)" : "rgba(34,197,94,.16)"};color:${downCount > 0 ? "#fca5a5" : "#86efac"};font-weight:700">${upCount}/${arr.length}</span>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:5px">${chips}</div>
        </div>
      `;
    }).join("");
    const safeMode = mode === "flat" ? "flat" : "tilt";
    container.innerHTML = `
      <div class="v50-iso-fit-wrap">
        <div class="v50-iso-stage">
          <div class="v50-iso-plane mode-${safeMode}">
            ${roomCards || `<div class="hint" style="padding:24px">${esc(t("v50IsoNoNodes", "No devices found for this site."))}</div>`}
          </div>
        </div>
      </div>
    `;
    requestAnimationFrame(() => fitIsoToViewport(container, isSlide));
  }

  let _isoResizeHandler = null;

  async function buildIsometricView(opts = {}) {
    injectIsoStyles();
    const isSlide = Boolean(opts.slide);
    let nodes = [];
    try {
      const appNodes = window.LanMapApp?.getData?.()?.nodes;
      if (Array.isArray(appNodes) && appNodes.length) {
        nodes = appNodes;
      } else {
        const topo = await fetchJson("/api/topology");
        nodes = topo.nodes || [];
      }
    } catch (_) {}

    const sites = Array.from(new Set(nodes.map((n) => String(n.site || "").trim()).filter(Boolean))).sort();
    let activeSite = opts.site && opts.site !== "all" ? opts.site : (document.getElementById("filter-site")?.value || "all");
    if (activeSite !== "all" && !sites.includes(activeSite)) activeSite = "all";
    if (_isoMode !== "flat") _isoMode = "tilt";

    const id = isSlide ? "v50-iso-slide" : "v50-iso-modal";
    document.getElementById(id)?.remove();
    const root = document.createElement("div");
    root.id = id;
    if (isSlide) {
      root.style.cssText = "position:fixed;inset:0;z-index:9900;background:#060b16;display:flex;flex-direction:column";
    } else {
      root.style.cssText = "position:fixed;inset:0;z-index:9980;background:rgba(5,10,20,.88);display:flex;align-items:center;justify-content:center;padding:16px";
    }

    const siteOpts = `<option value="all">${esc(t("v50IsoAllSites", "All Sites"))}</option>` +
      sites.map((s) => `<option value="${esc(s)}" ${s === activeSite ? "selected" : ""}>${esc(s)}</option>`).join("");

    const headerHtml = `
      <div class="modal-head" style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:10px 16px;background:var(--panel,#0f172a);border-bottom:1px solid var(--border,#334155)">
        <h3 style="margin:0;display:inline-flex;align-items:center;font-size:14px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("box", 16) : ""}${esc(t("v50IsoTitle", "Isometric 3D Wallboard View"))}</h3>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          ${sites.length > 0 ? `<select id="${id}-site" class="btn xs" style="min-width:120px" title="${esc(t("v50IsoSiteTip", "Filter by Site"))}">${siteOpts}</select>` : ""}
          <div style="display:inline-flex;gap:3px">
            <button type="button" class="btn xs ${_isoMode === "tilt" ? "primary" : ""}" data-iso-mode="tilt">${esc(t("v50IsoModeTilt", "2.5D"))}</button>
            <button type="button" class="btn xs ${_isoMode === "flat" ? "primary" : ""}" data-iso-mode="flat">${esc(t("v50IsoModeFlat", "Flat"))}</button>
          </div>
          <button type="button" class="btn xs" id="${id}-close" title="${esc(t("v54WbExit", "Exit"))}">✕</button>
        </div>
      </div>
    `;

    const vpClass = `v50-iso-viewport${isSlide ? " is-slide" : ""}`;
    if (isSlide) {
      root.innerHTML = `${headerHtml}<div class="${vpClass}" id="${id}-vp"></div>`;
    } else {
      root.innerHTML = `<div class="modal-card" style="width:min(1320px,96vw);height:min(90vh,880px);display:flex;flex-direction:column;overflow:hidden">${headerHtml}<div class="${vpClass}" id="${id}-vp"></div></div>`;
    }
    document.body.appendChild(root);

    const vp = root.querySelector(`#${id}-vp`);
    const repaint = () => renderIsoBody(vp, nodes, activeSite, _isoMode, isSlide);
    repaint();

    if (_isoResizeHandler) window.removeEventListener("resize", _isoResizeHandler);
    _isoResizeHandler = () => fitIsoToViewport(vp, isSlide);
    window.addEventListener("resize", _isoResizeHandler);

    root.querySelector(`#${id}-site`)?.addEventListener("change", (e) => {
      activeSite = e.target.value || "all";
      repaint();
      if (isSlide) {
        const fs = document.getElementById("filter-site");
        if (fs && fs.value !== activeSite) {
          fs.value = activeSite;
          fs.dispatchEvent(new Event("change"));
        }
      }
    });
    root.querySelectorAll("[data-iso-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        _isoMode = btn.dataset.isoMode === "flat" ? "flat" : "tilt";
        root.querySelectorAll("[data-iso-mode]").forEach((b) => b.classList.toggle("primary", b.dataset.isoMode === _isoMode));
        const plane = vp.querySelector(".v50-iso-plane");
        if (plane) plane.className = `v50-iso-plane mode-${_isoMode}`;
        requestAnimationFrame(() => fitIsoToViewport(vp, isSlide));
      });
    });
    const cleanup = () => {
      if (_isoResizeHandler) { window.removeEventListener("resize", _isoResizeHandler); _isoResizeHandler = null; }
      root.remove();
      if (isSlide) {
        const vs = document.getElementById("wb-view-select");
        if (vs && vs.value === "iso3d") vs.value = "lan";
      }
    };
    root.querySelector(`#${id}-close`)?.addEventListener("click", cleanup);
    if (!isSlide) {
      root.addEventListener("click", (e) => { if (e.target === root) cleanup(); });
    }
  }

  function openIsometricModal(opts) { return buildIsometricView({ ...(opts || {}), slide: false }); }
  function openIsometricSlide(opts) { return buildIsometricView({ ...(opts || {}), slide: true }); }
  function closeIsometricSlide() {
    if (_isoResizeHandler) { window.removeEventListener("resize", _isoResizeHandler); _isoResizeHandler = null; }
    document.getElementById("v50-iso-slide")?.remove();
  }

  window.LanMapRoomView = { open: openIsometricModal, show: openIsometricSlide, hide: closeIsometricSlide };
})();
