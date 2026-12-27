/* Z9 Control Center — The window that shows what a power cut switches off, and how long the UPS lasts. */
(() => {
  "use strict";

  const { t, esc, fetchJson, toast } = window.LanMapCore;

  async function openPowerSimModal() {
    let modal = document.getElementById("v40-power-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v40-power-modal";
      modal.className = "modal-backdrop";
      document.body.appendChild(modal);
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("open"); });
    }
    const runSim = async (wh) => {
      let d;
      try { d = await fetchJson(`/api/v40/power-sim?wh=${encodeURIComponent(wh)}`); } catch (e) { return toast(e.message, "err"); }
      modal.innerHTML = `
        <div class="modal-card" style="max-width:520px;width:94%">
          <div class="modal-head">
            <h3>⚡ ${esc(t("v40PowerSimTitle", "UPS / Power Outage Simulator"))}</h3>
            <button type="button" class="btn xs" id="v40-pm-close">✕</button>
          </div>
          <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
            <div class="v24-row">
              <span class="hint">${esc(t("v40UpsCapLbl", "UPS Battery Capacity (Wh):"))}</span>
              <input id="v40-pm-wh" type="number" min="50" max="20000" value="${esc(d.batteryWh)}" style="width:95px" />
              <button type="button" class="btn xs primary" id="v40-pm-run">⚡ ${esc(t("v40PowerSimRun", "Simulate"))}</button>
            </div>
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;text-align:center">
              <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))"><div class="hint">${esc(t("v40UpsLoadLbl", "UPS Load"))}</div><b>${d.protectedLoadW} W</b></div>
              <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))"><div class="hint">${esc(t("v40UpsRtLbl", "Est. Runtime"))}</div><b style="color:var(--green)">${d.estRuntimeMin} min</b></div>
              <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))"><div class="hint">${esc(t("v40UpsSurvLbl", "Survives / Dark"))}</div><b>${d.protectedCount} / ${d.unprotectedCount}</b></div>
            </div>
            <div class="hint">🟢 <b>${esc(t("v40UpsStaysOn", "Stays Online (UPS)"))}:</b> ${(d.protected || []).slice(0, 12).map((x) => `${esc(x.label)} (${x.estimated ? "~" : ""}${x.watts}W)`).join(", ") || "—"}</div>
            <div class="hint">⚫ <b>${esc(t("v40UpsGoesDark", "Goes Dark"))}:</b> ${(d.unprotected || []).slice(0, 12).map((x) => esc(x.label)).join(", ") || "—"}</div>
            ${[...(d.protected || []), ...(d.unprotected || [])].some((x) => x.estimated) ? `<div class="hint">~ ${esc(t("v40PowerEstimated", "Estimated: set the watts of this device in the Rack Designer."))}</div>` : ""}
          </div>
        </div>
      `;
      modal.querySelector("#v40-pm-close")?.addEventListener("click", () => modal.classList.remove("open"));
      modal.querySelector("#v40-pm-run")?.addEventListener("click", () => runSim(Number(modal.querySelector("#v40-pm-wh")?.value || 450)));
      modal.classList.add("open");
    };
    await runSim(450);
  }

  window.LanMapPowerOutage = { open: openPowerSimModal };
})();
