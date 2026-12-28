/* Z9 Control Center — Remote Desktop, the picture that comes through the server: JPEG images, changed tiles or H.264/VP8/VP9 video, with its quality and frame rate. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const LEVELS = ["low", "balanced", "high", "full"];
  const SLOW_MS = 1800; // three pictures in a row that take longer to arrive: one quality step down
  const CODECS = { h264: "avc1.42E01F", vp8: "vp8", vp9: "vp09.00.10.08" };

  const saved = (key, fallback) => { try { return localStorage.getItem(key) || fallback; } catch (_) { return fallback; } };
  const save = (key, value) => { try { localStorage.setItem(key, value); } catch (_) {} };
  const loadJpeg = (b64) => new Promise((resolve) => {
    const im = new Image();
    im.onload = () => resolve(im);
    im.onerror = () => resolve(null);
    im.src = `data:image/jpeg;base64,${b64}`;
  });

  function picture(rd) {
    const { $, img } = rd;
    // The whole screen: tiles and video are drawn into it, and the image shows it.
    const screen = document.createElement("canvas"), pen = screen.getContext("2d");
    let whole = false; // whether it holds a full picture yet, for the tiles to change

    const pill = $("v78-rd-codec-pill");
    // What the picture is sent as. While the live video runs, the pictures from the server go on behind it.
    rd.codec = (label, live = false) => {
      if (rd.liveVideo && !live && label) return;
      pill.textContent = label;
      pill.style.display = label ? "" : "none";
    };
    function draw(source, w, h) {
      if (screen.width !== w || screen.height !== h) { screen.width = w; screen.height = h; }
      pen.drawImage(source, 0, 0);
      whole = true;
    }
    function show(src) {
      img.src = src;
      if (!rd.liveVideo) img.style.display = "block";
      rd.placeholder("");
    }

    let decoder = null, decodes = "";
    function closeDecoder() {
      try { if (decoder && decoder.state !== "closed") decoder.close(); } catch (_) {}
      decoder = null;
    }
    function decoderFor(name) {
      if (typeof VideoDecoder !== "function") return null;
      const codec = CODECS[name] || CODECS.h264;
      if (decoder && decodes === codec && decoder.state === "configured") return decoder;
      closeDecoder();
      try {
        const mine = new VideoDecoder({
          output(frame) {
            try {
              if (decoder !== mine) return;
              draw(frame, frame.displayWidth, frame.displayHeight);
              show(screen.toDataURL("image/jpeg", 0.9));
            } finally { frame.close(); }
          },
          error() { if (decoder === mine) decoder = null; },
        });
        const cfg = name === "h264"
          ? { codec, avc: { format: "annexb" }, optimizeForLatency: true }
          : { codec, optimizeForLatency: true };
        mine.configure(cfg);
        decoder = mine;
        decodes = codec;
      } catch (_) {}
      return decoder;
    }
    // wait: something is drawn over the video after this, so it must be on the screen first.
    async function decode(p, wait, tag) {
      const name = p.video_codec || "h264", dec = decoderFor(name);
      if (!dec) return;
      try {
        const now = performance.now() * 1000;
        p.video_chunks.forEach((c, i) => dec.decode(new EncodedVideoChunk({
          type: c.key ? "key" : "delta", timestamp: now + i, data: Uint8Array.from(atob(c.b64), (x) => x.charCodeAt(0)),
        })));
        rd.codec(`${name.toUpperCase()}${p.hw_encoder ? ` (${p.hw_encoder})` : ""}${p.actual_fps > 0 ? ` · ${t("v88RdFpsN", "{n} FPS", { n: Math.round(p.actual_fps) })}` : ""}${tag}`);
        if (wait) await dec.flush();
      } catch (_) {} // a piece without its key frame
    }

    // --- Quality and frame rate, remembered in this browser ---
    const qualities = rd.body.querySelectorAll(".v56-rd-q"), fpsPick = rd.body.querySelector(".v88-rd-fps");
    let quality = "", slow = 0;
    function setQuality(level) {
      quality = LEVELS.includes(level) ? level : "balanced";
      qualities.forEach((s) => { s.value = quality; });
    }
    setQuality(saved("lanmap.rdQuality", "balanced"));
    qualities.forEach((s) => s.addEventListener("change", () => {
      setQuality(s.value);
      save("lanmap.rdQuality", quality);
      rd.send({ type: "quality", level: quality });
      rd.focus();
    }));
    rd.fps = Math.max(8, Math.min(60, Number(saved("lanmap.rdFps", 30)) || 30));
    fpsPick.value = String(rd.fps);
    fpsPick.addEventListener("change", () => {
      rd.fps = Number(fpsPick.value) || 30;
      save("lanmap.rdFps", String(rd.fps));
      rd.send({ type: "fps", fps: rd.fps });
      rd.focus();
    });
    // For this session only: the choice above stays as it is.
    function watchSpeed(ms) {
      slow = ms > SLOW_MS && quality !== LEVELS[0] ? slow + 1 : 0;
      if (slow < 3) return;
      slow = 0;
      setQuality(LEVELS[LEVELS.indexOf(quality) - 1]);
      rd.send({ type: "quality", level: quality });
    }

    return {
      // The endpoint is there: tell it what this browser wants and can show.
      async connected() {
        if (quality !== "balanced") rd.send({ type: "quality", level: quality });
        rd.send({ type: "fps", fps: rd.fps });
        if (typeof VideoDecoder !== "function" || typeof VideoDecoder.isConfigSupported !== "function") return;
        try {
          for (const [codec, config] of Object.entries(CODECS)) {
            const testCfg = codec === "h264"
              ? { codec: config, avc: { format: "annexb" }, hardwareAcceleration: "prefer-hardware", optimizeForLatency: true }
              : { codec: config, hardwareAcceleration: "prefer-hardware", optimizeForLatency: true };
            const can = await VideoDecoder.isConfigSupported(testCfg);
            if (can?.supported) { rd.send({ type: "codec", codec }); return; }
          }
        } catch (_) {}
      },
      async apply(p, ms) {
        const tiles = Array.isArray(p.tiles) && p.tiles.length > 0;
        const tag = rd.overWs() ? " · WS" : "";
        const fresh = typeof p.frame_seq === "number" && p.frame_seq > rd.frameSeq;
        if (typeof p.frame_seq === "number") rd.frameSeq = p.frame_seq;
        // The endpoint sends a whole picture after the video when its encoder had nothing ready: that one is newer.
        if (p.video_chunks?.length) await decode(p, tiles || Boolean(p.frame_b64), tag);
        if (p.frame_b64) {
          const im = await loadJpeg(p.frame_b64);
          if (im) draw(im, im.naturalWidth, im.naturalHeight);
          if (!tiles) show(`data:image/jpeg;base64,${p.frame_b64}`);
          rd.codec(`JPEG${tag}`);
        }
        if (tiles && whole) {
          for (const [tile, im] of await Promise.all(p.tiles.map(async (x) => [x, await loadJpeg(x.b64)]))) {
            if (im) pen.drawImage(im, Number(tile.x || 0), Number(tile.y || 0), Number(tile.w || im.naturalWidth), Number(tile.h || im.naturalHeight));
          }
          show(screen.toDataURL("image/jpeg", 0.92));
          rd.codec(`Tiles${tag}`);
        }
        if (fresh) watchSpeed(ms);
      },
      reset() {
        whole = false;
        closeDecoder();
        img.style.display = "none";
        rd.codec("");
      },
      close: closeDecoder,
    };
  }

  window.LanMapRemoteDesktopParts.picture = picture;
})();
