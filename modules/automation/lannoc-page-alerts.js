/* Z9 Control Center — Alerts of the browser while a page is open, and the settings card for them and the phone page. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, loadOrSay, drawCard, say, copyText, ensureCardVisibility, serverText } = window.LanMapCore;

  function alertText(ev) {
    const inWords = (key, english) => (key ? serverText(key, english, ev.params || {}) : english || "");
    return { title: inWords(ev.titleKey, ev.title), message: inWords(ev.messageKey, ev.message) };
  }

  // Browser alerts work while a Z9 page is open: the page looks for new alerts and shows them.
  const ALERTS_ON = "z9_browser_alerts", ALERTS_SEEN = "z9_browser_alerts_seen";
  let alertTimer = null;
  async function showNewAlerts() {
    if (!("Notification" in window) || Notification.permission !== "granted" || localStorage.getItem(ALERTS_ON) !== "1") return;
    try {
      const inbox = (await fetchJson("/api/v43/push/config", { headers: authHeaders() })).inbox || [];
      const seen = localStorage.getItem(ALERTS_SEEN);
      if (inbox.length || seen === null) localStorage.setItem(ALERTS_SEEN, inbox[0]?.id || "");
      if (seen === null) return;  // the first look: what is there already is not new
      const at = inbox.findIndex((ev) => ev.id === seen);
      inbox.slice(0, at < 0 ? 5 : at).reverse().forEach((ev) => {
        const txt = alertText(ev);
        new Notification(txt.title, { body: txt.message, tag: ev.id, icon: "/svg/z9-logo.svg" });
      });
    } catch (_) {}
  }
  function watchAlerts() {
    if (alertTimer) return;
    alertTimer = setInterval(showNewAlerts, 30000);
    showNewAlerts();
  }

  async function renderPushCard(fresh) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v43-push-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v43-push-card";
      card.className = "settings-card";
      card.dataset.settingsCat = "backups";
      card.dataset.v26Cat = "backups";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const title = `📱 ${esc(t("v43PushTitle", "Mobile page & browser alerts"))}`;
    const d = await loadOrSay(card, title, "/api/v43/push/config", () => renderPushCard());
    if (!d) return;
      const mobileUrl = `${window.location.origin}/mobile`;
      drawCard(card, `
        <div class="settings-card-head">
          <h2>${title}</h2>
          <a href="/mobile" target="_blank" rel="noopener" class="btn xs">📱 ${esc(t("v43OpenMobile", "Open /mobile"))} ↗</a>
        </div>
        <div class="hint" style="margin-bottom:8px">${esc(t("v43PushSub", "Add the mobile page to your phone's home screen: Wake-on-LAN, flows and alerts. Browser alerts appear while a Z9 page is open."))}</div>
        <div style="display:grid;gap:7px;font-size:12px">
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
            <code style="font-size:11px;padding:3px 7px;border-radius:6px;background:var(--surface,var(--panel-2))">${esc(mobileUrl)}</code>
            <button type="button" class="btn xs" id="v43-push-copy">📋</button>
          </div>
          <label style="display:flex;align-items:center;gap:7px"><input type="checkbox" id="v43-p-crit" ${d.notifyCriticalOffline ? "checked" : ""} /> ${esc(t("v43PushCrit", "Push on Critical Device Offline"))}</label>
          <label style="display:flex;align-items:center;gap:7px"><input type="checkbox" id="v43-p-flow" ${d.notifyFlowTrigger ? "checked" : ""} /> ${esc(t("v43PushFlow", "Push on Inbound Flow Webhook Trigger"))}</label>
          <label style="display:flex;align-items:center;gap:7px"><input type="checkbox" id="v43-p-arp" ${d.notifyRogueArp ? "checked" : ""} /> ${esc(t("v43PushArp", "Push on Rogue ARP / MAC Flap"))}</label>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs primary" id="v43-p-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
            <button type="button" class="btn xs" id="v43-p-perm">🔔 ${esc(t("v43PushEnable", "Enable Browser Alerts"))}</button>
            <button type="button" class="btn xs" id="v43-p-test">🧪 ${esc(t("v43PushTest", "Send Test Push"))}</button>
          </div>
          <div id="v43-p-msg" class="hint" style="font-size:11.5px"></div>
          <div id="v43-p-devices"></div>
        </div>
      `, fresh === true);
      window.LanMapWebPush.showDevices(card.querySelector("#v43-p-devices"));
      card.querySelector("#v43-push-copy")?.addEventListener("click", () => copyText(mobileUrl));
      card.querySelector("#v43-p-save")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-p-msg");
        try {
          await fetchJson("/api/v43/push/config", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({
              notifyCriticalOffline: card.querySelector("#v43-p-crit")?.checked,
              notifyFlowTrigger: card.querySelector("#v43-p-flow")?.checked,
              notifyRogueArp: card.querySelector("#v43-p-arp")?.checked,
            }),
          });
          await renderPushCard(true);
          say("v43-p-msg", "✓ " + t("v43PushSaved", "Push alert preferences saved"));
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
      card.querySelector("#v43-p-perm")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-p-msg");
        if (!("Notification" in window)) { if (msg) msg.textContent = t("v43NoNotif", "This browser cannot show notifications here. They need an HTTPS address."); return; }
        const perm = await Notification.requestPermission();
        if (perm === "granted") {
          localStorage.setItem(ALERTS_ON, "1");
          watchAlerts();
          let note = t("v43PushPermOk", "Browser alerts are on while Z9 is open");
          try {
            if (await window.LanMapWebPush.subscribe()) note = t("webPushOn", "This browser now also gets alerts when Z9 is closed.");
          } catch (e) {
            note += " · " + t("webPushFailed", "They don't come when Z9 is closed: {detail}", { detail: e.message });
          }
          if (msg) msg.textContent = "✓ " + note;
          window.LanMapWebPush.showDevices(card.querySelector("#v43-p-devices"));
        } else if (msg) {
          msg.textContent = t("v43NotifDenied", "The browser blocks notifications from this page. Allow them in its site settings.");
        }
      });
      card.querySelector("#v43-p-test")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-p-msg");
        try {
          const testBody = { title: "Z9 Control Center", message: t("v69MobTestMsg", "Test alert from the mobile view.") };
          await fetchJson("/api/v43/push/test", { method: "POST", headers: authHeaders(), body: JSON.stringify(testBody) });
          await window.LanMapWebPush.sendTest(testBody);
          showNewAlerts();
          if (msg) msg.textContent = "✓ " + t("v43PushTestSent", "Test alert sent");
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
  }

  function boot() {
    watchAlerts();
    setTimeout(renderPushCard, 500);
    document.getElementById("tab-settings")?.addEventListener("click", renderPushCard);
    window.addEventListener("lanmap:signed-in", renderPushCard);
    window.addEventListener("lanmap:langchange", renderPushCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
