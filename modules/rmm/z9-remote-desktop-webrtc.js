/* Z9 Control Center — The settings card for Remote Desktop over WebRTC, off by default. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.LanMapCore;
  const URL = "/api/v56/rmm-agent/rd/webrtc-config";

  async function mountWebrtcCard(fresh) {
    const card = newSettingsCard("settings-v88-rdwebrtc-card", "rmm");
    if (!card) return;
    const title = `${ico("monitor", 16)} ${esc(t("v88RdRtcTitle", "Remote Desktop: WebRTC"))}`;
    const cfg = await loadOrSay(card, title, URL, mountWebrtcCard, rmmHeaders());
    if (!cfg) return;
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v88-rtc-en" ${cfg.enabled ? "checked" : ""} /> ${esc(t("v88RdRtcEnable", "Try WebRTC first"))}</label>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:6px">${esc(t("v88RdRtcDesc", "Off by default. When on, each Remote Desktop session first tries a direct WebRTC connection between your browser and the endpoint before using the normal connection through this server."))}</div>
      <div class="hint" style="font-size:11.5px;margin-bottom:6px">${esc(t("v88RdRtcPrivacy", "To find a direct path, your browser contacts STUN servers (Cloudflare and Google unless you set your own), which see your public IP address. A direct connection can also reveal your IP address to the endpoint's network."))}</div>
      <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("v88RdRtcAgentNote", "Only agents that report WebRTC support can answer. With other agents, or when no direct connection is made within about 4 seconds, the session uses the normal connection."))}</div>
      <button type="button" class="btn xs primary" id="v88-rtc-save">${esc(t("v82SaveBtn", "Save"))}</button>
    `, fresh);
    press(card.querySelector("#v88-rtc-save"), async () => {
      await postJson(URL, { enabled: card.querySelector("#v88-rtc-en").checked });
      toast(t("v88RdRtcSaved", "Remote Desktop WebRTC setting saved."), "ok");
      await mountWebrtcCard(true);
    });
  }

  keepCard(mountWebrtcCard);
})();
