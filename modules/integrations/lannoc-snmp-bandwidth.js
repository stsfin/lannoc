/* Z9 Control Center — The interfaces of a switch or router over SNMP: speed, traffic and errors. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { addBox, boxHead, post, fillOut } = window.LanMapNocSuite;

  const tableHtml = (interfaces) => `<table class="nocp-table"><thead><tr><th>IF</th><th>${esc(t("colSpeed", "Speed"))}</th><th>RX / TX Mbps</th><th>${esc(t("colUtil", "Util %"))}</th><th>${esc(t("colErrors", "Errors"))}</th></tr></thead><tbody>${
    interfaces.map((f) => `<tr><td>${esc(f.name)}</td><td>${esc(f.speedMbps ?? "—")}</td><td>${esc(f.rxMbps ?? "—")} / ${esc(f.txMbps ?? "—")}</td><td>${f.utilPct != null ? `${esc(f.utilPct)}%` : "—"}</td><td>${esc(f.inErrors)}/${esc(f.outErrors)}</td></tr>`).join("")
  }</tbody></table>`;

  function draw(box) {
    box.innerHTML = `
      ${boxHead("network", t("snmpBwTitle", "SNMP Interface Bandwidth & Error Counters"), t("snmpBwDesc", "Poll IF-MIB counters on SNMP-enabled switches or routers. Poll twice to calculate live RX/TX Mbps throughput and interface errors."))}
      <div class="nocp-row">
        <input type="text" id="nocp-bw-ip" placeholder="${esc(t("switchIpPh", "Switch / Router IP"))}" style="width:150px" />
        <input type="text" id="nocp-bw-comm" value="public" placeholder="public" style="width:110px" />
        <button type="button" class="btn xs" id="nocp-bw-run">${esc(t("pollSnmpBw", "Poll Interfaces"))}</button>
      </div>
      <div id="nocp-bw-out"></div>
    `;
    const q = (sel) => box.querySelector(sel);
    q("#nocp-bw-run").onclick = () => fillOut(q("#nocp-bw-out"), async () => tableHtml((await post("/api/noc/snmp-bandwidth", {
      ip: q("#nocp-bw-ip").value.trim(), community: q("#nocp-bw-comm").value.trim() || "public",
    })).interfaces || []), q("#nocp-bw-run"));
  }

  addBox("ports", 30, draw);
})();
