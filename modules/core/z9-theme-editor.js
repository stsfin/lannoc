/* Z9 Control Center — Theme editor: colours of the user's own over the chosen theme, kept in this browser. */
(() => {
  "use strict";

  const { t, esc, saveFile, escapeCloses } = window.LanMapCore;
  const THEME_STORAGE_KEY = "lanmap_custom_theme_v1";
  const THEME_VARS = [
    { key: "--bg", labelKey: "themeVarBg", fallback: "Background" },
    { key: "--panel", labelKey: "themeVarPanel", fallback: "Panel" },
    { key: "--panel-2", labelKey: "themeVarPanel2", fallback: "Secondary Panel" },
    { key: "--surface", labelKey: "themeVarSurface", fallback: "Surface" },
    { key: "--border", labelKey: "themeVarBorder", fallback: "Border" },
    { key: "--text", labelKey: "themeVarText", fallback: "Primary Text" },
    { key: "--muted", labelKey: "themeVarMuted", fallback: "Muted Text" },
    { key: "--accent", labelKey: "themeVarAccent", fallback: "Accent" },
    { key: "--green", labelKey: "themeVarGreen", fallback: "Online / Green" },
    { key: "--amber", labelKey: "themeVarAmber", fallback: "Warning / Amber" },
    { key: "--red", labelKey: "themeVarRed", fallback: "Offline / Red" },
    { key: "--card-fill", labelKey: "themeVarCardFill", fallback: "Node Card Fill" },
    { key: "--card-title", labelKey: "themeVarCardTitle", fallback: "Node Title" },
    { key: "--card-sub", labelKey: "themeVarCardSub", fallback: "Node Subtitle" },
  ];

  const THEME_PRESETS = {
    midnightCyber: {
      "--bg": "#090d16", "--panel": "#101726", "--panel-2": "#182238", "--surface": "#0c1220",
      "--border": "#263554", "--text": "#e6f0ff", "--muted": "#8ca3c7", "--accent": "#00e5ff",
      "--green": "#22c55e", "--amber": "#f59e0b", "--red": "#ef4444",
      "--card-fill": "#131d31", "--card-title": "#f8fafc", "--card-sub": "#94a3b8",
    },
    matrixEmerald: {
      "--bg": "#07100c", "--panel": "#0d1b14", "--panel-2": "#13261d", "--surface": "#09140f",
      "--border": "#1e3f2f", "--text": "#e2f7ec", "--muted": "#7fb096", "--accent": "#10b981",
      "--green": "#34d399", "--amber": "#fbbf24", "--red": "#f87171",
      "--card-fill": "#102118", "--card-title": "#ecfdf5", "--card-sub": "#86efac",
    },
    amberNoc: {
      "--bg": "#14100c", "--panel": "#1e1712", "--panel-2": "#2a2018", "--surface": "#18130e",
      "--border": "#423225", "--text": "#fdf6ee", "--muted": "#b8a390", "--accent": "#f59e0b",
      "--green": "#4ade80", "--amber": "#fbbf24", "--red": "#fb7185",
      "--card-fill": "#221a14", "--card-title": "#fffbeb", "--card-sub": "#d6c3b0",
    },
    highContrast: {
      "--bg": "#000000", "--panel": "#0d0d0d", "--panel-2": "#1a1a1a", "--surface": "#050505",
      "--border": "#52525b", "--text": "#ffffff", "--muted": "#d4d4d8", "--accent": "#38bdf8",
      "--green": "#4ade80", "--amber": "#facc15", "--red": "#ff5555",
      "--card-fill": "#111111", "--card-title": "#ffffff", "--card-sub": "#e4e4e7",
    },
  };

  // A variable that is not in vars follows the chosen theme.
  function applyCustomThemeVars(vars) {
    const root = document.documentElement;
    for (const { key } of THEME_VARS) {
      if (vars?.[key]) root.style.setProperty(key, vars[key]);
      else root.style.removeProperty(key);
    }
  }

  function savedTheme() {
    try { return JSON.parse(localStorage.getItem(THEME_STORAGE_KEY)) || {}; } catch (_) { return {}; }
  }

  // Any CSS colour as the #rrggbb that a colour field needs; how see-through it is gets lost.
  function toHex(css) {
    const ctx = document.createElement("canvas").getContext("2d");
    ctx.fillStyle = css;
    const v = ctx.fillStyle;
    return v.startsWith("#") ? v : `#${v.match(/[\d.]+/g).slice(0, 3).map((n) => Math.round(n).toString(16).padStart(2, "0")).join("")}`;
  }

  function closeEditor() {
    applyCustomThemeVars(savedTheme());  // what was tried and not saved goes away
    document.getElementById("nocp-theme-backdrop")?.remove();
  }

  function openThemeEditor() {
    if (document.body.classList.contains("nocp-readonly")) return;
    closeEditor();
    const bd = document.createElement("div");
    bd.id = "nocp-theme-backdrop";
    bd.className = "nocp-backdrop open";
    bd.innerHTML = `
      <div class="nocp-modal" style="width:min(700px,95vw)">
        <div class="nocp-head">
          <strong>🎨 ${esc(t("themeEditorTitle", "Custom Theme Color Editor"))}</strong>
          <button type="button" class="btn xs" id="nocp-theme-close">✕</button>
        </div>
        <div class="nocp-body">
          <div class="nocp-row">
            <span class="hint">${esc(t("themePresetsLabel", "Presets:"))}</span>
            <button type="button" class="btn xs" data-preset="midnightCyber">${esc(t("presetMidnight", "Midnight Cyber"))}</button>
            <button type="button" class="btn xs" data-preset="matrixEmerald">${esc(t("presetMatrix", "Matrix Emerald"))}</button>
            <button type="button" class="btn xs" data-preset="amberNoc">${esc(t("presetAmber", "Amber NOC"))}</button>
            <button type="button" class="btn xs" data-preset="highContrast">${esc(t("presetContrast", "High Contrast"))}</button>
          </div>
          <div class="nocp-grid" id="nocp-theme-grid"></div>
          <div class="nocp-row" style="margin-top:14px;justify-content:flex-end">
            <button type="button" class="btn xs" id="nocp-theme-reset">${esc(t("resetDefault", "Reset to Default"))}</button>
            <button type="button" class="btn xs" id="nocp-theme-export">${esc(t("exportJsonBtn", "Export JSON"))}</button>
            <button type="button" class="btn primary xs" id="nocp-theme-save">${esc(t("saveThemeBtn", "Save Custom Theme"))}</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(bd);
    const q = (sel) => bd.querySelector(sel);
    const chosen = savedTheme();  // only what the user has set; the rest follows the theme
    const shown = () => {
      const cs = getComputedStyle(document.documentElement);
      return Object.fromEntries(THEME_VARS.map(({ key }) => [key, toHex(cs.getPropertyValue(key).trim())]));
    };

    const renderInputs = () => {
      const now = shown();
      q("#nocp-theme-grid").innerHTML = THEME_VARS.map((v) => `
        <div class="nocp-card" style="margin:0;display:flex;align-items:center;justify-content:space-between;gap:8px">
          <span style="font-size:12px">${esc(t(v.labelKey, v.fallback))}</span>
          <input type="color" data-var="${esc(v.key)}" value="${esc(now[v.key])}" aria-label="${esc(t(v.labelKey, v.fallback))}" style="width:42px;height:26px;border:none;background:none;cursor:pointer" />
        </div>
      `).join("");
      bd.querySelectorAll("input[type='color']").forEach((inp) => {
        inp.oninput = () => {
          chosen[inp.dataset.var] = inp.value;
          applyCustomThemeVars(chosen);
        };
      });
    };
    renderInputs();

    bd.querySelectorAll("[data-preset]").forEach((btn) => {
      btn.onclick = () => {
        Object.assign(chosen, THEME_PRESETS[btn.dataset.preset]);
        applyCustomThemeVars(chosen);
        renderInputs();
      };
    });
    bd.addEventListener("click", (e) => { if (e.target === bd) closeEditor(); });
    q("#nocp-theme-close").onclick = closeEditor;
    q("#nocp-theme-reset").onclick = () => { localStorage.removeItem(THEME_STORAGE_KEY); closeEditor(); };
    q("#nocp-theme-save").onclick = () => { localStorage.setItem(THEME_STORAGE_KEY, JSON.stringify(chosen)); closeEditor(); };
    q("#nocp-theme-export").onclick = () => saveFile("lannoc-theme.json", new Blob([JSON.stringify(shown(), null, 2)], { type: "application/json" }));
  }
  escapeCloses("nocp-theme-backdrop", closeEditor);

  function drawButton() {
    const btn = document.getElementById("btn-open-theme-editor");
    if (!btn) return;
    btn.textContent = `🎨 ${t("customColorEditorBtn", "Custom Color Editor")}`;
    btn.onclick = openThemeEditor;
  }

  window.addEventListener("DOMContentLoaded", () => { applyCustomThemeVars(savedTheme()); drawButton(); });
  window.addEventListener("lanmap:langchange", drawButton);

  window.LanMapThemeEditor = { open: openThemeEditor };
})();
