/* LAN Map — 24h Time-Lapse History Scrubber & Replay
 * Exposes window.LanMapReplay and integrates with window.LanMapApp.
 */
(() => {
  "use strict";

  let app = null;
  let initialized = false;
  let replayActive = false;
  let playing = false;
  let playTimer = null;
  let speedMult = 1;
  let eventsCache = [];
  let replayTs = Date.now();
  let windowStart = Date.now() - 24 * 3600 * 1000;
  let windowEnd = Date.now();

  const byId = (id) => document.getElementById(id);

  function apiBase() {
    return app?.apiBase ? app.apiBase() : (location.protocol.startsWith("http") ? "" : "http://127.0.0.1:8765");
  }

  async function loadHistoryForReplay() {
    try {
      const resp = await fetch(`${apiBase()}/api/history`);
      if (!resp.ok) return;
      const res = await resp.json();
      eventsCache = (Array.isArray(res.events) ? res.events : [])
        .map((ev) => ({
          ts: Date.parse(ev.ts),
          nodeId: String(ev.nodeId || ""),
          kind: String(ev.kind || ""),
          label: String(ev.label || ev.nodeId || "Network"),
          detail: String(ev.detail || "")
        }))
        .filter((ev) => Number.isFinite(ev.ts))
        .sort((a, b) => a.ts - b.ts);
    } catch {}
  }

  function getNodeStateAtReplay(node) {
    if (!replayActive || !node) return undefined;
    const isWan = app?.isWanNode?.(node);
    const relevant = eventsCache.filter((ev) =>
      (ev.nodeId === node.id || (isWan && (ev.kind === "wan_down" || ev.kind === "wan_up"))) &&
      ev.ts <= replayTs &&
      (ev.kind === "online" || ev.kind === "offline" || ev.kind === "critical_offline" || ev.kind === "wan_down" || ev.kind === "wan_up")
    );
    if (!relevant.length) return undefined;
    const last = relevant[relevant.length - 1];
    return last.kind === "online" || last.kind === "wan_up";
  }

  function updateReplayUi() {
    const slider = byId("replay-slider");
    const tsEl = byId("replay-ts-label");
    const playBtn = byId("btn-replay-play");
    const spdBtn = byId("btn-replay-speed");
    if (slider) {
      const pct = Math.max(0, Math.min(1000, Math.round(((replayTs - windowStart) / Math.max(1, windowEnd - windowStart)) * 1000)));
      slider.value = String(pct);
    }
    if (tsEl) {
      tsEl.textContent = window.LanMapI18n?.formatDateTime?.(replayTs, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })
        || new Date(replayTs).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
    }
    if (playBtn) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      playBtn.textContent = playing ? t("ui.replayPause", "⏸ Pause") : t("ui.replayPlay", "▶ Play");
    }
    if (spdBtn) spdBtn.textContent = `${speedMult}×`;
  }

  function setPlaying(next) {
    playing = Boolean(next);
    if (playTimer) {
      clearInterval(playTimer);
      playTimer = null;
    }
    if (playing && replayActive) {
      playTimer = setInterval(() => {
        replayTs += 10 * 60 * 1000 * speedMult; // 10 min per tick
        if (replayTs >= windowEnd) {
          replayTs = windowEnd;
          setPlaying(false);
        }
        updateReplayUi();
        app?.render?.();
      }, 280);
    }
    updateReplayUi();
  }

  function openReplay() {
    windowEnd = Date.now();
    windowStart = windowEnd - 24 * 3600 * 1000;
    replayTs = windowStart;
    replayActive = true;
    byId("replay-bar")?.classList.remove("hidden");
    byId("btn-replay-toggle")?.classList.add("active");
    updateReplayUi();
    app?.render?.();
    loadHistoryForReplay().then(() => {
      if (replayActive) {
        updateReplayUi();
        app?.render?.();
      }
    });
  }

  function closeReplay() {
    setPlaying(false);
    replayActive = false;
    byId("replay-bar")?.classList.add("hidden");
    byId("btn-replay-toggle")?.classList.remove("active");
    app?.render?.();
  }

  function bindEvents() {
    byId("btn-replay-toggle")?.addEventListener("click", () => {
      if (replayActive) closeReplay();
      else openReplay();
    });
    byId("btn-replay-close")?.addEventListener("click", closeReplay);
    byId("btn-replay-export")?.addEventListener("click", openExportModal);
    byId("btn-replay-play")?.addEventListener("click", () => setPlaying(!playing));
    byId("btn-replay-speed")?.addEventListener("click", () => {
      speedMult = speedMult === 1 ? 4 : (speedMult === 4 ? 12 : 1);
      updateReplayUi();
    });
    const bar = byId("replay-bar");
    bar?.addEventListener("mousedown", (e) => e.stopPropagation());
    bar?.addEventListener("pointerdown", (e) => e.stopPropagation());
    const onScrub = (e) => {
      const frac = Math.max(0, Math.min(1, Number(e.target.value) / 1000));
      replayTs = Math.round(windowStart + frac * (windowEnd - windowStart));
      if (playing) setPlaying(false);
      else updateReplayUi();
      app?.render?.();
    };
    byId("replay-slider")?.addEventListener("input", onScrub);
    byId("replay-slider")?.addEventListener("change", onScrub);
  }

  // ── Client-Side Replay Video Exporter (Zero-Dependency WebM / MP4 via Canvas + MediaRecorder) ──

  const t = (k, fb) => (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function getSupportedVideoFormats() {
    if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") return [];
    const candidates = [
      { mime: "video/webm;codecs=vp9", ext: "webm", label: "WebM (VP9)" },
      { mime: "video/webm;codecs=vp8", ext: "webm", label: "WebM (VP8)" },
      { mime: "video/webm", ext: "webm", label: "WebM" },
      { mime: "video/mp4;codecs=avc1.42E01E", ext: "mp4", label: "MP4 (H.264)" },
      { mime: "video/mp4", ext: "mp4", label: "MP4" },
    ];
    const out = [];
    const seenExt = new Set();
    for (const c of candidates) {
      if (MediaRecorder.isTypeSupported(c.mime)) {
        if (!seenExt.has(c.ext) || c.mime.includes("vp9") || c.mime.includes("avc1")) {
          if (!out.some((x) => x.ext === c.ext)) {
            out.push(c);
            seenExt.add(c.ext);
          }
        }
      }
    }
    return out;
  }

  async function buildImageDataUriCache(svgEl) {
    const cache = new Map();
    const imgs = Array.from(svgEl.querySelectorAll("image"));
    const urls = Array.from(new Set(imgs.map((el) => el.getAttribute("href") || el.getAttributeNS("http://www.w3.org/1999/xlink", "href") || "").filter((u) => u && !u.startsWith("data:"))));
    await Promise.all(urls.map(async (u) => {
      try {
        const resp = await fetch(u, { credentials: "same-origin" });
        if (!resp.ok) return;
        const blob = await resp.blob();
        const dataUrl = await new Promise((resolve) => {
          const fr = new FileReader();
          fr.onload = () => resolve(String(fr.result || ""));
          fr.onerror = () => resolve("");
          fr.readAsDataURL(blob);
        });
        if (dataUrl) cache.set(u, dataUrl);
      } catch (_) {}
    }));
    return cache;
  }

  function svgToImage(svgEl, width, height, imgCache) {
    const clone = svgEl.cloneNode(true);
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    clone.setAttribute("xmlns:xlink", "http://www.w3.org/1999/xlink");
    clone.setAttribute("width", String(width));
    clone.setAttribute("height", String(height));
    // Inline computed CSS vars from :root so SVG renders with active theme colors
    const rootStyle = getComputedStyle(document.documentElement);
    const varNames = ["--bg", "--panel", "--panel-2", "--surface", "--border", "--text", "--muted", "--accent", "--green", "--amber", "--purple", "--pink", "--red", "--teal", "--card-fill", "--card-manual-fill", "--card-title", "--card-sub", "--sel-stroke"];
    const varCss = varNames.map((v) => `${v}:${rootStyle.getPropertyValue(v).trim()}`).filter((x) => !x.endsWith(":")).join(";");
    const styleEl = document.createElementNS("http://www.w3.org/2000/svg", "style");
    styleEl.textContent = `:root,svg{${varCss};font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}`;
    clone.insertBefore(styleEl, clone.firstChild);
    clone.querySelectorAll("image").forEach((img) => {
      const href = img.getAttribute("href") || img.getAttributeNS("http://www.w3.org/1999/xlink", "href") || "";
      if (imgCache.has(href)) {
        img.setAttribute("href", imgCache.get(href));
      } else if (href && !href.startsWith("data:")) {
        img.remove();
      }
    });
    const xml = new XMLSerializer().serializeToString(clone);
    const blob = new Blob([xml], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    return new Promise((resolve, reject) => {
      const im = new Image();
      im.onload = () => { URL.revokeObjectURL(url); resolve(im); };
      im.onerror = (err) => { URL.revokeObjectURL(url); reject(err); };
      im.src = url;
    });
  }

  function drawOverlayHud(ctx, W, H, ts, frac, showHeader, showEvents) {
    const cs = getComputedStyle(document.documentElement);
    const panelCol = cs.getPropertyValue("--panel").trim() || "#111827";
    const textCol = cs.getPropertyValue("--text").trim() || "#e2e8f0";
    const mutedCol = cs.getPropertyValue("--muted").trim() || "#94a3b8";
    const accentCol = cs.getPropertyValue("--accent").trim() || "#38bdf8";

    if (showHeader) {
      ctx.save();
      ctx.fillStyle = panelCol;
      ctx.globalAlpha = 0.88;
      ctx.fillRect(0, 0, W, 44);
      ctx.globalAlpha = 1;
      ctx.fillStyle = accentCol;
      ctx.font = "700 15px system-ui, -apple-system, Segoe UI, sans-serif";
      ctx.fillText("LAN NOC — Topology Replay", 16, 27);

      const tsStr = window.LanMapI18n?.formatDateTime?.(ts, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })
        || new Date(ts).toLocaleString();
      ctx.fillStyle = textCol;
      ctx.font = "600 14px ui-monospace, Consolas, monospace";
      const tw = ctx.measureText(tsStr).width;
      ctx.fillText(tsStr, Math.round((W - tw) / 2), 27);

      const nodes = app?.getData?.()?.nodes || [];
      let up = 0, down = 0;
      nodes.forEach((n) => {
        const st = getNodeStateAtReplay(n);
        const isUp = st !== undefined ? st : (n.online !== false);
        if (isUp) up += 1;
        else down += 1;
      });
      const statStr = `${up} online · ${down} offline`;
      ctx.fillStyle = down > 0 ? "#f87171" : "#34d399";
      ctx.font = "700 13px system-ui, -apple-system, Segoe UI, sans-serif";
      const sw = ctx.measureText(statStr).width;
      ctx.fillText(statStr, W - sw - 16, 27);
      ctx.restore();
    }

    if (showEvents) {
      const recent = eventsCache.filter((ev) => ev.ts <= ts && ev.ts >= ts - 3600 * 1000).slice(-2);
      if (recent.length) {
        ctx.save();
        const boxH = 14 + recent.length * 22;
        ctx.fillStyle = panelCol;
        ctx.globalAlpha = 0.88;
        ctx.fillRect(14, H - boxH - 18, Math.min(540, W - 28), boxH);
        ctx.globalAlpha = 1;
        recent.forEach((ev, idx) => {
          const isBad = ev.kind === "offline" || ev.kind === "critical_offline" || ev.kind === "wan_down" || ev.kind === "service_down";
          const y = H - boxH - 18 + 20 + idx * 22;
          ctx.fillStyle = isBad ? "#f87171" : "#34d399";
          ctx.font = "700 12px ui-monospace, Consolas, monospace";
          const tag = `[${String(ev.kind || "EVENT").toUpperCase()}]`;
          ctx.fillText(tag, 24, y);
          ctx.fillStyle = textCol;
          ctx.font = "600 12px system-ui, -apple-system, Segoe UI, sans-serif";
          const txt = `${ev.label}${ev.detail ? " — " + ev.detail : ""}`.slice(0, 62);
          ctx.fillText(txt, 24 + ctx.measureText(tag).width + 8, y);
        });
        ctx.restore();
      }
    }

    // Bottom progress bar
    ctx.save();
    ctx.fillStyle = "rgba(148,163,184,0.25)";
    ctx.fillRect(0, H - 6, W, 6);
    ctx.fillStyle = accentCol;
    ctx.fillRect(0, H - 6, Math.round(W * Math.max(0, Math.min(1, frac))), 6);
    ctx.restore();
  }

  function openExportModal() {
    document.getElementById("replay-export-modal")?.remove();
    const formats = getSupportedVideoFormats();
    const modal = document.createElement("div");
    modal.id = "replay-export-modal";
    modal.style.cssText = "position:fixed;inset:0;z-index:9992;background:rgba(2,6,23,.72);display:flex;align-items:center;justify-content:center;padding:16px";
    const fmtOpts = formats.length
      ? formats.map((f, i) => `<option value="${i}">${esc(f.label)} (.${f.ext})</option>`).join("")
      : `<option value="">${esc(t("replayExpNoCodec", "MediaRecorder unsupported in this browser"))}</option>`;
    modal.innerHTML = `
      <div class="modal-card" style="width:min(460px,95vw)">
        <div class="modal-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;font-size:14px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("camera", 16) : ""}${esc(t("replayExpTitle", "Export Replay Animation"))}</h3>
          <button type="button" class="btn xs" id="rexp-x">✕</button>
        </div>
        <div style="padding:14px 16px;display:flex;flex-direction:column;gap:10px;font-size:12.5px">
          <p class="hint" style="margin:0">${esc(t("replayExpHint", "Renders topology changes, outages, and recoveries directly in your browser (no server load or ffmpeg required)."))}</p>
          <div class="row-2">
            <div class="field">
              <label>${esc(t("replayExpRange", "Time Range"))}</label>
              <select id="rexp-range">
                <option value="1">1h</option>
                <option value="6">6h</option>
                <option value="12">12h</option>
                <option value="24" selected>24h</option>
              </select>
            </div>
            <div class="field">
              <label>${esc(t("replayExpDur", "Video Length"))}</label>
              <select id="rexp-dur">
                <option value="6">6s</option>
                <option value="10" selected>10s</option>
                <option value="15">15s</option>
                <option value="20">20s</option>
                <option value="30">30s</option>
              </select>
            </div>
          </div>
          <div class="field">
            <label>${esc(t("replayExpFmt", "Format"))}</label>
            <select id="rexp-fmt">${fmtOpts}</select>
          </div>
          <label class="check-row"><input type="checkbox" id="rexp-hdr" checked /><span>${esc(t("replayExpHdr", "Include timestamp & online/offline status bar"))}</span></label>
          <label class="check-row"><input type="checkbox" id="rexp-ev" checked /><span>${esc(t("replayExpEv", "Include live outage & recovery event overlay"))}</span></label>
          <div id="rexp-prog-wrap" style="display:none;flex-direction:column;gap:5px">
            <div style="height:8px;border-radius:999px;background:var(--surface);border:1px solid var(--border);overflow:hidden">
              <div id="rexp-prog-bar" style="height:100%;width:0%;background:var(--accent,#38bdf8);transition:width .15s"></div>
            </div>
            <div id="rexp-prog-txt" class="hint" style="font-size:11.5px"></div>
          </div>
          <div style="display:flex;justify-content:flex-end;gap:8px;padding-top:8px;border-top:1px solid var(--border)">
            <button type="button" class="btn xs" id="rexp-cancel">${esc(t("v24CloseBtn", "Close"))}</button>
            <button type="button" class="btn xs primary" id="rexp-go" ${formats.length ? "" : "disabled"}>${esc(t("replayExpBtn", "Render & Download"))}</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(modal);

    let cancelled = false;
    const close = () => { cancelled = true; modal.remove(); };
    modal.querySelector("#rexp-x")?.addEventListener("click", close);
    modal.querySelector("#rexp-cancel")?.addEventListener("click", close);

    modal.querySelector("#rexp-go")?.addEventListener("click", async () => {
      const svgEl = byId("svg");
      if (!svgEl || !formats.length) return;
      const fmt = formats[Number(modal.querySelector("#rexp-fmt")?.value || 0)] || formats[0];
      const hours = Number(modal.querySelector("#rexp-range")?.value || 24);
      const durSec = Number(modal.querySelector("#rexp-dur")?.value || 10);
      const showHeader = Boolean(modal.querySelector("#rexp-hdr")?.checked);
      const showEvents = Boolean(modal.querySelector("#rexp-ev")?.checked);

      const goBtn = modal.querySelector("#rexp-go");
      const progWrap = modal.querySelector("#rexp-prog-wrap");
      const progBar = modal.querySelector("#rexp-prog-bar");
      const progTxt = modal.querySelector("#rexp-prog-txt");
      if (goBtn) goBtn.disabled = true;
      if (progWrap) progWrap.style.display = "flex";
      if (progTxt) progTxt.textContent = t("replayExpPrep", "Preparing frames & inlining icons…");

      setPlaying(false);
      const savedTs = replayTs;
      const savedStart = windowStart;
      const savedEnd = windowEnd;
      const wasActive = replayActive;
      replayActive = true;
      windowEnd = Date.now();
      windowStart = windowEnd - hours * 3600 * 1000;

      try {
        const rect = svgEl.getBoundingClientRect();
        const W = 1280;
        const H = Math.max(540, Math.min(900, Math.round((rect.height / Math.max(1, rect.width)) * W) || 720));
        const fps = 8;
        const totalFrames = Math.max(16, durSec * fps);
        const frameMs = Math.round(1000 / fps);

        const canvas = document.createElement("canvas");
        canvas.width = W;
        canvas.height = H;
        const ctx = canvas.getContext("2d");
        const bgCol = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim() || "#121214";

        const imgCache = await buildImageDataUriCache(svgEl);
        const stream = canvas.captureStream(fps);
        const chunks = [];
        const recorder = new MediaRecorder(stream, { mimeType: fmt.mime, videoBitsPerSecond: 3_500_000 });
        recorder.ondataavailable = (ev) => { if (ev.data && ev.data.size > 0) chunks.push(ev.data); };
        const stopped = new Promise((resolve) => { recorder.onstop = resolve; });
        recorder.start();

        for (let i = 0; i <= totalFrames; i++) {
          if (cancelled) break;
          const frac = i / totalFrames;
          replayTs = Math.round(windowStart + frac * (windowEnd - windowStart));
          updateReplayUi();
          app?.render?.();
          await new Promise((r) => requestAnimationFrame(r));

          ctx.fillStyle = bgCol;
          ctx.fillRect(0, 0, W, H);
          try {
            const im = await svgToImage(svgEl, W, H, imgCache);
            ctx.drawImage(im, 0, 0, W, H);
          } catch (_) {}
          drawOverlayHud(ctx, W, H, replayTs, frac, showHeader, showEvents);

          const pct = Math.round(frac * 100);
          if (progBar) progBar.style.width = `${pct}%`;
          if (progTxt) progTxt.textContent = `${t("replayExpRendering", "Rendering")} ${i}/${totalFrames} (${pct}%)…`;
          await new Promise((r) => setTimeout(r, frameMs));
        }

        recorder.stop();
        await stopped;

        if (!cancelled && chunks.length) {
          const blob = new Blob(chunks, { type: fmt.mime });
          const dlUrl = URL.createObjectURL(blob);
          const a = document.createElement("a");
          const stamp = new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-");
          a.href = dlUrl;
          a.download = `lannoc-replay-${hours}h-${stamp}.${fmt.ext}`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(dlUrl), 3000);
          if (progTxt) progTxt.textContent = `✓ ${t("replayExpDone", "Download started!")}`;
          setTimeout(() => modal.remove(), 900);
        }
      } catch (err) {
        if (progTxt) progTxt.textContent = `✕ ${err?.message || err}`;
        if (goBtn) goBtn.disabled = false;
      } finally {
        windowStart = savedStart;
        windowEnd = savedEnd;
        replayTs = savedTs;
        replayActive = wasActive;
        updateReplayUi();
        app?.render?.();
      }
    });
  }

  function init(appBridge) {
    app = appBridge;
    if (!initialized) {
      initialized = true;
      bindEvents();
    }
  }

  window.LanMapReplay = {
    init,
    isActive: () => replayActive,
    getNodeStateAtReplay,
    openReplay,
    closeReplay,
    openExportModal
  };
})();
