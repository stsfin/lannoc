/* Z9 Control Center — Receives syslog messages and SNMP traps, and shows which device sent them. */
(() => {
  "use strict";

  const { t, esc, press, moreRows } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post } = window.LanMapNocSuite;
  const PATH = "/api/noc/syslog";
  const MAX_ROWS = 80;

  const eventsHtml = (rows) => (rows.length ? `<table class="nocp-table"><thead><tr><th>${esc(t("colTime", "Time"))}</th><th>${esc(t("colType", "Type"))}</th><th>${esc(t("colDevice", "Device"))}</th><th>${esc(t("colMessage", "Message"))}</th></tr></thead><tbody>${
    rows.slice(0, MAX_ROWS).map((e) => `<tr><td style="white-space:nowrap">${esc(window.LanMapI18n.formatTs(e.ts, { seconds: true }))}</td><td><span class="badge">${esc(e.kind)}/${esc(e.severity)}</span></td><td>${esc(e.nodeName || e.sourceIp)}</td><td>${esc(e.message)}</td></tr>`).join("")
  }</tbody></table>${moreRows(rows.length, MAX_ROWS)}` : `<div class="hint">${esc(t("noSyslogEvents", "No syslog or SNMP trap events captured yet."))}</div>`);

  async function draw(box) {
    const title = boxHead("fileText", t("syslogTitle", "Syslog & SNMP Trap Receiver"), t("syslogDesc", "Listen for incoming UDP Syslog messages and SNMP Traps from routers, firewalls, and switches and correlate them to devices on your map."));
    if (!box.innerHTML) box.innerHTML = title + `<div>${loadingText()}</div>`;
    let d;
    try { d = await get(PATH); } catch (e) { box.innerHTML = title + `<div>${redText(e.message)}</div>`; return; }
    box.innerHTML = `
      ${title}
      <div class="nocp-row">
        <span>${esc(t("listenerStatusLabel", "Status:"))} <b style="color:${d.running ? "var(--green)" : "var(--muted)"}">${esc(d.running ? t("runningWord", "Running") : t("stoppedWord", "Stopped"))}</b></span>
        <input type="number" id="nocp-sys-p1" min="1" max="65535" value="${esc(d.syslogPort || 5140)}" style="width:85px" title="${esc(t("syslogUdpPortTitle", "Syslog UDP Port"))}" />
        <input type="number" id="nocp-sys-p2" min="1" max="65535" value="${esc(d.trapPort || 1620)}" style="width:85px" title="${esc(t("snmpTrapUdpPortTitle", "SNMP Trap UDP Port"))}" />
        <button type="button" class="btn primary xs" id="nocp-sys-start">${esc(t("startListenersBtn", "Start Listeners"))}</button>
        <button type="button" class="btn xs" id="nocp-sys-stop">${esc(t("stopBtn", "Stop"))}</button>
        <button type="button" class="btn xs" id="nocp-sys-test">${esc(t("testEventBtn", "Test Event"))}</button>
        <button type="button" class="btn xs" id="nocp-sys-clear">${esc(t("clearBtn", "Clear"))}</button>
      </div>
      ${d.lastError ? `<div style="color:var(--red);font-size:12px">${esc(d.lastError)}</div>` : ""}
      <div>${eventsHtml(d.events || [])}</div>
    `;
    const q = (sel) => box.querySelector(sel);
    const act = async (body) => { await post(PATH, body); await draw(box); };
    press(q("#nocp-sys-start"), () => act({ action: "start", syslogPort: Number(q("#nocp-sys-p1").value || 5140), trapPort: Number(q("#nocp-sys-p2").value || 1620) }));
    press(q("#nocp-sys-stop"), () => act({ action: "stop" }));
    press(q("#nocp-sys-test"), () => act({ action: "test" }));
    press(q("#nocp-sys-clear"), async () => {
      if (await window.LanMapUI.confirm(t("syslogClearAsk", "Delete all stored messages?"), { danger: true })) await act({ action: "clear" });
    });
  }

  addBox("syslog", 10, draw);
})();
