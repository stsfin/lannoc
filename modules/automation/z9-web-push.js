/* Z9 Control Center — Alerts that arrive when Z9 is closed (Web Push): signs this browser up and lists the devices that are.
 * z9_webpush.py sends them, sw.js shows them. */
(() => {
  "use strict";
  const { t, esc, authHeaders, stepUpHeaders, fetchJson, postJson, askDelete, toast } = window.Z9Core;
  const API = "/api/v62/webpush";

  const bytes = (key) => Uint8Array.from(atob(key.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));

  // True when this browser is signed up. False when it cannot be, because the page isn't open over HTTPS.
  async function subscribe() {
    const reg = window.PushManager && await navigator.serviceWorker?.getRegistration();
    if (!reg) return false;
    const key = bytes((await fetchJson(`${API}/vapid-key`)).publicKey);
    let sub = await reg.pushManager.getSubscription();
    if (sub && String(new Uint8Array(sub.options.applicationServerKey)) !== String(key)) {  // from another Z9 or an older key
      await sub.unsubscribe();
      sub = null;
    }
    sub = sub || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
    // With a confirmation this browser can later confirm protected actions; without one it only gets alerts and answers flows.
    const admin = window.Z9UserMenu.account()?.admin;
    const headers = admin && await stepUpHeaders(t("webPushEnable", "Enable Browser Alerts")).catch(() => null) || authHeaders();
    await postJson(`${API}/subscribe`, {
      subscription: sub.toJSON(),
      label: navigator.userAgentData?.platform || navigator.platform || "",
      // the notification has no language pack of its own
      texts: {
        approve: t("flowSchedApprYes", "Approve"),
        deny: t("flowSchedPpDecline", "Decline"),
        failed: t("webPushActionFailed", "Your answer was not saved. Open Z9 to decide."),
      },
    }, headers);
    return true;
  }

  const devices = async () => (await fetchJson(`${API}/subscriptions`)).subscriptions || [];

  // To the browsers of this person, if there are any.
  async function sendTest(alert, of) {
    if ((await devices()).some((d) => d.actor === of)) await postJson(`${API}/test`, alert, authHeaders());
  }

  // of: only the browsers of this person
  async function showDevices(box, of) {
    const list = (await devices().catch(() => [])).filter((d) => !of || d.actor === of);
    if (!list.length) { box.innerHTML = ""; return; }
    const lockIco = window.Z9Icons?.svgIcon ? window.Z9Icons.svgIcon("lock", 13) : "";
    box.innerHTML = `<div class="hint">${esc(t("webPushDevices", "These browsers also get alerts when Z9 is closed:"))}</div>${list.map((d) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:3px 0">
        <span style="display:inline-flex;align-items:center;gap:4px">${d.confirms ? lockIco : ""}${esc(d.label)} <span class="hint">${esc([d.endpointHost, d.actor, window.Z9I18n.formatDateTime(d.createdAt)].join(" · "))}${d.lastError ? ` · ⚠ ${esc(d.lastError)}` : ""}</span></span>
        <button type="button" class="btn xs danger" data-id="${esc(d.id)}">✕</button>
      </div>`).join("")}`;
    box.querySelectorAll("[data-id]").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(list.find((d) => d.id === b.dataset.id).label))) return;
      try {
        await postJson(`${API}/unsubscribe`, { id: b.dataset.id }, authHeaders());
        showDevices(box, of);
      } catch (e) { toast(e.message, "err"); }
    }));
  }

  window.Z9WebPush = { subscribe, sendTest, showDevices };
})();
