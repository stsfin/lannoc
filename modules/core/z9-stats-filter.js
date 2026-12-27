/* Z9 Control Center — The buttons above the cards on Stats that show only one kind of card. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;

  const STATS_CAT_RULES = {
    health: ["v40-advisor", "v26-health", "v41-backup", "v41-power", "v49-spot-price", "v49-presence", "v50-prusa-stats", "v42-ssl", "v42-arp", "stats-summary", "stats-status", "stats-uptime", "v39-kuma"],
    network: ["v38-ping", "v40-dns", "v42-speed", "v49-wifi-radar", "v29-portdiff", "v39-routing", "v38-fw", "v32-fiber", "v35-vpn", "v28-dnsblocker", "v33-pubip"],
    cloud: ["v31-azure", "v37-gcp", "v33-cloud", "v29-zfs", "v30-rmm", "v42-docker"],
    ops: ["v28-incidents", "v38-changes", "v30-ansible", "v42-runbooks"],
  };

  function classifyStatsCard(card) {
    const id = (card.id || "").toLowerCase();
    for (const [cat, pats] of Object.entries(STATS_CAT_RULES)) {
      if (pats.some((p) => id.includes(p))) return cat;
    }
    return "health";
  }

  function mountStatsFilterBar() {
    const view = document.getElementById("stats-view");
    const grid = document.getElementById("stats-grid");
    if (!view || !grid || document.getElementById("v41-stats-filter-bar")) return;
    let active = "all";
    try { active = localStorage.getItem("lanmap_stats_cat_v1") || "all"; } catch (_) {}
    const bar = document.createElement("div");
    bar.id = "v41-stats-filter-bar";
    bar.className = "v41-bar";
    const getCats = () => [
      ["all", t("v41StatAll", "All Cards")],
      ["health", t("v41StatHealth", "Health & Power")],
      ["network", t("v41StatNet", "Network & Diagnostics")],
      ["cloud", t("v41StatCloud", "Cloud & Infra")],
      ["ops", t("v41StatOps", "Ops & Automation")],
    ];
    let cats = getCats();
    const getCatCounts = () => {
      const counts = { all: 0, health: 0, network: 0, cloud: 0, ops: 0 };
      Array.from(grid.children).forEach((el) => {
        if (!el || el.classList.contains("hidden") || el.style.display === "none") return;
        if (!el.innerHTML || !el.innerHTML.trim()) return;
        const c = classifyStatsCard(el);
        counts.all += 1;
        if (counts[c] != null) counts[c] += 1;
      });
      return counts;
    };
    const renderBar = () => {
      cats = getCats();
      const counts = getCatCounts();
      if (active !== "all" && !counts[active]) {
        active = "all";
        try { localStorage.setItem("lanmap_stats_cat_v1", "all"); } catch (_) {}
      }
      const visibleCats = cats.filter(([k]) => k === "all" || (counts[k] || 0) > 0);
      bar.innerHTML = visibleCats.map(([k, lbl]) =>
        `<button type="button" class="v41-pill ${active === k ? "active" : ""}" data-cat="${k}">${esc(lbl)}${k !== "all" ? ` <span style="opacity:.7">(${counts[k]})</span>` : ""}</button>`
      ).join("");
      bar.querySelectorAll(".v41-pill").forEach((b) => {
        b.addEventListener("click", () => {
          active = b.dataset.cat;
          try { localStorage.setItem("lanmap_stats_cat_v1", active); } catch (_) {}
          renderBar();
          applyFilter();
        });
      });
    };
    const applyFilter = () => {
      Array.from(grid.children).forEach((el) => {
        if (active === "all") el.classList.remove("v41-cat-hidden");
        else el.classList.toggle("v41-cat-hidden", classifyStatsCard(el) !== active);
      });
    };
    view.insertBefore(bar, grid);
    renderBar();
    window.addEventListener("lanmap:langchange", renderBar);
    applyFilter();
    const mo = new MutationObserver(() => { renderBar(); applyFilter(); });
    mo.observe(grid, { childList: true });
  }

  function boot() {
    mountStatsFilterBar();
    document.getElementById("tab-stats")?.addEventListener("click", mountStatsFilterBar);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
