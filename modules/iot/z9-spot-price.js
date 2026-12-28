/* Z9 Control Center — The card with the electricity price (multi-country sources) and what the racks cost, on Stats. */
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
    const sym = d.currencySymbol || "€";
    const unit = d.unitLabel || "c/kWh";
    const shortUnit = unit.split("/")[0];
    const providers = d.providers || [];
    const curProv = providers.find((p) => p.id === (d.provider || d.config?.provider || "spot_hinta")) || providers[0] || { id: "spot_hinta", regions: ["FI"] };
    const hours = d.hours || [];
    const knownVals = hours.map((h) => h.totalCents).filter((v) => v !== null && v !== undefined && !Number.isNaN(Number(v)));
    const maxC = Math.max(15, ...knownVals.map(Number));
    const bars = hours.map((h) => {
      const missing = h.totalCents === null || h.totalCents === undefined;
      if (missing) {
        return `<div style="flex:1;height:44px;display:flex;align-items:flex-end;background:rgba(148,163,184,.05);border-radius:2px" title="${String(h.hour).padStart(2, "0")}:00 — ${esc(t("v49SpotNoHour", "No price data"))}"></div>`;
      }
      const pct = Math.min(100, Math.round((Number(h.totalCents) / maxC) * 100));
      const isNow = h.hour === d.currentHour;
      const col = isNow ? "#38bdf8" : (h.totalCents >= (d.config?.spikeThresholdCents || 25) ? "#ef4444" : "#22c55e");
      return `<div style="flex:1;height:44px;display:flex;align-items:flex-end;background:rgba(148,163,184,.08);border-radius:2px" title="${String(h.hour).padStart(2, "0")}:00 — ${h.totalCents} ${esc(unit)}">
        <div style="width:100%;height:${Math.max(4, pct)}%;background:${col};opacity:${isNow ? "1" : "0.75"}"></div>
      </div>`;
    }).join("");

    const regOpts = (curProv.regions || []).map((r) => {
      const lbl = curProv.regionLabels?.[r] ? `${r} · ${curProv.regionLabels[r]}` : r;
      return `<option value="${esc(r)}" ${d.config?.region === r ? "selected" : ""}>${esc(lbl)}</option>`;
    }).join("");

    const srcLabel = d.source === "offline_fallback"
      ? t("v49SpotOffline", "No live price right now: this is your fixed rate from the power cost settings.")
      : d.source === "disabled"
        ? t("cliErrOff", "{name} is switched off in Settings.").replace("{name}", t("extLkSpotPrice", "Electricity Spot-Price Feed"))
        : d.source === "unavailable"
          ? `${t("v49SpotUnavailable", "Live price unavailable — no price is guessed.")}${d.fetchError ? ` (${d.fetchError})` : ""}`
          : `${d.market || d.source} (${d.currency || "EUR"})`;

    const nowVal = d.currentTotalCents !== null && d.currentTotalCents !== undefined ? `${d.currentTotalCents} ${esc(shortUnit)}` : "—";
    const todayVal = d.eurToday !== null && d.eurToday !== undefined ? `${esc(sym)}${d.eurToday}` : "—";
    const monthVal = d.eurMonthEst !== null && d.eurMonthEst !== undefined ? `${esc(sym)}${d.eurMonthEst}` : "—";

    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px;flex-wrap:wrap;gap:4px">
        <h3>⚡ ${esc(t("v49SpotTitle", "Electricity Spot-Price Rack Cost"))}</h3>
        <div style="display:flex;align-items:center;gap:4px;flex-wrap:wrap">
          <select id="v49-sp-prov" style="padding:2px 5px;font-size:11px" aria-label="${esc(t("v49SpotSourceLbl", "Price source"))}">
            ${providers.map((p) => `<option value="${esc(p.id)}" ${p.id === curProv.id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}
          </select>
          <select id="v49-sp-reg" style="padding:2px 5px;font-size:11px">${regOpts}</select>
          <button type="button" class="btn xs" id="v49-sp-ref">↻</button>
        </div>
      </div>
      ${curProv.needsToken ? `<div style="display:flex;gap:5px;align-items:center;margin-bottom:6px;font-size:11px">
        <input id="v49-sp-tok" type="password" value="${d.config?.entsoeHasToken ? "__KEEP__" : ""}" placeholder="${esc(t("v49SpotEntsoeTok", "ENTSO-E Security Token"))}" style="flex:1;padding:2px 6px;font-size:11px" />
        <button type="button" class="btn xs primary" id="v49-sp-tok-save">${esc(t("v24SaveBtn", "Save"))}</button>
      </div>` : ""}
      <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;text-align:center;margin-bottom:8px">
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotNow", "Now"))}</div><b style="color:${d.isSpike ? "var(--red)" : "var(--green)"}">${nowVal}</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotToday", "Today"))}</div><b>${todayVal}</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotMonth", "Est/Mo"))}</div><b style="color:var(--accent)">${monthVal}</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v41PwrLoad", "Load"))}</div><b>${d.totalWatts}W</b></div>
      </div>
      <div style="display:flex;gap:2px;align-items:flex-end;margin-bottom:4px">${bars}</div>
      <div class="hint" style="font-size:10.5px">${esc(srcLabel)} · ${esc(t("v49SpotSpike", "Spike alert"))} ≥ ${d.config?.spikeThresholdCents ?? 25} ${esc(unit)} ${d.isSpike ? "🚨" : "✓"}</div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-top:6px">
        ${[["marginCents", `${t("v49SpotMarginLbl", "Margin")} (${unit})`], ["transferCents", `${t("v49SpotTransferLbl", "Transfer & tax")} (${unit})`], ["spikeThresholdCents", `${t("v49SpotSpike", "Spike alert")} (${unit})`]]
          .map(([key, label]) => `<label class="hint" style="font-size:10.5px;display:flex;flex-direction:column;gap:2px"><span>${esc(label)}</span><input type="number" min="0" max="10000" step="0.01" class="v49-sp-num" data-key="${key}" value="${esc(d.config?.[key] ?? 0)}" style="width:100%;box-sizing:border-box" /></label>`).join("")}
      </div>
      ${(d.racks?.length || d.servers?.length) ? `
      <div style="margin-top:8px;padding-top:6px;border-top:1px solid var(--border);display:grid;gap:6px;font-size:11.5px">
        ${d.racks?.length ? `<div><span class="hint" style="font-weight:600">${esc(t("v49SpotPerRack", "Per rack"))} (${esc(sym)}, ${esc(t("v61BillTotal", "Monthly"))}):</span> ${(d.racks || []).map((r) => `<span class="badge">${esc(r.name)} · ${r.watts}W · ${esc(sym)}${Number(r.eurMonth || 0).toFixed(2)}</span>`).join(" ")}</div>` : ""}
        ${d.servers?.length ? `<div><span class="hint" style="font-weight:600">${esc(t("v49SpotPerServer", "Per server / device"))} (${esc(sym)}, ${esc(t("v61BillTotal", "Monthly"))}):</span> ${(d.servers || []).slice(0, 8).map((s) => `<span class="badge">${esc(s.label)} · ${s.watts}W · ${esc(sym)}${Number(s.eurMonth || 0).toFixed(2)}</span>`).join(" ")}</div>` : ""}
      </div>` : ""}
      <div class="hint" id="v49-sp-msg" style="font-size:11px;margin-top:4px"></div>
    `;
    card.querySelector("#v49-sp-ref")?.addEventListener("click", mountSpotPriceCard);
    const save = async (change) => {
      try {
        await postJson("/api/v49/spot-price/config", change, authHeaders());
        mountSpotPriceCard();
      } catch (e) { card.querySelector("#v49-sp-msg").textContent = `✕ ${e.message}`; }
    };
    card.querySelector("#v49-sp-prov")?.addEventListener("change", (e) => {
      const nextP = providers.find((p) => p.id === e.target.value);
      save({ provider: e.target.value, region: nextP?.regions?.[0] || "FI" });
    });
    card.querySelector("#v49-sp-reg")?.addEventListener("change", (e) => save({ region: e.target.value }));
    card.querySelector("#v49-sp-tok-save")?.addEventListener("click", () => save({ entsoeToken: card.querySelector("#v49-sp-tok")?.value || "" }));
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
