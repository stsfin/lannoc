/* Z9 Control Center — The box Saved Views of the Operations Suite: names for searches on the map. */
(() => {
  "use strict";

  const { t, esc, ico, press, askDelete } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post, close } = window.LanMapNocSuite;
  const PATH = "/api/noc/saved-views";

  const { apply: applySavedView, startKiosk: startKioskMode } = window.LanMapSavedViews;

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
})();
