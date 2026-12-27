/* Z9 Control Center — The menus of the toolbar, the colour theme, and Esc. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const { S, render, fitView, renderInspector } = P;

  // Theme switcher (persisted in localStorage, synced with Settings tab)
  const THEME_KEY = "lanmap_theme_v1";
  const themeSel = document.getElementById("theme-select");
  const setThemeSel = document.getElementById("set-theme");
  function applyTheme(theme) {
    const valid = ["charcoal", "nordic", "graphite", "fjord", "navy", "slate", "paper", "light"].includes(theme) ? theme : "charcoal";
    document.documentElement.setAttribute("data-theme", valid);
    if (themeSel) themeSel.value = valid;
    if (setThemeSel) setThemeSel.value = valid;
    localStorage.setItem(THEME_KEY, valid);
  }
  applyTheme(localStorage.getItem(THEME_KEY) || "charcoal");
  if (themeSel) themeSel.addEventListener("change", (e) => applyTheme(e.target.value));
  if (setThemeSel) setThemeSel.addEventListener("change", (e) => applyTheme(e.target.value));

  // Topbar Dropdown Popovers
  function closeAllToolbarMenus(exceptMenu = null) {
    document.querySelectorAll(".tb-menu.open").forEach(m => {
      if (m !== exceptMenu) {
        m.classList.remove("open");
        m.querySelector(".tb-menu-btn")?.setAttribute("aria-expanded", "false");
      }
    });
  }
  document.querySelectorAll(".tb-menu").forEach(menu => {
    const trigger = menu.querySelector(".tb-menu-btn");
    if (trigger) {
      trigger.addEventListener("click", (e) => {
        e.stopPropagation();
        const willOpen = !menu.classList.contains("open");
        closeAllToolbarMenus(menu);
        menu.classList.toggle("open", willOpen);
        trigger.setAttribute("aria-expanded", willOpen ? "true" : "false");
      });
    }
    menu.querySelectorAll(".tb-dropdown button.btn").forEach(btn => {
      btn.addEventListener("click", () => {
        // Keep View menu open when toggling overlays/flags; close one-shot action menus
        if (menu.id !== "menu-view") closeAllToolbarMenus();
      });
    });
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest?.(".tb-menu")) closeAllToolbarMenus();
  });

  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (S.protocolSubMap) {
        S.protocolSubMap = null;
        S.selected = null;
        render();
        renderInspector();
        fitView();
      }
    }
  });

  Object.assign(P, { closeAllToolbarMenus });
})();
