/* Z9 Control Center — Styles that many pages share, a short sign on refresh buttons, and pages that stay where they are after a click. */
(() => {
  "use strict";

  function injectStyles() {
    if (document.getElementById("v41-styles")) return;
    const st = document.createElement("style");
    st.id = "v41-styles";
    st.textContent = `
      .v41-bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 auto 12px;max-width:1180px}
      #stats-grid .stats-chart-card .settings-card-head,#audit-grid .stats-chart-card .settings-card-head,#stats-grid .v24-head,#audit-grid .v24-head,#tools-view .settings-card-head{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;max-width:100%}
      .ln-head-left{display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-width:0;flex:1 1 180px}
      .ln-head-right{display:inline-flex;align-items:center;gap:5px;flex-wrap:wrap;flex-shrink:0;margin-left:auto}
      #stats-grid .stats-chart-card .settings-card-head h2,#stats-grid .stats-chart-card .settings-card-head h3,#audit-grid .stats-chart-card .settings-card-head h2,#audit-grid .stats-chart-card .settings-card-head h3,#stats-grid .v24-head h3,#audit-grid .v24-head h3{min-width:0;white-space:normal;word-break:break-word;font-size:14px;font-weight:700;margin:0;line-height:1.25}
      #stats-grid .stats-chart-card .settings-card-head .badge,#audit-grid .stats-chart-card .settings-card-head .badge,#stats-grid .v24-head .badge,#audit-grid .v24-head .badge{white-space:nowrap;flex-shrink:0}
      .v41-pill{padding:5px 12px;border-radius:999px;border:1px solid var(--border);background:var(--panel);color:var(--muted);cursor:pointer;font-size:12px;font-weight:600;transition:all .15s}
      .v41-pill.active,.v41-pill:hover{border-color:var(--accent);color:var(--text);background:rgba(56,189,248,.14)}
      .v41-cat-hidden{display:none !important}
      #stats-grid > .stats-chart-card:empty,#audit-grid > .stats-chart-card:empty{display:none !important}
      #stats-view,#audit-view{overflow-anchor:none}
      .btn:active{filter:brightness(1.18)}
      .v41-btn-busy{border-color:var(--accent,#38bdf8) !important;color:var(--accent,#38bdf8) !important;background:rgba(56,189,248,.14) !important}
      .modal-card{background:var(--panel,#111827);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);border-radius:12px;box-shadow:0 22px 60px rgba(0,0,0,.68);overflow:hidden}
      .modal-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 16px;border-bottom:1px solid var(--border,#334155);background:var(--panel-2,#1e293b)}
      .modal-head h3{margin:0;font-size:15px;font-weight:700}
    `;
    document.head.appendChild(st);
  }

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
    injectStyles();
    installScrollJumpGuard();
    installRefreshButtonFeedback();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
