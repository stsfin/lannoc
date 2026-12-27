/* Z9 Control Center — Routers, modems and smart home devices that are asked over the interface of their maker: once, or every 15 minutes. */
(() => {
  "use strict";

  const { t, esc, press, askDelete, errorText } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post, fillOut } = window.LanMapNocSuite;
  const CONFIGS = "/api/noc/vendor-configs";
  const PORTS = { zte_goform: 80, huawei: 80, tplink_smarthome: 9999, tplink_cloud: 443, tplink_c6u: 80, netgear_soap: 5000, linksys_jnap: 80, fortinet: 443, homekit_hap: 51827 };

  let drawSaved = () => {};  // the box of the saved ones, drawn again after a change in the form

  function draw(box) {
    box.innerHTML = `
      ${boxHead("plug", t("vendorsTitle", "Router, Cellular Modem & IoT Vendor APIs"), t("homekitNote", "Note: Apple HMHomeManager is iOS/macOS-only; Z9 Control Center probes HomeKit Accessory Protocol (HAP) directly over IP/TCP."))}
      <div class="nocp-row">
        <select id="nocp-vnd-type">
          <option value="zte_goform">${esc(t("optVndZte", "ZTE LTE/5G Modem (Goform / MF286 / CPE)"))}</option>
          <option value="huawei">${esc(t("optVndHuawei", "Huawei Router / HiLink XML API"))}</option>
          <option value="tplink_smarthome">${esc(t("optVndTplinkLocal", "TP-Link SmartHome (Local TCP :9999)"))}</option>
          <option value="tplink_cloud">TP-Link Cloud (Kasa)</option>
          <option value="tplink_c6u">TP-Link Archer C6U</option>
          <option value="netgear_soap">${esc(t("optVndNetgear", "Netgear Router (SOAP :5000)"))}</option>
          <option value="linksys_jnap">Linksys Smart Wi-Fi (JNAP)</option>
          <option value="fortinet">Fortinet FortiGate (FortiOS REST API)</option>
          <option value="homekit_hap">${esc(t("optVndHomekit", "Apple HomeKit Accessory (HAP / IP)"))}</option>
        </select>
        <input type="text" id="nocp-vnd-host" placeholder="192.168.0.1" style="width:140px" />
        <input type="number" id="nocp-vnd-port" placeholder="${esc(t("portPh", "Port"))}" style="width:80px" />
      </div>
      <div class="nocp-row">
        <input type="text" id="nocp-vnd-user" autocomplete="off" placeholder="${esc(t("usernameOptionalPh", "Username / Email (optional)"))}" style="width:180px" />
        <input type="password" id="nocp-vnd-pass" autocomplete="new-password" placeholder="${esc(t("passwordOrTokenPh", "Password / API Token"))}" style="width:180px" />
        <button type="button" class="btn primary xs" id="nocp-vnd-run">${esc(t("probeVendorBtn", "Query Device"))}</button>
        <button type="button" class="btn xs" id="nocp-vnd-save">${esc(t("saveIntegrationBtn", "Save for Auto-Poll"))}</button>
        <button type="button" class="btn xs" id="nocp-vnd-poll">${esc(t("pollAllSavedBtn", "Poll All Saved"))}</button>
      </div>
      <div id="nocp-vnd-out"></div>
    `;
    const q = (sel) => box.querySelector(sel);
    const type = q("#nocp-vnd-type"), host = q("#nocp-vnd-host"), pass = q("#nocp-vnd-pass"), out = q("#nocp-vnd-out");
    type.onchange = () => { q("#nocp-vnd-port").value = PORTS[type.value]; };
    type.onchange();
    const form = () => ({
      vendor: type.value, host: host.value.trim(), port: Number(q("#nocp-vnd-port").value || 0),
      username: q("#nocp-vnd-user").value.trim(), password: pass.value, apiToken: pass.value,
    });
    q("#nocp-vnd-run").onclick = (ev) => fillOut(out, async () => {
      const d = await post("/api/noc/vendor-probe", form());
      return `${d.onlyReachable ? `<div class="hint">${esc(t("vndOnlyReachable", "The router answers, but Z9 cannot read this model's data."))}</div>` : ""}<pre class="nocp-diff">${esc(JSON.stringify(d, null, 2))}</pre>`;
    }, ev.currentTarget);
    q("#nocp-vnd-save").onclick = (ev) => fillOut(out, async () => {
      if (type.value !== "tplink_cloud" && !host.value.trim()) throw new Error(t("hwErrHost", "Enter the device's host name or IP address."));
      await post(CONFIGS, { action: "add", config: form() });
      pass.value = "";
      drawSaved();
    }, ev.currentTarget);
    q("#nocp-vnd-poll").onclick = (ev) => fillOut(out, async () => {
      await post("/api/noc/vendor-poll");
      drawSaved();  // the answers are in the list below
    }, ev.currentTarget);
  }

  const stateHtml = (lv) => (lv ? `<span class="badge ${lv.ok ? "ok" : "warn"}">${lv.ok ? "OK" : esc(errorText(lv))}</span> <span class="hint">${esc(window.LanMapI18n.formatTs(lv.polledAt))}</span>` : "—");

  async function drawList(box) {
    drawSaved = () => drawList(box);
    const title = boxHead("radio", t("savedIntegrationsTitle", "Saved Integrations & Live Polled State"));
    if (!box.innerHTML) box.innerHTML = title + `<div>${loadingText()}</div>`;
    let saved, live;
    try {
      [saved, live] = await Promise.all([get(CONFIGS), get("/api/noc/vendor-live")]);
    } catch (e) { box.innerHTML = title + `<div>${redText(e.message)}</div>`; return; }
    const cfgs = saved.configs || [], items = live.items || [];
    const own = cfgs.map((c, i) => `<tr><td><b>${esc(c.vendor)}</b></td><td>${esc(c.host)}</td><td>${stateHtml(items.find((x) => x.id === c.id))}</td><td><button type="button" class="btn xs nocp-vc-del" data-idx="${i}" title="${esc(t("deleteBtn", "Delete"))}">✕</button></td></tr>`);
    const other = items.filter((x) => !cfgs.some((c) => c.id === x.id)).map((x) => `<tr><td><b>${esc(x.name)}</b></td><td>${esc(x.host)}</td><td>${stateHtml(x)}</td><td></td></tr>`);
    box.innerHTML = `${title}<div id="nocp-vnd-saved"><div class="hint" style="margin-bottom:6px">${esc(t("vndEvery", "Z9 asks these every 15 minutes."))}</div>${own.length + other.length
      ? `<table class="nocp-table"><tbody>${[...own, ...other].join("")}</tbody></table>`
      : `<span class="hint">${esc(t("noSavedIntegrations", "No saved vendor integrations yet."))}</span>`}</div>`;
    box.querySelectorAll(".nocp-vc-del").forEach((b) => press(b, async () => {
      const c = cfgs[Number(b.dataset.idx)];
      if (!(await askDelete(`${c.vendor} ${c.host}`.trim()))) return;
      await post(CONFIGS, { action: "delete", id: c.id });
      await drawList(box);
    }));
  }

  addBox("vendors", 10, draw);
  addBox("vendors", 20, drawList);
})();
