/* Z9 Control Center — The button Map tools above the map, and its window. */
(() => {
  "use strict";

  const { t, esc, openModal } = window.Z9Core;

  function mountMapToolsMenu() {
    const existing = document.getElementById("v42-tools-btn");
    if (existing) {
      existing.textContent = "🧭 " + t("mapToolsBtn", "Map tools");
      existing.title = t("mapToolsTip", "Map tools: time travel, path tracer, discovered devices, risers, chaos simulator, AI copilot");
      return;
    }
    const anchor = document.querySelector(".topbar-actions");
    if (!anchor) return;
    const btn = document.createElement("button");
    btn.id = "v42-tools-btn";
    btn.type = "button";
    btn.className = "btn";
    btn.textContent = "🧭 " + t("mapToolsBtn", "Map tools");
    btn.title = t("mapToolsTip", "Map tools: time travel, path tracer, discovered devices, risers, chaos simulator, AI copilot");
    btn.addEventListener("click", () => {
      const m = openModal("v42-tools-modal", `🧭 ${esc(t("mapToolsTitle", "NOC Visibility & Diagnostics Tools"))}`, `
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px">
          <button type="button" class="btn" id="v42-m-tt" style="justify-content:flex-start;padding:10px">🕰️ ${esc(t("commonTimeTravel", "Topology Time-Travel"))}</button>
          <button type="button" class="btn" id="v42-m-pt" style="justify-content:flex-start;padding:10px">📡 ${esc(t("commonPathTracer", "Visual Path & Hop Tracer"))}</button>
          <button type="button" class="btn" id="v42-m-inb" style="justify-content:flex-start;padding:10px;display:inline-flex;align-items:center;gap:6px">${window.Z9Icons?.svgIcon ? window.Z9Icons.svgIcon("inbox", 14, true) : ""}${esc(t("inboxTitle", "Discovered Devices Inbox"))}</button>
          <button type="button" class="btn z9-in-cmdb" id="z9-m-cmdb" style="justify-content:flex-start;padding:10px;display:inline-flex;align-items:center;gap:6px">${window.Z9Core.ico("database", 14)} CMDB</button>
          <button type="button" class="btn" id="v43-m-risers" style="justify-content:flex-start;padding:10px">🏢 ${esc(t("commonRisersTitle", "Multi-Floor & Multi-Building Riser Links"))}</button>
          <button type="button" class="btn" id="v43-m-mobile" style="justify-content:flex-start;padding:10px">📱 ${esc(t("toolsOpenMobile", "Open Mobile View"))}</button>
          <button type="button" class="btn" id="v44-m-chaos" style="justify-content:flex-start;padding:10px">✂️ ${esc(t("toolsChaosTitle", "Chaos / Failover Simulator (Click to Cut Cable)"))}</button>
          <a href="/api/v44/compliance-pack" download class="btn" style="justify-content:flex-start;padding:10px;text-decoration:none">📦 ${esc(t("reportCompPackBtn", "Compliance & MSP Audit Pack (ZIP)"))}</a>
          <button type="button" class="btn" id="v45-m-ai" style="justify-content:flex-start;padding:10px">🤖 ${esc(t("toolsAiModalTitle", "Local AI / Ollama Z9 Copilot"))}</button>
        </div>
      `);
      const close = () => m.classList.remove("open");
      m.querySelector("#v42-m-tt")?.addEventListener("click", () => { close(); window.Z9Features.open("timetravel", () => window.Z9TimeTravel.open()); });
      m.querySelector("#v42-m-pt")?.addEventListener("click", () => { close(); window.Z9Features.open("pathtrace", () => window.Z9PathTrace.open()); });
      m.querySelector("#v42-m-inb")?.addEventListener("click", () => { close(); window.Z9Features.open("inbox", () => window.Z9Inbox.open()); });
      m.querySelector("#z9-m-cmdb").addEventListener("click", () => { close(); window.Z9CmdbLink.go(""); });
      m.querySelector("#v43-m-risers")?.addEventListener("click", () => { close(); window.Z9Risers.open(); });
      m.querySelector("#v43-m-mobile")?.addEventListener("click", () => { close(); window.open("/mobile", "_blank", "noopener"); });
      m.querySelector("#v44-m-chaos")?.addEventListener("click", () => { close(); window.Z9Features.open("failover", () => window.Z9FailoverSim.open()); });
      m.querySelector("#v45-m-ai")?.addEventListener("click", () => { close(); window.Z9Features.open("copilot", () => window.Z9Copilot.open()); });
    });
    anchor.appendChild(btn);
  }

  function boot() {
    setTimeout(mountMapToolsMenu, 350);
    window.addEventListener("z9:langchange", mountMapToolsMenu);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
