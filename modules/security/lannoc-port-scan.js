/* Z9 Control Center — Deep port scan: all 65,535 TCP ports of one device, or of every online device one after the other. */
(() => {
  "use strict";

  const { t, esc, trMsg, nodeIp, fmtNum } = window.LanMapCore;
  const { addBox, boxHead, redText, get, post, allNodes, nodeOptions } = window.LanMapNocSuite;
  const PATH = "/api/noc/deep-ports";
  const ALL_PORTS = 65535;
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));

  // The running or the last scan. It goes on when the window is closed, and shows again when it is opened.
  let scan = null;

  const statusWord = (status) => ({
    running: t("runningWord", "Running"), done: t("v90SvcExited", "Finished"), cancelled: t("v64CmdStCancelled", "cancelled"),
  }[status] || t("loadingWord", "Loading..."));

  const portBadges = (ports) => (ports || []).map((p) => `<span class="badge ok" style="margin:2px">${esc(p.port)}${p.service ? ` (${esc(p.service)})` : ""}</span>`).join("");

  function progressHtml() {
    const { targets, at, job } = scan;
    const pct = Math.max(0, Math.min(100, Number(job.percent || 0)));
    const many = targets.length > 1;
    const overall = Math.min(100, Math.round(((at + pct / 100) / targets.length) * 100));
    return `
      ${many ? `
        <div class="nocp-row" style="margin-bottom:4px;font-size:11.5px"><span><strong>${esc(t("allDevicesOpt", "All Devices (Online)"))}</strong> — ${at + 1} / ${targets.length} (${overall}%)</span></div>
        <div class="nocp-prog" style="margin-bottom:8px;height:7px"><div style="width:${overall}%"></div></div>` : ""}
      <div class="nocp-row"><span><strong>${esc(many ? `${targets[at].label} (${targets[at].ip})` : targets[at].ip)}</strong> · ${esc(statusWord(job.status))} — ${fmtNum(job.scanned || 0)} / ${fmtNum(ALL_PORTS)} (${pct}%)</span><span class="hint">${((job.durationMs || 0) / 1000).toFixed(1)}s</span></div>
      <div class="nocp-prog" style="height:8px"><div style="width:${pct || 2}%"></div></div>
      <div style="margin-top:4px">${portBadges(job.openPorts) || (scan.running ? `<span class="hint">${esc(t("noOpenPortsYet", "No open ports found yet..."))}</span>` : "—")}</div>`;
  }

  const resultsHtml = () => `
    <table class="nocp-table" style="margin-top:6px"><thead><tr><th>${esc(t("colDevice", "Device"))}</th><th>IP</th><th>${esc(t("openPortsCol", "Open Ports"))}</th></tr></thead><tbody>${
      scan.results.map((r) => `<tr><td>${esc(r.label)}</td><td>${esc(r.ip)}</td><td>${r.error ? redText(r.error) : `${portBadges(r.openPorts) || "—"}${r.status === "cancelled" ? ` <span class="hint">${esc(statusWord(r.status))}</span>` : ""}`}</td></tr>`).join("")
    }</tbody></table>`;

  function show() {
    const out = document.getElementById("nocp-ps-status");
    if (!out || !scan) return;
    const failed = scan.targets.length === 1 && scan.results[0]?.error;
    out.innerHTML = failed ? redText(failed) : scan.running || scan.targets.length === 1 ? progressHtml() : resultsHtml();
    document.getElementById("nocp-ps-start").disabled = scan.running;
    const cancel = document.getElementById("nocp-ps-cancel");
    cancel.style.display = scan.running ? "" : "none";
    cancel.disabled = scan.stopped;
  }

  // One device: asks every second how far it is. A question that is lost on the way is asked again.
  async function scanOne(ip) {
    scan.job = {};
    show();
    scan.job = await post(PATH, { ip, profile: scan.profile });
    let lost = 0;
    while (scan.job.status === "running") {
      show();
      if (scan.stopped) {
        await post(PATH, { action: "cancel", jobId: scan.job.jobId });
        return { ...scan.job, status: "cancelled" };
      }
      await wait(1000);
      try {
        scan.job = await get(`${PATH}?jobId=${encodeURIComponent(scan.job.jobId)}`);
        lost = 0;
      } catch (e) {
        if (e.status || ++lost > 4) throw e;
      }
    }
    if (scan.job.status === "error") throw new Error(trMsg(scan.job.error || t("errorWord", "Error")));
    return scan.job;
  }

  async function startScan(targets, profile) {
    scan = { targets, profile, at: 0, job: {}, results: [], running: true, stopped: false };
    for (const [i, target] of targets.entries()) {
      if (scan.stopped) break;
      scan.at = i;
      let res;
      try { res = await scanOne(target.ip); } catch (e) { res = { error: e.message }; }
      scan.job = { ...scan.job, status: res.status };
      scan.results.push({ ...target, ...res, ip: target.ip });
    }
    scan.running = false;
    show();
  }

  function draw(box) {
    box.innerHTML = `
      ${boxHead("search", t("deepPortScannerTitle", "Deep / Slow TCP Port Scanner (All 1–65,535 Ports)"), t("deepPortScannerDesc", "Scan all 65,535 TCP ports on a single host or sequentially across all online devices to uncover hidden services and non-standard ports."))}
      <div class="nocp-row">
        <select id="nocp-ps-node"><option value="">${esc(t("selectDeviceOpt", "-- Select device --"))}</option><option value="__all__">${esc(t("allDevicesOpt", "All Devices (Online)"))}</option>${nodeOptions()}</select>
        <input type="text" id="nocp-ps-ip" placeholder="192.168.0.1" style="width:140px" />
        <select id="nocp-ps-profile">
          <option value="deep">${esc(t("deepScanFast", "Deep Scan (All 65,535 ports — Fast)"))}</option>
          <option value="slow">${esc(t("slowScanStealth", "Slow / Throttled Scan (All 65,535 ports — Gentle)"))}</option>
        </select>
        <button type="button" class="btn primary xs" id="nocp-ps-start">${esc(t("startDeepScan", "Start Full Scan"))}</button>
        <button type="button" class="btn xs" id="nocp-ps-cancel" style="display:none">${esc(t("cancelBtn", "Cancel"))}</button>
      </div>
      <div id="nocp-ps-status"></div>
    `;
    const q = (sel) => box.querySelector(sel);
    const sel = q("#nocp-ps-node"), ipInp = q("#nocp-ps-ip");
    sel.onchange = () => {
      const all = sel.value === "__all__";
      ipInp.disabled = all;
      ipInp.placeholder = all ? t("allDevicesOpt", "All Devices (Online)") : "192.168.0.1";
      if (all) ipInp.value = "";
      else if (sel.value) ipInp.value = sel.value;
    };
    const hint = (text) => { q("#nocp-ps-status").innerHTML = `<span class="hint">${esc(text)}</span>`; };
    q("#nocp-ps-start").onclick = () => {
      const ip = ipInp.value.trim();
      const targets = sel.value === "__all__"
        ? allNodes().filter((n) => nodeIp(n) && window.LanMapApp.getNodeOnlineState(n) !== false).map((n) => ({ label: n.label || n.id, ip: nodeIp(n) }))
        : ip ? [{ label: ip, ip }] : null;
      if (!targets) hint(t("selectDeviceOpt", "-- Select device --"));
      else if (!targets.length) hint(t("noOnlineDevices", "No online devices with IP addresses found."));
      else startScan(targets, q("#nocp-ps-profile").value);
    };
    q("#nocp-ps-cancel").onclick = () => { scan.stopped = true; show(); };
    show();
  }

  addBox("ports", 10, draw);
})();
