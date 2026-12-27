/* Z9 Control Center — The button Map tools above the map, and its window. */
(() => {
  "use strict";

  const { t, esc, openModal } = window.LanMapCore;

  function mountMapToolsMenu() {
    const existing = document.getElementById("v42-tools-btn");
    if (existing) {
      existing.textContent = "🧭 " + t("v74MapToolsBtn", "Map tools");
      existing.title = t("v74MapToolsTip", "Map tools: time travel, path tracer, discovered devices, risers, chaos simulator, AI copilot");
      return;
    }
    const anchor = document.getElementById("btn-auth-lock") || document.getElementById("btn-help-menu") || document.querySelector(".topbar-actions");
    if (!anchor) return;
    const btn = document.createElement("button");
    btn.id = "v42-tools-btn";
    btn.type = "button";
    btn.className = "btn";
    btn.textContent = "🧭 " + t("v74MapToolsBtn", "Map tools");
    btn.title = t("v74MapToolsTip", "Map tools: time travel, path tracer, discovered devices, risers, chaos simulator, AI copilot");
    btn.addEventListener("click", () => {
      const m = openModal("v42-tools-modal", `🧭 ${esc(t("v42ToolsTitle", "NOC Visibility & Diagnostics Tools"))}`, `
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px">
          <button type="button" class="btn" id="v42-m-tt" style="justify-content:flex-start;padding:10px">🕰️ ${esc(t("v42TimeTravel", "Topology Time-Travel"))}</button>
          <button type="button" class="btn" id="v42-m-pt" style="justify-content:flex-start;padding:10px">📡 ${esc(t("v42PathTracer", "Visual Path & Hop Tracer"))}</button>
          <button type="button" class="btn" id="v42-m-inb" style="justify-content:flex-start;padding:10px;display:inline-flex;align-items:center;gap:6px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("inbox", 14, true) : ""}${esc(t("v42InboxTitle", "Discovered Devices Inbox"))}</button>
          <button type="button" class="btn" id="v43-m-risers" style="justify-content:flex-start;padding:10px">🏢 ${esc(t("v43RisersTitle", "Multi-Floor & Multi-Building Riser Links"))}</button>
          <button type="button" class="btn" id="v43-m-mobile" style="justify-content:flex-start;padding:10px">📱 ${esc(t("v43OpenMobile", "Open Mobile View"))}</button>
          <button type="button" class="btn" id="v44-m-chaos" style="justify-content:flex-start;padding:10px">✂️ ${esc(t("v44ChaosTitle", "Chaos / Failover Simulator (Click to Cut Cable)"))}</button>
          <a href="/api/v44/compliance-pack" download class="btn" style="justify-content:flex-start;padding:10px;text-decoration:none">📦 ${esc(t("v44CompPackBtn", "Compliance & MSP Audit Pack (ZIP)"))}</a>
          <button type="button" class="btn" id="v45-m-ai" style="justify-content:flex-start;padding:10px">🤖 ${esc(t("v45AiModalTitle", "Local AI / Ollama Z9 Copilot"))}</button>
        </div>
      `);
      const close = () => m.classList.remove("open");
      m.querySelector("#v42-m-tt")?.addEventListener("click", () => { close(); window.LanMapFeatures.open("timetravel", () => window.LanMapTimeTravel.open()); });
      m.querySelector("#v42-m-pt")?.addEventListener("click", () => { close(); window.LanMapFeatures.open("pathtrace", () => window.LanMapPathTrace.open()); });
      m.querySelector("#v42-m-inb")?.addEventListener("click", () => { close(); window.LanMapFeatures.open("inbox", () => window.LanMapInbox.open()); });
      m.querySelector("#v43-m-risers")?.addEventListener("click", () => { close(); window.LanMapRisers.open(); });
      m.querySelector("#v43-m-mobile")?.addEventListener("click", () => { close(); window.open("/mobile", "_blank", "noopener"); });
      m.querySelector("#v44-m-chaos")?.addEventListener("click", () => { close(); window.LanMapFeatures.open("failover", () => window.LanMapFailoverSim.open()); });
      m.querySelector("#v45-m-ai")?.addEventListener("click", () => { close(); window.LanMapFeatures.open("copilot", () => window.LanMapCopilot.open()); });
    });
    if (anchor.classList.contains("topbar-actions")) anchor.appendChild(btn);
    else anchor.parentElement.insertBefore(btn, anchor);
  }

  function boot() {
    setTimeout(mountMapToolsMenu, 350);
    window.addEventListener("lanmap:langchange", mountMapToolsMenu);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
