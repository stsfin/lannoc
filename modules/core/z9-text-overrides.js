/* Z9 Control Center — Replaces one text of the page by its translation key, in the language that is in use and for everybody. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { addBox, boxHead, post, fillOut } = window.LanMapNocSuite;

  function draw(box) {
    box.innerHTML = `
      ${boxHead("fileText", t("stringOverridesTitle", "Custom UI String Overrides"), t("stringOverridesDesc", "Rename any Z9 Control Center heading, button, or label without editing code by entering its translation key (e.g. ui.nocSuiteTitle) and your custom text — great for white-labeling."))}
      <div class="nocp-row">
        <input type="text" id="nocp-ov-key" required placeholder="ui.nocSuiteTitle" style="width:180px" />
        <input type="text" id="nocp-ov-val" required placeholder="${esc(t("customLabelPh", "Custom label text"))}" style="width:220px" />
        <button type="button" class="btn primary xs" id="nocp-ov-save">${esc(t("saveOverrideBtn", "Save Override"))}</button>
        <button type="button" class="btn xs" id="nocp-ov-reset">${esc(t("resetDefault", "Reset to Default"))}</button>
      </div>
      <div id="nocp-ov-msg" class="hint"></div>
    `;
    const q = (sel) => box.querySelector(sel);
    const keyInp = q("#nocp-ov-key"), textInp = q("#nocp-ov-val");
    // An empty text takes the own text away, and the one that comes with Z9 is shown again.
    const store = (text, btn) => fillOut(q("#nocp-ov-msg"), async () => {
      const I = window.LanMapI18n;
      const typed = keyInp.value.trim();
      const key = typed.includes(".") ? typed : `ui.${typed}`;
      if (I.t(key) === key) throw new Error(t("textKeyUnknown", "There is no text with the key {key}.", { key }));
      const d = await post("/api/v56/i18n-overrides", { lang: I.getLang(), merge: true, overrides: { [key]: text } });
      I.setOverrides(d.overrides);
      I.apply();
      return `✓ ${esc(key)} = ${esc(I.t(key))}`;
    }, btn);
    q("#nocp-ov-save").onclick = (ev) => { if (keyInp.reportValidity() && textInp.reportValidity()) store(textInp.value.trim(), ev.currentTarget); };
    q("#nocp-ov-reset").onclick = (ev) => { if (keyInp.reportValidity()) store("", ev.currentTarget); };
  }

  addBox("views", 30, draw);
})();
