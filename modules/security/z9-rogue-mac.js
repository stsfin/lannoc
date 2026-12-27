/* Z9 Control Center — Rogue MAC watchdog: devices that Z9 has not seen before, and two devices on one IP address. */
(() => {
  "use strict";

  const { t, esc, press } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post } = window.LanMapNocSuite;
  const PATH = "/api/noc/rogue";

  function alertRow(a, quarantined) {
    const held = quarantined.has(a.mac);
    return `<tr>
      <td><span class="badge ${a.acked ? "" : "warn"}">${esc(a.type === "mac_conflict" ? t("macConflictType", "IP/MAC Conflict") : t("newMacType", "New MAC"))}</span></td>
      <td><code>${esc(a.mac)}</code></td><td>${esc(a.ip)}</td><td>${esc(a.name)}</td>
      <td>
        <button type="button" class="btn xs nocp-r-act" data-mac="${esc(a.mac)}" data-act="ack" ${a.acked && !held ? "disabled" : ""}>${esc(t("ackBtn", "Ack"))}</button>
        <button type="button" class="btn xs nocp-r-act" data-mac="${esc(a.mac)}" data-act="quarantine" ${held ? "disabled" : ""}>${esc(t("quarantineBtn", "Quarantine"))}</button>
      </td>
    </tr>`;
  }

  async function draw(box) {
    const title = boxHead("shield", t("nocTabRogue", "Rogue MAC Watchdog"));
    if (!box.innerHTML) box.innerHTML = title + `<div>${loadingText()}</div>`;
    let d;
    try { d = await get(PATH); } catch (e) { box.innerHTML = title + `<div>${redText(e.message)}</div>`; return; }
    const alerts = d.alerts || [];
    const quarantined = new Set((d.known || []).filter((k) => k.quarantined).map((k) => k.mac));
    box.innerHTML = `
      ${title}
      <div class="nocp-row" style="justify-content:space-between">
        <div><strong>${esc(t("rogueSummary", "Known MACs: {known} · Unacknowledged: {unacked} · Quarantined: {quar}", { known: d.knownCount || 0, unacked: d.unackedCount || 0, quar: d.quarantinedCount || 0 }))}</strong></div>
        <button type="button" class="btn xs" id="nocp-rogue-ackall" ${d.unackedCount ? "" : "disabled"}>${esc(t("ackAllBtn", "Acknowledge All"))}</button>
      </div>
      ${alerts.length ? `<table class="nocp-table"><thead><tr><th>${esc(t("colType", "Type"))}</th><th>MAC</th><th>IP</th><th>${esc(t("colDevice", "Device"))}</th><th>${esc(t("colActions", "Actions"))}</th></tr></thead><tbody>${alerts.map((a) => alertRow(a, quarantined)).join("")}</tbody></table>`
        : `<div class="hint">${esc(t("noRogueAlerts", "No rogue MAC or IP-MAC conflict alerts."))}</div>`}
    `;
    const act = async (body) => { await post(PATH, body); await draw(box); };
    press(box.querySelector("#nocp-rogue-ackall"), () => act({ action: "ack_all" }));
    box.querySelectorAll(".nocp-r-act:not([disabled])").forEach((b) => press(b, () => act({ mac: b.dataset.mac, action: b.dataset.act })));
  }

  addBox("rogue", 10, draw);
})();
