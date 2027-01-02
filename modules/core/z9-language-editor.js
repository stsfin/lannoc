/* Z9 Control Center — Language editor: search the texts of the page in one language and replace them, for everybody. As a file to take along, too. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, postJson, authHeaders, saveFile, newSettingsCard, loadOrSay, keepCard, press } = window.Z9Core;

  const API = "/api/v56/i18n-overrides";
  const SHOWN = 40;
  let saved = {};           // { lang: { "ui.key": text } }, as on the server
  const drafts = {};        // the same for what is typed and not saved yet; "" takes the own text away
  let lang = "", query = "", onlyOwn = false;

  const packUi = (code) => window.Z9I18n.TRANSLATIONS[code]?.ui;
  const original = (k) => String(packUi(lang)?.[k] || packUi("en")[k] || "");
  const own = (k) => saved[lang]?.[`ui.${k}`] || saved[lang]?.[k] || "";
  const typed = (k) => drafts[lang]?.[k];

  function keep(overrides) {
    saved = overrides || {};
    window.Z9I18n.setOverrides(saved);
  }

  async function send(code, overrides) {
    keep((await postJson(API, { lang: code, merge: true, overrides }, authHeaders())).overrides);
    window.Z9I18n.apply();
  }

  // An own text is stored as "ui.key"; older ones may stand there as "key".
  const change = (k, text) => (text ? { [`ui.${k}`]: text } : { [`ui.${k}`]: "", [k]: "" });

  function rowHtml(k) {
    const text = original(k), mine = own(k);
    return `<div style="display:grid;grid-template-columns:minmax(130px,180px) minmax(0,1fr) auto;gap:8px;align-items:center;padding:6px 8px;border:1px solid ${mine ? "var(--accent,#38bdf8)" : "var(--border)"};border-radius:8px;background:var(--panel2);font-size:12px">
      <div style="overflow:hidden;text-overflow:ellipsis">
        <code style="font-size:11px">${esc(k)}</code>
        <div class="hint" style="margin:2px 0 0;font-size:10.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(text)}">${esc(text)}</div>
      </div>
      <input type="text" maxlength="1000" class="v56-le-inp" data-key="${esc(k)}" value="${esc(typed(k) ?? (mine || text))}" style="min-width:0;width:100%" />
      <button type="button" class="btn xs v56-le-rst" data-key="${esc(k)}" title="${esc(t("langEditResetBtn", "Reset to default"))}" ${mine || typed(k) !== undefined ? "" : "disabled"}>↺</button>
    </div>`;
  }

  function drawList(card) {
    const q = query.trim().toLowerCase();
    const found = Object.keys(packUi("en")).filter((k) => (!onlyOwn || own(k))
      && (!q || [k, original(k), own(k)].some((x) => x.toLowerCase().includes(q))));
    const shown = found.slice(0, SHOWN);
    card.querySelector("#v56-le-list").innerHTML = shown.map(rowHtml).join("")
      || `<div class="hint" style="padding:10px;border:1px dashed var(--border);border-radius:8px">${esc(t("langEditNoMatch", "No matching UI strings found."))}</div>`;
    card.querySelector("#v56-le-shown").textContent = `${t("langEditShowing", "Showing")} ${shown.length} / ${found.length}`;
    const n = Object.keys(saved[lang] || {}).length;
    const badge = card.querySelector("#v56-le-count");
    badge.classList.toggle("ok", n > 0);
    badge.textContent = `${n} ${t("langEditOverridesWord", "override(s)")}`;
    drawSave(card);
  }

  // The button says how many texts wait to be saved.
  function drawSave(card) {
    const n = Object.keys(drafts[lang] || {}).length;
    card.querySelector("#v56-le-save").innerHTML = `${ico("save", 12)} ${esc(t("langEditSaveBtn", "Save Overrides"))}${n ? ` (${n})` : ""}`;
  }

  async function mountCard() {
    const I = window.Z9I18n;
    const card = newSettingsCard("settings-v56-lang-editor-card", "customization");
    if (!card) return;
    const title = `${ico("globe", 16)}${esc(t("langEditTitle", "Dynamic Language String Editor (Custom Translations)"))}`;
    const d = await loadOrSay(card, title, API, mountCard);
    if (!d) return;
    keep(d.overrides);
    const langs = [...I.AVAILABLE_LANGS].sort();
    lang ||= I.getLang();
    await I.loadLangPack(lang);

    card.innerHTML = `
      <div class="settings-card-head" style="flex-wrap:wrap;gap:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center">${title}</h3>
        <span class="v24-pill" id="v56-le-count" style="font-size:11px"></span>
      </div>
      <p class="hint" style="margin:0">${esc(t("langEditDesc", "Search any UI key or phrase in the selected language, customize wording inline without modifying core files, persist overrides in settings.json, and export/import custom .lanmap language files."))}</p>

      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <select id="v56-le-lang" style="width:95px">
          ${langs.map((lc) => `<option value="${esc(lc)}" ${lc === lang ? "selected" : ""}>${esc(lc.toUpperCase())}</option>`).join("")}
        </select>
        <input id="v56-le-search" type="search" value="${esc(query)}" placeholder="${esc(t("langEditSearchPh", "Search key or phrase (e.g. Offline, Wallboard)..."))}" style="flex:1;min-width:190px" />
        <label class="check-row"><input type="checkbox" id="v56-le-only" ${onlyOwn ? "checked" : ""} /> ${esc(t("langEditOnlyOv", "Overrides only"))}</label>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <button type="button" class="btn xs primary" id="v56-le-save">${ico("save", 12)} ${esc(t("langEditSaveBtn", "Save Overrides"))}</button>
        <button type="button" class="btn xs" id="v56-le-export">${ico("download", 12)} ${esc(t("langEditExportBtn", "Export .lanmap File"))}</button>
        <label class="btn xs" style="cursor:pointer;display:inline-flex;align-items:center;gap:4px">
          ${ico("upload", 12)} ${esc(t("langEditImportBtn", "Import .lanmap File"))}
          <input type="file" id="v56-le-import" accept=".lanmap,.json" style="display:none" />
        </label>
        <span class="hint" id="v56-le-shown" style="margin:0;margin-inline-start:auto"></span>
      </div>

      <div id="v56-le-list" style="display:flex;flex-direction:column;gap:6px;max-height:360px;overflow-y:auto;padding-inline-end:2px"></div>
    `;
    drawList(card);

    const $ = (id) => card.querySelector(`#v56-le-${id}`);
    $("lang").addEventListener("change", async (ev) => {
      lang = ev.target.value;
      await I.loadLangPack(lang);
      drawList(card);
    });
    $("search").addEventListener("input", (ev) => { query = ev.target.value; drawList(card); });
    $("only").addEventListener("change", (ev) => { onlyOwn = ev.target.checked; drawList(card); });

    $("list").addEventListener("input", (ev) => {
      const k = ev.target.dataset.key, text = ev.target.value.trim();
      const mine = drafts[lang] ||= {};
      if (text === (own(k) || original(k))) delete mine[k];
      else mine[k] = text === original(k) ? "" : text;
      ev.target.parentElement.querySelector(".v56-le-rst").disabled = !own(k) && mine[k] === undefined;
      drawSave(card);
    });
    $("list").addEventListener("click", async (ev) => {
      const k = ev.target.closest(".v56-le-rst")?.dataset.key;
      if (!k) return;
      try {
        if (own(k)) {
          await send(lang, change(k, ""));
          toast(t("langEditResetToast", "String reset to built-in default."));
        }
        delete drafts[lang]?.[k];
        drawList(card);
      } catch (e) { toast(trMsg(e.message), "err"); }
    });

    press($("save"), async () => {
      await send(lang, Object.assign({}, ...Object.entries(drafts[lang] || {}).map(([k, text]) => change(k, text))));
      delete drafts[lang];
      toast(t("langEditSavedToast", "Custom language overrides saved & applied!"));
      drawList(card);
    });

    $("export").addEventListener("click", () => {
      const pack = { format: "lannoc-lang-v1", lang, exportedAt: new Date().toISOString(), overrides: saved[lang] || {} };
      saveFile(`lannoc-lang-${lang}.lanmap`, new Blob([JSON.stringify(pack, null, 2)], { type: "application/json" }));
    });

    $("import").addEventListener("change", async (ev) => {
      const f = ev.target.files?.[0];
      if (!f) return;
      ev.target.value = "";  // so that the same file can be chosen again
      try {
        let file = {};
        try { file = JSON.parse(await f.text()) || {}; } catch (_) {}
        const code = String(file.lang || lang).toLowerCase(), texts = file.overrides;
        const readable = texts && typeof texts === "object" && Object.keys(texts).length && Object.values(texts).every((v) => typeof v === "string");
        if (!readable || !langs.includes(code)) throw new Error(t("langEditFile", "This is not a language file of Z9 Control Center."));
        await send(code, texts);
        lang = code;
        $("lang").value = code;
        await I.loadLangPack(code);
        toast(t("langEditImportedToast", "Custom .lanmap language file imported & applied!"));
        drawList(card);
      } catch (e) { toast(trMsg(e.message), "err"); }
    });
  }

  keepCard(mountCard);
})();
