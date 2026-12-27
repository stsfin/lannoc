/* Z9 Control Center — Which page opens first: the map or the MSP dashboard (Settings). */
(() => {
  "use strict";

  const { t, esc, ico, toast, authHeaders, fetchJson, fetchOk, newSettingsCard, drawCard, loadOrSay, press, onTabOpen } = window.LanMapCore;
  const ID = "settings-v61-homeview-card";
  const title = () => `${ico("shield", 16)} ${esc(t("v61HomeViewTitle", "Default Home View (LAN Map vs MSP Command Dashboard)"))}`;

  async function mount(fresh) {
    const card = newSettingsCard(ID, "customization");
    if (!card) return;
    const cfg = await loadOrSay(card, title(), "/api/v61/home-view", () => mount());
    if (!cfg) return;
    const msp = cfg.default_home_view === "msp";
    const dashboard = window.LanMapMspDashboard;
    drawCard(card, `
      <div class="settings-card-head"><h3>${title()}</h3></div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v61HomeViewDesc", "Choose which landing page opens first when launching Z9 Control Center. You can switch anytime using the top Map / MSP tabs."))}</div>
      <div style="display:flex;flex-direction:column;gap:8px">
        <label class="check-row" style="font-size:12px">
          <input type="checkbox" id="v61-msp-tab-vis" ${dashboard.tabShown() || msp ? "checked" : ""} />
          <span>${esc(t("v62ShowMspTab", "Show MSP Command Dashboard Tab in Top Bar (off by default)"))}</span>
        </label>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <select id="v61-hv-sel" style="min-width:240px">
            <option value="map" ${msp ? "" : "selected"}>${esc(t("v61HomeOptMap", "LAN Topology Map (Default)"))}</option>
            <option value="msp" ${msp ? "selected" : ""}>${esc(t("v61HomeOptMsp", "MSP Command Dashboard (Fleet KPIs & Billing)"))}</option>
          </select>
          <button type="button" class="btn xs primary" id="v61-hv-save">${esc(t("v24SaveBtn", "Save"))}</button>
          <button type="button" class="btn xs" id="v61-hv-open">${esc(t("v61MspTitle", "MSP Command Dashboard"))} ↗</button>
        </div>
      </div>`, fresh);
    const box = card.querySelector("#v61-msp-tab-vis");
    box.addEventListener("change", () => dashboard.showTab(box.checked));
    press(card.querySelector("#v61-hv-save"), async () => {
      const view = card.querySelector("#v61-hv-sel").value;
      await fetchOk("/api/v61/home-view", { method: "POST", headers: authHeaders(), body: JSON.stringify({ default_home_view: view }) });
      dashboard.showTab(box.checked || view === "msp");
      toast(t("v61Saved", "Saved"), "ok");
      await mount(true);
    });
    card.querySelector("#v61-hv-open").addEventListener("click", () => dashboard.open());
  }

  async function init() {
    mount();
    onTabOpen("tab-settings", () => mount());
    try {
      if ((await fetchJson("/api/v61/home-view")).default_home_view !== "msp") return;
      window.LanMapMspDashboard.showTab(true, false);
      if (!location.hash.includes("wallboard")) setTimeout(() => window.LanMapMspDashboard.open({ atStart: true }), 350);
    } catch (_) { /* the map stays the first page */ }
  }

  window.addEventListener("lanmap:langchange", () => { if (document.getElementById(ID)) mount(); });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 250));
  else setTimeout(init, 250);
})();
