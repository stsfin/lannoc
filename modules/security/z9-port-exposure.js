/* Z9 Control Center — A tab of the window "Enterprise Ops": the check for newly opened high-risk ports, and packet storms on the switches. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, fetchJson, postJson, postConfirmed, drawCard, press } = window.Z9Core;

  const STATES = {
    awaiting_approval: () => t("portExpoAwaiting", "Awaiting approval"),
    approved_isolated: () => t("portExpoIsolated", "Approved (shut the port on the switch)"),
    port_off: () => t("stormPortOff", "Port is shut"),
    port_on: () => t("stormPortOn", "Port is on again"),
  };

  function stormRow(e, watch) {
    const state = e.isolation_status;
    const button = (what, text) => `<button type="button" class="btn xs" ${what}="${esc(e.id)}">${esc(text)}</button>`;
    const act = watch.can_shut && e.if_index
      ? (state === "port_off" ? button("data-st-open", t("stormOpen", "Turn the port on again")) : button("data-st-shut", t("stormShut", "Shut the port")))
      : (state === "awaiting_approval" ? button("data-st-app", t("portExpoApprove", "Approve isolation")) : "");
    return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px"><span>
      <b>${esc(e.device_id)}</b> (${esc(e.interface)}) · ${esc(new Date(e.ts).toLocaleString())} · ${esc(t("portExpoRates", "Broadcast {b} pps / multicast {m} pps", { b: e.bcast_pps, m: e.mcast_pps }))}
      · <span class="badge">${esc(STATES[state]?.() || state)}</span>${e.neighbour ? `<br>${esc(t("stormBehind", "Connected to this port: {name}", { name: e.neighbour }))}` : ""}</span>${act}</div>`;
  }

  async function render(box, again, fresh) {
    const [storms, cfg] = await Promise.all(["/api/v60/packet-storm/events", "/api/v60/port-exposure/config"].map((url) => fetchJson(url)));
    const watch = storms.watch || {};
    const peSched = Number(cfg.schedule_hours || 0);
    const peAlert = cfg.alert_on_drift !== false;
    drawCard(box, `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("zap", 14)} ${esc(t("portExpoTitle", "Packet storm detection & port-exposure drift"))}</h4>
            <div class="hint" style="font-size:11.5px">${esc(t("portExpoExposureHint", "Checks up to 256 devices from the map for open high-risk TCP ports. A device's first check saves its baseline; later checks report ports that were closed then."))}</div>
            <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
              <button type="button" class="btn primary xs" id="v60-pe-run">${esc(t("portExpoRun", "Run port-exposure drift audit"))}</button>
              <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px">
                <span class="hint">${esc(t("dnsblSchedLabel", "Auto-check:"))}</span>
                <select id="v60-pe-sched" style="width:auto;padding:2px 6px;font-size:12px">
                  <option value="0" ${peSched === 0 ? "selected" : ""}>${esc(t("dnsblSchedManual", "Manual only"))}</option>
                  <option value="1" ${peSched === 1 ? "selected" : ""}>${esc(t("dnsblSched1h", "Every 1 hour"))}</option>
                  <option value="6" ${peSched === 6 ? "selected" : ""}>${esc(t("dnsblSched6h", "Every 6 hours"))}</option>
                  <option value="12" ${peSched === 12 ? "selected" : ""}>${esc(t("dnsblSched12h", "Every 12 hours"))}</option>
                  <option value="24" ${peSched === 24 ? "selected" : ""}>${esc(t("dnsblSched24h", "Every 24 hours"))}</option>
                </select>
              </label>
              <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;cursor:pointer">
                <input id="v60-pe-alert" type="checkbox" ${peAlert ? "checked" : ""} />
                <span>${esc(t("portExpoAlert", "Alert when a new port opens"))}</span>
              </label>
            </div>
            <div id="v60-pe-out" class="hint" role="status" style="font-size:12px"></div>
            <div style="font-weight:700;font-size:12px;margin-top:6px">${esc(t("portExpoRecent", "Recent broadcast / multicast storm events"))}</div>
            <div class="hint" style="font-size:11.5px">${esc(t("stormHint", "Every 30 seconds, Z9 reads how many broadcast and multicast packets the ports of your switches receive. It asks all devices of the type Switch on the map, with the community and version of the SNMP settings."))}</div>
            <label style="display:flex;align-items:center;gap:6px;font-size:12.5px;cursor:pointer">
              <input type="checkbox" id="v60-pe-st-on" ${watch.enabled ? "checked" : ""} /> <span>${esc(t("stormWatch", "Watch the switches for storms"))}</span>
            </label>
            <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;font-size:12px">
              <label>${esc(t("stormLimit", "Packets per second that count as a storm"))}<br><input type="number" id="v60-pe-st-limit" min="10" value="${esc(watch.limit_pps)}" style="width:110px" /></label>
              <label>${esc(t("stormWrite", "SNMP community that may write"))}<br><input type="password" id="v60-pe-st-write" autocomplete="new-password" placeholder="${watch.can_shut ? "••••••••" : ""}" style="width:200px" /></label>
              <button type="button" class="btn xs" id="v60-pe-st-save">${esc(t("commonSave", "Save"))}</button>
              ${watch.can_shut ? `<button type="button" class="btn xs" id="v60-pe-st-clear">${esc(t("stormForget", "Forget the community"))}</button>` : ""}
            </div>
            <div class="hint" style="font-size:11.5px">${esc(t("stormWriteHint", "Z9 needs it only to shut a port after your approval. Without it, shut the port on the switch yourself."))}</div>
            ${watch.enabled && watch.last?.at ? `<div style="font-size:12px">${esc(t("stormRead", "Switches read: {n}, last at {time}", { n: watch.last.read, time: new Date(watch.last.at).toLocaleTimeString() }))}${watch.last.silent?.length ? ` · ${esc(t("noAnswerFrom", "No answer from: {list}", { list: watch.last.silent.slice(0, 20).join(", ") }))}` : ""}</div>` : ""}
            ${(storms.events || []).map((e) => stormRow(e, watch)).join("") || `<div class="hint">${esc(t("portExpoNone", "No packet storms detected."))}</div>`}
          </div>
    `, fresh);

    const $ = (id) => box.querySelector(`#v60-pe-${id}`);
    const out = $("out");
    const show = (r) => {
      const rows = r.results || [];
      const drifted = rows.filter((x) => x.drifted);
      const silent = rows.filter((x) => x.answered === false).map((x) => x.label);
      const head = [t("portExpoResult", "Scanned {n} hosts · drifted: {d}", { n: rows.length, d: r.drift_count || 0 })];
      if (silent.length) head.push(t("noAnswerFrom", "No answer from: {list}", { list: silent.slice(0, 20).join(", ") + (silent.length > 20 ? " …" : "") }));
      out.innerHTML = `<div>${esc(head.join(" · "))}</div>${drifted.map((x) => `<div>${esc(t("portExpoDrift", "{host}: newly open ports {ports}", { host: x.label, ports: x.unexpected_ports.join(", ") }))}</div>`).join("")}
        ${drifted.length ? `<button type="button" class="btn xs" id="v60-pe-accept" style="margin-top:6px">${esc(t("epSoftFimAcceptBtn", "Accept Baseline"))}</button>` : ""}`;
      press($("accept"), async () => {
        await postJson("/api/v60/port-exposure/run", { accept_ips: drifted.map((x) => x.ip) });
        out.textContent = t("commonSaved", "Saved");
      });
    };
    if (cfg.last_run_at) show(cfg);
    press($("run"), async () => {
      out.textContent = t("portExpoScanning", "Scanning for unexpected open ports…");
      try { show(await postJson("/api/v60/port-exposure/run", {})); } catch (e) { out.textContent = "❌ " + trMsg(e.message); }
    });
    [$("sched"), $("alert")].forEach((el) => el.addEventListener("change", async () => {
      try {
        await postJson("/api/v60/port-exposure/config", { schedule_hours: Number($("sched").value), alert_on_drift: $("alert").checked });
        toast(t("commonSaved", "Saved"), "ok");
      } catch (e) {
        toast(trMsg(e.message), "err");
        again(true);  // back to what is saved
      }
    }));
    const saveWatch = async (body) => {
      await postJson("/api/v60/packet-storm/watch", body);
      toast(t("commonSaved", "Saved"), "ok");
      await again(true);
    };
    $("st-on").addEventListener("change", (ev) => saveWatch({ enabled: ev.target.checked }).catch((e) => { toast(trMsg(e.message), "err"); again(true); }));
    press($("st-save"), () => saveWatch({ limit_pps: Number($("st-limit").value), write_community: $("st-write").value }));
    press($("st-clear"), () => saveWatch({ clear_write_community: true }));
    const setPort = async (id, on, label) => {
      if (await postConfirmed("/api/v60/packet-storm/port", { storm_id: id, on }, label)) await again(true);
    };
    box.querySelectorAll("[data-st-shut]").forEach((b) => press(b, async () => {
      const e = storms.events.find((x) => x.id === b.dataset.stShut);
      const ask = [t("stormShutAsk", "Shut port {port} of {device}? Everything behind it loses its connection.", { port: e.interface, device: e.device_id }),
        t("stormShutSelf", "If Z9 reaches the switch through this port, you can turn it on again only at the switch."),
        e.neighbour ? t("stormBehind", "Connected to this port: {name}", { name: e.neighbour }) : ""].filter(Boolean).join(" ");
      if (await window.Z9UI.confirm(ask, { danger: true })) await setPort(e.id, false, t("stormShut", "Shut the port"));
    }));
    box.querySelectorAll("[data-st-open]").forEach((b) => press(b, () => setPort(b.dataset.stOpen, true, t("stormOpen", "Turn the port on again"))));
    box.querySelectorAll("[data-st-app]").forEach((b) => press(b, async () => {
      await postJson("/api/v60/packet-storm/approve", { storm_id: b.dataset.stApp });
      toast(t("portExpoApproved", "Isolation approved. Shut the port on the switch."), "ok");
      await again();
    }));
  }

  window.Z9OpsWindow.addTab("storm", () => t("portExpoTabStorm", "Packet Storm & Exposure"), render);
})();
