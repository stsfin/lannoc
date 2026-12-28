/* Z9 Control Center — Styles that many pages share, a short sign on refresh buttons, and pages that stay where they are after a click. */
(() => {
  "use strict";

  function installScrollJumpGuard() {
    ["stats-view", "audit-view"].forEach((vid) => {
      const view = document.getElementById(vid);
      if (!view || view.dataset.v41ScrollGuard) return;
      view.dataset.v41ScrollGuard = "1";
      view.addEventListener("click", (e) => {
        const btn = e.target?.closest?.("button");
        if (!btn || btn.classList.contains("v42-dep-link") || btn.classList.contains("v40-jump")) return;
        const y = view.scrollTop;
        if (y <= 10) return;
        const restore = () => { if (view.scrollTop < 10 && y > 10) view.scrollTop = y; };
        requestAnimationFrame(restore);
        setTimeout(restore, 60);
        setTimeout(restore, 220);
      }, true);
    });
  }

  function normalizeRefreshButtons() {
    document.querySelectorAll('#stats-grid button.primary, #audit-grid button.primary').forEach((btn) => {
      const id = (btn.id || "").toLowerCase();
      const txt = btn.textContent || "";
      if (/[🔄↻]/u.test(txt) || /refresh|ref\b|ref-|sync|check/.test(id)) {
        btn.classList.remove("primary");
      }
    });
  }

  function installRefreshButtonFeedback() {
    if (document.body.dataset.v41RefFb) return;
    document.body.dataset.v41RefFb = "1";
    normalizeRefreshButtons();
    setTimeout(normalizeRefreshButtons, 900);
    setTimeout(normalizeRefreshButtons, 2200);
    // Shows that the click was noticed. Whether it worked is for the card to say.
    document.addEventListener("click", (e) => {
      const btn = e.target?.closest?.("button");
      if (!btn || btn.disabled) return;
      if (!/[🔄↻]/u.test(btn.textContent || "") && !/refresh|ref\b|ref-|sync|check/.test((btn.id || "").toLowerCase())) return;
      btn.classList.add("v41-btn-busy");
      setTimeout(() => btn.classList.remove("v41-btn-busy"), 600);
    }, true);
  }

  function boot() {
    installScrollJumpGuard();
    installRefreshButtonFeedback();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
