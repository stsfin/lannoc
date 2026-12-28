/* Z9 Control Center — endpoint page, Security tab: cut the endpoint off from the network, the ransomware canary file,
 * and what has changed on the endpoint.
 */
(function () {
  "use strict";
  const { esc, t, tf, when, can, api, run, stageText, statusLine } = window.Z9EpTools;

  const FIELDS = () => ({
    os_version: t("v75Os", "Operating system"), ram_gb: `${t("v56RamLbl", "RAM")} (GB)`, cpu_model: t("v73TmCpu", "CPU"),
    ip: t("commonIp", "IP address"), mac: "MAC", av_status: t("v75Antivirus", "Antivirus"),
    bitlocker_status: t("commonEncryption", "Disk encryption"), disk_count: t("v90ChgDisks", "Number of disks"), software_count: t("v90ChgApps", "Number of apps"),
  });
  const shown = (v) => (v === "on" ? t("commonOn", "On") : v === "off" ? t("commonOff", "Off") : v);

  async function mount(box, agent) {
    if (!box || !agent) return;
    let st;
    try { st = await api(`ops/security-ops?agent_id=${encodeURIComponent(agent.agent_id)}`); } catch (e) { box.innerHTML = `<div class="hint">${esc(e.message)}</div>`; return; }
    const iso = st.isolation || {};
    const pending = st.pending || [];
    const err = st.isolation_error;
    const trips = st.canary_events || [];
    const diffs = st.diffs || [];
    const labels = FIELDS();
    const exec = !!agent.capabilities?.remote_exec && can("rmm_scripting");
    const busy = pending.some((p) => p === "isolate" || p === "restore" || p === "isolate_again");
    const badge = busy ? ["warn", pending.includes("restore") ? t("v90IsoRestoring", "Restoring the network…") : t("v90IsoPending", "Isolating…")]
      : iso.isolated ? ["err", t("v282IsolatedBadge", "HOST ISOLATED")] : ["ok", t("v282NormalBadge", "Normal Network")];
    const canary = pending.includes("canary") ? stageText("queued")
      : trips.length ? tf("v90CanaryTripped", "Canary file touched: {when}", { when: when(trips[0].detected_at) })
        : st.canary ? t("v90CanaryOn", "The canary file is in place and is checked regularly.") : "";
    const bad = "color:var(--danger,#ef4444)";
    box.innerHTML = `
      <div class="ep-sec" style="margin-top:10px">
        <div class="ep-sec-h" style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px">
          <span>${esc(t("v282IsoTitle", "Ransomware Canary & Network Isolation (Isolate Host)"))}</span>
          <span class="v24-pill ${badge[0]}" style="font-size:10.5px">${esc(badge[1])}</span>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;font-size:12px">
          <button type="button" class="btn xs ${iso.isolated ? "primary" : ""}" id="v282-iso-btn" style="${iso.isolated ? "" : `${bad};border-color:var(--danger,#ef4444)`}" ${exec && !busy ? "" : "disabled"}>${esc(iso.isolated ? t("v282UnisolateBtn", "Restore Network") : t("v282IsolateBtn", "Isolate Host Now"))}</button>
          <button type="button" class="btn xs" id="v282-canary-btn" ${exec && !pending.includes("canary") ? "" : "disabled"}>${esc(t("v282DeployCanary", "Deploy Canary Files"))}</button>
        </div>
        ${iso.isolated ? `<div class="hint" style="margin:6px 0 0;${bad};font-size:11.5px">${esc([when(iso.isolated_at), iso.reason_key ? tf(iso.reason_key, iso.reason, iso.reason_params || {}) : iso.reason].filter(Boolean).join(" · "))}</div>` : ""}
        ${err && !busy ? `<div class="hint" style="margin:6px 0 0;${bad};font-size:11.5px;overflow-wrap:anywhere">${esc(tf(err.wanted === "restore" ? "v90IsoRestoreFailed" : "v90IsoFailed", err.wanted === "restore" ? "Restoring the network failed ({when}): {why}" : "Isolation failed ({when}), the network was left as it was: {why}", { when: when(err.at), why: err.detail }))}</div>` : ""}
        ${canary ? `<div class="hint" style="margin:6px 0 0;font-size:11.5px;${trips.length ? bad : ""}">${esc(canary)}</div>` : ""}
        ${statusLine("v282-line")}
      </div>
      <div class="ep-sec" style="margin-top:10px">
        <div class="ep-sec-h"><span>${esc(t("v286DiffTitle", "Device Audit Timeline (What Changed?)"))}</span> <span class="badge" style="font-size:10px">${diffs.length}</span></div>
        ${diffs.length ? `<div style="max-height:320px;overflow:auto"><table class="v56-tbl" style="width:100%;font-size:11.5px"><thead><tr><th>${esc(t("wanTestColTime", "Time"))}</th><th>${esc(t("v83ColField", "Field"))}</th><th>${esc(t("v83ColBeforeAfter", "Before → After"))}</th></tr></thead>
          <tbody>${diffs.map((d) => `<tr><td style="font-family:monospace;white-space:nowrap">${esc(when(d.ts))}</td><td><strong>${esc(labels[d.field] || d.field)}</strong></td><td><code>${esc(shown(d.old))}</code> → <code>${esc(shown(d.new))}</code></td></tr>`).join("")}</tbody></table></div>`
          : `<div class="hint" style="margin:4px 0 0">${esc(t("v286DiffEmpty", "No hardware, OS, IP, or security changes recorded yet."))}</div>`}
      </div>`;
    const line = box.querySelector(".v282-line");
    const buttons = [...box.querySelectorAll("button")];
    const again = () => { if (box.isConnected) mount(box, agent); };
    box.querySelector("#v282-iso-btn").addEventListener("click", async () => {
      const host = agent.hostname || agent.agent_id;
      const label = iso.isolated ? t("v282UnisolateBtn", "Restore Network") : t("v282IsolateBtn", "Isolate Host Now");
      if (!iso.isolated && !(await window.Z9UI.confirm(tf("v90IsoQ", "Cut {host} off from the network? Only this Z9 server can reach it until you restore the network.", { host }), { danger: true, confirmText: label }))) return;
      await run(agent.agent_id, "ops/isolate", { isolate: !iso.isolated }, { line, buttons, stepUp: `${label} (${host})` });
      again();
    });
    box.querySelector("#v282-canary-btn").addEventListener("click", async () => {
      if (await run(agent.agent_id, "ops/canary-deploy", {}, { line, buttons })) again();
    });
  }

  window.Z9HostIsolation = { mount };
})();
