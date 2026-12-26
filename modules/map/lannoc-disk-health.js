/* Z9 Control Center — The card with the health of the disks, on Stats. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchOk, statsCard, loadCard, drawCard, askDelete, cardFail } = window.LanMapCore;

  async function mountSmartCard(fresh) {
    const card = statsCard("stats-grid", "v46-smart-card");
    if (!card) return;
    let d = { disks: [], warnings: 0 };
    d = await loadCard(card, "/api/v46/smart", d);
    if (!d) return;
    const val = (v, unit = "") => (v == null ? "—" : `${esc(v)}${unit}`);  // what nobody has reported is not zero
    const rows = (d.disks || []).map((x) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid ${x.warning ? "rgba(239,68,68,.5)" : "var(--border)"};border-radius:8px;font-size:11.5px">
        <div style="min-width:0;flex:1">
          <b>${esc(x.host)}</b> · <code>${esc(x.device || "—")}</code> ${x.raidStatus ? `<span class="badge ${x.warning ? "" : "ok"}">${esc(x.raidStatus)}</span>` : ""} <span class="badge">${x.source === "agent" ? "RMM" : "✎"}</span>
          <div class="hint" style="font-size:11px">🌡 ${val(x.tempC, " °C")} · ${esc(t("v46Wear", "Wear"))} ${val(x.wearPct, " %")} · ${esc(t("v84LvlError", "Error"))}: ${val(x.reallocated)} · ${val(x.powerOnHours, " h")}</div>
        </div>
        ${x.source === "agent" ? "" : `<button type="button" class="btn xs danger v46-sm-del" data-id="${esc(x.id)}" data-name="${esc([x.host, x.device].filter(Boolean).join(" · "))}">✕</button>`}
      </div>`).join("");
    drawCard(card, `
      <div class="settings-card-head">
        <h3>💾 ${esc(t("v46SmartTitle", "SMART Disk, NVMe Wear & RAID Health"))}</h3>
        <span class="badge">⚠️ ${d.warnings || 0}</span>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-sm-host" type="text" placeholder="${esc(t("v2514ColHost", "Host"))}" style="flex:1;min-width:100px" />
        <input id="v46-sm-dev" type="text" placeholder="/dev/nvme0n1" style="width:105px" />
        <input id="v46-sm-temp" type="number" placeholder="°C" style="width:60px" title="${esc(t("temperatureWord", "Temperature"))} °C" />
        <input id="v46-sm-wear" type="number" placeholder="%" min="0" max="100" style="width:60px" title="${esc(t("v46Wear", "Wear"))} %" />
        <select id="v46-sm-raid" class="btn xs" aria-label="RAID"><option value="">RAID —</option><option>ONLINE</option><option>DEGRADED</option><option>FAILED</option></select>
        <button type="button" class="btn xs primary" id="v46-sm-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:200px;overflow:auto">${rows || `<div class="hint">${esc(t("v46SmartEmpty", "No SMART disks tracked yet."))}</div>`}</div>
    `, fresh);
    card.querySelector("#v46-sm-add")?.addEventListener("click", async () => {
      try {
        await fetchOk("/api/v46/smart", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            host: card.querySelector("#v46-sm-host")?.value?.trim(),
            device: card.querySelector("#v46-sm-dev")?.value?.trim(),
            tempC: card.querySelector("#v46-sm-temp")?.value || null,
            wearPct: card.querySelector("#v46-sm-wear")?.value || null,
            raidStatus: card.querySelector("#v46-sm-raid")?.value || "",
          }),
        });
        mountSmartCard(true);
      } catch (e) { cardFail(card, e); }
    });
    card.querySelectorAll(".v46-sm-del").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      try { await fetchOk("/api/v46/smart/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountSmartCard(); } catch (e) { cardFail(card, e); }
    }));
  }

  function boot() {
    mountSmartCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountSmartCard);
    window.addEventListener("lanmap:signed-in", mountSmartCard);
    window.addEventListener("lanmap:langchange", mountSmartCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 650));
  else setTimeout(boot, 650);
})();
