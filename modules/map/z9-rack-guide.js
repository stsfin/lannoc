/* Z9 Control Center — The guide window of the rack designer. */
(() => {
  "use strict";

  const { t, esc } = window.Z9Core;

  function open() {
    let gm = document.getElementById("v53-rack-guide-modal");
    if (!gm) {
      gm = document.createElement("div");
      gm.id = "v53-rack-guide-modal";
      gm.style.cssText = "position:fixed;inset:0;z-index:9990;background:rgba(2,6,23,.72);display:flex;align-items:center;justify-content:center;padding:16px";
      document.body.appendChild(gm);
    }
    gm.style.display = "flex";
    gm.innerHTML = `
      <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:14px;max-width:660px;width:100%;max-height:85vh;overflow:auto;padding:18px 20px;box-shadow:0 24px 60px rgba(0,0,0,.55);font-size:12.5px;line-height:1.5">
        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--border);padding-bottom:8px;margin-bottom:12px">
          <h3 style="margin:0;font-size:15.5px">🗄️ ${esc(t("rackGuideTitle", "Rack Designer & Dual-PSU Redundancy Guide"))}</h3>
          <button type="button" class="btn xs" id="v53-rg-close">✕</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:10px">
          <div style="padding:10px;border:1px solid var(--border);border-radius:9px;background:var(--panel2)">
            <b>1. ${esc(t("rackGuide1Title", "Mounting & Positioning Devices"))}</b>
            <div class="hint">${esc(t("rackGuide1Desc", "Pick a discovered device or enter a custom label, choose U-slot, height (1U–4U), Front/Rear side, and wattage, then click Mount. Drag mounted devices between U-slots or click any empty U to prefill it."))}</div>
          </div>
          <div style="padding:10px;border:1px solid var(--border);border-radius:9px;background:var(--panel2)">
            <b>2. ${esc(t("rackGuide2Title", "Dual-PSU & PDU-A / PDU-B Power Feeds"))}</b>
            <div class="hint">${esc(t("rackGuide2Desc", "Choose Single PDU-A (UPS 1), Single PDU-B (UPS 2), or Dual-PSU A+B (Redundant) when mounting. Click the colored badge (PDU-A / PDU-B / A+B) on any mounted device at any time to cycle its power feed without re-mounting."))}</div>
          </div>
          <div style="padding:10px;border:1px solid var(--border);border-radius:9px;background:var(--panel2)">
            <b>3. ${esc(t("rackGuide3Title", "Simulating a UPS or Breaker Failure"))}</b>
            <div class="hint">${esc(t("rackGuide3Desc", "Click Fail UPS-A or Fail UPS-B in the A/B Redundancy bar. Dual-corded A+B devices automatically shift full load to the surviving UPS (green ✓ A+B OK), while single-corded devices on the failed bus highlight red (⚠ SPOF DOWN)."))}</div>
          </div>
          <div style="padding:10px;border:1px solid var(--border);border-radius:9px;background:var(--panel2)">
            <b>4. ${esc(t("rackGuide4Title", "Live Wattage & Saving"))}</b>
            <div class="hint">${esc(t("rackGuide4Desc", "Use HA Power to pull live wattage from Home Assistant power sensors, and click Save to persist all cabinets, U-positions, and Dual-PSU assignments."))}</div>
          </div>
        </div>
      </div>`;
    gm.querySelector("#v53-rg-close")?.addEventListener("click", () => { gm.style.display = "none"; });
    gm.addEventListener("click", (e) => { if (e.target === gm) gm.style.display = "none"; });
  }

  window.Z9RackGuide = { open };
})();
