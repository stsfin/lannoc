/* Z9 Control Center — The settings card for the phone page and the alerts of browsers and phones: which ones are sent, and who gets them. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, authHeaders, fetchJson, postJson, newSettingsCard, keepCard, loadOrSay, drawCard, say, copyText, askDelete, toast } = window.LanMapCore;

  async function renderAndroidDevices(box) {
    if (!box) return;
    let list;
    try { list = (await fetchJson("/api/v64/android-companion/devices")).devices || []; } catch (e) {
      box.innerHTML = `<div class="hint">⚠ ${esc(e.message)}</div>`;  // not an empty list: a phone may still be paired
      return null;
    }
    if (!list.length) { box.innerHTML = ""; return list; }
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

  async function renderPushCard(fresh) {
    const card = newSettingsCard("v43-push-card", "backups");
    if (!card) return;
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
            <button type="button" class="btn xs primary" id="v43-p-save">${ico("save", 12)} ${esc(t("v24SaveBtn", "Save"))}</button>
            <button type="button" class="btn xs" id="v43-p-test">${ico("bell", 12)} ${esc(t("v43PushTest", "Send Test Push"))}</button>
            <button type="button" class="btn xs" id="v64-and-test">${ico("tabletSmartphone", 12)} ${esc(t("v64AndroidTestBtn", "Test Android Alert"))}</button>
          </div>
          <div id="v43-p-msg" class="hint" style="font-size:11.5px"></div>
          <div class="hint">${esc(t("acctAlertsOwn", "Everybody turns on the alerts of their own browser and pairs their own phone in the menu with their name."))}</div>
          <div id="v43-p-devices"></div>
          <div id="v64-and-devices"></div>
        </div>
      `, fresh === true);
      window.LanMapWebPush.showDevices(card.querySelector("#v43-p-devices"));
      renderAndroidDevices(card.querySelector("#v64-and-devices"));
      card.querySelector("#v64-and-test")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-p-msg");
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
      card.querySelector("#v43-p-test")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-p-msg");
        try {
          const testBody = { title: "Z9 Control Center", message: t("v69MobTestMsg", "Test alert from the mobile view.") };
          await fetchJson("/api/v43/push/test", { method: "POST", headers: authHeaders(), body: JSON.stringify(testBody) });
          await window.LanMapWebPush.sendTest(testBody);
          window.LanMapPageAlerts.showNew();
          if (msg) msg.textContent = "✓ " + t("v43PushTestSent", "Test alert sent");
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
  }

  keepCard(() => renderPushCard());
})();
