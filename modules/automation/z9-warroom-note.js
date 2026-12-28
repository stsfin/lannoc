/* Z9 Control Center — The note over the map about an outage in the war room (its card is on Audit: z9-warroom.js). */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, serverText, moreRows } = window.LanMapCore;

  function draw(d) {
    const mapView = document.getElementById("map-view");
    if (!mapView) return;
    let bar = document.getElementById("v53-map-warroom-overlay");
    const hasStuff = d.active || (d.locks || []).length > 0;  // old notes stay on the card, not over the map
    if (!hasStuff) {
      if (bar) bar.remove();
      return;
    }
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "v53-map-warroom-overlay";
      bar.style.cssText = "position:absolute;top:12px;right:14px;z-index:30;max-width:340px;background:var(--panel2);border:1.5px solid #ef4444;border-radius:12px;padding:10px 12px;box-shadow:0 12px 32px rgba(0,0,0,.45);font-size:12px;color:var(--text)";
      mapView.appendChild(bar);
    }
    const inc = d.incident;
    const lockHtml = (d.locks || []).map((l) => `<div style="font-size:11px;color:var(--amber,#f59e0b)">${ico("lock", 12)} ${esc(serverText("wrLocked", "{device} is locked by {owner} ({min} min left).", { device: l.nodeLabel, owner: l.owner, min: Math.max(1, Math.round(l.remainingSec / 60)) }))}</div>`).join("");
    const noteHtml = (d.notes || []).slice(0, 4).map((n) => `<div style="font-size:11px;margin-top:3px;cursor:pointer" data-wr-jump="${esc(n.nodeId)}">${ico("pin", 12)} <b>${esc(n.nodeLabel)}</b>: ${esc(n.text)} <span class="hint">${window.LanMapPeople.tag(n.author)}</span></div>`).join("") + moreRows((d.notes || []).length, 4);
    bar.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px">
        <b style="color:var(--red,#ef4444)">${ico("alert", 14)} ${inc ? esc(inc.title) : esc(t("v53WrTitle", "Live Incident War Room"))}</b>
        ${inc ? `<span class="badge" style="background:#dc2626;color:#fff;font-size:10px">${esc(inc.owner)}</span>` : ""}
      </div>
      ${lockHtml}
      ${noteHtml}
    `;
    bar.querySelectorAll("[data-wr-jump]").forEach((el) => {
      el.addEventListener("click", () => {
        const nid = el.dataset.wrJump;
        if (nid && window.LanMapApp?.setSelected) {
          window.LanMapApp.setSelected({ kind: "node", id: nid });
          window.LanMapApp.render?.();
          window.LanMapApp.renderInspector?.();
        }
      });
    });
  }

  // An outage that somebody else opened shows on the map without a click.
  const lookAtWarRoom = () => {
    if (document.hidden || window.LanMapApp?.getActiveTab?.() !== "map") return;
    fetchJson("/api/v53/warroom").then(draw).catch(() => {});
  };

  function boot() {
    setInterval(lookAtWarRoom, 30000);
    setTimeout(lookAtWarRoom, 900);
    document.getElementById("tab-map")?.addEventListener("click", () => setTimeout(lookAtWarRoom, 50));
    window.addEventListener("lanmap:signed-in", lookAtWarRoom);
    window.addEventListener("lanmap:langchange", lookAtWarRoom);
  }

  window.LanMapWarRoomNote = { draw };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
