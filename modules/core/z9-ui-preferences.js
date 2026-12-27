/* Z9 Control Center — What the server remembers about the page: theme, language, clock, start view and the Wi-Fi planner. */
(() => {
  "use strict";

  const { postJson, onSettings } = window.LanMapCore;

  onSettings((res) => {
    const ui = res?.uiPreferences;
    if (ui && typeof ui === "object") {
      try {
        if (ui.defaultView && !localStorage.getItem("lanmap_default_view_v1")) {
          localStorage.setItem("lanmap_default_view_v1", JSON.stringify(ui.defaultView));
        }
        if (ui.theme && !localStorage.getItem("lanmap_theme_v1")) {
          localStorage.setItem("lanmap_theme_v1", String(ui.theme));
        }
        if (ui.lang && !localStorage.getItem("lanmap_lang_v1")) {
          localStorage.setItem("lanmap_lang_v1", String(ui.lang));
        }
        if (ui.timeFormat && !localStorage.getItem("lanmap_time_format_v1")) {
          localStorage.setItem("lanmap_time_format_v1", String(ui.timeFormat));
          window.LanMapI18n?.setTimeFormat?.(String(ui.timeFormat));
          const tfSel = document.getElementById("time-format-select");
          if (tfSel) tfSel.value = String(ui.timeFormat);
        }
        if (ui.dateFormat && !localStorage.getItem("lanmap_date_format_v1")) {
          localStorage.setItem("lanmap_date_format_v1", String(ui.dateFormat));
          window.LanMapI18n?.setDateFormat?.(String(ui.dateFormat));
          const dfSel = document.getElementById("date-format-select");
          if (dfSel) dfSel.value = String(ui.dateFormat);
        }
        if (typeof ui.ipv6Enabled === "boolean" && localStorage.getItem("lanmap_ipv6_enabled_v1") === null) {
          localStorage.setItem("lanmap_ipv6_enabled_v1", ui.ipv6Enabled ? "true" : "false");
          const v6Chk = document.getElementById("set-ipv6-enabled");
          if (v6Chk) v6Chk.checked = ui.ipv6Enabled;
        }
        if (ui.wifiPlannerPositions && typeof ui.wifiPlannerPositions === "object") {
          const d = window.LanMapApp?.getData?.();
          if (d && Array.isArray(d.nodes)) {
            for (const n of d.nodes) {
              const p = ui.wifiPlannerPositions[n.id];
              if (p && p.fpX != null && p.fpY != null && (n.fpX == null || n.fpY == null)) {
                n.fpX = Number(p.fpX);
                n.fpY = Number(p.fpY);
              }
            }
          }
        }
      } catch {}
    }
  });

  async function save(partial) {
    if (!partial || typeof partial !== "object") return;
    if (document.body.classList.contains("readonly-mode")) return;
    try {
      await postJson("/api/settings", { uiPreferences: partial }, { "Content-Type": "application/json" });
    } catch {}
  }

  window.LanMapUiPreferences = { save };
})();
