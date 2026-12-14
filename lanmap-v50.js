/* LAN NOC v5.0 — Phase 9 UI:
 * 1. 24/7 Background Flow Scheduler & Human-in-the-Loop Approval Queue (Settings → automation)
 * 2. Atlassian JSM Assets (Insight) CMDB Integration (Settings → rmm)
 * 3. Multi-Tenant / Client Workspace Switcher (Settings → business)
 * 4. White-Label Public / Internal Status Page (/status) Launcher (Settings → backups)
 * 5. Automated Rogue-Host Quarantine (Audit)
 * 6. Live Syslog / SNMP Trap Regex Trigger Rules (Audit)
 * 7. Hardware Lifecycle & 3-Year Replacement / TCO Forecast (Stats)
 * 8. Disaster-Recovery Backup Drill & Integrity Verifier (Audit)
 * 9. Isometric / 3D-Style Wallboard View (Modal / Tools)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function ensureCard(gridId, cardId) {
    const grid = document.getElementById(gridId);
    if (!grid) return null;
    let card = document.getElementById(cardId);
    if (!card) {
      card = document.createElement("div");
      card.id = cardId;
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    return card;
  }

  // ── 1. 24/7 Background Flow Scheduler & Approvals (Settings → automation) ──

  function mountSchedulerCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v50-scheduler-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v50-scheduler-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "automation";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>⏱️ ${esc(t("v50SchedTitle", "24/7 Autonomous Flow Scheduler & Approvals"))}</h3>
        <button type="button" class="btn xs" id="v50-sc-eval">▶ ${esc(t("v50SchedEval", "Evaluate Now"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v50SchedDesc", "Continuously evaluates enabled Visual Flows (Cron, Offline, Spot-Price) with per-flow flap-damping circuit-breakers and Admin Approval Gates."))}</p>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v50SchedInt", "Interval (sec)"))}</span><input id="v50-sc-int" type="number" min="30" max="3600" value="60" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v50SchedMaxHr", "Max Runs / hr"))}</span><input id="v50-sc-max" type="number" min="1" max="60" value="3" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v50SchedCool", "Cooldown (sec)"))}</span><input id="v50-sc-cool" type="number" min="60" max="86400" value="300" /></label>
      </div>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v50-sc-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <button type="button" class="btn xs primary" id="v50-sc-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <span class="hint" id="v50-sc-status"></span>
      </div>
      <div id="v50-approvals-box" style="border-top:1px solid var(--border);padding-top:6px;font-size:11.5px"></div>
    `;
    grid.appendChild(card);

    const loadApprovals = async () => {
      const box = card.querySelector("#v50-approvals-box");
      if (!box) return;
      try {
        const r = await fetchJson("/api/v50/approvals");
        const pend = (r.approvals || []).filter((a) => a.status === "pending");
        if (!pend.length) {
          const handIco = window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("hand", 13, false) : "";
          box.innerHTML = `<span class="hint" style="display:inline-flex;align-items:center">${handIco}${esc(t("v50ApprNone", "No pending Flow Approval Gates."))}</span>`;
          return;
        }
        box.innerHTML = pend.map((a) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border)">
            <span><b>${esc(a.flowName)}</b>: ${esc(a.prompt)}</span>
            <div style="display:flex;gap:4px">
              <button type="button" class="btn xs primary v50-apr-btn" data-id="${esc(a.id)}" data-dec="approve">✓</button>
              <button type="button" class="btn xs v50-apr-btn" data-id="${esc(a.id)}" data-dec="deny">✕</button>
            </div>
          </div>
        `).join("");
        box.querySelectorAll(".v50-apr-btn").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v50/approvals/decide", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id, decision: b.dataset.dec }) });
          loadApprovals();
        }));
      } catch (_) {}
    };

    const loadSched = async () => {
      try {
        const c = await fetchJson("/api/v50/scheduler/status");
        card.querySelector("#v50-sc-en").checked = !!c.enabled;
        card.querySelector("#v50-sc-int").value = String(c.intervalSec || 60);
        card.querySelector("#v50-sc-max").value = String(c.maxRunsPerHour || 3);
        card.querySelector("#v50-sc-cool").value = String(c.cooldownSec || 300);
        card.querySelector("#v50-sc-status").textContent = `Ticks: ${c.state?.ticks || 0} · Auto-runs: ${c.state?.autoRuns || 0}`;
      } catch (_) {}
      loadApprovals();
    };
    loadSched();

    card.querySelector("#v50-sc-save")?.addEventListener("click", async () => {
      await fetchJson("/api/v50/scheduler/config", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          enabled: card.querySelector("#v50-sc-en").checked,
          intervalSec: Number(card.querySelector("#v50-sc-int").value || 60),
          maxRunsPerHour: Number(card.querySelector("#v50-sc-max").value || 3),
          cooldownSec: Number(card.querySelector("#v50-sc-cool").value || 300),
        }),
      });
      card.querySelector("#v50-sc-status").textContent = t("v48SavedOk", "Saved ✓");
    });
    card.querySelector("#v50-sc-eval")?.addEventListener("click", async () => {
      const r = await fetchJson("/api/v50/scheduler/evaluate", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ dryRun: true }) });
      card.querySelector("#v50-sc-status").textContent = `Evaluated ✓ (${(r.triggered || []).length} matched)`;
      loadApprovals();
    });
  }

  // ── 2. Atlassian JSM Assets (Insight) CMDB (Settings → rmm) ──────────────

  function mountJsmAssetsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v50-jsm-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v50-jsm-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "rmm";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔷 ${esc(t("v50JsmTitle", "Atlassian JSM Assets (Insight) CMDB"))}</h3>
        <button type="button" class="btn xs" id="v50-jsm-test">🔌 ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v50JsmDesc", "Sync LAN NOC devices, IPs, MACs, serials, racks, and VLANs into Atlassian Jira Service Management Assets Object Schemas and auto-link affected Assets on Jira tickets."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>API Base URL</span><input id="v50-jsm-url" type="text" placeholder="https://api.atlassian.com" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>Workspace ID</span><input id="v50-jsm-ws" type="text" placeholder="xxxxxxxx-xxxx-xxxx" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>Object Schema ID</span><input id="v50-jsm-sch" type="text" placeholder="1" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>Atlassian Email</span><input id="v50-jsm-email" type="text" placeholder="noc@company.com" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>API Token</span><input id="v50-jsm-tok" type="password" placeholder="••••••••" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>Object Type ID (opt)</span><input id="v50-jsm-ot" type="text" placeholder="e.g. 12" /></label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v50-jsm-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v50-jsm-link" checked /> ${esc(t("v50JsmLink", "Auto-link Assets on Jira tickets"))}</label>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v50-jsm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v50-jsm-dry">👁️ ${esc(t("v48DryPreview", "Preview Sync"))}</button>
        <button type="button" class="btn xs" id="v50-jsm-sync">🔄 ${esc(t("v48SyncNow", "Sync Now"))}</button>
        <span class="hint" id="v50-jsm-status" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v50/jsm-assets/config").then((c) => {
      card.querySelector("#v50-jsm-en").checked = !!c.enabled;
      card.querySelector("#v50-jsm-url").value = c.baseUrl || "https://api.atlassian.com";
      card.querySelector("#v50-jsm-ws").value = c.workspaceId || "";
      card.querySelector("#v50-jsm-sch").value = c.schemaId || "1";
      card.querySelector("#v50-jsm-ot").value = c.objectTypeId || "";
      card.querySelector("#v50-jsm-email").value = c.email || "";
      card.querySelector("#v50-jsm-tok").placeholder = c.apiTokenMasked || "API Token";
      card.querySelector("#v50-jsm-link").checked = c.autoLinkTickets !== false;
      if (c.lastSyncSummary) card.querySelector("#v50-jsm-status").textContent = c.lastSyncSummary;
    }).catch(() => {});

    card.querySelector("#v50-jsm-save")?.addEventListener("click", async () => {
      await fetchJson("/api/v50/jsm-assets/config", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          enabled: card.querySelector("#v50-jsm-en").checked,
          baseUrl: card.querySelector("#v50-jsm-url").value,
          workspaceId: card.querySelector("#v50-jsm-ws").value,
          schemaId: card.querySelector("#v50-jsm-sch").value,
          objectTypeId: card.querySelector("#v50-jsm-ot").value,
          email: card.querySelector("#v50-jsm-email").value,
          apiToken: card.querySelector("#v50-jsm-tok").value,
          autoLinkTickets: card.querySelector("#v50-jsm-link").checked,
        }),
      });
      card.querySelector("#v50-jsm-status").textContent = t("v48SavedOk", "Saved ✓");
    });
    card.querySelector("#v50-jsm-test")?.addEventListener("click", async () => {
      const st = card.querySelector("#v50-jsm-status");
      try { const r = await fetchJson("/api/v50/jsm-assets/test", { method: "POST", headers: adminHeaders(), body: "{}" }); st.textContent = `✓ Connected (${r.schemaCount} schemas)`; }
      catch (e) { st.textContent = `✕ ${e.message}`; }
    });
    const doSync = async (dryRun) => {
      const st = card.querySelector("#v50-jsm-status");
      try { const r = await fetchJson("/api/v50/jsm-assets/sync", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ dryRun }) }); st.textContent = (dryRun ? "Preview: " : "✓ ") + r.summary; }
      catch (e) { st.textContent = `✕ ${e.message}`; }
    };
    card.querySelector("#v50-jsm-dry")?.addEventListener("click", () => doSync(true));
    card.querySelector("#v50-jsm-sync")?.addEventListener("click", () => doSync(false));
  }

  // ── 3. Multi-Tenant / Client Workspace Switcher (Settings → business) ────

  function mountWorkspacesCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v50-workspaces-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v50-workspaces-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "business";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🏢 ${esc(t("v50WsTitle", "Multi-Tenant / Client Workspaces (MSP Mode)"))}</h3>
        <button type="button" class="btn xs primary" id="v50-ws-add">＋ ${esc(t("v50WsAddBtn", "New Workspace"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v50WsDesc", "Manage multiple isolated client networks (Client A, Client B, Homelab) from one LAN NOC server with dedicated IT Glue Org IDs."))}</p>
      <div id="v50-ws-list" style="display:flex;flex-direction:column;gap:4px;font-size:11.5px"></div>
    `;
    grid.appendChild(card);

    const openWorkspaceModal = (existing) => {
      document.getElementById("v50-ws-modal")?.remove();
      const isEdit = Boolean(existing);
      const modal = document.createElement("div");
      modal.id = "v50-ws-modal";
      modal.className = "modal-backdrop open";
      modal.innerHTML = `
        <div class="modal-card" style="max-width:420px;width:95vw">
          <div class="modal-head">
            <h3>🏢 ${esc(isEdit ? t("v50WsRename", "Rename") : t("v50WsAddBtn", "New Workspace"))}</h3>
            <button type="button" class="btn xs" id="v50-wm-x">✕</button>
          </div>
          <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span style="font-weight:600">${esc(t("v50WsPrompt", "Client / Workspace name:"))}</span>
              <input id="v50-wm-name" type="text" value="${esc(existing?.dispName || "")}" placeholder="${esc(t("v50WsPrimaryNet", "Primary Network"))}" style="width:100%;padding:7px 10px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px" />
            </label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span style="font-weight:600">IT Glue Org ID <span class="hint">(${esc(t("optionalLabel", "optional"))})</span></span>
              <input id="v50-wm-itg" type="text" value="${esc(existing?.itglueOrgId || "")}" placeholder="esim. 123456" style="width:100%;padding:7px 10px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px" />
            </label>
            <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:4px">
              <button type="button" class="btn xs" id="v50-wm-cancel">${esc(t("cancelBtn", "Cancel"))}</button>
              <button type="button" class="btn xs primary" id="v50-wm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
            </div>
          </div>
        </div>
      `;
      document.body.appendChild(modal);
      const close = () => modal.remove();
      const inpName = modal.querySelector("#v50-wm-name");
      const inpItg = modal.querySelector("#v50-wm-itg");
      const submit = async () => {
        const name = (inpName?.value || "").trim().slice(0, 60);
        if (!name) { inpName?.focus(); return; }
        const itglueOrgId = (inpItg?.value || "").trim();
        close();
        if (isEdit) {
          await fetchJson("/api/v50/workspaces", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ renameId: existing.id, newName: name, itglueOrgId }) });
        } else {
          await fetchJson("/api/v50/workspaces", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ name, itglueOrgId }) });
        }
        loadWs();
      };
      modal.querySelector("#v50-wm-x")?.addEventListener("click", close);
      modal.querySelector("#v50-wm-cancel")?.addEventListener("click", close);
      modal.querySelector("#v50-wm-save")?.addEventListener("click", submit);
      modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
      inpName?.addEventListener("keydown", (e) => { if (e.key === "Enter") submit(); });
      setTimeout(() => { inpName?.focus(); inpName?.select(); }, 40);
    };

    const loadWs = async () => {
      const list = card.querySelector("#v50-ws-list");
      try {
        const r = await fetchJson("/api/v50/workspaces");
        list.innerHTML = (r.workspaces || []).map((w) => {
          const dispName = (w.id === "default" && (!w.name || w.name === "Primary Network"))
            ? t("v50WsPrimaryNet", "Primary Network")
            : w.name;
          const dispId = w.id === "default" ? t("v50WsDefaultTag", "default") : w.id;
          return `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:5px 8px;border:1px solid ${w.id === r.activeId ? "var(--accent)" : "var(--border)"};border-radius:7px">
            <span><b>${esc(dispName)}</b> <span class="hint">(${esc(dispId)}${w.itglueOrgId ? ` · ITG:${esc(w.itglueOrgId)}` : ""})</span></span>
            <div style="display:flex;gap:4px;align-items:center">
              ${w.id === r.activeId ? `<span class="badge" style="color:#22c55e">${esc(t("v50WsActive", "Active"))}</span>` : `<button type="button" class="btn xs v50-ws-act" data-id="${esc(w.id)}">${esc(t("v50WsSwitch", "Switch"))}</button>`}
              <button type="button" class="btn xs v50-ws-ren" data-id="${esc(w.id)}" data-name="${esc(dispName)}" data-itg="${esc(w.itglueOrgId || "")}" title="${esc(t("v50WsRename", "Rename"))}">✏️</button>
              ${w.id !== "default" ? `<button type="button" class="btn xs v50-ws-del" data-id="${esc(w.id)}">✕</button>` : ""}
            </div>
          </div>`;
        }).join("");
        list.querySelectorAll(".v50-ws-act").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v50/workspaces", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ activateId: b.dataset.id }) });
          loadWs();
        }));
        list.querySelectorAll(".v50-ws-ren").forEach((b) => b.addEventListener("click", () => {
          openWorkspaceModal({ id: b.dataset.id, dispName: b.dataset.name || "", itglueOrgId: b.dataset.itg || "" });
        }));
        list.querySelectorAll(".v50-ws-del").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v50/workspaces", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ deleteId: b.dataset.id }) });
          loadWs();
        }));
      } catch (_) {}
    };
    loadWs();

    card.querySelector("#v50-ws-add")?.addEventListener("click", () => openWorkspaceModal(null));
  }

  // ── 4. White-Label Status Page Launcher (Settings → backups) ─────────────

  function mountStatusPageCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v50-status-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v50-status-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "backups";
    card.dataset.settingsCat = "backups";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🟢 ${esc(t("v50StatusTitle", "White-Label Public / Internal Status Page"))}</h3>
        <a class="btn xs primary" href="/status" target="_blank" rel="noopener">↗ ${esc(t("v50StatusOpen", "Open /status"))}</a>
      </div>
      <p class="hint" style="margin:0 0 10px">${esc(t("v50StatusDesc", "Read-only Uptime-Kuma-style status page at /status using your Company White-Label Branding, 30-day device uptime bars, and planned maintenance windows."))}</p>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:8px;font-size:12px">
        <select id="v50-st-mode" style="min-width:210px">
          <option value="all">${esc(t("v50StModeAll", "All Devices (Online & Offline)"))}</option>
          <option value="online_only">${esc(t("v50StModeOnline", "Online Devices Only"))}</option>
          <option value="offline_only">${esc(t("v50StModeOffline", "Offline Devices Only"))}</option>
          <option value="critical_only">${esc(t("v50StModeCrit", "Critical / Core Infrastructure Only"))}</option>
          <option value="custom">${esc(t("v50StModeCustom", "Custom Device Selection"))}</option>
        </select>
        <label class="badge" style="cursor:pointer"><input type="checkbox" id="v50-st-on" checked> ${esc(t("v50StShowOn", "Show Online"))}</label>
        <label class="badge" style="cursor:pointer"><input type="checkbox" id="v50-st-off" checked> ${esc(t("v50StShowOff", "Show Offline"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;color:var(--muted)">${esc(t("v50StMaxLbl", "Max"))}:<input type="number" id="v50-st-max" min="1" max="500" value="100" style="width:66px;padding:3px 6px"></label>
        <button type="button" class="btn xs primary" id="v50-st-save">${esc(t("v24SaveBtn", "Save"))}</button>
        <span id="v50-st-msg" class="hint" style="margin:0"></span>
      </div>
      <details id="v50-st-pick-det" style="border:1px solid var(--border);border-radius:8px;padding:6px 10px;background:rgba(15,23,42,.35)">
        <summary style="cursor:pointer;font-size:12px;font-weight:600;display:flex;align-items:center;justify-content:space-between">
          <span>${esc(t("v50StFilterList", "Filter Individual Devices (Include / Hide)"))}</span>
          <span class="hint" style="margin:0;font-size:11px">${esc(t("v62ClickExpand", "Click to expand"))} ▾</span>
        </summary>
        <div style="margin-top:8px">
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
            <input type="text" id="v50-st-search" placeholder="${esc(t("searchPlaceholder", "Search…"))}" style="flex:1;min-width:140px;font-size:11.5px;padding:4px 8px">
            <button type="button" class="btn xs" id="v50-st-sel-all">${esc(t("v50StSelAll", "Select All"))}</button>
            <button type="button" class="btn xs" id="v50-st-sel-none">${esc(t("v50StSelNone", "Clear"))}</button>
          </div>
          <div id="v50-st-dev-list" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:4px;max-height:175px;overflow:auto;font-size:11.5px"></div>
        </div>
      </details>
    `;
    grid.appendChild(card);

    (async () => {
      let cfg = { filterMode: "all", showOnline: true, showOffline: true, maxDevices: 100, includeIds: [], excludeIds: [] };
      let nodes = [];
      try {
        const [rCfg, rTop] = await Promise.all([
          fetchJson("/api/v39/status-page/config").catch(() => ({})),
          fetchJson("/api/topology").catch(() => ({})),
        ]);
        cfg = Object.assign(cfg, rCfg.config || rCfg || {});
        nodes = (rTop && rTop.nodes) || [];
      } catch (_) {}
      const modeSel = card.querySelector("#v50-st-mode");
      const onCb = card.querySelector("#v50-st-on");
      const offCb = card.querySelector("#v50-st-off");
      const maxInp = card.querySelector("#v50-st-max");
      const listEl = card.querySelector("#v50-st-dev-list");
      const srchInp = card.querySelector("#v50-st-search");
      const detEl = card.querySelector("#v50-st-pick-det");
      if (modeSel) modeSel.value = cfg.filterMode || "all";
      if (onCb) onCb.checked = cfg.showOnline !== false;
      if (offCb) offCb.checked = cfg.showOffline !== false;
      if (maxInp) maxInp.value = cfg.maxDevices || 100;

      const incSet = new Set(cfg.includeIds || []);
      const excSet = new Set(cfg.excludeIds || []);
      const checkedMap = new Map();
      nodes.forEach((n) => {
        const isInc = cfg.filterMode === "custom" ? incSet.has(n.id) : !excSet.has(n.id);
        checkedMap.set(n.id, isInc);
      });

      const drawList = () => {
        const q = (srchInp?.value || "").trim().toLowerCase();
        const sorted = [...nodes].sort((a, b) => String(a.label || a.id).localeCompare(String(b.label || b.id)));
        listEl.innerHTML = sorted
          .filter((n) => !q || `${n.label || ""} ${n.ip || ""} ${n.type || ""}`.toLowerCase().includes(q))
          .map((n) => {
            const up = n.online !== false && String(n.status || "").toLowerCase() !== "offline";
            const ck = checkedMap.get(n.id) !== false ? "checked" : "";
            return `<label style="display:flex;align-items:center;gap:5px;padding:3px 6px;border:1px solid var(--border);border-radius:6px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis"><input type="checkbox" data-st-nid="${esc(n.id)}" ${ck}><span style="color:${up ? "#22c55e" : "#ef4444"}">●</span><span style="overflow:hidden;text-overflow:ellipsis">${esc(n.label || n.id)}</span></label>`;
          }).join("") || `<span class="hint">${esc(t("v50StNoDev", "No devices discovered yet."))}</span>`;
        listEl.querySelectorAll("input[data-st-nid]").forEach((cb) => {
          cb.addEventListener("change", () => checkedMap.set(cb.dataset.stNid, cb.checked));
        });
      };
      drawList();
      srchInp?.addEventListener("input", drawList);
      modeSel?.addEventListener("change", () => {
        if (modeSel.value === "custom" && detEl) detEl.open = true;
      });
      card.querySelector("#v50-st-sel-all")?.addEventListener("click", () => {
        nodes.forEach((n) => checkedMap.set(n.id, true));
        drawList();
      });
      card.querySelector("#v50-st-sel-none")?.addEventListener("click", () => {
        nodes.forEach((n) => checkedMap.set(n.id, false));
        drawList();
      });
      card.querySelector("#v50-st-save")?.addEventListener("click", async () => {
        const fm = modeSel?.value || "all";
        const includeIds = [];
        const excludeIds = [];
        checkedMap.forEach((isChecked, nid) => {
          if (isChecked) includeIds.push(nid);
          else excludeIds.push(nid);
        });
        const msg = card.querySelector("#v50-st-msg");
        try {
          await fetchJson("/api/v39/status-page/config", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({
              filterMode: fm,
              showOnline: Boolean(onCb?.checked),
              showOffline: Boolean(offCb?.checked),
              maxDevices: Number(maxInp?.value || 100),
              includeIds,
              excludeIds,
            }),
          });
          if (msg) msg.textContent = t("v61Saved", "Saved");
        } catch (err) {
          if (msg) msg.textContent = err?.message || "Error";
        }
      });
    })();
  }

  // ── 5, 6, 8. Audit Cards: Quarantine, Syslog Rules, DR Backup Drill ──────

  async function mountQuarantineCard() {
    const card = ensureCard("audit-grid", "v50-quarantine-card");
    if (!card) return;
    let items = [];
    try { const r = await fetchJson("/api/v50/quarantine"); items = r.quarantined || []; } catch (_) {}
    const rows = items.map((q) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b style="color:#ef4444">🚫 ${esc(q.ip || q.mac)}</b> <span class="hint">${esc(q.reason)} · ${esc(q.createdAt)}</span></span>
        <button type="button" class="btn xs v50-q-rel" data-ip="${esc(q.ip)}" data-mac="${esc(q.mac)}">${esc(t("v50QuarRelease", "Release"))}</button>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🚫 ${esc(t("v50QuarTitle", "Automated Rogue-Host Quarantine"))} <span class="badge">${items.length}</span></h3>
        <button type="button" class="btn xs" id="v50-q-add">＋ ${esc(t("v50QuarAdd", "Quarantine Host"))}</button>
      </div>
      <div style="max-height:140px;overflow:auto">${rows || `<div class="hint">${esc(t("v50QuarEmpty", "No hosts currently quarantined."))}</div>`}</div>
    `;
    card.querySelector("#v50-q-add")?.addEventListener("click", async () => {
      const target = window.prompt("Host IP or MAC to quarantine:", "");
      if (!target) return;
      const reason = window.prompt("Reason:", "Manual quarantine") || "Manual quarantine";
      await fetchJson("/api/v50/quarantine", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ ip: target.includes(".") ? target : "", mac: target.includes(":") ? target : "", reason }) });
      mountQuarantineCard();
    });
    card.querySelectorAll(".v50-q-rel").forEach((b) => b.addEventListener("click", async () => {
      await fetchJson("/api/v50/quarantine", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ ip: b.dataset.ip, mac: b.dataset.mac, release: true }) });
      mountQuarantineCard();
    }));
  }

  async function mountSyslogRulesCard() {
    const card = ensureCard("audit-grid", "v50-syslog-rules-card");
    if (!card) return;
    let rules = [];
    try { const r = await fetchJson("/api/v50/syslog-rules"); rules = r.rules || []; } catch (_) {}
    const rows = rules.map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b>${esc(r.name)}</b> <code style="font-size:10.5px">${esc(r.pattern)}</code> → <span class="badge">${esc(r.action)}</span></span>
        <button type="button" class="btn xs v50-sr-del" data-id="${esc(r.id)}">✕</button>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📡 ${esc(t("v50SyslogRulesTitle", "Syslog / SNMP Trap Flow Trigger Rules"))}</h3>
        <button type="button" class="btn xs primary" id="v50-sr-add">＋</button>
      </div>
      <div style="max-height:140px;overflow:auto">${rows || `<div class="hint">${esc(t("v50SyslogRulesEmpty", "Add regex rules to auto-trigger Visual Flows or open tickets from Syslog / SNMP traps."))}</div>`}</div>
    `;
    card.querySelector("#v50-sr-add")?.addEventListener("click", async () => {
      const name = window.prompt("Rule name:", "Link Down Alert");
      if (!name) return;
      const pattern = window.prompt("Regex pattern (e.g. LINK-3-UPDOWN|auth fail):", "LINK-3-UPDOWN");
      if (!pattern) return;
      await fetchJson("/api/v50/syslog-rules", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ name, pattern, action: "ticket" }) });
      mountSyslogRulesCard();
    });
    card.querySelectorAll(".v50-sr-del").forEach((b) => b.addEventListener("click", async () => {
      await fetchJson("/api/v50/syslog-rules", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ deleteId: b.dataset.id }) });
      mountSyslogRulesCard();
    }));
  }

  function mountDrDrillCard() {
    const card = ensureCard("audit-grid", "v50-dr-drill-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🧪 ${esc(t("v50DrTitle", "Disaster-Recovery Backup Drill & Integrity Verifier"))}</h3>
        <button type="button" class="btn xs primary" id="v50-dr-run">▶ ${esc(t("v50DrRunBtn", "Run DR Drill"))}</button>
      </div>
      <div id="v50-dr-body" class="hint" style="font-size:11.5px">${esc(t("v50DrHint", "Verify topology.json, settings.json, latest backup snapshot, and SQLite DB integrity without touching live data."))}</div>
    `;
    card.querySelector("#v50-dr-run")?.addEventListener("click", async () => {
      const body = card.querySelector("#v50-dr-body");
      body.textContent = "Running DR integrity checks…";
      try {
        const d = await fetchJson("/api/v50/dr-drill", { method: "POST", headers: adminHeaders(), body: "{}" });
        const col = d.ok ? "#22c55e" : "#f59e0b";
        body.innerHTML = `
          <div style="margin-bottom:6px"><span class="badge" style="color:${col};border-color:${col};font-weight:700">${esc(d.grade)} (${d.score}%)</span> <span class="hint">${esc(d.checkedAt)}</span></div>
          ${(d.checks || []).map((c) => `<div style="padding:3px 0;border-bottom:1px solid var(--border);font-size:11px"><b style="color:${c.ok ? "#22c55e" : "#ef4444"}">${c.ok ? "✓" : "✕"}</b> <b>${esc(c.name)}</b>: <span class="hint">${esc(c.detail)}</span></div>`).join("")}
        `;
      } catch (e) { body.textContent = e.message; }
    });
  }

  // ── 7. Hardware Lifecycle & 3-Year Replacement Forecast (Stats) ──────────

  async function mountTcoCard() {
    const card = ensureCard("stats-grid", "v50-tco-card");
    if (!card) return;
    let d = { total3YearEur: 0, assetCount: 0, byYear: [], items: [] };
    try { d = await fetchJson("/api/v50/tco-forecast"); } catch (_) {}
    const maxV = Math.max(100, ...(d.byYear || []).map((y) => Number(y.eur || 0)));
    const bars = (d.byYear || []).map((y) => {
      const pct = Math.min(100, Math.round((Number(y.eur || 0) / maxV) * 100));
      return `<div style="flex:1;text-align:center">
        <div style="height:46px;display:flex;align-items:flex-end;background:rgba(148,163,184,.1);border-radius:6px;overflow:hidden;margin-bottom:3px">
          <div style="width:100%;height:${Math.max(6, pct)}%;background:#38bdf8"></div>
        </div>
        <div style="font-size:11px;font-weight:700">${y.year}</div>
        <div class="hint" style="font-size:10.5px">€${y.eur}</div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>💰 ${esc(t("v50TcoTitle", "Hardware 3-Year Replacement Forecast"))}</h3>
        <span class="badge" style="color:#38bdf8">3Y: €${d.total3YearEur}</span>
      </div>
      <div style="display:flex;gap:10px;margin-bottom:8px">${bars}</div>
      <div class="hint" style="font-size:11px">${d.assetCount ? `${d.assetCount} tracked asset(s)` : esc(t("v50TcoEmpty", "Add hardware costs & warranty dates in MSP Asset Register to populate 3-year budget."))}</div>
    `;
  }

  // ── 9. 2.5D / Flat Room & Site Wallboard View (Modal + Full-Screen Wallboard Slide) ──

  let _isoMode = "tilt"; // "tilt" (2.5D) | "flat"

  function injectIsoStyles() {
    if (document.getElementById("v50-iso-styles")) return;
    const st = document.createElement("style");
    st.id = "v50-iso-styles";
    st.textContent = `
      .v50-iso-viewport{flex:1;overflow:hidden;position:relative;background:radial-gradient(circle at 50% 18%,color-mix(in srgb,var(--accent,#38bdf8) 14%,transparent),var(--bg,#060b16) 74%);display:flex;align-items:flex-start;justify-content:center;padding:18px 20px}
      .v50-iso-viewport.is-slide{padding-bottom:74px}
      .v50-iso-fit-wrap{transform-origin:top center;will-change:transform;transition:transform .25s ease;width:100%;max-width:1460px}
      .v50-iso-stage{width:100%;perspective:1400px;perspective-origin:50% 18%}
      .v50-iso-plane{width:100%;display:grid;grid-template-columns:repeat(auto-fill,minmax(275px,1fr));gap:20px;transform-style:preserve-3d;transition:transform .35s cubic-bezier(.22,1,.36,1);padding:20px;border-radius:16px;background-image:linear-gradient(color-mix(in srgb,var(--accent,#38bdf8) 8%,transparent) 1px,transparent 1px),linear-gradient(90deg,color-mix(in srgb,var(--accent,#38bdf8) 8%,transparent) 1px,transparent 1px);background-size:32px 32px;border:1px solid color-mix(in srgb,var(--accent,#38bdf8) 22%,transparent)}
      .v50-iso-plane.mode-tilt{transform:rotateX(14deg);transform-origin:center top}
      .v50-iso-plane.mode-flat{transform:none}
      .v50-iso-slab{position:relative;transform-style:preserve-3d;background:var(--panel,#0f172a);border:1px solid color-mix(in srgb,var(--accent,#38bdf8) 42%,var(--border,#334155));border-radius:12px;padding:12px 14px;box-shadow:0 14px 26px rgba(0,0,0,.45);transition:transform .2s ease,border-color .2s ease}
      .v50-iso-slab.has-offline{border-color:rgba(239,68,68,.75)}
      .v50-iso-plane.mode-tilt .v50-iso-slab::before{content:"";position:absolute;left:4px;right:4px;bottom:-9px;height:9px;background:linear-gradient(180deg,color-mix(in srgb,var(--accent,#38bdf8) 45%,var(--panel,#0f172a)),var(--bg,#060b16));transform-origin:top;transform:rotateX(-75deg);border-radius:0 0 8px 8px;border:1px solid color-mix(in srgb,var(--accent,#38bdf8) 28%,transparent);border-top:none;pointer-events:none}
      .v50-iso-plane.mode-tilt .v50-iso-slab.has-offline::before{background:linear-gradient(180deg,rgba(185,28,28,.55),var(--bg,#060b16));border-color:rgba(239,68,68,.38)}
      .v50-iso-chip{display:inline-flex;align-items:center;gap:5px;padding:3px 8px;border-radius:6px;font-size:10.5px;color:var(--text,#e2e8f0);box-shadow:0 2px 6px rgba(0,0,0,.28)}
      .v50-iso-chip.up{background:rgba(34,197,94,.16);border:1px solid rgba(34,197,94,.75)}
      .v50-iso-chip.down{background:rgba(239,68,68,.24);border:1px solid rgba(239,68,68,.9);font-weight:600}
      #v50-iso-slide h3 .ln-svg-ico,#v50-iso-modal h3 .ln-svg-ico,.v50-iso-slab .ln-svg-ico{color:var(--accent,#38bdf8)}
      #wallboard-bar{z-index:9992!important}
    `;
    document.head.appendChild(st);
  }

  function fitIsoToViewport(vp, isSlide) {
    if (!vp) return;
    const wrap = vp.querySelector(".v50-iso-fit-wrap");
    if (!wrap) return;
    wrap.style.transform = "scale(1)";
    const cs = getComputedStyle(vp);
    const padX = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0);
    const padY = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
    const availW = Math.max(200, vp.clientWidth - padX);
    const availH = Math.max(160, vp.clientHeight - padY - (isSlide ? 8 : 0));
    const rect = wrap.getBoundingClientRect();
    const contentW = Math.max(1, wrap.scrollWidth, rect.width);
    const contentH = Math.max(1, wrap.scrollHeight, rect.height);
    const scale = Math.min(1, availW / contentW, availH / contentH);
    wrap.style.transform = scale < 0.995 ? `scale(${scale.toFixed(4)})` : "scale(1)";
  }

  function renderIsoBody(container, nodes, siteFilter, mode, isSlide) {
    const filtered = (siteFilter && siteFilter !== "all")
      ? nodes.filter((n) => String(n.site || "").trim() === siteFilter)
      : nodes;
    const rooms = {};
    filtered.forEach((n) => {
      const rm = String(n.room || "Network").trim() || "Network";
      (rooms[rm] = rooms[rm] || []).push(n);
    });
    const entries = Object.entries(rooms).sort((a, b) => {
      const aDown = a[1].filter((n) => n.online === false || String(n.status || "").toLowerCase() === "offline").length;
      const bDown = b[1].filter((n) => n.online === false || String(n.status || "").toLowerCase() === "offline").length;
      if (bDown !== aDown) return bDown - aDown;
      return b[1].length - a[1].length;
    });
    const roomCards = entries.map(([rm, arr]) => {
      const upCount = arr.filter((n) => n.online !== false && String(n.status || "").toLowerCase() !== "offline").length;
      const downCount = arr.length - upCount;
      const chips = arr.map((n) => {
        const up = n.online !== false && String(n.status || "").toLowerCase() !== "offline";
        return `<span class="v50-iso-chip ${up ? "up" : "down"}" title="${esc(n.ip || n.id || "")}">${up ? "●" : "✕"} ${esc(n.label || n.id)}</span>`;
      }).join("");
      return `
        <div class="v50-iso-slab ${downCount > 0 ? "has-offline" : ""}">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px">
            <div style="font-weight:700;font-size:12.5px;color:var(--accent,#38bdf8)">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("building", 14) : ""}${esc(rm)}</div>
            <span style="font-size:10.5px;padding:1px 7px;border-radius:999px;background:${downCount > 0 ? "rgba(239,68,68,.2)" : "rgba(34,197,94,.16)"};color:${downCount > 0 ? "#fca5a5" : "#86efac"};font-weight:700">${upCount}/${arr.length}</span>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:5px">${chips}</div>
        </div>
      `;
    }).join("");
    const safeMode = mode === "flat" ? "flat" : "tilt";
    container.innerHTML = `
      <div class="v50-iso-fit-wrap">
        <div class="v50-iso-stage">
          <div class="v50-iso-plane mode-${safeMode}">
            ${roomCards || `<div class="hint" style="padding:24px">${esc(t("v50IsoNoNodes", "No devices found for this site."))}</div>`}
          </div>
        </div>
      </div>
    `;
    requestAnimationFrame(() => fitIsoToViewport(container, isSlide));
  }

  let _isoResizeHandler = null;

  async function buildIsometricView(opts = {}) {
    injectIsoStyles();
    const isSlide = Boolean(opts.slide);
    let nodes = [];
    try {
      const appNodes = window.LanMapApp?.getData?.()?.nodes;
      if (Array.isArray(appNodes) && appNodes.length) {
        nodes = appNodes;
      } else {
        const topo = await fetchJson("/api/topology");
        nodes = topo.nodes || [];
      }
    } catch (_) {}

    const sites = Array.from(new Set(nodes.map((n) => String(n.site || "").trim()).filter(Boolean))).sort();
    let activeSite = opts.site && opts.site !== "all" ? opts.site : (document.getElementById("filter-site")?.value || "all");
    if (activeSite !== "all" && !sites.includes(activeSite)) activeSite = "all";
    if (_isoMode !== "flat") _isoMode = "tilt";

    const id = isSlide ? "v50-iso-slide" : "v50-iso-modal";
    document.getElementById(id)?.remove();
    const root = document.createElement("div");
    root.id = id;
    if (isSlide) {
      root.style.cssText = "position:fixed;inset:0;z-index:9900;background:#060b16;display:flex;flex-direction:column";
    } else {
      root.style.cssText = "position:fixed;inset:0;z-index:9980;background:rgba(5,10,20,.88);display:flex;align-items:center;justify-content:center;padding:16px";
    }

    const siteOpts = `<option value="all">${esc(t("v50IsoAllSites", "All Sites"))}</option>` +
      sites.map((s) => `<option value="${esc(s)}" ${s === activeSite ? "selected" : ""}>${esc(s)}</option>`).join("");

    const headerHtml = `
      <div class="modal-head" style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:10px 16px;background:var(--panel,#0f172a);border-bottom:1px solid var(--border,#334155)">
        <h3 style="margin:0;display:inline-flex;align-items:center;font-size:14px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("box", 16) : ""}${esc(t("v50IsoTitle", "Isometric 3D Wallboard View"))}</h3>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          ${sites.length > 0 ? `<select id="${id}-site" class="btn xs" style="min-width:120px" title="${esc(t("v50IsoSiteTip", "Filter by Site"))}">${siteOpts}</select>` : ""}
          <div style="display:inline-flex;gap:3px">
            <button type="button" class="btn xs ${_isoMode === "tilt" ? "primary" : ""}" data-iso-mode="tilt">${esc(t("v50IsoModeTilt", "2.5D"))}</button>
            <button type="button" class="btn xs ${_isoMode === "flat" ? "primary" : ""}" data-iso-mode="flat">${esc(t("v50IsoModeFlat", "Flat"))}</button>
          </div>
          <button type="button" class="btn xs" id="${id}-close" title="${esc(t("v54WbExit", "Exit"))}">✕</button>
        </div>
      </div>
    `;

    const vpClass = `v50-iso-viewport${isSlide ? " is-slide" : ""}`;
    if (isSlide) {
      root.innerHTML = `${headerHtml}<div class="${vpClass}" id="${id}-vp"></div>`;
    } else {
      root.innerHTML = `<div class="modal-card" style="width:min(1320px,96vw);height:min(90vh,880px);display:flex;flex-direction:column;overflow:hidden">${headerHtml}<div class="${vpClass}" id="${id}-vp"></div></div>`;
    }
    document.body.appendChild(root);

    const vp = root.querySelector(`#${id}-vp`);
    const repaint = () => renderIsoBody(vp, nodes, activeSite, _isoMode, isSlide);
    repaint();

    if (_isoResizeHandler) window.removeEventListener("resize", _isoResizeHandler);
    _isoResizeHandler = () => fitIsoToViewport(vp, isSlide);
    window.addEventListener("resize", _isoResizeHandler);

    root.querySelector(`#${id}-site`)?.addEventListener("change", (e) => {
      activeSite = e.target.value || "all";
      repaint();
      if (isSlide) {
        const fs = document.getElementById("filter-site");
        if (fs && fs.value !== activeSite) {
          fs.value = activeSite;
          fs.dispatchEvent(new Event("change"));
        }
      }
    });
    root.querySelectorAll("[data-iso-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        _isoMode = btn.dataset.isoMode === "flat" ? "flat" : "tilt";
        root.querySelectorAll("[data-iso-mode]").forEach((b) => b.classList.toggle("primary", b.dataset.isoMode === _isoMode));
        const plane = vp.querySelector(".v50-iso-plane");
        if (plane) plane.className = `v50-iso-plane mode-${_isoMode}`;
        requestAnimationFrame(() => fitIsoToViewport(vp, isSlide));
      });
    });
    const cleanup = () => {
      if (_isoResizeHandler) { window.removeEventListener("resize", _isoResizeHandler); _isoResizeHandler = null; }
      root.remove();
      if (isSlide) {
        const vs = document.getElementById("wb-view-select");
        if (vs && vs.value === "iso3d") vs.value = "lan";
      }
    };
    root.querySelector(`#${id}-close`)?.addEventListener("click", cleanup);
    if (!isSlide) {
      root.addEventListener("click", (e) => { if (e.target === root) cleanup(); });
    }
  }

  function openIsometricModal(opts) { return buildIsometricView({ ...(opts || {}), slide: false }); }
  function openIsometricSlide(opts) { return buildIsometricView({ ...(opts || {}), slide: true }); }
  function closeIsometricSlide() {
    if (_isoResizeHandler) { window.removeEventListener("resize", _isoResizeHandler); _isoResizeHandler = null; }
    document.getElementById("v50-iso-slide")?.remove();
  }

  // ── 10. Conditional PrusaLink 3D Printer Stats Card (only when active) ───

  function fmtSec(sec) {
    const s = Math.max(0, Math.round(Number(sec || 0)));
    if (!s) return "—";
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h ? `${h}h ${m}m` : `${m}m`;
  }

  async function mountPrusaStatsCard() {
    let d = null;
    try { d = await fetchJson("/api/v50/prusa/status"); } catch (_) { return; }
    const existing = document.getElementById("v50-prusa-stats-card");
    if (!d || !d.active) {
      if (existing) existing.remove();
      return;
    }
    const card = ensureCard("stats-grid", "v50-prusa-stats-card");
    if (!card) return;
    const pr = (d.details && d.details.printer) || d.details || {};
    const jSt = (d.details && d.details.job) || {};
    const jInfo = d.jobInfo || {};
    const hasJob = Boolean(jInfo.fileName || jInfo.progress != null || jSt.progress != null);
    const state = d.ok ? String(pr.state || jInfo.state || "ONLINE") : "OFFLINE";
    const stCol = state === "PRINTING" ? "#38bdf8" : (d.ok ? "#22c55e" : "#ef4444");
    const noz = pr.temp_nozzle != null ? `${Math.round(pr.temp_nozzle)}° / ${Math.round(pr.target_nozzle || 0)}°C` : "—";
    const bed = pr.temp_bed != null ? `${Math.round(pr.temp_bed)}° / ${Math.round(pr.target_bed || 0)}°C` : "—";
    const spd = pr.speed != null ? `${pr.speed}% / ${pr.flow ?? 100}%` : "—";
    const zVal = pr.axis_z != null ? `${Number(pr.axis_z).toFixed(1)} mm` : "—";
    const rawProg = jInfo.progress != null ? jInfo.progress : jSt.progress;
    const prog = rawProg != null ? Math.max(0, Math.min(100, Number(rawProg))) : null;
    const remSec = jInfo.timeRemaining != null ? jInfo.timeRemaining : jSt.time_remaining;
    const elapSec = jInfo.timePrinting != null ? jInfo.timePrinting : jSt.time_printing;
    const etaStr = remSec ? new Date(Date.now() + Number(remSec) * 1000).toTimeString().slice(0, 5) : "—";
    const jobId = jInfo.id != null ? jInfo.id : jSt.id;
    const isPaused = state.toUpperCase() === "PAUSED";
    const isPrinting = state.toUpperCase() === "PRINTING";
    const sizeStr = jInfo.fileSize ? (jInfo.fileSize > 1048576 ? `${(jInfo.fileSize / 1048576).toFixed(1)} MB` : `${Math.round(jInfo.fileSize / 1024)} KB`) : "";
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:6px;min-width:0">
          <h3>🖨️ ${esc(t("v50PrusaTitle", "PrusaLink 3D Printer"))}</h3>
          <span class="badge" style="color:${stCol};border-color:${stCol};font-weight:700">${esc(state)}</span>
        </div>
        <div style="display:flex;gap:4px">
          ${d.ok ? `<button type="button" class="btn xs" id="v50-prusa-files-btn">📂 ${esc(t("v50PrusaFilesBtn", "Files"))}</button>` : ""}
          ${d.url ? `<a class="btn xs" href="${esc(d.url)}" target="_blank" rel="noopener" title="${esc(d.host)}">↗</a>` : ""}
          <button type="button" class="btn xs" id="v50-prusa-ref">↻</button>
        </div>
      </div>
      ${d.ok ? `
        <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;text-align:center;margin-bottom:8px">
          <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v50PrusaNozzle", "Nozzle"))}</div><b>${esc(noz)}</b></div>
          <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v50PrusaBed", "Bed"))}</div><b>${esc(bed)}</b></div>
          <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v50PrusaSpeed", "Speed/Flow"))}</div><b>${esc(spd)}</b></div>
          <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">Z</div><b>${esc(zVal)}</b></div>
        </div>
        ${hasJob ? `
          ${jInfo.fileName ? `<div style="font-size:12px;font-weight:700;margin-bottom:4px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(jInfo.fileName)}">📄 ${esc(jInfo.fileName)} ${sizeStr ? `<span class="hint">(${esc(sizeStr)})</span>` : ""}</div>` : ""}
          <div style="margin-bottom:4px;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:11.5px">
            <span><b>${prog != null ? prog.toFixed(1) + "%" : "—"}</b> ${esc(t("v50PrusaProgress", "Print Progress"))}</span>
            <span class="hint">⏳ ${esc(t("v50PrusaElapsed", "Elapsed"))}: ${esc(fmtSec(elapSec))} · ⏱ ${esc(fmtSec(remSec))} ${esc(t("v50PrusaLeft", "left"))} · ${esc(t("v50PrusaEta", "ETA"))} ${esc(etaStr)}</span>
          </div>
          ${prog != null ? `<div style="height:8px;background:rgba(148,163,184,.16);border-radius:999px;overflow:hidden;margin-bottom:8px"><div style="height:100%;width:${prog}%;background:#38bdf8;transition:width .3s"></div></div>` : ""}
          ${jobId != null ? `
            <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
              ${!isPaused ? `<button type="button" class="btn xs v50-pr-act" data-act="pause" title="${esc(t("v50PrusaPauseTip", "Pause running job (can be resumed later)"))}">⏸ ${esc(t("v50PrusaPause", "Pause"))}</button>` : ""}
              ${(isPaused || !isPrinting) ? `<button type="button" class="btn xs primary v50-pr-act" data-act="resume" title="${esc(t("v50PrusaResumeTip", "Resume paused job"))}">▶ ${esc(t("v50PrusaResume", "Resume"))}</button>` : ""}
              <button type="button" class="btn xs v50-pr-act" data-act="stop" style="border-color:#ef4444;color:#ef4444" title="${esc(t("v50PrusaStopTip", "Stop job permanently (cannot be resumed)"))}">⏹ ${esc(t("v50PrusaStop", "Stop"))}</button>
              <span class="hint" id="v50-pr-msg" style="font-size:11px"></span>
            </div>
          ` : ""}
        ` : `<div class="hint" style="font-size:11.5px">${esc(d.host)} · ${esc(t("v50PrusaIdle", "No active print job."))}</div>`}
        <div id="v50-prusa-files-drawer" style="display:none;margin-top:8px;padding-top:8px;border-top:1px solid var(--border)"></div>
      ` : `<div class="hint" style="color:#ef4444;font-size:11.5px">✕ ${esc(d.error || "Unreachable")}</div>`}
    `;
    card.querySelector("#v50-prusa-ref")?.addEventListener("click", mountPrusaStatsCard);
    card.querySelector("#v50-prusa-files-btn")?.addEventListener("click", () => {
      const dr = card.querySelector("#v50-prusa-files-drawer");
      if (!dr) return;
      if (dr.style.display === "block") { dr.style.display = "none"; return; }
      dr.style.display = "block";
      let curStorage = "usb";
      let curPath = "";
      const renderDrawer = async () => {
        dr.innerHTML = `<div class="hint" style="font-size:11px">Loading PrusaLink storage & files…</div>`;
        const stRes = await fetchJson("/api/v50/prusa/storage").catch(() => ({ storage_list: [] }));
        const storages = stRes.storage_list || [];
        if (storages.length && !storages.some((s) => (s.path || "").replace(/^\//, "") === curStorage)) {
          curStorage = (storages[0].path || "usb").replace(/^\//, "") || "usb";
        }
        const fRes = await fetchJson(`/api/v50/prusa/files?storage=${encodeURIComponent(curStorage)}&path=${encodeURIComponent(curPath)}`).catch(() => ({ children: [] }));
        const items = fRes.children || [];
        const fmtB = (b) => b > 1073741824 ? `${(b / 1073741824).toFixed(1)} GB` : (b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.round((b || 0) / 1024)} KB`);
        dr.innerHTML = `
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
            <select id="v50-pr-stor" style="padding:2px 6px;font-size:11px">
              ${(storages.length ? storages : [{ path: "/usb", name: "USB" }]).map((s) => {
                const sid = (s.path || "usb").replace(/^\//, "") || "usb";
                const freeTxt = s.free_space != null ? ` (${fmtB(s.free_space)} free)` : "";
                return `<option value="${esc(sid)}" ${sid === curStorage ? "selected" : ""}>💾 ${esc(s.name || sid)}${esc(freeTxt)}</option>`;
              }).join("")}
            </select>
            ${curPath ? `<button type="button" class="btn xs" id="v50-pr-up">⬆ ..</button>` : ""}
            <label class="btn xs primary" style="cursor:pointer;margin-left:auto">📤 ${esc(t("v50PrusaUploadBtn", "Upload G-Code"))}<input id="v50-pr-upfile" type="file" accept=".gcode,.bgcode,.gco" style="display:none" /></label>
            <label style="font-size:11px;display:inline-flex;align-items:center;gap:3px"><input type="checkbox" id="v50-pr-pau" /> ${esc(t("v50PrusaPrintAfter", "Auto-print"))}</label>
          </div>
          <div id="v50-pr-upmsg" class="hint" style="font-size:11px;margin-bottom:4px">${curPath ? `/${esc(curStorage)}/${esc(curPath)}` : `/${esc(curStorage)}/`}</div>
          <div style="max-height:160px;overflow:auto;display:flex;flex-direction:column;gap:3px;font-size:11.5px">
            ${items.length ? items.map((it) => {
              const isDir = String(it.type || "").toUpperCase() === "FOLDER";
              const name = it.display_name || it.name || "";
              const fullP = curPath ? `${curPath}/${it.name}` : it.name;
              return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:3px 0;border-bottom:1px solid var(--border)">
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${isDir ? "📁" : "📄"} ${isDir ? `<a href="#" class="v50-pr-dir" data-p="${esc(fullP)}" style="color:var(--accent)">${esc(name)}</a>` : esc(name)} ${it.size ? `<span class="hint">(${fmtB(it.size)})</span>` : ""}</span>
                ${!isDir ? `<button type="button" class="btn xs v50-pr-print" data-p="${esc(fullP)}">▶</button>` : ""}
              </div>`;
            }).join("") : `<div class="hint">${esc(fRes.error || t("v50PrusaNoFiles", "No files in this folder."))}</div>`}
          </div>
        `;
        dr.querySelector("#v50-pr-stor")?.addEventListener("change", (e) => { curStorage = e.target.value; curPath = ""; renderDrawer(); });
        dr.querySelector("#v50-pr-up")?.addEventListener("click", () => { curPath = curPath.split("/").slice(0, -1).join("/"); renderDrawer(); });
        dr.querySelectorAll(".v50-pr-dir").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); curPath = a.dataset.p; renderDrawer(); }));
        dr.querySelectorAll(".v50-pr-print").forEach((b) => b.addEventListener("click", async () => {
          if (!window.confirm(`Start printing ${b.dataset.p}?`)) return;
          await fetchJson("/api/v50/prusa/start-print", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ storage: curStorage, path: b.dataset.p }) });
          setTimeout(mountPrusaStatsCard, 700);
        }));
        dr.querySelector("#v50-pr-upfile")?.addEventListener("change", (e) => {
          const file = e.target.files?.[0];
          if (!file) return;
          const upmsg = dr.querySelector("#v50-pr-upmsg");
          if (upmsg) upmsg.textContent = `Uploading ${file.name}…`;
          const fr = new FileReader();
          fr.onload = async () => {
            try {
              const b64 = String(fr.result || "").split(",")[1] || "";
              const targetPath = curPath ? `${curPath}/${file.name}` : file.name;
              await fetchJson("/api/v50/prusa/upload", {
                method: "POST", headers: adminHeaders(),
                body: JSON.stringify({ storage: curStorage, path: targetPath, contentBase64: b64, printAfterUpload: Boolean(dr.querySelector("#v50-pr-pau")?.checked) }),
              });
              if (upmsg) upmsg.textContent = `✓ Uploaded ${file.name}`;
              renderDrawer();
            } catch (err) {
              if (upmsg) upmsg.textContent = `✕ ${err.message}`;
            }
          };
          fr.readAsDataURL(file);
        });
      };
      renderDrawer();
    });
    card.querySelectorAll(".v50-pr-act").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const act = btn.dataset.act;
        if (act === "stop" && !window.confirm(t("v50PrusaStopConfirm", "Stop this print job permanently? It cannot be resumed."))) return;
        const msg = card.querySelector("#v50-pr-msg");
        if (msg) msg.textContent = "…";
        try {
          await fetchJson("/api/v50/prusa/job-action", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: act, jobId }) });
          if (msg) msg.textContent = "✓";
          setTimeout(mountPrusaStatsCard, 600);
        } catch (err) {
          if (msg) msg.textContent = `✕ ${err.message}`;
        }
      });
    });
  }

  function boot() {
    mountSchedulerCard();
    mountJsmAssetsCard();
    mountWorkspacesCard();
    mountStatusPageCard();
    mountQuarantineCard();
    mountSyslogRulesCard();
    mountDrDrillCard();
    mountTcoCard();
    mountPrusaStatsCard();
    setTimeout(mountPrusaStatsCard, 1200);
    document.getElementById("tab-audit")?.addEventListener("click", () => {
      mountQuarantineCard();
      mountSyslogRulesCard();
      mountDrDrillCard();
    });
    document.getElementById("tab-stats")?.addEventListener("click", () => {
      mountTcoCard();
      mountPrusaStatsCard();
      setTimeout(mountPrusaStatsCard, 450);
    });
    document.querySelectorAll(".btn-save-integ-alias").forEach((b) => {
      b.addEventListener("click", () => setTimeout(mountPrusaStatsCard, 800));
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);

  window.LanMapV50 = {
    openIsometricModal,
    openIsometricSlide,
    closeIsometricSlide,
    refreshPrusa: mountPrusaStatsCard,
    refreshLanguage: () => { mountQuarantineCard(); mountSyslogRulesCard(); mountDrDrillCard(); mountTcoCard(); mountPrusaStatsCard(); },
  };
})();
