/* Z9 Control Center — The floor buttons at the left edge of the map, highest floor first. They set the floor filter of the map. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;

  // Above or below the ground: "3F" and "Kerros 3" are 3; "B1", "K1" and "-1" are -1. null without a number.
  function levelOf(floor) {
    const num = floor.match(/-?\d+/);
    if (!num) return null;
    const n = parseInt(num[0], 10);
    return n > 0 && /^\s*(b|k|ug|basement|cellar|kellari|källare|keller)[\s.]*\d/i.test(floor) ? -n : n;
  }

  // What fits on a round button: a short name as it is, else its number.
  const shortOf = (floor) => (floor.length <= 3 ? floor : floor.match(/-?\d+/)?.[0].slice(0, 3) || floor.slice(0, 3));

  function draw() {
    const app = window.LanMapApp;
    const host = document.getElementById("canvas-wrap");
    if (!app?.getNodeFloorKey || !host) return;
    const floors = new Map();
    (app.getData?.()?.nodes || []).forEach((n) => {
      const key = app.getNodeFloorKey(n);  // "Building · Floor", like the floor filter of the map
      if (!key) return;
      if (!floors.has(key)) floors.set(key, { total: 0, offline: 0, floor: String(n.floor || key).trim() });
      const st = floors.get(key);
      st.total += 1;
      if (app.getNodeOnlineState(n) === false) st.offline += 1;
    });

    let el = document.getElementById("v55-floor-elevator");
    if (floors.size < 2) {
      el?.classList.add("hidden");
      return;
    }
    if (!el) {
      el = document.createElement("div");
      el.id = "v55-floor-elevator";
      host.appendChild(el);
    }
    el.classList.remove("hidden");

    const keys = [...floors.keys()].sort((a, b) => {
      const la = levelOf(floors.get(a).floor), lb = levelOf(floors.get(b).floor);
      return la !== null && lb !== null && la !== lb ? lb - la : b.localeCompare(a);
    });
    const dot = (offline) => (offline > 0 ? `<span class="v55-fl-alert-dot"></span>` : "");
    const wanted = app.getFloorFilter();
    const active = floors.has(wanted) ? wanted : "all";
    const stop = (key, title, text) => `<button type="button" class="v55-fl-stop ${active === key ? "active" : ""}" data-fl="${esc(key)}" title="${esc(title)}">${text}</button>`;
    el.innerHTML = `
      <button type="button" class="v55-fl-trigger" title="${esc(t("v55FloorsTitle", "Floors"))}">
        <span class="fl-sub">${esc(t("v55FloorsLbl", "Floors"))}</span>
        <span>${active === "all" ? floors.size : esc(shortOf(floors.get(active).floor))}</span>
        ${dot([...floors.values()].filter((v) => v.offline).length)}
      </button>
      <div class="v55-fl-rail">
        ${stop("all", t("v55FlAll", "All Floors"), esc(t("v55FlAllShort", "All")))}
        ${keys.map((key) => {
          const { total, offline, floor } = floors.get(key);
          return `<div class="v55-fl-shaft"></div>${stop(key, `${key} (${total - offline}/${total})`, esc(shortOf(floor)) + dot(offline))}`;
        }).join("")}
      </div>
    `;
    el.querySelector(".v55-fl-trigger").addEventListener("click", () => el.classList.toggle("open"));
    el.querySelectorAll(".v55-fl-stop").forEach((b) => b.addEventListener("click", () => {
      el.classList.remove("open");
      app.setFloorFilter(b.dataset.fl);  // the map draws itself anew, and then this
    }));
  }

  function addStyles() {
    const st = document.createElement("style");
    st.textContent = `
      #v55-floor-elevator{
        position:absolute;left:14px;top:50%;transform:translateY(-50%);z-index:30;
        display:flex;flex-direction:column;align-items:center;
        background:var(--panel,#111827);border:1px solid var(--border,#334155);
        border-radius:999px;padding:6px;box-shadow:0 10px 30px rgba(0,0,0,.45);
        transition:all .28s cubic-bezier(.22,1,.36,1);
      }
      #v55-floor-elevator.hidden{display:none!important}
      .v55-fl-trigger{
        width:44px;height:44px;border-radius:50%;border:1.5px solid var(--accent,#38bdf8);
        background:var(--surface,#0f172a);color:var(--text,#e2e8f0);
        display:flex;flex-direction:column;align-items:center;justify-content:center;
        font-size:10px;font-weight:700;cursor:pointer;position:relative;line-height:1.05;
        transition:transform .2s ease,background .2s ease;
      }
      .v55-fl-trigger .fl-sub{font-size:8.5px;color:var(--accent,#38bdf8);text-transform:uppercase;letter-spacing:.04em}
      .v55-fl-alert-dot{position:absolute;top:2px;right:2px;width:8px;height:8px;border-radius:50%;background:#ef4444;box-shadow:0 0 0 2px var(--panel,#111827)}
      .v55-fl-rail{
        display:flex;flex-direction:column;align-items:center;gap:0;
        max-height:0;opacity:0;overflow:hidden;margin-top:0;
        transition:max-height .32s cubic-bezier(.22,1,.36,1),opacity .22s ease,margin-top .22s ease;
      }
      #v55-floor-elevator:hover .v55-fl-rail,
      #v55-floor-elevator.open .v55-fl-rail{
        max-height:420px;opacity:1;margin-top:8px;
      }
      .v55-fl-shaft{width:2px;height:10px;background:var(--border,#334155)}
      .v55-fl-stop{
        width:36px;height:36px;border-radius:50%;border:1.5px solid var(--border,#334155);
        background:var(--surface,#0f172a);color:var(--text,#e2e8f0);
        font-size:11px;font-weight:700;cursor:pointer;position:relative;
        display:flex;align-items:center;justify-content:center;
        transition:all .16s ease;
      }
      .v55-fl-stop:hover{border-color:var(--accent,#38bdf8);transform:scale(1.08)}
      .v55-fl-stop.active{background:var(--accent,#38bdf8);color:#0b101b;border-color:var(--accent,#38bdf8)}
      body.ln-wallboard-active #v55-floor-elevator{left:14px}
    `;
    document.head.appendChild(st);
  }

  function boot() {
    addStyles();
    const layer = document.getElementById("nodes-layer");
    let timer = 0;
    if (layer) new MutationObserver(() => { clearTimeout(timer); timer = setTimeout(draw, 60); }).observe(layer, { childList: true });
    window.addEventListener("lanmap:langchange", draw);
    setTimeout(draw, 750);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
