/* Z9 Control Center — The settings card for the phone page and the alerts of browsers and phones: who gets them. */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders, fetchJson, postJson, newSettingsCard, keepCard, drawCard, copyText, askDelete, toast } = window.Z9Core;

  async function renderAndroidDevices(box) {
    if (!box) return;
    let list;
    try { list = (await fetchJson("/api/v64/android-companion/devices")).devices || []; } catch (e) {
      box.innerHTML = `<div class="hint">⚠ ${esc(e.message)}</div>`;  // not an empty list: a phone may still be paired
      return null;
    }
    if (!list.length) { box.innerHTML = ""; return list; }
    box.innerHTML = `<div class="hint">${esc(t("pushAndroidPairedList", "Paired Android Companion devices (revoke disconnects immediately):"))}</div>${list.map((d) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:3px 0">
        <span style="display:inline-flex;align-items:center;gap:5px"><span style="width:8px;height:8px;border-radius:50%;display:inline-block;background:${d.connected ? "#10b981" : "#64748b"}" title="${esc(d.connected ? t("connectedLabel", "Connected") : t("offlineStatus", "Offline"))}"></span>${d.confirms ? ico("lock") : ""}${esc(d.name)} <span class="hint">${esc([d.actor, window.Z9I18n.formatDateTime(d.lastSeenAt || d.createdAt)].filter(Boolean).join(" · "))}</span></span>
        <button type="button" class="btn xs danger" data-and-id="${esc(d.id)}" title="${esc(t("pushAndroidRevoke", "Revoke"))}">✕</button>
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

  function renderPushCard() {
    const card = newSettingsCard("v43-push-card", "backups");
    if (!card) return;
    const mobileUrl = `${window.location.origin}/mobile`;
    drawCard(card, `
      <div class="settings-card-head">
        <h2>📱 ${esc(t("pushBrowserTitle", "Mobile page & browser alerts"))}</h2>
        <a href="/mobile" target="_blank" rel="noopener" class="btn xs">📱 ${esc(t("toolsOpenMobile", "Open /mobile"))} ↗</a>
      </div>
      <div class="hint" style="margin-bottom:8px">${esc(t("pushSub", "Add the mobile page to your phone's home screen: Wake-on-LAN, flows and alerts. Browser alerts appear while a Z9 page is open."))}</div>
      <div style="display:grid;gap:7px;font-size:12px">
        <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
          <code style="font-size:11px;padding:3px 7px;border-radius:6px;background:var(--surface,var(--panel-2))">${esc(mobileUrl)}</code>
          <button type="button" class="btn xs" id="v43-push-copy">📋</button>
        </div>
        <div class="hint">${esc(t("acctAlertsOwn", "Everybody turns on the alerts of their own browser and pairs their own phone in the menu with their name. There they also choose which alerts they get."))}</div>
        <div id="v43-p-devices"></div>
        <div id="v64-and-devices"></div>
      </div>
    `);
    window.Z9WebPush.showDevices(card.querySelector("#v43-p-devices"));
    renderAndroidDevices(card.querySelector("#v64-and-devices"));
    card.querySelector("#v43-push-copy")?.addEventListener("click", () => copyText(mobileUrl));
  }

  keepCard(renderPushCard);
})();
