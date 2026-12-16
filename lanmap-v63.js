/* LAN NOC Phase 20.16–20.28 UI Module (lanmap-v63.js)
 * Covers:
 *   20.16 RMM Session Replay & Audit Playback
 *   20.17 Golden Device Templates & Config Drift Auto-Remediation
 *   20.18 Cloud & Proxmox Idle VM / Container FinOps Radar
 *   20.19 Interactive Rack Thermal & PDU Power-Budget Heatmap
 *   20.20 Zero-Trust WireGuard & Tailscale Mesh Overlay Map
 *   20.21 Custom Drag-and-Drop Dashboard Builder
 *   20.22 Root-Cause Alert Grouping, Flapping Suppression & On-Call Escalation
 *   20.23 Interactive Admin Spotlight Tour & Instant Demo Sandbox Switcher
 *   20.25 Manual RMM Endpoint & Topology Device Merge / Deduplication
 *   20.27 Local-vs-Server Remote Exec Config Mismatch Banner
 *   20.28 MSP Command Dashboard Expansion (SLA, Contracts, Sparkline, Triage, PDF)
 */
(function () {
  if (window.__lanmapV63Loaded) return;
  window.__lanmapV63Loaded = true;

  const esc = (s) => (window.LanMapCore ? window.LanMapCore.esc(s) : String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])));
  const t = (k, fb) => (window.LanMapCore ? window.LanMapCore.t(k, fb) : (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb));
  const ico = (name, size = 14) => (window.LanMapIcons?.svg ? window.LanMapIcons.svg(name, size) : "");
  const toast = (msg) => window.LanMapUI?.toast?.(msg, { type: "info" }) || console.log("[v63]", msg);

  function authHeaders() {
    const h = { "Content-Type": "application/json" };
    const tok = window.LanMapAuth?.getToken?.() || localStorage.getItem("lanmap_admin_token") || "";
    if (tok) h["X-LanMap-Admin-Token"] = tok;
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const j = await r.json().catch(() => ({}));
    if (!r.ok && !j.ok) throw new Error(j.error || `HTTP ${r.status}`);
    return j;
  }

  // ── 20.17, 20.18, 20.22 Audit Cards (with Relies-On Links) ────────────────
  function renderAuditV63Cards() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;

    // 20.17 Golden Device Templates & Config Drift
    if (!document.getElementById("v63-golden-card")) {
      const c = document.createElement("div");
      c.id = "v63-golden-card";
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("shield", 15)} ${esc(t("v63GoldenTitle", "Golden Device Templates & Config Drift"))}</h3>
          <div style="display:flex;gap:6px">
            <button type="button" class="btn xs primary" id="v63-gtpl-add">${esc(t("v63GoldenSaveBtn", "+ Save Template"))}</button>
            <button type="button" class="btn xs" id="v63-gtpl-eval">${esc(t("v63GoldenCheckBtn", "Check Drift"))}</button>
          </div>
        </div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
          Links: <a href="#settings-rmm" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">MSP &amp; RMM ↗</a>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
          <input id="v63-gtpl-name" type="text" placeholder="Template Name (e.g. Corp Windows Standard)" style="flex:1;min-width:160px" />
          <label class="check-row" style="font-size:11.5px"><input type="checkbox" id="v63-gtpl-bl" checked /> BitLocker</label>
          <label class="check-row" style="font-size:11.5px"><input type="checkbox" id="v63-gtpl-usb" /> Block USB</label>
        </div>
        <div id="v63-gtpl-out" class="hint" style="font-size:11.5px">Save a desired endpoint baseline and check or auto-remediate fleet drift.</div>
      `;
      grid.appendChild(c);
      let lastTplId = "";
      c.querySelector("#v63-gtpl-add")?.addEventListener("click", async () => {
        try {
          const name = c.querySelector("#v63-gtpl-name")?.value?.trim() || "Standard Fleet Baseline";
          const r = await fetchJson("/api/v63/golden-templates/save", {
            method: "POST", headers: authHeaders(),
            body: JSON.stringify({ name, bitlocker_required: !!c.querySelector("#v63-gtpl-bl")?.checked, usb_storage_blocked: !!c.querySelector("#v63-gtpl-usb")?.checked }),
          });
          lastTplId = r.template?.id || "";
          c.querySelector("#v63-gtpl-out").innerHTML = `Saved template <strong>${esc(r.template?.name)}</strong> (<code>${esc(lastTplId)}</code>).`;
          toast("Golden template saved");
        } catch (e) { toast(e.message); }
      });
      c.querySelector("#v63-gtpl-eval")?.addEventListener("click", async () => {
        try {
          if (!lastTplId) {
            const ls = await fetchJson("/api/v63/golden-templates");
            lastTplId = ls.templates?.[0]?.id || "";
          }
          if (!lastTplId) { c.querySelector("#v63-gtpl-out").textContent = "Create a Golden Template first."; return; }
          const r = await fetchJson(`/api/v63/golden-templates/drift?id=${encodeURIComponent(lastTplId)}`);
          c.querySelector("#v63-gtpl-out").innerHTML = `<strong>${esc(r.template_name)}</strong>: ${r.compliant_count}/${r.total_checked} compliant (${r.compliance_pct}%). ${r.total_checked > r.compliant_count ? `<button type="button" class="btn xs primary" id="v63-gtpl-rem" style="margin-left:6px">Auto-Remediate Drift</button>` : ""}`;
          c.querySelector("#v63-gtpl-rem")?.addEventListener("click", async () => {
            const rem = await fetchJson("/api/v63/golden-templates/remediate", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: lastTplId }) });
            toast(`Queued drift remediation on ${rem.queued_count} endpoint(s)`);
          });
        } catch (e) { c.querySelector("#v63-gtpl-out").textContent = e.message; }
      });
    }

    // 20.18 Cloud & Proxmox Idle VM / Container FinOps Radar
    if (!document.getElementById("v63-finops-card")) {
      const c = document.createElement("div");
      c.id = "v63-finops-card";
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("zap", 15)} ${esc(t("v63FinopsTitle", "Cloud & Proxmox Idle VM FinOps Radar"))}</h3>
          <button type="button" class="btn xs primary" id="v63-finops-scan">${esc(t("v63FinopsScanBtn", "Scan Idle Resources"))}</button>
        </div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
          Links: <a href="#settings-servers" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">Servers &amp; Cloud ↗</a>
        </div>
        <div id="v63-finops-out" class="hint" style="font-size:11.5px">Detect idle VMs (&lt;2% CPU), stopped containers, and orphaned disks with estimated monthly savings.</div>
      `;
      grid.appendChild(c);
      c.querySelector("#v63-finops-scan")?.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v63/finops/radar?cpu_pct=2&days=14");
          c.querySelector("#v63-finops-out").innerHTML = r.finding_count
            ? `<strong>${r.finding_count}</strong> idle resource(s) · Est. savings: <strong>&euro;${r.est_monthly_savings_eur}/mo</strong> (&euro;${r.est_annual_savings_eur}/yr)` +
              `<div style="margin-top:6px;display:flex;flex-direction:column;gap:4px">${r.findings.slice(0, 6).map((f) => `<div style="font-size:11px"><span class="badge">${esc(f.provider)}</span> <strong>${esc(f.name)}</strong> — ${esc(f.reason)} (&euro;${f.est_monthly_eur}/mo)</div>`).join("")}</div>`
            : "No idle VMs, stopped containers, or orphaned disks detected.";
        } catch (e) { c.querySelector("#v63-finops-out").textContent = e.message; }
      });
    }

    // 20.22 Root-Cause Alert Grouping, Flapping Suppression & On-Call Escalation
    if (!document.getElementById("v63-corr-card")) {
      const c = document.createElement("div");
      c.id = "v63-corr-card";
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("activity", 15)} ${esc(t("v63CorrTitle", "Root-Cause Alert Grouping & Flapping Suppression"))}</h3>
          <button type="button" class="btn xs primary" id="v63-corr-run">${esc(t("v63CorrEvalBtn", "Evaluate Correlation"))}</button>
        </div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
          Links: <a href="#settings-backups" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">Alerts &amp; Webhooks ↗</a>
        </div>
        <div id="v63-corr-out" class="hint" style="font-size:11.5px">Automatically mutes downstream offline alerts when an upstream switch/router fails and dampens flapping hosts.</div>
      `;
      grid.appendChild(c);
      c.querySelector("#v63-corr-run")?.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v63/alert-correlation/evaluate");
          c.querySelector("#v63-corr-out").innerHTML = `Root alerts: <strong>${r.root_alert_count}</strong> · Muted downstream: <strong>${r.muted_downstream_count}</strong> · Flapping damped: <strong>${r.flapping_suppressed_count}</strong>` +
            (r.escalation_chain?.length ? `<div style="margin-top:4px;font-size:11px">Escalation: ${r.escalation_chain.map((e) => `T${e.tier} (${e.delay_min}m → ${esc(e.channel)})`).join(" · ")}</div>` : "");
        } catch (e) { c.querySelector("#v63-corr-out").textContent = e.message; }
      });
    }

    // 20.30 Probes & Server RMM Agents as Lightweight LAN Honeypot / Canary Sensors (Admin Opt-In)
    if (!document.getElementById("v63-honeypot-card")) {
      const c = document.createElement("div");
      c.id = "v63-honeypot-card";
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("shield", 15)} ${esc(t("v63HoneypotTitle", "LAN Honeypot / Canary Sensors"))} <span class="badge">${esc(t("v63AdminOptIn", "Admin Opt-In"))}</span></h3>
          <div style="display:flex;gap:6px;align-items:center">
            <label class="check-row" style="font-size:11.5px"><input type="checkbox" id="v63-hp-en" /> ${esc(t("v63HpEnableLbl", "Enable Decoys (Off by default)"))}</label>
            <button type="button" class="btn xs primary" id="v63-hp-save">${esc(t("save", "Save"))}</button>
          </div>
        </div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
          Links: <a href="#settings-rmm" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">MSP &amp; RMM ↗</a>
          <a href="#settings-security" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">Security &amp; API ↗</a>
        </div>
        <div style="padding:8px 10px;margin-bottom:8px;border-radius:8px;border:1px solid rgba(245,158,11,0.45);background:rgba(245,158,11,0.08);font-size:11.5px;line-height:1.45">
          <strong style="color:#f59e0b">Warnings &amp; Caveats (Admin Opt-In Only):</strong>
          <ul style="margin:4px 0 6px 16px;padding:0">
            <li><strong>False Positives:</strong> Authorized vulnerability scanners (Nmap, Nessus, OpenVAS, LAN NOC port scans) will trigger critical alerts unless allowlisted.</li>
            <li><strong>Port Conflicts:</strong> Decoy listeners (:2222 SSH, :2323 Telnet, :8088 Admin Trap) must not overlap real services on the selected Probe/Server Agent.</li>
            <li><strong>Isolation Risk:</strong> Keep switch port isolation <em>Approval-Gated</em> so a scanner or admin workstation is never automatically cut off.</li>
            <li><strong>Servers &amp; Dedicated Probes ONLY:</strong> Strictly blocked on Workstations (enforced server-side); deploy only on explicitly chosen Server RMM Agents or dedicated Probes.</li>
            <li><strong>Low-Interaction Only:</strong> Decoys only log connection probes and never emulate a full OS.</li>
          </ul>
          <label class="check-row" style="font-size:11.5px"><input type="checkbox" id="v63-hp-ack" /> <span>I am a LAN NOC Admin and understand the false-positive, port-conflict, and isolation caveats above.</span></label>
        </div>
        <div id="v63-hp-out" class="hint" style="font-size:11.5px">Loading honeypot sensor telemetry...</div>
      `;
      grid.appendChild(c);
      const loadHp = async () => {
        try {
          const [cfgR, evR] = await Promise.all([fetchJson("/api/v63/honeypot/config"), fetchJson("/api/v63/honeypot/events")]);
          const en = c.querySelector("#v63-hp-en");
          const ack = c.querySelector("#v63-hp-ack");
          if (en) en.checked = Boolean(cfgR.config?.enabled);
          if (ack) ack.checked = Boolean(cfgR.config?.acknowledged_risks);
          const evs = evR.events || [];
          c.querySelector("#v63-hp-out").innerHTML = evs.length
            ? evs.slice(0, 5).map((e) => `<div style="font-size:11px;padding:3px 0;border-bottom:1px solid var(--border)"><span class="badge err">CANARY HIT</span> <code>${esc(e.src_ip)}</code> → <strong>${esc(e.service)}</strong> (:${e.dst_port}) ${e.matched_node ? `· Node: ${esc(e.matched_node.label)}` : ""}</div>`).join("")
            : "No unauthorized canary probes detected.";
        } catch (e) { c.querySelector("#v63-hp-out").textContent = e.message; }
      };
      c.querySelector("#v63-hp-save")?.addEventListener("click", async () => {
        const enabled = Boolean(c.querySelector("#v63-hp-en")?.checked);
        const ack = Boolean(c.querySelector("#v63-hp-ack")?.checked);
        if (enabled && !ack) {
          toast("Please check the Admin warnings & caveats acknowledgment before enabling Honeypot sensors.");
          return;
        }
        try {
          await fetchJson("/api/v63/honeypot/config", { method: "POST", headers: authHeaders(), body: JSON.stringify({ enabled, acknowledged_risks: ack }) });
          toast("Honeypot sensor policy saved");
          loadHp();
        } catch (e) { toast(e.message); }
      });
      loadHp();
    }
  }

  // ── 20.19 Rack Thermal & PDU Power-Budget Heatmap Bar (Rack tab) ──────────
  function renderRackThermalBar() {
    const view = document.getElementById("rack-view");
    if (!view || document.getElementById("v63-rack-thermal")) return;
    const bar = document.createElement("div");
    bar.id = "v63-rack-thermal";
    bar.className = "rack-card";
    bar.style.cssText = "margin-bottom:12px;padding:12px 16px";
    bar.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("zap", 15)} ${esc(t("v70RackPowerTitle", "Rack Power, PDU Load & Heat"))}</h3>
        <button type="button" class="btn xs primary" id="v63-rack-refresh">${esc(t("v70RackRefresh", "Recalculate"))}</button>
      </div>
      <div id="v63-rack-out" class="hint" style="font-size:11.5px">${esc(t("v70RackPowerHint", "Load per rack and per PDU feed, from the devices mounted in the Rack Elevation Designer. Temperatures appear only for devices with a measured value."))}</div>
    `;
    const subtabs = view.querySelector(".v24-rack-subtabs, #v24-rack-subtabs");
    if (subtabs && subtabs.parentNode === view) subtabs.insertAdjacentElement("afterend", bar);
    else view.prepend(bar);
    const load = async () => {
      try {
        const r = await fetchJson("/api/v63/rack/thermal-power");
        const rks = r.racks || [];
        bar.querySelector("#v63-rack-out").innerHTML = rks.map((rk) => {
          const cls = rk.overload_status === "critical" ? "err" : rk.overload_status === "warn" ? "warn" : "ok";
          return `<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:4px">
            <strong>${esc(rk.name)}</strong>
            <span class="badge ${cls}">${rk.total_watts}W / ${rk.budget_watts}W (${rk.load_pct}%)</span>
            <span class="badge">${rk.total_amps}A / ${rk.circuit_amps}A @ ${rk.voltage}V</span>
            ${["pdu-a", "pdu-b"].map((f) => { const fd = (rk.feeds || {})[f]; if (!fd || (!fd.watts && f === "pdu-b")) return ""; const fc = fd.load_pct >= 95 ? "err" : fd.load_pct >= 80 ? "warn" : ""; return `<span class="badge ${fc}" title="${esc(t("v70RackFeedTip", "Each PDU is assumed to be on its own circuit of the size above. Dual-PSU devices count half on each feed."))}">${f === "pdu-a" ? "PDU-A" : "PDU-B"}: ${fd.amps}A (${fd.load_pct}%)</span>`; }).join("")}
            <span class="badge" title="${esc(t("v70RackHeatTip", "Heat the rack gives off: every watt of power becomes 3.412 BTU/h of heat."))}">${esc(t("v70RackHeat", "Heat"))}: ${Number(rk.heat_btu_h || 0).toLocaleString()} BTU/h</span>
            ${rk.max_temp_c != null ? `<span class="badge ${rk.max_temp_c >= 48 ? "err" : rk.max_temp_c >= 38 ? "warn" : ""}">${esc(t("v70RackMaxTemp", "Highest measured"))}: ${rk.max_temp_c}°C</span>` : `<span class="hint" style="font-size:11px" title="${esc(t("v70RackNoTempTip", "Add inlet_temp_c / exhaust_temp_c to a device's metadata on the map (for example from SNMP or Home Assistant) to show temperatures here."))}">${esc(t("v70RackNoTemp", "No temperature sensors"))}</span>`}
            <span class="hint" style="font-size:11px">${rk.slots?.length || 0} ${esc(t("v63RackDevCount", "rack device(s)"))}</span>
          </div>`;
        }).join("") || esc(t("v63RackNone", "No rack devices found."));
      } catch (e) { bar.querySelector("#v63-rack-out").textContent = e.message; }
    };
    bar.querySelector("#v63-rack-refresh")?.addEventListener("click", load);
    window.addEventListener("lanmap:racks-saved", load);
    load();
  }

  // ── 20.20 WireGuard & Tailscale Mesh Overlay + 20.23 Spotlight Tour ───────
  function mountMapV63Controls() {
    const toolbar = document.querySelector(".toolbar-right") || document.querySelector(".top-actions");
    if (!toolbar) return;

    if (!document.getElementById("v63-btn-mesh")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v63-btn-mesh";
      btn.className = "btn xs";
      btn.title = "WireGuard & Tailscale Mesh Overlay";
      btn.innerHTML = `${ico("shield", 13)} Mesh`;
      toolbar.prepend(btn);
      btn.addEventListener("click", openMeshOverlayModal);
    }

    if (!document.getElementById("v63-btn-tour")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v63-btn-tour";
      btn.className = "btn xs";
      btn.title = "Interactive Spotlight Tour & Demo Sandbox Switcher";
      btn.innerHTML = `${ico("compass", 13)} Tour`;
      toolbar.prepend(btn);
      btn.addEventListener("click", openSpotlightTourModal);
    }
  }

  async function openMeshOverlayModal() {
    const wrap = document.createElement("div");
    wrap.style.cssText = "min-width:340px;max-width:560px";
    wrap.innerHTML = `
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
        <input id="v63-m-lbl" placeholder="Peer Label (e.g. Branch-WG)" style="flex:1;min-width:120px" />
        <input id="v63-m-ip" placeholder="100.64.0.10 or 10.8.0.2" style="width:140px;font-family:monospace" />
        <select id="v63-m-type" class="btn xs"><option value="wireguard">WireGuard</option><option value="tailscale">Tailscale</option></select>
        <button type="button" class="btn xs primary" id="v63-m-add">Add Peer</button>
      </div>
      <div id="v63-m-list" class="hint" style="font-size:12px">Loading encrypted mesh peers...</div>
    `;
    window.LanMapUI?.openModal?.({ title: "WireGuard & Tailscale Mesh Overlay", content: wrap });
    const refresh = async () => {
      try {
        const r = await fetchJson("/api/v63/mesh/overlay");
        wrap.querySelector("#v63-m-list").innerHTML = (r.peers || []).length
          ? r.peers.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 0;border-bottom:1px solid var(--border)">
              <span><span class="badge">${esc(p.mesh_type)}</span> <strong>${esc(p.label)}</strong> <code>${esc(p.mesh_ip)}</code></span>
              ${p.auto ? `<span class="hint">Auto</span>` : `<button type="button" class="btn xs" data-del="${esc(p.id)}">Remove</button>`}
            </div>`).join("") + `<div class="hint" style="margin-top:6px">Active encrypted mesh tunnels: <strong>${(r.tunnels || []).length}</strong></div>`
          : "No WireGuard or Tailscale peers discovered yet. Add a peer above or enroll a 100.64.0.0/10 node.";
        wrap.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v63/mesh/peer/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.del }) });
          refresh();
        }));
      } catch (e) { wrap.querySelector("#v63-m-list").textContent = e.message; }
    };
    wrap.querySelector("#v63-m-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v63/mesh/peer/save", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({ label: wrap.querySelector("#v63-m-lbl")?.value, mesh_ip: wrap.querySelector("#v63-m-ip")?.value, mesh_type: wrap.querySelector("#v63-m-type")?.value }),
        });
        refresh();
      } catch (e) { toast(e.message); }
    });
    refresh();
  }

  function openSpotlightTourModal() {
    const steps = [
      { title: "1. Interactive LAN Map & Multi-Floor Campus", text: "Drag devices, Room Zones, and Zigbee/Matter portals. Click Save Layout when dirty, or switch floors with the vertical Floor Elevator." },
      { title: "2. Unified Omni-Search (Ctrl+K)", text: "Search Topology Devices, RMM Endpoints, Tickets, Runbooks, Flows, and Settings cards all at once from the top Search All button." },
      { title: "3. Zero-Trust RMM & Remote Desktop", text: "Deploy outbound-only Rust agents with optional Remote Exec (&exec=1), signed scripts, patch schedules, and live Windows Remote Desktop." },
      { title: "4. Audit, FinOps & Root-Cause Correlation", text: "Use the Audit tab for DNSBL/MXToolbox checks, Golden Template drift remediation, Idle VM FinOps Radar, and alert storm suppression." },
    ];
    let idx = 0;
    const wrap = document.createElement("div");
    wrap.style.cssText = "min-width:340px;max-width:520px";
    const render = () => {
      const s = steps[idx];
      wrap.innerHTML = `
        <div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);margin-bottom:10px">
          <div style="font-weight:700;margin-bottom:4px">${esc(s.title)}</div>
          <div class="hint" style="font-size:12px;line-height:1.5">${esc(s.text)}</div>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
          <button type="button" class="btn xs" id="v63-t-prev" ${idx === 0 ? "disabled" : ""}>← Prev</button>
          <span class="hint" style="font-size:11px">Step ${idx + 1} / ${steps.length}</span>
          <button type="button" class="btn xs primary" id="v63-t-next">${idx === steps.length - 1 ? "Done" : "Next →"}</button>
        </div>
        <div style="border-top:1px solid var(--border);padding-top:10px">
          <div style="font-size:11.5px;font-weight:700;margin-bottom:6px">Instant Demo Sandbox Switcher</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="v63-demo-home">Home Lab Demo</button>
            <button type="button" class="btn xs" id="v63-demo-ent">Enterprise Campus Demo</button>
            <button type="button" class="btn xs" id="v63-demo-live">Return to Live Network</button>
          </div>
        </div>
      `;
      wrap.querySelector("#v63-t-prev")?.addEventListener("click", () => { if (idx > 0) { idx--; render(); } });
      wrap.querySelector("#v63-t-next")?.addEventListener("click", () => { if (idx < steps.length - 1) { idx++; render(); } else window.LanMapUI?.closeModal?.(); });
      wrap.querySelector("#v63-demo-home")?.addEventListener("click", () => { location.href = "/?demo=home"; });
      wrap.querySelector("#v63-demo-ent")?.addEventListener("click", () => { location.href = "/?demo=enterprise"; });
      wrap.querySelector("#v63-demo-live")?.addEventListener("click", () => { location.href = "/"; });
    };
    render();
    window.LanMapUI?.openModal?.({ title: "LAN NOC Spotlight Tour & Sandbox Switcher", content: wrap });
  }

  // ── 20.21 Custom Drag-and-Drop Dashboard Builder (Stats tab) ──────────────
  function renderCustomDashboardBuilder() {
    const grid = document.getElementById("stats-grid");
    if (!grid || document.getElementById("v63-dash-builder")) return;
    const card = document.createElement("div");
    card.id = "v63-dash-builder";
    card.className = "stats-chart-card";
    card.style.gridColumn = "1 / -1";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("grid", 15)} ${esc(t("v63DashTitle", "Custom Drag-and-Drop Dashboard Builder"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <input id="v63-db-name" type="text" value="Executive NOC Board" style="width:170px" />
          <button type="button" class="btn xs primary" id="v63-db-save">${esc(t("v63DashSaveBtn", "Save Dashboard"))}</button>
        </div>
      </div>
      <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
        Links: <a href="#settings-appearance" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">Appearance &amp; Wallboard ↗</a>
      </div>
      <div id="v63-db-widgets" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px"></div>
      <div id="v63-db-msg" class="hint" style="font-size:11px;margin-top:6px">${esc(t("v63DashHint", "Drag widgets to reorder your custom NOC dashboard."))}</div>
    `;
    grid.appendChild(card);

    let widgets = [
      { type: "kpi_uptime", title: "Fleet Uptime & Online KPI" },
      { type: "rmm_patch_ring", title: "RMM Patch Compliance Ring" },
      { type: "open_tickets", title: "Open Tickets & SLA Queue" },
      { type: "finops_savings", title: "FinOps Idle VM Savings Radar" },
    ];
    let dragIdx = -1;
    const draw = () => {
      const box = card.querySelector("#v63-db-widgets");
      box.innerHTML = widgets.map((w, i) => `
        <div draggable="true" data-widx="${i}" style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);cursor:grab;display:flex;justify-content:space-between;align-items:center">
          <span style="font-size:12px;font-weight:600">${ico("menu", 12)} ${esc(w.title)}</span>
          <button type="button" class="btn xs" data-rm="${i}" title="Remove">×</button>
        </div>
      `).join("");
      box.querySelectorAll("[data-widx]").forEach((el) => {
        el.addEventListener("dragstart", () => { dragIdx = Number(el.dataset.widx); });
        el.addEventListener("dragover", (ev) => ev.preventDefault());
        el.addEventListener("drop", (ev) => {
          ev.preventDefault();
          const to = Number(el.dataset.widx);
          if (dragIdx >= 0 && dragIdx !== to) {
            const [moved] = widgets.splice(dragIdx, 1);
            widgets.splice(to, 0, moved);
            draw();
          }
          dragIdx = -1;
        });
      });
      box.querySelectorAll("[data-rm]").forEach((b) => b.addEventListener("click", () => {
        widgets.splice(Number(b.dataset.rm), 1);
        draw();
      }));
    };
    draw();
    card.querySelector("#v63-db-save")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v63/dashboards/save", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({ name: card.querySelector("#v63-db-name")?.value || "Custom NOC", widgets }),
        });
        card.querySelector("#v63-db-msg").innerHTML = `Saved <strong>${esc(r.dashboard?.name)}</strong> · Share URL: <code>/?dashboard=${esc(r.dashboard?.id)}</code>`;
        toast("Custom dashboard saved");
      } catch (e) { toast(e.message); }
    });
  }

  // ── 20.16 Session Replay & 20.25 Manual Merge buttons (RMM tab) ───────────
  function mountRmmV63Buttons() {
    const rmm = document.getElementById("rmm-view");
    if (!rmm || document.getElementById("v63-rmm-bar")) return;
    const bar = document.createElement("div");
    bar.id = "v63-rmm-bar";
    bar.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 10px;padding:8px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)";
    bar.innerHTML = `
      <span style="font-size:12px;font-weight:700;margin-right:auto">${ico("shield", 14)} Enterprise RMM Operations</span>
      <button type="button" class="btn xs" id="v63-btn-replays">${ico("play", 12)} ${esc(t("v68LogBtn", "Session log & recordings"))}</button>
      <button type="button" class="btn xs" id="v63-btn-merge">${ico("link", 12)} Merge / Link Endpoints</button>
    `;
    rmm.prepend(bar);
    bar.querySelector("#v63-btn-replays")?.addEventListener("click", () => openSessionReplaysModal());
    bar.querySelector("#v63-btn-merge")?.addEventListener("click", openRmmMergeModal);

    // Render "Probe Only" box in RMM view for standalone Remote Probes (non-RMM)
    fetchJson("/api/v52/probe/list").then((r) => {
      const probes = Array.isArray(r.probes) ? r.probes : [];
      if (!probes.length || document.getElementById("v63-probe-only-box")) return;
      const pbox = document.createElement("div");
      pbox.id = "v63-probe-only-box";
      pbox.className = "settings-card";
      pbox.style.cssText = "margin:0 0 10px;padding:10px 14px";
      pbox.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px">
          <strong style="font-size:12.5px;display:inline-flex;align-items:center;gap:6px">${ico("radio", 14)} ${esc(t("v63ProbeOnlyTitle", "Standalone Network Probes"))} <span class="badge">${esc(t("v63ProbeOnlyBadge", "Probe Only"))}</span></strong>
          <span class="hint" style="font-size:11px;margin:0">${probes.length} probe(s) — network discovery only (no RMM endpoint control)</span>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:8px">
          ${probes.map((p) => `<div style="padding:6px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px;display:inline-flex;align-items:center;gap:6px">
            <strong>${esc(p.name || p.hostname || p.id)}</strong>
            <span class="badge">Probe Only</span>
            ${p.site ? `<span class="hint" style="font-size:11px;margin:0">${esc(p.site)}</span>` : ""}
          </div>`).join("")}
        </div>
      `;
      bar.insertAdjacentElement("afterend", pbox);
    }).catch(() => {});
  }

  // Session log: Web Terminal recordings (playback), manual script runs and Remote Desktop access.
  async function openSessionReplaysModal(opts = {}) {
    const hdrs = () => {
      const h = authHeaders();
      try { h["X-LanMap-Rmm-Group"] = localStorage.getItem("lanmap_rmm_ugrp_v1") || "ugrp_admins"; } catch (_) {}
      return h;
    };
    const kindLbl = { pty: t("v56PtyTitle", "Web Terminal"), script: t("v68LogScripts", "Scripts"), rd: t("v68LogRd", "Remote Desktop"), files: t("v69FmTitle", "Files") };
    const statusCls = (st) => (/completed|ended|active/.test(st) ? "ok" : (/failed|denied|timed_out|locked/.test(st) ? "err" : "warn"));
    const fmtDur = (sec) => {
      if (sec == null) return "";
      const n = Math.round(Number(sec));
      return n >= 3600 ? `${Math.floor(n / 3600)} h ${Math.round((n % 3600) / 60)} min` : (n >= 60 ? `${Math.floor(n / 60)} min ${n % 60} s` : `${n} s`);
    };
    const fmtTs = (iso) => (window.LanMapI18n?.formatTs?.(iso, { seconds: true }) ?? String(iso || "").replace("T", " ").replace("Z", "").slice(0, 19));
    const state = { kind: opts.kind || "", q: "", page: 1, agentId: opts.agentId || "" };
    let player = null;

    const wrap = document.createElement("div");
    wrap.style.cssText = "width:100%;max-width:860px;min-width:0;box-sizing:border-box;white-space:normal";
    wrap.innerHTML = `
      <p class="hint" style="font-size:12px;margin:0 0 8px">${esc(t("v68LogIntro", "Who did what on which endpoint: Web Terminal sessions are recorded and can be played back, manual script runs are kept with their output, and Remote Desktop access is logged with user, time and duration."))}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
        ${[["", t("v68LogAll", "All")], ["pty", kindLbl.pty], ["script", kindLbl.script], ["rd", kindLbl.rd], ["files", kindLbl.files]].map(([k, l]) => `<button type="button" class="btn xs" data-kind="${k}">${esc(l)}</button>`).join("")}
        <input type="search" id="v68-log-q" placeholder="${esc(t("v68LogSearch", "Search host, user, script…"))}" style="flex:1;min-width:160px" />
      </div>
      <div id="v68-log-list" class="hint" style="white-space:normal;margin:0">${esc(t("v68LogLoading", "Loading…"))}</div>
      <div id="v68-log-detail" style="display:none;white-space:normal"></div>`;
    window.LanMapUI?.openModal?.({ title: t("v68LogTitle", "Session log & recordings"), content: wrap });
    const listEl = wrap.querySelector("#v68-log-list");
    const detEl = wrap.querySelector("#v68-log-detail");

    const stopPlayer = () => { if (player) { player.stop(); player = null; } };

    async function loadList() {
      stopPlayer();
      detEl.style.display = "none";
      listEl.style.display = "";
      wrap.querySelectorAll("[data-kind]").forEach((b) => b.classList.toggle("primary", b.dataset.kind === state.kind));
      let r;
      try {
        const qs = new URLSearchParams({ kind: state.kind, q: state.q, page: String(state.page), per_page: "15", agent_id: state.agentId });
        r = await fetchJson(`/api/v56/rmm-agent/session-log?${qs}`, { headers: hdrs() });
      } catch (e) { listEl.textContent = e.message; return; }
      if (!r.total) { listEl.innerHTML = `<div class="hint" style="padding:10px 0">${esc(t("v68LogEmpty", "Nothing logged yet. Web Terminal sessions, manual script runs and Remote Desktop sessions appear here."))}</div>`; return; }
      listEl.innerHTML = r.entries.map((e) => `
        <button type="button" data-entry="${esc(e.id)}" style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 10px;align-items:center;width:100%;height:auto;min-height:0;line-height:1.35;margin:0;text-align:left;padding:7px 8px;border:0;border-bottom:1px solid var(--border);border-radius:0;background:transparent;color:inherit;cursor:pointer;font-size:12px;box-shadow:none">
          <span style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
            <span class="badge" style="font-size:10px">${esc(kindLbl[e.kind] || e.kind)}</span>
            <strong>${esc(e.hostname || e.agent_id)}</strong>
            <span>${esc(e.operator || "")}</span>
            ${e.kind === "script" ? `<span class="hint" style="margin:0">${esc(e.script_name || "")}</span>` : ""}
            ${e.kind === "rd" && e.reason ? `<span class="hint" style="margin:0">${esc(e.reason)}</span>` : ""}
            <span class="v24-pill ${statusCls(e.status || "")}" style="font-size:10px">${esc(e.status || "")}</span>
            ${e.has_recording ? `<span class="badge" style="font-size:10px">${ico("play", 10)} ${esc(t("v68LogRecording", "recording"))}</span>` : ""}
            ${e.has_summary ? `<span class="badge" style="font-size:10px">${esc(t("v68AiSumBadge", "AI summary"))}</span>` : ""}
          </span>
          <span class="hint" style="margin:0;font-size:11px;white-space:nowrap">${esc(fmtTs(e.started_at))}${e.duration_sec != null ? ` · ${esc(fmtDur(e.duration_sec))}` : ""}</span>
        </button>`).join("") + (r.pages > 1 ? `
        <div style="display:flex;justify-content:center;align-items:center;gap:8px;margin-top:8px;font-size:12px">
          <button type="button" class="btn xs" data-pg="${r.page - 1}" ${r.page <= 1 ? "disabled" : ""}>‹ ${esc(t("v68HistNewer", "Newer"))}</button>
          <span class="hint" style="margin:0">${esc(t("v68HistPage", "Page {p} of {n}").replace("{p}", String(r.page)).replace("{n}", String(r.pages)))}</span>
          <button type="button" class="btn xs" data-pg="${r.page + 1}" ${r.page >= r.pages ? "disabled" : ""}>${esc(t("v68HistOlder", "Older"))} ›</button>
        </div>` : "");
      listEl.querySelectorAll("[data-pg]").forEach((b) => b.addEventListener("click", () => { state.page = Number(b.dataset.pg); loadList(); }));
      listEl.querySelectorAll("[data-entry]").forEach((b) => b.addEventListener("click", () => openEntry(b.dataset.entry)));
    }

    async function openEntry(id) {
      let r;
      try { r = await fetchJson(`/api/v56/rmm-agent/session-log/entry?id=${encodeURIComponent(id)}`, { headers: hdrs() }); }
      catch (e) { window.LanMapUI?.toast?.(e.message, "err"); return; }
      const e = r.entry;
      listEl.style.display = "none";
      detEl.style.display = "";
      const row = (k, v) => (v || v === 0) ? `<div><span class="hint" style="margin:0;display:inline-block;min-width:120px">${esc(k)}</span> ${esc(String(v))}</div>` : "";
      const meta = `
        <div style="display:grid;gap:3px;font-size:12px;margin-bottom:8px">
          ${row(t("v68LogEndpoint", "Endpoint"), e.hostname || e.agent_id)}
          ${row(t("v68LogUser", "User"), e.operator)}
          ${row(t("v68LogStarted", "Started"), fmtTs(e.started_at))}
          ${e.kind === "rd" ? row(t("v68LogConnected", "Connected"), fmtTs(e.connected_at)) : ""}
          ${row(t("v68LogEnded", "Ended"), fmtTs(e.ended_at))}
          ${row(t("v68LogDuration", "Duration"), fmtDur(e.duration_sec))}
          ${row(t("v68LogStatus", "Status"), e.status)}
          ${e.kind === "rd" ? row(t("v68LogReason", "Reason"), e.reason) : ""}
          ${e.kind === "rd" ? row(t("v68LogConsent", "User consent asked"), e.require_consent ? t("v68Yes", "yes") : t("v68No", "no (unattended)")) : ""}
          ${e.kind === "script" ? row(t("v68LogScript", "Script"), `${e.script_name || ""} (${e.shell || ""})`) : ""}
          ${e.kind === "script" && e.exit_code != null ? row(t("v68LogExit", "Exit code"), e.exit_code) : ""}
          ${e.kind === "pty" && e.commands != null ? row(t("v68LogCommands", "Commands typed"), e.commands) : ""}
          ${e.kind === "files" ? row(t("v69FmCopies", "Copied"), `⬆ ${e.uploads || 0} · ⬇ ${e.downloads || 0} · ${Math.round((e.bytes || 0) / 1024)} KB`) : ""}
        </div>`;
      const pre = (txt) => `<pre style="margin:4px 0 8px;padding:8px;border-radius:6px;background:var(--panel2);border:1px solid var(--border);overflow:auto;max-height:240px;font-size:11px;white-space:pre-wrap">${esc(txt)}</pre>`;
      let body = "";
      if (e.kind === "files") {
        body = (e.files || []).length ? `<strong style="font-size:12px">${esc(t("v69FmFileList", "Files copied"))}</strong>${pre(e.files.join("\n"))}` : "";
      } else if (e.kind === "script") {
        body = `<strong style="font-size:12px">${esc(t("v68LogScript", "Script"))}</strong>${pre(e.script || "")}`
          + ((e.stdout || e.stderr) ? `<strong style="font-size:12px">${esc(t("v68LogOutput", "Output"))}</strong>${pre((e.stdout || "") + (e.stderr ? `\n[stderr]\n${e.stderr}` : ""))}` : "");
      } else if (e.kind === "pty") {
        const rec = r.recording || [];
        body = rec.length ? `
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
            <button type="button" class="btn xs primary" id="v68-pl-play">${ico("play", 11)} ${esc(t("v68PlPlay", "Play"))}</button>
            <select id="v68-pl-speed" class="btn xs"><option value="1">1×</option><option value="4" selected>4×</option><option value="16">16×</option></select>
            <input type="range" id="v68-pl-seek" min="0" max="1000" value="0" style="flex:1;min-width:120px" />
            <span class="hint" id="v68-pl-time" style="margin:0;font-size:11px"></span>
          </div>
          <div id="v68-pl-term" style="height:340px;background:#090d16;border-radius:8px;overflow:hidden"></div>
          ${rec.some((f) => f.i != null) ? `<details style="margin-top:8px;font-size:12px"><summary>${esc(t("v68LogCommands", "Commands typed"))}</summary>${pre(rec.filter((f) => f.i != null).map((f) => `[${fmtDur(f.t)}] ${f.i}`).join("\n"))}</details>` : ""}`
          : `<div class="hint">${esc(t("v68LogNoRecording", "No recording was kept for this session."))}</div>`;
      } else {
        body = `<div class="hint" style="font-size:11.5px">${esc(t("v68LogRdNote", "Remote Desktop screens are not recorded; this entry shows who connected, when and for how long."))}</div>`;
      }
      const canSum = e.kind === "script" || (e.kind === "pty" && (r.recording || []).length);
      const sumHtml = !canSum ? "" : `
        <div style="margin:0 0 10px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <strong>${esc(t("v68AiSumTitle", "AI summary"))}</strong>
            <button type="button" class="btn xs ${e.ai_summary ? "" : "primary"}" id="v68-sum-btn">${esc(e.ai_summary ? t("v68AiSumRedo", "Write again") : t("v68AiSumBtn", "Summarise with AI"))}</button>
          </div>
          ${e.ai_summary ? `<div style="white-space:pre-wrap;margin-top:6px;line-height:1.45">${esc(e.ai_summary)}</div>
            <div class="hint" style="margin:4px 0 0;font-size:10.5px">${esc(t("v68AiSumMeta", "Written by {m} on {d} ({by}). AI summaries can be wrong: the recording is the record.").replace("{m}", e.ai_summary_model || "AI").replace("{d}", fmtTs(e.ai_summary_at)).replace("{by}", e.ai_summary_by || ""))}</div>`
            : `<div class="hint" style="margin:4px 0 0;font-size:11px">${esc(t("v68AiSumNone", "No summary yet. The transcript is sent to the AI server set in Settings › Local AI & Copilot."))}</div>`}
          <div class="hint" id="v68-sum-msg" style="margin:4px 0 0;font-size:11px"></div>
        </div>`;
      detEl.innerHTML = `<button type="button" class="btn xs" id="v68-log-back" style="margin-bottom:8px">‹ ${esc(t("v68LogBack", "Back to the list"))}</button>${meta}${sumHtml}${body}`;
      detEl.querySelector("#v68-log-back").addEventListener("click", loadList);
      detEl.querySelector("#v68-sum-btn")?.addEventListener("click", async (ev) => {
        const btn = ev.currentTarget;
        const msg = detEl.querySelector("#v68-sum-msg");
        btn.disabled = true;
        if (msg) msg.innerHTML = `<span class="v68-indet" style="display:inline-block;width:120px;vertical-align:middle"></span> ${esc(t("v68AiSumWorking", "Writing the summary… this can take a minute."))}`;
        try {
          await fetchJson("/api/v56/rmm-agent/session-log/summarize", { method: "POST", headers: { ...hdrs(), "Content-Type": "application/json" }, body: JSON.stringify({ id: e.id }) });
          stopPlayer();
          openEntry(e.id);
        } catch (err) {
          btn.disabled = false;
          if (msg) msg.textContent = "❌ " + err.message;
        }
      });
      if (e.kind === "pty" && (r.recording || []).length) player = makePlayer(r.recording);
    }

    function makePlayer(rec) {
      const host = detEl.querySelector("#v68-pl-term");
      const out = rec.filter((f) => f.o != null);
      const total = Math.max(0.1, ...rec.map((f) => Number(f.t) || 0));
      let term = null, idx = 0, pos = 0, timer = null, playing = false;
      const playBtn = detEl.querySelector("#v68-pl-play");
      const seek = detEl.querySelector("#v68-pl-seek");
      const timeEl = detEl.querySelector("#v68-pl-time");
      const reset = () => {
        try { term?.dispose(); } catch (_) {}
        host.innerHTML = "";
        term = window.LanMapTerm?.create(host, { onData: () => {} }) || null;
        try { term?.fit?.(); } catch (_) {}
        idx = 0;
      };
      const renderTo = (tPos) => {
        if (tPos < pos) reset();
        while (idx < out.length && Number(out[idx].t) <= tPos) { term?.write(out[idx].o); idx += 1; }
        pos = tPos;
        seek.value = String(Math.round((pos / total) * 1000));
        timeEl.textContent = `${fmtDur(pos)} / ${fmtDur(total)}`;
      };
      const pause = () => { playing = false; clearInterval(timer); timer = null; playBtn.innerHTML = `${ico("play", 11)} ${esc(t("v68PlPlay", "Play"))}`; };
      const play = () => {
        if (pos >= total) renderTo(0);
        playing = true;
        playBtn.textContent = t("v68PlPause", "Pause");
        let last = performance.now();
        timer = setInterval(() => {
          const now = performance.now();
          const sp = Number(detEl.querySelector("#v68-pl-speed")?.value || 4);
          renderTo(Math.min(total, pos + ((now - last) / 1000) * sp));
          last = now;
          if (pos >= total) pause();
        }, 50);
      };
      playBtn.addEventListener("click", () => (playing ? pause() : play()));
      seek.addEventListener("input", () => { pause(); renderTo((Number(seek.value) / 1000) * total); });
      reset();
      // Let the terminal take its size first, then show the start of the session.
      requestAnimationFrame(() => { try { term?.fit?.(); } catch (_) {} idx = 0; pos = 0; renderTo(0); });
      return { stop: () => { pause(); try { term?.dispose(); } catch (_) {} } };
    }

    wrap.querySelectorAll("[data-kind]").forEach((b) => b.addEventListener("click", () => { state.kind = b.dataset.kind; state.page = 1; loadList(); }));
    let qTimer = null;
    wrap.querySelector("#v68-log-q").addEventListener("input", (ev) => {
      clearTimeout(qTimer);
      qTimer = setTimeout(() => { state.q = ev.target.value; state.page = 1; loadList(); }, 250);
    });
    loadList();
  }

  async function openRmmMergeModal() {
    const wrap = document.createElement("div");
    wrap.style.cssText = "min-width:340px;max-width:620px";
    const pickerHtml = (key, label, ph) => `
      <div data-pick="${key}" style="display:flex;flex-direction:column;gap:4px">
        <label style="font-size:12px;font-weight:600">${esc(label)}</label>
        <div class="v68-pick-sel" style="display:none;align-items:center;justify-content:space-between;gap:8px;padding:6px 10px;border:1px solid var(--accent,#3b82f6);border-radius:8px;font-size:12px"></div>
        <input type="search" class="v68-pick-q" placeholder="${esc(ph)}" autocomplete="off" />
        <div class="v68-pick-list" style="max-height:170px;overflow:auto;border:1px solid var(--border);border-radius:8px;display:none"></div>
      </div>`;
    wrap.innerHTML = `
      <p class="hint" style="font-size:12px;margin:0 0 10px">${esc(t("v68MgIntro", "Combine a re-enrolled endpoint with its old record, or link an endpoint to a device on the LAN map. Search by hostname, IP address, MAC address, customer or ID."))}</p>
      <div style="display:grid;gap:12px;margin-bottom:10px">
        ${pickerHtml("prim", t("v68MgPrimary", "Endpoint to keep"), t("v68MgSearchAgents", "Search endpoints…"))}
        ${pickerHtml("dup", t("v68MgDuplicate", "Duplicate endpoint to retire (optional)"), t("v68MgSearchAgents", "Search endpoints…"))}
        ${pickerHtml("node", t("v68MgNode", "LAN map device to link (optional)"), t("v68MgSearchDevices", "Search devices…"))}
      </div>
      <button type="button" class="btn xs primary" id="v63-mg-go" disabled>${esc(t("v68MgGo", "Merge / Link"))}</button>
      <div id="v63-mg-out" class="hint" style="font-size:11.5px;margin-top:8px"></div>
    `;
    window.LanMapUI?.openModal?.({ title: t("v68MgTitle", "Merge or link endpoints"), content: wrap });

    let agents = [];
    let nodes = [];
    try { agents = (await fetchJson("/api/v56/rmm-agent/list")).agents || []; } catch (_) {}
    try { nodes = ((await fetchJson("/api/topology")).nodes || []).filter((n) => n && n.id); } catch (_) {}
    const sel = { prim: null, dup: null, node: null };
    const norm = (v) => String(v ?? "").toLowerCase();
    const macN = (v) => norm(v).replace(/[^0-9a-f]/g, "");
    const agentText = (a) => [a.hostname, a.ip, a.agent_id, a.customer_name, a.customer_id, a.site, a.os, a.serial].map(norm).join(" ");
    const nodeText = (n) => [n.label, n.name, n.hostname, n.ip, n.mac, n.id, n.type, n.vendor].map(norm).join(" ");
    const nodeIps = (n) => [n.ip, ...(Array.isArray(n.ips) ? n.ips : [])].map(norm).filter(Boolean);
    // Likely matches for the chosen primary endpoint come first.
    const dupHint = (a) => sel.prim && a.agent_id !== sel.prim.agent_id && norm(a.hostname) && norm(a.hostname) === norm(sel.prim.hostname);
    const nodeHint = (n) => {
      const p = sel.prim;
      if (!p) return false;
      const host = norm(p.hostname);
      return (p.ip && nodeIps(n).includes(norm(p.ip)))
        || (host && (norm(n.hostname) === host || norm(n.label) === host || norm(n.name) === host))
        || (p.mac && macN(n.mac) && macN(n.mac) === macN(p.mac));
    };
    const agentRow = (a) => `<strong>${esc(a.hostname || a.agent_id)}</strong> <span class="hint" style="margin:0">${esc([a.ip, a.customer_name || a.site, a.os].filter(Boolean).join(" · "))}</span>
      <span class="badge" style="font-size:10px">${a.online ? esc(t("v68MgOnline", "online")) : esc(t("v68MgOffline", "offline"))}</span>
      <code style="font-size:10px;opacity:.7">${esc(a.agent_id)}</code>`;
    const nodeRow = (n) => `<strong>${esc(n.label || n.name || n.id)}</strong> <span class="hint" style="margin:0">${esc([n.ip, n.mac, n.type].filter(Boolean).join(" · "))}</span>
      <code style="font-size:10px;opacity:.7">${esc(n.id)}</code>`;
    const cfg = {
      prim: { items: () => agents, text: agentText, row: agentRow, key: (a) => a.agent_id, hint: () => false },
      dup: { items: () => agents.filter((a) => !sel.prim || a.agent_id !== sel.prim.agent_id), text: agentText, row: agentRow, key: (a) => a.agent_id, hint: dupHint },
      node: { items: () => nodes, text: nodeText, row: nodeRow, key: (n) => n.id, hint: nodeHint },
    };
    const syncGo = () => {
      const go = wrap.querySelector("#v63-mg-go");
      if (go) go.disabled = !(sel.prim && (sel.dup || sel.node));
    };
    const renderList = (k) => {
      const box = wrap.querySelector(`[data-pick="${k}"]`);
      const c = cfg[k];
      const q = norm(box.querySelector(".v68-pick-q").value).trim();
      const terms = q.split(/\s+/).filter(Boolean);
      let items = c.items().filter((it) => { const tx = c.text(it); return terms.every((w) => tx.includes(w)); });
      items.sort((x, y) => Number(c.hint(y)) - Number(c.hint(x)));
      const list = box.querySelector(".v68-pick-list");
      const show = !sel[k] && (q || items.some(c.hint) || document.activeElement === box.querySelector(".v68-pick-q"));
      list.style.display = show ? "block" : "none";
      if (!show) return;
      list.innerHTML = items.length
        ? items.slice(0, 50).map((it, i) => `<button type="button" data-i="${i}" style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;width:100%;text-align:left;padding:6px 10px;border:0;border-bottom:1px solid var(--border);background:${c.hint(it) ? "var(--panel2)" : "transparent"};color:inherit;cursor:pointer;font-size:12px">${c.hint(it) ? `<span class="badge" style="font-size:10px">${esc(t("v68MgSuggested", "likely match"))}</span>` : ""}${c.row(it)}</button>`).join("")
          + (items.length > 50 ? `<div class="hint" style="padding:6px 10px;margin:0">${esc(t("v68MgMore", "{n} more: refine the search").replace("{n}", String(items.length - 50)))}</div>` : "")
        : `<div class="hint" style="padding:8px 10px;margin:0">${esc(t("v68MgNone", "Nothing matches."))}</div>`;
      list.querySelectorAll("[data-i]").forEach((btn) => btn.addEventListener("click", () => choose(k, items[Number(btn.dataset.i)])));
    };
    const choose = (k, it) => {
      sel[k] = it;
      const box = wrap.querySelector(`[data-pick="${k}"]`);
      const chip = box.querySelector(".v68-pick-sel");
      const q = box.querySelector(".v68-pick-q");
      if (it) {
        chip.innerHTML = `<span style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">${cfg[k].row(it)}</span><button type="button" class="btn xs">${esc(t("v68MgChange", "Change"))}</button>`;
        chip.style.display = "flex";
        q.style.display = "none";
        chip.querySelector("button").addEventListener("click", () => { choose(k, null); q.focus(); });
      } else {
        chip.style.display = "none";
        q.style.display = "";
      }
      if (k === "prim") {
        if (sel.dup && it && sel.dup.agent_id === it.agent_id) choose("dup", null);
        renderList("dup");
        renderList("node");
      }
      renderList(k);
      syncGo();
    };
    ["prim", "dup", "node"].forEach((k) => {
      const q = wrap.querySelector(`[data-pick="${k}"] .v68-pick-q`);
      q.addEventListener("input", () => renderList(k));
      q.addEventListener("focus", () => renderList(k));
    });
    if (!agents.length) wrap.querySelector("#v63-mg-out").textContent = t("v68MgNoAgents", "No RMM endpoints found.");

    wrap.querySelector("#v63-mg-go")?.addEventListener("click", async () => {
      const go = wrap.querySelector("#v63-mg-go");
      const what = [sel.dup ? `${t("v68MgRetire", "retire")} ${sel.dup.hostname || sel.dup.agent_id}` : "", sel.node ? `${t("v68MgLinkTo", "link to")} ${sel.node.label || sel.node.id}` : ""].filter(Boolean).join(", ");
      const ok = window.LanMapUI?.confirm ? await window.LanMapUI.confirm(`${sel.prim.hostname || sel.prim.agent_id}: ${what}?`) : window.confirm(`${sel.prim.hostname || sel.prim.agent_id}: ${what}?`);
      if (!ok) return;
      go.disabled = true;
      try {
        const r = await fetchJson("/api/v63/rmm/merge", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            primary_agent_id: sel.prim.agent_id,
            duplicate_agent_id: sel.dup?.agent_id || "",
            topology_node_id: sel.node?.id || "",
            topology_node_label: sel.node ? (sel.node.label || sel.node.name || "") : "",
          }),
        });
        wrap.querySelector("#v63-mg-out").innerHTML = `${esc(t("v68MgDone", "Done."))} <code>${esc(r.merge?.merge_id || "")}</code>`;
        toast(t("v68MgDone", "Done."));
      } catch (e) {
        wrap.querySelector("#v63-mg-out").textContent = e.message;
        go.disabled = false;
      }
    });
  }

  // ── 20.28 MSP Command Dashboard Expansion ─────────────────────────────────
  function enhanceMspDashboard() {
    const view = document.getElementById("msp-dashboard-view");
    if (!view || document.getElementById("v63-msp-exp")) return;
    const sec = document.createElement("div");
    sec.id = "v63-msp-exp";
    sec.className = "stats-chart-card";
    sec.style.marginTop = "14px";
    sec.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("activity", 15)} SLA Targets, Compliance Trend &amp; Inline Ticket Triage</h3>
        <button type="button" class="btn xs primary" id="v63-msp-pdf">${ico("printer", 12)} Executive Print-PDF</button>
      </div>
      <div id="v63-msp-exp-body" class="hint" style="font-size:12px">Loading expanded MSP telemetry...</div>
    `;
    view.appendChild(sec);
    sec.querySelector("#v63-msp-pdf")?.addEventListener("click", () => window.print());
    fetchJson("/api/v63/msp/expanded").then((r) => {
      const spark = (r.compliance_sparkline || []).map((v) => `<span class="badge">${v}%</span>`).join(" ");
      sec.querySelector("#v63-msp-exp-body").innerHTML = `
        <div style="margin-bottom:8px"><strong>7-Period Patch Compliance Trend:</strong> ${spark}</div>
        <div style="margin-bottom:8px"><strong>Contract Renewals (&lt;60d):</strong> ${(r.renewals_soon || []).length || "None upcoming"}</div>
        <div><strong>Open Ticket Triage Queue:</strong> ${(r.open_tickets_queue || []).length} open ticket(s)</div>
      `;
    }).catch(() => {});
  }

  window.LanMapV63 = Object.assign(window.LanMapV63 || {}, {
    openSessionReplaysModal,
    openRmmMergeModal,
  });

  function init() {
    mountMapV63Controls();
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(renderAuditV63Cards, 180));
    document.getElementById("tab-rack")?.addEventListener("click", () => setTimeout(renderRackThermalBar, 180));
    document.getElementById("tab-stats")?.addEventListener("click", () => setTimeout(renderCustomDashboardBuilder, 180));
    document.getElementById("tab-msp")?.addEventListener("click", () => setTimeout(enhanceMspDashboard, 250));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 300));
  else setTimeout(init, 300);
})();
