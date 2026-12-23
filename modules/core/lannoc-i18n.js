/* Z9 Control Center — Centralized Translation & Localization Module (`window.LanMapI18n`)
 * Add new languages or extend translation keys here so all UI text lives in one file.
 */
(() => {
  "use strict";

  const LANG_KEY = "lanmap_lang_v1";
  const TIME_FORMAT_KEY = "lanmap_time_format_v1";
  const DATE_FORMAT_KEY = "lanmap_date_format_v1";
  const TIME_ZONE_KEY = "lanmap_time_zone_v1";

  const TRANSLATIONS = {};

  let currentLang = "en";
  try {
    const saved = localStorage.getItem(LANG_KEY);
    if (saved && TRANSLATIONS[saved]) currentLang = saved;
  } catch {}

  let currentTimeFormat = "24h";
  try {
    const savedTf = localStorage.getItem(TIME_FORMAT_KEY);
    if (savedTf === "12h" || savedTf === "24h") currentTimeFormat = savedTf;
  } catch {}

  function getTimeFormat() {
    return currentTimeFormat;
  }

  function setTimeFormat(fmt) {
    if (fmt !== "12h" && fmt !== "24h") return;
    currentTimeFormat = fmt;
    try { localStorage.setItem(TIME_FORMAT_KEY, fmt); } catch {}
  }

  let currentDateFormat = "dmy";
  try {
    const savedDf = localStorage.getItem(DATE_FORMAT_KEY);
    if (savedDf === "dmy" || savedDf === "mdy" || savedDf === "ymd") currentDateFormat = savedDf;
  } catch {}

  // Time zone for every date shown: "" = this browser's own zone, else an IANA name such as "Europe/Helsinki".
  function validTimeZone(tz) {
    if (!tz) return true;
    try { new Intl.DateTimeFormat("en-US", { timeZone: tz }); return true; } catch { return false; }
  }
  let currentTimeZone = "";
  try {
    const savedTz = localStorage.getItem(TIME_ZONE_KEY) || "";
    if (validTimeZone(savedTz)) currentTimeZone = savedTz;
  } catch {}
  function browserTimeZone() {
    try { return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"; } catch { return "UTC"; }
  }
  function getTimeZone() {
    return currentTimeZone;
  }
  function setTimeZone(tz) {
    tz = String(tz || "").trim();
    if (!validTimeZone(tz)) return false;
    currentTimeZone = tz;
    try { tz ? localStorage.setItem(TIME_ZONE_KEY, tz) : localStorage.removeItem(TIME_ZONE_KEY); } catch {}
    return true;
  }
  // Every toLocale*String() call in the app gets the chosen zone unless it names one itself, so the many
  // places that format dates on their own follow the user's time zone too.
  for (const m of ["toLocaleString", "toLocaleDateString", "toLocaleTimeString"]) {
    const orig = Date.prototype[m];
    if (orig.__lanmapTz) break;
    const wrapped = function (locales, opts) {
      if (currentTimeZone && !(opts && opts.timeZone)) opts = Object.assign({}, opts || {}, { timeZone: currentTimeZone });
      return orig.call(this, locales, opts);
    };
    wrapped.__lanmapTz = true;
    Date.prototype[m] = wrapped;
  }
  // Year, month, day, hour, minute, second of a date in the chosen zone.
  function zoneParts(d) {
    try {
      const parts = new Intl.DateTimeFormat("en-GB", {
        timeZone: currentTimeZone || undefined, year: "numeric", month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
      }).formatToParts(d);
      const o = {};
      for (const p of parts) o[p.type] = p.value;
      return o;
    } catch {
      return { year: String(d.getFullYear()), month: String(d.getMonth() + 1).padStart(2, "0"), day: String(d.getDate()).padStart(2, "0") };
    }
  }
  function toDate(val) {
    if (val instanceof Date) return val;
    if (typeof val === "number") return new Date(val < 1e11 ? val * 1000 : val); // epoch seconds or milliseconds
    const s = String(val || "").trim();
    if (/^\d{9,11}(\.\d+)?$/.test(s)) return new Date(Number(s) * 1000);
    // "2026-12-15 10:20:30" (no zone) is read as UTC, like the server writes it.
    if (/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(s)) return new Date(s.replace(" ", "T") + "Z");
    return new Date(s);
  }

  function getDateFormat() {
    return currentDateFormat;
  }

  function setDateFormat(fmt) {
    if (fmt !== "dmy" && fmt !== "mdy" && fmt !== "ymd") return;
    currentDateFormat = fmt;
    try { localStorage.setItem(DATE_FORMAT_KEY, fmt); } catch {}
  }

  function formatDate(val) {
    if (!val) return "";
    const s = String(val).trim();
    const isoMatch = s.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (isoMatch) {
      const [, y, m, d] = isoMatch;
      return joinDate(y, m, d);
    }
    const dObj = toDate(val);
    if (isNaN(dObj.getTime())) return s;
    const p = zoneParts(dObj);
    return joinDate(p.year, p.month, p.day);
  }

  function joinDate(y, m, d) {
    if (currentDateFormat === "ymd") return `${y}-${m}-${d}`;
    return currentDateFormat === "mdy" ? `${m}-${d}-${y}` : `${d}-${m}-${y}`;
  }

  /** Any timestamp (ISO text, epoch seconds or ms, Date) in the user's date style, clock and time zone.
   *  opts.seconds adds seconds; opts.dateOnly drops the time. Unparseable input comes back as text. */
  function formatTs(val, opts = {}) {
    if (val === null || val === undefined || val === "") return "";
    const d = toDate(val);
    if (isNaN(d.getTime())) return String(val);
    const date = formatDate(d);
    if (opts.dateOnly) return date;
    const time = d.toLocaleTimeString(getLocaleTag(), { hour: "2-digit", minute: "2-digit", ...(opts.seconds ? { second: "2-digit" } : {}), hour12: currentTimeFormat === "12h" });
    return `${date} ${time}`;
  }

  function getLocaleTag() {
    if (currentLang === "fi") return "fi-FI";
    if (currentLang === "sv") return "sv-SE";
    if (currentLang === "de") return "de-DE";
    return "en-US";
  }

  function formatTime(tsOrMs, extraOpts = {}) {
    if (!tsOrMs) return "";
    const d = toDate(tsOrMs);
    if (isNaN(d.getTime())) return "";
    const hour12 = currentTimeFormat === "12h";
    return d.toLocaleTimeString(getLocaleTag(), { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12, ...extraOpts });
  }

  function formatDateTime(tsOrMs, extraOpts = {}) {
    if (!tsOrMs) return "";
    const d = toDate(tsOrMs);
    if (isNaN(d.getTime())) return String(tsOrMs);
    const datePart = formatDate(d);
    const hour12 = currentTimeFormat === "12h";
    const timePart = d.toLocaleTimeString(getLocaleTag(), { hour: "2-digit", minute: "2-digit", hour12, ...extraOpts });
    return `${datePart} ${timePart}`;
  }

  function formatUptime(str) {
    const s = String(str || "");
    if (!s || currentLang === "en") return s;
    const dayUnit = getDict(currentLang).ui?.dayShort || "d";
    return s.replace(/(\d+)\s*d\b/g, `$1${dayUnit}`);
  }

  function getLang() {
    return currentLang;
  }

  function getDict(lang = currentLang) {
    return TRANSLATIONS[lang] || TRANSLATIONS.en || {};
  }

  let _serverOverrides = {};
  try {
    const cachedOv = JSON.parse(localStorage.getItem("lanmap_server_i18n_overrides_v1") || "{}");
    if (cachedOv && typeof cachedOv === "object") _serverOverrides = cachedOv;
  } catch {}

  function getOverrides() {
    return _serverOverrides;
  }

  function setOverrides(allOverrides) {
    _serverOverrides = (allOverrides && typeof allOverrides === "object") ? allOverrides : {};
    try { localStorage.setItem("lanmap_server_i18n_overrides_v1", JSON.stringify(_serverOverrides)); } catch {}
  }

  function t(path, fallback = "") {
    // Many modules pass a bare ui key ("v69RptNewSched"); without the "ui." section they always got English.
    if (path && !String(path).includes(".")) {
      const d = getDict(currentLang);
      if ((d && d.ui && typeof d.ui[path] === "string") || (TRANSLATIONS.en && TRANSLATIONS.en.ui && path in TRANSLATIONS.en.ui)) path = `ui.${path}`;
    }
    const langOv = _serverOverrides && _serverOverrides[currentLang];
    if (langOv && typeof langOv[path] === "string" && langOv[path]) return langOv[path];
    const bare = String(path || "").startsWith("ui.") ? String(path).slice(3) : "";
    if (bare && langOv && typeof langOv[bare] === "string" && langOv[bare]) return langOv[bare];
    const parts = String(path || "").split(".");
    let cur = getDict(currentLang);
    for (const p of parts) {
      if (cur && typeof cur === "object" && p in cur) cur = cur[p];
      else { cur = undefined; break; }
    }
    if (typeof cur === "string") return cur;
    let enCur = TRANSLATIONS.en;
    for (const p of parts) {
      if (enCur && typeof enCur === "object" && p in enCur) enCur = enCur[p];
      else { enCur = undefined; break; }
    }
    return typeof enCur === "string" ? enCur : (fallback || path);
  }

  const LEADING_EMOJI_RE = /^\s*(?:[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{2300}-\u{23FF}\u{2139}\u{2190}-\u{21FF}\u{2B00}-\u{2BFF}][\uFE0F\u200D]?)+\s*/u;
  const _emojiFreeKeys = new WeakMap();
  // map["🔀 Merge Devices"] also answers "Merge Devices" (the original was recorded after the icon swap).
  function lookupIgnoringEmoji(map, orig) {
    if (!map) return "";
    if (map[orig]) return map[orig];
    let idx = _emojiFreeKeys.get(map);
    if (!idx) {
      idx = {};
      for (const k of Object.keys(map)) idx[k.replace(LEADING_EMOJI_RE, "").trim()] = map[k];
      _emojiFreeKeys.set(map, idx);
    }
    return idx[String(orig).replace(LEADING_EMOJI_RE, "").trim()] || "";
  }

  function translateElementsByTextMap(selectors, map) {
    document.querySelectorAll(selectors).forEach(el => {
      if (el.classList?.contains("settings-subtab-btn")) return;
      // A button in the middle of a test says "Testing…": that is not its name, and must not be remembered as such.
      if (!el.dataset.i18nOrig) {
        const now = el.textContent.replace(LEADING_EMOJI_RE, "").trim();
        if ([t("ui.testingBtn"), TRANSLATIONS.en?.ui?.testingBtn].some((w) => w && String(w).replace(LEADING_EMOJI_RE, "").trim() === now)) return;
      }
      if (el.id && el.id.endsWith("-badge")) {
        const cur = el.textContent.trim();
        if (!el.dataset.i18nBadgeOrig && (cur === "Not Paired" || cur === "Not Configured")) {
          el.dataset.i18nBadgeOrig = cur;
        }
        const orig = el.dataset.i18nBadgeOrig || cur;
        if (orig === "Not Paired") el.textContent = t("ui.notPairedLabel", "Not Paired");
        else if (orig === "Not Configured") el.textContent = t("ui.notConfiguredLabel", "Not Configured");
        return;
      }
      if (el.hasAttribute && el.hasAttribute("data-i18n-skip")) return;
      if (el.tagName === "LABEL" && el.querySelector("input, select")) {
        const nodes = [...el.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim());
        nodes.forEach(tn => {
          if (!tn._origI18n) tn._origI18n = tn.textContent;
          const trimmed = tn._origI18n.trim();
          tn.textContent = (map[trimmed] ? ` ${map[trimmed]}` : tn._origI18n);
        });
        return;
      }
      if (el.classList?.contains("leg-item")) {
        const nodes = [...el.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim());
        nodes.forEach(tn => {
          if (!tn._origI18n) tn._origI18n = tn.textContent;
          const trimmed = tn._origI18n.trim();
          tn.textContent = map[trimmed] || tn._origI18n;
        });
        return;
      }
      // A leading emoji swapped for an SVG icon (lannoc-icons.js) leaves icon + text: translate the text and
      // keep the icon, or the label stays in whichever language was active when the icon was added.
      if (el.children.length > 0 && [...el.children].every((k) => k.classList?.contains("ln-svg-ico"))) {
        if (!el.dataset.i18nOrig) el.dataset.i18nOrig = el.textContent.trim();
        const orig = el.dataset.i18nOrig;
        const txt = String(lookupIgnoringEmoji(map, orig) || orig).replace(LEADING_EMOJI_RE, "").trim();
        const texts = [...el.childNodes].filter((n) => n.nodeType === 3 && n.nodeValue.trim());
        if (texts.length) { texts[0].nodeValue = txt; texts.slice(1).forEach((n) => { n.nodeValue = ""; }); }
        else el.appendChild(document.createTextNode(txt));
        return;
      }
      if (el.children.length > 0) {
        if (el.closest?.("#settings-about-card") && el.tagName === "SPAN") {
          if (!el.dataset.i18nHtmlOrig) el.dataset.i18nHtmlOrig = el.innerHTML;
          if (!el.dataset.i18nOrig) el.dataset.i18nOrig = el.textContent.trim();
          const orig = el.dataset.i18nOrig;
          if (currentLang === "en" || !map[orig]) {
            // Restore only what an earlier pass replaced: resetting innerHTML every time recreated the row's
            // .about-desc child, so the translation that follows landed on the detached old node.
            if (el.dataset.i18nWhole) {
              el.innerHTML = el.dataset.i18nHtmlOrig;
              delete el.dataset.i18nWhole;
            }
          } else {
            el.textContent = map[orig];
            el.dataset.i18nWhole = "1";
          }
        }
        return;
      }
      if (!el.dataset.i18nOrig) el.dataset.i18nOrig = el.textContent.trim();
      const orig = el.dataset.i18nOrig;
      el.textContent = map[orig] || orig;
    });
  }

  // ── Settings cards that do not redraw themselves ─────────────────────────
  // Most settings cards are built once, in the language of that moment (the page's own HTML is English). When the
  // language changes, every settings text that is exactly a string of the old language becomes that string in the new
  // one. A new card or section only needs its strings in the packs, not a refreshLanguage() of its own.
  let shownLang = "en";
  const shownLangs = new Set(["en"]);
  const SETTINGS_SKIP = "script,style,code,pre,textarea,[data-i18n-skip],#settings-v56-lang-editor-card";
  const splitLead = (s) => { const m = /^([^\p{L}\p{N}(]*)([\s\S]*?)(\s*)$/u.exec(s); return [m[1], m[2], m[3]]; };

  function langStrings(lang) {
    const out = new Map();
    const walk = (o, prefix) => {
      for (const [k, v] of Object.entries(o || {})) {
        if (typeof v === "string") out.set(prefix + k, v);
        else if (v && typeof v === "object" && !Array.isArray(v)) walk(v, `${prefix}${k}.`);
      }
    };
    walk(TRANSLATIONS[lang], "");
    for (const [k, v] of Object.entries((_serverOverrides && _serverOverrides[lang]) || {})) {
      if (typeof v === "string" && v) out.set(!out.has(k) && out.has(`ui.${k}`) ? `ui.${k}` : k, v);
    }
    return out;
  }

  // old text -> new text for one language pair; the most common translation wins when keys disagree
  const pairCache = new Map();
  function textPairs(from, to) {
    const id = `${from}>${to}`, src0 = TRANSLATIONS[from], dst0 = TRANSLATIONS[to], hit = pairCache.get(id);
    if (hit && hit.src0 === src0 && hit.dst0 === dst0 && hit.ov === _serverOverrides) return hit.pairs;
    const src = langStrings(from), dst = langStrings(to), votes = new Map();
    for (const [key, enText] of langStrings("en")) {
      if (!dst.get(key)) continue; // not translated: no say in what the text becomes
      const a = splitLead(src.get(key) || enText)[1], b = splitLead(dst.get(key))[1];
      if (a.length < 2 || !b) continue;
      if (!votes.has(a)) votes.set(a, new Map());
      votes.get(a).set(b, (votes.get(a).get(b) || 0) + 1);
    }
    const pairs = new Map();
    for (const [text, v] of votes) pairs.set(text, [...v].reduce((x, y) => (y[1] > x[1] ? y : x))[0]);
    pairCache.set(id, { src0, dst0, ov: _serverOverrides, pairs });
    return pairs;
  }

  // What each text was before it was first translated here. Two English words can share one word in another language
  // ("Monitoring" and "Audit" in Finnish), so going on from the translation could end up at the wrong one.
  const firstTexts = new WeakMap();

  function retranslateSettings(from, to) {
    const root = document.getElementById("settings-view");
    if (!root) return;
    const swap = (owner, slot, text) => {
      let recs = firstTexts.get(owner);
      const rec = recs && recs[slot] && recs[slot].wrote === text ? recs[slot] : null;
      const [lead, body, tail] = splitLead(rec ? rec.text : text);
      if (!body) return text;
      let lang = rec ? rec.lang : from, next;
      if (lang === to) next = body;
      else next = textPairs(lang, to).get(body);
      // the page's own HTML is English, and older code can put a text back in any language shown before
      if (next === undefined && !rec) {
        for (const l of shownLangs) {
          if (l === from || l === to) continue;
          next = textPairs(l, to).get(body);
          if (next !== undefined) { lang = l; break; }
        }
      }
      if (next === undefined) return text;
      const out = lead + next + tail;
      if (!rec && out === text) return text;
      if (!recs) firstTexts.set(owner, (recs = {}));
      recs[slot] = { lang, text: rec ? rec.text : text, wrote: out };
      return out;
    };
    const nodes = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (nodes.nextNode()) {
      const n = nodes.currentNode;
      if (!n.nodeValue.trim() || n.parentElement?.closest(SETTINGS_SKIP)) continue;
      const v = swap(n, "text", n.nodeValue);
      if (v !== n.nodeValue) n.nodeValue = v;
    }
    root.querySelectorAll("[title]").forEach((el) => { // input hints: applyPhAll() in apply()
      if (el.closest("[data-i18n-skip],#settings-v56-lang-editor-card")) return;
      const old = el.getAttribute("title");
      const v = old && swap(el, "title", old);
      if (v && v !== old) el.setAttribute("title", v);
    });
  }

  let isApplying = false;
  function apply(lang = currentLang, opts = {}) {
    if (isApplying) return;
    isApplying = true;
    try {
    if (TRANSLATIONS[lang]) currentLang = lang;
    const dict = getDict(currentLang);

    for (const [id, txt] of Object.entries(dict.ids || {})) {
      const el = document.getElementById(id);
      if (el) el.textContent = txt;
    }

    const searchEl = document.getElementById("search");
    if (searchEl && dict.searchPlaceholder) searchEl.placeholder = dict.searchPlaceholder;

    const menuMap = {
      "#menu-view .tb-menu-btn": dict.menus?.view,
      "#menu-sync .tb-menu-btn": dict.menus?.sync,
      "#menu-edit .tb-menu-btn": dict.menus?.edit,
      "#menu-export .tb-menu-btn": dict.menus?.export
    };
    for (const [sel, txt] of Object.entries(menuMap)) {
      const el = document.querySelector(sel);
      if (el && txt) el.textContent = txt;
    }

    const viewLabels = document.querySelectorAll("#menu-view .tb-drop-row > span:not(#lbl-viz-layout)");
    viewLabels.forEach((sp, i) => {
      if (dict.viewLabels?.[i]) sp.textContent = dict.viewLabels[i];
    });
    const editLayoutSpan = document.getElementById("lbl-viz-layout") || document.querySelector("#menu-edit .tb-drop-row > span");
    if (editLayoutSpan && dict.editLayoutLabel) editLayoutSpan.textContent = dict.editLayoutLabel;

    const hudTitleSpan = document.querySelector("#live-hud .hud-head > span");
    if (hudTitleSpan && dict.liveHudTitle) hudTitleSpan.textContent = dict.liveHudTitle;

    const siteAllOpt = document.querySelector("#filter-site option[value='all']");
    if (siteAllOpt && dict.ui?.allSitesPrefix) {
      const m = siteAllOpt.textContent.match(/\(\d+\)/);
      siteAllOpt.textContent = m ? `${dict.ui.allSitesPrefix} ${m[0]}` : dict.ui.allSitesPrefix;
    }

    document.querySelectorAll("#filter-cat option").forEach(opt => {
      if (dict.categories?.[opt.value]) opt.textContent = dict.categories[opt.value];
    });
    document.querySelectorAll("#filter-status option").forEach(opt => {
      if (dict.statusFilter?.[opt.value]) opt.textContent = dict.statusFilter[opt.value];
    });
    document.querySelectorAll("#viz-lens option").forEach(opt => {
      if (dict.lens?.[opt.value]) opt.textContent = dict.lens[opt.value];
    });
    document.querySelectorAll("#viz-route option").forEach(opt => {
      if (dict.route?.[opt.value]) opt.textContent = dict.route[opt.value];
    });
    document.querySelectorAll("#viz-layout option").forEach(opt => {
      if (dict.layoutOpts && (opt.value in dict.layoutOpts)) opt.textContent = dict.layoutOpts[opt.value];
    });
    document.querySelectorAll("#viz-theme option, #theme-select option, #set-theme option").forEach(opt => {
      if (dict.theme?.[opt.value]) opt.textContent = dict.theme[opt.value];
    });
    document.querySelectorAll("#ipam-filter option").forEach(opt => {
      if (dict.ipamFilter?.[opt.value]) opt.textContent = dict.ipamFilter[opt.value];
    });

    document.querySelectorAll("#zigbee-view .inv-table thead th").forEach((th, i) => {
      if (dict.zigbeeHeaders?.[i]) th.textContent = dict.zigbeeHeaders[i];
    });
    document.querySelectorAll("#settings-jump-bar .settings-subtab-btn").forEach(btn => {
      const c = btn.dataset.cat;
      if (c && dict.settingsSubtabs?.[c]) btn.textContent = dict.settingsSubtabs[c];
    });

    translateElementsByTextMap(
      "#map-legend .leg-item, #apps-menu .hint, #stats-view h2, #stats-view .hint, #stats-view button.btn, #stats-view .badge, #stats-view div[style*='font-weight:600'], #audit-view h2, #audit-view .hint, #audit-view button.btn, #audit-view .badge, #audit-view div[style*='font-weight:600'], #rack-view h2, #rack-view .hint, #ipam-view h2, #zigbee-view h2, #help-guide-modal h3, #help-guide-modal .kv-box > div:first-child, #help-guide-modal .kv-row > span:last-child, #help-guide-modal button.btn, #v47-help-guide-body .kv-box > div:first-child, #v47-help-guide-body .kv-row > span:last-child, #win-help-modal h3, #win-help-modal .kv-box > div > b, #win-help-modal button.btn, #scan-help-modal h3, #scan-help-modal label, #scan-help-modal button.btn, #asus-help-modal h3, #asus-help-modal label, #asus-help-modal button.btn, #merge-suggest-modal h3, #merge-suggest-modal button.btn, #merge-suggest-modal .merge-reason-badge, #baseline-modal h3, #baseline-modal p.hint, #baseline-modal button.btn, #wifi-planner-modal h3, #wifi-planner-modal .modal-actions .hint, #wifi-planner-modal button.btn, #pin-modal h3, #pin-modal p.hint, #pin-modal label, #pin-modal button.btn, #merge-modal h3, #settings-view h2, #settings-view button.btn, #settings-view label, #settings-view .badge, #settings-view div.hint, #settings-view p.hint, #settings-view .nocp-disclaimer, #settings-view div[style*='font-weight:600'], #settings-about-card .kv-row > span, #settings-about-card .about-desc",
      dict.textMap || {}
    );

    const asusHelpHints = document.querySelectorAll("#asus-help-modal p.hint");
    if (asusHelpHints.length >= 2) {
      if (!asusHelpHints[0]._origI18nHtml) asusHelpHints[0]._origI18nHtml = asusHelpHints[0].innerHTML;
      if (!asusHelpHints[1]._origI18nHtml) asusHelpHints[1]._origI18nHtml = asusHelpHints[1].innerHTML;
      const customAsus = dict.htmlSnippets?.asusHelpHints;
      if (currentLang !== "en" && Array.isArray(customAsus) && customAsus.length >= 2) {
        asusHelpHints[0].innerHTML = customAsus[0];
        asusHelpHints[1].innerHTML = customAsus[1];
      } else if (currentLang === "fi") {
        asusHelpHints[0].innerHTML = "Lisää nämä rivit <code>.env</code>-tiedostoon <code>docker-compose.yml</code>-tiedoston viereen Docker-isännällä ja käynnistä kontti uudelleen hakeaksesi AiMesh-verkkovierailun, RSSI:n, DHCP-vuokrat ja WAN/CPU/RAM-telemetrian:";
        asusHelpHints[1].innerHTML = "Aja sitten <code>docker compose up -d --build</code> ja klikkaa <b>📡 Synkronoi ASUS</b> uudelleen.";
      } else {
        asusHelpHints[0].innerHTML = asusHelpHints[0]._origI18nHtml;
        asusHelpHints[1].innerHTML = asusHelpHints[1]._origI18nHtml;
      }
    }

    const mergeSuggestHint = document.querySelector("#merge-suggest-modal p.hint");
    if (mergeSuggestHint) {
      if (!mergeSuggestHint._origI18nHtml) mergeSuggestHint._origI18nHtml = mergeSuggestHint.innerHTML;
      if (currentLang !== "en" && dict.htmlSnippets?.mergeSuggestHint) {
        mergeSuggestHint.innerHTML = dict.htmlSnippets.mergeSuggestHint;
      } else if (currentLang === "fi") {
        mergeSuggestHint.innerHTML = "Nämä kaksi laitetta näyttävät edustavan samaa fyysistä laitteistoa. Yhdistäminen säilyttää ensisijaisen kortin nimen, kuvakkeen, kuvan ja sijainnin samalla kun MAC- ja IP-osoitteet sekä tila yhdistetään (peruttavissa milloin tahansa Asetuksissa).";
      } else {
        mergeSuggestHint.innerHTML = mergeSuggestHint._origI18nHtml;
      }
    }

    const gdriveGuideBox = document.getElementById("gdrive-guide-box");
    if (gdriveGuideBox) {
      const gt = document.getElementById("gdrive-guide-title");
      const gw = document.getElementById("gdrive-guide-why");
      const gs = document.getElementById("gdrive-guide-steps");
      const cb = document.getElementById("btn-copy-gdrive-redirect");
      const customGd = dict.htmlSnippets?.gdriveGuide;
      if (gt) {
        if (!gt._orig) gt._orig = gt.textContent;
        gt.textContent = (currentLang !== "en" && customGd?.title)
          ? customGd.title
          : (currentLang === "fi" ? "Google Driven yhdistäminen (kertaluontoinen asennus)" : gt._orig);
      }
      if (gw) {
        if (!gw._orig) gw._orig = gw.textContent;
        gw.textContent = (currentLang !== "en" && customGd?.why)
          ? customGd.why
          : (currentLang === "fi"
            ? "Google ei salli itseisännöityjen lähiverkkosovellusten sisällyttää jaettua Client Secretiä tai käyttää lähiverkon IP-osoitteita ilman omaa OAuth2-asiakastunnusta. Kun luot maksuttoman henkilökohtaisen OAuth2-tunnuksen, voit kirjautua sisään yhdellä klikkauksella Google-tililläsi."
            : gw._orig);
      }
      if (gs) {
        if (!gs._orig) gs._orig = gs.innerHTML;
        const curUri = `${location.origin}/api/cloud-backup/oauth-callback`;
        if (currentLang !== "en" && customGd?.stepsHtml) {
          gs.innerHTML = customGd.stepsHtml.replace(/__CUR_URI__/g, curUri);
          document.getElementById("btn-copy-gdrive-redirect")?.addEventListener("click", async () => {
            try { await navigator.clipboard.writeText(curUri); } catch {}
          });
        } else if (currentLang === "fi") {
          gs.innerHTML =
            `<li>Avaa <a href="https://console.cloud.google.com/apis/library/drive.googleapis.com" target="_blank" rel="noopener">Google Cloud Console → Google Drive API</a> ja klikkaa <b>Enable</b> (Ota käyttöön).</li>` +
            `<li>Siirry kohtaan <b>APIs &amp; Services → OAuth consent screen</b> (External → lisää oma Gmailisi kohtaan <i>Test users</i>).</li>` +
            `<li>Siirry kohtaan <b>Credentials → Create Credentials → OAuth client ID</b> (Tyyppi: <b>Web application</b>) ja lisää tämä <b>Authorized redirect URI</b>:<br/><code id="gdrive-redirect-uri-code">${curUri}</code> <button type="button" class="btn xs" id="btn-copy-gdrive-redirect">📋 Kopioi</button></li>` +
            `<li>Liitä <b>Client ID</b> ja <b>Client Secret</b> ylle, klikkaa <b>💾 Tallenna Google Drive</b> ja sen jälkeen <b>🔐 Kirjaudu Google-tilillä</b>.</li>`;
          document.getElementById("btn-copy-gdrive-redirect")?.addEventListener("click", async () => {
            try { await navigator.clipboard.writeText(curUri); } catch {}
          });
        } else {
          gs.innerHTML = gs._orig;
          const codeEl = document.getElementById("gdrive-redirect-uri-code");
          if (codeEl) codeEl.textContent = curUri;
        }
      }
      if (cb) {
        if (currentLang !== "en" && customGd?.copyBtn) cb.textContent = customGd.copyBtn;
        else if (currentLang === "fi") cb.textContent = "📋 Kopioi";
      }
    }

    const scanHelpHints = document.querySelectorAll("#scan-help-modal p.hint");
    if (scanHelpHints.length >= 2) {
      if (!scanHelpHints[0]._origI18nHtml) scanHelpHints[0]._origI18nHtml = scanHelpHints[0].innerHTML;
      if (!scanHelpHints[1]._origI18nHtml) scanHelpHints[1]._origI18nHtml = scanHelpHints[1].innerHTML;
      // Pack text is static and bundled with the app (same trust as the page itself).
      const own = currentLang !== "en" ? dict.ui : null;
      scanHelpHints[0].innerHTML = own?.v76ScanHelpHint1 || scanHelpHints[0]._origI18nHtml;
      scanHelpHints[1].innerHTML = own?.v76ScanHelpHint2 || scanHelpHints[1]._origI18nHtml;
    }

    const helpGuideBody = document.querySelector("#v47-help-guide-body") || document.querySelector("#help-guide-modal .modal > div");
    if (helpGuideBody) {
      helpGuideBody.querySelectorAll(".kv-box").forEach((box, idx) => {
        if (idx === 2) {
          box.querySelectorAll(":scope > div:not(:first-child)").forEach((d, j) => {
            if (!d._origI18nHtml) d._origI18nHtml = d.innerHTML;
            if (currentLang === "en") { d.innerHTML = d._origI18nHtml; return; }
            const guides = dict.htmlSnippets?.helpGuideItems || (currentLang === "fi" ? [
              "<b>Windows Server (SSH Get-Counter):</b> Ota OpenSSH Server käyttöön (<code>Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0</code>, <code>Start-Service sshd</code>), avaa TCP <code>22</code> ja syötä tunnus/salasana asetuksissa.",
              "<b>TrueNAS SCALE (24.x / 25.x+):</b> Luo API-avain kohdassa <i>Credentials → API Keys</i>, syötä IP asetuksissa ja klikkaa <b>🔌 Testaa TrueNAS</b>. Tukee REST &amp; WebSocket JSON-RPC 2.0 (<code>pool.query</code>, <code>app.query</code>).",
              "<b>IKEA DIRIGERA:</b> Syötä keskittimen IP, klikkaa <b>1. Aloita paritus</b>, paina keskittimen pohjapainiketta lyhyesti ja klikkaa <b>2. Viimeistele paritus</b>.",
              "<b>Philips Hue -silta:</b> Klikkaa <b>Etsi silta</b> (tai syötä IP), paina sillan päällä olevaa pyöreää <b>Link</b>-painiketta ja klikkaa <b>🔗 Parita</b> 30s sisällä.",
              "<b>NUT UPS / Pi-hole / AdGuard:</b> Kysele NUT-tilaa TCP-portissa <code>:3493</code> laitteen tarkastajassa tai määritä Pi-hole/AdGuard-URL asetuksissa nähdäksesi DNS-tilastot."
            ] : null);
            if (guides?.[j]) d.innerHTML = guides[j];
          });
        } else if (idx === 3) {
          const hintDiv = box.querySelector(":scope > .hint");
          if (hintDiv) {
            if (!hintDiv._origI18nHtml) hintDiv._origI18nHtml = hintDiv.innerHTML;
            if (currentLang !== "en" && dict.htmlSnippets?.helpGuideApiHint) {
              hintDiv.innerHTML = dict.htmlSnippets.helpGuideApiHint;
            } else if (currentLang === "fi") {
              hintDiv.innerHTML = "Luo staattinen API-avain kohdassa <b>⚙️ Asetukset → Admin-PIN</b> ja välitä se muodossa <code>X-Api-Key: lm_...</code> tai <code>Authorization: Bearer lm_...</code>.";
            } else {
              hintDiv.innerHTML = hintDiv._origI18nHtml;
            }
          }
          const rows = box.querySelectorAll(".kv-row");
          const apiRows = dict.htmlSnippets?.helpGuideApiRows;
          rows.forEach(r => {
            const code = r.querySelector("code")?.textContent?.trim();
            const sp = r.querySelector("span");
            if (!sp) return;
            if (!sp._origI18nHtml) sp._origI18nHtml = sp.innerHTML;
            if (currentLang === "en") { sp.innerHTML = sp._origI18nHtml; return; }
            if (apiRows && code && apiRows[code]) {
              sp.innerHTML = apiRows[code];
            } else if (currentLang === "fi") {
              if (code === "GET /api/v1/devices") sp.innerHTML = "Listaa kaikki laitteet (tai <code>/api/v1/devices/{id}</code>)";
              else if (code === "POST /api/v1/webhook/event") sp.innerHTML = "Lähetä tapahtuma <code>{\"nodeId\",\"title\",\"detail\",\"kind\"}</code>";
            }
          });
        }
      });
    }

    const optMap = dict.selectOptionMap || {};
    document.querySelectorAll("#settings-view select option, #stats-view select option, #audit-view select option").forEach(opt => {
      if (!opt.dataset.i18nOptOrig) opt.dataset.i18nOptOrig = opt.textContent.trim();
      const orig = opt.dataset.i18nOptOrig;
      opt.textContent = currentLang === "en" ? orig : (optMap[orig] || orig);
    });

    const EG_PREFIX = {
      fi: "esim. ", sv: "t.ex. ", de: "z. B. ", fr: "p. ex. ", es: "p. ej. ",
      pt: "p. ex. ", it: "es. ", nl: "bijv. ", da: "f.eks. ", nb: "f.eks. ",
      pl: "np. ", cs: "např. ", sk: "napr. ", hu: "pl. ", et: "nt ",
      lv: "piem., ", lt: "pvz., ",
    };
    const applyPhAll = () => {
      // read here, not outside: the observer below keeps the first applyPhAll through every language change
      const phMap = getDict(currentLang).placeholderMap || {};
      const eg = EG_PREFIX[currentLang];
      const toEn = currentLang === "en" ? null : textPairs(currentLang, "en");
      const fromEn = currentLang === "en" ? null : textPairs("en", currentLang);
      document.querySelectorAll("input[placeholder], textarea[placeholder]").forEach(inp => {
        // a card built in another language starts out with a translated hint: remember the English one
        if (!inp.dataset.i18nPhOrig) inp.dataset.i18nPhOrig = (toEn && toEn.get(inp.placeholder)) || inp.placeholder;
        const orig = inp.dataset.i18nPhOrig;
        if (currentLang === "en") {
          inp.placeholder = orig;
        } else {
          inp.placeholder = phMap[orig] || fromEn.get(orig) || (eg ? orig.replace(/\be\.g\.,?\s+/gi, eg) : orig);
        }
      });
    };
    applyPhAll();
    if (!window.__lanmapPhObs) {
      window.__lanmapPhObs = new MutationObserver(() => {
        clearTimeout(window.__lanmapPhT);
        window.__lanmapPhT = setTimeout(() => {
          applyPhAll();
          if (currentLang !== "en") retranslateSettings("en", currentLang); // cards that load their texts later
        }, 150);
      });
      const sv = document.getElementById("settings-view");
      if (sv) window.__lanmapPhObs.observe(sv, { childList: true, subtree: true });
    }

    const winHelpP = document.querySelector("#win-help-modal p.hint");
    if (winHelpP) {
      if (!winHelpP._origI18nHtml) winHelpP._origI18nHtml = winHelpP.innerHTML;
      if (currentLang !== "en" && dict.htmlSnippets?.winHelpP) {
        winHelpP.innerHTML = dict.htmlSnippets.winHelpP;
      } else if (currentLang === "fi") {
        winHelpP.innerHTML = "Suorita nämä komennot <b>järjestelmänvalvojan PowerShell</b>-ikkunassa Windows-palvelimella / PC:llä, jotta LanMap voi kysellä <code>Get-Counter</code> &amp; <code>Get-CimInstance</code> -tietoja SSH-portissa 22.";
      } else {
        winHelpP.innerHTML = winHelpP._origI18nHtml;
      }
    }
    const winHelpNote = document.querySelector("#win-help-modal .kv-box > div.hint");
    if (winHelpNote) {
      if (!winHelpNote._origI18nHtml) winHelpNote._origI18nHtml = winHelpNote.innerHTML;
      if (currentLang !== "en" && dict.htmlSnippets?.winHelpNote) {
        winHelpNote.innerHTML = dict.htmlSnippets.winHelpNote;
      } else if (currentLang === "fi") {
        winHelpNote.innerHTML = "<b>Huom:</b> Käytä Windowsin paikallista tai toimialuetunnusta (esim. <code>Administrator</code> tai <code>DOMAIN\\user</code>) ja salasanaa asetuksissa, aseta portiksi <code>22</code> ja klikkaa <b>🔌 Testaa Windows</b>. (Vaihtoehtoisesti voit ajaa Prometheus <code>windows_exporter</code>-palvelua portissa <code>9182</code> tai LibreHardwareMonitoria portissa <code>8085</code>.)";
      } else {
        winHelpNote.innerHTML = winHelpNote._origI18nHtml;
      }
    }

    const hMap = dict.hintMap || {};
    const fiHMap = TRANSLATIONS.fi?.hintMap || {};
    document.querySelectorAll("#settings-view p.hint, #settings-view div.hint").forEach(p => {
      if (!p._origI18nHtml) p._origI18nHtml = p.innerHTML;
      const norm = p.textContent.replace(/\s+/g, " ").trim();
      if (!p.dataset.i18nNorm) p.dataset.i18nNorm = norm;
      const key = p.dataset.i18nNorm;
      if (currentLang === "en") {
        if (fiHMap[key]) p.innerHTML = p._origI18nHtml;
      } else if (hMap[key]) {
        p.textContent = hMap[key];
      }
    });

    const rackSum = document.getElementById("rack-summary");
    if (rackSum && ["Loading…", "Ladataan…", "Laddar…", "Wird geladen…"].includes(rackSum.textContent.trim()) && dict.ui?.loading) {
      rackSum.textContent = dict.ui.loading;
    }

    const inspTitle = document.getElementById("insp-title");
    if (inspTitle && !opts.hasSelection && dict.ui?.topologyOverview) {
      inspTitle.textContent = dict.ui.topologyOverview;
    }
    const btnToggleInsp = document.getElementById("btn-toggle-inspector");
    if (btnToggleInsp && dict.ui) {
      const hidden = document.body.classList.contains("insp-collapsed");
      btnToggleInsp.textContent = hidden ? dict.ui.showPanel : dict.ui.hidePanel;
    }
    translateInspector();
    window.LanMapViz?.renderWbRotationList?.();
    window.LanMapMerge?.renderSettingsMerge?.();
    window.LanMapMerge?.refreshLanguage?.();
    window.LanMapLive?.refreshBadges?.();
    window.LanMapPro?.refreshBadges?.();
    window.LanMapDirigera?.refreshBadge?.();
    window.LanMapHue?.refreshBadge?.();
    window.LanMapHA?.refreshBadge?.();
    window.LanMapMedia?.syncFloorplanUi?.();
    window.LanMapApp?.refreshSettingsBadges?.();
    // Also when the language stays: the code above puts some texts back to English each time it runs.
    if (shownLang !== "en" || currentLang !== "en") retranslateSettings(shownLang === currentLang ? "en" : shownLang, currentLang);
    shownLang = currentLang;
    shownLangs.add(currentLang);
    } finally {
      isApplying = false;
    }
  }

  function translateInspector() {
    const dict = getDict(currentLang);
    const map = dict.textMap || {};
    translateElementsByTextMap(
      "#insp-body label, #insp-body button.btn, #insp-body .kv-box > div, #insp-body .kv-row > span:first-child, #insp-body .hint, #insp-body .patch-head > span, #insp-body div[style*='text-transform:uppercase'], #insp-body span[style*='text-transform:uppercase']",
      map
    );
    const phMap = dict.placeholderMap || {};
    document.querySelectorAll("#insp-body input[placeholder], #insp-body textarea[placeholder]").forEach(inp => {
      if (!inp.dataset.i18nPhOrig) inp.dataset.i18nPhOrig = inp.placeholder;
      const orig = inp.dataset.i18nPhOrig;
      inp.placeholder = currentLang === "en" ? orig : (phMap[orig] || orig);
    });
    const optMap = dict.selectOptionMap || {};
    document.querySelectorAll("#insp-body optgroup[label]").forEach(og => {
      if (!og.dataset.i18nOgOrig) og.dataset.i18nOgOrig = og.label;
      const orig = og.dataset.i18nOgOrig;
      og.label = currentLang === "en" ? orig : (map[orig] || orig);
    });
    document.querySelectorAll("#insp-body select option").forEach(opt => {
      if (!opt.dataset.i18nOptOrig) opt.dataset.i18nOptOrig = opt.textContent.trim();
      const orig = opt.dataset.i18nOptOrig;
      if (currentLang === "en") {
        opt.textContent = orig;
      } else if (optMap[orig]) {
        opt.textContent = optMap[orig];
      } else if (map[orig]) {
        opt.textContent = map[orig];
      } else if (orig === "⬆ Upload Custom Icon…") {
        opt.textContent = t("ui.uploadCustomIconOpt", "⬆ Upload Custom Icon…");
      } else if (orig === "(Auto by Category)") {
        opt.textContent = t("ui.autoByCategoryOpt", "(Auto by Category)");
      }
    });
    for (const id of ["btn-close-labels", "btn-close-health-report"]) {
      const el = document.getElementById(id);
      if (el) el.textContent = t("ui.closeBtn", "Close");
    }
    for (const id of ["btn-mobile-insp-close", "btn-close-lightbox"]) {
      const el = document.getElementById(id);
      if (el) el.textContent = `✕ ${t("ui.closeBtn", "Close")}`;
    }
    const overviewTip = document.getElementById("insp-overview-tip");
    if (overviewTip) {
      const esc = (v) => String(v).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
      const label = { scan: t("ids.btn-quick-scan", "🔄 Scan"), save: t("ui.saveBtn", "💾 Save") };
      overviewTip.innerHTML = esc(t("ui.overviewTip", "Click {scan} to see what is online and to find new devices. Drag devices or edit their details, then click {save}."))
        .replace(/\{(scan|save)\}/g, (_, k) => `<b>${esc(label[k])}</b>`);
    }
  }

  const AVAILABLE_LANGS = [
    "en","fi","sv","de","fr","cs","it","pl","et","lv","lt","nb","da","nl",
    "el","bg","hu","sk","sl","ga","mt","uk","sq","is","sr","es","pt","hi","th","ko","ja"
  ];
  const _loadingPacks = {};

  function loadLangPack(code) {
    const c = String(code || "").toLowerCase();
    if (!c || TRANSLATIONS[c]) return Promise.resolve(true);
    if (!AVAILABLE_LANGS.includes(c)) return Promise.resolve(false);
    if (_loadingPacks[c]) return _loadingPacks[c];
    _loadingPacks[c] = new Promise((resolve) => {
      const s = document.createElement("script");
      s.src = `lang/lannoc-i18n-${c}.js`;
      s.async = true;
      s.onload = () => resolve(Boolean(TRANSLATIONS[c]));
      s.onerror = () => resolve(false);
      document.head.appendChild(s);
    });
    return _loadingPacks[c];
  }

  function setLang(lang, opts = {}) {
    if (!TRANSLATIONS[lang]) {
      if (AVAILABLE_LANGS.includes(lang)) {
        loadLangPack(lang).then((ok) => { if (ok) setLang(lang, opts); });
      }
      return;
    }
    currentLang = lang;
    try { localStorage.setItem(LANG_KEY, lang); } catch {}
    apply(lang, opts);
    try { window.LanMapApp?.render?.(); } catch {}
    try { window.LanMapApp?.renderInspector?.(); } catch {}
    try { window.LanMapApp?.renderNewDevices?.(); } catch {}
    try { window.LanMapApp?.renderCustomIconsGallery?.(); } catch {}
    try { window.LanMapLive?.refreshAlertHints?.(); } catch {}
    try { window.LanMapMedia?.onDataLoaded?.(); } catch {}
    try { window.LanMapOnboarding?.refreshDemoBanner?.(); } catch {}
    try { window.LanMapV24?.refreshLanguage?.(); } catch {}
    try { window.LanMapV25?.refreshLanguage?.(); } catch {}
    try { window.LanMapV26?.refreshLanguage?.(); } catch {}
    try { window.LanMapV28?.refreshLanguage?.(); } catch {}
    try { window.LanMapV29?.refreshLanguage?.(); } catch {}
    try { window.LanMapAnsible?.refreshLanguage?.(); } catch {}
    try { window.LanMapRmm?.refreshLanguage?.(); } catch {}
    try { window.LanMapAzure?.refreshLanguage?.(); } catch {}
    try { window.LanMapFiber?.refreshLanguage?.(); } catch {}
    try { window.LanMapV33?.refreshLanguage?.(); } catch {}
    try { window.LanMapBusiness?.refreshLanguage?.(); } catch {}
    try { window.LanMapV35?.refreshLanguage?.(); } catch {}
    try { window.LanMapGcp?.refreshLanguage?.(); } catch {}
    try { window.LanMapV38?.refreshLanguage?.(); } catch {}
    try { window.LanMapV39?.refreshLanguage?.(); } catch {}
    try { window.LanMapV40?.refreshLanguage?.(); } catch {}
    try { window.LanMapV41?.refreshLanguage?.(); } catch {}
    try { window.LanMapV42?.refreshLanguage?.(); } catch {}
    try { window.LanMapV43?.refreshLanguage?.(); } catch {}
    try { window.LanMapV44?.refreshLanguage?.(); } catch {}
    try { window.LanMapV45?.refreshLanguage?.(); } catch {}
    try { window.LanMapV46?.refreshLanguage?.(); } catch {}
    try { window.LanMapV47?.refreshLanguage?.(); } catch {}
    try { window.LanMapV48?.refreshLanguage?.(); } catch {}
    try { window.LanMapV49?.refreshLanguage?.(); } catch {}
    try { window.LanMapV50?.refreshLanguage?.(); } catch {}
    try { window.LanMapPrusa?.refreshLanguage?.(); } catch {}
    try { window.LanMapV51?.refreshLanguage?.(); } catch {}
    try { window.LanMapV54?.refreshLanguage?.(); } catch {}
    try { window.LanMapV47?.refreshLanguage?.(); } catch {}
    try { window.LanMapIcons?.applyIcons?.(); } catch {}
    try { window._refreshSettingsHub?.(); } catch {}
    try { window.dispatchEvent(new CustomEvent("lanmap:langchange", { detail: { lang } })); } catch {}
  }

  function translateMsg(text) {
    let s = String(text || "");
    if (!s || currentLang === "en") return s;
    // Universal AI & network error translations (all 31 languages via ui.* keys)
    s = s
      .replace(/Local AI \/ Ollama Copilot is disabled\. Enable it in Settings → AI \/ Ollama Copilot\.?/gi, t("ui.v45AiErrDisabled", "Local AI / Ollama Copilot is disabled. Enable it in Settings → Local AI."))
      .replace(/AI request failed \(([^)]+)\):/gi, `${t("ui.v45AiErrReqFailed", "AI request failed")} ($1):`)
      .replace(/\btimed out\b/gi, t("ui.v45AiErrTimedOut", "timed out"))
      .replace(/Prompt is empty/gi, t("ui.v45AiErrEmptyPrompt", "Prompt is empty"))
      // Admin PIN / sign-in messages from the server (v5.9)
      .replace(/Admin PIN setup required(?:\. Open the web UI and enter the setup token from the server log\.)?/gi, t("ui.authSetupRequired"))
      .replace(/^Login required$/i, t("ui.authLoginRequired"))
      .replace(/Cross-origin request refused/gi, t("ui.authCrossOrigin"))
      .replace(/Too many attempts\. Try again in (\d+) s\./gi, (_, s) => t("ui.authTooManyAttempts").replace("{s}", s))
      .replace(/(?:The |New )?(?:Admin )?PIN must be at least (\d+) characters\.?/gi, (_, n) => t("ui.authPinTooShort").replace("{n}", n))
      .replace(/(?:Admin|New) PIN is too long\.?/gi, t("ui.authPinTooLong"))
      .replace(/Admin PIN is already set\. Use Unlock instead\./gi, t("ui.authPinAlreadySet"))
      .replace(/Invalid setup token\. Copy it from the server log or setup-token\.txt in the data folder\./gi, t("ui.authSetupTokenInvalid"))
      .replace(/The Admin PIN is mandatory and cannot be removed\. Set a new PIN instead\./gi, t("ui.authPinCannotRemove"))
      // Business Mode admin password (business_mode.DEFAULT_ADMIN_PW_REFUSED / ADMIN_PW_NOT_ALLOWED)
      .replace(/The admin account still has the default password, which is no longer accepted\. Someone with the Admin PIN must set a new password for admin in Settings → Users & Security Groups\./gi, t("ui.v34ErrDefaultPwRefused"))
      .replace(/Choose a different password: "admin" is not allowed for the admin account\./gi, t("ui.v34ErrAdminPwNotAllowed"));
    const customPairs = getDict(currentLang).msgPairs;
    if (Array.isArray(customPairs) && customPairs.length) {
      for (const [re, rep] of customPairs) s = s.replace(re, rep);
      return s;
    }
    if (currentLang !== "fi") return s;
    const pairs = [
      [/Admin PIN or API Key required/gi, t("ui.baselineAuthReq", "Admin-PIN tai API-avain vaaditaan")],
      [/Invalid PIN/gi, t("ui.invalidPin", "Virheellinen PIN")],
      [/Failed to fetch/gi, t("ui.failedToFetch", "Verkkovirhe: palvelimeen ei saatu yhteyttä")],
      [/Enter a .* IP or URL first\.?/gi, t("ui.enterWinIpFirst", "Syötä isäntänimi tai IP-osoite ensin.").replace(/^⚠\s*/, "")],
      [/Discord webhook URL must start with http:\/\/ or https:\/\//gi, t("ui.discordUrlHttpErr", "Discord-webhook-URL:n täytyy alkaa http:// tai https://")],
      [/Google Drive not configured — add OAuth2 credentials in Settings → Google Drive\.?/gi, t("ui.gdriveNotConfiguredErr", "Google Drive ei ole määritetty — lisää OAuth2-tunnukset kohdassa Asetukset → Google Drive.")],
      [/Google Drive OAuth2 credentials are not configured/gi, t("ui.gdriveNotConfiguredErr", "Google Drive ei ole määritetty — lisää OAuth2-tunnukset kohdassa Asetukset → Google Drive.")],
      [/HP iLO host\/IP is required/gi, t("ui.iloHostRequired", "HP iLO -isäntä/IP vaaditaan")],
      [/HP iLO not configured \(enable and enter host\/password in Settings\)/gi, t("ui.iloNotConfigured", "HP iLO ei ole määritetty (ota käyttöön ja syötä isäntä/salasana Asetuksissa)")],
      [/MikroTik RouterOS is disabled in Settings/gi, t("ui.rosDisabled", "MikroTik RouterOS on poistettu käytöstä Asetuksissa")],
      [/Zyxel Nebula API key is required/gi, t("ui.nebulaKeyRequired", "Zyxel Nebula API-avain vaaditaan")],
      [/Zyxel Nebula not configured \(enable and enter API key \+ Org ID in Settings\)/gi, t("ui.nebulaNotConfigured", "Zyxel Nebula ei ole määritetty (ota käyttöön ja syötä API-avain + Org ID Asetuksissa)")],
      [/HP Aruba Switch API is disabled in Settings/gi, t("ui.arubaDisabled", "HP Aruba Switch API on poistettu käytöstä Asetuksissa")],
      [/HP Aruba switch host\/IP is required/gi, "HP Aruba -kytkimen isäntä/IP vaaditaan"],
      [/Invalid HP Aruba host/gi, "Virheellinen HP Aruba -isäntä"],
      [/HP Aruba password is required/gi, "HP Aruba -salasana vaaditaan"],
      [/HP Aruba authentication failed \(check username\/password\)/gi, "HP Aruba -todennus epäonnistui (tarkista käyttäjätunnus/salasana)"],
      [/HP Aruba HTTP (\d+) on ([^ ]+)/gi, "HP Aruba HTTP $1 osoitteessa $2"],
      [/HP Aruba login-sessions failed/gi, "HP Aruba -kirjautumisistunto epäonnistui"],
      [/No active pairing session — click Start Pairing first\.?/gi, "Ei aktiivista paritusistuntoa — klikkaa Aloita paritus ensin."],
      [/Action button on the bottom of the IKEA DIRIGERA hub was not pressed yet \(or pairing timed out\) \[HTTP ([^\]]+)\]\. Short-press the button on the bottom of the hub and click Complete Pairing again\.?/gi, "IKEA DIRIGERA -keskittimen pohjassa olevaa toimintopainiketta ei ole vielä painettu (tai paritus aikakatkaistiin) [HTTP $1]. Paina lyhyesti keskittimen pohjassa olevaa painiketta ja klikkaa Viimeistele paritus uudelleen."],
      [/DIRIGERA token exchange failed \(([^)]+)\)/gi, "DIRIGERA-tunnuksen vaihto epäonnistui ($1)"],
      [/DIRIGERA hub did not return an OAuth pairing code/gi, "DIRIGERA-keskitin ei palauttanut OAuth-parituskoodia"],
      [/DIRIGERA hub did not return an access_token/gi, "DIRIGERA-keskitin ei palauttanut access_token-tunnusta"],
      [/DIRIGERA authorize HTTP (\d+): (.+)/gi, "DIRIGERA-valtuutus HTTP $1: $2"],
      [/DIRIGERA access token is required \(pair the hub first\)/gi, "DIRIGERA-käyttövaltuus vaaditaan (parita keskitin ensin)"],
      [/DIRIGERA rejected the access token \(HTTP 401\/403\) — re-pair the hub/gi, "DIRIGERA hylkäsi käyttövaltuuden (HTTP 401/403) — parita keskitin uudelleen"],
      [/DIRIGERA API error \(HTTP (\d+)\)/gi, "DIRIGERA API -virhe (HTTP $1)"],
      [/Unexpected DIRIGERA \/v1\/devices payload \(expected JSON array\)/gi, "Odottamaton DIRIGERA /v1/devices -vastaus (odotettiin JSON-taulukkoa)"],
      [/DIRIGERA request failed:\s*(.+)/gi, "DIRIGERA-pyyntö epäonnistui: $1"],
      [/(?:Valid )?DIRIGERA host \/ IP is required/gi, "DIRIGERA-isäntä / IP vaaditaan"],
      [/Invalid domain name/gi, "Virheellinen verkkotunnus"],
      [/RDAP HTTP (\d+)/gi, "RDAP HTTP $1"],
      [/iperf3 binary not installed on host.*/gi, "iperf3-binääriä ei ole asennettu palvelimelle (asenna iperf3 Mbps-nopeustestejä varten)"],
      [/Kubernetes API URL not configured/gi, "Kubernetes API -osoitetta ei ole määritetty"],
      [/TrueNAS SCALE host or API key not configured/gi, "TrueNAS SCALE -isäntää tai API-avainta ei ole määritetty"],
      [/Target IP is required/gi, "Kohde-IP vaaditaan"],
      [/Docker socket not found:\s*(.+)/gi, "Docker-pistoketta ei löytynyt: $1"],
      [/No Docker API \(:2375\) or \/var\/run\/docker\.sock reachable/gi, "Docker API (:2375) tai /var/run/docker.sock ei ole tavoitettavissa"],
      [/Power group not found/gi, "Virtaryhmää ei löytynyt"],
      [/Device not found:\s*(.+)/gi, "Laitetta ei löytynyt: $1"],
      [/Device or MAC not found for\s*(.+)/gi, "Laitetta tai MAC-osoitetta ei löytynyt kohteelle $1"],
      [/Invalid bundle size \(max 25 MB\)/gi, "Virheellinen paketin koko (enint. 25 Mt)"],
      [/Enter and save your OAuth2 Client ID first\.?/gi, "Syötä ja tallenna OAuth2 Client ID ensin."],
      [/Save OAuth2 Client ID first\.?/gi, "Tallenna OAuth2 Client ID ensin."],
      [/IKEA DIRIGERA hub not paired \/ configured.*/gi, "IKEA DIRIGERA -keskitintä ei ole paritettu / määritetty (parita Asetuksissa)"],
      [/Sagemcom modem not configured.*/gi, "Sagemcom-modeemia ei ole määritetty (syötä tunnukset Asetuksissa)"],
      [/ASUS router not configured.*/gi, "ASUS-reititintä ei ole määritetty"],
      [/No configured MikroTik SwOS switches.*/gi, "MikroTik SwOS -kytkimiä ei ole määritetty (lisää kytkin Asetuksissa)"],
      [/Aruba Central not configured.*/gi, "Aruba Centralia ei ole määritetty (ota käyttöön Asetuksissa)"],
      [/Host\/IP is required/gi, "Isäntä/IP vaaditaan"],
      [/Proxmox host is required/gi, "Proxmox-isäntä vaaditaan"],
      [/Proxmox API token ID and secret are required/gi, "Proxmox API -tunnus ja salaisuus vaaditaan"],
      [/apcupsd host is required/gi, "apcupsd-isäntä vaaditaan"],
      [/APC Smart-UPS TCP bridge host is required/gi, "APC Smart-UPS TCP -sillan isäntä vaaditaan"],
      [/Invalid hostname/gi, "Virheellinen isäntänimi"],
      [/Invalid Home Assistant host/gi, "Virheellinen Home Assistant -isäntä"],
      [/Host name too long/gi, "Isäntänimi on liian pitkä"],
      [/Invalid Home Assistant IP address/gi, "Virheellinen Home Assistant -IP-osoite"],
      [/Invalid Home Assistant hostname/gi, "Virheellinen Home Assistant -isäntänimi"],
      [/Home Assistant host or Long-Lived Access Token is not configured/gi, "Home Assistant -isäntää tai pitkäikäistä käyttöoikeustietuetta (Long-Lived Access Token) ei ole määritetty"],
      [/Homey host\/IP is required/gi, "Homey-isäntä / IP vaaditaan"],
      [/Invalid Homey host/gi, "Virheellinen Homey-isäntä"],
      [/Homey API token unauthorized \(401\/403\)/gi, "Homey API -tunnus ei ole valtuutettu (401/403)"],
      [/Homey HTTP (\d+) on ([^\s]+)/gi, "Homey HTTP $1 kohteessa $2"],
      [/Homey API Bearer token is required/gi, "Homey API Bearer -tunnus vaaditaan"],
      [/Invalid Philips Hue port/gi, "Virheellinen Philips Hue -portti"],
      [/Philips Hue port must be between 1 and 65535/gi, "Philips Hue -portin on oltava välillä 1–65535"],
      [/(?:Valid )?Philips Hue Bridge host \/ IP is required/gi, "Kelvollinen Philips Hue Bridge -isäntä / IP vaaditaan"],
      [/Philips Hue host must be an IPv4 address or hostname \(without http:\/\/, port, or path\)/gi, "Philips Hue -isännän on oltava IPv4-osoite tai isäntänimi (ilman http://, porttia tai polkua)"],
      [/Invalid Philips Hue hostname or IPv4 address/gi, "Virheellinen Philips Hue -isäntänimi tai IPv4-osoite"],
      [/Philips Hue request failed:/gi, "Philips Hue -pyyntö epäonnistui:"],
      [/Philips Hue Bridge HTTP (\d+):/gi, "Philips Hue Bridge HTTP $1:"],
      [/Unexpected response from Philips Hue Bridge \/api/gi, "Odottamaton vastaus Philips Hue Bridge /api -rajapinnasta"],
      [/Link button on top of the Philips Hue Bridge has not been pressed yet\.?\s*Press the round Link button on top of the Hue Bridge, then click Pair within 30 seconds\.?/gi, "Philips Hue Bridgen päällä olevaa Link-painiketta ei ole vielä painettu. Paina Hue Bridgen päällä olevaa pyöreää Link-painiketta ja napsauta sitten Parita 30 sekunnin kuluessa."],
      [/Philips Hue pairing error \(([^)]+)\):/gi, "Philips Hue -paritusvirhe ($1):"],
      [/Philips Hue Bridge did not return an application key/gi, "Philips Hue Bridge ei palauttanut sovellusavainta"],
      [/Philips Hue application key is required \(pair the Bridge first\)/gi, "Philips Hue -sovellusavain vaaditaan (parita Bridge ensin)"],
      [/Philips Hue Bridge rejected the application key \(HTTP 401\/403\)\s*[—-]\s*re-pair the Bridge/gi, "Philips Hue Bridge hylkäsi sovellusavaimen (HTTP 401/403) — parita Bridge uudelleen"],
      [/Philips Hue CLIP v2 error \(HTTP (\d+)\)/gi, "Philips Hue CLIP v2 -virhe (HTTP $1)"],
      [/Unknown Hue error/gi, "Tuntematon Hue-virhe"],
      [/HP iLO host\/IP is required/gi, "HP iLO -isäntä / IP vaaditaan"],
      [/Invalid HP iLO host/gi, "Virheellinen HP iLO -isäntä"],
      [/HP iLO authentication failed \(check username\/password\)/gi, "HP iLO -todennus epäonnistui (tarkista käyttäjätunnus ja salasana)"],
      [/HP iLO HTTP (\d+) on ([^\s]+)/gi, "HP iLO HTTP $1 kohteessa $2"],
      [/HP iLO password is required/gi, "HP iLO -salasana vaaditaan"],
      [/Zyxel Nebula API key rejected \((401|403|401\/403)\)/gi, "Zyxel Nebula API -avain hylättiin ($1)"],
      [/Use a user-level NCC OpenAPI Key \(Nebula Control Center → My Devices & Services → NCC OpenAPI Key\), NOT a Site-Level API Key, and verify your organization has a Nebula Pro\/Plus license\./gi, "Käytä käyttäjäkohtaista NCC OpenAPI Key -avainta (Nebula Control Center → My Devices & Services → NCC OpenAPI Key), EI sivustokohtaista avainta (Site-Level API Key), ja varmista että organisaatiolla on Nebula Pro/Plus -lisenssi."],
      [/Zyxel Nebula HTTP (\d+) on ([^\s]+)/gi, "Zyxel Nebula HTTP $1 kohteessa $2"],
      [/Zyxel Nebula API key is required/gi, "Zyxel Nebula API -avain vaaditaan"],
      [/Zyxel Nebula Organization ID is required/gi, "Zyxel Nebula -organisaatiotunnus vaaditaan"],
      [/SNMP host\/IP is required/gi, "SNMP-isäntä / IP vaaditaan"],
      [/Invalid SNMP host/gi, "Virheellinen SNMP-isäntä"],
      [/Invalid OID:/gi, "Virheellinen OID:"],
      [/Invalid SNMP message/gi, "Virheellinen SNMP-viesti"],
      [/Unexpected SNMP PDU/gi, "Odottamaton SNMP PDU"],
      [/SNMP error status (\d+)/gi, "SNMP-virhetila $1"],
      [/MikroTik SwOS host\/IP is required/gi, "MikroTik SwOS -isäntä / IP vaaditaan"],
      [/Invalid MikroTik SwOS host/gi, "Virheellinen MikroTik SwOS -isäntä"],
      [/MikroTik SwOS authentication failed \(check username\/password\)/gi, "MikroTik SwOS -todennus epäonnistui (tarkista käyttäjätunnus ja salasana)"],
      [/MikroTik SwOS HTTP (\d+) on ([^\s]+)/gi, "MikroTik SwOS HTTP $1 kohteessa $2"],
      [/MikroTik SwOS password is required/gi, "MikroTik SwOS -salasana vaaditaan"],
      [/Unsupported OAuth provider:/gi, "Ei-tuettu OAuth-palveluntarjoaja:"],
      [/Recipient email address is required/gi, "Vastaanottajan sähköpostiosoite vaaditaan"],
      [/SMTP host is required/gi, "SMTP-palvelin vaaditaan"],
      [/Gmail OAuth2 token not configured/gi, "Gmail OAuth2 -tunnusta ei ole määritetty"],
      [/Microsoft 365 OAuth2 token not configured/gi, "Microsoft 365 OAuth2 -tunnusta ei ole määritetty"],
      [/Unsupported mail provider:/gi, "Ei-tuettu sähköpostipalveluntarjoaja:"],
      [/Invalid backup filename/gi, "Virheellinen varmuuskopiotiedoston nimi"],
      [/Backup path cannot be a symlink/gi, "Varmuuskopion polku ei voi olla symbolinen linkki"],
      [/Invalid backup path/gi, "Virheellinen varmuuskopion polku"],
      [/Backup not found:/gi, "Varmuuskopiota ei löytynyt:"],
      [/Backup not found/gi, "Varmuuskopiota ei löytynyt"],
      [/Corrupt backup JSON:/gi, "Vioittunut varmuuskopio-JSON:"],
      [/Backup file does not contain valid topology nodes and links/gi, "Varmuuskopiotiedosto ei sisällä kelvollisia topologiasolmuja ja linkkejä"],
      [/Unsupported alert provider:/gi, "Ei-tuettu hälytyspalveluntarjoaja:"],
      [/Telegram bot token or webhook URL is required/gi, "Telegram-botin tunnus tai webhook-URL vaaditaan"],
      [/Home Assistant URL must start with http:\/\/ or https:\/\//gi, "Home Assistant -URL-osoitteen on alettava http:// tai https://"],
      [/Invalid webhook URL/gi, "Virheellinen webhook-URL"],
      [/MAC address must be a string/gi, "MAC-osoitteen on oltava merkkijono"],
      [/Invalid MAC address \(expected 6-12 hex characters\)/gi, "Virheellinen MAC-osoite (odotettiin 6–12 heksadesimaalimerkkiä)"],
      [/Invalid MAC address/gi, "Virheellinen MAC-osoite"],
      [/Rate-limit cooldown active \((\d+)s remaining\)/gi, "Nopeusrajoituksen jäähy aktiivinen ($1 s jäljellä)"],
      [/MACLookup HTTP 429 rate limited; backing off (\d+)s/gi, "MACLookup HTTP 429 nopeusrajoitettu; odotetaan $1 s"],
      [/Unexpected MACLookup API response format/gi, "Odottamaton MACLookup API -vastausmuoto"],
      [/MACLookup API returned success=false/gi, "MACLookup API palautti success=false"],
      [/Node not found:/gi, "Solmua ei löytynyt:"],
      [/Invalid image filename/gi, "Virheellinen kuvatiedoston nimi"],
      [/Image path cannot be a symlink/gi, "Kuvan polku ei voi olla symbolinen linkki"],
      [/Invalid image path/gi, "Virheellinen kuvan polku"],
      [/SVG payload does not contain an <svg> element/gi, "SVG-sisältö ei sisällä <svg>-elementtiä"],
      [/dataUrl is required/gi, "dataUrl vaaditaan"],
      [/Unsupported image dataUrl format/gi, "Ei-tuettu kuvan dataUrl-muoto"],
      [/Image exceeds 2 MB limit/gi, "Kuva ylittää 2 Mt:n rajan"],
      [/Invalid base64 image data/gi, "Virheellinen base64-kuvadata"],
      [/Non-SVG images must use base64 encoding/gi, "Muiden kuin SVG-kuvien on käytettävä base64-koodausta"],
      [/Decoded image must be between 1 byte and 2 MB/gi, "Dekoodatun kuvan koon on oltava 1 tavu – 2 Mt"],
      [/Invalid JPEG magic bytes/gi, "Virheelliset JPEG-tunnistetavut"],
      [/Invalid PNG magic bytes/gi, "Virheelliset PNG-tunnistetavut"],
      [/Invalid WebP magic bytes/gi, "Virheelliset WebP-tunnistetavut"],
      [/SVG image must be valid UTF-8/gi, "SVG-kuvan on oltava kelvollista UTF-8:aa"],
      [/Sanitized SVG exceeds 2 MB limit/gi, "Puhdistettu SVG ylittää 2 Mt:n rajan"],
      [/Unsupported image type/gi, "Ei-tuettu kuvatyyppi"],
      [/Image not found/gi, "Kuvaa ei löytynyt"],
      [/Unsupported image extension/gi, "Ei-tuettu kuvatiedostopääte"],
      [/filename is required/gi, "Tiedostonimi vaaditaan"],
      [/Valid IPv4 address string is required/gi, "Kelvollinen IPv4-osoitemerkkijono vaaditaan"],
      [/Failed to execute ping:/gi, "Pingin suorittaminen epäonnistui:"],
      [/Invalid diagnostics mode \(expected 'ping', 'ports', 'dns', 'traceroute', or 'speedtest'\)/gi, "Virheellinen diagnostiikkatila (odotettiin 'ping', 'ports', 'dns', 'traceroute' tai 'speedtest')"],
      [/Unexpected PowerShell output:/gi, "Odottamaton PowerShell-tuloste:"],
      [/WebSocket closed/gi, "WebSocket suljettu"],
      [/WebSocket close frame/gi, "WebSocket-sulkukehys"],
      [/WebSocket handshake failed/gi, "WebSocket-kättely epäonnistui"],
      [/TrueNAS API key rejected/gi, "TrueNAS API -avain hylättiin"],
      [/No Speedtest Tracker results returned/gi, "Speedtest Tracker ei palauttanut tuloksia"],
      [/Speedtest Tracker returned no parseable download results/gi, "Speedtest Tracker ei palauttanut jäsennettäviä lataustuloksia"],
      [/Google OAuth2 token error HTTP (\d+):/gi, "Google OAuth2 -tunnusvirhe HTTP $1:"],
      [/Google OAuth2 response missing access_token/gi, "Google OAuth2 -vastauksesta puuttuu access_token"],
      [/Google Drive OAuth2 credentials are not configured/gi, "Google Drive OAuth2 -tunnistetietoja ei ole määritetty"],
      [/Google OAuth2 exchange HTTP (\d+):/gi, "Google OAuth2 -vaihto HTTP $1:"],
      [/Google OAuth2 response did not include tokens/gi, "Google OAuth2 -vastaus ei sisältänyt tunnuksia"],
      [/No Docker API \(:2375\) or \/var\/run\/docker\.sock reachable/gi, "Docker API (:2375) tai /var/run/docker.sock ei ole saavutettavissa"],
      [/No Golden Baseline pinned yet\.?/gi, "Kultaista perustasoa ei ole vielä kiinnitetty."],
      [/No NUT variables returned for '([^']+)'/gi, "Kohteelle '$1' ei palautettu NUT-muuttujia"],
      [/Windows Server not reachable at ([^\s]+) \(enable OpenSSH Server :22 with login, or windows_exporter :9182\)/gi, "Windows Server ei ole saavutettavissa osoitteessa $1 (ota käyttöön OpenSSH Server :22 kirjautumisella tai windows_exporter :9182)"],
      [/Action must be reboot or shutdown/gi, "Toiminnon on oltava uudelleenkäynnistys tai sammutus"],
      [/Windows SSH username and password are required/gi, "Windows SSH -käyttäjätunnus ja salasana vaaditaan"],
      [/SSH power command failed/gi, "SSH-virtakomento epäonnistui"],
      [/Unsupported host kind:/gi, "Ei-tuettu isäntätyyppi:"],
      [/Google Drive HTTP (\d+):/gi, "Google Drive HTTP $1:"],
      [/Google Drive upload HTTP (\d+):/gi, "Google Drive -lähetys HTTP $1:"],
      [/Omada Controller ID not found/gi, "Omada-ohjaimen tunnusta ei löytynyt"],
      [/Fritz!Box login challenge not found/gi, "Fritz!Box-kirjautumishaastetta ei löytynyt"],
      [/Unsupported router type:/gi, "Ei-tuettu reititintyyppi:"],
      [/ASUS router not configured \(set ASUS_HOST, ASUS_USER, ASUS_PASS in \.env\)/gi, "ASUS-reititintä ei ole määritetty (aseta ASUS_HOST, ASUS_USER, ASUS_PASS .env-tiedostoon)"],
      [/ASUS router not configured/gi, "ASUS-reititintä ei ole määritetty"],
      [/IKEA DIRIGERA hub not paired \/ configured \(pair in Settings\)/gi, "IKEA DIRIGERA -keskitintä ei ole paritettu / määritetty (parita asetuksissa)"],
      [/Sagemcom modem not configured \(enter credentials in Settings\)/gi, "Sagemcom-modeemia ei ole määritetty (syötä tunnistetiedot asetuksissa)"],
      [/(\S+) router host\/IP is not configured/gi, "$1-reitittimen isäntää / IP-osoitetta ei ole määritetty"],
      [/Enter and save your OAuth2 Client ID first\.?/gi, "Syötä ja tallenna OAuth2 Client ID ensin."],
      [/Save OAuth2 Client ID and Client Secret in Settings first\.?/gi, "Tallenna OAuth2 Client ID ja Client Secret asetuksissa ensin."],
      [/Save OAuth2 Client ID first\.?/gi, "Tallenna OAuth2 Client ID ensin."],
      [/Admin PIN or API Key required/gi, "Järjestelmänvalvojan PIN tai API-avain vaaditaan"],
      [/Admin PIN required/gi, "Järjestelmänvalvojan PIN vaaditaan"],
      [/Invalid backup name/gi, "Virheellinen varmuuskopion nimi"],
      [/Device or MAC not found for ([^\s]+)/gi, "Laitetta tai MAC-osoitetta ei löytynyt kohteelle $1"],
      [/Device not found:/gi, "Laitetta ei löytynyt:"],
      [/Invalid onboarding action/gi, "Virheellinen käyttöönottotoiminto"],
      [/Unlock Admin PIN first to manage API keys/gi, "Avaa järjestjestelmänvalvojan PIN ensin hallitaksesi API-avaimia"],
      [/Invalid integration kind/gi, "Virheellinen integraatiotyyppi"],
      [/Unsupported power kind/gi, "Ei-tuettu virtatyyppi"],
      [/Invalid settings JSON/gi, "Virheellinen asetus-JSON"],
      [/ASUS client module is unavailable/gi, "ASUS-asiakasmoduuli ei ole käytettävissä"],
      [/Invalid topology JSON/gi, "Virheellinen topologia-JSON"],
      [/No valid MAC address provided/gi, "Kelvollista MAC-osoitetta ei annettu"],
      [/Unknown endpoint/gi, "Tuntematon päätepiste"],
      [/Backup name is required/gi, "Varmuuskopion nimi vaaditaan"],
      [/Invalid alerts JSON/gi, "Virheellinen hälytys-JSON"],
      [/Query parameter 'mac' is required/gi, "Kyselyparametri 'mac' vaaditaan"],
      [/Invalid JSON body/gi, "Virheellinen JSON-runko"],
      [/Current PIN or valid admin token required/gi, "Nykyinen PIN tai kelvollinen järjestelmänvalvojan tunnus vaaditaan"],
      [/New PIN must be at least 4 characters/gi, "Uuden PIN-koodin on oltava vähintään 4 merkkiä"],
      [/New PIN is too long/gi, "Uusi PIN-koodi on liian pitkä"],
      [/Failed to transmit WoL UDP broadcast packet/gi, "WoL UDP -yleislähetyspaketin lähetys epäonnistui"],
      [/Invalid alert provider:/gi, "Virheellinen hälytyspalveluntarjoaja:"],
      [/autoBackupHours must be 0, 24, or 168/gi, "autoBackupHours-arvon on oltava 0, 24 tai 168"],
      [/Invalid (scanIntervalSeconds|livePollSeconds|cooldownMinutes|cacheTtlDays|autoBackupHours) value/gi, "Virheellinen $1-arvo"],
      [/Invalid Content-Length/gi, "Virheellinen Content-Length"],
      [/Empty request body/gi, "Tyhjä pyynnön runko"],
      [/MikroTik SwOS is disabled in Settings/gi, "MikroTik SwOS on poistettu käytöstä asetuksissa"],
      [/No configured MikroTik SwOS switches \(add a switch with host & password in Settings\)/gi, "Ei määritettyjä MikroTik SwOS -kytkimiä (lisää kytkin isännällä ja salasanalla asetuksissa)"],
      [/No configured MikroTik RouterOS devices/gi, "Ei määritettyjä MikroTik RouterOS -laitteita"],
      [/No configured HP Aruba switches/gi, "Ei määritettyjä HP Aruba -kytkimiä"],
      [/Invalid bundle size \(max 25 MB\)/gi, "Virheellinen paketin koko (enintään 25 Mt)"],
      [/Bundle missing topology\.json/gi, "Paketista puuttuu topology.json"],
      [/Invalid topology\.json in bundle/gi, "Virheellinen topology.json paketissa"],
      [/Invalid ZIP archive/gi, "Virheellinen ZIP-arkisto"],
      [/Aruba Central Access Token \(or OAuth2 refresh credentials\) is required/gi, t("ui.acTokenRequired", "Aruba Central -käyttövaltuus (tai OAuth2-päivitystunnukset) vaaditaan")],
      [/Aruba Central not configured \(enable and enter Base URL \+ Token in Settings\)/gi, "Aruba Central ei ole määritetty (ota käyttöön ja syötä Base URL + tunnus Asetuksissa)"],
      [/Aruba Central Base URL must start with https:\/\/ or http:\/\//gi, "Aruba Central Base URL:n täytyy alkaa https:// tai http://"],
      [/Aruba Central OAuth2 refresh returned no access_token/gi, "Aruba Central OAuth2 -päivitys ei palauttanut access_token-tunnusta"],
      [/Aruba Central token unauthorized\/expired \(401\/403\)/gi, "Aruba Central -käyttövaltuus ei kelpaa tai on vanhentunut (401/403)"],
      [/Aruba Central HTTP (\d+) on ([^ ]+)/gi, "Aruba Central HTTP $1 polussa $2"],
      [/Configure a valid Pi-hole or AdGuard Home URL \(http:\/\/\.\.\.\)/gi, t("ui.dnsInvalidUrl", "⚠ Configure a valid Pi-hole or AdGuard Home URL (http://...)").replace(/^⚠\s*/, "")],
      [/Homey host\/IP is required/gi, t("ui.homeyHostRequired", "Homey-isäntä/IP vaaditaan")],
      [/Homey not configured \(enable and enter host \+ Bearer token in Settings\)/gi, t("ui.homeyNotConfigured", "Homey ei ole määritetty (ota käyttöön ja syötä isäntä + Bearer-tunnus Asetuksissa)")],
      [/MikroTik SwOS settings & switch list saved\.?/gi, "MikroTik SwOS -asetukset & kytkinlista tallennettu."],
      [/Syncing all MikroTik SwOS switches…/gi, "Synkronoidaan kaikki MikroTik SwOS -kytkimet…"],
      [/Syncing all RouterOS devices…/gi, "Synkronoidaan kaikki RouterOS-laitteet…"],
      [/Syncing all HP Aruba switches…/gi, "Synkronoidaan kaikki HP Aruba -kytkimet…"],
      [/Synced (\d+) SwOS switch\(es\) in (\d+)ms/gi, "Synkronoitu $1 SwOS-kytkintä ajassa $2ms"],
      [/^Connected to ([^()]+?)\s*\((\d+\/\d+)\s*ports up([^)]*)\)\.?$/i, "Yhdistetty: $1 ($2 porttia päällä$3)."],
      [/^Synced ([^()]+?)\s*\((\d+\/\d+)\s*ports up([^)]*)\)\.?$/i, "Synkronoitu $1 ($2 porttia päällä$3)."],
      [/^Syncing ([^…]+)([….]*)$/i, "Synkronoidaan $1$2"],
      [/^Testing ([^…]+)([….]*)$/i, "Testataan $1$2"],
      [/TrueNAS ([^ ]+) connected \((\d+) pool\(s\)\) at (.+)/gi, "TrueNAS $1 yhdistetty ($2 tallennusvarantoa) osoitteessa $3"],
      [/PrusaLink connected at ([^()]+) \(([^)]+)\)/gi, "PrusaLink yhdistetty osoitteessa $1 ($2)"],
      [/Windows SSH connected at (.+)/gi, "Windows SSH yhdistetty osoitteessa $1"],
      [/Philips Hue application key is required \(pair the Bridge first\)/gi, "Philips Hue -sovellusavain vaaditaan (parita silta ensin)"],
      [/Philips Hue Bridge not paired \/ configured \(pair in Settings\)/gi, t("ui.hueNotPairedErr", "Philips Hue -siltaa ei ole paritettu / määritetty (parita Asetuksissa)")],
      [/Removing synced Philips Hue sub-devices…/gi, "Poistetaan synkronoituja Philips Hue -alilaitteita…"],
      [/Removed (\d+) synced Philips Hue sub-device\(s\)\.?/gi, "Poistettu $1 synkronoitua Philips Hue -alilaitetta."],
      [/Read-Only mode active — switch to Admin mode to ([^.]+)\.?/gi, "Vain luku -tila käytössä — vaihda ylläpitotilaan ($1)."],
      [/Unlock Admin PIN to ([^.]+)\.?/gi, "Avaa Admin-PIN ($1)."],
      [/ASUS sync failed:\s*(.+)/gi, "ASUS-synkronointi epäonnistui: $1"],
      [/ASUS router credentials not configured/gi, "ASUS-reitittimen tunnuksia ei ole määritetty"],
      [/ASUS router host, username, and password are required/gi, "ASUS-reitittimen isäntä, käyttäjätunnus ja salasana vaaditaan"],
      [/Invalid ASUS router username or password/gi, "Virheellinen ASUS-reitittimen käyttäjätunnus tai salasana"],
      [/ASUS router login temporarily locked out/gi, "ASUS-reitittimen kirjautuminen tilapäisesti lukittu"],
      [/ASUS router login HTTP (\d+)/gi, "ASUS-reitittimen kirjautuminen HTTP $1"],
      [/ASUS router login rejected \(error_status=([^)]+)\)/gi, "ASUS-reitittimen kirjautuminen hylätty (error_status=$1)"],
      [/ASUS router did not return an asus_token/gi, "ASUS-reititin ei palauttanut asus_token-tunnusta"],
      [/ASUS router HTTP (\d+) after re-login/gi, "ASUS-reititin HTTP $1 uudelleenkirjautumisen jälkeen"],
      [/ASUS appGet HTTP (\d+)/gi, "ASUS appGet HTTP $1"],
      [/ASUS appGet rejected \(error_status=([^)]+)\)/gi, "ASUS appGet hylätty (error_status=$1)"],
      [/Sagemcom login failed \(XMO_LOGIN_RETRY_ERR\): You have entered an incorrect user id\/password\. If you enter the incorrect credentials 3 times you will be locked out of the modem for 1 minute\.?/gi, "Sagemcom-kirjautuminen epäonnistui (XMO_LOGIN_RETRY_ERR): Syötit virheellisen käyttäjätunnuksen/salasanan. Jos syötät virheelliset tunnukset 3 kertaa, modeemi lukittuu 1 minuutiksi."],
      [/Sagemcom login failed \(([^)]+)\)/gi, "Sagemcom-kirjautuminen epäonnistui ($1)"],
      [/Sagemcom login failed/gi, "Sagemcom-kirjautuminen epäonnistui"],
      [/Unexpected Sagemcom \/ws login reply/gi, "Odottamaton Sagemcom /ws -kirjautumisvastaus"],
      [/Sagemcom ([^ ]+) returned non-JSON response/gi, "Sagemcom $1 palautti muun kuin JSON-vastauksen"],
      [/Sagemcom HTTP (\d+) at ([^ ]+)/gi, "Sagemcom HTTP $1 osoitteessa $2"],
      [/Sagemcom request failed:\s*(.+)/gi, "Sagemcom-pyyntö epäonnistui: $1"],
      [/Sagemcom request failed/gi, "Sagemcom-pyyntö epäonnistui"],
      [/(?:Valid )?Sagemcom host \/ IP is required/gi, "Sagemcom-isäntä / IP vaaditaan"],
      [/Sagemcom password is required/gi, "Sagemcom-salasana vaaditaan"],
      [/RouterOS REST auth failed \(check username\/password\)/gi, "RouterOS REST -todennus epäonnistui (tarkista käyttäjätunnus/salasana)"],
      [/RouterOS REST HTTP (\d+) on ([^ ]+)/gi, "RouterOS REST HTTP $1 polussa $2"],
      [/RouterOS API (closed|EOF)/gi, "RouterOS API -yhteys katkesi ($1)"],
      [/RouterOS API ([^ ]+)/gi, "RouterOS API -virhe ($1)"],
      [/MikroTik RouterOS host\/IP is required/gi, "MikroTik RouterOS -isäntä/IP vaaditaan"],
      [/Invalid MikroTik RouterOS host/gi, "Virheellinen MikroTik RouterOS -isäntä"],
      [/^Host\/IP is required$/i, "Isäntä / IP vaaditaan"],
        [/^Empty SmartHome response$/i, "Tyhjä SmartHome-vastaus"],
        [/^TP-Link Cloud username and password are required$/i, "TP-Link Cloud -käyttäjätunnus ja salasana vaaditaan"],
        [/^(Archer C6U|Netgear|Linksys|ZTE modem|Huawei router|Proxmox|apcupsd|APC Smart-UPS TCP bridge) host(?:\/IP)? is required$/i, "$1-isäntä / IP vaaditaan"],
        [/^FortiGate host and API token are required$/i, "FortiGate-isäntä ja API-tunnus vaaditaan"],
        [/^Read-only guest access$/i, "Vain luku -vierasyhteys"],
        [/^Scan job not found$/i, "Skannaustyötä ei löytynyt"],
        [/^\(No differences\)$/i, "(Ei eroja)"],
        [/^snmp_client unavailable:\s*(.+)$/i, "snmp_client ei ole käytettävissä: $1"],
        [/^No UPS-MIB or APC PowerNet-MIB SNMP response$/i, "UPS-MIB- tai APC PowerNet-MIB SNMP-vastausta ei saatu"],
        [/^Empty apcupsd NIS response$/i, "Tyhjä apcupsd NIS -vastaus"],
        [/^Smart mode handshake failed \(got (.+)\)$/i, "Smart-tilan kättely epäonnistui (saatiin $1)"],
        [/^SSH client not available and REST export failed$/i, "SSH-asiakas ei ole käytettävissä ja REST-vienti epäonnistui"],
        [/^Empty SSH config output$/i, "Tyhjä SSH-asetustuloste"],
        [/^Backup file not found$/i, "Varmuuskopiotiedostoa ei löytynyt"],
        [/^Slack webhook URL must start with http:\/\/ or https:\/\/$/i, "Slack-webhook-URL:n täytyy alkaa http:// tai https://"],
        [/^Pushover App Token \(Auth Token\) and User Key \(Chat\/User ID\) are required$/i, "Pushover-sovellustunnus (Auth Token) ja käyttäjäavain (Chat/User ID) vaaditaan"],
        [/MikroTik RouterOS password is required/gi, "MikroTik RouterOS -salasana vaaditaan"],
    ];
    for (const [re, rep] of pairs) s = s.replace(re, rep);
    return s;
  }

  function registerLang(code, dict) {
    if (!code || !dict) return;
    TRANSLATIONS[code] = dict;
    try {
      const saved = localStorage.getItem(LANG_KEY);
      if (saved === code) currentLang = code;
    } catch {}
  }

  // The admin's own wordings. Read again after the PIN dialog: they need a sign-in when one is required.
  const loadOverrides = () => fetch("/api/v56/i18n-overrides")
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => {
        if (j && j.ok && j.overrides && typeof j.overrides === "object") {
          setOverrides(j.overrides);
          if (Object.keys(j.overrides[currentLang] || {}).length > 0) {
            try { apply(); } catch {}
          }
        }
      })
      .catch(() => {});
  try { loadOverrides(); } catch {}

  window.LanMapI18n = {
    TRANSLATIONS,
    AVAILABLE_LANGS,
    loadLangPack,
    registerLang,
    getLang,
    setLang,
    getOverrides,
    setOverrides,
    loadOverrides,
    getTimeFormat,
    setTimeFormat,
    getDateFormat,
    setDateFormat,
    getTimeZone,
    setTimeZone,
    browserTimeZone,
    formatTs,
    formatDate,
    formatTime,
    formatDateTime,
    formatUptime,
    t,
    translateMsg,
    apply,
    translateInspector
  };
})();
