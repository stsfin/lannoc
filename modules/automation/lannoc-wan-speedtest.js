/* Z9 Control Center — The card with the speed tests of the internet line on Stats. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, drawCard, cardError, errorText, loadingCard } = window.LanMapCore;

  window.addEventListener("lanmap:speedtest", (e) => { if (e.detail !== "wan") renderSpeedCard(); });
  async function renderSpeedCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `📈 ${esc(t("v42SpeedTitle", "WAN Speedtest Tracker"))}`;
    const card = loadingCard(grid, "v42-speed-card", titleHtml);
    try {
      const d = await fetchJson("/api/v42/speedtest");
      const hist = d.history || [];
      const last = hist[hist.length - 1];
      const maxM = Math.max(10, ...hist.map((x) => Number(x.downMbps || 0)));
      const pts = hist.map((x, i) => {
        const px = hist.length > 1 ? Math.round((i / (hist.length - 1)) * 280) : 140;
        const py = Math.round(52 - (Number(x.downMbps || 0) / maxM) * 44);
        return `${px},${py}`;
      }).join(" ");
      drawCard(card, `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>📈 ${esc(t("v42SpeedTitle", "WAN Speedtest Tracker"))}</h3>
          <button type="button" class="btn xs primary" id="v42-sp-run">▶ ${esc(t("v42SpeedRun", "Run Test"))}</button>
        </div>
        <div style="display:flex;gap:12px;align-items:center;margin-bottom:6px;font-size:12px">
          <span>⬇ <b>${last ? `${last.downMbps} Mbps` : "—"}</b></span>
          ${last?.upMbps != null ? `<span>⬆ <b>${last.upMbps} Mbps</b></span>` : ""}
          <span>⏱ <b>${last?.pingMs != null ? `${last.pingMs} ms` : "—"}</b></span>
          <span class="hint">${last ? esc(window.LanMapI18n.formatDateTime(last.ts)) : ""}</span>
        </div>
        ${hist.length ? `<svg viewBox="0 0 280 56" style="width:100%;height:56px"><polyline fill="none" stroke="#38bdf8" stroke-width="2" points="${pts}"/></svg>` : `<div class="hint">${esc(t("v42SpeedEmpty", "Run a WAN benchmark to start plotting historical throughput."))}</div>`}
        <div id="v42-sp-msg" class="hint" style="margin-top:4px;font-size:11px">${last?.error ? `⚠️ ${esc(trMsg(last.error))}` : ""}</div>
      `);
      card.querySelector("#v42-sp-run")?.addEventListener("click", async (e) => {
        e.preventDefault();
        e.stopPropagation();
        const sv = document.getElementById("stats-view");
        const savedScroll = sv ? sv.scrollTop : 0;
        const btn = e.currentTarget;
        const msg = card.querySelector("#v42-sp-msg");
        btn.disabled = true;
        btn.textContent = "⏳…";
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const res = await fetchJson("/api/v42/speedtest/run", { method: "POST", headers: authHeaders(), body: "{}" });
          window.dispatchEvent(new CustomEvent("lanmap:speedtest", { detail: "wan" }));
          await renderSpeedCard();
          const after = card.querySelector("#v42-sp-msg");
          if (res.ok === false && after) after.textContent = `⚠️ ${errorText(res)}`;
          if (sv) sv.scrollTop = savedScroll;
        } catch (err) {
          btn.disabled = false;
          btn.textContent = `▶ ${t("v42SpeedRun", "Run Test")}`;
          if (msg) msg.textContent = "❌ " + trMsg(err?.message || err);
          if (sv) sv.scrollTop = savedScroll;
        }
      });
    } catch (e) { cardError(card, titleHtml, e, renderSpeedCard); }
  }

  function boot() {
    renderSpeedCard();
    document.getElementById("tab-stats")?.addEventListener("click", renderSpeedCard);
    window.addEventListener("lanmap:signed-in", renderSpeedCard);
    window.addEventListener("lanmap:langchange", renderSpeedCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
