/* Z9 Control Center — The page that runs a script on a device over SSH, and its saved scripts. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, drawCard, askDelete, say, press, nodeIp } = window.LanMapCore;

  const tab = window.LanMapAutomationTab;
  let _conOut = null;    // what the console said last
  let _conRuns = false;

  function renderQuickConsole(host) {
    const topoNodes = (window.LanMapApp?.getData?.()?.nodes || []).map((n) => ({ ...n, ip: nodeIp(n) })).filter((n) => n.ip);
    drawCard(host, `
      <div class="settings-card" style="max-width:1180px;margin:0 auto">
        <div class="settings-card-head">
          <h2>🖥️ ${esc(t("v41ConsoleTitle", "Quick Remote Console (Bash SSH & PowerShell)"))}</h2>
          <button type="button" class="btn xs primary" id="v41-con-run" ${_conRuns ? "disabled" : ""}>▶ ${esc(t("v41ConsoleRun", "Run Script"))}</button>
        </div>
        <div class="v24-row" style="margin-bottom:8px">
          <select id="v41-con-mode" style="width:190px">
            <option value="bash_ssh">🐚 ${esc(t("v41ConBashOpt", "Bash via SSH"))}</option>
            <option value="powershell_ssh">🪟 ${esc(t("v41ConPsSshOpt", "PowerShell via SSH"))}</option>
            <option value="powershell_local">💻 ${esc(t("v41ConPsLocOpt", "Local PowerShell"))}</option>
          </select>
          <input id="v41-con-host" list="v41-host-dl" type="text" placeholder="${esc(t("v41ConHostPh", "Host / IP (e.g. 192.168.1.41)"))}" style="flex:1;min-width:150px" />
          <datalist id="v41-host-dl">${topoNodes.map((n) => `<option value="${esc(n.ip)}">${esc(n.label || n.id)}</option>`).join("")}</datalist>
          <input id="v41-con-user" type="text" value="root" placeholder="${esc(t("v41ConUserPh", "User"))}" style="width:110px" />
          <input id="v41-con-port" type="number" value="22" style="width:68px" />
          <select id="v41-con-key" style="width:185px">
            <option value="">${esc(t("v41DefSshKey", "(Default SSH key / agent)"))}</option>
            ${tab.data.sshKeys.map((k) => `<option value="${esc(k.id)}">🔑 ${esc(k.name)}</option>`).join("")}
          </select>
        </div>
        <div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:6px">
          <button type="button" class="btn xs v41-preset" data-cmd="uptime && uname -a && df -h /">${esc(t("v41PreLinux", "Linux Health"))}</button>
          <button type="button" class="btn xs v41-preset" data-cmd="ip -br a">ip -br a</button>
          <button type="button" class="btn xs v41-preset" data-cmd="docker ps --format 'table {{.Names}}\t{{.Status}}'">docker ps</button>
          <button type="button" class="btn xs v41-preset" data-cmd="Get-ComputerInfo | Select CsName,OsName,OsUptime">${esc(t("v41PreWinInfo", "Win Info"))}</button>
          <button type="button" class="btn xs v41-preset" data-cmd="Get-Service | Where-Object Status -eq Running | Select -First 12">${esc(t("v41PreWinSvc", "Win Services"))}</button>
        </div>
        <div class="v24-row" style="margin-bottom:6px">
          <input id="v41-con-sname" type="text" placeholder="${esc(t("v41ConScriptNamePh", "Save script as (e.g. Restart Nginx)…"))}" style="flex:1;min-width:180px" />
          <button type="button" class="btn xs" id="v41-con-save">💾 ${esc(t("v41ConSaveScript", "Save Script"))}</button>
        </div>
        ${tab.data.scripts.length ? `<div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
          <span class="hint" style="font-size:11px">📚 ${esc(t("v41ConSavedTitle", "Saved"))}:</span>
          ${tab.data.scripts.map((s) => `<span style="display:inline-flex;align-items:center;gap:2px"><button type="button" class="btn xs v41-sscr-load" data-id="${esc(s.id)}">📜 ${esc(s.name)}</button><button type="button" class="btn xs danger v41-sscr-del" data-id="${esc(s.id)}" style="padding:1px 4px">✕</button></span>`).join("")}
        </div>` : ""}
        <textarea id="v41-con-scr" rows="4" placeholder="${esc(t("v41ConCmdPh", "Enter Bash or PowerShell commands…"))}" style="width:100%;font-family:ui-monospace,monospace;font-size:12px;padding:8px;margin-bottom:8px">uptime</textarea>
        <div class="v41-console-out" id="v41-con-out">${esc(_conRuns ? t("v41ConRunning", "Running…") : _conOut ?? t("v41ConReady", "Ready. Select a host & SSH key, then click ▶ Run Script."))}</div>
      </div>
    `);
    host.querySelectorAll(".v41-preset").forEach((b) => b.addEventListener("click", () => { host.querySelector("#v41-con-scr").value = b.dataset.cmd; }));
    host.querySelector("#v41-con-save")?.addEventListener("click", async () => {
      const name = host.querySelector("#v41-con-sname")?.value?.trim();
      const script = host.querySelector("#v41-con-scr")?.value?.trim();
      const out = host.querySelector("#v41-con-out");
      if (!name || !script) { if (out) out.textContent = "⚠️ " + t("v41ConScriptNamePh", "Enter a script name and commands."); return; }
      try {
        const res = await fetchJson("/api/v41/scripts", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            name,
            script,
            mode: host.querySelector("#v41-con-mode")?.value || "bash_ssh",
            host: host.querySelector("#v41-con-host")?.value?.trim() || "",
            user: host.querySelector("#v41-con-user")?.value?.trim() || "root",
            port: Number(host.querySelector("#v41-con-port")?.value || 22),
            keyId: host.querySelector("#v41-con-key")?.value || "",
          }),
        });
        tab.data.scripts = res.scripts || [];
        renderQuickConsole(host);
      } catch (e) { if (out) out.textContent = "❌ " + trMsg(e.message); }
    });
    host.querySelectorAll(".v41-sscr-load").forEach((b) => b.addEventListener("click", () => {
      const s = tab.data.scripts.find((x) => x.id === b.dataset.id);
      if (!s) return;
      host.querySelector("#v41-con-sname").value = s.name || "";
      host.querySelector("#v41-con-scr").value = s.script || "";
      if (s.mode) host.querySelector("#v41-con-mode").value = s.mode;
      if (s.host) host.querySelector("#v41-con-host").value = s.host;
      if (s.user) host.querySelector("#v41-con-user").value = s.user;
      if (s.port) host.querySelector("#v41-con-port").value = s.port;
      if (s.keyId !== undefined) host.querySelector("#v41-con-key").value = s.keyId;
    }));
    host.querySelectorAll(".v41-sscr-del").forEach((b) => press(b, async () => {
      if (!(await askDelete(tab.data.scripts.find((x) => x.id === b.dataset.id)?.name || ""))) return;
      const res = await fetchJson("/api/v41/scripts/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
      tab.data.scripts = res.scripts || [];
      renderQuickConsole(host);
    }));
    host.querySelector("#v41-con-run")?.addEventListener("click", async (ev) => {
      const body = {
        mode: host.querySelector("#v41-con-mode")?.value,
        host: host.querySelector("#v41-con-host")?.value?.trim(),
        user: host.querySelector("#v41-con-user")?.value?.trim(),
        port: Number(host.querySelector("#v41-con-port")?.value || 22),
        keyId: host.querySelector("#v41-con-key")?.value || "",
        script: host.querySelector("#v41-con-scr")?.value || "",
      };
      _conRuns = ev.currentTarget.disabled = true;
      say("v41-con-out", t("v41ConRunning", "Running…"));
      try {
        const res = await fetchJson("/api/v41/console/run", { method: "POST", headers: authHeaders(), body: JSON.stringify(body) });
        _conOut = `[Exit ${res.exitCode} · ${res.durationMs}ms · ${res.mode} @ ${res.host}]\n` + (res.stdout || "") + (res.stderr ? `\n--- STDERR ---\n${res.stderr}` : "");
      } catch (e) { _conOut = "❌ " + trMsg(e.message); }
      _conRuns = false;
      say("v41-con-out", _conOut);  // the page may have been drawn again meanwhile
      const btn = document.getElementById("v41-con-run");
      if (btn) btn.disabled = false;
    });
  }

  tab.pages.console = renderQuickConsole;

  window.LanMapHelp.registerTopic("console", "v90HelpTConsole", "Quick remote console", [["v90HelpConsole1", "Run Bash or PowerShell over SSH on a host, or PowerShell on the Z9 Control Center server itself. Presets such as Linux Health fill in common commands."], ["v90HelpConsole2", "For computers with the Z9 Control Center agent, the Web Terminal on the RMM endpoint page needs no open SSH port."]]);
})();
