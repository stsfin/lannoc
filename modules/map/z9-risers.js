/* Z9 Control Center — Links between floors or buildings: the buttons on the map, and the window where they are made. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, toast, drawCard, askDelete, openModal } = window.Z9Core;

  const guard = (fn) => async (ev) => { try { await fn(ev); } catch (e) { toast(e.message, "err"); } };

  function jumpToFloorNode(floor, nodeId) {
    document.getElementById("tab-map")?.click();
    if (floor) {
      const pill = Array.from(document.querySelectorAll("#floor-tabs-bar .floor-tab-pill"))
        .find((b) => b.dataset.floor === floor);
      if (pill) pill.click();
    }
    setTimeout(() => window.Z9Jump.toDevice(nodeId), 120);
  }

  // On a narrow map each button takes a line of its own, and six of them would cover the devices.
  const room = () => (document.getElementById("canvas-wrap")?.clientWidth >= 1000 ? 6 : 2);
  let risers = [];

  async function renderMapRiserStrip() {
    try {
      risers = (await fetchJson("/api/v43/risers")).risers || [];
      drawStrip();
    } catch (_) {}
  }

  let shown = 0;
  function drawStrip() {
    const mapView = document.getElementById("map-view");
    if (!mapView) return;
    let strip = document.getElementById("v43-riser-strip");
    if (!risers.length) {
      if (strip) strip.remove();
      return;
    }
    if (!strip) {
      strip = document.createElement("div");
      strip.id = "v43-riser-strip";
      strip.style.cssText = "display:flex;gap:6px;flex-wrap:wrap";
      // Above the bookmarks and the legend, in the box that stacks them: on its own it covered the legend.
      (document.getElementById("bottom-left-dock") || mapView).prepend(strip);
    }
    shown = room();
    strip.innerHTML = risers.slice(0, shown).map((r) => `
      <button type="button" class="btn xs v43-riser-jump" data-floor="${esc(r.toFloor)}" data-nid="${esc(r.toNodeId)}" title="${esc(r.medium)} ${esc(r.speed)}" style="background:var(--panel);border-color:var(--accent)">
        🏢 ${esc(r.fromFloor || r.fromLabel)} → ${esc(r.toFloor || "")}: <b>${esc(r.toLabel)}</b> ↗
      </button>`).join("") + (risers.length > shown ? `<button type="button" class="btn xs" id="v43-riser-all" title="${esc(t("commonRisersTitle", "Multi-Floor & Multi-Building Riser Links"))}" style="background:var(--panel)">+${risers.length - shown}</button>` : "");
    strip.querySelector("#v43-riser-all")?.addEventListener("click", openRisersModal);
    strip.querySelectorAll(".v43-riser-jump").forEach((b) => {
      b.addEventListener("click", () => jumpToFloorNode(b.dataset.floor, b.dataset.nid));
    });
  }

  async function openRisersModal() {
    const m = openModal("v43-risers-modal", `🏢 ${esc(t("commonRisersTitle", "Multi-Floor & Multi-Building Riser Links"))}`, `<div class="hint">${esc(t("commonLoading", "Loading…"))}</div>`);
    const body = m.querySelector(".modal-card > div:last-child");
    const refresh = async (fresh) => {
      try {
        const d = await fetchJson("/api/v43/risers");
        const nodeOpts = (d.nodes || []).map((n) => `<option value="${esc(n.id)}">${esc(n.label)}${n.floor ? ` (${esc(n.floor)})` : ""}</option>`).join("");
        const rows = (d.risers || []).map((r) => `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:8px 10px;border:1px solid var(--border);border-radius:8px;margin-bottom:6px;background:var(--surface,var(--panel-2))">
            <div style="font-size:12px">
              <b>${esc(r.label || `${r.fromFloor} ↔ ${r.toFloor}`)}</b>
              ${r.auto ? `<span class="badge">${esc(t("autoWord", "Auto"))}</span>` : ""}
              <div class="hint" style="font-size:11px">${esc(r.fromLabel)} (${esc(r.fromFloor || "–")}) ⇄ ${esc(r.toLabel)} (${esc(r.toFloor || "–")}) · ${esc(r.medium)} ${esc(r.speed)}</div>
            </div>
            <div style="display:flex;gap:5px">
              <button type="button" class="btn xs v43-r-go" data-floor="${esc(r.fromFloor)}" data-nid="${esc(r.fromNodeId)}">↗ ${esc(r.fromFloor)}</button>
              <button type="button" class="btn xs v43-r-go" data-floor="${esc(r.toFloor)}" data-nid="${esc(r.toNodeId)}">↗ ${esc(r.toFloor)}</button>
              ${r.auto ? "" : `<button type="button" class="btn xs danger v43-r-del" data-id="${esc(r.id)}" data-name="${esc(r.label || `${r.fromFloor} ↔ ${r.toFloor}`)}">✕</button>`}
            </div>
          </div>`).join("") || `<div class="hint">${esc(t("riserEmpty", "No vertical riser links defined yet. Add a riser below to jump between floors or buildings."))}</div>`;

        drawCard(body, `
          <div class="hint" style="margin-bottom:10px">${esc(t("riserSub", "Connect core switches and routers across floors or buildings with 1-click vertical riser portal jumps."))}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;padding:10px;border:1px solid var(--border);border-radius:8px">
            <select id="v43-r-from" style="padding:5px">${nodeOpts}</select>
            <select id="v43-r-to" style="padding:5px">${nodeOpts}</select>
            <input id="v43-r-ff" type="text" placeholder="${esc(t("riserFromFl", "From Floor / Building (e.g. Floor 1)"))}" style="padding:5px" />
            <input id="v43-r-tf" type="text" placeholder="${esc(t("riserToFl", "To Floor / Building (e.g. Floor 2)"))}" style="padding:5px" />
            <input id="v43-r-med" type="text" placeholder="10G SFP+ Fiber" style="padding:5px" />
            <div style="display:flex;gap:6px">
              <input id="v43-r-spd" type="text" placeholder="10 Gbps" style="flex:1;padding:5px" />
              <button type="button" class="btn xs primary" id="v43-r-add">＋ ${esc(t("riserAdd", "Add Riser"))}</button>
            </div>
          </div>
          <div id="v43-r-msg" class="hint" style="margin-bottom:6px"></div>
          ${rows}
        `, fresh);
        body.querySelector("#v43-r-add")?.addEventListener("click", async () => {
          const msg = body.querySelector("#v43-r-msg");
          try {
            await fetchJson("/api/v43/risers", {
              method: "POST",
              headers: authHeaders(),
              body: JSON.stringify({
                fromNodeId: body.querySelector("#v43-r-from")?.value,
                toNodeId: body.querySelector("#v43-r-to")?.value,
                fromFloor: body.querySelector("#v43-r-ff")?.value || "",
                toFloor: body.querySelector("#v43-r-tf")?.value || "",
                medium: body.querySelector("#v43-r-med")?.value || "",
                speed: body.querySelector("#v43-r-spd")?.value || "",
              }),
            });
            refresh(true);
            renderMapRiserStrip();
          } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
        });
        body.querySelectorAll(".v43-r-del").forEach((b) => b.addEventListener("click", guard(async () => {
          if (!(await askDelete(b.dataset.name))) return;
          await fetchJson("/api/v43/risers/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
          refresh();
          renderMapRiserStrip();
        })));
        body.querySelectorAll(".v43-r-go").forEach((b) => b.addEventListener("click", () => {
          m.classList.remove("open");
          jumpToFloorNode(b.dataset.floor, b.dataset.nid);
        }));
      } catch (e) { body.innerHTML = `<div class="hint">⚠ ${esc(trMsg(e.message))}</div>`; }
    };
    refresh();
  }

  // The text of an alert, in the user's language: {titleKey, messageKey, params} next to the English text.
  window.Z9Risers = { open: openRisersModal };

  function boot() {
    renderMapRiserStrip();
    document.getElementById("tab-map")?.addEventListener("click", renderMapRiserStrip);
    window.addEventListener("z9:signed-in", renderMapRiserStrip);
    window.addEventListener("z9:langchange", renderMapRiserStrip);
    const wrap = document.getElementById("canvas-wrap");
    if (wrap && window.ResizeObserver) new ResizeObserver(() => { if (risers.length && wrap.clientWidth && room() !== shown) drawStrip(); }).observe(wrap);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  else setTimeout(boot, 500);
})();
