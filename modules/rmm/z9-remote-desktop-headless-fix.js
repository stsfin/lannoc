/* Z9 Control Center — Remote Desktop, "Fix Headless Display": for a Windows computer without a monitor, or whose session an RDP connection took along. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postConfirmed, rmmHeaders } = window.LanMapCore;
  const API = "/api/v56/rmm-agent/";
  const NO_PICTURE_MS = 15000;

  // driver: the part that installs a virtual display.
  const fixScript = (driver) => [
    "$ErrorActionPreference = 'Continue'",
    "$agentVer = (& 'C:\\Program Files\\LAN-NOC-Agent\\lannoc-agent.exe' --version 2>$null) -join ' '",
    "if (-not $agentVer) { $agentVer = 'unknown' }",
    "Write-Output ('Agent binary: ' + $agentVer)",
    "$monitors = @(Get-CimInstance -Namespace root\\wmi -ClassName WmiMonitorBasicDisplayParams -ErrorAction SilentlyContinue)",
    "$gpus = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)",
    "$hasVdd = ($gpus -match 'Virtual Display|Parsec|IddSample|Indirect|VMware|Hyper-V|QXL|VirtIO|Red Hat|VBox').Count -gt 0",
    "Write-Output ('Monitors detected: ' + $monitors.Count + ' | Video adapters: ' + ($gpus -join ', '))",
    "if ($monitors.Count -eq 0 -and -not $hasVdd) {",
    "  Write-Output 'No monitor or virtual display detected: installing the Virtual Display Driver...'",
    ...driver.split("\n").filter(Boolean).map((l) => "  " + l),
    "} else {",
    "  Write-Output 'Display surface / virtual adapter already present.'",
    "}",
    "$qsRaw = (query session 2>&1) | Out-String",
    "Write-Output (\"Sessions:`n\" + $qsRaw.Trim())",
    "$qs = $qsRaw -split \"`r?`n\"",
    "$attached = $false",
    "foreach ($ln in $qs) {",
    "  if ($ln -match '\\s+(\\d+)\\s+(Disc|Active)\\s') {",
    "    $id = [int]$Matches[1]",
    "    if ($id -gt 0 -and ($ln -notmatch 'console')) {",
    "      Write-Output ('Attaching session ' + $id + ' to console via tscon...')",
    "      & tscon $id /dest:console 2>&1 | Out-String | Write-Output",
    "      $attached = $true; break",
    "    }",
    "  }",
    "}",
    "if (-not $attached) { Write-Output 'No disconnected/RDP user session needed tscon transfer (Console already active).' }",
  ].join("\n");

  // One colour all over: black, or the grey-blue that the helper sends when Windows draws nothing.
  function isBlank(img) {
    const c = document.createElement("canvas");
    c.width = c.height = 8;
    const pen = c.getContext("2d");
    pen.drawImage(img, 0, 0, 8, 8);
    const d = pen.getImageData(0, 0, 8, 8).data;
    const near = (i, rgb) => rgb.every((v, k) => Math.abs(d[i + k] - v) <= 8);
    for (let i = 0; i < d.length; i += 4) if (!near(i, [0, 0, 0]) && !near(i, [15, 23, 42])) return false;
    return true;
  }

  function headlessFix(rd) {
    const { ag, img } = rd, btn = rd.$("v56-rd-fix-headless");
    if (rd.isMac) return null;
    let since = Date.now();

    async function run() {
      let driver = "Write-Output 'Virtual Display Driver script unavailable from the server.'";
      try { driver = (await fetchJson(`${API}virtual-display-block`, { headers: rmmHeaders() })).script || driver; } catch (_) {}
      const sent = await postConfirmed(`${API}dispatch`, {
        agent_id: ag.agent_id, shell: "powershell", script_name: "Fix Headless Display (tscon + Virtual Display)", script: fixScript(driver),
      }, `${btn.textContent.trim()} (${ag.hostname})`);
      if (!sent) return;
      const { follow, failText, stageText } = window.LanNocEpTools;
      const box = document.createElement("div");
      box.style.cssText = "display:flex;flex-direction:column;gap:10px";
      box.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
          <span id="v56-hf-lbl" style="font-size:12.5px;font-weight:600">${esc(t("v56RdFixRunning", "Running headless display fix on endpoint (Virtual Display check + tscon)…"))}</span>
          <span id="v56-hf-pct" class="badge">${esc(stageText("queued"))}</span>
        </div>
        <pre id="v56-hf-out" style="margin:0;padding:8px 10px;border-radius:8px;background:#090d16;border:1px solid var(--border);font-size:11px;max-height:190px;overflow:auto;white-space:pre-wrap;color:#cbd5e1">${esc(t("v56RdFixQueued", "Command queued — waiting for next agent check-in…"))}</pre>
        <div style="display:flex;justify-content:flex-end;gap:8px">
          <button type="button" class="btn xs primary" id="v56-hf-reconn" style="display:none">${ico("monitor", 12)} ${esc(t("v56RdFixReconnect", "Reconnect Remote Desktop"))}</button>
          <button type="button" class="btn xs" id="v56-hf-close">${esc(t("closeBtn", "Close"))}</button>
        </div>`;
      const $ = (id) => box.querySelector(`#v56-hf-${id}`);
      const win = window.LanMapUI.openModal({ title: `${t("v56RdFixTitle", "Fix Headless Display")} — ${ag.hostname}`, icon: "monitor", maxWidth: "560px", content: box });
      const close = () => window.LanMapUI.closeModal(win);
      $("close").addEventListener("click", close);
      $("reconn").addEventListener("click", () => { close(); rd.reopen(); });
      const res = await follow(ag.agent_id, sent.command?.cmd_id || "", (stage) => { $("pct").textContent = stageText(stage); }, 10);
      if (res?.output) $("out").textContent = res.output;
      $("pct").textContent = res?.ok ? "✓" : t("v87StFailed", "Failed");
      $("pct").className = `badge ${res?.ok ? "ok" : "err"}`;
      $("lbl").textContent = res?.ok ? t("v56RdFixDone", "Headless display fix finished! Click Reconnect Remote Desktop below.")
        : res ? t("v56RdFixFailed", "Headless display fix reported an error — check output below.") : failText(null);
      $("reconn").style.display = "";
    }
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try { await run(); } catch (e) { toast(e.message, "err"); }
      btn.disabled = false;
    });
    img.addEventListener("load", () => { btn.style.display = isBlank(img) ? "" : "none"; });
    return {
      apply() { if (rd.frameSeq <= 0 && Date.now() - since > NO_PICTURE_MS) btn.style.display = ""; },
      reset() { since = Date.now(); },
    };
  }

  window.LanMapRemoteDesktopParts.headlessFix = headlessFix;
})();
