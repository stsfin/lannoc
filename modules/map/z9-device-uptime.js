/* Z9 Control Center — How much of the last 7 and 30 days each device answered, and when devices went off or came back. */
(() => {
  "use strict";

  const { t, esc, moreRows } = window.LanMapCore;
  const { addBox, boxHead, get, fillOut } = window.LanMapNocSuite;
  const PATH = "/api/noc/incidents?days=30";
  const MAX_DEVICES = 30;
  const MAX_EVENTS = 40;

  const pct = (v) => (v == null ? "—" : `${v}%`);

  const uptimeHtml = (rows) => (rows.length ? `<table class="nocp-table"><thead><tr><th>${esc(t("colDevice", "Device"))}</th><th>IP</th><th>7d %</th><th>30d %</th></tr></thead><tbody>${
    rows.slice(0, MAX_DEVICES).map((u) => `<tr><td>${esc(u.name)}</td><td>${esc(u.ip)}</td><td>${pct(u.uptime7d)}</td><td>${pct(u.uptime30d)}</td></tr>`).join("")
  }</tbody></table>${moreRows(rows.length, MAX_DEVICES)}` : `<div class="hint">${esc(t("noUptimeData", "Uptime stats build automatically from live scans."))}</div>`);

  const eventsHtml = (rows) => (rows.length ? `<table class="nocp-table"><thead><tr><th>${esc(t("colTime", "Time"))}</th><th>${esc(t("colDevice", "Device"))}</th><th>${esc(t("colStatus", "Status"))}</th></tr></thead><tbody>${
    rows.slice(0, MAX_EVENTS).map((ev) => `<tr><td>${esc(window.LanMapI18n.formatTs(ev.iso))}</td><td>${esc(ev.name)} (${esc(ev.ip)})</td><td><span class="badge ${ev.status === "up" ? "ok" : "warn"}">${esc(ev.status === "up" ? t("v61Online", "online") : t("v61Offline", "offline"))}</span></td></tr>`).join("")
  }</tbody></table>${moreRows(rows.length, MAX_EVENTS)}` : `<div class="hint">${esc(t("noIncidentsYet", "No up/down transitions recorded yet."))}</div>`);

  let answer;  // the two boxes are drawn one after the other and show the same answer

  addBox("maint", 20, (box) => {
    answer = get(PATH);
    box.innerHTML = `
      ${boxHead("activity", t("uptimeStatsTitle", "Device Uptime % (7d / 30d)"), t("uptimeStatsDesc", "How much of the last 7 and 30 days each device was reachable. Only time that Z9 has a record of counts, and \"—\" means that there is none yet."))}
      <div class="nocp-out"></div>`;
    fillOut(box.querySelector(".nocp-out"), async () => uptimeHtml((await answer).uptime || []));
  });

  addBox("maint", 30, (box) => {
    box.innerHTML = `
      ${boxHead("clock", t("incidentTimelineTitle", "Incident Timeline"), t("incidentTimelineDesc", "Chronological log of recent device online/offline state changes detected during scans."))}
      <div class="nocp-out"></div>`;
    fillOut(box.querySelector(".nocp-out"), async () => eventsHtml((await answer).events || []));
  });
})();
