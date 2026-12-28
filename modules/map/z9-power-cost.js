/* Z9 Control Center — What the devices cost in electricity: the card on Stats, and its settings. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, loadOrSay, drawCard, askDelete, say, press, onClick } = window.Z9Core;

  async function mountStatsCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    try { drawStatsCard(grid, await fetchJson("/api/v41/power-cost")); } catch (_) {}
  }

  function drawStatsCard(grid, d, fresh) {
    let card = document.getElementById("v41-power-cost-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v41-power-cost-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const sym = d.currencySymbol || window.Z9Currency?.symbol || "€";
    drawCard(card, `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🌡️ ${esc(t("powerCostTitle", "Rack Power Cost & Thermal"))}</h3>
        <div style="display:flex;align-items:center;gap:5px">
          <input id="v41-pc-rate" type="number" step="0.01" min="0.01" max="5" value="${esc(d.rateEurKwh)}" style="width:68px;padding:2px 5px;font-size:11.5px" title="${esc(sym)}/kWh" />
          <span class="hint">${esc(sym)}/kWh</span>
          <button type="button" class="btn xs primary" id="v41-pc-save">✓</button>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;text-align:center;margin-bottom:8px">
        <div style="padding:6px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("spotPwrLoad", "Load"))}</div><b>${d.totalWatts} W</b></div>
        <div style="padding:6px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("powerCostMonth", "Month"))}</div><b style="color:var(--accent)">${esc(sym)}${d.eurMonth}</b></div>
        <div style="padding:6px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("powerCostYear", "Year"))}</div><b>${esc(sym)}${d.eurYear}</b></div>
        <div style="padding:6px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("powerCostHeat", "Heat"))}</div><b style="color:var(--amber)">${d.btuHr} BTU/h</b></div>
      </div>
      <div class="hint" style="font-size:11px">⚡ ${esc(t("powerCostTop", "Top draw"))}: ${(d.topConsumers || []).slice(0, 4).map((x) => `${esc(x.label)} (${x.watts}W)`).join(" · ")}</div>
    `, fresh);
    press(card.querySelector("#v41-pc-save"), async () => {
      const rate = Number(card.querySelector("#v41-pc-rate")?.value || 0.15);
      const res = await fetchJson("/api/v41/power-cost/rate", { method: "POST", headers: authHeaders(), body: JSON.stringify({ rate }) });
      drawStatsCard(grid, res, true);
    });
  }

  async function mountSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v41-power-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v41-power-card";
      card.dataset.v26Cat = "automation";
      grid.appendChild(card);
    }
    const title = `🌡️ ${esc(t("powerCostTitle", "Power Cost & Thermal"))}`;
    const data = await loadOrSay(card, title, "/api/v41/power/cost", mountSettingsCard);
    if (data) drawSettings(card, title, data);
  }

  function drawSettings(card, title, data, fresh) {
    const extras = data.extraDevices || [];
    const rows = extras.map((x, i) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:12px">
        <span>⚡ <b>${esc(x.label)}</b> — ${esc(x.watts)} W</span>
        <button type="button" class="btn xs danger v41-pe-del" data-i="${i}">✕</button>
      </div>`).join("");
    drawCard(card, `
      <div class="settings-card-head">
        <h2>${title}</h2>
        <button type="button" class="btn xs primary" id="v41-pwr-save">💾 ${esc(t("commonSave", "Save"))}</button>
      </div>
      <label class="chk" style="margin:4px 0 8px">
        <input type="checkbox" id="v41-pwr-inc-rack" ${data.includeRack !== false ? "checked" : ""} />
        <span>${esc(t("powerCostIncRack", "Include Rack Designer racks"))} (${data.rackDeviceCount || 0})</span>
      </label>
      <div class="v24-row" style="margin-bottom:8px;align-items:center">
        <input id="v41-pwr-rate" type="number" step="0.01" min="0.01" max="5" value="${esc(data.rateEurKwh ?? 0.15)}" style="width:90px" />
        <span class="hint">${esc(data.currencySymbol || window.Z9Currency?.symbol || "€")}/kWh · <b>${esc(data.totalWatts || 0)} W</b></span>
      </div>
      <div style="font-size:11.5px;font-weight:700;color:var(--muted);margin-bottom:4px">${esc(t("powerCostExtraTitle", "Additional Non-Rack Devices"))}</div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v41-pe-name" type="text" placeholder="${esc(t("powerCostAddExtraPh", "Device name (e.g. Floor UPS / NAS)"))}" style="flex:1.4;min-width:150px" />
        <input id="v41-pe-watts" type="number" min="1" max="5000" value="35" style="width:76px" title="W" />
        <button type="button" class="btn xs primary" id="v41-pe-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:6px">${rows || `<div class="hint">${esc(t("powerCostNoExtra", "No additional non-rack devices added."))}</div>`}</div>
      <div id="v41-pwr-msg" class="hint"></div>
    `, fresh);
    const save = async (list) => {
      const res = await fetchJson("/api/v41/power/cost", { method: "POST", headers: authHeaders(), body: JSON.stringify({
        rateEurKwh: Number(card.querySelector("#v41-pwr-rate").value || 0.15),
        includeRack: card.querySelector("#v41-pwr-inc-rack").checked,
        extraDevices: list,
      }) });
      drawSettings(card, title, res, true);
      say("v41-pwr-msg", t("commonSavedTick", "✓ Saved."));
      mountStatsCard();
    };
    const MSG = "#v41-pwr-msg";
    onClick(card, "#v41-pwr-save", MSG, () => save(extras));
    onClick(card, "#v41-pe-add", MSG, async () => {
      const name = card.querySelector("#v41-pe-name");
      const watts = Number(card.querySelector("#v41-pe-watts").value || 0);
      if (!name.value.trim() || watts <= 0) { name.focus(); return; }
      await save([...extras, { label: name.value.trim(), watts }]);
    });
    card.querySelectorAll(".v41-pe-del").forEach((b) => onClick(card, b, MSG, async () => {
      if (await askDelete(extras[Number(b.dataset.i)].label)) await save(extras.filter((_, i) => i !== Number(b.dataset.i)));
    }));
  }

  function boot() {
    mountStatsCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountStatsCard);
    window.addEventListener("z9:signed-in", mountStatsCard);
    window.addEventListener("z9:langchange", mountStatsCard);
    mountSettingsCard();
    document.getElementById("tab-settings")?.addEventListener("click", mountSettingsCard);
    window.addEventListener("z9:signed-in", mountSettingsCard);
    window.addEventListener("z9:langchange", mountSettingsCard);
  }

  boot();
})();
