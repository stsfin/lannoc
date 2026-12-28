/* Z9 Control Center — What the server remembers about the page: theme, language, clock, start view and the Wi-Fi planner. */
(() => {
  "use strict";

  const { postJson, onSettings, toast, t } = window.Z9Core;

  window.Z9Currency = { code: "EUR", symbol: "€" };

  onSettings((res) => {
    if (res && typeof res.currency === "string" && res.currency) {
      window.Z9Currency = { code: res.currency, symbol: res.currencySymbol || res.currency };
      const curSel = document.getElementById("currency-select");
      if (curSel) {
        if (![...curSel.options].some((o) => o.value === res.currency)) {
          const opt = document.createElement("option");
          opt.value = res.currency;
          opt.textContent = `${res.currencySymbol || res.currency} ${res.currency}`;
          curSel.appendChild(opt);
        }
        curSel.value = res.currency;
      }
      window.dispatchEvent(new CustomEvent("z9:currency-changed", { detail: window.Z9Currency }));
    }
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
          window.Z9I18n?.setTimeFormat?.(String(ui.timeFormat));
          const tfSel = document.getElementById("time-format-select");
          if (tfSel) tfSel.value = String(ui.timeFormat);
        }
        if (ui.dateFormat && !localStorage.getItem("lanmap_date_format_v1")) {
          localStorage.setItem("lanmap_date_format_v1", String(ui.dateFormat));
          window.Z9I18n?.setDateFormat?.(String(ui.dateFormat));
          const dfSel = document.getElementById("date-format-select");
          if (dfSel) dfSel.value = String(ui.dateFormat);
        }
        if (ui.wifiPlannerPositions && typeof ui.wifiPlannerPositions === "object") {
          const d = window.Z9App?.getData?.();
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

  function bindCurrencySelect() {
    const curSel = document.getElementById("currency-select");
    if (!curSel || curSel.dataset.z9Bound) return;
    curSel.dataset.z9Bound = "1";
    curSel.addEventListener("change", async () => {
      if (document.body.classList.contains("readonly-mode")) return;
      try {
        const res = await postJson("/api/settings", { currency: curSel.value }, { "Content-Type": "application/json" });
        const s = res?.settings || res || {};
        window.Z9Currency = { code: s.currency || curSel.value, symbol: s.currencySymbol || curSel.value };
        toast(t("currencySavedToast", "Server currency updated to {cur}").replace("{cur}", window.Z9Currency.code), "ok");
        window.dispatchEvent(new CustomEvent("z9:currency-changed", { detail: window.Z9Currency }));
      } catch (e) {
        toast(e.message, "err");
      }
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bindCurrencySelect);
  else bindCurrencySelect();

  window.Z9UiPreferences = { save };
})();
