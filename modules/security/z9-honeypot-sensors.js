/* Decoy ports on servers and probes (Audit): choose sensors and decoy ports, inspect live bound/in-use ports, and review knocks. */
(() => {
  "use strict";
  const { t, esc, ico, toast, rmmHeaders, fetchJson, postJson, serverText, moreRows, statsCard, keepCard, drawCard, loadOrSay, press } = window.Z9Core;
  const MAX_PORTS = 12, MAX_KNOCKS = 8;

  let ports = null;  // the list while it is being changed and not saved yet

  async function render(fresh) {
    const card = statsCard("audit-grid", "v63-honeypot-card");
    if (!card) return;
    const title = `${ico("shield", 15)} ${esc(t("honeypotTitle", "LAN Honeypot / Canary Sensors"))}`;
    const res = await loadOrSay(card, title, "/api/v63/honeypot/config", render, rmmHeaders());
    if (!res) return;
    const knocks = await fetchJson("/api/v63/honeypot/events", { headers: rmmHeaders() }).catch((e) => ({ fault: e.message }));
    const { config: cfg, sensor_status: status, available_sensors: sensors } = res;
    if (fresh === true) ports = null;
    const list = ports || cfg.decoys.map((d) => ({ port: Number(d.port), service: String(d.service || d.port), enabled: d.enabled === true }));

    const sensorRow = (s) => {
      const st = status[s.id] || {};
      return `<label style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
        <input type="checkbox" class="v63-hp-sensor-chk" data-id="${esc(s.id)}" value="${esc(s.id)}" ${cfg.sensor_ids.includes(s.id) ? "checked" : ""} />
        <strong>${esc(s.label)}</strong> <span class="badge">${esc(s.kind === "probe" ? t("honeypotKindProbe", "Probe") : t("honeypotKindServer", "Server"))}</span>
        ${(st.bound_ports || []).map((p) => `<span class="badge ok">:${esc(p)}</span>`).join(" ")}
        ${(st.failed_ports || []).map((f) => `<span class="badge warn" title="${esc(`${t("hpPortBusy", "Another program uses this port.")} ${f.reason || ""}`)}">${ico("alert", 11)} :${esc(f.port)}</span>`).join(" ")}
        ${st.firewall_closed ? `<span class="hint" style="margin:0;flex-basis:100%">${ico("alert", 11)} ${esc(t("hpFirewall", "Windows Firewall may block these ports, because Z9 is not allowed to change this server. Allow them in the firewall yourself."))}</span>` : ""}
      </label>`;
    };
    const portRows = () => list.map((d, i) => `
      <span style="display:inline-flex;align-items:center;gap:4px;padding:2px 7px;border-radius:6px;border:1px solid var(--border);background:var(--panel2)">
        <input type="checkbox" class="v63-hp-port-chk" data-idx="${i}" aria-label="${esc(d.service)} :${d.port}" ${d.enabled ? "checked" : ""} />
        <code>:${d.port}</code> <span>${esc(d.service)}</span>
        <button type="button" class="btn xs" data-del-port="${i}" style="padding:0 4px;min-height:18px" title="${esc(t("commonDelBtn", "Remove"))}" aria-label="${esc(t("commonDelBtn", "Remove"))} :${d.port}">✕</button>
      </span>`).join("");
    const sensorName = Object.fromEntries(sensors.map((s) => [s.id, s.label]));
    const events = knocks.events || [];

    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <span class="badge ${res.listening ? "ok" : ""}" id="v63-hp-badge">${esc(res.listening ? t("honeypotListening", "Listening") : cfg.enabled ? t("honeypotWaiting", "Waiting for check-in") : t("honeypotOff", "Off"))}</span>
      </div>
      <div id="v63-hp-cfg" style="display:grid;gap:8px;font-size:11.5px;margin-bottom:10px">
        <div class="hint" style="margin:0">${esc(t("honeypotIntro", "Selected servers and probes open TCP decoy ports at their next check-in and send an alert whenever a host knocks."))}</div>
        <label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="v63-hp-en" ${cfg.enabled ? "checked" : ""} /> <strong>${esc(t("honeypotEnable", "Enable decoy ports on selected sensors"))}</strong></label>
        <label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="v63-hp-ack" ${cfg.acknowledged_risks ? "checked" : ""} /> <span>${esc(t("honeypotAck", "I understand decoy ports open TCP listeners on chosen servers/probes and will alert on any knock."))}</span></label>
        <div>
          <div style="font-weight:600;margin-bottom:4px">${esc(t("honeypotLbl", "Sensors (servers & probes)"))}</div>
          <div style="display:grid;gap:4px">${sensors.map(sensorRow).join("") || `<div class="hint" style="margin:0">${esc(t("honeypotNoSensors", "No server-role RMM agents or network probes enrolled yet."))}</div>`}</div>
        </div>
        <div>
          <div style="font-weight:600;margin-bottom:4px">${esc(t("honeypotPortsLbl", "Decoy TCP ports"))}</div>
          <div id="v63-hp-ports" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px"></div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
            <input type="number" id="v63-hp-add-port" min="1" max="65535" placeholder="${esc(t("honeypotPortPh", "Port (e.g. 2222)"))}" aria-label="${esc(t("honeypotPortPh", "Port (e.g. 2222)"))}" style="width:120px" />
            <input type="text" id="v63-hp-add-svc" maxlength="40" placeholder="${esc(t("honeypotSvcPh", "Service (e.g. SSH)"))}" aria-label="${esc(t("honeypotSvcPh", "Service (e.g. SSH)"))}" style="width:130px" />
            <button type="button" class="btn xs" id="v63-hp-add-btn">${ico("plus", 12)} ${esc(t("honeypotAddPort", "Add port"))}</button>
            <button type="button" class="btn xs primary" id="v63-hp-save">${ico("save", 12)} ${esc(t("commonSave", "Save"))}</button>
          </div>
        </div>
      </div>
      <div style="font-weight:600;font-size:11.5px;margin:6px 0 4px">${esc(t("honeypotRecentKnocks", "Recent knocks"))}</div>
      <div id="v63-hp-out" style="font-size:11.5px">${knocks.fault ? `⚠️ ${esc(knocks.fault)}` : events.slice(0, MAX_KNOCKS).map((e) => `
        <div style="padding:3px 0;border-top:1px solid var(--border)"><span class="hint" style="margin:0">${esc(window.Z9I18n.formatTs(e.ts))}</span>
          <code>${esc(e.src_ip)}</code>${e.matched_node ? ` <strong>${esc(e.matched_node.label)}</strong>` : ""} → ${esc(e.service || "")} :${esc(e.dst_port)}${e.sensor_id ? ` <span class="hint">(${esc(sensorName[e.sensor_id] || e.sensor_id)})</span>` : ""}</div>`).join("") + moreRows(events.length, MAX_KNOCKS) || esc(t("commonDcMdmNone", "None"))}</div>
    `, fresh);

    const $ = (id) => card.querySelector(`#v63-hp-${id}`);
    const drawPorts = () => {
      $("ports").innerHTML = portRows();
      $("ports").querySelectorAll(".v63-hp-port-chk").forEach((el) => el.addEventListener("change", () => { ports = list; list[Number(el.dataset.idx)].enabled = el.checked; }));
      $("ports").querySelectorAll("[data-del-port]").forEach((b) => b.addEventListener("click", () => { ports = list; list.splice(Number(b.dataset.delPort), 1); drawPorts(); }));
    };
    drawPorts();
    $("add-btn").addEventListener("click", () => {
      const port = Number($("add-port").value);
      if (list.length >= MAX_PORTS) { toast(serverText("honeypotErrFull", "At most {n} can be saved. Delete one first.", { n: MAX_PORTS }), "err"); return; }
      if (!Number.isInteger(port) || port < 1 || port > 65535 || list.some((d) => d.port === port)) {
        toast(t("hpErrPort", "Enter a port from 1 to 65535 that is not on the list yet."), "err");
        return;
      }
      ports = list;
      list.push({ port, service: $("add-svc").value.trim() || String(port), enabled: true });
      $("add-port").value = $("add-svc").value = "";
      drawPorts();
    });
    press($("save"), async () => {
      await postJson("/api/v63/honeypot/config", {
        enabled: $("en").checked, acknowledged_risks: $("ack").checked, decoys: list,
        sensor_ids: [...card.querySelectorAll(".v63-hp-sensor-chk:checked")].map((el) => el.value),
      });
      toast(t("honeypotSaved", "Decoy port settings saved."), "ok");
      await render(true);
    });
  }

  keepCard(render, "tab-audit");
})();
