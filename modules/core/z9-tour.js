/* Z9 Control Center — The interactive tour: points at the main tabs one after the other. */
(() => {
  "use strict";

  const { t, esc } = window.Z9Core;
  const TOUR_KEY = "z9_tour_done_v1";
  const STEPS = [
    { sel: "#tab-map", titleKey: "tourS1Title", titleFb: "🗺️ Interactive Topology Map", bodyKey: "tourS1Body", bodyFb: "Drag devices, inspect links, view live Wi-Fi heatmaps, and click any device to open the Inspector." },
    { sel: "#tab-table", titleKey: "tourDevTitle", titleFb: "📋 Devices", bodyKey: "tourDevBody", bodyFb: "Every device on the map as a sortable table, with site, building, room and floor columns. Choose the columns with the Columns button." },
    { sel: "#v61-omni-btn", titleKey: "tourS2Title", titleFb: "🔍 Command Palette (Ctrl+K / ⌘K)", bodyKey: "tourS2Body", bodyFb: "Press Ctrl+K, ⌘K, or / anywhere to instantly jump to any IP, MAC, tab, setting, or NOC action." },
    { sel: "#tab-audit", titleKey: "tourS4Title", titleFb: "🛡️ Audit, Security & Compliance", bodyKey: "tourS4Body", bodyFb: "Review the Network Event Timeline, Firewall VLAN Matrix, Canary Port Trap, CVE Radar, and Cable Book." },
    { sel: "#tab-flows", titleKey: "tourS5Title", titleFb: "⚡ Visual Automation & Flows", bodyKey: "tourS5Body", bodyFb: "Build drag-and-drop self-healing workflows, Wake-on-LAN boot sequences, and SSH Key Vault scripts." },
    { sel: "#tab-rmm", titleKey: "tourRmmTitle", titleFb: "🖥️ RMM Endpoints", bodyKey: "tourRmmBody", bodyFb: "Install the Z9 Control Center agent on Windows, macOS and Linux computers to see their health, software and updates, and to open a remote terminal or desktop." },
    { sel: "#tab-tools", titleKey: "tourS3Title", titleFb: "🧰 Dedicated Tools & Print Studio", bodyKey: "tourS3Body", bodyFb: "Access NOC utilities, the live QR & Cable Label Print Studio, Daily Guest Wi-Fi QR rotation, and Local AI Copilot." },
    { sel: "#tab-settings", titleKey: "tourS6Title", titleFb: "⚙️ Categorized Settings Hub", bodyKey: "tourS6Body", bodyFb: "Configure routers, SQL Business Mode, Local AI / Ollama, integrations, and security — all searchable and protected in Read-Only mode." },
  ];

  function start() {
    let idx = 0;
    if (document.getElementById("v47-tour-overlay")) return;
    const ov = document.createElement("div");
    ov.id = "v47-tour-overlay";
    ov.style.cssText = "position:fixed;inset:0;z-index:99990;background:rgba(2,6,23,.62);pointer-events:auto";
    document.body.appendChild(ov);

    const ring = document.createElement("div");
    ring.style.cssText = "position:fixed;z-index:99991;border:2px solid #38bdf8;border-radius:10px;box-shadow:0 0 0 4px rgba(56,189,248,.28);pointer-events:none;transition:all .2s ease";
    ov.appendChild(ring);

    const pop = document.createElement("div");
    pop.style.cssText = "position:fixed;z-index:99992;width:min(360px,90vw);background:var(--panel,#111827);color:var(--text,#f8fafc);border:1px solid #38bdf8;border-radius:12px;padding:14px 16px;box-shadow:0 18px 50px rgba(0,0,0,.6)";
    ov.appendChild(pop);

    const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); finish(); } };
    const finish = () => {
      try { localStorage.setItem(TOUR_KEY, "1"); } catch (_) {}
      window.removeEventListener("keydown", onKey, true);
      ov.remove();
    };
    window.addEventListener("keydown", onKey, true);

    const showStep = () => {
      const st = STEPS[idx];
      const el = document.querySelector(st.sel);
      window.Z9Sidebar?.reveal(el);
      if (el?.offsetParent) { // a tab can be hidden
        const r = el.getBoundingClientRect();
        ring.style.display = "block";
        ring.style.left = `${Math.max(4, r.left - 4)}px`;
        ring.style.top = `${Math.max(4, r.top - 4)}px`;
        ring.style.width = `${r.width + 8}px`;
        ring.style.height = `${r.height + 8}px`;
        const px = Math.min(window.innerWidth - 375, Math.max(12, r.left));
        const py = Math.min(window.innerHeight - 190, r.bottom + 14);
        pop.style.left = `${px}px`;
        pop.style.top = `${py}px`;
        pop.style.transform = "";
      } else {
        ring.style.display = "none";
        pop.style.left = "50%";
        pop.style.top = "30%";
        pop.style.transform = "translateX(-50%)";
      }
      pop.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
          <h3 style="margin:0;font-size:14px;font-weight:700;display:inline-flex;align-items:center">${esc(t(st.titleKey, st.titleFb))}</h3>
          <span class="badge">${idx + 1} / ${STEPS.length}</span>
        </div>
        <div style="font-size:12.5px;color:var(--muted);line-height:1.45;margin-bottom:12px">${esc(t(st.bodyKey, st.bodyFb))}</div>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <button type="button" class="btn xs" id="v47-t-skip">${esc(t("tourSkipBtn", "Skip"))}</button>
          <div style="display:flex;gap:6px">
            ${idx > 0 ? `<button type="button" class="btn xs" id="v47-t-prev">←</button>` : ""}
            <button type="button" class="btn xs primary" id="v47-t-next">${idx === STEPS.length - 1 ? `✓ ${esc(t("tourDoneBtn", "Finish"))}` : `${esc(t("tourNextBtn", "Next"))} →`}</button>
          </div>
        </div>
      `;
      pop.querySelector("#v47-t-skip")?.addEventListener("click", finish);
      pop.querySelector("#v47-t-prev")?.addEventListener("click", () => { idx = Math.max(0, idx - 1); showStep(); });
      pop.querySelector("#v47-t-next")?.addEventListener("click", () => {
        if (idx >= STEPS.length - 1) finish();
        else { idx += 1; showStep(); }
      });
      window.Z9Icons?.applyIcons?.();
    };
    showStep();
  }

  window.Z9Tour = { start };
})();
