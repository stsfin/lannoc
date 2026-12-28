/* Z9 Control Center — The settings card Remote Network Probes. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, ensureCardVisibility, copyText, toast } = window.Z9Core;

  let _lastTokenInfo = null;
  const shQuote = (s) => `'${String(s).replace(/'/g, "'\\''")}'`;
  const psQuote = (s) => `'${String(s).replace(/'/g, "''")}'`;

  async function renderRemoteProbesCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v54-remote-probes-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v54-remote-probes-card";
      card.className = "settings-card";
      card.dataset.settingsCat = "discovery";
      card.dataset.v26Cat = "discovery";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }

    let data = { probes: [] };
    let loadErr = "";
    try {
      data = await fetchJson("/api/v52/probe/list");
      // A command whose token was used or ran out would only fail.
      if (_lastTokenInfo && !(data.activeEnrollTokens || []).some((x) => x.id === _lastTokenInfo.id)) _lastTokenInfo = null;
    } catch (e) { loadErr = e.message; }

    const origin = window.location.origin;
    const probes = data.probes || [];
    const onlineCount = probes.filter((p) => p.online).length;

    const tokenBox = _lastTokenInfo ? (() => {
      const args = (q) => ` --server ${q(origin)} --enroll ${q(_lastTokenInfo.enrollToken)}`
        + (_lastTokenInfo.siteName ? ` --site ${q(_lastTokenInfo.siteName)}` : "") + (_lastTokenInfo.subnet ? ` --subnet ${q(_lastTokenInfo.subnet)}` : "");
      const cmds = [
        ["Linux / macOS", `curl -fsSL ${shQuote(`${origin}/api/v52/probe/script`)} -o lannoc-agent.py && python3 lannoc-agent.py${args(shQuote)}`],
        ["Windows (PowerShell)", `Invoke-WebRequest -UseBasicParsing ${psQuote(`${origin}/api/v52/probe/script`)} -OutFile lannoc-agent.py; py -3 lannoc-agent.py${args(psQuote)}`],
      ];
      return `
        <div style="margin:10px 0;padding:10px;border:1px solid var(--accent,#38bdf8);border-radius:8px;background:rgba(56,189,248,.07)">
          <strong style="font-size:12px">${esc(t("probeHubEnrollReady", "One-Time Enrollment Command (valid 15 min)"))}</strong>
          ${cmds.map(([os, cmd]) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin:8px 0 4px">
            <span class="hint" style="margin:0">${esc(os)}</span>
            <button type="button" class="btn xs primary v54-copy-cmd" data-cmd="${esc(cmd)}">${esc(t("probeHubCopyCmd", "Copy Command"))}</button>
          </div>
          <code style="display:block;font-size:11px;word-break:break-all;padding:6px 8px;border-radius:6px;background:var(--surface,#0b1120);border:1px solid var(--border)">${esc(cmd)}</code>`).join("")}
        </div>
      `;
    })() : "";

    const probeRows = loadErr ? `<div class="hint" style="margin-top:8px">⚠ ${esc(loadErr)}</div>` : probes.length ? probes.map((p) => {
      const stCol = p.revoked ? "var(--red)" : (p.online ? "var(--green)" : "var(--muted)");
      const stTxt = p.revoked ? t("probeHubRevoked", "Revoked") : (p.online ? t("onlineWord", "online") : t("offlineWord", "offline"));
      const unm = Number(p.unmatchedCount || 0);
      return `
        <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;margin-top:8px;background:var(--surface,var(--panel-2))">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
              <strong style="font-size:12.5px">${esc(p.name)}</strong>
              ${p.siteName ? `<span class="badge">${esc(p.siteName)}</span>` : ""}
              ${p.subnet ? `<span class="badge">${esc(p.subnet)}</span>` : ""}
              <span class="badge" style="color:${stCol};border-color:${stCol}">${esc(stTxt)}</span>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              ${unm > 0 && !p.revoked ? `<button type="button" class="btn xs primary v54-probe-import" data-pid="${esc(p.id)}">${esc(t("nebulaImportBtn", "Import {n} device(s)").replace("{n}", unm))}</button>` : ""}
              ${!p.revoked && !p.agentId ? `<button type="button" class="btn xs danger v54-probe-revoke" data-pid="${esc(p.id)}">${esc(t("probeHubRevokeBtn", "Revoke"))}</button>` : ""}
              ${p.agentId ? "" : `<button type="button" class="btn xs v54-probe-del" data-pid="${esc(p.id)}">${esc(t("deleteBtn", "Delete"))}</button>`}
            </div>
          </div>
          <div class="hint" style="font-size:11px;margin-top:4px">
            ${esc(t("probeHubHostsSummary", "{online}/{total} hosts online · {matched} matched · {unmatched} new").replace("{online}", p.onlineCount).replace("{total}", p.hostCount).replace("{matched}", p.matchedCount).replace("{unmatched}", unm))}
            ${p.lastSeen ? ` · ${esc((window.Z9I18n?.formatTs?.(p.lastSeen, { seconds: true }) ?? (p.lastSeen || "").replace("T", " ").slice(0, 19)))}` : ""}
            ${p.agentId ? `<br>${esc(t("nscOwnSwitch", "This is the scan of a server. It is turned on and off on the RMM page."))}` : ""}
          </div>
        </div>
      `;
    }).join("") : `<div class="hint" style="margin-top:8px">${esc(t("probeHubNoProbes", "No remote probes enrolled yet. Generate a one-time enrollment token above and run lannoc-agent.py on any Linux/Pi/Windows host."))}</div>`;

    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>📡 ${esc(t("probeHubTitle", "Remote Network Probes (Multi-Site / CGNAT)"))}</h2>
          <span class="badge ${onlineCount ? "ok" : ""}">${onlineCount}/${probes.length} ${esc(t("onlineWord", "online"))}</span>
        </div>
        <button type="button" class="btn xs" id="v54-probe-ref">↻</button>
      </div>
      <p class="hint">${esc(t("probeHubSub", "Deploy the single-file, read-only lannoc-agent.py probe on branch offices, Raspberry Pis, or remote subnets behind CGNAT. Outbound-only HTTPS with short-lived enrollment tokens and instant revocation."))}</p>
      <div class="settings-grid-2" style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:8px 0">
        <div class="field">
          <label>${esc(t("probeHubSiteLabel", "Remote Site Name"))}</label>
          <input type="text" id="v54-site-in" placeholder="${esc(t("probeHubSitePh", "e.g. Branch Office"))}" />
        </div>
        <div class="field">
          <label>${esc(t("probeHubSubnetLabel", "Subnet CIDR (optional)"))}</label>
          <input type="text" id="v54-subnet-in" placeholder="${esc(t("probeHubSubnetPh", "Auto-detect if blank (e.g. 192.168.10.0/24)"))}" />
        </div>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <button type="button" class="btn primary" id="v54-gen-tok">🔑 ${esc(t("probeHubGenTokBtn", "Generate Enrollment Token"))}</button>
        <a class="btn" href="/api/v52/probe/script" download="lannoc-agent.py" style="text-decoration:none">⬇ ${esc(t("probeHubDownloadBtn", "Download lannoc-agent.py"))}</a>
      </div>
      ${tokenBox}
      <div id="v54-probe-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
      ${probeRows}
      <details style="margin-top:10px;border:1px solid var(--border);border-radius:10px;padding:8px 12px;background:var(--panel2)">
        <summary style="cursor:pointer;font-weight:600;font-size:12.5px">${esc(t("probeHubGuideTitle", "Remote Probe Install & Usage Manual (Linux, Raspberry Pi & Windows)"))}</summary>
        <div style="margin-top:8px;display:flex;flex-direction:column;gap:6px;font-size:12px;line-height:1.5">
          <div><strong>1. ${esc(t("probeHubGuideS1", "Quick Enroll & First Run"))}:</strong> ${esc(t("probeHubGuideS1D", "Enter a Site name above, click Generate Enrollment Token, and run the copied command on any Python 3.8+ host in the remote subnet. The single-use token automatically saves permanent credentials to ~/.lannoc-probe.json."))}</div>
          <div><strong>2. ${esc(t("probeHubGuideS2", "Run Permanently (Linux systemd / cron)"))}:</strong>
            <div style="font-family:monospace;font-size:11px;padding:6px 8px;border-radius:6px;background:var(--panel);border:1px solid var(--border);margin-top:4px">
              python3 /opt/lannoc-agent.py --interval 60
            </div>
          </div>
          <div><strong>3. ${esc(t("probeHubGuideS3", "Useful CLI Flags"))}:</strong> <code>--subnet 10.20.0.0/24</code> (${esc(t("probeHubGuideF1", "override auto-detected CIDR"))}), <code>--no-ports</code> (${esc(t("probeHubGuideF2", "ARP/ping only"))}), <code>--tls-pin SHA256</code> (${esc(t("probeHubGuideF3", "pin server certificate"))}), <code>--once</code> (${esc(t("probeHubGuideF4", "single scan for cron/Task Scheduler"))}).</div>
          <div><strong>4. ${esc(t("probeHubGuideS4", "Import Remote Devices"))}:</strong> ${esc(t("probeHubGuideS4D", "Once the probe reports in, click Import N device(s) above to add discovered remote hosts under their Site hub node on the Map."))}</div>
        </div>
      </details>
    `;

    card.querySelector("#v54-probe-ref")?.addEventListener("click", renderRemoteProbesCard);
    card.querySelector("#v54-gen-tok")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v54-probe-msg");
      try {
        const siteName = (card.querySelector("#v54-site-in")?.value || "").trim();
        const subnet = (card.querySelector("#v54-subnet-in")?.value || "").trim();
        _lastTokenInfo = await fetchJson("/api/v52/probe/enroll-token", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ siteName, subnet }),
        });
        renderRemoteProbesCard();
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err.message || String(err)}`;
      }
    });
    card.querySelectorAll(".v54-copy-cmd").forEach((b) => b.addEventListener("click", () => copyText(b.dataset.cmd)));
    card.querySelectorAll(".v54-probe-import").forEach((b) => b.addEventListener("click", async () => {
      const msg = card.querySelector("#v54-probe-msg");
      try {
        const res = await fetchJson("/api/v52/probe/import", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ probeId: b.dataset.pid }),
        });
        if (res.topology && window.Z9App?.applyLiveTopology) window.Z9App.applyLiveTopology(res.topology);
        toast(t("probeHubImportedOk", "Imported {n} remote device(s) onto the map.").replace("{n}", res.imported || 0), "ok");
        renderRemoteProbesCard();
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err.message || String(err)}`;
      }
    }));
    card.querySelectorAll(".v54-probe-revoke, .v54-probe-del").forEach((b) => b.addEventListener("click", async () => {
      const name = probes.find((p) => p.id === b.dataset.pid)?.name || "";
      const ask = t("prbAskStop", "{name} can no longer report after this and must be enrolled again. Its devices stay on the map. Continue?").replace("{name}", () => name);
      if (!(await window.Z9UI.confirm(ask, { danger: true, confirmText: b.textContent }))) return;
      try {
        await fetchJson("/api/v52/probe/revoke", { method: "POST", headers: authHeaders(), body: JSON.stringify({ probeId: b.dataset.pid, delete: b.classList.contains("v54-probe-del") }) });
      } catch (e) { toast(e.message, "err"); }
      renderRemoteProbesCard();
    }));
  }

  function boot() {
    renderRemoteProbesCard();
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(renderRemoteProbesCard, 150));
    window.addEventListener("z9:signed-in", renderRemoteProbesCard);
    window.addEventListener("z9:langchange", renderRemoteProbesCard);
  }

  boot();
})();
