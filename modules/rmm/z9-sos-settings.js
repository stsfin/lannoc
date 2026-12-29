/* Z9 Control Center — The settings card of support with a PIN, off by default. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.Z9Core;
  const URL = "/api/v56/rmm-agent/sos/config";

  const program = ({ state, version, error }) => ({
    ready: () => t("sosProgReady", "The support program is ready (version {v}).", { v: version }),
    loading: () => t("sosProgLoading", "The support program is being downloaded. This can take a minute."),
    old: () => t("sosProgOld", "The agent {v} cannot do this yet. It needs 6.0.0 or newer.", { v: version }),
    missing: () => t("sosProgMissing", "This release has no program for this system yet. Z9 looks again every ten minutes."),
    failed: () => t("sosProgFailed", "The support program could not be downloaded: {why}", { why: error }),
  }[state]());

  async function mount(fresh) {
    const card = newSettingsCard("z9-settings-sos", "rmm");
    if (!card) return;
    const title = `${ico("monitor", 16)} ${esc(t("sosBtn", "Support with a PIN"))}`;
    const cfg = await loadOrSay(card, title, URL, mount, rmmHeaders());
    if (!cfg) return;
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="z9-sos-on" ${cfg.enabled ? "checked" : ""} /> ${esc(t("sosEnable", "Turn on the page /sos"))}</label>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("sosDesc", "For Windows computers and Macs without an agent: the user opens {url}, starts a small program and reads you a PIN. Everybody who reaches this server can open the page.", { url: `${location.origin}/sos` }))}</div>
      ${cfg.enabled ? [["Windows", cfg.programs.windows], ["Mac", cfg.programs.macos]].map(([name, p]) => `<div class="hint" style="font-size:12px;margin-bottom:8px"><b>${name}</b>: ${esc(program(p))}</div>`).join("") : ""}
      <button type="button" class="btn xs primary" id="z9-sos-save">${esc(t("commonSaveBtn", "Save"))}</button>
    `, fresh);
    press(card.querySelector("#z9-sos-save"), async () => {
      await postJson(URL, { enabled: card.querySelector("#z9-sos-on").checked });
      toast(t("commonSaved", "Saved"), "ok");
      await mount(true);
    });
  }

  keepCard(mount);
})();
