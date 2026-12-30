/* Z9 Control Center — Short texts for the cards: numbers, times, and an empty list. */
(() => {
  "use strict";

  const { esc, serverText } = window.Z9Core;

  function fmtNum(val, digits = 1) {
    if (val === null || val === undefined || !Number.isFinite(Number(val))) return "—";
    const n = Number(val);
    return Number.isInteger(n) ? String(n) : n.toFixed(digits);
  }

  function fmtMs(val) {
    if (val === null || val === undefined || !Number.isFinite(Number(val))) return "—";
    const n = Number(val);
    return n >= 100 ? n.toFixed(0) : n.toFixed(1);
  }

  function fmtMbps(val) {
    if (val === null || val === undefined || !Number.isFinite(Number(val))) return "—";
    const n = Number(val);
    if (n >= 100) return n.toFixed(0);
    if (n >= 10) return n.toFixed(1);
    return n.toFixed(2);
  }

  function fmtPct(val) {
    if (val === null || val === undefined || !Number.isFinite(Number(val))) return "—";
    return `${Math.round(Number(val))}%`;
  }

  function fmtTimeShort(tsOrMs) {
    if (!tsOrMs) return "";
    if (window.Z9I18n?.formatTime) return window.Z9I18n.formatTime(tsOrMs);
    const d = new Date(tsOrMs);
    if (isNaN(d.getTime())) return "";
    return d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  }

  const daysShort = (n) => serverText("tlsRadarDaysShort", "{n} d", { n });

  // For a list with nothing in it: the text, or why it could not be loaded.
  const emptyHint = (problem, text) => (problem
    ? `<div class="hint" style="color:var(--amber)">⚠ ${esc(problem)}</div>` : `<div class="hint">${esc(text)}</div>`);

  // The languages of the page by their own names, as options of a select.
  const LANGUAGES = {
    en: "English", fi: "Suomi", sv: "Svenska", de: "Deutsch", fr: "Français", es: "Español", it: "Italiano", pt: "Português (Portugal)", nl: "Nederlands", pl: "Polski",
    cs: "Čeština", da: "Dansk", nb: "Norsk", et: "Eesti", lv: "Latviešu", lt: "Lietuvių", hu: "Magyar", sk: "Slovenčina", sl: "Slovenščina", bg: "Български",
    el: "Ελληνικά", uk: "Українська", sr: "Srpski", sq: "Shqip", is: "Íslenska", ga: "Gaeilge", mt: "Malti", ja: "日本語", ko: "한국어", hi: "हिन्दी", th: "ไทย",
    ro: "Română", hr: "Hrvatski", tr: "Türkçe", "pt-br": "Português (Brasil)", id: "Bahasa Indonesia", fil: "Filipino", "zh-cn": "简体中文", "zh-tw": "繁體中文", ar: "العربية", ur: "اردو",
  };
  const languageOptions = (picked = window.Z9I18n?.getLang?.() || "en") => Object.entries(LANGUAGES)
    .map(([code, name]) => `<option value="${code}" ${code === picked ? "selected" : ""}>${name}</option>`).join("");

  Object.assign(window.Z9Core, { languageOptions, fmtNum, fmtMs, fmtMbps, fmtPct, fmtTimeShort, daysShort, emptyHint });
})();
