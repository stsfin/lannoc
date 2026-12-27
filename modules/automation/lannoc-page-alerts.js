/* Z9 Control Center — Alerts of the browser while a page is open, and the settings card for them and the phone page. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, stepUpHeaders, fetchJson, postJson, loadOrSay, drawCard, say, copyText, askDelete, toast, ensureCardVisibility, serverText, qrSvg } = window.LanMapCore;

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
        new Notification(txt.title, { body: txt.message, tag: ev.id, icon: "/svg/z9-logo.svg" });
      });
    } catch (_) {}
  }
  function watchAlerts() {
    if (alertTimer) return;
    alertTimer = setInterval(showNewAlerts, 30000);
    showNewAlerts();
  }

  async function renderAndroidDevices(box) {
    if (!box) return;
    let list;
    try { list = (await fetchJson("/api/v64/android-companion/devices")).devices || []; } catch (e) {
      box.innerHTML = `<div class="hint">⚠ ${esc(e.message)}</div>`;  // not an empty list: a phone may still be paired
      return null;
    }
    if (!list.length) { box.innerHTML = ""; return list; }
    const ico = (name) => (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(name, 13) : "");
    box.innerHTML = `<div class="hint">${esc(t("v64AndroidPairedList", "Paired Android Companion devices (revoke disconnects immediately):"))}</div>${list.map((d) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:3px 0">
        <span style="display:inline-flex;align-items:center;gap:5px"><span style="width:8px;height:8px;border-radius:50%;display:inline-block;background:${d.connected ? "#10b981" : "#64748b"}" title="${esc(d.connected ? t("connectedLabel", "Connected") : t("offlineStatus", "Offline"))}"></span>${d.confirms ? ico("lock") : ""}${esc(d.name)} <span class="hint">${esc([d.actor, window.LanMapI18n.formatDateTime(d.lastSeenAt || d.createdAt)].filter(Boolean).join(" · "))}</span></span>
        <button type="button" class="btn xs danger" data-and-id="${esc(d.id)}" title="${esc(t("v64AndroidRevoke", "Revoke"))}">✕</button>
      </div>`).join("")}`;
    box.querySelectorAll("[data-and-id]").forEach((b) => b.addEventListener("click", async () => {
      const dev = list.find((d) => d.id === b.dataset.andId);
      if (!(await askDelete(dev ? dev.name : b.dataset.andId))) return;
      try {
        await postJson("/api/v64/android-companion/revoke", { id: b.dataset.andId }, authHeaders());
        renderAndroidDevices(box);
      } catch (e) { toast(e.message, "err"); }
    }));
    return list;
  }

  // While the code is shown: put it away and list the phone once it has used it.
  async function awaitPairing(qrBox, box) {
    const code = qrBox.dataset.code;
    const known = new Set(((await renderAndroidDevices(box)) || []).map((d) => d.id));
    for (let i = 0; i < 100; i++) {
      await new Promise((r) => setTimeout(r, 3000));
      if (!qrBox.isConnected || qrBox.style.display === "none" || qrBox.dataset.code !== code) return;
      if (document.hidden) continue;
      const list = (await fetchJson("/api/v64/android-companion/devices").catch(() => ({}))).devices || [];
      if (list.some((d) => !known.has(d.id))) break;
    }
    qrBox.style.display = "none";
    qrBox.innerHTML = "";
    renderAndroidDevices(box);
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
          <hr style="border:none;border-top:1px solid var(--border);margin:6px 0" />
          <h3 style="margin:0;font-weight:600;font-size:12.5px;display:flex;align-items:center">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("tabletSmartphone", 15) : ""}${esc(t("v64AndroidTitle", "Android Companion app (no outside push service)"))}</h3>
          <div class="hint">${esc(t("v64AndroidDesc", "Self-installed Android APK that keeps a direct connection to this Z9 server over your LAN or VPN. One app can hold several Z9 instances and pins each server's certificate."))}</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs primary" id="v64-and-pair">🔗 ${esc(t("v64AndroidPairBtn", "Pair Android App"))}</button>
            <button type="button" class="btn xs" id="v64-and-test">🧪 ${esc(t("v64AndroidTestBtn", "Test Android Alert"))}</button>
          </div>
          <div id="v64-and-msg" class="hint" style="font-size:11.5px"></div>
          <div id="v64-and-qr" style="display:none;padding:10px;border-radius:8px;background:var(--surface,var(--panel-2));border:1px solid var(--border)"></div>
          <div id="v64-and-devices"></div>
        </div>
      `, fresh === true);
      window.LanMapWebPush.showDevices(card.querySelector("#v43-p-devices"));
      renderAndroidDevices(card.querySelector("#v64-and-devices"));
      card.querySelector("#v64-and-pair")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v64-and-msg");
        const qrBox = card.querySelector("#v64-and-qr");
        try {
          const headers = await stepUpHeaders(t("v64AndroidPairBtn", "Pair Android App"));
          if (!headers) return;
          const res = await postJson("/api/v64/android-companion/pair-start", { url: window.location.origin }, headers);
          const svg = qrSvg ? qrSvg(res.qrPayload, 176) : "";
          const pinNote = res.certSha256
            ? `SHA-256: <code style="font-size:10.5px;word-break:break-all">${esc(res.certSha256)}</code>`
            : res.url.startsWith("https:") ? "" : `<span style="color:var(--warn,#f59e0b)">⚠ ${esc(t("v64AndroidNoTls", "HTTP mode: no TLS certificate to pin. Enable HTTPS for certificate pinning."))}</span>`;
          if (qrBox) {
            qrBox.style.display = "block";
            qrBox.dataset.code = res.code;
            qrBox.innerHTML = `
              <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap">
                ${svg ? `<div style="background:#fff;padding:6px;border-radius:6px;line-height:0">${svg}</div>` : ""}
                <div style="flex:1;min-width:180px;display:grid;gap:5px;font-size:11.5px">
                  <div style="font-weight:600">${esc(t("v64AndroidScanHint", "Scan this QR code in the Z9 Android Companion app (valid 5 min, single use)."))}</div>
                  <div><code style="font-size:10.5px">${esc(res.url)}</code></div>
                  <div>${pinNote}</div>
                  <div style="display:flex;gap:6px;flex-wrap:wrap">
                    <button type="button" class="btn xs" id="v64-and-copy-qr">📋 ${esc(t("v64AndroidCopyQr", "Copy pairing payload"))}</button>
                    <button type="button" class="btn xs" id="v64-and-hide-qr">✕</button>
                  </div>
                </div>
              </div>`;
            qrBox.querySelector("#v64-and-copy-qr")?.addEventListener("click", () => copyText(res.qrPayload));
            qrBox.querySelector("#v64-and-hide-qr")?.addEventListener("click", () => { qrBox.style.display = "none"; renderAndroidDevices(card.querySelector("#v64-and-devices")); });
            awaitPairing(qrBox, card.querySelector("#v64-and-devices"));
          }
          if (msg) msg.textContent = "";
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
      card.querySelector("#v64-and-test")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v64-and-msg");
        try {
          const res = await postJson("/api/v64/android-companion/test", { title: "Z9 Control Center", message: t("v69MobTestMsg", "Test alert from the mobile view.") }, authHeaders());
          if (msg) msg.textContent = `${res.delivered ? "✓" : "⚠"} ${t("v64AndroidTestSent", "Sent to {n} connected Android device(s)", { n: res.delivered || 0 })}`;
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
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
