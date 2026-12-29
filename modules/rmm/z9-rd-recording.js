/* Z9 Control Center — The settings card for recording Remote Desktop sessions, off by default. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.Z9Core;
  const URL = "/api/v56/rmm-agent/rd/recording-config";

  async function mount(fresh) {
    const card = newSettingsCard("z9-settings-rd-recording", "rmm");
    if (!card) return;
    const title = `${ico("monitor", 16)} ${esc(t("rdRecTitle", "Remote Desktop: recording"))}`;
    const cfg = await loadOrSay(card, title, URL, mount, rmmHeaders());
    if (!cfg) return;
    const number = (id, text, value, max) => `<label style="display:flex;gap:6px;align-items:center">${esc(text)} <input type="number" id="${id}" min="1" max="${max}" step="1" value="${Number(value)}" style="width:90px" /></label>`;
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="z9-rd-rec-on" ${cfg.enabled ? "checked" : ""} /> ${esc(t("rdRecEnable", "Record every session"))}</label>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("rdRecDesc", "Administrators can play the recordings back in the session log. The user at the endpoint is told that the session is recorded. Recorded sessions use neither WebRTC nor video, so the picture can be slower."))}</div>
      <div style="display:flex;gap:12px;flex-wrap:wrap;font-size:12px;margin-bottom:8px">
        ${number("z9-rd-rec-days", t("rdRecDays", "Keep for (days)"), cfg.keepDays, 3650)}
        ${number("z9-rd-rec-gb", t("updCacheMax", "Uses at most (GB)"), cfg.maxGb, 10000)}
      </div>
      <button type="button" class="btn xs primary" id="z9-rd-rec-save">${esc(t("commonSaveBtn", "Save"))}</button>
    `, fresh);
    const $ = (name) => card.querySelector(`#z9-rd-rec-${name}`);
    press($("save"), async () => {
      await postJson(URL, { enabled: $("on").checked, keepDays: Number($("days").value), maxGb: Number($("gb").value) });
      toast(t("commonSaved", "Saved"), "ok");
      await mount(true);
    });
  }

  keepCard(mount);
})();
