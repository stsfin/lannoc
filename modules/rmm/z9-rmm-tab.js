/* Z9 Control Center — The RMM tab: its button, loading its page when it is opened, and what other parts of Z9 open in it. */
(() => {
  "use strict";

  const { t, esc, ico } = window.LanMapCore;
  const { RMM_SEEN_KEY, S, afterLoad, hasRmmPerm, refreshRmmCache, reloadRmmPage, renderRmmTabView, rmmHeaders } = window.LanMapRmmStore;
  const { renderRustRmmCard } = window.LanMapRmmAgentCard;

  const RMM_TAB_KEY = "lanmap_rmm_tab_v1";

  function isRmmTabEnabled(enrolledCount = -1) {
    try {
      const v = localStorage.getItem(RMM_TAB_KEY);
      if (v === "1") return true;
      if (v === "0") return false;
      if (enrolledCount >= 0) return enrolledCount > 0;
      if (S.agents.length > 0) return true;
      return localStorage.getItem(RMM_SEEN_KEY) === "1";
    } catch (_) {}
    return enrolledCount > 0 || S.agents.length > 0;
  }

  function setRmmTabEnabled(v) {
    try { localStorage.setItem(RMM_TAB_KEY, v ? "1" : "0"); } catch (_) {}
    syncRmmTabVisibility();
  }

  function openRmmTabForAgent(agentId = "") {
    S.sub = "endpoints";
    if (agentId) S.selId = agentId;
    if (!isRmmTabEnabled()) setRmmTabEnabled(true);
    syncRmmTabVisibility();
    document.getElementById("tab-rmm")?.click();
  }

  // Opens RMM with only this customer's endpoints ("" for all).
  function openRmmTabForCustomer(customerId = "") {
    S.custFilter = customerId;
    S.search = "";
    S.selId = "";
    openRmmTabForAgent();
  }

  // For search results and links in other tabs.
  window.LanMapRmmConsole = {
    showAgent: (id) => openRmmTabForAgent(id), // with the list's filters as they are
    openAgent: (id) => { S.custFilter = ""; S.search = ""; openRmmTabForAgent(id); },
    openCustomer: openRmmTabForCustomer,
    headers: () => rmmHeaders(),
    can: (perm) => hasRmmPerm(perm),
  };

  function syncRmmTabVisibility(enrolledCount = -1) {
    const enabled = isRmmTabEnabled(enrolledCount);
    const tabsWrap = document.getElementById("tab-map")?.parentElement;
    if (!tabsWrap) return;
    let tabBtn = document.getElementById("tab-rmm");
    let viewEl = document.getElementById("rmm-view");
    if (!enabled) {
      if (tabBtn) tabBtn.classList.add("hidden");
      if (viewEl) viewEl.classList.add("hidden");
      return;
    }
    if (!tabBtn) {
      tabBtn = document.createElement("button");
      tabBtn.type = "button";
      tabBtn.className = "tab-btn";
      tabBtn.id = "tab-rmm";
      const anchor = document.getElementById("tab-tools");
      if (anchor) anchor.insertAdjacentElement("beforebegin", tabBtn);
      else tabsWrap.appendChild(tabBtn);
    }
    if (tabBtn.dataset.rmmWired !== "1") {
      tabBtn.dataset.rmmWired = "1";
      tabBtn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === tabBtn));
        ["map-view", "map-wrap", "table-view", "rack-view", "campus-view", "ipam-view", "zigbee-view", "services-view", "stats-view", "audit-view", "flows-view", "tools-view", "settings-view", "map-subbar"].forEach((id) => {
          document.getElementById(id)?.classList.add("hidden");
        });
        document.getElementById("rmm-view")?.classList.remove("hidden");
        renderRmmTabView();
      });
      document.querySelectorAll(".tab-btn").forEach((b) => {
        if (b.id !== "tab-rmm") {
          b.addEventListener("click", () => {
            tabBtn?.classList.remove("active");
            document.getElementById("rmm-view")?.classList.add("hidden");
          });
        }
      });
    }
    tabBtn.classList.remove("hidden");
    tabBtn.innerHTML = `${ico("shield", 15)}${esc(t("v56RmmTab", "RMM"))}`;

    if (!viewEl) {
      viewEl = document.createElement("div");
      viewEl.id = "rmm-view";
      viewEl.className = "hidden";
      viewEl.style.cssText = "padding:16px 20px 42px;overflow:auto;height:calc(100vh - 54px);box-sizing:border-box;background:var(--bg)";
      const toolsV = document.getElementById("tools-view") || document.body;
      toolsV.insertAdjacentElement("afterend", viewEl);
    }
  }

  // The page itself (z9-rmm-page.js) and all its parts are loaded with the first drawing.
  async function draw(skipFetch, keep) {
    const view = document.getElementById("rmm-view");
    if (view && await window.LanMapFeatures.loadInto(view, "rmm", () => draw())) await window.LanMapRmmPage.draw(skipFetch, keep);
  }

  window.LanMapRmmTab = { draw, isRmmTabEnabled, setRmmTabEnabled };

  afterLoad.push(() => syncRmmTabVisibility(S.agents.length));

  function boot() {
    syncRmmTabVisibility();
    refreshRmmCache();
    setTimeout(renderRustRmmCard, 750);
    const shown = () => { const v = document.getElementById("rmm-view"); return v && !v.classList.contains("hidden"); };
    window.addEventListener("lanmap:signed-in", () => {
      renderRustRmmCard();
      if (shown()) reloadRmmPage(); else refreshRmmCache();
    });
    window.addEventListener("lanmap:langchange", () => {
      syncRmmTabVisibility();
      renderRustRmmCard();
      if (shown()) renderRmmTabView(true);
    });
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(renderRustRmmCard, 200));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
