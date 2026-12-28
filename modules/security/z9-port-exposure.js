/* Z9 Control Center — A tab of the window "Enterprise Ops": the check for newly opened high-risk ports, and the packet storms that were reported. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, fetchJson, postJson, drawCard, press } = window.Z9Core;

  async function render(box, again, fresh) {
    const [storms, cfg] = await Promise.all(["/api/v60/packet-storm/events", "/api/v60/port-exposure/config"].map((url) => fetchJson(url)));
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
            <div class="hint" style="font-size:11.5px">${esc(t("portExpoStormHint", "Storm events appear only when switch counters are sent to POST /api/v60/packet-storm/evaluate; Z9 does not poll switches for them yet. Approving an isolation records it in the audit log. Z9 does not shut the port: do that on the switch."))}</div>
            ${(storms.events || []).map((e) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px"><span><b>${esc(e.device_id)}</b> (${esc(e.interface)}) · ${esc(t("portExpoRates", "Broadcast {b} pps / multicast {m} pps", { b: e.bcast_pps, m: e.mcast_pps }))} · <span class="badge">${esc(e.isolation_status === "awaiting_approval" ? t("portExpoAwaiting", "Awaiting approval") : (e.isolation_status === "approved_isolated" ? t("portExpoIsolated", "Approved (shut the port on the switch)") : e.isolation_status))}</span></span>${e.isolation_status === "awaiting_approval" ? `<button type="button" class="btn xs" data-st-app="${esc(e.id)}">${esc(t("portExpoApprove", "Approve isolation"))}</button>` : ""}</div>`).join("") || `<div class="hint">${esc(t("portExpoNone", "No packet storms detected."))}</div>`}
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
    box.querySelectorAll("[data-st-app]").forEach((b) => press(b, async () => {
      await postJson("/api/v60/packet-storm/approve", { storm_id: b.dataset.stApp });
      toast(t("portExpoApproved", "Isolation approved. Shut the port on the switch."), "ok");
      await again();
    }));
  }

  window.Z9OpsWindow.addTab("storm", () => t("portExpoTabStorm", "Packet Storm & Exposure"), render);
})();
