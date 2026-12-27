/* Z9 Control Center — Finds addresses that two devices on the map share, and checks the DNS name of each device both ways. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { addBox, boxHead, get, fillOut } = window.LanMapNocSuite;
  const MAX_ROWS = 40;

  function resultHtml(d) {
    const shared = [
      ...(d.ipConflicts || []).map((c) => `IP ${esc(c.ip)}: ${esc(c.devices.join(", "))}`),
      ...(d.macConflicts || []).map((c) => `MAC ${esc(c.mac)}: ${esc(c.devices.join(", "))}`),
    ].join("<br>");
    const rows = (d.dnsRows || []).slice(0, MAX_ROWS);
    return `
      ${shared ? `<div class="nocp-disclaimer">${shared}</div>` : `<div class="hint">${esc(t("dhcpNoConflict", "No address is used by two devices on the map."))}</div>`}
      <table class="nocp-table"><thead><tr><th>${esc(t("colDevice", "Device"))}</th><th>IP</th><th>PTR</th><th>${esc(t("colStatus", "Status"))}</th></tr></thead><tbody>${
        rows.map((r) => `<tr><td>${esc(r.label)}</td><td>${esc(r.ip)}</td><td>${esc(r.ptr || "—")}</td><td>${r.mismatch ? `<span class="badge warn">${esc(t("dnsMismatch", "The name leads to another address"))}</span>` : (r.ptr && r.forwardIp ? `<span class="badge ok">OK</span>` : "—")}</td></tr>`).join("")
      }</tbody></table>
      ${d.dnsTotal > rows.length ? `<div class="hint">${esc(t("shownOf", "{n} of {total} shown", { n: rows.length, total: d.dnsTotal }))}</div>` : ""}`;
  }

  function draw(box) {
    box.innerHTML = `
      ${boxHead("search", t("dhcpDnsTitle", "DHCP Lease / IP Conflict & DNS Record Explorer"), t("dhcpDnsDesc", "Detect duplicate IPs or MAC collisions on the LAN and verify forward/reverse DNS (A vs PTR) records for every host."))}
      <button type="button" class="btn xs" id="nocp-dd-run">${esc(t("analyzeDhcpDnsBtn", "Analyze IP Conflicts & DNS"))}</button>
      <div id="nocp-dd-out" style="margin-top:8px"></div>
    `;
    box.querySelector("#nocp-dd-run").onclick = (ev) => fillOut(box.querySelector("#nocp-dd-out"), async () => resultHtml(await get("/api/noc/dhcp-dns")), ev.currentTarget);
  }

  addBox("diagplus", 20, draw);
})();
