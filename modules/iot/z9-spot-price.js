/* Z9 Control Center — The card with the electricity price and what the racks cost, on Stats. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, postJson, statsCard } = window.LanMapCore;

  async function mountSpotPriceCard() {
    const card = statsCard("stats-grid", "v49-spot-price-card");
    if (!card) return;
    let d = null;
    try { d = await fetchJson("/api/v49/spot-price"); } catch (e) {
      card.innerHTML = `<h3>⚡ ${esc(t("v49SpotTitle", "Electricity Spot-Price Rack Cost"))}</h3><div class="hint">⚠ ${esc(e.message)}</div>`;
      return;
    }
    const hours = d.hours || [];
    const maxC = Math.max(15, ...hours.map((h) => Number(h.totalCents || 0)));
    const bars = hours.map((h) => {
      const pct = Math.min(100, Math.round((Number(h.totalCents || 0) / maxC) * 100));
      const isNow = h.hour === d.currentHour;
      const col = isNow ? "#38bdf8" : (h.totalCents >= (d.config?.spikeThresholdCents || 25) ? "#ef4444" : "#22c55e");
      return `<div style="flex:1;height:44px;display:flex;align-items:flex-end;background:rgba(148,163,184,.08);border-radius:2px" title="${String(h.hour).padStart(2, "0")}:00 — ${h.totalCents} c/kWh">
        <div style="width:100%;height:${Math.max(4, pct)}%;background:${col};opacity:${isNow ? "1" : "0.75"}"></div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>⚡ ${esc(t("v49SpotTitle", "Electricity Spot-Price Rack Cost"))}</h3>
        <div style="display:flex;align-items:center;gap:4px">
          <select id="v49-sp-reg" style="padding:2px 5px;font-size:11px">
            ${["FI", "SE1", "SE2", "SE3", "SE4", "NO1", "NO2", "DK1", "DK2", "EE", "LV", "LT"].map((r) => `<option value="${r}" ${d.config?.region === r ? "selected" : ""}>${r}</option>`).join("")}
          </select>
          <button type="button" class="btn xs" id="v49-sp-ref">↻</button>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;text-align:center;margin-bottom:8px">
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotNow", "Now"))}</div><b style="color:${d.isSpike ? "var(--red)" : "var(--green)"}">${d.currentTotalCents} c</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotToday", "Today"))}</div><b>€${d.eurToday}</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotMonth", "Est/Mo"))}</div><b style="color:var(--accent)">€${d.eurMonthEst}</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v41PwrLoad", "Load"))}</div><b>${d.totalWatts}W</b></div>
      </div>
      <div style="display:flex;gap:2px;align-items:flex-end;margin-bottom:4px">${bars}</div>
      <div class="hint" style="font-size:10.5px">${esc(d.source === "offline_fallback" ? t("v49SpotOffline", "No live price right now: this is your fixed rate from the power cost settings.") : d.source === "disabled" ? t("cliErrOff", "{name} is switched off in Settings.").replace("{name}", t("extLkSpotPrice", "Electricity Spot-Price Feed")) : d.source)} · ${esc(t("v49SpotSpike", "Spike alert"))} ≥ ${d.config?.spikeThresholdCents ?? 25} c/kWh ${d.isSpike ? "🚨" : "✓"}</div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-top:6px">
        ${[["marginCents", t("v49SpotMargin", "Margin (c/kWh)")], ["transferCents", t("v49SpotTransfer", "Transfer and tax (c/kWh)")], ["spikeThresholdCents", `${t("v49SpotSpike", "Spike alert")} (c/kWh)`]]
          .map(([key, label]) => `<label class="hint" style="font-size:10.5px;display:flex;flex-direction:column;gap:2px"><span>${esc(label)}</span><input type="number" min="0" max="1000" step="0.01" class="v49-sp-num" data-key="${key}" value="${esc(d.config?.[key] ?? 0)}" style="width:100%;box-sizing:border-box" /></label>`).join("")}
      </div>
      ${(d.racks?.length || d.servers?.length) ? `
      <div style="margin-top:8px;padding-top:6px;border-top:1px solid var(--border);display:grid;gap:6px;font-size:11.5px">
        ${d.racks?.length ? `<div><span class="hint" style="font-weight:600">${esc(t("v49SpotPerRack", "Per rack"))} (€, ${esc(t("v61BillTotal", "Monthly"))}):</span> ${(d.racks || []).map((r) => `<span class="badge">${esc(r.name)} · ${r.watts}W · €${Number(r.eurMonth || 0).toFixed(2)}</span>`).join(" ")}</div>` : ""}
        ${d.servers?.length ? `<div><span class="hint" style="font-weight:600">${esc(t("v49SpotPerServer", "Per server / device"))} (€, ${esc(t("v61BillTotal", "Monthly"))}):</span> ${(d.servers || []).slice(0, 8).map((s) => `<span class="badge">${esc(s.label)} · ${s.watts}W · €${Number(s.eurMonth || 0).toFixed(2)}</span>`).join(" ")}</div>` : ""}
      </div>` : ""}
      <div class="hint" style="font-size:10.5px;margin-top:6px">ℹ ${esc(t("v49SpotEurOnly", "Spot prices work only in euros for now, and only for the Nordic and Baltic countries."))}</div>
      <div class="hint" id="v49-sp-msg" style="font-size:11px"></div>
    `;
    card.querySelector("#v49-sp-ref")?.addEventListener("click", mountSpotPriceCard);
    const save = async (change) => {
      try {
        await postJson("/api/v49/spot-price/config", change, authHeaders());
        mountSpotPriceCard();
      } catch (e) { card.querySelector("#v49-sp-msg").textContent = `✕ ${e.message}`; }
    };
    card.querySelector("#v49-sp-reg")?.addEventListener("change", (e) => save({ region: e.target.value }));
    card.querySelectorAll(".v49-sp-num").forEach((i) => i.addEventListener("change", () => save({ [i.dataset.key]: Number(i.value || 0) })));
  }

  function boot() {
    mountSpotPriceCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountSpotPriceCard);
    window.addEventListener("lanmap:signed-in", mountSpotPriceCard);
    window.addEventListener("lanmap:langchange", mountSpotPriceCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  else setTimeout(boot, 220);
})();
