/* Z9 Control Center — Plays the recording of a Remote Desktop session, in the session log. The server sends it in parts of about a minute,
 * each beginning with a whole picture. */
(() => {
  "use strict";

  const { t, esc, ico, rmmHeaders, fetchJson } = window.Z9Core;
  const STEP_MS = 100;

  const picture = (b64) => new Promise((resolve) => {
    const im = new Image();
    im.onload = () => resolve(im);
    im.onerror = () => resolve(null);
    im.src = `data:image/jpeg;base64,${b64}`;
  });
  const clock = (sec) => `${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, "0")}`;

  function mount(box, id) {
    box.innerHTML = `
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
        <button type="button" class="btn xs primary" data-play></button>
        <select class="btn xs" data-speed><option value="1">1×</option><option value="4" selected>4×</option><option value="16">16×</option></select>
        <input type="range" data-seek min="0" max="1000" value="0" style="flex:1;min-width:120px" />
        <span class="hint" data-time style="margin:0;font-size:11px"></span>
        <button type="button" class="btn xs" data-full>${esc(t("rdWinFullscreen", "Fullscreen"))}</button>
      </div>
      <canvas data-screen style="display:block;max-width:100%;max-height:60vh;margin:auto;background:#000;border-radius:8px"></canvas>
      <div class="hint" data-msg style="margin:4px 0 0"></div>`;
    const $ = (name) => box.querySelector(`[data-${name}]`);
    const play = $("play"), seek = $("seek"), screen = $("screen"), pen = screen.getContext("2d");
    let frames = [], at = 0, next = null, total = 0, pos = 0, playing = false, closed = false;
    let turn = 0; // a jump makes the work that is still going on worthless

    function label() {
      play.innerHTML = playing ? esc(t("rmmGrpPlPause", "Pause")) : `${ico("play", 11)} ${esc(t("slogPlPlay", "Play"))}`;
      $("time").textContent = `${clock(pos)} / ${clock(total)}`;
      seek.value = String(total ? Math.round((pos / total) * 1000) : 0);
    }
    async function load(from, mine) {
      const r = await fetchJson(`/api/v56/rmm-agent/session-log/recording?id=${encodeURIComponent(id)}&t=${from}`, { headers: rmmHeaders() });
      if (mine !== turn) return;
      ({ frames, next, total } = r);
      at = 0;
    }
    async function draw(row) {
      const [whole, ...tiles] = await Promise.all([row.f ? picture(row.f) : null, ...(row.tiles || []).map((x) => picture(x.b64))]);
      if (whole) {
        if (screen.width !== whole.naturalWidth || screen.height !== whole.naturalHeight) Object.assign(screen, { width: whole.naturalWidth, height: whole.naturalHeight });
        pen.drawImage(whole, 0, 0);
      }
      tiles.forEach((im, i) => { const x = row.tiles[i]; if (im) pen.drawImage(im, x.x || 0, x.y || 0, x.w || im.naturalWidth, x.h || im.naturalHeight); });
    }
    async function show(mine) {
      while (mine === turn) {
        if (at < frames.length && frames[at].t <= pos) { await draw(frames[at]); at += 1; }
        else if (at >= frames.length && next !== null && next <= pos) await load(next, mine);
        else break;
      }
      if (mine === turn) label();
    }
    function failed(e) {
      playing = false;
      label();
      $("msg").textContent = e.message;
    }
    async function run() {
      const mine = turn;
      let last = performance.now();
      while (playing && mine === turn && !closed) {
        const now = performance.now();
        pos = Math.min(total, pos + ((now - last) / 1000) * Number($("speed").value));
        last = now;
        await show(mine);
        if (mine === turn && pos >= total) { playing = false; label(); }
        await new Promise((r) => setTimeout(r, STEP_MS));
      }
    }
    async function jump(to) {
      const mine = ++turn;
      pos = to;
      $("msg").textContent = "";
      await load(to, mine);
      await show(mine);
    }
    $("full").addEventListener("click", () => screen.requestFullscreen().catch(failed));
    play.addEventListener("click", async () => {
      playing = !playing;
      label();
      if (!playing) { turn += 1; return; }
      try {
        if (pos >= total) await jump(0);
        await run();
      } catch (e) { failed(e); }
    });
    seek.addEventListener("change", () => { playing = false; jump((Number(seek.value) / 1000) * total).catch(failed); });
    label();
    jump(0).catch(failed);
    return { stop() { closed = true; playing = false; turn += 1; } };
  }

  window.Z9RdPlayback = { mount };
})();
