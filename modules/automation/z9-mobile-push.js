/* Z9 Control Center — The settings card for alerts on a phone over ntfy or Gotify. */
(() => {
  "use strict";

  const { t, esc, ico, toast, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.Z9Core;

  async function mountMobilePushCard(fresh) {
    const card = newSettingsCard("settings-v60-push-card", "backups");
    if (!card) return;
    const title = `${ico("bell", 15)} ${esc(t("pushNtfyTitle", "Mobile Push Notifications (ntfy / Gotify)"))}`;
    const c = (await loadOrSay(card, title, "/api/v60/mobile-push/config", mountMobilePushCard))?.config;
    if (!c) return;
    drawCard(card, `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${title}</h2>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:6px">
          <input id="v60-ntfy-url" type="text" value="${esc(c.ntfy_url || "https://ntfy.sh")}" placeholder="https://ntfy.sh" />
          <input id="v60-ntfy-top" type="text" value="${esc(c.ntfy_topic || "")}" placeholder="ntfy Topic" />
          <input id="v60-ntfy-tok" type="password" value="${c.ntfy_has_token ? "__KEEP__" : ""}" placeholder="${esc(t("alertRouteTokPh", "Token (optional, Ntfy/Gotify)"))}" />
          <input id="v60-got-url" type="text" value="${esc(c.gotify_url || "")}" placeholder="https://gotify.example.com" />
          <input id="v60-got-tok" type="password" value="${c.gotify_has_token ? "__KEEP__" : ""}" placeholder="${esc(t("alertRouteTokPh", "Token (optional, Ntfy/Gotify)"))}" />
        </div>
        <div class="hint" style="margin:0;font-size:11.5px">${esc(t("pushAlerts", "Alerts are sent this way too. Which ones, and the quiet hours, are chosen on the card: {card}", { card: t("alertRouteTitle", "Alert Routing, Quiet Hours & Native Presets") }))}</div>
        <div style="display:flex;gap:8px">
          <button type="button" class="btn primary xs" id="v60-push-save">${esc(t("commonSaveBtn", "Save"))}</button>
          <button type="button" class="btn xs" id="v60-push-test">${esc(t("pushTest", "Send Test Push"))}</button>
        </div>
    `, fresh);
    const val = (id) => card.querySelector(`#v60-${id}`).value;
    const save = async () => {
      await postJson("/api/v60/mobile-push/config", { ntfy_url: val("ntfy-url"), ntfy_topic: val("ntfy-top"), ntfy_token: val("ntfy-tok"), gotify_url: val("got-url"), gotify_token: val("got-tok") });
      await mountMobilePushCard(true);
    };
    press(card.querySelector("#v60-push-save"), async () => {
      await save();
      toast(t("commonSaved", "Saved"), "ok");
    });
    press(card.querySelector("#v60-push-test"), async () => {
      await save();
      const r = await postJson("/api/v60/mobile-push/test", {});
      if (r.sent?.length) toast(`${t("pushMobTestSent", "Test alert sent")}: ${r.sent.join(", ")}`, "ok");
      if (r.errors?.length) toast(t("pushErrSend", "The notification could not be sent: {detail}", { detail: r.errors.join("; ") }), "err");
    });
  }

  keepCard(mountMobilePushCard);
})();
