/* Z9 Control Center — Asks a UPS for its battery, load and run time over NUT, SNMP, apcupsd or the APC protocol. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { addBox, boxHead, post, fillOut } = window.LanMapNocSuite;
  const PORTS = { nut: 3493, snmp: 161, apcupsd: 3551, apc_smart: 3000 };

  function answerHtml(d) {
    const min = d.estMinutes ?? (d.runtimeSec != null ? Math.round(d.runtimeSec / 60) : null);
    const load = d.outputLoadPct ?? d.loadPct;
    return `${[
      ["UPS", [d.model]],
      [t("statusLabel", "Status"), [d.status]],
      [t("batteryLabel", "Battery"), [d.chargePct != null && `${d.chargePct}%`, min != null && t("v83MinutesShort", "{n} min", { n: min })]],
      [t("loadPowerLabel", "Load / Power"), [load != null && `${load}%`, d.realPowerW != null && `${d.realPowerW} W`]],
    ].map(([k, vals]) => [k, vals.filter(Boolean).join(" · ")]).filter(([, v]) => v)
      .map(([k, v]) => `<div class="kv-row"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}<details><summary class="hint">JSON</summary><pre class="nocp-diff">${esc(JSON.stringify(d, null, 2))}</pre></details>`;
  }

  function draw(box) {
    box.innerHTML = `
      ${boxHead("plug", t("upsMonitorTitle", "UPS / Power Monitor (NUT, SNMP, apcupsd, APC Smart Protocol)"), t("upsMonitorDesc", "Query battery charge, runtime, load %, and input voltage from network-attached UPS units over NUT, SNMP, apcupsd, or APC Smart Protocol."))}
      <div class="nocp-disclaimer">⚠️ ${esc(t("apcUpsDisclaimer", "APC Smart Protocol (kirbah/apc-ups) Disclaimer: Be very careful with APC UPS commands as write/EEPROM commands may erase all configuration and render the UPS unusable. Z9 Control Center issues strictly read-only query commands."))}</div>
      <div class="nocp-row">
        <select id="nocp-ups-proto">
          <option value="nut">NUT (TCP 3493)</option>
          <option value="snmp">SNMP (UPS-MIB / APC PowerNet-MIB)</option>
          <option value="apcupsd">apcupsd NIS (TCP 3551)</option>
          <option value="apc_smart">${esc(t("optApcSmart", "APC Smart Protocol (kirbah/apc-ups, Read-Only)"))}</option>
        </select>
        <input type="text" id="nocp-ups-host" placeholder="192.168.0.x" style="width:140px" />
        <input type="number" id="nocp-ups-port" value="3493" style="width:80px" />
        <input type="text" id="nocp-ups-extra" value="ups" placeholder="ups / public" style="width:110px" />
        <button type="button" class="btn primary xs" id="nocp-ups-probe">${esc(t("probeUpsBtn", "Probe UPS"))}</button>
      </div>
      <label id="nocp-apc-confirm-wrap" style="display:none;align-items:center;gap:8px;margin-top:6px;padding:7px 10px;border:1px solid rgba(245,158,11,.55);border-radius:8px;background:rgba(245,158,11,.08);font-size:12px;cursor:pointer">
        <input type="checkbox" id="nocp-apc-confirm" />
        <span>${esc(t("apcConfirmCheck", "I understand the APC UPS protocol risks (wrong commands/EEPROM writes can brick or power-cycle a UPS) and I swear I know what I am doing."))}</span>
      </label>
      <div id="nocp-ups-out"></div>
    `;
    const q = (sel) => box.querySelector(sel);
    const proto = q("#nocp-ups-proto"), port = q("#nocp-ups-port"), extra = q("#nocp-ups-extra"), sure = q("#nocp-apc-confirm");
    const isApc = () => proto.value !== "nut";
    proto.onchange = () => {
      port.value = PORTS[proto.value];
      // The name of the UPS, or the SNMP community.
      if (["", "ups", "public"].includes(extra.value.trim())) extra.value = { nut: "ups", snmp: "public" }[proto.value] || "";
      q("#nocp-apc-confirm-wrap").style.display = isApc() ? "flex" : "none";
      if (!isApc()) sure.checked = false;
    };
    q("#nocp-ups-probe").onclick = (ev) => {
      if (isApc() && !sure.checked) {
        q("#nocp-ups-out").innerHTML = `<span style="color:var(--amber,#f59e0b)">⚠️ ${esc(t("apcConfirmRequired", "Please tick the APC confirmation checkbox above before probing an APC UPS."))}</span>`;
        return;
      }
      fillOut(q("#nocp-ups-out"), async () => answerHtml(await post("/api/noc/ups-probe", {
        protocol: proto.value, ip: q("#nocp-ups-host").value.trim(), port: Number(port.value || 3493),
        upsName: extra.value.trim(), community: extra.value.trim() || "public",
      })), ev.currentTarget);
    };
  }

  addBox("infra", 10, draw);
})();
