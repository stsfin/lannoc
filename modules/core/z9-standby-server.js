/* Z9 Control Center — The settings card for a standby server: where agents go when this server does not answer, and the copy of the
 * map, endpoints and tickets that the standby server gets. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, authHeaders, fetchJson, postJson, stepUpHeaders, saveFile, newSettingsCard, keepCard, drawCard, cardError, press } = window.Z9Core;
  const when = (ts) => window.Z9I18n?.formatTs?.(ts) ?? ts;
  const cardTitle = () => t("standbyTitle", "Active-Passive HA Failover");

  async function mountStandbyCard(fresh) {
    const card = newSettingsCard("p17-ha-card", "backups");
    if (!card) return;
    let ha, sync;
    try {
      const got = await Promise.all(["/api/v57/ha/config", "/api/v63/ha/sync-config"].map((url) => fetchJson(url, { headers: authHeaders() })));
      ha = got[0].ha || {};
      sync = got[1];
      card.dataset.loaded = "1";
    } catch (e) {
      if (!card.dataset.loaded) cardError(card, `${ico("refresh", 15)} ${esc(cardTitle())}`, e, mountStandbyCard);
      return;
    }
    const lastCopy = [sync.last_pushed_at && `↑ ${when(sync.last_pushed_at)}`, sync.last_received_at && `↓ ${when(sync.last_received_at)}`, sync.last_error && `⚠ ${trMsg(sync.last_error)}`].filter(Boolean).join(" · ");
    drawCard(card, `
        <div class="settings-card-head">
          <h2>${ico("refresh", 15)} ${esc(cardTitle())}</h2>
          <span class="badge">${esc(t("standbyBadge", "Agent Failover"))}</span>
        </div>
        <p class="hint" style="margin:0 0 8px">${esc(t("standbyDesc", "Enter the main server and its standby servers. Agents that you install after saving move to a standby server by themselves when the main one does not answer; agents installed earlier need a new install."))}</p>
        <div class="hint" style="margin:0 0 10px;padding:8px 10px;border-radius:8px;border:1px solid var(--border);background:var(--panel2);font-size:11.5px;line-height:1.45">
          <strong>${esc(t("standbySyncNoteTitle", "Real-Time Data Sync Note:"))}</strong> ${esc(t("standbySyncNoteBody", "The first part of this card only tells the agents which server to try next. The map, the endpoints and the tickets reach the standby server as a copy: sent automatically, or downloaded here and loaded there. Settings are not in it, but the accounts are. The copy holds the keys that sign commands to the endpoints, so keep it safe."))}
        </div>
        <div style="display:grid;gap:6px;margin-bottom:8px">
          <input id="p17-ha-primary" value="${esc(ha.primary_url || "")}" placeholder="${esc(t("haPrimaryPh", "Primary server"))}: https://noc-primary.example.com">
          <input id="p17-ha-standby" value="${esc((ha.standby_urls || []).join(", "))}" placeholder="${esc(t("haStandbyPh", "Standby servers, separated by commas"))}: https://noc-dr.example.com">
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <button type="button" class="btn primary sm" id="p17-ha-save">${esc(t("save", "Save"))}</button>
          <button type="button" class="btn sm" id="p17-ha-probe">${esc(t("standbyProbe", "Probe HA Peers"))}</button>
          <button type="button" class="btn sm" id="p17-ha-copy">${esc(t("standbyExportSnap", "Download a copy"))}</button>
          <button type="button" class="btn sm" id="p17-ha-load">${esc(t("haLoad", "Load a copy"))}</button>
          <input type="file" id="p17-ha-file" accept=".json,application/json" hidden>
          <span id="p17-ha-status" class="hint" role="status"></span>
        </div>
        <div style="margin-top:10px;padding-top:10px;border-top:1px solid var(--border);display:grid;gap:6px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <label style="display:inline-flex;align-items:center;gap:6px;font-size:12px"><input type="checkbox" id="p17-ha-sched-en" ${sync.enabled ? "checked" : ""}> ${esc(t("haSyncOn", "Send a copy to the standby server automatically"))}</label>
            <span id="p17-ha-sync-age" class="hint" style="font-size:11.5px">${esc(lastCopy)}</span>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr 90px;gap:6px">
            <input id="p17-ha-sync-peer" value="${esc(sync.peer_url || "")}" placeholder="https://standby.example.com">
            <input id="p17-ha-sync-secret" type="password" autocomplete="new-password" value="${sync.shared_secret_set ? "__KEEP__" : ""}" placeholder="${esc(t("haSyncSecret", "Shared secret, the same on both servers, at least 12 characters"))}">
            <input id="p17-ha-sync-int" type="number" min="1" max="1440" value="${esc(sync.interval_min || 15)}" title="${esc(t("standbyItgInterval", "Sync Interval (min)"))}" aria-label="${esc(t("standbyItgInterval", "Sync Interval (min)"))}">
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <button type="button" class="btn sm" id="p17-ha-sync-save">${esc(t("save", "Save"))}</button>
            <button type="button" class="btn sm primary" id="p17-ha-sync-now">${esc(t("reportSendNow", "Send now"))}</button>
          </div>
        </div>`, fresh);

    const $ = (id) => card.querySelector(`#p17-ha-${id}`);
    const status = (text) => { const el = document.getElementById("p17-ha-status"); if (el) el.textContent = text; };
    const work = (id, fn) => press($(id), async () => { status(""); try { await fn(); } catch (e) { status(`❌ ${trMsg(e.message)}`); } });
    // Both halves of the card have a Save of their own: what is typed in the other half stays.
    const saved = async (...ids) => {
      ids.forEach((id) => { const el = $(id); if (el.type === "checkbox") el.defaultChecked = el.checked; else el.defaultValue = el.value; });
      await mountStandbyCard();
      status(t("saved", "Saved!"));
    };

    work("save", async () => {
      await postJson("/api/v57/ha/config", { enabled: true, primary_url: $("primary").value.trim(), standby_urls: $("standby").value.trim() });
      await saved("primary", "standby");
    });
    work("probe", async () => {
      status(t("commonTesting", "Testing…"));
      const peers = Object.entries((await postJson("/api/v57/ha/probe", {})).peers || {});
      status(peers.map(([url, p]) => `${url}: ${p.online ? `${t("commonOnlineLbl", "Online")} (${p.latency_ms} ms)` : t("commonOfflineLbl", "Offline")}`).join(" | ") || t("commonDcMdmNone", "None"));
    });
    work("sync-save", async () => {
      const headers = await stepUpHeaders(cardTitle());
      if (!headers) return;
      await postJson("/api/v63/ha/sync-config", { enabled: $("sched-en").checked, peer_url: $("sync-peer").value.trim(), shared_secret: $("sync-secret").value.trim(), interval_min: Number($("sync-int").value || 15) }, headers);
      await saved("sched-en", "sync-peer", "sync-secret", "sync-int");
    });
    work("sync-now", async () => {
      const headers = await stepUpHeaders(cardTitle());
      if (!headers) return;
      status(t("reportSending", "Sending…"));
      let done = `✓ ${t("reportSentOk", "Sent.")}`;
      try { await postJson("/api/v63/ha/push-now", {}, headers); } catch (e) { done = `❌ ${trMsg(e.message)}`; }
      await mountStandbyCard();
      status(done);
    });
    // The copy holds everything, also the keys that sign commands: an administrator confirms both ways (z9_ha_snapshot.py).
    work("copy", async () => {
      const headers = await stepUpHeaders(t("standbyExportSnap", "Download a copy"));
      if (!headers) return;
      const copy = await fetchJson("/api/v63/ha/sync-snapshot", { headers });
      saveFile(`z9-standby-copy-${copy.generated_at.slice(0, 10)}.json`, new Blob([JSON.stringify(copy)], { type: "application/json" }));
    });
    $("load").addEventListener("click", () => $("file").click());
    $("file").addEventListener("change", async (ev) => {
      const file = ev.target.files?.[0];
      if (!file) return;
      const label = t("haLoad", "Load a copy");
      try {
        let copy = null;
        try { copy = JSON.parse(await file.text()); } catch (_) {}
        ev.target.value = "";
        if (!copy?.files) throw new Error(t("standbyErrHaFile", "This is no copy from a Z9 server."));
        if (!(await window.Z9UI.confirm(t("haLoadQ", "Replace the map, endpoints, tickets and golden templates of this server with the copy from {date}?", { date: when(copy.generated_at) }), { title: label, confirmText: label, cancelText: t("commonCmdCancel", "Cancel"), danger: true }))) return;
        const headers = await stepUpHeaders(label);
        if (!headers) return;
        await postJson("/api/v63/ha/sync-snapshot", copy, headers);
        window.location.reload();
      } catch (e) { status(`❌ ${trMsg(e.message)}`); }
    });
  }

  keepCard(mountStandbyCard);
})();
