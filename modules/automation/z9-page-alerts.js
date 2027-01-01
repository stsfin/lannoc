/* Z9 Control Center — Alerts of the browser while a page is open. */
(() => {
  "use strict";

  const { t, authHeaders, fetchJson, serverText } = window.Z9Core;

  function alertText(ev) {
    const inWords = (key, english) => (key ? serverText(key, english, ev.params || {}) : english || "");
    return { title: inWords(ev.titleKey, ev.title), message: inWords(ev.messageKey, ev.message) };
  }

  // Browser alerts work while a Z9 page is open: the page looks for new alerts and shows them.
  const ALERTS_ON = "z9_browser_alerts", ALERTS_SEEN = "z9_browser_alerts_seen";
  let alertTimer = null;
  async function hasActiveWebPush() {
    try {
      if (!("serviceWorker" in navigator) || !("PushManager" in window)) return false;
      const reg = await navigator.serviceWorker.getRegistration();
      return Boolean(reg && (await reg.pushManager.getSubscription()));
    } catch (_) { return false; }
  }
  async function showNewAlerts() {
    if (!("Notification" in window) || Notification.permission !== "granted" || localStorage.getItem(ALERTS_ON) !== "1") return;
    try {
      const cfg = await fetchJson("/api/v43/push/config", { headers: authHeaders() });
      const inbox = cfg.inbox || [];
      const seen = localStorage.getItem(ALERTS_SEEN);
      if (inbox.length || seen === null) localStorage.setItem(ALERTS_SEEN, inbox[0]?.id || "");
      if (seen === null) return;  // the first look: what is there already is not new
      const at = inbox.findIndex((ev) => ev.id === seen);
      const pushed = (cfg.alsoPushed || []).length && (await hasActiveWebPush()) ? cfg.alsoPushed : [];  // this browser gets those by Web Push
      inbox.slice(0, at < 0 ? 5 : at).filter((ev) => !pushed.includes(ev.titleKey)).reverse().forEach((ev) => {
        const txt = alertText(ev);
        const note = new Notification(txt.title, { body: txt.message, tag: ev.id, icon: "/svg/z9-logo.svg" });
        if (ev.params?.ticket) note.onclick = () => { window.focus(); note.close(); window.Z9TicketLink.go(ev.params.ticket); };
      });
    } catch (_) {}
  }
  function watchAlerts() {
    if (alertTimer) return;
    alertTimer = setInterval(showNewAlerts, 30000);
    showNewAlerts();
  }

  const isOn = () => "Notification" in window && Notification.permission === "granted" && localStorage.getItem(ALERTS_ON) === "1";

  // Turns the alerts on in this browser and gives what to tell the user. push: also while Z9 is closed, which only administrators may.
  async function turnOn(push) {
    if (!("Notification" in window)) return t("pageAlertNoNotif", "This browser cannot show notifications here. They need an HTTPS address.");
    if ((await Notification.requestPermission()) !== "granted") return t("pageAlertNotifDenied", "The browser blocks notifications from this page. Allow them in its site settings.");
    localStorage.setItem(ALERTS_ON, "1");
    watchAlerts();
    const note = "✓ " + t("pageAlertPushPermOk", "Browser alerts are on while Z9 is open");
    if (!push) return note;
    try {
      return (await window.Z9WebPush.subscribe()) ? "✓ " + t("webPushOn", "This browser now also gets alerts when Z9 is closed.") : note;
    } catch (e) {
      return note + " · " + t("webPushFailed", "They don't come when Z9 is closed: {detail}", { detail: e.message });
    }
  }

  async function turnOff() {
    localStorage.removeItem(ALERTS_ON);
    const sub = await (await navigator.serviceWorker?.getRegistration())?.pushManager?.getSubscription();
    await sub?.unsubscribe(); // the server drops it when the next alert cannot be delivered
  }

  window.Z9PageAlerts = { isOn, turnOn, turnOff, showNew: showNewAlerts };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", watchAlerts);
  else watchAlerts();
})();
