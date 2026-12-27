/* Z9 Control Center — The card that shows who uses the internet line the most, on Stats. */
(() => {
  "use strict";

  const { t, esc, statsCard, loadCard, drawCard } = window.LanMapCore;

  async function mountBlameCard() {
    const card = statsCard("stats-grid", "v46-blame-card");
    if (!card) return;
    let d = { consumers: [], totalMbps: 0 };
    d = await loadCard(card, "/api/v46/blame-meter", d);
    if (!d) return;
    const rows = (d.consumers || []).map((c) => `
      <div style="font-size:11.5px">
        <div style="display:flex;justify-content:space-between"><span><b>${esc(c.label)}</b> <span class="hint">(${esc(c.ip)})</span></span><span><b>${Number(c.mbps) || 0} Mbps</b> <span class="hint">[${esc(c.source)}]</span></span></div>
        <div style="height:6px;background:var(--surface,#0b1120);border-radius:99px;overflow:hidden;margin-top:3px"><div style="height:100%;width:${Math.max(0, Math.min(100, Number(c.sharePct) || 0))}%;background:linear-gradient(90deg,#38bdf8,#f97316)"></div></div>
      </div>`).join("");
    drawCard(card, `
      <div class="settings-card-head">
        <h3>🔥 ${esc(t("v46BlameTitle", "Bandwidth Blame-O-Meter (Top Consumers)"))}</h3>
        <button type="button" class="btn xs" id="v46-blame-ref">🔄</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:7px">${rows || `<div class="hint">${esc(t("v46BlameEmpty", "No traffic data. Turn on the NetFlow collector and have your router send NetFlow, sFlow or IPFIX to it."))}</div>`}</div>
    `);
    card.querySelector("#v46-blame-ref")?.addEventListener("click", mountBlameCard);
  }

  function boot() {
    mountBlameCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountBlameCard);
    window.addEventListener("lanmap:signed-in", mountBlameCard);
    window.addEventListener("lanmap:langchange", mountBlameCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 650));
  else setTimeout(boot, 650);
})();
