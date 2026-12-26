/* Z9 Control Center v3.0.0 Ansible Automation Console:
 * 1. Per-Device Ansible Hostvars (user, port, connection, custom groups) & One-Click Ad-Hoc Actions in Inspector
 * 2. Built-in Playbook Editor & Runner with live-polled stdout console (Stats card)
 * 3. Semaphore UI & AWX / Ansible Tower API Bridge (Settings card + 1-click template launch)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const core = () => window.LanMapCore;
  const adminHeaders = () => core().authHeaders();
  const fetchJson = (url, opts) => core().fetchJson(url, { headers: adminHeaders(), ...(opts || {}) });
  const says = (r) => core().serverText(r?.error_key, r?.error || "", r?.error_params);

  // Poll a running job until finished and stream output into target <pre>
  function pollJobOutput(jobId, outEl, onDone) {
    if (!jobId || !outEl) return;
    let tries = 0;
    const tick = async () => {
      if (!outEl.isConnected) return;
      tries++;
      try {
        const j = await fetchJson(`/api/v30/ansible/jobs?id=${encodeURIComponent(jobId)}`);
        if (!outEl.isConnected) return;
        const job = j.job;
        if (!job) return;
        const statusIcon = job.status === "success" ? "✅" : job.status === "failed" ? "❌" : "⏳";
        outEl.textContent = `${statusIcon} ${job.label}\n${job.output || "…"}`;
        if (job.status === "running" && tries < 3660) {  // a playbook may run for an hour
          setTimeout(tick, 1000);
        } else if (typeof onDone === "function") {
          onDone(job);
        }
      } catch (err) {
        outEl.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    };
    tick();
  }

  // -------------------------------------------------------------------------
  // 1. Per-Device Inspector: Ansible Hostvars + One-Click Ad-Hoc Actions
  // -------------------------------------------------------------------------
  let _tools = {};
  // The section is for devices one can sign in to: with Ansible every device, over plain SSH servers and what has port 22 open.
  const takesSsh = (node) => (node.ports || []).map(Number).includes(22) || ["server", "nas"].includes(node.category);

  const ipv4 = (node) => [node.ip, ...(node.ips || [])].find((x) => x && !String(x).includes(":")) || "";

  function renderInspectorAnsibleHtml(node) {
    if (!node) return "";
    const ip = ipv4(node);
    if (!ip) return "";
    const ans = node.ansible || {};
    const hasNodeVars = Boolean(ans.user || ans.groups);
    if (!_tools.canRun) return "";
    if (!_tools.ansibleInstalled && !hasNodeVars && !(_tools.sshInstalled && takesSsh(node))) return "";
    const termSvg = `<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="var(--accent,currentColor)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-2px"><polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/></svg>`;
    return `
      <div class="kv-box" id="v30-insp-ansible" data-panel="ansible">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:5px">
          <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px;display:inline-flex;align-items:center;gap:5px">${termSvg} ${esc(t("v30AnsibleTitle", "Ansible & Ad-Hoc"))}</span>
          <button type="button" class="btn xs primary" id="v30-ans-save-node">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
        <div style="display:flex;gap:4px;flex-wrap:wrap;margin-bottom:6px">
          <input id="v30-ans-user" type="text" value="${esc(ans.user || "")}" placeholder="${esc(t("v30UserPh", "ssh user"))}" style="width:82px;font-size:11px;padding:3px 6px" />
          <input id="v30-ans-port" type="number" min="1" max="65535" value="${esc(ans.port || 22)}" title="SSH Port" style="width:56px;font-size:11px;padding:3px 6px" />
          <input id="v30-ans-groups" type="text" value="${esc(ans.groups || "")}" placeholder="${esc(t("v30GroupsPh", "groups (k3s, linux)"))}" style="flex:1;min-width:95px;font-size:11px;padding:3px 6px" />
        </div>
        <div style="display:flex;gap:4px;flex-wrap:wrap">
          <button type="button" class="btn xs" data-ans-act="ping">🏓 ${esc(t("v30BtnPing", "Ping"))}</button>
          <button type="button" class="btn xs" data-ans-act="facts">📋 ${esc(t("v30BtnFacts", "Facts"))}</button>
          <button type="button" class="btn xs" data-ans-act="uptime">⏱ ${esc(t("v56UptimeLbl", "Uptime"))}</button>
          <button type="button" class="btn xs" data-ans-act="apt-check">📦 ${esc(t("v30BtnUpdates", "Updates"))}</button>
          <button type="button" class="btn xs danger" data-ans-act="reboot">♻️ ${esc(t("v30BtnReboot", "Reboot"))}</button>
        </div>
        <pre id="v30-ans-insp-out" class="hidden" style="margin:6px 0 0;padding:7px;border-radius:6px;background:#0b1120;border:1px solid #334155;font-size:10.5px;max-height:150px;overflow:auto;white-space:pre-wrap;color:#e2e8f0"></pre>
      </div>
    `;
  }

  function bindInspectorAnsible(container, node) {
    if (!container || !node) return;
    const ip = ipv4(node);
    const outEl = container.querySelector("#v30-ans-insp-out");

    container.querySelector("#v30-ans-save-node")?.addEventListener("click", async () => {
      const user = (container.querySelector("#v30-ans-user")?.value || "").trim();
      const port = Number(container.querySelector("#v30-ans-port")?.value) || 22;
      const groups = (container.querySelector("#v30-ans-groups")?.value || "").trim();
      try {
        const res = await fetchJson("/api/v30/ansible/node-vars", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ nodeId: node.id, user, port, groups, connection: node.ansible?.connection || "ssh" }),
        });
        node.ansible = res.ansible;
        if (outEl) {
          outEl.classList.remove("hidden");
          outEl.textContent = t("v24SavedOk", "✓ Saved.");
        }
      } catch (err) {
        if (outEl) { outEl.classList.remove("hidden"); outEl.textContent = `⚠ ${trMsg(err.message || err)}`; }
      }
    });

    container.querySelectorAll("[data-ans-act]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const action = btn.dataset.ansAct;
        if (action === "reboot" && !(await window.LanMapUI.confirm(core().serverText("askRestart", "Restart {name}?", { name: `${node.label || ip} (${ip})` }), { danger: true }))) return;
        const user = (container.querySelector("#v30-ans-user")?.value || "").trim();
        const port = Number(container.querySelector("#v30-ans-port")?.value) || 22;
        if (outEl) { outEl.classList.remove("hidden"); outEl.textContent = t("runningBtn", "⏳ Running…"); }
        try {
          const res = await fetchJson("/api/v30/ansible/adhoc", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ ip, action, user, port }),
          });
          if (!res.ok) throw new Error(says(res));
          pollJobOutput(res.job?.id, outEl);
        } catch (err) {
          if (outEl) outEl.textContent = `⚠ ${trMsg(err.message || err)}`;
        }
      });
    });
  }

  // -------------------------------------------------------------------------
  // 2. Ansible Automation Console Card (Stats)
  // -------------------------------------------------------------------------
  let playbooksCache = [];

  function mountAnsibleConsoleCard() {
    const statsGrid = document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v30-ansible-card")) return;

    const card = document.createElement("div");
    card.id = "v30-ansible-card";
    card.className = "v24-card";
    card.innerHTML = `
      <div class="v24-head">
        <h3>🤖 ${esc(t("v30AnsibleConsole", "Ansible Automation Console"))}</h3>
        <div class="v24-row" style="margin:0">
          <a class="btn xs" href="/api/v29/ansible/inventory?format=ini" target="_blank">⬇ hosts.ini</a>
          <a class="btn xs" href="/api/v29/ansible/inventory?format=json" target="_blank">⬇ JSON</a>
          <button type="button" class="btn xs" id="v30-ans-cfg">⚙ ${esc(t("v27CmdSettings", "Settings"))}</button>
          <button type="button" class="btn xs" id="v30-ans-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
        </div>
      </div>
      <div class="v24-row">
        <select id="v30-pb-select" class="btn xs" style="min-width:170px"></select>
        <input id="v30-pb-limit" type="text" placeholder="${esc(t("v30LimitPh", "Limit host/group (optional, e.g. cat_server)"))}" style="flex:1;min-width:160px" />
        <label style="font-size:11.5px;display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v30-pb-check" /> --check</label>
        <button type="button" class="btn xs primary" id="v30-pb-run">▶ ${esc(t("v30RunPlaybook", "Run"))}</button>
        <button type="button" class="btn xs" id="v30-pb-edit">✏️ YAML</button>
      </div>
      <div id="v30-pb-editor" class="hidden" style="margin:8px 0">
        <div class="v24-row">
          <input id="v30-pb-name" type="text" placeholder="my-playbook.yml" style="width:190px" />
          <button type="button" class="btn xs primary" id="v30-pb-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
        <textarea id="v30-pb-yaml" style="width:100%;min-height:120px;font-family:ui-monospace,monospace;font-size:11.5px"></textarea>
      </div>
      <div id="v30-ans-status" class="hint" style="margin-bottom:6px"></div>
      <pre id="v30-ans-console-out" class="hidden" style="margin:6px 0;padding:10px;border-radius:8px;background:#0b1120;border:1px solid #334155;font-size:11px;max-height:220px;overflow:auto;white-space:pre-wrap;color:#e2e8f0"></pre>
      <div id="v30-bridge-area"></div>
    `;
    statsGrid.appendChild(card);

    card.querySelector("#v30-ans-cfg")?.addEventListener("click", () => window._openSettingsCategory?.("automation"));
    card.querySelector("#v30-ans-refresh")?.addEventListener("click", () => { loadPlaybooks(); loadBridge(); });
    const showChosen = () => {
      const selName = card.querySelector("#v30-pb-select")?.value;
      const pb = playbooksCache.find((p) => p.name === selName);
      if (pb) {
        card.querySelector("#v30-pb-name").value = pb.name;
        card.querySelector("#v30-pb-yaml").value = pb.content || "";
      }
    };
    card.querySelector("#v30-pb-edit")?.addEventListener("click", () => {
      if (!card.querySelector("#v30-pb-editor")?.classList.toggle("hidden")) showChosen();
    });
    card.querySelector("#v30-pb-select")?.addEventListener("change", showChosen);
    card.querySelector("#v30-pb-save")?.addEventListener("click", async () => {
      try {
        const saved = await fetchJson("/api/v30/ansible/playbooks", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v30-pb-name")?.value || "",
            content: card.querySelector("#v30-pb-yaml")?.value || "",
          }),
        });
        card.querySelector("#v30-pb-editor")?.classList.add("hidden");
        await loadPlaybooks();
        card.querySelector("#v30-pb-select").value = saved.name;
      } catch (err) {
        (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
      }
    });
    card.querySelector("#v30-pb-run")?.addEventListener("click", async () => {
      const outEl = card.querySelector("#v30-ans-console-out");
      const playbook = card.querySelector("#v30-pb-select")?.value || "";
      const limit = card.querySelector("#v30-pb-limit")?.value || "";
      const check = Boolean(card.querySelector("#v30-pb-check")?.checked);
      if (!playbook) return;
      if (outEl) { outEl.classList.remove("hidden"); outEl.textContent = t("runningBtn", "⏳ Running…"); }
      try {
        const res = await fetchJson("/api/v30/ansible/run", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ playbook, limit, check }),
        });
        if (!res.ok) throw new Error(says(res));
        pollJobOutput(res.job?.id, outEl);
      } catch (err) {
        if (outEl) outEl.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
  }

  async function loadPlaybooks() {
    const sel = document.getElementById("v30-pb-select");
    const st = document.getElementById("v30-ans-status");
    if (!sel) return;
    try {
      const j = await fetchJson("/api/v30/ansible/playbooks");
      playbooksCache = j.playbooks || [];
      _tools = j;
      const card = document.getElementById("v30-ansible-card");
      ["v30-pb-run", "v30-pb-edit"].forEach((id) => { card.querySelector(`#${id}`).disabled = !j.canRun; });
      const chosen = sel.value;
      sel.innerHTML = playbooksCache.map((p) => `<option value="${esc(p.name)}">${esc(p.name)}</option>`).join("");
      if (playbooksCache.some((p) => p.name === chosen)) sel.value = chosen;
      if (st) {
        st.innerHTML = j.ansibleInstalled
          ? `<span class="v24-pill ok">✓ ${esc(t("v33AnsibleReady", "ansible-playbook ready"))}</span>`
          : `<span class="v24-pill warn">ℹ ${esc(t("v33AnsibleMissing", "Local ansible-playbook not installed — SSH ad-hoc actions & Semaphore/AWX bridge are available"))}</span>`;
      }
    } catch (_) {}
  }

  async function loadBridge() {
    const area = document.getElementById("v30-bridge-area");
    if (!area) return;
    try {
      const j = await fetchJson("/api/v30/ansible/bridge");
      fillBridgeCard(j.config);
      if (!j.configured) { area.innerHTML = ""; return; }
      if (!j.ok) {
        area.innerHTML = `<div class="v24-pill warn" style="margin-top:6px">⚠ ${esc(j.provider)}: ${esc(window.LanMapCore.errorText(j))}</div>`;
        return;
      }
      const provLbl = j.provider === "semaphore" ? "Semaphore UI" : "AWX / Tower";
      const tpls = (j.templates || []).map((tm) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid rgba(148,163,184,0.12);font-size:12px">
          <span><b>${esc(tm.name)}</b> <small class="hint">${esc(tm.playbook)}</small></span>
          <button type="button" class="btn xs primary" data-bridge-run="${esc(tm.id)}" ${_tools.canRun === false ? "disabled" : ""}>▶ ${esc(t("v30RunPlaybook", "Run"))}</button>
        </div>
      `).join("");
      const runs = (j.runs || []).slice(0, 5).map((r) => {
        const cls = r.status === "success" || r.status === "successful" ? "ok" : r.status === "error" || r.status === "failed" ? "err" : "warn";
        return `<span class="v24-pill ${cls}" style="font-size:10.5px">${esc(r.name)}: ${esc(r.status)}</span>`;
      }).join(" ");
      area.innerHTML = `
        <div style="margin-top:10px;padding-top:8px;border-top:1px solid rgba(148,163,184,0.18)">
          <div style="font-size:11.5px;font-weight:700;margin-bottom:4px">🔗 ${esc(provLbl)}</div>
          ${tpls ? `<div style="max-height:220px;overflow:auto">${tpls}</div>` : `<div class="hint">${esc(t("v30NoTemplates", "No templates found."))}</div>`}
          ${runs ? `<div style="margin-top:6px;display:flex;gap:5px;flex-wrap:wrap">${runs}</div>` : ""}
        </div>
      `;
      area.querySelectorAll("[data-bridge-run]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          btn.disabled = true;
          try {
            await fetchJson("/api/v30/ansible/bridge/trigger", {
              method: "POST",
              headers: adminHeaders(),
              body: JSON.stringify({ templateId: Number(btn.dataset.bridgeRun) }),
            });
            btn.textContent = "✓";
            setTimeout(() => { loadBridge(); }, 1800);
          } catch (err) {
            (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
            btn.disabled = false;
          }
        });
      });
    } catch (_) {}
  }

  // -------------------------------------------------------------------------
  // 3. Semaphore UI / AWX Settings Card (Settings -> Servers, NAS & Homelab)
  // -------------------------------------------------------------------------
  // The card used to open empty, and Save then switched the bridge off and forgot its token.
  let _bridgeCfg = null;
  function fillBridgeCard(cfg) {
    if (cfg) _bridgeCfg = cfg;
    const card = document.getElementById("settings-v30-ansible-card");
    if (!card || !_bridgeCfg) return;
    card.querySelector("#v30-br-prov").value = _bridgeCfg.provider;
    card.querySelector("#v30-br-url").value = _bridgeCfg.url;
    card.querySelector("#v30-br-proj").value = _bridgeCfg.projectId;
    const tok = card.querySelector("#v30-br-tok");
    tok.value = "";
    core().setPlaceholder(tok, _bridgeCfg.hasToken ? t("savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)") : t("v30ApiTokPh", "API Bearer Token"));
    card.querySelector("#v30-br-prov").dispatchEvent(new Event("change"));
  }

  function mountBridgeSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v30-ansible-card")) return;
    const card = document.createElement("div");
    card.className = "settings-card";
    card.id = "settings-v30-ansible-card";
    card.dataset.v26Cat = "automation";
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🤖 ${esc(t("v30BridgeTitle", "Ansible — Semaphore UI / AWX Bridge"))}</h2>
          <span class="badge" id="v30-br-badge">${esc(t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;align-items:center;gap:10px">
          <label class="chk" style="margin:0"><input type="checkbox" id="v30-br-enabled" /><span>${esc(window.LanMapI18n?.t?.("textMap.Enable Integration", "Enable Integration") || "Enable Integration")}</span></label>
          <button type="button" class="btn xs primary" id="v30-br-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v30BridgeHint", "Connect a self-hosted Semaphore UI or AWX / Ansible Tower instance to launch job templates and monitor runs directly from Z9 Control Center. Dynamic inventory endpoint: /api/v29/ansible/inventory"))}</p>
      <div class="v24-row">
        <select id="v30-br-prov" class="btn xs">
          <option value="none">${esc(t("v28DnsDisabled", "Disabled"))}</option>
          <option value="semaphore">Semaphore UI</option>
          <option value="awx">AWX / Ansible Tower</option>
        </select>
        <input id="v30-br-url" type="text" placeholder="https://semaphore.example.com" style="flex:1;min-width:190px" />
        <input id="v30-br-proj" type="text" placeholder="${esc(t("v30ProjIdPh", "Project ID (1)"))}" style="width:110px" />
      </div>
      <div class="v24-row">
        <input id="v30-br-tok" type="password" placeholder="${esc(t("v30ApiTokPh", "API Bearer Token"))}" style="flex:1;min-width:200px" />
      </div>
      <div class="hint" id="v30-br-msg"></div>
    `;
    grid.appendChild(card);

    const syncBrBadge = () => {
      const prov = card.querySelector("#v30-br-prov")?.value || "none";
      const on = prov !== "none";
      const en = card.querySelector("#v30-br-enabled");
      if (en) en.checked = on;
      const b = card.querySelector("#v30-br-badge");
      if (b) {
        b.className = on ? "badge ok" : "badge";
        b.textContent = on ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured");
      }
    };
    card.querySelector("#v30-br-enabled")?.addEventListener("change", (ev) => {
      const p = card.querySelector("#v30-br-prov");
      if (p) {
        if (ev.target.checked && p.value === "none") p.value = "semaphore";
        else if (!ev.target.checked) p.value = "none";
      }
      syncBrBadge();
    });
    card.querySelector("#v30-br-prov")?.addEventListener("change", syncBrBadge);
    fillBridgeCard();

    card.querySelector("#v30-br-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v30-br-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v30/ansible/bridge/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            provider: card.querySelector("#v30-br-prov")?.value || "none",
            url: card.querySelector("#v30-br-url")?.value || "",
            projectId: card.querySelector("#v30-br-proj")?.value || "1",
            token: card.querySelector("#v30-br-tok")?.value || "",
          }),
        });
        fillBridgeCard(res.bridge?.config);
        if (res.bridge?.ok && res.bridge.configured) {
          if (msg) msg.textContent = `✓ ${t("v28DnsConnected", "Connected")} (${(res.bridge.templates || []).length})`;
          loadBridge();
        } else if (res.bridge?.configured === false) {
          const off = (res.bridge.config?.provider || "none") === "none";  // else the address or the token is missing
          if (msg) msg.textContent = off ? t("v24SavedOk", "✓ Saved.") : `⚠ ${t("notConfiguredLabel", "Not Configured")}: ${[!res.bridge.config.url && "URL", !res.bridge.config.hasToken && t("v30ApiTokPh", "API Bearer Token")].filter(Boolean).join(", ")}`;
          loadBridge();
        } else {
          if (msg) msg.textContent = `⚠ ${window.LanMapCore.errorText(res.bridge || {})}`;
        }
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
  }

  function refreshLanguage() {
    document.getElementById("v30-ansible-card")?.remove();
    document.getElementById("settings-v30-ansible-card")?.remove();
    mountAnsibleConsoleCard();
    mountBridgeSettingsCard();
    loadPlaybooks();
    loadBridge();
  }

  window.LanMapAnsible = {
    refreshLanguage,
    renderInspectorAnsibleHtml,
    bindInspectorAnsible,
  };

  function boot() {
    mountAnsibleConsoleCard();
    mountBridgeSettingsCard();
    loadPlaybooks();
    loadBridge();
    core().onTabOpen("tab-settings", loadBridge);  // signed in since
    core().onTabOpen("tab-stats", () => { loadPlaybooks(); loadBridge(); });
    core().onTabOpen("tab-map", loadPlaybooks);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 280));
  } else {
    setTimeout(boot, 280);
  }

  const _regHelp = (k, tk, tf, b) => window.LanMapHelp ? window.LanMapHelp.registerTopic(k, tk, tf, b) : (window.__LanMapHelpQueue = window.__LanMapHelpQueue || []).push({ key: k, titleKey: tk, titleFallback: tf, bullets: b });
  _regHelp("ansible", ...["v90HelpTAnsible", "Ansible", [["v90HelpAnsible1", "Run Ansible playbooks and ad-hoc commands against your devices from the browser. Semaphore and AWX are connected under Settings → Automation & Power."]]]);
  _regHelp("selfheal", ...["v90HelpTSelfHeal", "Self-healing automation", [["v90HelpSelfHeal1", "Rules that bring an offline device back by themselves: run an Ansible playbook or a Semaphore / AWX template, power-cycle a smart plug, restart a Docker container, reboot a Proxmox VM, or send an alert."], ["v90HelpSelfHeal2", "Pick the device to watch, the action and its target (playbook, template, plug or container), then save the rule."]]]);
})();
