/* Z9 Control Center — The tab that makes install commands for new endpoints, with the tokens for many devices. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.Z9Core;
  const { tFill } = window.Z9RmmWords;
  const { S, reloadRmmPage, rmmHeaders, uiConfirm } = window.Z9RmmStore;
  const { latestAgentVer } = window.Z9RmmFacts;
  const pinnedInstallCmd = window.Z9PinnedInstallCmd;

  function deployHtml() {
    const originUrl = (window.location && window.location.origin) ? window.location.origin : "http://127.0.0.1:8080";
    const deployCustOpts = S.customers.map((c) => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join("");
    const deployGrpOpts = S.groups.map((g) => `<option value="${esc(g.id)}">${esc(g.name)}</option>`).join("");
    return `
      <div class="settings-card" style="margin:0;gap:12px">
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("key", 15)} ${esc(t("rmmDeployTitle", "Deploy / Enroll Native Rust RMM Agent"))}</h3>
          <span class="badge" style="font-size:11px">v${esc(latestAgentVer())} · ${esc(t("rmmDeployAgentSignedBadge", "Signed commands (HMAC-SHA256)"))}</span>
        </div>
        <p class="hint" style="margin:0;font-size:12px">${esc(t("rmmDeployDesc", "Generate a single-use enrollment token and 1-line installer for Windows (Workstation / Server), Linux (systemd), or macOS (launchd)."))} ${esc(t("nscDeploy", "A server can also scan the networks it is on. Turn that on under {b}.", { b: t("rmmDeployDeepControlBtn", "Deep Control & Apps") }))}</p>
        ${window.Z9Business?.onlyHereHtml() || ""}
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;align-items:end">
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span>${esc(t("rmmDeployTargetOs", "Target OS & Role"))}</span>
            <select id="v55-rmm-os">
              <option value="linux">Linux (systemd · x86_64 / aarch64 / 32-bit ARM)</option>
              <option value="linux_py">${esc(t("rmmDeployOsLinuxPy", "Other Linux (Python agent · any CPU, Python 3.6+)"))}</option>
              <option value="windows">Windows Workstation (PowerShell Service)</option>
              <option value="windows_server">Windows Server (Unattended-Capable + LAN Probe)</option>
              <option value="macos">macOS 12+ (launchd · Apple Silicon / Intel)</option>
            </select>
          </label>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span style="display:flex;justify-content:space-between;align-items:center;gap:6px">
              <span>${esc(t("rmmDeployMspCustLabel", "Customer / Tenant"))}</span>
              <button type="button" class="btn xs" id="v55-rmm-new-cust" style="padding:1px 6px;font-size:10.5px">+ ${esc(t("rmmDeployNewCustBtn", "Create Site / Tenant"))}</button>
            </span>
            <select id="v55-rmm-cust">
              <option value="">${esc(t("rmmDeployMspDefaultCust", "— Default / Internal —"))}</option>
              ${deployCustOpts}
            </select>
          </label>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span style="display:flex;justify-content:space-between;align-items:center;gap:6px">
              <span>${esc(t("rmmDeployGroupLabel", "Asset Group"))}</span>
              <button type="button" class="btn xs" id="v55-rmm-new-grp" style="padding:1px 6px;font-size:10.5px">+ ${esc(t("rmmDeployNewGrpBtn", "Create Asset Group"))}</button>
            </span>
            <select id="v55-rmm-grp">
              <option value="">${esc(t("rmmDeployNoGroup", "— None —"))}</option>
              ${deployGrpOpts}
            </select>
          </label>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span>${esc(t("rmmDeploySiteLabel", "Site (optional)"))}</span>
            <select id="v55-rmm-site"></select>
          </label>
        </div>
        <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);display:flex;flex-direction:column;gap:4px">
          <label class="check-row" style="font-size:12px;font-weight:600">
            <input type="checkbox" id="v55-rmm-allow-exec" />
            <span>${esc(t("rmmDeployExecLbl", "Enable Remote Execution & Remote Desktop during install (&exec=1)"))}</span>
          </label>
          <div class="hint" style="margin:0;font-size:11px">${esc(t("rmmDeployExecHint", "OFF (default) = Read-Only Telemetry only (safest for passive monitoring). ON = writes allow_remote_exec=true into local config.json so this endpoint accepts HMAC-SHA256 signed scripts, patch installs, file transfer, and Remote Desktop."))}</div>
        </div>
        <div id="v66-vdd-wrap" style="display:none;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);flex-direction:column;gap:4px">
          <label class="check-row" style="font-size:12px;font-weight:600">
            <input type="checkbox" id="v66-rmm-vdd" />
            <span>${esc(t("rmmDeployVddLbl", "Install a virtual display (for computers without a monitor)"))}</span>
          </label>
          <div class="hint" style="margin:0;font-size:11px">${esc(t("rmmDeployVddHint", "A server, VM or mini PC without a monitor often has no screen to show, so remote desktop stays black or tiny. This installs the free Virtual Display Driver (MIT licence): Windows then sees a monitor and draws the desktop and the sign-in screen. The driver is checked before it is installed (fixed version, SHA-256 and signature). Leave it off for computers with a monitor: they would get an extra, invisible screen. Remove it in Device Manager under Display adapters."))}</div>
        </div>
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;max-width:420px">
          <span>${esc(t("rmmDeployTokModeLbl", "Installer token"))}</span>
          <select id="v55-rmm-tok-mode">
            <option value="single">${esc(t("rmmDeployTokModeSingle", "Single device · expires in 15 min (most secure)"))}</option>
            <option value="3600">${esc(t("rmmDeployTokMode1h", "Mass deployment · any number of devices for 1 hour"))}</option>
            <option value="28800">${esc(t("rmmDeployTokMode8h", "Mass deployment · any number of devices for 8 hours"))}</option>
            <option value="86400">${esc(t("rmmDeployTokMode24h", "Mass deployment · any number of devices for 24 hours"))}</option>
            <option value="604800">${esc(t("rmmDeployTokMode1w", "Mass deployment · any number of devices for 1 week"))}</option>
            <option value="unlimited">${esc(t("rmmDeployTokModeUnlimited", "Autopilot / MDM image · any number of devices, no expiry"))}</option>
          </select>
          <span class="hint" style="margin:0;font-size:11px">${esc(t("rmmDeployTokModeHint", "A mass deployment token works on every device that runs it until it expires: use it for GPO, Intune or migrating from another RMM, keep it private, and revoke it when the rollout is done."))}</span>
          <span class="hint" id="v68-tok-unlimited-warn" style="display:none;margin:0;font-size:11px;color:var(--warn,#f59e0b)">${esc(t("rmmDeployTokUnlimitedWarn", "Only for Windows Autopilot, Intune, Jamf or another MDM that installs the agent while preparing new devices, often months after the profile was made. The token never expires: anyone who gets it can enroll a device into this tenant until you revoke it. Keep it only inside the MDM profile or image, never in scripts, tickets or e-mail, and revoke it when the profile is retired. For a one-off rollout use a token that expires."))}</span>
        </label>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn primary" id="v55-rmm-gen-token">${ico("key", 13)} ${esc(t("rmmDeployGenToken", "Generate 1-Line Installer"))}</button>
          <button type="button" class="btn" id="v55-rmm-open-manual">${ico("fileText", 13)} ${esc(t("rmmDeployOpenManual", "Agent Manual"))}</button>
          <button type="button" class="btn" id="v55-rmm-open-probes">${ico("radio", 13)} ${esc(t("rmmDeployOpenProbes", "Standalone Remote Probes ↗"))}</button>
          <span id="v55-rmm-enroll-status" class="hint" style="margin:0;font-size:11.5px"></span>
        </div>
        <div id="v55-rmm-install-box" style="display:none;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <strong style="font-size:12px">${esc(t("rmmDeployInstallCmdTitle", "One-Line Installer Command"))} <span id="v55-rmm-tok-exp" class="hint" style="font-weight:400"></span></strong>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <a class="btn xs" id="v78-rmm-dl-script" href="#" style="display:none;text-decoration:none">${ico("download", 12)} ${esc(t("rmmDeployDownloadGpoBtn", "Download GPO / Intune Script"))}</a>
              <button type="button" class="btn xs primary" id="v55-rmm-copy-cmd">${ico("copy", 12)} ${esc(t("copyBtn", "Copy"))}</button>
            </div>
          </div>
          <pre id="v55-rmm-cmd-out" style="margin:0;padding:10px;border-radius:8px;background:#0b1220;color:#e2e8f0;font-size:11.5px;overflow-x:auto;white-space:pre-wrap;word-break:break-all"></pre>
          <div id="v55-rmm-mass-note" class="hint" style="display:none;margin:0;font-size:11.5px;color:var(--warn,#f59e0b)"></div>
          <div class="hint" style="margin:0;font-size:11px">Server URL: <code>${esc(originUrl)}</code> · ${esc(t("rmmDeployHint", "Run as Administrator (Windows) or root/sudo (Linux/macOS). Enrolled endpoints automatically appear in the Endpoints tab."))}</div>
        </div>
        <div id="v55-rmm-mass-list" style="display:none;flex-direction:column;gap:6px"></div>
      </div>
    `;
  }

  function wireDeploy(view) {
    // Site: the shared site list (map, networks, RMM, probes) with "Create new…".
    window.Z9Sites?.mountPicker(view.querySelector("#v55-rmm-site"), "", null, [
      ...S.customers.flatMap((c) => c.sites || []),
      ...S.agents.map((a) => a.site),
    ]);
    view.querySelector("#v55-rmm-new-cust")?.addEventListener("click", async () => {
      const name = window.Z9UI?.prompt
        ? await window.Z9UI.prompt(t("rmmDeployNewCustPrompt", "Enter Customer / Tenant name (e.g. Acme Corp):"), "", { title: t("rmmDeployNewCustBtn", "Create Site / Tenant") })
        : prompt(t("rmmDeployNewCustPrompt", "Enter Customer / Tenant name (e.g. Acme Corp):"));
      if (!name || !String(name).trim()) return;
      const siteStr = (view.querySelector("#v55-rmm-site")?.value || "").trim();
      try {
        await fetchJson("/api/v56/rmm-agent/customers/save", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ name: String(name).trim(), sites: siteStr, contact: "" }),
        });
        toast(t("rmmDeployMspCustSavedToast", "Customer saved."));
        await reloadRmmPage(true);
      } catch (err) {
        toast(err.message, "err");
      }
    });
    view.querySelector("#v55-rmm-new-grp")?.addEventListener("click", async () => {
      const gname = window.Z9UI?.prompt
        ? await window.Z9UI.prompt(t("rmmDeployNewGrpPrompt", "Enter Asset Group name (e.g. Windows Servers):"), "", { title: t("rmmDeployNewGrpBtn", "Create Asset Group") })
        : prompt(t("rmmDeployNewGrpPrompt", "Enter Asset Group name (e.g. Windows Servers):"));
      if (!gname || !String(gname).trim()) return;
      const custId = view.querySelector("#v55-rmm-cust")?.value || "";
      const osSel = view.querySelector("#v55-rmm-os")?.value || "";
      const roleFilter = osSel === "windows_server" ? "server" : "";
      try {
        await fetchJson("/api/v56/rmm-agent/groups/save", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ name: String(gname).trim(), customer_id: custId, role_filter: roleFilter, os_filter: "", site_filter: "" }),
        });
        toast(t("rmmDeployGrpSavedToast", "Asset group saved."));
        await reloadRmmPage(true);
      } catch (err) {
        toast(err.message, "err");
      }
    });
    view.querySelector("#v55-rmm-open-probes")?.addEventListener("click", () => {
      window.Z9SettingsCards.open("v54-remote-probes-card");
    });
    view.querySelector("#v55-rmm-open-manual")?.addEventListener("click", () => {
      window.Z9UI.openModal({ title: t("rmmDeployGuideTitle", "RMM Agent Install & Security Manual (Linux systemd, Windows Service / GPO & Auto-Update)"), icon: "fileText", maxWidth: "720px", content: `
        <div style="display:flex;flex-direction:column;gap:10px;font-size:12.5px;line-height:1.55">
            <div><strong>${esc(t("rmmDeployManWinTitle", "1. Windows (Workstation & Server):"))}</strong> ${tFill("rmmDeployManWinBodyT", "Run the generated 1-line PowerShell command in an elevated (Administrator) PowerShell window. The installer uses TLS 1.2 + {0} (works cleanly on Windows Server with IE Enhanced Security ON), registers the {1} Windows Service, and locks {2} ACLs to {3} & {4}.", "<code>-UseBasicParsing</code>", "<code>LANNOCAgent</code>", "<code>config.json</code>", "<code>SYSTEM</code>", "<code>Administrators</code>")}</div>
            <div><strong>${esc(t("rmmDeployManLinuxTitle", "2. Linux (systemd) & macOS (launchd):"))}</strong> ${tFill("rmmDeployManLinuxBodyT", "Run the generated {0} command on Debian/Ubuntu/RHEL/Rocky/Alma/Alpine (x86_64 & aarch64) or macOS 12+ (Apple Silicon & Intel).", "<code>curl | sudo bash</code>")}</div>
            <div><strong>${esc(t("rmmDeployManOverTitle", "3. Overinstall & Intune / GPO Repair:"))}</strong> ${esc(t("rmmDeployManOverBody", "Re-running a fresh 1-line installer safely stops and replaces an existing agent service (useful for self-healing pushes via Intune, GPO, or PDQ)."))}</div>
            <div><strong>${esc(t("rmmDeployManTamperTitle", "4. Tamper Protection & Uninstall PIN:"))}</strong> ${tFill("rmmDeployManTamperBodyT", "Configure a Windows Uninstall PIN in {0} to prevent standard users from removing the agent locally; remote {1} from Z9 Control Center always remains authorized.", `<em>${esc(t("rmmDeployManTamperAgentSettings", "Agent Settings"))}</em>`, `<em>${esc(t("rmmDeployManTamperDelUninst", "Delete & Uninstall"))}</em>`)}</div>
            <div><strong>${esc(t("rmmDeployManZtTitle", "5. Zero-Trust Security:"))}</strong> ${esc(t("rmmDeployManZtBody", "Outbound-only HTTPS heartbeats (zero open inbound ports), HMAC-SHA256 signed commands & updates, mandatory-by-default Remote Desktop user consent (Server-only opt-in override), and Step-Up PIN / Passkey / SSO confirmation for high-risk actions."))}</div>
          </div>` });
    });
    view.querySelector("#v55-rmm-copy-cmd")?.addEventListener("click", async () => {
      const txt = view.querySelector("#v55-rmm-cmd-out")?.textContent || "";
      if (!txt) return;
      await window.Z9Core.copyText(txt, t("copied", "Copied to clipboard"));
    });
    const loadMassTokens = async () => {
      const box = view.querySelector("#v55-rmm-mass-list");
      if (!box) return;
      try {
        const r = await fetchJson("/api/v56/rmm-agent/enroll-tokens/list", { method: "POST", headers: rmmHeaders(), body: "{}" });
        const toks = r.tokens || [];
        box.style.display = toks.length ? "flex" : "none";
        box.innerHTML = toks.length ? `<strong style="font-size:12px">${esc(t("rmmDeployTokActiveTitle", "Active enrollment tokens"))}</strong>` + toks.map((k) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:6px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:11.5px">
            <span>…${esc(k.token_hint || "")} · ${k.multi_use ? "" : `<span class="badge" style="font-size:10px">${esc(t("rmmDeployTokSingle", "single-use"))}</span> `}${esc(k.label ? `${k.label} · ` : "")}${esc(k.customer_name || k.site || "")} · ${k.multi_use ? `${esc(t("rmmDeployTokUses", "{n} devices enrolled").replace("{n}", String(k.uses || 0)))} · ` : ""}${k.unlimited ? `<strong style="color:var(--warn,#f59e0b)">${esc(t("rmmDeployTokNoExpiry", "never expires (Autopilot / MDM)"))}</strong>` : esc((k.expires_in_sec || 0) < 3600 ? t("rmmDeployTokExpiresMin", "expires in {m} min").replace("{m}", String(Math.max(1, Math.round((k.expires_in_sec || 0) / 60)))) : t("rmmDeployTokExpiresIn", "expires in {h} h").replace("{h}", String(Math.round((k.expires_in_sec || 0) / 3600))))}</span>
            <button type="button" class="btn xs danger" data-revoke-tok="${esc(k.token_id)}">${esc(t("rmmDeployTokRevoke", "Revoke"))}</button>
          </div>`).join("") : "";
        box.querySelectorAll("[data-revoke-tok]").forEach((b) => b.addEventListener("click", async () => {
          try {
            await fetchJson("/api/v56/rmm-agent/enroll-tokens/revoke", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ token_id: b.dataset.revokeTok }) });
            window.Z9UI?.toast?.(t("rmmDeployTokRevoked", "Token revoked: devices can no longer enroll with it."), "ok");
            loadMassTokens();
          } catch (err) { window.Z9UI?.toast?.(err.message || String(err), "err"); }
        }));
      } catch (_) { box.style.display = "none"; }
    };
    loadMassTokens();
    const syncVddOption = () => {
      const os = view.querySelector("#v55-rmm-os")?.value || "";
      const w = view.querySelector("#v66-vdd-wrap");
      if (w) w.style.display = os === "windows" || os === "windows_server" ? "flex" : "none";
    };
    view.querySelector("#v55-rmm-os")?.addEventListener("change", syncVddOption);
    syncVddOption();
    view.querySelector("#v55-rmm-tok-mode")?.addEventListener("change", (ev) => {
      const w = view.querySelector("#v68-tok-unlimited-warn");
      if (w) w.style.display = ev.target.value === "unlimited" ? "block" : "none";
    });
    view.querySelector("#v55-rmm-gen-token")?.addEventListener("click", async () => {
      const osSel = view.querySelector("#v55-rmm-os")?.value || "linux";
      const custId = view.querySelector("#v55-rmm-cust")?.value || "";
      const grpId = view.querySelector("#v55-rmm-grp")?.value || "";
      const siteNote = (view.querySelector("#v55-rmm-site")?.value || "").trim();
      const stEl = view.querySelector("#v55-rmm-enroll-status");
      const box = view.querySelector("#v55-rmm-install-box");
      const out = view.querySelector("#v55-rmm-cmd-out");
      const expEl = view.querySelector("#v55-rmm-tok-exp");
      const tokMode = view.querySelector("#v55-rmm-tok-mode")?.value || "single";
      const unlimitedTok = tokMode === "unlimited";
      const massTtl = tokMode === "single" ? 0 : (unlimitedTok ? 604800 : Number(tokMode));
      if (unlimitedTok && !(await uiConfirm(t("rmmDeployTokUnlimitedConfirm", "Create an enrollment token that never expires? Use it only in an Autopilot / MDM profile and revoke it when the profile is retired.")))) return;
      if (stEl) stEl.textContent = t("rmmDeployGenerating", "Generating single-use enrollment token...");
      try {
        const isWinServer = osSel === "windows_server";
        const deviceRole = isWinServer ? "server" : (osSel === "windows" ? "workstation" : "");
        const allowExec = Boolean(view.querySelector("#v55-rmm-allow-exec")?.checked);
        const res = await fetchJson("/api/v56/rmm-agent/enroll-token", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({
            site: siteNote || "",
            customer_id: custId,
            group_id: grpId,
            device_role: deviceRole,
            allow_remote_exec: allowExec,
            allow_unattended_rd: isWinServer,
            os_hint: osSel,
            ...(massTtl ? { multi_use: true, ttl_sec: massTtl } : {}),
            ...(unlimitedTok ? { unlimited: true } : {}),
          }),
        });
        const tok = res.enroll_token || res.token || "";
        const base = (window.location && window.location.origin) ? window.location.origin : "http://127.0.0.1:8080";
        const execParam = allowExec ? "&exec=1" : "";
        let cmd = "";
        let scriptUrl = "";
        if (osSel === "windows" || osSel === "windows_server") {
          const roleParam = isWinServer ? "&role=server" : "&role=workstation";
          const vddParam = view.querySelector("#v66-rmm-vdd")?.checked ? "&vdisplay=1" : "";
          scriptUrl = `${base}/api/v56/rmm-agent/install.ps1?token=${tok}${roleParam}${execParam}${vddParam}`;
          cmd = pinnedInstallCmd("windows", scriptUrl, res.tls_pin);
        } else if (osSel === "macos") {
          scriptUrl = `${base}/api/v56/rmm-agent/install-mac.sh?token=${tok}${execParam}`;
          cmd = pinnedInstallCmd("bash", scriptUrl, res.tls_pin);
        } else if (osSel === "linux_py") {
          scriptUrl = `${base}/api/v56/rmm-agent/install-py.sh?token=${tok}${execParam}`;
          cmd = pinnedInstallCmd("sh", scriptUrl, res.tls_pin);
        } else {
          scriptUrl = `${base}/api/v56/rmm-agent/install.sh?token=${tok}${execParam}`;
          cmd = pinnedInstallCmd("bash", scriptUrl, res.tls_pin);
        }
        const dlA = view.querySelector("#v78-rmm-dl-script");
        if (dlA) {
          if (res.multi_use && scriptUrl) {
            dlA.href = `${scriptUrl}&download=1`;
            dlA.style.display = "inline-flex";
          } else {
            dlA.style.display = "none";
          }
        }
        if (out) out.textContent = cmd;
        if (expEl) expEl.textContent = res.unlimited ? `(${t("rmmDeployTokNoExpiry", "never expires (Autopilot / MDM)")})` : (res.expires_in_sec ? `(${t("rmmDeployTokExpiresMin", "expires in {m} min").replace("{m}", String(Math.round(res.expires_in_sec / 60)))})` : "");
        const massNote = view.querySelector("#v55-rmm-mass-note");
        if (massNote) {
          massNote.style.display = res.multi_use ? "block" : "none";
          massNote.textContent = res.multi_use ? t("rmmDeployTokMassNote", "Reusable: every device that runs this command enrolls until the token expires. Revoke it below when you are done.") : "";
        }
        loadMassTokens();
        if (box) box.style.display = "flex";
        if (stEl) stEl.textContent = t("rmmDeployTokenReady", "Installer ready — copy and run on the target endpoint.");
      } catch (err) {
        if (stEl) stEl.textContent = err.message;
        toast(err.message, "err");
      }
    });
  }

  window.Z9RmmDeploy = { deployHtml, wireDeploy };
})();
