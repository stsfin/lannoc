/* Z9 Control Center — The card on Stats with what replacing old devices will cost. */
(() => {
  "use strict";

  const { t, esc, statsCard, loadCard } = window.LanMapCore;

  async function mountTcoCard() {
    const card = statsCard("stats-grid", "v50-tco-card");
    if (!card) return;
    const d = await loadCard(card, "/api/v50/tco-forecast", null);
    if (!d) return;
    const sym = d.currencySymbol || window.LanMapCurrency?.symbol || "€";
    const maxV = Math.max(100, ...(d.byYear || []).map((y) => Number(y.eur || 0)));
    const bars = (d.byYear || []).map((y) => {
      const pct = Math.min(100, Math.round((Number(y.eur || 0) / maxV) * 100));
      return `<div style="flex:1;text-align:center">
        <div style="height:46px;display:flex;align-items:flex-end;background:rgba(148,163,184,.1);border-radius:6px;overflow:hidden;margin-bottom:3px">
          <div style="width:100%;height:${Math.max(6, pct)}%;background:#38bdf8"></div>
        </div>
        <div style="font-size:11px;font-weight:700">${y.year}</div>
        <div class="hint" style="font-size:10.5px">${esc(sym)}${y.eur}</div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>💰 ${esc(t("v50TcoTitle", "Hardware 3-Year Replacement Forecast"))}</h3>
        <span class="badge" style="color:var(--accent)">${esc(sym)}${d.total3YearEur}</span>
      </div>
      <div style="display:flex;gap:10px;margin-bottom:8px">${bars}</div>
      <div class="hint" style="font-size:11px">${d.assetCount ? esc(t("v50TcoCount", "Devices with a cost or a warranty date: {count}", { count: d.assetCount }))
        + (d.undatedCount ? ` · ${esc(t("v50TcoUndated", "Without a warranty date, so not in any year: {count} ({sym}{eur})", { count: d.undatedCount, sym, eur: d.undatedEur }).replace("€", sym))}` : "") : esc(t("v50TcoEmpty", "Add hardware costs & warranty dates in MSP Asset Register to populate 3-year budget."))}</div>
    `;
  }

  function boot() {
    mountTcoCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountTcoCard);
    window.addEventListener("lanmap:signed-in", mountTcoCard);
    window.addEventListener("lanmap:langchange", mountTcoCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
