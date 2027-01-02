/* Z9 Control Center — The tab of the MSP dashboard: showing and hiding it, and loading the dashboard when it is opened. */
(() => {
  "use strict";

  const { t, esc, ico } = window.Z9Core;
  const TAB_KEY = "z9_show_msp_tab_v1";

  function hide() {
    document.getElementById("v61-msp-view")?.classList.add("hidden");
    document.getElementById("tab-msp")?.classList.remove("active");
  }

  function show() {
    ["map-subbar", "map-view", "table-view", "rack-view", "ipam-view", "zigbee-view", "services-view",
      "campus-view", "stats-view", "audit-view", "flows-view", "rmm-view", "tickets-view", "kb-view", "cmdb-view", "itam-view", "tools-view", "settings-view"
    ].forEach((id) => document.getElementById(id)?.classList.add("hidden"));
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.getElementById("tab-msp")?.classList.add("active");

    let view = document.getElementById("v61-msp-view");
    if (!view) {
      view = document.createElement("div");
      view.id = "v61-msp-view";
      view.style.cssText = "padding:16px 20px 64px;max-width:1460px;margin:0 auto;overflow-y:auto";
      const mapEl = document.getElementById("map-view");
      if (mapEl && mapEl.parentNode) mapEl.parentNode.insertBefore(view, mapEl);
      else document.body.appendChild(view);
    }
    view.classList.remove("hidden");
    return view;
  }

  // atStart: opened as the start page
  async function open({ atStart = false } = {}) {
    const view = show();
    if (await window.Z9Features.loadInto(view, "msp", () => open())) await window.Z9MspPage.draw(view, atStart);
  }

  const tabShown = () => { try { return localStorage.getItem(TAB_KEY) === "1"; } catch (_) { return false; } };

  // Shows or hides the tab; keep: also after a reload of the page.
  function showTab(on, keep = true) {
    if (keep) try { localStorage.setItem(TAB_KEY, on ? "1" : "0"); } catch (_) { /* until the next reload */ }
    document.getElementById("tab-msp")?.classList.toggle("hidden", !on);
    for (const id of ["v61-msp-tab-vis", "p17-vis-msp"]) {
      const box = document.getElementById(id);
      if (box) box.checked = on;
    }
  }

  const tabHtml = () => `${ico("shield", 13)}<span>${esc(t("tabVisMsp", "MSP"))}</span>`;

  function mountTab() {
    const mapTab = document.getElementById("tab-map");
    if (!mapTab?.parentNode || document.getElementById("tab-msp")) return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "tab-btn" + (tabShown() ? "" : " hidden");
    btn.id = "tab-msp";
    btn.style.cssText = "display:inline-flex;align-items:center;gap:5px";
    btn.innerHTML = tabHtml();
    btn.title = t("mspDashTitle", "MSP Command Dashboard");
    btn.addEventListener("click", () => open());
    mapTab.parentNode.insertBefore(btn, mapTab.nextSibling);
    // Hide the page whenever any other tab is clicked, also one that is added later (RMM)
    document.addEventListener("click", (ev) => {
      const tab = ev.target.closest?.(".tab-btn");
      if (tab && tab.id !== "tab-msp") hide();
    }, true);
  }

  window.Z9MspDashboard = { open, hide, tabShown, showTab };

  window.addEventListener("z9:langchange", () => {
    const btn = document.getElementById("tab-msp");
    if (btn) {
      btn.innerHTML = tabHtml();
      btn.title = t("mspDashTitle", "MSP Command Dashboard");
    }
    if (document.getElementById("v61-msp-view")?.classList.contains("hidden") === false) open();
  });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(mountTab, 200));
  else setTimeout(mountTab, 200);
})();
