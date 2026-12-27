/* Z9 Control Center — The window that finds devices on the map from a question in plain words. */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders, postJson, serverText } = window.LanMapCore;

  // Dims every other device until the user presses the button at the bottom of the map.
  function showOnMap(ids, text) {
    document.getElementById("nlq-clear")?.remove();
    window.LanMapApp?.highlight?.(ids);
    if (!ids) return;
    const b = document.createElement("button");
    b.type = "button";
    b.id = "nlq-clear";
    b.className = "btn primary";
    b.style.cssText = "position:fixed;left:50%;bottom:70px;transform:translateX(-50%);z-index:900";
    b.textContent = `${text} · ${t("v26ShowAllBtn", "Show All")}`;
    b.addEventListener("click", () => showOnMap(null));
    document.body.appendChild(b);
  }

  function openNlMapQueryModal() {
    document.getElementById("v51-nlq-modal")?.remove();
    const bd = document.createElement("div");
    bd.id = "v51-nlq-modal";
    bd.style.cssText = "position:fixed;inset:0;z-index:9980;background:rgba(5,10,20,.82);display:flex;align-items:center;justify-content:center;padding:16px";
    bd.innerHTML = `
      <div class="modal-card" style="width:min(640px,94vw)">
        <div class="modal-head">
          <h3>${ico("search", 16)} ${esc(t("v51NlqTitle", "Natural-Language Map Filter"))}</h3>
          <button type="button" class="btn xs" id="v51-nlq-x">✕</button>
        </div>
        <div style="padding:14px;display:flex;flex-direction:column;gap:8px">
          <input id="v51-nlq-in" type="text" placeholder="${esc(t("v51NlqPh", "e.g. Show offline devices, Highlight VLAN 20, Find all switches…"))}" style="width:100%;box-sizing:border-box" />
          <button type="button" class="btn xs primary" id="v51-nlq-go" style="align-self:flex-start">${esc(t("v51NlqBtn", "Query & Highlight on Map"))}</button>
          <div id="v51-nlq-out" class="hint" style="font-size:12px"></div>
        </div>
      </div>
    `;
    document.body.appendChild(bd);
    bd.querySelector("#v51-nlq-x")?.addEventListener("click", () => bd.remove());
    bd.addEventListener("click", (e) => { if (e.target === bd) bd.remove(); });
    bd.querySelector("#v51-nlq-go")?.addEventListener("click", async () => {
      const out = bd.querySelector("#v51-nlq-out");
      out.textContent = t("loadingWord", "Loading...");
      try {
        const r = await postJson("/api/v51/ai/map-query", { query: bd.querySelector("#v51-nlq-in").value }, authHeaders());
        const head = r.count ? serverText(r.partly ? "nlqPartly" : "nlqFound", r.partly ? "No device has everything you asked for. {n} of {total} have a part of it." : "{n} of {total} devices found", { n: r.count, total: r.total }) : t("v69MobNoDev", "No matching devices.");
        out.innerHTML = `<b>${esc(head)}</b>${r.summary ? `<br/>${esc(r.summary)}` : ""}<br/>${(r.labels || []).map((x) => `<span class="badge" style="margin:2px">${esc(x)}</span>`).join("")}`;
        if (r.count) {
          document.getElementById("tab-map")?.click();
          showOnMap(r.matchedIds, head);
        }
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  window.LanMapMapQuery = { open: openNlMapQueryModal };
})();
