/* Z9 Control Center — Saved views: a name for a search on the map, and a wall screen (?kiosk=1) that shows them one after the other. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, toast, press, askDelete } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post, close } = window.LanMapNocSuite;
  const PATH = "/api/noc/saved-views";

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

  function draw(box) {
    box.innerHTML = `
      ${boxHead("monitor", t("savedViewsKioskTitle", "Saved Views & Kiosk / Wall-Display Mode"), t("savedViewsKioskDesc", "Save filtered map presets (e.g. Server Room, Wi-Fi APs) and auto-cycle through them on a NOC wall screen."))}
      <div class="nocp-row">
        <input type="text" id="nocp-sv-name" required placeholder="${esc(t("viewNamePh", "View name (e.g. Server Room)"))}" />
        <input type="text" id="nocp-sv-search" placeholder="${esc(t("filterSearchPh", "Filter / Search text"))}" />
        <input type="number" id="nocp-sv-sec" value="15" min="5" max="300" style="width:80px" title="${esc(t("guestSecUnit", "sec"))}" />
        <button type="button" class="btn primary xs" id="nocp-sv-add">${esc(t("saveViewBtn", "Save View"))}</button>
        <button type="button" class="btn xs" id="nocp-sv-kiosk" disabled>${ico("monitor", 12)} ${esc(t("startKioskBtn", "Start Kiosk Rotate"))}</button>
      </div>
      <div id="nocp-sv-list">${loadingText()}</div>
    `;
    const q = (sel) => box.querySelector(sel);

    function showViews(views) {
      const el = q("#nocp-sv-list");
      el.innerHTML = views.length ? `<table class="nocp-table"><tbody>${
        views.map((v, i) => `<tr><td><b>${esc(v.name)}</b></td><td><code>${esc(v.search || "*")}</code></td><td>${esc(v.kioskSeconds)} ${esc(t("guestSecUnit", "sec"))}</td><td><button type="button" class="btn xs nocp-sv-apply" data-idx="${i}">${esc(t("applyBtn", "Apply"))}</button> <button type="button" class="btn xs nocp-sv-del" data-idx="${i}" title="${esc(t("deleteBtn", "Delete"))}">✕</button></td></tr>`).join("")
      }</tbody></table>` : `<span class="hint">${esc(t("noSavedViews", "No saved views yet."))}</span>`;
      el.querySelectorAll(".nocp-sv-apply").forEach((b) => {
        b.onclick = () => { close(); document.getElementById("tab-map").click(); applySavedView(views[Number(b.dataset.idx)]); };
      });
      el.querySelectorAll(".nocp-sv-del").forEach((b) => press(b, async () => {
        const v = views[Number(b.dataset.idx)];
        if (await askDelete(v.name)) showViews((await post(PATH, { action: "delete", id: v.id })).views);
      }));
      q("#nocp-sv-kiosk").disabled = false;
      q("#nocp-sv-kiosk").onclick = () => { close(); document.getElementById("tab-map").click(); startKioskMode(views); };
    }

    press(q("#nocp-sv-add"), async () => {
      const name = q("#nocp-sv-name"), sec = q("#nocp-sv-sec");
      if (![name, sec].every((f) => f.reportValidity())) return;
      showViews((await post(PATH, { action: "add", view: { name: name.value.trim(), search: q("#nocp-sv-search").value.trim(), kioskSeconds: Number(sec.value || 15) } })).views);
      name.value = q("#nocp-sv-search").value = "";
    });
    get(PATH).then((d) => showViews(d.views || [])).catch((e) => { q("#nocp-sv-list").innerHTML = redText(e.message); });
  }

  addBox("views", 10, draw);

  // ?kiosk=1 shows the saved views in turn, or the wallboard when there are none. ?wallboard=1 always means the wallboard.
  window.addEventListener("lanmap:ready", () => {
    const qs = new URLSearchParams(window.location.search);
    if (qs.get("kiosk") !== "1" || qs.get("wallboard") || /^#(?:wallboard|kiosk)/i.test(window.location.hash)) return;
    get(PATH).then((d) => {
      if ((d.views || []).length) startKioskMode(d.views);
      else window.LanMapWallboardMode.openFromAddress();
    }).catch((e) => toast(trMsg(e.message), "err"));
  });

  window.LanMapSavedViews = { apply: applySavedView, startKiosk: startKioskMode, stopKiosk: stopKioskMode };
})();
