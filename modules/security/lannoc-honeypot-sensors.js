/* Decoy ports on servers and probes (Audit): choose sensors and decoy ports, inspect live bound/in-use ports, and review knocks. */
(() => {
  "use strict";
  const { t, esc, ico, trMsg, authHeaders, rmmHeaders, fetchJson, postJson, onTabOpen } = window.LanMapCore;
  const ID = "v63-honeypot-card";

  let _decoys = [];

  async function render() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let c = document.getElementById(ID);
    if (!c) {
      c = document.createElement("div");
      c.id = ID;
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("shield", 15)} ${esc(t("v63HoneypotTitle", "LAN Honeypot / Canary Sensors"))}</h3>
          <span class="badge" id="v63-hp-badge"></span>
        </div>
        <div id="v63-hp-cfg" style="display:grid;gap:8px;font-size:11.5px;margin-bottom:10px"></div>
        <div id="v63-hp-msg" class="hint" style="font-size:11.5px;margin:0 0 6px"></div>
        <div style="font-weight:600;font-size:11.5px;margin:6px 0 4px">${esc(t("v63HpRecentKnocks", "Recent knocks"))}</div>
        <div id="v63-hp-out" style="font-size:11.5px"></div>`;
      grid.appendChild(c);
    }
    const badge = c.querySelector("#v63-hp-badge");
    const cfgEl = c.querySelector("#v63-hp-cfg");
    const msgEl = c.querySelector("#v63-hp-msg");
    const out = c.querySelector("#v63-hp-out");
    if (cfgEl && cfgEl.contains(document.activeElement)) return;
    try {
      const [cfgRes, r] = await Promise.all([
        fetchJson("/api/v63/honeypot/config", { headers: rmmHeaders() }).catch(() => ({ listening: false, sensor_status: {}, available_sensors: [], config: {} })),
        fetchJson("/api/v63/honeypot/events", { headers: rmmHeaders() }),
      ]);
      const cfg = (cfgRes && cfgRes.config) || {};
      const statusMap = (cfgRes && cfgRes.sensor_status) || {};
      const sensors = Array.isArray(cfgRes && cfgRes.available_sensors) ? cfgRes.available_sensors : [];
      const selectedIds = new Set(Array.isArray(cfg.sensor_ids) ? cfg.sensor_ids : []);
      _decoys = (Array.isArray(cfg.decoys) ? cfg.decoys : []).map((d) => ({
        port: Number(d.port),
        service: String(d.service || d.port),
        enabled: d.enabled === true,
      }));

      if (badge) {
        badge.className = "badge " + (cfgRes.listening ? "ok" : "");
        badge.textContent = cfgRes.listening
          ? t("v63HpListening", "Listening")
          : (cfg.enabled ? t("v63HpWaiting", "Waiting for check-in") : t("v63HpOff", "Off"));
      }

      const renderPortsHtml = () => _decoys.map((d, idx) => `
        <span style="display:inline-flex;align-items:center;gap:4px;padding:2px 7px;border-radius:6px;border:1px solid var(--border);background:var(--surface,var(--panel-2))">
          <input type="checkbox" class="v63-hp-port-chk" data-idx="${idx}" ${d.enabled ? "checked" : ""} />
          <code>:${esc(d.port)}</code> <span>${esc(d.service)}</span>
          <button type="button" class="btn xs" data-del-port="${idx}" style="padding:0 4px;min-height:18px" title="${esc(t("v24DelBtn", "Remove"))}">✕</button>
        </span>`).join("");

      const sensorRows = sensors.length
        ? sensors.map((s) => {
            const st = statusMap[s.id] || {};
            const ok = (st.bound_ports || []).map((p) => `<span class="badge ok">:${esc(p)}</span>`).join(" ");
            const warn = (st.failed_ports || []).map((f) => `<span class="badge warn" title="${esc(f.reason || "")}">${ico("alert", 11)} :${esc(f.port)}</span>`).join(" ");
            const kindLbl = s.kind === "probe" ? t("v63HpKindProbe", "Probe") : t("v63HpKindServer", "Server");
            return `<label style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
              <input type="checkbox" class="v63-hp-sensor-chk" value="${esc(s.id)}" ${selectedIds.has(s.id) ? "checked" : ""} />
              <strong>${esc(s.label)}</strong> <span class="badge">${esc(kindLbl)}</span> ${ok} ${warn}
            </label>`;
          }).join("")
        : `<div class="hint" style="margin:0">${esc(t("v63HpNoSensors", "No server-role RMM agents or network probes enrolled yet."))}</div>`;

      if (cfgEl) {
        cfgEl.innerHTML = `
          <div class="hint" style="margin:0">${esc(t("v63HpIntro", "Selected servers and probes open TCP decoy ports at their next check-in and send an alert whenever a host knocks."))}</div>
          <label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="v63-hp-en" ${cfg.enabled ? "checked" : ""} /> <strong>${esc(t("v63HpEnable", "Enable decoy ports on selected sensors"))}</strong></label>
          <label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="v63-hp-ack" ${cfg.acknowledged_risks ? "checked" : ""} /> <span>${esc(t("v63HpAck", "I understand decoy ports open TCP listeners on chosen servers/probes and will alert on any knock."))}</span></label>
          <div>
            <div style="font-weight:600;margin-bottom:4px">${esc(t("v63HpSensorsLbl", "Sensors (servers & probes)"))}</div>
            <div style="display:grid;gap:4px">${sensorRows}</div>
          </div>
          <div>
            <div style="font-weight:600;margin-bottom:4px">${esc(t("v63HpPortsLbl", "Decoy TCP ports"))}</div>
            <div id="v63-hp-ports" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">${renderPortsHtml()}</div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
              <input type="number" id="v63-hp-add-port" min="1" max="65535" placeholder="${esc(t("v63HpPortPh", "Port (e.g. 2222)"))}" style="width:120px" />
              <input type="text" id="v63-hp-add-svc" maxlength="40" placeholder="${esc(t("v63HpSvcPh", "Service (e.g. SSH)"))}" style="width:130px" />
              <button type="button" class="btn xs" id="v63-hp-add-btn">${ico("plus", 12)} ${esc(t("v63HpAddPort", "Add port"))}</button>
              <button type="button" class="btn xs primary" id="v63-hp-save">${ico("save", 12)} ${esc(t("v24SaveBtn", "Save"))}</button>
            </div>
          </div>`;

        const bindPortHandlers = () => {
          cfgEl.querySelectorAll(".v63-hp-port-chk").forEach((el) => {
            el.addEventListener("change", () => {
              const i = Number(el.dataset.idx);
              if (_decoys[i]) _decoys[i].enabled = el.checked;
            });
          });
          cfgEl.querySelectorAll("[data-del-port]").forEach((btn) => {
            btn.addEventListener("click", () => {
              const i = Number(btn.dataset.delPort);
              _decoys.splice(i, 1);
              const box = cfgEl.querySelector("#v63-hp-ports");
              if (box) { box.innerHTML = renderPortsHtml(); bindPortHandlers(); }
            });
          });
        };
        bindPortHandlers();

        cfgEl.querySelector("#v63-hp-add-btn")?.addEventListener("click", () => {
          const p = Number(cfgEl.querySelector("#v63-hp-add-port")?.value || 0);
          const svc = String(cfgEl.querySelector("#v63-hp-add-svc")?.value || "").trim() || String(p);
          if (!Number.isInteger(p) || p < 1 || p > 65535) return;
          if (_decoys.length >= 12) return;
          if (!_decoys.some((d) => d.port === p)) _decoys.push({ port: p, service: svc, enabled: true });
          const box = cfgEl.querySelector("#v63-hp-ports");
          if (box) { box.innerHTML = renderPortsHtml(); bindPortHandlers(); }
          const pIn = cfgEl.querySelector("#v63-hp-add-port");
          const sIn = cfgEl.querySelector("#v63-hp-add-svc");
          if (pIn) pIn.value = "";
          if (sIn) sIn.value = "";
        });

        cfgEl.querySelector("#v63-hp-save")?.addEventListener("click", async () => {
          if (msgEl) msgEl.textContent = "";
          const enabled = Boolean(cfgEl.querySelector("#v63-hp-en")?.checked);
          const acknowledged_risks = Boolean(cfgEl.querySelector("#v63-hp-ack")?.checked);
          const sensor_ids = [...cfgEl.querySelectorAll(".v63-hp-sensor-chk:checked")].map((el) => el.value);
          try {
            await postJson("/api/v63/honeypot/config", { enabled, acknowledged_risks, sensor_ids, decoys: _decoys }, authHeaders());
            if (msgEl) msgEl.textContent = t("v63HpSaved", "Decoy port settings saved.");
            render();
          } catch (e) {
            if (msgEl) msgEl.textContent = trMsg(e.message);
          }
        });
      }

      const sensorName = Object.fromEntries(sensors.map((s) => [s.id, s.label]));
      out.innerHTML = (r.events || []).slice(0, 8).map((e) => `
        <div style="padding:3px 0;border-top:1px solid var(--border)"><span class="hint" style="margin:0">${esc(window.LanMapI18n?.formatTs?.(e.ts) ?? e.ts)}</span>
          <code>${esc(e.src_ip)}</code>${e.matched_node ? ` <strong>${esc(e.matched_node.label)}</strong>` : ""} → ${esc(e.service || "")} :${esc(e.dst_port)}${e.sensor_id ? ` <span class="hint">(${esc(sensorName[e.sensor_id] || e.sensor_id)})</span>` : ""}</div>`).join("") || esc(t("v74DcMdmNone", "None"));
    } catch (e) { out.textContent = e.message; }
  }

  onTabOpen("tab-audit", render);
})();
