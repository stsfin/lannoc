/* Z9 Control Center — The card with the cameras and their pictures, on Stats. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchOk, statsCard, loadCard, drawCard, askDelete, cardFail } = window.LanMapCore;

  async function mountCamerasCard(fresh) {
    const card = statsCard("stats-grid", "v46-cameras-card");
    if (!card) return;
    let d = { cameras: [] };
    d = await loadCard(card, "/api/v46/cameras", d);
    if (!d) return;
    const ts = Date.now();
    const tiles = (d.cameras || []).map((c) => `
      <div style="border:1px solid var(--border);border-radius:8px;overflow:hidden;background:var(--surface,#0b1120)">
        ${c.snapshotUrl ? `<img src="/api/v46/cameras/snapshot?id=${encodeURIComponent(c.id)}&t=${ts}" alt="${esc(c.name)}" style="width:100%;height:96px;object-fit:cover;display:block;background:#090d16" onerror="this.style.display='none'" />` : `<div style="height:64px;display:flex;align-items:center;justify-content:center;font-size:22px;color:var(--muted)">📹</div>`}
        <div style="padding:6px 8px;display:flex;justify-content:space-between;align-items:center;font-size:11.5px">
          <div style="min-width:0"><b>${esc(c.name)}</b> <span class="hint">${esc(c.ip)}</span></div>
          <button type="button" class="btn xs danger v46-cam-del" data-id="${esc(c.id)}" data-name="${esc(c.name)}">✕</button>
        </div>
      </div>`).join("");
    drawCard(card, `
      <div class="settings-card-head">
        <h3>📹 ${esc(t("v46CamerasTitle", "RTSP / ONVIF Camera & NVR Wall"))}</h3>
        <button type="button" class="btn xs" id="v46-cam-disc">🔍 ${esc(t("v46AutoDiscoverBtn", "Auto-Discover"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-cam-name" type="text" placeholder="${esc(t("v259ColName", "Name"))}" style="flex:1;min-width:110px" />
        <input id="v46-cam-ip" type="text" placeholder="192.168.1.43" style="width:110px" />
        <input id="v46-cam-snap" type="text" placeholder="http://user:password@192.168.1.43/snapshot.jpg" style="flex:1.4;min-width:150px" />
        <button type="button" class="btn xs primary" id="v46-cam-add">＋</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:8px;max-height:240px;overflow:auto">${tiles || `<div class="hint">${esc(t("v46CamerasEmpty", "No cameras/NVRs added yet. Click Auto-Discover to scan topology for :554 cameras."))}</div>`}</div>
    `, fresh);
    card.querySelector("#v46-cam-add")?.addEventListener("click", async () => {
      try {
        await fetchOk("/api/v46/cameras", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v46-cam-name")?.value?.trim(),
            ip: card.querySelector("#v46-cam-ip")?.value?.trim(),
            snapshotUrl: card.querySelector("#v46-cam-snap")?.value?.trim(),
          }),
        });
        mountCamerasCard(true);
      } catch (e) { cardFail(card, e); }
    });
    card.querySelector("#v46-cam-disc")?.addEventListener("click", async () => {
      try { await fetchOk("/api/v46/cameras/discover", { method: "POST", headers: authHeaders(), body: "{}" }); mountCamerasCard(); } catch (e) { cardFail(card, e); }
    });
    card.querySelectorAll(".v46-cam-del").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      try { await fetchOk("/api/v46/cameras/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountCamerasCard(); } catch (e) { cardFail(card, e); }
    }));
  }

  function boot() {
    mountCamerasCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountCamerasCard);
    window.addEventListener("lanmap:signed-in", mountCamerasCard);
    window.addEventListener("lanmap:langchange", mountCamerasCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 650));
  else setTimeout(boot, 650);
})();
