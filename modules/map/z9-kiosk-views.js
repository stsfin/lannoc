/* Z9 Control Center — A saved view on the map, and the wall screen (?kiosk=1) that shows the saved views one after the other. */
(() => {
  "use strict";

  const { t, esc, trMsg, toast, fetchJson, authHeaders } = window.LanMapCore;

  // The search and the group of devices as the map's own fields have them.
  function setField(id, value, event) {
    const el = document.getElementById(id);
    if (el.value === value) return;
    el.value = value;
    el.dispatchEvent(new Event(event, { bubbles: true }));
  }
  function applySavedView(v) {
    setField("search", v.search || "", "input");
    setField("filter-cat", v.category || "all", "change");
  }

  let kiosk = null;  // { timer, before }: the wall screen that is on, and the search from before it

  function stopKioskMode() {
    if (!kiosk) return;
    clearTimeout(kiosk.timer);
    const { before } = kiosk;
    kiosk = null;
    document.getElementById("nocp-kiosk-bar").remove();
    document.querySelector("header").style.display = "";
    applySavedView(before);
  }

  function startKioskMode(saved) {
    stopKioskMode();
    const views = saved.length ? saved : [{ name: t("defaultViewName", "Overview") }];
    kiosk = { timer: 0, before: { search: document.getElementById("search").value, category: document.getElementById("filter-cat").value } };
    document.querySelector("header").style.display = "none";
    const bar = document.createElement("div");
    bar.id = "nocp-kiosk-bar";
    bar.className = "nocp-kiosk-bar";
    bar.innerHTML = `<span id="nocp-kiosk-label"></span><button type="button" class="btn xs" id="nocp-kiosk-exit">${esc(t("exitKiosk", "Exit Kiosk (Esc)"))}</button>`;
    document.body.appendChild(bar);
    bar.querySelector("#nocp-kiosk-exit").onclick = stopKioskMode;
    const show = (i) => {
      const v = views[i];
      applySavedView(v);
      bar.querySelector("#nocp-kiosk-label").textContent = `📺 ${t("kioskActive", "Kiosk")}: ${v.name} (${i + 1}/${views.length})`;
      if (views.length > 1) kiosk.timer = setTimeout(() => show((i + 1) % views.length), Math.max(5, Number(v.kioskSeconds || 15)) * 1000);
    };
    show(0);
  }

  document.addEventListener("keydown", (e) => { if (e.key === "Escape") stopKioskMode(); });

  // ?kiosk=1 shows the saved views in turn, or the wallboard when there are none. ?wallboard=1 always means the wallboard.
  function startFromAddress() {
    const qs = new URLSearchParams(window.location.search);
    if (qs.get("kiosk") !== "1" || qs.get("wallboard") || /^#(?:wallboard|kiosk)/i.test(window.location.hash)) return;
    fetchJson("/api/noc/saved-views", { headers: authHeaders() }).then((d) => {
      if ((d.views || []).length) startKioskMode(d.views);
      else window.LanMapFeatures.open("wallboard", () => window.LanMapWallboardMode.openFromAddress());
    }).catch((e) => toast(trMsg(e.message), "err"));
  }

  window.LanMapSavedViews = { apply: applySavedView, startKiosk: startKioskMode, stopKiosk: stopKioskMode };
  startFromAddress();
})();
